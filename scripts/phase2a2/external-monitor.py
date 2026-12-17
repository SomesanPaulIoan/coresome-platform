#!/usr/bin/env python3
"""Independent Rig 2 monitor for VPS, production site, and encrypted backups."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path


VPS_URL = "https://100.119.169.43:9443/api/v1/agent/ping"
PRODUCTION_URL = "https://zecelaexamene.ro"
BACKUP_DIR = Path("/var/backups/coresome/vps")
ALERT_ROOT = Path("/var/lib/coresome-alerts")
WEBHOOK_CONFIG = Path("/etc/coresome-alerting/webhook.json")
COOLDOWN_S = 300


def check_controller() -> dict:
    context = ssl.create_default_context(cafile="/etc/coresome-agent/ca.crt")
    context.load_cert_chain(
        "/etc/coresome-agent/agent.crt",
        "/etc/coresome-agent/agent.key",
    )
    started = time.monotonic()
    request = urllib.request.Request(
        VPS_URL,
        data=b"{}",
        headers={
            "Content-Type": "application/json",
            "X-Coresome-Nonce": secrets.token_hex(16),
            "X-Coresome-Timestamp": str(int(time.time())),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, context=context, timeout=6) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return {
        "ok": bool(payload.get("ok")),
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
    }


def check_production() -> dict:
    started = time.monotonic()
    request = urllib.request.Request(
        PRODUCTION_URL,
        headers={"User-Agent": "Coresome-External-Monitor/1"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        response.read(256 * 1024)
        status = response.status
    return {
        "ok": 200 <= status < 400,
        "status": status,
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
    }


def check_backup() -> dict:
    candidates = sorted(
        path
        for path in BACKUP_DIR.glob("control-plane-*.tar.gz.gpg")
        if path.is_file()
    )
    if not candidates:
        return {"ok": False, "error": "no encrypted backup found"}
    latest = candidates[-1]
    age = max(0.0, time.time() - latest.stat().st_mtime)
    sidecar = Path(f"{latest}.sha256")
    expected = ""
    if sidecar.is_file():
        fields = sidecar.read_text(encoding="utf-8").split()
        expected = fields[0] if fields else ""
    digest = hashlib.sha256(latest.read_bytes()).hexdigest()
    return {
        "ok": age <= 36 * 3600 and bool(expected) and digest == expected,
        "file": latest.name,
        "age_s": round(age, 2),
        "size_bytes": latest.stat().st_size,
        "checksum": digest == expected,
    }


def send_webhook(payload: dict) -> bool | None:
    if not WEBHOOK_CONFIG.is_file():
        return None
    config = json.loads(WEBHOOK_CONFIG.read_text(encoding="utf-8"))
    url = str(config.get("url") or "")
    if not url.startswith("https://"):
        raise RuntimeError("external webhook must use HTTPS")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Coresome-External-Monitor/1",
    }
    token_file = config.get("token_file")
    if token_file:
        headers["Authorization"] = (
            "Bearer " + Path(token_file).read_text(encoding="utf-8").strip()
        )
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, sort_keys=True).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return 200 <= response.status < 300


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    ALERT_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    checks = {}
    for name, check in (
        ("controller", check_controller),
        ("production_site", check_production),
        ("backup", check_backup),
    ):
        try:
            result = check()
        except urllib.error.HTTPError as error:
            result = {"ok": False, "status": error.code}
        except Exception as error:
            result = {"ok": False, "error": type(error).__name__}
        checks[name] = result
    failures = [name for name, result in checks.items() if not result.get("ok")]
    report = {
        "host": socket.gethostname(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "checks": checks,
        "failures": failures,
    }
    if failures:
        state_path = ALERT_ROOT / "state.json"
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            state = {}
        now = time.time()
        due = [
            name
            for name in failures
            if now - float(state.get(name, 0)) >= COOLDOWN_S
        ]
        if due:
            alert = {
                "created_at": report["timestamp"],
                "severity": "critical",
                "source": "coresome-rig2-external-monitor",
                "failures": due,
                "checks": checks,
            }
            with (ALERT_ROOT / "alerts.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(alert, sort_keys=True) + "\n")
            sent = send_webhook(alert)
            for name in due:
                state[name] = now
            state_path.write_text(
                json.dumps(state, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            report["webhook_sent"] = sent
    (ALERT_ROOT / "last-check.json").write_text(
        json.dumps(report, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, sort_keys=True))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
