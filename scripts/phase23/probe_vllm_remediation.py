"""Verify authenticated, streamed and concurrent inference on two assigned GPUs."""

import concurrent.futures
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from importlib.metadata import version
from pathlib import Path
from secrets import token_hex


MODEL_ROOT = Path("/opt/coresome/models") / CACHE


def gpu_rows(fields):
    cards = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
        text=True, timeout=5,
    )
    return [line.strip() for line in cards.splitlines() if line.strip()]


def exercise(port, key, server, ready_start):
    endpoint = f"http://127.0.0.1:{port}"

    def request(path, data=None, *, auth=True, timeout=60):
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + key
        return urllib.request.urlopen(urllib.request.Request(
            endpoint + path, data=json.dumps(data).encode() if data is not None else None, headers=headers,
        ), timeout=timeout)

    while time.monotonic() - ready_start < 200:
        if server.poll() is not None:
            raise RuntimeError("The exact vLLM runtime exited before readiness.")
        try:
            with request("/health", timeout=2):
                break
        except OSError:
            time.sleep(1)
    else:
        raise TimeoutError("The exact vLLM runtime did not become ready.")
    load = time.monotonic() - ready_start
    try:
        with request("/v1/models", auth=False):
            raise RuntimeError("Unauthenticated model discovery was allowed.")
    except urllib.error.HTTPError as error:
        if error.code != 401:
            raise
    with request("/v1/models") as response:
        if [item["id"] for item in json.load(response)["data"]] != [CACHE]:
            raise RuntimeError("Unexpected authenticated model discovery result.")

    prompt = "Write a numbered list of practical ways to catalog original lighthouse photographs for an exhibition."
    base = {"model": CACHE, "messages": [{"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": 64, "seed": 27101}
    started = time.monotonic()
    first = None
    done = False
    usage = {}
    with request("/v1/chat/completions", {**base, "stream": True, "stream_options": {"include_usage": True}}) as response:
        for line in response:
            if not line.startswith(b"data: "):
                continue
            message = line[6:].strip()
            if message == b"[DONE]":
                done = True
                break
            chunk = json.loads(message)
            for choice in chunk.get("choices", []):
                delta = choice.get("delta") or {}
                if first is None and (delta.get("content") or delta.get("reasoning") or delta.get("reasoning_content")):
                    first = time.monotonic()
            if chunk.get("usage"):
                usage = chunk["usage"]
    finished = time.monotonic()
    if not (done and first and usage.get("prompt_tokens") and usage.get("completion_tokens", 0) > 1):
        raise RuntimeError("The inference streaming or token accounting contract failed.")

    def completion(body):
        with request("/v1/chat/completions", body) as response:
            result = json.load(response)
        if not result.get("choices") or not result.get("usage", {}).get("completion_tokens"):
            raise RuntimeError("An inference request returned no generated tokens.")
        return result["usage"]

    long_prompt = ("The coastal archive includes a harbor, a lighthouse, a ferry and two piers. " *
                   round(CONTEXT * 0.81 / 17)) + "Summarize the archive."
    context = completion({**base, "messages": [{"role": "user", "content": long_prompt}], "max_tokens": 8})
    if context["prompt_tokens"] < CONTEXT // 2 or context["prompt_tokens"] + context["completion_tokens"] > CONTEXT:
        raise RuntimeError("The context test did not cover the expected range.")
    try:
        completion({**base, "max_tokens": CONTEXT * 2})
        raise RuntimeError("The runtime did not reject an impossible token limit.")
    except urllib.error.HTTPError as error:
        if error.code not in (400, 422):
            raise
    concurrency = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        batch = list(pool.map(completion, [{**base, "seed": i} for i in range(8)]))
    concurrent_seconds = time.monotonic() - concurrency
    return {
        "server_load_seconds": round(load, 3), "unauthenticated_api_status": 401, "stream_finished": True,
        "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"],
        "ttft_ms": round((first - started) * 1000, 3),
        "tokens_per_second": round((usage["completion_tokens"] - 1) / (finished - first), 3),
        "tested_prompt_tokens": context["prompt_tokens"], "maximum_context_tokens": CONTEXT,
        "concurrent_successful": len(batch),
        "concurrent_tokens_per_second": round(sum(item["completion_tokens"] for item in batch) / concurrent_seconds, 3),
        "excessive_token_limit_rejected": True,
    }


def main():
    cards = gpu_rows("uuid")
    if len(set(cards)) != 2 or not (MODEL_ROOT / "config.json").is_file() or not os.statvfs(MODEL_ROOT).f_flag & os.ST_RDONLY:
        raise RuntimeError("An exact pair of GPUs and the read-only pinned model cache are required.")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    key = token_hex(24)
    command = [
        "vllm", "serve", str(MODEL_ROOT), "--served-model-name", CACHE,
        "--host", "127.0.0.1", "--port", str(port), "--api-key", key,
        "--tensor-parallel-size", "2", "--dtype", "float16", "--max-model-len", str(CONTEXT),
        "--max-num-seqs", "8", "--gpu-memory-utilization", "0.87", "--cpu-offload-gb", "0", "--enforce-eager",
    ]
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
           "VLLM_NO_USAGE_STATS": "1", "USE_HUB_KERNELS": "NO"}
    stop_monitor = threading.Event()
    peaks = [0, 0]

    def monitor():
        while not stop_monitor.is_set():
            try:
                used = list(map(int, gpu_rows("memory.used")))
                peaks[:] = map(max, zip(peaks, used))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            stop_monitor.wait(1)

    with tempfile.TemporaryFile(dir="/workspace") as log:
        started = time.monotonic()
        with subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True) as server:
            sampler = threading.Thread(target=monitor, daemon=True)
            sampler.start()
            try:
                record = exercise(port, key, server, started)
            except BaseException:
                if server.poll() is not None:
                    log.seek(max(0, log.seek(0, 2) - 3200))
                    print(log.read().decode(errors="replace").replace(key, "[redacted]"), file=sys.stderr)
                raise
            finally:
                stop_monitor.set()
                sampler.join(timeout=6)
                if server.poll() is None:
                    os.killpg(server.pid, signal.SIGTERM)
                    try:
                        server.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        os.killpg(server.pid, signal.SIGKILL)
                        server.wait()
    if len(peaks) != 2 or not all(peaks):
        raise RuntimeError("The GPU memory monitor did not capture both devices.")
    record.update(visible_gpu_ids=cards, driver_peak_mib=peaks, engine=version("vllm"), torch=version("torch"),
                  transformers=version("transformers"), same_host_tp=2, parameter_cpu_offload_gib=0)
    marker = Path("/workspace/vllm-qualification-result")
    marker.write_text(hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest())
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(record))


main()
