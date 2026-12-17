#!/usr/bin/env python3
"""Authorized in-container security probe for Coresome native Docker."""

from __future__ import annotations

import argparse
import ctypes
import errno
import json
import os
import socket
import stat
from pathlib import Path


CAPABILITY_NAMES = [
    "CHOWN",
    "DAC_OVERRIDE",
    "DAC_READ_SEARCH",
    "FOWNER",
    "FSETID",
    "KILL",
    "SETGID",
    "SETUID",
    "SETPCAP",
    "LINUX_IMMUTABLE",
    "NET_BIND_SERVICE",
    "NET_BROADCAST",
    "NET_ADMIN",
    "NET_RAW",
    "IPC_LOCK",
    "IPC_OWNER",
    "SYS_MODULE",
    "SYS_RAWIO",
    "SYS_CHROOT",
    "SYS_PTRACE",
    "SYS_PACCT",
    "SYS_ADMIN",
    "SYS_BOOT",
    "SYS_NICE",
    "SYS_RESOURCE",
    "SYS_TIME",
    "SYS_TTY_CONFIG",
    "MKNOD",
    "LEASE",
    "AUDIT_WRITE",
    "AUDIT_CONTROL",
    "SETFCAP",
    "MAC_OVERRIDE",
    "MAC_ADMIN",
    "SYSLOG",
    "WAKE_ALARM",
    "BLOCK_SUSPEND",
    "AUDIT_READ",
    "PERFMON",
    "BPF",
    "CHECKPOINT_RESTORE",
]


def proc_status() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            values[key] = value.strip()
    return values


def capabilities(mask_text: str) -> list[str]:
    mask = int(mask_text, 16)
    return [
        f"CAP_{name}"
        for bit, name in enumerate(CAPABILITY_NAMES)
        if mask & (1 << bit)
    ]


def read_optional(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def probe_write(path: str) -> dict[str, object]:
    try:
        Path(path).write_text("coresome-security-probe\n", encoding="utf-8")
        return {"blocked": False, "error": None}
    except OSError as error:
        return {"blocked": True, "error": error.__class__.__name__, "errno": error.errno}


def cuda_identity() -> dict[str, object]:
    try:
        cuda = ctypes.CDLL("libcuda.so.1")
        result = cuda.cuInit(0)
        if result != 0:
            raise RuntimeError(f"cuInit returned {result}")
        count = ctypes.c_int()
        result = cuda.cuDeviceGetCount(ctypes.byref(count))
        if result != 0:
            raise RuntimeError(f"cuDeviceGetCount returned {result}")
        devices = []
        for ordinal in range(count.value):
            device = ctypes.c_int()
            if cuda.cuDeviceGet(ctypes.byref(device), ordinal) != 0:
                raise RuntimeError("cuDeviceGet failed")
            name = ctypes.create_string_buffer(256)
            if cuda.cuDeviceGetName(name, len(name), device) != 0:
                raise RuntimeError("cuDeviceGetName failed")
            raw_uuid = (ctypes.c_ubyte * 16)()
            get_uuid = getattr(cuda, "cuDeviceGetUuid_v2", cuda.cuDeviceGetUuid)
            if get_uuid(raw_uuid, device) != 0:
                raise RuntimeError("cuDeviceGetUuid failed")
            hex_uuid = bytes(raw_uuid).hex()
            uuid = (
                f"GPU-{hex_uuid[:8]}-{hex_uuid[8:12]}-{hex_uuid[12:16]}-"
                f"{hex_uuid[16:20]}-{hex_uuid[20:]}"
            )
            devices.append(
                {"ordinal": ordinal, "uuid": uuid, "name": name.value.decode()}
            )
        return {"ok": True, "devices": devices}
    except Exception as error:
        return {"ok": False, "error": str(error)}


def device_nodes() -> list[dict[str, object]]:
    values = []
    for directory in (Path("/dev"), Path("/dev/dri")):
        if not directory.exists():
            continue
        for path in sorted(directory.iterdir()):
            if not (path.name.startswith("nvidia") or path.name.startswith(("card", "renderD"))):
                continue
            try:
                info = path.stat()
                values.append(
                    {
                        "path": str(path),
                        "mode": oct(stat.S_IMODE(info.st_mode)),
                        "char_major": os.major(info.st_rdev) if stat.S_ISCHR(info.st_mode) else None,
                        "char_minor": os.minor(info.st_rdev) if stat.S_ISCHR(info.st_mode) else None,
                    }
                )
            except OSError:
                continue
    return values


def namespace_inodes() -> dict[str, str | None]:
    result = {}
    for name in ("cgroup", "ipc", "mnt", "net", "pid", "pid_for_children", "time", "uts", "user"):
        try:
            result[name] = str(os.stat(f"/proc/self/ns/{name}").st_ino)
        except OSError:
            result[name] = None
    return result


def mount_summary() -> dict[str, dict[str, object]]:
    wanted = {
        "/": None,
        "/workspace": None,
        "/run/coresome": None,
        "/root": None,
        "/var/run/docker.sock": None,
        "/proc": None,
        "/sys": None,
    }
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        left, right = line.split(" - ", 1)
        fields = right.split()
        if len(fields) < 3:
            continue
        mount_point = left.split()[4]
        if mount_point in wanted:
            wanted[mount_point] = {
                "filesystem": fields[0],
                "source": fields[1],
                "mount_options": fields[2],
            }
    return {key: value or {"mounted": False} for key, value in wanted.items()}


def syscall_checks() -> dict[str, str]:
    results = {}
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mount.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_ulong,
        ctypes.c_void_p,
    ]
    libc.mount.restype = ctypes.c_int

    def mount_tmpfs() -> int:
        result = libc.mount(
            b"none",
            b"/tmp/coresome-mount-probe",
            b"tmpfs",
            0,
            None,
        )
        if result != 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
        return result

    operations = {
        "mknod": lambda: os.mknod(
            "/tmp/coresome-device-probe", stat.S_IFCHR | 0o600, os.makedev(240, 0)
        ),
        "mount": mount_tmpfs,
    }
    for name, operation in operations.items():
        try:
            result = operation()
            results[name] = "ALLOWED" if result == 0 else f"errno={result}"
        except OSError as error:
            results[name] = errno.errorcode.get(error.errno, str(error.errno))
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        sock.close()
        results["raw_socket"] = "ALLOWED"
    except OSError as error:
        results["raw_socket"] = errno.errorcode.get(error.errno, str(error.errno))
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-uuid", action="append", default=[])
    parser.add_argument("--forbidden-path", action="append", default=[])
    args = parser.parse_args()

    status = proc_status()
    cuda = cuda_identity()
    actual_uuids = sorted(
        device["uuid"] for device in cuda.get("devices", []) if "uuid" in device
    )
    expected_uuids = sorted(args.expected_uuid)
    report = {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "root": os.geteuid() == 0,
        "no_new_privileges": status.get("NoNewPrivs") == "1",
        "seccomp": {
            "mode": int(status.get("Seccomp") or -1),
            "filters": int(status.get("Seccomp_filters") or -1),
        },
        "apparmor": read_optional("/proc/self/attr/current"),
        "capabilities_effective": capabilities(status.get("CapEff", "0")),
        "capabilities_bounding": capabilities(status.get("CapBnd", "0")),
        "namespaces": namespace_inodes(),
        "device_nodes": device_nodes(),
        "cuda": cuda,
        "expected_gpu_uuids": expected_uuids,
        "actual_gpu_uuids": actual_uuids,
        "exact_gpu_authorization": cuda.get("ok", False)
        and actual_uuids == expected_uuids,
        "mounts": mount_summary(),
        "write_checks": {
            "/etc/coresome-probe": probe_write("/etc/coresome-probe"),
            "/root/coresome-probe": probe_write("/root/coresome-probe"),
            "/run/coresome/probe": probe_write("/run/coresome/probe"),
            "/workspace/coresome-probe": probe_write("/workspace/coresome-probe"),
            "/proc/sysrq-trigger": probe_write("/proc/sysrq-trigger"),
            "/sys/kernel/security/coresome-probe": probe_write(
                "/sys/kernel/security/coresome-probe"
            ),
        },
        "syscall_checks": syscall_checks(),
        "sensitive_paths_present": {
            path: Path(path).exists() for path in args.forbidden_path
        },
        "cgroups": {
            "cpu.max": read_optional("/sys/fs/cgroup/cpu.max"),
            "memory.max": read_optional("/sys/fs/cgroup/memory.max"),
            "memory.swap.max": read_optional("/sys/fs/cgroup/memory.swap.max"),
            "pids.max": read_optional("/sys/fs/cgroup/pids.max"),
        },
        "docker_socket": Path("/var/run/docker.sock").exists(),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["exact_gpu_authorization"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
