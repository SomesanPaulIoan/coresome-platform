#!/usr/bin/env python3
"""Owner-approved Rig 1 Stage 1 runtime-unload reset canary.

The script is read-only unless --execute is supplied with an explicit approval
reference. Mutating mode is restricted to Rig 1, unloads only nvidia_drm and
nvidia_modeset with non-forced rmmod, keeps nvidia and nvidia_uvm loaded, and
attempts exactly one reset for the non-primary B3 GPU.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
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
CDI_PATH = Path("/var/run/cdi/nvidia.yaml")
TARGET_UUID = "GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae"
TARGET_BDF = "0000:b3:00.0"
PRIMARY_UUID = "GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd"
PRIMARY_BDF = "0000:65:00.0"
MAINTENANCE_LIMIT_SECONDS = 3600.0

TARGETS = (
    {"uuid": "GPU-c4883078-f9cb-def5-46a3-559bfc229111", "index": 0, "bdf": "0000:17:00.0", "model": "NVIDIA GeForce RTX 4080", "label": "c4883078", "boot_vga": 0},
    {"uuid": "GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd", "index": 1, "bdf": "0000:65:00.0", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "e2a3a153", "boot_vga": 1},
    {"uuid": "GPU-3dd0c76b-d954-4dc9-7b87-1b2384b322ae", "index": 2, "bdf": "0000:b3:00.0", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "3dd0c76b", "boot_vga": 0},
    {"uuid": "GPU-efdf3787-4161-781d-77eb-2a325347a6bd", "index": 3, "bdf": "0000:b4:00.0", "model": "NVIDIA GeForce RTX 4080 SUPER", "label": "efdf3787", "boot_vga": 0},
)


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def run(args: list[str], *, timeout: int = 180) -> dict[str, Any]:
    started = time.monotonic()
    try:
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
    except subprocess.TimeoutExpired as error:
        return {
            "returncode": 124,
            "stdout": (error.stdout or "").strip() if isinstance(error.stdout, str) else "",
            "stderr": f"timeout after {timeout}s",
            "duration_s": round(time.monotonic() - started, 3),
        }


def read_text(path: str | Path, limit: int = 100000) -> str:
    try:
        return Path(path).read_text(errors="replace")[:limit].strip()
    except Exception as error:
        return f"<error {type(error).__name__}: {error}>"


def service_active(unit: str) -> str:
    return run(["systemctl", "is-active", unit], timeout=20)["stdout"] or "inactive"


def service_enabled(unit: str) -> str:
    return run(["systemctl", "is-enabled", unit], timeout=20)["stdout"] or "disabled"


def miner_unit(target: dict[str, Any]) -> str:
    return f"coresome-miner@{target['uuid']}.service"


def expected_pearl_names() -> set[str]:
    return {f"coresome-pearl-{target['label']}" for target in TARGETS}


def gpu_state() -> dict[str, Any]:
    query = (
        "uuid,name,index,pci.bus_id,driver_version,temperature.gpu,power.draw,power.limit,"
        "memory.total,memory.used,pstate,pcie.link.gen.current,pcie.link.width.current,"
        "utilization.gpu,persistence_mode"
    )
    result = run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"], timeout=30)
    rows: list[dict[str, Any]] = []
    for line in result["stdout"].splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 15:
            continue
        rows.append(
            {
                "uuid": parts[0],
                "name": parts[1],
                "index": parts[2],
                "pci_bus_id": parts[3],
                "driver_version": parts[4],
                "temperature_c": parts[5],
                "power_draw_w": parts[6],
                "power_limit_w": parts[7],
                "vram_total_mib": parts[8],
                "vram_used_mib": parts[9],
                "pstate": parts[10],
                "pcie_gen": parts[11],
                "pcie_width": parts[12],
                "utilization_pct": parts[13],
                "persistence_mode": parts[14],
            }
        )
    return {"returncode": result["returncode"], "gpus": rows, "stderr": result["stderr"]}


def compute_processes() -> list[dict[str, str]]:
    result = run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,gpu_uuid,used_memory", "--format=csv,noheader,nounits"],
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
    result = run(["journalctl", "-k", "-b", "--no-pager", "-o", "cat"], timeout=30)
    return sum(1 for line in result["stdout"].splitlines() if "NVRM: Xid" in line)


def kernel_graphics_events(since_iso: str) -> dict[str, Any]:
    result = run(
        [
            "sh",
            "-c",
            "journalctl -k --since '" + since_iso + "' --no-pager -o short-iso --utc | "
            "grep -Ei 'NVRM|nvidia|drm|gpu.*reset|reset.*gpu|fbcon|vtcon|vgaarb|Xid' | tail -n 800",
        ],
        timeout=30,
    )
    return {"returncode": result["returncode"], "lines": result["stdout"].splitlines(), "stderr": result["stderr"]}


def module_state() -> dict[str, Any]:
    modules: dict[str, Any] = {}
    for line in read_text("/proc/modules", 200000).splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] in {"nvidia", "nvidia_uvm", "nvidia_modeset", "nvidia_drm"}:
            modules[parts[0]] = {
                "size": parts[1],
                "refcount": int(parts[2]) if parts[2].isdigit() else None,
                "used_by": [] if parts[3] == "-" else parts[3].split(","),
            }
    return modules


def module_parameters() -> dict[str, str]:
    values = {}
    for module, param in (
        ("nvidia", "NVreg_PreserveVideoMemoryAllocations"),
        ("nvidia", "NVreg_TemporaryFilePath"),
        ("nvidia_drm", "modeset"),
        ("nvidia_drm", "fbdev"),
    ):
        path = Path("/sys/module") / module / "parameters" / param
        values[f"{module}.{param}"] = read_text(path, 1000) if path.exists() else None
    return values


def all_containers() -> list[dict[str, str]]:
    result = run(["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}"], timeout=30)
    rows = []
    for line in result["stdout"].splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append({"id": parts[0], "name": parts[1], "image": parts[2]})
    return rows


def pearl_containers() -> dict[str, dict[str, str]]:
    return {
        row["name"]: row
        for row in all_containers()
        if row["name"].startswith("coresome-pearl-")
    }


def nvidia_smi_processes() -> list[str]:
    result = run(["pgrep", "-a", "-x", "nvidia-smi"], timeout=10)
    if result["returncode"] not in (0, 1):
        raise RuntimeError("Unable to inspect nvidia-smi processes: " + json.dumps(result, sort_keys=True))
    return result["stdout"].splitlines()


def fuser_paths(paths: list[str]) -> dict[str, Any]:
    existing = [path for path in paths if Path(path).exists()]
    if not existing:
        return {"returncode": 1, "stdout": "", "stderr": "", "paths": []}
    result = run(["fuser", *existing], timeout=30)
    return {
        "returncode": result["returncode"],
        "stdout": result["stdout"].splitlines(),
        "stderr": result["stderr"],
        "paths": existing,
    }


def graphics_device_paths() -> list[str]:
    return sorted(set(glob.glob("/dev/nvidia*") + glob.glob("/dev/dri/*") + glob.glob("/dev/fb*")))


def process_device_fds() -> list[dict[str, str]]:
    holders: list[dict[str, str]] = []
    for proc in glob.glob("/proc/[0-9]*"):
        comm = read_text(proc + "/comm", 200)
        cmdline_path = Path(proc + "/cmdline")
        cmdline = cmdline_path.read_bytes().replace(b"\x00", b" ").decode(errors="replace")[:400] if cmdline_path.exists() else ""
        try:
            for fd in glob.glob(proc + "/fd/*"):
                try:
                    target = os.readlink(fd)
                except Exception:
                    continue
                if target.startswith(("/dev/nvidia", "/dev/dri/", "/dev/fb")):
                    holders.append({"pid": os.path.basename(proc), "comm": comm, "cmdline": cmdline, "target": target})
                    break
        except Exception:
            continue
    return sorted(holders, key=lambda x: (x["comm"], x["pid"], x["target"]))


def drm_clients() -> dict[str, list[str]]:
    clients: dict[str, list[str]] = {}
    for path in sorted(glob.glob("/sys/kernel/debug/dri/*/clients")):
        lines = [line for line in read_text(path, 20000).splitlines() if line.strip()]
        clients[path] = lines[1:] if lines and lines[0].startswith("command") else lines
    return clients


def vtconsole_state() -> dict[str, Any]:
    consoles = []
    for path in sorted(glob.glob("/sys/class/vtconsole/vtcon*")):
        consoles.append({"path": path, "name": read_text(path + "/name", 2000), "bind": read_text(path + "/bind", 100)})
    return {
        "proc_fb": read_text("/proc/fb", 4000),
        "proc_consoles": read_text("/proc/consoles", 4000).splitlines(),
        "active_console": read_text("/sys/class/tty/console/active", 1000),
        "vtconsoles": consoles,
    }


def pci_boot_vga(bdf: str) -> str:
    return read_text(f"/sys/bus/pci/devices/{bdf}/boot_vga", 100)


def image_present(image_id: str) -> dict[str, Any]:
    result = run(["docker", "image", "inspect", image_id, "--format", "{{.Id}}"], timeout=30)
    return {"ok": result["returncode"] == 0 and result["stdout"] == image_id, "result": result}


def parse_cdi() -> dict[str, Any]:
    text = read_text(CDI_PATH, 500000)
    if text.startswith("<error"):
        return {"exists": False, "error": text}
    blocks: dict[str, list[str]] = {}
    all_paths_set: set[str] = set()
    current: str | None = None
    for line in text.splitlines():
        name_match = re.match(r'^    - name:\s+"?([^"]+)"?\s*$', line)
        if name_match:
            current = name_match.group(1).strip()
            blocks[current] = []
            continue
        path_match = re.match(r'^(\s*)- path:\s+(/dev/\S+)\s*$', line)
        if path_match:
            indent = len(path_match.group(1))
            path = path_match.group(2)
            if indent in (8, 12):
                all_paths_set.add(path)
            if indent == 12 and current:
                blocks[current].append(path)
    all_paths = sorted(all_paths_set)
    gpu_mappings = {
        target["uuid"]: blocks.get(target["uuid"], [])
        for target in TARGETS
    }
    return {
        "exists": True,
        "settings": run(["stat", "-c", "%a %U %G %s", str(CDI_PATH)], timeout=10),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "device_block_names": sorted(blocks),
        "gpu_mappings": gpu_mappings,
        "all_device_paths": all_paths,
        "missing_device_paths": [path for path in all_paths if not Path(path).exists()],
        "contains_dri": any(path.startswith("/dev/dri/") for path in all_paths),
        "contains_nvidia_modeset": "/dev/nvidia-modeset" in all_paths,
    }


def validate_cdi(*, drm_loaded: bool) -> dict[str, Any]:
    state = parse_cdi()
    errors = []
    if not state.get("exists"):
        errors.append("CDI file missing")
    if state.get("missing_device_paths"):
        errors.append("CDI references missing device paths")
    for target in TARGETS:
        paths = state.get("gpu_mappings", {}).get(target["uuid"], [])
        expected_node = f"/dev/nvidia{target['index']}"
        if expected_node not in paths:
            errors.append(f"CDI UUID {target['uuid']} does not map {expected_node}")
    if drm_loaded:
        if not state.get("contains_dri"):
            errors.append("restored CDI does not contain /dev/dri nodes")
        if not state.get("contains_nvidia_modeset"):
            errors.append("restored CDI does not contain /dev/nvidia-modeset")
    else:
        if state.get("contains_dri"):
            errors.append("unloaded CDI still contains /dev/dri nodes")
        # A runtime module unload can leave the devtmpfs node behind.  It is
        # not a live driver client when nvidia_modeset is absent and has no
        # holders, and nvidia-ctk may keep it in global container edits.  The
        # exact UUID device blocks must still expose only their own /dev/nvidiaN
        # node and no DRM nodes.
        for target in TARGETS:
            expected_node = f"/dev/nvidia{target['index']}"
            paths = state.get("gpu_mappings", {}).get(target["uuid"], [])
            extra = sorted(path for path in paths if path != expected_node)
            if extra:
                errors.append(f"unloaded CDI block {target['uuid']} has unexpected devices: {extra}")
        state["stale_nvidia_modeset_node_reference"] = bool(state.get("contains_nvidia_modeset"))
    state["errors"] = errors
    state["valid"] = not errors
    return state


def wait_for_clear_holders(required_clear_s: float, timeout_s: float) -> dict[str, Any]:
    started = time.monotonic()
    clear_since: float | None = None
    history: list[dict[str, Any]] = []
    while time.monotonic() - started < timeout_s:
        holders = fuser_paths(graphics_device_paths())
        smi = nvidia_smi_processes()
        fds = process_device_fds()
        now = time.monotonic()
        entry = {
            "elapsed_s": round(now - started, 3),
            "fuser_returncode": holders["returncode"],
            "fuser_stdout": holders["stdout"],
            "nvidia_smi_processes": smi,
            "process_device_fd_count": len(fds),
        }
        history.append(entry)
        if holders["returncode"] not in (0, 1):
            raise RuntimeError("Unable to verify device holders: " + json.dumps(holders, sort_keys=True))
        if holders["returncode"] == 1 and not smi and not fds:
            if clear_since is None:
                clear_since = now
            if now - clear_since >= required_clear_s:
                return {
                    "required_clear_s": required_clear_s,
                    "observed_clear_s": round(now - clear_since, 3),
                    "total_wait_s": round(now - started, 3),
                    "history_tail": history[-30:],
                }
        else:
            clear_since = None
        time.sleep(0.5)
    raise RuntimeError(
        "GPU device clients did not clear for the required interval: "
        + json.dumps(history[-30:], sort_keys=True)
    )


def stop_monitor() -> dict[str, Any]:
    before = {
        "timer": service_active("coresome-gpu-monitor.timer"),
        "service": service_active("coresome-gpu-monitor.service"),
    }
    actions = {
        "stop_timer": run(["systemctl", "stop", "coresome-gpu-monitor.timer"], timeout=30),
        "stop_service": run(["systemctl", "stop", "coresome-gpu-monitor.service"], timeout=30),
    }
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("coresome-gpu-monitor.timer") != "active" and service_active("coresome-gpu-monitor.service") != "active":
            break
        time.sleep(0.5)
    after = {
        "timer": service_active("coresome-gpu-monitor.timer"),
        "service": service_active("coresome-gpu-monitor.service"),
    }
    if "active" in after.values():
        raise RuntimeError(f"Rig 1 GPU monitor did not stop: {after}")
    return {"before": before, "actions": actions, "after": after}


def stop_agent() -> dict[str, Any]:
    unit = "coresome-agent.service"
    before = {"active": service_active(unit), "enabled": service_enabled(unit)}
    action = run(["systemctl", "stop", unit], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        active = service_active(unit)
        smi = nvidia_smi_processes()
        if active != "active" and not smi:
            return {"before": before, "action": action, "after": {"active": active, "nvidia_smi_processes": smi}}
        time.sleep(0.5)
    raise RuntimeError("Rig 1 host agent or its GPU probe did not stop")


def stop_miners() -> dict[str, Any]:
    before = {
        miner_unit(target): {"active": service_active(miner_unit(target)), "enabled": service_enabled(miner_unit(target))}
        for target in TARGETS
    }
    actions = {miner_unit(target): run(["systemctl", "stop", miner_unit(target)], timeout=120) for target in TARGETS}
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        pearl = pearl_containers()
        apps = compute_processes()
        active = {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS}
        if not pearl and not apps and all(value != "active" for value in active.values()):
            break
        time.sleep(1)
    after = {
        "pearl_containers": pearl_containers(),
        "compute_processes": compute_processes(),
        "miner_units": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
        "all_containers": all_containers(),
    }
    if after["pearl_containers"] or after["compute_processes"] or after["all_containers"] or "active" in after["miner_units"].values():
        raise RuntimeError("Rig 1 did not become fully idle after stopping Pearl miners")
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
    return {"before": before, "action": action}


def start_persistenced() -> dict[str, Any]:
    action = run(["systemctl", "start", "nvidia-persistenced.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("nvidia-persistenced.service") == "active" and Path("/run/nvidia-persistenced/socket").exists():
            return {"action": action, "active": "active", "socket_present": True}
        time.sleep(0.5)
    raise RuntimeError("nvidia-persistenced did not become ready")


def start_agent() -> dict[str, Any]:
    action = run(["systemctl", "start", "coresome-agent.service"], timeout=30)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if service_active("coresome-agent.service") == "active":
            return {"action": action, "active": "active", "enabled": service_enabled("coresome-agent.service")}
        time.sleep(0.5)
    raise RuntimeError("coresome-agent.service did not restart")


def preflight(image_id: str) -> dict[str, Any]:
    host = socket.gethostname()
    kernel = run(["uname", "-r"], timeout=10)["stdout"]
    state = gpu_state()
    expected_uuids = {target["uuid"] for target in TARGETS}
    observed_uuids = {row["uuid"] for row in state["gpus"]}
    if host != EXPECTED_HOSTNAME:
        raise RuntimeError(f"unexpected host {host!r}")
    if kernel != EXPECTED_KERNEL:
        raise RuntimeError(f"unexpected kernel {kernel!r}")
    if observed_uuids != expected_uuids or len(state["gpus"]) != 4:
        raise RuntimeError(f"unexpected Rig 1 GPU set: {sorted(observed_uuids)}")
    by_uuid = {row["uuid"]: row for row in state["gpus"]}
    for target in TARGETS:
        row = by_uuid[target["uuid"]]
        if row["driver_version"] != EXPECTED_DRIVER:
            raise RuntimeError(f"unexpected driver for {target['uuid']}: {row['driver_version']}")
        if abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) > 0.01:
            raise RuntimeError(f"unexpected power limit for {target['uuid']}: {row['power_limit_w']}")
        if row["pci_bus_id"].lower().split(":", 1)[-1] != target["bdf"].split(":", 1)[-1].lower():
            raise RuntimeError(f"unexpected PCI mapping for {target['uuid']}: {row['pci_bus_id']}")
        if pci_boot_vga(target["bdf"]) != str(target["boot_vga"]):
            raise RuntimeError(f"unexpected boot_vga for {target['bdf']}")
    if pci_boot_vga(TARGET_BDF) != "0" or pci_boot_vga(PRIMARY_BDF) != "1":
        raise RuntimeError("target/primary boot_vga safety gate failed")
    if by_uuid[TARGET_UUID]["persistence_mode"].lower() != "disabled":
        raise RuntimeError("target persistence mode is not Disabled")
    if not image_present(image_id)["ok"]:
        raise RuntimeError(f"exact qualification image is missing: {image_id}")
    running = all_containers()
    names = {row["name"] for row in running}
    if names != expected_pearl_names() or len(running) != 4:
        raise RuntimeError(f"Rig 1 must contain exactly the four Pearl containers: {sorted(names)}")
    apps = compute_processes()
    if len(apps) != 4 or {row["gpu_uuid"] for row in apps} != expected_uuids:
        raise RuntimeError(f"unexpected Rig 1 compute processes: {apps}")
    services = {
        "agent": service_active("coresome-agent.service"),
        "monitor_timer": service_active("coresome-gpu-monitor.timer"),
        "monitor_service": service_active("coresome-gpu-monitor.service"),
        "persistenced": service_active("nvidia-persistenced.service"),
        "miners": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
    }
    if services["agent"] != "active" or services["monitor_timer"] != "active" or services["persistenced"] != "active":
        raise RuntimeError(f"required services are not active: {services}")
    if any(value != "active" for value in services["miners"].values()):
        raise RuntimeError("not all four Rig 1 miners are active")
    modules = module_state()
    for required in ("nvidia", "nvidia_uvm", "nvidia_modeset", "nvidia_drm"):
        if required not in modules:
            raise RuntimeError(f"expected module is not loaded: {required}")
    params = module_parameters()
    if params.get("nvidia_drm.modeset") not in {"Y", "1"} or params.get("nvidia_drm.fbdev") not in {"Y", "1"}:
        raise RuntimeError(f"unexpected NVIDIA DRM parameters: {params}")
    cdi = validate_cdi(drm_loaded=True)
    if not cdi["valid"]:
        raise RuntimeError(f"preflight CDI validation failed: {cdi['errors']}")
    return {
        "hostname": host,
        "kernel": kernel,
        "gpu_state": state,
        "compute_processes": apps,
        "services": services,
        "containers": running,
        "modules": modules,
        "module_parameters": params,
        "cdi": cdi,
        "vtconsole": vtconsole_state(),
        "kernel_xid_count": kernel_xid_count(),
    }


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
    raise RuntimeError(f"exact GPU isolation failed: {visible!r}")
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
    raise RuntimeError(f"exact GPU isolation failed: {visible!r}")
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
        "--device", f"nvidia.com/gpu={TARGET_UUID}", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--security-opt", "apparmor=docker-default",
        "--memory", "2048m", "--memory-swap", "2048m", "--cpus", "2",
        "--pids-limit", "64", "--user", uid,
        "--env", "HOME=/tmp", "--env", "TMPDIR=/tmp",
        "--env", f"TARGET_UUID={TARGET_UUID}",
        "--env", f"CANARY_M1={m1}", "--env", f"CANARY_M2={m2}",
        "--env", f"CANARY_PAIRS={pairs}",
    ]
    if rounds is not None:
        command += ["--env", f"CANARY_ROUNDS={rounds}"]
    command += [image_id, "/usr/bin/python3", "-c", code]
    result = run(command, timeout=600)
    result["result"] = marker_result(result["stdout"])
    result["stderr_tail"] = result["stderr"][-1200:]
    return result


def synthetic_tests(image_id: str, marker_gib: int, m1: int, m2: int, marker_hash: str) -> dict[str, Any]:
    pairs = marker_gib * 1024**3 // 16
    result: dict[str, Any] = {
        "target_uuid": TARGET_UUID,
        "target_bdf": TARGET_BDF,
        "marker_bytes": pairs * 16,
        "synthetic_marker_sha256": marker_hash,
        "test_uids": {"writer": "65534:65534", "scan_1": "65533:65533", "scan_2": "65532:65532"},
    }
    writer = execute_container(image_id, f"coresome-stage1-{os.getpid()}-writer", "65534:65534", WRITER_CODE, m1=m1, m2=m2, pairs=pairs)
    result["writer"] = writer
    if writer["returncode"] != 0 or not (writer["result"] or {}).get("ok"):
        raise RuntimeError("post-reset synthetic CUDA writer failed")
    result["compute_processes_after_writer"] = compute_processes()
    if any(row["gpu_uuid"] == TARGET_UUID for row in result["compute_processes_after_writer"]):
        raise RuntimeError("writer CUDA context remained after container exit")
    scan1 = execute_container(image_id, f"coresome-stage1-{os.getpid()}-scan1", "65533:65533", SCANNER_CODE, m1=m1, m2=m2, pairs=pairs, rounds=3)
    result["scan_1"] = scan1
    scan2 = execute_container(image_id, f"coresome-stage1-{os.getpid()}-scan2", "65532:65532", SCANNER_CODE, m1=m1, m2=m2, pairs=pairs, rounds=1)
    result["scan_2"] = scan2
    result["checks"] = {
        "writer_ok": bool((writer["result"] or {}).get("ok")),
        "scan_1_returncode": scan1["returncode"],
        "scan_2_returncode": scan2["returncode"],
        "scan_1_sequence_hits": int((scan1["result"] or {}).get("sequence_hits", -1)),
        "scan_2_sequence_hits": int((scan2["result"] or {}).get("sequence_hits", -1)),
        "scan_1_post_cleanup_cuda_ok": bool((scan1["result"] or {}).get("post_cleanup_cuda_ok")),
        "target_compute_processes_after_scans": [row for row in compute_processes() if row["gpu_uuid"] == TARGET_UUID],
    }
    result["passed"] = (
        result["checks"]["writer_ok"]
        and result["checks"]["scan_1_returncode"] == 0
        and result["checks"]["scan_2_returncode"] == 0
        and result["checks"]["scan_1_sequence_hits"] == 0
        and result["checks"]["scan_2_sequence_hits"] == 0
        and result["checks"]["scan_1_post_cleanup_cuda_ok"]
        and not result["checks"]["target_compute_processes_after_scans"]
    )
    return result


def restore(
    evidence: dict[str, Any],
    monitor_before: dict[str, str],
    persistenced_before: str,
    agent_before: str,
    backup_path: Path,
    *,
    modules_touched: bool,
) -> dict[str, Any]:
    restore_actions: dict[str, Any] = {}
    if modules_touched:
        modules = module_state()
        if "nvidia_modeset" not in modules:
            restore_actions["modprobe_nvidia_modeset"] = run(["modprobe", "nvidia_modeset"], timeout=60)
        if "nvidia_drm" not in modules:
            restore_actions["modprobe_nvidia_drm"] = run(["modprobe", "nvidia_drm"], timeout=60)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            dri = sorted(glob.glob("/dev/dri/card*") + glob.glob("/dev/dri/renderD*"))
            modeset_node = Path("/dev/nvidia-modeset").exists()
            if len(dri) >= 8 and modeset_node:
                break
            time.sleep(0.5)
    cdi_result = run(["nvidia-ctk", "cdi", "generate", "--output", str(CDI_PATH)], timeout=90)
    restore_actions["regenerate_cdi"] = cdi_result
    cdi = validate_cdi(drm_loaded=True)
    if not cdi["valid"] and backup_path.exists():
        shutil.copy2(backup_path, CDI_PATH)
        cdi = validate_cdi(drm_loaded=True)
        restore_actions["restored_cdi_backup"] = True
    try:
        restore_actions["persistenced"] = start_persistenced()
    except Exception as error:
        restore_actions["persistenced_error"] = f"{type(error).__name__}: {error}"
    visible = {row["uuid"] for row in gpu_state()["gpus"]}
    expected_uuids = {target["uuid"] for target in TARGETS}
    all_gpus_visible = visible == expected_uuids
    miner_actions: dict[str, Any] = {}
    for target in TARGETS:
        unit = miner_unit(target)
        if target["uuid"] not in visible:
            miner_actions[unit] = {"skipped": "GPU not visible"}
        elif service_active(unit) != "active":
            miner_actions[unit] = run(["systemctl", "start", unit], timeout=120)
        else:
            miner_actions[unit] = {"already_active": True}
    if all_gpus_visible:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if (
                set(pearl_containers()) == expected_pearl_names()
                and {row["gpu_uuid"] for row in compute_processes()} == expected_uuids
                and all(service_active(miner_unit(target)) == "active" for target in TARGETS)
            ):
                break
            time.sleep(1)
    if monitor_before.get("timer") == "active":
        restore_actions["start_monitor_timer"] = run(["systemctl", "start", "coresome-gpu-monitor.timer"], timeout=30)
        restore_actions["refresh_monitor_service"] = run(["systemctl", "start", "coresome-gpu-monitor.service"], timeout=30)
    elif monitor_before.get("service") == "active":
        restore_actions["start_monitor_service"] = run(["systemctl", "start", "coresome-gpu-monitor.service"], timeout=30)
    if agent_before == "active" or service_active("coresome-agent.service") != "active":
        try:
            restore_actions["agent"] = start_agent()
        except Exception as error:
            restore_actions["agent_error"] = f"{type(error).__name__}: {error}"
    time.sleep(15)
    state = gpu_state()
    apps = compute_processes()
    after = {
        "modules": module_state(),
        "module_parameters": module_parameters(),
        "cdi": validate_cdi(drm_loaded=True),
        "gpu_state": state,
        "compute_processes": apps,
        "pearl_containers": pearl_containers(),
        "miner_units": {miner_unit(target): service_active(miner_unit(target)) for target in TARGETS},
        "miner_enabled": {miner_unit(target): service_enabled(miner_unit(target)) for target in TARGETS},
        "agent": service_active("coresome-agent.service"),
        "monitor_timer": service_active("coresome-gpu-monitor.timer"),
        "persistenced": service_active("nvidia-persistenced.service"),
        "kernel_xid_count": kernel_xid_count(),
    }
    checks = {
        "all_four_gpus_visible": len(state["gpus"]) == 4 and {row["uuid"] for row in state["gpus"]} == expected_uuids,
        "four_independent_pearl_containers": set(after["pearl_containers"]) == expected_pearl_names() and len(after["pearl_containers"]) == 4,
        "four_gpu_compute_processes": len(apps) == 4 and {row["gpu_uuid"] for row in apps} == expected_uuids,
        "four_miner_units_active": all(value == "active" for value in after["miner_units"].values()),
        "four_miners_enabled": all(value == "enabled" for value in after["miner_enabled"].values()),
        "all_power_limits_320w": len(state["gpus"]) == 4 and all(
            abs(float(row["power_limit_w"]) - EXPECTED_POWER_LIMIT_W) <= 0.01 for row in state["gpus"]
        ),
        "temperatures_present": len(state["gpus"]) == 4 and all(
            row.get("temperature_c") not in ("", "[N/A]", "N/A") for row in state["gpus"]
        ),
        "agent_active": after["agent"] == "active",
        "monitor_timer_active": after["monitor_timer"] == "active",
        "persistenced_active": after["persistenced"] == "active",
        "modules_restored": all(name in after["modules"] for name in ("nvidia", "nvidia_uvm", "nvidia_modeset", "nvidia_drm")),
        "drm_params_restored": after["module_parameters"].get("nvidia_drm.modeset") in {"Y", "1"}
        and after["module_parameters"].get("nvidia_drm.fbdev") in {"Y", "1"},
        "cdi_restored": after["cdi"]["valid"],
        "no_new_kernel_xid": after["kernel_xid_count"] <= evidence["preflight"]["kernel_xid_count"],
    }
    return {
        "actions": restore_actions,
        "miner_actions": miner_actions,
        "after": after,
        "checks": checks,
        "ok": all(checks.values()),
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

    m1 = secrets.randbits(62) + 1
    m2 = secrets.randbits(62) + 1
    marker_hash = hashlib.sha256(struct.pack("<qq", m1, m2)).hexdigest()
    backup_path = Path(f"/tmp/rig1-stage1-original-cdi-{os.getpid()}.yaml")
    if backup_path.exists():
        raise SystemExit(f"refusing to overwrite existing CDI backup: {backup_path}")
    evidence: dict[str, Any] = {
        "generated_at": now_utc(),
        "host_name": EXPECTED_HOSTNAME,
        "approval_reference": args.approval_reference,
        "execution_mode": "EXECUTE" if args.execute else "DRY_RUN",
        "scope": "Rig 1 only; exact B3 UUID; unload only nvidia_drm and nvidia_modeset; no reboot/BIOS/GRUB/core-driver change",
        "target_uuid": TARGET_UUID,
        "target_bdf": TARGET_BDF,
        "primary_uuid_forbidden": PRIMARY_UUID,
        "hardware_sanitization_proven": False,
        "qualification_classification": "qualified_unsanitized",
        "reset_command": "nvidia-smi --gpu-reset -i " + TARGET_UUID,
        "synthetic_marker_sha256": marker_hash,
        "limitations": [
            "A successful reset and accessible-memory scans do not prove inaccessible or reserved VRAM sanitization.",
            "No reset is attempted on the primary boot-VGA GPU or either other non-target Rig 1 GPU.",
            "Only nvidia_drm and nvidia_modeset may be unloaded; nvidia and nvidia_uvm are never unloaded.",
            "No host reboot, GRUB edit, BIOS edit, driver-version change, PCIe bus reset or forced module removal is permitted.",
        ],
        "stages": {},
    }
    monitor_before: dict[str, str] = {}
    persistenced_before = "inactive"
    agent_before = "inactive"
    modules_touched = False
    maintenance_started = False
    reset_attempted = False
    experiment_outcome = "NOT_RUN"
    exit_code = 0

    try:
        evidence["preflight"] = preflight(args.image_id)
        if not args.execute:
            args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            print(json.dumps({"mode": "DRY_RUN", "host": EXPECTED_HOSTNAME, "target": TARGET_UUID}, sort_keys=True))
            return 0

        started_monotonic = time.monotonic()
        evidence["maintenance_started_at"] = now_utc()
        maintenance_started = True
        monitor_before = {
            "timer": evidence["preflight"]["services"]["monitor_timer"],
            "service": evidence["preflight"]["services"]["monitor_service"],
        }
        persistenced_before = evidence["preflight"]["services"]["persistenced"]
        agent_before = evidence["preflight"]["services"]["agent"]

        shutil.copy2(CDI_PATH, backup_path)
        os.chmod(backup_path, 0o600)
        evidence["original_cdi_backup"] = {
            "path": str(backup_path),
            "sha256": hashlib.sha256(backup_path.read_bytes()).hexdigest(),
            "mode": oct(backup_path.stat().st_mode & 0o777),
        }

        if time.monotonic() - started_monotonic > MAINTENANCE_LIMIT_SECONDS:
            raise TimeoutError("maintenance window limit reached before quiesce")
        evidence["stages"]["stop_monitor"] = stop_monitor()
        evidence["stages"]["stop_agent"] = stop_agent()
        evidence["stages"]["stop_miners"] = stop_miners()
        evidence["stages"]["stop_persistenced"] = stop_persistenced()
        evidence["stages"]["pre_unload_quiescence"] = wait_for_clear_holders(10.0, 40.0)
        evidence["stages"]["pre_unload_drm_clients"] = drm_clients()
        if any(evidence["stages"]["pre_unload_drm_clients"].values()):
            raise RuntimeError("DRM clients remain before module unload")
        if compute_processes() or nvidia_smi_processes():
            raise RuntimeError("GPU processes remain before module unload")

        if time.monotonic() - started_monotonic > MAINTENANCE_LIMIT_SECONDS:
            raise TimeoutError("maintenance window limit reached before module unload")
        evidence["stages"]["modules_before_unload"] = module_state()
        evidence["stages"]["unload_nvidia_drm"] = run(["rmmod", "nvidia_drm"], timeout=60)
        if evidence["stages"]["unload_nvidia_drm"]["returncode"] != 0:
            raise RuntimeError("non-forced rmmod nvidia_drm failed")
        modules_touched = True
        evidence["stages"]["unload_nvidia_modeset"] = run(["rmmod", "nvidia_modeset"], timeout=60)
        if evidence["stages"]["unload_nvidia_modeset"]["returncode"] != 0:
            raise RuntimeError("non-forced rmmod nvidia_modeset failed")

        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if not (glob.glob("/dev/dri/card*") + glob.glob("/dev/dri/renderD*")) and not Path("/dev/nvidia-modeset").exists():
                break
            time.sleep(0.5)
        evidence["stages"]["modules_after_unload"] = module_state()
        evidence["stages"]["device_nodes_after_unload"] = {
            "dri_card_render": sorted(glob.glob("/dev/dri/card*") + glob.glob("/dev/dri/renderD*")),
            "dri_dir_entries": sorted(glob.glob("/dev/dri/*")),
            "nvidia_modeset": Path("/dev/nvidia-modeset").exists(),
            "nvidia_nodes": sorted(glob.glob("/dev/nvidia*")),
        }
        modules_after = evidence["stages"]["modules_after_unload"]
        if "nvidia" not in modules_after or "nvidia_uvm" not in modules_after:
            raise RuntimeError("core CUDA modules were not preserved")
        if "nvidia_drm" in modules_after or "nvidia_modeset" in modules_after:
            raise RuntimeError("display modules are still loaded after unload")
        if evidence["stages"]["device_nodes_after_unload"]["dri_card_render"]:
            raise RuntimeError("DRM card/render device nodes remain after unload")
        evidence["stages"]["gpu_list_after_unload"] = run(["nvidia-smi", "-L"], timeout=30)
        if evidence["stages"]["gpu_list_after_unload"]["returncode"] != 0 or len(evidence["stages"]["gpu_list_after_unload"]["stdout"].splitlines()) != 4:
            raise RuntimeError("CUDA core did not retain all four GPUs after display-module unload")

        if time.monotonic() - started_monotonic > MAINTENANCE_LIMIT_SECONDS:
            raise TimeoutError("maintenance window limit reached before CDI regeneration")
        evidence["stages"]["cdi_generate_unloaded"] = run(
            ["nvidia-ctk", "cdi", "generate", "--output", str(CDI_PATH)], timeout=90
        )
        evidence["stages"]["cdi_after_unload"] = validate_cdi(drm_loaded=False)
        if evidence["stages"]["cdi_generate_unloaded"]["returncode"] != 0 or not evidence["stages"]["cdi_after_unload"]["valid"]:
            raise RuntimeError("CDI regeneration/validation failed after display-module unload")
        evidence["stages"]["post_cdi_quiescence"] = wait_for_clear_holders(5.0, 30.0)
        evidence["stages"]["pre_reset"] = {
            "gpu_state": gpu_state(),
            "compute_processes": compute_processes(),
            "modules": module_state(),
            "holders": fuser_paths(graphics_device_paths()),
            "nvidia_smi_processes": nvidia_smi_processes(),
            "services": {
                "agent": service_active("coresome-agent.service"),
                "monitor_timer": service_active("coresome-gpu-monitor.timer"),
                "monitor_service": service_active("coresome-gpu-monitor.service"),
                "persistenced": service_active("nvidia-persistenced.service"),
            },
            "target_boot_vga": pci_boot_vga(TARGET_BDF),
            "primary_boot_vga": pci_boot_vga(PRIMARY_BDF),
        }
        if evidence["stages"]["pre_reset"]["compute_processes"] or evidence["stages"]["pre_reset"]["nvidia_smi_processes"]:
            raise RuntimeError("GPU clients remain immediately before reset")
        if "active" in evidence["stages"]["pre_reset"]["services"].values():
            raise RuntimeError("a GPU host service restarted before reset")
        evidence["stages"]["pre_reset_quiescence"] = wait_for_clear_holders(5.0, 30.0)

        if time.monotonic() - started_monotonic > MAINTENANCE_LIMIT_SECONDS:
            raise TimeoutError("maintenance window limit reached before GPU reset")
        reset_attempted = True
        evidence["stages"]["reset"] = run(["nvidia-smi", "--gpu-reset", "-i", TARGET_UUID], timeout=120)
        time.sleep(2)
        evidence["stages"]["after_reset"] = {
            "gpu_state": gpu_state(),
            "compute_processes": compute_processes(),
            "kernel_xid_count": kernel_xid_count(),
        }
        evidence["kernel_graphics_events"] = kernel_graphics_events(evidence["maintenance_started_at"])

        if evidence["stages"]["reset"]["returncode"] == 0:
            if len(evidence["stages"]["after_reset"]["gpu_state"]["gpus"]) != 4:
                raise RuntimeError("not all four GPUs are visible after reset")
            if evidence["stages"]["after_reset"]["compute_processes"]:
                raise RuntimeError("unexpected compute processes after reset")
            evidence["stages"]["synthetic_tests"] = synthetic_tests(args.image_id, args.marker_gib, m1, m2, marker_hash)
            evidence["post_synthetic_kernel_graphics_events"] = kernel_graphics_events(
                evidence["maintenance_started_at"]
            )
            if evidence["stages"]["synthetic_tests"]["passed"]:
                experiment_outcome = "RESET_SUCCEEDED_SYNTHETIC_PASSED"
            else:
                experiment_outcome = "RESET_SUCCEEDED_SYNTHETIC_FAILED"
                exit_code = 1
        else:
            experiment_outcome = "RESET_REFUSED"
    except BaseException as error:
        evidence["fatal_error"] = f"{type(error).__name__}: {str(error)[:1600]}"
        experiment_outcome = "ERROR" if reset_attempted else "ERROR_BEFORE_RESET"
        exit_code = 1
    finally:
        try:
            if args.execute and maintenance_started:
                evidence["restore"] = restore(
                    evidence,
                    monitor_before,
                    persistenced_before,
                    agent_before,
                    backup_path,
                    modules_touched=modules_touched,
                )
                restoration_ok = bool(evidence["restore"].get("ok"))
                evidence["restoration_ok"] = restoration_ok
                if not restoration_ok:
                    exit_code = 1
                if reset_attempted and evidence.get("fatal_error"):
                    exit_code = 1
                if experiment_outcome in {"RESET_SUCCEEDED_SYNTHETIC_FAILED", "ERROR", "ERROR_BEFORE_RESET"}:
                    exit_code = 1
            if args.execute and modules_touched:
                evidence["post_restore_cdi_backup_retained"] = backup_path.exists()
        except BaseException as error:
            evidence["restore_error"] = f"{type(error).__name__}: {str(error)[:1600]}"
            exit_code = 1
        evidence["experiment_outcome"] = experiment_outcome
        evidence["reset_attempted"] = reset_attempted
        evidence["completed_at"] = now_utc()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(args.output, 0o600)
        print(json.dumps({
            "output": str(args.output),
            "experiment_outcome": experiment_outcome,
            "restoration_ok": evidence.get("restoration_ok"),
            "exit_code": exit_code,
        }, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
