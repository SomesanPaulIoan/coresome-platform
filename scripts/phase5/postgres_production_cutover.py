#!/usr/bin/env python3
"""Controlled Coresome production PostgreSQL cutover and verification.

Run on the Coresome VPS as root. The command is deliberately split into
preflight, snapshot, import, activate and verify stages so an operator can
place the encrypted off-site backup between the final quiescent snapshot and
the first PostgreSQL-backed service start.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "phase4"))
import postgres_rehearsal as pr  # noqa: E402


SERVICES = {
    "control": {
        "database": "coresome_control",
        "owner": "coresome_control_owner",
        "app": "coresome_control_app",
        "source": Path("/var/lib/coresome/control.db"),
        "systemd": "coresome-control-plane.service",
        "dsn": Path("/etc/coresome/postgres.dsn"),
        "migrations": ROOT / "migrations" / "postgres",
        "pool": 8,
    },
    "commercial": {
        "database": "coresome_commercial",
        "owner": "coresome_commercial_owner",
        "app": "coresome_commercial_app",
        "source": Path("/var/lib/coresome-commercial/commercial.db"),
        "systemd": "coresome-commercial.service",
        "dsn": Path("/etc/coresome-commercial/postgres.dsn"),
        "migrations": ROOT / "commercial" / "migrations" / "postgres",
        "pool": 8,
    },
    "gateway": {
        "database": "coresome_gateway",
        "owner": "coresome_gateway_owner",
        "app": "coresome_gateway_app",
        "source": Path("/var/lib/coresome-gateway/gateway.db"),
        "systemd": "coresome-gateway.service",
        "dsn": Path("/etc/coresome-gateway/postgres.dsn"),
        "migrations": ROOT / "gateway" / "migrations" / "postgres",
        "pool": 4,
    },
}

PROTECTED_CONTAINERS = {
    "zle-prod-app-1": "27f3c9f251b1",
    "zle-prod-caddy-1": "66e392389e1f",
    "zle-prod-postgres-1": "d9ae6154d8f2",
}

POSTGRES_CONTAINER = "coresome-postgres"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed: {' '.join(command)}: {result.stderr.strip()[-1000:]}"
        )
    return result


def docker_inspect(container: str, template: str) -> str:
    return run(["docker", "inspect", "--format", template, container]).stdout.strip()


def verify_protected_containers() -> dict[str, str]:
    actual: dict[str, str] = {}
    for name, expected in PROTECTED_CONTAINERS.items():
        found = docker_inspect(name, "{{slice .Id 0 12}}")
        if found != expected:
            raise RuntimeError(f"protected container identity changed: {name}")
        actual[name] = found
    return actual


def verify_postgres_container() -> dict[str, Any]:
    if docker_inspect(POSTGRES_CONTAINER, "{{.State.Running}}") != "true":
        raise RuntimeError("coresome-postgres is not running")
    if docker_inspect(POSTGRES_CONTAINER, "{{.State.Health.Status}}") != "healthy":
        raise RuntimeError("coresome-postgres is not healthy")
    checks = {
        "image": docker_inspect(POSTGRES_CONTAINER, "{{.Config.Image}}"),
        "user": docker_inspect(POSTGRES_CONTAINER, "{{.Config.User}}"),
        "read_only_root": docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.ReadonlyRootfs}}") == "true",
        "memory_bytes": int(docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.Memory}}")),
        "memory_swap_bytes": int(docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.MemorySwap}}")),
        "nano_cpus": int(docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.NanoCpus}}")),
        "pids_limit": int(docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.PidsLimit}}")),
        "oom_score_adj": int(docker_inspect(POSTGRES_CONTAINER, "{{.HostConfig.OomScoreAdj}}")),
        "cap_drop": docker_inspect(POSTGRES_CONTAINER, "{{json .HostConfig.CapDrop}}"),
        "security_options": docker_inspect(POSTGRES_CONTAINER, "{{json .HostConfig.SecurityOpt}}"),
        "host_ip": docker_inspect(
            POSTGRES_CONTAINER,
            '{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostIp}}',
        ),
        "host_port": docker_inspect(
            POSTGRES_CONTAINER,
            '{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostPort}}',
        ),
    }
    if (
        checks["image"]
        != "postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325"
        or checks["user"] != "70:70"
        or not checks["read_only_root"]
        or checks["memory_bytes"] != 402653184
        or checks["memory_swap_bytes"] != 402653184
        or checks["nano_cpus"] != 250000000
        or checks["pids_limit"] != 64
        or checks["oom_score_adj"] != 500
        or checks["cap_drop"] != '["ALL"]'
        or "no-new-privileges:true" not in checks["security_options"]
        or checks["host_ip"] != "127.0.0.3"
        or checks["host_port"] != "55432"
    ):
        raise RuntimeError(f"coresome-postgres security profile drifted: {checks}")
    return checks


def active_service_state() -> dict[str, bool]:
    result: dict[str, bool] = {}
    for label, service in SERVICES.items():
        state = run(
            ["systemctl", "is-active", service["systemd"]], check=False
        ).stdout.strip()
        result[label] = state == "active"
    return result


def sqlite_safety_state(path: Path, label: str) -> dict[str, Any]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"{label} SQLite integrity_check failed")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(f"{label} SQLite foreign_key_check failed")
        if label == "control":
            state = {
                "hosts_online": int(
                    connection.execute(
                        "SELECT count(*) FROM hosts WHERE status = 'ONLINE'"
                    ).fetchone()[0]
                ),
                "gpus": int(connection.execute("SELECT count(*) FROM gpus").fetchone()[0]),
                "gpu_claims": int(
                    connection.execute("SELECT count(*) FROM gpu_claims").fetchone()[0]
                ),
                "local_claims": int(
                    connection.execute(
                        "SELECT count(*) FROM agent_local_claims"
                    ).fetchone()[0]
                ),
                "pending_commands": int(
                    connection.execute(
                        "SELECT count(*) FROM commands WHERE state IN ('pending','inflight')"
                    ).fetchone()[0]
                ),
                "nonterminal_allocations": int(
                    connection.execute(
                        "SELECT count(*) FROM allocations WHERE status <> 'RELEASED'"
                    ).fetchone()[0]
                ),
                "nonterminal_instances": int(
                    connection.execute(
                        "SELECT count(*) FROM instances WHERE status NOT IN ('FAILED','TERMINATED')"
                    ).fetchone()[0]
                ),
            }
        elif label == "commercial":
            state = {
                "users": int(connection.execute("SELECT count(*) FROM users").fetchone()[0]),
                "nonterminal_deployments": int(
                    connection.execute(
                        "SELECT count(*) FROM deployments WHERE status NOT IN ('FAILED','TERMINATED')"
                    ).fetchone()[0]
                ),
                "payment_orders": int(
                    connection.execute("SELECT count(*) FROM payment_orders").fetchone()[0]
                ),
            }
        else:
            now = time.time()
            state = {
                "active_browser_sessions": int(
                    connection.execute(
                        "SELECT count(*) FROM browser_sessions "
                        "WHERE revoked_at IS NULL AND expires_at > ?",
                        (now,),
                    ).fetchone()[0]
                ),
                "active_ssh_leases": int(
                    connection.execute(
                        "SELECT count(*) FROM public_ssh_leases "
                        "WHERE closed_at IS NULL AND revoked_at IS NULL AND expires_at > ?",
                        (now,),
                    ).fetchone()[0]
                ),
            }
        state["integrity"] = "ok"
        return state
    finally:
        connection.close()


def preflight() -> dict[str, Any]:
    protected = verify_protected_containers()
    postgres = verify_postgres_container()
    service_state = active_service_state()
    if not all(service_state.values()):
        raise RuntimeError(f"all Coresome services must be active before cutover: {service_state}")
    databases = {
        label: sqlite_safety_state(service["source"], label)
        for label, service in SERVICES.items()
    }
    control = databases["control"]
    commercial = databases["commercial"]
    gateway = databases["gateway"]
    if (
        control["hosts_online"] != 4
        or control["gpus"] != 20
        or control["gpu_claims"] != 0
        or control["local_claims"] != 0
        or control["pending_commands"] != 0
        or control["nonterminal_allocations"] != 0
        or control["nonterminal_instances"] != 0
        or commercial["nonterminal_deployments"] != 0
        or gateway["active_browser_sessions"] != 0
        or gateway["active_ssh_leases"] != 0
    ):
        raise RuntimeError(f"production is not quiescent: {databases}")
    return {
        "stage": "preflight",
        "generated_at": utc_now(),
        "result": "passed",
        "protected_containers": protected,
        "postgres_container": postgres,
        "services": service_state,
        "databases": databases,
        "zecelaexamene_http": int(
            run(
                [
                    "curl",
                    "-sS",
                    "-o",
                    "/dev/null",
                    "--max-time",
                    "10",
                    "--resolve",
                    "zecelaexamene.ro:443:127.0.0.1",
                    "-w",
                    "%{http_code}",
                    "https://zecelaexamene.ro/",
                ]
            ).stdout
        ),
    }


def snapshot_database(source: Path, target: Path) -> dict[str, Any]:
    source_connection = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    target_connection = sqlite3.connect(target)
    try:
        source_connection.backup(target_connection)
        target_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        target_connection.close()
        source_connection.close()
    os.chmod(target, 0o600)
    check = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"snapshot integrity failed: {target}")
        if check.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(f"snapshot foreign keys failed: {target}")
        tables = pr.table_names(check)
        counts = {
            table: int(
                check.execute(
                    'SELECT count(*) FROM "' + table.replace('"', '""') + '"'
                ).fetchone()[0]
            )
            for table in tables
        }
    finally:
        check.close()
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return {"path": str(target), "sha256": digest, "tables": len(tables), "rows": counts}


def create_snapshots(output_dir: Path) -> dict[str, Any]:
    if output_dir.exists():
        raise RuntimeError(f"snapshot directory already exists: {output_dir}")
    state = active_service_state()
    if any(state.values()):
        raise RuntimeError(f"Coresome services must be stopped before snapshot: {state}")
    output_dir.mkdir(mode=0o700, parents=True)
    result: dict[str, Any] = {
        "stage": "snapshot",
        "generated_at": utc_now(),
        "services_stopped": True,
        "databases": {},
        "protected_containers": verify_protected_containers(),
    }
    for label, service in SERVICES.items():
        target = output_dir / f"{label}.db"
        report = snapshot_database(service["source"], target)
        result["databases"][label] = {
            "sha256": report["sha256"],
            "tables": report["tables"],
            "row_counts": report["rows"],
        }
    manifest = output_dir / "manifest.json"
    manifest.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.chmod(manifest, 0o600)
    return result


def sqlite_schema_signature(path: Path) -> dict[str, Any]:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        tables = pr.table_names(connection)
        columns: dict[str, list[str]] = {}
        primary_keys: dict[str, list[str]] = {}
        foreign_keys: list[tuple[Any, ...]] = []
        for table in tables:
            definitions = pr.table_columns(connection, table)
            columns[table] = [row[1] for row in definitions]
            primary_keys[table] = pr.primary_key_columns(connection, table)
            grouped: dict[int, list[Any]] = {}
            for row in connection.execute(
                "PRAGMA foreign_key_list(" + pr.quote_ident(table) + ")"
            ).fetchall():
                grouped.setdefault(int(row[0]), []).append(row)
            for rows in grouped.values():
                rows.sort(key=lambda row: int(row[1]))
                source_columns = tuple(str(row[3]) for row in rows)
                target_table = str(rows[0][2])
                target_columns = tuple(str(row[4]) for row in rows)
                if any(not value or value == "None" for value in target_columns):
                    target_columns = tuple(pr.primary_key_columns(connection, target_table))
                foreign_keys.append(
                    (
                        table,
                        source_columns,
                        target_table,
                        target_columns,
                        str(rows[0][5] or "NO ACTION"),
                        str(rows[0][6] or "NO ACTION"),
                    )
                )
        index_count = 0
        for table in tables:
            for row in connection.execute(
                "PRAGMA index_list(" + pr.quote_ident(table) + ")"
            ).fetchall():
                if str(row[3]) != "pk":
                    index_count += 1
        return {
            "tables": tables,
            "columns": columns,
            "primary_keys": primary_keys,
            "foreign_keys": sorted(foreign_keys),
            "index_count": index_count,
        }
    finally:
        connection.close()


FOREIGN_KEY_ACTION = {
    "a": "NO ACTION",
    "r": "RESTRICT",
    "c": "CASCADE",
    "n": "SET NULL",
    "d": "SET DEFAULT",
}


def postgres_schema_signature(psql: pr.Psql, database: str) -> dict[str, Any]:
    tables_raw = psql.run(
        database,
        "SELECT COALESCE(jsonb_agg(table_name ORDER BY table_name), '[]'::jsonb)::text "
        "FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';",
        stdout_only=True,
    )
    tables = json.loads(tables_raw)
    columns: dict[str, list[str]] = {table: [] for table in tables}
    raw_columns = psql.run(
        database,
        "SELECT COALESCE(jsonb_agg(jsonb_build_object('table',table_name,'column',column_name) "
        "ORDER BY table_name,ordinal_position), '[]'::jsonb)::text "
        "FROM information_schema.columns WHERE table_schema='public';",
        stdout_only=True,
    )
    for row in json.loads(raw_columns):
        columns[row["table"]].append(row["column"])
    primary_keys: dict[str, list[str]] = {table: [] for table in tables}
    raw_primary = psql.run(
        database,
        "SELECT COALESCE(jsonb_agg(jsonb_build_object('table',table_name,'column',column_name,'position',ordinal_position) "
        "ORDER BY table_name,ordinal_position), '[]'::jsonb)::text "
        "FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kcu "
        "USING (constraint_catalog,constraint_schema,constraint_name,table_catalog,table_schema,table_name) "
        "WHERE tc.table_schema='public' AND tc.constraint_type='PRIMARY KEY';",
        stdout_only=True,
    )
    for row in json.loads(raw_primary):
        primary_keys[row["table"]].append(row["column"])
    raw_foreign = psql.run(
        database,
        """SELECT COALESCE(jsonb_agg(jsonb_build_object(
          'table',tc.relname,
          'columns',(SELECT jsonb_agg(a.attname ORDER BY k.ord) FROM unnest(c.conkey) WITH ORDINALITY k(attnum,ord) JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.attnum),
          'target_table',rt.relname,
          'target_columns',(SELECT jsonb_agg(a.attname ORDER BY k.ord) FROM unnest(c.confkey) WITH ORDINALITY k(attnum,ord) JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.attnum),
          'on_update',c.confupdtype::text,
          'on_delete',c.confdeltype::text
        ) ORDER BY tc.relname,rt.relname), '[]'::jsonb)::text
        FROM pg_constraint c
        JOIN pg_class tc ON tc.oid=c.conrelid
        JOIN pg_namespace n ON n.oid=tc.relnamespace
        JOIN pg_class rt ON rt.oid=c.confrelid
        WHERE c.contype='f' AND n.nspname='public';""",
        stdout_only=True,
    )
    foreign_keys = [
        (
            row["table"],
            tuple(row["columns"]),
            row["target_table"],
            tuple(row["target_columns"]),
            FOREIGN_KEY_ACTION[row["on_update"]],
            FOREIGN_KEY_ACTION[row["on_delete"]],
        )
        for row in json.loads(raw_foreign)
    ]
    raw_index_count = psql.run(
        database,
        "SELECT count(*)::text FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid "
        "JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public' AND NOT i.indisprimary;",
        stdout_only=True,
    )
    return {
        "tables": tables,
        "columns": columns,
        "primary_keys": primary_keys,
        "foreign_keys": sorted(foreign_keys),
        "index_count": int(raw_index_count),
    }


def import_one(
    psql: pr.Psql, label: str, source_path: Path, service: dict[str, Any]
) -> dict[str, Any]:
    baseline_path = Path(service["migrations"]) / "001_baseline.sql"
    if not baseline_path.is_file():
        raise RuntimeError(f"baseline migration missing: {baseline_path}")
    database = str(service["database"])
    owner = str(service["owner"])
    app = str(service["app"])
    present = psql.run(
        database,
        "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';",
        stdout_only=True,
    ).strip()
    if present != "0":
        raise RuntimeError(f"target database is not empty: {database}")

    source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    try:
        if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"source snapshot integrity failed: {source_path}")
        if source.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError(f"source snapshot foreign-key check failed: {source_path}")
        baseline_sql = baseline_path.read_text(encoding="utf-8")
        baseline_tables, identity_columns = pr.baseline_metadata(baseline_sql)
        schema_sql = (
            "BEGIN;\n"
            "SET LOCAL ROLE " + pr.quote_ident(owner) + ";\n"
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, applied_at DOUBLE PRECISION NOT NULL);\n"
            + baseline_sql
            + "\nCOMMIT;\n"
        )
        psql.run(database, schema_sql)
        load_sql, counts = pr.build_baseline_copy_sql(
            source, baseline_tables, identity_columns
        )
        psql.run(database, load_sql)

        source_schema = sqlite_schema_signature(source_path)
        target_schema = postgres_schema_signature(psql, database)
        for field in ("tables", "columns", "primary_keys", "foreign_keys", "index_count"):
            if source_schema[field] != target_schema[field]:
                raise RuntimeError(
                    f"schema mismatch for {label}.{field}: "
                    f"source={source_schema[field]!r} target={target_schema[field]!r}"
                )

        tables: dict[str, Any] = {}
        for table in pr.table_names(source):
            columns = [row[1] for row in pr.table_columns(source, table)]
            source_rows = pr.fetch_sqlite_rows(source, table, columns)
            target_rows = pr.fetch_postgres_rows(psql, database, table, columns)
            source_digest = pr.row_digest(source_rows)
            target_digest = pr.row_digest(target_rows)
            if len(source_rows) != counts[table] or len(target_rows) != counts[table]:
                raise RuntimeError(f"row count mismatch for {label}.{table}")
            if source_digest != target_digest:
                raise RuntimeError(f"content digest mismatch for {label}.{table}")
            tables[table] = {
                "rows": len(source_rows),
                "sha256": source_digest,
            }

        pr.grant_application_role(psql, database, owner, app)
        psql.run(
            database,
            "INSERT INTO schema_migrations(version,applied_at) VALUES ("
            "'postgres:001_baseline', EXTRACT(EPOCH FROM NOW())) ON CONFLICT DO NOTHING;",
        )
        return {
            "database": database,
            "owner_role": owner,
            "application_role": app,
            "tables": tables,
            "schema": {
                "table_count": len(target_schema["tables"]),
                "primary_keys": sum(1 for value in target_schema["primary_keys"].values() if value),
                "foreign_keys": len(target_schema["foreign_keys"]),
                "indexes_excluding_primary": target_schema["index_count"],
                "matched": True,
            },
            "reconciliation": pr.reconciliation_summary(label, source),
            "baseline_marker": "postgres:001_baseline",
        }
    finally:
        source.close()


def import_snapshots(snapshot_dir: Path) -> dict[str, Any]:
    state = active_service_state()
    if any(state.values()):
        raise RuntimeError(f"Coresome services must be stopped for import: {state}")
    protected = verify_protected_containers()
    verify_postgres_container()
    manifest_path = snapshot_dir / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError(f"snapshot manifest missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for label in SERVICES:
        source = snapshot_dir / f"{label}.db"
        expected = manifest["databases"][label]["sha256"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"snapshot checksum changed: {label}")
    psql = pr.Psql(POSTGRES_CONTAINER)
    result: dict[str, Any] = {
        "stage": "import",
        "generated_at": utc_now(),
        "protected_containers": protected,
        "services": {},
    }
    for label, service in SERVICES.items():
        result["services"][label] = import_one(
            psql, label, snapshot_dir / f"{label}.db", service
        )
    return result


def wait_health(url: str, process_name: str, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        result = run(
            [
                "curl",
                "-fkSs",
                "--max-time",
                "2",
                "-o",
                "/dev/null",
                "-w",
                "%{http_code}",
                url,
            ],
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip() == "200":
            return
        last_error = result.stderr.strip() or result.stdout.strip()
        time.sleep(0.5)
    raise RuntimeError(f"{process_name} health check failed: {last_error}")


def write_dropin(service: str, dsn: Path, pool: int) -> Path:
    dropin_dir = Path("/etc/systemd/system") / f"{service}.d"
    dropin_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
    target = dropin_dir / "20-postgresql.conf"
    temporary = target.with_name(target.name + ".phase5")
    temporary.write_text(
        "[Service]\n"
        f"Environment=CORESOME_DATABASE_URL_FILE={dsn}\n"
        f"Environment=CORESOME_POSTGRES_POOL_MAX={pool}\n",
        encoding="utf-8",
    )
    os.chmod(temporary, 0o644)
    os.replace(temporary, target)
    return target


def activate() -> dict[str, Any]:
    protected = verify_protected_containers()
    verify_postgres_container()
    state = active_service_state()
    if any(state.values()):
        raise RuntimeError(f"services must be stopped before activation: {state}")
    for service in SERVICES.values():
        dsn = service["dsn"]
        if not dsn.is_file() or dsn.stat().st_mode & 0o007:
            raise RuntimeError(f"DSN file is missing or too permissive: {dsn}")
        write_dropin(service["systemd"], dsn, int(service["pool"]))
    run(["systemctl", "daemon-reload"])

    run(["systemctl", "start", SERVICES["control"]["systemd"]])
    wait_health("https://127.0.0.2:29444/healthz", "control plane")
    run(["systemctl", "start", SERVICES["commercial"]["systemd"]])
    wait_health("http://127.0.0.3:29480/healthz", "commercial")
    run(["systemctl", "start", SERVICES["gateway"]["systemd"]])
    wait_health("https://127.0.0.7:29481/healthz", "gateway", timeout=45)
    verify_protected_containers()
    return {
        "stage": "activate",
        "generated_at": utc_now(),
        "result": "passed",
        "services": active_service_state(),
        "protected_containers": protected,
        "zecelaexamene_http": int(
            run(
                [
                    "curl",
                    "-sS",
                    "-o",
                    "/dev/null",
                    "--max-time",
                    "10",
                    "--resolve",
                    "zecelaexamene.ro:443:127.0.0.1",
                    "-w",
                    "%{http_code}",
                    "https://zecelaexamene.ro/",
                ]
            ).stdout
        ),
    }


def verify_live() -> dict[str, Any]:
    protected = verify_protected_containers()
    verify_postgres_container()
    if not all(active_service_state().values()):
        raise RuntimeError("not every Coresome service is active")
    wait_health("https://127.0.0.2:29444/healthz", "control plane")
    wait_health("http://127.0.0.3:29480/healthz", "commercial")
    wait_health("https://127.0.0.7:29481/healthz", "gateway")
    psql = pr.Psql(POSTGRES_CONTAINER)
    deadline = time.monotonic() + 90
    fleet: dict[str, Any] = {}
    while time.monotonic() < deadline:
        raw = psql.run(
            "coresome_control",
            "SELECT jsonb_build_object('hosts',count(*),'online',count(*) FILTER (WHERE status='ONLINE'))::text FROM hosts;",
            stdout_only=True,
        ).strip()
        fleet = json.loads(raw)
        if fleet["hosts"] == 4 and fleet["online"] == 4:
            break
        time.sleep(2)
    if fleet.get("hosts") != 4 or fleet.get("online") != 4:
        raise RuntimeError(f"fleet did not return online: {fleet}")

    def scalar(database: str, query: str) -> str:
        return psql.run(database, query, stdout_only=True).strip()

    result = {
        "stage": "verify",
        "generated_at": utc_now(),
        "result": "passed",
        "protected_containers": protected,
        "services": active_service_state(),
        "control": {
            "hosts": int(scalar("coresome_control", "SELECT count(*) FROM hosts;")),
            "hosts_online": int(scalar("coresome_control", "SELECT count(*) FROM hosts WHERE status='ONLINE';")),
            "gpus": int(scalar("coresome_control", "SELECT count(*) FROM gpus;")),
            "gpu_claims": int(scalar("coresome_control", "SELECT count(*) FROM gpu_claims;")),
            "active_instances": int(scalar("coresome_control", "SELECT count(*) FROM instances WHERE status NOT IN ('FAILED','TERMINATED');")),
            "nonreleased_allocations": int(scalar("coresome_control", "SELECT count(*) FROM allocations WHERE status <> 'RELEASED';")),
        },
        "commercial": {
            "users": int(scalar("coresome_commercial", "SELECT count(*) FROM users;")),
            "nonterminal_deployments": int(scalar("coresome_commercial", "SELECT count(*) FROM deployments WHERE status NOT IN ('FAILED','TERMINATED');")),
            "credit_balance_usd": scalar("coresome_commercial", "SELECT COALESCE(SUM(balance_usd),0)::text FROM credit_accounts;"),
            "payment_orders": int(scalar("coresome_commercial", "SELECT count(*) FROM payment_orders;")),
        },
        "gateway": {
            "access_grants": int(scalar("coresome_gateway", "SELECT count(*) FROM access_grants;")),
            "browser_sessions": int(scalar("coresome_gateway", "SELECT count(*) FROM browser_sessions;")),
            "public_ssh_grants": int(scalar("coresome_gateway", "SELECT count(*) FROM public_ssh_grants;")),
            "public_ssh_leases": int(scalar("coresome_gateway", "SELECT count(*) FROM public_ssh_leases;")),
        },
        "database_connections": json.loads(
            psql.run(
                "postgres",
                "SELECT COALESCE(jsonb_object_agg(datname, connections), '{}'::jsonb)::text "
                "FROM (SELECT datname,count(*)::int AS connections FROM pg_stat_activity "
                "WHERE datname IN ('coresome_control','coresome_commercial','coresome_gateway') "
                "GROUP BY datname) s;",
                stdout_only=True,
            )
        ),
    }
    if (
        result["control"]["hosts_online"] != 4
        or result["control"]["gpus"] != 20
        or result["control"]["gpu_claims"] != 0
        or result["control"]["active_instances"] != 0
        or result["control"]["nonreleased_allocations"] != 0
    ):
        raise RuntimeError(f"unexpected PostgreSQL fleet state: {result['control']}")
    return result


def write_report(path: Path | None, payload: dict[str, Any]) -> None:
    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if path:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8")
        os.chmod(path, 0o600)
    print(rendered, end="")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "stage", choices=("preflight", "snapshot", "import", "activate", "verify")
    )
    parser.add_argument("--snapshot-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if args.stage == "preflight":
        payload = preflight()
    elif args.stage == "snapshot":
        if args.snapshot_dir is None:
            raise SystemExit("--snapshot-dir is required for snapshot")
        payload = create_snapshots(args.snapshot_dir)
    elif args.stage == "import":
        if args.snapshot_dir is None:
            raise SystemExit("--snapshot-dir is required for import")
        payload = import_snapshots(args.snapshot_dir)
    elif args.stage == "activate":
        payload = activate()
    else:
        payload = verify_live()
    write_report(args.output, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
