from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path

from coresome.common import validate_ssh_public_key


EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1


class ValidationError(ValueError):
    pass


def normalize_email(value: object) -> str:
    email = str(value or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        raise ValidationError("Enter a valid email address")
    return email


def validate_display_name(value: object) -> str:
    name = " ".join(str(value or "").split())
    if len(name) < 2 or len(name) > 80 or any(ord(ch) < 32 for ch in name):
        raise ValidationError("Display name must be between 2 and 80 characters")
    return name


def validate_password(value: object) -> str:
    password = str(value or "")
    if len(password) < 12 or len(password) > 128:
        raise ValidationError("Password must be between 12 and 128 characters")
    classes = sum(
        (
            any(ch.islower() for ch in password),
            any(ch.isupper() for ch in password),
            any(ch.isdigit() for ch in password),
            any(not ch.isalnum() for ch in password),
        )
    )
    if classes < 3:
        raise ValidationError(
            "Password must use at least three of: lowercase, uppercase, numbers, symbols"
        )
    return password


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=64 * 1024 * 1024,
        dklen=32,
    )
    return "$".join(
        (
            "scrypt",
            str(SCRYPT_N),
            str(SCRYPT_R),
            str(SCRYPT_P),
            base64.urlsafe_b64encode(salt).decode("ascii"),
            base64.urlsafe_b64encode(digest).decode("ascii"),
        )
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_text, expected_text = encoded.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode("ascii"))
        expected = base64.urlsafe_b64decode(expected_text.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 * 1024 * 1024,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def privacy_hash(value: str) -> str:
    if not value:
        return ""
    return hashlib.sha256(
        ("coresome-commercial-audit-v1:" + value).encode("utf-8")
    ).hexdigest()


def ssh_fingerprint(public_key: str) -> str:
    key = validate_ssh_public_key(public_key)
    encoded = key.split()[1]
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise ValidationError("Malformed SSH public key") from error
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode(
        "ascii"
    ).rstrip("=")


def generate_browser_only_placeholder_key() -> tuple[str, str]:
    """Create a valid public key whose private half is destroyed immediately.

    The key is intentionally unusable for conventional SSH. It satisfies the
    existing deployment contract while browser tools use separate ephemeral
    gateway keys.
    """
    with tempfile.TemporaryDirectory(prefix="coresome-browser-key-") as temp:
        private_path = Path(temp) / "placeholder"
        completed = subprocess.run(
            [
                "/usr/bin/ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-C",
                "coresome-browser-only-no-private-key",
                "-f",
                str(private_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=15,
            check=False,
        )
        if completed.returncode != 0:
            raise ValidationError(
                "Browser-only key generation is temporarily unavailable"
            )
        public_key = Path(str(private_path) + ".pub").read_text(
            encoding="utf-8"
        ).strip()
        validate_ssh_public_key(public_key)
        # Overwrite the private half before TemporaryDirectory unlinks it.
        size = private_path.stat().st_size
        descriptor = os.open(
            private_path,
            os.O_WRONLY | os.O_CLOEXEC,
        )
        try:
            zeros = memoryview(b"\0" * size)
            while zeros:
                written = os.write(descriptor, zeros)
                zeros = zeros[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return public_key, ssh_fingerprint(public_key)


def validate_ssh_key_name(value: object) -> str:
    name = " ".join(str(value or "").split())
    if len(name) < 1 or len(name) > 80 or any(ord(ch) < 32 for ch in name):
        raise ValidationError("SSH key name must be between 1 and 80 characters")
    return name
