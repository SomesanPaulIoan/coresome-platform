from __future__ import annotations

import unittest

from commercial.billing import BillingError
from commercial.bnr import BNRUnavailable
from commercial.countries import EU_COUNTRIES
from commercial.fiscal_thresholds import FiscalThresholdMonitor
from tests.test_phase7_1_billing_notifications import BillingPhase71Fixture


BNR_USD_EUR_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<DataSet xmlns="http://www.bnr.ro/xsd"><Body>
<Cube date="2026-12-24">
  <Rate currency="USD">5.0000</Rate>
  <Rate currency="EUR">5.2000</Rate>
</Cube>
</Body></DataSet>"""


def individual(country: str, region: str, postal: str) -> dict:
    return {
        "account_type": "INDIVIDUAL",
        "full_name": "EU or US Customer",
        "billing_email": "buyer@example.test",
        "country_code": country,
        "region": region,
        "city": "Test City",
        "postal_code": postal,
        "address_line1": "1 Test Street",
        "address_line2": "",
        "vat_status": "NOT_APPLICABLE",
    }


def business(
    country: str,
    region: str,
    postal: str,
    *,
    vat_id: str = "",
    tax_id: str = "",
) -> dict:
    return {
        "account_type": "BUSINESS",
        "full_name": "Billing Contact",
        "legal_company_name": "Global Compute Ltd",
        "billing_email": "buyer@example.test",
        "country_code": country,
        "region": region,
        "city": "Test City",
        "postal_code": postal,
        "address_line1": "1 Test Street",
        "address_line2": "",
        "vat_status": "VAT_REGISTERED" if vat_id else "NOT_VAT_REGISTERED",
        "vat_id": vat_id,
        "tax_id": tax_id,
    }


class EuUsCheckoutPhase101Tests(BillingPhase71Fixture):
    def setUp(self) -> None:
        super().setUp()
        self.monitor = FiscalThresholdMonitor(
            self.database,
            self.config,
            fetcher=lambda _url: BNR_USD_EUR_XML,
            clock=lambda: self.now,
        )
        self.billing.set_threshold_monitor(self.monitor)

    def _order_payload(self, profile: dict, amount: str = "5.00") -> dict:
        return {
            "credit_amount_usd": amount,
            "billing_profile": profile,
            "save_profile": False,
            "accept_terms": True,
            "acknowledge_privacy": True,
            "terms_version": "phase7-test-terms",
            "privacy_version": "phase7-test-privacy",
        }

    def test_migration_records_declaration_and_reusable_eu_individual_group(self) -> None:
        connection = self.database.connect()
        try:
            declaration = connection.execute(
                "SELECT * FROM seller_fiscal_declarations "
                "WHERE id = 'eu-b2c-below-10k-2026-12-24'"
            ).fetchone()
            self.assertIsNotNone(declaration)
            self.assertEqual(declaration["status"], "ACTIVE")
            self.assertIn("established_exclusively_in_romania", declaration["declaration_json"])
            groups = connection.execute(
                "SELECT * FROM fiscal_policy_groups ORDER BY id"
            ).fetchall()
            self.assertEqual(
                {row["id"] for row in groups},
                {
                    "RO_INDIVIDUAL",
                    "RO_BUSINESS",
                    "EU_INDIVIDUAL",
                    "EU_BUSINESS",
                    "NON_EU_INDIVIDUAL",
                    "NON_EU_BUSINESS",
                },
            )
            policy = connection.execute(
                "SELECT * FROM tax_policies "
                "WHERE id = 'approved-eu-individual-no-v1'"
            ).fetchone()
            self.assertIsNotNone(policy)
            self.assertEqual(policy["id"], "approved-eu-individual-no-v1")
            self.assertEqual(policy["country_code"], "EU")
            self.assertEqual(policy["fiscal_group_id"], "EU_INDIVIDUAL")
            self.assertEqual(
                policy["treatment"],
                "EU_B2C_RO_SMALL_BUSINESS_BELOW_THRESHOLD",
            )
            self.assertEqual(int(policy["rate_basis_points"]), 0)
            self.assertEqual(policy["turnover_policy_id"], "eu-tbe-b2c-10000-eur")
            self.assertEqual(
                policy["seller_declaration_id"],
                "eu-b2c-below-10k-2026-12-24",
            )
            self.assertEqual(bool(policy["revolut_currency_ready"]), True)
            self.assertEqual(bool(policy["smartbill_currency_ready"]), True)
            business = connection.execute(
                "SELECT * FROM tax_policies "
                "WHERE id = 'approved-eu-business-no-v1'"
            ).fetchone()
            self.assertIsNotNone(business)
            self.assertEqual(business["fiscal_group_id"], "EU_BUSINESS")
            reverse = connection.execute(
                "SELECT * FROM tax_policies "
                "WHERE id = 'draft-eu-business-yes-v1'"
            ).fetchone()
            self.assertEqual(reverse["status"], "DRAFT")
            self.assertEqual(bool(reverse["vies_required"]), True)
            ro_threshold = connection.execute(
                "SELECT * FROM fiscal_threshold_policies "
                "WHERE id = 'ro-small-business-platform-turnover'"
            ).fetchone()
            self.assertEqual(int(ro_threshold["threshold_amount_minor"]), 39500000)
            self.assertEqual(ro_threshold["threshold_currency"], "RON")
            self.assertTrue(bool(ro_threshold["enabled"]))
            self.assertIsNone(ro_threshold["current_external_turnover_minor"])
            exceptions = connection.execute(
                "SELECT id FROM checkout_policy_exceptions "
                "WHERE status = 'ACTIVE' ORDER BY id"
            ).fetchall()
            self.assertEqual(len(exceptions), 7)
        finally:
            connection.close()
        contexts = self.billing.payment_options()["checkout_contexts"]
        eu_individual_contexts = [
            item
            for item in contexts
            if item["country_code"] in EU_COUNTRIES - {"RO"}
            and item["account_type"] == "INDIVIDUAL"
            and item["vat_registered"] == "NO"
        ]
        self.assertEqual(len(eu_individual_contexts), 26)

    def test_threshold_ui_marks_missing_company_wide_turnover_as_lower_bound(self) -> None:
        overview = self.monitor.overview()
        policies = {item["id"]: item for item in overview["policies"]}
        self.assertFalse(
            policies["ro-small-business-platform-turnover"]["measurement_complete"]
        )
        self.assertEqual(
            policies["ro-small-business-platform-turnover"][
                "current_external_turnover"
            ],
            "Not entered",
        )
        self.assertTrue(policies["eu-tbe-b2c-10000-eur"]["measurement_complete"])

    def test_eu_reverse_charge_group_can_activate_only_as_a_group_policy(self) -> None:
        result = self.billing.activate_checkout_tax_policy(
            {
                "country_code": "EU",
                "customer_type": "BUSINESS",
                "vat_registered": "YES",
                "treatment": "EU_B2B_REVERSE_CHARGE",
                "tax_rate_percent": "0.00",
                "tax_inclusive": False,
                "reverse_charge": True,
                "vies_required": True,
                "invoice_note": "VAT reverse charge applies using the customer VAT identification number.",
                "reporting_note": "Customer VAT identification is checked through VIES for intra-EU reverse-charge reporting.",
                "smartbill_tax_name": "",
                "evidence_ref": "documents/ro-intra-eu-vat-registration.pdf",
                "revolut_currency_ready": True,
                "smartbill_currency_ready": True,
            },
            actor="owner-admin",
        )
        self.assertTrue(result["created"])
        self.assertEqual(result["fiscal_group_id"], "EU_BUSINESS")
        self.assertEqual(result["country_code"], "EU")
        contexts = result["checkout_contexts"]
        # The explicit seller-registration exception blocks the group until
        # the factual prerequisite is resolved.
        self.assertEqual(
            len(
                [
                    item
                    for item in contexts
                    if item["country_code"] in EU_COUNTRIES - {"RO"}
                    and item["account_type"] == "BUSINESS"
                    and item["vat_registered"] == "YES"
                ]
            ),
            0,
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE checkout_policy_exceptions SET status = 'RETIRED', updated_at = ? "
                    "WHERE id = 'eu-business-seller-vat-registration-missing'",
                    (self.now,),
                )
        finally:
            connection.close()
        contexts = self.billing.payment_options()["checkout_contexts"]
        self.assertEqual(
            len(
                [
                    item
                    for item in contexts
                    if item["country_code"] in EU_COUNTRIES - {"RO"}
                    and item["account_type"] == "BUSINESS"
                    and item["vat_registered"] == "YES"
                ]
            ),
            26,
        )

    def test_global_checkout_is_default_and_rejects_geographic_allowlists(self) -> None:
        cases = (
            ("CA", "Ontario", "M5V 2T6"),
            ("AU", "New South Wales", "2000"),
            ("JP", "Tokyo", "100-0001"),
            ("US", "California", "94107"),
        )
        for country_code, region, postal in cases:
            quote = self.billing.quote(
                {
                    "credit_amount_usd": "10.00",
                    "billing_profile": individual(country_code, region, postal),
                }
            )
            self.assertEqual(quote["checkout_currency"], "USD")
            self.assertEqual(quote["tax_amount"], "0.00")
            self.assertEqual(
                quote["tax_treatment"],
                "No Romanian VAT or destination tax is collected by Coresome for this transaction",
            )

        business_quote = self.billing.quote(
            {
                "credit_amount_usd": "10.00",
                "billing_profile": business("US", "California", "94107"),
            }
        )
        self.assertEqual(business_quote["checkout_currency"], "USD")

        with self.assertRaises(BillingError) as caught:
            self.billing.activate_checkout_tax_policy(
                {
                    "country_code": "XX",
                    "customer_type": "INDIVIDUAL",
                    "vat_registered": "NO",
                    "country_codes": ["US"],
                    "treatment": "GLOBAL_TEST",
                    "tax_rate_percent": "0.00",
                    "invoice_note": "Global international checkout test wording.",
                    "reporting_note": "Reusable non-EU reporting rule for this test.",
                    "evidence_ref": "tests/test_phase10_1_eu_us_checkout.py",
                    "revolut_currency_ready": True,
                    "smartbill_currency_ready": True,
                },
                actor="usr-1",
            )
        self.assertEqual(caught.exception.code, "USE_TARGETED_EXCEPTION")

    def test_eu_business_non_vat_flows_and_vat_reverse_charge_stays_blocked(self) -> None:
        non_vat_business = {
            "account_type": "BUSINESS",
            "full_name": "Billing Contact",
            "legal_company_name": "Berlin Compute UG",
            "billing_email": "buyer@example.test",
            "country_code": "DE",
            "region": "Berlin",
            "city": "Berlin",
            "postal_code": "10115",
            "address_line1": "1 Test Street",
            "address_line2": "",
            "vat_status": "NOT_VAT_REGISTERED",
        }
        quote = self.billing.quote(
            {"credit_amount_usd": "10.00", "billing_profile": non_vat_business}
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertFalse(quote["reverse_charge"])
        vat_business = {
            **non_vat_business,
            "vat_id": "DE123456789",
            "vat_status": "VAT_REGISTERED",
        }
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {"credit_amount_usd": "10.00", "billing_profile": vat_business}
            )
        self.assertEqual(caught.exception.code, "CHECKOUT_REGION_UNAVAILABLE")

    def test_eu_individual_uses_direct_usd_zero_vat_and_clear_customer_wording(self) -> None:
        quote = self.billing.quote(
            {
                "credit_amount_usd": "10.00",
                "billing_profile": individual("DE", "Bavaria", "80331"),
            }
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertEqual(quote["checkout_subtotal"], "10.00")
        self.assertEqual(quote["tax_amount"], "0.00")
        self.assertEqual(quote["checkout_total"], "10.00")
        self.assertIsNone(quote["exchange_rate"])
        self.assertFalse(quote["reverse_charge"])
        self.assertEqual(
            quote["tax_treatment"],
            "No VAT charged under the Romanian small-business exemption",
        )

    def test_current_year_threshold_counts_pending_orders_and_blocks_at_limit(self) -> None:
        profile = individual("DE", "Bavaria", "80331")
        order = self.billing.create_payment_order(
            "usr-1",
            self._order_payload(profile, "10000.00"),
            idempotency_key="eu-capacity-pending",
        )
        self.assertEqual(order["checkout_currency"], "USD")
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {"credit_amount_usd": "405.00", "billing_profile": profile}
            )
        self.assertEqual(caught.exception.code, "EU_B2C_THRESHOLD_REACHED")

    def test_eu_non_vat_business_counts_toward_the_same_threshold(self) -> None:
        business = {
            "account_type": "BUSINESS",
            "full_name": "Billing Contact",
            "legal_company_name": "Paris Compute SAS",
            "billing_email": "buyer@example.test",
            "country_code": "FR",
            "region": "Ile-de-France",
            "city": "Paris",
            "postal_code": "75001",
            "address_line1": "1 Test Street",
            "address_line2": "",
            "vat_status": "NOT_VAT_REGISTERED",
        }
        order = self.billing.create_payment_order(
            "usr-1",
            self._order_payload(business, "10000.00"),
            idempotency_key="eu-business-capacity",
        )
        self.assertEqual(order["checkout_currency"], "USD")
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {"credit_amount_usd": "405.00", "billing_profile": business}
            )
        self.assertEqual(caught.exception.code, "EU_B2C_THRESHOLD_REACHED")

    def test_prior_year_platform_total_above_threshold_blocks_current_quotes(self) -> None:
        profile = individual("FR", "Ile-de-France", "75001")
        first = self.billing.create_payment_order(
            "usr-1",
            self._order_payload(profile, "10000.00"),
            idempotency_key="eu-capacity-prior-1",
        )
        prior = self.now - 365 * 24 * 3600
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE payment_orders SET status = 'COMPLETED', created_at = ?, completed_at = ? WHERE id = ?",
                    (prior, prior, first["id"]),
                )
        finally:
            connection.close()
        second = self.billing.create_payment_order(
            "usr-1",
            self._order_payload(profile, "10000.00"),
            idempotency_key="eu-capacity-prior-2",
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE payment_orders SET status = 'COMPLETED', created_at = ?, completed_at = ? WHERE id = ?",
                    (prior, prior, second["id"]),
                )
        finally:
            connection.close()
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {"credit_amount_usd": "5.00", "billing_profile": profile}
            )
        self.assertEqual(caught.exception.code, "EU_B2C_THRESHOLD_REACHED")

    def test_bnr_outage_fails_eu_individual_checkout_closed(self) -> None:
        self.monitor.fetcher = lambda _url: (_ for _ in ()).throw(
            BNRUnavailable("BNR unavailable")
        )
        # Clear any BNR-derived database state; the guard performs a fresh
        # official rate lookup for the threshold decision.
        self.monitor._rate_snapshot = lambda _now: (_ for _ in ()).throw(
            BNRUnavailable("BNR unavailable")
        )
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {
                    "credit_amount_usd": "10.00",
                    "billing_profile": individual("DE", "Bavaria", "80331"),
                }
            )
        self.assertEqual(caught.exception.code, "EU_B2C_THRESHOLD_UNAVAILABLE")

    def test_other_company_turnover_entered_in_admin_reduces_available_capacity(self) -> None:
        overview = self.monitor.update_policy(
            "eu-tbe-b2c-10000-eur",
            {
                "threshold_amount": "10000.00",
                "threshold_currency": "EUR",
                "current_external_turnover": "9000.00",
                "prior_external_turnover": "0.00",
                "warning_percentages": [70, 85, 95, 100],
                "enabled": True,
                "evidence_ref": "documents/company-turnover-report-2026.csv",
                "confirm": True,
            },
            actor="usr-1",
        )
        eu_policy = next(
            item
            for item in overview["policies"]
            if item["id"] == "eu-tbe-b2c-10000-eur"
        )
        self.assertEqual(eu_policy["current_external_turnover_minor"], 900000)
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {
                    "credit_amount_usd": "2000.00",
                    "billing_profile": individual("DE", "Bavaria", "80331"),
                }
            )
        self.assertEqual(caught.exception.code, "EU_B2C_THRESHOLD_REACHED")

    def test_targeted_exceptions_only_block_verified_mandatory_registrations(self) -> None:
        blocked = (
            individual("GB", "Greater London", "SW1A 1AA"),
            business("GB", "Greater London", "SW1A 1AA"),
            individual("AE", "Dubai", ""),
            individual("IN", "Maharashtra", "400001"),
        )
        for profile in blocked:
            with self.assertRaises(BillingError) as caught:
                self.billing.quote(
                    {"credit_amount_usd": "10.00", "billing_profile": profile}
                )
            self.assertEqual(caught.exception.code, "CHECKOUT_REGION_UNAVAILABLE")
            self.assertIn("can still save it", caught.exception.args[0])
            self.assertIn("no payment will be taken", caught.exception.args[0])

        for profile in (
            business("GB", "Greater London", "SW1A 1AA", vat_id="GB123456789"),
            business(
                "AE",
                "Dubai",
                "",
                vat_id="AE123456789",
                tax_id="100000000000003",
            ),
            business("CA", "Ontario", "M5V 2T6", vat_id="CA123456789"),
        ):
            quote = self.billing.quote(
                {"credit_amount_usd": "10.00", "billing_profile": profile}
            )
            self.assertEqual(quote["checkout_currency"], "USD")
            self.assertTrue(quote["reverse_charge"])
            self.assertEqual(
                quote["tax_treatment"],
                "Customer accounts for applicable local tax under self-assessment",
            )

        contexts = {
            (
                item["country_code"],
                item["account_type"],
                item["vat_registered"],
            )
            for item in self.billing.payment_options()["checkout_contexts"]
        }
        self.assertIn(("CA", "INDIVIDUAL", "NO"), contexts)
        self.assertIn(("US", "INDIVIDUAL", "NO"), contexts)
        self.assertIn(("GB", "BUSINESS", "YES"), contexts)
        self.assertNotIn(("GB", "INDIVIDUAL", "NO"), contexts)
        self.assertNotIn(("AE", "INDIVIDUAL", "NO"), contexts)
        self.assertNotIn(("IN", "INDIVIDUAL", "NO"), contexts)

    def test_us_state_profile_validation_normalizes_and_rejects_unknown_states(self) -> None:
        profile = self.billing.save_billing_profile(
            "usr-1", individual("US", "New Hampshire", "03101")
        )
        self.assertEqual(profile["region"], "NH")
        with self.assertRaises(BillingError) as caught:
            self.billing.save_billing_profile(
                "usr-1", individual("US", "Not a state", "00000")
            )
        self.assertEqual(caught.exception.code, "INVALID_REGION")


if __name__ == "__main__":
    unittest.main()
