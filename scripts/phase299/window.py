"""Private per-process memory bound for the attested Wan 5B inference worker.

Slice token-local operations only. The original implementation still performs
one global attention over all spatial positions and the entire sequence.
"""
import hashlib
from pathlib import Path

MODEL_SHA256 = "cedb8a118e2d198a1aa1c4c3982bc84ee28a5be34fcf437cccc1fa208c91e28d"


def slices(fn, tokens, positions=None, *, width=24576):
    import torch

    if torch.is_grad_enabled() or width < 1:
        raise ValueError("Invalid inference context")
    if tokens.ndim < 3 or tokens.shape[1] == 0:
        raise ValueError("Missing sequence")
    if positions is not None and positions.shape[1] != tokens.shape[1]:
        raise ValueError("Unaligned rotary embeddings")
    result = None
    for start in range(0, tokens.shape[1], width):
        span = slice(start, start + width)
        value = fn(tokens[:, span]) if positions is None else fn(tokens[:, span], positions[:, span])
        if value.shape != tokens[:, span].shape or value.dtype != tokens.dtype:
            raise ValueError("Invalid token projection")
        if result is None:
            result = torch.empty_like(tokens, memory_format=torch.contiguous_format)
        result[:, span].copy_(value)
        del value
    return result


def install():
    from comfy.ldm.wan import model

    if hashlib.sha256(Path(model.__file__).read_bytes()).hexdigest() != MODEL_SHA256:
        raise RuntimeError("Unexpected inference runtime")
    forward = model.WanFeedForward.forward
    rotate = model.apply_rope1
    counts = dict(ffn=0, rotary=0)

    def bounded(self, x):
        counts["ffn"] += 1
        return slices(lambda block: forward(self, block), x)

    def rotary(x, freqs):
        counts["rotary"] += 1
        return slices(rotate, x, freqs)

    model.WanFeedForward.forward = bounded
    model.apply_rope1 = rotary
    return counts
