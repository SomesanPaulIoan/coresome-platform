#!/usr/bin/env python3
"""Incremental global fiscal-group checkout deployment.

The script changes only the isolated Coresome commercial release and service.
It requires a verified encrypted all-service backup, removes retired duplicate
activation switches from runtime configuration, applies an additive migration,
and verifies the preserved financial and fleet state.
"""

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
TERMS_VERSION = "commercial-2026-12-25"
PRIVACY_VERSION = "commercial-2026-12-25"
MIGRATIONS = (
    (
        "postgres:018_phase10_global_checkout",
        Path("commercial/migrations/postgres/018_phase10_global_checkout.sql"),
    ),
    (
        "postgres:019_eu_us_individual_checkout",
        Path("commercial/migrations/postgres/019_eu_us_individual_checkout.sql"),
    ),
    (
        "postgres:020_global_checkout_exceptions",
        Path("commercial/migrations/postgres/020_global_checkout_exceptions.sql"),
    ),
    (
        "postgres:021_unrestricted_global_checkout",
        Path("commercial/migrations/postgres/021_unrestricted_global_checkout.sql"),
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


def control_snapshot() -> dict[str, Any]:
    script = r"""
import json, psycopg
from pathlib import Path
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
with psycopg.connect(dsn, autocommit=True) as connection:
    print(json.dumps({
        'hosts_online': int(connection.execute(
            "select count(*) from hosts where status='ONLINE'"
        ).fetchone()[0]),
        'gpus': int(connection.execute('select count(*) from gpus').fetchone()[0]),
        'gpu_states': {
            str(row[0]): int(row[1]) for row in connection.execute(
                'select state, count(*) from gpus group by state order by state'
            )
        },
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
        raise RuntimeError("could not verify control-plane fleet state")
    return json.loads(completed.stdout)


def validate_config(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    company = config.get("legal_company") or {}
    if not (payments.get("enabled") and payments.get("checkout_enabled")):
        raise RuntimeError("production checkout must remain enabled")
    if payments.get("webhook_url") != (
        "https://coresome.eu/api/v1/payments/revolut/webhook"
    ):
        raise RuntimeError("production Revolut webhook URL is not preserved")
    for field in ("secret_key_file", "webhook_secret_file"):
        if not str(payments.get(field) or ""):
            raise RuntimeError(f"payments.{field} is not configured")
    if not (
        invoicing.get("enabled")
        and invoicing.get("series") == "CORE"
        and str(invoicing.get("company_tax_id")) == "53193948"
        and invoicing.get("record_collection") is True
    ):
        raise RuntimeError("approved CORE invoicing configuration is incomplete")
    # Production intentionally inherits the pinned legal company from
    # commercial/config.py. If a deployment later overrides it, that override
    # must still identify the verified issuer.
    if company and company.get("legal_name") != "ZECE LA GRILE S.R.L.":
        raise RuntimeError("unexpected operating company")
    if company and str(company.get("tax_id")) != "53193948":
        raise RuntimeError("unexpected operating company tax id")
    if config.get("funding_mode") not in {None, "real"}:
        raise RuntimeError("simulated funding configuration must not exist")
    if (config.get("email_delivery") or {}).get("enabled") is not True:
        raise RuntimeError("production transactional email must remain enabled")


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders",
        "payment_webhook_events",
        "real_credit_ledger",
        "promotional_credit_ledger",
        "invoice_records",
        "invoice_collections",
    )
    values = {table: int(psql(f"SELECT count(*) FROM {table};")) for table in tables}
    values["paid_credit_units"] = int(
        psql(
            "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger "
            "WHERE entry_type='CREDIT_PURCHASE';"
        )
    )
    return values


def migration_applied(version: str) -> bool:
    return psql(
        "SELECT count(*) FROM schema_migrations "
        f"WHERE version = '{version}';"
    ) == "1"


def apply_migrations(source: Path, before: dict[str, int]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for version, relative in MIGRATIONS:
        if migration_applied(version):
            results.append({"version": version, "result": "already-applied"})
            continue
        migration = source / relative
        if not migration.is_file():
            raise RuntimeError(f"migration is missing: {relative}")
        wrapped = (
            "BEGIN;\n"
            f"SET LOCAL ROLE {OWNER_ROLE};\n"
            + migration.read_text(encoding="utf-8")
            + "\nINSERT INTO schema_migrations(version, applied_at) "
            + f"VALUES ('{version}', EXTRACT(EPOCH FROM NOW()));\n"
            + "COMMIT;\n"
        )
        psql(wrapped, timeout=180)
        if financial_snapshot() != before:
            raise RuntimeError(
                "financial table counts or purchased-credit sum changed during migration"
            )
        results.append({"version": version, "result": "applied"})
    return results


def verify_policy_state() -> dict[str, Any]:
    raw = psql(
        "SELECT json_build_object("
        "'active_domestic_policies',(SELECT count(*) FROM tax_policies "
        "WHERE country_code='RO' AND status='APPROVED' AND vies_required=0),"
        "'active_eu_consumer_policies',(SELECT count(*) FROM tax_policies "
        "WHERE country_code='EU' AND status='APPROVED' "
        "AND fiscal_group_id IN ('EU_INDIVIDUAL','EU_BUSINESS') "
        "AND turnover_policy_id='eu-tbe-b2c-10000-eur'),"
        "'active_non_eu_policies',(SELECT count(*) FROM tax_policies "
        "WHERE country_code='XX' AND status='APPROVED' "
        "AND fiscal_group_id IN ('NON_EU_INDIVIDUAL','NON_EU_BUSINESS')),"
        "'global_non_eu_policies',(SELECT count(*) FROM tax_policies "
        "WHERE country_code='XX' AND status='APPROVED' "
        "AND country_codes_json='[]' AND region_codes_json='[]'),"
        "'active_checkout_exceptions',(SELECT count(*) FROM checkout_policy_exceptions "
        "WHERE status='ACTIVE'),"
        "'retired_non_eu_business_any',(SELECT status FROM tax_policies "
        "WHERE id='approved-xx-business-any-v1'),"
        "'active_eu_reverse_charge',(SELECT count(*) FROM tax_policies "
        "WHERE country_code='EU' AND vat_registered='YES' "
        "AND status='APPROVED' AND vies_required=1),"
        "'retired_eu_reverse_draft',(SELECT status FROM tax_policies "
        "WHERE id='draft-eu-business-yes-v1'),"
        "'fiscal_group_count',(SELECT count(*) FROM fiscal_policy_groups),"
        "'active_fiscal_declarations',(SELECT count(*) FROM seller_fiscal_declarations "
        "WHERE status='ACTIVE' AND id='eu-b2c-below-10k-2026-12-24'),"
        "'owner_trial_status',(SELECT status FROM tax_policies "
        "WHERE id='ro-individual-owner-test-2026-12-23'),"
        "'active_international_policies',(SELECT count(*) FROM tax_policies "
        "WHERE country_code NOT IN ('RO','US') AND status='APPROVED' "
        "AND customer_type<>'INDIVIDUAL')"
        ");"
    )
    result = json.loads(raw)
    if result["active_domestic_policies"] != 3:
        raise RuntimeError("expected three general Romanian checkout policies")
    if result["active_eu_consumer_policies"] != 2:
        raise RuntimeError("expected reusable EU individual and non-VAT business policies")
    if result["active_non_eu_policies"] != 3:
        raise RuntimeError("expected global non-EU individual and business VAT policies")
    if result["global_non_eu_policies"] != 3:
        raise RuntimeError("non-EU group policies still contain a geographic allowlist")
    if result["active_checkout_exceptions"] != 0:
        raise RuntimeError("static geographic checkout exceptions are still active")
    if result["retired_non_eu_business_any"] != "RETIRED":
        raise RuntimeError("legacy non-EU business allowlist policy must be retired")
    if result["active_eu_reverse_charge"] != 1:
        raise RuntimeError("global EU business reverse-charge policy is not active")
    if result["retired_eu_reverse_draft"] != "RETIRED":
        raise RuntimeError("legacy EU reverse-charge draft must be retired")
    if result["fiscal_group_count"] != 6:
        raise RuntimeError("expected all six commercial fiscal groups")
    if result["active_fiscal_declarations"] != 1:
        raise RuntimeError("active EU threshold factual declaration is missing")
    if result["owner_trial_status"] != "RETIRED":
        raise RuntimeError("owner-only trial policy must be retired")
    return result


def remove_retired_allowlist(config_path: Path, config: dict[str, Any]) -> Path:
    payments = config.setdefault("payments", {})
    payments.pop("checkout_restrict_to_allowlist", None)
    payments.pop("checkout_allowed_user_ids", None)
    config.setdefault("invoicing", {}).pop("fiscal_gate_approved", None)
    billing = config.setdefault("billing", {})
    billing["terms_version"] = TERMS_VERSION
    billing["privacy_version"] = PRIVACY_VERSION
    stat = config_path.stat()
    temporary = config_path.with_name(f".{config_path.name}.phase10-{os.getpid()}")
    serialized = json.dumps(config, indent=2, sort_keys=True) + "\n"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.chown(temporary, stat.st_uid, stat.st_gid)
        os.chmod(temporary, stat.st_mode & 0o777)
        os.replace(temporary, config_path)
    except BaseException:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        raise
    return temporary


def restore_config_backup(
    config_path: Path, backup_path: Path, original_stat: os.stat_result
) -> None:
    temporary = config_path.with_name(
        f".{config_path.name}.phase10-restore-{os.getpid()}"
    )
    shutil.copyfile(backup_path, temporary)
    os.chown(temporary, original_stat.st_uid, original_stat.st_gid)
    os.chmod(temporary, original_stat.st_mode & 0o777)
    os.replace(temporary, config_path)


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
        "https://coresome.eu/terms",
        "https://coresome.eu/payment-credit-policy",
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
    before_control = control_snapshot()
    if (
        before_control["hosts_online"] != 4
        or before_control["gpus"] != 20
        or before_control["gpu_claims"] != 0
        or before_control["active_instances"] != 0
    ):
        raise SystemExit("fleet or active-work precondition is not satisfied")
    before_ids = protected_docker_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected or PostgreSQL containers are missing")
    original_config_stat = CONFIG_PATH.stat()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    config_backup = (
        Path("/var/backups/coresome-commercial")
        / f"config-before-phase10-{args.release_id}.json"
    )
    if config_backup.exists():
        raise RuntimeError("config backup target already exists")
    config_backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    release_state = install_release(args.source, args.release_id)
    stopped = False
    try:
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        before = financial_snapshot()
        migrations = apply_migrations(args.source, before)
        policies = verify_policy_state()
        remove_retired_allowlist(CONFIG_PATH, config)
        run(["systemctl", "start", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        after_ids = protected_docker_ids()
        if after_ids != before_ids:
            raise RuntimeError("Docker container identities changed")
        if financial_snapshot() != before:
            raise RuntimeError("financial snapshot changed during deployment")
        after_control = control_snapshot()
        if after_control != before_control:
            raise RuntimeError("control-plane fleet state changed during deployment")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migrations": migrations,
            "policies": policies,
            "financial_snapshot": before,
            "fleet_before": before_control,
            "fleet_after": after_control,
            "protected_docker_ids_before": before_ids,
            "protected_docker_ids_after": after_ids,
            "protected_docker_ids_unchanged": True,
            "public_sites": public_checks(),
            "backup_file": str(args.backup_file),
            "backup_sha256": observed,
            "config_backup": str(config_backup),
            "checkout_scope": "all_approved_accounts",
            "terms_version": TERMS_VERSION,
            "privacy_version": PRIVACY_VERSION,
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
            restore_config_backup(
                CONFIG_PATH, config_backup, original_config_stat
            )
            subprocess.run(["systemctl", "start", SERVICE], check=False)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
