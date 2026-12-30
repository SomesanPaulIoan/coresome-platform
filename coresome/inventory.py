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
from . import cpu_pressure


GPU_QUERY_FIELDS = ",".join(
    [
        "index",
        "name",
        "pci.bus_id",
        "uuid",
        "driver_version",
        "memory.total",
        "memory.used",
        "utilization.gpu",
        "utilization.memory",
        "temperature.gpu",
        "power.draw",
        "power.limit",
        "pstate",
        "clocks.current.sm",
        "clocks.current.memory",
        "pcie.link.gen.current",
        "pcie.link.gen.max",
        "pcie.link.width.current",
        "pcie.link.width.max",
    ]
)

XID_RE = re.compile(r"NVRM: Xid.*?(?P<bdf>\d{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])")
PCI_BDF_RE = re.compile(r"0000:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]")
PCI_ROOT_RE = re.compile(r"pci([0-9a-fA-F]{4}):([0-9a-fA-F]{2})")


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


def _memory_available_mb(total_mb: int) -> int:
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return total_mb


def _load_1m() -> float:
    try:
        return max(0.0, float(os.getloadavg()[0]))
    except OSError:
        return 0.0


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


def _compute_process_counts() -> dict[str, int]:
    result = run(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid",
            "--format=csv,noheader",
        ],
        timeout=15,
    )
    if result.returncode != 0:
        return {}
    counts: dict[str, int] = {}
    for line in result.stdout.splitlines():
        gpu_uuid = line.strip()
        if gpu_uuid:
            counts[gpu_uuid] = counts.get(gpu_uuid, 0) + 1
    return counts


def _utilization_quality(
    *,
    reported: float | None,
    vram_used_mb: int | None,
    power_draw_w: float | None,
    power_limit_w: float | None,
    performance_state: str | None,
    compute_processes: int,
) -> tuple[float | None, str, str]:
    """Reject known-idle driver readings that look like false 100% load.

    The raw value remains in diagnostics. We never turn a high reported value
    into zero; instead an internally inconsistent reading is marked unavailable.
    """
    if reported is None:
        return None, "unavailable", "Driver did not report GPU utilization"
    idle_power_limit = (
        max(80.0, power_limit_w * 0.25)
        if power_limit_w is not None
        else 80.0
    )
    # Some GeForce drivers keep an idle card in a higher performance state.
    # Zero compute processes, near-zero VRAM and low power are the decisive
    # independent signals; P-state, clocks and the raw reading remain in the
    # diagnostic payload for later analysis.
    idle_evidence = (
        compute_processes == 0
        and (vram_used_mb is not None and vram_used_mb <= 128)
        and (power_draw_w is not None and power_draw_w <= idle_power_limit)
    )
    if reported >= 95.0 and idle_evidence:
        return (
            None,
            "unreliable",
            (
                "Driver reported high utilization while zero compute processes, "
                "low VRAM use and low power indicated an idle GPU"
            ),
        )
    return reported, "measured", ""


def pcie_topology(bdf: str) -> dict[str, Any]:
    parts = bdf.lower().split(":")
    bdf = f"{parts[0][-4:]}:{parts[1]}:{parts[2]}" if len(parts) == 3 else bdf.lower()
    device = Path("/sys/bus/pci/devices") / bdf
    resolved = str(device.resolve()) if device.exists() else ""
    root_match = PCI_ROOT_RE.search(resolved)
    pcie_root_complex = (
        f"{root_match.group(1).lower()}:{root_match.group(2).lower()}"
        if root_match
        else None
    )
    chain = PCI_BDF_RE.findall(resolved)
    ancestors = chain[:-1] if chain and chain[-1].lower() == bdf.lower() else chain
    iommu_group = None
    try:
        iommu_group = int(
            (device / "iommu_group").resolve().name
        )
    except (FileNotFoundError, ValueError):
        pass
    numa_node = None
    try:
        numa_node = int((device / "numa_node").read_text().strip())
    except (FileNotFoundError, ValueError):
        pass
    local_cpulist = None
    try:
        local_cpulist = (device / "local_cpulist").read_text().strip()
    except FileNotFoundError:
        pass
    return {
        "bdf": bdf,
        "pcie_path": ancestors,
        "pcie_parent": ancestors[-1] if ancestors else None,
        "pcie_root_port": ancestors[0] if ancestors else None,
        "pcie_root_complex": pcie_root_complex,
        "iommu_group": iommu_group,
        "numa_node": numa_node,
        "local_cpulist": local_cpulist,
        "sysfs_path": resolved,
    }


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
    process_counts = _compute_process_counts()
    raw_rows = [
        row
        for row in csv.reader(mine_result.stdout.splitlines())
        if len(row) == 19
    ]
    for row in raw_rows:
        parts = row[2].strip().lower().split(":")
        if len(parts) == 3:
            row[2] = f"{parts[0][-4:]}:{parts[1]}:{parts[2]}"
    topology_by_bdf = {
        row[2].strip(): pcie_topology(row[2].strip()) for row in raw_rows
    }
    parent_counts: dict[str, int] = {}
    root_counts: dict[str, int] = {}
    iommu_counts: dict[str, int] = {}
    for topology in topology_by_bdf.values():
        parent = topology.get("pcie_parent")
        root = topology.get("pcie_root_port")
        group = topology.get("iommu_group")
        if parent:
            parent_counts[parent] = parent_counts.get(parent, 0) + 1
        if root:
            root_counts[root] = root_counts.get(root, 0) + 1
        if group is not None:
            key = str(group)
            iommu_counts[key] = iommu_counts.get(key, 0) + 1
    for topology in topology_by_bdf.values():
        parent = topology.get("pcie_parent")
        root = topology.get("pcie_root_port")
        group = topology.get("iommu_group")
        topology["shares_pcie_parent_with_gpus"] = bool(
            parent and parent_counts.get(parent, 0) > 1
        )
        topology["shares_pcie_root_with_gpus"] = bool(
            root and root_counts.get(root, 0) > 1
        )
        topology["shares_iommu_group_with_gpus"] = bool(
            group is not None and iommu_counts.get(str(group), 0) > 1
        )
        root_complex = topology.get("pcie_root_complex") or "unknown"
        if group is not None and topology["shares_iommu_group_with_gpus"]:
            topology["physical_slot_group"] = f"pci{root_complex}:iommu-{group}"
        else:
            topology["physical_slot_group"] = (
                f"pci{root_complex}:{topology.get('pcie_root_port')}"
            )
    gpus: list[dict[str, Any]] = []
    for row in raw_rows:
        if len(row) != 19:
            continue
        (
            index,
            name,
            pci_bus_id,
            uuid,
            driver_version,
            memory_total,
            memory_used,
            utilization,
            utilization_memory,
            temperature,
            power_draw,
            power_limit,
            performance_state,
            sm_clock_mhz,
            memory_clock_mhz,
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
        reported_utilization = _float(utilization)
        vram_used = _int(memory_used)
        power_draw_value = _float(power_draw)
        power_limit_value = _float(power_limit)
        processes = process_counts.get(uuid, 0)
        effective_utilization, utilization_quality, utilization_reason = (
            _utilization_quality(
                reported=reported_utilization,
                vram_used_mb=vram_used,
                power_draw_w=power_draw_value,
                power_limit_w=power_limit_value,
                performance_state=performance_state.strip() or None,
                compute_processes=processes,
            )
        )
        gpus.append(
            {
                "index": _int(index),
                "uuid": uuid,
                "alias": alias,
                "pci_bus_id": pci_bus_id,
                "model": name,
                "driver_version": driver_version,
                "vram_mb": _int(memory_total) or 0,
                "vram_used_mb": vram_used,
                "gpu_utilization_percent": effective_utilization,
                "gpu_utilization_reported_percent": reported_utilization,
                "gpu_utilization_quality": utilization_quality,
                "gpu_utilization_reason": utilization_reason,
                "gpu_memory_utilization_percent": _float(
                    utilization_memory
                ),
                "gpu_performance_state": performance_state.strip() or None,
                "gpu_sm_clock_mhz": _int(sm_clock_mhz),
                "gpu_memory_clock_mhz": _int(memory_clock_mhz),
                "gpu_compute_process_count": processes,
                "temperature_c": temp,
                "power_draw_w": power_draw_value,
                "power_limit_w": power_limit_value,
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
                "topology": topology_by_bdf.get(pci_bus_id) or pcie_topology(pci_bus_id),
            }
        )
    return gpus


def collect_host_inventory(config: dict[str, Any]) -> dict[str, Any]:
    disk_total_gb, disk_free_gb = _disk_stats("/")
    disk_stats = os.statvfs("/")
    disk_total_bytes = disk_stats.f_blocks * disk_stats.f_frsize
    disk_available_bytes = disk_stats.f_bavail * disk_stats.f_frsize
    gpus = collect_gpu_inventory()
    shared_iommu = sorted(
        {
            str(gpu["topology"]["iommu_group"])
            for gpu in gpus
            if gpu["topology"].get("shares_iommu_group_with_gpus")
        }
    )
    shared_parents = sorted(
        {
            gpu["topology"]["pcie_parent"]
            for gpu in gpus
            if gpu["topology"].get("shares_pcie_parent_with_gpus")
            and gpu["topology"].get("pcie_parent")
        }
    )
    shared_roots = sorted(
        {
            gpu["topology"]["pcie_root_complex"]
            for gpu in gpus
            if gpu["topology"].get("shares_pcie_root_with_gpus")
            and gpu["topology"].get("pcie_root_complex")
        }
    )
    physical_slot_groups: dict[str, list[str]] = {}
    for gpu in gpus:
        key = gpu["topology"].get("physical_slot_group")
        if key:
            physical_slot_groups.setdefault(key, []).append(gpu["uuid"])
    memory_total_mb = _memory_total_mb()
    threads = min(os.cpu_count() or 1, len(os.sched_getaffinity(0)))
    return {
        "hostname": socket.gethostname(),
        "agent_version": config.get("agent_version", "unknown"),
        "cpu_model": _cpu_model(),
        "cpu_threads": threads,
        "cpu_pressure": cpu_pressure.sample(threads),
        "memory_total_mb": memory_total_mb,
        "memory_available_mb": _memory_available_mb(memory_total_mb),
        "cpu_load_1m": _load_1m(),
        "disk_total_gb": disk_total_gb,
        "disk_free_gb": disk_free_gb,
        "disk_total_bytes": disk_total_bytes,
        "disk_available_bytes": disk_available_bytes,
        "network": {
            "tailscale_ip": config.get("tailscale_ip") or tailscale_ipv4(),
        },
        "topology": {
            "gpus": {
                gpu["uuid"]: gpu["topology"]
                for gpu in gpus
            },
            "shared_iommu_groups": shared_iommu,
            "shared_pcie_parents": shared_parents,
            "shared_pcie_root_complexes": shared_roots,
            "physical_slot_groups": {
                key: values
                for key, values in physical_slot_groups.items()
                if len(values) > 1
            },
            "note": "IOMMU sharing does not restrict native Linux Docker workloads",
        },
        "gpus": gpus,
        "observed_at": utc_now(),
    }

