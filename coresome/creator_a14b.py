"""Wan T2V-A14B worker for the pinned, GPU-resident runtime profiles."""

import json
import os
import secrets
import sys
import time
from pathlib import Path

if __package__:
    from . import creator_capabilities as caps
    from .creator_wan_i2v import CACHE as I2V_CACHE, place_blocks
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import creator_capabilities as caps
    from creator_wan_i2v import CACHE as I2V_CACHE, place_blocks
    sys.path.pop(0)


MODEL_ROOT = Path("/opt/coresome/models")
CANDIDATE = MODEL_ROOT / caps.A14B_CACHE
TEXT_ENCODER = MODEL_ROOT / "wan2.2-ti2v-5b/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
HIGH = CANDIDATE / "diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors"
LOW = CANDIDATE / "diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors"
VAE = CANDIDATE / "vae/wan_2.1_vae.safetensors"


def _stage(code):
    if "CREATOR_PROGRESS_FD" in os.environ:
        os.write(int(os.environ["CREATOR_PROGRESS_FD"]), code)


def text_encoder(profile):
    if profile in caps.A14B_BLACKWELL.values():
        return MODEL_ROOT / I2V_CACHE / "text_encoders" / TEXT_ENCODER.name
    return TEXT_ENCODER


def cache_ready(profile=caps.A14B):
    try:
        return all(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY
                   for path in (HIGH, LOW, VAE, text_encoder(profile)))
    except OSError:
        return False


def run(settings, native_output, profile=caps.A14B):
    import av
    import torch

    # This process is disposable and owns its CUDA contexts until it exits.
    # Comfy's option parser must not see the worker's own arguments.
    sys.argv[1:] = ["--gpu-only"]
    sys.path.insert(0, "/opt/ComfyUI")
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.model_management as management
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3

    expected_count = {caps.A14B: 4, **{name: count for count, name in caps.A14B_BLACKWELL.items()}}[profile]
    width, height, frames = caps.dimensions(profile, settings, studio=True)
    if (torch.cuda.device_count() != expected_count or management.intermediate_device().type != "cuda"
            or not cache_ready(profile)):
        raise RuntimeError("The assigned CUDA runtime or its read-only model cache is unavailable.")
    devices = [torch.device("cuda", index) for index in range(expected_count)]
    high_tail = low_tail = None
    if expected_count == 4:
        high, low, text, decode = devices
    else:
        high, high_tail, low, low_tail, text = devices[:5]
        decode = devices[-1]
    _stage(b"L")
    started = time.monotonic()
    for index in range(expected_count):
        torch.cuda.reset_peak_memory_stats(index)

    def unet(path, device, tail):
        with torch.cuda.device(device):
            model = comfy.sd.load_diffusion_model(
                str(path), model_options={"load_device": device,
                                          "offload_device": torch.device("cpu") if tail else device},
                disable_dynamic=True,
            )
            if tail:
                # Stage on CPU at load, then keep the transformer on its two GPUs.
                place_blocks(torch, model.model.diffusion_model, device, tail)
            return ModelSamplingSD3().patch(model, 8.0)[0]

    with torch.inference_mode():
        early = unet(HIGH, high, high_tail)
        late = unet(LOW, low, low_tail)
        with torch.cuda.device(text):
            clip = comfy.sd.load_clip(
                [str(text_encoder(profile))], clip_type=comfy.sd.CLIPType.WAN,
                model_options={"load_device": text, "offload_device": text}, disable_dynamic=True,
            )
        with torch.cuda.device(decode):
            state, metadata = comfy.utils.load_torch_file(str(VAE), return_metadata=True)
            vae = comfy.sd.VAE(sd=state, device=decode, metadata=metadata)
        _stage(b"D")
        patchers = (clip.patcher, vae.patcher)
        if high_tail is None:
            patchers = (early, late, *patchers)
        for patcher in patchers:
            with torch.cuda.device(patcher.load_device):
                management.load_models_gpu([patcher], force_full_load=True)
                torch.cuda.synchronize(patcher.load_device)
        if high_tail is not None:
            original_loader = management.load_models_gpu

            def load_unsharded(models, *args, **kwargs):
                remaining = [model for model in models if model.model not in (early.model, late.model)]
                if remaining:
                    return original_loader(remaining, *args, **kwargs)

            management.load_models_gpu = load_unsharded
        networks = {
            "high_noise": (early.model, {high, high_tail} - {None}),
            "low_noise": (late.model, {low, low_tail} - {None}),
            "text_encoder": (clip.cond_stage_model, {text}), "vae": (vae.first_stage_model, {decode}),
        }
        placement = {}

        def verify_placement(checkpoint):
            for device in devices:
                torch.cuda.synchronize(device)
            measured = {}
            for name, (network, expected) in networks.items():
                observed = {param.device for param in network.parameters()}
                if observed != expected:
                    raise RuntimeError("Model parameters left their assigned device.")
                ordered = sorted(map(str, observed))
                measured[name] = ordered[0] if len(ordered) == 1 else ordered
            placement[checkpoint] = measured

        verify_placement("loaded")
        _stage(b"P")
        loaded = time.monotonic()
        with torch.cuda.device(text):
            encoder = nodes.CLIPTextEncode()
            positive = encoder.encode(clip, settings["prompt"])[0]
            negative = encoder.encode(clip, settings["negative_prompt"])[0]
            torch.cuda.synchronize(text)
        verify_placement("text_encoded")
        text_encoded = time.monotonic()
        seed = settings["seed"] if settings["seed"] is not None else secrets.randbits(32)
        _stage(b"H")
        sampler = nodes.KSamplerAdvanced()
        with torch.cuda.device(high):
            latent = {"samples": torch.zeros((1, 16, (frames - 1) // 4 + 1, height // 8, width // 8), device=high)}
            rough = sampler.sample(
                early, "enable", seed, 20, 3.5, "euler", "simple",
                positive, negative, latent, 0, 10, "enable",
            )[0]
            torch.cuda.synchronize(high)
        verify_placement("high_noise_sampled")
        _stage(b"F")
        with torch.cuda.device(low):
            refined = sampler.sample(
                late, "disable", seed, 20, 3.5, "euler", "simple",
                positive, negative, {"samples": rough["samples"].to(low)}, 10, 20, "disable",
            )[0]
            torch.cuda.synchronize(low)
        verify_placement("low_noise_sampled")
        _stage(b"V")
        sampled = time.monotonic()
        with torch.cuda.device(decode):
            decoded = vae.decode(refined["samples"].to(decode)).cpu().reshape(-1, height, width, 3)
        verify_placement("decoded")
        if tuple(decoded.shape) != (frames, height, width, 3):
            raise RuntimeError("Wan returned an unexpected video shape.")
        decoded_at = time.monotonic()
        with native_output.open("xb") as target, av.open(target, "w", format="matroska") as stream:
            codec = stream.add_stream("ffv1", rate=16)
            codec.width, codec.height, codec.pix_fmt = width, height, "yuv420p"
            codec.codec_context.thread_count = 2
            for frame in decoded:
                pixels = (frame.clamp(0, 1) * 255).to(torch.uint8).numpy()
                for packet in codec.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")):
                    stream.mux(packet)
            for packet in codec.encode():
                stream.mux(packet)
        return {
            "model_load_seconds": round(loaded - started, 3),
            "text_encode_seconds": round(text_encoded - loaded, 3),
            "denoising_seconds": round(sampled - text_encoded, 3),
            "vae_decode_seconds": round(decoded_at - sampled, 3),
            "native_encode_seconds": round(time.monotonic() - decoded_at, 3),
            "peak_allocated_bytes_by_device": [torch.cuda.max_memory_allocated(index) for index in range(expected_count)],
            "peak_reserved_bytes_by_device": [torch.cuda.max_memory_reserved(index) for index in range(expected_count)],
            "parameter_placement": placement,
        }


if __name__ == "__main__":
    stage = Path(sys.argv[1])
    profile = sys.argv[2] if len(sys.argv) > 2 else caps.A14B
    settings = json.load(sys.stdin)
    report = run(settings, stage / "native.mkv", profile)
    with (stage / "runtime.json").open("x", encoding="utf-8") as output:
        json.dump(report, output)
