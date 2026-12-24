from __future__ import annotations

import hashlib
import json
import threading
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace

from commercial.billing import BillingError
from commercial.security import token_hash
from commercial.server import CommercialHTTPServer, Handler
from tests.test_phase7_1_billing_notifications import BillingPhase71Fixture


def profile_payload(
    *,
    account_type: str = "INDIVIDUAL",
    country_code: str = "RO",
    region: str = "Bistrița-Năsăud",
    postal_code: str = "420000",
    profile_label: str = "",
    is_default: bool = False,
) -> dict:
    business = account_type == "BUSINESS"
    payload = {
        "account_type": account_type,
        "full_name": "Ana Popescu",
        "legal_company_name": "Example Company SRL" if business else "",
        "billing_email": "buyer@example.test",
        "country_code": country_code,
        "region": region,
        "city": "Bistrița" if country_code == "RO" else "Dubai",
        "postal_code": postal_code,
        "address_line1": "Str. Test nr. 1",
        "address_line2": "",
        "tax_id": "12345678" if business else "",
        "vat_id": "",
        "trade_registry_number": "J01/1/2026" if business else "",
        "profile_label": profile_label,
        "is_default": is_default,
    }
    if account_type == "BUSINESS" and country_code in {
        "AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI",
        "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT",
        "NL", "PL", "PT", "SE", "SI", "SK",
    }:
        payload["vat_id"] = country_code + "123456789"
    if account_type == "BUSINESS" and country_code == "AE":
        payload["tax_id"] = "100000000000003"
        payload["city"] = "Dubai"
    if country_code == "AE":
        payload["region"] = "Dubai"
        payload["city"] = "Dubai"
    if country_code == "US":
        payload["region"] = "California"
        payload["city"] = "San Francisco"
        payload["postal_code"] = "94107"
    payload["vat_status"] = (
        "VAT_REGISTERED"
        if business and payload["vat_id"]
        else "NOT_VAT_REGISTERED"
        if business
        else "NOT_APPLICABLE"
    )
    return payload


class BillingProfilePhase72Tests(BillingPhase71Fixture):
    def _counts(self) -> dict[str, int]:
        connection = self.database.connect()
        try:
            return {
                table: int(
                    connection.execute(
                        f"SELECT count(*) FROM {table}"
                    ).fetchone()[0]
                )
                for table in (
                    "payment_orders",
                    "real_credit_ledger",
                    "invoice_records",
                )
            }
        finally:
            connection.close()

    def test_profile_management_is_independent_and_supports_multiple_types(self) -> None:
        before = self._counts()
        individual = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                country_code="RO",
                profile_label="Romania personal",
            ),
        )
        self.assertTrue(individual["is_default"])
        self.assertEqual(individual["profile_label"], "Romania personal")

        business = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                account_type="BUSINESS",
                country_code="US",
                profile_label="US company invoices",
            ),
        )
        self.assertFalse(business["is_default"])

        uae = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                country_code="AE",
                postal_code="",
                profile_label="UAE personal",
            ),
        )
        self.assertEqual(uae["region"], "Dubai")
        self.assertEqual(uae["postal_code"], "")
        self.assertEqual(self._counts(), before)

        profiles = self.billing.list_billing_profiles("usr-1")
        self.assertEqual(len(profiles), 3)
        self.assertEqual(
            {profile["account_type"] for profile in profiles},
            {"INDIVIDUAL", "BUSINESS"},
        )
        self.assertEqual(
            next(profile for profile in profiles if profile["is_default"])["id"],
            individual["id"],
        )

    def test_set_default_archive_and_cross_account_isolation(self) -> None:
        first = self.billing.save_billing_profile(
            "usr-1", profile_payload(profile_label="First")
        )
        second = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                account_type="BUSINESS",
                country_code="US",
                profile_label="Second",
            ),
        )
        with self.assertRaises(BillingError) as denied_default:
            self.billing.set_default_billing_profile("usr-2", second["id"])
        self.assertEqual(denied_default.exception.status, 404)
        with self.assertRaises(BillingError) as denied_archive:
            self.billing.archive_billing_profile("usr-2", first["id"])
        self.assertEqual(denied_archive.exception.status, 404)

        selected = self.billing.set_default_billing_profile("usr-1", second["id"])
        self.assertTrue(selected["is_default"])
        self.assertFalse(
            next(
                profile
                for profile in self.billing.list_billing_profiles("usr-1")
                if profile["id"] == first["id"]
            )["is_default"]
        )

        archived = self.billing.archive_billing_profile("usr-1", second["id"])
        self.assertTrue(archived["archived"])
        self.assertEqual(archived["default_profile_id"], first["id"])
        remaining = self.billing.list_billing_profiles("usr-1")
        self.assertEqual([profile["id"] for profile in remaining], [first["id"]])
        self.assertTrue(remaining[0]["is_default"])

    def test_edit_and_archive_never_change_order_or_invoice_snapshots(self) -> None:
        _order, _result = self._complete_purchase()
        profile = self.billing.list_billing_profiles("usr-1")[0]
        connection = self.database.connect()
        try:
            order_before = connection.execute(
                "SELECT billing_snapshot_json FROM payment_orders"
            ).fetchone()["billing_snapshot_json"]
            invoice_before = connection.execute(
                "SELECT customer_snapshot_json FROM invoice_records"
            ).fetchone()["customer_snapshot_json"]
        finally:
            connection.close()

        edited = profile_payload(
            account_type="INDIVIDUAL",
            country_code="RO",
            profile_label="Edited label",
        )
        edited["id"] = profile["id"]
        edited["city"] = "Cluj-Napoca"
        saved = self.billing.save_billing_profile("usr-1", edited)
        self.assertEqual(saved["city"], "Cluj-Napoca")
        self.billing.archive_billing_profile("usr-1", profile["id"])

        connection = self.database.connect()
        try:
            order_after = connection.execute(
                "SELECT billing_snapshot_json FROM payment_orders"
            ).fetchone()["billing_snapshot_json"]
            invoice_after = connection.execute(
                "SELECT customer_snapshot_json FROM invoice_records"
            ).fetchone()["customer_snapshot_json"]
            profile_row = connection.execute(
                "SELECT archived_at FROM billing_profiles WHERE id = ?",
                (profile["id"],),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(order_after, order_before)
        self.assertEqual(invoice_after, invoice_before)
        self.assertIsNotNone(profile_row["archived_at"])

    def test_uae_profile_saves_but_checkout_fails_with_customer_message(self) -> None:
        before = self._counts()
        saved = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                country_code="AE",
                postal_code="",
                profile_label="UAE individual",
            ),
        )
        self.assertEqual(saved["profile_label"], "UAE individual")
        with self.assertRaises(BillingError) as caught:
            self.billing.quote(
                {
                    "credit_amount_usd": "5.00",
                    "billing_profile": saved,
                },
                user_id="usr-1",
            )
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(
            caught.exception.code, "CHECKOUT_REGION_UNAVAILABLE"
        )
        self.assertIn("can still save it", caught.exception.args[0])
        self.assertIn("no payment will be taken", caught.exception.args[0])
        self.assertNotIn("tax policy", caught.exception.args[0].lower())
        self.assertNotIn("fiscal", caught.exception.args[0].lower())
        self.assertEqual(self._counts(), before)

    def test_uae_business_requires_emirate_and_valid_trn(self) -> None:
        invalid_region = profile_payload(
            account_type="BUSINESS",
            country_code="AE",
            postal_code="",
        )
        invalid_region["region"] = "Not an emirate"
        with self.assertRaises(BillingError) as region_error:
            self.billing.save_billing_profile("usr-1", invalid_region)
        self.assertEqual(region_error.exception.code, "INVALID_REGION")

        invalid_trn = profile_payload(
            account_type="BUSINESS",
            country_code="AE",
            postal_code="",
        )
        invalid_trn["vat_status"] = "VAT_REGISTERED"
        invalid_trn["tax_id"] = "123"
        with self.assertRaises(BillingError) as tax_error:
            self.billing.save_billing_profile("usr-1", invalid_trn)
        self.assertEqual(tax_error.exception.code, "INVALID_TAX_ID")

        valid = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                account_type="BUSINESS",
                country_code="AE",
                postal_code="",
                profile_label="UAE company",
            ),
        )
        self.assertEqual(valid["vat_status"], "NOT_VAT_REGISTERED")
        self.assertEqual(valid["tax_id"], "100000000000003")
        self.assertEqual(valid["region"], "Dubai")

    def test_eu_business_vat_identifier_is_validated_but_profile_save_is_allowed(self) -> None:
        invalid = profile_payload(
            account_type="BUSINESS",
            country_code="DE",
            region="Bavaria",
            postal_code="80331",
        )
        invalid["vat_id"] = "FR123456789"
        with self.assertRaises(BillingError) as caught:
            self.billing.save_billing_profile("usr-1", invalid)
        self.assertEqual(caught.exception.code, "INVALID_VAT_ID")

        valid = self.billing.save_billing_profile(
            "usr-1",
            profile_payload(
                account_type="BUSINESS",
                country_code="DE",
                region="Bavaria",
                postal_code="80331",
                profile_label="German company",
            ),
        )
        self.assertEqual(valid["vat_id"], "DE123456789")
        with self.assertRaises(BillingError) as checkout:
            self.billing.quote(
                {"credit_amount_usd": "10.00", "billing_profile": valid},
                user_id="usr-1",
            )
        self.assertEqual(
            checkout.exception.code, "CHECKOUT_REGION_UNAVAILABLE"
        )

    def test_approved_international_policy_quotes_in_usd(self) -> None:
        connection = self.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO tax_policies(
                    id,version,country_code,customer_type,vat_registered,
                    treatment,rate_basis_points,tax_inclusive,reverse_charge,
                    invoice_note,status,approved_by,approved_at,evidence_ref,
                    revolut_currency_ready,smartbill_currency_ready,
                    created_at,updated_at
                ) VALUES (
                    'us-test-phase72',2,'US','INDIVIDUAL','NO',
                    'US_NON_TAXABLE_TEST',0,0,0,'Automated isolated test only.',
                    'APPROVED','test-accountant',?,'tests/test_phase7_2_billing_profiles.py',
                    1,1,?,?
                )
                """,
                (self.now, self.now, self.now),
            )
        finally:
            connection.close()
        quote = self.billing.quote(
            {
                "credit_amount_usd": "10.00",
                "billing_profile": profile_payload(
                    country_code="US",
                    postal_code="94107",
                    region="California",
                ),
            }
        )
        self.assertEqual(quote["checkout_currency"], "USD")
        self.assertEqual(quote["checkout_total"], "10.00")
        self.assertIsNone(quote["exchange_rate"])

    def test_checkout_only_profile_is_not_kept_in_saved_profiles(self) -> None:
        saved = self.billing.save_billing_profile(
            "usr-1", profile_payload(profile_label="Saved")
        )
        payload = {
            "credit_amount_usd": "5.00",
            "billing_profile": profile_payload(
                profile_label="Do not save",
            ),
            "save_profile": False,
            "accept_terms": True,
            "acknowledge_privacy": True,
            "terms_version": "phase7-test-terms",
            "privacy_version": "phase7-test-privacy",
        }
        self.billing.create_payment_order(
            "usr-1", payload, idempotency_key="checkout-only-profile"
        )
        profiles = self.billing.list_billing_profiles("usr-1")
        self.assertEqual([profile["id"] for profile in profiles], [saved["id"]])
        connection = self.database.connect()
        try:
            archived = connection.execute(
                "SELECT archived_at FROM billing_profiles "
                "WHERE user_id = 'usr-1' AND archived_at IS NOT NULL AND id <> ?",
                (saved["id"],),
            ).fetchone()
            self.assertIsNotNone(archived["archived_at"])
        finally:
            connection.close()

    def test_country_rules_expose_uae_emirates_and_optional_postal(self) -> None:
        options = self.billing.payment_options()
        rules = options["country_rules"]
        self.assertTrue(rules["by_country"]["RO"]["postal_required"])
        self.assertTrue(rules["by_country"]["RO"]["region_required"])
        self.assertFalse(rules["by_country"]["AE"]["postal_required"])
        self.assertTrue(rules["by_country"]["AE"]["region_required"])
        self.assertIn("Dubai", rules["by_country"]["AE"]["region_options"])
        self.assertIn("DE", rules["eu_countries"])
        self.assertNotIn("US", rules["eu_countries"])

    def test_profile_default_and_archive_http_routes_require_csrf(self) -> None:
        calls: list[tuple[str, str]] = []
        csrf = "csrf-profile-test-token"
        stub = SimpleNamespace(
            authenticate=lambda _session: {
                "session_hash": "session-hash",
                "csrf_hash": token_hash(csrf),
                "user": {"id": "usr-1"},
            },
            set_default_billing_profile=lambda _auth, profile_id: (
                calls.append(("default", profile_id))
                or {"id": profile_id, "is_default": True}
            ),
            archive_billing_profile=lambda _auth, profile_id: (
                calls.append(("archive", profile_id))
                or {"id": profile_id, "archived": True}
            ),
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {
                "service": stub,
                "config": {
                    "session_cookie": "coresome_session",
                    "csrf_cookie": "coresome_csrf",
                    "public_origin": "https://coresome.eu",
                    "allowed_origins": [],
                },
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        cookies = (
            "coresome_session=session-token; "
            "coresome_csrf=" + csrf
        )
        try:
            denied = urllib.request.Request(
                base + "/api/v1/billing/profiles/profile-1",
                method="DELETE",
                headers={"Cookie": cookies},
            )
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(denied, timeout=5)
            self.assertEqual(caught.exception.code, 403)

            default_request = urllib.request.Request(
                base + "/api/v1/billing/profiles/profile-1/default",
                data=b"{}",
                method="POST",
                headers={
                    "Cookie": cookies,
                    "X-CSRF-Token": csrf,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(default_request, timeout=5) as response:
                self.assertEqual(response.status, 200)

            archive_request = urllib.request.Request(
                base + "/api/v1/billing/profiles/profile-1",
                method="DELETE",
                headers={"Cookie": cookies, "X-CSRF-Token": csrf},
            )
            with urllib.request.urlopen(archive_request, timeout=5) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(
                calls,
                [("default", "profile-1"), ("archive", "profile-1")],
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
