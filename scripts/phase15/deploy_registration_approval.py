#!/usr/bin/env python3
"""Deploy invitation registration and reissue support without disrupting fleet.

The deployment applies the additive invitation-reissue migration, preserves
active workloads, mining, protected containers and existing records, and
restarts only the commercial service.
"""

from __future__ import annotations

import argparse
import grp
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
OWNER_ROLE = "coresome_commercial_owner"
PROTECTED_ORIGIN = "https://zecelaexamene.ro/"
HEALTH_URL = "http://127.0.0.3:29480/healthz"
MIGRATIONS = (
    (
        "postgres:028_invitation_reissue",
        Path("commercial/migrations/postgres/028_invitation_reissue.sql"),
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
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(args[:3])}"
        )
    return completed.stdout.strip()


def psql(database: str, sql: str, *, timeout: int = 120) -> str:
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
            database,
        ],
        input=sql.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "PostgreSQL command failed: "
            + completed.stderr.decode("utf-8", errors="replace")[-500:]
        )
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
    raw = psql(
        "coresome_control",
        """
        SELECT json_build_object(
          'hosts_online',(SELECT count(*) FROM hosts WHERE status='ONLINE'),
          'gpus',(SELECT count(*) FROM gpus),
          'mining',(SELECT count(*) FROM gpus WHERE state='MINING'),
          'gpu_claims',(SELECT count(*) FROM gpu_claims),
          'active_instances',(
            SELECT count(*) FROM instances
            WHERE status NOT IN ('FAILED','TERMINATED')
          ),
          'gpu_state_fingerprint',(
            SELECT COALESCE(md5(string_agg(
              gpu_uuid || ':' || state, ',' ORDER BY gpu_uuid
            )),md5('')) FROM gpus
          ),
          'claim_fingerprint',(
            SELECT COALESCE(md5(string_agg(
              gpu_uuid, ',' ORDER BY gpu_uuid
            )),md5('')) FROM gpu_claims
          )
        );
        """,
        timeout=30,
    )
    return json.loads(raw)


def commercial_snapshot(*, before_epoch: float | None = None) -> dict[str, Any]:
    created_filter = (
        f" WHERE created_at < {float(before_epoch):.6f}"
        if before_epoch is not None
        else ""
    )
    pending_filter = (
        f" WHERE status='PENDING' AND created_at < {float(before_epoch):.6f}"
        if before_epoch is not None
        else " WHERE status='PENDING'"
    )
    raw = psql(
        "coresome_commercial",
        f"""
        SELECT json_build_object(
          'users_fingerprint',(
            SELECT COALESCE(md5(string_agg(
              id || ':' || status || ':' || email_verified || ':' ||
              COALESCE(approved_at::text,''), ',' ORDER BY id
            )),md5('')) FROM users{created_filter}
          ),
          'pending_users_fingerprint',(
            SELECT COALESCE(md5(string_agg(
              id || ':' || email_verified || ':' ||
              COALESCE(approved_at::text,''), ',' ORDER BY id
            )),md5('')) FROM users{pending_filter}
          ),
          'campaign_state',(
            SELECT COALESCE(json_agg(json_build_object(
              'id',id,'enabled',enabled,'archived_at',archived_at
            ) ORDER BY id),'[]'::json) FROM promotion_campaigns
          ),
          'schema_migrations',(
            SELECT count(*) || ':' || COALESCE(md5(string_agg(
              version, ',' ORDER BY version
            )),md5('')) FROM schema_migrations
          ),
          'counts',json_build_object(
            'payment_orders',(SELECT count(*) FROM payment_orders),
            'payment_webhook_events',(SELECT count(*) FROM payment_webhook_events),
            'invitations',(SELECT count(*) FROM invitations),
            'promotional_credit_grants',(
              SELECT count(*) FROM promotional_credit_grants
            ),
            'promotional_credit_ledger',(
              SELECT count(*) FROM promotional_credit_ledger
            ),
            'real_credit_ledger',(SELECT count(*) FROM real_credit_ledger),
            'invoice_records',(SELECT count(*) FROM invoice_records),
            'invoice_collections',(SELECT count(*) FROM invoice_collections),
            'promotion_campaigns',(SELECT count(*) FROM promotion_campaigns)
          ),
          'paid_credit_purchase_units',(
            SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger
            WHERE entry_type='CREDIT_PURCHASE'
          )
        );
        """,
        timeout=60,
    )
    return json.loads(raw)


def validate_backup(backup_sha256: str) -> dict[str, Any]:
    if (
        len(backup_sha256) != 64
        or any(character not in "0123456789abcdef" for character in backup_sha256)
    ):
        raise RuntimeError("invalid verified backup SHA-256")
    if not BACKUP_STATUS.is_file():
        raise RuntimeError("verified backup status summary is missing")
    status = json.loads(BACKUP_STATUS.read_text(encoding="utf-8"))
    if (
        status.get("sha256") != backup_sha256
        or status.get("integrity") != "ok"
        or status.get("restore_drill") != "ok"
        or status.get("second_replica_verified") is not True
    ):
        raise RuntimeError("verified backup status does not satisfy deployment gate")
    return status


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


def migration_applied(version: str) -> bool:
    return (
        psql(
            "coresome_commercial",
            "SELECT count(*) FROM schema_migrations WHERE version = '"
            + version
            + "';",
        )
        == "1"
    )


def apply_migrations(
    source: Path, before_commercial: dict[str, Any]
) -> list[dict[str, str]]:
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
        psql("coresome_commercial", wrapped, timeout=180)
        after = commercial_snapshot()
        for key in (
            "users_fingerprint",
            "pending_users_fingerprint",
            "campaign_state",
            "counts",
            "paid_credit_purchase_units",
        ):
            if after[key] != before_commercial[key]:
                raise RuntimeError(f"protected commercial state changed during migration: {key}")
        results.append({"version": version, "result": "applied"})
    return results


def verify_invitation_reissue_schema() -> dict[str, Any]:
    raw = psql(
        "coresome_commercial",
        """
        SELECT json_build_object(
          'legacy_global_unique_constraints',(
            SELECT count(*) FROM pg_constraint
            WHERE conrelid='promotional_credit_grants'::regclass
              AND conname='promotional_credit_grants_invitation_hash_key'
          ),
          'active_invitation_partial_unique_indexes',(
            SELECT count(*) FROM pg_indexes
            WHERE schemaname='public'
              AND tablename='promotional_credit_grants'
              AND indexname='uq_promotional_grant_active_invitation'
              AND indexdef LIKE '%WHERE (revoked_at IS NULL)%'
          ),
          'grant_delete_trigger',(
            SELECT count(*) FROM pg_trigger
            WHERE tgrelid='promotional_credit_grants'::regclass
              AND NOT tgisinternal
              AND tgname='promotional_credit_grants_no_delete'
          ),
          'grant_terms_immutable_trigger',(
            SELECT count(*) FROM pg_trigger
            WHERE tgrelid='promotional_credit_grants'::regclass
              AND NOT tgisinternal
              AND tgname='promotional_grant_campaign_terms_immutable'
          ),
          'redemption_guard_trigger',(
            SELECT count(*) FROM pg_trigger
            WHERE tgrelid='promotional_credit_grants'::regclass
              AND NOT tgisinternal
              AND tgname='promotion_campaign_redemption_guard'
          )
        );
        """,
    )
    result = json.loads(raw)
    if (
        result["legacy_global_unique_constraints"] != 0
        or result["active_invitation_partial_unique_indexes"] != 1
        or result["grant_delete_trigger"] != 1
        or result["grant_terms_immutable_trigger"] != 1
        or result["redemption_guard_trigger"] != 1
    ):
        raise RuntimeError(f"invitation-reissue schema is incomplete: {result}")
    return result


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
    return {"previous": str(previous), "release": str(release)}


def switch_release(path: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    try:
        replacement.unlink()
    except FileNotFoundError:
        pass
    replacement.symlink_to(path)
    os.replace(replacement, APP_ROOT / "current")


def wait_health(*, timeout: float = 30) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def protected_origin_status() -> int:
    with urllib.request.urlopen(PROTECTED_ORIGIN, timeout=10) as response:
        return int(response.status)


def verify_runtime_invariants(
    before_commercial: dict[str, Any],
    before_control: dict[str, Any],
    before_docker: list[str],
    snapshot_epoch: float,
    *,
    expected_schema_migrations: str | None = None,
) -> dict[str, Any]:
    after_commercial = commercial_snapshot(before_epoch=snapshot_epoch)
    if (
        after_commercial["users_fingerprint"]
        != before_commercial["users_fingerprint"]
    ):
        raise RuntimeError("existing account status changed during deployment")
    if (
        after_commercial["pending_users_fingerprint"]
        != before_commercial["pending_users_fingerprint"]
    ):
        raise RuntimeError("historical pending-account set changed during deployment")
    if after_commercial["campaign_state"] != before_commercial["campaign_state"]:
        raise RuntimeError("promotion campaign state changed during deployment")
    expected_schema = (
        expected_schema_migrations
        if expected_schema_migrations is not None
        else before_commercial["schema_migrations"]
    )
    if after_commercial["schema_migrations"] != expected_schema:
        raise RuntimeError("database schema does not match the deployed migration set")
    for table, before_count in before_commercial["counts"].items():
        if after_commercial["counts"][table] < int(before_count):
            raise RuntimeError(f"protected table lost rows during deployment: {table}")
    if (
        after_commercial["paid_credit_purchase_units"]
        != before_commercial["paid_credit_purchase_units"]
    ):
        raise RuntimeError("paid-credit purchase total changed during deployment")

    after_control = control_snapshot()
    unchanged_keys = (
        "gpu_claims",
        "gpu_state_fingerprint",
        "claim_fingerprint",
    )
    if any(after_control[key] != before_control[key] for key in unchanged_keys):
        raise RuntimeError("GPU claim or mining state changed during deployment")
    if protected_docker_ids() != before_docker:
        raise RuntimeError("protected container identities changed")
    origin_status = protected_origin_status()
    if origin_status != 200:
        raise RuntimeError(f"protected website returned HTTP {origin_status}")

    return {
        "commercial": after_commercial,
        "control": after_control,
        "protected_docker_ids_unchanged": True,
        "protected_origin_status": origin_status,
    }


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
    backup_status = validate_backup(args.backup_sha256)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)

    snapshot_epoch = time.time()
    before_commercial = commercial_snapshot()
    before_control = control_snapshot()
    before_docker = protected_docker_ids()
    if len(before_docker) < 4:
        raise SystemExit("protected containers are missing")

    release_state = install_release(args.source, args.release_id)
    stopped = False
    try:
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        migrations = apply_migrations(args.source, before_commercial)
        expected_schema = commercial_snapshot()["schema_migrations"]
        invitation_reissue_schema = verify_invitation_reissue_schema()
        switch_release(release_state["release"])
        run(["systemctl", "start", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        verification = verify_runtime_invariants(
            before_commercial,
            before_control,
            before_docker,
            snapshot_epoch,
            expected_schema_migrations=expected_schema,
        )
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migrations": migrations,
            "migration_applied": any(
                item["result"] == "applied" for item in migrations
            ),
            "invitation_reissue_schema": invitation_reissue_schema,
            "backup": {
                "file": backup_status.get("file"),
                "sha256": args.backup_sha256,
                "completed_at": backup_status.get("completed_at"),
                "backup_active_claims": int(backup_status.get("active_claims") or 0),
            },
            "before": {
                "commercial": before_commercial,
                "control": before_control,
                "protected_docker_ids": before_docker,
            },
            "verification": verification,
            "services_restarted": [SERVICE],
        }
        evidence = Path(
            f"/var/backups/coresome-commercial/deploy-{args.release_id}.json"
        )
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if stopped:
            switch_release(release_state["previous"])
            subprocess.run(["systemctl", "start", SERVICE], check=False)
            if not wait_health():
                print("ROLLBACK_HEALTH_FAILED", file=sys.stderr)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
