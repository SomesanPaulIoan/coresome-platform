from __future__ import annotations

import copy
import hashlib
import hmac
import json
import smtplib
import sqlite3
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

from commercial.config import DEFAULTS
from commercial.founder_notifications import (
    CATEGORY_DEFINITIONS,
    DEFAULT_DIGEST_TIME,
    DEFAULT_DIGEST_TIMEZONE,
    FounderNotificationError,
    FounderNotificationService,
    default_founder_settings,
)
from commercial.email_delivery import TransactionalEmailService
from commercial.security import token_hash
from commercial.service import ServiceError
from coresome.alerting import SMTPConfig
from tests.test_commercial_platform import CommercialFixture, MODEL, SSH_KEY
from tests.test_phase7_1_billing_notifications import (
    BillingPhase71Fixture,
    CaptureTransport,
)


EMAIL_CONFIG = {
    **copy.deepcopy(DEFAULTS["email_delivery"]),
    "enabled": True,
    "public_base_url": "https://coresome.eu",
    "suppress_test_recipient_domains": False,
}
ALERTS_SMTP = SMTPConfig(
    host="smtp.example.test",
    port=465,
    from_address="alerts@coresome.eu",
    security="ssl",
)


def attach_capture_email(service, transport: CaptureTransport) -> None:
    service.transactional_email.config["enabled"] = True
    service.transactional_email.config["suppress_test_recipient_domains"] = False
    service.transactional_email._transport_override = transport
    service.transactional_email.identities._smtp_override = ALERTS_SMTP


def configure_founder_recipient(
    founder: FounderNotificationService,
    database,
    *,
    recipient: str = "founder@example.test",
    **overrides,
) -> dict:
    connection = database.connect()
    try:
        with database.transaction(connection):
            return founder.update_settings(
                connection,
                {"recipient_email": recipient, **overrides},
                actor_id="test-admin",
                now=founder._now(),
            )
    finally:
        connection.close()


class FounderNotificationTests(unittest.TestCase):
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
        self.transport = CaptureTransport()
        attach_capture_email(self.fixture.service, self.transport)
        self.founder = self.fixture.service.founder_notifications
        configure_founder_recipient(
            self.founder,
            self.fixture.service.database,
            digest_enabled=False,
        )

    def tearDown(self) -> None:
        self.fixture.close()

    def _create_campaign(self) -> dict:
        campaign = self.fixture.service.admin_create_promotion_campaign(
            self.fixture.admin_auth,
            {
                "identifier": "founder-alerts-campaign",
                "name": "Coresome Founding Beta",
                "credit_amount_usd": "10.00",
                "invitation_expires_days": 30,
                "credit_expires_days": 30,
            },
        )
        return self.fixture.service.admin_update_promotion_campaign(
            self.fixture.admin_auth,
            campaign["id"],
            {
                "enabled": True,
                "activation_scope": "RESTRICTED_BETA",
                "confirm_activation": True,
                "acknowledge_beta_limitations": True,
                "confirm_credential_hygiene": True,
            },
        )

    def _founder_events(self) -> list[dict]:
        connection = self.fixture.service._connection()
        try:
            rows = connection.execute(
                "SELECT * FROM founder_notification_events ORDER BY occurred_at, id"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def test_defaults_match_owner_configuration(self) -> None:
        defaults = default_founder_settings()
        self.assertEqual(defaults["recipient_email"], "paul.somesan02@gmail.com")
        self.assertTrue(defaults["enabled"])
        self.assertTrue(defaults["digest_enabled"])
        self.assertEqual(defaults["digest_time"], DEFAULT_DIGEST_TIME)
        self.assertEqual(defaults["digest_timezone"], DEFAULT_DIGEST_TIMEZONE)
        for category in (
            "customer_registration",
            "invitation_redemption",
            "first_instance_ready",
            "real_payment",
            "refunds",
            "disputes",
            "invoice_issuance_failure",
            "invoice_pdf_failure",
            "invoice_email_failure",
            "instance_launch",
            "instance_termination",
        ):
            self.assertTrue(defaults["categories"][category]["enabled"], category)
        self.assertFalse(defaults["categories"]["instance_failure"]["enabled"])
        self.assertFalse(defaults["categories"]["credit_exhausted"]["enabled"])
        self.assertEqual(
            set(CATEGORY_DEFINITIONS),
            set(defaults["categories"]),
        )

    def test_registration_and_redemption_events_are_safe_and_emailed_once(self) -> None:
        campaign = self._create_campaign()
        batch = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {
                "campaign_id": campaign["id"],
                "label": "Founder alert cohort",
                "emails": ["new.founder@example.test"],
                "note": "Manual LinkedIn partner note",
            },
        )
        raw_code = batch["invitations"][0]["invite_code"]
        self.fixture.service.register(
            {
                "email": "new.founder@example.test",
                "display_name": "New Founder",
                "password": "New-Founder-Password-42!",
                "confirm_password": "New-Founder-Password-42!",
                "invite_code": raw_code,
                **self.fixture.legal_registration_fields(),
            }
        )
        events = self._founder_events()
        self.assertEqual(
            {item["event_type"] for item in events},
            {"customer.registration", "invitation.redemption"},
        )
        serialized = json.dumps(events)
        self.assertNotIn(raw_code, serialized)
        self.assertNotIn("New-Founder-Password-42!", serialized)
        registration = json.loads(
            next(
                item["payload_json"]
                for item in events
                if item["event_type"] == "customer.registration"
            )
        )
        redemption = json.loads(
            next(
                item["payload_json"]
                for item in events
                if item["event_type"] == "invitation.redemption"
            )
        )
        self.assertEqual(registration["campaign"]["internal_note"], "Manual LinkedIn partner note")
        self.assertEqual(registration["promotional_credit_usd"], "$10.00")
        self.assertGreaterEqual(registration["total_registered_customers"], 1)
        self.assertEqual(registration["total_redeemed_invitations"], 1)
        self.assertEqual(redemption["promotional_credit_usd"], "10.00000000")
        self.assertTrue(all(item["recipient_email"] == "founder@example.test" for item in events))
        overview = self.fixture.service.admin_founder_notifications(
            self.fixture.admin_auth
        )
        self.assertIn("founding_beta", overview)
        self.assertIn(
            "invitation_to_registration_conversion_percent",
            overview["founding_beta"],
        )
        self.assertTrue(
            all(item.get("html") for item in overview["templates"])
        )

        self.founder.prepare_due(now=time.time())
        sent = self.fixture.service.transactional_email.process_due(limit=20)
        self.assertGreaterEqual(sent["account_sent"], 2)
        self.founder.sync_delivery_statuses(now=time.time())
        founder_messages = [
            message
            for message in self.transport.messages
            if str(message["To"]) == "founder@example.test"
        ]
        self.assertEqual(len(founder_messages), 2)
        for message in founder_messages:
            self.assertEqual(
                str(message["From"]),
                "Coresome Founder Notifications <alerts@coresome.eu>",
            )
            plain = message.get_body(preferencelist=("plain",)).get_content()
            html = message.get_body(preferencelist=("html",)).get_content()
            self.assertIn("Open administration", plain)
            self.assertIn("/admin?tab=notifications", plain)
            self.assertIn("Coresome", html)
            self.assertNotIn(raw_code, plain + html)
            self.assertNotIn("New-Founder-Password-42!", plain + html)
        self.assertTrue(all(item["status"] == "SENT" for item in self._founder_events()))

    def test_settings_reject_digest_only_for_critical_categories(self) -> None:
        with self.assertRaises(ServiceError) as critical:
            self.fixture.service.admin_update_founder_notifications(
                self.fixture.admin_auth,
                {
                    "categories": {
                        "real_payment": {
                            "enabled": True,
                            "delivery_mode": "digest",
                        }
                    }
                },
            )
        self.assertEqual(
            critical.exception.code,
            "CRITICAL_NOTIFICATION_REQUIRES_IMMEDIATE",
        )
        updated = self.fixture.service.admin_update_founder_notifications(
            self.fixture.admin_auth,
            {
                "enabled": True,
                "recipient_email": "owner.notifications@example.test",
                "digest_enabled": True,
                "digest_time": "08:30",
                "digest_timezone": "Europe/Bucharest",
                "categories": {
                    "customer_registration": {
                        "enabled": True,
                        "delivery_mode": "digest",
                    }
                },
            },
        )
        self.assertEqual(
            updated["settings"]["recipient_email"],
            "owner.notifications@example.test",
        )
        self.assertEqual(
            updated["settings"]["categories"]["customer_registration"]["delivery_mode"],
            "digest",
        )
        connection = self.fixture.service._connection()
        try:
            row = connection.execute(
                "SELECT action FROM audit_events WHERE action = 'admin.founder_notification_settings_updated'"
            ).fetchone()
            self.assertIsNotNone(row)
        finally:
            connection.close()

    def test_digest_only_event_waits_and_one_daily_digest_is_created(self) -> None:
        configure_founder_recipient(
            self.founder,
            self.fixture.service.database,
            digest_enabled=True,
            digest_time="09:00",
            digest_timezone="Europe/Bucharest",
            categories={
                "customer_registration": {
                    "enabled": True,
                    "delivery_mode": "digest",
                }
            },
        )
        fixed = datetime(2026, 12, 25, 7, 5, tzinfo=timezone.utc).timestamp()
        registration_time = fixed - 12 * 3600
        self.fixture.service._now = lambda: registration_time
        self.founder.clock = lambda: registration_time
        self.founder.email.clock = lambda: registration_time
        campaign = self._create_campaign()
        code = self.fixture.service.admin_issue_promotion_batch(
            self.fixture.admin_auth,
            {"campaign_id": campaign["id"], "label": "Digest", "count": 1},
        )["invitations"][0]["invite_code"]
        self.fixture.service.register(
            {
                "email": "digest.user@example.test",
                "display_name": "Digest User",
                "password": "Digest-User-Password-42!",
                "confirm_password": "Digest-User-Password-42!",
                "invite_code": code,
                **self.fixture.legal_registration_fields(),
            }
        )
        events = self._founder_events()
        registration = next(item for item in events if item["event_type"] == "customer.registration")
        self.assertEqual(registration["status"], "DIGEST_PENDING")
        self.assertIsNone(registration["outbox_id"])

        self.fixture.service._now = lambda: fixed
        self.founder.clock = lambda: fixed
        self.founder.email.clock = lambda: fixed
        self.founder.prepare_due(now=fixed)
        self.founder.prepare_due(now=fixed + 60)
        events = self._founder_events()
        digests = [item for item in events if item["event_type"] == "daily.digest"]
        self.assertEqual(len(digests), 1)
        self.assertEqual(
            digests[0]["event_key"],
            "founder.digest:Europe/Bucharest:2026-12-25",
        )
        registration = next(item for item in events if item["event_type"] == "customer.registration")
        self.assertEqual(registration["status"], "DIGESTED")
        self.assertEqual(registration["digest_event_id"], digests[0]["id"])

    def _deploy(self, *, key: str, name: str = "Founder GPU test") -> dict:
        offer = self.fixture.service.public_offers()["offers"][0]
        added_key = self.fixture.service.add_ssh_key(
            self.fixture.customer_auth,
            {"name": f"key-{key}", "public_key": SSH_KEY},
        )
        payload = {
            "name": name,
            "offer_id": offer["id"],
            "template_id": "pytorch-cuda",
            "gpu_count": 1,
            "storage_gb": 20,
            "ssh_key_id": added_key["id"],
            "env": {},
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
        return self.fixture.service.deploy_instance(
            self.fixture.customer_auth,
            payload,
            idempotency_key=f"founder-deploy-{key}",
        )

    def test_instance_launch_is_first_then_subsequent_and_termination_is_not_duplicated(self) -> None:
        deployment = self._deploy(key="one")
        deployment_id = str(deployment["id"])
        connection = self.fixture.service._connection()
        try:
            infra_id = str(
                connection.execute(
                    "SELECT infra_instance_id FROM deployments WHERE id = ?",
                    (deployment_id,),
                ).fetchone()[0]
            )
        finally:
            connection.close()
        self.fixture.infra.make_ready(infra_id)
        self.fixture.service.list_instances(self.fixture.customer_auth)
        self.fixture.service.list_instances(self.fixture.customer_auth)
        ready = [
            item
            for item in self._founder_events()
            if item["event_type"] == "instance.ready"
        ]
        self.assertEqual(len(ready), 1)
        self.assertEqual(ready[0]["category"], "first_instance_ready")
        payload = json.loads(ready[0]["payload_json"])
        self.assertEqual(payload["instance"]["gpu_count"], 1)
        self.assertIn("hourly_usd", payload["instance"])
        self.assertGreater(payload["fleet"]["total"], 0)
        self.assertNotIn("100.106", ready[0]["payload_json"])
        self.assertNotIn("private-key", ready[0]["payload_json"])

        self.fixture.service.stop_instance(
            self.fixture.customer_auth, deployment_id
        )
        self.fixture.infra.instances[infra_id]["status"] = "STOPPED"
        self.fixture.service.list_instances(self.fixture.customer_auth)
        self.fixture.service.start_instance(
            self.fixture.customer_auth, deployment_id
        )
        self.fixture.infra.instances[infra_id]["status"] = "READY"
        self.fixture.infra.instances[infra_id]["ready_at"] = "2026-12-25T12:00:00Z"
        self.fixture.service.list_instances(self.fixture.customer_auth)
        self.fixture.service.list_instances(self.fixture.customer_auth)
        ready = [
            item
            for item in self._founder_events()
            if item["event_type"] == "instance.ready"
        ]
        self.assertEqual(len(ready), 2)
        self.assertEqual(ready[1]["category"], "instance_launch")

        self.fixture.service.terminate_instance(
            self.fixture.customer_auth,
            deployment_id,
            acknowledge_data_loss=True,
        )
        self.fixture.infra.instances[infra_id]["status"] = "TERMINATED"
        self.fixture.infra.instances[infra_id]["terminated_at"] = "2026-12-25T13:00:00Z"
        connection = self.fixture.service._connection()
        try:
            connection.execute(
                """
                INSERT OR REPLACE INTO usage_snapshots(
                    usage_interval_id, deployment_id, user_id, started_at,
                    stopped_at, billable_seconds, gpu_seconds, gpu_count,
                    gpu_models_json, vcpus, memory_mb, disk_gb, cost_usd,
                    billed, updated_at, charge_kind, resource_rate_snapshot_json
                ) VALUES ('founder-termination-usage', ?, ?, ?, ?, 3600, 3600, 1,
                          ?, 2, 8192, 20, 1.25, 1, ?, 'COMPUTE_RUNNING', '{}')
                """,
                (
                    deployment_id,
                    self.fixture.customer["id"],
                    time.time() - 3600,
                    time.time(),
                    json.dumps([MODEL]),
                    time.time(),
                ),
            )
        finally:
            connection.close()
        self.fixture.service.list_instances(self.fixture.customer_auth)
        self.fixture.service.list_instances(self.fixture.customer_auth)
        terminated = [
            item
            for item in self._founder_events()
            if item["event_type"] == "instance.terminated"
        ]
        self.assertEqual(len(terminated), 1)
        terminated_payload = json.loads(terminated[0]["payload_json"])
        self.assertEqual(terminated_payload["billed_usd"], "$1.25")
        self.assertGreater(terminated_payload["runtime_seconds"], 0)
        self.assertIn("template_id", terminated_payload["instance"])

    def test_remote_relay_is_idempotent_and_uses_existing_monitor_path(self) -> None:
        # Remove the local alerts SMTP override so production-style relay is used.
        self.fixture.service.transactional_email.identities._smtp_override = None
        self.fixture.service.transactional_email.identities.identity_dir = Path(
            self.fixture.temp.name
        ) / "missing-identities"
        submitted: list[dict] = []
        delivered: set[str] = set()

        def submit(messages: list[dict]) -> dict:
            for item in messages:
                if not any(existing["id"] == item["id"] for existing in submitted):
                    submitted.append(item)
                    delivered.add(item["id"])
            return {"accepted": len(messages)}

        def status(ids: list[str]) -> list[dict]:
            return [
                {
                    "id": item_id,
                    "status": "delivered" if item_id in delivered else "pending",
                    "attempts": 1,
                    "delivered_at": time.time(),
                    "message_id": f"<{item_id}@coresome.eu>",
                }
                for item_id in ids
            ]

        self.founder.configure_remote_relay(submit=submit, status=status)
        event = self.founder.queue_test(
            category="customer_registration",
            actor_id=self.fixture.admin["id"],
        )
        self.assertEqual(event["status"], "PENDING_CREDENTIALS")
        first = self.founder.prepare_due(now=time.time())
        second = self.founder.prepare_due(now=time.time() + 1)
        self.assertEqual(first["relayed"], 1)
        self.assertEqual(second["relayed"], 0)
        self.assertEqual(len(submitted), 1)
        self.assertTrue(submitted[0]["text_body"].startswith("Coresome founder notification"))
        self.assertIn("TEST MESSAGE:", submitted[0]["text_body"])
        self.assertEqual(submitted[0]["recipient_email"], "founder@example.test")
        self.founder.sync_delivery_statuses()
        current = next(item for item in self._founder_events() if item["id"] == event["id"])
        self.assertEqual(current["status"], "SENT")

    def test_credit_exhaustion_notification_is_configurable_and_separate_from_real_revenue(self) -> None:
        configure_founder_recipient(
            self.founder,
            self.fixture.service.database,
            digest_enabled=False,
            categories={
                "credit_exhausted": {
                    "enabled": True,
                    "delivery_mode": "immediate",
                }
            },
        )
        self.fixture.service.billing.balance_notifications.founder_notifications = (
            self.founder
        )
        exhausted_user = self.fixture.service.create_user_direct(
            email="exhausted-founder@example.test",
            display_name="Exhausted Founder",
            password="Exhausted-Founder-Password-42!",
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        inserted = self.fixture.service.billing.balance_notifications.record_exhaustion(
            exhausted_user["id"],
            stopped_resource="Founder exhaustion test instance",
            retained_storage_gb=20,
        )
        self.assertTrue(inserted)
        event = next(
            item
            for item in self._founder_events()
            if item["event_type"] == "credit.exhausted"
        )
        payload = json.loads(event["payload_json"])
        self.assertEqual(payload["retained_storage_gb"], 20)
        self.assertEqual(payload["available_usd"], "$0.00")
        self.assertEqual(event["status"], "QUEUED")


class FounderPaymentNotificationTests(BillingPhase71Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.config["email_delivery"] = {
            **self.config["email_delivery"],
            **EMAIL_CONFIG,
        }
        self.transport = CaptureTransport()
        self.email = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=ALERTS_SMTP,
            transport=self.transport,
            clock=lambda: self.now,
        )
        self.founder = FounderNotificationService(
            self.database, self.email, self.config, clock=lambda: self.now
        )
        self.billing.founder_notifications = self.founder
        configure_founder_recipient(
            self.founder,
            self.database,
            digest_enabled=False,
        )

    def _order(self, idempotency_key: str) -> dict:
        return self.billing.create_payment_order(
            "usr-1",
            {
                "credit_amount_usd": "5.00",
                "billing_profile": {
                    "account_type": "INDIVIDUAL",
                    "full_name": "Paul Somesan",
                    "billing_email": "buyer@example.test",
                    "country_code": "RO",
                    "region": "Bistrița-Năsăud",
                    "city": "Bistrița",
                    "postal_code": "420000",
                    "address_line1": "Str. Test nr. 1",
                    "address_line2": "",
                },
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": "phase7-test-terms",
                "privacy_version": "phase7-test-privacy",
            },
            idempotency_key=idempotency_key,
        )

    def _webhook(self, order: dict) -> None:
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        body = json.dumps(
            {"event": "ORDER_COMPLETED", "order_id": provider["id"]},
            separators=(",", ":"),
        ).encode()
        timestamp = str(int(time.time() * 1000))
        signature = hmac.new(
            self.revolut.config.webhook_secret.encode(),
            b"v1." + timestamp.encode() + b"." + body,
            hashlib.sha256,
        ).hexdigest()
        self.billing.handle_webhook(
            body,
            {
                "Revolut-Signature": f"v1={signature}",
                "Revolut-Request-Timestamp": timestamp,
            },
        )

    def _events(self) -> list[dict]:
        connection = self.database.connect()
        try:
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM founder_notification_events ORDER BY occurred_at, id"
                ).fetchall()
            ]
        finally:
            connection.close()

    def test_customer_return_never_notifies_and_verified_webhook_notifies_once(self) -> None:
        order = self._order("return-before-webhook")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        completed = self.billing.reconcile_order(
            order["id"], actor="customer_return"
        )
        self.assertEqual(completed["status"], "COMPLETED")
        self.assertEqual(self._events(), [])

        self._webhook(order)
        self._webhook(order)
        events = self._events()
        self.assertEqual([item["event_type"] for item in events], ["payment.completed"])
        payload = json.loads(events[0]["payload_json"])
        self.assertTrue(payload["first_purchase"])
        self.assertEqual(payload["billing_country"], "RO")
        self.assertEqual(payload["credits_purchased_usd"], "$5.00")
        self.assertEqual(payload["payment_currency"], "RON")
        self.assertIn("RON per USD", payload["exchange_rate"])
        self.assertEqual(payload["payment_reference"], order["merchant_reference"])
        self.assertEqual(payload["paid_credit_balance_usd"], "$5.00")
        self.assertIn(payload["invoice_status"], {"PENDING_FISCAL_REVIEW", "QUEUED"})
        self.assertEqual(
            events[0]["subject"],
            "[Coresome] New paying customer — $5.00",
        )

    def test_subsequent_payment_uses_returning_subject_and_cumulative_spending(self) -> None:
        first = self._order("payment-one")
        self._webhook(first)
        self.now += 60
        second = self._order("payment-two")
        self._webhook(second)
        events = self._events()
        self.assertEqual(len(events), 2)
        latest = json.loads(events[1]["payload_json"])
        self.assertFalse(latest["first_purchase"])
        self.assertEqual(
            events[1]["subject"],
            "[Coresome] New payment received — $5.00",
        )
        self.assertTrue(latest["cumulative_spending"].endswith("RON"))

    def test_refunds_disputes_and_invoice_failures_are_separate_events(self) -> None:
        order = self._order("payment-failures")
        self._webhook(order)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO payment_refunds(
                        id, payment_order_id, provider_refund_id, amount_minor,
                        currency, status, idempotency_key, reason, created_at, updated_at
                    ) VALUES ('refund-founder', ?, 'provider-refund-1', 100, 'RON',
                              'COMPLETED', 'refund-founder-key', 'Goodwill refund', ?, ?)
                    """,
                    (order["id"], self.now, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO payment_disputes(
                        id, payment_order_id, provider_dispute_id, amount_minor,
                        currency, status, reason, created_at, updated_at
                    ) VALUES ('dispute-founder', ?, 'provider-dispute-1', 100, 'RON',
                              'lost', 'Provider chargeback', ?, ?)
                    """,
                    (order["id"], self.now, self.now),
                )
                connection.execute(
                    "UPDATE invoice_records SET status = 'FAILED', last_error = 'provider rejected' "
                    "WHERE payment_order_id = ?",
                    (order["id"],),
                )
                connection.execute(
                    "UPDATE invoice_records SET pdf_status = 'FAILED', pdf_last_error = 'pdf unavailable' "
                    "WHERE payment_order_id = ?",
                    (order["id"],),
                )
                invoice = connection.execute(
                    "SELECT id FROM invoice_records WHERE payment_order_id = ?",
                    (order["id"],),
                ).fetchone()
                connection.execute(
                    """
                    INSERT INTO transactional_email_outbox(
                        id, user_id, recipient_email, identity, template, subject,
                        variables_json, deduplication_key, status, attempt_count,
                        last_error, delivery_kind, created_at, updated_at
                    ) VALUES ('founder-failed-invoice-email', 'usr-1',
                              'buyer@example.test', 'billing', 'invoice_delivery',
                              'Your Coresome invoice', ?, 'founder-failed-invoice-mail',
                              'FAILED', 2, 'SMTP rejected invoice delivery',
                              'invoice', ?, ?)
                    """,
                    (json.dumps({"invoice_id": str(invoice["id"])}), self.now, self.now),
                )
        finally:
            connection.close()
        self.founder.prepare_due(now=self.now)
        event_types = {item["event_type"] for item in self._events()}
        self.assertTrue(
            {
                "payment.refund",
                "payment.dispute",
                "payment.chargeback",
                "invoice.issuance.failure",
                "invoice.pdf.failure",
                "invoice.email.failure",
            }.issubset(event_types)
        )
        self.assertIn(str(invoice["id"]), json.dumps(self._events()))

    def test_smtp_failure_retries_and_permanent_failure_is_classified(self) -> None:
        self.transport.failure = RuntimeError("synthetic SMTP outage")
        event = self.founder.queue_test(category="delivery", actor_id="owner")
        self.transport.failure = RuntimeError("synthetic SMTP outage")
        self.assertTrue(self.email.available("alerts"))
        self.email.process_due(limit=20)
        self.founder.sync_delivery_statuses(now=self.now)
        failed = next(item for item in self._events() if item["id"] == event["id"])
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(failed["failure_class"], "TRANSIENT")
        self.assertGreater(float(failed["next_attempt_at"]), self.now)

        connection = self.database.connect()
        try:
            connection.execute(
                "UPDATE transactional_email_outbox SET next_attempt_at = ? "
                "WHERE id = ?",
                (self.now - 1, failed["outbox_id"]),
            )
        finally:
            connection.close()
        self.transport.failure = None
        self.now += 1
        self.email.process_due(limit=20)
        self.founder.sync_delivery_statuses(now=self.now)
        sent = next(item for item in self._events() if item["id"] == event["id"])
        self.assertEqual(sent["status"], "SENT")
        self.assertGreaterEqual(sent["attempt_count"], 2)

        second = self.founder.queue_test(category="delivery", actor_id="owner")
        self.transport.failure = smtplib.SMTPRecipientsRefused(
            {"founder@example.test": (550, b"mailbox unavailable")}
        )
        self.email.process_due(limit=20)
        self.founder.sync_delivery_statuses(now=self.now)
        permanent = next(item for item in self._events() if item["id"] == second["id"])
        self.assertEqual(permanent["status"], "FAILED_PERMANENT")
        self.assertEqual(permanent["failure_class"], "PERMANENT")
        self.assertIsNone(permanent["next_attempt_at"])


class FounderDigestTests(BillingPhase71Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.now = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc).timestamp()
        self.config["email_delivery"] = {
            **self.config["email_delivery"],
            **EMAIL_CONFIG,
        }
        self.transport = CaptureTransport()
        self.email = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=ALERTS_SMTP,
            transport=self.transport,
            clock=lambda: self.now,
        )
        self.founder = FounderNotificationService(
            self.database, self.email, self.config, clock=lambda: self.now
        )
        configure_founder_recipient(
            self.founder,
            self.database,
            digest_enabled=True,
            digest_time="09:00",
            digest_timezone="UTC",
        )

    def test_daily_digest_separates_cash_credit_promotional_and_admin_values(self) -> None:
        fixed = self.now
        previous = fixed - 12 * 3600
        self.now = previous
        order = self.billing.create_payment_order(
            "usr-1",
            {
                "credit_amount_usd": "5.00",
                "billing_profile": {
                    "account_type": "INDIVIDUAL",
                    "full_name": "Paul Somesan",
                    "billing_email": "buyer@example.test",
                    "country_code": "RO",
                    "region": "Bistrița-Năsăud",
                    "city": "Bistrița",
                    "postal_code": "420000",
                    "address_line1": "Str. Test nr. 1",
                    "address_line2": "",
                },
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": "phase7-test-terms",
                "privacy_version": "phase7-test-privacy",
            },
            idempotency_key="digest-payment",
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        body = json.dumps(
            {"event": "ORDER_COMPLETED", "order_id": provider["id"]},
            separators=(",", ":"),
        ).encode()
        timestamp = str(int(time.time() * 1000))
        signature = hmac.new(
            self.revolut.config.webhook_secret.encode(),
            b"v1." + timestamp.encode() + b"." + body,
            hashlib.sha256,
        ).hexdigest()
        self.billing.handle_webhook(
            body,
            {
                "Revolut-Signature": f"v1={signature}",
                "Revolut-Request-Timestamp": timestamp,
            },
        )
        self.now = fixed
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE users SET created_at = ? WHERE id = 'usr-1'",
                    (previous,),
                )
                self.billing.ledger.append(
                    connection,
                    user_id="usr-1",
                    entry_type="ADMIN_ADJUSTMENT",
                    amount_units=10_000_000_000,
                    idempotency_key="digest-admin-adjustment",
                    description="Administrative test adjustment",
                    now=previous,
                )
                self.billing.ledger.append(
                    connection,
                    user_id="usr-1",
                    entry_type="GPU_USAGE",
                    amount_units=-200_000_000,
                    idempotency_key="digest-paid-usage",
                    description="Paid GPU usage",
                    now=previous,
                )
                self.billing.promotions._append(
                    connection,
                    grant_id="digest-promo-grant",
                    user_id="usr-1",
                    entry_type="GRANT",
                    amount_units=1_000_000_000,
                    idempotency_key="digest-promo-grant",
                    description="Promotional grant",
                    created_by="test",
                    now=previous,
                )
                self.billing.promotions._append(
                    connection,
                    grant_id="digest-promo-grant",
                    user_id="usr-1",
                    entry_type="PROMO_USAGE",
                    amount_units=-300_000_000,
                    idempotency_key="digest-promo-usage",
                    description="Promotional usage",
                    created_by="test",
                    now=previous,
                )
        finally:
            connection.close()
        self.founder.prepare_due(
            now=self.now,
            fleet_overview={
                "summary": {"gpus_total": 2},
                "gpus": [
                    {"model": "NVIDIA GeForce RTX 4090", "state": "MINING"},
                    {"model": "NVIDIA GeForce RTX 4090", "state": "RENTED"},
                ],
            },
            operational_context={"incidents": ["WARNING: Sample incident"]},
        )
        connection = self.database.connect()
        try:
            digest = connection.execute(
                "SELECT * FROM founder_notification_events WHERE event_type = 'daily.digest'"
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(digest)
        report = json.loads(digest["payload_json"])["report"]
        previous = report["previous_day"]
        self.assertEqual(previous["purchased_credit_usd"], "$5.00")
        self.assertEqual(previous["paid_usage_consumed_usd"], "$2.00")
        self.assertEqual(previous["administrative_adjustments_usd"], "$100.00")
        self.assertEqual(previous["promo_granted_usd"], "$10.00")
        self.assertEqual(previous["promo_consumed_usd"], "$3.00")
        self.assertEqual(previous["cash_totals"][0]["currency"], "RON")
        self.assertEqual(previous["cash_totals"][0]["gross"], order["checkout_total"])
        self.assertEqual(previous["cash_totals"][0]["net"], order["checkout_total"])
        self.assertEqual(report["operational_incidents"], ["WARNING: Sample incident"])
        self.assertGreaterEqual(report["founding_beta"]["invitations_generated"], 0)
        intro, summary, rows, note = self.founder._content(
            "daily.digest", "daily_digest", {"report": report}
        )
        rendered_rows = dict(rows)
        self.assertIn("Daily business", intro)
        self.assertIn("never counted as cash receipts", summary)
        self.assertTrue(
            any(
                key.startswith("Payments / refunds / chargebacks")
                for key in rendered_rows
            )
        )
        self.assertIn("Purchased service credits (day / cumulative)", rendered_rows)
        self.assertIn("GPU allocation by model (day)", rendered_rows)
        self.assertTrue(
            any(
                key.startswith("Founding Beta conversion")
                for key in rendered_rows
            )
        )
        self.assertIn("Not calculated", rendered_rows["Accounting revenue"])
        self.assertIn("Sample incident", note)


if __name__ == "__main__":
    unittest.main()
