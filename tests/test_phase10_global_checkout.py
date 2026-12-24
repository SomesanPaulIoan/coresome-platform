from __future__ import annotations

import hashlib
import hmac
import json
import unittest

from commercial.billing import BillingError
from commercial.vies import (
    VIESClient,
    VIESError,
    VIESResult,
    normalize_vat_id,
)
from tests.test_phase7_1_billing_notifications import (
    BillingPhase71Fixture,
    PDF,
)


class StaticResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit: int = -1) -> bytes:
        return self.body


class FakeVIES:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.valid = True
        self.unavailable = False

    def verify(self, country_code: str, vat_id: str) -> VIESResult:
        self.calls.append((country_code, vat_id))
        if self.unavailable:
            raise VIESError("VIES_UNAVAILABLE", "VIES is temporarily unavailable")
        normalized_country, normalized_number = normalize_vat_id(
            country_code, vat_id
        )
        return VIESResult(
            valid=self.valid,
            country_code=normalized_country,
            vat_number=normalized_number,
            request_date="2026-12-24",
        )


class VIESClientTests(unittest.TestCase):
    def test_official_soap_request_and_only_validity_metadata_are_retained(self) -> None:
        requests: list = []
        response = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            b'<soap:Body><checkVatResponse '
            b'xmlns="urn:ec.europa.eu:taxud:vies:services:checkVat:types">'
            b'<requestDate>2026-12-24</requestDate><valid>true</valid>'
            b'<name>Discarded Identity</name><address>Discarded Address</address>'
            b'</checkVatResponse></soap:Body></soap:Envelope>'
        )

        def opener(request, timeout=0):
            requests.append((request, timeout))
            return StaticResponse(response)

        client = VIESClient(opener=opener)
        result = client.verify("DE", "DE123456789")
        self.assertTrue(result.valid)
        self.assertEqual(result.country_code, "DE")
        self.assertEqual(result.vat_number, "123456789")
        self.assertEqual(result.request_date, "2026-12-24")
        self.assertFalse(hasattr(result, "name"))
        self.assertFalse(hasattr(result, "address"))
        request, timeout = requests[0]
        self.assertEqual(request.method, "POST")
        self.assertGreater(timeout, 0)
        self.assertIn(b"<urn:countryCode>DE</urn:countryCode>", request.data)
        self.assertIn(b"<urn:vatNumber>123456789</urn:vatNumber>", request.data)

    def test_invalid_vies_result_and_invalid_local_syntax_fail_closed(self) -> None:
        response = (
            b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            b'<soap:Body><checkVatResponse '
            b'xmlns="urn:ec.europa.eu:taxud:vies:services:checkVat:types">'
            b'<requestDate>2026-12-24</requestDate><valid>false</valid>'
            b'</checkVatResponse></soap:Body></soap:Envelope>'
        )
        result = VIESClient(
            opener=lambda *_args, **_kwargs: StaticResponse(response)
        ).verify("NL", "NL123456789B01")
        self.assertFalse(result.valid)
        with self.assertRaises(VIESError):
            normalize_vat_id("DE", "FR123456789")


class GlobalCheckoutPhase10Tests(BillingPhase71Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.vies = FakeVIES()
        self.billing._vies = self.vies

    def _activate(
        self,
        *,
        country: str,
        customer_type: str,
        vat_registered: str,
        treatment: str,
        rate: str = "0.00",
        reverse_charge: bool = False,
        vies_required: bool = False,
        inclusive: bool = False,
    ) -> dict:
        return self.billing.activate_checkout_tax_policy(
            {
                "country_code": country,
                "customer_type": customer_type,
                "vat_registered": vat_registered,
                "treatment": treatment,
                "tax_rate_percent": rate,
                "tax_inclusive": inclusive,
                "reverse_charge": reverse_charge,
                "vies_required": vies_required,
                "invoice_note": "Verified isolated fiscal treatment for this billing category.",
                "reporting_note": "Isolated sandbox reporting and reconciliation test only.",
                "smartbill_tax_name": (
                    f"Verified tax {rate}%" if float(rate) > 0 else ""
                ),
                "evidence_ref": "tests/test_phase10_global_checkout.py",
                "revolut_currency_ready": True,
                "smartbill_currency_ready": True,
            },
            actor="usr-1",
        )

    def _signed_webhook(self, order: dict) -> None:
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
                "Revolut-Signature": "v1=" + signature,
                "Revolut-Request-Timestamp": timestamp,
            },
        )

    def test_eu_business_reverse_charge_requires_live_vies_at_quote_and_order(self) -> None:
        activated = self._activate(
            country="DE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="EU_BUSINESS_REVERSE_CHARGE",
            reverse_charge=True,
            vies_required=True,
        )
        self.assertTrue(activated["created"])
        self.assertTrue(activated["vies_required"])
        profile = {
            "account_type": "BUSINESS",
            "full_name": "Billing Contact",
            "legal_company_name": "German Buyer GmbH",
            "billing_email": "billing@example.test",
            "country_code": "DE",
            "region": "Bavaria",
            "city": "Munich",
            "postal_code": "80331",
            "address_line1": "1 Teststrasse",
            "address_line2": "",
            "tax_id": "",
            "vat_id": "DE123456789",
            "trade_registry_number": "HRB-1",
            "profile_label": "DE business",
            "vat_status": "VAT_REGISTERED",
            "is_default": False,
        }
        self.vies.valid = False
        with self.assertRaises(BillingError) as invalid:
            self.billing.quote(
                {"credit_amount_usd": "5.00", "billing_profile": profile}
            )
        self.assertEqual(invalid.exception.code, "VAT_ID_NOT_VALID")

        self.vies.valid = True
        quote = self.billing.quote(
            {"credit_amount_usd": "5.00", "billing_profile": profile},
            user_id="usr-1",
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertTrue(quote["reverse_charge"])
        self.vies.valid = False
        with self.assertRaises(BillingError) as revalidation:
            self.billing.create_payment_order(
                "usr-1",
                {
                    "credit_amount_usd": "5.00",
                    "billing_profile": profile,
                    "quote_token": quote["quote_token"],
                    "accept_terms": True,
                    "acknowledge_privacy": True,
                    "terms_version": "phase7-test-terms",
                    "privacy_version": "phase7-test-privacy",
                },
                idempotency_key="vies-revalidation",
            )
        self.assertEqual(revalidation.exception.code, "VAT_ID_NOT_VALID")
        connection = self.database.connect()
        try:
            count = connection.execute(
                "SELECT count(*) FROM payment_orders WHERE idempotency_key = 'vies-revalidation'"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 0)

    def test_vies_outage_is_retryable_and_never_creates_a_payment_order(self) -> None:
        self._activate(
            country="DE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="EU_BUSINESS_REVERSE_CHARGE",
            reverse_charge=True,
            vies_required=True,
        )
        self.vies.unavailable = True
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {
                    "credit_amount_usd": "5.00",
                    "billing_profile": {
                        "account_type": "BUSINESS",
                        "full_name": "Billing Contact",
                        "legal_company_name": "German Buyer GmbH",
                        "billing_email": "billing@example.test",
                        "country_code": "DE",
                        "region": "Bavaria",
                        "city": "Munich",
                        "postal_code": "80331",
                        "address_line1": "1 Teststrasse",
                        "vat_id": "DE123456789",
                        "vat_status": "VAT_REGISTERED",
                    },
                }
            )
        self.assertEqual(caught.exception.code, "VAT_VALIDATION_UNAVAILABLE")

    def test_vies_flag_rejects_non_eu_or_non_reverse_charge_policies(self) -> None:
        with self.assertRaises(BillingError) as non_eu:
            self._activate(
                country="AE",
                customer_type="BUSINESS",
                vat_registered="YES",
                treatment="AE_BUSINESS_REVERSE_CHARGE",
                reverse_charge=True,
                vies_required=True,
            )
        self.assertEqual(non_eu.exception.code, "INVALID_VIES_POLICY")

    def test_all_six_customer_categories_complete_in_an_isolated_sandbox(self) -> None:
        for payload in (
            dict(country="RO", customer_type="INDIVIDUAL", vat_registered="NO", treatment="RO_SANDBOX_INDIVIDUAL"),
            dict(country="RO", customer_type="BUSINESS", vat_registered="NO", treatment="RO_SANDBOX_BUSINESS"),
            dict(country="DE", customer_type="INDIVIDUAL", vat_registered="NO", treatment="EU_SANDBOX_INDIVIDUAL", rate="19.00", inclusive=True),
            dict(country="DE", customer_type="BUSINESS", vat_registered="YES", treatment="EU_SANDBOX_REVERSE_CHARGE", reverse_charge=True, vies_required=True),
            dict(country="AE", customer_type="INDIVIDUAL", vat_registered="NO", treatment="NON_EU_SANDBOX_INDIVIDUAL", rate="5.00"),
            dict(country="AE", customer_type="BUSINESS", vat_registered="YES", treatment="NON_EU_SANDBOX_BUSINESS", reverse_charge=True),
        ):
            self._activate(**payload)

        profiles = [
            {"account_type": "INDIVIDUAL", "full_name": "Romanian Buyer", "billing_email": "ro-person@example.test", "country_code": "RO", "region": "Bistrița-Năsăud", "city": "Bistrița", "postal_code": "420000", "address_line1": "Str. Test 1", "vat_status": "NOT_APPLICABLE"},
            {"account_type": "BUSINESS", "full_name": "Romanian Contact", "legal_company_name": "Romanian Buyer SRL", "billing_email": "ro-business@example.test", "country_code": "RO", "region": "Bistrița-Năsăud", "city": "Bistrița", "postal_code": "420000", "address_line1": "Str. Test 2", "tax_id": "12345678", "vat_status": "NOT_VAT_REGISTERED"},
            {"account_type": "INDIVIDUAL", "full_name": "EU Buyer", "billing_email": "eu-person@example.test", "country_code": "DE", "region": "Bavaria", "city": "Munich", "postal_code": "80331", "address_line1": "Teststrasse 3", "vat_status": "NOT_APPLICABLE"},
            {"account_type": "BUSINESS", "full_name": "EU Contact", "legal_company_name": "EU Buyer GmbH", "billing_email": "eu-business@example.test", "country_code": "DE", "region": "Bavaria", "city": "Munich", "postal_code": "80331", "address_line1": "Teststrasse 4", "vat_id": "DE123456789", "vat_status": "VAT_REGISTERED"},
            {"account_type": "INDIVIDUAL", "full_name": "UAE Buyer", "billing_email": "ae-person@example.test", "country_code": "AE", "region": "Dubai", "city": "Dubai", "postal_code": "", "address_line1": "1 Test Road", "vat_status": "NOT_APPLICABLE"},
            {"account_type": "BUSINESS", "full_name": "UAE Contact", "legal_company_name": "UAE Buyer LLC", "billing_email": "ae-business@example.test", "country_code": "AE", "region": "Dubai", "city": "Dubai", "postal_code": "", "address_line1": "2 Test Road", "tax_id": "100000000000003", "vat_status": "VAT_REGISTERED"},
        ]
        orders = []
        for index, profile in enumerate(profiles):
            order = self.billing.create_payment_order(
                "usr-1",
                {
                    "credit_amount_usd": "5.00",
                    "billing_profile": profile,
                    "save_profile": True,
                    "accept_terms": True,
                    "acknowledge_privacy": True,
                    "terms_version": "phase7-test-terms",
                    "privacy_version": "phase7-test-privacy",
                },
                idempotency_key=f"phase10-sandbox-{index}",
            )
            orders.append(order)
            self._signed_webhook(order)
            self._signed_webhook(order)
            self.assertEqual(
                order["checkout_currency"],
                "RON" if profile["country_code"] == "RO" else "USD",
            )

        issued_once = self.invoices.process_due()
        self.invoices.process_due()
        self.assertEqual(issued_once["issued"], 6)

        connection = self.database.connect()
        try:
            for order in orders:
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM real_credit_ledger "
                        "WHERE reference_id = ? AND entry_type = 'CREDIT_PURCHASE'",
                        (order["id"],),
                    ).fetchone()[0],
                    1,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM invoice_records WHERE payment_order_id = ?",
                        (order["id"],),
                    ).fetchone()[0],
                    1,
                )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM transactional_email_outbox "
                    "WHERE template = 'invoice_delivery'"
                ).fetchone()[0],
                6,
            )
        finally:
            connection.close()
        for invoice in self.billing.list_invoices("usr-1"):
            data, filename, _digest = self.billing.download_invoice_pdf(
                "usr-1", invoice["id"]
            )
            self.assertEqual(data, PDF)
            self.assertEqual(filename, f"{invoice['number']}.pdf")


if __name__ == "__main__":
    unittest.main()
