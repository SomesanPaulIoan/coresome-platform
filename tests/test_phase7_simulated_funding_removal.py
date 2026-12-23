from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from commercial.config import load_config
from coresome.database import Database
from scripts.phase7 import deploy_commercial_release as cleanup_release
from tests.test_commercial_platform import CommercialFixture


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"


class SimulatedFundingRemovalTests(unittest.TestCase):
    def test_cleanup_release_removes_legacy_funding_key_without_touching_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "funding_mode": "real",
                        "payments": {"enabled": False, "checkout_enabled": False},
                        "invoicing": {
                            "enabled": False,
                            "fiscal_gate_approved": False,
                        },
                    }
                ),
                encoding="utf-8",
            )
            result = cleanup_release.prepare_config(path)
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(result["legacy_funding_mode_removed"])
            self.assertFalse(result["funding_mode_configured"])
            self.assertNotIn("funding_mode", loaded)
            self.assertFalse(loaded["payments"]["enabled"])
            self.assertFalse(loaded["payments"]["checkout_enabled"])
            self.assertFalse(loaded["invoicing"]["enabled"])
            self.assertFalse(loaded["invoicing"]["fiscal_gate_approved"])

    def test_cleanup_release_rejects_simulated_configuration(self) -> None:
        with self.assertRaises(RuntimeError):
            cleanup_release.validate_config(
                {
                    "funding_mode": "simulated",
                    "payments": {"enabled": False, "checkout_enabled": False},
                    "invoicing": {"enabled": False, "fiscal_gate_approved": False},
                }
            )

    def test_configuration_rejects_any_simulated_funding_mode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "database": str(root / "commercial.db"),
                        "migrations_dir": str(MIGRATIONS),
                        "static_dir": str(root / "static"),
                        "public_origin": "https://coresome.eu",
                        "infra": {
                            "base_url": "https://x",
                            "ca_cert": "x",
                            "token_file": "x",
                        },
                        "funding_mode": "simulated",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(
                RuntimeError, "legacy funding mode is unsupported"
            ):
                load_config(path)

    def test_migration_archives_every_legacy_row_and_removes_operational_tables(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            migration_dir = Path(directory) / "migrations"
            migration_dir.mkdir()
            for migration in sorted(MIGRATIONS.glob("0*.sql")):
                if migration.name < "032_phase7_remove_simulated_funding.sql":
                    shutil.copy2(migration, migration_dir / migration.name)
            database = Database(Path(directory) / "commercial.db", migration_dir)
            database.migrate()
            now = 1_800_000_000.0
            connection = database.connect()
            try:
                with database.transaction(connection):
                    connection.execute(
                        """
                        INSERT INTO users(id, email, display_name, password_hash,
                            role, status, email_verified, created_at, updated_at)
                        VALUES ('usr-archive', 'archive@example.test', 'Archive',
                            'unused', 'customer', 'APPROVED', 1, ?, ?)
                        """,
                        (now, now),
                    )
                    connection.execute(
                        "INSERT INTO credit_accounts(user_id, balance_usd, updated_at) VALUES ('usr-archive', 1682.41655777, ?)",
                        (now,),
                    )
                    for entry_id, amount in (("bill-1", 1700.0), ("bill-2", -17.58344223)):
                        connection.execute(
                            """
                            INSERT INTO billing_entries(id, user_id, kind, amount_usd,
                                description, reference_id, metadata_json, simulated, created_at)
                            VALUES (?, 'usr-archive', 'ADJUSTMENT', ?, 'Legacy test credit',
                                ?, '{}', 1, ?)
                            """,
                            (entry_id, amount, entry_id, now),
                        )
                    connection.execute(
                        "INSERT INTO ssh_keys(id, user_id, name, public_key, fingerprint, created_at) VALUES ('key-archive', 'usr-archive', 'test', 'ssh-ed25519 fixture', 'SHA256:fixture', ?)",
                        (now,),
                    )
                    connection.execute(
                        "INSERT INTO offers(public_id, host_id, model, created_at, updated_at) VALUES ('offer-archive', 'rig1', 'GPU', ?, ?)",
                        (now, now),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployments(id, user_id, offer_public_id, host_id, model,
                            template_id, name, gpu_count, vcpus, memory_mb, storage_gb,
                            image, ssh_key_id, infra_idempotency_key, pricing_json,
                            funding_mode, created_at, updated_at)
                        VALUES ('dep-archive', 'usr-archive', 'offer-archive', 'rig1', 'GPU',
                            'ubuntu-cuda', 'legacy', 1, 2, 8192, 20, 'image',
                            'key-archive', 'idem-archive', '{}', 'SIMULATED', ?, ?)
                        """,
                        (now, now),
                    )
                    connection.execute(
                        """
                        INSERT INTO usage_snapshots(usage_interval_id, deployment_id,
                            user_id, started_at, stopped_at, billable_seconds,
                            gpu_seconds, gpu_count, gpu_models_json, vcpus,
                            memory_mb, disk_gb, cost_usd, billed, updated_at)
                        VALUES ('usage-archive', 'dep-archive', 'usr-archive', ?, ?, 60,
                            60, 1, '[]', 2, 8192, 20, 2.66714278, 1, ?)
                        """,
                        (now, now + 60, now + 60),
                    )
                    connection.execute(
                        """
                        INSERT INTO audit_events(actor_user_id, actor_role, action,
                            target_type, target_id, outcome, detail_json, created_at)
                        VALUES ('usr-archive', 'customer', 'billing.test_topup',
                            'credit_account', 'usr-archive', 'success', '{}', ?)
                        """,
                        (now,),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployment_events(deployment_id, kind, message,
                            detail_json, created_at)
                        VALUES ('dep-archive', 'balance_exhausted_stop', 'Exhausted', '{}', ?)
                        """,
                        (now,),
                    )
            finally:
                connection.close()

            shutil.copy2(
                MIGRATIONS / "032_phase7_remove_simulated_funding.sql",
                migration_dir / "032_phase7_remove_simulated_funding.sql",
            )
            database.migrate()
            connection = database.connect()
            try:
                retired = connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type = 'table' "
                    "AND name IN ('credit_accounts', 'billing_entries')"
                ).fetchone()[0]
                self.assertEqual(retired, 0)
                archived_balance = connection.execute(
                    "SELECT * FROM archive_simulated_credit_accounts"
                ).fetchone()
                self.assertEqual(archived_balance["user_id"], "usr-archive")
                self.assertAlmostEqual(archived_balance["balance_usd"], 1682.41655777)
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM archive_simulated_billing_entries"
                    ).fetchone()[0],
                    2,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM archive_simulated_usage_snapshots"
                    ).fetchone()[0],
                    1,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM archive_simulated_audit_events "
                        "WHERE action = 'billing.test_topup'"
                    ).fetchone()[0],
                    1,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM archive_simulated_deployment_events"
                    ).fetchone()[0],
                    1,
                )
                self.assertEqual(
                    connection.execute("SELECT count(*) FROM usage_snapshots").fetchone()[0],
                    0,
                )
                manifest = connection.execute(
                    "SELECT * FROM simulated_funding_removal_manifest WHERE id = 1"
                ).fetchone()
                self.assertEqual(manifest["credit_account_rows"], 1)
                self.assertEqual(manifest["billing_entry_rows"], 2)
                self.assertEqual(manifest["usage_snapshot_rows"], 1)
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE archive_simulated_credit_accounts SET balance_usd = 0"
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE deployments SET funding_mode = 'SIMULATED' WHERE id = 'dep-archive'"
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        """
                        INSERT INTO deployments(id, user_id, offer_public_id, host_id, model,
                            template_id, name, gpu_count, vcpus, memory_mb, storage_gb,
                            image, ssh_key_id, infra_idempotency_key, pricing_json,
                            funding_mode, created_at, updated_at)
                        VALUES ('dep-new', 'usr-archive', 'offer-archive', 'rig1', 'GPU',
                            'ubuntu-cuda', 'new', 1, 2, 8192, 20, 'image',
                            'key-archive', 'idem-new', '{}', 'SIMULATED', ?, ?)
                        """,
                        (now + 100, now + 100),
                    )
            finally:
                connection.close()
            database.close()

    def test_customer_and_admin_contracts_have_no_retired_funding_surface(self) -> None:
        fixture = CommercialFixture()
        try:
            self.assertFalse(hasattr(fixture.service, "topup_test_credit"))
            self.assertFalse(hasattr(fixture.service, "admin_adjust_credit"))
            summary = fixture.service.billing_summary(fixture.customer_auth)
            self.assertNotIn("simulated", summary)
            self.assertNotIn("funding_mode", summary)
            self.assertNotIn("transactions", summary)
            self.assertEqual(summary["paid_balance_usd"], 50.0)
            self.assertEqual(summary["promotional_balance_usd"], 0.0)
            overview = fixture.service._admin_overview_from(
                fixture.infra.overview(), fixture.infra.operations_status()
            )
            customer = next(
                item for item in overview["customers"]
                if item["id"] == fixture.customer["id"]
            )
            self.assertEqual(customer["paid_balance_usd"], 50.0)
            self.assertEqual(customer["promotional_balance_usd"], 0.0)
            self.assertNotIn("balance_usd", customer)
            payloads = [
                summary,
                fixture.service.billing_options(),
                fixture.service.public_pricing(),
                overview,
            ]
            serialized = json.dumps(payloads).lower()
            for retired in (
                "simulated balance",
                "simulated credit",
                "simulated funding",
                "simulated payment",
                "simulated pricing",
                "test balance",
                "test credit",
                "demo wallet",
                "mock payment",
                "test funding mode",
            ):
                self.assertNotIn(retired, serialized)
        finally:
            fixture.close()


if __name__ == "__main__":
    unittest.main()
