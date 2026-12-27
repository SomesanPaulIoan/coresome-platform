#!/usr/bin/env python3
"""Exercise the real managed engine and fixed inference bridge on exact signed GPU profiles."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.inference_profiles import PROFILES, REGISTRY_DIGEST
from scripts.phase23.qualify_vllm_remediation import SCOPES as TP2_SCOPES
from tools.live_qualification import ControlBridge, qualify_case, request_ok


SCOPES = {
    **TP2_SCOPES,
    "single": ("rig2", "NVIDIA GeForce RTX 4090", "deepseek-r1-distill-qwen-7b", 2048),
    "large": ("rig2", "NVIDIA GeForce RTX 4090", "qwen2.5-72b-instruct-awq", 4096),
}

TRANSPORT = r"""
import json
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPException, HTTPResponse
from pathlib import Path


@contextmanager
def bridge(path, payload=None):
    if payload is None:
        method, body = "GET", b""
    else:
        method, body = "POST", json.dumps(payload).encode()
    wire = (
        f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8899\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    ).encode() + body
    process = subprocess.Popen(
        ["/usr/bin/python3", "-I", "/run/coresome/application_bridge.py"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )

    class PipeSocket:
        def makefile(self, _mode):
            return process.stdout

    try:
        process.stdin.write(wire)
        process.stdin.flush()
        with HTTPResponse(PipeSocket()) as response:
            response.begin()
            yield response
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        process.stdin.close()
        process.stdout.close()


def wait_models(seconds):
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        try:
            with bridge("/v1/models") as response:
                if response.status == 200 and [item["id"] for item in json.load(response)["data"]] == [MODEL]:
                    return round(time.monotonic() - started, 3)
        except (OSError, HTTPException, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("The fixed bridge never observed the qualified model readiness.")
"""

PROBE = r"""
import concurrent.futures
import urllib.error
import urllib.request

load_wait = wait_models(170)
try:
    urllib.request.urlopen("http://127.0.0.1:8899/v1/models", timeout=5)
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise RuntimeError("The runtime accepted unauthenticated direct access.")

base = {"model": MODEL, "messages": [{"role": "user", "content": "What causes ocean tides?"}],
        "max_tokens": 64, "temperature": 0}
with bridge("/v1/chat/completions", base) as response:
    assert response.status == 200
    normal = json.load(response)
    assert normal["choices"] and normal["usage"]["completion_tokens"] > 0

start = time.monotonic()
first = None
usage = {}
with bridge("/v1/chat/completions", {**base, "stream": True, "stream_options": {"include_usage": True}}) as response:
    assert response.status == 200 and response.headers.get_content_type() == "text/event-stream"
    for line in response:
        if not line.startswith(b"data: "):
            continue
        if line.strip() == b"data: [DONE]":
            break
        event = json.loads(line[6:])
        for choice in event["choices"]:
            delta = choice.get("delta") or {}
            if first is None and (delta.get("content") or delta.get("reasoning") or delta.get("reasoning_content")):
                first = time.monotonic()
        if event.get("usage"):
            usage = event["usage"]
    else:
        raise RuntimeError("The actual stream did not produce its completion sentinel.")
end = time.monotonic()
assert first is not None and usage["completion_tokens"] > 1

with bridge("/v1/chat/completions", {**base, "stream": True, "max_tokens": 512}) as response:
    assert response.status == 200
    assert next(line for line in response if line.startswith(b"data: "))
# Closing the fixed application bridge at the client end ends the request transport.

def complete(seed):
    with bridge("/v1/chat/completions", {**base, "seed": seed}) as response:
        assert response.status == 200
        return json.load(response)["usage"]["completion_tokens"]

with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    outputs = list(pool.map(complete, range(2)))
assert min(outputs) > 0

long_text = ("The coastal archive includes a harbor, a lighthouse, a ferry and two piers. " *
             round(CONTEXT * 0.81 / 17)) + "Summarize the archive."
with bridge("/v1/chat/completions", {**base, "max_tokens": 8, "messages": [
        {"role": "user", "content": long_text}]}) as response:
    assert response.status == 200
    full = json.load(response)["usage"]
    assert full["prompt_tokens"] >= CONTEXT // 2 and full["total_tokens"] <= CONTEXT
with bridge("/v1/chat/completions", {**base, "max_tokens": CONTEXT * 2}) as response:
    assert response.status in (400, 422)
Path("/workspace/inference-qualification.marker").write_text("managed-transport-ready")
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "configured_model_ready": True, "cold_readiness_wait_s": load_wait,
    "non_streaming_completed": True, "stream_finished": True, "stream_usage": usage,
    "first_generated_content_ms": round((first - start) * 1000, 3),
    "decode_tokens_per_s": round((usage["completion_tokens"] - 1) / (end - first), 3),
    "client_stream_closed": True, "concurrent_successful_after_disconnect": len(outputs),
    "tested_context_tokens": full["prompt_tokens"], "qualified_context_tokens": CONTEXT,
    "oversized_context_rejected": True, "direct_unauthenticated_status": 401,
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True, timeout=15,
    ).split(),
}))
"""

PERSISTENCE = """
assert Path("/workspace/inference-qualification.marker").read_text() == "managed-transport-ready"
wait_models(105)
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({"outputs": {"managed-inference-model": MODEL}}))
"""

COLD_START_DIAGNOSTIC = r"""
import json
import os
import secrets
import signal
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

key = secrets.token_urlsafe(32)
environment = {
    **os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
    "VLLM_NO_USAGE_STATS": "1", "USE_HUB_KERNELS": "NO",
}
if LEGACY_ENVIRONMENT:
    allowed = {"PATH", "LD_LIBRARY_PATH", "LANG", "CUDA_HOME", "HOME", "HF_HOME",
               "VLLM_CACHE_ROOT", "CUDA_CACHE_PATH", "TRITON_CACHE_DIR", "NCCL_DEBUG",
               "PYTORCH_CUDA_ALLOC_CONF", "CUDA_VISIBLE_DEVICES", "NVIDIA_VISIBLE_DEVICES",
               "NVIDIA_DRIVER_CAPABILITIES", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
               "VLLM_NO_USAGE_STATS", "USE_HUB_KERNELS"}
    environment = {name: value for name, value in environment.items() if name in allowed}
    environment.update(PATH="/usr/local/cuda/bin:/usr/local/nvidia/bin:/usr/local/bin:/usr/bin:/bin", HOME="/root")
command = [
    "/usr/local/bin/vllm", "serve", "/opt/coresome/models/" + MODEL, "--served-model-name", MODEL,
    "--host", "127.0.0.1", "--port", "8899", "--tensor-parallel-size", "4", "--dtype", "float16",
    "--max-model-len", str(CONTEXT), "--max-num-seqs", "8", "--gpu-memory-utilization", "0.87",
    "--cpu-offload-gb", "0", "--enforce-eager", "--disable-uvicorn-access-log",
]
environment["VLLM_API_KEY"] = key
started = time.monotonic()
ready = False
with tempfile.TemporaryFile(dir="/workspace") as log:
    with subprocess.Popen(command, env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True) as engine:
        try:
            while time.monotonic() - started < (140 if LEGACY_ENVIRONMENT else 360) and engine.poll() is None:
                try:
                    request = urllib.request.Request("http://127.0.0.1:8899/v1/models",
                                                     headers={"Authorization": f"Bearer {key}"})
                    with urllib.request.urlopen(request, timeout=3) as response:
                        if [item["id"] for item in json.load(response)["data"]] == [MODEL]:
                            ready = True
                            break
                except (OSError, ValueError):
                    pass
                time.sleep(2)
            elapsed = round(time.monotonic() - started, 3)
            log.seek(max(0, log.seek(0, os.SEEK_END) - 65536))
            contents = log.read().decode(errors="replace").lower()
            terms = ("out of memory", "nccl error", "engine core initialization failed", "kernel",
                     "resource temporarily unavailable", "thread creation failed", "permission denied",
                     "read-only file system", "too many open files",
                     "no available memory for the cache blocks", "api server", "loading model weights")
            signals = [term for term in terms if term in contents]
            exit_code = engine.poll()
        finally:
            if engine.poll() is None:
                os.killpg(engine.pid, signal.SIGTERM)
                try:
                    engine.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(engine.pid, signal.SIGKILL)
                    engine.wait(timeout=5)
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "configured_model_ready": ready, "cold_probe_elapsed_s": elapsed, "startup_signals": signals,
    "engine_exit_code": exit_code, "managed_agent_readiness_exercised": False,
    "launch_environment": "legacy supervisor" if LEGACY_ENVIRONMENT else "qualified terminal",
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True, timeout=15,
    ).split(),
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--diagnose-startup", action="store_true", help="Observe an exact TP4 cold start after a managed readiness failure.")
    parser.add_argument("--legacy-environment", action="store_true", help="Reproduce the previous supervisor environment during the diagnostic.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    if args.diagnose_startup and args.scope != "large":
        parser.error("The cold-start diagnostic is scoped to the four-GPU offer.")
    if args.legacy_environment and not args.diagnose_startup:
        parser.error("The legacy environment is available only in the cold-start diagnostic.")
    rig, gpu, model, context = SCOPES[args.scope]
    profile_id = "vllm-" + model
    profile = PROFILES[profile_id]
    pins = {model: profile.revision}
    source = f"MODEL = {model!r}\nCONTEXT = {context!r}\nLEGACY_ENVIRONMENT = {args.legacy_environment!r}\n" + TRANSPORT
    bridge_client = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        baseline = request_ok(bridge_client, "GET", "/api/v1/overview")[1]
        host = next(item for item in baseline["hosts"] if item["host_id"] == rig)
        versions = ({"0.4.39-inference-rtx4090", "0.4.40-inference-rtx4090"} if rig == "rig2"
                    else {f"0.4.36-inference-{args.scope}"})
        available_pins = {row["cache_id"]: row["revision"] for row in host["model_cache"]["entries"] if row["state"] == "ready"}
        if (available_pins.get(model) != profile.revision or host["agent_version"] not in versions
                or host["status"] != "ONLINE" or not host["scheduling_enabled"]
                or any(row.get("instance_id") or row.get("orphaned_local_claim")
                       for row in baseline["gpus"] if row["host_id"] == rig)):
            raise RuntimeError("The exact candidate host must be idle and running the verified inference agent.")
        with tempfile.TemporaryDirectory(prefix="coresome-inference-runtime-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge_client, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase23/vllm-cuda-remediated@" + REGISTRY_DIGEST,
                image_id=profile.image, registry_digest=REGISTRY_DIGEST,
                template_id=profile.template_id, template_version=profile.template_version, cuda_version="13.2",
                suite="phase23-2-managed-inference", rig=rig, gpu_models=[gpu], gpu_count=profile.gpu_count,
                require_same_numa=profile.require_same_numa,
                model_id=profile_id, model_cache_ids=[model], model_cache_revisions=pins,
                custom_script=source + (COLD_START_DIAGNOSTIC if args.diagnose_startup else PROBE),
                workload_timeout_s=395 if args.diagnose_startup else 270,
                managed_inference=not args.diagnose_startup,
                persistent_output_probe=None if args.diagnose_startup else source + PERSISTENCE,
                persistence_timeout_s=125,
            )
    finally:
        bridge_client.close()
    if set(result["workload"].pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The inference canary saw GPUs outside its allocation.")
    for key in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name", "rig"):
        result.pop(key, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["cache_revisions"] = pins
    args.output.write_text(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
