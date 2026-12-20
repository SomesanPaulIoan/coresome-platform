from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from commercial.config import DEFAULTS
from commercial.transactional_email import TransactionalEmailService
from coresome.alerting import SMTPConfig
from coresome.database import Database


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"


class CaptureTransport:
    def __init__(self) -> None:
        self.messages = []
        self.fail = False

    def send(self, message) -> None:
        if self.fail:
            raise RuntimeError("synthetic SMTP outage")
        self.messages.append(message)


def test_config(*, enabled: bool = True, sender: str = "noreply@coresome.eu") -> dict:
    return {
        "email_delivery": {
            **DEFAULTS["email_delivery"],
            "enabled": enabled,
            "public_base_url": "https://coresome.eu",
            "smtp_config_file": "/unused",
        }
    }


def smtp(sender: str = "noreply@coresome.eu") -> SMTPConfig:
    return SMTPConfig(
        host="smtp.example.test",
        port=587,
        from_address=sender,
        security="starttls",
    )


class TransactionalEmailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.temporary.name) / "commercial.db", MIGRATIONS)
        self.database.migrate()
        connection = self.database.connect()
        try:
            connection.execute(
                "INSERT INTO users(id,email,display_name,password_hash,role,status,email_verified,created_at,updated_at) "
                "VALUES ('usr-mail','buyer@example.test','<script>alert(1)</script>','hash','customer','APPROVED',1,1,1)"
            )
        finally:
            connection.close()
        self.transport = CaptureTransport()

    def tearDown(self) -> None:
        self.database.close()
        self.temporary.cleanup()

    def test_account_templates_are_branded_escaped_and_idempotent(self) -> None:
        service = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp(),
            transport=self.transport,
            clock=lambda: 1_800_000_000.0,
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                first = service.queue_account_email(
                    connection,
                    user_id="usr-mail",
                    recipient_email="buyer@example.test",
                    template="email_verification",
                    variables={"display_name": "<script>alert(1)</script>", "token": "one-time-safe-token-1234567890"},
                    deduplication_key="verify:usr-mail",
                    now=1_800_000_000.0,
                )
                second = service.queue_account_email(
                    connection,
                    user_id="usr-mail",
                    recipient_email="buyer@example.test",
                    template="email_verification",
                    variables={"display_name": "duplicate", "token": "other"},
                    deduplication_key="verify:usr-mail",
                    now=1_800_000_000.0,
                )
        finally:
            connection.close()
        self.assertTrue(first)
        self.assertFalse(second)
        result = service.process_due()
        self.assertEqual(result["account_sent"], 1)
        self.assertEqual(len(self.transport.messages), 1)
        message = self.transport.messages[0]
        self.assertEqual(message["From"], "noreply@coresome.eu")
        self.assertEqual(message["To"], "buyer@example.test")
        text = message.get_body(preferencelist=("plain",)).get_content()
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("https://coresome.eu/verify-email?token=one-time-safe-token-1234567890", text)
        self.assertIn("Coresome", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT status, variables_json, attempt_count FROM transactional_email_outbox").fetchone()
            self.assertEqual(row["status"], "SENT")
            self.assertEqual(row["variables_json"], "{}")
            self.assertEqual(row["attempt_count"], 1)
        finally:
            connection.close()

    def test_billing_notifications_wait_without_credentials_and_send_when_ready(self) -> None:
        disabled = TransactionalEmailService(
            self.database,
            test_config(enabled=False),
            smtp_config=smtp(),
            transport=self.transport,
        )
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO billing_notification_events(
                    id,user_id,kind,deduplication_key,payload_json,status,created_at
                ) VALUES ('bn-1','usr-mail','PAYMENT_CONFIRMED','payment:test',?,
                          'PENDING_EMAIL_CREDENTIALS',1800000000)
                """,
                (json.dumps({"order_id": "pay-test", "credit_usd": "50.00"}),),
            )
        finally:
            connection.close()
        self.assertEqual(disabled.process_due()["billing_sent"], 0)
        enabled = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp(),
            transport=self.transport,
            clock=lambda: 1_800_000_001.0,
        )
        result = enabled.process_due()
        self.assertEqual(result["billing_sent"], 1)
        self.assertEqual(len(self.transport.messages), 1)
        message = self.transport.messages[0]
        self.assertIn("Payment confirmed", message["Subject"])
        self.assertIn("$50.00", message.get_body(preferencelist=("plain",)).get_content())

    def test_issued_invoice_email_attaches_the_verified_pdf(self) -> None:
        class InvoiceProcessorStub:
            def download_pdf(self, invoice_id: str):
                self.requested = invoice_id
                return b"%PDF-1.4\n% invoice attachment\n%%EOF\n", "0" * 64

        invoices = InvoiceProcessorStub()
        service = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp("billing@coresome.eu"),
            transport=self.transport,
            clock=lambda: 1_800_000_001.0,
            invoice_processor=invoices,
        )
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO billing_notification_events(
                    id,user_id,kind,deduplication_key,payload_json,status,created_at
                ) VALUES ('bn-invoice','usr-mail','INVOICE_ISSUED','invoice:test',?,
                          'PENDING_EMAIL_CREDENTIALS',1800000000)
                """,
                (json.dumps({"invoice_id": "inv-test", "number": "CORE-0042"}),),
            )
        finally:
            connection.close()
        result = service.process_due()
        self.assertEqual(result["billing_sent"], 1)
        self.assertEqual(invoices.requested, "inv-test")
        attachments = self.transport.messages[0].iter_attachments()
        attachment = next(attachments)
        self.assertEqual(attachment.get_content_type(), "application/pdf")
        self.assertEqual(attachment.get_filename(), "Coresome-CORE-0042.pdf")

    def test_operational_email_observations_report_only_sanitized_health(self) -> None:
        service = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp(),
            transport=self.transport,
            clock=lambda: 1_800_000_001.0,
        )
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO transactional_email_outbox(
                    id,user_id,recipient_email,template,subject,variables_json,
                    deduplication_key,status,created_at,updated_at
                ) VALUES ('old-pending','usr-mail','buyer@example.test','password_reset',
                          'Queued','{}','old-pending-key','PENDING_CREDENTIALS',
                          1799990000,1799990000)
                """
            )
            connection.execute(
                """
                UPDATE email_identity_health
                SET smtp_last_error = 'SMTP_AUTHENTICATION_FAILED',
                    smtp_last_checked_at = 1800000000
                WHERE identity = 'billing'
                """
            )
        finally:
            connection.close()
        observations = service.operational_observations()
        categories = {item["category"] for item in observations}
        self.assertIn("email.queue_backlog", categories)
        self.assertIn("email.delivery_failure", categories)
        self.assertNotIn("buyer@example.test", str(observations))

    def test_non_coresome_sender_is_rejected_and_failure_retries(self) -> None:
        wrong_sender = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp("owner@gmail.com"),
            transport=self.transport,
        )
        self.assertFalse(wrong_sender.available())
        self.assertEqual(wrong_sender.public_status()["credentials_pending"], True)

        failing = TransactionalEmailService(
            self.database,
            test_config(),
            smtp_config=smtp(),
            transport=self.transport,
            clock=lambda: 1_800_000_000.0,
        )
        self.transport.fail = True
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                failing.queue_account_email(
                    connection,
                    user_id="usr-mail",
                    recipient_email="buyer@example.test",
                    template="password_changed",
                    variables={"display_name": "Buyer"},
                    deduplication_key="password:test",
                    now=1_800_000_000.0,
                )
        finally:
            connection.close()
        failing.process_due()
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT status, attempt_count, next_attempt_at, last_error FROM transactional_email_outbox WHERE deduplication_key='password:test'"
            ).fetchone()
            self.assertEqual(row["status"], "FAILED")
            self.assertEqual(row["attempt_count"], 1)
            self.assertGreater(float(row["next_attempt_at"]), 1_800_000_000.0)
            self.assertIn("synthetic SMTP outage", row["last_error"])
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
