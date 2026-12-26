"""Fixed four-device Wan text-to-video worker for the measured cache revision."""

import json
import os
import secrets
import sys
import time
from pathlib import Path

if __package__:
    from . import creator_capabilities as caps
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import creator_capabilities as caps
    sys.path.pop(0)


MODEL_ROOT = Path("/opt/coresome/models")
CANDIDATE = MODEL_ROOT / caps.A14B_CACHE
TEXT_ENCODER = MODEL_ROOT / "wan2.2-ti2v-5b/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
HIGH = CANDIDATE / "diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors"
LOW = CANDIDATE / "diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors"
VAE = CANDIDATE / "vae/wan_2.1_vae.safetensors"


def cache_ready():
    try:
        return all(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY
                   for path in (HIGH, LOW, VAE, TEXT_ENCODER))
    except OSError:
        return False


def run(settings, native_output):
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

    width, height, frames = caps.dimensions(caps.A14B, settings, studio=True)
    if torch.cuda.device_count() != 4 or management.intermediate_device().type != "cuda" or not cache_ready():
        raise RuntimeError("The four-device runtime or its read-only model cache is unavailable.")
    high, low, text, decode = (torch.device("cuda", index) for index in range(4))
    started = time.monotonic()
    for index in range(4):
        torch.cuda.reset_peak_memory_stats(index)

    def unet(path, device):
        with torch.cuda.device(device):
            model = comfy.sd.load_diffusion_model(
                str(path), model_options={"load_device": device, "offload_device": device},
                disable_dynamic=True,
            )
            return ModelSamplingSD3().patch(model, 8.0)[0]

    with torch.inference_mode():
        early = unet(HIGH, high)
        late = unet(LOW, low)
        with torch.cuda.device(text):
            clip = comfy.sd.load_clip(
                [str(TEXT_ENCODER)], clip_type=comfy.sd.CLIPType.WAN,
                model_options={"load_device": text, "offload_device": text}, disable_dynamic=True,
            )
        with torch.cuda.device(decode):
            state, metadata = comfy.utils.load_torch_file(str(VAE), return_metadata=True)
            vae = comfy.sd.VAE(sd=state, device=decode, metadata=metadata)
        for patcher in (early, late, clip.patcher, vae.patcher):
            with torch.cuda.device(patcher.load_device):
                management.load_models_gpu([patcher], force_full_load=True)
                torch.cuda.synchronize(patcher.load_device)
        networks = {
            "high_noise": (early.model, high), "low_noise": (late.model, low),
            "text_encoder": (clip.cond_stage_model, text), "vae": (vae.first_stage_model, decode),
        }
        placement = {}

        def verify_placement(checkpoint):
            measured = {}
            for name, (network, expected) in networks.items():
                devices = {param.device for param in network.parameters()}
                if devices != {expected}:
                    raise RuntimeError("Model parameters left their assigned device.")
                measured[name] = str(expected)
            placement[checkpoint] = measured

        verify_placement("loaded")
        loaded = time.monotonic()
        with torch.cuda.device(text):
            encoder = nodes.CLIPTextEncode()
            positive = encoder.encode(clip, settings["prompt"])[0]
            negative = encoder.encode(clip, settings["negative_prompt"])[0]
            torch.cuda.synchronize(text)
        verify_placement("text_encoded")
        text_encoded = time.monotonic()
        seed = settings["seed"] if settings["seed"] is not None else secrets.randbits(32)
        sampler = nodes.KSamplerAdvanced()
        with torch.cuda.device(high):
            latent = {"samples": torch.zeros((1, 16, (frames - 1) // 4 + 1, height // 8, width // 8), device=high)}
            rough = sampler.sample(
                early, "enable", seed, 20, 3.5, "euler", "simple",
                positive, negative, latent, 0, 10, "enable",
            )[0]
            torch.cuda.synchronize(high)
        verify_placement("high_noise_sampled")
        with torch.cuda.device(low):
            refined = sampler.sample(
                late, "disable", seed, 20, 3.5, "euler", "simple",
                positive, negative, {"samples": rough["samples"].to(low)}, 10, 20, "disable",
            )[0]
            torch.cuda.synchronize(low)
        verify_placement("low_noise_sampled")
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
            "peak_allocated_bytes_by_device": [torch.cuda.max_memory_allocated(index) for index in range(4)],
            "peak_reserved_bytes_by_device": [torch.cuda.max_memory_reserved(index) for index in range(4)],
            "parameter_placement": placement,
        }


if __name__ == "__main__":
    stage = Path(sys.argv[1])
    settings = json.load(sys.stdin)
    report = run(settings, stage / "native.mkv")
    with (stage / "runtime.json").open("x", encoding="utf-8") as output:
        json.dump(report, output)
