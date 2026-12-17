#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from pathlib import Path

import torch
import torch.distributed as dist
import torch.multiprocessing as mp
import torch.nn as nn


def nccl_worker(rank: int, world_size: int, result_dir: str, init_file: str) -> None:
    torch.cuda.set_device(rank)
    dist.init_process_group(
        "nccl", init_method=f"file://{init_file}", rank=rank, world_size=world_size
    )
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
    Path(result_dir, f"rank-{rank}.json").write_text(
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


def train_worker(
    rank: int, world_size: int, result_dir: str, init_file: str
) -> None:
    torch.cuda.set_device(rank)
    dist.init_process_group(
        "nccl", init_method=f"file://{init_file}", rank=rank, world_size=world_size
    )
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
    samples = 0
    while time.perf_counter() - started < 15.0:
        optimizer.zero_grad(set_to_none=True)
        loss = (ddp(target) - target).square().mean()
        loss.backward()
        optimizer.step()
        samples += batch
    torch.cuda.synchronize(rank)
    dist.barrier()
    elapsed = time.perf_counter() - started
    Path(result_dir, f"rank-{rank}.json").write_text(
        json.dumps(
            {
                "rank": rank,
                "world_size": world_size,
                "training_samples_per_second": samples / elapsed,
                "seconds": elapsed,
            }
        ),
        encoding="utf-8",
    )
    dist.destroy_process_group()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("nccl", "train"), required=True)
    parser.add_argument("--world-size", type=int, default=torch.cuda.device_count())
    args = parser.parse_args()
    if args.world_size < 1 or args.world_size > torch.cuda.device_count():
        raise RuntimeError("invalid world size")
    result_dir = tempfile.mkdtemp(prefix="coresome-dist-", dir="/tmp")
    init_file = str(Path(result_dir) / "rendezvous")
    worker = nccl_worker if args.mode == "nccl" else train_worker
    mp.spawn(
        worker,
        args=(args.world_size, result_dir, init_file),
        nprocs=args.world_size,
        join=True,
    )
    results = [
        json.loads(Path(result_dir, f"rank-{rank}.json").read_text())
        for rank in range(args.world_size)
    ]
    output = {
        "mode": args.mode,
        "world_size": args.world_size,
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
