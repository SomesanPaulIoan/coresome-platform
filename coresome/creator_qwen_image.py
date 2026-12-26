"""Fixed four-device Qwen-Image-2512 worker."""

import collections
import hashlib
import json
import os
import sys
import time
from pathlib import Path


MODEL = "qwen-image-2512-fp8"
SCOPE = "comfyui-image-qwen-image-2512-fp8"
REVISION = "1f12b17be14c89b026c51a91d67c32f84bb047bc"
ROOT = Path("/opt/coresome/models") / MODEL
SIZE = 1024
STEPS = 28
TRANSFORMER = ROOT / "diffusion_models/qwen_image_2512_fp8_e4m3fn.safetensors"
TEXT_ENCODER = ROOT / "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors"
VAE = ROOT / "vae/qwen_image_vae.safetensors"


def cache_ready():
    try:
        return all(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY
                   for path in (TRANSFORMER, TEXT_ENCODER, VAE))
    except OSError:
        return False


def render(prompt, seed, output):
    import torch
    from PIL import Image

    sys.path.insert(0, "/opt/ComfyUI")
    sys.argv[1:] = ["--gpu-only"]
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.model_management as management
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_model_advanced import ModelSamplingAuraFlow

    with torch.inference_mode():
        return _render(torch, Image, comfy, management, nodes, ModelSamplingAuraFlow, prompt, seed, output)


def _render(torch, Image, comfy, management, nodes, ModelSamplingAuraFlow, prompt, seed, output):
    if torch.cuda.device_count() != 4 or not cache_ready():
        raise RuntimeError("The four-device image runtime or its read-only cache is unavailable.")
    front, back, encoder, decode = (torch.device("cuda", index) for index in range(4))
    for index in range(4):
        torch.cuda.reset_peak_memory_stats(index)
    started = time.monotonic()
    with torch.cuda.device(front):
        diffusion = comfy.sd.load_diffusion_model(
            str(TRANSFORMER),
            model_options={"load_device": front, "offload_device": torch.device("cpu"),
                           "dtype": torch.float8_e4m3fn}, disable_dynamic=True,
        )
    transformer = diffusion.model.diffusion_model
    blocks = transformer.transformer_blocks
    if len(blocks) != 60:
        raise RuntimeError(f"Unexpected transformer layout of {len(blocks)} blocks.")
    if list(transformer.parameters(recurse=False)):
        raise RuntimeError("The transformer layout has unassigned top-level parameters.")

    def move_inputs(module, args, kwargs):
        del module
        torch.cuda.set_device(back)
        converted = {key: value.to(back) if isinstance(value, torch.Tensor) else value
                     for key, value in kwargs.items()}
        return args, converted

    def move_outputs(module, args, output):
        del module, args
        torch.cuda.set_device(front)
        return tuple(value.to(front) for value in output)

    # Keep contiguous groups together. Only the cut and the return to the
    # projection transfer activations between the two transformer devices.
    for name, child in transformer.named_children():
        if name != "transformer_blocks":
            child.to(front)
    for index, block in enumerate(blocks):
        block.to(front if index < 30 else back)
        if index >= 30:
            block.register_forward_pre_hook(move_inputs, with_kwargs=True)
    blocks[-1].register_forward_hook(move_outputs)
    diffusion = ModelSamplingAuraFlow().patch(diffusion, shift=3.0)[0]
    with torch.cuda.device(encoder):
        clip = comfy.sd.load_clip(
            [str(TEXT_ENCODER)],
            clip_type=comfy.sd.CLIPType.QWEN_IMAGE, model_options={"load_device": encoder, "offload_device": encoder},
            disable_dynamic=True,
        )
        management.load_models_gpu([clip.patcher], force_full_load=True)
    with torch.cuda.device(decode):
        state, metadata = comfy.utils.load_torch_file(str(VAE), return_metadata=True)
        vae = comfy.sd.VAE(sd=state, device=decode, metadata=metadata)
        management.load_models_gpu([vae.patcher], force_full_load=True)
    for index in range(4):
        torch.cuda.synchronize(index)
    loaded = time.monotonic()

    def placement():
        totals = {}
        for name, network, devices in (
            ("transformer", diffusion.model, {front, back}),
            ("text_encoder", clip.cond_stage_model, {encoder}), ("vae", vae.first_stage_model, {decode}),
        ):
            counters = collections.Counter()
            for weight in network.parameters():
                counters[weight.device] += weight.numel() * weight.element_size()
            if set(counters) != devices:
                raise RuntimeError(f"Invalid parameter placement for {name}.")
            totals[name] = {str(device): size for device, size in counters.items()}
        return totals

    before = placement()
    with torch.cuda.device(encoder):
        enc = nodes.CLIPTextEncode()
        positive = enc.encode(clip, prompt)[0]
        negative = enc.encode(clip, "")[0]
    original_loader = management.load_models_gpu

    def load_other_models(models, *args, **kwargs):
        # The default single-device loader would collapse the resident split.
        remaining = [model for model in models if model.model is not diffusion.model]
        if remaining:
            return original_loader(remaining, *args, **kwargs)

    management.load_models_gpu = load_other_models
    try:
        with torch.cuda.device(front):
            latent = {"samples": torch.zeros((1, 16, SIZE // 8, SIZE // 8), device=front)}
            sample = nodes.KSampler().sample(
                diffusion, seed, STEPS, 3.5, "euler", "simple", positive, negative, latent,
            )[0]
            torch.cuda.synchronize(front)
            torch.cuda.synchronize(back)
    finally:
        management.load_models_gpu = original_loader
    sampled = time.monotonic()
    middle = placement()
    with torch.cuda.device(decode):
        result = vae.decode(sample["samples"].to(decode)).cpu().reshape(SIZE, SIZE, 3)
    with output.open("xb") as target:
        Image.fromarray((result.clamp(0, 1) * 255).to(torch.uint8).numpy()).save(target, "PNG")
    with Image.open(output) as verified:
        verified.load()
        assert verified.size == (SIZE, SIZE)
    with output.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return {
        "width": SIZE, "height": SIZE, "steps": STEPS, "seed": seed,
        "model_load_seconds": round(loaded - started, 3),
        "text_and_denoising_seconds": round(sampled - loaded, 3),
        "decode_and_png_seconds": round(time.monotonic() - sampled, 3),
        "parameter_placement": {"loaded": before, "sampled": middle, "decoded": placement()},
        "peak_cuda_allocated_bytes": [torch.cuda.max_memory_allocated(index) for index in range(4)],
        "peak_cuda_reserved_bytes": [torch.cuda.max_memory_reserved(index) for index in range(4)],
        "peak_container_memory_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
        "sha256": digest,
    }


if __name__ == "__main__":
    stage = Path(sys.argv[1])
    settings = json.load(sys.stdin)
    metrics = render(settings["prompt"], settings["seed"], stage / "image.png")
    with (stage / "runtime.json").open("x", encoding="utf-8") as report:
        json.dump(metrics, report)
