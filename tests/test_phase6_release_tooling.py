from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.phase6 import deploy_commercial_release as release


ROOT = Path(__file__).resolve().parents[1]


class Phase6ReleaseToolingTests(unittest.TestCase):
    def test_real_wallet_activation_preserves_payment_and_fiscal_gates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "funding_mode": "simulated",
                        "payments": {
                            "enabled": False,
                            "checkout_enabled": False,
                        },
                        "invoicing": {
                            "enabled": False,
                            "fiscal_gate_approved": False,
                        },
                    }
                ),
                encoding="utf-8",
            )
            result = release.prepare_config(path, enable_real_wallet=True)
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(result["funding_mode_before"], "simulated")
            self.assertEqual(result["funding_mode_after"], "real")
            self.assertEqual(loaded["funding_mode"], "real")
            self.assertFalse(loaded["payments"]["enabled"])
            self.assertFalse(loaded["payments"]["checkout_enabled"])
            self.assertFalse(loaded["invoicing"]["enabled"])
            self.assertFalse(loaded["invoicing"]["fiscal_gate_approved"])

    def test_wallet_release_refuses_active_payment_or_invoicing_flags(self) -> None:
        for config in (
            {"payments": {"enabled": True, "checkout_enabled": False}},
            {"payments": {"enabled": False, "checkout_enabled": True}},
            {"invoicing": {"enabled": True, "fiscal_gate_approved": False}},
            {"invoicing": {"enabled": False, "fiscal_gate_approved": True}},
        ):
            with self.subTest(config=config):
                with self.assertRaises(RuntimeError):
                    release.validate_activation_flags(config)

    def test_sqlite_and_postgres_migrations_are_paired_and_append_only(self) -> None:
        sqlite_path = ROOT / "commercial/migrations/031_phase6_invitations_promotions.sql"
        postgres_path = ROOT / release.MIGRATION_RELATIVE
        sqlite_sql = sqlite_path.read_text(encoding="utf-8")
        postgres_sql = postgres_path.read_text(encoding="utf-8")
        for table in release.PROMOTION_TABLES:
            self.assertIn(f"CREATE TABLE {table}", sqlite_sql)
            self.assertIn(f"CREATE TABLE {table}", postgres_sql)
        self.assertIn(
            "promotional_credit_ledger_no_update", sqlite_sql
        )
        self.assertIn(
            "promotional_credit_ledger_append_only", postgres_sql
        )
        self.assertIn("user_id TEXT NOT NULL UNIQUE", sqlite_sql)
        self.assertIn("user_id TEXT NOT NULL UNIQUE", postgres_sql)


if __name__ == "__main__":
    unittest.main()
