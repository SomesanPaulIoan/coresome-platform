from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from coresome.alerting import SMTPConfig, load_smtp_config


IDENTITY_NAMES = ("alerts", "billing", "noreply", "support", "contact")
IDENTITY_ADDRESSES = {
    name: f"{name}@coresome.eu" for name in IDENTITY_NAMES
}
PURELYMAIL_SMTP_HOST = "smtp.purelymail.com"
PURELYMAIL_IMAP_HOST = "imap.purelymail.com"
IMAP_IDENTITIES = frozenset({"support", "contact"})


class EmailIdentityError(ValueError):
    """A protected email identity configuration is missing or unsafe."""


@dataclass(frozen=True)
class IMAPConfig:
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    security: str = "ssl"
    mailbox: str = "INBOX"
    timeout_s: int = 15


def _private_file(path: Path, label: str) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as error:
        raise EmailIdentityError(f"{label} is unavailable") from error
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise EmailIdentityError(f"{label} must be a regular non-symlink file")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise EmailIdentityError(f"{label} must be mode 0600 or stricter")
    if info.st_uid != os.geteuid():
        raise EmailIdentityError(f"{label} must be owned by the service account")
    return info


def _load_private_json(path: Path, label: str) -> dict[str, Any]:
    info = _private_file(path, label)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise EmailIdentityError(f"{label} is invalid") from error
    if not isinstance(payload, dict):
        raise EmailIdentityError(f"{label} must contain a JSON object")
    password_path_value = payload.get("password_file")
    if not isinstance(password_path_value, str) or not Path(password_path_value).is_absolute():
        raise EmailIdentityError(f"{label} password_file must be absolute")
    password_path = Path(password_path_value)
    password_info = _private_file(password_path, f"{label} password")
    if password_info.st_uid != info.st_uid:
        raise EmailIdentityError(f"{label} and password file owners must match")
    return payload


def secure_load_smtp_config(
    path: Path,
    *,
    expected_address: str,
    enforce_purelymail: bool = True,
) -> SMTPConfig:
    payload = _load_private_json(path, "SMTP config")
    try:
        config = load_smtp_config(path)
    except (OSError, ValueError) as error:
        raise EmailIdentityError("SMTP config is invalid") from error
    if config is None:
        raise EmailIdentityError("SMTP config is missing")
    if config.from_address != expected_address or (
        config.username and config.username != expected_address
    ):
        raise EmailIdentityError("SMTP identity address mismatch")
    if enforce_purelymail and (
        config.host != PURELYMAIL_SMTP_HOST
        or config.port not in {465, 587}
        or config.security not in {"ssl", "starttls"}
    ):
        raise EmailIdentityError("SMTP must use the official Purelymail endpoint")
    if payload.get("password_file") != str(Path(str(payload.get("password_file")))):
        raise EmailIdentityError("SMTP password path is invalid")
    return config


def secure_load_imap_config(
    path: Path,
    *,
    expected_address: str,
    enforce_purelymail: bool = True,
) -> IMAPConfig:
    payload = _load_private_json(path, "IMAP config")
    host = str(payload.get("host") or "").strip()
    security = str(payload.get("security") or "ssl").strip().lower()
    mailbox = str(payload.get("mailbox") or "INBOX").strip() or "INBOX"
    username = str(payload.get("username") or "").strip().lower()
    try:
        port = int(payload.get("port") or 993)
        timeout_s = max(3, min(60, int(payload.get("timeout_s") or 15)))
    except (TypeError, ValueError) as error:
        raise EmailIdentityError("IMAP port or timeout is invalid") from error
    if security != "ssl":
        raise EmailIdentityError("IMAP must use implicit TLS")
    if enforce_purelymail and (host != PURELYMAIL_IMAP_HOST or port != 993):
        raise EmailIdentityError("IMAP must use the official Purelymail endpoint")
    if username != expected_address:
        raise EmailIdentityError("IMAP identity address mismatch")
    password = Path(str(payload["password_file"])).read_text(encoding="utf-8").rstrip("\r\n")
    if not password:
        raise EmailIdentityError("IMAP password is empty")
    return IMAPConfig(
        host=host,
        port=port,
        username=username,
        password=password,
        security=security,
        mailbox=mailbox,
        timeout_s=timeout_s,
    )


class EmailIdentityRegistry:
    """Load least-privilege Purelymail identity configs from disk."""

    def __init__(
        self,
        email_config: dict[str, Any],
        *,
        smtp_override: SMTPConfig | None = None,
    ) -> None:
        self.config = email_config
        self._smtp_override = smtp_override
        self.identity_dir = Path(
            str(email_config.get("identity_config_dir") or "/etc/coresome-commercial/email")
        )
        self.provider = str(email_config.get("provider") or "purelymail").strip().lower()
        self.purelymail_only = self.provider == "purelymail"

    def smtp_path(self, identity: str) -> Path:
        if identity not in IDENTITY_NAMES:
            raise EmailIdentityError("unknown email identity")
        return self.identity_dir / identity / "smtp.json"

    def imap_path(self, identity: str) -> Path:
        if identity not in IMAP_IDENTITIES:
            raise EmailIdentityError("IMAP is configured only for support and contact")
        return self.identity_dir / identity / "imap.json"

    def smtp_config(self, identity: str) -> SMTPConfig | None:
        if identity not in IDENTITY_NAMES:
            raise EmailIdentityError("unknown email identity")
        if self._smtp_override is not None:
            return self._smtp_override
        path = self.smtp_path(identity)
        if not path.is_file():
            return None
        return secure_load_smtp_config(
            path,
            expected_address=IDENTITY_ADDRESSES[identity],
            enforce_purelymail=self.purelymail_only,
        )

    def imap_config(self, identity: str) -> IMAPConfig | None:
        if identity not in IMAP_IDENTITIES:
            return None
        path = self.imap_path(identity)
        if not path.is_file():
            return None
        return secure_load_imap_config(
            path,
            expected_address=IDENTITY_ADDRESSES[identity],
            enforce_purelymail=self.purelymail_only,
        )

    def status(self) -> dict[str, dict[str, Any]]:
        status: dict[str, dict[str, Any]] = {}
        for identity in IDENTITY_NAMES:
            try:
                smtp = self.smtp_config(identity)
                smtp_error = None
            except (EmailIdentityError, OSError, ValueError, KeyError):
                smtp = None
                smtp_error = "invalid_configuration"
            try:
                imap = self.imap_config(identity) if identity in IMAP_IDENTITIES else None
                imap_error = None
            except (EmailIdentityError, OSError, ValueError, KeyError):
                imap = None
                imap_error = "invalid_configuration"
            status[identity] = {
                "address": IDENTITY_ADDRESSES[identity],
                "smtp_configured": smtp is not None,
                "smtp_error": smtp_error,
                "smtp_host": smtp.host if smtp else PURELYMAIL_SMTP_HOST,
                "smtp_port": smtp.port if smtp else 465,
                "smtp_security": smtp.security if smtp else "ssl",
                "imap_required": identity in IMAP_IDENTITIES,
                "imap_configured": imap is not None if identity in IMAP_IDENTITIES else None,
                "imap_error": imap_error,
                "imap_host": imap.host if imap else PURELYMAIL_IMAP_HOST,
                "imap_port": imap.port if imap else 993,
                "last_sync_at": None,
            }
        return status
