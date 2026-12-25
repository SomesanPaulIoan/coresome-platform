from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.test_commercial_platform import CommercialFixture


ROOT = Path(__file__).resolve().parents[1]


class Phase14SupplyChainTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()

    def tearDown(self) -> None:
        self.fixture.close()

    def test_only_evidence_backed_phase5s_templates_become_commercial(self) -> None:
        connection = self.fixture.service._connection()
        try:
            active = connection.execute(
                """
                SELECT * FROM templates
                WHERE active = 1
                ORDER BY id
                """
            ).fetchall()
            self.assertEqual(len(active), 12)
            self.assertTrue(
                all(int(row["commercial_supply_chain_qualified"]) == 1 for row in active)
            )
            self.assertTrue(all(row["catalog_tier"] == "production" for row in active))
            self.assertTrue(
                all(
                    row["image"].endswith("@" + row["registry_digest"])
                    for row in active
                )
            )
            evidence = json.loads(active[0]["commercial_evidence_json"])
            self.assertEqual(evidence["policy"], "phase5-commercial-supply-chain-v1")
            self.assertTrue(evidence["publication_all_pipeline_passed"])
            self.assertEqual(evidence["requalification_cases_passed"], 57)
            self.assertEqual(evidence["live_local_image_mismatches"], 0)

            inactive = connection.execute(
                "SELECT * FROM templates WHERE id = 'comfyui'"
            ).fetchone()
            self.assertEqual(inactive["commercial_supply_chain_qualified"], 0)

            rules = connection.execute(
                """
                SELECT qualification_state, signature_required, sbom_required
                FROM template_qualifications
                WHERE active = 1 AND template_id IN (
                    SELECT id FROM templates
                    WHERE active = 1 AND commercial_supply_chain_qualified = 1
                )
                """
            ).fetchall()
            self.assertEqual(len(rules), 55)
            self.assertTrue(
                all(
                    row["qualification_state"] == "production-qualified"
                    and int(row["signature_required"]) == 1
                    and int(row["sbom_required"]) == 1
                    for row in rules
                )
            )
        finally:
            connection.close()

    def test_service_reports_commercial_supply_chain_without_opening_launch(self) -> None:
        response = self.fixture.service.public_templates()
        by_id = {item["id"]: item for item in response["templates"]}
        self.assertEqual(by_id["ubuntu-cuda"]["qualification"], "production-qualified")
        self.assertTrue(
            by_id["ubuntu-cuda"]["commercial_supply_chain_qualified"]
        )
        self.assertFalse(by_id["comfyui"]["commercial_supply_chain_qualified"])

        overview = self.fixture.service.admin_overview(self.fixture.admin_auth)
        admin_templates = {item["id"]: item for item in overview["templates"]}
        self.assertTrue(
            admin_templates["ubuntu-cuda"]["commercial_supply_chain_qualified"]
        )
        self.assertEqual(
            admin_templates["ubuntu-cuda"]["qualification"],
            "production-qualified",
        )

    def test_sqlite_and_postgres_migrations_require_evidence_and_digest_match(self) -> None:
        sqlite_sql = (
            ROOT / "commercial/migrations/045_phase14_commercial_supply_chain.sql"
        ).read_text(encoding="utf-8")
        postgres_sql = (
            ROOT
            / "commercial/migrations/postgres/022_phase14_commercial_supply_chain.sql"
        ).read_text(encoding="utf-8")
        for sql in (sqlite_sql, postgres_sql):
            self.assertIn("commercial_supply_chain_qualified", sql)
            self.assertIn("qualification_state = 'production-qualified'", sql)
            self.assertIn("signature_required = 1", sql)
            self.assertIn("sbom_required = 1", sql)
            self.assertIn("registry_digest", sql)

    def test_sqlite_and_postgres_campaign_limit_migrations_are_paired(self) -> None:
        sqlite_sql = (
            ROOT / "commercial/migrations/046_phase14_promotion_campaign_limits.sql"
        ).read_text(encoding="utf-8")
        postgres_sql = (
            ROOT
            / "commercial/migrations/postgres/023_phase14_promotion_campaign_limits.sql"
        ).read_text(encoding="utf-8")
        for sql in (sqlite_sql, postgres_sql):
            self.assertIn("max_invitations", sql)
            self.assertIn("max_redemptions", sql)
            self.assertIn("max_face_value_units", sql)
            self.assertIn("promotion_campaign_limits_immutable", sql)
            self.assertIn("promotion_campaign_invitation_limit", sql)
            self.assertIn("promotion_campaign_redemption_limit", sql)

    def test_founding_beta_migration_removes_fixed_limits_and_adds_controls(self) -> None:
        sqlite_sql = (
            ROOT / "commercial/migrations/049_founding_beta_invitations.sql"
        ).read_text(encoding="utf-8")
        postgres_sql = (
            ROOT / "commercial/migrations/postgres/026_founding_beta_invitations.sql"
        ).read_text(encoding="utf-8")
        for sql in (sqlite_sql, postgres_sql):
            self.assertIn("DROP TRIGGER", sql)
            self.assertIn("invitation_limit", sql)
            self.assertIn("redemption_limit", sql)
            self.assertIn("face_value_limit_units", sql)
            self.assertIn("promotion_batches", sql)
            self.assertIn("promotion_access_controls", sql)
            self.assertIn("beta_activation_acknowledgements", sql)
            self.assertIn("invitation_message_template", sql)
            self.assertIn("[Invitation Link]", sql)
            self.assertIn("SCHEDULED_NOT_COMPLETED", sql)
            self.assertIn("unrestricted_public_launch_ready", sql)
        self.assertIn("DROP TRIGGER IF EXISTS promotion_campaign_invitation_limit", sqlite_sql)
        self.assertIn("DROP TRIGGER promotion_campaign_invitation_limit", postgres_sql)


if __name__ == "__main__":
    unittest.main()
