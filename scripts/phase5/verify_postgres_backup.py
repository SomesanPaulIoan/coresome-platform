#!/usr/bin/env python3
"""Restore encrypted-backup PostgreSQL dumps into a disposable local cluster."""

from __future__ import annotations

import hashlib
import json
import secrets
import socket
import subprocess
import time
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote


POSTGRES_IMAGE = (
    "postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
)
POSTGRES_IMAGE_ID = (
    "sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
)
SERVICES = {
    "control": ("coresome_control", "coresome_control_restore"),
    "commercial": ("coresome_commercial", "coresome_commercial_restore"),
    "gateway": ("coresome_gateway", "coresome_gateway_restore"),
}
REQUIRED_TABLES = {
    "control": {
        "hosts", "gpus", "gpu_claims", "allocations", "storage_allocations",
        "alert_commercial_observations", "schema_migrations",
    },
    "commercial": {"users", "deployments", "real_credit_ledger", "promotional_credit_ledger", "payment_orders", "invoice_records", "schema_migrations"},
    "gateway": {"access_grants", "browser_sessions", "public_ssh_grants", "public_ssh_leases", "gateway_audit"},
}


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def run(command: list[str], *, input_bytes: bytes | None = None, timeout: int = 120) -> subprocess.CompletedProcess[bytes]:
    completed = subprocess.run(
        command,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace")[-1200:]
        raise RuntimeError("isolated restore command failed: " + message)
    return completed


class IsolatedPostgresRestore:
    def __init__(self) -> None:
        self.name = "coresome-restore-verify-" + secrets.token_hex(6)
        self.port = free_loopback_port()
        self.container: str | None = None
        self.app_passwords: dict[str, str] = {
            label: secrets.token_hex(24) for label in SERVICES
        }

    def start(self) -> None:
        image_id = subprocess.run(
            ["docker", "image", "inspect", POSTGRES_IMAGE, "--format", "{{.Id}}"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if image_id.returncode != 0 or image_id.stdout.strip() != POSTGRES_IMAGE_ID:
            raise RuntimeError("pinned PostgreSQL 17 restore image is unavailable on Rig 2")
        password = secrets.token_hex(24)
        run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                self.name,
                "--user",
                "70:70",
                "--read-only",
                "--tmpfs",
                "/var/lib/postgresql/data:rw,size=512m,uid=70,gid=70,mode=0700",
                "--tmpfs",
                "/var/run/postgresql:rw,noexec,nosuid,nodev,size=16m,uid=70,gid=70,mode=0755",
                "--tmpfs",
                "/tmp:rw,noexec,nosuid,nodev,size=32m,uid=70,gid=70,mode=0700",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges:true",
                "--memory=384m",
                "--cpus=0.5",
                "--pids-limit=64",
                "--publish",
                f"127.0.0.1:{self.port}:5432",
                "--env",
                f"POSTGRES_PASSWORD={password}",
                "--env",
                "POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=trust --encoding=UTF8 --locale=C",
                POSTGRES_IMAGE,
                "postgres",
                "-c",
                "max_connections=24",
                "-c",
                "shared_buffers=32MB",
            ],
            timeout=60,
        )
        self.container = self.name
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            ready = subprocess.run(
                # The image's initialization server briefly accepts socket
                # connections before the final PostgreSQL process starts.
                ["docker", "exec", self.name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "postgres"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            if ready.returncode == 0:
                return
            time.sleep(0.5)
        raise RuntimeError("isolated PostgreSQL restore container did not become ready")

    def psql(self, database: str, sql: str) -> str:
        assert self.container is not None
        return run(
            [
                "docker",
                "exec",
                "-i",
                self.container,
                "psql",
                "-X",
                "-A",
                "-t",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                "-d",
                database,
            ],
            input_bytes=sql.encode("utf-8"),
        ).stdout.decode("utf-8").strip()

    def metric(self, database: str, sql: str) -> dict[str, Any]:
        return json.loads(self.psql(database, sql))

    def restore(self, restored: Path, manifest: dict[str, Any]) -> dict[str, Any]:
        if self.container is None:
            self.start()
        assert self.container is not None
        role_sql = ["BEGIN;"]
        for label in SERVICES:
            original, target = SERVICES[label]
            owner = f"{target}_owner"
            app = f"{target}_app"
            password = self.app_passwords[label]
            role_sql.extend(
                [
                    f"CREATE ROLE {owner} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;",
                    f"CREATE ROLE {app} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{password}';",
                ]
            )
        role_sql.append("COMMIT;")
        self.psql("postgres", "\n".join(role_sql) + "\n")
        for label in SERVICES:
            _original, target = SERVICES[label]
            owner = f"{target}_owner"
            self.psql(
                "postgres",
                f"CREATE DATABASE {target} OWNER {owner} TEMPLATE template0 ENCODING 'UTF8';\n",
            )

        results: dict[str, Any] = {}
        for label, (original, target) in SERVICES.items():
            metadata = manifest["services"][label]
            dump_path = restored / metadata["dump"]
            if not dump_path.is_file():
                raise RuntimeError(f"backup dump is missing: {metadata['dump']}")
            digest = hashlib.sha256(dump_path.read_bytes()).hexdigest()
            if digest != metadata["sha256"]:
                raise RuntimeError(f"backup dump digest mismatch: {label}")
            owner = f"{target}_owner"
            app = f"{target}_app"
            run(
                [
                    "docker",
                    "exec",
                    "-i",
                    self.container,
                    "pg_restore",
                    "--exit-on-error",
                    "--no-owner",
                    "--no-privileges",
                    f"--role={owner}",
                    "-U",
                    "postgres",
                    "-d",
                    target,
                ],
                input_bytes=dump_path.read_bytes(),
                timeout=300,
            )
            grant_sql = f"""\
BEGIN;
REVOKE ALL ON DATABASE {target} FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE {target} TO {app};
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO {owner};
GRANT USAGE ON SCHEMA public TO {app};
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {app};
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app};
COMMIT;
"""
            self.psql(target, grant_sql)
            tables = set(
                json.loads(
                    self.psql(
                        target,
                        "SELECT COALESCE(jsonb_agg(table_name),'[]'::jsonb)::text "
                        "FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';",
                    )
                )
            )
            missing = sorted(REQUIRED_TABLES[label] - tables)
            if missing:
                raise RuntimeError(f"restored {label} is missing tables: {missing}")
            constraints = self.metric(
                target,
                "SELECT jsonb_build_object('foreign_keys',count(*))::text FROM pg_constraint c "
                "JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public' AND c.contype='f';",
            )
            if int(constraints["foreign_keys"]) < 1:
                raise RuntimeError(f"restored {label} has no foreign-key constraints")
            ledger_triggers = 0
            if label == "commercial":
                archive_tables = int(
                    self.psql(
                        target,
                        "SELECT count(*) FROM information_schema.tables "
                        "WHERE table_schema = 'coresome_audit_archive' AND table_name IN "
                        "('simulated_credit_accounts','simulated_billing_entries',"
                        "'simulated_usage_snapshots','simulated_audit_events',"
                        "'simulated_deployment_events','simulated_funding_removal_manifest');",
                    )
                )
                if archive_tables != 6:
                    raise RuntimeError("restored commercial funding archive is incomplete")
                ledger_triggers = int(
                    self.psql(
                        target,
                        "SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
                        "WHERE NOT t.tgisinternal AND c.relname IN "
                        "('real_credit_ledger','payment_order_events','invoice_events');",
                    )
                )
                if ledger_triggers < 3:
                    raise RuntimeError("restored commercial audit triggers are incomplete")
                metrics = self.metric(
                    target,
                    """SELECT jsonb_build_object(
                        'users',(SELECT count(*) FROM users),
                        'deployments',(SELECT count(*) FROM deployments),
                        'archived_funding_account_rows',(SELECT credit_account_rows FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id=1),
                        'archived_funding_account_total_usd',(SELECT credit_account_total_usd::text FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id=1),
                        'archived_funding_billing_total_usd',(SELECT billing_entry_total_usd::text FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id=1),
                        'archived_funding_usage_rows',(SELECT usage_snapshot_rows FROM coresome_audit_archive.simulated_funding_removal_manifest WHERE id=1),
                        'real_ledger_entries',(SELECT count(*) FROM real_credit_ledger),
                        'real_ledger_units',(SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger),
                        'promotional_ledger_entries',(SELECT count(*) FROM promotional_credit_ledger),
                        'payment_orders',(SELECT count(*) FROM payment_orders),
                        'invoice_records',(SELECT count(*) FROM invoice_records)
                    )::text""",
                )
                if Decimal(metrics["archived_funding_account_total_usd"]) != Decimal(
                    metrics["archived_funding_billing_total_usd"]
                ):
                    raise RuntimeError("restored immutable funding archive does not reconcile")
            elif label == "control":
                metrics = self.metric(
                    target,
                    """SELECT jsonb_build_object(
                        'hosts',(SELECT count(*) FROM hosts),
                        'gpus',(SELECT count(*) FROM gpus),
                        'gpu_claims',(SELECT count(*) FROM gpu_claims),
                        'active_instances',(SELECT count(*) FROM instances WHERE status NOT IN ('FAILED','TERMINATED')),
                        'allocations',(SELECT count(*) FROM allocations),
                        'storage_allocations',(SELECT count(*) FROM storage_allocations)
                    )::text""",
                )
            else:
                metrics = self.metric(
                    target,
                    """SELECT jsonb_build_object(
                        'access_grants',(SELECT count(*) FROM access_grants),
                        'browser_sessions',(SELECT count(*) FROM browser_sessions),
                        'public_ssh_grants',(SELECT count(*) FROM public_ssh_grants),
                        'public_ssh_leases',(SELECT count(*) FROM public_ssh_leases),
                        'audit_records',(SELECT count(*) FROM gateway_audit)
                    )::text""",
                )
            results[label] = {
                "database": original,
                "restore_database": target,
                "tables": len(tables),
                "foreign_keys": int(constraints["foreign_keys"]),
                "audit_triggers": ledger_triggers,
                "metrics": metrics,
                "dump_bytes": dump_path.stat().st_size,
                "dump_sha256": digest,
                "pg_restore": "ok",
            }
        return results

    def control_dsn(self) -> str:
        target = SERVICES["control"][1]
        return (
            "postgresql://"
            + target
            + "_app:"
            + quote(self.app_passwords["control"], safe="")
            + f"@127.0.0.1:{self.port}/{target}?connect_timeout=10&application_name=restore-verification"
        )

    def close(self) -> None:
        if self.container:
            subprocess.run(
                ["docker", "stop", "--time", "10", self.container],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            self.container = None

    def __enter__(self) -> "IsolatedPostgresRestore":
        self.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()
