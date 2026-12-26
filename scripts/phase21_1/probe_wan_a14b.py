"""Internal Rig 2 FP8 component-placement experiment for the signed ComfyUI runtime."""

import base64
import collections
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import threading
from pathlib import Path

import av
import torch

sys.path.insert(0, "/opt/ComfyUI")
sys.argv[1:] = ["--gpu-only"]
import comfy.options

comfy.options.enable_args_parsing()

import comfy.model_management as management
import comfy.sd
import comfy.utils
import nodes
from comfy_extras.nodes_model_advanced import ModelSamplingSD3

sys.path.insert(0, "/run/coresome")
from creator_media import encode_mp4

candidate = Path("/opt/coresome/models/wan2.2-t2v-a14b-fp8")
shared = Path("/opt/coresome/models/wan2.2-ti2v-5b")
output_dir = Path("/workspace/phase21-1-wan-a14b")

WIDTH, HEIGHT, FRAMES, FPS = 832, 480, 49, 16
STEPS, SPLIT, SEED, SHIFT, CFG = 20, 10, 27101, 8.0, 3.5
PROMPT = (
    "An original silent stop-motion miniature. A single amber hexagonal lantern floats slowly "
    "above a moonlit teal basalt lagoon. Soft silver mist drifts left. The camera glides forward "
    "just above the water toward a dark arch, holding the lantern in frame."
)


def sensors():
    fields = "uuid,memory.used,utilization.gpu,temperature.gpu"
    rows = subprocess.check_output(
        ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
        text=True, timeout=5,
    ).splitlines()
    result = {}
    for row in rows:
        uuid, memory, utilization, temperature = (value.strip() for value in row.split(","))
        result[uuid] = {"memory_mib": int(memory), "utilization_percent": int(utilization),
                        "temperature_c": int(temperature)}
    return result


def map_parameters(net):
    weights, buffers = collections.defaultdict(collections.Counter), collections.Counter()
    for parameter in net.parameters():
        weights[str(parameter.device)][str(parameter.dtype)] += parameter.numel() * parameter.element_size()
    for buffer in net.buffers():
        buffers[str(buffer.device)] += buffer.numel() * buffer.element_size()
    return {"parameter_bytes_by_device_dtype": dict(weights), "buffer_bytes_by_device": dict(buffers)}


def load_unet(name, device):
    with torch.cuda.device(device):
        model = comfy.sd.load_diffusion_model(
            str(candidate / "diffusion_models" / name),
            model_options={"load_device": device, "offload_device": device},
            disable_dynamic=True,
        )
        return ModelSamplingSD3().patch(model, SHIFT)[0]


def sync():
    for index in range(torch.cuda.device_count()):
        torch.cuda.synchronize(index)


def monitor():
    while not finished.is_set():
        for uuid, device in sensors().items():
            observed = observed_peaks.setdefault(uuid, dict(device))
            for metric, value in device.items():
                observed[metric] = max(observed[metric], value)
            if device["temperature_c"] >= 82:
                os.kill(os.getpid(), signal.SIGTERM)
                return
        finished.wait(0.5)


def stage(name, function):
    start = time.monotonic()
    value = function()
    sync()
    durations[name] = time.monotonic() - start
    return value


with torch.inference_mode():
    assert torch.cuda.device_count() == 4 and len(sensors()) == 4
    assert management.intermediate_device().type == "cuda"
    assert os.statvfs(candidate).f_flag & os.ST_RDONLY and os.statvfs(shared).f_flag & os.ST_RDONLY
    output_dir.mkdir(mode=0o700)
    high, low, text, decode = [torch.device("cuda", index) for index in range(4)]
    durations, observed_peaks, placements = {}, {}, {}
    finished = threading.Event()
    sampler_thread = threading.Thread(target=monitor, daemon=True)
    sampler_thread.start()
    for index in range(4):
        torch.cuda.reset_peak_memory_stats(index)

    high_model = stage("high_noise_load", lambda: load_unet("wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors", high))
    low_model = stage("low_noise_load", lambda: load_unet("wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", low))
    with torch.cuda.device(text):
        clip = stage("text_encoder_load", lambda: comfy.sd.load_clip(
            [str(shared / "text_encoders" / "umt5_xxl_fp8_e4m3fn_scaled.safetensors")],
            clip_type=comfy.sd.CLIPType.WAN, model_options={"load_device": text, "offload_device": text},
            disable_dynamic=True,
        ))
    with torch.cuda.device(decode):
        def load_vae():
            vae_state, vae_metadata = comfy.utils.load_torch_file(
                str(candidate / "vae" / "wan_2.1_vae.safetensors"), return_metadata=True,
            )
            return comfy.sd.VAE(sd=vae_state, device=decode, metadata=vae_metadata)
        vae = stage("vae_load", load_vae)
    for patcher in (high_model, low_model, clip.patcher, vae.patcher):
        with torch.cuda.device(patcher.load_device):
            management.load_models_gpu([patcher], force_full_load=True)
    nets = {"high_noise": (high_model.model, high), "low_noise": (low_model.model, low),
            "text_encoder": (clip.cond_stage_model, text), "vae": (vae.first_stage_model, decode)}

    def snapshot(name):
        placements[name] = {}
        for component, (net, device) in nets.items():
            report = map_parameters(net)
            if set(report["parameter_bytes_by_device_dtype"]) != {str(device)}:
                raise RuntimeError(f"{component} has parameters outside its assigned device at {name}: {report}")
            placements[name][component] = report

    stage("load_completed", lambda: snapshot("after_load"))
    with torch.cuda.device(text):
        cond = stage("text_encode", lambda: (
            nodes.CLIPTextEncode().encode(clip, PROMPT)[0],
            nodes.CLIPTextEncode().encode(clip, "blur, clutter, distorted shapes, text, watermark")[0],
        ))
    snapshot("after_text")
    sampler = nodes.KSamplerAdvanced()
    with torch.cuda.device(high):
        latent = {"samples": torch.zeros(
            (1, 16, (FRAMES - 1) // 4 + 1, HEIGHT // 8, WIDTH // 8), device=high,
        )}
        rough = stage("high_noise_sampling", lambda: sampler.sample(
            high_model, "enable", SEED, STEPS, CFG, "euler", "simple", *cond, latent, 0, SPLIT, "enable",
        )[0])
    snapshot("after_high_noise")
    with torch.cuda.device(low):
        refined = stage("low_noise_sampling", lambda: sampler.sample(
            low_model, "disable", SEED, STEPS, CFG, "euler", "simple", *cond,
            {"samples": rough["samples"].to(low)}, SPLIT, STEPS, "disable",
        )[0])
    snapshot("after_low_noise")
    with torch.cuda.device(decode):
        decoded = stage("vae_decode", lambda: vae.decode(refined["samples"].to(decode)).cpu())
    snapshot("after_decode")
    if len(decoded.shape) == 5:
        decoded = decoded.reshape(-1, HEIGHT, WIDTH, 3)
    assert tuple(decoded.shape) == (FRAMES, HEIGHT, WIDTH, 3)

    def publish():
        intermediate = output_dir / "decoded.mkv"
        with av.open(str(intermediate), "w") as stream:
            encoder = stream.add_stream("ffv1", rate=FPS)
            encoder.width, encoder.height, encoder.pix_fmt = WIDTH, HEIGHT, "yuv420p"
            for frame in decoded:
                samples = (frame.clamp(0, 1) * 255).to(torch.uint8).numpy()
                for packet in encoder.encode(av.VideoFrame.from_ndarray(samples, format="rgb24")):
                    stream.mux(packet)
            for packet in encoder.encode():
                stream.mux(packet)
        target = output_dir / "wan-a14b.mp4"
        result = encode_mp4([(intermediate, (WIDTH, HEIGHT), FRAMES, FPS)], target,
                            (WIDTH, HEIGHT), FPS, lambda: None)
        result["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        return result, target

    result, target = stage("mp4_encoding", publish)
    finished.set()
    sampler_thread.join(timeout=6)
    if len(observed_peaks) != 4:
        raise RuntimeError("The driver did not provide samples for all four devices.")
    memory = Path("/sys/fs/cgroup/memory.peak")
    report = {
        "prompt": PROMPT, "render": result, "sampling_steps": STEPS, "noise_split_step": SPLIT,
        "sampler": "euler", "scheduler": "simple", "shift": SHIFT, "guidance": CFG, "seed": SEED,
        "elapsed_seconds": durations, "parameter_placement": placements,
        "driver_peaks_by_gpu": observed_peaks,
        "peak_cuda_allocated_bytes_by_device": [torch.cuda.max_memory_allocated(i) for i in range(4)],
        "peak_cuda_reserved_bytes_by_device": [torch.cuda.max_memory_reserved(i) for i in range(4)],
        "peak_container_memory_bytes": int(memory.read_text()),
        "gpu_peer_access_capability": [[i != j and torch.cuda.can_device_access_peer(i, j) for j in range(4)] for i in range(4)],
        "visible_gpu_ids": list(sensors()), "artifact_base64": base64.b64encode(target.read_bytes()).decode(),
    }
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(report))
