from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone

from commercial.billing import BillingError
from commercial.bnr import parse_bnr_rates_xml
from commercial.email_delivery import TransactionalEmailService
from commercial.fiscal_thresholds import (
    FiscalThresholdError,
    FiscalThresholdMonitor,
)
from coresome.alerting import SMTPConfig
from tests.test_phase7_1_billing_notifications import BillingPhase71Fixture, CaptureTransport


RATE_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<DataSet xmlns="http://www.bnr.ro/xsd"><Body>
<Cube date="2026-12-23">
  <Rate currency="USD">5.0000</Rate>
  <Rate currency="EUR">5.2000</Rate>
</Cube>
</Body></DataSet>"""


class CommercialActivationPhase9Tests(BillingPhase71Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.billing.clock = lambda: self.now
        self.invoices.clock = lambda: self.now
        self.config["email_delivery"]["enabled"] = True
        self.config["email_delivery"]["fiscal_alert_recipient"] = "owner@example.test"

    def _email_service(self, transport: CaptureTransport) -> TransactionalEmailService:
        return TransactionalEmailService(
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

    def _activate_policy(self, country: str, customer_type: str, vat_registered: str) -> None:
        self.billing.activate_checkout_tax_policy(
            {
                "country_code": country,
                "customer_type": customer_type,
                "vat_registered": vat_registered,
                "treatment": f"{country}_{customer_type}_{vat_registered}_NON_VAT",
                "tax_rate_percent": "0.00",
                "tax_inclusive": False,
                "reverse_charge": False,
                "invoice_note": "Supplier is not registered for VAT; no VAT charged.",
                "reporting_note": "Isolated threshold-monitor test with no reporting obligation.",
                "smartbill_tax_name": "",
                "evidence_ref": "tests/test_phase9_commercial_activation.py",
                "revolut_currency_ready": True,
                "smartbill_currency_ready": True,
                "confirm_activation": True,
            },
            actor="usr-1",
        )

    def _complete_order(
        self,
        *,
        country_code: str,
        account_type: str,
        credit_usd: str,
        idempotency_key: str,
        vat_status: str = "NOT_APPLICABLE",
    ) -> dict:
        self._activate_policy(
            country_code,
            account_type,
            "NO" if account_type == "INDIVIDUAL" else "NO",
        )
        billing_profile = {
            "account_type": account_type,
            "full_name": "Threshold Buyer",
            "legal_company_name": "Threshold Buyer SRL" if account_type == "BUSINESS" else "",
            "billing_email": "threshold@example.test",
            "country_code": country_code,
            "region": "Bistrița-Năsăud" if country_code == "RO" else "County",
            "city": "Bistrița" if country_code == "RO" else "City",
            "postal_code": "420000" if country_code == "RO" else "10000",
            "address_line1": "1 Test Street",
            "address_line2": "",
            "tax_id": "12345678" if account_type == "BUSINESS" else "",
            "vat_id": "",
            "trade_registry_number": "",
            "vat_status": vat_status,
        }
        order = self.billing.create_payment_order(
            "usr-1",
            {
                "credit_amount_usd": credit_usd,
                "billing_profile": billing_profile,
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": self.config["billing"]["terms_version"],
                "privacy_version": self.config["billing"]["privacy_version"],
            },
            idempotency_key=idempotency_key,
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE payment_orders SET status='COMPLETED', provider_state='COMPLETED', completed_at=?, updated_at=? WHERE id=?",
                    (self.now, self.now, order["id"]),
                )
        finally:
            connection.close()
        return order

    def test_bnr_parser_reads_usd_and_eur_from_the_same_official_cube(self) -> None:
        published, rates = parse_bnr_rates_xml(RATE_XML)
        self.assertEqual(published, "2026-12-23")
        self.assertEqual(str(rates["USD"]), "5.0000")
        self.assertEqual(str(rates["EUR"]), "5.2000")

    def test_eu_threshold_converts_usd_sales_and_sends_only_highest_band(self) -> None:
        self._complete_order(
            country_code="DE",
            account_type="INDIVIDUAL",
            credit_usd="9000.00",
            idempotency_key="phase9-equity-order-1",
        )
        transport = CaptureTransport()
        email = self._email_service(transport)
        monitor = FiscalThresholdMonitor(
            self.database,
            self.config,
            email_service=email,
            fetcher=lambda _url: RATE_XML,
            clock=lambda: self.now,
        )
        result = monitor.evaluate_due()
        self.assertEqual(len(result["alerts_queued"]), 1)
        self.assertEqual(result["alerts_queued"][0]["band_percent"], 85)

        connection = self.database.connect()
        try:
            outbox = connection.execute(
                "SELECT * FROM transactional_email_outbox WHERE template='conversation'"
            ).fetchall()
            notifications = connection.execute(
                "SELECT * FROM fiscal_threshold_notifications"
            ).fetchall()
            state = connection.execute(
                "SELECT * FROM fiscal_threshold_states WHERE policy_id='eu-tbe-b2c-10000-eur'"
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(len(outbox), 1)
        self.assertEqual(len(notifications), 1)
        self.assertEqual(outbox[0]["identity"], "billing")
        self.assertEqual(outbox[0]["recipient_email"], "owner@example.test")
        self.assertIn("Fiscal threshold alert", outbox[0]["subject"])
        self.assertEqual(int(state["highest_crossed_band"]), 85)
        self.assertEqual(int(state["last_notified_band"]), 85)
        conversion = json.loads(state["conversion_json"])
        self.assertIn("USD", conversion)
        self.assertEqual(conversion["USD"]["target_ron_rate"], "5.2000")

        # A fresh worker instance must not repeat the same threshold email.
        transport_after_restart = CaptureTransport()
        restarted = FiscalThresholdMonitor(
            self.database,
            self.config,
            email_service=self._email_service(transport_after_restart),
            fetcher=lambda _url: RATE_XML,
            clock=lambda: self.now,
        )
        second = restarted.evaluate_due()
        self.assertEqual(second["alerts_queued"], [])
        self.assertEqual(transport_after_restart.calls, 0)

    def test_ro_threshold_requires_exact_configuration_and_alerts_once(self) -> None:
        monitor = FiscalThresholdMonitor(
            self.database,
            self.config,
            fetcher=lambda _url: RATE_XML,
            clock=lambda: self.now,
        )
        with self.assertRaises(FiscalThresholdError) as missing_amount:
            monitor.update_policy(
                "ro-small-business-platform-turnover",
                {
                    "threshold_amount": "",
                    "threshold_currency": "RON",
                    "warning_percentages": [70, 85, 95, 100],
                    "enabled": True,
                    "evidence_ref": "tests/test_phase9_commercial_activation.py",
                    "confirm": True,
                },
                actor="usr-1",
            )
        self.assertEqual(missing_amount.exception.code, "THRESHOLD_AMOUNT_REQUIRED")

        monitor.update_policy(
            "ro-small-business-platform-turnover",
            {
                "threshold_amount": "25.00",
                "threshold_currency": "RON",
                "warning_percentages": [70, 85, 95, 100],
                "enabled": True,
                "evidence_ref": "tests/test_phase9_commercial_activation.py",
                "confirm": True,
            },
            actor="usr-1",
        )
        connection = self.database.connect()
        try:
            audit_count = connection.execute(
                "SELECT count(*) FROM audit_events WHERE action='admin.fiscal_threshold_updated' AND target_id='ro-small-business-platform-turnover'"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertGreaterEqual(int(audit_count), 1)
        self._complete_purchase()
        transport = CaptureTransport()
        monitor.email_service = self._email_service(transport)
        result = monitor.evaluate_due()
        self.assertEqual(len(result["alerts_queued"]), 1)
        self.assertEqual(result["alerts_queued"][0]["band_percent"], 85)
        monitor.email_service.process_due()
        fiscal_messages = [
            item
            for item in transport.messages
            if str(item["Subject"]).startswith("Fiscal threshold alert")
        ]
        self.assertEqual(len(fiscal_messages), 1)
        message = fiscal_messages[0]
        self.assertEqual(message["From"], "Coresome Billing <billing@coresome.eu>")
        self.assertEqual(message["To"], "owner@example.test")
        self.assertIn("22.50 RON", message.get_body(preferencelist=("plain",)).get_content())

    def test_efactura_status_requires_external_evidence_and_preserves_customer_view(self) -> None:
        order, invoice_result = self._complete_purchase()
        self.assertEqual(invoice_result["issued"], 1)
        invoice = self.billing.list_invoices("usr-1")[0]
        with self.assertRaises(BillingError) as confirmation:
            self.billing.update_invoice_efactura_status(
                invoice["id"],
                {"status": "ACCEPTED", "note": "Verified externally", "evidence_ref": "spv-ref-123456"},
                actor="usr-1",
            )
        self.assertEqual(confirmation.exception.code, "EFACTURA_CONFIRMATION_REQUIRED")
        with self.assertRaises(BillingError) as evidence:
            self.billing.update_invoice_efactura_status(
                invoice["id"],
                {"status": "ACCEPTED", "note": "Verified in SPV today", "evidence_ref": "short", "confirm": True},
                actor="usr-1",
            )
        self.assertEqual(evidence.exception.code, "EFACTURA_EVIDENCE_REQUIRED")
        updated = self.billing.update_invoice_efactura_status(
            invoice["id"],
            {
                "status": "ACCEPTED",
                "note": "Operator confirmed acceptance in SPV.",
                "evidence_ref": "spv-receipt-2026-12-24-0001",
                "confirm": True,
            },
            actor="usr-1",
        )
        self.assertEqual(updated["efactura_status"], "ACCEPTED")
        self.assertEqual(updated["efactura_evidence_ref"], "spv-receipt-2026-12-24-0001")
        admin = self.billing.admin_financial_overview()
        self.assertEqual(admin["invoices"][0]["efactura_status"], "ACCEPTED")
        customer = self.billing.list_invoices("usr-1")[0]
        self.assertNotIn("efactura_status", customer)


if __name__ == "__main__":
    unittest.main()
