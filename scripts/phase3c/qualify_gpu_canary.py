#!/usr/bin/env python3
"""Run a bounded, exact-UUID hardware canary without resetting the GPU.

The script is intended to run as root on the physical Coresome host that owns
the GPU. It stops only that GPU's individual mining unit, runs signed
diagnostic images with the exact CDI UUID, restores the miner, and compares
all unaffected mining container IDs, GPU power limits, Xid events, and
Remapped Rows counters against the pre-test baseline.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any


MINERS_QUERY = ["docker", "ps", "--format", "{{.Names}}|{{.ID}}"]
GPU_QUERY = (
    "uuid,name,pci.bus_id,driver_version,memory.total,memory.used,"
    "temperature.gpu,power.draw,power.limit,pstate"
)

STRESS_PROGRAM = r'''
import json, math, os, time
import torch

result = {"ok": False}
try:
    started = time.monotonic()
    duration = int(os.environ["CORESOME_CANARY_DURATION"])
    if not torch.cuda.is_available():
        raise RuntimeError("torch.cuda.is_available() is false")
    if torch.cuda.device_count() != 1:
        raise RuntimeError(
            f"exact GPU isolation failed: device_count={torch.cuda.device_count()}"
        )
    torch.cuda.set_device(0)
    props = torch.cuda.get_device_properties(0)
    total_bytes = int(props.total_memory)
    free_bytes, total_bytes = torch.cuda.mem_get_info(0)
    torch.manual_seed(20261219)

    # Correctness reference for repeated kernels under sustained load.
    ref_a = torch.randn((256, 256), dtype=torch.float32)
    ref_b = torch.randn((256, 256), dtype=torch.float32)
    ref = ref_a @ ref_b
    dev_a = ref_a.to(device="cuda", dtype=torch.bfloat16)
    dev_b = ref_b.to(device="cuda", dtype=torch.bfloat16)

    def verify_reference():
        actual = (dev_a @ dev_b).float().cpu()
        relative = (actual - ref).norm() / ref.norm().clamp_min(1e-12)
        if not torch.isfinite(relative) or float(relative) > 0.02:
            raise RuntimeError(f"reference matmul mismatch: relative={float(relative)}")

    verify_reference()

    # Alternate matmul and convolution kernels at stable tensor-core precision.
    matmul_size = 6144
    a = torch.randn(
        (matmul_size, matmul_size), dtype=torch.bfloat16, device="cuda"
    )
    b = torch.randn(
        (matmul_size, matmul_size), dtype=torch.bfloat16, device="cuda"
    )
    conv_x = torch.randn(
        (16, 32, 128, 128), dtype=torch.bfloat16, device="cuda"
    )
    conv_w = torch.randn(
        (64, 32, 3, 3), dtype=torch.bfloat16, device="cuda"
    )

    def large_vram_round_trip(pattern_offset: int):
        free, _ = torch.cuda.mem_get_info(0)
        target = min(18 * 1024**3, int(free * 0.78))
        if target < 8 * 1024**3:
            raise RuntimeError(f"insufficient free VRAM for fill test: {free}")
        chunk = 16 * 1024**2
        buffer = torch.empty(target, dtype=torch.uint8, device="cuda")
        completed = 0
        while completed < target:
            length = min(chunk, target - completed)
            pattern = (
                (torch.arange(length, device="cuda", dtype=torch.int64)
                 + completed + pattern_offset)
                % 251
            ).to(torch.uint8)
            window = buffer[completed:completed + length]
            window.copy_(pattern)
            torch.cuda.synchronize()
            if not torch.equal(window, pattern):
                raise RuntimeError(f"VRAM readback mismatch at byte {completed}")
            completed += length
        del buffer
        torch.cuda.empty_cache()
        return target

    first_fill = large_vram_round_trip(0)
    torch.cuda.reset_peak_memory_stats(0)
    warmup_start = torch.cuda.Event(enable_timing=True)
    warmup_end = torch.cuda.Event(enable_timing=True)
    for _ in range(4):
        c = torch.matmul(a, b)
    torch.cuda.synchronize()
    del c

    compute_started = time.monotonic()
    deadline = compute_started + duration
    iterations = 0
    convolution_iterations = 0
    total_matmul_seconds = 0.0
    total_conv_seconds = 0.0
    while time.monotonic() < deadline:
        warmup_start.record()
        c = torch.matmul(a, b)
        warmup_end.record()
        torch.cuda.synchronize()
        total_matmul_seconds += warmup_start.elapsed_time(warmup_end) / 1000.0
        edge = float((c[0, 0] + c[-1, -1]).float().cpu())
        if not math.isfinite(edge):
            raise RuntimeError("non-finite matmul output")
        del c
        iterations += 1
        if iterations % 6 == 0:
            warmup_start.record()
            conv = torch.nn.functional.conv2d(conv_x, conv_w, padding=1)
            warmup_end.record()
            torch.cuda.synchronize()
            total_conv_seconds += warmup_start.elapsed_time(warmup_end) / 1000.0
            if not bool(torch.isfinite(conv).all()):
                raise RuntimeError("non-finite convolution output")
            convolution_iterations += 1
            del conv
        if iterations % 100 == 0:
            verify_reference()
        if iterations % 5000 == 0:
            scratch = torch.empty(
                2 * 1024**3, dtype=torch.uint8, device="cuda"
            )
            scratch.fill_(iterations % 251)
            if int(scratch[-1].item()) != iterations % 251:
                raise RuntimeError("periodic scratch VRAM mismatch")
            del scratch

    del a, b, conv_x, conv_w
    torch.cuda.empty_cache()
    verify_reference()
    second_fill = large_vram_round_trip(137)
    elapsed = time.monotonic() - compute_started
    matmul_tflops = (
        2.0 * (matmul_size**3) * iterations
        / max(total_matmul_seconds, 1e-9)
        / 1e12
    )
    result = {
        "ok": True,
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "device_count": torch.cuda.device_count(),
        "device_name": props.name,
        "vram_total_bytes": total_bytes,
        "first_vram_round_trip_bytes": first_fill,
        "second_vram_round_trip_bytes": second_fill,
        "iterations": iterations,
        "convolution_iterations": convolution_iterations,
        "duration_seconds": round(elapsed, 3),
        "matmul_tflops_measured": round(matmul_tflops, 3),
        "matmul_seconds_total": round(total_matmul_seconds, 6),
        "conv_seconds_total": round(total_conv_seconds, 6),
        "peak_allocated_bytes": int(torch.cuda.max_memory_allocated(0)),
        "peak_reserved_bytes": int(torch.cuda.max_memory_reserved(0)),
        "reference_checks_passed": True,
        "total_wall_seconds": round(time.monotonic() - started, 3),
    }
except BaseException as error:
    result = {
        "ok": False,
        "error_type": type(error).__name__,
        "error": str(error),
    }
print("CORESOME_CANARY_RESULT=" + json.dumps(result, sort_keys=True), flush=True)
raise SystemExit(0 if result["ok"] else 1)
'''


def run(
    command: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: float = 60,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"{' '.join(command[:5])} failed ({result.returncode}): "
            + result.stderr[-1000:]
        )
    return result


def parse_float(value: str) -> float | None:
    try:
        return float(value.strip())
    except (TypeError, ValueError):
        return None


def miner_containers() -> dict[str, str]:
    output = run(MINERS_QUERY, timeout=30).stdout
    values: dict[str, str] = {}
    for line in output.splitlines():
        name, separator, container_id = line.partition("|")
        if separator and name.startswith("coresome-pearl-"):
            values[name] = container_id
    return values


def gpu_rows() -> dict[str, dict[str, Any]]:
    output = run(
        [
            "nvidia-smi",
            f"--query-gpu={GPU_QUERY}",
            "--format=csv,noheader,nounits",
        ],
        timeout=30,
    ).stdout
    values: dict[str, dict[str, Any]] = {}
    for line in output.splitlines():
        parts = [item.strip() for item in line.split(",")]
        if len(parts) != 10:
            continue
        values[parts[0]] = {
            "name": parts[1],
            "pci_bus_id": parts[2],
            "driver_version": parts[3],
            "vram_total_mb": parts[4],
            "vram_used_mb": parts[5],
            "temperature_c": parse_float(parts[6]),
            "power_draw_w": parse_float(parts[7]),
            "power_limit_w": parse_float(parts[8]),
            "performance_state": parts[9],
        }
    return values


def parse_remapped_rows(gpu_uuid: str) -> dict[str, Any]:
    output = run(["nvidia-smi", "-q", "-i", gpu_uuid], timeout=30).stdout
    in_section = False
    values: dict[str, Any] = {}
    for line in output.splitlines():
        if line.strip() == "Remapped Rows":
            in_section = True
            continue
        if in_section and line and not line.startswith("        "):
            break
        if not in_section or ":" not in line:
            continue
        key, raw_value = line.split(":", 1)
        key = key.strip()
        value = raw_value.strip()
        if key in {
            "Correctable Error",
            "Inactive Correctable Error",
            "Uncorrectable Error",
            "Inactive Uncorrectable Error",
        }:
            values[key] = int(value)
        elif key in {"Pending", "Remapping Failure Occurred"}:
            values[key] = value
    return values


def xid_count(pci_bus_id: str) -> tuple[int, int]:
    output = run(["dmesg", "--color=never"], timeout=30, check=False).stdout
    all_xids = [line for line in output.splitlines() if "NVRM: Xid" in line]
    bdf = ":".join(pci_bus_id.lower().split(".", 1)[0].split(":")[-2:])
    target = [line for line in all_xids if bdf in line.lower()]
    return len(all_xids), len(target)


def compute_processes(gpu_uuid: str) -> list[dict[str, Any]]:
    output = run(
        [
            "nvidia-smi",
            "--query-compute-apps=pid,process_name,gpu_uuid,used_memory",
            "--format=csv,noheader,nounits",
        ],
        timeout=30,
    ).stdout
    processes = []
    for line in output.splitlines():
        parts = [item.strip() for item in line.split(",")]
        if len(parts) == 4 and parts[2] == gpu_uuid:
            processes.append(
                {
                    "pid": int(parts[0]),
                    "name": parts[1],
                    "used_memory_mb": float(parts[3]),
                }
            )
    return processes


def wait_for(predicate, *, timeout: float, label: str):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(1.0)
    raise RuntimeError(f"timed out waiting for {label}; last={last}")


def image_reference(value: str) -> str:
    if not re.match(
        r"^[A-Za-z0-9][A-Za-z0-9._:/-]+@sha256:[0-9a-f]{64}$", value
    ):
        raise ValueError("diagnostic image must use an immutable sha256 digest")
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu-uuid", required=True)
    parser.add_argument("--ubuntu-image", required=True)
    parser.add_argument("--stress-image", required=True)
    parser.add_argument("--duration-seconds", type=int, default=600)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the physical GPU host")
    if args.duration_seconds < 60 or args.duration_seconds > 3600:
        raise SystemExit("duration must be between 60 and 3600 seconds")
    ubuntu_image = image_reference(args.ubuntu_image)
    stress_image = image_reference(args.stress_image)

    gpu_uuid = args.gpu_uuid
    short = gpu_uuid.removeprefix("GPU-")[:8]
    target_miner = f"coresome-pearl-{short}"
    unit = f"coresome-miner@{gpu_uuid}.service"
    container_name = f"phase3c-canary-{short}"
    baseline_miners = miner_containers()
    baseline_gpus = gpu_rows()
    if gpu_uuid not in baseline_gpus:
        raise SystemExit("target GPU is not visible on this host")
    baseline_remapped = parse_remapped_rows(gpu_uuid)
    baseline_all_xids, baseline_gpu_xids = xid_count(
        str(baseline_gpus[gpu_uuid]["pci_bus_id"])
    )
    baseline_processes = compute_processes(gpu_uuid)
    was_mining = target_miner in baseline_miners
    unaffected_baseline = {
        name: container_id
        for name, container_id in baseline_miners.items()
        if name != target_miner
    }
    evidence: dict[str, Any] = {
        "gpu_uuid": gpu_uuid,
        "started_at": int(time.time()),
        "duration_seconds": args.duration_seconds,
        "baseline": {
            "gpu": baseline_gpus[gpu_uuid],
            "remapped_rows": baseline_remapped,
            "all_xid_events": baseline_all_xids,
            "gpu_xid_events": baseline_gpu_xids,
            "compute_processes": baseline_processes,
            "was_mining": was_mining,
            "mining_containers": baseline_miners,
        },
        "passed": False,
    }
    failure: BaseException | None = None
    try:
        if not was_mining and baseline_processes:
            raise RuntimeError(
                "target GPU has compute processes outside the expected miner"
            )
        if was_mining:
            run(["systemctl", "stop", unit], timeout=120)
            wait_for(
                lambda: target_miner not in miner_containers(),
                timeout=120,
                label="target mining container shutdown",
            )
        wait_for(
            lambda: not compute_processes(gpu_uuid),
            timeout=120,
            label="target GPU idle",
        )
        unchanged_during_stop = miner_containers()
        if {
            name: container_id
            for name, container_id in unchanged_during_stop.items()
            if name != target_miner
        } != unaffected_baseline:
            raise RuntimeError("unrelated mining containers changed during target stop")

        isolation = run(
            [
                "docker",
                "run",
                "--rm",
                "--pull=never",
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp:rw,nosuid,nodev,size=256m",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--pids-limit",
                "128",
                "--device",
                f"nvidia.com/gpu={gpu_uuid}",
                ubuntu_image,
                "nvidia-smi",
                "-L",
            ],
            timeout=90,
        ).stdout
        visible = re.findall(
            r"UUID: (GPU-[0-9a-f-]+)", isolation, flags=re.IGNORECASE
        )
        evidence["isolation"] = {"visible_gpu_uuids": visible}
        if visible != [gpu_uuid]:
            raise RuntimeError(f"exact GPU visibility failed: {visible}")

        run(["docker", "rm", "-f", container_name], timeout=60, check=False)
        environment = {
            **os.environ,
            "CORESOME_CANARY_DURATION": str(args.duration_seconds),
        }
        run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                container_name,
                "--pull=never",
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp:rw,nosuid,nodev,size=1g",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--pids-limit",
                "512",
                "--cpus",
                "16",
                "--memory",
                "48g",
                "--shm-size",
                "1g",
                "--device",
                f"nvidia.com/gpu={gpu_uuid}",
                "-e",
                f"CORESOME_CANARY_DURATION={args.duration_seconds}",
                stress_image,
                "python3",
                "-c",
                STRESS_PROGRAM,
            ],
            env=environment,
            timeout=90,
        )
        samples: list[dict[str, Any]] = []
        started = time.monotonic()
        timeout = args.duration_seconds + 420
        while True:
            inspected = run(
                ["docker", "inspect", "--format", "{{json .State}}", container_name],
                timeout=30,
            ).stdout.strip()
            state = json.loads(inspected)
            now_gpu = gpu_rows()[gpu_uuid]
            samples.append(
                {
                    "elapsed_s": round(time.monotonic() - started, 1),
                    "temperature_c": now_gpu["temperature_c"],
                    "power_draw_w": now_gpu["power_draw_w"],
                    "vram_used_mb": now_gpu["vram_used_mb"],
                }
            )
            elapsed = samples[-1]["elapsed_s"]
            if len(samples) == 1 or len(samples) % 6 == 0:
                print(
                    json.dumps(
                        {
                            "canary": "running",
                            "elapsed_s": elapsed,
                            "temperature_c": now_gpu["temperature_c"],
                            "power_draw_w": now_gpu["power_draw_w"],
                            "vram_used_mb": now_gpu["vram_used_mb"],
                        },
                        sort_keys=True,
                    ),
                    flush=True,
                )
            if not state.get("Running"):
                exit_code = int(state.get("ExitCode") or 0)
                break
            if time.monotonic() - started > timeout:
                run(["docker", "stop", "-t", "30", container_name], timeout=60, check=False)
                raise RuntimeError("CUDA stability workload timed out")
            time.sleep(5)
        logs = run(["docker", "logs", container_name], timeout=30, check=False)
        combined_logs = logs.stdout + "\n" + logs.stderr
        markers = [
            line.split("CORESOME_CANARY_RESULT=", 1)[1]
            for line in combined_logs.splitlines()
            if "CORESOME_CANARY_RESULT=" in line
        ]
        if not markers:
            raise RuntimeError(
                f"stress container emitted no result (exit={exit_code}): "
                + combined_logs[-1000:]
            )
        stress_result = json.loads(markers[-1])
        evidence["stress"] = stress_result
        evidence["samples"] = samples
        if exit_code != 0 or not stress_result.get("ok"):
            raise RuntimeError(f"stress workload failed: {stress_result}")
        run(["docker", "rm", "-f", container_name], timeout=60, check=False)
    except BaseException as error:
        failure = error
        evidence["error"] = f"{type(error).__name__}: {error}"
    finally:
        run(["docker", "rm", "-f", container_name], timeout=60, check=False)
        if was_mining:
            run(["systemctl", "start", unit], timeout=120, check=False)
            try:
                wait_for(
                    lambda: run(
                        ["systemctl", "is-active", unit], timeout=30, check=False
                    ).stdout.strip()
                    == "active",
                    timeout=120,
                    label="target miner unit recovery",
                )
                wait_for(
                    lambda: target_miner in miner_containers(),
                    timeout=120,
                    label="target mining container recovery",
                )
            except RuntimeError as recovery_error:
                evidence["recovery_error"] = str(recovery_error)
                if failure is None:
                    failure = recovery_error
        time.sleep(2)
        after_miners = miner_containers()
        after_gpus = gpu_rows()
        after_remapped = parse_remapped_rows(gpu_uuid)
        after_all_xids, after_gpu_xids = xid_count(
            str(baseline_gpus[gpu_uuid]["pci_bus_id"])
        )
        unaffected_after = {
            name: container_id
            for name, container_id in after_miners.items()
            if name != target_miner
        }
        power_limits_unchanged = all(
            after_gpus.get(uuid, {}).get("power_limit_w")
            == baseline_gpus[uuid].get("power_limit_w")
            for uuid in baseline_gpus
        )
        evidence["after"] = {
            "gpu": after_gpus.get(gpu_uuid),
            "remapped_rows": after_remapped,
            "all_xid_events": after_all_xids,
            "gpu_xid_events": after_gpu_xids,
            "unaffected_mining_containers_unchanged": (
                unaffected_after == unaffected_baseline
            ),
            "power_limits_unchanged": power_limits_unchanged,
            "target_miner_running": target_miner in after_miners,
        }
        if failure is None:
            if after_all_xids > baseline_all_xids or after_gpu_xids > baseline_gpu_xids:
                failure = RuntimeError("new NVIDIA Xid event detected")
            elif after_remapped != baseline_remapped:
                failure = RuntimeError(
                    f"Remapped Rows changed: {baseline_remapped} -> {after_remapped}"
                )
            elif unaffected_after != unaffected_baseline:
                failure = RuntimeError("unrelated mining containers changed")
            elif not power_limits_unchanged:
                failure = RuntimeError("a GPU power limit changed")
            elif was_mining and target_miner not in after_miners:
                failure = RuntimeError("target mining container did not recover")
        evidence["finished_at"] = int(time.time())
        evidence["passed"] = failure is None
        if failure is not None:
            evidence["error"] = f"{type(failure).__name__}: {failure}"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(evidence, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            os.chmod(args.output, 0o600)
    print(json.dumps(evidence, sort_keys=True))
    return 0 if evidence["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
