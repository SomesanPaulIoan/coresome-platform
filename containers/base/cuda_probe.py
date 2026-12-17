#!/usr/bin/env python3
"""CUDA driver API probes that do not require a toolkit compiler."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import time


def check(result: int, operation: str) -> None:
    if result != 0:
        raise RuntimeError(f"{operation} failed with CUresult={result}")


def symbol(library, *names: str):
    for name in names:
        try:
            return getattr(library, name)
        except AttributeError:
            continue
    raise AttributeError("none of these CUDA symbols exist: " + ", ".join(names))


def main() -> int:
    cuda = ctypes.CDLL("libcuda.so.1")
    check(cuda.cuInit(0), "cuInit")
    count = ctypes.c_int()
    check(cuda.cuDeviceGetCount(ctypes.byref(count)), "cuDeviceGetCount")
    devices = []
    contexts = []
    for ordinal in range(count.value):
        device = ctypes.c_int()
        check(cuda.cuDeviceGet(ctypes.byref(device), ordinal), "cuDeviceGet")
        name = ctypes.create_string_buffer(256)
        check(cuda.cuDeviceGetName(name, 256, device), "cuDeviceGetName")
        context = ctypes.c_void_p()
        create = symbol(cuda, "cuCtxCreate_v2", "cuCtxCreate")
        check(create(ctypes.byref(context), 0, device), "cuCtxCreate")
        contexts.append(context)
        devices.append({"ordinal": ordinal, "name": name.value.decode()})
    if not devices:
        raise RuntimeError("no CUDA devices visible")

    size = 256 * 1024 * 1024
    repeats = 8
    results = []
    allocated: list[tuple[ctypes.c_void_p, ctypes.c_void_p]] = []
    set_context = symbol(cuda, "cuCtxSetCurrent")
    mem_alloc = symbol(cuda, "cuMemAlloc_v2", "cuMemAlloc")
    mem_free = symbol(cuda, "cuMemFree_v2", "cuMemFree")
    h_to_d = symbol(cuda, "cuMemcpyHtoD_v2", "cuMemcpyHtoD")
    d_to_h = symbol(cuda, "cuMemcpyDtoH_v2", "cuMemcpyDtoH")
    d_to_d = symbol(cuda, "cuMemcpyDtoD_v2", "cuMemcpyDtoD")
    synchronize = symbol(cuda, "cuCtxSynchronize")
    host = ctypes.create_string_buffer(size)
    for index, context in enumerate(contexts):
        check(set_context(context), "cuCtxSetCurrent")
        src = ctypes.c_uint64()
        dst = ctypes.c_uint64()
        check(mem_alloc(ctypes.byref(src), size), "cuMemAlloc(src)")
        check(mem_alloc(ctypes.byref(dst), size), "cuMemAlloc(dst)")
        allocated.append((src, dst))
        h2d_start = time.perf_counter()
        for _ in range(repeats):
            check(h_to_d(src, host, size), "cuMemcpyHtoD")
        check(synchronize(), "cuCtxSynchronize(HtoD)")
        h2d_s = time.perf_counter() - h2d_start
        d2h_start = time.perf_counter()
        for _ in range(repeats):
            check(d_to_h(host, src, size), "cuMemcpyDtoH")
        check(synchronize(), "cuCtxSynchronize(DtoH)")
        d2h_s = time.perf_counter() - d2h_start
        d2d_start = time.perf_counter()
        for _ in range(repeats):
            check(d_to_d(dst, src, size), "cuMemcpyDtoD")
        check(synchronize(), "cuCtxSynchronize(DtoD)")
        d2d_s = time.perf_counter() - d2d_start
        results.append(
            {
                **devices[index],
                "host_to_device_gbps": size * repeats / h2d_s / 1e9,
                "device_to_host_gbps": size * repeats / d2h_s / 1e9,
                "device_memory_copy_gbps": 2 * size * repeats / d2d_s / 1e9,
                "cuda_memcpy_ok": True,
            }
        )

    peer_results = []
    if len(contexts) >= 2:
        peer_copy = symbol(cuda, "cuMemcpyPeer")
        enable_peer = getattr(cuda, "cuCtxEnablePeerAccess", None)
        for source in range(len(contexts)):
            for target in range(len(contexts)):
                if source == target:
                    continue
                if enable_peer is not None:
                    check(set_context(contexts[target]), "cuCtxSetCurrent(target)")
                    enable_result = enable_peer(contexts[source], 0)
                else:
                    enable_result = 801
                if enable_result not in {0, 704}:
                    peer_results.append(
                        {
                            "source": source,
                            "target": target,
                            "peer_access": False,
                            "status": enable_result,
                        }
                    )
                    continue
                src_ptr = allocated[source][0]
                dst_ptr = allocated[target][0]
                start = time.perf_counter()
                for _ in range(2):
                    check(
                        peer_copy(
                            contexts[target],
                            dst_ptr,
                            contexts[source],
                            src_ptr,
                            size,
                        ),
                        "cuMemcpyPeer",
                    )
                check(
                    synchronize(),
                    "cuCtxSynchronize(cuMemcpyPeer)",
                )
                elapsed = time.perf_counter() - start
                peer_results.append(
                    {
                        "source": source,
                        "target": target,
                        "peer_access": True,
                        "copy_gbps": 2 * size / elapsed / 1e9,
                    }
                )

    for context, (src, dst) in zip(contexts, allocated):
        check(set_context(context), "cuCtxSetCurrent")
        check(mem_free(src), "cuMemFree(src)")
        check(mem_free(dst), "cuMemFree(dst)")
        destroy = symbol(cuda, "cuCtxDestroy_v2", "cuCtxDestroy")
        check(destroy(context), "cuCtxDestroy")
    print(
        json.dumps(
            {
                "cuda_driver_ok": True,
                "cuda_visible_devices": os.environ.get("NVIDIA_VISIBLE_DEVICES"),
                "devices": results,
                "peer": peer_results,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"cuda_driver_ok": False, "error": str(error)}))
        raise SystemExit(1)

