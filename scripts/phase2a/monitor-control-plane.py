#!/usr/bin/env python3
"""Low-overhead monitoring for the isolated VPS controller and production site."""

from __future__ import annotations

import json
import os
import sqlite3
import ssl
import sys
import time
import calendar
import urllib.error
import urllib.request
from pathlib import Path


CONFIG_PATH = Path(
    os.environ.get("CORESOME_CONTROL_CONFIG", "/etc/coresome/config.json")
)
STATE_PATH = Path(
    os.environ.get(
        "CORESOME_MONITOR_STATE",
        "/var/lib/coresome/monitoring/state.json",
    )
)


def memory_bytes() -> tuple[int, int]:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        key, raw = line.split(":", 1)
        values[key] = int(raw.strip().split()[0]) * 1024
    return values["MemTotal"], values.get("MemAvailable", values["MemFree"])


def network_bytes() -> tuple[int, int]:
    received = transmitted = 0
    lines = Path("/proc/net/dev").read_text(encoding="utf-8").splitlines()[2:]
    for line in lines:
        interface, fields = line.split(":", 1)
        if interface.strip() == "lo":
            continue
        values = fields.split()
        received += int(values[0])
        transmitted += int(values[8])
    return received, transmitted


def admin_request(
    config: dict,
    token: str,
    path: str,
    timeout: float = 3,
) -> tuple[dict, float]:
    started = time.monotonic()
    url = f"https://{config['admin_bind']}:{config['admin_port']}{path}"
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"},
    )
    context = ssl.create_default_context(cafile=config["pki"]["ca_cert"])
    with urllib.request.urlopen(request, context=context, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8")), time.monotonic() - started


def external_http(url: str) -> dict:
    started = time.monotonic()
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Coresome-Phase2A-Monitor/1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            body = response.read(256 * 1024)
            return {
                "ok": 200 <= response.status < 400,
                "status": response.status,
                "latency_ms": round((time.monotonic() - started) * 1000, 2),
                "bytes": len(body),
            }
    except urllib.error.HTTPError as error:
        return {
            "ok": False,
            "status": error.code,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
        }
    except Exception as error:
        return {
            "ok": False,
            "error": type(error).__name__,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
        }


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    token = Path(config["admin_token_file"]).read_text(encoding="utf-8").strip()
    now = time.time()
    failures: list[str] = []

    memory_total, memory_available = memory_bytes()
    disk = os.statvfs("/")
    disk_total = disk.f_blocks * disk.f_frsize
    disk_available = disk.f_bavail * disk.f_frsize
    received, transmitted = network_bytes()
    previous = {}
    try:
        previous = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    elapsed = max(0.001, now - float(previous.get("sampled_at") or now))
    receive_bps = max(0.0, (received - int(previous.get("rx_bytes") or received)) / elapsed)
    transmit_bps = max(0.0, (transmitted - int(previous.get("tx_bytes") or transmitted)) / elapsed)
    STATE_PATH.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = STATE_PATH.with_name(".state.new")
    temporary.write_text(
        json.dumps(
            {
                "sampled_at": now,
                "rx_bytes": received,
                "tx_bytes": transmitted,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    os.chmod(temporary, 0o600)
    os.replace(temporary, STATE_PATH)

    report: dict = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "vps": {
            "load_1m": float(Path("/proc/loadavg").read_text().split()[0]),
            "memory_total_bytes": memory_total,
            "memory_available_bytes": memory_available,
            "disk_total_bytes": disk_total,
            "disk_available_bytes": disk_available,
            "network_rx_bytes_per_s": round(receive_bps, 2),
            "network_tx_bytes_per_s": round(transmit_bps, 2),
        },
        "zecelaexamene": external_http("https://zecelaexamene.ro"),
        "failures": failures,
    }

    try:
        overview, latency = admin_request(config, token, "/api/v1/overview")
        hosts = overview["hosts"]
        gpus = overview["gpus"]
        events = overview.get("events", [])
        online = sum(host["status"] == "ONLINE" for host in hosts)
        mining = sum(gpu["state"] == "MINING" for gpu in gpus)
        unhealthy = [
            gpu["gpu_uuid"]
            for gpu in gpus
            if gpu.get("health_status") not in {"ok", "warning"}
        ]
        warning_events = sum(
            event.get("severity") in {"warning", "error", "critical"}
            for event in events[:100]
        )
        report["control_plane"] = {
            "ok": True,
            "latency_ms": round(latency * 1000, 2),
            "hosts_online": online,
            "hosts_total": len(hosts),
            "gpus_total": len(gpus),
            "gpus_mining": mining,
            "gpus_unhealthy": unhealthy,
            "recent_warning_events": warning_events,
        }
        if online != 4 or len(hosts) != 4:
            failures.append("host_membership_or_online_count")
        if len(gpus) != 20:
            failures.append("gpu_inventory_count")
        if unhealthy:
            failures.append("gpu_unhealthy")
    except Exception as error:
        report["control_plane"] = {
            "ok": False,
            "error": type(error).__name__,
        }
        failures.append("control_plane_unavailable")

    database_path = Path(config["database"])
    try:
        database = sqlite3.connect(
            f"file:{database_path}?mode=ro", uri=True, timeout=2
        )
        integrity = database.execute("PRAGMA quick_check").fetchone()[0]
        claims = database.execute("SELECT count(*) FROM gpu_claims").fetchone()[0]
        database.close()
        wal = Path(f"{database_path}-wal")
        report["database"] = {
            "integrity": integrity,
            "gpu_claims": claims,
            "size_bytes": database_path.stat().st_size,
            "wal_size_bytes": wal.stat().st_size if wal.exists() else 0,
        }
        if integrity != "ok":
            failures.append("database_integrity")
    except Exception as error:
        report["database"] = {"ok": False, "error": type(error).__name__}
        failures.append("database_unavailable")

    backup_path = Path("/var/lib/coresome/backup-status.json")
    try:
        backup = json.loads(backup_path.read_text(encoding="utf-8"))
        completed = calendar.timegm(
            time.strptime(backup["completed_at"], "%Y-%m-%dT%H:%M:%SZ")
        )
        age = max(0.0, time.time() - completed)
        report["backup"] = {
            "completed_at": backup["completed_at"],
            "age_s": round(age, 2),
            "integrity": backup.get("integrity"),
            "restore_drill": backup.get("restore_drill"),
        }
        if age > 36 * 3600:
            failures.append("backup_stale")
    except Exception as error:
        report["backup"] = {"ok": False, "error": type(error).__name__}
        failures.append("backup_status_unavailable")

    if not report["zecelaexamene"]["ok"]:
        failures.append("zecelaexamene_unavailable")
    if disk_available < 3 * 1024**3:
        failures.append("vps_disk_pressure")
    if memory_available < 256 * 1024**2:
        failures.append("vps_memory_pressure")

    print(json.dumps(report, sort_keys=True))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
