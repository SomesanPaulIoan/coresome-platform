from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from commercial.billing import BillingPlatform
from commercial.config import DEFAULTS, load_config
from coresome.database import Database
from scripts.payments import activate_owner_checkout as activation


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"


class OwnerPaymentActivationTests(unittest.TestCase):
    @staticmethod
    def _config(root: Path) -> dict:
        return {
            "database": str(root / "commercial.db"),
            "migrations_dir": str(MIGRATIONS),
            "static_dir": str(root / "static"),
            "public_origin": "https://coresome.eu",
            "admin_origin": "http://100.119.169.43:8443",
            "allowed_origins": ["https://coresome.eu", "http://100.119.169.43:8443"],
            "infra": {"base_url": "https://x", "ca_cert": "x", "token_file": "x"},
            "legal_company": {
                "legal_name": "ZECE LA GRILE S.R.L.",
                "tax_id": "53193948",
            },
            "payments": {
                "enabled": False,
                "checkout_enabled": False,
                "checkout_restrict_to_allowlist": False,
                "checkout_allowed_user_ids": [],
                "secret_key_file": "/tmp/revolut-secret-unused",
                "webhook_secret_file": "/tmp/revolut-webhook-unused",
            },
            "invoicing": {
                "enabled": False,
                "fiscal_gate_approved": False,
                "series": "CORE",
                "company_tax_id": "53193948",
                "username_file": "/tmp/smartbill-user-unused",
                "token_file": "/tmp/smartbill-token-unused",
            },
            "email_delivery": {"enabled": True},
            "registration_mode": "invite",
        }

    def test_activation_is_single_account_ron_individual_and_non_draft(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = activation.prepared_config(self._config(root))
            self.assertNotIn("funding_mode", candidate)
            self.assertEqual(candidate["public_origin"], "https://coresome.eu")
            self.assertEqual(
                candidate["admin_origin"], "http://100.119.169.43:8443"
            )
            self.assertEqual(candidate["billing"]["terms_version"], "owner-test-2026-12-23")
            self.assertEqual(candidate["billing"]["privacy_version"], "owner-test-2026-12-23")
            self.assertTrue(candidate["payments"]["enabled"])
            self.assertTrue(candidate["payments"]["checkout_enabled"])
            self.assertTrue(candidate["payments"]["checkout_restrict_to_allowlist"])
            self.assertEqual(
                candidate["payments"]["checkout_allowed_user_ids"],
                ["usr-befcc779-7fdf-44fd-9986-cb3129e0328a"],
            )
            self.assertTrue(candidate["invoicing"]["enabled"])
            self.assertTrue(candidate["invoicing"]["fiscal_gate_approved"])
            self.assertEqual(candidate["invoicing"]["series"], "CORE")
            self.assertEqual(candidate["registration_mode"], "invite")
            path = root / "config.json"
            path.write_text(json.dumps(candidate), encoding="utf-8")
            loaded = load_config(path)
            self.assertNotIn("funding_mode", loaded)
            self.assertTrue(loaded["payments"]["checkout_enabled"])

    def test_activation_rejects_public_registration_or_wrong_issuer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            public = self._config(root)
            public["registration_mode"] = "public"
            with self.assertRaises(RuntimeError):
                activation.prepared_config(public)
            wrong_issuer = self._config(root)
            wrong_issuer["legal_company"]["tax_id"] = "00000000"
            with self.assertRaises(RuntimeError):
                activation.prepared_config(wrong_issuer)

    def test_general_romanian_policies_replace_the_owner_trial(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Database(Path(directory) / "commercial.db", MIGRATIONS)
            database.migrate()
            config = copy.deepcopy(DEFAULTS)
            config.update(
                {
                    "database": database.path,
                    "migrations_dir": MIGRATIONS,
                    "public_origin": "https://coresome.eu",
                }
            )
            billing = BillingPlatform(database, config)
            connection = database.connect()
            try:
                individual = billing._approved_tax_policy(connection, "RO", "INDIVIDUAL", "")
                self.assertIsNotNone(individual)
                self.assertEqual(individual["id"], "approved-ro-individual-no-v2")
                self.assertEqual(int(individual["rate_basis_points"]), 0)
                business = billing._approved_tax_policy(connection, "RO", "BUSINESS", "")
                self.assertIsNotNone(business)
                self.assertEqual(business["id"], "approved-ro-business-no-v1")
                self.assertEqual(
                    connection.execute(
                        "SELECT status FROM tax_policies "
                        "WHERE id = 'ro-individual-owner-test-2026-12-23'"
                    ).fetchone()["status"],
                    "RETIRED",
                )
                eu = billing._approved_tax_policy(connection, "DE", "INDIVIDUAL", "")
                self.assertIsNotNone(eu)
                self.assertEqual(eu["id"], "approved-eu-individual-no-v1")
                global_policy = billing._approved_tax_policy(
                    connection, "AE", "INDIVIDUAL", ""
                )
                self.assertIsNotNone(global_policy)
                self.assertEqual(global_policy["id"], "approved-xx-individual-no-v1")
            finally:
                connection.close()
            database.close()

    def test_activation_accepts_exact_zero_rate_policy(self) -> None:
        policy = {
            "status": "APPROVED",
            "country_code": "RO",
            "customer_type": "INDIVIDUAL",
            "vat_registered": "NO",
            "rate_basis_points": 0,
            "reverse_charge": 0,
        }
        self.assertTrue(activation.restricted_policy_valid(policy))
        self.assertFalse(
            activation.restricted_policy_valid({**policy, "reverse_charge": 1})
        )

    def test_customer_legal_version_is_commercial_version(self) -> None:
        source = (ROOT / "web/src/LegalPages.tsx").read_text(encoding="utf-8")
        bundle = json.loads(
            (ROOT / "web/src/legalBundle.generated.json").read_text(encoding="utf-8")
        )
        from scripts.legal.build_public_legal import build_bundle

        self.assertEqual(bundle, build_bundle())
        self.assertTrue(bundle["package_version"].startswith("commercial-"))
        self.assertEqual(len(bundle["documents"]), 30)
        self.assertIn("legalBundle.generated.json", source)
        self.assertNotIn("commercial-2026-12-24", source)
        self.assertNotIn("phase5-draft-2026-12-20", source)
        self.assertNotIn("Prepared for review", source)
        self.assertNotIn("Draft placeholder", source)

    def test_sqlite_and_postgres_policy_migrations_are_paired(self) -> None:
        sqlite_sql = (
            MIGRATIONS / "035_owner_test_ro_individual_non_vat.sql"
        ).read_text(encoding="utf-8")
        postgres_sql = (
            MIGRATIONS
            / "postgres/012_owner_test_ro_individual_non_vat.sql"
        ).read_text(encoding="utf-8")
        for sql in (sqlite_sql, postgres_sql):
            self.assertIn("ro-individual-owner-test-2026-12-23", sql)
            self.assertIn("'INDIVIDUAL'", sql)
            self.assertIn("'APPROVED'", sql)


if __name__ == "__main__":
    unittest.main()
