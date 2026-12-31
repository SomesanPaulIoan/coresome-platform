"""Align and blend only reconstructions of the *same* latent time index.

The VAE has causal context. Discard its initial warm-up where an older window
already covers that time. Keep a compact CPU tail instead of a whole clip.
"""
import math


def coherent(samples, decode, *, size=12, stride=7, warm=5):
    import torch

    if not 0 < stride < size or stride*2 < size or not 1 <= warm < 4*(size-stride-1)+1:
        raise ValueError("Invalid temporal overlap")
    length = samples.shape[2]
    if length <= 0:
        raise ValueError("Empty latent interval")
    tail = {}
    next_frame = 0
    total = 4*(length-1)+1
    for start in range(0,length,stride):
        end = min(start+size,length)
        block = decode(samples[:,:,start:end].contiguous())
        count = (end-start-1)*4+1
        if block.ndim!=4 or len(block)!=count or not block.is_floating_point():
            raise ValueError("Incompatible decoder")
        left = start*4
        stop = total if end==length else 4*(start+stride)+warm
        overlap = len(tail)
        for t in range(next_frame,stop):
            rgb = block[t-left]
            if t in tail:
                # The two samples refer to the identical time and pixel grid.
                fraction = (t-left-warm+1)/(overlap+1)
                if not 0 < fraction < 1:
                    raise ValueError("Misaligned decode")
                rgb = torch.lerp(tail.pop(t).to(rgb),rgb,(1-math.cos(math.pi*fraction))*.5)
            if not rgb.isfinite().all():
                raise ValueError("Nonfinite frame")
            yield rgb
        if tail:
            raise ValueError("Undelivered overlap")
        next_frame = stop
        if end==length:
            break
        for t in range(stop,left+count):
            tail[t] = block[t-left].detach().to(device="cpu",copy=True)
        del rgb, block
    if next_frame!=total or tail:
        raise ValueError("Incomplete decode")
