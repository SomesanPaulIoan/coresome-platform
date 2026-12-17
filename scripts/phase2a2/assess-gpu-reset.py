#!/usr/bin/env python3
"""Read-only PCIe/NVIDIA reset-capability assessment; never triggers reset."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=False,
    )


def normalize_bdf(raw: str) -> str:
    parts = raw.strip().lower().split(":")
    if len(parts) != 3:
        raise ValueError(f"invalid PCI address: {raw}")
    domain = parts[0].removeprefix("0000") or "0000"
    return f"{domain}:{parts[1]}:{parts[2]}"


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    gpu_query = run(
        [
            "nvidia-smi",
            "--query-gpu=uuid,name,pci.bus_id,mig.mode.current,compute_mode",
            "--format=csv,noheader",
        ]
    )
    if gpu_query.returncode != 0:
        raise SystemExit("nvidia-smi GPU query failed")
    apps_query = run(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid,pid,process_name,used_memory",
            "--format=csv,noheader",
        ]
    )
    apps: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if apps_query.returncode == 0:
        for row in csv.reader(apps_query.stdout.splitlines()):
            if len(row) != 4:
                continue
            apps[row[0].strip()].append(
                {
                    "pid": int(row[1].strip()),
                    "process": row[2].strip(),
                    "memory": row[3].strip(),
                }
            )

    gpus: list[dict[str, Any]] = []
    for row in csv.reader(gpu_query.stdout.splitlines()):
        if len(row) != 5:
            continue
        uuid_value, model, raw_bdf, mig_mode, compute_mode = (
            value.strip() for value in row
        )
        bdf = normalize_bdf(raw_bdf)
        sysfs = Path("/sys/bus/pci/devices") / bdf
        iommu_link = sysfs / "iommu_group"
        iommu_group = None
        group_members: list[str] = []
        try:
            group_path = iommu_link.resolve()
            iommu_group = int(group_path.name)
            group_members = sorted(
                path.name for path in (group_path / "devices").iterdir()
            )
        except OSError:
            pass
        slot_prefix = bdf.rsplit(".", 1)[0]
        slot_functions = sorted(
            path.name
            for path in Path("/sys/bus/pci/devices").iterdir()
            if path.name.startswith(slot_prefix + ".")
        )
        lspci = run(["lspci", "-s", bdf, "-vv"]).stdout
        flr_advertised = "FLReset+" in lspci
        reset_method = read_text(sysfs / "reset_method")
        reset_file = (sysfs / "reset").exists()
        driver = None
        try:
            driver = (sysfs / "driver").resolve().name
        except OSError:
            pass
        gpus.append(
            {
                "uuid": uuid_value,
                "model": model,
                "bdf": bdf,
                "mig_mode": mig_mode,
                "compute_mode": compute_mode,
                "driver": driver,
                "reset_file_present": reset_file,
                "linux_reset_method": reset_method,
                "pcie_flr_advertised": flr_advertised,
                "same_slot_functions": slot_functions,
                "iommu_group": iommu_group,
                "iommu_group_members": group_members,
                "active_compute_apps": apps.get(uuid_value, []),
            }
        )

    group_gpu_counts: dict[int, int] = defaultdict(int)
    for gpu in gpus:
        if gpu["iommu_group"] is not None:
            group_gpu_counts[gpu["iommu_group"]] += 1
    for gpu in gpus:
        gpu["shares_iommu_group_with_gpu"] = (
            group_gpu_counts.get(gpu["iommu_group"], 0) > 1
        )
        gpu["reset_executed"] = False
        gpu["individual_reset_safety_qualified"] = False
        methods = set(str(gpu["linux_reset_method"] or "").split())
        gpu["assessment"] = (
            "requires-isolated-canary"
            if gpu["pcie_flr_advertised"]
            and "flr" in methods
            else "requires-group-or-power-cycle-validation"
        )

    print(
        json.dumps(
            {
                "host": os.uname().nodename,
                "kernel": os.uname().release,
                "read_only_assessment": True,
                "reset_executed": False,
                "gpus": gpus,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
