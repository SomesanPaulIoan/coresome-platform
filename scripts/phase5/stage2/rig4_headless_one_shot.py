#!/usr/bin/env python3
"""Render a reversible Rig 4 one-shot headless boot bundle without applying it."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
from typing import Any


EXPECTED_HOST = "paul-ioan-somesan-rig-ai-4"
EXPECTED_KERNEL = "6.8.0-155-generic"
ENTRY_ID = "coresome-rig4-headless-canary"
ENTRY_TITLE = "Coresome Rig 4 headless canary"
GRUB_SOURCE = Path("/etc/grub.d/41_coresome_rig4_headless_canary")
GRUB_DEST = Path("/boot/grub/grub.cfg")
GRUBENV = Path("/boot/grub/grubenv")
MODPROBE_DROPIN = Path("/etc/modprobe.d/99-coresome-headless.conf")
CDI_SCRIPT_DEST = Path("/usr/local/sbin/coresome-headless-cdi-refresh")
CDI_SERVICE_DROPIN = Path("/etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf")
DOCKER_DROPIN = Path("/etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf")
MODULE_BLACKLIST = "nvidia_modeset,nvidia_drm"
EXPECTED_GPU_UUIDS = (
    "GPU-771d085f-6921-12e9-2f44-df31e78fdec8",
    "GPU-56ecb253-e236-149b-015c-315783c66531",
    "GPU-14adb696-1c6e-c7a8-e4f1-306bfb82118a",
    "GPU-bb8fe53c-aa4c-5a3d-ffa6-0377b25d678c",
    "GPU-665ab39b-4d12-ebd5-ebe4-08920b21dbc7",
)
REPO_STAGE2_DIR = Path(__file__).resolve().parent


def run(args: list[str], timeout: int = 30) -> dict[str, Any]:
    process = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
    return {"returncode": process.returncode, "stdout": process.stdout.strip(), "stderr": process.stderr.strip()}


def read_text(path: Path, limit: int = 200000) -> str:
    return path.read_text(errors="replace")[:limit].strip()


def parse_kv(text: str) -> dict[str, str]:
    values = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            values[key.strip()] = value.strip()
    return values


def bmc_preflight() -> dict[str, Any]:
    if not Path("/dev/ipmi0").exists():
        return {"inband_kcs": False, "remote_lan_configured": False, "enabled_ipmi_users": 0, "remote_console_verified": False}
    lan_channels = []
    for channel in (1, 8):
        result = run(["ipmitool", "lan", "print", str(channel)])
        values = parse_kv(result["stdout"])
        ip = values.get("IP Address", "")
        configured = bool(ip and ip != "0.0.0.0" and result["returncode"] == 0)
        lan_channels.append({"channel": channel, "configured": configured, "gateway_configured": bool(values.get("Default Gateway IP") not in (None, "", "0.0.0.0"))})
    users = run(["ipmitool", "user", "list", "1"])
    enabled_users = 0
    enabled_admins = 0
    for line in users["stdout"].splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].isdigit():
            enabled = parts[2].lower() in {"true", "yes"}
            privilege = parts[-1].lower()
            if enabled:
                enabled_users += 1
                if privilege in {"administrator", "admin"}:
                    enabled_admins += 1
    sol = run(["ipmitool", "sol", "info", "1"])
    sol_values = parse_kv(sol["stdout"])
    return {
        "inband_kcs": True,
        "inband_chassis_power_on": "is on" in run(["ipmitool", "chassis", "power", "status"])["stdout"].lower(),
        "sol_enabled": sol_values.get("Enabled") == "true",
        "remote_lan_channels": lan_channels,
        "remote_lan_configured": any(row["configured"] for row in lan_channels),
        "enabled_ipmi_users": enabled_users,
        "enabled_ipmi_admins": enabled_admins,
        "remote_console_verified": False,
        "reason_remote_not_verified": "No BMC LAN address, gateway or enabled administrator account is configured; in-band KCS/SOL cannot provide recovery during a failed reboot.",
    }


def render(bmc_recovery_confirmed: bool) -> dict[str, Any]:
    host = socket.gethostname()
    if host != EXPECTED_HOST:
        raise RuntimeError(f"refusing to render on unexpected host {host!r}")
    kernel = run(["uname", "-r"])["stdout"]
    if kernel != EXPECTED_KERNEL:
        raise RuntimeError(f"unexpected kernel {kernel!r}; expected {EXPECTED_KERNEL!r}")
    vmlinuz = Path(f"/boot/vmlinuz-{kernel}")
    initrd = Path(f"/boot/initrd.img-{kernel}")
    if not vmlinuz.is_file() or not initrd.is_file():
        raise RuntimeError("current kernel or initrd image is missing from /boot")
    ast_loaded = any(line.startswith("ast ") for line in read_text(Path("/proc/modules"), 500000).splitlines())
    proc_fb = read_text(Path("/proc/fb"), 5000)
    if not ast_loaded or "astdrmfb" not in proc_fb:
        raise RuntimeError(f"ASPEED graphics baseline is not present: ast_loaded={ast_loaded} proc_fb={proc_fb!r}")
    current_cmdline = shlex.split(read_text(Path("/proc/cmdline")))
    existing_blacklists = [token.split("=", 1)[1] for token in current_cmdline if token.startswith("module_blacklist=")]
    forbidden = {"nvidia", "nvidia_uvm", "ecc", "ast"}
    for value in existing_blacklists:
        if forbidden & set(value.split(",")):
            raise RuntimeError("current module_blacklist unexpectedly blocks a required module")
    preserved = [
        token for token in current_cmdline
        if not token.startswith("BOOT_IMAGE=") and not token.startswith("module_blacklist=")
    ]
    if not any(token.startswith("root=") for token in preserved):
        raise RuntimeError("current kernel command line has no root= argument")
    boot_args = preserved + [f"module_blacklist={MODULE_BLACKLIST}"]

    # Rig 4 keeps /boot on the root filesystem; the search UUID is therefore
    # the root filesystem UUID and GRUB paths include /boot/.
    root_find = run(["findmnt", "-no", "SOURCE,UUID", "/"])
    root_parts = root_find["stdout"].split()
    if root_find["returncode"] != 0 or len(root_parts) != 2 or not re.fullmatch(r"[0-9a-fA-F-]{36}", root_parts[1]):
        raise RuntimeError(f"unable to resolve root filesystem UUID: {root_find}")
    root_source, root_uuid = root_parts
    boot_find = run(["findmnt", "-no", "UUID", "/boot"])
    if boot_find["returncode"] == 0 and boot_find["stdout"].strip():
        # Renderer remains safe if the layout later changes to a separate /boot.
        search_uuid = boot_find["stdout"].strip()
        kernel_path = f"/vmlinuz-{kernel}"
        initrd_path = f"/initrd.img-{kernel}"
        boot_on_root = False
    else:
        search_uuid = root_uuid
        kernel_path = f"/boot/vmlinuz-{kernel}"
        initrd_path = f"/boot/initrd.img-{kernel}"
        boot_on_root = True

    grub_script = f'''#!/bin/sh
# Generated for Coresome Rig 4 Stage 2; not applied by the renderer.
exec tail -n +3 "$0"
menuentry '{ENTRY_TITLE}' --id '{ENTRY_ID}' --class ubuntu --class gnu-linux --class gnu --class os {{
    insmod gzio
    if [ x$grub_platform = xxen ]; then insmod xzio; insmod lzopio; fi
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root {search_uuid}
    linux {kernel_path} {' '.join(boot_args)}
    initrd {initrd_path}
}}
'''

    rendered_now = datetime.datetime.now(datetime.timezone.utc)
    backup_dir = f"/var/backups/coresome/stage2-rig4-{rendered_now.strftime('%Y%m%dT%H%M%SZ')}"
    prepared_apply_commands = [
        f"sudo install -d -m 0700 {backup_dir}",
        f"sudo cp -a /etc/default/grub /etc/grub.d /boot/grub/grub.cfg /boot/grub/grubenv /var/run/cdi/nvidia.yaml {backup_dir}/",
        "sudo install -D -m 0755 /tmp/coresome-stage2-rig4/files/coresome-headless-cdi-refresh.py /usr/local/sbin/coresome-headless-cdi-refresh",
        "sudo install -D -m 0644 /tmp/coresome-stage2-rig4/files/systemd/nvidia-cdi-refresh.service.d-20-coresome-headless-cdi.conf /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf",
        "sudo install -D -m 0644 /tmp/coresome-stage2-rig4/files/systemd/docker.service.d-20-coresome-headless-cdi.conf /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf",
        "sudo install -D -m 0755 /tmp/coresome-stage2-rig4/grub.d/41_coresome_rig4_headless_canary /etc/grub.d/41_coresome_rig4_headless_canary",
        "sudo systemctl daemon-reload",
        "sudo systemctl restart nvidia-cdi-refresh.service",
        "sudo update-grub",
        f"sudo grub-reboot {ENTRY_ID}",
    ]
    apply_commands = list(prepared_apply_commands) if bmc_recovery_confirmed else []
    rollback_commands = [
        "sudo grub-editenv /boot/grub/grubenv unset next_entry",
        f"sudo test ! -e {GRUB_SOURCE} || sudo unlink {GRUB_SOURCE}",
        "sudo update-grub",
        "sudo test ! -e /etc/modprobe.d/99-coresome-headless.conf || sudo unlink /etc/modprobe.d/99-coresome-headless.conf",
        "sudo test ! -e /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf || sudo unlink /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf",
        "sudo test ! -e /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf || sudo unlink /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf",
        "sudo test ! -e /usr/local/sbin/coresome-headless-cdi-refresh || sudo unlink /usr/local/sbin/coresome-headless-cdi-refresh",
        "sudo systemctl daemon-reload",
        f"# Emergency fallback: restore the saved boot files from {backup_dir} only after review",
    ]
    return {
        "rendered_at": rendered_now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "host": host,
        "kernel": kernel,
        "root_source": root_source,
        "root_uuid": root_uuid,
        "search_uuid": search_uuid,
        "boot_on_root": boot_on_root,
        "current_cmdline": current_cmdline,
        "headless_boot_args": boot_args,
        "headless_module_policy": {
            "kernel_module_blacklist": ["nvidia_modeset", "nvidia_drm"],
            "preserved_modules": ["nvidia", "nvidia_uvm", "ecc", "ast", "simpledrm"],
            "aspeed_framebuffer_preserved": True,
            "simpledrm_disabled": False,
            "nomodeset_used": False,
        },
        "grub_script": grub_script,
        "grub_entry_id": ENTRY_ID,
        "grub_custom_path": str(GRUB_SOURCE),
        "apply_commands_after_explicit_approval": apply_commands,
        "prepared_apply_commands_after_bmc_and_owner_approval": prepared_apply_commands,
        "one_shot_selection_command": f"sudo grub-reboot {ENTRY_ID}",
        "do_not_reboot_automatically": True,
        "rollback_commands": rollback_commands,
        "bmc_recovery_preflight": bmc_preflight(),
        "bmc_recovery_confirmed_by_operator": bmc_recovery_confirmed,
        "recovery_gate_passed": bool(bmc_recovery_confirmed),
        "execution_blocked_before_reboot": not bmc_recovery_confirmed,
        "post_boot_verification_required": [
            "ASPEED ast module and astdrmfb remain active; /proc/fb still shows astdrmfb and default tty0 console remains usable",
            "nvidia, ecc and nvidia_uvm remain loaded; nvidia_drm and nvidia_modeset are absent",
            "nvidia-smi -L lists exactly the five expected RTX 5080 UUIDs",
            "headless CDI contains exact UUID to /dev/nvidiaN mappings with no /dev/dri or /dev/nvidia-modeset entries",
            "Docker exact-CDI CUDA check succeeds and five independent Pearl miners remain active at 320 W",
            "zero new Xid; SSH, Tailscale, BMC remote console and all production websites remain healthy",
            "require_same_numa=1 remains enforced on RTX 5080 workflows",
        ],
        "persistent_module_policy_status": "prepared but not installed; one-shot kernel module_blacklist is the initial test mechanism",
        "production_changes_performed": False,
    }


def write_bundle(bundle_dir: Path, rendered: dict[str, Any]) -> None:
    if bundle_dir.exists():
        raise RuntimeError(f"refusing to overwrite existing bundle directory: {bundle_dir}")
    (bundle_dir / "grub.d").mkdir(parents=True)
    (bundle_dir / "files" / "systemd").mkdir(parents=True)
    (bundle_dir / "grub.d/41_coresome_rig4_headless_canary").write_text(rendered["grub_script"], encoding="utf-8")
    shutil.copy2(REPO_STAGE2_DIR / "headless_cdi_refresh.py", bundle_dir / "files/coresome-headless-cdi-refresh.py")
    shutil.copy2(REPO_STAGE2_DIR / "files/99-coresome-headless.conf", bundle_dir / "files/99-coresome-headless.conf")
    shutil.copy2(REPO_STAGE2_DIR / "files/nvidia-cdi-refresh.service.d-20-coresome-headless.conf", bundle_dir / "files/systemd/nvidia-cdi-refresh.service.d-20-coresome-headless-cdi.conf")
    shutil.copy2(REPO_STAGE2_DIR / "files/docker.service.d-20-coresome-headless-cdi.conf", bundle_dir / "files/systemd/docker.service.d-20-coresome-headless-cdi.conf")
    if rendered["recovery_gate_passed"]:
        apply_text = "\n".join(rendered["apply_commands_after_explicit_approval"])
    else:
        apply_text = (
            "BLOCKED — DO NOT EXECUTE.\n"
            "Actual remote BMC console recovery has not been verified.\n"
            "Configure and test BMC LAN/administrator/remote console access, rerun the renderer with --bmc-recovery-confirmed after owner verification, and obtain explicit reboot approval.\n"
        )
    (bundle_dir / "apply-after-approval.txt").write_text(apply_text.rstrip() + "\n", encoding="utf-8")
    (bundle_dir / "rollback.txt").write_text("\n".join(rendered["rollback_commands"]) + "\n", encoding="utf-8")
    manifest = dict(rendered)
    manifest["bundle_file_sha256"] = {
        str(path.relative_to(bundle_dir)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(bundle_dir.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    (bundle_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--bmc-recovery-confirmed", action="store_true")
    args = parser.parse_args()
    rendered = render(args.bmc_recovery_confirmed)
    if args.bundle_dir:
        write_bundle(args.bundle_dir, rendered)
    if args.output:
        args.output.write_text(json.dumps(rendered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "host": rendered["host"],
        "kernel": rendered["kernel"],
        "entry_id": rendered["grub_entry_id"],
        "boot_args": rendered["headless_boot_args"],
        "recovery_gate_passed": rendered["recovery_gate_passed"],
        "production_changes_performed": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
