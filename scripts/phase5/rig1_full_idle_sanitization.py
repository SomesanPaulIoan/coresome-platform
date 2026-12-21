#!/usr/bin/env python3
"""Owner-approved full-rig-idle GPU qualification for Rig 1 only.

The default mode is a read-only preflight. Mutating maintenance requires both
--execute and an explicit approval reference. The script refuses to run on any
other host, refuses an incomplete/unknown GPU set, never uses a broad reset,
never reboots, never unloads the NVIDIA driver, and never touches Rig 2/3/4.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import time
from typing import Any


EXPECTED_HOSTNAME = "paul-ioan-somesan-rig-ai-1"
EXPECTED_KERNEL = "6.8.0-155-generic"
EXPECTED_DRIVER = "580.178.04"
EXPECTED_POWER_LIMIT_W = 320.0
EXPECTED_IMAGE_ID = "sha256:4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd"
RESET_CLIENT_QUIESCENCE_SECONDS = 30.0
MINERS = "/usr/local/sbin/coresome-gpu-miner"

# Owner-plan order: non-primary devices first, boot/primary GPU last.
TARGETS = (
    {"uuid": "GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "3dd0c76b"},
    {"uuid": "GPU-c4883078-f9cb-def5-46a3-559bfc229111", "model": "NVIDIA GeForce RTX 4080", "label": "c4883078"},
    {"uuid": "GPU-efdf3787-4161-781d-77eb-2a325347a6bd", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "efdf3787"},
    {"uuid": "GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "e2a3a153"},
)


def run(args: list[str], *, timeout: int = 180) -> dict[str, Any]:
    started = time.monotonic()
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
        "duration_s": round(time.monotonic() - started, 3),
    }


def service_active(unit: str) -> str:
    return run(["systemctl", "is-active", unit], timeout=20)["stdout"] or "inactive"


def service_enabled(unit: str) -> str:
    return run(["systemctl", "is-enabled", unit], timeout=20)["stdout"] or "disabled"


def gpu_state() -> dict[str, Any]:
    query = (
        "uuid,name,index,driver_version,temperature.gpu,power.draw,power.limit,"
        "memory.total,memory.used,pstate,pcie.link.gen.current,pcie.link.width.current,"
        "utilization.gpu"
    )
    result = run(["nvidia-smi", "--query-gpu=" + query, "--format=csv,noheader,nounits"], timeout=30)
    rows: list[dict[str, Any]] = []
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 13:
            continue
        rows.append(
            {
                "uuid": parts[0],
                "name": parts[1],
                "index": parts[2],
                "driver_version": parts[3],
                "temperature_c": parts[4],
                "power_draw_w": parts[5],
                "power_limit_w": parts[6],
                "vram_total_mib": parts[7],
                "vram_used_mib": parts[8],
                "pstate": parts[9],
                "pcie_gen": parts[10],
                "pcie_width": parts[11],
                "utilization_pct": parts[12],
            }
        )
    return {"returncode": result["returncode"], "gpus": rows, "stderr": result["stderr"]}


def visible_uuids() -> set[str]:
    return {row["uuid"] for row in gpu_state()["gpus"]}


def compute_processes() -> list[dict[str, str]]:
    result = run(
        [
            "nvidia-smi",
            "--query-compute-apps=pid,process_name,gpu_uuid,used_memory",
            "--format=csv,noheader,nounits",
        ],
        timeout=30,
    )
    rows = []
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",")]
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


def kernel_xid_count() -> int:
    result = run(["journalctl", "-k", "--no-pager", "-o", "cat"], timeout=30)
    return sum(1 for line in result["stdout"].splitlines() if "NVRM: Xid" in line)


def health_detail(uuid: str) -> dict[str, Any]:
    result = run(["nvidia-smi", "-q", "-i", uuid], timeout=30)
    lines = []
    for line in result["stdout"].splitlines():
        if any(
            token in line
            for token in (
                "Remapped",
                "ECC",
                "Correctable",
                "Uncorrectable",
                "Retired",
                "Xid",
                "GPU Current Temp",
                "Power Draw",
                "Power Limit",
            )
        ):
            lines.append(line.strip())
    return {
        "returncode": result["returncode"],
        "relevant_lines": lines[:80],
        "stderr": result["stderr"],
    }


def all_containers() -> list[dict[str, str]]:
    result = run(
        ["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}"],
        timeout=30,
    )
    rows = []
    for line in result["stdout"].splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append({"id": parts[0], "name": parts[1], "image": parts[2]})
    return rows


def pearl_containers() -> dict[str, dict[str, str]]:
    rows = all_containers()
    return {
        row["name"]: row
        for row in rows
        if row["name"].startswith("coresome-pearl-")
    }


def miner_unit(target: dict[str, str]) -> str:
    return f"coresome-miner@{target['uuid']}.service"


def expected_pearl_names() -> set[str]:
    return {f"coresome-pearl-{target['label']}" for target in TARGETS}


def device_holders() -> dict[str, Any]:
    nodes = [f"/dev/nvidia{i}" for i in range(len(TARGETS))]
    path_nodes = [node for node in nodes if Path(node).exists()]
    result = run(["fuser", "/dev/nvidiactl", *path_nodes], timeout=30)
    return {
        "returncode": result["returncode"],
        "stdout": result["stdout"],
        "stderr": result["stderr"],
        "nodes": ["/dev/nvidiactl", *path_nodes],
    }


def nvidia_smi_processes() -> dict[str, Any]:
    result = run(["pgrep", "-a", "-x", "nvidia-smi"], timeout=10)
    if result["returncode"] not in (0, 1):
        raise RuntimeError("Unable to inspect nvidia-smi processes: " + json.dumps(result, sort_keys=True))
    return {
        "returncode": result["returncode"],
        "processes": result["stdout"].splitlines(),
        "stderr": result["stderr"],
    }


def stop_monitor() -> dict[str, Any]:
    before = {
        "timer": service_active("coresome-gpu-monitor.timer"),
        "service": service_active("coresome-gpu-monitor.service"),
    }
    # Stop both units unconditionally. A timer-triggered oneshot can race a
    # status snapshot and begin just after the timer has been stopped.
    actions = {
        "stop_timer": run(["systemctl", "stop", "coresome-gpu-monitor.timer"], timeout=30),
        "stop_service": run(["systemctl", "stop", "coresome-gpu-monitor.service"], timeout=30),
    }
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if (
            service_active("coresome-gpu-monitor.timer") != "active"
            and service_active("coresome-gpu-monitor.service") != "active"
        ):
            break
        time.sleep(0.5)
    after = {
        "timer": service_active("coresome-gpu-monitor.timer"),
        "service": service_active("coresome-gpu-monitor.service"),
    }
    if after["timer"] == "active" or after["service"] == "active":
        raise RuntimeError(f"Rig 1 GPU monitor did not stop: {after}")
    return {"before": before, "actions": actions, "after": after}


def stop_agent() -> dict[str, Any]:
    unit = "coresome-agent.service"
    before = {"active": service_active(unit), "enabled": service_enabled(unit)}
    action = run(["systemctl", "stop", unit], timeout=30)
    deadline = time.monotonic() + 30
    processes = nvidia_smi_processes()
    active = service_active(unit)
    while time.monotonic() < deadline:
        active = service_active(unit)
        processes = nvidia_smi_processes()
        if active != "active" and not processes["processes"]:
            return {
                "before": before,
                "action": action,
                "after": {"active": active, "nvidia_smi_processes": processes["processes"]},
            }
        time.sleep(0.5)
    raise RuntimeError(
        "Rig 1 host agent did not quiesce: "
        + json.dumps({"active": active, "nvidia_smi_processes": processes}, sort_keys=True)
    )


def start_agent() -> dict[str, Any]:
    unit = "coresome-agent.service"
    action = run(["systemctl", "start", unit], timeout=30)
    deadline = time.monotonic() + 30
    active = service_active(unit)
    while time.monotonic() < deadline:
        active = service_active(unit)
        if active == "active":
            return {"action": action, "active": active, "enabled": service_enabled(unit)}
        time.sleep(0.5)
    raise RuntimeError(f"coresome-agent.service did not start (state={active})")


def stop_miners() -> dict[str, Any]:
    before = {}
    for target in TARGETS:
        unit = miner_unit(target)
        before[unit] = {
            "active": service_active(unit),
            "enabled": service_enabled(unit),
        }
    actions = {}
    for target in TARGETS:
        unit = miner_unit(target)
        actions[unit] = run(["systemctl", "stop", unit], timeout=120)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        pearl = pearl_containers()
        processes = compute_processes()
        units_stopped = all(
            service_active(miner_unit(target)) != "active" for target in TARGETS
        )
        if units_stopped and not pearl and not processes:
            break
        time.sleep(1)
    after = {
        "units": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
        "pearl_containers": pearl_containers(),
        "compute_processes": compute_processes(),
    }
    if any(value == "active" for value in after["units"].values()) or after["pearl_containers"] or after["compute_processes"]:
        raise RuntimeError("Rig 1 did not become fully idle after stopping miners")
    return {"before": before, "actions": actions, "after": after}


def stop_persistenced() -> dict[str, Any]:
    before = service_active("nvidia-persistenced.service")
    action = run(["systemctl", "stop", "nvidia-persistenced.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("nvidia-persistenced.service") != "active" and not Path("/run/nvidia-persistenced/socket").exists():
            break
        time.sleep(0.5)
    if service_active("nvidia-persistenced.service") == "active" or Path("/run/nvidia-persistenced/socket").exists():
        raise RuntimeError("nvidia-persistenced did not stop cleanly")
    # Wait briefly for any already-exited helper process to release its file
    # descriptors. A persistent holder or a fuser error fails closed.
    holders_wait_started = time.monotonic()
    holder_history: list[dict[str, Any]] = []
    holders = device_holders()
    while time.monotonic() - holders_wait_started < 10:
        holders = device_holders()
        holder_history.append(
            {
                "returncode": holders["returncode"],
                "stdout": holders["stdout"],
                "stderr": holders["stderr"],
            }
        )
        if holders["returncode"] == 1:
            return {
                "before": before,
                "action": action,
                "holders_clear_after_s": round(time.monotonic() - holders_wait_started, 3),
                "holder_history": holder_history[-20:],
                "holders": holders,
            }
        if holders["returncode"] != 0:
            raise RuntimeError(
                "Unable to verify GPU device-holder state: "
                + json.dumps(holders, sort_keys=True)
            )
        time.sleep(0.5)
    raise RuntimeError(
        "GPU host clients remain after stopping nvidia-persistenced: "
        + json.dumps(holders, sort_keys=True)
    )


def wait_for_clear_device_holders(
    required_clear_s: float,
    timeout_s: float,
) -> dict[str, Any]:
    """Require a continuous clear interval without opening any GPU device.

    fuser and pgrep inspect procfs only. Waiting prevents a just-exited CUDA or
    nvidia-smi client from racing the reset and proves that no periodic host
    client opens the devices during the quiescence interval.
    """
    started = time.monotonic()
    clear_since: float | None = None
    history: list[dict[str, Any]] = []
    while time.monotonic() - started < timeout_s:
        holders = device_holders()
        processes = nvidia_smi_processes()
        now = time.monotonic()
        entry = {
            "elapsed_s": round(now - started, 3),
            "holder_returncode": holders["returncode"],
            "holders": holders["stdout"],
            "holder_stderr": holders["stderr"],
            "nvidia_smi_processes": processes["processes"],
        }
        history.append(entry)
        if holders["returncode"] not in (0, 1):
            raise RuntimeError(
                "Unable to verify GPU device-holder state during quiescence: "
                + json.dumps(holders, sort_keys=True)
            )
        if holders["returncode"] == 1 and not processes["processes"]:
            if clear_since is None:
                clear_since = now
            if now - clear_since >= required_clear_s:
                return {
                    "required_clear_s": required_clear_s,
                    "timeout_s": timeout_s,
                    "observed_clear_s": round(now - clear_since, 3),
                    "total_wait_s": round(now - started, 3),
                    "history_tail": history[-30:],
                    "final_device_holders": holders,
                }
        else:
            clear_since = None
        time.sleep(0.5)
    raise RuntimeError(
        "GPU devices did not remain free of clients for the required reset quiescence interval: "
        + json.dumps(
            {
                "required_clear_s": required_clear_s,
                "timeout_s": timeout_s,
                "history_tail": history[-30:],
            },
            sort_keys=True,
        )
    )


def start_persistenced() -> dict[str, Any]:
    action = run(["systemctl", "start", "nvidia-persistenced.service"], timeout=30)
    deadline = time.monotonic() + 30
    active = ""
    while time.monotonic() < deadline:
        active = service_active("nvidia-persistenced.service")
        if active == "active" and Path("/run/nvidia-persistenced/socket").exists():
            return {"action": action, "active": active, "socket_present": True}
        time.sleep(0.5)
    raise RuntimeError(
        f"nvidia-persistenced did not become ready (state={active})"
    )


def marker_result(stdout: str) -> dict[str, Any] | None:
    for line in reversed(stdout.splitlines()):
        if line.startswith("QUALIFICATION_JSON="):
            return json.loads(line.split("=", 1)[1])
    return None


WRITER_CODE = r'''
import json, os, subprocess, torch
m1 = int(os.environ["CANARY_M1"]); m2 = int(os.environ["CANARY_M2"])
pairs_count = int(os.environ["CANARY_PAIRS"]); target = os.environ["TARGET_UUID"]
visible = [line.strip() for line in subprocess.check_output(["nvidia-smi", "-L"], text=True).splitlines() if line.strip()]
if len(visible) != 1 or target not in visible[0]:
    raise RuntimeError(f"exact GPU isolation failed: {visible!r} expected {target}")
if torch.cuda.device_count() != 1:
    raise RuntimeError(f"expected one CUDA device, found {torch.cuda.device_count()}")
pairs = torch.empty((pairs_count, 2), dtype=torch.int64, device="cuda")
pairs[:, 0].fill_(m1); pairs[:, 1].fill_(m2)
torch.cuda.synchronize()
if not (bool((pairs[:4096, 0] == m1).all()) and bool((pairs[-4096:, 1] == m2).all())):
    raise RuntimeError("synthetic writer verification failed")
print("QUALIFICATION_JSON=" + json.dumps({
    "ok": True, "device_count": torch.cuda.device_count(), "visible_gpus": visible,
    "allocated_bytes": pairs.numel() * pairs.element_size(),
}))
'''


SCANNER_CODE = r'''
import json, os, subprocess, torch
m1 = int(os.environ["CANARY_M1"]); m2 = int(os.environ["CANARY_M2"])
pairs_count = int(os.environ["CANARY_PAIRS"]); rounds = int(os.environ["CANARY_ROUNDS"])
target = os.environ["TARGET_UUID"]
visible = [line.strip() for line in subprocess.check_output(["nvidia-smi", "-L"], text=True).splitlines() if line.strip()]
if len(visible) != 1 or target not in visible[0]:
    raise RuntimeError(f"exact GPU isolation failed: {visible!r} expected {target}")
if torch.cuda.device_count() != 1:
    raise RuntimeError(f"expected one CUDA device, found {torch.cuda.device_count()}")
sequence_hits = 0; m1_hits = 0; m2_hits = 0; allocated = []
for _ in range(rounds):
    pairs = torch.empty((pairs_count, 2), dtype=torch.int64, device="cuda")
    allocated.append(pairs.numel() * pairs.element_size())
    for start in range(0, pairs_count, 8_000_000):
        chunk = pairs[start:start + 8_000_000]
        a = chunk[:, 0] == m1; b = chunk[:, 1] == m2
        sequence_hits += int((a & b).sum().item())
        m1_hits += int(a.sum().item()); m2_hits += int(b.sum().item())
    # The views retain the base storage until they are dropped. Release them
    # before the next round allocates the same 8 GiB test region.
    del a, b, chunk
    del pairs
    torch.cuda.empty_cache()
ones = torch.ones(1_048_576, dtype=torch.float32, device="cuda")
torch.cuda.synchronize()
cuda_ok = float(ones.sum().item()) == 1048576.0
print("QUALIFICATION_JSON=" + json.dumps({
    "ok": True, "device_count": torch.cuda.device_count(), "visible_gpus": visible,
    "allocated_bytes_per_round": allocated, "sequence_hits": sequence_hits,
    "marker1_hits": m1_hits, "marker2_hits": m2_hits, "post_cleanup_cuda_ok": cuda_ok,
}))
'''


def execute_container(
    image_id: str,
    uuid: str,
    name: str,
    uid: str,
    code: str,
    *,
    m1: int,
    m2: int,
    pairs: int,
    rounds: int | None = None,
) -> dict[str, Any]:
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=256m",
        "--device", f"nvidia.com/gpu={uuid}", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--security-opt", "apparmor=docker-default",
        "--memory", "2048m", "--memory-swap", "2048m", "--cpus", "2",
        "--pids-limit", "64", "--user", uid,
        "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp",
        "--env", f"TARGET_UUID={uuid}",
        "--env", f"CANARY_M1={m1}", "--env", f"CANARY_M2={m2}",
        "--env", f"CANARY_PAIRS={pairs}",
    ]
    if rounds is not None:
        command += ["--env", f"CANARY_ROUNDS={rounds}"]
    command += [image_id, "/usr/bin/python3", "-c", code]
    result = run(command, timeout=600)
    result["result"] = marker_result(result["stdout"])
    result["stderr_tail"] = result["stderr"][-1000:]
    return result


def preflight(image_id: str) -> dict[str, Any]:
    host = socket.gethostname()
    kernel = run(["uname", "-r"], timeout=10)["stdout"]
    state = gpu_state()
    expected_uuids = {target["uuid"] for target in TARGETS}
    observed_uuids = {row["uuid"] for row in state["gpus"]}
    if host != EXPECTED_HOSTNAME:
        raise RuntimeError(f"refusing to run on unexpected host {host!r}")
    if kernel != EXPECTED_KERNEL:
        raise RuntimeError(f"unexpected kernel {kernel!r}; expected {EXPECTED_KERNEL!r}")
    if observed_uuids != expected_uuids or len(state["gpus"]) != 4:
        raise RuntimeError(
            f"unexpected Rig 1 GPU set: observed={sorted(observed_uuids)} expected={sorted(expected_uuids)}"
        )
    if any(row["driver_version"] != EXPECTED_DRIVER for row in state["gpus"]):
        raise RuntimeError("unexpected NVIDIA driver version on Rig 1")
    if any(abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) > 0.01 for row in state["gpus"]):
        raise RuntimeError("Rig 1 power limits are not all 320 W")
    image = run(["docker", "image", "inspect", image_id, "--format", "{{.Id}}"], timeout=30)
    if image["returncode"] != 0 or image["stdout"] != image_id:
        raise RuntimeError(f"exact qualification image is unavailable: {image}")
    running = all_containers()
    expected_names = expected_pearl_names()
    names = {row["name"] for row in running}
    if names != expected_names or len(running) != 4:
        raise RuntimeError(
            f"Rig 1 must have exactly the four independent Pearl containers; found {sorted(names)}"
        )
    pearl = pearl_containers()
    if set(pearl) != expected_names:
        raise RuntimeError(f"unexpected Pearl container set: {sorted(pearl)}")
    apps = compute_processes()
    if len(apps) != 4 or {row["gpu_uuid"] for row in apps} != expected_uuids:
        raise RuntimeError(f"unexpected active Rig 1 compute processes: {apps}")
    services = {
        "miners": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
        "agent": service_active("coresome-agent.service"),
        "monitor_timer": service_active("coresome-gpu-monitor.timer"),
        "monitor_service": service_active("coresome-gpu-monitor.service"),
        "nvidia_persistenced": service_active("nvidia-persistenced.service"),
    }
    if any(value != "active" for value in services["miners"].values()):
        raise RuntimeError("not all four Rig 1 miner units are active")
    if services["agent"] != "active" or services["monitor_timer"] != "active" or services["nvidia_persistenced"] != "active":
        raise RuntimeError(f"required Rig 1 host services are not active: {services}")
    return {
        "hostname": host,
        "kernel": kernel,
        "driver_version": EXPECTED_DRIVER,
        "power_limit_w": EXPECTED_POWER_LIMIT_W,
        "gpu_state": state,
        "compute_processes": apps,
        "containers": running,
        "services": services,
        "kernel_xid_count": kernel_xid_count(),
        "health": {target["uuid"]: health_detail(target["uuid"]) for target in TARGETS},
        "image_id": image_id,
    }


def target_qualification(target: dict[str, str], image_id: str, marker_hash: str, m1: int, m2: int, pairs: int) -> dict[str, Any]:
    uuid = target["uuid"]
    label = target["label"]
    result: dict[str, Any] = {
        "gpu_uuid": uuid,
        "model": target["model"],
        "reset_order_position": next(i + 1 for i, item in enumerate(TARGETS) if item["uuid"] == uuid),
        "before": {
            "gpu_state": gpu_state(),
            "compute_processes": compute_processes(),
            "health": health_detail(uuid),
        },
        "checks": {},
        "synthetic_test_uids": {
            "writer": "65534:65534",
            "post_reset_scan": "65532:65532",
            "second_fresh_uid_scan": "65531:65531",
        },
    }
    result["synthetic_marker_sha256"] = marker_hash
    try:
        # Do not launch any CUDA workload before reset. Earlier attempts with
        # a synthetic pre-reset scan produced the driver's "in use by another
        # client" refusal even after all processes had exited. The reset path
        # therefore runs first, while the host has no application clients.
        result["host_clients_before_reset"] = {"persistenced": service_active("nvidia-persistenced.service")}
        result["stop_persistenced"] = stop_persistenced()
        result["reset_client_quiescence"] = wait_for_clear_device_holders(
            RESET_CLIENT_QUIESCENCE_SECONDS,
            RESET_CLIENT_QUIESCENCE_SECONDS + 25.0,
        )
        reset = run(["nvidia-smi", "--gpu-reset", "-i", uuid], timeout=120)
        result["reset"] = reset
        result["restart_persistenced"] = start_persistenced()
        time.sleep(2)
        result["after_reset"] = {
            "gpu_state": gpu_state(),
            "compute_processes": compute_processes(),
            "health": health_detail(uuid),
        }
        if reset["returncode"] != 0:
            result["checks"] = {"reset_succeeded": False}
            result["failed"] = True
            result["error"] = f"NVIDIA exact-UUID reset failed: {reset['stderr'][-400:]}"
            return result
        if len(result["after_reset"]["gpu_state"]["gpus"]) != len(TARGETS):
            raise RuntimeError(f"not all Rig 1 GPUs visible after reset of {uuid}")
        if result["after_reset"]["compute_processes"]:
            raise RuntimeError(
                f"unexpected compute processes remain after reset of {uuid}: "
                + json.dumps(result["after_reset"]["compute_processes"], sort_keys=True)
            )
        writer_name = f"coresome-qual-rig1-{label}-writer-{os.getpid()}"
        writer = execute_container(
            image_id, uuid, writer_name, "65534:65534", WRITER_CODE,
            m1=m1, m2=m2, pairs=pairs,
        )
        result["writer"] = writer
        if writer["returncode"] != 0 or not (writer["result"] or {}).get("ok"):
            raise RuntimeError(f"post-reset synthetic writer failed for {uuid}")
        result["compute_processes_after_writer"] = compute_processes()
        if any(row["gpu_uuid"] == uuid for row in result["compute_processes_after_writer"]):
            raise RuntimeError(f"writer CUDA context remained after container exit for {uuid}")
        post_scan = execute_container(
            image_id, uuid, f"coresome-qual-rig1-{label}-postscan-{os.getpid()}", "65532:65532", SCANNER_CODE,
            m1=m1, m2=m2, pairs=pairs, rounds=3,
        )
        result["post_reset_scan"] = post_scan
        result["second_fresh_uid_scan"] = execute_container(
            image_id, uuid, f"coresome-qual-rig1-{label}-freshuid-{os.getpid()}", "65531:65531", SCANNER_CODE,
            m1=m1, m2=m2, pairs=pairs, rounds=1,
        )
        result["checks"] = {
            "reset_succeeded": True,
            "all_four_gpus_visible": True,
            "writer_cuda_ok": bool((writer["result"] or {}).get("ok")),
            "post_reset_scan_returncode": post_scan["returncode"],
            "second_fresh_uid_scan_returncode": result["second_fresh_uid_scan"]["returncode"],
            "post_reset_cuda_ok": bool((post_scan["result"] or {}).get("post_cleanup_cuda_ok")),
            "post_reset_sequence_hits": int((post_scan["result"] or {}).get("sequence_hits", -1)),
            "post_reset_marker1_hits": int((post_scan["result"] or {}).get("marker1_hits", -1)),
            "post_reset_marker2_hits": int((post_scan["result"] or {}).get("marker2_hits", -1)),
            "second_fresh_uid_sequence_hits": int((result["second_fresh_uid_scan"]["result"] or {}).get("sequence_hits", -1)),
            "target_compute_processes_after_postscan": [
                row for row in compute_processes() if row["gpu_uuid"] == uuid
            ],
        }
        mechanical_ok = (
            result["checks"]["writer_cuda_ok"]
            and result["checks"]["post_reset_scan_returncode"] == 0
            and result["checks"]["second_fresh_uid_scan_returncode"] == 0
            and result["checks"]["post_reset_cuda_ok"]
            and result["checks"]["post_reset_sequence_hits"] == 0
            and result["checks"]["second_fresh_uid_sequence_hits"] == 0
            and not result["checks"]["target_compute_processes_after_postscan"]
        )
        result["passed_mechanical_checks"] = mechanical_ok
        result["mechanical_result"] = (
            "passed_accessible_memory_and_reset_checks_not_hardware_sanitization_certified"
            if mechanical_ok
            else "failed"
        )
        if not mechanical_ok:
            result["failed"] = True
            result["error"] = "post-reset synthetic isolation checks failed"
        return result
    except BaseException as error:
        result["failed"] = True
        result["error"] = f"{type(error).__name__}: {str(error)[:1200]}"
        result.setdefault("passed_mechanical_checks", False)
        return result
    finally:
        # Always restore the persistence daemon before another target or the
        # global mining restoration runs.
        if service_active("nvidia-persistenced.service") != "active":
            try:
                result["finally_restart_persistenced"] = start_persistenced()
            except BaseException as error:
                result["persistenced_restore_error"] = f"{type(error).__name__}: {str(error)[:800]}"


def restore_services_and_miners(
    monitor_before: dict[str, str],
    persistenced_before: str,
    agent_before: str,
) -> dict[str, Any]:
    actions: dict[str, Any] = {}
    if persistenced_before == "active" or service_active("nvidia-persistenced.service") != "active":
        try:
            actions["persistenced"] = start_persistenced()
        except Exception as error:
            actions["persistenced_error"] = f"{type(error).__name__}: {error}"
    visible = visible_uuids()
    restored: dict[str, Any] = {}
    for target in TARGETS:
        unit = miner_unit(target)
        if target["uuid"] not in visible:
            restored[unit] = {"skipped": "GPU not visible after maintenance"}
            continue
        if service_active(unit) != "active":
            restored[unit] = run(["systemctl", "start", unit], timeout=120)
        else:
            restored[unit] = {"already_active": True}
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        pearl = pearl_containers()
        apps = compute_processes()
        active = {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS}
        if (
            set(pearl) == expected_pearl_names()
            and {row["gpu_uuid"] for row in apps} == {target["uuid"] for target in TARGETS}
            and all(value == "active" for value in active.values())
        ):
            break
        time.sleep(1)
    if monitor_before.get("timer") == "active":
        actions["start_monitor_timer"] = run(["systemctl", "start", "coresome-gpu-monitor.timer"], timeout=30)
        actions["refresh_monitor_service"] = run(["systemctl", "start", "coresome-gpu-monitor.service"], timeout=30)
    elif monitor_before.get("service") == "active":
        actions["start_monitor_service"] = run(["systemctl", "start", "coresome-gpu-monitor.service"], timeout=30)
    if agent_before == "active" or service_active("coresome-agent.service") != "active":
        try:
            actions["agent"] = start_agent()
        except Exception as error:
            actions["agent_error"] = f"{type(error).__name__}: {error}"
    # Give the independent miners a short settle window so the final snapshot
    # records live temperature, power and utilization, not startup transients.
    time.sleep(15)
    return {
        "actions": actions,
        "miner_actions": restored,
        "after": {
            "pearl_containers": pearl_containers(),
            "miner_units": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
            "miner_enabled": {miner_unit(target): service_enabled(miner_unit(target)) for target in TARGETS},
            "compute_processes": compute_processes(),
            "gpu_state": gpu_state(),
            "agent": service_active("coresome-agent.service"),
            "agent_enabled": service_enabled("coresome-agent.service"),
            "monitor_timer": service_active("coresome-gpu-monitor.timer"),
            "monitor_service": service_active("coresome-gpu-monitor.service"),
            "nvidia_persistenced": service_active("nvidia-persistenced.service"),
            "kernel_xid_count": kernel_xid_count(),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approval-reference", default="")
    parser.add_argument("--image-id", default=EXPECTED_IMAGE_ID)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--marker-gib", type=int, default=8)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on Rig 1")
    if args.marker_gib < 1 or args.marker_gib > 10:
        raise SystemExit("marker-gib must be between 1 and 10")
    if args.execute and not args.approval_reference.strip():
        raise SystemExit("--execute requires --approval-reference")
    marker_bytes = args.marker_gib * 1024**3
    pairs = marker_bytes // 16
    m1 = secrets.randbits(62) + 1
    m2 = secrets.randbits(62) + 1
    marker_hash = hashlib.sha256(struct.pack("<qq", m1, m2)).hexdigest()
    evidence: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host_name": EXPECTED_HOSTNAME,
        "scope": "Rig 1 only; four exact-UUID GPUs; full-rig-idle approved maintenance",
        "approval_reference": args.approval_reference,
        "execution_mode": "EXECUTE" if args.execute else "DRY_RUN",
        "image_id": args.image_id,
        "marker_bytes": marker_bytes,
        "synthetic_marker_sha256": marker_hash,
        "reset_client_quiescence_required_s": RESET_CLIENT_QUIESCENCE_SECONDS,
        "reset_order": [target["uuid"] for target in TARGETS],
        "hardware_sanitization_proven": False,
        "qualification_classification": "qualified_unsanitized",
        "limitations": [
            "NVIDIA exact-UUID reset and synthetic accessible-memory scans do not prove inaccessible or reserved VRAM sanitization.",
            "A successful reset is not an unconditional hardware sanitization certificate.",
            "No host reboot, driver unload, PCIe bus reset, sysfs reset or BIOS change is performed.",
            "Rig 2, Rig 3 and Rig 4 are explicitly outside this script's scope.",
        ],
        "results": [],
    }
    monitor_before: dict[str, str] = {}
    agent_before = "inactive"
    persistenced_before = "inactive"
    maintenance_started = False
    exit_code = 0
    try:
        evidence["preflight"] = preflight(args.image_id)
        if not args.execute:
            args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            print(json.dumps({"mode": "DRY_RUN", "host": EXPECTED_HOSTNAME, "gpus": len(TARGETS)}, sort_keys=True))
            return 0
        monitor_before = {
            "timer": evidence["preflight"]["services"]["monitor_timer"],
            "service": evidence["preflight"]["services"]["monitor_service"],
        }
        persistenced_before = evidence["preflight"]["services"]["nvidia_persistenced"]
        agent_before = evidence["preflight"]["services"]["agent"]
        maintenance_started = True
        evidence["monitor_stop"] = stop_monitor()
        evidence["agent_stop"] = stop_agent()
        evidence["miners_stop"] = stop_miners()
        evidence["pre_reset_all_gpus_idle"] = {
            "pearl_containers": pearl_containers(),
            "compute_processes": compute_processes(),
            "nvidia_smi_processes": nvidia_smi_processes(),
            "services": {
                "agent": service_active("coresome-agent.service"),
                "monitor_timer": service_active("coresome-gpu-monitor.timer"),
                "monitor_service": service_active("coresome-gpu-monitor.service"),
            },
        }
        if (
            evidence["pre_reset_all_gpus_idle"]["pearl_containers"]
            or evidence["pre_reset_all_gpus_idle"]["compute_processes"]
            or evidence["pre_reset_all_gpus_idle"]["nvidia_smi_processes"]["processes"]
            or evidence["pre_reset_all_gpus_idle"]["services"]["agent"] == "active"
        ):
            raise RuntimeError("Rig 1 not fully idle before first reset")
        for target in TARGETS:
            target_result = target_qualification(target, args.image_id, marker_hash, m1, m2, pairs)
            evidence["results"].append(target_result)
            if target_result.get("failed") or not target_result.get("passed_mechanical_checks"):
                evidence["sequence_stopped_at"] = target["uuid"]
                evidence["sequence_failure"] = str(target_result.get("error") or "target qualification failed")
                print(
                    json.dumps(
                        {
                            "target": target["uuid"],
                            "result": "failed",
                            "error": evidence["sequence_failure"],
                        }
                    ),
                    flush=True,
                )
                exit_code = 1
                break
            print(
                json.dumps(
                    {
                        "target": target["uuid"],
                        "result": target_result["mechanical_result"],
                    }
                ),
                flush=True,
            )
    except BaseException as error:
        evidence["fatal_error"] = f"{type(error).__name__}: {str(error)[:1200]}"
        exit_code = 1
    finally:
        try:
            if args.execute and maintenance_started:
                evidence["restore"] = restore_services_and_miners(
                    monitor_before, persistenced_before, agent_before
                )
                restore_after = evidence["restore"]["after"]
                restored_gpus = restore_after["gpu_state"]["gpus"]
                restored_processes = restore_after["compute_processes"]
                expected_uuids = {target["uuid"] for target in TARGETS}
                restore_checks = {
                    "four_miner_units_active": all(
                        value == "active" for value in restore_after["miner_units"].values()
                    ),
                    "four_miners_enabled": all(
                        value == "enabled" for value in restore_after["miner_enabled"].values()
                    ),
                    "four_independent_pearl_containers": len(restore_after["pearl_containers"]) == 4 and set(restore_after["pearl_containers"]) == expected_pearl_names(),
                    "four_gpu_compute_processes": len(restored_processes) == 4 and {row["gpu_uuid"] for row in restored_processes} == expected_uuids,
                    "all_four_gpus_visible": len(restored_gpus) == 4 and {row["uuid"] for row in restored_gpus} == expected_uuids,
                    "all_power_limits_320w": len(restored_gpus) == 4 and all(
                        abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) <= 0.01
                        for row in restored_gpus
                    ),
                    "temperature_readings_present": len(restored_gpus) == 4 and all(
                        str(row.get("temperature_c") or "").strip() not in {"", "[N/A]"}
                        for row in restored_gpus
                    ),
                    "monitor_timer_restored": restore_after["monitor_timer"] == "active",
                    "nvidia_persistenced_restored": restore_after["nvidia_persistenced"] == "active",
                    "coresome_agent_restored": restore_after["agent"] == "active",
                    "no_new_kernel_xid": restore_after["kernel_xid_count"] <= evidence["preflight"]["kernel_xid_count"],
                }
                evidence["restore"]["gpu_utilization_diagnostics"] = {
                    row["uuid"]: row.get("utilization_pct") for row in restored_gpus
                }
                evidence["restore"]["checks"] = restore_checks
                if not all(restore_checks.values()):
                    exit_code = 1
        except BaseException as error:
            evidence["restore_error"] = f"{type(error).__name__}: {str(error)[:1200]}"
            exit_code = 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(args.output, 0o600)
        print(json.dumps({"output": str(args.output), "exit_code": exit_code}, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
