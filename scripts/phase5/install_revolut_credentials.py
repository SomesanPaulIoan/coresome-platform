#!/usr/bin/env python3
"""Install a verified Coresome Revolut Merchant secret without echoing it."""

from __future__ import annotations

import argparse
import getpass
import grp
import json
import os
from pathlib import Path
import pwd
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from commercial.revolut import RevolutClient, RevolutConfig  # noqa: E402
from commercial.config import load_config  # noqa: E402


LEGAL_ENTITY = "ZECE LA GRILE S.R.L."
EXPECTED_CIF = "53193948"


def atomic_write(path: Path, value: str, *, owner: str, group: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".revolut-api.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(value + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.geteuid() == 0:
            os.chown(temporary, pwd.getpwnam(owner).pw_uid, -1)
            os.chown(temporary, -1, grp.getgrnam(group).gr_gid)
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Install a dedicated or owner-approved Revolut Merchant secret in a "
            "Coresome service-only file. This command never changes checkout flags."
        )
    )
    parser.add_argument(
        "--config",
        default="/etc/coresome-commercial/config.json",
        help="Commercial configuration containing payments settings",
    )
    parser.add_argument("--owner", default="coresome-commercial")
    parser.add_argument("--group", default="coresome-commercial")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome commercial VPS")

    config_path = Path(args.config)
    config = load_config(config_path)
    payments = config.get("payments") or {}
    company = config.get("legal_company") or {}
    if (
        str(company.get("legal_name") or "").strip() != LEGAL_ENTITY
        or str(company.get("tax_id") or "").strip() != EXPECTED_CIF
    ):
        raise SystemExit("commercial config does not identify ZECE LA GRILE S.R.L. 53193948")
    if str(payments.get("api_base_url") or "https://merchant.revolut.com").rstrip("/") != "https://merchant.revolut.com":
        raise SystemExit("production credential installer requires merchant.revolut.com")
    secret_path = Path(str(payments.get("secret_key_file") or ""))
    if not str(secret_path) or str(secret_path) == "." or not secret_path.is_absolute():
        raise SystemExit("payments.secret_key_file must be an absolute protected path")
    resolved_secret = secret_path.resolve()
    if resolved_secret == ROOT or ROOT in resolved_secret.parents:
        raise SystemExit("Revolut secret files must remain outside the repository")

    print(
        "Confirm this credential belongs to ZECE LA GRILE S.R.L. (CIF 53193948). "
        "Never use ZECE LA INFORMATICA credentials."
    )
    if input(f"Type {LEGAL_ENTITY} to continue: ").strip() != LEGAL_ENTITY:
        raise SystemExit("legal-entity confirmation failed")
    secret = getpass.getpass("Revolut Merchant secret API key (input hidden): ").strip()
    if len(secret) < 20 or len(secret) > 4096 or any(ch.isspace() for ch in secret):
        raise SystemExit("Revolut secret key format is invalid")
    try:
        client = RevolutClient(
            RevolutConfig(
                base_url="https://merchant.revolut.com",
                secret_key=secret,
                api_version=str(payments.get("api_version") or "2025-12-04"),
            )
        )
        webhooks = client.list_webhooks()
    except Exception as error:
        raise SystemExit(f"Revolut rejected the read-only credential probe ({type(error).__name__})") from error

    atomic_write(secret_path, secret, owner=args.owner, group=args.group)
    print(
        json.dumps(
            {
                "installed": True,
                "secret_file": str(secret_path),
                "mode": "0600",
                "owner": args.owner,
                "read_only_probe": "ok",
                "existing_webhook_count": len(webhooks),
                "existing_webhooks_modified": False,
                "payments_enabled_by_script": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
