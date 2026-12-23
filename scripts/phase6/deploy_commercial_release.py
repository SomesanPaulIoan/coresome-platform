#!/usr/bin/env python3
"""Deploy one immutable Phase 6 commercial release without touching Docker."""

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
MIGRATION_VERSION = "postgres:008_phase6_invitations_promotions"
MIGRATION_RELATIVE = Path(
    "commercial/migrations/postgres/008_phase6_invitations_promotions.sql"
)
PROMOTION_TABLES = (
    "promotion_campaigns",
    "invitation_batches",
    "promotional_credit_grants",
    "promotional_credit_ledger",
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
    return {
        "command": args[:3],
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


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
    return sorted(
        run(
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
        )["stdout"].splitlines()
    )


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
    result = json.loads(completed.stdout)
    return {key: int(value) for key, value in result.items()}


def validate_activation_flags(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    if payments.get("enabled") or payments.get("checkout_enabled"):
        raise RuntimeError(
            "Phase 6 wallet deployment requires payments and checkout to remain disabled"
        )
    if invoicing.get("enabled") or invoicing.get("fiscal_gate_approved"):
        raise RuntimeError(
            "Phase 6 wallet deployment requires SmartBill issuance and fiscal approval gates to remain disabled"
        )


def prepare_config(
    path: Path, *, enable_real_wallet: bool
) -> dict[str, Any]:
    info = path.stat()
    config = json.loads(path.read_text(encoding="utf-8"))
    validate_activation_flags(config)
    previous = str(config.get("funding_mode") or "simulated").lower()
    if enable_real_wallet:
        config["funding_mode"] = "real"
    else:
        config["funding_mode"] = previous
    temporary = path.with_name(f".{path.name}.phase6-wallet-{os.getpid()}")
    temporary.write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chown(temporary, info.st_uid, info.st_gid)
    os.chmod(temporary, info.st_mode & 0o777)
    os.replace(temporary, path)
    return {
        "funding_mode_before": previous,
        "funding_mode_after": str(config["funding_mode"]),
        "payments_enabled": False,
        "checkout_enabled": False,
        "invoicing_enabled": False,
        "fiscal_gate_approved": False,
    }


def apply_migration(source: Path) -> dict[str, Any]:
    migration = source / MIGRATION_RELATIVE
    if not migration.is_file():
        raise RuntimeError(f"required migration is missing: {MIGRATION_RELATIVE}")
    count = psql(
        "SELECT count(*) FROM schema_migrations "
        f"WHERE version = '{MIGRATION_VERSION}';"
    )
    if count == "1":
        return {"version": MIGRATION_VERSION, "result": "already-applied"}
    sql = migration.read_text(encoding="utf-8")
    wrapped = (
        "BEGIN;\n"
        f"SET LOCAL ROLE {OWNER_ROLE};\n"
        + sql
        + "\nINSERT INTO schema_migrations(version, applied_at) "
        + f"VALUES ('{MIGRATION_VERSION}', EXTRACT(EPOCH FROM NOW()));\n"
        + "COMMIT;\n"
    )
    psql(wrapped, timeout=180)
    return {"version": MIGRATION_VERSION, "result": "applied"}


def verify_application_grants() -> dict[str, Any]:
    tables = ",".join(f"'{table}'" for table in PROMOTION_TABLES)
    count = psql(
        "SELECT count(*) FROM information_schema.role_table_grants "
        f"WHERE table_schema = 'public' AND grantee = '{APP_ROLE}' "
        f"AND table_name IN ({tables}) "
        "AND privilege_type IN ('SELECT','INSERT','UPDATE','DELETE');"
    )
    observed = int(count or 0)
    expected = len(PROMOTION_TABLES) * 4
    if observed != expected:
        raise RuntimeError(
            f"promotion table grants are incomplete: {observed}/{expected}"
        )
    return {"grantee": APP_ROLE, "privileges": observed, "expected": expected}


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
        "https://coresome.eu/api/v1/public/status",
        "https://zecelaexamene.ro/",
        "https://zecelainfo.ro/",
    ):
        try:
            with urllib.request.urlopen(url, timeout=15) as response:
                result[url] = {"http_status": response.status}
        except Exception as error:
            result[url] = {
                "error": type(error).__name__,
                "message": str(error)[:160],
            }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    parser.add_argument("--enable-real-wallet", action="store_true")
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
    expected_sha = sidecar.read_text(encoding="utf-8").split()[0]
    observed_sha = hashlib.sha256(args.backup_file.read_bytes()).hexdigest()
    if observed_sha != expected_sha:
        raise SystemExit("backup checksum mismatch")
    work = active_work()
    if any(work.values()):
        raise SystemExit(f"active customer work exists: {work}")
    before_containers = protected_docker_ids()
    if len(before_containers) < 4:
        raise SystemExit("protected or PostgreSQL containers are missing")
    config_backup = Path(
        f"/var/backups/coresome-commercial/config-before-{args.release_id}.json"
    )
    config_backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if config_backup.exists():
        raise SystemExit("config backup target already exists")
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    validation_config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_activation_flags(validation_config)
    release_state: dict[str, str] | None = None
    try:
        migration = apply_migration(args.source)
        grants = verify_application_grants()
        release_state = install_release(args.source, args.release_id)
        config_result = prepare_config(
            CONFIG_PATH, enable_real_wallet=args.enable_real_wallet
        )
        run(["systemctl", "restart", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        after_containers = protected_docker_ids()
        if after_containers != before_containers:
            raise RuntimeError("Docker container identities changed during deployment")
        websites = public_checks()
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "migration": migration,
            "grants": grants,
            "config": config_result,
            "protected_docker_ids_before": before_containers,
            "protected_docker_ids_after": after_containers,
            "protected_docker_ids_unchanged": True,
            "active_work_before": work,
            "public_sites": websites,
            "backup_file": str(args.backup_file),
            "backup_sha256": observed_sha,
        }
        evidence = Path(
            f"/var/backups/coresome-commercial/deploy-{args.release_id}.json"
        )
        evidence.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if release_state is not None:
            replacement = APP_ROOT / "current.rollback"
            try:
                replacement.unlink()
            except FileNotFoundError:
                pass
            replacement.symlink_to(release_state["previous"])
            os.replace(replacement, APP_ROOT / "current")
        shutil.copy2(config_backup, CONFIG_PATH)
        subprocess.run(["systemctl", "restart", SERVICE], check=False)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
