#!/usr/bin/env python3
"""Deploy the Phase 8 documentation frontend without restarting production services.

The current release is copied to a new immutable directory, only web/dist is
replaced, and the active symlink is switched atomically. The commercial
service resolves its static root through that symlink on each request, so no
systemd service, PostgreSQL container, rig or network service is restarted.
"""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CURRENT = APP_ROOT / "current"
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
HEALTH_URL = "http://127.0.0.3:29480/healthz"


def run(args: list[str], *, timeout: int = 60) -> str:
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


def psql(sql: str) -> str:
    completed = subprocess.run(
        [
            "docker", "exec", "-i", "coresome-postgres", "psql", "-X", "-A", "-t",
            "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "coresome_commercial",
        ],
        input=sql.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("commercial PostgreSQL query failed")
    return completed.stdout.decode("utf-8").strip()


def protected_docker_ids() -> list[str]:
    raw = run([
        "docker", "ps", "-q", "--filter", "name=zle-prod-",
        "--filter", "name=coresome-postgres",
    ])
    return sorted(raw.splitlines())


def active_work() -> dict[str, int]:
    script = r"""
import json, psycopg
from pathlib import Path
dsn = Path('/etc/coresome/postgres.dsn').read_text().strip()
statuses = ('RESERVED','PROVISIONING','READY','STOPPING','STARTING','TERMINATING','INTERRUPTED')
with psycopg.connect(dsn, autocommit=True) as connection:
    print(json.dumps({
        'gpu_claims': int(connection.execute('select count(*) from gpu_claims').fetchone()[0]),
        'active_instances': int(connection.execute(
            'select count(*) from instances where status = any(%s)', (list(statuses),)
        ).fetchone()[0]),
    }))
"""
    return json.loads(run(["python3", "-c", script], timeout=30))


def financial_snapshot() -> dict[str, int]:
    tables = (
        "payment_orders",
        "payment_webhook_events",
        "real_credit_ledger",
        "promotional_credit_ledger",
        "invoice_records",
    )
    values = {table: int(psql(f"SELECT count(*) FROM {table};")) for table in tables}
    values["paid_credit_units"] = int(
        psql(
            "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger "
            "WHERE entry_type='CREDIT_PURCHASE';"
        )
    )
    return values


def validate_config(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    checks = {
        "payments_enabled": payments.get("enabled") is True,
        "checkout_enabled": payments.get("checkout_enabled") is True,
        "payment_secret_file": bool(payments.get("secret_key_file")),
        "webhook_secret_file": bool(payments.get("webhook_secret_file")),
        "legacy_checkout_allowlist_absent": "checkout_restrict_to_allowlist" not in payments,
        "production_webhook": payments.get("webhook_url")
        == "https://coresome.eu/api/v1/payments/revolut/webhook",
        "invoicing_enabled": invoicing.get("enabled") is True,
        "core_series": invoicing.get("series") == "CORE",
        "company_tax_id": str(invoicing.get("company_tax_id")) == "53193948",
        "collection_reconciliation": invoicing.get("record_collection") is True,
        "public_admin_origin": config.get("admin_origin")
        == config.get("public_origin"),
        "real_funding_mode": config.get("funding_mode") in {None, "real"},
        "transactional_email": (config.get("email_delivery") or {}).get("enabled") is True,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise RuntimeError("production configuration invariant failed: " + ", ".join(failed))


def verify_backup(path: Path, evidence_path: Path | None) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError("verified encrypted backup is missing")
    sidecar = Path(f"{path}.sha256")
    if not sidecar.is_file():
        raise RuntimeError("backup checksum sidecar is missing")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    observed = hashlib.sha256(path.read_bytes()).hexdigest()
    if observed != expected:
        raise RuntimeError("backup checksum mismatch")
    result: dict[str, Any] = {
        "backup_file": str(path),
        "backup_sha256": observed,
        "backup_size_bytes": path.stat().st_size,
        "checksum_verified": True,
    }
    if evidence_path:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        if evidence.get("backup_file") != str(path) or evidence.get("backup_sha256") != observed:
            raise RuntimeError("backup does not match deployment evidence")
        snapshot = evidence.get("financial_snapshot")
        if not isinstance(snapshot, dict):
            raise RuntimeError("backup deployment evidence lacks a financial snapshot")
        result["recorded_financial_snapshot"] = snapshot
    return result


def install_static_release(source: Path, release_id: str) -> dict[str, str]:
    previous = CURRENT.resolve()
    if APP_ROOT / "releases" not in previous.parents:
        raise RuntimeError("current release symlink is not managed")
    built = source / "web" / "dist"
    if not (built / "index.html").is_file() or not (built / "sitemap.xml").is_file():
        raise RuntimeError("built documentation release is incomplete")
    release = APP_ROOT / "releases" / release_id
    if release.exists():
        raise RuntimeError(f"release already exists: {release}")
    temporary = APP_ROOT / "releases" / f".{release_id}.{os.getpid()}"
    try:
        shutil.copytree(previous, temporary, symlinks=True)
        replacement = temporary / "web" / "dist"
        if replacement.exists():
            shutil.rmtree(replacement)
        shutil.copytree(built, replacement)
        group = grp.getgrnam(SERVICE_USER)
        pwd.getpwnam(SERVICE_USER)
        for path in [temporary, *temporary.rglob("*")]:
            os.chmod(path, 0o750 if path.is_dir() else 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    replacement_link = APP_ROOT / "current.next"
    replacement_link.unlink(missing_ok=True)
    replacement_link.symlink_to(release)
    os.replace(replacement_link, CURRENT)
    return {"previous": str(previous), "release": str(release)}


def restore_release(previous: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    replacement.unlink(missing_ok=True)
    replacement.symlink_to(previous)
    os.replace(replacement, CURRENT)


def fetch(url: str, timeout: int = 15) -> tuple[int, bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "CoresomeReleaseVerifier/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers.get("Content-Type", "")


def verify_public(source: Path) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    for url in (
        "https://coresome.eu/",
        "https://coresome.eu/admin",
        "https://coresome.eu/docs",
        "https://coresome.eu/docs/quickstart",
        "https://coresome.eu/docs/security-model",
        "https://coresome.eu/legal-center",
        "https://coresome.eu/docs/pricing-calculator",
        "https://coresome.eu/docs/model-catalog",
        "https://coresome.eu/sitemap.xml",
        "https://coresome.eu/robots.txt",
        "https://coresome.eu/api/v1/public/status",
        "https://coresome.eu/api/v1/public/pricing",
        "https://coresome.eu/api/v1/public/models",
        "https://coresome.eu/internal/v1/workspace/authorize",
        "https://zecelaexamene.ro/",
        "https://zecelainfo.ro/",
    ):
        try:
            status, body, content_type = fetch(url)
            checks[url] = {"http_status": status, "bytes": len(body), "content_type": content_type}
        except Exception as error:  # report only the exception class
            checks[url] = {"error": type(error).__name__}
    for url, result in checks.items():
        expected = 404 if "/internal/" in url else 200
        if result.get("http_status") != expected:
            raise RuntimeError(f"public verification failed for {url}: {result}")

    for url in (
        "https://coresome.eu/api/v1/admin/overview",
        "https://coresome.eu/api/v1/admin/financial/overview",
    ):
        status, body, _ = fetch(url)
        payload = json.loads(body.decode("utf-8")) if body else {}
        if status != 401 or payload.get("error") != "AUTH_REQUIRED":
            raise RuntimeError(
                f"unauthenticated admin API did not fail closed: {url} ({status})"
            )
        checks[url] = {"http_status": status, "authentication_required": True}

    _, index_body, _ = fetch("https://coresome.eu/docs")
    index_html = index_body.decode("utf-8")
    match = re.search(r'src="(/assets/index-[^\"]+\.js)"', index_html)
    if not match:
        raise RuntimeError("current frontend entry asset was not found in index.html")
    asset_path = match.group(1)
    local_asset = source / "web" / "dist" / asset_path.lstrip("/")
    if not local_asset.is_file():
        raise RuntimeError("served frontend asset is not present in the local build")
    _, served_asset, _ = fetch("https://coresome.eu" + asset_path)
    local_digest = hashlib.sha256(local_asset.read_bytes()).hexdigest()
    served_digest = hashlib.sha256(served_asset).hexdigest()
    if local_digest != served_digest:
        raise RuntimeError("production frontend asset does not match the built documentation release")
    checks["frontend_entry_asset"] = {
        "path": asset_path,
        "sha256": served_digest,
        "matches_build": True,
    }
    return checks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    parser.add_argument("--backup-evidence", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.release_id):
        raise SystemExit("invalid release id")
    backup = verify_backup(args.backup_file, args.backup_evidence)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    validate_config(config)
    protected_before = protected_docker_ids()
    if len(protected_before) < 4:
        raise RuntimeError("protected or PostgreSQL containers are missing")
    finance_before = financial_snapshot()
    work_before = active_work()
    release = install_static_release(args.source, args.release_id)
    try:
        if run(["systemctl", "is-active", SERVICE]) != "active":
            raise RuntimeError("commercial service is not active")
        status, body, _ = fetch(HEALTH_URL, timeout=3)
        if status != 200 or json.loads(body).get("ok") is not True:
            raise RuntimeError("commercial health check failed")
        protected_after = protected_docker_ids()
        if protected_after != protected_before:
            raise RuntimeError("protected Docker container identities changed")
        finance_after = financial_snapshot()
        if finance_after != finance_before:
            raise RuntimeError("financial snapshot changed during static documentation deployment")
        work_after = active_work()
        if work_after != work_before:
            raise RuntimeError("active workload state changed during static documentation deployment")
        public = verify_public(args.source)
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "deployment_type": "static-frontend-documentation",
            "release": release,
            "backup": backup,
            "config_invariants_preserved": True,
            "services_restarted": [],
            "commercial_service_active": True,
            "protected_docker_ids_before": protected_before,
            "protected_docker_ids_after": protected_after,
            "protected_docker_ids_unchanged": True,
            "financial_snapshot_before": finance_before,
            "financial_snapshot_after": finance_after,
            "financial_snapshot_unchanged": True,
            "active_work_before": work_before,
            "active_work_after": work_after,
            "public_checks": public,
        }
        evidence = Path(f"/var/backups/coresome-commercial/deploy-{args.release_id}.json")
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        restore_release(release["previous"])
        raise


if __name__ == "__main__":
    raise SystemExit(main())
