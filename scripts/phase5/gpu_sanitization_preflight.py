#!/usr/bin/env python3
"""Read-only GPU sanitization topology and process preflight.

This tool deliberately contains no reset, driver unload, power, container, or
mining mutation path. It records the exact evidence required before a separate
isolated-canary qualification may promote a GPU UUID.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import platform
import socket
import stat
import subprocess
import time
from pathlib import Path
from typing import Any


def run(command: list[str], *, timeout: float = 15) -> tuple[int, str, str]:
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
        text=True,
    )
    return completed.returncode, completed.stdout.strip(), completed.stderr.strip()


def nvidia() -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    code, output, error = run(
        [
            "nvidia-smi",
            "--query-gpu=uuid,name,pci.bus_id,driver_version,memory.total,power.draw,temperature.gpu,pstate",
            "--format=csv,noheader,nounits",
        ]
    )
    if code != 0:
        raise RuntimeError(f"nvidia-smi failed: {error[:300]}")
    gpus: list[dict[str, Any]] = []
    for row in csv.reader(io.StringIO(output)):
        values = [item.strip() for item in row]
        if len(values) != 8 or not values[0].startswith("GPU-"):
            continue
        gpus.append(
            {
                "uuid": values[0],
                "model": values[1],
                "pci_bus_id": values[2],
                "driver_version": values[3],
                "vram_mib": values[4],
                "power_draw_w": values[5],
                "temperature_c": values[6],
                "pstate": values[7],
            }
        )
    code, output, _ = run(
        [
            "nvidia-smi",
            "--query-compute-apps=pid,process_name,gpu_uuid,used_memory",
            "--format=csv,noheader,nounits",
        ]
    )
    processes: dict[str, list[dict[str, Any]]] = {}
    if code == 0:
        for row in csv.reader(io.StringIO(output)):
            values = [item.strip() for item in row]
            if len(values) != 4 or not values[2].startswith("GPU-"):
                continue
            processes.setdefault(values[2], []).append(
                {
                    "pid": values[0],
                    "process_name": values[1],
                    "used_memory_mib": values[3],
                }
            )
    return gpus, processes


def pci_details(bus_id: str) -> dict[str, Any]:
    normalized = bus_id.strip().lower()
    parts = normalized.split(":")
    if len(parts) == 3:
        normalized = f"{parts[0][-4:].zfill(4)}:{parts[1]}:{parts[2]}"
    device = Path("/sys/bus/pci/devices") / normalized
    result: dict[str, Any] = {
        "sysfs_path": str(device),
        "present": device.exists(),
        "iommu_group": None,
        "reset": None,
        "reset_methods": [],
        "numa_node": None,
        "current_link_speed": None,
        "max_link_speed": None,
        "current_link_width": None,
        "max_link_width": None,
    }
    if not device.exists():
        return result
    for name in (
        "current_link_speed",
        "max_link_speed",
        "current_link_width",
        "max_link_width",
        "numa_node",
        "reset",
        "reset_method",
    ):
        try:
            value = (device / name).read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if name == "numa_node":
            try:
                result[name] = int(value)
            except ValueError:
                pass
        elif name == "reset_method":
            result["reset_methods"] = value.split() if value else []
        elif name == "reset":
            result[name] = value or None
        elif value:
            result[name] = value
    try:
        result["iommu_group"] = int((device / "iommu_group").resolve().name)
    except (OSError, ValueError):
        pass
    return result


def evidence_contract() -> dict[str, Any]:
    return {
        "procedure": "vendor-supported GPU reset/sanitization on isolated canary",
        "procedure_version": "phase5-v1",
        "scope": "ISOLATED_CANARY",
        "outcome": "PASSED",
        "synthetic_marker_hash": "<sha256 of unique synthetic marker, never customer data>",
        "captured_at": "<epoch seconds after all checks>",
        "evidence": {
            "exact_gpu_uuid_verified": True,
            "previous_workload_stopped": True,
            "processes_terminated": True,
            "sessions_and_grants_revoked": True,
            "contexts_released": True,
            "adjacent_devices_idle": True,
            "synthetic_marker_written": True,
            "marker_recovery_blocked": True,
            "post_cleanup_cuda_ok": True,
            "siblings_preserved": True,
            "no_hardware_error_increment": True,
            "gpu_model": "<measured model>",
            "driver_version": "<installed version>",
            "kernel_version": "<installed kernel>",
            "reset_mechanism": "<approved mechanism>",
            "pre_state": "<Xid, remapped rows, temp, power, PCIe, IOMMU>",
            "post_state": "<Xid, remapped rows, temp, power, PCIe, IOMMU>",
            "limitations": "<tested threat model and residual limitation>",
        },
    }


def preflight() -> dict[str, Any]:
    gpus, processes = nvidia()
    pci = {gpu["uuid"]: pci_details(gpu["pci_bus_id"]) for gpu in gpus}
    groups: dict[int, list[str]] = {}
    for gpu_uuid, details in pci.items():
        group = details.get("iommu_group")
        if isinstance(group, int):
            groups.setdefault(group, []).append(gpu_uuid)
    docker_code, docker_output, _ = run(
        ["docker", "ps", "--format", "{{.Names}}|{{.Image}}|{{.Status}}"]
    )
    docker_containers = []
    if docker_code == 0:
        for line in docker_output.splitlines():
            parts = line.split("|", 2)
            if len(parts) == 3:
                docker_containers.append(
                    {"name": parts[0], "image": parts[1], "status": parts[2]}
                )
    rendered: list[dict[str, Any]] = []
    for gpu in gpus:
        gpu_uuid = gpu["uuid"]
        details = pci[gpu_uuid]
        service_code, service_state, _ = run(
            ["systemctl", "is-active", f"coresome-miner@{gpu_uuid}.service"]
        )
        group = details.get("iommu_group")
        shared_group = isinstance(group, int) and len(groups.get(group, [])) > 1
        compute_processes = processes.get(gpu_uuid, [])
        mining_active = service_code == 0 and service_state == "active"
        blockers: list[str] = []
        if compute_processes:
            blockers.append("compute processes are attached to this GPU")
        if mining_active:
            blockers.append("production mining service is active")
        if shared_group:
            blockers.append("another GPU shares the IOMMU/reset group")
        blockers.append("isolated canary hardware and owner maintenance approval are required")
        rendered.append(
            {
                **gpu,
                "pci": details,
                "shared_reset_topology": shared_group,
                "mining_service_active": mining_active,
                "compute_processes": compute_processes,
                "reset_performed": False,
                "sanitization_status": "qualified_unsanitized",
                "eligible_for_reset_now": not blockers,
                "blocking_conditions": blockers,
            }
        )
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hostname": socket.gethostname(),
        "kernel": platform.release(),
        "driver": (Path("/proc/driver/nvidia/version").read_text(encoding="utf-8").strip() if Path("/proc/driver/nvidia/version").is_file() else None),
        "gpus": rendered,
        "docker_containers": docker_containers,
        "mutations_performed": False,
        "evidence_contract": evidence_contract(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = preflight()
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        if args.output.exists():
            raise SystemExit("output already exists; choose a new evidence path")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(
            args.output,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
