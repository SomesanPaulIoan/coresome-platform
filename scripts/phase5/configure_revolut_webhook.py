#!/usr/bin/env python3
"""Register or rotate the dedicated Coresome Revolut webhook.

This script never deletes an existing webhook, never logs a signing secret, and
never enables payments or invoicing. The owner must separately record provider
legal-entity verification and approve activation.
"""

from __future__ import annotations

import argparse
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

from commercial.revolut import (  # noqa: E402
    RevolutClient,
    RevolutConfig,
    WEBHOOK_EVENTS,
    read_secret_file,
)


def _atomic_secret_write(
    path: Path,
    value: str,
    *,
    owner: str = "",
    group: str = "",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".revolut-webhook.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(value.strip() + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        if os.geteuid() == 0:
            if owner:
                os.chown(temporary, pwd.getpwnam(owner).pw_uid, -1)
            if group:
                os.chown(temporary, -1, grp.getgrnam(group).gr_gid)
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _matching(webhooks: list[dict], url: str) -> list[dict]:
    return [item for item in webhooks if str(item.get("url") or "") == url]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Inspect, register, or rotate the dedicated Coresome Revolut webhook. "
            "No payment or invoicing feature flag is changed by this command."
        )
    )
    parser.add_argument(
        "--config",
        default="/etc/coresome-commercial/config.json",
        help="Commercial configuration containing payments.webhook_url",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Report matching webhook metadata without making changes",
    )
    parser.add_argument(
        "--rotate-secret",
        action="store_true",
        help="Rotate the signing secret for an existing exact-URL webhook",
    )
    parser.add_argument(
        "--overlap-hours",
        type=int,
        default=24,
        help="Bounded overlap (0-168 hours) for dual-signature acceptance",
    )
    parser.add_argument(
        "--replace-secret-file",
        action="store_true",
        help="Atomically replace the configured 0600 webhook secret file",
    )
    parser.add_argument(
        "--owner",
        default="coresome-commercial",
        help="Service owner for the installed webhook signing secret",
    )
    parser.add_argument(
        "--group",
        default="coresome-commercial",
        help="Service group for the installed webhook signing secret",
    )
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    payments = config.get("payments") or {}
    target_url = str(payments.get("webhook_url") or "").strip()
    if not target_url.startswith("https://coresome.eu/"):
        raise SystemExit("payments.webhook_url must be the dedicated coresome.eu HTTPS endpoint")
    secret_path = Path(str(payments.get("webhook_secret_file") or ""))
    if not str(secret_path) or str(secret_path) == ".":
        raise SystemExit("payments.webhook_secret_file must be configured")
    api_secret = read_secret_file(
        payments.get("secret_key_file") or "", label="Revolut secret key"
    )
    client = RevolutClient(
        RevolutConfig(
            base_url=str(payments.get("api_base_url") or "https://merchant.revolut.com"),
            secret_key=api_secret,
            api_version=str(payments.get("api_version") or "2025-12-04"),
            environment=str(payments.get("environment") or "production"),
        )
    )
    webhooks = client.list_webhooks()
    matches = _matching(webhooks, target_url)
    if len(matches) > 1:
        raise SystemExit(
            "More than one Revolut webhook uses the Coresome URL; reconcile manually without deleting educational webhooks"
        )
    if matches:
        webhook = matches[0]
        webhook_id = str(webhook.get("id") or "")
        events_match = (
            len(webhook.get("events") or []) == len(WEBHOOK_EVENTS)
            and set(webhook.get("events") or []) == set(WEBHOOK_EVENTS)
        )
        action = "existing"
        if args.check_only:
            print(
                json.dumps(
                    {
                        "url": target_url,
                        "webhook_id": webhook_id,
                        "event_count": len(webhook.get("events") or []),
                        "events_match": events_match,
                        "secret_file_present": secret_path.is_file(),
                        "mutations_performed": False,
                    },
                    sort_keys=True,
                )
            )
            return 0
        if not events_match:
            updated = client.update_webhook(webhook_id, url=target_url, events=WEBHOOK_EVENTS)
            webhook = updated
            action = "updated"
        if args.rotate_secret:
            rotated = client.rotate_webhook_secret(
                webhook_id, overlap_hours=args.overlap_hours
            )
            signing_secret = str(rotated.get("signing_secret") or "").strip()
            if not signing_secret:
                raise SystemExit("Revolut did not return the rotated signing secret")
            if not args.replace_secret_file and secret_path.exists():
                raise SystemExit(
                    "Provider rotation completed but local secret was retained; rerun with --replace-secret-file immediately and verify webhooks"
                )
            _atomic_secret_write(
                secret_path, signing_secret, owner=args.owner, group=args.group
            )
            action = "rotated"
        elif action == "existing":
            signing_secret = str(webhook.get("signing_secret") or "").strip()
            if not secret_path.exists() or args.replace_secret_file:
                if not signing_secret:
                    raise SystemExit("Revolut did not return a signing secret for installation")
                _atomic_secret_write(
                    secret_path,
                    signing_secret,
                    owner=args.owner,
                    group=args.group,
                )
                action = "secret-installed"
    else:
        if args.check_only or args.rotate_secret:
            raise SystemExit("No exact-URL Coresome webhook exists to inspect or rotate")
        webhook = client.create_webhook(url=target_url, events=WEBHOOK_EVENTS)
        signing_secret = str(webhook.get("signing_secret") or "").strip()
        if not signing_secret:
            raise SystemExit("Revolut did not return a signing secret for the new webhook")
        _atomic_secret_write(
            secret_path, signing_secret, owner=args.owner, group=args.group
        )
        action = "created"
    print(
        json.dumps(
            {
                "url": target_url,
                "webhook_id": str(webhook.get("id") or ""),
                "action": action,
                "event_count": len(WEBHOOK_EVENTS),
                "secret_file": str(secret_path),
                "payments_enabled_by_script": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
