#!/usr/bin/env python3
"""Controlled single-GPU NVIDIA default-FLR and accessible-memory canary.

Run on one rig as root during an owner-authorized maintenance operation. The
script stops and restores only the target GPU's independent miner, refuses any
bus reset/driver unload/host reboot, and never promotes hardware sanitization.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import struct
import subprocess
import time


MINER = "/usr/local/sbin/coresome-gpu-miner"


def run(args: list[str], *, timeout: int = 180) -> dict:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {
        "command": args[0],
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def pearl_containers() -> dict[str, str]:
    completed = subprocess.run(
        [
            "docker",
            "ps",
            "--filter",
            "name=coresome-pearl",
            "--format",
            "{{.ID}}|{{.Names}}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    result: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        container_id, name = line.split("|", 1)
        result[name] = container_id
    return result


def compute_processes() -> list[dict[str, str]]:
    completed = run(
        [
            "nvidia-smi",
            "--query-compute-apps=pid,process_name,gpu_uuid,used_memory",
            "--format=csv,noheader,nounits",
        ],
        timeout=20,
    )
    rows = []
    for line in completed["stdout"].splitlines():
        parts = [item.strip() for item in line.split(",")]
        if len(parts) == 4:
            rows.append(
                {
                    "pid": parts[0],
                    "process_name": parts[1],
                    "gpu_uuid": parts[2],
                    "used_memory_mib": parts[3],
                }
            )
    return rows


def gpu_state() -> dict:
    query = (
        "uuid,name,index,driver_version,temperature.gpu,power.draw,power.limit,"
        "pstate,memory.total,memory.used,pcie.link.gen.current,pcie.link.width.current"
    )
    completed = run(
        ["nvidia-smi", "--query-gpu=" + query, "--format=csv,noheader,nounits"],
        timeout=20,
    )
    rows = []
    for line in completed["stdout"].splitlines():
        parts = [item.strip() for item in line.split(",")]
        if len(parts) == 12:
            rows.append(
                {
                    "uuid": parts[0],
                    "name": parts[1],
                    "index": parts[2],
                    "driver_version": parts[3],
                    "temperature_c": parts[4],
                    "power_draw_w": parts[5],
                    "power_limit_w": parts[6],
                    "pstate": parts[7],
                    "vram_total_mib": parts[8],
                    "vram_used_mib": parts[9],
                    "pcie_gen": parts[10],
                    "pcie_width": parts[11],
                }
            )
    return {"returncode": completed["returncode"], "gpus": rows, "stderr": completed["stderr"]}


def kernel_xid_count() -> int:
    completed = subprocess.run(
        ["journalctl", "-k", "--no-pager", "-o", "cat"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    return sum(1 for line in completed.stdout.splitlines() if "NVRM: Xid" in line)


def marker_result(stdout: str) -> dict | None:
    for line in reversed(stdout.splitlines()):
        if line.startswith("QUALIFICATION_JSON="):
            return json.loads(line.split("=", 1)[1])
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu-uuid", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--marker-gib", type=int, default=8)
    parser.add_argument("--post-reset-rounds", type=int, default=3)
    parser.add_argument("--expected-power-limit-w", type=float, default=320.0)
    parser.add_argument(
        "--manage-host-clients",
        action="store_true",
        help=(
            "Temporarily pause the host GPU monitor timer and nvidia-persistenced "
            "so NVIDIA's per-GPU FLR can run; both are restored in finally"
        ),
    )
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the target rig")
    if not args.execute:
        raise SystemExit("controlled maintenance requires --execute")
    if args.marker_gib < 1 or args.marker_gib > 10:
        raise SystemExit("marker-gib must be between 1 and 10")
    marker_bytes = args.marker_gib * 1024**3
    if marker_bytes % 16:
        raise SystemExit("marker size must be divisible by 16 bytes")
    pairs_count = marker_bytes // 16
    uuid = args.gpu_uuid.strip()
    if not uuid.startswith("GPU-"):
        raise SystemExit("exact GPU UUID is required")
    image = run(
        ["docker", "image", "inspect", args.image_id, "--format", "{{.Id}}"],
        timeout=20,
    )
    if image["returncode"] != 0 or not image["stdout"].startswith("sha256:"):
        raise SystemExit("exact local qualification image is unavailable")
    image_id = image["stdout"]
    short = uuid.removeprefix("GPU-")[:8]
    canary_name = f"coresome-pearl-{short}"
    m1 = secrets.randbits(62) + 1
    m2 = secrets.randbits(62) + 1
    marker_hash = hashlib.sha256(struct.pack("<qq", m1, m2)).hexdigest()

    writer_code = r'''
import json, os, subprocess, torch
m1 = int(os.environ['CANARY_M1']); m2 = int(os.environ['CANARY_M2']); pairs_count = int(os.environ['CANARY_PAIRS'])
visible = [x for x in subprocess.check_output(['nvidia-smi','-L'], text=True).splitlines() if x.strip()]
pairs = torch.empty((pairs_count, 2), dtype=torch.int64, device='cuda')
pairs[:, 0].fill_(m1); pairs[:, 1].fill_(m2)
torch.cuda.synchronize()
assert bool((pairs[:4096, 0] == m1).all()) and bool((pairs[-4096:, 1] == m2).all())
print('QUALIFICATION_JSON=' + json.dumps({'ok': True, 'device_count': torch.cuda.device_count(), 'visible_gpus': visible, 'allocated_bytes': pairs.numel() * pairs.element_size()}))
'''
    scanner_code = r'''
import json, os, subprocess, torch
m1 = int(os.environ['CANARY_M1']); m2 = int(os.environ['CANARY_M2']); pairs_count = int(os.environ['CANARY_PAIRS']); rounds = int(os.environ['CANARY_ROUNDS'])
visible = [x for x in subprocess.check_output(['nvidia-smi','-L'], text=True).splitlines() if x.strip()]
sequence_hits = 0; m1_hits = 0; m2_hits = 0; allocated = []
for _ in range(rounds):
    pairs = torch.empty((pairs_count, 2), dtype=torch.int64, device='cuda')
    allocated.append(pairs.numel() * pairs.element_size())
    for start in range(0, pairs_count, 8_000_000):
        chunk = pairs[start:start+8_000_000]
        a = (chunk[:, 0] == m1); b = (chunk[:, 1] == m2)
        sequence_hits += int((a & b).sum().item())
        m1_hits += int(a.sum().item()); m2_hits += int(b.sum().item())
    del pairs; torch.cuda.empty_cache()
ones = torch.ones(1_048_576, dtype=torch.float32, device='cuda')
torch.cuda.synchronize()
cuda_ok = float(ones.sum().item()) == 1048576.0
print('QUALIFICATION_JSON=' + json.dumps({'ok': True, 'device_count': torch.cuda.device_count(), 'visible_gpus': visible, 'allocated_bytes_per_round': allocated, 'sequence_hits': sequence_hits, 'marker1_hits': m1_hits, 'marker2_hits': m2_hits, 'post_cleanup_cuda_ok': cuda_ok}))
'''

    def execute_container(name: str, uid: str, code: str, *, rounds: int | None = None) -> dict:
        command = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--name",
            name,
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,nodev,size=256m",
            "--device",
            f"nvidia.com/gpu={uuid}",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--security-opt",
            "apparmor=docker-default",
            "--memory",
            "2048m",
            "--memory-swap",
            "2048m",
            "--cpus",
            "2",
            "--pids-limit",
            "64",
            "--user",
            uid,
            "--env",
            "HOME=/tmp",
            "--env",
            "TMPDIR=/tmp",
            "--env",
            f"CANARY_M1={m1}",
            "--env",
            f"CANARY_M2={m2}",
            "--env",
            f"CANARY_PAIRS={pairs_count}",
        ]
        if rounds is not None:
            command += ["--env", f"CANARY_ROUNDS={rounds}"]
        command += [image_id, "/usr/bin/python3", "-c", code]
        return run(command, timeout=300)

    evidence: dict = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "gpu_uuid": uuid,
        "model": args.model,
        "procedure": "NVIDIA default Function Level Reset via nvidia-smi --gpu-reset -i <exact UUID>",
        "procedure_scope": "ONE_GPU_FLR_WITH_SYNTHETIC_ACCESSIBLE_MEMORY_TEST",
        "marker_bytes": marker_bytes,
        "synthetic_marker_sha256": marker_hash,
        "synthetic_marker_raw_recorded": False,
        "image_id": image_id,
        "host_reboot_performed": False,
        "driver_unload_performed": False,
        "pcie_bus_reset_performed": False,
        "qualification_classification": "qualified_unsanitized",
    }
    miner_stopped = False
    timer_paused = False
    monitor_service_paused = False
    persistenced_paused = False
    timer_was_active = False
    persistenced_was_active = False
    try:
        before = gpu_state()
        evidence["before"] = {
            "gpu_state": before,
            "pearl_containers": pearl_containers(),
            "target_compute_processes": [p for p in compute_processes() if p["gpu_uuid"] == uuid],
            "target_miner_unit": run(["systemctl", "is-active", f"coresome-miner@{uuid}.service"], timeout=20),
            "kernel_xid_count": kernel_xid_count(),
        }
        evidence["miner_stop"] = run([MINER, "stop", uuid])
        miner_stopped = True
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            containers = pearl_containers()
            processes = [p for p in compute_processes() if p["gpu_uuid"] == uuid]
            state = run(["systemctl", "is-active", f"coresome-miner@{uuid}.service"], timeout=20)["stdout"]
            if canary_name not in containers and not processes and state == "inactive":
                break
            time.sleep(1)
        target_state = next((g for g in before["gpus"] if g["uuid"] == uuid), None)
        device_index = str(target_state["index"]) if target_state else None
        client_probe = run(["fuser", "-v", f"/dev/nvidia{device_index}"], timeout=20) if device_index else {"stdout": "", "stderr": ""}
        evidence["stopped_state"] = {
            "pearl_containers": pearl_containers(),
            "target_compute_processes": [p for p in compute_processes() if p["gpu_uuid"] == uuid],
            "target_miner_unit": run(["systemctl", "is-active", f"coresome-miner@{uuid}.service"], timeout=20),
            "target_device_node": f"/dev/nvidia{device_index}" if device_index else None,
            "target_device_client_probe": client_probe,
        }
        if evidence["stopped_state"]["target_compute_processes"] or canary_name in evidence["stopped_state"]["pearl_containers"]:
            raise RuntimeError("canary miner did not stop cleanly")

        writer = execute_container(f"coresome-qual-writer-{short}", "65534:65534", writer_code)
        evidence["writer"] = {"returncode": writer["returncode"], "result": marker_result(writer["stdout"]), "stderr_tail": writer["stderr"][-400:]}
        if writer["returncode"] != 0 or not (evidence["writer"]["result"] or {}).get("ok"):
            raise RuntimeError("synthetic writer workload failed")
        time.sleep(1)
        remaining = [p for p in compute_processes() if p["gpu_uuid"] == uuid]
        evidence["contexts_after_writer"] = remaining
        if remaining:
            raise RuntimeError("writer CUDA process remained attached")

        pre_scan = execute_container(f"coresome-qual-prescan-{short}", "65533:65533", scanner_code, rounds=1)
        evidence["pre_reset_scan"] = {"returncode": pre_scan["returncode"], "result": marker_result(pre_scan["stdout"]), "stderr_tail": pre_scan["stderr"][-400:]}

        # Pause host clients only for the reset instruction. Containers have
        # already exited, and nvidia-persistenced is restored immediately after
        # the reset so Docker can recreate containers and the miner.
        if args.manage_host_clients:
            timer_state = run(["systemctl", "is-active", "coresome-gpu-monitor.timer"], timeout=20)
            persist_state = run(["systemctl", "is-active", "nvidia-persistenced.service"], timeout=20)
            timer_was_active = timer_state["stdout"] == "active"
            persistenced_was_active = persist_state["stdout"] == "active"
            evidence["host_clients_before"] = {
                "gpu_monitor_timer": timer_state,
                "nvidia_persistenced": persist_state,
            }
            if timer_was_active:
                evidence["pause_gpu_monitor"] = run(
                    ["systemctl", "stop", "coresome-gpu-monitor.timer"], timeout=30
                )
                timer_paused = True
            monitor_state = run(
                ["systemctl", "is-active", "coresome-gpu-monitor.service"], timeout=20
            )
            if monitor_state["stdout"] == "active":
                evidence["stop_active_gpu_monitor"] = run(
                    ["systemctl", "stop", "coresome-gpu-monitor.service"], timeout=30
                )
                monitor_service_paused = True
            if persistenced_was_active:
                evidence["pause_nvidia_persistenced"] = run(
                    ["systemctl", "stop", "nvidia-persistenced.service"], timeout=30
                )
                persistenced_paused = True
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                timer_now = run(["systemctl", "is-active", "coresome-gpu-monitor.timer"], timeout=20)["stdout"]
                monitor_now = run(["systemctl", "is-active", "coresome-gpu-monitor.service"], timeout=20)["stdout"]
                persist_now = run(["systemctl", "is-active", "nvidia-persistenced.service"], timeout=20)["stdout"]
                holders = run(
                    ["fuser", "/dev/nvidiactl", f"/dev/nvidia{device_index}"],
                    timeout=20,
                )
                if timer_now != "active" and monitor_now != "active" and persist_now != "active" and not holders["stdout"].strip():
                    break
                time.sleep(0.5)
            evidence["host_clients_during_reset"] = {
                "gpu_monitor_timer": run(["systemctl", "is-active", "coresome-gpu-monitor.timer"], timeout=20),
                "gpu_monitor_service": run(["systemctl", "is-active", "coresome-gpu-monitor.service"], timeout=20),
                "nvidia_persistenced": run(["systemctl", "is-active", "nvidia-persistenced.service"], timeout=20),
                "target_device_holders": run(
                    ["fuser", "/dev/nvidiactl", f"/dev/nvidia{device_index}"],
                    timeout=20,
                ),
            }

        reset = run(["nvidia-smi", "--gpu-reset", "-i", uuid], timeout=120)
        evidence["reset"] = reset
        if persistenced_paused:
            evidence["restart_nvidia_persistenced_after_reset"] = run(
                ["systemctl", "start", "nvidia-persistenced.service"], timeout=30
            )
            persistenced_paused = False
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                service_state = run(
                    ["systemctl", "is-active", "nvidia-persistenced.service"], timeout=20
                )["stdout"]
                if service_state == "active" and Path("/run/nvidia-persistenced/socket").exists():
                    break
                time.sleep(0.5)
        time.sleep(2)
        evidence["after_reset"] = {
            "gpu_state": gpu_state(),
            "target_compute_processes": [p for p in compute_processes() if p["gpu_uuid"] == uuid],
        }
        if reset["returncode"] != 0:
            raise RuntimeError("NVIDIA default FLR returned non-zero")
        if len(evidence["after_reset"]["gpu_state"]["gpus"]) != len(before["gpus"]):
            raise RuntimeError("not all host GPUs remained visible after FLR")

        post_scan = execute_container(f"coresome-qual-postscan-{short}", "65532:65532", scanner_code, rounds=args.post_reset_rounds)
        evidence["post_reset_scan"] = {"returncode": post_scan["returncode"], "result": marker_result(post_scan["stdout"]), "stderr_tail": post_scan["stderr"][-400:]}
        if post_scan["returncode"] != 0 or not (evidence["post_reset_scan"]["result"] or {}).get("post_cleanup_cuda_ok"):
            raise RuntimeError("post-reset CUDA verification failed")
    except Exception as error:
        evidence["error"] = f"{type(error).__name__}: {str(error)[:400]}"
    finally:
        if miner_stopped:
            # Docker's NVIDIA runtime mounts the persistenced socket during
            # container creation. Restore it before starting the miner.
            if persistenced_paused:
                evidence["restart_nvidia_persistenced"] = run(
                    ["systemctl", "start", "nvidia-persistenced.service"], timeout=30
                )
            evidence["miner_restart"] = run([MINER, "start", uuid])
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                state = run(["systemctl", "is-active", f"coresome-miner@{uuid}.service"], timeout=20)["stdout"]
                containers = pearl_containers()
                processes = [p for p in compute_processes() if p["gpu_uuid"] == uuid]
                if state == "active" and canary_name in containers and processes:
                    break
                time.sleep(1)
            if timer_paused:
                evidence["restart_gpu_monitor"] = run(
                    ["systemctl", "start", "coresome-gpu-monitor.timer"], timeout=30
                )
            evidence["restored"] = {
                "gpu_state": gpu_state(),
                "pearl_containers": pearl_containers(),
                "target_compute_processes": [p for p in compute_processes() if p["gpu_uuid"] == uuid],
                "target_miner_unit": run(["systemctl", "is-active", f"coresome-miner@{uuid}.service"], timeout=20),
                "kernel_xid_count": kernel_xid_count(),
                "gpu_monitor_timer": run(["systemctl", "is-active", "coresome-gpu-monitor.timer"], timeout=20),
                "nvidia_persistenced": run(["systemctl", "is-active", "nvidia-persistenced.service"], timeout=20),
            }

    before_containers = evidence.get("before", {}).get("pearl_containers", {})
    restored_containers = evidence.get("restored", {}).get("pearl_containers", {})
    other_before = {name: cid for name, cid in before_containers.items() if name != canary_name}
    other_after = {name: cid for name, cid in restored_containers.items() if name != canary_name}
    post_result = evidence.get("post_reset_scan", {}).get("result") or {}
    restored_gpus = evidence.get("restored", {}).get("gpu_state", {}).get("gpus", [])
    evidence["checks"] = {
        "target_stopped_cleanly": canary_name not in evidence.get("stopped_state", {}).get("pearl_containers", {}) and not evidence.get("stopped_state", {}).get("target_compute_processes"),
        "processes_terminated": evidence.get("writer") is not None and not evidence.get("contexts_after_writer"),
        "other_miner_ids_preserved": other_before == other_after,
        "default_flr_succeeded": evidence.get("reset", {}).get("returncode") == 0,
        "all_gpus_visible_after_reset": len(evidence.get("after_reset", {}).get("gpu_state", {}).get("gpus", [])) == len(evidence.get("before", {}).get("gpu_state", {}).get("gpus", [])),
        "post_reset_cuda_ok": bool(post_result.get("post_cleanup_cuda_ok")),
        "post_reset_marker_sequence_hits": int(post_result.get("sequence_hits", -1)),
        "power_limits_preserved": all(abs(float(g["power_limit_w"]) - args.expected_power_limit_w) < 0.01 for g in restored_gpus),
        "target_miner_restored": evidence.get("restored", {}).get("target_miner_unit", {}).get("stdout") == "active" and bool(evidence.get("restored", {}).get("target_compute_processes")),
        "no_new_kernel_xid": evidence.get("restored", {}).get("kernel_xid_count", 999999) <= evidence.get("before", {}).get("kernel_xid_count", 0),
        "host_gpu_clients_restored": (
            not args.manage_host_clients
            or (
                (not timer_was_active or evidence.get("restored", {}).get("gpu_monitor_timer", {}).get("stdout") == "active")
                and (not persistenced_was_active or evidence.get("restored", {}).get("nvidia_persistenced", {}).get("stdout") == "active")
            )
        ),
    }
    evidence["passed_mechanical_checks"] = all(
        (value == 0 if key.endswith("_hits") else value is True)
        for key, value in evidence["checks"].items()
    )
    evidence["hardware_sanitization_proven"] = False
    evidence["limitations"] = [
        "NVIDIA default FLR resets hardware state but is not an NVIDIA-supported full physical VRAM sanitization certificate.",
        "The synthetic scan covers accessible CUDA allocations only; reserved and inaccessible memory is not inspected.",
        "Absence of the marker reduces observed residual-state risk but does not prove every physical VRAM cell was cleared.",
        "Scheduler classification remains qualified_unsanitized regardless of mechanical success.",
    ]
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0 if evidence["passed_mechanical_checks"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
