from __future__ import annotations

import json
import os
import re
import shutil
import stat
import tempfile
import threading
import time
import unittest
import uuid
from unittest import mock
from email import policy
from email.message import EmailMessage
from pathlib import Path

from commercial.config import DEFAULTS, load_config
from commercial.email_delivery import TransactionalEmailService
from commercial.email_identities import IDENTITY_ADDRESSES
from commercial.email_inbox import EmailInboxError, EmailInboxService
from commercial.service import CommercialService
from coresome.database import Database
from tests.test_commercial_platform import CommercialFixture, FakeInfra, SSH_KEY


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"


class CaptureTransport:
    def __init__(self) -> None:
        self.messages = []
        self.fail_message: str | None = None

    def send(self, message) -> None:
        if self.fail_message:
            raise RuntimeError(self.fail_message)
        self.messages.append(message)


class ConcurrentCaptureTransport:
    def __init__(self) -> None:
        self.messages = []
        self.lock = threading.Lock()

    def send(self, message) -> None:
        time.sleep(0.05)
        with self.lock:
            self.messages.append(message)


def write_identity(
    root: Path,
    identity: str,
    *,
    password: str,
    imap: bool = False,
) -> None:
    directory = root / identity
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    password_path = directory / "smtp-password"
    password_path.write_text(password, encoding="utf-8")
    password_path.chmod(0o600)
    smtp = {
        "host": "smtp.example.test",
        "port": 465,
        "from_address": IDENTITY_ADDRESSES[identity],
        "username": IDENTITY_ADDRESSES[identity],
        "password_file": str(password_path),
        "security": "ssl",
        "timeout_s": 5,
    }
    smtp_path = directory / "smtp.json"
    smtp_path.write_text(json.dumps(smtp), encoding="utf-8")
    smtp_path.chmod(0o600)
    if imap:
        imap_password = directory / "imap-password"
        imap_password.write_text(password, encoding="utf-8")
        imap_password.chmod(0o600)
        imap_config = {
            "host": "imap.example.test",
            "port": 993,
            "username": IDENTITY_ADDRESSES[identity],
            "password_file": str(imap_password),
            "security": "ssl",
            "mailbox": "INBOX",
            "timeout_s": 5,
        }
        imap_path = directory / "imap.json"
        imap_path.write_text(json.dumps(imap_config), encoding="utf-8")
        imap_path.chmod(0o600)


def email_config(root: Path) -> dict:
    return {
        "email_delivery": {
            **DEFAULTS["email_delivery"],
            "provider": "test",
            "enabled": True,
            "identity_config_dir": str(root / "identities"),
            "attachment_dir": str(root / "attachments"),
            "allowed_sender_domains": ["coresome.eu"],
            "public_base_url": "https://coresome.eu",
            "imap_sync_enabled": True,
        }
    }


def raw_message(
    *,
    sender: str,
    recipient: str,
    subject: str,
    text: str | None = None,
    html: str | None = None,
    message_id: str | None = None,
    in_reply_to: str | None = None,
    references: str | None = None,
    auto_submitted: str | None = None,
    attachments: list[tuple[str, str, bytes]] | None = None,
) -> bytes:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    if message_id:
        message["Message-ID"] = message_id
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
    if references:
        message["References"] = references
    if auto_submitted:
        message["Auto-Submitted"] = auto_submitted
    if text is not None:
        message.set_content(text)
        if html is not None:
            message.add_alternative(html, subtype="html")
    elif html is not None:
        message.set_content(html, subtype="html")
    for filename, content_type, payload in attachments or []:
        maintype, _, subtype = content_type.partition("/")
        message.add_attachment(
            payload, maintype=maintype, subtype=subtype, filename=filename
        )
    return message.as_bytes(policy=policy.SMTP)


class FakeIMAP:
    def __init__(self, messages: dict[int, bytes], *, username: str, password: str) -> None:
        self.messages = messages
        self.username = username
        self.password = password
        self.selected = False
        self.logged_out = False

    def login(self, username: str, password: str):
        if username != self.username or password != self.password:
            return ("NO", [b"authentication failed"])
        return ("OK", [b"logged in"])

    def select(self, mailbox: str, readonly: bool = False):
        self.selected = mailbox == "INBOX"
        return ("OK", [str(len(self.messages)).encode()]) if self.selected else ("NO", [b"bad mailbox"])

    def response(self, code: str):
        if code.upper() == "UIDVALIDITY":
            return ("UIDVALIDITY", [b"100"])
        return (code, [])

    def uid(self, command: str, *args):
        if command == "search":
            criteria = str(args[-1] if args else "ALL")
            if criteria == "ALL":
                selected = sorted(self.messages)
            else:
                match = re.search(r"UID\s+(\d+):\*", criteria, re.IGNORECASE)
                start = int(match.group(1)) if match else 1
                selected = [uid for uid in sorted(self.messages) if uid >= start]
            return ("OK", [" ".join(map(str, selected)).encode()])
        if command == "fetch":
            uid = int(args[0])
            if uid not in self.messages:
                return ("NO", [b"missing uid"])
            return ("OK", [(b"1 (BODY[])", self.messages[uid]), b")"])
        return ("NO", [b"unsupported command"])

    def logout(self):
        self.logged_out = True
        return ("BYE", [b"logged out"])


class Phase51EmailIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.database = Database(self.root / "commercial.db", MIGRATIONS)
        self.database.migrate()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('usr-buyer','buyer@example.test','Buyer','hash',
                              'customer','APPROVED',1,1,1)
                    """
                )
        finally:
            connection.close()
        for identity in IDENTITY_ADDRESSES:
            write_identity(
                self.root / "identities",
                identity,
                password=f"password-{identity}-synthetic",
                imap=identity in {"support", "contact"},
            )
        self.config = email_config(self.root)
        self.clock = lambda: 1_800_000_000.0
        self.transport = CaptureTransport()
        self.email = TransactionalEmailService(
            self.database,
            self.config,
            transport=self.transport,
            clock=self.clock,
        )

    def tearDown(self) -> None:
        self.database.close()
        self.temporary.cleanup()

    def test_email_public_origin_must_be_explicitly_approved(self) -> None:
        config_path = self.root / "commercial-config.json"
        base = {
            "database": "/var/lib/coresome-commercial/test.db",
            "migrations_dir": "/opt/coresome-commercial/current/commercial/migrations",
            "static_dir": "/opt/coresome-commercial/current/web/dist",
            "infra": {
                "base_url": "https://127.0.0.2:29444",
                "ca_cert": "/etc/coresome-commercial/control-ca.crt",
                "token_file": "/etc/coresome-commercial/control.token",
            },
            "public_origin": "http://100.119.169.43:8443",
            "email_delivery": {"enabled": True},
        }
        config_path.write_text(
            json.dumps({**base, "allowed_origins": ["https://coresome.eu"]}),
            encoding="utf-8",
        )
        loaded = load_config(config_path)
        self.assertTrue(loaded["email_delivery"]["enabled"])

        config_path.write_text(
            json.dumps({**base, "allowed_origins": ["https://other.example"]}),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(RuntimeError, "approved HTTPS origin"):
            load_config(config_path)

    def test_identity_routing_templates_threading_and_tests(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                self.email.queue_account_email(
                    connection,
                    user_id="usr-buyer",
                    recipient_email="buyer@example.test",
                    template="deployment_confirmed",
                    variables={
                        "display_name": "Buyer",
                        "deployment_id": "dep-123456789",
                        "deployment_name": "Training run",
                    },
                    deduplication_key="deployment-confirmed:test",
                    now=1_800_000_000.0,
                )
                self.email.queue_conversation_email(
                    connection,
                    user_id="usr-buyer",
                    recipient_email="buyer@example.test",
                    identity="support",
                    template="support_reply",
                    variables={
                        "display_name": "Buyer",
                        "ticket_id": "sup-123",
                        "ticket_subject": "GPU issue",
                        "message": "We are investigating <script>alert(1)</script>",
                    },
                    deduplication_key="support-reply:test",
                    now=1_800_000_000.0,
                    in_reply_to="<inbound@example.test>",
                    references_header="<inbound@example.test>",
                    message_id="<outbound@coresome.eu>",
                )
                connection.execute(
                    """
                    INSERT INTO billing_notification_events(
                        id,user_id,identity,kind,deduplication_key,payload_json,
                        status,created_at
                    ) VALUES ('bn-pay','usr-buyer','billing','PAYMENT_CONFIRMED',
                              'payment:test',?,'PENDING_EMAIL_CREDENTIALS',?)
                    """,
                    (json.dumps({"order_id": "pay-1", "credit_usd": "50.00"}), 1_800_000_000.0),
                )
                connection.execute(
                    """
                    INSERT INTO billing_notification_events(
                        id,user_id,identity,kind,deduplication_key,payload_json,
                        status,created_at
                    ) VALUES ('bn-low','usr-buyer','noreply','LOW_BALANCE',
                              'low:test',?,'PENDING_EMAIL_CREDENTIALS',?)
                    """,
                    (json.dumps({"available_usd": "2.50"}), 1_800_000_000.0),
                )
        finally:
            connection.close()

        result = self.email.process_due(limit=20)
        self.assertEqual(result["account_sent"], 2)
        self.assertEqual(result["billing_sent"], 2)
        messages = self.transport.messages
        self.assertEqual(len(messages), 4)
        by_subject = {str(message["Subject"]): message for message in messages}
        self.assertEqual(by_subject["Deployment request received"]["From"], "noreply@coresome.eu")
        self.assertEqual(by_subject["Deployment request received"]["Reply-To"], "support@coresome.eu")
        support = by_subject["Re: GPU issue"]
        self.assertEqual(support["From"], "support@coresome.eu")
        self.assertEqual(support["Message-ID"], "<outbound@coresome.eu>")
        self.assertEqual(support["In-Reply-To"], "<inbound@example.test>")
        self.assertEqual(support["References"], "<inbound@example.test>")
        self.assertNotIn("<script>", support.get_body(preferencelist=("html",)).get_content())
        self.assertEqual(by_subject["Payment confirmed — Coresome credits added"]["From"], "Coresome Billing <billing@coresome.eu>")
        self.assertEqual(by_subject["Coresome service credit is running low"]["From"], "Coresome Billing <billing@coresome.eu>")
        status = self.email.public_status()
        self.assertTrue(status["configured"])
        self.assertFalse(status["credentials_pending"])
        self.assertTrue(all(item["smtp_configured"] for item in status["identities"].values()))

        self.transport.messages.clear()
        for identity in IDENTITY_ADDRESSES:
            sent = self.email.send_test(identity)
            self.assertEqual(sent["status"], "ACCEPTED")
            self.assertEqual(sent["recipient"], "paul.somesan02@gmail.com")
        self.assertEqual(
            sorted(str(message["From"]) for message in self.transport.messages),
            sorted(IDENTITY_ADDRESSES.values()),
        )

    def test_delivery_failures_redact_secret_and_remain_retryable(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                self.email.queue_conversation_email(
                    connection,
                    user_id="usr-buyer",
                    recipient_email="buyer@example.test",
                    identity="support",
                    template="support_reply",
                    variables={
                        "display_name": "Buyer",
                        "ticket_id": "sup-1",
                        "ticket_subject": "Failure test",
                        "message": "Reply",
                    },
                    deduplication_key="support-failure:test",
                    now=1_800_000_000.0,
                    message_id="<failure@coresome.eu>",
                )
        finally:
            connection.close()
        self.transport.fail_message = (
            "provider rejected auth password=password-support-synthetic"
        )
        self.email.process_due(limit=20)
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT id,status,attempt_count,last_error,next_attempt_at FROM transactional_email_outbox WHERE deduplication_key = ?",
                ("support-failure:test",),
            ).fetchone()
            self.assertEqual(row["status"], "FAILED")
            self.assertEqual(row["attempt_count"], 1)
            self.assertIn("provider rejected auth", row["last_error"])
            self.assertNotIn("password-support-synthetic", row["last_error"])
            self.assertIn("[redacted]", row["last_error"])
            self.assertGreater(float(row["next_attempt_at"]), 1_800_000_000.0)
        finally:
            connection.close()
        retry = self.email.retry_failed(
            source="transactional", message_id=str(row["id"])
        )
        self.assertTrue(retry["retried"])
        self.transport.fail_message = None
        retried = self.email.process_due(limit=20)
        self.assertEqual(retried["account_sent"], 1)
        self.assertEqual(len(self.transport.messages), 1)
        self.assertEqual(self.transport.messages[0]["From"], "support@coresome.eu")

    def test_concurrent_outbox_processing_delivers_each_message_once(self) -> None:
        transport = ConcurrentCaptureTransport()
        service = TransactionalEmailService(
            self.database,
            self.config,
            transport=transport,
            clock=self.clock,
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                for index in range(4):
                    service.queue_account_email(
                        connection,
                        user_id="usr-buyer",
                        recipient_email="buyer@example.test",
                        template="deployment_confirmed",
                        variables={
                            "display_name": "Buyer",
                            "deployment_id": f"dep-{index}",
                            "deployment_name": f"Run {index}",
                        },
                        deduplication_key=f"concurrent-delivery:{index}",
                        now=1_800_000_000.0,
                    )
                connection.execute(
                    """
                    INSERT INTO billing_notification_events(
                        id,user_id,identity,kind,deduplication_key,payload_json,
                        status,created_at
                    ) VALUES ('bn-concurrent','usr-buyer','billing','PAYMENT_CONFIRMED',
                              'concurrent-billing',?,'PENDING_EMAIL_CREDENTIALS',?)
                    """,
                    (json.dumps({"order_id": "pay-concurrent", "credit_usd": "10.00"}), 1_800_000_000.0),
                )
        finally:
            connection.close()

        outcomes = []

        def run() -> None:
            outcomes.append(service.process_due(limit=20))

        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(sum(item["account_sent"] for item in outcomes), 4)
        self.assertEqual(sum(item["billing_sent"] for item in outcomes), 1)
        self.assertEqual(len(transport.messages), 5)

    def test_alerting_identity_status_comes_from_external_monitor(self) -> None:
        shutil.rmtree(self.root / "identities" / "alerts")
        status = self.email.admin_status(
            remote_alerting={
                "configured": True,
                "ready": True,
                "last_success_at": 1_800_000_050.0,
            }
        )
        alerts = status["identities"]["alerts"]
        self.assertTrue(status["configured"])
        self.assertTrue(alerts["smtp_configured"])
        self.assertEqual(alerts["smtp_status"], "READY")
        self.assertEqual(alerts["remote_manager"], "external_monitor")
        self.assertEqual(alerts["smtp_last_success_at"], 1_800_000_050.0)

    def test_imap_health_does_not_mask_a_stale_smtp_check(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE email_identity_health
                    SET imap_status='READY', imap_last_checked_at=?
                    WHERE identity='support'
                    """,
                    (1_800_000_000.0,),
                )
        finally:
            connection.close()
        with mock.patch.object(
            self.email,
            "probe_identity",
            side_effect=lambda identity, now=None: {"identity": identity},
        ) as probe:
            self.email.refresh_health(max_age_s=300, now=1_800_000_000.0)
        checked = [call.args[0] for call in probe.call_args_list]
        self.assertIn("support", checked)

    def test_connection_probe_does_not_claim_delivery_readiness(self) -> None:
        with mock.patch("commercial.email_delivery.verify_smtp_connection"):
            result = self.email.probe_identity(
                "billing", now=1_800_000_000.0
            )
        self.assertEqual(result["smtp"], "AUTHENTICATED")
        status = self.email.admin_status()
        billing = status["identities"]["billing"]
        self.assertEqual(billing["smtp_status"], "AUTHENTICATED")
        self.assertIsNone(billing["last_test_status"])

    def test_production_mode_suppresses_non_deliverable_test_domains(self) -> None:
        self.email.config["suppress_test_recipient_domains"] = True
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                queued = self.email.queue_account_email(
                    connection,
                    user_id="usr-buyer",
                    recipient_email="buyer@example.test",
                    template="login_notification",
                    variables={"display_name": "Buyer", "message": "Test"},
                    deduplication_key="suppressed-test-domain",
                    now=1_800_000_000.0,
                )
                self.assertFalse(queued)
                connection.execute(
                    """
                    INSERT INTO billing_notification_events(
                        id,user_id,identity,kind,deduplication_key,payload_json,
                        status,created_at
                    ) VALUES ('bn-test-domain','usr-buyer','noreply','LOW_BALANCE',
                              'bn-test-domain',?,'PENDING_EMAIL_CREDENTIALS',?)
                    """,
                    (json.dumps({"available_usd": "1.00"}), 1_800_000_000.0),
                )
        finally:
            connection.close()
        result = self.email.process_due(limit=20)
        self.assertEqual(result["billing_sent"], 0)
        self.assertEqual(self.transport.messages, [])
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT status,last_error FROM billing_notification_events WHERE id='bn-test-domain'"
            ).fetchone()
            self.assertEqual(row["status"], "CANCELLED")
            self.assertEqual(row["last_error"], "recipient_domain_suppressed")
        finally:
            connection.close()

    def test_imap_ingestion_threading_dedupe_attachments_and_loop_protection(self) -> None:
        support_messages = {
            1: raw_message(
                sender="Buyer <buyer@example.test>",
                recipient="support@coresome.eu",
                subject="GPU deployment issue",
                text="The deployment did not reach READY.",
                message_id="<m1@example.test>",
                attachments=[
                    ("report.txt", "text/plain", b"safe report"),
                    ("malware.exe", "application/octet-stream", b"not allowed"),
                ],
            ),
            2: raw_message(
                sender="Buyer <buyer@example.test>",
                recipient="support@coresome.eu",
                subject="GPU deployment issue",
                text="The deployment did not reach READY.",
                message_id="<m1@example.test>",
            ),
            3: raw_message(
                sender="Buyer <buyer@example.test>",
                recipient="support@coresome.eu",
                subject="Auto loop",
                text="This must be ignored.",
                message_id="<auto@example.test>",
                auto_submitted="auto-replied",
            ),
            4: raw_message(
                sender="Buyer <buyer@example.test>",
                recipient="support@coresome.eu",
                subject="Re: GPU deployment issue",
                text="More details for the team.",
                message_id="<m2@example.test>",
                in_reply_to="<m1@example.test>",
                references="<m1@example.test>",
            ),
        }
        contact_messages = {
            1: raw_message(
                sender="New Contact <new@example.test>",
                recipient="contact@coresome.eu",
                subject="Partnership",
                html="<html><head><style>.x{display:none}</style><script>alert(1)</script></head><body><p>Hello partnership</p></body></html>",
                message_id="<m1@example.test>",
                attachments=[("deck.pdf", "application/pdf", b"%PDF-safe")],
            )
        }
        mailboxes = {
            "support@coresome.eu": support_messages,
            "contact@coresome.eu": contact_messages,
        }

        def factory(config):
            return FakeIMAP(
                mailboxes[config.username],
                username=config.username,
                password=config.password,
            )

        inbox = EmailInboxService(
            self.database,
            self.email,
            self.config,
            imap_factory=factory,
            clock=self.clock,
        )
        support_result = inbox.sync_identity("support", now=1_800_000_000.0)
        contact_result = inbox.sync_identity("contact", now=1_800_000_000.0)
        self.assertEqual(support_result["status"], "COMPLETED")
        self.assertEqual(contact_result["status"], "COMPLETED")

        connection = self.database.connect()
        try:
            tickets = connection.execute("SELECT * FROM support_tickets").fetchall()
            self.assertEqual(len(tickets), 1)
            ticket = tickets[0]
            self.assertEqual(ticket["source"], "email")
            self.assertEqual(ticket["user_id"], "usr-buyer")
            self.assertEqual(ticket["requester_email"], "buyer@example.test")
            messages = connection.execute(
                "SELECT * FROM support_messages WHERE ticket_id = ? ORDER BY created_at, id",
                (ticket["id"],),
            ).fetchall()
            self.assertEqual(len(messages), 2)
            self.assertEqual(len(json.loads(messages[0]["attachments_json"] or "[]")), 1)
            thread = connection.execute(
                "SELECT * FROM email_threads WHERE ticket_id = ?", (ticket["id"],)
            ).fetchone()
            self.assertIsNotNone(thread)
            enquiry = connection.execute("SELECT * FROM contact_enquiries").fetchone()
            self.assertIsNotNone(enquiry)
            self.assertEqual(enquiry["identity"], "contact")
            contact_row = connection.execute("SELECT * FROM contact_messages").fetchone()
            self.assertEqual(contact_row["body"], "Hello partnership")
            self.assertNotIn("alert(1)", contact_row["body"])
            attachments = connection.execute(
                "SELECT * FROM email_attachments ORDER BY created_at"
            ).fetchall()
            self.assertEqual(len(attachments), 2)
            self.assertTrue(all(Path(row["storage_path"]).name.startswith("att-") for row in attachments))
            for row in attachments:
                path = Path(row["storage_path"])
                self.assertTrue(path.is_file())
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertFalse(
                any("malware" in row["filename"] for row in attachments)
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM email_messages WHERE direction = 'INBOUND' AND identity = 'support'").fetchone()[0],
                2,
            )
        finally:
            connection.close()

        self.email.process_due(limit=20)
        self.assertEqual(self.transport.messages, [])

        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                ticket_row = connection.execute(
                    "SELECT * FROM support_tickets WHERE id = ?", (ticket["id"],)
                ).fetchone()
                user_row = connection.execute(
                    "SELECT * FROM users WHERE id = 'usr-buyer'"
                ).fetchone()
                self.assertTrue(
                    inbox.queue_ticket_confirmation(
                        connection,
                        ticket=ticket_row,
                        user=user_row,
                        now=1_800_000_000.0,
                    )
                )
        finally:
            connection.close()
        self.email.process_due(limit=20)
        auto_replies = [
            message
            for message in self.transport.messages
            if message["From"] in {"support@coresome.eu", "contact@coresome.eu"}
        ]
        self.assertEqual(len(auto_replies), 1)
        support_ack = auto_replies[0]

        support_messages[5] = raw_message(
            sender="Buyer <buyer@example.test>",
            recipient="support@coresome.eu",
            subject="Re: GPU deployment issue",
            text="Reply to the support acknowledgement.",
            message_id="<m3@example.test>",
            in_reply_to=str(support_ack["Message-ID"]),
            references=str(support_ack["Message-ID"]),
        )
        inbox.sync_identity("support", now=1_800_000_060.0)
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT count(*) FROM support_tickets").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT count(*) FROM support_messages").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT count(*) FROM email_threads").fetchone()[0], 2)
            self.assertEqual(connection.execute("SELECT last_uid FROM email_mailbox_state WHERE identity='support'").fetchone()[0], 5)
        finally:
            connection.close()

    def test_provider_system_messages_do_not_create_tickets(self) -> None:
        messages = {
            1: raw_message(
                sender="Purelymail Support <support@purelymail.com>",
                recipient="support@coresome.eu",
                subject="Welcome to Purelymail",
                text="Provider onboarding message.",
                message_id="<provider-welcome@example.test>",
            ),
            2: raw_message(
                sender="Authentication Report <auth-results@verifier.port25.com>",
                recipient="support@coresome.eu",
                subject="Authentication Report",
                text="Automated authentication report.",
                message_id="<auth-report@example.test>",
            ),
            3: raw_message(
                sender="Mail Delivery System <mailer-daemon@example.test>",
                recipient="support@coresome.eu",
                subject="Undelivered Mail Returned to Sender",
                text="Automated bounce report.",
                message_id="<bounce-report@example.test>",
            ),
        }
        inbox = EmailInboxService(
            self.database,
            self.email,
            self.config,
            imap_factory=lambda config: FakeIMAP(
                messages,
                username=config.username,
                password=config.password,
            ),
            clock=self.clock,
        )
        result = inbox.sync_identity("support", now=1_800_000_000.0)
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["processed"], 0)
        connection = self.database.connect()
        try:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM support_tickets").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM email_messages").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM transactional_email_outbox"
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_public_contact_rate_limit_privacy_and_admin_reply_threading(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('usr-admin','admin@coresome.test','Admin','hash',
                              'admin','APPROVED',1,1,1)
                    """
                )
        finally:
            connection.close()

        inbox = EmailInboxService(
            self.database,
            self.email,
            self.config,
            clock=self.clock,
        )
        payload = {
            "name": "Prospect",
            "email": "prospect@example.test",
            "company": "Prospect SRL",
            "subject": "GPU capacity enquiry",
            "message": "We would like to discuss a dedicated multi-GPU training workload.",
            "privacy_acknowledged": True,
            "website": "",
        }
        result = inbox.create_public_enquiry(payload, ip_hash="a" * 64, user_agent="test")
        self.assertTrue(result["accepted"])
        self.assertTrue(result["reference"].startswith("enq-"))
        with self.assertRaises(EmailInboxError) as rejected:
            inbox.create_public_enquiry({**payload, "privacy_acknowledged": False})
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(inbox.create_public_enquiry({**payload, "website": "https://spam.invalid"}), {"accepted": True})
        for _ in range(2):
            inbox.create_public_enquiry({**payload, "subject": f"Capacity enquiry {_}"})
        with self.assertRaises(EmailInboxError) as limited:
            inbox.create_public_enquiry({**payload, "subject": "Capacity enquiry 4"})
        self.assertEqual(limited.exception.status, 429)

        detail = inbox.get_enquiry(result["reference"])
        self.assertEqual(detail["identity"], "contact")
        self.assertEqual(len(detail["messages"]), 1)
        admin = {"id": "usr-admin", "display_name": "Admin", "email": "admin@coresome.test"}
        replied = inbox.reply_to_enquiry(
            result["reference"], admin_user=admin, body="Our commercial team will follow up with capacity details."
        )
        self.assertEqual(len(replied["messages"]), 2)
        self.assertEqual(replied["status"], "WAITING_FOR_CUSTOMER")
        self.email.process_due(limit=20)
        contact_sends = [m for m in self.transport.messages if m["From"] == "contact@coresome.eu"]
        self.assertEqual(len(contact_sends), 4)
        reply = next(
            m
            for m in contact_sends
            if "follow up with capacity details" in m.get_body(preferencelist=("plain",)).get_content()
        )
        self.assertIn("In-Reply-To", reply)
        self.assertTrue(str(reply["In-Reply-To"]).endswith("@coresome.eu>"))
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT count(*) FROM contact_enquiries").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT count(*) FROM email_threads").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT count(*) FROM contact_messages").fetchone()[0], 4)
            self.assertEqual(connection.execute("SELECT count(*) FROM email_messages WHERE identity='contact'").fetchone()[0], 4)
        finally:
            connection.close()

    def test_existing_sqlite_rows_survive_phase51_migration(self) -> None:
        upgrade_root = self.root / "upgrade"
        old_migrations = upgrade_root / "migrations"
        old_migrations.mkdir(parents=True)
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            if migration.name < "026_phase5_1_email_integration.sql":
                shutil.copy2(migration, old_migrations / migration.name)
        database_path = upgrade_root / "commercial.db"
        old_database = Database(database_path, old_migrations)
        old_database.migrate()
        connection = old_database.connect()
        try:
            with old_database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('upgrade-user','upgrade@example.test','Upgrade','hash',
                              'customer','APPROVED',1,1,1)
                    """
                )
                connection.execute(
                    "INSERT INTO support_tickets(id,user_id,subject,category,description,status,created_at,updated_at) "
                    "VALUES ('ticket-old','upgrade-user','Old ticket','general_inquiry','old body','OPEN',1,1)"
                )
                connection.execute(
                    "INSERT INTO support_messages(id,ticket_id,author_role,body,created_at) "
                    "VALUES ('message-old','ticket-old','customer','old message',1)"
                )
                connection.execute(
                    """
                    INSERT INTO transactional_email_outbox(
                        id,user_id,recipient_email,template,subject,variables_json,
                        deduplication_key,status,created_at,updated_at
                    ) VALUES ('outbox-old','upgrade-user','upgrade@example.test',
                              'password_reset','old subject','{"token":"old"}',
                              'old-dedupe','SENT',1,1)
                    """
                )
                for event_id, kind in (
                    ("billing-old-pay", "PAYMENT_CONFIRMED"),
                    ("billing-old-low", "LOW_BALANCE"),
                ):
                    connection.execute(
                        """
                        INSERT INTO billing_notification_events(
                            id,user_id,kind,deduplication_key,payload_json,status,created_at
                        ) VALUES (?, 'upgrade-user', ?, ?, '{}',
                                  'PENDING_EMAIL_CREDENTIALS', 1)
                        """,
                        (event_id, kind, f"dedupe-{event_id}"),
                    )
        finally:
            connection.close()
        old_database.close()

        upgraded = Database(database_path, MIGRATIONS)
        self.assertEqual(
            upgraded.migrate(),
            [
                "026_phase5_1_email_integration",
                "027_billing_notification_cancelled_status",
                "028_phase5_2_payment_hardening",
                "029_phase5_2_financial_monitoring",
                "030_phase5_customer_image_security",
                "031_phase6_invitations_promotions",
                "032_phase7_remove_simulated_funding",
                "033_phase7_remediate_legacy_rebill",
                "034_phase7_remove_recreated_legacy_usage",
                "035_owner_test_ro_individual_non_vat",
                "036_phase7_1_billing_notifications",
                "037_phase7_2_billing_profiles",
                "038_phase7_3_checkout_readiness",
                "039_phase7_3_provider_currency_readiness",
                "040_phase9_commercial_activation",
                "041_phase10_global_checkout",
                "042_eu_us_individual_checkout",
                "043_global_checkout_exceptions",
                "044_unrestricted_global_checkout",
                "045_phase14_commercial_supply_chain",
                "046_phase14_promotion_campaign_limits",
                "047_legal_operations",
                "048_legal_contract_notices",
                "049_founding_beta_invitations",
                "050_founder_notifications",
                "051_invitation_reissue",
                "051_phase15_deployment_experience",
                "052_model_runtime_qualification",
                "053_inference_access",
                "054_discovery",
            ],
        )
        connection = upgraded.connect()
        try:
            outbox = connection.execute(
                "SELECT * FROM transactional_email_outbox WHERE id = 'outbox-old'"
            ).fetchone()
            self.assertEqual(outbox["identity"], "noreply")
            self.assertEqual(outbox["status"], "SENT")
            self.assertEqual(outbox["variables_json"], '{"token":"old"}')
            billing = {
                row["id"]: row
                for row in connection.execute(
                    "SELECT * FROM billing_notification_events ORDER BY id"
                ).fetchall()
            }
            self.assertEqual(billing["billing-old-pay"]["identity"], "billing")
            self.assertEqual(billing["billing-old-low"]["identity"], "noreply")
            self.assertEqual(
                connection.execute(
                    "SELECT source FROM support_tickets WHERE id = 'ticket-old'"
                ).fetchone()[0],
                "web",
            )
            message = connection.execute(
                "SELECT source, attachments_json FROM support_messages WHERE id = 'message-old'"
            ).fetchone()
            self.assertEqual(message["source"], "web")
            self.assertEqual(message["attachments_json"], "[]")
            self.assertEqual(
                connection.execute("SELECT count(*) FROM email_identity_health").fetchone()[0],
                5,
            )
        finally:
            connection.close()
            upgraded.close()

    def test_login_and_account_status_notifications_use_noreply(self) -> None:
        flow_root = self.root / "flow"
        flow_root.mkdir()
        for identity in IDENTITY_ADDRESSES:
            write_identity(
                flow_root / "identities",
                identity,
                password=f"flow-{identity}-password",
                imap=identity in {"support", "contact"},
            )
        config = {
            "database": str(flow_root / "commercial.db"),
            "migrations_dir": str(MIGRATIONS),
            "static_dir": str(flow_root / "static"),
            "infra": {"base_url": "https://x", "ca_cert": "x", "token_file": "x"},
            "public_origin": "https://coresome.eu",
            "registration_mode": "invite",
            "cookie_secure": True,
            "login_max_attempts": 5,
            "login_window_s": 900,
            "login_lockout_s": 900,
            "location_labels": {"rig2": "Bistrița, Romania"},
            "launch_blockers": [],
            "email_delivery": email_config(flow_root)["email_delivery"],
        }
        service = CommercialService(config, infra=FakeInfra())
        transport = CaptureTransport()
        service.transactional_email = TransactionalEmailService(
            service.database, config, transport=transport
        )
        service.email_inbox = EmailInboxService(
            service.database, service.transactional_email, config
        )
        try:
            admin = service.create_user_direct(
                email="admin@coresome.test",
                display_name="Admin",
                password="Admin-Password-42!-Strong",
                role="admin",
                status="APPROVED",
                email_verified=True,
            )
            customer = service.create_user_direct(
                email="customer@coresome.test",
                display_name="Customer",
                password="Customer-Password-42!-Strong",
                role="customer",
                status="APPROVED",
                email_verified=True,
            )
            login = service.login(
                {"email": customer["email"], "password": "Customer-Password-42!-Strong"}
            )
            self.assertIn("session_token", login)
            admin_login = service.login(
                {"email": admin["email"], "password": "Admin-Password-42!-Strong"}
            )
            admin_auth = service.authenticate(admin_login["session_token"])
            self.assertIsNotNone(admin_auth)
            assert admin_auth is not None
            service.admin_update_account(
                admin_auth,
                customer["id"],
                {"status": "SUSPENDED", "reason": "Test suspension"},
            )
            connection = service.database.connect()
            try:
                rows = connection.execute(
                    "SELECT template, identity FROM transactional_email_outbox WHERE user_id = ?",
                    (customer["id"],),
                ).fetchall()
            finally:
                connection.close()
            self.assertIn("login_notification", {row["template"] for row in rows})
            self.assertIn("account_suspended", {row["template"] for row in rows})
            self.assertEqual({row["identity"] for row in rows}, {"noreply"})
            service.transactional_email.process_due(limit=20)
            self.assertGreaterEqual(
                len([m for m in transport.messages if m["From"] == "noreply@coresome.eu"]),
                2,
            )
        finally:
            service.database.close()

    def test_deployment_confirmation_and_lifecycle_notifications(self) -> None:
        fixture = CommercialFixture()
        try:
            root = Path(fixture.temp.name)
            for identity in IDENTITY_ADDRESSES:
                write_identity(
                    root / "identities",
                    identity,
                    password=f"lifecycle-{identity}-password",
                    imap=identity in {"support", "contact"},
                )
            fixture.config["email_delivery"] = email_config(root)["email_delivery"]
            transport = CaptureTransport()
            fixture.service.transactional_email = TransactionalEmailService(
                fixture.service.database,
                fixture.config,
                transport=transport,
            )
            fixture.service.email_inbox = EmailInboxService(
                fixture.service.database,
                fixture.service.transactional_email,
                fixture.config,
            )
            offer = fixture.service.public_offers({"min_gpus": "1"})["offers"][0]
            key = fixture.service.add_ssh_key(
                fixture.customer_auth,
                {"name": "lifecycle-key", "public_key": SSH_KEY},
            )
            quote = fixture.service.pricing_quote(
                offer["id"], "pytorch-cuda", gpu_count=1, storage_gb=20
            )
            deployed = fixture.service.deploy_instance(
                fixture.customer_auth,
                {
                    "name": "lifecycle-email-test",
                    "offer_id": offer["id"],
                    "template_id": "pytorch-cuda",
                    "gpu_count": 1,
                    "storage_gb": 20,
                    "ssh_key_id": key["id"],
                    "env": {},
                    "expected_pricing_version": quote["pricing_version"],
                    "expected_policy_version": quote["policy_version"],
                    "expected_hourly_usd": quote["totals"]["per_hour_usd"],
                },
                idempotency_key=f"phase51-lifecycle-{uuid.uuid4()}",
            )
            connection = fixture.service.database.connect()
            try:
                infra_id = connection.execute(
                    "SELECT infra_instance_id FROM deployments WHERE id = ?",
                    (deployed["id"],),
                ).fetchone()[0]
            finally:
                connection.close()
            instance = fixture.infra.instances[infra_id]
            instance.update(
                {
                    "status": "READY",
                    "status_reason": "ready",
                    "ready_at": "2026-12-20T18:00:00Z",
                }
            )
            fixture.service.instance_detail(fixture.customer_auth, deployed["id"])
            instance.update(
                {
                    "status": "STOPPED",
                    "status_reason": "stopped_storage",
                }
            )
            fixture.service.instance_detail(fixture.customer_auth, deployed["id"])
            instance.update(
                {
                    "status": "TERMINATED",
                    "status_reason": "terminated",
                    "terminated_at": "2026-12-20T18:10:00Z",
                }
            )
            fixture.service.instance_detail(fixture.customer_auth, deployed["id"])
            connection = fixture.service.database.connect()
            try:
                templates = {
                    row["template"]
                    for row in connection.execute(
                        "SELECT template FROM transactional_email_outbox WHERE user_id = ? AND identity = 'noreply'",
                        (fixture.customer["id"],),
                    ).fetchall()
                }
            finally:
                connection.close()
            self.assertTrue(
                {
                    "deployment_confirmed",
                    "deployment_ready",
                    "deployment_stopped",
                    "deployment_terminated",
                }.issubset(templates)
            )
            fixture.service.transactional_email.process_due(limit=20)
            self.assertGreaterEqual(
                len([m for m in transport.messages if m["From"] == "noreply@coresome.eu"]),
                4,
            )
        finally:
            fixture.close()

    def test_verification_tokens_are_short_lived_and_reset_requests_are_rate_limited(self) -> None:
        fixture = CommercialFixture()
        try:
            invite = fixture.service.admin_create_invite(
                fixture.admin_auth,
                {"email": "pending@coresome.test", "ttl_hours": 2},
            )["invite_code"]
            fixture.service.register(
                {
                    "email": "pending@coresome.test",
                    "display_name": "Pending User",
                    "password": "Pending-Password-42!-Strong",
                    "confirm_password": "Pending-Password-42!-Strong",
                    "invite_code": invite,
                    **fixture.legal_registration_fields(),
                }
            )
            connection = fixture.service.database.connect()
            try:
                token_row = connection.execute(
                    """
                    SELECT t.expires_at, t.created_at
                    FROM account_tokens t JOIN users u ON u.id = t.user_id
                    WHERE u.email = 'pending@coresome.test' AND t.purpose = 'verify_email'
                    ORDER BY t.created_at DESC LIMIT 1
                    """
                ).fetchone()
                self.assertIsNotNone(token_row)
                self.assertGreater(float(token_row["expires_at"]) - float(token_row["created_at"]), 0)
                self.assertEqual(
                    int(float(token_row["expires_at"]) - float(token_row["created_at"])),
                    3600,
                )
            finally:
                connection.close()

            existing = fixture.service.forgot_password({"email": fixture.customer["email"]})
            missing = fixture.service.forgot_password({"email": "missing@coresome.test"})
            self.assertEqual(existing, missing)
            for _ in range(5):
                fixture.service.forgot_password({"email": fixture.customer["email"]})
            connection = fixture.service.database.connect()
            try:
                count = connection.execute(
                    "SELECT count(*) FROM account_tokens WHERE user_id = ? AND purpose = 'reset_password'",
                    (fixture.customer["id"],),
                ).fetchone()[0]
                self.assertLessEqual(int(count), fixture.config["login_max_attempts"])
            finally:
                connection.close()
        finally:
            fixture.close()


if __name__ == "__main__":
    unittest.main()
