"""Measure a fully GPU-resident T2V-A14B candidate with layer sharding."""

import base64
import collections
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import av
import torch


MODEL_ROOT = Path("/opt/coresome/models")
MODEL = MODEL_ROOT / "wan2.2-t2v-a14b-fp8"
TEXT = MODEL_ROOT / "wan2.2-i2v-a14b-fp8/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
WEIGHTS = {stage: MODEL / "diffusion_models" / f"wan2.2_t2v_{stage}_noise_14B_fp8_scaled.safetensors"
           for stage in ("high", "low")}
VAE = MODEL / "vae/wan_2.1_vae.safetensors"
WIDTH, HEIGHT, FRAMES, FPS = 832, 480, 49, 16


def monitor_gpu(peaks, stop):
    while not stop.is_set():
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu", "--format=csv,noheader,nounits"],
            text=True, timeout=5,
        )
        for line in raw.splitlines():
            uuid, memory, temperature = [item.strip() for item in line.split(",")]
            peaks[uuid] = tuple(map(max, zip(peaks.get(uuid, (0, 0)), (int(memory), int(temperature)))))
        if any(temperature >= 82 for _, temperature in peaks.values()):
            os._exit(82)
        stop.wait(1)


def transfer_probe(pairs):
    size = 32 * 1024**2
    result = []
    for front, back in pairs:
        endpoints = {"source": str(front), "destination": str(back)}
        if min(torch.cuda.mem_get_info(front)[0], torch.cuda.mem_get_info(back)[0]) < 4 * size:
            result.append({**endpoints, "state": "insufficient_test_headroom"})
            continue
        source = torch.empty(size, dtype=torch.uint8, device=front)
        target = torch.empty(size, dtype=torch.uint8, device=back)
        target.copy_(source)
        torch.cuda.synchronize(back)
        started = time.monotonic()
        for _ in range(8):
            target.copy_(source)
            torch.cuda.synchronize(back)
        rate = 8 * size / (time.monotonic() - started) / 1024**2
        result.append({**endpoints, "bytes_per_copy": size, "synchronous_copy_mib_per_second": round(rate, 1)})
    return result


def benchmark(root, peaks):
    assert torch.cuda.device_count() == EXPECTED_DEVICES
    assert all(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY for path in (*WEIGHTS.values(), VAE, TEXT))
    for name, source in MODULES.items():
        (root / f"{name}.py").write_text(source)
    sys.argv[1:] = ["--gpu-only"]
    sys.path[:0] = [str(root), "/opt/ComfyUI"]
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.model_management as management
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3
    from creator_media import encode_mp4
    from creator_wan_i2v import place_blocks

    gpus = [torch.device("cuda", ordinal) for ordinal in range(EXPECTED_DEVICES)]
    high, high_tail, low, low_tail, encoder = gpus[:5]
    decode = gpus[-1]
    runtime = {}
    placements = {}
    started = time.monotonic()

    def unet(stage, front, back):
        with torch.cuda.device(front):
            model = comfy.sd.load_diffusion_model(
                str(WEIGHTS[stage]), model_options={"load_device": front, "offload_device": torch.device("cpu")},
                disable_dynamic=True,
            )
            place_blocks(torch, model.model.diffusion_model, front, back)
            return ModelSamplingSD3().patch(model, 8.0)[0]

    early, late = unet("high", high, high_tail), unet("low", low, low_tail)
    with torch.cuda.device(encoder):
        clip = comfy.sd.load_clip([str(TEXT)], clip_type=comfy.sd.CLIPType.WAN, disable_dynamic=True,
                                  model_options={"load_device": encoder, "offload_device": encoder})
    with torch.cuda.device(decode):
        state, metadata = comfy.utils.load_torch_file(str(VAE), return_metadata=True)
        vae = comfy.sd.VAE(sd=state, device=decode, metadata=metadata)
    for model in (clip.patcher, vae.patcher):
        with torch.cuda.device(model.load_device):
            management.load_models_gpu([model], force_full_load=True)

    unsharded_loader = management.load_models_gpu

    def load_unsharded(models, *args, **kwargs):
        remaining = [model for model in models if model.model not in (early.model, late.model)]
        if remaining:
            return unsharded_loader(remaining, *args, **kwargs)

    management.load_models_gpu = load_unsharded
    networks = {
        "high_noise": (early.model, {high, high_tail}), "low_noise": (late.model, {low, low_tail}),
        "text_encoder": (clip.cond_stage_model, {encoder}), "vae": (vae.first_stage_model, {decode}),
    }

    def record(stage):
        for gpu in gpus:
            torch.cuda.synchronize(gpu)
        snapshot = {}
        for name, (module, expected) in networks.items():
            weights = collections.Counter()
            for param in module.parameters():
                weights[param.device] += param.numel() * param.element_size()
            if weights.keys() != expected:
                raise RuntimeError(f"Wan {name} lost GPU residency during {stage}.")
            snapshot[name] = {str(device): size for device, size in weights.items()}
        placements[stage] = snapshot
        runtime[stage] = round(time.monotonic() - started, 3)

    record("loaded")
    with torch.cuda.device(encoder):
        text = nodes.CLIPTextEncode()
        positive = text.encode(clip, PROMPT)[0]
        negative = text.encode(clip, NEGATIVE)[0]
    record("text_encoded")
    sampler = nodes.KSamplerAdvanced()
    with torch.cuda.device(high):
        latent = {"samples": torch.zeros((1, 16, (FRAMES - 1) // 4 + 1, HEIGHT // 8, WIDTH // 8), device=high)}
        rough = sampler.sample(early, "enable", SEED, 20, 3.5, "euler", "simple", positive, negative,
                               latent, 0, 10, "enable")[0]
    record("high_denoised")
    with torch.cuda.device(low):
        refined = sampler.sample(late, "disable", SEED, 20, 3.5, "euler", "simple", positive, negative,
                                 {"samples": rough["samples"].to(low)}, 10, 20, "disable")[0]
    record("low_denoised")
    with torch.cuda.device(decode):
        pixels = vae.decode(refined["samples"].to(decode)).cpu().reshape(-1, HEIGHT, WIDTH, 3)
    record("decoded")
    if len(pixels) != FRAMES:
        raise RuntimeError("Unexpected native frame count.")
    native = root / "native.mkv"
    with av.open(str(native), "w") as container:
        stream = container.add_stream("ffv1", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        stream.codec_context.thread_count = 2
        for frame in pixels:
            picture = av.VideoFrame.from_ndarray((frame.clamp(0, 1) * 255).to(torch.uint8).numpy(), format="rgb24")
            for packet in stream.encode(picture):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    artifact = root / "sample.mp4"
    video = encode_mp4([(native, (WIDTH, HEIGHT), FRAMES, FPS)], artifact, (832, 468), FPS, lambda: None)
    with av.open(str(artifact)) as decoded:
        assert sum(1 for _ in decoded.decode(video=0)) == FRAMES
    payload = artifact.read_bytes()
    elapsed = round(time.monotonic() - started, 3)
    driver_peaks = dict(peaks)
    peaked = [torch.cuda.max_memory_reserved(i) for i in range(len(gpus))]
    transfers = transfer_probe(((high, high_tail), (low, low_tail)))
    return {"elapsed_seconds": elapsed, "timings_from_start": runtime,
            "parameter_bytes_by_stage_and_gpu": placements, "width": WIDTH, "height": HEIGHT, "frames": FRAMES,
            "fps": FPS, "steps": 20, "seed": SEED, "output": video,
            "peer_access": [[torch.cuda.can_device_access_peer(i, j) if i != j else None
                             for j in range(len(gpus))] for i in range(len(gpus))],
            "gpu_peak_reserved_bytes": peaked, "post_render_pcie_transfer_probe": transfers,
            "container_peak_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            "visible_gpu_ids": list(driver_peaks), "gpu_peak_mib_and_celsius": list(driver_peaks.values()),
            "sha256": hashlib.sha256(payload).hexdigest(), "artifact": base64.b64encode(payload).decode("ascii")}


def main():
    peaks = {}
    stop = threading.Event()
    monitor = threading.Thread(target=monitor_gpu, args=(peaks, stop), daemon=True)
    monitor.start()
    try:
        with tempfile.TemporaryDirectory(prefix="wan-t2v-split-", dir="/workspace") as path, torch.inference_mode():
            result = benchmark(Path(path), peaks)
    finally:
        stop.set()
        monitor.join(timeout=6)
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(result))


main()
