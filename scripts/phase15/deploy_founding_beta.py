#!/usr/bin/env python3
"""Deploy the invitation-only Coresome Founding Beta commercial release."""

from __future__ import annotations

import argparse
import grp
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
BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
MIGRATIONS = (
    (
        "postgres:026_founding_beta_invitations",
        Path("commercial/migrations/postgres/026_founding_beta_invitations.sql"),
    ),
)


def run(args: list[str], *, timeout: int = 120) -> str:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(args[:3])}")
    return completed.stdout.strip()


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
        raise RuntimeError("PostgreSQL command failed: " + completed.stderr.decode("utf-8", errors="replace")[-500:])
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
    )
    return sorted(raw.splitlines())


def control_snapshot() -> dict[str, Any]:
    script = r"""
import json, psycopg
from pathlib import Path
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
with psycopg.connect(dsn, autocommit=True) as connection:
    print(json.dumps({
        'hosts_online': int(connection.execute("select count(*) from hosts where status='ONLINE'").fetchone()[0]),
        'gpus': int(connection.execute('select count(*) from gpus').fetchone()[0]),
        'mining': int(connection.execute("select count(*) from gpus where state='MINING'").fetchone()[0]),
        'gpu_claims': int(connection.execute('select count(*) from gpu_claims').fetchone()[0]),
        'active_instances': int(connection.execute("select count(*) from instances where status not in ('FAILED','TERMINATED')").fetchone()[0]),
    }))
"""
    return json.loads(run(["python3", "-c", script], timeout=30))


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders",
        "payment_webhook_events",
        "invitations",
        "real_credit_ledger",
        "promotional_credit_ledger",
        "promotional_credit_grants",
        "invoice_records",
        "invoice_collections",
    )
    values = {table: int(psql(f"SELECT count(*) FROM {table};")) for table in tables}
    values["paid_credit_units"] = int(
        psql("SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger WHERE entry_type='CREDIT_PURCHASE';")
    )
    values["real_ledger_net_units"] = int(
        psql("SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger;")
    )
    values["promotion_campaigns"] = int(psql("SELECT count(*) FROM promotion_campaigns;"))
    return values


def usage_closure_state() -> dict[str, int]:
    raw = psql(
        """
        SELECT jsonb_build_object(
          'open_usage_snapshots',(
            SELECT count(*) FROM usage_snapshots WHERE stopped_at IS NULL
          ),
          'unbilled_usage_snapshots',(
            SELECT count(*) FROM usage_snapshots WHERE billed = 0
          )
        );
        """
    )
    return {key: int(value) for key, value in json.loads(raw).items()}


def wait_usage_closed(*, timeout: float = 120) -> dict[str, int]:
    deadline = time.monotonic() + timeout
    last: dict[str, int] = {}
    while time.monotonic() < deadline:
        last = usage_closure_state()
        if last == {"open_usage_snapshots": 0, "unbilled_usage_snapshots": 0}:
            return last
        time.sleep(2)
    raise RuntimeError(f"terminated usage snapshots did not reconcile: {last}")


def migration_applied(version: str) -> bool:
    return psql("SELECT count(*) FROM schema_migrations WHERE version = '" + version + "';") == "1"


def apply_migrations(source: Path, before: dict[str, int]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for version, relative in MIGRATIONS:
        if migration_applied(version):
            results.append({"version": version, "result": "already-applied"})
            continue
        sql_path = source / relative
        if not sql_path.is_file():
            raise RuntimeError(f"migration is missing: {relative}")
        wrapped = (
            "BEGIN;\n"
            f"SET LOCAL ROLE {OWNER_ROLE};\n"
            + sql_path.read_text(encoding="utf-8")
            + "\nINSERT INTO schema_migrations(version, applied_at) VALUES ('"
            + version
            + "', EXTRACT(EPOCH FROM NOW()));\nCOMMIT;\n"
        )
        psql(wrapped, timeout=180)
        if financial_snapshot() != before:
            raise RuntimeError("financial snapshot changed during Founding Beta migration")
        results.append({"version": version, "result": "applied"})
    return results


def verify_founding_beta_schema() -> dict[str, Any]:
    raw = psql(
        """
        SELECT jsonb_build_object(
          'new_columns',(
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema='public' AND table_name='promotion_campaigns'
              AND column_name IN (
                'invitation_limit','redemption_limit',
                'face_value_limit_units','invitation_message_template'
              )
          ),
          'legacy_triggers',(
            SELECT count(*) FROM pg_trigger
            WHERE NOT tgisinternal AND tgname IN (
              'promotion_campaign_limits_immutable',
              'promotion_campaign_invitation_limit',
              'promotion_campaign_redemption_limit'
            )
          ),
          'new_triggers',(
            SELECT count(*) FROM pg_trigger
            WHERE NOT tgisinternal AND tgname IN (
              'promotion_campaign_credit_fixed',
              'promotion_campaign_financial_terms_immutable',
              'promotion_campaign_invitation_guard',
              'promotion_campaign_redemption_guard'
            )
          ),
          'tables',(
            SELECT count(*) FROM information_schema.tables
            WHERE table_schema='public' AND table_name IN (
              'promotion_batches','promotion_access_controls',
              'beta_activation_acknowledgements'
            )
          ),
          'new_table_privileges',(
            SELECT count(*) FROM information_schema.role_table_grants
            WHERE grantee='coresome_commercial_app'
              AND table_name IN (
                'promotion_batches','promotion_access_controls',
                'beta_activation_acknowledgements'
              )
              AND privilege_type IN ('SELECT','INSERT','UPDATE','DELETE')
          ),
          'campaigns',(SELECT count(*) FROM promotion_campaigns),
          'matching_founding_campaigns',(
            SELECT count(*) FROM promotion_campaigns
            WHERE id='founding-beta-001'
              AND name='Coresome Founding Beta'
              AND enabled=0 AND archived_at IS NULL
              AND credit_units=1000000000
              AND invitation_expires_days=30
              AND credit_expires_days=30
              AND invitation_limit IS NULL
              AND redemption_limit IS NULL
              AND face_value_limit_units IS NULL
              AND invitation_message_template LIKE '%[Invitation Link]%'
              AND char_length(invitation_message_template) > 1000
              AND invitation_message_template !~ '(cor_|inv_)[A-Za-z0-9_-]{20,}'
          ),
          'founding_invitations',(
            SELECT count(*) FROM invitations WHERE campaign_id='founding-beta-001'
          ),
          'founding_grants',(
            SELECT count(*) FROM promotional_credit_grants WHERE campaign_id='founding-beta-001'
          ),
          'controls',(
            SELECT count(*) FROM promotion_access_controls
            WHERE id=1 AND redemptions_enabled=1 AND beta_provisioning_enabled=1
          )
        );
        """
    )
    result = json.loads(raw)
    if (
        result["new_columns"] != 4
        or result["legacy_triggers"] != 0
        or result["new_triggers"] != 4
        or result["tables"] != 3
        or result["new_table_privileges"] != 12
        or result["controls"] != 1
    ):
        raise RuntimeError(f"Founding Beta schema is incomplete: {result}")
    if result["campaigns"] not in {0, 1} or (
        result["campaigns"] == 1
        and result["matching_founding_campaigns"] != 1
    ):
        raise RuntimeError(f"unexpected Founding Beta campaign state: {result}")
    return result


def validate_config(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    if not (payments.get("enabled") and payments.get("checkout_enabled")):
        raise RuntimeError("production checkout must remain enabled")
    if not (invoicing.get("enabled") and invoicing.get("series") == "CORE"):
        raise RuntimeError("CORE invoicing configuration must be preserved")
    if (config.get("email_delivery") or {}).get("enabled") is not True:
        raise RuntimeError("transactional email must remain enabled")
    if config.get("registration_mode") != "invite":
        raise RuntimeError("registration must remain invitation-only")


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
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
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
            with urllib.request.urlopen("http://127.0.0.3:29480/healthz", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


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
    if not args.backup_sha256 or any(
        character not in "0123456789abcdef" for character in args.backup_sha256
    ) or len(args.backup_sha256) != 64:
        raise SystemExit("invalid verified backup SHA-256")
    if not BACKUP_STATUS.is_file():
        raise SystemExit("verified backup status summary is missing")
    backup_status = json.loads(BACKUP_STATUS.read_text(encoding="utf-8"))
    if (
        backup_status.get("sha256") != args.backup_sha256
        or backup_status.get("integrity") != "ok"
        or backup_status.get("restore_drill") != "ok"
        or backup_status.get("second_replica_verified") is not True
        or int(backup_status.get("active_claims") or 0) != 0
    ):
        raise SystemExit("verified backup status does not satisfy deployment gate")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    before_fleet = control_snapshot()
    if before_fleet != {
        "hosts_online": 4,
        "gpus": 20,
        "mining": 20,
        "gpu_claims": 0,
        "active_instances": 0,
    }:
        raise SystemExit(f"fleet precondition failed: {before_fleet}")
    before_ids = protected_docker_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected containers are missing")
    release_state = install_release(args.source, args.release_id)
    stopped = False
    try:
        deploy_started_at = time.time()
        before_financial = financial_snapshot()
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        migrations = apply_migrations(args.source, before_financial)
        founding_schema = verify_founding_beta_schema()
        run(["systemctl", "start", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        usage_closed = wait_usage_closed()
        after_financial = financial_snapshot()
        if protected_docker_ids() != before_ids:
            raise RuntimeError("protected container identities changed")
        stable_financial_keys = (
            "payment_orders",
            "payment_webhook_events",
            "invitations",
            "promotional_credit_ledger",
            "promotional_credit_grants",
            "invoice_records",
            "invoice_collections",
            "paid_credit_units",
            "promotion_campaigns",
        )
        if any(
            after_financial[key] != before_financial[key]
            for key in stable_financial_keys
        ):
            raise RuntimeError("protected financial state changed during deployment")
        corrections = json.loads(
            psql(
                f"""
                SELECT jsonb_build_object(
                  'count',count(*),
                  'units',COALESCE(SUM(amount_units),0)
                ) FROM real_credit_ledger
                WHERE entry_type='CORRECTION'
                  AND reference_type='usage_snapshot'
                  AND created_at >= {float(deploy_started_at)};
                """
            )
        )
        if (
            after_financial["real_credit_ledger"]
            - before_financial["real_credit_ledger"]
            != int(corrections["count"])
            or after_financial["real_ledger_net_units"]
            - before_financial["real_ledger_net_units"]
            != int(corrections["units"])
        ):
            raise RuntimeError("unexpected paid-ledger change during deployment")
        if control_snapshot() != before_fleet:
            raise RuntimeError("fleet state changed during deployment")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migrations": migrations,
            "founding_beta_schema": founding_schema,
            "financial_snapshot": before_financial,
            "post_deployment_financial_snapshot": after_financial,
            "usage_closed": usage_closed,
            "usage_reconciliations": corrections,
            "fleet": before_fleet,
            "protected_docker_ids": before_ids,
            "backup_file": backup_status.get("file"),
            "backup_sha256": args.backup_sha256,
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
