"""Supervise the workload SSH service and optional loopback-only JupyterLab.

This file is copied into each deployment's host-owned, read-only runtime
mount and runs as PID 1 inside the customer container. It keeps all internal
configuration out of customer-controlled paths and never logs secrets.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


RUNTIME = Path("/run/coresome")
SSHD_ENV = {
    **os.environ,
    "LD_PRELOAD": "/run/coresome/sshd-audit-compat.so",
}
SSHD_COMMAND = [
    "/usr/sbin/sshd",
    "-D",
    "-e",
    "-h",
    "/run/coresome/ssh_host_ed25519_key",
    "-o",
    "AuthorizedKeysFile=/run/coresome/authorized_keys",
    "-o",
    "StrictModes=no",
    "-o",
    "PermitUserEnvironment=yes",
    "-o",
    "PasswordAuthentication=no",
    "-o",
    "KbdInteractiveAuthentication=no",
    "-o",
    "PermitRootLogin=prohibit-password",
    "-o",
    "AllowUsers=root",
    "-o",
    "UsePAM=no",
    "-o",
    "DisableForwarding=yes",
    "-o",
    "AllowTcpForwarding=no",
    "-o",
    "AllowStreamLocalForwarding=no",
    "-o",
    "AllowAgentForwarding=no",
    "-o",
    "X11Forwarding=no",
    "-o",
    "GatewayPorts=no",
    "-o",
    "PermitTunnel=no",
    "-o",
    "ForceCommand=/run/coresome/ssh-session.sh",
    "-o",
    "PrintMotd=no",
]


def _log(message: str) -> None:
    print(f"coresome-runtime: {message}", file=sys.stderr, flush=True)


def _terminate(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _application_kind() -> str:
    value = os.environ.get("CORESOME_APPLICATION_KIND", "")
    return value if value in {"comfyui", "ollama", "audio", "training", "inference"} else ""


def _application_command(kind: str) -> list[str] | None:
    if kind == "comfyui":
        script = Path("/opt/ComfyUI/main.py")
        if not script.is_file():
            _log("ComfyUI is not installed in this template")
            return None
        return [
            "/usr/bin/python3",
            str(script),
            "--listen",
            "127.0.0.1",
            "--port",
            "8188",
            "--base-directory",
            "/workspace/ComfyUI",
            "--disable-auto-launch",
            "--disable-all-custom-nodes",
            "--disable-partner-nodes",
            "--disable-api-nodes",
        ]
    if kind == "inference":
        config = json.loads((RUNTIME / "application.json").read_text())
        model = config["model"]
        executable = shutil.which("vllm", path="/usr/local/bin:/usr/bin")
        if not executable:
            _log("The qualified vLLM executable is unavailable")
            return None
        return [
            executable, "serve", f"/opt/coresome/models/{model}", "--served-model-name", model,
            "--host", "127.0.0.1", "--port", "8899",
            "--tensor-parallel-size", str(config.get("gpu_count", 2)),
            "--dtype", "float16", "--max-model-len", str(config["context"]),
            "--max-num-seqs", "8", "--gpu-memory-utilization", "0.87", "--cpu-offload-gb", "0",
            "--enforce-eager", "--disable-uvicorn-access-log",
        ]
    if kind == "ollama":
        executable = Path("/usr/bin/ollama")
        if not executable.is_file():
            executable = Path("/usr/local/bin/ollama")
        if not executable.is_file():
            _log("Ollama is not installed in this template")
            return None
        return [str(executable), "serve"]
    return None


def _application_server_command(kind: str) -> list[str] | None:
    # The host agent mounts the reviewed helper read-only at /run/coresome.
    # Launch that exact verified copy so image releases cannot drift from the
    # application bridge or leave generic images without the helper.
    script = Path("/run/coresome/application_server.py")
    if not kind or kind == "inference" or not script.is_file():
        return None
    return ["/usr/bin/python3", "-I", str(script)]


def _inference_environment() -> dict[str, str]:
    inherited = {"LD_LIBRARY_PATH", "LANG", "CUDA_HOME", "NCCL_DEBUG", "PYTORCH_CUDA_ALLOC_CONF",
                 "CUDA_VISIBLE_DEVICES", "NVIDIA_VISIBLE_DEVICES", "NVIDIA_DRIVER_CAPABILITIES"}
    return {
        **{key: value for key, value in os.environ.items() if key in inherited},
        "PATH": "/usr/local/cuda/bin:/usr/local/nvidia/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/root",
        "XDG_CONFIG_HOME": "/workspace/.config",
        "XDG_CACHE_HOME": "/workspace/.cache",
        "XDG_DATA_HOME": "/workspace/.local/share",
        "HF_HOME": "/workspace/.cache/huggingface",
        "TORCH_HOME": "/workspace/.cache/torch",
        "TORCH_EXTENSIONS_DIR": "/workspace/.cache/torch_extensions",
        "CUDA_CACHE_PATH": "/workspace/.cache/cuda",
        "VLLM_CACHE_ROOT": "/workspace/.cache/vllm",
        "FLASHINFER_WORKSPACE_DIR": "/workspace/.cache/flashinfer",
        "TRITON_CACHE_DIR": "/workspace/.cache/triton",
        "TORCHINDUCTOR_CACHE_DIR": "/workspace/.cache/torchinductor",
        "TMPDIR": "/workspace/.tmp",
        "OMP_NUM_THREADS": "8",
        "MKL_NUM_THREADS": "8",
        "OPENBLAS_NUM_THREADS": "8",
        "VLLM_API_KEY": (RUNTIME / "inference-token").read_text().strip(),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "VLLM_NO_USAGE_STATS": "1",
        "USE_HUB_KERNELS": "NO",
    }


def _jupyter_command() -> list[str] | None:
    if os.environ.get("CORESOME_JUPYTER_ENABLED") != "1":
        return None
    path_id = os.environ.get("CORESOME_WORKSPACE_PATH_ID", "")
    if len(path_id) != 32 or any(
        character not in "0123456789abcdef" for character in path_id
    ):
        _log("Jupyter path identifier is invalid")
        return None
    token_path = RUNTIME / "jupyter-token"
    config_path = RUNTIME / "jupyter_server_config.py"
    try:
        token = token_path.read_text(encoding="utf-8").strip()
    except OSError:
        _log("Jupyter access material is unavailable")
        return None
    if len(token) < 32:
        _log("Jupyter access material is invalid")
        return None
    if not config_path.is_file():
        _log("Jupyter configuration is unavailable")
        return None
    executable = Path("/usr/local/bin/jupyter-lab")
    if not executable.is_file():
        executable = Path("/usr/bin/jupyter-lab")
    if not executable.is_file():
        _log("JupyterLab is not installed in this template")
        return None
    return [
        str(executable),
        "--no-browser",
        # The namespace is the customer container, not the host. The image's
        # supported runtime runs as UID 0 with the hardened capability set.
        "--allow-root",
        f"--config={config_path}",
    ]


def main() -> int:
    stopping = False

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    sshd: subprocess.Popen[bytes] | None = None
    jupyter: subprocess.Popen[bytes] | None = None
    jupyter_retry_at = 0.0
    jupyter_backoff = 1.0
    application_kind = _application_kind()
    application: subprocess.Popen[bytes] | None = None
    application_retry_at = 0.0
    application_backoff = 1.0
    app_server: subprocess.Popen[bytes] | None = None
    app_server_retry_at = 0.0
    app_server_backoff = 1.0
    try:
        sshd = subprocess.Popen(
            SSHD_COMMAND,
            stdin=subprocess.DEVNULL,
            env=SSHD_ENV,
        )
        while not stopping:
            if sshd.poll() is not None:
                _log("SSH service exited")
                return 1
            jupyter_command = _jupyter_command()
            now = time.monotonic()
            if (
                jupyter is None
                and jupyter_command is not None
                and now >= jupyter_retry_at
            ):
                jupyter = subprocess.Popen(
                    jupyter_command,
                    cwd="/workspace",
                    stdin=subprocess.DEVNULL,
                )
                jupyter_backoff = 1.0
            if jupyter is not None and jupyter.poll() is not None:
                _log("JupyterLab exited; restarting with bounded backoff")
                jupyter = None
                jupyter_retry_at = time.monotonic() + jupyter_backoff
                jupyter_backoff = min(jupyter_backoff * 2, 30.0)
            application_command = _application_command(application_kind)
            if (
                application is None
                and application_command is not None
                and now >= application_retry_at
            ):
                application_env = _inference_environment() if application_kind == "inference" else None
                application = subprocess.Popen(
                    application_command,
                    cwd="/workspace",
                    env=application_env,
                    stdin=subprocess.DEVNULL,
                    # Avoid engine error paths recording inference content in customer-visible logs.
                    stdout=subprocess.DEVNULL if application_env else None,
                    stderr=subprocess.DEVNULL if application_env else None,
                )
                application_backoff = 1.0
            if application is not None and application.poll() is not None:
                _log("Application process exited; restarting with bounded backoff")
                application = None
                application_retry_at = time.monotonic() + application_backoff
                application_backoff = min(application_backoff * 2, 30.0)
            app_server_command = _application_server_command(application_kind)
            if (
                app_server is None
                and app_server_command is not None
                and now >= app_server_retry_at
            ):
                app_server = subprocess.Popen(
                    app_server_command,
                    cwd="/workspace",
                    stdin=subprocess.DEVNULL,
                )
                app_server_backoff = 1.0
            if app_server is not None and app_server.poll() is not None:
                _log("Application bridge exited; restarting with bounded backoff")
                app_server = None
                app_server_retry_at = time.monotonic() + app_server_backoff
                app_server_backoff = min(app_server_backoff * 2, 30.0)
            time.sleep(0.5)
        return 0
    finally:
        _terminate(app_server)
        _terminate(application)
        _terminate(jupyter)
        _terminate(sshd)


if __name__ == "__main__":
    raise SystemExit(main())
