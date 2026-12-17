#!/usr/bin/env python3
"""Persist and report per-UUID Pearl mining state from systemd journals."""

from __future__ import annotations

import csv
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CONFIG = Path("/etc/coresome/mining-gpus.tsv")
STATE_DIR = Path("/var/lib/coresome/gpu-monitor")
STATE_FILE = STATE_DIR / "state.json"
RUN_DIR = Path("/run/coresome")
STATUS_FILE = RUN_DIR / "gpu-status.json"
LOCK_FILE = RUN_DIR / "gpu-monitor.lock"

SHARE_RE = re.compile(
    r"\bevent=submit\.ack\b.*?\bid=(?P<id>\d+)\b.*?\baccepted=(?P<accepted>true|false)\b"
)
PROGRESS_RE = re.compile(
    r"\bevent=large\.progress\b.*?proof_per_sec=\"?(?P<value>[0-9]+(?:\.[0-9]+)?)\s*(?P<unit>[TGMK]?)/s"
)
TABLE_RE = re.compile(
    r"\bevent=device\.table\b.*?proof_per_sec=(?P<value>[0-9]+(?:\.[0-9]+)?)(?P<unit>[TGMK]?)"
)


def read_config() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with CONFIG.open(encoding="utf-8") as stream:
        for raw in stream:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("|")
            if len(parts) != 4:
                raise ValueError(f"invalid GPU config row: {line}")
            uuid, group, alias, power = parts
            rows.append(
                {
                    "uuid": uuid,
                    "group": group,
                    "alias": alias,
                    "power_w": power,
                }
            )
    return rows


def run(args: list[str], timeout: int = 15) -> str:
    result = subprocess.run(
        args,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=False,
    )
    return result.stdout.strip()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def atomic_json(path: Path, value: object, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def load_state() -> dict:
    try:
        with STATE_FILE.open(encoding="utf-8") as stream:
            value = json.load(stream)
            if isinstance(value, dict):
                return value
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {"gpus": {}}


def decode_message(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        try:
            return bytes(value).decode("utf-8", errors="replace")
        except (TypeError, ValueError):
            return ""
    return "" if value is None else str(value)


def rate_to_hs(value: str, unit: str) -> float:
    multiplier = {
        "": 1.0,
        "K": 1e3,
        "M": 1e6,
        "G": 1e9,
        "T": 1e12,
    }[unit]
    return float(value) * multiplier


def ingest_journal(uuid: str, entry: dict) -> None:
    unit = f"coresome-miner@{uuid}.service"
    cursor = entry.get("journal_cursor")
    command = [
        "journalctl",
        "-u",
        unit,
        "-o",
        "json",
        "--no-pager",
    ]
    if cursor:
        command.extend(["--after-cursor", cursor])
    output = run(command, timeout=20)
    seen = entry.setdefault("seen_shares", [])
    seen_set = set(seen)
    accepted = int(entry.get("accepted", 0))
    rejected = int(entry.get("rejected", 0))
    last_cursor = cursor
    last_log_epoch: float | None = None

    for line in output.splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        last_cursor = record.get("__CURSOR", last_cursor)
        try:
            realtime = int(record["__REALTIME_TIMESTAMP"]) / 1_000_000
            last_log_epoch = realtime
        except (KeyError, TypeError, ValueError):
            realtime = None
        message = decode_message(record.get("MESSAGE"))

        share = SHARE_RE.search(message)
        if share and realtime is not None:
            key = f"{record.get('__REALTIME_TIMESTAMP', '')}:{share.group('id')}"
            if key not in seen_set:
                seen.append(key)
                seen_set.add(key)
                if share.group("accepted") == "true":
                    accepted += 1
                    entry["last_accepted_at"] = datetime.fromtimestamp(
                        realtime, timezone.utc
                    ).isoformat().replace("+00:00", "Z")
                    entry["last_accepted_epoch"] = realtime
                else:
                    rejected += 1

        progress = PROGRESS_RE.search(message)
        table = TABLE_RE.search(message) if not progress else None
        rate = progress or table
        if rate:
            entry["hashrate_hs"] = rate_to_hs(
                rate.group("value"), rate.group("unit")
            )
            entry["hashrate_display"] = (
                f"{rate.group('value')}{rate.group('unit') if rate.group('unit') else 'H'}/s"
            )

    if len(seen) > 4000:
        entry["seen_shares"] = seen[-4000:]
    if last_cursor:
        entry["journal_cursor"] = last_cursor
    entry["accepted"] = accepted
    entry["rejected"] = rejected
    if last_log_epoch is not None:
        entry["last_log_epoch"] = last_log_epoch


def gpu_metrics(uuid: str) -> dict[str, object]:
    fields = (
        "index,name,pci.bus_id,power.draw,power.limit,temperature.gpu,"
        "memory.used,memory.total,utilization.gpu,pcie.link.gen.current,"
        "pcie.link.width.current"
    )
    output = run(
        [
            "nvidia-smi",
            "-i",
            uuid,
            f"--query-gpu={fields}",
            "--format=csv,noheader,nounits",
        ]
    )
    if not output:
        return {"healthy": False}
    try:
        row = next(csv.reader([output.splitlines()[0]]))
        row = [item.strip() for item in row]
        return {
            "healthy": True,
            "index": int(row[0]),
            "name": row[1],
            "pci_bus_id": row[2],
            "power_draw_w": float(row[3]),
            "power_limit_w": float(row[4]),
            "temperature_c": float(row[5]),
            "memory_used_mib": float(row[6]),
            "memory_total_mib": float(row[8 - 1]),
            "utilization_pct": float(row[8]),
            "pcie_gen": row[9],
            "pcie_width": row[10],
        }
    except (IndexError, ValueError):
        return {"healthy": False, "query_error": output}


def service_state(uuid: str) -> tuple[str, str]:
    unit = f"coresome-miner@{uuid}.service"
    active = run(["systemctl", "is-active", unit]) or "inactive"
    enabled = run(["systemctl", "is-enabled", unit]) or "disabled"
    return active, enabled


def container_state(uuid: str) -> tuple[str, str]:
    output = run(
        [
            "docker",
            "ps",
            "--filter",
            f"label=coresome.gpu.uuid={uuid}",
            "--format",
            "{{.Names}}|{{.Status}}",
        ]
    )
    if not output:
        return "none", "stopped"
    name, _, status = output.splitlines()[0].partition("|")
    return name, status


def collect() -> dict:
    rows = read_config()
    state = load_state()
    entries = state.setdefault("gpus", {})
    snapshot: dict[str, object] = {
        "hostname": os.uname().nodename,
        "captured_at": utc_now(),
        "gpus": [],
    }

    for row in rows:
        uuid = row["uuid"]
        entry = entries.setdefault(uuid, {})
        try:
            ingest_journal(uuid, entry)
        except subprocess.TimeoutExpired:
            entry["journal_error"] = "timeout"
        except OSError as error:
            entry["journal_error"] = str(error)

        active, enabled = service_state(uuid)
        container, container_status = container_state(uuid)
        metrics = gpu_metrics(uuid)
        live_rate = entry.get("hashrate_hs", 0.0) if active == "active" else 0.0
        snapshot["gpus"].append(
            {
                **row,
                **metrics,
                "uuid": uuid,
                "service_active": active,
                "service_enabled": enabled,
                "container": container,
                "container_status": container_status,
                "hashrate_hs": live_rate,
                "hashrate_display": (
                    entry.get("hashrate_display", "0H/s")
                    if live_rate > 0
                    else "0H/s"
                ),
                "accepted": int(entry.get("accepted", 0)),
                "rejected": int(entry.get("rejected", 0)),
                "last_accepted_at": entry.get("last_accepted_at"),
                "last_log_at": (
                    datetime.fromtimestamp(
                        entry["last_log_epoch"], timezone.utc
                    ).isoformat().replace("+00:00", "Z")
                    if entry.get("last_log_epoch")
                    else None
                ),
            }
        )

    state["updated_at"] = snapshot["captured_at"]
    atomic_json(STATE_FILE, state)
    atomic_json(STATUS_FILE, snapshot, mode=0o644)
    return snapshot


def print_status(selector: str) -> int:
    try:
        with STATUS_FILE.open(encoding="utf-8") as stream:
            snapshot = json.load(stream)
    except FileNotFoundError:
        return 1

    print(f"HOST {snapshot['hostname']} captured={snapshot['captured_at']}")
    headers = [
        "ALIAS",
        "GROUP",
        "UUID",
        "SERVICE",
        "ENABLED",
        "TEMP_C",
        "POWER_W",
        "HASHRATE",
        "ACCEPTED",
        "REJECTED",
        "CONTAINER",
    ]
    print("\t".join(headers))
    matched = False
    for gpu in snapshot.get("gpus", []):
        uuid = gpu.get("uuid", "")
        if selector != "all" and selector not in (uuid, gpu.get("group"), gpu.get("alias")):
            continue
        matched = True
        print(
            "\t".join(
                str(item)
                for item in (
                    gpu.get("alias", ""),
                    gpu.get("group", ""),
                    uuid,
                    gpu.get("service_active", ""),
                    gpu.get("service_enabled", ""),
                    gpu.get("temperature_c", "N/A"),
                    gpu.get("power_draw_w", "N/A"),
                    gpu.get("hashrate_display", "0H/s"),
                    gpu.get("accepted", 0),
                    gpu.get("rejected", 0),
                    gpu.get("container_status", ""),
                )
            )
        )
    return 0 if matched else 1


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "--print":
        selector = sys.argv[2] if len(sys.argv) >= 3 else "all"
        return print_status(selector)

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(RUN_DIR, 0o755)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STATE_DIR, 0o700)
    with LOCK_FILE.open("w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        collect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

