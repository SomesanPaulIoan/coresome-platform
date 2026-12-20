#!/usr/bin/env python3
"""Read-only CPU, IOMMU, PCIe, NUMA and GPU inventory for Phase 4."""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import re
import subprocess
from pathlib import Path
from typing import Any


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=False,
    )


def cpu_model() -> str | None:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.lower().startswith("model name"):
            return line.split(":", 1)[1].strip()
    return None


def cpu_virtualization_flags() -> list[str]:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.lower().startswith("flags"):
            flags = set(line.split(":", 1)[1].split())
            return sorted(flags & {"vmx", "svm", "sev", "sev_es"})
    return []


def iommu_kernel_args() -> list[str]:
    cmdline = Path("/proc/cmdline").read_text(encoding="utf-8").split()
    return sorted(
        item
        for item in cmdline
        if re.search(r"(^|_)(iommu|amd_iommu|intel_iommu)(=|_|$)", item)
    )


def normalize_bdf(value: str) -> str:
    parts = value.strip().lower().split(":")
    if len(parts) != 3:
        return value.strip().lower()
    domain = parts[0].removeprefix("0000") or "0000"
    return f"{domain}:{parts[1]}:{parts[2]}"


def pci_devices() -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    root = Path("/sys/bus/pci/devices")
    for path in sorted(root.iterdir()):
        class_code = read_text(path / "class") or ""
        if not class_code.startswith(("0x0300", "0x0302")):
            continue
        bdf = normalize_bdf(path.name)
        group_path = (path / "iommu_group").resolve()
        group_members: list[str] = []
        iommu_group: int | None = None
        try:
            iommu_group = int(group_path.name)
            group_members = sorted(
                member.name for member in (group_path / "devices").iterdir()
            )
        except (OSError, ValueError):
            pass
        driver = None
        try:
            driver = (path / "driver").resolve().name
        except OSError:
            pass
        slot_prefix = bdf.rsplit(".", 1)[0]
        functions = sorted(
            item.name
            for item in root.iterdir()
            if item.name.startswith(slot_prefix + ".")
        )
        devices.append(
            {
                "bdf": bdf,
                "class": class_code,
                "vendor": read_text(path / "vendor"),
                "device": read_text(path / "device"),
                "driver": driver,
                "iommu_group": iommu_group,
                "iommu_group_members": group_members,
                "slot_functions": functions,
                "reset_file_present": (path / "reset").exists(),
                "linux_reset_method": read_text(path / "reset_method"),
            }
        )
    return devices


def gpu_inventory(pci: list[dict[str, Any]]) -> list[dict[str, Any]]:
    query = run(
        [
            "nvidia-smi",
            "--query-gpu=uuid,name,pci.bus_id,driver_version,"
            "pcie.link.gen.current,pcie.link.gen.max,pcie.link.width.current,"
            "pcie.link.width.max,temperature.gpu,power.draw,power.limit,memory.total",
            "--format=csv,noheader",
        ]
    )
    if query.returncode != 0:
        return []
    pci_by_bdf = {item["bdf"]: item for item in pci}
    result: list[dict[str, Any]] = []
    for row in csv.reader(query.stdout.splitlines()):
        if len(row) != 12:
            continue
        values = [value.strip() for value in row]
        bdf = normalize_bdf(values[2])
        metadata = pci_by_bdf.get(bdf, {})
        lspci = run(["lspci", "-s", bdf, "-vv"]).stdout
        result.append(
            {
                "uuid": values[0],
                "model": values[1],
                "bdf": bdf,
                "driver_version": values[3],
                "driver_bound": metadata.get("driver"),
                "pcie_gen_current": values[4],
                "pcie_gen_max": values[5],
                "pcie_width_current": values[6],
                "pcie_width_max": values[7],
                "temperature_c": values[8],
                "power_draw": values[9],
                "power_limit": values[10],
                "memory_total": values[11],
                "iommu_group": metadata.get("iommu_group"),
                "iommu_group_members": metadata.get("iommu_group_members", []),
                "slot_functions": metadata.get("slot_functions", []),
                "reset_file_present": metadata.get("reset_file_present", False),
                "linux_reset_method": metadata.get("linux_reset_method"),
                "pcie_flr_advertised": "FLReset+" in lspci,
            }
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allow-non-root",
        action="store_true",
        help="allow a read-only inventory without nvidia-smi privilege",
    )
    args = parser.parse_args()
    if os.geteuid() != 0 and not args.allow_non_root:
        raise SystemExit("run as root or pass --allow-non-root")
    pci = pci_devices()
    gpus = gpu_inventory(pci)
    gpu_by_group: dict[Any, int] = {}
    for gpu in gpus:
        if gpu.get("iommu_group") is not None:
            gpu_by_group[gpu["iommu_group"]] = gpu_by_group.get(gpu["iommu_group"], 0) + 1
    for gpu in gpus:
        gpu["shares_iommu_group_with_gpu"] = (
            gpu_by_group.get(gpu.get("iommu_group"), 0) > 1
        )
        gpu["reset_executed"] = False
        gpu["individual_reset_safety_qualified"] = False
    numa_nodes = sorted(
        str(path.name.removeprefix("node"))
        for path in Path("/sys/devices/system/node").glob("node[0-9]*")
        if read_text(path / "online") in {"1", None}
    )
    print(
        json.dumps(
            {
                "host": platform.node(),
                "architecture": platform.machine(),
                "kernel": platform.release(),
                "cpu_model": cpu_model(),
                "cpu_virtualization_flags": cpu_virtualization_flags(),
                "iommu_kernel_args": iommu_kernel_args(),
                "iommu_groups_total": len(list(Path("/sys/kernel/iommu_groups").glob("*"))),
                "numa_nodes_online": numa_nodes,
                "pci_gpu_functions": pci,
                "gpus": gpus,
                "read_only": True,
                "reset_executed": False,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
