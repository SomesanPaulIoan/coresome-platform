#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import time
from pathlib import Path

from coresome.common import run


def cpu_worker(seconds: float, return_queue) -> None:
    payload = b"x" * (1024 * 1024)
    started = time.perf_counter()
    digest = b"seed"
    operations = 0
    while time.perf_counter() - started < seconds:
        digest = hashlib.sha256(digest + payload).digest()
        operations += 1
    return_queue.put((time.perf_counter() - started, operations))


def cpu_bench(seconds: float = 3.0) -> dict:
    workers = os.cpu_count() or 1
    queue = mp.Queue()
    processes = [
        mp.Process(target=cpu_worker, args=(seconds, queue))
        for _ in range(workers)
    ]
    for process in processes:
        process.start()
    results = [queue.get() for _ in processes]
    for process in processes:
        process.join()
    return {
        "workers": workers,
        "seconds": seconds,
        "aggregate_sha256_mb_per_second": sum(
            count for _, count in results
        )
        / max(elapsed for elapsed, _ in results),
    }


def ram_bench() -> dict:
    size = 256 * 1024 * 1024
    source = bytearray(size)
    destination = bytearray(size)
    started = time.perf_counter()
    for _ in range(8):
        destination[:] = source
    elapsed = time.perf_counter() - started
    return {
        "copy_gbps": size * 8 * 2 / elapsed / 1e9,
        "seconds": elapsed,
    }


def storage_bench() -> dict:
    root = Path("/var/lib/coresome-agent/qualification")
    root.mkdir(parents=True, exist_ok=True)
    path = root / "io.bin"
    try:
        write = run(
            [
                "dd",
                "if=/dev/zero",
                "of=" + str(path),
                "bs=1M",
                "count=1024",
                "oflag=direct",
                "conv=fdatasync",
            ],
            timeout=180,
        )
        read = run(
            [
                "dd",
                "if=" + str(path),
                "of=/dev/null",
                "bs=1M",
                "iflag=direct",
            ],
            timeout=180,
        )
        return {
            "write": write.stderr.strip().splitlines()[-1],
            "read": read.stderr.strip().splitlines()[-1],
            "bytes": 1024 * 1024 * 1024,
        }
    finally:
        path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    result = {
        "hostname": os.uname().nodename,
        "cpu": cpu_bench(1.5 if args.quick else 3.0),
        "ram": ram_bench(),
        "storage": storage_bench(),
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

