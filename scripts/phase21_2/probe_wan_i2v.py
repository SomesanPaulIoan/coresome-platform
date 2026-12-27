"""Exercise two resident I2V denoisers and a decoded-frame continuation."""

import base64
import collections
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import av
import torch
from PIL import Image, ImageDraw

sys.path.insert(0, "/opt/ComfyUI")
sys.argv[1:] = ["--gpu-only"]
import comfy.options

comfy.options.enable_args_parsing()
import comfy.model_management as management
import comfy.sd
import comfy.utils
import numpy
import nodes
from comfy_extras.nodes_model_advanced import ModelSamplingSD3
from comfy_extras.nodes_wan import WanImageToVideo

sys.path.insert(0, "/run/coresome")
from creator_media import encode_mp4


ROOT = Path("/opt/coresome/models/wan2.2-i2v-a14b-fp8")
OUTPUT = Path("/workspace/phase21-2-i2v")
EXPECTED_DEVICES = globals().get("EXPECTED_DEVICES", 4)
FRAMES = QUALIFICATION_FRAMES if "QUALIFICATION_FRAMES" in globals() else 49 if EXPECTED_DEVICES >= 5 else 33
FPS = 16
STEPS = 20


def input_image(width, height):
    canvas = Image.new("RGB", (width, height), "#1b3948")
    draw = ImageDraw.Draw(canvas)
    draw.polygon([(0, height), (width // 5, height // 3), (width // 2, height), (width, height)], fill="#263741")
    draw.regular_polygon((width // 2, height // 2, min(width, height) // 7), 6, fill="#ecaf4f")
    return canvas


def write_native(decoded, target, width, height):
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


def place_blocks(transformer, front, back):
    blocks = transformer.blocks
    if len(blocks) != 40 or list(transformer.parameters(recurse=False)):
        raise RuntimeError("The denoiser does not have the expected 40-block placement layout.")
    for name, child in transformer.named_children():
        if name != "blocks":
            child.to(front)

    def move_inputs(module, args, kwargs):
        torch.cuda.set_device(back)
        converted = {key: value.to(back) if isinstance(value, torch.Tensor) else value
                     for key, value in kwargs.items()}
        return tuple(value.to(back) if isinstance(value, torch.Tensor) else value for value in args), converted

    def move_result(module, args, result):
        torch.cuda.set_device(front)
        return result.to(front)

    for index, block in enumerate(blocks):
        block.to(front if index < 20 else back)
        if index >= 20:
            block.register_forward_pre_hook(move_inputs, with_kwargs=True)
    blocks[-1].register_forward_hook(move_result)


def main():
    assert torch.cuda.device_count() == EXPECTED_DEVICES and os.statvfs(ROOT).f_flag & os.ST_RDONLY
    OUTPUT.mkdir(mode=0o700)
    devices = [torch.device("cuda", index) for index in range(EXPECTED_DEVICES)]
    if EXPECTED_DEVICES >= 5:
        high, high_tail, low, low_tail, text = devices[:5]
        decode = devices[-1]
    else:
        high, low, text, decode = devices
        high_tail = low_tail = None
    for index in range(EXPECTED_DEVICES):
        torch.cuda.reset_peak_memory_stats(index)

    def unet(stage, device, tail):
        name = f"wan2.2_i2v_{stage}_noise_14B_fp8_scaled.safetensors"
        with torch.cuda.device(device):
            offload = torch.device("cpu") if tail else device
            candidate = comfy.sd.load_diffusion_model(
                str(ROOT / "diffusion_models" / name),
                model_options={"load_device": device, "offload_device": offload}, disable_dynamic=True,
            )
            if tail:
                place_blocks(candidate.model.diffusion_model, device, tail)
            return ModelSamplingSD3().patch(candidate, 8.0)[0]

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

    snapshot("loaded")
    if high_tail:
        original_loader = management.load_models_gpu

        def load_unsharded(models, *args, **kwargs):
            remaining = [model for model in models if model.model not in (early.model, late.model)]
            if remaining:
                return original_loader(remaining, *args, **kwargs)

        management.load_models_gpu = load_unsharded

    def render(name, image, prompt, output_size, seed):
        width, height = image.size
        total_started = time.monotonic()
        with torch.cuda.device(text):
            encoder = nodes.CLIPTextEncode()
            positive = encoder.encode(clip, prompt)[0]
            negative = encoder.encode(clip, "blurry, distorted, watermark")[0]
        with torch.cuda.device(decode):
            pixels = torch.tensor(numpy.array(image), dtype=torch.float32, device=decode).unsqueeze(0) / 255.0
            positive, negative, latent = WanImageToVideo.execute(
                positive, negative, vae, width, height, FRAMES, 1, start_image=pixels,
            ).result
            latent["samples"] = latent["samples"].to(high)
            torch.cuda.synchronize(decode)
        sampler = nodes.KSamplerAdvanced()
        sampling_started = time.monotonic()
        with torch.cuda.device(high):
            rough = sampler.sample(early, "enable", seed, STEPS, 3.5, "euler", "simple",
                                   positive, negative, latent, 0, STEPS // 2, "enable")[0]
            torch.cuda.synchronize(high)
        snapshot(name + "_high")
        with torch.cuda.device(low):
            refined = sampler.sample(late, "disable", seed, STEPS, 3.5, "euler", "simple", positive, negative,
                                     {"samples": rough["samples"].to(low)}, STEPS // 2, STEPS, "disable")[0]
            torch.cuda.synchronize(low)
        sampled = time.monotonic()
        snapshot(name + "_low")
        with torch.cuda.device(decode):
            decoded = vae.decode(refined["samples"].to(decode)).cpu().reshape(-1, height, width, 3)
        snapshot(name + "_decode")
        native = OUTPUT / (name + ".mkv")
        media = OUTPUT / (name + ".mp4")
        final_frame = OUTPUT / (name + "-last.png")
        encoding = time.monotonic()
        write_native(decoded, native, width, height)
        result = encode_mp4([(native, image.size, FRAMES, FPS)], media, output_size, FPS, lambda: None,
                            continuity=final_frame)
        native.unlink()
        result.update(
            native_size=image.size, generation_seconds=round(sampled - sampling_started, 3),
            total_seconds=round(time.monotonic() - total_started, 3),
            encoding_seconds=round(time.monotonic() - encoding, 3),
            sha256=hashlib.sha256(media.read_bytes()).hexdigest(),
            final_frame_sha256=hashlib.sha256(final_frame.read_bytes()).hexdigest(),
        )
        return result, media, final_frame

    base_prompt = "Silent synthetic stop-motion, amber hexagonal lantern over a blue diorama."
    portrait_input = input_image(480, 832) if high_tail else input_image(352, 640)
    portrait_size = (468, 832) if high_tail else (342, 608)
    portrait_input.save(OUTPUT / "portrait-input.png")
    first, first_media, last_frame = render("vertical", portrait_input,
                                          base_prompt + " The camera rises slowly.", portrait_size, 19851)
    with Image.open(last_frame) as continuity:
        second, second_media, _ = render("continuation", continuity.convert("RGB"),
                                         base_prompt + " The lantern moves through mist.", portrait_size, 19852)
    combined = OUTPUT / "vertical-sequence.mp4"
    assembly = encode_mp4([(path, portrait_size, FRAMES, FPS) for path in (first_media, second_media)],
                          combined, portrait_size, FPS, lambda: None)
    landscape_size = (832, 480) if high_tail else (640, 352)
    landscape, landscape_media, _ = render("landscape", input_image(*landscape_size),
                                            base_prompt + " Track the lantern from left to right.", landscape_size, 19853)
    sensors = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split()
    metrics = {
        "visible_gpu_ids": sensors, "placement": placement, "staging_cpu_weights": "not instrumented",
        "model_load_seconds": round(load_seconds, 3), "steps": STEPS,
        "cuda_allocated_peak_bytes": [torch.cuda.max_memory_allocated(index) for index in range(EXPECTED_DEVICES)],
        "cuda_reserved_peak_bytes": [torch.cuda.max_memory_reserved(index) for index in range(EXPECTED_DEVICES)],
        "container_memory_peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
        "vertical": first, "continuation": second, "continuation_input_sha256": first["final_frame_sha256"],
        "assembly": assembly, "landscape": landscape,
        "files": {media.name: base64.b64encode(media.read_bytes()).decode() for media in (combined, landscape_media)},
    }
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(metrics))


with torch.inference_mode():
    main()
