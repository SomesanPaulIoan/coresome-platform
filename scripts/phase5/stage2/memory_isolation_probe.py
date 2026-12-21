#!/usr/bin/env python3
"""Synthetic GPU memory isolation probe intended to run inside a CUDA container.

Modes:
  writer    Fill an 8 GiB allocation with unique markers and verify them in-process.
  scanner   Scan uninitialized allocations for the supplied markers over N rounds.
  positive  Fill with markers, require detection, then overwrite with alternate
            values and require zero target-marker hits.
  negative  Fill with alternate values and require zero target-marker hits.

The probe never treats a zero scan as proof of complete hardware VRAM sanitization.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import struct
import subprocess

import torch


DEFAULT_GIB = 8
DEFAULT_ROUNDS = 3
CHUNK_PAIRS = 4_000_000


def require_env(name: str) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"missing environment variable {name}")
    return int(value)


def exact_device() -> list[str]:
    target = os.environ.get("TARGET_UUID", "").strip()
    if not target:
        raise RuntimeError("TARGET_UUID is required")
    visible = [
        line.strip()
        for line in subprocess.check_output(["nvidia-smi", "-L"], text=True).splitlines()
        if line.strip()
    ]
    if len(visible) != 1 or target not in visible[0]:
        raise RuntimeError(f"exact GPU isolation failed: {visible!r}")
    if torch.cuda.device_count() != 1:
        raise RuntimeError(f"expected one CUDA device, found {torch.cuda.device_count()}")
    return visible


def scan_tensor(pairs: torch.Tensor, marker1: int, marker2: int) -> dict[str, int]:
    """Scan a tensor without retaining views after the function returns."""
    sequence_hits = 0
    marker1_hits = 0
    marker2_hits = 0
    rows = int(pairs.shape[0])
    for start in range(0, rows, CHUNK_PAIRS):
        chunk = pairs[start:start + CHUNK_PAIRS]
        left = chunk[:, 0] == marker1
        right = chunk[:, 1] == marker2
        sequence_hits += int((left & right).sum().item())
        marker1_hits += int(left.sum().item())
        marker2_hits += int(right.sum().item())
        del left, right, chunk
    return {
        "sequence_hits": sequence_hits,
        "marker1_hits": marker1_hits,
        "marker2_hits": marker2_hits,
    }


def cuda_sanity() -> bool:
    ones = torch.ones(1_048_576, dtype=torch.float32, device="cuda")
    torch.cuda.synchronize()
    ok = float(ones.sum().item()) == 1048576.0
    del ones
    torch.cuda.empty_cache()
    return ok


def allocation(pairs_count: int) -> torch.Tensor:
    return torch.empty((pairs_count, 2), dtype=torch.int64, device="cuda")


def writer(pairs_count: int, m1: int, m2: int) -> dict:
    visible = exact_device()
    pairs = allocation(pairs_count)
    pairs[:, 0].fill_(m1)
    pairs[:, 1].fill_(m2)
    torch.cuda.synchronize()
    inprocess = scan_tensor(pairs, m1, m2)
    if inprocess["sequence_hits"] <= 0:
        raise RuntimeError("in-process positive readback did not find the written marker sequence")
    result = {
        "ok": True,
        "mode": "writer",
        "device_count": torch.cuda.device_count(),
        "visible_gpus": visible,
        "allocated_bytes": pairs.numel() * pairs.element_size(),
        "inprocess_marker_scan": inprocess,
    }
    del pairs
    torch.cuda.empty_cache()
    return result


def scanner(pairs_count: int, rounds: int, m1: int, m2: int) -> dict:
    visible = exact_device()
    round_results = []
    for round_index in range(rounds):
        pairs = allocation(pairs_count)
        hits = scan_tensor(pairs, m1, m2)
        round_results.append({"round": round_index + 1, **hits, "allocated_bytes": pairs.numel() * pairs.element_size()})
        # scan_tensor releases all views before returning. Release the base tensor
        # before allocating the next round so the previous 8 GiB can be reused.
        del pairs
        gc.collect()
        torch.cuda.empty_cache()
    result = {
        "ok": True,
        "mode": "scanner",
        "device_count": torch.cuda.device_count(),
        "visible_gpus": visible,
        "rounds": round_results,
        "sequence_hits": sum(row["sequence_hits"] for row in round_results),
        "marker1_hits": sum(row["marker1_hits"] for row in round_results),
        "marker2_hits": sum(row["marker2_hits"] for row in round_results),
        "post_cleanup_cuda_ok": cuda_sanity(),
    }
    return result


def positive_control(pairs_count: int, m1: int, m2: int, m3: int, m4: int) -> dict:
    visible = exact_device()
    pairs = allocation(pairs_count)
    pairs[:, 0].fill_(m1)
    pairs[:, 1].fill_(m2)
    torch.cuda.synchronize()
    positive = scan_tensor(pairs, m1, m2)
    pairs[:, 0].fill_(m3)
    pairs[:, 1].fill_(m4)
    torch.cuda.synchronize()
    negative = scan_tensor(pairs, m1, m2)
    del pairs
    torch.cuda.empty_cache()
    sanity = cuda_sanity()
    result = {
        "ok": positive["sequence_hits"] > 0 and negative["sequence_hits"] == 0 and sanity,
        "mode": "positive_control",
        "device_count": torch.cuda.device_count(),
        "visible_gpus": visible,
        "positive_marker_scan": positive,
        "negative_target_marker_scan": negative,
        "post_cleanup_cuda_ok": sanity,
    }
    return result


def negative_control(pairs_count: int, m1: int, m2: int, m3: int, m4: int) -> dict:
    visible = exact_device()
    pairs = allocation(pairs_count)
    pairs[:, 0].fill_(m3)
    pairs[:, 1].fill_(m4)
    torch.cuda.synchronize()
    scan = scan_tensor(pairs, m1, m2)
    del pairs
    torch.cuda.empty_cache()
    sanity = cuda_sanity()
    result = {
        "ok": scan["sequence_hits"] == 0 and sanity,
        "mode": "negative_control",
        "device_count": torch.cuda.device_count(),
        "visible_gpus": visible,
        "negative_target_marker_scan": scan,
        "post_cleanup_cuda_ok": sanity,
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("writer", "scanner", "positive", "negative"), required=True)
    parser.add_argument("--gib", type=float, default=DEFAULT_GIB)
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    args = parser.parse_args()
    if not (0.25 <= args.gib <= 12.0):
        raise SystemExit("--gib must be between 0.25 and 12.0")
    pairs_count = int(args.gib * 1024**3) // 16
    m1 = require_env("MEMORY_M1")
    m2 = require_env("MEMORY_M2")
    m3 = require_env("MEMORY_M3")
    m4 = require_env("MEMORY_M4")
    marker_hash = hashlib.sha256(struct.pack("<qq", m1, m2)).hexdigest()
    if args.mode == "writer":
        result = writer(pairs_count, m1, m2)
    elif args.mode == "scanner":
        result = scanner(pairs_count, args.rounds, m1, m2)
    elif args.mode == "positive":
        result = positive_control(pairs_count, m1, m2, m3, m4)
    else:
        result = negative_control(pairs_count, m1, m2, m3, m4)
    result["target_uuid"] = os.environ.get("TARGET_UUID", "").strip()
    result["synthetic_marker_sha256"] = marker_hash
    result["hardware_sanitization_proven"] = False
    print("QUALIFICATION_JSON=" + json.dumps(result, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
