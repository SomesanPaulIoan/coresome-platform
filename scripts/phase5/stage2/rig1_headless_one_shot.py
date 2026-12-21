#!/usr/bin/env python3
"""Render a reversible Rig 1 one-shot headless boot bundle without applying it."""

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


EXPECTED_HOST = "paul-ioan-somesan-rig-ai-1"
EXPECTED_KERNEL = "6.8.0-155-generic"
ENTRY_ID = "coresome-headless-canary"
ENTRY_TITLE = "Coresome Rig 1 headless canary"
GRUB_SOURCE = Path("/etc/grub.d/41_coresome_headless_canary")
GRUB_DEST = Path("/boot/grub/grub.cfg")
GRUBENV = Path("/boot/grub/grubenv")
MODPROBE_DROPIN = Path("/etc/modprobe.d/99-coresome-headless.conf")
CDI_SCRIPT_DEST = Path("/usr/local/sbin/coresome-headless-cdi-refresh")
CDI_SERVICE_DROPIN = Path("/etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf")
DOCKER_DROPIN = Path("/etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf")
HEADLESS_ARGS = (
    "module_blacklist=nvidia_modeset,nvidia_drm",
    "initcall_blacklist=simpledrm_platform_driver_init",
    "console=ttyS0,115200n8",
)
REPO_STAGE2_DIR = Path(__file__).resolve().parent


def run(args: list[str], timeout: int = 30) -> dict[str, Any]:
    process = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {"returncode": process.returncode, "stdout": process.stdout.strip(), "stderr": process.stderr.strip()}


def read_text(path: Path, limit: int = 200000) -> str:
    return path.read_text(errors="replace")[:limit].strip()


def render() -> dict[str, Any]:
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
    boot_find = run(["findmnt", "-no", "UUID", "/boot"])
    boot_uuid = boot_find["stdout"].strip()
    if boot_find["returncode"] != 0 or not re.fullmatch(r"[0-9a-fA-F-]{36}", boot_uuid):
        raise RuntimeError(f"unable to resolve /boot UUID: {boot_find}")
    root_find = run(["findmnt", "-no", "SOURCE", "/"])
    root_source = root_find["stdout"].strip()
    if root_find["returncode"] != 0 or not root_source.startswith("/dev/"):
        raise RuntimeError(f"unable to resolve root source: {root_find}")
    if not Path("/dev/ttyS0").exists():
        raise RuntimeError("/dev/ttyS0 is absent")
    if not Path("/sys/module/kernel/parameters/module_blacklist").exists():
        raise RuntimeError("kernel module_blacklist parameter is unavailable")
    symbols = run(["sh", "-c", "grep -w simpledrm_platform_driver_init /proc/kallsyms | head -n 1"])["stdout"]
    if not symbols:
        raise RuntimeError("simpledrm_platform_driver_init symbol is unavailable")

    current_cmdline = shlex.split(read_text(Path("/proc/cmdline")))
    preserved = [
        token for token in current_cmdline
        if not token.startswith("BOOT_IMAGE=")
        and not token.startswith("module_blacklist=")
        and not token.startswith("initcall_blacklist=")
        and not token.startswith("console=")
    ]
    if not any(token.startswith("root=") for token in preserved):
        raise RuntimeError("current kernel command line has no root= argument")
    boot_args = preserved + list(HEADLESS_ARGS)
    boot_arg_text = " ".join(boot_args)

    grub_script = f'''#!/bin/sh
# Generated for Coresome Rig 1 Stage 2; not applied by the renderer.
exec tail -n +3 "$0"
menuentry '{ENTRY_TITLE}' --id '{ENTRY_ID}' --class ubuntu --class gnu-linux --class gnu --class os {{
    insmod gzio
    if [ x$grub_platform = xxen ]; then insmod xzio; insmod lzopio; fi
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root {boot_uuid}
    linux /vmlinuz-{kernel} {boot_arg_text}
    initrd /initrd.img-{kernel}
}}
'''

    rendered_now = datetime.datetime.now(datetime.timezone.utc)
    backup_dir = f"/var/backups/coresome/stage2-rig1-{rendered_now.strftime('%Y%m%dT%H%M%SZ')}"
    apply_commands = [
        f"sudo install -d -m 0700 {backup_dir}",
        f"sudo cp -a /etc/default/grub /etc/grub.d /boot/grub/grub.cfg /boot/grub/grubenv /var/run/cdi/nvidia.yaml {backup_dir}/",
        "sudo install -D -m 0755 /tmp/coresome-stage2-rig1/files/coresome-headless-cdi-refresh.py /usr/local/sbin/coresome-headless-cdi-refresh",
        "sudo install -D -m 0644 /tmp/coresome-stage2-rig1/files/systemd/nvidia-cdi-refresh.service.d-20-coresome-headless-cdi.conf /etc/systemd/system/nvidia-cdi-refresh.service.d/20-coresome-headless-cdi.conf",
        "sudo install -D -m 0644 /tmp/coresome-stage2-rig1/files/systemd/docker.service.d-20-coresome-headless-cdi.conf /etc/systemd/system/docker.service.d/20-coresome-headless-cdi.conf",
        "sudo install -D -m 0755 /tmp/coresome-stage2-rig1/grub.d/41_coresome_headless_canary /etc/grub.d/41_coresome_headless_canary",
        "sudo systemctl daemon-reload",
        "sudo update-grub",
        "sudo grub-reboot coresome-headless-canary",
    ]
    rollback_commands = [
        "sudo grub-editenv /boot/grub/grubenv unset next_entry",
        "sudo test ! -e /etc/grub.d/41_coresome_headless_canary || sudo unlink /etc/grub.d/41_coresome_headless_canary",
        "sudo update-grub",
        "# If the persistent module-policy drop-in was installed after acceptance:",
        "sudo test ! -e /etc/modprobe.d/99-coresome-headless.conf || sudo unlink /etc/modprobe.d/99-coresome-headless.conf",
        "# Optional full rollback of the mode-aware CDI refresh wrapper and drop-ins:",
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
        "boot_partition_uuid": boot_uuid,
        "current_cmdline": current_cmdline,
        "headless_boot_args": boot_args,
        "headless_module_policy": {
            "kernel_module_blacklist": ["nvidia_modeset", "nvidia_drm"],
            "preserved_modules": ["nvidia", "nvidia_uvm"],
            "simpledrm_initcall_blacklist": "simpledrm_platform_driver_init",
            "console": "ttyS0,115200n8",
        },
        "grub_script": grub_script,
        "grub_entry_id": ENTRY_ID,
        "grub_custom_path": str(GRUB_SOURCE),
        "grub_cfg_path": str(GRUB_DEST),
        "grubenv_path": str(GRUBENV),
        "modprobe_dropin_path": str(MODPROBE_DROPIN),
        "cdi_script_path": str(CDI_SCRIPT_DEST),
        "cdi_service_dropin_path": str(CDI_SERVICE_DROPIN),
        "docker_dropin_path": str(DOCKER_DROPIN),
        "backup_dir": backup_dir,
        "apply_commands_after_explicit_approval": apply_commands,
        "one_shot_selection_command": "sudo grub-reboot coresome-headless-canary",
        "do_not_reboot_automatically": True,
        "rollback_commands": rollback_commands,
        "serial_recovery": {
            "ttyS0_present": True,
            "ttyS1_present": Path("/dev/ttyS1").exists(),
            "active_serial_getty": run(["systemctl", "is-active", "serial-getty@ttyS0.service"])["stdout"] or "inactive",
            "software_physical_confirmation": False,
            "execution_gate": "Operator must verify a physical COM1/serial console or physical KVM/monitor before installing or rebooting the one-shot entry; Rig 1 has no BMC/IPMI.",
        },
        "post_boot_verification_required": [
            "lsmod shows nvidia and nvidia_uvm, and no nvidia_drm or nvidia_modeset",
            "nvidia-smi -L lists exactly the four expected Rig 1 UUIDs",
            "/proc/fb is empty and no /dev/dri/card* or /dev/dri/renderD* nodes exist for NVIDIA",
            "nvidia-cdi-refresh.service succeeds and CDI contains exact UUID to /dev/nvidiaN mappings with no /dev/dri or /dev/nvidia-modeset",
            "Docker exact-CDI synthetic CUDA container succeeds",
            "SSH and Tailscale return, and the serial console or physical access path is usable",
            "four independent Pearl miners are active at 320 W with zero Xid",
        ],
        "persistent_module_policy_status": "prepared but not installed; one-shot kernel module_blacklist is the initial test mechanism",
        "production_changes_performed": False,
    }


def write_bundle(bundle_dir: Path, rendered: dict[str, Any]) -> None:
    if bundle_dir.exists():
        raise RuntimeError(f"refusing to overwrite existing bundle directory: {bundle_dir}")
    (bundle_dir / "grub.d").mkdir(parents=True)
    (bundle_dir / "files" / "systemd").mkdir(parents=True)
    (bundle_dir / "grub.d/41_coresome_headless_canary").write_text(rendered["grub_script"], encoding="utf-8")
    shutil.copy2(REPO_STAGE2_DIR / "headless_cdi_refresh.py", bundle_dir / "files/coresome-headless-cdi-refresh.py")
    shutil.copy2(REPO_STAGE2_DIR / "files/99-coresome-headless.conf", bundle_dir / "files/99-coresome-headless.conf")
    shutil.copy2(
        REPO_STAGE2_DIR / "files/nvidia-cdi-refresh.service.d-20-coresome-headless.conf",
        bundle_dir / "files/systemd/nvidia-cdi-refresh.service.d-20-coresome-headless-cdi.conf",
    )
    shutil.copy2(
        REPO_STAGE2_DIR / "files/docker.service.d-20-coresome-headless-cdi.conf",
        bundle_dir / "files/systemd/docker.service.d-20-coresome-headless-cdi.conf",
    )
    (bundle_dir / "apply-after-approval.txt").write_text("\n".join(rendered["apply_commands_after_explicit_approval"]) + "\n", encoding="utf-8")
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
    args = parser.parse_args()
    rendered = render()
    if args.bundle_dir:
        write_bundle(args.bundle_dir, rendered)
    if args.output:
        args.output.write_text(json.dumps(rendered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "host": rendered["host"],
        "kernel": rendered["kernel"],
        "entry_id": rendered["grub_entry_id"],
        "boot_args": rendered["headless_boot_args"],
        "production_changes_performed": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
