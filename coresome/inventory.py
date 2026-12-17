from __future__ import annotations

import csv
import json
import os
import re
import socket
import subprocess
from pathlib import Path
from typing import Any

from .common import run, utc_now


GPU_QUERY_FIELDS = ",".join(
    [
        "index",
        "name",
        "pci.bus_id",
        "uuid",
        "driver_version",
        "memory.total",
        "temperature.gpu",
        "power.draw",
        "power.limit",
        "pcie.link.gen.current",
        "pcie.link.gen.max",
        "pcie.link.width.current",
        "pcie.link.width.max",
    ]
)

XID_RE = re.compile(r"NVRM: Xid.*?(?P<bdf>\d{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])")


def _float(value: str) -> float | None:
    try:
        text = value.strip()
        return None if text in {"", "[N/A]", "N/A", "[Not Supported]"} else float(text)
    except ValueError:
        return None


def _int(value: str) -> int | None:
    number = _float(value)
    return None if number is None else int(number)


def tailscale_ipv4() -> str | None:
    result = run(["ip", "-4", "-o", "addr", "show", "dev", "tailscale0"], timeout=5)
    if result.returncode != 0:
        return None
    for line in result.stdout.splitlines():
        parts = line.split()
        for index, part in enumerate(parts):
            if part == "inet" and index + 1 < len(parts):
                return parts[index + 1].split("/")[0]
    return None


def _cpu_model() -> str:
    result = run(["lscpu", "-p=Modelname"], timeout=5)
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            if line and not line.startswith("#"):
                return line.strip()
    return "unknown"


def _memory_total_mb() -> int:
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) // 1024
    return 0


def _disk_stats(path: str = "/") -> tuple[float, float]:
    stat = os.statvfs(path)
    total = stat.f_blocks * stat.f_frsize
    free = stat.f_bavail * stat.f_frsize
    return total / 1024**3, free / 1024**3


def _xids_by_bdf() -> dict[str, list[str]]:
    result = run(
        ["journalctl", "-k", "-n", "1000", "--no-pager", "-o", "cat"],
        timeout=10,
    )
    if result.returncode != 0:
        return {}
    findings: dict[str, list[str]] = {}
    for line in result.stdout.splitlines():
        match = XID_RE.search(line)
        if match:
            findings.setdefault(match.group("bdf").lower(), []).append(line[-300:])
    return {bdf: lines[-10:] for bdf, lines in findings.items()}


def _remapped_row_health(uuid: str) -> tuple[str, str]:
    result = run(["nvidia-smi", "-q", "-i", uuid], timeout=15)
    if result.returncode != 0:
        return "unknown", "nvidia-smi -q failed"
    lines = result.stdout.splitlines()
    in_section = False
    values: dict[str, str] = {}
    for line in lines:
        if line.strip() == "Remapped Rows":
            in_section = True
            continue
        if in_section and line and not line.startswith("        "):
            break
        if not in_section or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key in {
            "Uncorrectable Error",
            "Pending",
            "Remapping Failure Occurred",
        }:
            values[key] = value
    pending = values.get("Pending", "No")
    failed = values.get("Remapping Failure Occurred", "No")
    uncorrectable = _int(values.get("Uncorrectable Error", "0")) or 0
    if pending.lower() == "yes" or failed.lower() == "yes":
        return "unhealthy", f"row remapping pending={pending} failure={failed}"
    if uncorrectable > 0:
        return (
            "warning",
            f"historical Remapped Rows uncorrectable counter={uncorrectable}",
        )
    return "ok", ""


def collect_gpu_inventory() -> list[dict[str, Any]]:
    mine_result = run(
        [
            "nvidia-smi",
            f"--query-gpu={GPU_QUERY_FIELDS}",
            "--format=csv,noheader,nounits",
        ],
        timeout=15,
    )
    if mine_result.returncode != 0:
        return []
    mining_status: dict[str, dict[str, Any]] = {}
    try:
        monitor = json.loads(
            Path("/run/coresome/gpu-status.json").read_text(encoding="utf-8")
        )
        for gpu in monitor.get("gpus", []):
            mining_status[gpu.get("uuid", "")] = gpu
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    xids = _xids_by_bdf()
    gpus: list[dict[str, Any]] = []
    for row in csv.reader(mine_result.stdout.splitlines()):
        if len(row) != 13:
            continue
        (
            index,
            name,
            pci_bus_id,
            uuid,
            driver_version,
            memory_total,
            temperature,
            power_draw,
            power_limit,
            pcie_gen_current,
            pcie_gen_max,
            pcie_width_current,
            pcie_width_max,
        ) = [item.strip() for item in row]
        bdf_lower = pci_bus_id.lower()
        alias = pci_bus_id.split(":")[1] if ":" in pci_bus_id else str(index)
        health_status, health_detail = _remapped_row_health(uuid)
        temp = _float(temperature)
        if temp is not None and temp >= 90:
            health_status, health_detail = (
                "unhealthy",
                f"temperature {temp:.0f}C reached critical threshold",
            )
        elif temp is not None and temp >= 85 and health_status == "ok":
            health_status, health_detail = (
                "warning",
                f"temperature {temp:.0f}C is elevated",
            )
        if bdf_lower in xids:
            health_status = "unhealthy"
            suffix = f"kernel Xid events={len(xids[bdf_lower])}"
            health_detail = f"{health_detail}; {suffix}".strip("; ")
        mining = mining_status.get(uuid, {})
        gpus.append(
            {
                "index": _int(index),
                "uuid": uuid,
                "alias": alias,
                "pci_bus_id": pci_bus_id,
                "model": name,
                "driver_version": driver_version,
                "vram_mb": _int(memory_total) or 0,
                "temperature_c": temp,
                "power_draw_w": _float(power_draw),
                "power_limit_w": _float(power_limit),
                "pcie_gen_current": _int(pcie_gen_current),
                "pcie_gen_max": _int(pcie_gen_max),
                "pcie_width_current": _int(pcie_width_current),
                "pcie_width_max": _int(pcie_width_max),
                "health": {
                    "status": health_status,
                    "detail": health_detail,
                },
                "mining_enabled": bool(mining.get("service_enabled") == "enabled"),
                "mining_active": bool(
                    mining.get("service_active") == "active"
                    and mining.get("container_status") != "stopped"
                ),
                "hashrate_hs": float(mining.get("hashrate_hs") or 0),
                "accepted_shares": int(mining.get("accepted") or 0),
                "rejected_shares": int(mining.get("rejected") or 0),
            }
        )
    return gpus


def collect_host_inventory(config: dict[str, Any]) -> dict[str, Any]:
    disk_total_gb, disk_free_gb = _disk_stats("/")
    return {
        "hostname": socket.gethostname(),
        "agent_version": config.get("agent_version", "unknown"),
        "cpu_model": _cpu_model(),
        "cpu_threads": os.cpu_count() or 1,
        "memory_total_mb": _memory_total_mb(),
        "disk_total_gb": disk_total_gb,
        "disk_free_gb": disk_free_gb,
        "network": {
            "tailscale_ip": config.get("tailscale_ip") or tailscale_ipv4(),
        },
        "gpus": collect_gpu_inventory(),
        "observed_at": utc_now(),
    }

