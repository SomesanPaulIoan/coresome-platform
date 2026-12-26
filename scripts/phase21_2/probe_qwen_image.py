"""Measure a two-device transformer split with dedicated text encoder and VAE."""

import base64
import collections
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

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


ROOT = Path("/opt/coresome/models/qwen-image-2512-fp8")
SIZE = 1024
STEPS = 28
PROMPT = (
    "Photorealistic studio photograph of a cobalt-blue glass perfume bottle with a brass cap "
    "on wet dark basalt, tiny beads of water on the glass, a soft amber rim light and blue "
    "window reflections. Behind it a minimal paper card printed 'BLUE HOUR' in clean lettering."
)


def main():
    assert torch.cuda.device_count() == 4 and os.statvfs(ROOT).f_flag & os.ST_RDONLY
    front, back, encoder, decode = (torch.device("cuda", index) for index in range(4))
    for index in range(4):
        torch.cuda.reset_peak_memory_stats(index)
    started = time.monotonic()
    with torch.cuda.device(front):
        diffusion = comfy.sd.load_diffusion_model(
            str(ROOT / "diffusion_models/qwen_image_2512_fp8_e4m3fn.safetensors"),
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
            [str(ROOT / "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors")],
            clip_type=comfy.sd.CLIPType.QWEN_IMAGE, model_options={"load_device": encoder, "offload_device": encoder},
            disable_dynamic=True,
        )
        management.load_models_gpu([clip.patcher], force_full_load=True)
    with torch.cuda.device(decode):
        state, metadata = comfy.utils.load_torch_file(str(ROOT / "vae/qwen_image_vae.safetensors"), return_metadata=True)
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
        positive = enc.encode(clip, PROMPT)[0]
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
                diffusion, 621731, STEPS, 3.5, "euler", "simple", positive, negative, latent,
            )[0]
            torch.cuda.synchronize(front)
            torch.cuda.synchronize(back)
    finally:
        management.load_models_gpu = original_loader
    sampled = time.monotonic()
    middle = placement()
    with torch.cuda.device(decode):
        result = vae.decode(sample["samples"].to(decode)).cpu().reshape(SIZE, SIZE, 3)
    path = Path("/workspace/qwen-image-2512-product.png")
    Image.fromarray((result.clamp(0, 1) * 255).to(torch.uint8).numpy()).save(path)
    with Image.open(path) as verified:
        verified.load()
        assert verified.size == (SIZE, SIZE)
    payload = path.read_bytes()
    metrics = {
        "width": SIZE, "height": SIZE, "steps": STEPS, "prompt": PROMPT, "seed": 621731,
        "model_load_seconds": round(loaded - started, 3),
        "text_and_denoising_seconds": round(sampled - loaded, 3),
        "decode_and_png_seconds": round(time.monotonic() - sampled, 3),
        "parameter_placement": {"loaded": before, "sampled": middle, "decoded": placement()},
        "peak_cuda_allocated_bytes": [torch.cuda.max_memory_allocated(index) for index in range(4)],
        "peak_cuda_reserved_bytes": [torch.cuda.max_memory_reserved(index) for index in range(4)],
        "peak_container_memory_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
        "visible_gpu_ids": subprocess.check_output(
            ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split(),
        "files": {path.name: base64.b64encode(payload).decode()}, "sha256": hashlib.sha256(payload).hexdigest(),
    }
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(metrics))


with torch.inference_mode():
    main()
