#!/usr/bin/env python3
"""Install and verify root/service-owned Coresome SMTP credentials."""

from __future__ import annotations

import argparse
import json
import os
import pwd
import re
import smtplib
import ssl
import stat
import sys
import tempfile
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coresome.alerting import SMTPConfig, SMTPTransport, load_smtp_config  # noqa: E402


DEFAULT_HOST = "smtp.hostinger.com"
DEFAULT_PORT = 465
DEFAULT_SECURITY = "ssl"
TEST_RECIPIENT = "paul.somesan02@gmail.com"
ROLE_SETTINGS = {
    "alerting": {
        "directory": Path("/etc/coresome-alerting"),
        "sender": "alerts@coresome.eu",
        "owner": "root",
        "group": "root",
        "directory_mode": 0o700,
    },
    "transactional": {
        "directory": Path("/etc/coresome-commercial"),
        "sender": "noreply@coresome.eu",
        "owner": "coresome-commercial",
        "group": "coresome-commercial",
        "directory_mode": 0o750,
    },
}
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+$")


def _validate_email(value: str, label: str) -> str:
    normalized = value.strip().lower()
    if (
        not normalized
        or len(normalized) > 254
        or any(character in normalized for character in "\r\n\t ")
        or not EMAIL_RE.fullmatch(normalized)
    ):
        raise ValueError(f"{label} must be a valid email address")
    return normalized


def _read_password_file(path: Path) -> str:
    if not path.is_absolute():
        raise ValueError("password input path must be absolute")
    if path.is_symlink() or not path.is_file():
        raise ValueError("password input must be a regular non-symlink file")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise ValueError("password input must be mode 0600 or stricter")
    password = path.read_text(encoding="utf-8").rstrip("\r\n")
    if not password or "\n" in password or "\r" in password or "\x00" in password:
        raise ValueError("password input contains an invalid value")
    return password


def build_config(
    *,
    host: str,
    port: int,
    sender: str,
    username: str,
    password_file: Path,
    security: str,
    timeout_s: int = 15,
) -> dict[str, object]:
    return {
        "host": host,
        "port": int(port),
        "from_address": sender,
        "username": username,
        "password_file": str(password_file),
        "security": security,
        "timeout_s": int(timeout_s),
    }


def verify_smtp_login(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    security: str,
    timeout_s: int = 15,
    allow_insecure_loopback: bool = False,
) -> None:
    loopback = host in {"127.0.0.1", "::1", "localhost"}
    if security == "none" and not (loopback and allow_insecure_loopback):
        raise ValueError("plaintext SMTP is allowed only for explicit loopback tests")
    context = ssl.create_default_context()
    if security == "ssl":
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            host, int(port), timeout=timeout_s, context=context
        )
    else:
        client = smtplib.SMTP(host, int(port), timeout=timeout_s)
    try:
        client.ehlo()
        if security == "starttls":
            client.starttls(context=context)
            client.ehlo()
        client.login(username, password)
    finally:
        try:
            client.quit()
        except Exception:
            client.close()


def _atomic_write_private(path: Path, data: bytes, *, uid: int, gid: int) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(temporary, uid, gid)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary.exists():
            temporary.unlink()


def install_credentials(
    *,
    role: str,
    host: str,
    port: int,
    sender: str,
    username: str,
    password: str,
    security: str,
    timeout_s: int,
    destination_dir: Path | None = None,
    uid: int | None = None,
    gid: int | None = None,
    directory_uid: int | None = None,
    directory_gid: int | None = None,
    directory_mode: int | None = None,
) -> Path:
    settings = ROLE_SETTINGS[role]
    directory = destination_dir or settings["directory"]
    owner = (
        uid
        if uid is not None
        else pwd.getpwnam(str(settings["owner"])).pw_uid
    )
    group = (
        gid
        if gid is not None
        else pwd.getpwnam(str(settings["group"])).pw_gid
    )
    owner_directory = (
        directory_uid
        if directory_uid is not None
        else pwd.getpwnam("root").pw_uid
    )
    group_directory = (
        directory_gid if directory_gid is not None else group
    )
    directory_mode = int(directory_mode or settings["directory_mode"])
    if directory.is_symlink():
        raise ValueError("SMTP configuration directory must not be a symlink")
    directory.mkdir(parents=True, exist_ok=True)
    os.chown(directory, owner_directory, group_directory)
    os.chmod(directory, directory_mode)
    password_path = directory / "smtp-password"
    config_path = directory / "smtp.json"
    config = build_config(
        host=host,
        port=port,
        sender=sender,
        username=username,
        password_file=password_path,
        security=security,
        timeout_s=timeout_s,
    )
    _atomic_write_private(
        password_path, password.encode("utf-8"), uid=owner, gid=group
    )
    _atomic_write_private(
        config_path,
        (json.dumps(config, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        uid=owner,
        gid=group,
    )
    loaded = load_smtp_config(config_path)
    if loaded is None or loaded.from_address != sender or loaded.username != username:
        raise RuntimeError("installed SMTP configuration did not validate")
    return config_path


def send_verification(config_path: Path, role: str) -> None:
    smtp = load_smtp_config(config_path)
    if smtp is None:
        raise RuntimeError("SMTP configuration is not available")
    message = EmailMessage()
    message["From"] = smtp.from_address
    message["To"] = TEST_RECIPIENT
    message["Subject"] = f"Coresome {role} SMTP verification"
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain="coresome.eu")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(
        f"Coresome {role} SMTP delivery verification.\n\n"
        f"Sender: {smtp.from_address}\n"
        "This is a controlled operational test message.\n"
    )
    SMTPTransport(smtp).send(message)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Install verified Coresome SMTP routing and secret files"
    )
    parser.add_argument("--role", choices=sorted(ROLE_SETTINGS), required=True)
    parser.add_argument("--sender")
    parser.add_argument("--username")
    parser.add_argument("--password-file", required=True)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int)
    parser.add_argument(
        "--security", choices=("ssl", "starttls"), default=DEFAULT_SECURITY
    )
    parser.add_argument("--timeout-s", type=int, default=15)
    parser.add_argument("--send-test", action="store_true")
    args = parser.parse_args()

    if os.geteuid() != 0:
        parser.error("this command must run as root")
    sender = _validate_email(
        args.sender or str(ROLE_SETTINGS[args.role]["sender"]), "sender"
    )
    if sender.rsplit("@", 1)[-1] != "coresome.eu":
        parser.error("sender must be an official coresome.eu mailbox")
    username = _validate_email(args.username or sender, "username")
    host = str(args.host).strip()
    if not host or any(character in host for character in "/@ \t\r\n"):
        parser.error("invalid SMTP host")
    port = args.port or (DEFAULT_PORT if args.security == DEFAULT_SECURITY else 587)
    if not 1 <= port <= 65535 or not 3 <= args.timeout_s <= 60:
        parser.error("invalid SMTP port or timeout")
    password = _read_password_file(Path(args.password_file))

    try:
        verify_smtp_login(
            host=host,
            port=port,
            username=username,
            password=password,
            security=args.security,
            timeout_s=args.timeout_s,
        )
    except smtplib.SMTPAuthenticationError:
        print("SMTP_VERIFY_FAILED authentication rejected", file=sys.stderr)
        return 1
    except (OSError, smtplib.SMTPException, ssl.SSLError) as error:
        print(
            f"SMTP_VERIFY_FAILED transport={type(error).__name__}", file=sys.stderr
        )
        return 1

    config_path = install_credentials(
        role=args.role,
        host=host,
        port=port,
        sender=sender,
        username=username,
        password=password,
        security=args.security,
        timeout_s=args.timeout_s,
    )
    if args.send_test:
        try:
            send_verification(config_path, args.role)
        except Exception as error:
            print(
                f"SMTP_TEST_FAILED transport={type(error).__name__}",
                file=sys.stderr,
            )
            return 1
    print(
        json.dumps(
            {
                "role": args.role,
                "sender": sender,
                "host": host,
                "port": port,
                "security": args.security,
                "config": str(config_path),
                "verified": True,
                "test_sent": bool(args.send_test),
                "test_recipient": TEST_RECIPIENT if args.send_test else None,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
