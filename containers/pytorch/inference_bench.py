#!/usr/bin/env python3
from __future__ import annotations

import concurrent.futures
import json
import os
import time

import torch
import torch.nn as nn


def build_model(device: torch.device) -> nn.Module:
    model = nn.Sequential(
        nn.Linear(1024, 4096),
        nn.GELU(),
        nn.Linear(4096, 2048),
        nn.GELU(),
        nn.Linear(2048, 1024),
    ).eval()
    model = model.to(device=device, dtype=torch.float16)
    return model


def run_gpu(device_index: int, seconds: float = 20.0) -> dict:
    device = torch.device(f"cuda:{device_index}")
    torch.cuda.set_device(device)
    model = build_model(device)
    batch = torch.randn(64, 1024, device=device, dtype=torch.float16)
    with torch.inference_mode():
        for _ in range(10):
            model(batch)
        torch.cuda.synchronize(device)
        started = time.perf_counter()
        samples = 0
        while time.perf_counter() - started < seconds:
            output = model(batch)
            samples += output.shape[0]
        torch.cuda.synchronize(device)
        elapsed = time.perf_counter() - started
    return {
        "device": device_index,
        "name": torch.cuda.get_device_name(device),
        "inference_samples_per_second": samples / elapsed,
        "seconds": elapsed,
        "vram_allocated_mb": torch.cuda.memory_allocated(device) / 1024**2,
        "errors": 0,
    }


def main() -> int:
    if not torch.cuda.is_available():
        raise RuntimeError("PyTorch reports CUDA unavailable")
    count = torch.cuda.device_count()
    if count == 1:
        single = [run_gpu(0)]
        multi = None
    else:
        single = [run_gpu(0, seconds=12.0)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=count) as pool:
            futures = [
                pool.submit(run_gpu, index, 12.0) for index in range(count)
            ]
            multi = [future.result() for future in futures]
    print(
        json.dumps(
            {
                "torch_version": torch.__version__,
                "cuda_version": torch.version.cuda,
                "cuda_available": True,
                "device_count": count,
                "visible_devices": os.environ.get("NVIDIA_VISIBLE_DEVICES"),
                "single_gpu_inference": single,
                "multi_gpu_inference": multi,
                "aggregate_multi_samples_per_second": (
                    sum(item["inference_samples_per_second"] for item in multi)
                    if multi
                    else None
                ),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

