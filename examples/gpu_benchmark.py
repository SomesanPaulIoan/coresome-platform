#!/usr/bin/env python3
"""Measure independent FP16/BF16 matrix multiplication on allocated GPUs."""

from __future__ import annotations

import argparse
import json
import time

import torch


def measure(device_index: int, size: int, dtype: torch.dtype, repeats: int) -> dict:
    device = torch.device(f"cuda:{device_index}")
    torch.cuda.set_device(device)
    left = torch.randn((size, size), device=device, dtype=dtype)
    right = torch.randn((size, size), device=device, dtype=dtype)

    for _ in range(5):
        left @ right
    torch.cuda.synchronize(device)

    started = time.perf_counter()
    for _ in range(repeats):
        left @ right
    torch.cuda.synchronize(device)
    elapsed = time.perf_counter() - started
    # One matrix multiply-add is two floating-point operations per element.
    tflops = 2 * size**3 * repeats / elapsed / 1e12
    properties = torch.cuda.get_device_properties(device_index)
    return {
        "device": device_index,
        "name": properties.name,
        "dtype": str(dtype).replace("torch.", ""),
        "matrix_size": size,
        "repeats": repeats,
        "seconds": elapsed,
        "tflops": tflops,
        "vram_allocated_mib": torch.cuda.memory_allocated(device) / 1024**2,
        "vram_reserved_mib": torch.cuda.memory_reserved(device) / 1024**2,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=4096)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--dtype", choices=("float16", "bfloat16"), default="float16")
    args = parser.parse_args()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA is not available in this instance")
    dtype = getattr(torch, args.dtype)
    results = []
    # Sequential per-GPU measurements make each row an independent aggregate
    # throughput result. They are not distributed-training performance.
    for index in range(torch.cuda.device_count()):
        results.append(measure(index, args.size, dtype, args.repeats))
    print(
        json.dumps(
            {
                "torch_version": torch.__version__,
                "cuda_version": torch.version.cuda,
                "device_count": torch.cuda.device_count(),
                "measurement": "independent-per-gpu-matmul",
                "aggregate_independent_tflops": sum(
                    item["tflops"] for item in results
                ),
                "gpus": results,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
