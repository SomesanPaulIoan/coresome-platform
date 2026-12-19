#!/usr/bin/env python3
"""Decrypt, inspect, and live-start a backed-up control plane in isolation."""

from __future__ import annotations

import json
import os
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKUP_KEY = Path(
    os.environ.get(
        "CORESOME_BACKUP_KEY",
        "/etc/coresome-backup/vps-config.key",
    )
)

INTEGRATION_TOKENS = {
    "commercial_token_file": "commercial.token",
    "gateway_token_file": "gateway.token",
    "model_cache_token_file": "model-cache.token",
}


def prepare_runtime_config(
    restored: Path, config: dict[str, object]
) -> dict[str, object]:
    """Point copied configuration at restored secrets and verify distinctness."""
    admin_token = (restored / "admin.token").read_text(encoding="utf-8").strip()
    if len(admin_token) < 32:
        raise RuntimeError("backup admin token is invalid")
    seen = {admin_token}
    for config_key, filename in INTEGRATION_TOKENS.items():
        if not config.get(config_key):
            continue
        token_path = restored / filename
        if not token_path.is_file():
            raise RuntimeError(f"backup is missing {filename}")
        token = token_path.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise RuntimeError(f"backup {filename} is invalid")
        if token in seen:
            raise RuntimeError(
                f"backup {filename} is not distinct from another service token"
            )
        seen.add(token)
        config[config_key] = str(token_path)
    return config


def free_ports(count: int) -> list[int]:
    sockets: list[socket.socket] = []
    ports: list[int] = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.2", 0))
            ports.append(sock.getsockname()[1])
            sockets.append(sock)
        return ports
    finally:
        for sock in sockets:
            sock.close()


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify-control-plane-backup.py BACKUP")
    backup = Path(sys.argv[1])
    if not backup.is_file():
        raise SystemExit("backup file not found")
    with tempfile.TemporaryDirectory(prefix="coresome-restore-test.") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        archive = root / "backup.tar.gz"
        decrypt = subprocess.run(
            [
                "gpg",
                "--batch",
                "--quiet",
                "--pinentry-mode",
                "loopback",
                "--passphrase-file",
                str(BACKUP_KEY),
                "--decrypt",
                "--output",
                str(archive),
                str(backup),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            check=False,
        )
        if decrypt.returncode != 0:
            raise SystemExit("backup decryption failed")
        restored = root / "restored"
        restored.mkdir(mode=0o700)
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                path = Path(member.name)
                if path.is_absolute() or ".." in path.parts or member.islnk() or member.issym():
                    raise SystemExit("backup contains an unsafe archive member")
            tar.extractall(restored, filter="data")

        database = sqlite3.connect(
            f"file:{restored / 'control.db'}?mode=ro", uri=True
        )
        database.row_factory = sqlite3.Row
        integrity = database.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise SystemExit("restored SQLite integrity_check failed")
        counts = dict(
            database.execute(
                """
                SELECT
                    (SELECT count(*) FROM hosts) AS hosts,
                    (SELECT count(*) FROM gpus) AS gpus,
                    (SELECT count(*) FROM gpu_claims) AS claims,
                    (SELECT count(*) FROM request_nonces) AS nonces
                """
            ).fetchone()
        )
        database.close()
        if counts["hosts"] != 4 or counts["gpus"] != 20 or counts["claims"] != 0:
            raise SystemExit(f"unexpected fleet state in backup: {counts}")

        config = json.loads((restored / "config.json").read_text(encoding="utf-8"))
        token = (restored / "admin.token").read_text(encoding="utf-8").strip()
        try:
            prepare_runtime_config(restored, config)
        except RuntimeError as error:
            raise SystemExit(str(error)) from error
        agent_port, admin_port = free_ports(2)
        restored_releases = restored / "releases"
        restored_releases.mkdir(mode=0o700)
        config.update(
            {
                "agent_bind": "127.0.0.2",
                "agent_port": agent_port,
                "admin_bind": "127.0.0.2",
                "admin_port": admin_port,
                "database": str(restored / "control.db"),
                "migrations_dir": str(ROOT / "migrations"),
                "admin_html": str(ROOT / "coresome/admin.html"),
                "admin_token_file": str(restored / "admin.token"),
                "releases_dir": str(restored_releases),
                "replay_protection_required": True,
                "pki": {
                    name: str(restored / "pki" / filename)
                    for name, filename in {
                        "ca_cert": "ca.crt",
                        "ca_key": "ca.key",
                        "server_cert": "server.crt",
                        "server_key": "server.key",
                    }.items()
                },
            }
        )
        config_path = restored / "config.json"
        config_path.write_text(
            json.dumps(config, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        environment = {
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "CORESOME_CONTROL_CONFIG": str(config_path),
        }
        process = subprocess.Popen(
            [sys.executable, "-m", "coresome.control_plane"],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            context = ssl.create_default_context(
                cafile=str(restored / "pki/ca.crt")
            )
            health_url = f"https://127.0.0.2:{admin_port}/healthz"
            deadline = time.monotonic() + 15
            while True:
                if process.poll() is not None:
                    stderr = process.stderr.read().decode("utf-8", errors="replace")[-1000:]
                    raise SystemExit(f"restored controller exited early: {stderr}")
                try:
                    with urllib.request.urlopen(
                        health_url, context=context, timeout=2
                    ) as response:
                        health = json.loads(response.read().decode("utf-8"))
                        if health.get("ok"):
                            break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise SystemExit("restored controller did not become healthy")
                    time.sleep(0.25)
            request = urllib.request.Request(
                f"https://127.0.0.2:{admin_port}/api/v1/hosts",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(
                request, context=context, timeout=5
            ) as response:
                hosts = json.loads(response.read().decode("utf-8"))["hosts"]
            if len(hosts) != 4:
                raise SystemExit("restored admin API did not return four hosts")
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    print(
        json.dumps(
            {
                "backup_integrity": "ok",
                "sqlite_integrity": "ok",
                "restored_hosts": 4,
                "restored_gpus": 20,
                "active_claims": 0,
                "admin_api": "healthy",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
