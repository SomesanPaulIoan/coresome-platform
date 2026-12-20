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
COMMERCIAL_DB = Path(
    os.environ.get(
        "CORESOME_BACKUP_COMMERCIAL_DB",
        "/var/lib/coresome-commercial/commercial.db",
    )
)
GATEWAY_DB = Path(
    os.environ.get(
        "CORESOME_BACKUP_GATEWAY_DB",
        "/var/lib/coresome-gateway/gateway.db",
    )
)
CONFIG_ROOT = Path(
    os.environ.get("CORESOME_BACKUP_CONFIG_ROOT", "/etc/coresome")
)
COMMERCIAL_CONFIG_ROOT = Path(
    os.environ.get(
        "CORESOME_BACKUP_COMMERCIAL_CONFIG_ROOT",
        "/etc/coresome-commercial",
    )
)
GATEWAY_CONFIG_ROOT = Path(
    os.environ.get(
        "CORESOME_BACKUP_GATEWAY_CONFIG_ROOT",
        "/etc/coresome-gateway",
    )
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
        snapshots: list[tuple[str, Path]] = []
        for name, source_path in (
            ("control.db", SOURCE_DB),
            ("commercial.db", COMMERCIAL_DB),
            ("gateway.db", GATEWAY_DB),
        ):
            if not source_path.is_file():
                raise FileNotFoundError(
                    f"backup source database is missing: {name}"
                )
            snapshot = root / name
            source = sqlite3.connect(
                f"file:{source_path}?mode=ro", uri=True
            )
            destination = sqlite3.connect(snapshot)
            source.backup(destination)
            destination.close()
            source.close()
            os.chmod(snapshot, 0o600)
            snapshots.append((name, snapshot))
        with tarfile.open(fileobj=stream, mode="w|gz") as tar:
            for name, snapshot in snapshots:
                add_file(tar, name, snapshot)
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
            add_file(
                tar,
                "commercial/config.json",
                COMMERCIAL_CONFIG_ROOT / "config.json",
                mode=0o640,
            )
            for filename in (
                "control.token",
                "model-cache-control.token",
                "gateway-client.token",
                "gateway-inbound.token",
                "control-ca.crt",
            ):
                add_file(
                    tar,
                    f"commercial/{filename}",
                    COMMERCIAL_CONFIG_ROOT / filename,
                    mode=0o640,
                )
            add_file(
                tar,
                "gateway/config.json",
                GATEWAY_CONFIG_ROOT / "config.json",
                mode=0o640,
            )
            for filename in (
                "commercial-call.token",
                "control-access.token",
                "inbound-service.token",
                "control-ca.crt",
            ):
                add_file(
                    tar,
                    f"gateway/{filename}",
                    GATEWAY_CONFIG_ROOT / filename,
                    mode=0o640,
                )
            for filename in ("access.crt", "access.key"):
                add_file(
                    tar,
                    f"gateway/tls/{filename}",
                    GATEWAY_CONFIG_ROOT / "tls" / filename,
                    mode=0o640,
                )


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    write_backup(sys.stdout.buffer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
