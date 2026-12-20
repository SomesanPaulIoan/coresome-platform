#!/usr/bin/env python3
"""Interactively verify and install the five Coresome Purelymail identities."""

from __future__ import annotations

import argparse
import getpass
import imaplib
import json
import os
import pwd
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from install_smtp_credentials import (  # noqa: E402
    _atomic_write_private,
    install_credentials,
    verify_smtp_login,
)


PURELYMAIL_SMTP_HOST = "smtp.purelymail.com"
PURELYMAIL_SMTP_PORT = 465
PURELYMAIL_IMAP_HOST = "imap.purelymail.com"
PURELYMAIL_IMAP_PORT = 993


@dataclass(frozen=True)
class Identity:
    name: str
    address: str
    imap: bool = False


IDENTITIES: tuple[Identity, ...] = (
    Identity("alerts", "alerts@coresome.eu"),
    Identity("billing", "billing@coresome.eu"),
    Identity("noreply", "noreply@coresome.eu"),
    Identity("support", "support@coresome.eu", imap=True),
    Identity("contact", "contact@coresome.eu", imap=True),
)
COMMERCIAL_IDENTITIES = tuple(
    item for item in IDENTITIES if item.name != "alerts"
)


def scope_identities(scope: str) -> tuple[Identity, ...]:
    if scope == "commercial":
        return COMMERCIAL_IDENTITIES
    if scope == "alerting":
        return tuple(item for item in IDENTITIES if item.name == "alerts")
    raise ValueError("unsupported installation scope")


def build_imap_config(
    *,
    host: str,
    port: int,
    username: str,
    password_file: Path,
    timeout_s: int = 15,
) -> dict[str, object]:
    return {
        "host": host,
        "port": int(port),
        "username": username,
        "password_file": str(password_file),
        "security": "ssl",
        "mailbox": "INBOX",
        "timeout_s": int(timeout_s),
    }


def verify_imap_login(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    timeout_s: int = 20,
) -> None:
    context = ssl.create_default_context()
    client = imaplib.IMAP4_SSL(host, int(port), ssl_context=context, timeout=timeout_s)
    try:
        status, _data = client.login(username, password)
        if status != "OK":
            raise imaplib.IMAP4.error("IMAP authentication failed")
        status, _data = client.list()
        if status != "OK":
            raise imaplib.IMAP4.error("IMAP mailbox listing failed")
    finally:
        try:
            client.logout()
        except Exception:
            client.shutdown()


def install_imap_credentials(
    *,
    directory: Path,
    username: str,
    password: str,
    uid: int,
    gid: int,
    timeout_s: int = 15,
) -> Path:
    password_path = directory / "imap-password"
    config_path = directory / "imap.json"
    config = build_imap_config(
        host=PURELYMAIL_IMAP_HOST,
        port=PURELYMAIL_IMAP_PORT,
        username=username,
        password_file=password_path,
        timeout_s=timeout_s,
    )
    _atomic_write_private(
        password_path, password.encode("utf-8"), uid=uid, gid=gid
    )
    _atomic_write_private(
        config_path,
        (json.dumps(config, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        uid=uid,
        gid=gid,
    )
    return config_path


def prompt_password(address: str) -> str:
    password = getpass.getpass(f"Purelymail app password for {address}: ")
    if not password or any(character in password for character in "\r\n\x00"):
        raise ValueError("password cannot be empty or contain control characters")
    return password


def verify_identity_password(identity: Identity, password: str) -> None:
    verify_smtp_login(
        host=PURELYMAIL_SMTP_HOST,
        port=PURELYMAIL_SMTP_PORT,
        username=identity.address,
        password=password,
        security="ssl",
        timeout_s=20,
    )
    if identity.imap:
        verify_imap_login(
            host=PURELYMAIL_IMAP_HOST,
            port=PURELYMAIL_IMAP_PORT,
            username=identity.address,
            password=password,
            timeout_s=20,
        )


def install_scope(scope: str, passwords: dict[str, str]) -> list[dict[str, str]]:
    installed: list[dict[str, str]] = []
    commercial_account = None
    if scope == "commercial":
        commercial_account = pwd.getpwnam("coresome-commercial")
        identity_root = Path("/etc/coresome-commercial/email")
        if identity_root.is_symlink():
            raise ValueError("email identity directory must not be a symlink")
        identity_root.mkdir(parents=True, exist_ok=True)
        os.chown(identity_root, 0, commercial_account.pw_gid)
        os.chmod(identity_root, 0o750)
    for identity in scope_identities(scope):
        password = passwords[identity.name]
        if scope == "alerting":
            config_path = install_credentials(
                role="alerting",
                host=PURELYMAIL_SMTP_HOST,
                port=PURELYMAIL_SMTP_PORT,
                sender=identity.address,
                username=identity.address,
                password=password,
                security="ssl",
                timeout_s=15,
            )
            installed.append(
                {
                    "identity": identity.name,
                    "address": identity.address,
                    "smtp_config": str(config_path),
                }
            )
            continue

        if commercial_account is None:
            raise ValueError("commercial service account is unavailable")
        directory = Path("/etc/coresome-commercial/email") / identity.name
        config_path = install_credentials(
            role="transactional",
            host=PURELYMAIL_SMTP_HOST,
            port=PURELYMAIL_SMTP_PORT,
            sender=identity.address,
            username=identity.address,
            password=password,
            security="ssl",
            timeout_s=15,
            destination_dir=directory,
            uid=commercial_account.pw_uid,
            gid=commercial_account.pw_gid,
            directory_uid=pwd.getpwnam("root").pw_uid,
            directory_gid=commercial_account.pw_gid,
            directory_mode=0o750,
        )
        record = {
            "identity": identity.name,
            "address": identity.address,
            "smtp_config": str(config_path),
        }
        if identity.imap:
            imap_config = install_imap_credentials(
                directory=directory,
                username=identity.address,
                password=password,
                uid=commercial_account.pw_uid,
                gid=commercial_account.pw_gid,
            )
            record["imap_config"] = str(imap_config)
        installed.append(record)
    return installed


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Prompt without echo, verify SMTP/IMAP, and install protected "
            "Coresome Purelymail credentials."
        )
    )
    parser.add_argument(
        "--scope",
        choices=("commercial", "alerting"),
        default="commercial",
        help=(
            "commercial installs billing, noreply, support and contact; "
            "alerting installs alerts@ only"
        ),
    )
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("this command must run as root")

    passwords: dict[str, str] = {}
    try:
        for identity in scope_identities(args.scope):
            for attempt in range(3):
                password = prompt_password(identity.address)
                try:
                    verify_identity_password(identity, password)
                except Exception as error:
                    print(
                        f"Verification failed for {identity.address} "
                        f"({type(error).__name__}); no files were written.",
                        file=sys.stderr,
                    )
                    if attempt == 2:
                        return 1
                    continue
                passwords[identity.name] = password
                break

        installed = install_scope(args.scope, passwords)
        print(
            json.dumps(
                {
                    "scope": args.scope,
                    "provider": "purelymail",
                    "verified": True,
                    "installed": installed,
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        passwords.clear()


if __name__ == "__main__":
    raise SystemExit(main())
