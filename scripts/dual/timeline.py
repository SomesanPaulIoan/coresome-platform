"""Use merged physical kernel intervals on the shared CUPTI timebase. No utilization proxy."""

import functools
import json
import operator
import os
import tempfile
from collections import Counter


def union(spans):
    result = []
    for a, b in sorted(spans):
        if b <= a:
            continue
        if result and result[-1][1] >= a:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    return result


def duration(spans):
    return sum(b - a for a, b in union(spans))


def both(left, right):
    return duration(left) + duration(right) - duration(left + right)


def summarize(events):
    kernels = [[], []]
    copies = [[], []]
    amounts = [Counter(), Counter()]
    types = [Counter(), Counter()]
    sync, launch = [], []
    for e in events:
        if e.get("ph") != "X" or not e.get("dur"):
            continue
        cat = e.get("cat")
        args = e.get("args", {})
        d = args.get("device")
        name = e["name"]
        span = (e["ts"], e["ts"] + e["dur"])
        if cat in {"cuda_runtime", "cuda_driver"}:
            if "Synchronize" in name:
                sync.append(span)
            if "Launch" in name:
                launch.append(span)
        if d not in (0, 1):
            continue
        if cat == "kernel":
            kernels[d].append(span)
            label = "other"
            for word in (
                "flash",
                "fmha",
                "fp8",
                "e4m3",
                "gemm",
                "cutlass",
                "elementwise",
                "reduce",
                "copy",
            ):
                if word in name.lower():
                    label = word
                    break
            types[d][label] += e["dur"]
        if cat == "gpu_memcpy":
            copies[d].append(span)
            amounts[d][name] += int(args.get("bytes", 0))
    if not all(kernels):
        return {"available": False, "reason": "no two-device kernel timeline"}
    work = functools.reduce(operator.iadd, kernels + copies, [])
    window = max(b for a, b in work) - min(a for a, b in work)
    concurrent = both(*kernels)
    boards = []
    for i, k in enumerate(kernels):
        occupied = duration(k + copies[i])
        boards.append(
            {
                "kernel_ms": duration(k) / 1000,
                "copy_ms": duration(copies[i]) / 1000,
                "copy_under_kernel_ms": both(k, copies[i]) / 1000,
                "unattributed_gap_ms": (window - occupied) / 1000,
                "physical_copy_bytes": dict(amounts[i]),
                "kernel_categories_us": dict(types[i]),
                "kernel_count": len(k),
            }
        )
    return {
        "available": True,
        "span_ms": window / 1000,
        "both_kernel_ms": concurrent / 1000,
        "both_percent": 100 * concurrent / window,
        "host_sync_ms": duration(sync) / 1000,
        "host_launch_ms": duration(launch) / 1000,
        "boards": boards,
    }


def trace(work):
    import torch
    from torch.profiler import ProfilerActivity, profile

    if ProfilerActivity.CUDA not in torch.profiler.supported_activities():
        return {"available": False, "reason": "CUDA profiling not available"}
    with tempfile.TemporaryDirectory(dir="/workspace") as tmp:
        path = os.path.join(tmp, "private.json")
        with profile(activities=[ProfilerActivity.CPU, ProfilerActivity.CUDA]) as p:
            work()
        p.export_chrome_trace(path)
        with open(path) as f:
            return summarize(json.load(f)["traceEvents"])
