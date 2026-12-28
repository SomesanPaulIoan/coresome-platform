"""Wan 2.2 image-to-video worker with explicit whole or split transformer placement."""

import collections
import json
import os
import sys
import time
from pathlib import Path


MODEL = "wan22-i2v-a14b-fp8"
SCOPE = "comfyui-video-wan22-i2v-a14b-fp8"
CACHE = "wan2.2-i2v-a14b-fp8"
ROOT = Path("/opt/coresome/models") / CACHE
REVISION = "5df3a4a3ed0628002308022198249dbbbd045d09"
FRAMES = 49
FPS = 16
STEPS = 20


def _stage(code):
    if "CREATOR_PROGRESS_FD" in os.environ:
        os.write(int(os.environ["CREATOR_PROGRESS_FD"]), code)


def cache_ready():
    try:
        paths = (
            ROOT / "diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
            ROOT / "diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
            ROOT / "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            ROOT / "vae/wan_2.1_vae.safetensors",
        )
        return all(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY for path in paths)
    except OSError:
        return False


def render(settings, stage):
    import av
    import numpy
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
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3
    from comfy_extras.nodes_wan import WanImageToVideo

    with torch.inference_mode():
        if torch.cuda.device_count() not in (4, 5) or not cache_ready():
            raise RuntimeError("The image-to-video runtime or its read-only cache is unavailable.")
        with Image.open(stage / "reference.png") as reference:
            image = reference.convert("RGB")
        return _render(torch, av, numpy, comfy, management, nodes, ModelSamplingSD3, WanImageToVideo,
                       settings, image, stage / "native.mkv")


def place_blocks(torch, transformer, front, back):
    blocks = transformer.blocks
    if len(blocks) != 40 or list(transformer.parameters(recurse=False)):
        raise RuntimeError("The denoiser does not have the expected 40-block placement layout.")
    for name, child in transformer.named_children():
        if name != "blocks":
            child.to(front)

    conditioning = {}

    def move_inputs(module, args, kwargs):
        torch.cuda.set_device(back)
        if module is blocks[20]:
            conditioning.clear()
            conditioning.update({key: value.to(back) if isinstance(value, torch.Tensor) else value
                                 for key, value in kwargs.items()})
        converted = {**kwargs, **{key: conditioning[key] for key in ("e", "freqs", "context")}}
        return tuple(value.to(back) if isinstance(value, torch.Tensor) else value for value in args), converted

    def move_result(module, args, result):
        torch.cuda.set_device(front)
        return result.to(front)

    for index, block in enumerate(blocks):
        block.to(front if index < 20 else back)
        if index >= 20:
            block.register_forward_pre_hook(move_inputs, with_kwargs=True)
    blocks[-1].register_forward_hook(move_result)


def write_native(av, torch, decoded, target, width, height):
    with av.open(str(target), "w") as stream:
        codec = stream.add_stream("ffv1", rate=FPS)
        codec.width, codec.height, codec.pix_fmt = width, height, "yuv420p"
        codec.codec_context.thread_count = 2
        for frame in decoded:
            samples = (frame.clamp(0, 1) * 255).to(torch.uint8).numpy()
            for packet in codec.encode(av.VideoFrame.from_ndarray(samples, format="rgb24")):
                stream.mux(packet)
        for packet in codec.encode():
            stream.mux(packet)


def _render(torch, av, numpy, comfy, management, nodes, ModelSamplingSD3, WanImageToVideo, settings, image, output):
    devices = [torch.device("cuda", index) for index in range(torch.cuda.device_count())]
    if len(devices) == 4:
        high, low, text, decode = devices
        high_tail = low_tail = None
    else:
        high, high_tail, low, low_tail, text = devices
        decode = text
    for device in devices:
        torch.cuda.reset_peak_memory_stats(device)
    def unet(stage, device, tail):
        name = f"wan2.2_i2v_{stage}_noise_14B_fp8_scaled.safetensors"
        with torch.cuda.device(device):
            offload = torch.device("cpu") if tail else device
            candidate = comfy.sd.load_diffusion_model(
                str(ROOT / "diffusion_models" / name),
                model_options={"load_device": device, "offload_device": offload}, disable_dynamic=True,
            )
            if tail:
                place_blocks(torch, candidate.model.diffusion_model, device, tail)
            return ModelSamplingSD3().patch(candidate, 8.0)[0]

    _stage(b"L")
    started = time.monotonic()
    early, late = unet("high", high, high_tail), unet("low", low, low_tail)
    with torch.cuda.device(text):
        clip = comfy.sd.load_clip(
            [str(ROOT / "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors")],
            clip_type=comfy.sd.CLIPType.WAN, model_options={"load_device": text, "offload_device": text},
            disable_dynamic=True,
        )
    with torch.cuda.device(decode):
        weights, metadata = comfy.utils.load_torch_file(str(ROOT / "vae/wan_2.1_vae.safetensors"), return_metadata=True)
        vae = comfy.sd.VAE(sd=weights, device=decode, metadata=metadata)
    _stage(b"D")
    patchers = (clip.patcher, vae.patcher) if high_tail else (early, late, clip.patcher, vae.patcher)
    for patcher in patchers:
        with torch.cuda.device(patcher.load_device):
            management.load_models_gpu([patcher], force_full_load=True)
            torch.cuda.synchronize(patcher.load_device)
    load_seconds = time.monotonic() - started
    placement = {}
    for device in devices:
        torch.cuda.synchronize(device)
    networks = {"high_noise": (early.model, {high, high_tail} - {None}),
                "low_noise": (late.model, {low, low_tail} - {None}),
                "text_encoder": (clip.cond_stage_model, {text}), "vae": (vae.first_stage_model, {decode})}

    def snapshot(checkpoint):
        observation = {}
        for name, (network, expected) in networks.items():
            sizes = collections.Counter()
            for param in network.parameters():
                sizes[str(param.device)] += param.numel() * param.element_size()
            if set(sizes) != {str(device) for device in expected}:
                raise RuntimeError(f"{name} left its assigned CUDA device.")
            observation[name] = sizes
        placement[checkpoint] = observation

    _stage(b"P")
    snapshot("loaded")
    if high_tail:
        original_loader = management.load_models_gpu

        def load_unsharded(models, *args, **kwargs):
            remaining = [model for model in models if model.model not in (early.model, late.model)]
            if remaining:
                return original_loader(remaining, *args, **kwargs)

        management.load_models_gpu = load_unsharded

    width, height = image.size
    with torch.cuda.device(text):
        encoder = nodes.CLIPTextEncode()
        positive = encoder.encode(clip, settings["prompt"])[0]
        negative = encoder.encode(clip, settings["negative_prompt"])[0]
    with torch.cuda.device(decode):
        pixels = torch.tensor(numpy.array(image), dtype=torch.float32, device=decode).unsqueeze(0) / 255.0
        positive, negative, latent = WanImageToVideo.execute(
            positive, negative, vae, width, height, FRAMES, 1, start_image=pixels,
        ).result
        latent["samples"] = latent["samples"].to(high)
        torch.cuda.synchronize(decode)
    sampler = nodes.KSamplerAdvanced()
    sampling_started = time.monotonic()
    _stage(b"H")
    with torch.cuda.device(high):
        rough = sampler.sample(early, "enable", settings["seed"], STEPS, 3.5, "euler", "simple",
                               positive, negative, latent, 0, STEPS // 2, "enable")[0]
        torch.cuda.synchronize(high)
    snapshot("high_noise")
    _stage(b"F")
    with torch.cuda.device(low):
        refined = sampler.sample(late, "disable", settings["seed"], STEPS, 3.5, "euler", "simple", positive, negative,
                                 {"samples": rough["samples"].to(low)}, STEPS // 2, STEPS, "disable")[0]
        torch.cuda.synchronize(low)
    sampled = time.monotonic()
    _stage(b"V")
    snapshot("low_noise")
    with torch.cuda.device(decode):
        decoded = vae.decode(refined["samples"].to(decode)).cpu().reshape(-1, height, width, 3)
    snapshot("decoded")
    write_native(av, torch, decoded, output, width, height)
    return {
        "model_load_seconds": round(load_seconds, 3),
        "generation_seconds": round(sampled - sampling_started, 3),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "parameter_placement": placement,
        "peak_cuda_reserved_bytes": [torch.cuda.max_memory_reserved(index) for index in range(torch.cuda.device_count())],
        "peak_cuda_allocated_bytes": [torch.cuda.max_memory_allocated(index) for index in range(torch.cuda.device_count())],
    }


if __name__ == "__main__":
    stage = Path(sys.argv[1])
    settings = json.load(sys.stdin)
    metrics = render(settings, stage)
    with (stage / "runtime.json").open("x", encoding="utf-8") as report:
        json.dump(metrics, report)
