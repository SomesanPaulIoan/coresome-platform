from __future__ import annotations

import copy
import hashlib
import hmac
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

from commercial.billing import BillingError, BillingPlatform
from commercial.bnr import BNRService
from commercial.config import DEFAULTS, load_config
from commercial.invoicing import (
    InvoiceProcessor,
    IssuedInvoice,
    SmartBillClient,
    SmartBillConfig,
    _exact_json,
)
from commercial.revolut import RevolutClient, RevolutConfig, verify_webhook_signature
from commercial.server import CommercialHTTPServer, Handler
from commercial.service import ServiceError
from coresome.database import Database
from tests.test_commercial_platform import CommercialFixture


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "commercial" / "migrations"

BNR_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<DataSet xmlns="http://www.bnr.ro/xsd"><Body><Cube date="2026-12-20">
<Rate currency="USD">4.5000</Rate></Cube></Body></DataSet>"""


class FakeRevolut:
    def __init__(self) -> None:
        self.config = RevolutConfig(
            base_url="https://merchant.revolut.test",
            secret_key="sk_test_only",
            webhook_secret="whsec_test_only",
            api_version="2025-12-04",
        )
        self.orders: dict[str, dict] = {}
        self.by_reference: dict[str, str] = {}
        self.disputes: dict[str, dict] = {}
        self.refund_state = "pending"
        self.counter = 0

    def create_order(self, *, amount_minor: int, currency: str, description: str, redirect_url: str, customer_name: str, customer_email: str, merchant_reference: str, expire_pending_after: str = "") -> dict:
        self.counter += 1
        order_id = f"rev-{self.counter}"
        order = {
            "id": order_id,
            "amount": amount_minor,
            "outstanding_amount": amount_minor,
            "refunded_amount": 0,
            "currency": currency,
            "state": "pending",
            "checkout_url": f"https://checkout.revolut.test/{order_id}",
            "redirect_url": redirect_url,
            "description": description,
            "customer": {"full_name": customer_name, "email": customer_email},
            "merchant_order_data": {"reference": merchant_reference},
            "expire_pending_after": expire_pending_after,
        }
        self.orders[order_id] = order
        self.by_reference[merchant_reference] = order_id
        return copy.deepcopy(order)

    def get_order(self, order_id: str) -> dict:
        return copy.deepcopy(self.orders[order_id])

    def find_order_by_reference(self, reference: str) -> dict | None:
        order_id = self.by_reference.get(reference)
        return copy.deepcopy(self.orders[order_id]) if order_id else None

    def cancel_order(self, order_id: str) -> dict:
        self.orders[order_id]["state"] = "cancelled"
        return copy.deepcopy(self.orders[order_id])

    def refund_order(self, order_id: str, *, amount_minor: int, currency: str, idempotency_key: str, description: str) -> dict:
        refund_id = f"refund-{order_id}-{amount_minor}"
        order = self.orders.get(refund_id)
        if order is None:
            order = {
                "id": refund_id,
                "type": "refund",
                "related_order_id": order_id,
                "amount": amount_minor,
                "currency": currency,
                "state": self.refund_state,
                "description": description,
            }
            self.orders[refund_id] = order
        return copy.deepcopy(order)

    def get_dispute(self, dispute_id: str) -> dict:
        return copy.deepcopy(self.disputes[dispute_id])

    def list_disputes(self, *, limit: int = 100) -> list[dict]:
        return [copy.deepcopy(item) for item in list(self.disputes.values())[:limit]]


class FakeInvoiceClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.counter = 0

    def create_invoice(self, *, client: dict, lines: list[dict], currency: str, order_reference: str, exchange_rate: str | None = None) -> IssuedInvoice:
        self.calls.append({"client": client, "lines": lines, "currency": currency, "reference": order_reference, "exchange_rate": exchange_rate})
        self.counter += 1
        return IssuedInvoice(
            external_id=f"sb-{self.counter}",
            number=f"CORE-{self.counter:04d}",
            series="CORE",
            pdf_url=f"https://ws.smartbill.test/invoice/CORE-{self.counter:04d}",
        )

    def download_invoice_pdf(self, external_number: str) -> bytes:
        return b"%PDF-1.4\n% synthetic coresome invoice\n%%EOF\n"

    def verify_existing_invoice(self, external_number: str, *, expected_total_minor: int) -> IssuedInvoice:
        self.calls.append({"verify": external_number, "total_minor": expected_total_minor})
        return IssuedInvoice(
            external_id="sb-reconciled",
            number=external_number,
            series=external_number.split("-", 1)[0],
            pdf_url="https://ws.smartbill.test/invoice/reconciled",
        )


class Phase5BillingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temporary.name) / "commercial.db"
        self.database = Database(self.db_path, MIGRATIONS)
        self.database.migrate()
        self.now = time.time() + 1
        self.revolut = FakeRevolut()
        self.invoice_client = FakeInvoiceClient()
        self.config = {
            "public_origin": "https://coresome.eu",
            "legal_company": copy.deepcopy(DEFAULTS["legal_company"]),
            "billing": {
                **copy.deepcopy(DEFAULTS["billing"]),
                "terms_version": "phase5-test-terms-1",
                "privacy_version": "phase5-test-privacy-1",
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
            },
        }
        self.bnr = BNRService(
            self.database,
            fetcher=lambda _url: BNR_XML,
            clock=lambda: datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc),
        )
        self.invoices = InvoiceProcessor(
            self.database,
            self.config,
            client=self.invoice_client,
            clock=lambda: self.now,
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
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, created_at, updated_at
                    ) VALUES ('usr-1', 'buyer@example.test', 'Buyer', 'unused',
                              'customer', 'APPROVED', 1, ?, ?)
                    """, (self.now, self.now)
                )
                connection.execute(
                    """
                    UPDATE tax_policies
                    SET treatment = 'ZERO_RATE_TEST_POLICY', status = 'APPROVED',
                        approved_by = 'test-accountant', approved_at = ?,
                        evidence_ref = 'tests/test_phase5_billing.py', updated_at = ?
                    WHERE id = 'ro-draft-accountant-review'
                    """,
                    (self.now, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO tax_policies(
                        id, version, country_code, customer_type, vat_registered,
                        treatment, rate_basis_points, tax_inclusive, reverse_charge,
                        invoice_note, status, approved_by, approved_at, evidence_ref,
                        revolut_currency_ready, smartbill_currency_ready,
                        created_at, updated_at
                    ) VALUES
                    ('us-test-approved', 1, 'US', 'BUSINESS', 'ANY', 'US_TEST_POLICY',
                     0, 0, 0, 'Synthetic automated test policy only.', 'APPROVED',
                     'test-accountant', ?, 'tests/test_phase5_billing.py',
                     1, 1, ?, ?)
                    """,
                    (self.now, self.now, self.now),
                )
        finally:
            connection.close()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _profile(self, country: str = "RO", account_type: str = " BUSINESS".strip()) -> dict:
        if country == "RO":
            return {
                "account_type": account_type,
                "full_name": "Ana Popescu",
                "legal_company_name": "Client Test SRL",
                "billing_email": "billing@client.example",
                "country_code": "RO",
                "region": "Bistrița-Năsăud",
                "city": "Bistrița",
                "postal_code": "420000",
                "address_line1": "Str. Test nr. 1",
                "address_line2": "",
                "tax_id": "12345678",
                "vat_id": "",
                "trade_registry_number": "J01/1/2026",
            }
        return {
            "account_type": "BUSINESS",
            "full_name": "John Buyer",
            "legal_company_name": "Buyer LLC",
            "billing_email": "billing@buyer.example",
            "country_code": "US",
            "region": "California",
            "city": "San Francisco",
            "postal_code": "94107",
            "address_line1": "1 Market St",
            "address_line2": "",
            "tax_id": "US-TAX-1",
            "vat_id": "",
        }

    def _payment_payload(self, country: str = "RO") -> dict:
        return {
            "credit_amount_usd": "50.00",
            "billing_profile": self._profile(country),
            "accept_terms": True,
            "acknowledge_privacy": True,
            "terms_version": "phase5-test-terms-1",
            "privacy_version": "phase5-test-privacy-1",
        }

    def _order_id(self, order: dict) -> str:
        return str(order["id"])

    def _webhook(self, order: dict, event: str = "ORDER_COMPLETED") -> None:
        self._webhook_payload(
            {"event": event, "order_id": order["provider_order_id"]}
        )

    def _webhook_payload(self, payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        timestamp = str(int(self.now * 1000))
        digest = hmac.new(
            self.revolut.config.webhook_secret.encode(),
            b"v1." + timestamp.encode() + b"." + body,
            hashlib.sha256,
        ).hexdigest()
        headers = {
            "Revolut-Signature": f"v1={digest}",
            "Revolut-Request-Timestamp": timestamp,
        }
        self.billing.handle_webhook(body, headers)

    def test_romanian_quote_uses_bnr_rate_and_order_quote_is_immutable(self) -> None:
        quote = self.billing.quote({"credit_amount_usd": "50.00", "billing_profile": self._profile("RO")})
        self.assertEqual(quote["checkout_currency"], "RON")
        self.assertEqual(quote["checkout_total"], "225.00")
        self.assertEqual(quote["exchange_rate"], "4.5000")
        order = self.billing.create_payment_order("usr-1", self._payment_payload("RO"), idempotency_key="ro-order-1")
        replay = self.billing.create_payment_order("usr-1", self._payment_payload("RO"), idempotency_key="ro-order-1")
        self.assertEqual(order["id"], replay["id"])
        self.assertEqual(order["checkout_total"], "225.00")
        self.assertEqual(order["exchange_rate"], "4.5000")
        provider_order = self.revolut.orders[order["provider_order_id"]]
        self.assertTrue(
            provider_order["redirect_url"].startswith(
                "https://coresome.eu/dashboard/billing?payment=return&order="
            )
        )
        options = self.billing.payment_options()
        self.assertEqual(
            options["return_url"],
            "https://coresome.eu/dashboard/billing?payment=return",
        )
        self.assertEqual(
            options["cancel_url"],
            "https://coresome.eu/dashboard/billing?payment=cancelled",
        )
        self.assertEqual(
            options["webhook_url"],
            "https://coresome.eu/api/v1/payments/revolut/webhook",
        )
        connection = self.database.connect()
        try:
            with self.assertRaises(Exception):
                connection.execute("UPDATE payment_orders SET checkout_total_minor = 1 WHERE id = ?", (order["id"],))
        finally:
            connection.close()

    def test_international_quote_uses_usd_for_any_country(self) -> None:
        quote = self.billing.quote({"credit_amount_usd": "50.00", "billing_profile": self._profile("US")})
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertEqual(quote["checkout_total"], "50.00")
        gb_quote = self.billing.quote(
            {
                "credit_amount_usd": "50.00",
                "billing_profile": {
                    **self._profile("US"),
                    "country_code": "GB",
                    "region": "Greater London",
                    "postal_code": "SW1A 1AA",
                },
            }
        )
        self.assertEqual(gb_quote["checkout_currency"], "USD")
        self.assertEqual(gb_quote["checkout_total"], "50.00")

    def test_romanian_region_and_postal_validation(self) -> None:
        with self.assertRaises(BillingError) as caught:
            self.billing.save_billing_profile("usr-1", {**self._profile("RO"), "region": "Invalid County"})
        self.assertEqual(caught.exception.code, "INVALID_REGION")
        with self.assertRaises(BillingError) as caught:
            self.billing.save_billing_profile("usr-1", {**self._profile("RO"), "postal_code": "12"})
        self.assertEqual(caught.exception.code, "INVALID_POSTAL_CODE")

    def test_bnr_unavailability_disables_romanian_quotes_without_estimation(self) -> None:
        self.bnr.fetcher = lambda _url: (_ for _ in ()).throw(__import__("commercial.bnr", fromlist=["BNRUnavailable"]).BNRUnavailable("down"))
        with self.assertRaises(BillingError) as caught:
            self.billing.quote({"credit_amount_usd": "50.00", "billing_profile": self._profile("RO")})
        self.assertEqual(caught.exception.code, "BNR_RATE_UNAVAILABLE")

    def test_verified_webhook_credits_exactly_once_and_issues_one_invoice(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("RO"), idempotency_key="payment-1")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self._webhook(order)
        self._webhook(order)
        completed = self.billing.get_order("usr-1", order["id"])
        self.assertEqual(completed["status"], "COMPLETED")
        connection = self.database.connect()
        try:
            entries = connection.execute("SELECT * FROM real_credit_ledger WHERE user_id = 'usr-1'").fetchall()
            self.assertEqual(len(entries), 1)
            self.assertEqual(int(entries[0]["amount_units"]), 5_000_000_000)
            retired = connection.execute(
                "SELECT count(*) FROM sqlite_master "
                "WHERE type = 'table' AND name = 'credit_accounts'"
            ).fetchone()[0]
            self.assertEqual(retired, 0)
        finally:
            connection.close()
        first = self.invoices.process_due()
        second = self.invoices.process_due()
        self.assertEqual(first["issued"], 1)
        self.assertEqual(second["issued"], 0)
        self.assertEqual(len(self.invoice_client.calls), 1)
        invoices = self.billing.list_invoices("usr-1")
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0]["number"], "CORE-0001")
        pdf, filename, digest = self.billing.download_invoice_pdf("usr-1", invoices[0]["id"])
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertEqual(filename, "CORE-0001.pdf")
        self.assertEqual(len(digest), 64)

    def test_http_webhook_requires_signature_not_browser_session_or_origin(self) -> None:
        from types import SimpleNamespace

        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("RO"), idempotency_key="http-webhook"
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        body = json.dumps(
            {"event": "ORDER_COMPLETED", "order_id": provider["id"]},
            separators=(",", ":"),
        ).encode()
        timestamp = str(int(self.now * 1000))
        digest = hmac.new(
            self.revolut.config.webhook_secret.encode(),
            b"v1." + timestamp.encode() + b"." + body,
            hashlib.sha256,
        ).hexdigest()
        def handle_webhook(raw, headers):
            try:
                self.billing.handle_webhook(raw, headers)
            except BillingError as error:
                raise ServiceError(
                    error.status, error.code, str(error), error.details
                ) from error

        stub = SimpleNamespace(
            handle_revolut_webhook=handle_webhook
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": stub, "config": {"payments": {"webhook_path": "/api/v1/payments/revolut/webhook"}}},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/api/v1/payments/revolut/webhook"
            invalid = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Revolut-Signature": "v1=bad",
                    "Revolut-Request-Timestamp": timestamp,
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(invalid, timeout=5)
            self.assertEqual(caught.exception.code, 401)
            valid = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Revolut-Signature": f"v1={digest}",
                    "Revolut-Request-Timestamp": timestamp,
                },
                method="POST",
            )
            with urllib.request.urlopen(valid, timeout=5) as response:
                self.assertEqual(response.status, 204)
            self.assertEqual(self.billing.get_order("usr-1", order["id"])["status"], "COMPLETED")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_invalid_signature_and_amount_mismatch_never_credit(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("RO"), idempotency_key="payment-mismatch")
        self.revolut.orders[order["provider_order_id"]]["state"] = "completed"
        self.revolut.orders[order["provider_order_id"]]["amount"] += 1
        with self.assertRaises(BillingError) as caught:
            self.billing.reconcile_order(order["id"])
        self.assertEqual(caught.exception.code, "PAYMENT_AMOUNT_MISMATCH")
        with self.assertRaises(BillingError) as caught:
            self.billing.handle_webhook(b"{}", {"Revolut-Signature": "v1=bad", "Revolut-Request-Timestamp": "1"})
        self.assertEqual(caught.exception.status, 401)
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT count(*) FROM real_credit_ledger").fetchone()[0], 0)
        finally:
            connection.close()

    def test_unconfigured_webhook_fails_closed_with_503(self) -> None:
        platform = BillingPlatform(
            self.database,
            self.config,
            bnr=self.bnr,
            revolut=None,
            invoices=self.invoices,
            clock=lambda: self.now,
        )
        with self.assertRaises(BillingError) as caught:
            platform.handle_webhook(b"{}", {})
        self.assertEqual(caught.exception.status, 503)
        self.assertEqual(caught.exception.code, "WEBHOOK_NOT_CONFIGURED")

    def test_concurrent_reconciliation_and_refund_reconcile_once(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("US"), idempotency_key="payment-concurrent")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        outcomes: list[str] = []

        def reconcile() -> None:
            try:
                outcomes.append(self.billing.reconcile_order(order["id"])["status"])
            except Exception as error:
                outcomes.append(type(error).__name__)

        threads = [threading.Thread(target=reconcile) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertTrue(all(item in {"COMPLETED", "REFUNDED"} for item in outcomes), outcomes)
        connection = self.database.connect()
        try:
            entries = connection.execute("SELECT entry_type, amount_units FROM real_credit_ledger ORDER BY created_at").fetchall()
            self.assertEqual(len(entries), 1)
            purchase = int(entries[0]["amount_units"])
        finally:
            connection.close()

        provider["refunded_amount"] = provider["amount"]
        refunded = self.billing.reconcile_order(order["id"])
        refunded_again = self.billing.reconcile_order(order["id"])
        self.assertEqual(refunded["status"], "REFUNDED")
        self.assertEqual(refunded_again["status"], "REFUNDED")
        connection = self.database.connect()
        try:
            balance = connection.execute("SELECT SUM(amount_units) FROM real_credit_ledger WHERE user_id = 'usr-1'").fetchone()[0]
            self.assertEqual(int(balance), 0)
            refunds = connection.execute("SELECT count(*) FROM real_credit_ledger WHERE entry_type = 'REFUND'").fetchone()[0]
            self.assertEqual(refunds, 1)
            notifications = connection.execute(
                "SELECT identity FROM billing_notification_events WHERE kind = 'REFUND_CONFIRMED'"
            ).fetchall()
            self.assertEqual(len(notifications), 1)
            self.assertEqual(notifications[0]["identity"], "billing")
        finally:
            connection.close()

    def test_completed_order_is_not_regressed_by_late_cancel_and_usage_is_exact(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("RO"), idempotency_key="payment-order-state")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        provider["state"] = "cancelled"
        late = self.billing.reconcile_order(order["id"])
        self.assertEqual(late["status"], "COMPLETED")
        self.assertEqual(self.billing.real_balance_usd(self.database.connect(), "usr-1"), Decimal("50"))

    def test_refund_is_idempotent_and_ledger_reconciles_after_provider_completion(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("US"), idempotency_key="payment-refund")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        refund = self.billing.refund_payment_order(
            order["id"],
            amount_minor=provider["amount"],
            reason="Customer refund approved in synthetic test",
            idempotency_key="refund-test-0001",
            actor="admin-test",
        )
        self.assertEqual(refund["status"], "PENDING")
        provider["refunded_amount"] = provider["amount"]
        self.revolut.orders[refund["provider_refund_id"]]["state"] = "completed"
        self.billing._reconcile_refunds()
        self.billing._reconcile_refunds()
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT SUM(amount_units) FROM real_credit_ledger").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT count(*) FROM real_credit_ledger WHERE entry_type = 'REFUND'").fetchone()[0], 1)
        finally:
            connection.close()

    def test_lost_dispute_debits_and_won_dispute_reverses_once(self) -> None:
        order = self.billing.create_payment_order("usr-1", self._payment_payload("US"), idempotency_key="payment-dispute")
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        dispute = {
            "id": "dispute-1",
            "state": "lost",
            "amount": provider["amount"],
            "currency": provider["currency"],
            "reason_description": "Synthetic chargeback",
            "payment": {"order_id": provider["id"]},
        }
        self.billing._reconcile_dispute(dispute, actor="test")
        self.billing._reconcile_dispute(dispute, actor="test")
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT SUM(amount_units) FROM real_credit_ledger WHERE user_id='usr-1'").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT status FROM payment_orders WHERE id=?", (order["id"],)).fetchone()[0], "CHARGEBACK")
            resolved = connection.execute(
                "SELECT identity FROM billing_notification_events WHERE kind = 'CHARGEBACK_RESOLVED'"
            ).fetchall()
            self.assertEqual(len(resolved), 1)
            self.assertEqual(resolved[0]["identity"], "billing")
        finally:
            connection.close()
        dispute["state"] = "won"
        self.billing._reconcile_dispute(dispute, actor="test")
        self.billing._reconcile_dispute(dispute, actor="test")
        connection = self.database.connect()
        try:
            self.assertEqual(connection.execute("SELECT SUM(amount_units) FROM real_credit_ledger WHERE user_id='usr-1'").fetchone()[0], 5_000_000_000)
            self.assertEqual(connection.execute("SELECT count(*) FROM real_credit_ledger WHERE entry_type='REVERSAL'").fetchone()[0], 1)
        finally:
            connection.close()

    def test_payment_failure_and_chargeback_opening_notifications(self) -> None:
        failed_order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="payment-failure-notify"
        )
        failed_provider = self.revolut.orders[failed_order["provider_order_id"]]
        failed_provider["state"] = "failed"
        self.billing.reconcile_order(failed_order["id"])
        self.billing.reconcile_order(failed_order["id"])

        disputed_order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="payment-dispute-open-notify"
        )
        disputed_provider = self.revolut.orders[disputed_order["provider_order_id"]]
        disputed_provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(disputed_order["id"])
        dispute = {
            "id": "dispute-open-notify",
            "state": "needs_response",
            "amount": disputed_provider["amount"],
            "currency": disputed_provider["currency"],
            "reason_description": "Synthetic dispute",
            "payment": {"order_id": disputed_provider["id"]},
        }
        self.billing._reconcile_dispute(dispute, actor="test")
        self.billing._reconcile_dispute(dispute, actor="test")
        connection = self.database.connect()
        try:
            failed = connection.execute(
                "SELECT identity FROM billing_notification_events WHERE kind = 'PAYMENT_FAILED'"
            ).fetchall()
            opened = connection.execute(
                "SELECT identity FROM billing_notification_events WHERE kind = 'CHARGEBACK_OPENED'"
            ).fetchall()
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0]["identity"], "billing")
            self.assertEqual(len(opened), 1)
            self.assertEqual(opened[0]["identity"], "billing")
        finally:
            connection.close()

    def test_manual_adjustment_and_accounting_exports_are_append_only(self) -> None:
        first = self.billing.manual_adjust_real_credit(
            "usr-1",
            amount_usd="12.34567890",
            entry_type="ADMIN_ADJUSTMENT",
            reason="Synthetic goodwill credit for test",
            actor="admin-test",
            idempotency_key="promo-adjustment-1",
        )
        replay = self.billing.manual_adjust_real_credit(
            "usr-1",
            amount_usd="12.34567890",
            entry_type="ADMIN_ADJUSTMENT",
            reason="Synthetic goodwill credit for test",
            actor="admin-test",
            idempotency_key="promo-adjustment-1",
        )
        self.assertTrue(first["created"])
        self.assertFalse(replay["created"])
        self.assertEqual(first["balance_usd"], "12.34567890")
        filename, payload = self.billing.export_financial_csv("ledger")
        self.assertTrue(filename.startswith("coresome-ledger-"))
        text = payload.decode("utf-8")
        self.assertIn("12.34567890", text)
        self.assertNotIn("sk_test", text)
        self.assertNotIn("whsec", text)
        overview = self.billing.admin_financial_overview(gpu_inventory=[])
        self.assertEqual(len(overview["adjustments"]), 1)
        self.assertEqual(overview["adjustments"][0]["entry_type"], "ADMIN_ADJUSTMENT")
        self.assertTrue(overview["reconciliation"]["ok"])
        with self.assertRaises(BillingError) as raised:
            self.billing.manual_adjust_real_credit(
                "usr-1",
                amount_usd="10.00",
                entry_type="PROMOTIONAL_CREDIT",
                reason="Must use the isolated promotional ledger",
                actor="admin-test",
                idempotency_key="promo-adjustment-rejected",
            )
        self.assertEqual(raised.exception.code, "INVALID_ADJUSTMENT_TYPE")

    def test_financial_administration_requires_mfa_and_exports_are_audited(self) -> None:
        fixture = CommercialFixture()
        try:
            with self.assertRaises(ServiceError) as caught:
                fixture.service.admin_financial_overview(fixture.admin_auth)
            self.assertEqual(caught.exception.code, "ADMIN_MFA_REQUIRED")
            connection = fixture.service._connection()
            try:
                connection.execute(
                    "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                    (time.time(), fixture.admin["id"]),
                )
            finally:
                connection.close()
            overview = fixture.service.admin_financial_overview(fixture.admin_auth)
            self.assertIn("revenue", overview)
            filename, payload = fixture.service.admin_financial_export(
                fixture.admin_auth, "balances"
            )
            self.assertTrue(filename.endswith(".csv"))
            self.assertIn(b"real_credit_balance_usd", payload)
            connection = fixture.service._connection()
            try:
                action = connection.execute(
                    "SELECT action FROM audit_events WHERE action = 'admin.financial_export' ORDER BY id DESC LIMIT 1"
                ).fetchone()
                self.assertEqual(action[0], "admin.financial_export")
            finally:
                connection.close()
        finally:
            fixture.close()

    def test_admin_financial_overview_serializes_database_decimal_aggregates(self) -> None:
        self.billing.create_payment_order(
            "usr-1",
            self._payment_payload("RO"),
            idempotency_key="decimal-overview-order",
        )
        original_connect = self.database.connect

        class DecimalCursor:
            def __init__(self, cursor: object) -> None:
                self.cursor = cursor

            def fetchall(self) -> list[dict[str, object]]:
                rows = self.cursor.fetchall()
                return [
                    {
                        "status": row["status"],
                        "count": int(row["count"]),
                        # PostgreSQL SUM(bigint) produces numeric/Decimal even
                        # though SQLite returns an integer for the same query.
                        "amount_minor": Decimal(int(row["amount_minor"])),
                    }
                    for row in rows
                ]

        class ConnectionProxy:
            def __init__(self, connection: object) -> None:
                self.connection = connection

            def __getattr__(self, name: str) -> object:
                return getattr(self.connection, name)

            def execute(self, sql: str, params: object = ()) -> object:
                cursor = self.connection.execute(sql, params)
                if "SELECT status, count(*) AS count" in sql:
                    return DecimalCursor(cursor)
                return cursor

        with mock.patch.object(
            self.database,
            "connect",
            side_effect=lambda: ConnectionProxy(original_connect()),
        ):
            overview = self.billing.admin_financial_overview(gpu_inventory=[])

        statuses = overview["payment_statuses"]
        self.assertEqual(len(statuses), 1)
        self.assertIsInstance(statuses[0]["count"], int)
        self.assertIsInstance(statuses[0]["amount_minor"], int)
        json.dumps(overview)

    def test_quote_token_preserves_exact_bnr_quote_and_rejects_tampering(self) -> None:
        profile = self._profile("RO")
        quote = self.billing.quote(
            {"credit_amount_usd": "50.00", "billing_profile": profile},
            user_id="usr-1",
        )
        token = quote["quote_token"]
        self.assertTrue(token)
        self.bnr.current_usd_ron = lambda: __import__(
            "commercial.bnr", fromlist=["BNRRate"]
        ).BNRRate(
            currency="USD",
            publication_date="2026-12-20",
            rate=Decimal("5.0000"),
            rate_units=500_000_000,
            source_url="https://curs.bnr.ro/nbrfxrates.xml",
            retrieved_at=self.now,
            response_sha256="0" * 64,
        )
        payload = {**self._payment_payload("RO"), "quote_token": token}
        order = self.billing.create_payment_order("usr-1", payload, idempotency_key="signed-quote-1")
        self.assertEqual(order["checkout_total"], "225.00")
        self.assertEqual(order["exchange_rate"], "4.5000")
        self.assertEqual(
            self.revolut.orders[order["provider_order_id"]]["expire_pending_after"],
            "PT1800S",
        )
        replay = self.billing.create_payment_order(
            "usr-1", payload, idempotency_key="signed-quote-different-key"
        )
        self.assertEqual(replay["id"], order["id"])
        with self.assertRaises(BillingError) as caught:
            self.billing.create_payment_order(
                "usr-1",
                {**payload, "quote_token": token[:-1] + ("A" if token[-1] != "A" else "B")},
                idempotency_key="signed-quote-tampered",
            )
        self.assertEqual(caught.exception.code, "INVALID_QUOTE_TOKEN")
        with self.assertRaises(BillingError) as caught:
            self.billing.create_payment_order(
                "usr-1",
                {**payload, "billing_profile": {**profile, "city": "Cluj-Napoca"}},
                idempotency_key="signed-quote-profile-change",
            )
        self.assertEqual(caught.exception.code, "QUOTE_PROFILE_CHANGED")

    def test_provider_creation_lock_prevents_parallel_duplicate_orders(self) -> None:
        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="locked-provider-order"
        )
        connection = self.database.connect()
        try:
            connection.execute(
                "UPDATE payment_orders SET provider_order_id = NULL, provider_checkout_url = NULL, "
                "provider_create_lock_until = ?, provider_create_lock_token = 'other-worker' WHERE id = ?",
                (self.now + 30, order["id"]),
            )
        finally:
            connection.close()
        before = self.revolut.counter
        with self.assertRaises(BillingError) as caught:
            self.billing._ensure_provider_order(order["id"])
        self.assertEqual(caught.exception.code, "PAYMENT_CREATION_IN_PROGRESS")
        self.assertEqual(self.revolut.counter, before)

    def test_partial_refunds_cannot_exceed_payment_total(self) -> None:
        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="refund-limit-order"
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        self.billing.refund_payment_order(
            order["id"],
            amount_minor=3_000,
            reason="First synthetic partial refund",
            idempotency_key="partial-refund-first",
            actor="admin-test",
        )
        with self.assertRaises(BillingError) as caught:
            self.billing.refund_payment_order(
                order["id"],
                amount_minor=2_500,
                reason="Second synthetic partial refund exceeding total",
                idempotency_key="partial-refund-second",
                actor="admin-test",
            )
        self.assertEqual(caught.exception.code, "REFUND_EXCEEDS_PAYMENT")

    def test_smartbill_payload_uses_exact_decimal_json_and_reconciles_ambiguity(self) -> None:
        payload = {"price": Decimal("10.25"), "taxPercentage": Decimal("19.0000")}
        self.assertEqual(
            _exact_json(payload),
            '{"price":10.25,"taxPercentage":19.0000}',
        )
        config = SmartBillConfig(
            base_url="https://ws.smartbill.test",
            username="synthetic-user",
            token="synthetic-token",
            company_tax_id="53193948",
            series="CORE",
            tax_name="",
        )
        captured: list[bytes] = []

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, _limit):
                return b'{"errorText":"","series":"CORE","number":"0042","documentId":42}'

        def opener(request, timeout):
            captured.append(request.data)
            return Response()

        client = SmartBillClient(config, opener=opener)
        issued = client.create_invoice(
            client={"name": "Synthetic SRL", "country": "RO"},
            lines=[{
                "name": "Credits",
                "total_minor": 1025,
                "tax_rate_basis_points": 1900,
                "tax_note": "Approved invoice tax note",
            }],
            currency="RON",
            order_reference="pay-synthetic",
        )
        self.assertEqual(issued.external_id, "42")
        self.assertEqual(issued.number, "CORE-0042")
        self.assertIn(b'"price":10.25', captured[0])
        self.assertIn(b'"taxPercentage":19.0000', captured[0])
        self.assertIn(b"Approved invoice tax note", captured[0])

        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="invoice-ambiguity-order"
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        connection = self.database.connect()
        try:
            invoice = connection.execute(
                "SELECT * FROM invoice_records WHERE payment_order_id = ?", (order["id"],)
            ).fetchone()
            connection.execute(
                "UPDATE invoice_records SET status = 'AMBIGUOUS' WHERE id = ?",
                (invoice["id"],),
            )
        finally:
            connection.close()
        resolved = self.invoices.resolve_ambiguous(
            invoice["id"],
            external_number="CORE-0042",
            evidence="Checked SmartBill CORE-0042 and matching payment reference",
            actor="admin-test",
        )
        self.assertEqual(resolved["status"], "ISSUED")
        self.assertEqual(resolved["external_number"], "CORE-0042")
        self.assertEqual(resolved["resolved_by"], "admin-test")

    def test_financial_operational_observations_detect_ledger_drift_without_pii(self) -> None:
        self.assertEqual(self.billing.operational_observations(), [])
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO real_credit_ledger(
                    id,user_id,entry_type,amount_units,balance_after_units,
                    idempotency_key,reference_type,reference_id,description,
                    metadata_json,created_by,created_at
                ) VALUES ('led-drift','usr-1','CORRECTION',100000000,99900000000,
                          'synthetic-drift','test','drift','Synthetic drift','{}','test',?)
                """,
                (self.now,),
            )
        finally:
            connection.close()
        observations = self.billing.operational_observations()
        ledger = [item for item in observations if item["category"] == "billing.ledger_inconsistency"]
        self.assertEqual(len(ledger), 1)
        self.assertEqual(ledger[0]["severity"], "critical")
        self.assertNotIn("usr-1", json.dumps(ledger[0]))

    def test_imported_ledger_rows_with_one_timestamp_do_not_false_alert(self) -> None:
        # PostgreSQL import batches preserved one timestamp for historical
        # rows. Their intra-batch order is not recoverable from random IDs, so
        # the monitor must not compare snapshots inside that batch.
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('usr-imported','imported@example.test','Imported',
                              'unused','customer','APPROVED',1,?,?)
                    """,
                    (self.now, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO real_credit_ledger(
                        id,user_id,entry_type,amount_units,balance_after_units,
                        idempotency_key,reference_type,reference_id,description,
                        metadata_json,created_by,created_at
                    ) VALUES
                        ('led-z','usr-imported','ADMIN_ADJUSTMENT',100000000,
                         100000000,'import-1','test','one','Synthetic import',
                         '{}','test',?),
                        ('led-a','usr-imported','ADMIN_ADJUSTMENT',150000000,
                         250000000,'import-2','test','two','Synthetic import',
                         '{}','test',?)
                    """,
                    (self.now + 1, self.now + 1),
                )
        finally:
            connection.close()
        self.assertEqual(self.billing.operational_observations(), [])

    def test_inverted_ledger_timestamps_validate_by_balance_chain(self) -> None:
        # Upload and reconciliation workers can capture timestamps before they
        # acquire the serialized writer transaction. A valid chain can
        # therefore appear out of timestamp order and must not page the owner.
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('usr-clock','clock@example.test','Clock Test',
                              'unused','customer','APPROVED',1,?,?)
                    """,
                    (self.now, self.now),
                )
                connection.execute(
                    """
                    INSERT INTO real_credit_ledger(
                        id,user_id,entry_type,amount_units,balance_after_units,
                        idempotency_key,reference_type,reference_id,description,
                        metadata_json,created_by,created_at
                    ) VALUES
                        ('led-clock-1','usr-clock','CREDIT_PURCHASE',100000000,
                         100000000,'clock-1','payment','one','Synthetic credit',
                         '{}','test',?),
                        ('led-clock-2','usr-clock','GPU_USAGE',-25000000,
                         75000000,'clock-2','usage','two','Synthetic usage',
                         '{}','test',?),
                        ('led-clock-3','usr-clock','CORRECTION',25000000,
                         100000000,'clock-3','usage','two','Synthetic correction',
                         '{}','test',?)
                    """,
                    (self.now, self.now + 2, self.now + 1),
                )
        finally:
            connection.close()
        self.assertEqual(self.billing.operational_observations(), [])

    def test_payment_profiles_orders_and_invoices_are_owner_scoped(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id,email,display_name,password_hash,role,status,
                        email_verified,created_at,updated_at
                    ) VALUES ('usr-2','other@example.test','Other','unused',
                              'customer','APPROVED',1,?,?)
                    """,
                    (self.now, self.now),
                )
        finally:
            connection.close()
        order = self.billing.create_payment_order(
            "usr-1",
            self._payment_payload("US"),
            idempotency_key="owner-scoped-order",
        )
        provider = self.revolut.orders[order["provider_order_id"]]
        provider.update({"state": "completed", "outstanding_amount": 0})
        self.billing.reconcile_order(order["id"])
        with self.assertRaises(BillingError) as caught:
            self.billing.get_order("usr-2", order["id"])
        self.assertEqual(caught.exception.status, 404)
        profile = self.billing.list_billing_profiles("usr-1")[0]
        with self.assertRaises(BillingError) as caught:
            self.billing.create_payment_order(
                "usr-2",
                {
                    **self._payment_payload("US"),
                    "billing_profile_id": profile["id"],
                },
                idempotency_key="cross-account-profile",
            )
        self.assertEqual(caught.exception.status, 404)
        invoice = self.billing.list_invoices("usr-1")[0]
        with self.assertRaises(BillingError) as caught:
            self.billing.download_invoice_pdf("usr-2", invoice["id"])
        self.assertEqual(caught.exception.status, 404)
        self.assertEqual(self.billing.list_orders("usr-2"), [])
        self.assertEqual(self.billing.list_invoices("usr-2"), [])

    def test_refund_order_webhooks_reconcile_without_duplicate_credit(self) -> None:
        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="webhook-refund-order"
        )
        provider_payment = self.revolut.orders[order["provider_order_id"]]
        provider_payment.update({"state": "completed", "outstanding_amount": 0})
        self._webhook(order)
        refund = self.billing.refund_payment_order(
            order["id"],
            amount_minor=provider_payment["amount"],
            reason="Synthetic webhook-driven refund qualification",
            idempotency_key="webhook-refund-idempotency",
            actor="admin-test",
        )
        refund_provider_id = refund["provider_refund_id"]
        # Simulate the documented race where the refund-order webhook arrives
        # before the original order aggregate exposes refunded_amount.
        provider_payment["refunded_amount"] = 0
        self.revolut.orders[refund_provider_id]["state"] = "completed"
        payload = {"event": "ORDER_COMPLETED", "order_id": refund_provider_id}
        self._webhook_payload(payload)
        self._webhook_payload(payload)
        self.assertEqual(self.billing.get_order("usr-1", order["id"])["status"], "REFUNDED")
        connection = self.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM payment_refunds WHERE provider_refund_id = ?",
                    (refund_provider_id,),
                ).fetchone()[0],
                "COMPLETED",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM real_credit_ledger WHERE entry_type = 'REFUND'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT SUM(amount_units) FROM real_credit_ledger WHERE user_id = 'usr-1'"
                ).fetchone()[0],
                0,
            )
            webhook_row = connection.execute(
                "SELECT outcome, duplicate_count FROM payment_webhook_events "
                "WHERE provider_order_id = ?",
                (refund_provider_id,),
            ).fetchone()
            self.assertEqual(webhook_row["outcome"], "PROCESSED")
            self.assertEqual(int(webhook_row["duplicate_count"]), 1)
        finally:
            connection.close()
        overview = self.billing.admin_financial_overview(gpu_inventory=[])
        self.assertTrue(
            any(
                item["provider_order_id"] == refund_provider_id
                and item["outcome"] == "PROCESSED"
                for item in overview["webhooks"]
            )
        )
        self.assertTrue(
            any(
                item["event_type"] == "refund.webhook_reconciled"
                for item in overview["payment_events"]
            )
        )

    def test_failed_refund_order_webhook_does_not_debit_credit(self) -> None:
        order = self.billing.create_payment_order(
            "usr-1", self._payment_payload("US"), idempotency_key="webhook-refund-failed"
        )
        provider_payment = self.revolut.orders[order["provider_order_id"]]
        provider_payment.update({"state": "completed", "outstanding_amount": 0})
        self._webhook(order)
        refund = self.billing.refund_payment_order(
            order["id"],
            amount_minor=1_000,
            reason="Synthetic failed refund qualification",
            idempotency_key="webhook-refund-failure-idempotency",
            actor="admin-test",
        )
        refund_provider_id = refund["provider_refund_id"]
        self.revolut.orders[refund_provider_id]["state"] = "failed"
        self._webhook_payload({"event": "ORDER_FAILED", "order_id": refund_provider_id})
        connection = self.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT status FROM payment_refunds WHERE provider_refund_id = ?",
                    (refund_provider_id,),
                ).fetchone()[0],
                "FAILED",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM real_credit_ledger WHERE entry_type = 'REFUND'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT SUM(amount_units) FROM real_credit_ledger WHERE user_id = 'usr-1'"
                ).fetchone()[0],
                5_000_000_000,
            )
        finally:
            connection.close()

    def test_checkout_cannot_enable_with_draft_legal_versions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_path = root / "config.json"
            payload = {
                "database": str(root / "commercial.db"),
                "migrations_dir": str(MIGRATIONS),
                "static_dir": str(root / "static"),
                "public_origin": "https://coresome.eu",
                "infra": {"base_url": "https://x", "ca_cert": "x", "token_file": "x"},
                "billing": {
                    "terms_version": "phase5-draft-2026-12-20",
                    "privacy_version": "phase5-draft-2026-12-20",
                },
                "payments": {
                    "enabled": True,
                    "checkout_enabled": True,
                    "secret_key_file": "/tmp/unused-key",
                    "webhook_secret_file": "/tmp/unused-webhook",
                },
            }
            config_path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "legal document versions are drafts"):
                load_config(config_path)

    def test_legacy_account_allowlist_fields_are_retired(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_path = root / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "database": str(root / "commercial.db"),
                        "migrations_dir": str(MIGRATIONS),
                        "static_dir": str(root / "static"),
                        "public_origin": "https://coresome.eu",
                        "billing": {
                            "terms_version": "approved-terms-1",
                            "privacy_version": "approved-privacy-1",
                        },
                        "infra": {
                            "base_url": "https://x",
                            "ca_cert": "x",
                            "token_file": "x",
                        },
                        "payments": {
                            "checkout_restrict_to_allowlist": True,
                            "checkout_allowed_user_ids": [],
                        },
                    }
                ),
                encoding="utf-8",
            )
            loaded = load_config(config_path)
            self.assertNotIn(
                "checkout_restrict_to_allowlist", loaded["payments"]
            )
            self.assertNotIn(
                "checkout_allowed_user_ids", loaded["payments"]
            )

    def test_checkout_is_not_limited_by_account_identity(self) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, created_at, updated_at
                    ) VALUES ('usr-2', 'other@example.test', 'Other', 'unused',
                              'customer', 'APPROVED', 1, ?, ?)
                    """,
                    (self.now, self.now),
                )
        finally:
            connection.close()
        self.assertTrue(self.billing.wallet_summary("usr-1")["checkout_allowed"])
        self.assertTrue(self.billing.wallet_summary("usr-2")["checkout_allowed"])
        quote_usr2 = self.billing.quote(
            {
                "credit_amount_usd": "50.00",
                "billing_profile": self._profile("RO"),
            },
            user_id="usr-2",
        )
        self.assertEqual(quote_usr2["checkout_currency"], "RON")
        self.assertEqual(
            self.billing.payment_options()["checkout_scope"],
            "all_approved_accounts",
        )

    def test_payment_environment_must_match_revolut_origin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config_path = root / "config.json"
            config_path.write_text(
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
                        "payments": {
                            "environment": "production",
                            "api_base_url": "https://sandbox-merchant.revolut.com",
                        },
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "does not match payments.environment"):
                load_config(config_path)

    def test_revolut_dispute_list_accepts_documented_json_array(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, _limit):
                return b'[{"id":"dispute-1","state":"under_review"}]'

        client = RevolutClient(
            RevolutConfig(
                base_url="https://merchant.revolut.com",
                secret_key="sk_test_only",
                api_version="2025-12-04",
                environment="production",
            ),
            opener=lambda _request, timeout: Response(),
        )
        disputes = client.list_disputes(limit=1)
        self.assertEqual(disputes, [{"id": "dispute-1", "state": "under_review"}])


if __name__ == "__main__":
    unittest.main()
