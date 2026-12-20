#!/usr/bin/env python3
"""Deploy one immutable Coresome commercial release without touching Docker."""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import ssl
import subprocess
import time
import urllib.request


APP_ROOT = Path("/opt/coresome-commercial")
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"


def run(args: list[str], *, timeout: int = 120) -> dict:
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


def docker_ids() -> list[str]:
    return sorted(
        run(["docker", "ps", "-q"], timeout=30)["stdout"].splitlines()
    )


def active_work() -> dict[str, int]:
    script = r'''
import json, psycopg
from pathlib import Path
dsn=Path('/etc/coresome/postgres.dsn').read_text().strip()
with psycopg.connect(dsn,autocommit=True) as c:
 print(json.dumps({
  'gpu_claims': int(c.execute('select count(*) from gpu_claims').fetchone()[0]),
  'active_instances': int(c.execute("select count(*) from instances where status in ('RESERVED','PROVISIONING','READY','STOPPING','STARTING','TERMINATING','INTERRUPTED')").fetchone()[0])
 }))
'''
    completed = subprocess.run(
        ["python3", "-c", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(completed.stdout)


def prepare_payment_paths() -> dict:
    info = CONFIG_PATH.stat()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payments = config.setdefault("payments", {})
    if bool(payments.get("enabled")) or bool(payments.get("checkout_enabled")):
        raise RuntimeError(
            "preparing inactive payment credential paths requires enabled=false and checkout_enabled=false"
        )
    payments.update(
        {
            "enabled": False,
            "checkout_enabled": False,
            "provider": "revolut",
            "environment": "production",
            "api_base_url": "https://merchant.revolut.com",
            "api_version": "2025-12-04",
            "secret_key_file": "/etc/coresome-commercial/secrets/revolut-secret.key",
            "webhook_secret_file": "/etc/coresome-commercial/secrets/revolut-webhook.key",
            "webhook_path": "/api/v1/payments/revolut/webhook",
            "webhook_url": "https://coresome.eu/api/v1/payments/revolut/webhook",
            "return_url": "https://coresome.eu/dashboard/billing?payment=return",
            "cancel_url": "https://coresome.eu/dashboard/billing?payment=cancelled",
            "merchant_account_reference": "zlg-coresome",
            "order_reference_prefix": "CORESOME-",
        }
    )
    config["payments"] = payments
    temporary = CONFIG_PATH.with_name(f".{CONFIG_PATH.name}.phase5-final-{os.getpid()}")
    temporary.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chown(temporary, info.st_uid, info.st_gid)
    os.chmod(temporary, info.st_mode & 0o777)
    os.replace(temporary, CONFIG_PATH)
    return {
        "updated": True,
        "payments_enabled": False,
        "checkout_enabled": False,
        "secret_key_file": payments["secret_key_file"],
        "webhook_secret_file": payments["webhook_secret_file"],
    }


def install_release(source: Path, release_id: str) -> dict:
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
        user = pwd.getpwnam(SERVICE_USER)
        group = grp.getgrnam(SERVICE_USER)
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
    parser.add_argument("--backup-file", type=Path, required=True)
    parser.add_argument("--prepare-payment-paths", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not args.release_id.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise SystemExit("invalid release id")
    if not args.backup_file.is_file():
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
    docker_before = docker_ids()
    config_backup = Path(f"/var/backups/coresome-commercial/config-before-{args.release_id}.json")
    config_backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if config_backup.exists():
        raise SystemExit("config backup target already exists")
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    release_state = None
    try:
        release_state = install_release(args.source, args.release_id)
        payments = prepare_payment_paths() if args.prepare_payment_paths else {"updated": False}
        run(["systemctl", "restart", SERVICE], timeout=60)
        if not wait_health():
            raise RuntimeError("commercial health check failed")
        docker_after = docker_ids()
        if docker_after != docker_before:
            raise RuntimeError("Docker container identities changed during deployment")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "payments_config": payments,
            "docker_before": docker_before,
            "docker_after": docker_after,
            "docker_container_ids_unchanged": True,
            "active_work_before": work,
            "backup_file": str(args.backup_file),
            "backup_sha256": observed,
        }
        evidence = Path(f"/var/backups/coresome-commercial/deploy-{args.release_id}.json")
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
