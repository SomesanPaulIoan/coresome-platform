#!/usr/bin/env python3
"""Activate the owner-authorized restricted production payment test."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any


APP_ROOT = Path("/opt/coresome-commercial")
CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
DATABASE = "coresome_commercial"
SERVICE = "coresome-commercial.service"
SERVICE_USER = "coresome-commercial"
LEGAL_VERSION = "owner-test-2026-12-23"
OWNER_EMAIL = "paul.somesan02@gmail.com"
OWNER_USER_ID = "usr-befcc779-7fdf-44fd-9986-cb3129e0328a"
TAX_POLICY_ID = "ro-individual-owner-test-2026-12-23"


def run(
    args: list[str],
    *,
    timeout: int = 120,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> str:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        cwd=cwd,
        env=env,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"command failed: {' '.join(args[:3])}")
    return completed.stdout.strip()


def psql(sql: str) -> str:
    return psql_input(sql)


def psql_input(sql: str) -> str:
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
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("PostgreSQL preflight failed")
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
        ).splitlines()
    )


def verify_backup(path: Path) -> str:
    if not path.is_file() or path.stat().st_size < 1024:
        raise RuntimeError("verified encrypted backup is required")
    sidecar = Path(f"{path}.sha256")
    if not sidecar.is_file():
        raise RuntimeError("backup checksum sidecar is required")
    expected = sidecar.read_text(encoding="utf-8").split()[0]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise RuntimeError("backup checksum mismatch")
    return actual


def verify_owner_and_policy() -> dict[str, Any]:
    owner = json.loads(
        psql_input(
            "SELECT json_build_object("
            "'id',u.id,'email',u.email,'role',u.role,'status',u.status,"
            "'email_verified',u.email_verified,'mfa_enrolled',u.mfa_enrolled_at IS NOT NULL,"
            "'recovery_codes_remaining',(SELECT count(*) FROM mfa_recovery_codes r "
            "WHERE r.user_id=u.id AND r.used_at IS NULL)) "
            "FROM users u WHERE u.email='paul.somesan02@gmail.com';"
        )
    )
    if (
        owner.get("id") != OWNER_USER_ID
        or owner.get("role") != "admin"
        or owner.get("status") != "APPROVED"
        or not owner.get("email_verified")
        or not owner.get("mfa_enrolled")
        or int(owner.get("recovery_codes_remaining") or 0) < 1
    ):
        raise RuntimeError("owner MFA enrollment is not verified")
    policy = json.loads(
        psql_input(
            "SELECT row_to_json(p) FROM tax_policies p "
            "WHERE p.id='ro-individual-owner-test-2026-12-23';"
        )
    )
    if not restricted_policy_valid(policy):
        raise RuntimeError("restricted Romanian individual policy is not approved")
    order_count = int(
        psql_input("SELECT count(*) FROM payment_orders;") or 0
    )
    if order_count != 0:
        raise RuntimeError(
            "controlled activation requires zero pre-existing payment orders"
        )
    return {"owner": owner, "tax_policy": policy, "payment_orders": order_count}


def restricted_policy_valid(policy: dict[str, Any]) -> bool:
    try:
        rate = int(policy.get("rate_basis_points", -1))
    except (TypeError, ValueError):
        return False
    return (
        policy.get("status") == "APPROVED"
        and policy.get("country_code") == "RO"
        and policy.get("customer_type") == "INDIVIDUAL"
        and policy.get("vat_registered") == "NO"
        and rate == 0
        and not bool(policy.get("reverse_charge"))
    )


def verify_webhook() -> dict[str, Any]:
    output = run(
        [
            sys.executable,
            str(APP_ROOT / "current" / "scripts/phase5/configure_revolut_webhook.py"),
            "--check-only",
        ],
        timeout=60,
    )
    result = json.loads(output)
    if not result.get("events_match") or int(result.get("event_count") or 0) != 13:
        raise RuntimeError("production Revolut webhook event contract is not valid")
    return result


def verify_current_legal_bundle() -> dict[str, Any]:
    assets = APP_ROOT / "current" / "web" / "dist" / "assets"
    if not assets.is_dir():
        raise RuntimeError("installed customer bundle is missing")
    matches = []
    for path in sorted(assets.glob("*.js")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if LEGAL_VERSION in text:
            matches.append(path.name)
    if not matches:
        raise RuntimeError(
            "installed customer bundle does not contain the approved legal version"
        )
    return {"legal_version": LEGAL_VERSION, "matching_bundle_assets": matches}


def prepared_config(config: dict[str, Any]) -> dict[str, Any]:
    if str(config.get("registration_mode") or "invite") != "invite":
        raise RuntimeError("public registration must remain disabled")
    company = config.get("legal_company") or {}
    legal_name = str(company.get("legal_name") or "ZECE LA GRILE S.R.L.")
    tax_id = str(company.get("tax_id") or "53193948")
    if legal_name != "ZECE LA GRILE S.R.L." or tax_id != "53193948":
        raise RuntimeError("operating company verification changed")
    config["public_origin"] = "https://coresome.eu"
    config["admin_origin"] = "http://100.119.169.43:8443"
    config.pop("funding_mode", None)
    billing = config.setdefault("billing", {})
    billing["terms_version"] = LEGAL_VERSION
    billing["privacy_version"] = LEGAL_VERSION
    payments = config.setdefault("payments", {})
    payments.update(
        {
            "enabled": True,
            "checkout_enabled": True,
            "checkout_restrict_to_allowlist": True,
            "checkout_allowed_user_ids": [OWNER_USER_ID],
        }
    )
    invoicing = config.setdefault("invoicing", {})
    invoicing.update(
        {
            "enabled": True,
            "fiscal_gate_approved": True,
            "series": "CORE",
            "company_tax_id": "53193948",
        }
    )
    return config


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    info = path.stat()
    temporary = path.with_name(f".{path.name}.owner-test-{os.getpid()}")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chown(temporary, info.st_uid, info.st_gid)
    os.chmod(temporary, info.st_mode & 0o777)
    os.replace(temporary, path)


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


def public_options() -> dict[str, Any]:
    with urllib.request.urlopen(
        "https://coresome.eu/api/v1/billing/options", timeout=15
    ) as response:
        return json.load(response)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup-file", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    backup_sha = verify_backup(args.backup_file)
    before_docker = protected_docker_ids()
    verification = verify_owner_and_policy()
    webhook = verify_webhook()
    legal_bundle = verify_current_legal_bundle()
    current = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if bool((current.get("payments") or {}).get("enabled")):
        raise SystemExit("payment activation is already enabled")
    invoicing_secret_paths = (
        Path(str((current.get("invoicing") or {}).get("username_file") or "")),
        Path(str((current.get("invoicing") or {}).get("token_file") or "")),
    )
    if not all(path.is_file() and not (path.stat().st_mode & 0o007) for path in invoicing_secret_paths):
        raise RuntimeError("SmartBill credential files are unavailable or unsafe")
    if not bool((current.get("email_delivery") or {}).get("enabled")):
        raise RuntimeError("billing email delivery is not enabled")
    backup_config = Path(
        f"/var/backups/coresome-commercial/config-before-owner-test-{int(time.time())}.json"
    )
    backup_config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.copy2(CONFIG_PATH, backup_config)
    os.chmod(backup_config, 0o600)
    candidate = prepared_config(json.loads(json.dumps(current)))
    candidate_path = Path(f"/tmp/coresome-owner-test-config-{os.getpid()}.json")
    candidate_path.write_text(
        json.dumps(candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(candidate_path, 0o600)
    try:
        run(
            [
                sys.executable,
                "-c",
                "from commercial.config import load_config; import sys; "
                "load_config(sys.argv[1])",
                str(candidate_path),
            ],
            cwd=str(APP_ROOT / "current"),
            env={**os.environ, "PYTHONPATH": str(APP_ROOT / "current")},
        )
        atomic_write_json(CONFIG_PATH, candidate)
        try:
            run(["systemctl", "restart", SERVICE], timeout=60)
            if not wait_health():
                raise RuntimeError("commercial health check failed")
            options = public_options()
            if (
                not options.get("payments_enabled")
                or not options.get("checkout_enabled")
                or not options.get("checkout_restricted")
                or options.get("fiscal_review_pending")
                or "funding_mode" in options
            ):
                raise RuntimeError("public payment options did not activate correctly")
            after_docker = protected_docker_ids()
            if after_docker != before_docker:
                raise RuntimeError("Docker container identities changed")
        except BaseException:
            shutil.copy2(backup_config, CONFIG_PATH)
            subprocess.run(["systemctl", "restart", SERVICE], check=False)
            raise
    finally:
        candidate_path.unlink(missing_ok=True)
    result = {
        "activated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "owner": verification["owner"],
        "tax_policy": verification["tax_policy"],
        "webhook": webhook,
        "legal_bundle": legal_bundle,
        "allowlisted_user_ids": [OWNER_USER_ID],
        "payments_enabled": True,
        "checkout_enabled": True,
        "invoicing_enabled": True,
        "fiscal_gate_approved": True,
        "registration_mode": "invite",
        "protected_docker_ids": before_docker,
        "protected_docker_ids_unchanged": True,
        "backup_file": str(args.backup_file),
        "backup_sha256": backup_sha,
    }
    evidence = Path(f"/var/backups/coresome-commercial/owner-test-activation-{int(time.time())}.json")
    evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(evidence, 0o600)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
