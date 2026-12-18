"""Supervise the workload SSH service and optional loopback-only JupyterLab.

This file is copied into each deployment's host-owned, read-only runtime
mount and runs as PID 1 inside the customer container. It keeps all internal
configuration out of customer-controlled paths and never logs secrets.
"""

from __future__ import annotations

import os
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
            time.sleep(0.5)
        return 0
    finally:
        _terminate(jupyter)
        _terminate(sshd)


if __name__ == "__main__":
    raise SystemExit(main())
