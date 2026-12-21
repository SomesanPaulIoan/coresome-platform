#!/usr/bin/env python3
"""Read-only Stage 2 headless CUDA infrastructure audit for all four rigs.

This script never unloads modules, stops services, changes boot configuration,
resets GPUs, or writes to the managed hosts. It emits one JSON evidence file.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import json
from pathlib import Path
import subprocess


KEY = Path.home() / ".ssh/pcg-rig-audit-ed25519"
KNOWN_HOSTS = Path.home() / ".ssh/known_hosts"
HOSTS = {
    "rig1": ("ssh", "paul-ioan-somesan-rig-ai-1", "100.121.132.6"),
    "rig2": ("local", "paul-ioan-somesan-rig-ai-2", None),
    "rig3": ("ssh", "paul-ioan-somesan-rig-ai-3", "100.123.210.104"),
    "rig4": ("ssh", "paul-ioan-somesan-rig-ai-4", "100.80.13.40"),
}

REMOTE_CODE = r'''
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess


def run(args, timeout=45):
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
        return {"returncode": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}
    except Exception as error:
        return {"returncode": 124, "stdout": "", "stderr": f"{type(error).__name__}: {error}"}


def read(path, limit=200000):
    try:
        return Path(path).read_text(errors="replace")[:limit].strip()
    except Exception as error:
        return f"<error {type(error).__name__}: {error}>"


def csv_rows(text):
    return [[part.strip() for part in line.split(",")] for line in text.splitlines() if line.strip()]


def path_ancestors(path):
    resolved = os.path.realpath(path)
    parts = resolved.split("/")
    pci = []
    root = None
    for part in parts:
        if re.fullmatch(r"pci[0-9a-fA-F]{4}:[0-9a-fA-F]{2}", part) and root is None:
            root = part
        if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part):
            pci.append(part.lower())
    return {"resolved": resolved, "root_complex": root, "pci_ancestors": pci}


def parse_modules():
    modules = {}
    for line in read("/proc/modules", 500000).splitlines():
        parts = line.split()
        if len(parts) >= 4:
            modules[parts[0]] = {
                "size": parts[1],
                "refcount": int(parts[2]) if parts[2].isdigit() else None,
                "used_by": [] if parts[3] == "-" else parts[3].split(","),
            }
    return modules


def module_inventory(modules):
    wanted = re.compile(r"nvidia|drm|fb|simpledrm|efifb|vesafb|nouveau|vgaarb|i915|amdgpu|radeon", re.I)
    return {name: value for name, value in sorted(modules.items()) if wanted.search(name)}


def module_params():
    values = {}
    for module in ("nvidia", "nvidia_drm", "nvidia_modeset", "nvidia_uvm"):
        base = Path("/sys/module") / module / "parameters"
        if not base.is_dir():
            continue
        selected = {}
        for name in ("modeset", "fbdev", "NVreg_PreserveVideoMemoryAllocations", "NVreg_TemporaryFilePath"):
            path = base / name
            if path.exists():
                selected[name] = read(path, 2000)
        if selected:
            values[module] = selected
    return values


def modprobe_mentions():
    matches = {}
    for root in ("/etc/modprobe.d", "/lib/modprobe.d", "/usr/lib/modprobe.d"):
        for path in sorted(glob.glob(root + "/*.conf")):
            lines = []
            for line in read(path, 30000).splitlines():
                if re.search(r"\b(nvidia|nvidia_drm|nvidia_modeset|nvidia_uvm|nouveau|simpledrm|efifb|vesafb|fbcon)\b", line, re.I):
                    lines.append(line.strip()[:1000])
            if lines:
                matches[path] = lines
    return matches


def udev_nvidia_rules():
    result = {}
    for root in ("/lib/udev/rules.d", "/usr/lib/udev/rules.d", "/etc/udev/rules.d"):
        for path in sorted(glob.glob(root + "/71-nvidia.rules")):
            text = read(path, 50000)
            result[path] = {
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "lines": [line.strip() for line in text.splitlines() if re.search(r"modprobe|nvidia-(drm|modeset|uvm)", line, re.I)],
            }
    return result


def cdi_inventory(expected_gpu_uuids):
    path = Path("/var/run/cdi/nvidia.yaml")
    if not path.exists():
        return {"exists": False}
    text = read(path, 1000000)
    blocks = {}
    all_paths = set()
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
            node = path_match.group(2)
            if indent in (8, 12):
                all_paths.add(node)
            if indent == 12 and current:
                blocks[current].append(node)
    uuid_nodes = {uuid: blocks.get(uuid, []) for uuid in expected_gpu_uuids}
    return {
        "exists": True,
        "mode_owner_size": run(["stat", "-c", "%a %U %G %s", str(path)]).get("stdout"),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "contains_dri": any(p.startswith("/dev/dri/") for p in all_paths),
        "contains_nvidia_modeset": "/dev/nvidia-modeset" in all_paths,
        "device_paths": sorted(all_paths),
        "missing_device_paths": sorted(p for p in all_paths if not Path(p).exists()),
        "uuid_device_nodes": uuid_nodes,
    }


def nvidia_smi_gpus():
    query = (
        "index,uuid,pci.bus_id,name,driver_version,temperature.gpu,power.limit,power.draw,"
        "utilization.gpu,persistence_mode,display_active"
    )
    result = run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"])
    gpus = []
    for row in csv_rows(result["stdout"]):
        if len(row) != 11:
            continue
        bdf_suffix = row[2].split(":", 1)[-1].lower()
        bdf = "0000:" + bdf_suffix if ":" in row[2] else row[2].lower()
        gpus.append({
            "index": row[0], "uuid": row[1], "pci_bdf": bdf, "name": row[3],
            "driver_version": row[4], "temperature_c": row[5], "power_limit_w": row[6],
            "power_draw_w": row[7], "utilization_pct": row[8],
            "persistence_mode": row[9], "display_active": row[10],
        })
    return gpus, result


def pci_display_devices():
    devices = []
    for root in sorted(glob.glob("/sys/bus/pci/devices/*")):
        d = Path(root)
        cls = read(d / "class", 100) if (d / "class").exists() else ""
        if not cls.startswith("0x03"):
            continue
        bdf = d.name
        devices.append({
            "bdf": bdf,
            "class": cls,
            "vendor": read(d / "vendor", 100) if (d / "vendor").exists() else None,
            "device": read(d / "device", 100) if (d / "device").exists() else None,
            "boot_vga": read(d / "boot_vga", 100) if (d / "boot_vga").exists() else None,
            "driver": os.path.basename(os.path.realpath(d / "driver")) if (d / "driver").exists() else None,
            "numa_node": read(d / "numa_node", 100) if (d / "numa_node").exists() else None,
            "reset_method": read(d / "reset_method", 1000) if (d / "reset_method").exists() else None,
            "reset_attr_exists": (d / "reset").exists(),
        })
    return devices


modules = parse_modules()
gpu_rows, smi_result = nvidia_smi_gpus()
display_devices = pci_display_devices()
all_boot = run(["sh", "-c", "lspci -Dnn | grep -E 'VGA compatible controller|3D controller|Display controller'"])
non_nvidia = [d for d in display_devices if str(d.get("vendor")).lower() != "0x10de"]

ancestor_map = {g["pci_bdf"]: path_ancestors(f"/sys/bus/pci/devices/{g['pci_bdf']}") for g in gpu_rows}
for gpu in gpu_rows:
    bdf = gpu["pci_bdf"]
    path = Path("/sys/bus/pci/devices") / bdf
    anc = ancestor_map.get(bdf, {})
    gpu["boot_vga"] = read(path / "boot_vga", 100) if (path / "boot_vga").exists() else None
    gpu["numa_node"] = read(path / "numa_node", 100) if (path / "numa_node").exists() else None
    gpu["current_link_speed"] = read(path / "current_link_speed", 100) if (path / "current_link_speed").exists() else None
    gpu["max_link_speed"] = read(path / "max_link_speed", 100) if (path / "max_link_speed").exists() else None
    gpu["current_link_width"] = read(path / "current_link_width", 100) if (path / "current_link_width").exists() else None
    gpu["max_link_width"] = read(path / "max_link_width", 100) if (path / "max_link_width").exists() else None
    gpu["root_complex"] = anc.get("root_complex")
    gpu["pci_ancestors"] = anc.get("pci_ancestors", [])[:-1] if anc.get("pci_ancestors", []) and anc["pci_ancestors"][-1] == bdf.lower() else anc.get("pci_ancestors", [])
    group_link = path / "iommu_group"
    group = os.path.basename(os.path.realpath(group_link)) if group_link.exists() else None
    gpu["iommu_group"] = group
    gpu["iommu_group_devices"] = sorted(os.path.basename(p) for p in glob.glob(f"/sys/kernel/iommu_groups/{group}/devices/*")) if group else []
    gpu["reset_method"] = read(path / "reset_method", 1000) if (path / "reset_method").exists() else None
    gpu["reset_attr_exists"] = (path / "reset").exists()
    gpu["primary_boot_vga"] = (gpu["boot_vga"] == "1")

for gpu in gpu_rows:
    other_ancestors = set()
    for other in gpu_rows:
        if other["pci_bdf"] != gpu["pci_bdf"]:
            other_ancestors.update(other["pci_ancestors"])
    gpu["shared_pcie_ancestors_with_other_gpus"] = sorted(set(gpu["pci_ancestors"]) & other_ancestors)
    gpu["shared_pcie_root_complex_with_other_gpus"] = sorted(
        other["uuid"] for other in gpu_rows
        if other["pci_bdf"] != gpu["pci_bdf"]
        and gpu.get("root_complex")
        and other.get("root_complex") == gpu.get("root_complex")
    )
    gpu["shared_iommu_group_with_other_gpus"] = any(
        other["iommu_group"] == gpu["iommu_group"] and other["pci_bdf"] != gpu["pci_bdf"]
        for other in gpu_rows
    )

boot_vga_devices = [d for d in display_devices if d.get("boot_vga") == "1"]

framebuffer = {
    "proc_fb": read("/proc/fb", 5000),
    "proc_consoles": read("/proc/consoles", 5000).splitlines(),
    "active_console": read("/sys/class/tty/console/active", 1000),
    "dev_fb": sorted(glob.glob("/dev/fb*")),
    "dev_dri": sorted(glob.glob("/dev/dri/*")),
    "vtconsoles": [],
}
for path in sorted(glob.glob("/sys/class/vtconsole/vtcon*")):
    framebuffer["vtconsoles"].append({"path": path, "name": read(path + "/name", 2000), "bind": read(path + "/bind", 100)})

kernel = run(["uname", "-r"])["stdout"]
config_path = f"/boot/config-{kernel}"
config_options = {}
if Path(config_path).exists():
    wanted = re.compile(r"^(CONFIG_(DRM_SIMPLEDRM|FRAMEBUFFER_CONSOLE|VT_CONSOLE|VGA_ARB|DRM_FBDEV_EMULATION|DRM|FB)=)")
    for line in read(config_path, 500000).splitlines():
        if wanted.search(line):
            key, value = line.split("=", 1)
            config_options[key] = value

serial_lines = run(["sh", "-c", "journalctl -k -b --no-pager -o cat | grep -E 'ttyS[0-9]+ at I/O|Console: switching|console \\[' | head -n 80"]).get("stdout", "").splitlines()
serial_getty = run(["sh", "-c", "systemctl list-units --all --plain --no-legend 'serial-getty@*' | awk '$2==\"loaded\" && $3==\"active\" {print $1}'"]).get("stdout", "").splitlines()

drm_clients = {}
for path in sorted(glob.glob("/sys/kernel/debug/dri/*/clients")):
    lines = [line for line in read(path, 50000).splitlines() if line.strip()]
    drm_clients[path] = lines[1:] if lines and lines[0].startswith("command") else lines

process_holders = []
for proc in glob.glob("/proc/[0-9]*"):
    comm = read(proc + "/comm", 200)
    for fd in glob.glob(proc + "/fd/*"):
        try:
            target = os.readlink(fd)
        except Exception:
            continue
        if target.startswith(("/dev/nvidia", "/dev/dri/", "/dev/fb")):
            process_holders.append({"pid": os.path.basename(proc), "comm": comm, "target": target})
            break

containers = []
docker = run(["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}"])
for line in docker.get("stdout", "").splitlines():
    parts = line.split("|", 2)
    if len(parts) == 3 and parts[1].startswith("coresome-pearl-"):
        containers.append({"id": parts[0], "name": parts[1], "image": parts[2]})

compute_apps = []
for row in csv_rows(run(["nvidia-smi", "--query-compute-apps=pid,process_name,gpu_uuid,used_memory", "--format=csv,noheader,nounits"]).get("stdout", "")):
    if len(row) == 4:
        compute_apps.append({"pid": row[0], "process_name": row[1], "gpu_uuid": row[2], "used_memory_mib": row[3]})

services = {}
for unit in (
    "coresome-agent.service", "nvidia-persistenced.service",
    "coresome-gpu-monitor.timer", "docker.service", "ssh.service", "tailscaled.service",
):
    services[unit] = {
        "active": run(["systemctl", "is-active", unit]).get("stdout") or "inactive",
        "enabled": run(["systemctl", "is-enabled", unit]).get("stdout") or "disabled",
    }
active_miners = run(["sh", "-c", "systemctl list-units --all --plain --no-legend 'coresome-miner@*.service' | awk '$3==\"active\" {print $1}'"]).get("stdout", "").splitlines()

deps = {}
for module in ("nvidia", "nvidia_uvm", "nvidia_modeset", "nvidia_drm"):
    deps[module] = run(["modinfo", "-F", "depends", module]).get("stdout", "")

dmi = {}
for key in ("sys_vendor", "product_name", "board_vendor", "board_name", "board_version", "bios_vendor", "bios_version", "bios_date", "chassis_type"):
    path = Path("/sys/class/dmi/id") / key
    if path.exists():
        dmi[key] = read(path, 1000)

cdi = cdi_inventory([g["uuid"] for g in gpu_rows])
cdi_units = run(["systemctl", "cat", "nvidia-cdi-refresh.path", "nvidia-cdi-refresh.service"])

all_gpus_display_disabled = all(str(g.get("display_active", "")).lower() == "disabled" for g in gpu_rows)
current_headless = (
    "nvidia_drm" not in modules
    and "nvidia_modeset" not in modules
    and not framebuffer["proc_fb"]
    and not framebuffer["dev_fb"]
    and not cdi.get("contains_dri", False)
)

print(json.dumps({
    "hostname": socket.gethostname(),
    "kernel": kernel,
    "dmi": dmi,
    "gpu_rows": gpu_rows,
    "nvidia_smi_query": smi_result,
    "pci_display_devices": display_devices,
    "lspci_display_lines": all_boot.get("stdout", "").splitlines(),
    "non_nvidia_display_devices": non_nvidia,
    "boot_vga_devices": boot_vga_devices,
    "modules": module_inventory(modules),
    "nvidia_module_dependencies": deps,
    "module_parameters": module_params(),
    "modprobe_mentions": modprobe_mentions(),
    "udev_nvidia_rules": udev_nvidia_rules(),
    "framebuffer_console": framebuffer,
    "kernel_config": config_options,
    "drm_clients": drm_clients,
    "process_gpu_fds": process_holders,
    "cdi": cdi,
    "cdi_units": cdi_units,
    "services": services,
    "active_miners": active_miners,
    "containers": containers,
    "compute_apps": compute_apps,
    "serial_recovery": {
        "ttyS0_present": Path("/dev/ttyS0").exists(),
        "ttyS1_present": Path("/dev/ttyS1").exists(),
        "boot_uart_lines": serial_lines,
        "active_serial_getty": serial_getty,
        "ipmi_device_nodes": sorted(glob.glob("/dev/ipmi*")),
        "ipmitool": shutil.which("ipmitool"),
    },
    "headless_assessment": {
        "gpu_count": len(gpu_rows),
        "all_gpus_display_disabled": all_gpus_display_disabled,
        "nvidia_drm_loaded": "nvidia_drm" in modules,
        "nvidia_modeset_loaded": "nvidia_modeset" in modules,
        "nvidia_uvm_depends_only_nvidia": set(filter(None, deps.get("nvidia_uvm", "").split(","))) <= {"nvidia"},
        "nvidia_drm_modeset": module_params().get("nvidia_drm", {}).get("modeset"),
        "nvidia_drm_fbdev": module_params().get("nvidia_drm", {}).get("fbdev"),
        "dri_nodes_present": bool(framebuffer["dev_dri"]),
        "fb_nodes_present": bool(framebuffer["dev_fb"]),
        "current_boot_fully_headless": current_headless,
        "cuda_can_keep_nvidia_and_nvidia_uvm_without_display_modules": ("nvidia" in modules and "nvidia_uvm" in modules and deps.get("nvidia_uvm", "") in {"", "nvidia"}),
        "requires_stage2_host_canary": True,
        "reason": "Disabling only the optional NVIDIA display/KMS modules preserves nvidia/nvidia_uvm, but boot-time simpledrm/fbcon removal, CDI regeneration and all-workload compatibility require a one-shot host canary.",
    },
}, indent=2, sort_keys=True))
'''


def capture(rig: str, spec: tuple[str, str, str | None]) -> tuple[str, dict]:
    mode, user, host = spec
    if mode == "local":
        command = ["sudo", "python3", "-"]
    else:
        command = [
            "ssh", "-i", str(KEY), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={KNOWN_HOSTS}",
            f"{user}@{host}", "sudo python3 -",
        ]
    process = subprocess.run(
        command,
        input=REMOTE_CODE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
        check=False,
    )
    if process.returncode != 0:
        return rig, {"error": f"audit command returncode {process.returncode}: {process.stderr[-800:]}"}
    try:
        return rig, json.loads(process.stdout)
    except Exception as error:
        return rig, {"error": f"invalid host JSON: {error}", "stdout_tail": process.stdout[-800:]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rigs = dict(pool.map(lambda item: capture(*item), HOSTS.items()))
    output = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "scope": "Read-only Stage 2 headless CUDA infrastructure audit across all four physical rigs; no production mutation performed.",
        "mutations_performed": False,
        "rigs": rigs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "rigs": list(rigs), "errors": {r: v.get("error") for r, v in rigs.items() if v.get("error")}}, sort_keys=True))
    return 0 if not any(v.get("error") for v in rigs.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
