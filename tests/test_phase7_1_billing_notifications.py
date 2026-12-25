from __future__ import annotations

import copy
import email
import hashlib
import hmac
import json
import smtplib
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from commercial.balance_notifications import BalanceNotificationManager
from commercial.billing import BillingError, BillingPlatform
from commercial.bnr import BNRService
from commercial.config import DEFAULTS
from commercial.email_delivery import TransactionalEmailService
from commercial.server import CommercialHTTPServer, Handler
from commercial.invoicing import (
    InvoiceProcessor,
    SmartBillClient,
    SmartBillConfig,
    SmartBillError,
)
from coresome.alerting import SMTPConfig
from coresome.database import Database
from tests.test_phase5_billing import BNR_XML, FakeInvoiceClient, FakeRevolut


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"
PDF = b"%PDF-1.4\n% original Coresome invoice\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


class FakePdfResponse:
    def __init__(self, body: bytes, content_type: str = "application/octet-stream") -> None:
        self.body = body
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int = -1) -> bytes:
        return self.body


class CaptureTransport:
    def __init__(self) -> None:
        self.messages: list[email.message.EmailMessage] = []
        self.calls = 0
        self.invoice_calls = 0
        self.failure: BaseException | None = None

    def send(self, message) -> None:
        self.calls += 1
        if "invoice" in str(message.get("Subject", "")).lower():
            self.invoice_calls += 1
        if self.failure is not None:
            raise self.failure
        self.messages.append(message)


class CollectionInvoiceClient(FakeInvoiceClient):
    def __init__(self) -> None:
        super().__init__()
        self.paid = False
        self.status_calls = 0
        self.collection_calls = 0
        self.fail_collection = False

    def invoice_payment_status(self, external_number: str) -> dict:
        self.status_calls += 1
        return {
            "invoice_total_minor": 2250,
            "paid_minor": 2250 if self.paid else 0,
            "unpaid_minor": 0 if self.paid else 2250,
            "paid": self.paid,
            "raw_paid": self.paid,
        }

    def record_invoice_collection(self, external_number: str, *, issue_date: str) -> dict:
        self.collection_calls += 1
        if self.fail_collection:
            raise SmartBillError(
                "collection outcome is uncertain",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
                retryable=True,
            )
        self.paid = True
        return {"provider_reference": "CARD:CORE-0001", "message": ""}


class SmartBillPdfAndCollectionTests(unittest.TestCase):
    def _client(self, opened: list, response=None, error=None):
        def opener(request, timeout=0):
            opened.append((request, timeout))
            if error is not None:
                raise error
            return response

        return SmartBillClient(
            SmartBillConfig(
                base_url="https://ws.smartbill.ro/SBORO/api",
                username="test-user",
                token="test-token",
                company_tax_id="53193948",
                series="CORE",
                tax_name="",
            ),
            opener=opener,
        )

    def test_pdf_request_preserves_leading_zeroes_and_uses_octet_stream(self) -> None:
        opened: list = []
        client = self._client(opened, response=FakePdfResponse(PDF))
        result = client.download_invoice_pdf("CORE-0001")
        self.assertEqual(result, PDF)
        request, timeout = opened[0]
        self.assertIn("number=0001", request.full_url)
        self.assertIn("seriesname=CORE", request.full_url)
        self.assertIn("cif=53193948", request.full_url)
        self.assertEqual(request.get_header("Accept"), "application/octet-stream")
        self.assertNotEqual(request.get_header("Accept"), "application/pdf")
        self.assertGreater(timeout, 0)

    def test_pdf_rejects_html_without_caching_it_as_a_pdf(self) -> None:
        client = self._client(
            [], response=FakePdfResponse(b"<html>upstream error</html>", "text/html")
        )
        with self.assertRaises(SmartBillError) as caught:
            client.download_invoice_pdf("CORE-0001")
        self.assertEqual(caught.exception.code, "PDF_INVALID")
        self.assertTrue(caught.exception.retryable)

    def test_pdf_provider_outage_is_retryable_and_carries_status(self) -> None:
        error = urllib.error.HTTPError(
            "https://ws.smartbill.ro", 503, "unavailable", {}, None
        )
        client = self._client([], error=error)
        with self.assertRaises(SmartBillError) as caught:
            client.download_invoice_pdf("CORE-0001")
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(caught.exception.code, "PDF_TEMPORARY_ERROR")
        self.assertTrue(caught.exception.retryable)

    def test_collection_posts_against_exact_existing_invoice(self) -> None:
        opened: list = []
        response = FakePdfResponse(
            json.dumps({"errorText": "", "id": "collection-1"}).encode(),
            "application/json",
        )
        client = self._client(opened, response=response)
        result = client.record_invoice_collection(
            "CORE-0001", issue_date="2026-12-23"
        )
        self.assertEqual(result["provider_reference"], "collection-1")
        request = opened[0][0]
        self.assertTrue(request.full_url.endswith("/payment"))
        payload = json.loads(request.data.decode())
        self.assertEqual(payload["type"], "Card")
        self.assertTrue(payload["useInvoiceDetails"])
        self.assertEqual(
            payload["invoicesList"], [{"seriesName": "CORE", "number": "0001"}]
        )
        self.assertEqual(payload["companyVatCode"], "53193948")


class BillingPhase71Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.temporary.name) / "commercial.db", MIGRATIONS)
        self.database.migrate()
        self.now = time.time() + 100
        self.revolut = FakeRevolut()
        self.invoice_client = FakeInvoiceClient()
        self.invoice_client.download_invoice_pdf = lambda _number: PDF  # type: ignore[method-assign]
        self.config = {
            "public_origin": "https://coresome.eu",
            "legal_company": copy.deepcopy(DEFAULTS["legal_company"]),
            "billing": {
                **copy.deepcopy(DEFAULTS["billing"]),
                "terms_version": "phase7-test-terms",
                "privacy_version": "phase7-test-privacy",
                "low_balance_threshold_usd": "5.00",
                "minimum_deployment_balance_usd": "1.00",
            },
            "payments": {
                **copy.deepcopy(DEFAULTS["payments"]),
                "enabled": True,
                "checkout_enabled": True,
                "secret_key_file": "unused-in-test",
                "webhook_secret_file": "unused-in-test",
                "api_base_url": "https://merchant.revolut.test",
            },
            "invoicing": {
                **copy.deepcopy(DEFAULTS["invoicing"]),
                "enabled": True,
                "fiscal_gate_approved": True,
                "username_file": "unused-in-test",
                "token_file": "unused-in-test",
                "series": "CORE",
                "pdf_retry_base_seconds": 15,
            },
            "email_delivery": {
                **copy.deepcopy(DEFAULTS["email_delivery"]),
                "enabled": True,
                "public_base_url": "https://coresome.eu",
                "smtp_config_file": "/unused",
            },
        }
        self.bnr = BNRService(
            self.database,
            fetcher=lambda _url: BNR_XML,
            clock=lambda: datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc),
        )
        self.invoices = InvoiceProcessor(
            self.database,
            self.config,
            client=self.invoice_client,
            clock=lambda: self.now,
            bnr=self.bnr,
        )
        self.billing = BillingPlatform(
            self.database,
            self.config,
            bnr=self.bnr,
            revolut=self.revolut,
            invoices=self.invoices,
            clock=lambda: self.now,
        )
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO users(id,email,display_name,password_hash,role,status,
                                  email_verified,created_at,updated_at)
                VALUES ('usr-1','buyer@example.test','Buyer','unused','customer',
                        'APPROVED',1,?,?), ('usr-2','other@example.test','Other',
                        'unused','customer','APPROVED',1,?,?)
                """,
                (self.now, self.now, self.now, self.now),
            )
            connection.execute(
                """
                UPDATE tax_policies
                SET treatment = 'RO_INDIVIDUAL_NON_VAT_OWNER_TEST',
                    status = 'APPROVED', approved_by = 'owner', approved_at = ?,
                    evidence_ref = 'tests', updated_at = ?
                WHERE id = 'ro-draft-accountant-review'
                """,
                (self.now, self.now),
            )
        finally:
            connection.close()

    def tearDown(self) -> None:
        self.database.close()
        self.temporary.cleanup()

    def _complete_purchase(self) -> tuple[dict, dict]:
        payload = {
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
        }
        order = self.billing.create_payment_order(
            "usr-1", payload, idempotency_key="phase7-order"
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        body = json.dumps(
            {"event": "ORDER_COMPLETED", "order_id": provider["id"]},
            separators=(",", ":"),
        ).encode()
        timestamp = str(int(self.now * 1000))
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
        return order, self.invoices.process_due()


class InvoiceDeliveryPhase71Tests(BillingPhase71Fixture):
    def test_original_pdf_is_cached_and_delivered_once_through_outbox(self) -> None:
        _order, result = self._complete_purchase()
        self.assertEqual(result["issued"], 1)
        self.assertEqual(result["pdf_fetched"], 1)
        invoice = self.billing.list_invoices("usr-1")[0]
        self.assertEqual(invoice["number"], "CORE-0001")
        self.assertTrue(invoice["download_available"])
        pdf, filename, digest = self.billing.download_invoice_pdf("usr-1", invoice["id"])
        self.assertEqual(pdf, PDF)
        self.assertEqual(filename, "CORE-0001.pdf")
        self.assertEqual(digest, hashlib.sha256(PDF).hexdigest())
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM transactional_email_outbox WHERE template='invoice_delivery'"
            ).fetchone()
            self.assertEqual(row["recipient_email"], "buyer@example.test")
            self.assertEqual(row["identity"], "billing")
            self.assertEqual(row["reply_to"], "billing@coresome.eu")
            self.assertEqual(row["subject"], "Your Coresome invoice CORE-0001")
            attachment = json.loads(row["attachments_json"])[0]
            self.assertEqual(attachment["filename"], "CORE-0001.pdf")
            self.assertEqual(attachment["kind"], "invoice_pdf")
        finally:
            connection.close()

        transport = CaptureTransport()
        service = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=SMTPConfig(
                host="smtp.example.test",
                port=587,
                from_address="billing@coresome.eu",
                security="starttls",
            ),
            transport=transport,
            clock=lambda: self.now,
            invoice_processor=self.invoices,
        )
        sent = service.process_due()
        self.assertEqual(sent["account_sent"], 1)
        invoice_messages = [
            item
            for item in transport.messages
            if str(item["Subject"]).startswith("Your Coresome invoice")
        ]
        self.assertEqual(len(invoice_messages), 1)
        message = invoice_messages[0]
        self.assertEqual(message["From"], "Coresome Billing <billing@coresome.eu>")
        self.assertEqual(message["Reply-To"], "billing@coresome.eu")
        self.assertEqual(message["Subject"], "Your Coresome invoice CORE-0001")
        text = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Invoice: CORE-0001", text)
        self.assertIn("Credits purchased: $5.00 USD", text)
        self.assertIn("Payment received: 22.50 RON", text)
        self.assertIn("Official BNR USD/RON rate: 4.5000", text)
        self.assertIn("Supplier is not registered for VAT", text)
        attachment = next(message.iter_attachments())
        self.assertEqual(attachment.get_content_type(), "application/pdf")
        self.assertEqual(attachment.get_filename(), "CORE-0001.pdf")
        self.assertEqual(attachment.get_payload(decode=True), PDF)

    def test_pdf_outage_retries_and_recovers_without_another_invoice(self) -> None:
        original = self.invoice_client.download_invoice_pdf

        def fail_download(external_number: str) -> bytes:
            raise SmartBillError(
                "SmartBill unavailable", code="PDF_TEMPORARY_ERROR", retryable=True
            )

        self.invoice_client.download_invoice_pdf = fail_download  # type: ignore[method-assign]
        _order, first = self._complete_purchase()
        self.assertEqual(first["issued"], 1)
        self.assertEqual(first["pdf_fetched"], 0)
        invoice = self.billing.list_invoices("usr-1")[0]
        self.assertEqual(invoice["status"], "ISSUED")
        self.assertEqual(invoice["pdf_status"], "FAILED")
        self.assertFalse(invoice["download_available"])
        with self.assertRaises(BillingError) as caught:
            self.billing.download_invoice_pdf("usr-1", invoice["id"])
        self.assertEqual(caught.exception.code, "INVOICE_PDF_PREPARING")
        self.now += 3600
        self.invoice_client.download_invoice_pdf = original  # type: ignore[method-assign]
        recovered = self.invoices.process_pdf_due()
        self.assertEqual(recovered["fetched"], 1)
        connection = self.database.connect()
        try:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM invoice_records").fetchone()[0], 1
            )
            self.assertEqual(len(self.invoice_client.calls), 1)
        finally:
            connection.close()

    def test_cross_account_download_and_admin_access_audit(self) -> None:
        self._complete_purchase()
        invoice = self.billing.list_invoices("usr-1")[0]
        with self.assertRaises(BillingError) as caught:
            self.billing.download_invoice_pdf("usr-2", invoice["id"])
        self.assertEqual(caught.exception.status, 404)
        data, filename, _digest = self.billing.admin_download_invoice_pdf(
            invoice["id"], actor="admin-1"
        )
        self.assertEqual((data, filename), (PDF, "CORE-0001.pdf"))
        connection = self.database.connect()
        try:
            self.assertIsNotNone(
                connection.execute(
                    "SELECT * FROM audit_events WHERE action='admin.invoice_pdf_downloaded'"
                ).fetchone()
            )
        finally:
            connection.close()

    def test_authenticated_download_is_pdf_with_exact_filename(self) -> None:
        stub = SimpleNamespace(
            authenticate=lambda _session: {
                "user_id": "usr-1",
                "role": "customer",
            },
            invoice_pdf=lambda _auth, invoice_id: (
                PDF,
                "CORE-0001.pdf",
                hashlib.sha256(PDF).hexdigest(),
            ),
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {
                "service": stub,
                "config": {
                    "session_cookie": "coresome_session",
                    "public_origin": "https://coresome.eu",
                    "allowed_origins": [],
                },
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_address[1]}"
                "/api/v1/billing/invoices/inv-1/pdf",
                headers={"Cookie": "coresome_session=test-session"},
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_content_type(), "application/pdf")
                self.assertEqual(
                    response.headers["Content-Disposition"],
                    'attachment; filename="CORE-0001.pdf"',
                )
                self.assertEqual(response.read(), PDF)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_smtp_temporary_failure_retries_after_worker_restart(self) -> None:
        self._complete_purchase()
        transport = CaptureTransport()
        transport.failure = RuntimeError("smtp unavailable")
        smtp = SMTPConfig(
            host="smtp.example.test",
            port=587,
            from_address="billing@coresome.eu",
            security="starttls",
        )
        first = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=smtp,
            transport=transport,
            clock=lambda: self.now,
            invoice_processor=self.invoices,
        )
        self.assertEqual(first.process_due()["account_sent"], 0)
        self.now += 3600
        transport.failure = None
        restarted = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=smtp,
            transport=transport,
            clock=lambda: self.now,
            invoice_processor=self.invoices,
        )
        self.assertEqual(restarted.process_due()["account_sent"], 1)
        self.assertEqual(
            len(
                [
                    item
                    for item in transport.messages
                    if str(item["Subject"]).startswith("Your Coresome invoice")
                ]
            ),
            1,
        )

    def test_ambiguous_smtp_outcome_does_not_retry_automatically(self) -> None:
        self._complete_purchase()
        transport = CaptureTransport()
        transport.failure = smtplib.SMTPServerDisconnected("after DATA")
        smtp = SMTPConfig(
            host="smtp.example.test",
            port=587,
            from_address="billing@coresome.eu",
            security="starttls",
        )
        service = TransactionalEmailService(
            self.database,
            self.config,
            smtp_config=smtp,
            transport=transport,
            clock=lambda: self.now,
            invoice_processor=self.invoices,
        )
        self.assertEqual(service.process_due()["account_sent"], 0)
        self.now += 3600
        transport.failure = None
        self.assertEqual(service.process_due()["account_sent"], 0)
        self.assertEqual(transport.invoice_calls, 1)
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT status, last_error, next_attempt_at FROM transactional_email_outbox "
                "WHERE template='invoice_delivery'"
            ).fetchone()
            self.assertEqual(row["status"], "DELIVERY_UNCERTAIN")
            self.assertTrue(row["last_error"].startswith("DELIVERY_UNCERTAIN"))
            self.assertIsNone(row["next_attempt_at"])
        finally:
            connection.close()

    def test_customer_resend_is_scoped_idempotent_and_rate_limited(self) -> None:
        self._complete_purchase()
        invoice = self.billing.list_invoices("usr-1")[0]
        with self.assertRaises(BillingError) as caught:
            self.billing.resend_invoice("usr-2", invoice["id"])
        self.assertEqual(caught.exception.status, 404)
        self.assertTrue(self.billing.resend_invoice("usr-1", invoice["id"])["queued"])
        with self.assertRaises(BillingError) as caught:
            self.billing.resend_invoice("usr-1", invoice["id"])
        self.assertEqual(caught.exception.status, 429)
        self.now += 901
        self.assertTrue(self.billing.resend_invoice("usr-1", invoice["id"])["queued"])
        connection = self.database.connect()
        try:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM invoice_records").fetchone()[0], 1
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM transactional_email_outbox WHERE template='invoice_delivery'"
                ).fetchone()[0],
                3,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM real_credit_ledger WHERE entry_type='CREDIT_PURCHASE'"
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_unpaid_existing_invoice_records_exactly_one_verified_collection(self) -> None:
        collection_client = CollectionInvoiceClient()
        collection_client.download_invoice_pdf = lambda _number: PDF
        self.invoice_client = collection_client
        self.invoices._client = collection_client
        self.config["invoicing"]["record_collection"] = True
        _order, result = self._complete_purchase()
        self.assertEqual(result["collections_recorded"], 1)
        self.assertEqual(collection_client.collection_calls, 1)
        self.now += 600
        self.invoices.process_collection_due()
        self.assertEqual(collection_client.collection_calls, 1)
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT * FROM invoice_collections").fetchone()
            self.assertEqual(row["status"], "RECORDED")
            self.assertEqual(row["amount_minor"], 2250)
            self.assertEqual(row["provider_reference"], "CARD:CORE-0001")
        finally:
            connection.close()

    def test_ambiguous_collection_is_reconciled_read_only_without_second_post(self) -> None:
        collection_client = CollectionInvoiceClient()
        collection_client.download_invoice_pdf = lambda _number: PDF
        collection_client.fail_collection = True
        self.invoices._client = collection_client
        self.config["invoicing"]["record_collection"] = True
        _order, _result = self._complete_purchase()
        self.assertEqual(collection_client.collection_calls, 1)
        self.now += 600
        self.invoices.process_collection_due()
        self.assertEqual(collection_client.collection_calls, 1)
        self.assertGreater(collection_client.status_calls, 1)
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT * FROM invoice_collections").fetchone()
            self.assertEqual(row["status"], "UNCERTAIN")
            self.assertIn("awaiting SmartBill reconciliation", row["last_error"])
        finally:
            connection.close()


class BalanceNotificationPhase71Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.temporary.name) / "commercial.db", MIGRATIONS)
        self.database.migrate()
        self.now = 1_800_000_000.0
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO users(id,email,display_name,password_hash,role,status,
                                  email_verified,created_at,updated_at)
                VALUES ('usr-bal','buyer@example.test','Buyer','unused','customer',
                        'APPROVED',1,?,?)
                """,
                (self.now, self.now),
            )
            connection.execute(
                """
                INSERT INTO ssh_keys(id,user_id,name,public_key,fingerprint,created_at)
                VALUES ('key-1','usr-bal','test','ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest','fp',?)
                """,
                (self.now,),
            )
            connection.execute(
                """
                INSERT INTO offers(public_id,host_id,model,created_at,updated_at,active)
                VALUES ('offer-1','rig1','Test GPU',?,?,1)
                """,
                (self.now, self.now),
            )
            connection.execute(
                """
                INSERT INTO templates(id,name,description,image,runtime_profile,
                                      qualification,qualified_hosts_json,min_gpu_count,
                                      max_gpu_count,qualification_note,active,
                                      created_at,updated_at)
                VALUES ('tpl-1','Test','Test','image','v3','internal-qualified','["rig1"]',
                        1,1,'test',1,?,?)
                """,
                (self.now, self.now),
            )
        finally:
            connection.close()
        self.manager = BalanceNotificationManager(
            self.database,
            {"low_balance_threshold_usd": "5.00"},
            clock=lambda: self.now,
        )

    def tearDown(self) -> None:
        self.database.close()
        self.temporary.cleanup()

    @staticmethod
    def _snapshot() -> dict:
        return {
            "engine_version": 3,
            "pricing_version": 1,
            "policy_version": 1,
            "model": "Test GPU",
            "currency": "USD",
            "snapshot_at": 1_800_000_000,
            "units": {
                "gpu": "GPU-hour",
                "vcpu": "vCPU",
                "memory": "GiB",
                "storage": "GiB",
                "additional_storage": "GiB-month",
                "hours_per_day": 24,
                "days_per_month": 30,
                "hours_per_month": 720,
            },
            "rates": {
                "gpu_hour_usd": 1.0,
                "additional_storage_gib_month_usd": 36.0,
            },
            "standard_package": {
                "vcpus_per_gpu": 8,
                "nominal_vram_gib_per_gpu": 16,
                "ram_ratio_to_nominal_vram": 1.0,
                "ram_gib_per_gpu": 16,
                "included_storage_gib_per_gpu": 20,
            },
            "minimum_package": {"vcpus_per_gpu": 2, "memory_gib_per_gpu": 8},
            "max_gpus_per_allocation": 2,
            "policy": {"gpu_rental_charged_while_stopped": False},
        }

    def _fund(self, units: int) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                suffix = f"{units}-{time.time_ns()}"
                balance = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger WHERE user_id='usr-bal'"
                    ).fetchone()[0]
                    or 0
                )
                connection.execute(
                    """
                    INSERT INTO real_credit_ledger(
                        id,user_id,entry_type,amount_units,balance_after_units,idempotency_key,
                        description,reference_type,reference_id,metadata_json,
                        created_by,created_at
                    ) VALUES (?, 'usr-bal', 'CREDIT_PURCHASE', ?, ?, ?, 'test',
                              'test','test','{}','test',?)
                    """,
                    (f"ledger-{suffix}", units, balance + units, f"fund-{suffix}", self.now),
                )
        finally:
            connection.close()

    def _consume(self, units: int) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                suffix = f"{units}-{time.time_ns()}"
                balance = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger WHERE user_id='usr-bal'"
                    ).fetchone()[0]
                    or 0
                )
                connection.execute(
                    """
                    INSERT INTO real_credit_ledger(
                        id,user_id,entry_type,amount_units,balance_after_units,idempotency_key,
                        description,reference_type,reference_id,metadata_json,
                        created_by,created_at
                    ) VALUES (?, 'usr-bal', 'GPU_USAGE', ?, ?, ?, 'test',
                              'test','test','{}','test',?)
                    """,
                    (f"usage-{suffix}", -units, balance - units, f"usage-{suffix}", self.now),
                )
        finally:
            connection.close()

    def _deployment(self, status: str = "READY") -> None:
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT OR REPLACE INTO deployments(
                    id,user_id,offer_public_id,host_id,model,template_id,name,
                    gpu_count,vcpus,memory_mb,storage_gb,image,ssh_key_id,
                    status,infra_idempotency_key,pricing_json,created_at,updated_at,
                    funding_mode
                ) VALUES ('dep-1','usr-bal','offer-1','rig1','Test GPU','tpl-1','Test instance',
                          1,8,16384,20,'image','key-1',?,?,?,?,?,'REAL')
                """,
                (status, f"idem-{status}-{time.time_ns()}", json.dumps(self._snapshot()), self.now, self.now),
            )
        finally:
            connection.close()

    def _notifications(self) -> list[dict]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM billing_notification_events ORDER BY created_at, id"
            ).fetchall()
            return [dict(row) | {"payload": json.loads(row["payload_json"])} for row in rows]
        finally:
            connection.close()

    def test_idle_purchase_balances_never_warn(self) -> None:
        for units in (500_000_000, 200_000_000, 0):
            self.manager.evaluate_user("usr-bal")
            self.assertEqual(self._notifications(), [])
            if units:
                self._fund(units)
        for _ in range(3):
            result = self.manager.evaluate_user("usr-bal")
            self.assertFalse(result["low_balance"])
            self.assertIsNone(result["estimated_remaining_seconds"])
        self.assertEqual(self._notifications(), [])

    def test_crossing_below_five_during_usage_notifies_once_per_episode(self) -> None:
        self._fund(600_000_000)
        self._deployment()
        self.manager.evaluate_user("usr-bal")
        self.assertEqual(self._notifications(), [])
        self._consume(110_000_000)
        first = self.manager.evaluate_user("usr-bal")
        second = self.manager.evaluate_user("usr-bal")
        self.assertTrue(first["low_balance"])
        self.assertTrue(second["low_balance"])
        rows = self._notifications()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "LOW_BALANCE")
        self.assertEqual(rows[0]["identity"], "billing")
        self.assertEqual(rows[0]["payload"]["warning_level"], "LOW")

    def test_runtime_thresholds_send_highest_priority_only(self) -> None:
        self._fund(800_000_000)
        self._deployment()
        self.manager.evaluate_user("usr-bal")
        self._consume(720_000_000)
        result = self.manager.evaluate_user("usr-bal")
        self.assertEqual(result["current_level"], "CRITICAL")
        rows = self._notifications()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["payload"]["warning_level"], "CRITICAL")
        self.assertIn("minutes", rows[0]["payload"]["estimated_runtime"])

    def test_early_warning_crosses_at_three_hours_and_escalates_once(self) -> None:
        self._fund(800_000_000)
        self._deployment()
        self.manager.evaluate_user("usr-bal")
        self._consume(550_000_000)
        early = self.manager.evaluate_user("usr-bal")
        self.assertEqual(early["current_level"], "EARLY")
        self.now += 60
        self._consume(150_000_000)
        critical = self.manager.evaluate_user("usr-bal")
        self.assertEqual(critical["current_level"], "CRITICAL")
        rows = self._notifications()
        self.assertEqual(
            [row["payload"]["warning_level"] for row in rows],
            ["EARLY", "CRITICAL"],
        )

    def test_storage_only_usage_is_forecasted(self) -> None:
        self._fund(800_000_000)
        self._deployment("STOPPED")
        self.manager.evaluate_user("usr-bal")
        self._consume(720_000_000)
        result = self.manager.evaluate_user("usr-bal")
        self.assertEqual(result["current_level"], "CRITICAL")
        self.assertIsNotNone(result["estimated_remaining_seconds"])
        self.assertTrue(any("Retained encrypted storage" in item for item in result["resources"]))

    def test_topup_rearms_without_purchase_triggered_warning(self) -> None:
        self._fund(600_000_000)
        self._deployment()
        self.manager.evaluate_user("usr-bal")
        self._consume(110_000_000)
        self.manager.evaluate_user("usr-bal")
        self.assertEqual(len(self._notifications()), 1)
        self._fund(1_000_000_000)
        self.manager.rearm_after_topup("usr-bal")
        self.manager.evaluate_user("usr-bal")
        self.assertEqual(len(self._notifications()), 1)
        self._consume(1_000_000_000)
        self.manager.evaluate_user("usr-bal")
        self.assertEqual(len(self._notifications()), 2)

    def test_termination_clears_stale_idle_warning_state(self) -> None:
        self._fund(400_000_000)
        self._deployment("STOPPED")
        self.manager.evaluate_user("usr-bal")
        connection = self.database.connect()
        try:
            connection.execute("UPDATE deployments SET status='TERMINATED' WHERE id='dep-1'")
        finally:
            connection.close()
        result = self.manager.evaluate_user("usr-bal")
        self.assertFalse(result["low_balance"])
        self.assertEqual(result["current_level"], "NONE")

    def test_promotional_expiry_limits_forecast(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO promotion_campaigns(
                        id,name,notes,enabled,credit_units,
                        invitation_expires_days,credit_expires_days,
                        max_invitations,max_redemptions,max_face_value_units,
                        created_by,created_at,updated_at,enabled_at
                    ) VALUES ('campaign','Billing fixture','',1,1000000000,
                              30,30,1,1,1000000000,'test',?,?,?)
                    """,
                    (self.now, self.now, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO promotional_credit_grants(
                        id,user_id,invitation_hash,campaign_id,initial_units,expires_at,
                        created_at
                    ) VALUES ('grant-1','usr-bal','invitehash','campaign',1000000000,?,?)
                    """,
                    (self.now + 1800, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO promotional_credit_ledger(
                        id,grant_id,user_id,entry_type,amount_units,balance_after_units,
                        idempotency_key,description,metadata_json,created_by,created_at
                    ) VALUES ('promo-1','grant-1','usr-bal','GRANT',1000000000,1000000000,
                              'promo-grant','test','{}','test',?)
                    """,
                    (self.now,),
                )
        finally:
            connection.close()
        self._deployment()
        result = self.manager.evaluate_user("usr-bal")
        self.assertEqual(result["estimated_remaining_seconds"], 1800)
        self.assertEqual(result["current_level"], "CRITICAL")

    def test_worker_restart_and_concurrent_evaluation_do_not_duplicate(self) -> None:
        self._fund(800_000_000)
        self._deployment()
        self.manager.evaluate_user("usr-bal")
        self._consume(720_000_000)
        errors: list[BaseException] = []

        def run() -> None:
            try:
                BalanceNotificationManager(
                    self.database,
                    {"low_balance_threshold_usd": "5.00"},
                    clock=lambda: self.now,
                ).evaluate_user("usr-bal")
            except BaseException as error:
                errors.append(error)

        threads = [threading.Thread(target=run) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self._notifications()), 1)


if __name__ == "__main__":
    unittest.main()
