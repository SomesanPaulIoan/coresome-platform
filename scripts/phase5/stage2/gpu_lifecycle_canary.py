#!/usr/bin/env python3
"""Prepare/run an exact-UUID lifecycle reset canary while sibling Pearl miners run.

The default mode is a read-only preflight. Mutating execution requires explicit
approval and a confirmed maintenance fence. It assumes the Stage 2 persistent
headless configuration is active: nvidia and nvidia_uvm loaded, nvidia_drm and
nvidia_modeset absent, and a validated headless CDI specification.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import threading
import time
from typing import Any


EXPECTED_POWER_LIMIT_W = 320.0
RIG1_IMAGE_ID = "sha256:4e13bfe7565ab1b6190e16b5fe152071e4b96f86b2c5f6aba8e0fef6124bc0dd"
TYAN_IMAGE_ID = "sha256:5b5225f8f40838b253edf3bb50c0b7d04f8343da3e890ac135459a5846d04d8d"
MONITOR_STATE = Path("/var/lib/coresome/gpu-monitor/state.json")
CDI_PATH = Path("/var/run/cdi/nvidia.yaml")

FLEET: dict[str, dict[str, Any]] = {
    "paul-ioan-somesan-rig-ai-1": {
        "rig_id": "rig1", "gpu_count": 4, "image_id": RIG1_IMAGE_ID, "boot_vga_owner": "NVIDIA GPU-e2a3a153",
        "gpus": {
            "GPU-c4883078-f9cb-def5-46a3-559bfc229111": {"label": "c4883078", "bdf": "0000:17:00.0", "model": "RTX 4080", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd": {"label": "e2a3a153", "bdf": "0000:65:00.0", "model": "RTX 4080 SUPER", "shared_root": [], "shared_iommu": [], "blocked": "primary boot-VGA NVIDIA GPU; independent reset forbidden"},
            "GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae": {"label": "3dd0c76b", "bdf": "0000:b3:00.0", "model": "RTX 4080 SUPER", "shared_root": ["GPU-efdf3787-4161-781d-77eb-2a325347a6bd"], "shared_iommu": [], "blocked": None},
            "GPU-efdf3787-4161-781d-77eb-2a325347a6bd": {"label": "efdf3787", "bdf": "0000:b4:00.0", "model": "RTX 4080 SUPER", "shared_root": ["GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae"], "shared_iommu": [], "blocked": None},
        },
    },
    "paul-ioan-somesan-rig-ai-2": {
        "rig_id": "rig2", "gpu_count": 5, "image_id": RIG1_IMAGE_ID, "boot_vga_owner": "ASPEED AST2500 BMC",
        "gpus": {
            "GPU-1ec8e934-9f53-ad06-d20c-20b151963b46": {"label": "1ec8e934", "bdf": "0000:01:00.0", "model": "RTX 4090", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-4d894d9b-859c-f833-0513-6f42e8c491be": {"label": "4d894d9b", "bdf": "0000:81:00.0", "model": "RTX 4090", "shared_root": ["GPU-26bda789-6e57-3c63-21b5-e09b564a35ca"], "shared_iommu": [], "blocked": "two historical uncorrectable remapped rows; separate hardware-health decision required"},
            "GPU-26bda789-6e57-3c63-21b5-e09b564a35ca": {"label": "26bda789", "bdf": "0000:82:00.0", "model": "RTX 4090", "shared_root": ["GPU-4d894d9b-859c-f833-0513-6f42e8c491be"], "shared_iommu": [], "blocked": None},
            "GPU-06177836-e3bb-94f3-4a27-93c4de292fe6": {"label": "06177836", "bdf": "0000:c1:00.0", "model": "RTX 4090", "shared_root": ["GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311"], "shared_iommu": [], "blocked": None},
            "GPU-95d7455c-26bc-cbc8-90e6-0c6f79355311": {"label": "95d7455c", "bdf": "0000:c2:00.0", "model": "RTX 4090", "shared_root": ["GPU-06177836-e3bb-94f3-4a27-93c4de292fe6"], "shared_iommu": [], "blocked": None},
        },
    },
    "paul-ioan-somesan-rig-ai-3": {
        "rig_id": "rig3", "gpu_count": 6, "image_id": TYAN_IMAGE_ID, "boot_vga_owner": "ASPEED AST2500 BMC",
        "gpus": {
            "GPU-15f5fa6c-2058-17c3-89f8-dc2075380927": {"label": "15f5fa6c", "bdf": "0000:01:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d": {"label": "5c86d729", "bdf": "0000:41:00.0", "model": "RTX 5080", "shared_root": ["GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f", "GPU-8473b220-75da-33f4-79f5-a1c442d95226"], "shared_iommu": [], "blocked": None},
            "GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f": {"label": "281bcb28", "bdf": "0000:42:00.0", "model": "RTX 5080", "shared_root": ["GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d", "GPU-8473b220-75da-33f4-79f5-a1c442d95226"], "shared_iommu": ["GPU-8473b220-75da-33f4-79f5-a1c442d95226"], "blocked": "shares IOMMU reset group 32 with GPU-8473b220; separate hardware canary required"},
            "GPU-8473b220-75da-33f4-79f5-a1c442d95226": {"label": "8473b220", "bdf": "0000:43:00.0", "model": "RTX 5080", "shared_root": ["GPU-5c86d729-b623-7d02-7b9f-dd6e25035c7d", "GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f"], "shared_iommu": ["GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f"], "blocked": "shares IOMMU reset group 32 with GPU-281bcb28; separate hardware canary required"},
            "GPU-2804e3f2-bcc7-950c-3c56-103474b7ae03": {"label": "2804e3f2", "bdf": "0000:81:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-8939991c-0fdf-e964-83bb-0350e4382890": {"label": "8939991c", "bdf": "0000:c1:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
        },
    },
    "paul-ioan-somesan-rig-ai-4": {
        "rig_id": "rig4", "gpu_count": 5, "image_id": TYAN_IMAGE_ID, "boot_vga_owner": "ASPEED AST2500 BMC",
        "gpus": {
            "GPU-771d085f-6921-12e9-2f44-df31e78fdec8": {"label": "771d085f", "bdf": "0000:01:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-56ecb253-e236-149b-015c-315783c66531": {"label": "56ecb253", "bdf": "0000:41:00.0", "model": "RTX 5080", "shared_root": ["GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a"], "shared_iommu": [], "blocked": None},
            "GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a": {"label": "14adb696", "bdf": "0000:42:00.0", "model": "RTX 5080", "shared_root": ["GPU-56ecb253-e236-149b-015c-315783c66531"], "shared_iommu": [], "blocked": None},
            "GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c": {"label": "bb8fe53c", "bdf": "0000:81:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
            "GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7": {"label": "665ab39b", "bdf": "0000:c1:00.0", "model": "RTX 5080", "shared_root": [], "shared_iommu": [], "blocked": None},
        },
    },
}

CUDA_CHECK_CODE = r'''
import json, os, subprocess, torch
target = os.environ["TARGET_UUID"]
visible = [line.strip() for line in subprocess.check_output(["nvidia-smi", "-L"], text=True).splitlines() if line.strip()]
if len(visible) != 1 or target not in visible[0]:
    raise RuntimeError(f"exact GPU isolation failed: {visible!r}")
if torch.cuda.device_count() != 1:
    raise RuntimeError(f"expected one CUDA device, found {torch.cuda.device_count()}")
value = torch.ones(16_777_216, dtype=torch.float32, device="cuda")
value.add_(1)
torch.cuda.synchronize()
ok = float(value.sum().item()) == 33_554_432.0
print("LIFECYCLE_JSON=" + json.dumps({"ok": ok, "visible_gpus": visible, "device_count": torch.cuda.device_count()}))
'''


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run(args: list[str], timeout: int = 120) -> dict[str, Any]:
    started = time.monotonic()
    try:
        process = subprocess.run(
            args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False
        )
        return {
            "returncode": process.returncode,
            "stdout": process.stdout.strip(),
            "stderr": process.stderr.strip(),
            "duration_s": round(time.monotonic() - started, 3),
        }
    except subprocess.TimeoutExpired:
        return {"returncode": 124, "stdout": "", "stderr": f"timeout after {timeout}s", "duration_s": round(time.monotonic() - started, 3)}


def read_text(path: str | Path, limit: int = 500000) -> str:
    try:
        return Path(path).read_text(errors="replace")[:limit].strip()
    except Exception as error:
        return f"<error {type(error).__name__}: {error}>"


def service_active(unit: str) -> str:
    return run(["systemctl", "is-active", unit], timeout=20)["stdout"] or "inactive"


def loaded_modules() -> set[str]:
    return {
        line.split()[0]
        for line in read_text("/proc/modules").splitlines()
        if line.split()
    }


def gpu_state() -> dict[str, Any]:
    query = "index,uuid,pci.bus_id,name,power.limit,power.draw,temperature.gpu,utilization.gpu,persistence_mode"
    result = run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"], timeout=30)
    rows = []
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 9:
            continue
        rows.append({
            "index": int(parts[0]), "uuid": parts[1], "pci_bus_id": parts[2], "name": parts[3],
            "power_limit_w": parts[4], "power_draw_w": parts[5], "temperature_c": parts[6],
            "utilization_pct": parts[7], "persistence_mode": parts[8],
        })
    return {"returncode": result["returncode"], "gpus": rows, "stderr": result["stderr"]}


def compute_processes() -> list[dict[str, str]]:
    result = run(["nvidia-smi", "--query-compute-apps=pid,process_name,gpu_uuid,used_memory", "--format=csv,noheader,nounits"], timeout=30)
    rows = []
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) == 4:
            rows.append({"pid": parts[0], "process_name": parts[1], "gpu_uuid": parts[2], "used_memory_mib": parts[3]})
    return rows


def kernel_xid_count() -> int:
    result = run(["journalctl", "-k", "-b", "--no-pager", "-o", "cat"], timeout=30)
    return sum(1 for line in result["stdout"].splitlines() if "NVRM: Xid" in line)


def kernel_events_since(since: str) -> list[str]:
    result = run(["journalctl", "-k", "--since", since, "--no-pager", "-o", "short-iso", "--utc"], timeout=30)
    return [line for line in result["stdout"].splitlines() if re.search(r"NVRM|Xid|reset|nvidia", line, re.I)][-500:]


def docker_containers() -> list[dict[str, str]]:
    result = run(["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}"], timeout=30)
    rows = []
    for line in result["stdout"].splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append({"id": parts[0], "name": parts[1], "image": parts[2]})
    return rows


def container_runtime_state(name: str) -> dict[str, Any] | None:
    result = run(["docker", "inspect", "--format", "{{.Id}}|{{.State.Pid}}|{{.State.Running}}|{{.State.StartedAt}}", name], timeout=20)
    if result["returncode"] != 0:
        return None
    parts = result["stdout"].split("|", 3)
    if len(parts) != 4:
        return None
    return {"id": parts[0], "pid": int(parts[1]) if parts[1].isdigit() else None, "running": parts[2].lower() == "true", "started_at": parts[3]}


def systemd_restart_count(unit: str) -> int:
    value = run(["systemctl", "show", unit, "-p", "NRestarts", "--value"], timeout=20)["stdout"]
    return int(value) if value.isdigit() else -1


def monitor_state() -> dict[str, Any]:
    if not MONITOR_STATE.exists():
        return {}
    data = json.loads(read_text(MONITOR_STATE, 5000000))
    return {
        uuid: {
            "accepted": row.get("accepted"),
            "rejected": row.get("rejected"),
            "hashrate_hs": row.get("hashrate_hs"),
            "last_accepted_epoch": row.get("last_accepted_epoch"),
        }
        for uuid, row in (data.get("gpus") or {}).items()
    }


def nvidia_smi_processes() -> list[str]:
    result = run(["pgrep", "-a", "-x", "nvidia-smi"], timeout=10)
    if result["returncode"] not in (0, 1):
        raise RuntimeError("unable to inspect nvidia-smi processes")
    return result["stdout"].splitlines()


def target_device_holders(index: int) -> dict[str, Any]:
    node = f"/dev/nvidia{index}"
    fuser = run(["fuser", node], timeout=20) if Path(node).exists() else {"returncode": 1, "stdout": "", "stderr": ""}
    fds = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            for fd in (proc / "fd").iterdir():
                try:
                    if os.readlink(fd) == node:
                        fds.append({"pid": proc.name, "comm": read_text(proc / "comm", 200)})
                        break
                except OSError:
                    continue
        except OSError:
            continue
    return {"node": node, "fuser_returncode": fuser["returncode"], "fuser_stdout": fuser["stdout"].splitlines(), "proc_fd_holders": fds}


def parse_lifecycle_json(stdout: str) -> dict[str, Any] | None:
    for line in reversed(stdout.splitlines()):
        if line.startswith("LIFECYCLE_JSON="):
            return json.loads(line.split("=", 1)[1])
    return None


def parse_proc_stat(pid: int) -> dict[str, Any] | None:
    path = Path(f"/proc/{pid}/stat")
    try:
        raw = path.read_text()
    except OSError:
        return None
    end = raw.rfind(")")
    if end < 0:
        return None
    parts = raw[end + 2:].split()
    if len(parts) < 20:
        return None
    return {"state": parts[0], "utime": int(parts[11]), "stime": int(parts[12]), "starttime": int(parts[19])}


class SiblingProcessMonitor(threading.Thread):
    def __init__(self, siblings: dict[str, dict[str, Any]]) -> None:
        super().__init__(daemon=True)
        self.siblings = siblings
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.samples = {
            uuid: {"pid": info["pid"], "starttime": None, "checks": 0, "missing": 0, "starttime_changes": 0, "zombie": 0, "cpu_ticks_start": None, "cpu_ticks_last": None}
            for uuid, info in siblings.items()
        }

    def run(self) -> None:
        while not self.stop_event.is_set():
            for uuid, record in self.samples.items():
                stat = parse_proc_stat(record["pid"])
                with self.lock:
                    record["checks"] += 1
                    if stat is None:
                        record["missing"] += 1
                        continue
                    if record["starttime"] is None:
                        record["starttime"] = stat["starttime"]
                    elif stat["starttime"] != record["starttime"]:
                        record["starttime_changes"] += 1
                    if stat["state"] == "Z":
                        record["zombie"] += 1
                    ticks = stat["utime"] + stat["stime"]
                    if record["cpu_ticks_start"] is None:
                        record["cpu_ticks_start"] = ticks
                    record["cpu_ticks_last"] = ticks
            self.stop_event.wait(0.25)

    def stop(self) -> dict[str, Any]:
        self.stop_event.set()
        self.join(timeout=5)
        with self.lock:
            return json.loads(json.dumps(self.samples))


def stop_monitor() -> dict[str, Any]:
    actions = {
        "stop_timer": run(["systemctl", "stop", "coresome-gpu-monitor.timer"], timeout=30),
        "stop_service": run(["systemctl", "stop", "coresome-gpu-monitor.service"], timeout=30),
    }
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("coresome-gpu-monitor.timer") != "active" and service_active("coresome-gpu-monitor.service") != "active":
            return {"actions": actions, "timer": "inactive", "service": "inactive"}
        time.sleep(0.5)
    raise RuntimeError("GPU monitor did not stop")


def stop_agent() -> dict[str, Any]:
    action = run(["systemctl", "stop", "coresome-agent.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("coresome-agent.service") != "active" and not nvidia_smi_processes():
            return {"action": action, "active": "inactive", "nvidia_smi_processes": []}
        time.sleep(0.5)
    raise RuntimeError("host agent did not stop")


def stop_persistenced() -> dict[str, Any]:
    action = run(["systemctl", "stop", "nvidia-persistenced.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("nvidia-persistenced.service") != "active" and not Path("/run/nvidia-persistenced/socket").exists():
            return {"action": action, "active": "inactive"}
        time.sleep(0.5)
    raise RuntimeError("nvidia-persistenced did not stop")


def start_persistenced() -> dict[str, Any]:
    result = run(["systemctl", "start", "nvidia-persistenced.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("nvidia-persistenced.service") == "active" and Path("/run/nvidia-persistenced/socket").exists():
            return {"returncode": result["returncode"], "active": True}
        time.sleep(0.5)
    raise RuntimeError("nvidia-persistenced did not restart")


def start_agent() -> dict[str, Any]:
    result = run(["systemctl", "start", "coresome-agent.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("coresome-agent.service") == "active":
            return {"returncode": result["returncode"], "active": True}
        time.sleep(0.5)
    raise RuntimeError("host agent did not restart")


def start_monitor() -> dict[str, Any]:
    actions = {
        "start_timer": run(["systemctl", "start", "coresome-gpu-monitor.timer"], timeout=30),
        "refresh_service": run(["systemctl", "start", "coresome-gpu-monitor.service"], timeout=30),
    }
    return actions


def cdi_is_headless(expected_uuids: set[str], mapping: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if not CDI_PATH.exists():
        return {"valid": False, "errors": ["CDI file missing"]}
    text = read_text(CDI_PATH, 1000000)
    blocks: dict[str, list[str]] = {}
    all_paths: set[str] = set()
    current = None
    for line in text.splitlines():
        name_match = re.match(r'^    - name:\s+"?([^"]+)"?\s*$', line)
        if name_match:
            current = name_match.group(1).strip()
            blocks[current] = []
            continue
        path_match = re.match(r'^(\s*)- path:\s+(/dev/\S+)\s*$', line)
        if path_match:
            indent = len(path_match.group(1))
            device_path = path_match.group(2)
            if indent in (8, 12):
                all_paths.add(device_path)
            if indent == 12 and current:
                blocks[current].append(device_path)
    errors = []
    for uuid in expected_uuids:
        index = mapping[uuid]["index"]
        node = f"/dev/nvidia{index}"
        paths = blocks.get(uuid, [])
        if paths != [node]:
            errors.append(f"CDI block {uuid} must contain only {node}; got {paths}")
    forbidden = sorted(p for p in all_paths if p.startswith("/dev/dri/") or p == "/dev/nvidia-modeset")
    if forbidden:
        errors.append(f"headless CDI contains display/KMS nodes: {forbidden}")
    missing = sorted(p for p in all_paths if not Path(p).exists())
    if missing:
        errors.append(f"CDI references missing paths: {missing}")
    return {
        "valid": not errors,
        "errors": errors,
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "uuid_device_nodes": {uuid: blocks.get(uuid, []) for uuid in expected_uuids},
        "device_paths": sorted(all_paths),
    }


def preflight(rig: dict[str, Any], target_uuid: str, image_id: str) -> dict[str, Any]:
    state = gpu_state()
    mapping = {row["uuid"]: row for row in state["gpus"]}
    expected_uuids = set(rig["gpus"])
    modules = loaded_modules()
    containers = docker_containers()
    apps = compute_processes()
    proc_fb = read_text("/proc/fb", 5000)
    expected_names = {f"coresome-pearl-{info['label']}" for info in rig["gpus"].values()}
    actual_names = {row["name"] for row in containers}
    target_info = rig["gpus"][target_uuid]
    eligibility_errors = []
    if len(mapping) != rig["gpu_count"] or set(mapping) != expected_uuids:
        eligibility_errors.append("GPU inventory does not match fleet profile")
    if mapping.get(target_uuid, {}).get("pci_bus_id", "").lower().split(":", 1)[-1] != target_info["bdf"].split(":", 1)[-1].lower():
        eligibility_errors.append("target PCI mapping mismatch")
    if target_info.get("blocked"):
        eligibility_errors.append(target_info["blocked"])
    if "nvidia" not in modules or "nvidia_uvm" not in modules:
        eligibility_errors.append("nvidia/nvidia_uvm must be loaded")
    if "nvidia_drm" in modules or "nvidia_modeset" in modules:
        eligibility_errors.append("persistent headless prerequisite not met: nvidia_drm/nvidia_modeset loaded")
    if Path("/dev/nvidia-modeset").exists():
        eligibility_errors.append("/dev/nvidia-modeset is present")
    if proc_fb and rig.get("boot_vga_owner") != "ASPEED AST2500 BMC":
        eligibility_errors.append(f"unexpected framebuffer device in headless mode: {proc_fb}")
    if actual_names != expected_names or len(containers) != rig["gpu_count"]:
        eligibility_errors.append(f"expected only independent Pearl containers, found {sorted(actual_names)}")
    for uuid, info in rig["gpus"].items():
        unit = f"coresome-miner@{uuid}.service"
        if service_active(unit) != "active":
            eligibility_errors.append(f"miner not active: {unit}")
        row = mapping.get(uuid)
        if row and abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) > 0.01:
            eligibility_errors.append(f"unexpected power limit for {uuid}: {row['power_limit_w']}")
    if {row["gpu_uuid"] for row in apps} != expected_uuids:
        eligibility_errors.append("not all GPUs have an active compute process before the lifecycle canary")
    for unit in (
        "coresome-agent.service", "nvidia-persistenced.service", "coresome-gpu-monitor.timer",
        "docker.service", "tailscaled.service", "ssh.service",
    ):
        if service_active(unit) != "active":
            eligibility_errors.append(f"required service inactive: {unit}")
    image = run(["docker", "image", "inspect", image_id, "--format", "{{.Id}}"], timeout=30)
    if image["returncode"] != 0 or image["stdout"] != image_id:
        eligibility_errors.append(f"expected local image ID missing: {image_id}")
    cdi = cdi_is_headless(expected_uuids, mapping) if set(mapping) == expected_uuids else {"valid": False, "errors": ["GPU mapping unavailable"]}
    if not cdi["valid"]:
        eligibility_errors.extend(cdi["errors"])
    return {
        "hostname": socket.gethostname(),
        "rig_id": rig["rig_id"],
        "target_uuid": target_uuid,
        "target": target_info,
        "external_fence_required": True,
        "selected_sibling_uuids": sorted(set(rig["gpus"]) - {target_uuid}),
        "eligible_for_stage2_lifecycle_canary": not eligibility_errors,
        "eligibility_errors": eligibility_errors,
        "gpu_state": state,
        "compute_processes": apps,
        "proc_fb": proc_fb,
        "containers": containers,
        "modules": sorted(modules),
        "cdi": cdi,
        "kernel_xid_count": kernel_xid_count(),
        "image_id": image_id,
        "resend_limitation": "This canary never claims full VRAM sanitization or cross-account isolation.",
    }


def execute_canary(rig: dict[str, Any], target_uuid: str, image_id: str) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "generated_at": utc_now(),
        "rig_id": rig["rig_id"],
        "target_uuid": target_uuid,
        "target": rig["gpus"][target_uuid],
        "image_id": image_id,
        "qualification_classification": "qualified_unsanitized",
        "hardware_sanitization_proven": False,
        "reset_count": 1,
    }
    started = time.monotonic()
    target_info = rig["gpus"][target_uuid]
    target_unit = f"coresome-miner@{target_uuid}.service"
    target_name = f"coresome-pearl-{target_info['label']}"
    sibling_names = {f"coresome-pearl-{info['label']}": uuid for uuid, info in rig["gpus"].items() if uuid != target_uuid}
    sibling_units = {uuid: f"coresome-miner@{uuid}.service" for uuid in rig["gpus"] if uuid != target_uuid}
    reset_attempted = False
    target_stop_started = None
    target_restart_started = None
    target_ready_at = None
    monitor_thread: SiblingProcessMonitor | None = None
    try:
        siblings: dict[str, dict[str, Any]] = {}
        for name, uuid in sibling_names.items():
            runtime = container_runtime_state(name)
            if not runtime or not runtime["running"] or not runtime["pid"]:
                raise RuntimeError(f"sibling container is not uniquely running: {name}")
            siblings[uuid] = {
                "name": name,
                "container_id": runtime["id"],
                "pid": runtime["pid"],
                "started_at": runtime["started_at"],
                "nrestarts": systemd_restart_count(sibling_units[uuid]),
            }
        evidence["baseline"] = {
            "gpu_state": gpu_state(),
            "sibling_containers": siblings,
            "monitor_state": monitor_state(),
            "kernel_xid_count": kernel_xid_count(),
            "kernel_events_since": kernel_events_since(evidence["generated_at"]),
        }

        evidence["stop_monitor"] = stop_monitor()
        evidence["stop_agent"] = stop_agent()
        target_stop_started = time.monotonic()
        evidence["stop_target_miner"] = run(["systemctl", "stop", target_unit], timeout=120)
        evidence["stop_persistenced"] = stop_persistenced()

        state_after_stop = gpu_state()
        target_row_after_stop = next(row for row in state_after_stop["gpus"] if row["uuid"] == target_uuid)
        target_index = target_row_after_stop["index"]
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            target_apps = [row for row in compute_processes() if row["gpu_uuid"] == target_uuid]
            target_container = container_runtime_state(target_name)
            holders = target_device_holders(target_index)
            smi_processes = nvidia_smi_processes()
            services_quiet = (
                service_active(target_unit) != "active"
                and service_active("coresome-agent.service") != "active"
                and service_active("coresome-gpu-monitor.timer") != "active"
                and service_active("coresome-gpu-monitor.service") != "active"
                and service_active("nvidia-persistenced.service") != "active"
            )
            if target_container is None and not target_apps and holders["fuser_returncode"] != 0 and not holders["proc_fd_holders"] and not smi_processes and services_quiet:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("target GPU did not become client-free")

        sibling_apps = compute_processes()
        sibling_app_uuids = {row["gpu_uuid"] for row in sibling_apps}
        if any(uuid not in sibling_app_uuids for uuid in sibling_names.values()):
            raise RuntimeError("a sibling GPU lost its active compute process")
        evidence["pre_reset"] = {
            "target_miner_unit": service_active(target_unit),
            "target_container": container_runtime_state(target_name),
            "target_device_holders": target_device_holders(target_index),
            "target_persistence_mode_after_daemon_stop": target_row_after_stop.get("persistence_mode"),
            "sibling_compute_processes": [row for row in sibling_apps if row["gpu_uuid"] in sibling_names.values()],
            "services": {
                "agent": service_active("coresome-agent.service"),
                "monitor_timer": service_active("coresome-gpu-monitor.timer"),
                "monitor_service": service_active("coresome-gpu-monitor.service"),
                "persistenced": service_active("nvidia-persistenced.service"),
            },
        }

        monitor_thread = SiblingProcessMonitor({uuid: {"pid": info["pid"]} for uuid, info in siblings.items()})
        monitor_thread.start()
        reset_attempted = True
        evidence["reset"] = run(["nvidia-smi", "--gpu-reset", "-i", target_uuid], timeout=120)
        monitor_stats = monitor_thread.stop()
        evidence["sibling_process_continuity"] = monitor_stats
        evidence["kernel_events_after_reset"] = kernel_events_since(evidence["generated_at"])

        if evidence["reset"]["returncode"] == 0:
            after_state = gpu_state()
            evidence["after_reset"] = {
                "gpu_state": after_state,
                "kernel_xid_count": kernel_xid_count(),
                "siblings_present_before_cuda_check": [row for row in compute_processes() if row["gpu_uuid"] in sibling_names.values()],
            }
            if len(after_state["gpus"]) != rig["gpu_count"]:
                raise RuntimeError("not all rig GPUs visible after reset")
            cuda_checks = {
                "network": "none", "read_only": True, "cap_drop": "ALL", "no_new_privileges": True,
                "apparmor": "docker-default", "memory": "2048m", "memory_swap": "2048m", "cpus": "2", "pids_limit": "64",
            }
            evidence["post_reset_exact_cdi_cuda_check"] = run([
                "docker", "run", "--rm", "--pull=never", "--name", f"coresome-stage2-lifecycle-{os.getpid()}",
                "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=256m",
                "--device", f"nvidia.com/gpu={target_uuid}", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges:true", "--security-opt", "apparmor=docker-default",
                "--memory", "2048m", "--memory-swap", "2048m", "--cpus", "2", "--pids-limit", "64",
                "--user", "65534:65534", "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp",
                "--env", f"TARGET_UUID={target_uuid}", image_id, "/usr/bin/python3", "-c", CUDA_CHECK_CODE,
            ], timeout=300)
            evidence["post_reset_exact_cdi_cuda_check"]["result"] = parse_lifecycle_json(
                evidence["post_reset_exact_cdi_cuda_check"]["stdout"]
            )
            evidence["post_reset_exact_cdi_cuda_check"]["stderr_tail"] = evidence["post_reset_exact_cdi_cuda_check"]["stderr"][-1000:]
            evidence["post_reset_exact_cdi_cuda_check"]["container_security"] = cuda_checks
        else:
            evidence["reset_with_siblings_outcome"] = "REFUSED_WITH_SIBLING_CLIENTS"
    except BaseException as error:
        evidence["fatal_error"] = f"{type(error).__name__}: {str(error)[:1800]}"
    finally:
        if monitor_thread is not None and monitor_thread.is_alive():
            evidence["sibling_process_continuity_late"] = monitor_thread.stop()
        restore_actions: dict[str, Any] = {}
        target_restart_started = time.monotonic()
        if service_active(target_unit) != "active":
            restore_actions["target_miner"] = run(["systemctl", "start", target_unit], timeout=120)
        try:
            restore_actions["persistenced"] = start_persistenced()
        except Exception as error:
            restore_actions["persistenced_error"] = f"{type(error).__name__}: {error}"
        restore_actions["monitor"] = start_monitor()
        try:
            restore_actions["agent"] = start_agent()
        except Exception as error:
            restore_actions["agent_error"] = f"{type(error).__name__}: {error}"

        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            apps = compute_processes()
            if (
                service_active(target_unit) == "active"
                and len(docker_containers()) == rig["gpu_count"]
                and {row["gpu_uuid"] for row in apps} == set(rig["gpus"])
            ):
                target_ready_at = time.monotonic()
                break
            time.sleep(1)
        time.sleep(12)
        after_siblings = {}
        for name, uuid in sibling_names.items():
            runtime = container_runtime_state(name)
            after_siblings[uuid] = {
                "name": name,
                "container_id": runtime["id"] if runtime else None,
                "pid": runtime["pid"] if runtime else None,
                "running": runtime["running"] if runtime else False,
                "nrestarts": systemd_restart_count(sibling_units[uuid]),
            }
        after_monitor = monitor_state()
        continuity = evidence.get("sibling_process_continuity") or {}
        sibling_checks = {}
        for uuid, before in (evidence.get("baseline", {}).get("sibling_containers") or {}).items():
            after = after_siblings.get(uuid, {})
            mon_before = (evidence.get("baseline", {}).get("monitor_state") or {}).get(uuid) or {}
            mon_after = after_monitor.get(uuid) or {}
            process_stat = continuity.get(uuid) or {}
            accepted_before = mon_before.get("accepted")
            accepted_after = mon_after.get("accepted")
            hashrate_after = mon_after.get("hashrate_hs")
            sibling_checks[uuid] = {
                "container_id_unchanged": before.get("container_id") == after.get("container_id"),
                "pid_unchanged": before.get("pid") == after.get("pid"),
                "systemd_restart_count_unchanged": before.get("nrestarts") == after.get("nrestarts"),
                "process_continuity_clean": process_stat.get("missing") == 0 and process_stat.get("starttime_changes") == 0 and process_stat.get("zombie") == 0,
                "accepted_before": accepted_before,
                "accepted_after": accepted_after,
                "accepted_ok": isinstance(accepted_before, int) and isinstance(accepted_after, int) and accepted_after >= accepted_before,
                "hashrate_after": hashrate_after,
                "hashrate_ok": isinstance(hashrate_after, (int, float)) and hashrate_after > 0,
                "container_id": after.get("container_id"),
                "pid": after.get("pid"),
            }
        all_sibling_checks = all(
            value["container_id_unchanged"] and value["pid_unchanged"] and value["systemd_restart_count_unchanged"]
            and value["process_continuity_clean"] and value["accepted_ok"] and value["hashrate_ok"]
            for value in sibling_checks.values()
        )
        final_modules = loaded_modules()
        final_gpu_state = gpu_state()
        final_apps = compute_processes()
        final_checks = {
            "all_expected_gpus_visible": len(final_gpu_state["gpus"]) == rig["gpu_count"],
            "all_power_limits_320w": len(final_gpu_state["gpus"]) == rig["gpu_count"] and all(
                abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) <= 0.01 for row in final_gpu_state["gpus"]
            ),
            "all_independent_pearl_containers_running": len(docker_containers()) == rig["gpu_count"],
            "all_gpu_compute_processes_running": {row["gpu_uuid"] for row in final_apps} == set(rig["gpus"]),
            "target_miner_active": service_active(target_unit) == "active",
            "agent_active": service_active("coresome-agent.service") == "active",
            "monitor_timer_active": service_active("coresome-gpu-monitor.timer") == "active",
            "persistenced_active": service_active("nvidia-persistenced.service") == "active",
            "no_new_kernel_xid": kernel_xid_count() <= evidence.get("baseline", {}).get("kernel_xid_count", kernel_xid_count()),
            "nvidia_core_and_uvm_loaded": "nvidia" in final_modules and "nvidia_uvm" in final_modules,
            "display_modules_absent": "nvidia_drm" not in final_modules and "nvidia_modeset" not in final_modules,
            "siblings_unchanged_and_computing": all_sibling_checks,
        }
        cuda_ok = bool((evidence.get("post_reset_exact_cdi_cuda_check", {}).get("result") or {}).get("ok"))
        reset_rc = (evidence.get("reset") or {}).get("returncode")
        reset_text = (((evidence.get("reset") or {}).get("stdout") or "") + "\n" + ((evidence.get("reset") or {}).get("stderr") or "")).lower()
        if final_checks and all(final_checks.values()) and reset_rc == 0 and cuda_ok:
            outcome = "INDEPENDENT_RESET_PASSED"
        elif all(final_checks.values()) and reset_rc not in (None, 0):
            outcome = "SIBLING_WORKLOADS_BLOCK_RESET" if "in use by another client" in reset_text else "RESET_WITH_SIBLINGS_FAILED"
        else:
            outcome = "FAILED"
        evidence["restoration"] = {
            "actions": restore_actions,
            "target_container": container_runtime_state(target_name),
            "sibling_containers_after": after_siblings,
            "sibling_checks": sibling_checks,
            "final_gpu_state": final_gpu_state,
            "final_modules": sorted(final_modules),
            "monitor_state_after": after_monitor,
            "kernel_xid_count": kernel_xid_count(),
            "checks": final_checks,
            "target_ready_at_monotonic": target_ready_at,
            "target_restart_started_monotonic": target_restart_started,
            "siblings_computing": all_sibling_checks,
        }
        evidence["outcome"] = outcome
        evidence["reset_attempted"] = reset_attempted
        evidence["latency_s"] = {
            "total": round(time.monotonic() - started, 3),
            "reset": (evidence.get("reset") or {}).get("duration_s"),
            "post_reset_exact_cdi_cuda_check": (evidence.get("post_reset_exact_cdi_cuda_check") or {}).get("duration_s"),
            "target_restart": round(target_ready_at - target_restart_started, 3) if target_ready_at and target_restart_started else None,
            "target_downtime": round(target_ready_at - target_stop_started, 3) if target_ready_at and target_stop_started else None,
        }
        evidence["completed_at"] = utc_now()
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approval-reference", default="")
    parser.add_argument("--confirm-rig-fenced", action="store_true")
    parser.add_argument("--target-uuid", required=True)
    parser.add_argument("--image-id")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    host = socket.gethostname()
    if host not in FLEET:
        raise SystemExit(f"unexpected host {host!r}")
    rig = FLEET[host]
    if args.target_uuid not in rig["gpus"]:
        raise SystemExit(f"target UUID {args.target_uuid} is not in the {rig['rig_id']} profile")
    image_id = args.image_id or rig["image_id"]
    pre = preflight(rig, args.target_uuid, image_id)
    evidence: dict[str, Any] = {
        "generated_at": utc_now(),
        "mode": "EXECUTE" if args.execute else "DRY_RUN",
        "approval_reference": args.approval_reference,
        "rig_fenced_confirmed_by_operator": bool(args.confirm_rig_fenced),
        "preflight": pre,
        "production_changes_performed": False,
        "limitations": [
            "Only the named target UUID may be reset; no broad reset, reboot, module unload or power-limit change is performed.",
            "Sibling Pearl miners are real host workloads; no customer container or customer data may be present.",
            "A reset success is not proof of complete VRAM sanitization.",
        ],
    }
    if not args.execute:
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"mode": "DRY_RUN", "eligible": pre["eligible_for_stage2_lifecycle_canary"], "errors": pre["eligibility_errors"]}, sort_keys=True))
        return 0
    if not args.approval_reference.strip() or not args.confirm_rig_fenced:
        raise SystemExit("--execute requires --approval-reference and --confirm-rig-fenced")
    if not pre["eligible_for_stage2_lifecycle_canary"]:
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({"mode": "EXECUTE", "eligible": False, "errors": pre["eligibility_errors"]}, sort_keys=True))
        return 2
    evidence = execute_canary(rig, args.target_uuid, image_id)
    evidence["mode"] = "EXECUTE"
    evidence["approval_reference"] = args.approval_reference
    evidence["rig_fenced_confirmed_by_operator"] = True
    evidence["preflight"] = pre
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(args.output, 0o600)
    print(json.dumps({"outcome": evidence.get("outcome"), "latency_s": evidence.get("latency_s")}, sort_keys=True))
    return 0 if evidence.get("outcome") in {"INDEPENDENT_RESET_PASSED", "SIBLING_WORKLOADS_BLOCK_RESET"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
