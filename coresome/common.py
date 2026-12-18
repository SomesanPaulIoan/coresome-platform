from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any


GPU_STATES = (
    "AVAILABLE",
    "MINING",
    "RESERVED",
    "PROVISIONING",
    "RENTED",
    "CLEANING",
    "MAINTENANCE",
    "UNHEALTHY",
    "OFFLINE",
)

INSTANCE_ACTIVE_STATES = (
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
)

SSH_KEY_PREFIXES = (
    "ssh-ed25519 ",
    "ssh-rsa ",
    "ecdsa-sha2-nistp256 ",
    "ecdsa-sha2-nistp384 ",
    "ecdsa-sha2-nistp521 ",
    "sk-ssh-ed25519@openssh.com ",
    "sk-ecdsa-sha2-nistp256@openssh.com ",
)

ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
IMAGE_RE = re.compile(
    r"^[a-zA-Z0-9][a-zA-Z0-9._/:@-]{0,254}(?::[A-Za-z0-9._-]{1,128})?$"
)


def utc_now() -> float:
    return time.time()


def utc_iso(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))


def atomic_write_json(path: Path, value: Any, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def load_json(path: Path, default: Any = None) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    except FileNotFoundError:
        return default


def run(
    args: list[str],
    *,
    timeout: float = 30,
    check: bool = False,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=check,
        env=env,
    )


def validate_ssh_public_key(value: str) -> str:
    key = value.strip()
    if not key or "\n" in key or "\r" in key:
        raise ValueError("SSH public key must be a single line")
    if len(key) > 16384:
        raise ValueError("SSH public key is too long")
    if not key.startswith(SSH_KEY_PREFIXES):
        raise ValueError("Unsupported SSH public key type")
    parts = key.split()
    if len(parts) < 2:
        raise ValueError("Malformed SSH public key")
    return key


def validate_env(env: Any) -> dict[str, str]:
    if env is None:
        return {}
    if not isinstance(env, dict):
        raise ValueError("env must be a JSON object")
    clean: dict[str, str] = {}
    total = 0
    for key, value in env.items():
        if not isinstance(key, str) or not ENV_KEY_RE.fullmatch(key):
            raise ValueError(f"invalid environment variable name: {key!r}")
        if (
            key.startswith("CORESOME_AGENT")
            or key.startswith("CORESOME_SSH_")
            or key.startswith("CORESOME_WORKSPACE_")
            or key.startswith("CORESOME_JUPYTER_")
            or key in {
                "NVIDIA_VISIBLE_DEVICES",
                "LD_PRELOAD",
                "LD_LIBRARY_PATH",
                "LD_AUDIT",
                "USE_HUB_KERNELS",
            }
        ):
            raise ValueError(f"environment variable is reserved: {key}")
        if not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"environment variable {key} must be scalar")
        text = str(value)
        if "\x00" in text:
            raise ValueError(f"environment variable {key} contains NUL")
        total += len(key) + len(text)
        clean[key] = text
    if total > 8192:
        raise ValueError("environment is too large")
    return clean


def validate_image(image: str) -> str:
    if not isinstance(image, str) or not IMAGE_RE.fullmatch(image.strip()):
        raise ValueError("invalid Docker image reference")
    return image.strip()


def redact(text: str, limit: int = 4096) -> str:
    clean = text[-limit:]
    clean = re.sub(r"prl[0-9a-z]+", "[REDACTED]", clean, flags=re.IGNORECASE)
    clean = re.sub(
        r"(?i)(password|passphrase|token|secret|private[_-]?key)=([^ \t]+)",
        r"\1=[REDACTED]",
        clean,
    )
    return clean

