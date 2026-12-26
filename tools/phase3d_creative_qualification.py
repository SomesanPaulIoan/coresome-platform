#!/usr/bin/env python3
"""Qualify FLUX.2 Klein image and Wan 2.2 video workflows live."""

from __future__ import annotations

import argparse
import base64
import json
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.live_qualification import HOSTS, ControlBridge, qualify_case, run, ssh_base  # noqa: E402


CREATIVE_PERSISTENCE_PROBE = r'''
import hashlib
import json
import urllib.request
from pathlib import Path

with urllib.request.urlopen("http://127.0.0.1:8899/api/meta", timeout=10) as response:
    meta = json.load(response)
if not meta.get("upstream_healthy") or not any(
    model.get("id") == meta.get("selected_model_id")
    and model.get("state") == "ready" and model.get("source") == "shared-cache"
    for model in meta.get("models", [])
):
    raise RuntimeError("guided application is not ready")
root = Path("/workspace/ComfyUI/output")
outputs = {}
for file in sorted(root.rglob("*")):
    if file.is_file() and file.suffix.lower() in {".png", ".jpg", ".jpeg", ".webm", ".mp4"}:
        with file.open("rb") as handle:
            outputs[str(file.relative_to(root))] = hashlib.file_digest(handle, "sha256").hexdigest()
if not outputs:
    raise RuntimeError("qualification has no generated outputs to reconnect to")
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({"outputs": outputs}))
'''


CREATIVE_RUNTIME_PROBE = r'''
import json
import re
import subprocess
import sys

instance_id = sys.argv[1]
containers = subprocess.check_output(
    ["docker", "ps", "--filter", f"label=coresome.instance.id={instance_id}", "--format", "{{.ID}}"],
    text=True, timeout=10,
).split()
if len(containers) != 1:
    raise RuntimeError("expected exactly one running canary container")
result = subprocess.run(
    ["docker", "logs", "--tail", "500", containers[0]], check=True, capture_output=True,
    text=True, timeout=12,
)
lines = (result.stdout + "\n" + result.stderr).splitlines()
placements = set()
offloaded = []
for line in lines:
    placement = re.search(
        r"(CLIP/text encoder model|VAE) load device: (cuda:\d+|cpu), offload device: (cuda:\d+|cpu),",
        line,
    )
    if placement:
        placements.add(placement.groups())
    partial = re.search(r"loaded partially; .*?(\d+(?:\.\d+)?) MB offloaded", line)
    if partial:
        offloaded.append(float(partial.group(1)))
print(json.dumps({
    "source": "ComfyUI runtime log, final 500 lines",
    "component_device_configuration": [
        {"component": component, "load_device": load, "offload_device": offload}
        for component, load, offload in sorted(placements)
    ],
    "partial_load_count": len(offloaded),
    "peak_reported_offloaded_weight_mib": max(offloaded, default=None),
    "complete_load_messages": sum("loaded completely;" in line for line in lines),
}))
'''


def creative_runtime_diagnostics(rig: str, audit_key: Path, instance_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"inst-[a-f0-9-]{36}", instance_id):
        raise ValueError("unexpected canary instance identity")
    command = ["sudo", "-n", "python3", "-", instance_id]
    if rig != "rig2":
        user, host = HOSTS[rig]
        command = ssh_base(audit_key, user, host) + [shlex.join(command)]
    try:
        return json.loads(run(command, input_text=CREATIVE_RUNTIME_PROBE, timeout=30))
    except (OSError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError):
        return {"source": "ComfyUI runtime log", "state": "unavailable"}


CREATIVE_MONITOR = r'''
import base64
import io
import signal

from PIL import Image

stop_monitor = threading.Event()
peaks = {"memory_mib": 0, "utilization_percent": 0, "temperature_c": 0}
samples = 0

def monitor_gpu():
    global samples
    while not stop_monitor.is_set():
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu,temperature.gpu",
                 "--format=csv,noheader,nounits"],
                text=True, timeout=5,
            )
            sample = [int(value) for value in output.strip().split(",")]
            if len(sample) != len(peaks):
                raise ValueError("the creative probe expects exactly one GPU")
            for name, value in zip(peaks, sample):
                peaks[name] = max(peaks[name], value)
            samples += 1
            if peaks["temperature_c"] >= 82:
                os.kill(os.getpid(), signal.SIGTERM)
                return
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        stop_monitor.wait(0.5)

monitor = threading.Thread(target=monitor_gpu, daemon=True)
monitor.start()

def measurements():
    if not samples or not peaks["memory_mib"]:
        raise RuntimeError("no allocated GPU memory was observed")
    memory_peak = Path("/sys/fs/cgroup/memory.peak")
    group = Path("/sys/fs/cgroup")
    cpu_quota, cpu_period = (group / "cpu.max").read_text().split()
    memory_events = dict(line.split() for line in (group / "memory.events").read_text().splitlines())
    if int(memory_events["oom_kill"]):
        raise RuntimeError("an application process was killed by the memory limit")
    workspace = os.statvfs("/workspace")
    return {
        "peak_gpu_memory_mb": peaks["memory_mib"],
        "peak_gpu_driver_utilization_percent": peaks["utilization_percent"],
        "peak_gpu_temperature_c": peaks["temperature_c"],
        "peak_container_memory_bytes": int(memory_peak.read_text()) if memory_peak.is_file() else None,
        "gpu_samples": samples,
        "visible_gpu_ids": subprocess.check_output(
            ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
            text=True, timeout=5,
        ).split(),
        "cgroup_vcpus": int(cpu_quota) / int(cpu_period),
        "cgroup_memory_limit_bytes": int((group / "memory.max").read_text()),
        "cgroup_oom_kills": int(memory_events["oom_kill"]),
        "workspace_filesystem_bytes": workspace.f_frsize * workspace.f_blocks,
    }

def preview(image):
    image = image.convert("RGB")
    image.thumbnail((640, 640))
    with io.BytesIO() as output:
        image.save(output, format="JPEG", quality=88)
        return base64.b64encode(output.getvalue()).decode("ascii")
'''


def flux2_script(capture_preview: bool = False, repeat_first: bool = False) -> str:
    return r'''
import errno
import hashlib
import json
import os
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

cache_id = "flux2-klein-4b-fp8"
cache_root = Path("/opt/coresome/models") / cache_id
required = (
    "diffusion_models/flux-2-klein-4b-fp8.safetensors",
    "text_encoders/qwen_3_4b.safetensors",
    "vae/flux2-vae.safetensors",
)
for relative in required:
    path = cache_root / relative
    if not path.is_file():
        raise RuntimeError(f"shared FLUX.2 cache file is missing: {relative}")
writable = False
try:
    with (cache_root / required[0]).open("r+b"):
        writable = True
except OSError as error:
    if error.errno not in {errno.EROFS, errno.EACCES, errno.EPERM}:
        raise
if writable:
    raise RuntimeError("shared FLUX.2 weights are writable")

__MONITOR__
started = time.perf_counter()
BASE = "http://127.0.0.1:8899"

def request(path, *, method="GET", body=None, timeout=300):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    relative = path if str(path).startswith("/") else "/" + str(path)
    req = urllib.request.Request(BASE + relative, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:1000]
        raise RuntimeError(f"application {method} {path} HTTP {error.code}: {detail}") from error

def json_request(path, **kwargs):
    return json.loads(request(path, **kwargs).decode("utf-8"))

meta = None
deadline = time.monotonic() + 300
while time.monotonic() < deadline:
    try:
        candidate = json_request("/api/meta", timeout=5)
        model = next((item for item in candidate.get("models") or [] if item.get("id") == "flux2-klein-4b"), {})
        if candidate.get("upstream_healthy") and model.get("state") == "ready" and model.get("source") == "shared-cache":
            meta = candidate
            break
    except Exception:
        pass
    time.sleep(1)
if meta is None:
    raise RuntimeError("FLUX.2 Klein application did not become ready")
application_ready_seconds = time.perf_counter() - started

def run_job(body, timeout=1800):
    submitted = json_request("/api/generate", method="POST", body=body, timeout=60)
    job_id = str(submitted.get("id") or "")
    if not job_id:
        raise RuntimeError("FLUX.2 job identifier is missing")
    started_at = time.perf_counter()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = json_request(f"/api/jobs/{job_id}", timeout=15)
        if job.get("state") == "succeeded":
            return job, time.perf_counter() - started_at
        if job.get("state") == "failed":
            raise RuntimeError(str(job.get("error") or "FLUX.2 generation failed"))
        time.sleep(0.5)
    raise RuntimeError("FLUX.2 generation timed out")

def png_payload(job, expected_size):
    outputs = job.get("outputs") or []
    if not outputs:
        raise RuntimeError("FLUX.2 returned no output")
    payload = request(str(outputs[0]["url"]))
    if payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("FLUX.2 output is not a PNG")
    width, height = struct.unpack(">II", payload[16:24])
    if (width, height) != expected_size:
        raise RuntimeError(f"FLUX.2 returned {width}x{height}, expected {expected_size}")
    with Image.open(io.BytesIO(payload)) as decoded:
        decoded.load()
    return payload, {
        "width": width,
        "height": height,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }

prompt = "A cinematic alpine research observatory at sunrise, realistic glass and concrete architecture, distant snowy peaks, fine natural detail"
fast_settings = {
    "model_id": "flux2-klein-4b", "workflow": "text_to_image", "prompt": prompt,
    "width": 1024, "height": 1024, "steps": 4, "seed": 31001,
}
fast_job, fast_seconds = run_job(fast_settings)
fast_bytes, fast_result = png_payload(fast_job, (1024, 1024))
warm_first = None
if __REPEAT_FIRST__:
    warm_job, warm_seconds = run_job({**fast_settings, "seed": 31005})
    _, warm_result = png_payload(warm_job, (1024, 1024))
    if warm_result["sha256"] == fast_result["sha256"]:
        raise RuntimeError("FLUX.2 warm probe reused the previous image")
    warm_first = {"steps": 4, "seconds": warm_seconds, **warm_result}
balanced_job, balanced_seconds = run_job({
    "model_id": "flux2-klein-4b", "workflow": "text_to_image", "prompt": prompt,
    "width": 1344, "height": 768, "steps": 8, "seed": 31002,
})
_, balanced_result = png_payload(balanced_job, (1344, 768))
high_job, high_seconds = run_job({
    "model_id": "flux2-klein-4b", "workflow": "text_to_image", "prompt": prompt,
    "width": 768, "height": 1344, "steps": 12, "seed": 31003,
})
_, high_result = png_payload(high_job, (768, 1344))

input_dir = Path("/workspace/ComfyUI/input")
input_dir.mkdir(parents=True, exist_ok=True)
source = input_dir / "flux2-edit-source.png"
source.write_bytes(fast_bytes)
edit_job, edit_seconds = run_job({
    "model_id": "flux2-klein-4b", "workflow": "image_to_image",
    "image_name": source.name,
    "prompt": "Keep the composition and lighting, but make the observatory dome copper green and add warm windows.",
    "width": 1024, "height": 1024, "steps": 4, "seed": 31004,
})
_, edit_result = png_payload(edit_job, (1024, 1024))
if edit_result["sha256"] == fast_result["sha256"]:
    raise RuntimeError("FLUX.2 edit returned the unchanged source image")

workspace_model_bytes = 0
for root, _, files in os.walk("/workspace/ComfyUI/models", followlinks=False):
    for name in files:
        path = Path(root) / name
        if path.is_file() and not path.is_symlink():
            workspace_model_bytes += path.stat().st_size
if workspace_model_bytes > 64 * 1024**2:
    raise RuntimeError("FLUX.2 shared weights were copied into the customer workspace")
processes = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True, timeout=20,
).splitlines()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "phase3d-flux2-klein-4b",
    "model_id": "flux2-klein-4b",
    "cache_id": cache_id,
    "shared_source": "shared-cache",
    "shared_checkpoint_readonly": True,
    "workspace_model_bytes": workspace_model_bytes,
    "application_ready_seconds": application_ready_seconds,
    "presets": {
        "fast": {"steps": 4, "seconds": fast_seconds, **fast_result},
        "balanced": {"steps": 8, "seconds": balanced_seconds, **balanced_result},
        "high": {"steps": 12, "seconds": high_seconds, **high_result},
    },
    "image_edit": {"steps": 4, "seconds": edit_seconds, **edit_result},
    "warm_first_preset": warm_first,
    **measurements(),
    "preview_jpeg_base64": preview(Image.open(io.BytesIO(fast_bytes))) if __PREVIEW__ else None,
    "gpu_compute_processes": processes,
}))
'''.replace("__MONITOR__", CREATIVE_MONITOR).replace("__PREVIEW__", repr(capture_preview)).replace(
    "__REPEAT_FIRST__", repr(repeat_first)
)


def wan22_script(
    include_720p: bool, capture_preview: bool = False, capture_video: bool = False,
    repeat_first: bool = False,
) -> str:
    return r'''
import errno
import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import av
from PIL import Image, ImageDraw

cache_id = "wan2.2-ti2v-5b"
cache_root = Path("/opt/coresome/models") / cache_id
for relative in (
    "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
    "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
    "vae/wan2.2_vae.safetensors",
):
    if not (cache_root / relative).is_file():
        raise RuntimeError(f"shared Wan 2.2 cache file is missing: {relative}")
writable = False
try:
    with (cache_root / "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors").open("r+b"):
        writable = True
except OSError as error:
    if error.errno not in {errno.EROFS, errno.EACCES, errno.EPERM}:
        raise
if writable:
    raise RuntimeError("shared Wan 2.2 weights are writable")

__MONITOR__
started = time.perf_counter()
BASE = "http://127.0.0.1:8899"

def request(path, *, method="GET", body=None, timeout=300):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    relative = path if str(path).startswith("/") else "/" + str(path)
    req = urllib.request.Request(BASE + relative, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:1000]
        raise RuntimeError(f"application {method} {path} HTTP {error.code}: {detail}") from error

def json_request(path, **kwargs):
    return json.loads(request(path, **kwargs).decode("utf-8"))

meta = None
deadline = time.monotonic() + 300
while time.monotonic() < deadline:
    try:
        candidate = json_request("/api/meta", timeout=5)
        model = next((item for item in candidate.get("models") or [] if item.get("id") == "wan22-ti2v-5b"), {})
        if candidate.get("upstream_healthy") and model.get("state") == "ready" and model.get("source") == "shared-cache":
            meta = candidate
            break
    except Exception:
        pass
    time.sleep(1)
if meta is None:
    raise RuntimeError("Wan 2.2 application did not become ready")
application_ready_seconds = time.perf_counter() - started

def run_job(body, timeout=2400):
    submitted = json_request("/api/generate", method="POST", body=body, timeout=60)
    job_id = str(submitted.get("id") or "")
    if not job_id:
        raise RuntimeError("Wan 2.2 job identifier is missing")
    started_at = time.perf_counter()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = json_request(f"/api/jobs/{job_id}", timeout=15)
        if job.get("state") == "succeeded":
            return job, time.perf_counter() - started_at
        if job.get("state") == "failed":
            raise RuntimeError(str(job.get("error") or "Wan 2.2 generation failed"))
        time.sleep(1)
    raise RuntimeError("Wan 2.2 generation timed out")

def video_result(job, expected_size, capture_preview=False, capture_video=False):
    outputs = job.get("outputs") or []
    if not outputs:
        raise RuntimeError("Wan 2.2 returned no output")
    payload = request(str(outputs[0]["url"]), timeout=300)
    local = Path("/workspace") / outputs[0]["filename"]
    local.write_bytes(payload)
    with av.open(str(local)) as container:
        if container.streams.audio:
            raise RuntimeError("expected a silent creative video")
        stream = container.streams.video[0]
        frames = 0
        decoded_size = None
        frame_preview = None
        for frame in container.decode(video=0):
            frames += 1
            decoded_size = (int(frame.width), int(frame.height))
            if capture_preview and frames == 25:
                frame_preview = preview(frame.to_image())
        duration = float(container.duration / 1_000_000) if container.duration else 0.0
    if decoded_size != expected_size:
        raise RuntimeError(f"Wan 2.2 decoded {decoded_size}, expected {expected_size}")
    return {
        "filename": outputs[0]["filename"],
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "width": decoded_size[0],
        "height": decoded_size[1],
        "frames": frames,
        "duration_seconds": duration,
        "codec": stream.codec_context.name,
        "preview_jpeg_base64": frame_preview,
        "video_base64": base64.b64encode(payload).decode("ascii") if capture_video and len(payload) <= 2 * 1024**2 else None,
    }

t2v_settings = {
    "model_id": "wan22-ti2v-5b", "workflow": "text_to_video",
    "prompt": "A red tram glides through a rainy European city at dusk, reflections on wet cobblestones, cinematic motion, natural detail",
    "negative_prompt": "blurry, low quality, distorted, watermark, text",
    "width": 832, "height": 480, "length": 49, "steps": 20, "cfg": 5.0, "seed": 32001,
}
t2v_job, t2v_seconds = run_job(t2v_settings)
t2v = video_result(t2v_job, (832, 480), __PREVIEW__, __VIDEO__)
frame_preview = t2v.pop("preview_jpeg_base64")
if t2v["frames"] < 49:
    raise RuntimeError(f"Wan 2.2 text-to-video decoded only {t2v['frames']} frames")
warm_first = None
if __REPEAT_FIRST__:
    warm_job, warm_seconds = run_job({**t2v_settings, "seed": 32004})
    warm_result = video_result(warm_job, (832, 480))
    if warm_result["frames"] != 49 or warm_result["sha256"] == t2v["sha256"]:
        raise RuntimeError("Wan 2.2 warm probe did not produce a new decodable video")
    warm_first = {"steps": 20, "seconds": warm_seconds, **warm_result}

input_dir = Path("/workspace/ComfyUI/input")
input_dir.mkdir(parents=True, exist_ok=True)
source = input_dir / "wan22-start.png"
image = Image.new("RGB", (832, 480))
draw = ImageDraw.Draw(image)
for y in range(480):
    draw.line((0, y, 832, y), fill=(20 + y // 4, 45 + y // 5, 90 + y // 6))
draw.rectangle((315, 160, 515, 360), fill=(205, 95, 55))
draw.ellipse((365, 100, 465, 160), fill=(235, 205, 140))
image.save(source)
i2v_job, i2v_seconds = run_job({
    "model_id": "wan22-ti2v-5b", "workflow": "image_to_video",
    "image_name": source.name,
    "prompt": "Animate the scene with a slow orbital camera move, falling rain and passing city lights",
    "negative_prompt": "blurry, low quality, distorted, watermark, text",
    "width": 832, "height": 480, "length": 49, "steps": 16, "cfg": 5.0, "seed": 32002,
})
i2v = video_result(i2v_job, (832, 480))
if i2v["frames"] < 49:
    raise RuntimeError(f"Wan 2.2 image-to-video decoded only {i2v['frames']} frames")

high = None
if bool(__INCLUDE_720P__):
    high_job, high_seconds = run_job({
        "model_id": "wan22-ti2v-5b", "workflow": "text_to_video",
        "prompt": "A quiet mountain lake at dawn, mist drifting over pine trees, realistic water reflections, cinematic camera",
        "negative_prompt": "blurry, low quality, distorted, watermark, text",
        "width": 1280, "height": 704, "length": 25, "steps": 12, "cfg": 5.0, "seed": 32003,
    })
    high_video = video_result(high_job, (1280, 704))
    if high_video["frames"] != 25:
        raise RuntimeError("Wan 2.2 high-resolution probe did not decode exactly 25 frames")
    high = {"seconds": high_seconds, "steps": 12, **high_video}

workspace_model_bytes = 0
for root, _, files in os.walk("/workspace/ComfyUI/models", followlinks=False):
    for name in files:
        path = Path(root) / name
        if path.is_file() and not path.is_symlink():
            workspace_model_bytes += path.stat().st_size
if workspace_model_bytes > 64 * 1024**2:
    raise RuntimeError("Wan 2.2 shared weights were copied into the customer workspace")

processes = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True, timeout=20,
).splitlines()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "phase3d-wan22-ti2v-5b",
    "model_id": "wan22-ti2v-5b",
    "cache_id": cache_id,
    "shared_source": "shared-cache",
    "shared_checkpoint_readonly": True,
    "workspace_model_bytes": workspace_model_bytes,
    "application_ready_seconds": application_ready_seconds,
    "text_to_video": {"seconds": t2v_seconds, "steps": 20, **t2v},
    "image_to_video": {"seconds": i2v_seconds, "steps": 16, **i2v},
    "high_resolution": high,
    "warm_first_preset": warm_first,
    **measurements(),
    "preview_jpeg_base64": frame_preview,
    "gpu_compute_processes": processes,
}))
'''.replace("__MONITOR__", CREATIVE_MONITOR).replace(
    "__INCLUDE_720P__", repr(include_720p)
).replace("__PREVIEW__", repr(capture_preview)).replace("__VIDEO__", repr(capture_video)).replace(
    "__REPEAT_FIRST__", repr(repeat_first)
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("flux2", "wan22"), required=True)
    parser.add_argument("--rig", required=True, choices=("rig1", "rig2", "rig3", "rig4"))
    parser.add_argument("--gpu-model", action="append", dest="gpu_models", required=True)
    parser.add_argument("--gpu-uuid", action="append", dest="gpu_uuids")
    parser.add_argument("--gpu-count", type=int, default=1)
    parser.add_argument("--image-ref", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--registry-digest", required=True)
    parser.add_argument("--template-id", required=True)
    parser.add_argument("--template-version", default="phase3d")
    parser.add_argument("--cuda-version", default="12.8")
    parser.add_argument("--include-720p", action="store_true")
    parser.add_argument("--preview-output", type=Path)
    parser.add_argument("--video-output", type=Path)
    parser.add_argument("--repeat-first", action="store_true", help="Repeat the first preset with a new seed on the warm process")
    parser.add_argument("--verify-stop-start", action="store_true", help="Reconnect and verify generated files after Stop and Start")
    parser.add_argument("--vcpus", type=int)
    parser.add_argument("--memory-mb", type=int)
    parser.add_argument("--storage-gb", type=int)
    parser.add_argument("--hourly-usd", type=float, default=0.35)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-key", type=Path, default=Path.home() / ".ssh/pcg-rig-audit-ed25519")
    parser.add_argument("--vps-key", type=Path, default=Path.home() / ".ssh/pcg-hostinger-edge-ed25519")
    parser.add_argument("--vps-host", default="100.119.169.43")
    args = parser.parse_args()
    if args.gpu_count != 1:
        parser.error("these guided creative workflows are single-GPU qualifications")
    if args.video_output and args.suite != "wan22":
        parser.error("--video-output is only available for the Wan workflow")
    if args.suite == "flux2":
        model_id = "comfyui-image-flux2-klein-4b"
        cache_id = "flux2-klein-4b-fp8"
    else:
        model_id = "comfyui-video-wan22-ti2v-5b"
        cache_id = "wan2.2-ti2v-5b"
    manifest = json.loads((ROOT / "models/cache" / f"{cache_id}.json").read_bytes())
    bridge = ControlBridge(args.vps_key, args.vps_host)
    evidence: dict[str, Any] = {
        "phase": "3D",
        "suite": "phase3d-" + args.suite,
        "requested_at": int(time.time()),
        "model_id": model_id,
        "rig": args.rig,
        "gpu_count": args.gpu_count,
        "gpu_models": args.gpu_models,
        "gpu_uuids_requested": args.gpu_uuids,
        "cache_id": cache_id,
        "hourly_usd": args.hourly_usd,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-phase3d-key-") as temporary:
            private_key = Path(temporary) / "qualification_ed25519"
            subprocess.run(
                ["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(private_key)],
                check=True,
            )
            public_key = Path(str(private_key) + ".pub").read_text(encoding="utf-8").strip()
            result = qualify_case(
                bridge,
                args.audit_key,
                private_key,
                public_key,
                image_ref=args.image_ref,
                image_id=args.image_id,
                registry_digest=args.registry_digest,
                template_id=args.template_id,
                suite="phase3d-" + args.suite,
                rig=args.rig,
                gpu_models=args.gpu_models,
                gpu_count=args.gpu_count,
                exact_gpu_uuids=args.gpu_uuids,
                cuda_version=args.cuda_version,
                require_same_numa=args.rig in ("rig3", "rig4"),
                vcpus=args.vcpus,
                memory_mb=args.memory_mb,
                storage_gb=args.storage_gb,
                model_id=model_id,
                model_cache_ids=[cache_id],
                model_cache_revisions={cache_id: manifest["revision"]},
                template_version=args.template_version,
                custom_script=(
                    flux2_script(bool(args.preview_output), args.repeat_first)
                    if args.suite == "flux2"
                    else wan22_script(args.include_720p, bool(args.preview_output), bool(args.video_output), args.repeat_first)
                ),
                workload_timeout_s=600,
                workload_diagnostics=creative_runtime_diagnostics,
                persistent_output_probe=CREATIVE_PERSISTENCE_PROBE if args.verify_stop_start else None,
            )
            samples = result["workload"]
            resources = result["requested_resources"]
            if (
                samples.pop("visible_gpu_ids") != result["gpu_uuids"]
                or samples["cgroup_vcpus"] != resources["vcpus"]
                or samples["cgroup_memory_limit_bytes"] != resources["memory_mb"] * 1024**2
            ):
                raise RuntimeError("the creative workload did not receive its exact GPU and included package")
            samples["exact_gpu_and_compute_limits"] = True
            encoded = result["workload"].pop("preview_jpeg_base64")
            if args.preview_output:
                if not encoded:
                    raise RuntimeError("no preview was captured")
                args.preview_output.parent.mkdir(parents=True, exist_ok=True)
                args.preview_output.write_bytes(base64.b64decode(encoded, validate=True))
            if args.suite == "wan22":
                video = samples["text_to_video"].pop("video_base64")
                if args.video_output:
                    if not video:
                        raise RuntimeError("no video under the evidence size limit was captured")
                    args.video_output.parent.mkdir(parents=True, exist_ok=True)
                    args.video_output.write_bytes(base64.b64decode(video, validate=True))
            evidence["result"] = result
            evidence["passed"] = True
    except BaseException as error:
        evidence["passed"] = False
        evidence["error"] = str(error)[-4000:]
        evidence["error_type"] = type(error).__name__
    finally:
        bridge.close()
        evidence["finished_at"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"passed": evidence.get("passed"), "output": str(args.output)}))
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
