from __future__ import annotations

import json
import os
import smtplib
import stat
import tempfile
import unittest
from pathlib import Path

from tests.test_alerting import MockSMTPServer

try:
    from scripts.phase5.install_smtp_credentials import (
        _read_password_file,
        build_config,
        install_credentials,
        verify_smtp_login,
    )
    SMTP_INSTALLER_AVAILABLE = True
except ImportError:  # pragma: no cover
    SMTP_INSTALLER_AVAILABLE = False

try:
    from scripts.phase5.install_purelymail_credentials import scope_identities
    PURELYMAIL_INSTALLER_AVAILABLE = True
except ImportError:  # pragma: no cover
    PURELYMAIL_INSTALLER_AVAILABLE = False


@unittest.skipUnless(SMTP_INSTALLER_AVAILABLE, "SMTP installer unavailable")
class SmtpCredentialInstallerTests(unittest.TestCase):
    @unittest.skipUnless(
        PURELYMAIL_INSTALLER_AVAILABLE,
        "Purelymail credential installer unavailable",
    )
    def test_identity_scopes_enforce_least_privilege(self) -> None:
        commercial = scope_identities("commercial")
        alerting = scope_identities("alerting")
        self.assertEqual(
            [item.name for item in commercial],
            ["billing", "noreply", "support", "contact"],
        )
        self.assertEqual([item.name for item in alerting], ["alerts"])

    def test_login_verification_uses_real_smtp_auth_without_logging_secret(self) -> None:
        password = "synthetic-smtp-password"
        with MockSMTPServer("alerts@coresome.eu", password) as server:
            verify_smtp_login(
                host="127.0.0.1",
                port=server.port,
                username="alerts@coresome.eu",
                password=password,
                security="none",
                allow_insecure_loopback=True,
            )
            with self.assertRaises(smtplib.SMTPAuthenticationError):
                verify_smtp_login(
                    host="127.0.0.1",
                    port=server.port,
                    username="alerts@coresome.eu",
                    password="wrong-password",
                    security="none",
                    allow_insecure_loopback=True,
                )

    def test_install_writes_private_config_and_separate_password_file(self) -> None:
        password = "synthetic-smtp-password-9f6a"
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "commercial-smtp"
            config_path = install_credentials(
                role="transactional",
                host="smtp.hostinger.com",
                port=465,
                sender="noreply@coresome.eu",
                username="noreply@coresome.eu",
                password=password,
                security="ssl",
                timeout_s=15,
                destination_dir=destination,
                uid=os.getuid(),
                gid=os.getgid(),
                directory_uid=os.getuid(),
                directory_gid=os.getgid(),
                directory_mode=0o700,
            )
            self.assertEqual(config_path, destination / "smtp.json")
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(config_path.stat().st_mode), 0o600)
            password_path = destination / "smtp-password"
            self.assertEqual(stat.S_IMODE(password_path.stat().st_mode), 0o600)
            self.assertEqual(password_path.read_text(encoding="utf-8"), password)
            stored = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["host"], "smtp.hostinger.com")
            self.assertEqual(stored["port"], 465)
            self.assertEqual(stored["from_address"], "noreply@coresome.eu")
            self.assertEqual(stored["username"], "noreply@coresome.eu")
            self.assertEqual(stored["security"], "ssl")
            self.assertEqual(stored["password_file"], str(password_path))
            self.assertNotIn(password, json.dumps(stored))

    def test_credential_rotation_replaces_secret_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "rotated"
            shared = {
                "role": "transactional",
                "host": "smtp.purelymail.com",
                "port": 465,
                "sender": "support@coresome.eu",
                "username": "support@coresome.eu",
                "security": "ssl",
                "timeout_s": 15,
                "destination_dir": destination,
                "uid": os.getuid(),
                "gid": os.getgid(),
                "directory_uid": os.getuid(),
                "directory_gid": os.getgid(),
                "directory_mode": 0o700,
            }
            install_credentials(**shared, password="first-synthetic-password")
            config_path = install_credentials(
                **shared, password="second-synthetic-password"
            )
            password_path = destination / "smtp-password"
            self.assertEqual(
                password_path.read_text(encoding="utf-8"),
                "second-synthetic-password",
            )
            self.assertNotIn(
                "first-synthetic-password",
                config_path.read_text(encoding="utf-8"),
            )
            self.assertEqual(
                sorted(path.name for path in destination.iterdir()),
                ["smtp-password", "smtp.json"],
            )
            self.assertEqual(stat.S_IMODE(password_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(config_path.stat().st_mode), 0o600)

    def test_password_input_rejects_loose_modes_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            loose = root / "loose-password"
            loose.write_text("secret", encoding="utf-8")
            loose.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "0600"):
                _read_password_file(loose)
            strict = root / "strict-password"
            strict.write_text("secret", encoding="utf-8")
            strict.chmod(0o600)
            link = root / "password-link"
            link.symlink_to(strict)
            with self.assertRaisesRegex(ValueError, "symlink"):
                _read_password_file(link)

    def test_config_builder_sets_explicit_tls_contract(self) -> None:
        config = build_config(
            host="smtp.hostinger.com",
            port=587,
            sender="alerts@coresome.eu",
            username="alerts@coresome.eu",
            password_file=Path("/etc/coresome-alerting/smtp-password"),
            security="starttls",
            timeout_s=20,
        )
        self.assertEqual(config["security"], "starttls")
        self.assertEqual(config["port"], 587)
        self.assertEqual(config["timeout_s"], 20)


if __name__ == "__main__":
    unittest.main()
