#!/usr/bin/env python3
"""Run controlled, digest-pinned GPU qualification through the real API.

The script runs on Rig 2. It reaches the VPS control-plane admin listener
through an authenticated SSH bridge, so the admin token never leaves the VPS.
Each allocation uses a fresh customer SSH key, verifies the deployment host
key, runs image-specific workloads, terminates through the API, waits for
cleanup, and compares the host mining snapshot with the pre-test baseline.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from coresome.included_resources import SYSTEM_RAM_POLICY_KEY, included_system_ram_gib


HOSTS = {
    "rig1": ("paul-ioan-somesan-rig-ai-1", "100.121.132.6"),
    "rig2": ("paul-ioan-somesan-rig-ai-2", "100.106.202.56"),
    "rig3": ("paul-ioan-somesan-rig-ai-3", "100.123.210.104"),
    "rig4": ("paul-ioan-somesan-rig-ai-4", "100.80.13.40"),
}

REGISTRY_IMAGE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._:-]*(?:/[A-Za-z0-9._:-]+)+"
    r"@(sha256:[0-9a-f]{64})$"
)

REMOTE_CONTROL_BRIDGE = r"""
import json, ssl, sys, urllib.error, urllib.request
from pathlib import Path

token = Path("/etc/coresome/admin.token").read_text().strip()
context = ssl.create_default_context(cafile="/etc/coresome/pki/ca.crt")
context.check_hostname = False
for line in sys.stdin:
    request = json.loads(line)
    if request.get("command") == "quit":
        break
    data = None
    headers = {"Authorization": "Bearer " + token}
    if request.get("body") is not None:
        data = json.dumps(request["body"]).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if request.get("idempotency"):
        headers["Idempotency-Key"] = request["idempotency"]
    req = urllib.request.Request(
        "https://127.0.0.2:29444" + request["path"],
        method=request.get("method", "GET"),
        data=data,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, context=context, timeout=30) as response:
            output = {
                "ok": True,
                "status": response.status,
                "body": json.loads(response.read().decode("utf-8") or "null"),
            }
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            pass
        output = {
            "ok": False,
            "status": error.code,
            "body": body,
        }
    except Exception as error:
        output = {"ok": False, "status": 0, "body": str(error)}
    print(json.dumps(output, separators=(",", ":")), flush=True)
"""


class ControlBridge:
    def __init__(
        self,
        key: Path,
        host: str,
        *,
        token_file: str = "/etc/coresome/admin.token",
    ) -> None:
        if not token_file.startswith("/etc/coresome/") or "\n" in token_file:
            raise ValueError("control bridge token file is invalid")
        remote_bridge = REMOTE_CONTROL_BRIDGE.replace(
            '"/etc/coresome/admin.token"', repr(token_file)
        )
        command = [
            "ssh",
            "-i",
            str(key),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            f"root@{host}",
            "python3 -u -c " + shlex.quote(remote_bridge),
        ]
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency: str | None = None,
    ) -> tuple[int, Any]:
        assert self.process.stdin and self.process.stdout
        self.process.stdin.write(
            json.dumps(
                {
                    "method": method,
                    "path": path,
                    "body": body,
                    "idempotency": idempotency,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            stderr = (
                self.process.stderr.read()
                if self.process.stderr
                else ""
            )
            raise RuntimeError(f"control bridge exited: {stderr[-1000:]}")
        response = json.loads(line)
        return int(response["status"]), response.get("body")

    def close(self) -> None:
        if self.process.poll() is None:
            assert self.process.stdin
            self.process.stdin.write('{"command":"quit"}\n')
            self.process.stdin.flush()
            self.process.wait(timeout=10)


def run(
    command: list[str],
    *,
    timeout: float = 180,
    input_text: str | None = None,
) -> str:
    result = subprocess.run(
        command,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command[:4])} failed ({result.returncode}): "
            + result.stderr[-8000:]
        )
    return result.stdout


def ssh_base(
    private_key: Path,
    user: str,
    host: str,
    port: int | None = None,
    known_hosts: Path | None = None,
) -> list[str]:
    command = [
        "ssh",
        "-i",
        str(private_key),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        (
            f"UserKnownHostsFile={known_hosts}"
            if known_hosts
            else f"UserKnownHostsFile={Path.home() / '.ssh/known_hosts'}"
        ),
        "-o",
        "ConnectTimeout=10",
        "-o",
        "ClearAllForwardings=yes",
    ]
    if port is not None:
        command.extend(["-p", str(port)])
    command.append(f"{user}@{host}")
    return command


def host_snapshot(rig: str, audit_key: Path) -> dict[str, Any]:
    user, host = HOSTS[rig]
    command = (
        "docker ps --format '{{.Names}}|{{.ID}}' | "
        "grep '^coresome-pearl-' | sort; echo __POWER__; "
        "nvidia-smi --query-gpu=uuid,power.limit "
        "--format=csv,noheader,nounits | sort"
    )
    if rig == "rig2":
        result = subprocess.run(
            ["sudo", "bash", "-lc", command],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=30,
        ).stdout
    else:
        result = run(
            ssh_base(audit_key, user, host)
            + ["sudo bash -lc " + shlex.quote(command)],
            timeout=30,
        )
    miners_text, _, power_text = result.partition("__POWER__")
    miners = {}
    for line in miners_text.splitlines():
        name, _, container_id = line.partition("|")
        if name and container_id:
            miners[name] = container_id
    power = {}
    for line in power_text.splitlines():
        gpu_uuid, _, limit = line.partition(",")
        if gpu_uuid.strip() and limit.strip():
            power[gpu_uuid.strip()] = float(limit.strip())
    return {"miners": miners, "power_limits": power}


def miner_name(gpu_uuid: str) -> str:
    return "coresome-pearl-" + gpu_uuid.removeprefix("GPU-")[:8]


def wait_for(
    predicate,
    *,
    timeout: float,
    interval: float = 1.0,
    label: str,
):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise RuntimeError(f"timed out waiting for {label}: last={last}")


def remote_script(
    private_key: Path,
    deployment: dict,
    script: str,
    known_hosts: Path,
    *,
    timeout: float = 600,
) -> dict:
    # Stream the script through SSH stdin. Large inline scripts (for example
    # embedded audio fixtures) exceed Linux's per-argument limit when encoded
    # into the remote command string.
    ssh = deployment["ssh"]
    output = run(
        ssh_base(
            private_key,
            ssh["user"],
            ssh["host"],
            int(ssh["port"]),
            known_hosts,
        )
        + ["python3 -"],
        timeout=timeout,
        input_text=script,
    )
    marker = "CORESOME_QUALIFICATION_JSON="
    for line in reversed(output.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker) :])
    raise RuntimeError(f"workload returned no JSON marker: {output[-1000:]}")


def verify_instance_host_key(
    private_key: Path, deployment: dict, known_hosts: Path
) -> str:
    ssh = deployment["ssh"]
    scanned = run(
        [
            "ssh-keyscan",
            "-T",
            "10",
            "-p",
            str(ssh["port"]),
            ssh["host"],
        ],
        timeout=20,
    )
    line = next(
        (
            item
            for item in scanned.splitlines()
            if item
            and not item.startswith("#")
            and "ssh-ed25519" in item
        ),
        None,
    )
    if not line:
        raise RuntimeError("ssh-keyscan returned no Ed25519 host key")
    _, algorithm, encoded = line.split()[:3]
    fingerprint = "SHA256:" + base64.b64encode(
        hashlib.sha256(base64.b64decode(encoded)).digest()
    ).decode("ascii").rstrip("=")
    expected = ssh.get("host_key_fingerprint")
    if fingerprint != expected:
        raise RuntimeError(
            f"host key mismatch: dashboard={expected} scanned={fingerprint}"
        )
    known_hosts.write_text(
        f"[{ssh['host']}]:{ssh['port']} {algorithm} {encoded}\n",
        encoding="utf-8",
    )
    os.chmod(known_hosts, 0o600)
    return fingerprint


def workload_script(
    suite: str,
    gpu_count: int,
    expected_models: list[str] | None = None,
    model_id: str | None = None,
    model_cache_ids: list[str] | None = None,
) -> str:
    common = r"""
import importlib.metadata, json, platform, shutil, subprocess, sys, time

def packages(names):
    out = {}
    for name in names:
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out[name] = None
    return out
"""
    if suite == "ubuntu-cuda":
        body = r"""
tools = {}
for command in ("python","python3","pip","pip3","git","git-lfs","gcc","g++",
                "make","cmake","ninja","pkg-config","jq","curl","wget","rsync",
                "ssh","scp","sftp","tmux","vim","nano"):
    path = shutil.which(command)
    tools[command] = path
    if not path:
        raise RuntimeError("missing required tool: " + command)
subprocess.run(["python", "--version"], check=True)
subprocess.run(["python3", "--version"], check=True)
subprocess.run(["pip", "--version"], check=True)
subprocess.run(["python", "-m", "ensurepip", "--version"], check=True)
subprocess.run(["python", "-m", "pip", "check"], check=True)
subprocess.run(
    ["python", "-m", "venv", "/workspace/qual-venv"],
    check=True,
)
subprocess.run([
    "/workspace/qual-venv/bin/pip", "install", "--quiet",
    "--disable-pip-version-check", "cowsay==6.1"
], check=True, timeout=180)
subprocess.run([
    "/workspace/qual-venv/bin/python", "-c", "import cowsay"
], check=True)
subprocess.run(["gcc", "--version"], check=True, stdout=subprocess.DEVNULL)
subprocess.run(["g++", "--version"], check=True, stdout=subprocess.DEVNULL)
probe = subprocess.check_output(
    ["python3", "/opt/coresome/cuda_probe.py"], text=True
)
probe_data = json.loads(probe)
if not probe_data.get("cuda_driver_ok"):
    raise RuntimeError("CUDA driver probe did not complete")
devices = probe_data.get("devices") or []
if len(devices) != EXPECTED_GPU_COUNT:
    raise RuntimeError(
        f"expected {EXPECTED_GPU_COUNT} CUDA devices, found {len(devices)}"
    )
observed_models = {}
for device in devices:
    name = str(device.get("name") or "")
    observed_models[name] = observed_models.get(name, 0) + 1
expected_model_counts = EXPECTED_MODEL_COUNTS_JSON
if (
    expected_model_counts is not None
    and observed_models != expected_model_counts
):
    raise RuntimeError(
        f"CUDA device models differ: {observed_models} != {expected_model_counts}"
    )
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "ubuntu-cuda",
    "python": platform.python_version(),
    "tools": tools,
    "venv_package_install": "cowsay==6.1",
    "cuda_probe": probe_data,
}))
"""
    elif suite == "pytorch-cuda":
        body = r"""
import torch
subprocess.run(["python", "--version"], check=True)
subprocess.run(["python3", "--version"], check=True)
subprocess.run(["pip", "--version"], check=True)
subprocess.run(["python", "-m", "pip", "check"], check=True)
if not torch.cuda.is_available():
    raise RuntimeError("CUDA unavailable")
count = torch.cuda.device_count()
if count != EXPECTED_GPU_COUNT:
    raise RuntimeError(f"expected {EXPECTED_GPU_COUNT} GPUs, found {count}")
required = [
    "torch","torchvision","torchaudio","numpy","scipy","pandas","scikit-learn",
    "matplotlib","seaborn","pillow","opencv-python-headless","transformers",
    "accelerate","huggingface-hub","datasets","tokenizers","safetensors",
    "sentencepiece","sentence-transformers","peft","trl","einops","tiktoken",
    "tensorboard","tqdm","psutil","PyYAML","jupyterlab","notebook","ipython",
    "ipywidgets","plotly","requests","httpx"
]
versions = packages(required)
missing = [name for name, version in versions.items() if not version]
if missing:
    raise RuntimeError("missing packages: " + ", ".join(missing))
import importlib
for name in ("torch","torchvision","torchaudio","numpy","scipy","pandas",
             "sklearn","matplotlib","seaborn","PIL","cv2","transformers",
             "accelerate","huggingface_hub","datasets","tokenizers",
             "safetensors","sentencepiece","sentence_transformers","peft","trl",
             "einops","tiktoken","tensorboard","jupyterlab","IPython","requests",
             "httpx"):
    importlib.import_module(name)
subprocess.run(
    [
        "python", "-m", "venv", "--system-site-packages",
        "/workspace/qual-venv",
    ],
    check=True,
)
subprocess.run([
    "/workspace/qual-venv/bin/pip", "install", "--quiet",
    "--disable-pip-version-check", "cowsay==6.1"
], check=True, timeout=180)
subprocess.run([
    "/workspace/qual-venv/bin/python", "-c",
    "import torch, numpy, transformers, accelerate, cowsay"
], check=True)
measurements = []
for index in range(count):
    device = torch.device(f"cuda:{index}")
    torch.cuda.set_device(device)
    props = torch.cuda.get_device_properties(index)
    row = {"index": index, "name": props.name, "total_vram_mib": props.total_memory / 1024**2}
    for dtype_name, dtype in (("float16", torch.float16), ("bfloat16", torch.bfloat16)):
        a = torch.randn((4096, 4096), device=device, dtype=dtype)
        b = torch.randn((4096, 4096), device=device, dtype=dtype)
        for _ in range(3):
            a @ b
        torch.cuda.synchronize(device)
        started = time.perf_counter()
        iterations = 8
        for _ in range(iterations):
            a @ b
        torch.cuda.synchronize(device)
        elapsed = time.perf_counter() - started
        row[dtype_name + "_tflops"] = 2 * 4096**3 * iterations / elapsed / 1e12
    measurements.append(row)
nccl = None
if count > 1:
    nccl = json.loads(subprocess.check_output([
        "python3", "/opt/coresome/distributed_bench.py", "--mode", "nccl",
        "--world-size", str(count)
    ], text=True))
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "pytorch-cuda",
    "python": platform.python_version(),
    "torch": torch.__version__,
    "cuda": torch.version.cuda,
    "device_count": count,
    "packages": versions,
    "gpu_math": measurements,
    "nccl": nccl,
    "venv_package_install": "cowsay==6.1",
}))
"""
        body = body.replace("EXPECTED_GPU_COUNT", str(gpu_count))
    elif suite == "jupyterlab":
        body = r"""
import json
from pathlib import Path

subprocess.run(["jupyter", "--version"], check=True)
subprocess.run(["python", "-m", "pip", "check"], check=True)
import torch
import numpy
import transformers
import accelerate
if not torch.cuda.is_available():
    raise RuntimeError("CUDA unavailable in JupyterLab image")
if torch.cuda.device_count() != EXPECTED_GPU_COUNT:
    raise RuntimeError("JupyterLab GPU count mismatch")
subprocess.run([
    "jupyter", "nbconvert", "--to", "notebook", "--execute",
    "/opt/coresome/examples/cuda-check.ipynb",
    "--output", "cuda-check-executed.ipynb",
    "--output-dir", "/workspace"
], check=True, timeout=180)
finetune = None
if "qwen3-0.6b" in EXPECTED_CACHE_IDS_JSON:
    Path("/workspace/finetune/notebook").mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "jupyter", "nbconvert", "--to", "notebook", "--execute",
        "/opt/coresome/examples/finetune_lora.ipynb",
        "--output", "finetune-lora-executed.ipynb",
        "--output-dir", "/workspace/finetune/notebook",
    ], check=True, timeout=900)
    result_path = Path("/workspace/finetune/qwen3-lora/training-result.json")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    if (
        int(result.get("global_step") or 0) < 12
        or float(result.get("adapter_logit_max_difference") or 0) <= 0
        or not result.get("loss_samples")
    ):
        raise RuntimeError("Jupyter fine-tuning notebook did not complete qualification")
    finetune = {
        "notebook_executed": "/workspace/finetune/notebook/finetune-lora-executed.ipynb",
        "global_step": int(result["global_step"]),
        "first_loss": result["first_loss"],
        "last_loss": result["last_loss"],
        "resumed_from": result.get("resumed_from"),
        "adapter_logit_max_difference": result["adapter_logit_max_difference"],
    }
nccl = None
if torch.cuda.device_count() > 1:
    nccl = json.loads(subprocess.check_output([
        "python3", "/opt/coresome/distributed_bench.py", "--mode", "nccl",
        "--world-size", str(torch.cuda.device_count())
    ], text=True))
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "jupyterlab",
    "python": platform.python_version(),
    "torch": torch.__version__,
    "cuda": torch.version.cuda,
    "device_count": torch.cuda.device_count(),
    "notebook_executed": "/workspace/cuda-check-executed.ipynb",
    "finetune_notebook": finetune,
    "nccl": nccl,
    "packages": packages(["torch", "numpy", "transformers", "accelerate"]),
    "pip_check": "passed",
}))
"""
        body = body.replace("EXPECTED_GPU_COUNT", str(gpu_count)).replace(
            "EXPECTED_CACHE_IDS_JSON",
            json.dumps(list(model_cache_ids or []), sort_keys=True),
        )
    elif suite == "comfyui-sdxl":
        body = r"""
import errno
import hashlib
import os
import struct
import urllib.error
import urllib.request
from pathlib import Path

if len(EXPECTED_CACHE_IDS_JSON) != 1 or EXPECTED_CACHE_IDS_JSON[0] != "sdxl-base-1.0":
    raise RuntimeError("SDXL qualification requires the sdxl-base-1.0 cache mount")

shared = Path("/opt/coresome/models/sdxl-base-1.0/sd_xl_base_1.0.safetensors")
if not shared.is_file():
    raise RuntimeError("SDXL shared cache checkpoint is missing")
writable = False
try:
    with shared.open("r+b"):
        writable = True
except OSError as error:
    if error.errno not in {errno.EROFS, errno.EACCES, errno.EPERM}:
        raise
if writable:
    raise RuntimeError("shared SDXL checkpoint is writable")

BASE = "http://127.0.0.1:8899"

def app_request(path, *, method="GET", body=None, timeout=120):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    relative = path if path.startswith("/") else "/" + path
    request = urllib.request.Request(
        BASE + relative, data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(
            f"application {method} {path} returned HTTP {error.code}: {detail}"
        ) from error

def app_json(path, *, method="GET", body=None, timeout=120):
    return json.loads(
        app_request(path, method=method, body=body, timeout=timeout).decode("utf-8")
    )

server_started = time.perf_counter()
meta = None
deadline = time.monotonic() + 240
while time.monotonic() < deadline:
    try:
        candidate = app_json("/api/meta", timeout=5)
        models = {item.get("id"): item for item in candidate.get("models") or []}
        sdxl = models.get("sdxl-base-1.0") or {}
        if (
            candidate.get("upstream_healthy") is True
            and candidate.get("selected_model_id") == "sdxl-base-1.0"
            and sdxl.get("state") == "ready"
            and sdxl.get("source") == "shared-cache"
        ):
            meta = candidate
            break
    except Exception:
        pass
    time.sleep(1)
if meta is None:
    raise RuntimeError("ComfyUI SDXL application did not become ready")
server_ready_seconds = time.perf_counter() - server_started

def gpu_memory_used():
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=10,
        )
        return max(int(float(line.strip())) for line in output.splitlines() if line.strip())
    except Exception:
        return 0

def run_job(body, *, timeout=1200):
    submitted = app_json("/api/generate", method="POST", body=body, timeout=60)
    job_id = str(submitted.get("id") or "")
    if not job_id:
        raise RuntimeError("ComfyUI did not return a job identifier")
    started = time.perf_counter()
    peak_memory_mb = gpu_memory_used()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = app_json(f"/api/jobs/{job_id}", timeout=15)
        peak_memory_mb = max(peak_memory_mb, gpu_memory_used())
        if job.get("state") == "succeeded":
            return job, time.perf_counter() - started, peak_memory_mb
        if job.get("state") == "failed":
            raise RuntimeError(str(job.get("error") or "SDXL generation failed"))
        time.sleep(0.5)
    raise RuntimeError("SDXL generation timed out")

def png_size(payload, label):
    if len(payload) < 24 or payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"{label} output is not a PNG")
    width, height = struct.unpack(">II", payload[16:24])
    if width != 1024 or height != 1024:
        raise RuntimeError(f"{label} returned {width}x{height}, expected 1024x1024")
    return {"width": width, "height": height, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

t2i_job, t2i_seconds, t2i_peak_mb = run_job(
    {
        "model_id": "sdxl-base-1.0",
        "workflow": "text_to_image",
        "prompt": "A detailed studio photograph of a solar powered alpine research station at sunrise, realistic lighting, high detail",
        "negative_prompt": "blurry, low quality, text, watermark",
        "width": 1024,
        "height": 1024,
        "steps": 12,
        "cfg": 7.0,
        "seed": 20261219,
    }
)
t2i_output = (t2i_job.get("outputs") or [None])[0]
if not t2i_output or not t2i_output.get("url"):
    raise RuntimeError("SDXL text-to-image returned no output")
t2i_bytes = app_request(str(t2i_output["url"]))
t2i_result = png_size(t2i_bytes, "SDXL text-to-image")

input_dir = Path("/workspace/ComfyUI/input")
input_dir.mkdir(parents=True, exist_ok=True)
input_path = input_dir / "coresome-sdxl-input.png"
input_path.write_bytes(t2i_bytes)
i2i_job, i2i_seconds, i2i_peak_mb = run_job(
    {
        "model_id": "sdxl-base-1.0",
        "workflow": "image_to_image",
        "image_name": input_path.name,
        "prompt": "A delicate watercolor painting of an alpine research station at sunrise",
        "negative_prompt": "blurry, low quality, text, watermark",
        "width": 1024,
        "height": 1024,
        "steps": 8,
        "cfg": 7.0,
        "denoise": 0.55,
        "seed": 20261220,
    }
)
i2i_output = (i2i_job.get("outputs") or [None])[0]
if not i2i_output or not i2i_output.get("url"):
    raise RuntimeError("SDXL image-to-image returned no output")
i2i_bytes = app_request(str(i2i_output["url"]))
i2i_result = png_size(i2i_bytes, "SDXL image-to-image")

workspace_model_bytes = 0
for root, directories, filenames in os.walk("/workspace/ComfyUI/models", followlinks=False):
    for name in filenames:
        path = Path(root) / name
        if path.is_file() and not path.is_symlink():
            workspace_model_bytes += path.stat().st_size
if workspace_model_bytes > 64 * 1024**2:
    raise RuntimeError(f"shared SDXL weights were copied into customer workspace: {workspace_model_bytes}")

process_output = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True,
    timeout=20,
)
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "comfyui-sdxl",
    "catalog_model_id": EXPECTED_MODEL_ID_JSON,
    "application_model_id": "sdxl-base-1.0",
    "cache_ids": EXPECTED_CACHE_IDS_JSON,
    "shared_source": "shared-cache",
    "shared_checkpoint_readonly": True,
    "workspace_model_bytes": workspace_model_bytes,
    "server_ready_seconds": server_ready_seconds,
    "text_to_image": {**t2i_result, "seconds": t2i_seconds, "peak_gpu_memory_mb": t2i_peak_mb},
    "image_to_image": {**i2i_result, "seconds": i2i_seconds, "peak_gpu_memory_mb": i2i_peak_mb},
    "gpu_compute_processes": process_output.splitlines(),
    "selected_model_id": meta.get("selected_model_id"),
}))
"""
    elif suite in {"comfyui-sd15", "comfyui-wan"}:
        body = r"""
import hashlib
import os
import struct
import urllib.error
import urllib.request
from pathlib import Path

expected_model = EXPECTED_COMFY_MODEL_JSON
BASE = "http://127.0.0.1:8899"

def app_request(path, *, method="GET", body=None, timeout=120):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    relative = path if path.startswith("/") else "/" + path
    request = urllib.request.Request(
        BASE + relative, data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(
            f"application {method} {path} returned HTTP {error.code}: {detail}"
        ) from error

def app_json(path, *, method="GET", body=None, timeout=120):
    return json.loads(
        app_request(path, method=method, body=body, timeout=timeout).decode("utf-8")
    )

def gpu_memory_used():
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=10,
        )
        return max(int(float(line.strip())) for line in output.splitlines() if line.strip())
    except Exception:
        return 0

def model_entry(meta, model_id):
    return next(
        (item for item in (meta.get("models") or []) if item.get("id") == model_id),
        None,
    )

server_started = time.perf_counter()
meta = None
deadline = time.monotonic() + 240
while time.monotonic() < deadline:
    try:
        candidate = app_json("/api/meta", timeout=5)
        if candidate.get("upstream_healthy") is True and model_entry(candidate, expected_model):
            meta = candidate
            break
    except Exception:
        pass
    time.sleep(1)
if meta is None:
    raise RuntimeError("ComfyUI application did not become ready")
server_ready_seconds = time.perf_counter() - server_started

download_started = time.perf_counter()
entry = model_entry(meta, expected_model)
if entry.get("state") == "failed":
    raise RuntimeError(str(entry.get("error") or "model download failed"))
if entry.get("state") != "ready":
    app_json("/api/models/download", method="POST", body={"model_id": expected_model})
    deadline = time.monotonic() + 1500
    while time.monotonic() < deadline:
        meta = app_json("/api/meta", timeout=15)
        entry = model_entry(meta, expected_model) or {}
        if entry.get("state") == "ready":
            break
        if entry.get("state") == "failed":
            raise RuntimeError(str(entry.get("error") or "model download failed"))
        time.sleep(1)
    else:
        raise RuntimeError(f"timed out downloading {expected_model}")
model_download_seconds = time.perf_counter() - download_started

def run_job(body, *, timeout=1800):
    submitted = app_json("/api/generate", method="POST", body=body, timeout=60)
    job_id = str(submitted.get("id") or "")
    if not job_id:
        raise RuntimeError("ComfyUI did not return a job identifier")
    started = time.perf_counter()
    peak_memory_mb = gpu_memory_used()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = app_json(f"/api/jobs/{job_id}", timeout=15)
        peak_memory_mb = max(peak_memory_mb, gpu_memory_used())
        if job.get("state") == "succeeded":
            return job, time.perf_counter() - started, peak_memory_mb
        if job.get("state") == "failed":
            raise RuntimeError(str(job.get("error") or "ComfyUI generation failed"))
        time.sleep(0.5)
    raise RuntimeError("ComfyUI generation timed out")

def png_size(payload, label, expected):
    if len(payload) < 24 or payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"{label} output is not a PNG")
    width, height = struct.unpack(">II", payload[16:24])
    if (width, height) != expected:
        raise RuntimeError(f"{label} returned {width}x{height}, expected {expected}")
    return {
        "width": width,
        "height": height,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }

if expected_model == "sd15":
    job, seconds, peak = run_job({
        "model_id": "sd15",
        "workflow": "text_to_image",
        "prompt": "A cobalt blue geometric data center in soft daylight",
        "negative_prompt": "blurry, watermark, text",
        "width": 256,
        "height": 256,
        "steps": 4,
        "cfg": 7.0,
        "seed": 20261219,
    })
    generated = app_request(str((job.get("outputs") or [{}])[0].get("url") or ""))
    generated_result = png_size(generated, "SD1.5 text-to-image", (256, 256))
    input_path = Path("/workspace/ComfyUI/input/phase3c-sd15-input.png")
    input_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_bytes(generated)

    job, i2i_seconds, i2i_peak = run_job({
        "model_id": "sd15",
        "workflow": "image_to_image",
        "image_name": input_path.name,
        "prompt": "Turn the scene into a crisp editorial illustration",
        "negative_prompt": "blurry, watermark, text",
        "width": 512,
        "height": 512,
        "denoise": 0.45,
        "steps": 4,
        "cfg": 7.0,
        "seed": 20261220,
    })
    transformed = app_request(str((job.get("outputs") or [{}])[0].get("url") or ""))
    i2i_result = png_size(transformed, "SD1.5 image-to-image", (512, 512))

    job, upscale_seconds, upscale_peak = run_job({
        "model_id": "sd15",
        "workflow": "upscale",
        "image_name": input_path.name,
        "prompt": "",
        "negative_prompt": "",
        "width": 512,
        "height": 512,
        "steps": 4,
        "cfg": 7.0,
        "seed": 20261221,
    })
    upscaled = app_request(str((job.get("outputs") or [{}])[0].get("url") or ""))
    upscale_result = png_size(upscaled, "SD1.5 upscale", (512, 512))
    workload_result = {
        "suite": "comfyui-sd15",
        "model_id": "sd15",
        "model_state": entry.get("state"),
        "model_download_seconds": model_download_seconds,
        "text_to_image": {**generated_result, "seconds": seconds, "peak_gpu_memory_mb": peak},
        "image_to_image": {**i2i_result, "seconds": i2i_seconds, "peak_gpu_memory_mb": i2i_peak},
        "upscale": {**upscale_result, "seconds": upscale_seconds, "peak_gpu_memory_mb": upscale_peak},
        "server_ready_seconds": server_ready_seconds,
    }
else:
    job, seconds, peak = run_job({
        "model_id": "wan21-t2v-1.3b",
        "workflow": "text_to_video",
        "prompt": "A paper boat moving across a calm blue lake",
        "negative_prompt": "blurry, watermark, text",
        "width": 320,
        "height": 256,
        "steps": 4,
        "cfg": 7.0,
        "seed": 20261219,
        "length": 9,
    })
    payload = app_request(str((job.get("outputs") or [{}])[0].get("url") or ""))
    if len(payload) < 1024 or payload[:4].hex() != "1a45dfa3":
        raise RuntimeError("Wan output is not a nonempty WebM container")
    workload_result = {
        "suite": "comfyui-wan",
        "model_id": "wan21-t2v-1.3b",
        "model_state": entry.get("state"),
        "model_download_seconds": model_download_seconds,
        "text_to_video": {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "seconds": seconds,
            "peak_gpu_memory_mb": peak,
        },
        "server_ready_seconds": server_ready_seconds,
    }

compute_processes = subprocess.check_output(
    ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
    text=True,
    timeout=20,
)
workload_result["gpu_compute_processes"] = compute_processes.splitlines()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps(workload_result))
"""
    elif suite == "pytorch-qwen":
        body = r"""
import os
import signal
from pathlib import Path

model_id = "Qwen/Qwen2.5-7B-Instruct"
cache_root = Path("/workspace/.cache/huggingface")
cache_root.mkdir(parents=True, exist_ok=True)
os.environ["HF_HOME"] = str(cache_root)
os.environ["HF_HUB_CACHE"] = str(cache_root / "hub")

from huggingface_hub import HfApi, snapshot_download

info = HfApi().model_info(model_id)
revision = info.sha
download_started = time.perf_counter()
snapshot = Path(
    snapshot_download(
        repo_id=model_id,
        revision=revision,
    )
)
download_seconds = time.perf_counter() - download_started
files = [path for path in snapshot.rglob("*") if path.is_file()]
model_bytes = sum(path.stat().st_size for path in files)

offline_environment = {
    **os.environ,
    "HF_HOME": str(cache_root),
    "HF_HUB_CACHE": str(cache_root / "hub"),
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "TRANSFORMERS_VERBOSITY": "error",
}
inference_started = time.perf_counter()
inference = subprocess.run(
    [
        "python",
        "/opt/coresome/examples/multigpu_chat.py",
        "--model",
        model_id,
        "--revision",
        revision,
        "--max-new-tokens",
        "48",
    ],
    env=offline_environment,
    text=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=900,
    check=False,
)
if inference.returncode != 0:
    raise RuntimeError(
        "Qwen inference failed: " + inference.stderr[-4000:]
    )
json_start = inference.stdout.rfind("\n{")
if json_start < 0:
    raise RuntimeError("Qwen inference emitted no JSON summary")
inference_result = json.loads(inference.stdout[json_start + 1 :])

resume_model = "Qwen/Qwen2.5-0.5B-Instruct"
resume_info = HfApi().model_info(resume_model)
resume_revision = resume_info.sha
online_environment = {
    **os.environ,
    "HF_HOME": str(cache_root),
    "HF_HUB_CACHE": str(cache_root / "hub"),
}
resume_cache_path = (
    cache_root
    / "hub"
    / "models--Qwen--Qwen2.5-0.5B-Instruct"
)
resume_started = time.perf_counter()
resume_process = subprocess.Popen(
    [
        "python",
        "-c",
        (
            "from huggingface_hub import snapshot_download;"
            f"snapshot_download(repo_id={resume_model!r},"
            f"revision={resume_revision!r},"
            f"cache_dir={str(cache_root / 'hub')!r})"
        ),
    ],
    env=online_environment,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    start_new_session=True,
)
partial_bytes = 0
deadline = time.monotonic() + 120
while time.monotonic() < deadline and resume_process.poll() is None:
    if resume_cache_path.exists():
        partial_bytes = sum(
            path.stat().st_size
            for path in resume_cache_path.rglob("*")
            if path.is_file()
        )
        if partial_bytes >= 16 * 1024 * 1024:
            break
    time.sleep(0.5)
if resume_process.poll() is None:
    os.killpg(resume_process.pid, signal.SIGTERM)
    try:
        resume_process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(resume_process.pid, signal.SIGKILL)
        resume_process.wait(timeout=10)
if partial_bytes < 1024 * 1024:
    raise RuntimeError(
        "interrupted model download did not leave a resumable partial cache"
    )
interrupted_at = time.perf_counter()
resume_retry_started = time.perf_counter()
resume_snapshot = Path(
    snapshot_download(
        repo_id=resume_model,
        revision=resume_revision,
        cache_dir=str(cache_root / "hub"),
    )
)
resume_retry_seconds = time.perf_counter() - resume_retry_started
resume_files = [
    path for path in resume_snapshot.rglob("*") if path.is_file()
]
resume_final_bytes = sum(path.stat().st_size for path in resume_files)

print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "pytorch-qwen",
    "model": model_id,
    "model_revision": revision,
    "model_file_count": len(files),
    "model_bytes": model_bytes,
    "model_gib": model_bytes / 1024**3,
    "download_seconds": download_seconds,
    "download_mib_per_second": (
        model_bytes / 1024**2 / download_seconds
        if download_seconds
        else None
    ),
    "cached_inference_command_seconds": time.perf_counter()
    - inference_started,
    "inference": inference_result,
    "interrupted_download_recovery": {
        "model": resume_model,
        "model_revision": resume_revision,
        "interrupted_after_seconds": interrupted_at - resume_started,
        "partial_cache_bytes": partial_bytes,
        "retry_completed": True,
        "retry_seconds": resume_retry_seconds,
        "final_bytes": resume_final_bytes,
        "file_count": len(resume_files),
    },
    "torch_version": __import__("torch").__version__,
    "cuda_version": __import__("torch").version.cuda,
    "device_count": __import__("torch").cuda.device_count(),
}))
"""
    elif suite == "vllm":
        body = r"""
import os
import secrets
import signal
import urllib.error
import urllib.request
from pathlib import Path

import torch

if not torch.cuda.is_available():
    raise RuntimeError("CUDA unavailable")
count = torch.cuda.device_count()
if count != EXPECTED_GPU_COUNT:
    raise RuntimeError(f"expected {EXPECTED_GPU_COUNT} GPUs, found {count}")

nccl_script = Path("/workspace/nccl_probe.py")
nccl_script.write_text(
    '''import os, torch, torch.distributed as dist
rank = int(os.environ["RANK"])
world = int(os.environ["WORLD_SIZE"])
torch.cuda.set_device(rank)
dist.init_process_group("nccl", init_method="env://")
tensor = torch.ones(32 * 1024 * 1024, device=f"cuda:{rank}")
dist.all_reduce(tensor)
torch.cuda.synchronize(rank)
assert float(tensor[0]) == world
dist.destroy_process_group()
''',
    encoding="utf-8",
)
nccl_env = {**os.environ, "OMP_NUM_THREADS": "1"}
nccl_started = time.perf_counter()
nccl_run = subprocess.run(
    [
        "python3", "-m", "torch.distributed.run",
        "--standalone", "--nproc_per_node", str(count),
        str(nccl_script),
    ],
    env=nccl_env,
    text=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=300,
    check=False,
)
if nccl_run.returncode != 0:
    raise RuntimeError("NCCL probe failed: " + nccl_run.stderr[-4000:])
nccl_seconds = time.perf_counter() - nccl_started

model_id = "Qwen/Qwen2.5-0.5B-Instruct"
cache_root = Path("/workspace/.cache/huggingface")
cache_root.mkdir(parents=True, exist_ok=True)
os.environ["HF_HOME"] = str(cache_root)
os.environ["HF_HUB_CACHE"] = str(cache_root / "hub")
from huggingface_hub import HfApi, snapshot_download

model_info = HfApi().model_info(model_id)
revision = model_info.sha
download_started = time.perf_counter()
snapshot = str(
    snapshot_download(
        repo_id=model_id,
        revision=revision,
        cache_dir=str(cache_root / "hub"),
    )
)
download_seconds = time.perf_counter() - download_started
model_files = [
    path for path in Path(snapshot).rglob("*") if path.is_file()
]
model_bytes = sum(path.stat().st_size for path in model_files)

api_key = secrets.token_hex(24)
log_path = Path("/workspace/vllm-server.log")
log_handle = log_path.open("w", encoding="utf-8")
server_environment = {
    **os.environ,
    "HF_HOME": str(cache_root),
    "HF_HUB_CACHE": str(cache_root / "hub"),
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "VLLM_USAGE_SOURCE": "coresome-qualification",
    "VLLM_LOGGING_LEVEL": "WARNING",
}
server_command = [
    "vllm",
    "serve",
    snapshot,
    "--served-model-name",
    model_id,
    "--host",
    "127.0.0.1",
    "--port",
    "18000",
    "--api-key",
    api_key,
    "--tensor-parallel-size",
    str(count),
    "--dtype",
    "bfloat16",
    "--max-model-len",
    "1024",
    "--gpu-memory-utilization",
    "0.35",
    "--enforce-eager",
]
server_started = time.perf_counter()
server = subprocess.Popen(
    server_command,
    env=server_environment,
    stdout=log_handle,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
base_url = "http://127.0.0.1:18000"


def request_json(path, *, method="GET", body=None, authorized=True):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if authorized:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(
        base_url + path,
        data=data,
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


try:
    deadline = time.monotonic() + 600
    unauth_status = None
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log_handle.flush()
            raise RuntimeError(
                "vLLM server exited before ready: "
                + log_path.read_text(encoding="utf-8", errors="replace")[-5000:]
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
    server_ready_seconds = time.perf_counter() - server_started

    try:
        request_json("/v1/models", authorized=False)
        unauth_status = 200
    except urllib.error.HTTPError as error:
        unauth_status = error.code
    if unauth_status != 401:
        raise RuntimeError(
            f"vLLM API did not reject an unauthenticated request ({unauth_status})"
        )

    models_status, models_payload = request_json("/v1/models")
    if models_status != 200 or not models_payload.get("data"):
        raise RuntimeError("vLLM model listing failed")

    gpu_snapshot = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.used,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits",
        ],
        text=True,
    )

    # The first Blackwell request can JIT-compile backend kernels. Keep that
    # cold-start cost visible, then measure steady-state generation separately.
    warmup_started = time.perf_counter()
    warmup_status, _ = request_json(
        "/v1/chat/completions",
        method="POST",
        authorized=True,
        body={
            "model": model_id,
            "messages": [
                {
                    "role": "user",
                    "content": "State one benefit of GPU tensor parallelism.",
                }
            ],
            "temperature": 0,
            "max_tokens": 8,
        },
    )
    warmup_seconds = time.perf_counter() - warmup_started
    if warmup_status != 200:
        raise RuntimeError(f"vLLM warmup returned HTTP {warmup_status}")

    inference_runs = []
    completion_tokens = 0
    inference_seconds = 0.0
    message = ""
    for _ in range(3):
        run_started = time.perf_counter()
        completion_status, completion = request_json(
            "/v1/chat/completions",
            method="POST",
            authorized=True,
            body={
                "model": model_id,
                "messages": [
                    {
                        "role": "user",
                        "content": "State one benefit of GPU tensor parallelism.",
                    }
                ],
                "temperature": 0,
                "max_tokens": 48,
            },
        )
        run_seconds = time.perf_counter() - run_started
        if completion_status != 200:
            raise RuntimeError(
                f"vLLM completion returned HTTP {completion_status}"
            )
        usage = completion.get("usage") or {}
        run_tokens = int(usage.get("completion_tokens") or 0)
        if run_tokens <= 0:
            raise RuntimeError("vLLM returned no generated tokens")
        message = completion["choices"][0]["message"]["content"]
        completion_tokens += run_tokens
        inference_seconds += run_seconds
        inference_runs.append(
            {
                "completion_tokens": run_tokens,
                "seconds": run_seconds,
                "tokens_per_second": run_tokens / run_seconds,
            }
        )
    gpu_snapshot_after = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.used,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits",
        ],
        text=True,
    )
    versions = packages(
        [
            "vllm",
            "torch",
            "transformers",
            "huggingface_hub",
            "compressed-tensors",
            "flashinfer-python",
            "safetensors",
        ]
    )
    pip_check = subprocess.run(
        ["python3", "-m", "pip", "check"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "suite": "vllm",
        "model": model_id,
        "model_revision": revision,
        "model_bytes": model_bytes,
        "model_gib": model_bytes / 1024**3,
        "download_seconds": download_seconds,
        "download_mib_per_second": (
            model_bytes / 1024**2 / download_seconds
            if download_seconds
            else None
        ),
        "device_count": count,
        "tensor_parallel_size": count,
        "nccl_probe_seconds": nccl_seconds,
        "nccl": "passed" if count > 1 else "single-gpu",
        "versions": versions,
        "pip_check_exit_code": pip_check.returncode,
        "pip_check_output": pip_check.stdout[-2000:],
        "server_ready_seconds": server_ready_seconds,
        "cold_first_request_seconds": warmup_seconds,
        "unauthenticated_api_status": unauth_status,
        "gpu_snapshot": gpu_snapshot.splitlines(),
        "gpu_snapshot_after_inference": gpu_snapshot_after.splitlines(),
        "inference_seconds": inference_seconds,
        "completion_tokens": completion_tokens,
        "tokens_per_second": completion_tokens / inference_seconds,
        "inference_runs": inference_runs,
        "response_preview": message[:500],
    }))
finally:
    if server.poll() is None:
        os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)
            server.wait(timeout=10)
    log_handle.close()
"""
        body = body.replace("EXPECTED_GPU_COUNT", str(gpu_count))
    elif suite == "vllm-cache":
        body = r"""
import errno
import os
import secrets
import signal
import socket
import threading
import urllib.error
import urllib.request
from pathlib import Path

if EXPECTED_GPU_COUNT not in {1, 2}:
    raise RuntimeError(
        "shared-cache LLM qualification supports only measured 1- or 2-GPU scopes"
    )
tensor_parallel_size = EXPECTED_GPU_COUNT
if len(EXPECTED_CACHE_IDS_JSON) != 1:
    raise RuntimeError("exactly one approved cache model is required")

cache_id = EXPECTED_CACHE_IDS_JSON[0]
catalog_model_id = EXPECTED_MODEL_ID_JSON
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
    path
    for root, _, files in os.walk("/workspace", followlinks=False)
    for name in files
    if name.endswith(".safetensors")
    for path in [Path(root) / name]
    if path.is_file() and not path.is_symlink()
]
if workspace_weights:
    raise RuntimeError("shared model weights were copied into customer workspace")

api_key = secrets.token_hex(24)
def free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
    finally:
        sock.close()

port = free_port()
log_path = Path("/workspace/vllm-cache-qualification.log")
log_handle = log_path.open("w", encoding="utf-8")
server_environment = {
    **os.environ,
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "VLLM_USAGE_SOURCE": "coresome-qualification",
    "VLLM_LOGGING_LEVEL": "WARNING",
    "VLLM_NO_USAGE_STATS": "1",
}
server_command = [
    "vllm",
    "serve",
    str(model_root),
    "--served-model-name",
    catalog_model_id,
    "--host",
    "127.0.0.1",
    "--port",
    str(port),
    "--api-key",
    api_key,
    "--tensor-parallel-size",
    str(tensor_parallel_size),
    "--dtype",
    "bfloat16",
    "--max-model-len",
    "2048",
    "--max-num-seqs",
    "4",
    "--gpu-memory-utilization",
    "0.86",
    "--enforce-eager",
]
server_started = time.perf_counter()
server = subprocess.Popen(
    server_command,
    env=server_environment,
    stdout=log_handle,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
base_url = f"http://127.0.0.1:{port}"

monitor_stop = threading.Event()
peak_memory = [0]

def monitor_gpu():
    while not monitor_stop.is_set():
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                text=True,
                timeout=5,
            )
            value = max(int(float(line.strip())) for line in output.splitlines() if line.strip())
            if value > peak_memory[0]:
                peak_memory[0] = value
        except Exception:
            pass
        monitor_stop.wait(0.5)

monitor = threading.Thread(target=monitor_gpu, daemon=True)
monitor.start()

def request_json(path, *, method="GET", body=None, authorized=True, timeout=300):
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

try:
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log_handle.flush()
            log_text = log_path.read_text(encoding="utf-8", errors="replace").replace(api_key, "[redacted]")
            raise RuntimeError(
                f"vLLM server exited before ready ({server.returncode}): "
                + log_text[-2000:]
            )
        try:
            with urllib.request.urlopen(base_url + "/health", timeout=2) as response:
                if response.status == 200:
                    break
        except Exception:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("timed out waiting for shared-cache vLLM readiness")
    server_ready_seconds = time.perf_counter() - server_started

    try:
        request_json("/v1/models", authorized=False)
        unauthenticated_status = 200
    except urllib.error.HTTPError as error:
        unauthenticated_status = error.code
    if unauthenticated_status != 401:
        raise RuntimeError(
            f"vLLM API did not reject unauthenticated listing ({unauthenticated_status})"
        )

    models_status, models_payload = request_json("/v1/models")
    if models_status != 200 or not models_payload.get("data"):
        raise RuntimeError("vLLM model listing failed")
    served = [item.get("id") for item in models_payload["data"]]
    if catalog_model_id not in served:
        raise RuntimeError(f"served model list mismatch: {served}")

    def generate(prompt, max_tokens):
        started = time.perf_counter()
        status, payload = request_json(
            "/v1/chat/completions",
            method="POST",
            body={
                "model": catalog_model_id,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": max_tokens,
            },
        )
        elapsed = time.perf_counter() - started
        if status != 200:
            raise RuntimeError(f"vLLM completion returned HTTP {status}")
        usage = payload.get("usage") or {}
        tokens = int(usage.get("completion_tokens") or 0)
        message = ((payload.get("choices") or [{}])[0].get("message") or {})
        text = str(message.get("content") or message.get("reasoning_content") or "")
        if tokens <= 0 or not text.strip():
            raise RuntimeError("vLLM returned no generated content")
        return elapsed, tokens, text

    warmup_seconds, warmup_tokens, _ = generate(
        "Reply with one short sentence about GPU memory.", 48
    )
    inference_seconds, completion_tokens, response_text = generate(
        "Write a short Python function that computes the SHA-256 of a byte string, then explain it in one sentence.",
        256,
    )
    compute_processes = subprocess.check_output(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
        text=True,
        timeout=20,
    )
    versions = packages(["vllm", "torch", "transformers", "safetensors"])
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "suite": "vllm-cache",
        "catalog_model_id": catalog_model_id,
        "cache_ids": EXPECTED_CACHE_IDS_JSON,
        "weight_files": [path.name for path in weight_files],
        "shared_checkpoint_readonly": True,
        "workspace_weight_files": len(workspace_weights),
        "device_count": EXPECTED_GPU_COUNT,
        "tensor_parallel_size": tensor_parallel_size,
        "max_model_len": 2048,
        "gpu_memory_utilization": 0.86,
        "server_ready_seconds": server_ready_seconds,
        "peak_gpu_memory_mb": peak_memory[0],
        "unauthenticated_api_status": unauthenticated_status,
        "served_models": served,
        "warmup_seconds": warmup_seconds,
        "warmup_tokens": warmup_tokens,
        "inference_seconds": inference_seconds,
        "completion_tokens": completion_tokens,
        "tokens_per_second": completion_tokens / inference_seconds,
        "response_preview": response_text[:500],
        "gpu_compute_processes": compute_processes.splitlines(),
        "versions": versions,
    }))
finally:
    monitor_stop.set()
    monitor.join(timeout=5)
    if server.poll() is None:
        os.killpg(server.pid, signal.SIGTERM)
        try:
            server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(server.pid, signal.SIGKILL)
            server.wait(timeout=10)
    log_handle.close()
"""
    else:
        raise ValueError(f"unsupported suite: {suite}")
    script = common + "\n" + body
    if suite == "ubuntu-cuda":
        model_counts: dict[str, int] = {}
        for model in expected_models or []:
            model_counts[model] = model_counts.get(model, 0) + 1
        script = script.replace(
            "EXPECTED_GPU_COUNT", str(gpu_count)
        ).replace(
            "EXPECTED_MODEL_COUNTS_JSON",
            json.dumps(model_counts if expected_models else None, sort_keys=True),
        )
    if suite in {"comfyui-sdxl", "vllm-cache"}:
        script = script.replace(
            "EXPECTED_GPU_COUNT", str(gpu_count)
        ).replace(
            "EXPECTED_MODEL_ID_JSON",
            json.dumps(model_id or ""),
        ).replace(
            "EXPECTED_CACHE_IDS_JSON",
            json.dumps(list(model_cache_ids or []), sort_keys=True),
        )
    if suite in {"comfyui-sd15", "comfyui-wan"}:
        script = script.replace(
            "EXPECTED_COMFY_MODEL_JSON",
            json.dumps("sd15" if suite == "comfyui-sd15" else "wan21-t2v-1.3b"),
        )
    return script


def request_ok(
    bridge: ControlBridge,
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    idempotency: str | None = None,
) -> tuple[int, Any]:
    status, payload = bridge.request(
        method, path, body=body, idempotency=idempotency
    )
    if status < 200 or status >= 300:
        raise RuntimeError(f"{method} {path} returned {status}: {payload}")
    return status, payload


def terminate_and_verify(
    bridge: ControlBridge,
    deployment_id: str,
    rig: str,
    selected_miners: set[str],
    selected_uuids: set[str],
    baseline: dict[str, Any],
    audit_key: Path,
) -> dict:
    _, current_instance = request_ok(
        bridge, "GET", f"/api/v1/instances/{deployment_id}"
    )
    if current_instance["status"] not in {"TERMINATED", "FAILED"}:
        request_ok(
            bridge,
            "POST",
            f"/api/v1/instances/{deployment_id}/terminate",
            body={},
        )
    wait_for(
        lambda: request_ok(
            bridge, "GET", f"/api/v1/instances/{deployment_id}"
        )[1]["status"]
        in {"TERMINATED", "FAILED"},
        timeout=180,
        label=f"{deployment_id} termination",
    )

    def restored() -> bool:
        current = host_snapshot(rig, audit_key)
        if current["power_limits"] != baseline["power_limits"]:
            return False
        if set(current["miners"]) != set(baseline["miners"]):
            return False
        # The released fixture is intentionally recreated by systemd and
        # therefore receives a new container ID. Every unrelated miner must
        # retain its exact pre-test identity.
        host_restored = all(
            current["miners"][name] == container_id
            for name, container_id in baseline["miners"].items()
            if name not in selected_miners
        )
        if not host_restored:
            return False
        # Preserve the scheduler's conservative fencing: agent-local claim
        # reconciliation happens on the next heartbeat, which can be a few
        # seconds after the mining container is visible again.
        _, overview = request_ok(
            bridge, "GET", "/api/v1/overview"
        )
        control_gpus = {
            gpu["uuid"]: gpu
            for gpu in overview.get("gpus", [])
            if gpu.get("uuid") in selected_uuids
        }
        return len(control_gpus) == len(selected_uuids) and all(
            gpu.get("state") == "MINING"
            and not gpu.get("instance_id")
            and not gpu.get("orphaned_local_claim")
            for gpu in control_gpus.values()
        )

    wait_for(restored, timeout=180, label=f"{rig} mining restoration")
    return host_snapshot(rig, audit_key)


def qualify_case(
    bridge: ControlBridge,
    audit_key: Path,
    private_key: Path,
    public_key: str,
    *,
    image_ref: str,
    image_id: str,
    registry_digest: str,
    template_id: str,
    suite: str,
    rig: str,
    gpu_models: list[str],
    gpu_count: int,
    exact_gpu_uuids: list[str] | None = None,
    cuda_version: str = "12.8.1",
    require_same_numa: bool = False,
    keep_case: bool = False,
    vcpus: int | None = None,
    memory_mb: int | None = None,
    storage_gb: int | None = None,
    model_id: str | None = None,
    model_cache_ids: list[str] | None = None,
    template_version: str = "phase2b2",
    model_cache_revisions: dict[str, str] | None = None,
    custom_script: str | None = None,
    workload_timeout_s: float | None = None,
    workload_runner: Callable[..., dict[str, Any]] | None = None,
    workload_diagnostics: Callable[[str, Path, str], dict[str, Any]] | None = None,
    persistent_output_probe: str | None = None,
    retain_unverified_measurement: Callable[[dict[str, Any]], None] | None = None,
    managed_inference: bool = False,
    creator_portability: bool = False,
    before_restart: Callable[[], None] | None = None,
    persistence_timeout_s: float = 30,
) -> dict:
    overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in overview["hosts"] if item["host_id"] == rig)
    allowed_models = set(gpu_models)
    if not allowed_models:
        raise RuntimeError("at least one GPU model is required")
    gpus = sorted(
        [
            gpu
            for gpu in overview["gpus"]
            if gpu["host_id"] == rig
            and gpu["model"] in allowed_models
            and gpu["commercial_qualified"]
            and gpu["state"] == "MINING"
            and not gpu.get("instance_id")
            and not gpu.get("orphaned_local_claim")
        ],
        key=lambda item: item["uuid"],
    )
    if exact_gpu_uuids:
        selected = list(exact_gpu_uuids)
        if len(selected) != gpu_count or len(set(selected)) != gpu_count:
            raise RuntimeError(
                "exact GPU UUID list must contain one unique UUID per GPU"
            )
        available = {item["uuid"] for item in gpus}
        missing = sorted(set(selected) - available)
        if missing:
            raise RuntimeError(
                f"{rig} requested GPUs are not available for "
                f"{', '.join(sorted(allowed_models))}: "
                + ", ".join(missing)
            )
    elif require_same_numa:
        groups: dict[int, list[str]] = {}
        for item in gpus:
            node = (item.get("topology") or {}).get("numa_node")
            if isinstance(node, bool) or not isinstance(node, int) or node < 0:
                continue
            groups.setdefault(node, []).append(item["uuid"])
        candidates = [
            (node, sorted(uuids))
            for node, uuids in sorted(groups.items())
            if len(uuids) >= gpu_count
        ]
        if not candidates:
            raise RuntimeError(
                f"{rig} has no NUMA node with {gpu_count} available "
                f"{', '.join(sorted(allowed_models))} GPUs"
            )
        selected = candidates[0][1][:gpu_count]
    else:
        if len(gpus) < gpu_count:
            raise RuntimeError(
                f"{rig} {', '.join(sorted(allowed_models))} has "
                f"{len(gpus)} available, need {gpu_count}"
            )
        selected = [item["uuid"] for item in gpus[:gpu_count]]
    selected_miners = {miner_name(item) for item in selected}
    baseline = host_snapshot(rig, audit_key)
    if not selected_miners.issubset(baseline["miners"]):
        raise RuntimeError(
            f"{rig} selected miners missing from baseline: "
            + ", ".join(sorted(selected_miners - set(baseline["miners"])))
        )
    selected_rows = [item for item in gpus if item["uuid"] in set(selected)]
    selected_models = sorted({str(item["model"]) for item in selected_rows})
    mixed_models = len(selected_models) > 1
    nominal_gib_by_uuid = {
        item["uuid"]: max(1, int((int(item["vram_mb"]) + 512) // 1024))
        for item in selected_rows
    }
    effective_vcpus = (
        int(vcpus) if vcpus is not None else 8 * gpu_count
    )
    effective_memory_mb = (
        int(memory_mb)
        if memory_mb is not None
        else sum(nominal_gib_by_uuid[uuid] * 1024 for uuid in selected)
    )
    effective_storage_gb = (
        int(storage_gb) if storage_gb is not None else 20 * gpu_count
    )
    storage = host.get("storage") or {}
    included = storage.get("included_resources_effective_at")
    resource_policy: dict[str, Any] = {}
    if included:
        if not set(selected).issubset(storage.get("included_eligible_gpu_uuids") or ()):
            raise RuntimeError(f"{rig} selected GPUs are outside the current included-resource offer")
        effective_vcpus = int(storage["included_vcpus_per_gpu"]) * gpu_count
        effective_memory_mb = 1024 * sum(
            included_system_ram_gib(
                rig, item["model"], int(item["vram_mb"]), bool(storage.get(SYSTEM_RAM_POLICY_KEY)),
            )
            for item in selected_rows
        )
        effective_storage_gb = int(storage["included_workspace_gib_per_gpu"]) * gpu_count
        if min(effective_vcpus, effective_memory_mb, effective_storage_gb) <= 0:
            raise RuntimeError(f"{rig} does not have a complete included-resource offer")
        for requested, authoritative in (
            (vcpus, effective_vcpus),
            (memory_mb, effective_memory_mb),
            (storage_gb, effective_storage_gb),
        ):
            if requested is not None and requested != authoritative:
                raise RuntimeError("Explicit qualification resources disagree with the included-resource offer")
        resource_policy = {
            "included_resources_effective_at": included,
            "adaptive_cpu_effective_at": storage.get("adaptive_cpu_effective_at"),
            SYSTEM_RAM_POLICY_KEY: storage.get(SYSTEM_RAM_POLICY_KEY),
            "stop_mode": "storage_only",
        }
    contract = {
        "qualification_id": f"live-{template_id}-{image_id[:19]}",
        "template_id": template_id,
        "template_version": template_version,
        "cuda_version": cuda_version,
        "image": image_ref,
        "registry_digest": registry_digest,
        "image_digest": image_id,
        "gpu_model": "__MIXED__" if mixed_models else selected_models[0],
        "gpu_models": selected_models,
        "gpu_count": gpu_count,
        "driver_min": "580.178.04",
        "driver_max_exclusive": "581.0.0",
        "allow_shared_pcie": True,
        "allow_shared_iommu": True,
        "require_same_numa": require_same_numa,
        "signature_required": True,
        "sbom_required": True,
    }
    if model_cache_revisions:
        contract["cache_revisions"] = model_cache_revisions
    if creator_portability:
        from coresome.creator_capabilities import VIDEO_SCOPES
        if (suite not in {"phase243-installed-source", "phase243-installed-target"}
                or template_id != "comfyui-video" or keep_case or managed_inference
                or not any(scope.host == rig and scope.count == gpu_count and scope.model_id == model_id
                           and (image_id, registry_digest) in scope.runtime_images
                           and all(contract.get("cache_revisions", {}).get(k) == v for k, v in scope.caches)
                           for scope in VIDEO_SCOPES)):
            raise RuntimeError("The transfer probe requires a dedicated signed Studio deployment.")
        contract["creator_portability"] = True
    if managed_inference:
        from coresome.inference_profiles import matched_profile

        if matched_profile(model_id, contract, gpu_count) is None:
            raise RuntimeError("The requested canary lacks an exact managed inference profile.")
        contract["managed_inference"] = True
    name = f"qual-{suite}-{rig}-{gpu_count}g-{int(time.time())}"
    started = time.monotonic()
    _, created = request_ok(
        bridge,
        "POST",
        "/api/v1/instances",
        idempotency=f"phase2b2-qual:{uuid.uuid4()}",
        body={
            # Use the commercial customer owner shape so the scheduler applies
            # the same guaranteed standard-package capacity qualification as
            # a real customer deployment.
            "owner": "customer:phase2b2-qualification",
            "name": name,
            "image": image_ref,
            "gpu_count": gpu_count,
            "gpu_uuids": selected,
            "vcpus": effective_vcpus,
            "memory_mb": effective_memory_mb,
            "storage_gb": effective_storage_gb,
            "ssh_public_key": public_key,
            "env": {"CORESOME_QUALIFICATION": "phase2b2"},
            "preferred_host": rig,
            "same_model_only": not mixed_models,
            "template_qualification": contract,
            "model_id": model_id,
            "model_cache_ids": list(model_cache_ids or []),
            **resource_policy,
        },
    )
    deployment_id = created["id"]
    touched_uuids = set(selected)
    measured_result = None
    try:
        def ready_instance() -> dict | None:
            _, item = request_ok(
                bridge, "GET", f"/api/v1/instances/{deployment_id}"
            )
            if item["status"] == "READY":
                return item
            if item["status"] in {"FAILED", "TERMINATED", "INTERRUPTED"}:
                raise RuntimeError(
                    f"{name} terminated during provisioning: "
                    f"{item['status']} ({item.get('status_reason')}): "
                    f"{item.get('error') or item.get('error_message') or ''}"
                )
            return None

        deployment = wait_for(
            ready_instance,
            timeout=300,
            label=f"{name} READY",
        )
        provisioning_seconds = time.monotonic() - started
        current = host_snapshot(rig, audit_key)
        expected_miners = {
            key: value
            for key, value in baseline["miners"].items()
            if key not in selected_miners
        }
        if current["miners"] != expected_miners:
            raise RuntimeError(
                f"{rig} mining isolation mismatch during {deployment_id}"
            )
        if current["power_limits"] != baseline["power_limits"]:
            raise RuntimeError(
                f"{rig} GPU power limit changed during allocation"
            )
        known_hosts = private_key.parent / f"known-hosts-{deployment_id}"
        fingerprint = verify_instance_host_key(
            private_key, deployment, known_hosts
        )
        workload = (workload_runner or remote_script)(
            private_key,
            deployment,
            custom_script
            if custom_script is not None
            else workload_script(
                suite,
                gpu_count,
                expected_models=[
                    str(item["model"]) for item in selected_rows
                ],
                model_id=model_id,
                model_cache_ids=model_cache_ids,
            ),
            known_hosts,
            timeout=(
                workload_timeout_s
                or (
                    1800
                    if custom_script is not None
                    or suite
                    in {"pytorch-qwen", "vllm", "vllm-cache", "comfyui-sdxl"}
                    else 600
                )
            ),
        )
        if workload_diagnostics is not None:
            workload["runtime_diagnostics"] = workload_diagnostics(rig, audit_key, deployment_id)
        if persistent_output_probe is not None:
            output_before = remote_script(
                private_key, deployment, persistent_output_probe, known_hosts, timeout=persistence_timeout_s,
            )
            path = f"/api/v1/instances/{deployment_id}"
            request_ok(bridge, "POST", path + "/stop")

            def stopped_instance() -> dict | None:
                details = request_ok(bridge, "GET", path)[1]
                if details["status"] in {"FAILED", "TERMINATED", "INTERRUPTED"}:
                    raise RuntimeError(f"qualification could not stop: {details['status']}")
                return details if details["status"] == "STOPPED" else None

            stopped = wait_for(stopped_instance, timeout=180, label=f"{name} STOPPED")
            if stopped["storage_state"] != "RETAINED":
                raise RuntimeError("stopped qualification failed to retain storage")
            if before_restart is not None:
                before_restart()
            _, restart = request_ok(bridge, "POST", path + "/start")
            restarted_gpus = {gpu["gpu_uuid"] for gpu in restart["gpus"]}
            touched_uuids.update(restarted_gpus)
            selected_miners.update(map(miner_name, restarted_gpus))
            deployment = wait_for(ready_instance, timeout=300, label=f"{name} READY after Start")
            restart_fingerprint = verify_instance_host_key(private_key, deployment, known_hosts)
            output_after = remote_script(
                private_key, deployment, persistent_output_probe, known_hosts, timeout=persistence_timeout_s,
            )
            if restart_fingerprint != fingerprint or output_before != output_after:
                raise RuntimeError("instance connection identity or generated outputs changed across Stop/Start")
            workload["stop_start"] = {
                "workspace_storage_retained": True, "ssh_identity_preserved": True,
                "outputs_verified": len(output_after["outputs"]), "application_ready": True,
            }
        result = {
            "name": name,
            "deployment_id": deployment_id,
            "suite": suite,
            "rig": rig,
            "gpu_model": contract["gpu_model"],
            "gpu_models": selected_models,
            "gpu_count": gpu_count,
            "gpu_uuids": selected,
            "requested_resources": {
                "vcpus": effective_vcpus,
                "memory_mb": effective_memory_mb,
                "storage_gb": effective_storage_gb,
            },
            "model_id": model_id,
            "model_cache_ids": list(model_cache_ids or []),
            "gpu_driver_versions": {
                item["uuid"]: item.get("driver_version")
                for item in gpus
                if item["uuid"] in selected
            },
            "gpu_topologies": {
                item["uuid"]: item.get("topology") or {}
                for item in gpus
                if item["uuid"] in selected
            },
            "image_ref": image_ref,
            "registry_digest": registry_digest,
            "image_id": image_id,
            "host_key_fingerprint": fingerprint,
            "provisioning_seconds": round(provisioning_seconds, 3),
            "unrelated_miners_verified": len(expected_miners),
            "power_limits_unchanged": True,
            "workload": workload,
        }
        measured_result = result
        if keep_case:
            result["status"] = "READY_KEPT"
            return result
        terminate_and_verify(
            bridge,
            deployment_id,
            rig,
            selected_miners,
            touched_uuids,
            baseline,
            audit_key,
        )
        result["terminated"] = True
        return result
    except BaseException:
        # A failed assertion or workload must never leave a paid allocation
        # orphaned. Release through the real API and wait for exact mining
        # container restoration before returning the original error.
        if persistent_output_probe is not None:
            try:
                details = request_ok(bridge, "GET", f"/api/v1/instances/{deployment_id}")[1]
                touched_uuids.update(gpu["gpu_uuid"] for gpu in details["gpus"])
                selected_miners.update(map(miner_name, touched_uuids))
            except Exception:
                # The termination path must still attempt its own fresh inventory read.
                pass
        try:
            terminate_and_verify(
                bridge,
                deployment_id,
                rig,
                selected_miners,
                touched_uuids,
                baseline,
                audit_key,
            )
        except Exception as cleanup_error:
            if retain_unverified_measurement is not None and measured_result is not None:
                try:
                    retain_unverified_measurement({**measured_result, "cleanup_verified": False})
                except Exception as evidence_error:
                    cleanup_error.add_note(f"Unverified workload evidence could not be retained: {type(evidence_error).__name__}")
            raise RuntimeError(
                f"qualification failed and cleanup also failed for "
                f"{deployment_id}: {cleanup_error}"
            ) from cleanup_error
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-ref", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--template-id", required=True)
    parser.add_argument("--suite", required=True)
    parser.add_argument("--rig", required=True, choices=sorted(HOSTS))
    parser.add_argument("--model")
    parser.add_argument(
        "--gpu-model",
        action="append",
        dest="gpu_models",
        help="GPU model scope; repeat for mixed-model generic qualification",
    )
    parser.add_argument("--vcpus", type=int)
    parser.add_argument("--memory-mb", type=int)
    parser.add_argument("--storage-gb", type=int)
    parser.add_argument("--model-id")
    parser.add_argument(
        "--model-cache-id",
        action="append",
        dest="model_cache_ids",
    )
    parser.add_argument("--template-version", default="phase2b2")
    parser.add_argument(
        "--gpu-count", type=int, required=True
    )
    parser.add_argument(
        "--gpu-uuid",
        action="append",
        dest="gpu_uuids",
        help="Exact qualified GPU UUID to include; may be repeated",
    )
    parser.add_argument("--cuda-version", default="12.8.1")
    parser.add_argument("--require-same-numa", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--audit-key",
        type=Path,
        default=Path.home() / ".ssh/pcg-rig-audit-ed25519",
    )
    parser.add_argument(
        "--vps-key",
        type=Path,
        default=Path.home() / ".ssh/pcg-hostinger-edge-ed25519",
    )
    parser.add_argument("--vps-host", default="100.119.169.43")
    args = parser.parse_args()
    requested_models = list(args.gpu_models or [])
    if args.model:
        requested_models.append(args.model)
    if not requested_models:
        parser.error("--model or --gpu-model is required")
    requested_models = sorted(set(requested_models))
    registry_match = REGISTRY_IMAGE_RE.fullmatch(args.image_ref)
    if registry_match is None:
        parser.error("--image-ref must end in an immutable sha256 registry digest")
    registry_digest = registry_match.group(1)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", args.image_id):
        parser.error("--image-id must be a Docker local sha256 image ID")
    with tempfile.TemporaryDirectory(
        prefix="coresome-phase2b2-qual-"
    ) as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        private_key = root / "id_ed25519"
        run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-C",
                "phase2b2-qualification",
                "-f",
                str(private_key),
            ]
        )
        public_key = Path(str(private_key) + ".pub").read_text(
            encoding="utf-8"
        ).strip()
        bridge = ControlBridge(args.vps_key, args.vps_host)
        try:
            result = qualify_case(
                bridge,
                args.audit_key,
                private_key,
                public_key,
                image_ref=args.image_ref,
                image_id=args.image_id,
                registry_digest=registry_digest,
                template_id=args.template_id,
                suite=args.suite,
                rig=args.rig,
                gpu_models=requested_models,
                gpu_count=args.gpu_count,
                exact_gpu_uuids=args.gpu_uuids,
                cuda_version=args.cuda_version,
                require_same_numa=args.require_same_numa,
                vcpus=args.vcpus,
                memory_mb=args.memory_mb,
                storage_gb=args.storage_gb,
                model_id=args.model_id,
                model_cache_ids=args.model_cache_ids,
                template_version=args.template_version,
            )
        finally:
            bridge.close()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
