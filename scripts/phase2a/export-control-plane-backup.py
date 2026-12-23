#!/usr/bin/env python3
"""Stream a consistent backup payload from the active Coresome VPS."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path


SOURCE_DB = Path(
    os.environ.get("CORESOME_BACKUP_SOURCE_DB", "/var/lib/coresome/control.db")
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
CONFIG_ROOT = Path(os.environ.get("CORESOME_BACKUP_CONFIG_ROOT", "/etc/coresome"))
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

POSTGRES_CONTAINER = "coresome-postgres"
POSTGRES_IMAGE = (
    "postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
)
POSTGRES_IMAGE_ID = (
    "sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
)
SERVICE_DATABASES = {
    "control": ("coresome_control", "coresome-control-plane.service"),
    "commercial": ("coresome_commercial", "coresome-commercial.service"),
    "gateway": ("coresome_gateway", "coresome-gateway.service"),
}
DSN_PATHS = {
    "control": Path("/etc/coresome/postgres.dsn"),
    "commercial": Path("/etc/coresome-commercial/postgres.dsn"),
    "gateway": Path("/etc/coresome-gateway/postgres.dsn"),
}
METRIC_QUERIES = {
    "control": """
        SELECT jsonb_build_object(
            'hosts', (SELECT count(*) FROM hosts),
            'gpus', (SELECT count(*) FROM gpus),
            'gpu_claims', (SELECT count(*) FROM gpu_claims),
            'active_instances', (SELECT count(*) FROM instances
                WHERE status NOT IN ('FAILED','TERMINATED')),
            'allocations', (SELECT count(*) FROM allocations),
            'storage_allocations', (SELECT count(*) FROM storage_allocations)
        )::text
    """,
    "commercial": """
        SELECT jsonb_build_object(
            'users', (SELECT count(*) FROM users),
            'deployments', (SELECT count(*) FROM deployments),
            'archived_funding_account_rows', (SELECT credit_account_rows FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id = 1),
            'archived_funding_account_total_usd', (SELECT credit_account_total_usd::text FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id = 1),
            'archived_funding_usage_rows', (SELECT usage_snapshot_rows FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id = 1),
            'real_ledger_entries', (SELECT count(*) FROM real_credit_ledger),
            'real_ledger_units', (SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger),
            'promotional_ledger_entries', (SELECT count(*) FROM promotional_credit_ledger),
            'payment_orders', (SELECT count(*) FROM payment_orders),
            'invoices', (SELECT count(*) FROM invoice_records)
        )::text
    """,
    "gateway": """
        SELECT jsonb_build_object(
            'access_grants', (SELECT count(*) FROM access_grants),
            'browser_sessions', (SELECT count(*) FROM browser_sessions),
            'public_ssh_grants', (SELECT count(*) FROM public_ssh_grants),
            'public_ssh_leases', (SELECT count(*) FROM public_ssh_leases),
            'audit_records', (SELECT count(*) FROM gateway_audit)
        )::text
    """,
}


def add_file(
    tar: tarfile.TarFile, name: str, source: Path, mode: int = 0o600
) -> None:
    info = tarfile.TarInfo(name)
    info.size = source.stat().st_size
    info.mode = mode
    info.uid = 0
    info.gid = 0
    info.uname = "root"
    info.gname = "root"
    with source.open("rb") as stream:
        tar.addfile(info, stream)


def add_common_configuration(tar: tarfile.TarFile) -> None:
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


def command_output(command: list[str]) -> str:
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "backup command failed: " + command[0] + ": " + completed.stderr[-1000:]
        )
    return completed.stdout.strip()


def selected_format() -> str:
    configured = os.environ.get("CORESOME_BACKUP_FORMAT", "auto").strip().lower()
    if configured in {"sqlite", "postgresql"}:
        return configured
    if configured != "auto":
        raise RuntimeError("CORESOME_BACKUP_FORMAT must be auto, sqlite, or postgresql")
    for _label, (_database, service) in SERVICE_DATABASES.items():
        environment = command_output(
            ["systemctl", "show", "-p", "Environment", "--value", service]
        )
        if "CORESOME_DATABASE_URL_FILE=" not in environment:
            return "sqlite"
    return "postgresql"


def sqlite_backup(stream) -> None:
    with tempfile.TemporaryDirectory(prefix="coresome-backup.") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        snapshots: list[tuple[str, Path]] = []
        row_counts: dict[str, dict[str, int]] = {}
        for name, source_path in (
            ("control.db", SOURCE_DB),
            ("commercial.db", COMMERCIAL_DB),
            ("gateway.db", GATEWAY_DB),
        ):
            if not source_path.is_file():
                raise FileNotFoundError(f"backup source database is missing: {name}")
            snapshot = root / name
            source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
            destination = sqlite3.connect(snapshot)
            source.backup(destination)
            destination.close()
            source.close()
            os.chmod(snapshot, 0o600)
            check = sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True)
            try:
                if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError(f"SQLite snapshot integrity failed: {name}")
                row_counts[name] = {
                    table: int(
                        check.execute(
                            'SELECT count(*) FROM "' + table.replace('"', '""') + '"'
                        ).fetchone()[0]
                    )
                    for table in [
                        row[0]
                        for row in check.execute(
                            "SELECT name FROM sqlite_master WHERE type='table' "
                            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                        ).fetchall()
                    ]
                }
            finally:
                check.close()
            snapshots.append((name, snapshot))
        manifest = root / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "format": "sqlite",
                    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "databases": row_counts,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        os.chmod(manifest, 0o600)
        with tarfile.open(fileobj=stream, mode="w|gz") as tar:
            for name, snapshot in snapshots:
                add_file(tar, name, snapshot)
            add_file(tar, "manifest.json", manifest)
            add_common_configuration(tar)


def postgresql_backup(stream) -> None:
    image_id = command_output(
        ["docker", "inspect", "--format", "{{.Image}}", POSTGRES_CONTAINER]
    )
    health = command_output(
        ["docker", "inspect", "--format", "{{.State.Health.Status}}", POSTGRES_CONTAINER]
    )
    if image_id != POSTGRES_IMAGE_ID or health != "healthy":
        raise RuntimeError("Coresome PostgreSQL container is not the pinned healthy image")
    with tempfile.TemporaryDirectory(prefix="coresome-postgres-backup.") as temporary:
        root = Path(temporary)
        os.chmod(root, 0o700)
        dumps: list[tuple[str, Path]] = []
        manifest_services: dict[str, object] = {}
        for label, (database, _service) in SERVICE_DATABASES.items():
            dump = root / f"{database}.dump"
            with dump.open("wb") as output:
                completed = subprocess.run(
                    [
                        "docker",
                        "exec",
                        POSTGRES_CONTAINER,
                        "pg_dump",
                        "-U",
                        "postgres",
                        "--format=custom",
                        "--no-owner",
                        "--no-privileges",
                        "--dbname",
                        database,
                    ],
                    stdout=output,
                    stderr=subprocess.PIPE,
                    timeout=300,
                    check=False,
                )
            if completed.returncode != 0:
                raise RuntimeError(
                    f"pg_dump failed for {database}: "
                    + completed.stderr.decode("utf-8", errors="replace")[-1000:]
                )
            os.chmod(dump, 0o600)
            header = dump.read_bytes()[:5]
            if header != b"PGDMP" or dump.stat().st_size < 1024:
                raise RuntimeError(f"invalid PostgreSQL dump: {database}")
            with dump.open("rb") as source:
                verify = subprocess.run(
                    [
                        "docker",
                        "exec",
                        "-i",
                        POSTGRES_CONTAINER,
                        "pg_restore",
                        "--list",
                    ],
                    stdin=source,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=120,
                    check=False,
                )
            if verify.returncode != 0:
                raise RuntimeError(
                    f"pg_restore --list failed for {database}: "
                    + verify.stderr.decode("utf-8", errors="replace")[-1000:]
                )
            raw_metrics = command_output(
                [
                    "docker",
                    "exec",
                    POSTGRES_CONTAINER,
                    "psql",
                    "-X",
                    "-A",
                    "-t",
                    "-U",
                    "postgres",
                    "-d",
                    database,
                    "-c",
                    METRIC_QUERIES[label],
                ]
            )
            dumps.append((f"postgres/{label}.dump", dump))
            manifest_services[label] = {
                "database": database,
                "dump": f"postgres/{label}.dump",
                "bytes": dump.stat().st_size,
                "sha256": hashlib.sha256(dump.read_bytes()).hexdigest(),
                "metrics_at_backup": json.loads(raw_metrics),
            }
        manifest = root / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "format": "postgresql",
                    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "image": POSTGRES_IMAGE,
                    "image_id": POSTGRES_IMAGE_ID,
                    "services": manifest_services,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        os.chmod(manifest, 0o600)
        with tarfile.open(fileobj=stream, mode="w|gz") as tar:
            add_file(tar, "manifest.json", manifest)
            for manifest_name, dump in dumps:
                add_file(tar, manifest_name, dump)
            for label, dsn in DSN_PATHS.items():
                add_file(tar, f"postgres/{label}.dsn", dsn)
            add_common_configuration(tar)


def write_backup(stream) -> None:
    if selected_format() == "postgresql":
        postgresql_backup(stream)
    else:
        sqlite_backup(stream)


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    write_backup(sys.stdout.buffer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
