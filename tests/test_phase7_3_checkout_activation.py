from __future__ import annotations

import hashlib
import hmac
import json
import unittest

from commercial.billing import BillingError
from commercial.email_delivery import TransactionalEmailService
from commercial.invoicing import SmartBillClient, SmartBillConfig, SmartBillError
from coresome.alerting import SMTPConfig
from tests.test_phase7_1_billing_notifications import (
    BillingPhase71Fixture,
    CaptureTransport,
    FakePdfResponse,
)


def business_profile(
    *,
    country_code: str,
    region: str,
    city: str,
    postal_code: str,
    vat_status: str,
    vat_id: str = "",
    tax_id: str = "12345678",
) -> dict:
    return {
        "account_type": "BUSINESS",
        "full_name": "Company Contact",
        "legal_company_name": "Example International Ltd",
        "billing_email": "billing@example.test",
        "country_code": country_code,
        "region": region,
        "city": city,
        "postal_code": postal_code,
        "address_line1": "1 Billing Street",
        "address_line2": "",
        "tax_id": tax_id,
        "vat_id": vat_id,
        "trade_registry_number": "REG-1",
        "profile_label": country_code + " " + vat_status,
        "vat_status": vat_status,
        "is_default": False,
    }


def individual_profile(
    *,
    country_code: str,
    region: str,
    city: str,
    postal_code: str,
) -> dict:
    return {
        "account_type": "INDIVIDUAL",
        "full_name": "International Customer",
        "billing_email": "buyer@example.test",
        "country_code": country_code,
        "region": region,
        "city": city,
        "postal_code": postal_code,
        "address_line1": "1 Billing Street",
        "address_line2": "",
        "vat_status": "NOT_APPLICABLE",
    }


class CheckoutActivationPhase73Tests(BillingPhase71Fixture):
    def _activate(
        self,
        *,
        country_code: str,
        customer_type: str,
        vat_registered: str,
        treatment: str,
        rate: str,
        reverse_charge: bool = False,
        tax_inclusive: bool = False,
        note: str = "Approved isolated test treatment.",
    ) -> dict:
        return self.billing.activate_checkout_tax_policy(
            {
                "country_code": country_code,
                "customer_type": customer_type,
                "vat_registered": vat_registered,
                "treatment": treatment,
                "tax_rate_percent": rate,
                "tax_inclusive": tax_inclusive,
                "reverse_charge": reverse_charge,
                "invoice_note": note,
                "reporting_note": "Approved isolated test reporting obligation.",
                "smartbill_tax_name": (
                    "Approved VAT " + rate + "%"
                    if float(rate) > 0
                    else ""
                ),
                "evidence_ref": "tests/test_phase7_3_checkout_activation.py",
                "revolut_currency_ready": True,
                "smartbill_currency_ready": True,
                "confirm_activation": True,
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

    def test_checkout_contexts_control_profile_availability(self) -> None:
        ro = self.billing.save_billing_profile(
            "usr-1",
            {
                "account_type": "INDIVIDUAL",
                "full_name": "Buyer",
                "billing_email": "buyer@example.test",
                "country_code": "RO",
                "region": "Bistrița-Năsăud",
                "city": "Bistrița",
                "postal_code": "420000",
                "address_line1": "Str. Test nr. 1",
                "address_line2": "",
                "profile_label": "Romania",
            },
        )
        ae = self.billing.save_billing_profile(
            "usr-1",
            {
                "account_type": "INDIVIDUAL",
                "full_name": "Buyer",
                "billing_email": "buyer@example.test",
                "country_code": "AE",
                "region": "Dubai",
                "city": "Dubai",
                "postal_code": "",
                "address_line1": "Sheikh Zayed Road",
                "address_line2": "",
                "profile_label": "UAE",
            },
        )
        contexts = self.billing.payment_options()["checkout_contexts"]
        self.assertIn(
            {
                "country_code": "RO",
                "account_type": "INDIVIDUAL",
                "vat_registered": "NO",
            },
            contexts,
        )
        profiles = {
            item["id"]: item
            for item in self.billing.list_billing_profiles("usr-1")
        }
        self.assertTrue(profiles[ro["id"]]["checkout_available"])
        self.assertFalse(profiles[ae["id"]]["checkout_available"])
        self.assertIn(
            "not yet available",
            profiles[ae["id"]]["checkout_message"],
        )

    def test_activation_requires_confirmation_evidence_and_safe_values(self) -> None:
        base = {
            "country_code": "AE",
            "customer_type": "INDIVIDUAL",
            "vat_registered": "NO",
            "treatment": "AE_INDIVIDUAL_VAT",
            "tax_rate_percent": "5.00",
            "tax_inclusive": False,
            "reverse_charge": False,
            "invoice_note": "UAE VAT approved for this customer category.",
            "evidence_ref": "signed-approval-document-2026-12-24",
        }
        with self.assertRaises(BillingError) as caught:
            self.billing.activate_checkout_tax_policy(
                base, actor="usr-1"
            )
        self.assertEqual(
            caught.exception.code, "ACTIVATION_CONFIRMATION_REQUIRED"
        )
        with self.assertRaises(BillingError) as reverse_error:
            self.billing.activate_checkout_tax_policy(
                {
                    **base,
                    "reverse_charge": True,
                    "confirm_activation": True,
                },
                actor="usr-1",
            )
        self.assertEqual(
            reverse_error.exception.code, "INVALID_REVERSE_CHARGE"
        )
        with self.assertRaises(BillingError) as evidence_error:
            self.billing.activate_checkout_tax_policy(
                {
                    **base,
                    "evidence_ref": "short",
                    "confirm_activation": True,
                },
                actor="usr-1",
            )
        self.assertEqual(
            evidence_error.exception.code, "APPROVAL_EVIDENCE_REQUIRED"
        )
        with self.assertRaises(BillingError) as currency_error:
            self.billing.activate_checkout_tax_policy(
                {
                    **base,
                    "reporting_note": "Approved isolated reporting obligation.",
                    "smartbill_tax_name": "Approved VAT 5%",
                    "evidence_ref": "signed-approval-document-2026-12-24",
                    "revolut_currency_ready": False,
                    "smartbill_currency_ready": True,
                    "confirm_activation": True,
                },
                actor="usr-1",
            )
        self.assertEqual(
            currency_error.exception.code,
            "PROVIDER_CURRENCY_NOT_VERIFIED",
        )

    def test_approved_uae_individual_activates_usd_quote_and_is_idempotent(self) -> None:
        first = self._activate(
            country_code="AE",
            customer_type="INDIVIDUAL",
            vat_registered="NO",
            treatment="AE_INDIVIDUAL_VAT",
            rate="5.00",
        )
        self.assertTrue(first["created"])
        replay = self._activate(
            country_code="AE",
            customer_type="INDIVIDUAL",
            vat_registered="NO",
            treatment="AE_INDIVIDUAL_VAT",
            rate="5.00",
        )
        self.assertFalse(replay["created"])
        quote = self.billing.quote(
            {
                "credit_amount_usd": "10.00",
                "billing_profile": {
                    "account_type": "INDIVIDUAL",
                    "full_name": "UAE Customer",
                    "billing_email": "buyer@example.test",
                    "country_code": "AE",
                    "region": "Dubai",
                    "city": "Dubai",
                    "postal_code": "",
                    "address_line1": "Sheikh Zayed Road",
                    "address_line2": "",
                    "vat_status": "NOT_APPLICABLE",
                },
            }
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertEqual(quote["checkout_subtotal"], "10.00")
        self.assertEqual(quote["tax_amount"], "0.50")
        self.assertEqual(quote["checkout_total"], "10.50")
        self.assertIsNone(quote["exchange_rate"])
        self.assertNotIn("tax_policy_id", quote)
        self.assertIn("5.00%", quote["tax_treatment"].replace(" ", ""))

    def test_vat_registered_and_non_vat_business_profiles_are_distinct(self) -> None:
        non_vat = self.billing.save_billing_profile(
            "usr-1",
            business_profile(
                country_code="AE",
                region="Dubai",
                city="Dubai",
                postal_code="",
                vat_status="NOT_VAT_REGISTERED",
                tax_id="",
            ),
        )
        self.assertEqual(non_vat["vat_status"], "NOT_VAT_REGISTERED")
        self.assertEqual(non_vat["tax_id"], "")
        self.assertEqual(non_vat["vat_id"], "")

        missing_trn = business_profile(
            country_code="AE",
            region="Dubai",
            city="Dubai",
            postal_code="",
            vat_status="VAT_REGISTERED",
            tax_id="123",
        )
        with self.assertRaises(BillingError) as caught:
            self.billing.save_billing_profile("usr-1", missing_trn)
        self.assertEqual(caught.exception.code, "INVALID_TAX_ID")

        registered = self.billing.save_billing_profile(
            "usr-1",
            business_profile(
                country_code="AE",
                region="Dubai",
                city="Dubai",
                postal_code="",
                vat_status="VAT_REGISTERED",
                tax_id="100000000000003",
            ),
        )
        self.assertEqual(registered["vat_status"], "VAT_REGISTERED")
        self.assertEqual(registered["tax_id"], "100000000000003")

        self._activate(
            country_code="AE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="AE_BUSINESS_REVERSE_CHARGE",
            rate="0.00",
            reverse_charge=True,
        )
        quote = self.billing.quote(
            {
                "credit_amount_usd": "10.00",
                "billing_profile": registered,
            }
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertEqual(quote["tax_amount"], "0.00")
        self.assertTrue(quote["reverse_charge"])
        self.assertIn("Reverse charge", quote["tax_treatment"])

        non_vat_quote_error = None
        try:
            self.billing.quote(
                {
                    "credit_amount_usd": "10.00",
                    "billing_profile": non_vat,
                }
            )
        except BillingError as error:
            non_vat_quote_error = error
        self.assertIsNotNone(non_vat_quote_error)
        self.assertEqual(
            non_vat_quote_error.code, "CHECKOUT_REGION_UNAVAILABLE"
        )

    def test_eu_business_vat_status_drives_policy_match(self) -> None:
        non_vat = self.billing.save_billing_profile(
            "usr-1",
            business_profile(
                country_code="DE",
                region="Bavaria",
                city="Munich",
                postal_code="80331",
                vat_status="NOT_VAT_REGISTERED",
                tax_id="",
                vat_id="",
            ),
        )
        self.assertEqual(non_vat["vat_status"], "NOT_VAT_REGISTERED")

        registered = self.billing.save_billing_profile(
            "usr-1",
            business_profile(
                country_code="DE",
                region="Bavaria",
                city="Munich",
                postal_code="80331",
                vat_status="VAT_REGISTERED",
                tax_id="",
                vat_id="DE123456789",
            ),
        )
        self.assertEqual(registered["vat_status"], "VAT_REGISTERED")
        self._activate(
            country_code="DE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="EU_BUSINESS_REVERSE_CHARGE",
            rate="0.00",
            reverse_charge=True,
        )
        profiles = {
            item["id"]: item
            for item in self.billing.list_billing_profiles("usr-1")
        }
        self.assertTrue(profiles[registered["id"]]["checkout_available"])
        self.assertFalse(profiles[non_vat["id"]]["checkout_available"])

    def test_all_six_category_shapes_require_and_use_explicit_policies(self) -> None:
        self._activate(
            country_code="RO",
            customer_type="BUSINESS",
            vat_registered="NO",
            treatment="RO_BUSINESS_NON_VAT",
            rate="0.00",
            note="Supplier not VAT registered; no VAT charged.",
        )
        self._activate(
            country_code="DE",
            customer_type="INDIVIDUAL",
            vat_registered="NO",
            treatment="EU_INDIVIDUAL_VAT_19",
            rate="19.00",
            tax_inclusive=True,
        )
        self._activate(
            country_code="DE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="EU_BUSINESS_REVERSE_CHARGE",
            rate="0.00",
            reverse_charge=True,
        )
        self._activate(
            country_code="AE",
            customer_type="INDIVIDUAL",
            vat_registered="NO",
            treatment="AE_INDIVIDUAL_VAT",
            rate="5.00",
        )
        self._activate(
            country_code="AE",
            customer_type="BUSINESS",
            vat_registered="YES",
            treatment="AE_BUSINESS_REVERSE_CHARGE",
            rate="0.00",
            reverse_charge=True,
        )
        self._activate(
            country_code="AE",
            customer_type="BUSINESS",
            vat_registered="NO",
            treatment="AE_BUSINESS_NON_VAT_TEST",
            rate="0.00",
        )

        ro_individual = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": individual_profile(
                    country_code="RO",
                    region="Bistrița-Năsăud",
                    city="Bistrița",
                    postal_code="420000",
                ),
            }
        )
        self.assertEqual(ro_individual["checkout_currency"], "RON")
        self.assertEqual(ro_individual["tax_amount"], "0.00")

        ro_business = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": business_profile(
                    country_code="RO",
                    region="Bistrița-Năsăud",
                    city="Bistrița",
                    postal_code="420000",
                    vat_status="NOT_VAT_REGISTERED",
                ),
            }
        )
        self.assertEqual(ro_business["checkout_currency"], "RON")
        self.assertEqual(ro_business["tax_amount"], "0.00")

        eu_individual = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": individual_profile(
                    country_code="DE",
                    region="Bavaria",
                    city="Munich",
                    postal_code="80331",
                ),
            }
        )
        self.assertEqual(eu_individual["checkout_currency"], "USD")
        self.assertEqual(eu_individual["tax_amount"], "0.80")
        self.assertEqual(eu_individual["checkout_total"], "5.00")
        self.assertTrue(eu_individual["tax_inclusive"])

        eu_business = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": business_profile(
                    country_code="DE",
                    region="Bavaria",
                    city="Munich",
                    postal_code="80331",
                    vat_status="VAT_REGISTERED",
                    vat_id="DE123456789",
                    tax_id="",
                ),
            }
        )
        self.assertEqual(eu_business["checkout_currency"], "USD")
        self.assertEqual(eu_business["tax_amount"], "0.00")
        self.assertTrue(eu_business["reverse_charge"])

        non_eu_individual = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": individual_profile(
                    country_code="AE",
                    region="Dubai",
                    city="Dubai",
                    postal_code="",
                ),
            }
        )
        self.assertEqual(non_eu_individual["checkout_currency"], "USD")
        self.assertEqual(non_eu_individual["tax_amount"], "0.25")
        self.assertEqual(non_eu_individual["checkout_total"], "5.25")

        non_eu_business_vat = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": business_profile(
                    country_code="AE",
                    region="Dubai",
                    city="Dubai",
                    postal_code="",
                    vat_status="VAT_REGISTERED",
                    tax_id="100000000000003",
                ),
            }
        )
        self.assertTrue(non_eu_business_vat["reverse_charge"])
        self.assertEqual(non_eu_business_vat["checkout_currency"], "USD")

        non_eu_business_non_vat = self.billing.quote(
            {
                "credit_amount_usd": "5.00",
                "billing_profile": business_profile(
                    country_code="AE",
                    region="Dubai",
                    city="Dubai",
                    postal_code="",
                    vat_status="NOT_VAT_REGISTERED",
                    tax_id="",
                ),
            }
        )
        self.assertEqual(non_eu_business_non_vat["tax_amount"], "0.00")
        self.assertEqual(non_eu_business_non_vat["checkout_currency"], "USD")

    def test_approved_international_purchase_flows_to_invoice_email_and_credit_once(self) -> None:
        self._activate(
            country_code="AE",
            customer_type="INDIVIDUAL",
            vat_registered="NO",
            treatment="AE_INDIVIDUAL_VAT",
            rate="5.00",
        )
        profile = {
            "account_type": "INDIVIDUAL",
            "full_name": "UAE Buyer",
            "billing_email": "buyer@example.test",
            "country_code": "AE",
            "region": "Dubai",
            "city": "Dubai",
            "postal_code": "",
            "address_line1": "Sheikh Zayed Road",
            "address_line2": "",
            "profile_label": "UAE buyer",
        }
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
            idempotency_key="ae-approved-purchase",
        )
        self.assertEqual(order["checkout_currency"], "USD")
        self.assertEqual(order["checkout_total"], "5.25")
        self.assertEqual(order["tax_amount"], "0.25")
        self._signed_webhook(order)
        self._signed_webhook(order)
        invoice_result = self.invoices.process_due()
        self.invoices.process_due()
        self.assertEqual(invoice_result["issued"], 1)

        connection = self.database.connect()
        try:
            credits = connection.execute(
                "SELECT * FROM real_credit_ledger "
                "WHERE reference_id = ? AND entry_type='CREDIT_PURCHASE'",
                (order["id"],),
            ).fetchall()
            invoices = connection.execute(
                "SELECT * FROM invoice_records WHERE payment_order_id = ?",
                (order["id"],),
            ).fetchall()
            deliveries = connection.execute(
                "SELECT * FROM transactional_email_outbox "
                "WHERE template='invoice_delivery'"
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(len(credits), 1)
        self.assertEqual(int(credits[0]["amount_units"]), 500_000_000)
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0]["currency"], "USD")
        self.assertEqual(invoices[0]["reporting_currency"], "USD")
        self.assertEqual(invoices[0]["reporting_exchange_rate"], "4.5000")
        self.assertEqual(int(invoices[0]["subtotal_minor"]), 500)
        self.assertEqual(int(invoices[0]["tax_minor"]), 25)
        self.assertEqual(int(invoices[0]["total_minor"]), 525)
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(
            self.invoice_client.calls[-1]["currency"],
            "USD",
        )
        self.assertEqual(
            self.invoice_client.calls[-1]["exchange_rate"],
            "4.5000",
        )
        self.assertEqual(
            self.invoice_client.calls[-1]["lines"][0]["smartbill_tax_name"],
            "Approved VAT 5.00%",
        )

        transport = CaptureTransport()
        email = TransactionalEmailService(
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
        self.assertEqual(email.process_due()["account_sent"], 1)
        invoice_messages = [
            message
            for message in transport.messages
            if str(message["Subject"]).startswith("Your Coresome invoice")
        ]
        self.assertEqual(len(invoice_messages), 1)
        text = invoice_messages[0].get_body(
            preferencelist=("plain",)
        ).get_content()
        self.assertIn("Payment received: 5.25 USD", text)
        self.assertIn("Final total: 5.25 USD", text)
        self.assertNotIn("5.00 USD", text.split("Payment received:", 1)[1])
        attachment = next(invoice_messages[0].iter_attachments())
        self.assertEqual(attachment.get_content_type(), "application/pdf")

    def test_smartbill_usd_invoice_payload_contains_currency_tax_mode_and_reporting_rate(self) -> None:
        opened = []

        def opener(request, timeout=0):
            opened.append((request, timeout))
            return FakePdfResponse(
                json.dumps(
                    {
                        "errorText": "",
                        "number": "0002",
                        "seriesName": "CORE",
                        "documentId": "sb-usd",
                    }
                ).encode(),
                "application/json",
            )

        client = SmartBillClient(
            SmartBillConfig(
                base_url="https://ws.smartbill.ro/SBORO/api",
                username="test",
                token="test-token",
                company_tax_id="53193948",
                series="CORE",
                tax_name="",
            ),
            opener=opener,
        )
        issued = client.create_invoice(
            client={
                "name": "UAE Customer",
                "vatCode": "",
                "isTaxPayer": False,
                "address": "Sheikh Zayed Road",
                "city": "Dubai",
                "county": "Dubai",
                "country": "AE",
                "email": "buyer@example.test",
                "saveToDb": False,
            },
            lines=[
                {
                    "name": "Coresome service credits",
                    "total_minor": 500,
                    "tax_rate_basis_points": 500,
                    "tax_inclusive": False,
                    "smartbill_tax_name": "UAE VAT 5%",
                    "tax_note": "UAE VAT approved for electronic services.",
                }
            ],
            currency="USD",
            order_reference="pay-usd",
            exchange_rate="5.0073",
        )
        self.assertEqual(issued.number, "CORE-0002")
        request = opened[0][0]
        payload = json.loads(request.data.decode())
        self.assertEqual(payload["currency"], "USD")
        self.assertEqual(payload["exchangeRate"], 5.0073)
        self.assertEqual(payload["products"][0]["currency"], "USD")
        self.assertEqual(payload["products"][0]["taxPercentage"], 5.0)
        self.assertEqual(payload["products"][0]["taxName"], "UAE VAT 5%")
        self.assertFalse(payload["products"][0]["isTaxIncluded"])
        self.assertIn("UAE VAT approved", payload["observations"])

        opened.clear()
        with self.assertRaises(SmartBillError) as caught:
            client.create_invoice(
                client={"name": "Customer"},
                lines=[
                    {
                        "name": "Credits",
                        "total_minor": 500,
                        "tax_rate_basis_points": 0,
                    }
                ],
                currency="USD",
                order_reference="pay-usd",
            )
        self.assertEqual(caught.exception.code, "REPORTING_RATE_REQUIRED")
        self.assertEqual(opened, [])


if __name__ == "__main__":
    unittest.main()
