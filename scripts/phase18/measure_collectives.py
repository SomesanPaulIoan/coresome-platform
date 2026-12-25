#!/usr/bin/env python3
"""Measure same-host NCCL all-reduce using an eligible signed environment."""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import ControlBridge, REGISTRY_IMAGE_RE, qualify_case


RANK_SCRIPT = """
import json
import os
import statistics
import time
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist

rank = int(os.environ["LOCAL_RANK"])
torch.cuda.set_device(rank)
dist.init_process_group("nccl", timeout=timedelta(seconds=30))
world = dist.get_world_size()
try:
    measurements = []
    for size in (1 << 20, 32 << 20, 64 << 20):
        tensor = torch.empty(size // 4, device=rank)
        elapsed = []
        for iteration in range(13):
            tensor.fill_(rank + 1)
            torch.cuda.synchronize()
            start = time.perf_counter()
            dist.all_reduce(tensor)
            torch.cuda.synchronize()
            duration = time.perf_counter() - start
            if iteration >= 3:
                elapsed.append(duration)
        if not bool(torch.all(tensor == world * (world + 1) / 2)):
            raise RuntimeError("NCCL result differs from the expected sum")
        measurements.append({
            "bytes_per_rank": size,
            "iterations": len(elapsed),
            "median_seconds": statistics.median(elapsed),
            "max_seconds": max(elapsed),
        })
    Path(f"rank-{rank}.json").write_text(json.dumps({
        "rank": rank, "torch": torch.__version__, "cuda": torch.version.cuda,
        "nccl": torch.cuda.nccl.version(), "all_reduce": measurements,
        "allocated_bytes": torch.cuda.max_memory_allocated(rank),
        "reserved_bytes": torch.cuda.max_memory_reserved(rank),
    }))
finally:
    dist.destroy_process_group()
"""


def workload(count: int) -> str:
    return f"""
import json
import os
import subprocess
import tempfile
from pathlib import Path

def telemetry():
    data = subprocess.check_output([
        "nvidia-smi", "--query-gpu=uuid,temperature.gpu,pcie.link.gen.current,pcie.link.width.current",
        "--format=csv,noheader,nounits",
    ], timeout=5, text=True)
    records = [row.split(", ") for row in data.splitlines()]
    if len(records) != {count} or any(int(row[1]) >= 82 for row in records):
        raise RuntimeError("GPU count or thermal preflight failed")
    return records

before = telemetry()
with tempfile.TemporaryDirectory(dir="/workspace", prefix="nccl-check-") as directory:
    root = Path(directory)
    (root / "ranks.py").write_text({RANK_SCRIPT!r})
    run = subprocess.run(
        ["torchrun", "--standalone", "--nproc-per-node", "{count}", "ranks.py"],
        cwd=root, env={{**os.environ, "NCCL_DEBUG": "INFO", "OMP_NUM_THREADS": "1"}},
        capture_output=True, text=True, timeout=90,
    )
    if run.returncode:
        raise RuntimeError(f"NCCL worker exited with status {{run.returncode}}")
    ranks = [json.loads((root / f"rank-{{rank}}.json").read_text()) for rank in range({count})]
    transports = [name for name in ("P2P/", "SHM/", "NET/Socket") if name in run.stdout]
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({{
    "ranks": ranks, "driver_transports_observed": transports,
    "devices_before": before, "devices_after": telemetry(),
}}))
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpu-count", required=True, choices=(4, 5), type=int)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    digest = REGISTRY_IMAGE_RE.fullmatch(args.image)
    if not digest:
        parser.error("--image requires a signed registry reference pinned by digest")
    ssh = Path.home() / ".ssh"
    with tempfile.TemporaryDirectory(prefix="coresome-nccl-key-") as directory:
        private_key = Path(directory) / "key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(private_key)], check=True)
        with contextlib.closing(ControlBridge(ssh / "pcg-hostinger-edge-ed25519", "100.119.169.43")) as bridge:
            result = qualify_case(
                bridge, ssh / "pcg-rig-audit-ed25519", private_key, private_key.with_suffix(".pub").read_text().strip(),
                image_ref=args.image, registry_digest=digest[1], image_id=digest[1],
                template_id="vllm-multigpu-cuda" if args.gpu_count == 4 else "vllm-dp-cuda",
                template_version="phase5s", cuda_version="13.0",
                suite="nccl-allreduce", rig="rig2", gpu_count=args.gpu_count,
                gpu_models=["NVIDIA GeForce RTX 4090"],
                custom_script=workload(args.gpu_count), workload_timeout_s=150,
            )
    observed = result["workload"]
    if {row[0] for row in observed["devices_before"]} != set(result["gpu_uuids"]):
        raise RuntimeError("Observed CUDA device set differs from requested GPUs")
    for key in ("devices_before", "devices_after"):
        observed[key] = [
            {"temperature_c": int(row[1]), "pcie_gen": int(row[2]), "pcie_lanes": int(row[3])}
            for row in observed[key]
        ]
    args.output.write_text(json.dumps({
        "count": result["gpu_count"], "image_digest": digest[1],
        "provisioning_seconds": result["provisioning_seconds"], "terminated": result["terminated"],
        "unrelated_miners_verified": result["unrelated_miners_verified"], **observed,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
