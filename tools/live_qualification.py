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
from typing import Any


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
    def __init__(self, key: Path, host: str) -> None:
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
            "python3 -u -c " + shlex.quote(REMOTE_CONTROL_BRIDGE),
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


def run(command: list[str], *, timeout: float = 180) -> str:
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command[:4])} failed ({result.returncode}): "
            + result.stderr[-1000:]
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
    encoded = base64.b64encode(script.encode("utf-8")).decode("ascii")
    command = (
        "python3 -c "
        + shlex.quote(
            "import base64;"
            f"exec(base64.b64decode('{encoded}').decode('utf-8'))"
        )
    )
    ssh = deployment["ssh"]
    output = run(
        ssh_base(
            private_key,
            ssh["user"],
            ssh["host"],
            int(ssh["port"]),
            known_hosts,
        )
        + [command],
        timeout=timeout,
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


def workload_script(suite: str, gpu_count: int) -> str:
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
subprocess.run(["jupyter", "--version"], check=True)
subprocess.run([
    "jupyter", "nbconvert", "--to", "notebook", "--execute",
    "/opt/coresome/examples/cuda-check.ipynb",
    "--output", "cuda-check-executed.ipynb",
    "--output-dir", "/workspace"
], check=True, timeout=180)
import torch
if torch.cuda.device_count() != EXPECTED_GPU_COUNT:
    raise RuntimeError("Jupyter notebook GPU count mismatch")
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "suite": "jupyterlab",
    "python": platform.python_version(),
    "torch": torch.__version__,
    "cuda": torch.version.cuda,
    "device_count": torch.cuda.device_count(),
    "notebook_executed": "/workspace/cuda-check-executed.ipynb",
}))
"""
        body = body.replace("EXPECTED_GPU_COUNT", str(gpu_count))
    elif suite == "pytorch-qwen":
        body = r"""
import os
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
    "torch_version": __import__("torch").__version__,
    "cuda_version": __import__("torch").version.cuda,
    "device_count": __import__("torch").cuda.device_count(),
}))
"""
    else:
        raise ValueError(f"unsupported suite: {suite}")
    return common + "\n" + body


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
    baseline: dict[str, Any],
    audit_key: Path,
) -> dict:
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
        == "TERMINATED",
        timeout=180,
        label=f"{deployment_id} termination",
    )

    def restored() -> bool:
        current = host_snapshot(rig, audit_key)
        return (
            current["miners"] == baseline["miners"]
            and current["power_limits"] == baseline["power_limits"]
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
    model: str,
    gpu_count: int,
    exact_gpu_uuids: list[str] | None = None,
    cuda_version: str = "12.8.1",
    keep_case: bool = False,
) -> dict:
    overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in overview["hosts"] if item["host_id"] == rig)
    gpus = sorted(
        [
            gpu
            for gpu in overview["gpus"]
            if gpu["host_id"] == rig
            and gpu["model"] == model
            and gpu["commercial_qualified"]
            and gpu["state"] == "MINING"
            and not gpu.get("instance_id")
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
                f"{rig} requested GPUs are not available for {model}: "
                + ", ".join(missing)
            )
    else:
        if len(gpus) < gpu_count:
            raise RuntimeError(
                f"{rig} {model} has {len(gpus)} available, need {gpu_count}"
            )
        selected = [item["uuid"] for item in gpus[:gpu_count]]
    selected_miners = {miner_name(item) for item in selected}
    baseline = host_snapshot(rig, audit_key)
    if not selected_miners.issubset(baseline["miners"]):
        raise RuntimeError(
            f"{rig} selected miners missing from baseline: "
            + ", ".join(sorted(selected_miners - set(baseline["miners"])))
        )
    nominal_mib = int(gpus[0]["vram_mb"])
    nominal_gib = max(1, int((nominal_mib + 512) // 1024))
    contract = {
        "qualification_id": f"live-{template_id}-{image_id[:19]}",
        "template_id": template_id,
        "template_version": "phase2b2",
        "cuda_version": cuda_version,
        "image": image_ref,
        "registry_digest": registry_digest,
        "image_digest": image_id,
        "gpu_model": model,
        "gpu_count": gpu_count,
        "driver_min": "580.178.04",
        "driver_max_exclusive": "581.0.0",
        "allow_shared_pcie": True,
        "allow_shared_iommu": True,
        "signature_required": True,
        "sbom_required": True,
    }
    name = f"qual-{suite}-{rig}-{gpu_count}g-{int(time.time())}"
    started = time.monotonic()
    _, created = request_ok(
        bridge,
        "POST",
        "/api/v1/instances",
        idempotency=f"phase2b2-qual:{uuid.uuid4()}",
        body={
            "owner": "phase2b2-qualification",
            "name": name,
            "image": image_ref,
            "gpu_count": gpu_count,
            "gpu_uuids": selected,
            "vcpus": 8 * gpu_count,
            "memory_mb": nominal_gib * 1024 * gpu_count,
            "storage_gb": 20 * gpu_count,
            "ssh_public_key": public_key,
            "env": {"CORESOME_QUALIFICATION": "phase2b2"},
            "preferred_host": rig,
            "same_model_only": True,
            "template_qualification": contract,
        },
    )
    deployment_id = created["id"]
    try:
        def ready_instance() -> dict | None:
            _, item = request_ok(
                bridge, "GET", f"/api/v1/instances/{deployment_id}"
            )
            return item if item["status"] == "READY" else None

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
        workload = remote_script(
            private_key,
            deployment,
            workload_script(suite, gpu_count),
            known_hosts,
            timeout=1800 if suite == "pytorch-qwen" else 600,
        )
        result = {
            "name": name,
            "deployment_id": deployment_id,
            "suite": suite,
            "rig": rig,
            "gpu_model": model,
            "gpu_count": gpu_count,
            "gpu_uuids": selected,
            "image_ref": image_ref,
            "registry_digest": registry_digest,
            "image_id": image_id,
            "host_key_fingerprint": fingerprint,
            "provisioning_seconds": round(provisioning_seconds, 3),
            "unrelated_miners_verified": len(expected_miners),
            "power_limits_unchanged": True,
            "workload": workload,
        }
        if keep_case:
            result["status"] = "READY_KEPT"
            return result
        terminate_and_verify(
            bridge,
            deployment_id,
            rig,
            selected_miners,
            baseline,
            audit_key,
        )
        result["terminated"] = True
        return result
    except BaseException:
        # A failed assertion or workload must never leave a paid allocation
        # orphaned. Release through the real API and wait for exact mining
        # container restoration before returning the original error.
        try:
            terminate_and_verify(
                bridge,
                deployment_id,
                rig,
                selected_miners,
                baseline,
                audit_key,
            )
        except Exception as cleanup_error:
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
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--gpu-count", type=int, required=True, choices=range(1, 7)
    )
    parser.add_argument(
        "--gpu-uuid",
        action="append",
        dest="gpu_uuids",
        help="Exact qualified GPU UUID to include; may be repeated",
    )
    parser.add_argument("--cuda-version", default="12.8.1")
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
                model=args.model,
                gpu_count=args.gpu_count,
                exact_gpu_uuids=args.gpu_uuids,
                cuda_version=args.cuda_version,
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
