from __future__ import annotations

import copy
import json
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from commercial.billing import BillingPlatform
from commercial.config import DEFAULTS
from commercial.promotions import (
    DEFAULT_INVITATION_MESSAGE_TEMPLATE,
    FOUNDING_BETA_CREDIT_UNITS,
    PromotionError,
    PromotionPlatform,
)
from commercial.security import token_hash
from commercial.service import ServiceError
from coresome.database import Database
from tests.test_commercial_platform import CommercialFixture, SSH_KEY


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"


class Phase6PromotionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                (time.time(), self.fixture.admin["id"]),
            )
        finally:
            connection.close()

    def tearDown(self) -> None:
        self.fixture.close()

    def _create_campaign(
        self,
        *,
        activate: bool = True,
        credit: str = "10.00",
        invitation_limit: int | None = None,
        redemption_limit: int | None = None,
        face_value_limit_usd: str | None = None,
        invitation_expires_days: int = 14,
        credit_expires_days: int = 30,
        message_template: str | None = None,
    ) -> dict:
        payload = {
            "name": "Selected early users",
            "notes": "Approved outreach cohort",
            "credit_amount_usd": credit,
            "invitation_expires_days": invitation_expires_days,
            "credit_expires_days": credit_expires_days,
            "invitation_limit": invitation_limit,
            "redemption_limit": redemption_limit,
            "face_value_limit_usd": face_value_limit_usd,
            "enabled": True,
        }
        if message_template is not None:
            payload["invitation_message_template"] = message_template
        campaign = self.fixture.service.admin_create_promotion_campaign(
            self.fixture.admin_auth,
            payload,
        )
        self.assertFalse(campaign["enabled"])
        if activate:
            campaign = self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                self._activation_payload(),
            )
        return campaign

    @staticmethod
    def _activation_payload() -> dict[str, object]:
        return {
            "enabled": True,
            "activation_scope": "RESTRICTED_BETA",
            "confirm_activation": True,
            "acknowledge_beta_limitations": True,
            "confirm_credential_hygiene": True,
        }

    def _accept_current_legal(self, user_id: str) -> None:
        requirements = self.fixture.service.legal.reacceptance_requirements(user_id)
        if not requirements["required"]:
            return
        versions = {
            item["slug"]: item["version"] for item in requirements["documents"]
        }
        self.fixture.service.legal.record_reacceptance(
            user_id,
            {
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": versions["terms"],
                "privacy_version": versions["privacy"],
            },
        )

    def test_campaigns_start_disabled_and_issue_one_time_fragment_links(self) -> None:
        campaign = self._create_campaign(activate=False)
        with self.assertRaises(ServiceError) as disabled:
            self.fixture.service.admin_issue_promotion_batch(
                self.fixture.admin_auth,
                {"campaign_id": campaign["id"], "label": "Too early", "count": 1},
            )
        self.assertEqual(disabled.exception.code, "CAMPAIGN_NOT_ACTIVE")
        with self.assertRaises(ServiceError) as no_confirm:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {"enabled": True},
            )
        self.assertEqual(
            no_confirm.exception.code,
            "CAMPAIGN_ACTIVATION_CONFIRMATION_REQUIRED",
        )
        campaign = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            self._activation_payload(),
        )
        self.assertTrue(campaign["enabled"])
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "LinkedIn launch",
                "count": 2,
                "note": "Personalized approved outreach",
            },
        )
        self.assertEqual(batch["count"], 2)
        self.assertEqual(len(batch["invitations"]), 2)
        codes = [item["invite_code"] for item in batch["invitations"]]
        self.assertEqual(len(set(codes)), 2)
        for item in batch["invitations"]:
            self.assertTrue(item["share_url"].startswith("https://100.119.169.43:8443/register#invite="))
            self.assertIn("invite=", item["share_url"])

        connection = self.fixture.service._connection()
        try:
            invitation_rows = connection.execute(
                "SELECT * FROM invitations WHERE campaign_id = ?",
                (campaign["id"],),
            ).fetchall()
            self.assertEqual(len(invitation_rows), 2)
            self.assertEqual(
                {row["code_hash"] for row in invitation_rows},
                {token_hash(code) for code in codes},
            )
            serialized = " ".join(str(tuple(row)) for row in invitation_rows)
            for code in codes:
                self.assertNotIn(code, serialized)

            revoked = self.fixture.service.admin_revoke_promotion_invitation(
                self.fixture.admin_auth, batch["invitations"][0]["invitation_id"]
            )
            self.assertEqual(revoked["status"], "REVOKED")
            actions = {
                row[0]
                for row in connection.execute(
                    "SELECT action FROM audit_events WHERE action LIKE 'admin.promotion_%'"
                ).fetchall()
            }
            self.assertTrue(
                {
                    "admin.promotion_campaign_created",
                    "admin.promotion_campaign_updated",
                    "admin.promotion_batch_created",
                    "admin.promotion_invitation_revoked",
                }.issubset(actions)
            )
        finally:
            connection.close()

        overview = self.fixture.service.admin_promotions_overview(
            self.fixture.admin_auth
        )
        summarized = next(
            item for item in overview["campaigns"] if item["id"] == campaign["id"]
        )
        self.assertEqual(summarized["invitations_total"], 2)
        self.assertEqual(summarized["invitations_revoked"], 1)
        self.assertEqual(summarized["invitations_unused"], 1)

    def test_campaign_invite_grants_isolated_credit_exactly_once(self) -> None:
        campaign = self._create_campaign()
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Named prospect",
                "emails": ["selected@example.test"],
            },
        )
        code = batch["invitations"][0]["invite_code"]
        accepted = self.fixture.service.register(
            {
                "email": "selected@example.test",
                "display_name": "Selected User",
                "password": "Selected-User-Password-42!",
                "confirm_password": "Selected-User-Password-42!",
                "invite_code": code,
                **self.fixture.legal_registration_fields(),
            }
        )
        self.assertTrue(accepted["accepted"])
        with self.assertRaises(ServiceError) as replay:
            self.fixture.service.register(
                {
                    "email": "other@example.test",
                    "display_name": "Other User",
                    "password": "Other-User-Password-42!",
                    "confirm_password": "Other-User-Password-42!",
                    "invite_code": code,
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(replay.exception.code, "INVITE_REQUIRED")

        connection = self.fixture.service._connection()
        try:
            user = connection.execute(
                "SELECT * FROM users WHERE email = 'selected@example.test'"
            ).fetchone()
            self.assertIsNotNone(user)
            grants = connection.execute(
                "SELECT * FROM promotional_credit_grants WHERE user_id = ?",
                (user["id"],),
            ).fetchall()
            self.assertEqual(len(grants), 1)
            self.assertEqual(int(grants[0]["initial_units"]), 1_000_000_000)
            ledger = connection.execute(
                "SELECT entry_type, amount_units FROM promotional_credit_ledger WHERE user_id = ?",
                (user["id"],),
            ).fetchall()
            self.assertEqual(
                [(row["entry_type"], int(row["amount_units"])) for row in ledger],
                [("GRANT", 1_000_000_000)],
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM real_credit_ledger WHERE user_id = ?",
                    (user["id"],),
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type = 'table' "
                    "AND name IN ('credit_accounts', 'billing_entries')"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

        auth = self.fixture._auth(
            "selected@example.test", "Selected-User-Password-42!"
        )
        summary = self.fixture.service.billing_summary(auth)
        self.assertNotIn("simulated", summary)
        self.assertNotIn("funding_mode", summary)
        self.assertEqual(summary["paid_balance_usd"], 0.0)
        self.assertEqual(summary["promotional_balance_usd"], 10.0)
        self.assertEqual(summary["real"]["promotional_balance_usd"], 10.0)
        self.assertEqual(summary["real"]["spendable_balance_usd"], 10.0)
        self.assertEqual(summary["real"]["balance_usd"], 0.0)

    def test_password_confirmation_mismatch_does_not_consume_invitation(self) -> None:
        campaign = self._create_campaign()
        invitation = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Password mismatch", "count": 1},
        )["invitations"][0]
        with self.assertRaises(ServiceError) as mismatch:
            self.fixture.service.register(
                {
                    "email": "mismatch@example.test",
                    "display_name": "Mismatch User",
                    "password": "Mismatch-User-Password-42!",
                    "confirm_password": "Different-User-Password-42!",
                    "invite_code": invitation["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(mismatch.exception.status, 400)
        self.assertEqual(mismatch.exception.code, "PASSWORD_MISMATCH")

        connection = self.fixture.service._connection()
        try:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM users WHERE email = 'mismatch@example.test'"
                ).fetchone()
            )
            stored_invitation = connection.execute(
                "SELECT used_at, used_by FROM invitations WHERE code_hash = ?",
                (invitation["invitation_id"],),
            ).fetchone()
            self.assertIsNone(stored_invitation["used_at"])
            self.assertIsNone(stored_invitation["used_by"])
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

        accepted = self.fixture.service.register(
            {
                "email": "mismatch@example.test",
                "display_name": "Mismatch User",
                "password": "Mismatch-User-Password-42!",
                "confirm_password": "Mismatch-User-Password-42!",
                "invite_code": invitation["invite_code"],
                **self.fixture.legal_registration_fields(),
            }
        )
        self.assertIn("Account activated", accepted["message"])

    def test_invited_registration_complete_journey_is_approved_credited_and_deployable(self) -> None:
        campaign = self._create_campaign(invitation_expires_days=30, credit_expires_days=30)
        invitation = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Complete journey",
                "count": 1,
            },
        )["invitations"][0]
        verification_token = "journey-verification-" + "x" * 32
        with mock.patch(
            "commercial.service.new_token", return_value=verification_token
        ):
            accepted = self.fixture.service.register(
                {
                    "email": "journey@example.test",
                    "display_name": "Journey User",
                    "password": "Journey-User-Password-42!",
                    "confirm_password": "Journey-User-Password-42!",
                    "invite_code": invitation["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertTrue(accepted["accepted"])
        self.assertNotIn("administrator must approve", accepted["message"])

        connection = self.fixture.service._connection()
        try:
            user = connection.execute(
                "SELECT id, status, email_verified, approved_at FROM users "
                "WHERE email = 'journey@example.test'"
            ).fetchone()
            self.assertEqual(user["status"], "APPROVED")
            self.assertEqual(int(user["email_verified"]), 0)
            self.assertIsNotNone(user["approved_at"])
            invitation_row = connection.execute(
                "SELECT used_by, used_at FROM invitations WHERE code_hash = ?",
                (invitation["invitation_id"],),
            ).fetchone()
            self.assertEqual(invitation_row["used_by"], user["id"])
            self.assertIsNotNone(invitation_row["used_at"])
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE user_id = ?",
                    (user["id"],),
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_ledger WHERE user_id = ?",
                    (user["id"],),
                ).fetchone()[0],
                1,
            )
            actions = {
                row["action"]
                for row in connection.execute(
                    "SELECT action FROM audit_events WHERE actor_user_id = ?",
                    (user["id"],),
                ).fetchall()
            }
            self.assertTrue(
                {"account.register", "account.approved", "promotion.granted"}
                <= actions
            )
        finally:
            connection.close()

        auth = self.fixture._auth(
            "journey@example.test", "Journey-User-Password-42!"
        )
        self.assertEqual(auth["user"]["status"], "APPROVED")
        self.assertFalse(auth["user"]["can_deploy"])
        self.assertEqual(
            self.fixture.service.billing_summary(auth)["promotional_balance_usd"],
            10.0,
        )
        offer = self.fixture.service.public_offers({"min_gpus": "3"})["offers"][0]
        key = self.fixture.service.add_ssh_key(
            auth, {"name": "journey-laptop", "public_key": SSH_KEY}
        )
        payload = {
            "name": "journey-instance",
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "storage_gb": 20,
            "ssh_key_id": key["id"],
        }
        quote = self.fixture.service.pricing_quote(
            offer["id"], "pytorch-cuda", gpu_count=1, storage_gb=20
        )
        payload.update(
            {
                "expected_pricing_version": quote["pricing_version"],
                "expected_policy_version": quote["policy_version"],
                "expected_hourly_usd": quote["totals"]["per_hour_usd"],
            }
        )
        with self.assertRaises(ServiceError) as unverified:
            self.fixture.service.deploy_instance(
                auth, payload, idempotency_key="journey-before-verification"
            )
        self.assertEqual(unverified.exception.code, "EMAIL_VERIFICATION_REQUIRED")

        self.fixture.service.verify_email({"token": verification_token})
        auth = self.fixture._auth(
            "journey@example.test", "Journey-User-Password-42!"
        )
        self.assertTrue(auth["user"]["can_deploy"])
        deployed = self.fixture.service.deploy_instance(
            auth, payload, idempotency_key="journey-ready-to-deploy"
        )
        self.assertEqual(deployed["status"], "PROVISIONING")

    def test_registration_failure_rolls_back_approval_redemption_and_grant(self) -> None:
        campaign = self._create_campaign()
        invitation = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Atomic rollback", "count": 1},
        )["invitations"][0]
        self.fixture.service.admin_update_promotion_controls(
            self.fixture.admin_auth,
            {
                "redemptions_enabled": False,
                "reason": "Atomicity test",
                "confirm_emergency_change": True,
            },
        )
        with self.assertRaises(ServiceError) as suspended:
            self.fixture.service.register(
                {
                    "email": "rollback@example.test",
                    "display_name": "Rollback User",
                    "password": "Rollback-User-Password-42!",
                    "confirm_password": "Rollback-User-Password-42!",
                    "invite_code": invitation["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(suspended.exception.code, "INVITATION_REDEMPTIONS_SUSPENDED")
        connection = self.fixture.service._connection()
        try:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM users WHERE email = 'rollback@example.test'"
                ).fetchone()
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM legal_acceptances WHERE user_id IN "
                    "(SELECT id FROM users WHERE email = 'rollback@example.test')"
                ).fetchone()[0],
                0,
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT used_at FROM invitations WHERE code_hash = ?",
                    (invitation["invitation_id"],),
                ).fetchone()["used_at"]
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

        self.fixture.service.admin_update_promotion_controls(
            self.fixture.admin_auth,
            {"redemptions_enabled": True, "reason": "Atomicity test complete"},
        )
        accepted = self.fixture.service.register(
            {
                "email": "rollback@example.test",
                "display_name": "Rollback User",
                "password": "Rollback-User-Password-42!",
                "confirm_password": "Rollback-User-Password-42!",
                "invite_code": invitation["invite_code"],
                **self.fixture.legal_registration_fields(),
            }
        )
        self.assertTrue(accepted["accepted"])

    def test_new_invited_registration_does_not_approve_historical_pending_account(self) -> None:
        historical = self.fixture.service.create_user_direct(
            email="historical@example.test",
            display_name="Historical Pending",
            password="Historical-Pending-42!",
            role="customer",
            status="PENDING",
            email_verified=True,
        )
        campaign = self._create_campaign()
        invitation = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "New account", "count": 1},
        )["invitations"][0]
        self.fixture.service.register(
            {
                "email": "newly-invited@example.test",
                "display_name": "Newly Invited",
                "password": "Newly-Invited-Password-42!",
                "confirm_password": "Newly-Invited-Password-42!",
                "invite_code": invitation["invite_code"],
                **self.fixture.legal_registration_fields(),
            }
        )
        connection = self.fixture.service._connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM users WHERE id = ?", (historical["id"],)
                ).fetchone()["status"],
                "PENDING",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM users WHERE email = 'newly-invited@example.test'"
                ).fetchone()["status"],
                "APPROVED",
            )
        finally:
            connection.close()

    def test_concurrent_registration_consumes_invitation_once(self) -> None:
        campaign = self._create_campaign()
        code = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Concurrent", "count": 1},
        )["invitations"][0]["invite_code"]
        outcomes: list[str] = []
        lock = threading.Lock()

        def register(index: int) -> None:
            try:
                self.fixture.service.register(
                    {
                        "email": f"concurrent-{index}@example.test",
                        "display_name": f"Concurrent {index}",
                        "password": "Concurrent-User-Password-42!",
                        "confirm_password": "Concurrent-User-Password-42!",
                        "invite_code": code,
                        **self.fixture.legal_registration_fields(),
                    }
                )
                result = "ok"
            except ServiceError as error:
                result = error.code
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=register, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["INVITE_REQUIRED", "ok"])
        connection = self.fixture.service._connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM users WHERE email LIKE 'concurrent-%@example.test'"
                ).fetchone()[0],
                1,
            )
            user = connection.execute(
                "SELECT id, status, email_verified, approved_at FROM users "
                "WHERE email LIKE 'concurrent-%@example.test'"
            ).fetchone()
            self.assertEqual(user["status"], "APPROVED")
            self.assertEqual(int(user["email_verified"]), 0)
            self.assertIsNotNone(user["approved_at"])
            invitation_row = connection.execute(
                "SELECT used_by FROM invitations WHERE code_hash = ?",
                (token_hash(code),),
            ).fetchone()
            self.assertEqual(invitation_row["used_by"], user["id"])
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM users WHERE email LIKE 'concurrent-%@example.test' "
                    "AND status = 'PENDING'"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_revoked_grant_can_be_reissued_without_erasing_audit_history(self) -> None:
        campaign = self._create_campaign()
        invitation = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Reissue", "count": 1},
        )["invitations"][0]
        first = {
            "email": "reissue-one@example.test",
            "display_name": "Reissue One",
            "password": "Reissue-User-Password-42!",
            "confirm_password": "Reissue-User-Password-42!",
            "invite_code": invitation["invite_code"],
            **self.fixture.legal_registration_fields(),
        }
        self.fixture.service.register(first)
        connection = self.fixture.service._connection()
        try:
            original = connection.execute(
                "SELECT g.id FROM promotional_credit_grants g "
                "JOIN users u ON u.id = g.user_id WHERE u.email = ?",
                (first["email"],),
            ).fetchone()
            original_grant_id = str(original["id"])
            revocation_time = time.time()
            with self.fixture.service.database.transaction(connection):
                revoked = self.fixture.service.promotions.revoke_grant(
                    connection,
                    original_grant_id,
                    actor="owner-reset",
                    reason="Owner-approved full invitation reset",
                    now=revocation_time,
                )
                replay = self.fixture.service.promotions.revoke_grant(
                    connection,
                    original_grant_id,
                    actor="owner-reset",
                    reason="Owner-approved full invitation reset",
                    now=revocation_time + 1,
                )
                reset = connection.execute(
                    "UPDATE invitations SET used_by = NULL, used_at = NULL "
                    "WHERE code_hash = ? AND used_by IS NOT NULL",
                    (invitation["invitation_id"],),
                )
                self.assertEqual(reset.rowcount, 1)
            self.assertTrue(revoked["revoked"])
            self.assertEqual(int(revoked["reversed_units"]), 1_000_000_000)
            self.assertTrue(replay["already_revoked"])
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_ledger "
                    "WHERE grant_id = ? AND entry_type = 'ADMIN_REVERSAL'",
                    (original_grant_id,),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

        second = {
            "email": "reissue-two@example.test",
            "display_name": "Reissue Two",
            "password": "Reissue-User-Password-42!",
            "confirm_password": "Reissue-User-Password-42!",
            "invite_code": invitation["invite_code"],
            **self.fixture.legal_registration_fields(),
        }
        self.fixture.service.register(second)
        connection = self.fixture.service._connection()
        try:
            grants = connection.execute(
                "SELECT g.id, g.revoked_at, g.user_id, g.created_at, "
                "COALESCE(SUM(l.amount_units), 0) AS balance "
                "FROM promotional_credit_grants g "
                "LEFT JOIN promotional_credit_ledger l ON l.grant_id = g.id "
                "WHERE g.invitation_hash = ? "
                "GROUP BY g.id, g.revoked_at, g.user_id, g.created_at "
                "ORDER BY g.created_at",
                (invitation["invitation_id"],),
            ).fetchall()
            self.assertEqual(len(grants), 2)
            self.assertEqual(grants[0]["id"], original_grant_id)
            self.assertIsNotNone(grants[0]["revoked_at"])
            self.assertEqual(int(grants[0]["balance"]), 0)
            self.assertIsNone(grants[1]["revoked_at"])
            self.assertEqual(int(grants[1]["balance"]), 1_000_000_000)
            invitation_row = connection.execute(
                "SELECT used_by, used_at FROM invitations WHERE code_hash = ?",
                (invitation["invitation_id"],),
            ).fetchone()
            self.assertEqual(invitation_row["used_by"], grants[1]["user_id"])
            self.assertIsNotNone(invitation_row["used_at"])
        finally:
            connection.close()

        history = self.fixture.service.admin_promotion_invitations(
            self.fixture.admin_auth, campaign["id"], limit=10
        )
        matching = [
            item
            for item in history["invitations"]
            if item["id"] == invitation["invitation_id"]
        ]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["redemption"]["grant_id"], grants[1]["id"])
        self.assertEqual(matching[0]["redemption"]["initial_credit_usd"], 10.0)

    def test_optional_limits_are_admin_controlled_and_database_enforced(self) -> None:
        campaign = self.fixture.service.admin_create_promotion_campaign(
            self.fixture.admin_auth,
            {
                "identifier": "founding-beta-test",
                "name": "Bounded campaign",
                "credit_amount_usd": "10.00",
                "invitation_expires_days": 30,
                "credit_expires_days": 30,
                "invitation_limit": 3,
                "redemption_limit": 2,
                "face_value_limit_usd": "20.00",
            },
        )
        self.assertEqual(campaign["id"], "founding-beta-test")
        self.assertEqual(campaign["invitation_limit"], 3)
        self.assertEqual(campaign["redemption_limit"], 2)
        self.assertEqual(campaign["face_value_limit_usd"], 20.0)
        self.assertNotIn("max_invitations", campaign)
        self.assertNotIn("max_redemptions", campaign)
        self.assertNotIn("max_face_value_usd", campaign)
        campaign = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            self._activation_payload(),
        )
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Bounded", "count": 3},
        )
        self.assertEqual(len(batch["invitations"]), 3)
        with self.assertRaises(ServiceError) as exhausted:
            self.fixture.service.admin_issue_promotion_batch(
                self.fixture.admin_auth,
                {"campaign_id": campaign["id"], "label": "Extra", "count": 1},
            )
        self.assertEqual(exhausted.exception.code, "CAMPAIGN_INVITATION_LIMIT")

        for index in range(2):
            self.fixture.service.register(
                {
                    "email": f"bounded-{index}@example.test",
                    "display_name": f"Bounded {index}",
                    "password": "Bounded-User-Password-42!",
                    "confirm_password": "Bounded-User-Password-42!",
                    "invite_code": batch["invitations"][index]["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        with self.assertRaises(ServiceError) as redemption_limit:
            self.fixture.service.register(
                {
                    "email": "bounded-third@example.test",
                    "display_name": "Bounded Third",
                    "password": "Bounded-User-Password-42!",
                    "confirm_password": "Bounded-User-Password-42!",
                    "invite_code": batch["invitations"][2]["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(
            redemption_limit.exception.code, "CAMPAIGN_REDEMPTION_LIMIT"
        )

        connection = self.fixture.service._connection()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at,
                        campaign_id, promo_credit_units, promo_valid_days
                    ) VALUES ('hash-extra', NULL, 'admin', 1, 9999999999,
                        ?, 1000000000, 30)
                    """,
                    (campaign["id"],),
                )
            third_user = self.fixture.service.create_user_direct(
                email="bounded-direct@example.test",
                display_name="Bounded Direct",
                password="Bounded-User-Password-42!",
                role="customer",
                status="APPROVED",
                email_verified=True,
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO promotional_credit_grants(
                        id, user_id, invitation_hash, campaign_id,
                        initial_units, expires_at, created_at
                    ) VALUES ('direct-over-limit', ?, ?, ?, 1000000000,
                        9999999999, 1)
                    """,
                    (
                        third_user["id"],
                        batch["invitations"][2]["invitation_id"],
                        campaign["id"],
                    ),
                )
        finally:
            connection.close()

        # Clearing optional limits permits later batches without touching any
        # historical invitation or promotional ledger row.
        self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {
                "invitation_limit": None,
                "redemption_limit": None,
                "face_value_limit_usd": None,
            },
        )
        more = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Expanded cohort", "count": 1},
        )
        self.assertEqual(more["count"], 1)

    def test_large_batch_generation_has_no_fixed_campaign_ceiling(self) -> None:
        campaign = self._create_campaign(
            invitation_expires_days=30,
            credit_expires_days=30,
        )
        self.assertIsNone(campaign["invitation_limit"])
        self.assertIsNone(campaign["redemption_limit"])
        self.assertIsNone(campaign["face_value_limit_usd"])
        first = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Founding Beta outreach",
                "count": 250,
                "invitation_expires_days": 21,
                "note": "Manual LinkedIn distribution",
            },
        )
        self.assertEqual(first["count"], 250)
        self.assertEqual(first["face_value_usd"], 2500.0)
        self.assertEqual(first["invitation_expires_days"], 21)
        self.assertEqual(len({item["invite_code"] for item in first["invitations"]}), 250)
        second = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "More outreach", "count": 5},
        )
        self.assertEqual(second["count"], 5)

        overview = self.fixture.service.admin_promotions_overview(self.fixture.admin_auth)
        item = next(c for c in overview["campaigns"] if c["id"] == campaign["id"])
        self.assertEqual(item["invitations_total"], 255)
        self.assertIsNone(item["invitations_remaining"])
        self.assertEqual(item["face_value_issued_usd"], 2550.0)
        self.assertFalse(overview["policy"]["fixed_campaign_limits"])

        connection = self.fixture.service._connection()
        try:
            raw_codes = [entry["invite_code"] for entry in first["invitations"]]
            serialized = json.dumps(
                [
                    dict(row)
                    for row in connection.execute(
                        "SELECT * FROM invitations WHERE campaign_id = ?",
                        (campaign["id"],),
                    ).fetchall()
                ]
            )
            audit_rows = json.dumps(
                [
                    dict(row)
                    for row in connection.execute(
                        "SELECT * FROM audit_events WHERE action = 'admin.promotion_batch_created'"
                    ).fetchall()
                ]
            )
            for code in raw_codes:
                self.assertNotIn(code, serialized)
                self.assertNotIn(code, audit_rows)
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotion_batches WHERE campaign_id = ?",
                    (campaign["id"],),
                ).fetchone()[0],
                2,
            )
        finally:
            connection.close()

    def test_concurrent_invitation_issue_and_redemption_obey_database_ceiling(self) -> None:
        campaign = self._create_campaign(
            activate=True,
            invitation_limit=1,
            redemption_limit=1,
            face_value_limit_usd="10.00",
        )
        outcomes: list[str] = []
        lock = threading.Lock()

        def issue(index: int) -> None:
            try:
                self.fixture.service.admin_issue_promotion_batch(
                    self.fixture.admin_auth,
                    {"campaign_id": campaign["id"], "label": f"Race {index}", "count": 1},
                )
                result = "ok"
            except ServiceError as error:
                result = error.code
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=issue, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["CAMPAIGN_INVITATION_LIMIT", "ok"])

        second = self._create_campaign(
            activate=True,
            invitation_limit=2,
            redemption_limit=1,
            face_value_limit_usd="10.00",
        )
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": second["id"], "label": "Redemption race", "count": 2},
        )
        users = [
            self.fixture.service.create_user_direct(
                email=f"redemption-race-{index}@example.test",
                display_name=f"Redemption Race {index}",
                password="Redemption-Race-Password-42!",
                role="customer",
                status="APPROVED",
                email_verified=True,
            )
            for index in range(2)
        ]
        outcomes = []

        def redeem(index: int) -> None:
            database = Database(self.fixture.config["database"], MIGRATIONS)
            connection = database.connect()
            try:
                with database.transaction(connection):
                    connection.execute(
                        """
                        INSERT INTO promotional_credit_grants(
                            id, user_id, invitation_hash, campaign_id,
                            initial_units, expires_at, created_at
                        ) VALUES (?, ?, ?, ?, 1000000000, 9999999999, 1)
                        """,
                        (
                            f"race-grant-{index}",
                            users[index]["id"],
                            batch["invitations"][index]["invitation_id"],
                            second["id"],
                        ),
                    )
                result = "ok"
            except sqlite3.IntegrityError:
                result = "limit"
            finally:
                connection.close()
                database.close()
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=redeem, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["limit", "ok"])
        connection = self.fixture.service._connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (second["id"],),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_activation_requires_owner_mfa_and_records_restricted_scope(self) -> None:
        campaign = self._create_campaign(activate=False)
        with self.assertRaises(ServiceError) as scope:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {
                    "enabled": True,
                    "confirm_activation": True,
                    "acknowledge_beta_limitations": True,
                    "confirm_credential_hygiene": True,
                },
            )
        self.assertEqual(scope.exception.code, "RESTRICTED_BETA_SCOPE_REQUIRED")
        with self.assertRaises(ServiceError) as limitations:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {
                    **self._activation_payload(),
                    "acknowledge_beta_limitations": False,
                },
            )
        self.assertEqual(
            limitations.exception.code,
            "BETA_LIMITATIONS_ACKNOWLEDGEMENT_REQUIRED",
        )
        with self.assertRaises(ServiceError) as credential:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {
                    **self._activation_payload(),
                    "confirm_credential_hygiene": False,
                },
            )
        self.assertEqual(
            credential.exception.code,
            "CREDENTIAL_HYGIENE_CONFIRMATION_REQUIRED",
        )

        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE users SET mfa_enrolled_at = NULL WHERE id = ?",
                (self.fixture.admin["id"],),
            )
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as mfa:
            self.fixture.service.admin_promotions_overview(self.fixture.admin_auth)
        self.assertEqual(mfa.exception.code, "ADMIN_MFA_REQUIRED")
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                (time.time(), self.fixture.admin["id"]),
            )
        finally:
            connection.close()

        activated = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            self._activation_payload(),
        )
        self.assertTrue(activated["enabled"])
        acknowledgement = activated["last_activation_acknowledgement"]
        self.assertEqual(acknowledgement["scope"], "RESTRICTED_BETA")
        self.assertEqual(
            acknowledgement["independent_security_audit_status"],
            "SCHEDULED_NOT_COMPLETED",
        )
        self.assertFalse(acknowledgement["unrestricted_public_launch_ready"])

        overview = self.fixture.service.admin_promotions_overview(self.fixture.admin_auth)
        self.assertEqual(
            overview["readiness"]["independent_security_audit"]["status"],
            "SCHEDULED_NOT_COMPLETED",
        )
        self.assertFalse(overview["readiness"]["unrestricted_public_launch_ready"])
        self.assertFalse(
            overview["readiness"]["sanitization_sensitive_workloads_allowed"]
        )
        connection = self.fixture.service._connection()
        try:
            stored = connection.execute(
                "SELECT * FROM beta_activation_acknowledgements WHERE campaign_id = ?",
                (campaign["id"],),
            ).fetchall()
            self.assertEqual(len(stored), 1)
            detail = json.loads(stored[0]["acknowledgements_json"])
            self.assertTrue(detail["credential_hygiene_owner_attested"])
            self.assertTrue(detail["sanitization_sensitive_workloads_prohibited"])
        finally:
            connection.close()

    def test_promotional_credit_is_fixed_at_ten_dollars(self) -> None:
        with self.assertRaises(ServiceError) as changed:
            self.fixture.service.admin_create_promotion_campaign(
                self.fixture.admin_auth,
                {
                    "name": "Wrong amount",
                    "credit_amount_usd": "9.99",
                },
            )
        self.assertEqual(changed.exception.code, "PROMOTION_CREDIT_FIXED")
        connection = self.fixture.service._connection()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO promotion_campaigns(
                        id, name, credit_units, created_by, created_at, updated_at
                    ) VALUES ('wrong-db', 'Wrong DB', ?, ?, 1, 1)
                    """,
                    (FOUNDING_BETA_CREDIT_UNITS - 1, self.fixture.admin["id"]),
                )
        finally:
            connection.close()

    def test_existing_verified_account_redemption_preserves_paid_balance(self) -> None:
        campaign = self._create_campaign()
        self._accept_current_legal(self.fixture.customer["id"])
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Existing accounts", "count": 2},
        )
        first_code = batch["invitations"][0]["invite_code"]
        redeemed = self.fixture.service.redeem_promotion_invitation(
            self.fixture.customer_auth,
            {"invite_code": first_code},
        )
        self.assertTrue(redeemed["redeemed"])
        self.assertEqual(redeemed["credit_exact_usd"], "10.00000000")
        self.assertEqual(redeemed["credit_usd"], 10.0)
        with self.assertRaises(ServiceError) as replay:
            self.fixture.service.redeem_promotion_invitation(
                self.fixture.customer_auth,
                {"invite_code": first_code},
            )
        self.assertEqual(replay.exception.code, "INVITATION_UNAVAILABLE")
        with self.assertRaises(ServiceError) as farming:
            self.fixture.service.redeem_promotion_invitation(
                self.fixture.customer_auth,
                {"invite_code": batch["invitations"][1]["invite_code"]},
            )
        self.assertEqual(
            farming.exception.code,
            "FOUNDING_BETA_GRANT_ALREADY_REDEEMED",
        )
        summary = self.fixture.service.billing_summary(self.fixture.customer_auth)
        self.assertEqual(summary["promotional_balance_usd"], 10.0)
        self.assertEqual(summary["real"]["balance_usd"], 50.0)
        grants = summary["real"]["promotional_grants"]
        self.assertEqual(grants[0]["status"], "ACTIVE")
        self.assertEqual(grants[0]["remaining_credit_usd"], 10.0)

        connection = self.fixture.service._connection()
        try:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM payment_orders").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM invoice_records").fetchone()[0],
                0,
            )
            second = connection.execute(
                "SELECT used_at FROM invitations WHERE code_hash = ?",
                (batch["invitations"][1]["invitation_id"],),
            ).fetchone()
            self.assertIsNone(second["used_at"])
        finally:
            connection.close()

    def test_email_binding_expiry_and_revocation_fail_closed(self) -> None:
        campaign = self._create_campaign()
        bound = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Bound recipient",
                "emails": ["bound@example.test"],
                "note": "Partner outreach",
            },
        )["invitations"][0]["invite_code"]
        with self.assertRaises(ServiceError):
            self.fixture.service.register(
                {
                    "email": "wrong@example.test",
                    "display_name": "Wrong Recipient",
                    "password": "Wrong-Recipient-Password-42!",
                    "confirm_password": "Wrong-Recipient-Password-42!",
                    "invite_code": bound,
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.fixture.service.register(
            {
                "email": "bound@example.test",
                "display_name": "Bound Recipient",
                "password": "Bound-Recipient-Password-42!",
                "confirm_password": "Bound-Recipient-Password-42!",
                "invite_code": bound,
                **self.fixture.legal_registration_fields(),
            }
        )

        revoked = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Revoked", "count": 1},
        )["invitations"][0]
        self.fixture.service.admin_revoke_promotion_invitation(
            self.fixture.admin_auth, revoked["invitation_id"]
        )
        with self.assertRaises(ServiceError) as revoked_error:
            self.fixture.service.register(
                {
                    "email": "revoked@example.test",
                    "display_name": "Revoked Recipient",
                    "password": "Revoked-Recipient-Password-42!",
                    "confirm_password": "Revoked-Recipient-Password-42!",
                    "invite_code": revoked["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(revoked_error.exception.code, "INVITE_REQUIRED")

        expired = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Expired", "count": 1},
        )["invitations"][0]
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE invitations SET expires_at = ? WHERE code_hash = ?",
                (time.time() - 10, expired["invitation_id"]),
            )
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as expired_error:
            self.fixture.service.register(
                {
                    "email": "expired@example.test",
                    "display_name": "Expired Recipient",
                    "password": "Expired-Recipient-Password-42!",
                    "confirm_password": "Expired-Recipient-Password-42!",
                    "invite_code": expired["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(expired_error.exception.code, "INVITE_REQUIRED")

    def test_unverified_account_cannot_redeem_until_verified(self) -> None:
        campaign = self._create_campaign()
        code = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Verification", "count": 1},
        )["invitations"][0]
        user = self.fixture.service.create_user_direct(
            email="unverified@example.test",
            display_name="Unverified",
            password="Unverified-Password-42!",
            role="customer",
            status="PENDING",
            email_verified=False,
        )
        auth = self.fixture._auth("unverified@example.test", "Unverified-Password-42!")
        with self.assertRaises(ServiceError) as unverified:
            self.fixture.service.redeem_promotion_invitation(
                auth, {"invite_code": code["invite_code"]}
            )
        self.assertEqual(unverified.exception.code, "EMAIL_VERIFICATION_REQUIRED")
        connection = self.fixture.service._connection()
        try:
            self.assertIsNone(
                connection.execute(
                    "SELECT used_at FROM invitations WHERE code_hash = ?",
                    (code["invitation_id"],),
                ).fetchone()["used_at"]
            )
            connection.execute(
                "UPDATE users SET email_verified = 1 WHERE id = ?", (user["id"],)
            )
        finally:
            connection.close()
        self._accept_current_legal(user["id"])
        auth = self.fixture._auth("unverified@example.test", "Unverified-Password-42!")
        redeemed = self.fixture.service.redeem_promotion_invitation(
            auth, {"invite_code": code["invite_code"]}
        )
        self.assertTrue(redeemed["granted"])

    def test_concurrent_existing_account_redemption_is_exactly_once(self) -> None:
        campaign = self._create_campaign()
        code = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Concurrent account", "count": 1},
        )["invitations"][0]["invite_code"]
        first = self.fixture.service.create_user_direct(
            email="account-race-one@example.test",
            display_name="Account Race One",
            password="Account-Race-One-Password-42!",
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        second = self.fixture.service.create_user_direct(
            email="account-race-two@example.test",
            display_name="Account Race Two",
            password="Account-Race-Two-Password-42!",
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        auths = [
            self.fixture._auth("account-race-one@example.test", "Account-Race-One-Password-42!"),
            self.fixture._auth("account-race-two@example.test", "Account-Race-Two-Password-42!"),
        ]
        for user in (first, second):
            self._accept_current_legal(user["id"])
        barrier = threading.Barrier(2)
        outcomes: list[str] = []
        lock = threading.Lock()

        def redeem(index: int) -> None:
            barrier.wait(timeout=10)
            try:
                self.fixture.service.redeem_promotion_invitation(
                    auths[index], {"invite_code": code}
                )
                result = "ok"
            except ServiceError as error:
                result = error.code
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=redeem, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["INVITATION_UNAVAILABLE", "ok"])
        connection = self.fixture.service._connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE invitation_hash = ?",
                    (token_hash(code),),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_emergency_controls_suspend_redemption_and_beta_provisioning(self) -> None:
        campaign = self._create_campaign()
        self._accept_current_legal(self.fixture.customer["id"])
        codes = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Emergency", "count": 2},
        )["invitations"]
        with self.assertRaises(ServiceError) as confirm:
            self.fixture.service.admin_update_promotion_controls(
                self.fixture.admin_auth,
                {"redemptions_enabled": False, "reason": "Review"},
            )
        self.assertEqual(
            confirm.exception.code,
            "EMERGENCY_CONTROL_CONFIRMATION_REQUIRED",
        )
        suspended = self.fixture.service.admin_update_promotion_controls(
            self.fixture.admin_auth,
            {
                "redemptions_enabled": False,
                "reason": "Abuse review",
                "confirm_emergency_change": True,
            },
        )
        self.assertFalse(suspended["redemptions_enabled"])
        with self.assertRaises(ServiceError) as redemption_paused:
            self.fixture.service.register(
                {
                    "email": "paused@example.test",
                    "display_name": "Paused Redemption",
                    "password": "Paused-Redemption-Password-42!",
                    "confirm_password": "Paused-Redemption-Password-42!",
                    "invite_code": codes[0]["invite_code"],
                    **self.fixture.legal_registration_fields(),
                }
            )
        self.assertEqual(
            redemption_paused.exception.code,
            "INVITATION_REDEMPTIONS_SUSPENDED",
        )
        self.fixture.service.admin_update_promotion_controls(
            self.fixture.admin_auth,
            {"redemptions_enabled": True, "reason": "Review complete"},
        )
        self.fixture.service.redeem_promotion_invitation(
            self.fixture.customer_auth, {"invite_code": codes[0]["invite_code"]}
        )
        self.fixture.service.admin_update_promotion_controls(
            self.fixture.admin_auth,
            {
                "beta_provisioning_enabled": False,
                "reason": "Emergency capacity review",
                "confirm_emergency_change": True,
            },
        )
        with self.assertRaises(ServiceError) as provisioning_paused:
            self.fixture.service.deploy_instance(
                self.fixture.customer_auth,
                {},
                idempotency_key="emergency-control-test",
            )
        self.assertEqual(
            provisioning_paused.exception.code,
            "BETA_PROVISIONING_SUSPENDED",
        )

    def test_invitation_message_template_is_reusable_and_not_rendered_in_storage(self) -> None:
        campaign = self._create_campaign()
        self.assertEqual(
            campaign["invitation_message_template"],
            DEFAULT_INVITATION_MESSAGE_TEMPLATE,
        )
        self.assertTrue(DEFAULT_INVITATION_MESSAGE_TEMPLATE.startswith("Hi!\n\nI'm Paul"))
        self.assertIn("- 11 × NVIDIA RTX 5080\n- 5 × NVIDIA RTX 4090\n- 4 × NVIDIA RTX 4080", DEFAULT_INVITATION_MESSAGE_TEMPLATE)
        self.assertIn("70 GPUs by mid-February 2027", DEFAULT_INVITATION_MESSAGE_TEMPLATE)
        self.assertIn("Here's your personal invitation: [Invitation Link]", DEFAULT_INVITATION_MESSAGE_TEMPLATE)
        self.assertTrue(DEFAULT_INVITATION_MESSAGE_TEMPLATE.endswith("Paul-Ioan Someșan\nFounder, Coresome\nhttps://coresome.eu"))
        custom = (
            "Hello from Coresome!\n\n"
            "Your personal invitation: [Invitation Link]\n\n"
            "This is a $10 Founding Beta grant."
        )
        updated = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {"invitation_message_template": custom},
        )
        self.assertEqual(updated["invitation_message_template"], custom)
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Templated", "count": 2},
        )
        self.assertEqual(batch["invitation_message_template"], custom)
        links = [item["share_url"] for item in batch["invitations"]]
        self.assertEqual(len(set(links)), 2)
        self.assertTrue(all("[Invitation Link]" in batch["invitation_message_template"] for _ in links))
        connection = self.fixture.service._connection()
        try:
            stored_campaign = connection.execute(
                "SELECT invitation_message_template FROM promotion_campaigns WHERE id = ?",
                (campaign["id"],),
            ).fetchone()[0]
            self.assertEqual(stored_campaign, custom)
            serialized_controls = json.dumps(
                [
                    dict(row)
                    for row in connection.execute(
                        "SELECT * FROM promotion_batches WHERE campaign_id = ?",
                        (campaign["id"],),
                    ).fetchall()
                ]
            )
            for item in batch["invitations"]:
                self.assertNotIn(item["invite_code"], stored_campaign)
                self.assertNotIn(item["invite_code"], serialized_controls)
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as raw_token:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {
                    "invitation_message_template": custom + "\n" + links[0],
                },
            )
        self.assertEqual(raw_token.exception.code, "RAW_INVITATION_TOKEN_FORBIDDEN")
        with self.assertRaises(ServiceError) as placeholder:
            self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {"invitation_message_template": "No link placeholder"},
            )
        self.assertEqual(
            placeholder.exception.code,
            "INVITATION_LINK_PLACEHOLDER_REQUIRED",
        )
        reset = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {"invitation_message_template": DEFAULT_INVITATION_MESSAGE_TEMPLATE},
        )
        self.assertEqual(
            reset["invitation_message_template"],
            DEFAULT_INVITATION_MESSAGE_TEMPLATE,
        )

    def test_migration_removes_fixed_limits_preserves_history_and_seeds_message(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            migrations = Path(directory) / "migrations"
            work = Path(directory) / "work"
            migrations.mkdir()
            work.mkdir()
            for migration in sorted(MIGRATIONS.glob("*.sql")):
                if migration.name < "049_founding_beta_invitations.sql":
                    shutil.copy2(migration, migrations / migration.name)
            database = Database(work / "historical.db", migrations)
            database.migrate()
            connection = database.connect()
            try:
                connection.execute(
                    "INSERT INTO users(id,email,display_name,password_hash,role,status,email_verified,created_at,updated_at) "
                    "VALUES ('admin','admin@example.test','Admin','unused','admin','APPROVED',1,1,1)"
                )
                connection.execute(
                    """
                    INSERT INTO promotion_campaigns(
                        id,name,notes,enabled,credit_units,invitation_expires_days,
                        credit_expires_days,max_invitations,max_redemptions,
                        max_face_value_units,created_by,created_at,updated_at
                    ) VALUES ('founding-beta-001','Old name','',1,1000000000,30,30,
                              20,20,20000000000,'admin',1,1)
                    """
                )
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash,email,created_by,created_at,expires_at,
                        campaign_id,batch_id,promo_credit_units,promo_valid_days,note
                    ) VALUES ('historical-hash',NULL,'admin',1,9999999999,
                              'founding-beta-001','historical-batch',1000000000,30,'Historical')
                    """
                )
                connection.execute(
                    """
                    INSERT INTO promotional_credit_grants(
                        id,user_id,invitation_hash,campaign_id,initial_units,
                        expires_at,created_at
                    ) VALUES ('historical-grant','historical-user','historical-hash',
                              'founding-beta-001',1000000000,9999999999,1)
                    """
                )
                connection.execute(
                    "UPDATE promotion_campaigns SET enabled = 0 WHERE id = 'founding-beta-001'"
                )
                connection.execute(
                    """
                    INSERT INTO promotional_credit_ledger(
                        id,grant_id,user_id,entry_type,amount_units,
                        balance_after_units,idempotency_key,description,
                        created_by,created_at
                    ) VALUES ('historical-ledger','historical-grant','historical-user',
                              'GRANT',1000000000,1000000000,'historical-key',
                              'Historical grant','test',1)
                    """
                )
            finally:
                connection.close()
                database.close()

            shutil.copy2(
                MIGRATIONS / "049_founding_beta_invitations.sql",
                migrations / "049_founding_beta_invitations.sql",
            )
            upgraded = Database(work / "historical.db", migrations)
            self.assertEqual(
                upgraded.migrate(), ["049_founding_beta_invitations"]
            )
            connection = upgraded.connect()
            try:
                campaign = connection.execute(
                    "SELECT * FROM promotion_campaigns WHERE id = 'founding-beta-001'"
                ).fetchone()
                self.assertEqual(campaign["name"], "Coresome Founding Beta")
                self.assertEqual(
                    campaign["invitation_message_template"],
                    DEFAULT_INVITATION_MESSAGE_TEMPLATE,
                )
                self.assertIsNone(campaign["invitation_limit"])
                self.assertIsNone(campaign["redemption_limit"])
                self.assertIsNone(campaign["face_value_limit_units"])
                self.assertEqual(int(campaign["max_invitations"]), 20)
                self.assertEqual(int(campaign["max_redemptions"]), 20)
                self.assertEqual(
                    int(campaign["max_face_value_units"]), 20_000_000_000
                )
                self.assertEqual(
                    tuple(connection.execute(
                        "SELECT used_at, revoked_at, note FROM invitations WHERE code_hash = 'historical-hash'"
                    ).fetchone()),
                    (None, None, "Historical"),
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT initial_units FROM promotional_credit_grants WHERE id = 'historical-grant'"
                    ).fetchone()[0],
                    1_000_000_000,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT amount_units FROM promotional_credit_ledger WHERE id = 'historical-ledger'"
                    ).fetchone()[0],
                    1_000_000_000,
                )
                old_triggers = connection.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type = 'trigger' AND name IN "
                    "('promotion_campaign_limits_immutable','promotion_campaign_invitation_limit','promotion_campaign_redemption_limit')"
                ).fetchone()[0]
                self.assertEqual(old_triggers, 0)
            finally:
                connection.close()
                upgraded.close()

    def test_campaign_history_filters_and_analytics_separate_promotions_from_revenue(self) -> None:
        campaign = self._create_campaign()
        self._accept_current_legal(self.fixture.customer["id"])
        first = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Partner outreach",
                "emails": ["analytics@example.test"],
                "note": "Founding Beta partner",
            },
        )["invitations"][0]
        second = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Existing customer",
                "count": 1,
                "note": "Existing account",
            },
        )["invitations"][0]
        third = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Revoked", "count": 1},
        )["invitations"][0]
        fourth = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Expired", "count": 1},
        )["invitations"][0]
        self.fixture.service.register(
            {
                "email": "analytics@example.test",
                "display_name": "Analytics User",
                "password": "Analytics-User-Password-42!",
                "confirm_password": "Analytics-User-Password-42!",
                "invite_code": first["invite_code"],
                **self.fixture.legal_registration_fields(),
            }
        )
        self.fixture.service.redeem_promotion_invitation(
            self.fixture.customer_auth, {"invite_code": second["invite_code"]}
        )
        self.fixture.service.admin_revoke_promotion_invitation(
            self.fixture.admin_auth, third["invitation_id"]
        )
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                "UPDATE invitations SET expires_at = ? WHERE code_hash = ?",
                (time.time() - 10, fourth["invitation_id"]),
            )
            self.fixture.service.billing.ledger.append(
                connection,
                user_id=self.fixture.customer["id"],
                entry_type="CREDIT_PURCHASE",
                amount_units=1_000_000_000,
                idempotency_key="analytics-invited-purchase",
                description="Provider-confirmed invited-customer purchase",
                now=time.time(),
            )
        finally:
            connection.close()

        overview = self.fixture.service.admin_promotions_overview(self.fixture.admin_auth)
        item = next(c for c in overview["campaigns"] if c["id"] == campaign["id"])
        self.assertEqual(item["invitations_total"], 4)
        self.assertEqual(item["invitations_unused"], 0)
        self.assertEqual(item["invitations_redeemed"], 2)
        self.assertEqual(item["invitations_revoked"], 1)
        self.assertEqual(item["invitations_expired"], 1)
        self.assertEqual(item["redemption_rate"], 0.5)
        self.assertEqual(item["face_value_issued_usd"], 40.0)
        self.assertEqual(item["outstanding_promotional_exposure_usd"], 20.0)
        self.assertEqual(item["initial_credit_usd"], 20.0)
        self.assertEqual(item["remaining_credit_usd"], 20.0)
        self.assertEqual(item["consumed_credit_usd"], 0.0)
        self.assertEqual(item["paying_customers_acquired"], 1)
        self.assertEqual(item["real_revenue_usd"], 10.0)
        self.assertEqual(overview["totals"]["real_revenue_usd"], 10.0)

        revoked = self.fixture.service.admin_promotion_invitations(
            self.fixture.admin_auth, campaign["id"], status="REVOKED"
        )
        self.assertEqual(revoked["total_matching"], 1)
        self.assertEqual(revoked["invitations"][0]["status"], "REVOKED")
        searched = self.fixture.service.admin_promotion_invitations(
            self.fixture.admin_auth,
            campaign["id"],
            search="customer-a@coresome.test",
        )
        self.assertEqual(searched["total_matching"], 1)
        redemption = searched["invitations"][0]["redemption"]
        self.assertEqual(redemption["initial_credit_usd"], 10.0)
        self.assertEqual(redemption["remaining_credit_usd"], 10.0)
        self.assertEqual(searched["total_for_campaign"], 4)

    def test_usage_consumes_expiring_promotional_credit_before_paid_credit(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        try:
            database = Database(Path(temporary.name) / "billing.db", MIGRATIONS)
            database.migrate()
            now = time.time()
            config = copy.deepcopy(DEFAULTS)
            config.update(
                {
                    "database": database.path,
                    "migrations_dir": MIGRATIONS,
                    "public_origin": "https://coresome.eu",
                }
            )
            billing = BillingPlatform(database, config, clock=lambda: now)
            connection = database.connect()
            try:
                with database.transaction(connection):
                    connection.execute(
                        """
                        INSERT INTO users(id, email, display_name, password_hash, role,
                            status, email_verified, created_at, updated_at)
                        VALUES ('usr-usage', 'usage@example.test', 'Usage', 'unused',
                            'customer', 'APPROVED', 1, ?, ?)
                        """,
                        (now, now),
                    )
                    campaign = billing.promotions.create_campaign(
                        connection,
                        "admin-test",
                        {
                            "name": "Usage priority",
                            "credit_amount_usd": "10.00",
                            "invitation_expires_days": 14,
                            "credit_expires_days": 60,
                            "enabled": True,
                        },
                        now=now,
                    )
                    code = "cor_" + "a" * 32
                    connection.execute(
                        """
                        INSERT INTO invitations(code_hash, email, created_by, created_at,
                            expires_at, campaign_id, promo_credit_units, promo_valid_days)
                        VALUES (?, NULL, 'usr-usage', ?, ?, ?, ?, ?)
                        """,
                        (
                            token_hash(code),
                            now,
                            now + 86_400,
                            campaign["id"],
                            1_000_000_000,
                            60,
                        ),
                    )
                    invitation = connection.execute(
                        "SELECT * FROM invitations WHERE code_hash = ?",
                        (token_hash(code),),
                    ).fetchone()
                    billing.promotions.redeem_invitation(
                        connection, invitation, user_id="usr-usage", now=now
                    )
                    billing.ledger.append(
                        connection,
                        user_id="usr-usage",
                        entry_type="CREDIT_PURCHASE",
                        amount_units=500_000_000,
                        idempotency_key="paid-credit-test",
                        description="Paid credit fixture",
                        now=now,
                    )
                    connection.execute(
                        """
                        INSERT INTO ssh_keys(id, user_id, name, public_key,
                            fingerprint, created_at)
                        VALUES ('key', 'usr-usage', 'test', 'ssh-ed25519 fixture',
                            'SHA256:fixture', ?)
                        """,
                        (now,),
                    )
                    connection.execute(
                        """
                        INSERT INTO offers(public_id, host_id, model, created_at, updated_at)
                        VALUES ('offer', 'rig1', 'GPU', ?, ?)
                        """,
                        (now, now),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployments(id, user_id, offer_public_id, host_id, model,
                            template_id, name, gpu_count, vcpus, memory_mb, storage_gb,
                            image, ssh_key_id, infra_idempotency_key, pricing_json,
                            created_at, updated_at, funding_mode)
                        VALUES ('dep-usage', 'usr-usage', 'offer', 'rig1', 'GPU',
                            'ubuntu-cuda', 'usage-test', 1, 2, 8192, 20, 'image', 'key',
                            'idem-usage', '{}', ?, ?, 'REAL')
                        """,
                        (now, now),
                    )
                    connection.execute(
                        """
                        INSERT INTO usage_snapshots(usage_interval_id, deployment_id,
                            user_id, started_at, billable_seconds, gpu_seconds, gpu_count,
                            gpu_models_json, vcpus, memory_mb, disk_gb, cost_usd,
                            updated_at)
                        VALUES ('usage-1', 'dep-usage', 'usr-usage', ?, 0, 0, 1,
                            '[]', 2, 8192, 20, 0, ?)
                        """,
                        (now, now),
                    )
                    deployment = {
                        "id": "dep-usage",
                        "user_id": "usr-usage",
                        "name": "usage-test",
                        "funding_mode": "REAL",
                    }
                    billing.record_real_usage(
                        connection,
                        deployment,
                        snapshot_id="usage-1",
                        charge_kind="COMPUTE_RUNNING",
                        cost_usd="12.00",
                        now=now,
                    )
            finally:
                connection.close()

            connection = database.connect()
            try:
                self.assertEqual(billing.promotional_balance_units(connection, "usr-usage"), 0)
                self.assertEqual(billing.real_balance_units(connection, "usr-usage"), 300_000_000)
                promo_entries = connection.execute(
                    "SELECT entry_type, amount_units FROM promotional_credit_ledger "
                    "WHERE user_id = 'usr-usage' ORDER BY created_at, id"
                ).fetchall()
                self.assertEqual(
                    sorted((row["entry_type"], int(row["amount_units"])) for row in promo_entries),
                    [("GRANT", 1_000_000_000), ("PROMO_USAGE", -1_000_000_000)],
                )
                paid_usage = connection.execute(
                    "SELECT amount_units FROM real_credit_ledger WHERE entry_type = 'GPU_USAGE'"
                ).fetchone()
                self.assertEqual(int(paid_usage[0]), -200_000_000)
                with database.transaction(connection):
                    billing.record_real_usage(
                        connection,
                        deployment,
                        snapshot_id="usage-1",
                        charge_kind="COMPUTE_RUNNING",
                        cost_usd="7.00",
                        now=now,
                    )
                self.assertEqual(billing.promotional_balance_units(connection, "usr-usage"), 300_000_000)
                self.assertEqual(billing.real_balance_units(connection, "usr-usage"), 500_000_000)
                # Repeating the same target has no further ledger effect.
                with database.transaction(connection):
                    billing.record_real_usage(
                        connection,
                        deployment,
                        snapshot_id="usage-1",
                        charge_kind="COMPUTE_RUNNING",
                        cost_usd="7.00",
                        now=now,
                    )
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM promotional_credit_ledger WHERE user_id = 'usr-usage'"
                    ).fetchone()[0],
                    3,
                )
                # A provisional usage charge can be reconciled down to zero
                # when termination removes the account for part of a gap.
                with database.transaction(connection):
                    billing.record_real_usage(
                        connection,
                        deployment,
                        snapshot_id="usage-1",
                        charge_kind="COMPUTE_RUNNING",
                        cost_usd="0.00",
                        now=now,
                    )
                self.assertEqual(
                    billing.promotional_balance_units(connection, "usr-usage"),
                    1_000_000_000,
                )
                self.assertEqual(
                    billing.real_balance_units(connection, "usr-usage"),
                    500_000_000,
                )
                meter = connection.execute(
                    "SELECT charged_units, last_cost_units FROM real_usage_meter WHERE usage_interval_id = 'usage-1'"
                ).fetchone()
                self.assertEqual((int(meter[0]), int(meter[1])), (0, 0))
            finally:
                connection.close()
            database.close()
        finally:
            temporary.cleanup()

    def test_expiry_and_retired_funding_endpoint_are_unavailable(self) -> None:
        campaign = self._create_campaign(credit="10.00")
        code = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Expiry", "count": 1},
        )["invitations"][0]["invite_code"]
        self.fixture.service.register(
            {
                "email": "expiry@example.test",
                "display_name": "Expiry User",
                "password": "Expiry-User-Password-42!",
                "confirm_password": "Expiry-User-Password-42!",
                "invite_code": code,
                **self.fixture.legal_registration_fields(),
            }
        )
        self.assertFalse(hasattr(self.fixture.service, "topup_test_credit"))
        self.assertFalse(hasattr(self.fixture.service, "admin_adjust_credit"))

        connection = self.fixture.service._connection()
        try:
            grant = connection.execute(
                "SELECT g.* FROM promotional_credit_grants g "
                "JOIN users u ON u.id = g.user_id WHERE u.email = 'expiry@example.test'"
            ).fetchone()
            future = float(grant["expires_at"]) + 1
            expired = self.fixture.service.promotions.expire_due(now=future)
            self.assertEqual(expired["expired_grants"], 1)
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_ledger "
                    "WHERE grant_id = ? AND entry_type = 'PROMO_EXPIRY'",
                    (grant["id"],),
                ).fetchone()[0],
                1,
            )
            replay = self.fixture.service.promotions.expire_due(now=future)
            self.assertEqual(replay["expired_grants"], 0)
            self.assertEqual(
                self.fixture.service.promotions.active_balance_units(
                    connection, grant["user_id"], now=future
                ),
                0,
            )
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
