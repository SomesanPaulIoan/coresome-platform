#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch
import torch.distributed as dist
import torch.nn as nn


def nccl_worker(rank: int, world_size: int, result_dir: Path) -> None:
    torch.cuda.set_device(rank)
    dist.init_process_group("nccl", init_method="env://")
    size = 128 * 1024 * 1024
    tensor = torch.ones(size // 4, dtype=torch.float32, device=f"cuda:{rank}")
    for _ in range(5):
        dist.all_reduce(tensor)
    torch.cuda.synchronize(rank)
    dist.barrier()
    started = time.perf_counter()
    iterations = 20
    for _ in range(iterations):
        dist.all_reduce(tensor)
    torch.cuda.synchronize(rank)
    dist.barrier()
    elapsed = time.perf_counter() - started
    bandwidth = (
        2 * (world_size - 1) / world_size * size * iterations / elapsed / 1e9
    )
    (result_dir / f"rank-{rank}.json").write_text(
        json.dumps(
            {
                "rank": rank,
                "world_size": world_size,
                "all_reduce_gbps": bandwidth,
                "seconds": elapsed,
                "iterations": iterations,
            }
        ),
        encoding="utf-8",
    )
    dist.destroy_process_group()


def train_worker(rank: int, world_size: int, result_dir: Path) -> None:
    torch.cuda.set_device(rank)
    dist.init_process_group("nccl", init_method="env://")
    device = torch.device(f"cuda:{rank}")
    model = nn.Sequential(
        nn.Linear(1024, 2048),
        nn.GELU(),
        nn.Linear(2048, 1024),
    ).to(device=device, dtype=torch.float16)
    ddp = nn.parallel.DistributedDataParallel(model, device_ids=[rank])
    optimizer = torch.optim.AdamW(ddp.parameters(), lr=1e-4)
    batch = 128
    target = torch.randn(batch, 1024, device=device, dtype=torch.float16)
    for _ in range(5):
        optimizer.zero_grad(set_to_none=True)
        loss = (ddp(target) - target).square().mean()
        loss.backward()
        optimizer.step()
    torch.cuda.synchronize(rank)
    dist.barrier()
    started = time.perf_counter()
    iterations = 20
    for _ in range(iterations):
        optimizer.zero_grad(set_to_none=True)
        loss = (ddp(target) - target).square().mean()
        loss.backward()
        optimizer.step()
    torch.cuda.synchronize(rank)
    dist.barrier()
    elapsed = time.perf_counter() - started
    samples = iterations * batch
    (result_dir / f"rank-{rank}.json").write_text(
        json.dumps(
            {
                "rank": rank,
                "world_size": world_size,
                "training_samples_per_second": samples / elapsed,
                "seconds": elapsed,
                "iterations": iterations,
            }
        ),
        encoding="utf-8",
    )
    dist.destroy_process_group()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("nccl", "train"), required=True)
    parser.add_argument("--world-size", type=int)
    parser.add_argument("--worker", action="store_true")
    args = parser.parse_args()
    if args.worker:
        if "RANK" not in os.environ or "WORLD_SIZE" not in os.environ:
            raise RuntimeError("worker mode requires torchrun environment")
        rank = int(os.environ["RANK"])
        world_size = int(os.environ["WORLD_SIZE"])
        result_dir = Path(os.environ["CORESOME_BENCH_RESULT_DIR"])
        worker = nccl_worker if args.mode == "nccl" else train_worker
        worker(rank, world_size, result_dir)
        return 0

    world_size = args.world_size or torch.cuda.device_count()
    if world_size < 1 or world_size > torch.cuda.device_count():
        raise RuntimeError("invalid world size")
    with tempfile.TemporaryDirectory(prefix="coresome-dist-", dir="/tmp") as temporary:
        result_dir = Path(temporary)
        environment = {
            **os.environ,
            "CORESOME_BENCH_RESULT_DIR": str(result_dir),
        }
        launch = subprocess.run(
            [
                sys.executable,
                "-m",
                "torch.distributed.run",
                "--standalone",
                "--nproc_per_node",
                str(world_size),
                str(Path(__file__).resolve()),
                "--mode",
                args.mode,
                "--worker",
            ],
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
            check=False,
        )
        if launch.returncode != 0:
            sys.stderr.write(launch.stderr[-16000:])
            return launch.returncode
        results = [
            json.loads((result_dir / f"rank-{rank}.json").read_text())
            for rank in range(world_size)
        ]
    output = {
        "mode": args.mode,
        "world_size": world_size,
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "workers": results,
    }
    if args.mode == "train":
        output["aggregate_training_samples_per_second"] = sum(
            row["training_samples_per_second"] for row in results
        )
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
