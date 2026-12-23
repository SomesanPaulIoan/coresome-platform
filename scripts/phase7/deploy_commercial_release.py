#!/usr/bin/env python3
"""Deploy the irreversible simulated-funding removal without touching Docker."""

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
APP_ROLE = "coresome_commercial_app"
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
MIGRATIONS = (
    (
        "postgres:009_phase7_remove_simulated_funding",
        Path("commercial/migrations/postgres/009_phase7_remove_simulated_funding.sql"),
    ),
    (
        "postgres:010_phase7_remediate_legacy_rebill",
        Path("commercial/migrations/postgres/010_phase7_remediate_legacy_rebill.sql"),
    ),
    (
        "postgres:011_phase7_remove_recreated_legacy_usage",
        Path("commercial/migrations/postgres/011_phase7_remove_recreated_legacy_usage.sql"),
    ),
    (
        "postgres:012_owner_test_ro_individual_non_vat",
        Path("commercial/migrations/postgres/012_owner_test_ro_individual_non_vat.sql"),
    ),
)


def run(args: list[str], *, timeout: int = 120) -> dict[str, Any]:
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
    return {"stdout": completed.stdout.strip(), "stderr": completed.stderr.strip()}


def psql(sql: str, *, timeout: int = 60) -> str:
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
    script = r'''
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
'''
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
    if payments.get("enabled") or payments.get("checkout_enabled"):
        raise RuntimeError("checkout flags must remain disabled for the cleanup release")
    if invoicing.get("enabled") or invoicing.get("fiscal_gate_approved"):
        raise RuntimeError("invoice and fiscal flags must remain disabled for the cleanup release")
    legacy = config.get("funding_mode")
    if legacy is not None and str(legacy).strip().lower() != "real":
        raise RuntimeError("simulated funding configuration must be removed before deployment")


def prepare_config(path: Path) -> dict[str, Any]:
    info = path.stat()
    config = json.loads(path.read_text(encoding="utf-8"))
    validate_config(config)
    legacy = config.pop("funding_mode", None)
    temporary = path.with_name(f".{path.name}.phase7-cleanup-{os.getpid()}")
    temporary.write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chown(temporary, info.st_uid, info.st_gid)
    os.chmod(temporary, info.st_mode & 0o777)
    os.replace(temporary, path)
    return {
        "legacy_funding_mode_removed": legacy is not None,
        "funding_mode_configured": "funding_mode" in config,
        "payments_enabled": False,
        "checkout_enabled": False,
        "invoicing_enabled": False,
        "fiscal_gate_approved": False,
    }


def apply_migrations(source: Path) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for version, relative in MIGRATIONS:
        migration = source / relative
        if not migration.is_file():
            raise RuntimeError(f"Phase 7 migration is missing: {relative}")
        count = psql(
            "SELECT count(*) FROM schema_migrations "
            f"WHERE version = '{version}';"
        )
        if count == "1":
            results.append({"version": version, "result": "already-applied"})
            continue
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
        results.append({"version": version, "result": "applied"})
    return results


def verify_archive() -> dict[str, Any]:
    retired = int(
        psql(
            "SELECT count(*) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' "
            "AND c.relname IN ('credit_accounts', 'billing_entries');"
        )
        or 0
    )
    if retired != 0:
        raise RuntimeError("retired simulated operational tables still exist")
    manifest = json.loads(
        psql(
            "SELECT row_to_json(m) FROM coresome_audit_archive."
            "simulated_funding_removal_manifest m WHERE id = 1;"
        )
    )
    app_access = psql(
        "SELECT has_schema_privilege('coresome_commercial_app', "
        "'coresome_audit_archive', 'USAGE');"
    )
    if app_access != "f":
        raise RuntimeError("commercial application role can access the audit archive")
    remediation = json.loads(
        psql(
            "SELECT row_to_json(m) FROM coresome_audit_archive."
            "phase7_cleanup_remediation_manifest m WHERE id = 1;"
        )
    )
    remaining_legacy_usage = int(
        psql(
            "SELECT count(*) FROM public.usage_snapshots u "
            "JOIN public.deployments d ON d.id = u.deployment_id "
            "WHERE d.funding_mode <> 'REAL';"
        )
        or 0
    )
    if remaining_legacy_usage != 0:
        raise RuntimeError("legacy usage remains in the operational table")
    reversible_count = int(
        psql(
            "SELECT count(*) FROM public.real_credit_ledger "
            "WHERE idempotency_key LIKE 'phase7-cleanup-reversal:%';"
        )
        or 0
    )
    if reversible_count != int(remediation["reversal_rows"]):
        raise RuntimeError("legacy rebill reversal count does not match the manifest")
    return {
        "retired_operational_tables": retired,
        "manifest": manifest,
        "commercial_app_archive_usage": False,
        "remediation": remediation,
        "remaining_legacy_usage": remaining_legacy_usage,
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


def set_release(path: str) -> None:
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


def public_checks() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for url in (
        "https://coresome.eu/",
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
    before = protected_docker_ids()
    if len(before) < 4:
        raise SystemExit("protected or PostgreSQL containers are missing")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    config_backup = Path(f"/var/backups/coresome-commercial/config-before-{args.release_id}.json")
    config_backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if config_backup.exists():
        raise SystemExit("config backup target already exists")
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    release_state = install_release(args.source, args.release_id)
    migration_applied = False
    stopped = False
    try:
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        migrations = apply_migrations(args.source)
        migration_applied = True
        archive = verify_archive()
        config_result = prepare_config(CONFIG_PATH)
        run(["systemctl", "start", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        after = protected_docker_ids()
        if after != before:
            raise RuntimeError("Docker container identities changed")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migrations": migrations,
            "archive": archive,
            "config": config_result,
            "protected_docker_ids_before": before,
            "protected_docker_ids_after": after,
            "protected_docker_ids_unchanged": True,
            "active_work_before": work,
            "public_sites": public_checks(),
            "backup_file": str(args.backup_file),
            "backup_sha256": observed,
        }
        evidence = Path(f"/var/backups/coresome-commercial/deploy-{args.release_id}.json")
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        # The previous release rebills retired deployments and cannot safely
        # run against the post-cleanup schema. Keep the fixed release in place
        # and attempt one bounded start even when migration or verification
        # fails; the fixed process itself refuses legacy deployment accrual.
        subprocess.run(["systemctl", "start", SERVICE], check=False)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
