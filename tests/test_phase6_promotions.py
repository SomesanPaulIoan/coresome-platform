from __future__ import annotations

import copy
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from commercial.billing import BillingPlatform
from commercial.config import DEFAULTS
from commercial.promotions import PromotionError, PromotionPlatform
from commercial.security import token_hash
from commercial.service import ServiceError
from coresome.database import Database
from tests.test_commercial_platform import CommercialFixture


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
        max_invitations: int = 200,
        max_redemptions: int = 200,
        max_face_value_usd: str | None = None,
    ) -> dict:
        payload = {
            "name": "Selected early users",
            "notes": "Approved outreach cohort",
            "credit_amount_usd": credit,
            "invitation_expires_days": 14,
            "credit_expires_days": 60,
            "max_invitations": max_invitations,
            "max_redemptions": max_redemptions,
            "enabled": True,
        }
        if max_face_value_usd is not None:
            payload["max_face_value_usd"] = max_face_value_usd
        campaign = self.fixture.service.admin_create_promotion_campaign(
            self.fixture.admin_auth,
            payload,
        )
        self.assertFalse(campaign["enabled"])
        if activate:
            campaign = self.fixture.service.admin_update_promotion_campaign(
                self.fixture.admin_auth,
                campaign["id"],
                {"enabled": True, "confirm_activation": True},
            )
        return campaign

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
            {"enabled": True, "confirm_activation": True},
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
        finally:
            connection.close()

    def test_campaign_identifier_and_database_limits(self) -> None:
        campaign = self.fixture.service.admin_create_promotion_campaign(
            self.fixture.admin_auth,
            {
                "identifier": "founding-beta-test",
                "name": "Bounded campaign",
                "credit_amount_usd": "10.00",
                "invitation_expires_days": 30,
                "credit_expires_days": 30,
                "max_invitations": 3,
                "max_redemptions": 2,
                "max_face_value_usd": "20.00",
            },
        )
        self.assertEqual(campaign["id"], "founding-beta-test")
        self.assertEqual(campaign["max_invitations"], 3)
        self.assertEqual(campaign["max_redemptions"], 2)
        self.assertEqual(campaign["max_face_value_usd"], 20.0)
        campaign = self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {"enabled": True, "confirm_activation": True},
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
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE promotion_campaigns SET max_redemptions = 3 WHERE id = ?",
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

        self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {"enabled": False},
        )
        with self.assertRaises(sqlite3.IntegrityError):
            connection = self.fixture.service._connection()
            try:
                with self.fixture.service.database.transaction(connection):
                    connection.execute(
                        """
                        INSERT INTO promotional_credit_grants(
                            id, user_id, invitation_hash, campaign_id,
                            initial_units, expires_at, created_at
                        ) VALUES ('direct-disabled', ?, ?, ?, 1000000000,
                            9999999999, 1)
                        """,
                        (
                            self.fixture.other["id"],
                            "unused-disabled-hash",
                            campaign["id"],
                        ),
                    )
            finally:
                connection.close()

    def test_concurrent_invitation_issue_and_redemption_obey_database_ceiling(self) -> None:
        campaign = self._create_campaign(
            activate=True,
            max_invitations=1,
            max_redemptions=1,
            max_face_value_usd="10.00",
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
            max_invitations=2,
            max_redemptions=1,
            max_face_value_usd="10.00",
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
