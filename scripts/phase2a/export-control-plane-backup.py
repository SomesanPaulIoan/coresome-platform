#!/usr/bin/env python3
"""Stream a consistent encrypted-backup payload from the active VPS."""

from __future__ import annotations

import os
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path


SOURCE_DB = Path(
    os.environ.get(
        "CORESOME_BACKUP_SOURCE_DB", "/var/lib/coresome/control.db"
    )
)
CONFIG_ROOT = Path(
    os.environ.get("CORESOME_BACKUP_CONFIG_ROOT", "/etc/coresome")
)


def add_file(tar: tarfile.TarFile, name: str, source: Path, mode: int = 0o600) -> None:
    info = tarfile.TarInfo(name)
    info.size = source.stat().st_size
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    with source.open("rb") as stream:
        tar.addfile(info, stream)


def write_backup(stream) -> None:
    with tempfile.TemporaryDirectory(prefix="coresome-backup.") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        snapshot = root / "control.db"
        source = sqlite3.connect(f"file:{SOURCE_DB}?mode=ro", uri=True)
        destination = sqlite3.connect(snapshot)
        source.backup(destination)
        destination.close()
        source.close()
        os.chmod(snapshot, 0o600)
        with tarfile.open(fileobj=stream, mode="w|gz") as tar:
            add_file(tar, "control.db", snapshot)
            add_file(tar, "config.json", CONFIG_ROOT / "config.json")
            add_file(tar, "admin.token", CONFIG_ROOT / "admin.token")
            for filename in (
                "commercial.token",
                "gateway.token",
                "model-cache.token",
            ):
                source = CONFIG_ROOT / filename
                if source.is_file():
                    add_file(tar, filename, source)
            for name in ("ca.crt", "ca.key", "server.crt", "server.key"):
                add_file(tar, f"pki/{name}", CONFIG_ROOT / "pki" / name)


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    write_backup(sys.stdout.buffer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
