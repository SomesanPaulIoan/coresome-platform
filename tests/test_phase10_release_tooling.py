from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.phase10 import deploy_commercial_release as release


class Phase10ReleaseToolingTests(unittest.TestCase):
    def test_runtime_configuration_retires_allowlist_without_losing_secret_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "config.json"
            original = {
                "billing": {
                    "terms_version": "owner-test-2026-12-23",
                    "privacy_version": "owner-test-2026-12-23",
                },
                "payments": {
                    "enabled": True,
                    "checkout_enabled": True,
                    "checkout_restrict_to_allowlist": True,
                    "checkout_allowed_user_ids": ["usr-owner"],
                    "secret_key_file": "/protected/revolut.key",
                    "webhook_secret_file": "/protected/webhook.key",
                },
            }
            path.write_text(json.dumps(original), encoding="utf-8")
            os.chmod(path, 0o640)
            original_stat = path.stat()
            backup = root / "config-backup.json"
            shutil.copy2(path, backup)

            release.remove_retired_allowlist(path, original)
            updated = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("checkout_restrict_to_allowlist", updated["payments"])
            self.assertNotIn("checkout_allowed_user_ids", updated["payments"])
            self.assertEqual(
                updated["payments"]["secret_key_file"],
                "/protected/revolut.key",
            )
            self.assertEqual(updated["billing"]["terms_version"], release.TERMS_VERSION)
            self.assertEqual(updated["billing"]["privacy_version"], release.PRIVACY_VERSION)
            self.assertEqual(path.stat().st_mode & 0o777, original_stat.st_mode & 0o777)

            release.restore_config_backup(path, backup, original_stat)
            restored = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(restored["payments"]["checkout_restrict_to_allowlist"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_deployment_validation_keeps_payment_issuer_and_email_invariants(self) -> None:
        valid = {
            "payments": {
                "enabled": True,
                "checkout_enabled": True,
                "webhook_url": "https://coresome.eu/api/v1/payments/revolut/webhook",
                "secret_key_file": "/protected/revolut.key",
                "webhook_secret_file": "/protected/webhook.key",
            },
            "invoicing": {
                "enabled": True,
                "fiscal_gate_approved": True,
                "series": "CORE",
                "company_tax_id": "53193948",
                "record_collection": True,
            },
            "email_delivery": {"enabled": True},
        }
        release.validate_config(valid)
        with self.assertRaises(RuntimeError):
            release.validate_config({**valid, "funding_mode": "simulated"})
        with self.assertRaises(RuntimeError):
            release.validate_config(
                {**valid, "legal_company": {"legal_name": "Wrong", "tax_id": "53193948"}}
            )


if __name__ == "__main__":
    unittest.main()
