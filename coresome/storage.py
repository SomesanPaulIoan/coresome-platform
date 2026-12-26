from __future__ import annotations

import os
import re
import secrets
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .common import run
from .included_resources import allocatable_storage_bytes


INSTANCE_ID_RE = re.compile(r"^inst-[a-f0-9-]{20,}$")
STORAGE_KEY_BYTES = 64


class StorageError(RuntimeError):
    pass


@dataclass
class StorageAttachment:
    backend: str
    instance_id: str
    capacity_bytes: int
    mount_path: str
    runtime_dir: str
    instance_dir: str
    backend_state: dict[str, Any]


class StorageBackend(Protocol):
    name: str

    def prepare(
        self, instance_id: str, allocation_id: str, capacity_bytes: int
    ) -> StorageAttachment:
        ...

    def remove(self, attachment: dict[str, Any]) -> None:
        ...

    def usage_bytes(self, attachment: dict[str, Any]) -> int:
        ...

    def materialized_bytes(self, attachment: dict[str, Any]) -> int:
        ...

    def capacity_bytes(self, attachment: dict[str, Any]) -> int:
        ...


class LocalEncryptedStorage:
    name = "local-luks2-ext4"

    def __init__(self, root: str | Path, *, capacity_lock=None) -> None:
        self.root = Path(root)
        self._capacity_lock = capacity_lock or threading.RLock()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)

    def _command(
        self, args: list[str], timeout: float = 120, check: bool = True
    ):
        result = run(args, timeout=timeout)
        if check and result.returncode != 0:
            raise StorageError(
                f"storage command failed: {' '.join(args[:4])}: {result.stderr.strip()}"
            )
        return result

    def paths(self, instance_id: str, allocation_id: str) -> dict[str, str]:
        if not INSTANCE_ID_RE.fullmatch(instance_id):
            raise StorageError("invalid instance id for local storage")
        instance_dir = self.root / instance_id
        if instance_dir.parent != self.root:
            raise StorageError("invalid storage path")
        hex_id = instance_id.removeprefix("inst-").replace("-", "")[:12]
        return {
            "instance_dir": str(instance_dir),
            "runtime_dir": str(instance_dir / "runtime"),
            "workspace_image": str(instance_dir / "workspace.img"),
            "workspace_key": str(instance_dir / "workspace.key"),
            "workspace_mount": str(instance_dir / "workspace"),
            "mapper": f"coresome-{hex_id}",
        }

    def prepare(
        self, instance_id: str, allocation_id: str, capacity_bytes: int
    ) -> StorageAttachment:
        if capacity_bytes <= 0:
            raise StorageError("storage capacity must be positive")
        paths = self.paths(instance_id, allocation_id)
        instance_dir = Path(paths["instance_dir"])
        instance_dir.mkdir(mode=0o700, parents=False, exist_ok=True)
        os.chmod(instance_dir, 0o700)
        image = Path(paths["workspace_image"])
        key = Path(paths["workspace_key"])
        mount = Path(paths["workspace_mount"])
        mapper = paths["mapper"]
        if mount.is_mount():
            stats = os.statvfs(mount)
            accessible = stats.f_blocks * stats.f_frsize
            if accessible < capacity_bytes * 0.95:
                raise StorageError(
                    f"accessible filesystem capacity {accessible} is below requested {capacity_bytes}"
                )
            paths = {**paths, "filesystem_total_bytes": str(accessible)}
            return StorageAttachment(
                backend=self.name,
                instance_id=instance_id,
                capacity_bytes=capacity_bytes,
                mount_path=str(mount),
                runtime_dir=paths["runtime_dir"],
                instance_dir=str(instance_dir),
                backend_state=paths,
            )
        if image.exists():
            if image.stat().st_size != capacity_bytes:
                raise StorageError(
                    "existing encrypted storage size differs from allocation"
                )
        else:
            with self._capacity_lock:
                stats = os.statvfs(self.root)
                if capacity_bytes > allocatable_storage_bytes(
                    stats.f_blocks * stats.f_frsize,
                    stats.f_bavail * stats.f_frsize,
                    infrastructure=0,
                ):
                    raise StorageError("Workspace allocation would breach the host filesystem reserve")
                self._command(
                    ["fallocate", "-l", str(capacity_bytes), str(image)],
                    timeout=900,
                )
            os.chmod(image, 0o600)
            key_material = secrets.token_hex(STORAGE_KEY_BYTES // 2).encode(
                "ascii"
            )
            if len(key_material) != STORAGE_KEY_BYTES:
                raise StorageError("unexpected local storage key length")
            key.write_bytes(key_material)
            os.chmod(key, 0o600)
            self._command(
                [
                    "cryptsetup",
                    "luksFormat",
                    "--batch-mode",
                    "--type",
                    "luks2",
                    "--pbkdf",
                    "pbkdf2",
                    "--key-file",
                    str(key),
                    "--keyfile-size",
                    str(STORAGE_KEY_BYTES),
                    str(image),
                ]
            )
        status = self._command(
            ["cryptsetup", "status", mapper], timeout=30, check=False
        )
        if status.returncode != 0:
            self._command(
                [
                    "cryptsetup",
                    "open",
                    "--type",
                    "luks2",
                    "--key-file",
                    str(key),
                    "--keyfile-size",
                    str(STORAGE_KEY_BYTES),
                    str(image),
                    mapper,
                ]
            )
        device = f"/dev/mapper/{mapper}"
        filesystem = self._command(
            ["blkid", "-o", "value", "-s", "TYPE", device],
            timeout=30,
            check=False,
        ).stdout.strip()
        if filesystem != "ext4":
            self._command(["mkfs.ext4", "-q", "-F", "-m", "0", device])
        mount.mkdir(mode=0o700, exist_ok=True)
        self._command(
            ["mount", "-o", "nosuid,nodev", device, str(mount)]
        )
        stats = os.statvfs(mount)
        accessible = stats.f_blocks * stats.f_frsize
        if accessible < capacity_bytes * 0.95 or accessible > capacity_bytes * 1.01:
            raise StorageError(
                f"filesystem capacity mismatch: requested={capacity_bytes} accessible={accessible}"
            )
        paths = {**paths, "filesystem_total_bytes": str(accessible)}
        return StorageAttachment(
            backend=self.name,
            instance_id=instance_id,
            capacity_bytes=capacity_bytes,
            mount_path=str(mount),
            runtime_dir=paths["runtime_dir"],
            instance_dir=str(instance_dir),
            backend_state=paths,
        )

    def as_record(self, attachment: StorageAttachment) -> dict[str, Any]:
        return {
            "backend": attachment.backend,
            "instance_id": attachment.instance_id,
            "capacity_bytes": attachment.capacity_bytes,
            "mount_path": attachment.mount_path,
            "runtime_dir": attachment.runtime_dir,
            "instance_dir": attachment.instance_dir,
            "backend_state": attachment.backend_state,
        }

    def detach(self, attachment: dict[str, Any]) -> None:
        """Close a retained volume without changing or deleting its data."""
        state = attachment.get("backend_state") or attachment
        mount = Path(str(state.get("workspace_mount") or ""))
        mapper = str(state.get("mapper") or "")
        if not mapper:
            raise StorageError("storage mapper is missing")
        if mount.is_mount():
            self._command(["umount", str(mount)])
        status = self._command(
            ["cryptsetup", "status", mapper], timeout=30, check=False
        )
        if status.returncode == 0:
            self._command(["cryptsetup", "close", mapper])

    def remove(self, attachment: dict[str, Any]) -> None:
        state = attachment.get("backend_state") or attachment
        mount = Path(state["workspace_mount"])
        mapper = state["mapper"]
        if mount.is_mount():
            self._command(["umount", str(mount)])
        status = self._command(
            ["cryptsetup", "status", mapper], timeout=30, check=False
        )
        if status.returncode == 0:
            self._command(["cryptsetup", "close", mapper])
        key = Path(state["workspace_key"])
        if key.exists():
            self._command(["shred", "-u", str(key)], timeout=30, check=False)
        image = Path(state["workspace_image"])
        if image.exists():
            image.unlink()
        instance_dir = Path(state["instance_dir"])
        if instance_dir.exists():
            if instance_dir.parent != self.root:
                raise StorageError("refusing unexpected storage directory removal")
            host_key = instance_dir / "runtime" / "ssh_host_ed25519_key"
            if host_key.exists() and not host_key.is_symlink():
                self._command(
                    ["shred", "-u", "-z", str(host_key)],
                    timeout=30,
                )
            shutil.rmtree(instance_dir)

    def usage_bytes(self, attachment: dict[str, Any]) -> int:
        mount = Path(attachment.get("mount_path") or attachment.get("backend_state", {}).get("workspace_mount", ""))
        if mount.is_mount():
            stats = os.statvfs(mount)
            return max(0, (stats.f_blocks - stats.f_bfree) * stats.f_frsize)
        return 0

    def materialized_bytes(self, attachment: dict[str, Any]) -> int:
        state = attachment.get("backend_state") or attachment
        image = Path(str(state.get("workspace_image") or ""))
        try:
            allocated = image.stat().st_blocks * 512
        except (FileNotFoundError, OSError):
            return 0
        return min(self.capacity_bytes(attachment), max(0, allocated))

    def capacity_bytes(self, attachment: dict[str, Any]) -> int:
        return int(
            attachment.get("capacity_bytes")
            or attachment.get("backend_state", {}).get("capacity_bytes", 0)
        )

