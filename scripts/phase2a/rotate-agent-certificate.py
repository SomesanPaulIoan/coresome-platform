#!/usr/bin/env python3
"""Rotate one enrolled agent certificate without touching workloads."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


CONFIG_PATH = Path(
    os.environ.get(
        "CORESOME_AGENT_CONFIG",
        "/etc/coresome-agent/config.json",
    )
)


def request(
    config: dict,
    ssl_context: ssl.SSLContext,
    method: str,
    path: str,
    body: dict | None = None,
) -> dict:
    headers = {
        "Accept": "application/json",
        "X-Coresome-Nonce": secrets.token_hex(16),
        "X-Coresome-Timestamp": str(int(time.time())),
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        str(config["control_url"]).rstrip("/") + path,
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, context=ssl_context, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"rotation endpoint returned HTTP {error.code}: {detail}") from error


def context_for(config: dict, cert: str, key: str) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=config["ca_file"])
    context.load_cert_chain(cert, key)
    return context


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    cert_path = Path(config["certificate_file"])
    key_path = Path(config["private_key_file"])
    if not cert_path.is_file() or not key_path.is_file():
        raise SystemExit("installed agent certificate or private key is missing")
    old_context = context_for(config, str(cert_path), str(key_path))
    with tempfile.TemporaryDirectory(prefix="coresome-cert-rotate.") as temporary:
        temp = Path(temporary)
        os.chmod(temp, 0o700)
        new_key = temp / "agent.key"
        csr = temp / "agent.csr"
        result = subprocess.run(
            [
                "openssl",
                "req",
                "-new",
                "-newkey",
                "ec",
                "-pkeyopt",
                "ec_paramgen_curve:prime256v1",
                "-nodes",
                "-keyout",
                str(new_key),
                "-out",
                str(csr),
                "-subj",
                f"/CN={config['host_id']}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            raise SystemExit("failed to generate certificate request")
        response = request(
            config,
            old_context,
            "POST",
            "/api/v1/agent/certificate/rotate",
            {"csr_pem": csr.read_text(encoding="utf-8")},
        )
        new_cert = temp / "agent.crt"
        new_cert.write_text(response["certificate"], encoding="utf-8")
        os.chmod(new_key, 0o600)
        os.chmod(new_cert, 0o600)
        new_context = context_for(config, str(new_cert), str(new_key))

        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        backup_dir = Path("/var/backups/coresome-agent") / stamp
        backup_dir.mkdir(parents=True, mode=0o700, exist_ok=False)
        old_cert = backup_dir / "agent.crt"
        old_key = backup_dir / "agent.key"
        shutil.copy2(cert_path, old_cert)
        shutil.copy2(key_path, old_key)
        os.chmod(old_cert, 0o600)
        os.chmod(old_key, 0o600)

        staged_key = key_path.with_name(f".{key_path.name}.rotate")
        staged_cert = cert_path.with_name(f".{cert_path.name}.rotate")
        shutil.copy2(new_key, staged_key)
        shutil.copy2(new_cert, staged_cert)
        os.chmod(staged_key, 0o600)
        os.chmod(staged_cert, 0o600)
        os.replace(staged_key, key_path)
        os.replace(staged_cert, cert_path)
        restart = subprocess.run(
            ["systemctl", "restart", "coresome-agent.service"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
            check=False,
        )
        if restart.returncode != 0:
            shutil.copy2(old_key, key_path)
            shutil.copy2(old_cert, cert_path)
            subprocess.run(
                ["systemctl", "restart", "coresome-agent.service"],
                timeout=30,
                check=False,
            )
            raise SystemExit("agent restart failed; restored previous certificate")
        time.sleep(2)
        try:
            verification = request(
                config,
                new_context,
                "POST",
                "/api/v1/agent/ping",
                {},
            )
            if verification.get("host_id") != config["host_id"]:
                raise RuntimeError("new certificate authenticated as wrong host")
        except Exception as error:
            shutil.copy2(old_key, key_path)
            shutil.copy2(old_cert, cert_path)
            subprocess.run(
                ["systemctl", "restart", "coresome-agent.service"],
                timeout=30,
                check=False,
            )
            raise SystemExit(f"new certificate verification failed; rolled back: {error}") from error
    print(
        json.dumps(
            {
                "host_id": config["host_id"],
                "rotated": True,
                "fingerprint": response["fingerprint"],
                "docker_restarted": False,
                "mining_restarted": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
