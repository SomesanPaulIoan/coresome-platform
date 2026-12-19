#!/usr/bin/env python3
"""Run measured Phase 3D LLM and training qualifications on the real fleet."""

from __future__ import annotations

import argparse
import base64
import json
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.live_qualification import (  # noqa: E402
    ControlBridge,
    qualify_case,
)


def vllm_script(args: argparse.Namespace) -> str:
    config = {
        "gpu_count": args.gpu_count,
        "cache_id": args.cache_id,
        "served_model": args.served_model_name,
        "parallelism": args.parallelism,
        "parallel_size": args.parallel_size,
        "precision": args.precision,
        "max_model_len": args.max_model_len,
        "gpu_memory_utilization": args.gpu_memory_utilization,
        "max_num_seqs": args.max_num_seqs,
        "enforce_eager": args.enforce_eager,
        "enable_thinking": args.enable_thinking,
    }
    return r'''
import concurrent.futures
import errno
import json
import os
import secrets
import signal
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = __CONFIG_JSON__
device_count = int(CONFIG["gpu_count"])
cache_id = str(CONFIG["cache_id"])
served_model = str(CONFIG["served_model"])
model_root = Path("/opt/coresome/models") / cache_id
if not model_root.is_dir():
    raise RuntimeError("shared model cache directory is missing")
weight_files = sorted(model_root.glob("*.safetensors"))
if not weight_files:
    raise RuntimeError("shared model cache contains no safetensors weights")
writable = False
try:
    with weight_files[0].open("r+b"):
        writable = True
except OSError as error:
    if error.errno not in {errno.EROFS, errno.EACCES, errno.EPERM}:
        raise
if writable:
    raise RuntimeError("shared model weights are writable")
workspace_weights = [
    str(path)
    for root, _, files in os.walk("/workspace", followlinks=False)
    for name in files
    if name.endswith(".safetensors")
    for path in [Path(root) / name]
    if path.is_file() and not path.is_symlink()
]
if workspace_weights:
    raise RuntimeError("shared model weights were copied into customer workspace")

visible = subprocess.check_output(
    ["nvidia-smi", "-L"], text=True, timeout=20
).splitlines()
if len(visible) != device_count:
    raise RuntimeError(f"expected {device_count} visible GPUs, found {len(visible)}")

api_key = secrets.token_hex(24)
def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
    finally:
        sock.close()

parallelism = str(CONFIG["parallelism"])
parallel_size = int(CONFIG["parallel_size"])
server_command = [
    "vllm", "serve", str(model_root),
    "--served-model-name", served_model,
    "--host", "127.0.0.1", "--port", str(free_port()),
    "--api-key", api_key,
    "--dtype", str(CONFIG["precision"]),
    "--max-model-len", str(CONFIG["max_model_len"]),
    "--max-num-seqs", str(CONFIG["max_num_seqs"]),
    "--gpu-memory-utilization", str(CONFIG["gpu_memory_utilization"]),
]
port = int(server_command[server_command.index("--port") + 1])
if parallelism == "tensor_parallel":
    server_command.extend(["--tensor-parallel-size", str(parallel_size)])
elif parallelism == "pipeline_parallel":
    server_command.extend(["--pipeline-parallel-size", str(parallel_size)])
elif parallelism == "data_parallel":
    server_command.extend([
        "--data-parallel-size", str(parallel_size),
        "--data-parallel-size-local", str(parallel_size),
    ])
elif parallelism != "single":
    raise RuntimeError("unsupported parallelism mode")
if bool(CONFIG["enforce_eager"]):
    server_command.append("--enforce-eager")

log_path = Path("/workspace/vllm-phase3d-qualification.log")
log_handle = log_path.open("w", encoding="utf-8")
environment = {
    **os.environ,
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "VLLM_USAGE_SOURCE": "coresome-phase3d-qualification",
    "VLLM_LOGGING_LEVEL": "WARNING",
    "VLLM_NO_USAGE_STATS": "1",
}
started = time.perf_counter()
server = subprocess.Popen(
    server_command,
    env=environment,
    stdout=log_handle,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
base_url = f"http://127.0.0.1:{port}"
stop_monitor = threading.Event()
peak_vram_mb = {}
peak_temperature_c = 0.0
peak_power_w = 0.0
monitor_errors = []

def monitor_gpu():
    global peak_temperature_c, peak_power_w
    while not stop_monitor.is_set():
        try:
            output = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=uuid,memory.used,temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=5,
            )
            for line in output.splitlines():
                parts = [item.strip() for item in line.split(",")]
                if len(parts) != 4:
                    continue
                uuid, memory, temperature, power = parts
                peak_vram_mb[uuid] = max(
                    peak_vram_mb.get(uuid, 0), int(float(memory))
                )
                peak_temperature_c = max(
                    peak_temperature_c, float(temperature)
                )
                peak_power_w = max(peak_power_w, float(power))
        except Exception as error:
            if len(monitor_errors) < 3:
                monitor_errors.append(str(error))
        stop_monitor.wait(0.25)

monitor = threading.Thread(target=monitor_gpu, daemon=True)
monitor.start()

def request_json(path, *, method="GET", body=None, authorized=True, timeout=600):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if authorized:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(
        base_url + path, data=data, headers=headers, method=method
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))

def stream_chat(prompt, max_tokens):
    body = {
        "model": served_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "top_p": 1,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if bool(CONFIG["enable_thinking"]):
        body["chat_template_kwargs"] = {"enable_thinking": True}
    request = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    began = time.perf_counter()
    first_token_at = None
    usage = {}
    pieces = []
    with urllib.request.urlopen(request, timeout=900) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            payload_text = line[5:].strip()
            if payload_text == "[DONE]":
                break
            event = json.loads(payload_text)
            if event.get("usage"):
                usage = event["usage"]
            for choice in event.get("choices") or []:
                delta = choice.get("delta") or {}
                content = delta.get("content") or delta.get("reasoning_content") or ""
                if content:
                    if first_token_at is None:
                        first_token_at = time.perf_counter()
                    pieces.append(str(content))
    finished = time.perf_counter()
    text = "".join(pieces)
    if not text.strip():
        raise RuntimeError("vLLM returned no generated content")
    return {
        "time_to_first_token_s": (first_token_at or finished) - began,
        "total_seconds": finished - began,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or len(text.split())),
        "text": text,
    }

try:
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log_handle.flush()
            log_text = log_path.read_text(encoding="utf-8", errors="replace").replace(api_key, "[redacted]")
            raise RuntimeError(
                f"vLLM exited before ready ({server.returncode}): " + log_text[-3000:]
            )
        try:
            with urllib.request.urlopen(base_url + "/health", timeout=2) as response:
                if response.status == 200:
                    break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("timed out waiting for vLLM readiness")
    server_ready_seconds = time.perf_counter() - started

    try:
        request_json("/v1/models", authorized=False)
        unauthenticated_status = 200
    except urllib.error.HTTPError as error:
        unauthenticated_status = error.code
    if unauthenticated_status != 401:
        raise RuntimeError("vLLM API did not require authentication")
    status, model_listing = request_json("/v1/models")
    if status != 200 or served_model not in {item.get("id") for item in model_listing.get("data") or []}:
        raise RuntimeError("served model list mismatch")

    warmup = stream_chat("Reply with one short sentence about GPU memory.", 32)
    benchmark = stream_chat(
        "Explain in a clear technical paragraph how tensor parallelism distributes model layers and attention heads across multiple GPUs. Include memory, communication and scheduling tradeoffs, and finish with a short summary.",
        192,
    )
    decode_window = max(0.001, benchmark["total_seconds"] - benchmark["time_to_first_token_s"])
    decode_tps = benchmark["completion_tokens"] / decode_window
    overall_tps = benchmark["completion_tokens"] / benchmark["total_seconds"]
    prompt_tps = (
        benchmark["prompt_tokens"] / benchmark["time_to_first_token_s"]
        if benchmark["prompt_tokens"] and benchmark["time_to_first_token_s"] > 0
        else None
    )

    sustained_seconds = []
    sustained_tokens = 0
    for index in range(6):
        result = stream_chat(
            f"Write one concise Python utility function for task {index + 1} and explain its complexity in one sentence.",
            64,
        )
        sustained_seconds.append(result["total_seconds"])
        sustained_tokens += result["completion_tokens"]
    concurrent_started = time.perf_counter()
    concurrent_tokens = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(
                stream_chat,
                f"Give three practical tips for GPU workload number {index + 1}.",
                48,
            )
            for index in range(4)
        ]
        for future in futures:
            concurrent_tokens += future.result()["completion_tokens"]
    concurrent_seconds = time.perf_counter() - concurrent_started

    compute_processes = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
        text=True,
        timeout=20,
    ).splitlines()
    peak_memory = None
    for candidate in (Path("/sys/fs/cgroup/memory.peak"), Path("/sys/fs/cgroup/memory/memory.max_usage_in_bytes")):
        try:
            peak_memory = int(candidate.read_text().strip())
            break
        except Exception:
            continue
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "suite": "phase3d-vllm",
        "model_id": served_model,
        "cache_ids": [cache_id],
        "model_revision_path": str(model_root),
        "shared_checkpoint_readonly": True,
        "workspace_weight_files": len(workspace_weights),
        "gpu_count": device_count,
        "parallelism": parallelism,
        "parallel_size": parallel_size,
        "precision": CONFIG["precision"],
        "max_model_len": int(CONFIG["max_model_len"]),
        "gpu_memory_utilization": float(CONFIG["gpu_memory_utilization"]),
        "server_ready_seconds": server_ready_seconds,
        "time_to_first_token_s": benchmark["time_to_first_token_s"],
        "prompt_tokens": benchmark["prompt_tokens"],
        "prompt_tokens_per_second": prompt_tps,
        "completion_tokens": benchmark["completion_tokens"],
        "inference_seconds": benchmark["total_seconds"],
        "decode_tokens_per_second": decode_tps,
        "tokens_per_second": overall_tps,
        "warmup_seconds": warmup["total_seconds"],
        "sustained_requests": len(sustained_seconds),
        "sustained_seconds": sustained_seconds,
        "sustained_tokens_per_second": sustained_tokens / max(0.001, sum(sustained_seconds)),
        "concurrent_requests": 4,
        "concurrent_successful": 4,
        "concurrent_wall_seconds": concurrent_seconds,
        "concurrent_tokens_per_second": concurrent_tokens / max(0.001, concurrent_seconds),
        "peak_vram_mb_by_gpu": peak_vram_mb,
        "peak_temperature_c": peak_temperature_c,
        "peak_power_w": peak_power_w,
        "peak_container_memory_bytes": peak_memory,
        "unauthenticated_api_status": unauthenticated_status,
        "gpu_compute_processes": compute_processes,
        "response_preview": benchmark["text"][:500],
    }))
finally:
    stop_monitor.set()
    monitor.join(timeout=5)
    if server.poll() is None:
        os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)
            server.wait(timeout=10)
    log_handle.close()
'''.replace("__CONFIG_JSON__", repr(config))


def finetune_script(args: argparse.Namespace) -> str:
    mode = args.precision or "lora"
    return r'''
import json
import os
import subprocess

mode = __MODE_JSON__
base = "/opt/coresome/models/qwen3-0.6b"
output = "/workspace/finetune/qwen3-" + mode

def run_training(steps, resume=False):
    command = [
        "python3", "/opt/coresome/examples/finetune_lora.py",
        "--mode", mode,
        "--model-path", base,
        "--output-dir", output,
        "--max-steps", str(steps),
        "--save-steps", "4",
    ]
    if resume:
        command.extend(["--resume", "latest"])
    completed = subprocess.run(
        command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=900, check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("training command failed: " + completed.stderr[-2500:])
    marker = "CORESOME_TRAINING_RESULT="
    for line in reversed(completed.stdout.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise RuntimeError("training command returned no result marker")

first = run_training(8, resume=False)
second = run_training(12, resume=True)
checkpoints = sorted(
    name for name in os.listdir(output)
    if name.startswith("checkpoint-")
)
if not checkpoints or int(second.get("global_step") or 0) != 12:
    raise RuntimeError("training did not resume to the expected step")
if float(second.get("adapter_logit_max_difference") or 0) <= 0:
    raise RuntimeError("adapter inference produced no logit change")
processes = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True, timeout=20,
).splitlines()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "phase3d-finetune",
    "mode": mode,
    "base_model": base,
    "first_run": first,
    "resume_run": second,
    "checkpoints": checkpoints,
    "checkpoint_created": True,
    "resume_verified": True,
    "adapter_inference_verified": True,
    "gpu_compute_processes": processes,
}))
'''.replace("__MODE_JSON__", json.dumps(mode))


def audio_script() -> str:
    romanian = base64.b64encode(
        zlib.compress(
            (ROOT / "examples" / "audio" / "romanian-test.wav").read_bytes(),
            level=9,
        )
    ).decode("ascii")
    english = base64.b64encode(
        zlib.compress(
            (ROOT / "examples" / "audio" / "english-test.wav").read_bytes(),
            level=9,
        )
    ).decode("ascii")
    return r'''
import base64
import errno
import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

cache_id = "faster-whisper-large-v3"
cache_root = Path("/opt/coresome/models") / cache_id
model_file = cache_root / "model.bin"
if not model_file.is_file():
    raise RuntimeError("shared Whisper model is missing")
writable = False
try:
    with model_file.open("r+b"):
        writable = True
except OSError as error:
    if error.errno not in {errno.EROFS, errno.EACCES, errno.EPERM}:
        raise
if writable:
    raise RuntimeError("shared Whisper model is writable")

stop_monitor = threading.Event()
peak_memory_mb = [0]
def monitor_memory():
    while not stop_monitor.is_set():
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                text=True, timeout=5,
            )
            value = max(int(float(line.strip())) for line in output.splitlines() if line.strip())
            peak_memory_mb[0] = max(peak_memory_mb[0], value)
        except Exception:
            pass
        stop_monitor.wait(0.25)

monitor = threading.Thread(target=monitor_memory, daemon=True)
monitor.start()
started = time.perf_counter()
BASE = "http://127.0.0.1:8899"

def request(path, *, method="GET", body=None, timeout=300):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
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
        model = next((item for item in candidate.get("models") or [] if item.get("id") == cache_id), {})
        if candidate.get("kind") == "audio" and candidate.get("upstream_healthy") and model.get("state") == "ready":
            meta = candidate
            break
    except Exception:
        pass
    time.sleep(1)
if meta is None:
    raise RuntimeError("audio transcription application did not become ready")
application_ready_seconds = time.perf_counter() - started

input_dir = Path("/workspace/audio/input")
input_dir.mkdir(parents=True, exist_ok=True)
romanian = input_dir / "romanian.wav"
english = input_dir / "english.wav"
romanian.write_bytes(zlib.decompress(base64.b64decode(__ROMANIAN_B64__)))
english.write_bytes(zlib.decompress(base64.b64decode(__ENGLISH_B64__)))

def transcribe(name, language):
    submitted = json_request("/api/transcribe", method="POST", body={
        "model_id": cache_id,
        "language": language,
        "audio_name": name,
    }, timeout=60)
    job_id = str(submitted.get("id") or "")
    if not job_id:
        raise RuntimeError("transcription returned no job ID")
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        job = json_request(f"/api/jobs/{job_id}", timeout=15)
        if job.get("state") == "succeeded":
            return job
        if job.get("state") == "failed":
            raise RuntimeError(str(job.get("error") or "transcription failed"))
        time.sleep(0.5)
    raise RuntimeError("transcription timed out")

romanian_job = transcribe(romanian.name, "ro")
english_job = transcribe(english.name, "auto")
for job in (romanian_job, english_job):
    if not job.get("segments") or not str(job.get("text") or "").strip():
        raise RuntimeError("transcription produced no timestamped segments")
    outputs = {item.get("format"): item for item in job.get("outputs") or []}
    if set(outputs) != {"txt", "srt", "vtt"}:
        raise RuntimeError("transcription did not produce txt, srt, and vtt")
    for item in outputs.values():
        path = Path("/workspace") / item["path"].lstrip("/")
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != item.get("sha256"):
            raise RuntimeError("subtitle checksum mismatch")
    vtt = (Path("/workspace") / outputs["vtt"]["path"].lstrip("/")).read_text(encoding="utf-8")
    srt = (Path("/workspace") / outputs["srt"]["path"].lstrip("/")).read_text(encoding="utf-8")
    if not vtt.startswith("WEBVTT") or "-->" not in srt:
        raise RuntimeError("subtitle timestamp format is invalid")
if str(romanian_job.get("language") or "") != "ro":
    raise RuntimeError(f"Romanian language was not retained: {romanian_job.get('language')}")
if str(english_job.get("language") or "") != "en":
    raise RuntimeError(f"English auto-detection failed: {english_job.get('language')}")
romanian_text = str(romanian_job.get("text") or "").casefold()
if "test" not in romanian_text and "audio" not in romanian_text and "rom" not in romanian_text:
    raise RuntimeError("Romanian transcript did not contain the expected speech")

processes = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True, timeout=20,
).splitlines()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "phase3d-audio",
    "model_id": cache_id,
    "cache_ids": [cache_id],
    "shared_checkpoint_readonly": True,
    "application_ready_seconds": application_ready_seconds,
    "romanian": {
        "language": romanian_job.get("language"),
        "segments": len(romanian_job.get("segments") or []),
        "text": romanian_job.get("text"),
        "inference_seconds": romanian_job.get("inference_seconds"),
        "outputs": romanian_job.get("outputs"),
    },
    "english_auto_detect": {
        "language": english_job.get("language"),
        "language_probability": english_job.get("language_probability"),
        "segments": len(english_job.get("segments") or []),
        "text": english_job.get("text"),
        "inference_seconds": english_job.get("inference_seconds"),
        "outputs": english_job.get("outputs"),
    },
    "peak_gpu_memory_mb": peak_memory_mb[0],
    "gpu_compute_processes": processes,
}))
'''.replace("__ROMANIAN_B64__", json.dumps(romanian)).replace(
        "__ENGLISH_B64__", json.dumps(english)
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("vllm", "finetune", "audio"), required=True)
    parser.add_argument("--rig", required=True, choices=("rig1", "rig2", "rig3", "rig4"))
    parser.add_argument("--gpu-count", type=int, required=True)
    parser.add_argument("--gpu-model", action="append", dest="gpu_models", required=True)
    parser.add_argument("--gpu-uuid", action="append", dest="gpu_uuids")
    parser.add_argument("--image-ref", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--registry-digest", required=True)
    parser.add_argument("--template-id", required=True)
    parser.add_argument("--template-version", default="phase3d")
    parser.add_argument("--cuda-version", default="12.8")
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--served-model-name")
    parser.add_argument("--cache-id", action="append", dest="cache_ids")
    parser.add_argument("--parallelism", default="single", choices=("single", "tensor_parallel", "pipeline_parallel", "data_parallel"))
    parser.add_argument("--parallel-size", type=int, default=1)
    parser.add_argument("--precision", default="bfloat16")
    parser.add_argument("--max-model-len", type=int, default=2048)
    parser.add_argument("--gpu-memory-utilization", type=float, default=0.86)
    parser.add_argument("--max-num-seqs", type=int, default=8)
    parser.add_argument("--enforce-eager", action="store_true")
    parser.add_argument("--enable-thinking", action="store_true")
    parser.add_argument("--hourly-usd", type=float, required=True)
    parser.add_argument("--vcpus", type=int)
    parser.add_argument("--memory-mb", type=int)
    parser.add_argument("--storage-gb", type=int)
    parser.add_argument("--require-same-numa", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-key", type=Path, default=Path.home() / ".ssh/pcg-rig-audit-ed25519")
    parser.add_argument("--vps-key", type=Path, default=Path.home() / ".ssh/pcg-hostinger-edge-ed25519")
    parser.add_argument("--vps-host", default="100.119.169.43")
    args = parser.parse_args()
    args.served_model_name = args.served_model_name or args.model_id
    args.cache_id = (args.cache_ids or [""])[0]
    if args.suite == "vllm" and not args.cache_id:
        raise SystemExit("vLLM qualification requires --cache-id")
    if args.suite == "finetune":
        args.cache_id = args.cache_id or "qwen3-0.6b"
        args.cache_ids = [args.cache_id]
    if args.suite == "audio":
        args.cache_id = args.cache_id or "faster-whisper-large-v3"
        args.cache_ids = [args.cache_id]
    bridge = ControlBridge(args.vps_key, args.vps_host)
    started = time.time()
    evidence: dict[str, Any] = {
        "phase": "3D",
        "suite": args.suite,
        "requested_at": int(started),
        "model_id": args.model_id,
        "rig": args.rig,
        "gpu_count": args.gpu_count,
        "gpu_models": args.gpu_models,
        "gpu_uuids_requested": args.gpu_uuids,
        "parallelism": args.parallelism,
        "parallel_size": args.parallel_size,
        "precision": args.precision,
        "max_model_len": args.max_model_len,
        "hourly_usd": args.hourly_usd,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-phase3d-key-") as temporary:
            private_key = Path(temporary) / "qualification_ed25519"
            generated = Path("/usr/bin/ssh-keygen")
            import subprocess

            subprocess.run(
                [str(generated), "-q", "-t", "ed25519", "-N", "", "-f", str(private_key)],
                check=True,
            )
            public_key = Path(str(private_key) + ".pub").read_text(encoding="utf-8").strip()
            custom_script = (
                vllm_script(args)
                if args.suite == "vllm"
                else audio_script()
                if args.suite == "audio"
                else finetune_script(args)
            )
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
                require_same_numa=args.require_same_numa,
                vcpus=args.vcpus,
                memory_mb=args.memory_mb,
                storage_gb=args.storage_gb,
                model_id=args.model_id,
                model_cache_ids=args.cache_ids,
                template_version=args.template_version,
                custom_script=custom_script,
                workload_timeout_s=1800,
            )
            evidence["result"] = result
            workload = result.get("workload") or {}
            tps = float(workload.get("tokens_per_second") or 0)
            if args.suite == "vllm" and tps > 0:
                evidence["estimated_cost_per_million_generated_tokens_usd"] = (
                    args.hourly_usd * 1_000_000 / (tps * 3600)
                )
            evidence["passed"] = True
    except BaseException as error:
        evidence["passed"] = False
        evidence["error"] = str(error)[-4000:]
        evidence["error_type"] = type(error).__name__
    finally:
        bridge.close()
        evidence["finished_at"] = int(time.time())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"passed": evidence.get("passed"), "output": str(args.output)}))
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
