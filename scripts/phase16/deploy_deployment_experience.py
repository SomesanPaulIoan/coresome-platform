#!/usr/bin/env python3
"""Deploy the Phase 16 customer deployment experience without host changes."""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
import pwd
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
DATABASE = "coresome_commercial"
OWNER_ROLE = "coresome_commercial_owner"
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
MIGRATION = ("postgres:028_phase15_deployment_experience", Path("commercial/migrations/postgres/028_phase15_deployment_experience.sql"))


def run(args: list[str], *, timeout: int = 120) -> str:
    completed = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(args[:3])}")
    return completed.stdout.strip()


def psql(sql: str, *, timeout: int = 120) -> str:
    completed = subprocess.run(
        ["docker", "exec", "-i", "coresome-postgres", "psql", "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", DATABASE],
        input=sql.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("PostgreSQL command failed: " + completed.stderr.decode("utf-8", errors="replace")[-500:])
    return completed.stdout.decode("utf-8").strip()


def protected_docker_ids() -> list[str]:
    raw = run(["docker", "ps", "-q", "--filter", "name=zle-prod-", "--filter", "name=coresome-postgres"], timeout=30)
    return sorted(raw.splitlines())


def _digest(rows: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(rows)).encode("utf-8")).hexdigest()


def control_snapshot() -> dict[str, Any]:
    script = r"""
import hashlib, json, psycopg
from pathlib import Path
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
with psycopg.connect(dsn, autocommit=True) as connection:
    claims = connection.execute('select gpu_uuid || chr(124) || instance_id from gpu_claims order by gpu_uuid').fetchall()
    active = connection.execute("select id || chr(124) || host_id || chr(124) || gpu_count::text from instances where status not in ('FAILED','TERMINATED') order by id").fetchall()
    def digest(values):
        return hashlib.sha256('\n'.join(row[0] for row in values).encode()).hexdigest()
    print(json.dumps({
        'hosts_online': int(connection.execute("select count(*) from hosts where status='ONLINE'").fetchone()[0]),
        'gpus': int(connection.execute('select count(*) from gpus').fetchone()[0]),
        'mining': int(connection.execute("select count(*) from gpus where state='MINING'").fetchone()[0]),
        'gpu_claims': len(claims),
        'active_instances': len(active),
        'claims_sha256': digest(claims),
        'active_instances_sha256': digest(active),
    }))
"""
    return json.loads(run(["python3", "-c", script], timeout=30))


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders", "payment_webhook_events", "invitations",
        "real_credit_ledger", "promotional_credit_ledger",
        "promotional_credit_grants", "invoice_records", "invoice_collections",
    )
    values = {table: int(psql(f"SELECT count(*) FROM {table};")) for table in tables}
    values["paid_credit_units"] = int(psql("SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger WHERE entry_type='CREDIT_PURCHASE';"))
    values["promotional_units"] = int(psql("SELECT COALESCE(SUM(amount_units),0) FROM promotional_credit_ledger;"))
    return values


def protected_financial_snapshot() -> dict[str, int]:
    snapshot = financial_snapshot()
    protected = {key: value for key, value in snapshot.items()
                 if key not in ("real_credit_ledger", "promotional_credit_ledger", "promotional_units")}
    for table, types in (
        ("real_credit_ledger", "'GPU_USAGE','STORAGE_USAGE'"),
        ("promotional_credit_ledger", "'PROMO_USAGE','PROMO_USAGE_REVERSAL'"),
    ):
        row = psql(f"SELECT count(*), COALESCE(SUM(amount_units),0) FROM {table} WHERE entry_type NOT IN ({types});")
        count, units = map(int, row.split("|"))
        protected[f"{table}_nonusage_count"] = count
        protected[f"{table}_nonusage_units"] = units
    return protected


def stable_workload_placement() -> dict[str, Any]:
    snapshot = control_snapshot()
    return {key: value for key, value in snapshot.items() if key != "mining"}


def migration_applied() -> bool:
    version = MIGRATION[0].replace("'", "''")
    return psql(f"SELECT count(*) FROM schema_migrations WHERE version = '{version}';") == "1"


def apply_migration(source: Path, before_financial: dict[str, int]) -> str:
    if migration_applied():
        return "already-applied"
    path = source / MIGRATION[1]
    if not path.is_file():
        raise RuntimeError(f"migration is missing: {MIGRATION[1]}")
    wrapped = (
        "BEGIN;\nSET LOCAL ROLE " + OWNER_ROLE + ";\n"
        + path.read_text(encoding="utf-8")
        + "\nINSERT INTO schema_migrations(version, applied_at) VALUES ('"
        + MIGRATION[0] + "', EXTRACT(EPOCH FROM NOW()));\nCOMMIT;\n"
    )
    psql(wrapped, timeout=180)
    if financial_snapshot() != before_financial:
        raise RuntimeError("financial state changed during additive migration")
    return "applied"


def verify_schema() -> dict[str, str]:
    columns = psql(
        "SELECT string_agg(column_name, ',' ORDER BY column_name) FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='deployments' AND column_name='name_source';"
    )
    tables = psql(
        "SELECT string_agg(table_name, ',' ORDER BY table_name) FROM information_schema.tables "
        "WHERE table_schema='public' AND table_name IN ('instance_name_sequences','instance_name_reservations');"
    )
    if columns != "name_source" or tables != "instance_name_reservations,instance_name_sequences":
        raise RuntimeError("deployment experience schema is incomplete")
    return {"deployment_columns": columns, "tables": tables}


def install_release(
    source: Path, release_id: str, *, activate: bool = True, retain_assets: bool = False,
    backend_overlay: tuple[str, ...] = (),
) -> dict[str, str]:
    current = APP_ROOT / "current"
    previous = current.resolve()
    if APP_ROOT / "releases" not in previous.parents:
        raise RuntimeError("current commercial symlink is not a managed release")
    release = APP_ROOT / "releases" / release_id
    if release.exists():
        raise RuntimeError(f"commercial release already exists: {release}")
    temporary = APP_ROOT / "releases" / f".{release_id}.{os.getpid()}"
    temporary.mkdir(parents=True, mode=0o750)
    try:
        for name in ("commercial", "coresome", "migrations", "docs", "scripts"):
            tree = previous if backend_overlay else source
            shutil.copytree(tree / name, temporary / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
        for name in backend_overlay:
            shutil.copyfile(source / name, temporary / name)
        shutil.copytree(source / "web" / "dist", temporary / "web" / "dist")
        if retain_assets:
            previous_assets = previous / "web" / "dist" / "assets"
            for asset in previous_assets.iterdir():
                if not asset.is_file() or asset.is_symlink():
                    continue
                target = temporary / "web" / "dist" / "assets" / asset.name
                if not target.exists():
                    shutil.copyfile(asset, target)
        group = grp.getgrnam(SERVICE_USER)
        pwd.getpwnam(SERVICE_USER)
        for path in [temporary, *temporary.rglob("*")]:
            os.chmod(path, 0o750 if path.is_dir() else 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    if activate:
        switch_release(str(release))
    return {"previous": str(previous), "release": str(release)}


def switch_release(path: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    replacement.unlink(missing_ok=True)
    replacement.symlink_to(path)
    os.replace(replacement, APP_ROOT / "current")


def wait_health() -> bool:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.3:29480/healthz", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def public_checks() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for url in (
        "https://coresome.eu/",
        "https://coresome.eu/apps",
        "https://coresome.eu/api/v1/public/offers",
        "https://coresome.eu/api/v1/public/models",
        "https://zecelaexamene.ro/",
        "https://zecelainfo.ro/",
    ):
        try:
            with urllib.request.urlopen(url, timeout=15) as response:
                result[url] = {"http_status": response.status}
        except Exception as error:
            result[url] = {"error": type(error).__name__}
    try:
        version = time.time_ns()
        request = urllib.request.Request(
            f"https://coresome.eu/api/v1/public/models?v={version}",
            headers={"Cache-Control": "no-cache"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            catalog = json.loads(response.read().decode("utf-8"))
        result["model_catalog"] = {
            "count": catalog.get("count", 0),
            "deployable_count": catalog.get("deployable_count", 0),
            "pending_with_configurations": [
                model["id"] for model in catalog.get("models", [])
                if model.get("qualification_state") == "pending" and model.get("configurations")
            ],
        }
        if result["model_catalog"]["pending_with_configurations"]:
            raise RuntimeError("qualified configuration was left permanently pending")
    except Exception as error:
        result["model_catalog"] = {"error": type(error).__name__}
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not args.release_id.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise SystemExit("invalid release id")
    if len(args.backup_sha256) != 64 or any(character not in "0123456789abcdef" for character in args.backup_sha256):
        raise SystemExit("invalid verified backup SHA-256")
    backup_status = json.loads(BACKUP_STATUS.read_text(encoding="utf-8"))
    if backup_status.get("sha256") != args.backup_sha256 or backup_status.get("integrity") != "ok" or backup_status.get("restore_drill") != "ok" or backup_status.get("second_replica_verified") is not True:
        raise SystemExit("verified encrypted backup status does not satisfy the deployment gate")
    before_fleet = control_snapshot()
    before_ids = protected_docker_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected containers are missing")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if not (config.get("payments", {}).get("enabled") and config.get("payments", {}).get("checkout_enabled") and config.get("invoicing", {}).get("enabled")):
        raise SystemExit("payment or invoicing configuration is unexpectedly disabled")
    config_backup = Path(f"/var/backups/coresome-commercial/config-before-{args.release_id}.json")
    config_backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if config_backup.exists():
        raise RuntimeError("configuration backup target already exists")
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    release_state = install_release(args.source, args.release_id)
    stopped = False
    try:
        deploy_started_at = time.time()
        before_financial = financial_snapshot()
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        migration_result = apply_migration(args.source, before_financial)
        schema = verify_schema()
        run(["systemctl", "start", SERVICE], timeout=60)
        stopped = False
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        time.sleep(3)
        after_financial = financial_snapshot()
        exact_financial_keys = (
            "payment_orders", "payment_webhook_events", "invitations",
            "promotional_credit_grants", "invoice_records", "invoice_collections",
            "paid_credit_units", "promotional_units",
        )
        if any(after_financial[key] != before_financial[key] for key in exact_financial_keys):
            raise RuntimeError("protected financial or invitation state changed during deployment")
        after_fleet = control_snapshot()
        if any(after_fleet[key] != before_fleet[key] for key in ("hosts_online", "gpus", "gpu_claims", "active_instances", "claims_sha256", "active_instances_sha256")):
            raise RuntimeError("existing GPU claims or active customer instances changed during deployment")
        if protected_docker_ids() != before_ids:
            raise RuntimeError("protected Docker container identities changed")
        public = public_checks()
        if public.get("model_catalog", {}).get("pending_with_configurations"):
            raise RuntimeError("public model compatibility audit failed")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migration": migration_result,
            "schema": schema,
            "financial_snapshot_before": before_financial,
            "financial_snapshot_after": after_financial,
            "fleet_before": before_fleet,
            "fleet_after": after_fleet,
            "active_customer_work_preserved": True,
            "protected_docker_ids": before_ids,
            "config_backup": str(config_backup),
            "backup_sha256": args.backup_sha256,
            "public_checks": public,
        }
        evidence = Path(f"/var/backups/coresome-commercial/deploy-{args.release_id}.json")
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if stopped:
            switch_release(release_state["previous"])
            subprocess.run(["systemctl", "start", SERVICE], check=False)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
