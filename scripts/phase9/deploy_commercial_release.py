#!/usr/bin/env python3
"""Incremental Phase 9 commercial payment activation deployment."""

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
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
DATABASE = "coresome_commercial"
OWNER_ROLE = "coresome_commercial_owner"
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
MIGRATIONS = (
    (
        "postgres:017_phase9_commercial_activation",
        Path("commercial/migrations/postgres/017_phase9_commercial_activation.sql"),
    ),
)


def run(args: list[str], *, timeout: int = 120) -> dict[str, str]:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(args[:3])}"
        )
    return {
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def psql(sql: str, *, timeout: int = 120) -> str:
    completed = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "coresome-postgres",
            "psql",
            "-X",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            DATABASE,
        ],
        input=sql.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("PostgreSQL command failed")
    return completed.stdout.decode("utf-8").strip()


def protected_docker_ids() -> list[str]:
    raw = run(
        [
            "docker",
            "ps",
            "-q",
            "--filter",
            "name=zle-prod-",
            "--filter",
            "name=coresome-postgres",
        ],
        timeout=30,
    )["stdout"]
    return sorted(raw.splitlines())


def active_work() -> dict[str, int]:
    script = r"""
import json, psycopg
from pathlib import Path
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
with psycopg.connect(dsn, autocommit=True) as connection:
    print(json.dumps({
        'gpu_claims': int(connection.execute('select count(*) from gpu_claims').fetchone()[0]),
        'active_instances': int(connection.execute(
            "select count(*) from instances where status in ('RESERVED','PROVISIONING','READY','STOPPING','STARTING','TERMINATING','INTERRUPTED')"
        ).fetchone()[0]),
    }))
"""
    completed = subprocess.run(
        ["python3", "-c", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("could not verify active customer work")
    return {key: int(value) for key, value in json.loads(completed.stdout).items()}


def validate_config(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    if not (payments.get("enabled") and payments.get("checkout_enabled")):
        raise RuntimeError("approved production checkout must remain enabled")
    if not payments.get("checkout_restrict_to_allowlist"):
        raise RuntimeError("the restricted checkout allowlist must remain enabled")
    if not payments.get("checkout_allowed_user_ids"):
        raise RuntimeError("the checkout allowlist is empty")
    if payments.get("webhook_url") != (
        "https://coresome.eu/api/v1/payments/revolut/webhook"
    ):
        raise RuntimeError("the production Revolut webhook URL is not preserved")
    if not (
        invoicing.get("enabled")
        and invoicing.get("fiscal_gate_approved")
        and invoicing.get("series") == "CORE"
        and str(invoicing.get("company_tax_id")) == "53193948"
    ):
        raise RuntimeError("approved production CORE invoicing configuration is missing")
    if config.get("funding_mode") not in {None, "real"}:
        raise RuntimeError("simulated funding configuration must not exist")
    if (config.get("email_delivery") or {}).get("enabled") is not True:
        raise RuntimeError("production transactional email must remain enabled")


def migration_applied(version: str) -> bool:
    return psql(
        "SELECT count(*) FROM schema_migrations "
        f"WHERE version = '{version}';"
    ) == "1"


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders",
        "payment_webhook_events",
        "real_credit_ledger",
        "promotional_credit_ledger",
        "invoice_records",
    )
    values: dict[str, int] = {}
    for table in tables:
        values[table] = int(psql(f"SELECT count(*) FROM {table};"))
    values["paid_credit_units"] = int(
        psql(
            "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger "
            "WHERE entry_type='CREDIT_PURCHASE';"
        )
    )
    return values


def apply_migrations(source: Path, snapshot_before: dict[str, int]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for version, relative in MIGRATIONS:
        if migration_applied(version):
            results.append({"version": version, "result": "already-applied"})
            continue
        migration = source / relative
        if not migration.is_file():
            raise RuntimeError(f"migration is missing: {relative}")
        sql = migration.read_text(encoding="utf-8")
        wrapped = (
            "BEGIN;\n"
            f"SET LOCAL ROLE {OWNER_ROLE};\n"
            + sql
            + "\nINSERT INTO schema_migrations(version, applied_at) "
            + f"VALUES ('{version}', EXTRACT(EPOCH FROM NOW()));\n"
            + "COMMIT;\n"
        )
        psql(wrapped, timeout=180)
        if financial_snapshot() != snapshot_before:
            raise RuntimeError(
                "financial table counts or purchased-credit sum changed during migration"
            )
        results.append({"version": version, "result": "applied"})
    return results


def verify_schema() -> dict[str, Any]:
    columns = psql(
        "SELECT string_agg(column_name, ',' ORDER BY column_name) "
        "FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='invoice_records' "
        "AND column_name IN ('pdf_status','pdf_bytes','pdf_attempt_count',"
            "'pdf_next_attempt_at','pdf_locked_until','pdf_last_error','pdf_fetched_at',"
            "'efactura_status','efactura_note','efactura_evidence_ref',"
            "'efactura_updated_by','efactura_updated_at');"
    )
    tables = psql(
        "SELECT string_agg(table_name, ',' ORDER BY table_name) "
        "FROM information_schema.tables WHERE table_schema='public' "
        "AND table_name IN ('invoice_delivery_controls','balance_notification_states',"
            "'balance_notification_settings','invoice_collections',"
            "'fiscal_threshold_policies','fiscal_threshold_states',"
            "'fiscal_threshold_notifications');"
    )
    if len(columns.split(",")) != 12:
        raise RuntimeError("invoice PDF cache schema is incomplete")
    if len(tables.split(",")) != 7:
        raise RuntimeError("billing support and fiscal threshold tables are incomplete")
    profile_columns = psql(
        "SELECT string_agg(column_name, ',' ORDER BY column_name) "
        "FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='billing_profiles' "
        "AND column_name IN ('profile_label','archived_at','vat_status');"
    )
    if profile_columns != "archived_at,profile_label,vat_status":
        raise RuntimeError("billing profile management schema is incomplete")
    invoice_reporting_columns = psql(
        "SELECT string_agg(column_name, ',' ORDER BY column_name) "
        "FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='invoice_records' "
        "AND column_name IN ('reporting_currency','reporting_exchange_rate',"
        "'reporting_exchange_rate_date','reporting_exchange_rate_source');"
    )
    if invoice_reporting_columns != (
        "reporting_currency,reporting_exchange_rate,"
        "reporting_exchange_rate_date,reporting_exchange_rate_source"
    ):
        raise RuntimeError("invoice reporting-currency schema is incomplete")
    tax_policy_columns = psql(
        "SELECT string_agg(column_name, ',' ORDER BY column_name) "
        "FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name='tax_policies' "
        "AND column_name IN ('reporting_note','smartbill_tax_name',"
        "'revolut_currency_ready','smartbill_currency_ready');"
    )
    if tax_policy_columns != (
        "reporting_note,revolut_currency_ready,"
        "smartbill_currency_ready,smartbill_tax_name"
    ):
        raise RuntimeError("checkout tax-policy metadata schema is incomplete")
    return {
        "invoice_pdf_columns": columns,
        "support_tables": tables,
        "billing_profile_columns": profile_columns,
        "invoice_reporting_columns": invoice_reporting_columns,
        "tax_policy_columns": tax_policy_columns,
    }


def install_release(source: Path, release_id: str) -> dict[str, str]:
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
            shutil.copytree(
                source / name,
                temporary / name,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", ".pytest_cache"
                ),
            )
        shutil.copytree(source / "web" / "dist", temporary / "web" / "dist")
        group = grp.getgrnam(SERVICE_USER)
        pwd.getpwnam(SERVICE_USER)
        for path in [temporary, *temporary.rglob("*")]:
            os.chmod(path, 0o750 if path.is_dir() else 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    replacement = APP_ROOT / "current.next"
    try:
        replacement.unlink()
    except FileNotFoundError:
        pass
    replacement.symlink_to(release)
    os.replace(replacement, current)
    return {"previous": str(previous), "release": str(release)}


def switch_release(path: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    try:
        replacement.unlink()
    except FileNotFoundError:
        pass
    replacement.symlink_to(path)
    os.replace(replacement, APP_ROOT / "current")


def wait_health() -> bool:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                "http://127.0.0.3:29480/healthz", timeout=2
            ) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def public_checks() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for url in (
        "https://coresome.eu/",
        "https://coresome.eu/docs",
        "https://coresome.eu/sitemap.xml",
        "https://coresome.eu/api/v1/public/status",
        "https://zecelaexamene.ro/",
        "https://zecelainfo.ro/",
    ):
        try:
            with urllib.request.urlopen(url, timeout=15) as response:
                result[url] = {"http_status": response.status}
        except Exception as error:
            result[url] = {"error": type(error).__name__}
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not args.release_id.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise SystemExit("invalid release id")
    if not args.backup_file.is_file() or args.backup_file.stat().st_size < 1024:
        raise SystemExit("verified encrypted backup is required")
    sidecar = Path(f"{args.backup_file}.sha256")
    if not sidecar.is_file():
        raise SystemExit("backup checksum sidecar is required")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    observed = hashlib.sha256(args.backup_file.read_bytes()).hexdigest()
    if observed != expected:
        raise SystemExit("backup checksum mismatch")
    work = active_work()
    if any(work.values()):
        raise SystemExit(f"active customer work exists: {work}")
    before_ids = protected_docker_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected or PostgreSQL containers are missing")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    release_state = install_release(args.source, args.release_id)
    stopped = False
    try:
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        before = financial_snapshot()
        migrations = apply_migrations(args.source, before)
        schema = verify_schema()
        run(["systemctl", "start", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        after_ids = protected_docker_ids()
        if after_ids != before_ids:
            raise RuntimeError("Docker container identities changed")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migrations": migrations,
            "schema": schema,
            "financial_snapshot": before,
            "protected_docker_ids_before": before_ids,
            "protected_docker_ids_after": after_ids,
            "protected_docker_ids_unchanged": True,
            "public_sites": public_checks(),
            "backup_file": str(args.backup_file),
            "backup_sha256": observed,
            "payment_config_preserved": True,
            "invoice_config_preserved": True,
        }
        evidence = Path(
            f"/var/backups/coresome-commercial/deploy-{args.release_id}.json"
        )
        evidence.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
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
