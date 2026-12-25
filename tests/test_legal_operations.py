from __future__ import annotations

import json
import sqlite3
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from unittest import mock

from commercial.billing import BillingError
from commercial.bnr import BNRService
from commercial.legal_ops import LegalOperationsError
from commercial.server import CommercialHTTPServer, Handler
from commercial.service import ServiceError
from commercial.transactional_email import render_template
from tests.test_commercial_platform import CommercialFixture, SSH_KEY
from tests.test_phase5_billing import BNR_XML, FakeRevolut


class LegalOperationsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CommercialFixture()
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                (time.time(), self.fixture.admin["id"]),
            )
            now = time.time()
            connection.execute(
                """
                INSERT INTO tax_policies(
                    id, version, country_code, customer_type, vat_registered,
                    treatment, rate_basis_points, tax_inclusive, reverse_charge,
                    invoice_note, status, approved_by, approved_at, evidence_ref,
                    revolut_currency_ready, smartbill_currency_ready,
                    created_at, updated_at
                ) VALUES (
                    'legal-test-us', 1, 'US', 'BUSINESS', 'ANY',
                    'US_TEST_POLICY', 0, 0, 0, 'Synthetic test policy.',
                    'APPROVED', 'test-accountant', ?, 'tests/test_legal_operations.py',
                    1, 1, ?, ?
                )
                """,
                (now, now, now),
            )
        finally:
            connection.close()
        self._configure_checkout()

    def tearDown(self) -> None:
        self.fixture.close()

    def _configure_checkout(self) -> None:
        config = self.fixture.config
        config["payments"]["enabled"] = True
        config["payments"]["checkout_enabled"] = True
        config["payments"]["return_url"] = "https://coresome.eu/dashboard/billing?payment=return"
        config["payments"]["cancel_url"] = "https://coresome.eu/dashboard/billing?payment=cancelled"
        config["payments"]["webhook_url"] = "https://coresome.eu/api/v1/payments/revolut/webhook"
        billing = self.fixture.service.billing
        billing._revolut = FakeRevolut()
        billing.bnr = BNRService(
            billing.database,
            fetcher=lambda _url: BNR_XML,
            clock=lambda: datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc),
        )

    def _profile(self) -> dict:
        return {
            "account_type": "BUSINESS",
            "full_name": "Legal Buyer",
            "legal_company_name": "Legal Buyer LLC",
            "billing_email": "billing@legal-buyer.example",
            "country_code": "US",
            "region": "California",
            "city": "San Francisco",
            "postal_code": "94107",
            "address_line1": "1 Test Street",
            "address_line2": "",
            "tax_id": "US-LEGAL-1",
            "vat_id": "",
        }

    def _order(self, *, immediate: bool = False, acknowledged: bool = False) -> dict:
        payload = {
            "credit_amount_usd": "25.00",
            "billing_profile": self._profile(),
            "accept_terms": True,
            "acknowledge_privacy": True,
            "terms_version": self.fixture.config["billing"]["terms_version"],
            "privacy_version": self.fixture.config["billing"]["privacy_version"],
            "request_immediate_performance": immediate,
            "immediate_performance_acknowledged": acknowledged,
        }
        return self.fixture.service.billing.create_payment_order(
            self.fixture.customer["id"],
            payload,
            idempotency_key=f"legal-order-{time.time_ns()}",
            ip_hash="a" * 64,
            user_agent="legal-test",
        )

    def _new_approved_user(self, email: str = "rights@example.test") -> tuple[dict, dict]:
        password = "Rights-User-Password-42!"
        user = self.fixture.service.create_user_direct(
            email=email,
            display_name="Rights User",
            password=password,
            role="customer",
            status="APPROVED",
            email_verified=True,
        )
        return user, self.fixture._auth(email, password)

    def test_registration_requires_versions_and_records_immutable_acceptances(self) -> None:
        invite = self.fixture.service.admin_create_invite(
            self.fixture.admin_auth,
            {"email": "legal-register@example.test", "ttl_hours": 2},
        )["invite_code"]
        base = {
            "email": "legal-register@example.test",
            "display_name": "Legal Register",
            "password": "Legal-Register-Password-42!",
            "confirm_password": "Legal-Register-Password-42!",
            "invite_code": invite,
        }
        with self.assertRaises(ServiceError) as missing:
            self.fixture.service.register(base)
        self.assertEqual(missing.exception.code, "TERMS_ACCEPTANCE_REQUIRED")
        with self.assertRaises(ServiceError) as stale:
            self.fixture.service.register(
                {
                    **base,
                    **self.fixture.legal_registration_fields(),
                    "terms_version": "stale-version",
                }
            )
        self.assertEqual(stale.exception.code, "TERMS_VERSION_CHANGED")
        accepted = self.fixture.service.register(
            {**base, **self.fixture.legal_registration_fields()}
        )
        self.assertTrue(accepted["accepted"])
        connection = self.fixture.service.database.connect()
        try:
            user = connection.execute(
                "SELECT id FROM users WHERE email = 'legal-register@example.test'"
            ).fetchone()
            rows = connection.execute(
                "SELECT * FROM legal_acceptances WHERE user_id = ? ORDER BY document_slug",
                (user["id"],),
            ).fetchall()
            self.assertEqual({row["document_slug"] for row in rows}, {"privacy", "terms"})
            self.assertTrue(all(row["context"] == "REGISTRATION" for row in rows))
            self.assertTrue(all(len(row["content_sha256"]) == 64 for row in rows))
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE legal_acceptances SET document_version = 'tampered' WHERE id = ?",
                    (rows[0]["id"],),
                )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "DELETE FROM legal_acceptances WHERE id = ?", (rows[0]["id"],)
                )
        finally:
            connection.close()

    def test_public_catalog_exposes_current_versions_and_separate_consent_text(self) -> None:
        catalog = self.fixture.service.public_legal_documents()
        self.assertEqual(catalog["package"]["version"], "commercial-2026-12-25")
        self.assertEqual(len(catalog["documents"]), 30)
        self.assertEqual(
            {item["language"] for item in catalog["documents"]}, {"en", "ro"}
        )
        self.assertTrue(
            all(
                item["version"] == "commercial-2026-12-25"
                and item["public_path"].startswith("/legal/")
                for item in catalog["documents"]
            )
        )
        self.assertEqual(
            {item["slug"] for item in catalog["registration_requirements"]},
            {"terms", "privacy"},
        )
        self.assertEqual(len(catalog["checkout_requirements"]), 15)
        consent = catalog["immediate_performance"]
        self.assertTrue(consent["separate_from_terms"])
        self.assertEqual(len(consent["statement_sha256"]), 64)
        self.assertIn("proportionate", consent["statement"].lower())
        english = self.fixture.service.public_legal_document("en", "terms")
        romanian = self.fixture.service.public_legal_document("ro", "terms")
        self.assertEqual(english["version"], "commercial-2026-12-25")
        self.assertIn("Terms of Service", english["body_markdown"])
        self.assertIn("Termeni", romanian["body_markdown"])
        self.assertEqual(english["available_languages"], ["en", "ro"])

    def test_checkout_records_each_versioned_policy_and_optional_immediate_consent(self) -> None:
        order = self._order(immediate=True, acknowledged=True)
        connection = self.fixture.service.database.connect()
        try:
            acceptances = connection.execute(
                "SELECT * FROM legal_acceptances WHERE order_reference = ? ORDER BY document_slug",
                (order["id"],),
            ).fetchall()
            consent = connection.execute(
                "SELECT * FROM immediate_performance_consents WHERE contract_reference = ?",
                (order["id"],),
            ).fetchall()
            self.assertEqual(len(acceptances), 15)
            self.assertIn("terms", {row["document_slug"] for row in acceptances})
            self.assertIn("privacy", {row["document_slug"] for row in acceptances})
            self.assertTrue(all(row["context"] == "CHECKOUT" for row in acceptances))
            self.assertEqual(len(consent), 1)
            self.assertEqual(consent[0]["service_type"], "SERVICE_CREDIT_PURCHASE")
            self.assertEqual(consent[0]["immediate_requested"], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE immediate_performance_consents SET statement = 'tampered' WHERE id = ?",
                    (consent[0]["id"],),
                )
        finally:
            connection.close()
        with self.assertRaises(BillingError) as missing_request:
            self._order(immediate=False, acknowledged=True)
        self.assertEqual(
            missing_request.exception.code,
            "IMMEDIATE_PERFORMANCE_REQUEST_REQUIRED",
        )
        with self.assertRaises(BillingError) as missing_ack:
            self._order(immediate=True, acknowledged=False)
        self.assertEqual(
            missing_ack.exception.code,
            "IMMEDIATE_PERFORMANCE_ACK_REQUIRED",
        )

    def test_existing_customer_reacceptance_and_change_notice_are_idempotent(self) -> None:
        before = self.fixture.service.account_legal_overview(
            self.fixture.customer_auth
        )["reacceptance"]
        self.assertTrue(before["required"])
        self.assertEqual(
            {item["slug"] for item in before["documents"]},
            {"terms", "privacy"},
        )
        self.fixture.service.transactional_email.config["enabled"] = True
        queued = self.fixture.service.legal.ensure_contract_change_notices(
            self.fixture.service.transactional_email
        )
        self.assertGreaterEqual(queued, 2)
        self.assertEqual(
            self.fixture.service.legal.ensure_contract_change_notices(
                self.fixture.service.transactional_email
            ),
            0,
        )
        connection = self.fixture.service.database.connect()
        try:
            notice = connection.execute(
                """
                SELECT * FROM transactional_email_outbox
                WHERE user_id = ? AND template = 'legal_notice'
                """,
                (self.fixture.customer["id"],),
            ).fetchone()
            self.assertIsNotNone(notice)
            self.assertEqual(
                notice["deduplication_key"],
                "legal-reacceptance:"
                + str(self.fixture.customer["id"])
                + ":commercial-2026-12-25",
            )
            connection.execute(
                """
                UPDATE transactional_email_outbox
                SET status = 'CANCELLED', last_error = 'legal_package_rollback'
                WHERE id = ?
                """,
                (notice["id"],),
            )
        finally:
            connection.close()
        self.assertEqual(
            self.fixture.service.legal.ensure_contract_change_notices(
                self.fixture.service.transactional_email
            ),
            1,
        )
        connection = self.fixture.service.database.connect()
        try:
            reactivated = connection.execute(
                "SELECT status FROM transactional_email_outbox WHERE id = ?",
                (notice["id"],),
            ).fetchone()
            self.assertIn(
                reactivated["status"], {"QUEUED", "PENDING_CREDENTIALS"}
            )
        finally:
            connection.close()
        documents = {
            item["slug"]: item for item in before["documents"]
        }
        accepted = self.fixture.service.accept_updated_legal_documents(
            self.fixture.customer_auth,
            {
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": documents["terms"]["version"],
                "privacy_version": documents["privacy"]["version"],
            },
            ip_hash="d" * 64,
            user_agent="legal-reacceptance-test",
        )
        self.assertTrue(accepted["accepted"])
        self.assertFalse(accepted["pending"]["required"])
        connection = self.fixture.service.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM legal_acceptances
                WHERE user_id = ? AND context = 'REACCEPTANCE'
                ORDER BY document_slug
                """,
                (self.fixture.customer["id"],),
            ).fetchall()
            self.assertEqual(
                [row["document_slug"] for row in rows],
                ["privacy", "terms"],
            )
            self.assertTrue(all(row["order_reference"] == "commercial-2026-12-25" for row in rows))
        finally:
            connection.close()
        replay = self.fixture.service.accept_updated_legal_documents(
            self.fixture.customer_auth,
            {
                "accept_terms": True,
                "acknowledge_privacy": True,
                "terms_version": "commercial-2026-12-25",
                "privacy_version": "commercial-2026-12-25",
            },
        )
        self.assertEqual(
            {item["id"] for item in accepted["acceptances"]},
            {item["id"] for item in replay["acceptances"]},
        )
        rendered = render_template(
            "legal_notice",
            {
                "display_name": "Customer",
                "package_version": "commercial-2026-12-25",
                "effective_date": "2026-12-25",
                "terms_path": "/legal/en/terms",
                "privacy_path": "/legal/en/privacy",
                "review_path": "/dashboard/legal",
            },
            base_url="https://coresome.eu",
        )
        self.assertIn("commercial-2026-12-25", rendered.text)
        self.assertIn("https://coresome.eu/legal/en/terms", rendered.text)
        self.assertIn("https://coresome.eu/dashboard/legal", rendered.text)

    def test_activation_retires_legacy_documents_without_rewriting_acceptance(self) -> None:
        legacy_id = "doc-terms-en-commercial-2026-12-24"
        acceptance_id = "lacc-legacy-preserved"
        now = time.time()
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO legal_documents(
                    id, slug, title, category, version, language, status,
                    body_source, public_path, content_sha256,
                    required_at_registration, required_at_checkout,
                    published_at, effective_at, metadata_json, created_at, updated_at
                ) VALUES (?, 'terms', 'Legacy Terms', 'Commercial Terms',
                          'commercial-2026-12-24', 'en', 'ACTIVE', 'public-page',
                          '/terms', ?, 1, 1, ?, ?, '{}', ?, ?)
                """,
                (legacy_id, "a" * 64, now, now, now, now),
            )
            connection.execute(
                """
                INSERT INTO legal_acceptances(
                    id, user_id, document_id, document_slug,
                    document_version, language, context, order_reference,
                    acceptance_kind, evidence_key, content_sha256,
                    ip_hash, user_agent, evidence_json, accepted_at
                ) VALUES (?, ?, ?, 'terms', 'commercial-2026-12-24', 'en',
                          'REGISTRATION', '', 'CONTRACT_ACCEPTANCE', ?, ?, '', '',
                          '{}', ?)
                """,
                (
                    acceptance_id,
                    self.fixture.customer["id"],
                    legacy_id,
                    "legacy-evidence-" + legacy_id,
                    "a" * 64,
                    now,
                ),
            )
        finally:
            connection.close()
        self.fixture.service.legal.ensure_active_documents()
        connection = self.fixture.service.database.connect()
        try:
            legacy = connection.execute(
                "SELECT status FROM legal_documents WHERE id = ?", (legacy_id,)
            ).fetchone()
            acceptance = connection.execute(
                "SELECT * FROM legal_acceptances WHERE id = ?", (acceptance_id,)
            ).fetchone()
            self.assertEqual(legacy["status"], "RETIRED")
            self.assertEqual(acceptance["document_version"], "commercial-2026-12-24")
            self.assertEqual(acceptance["content_sha256"], "a" * 64)
        finally:
            connection.close()

    def test_withdrawal_is_one_time_receipted_matched_and_never_auto_refunds(self) -> None:
        order = self._order()
        payload = {
            "consumer_name": "Customer A",
            "email": "customer-a@coresome.test",
            "contract_reference": order["id"],
            "service_description": "USD service-credit purchase",
            "confirm_withdrawal": True,
            "acknowledge_effect": True,
        }
        result = self.fixture.service.submit_consumer_withdrawal(
            payload,
            idempotency_key="withdrawal-test-key-1",
            ip_hash="b" * 64,
            user_agent="withdrawal-test",
        )
        replay = self.fixture.service.submit_consumer_withdrawal(
            payload,
            idempotency_key="withdrawal-test-key-1",
            ip_hash="b" * 64,
        )
        self.assertTrue(result["accepted"])
        self.assertTrue(result["request"]["contract_matched"])
        self.assertEqual(result["receipt"]["receipt_reference"], replay["receipt"]["receipt_reference"])
        self.assertTrue(replay["idempotent_replay"])
        self.assertIn("does not decide", result["receipt"]["confirmation"])
        connection = self.fixture.service.database.connect()
        try:
            receipt = connection.execute(
                "SELECT * FROM consumer_withdrawal_receipts WHERE request_id = ?",
                (result["request"]["id"],),
            ).fetchone()
            self.assertEqual(len(receipt["content_sha256"]), 64)
            self.assertEqual(
                connection.execute("SELECT count(*) FROM payment_refunds").fetchone()[0],
                0,
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE consumer_withdrawal_receipts SET receipt_json = '{}' WHERE id = ?",
                    (receipt["id"],),
                )
        finally:
            connection.close()
        reviewed = self.fixture.service.admin_review_consumer_withdrawal(
            self.fixture.admin_auth,
            result["request"]["id"],
            {"status": "APPROVED", "decision_basis": "Verified consumer contract within statutory period"},
        )
        self.assertEqual(reviewed["status"], "APPROVED")
        overview = self.fixture.service.admin_legal_overview(self.fixture.admin_auth)
        self.assertEqual(len(overview["compensation_cases"]), 1)
        self.assertEqual(overview["compensation_cases"][0]["case_type"], "WITHDRAWAL")

    def test_unmatched_withdrawal_returns_neutral_receipt_without_account_disclosure(self) -> None:
        result = self.fixture.service.submit_consumer_withdrawal(
            {
                "consumer_name": "Unknown Person",
                "email": "unknown@example.test",
                "contract_reference": "not-a-known-reference",
                "service_description": "Claimed Coresome contract",
                "confirm_withdrawal": True,
                "acknowledge_effect": True,
            },
            idempotency_key="unknown-withdrawal-1",
            ip_hash="c" * 64,
        )
        self.assertTrue(result["accepted"])
        self.assertFalse(result["request"]["contract_matched"])
        self.assertNotIn("matched_user_id", result)
        self.assertNotIn("customer-a@coresome.test", json.dumps(result))

    def test_privacy_export_is_scoped_temporary_and_excludes_secrets(self) -> None:
        request = self.fixture.service.create_privacy_request(
            self.fixture.customer_auth, {"request_type": "EXPORT"}
        )
        self.assertEqual(request["status"], "COMPLETED")
        artifact_id = request["artifact"]["id"]
        data, filename = self.fixture.service.download_privacy_export(
            self.fixture.customer_auth, artifact_id
        )
        exported = json.loads(data)
        self.assertEqual(exported["account"]["email"], "customer-a@coresome.test")
        self.assertNotIn("password_hash", data.decode("utf-8"))
        self.assertNotIn("session_token", data.decode("utf-8"))
        self.assertIn("legal_acceptances", exported)
        self.assertTrue(filename.endswith(".json"))
        with self.assertRaises(ServiceError) as foreign:
            self.fixture.service.download_privacy_export(
                self.fixture.other_auth, artifact_id
            )
        self.assertEqual(foreign.exception.code, "EXPORT_NOT_FOUND")

    def test_scoped_hold_blocks_erasure_until_released_then_retains_financial_records(self) -> None:
        order = self._order()
        user, auth = self._new_approved_user("erasure@example.test")
        self.fixture.service.billing.manual_adjust_real_credit(
            user["id"],
            amount_usd="10.00",
            entry_type="ADMIN_ADJUSTMENT",
            reason="Test credit for retained financial ledger",
            actor="test",
            idempotency_key="erasure-financial-setup",
        )
        request = self.fixture.service.create_privacy_request(
            auth, {"request_type": "DELETION", "details": "Delete account identity"}
        )
        hold = self.fixture.service.admin_create_legal_hold(
            self.fixture.admin_auth,
            {
                "user_id": user["id"],
                "scope_type": "ACCOUNT",
                "classification": "SECURITY",
                "reason": "Authority preservation request for active security review",
                "authority_reference": "TEST-AUTH-1",
                "evidence_reference": "test-only-evidence",
                "review_at": time.time() + 86400,
            },
        )
        blocked = self.fixture.service.admin_update_privacy_request(
            self.fixture.admin_auth,
            request["id"],
            {"action": "EXECUTE_ERASURE", "response_summary": "Verified erasure request with active hold"},
        )
        self.assertEqual(blocked["status"], "BLOCKED_LEGAL_HOLD")
        self.fixture.service.admin_release_legal_hold(
            self.fixture.admin_auth,
            hold["id"],
            {"release_reason": "Authority confirmed preservation is no longer required"},
        )
        completed = self.fixture.service.admin_update_privacy_request(
            self.fixture.admin_auth,
            request["id"],
            {"action": "EXECUTE_ERASURE", "response_summary": "Verified erasure completed with statutory finance retention"},
        )
        self.assertEqual(completed["status"], "PARTIALLY_COMPLETED")
        self.assertIn("retained_categories", completed["outcome"])
        connection = self.fixture.service.database.connect()
        try:
            user_row = connection.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
            self.assertTrue(user_row["email"].startswith("deleted+"))
            self.assertEqual(user_row["closed_at"] is not None, True)
            self.assertGreaterEqual(
                connection.execute(
                    "SELECT count(*) FROM real_credit_ledger WHERE user_id = ?", (user["id"],)
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM ssh_keys WHERE user_id = ?", (user["id"],)
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM sessions WHERE user_id = ? AND revoked_at IS NULL", (user["id"],)
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

    def test_account_closure_revokes_access_and_blocks_while_storage_instance_is_active(self) -> None:
        user, auth = self._new_approved_user("closure@example.test")
        request = self.fixture.service.create_account_closure_request(
            auth,
            {
                "reason": "No longer using Coresome",
                "confirm_closure": True,
                "acknowledge_access_loss": True,
            },
        )
        self.assertEqual(request["status"], "REQUESTED")
        key = self.fixture.service.add_ssh_key(
            auth, {"name": "closure-test", "public_key": SSH_KEY}
        )
        offer = self.fixture.service.public_offers({"min_gpus": "3"})["offers"][0]
        connection = self.fixture.service.database.connect()
        try:
            offer_row = connection.execute(
                "SELECT host_id, model FROM offers WHERE public_id = ?",
                (offer["id"],),
            ).fetchone()
            connection.execute(
                """
                INSERT INTO deployments(
                    id, user_id, offer_public_id, host_id, model, template_id,
                    name, gpu_count, vcpus, memory_mb, storage_gb, image,
                    ssh_key_id, status, infra_idempotency_key, pricing_json,
                    funding_mode, created_at, updated_at
                ) VALUES ('dep-closure-test', ?, ?, ?, ?, 'ubuntu-cuda',
                          'closure-test', 1, 2, 8192, 20, 'sha256:test',
                          ?, 'STOPPED', 'closure-test-key', '{}', 'REAL', ?, ?)
                """,
                (
                    user["id"],
                    offer["id"],
                    offer_row["host_id"],
                    offer_row["model"],
                    key["id"],
                    time.time(),
                    time.time(),
                ),
            )
        finally:
            connection.close()
        blocked = self.fixture.service.admin_update_account_closure(
            self.fixture.admin_auth,
            request["id"],
            {"action": "COMPLETE", "decision_note": "Closure requested by verified customer"},
        )
        self.assertEqual(blocked["status"], "BLOCKED_ACTIVE_RESOURCES")
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                "UPDATE deployments SET status = 'TERMINATED', terminated_at = ? WHERE id = 'dep-closure-test'",
                (time.time(),),
            )
        finally:
            connection.close()
        completed = self.fixture.service.admin_update_account_closure(
            self.fixture.admin_auth,
            request["id"],
            {"action": "COMPLETE", "decision_note": "All compute and retained storage terminated; closure approved"},
        )
        self.assertEqual(completed["status"], "COMPLETED")
        login = self.fixture.service.login(
            {
                "email": "closure@example.test",
                "password": "Rights-User-Password-42!",
            }
        )
        closed_auth = self.fixture.service.authenticate(login["session_token"])
        self.assertIsNotNone(closed_auth)
        with self.assertRaises(ServiceError) as closed:
            self.fixture.service.account_legal_overview(closed_auth)
        self.assertIn(closed.exception.code, {"ACCOUNT_CLOSED", "ACCOUNT_SUSPENDED"})
        connection = self.fixture.service.database.connect()
        try:
            row = connection.execute(
                "SELECT closed_at, status FROM users WHERE id = ?", (user["id"],)
            ).fetchone()
            self.assertIsNotNone(row["closed_at"])
            self.assertEqual(row["status"], "SUSPENDED")
        finally:
            connection.close()

    def test_compensation_case_restores_credit_once_and_blocks_premature_completion(self) -> None:
        case = self.fixture.service.admin_create_compensation_case(
            self.fixture.admin_auth,
            {
                "user_id": self.fixture.customer["id"],
                "case_type": "INFRASTRUCTURE_INCIDENT",
                "incident_reference": "INC-LEGAL-1",
                "summary": "Confirmed host outage for the measured unsupported interval",
                "requested_remedy": "Restore the erroneous compute charge",
            },
        )
        action = self.fixture.service.admin_add_compensation_action(
            self.fixture.admin_auth,
            case["id"],
            {
                "action_type": "CREDIT_RESTORE",
                "amount_usd": "2.50",
                "reason": "Restore paid credit for the exact failed interval",
                "evidence": {"interval": "measured-test-only"},
            },
            idempotency_key="case-credit-action-1",
        )
        with self.assertRaises(ServiceError) as premature:
            self.fixture.service.admin_complete_compensation_case(
                self.fixture.admin_auth,
                case["id"],
                {"confirm_completion": True},
            )
        self.assertEqual(premature.exception.code, "CASE_NOT_APPROVED")
        self.fixture.service.admin_review_compensation_action(
            self.fixture.admin_auth, action["id"], {"decision": "APPROVE"}
        )
        self.fixture.service.admin_approve_compensation_case(
            self.fixture.admin_auth,
            case["id"],
            {"confirm_approval": True, "decision_basis": "Verified measured outage and exact charge delta"},
        )
        before = self.fixture.service.billing.wallet_summary(self.fixture.customer["id"])["balance_usd"]
        executed = self.fixture.service.admin_execute_compensation_action(
            self.fixture.admin_auth, action["id"], {}
        )
        self.assertEqual(executed["status"], "EXECUTED")
        after = self.fixture.service.billing.wallet_summary(self.fixture.customer["id"])["balance_usd"]
        self.assertAlmostEqual(after - before, 2.5, places=6)
        replay = self.fixture.service.admin_execute_compensation_action(
            self.fixture.admin_auth, action["id"], {}
        )
        self.assertEqual(replay["status"], "EXECUTED")
        self.assertAlmostEqual(
            self.fixture.service.billing.wallet_summary(self.fixture.customer["id"])["balance_usd"] - before,
            2.5,
            places=6,
        )
        completed = self.fixture.service.admin_complete_compensation_case(
            self.fixture.admin_auth,
            case["id"],
            {"confirm_completion": True},
        )
        self.assertEqual(completed["status"], "COMPLETED")

    def test_compensation_monetary_refund_uses_existing_provider_primitive_and_invoice_reference(self) -> None:
        order = self._order()
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                "UPDATE payment_orders SET status = 'COMPLETED', completed_at = ? WHERE id = ?",
                (time.time(), order["id"]),
            )
            connection.execute(
                """
                INSERT INTO invoice_records(
                    id, payment_order_id, user_id, provider, company_key, series,
                    status, currency, subtotal_minor, tax_minor, total_minor,
                    tax_treatment, tax_rate_basis_points, customer_snapshot_json,
                    lines_json, external_number, created_at, updated_at
                ) VALUES ('inv-legal-test', ?, ?, 'smartbill', 'test', 'CORE', 'ISSUED',
                          'USD', 2500, 0, 2500, 'US_TEST_POLICY', 0, '{}', '[]',
                          'CORE-LEGAL-TEST', ?, ?)
                """,
                (order["id"], self.fixture.customer["id"], time.time(), time.time()),
            )
        finally:
            connection.close()
        case = self.fixture.service.admin_create_compensation_case(
            self.fixture.admin_auth,
            {
                "user_id": self.fixture.customer["id"],
                "case_type": "BILLING_ERROR",
                "summary": "Verified duplicate charge and required fiscal correction",
            },
        )
        refund_action = self.fixture.service.admin_add_compensation_action(
            self.fixture.admin_auth,
            case["id"],
            {
                "action_type": "MONETARY_REFUND",
                "reference_id": order["id"],
                "amount_minor": 500,
                "reason": "Return the verified duplicate charge through Revolut",
            },
            idempotency_key="refund-case-action-1",
        )
        invoice_action = self.fixture.service.admin_add_compensation_action(
            self.fixture.admin_auth,
            case["id"],
            {
                "action_type": "INVOICE_CORRECTION",
                "reference_id": "inv-legal-test",
                "external_reference": "CORE-STORNO-LEGAL-1",
                "reason": "Record the verified SmartBill storno reference without issuing a new remote document",
            },
            idempotency_key="invoice-case-action-1",
        )
        for action in (refund_action, invoice_action):
            self.fixture.service.admin_review_compensation_action(
                self.fixture.admin_auth, action["id"], {"decision": "APPROVE"}
            )
        self.fixture.service.admin_approve_compensation_case(
            self.fixture.admin_auth,
            case["id"],
            {"confirm_approval": True, "decision_basis": "Verified duplicate payment and fiscal reference"},
        )
        provider = mock.Mock(return_value={"id": "ref-test", "status": "PENDING"})
        with mock.patch.object(self.fixture.service.billing, "refund_payment_order", provider):
            refund_result = self.fixture.service.admin_execute_compensation_action(
                self.fixture.admin_auth,
                refund_action["id"],
                {"confirm_provider_refund": True},
            )
        provider.assert_called_once()
        self.assertEqual(refund_result["status"], "EXECUTED")
        invoice_result = self.fixture.service.admin_execute_compensation_action(
            self.fixture.admin_auth, invoice_action["id"], {}
        )
        self.assertEqual(invoice_result["status"], "EXECUTED")
        self.assertFalse(invoice_result["outcome"]["provider_side_correction"])
        self.assertTrue(invoice_result["outcome"]["verification_required"])

    def test_failed_remedy_keeps_idempotency_and_can_be_retried_after_review(self) -> None:
        order = self._order()
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                "UPDATE payment_orders SET status = 'COMPLETED', completed_at = ? WHERE id = ?",
                (time.time(), order["id"]),
            )
        finally:
            connection.close()
        case = self.fixture.service.admin_create_compensation_case(
            self.fixture.admin_auth,
            {
                "user_id": self.fixture.customer["id"],
                "case_type": "BILLING_ERROR",
                "summary": "Provider refund requires safe idempotent retry reconciliation",
            },
        )
        action = self.fixture.service.admin_add_compensation_action(
            self.fixture.admin_auth,
            case["id"],
            {
                "action_type": "MONETARY_REFUND",
                "reference_id": order["id"],
                "amount_minor": 500,
                "reason": "Retry the same provider idempotency key after outage",
            },
            idempotency_key="retryable-refund-action-1",
        )
        self.fixture.service.admin_review_compensation_action(
            self.fixture.admin_auth, action["id"], {"decision": "APPROVE"}
        )
        self.fixture.service.admin_approve_compensation_case(
            self.fixture.admin_auth,
            case["id"],
            {"confirm_approval": True, "decision_basis": "Verified duplicate charge and approved refund"},
        )
        provider = mock.Mock(side_effect=[RuntimeError("provider timeout"), {"id": "ref-retry", "status": "PENDING"}])
        with mock.patch.object(self.fixture.service.billing, "refund_payment_order", provider):
            with self.assertRaises(ServiceError) as failed:
                self.fixture.service.admin_execute_compensation_action(
                    self.fixture.admin_auth,
                    action["id"],
                    {"confirm_provider_refund": True},
                )
            self.assertEqual(failed.exception.code, "REMEDY_EXECUTION_FAILED")
            retry = self.fixture.service.admin_review_compensation_action(
                self.fixture.admin_auth, action["id"], {"decision": "RETRY"}
            )
            self.assertEqual(retry["status"], "APPROVED")
            executed = self.fixture.service.admin_execute_compensation_action(
                self.fixture.admin_auth,
                action["id"],
                {"confirm_provider_refund": True},
            )
        self.assertEqual(executed["status"], "EXECUTED")
        self.assertEqual(provider.call_count, 2)
        self.assertEqual(
            provider.call_args_list[0].kwargs["idempotency_key"],
            provider.call_args_list[1].kwargs["idempotency_key"],
        )

    def test_retention_dry_run_apply_skips_held_users_and_preserves_audit(self) -> None:
        old = time.time() - 40 * 86400
        connection = self.fixture.service.database.connect()
        try:
            connection.execute(
                """
                INSERT INTO sessions(
                    token_hash, user_id, csrf_hash, created_at, last_seen_at,
                    expires_at, revoked_at
                ) VALUES ('old-held-session', ?, 'csrf', ?, ?, ?, ?),
                         ('old-free-session', ?, 'csrf', ?, ?, ?, ?)
                """,
                (
                    self.fixture.customer["id"], old, old, old, old,
                    self.fixture.other["id"], old, old, old, old,
                ),
            )
            connection.execute(
                """
                INSERT INTO audit_events(
                    actor_user_id, actor_role, action, target_type, target_id,
                    outcome, detail_json, created_at
                ) VALUES (?, 'customer', 'account.login', 'account', ?, 'success', '{}', ?)
                """,
                (self.fixture.other["id"], self.fixture.other["id"], old),
            )
        finally:
            connection.close()
        self.fixture.service.admin_create_legal_hold(
            self.fixture.admin_auth,
            {
                "user_id": self.fixture.customer["id"],
                "scope_type": "ACCOUNT",
                "classification": "SECURITY",
                "reason": "Preserve account security evidence during test review",
                "review_at": time.time() + 86400,
            },
        )
        dry = self.fixture.service.admin_run_retention(
            self.fixture.admin_auth, {"dry_run": True, "data_classes": ["AUTH_SESSIONS"]}
        )
        self.assertEqual(dry["total_candidates"], 2)
        self.assertEqual(dry["total_deleted"], 0)
        self.assertEqual(dry["items"][0]["held_skipped"], 1)
        applied = self.fixture.service.admin_run_retention(
            self.fixture.admin_auth, {"dry_run": False, "data_classes": ["AUTH_SESSIONS"]}
        )
        self.assertEqual(applied["total_deleted"], 1)
        connection = self.fixture.service.database.connect()
        try:
            self.assertEqual(
                connection.execute("SELECT count(*) FROM sessions WHERE token_hash = 'old-held-session'").fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM sessions WHERE token_hash = 'old-free-session'").fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM audit_events WHERE action = 'account.login' AND created_at = ?", (old,)).fetchone()[0],
                1,
            )
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as preserve:
            self.fixture.service.admin_update_retention_policy(
                self.fixture.admin_auth,
                "FINANCIAL_AND_TAX_RECORDS",
                {"retention_days": 3650, "enabled": True, "change_reason": "Attempt invalid disposal"},
            )
        self.assertEqual(preserve.exception.code, "PRESERVE_ONLY_POLICY")

    def test_vendor_register_records_only_verified_public_roles_and_requires_evidence(self) -> None:
        vendors = {item["id"]: item for item in self.fixture.service.legal.list_vendors()}
        self.assertEqual(vendors["smartbill"]["legal_entity"], "Intelligent IT S.R.L.")
        self.assertEqual(vendors["purelymail"]["legal_entity"], "Add Rabbit LLC")
        self.assertEqual(vendors["tailscale"]["legal_entity"], "Tailscale Inc.")
        self.assertEqual(
            vendors["revolut"]["role"], "PROCESSOR_AND_CONTROLLER"
        )
        self.assertEqual(
            vendors["google-public-dns"]["contract_status"], "NOT_A_SUBPROCESSOR"
        )
        with self.assertRaises(ServiceError) as evidence:
            self.fixture.service.admin_update_vendor(
                self.fixture.admin_auth,
                "hostinger",
                {
                    "contract_status": "VERIFIED_EXECUTED",
                    "verification_status": "VERIFIED_CORESOME_EVIDENCE",
                    "evidence_reference": "",
                },
            )
        self.assertEqual(evidence.exception.code, "VENDOR_EVIDENCE_REQUIRED")
        updated = self.fixture.service.admin_update_vendor(
            self.fixture.admin_auth,
            "hostinger",
            {
                "contract_status": "VERIFIED_EXECUTED",
                "verification_status": "VERIFIED_CORESOME_EVIDENCE",
                "evidence_reference": "owner-controlled/contracts/hostinger-test-ref",
                "verified_now": True,
                "next_review_at": time.time() + 180 * 86400,
            },
        )
        self.assertEqual(updated["contract_status"], "VERIFIED_EXECUTED")
        connection = self.fixture.service.database.connect()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM vendor_review_events WHERE vendor_id = 'hostinger'"
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

    def test_sensitive_admin_legal_writes_require_admin_mfa(self) -> None:
        connection = self.fixture.service.database.connect()
        try:
            connection.execute("UPDATE users SET mfa_enrolled_at = NULL WHERE id = ?", (self.fixture.admin["id"],))
        finally:
            connection.close()
        with self.assertRaises(ServiceError) as mfa:
            self.fixture.service.admin_run_retention(
                self.fixture.admin_auth, {"dry_run": True}
            )
        self.assertEqual(mfa.exception.code, "ADMIN_MFA_REQUIRED")

    def test_public_and_private_http_boundaries_for_legal_operations(self) -> None:
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {
                "service": self.fixture.service,
                "config": self.fixture.config,
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_address[1]}"
            with urllib.request.urlopen(
                f"{origin}/api/v1/public/legal-documents", timeout=5
            ) as response:
                public = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(len(public["documents"]), 30)
                self.assertEqual(
                    {item["slug"] for item in public["registration_requirements"]},
                    {"terms", "privacy"},
                )
            with urllib.request.urlopen(
                f"{origin}/api/v1/public/legal-documents/ro/privacy",
                timeout=5,
            ) as response:
                document = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(document["version"], "commercial-2026-12-25")
                self.assertIn("Politica de confidențialitate", document["body_markdown"])
            customer_login = self.fixture.service.login(
                {
                    "email": "customer-a@coresome.test",
                    "password": "Customer-A-Password-42!",
                }
            )
            reacceptance_body = json.dumps(
                {
                    "accept_terms": True,
                    "acknowledge_privacy": True,
                    "terms_version": "commercial-2026-12-25",
                    "privacy_version": "commercial-2026-12-25",
                }
            ).encode()
            reacceptance_request = urllib.request.Request(
                f"{origin}/api/v1/account/legal/reacceptance",
                data=reacceptance_body,
                headers={
                    "Content-Type": "application/json",
                    "Origin": self.fixture.config["public_origin"],
                    "Cookie": (
                        "coresome_session="
                        + customer_login["session_token"]
                        + "; coresome_csrf="
                        + customer_login["csrf_token"]
                    ),
                    "X-CSRF-Token": customer_login["csrf_token"],
                },
                method="POST",
            )
            with urllib.request.urlopen(reacceptance_request, timeout=5) as response:
                accepted = json.loads(response.read())
                self.assertEqual(response.status, 201)
                self.assertTrue(accepted["accepted"])
                self.assertFalse(accepted["pending"]["required"])
            payload = json.dumps(
                {
                    "consumer_name": "HTTP Consumer",
                    "email": "http-consumer@example.test",
                    "contract_reference": "http-contract-1",
                    "service_description": "HTTP withdrawal test",
                    "confirm_withdrawal": True,
                    "acknowledge_effect": True,
                }
            ).encode()
            request = urllib.request.Request(
                f"{origin}/api/v1/consumer-withdrawals",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Origin": self.fixture.config["public_origin"],
                    "Idempotency-Key": "http-withdrawal-test-1",
                },
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                result = json.loads(response.read())
                self.assertEqual(response.status, 201)
                self.assertTrue(result["accepted"])
                self.assertTrue(result["receipt"]["receipt_reference"].startswith("WDR-"))
            for private_path in (
                "/api/v1/account/legal",
                "/api/v1/admin/legal/overview",
            ):
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(f"{origin}{private_path}", timeout=5)
                self.assertEqual(denied.exception.code, 401)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_sqlite_and_postgres_migrations_define_the_same_legal_operations_tables(self) -> None:
        from pathlib import Path
        from scripts.phase14 import deploy_commercial_release

        root = Path(__file__).resolve().parents[1]
        sqlite_sql = (
            root / "commercial/migrations/047_legal_operations.sql"
        ).read_text(encoding="utf-8")
        postgres_sql = (
            root / "commercial/migrations/postgres/024_legal_operations.sql"
        ).read_text(encoding="utf-8")
        tables = (
            "legal_documents",
            "legal_acceptances",
            "immediate_performance_consents",
            "consumer_withdrawal_requests",
            "consumer_withdrawal_receipts",
            "account_closure_requests",
            "legal_holds",
            "privacy_requests",
            "privacy_export_artifacts",
            "compensation_cases",
            "compensation_case_actions",
            "retention_policies",
            "retention_runs",
            "data_processing_vendors",
        )
        for table in tables:
            self.assertIn(f"CREATE TABLE {table}", sqlite_sql)
            self.assertIn(f"CREATE TABLE {table}", postgres_sql)
        for trigger in (
            "legal_acceptances_append_only",
            "immediate_performance_consents_append_only",
            "consumer_withdrawal_receipts_append_only",
            "compensation_case_events_append_only",
            "retention_run_items_append_only",
        ):
            self.assertIn(trigger, postgres_sql)
        self.assertIn(
            (
                "postgres:024_legal_operations",
                Path("commercial/migrations/postgres/024_legal_operations.sql"),
            ),
            deploy_commercial_release.MIGRATIONS,
        )
        notice_sqlite = (
            root / "commercial/migrations/048_legal_contract_notices.sql"
        ).read_text(encoding="utf-8")
        notice_postgres = (
            root / "commercial/migrations/postgres/025_legal_contract_notices.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("legal_notice", notice_sqlite)
        self.assertIn("legal_notice", notice_postgres)
        self.assertIn(
            (
                "postgres:025_legal_contract_notices",
                Path("commercial/migrations/postgres/025_legal_contract_notices.sql"),
            ),
            deploy_commercial_release.MIGRATIONS,
        )

    def test_http_registration_csrf_admin_and_retention_dispatch(self) -> None:
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.fixture.service, "config": self.fixture.config},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin_header = self.fixture.config["public_origin"]
        try:
            origin = f"http://127.0.0.1:{server.server_address[1]}"
            invite = self.fixture.service.admin_create_invite(
                self.fixture.admin_auth,
                {"email": "http-register@example.test", "ttl_hours": 2},
            )["invite_code"]
            register_payload = json.dumps(
                {
                    "email": "http-register@example.test",
                    "display_name": "HTTP Register",
                    "password": "HTTP-Register-Password-42!",
                    "confirm_password": "HTTP-Register-Password-42!",
                    "invite_code": invite,
                    **self.fixture.legal_registration_fields(),
                }
            ).encode()
            register_request = urllib.request.Request(
                f"{origin}/api/v1/auth/register",
                data=register_payload,
                headers={
                    "Content-Type": "application/json",
                    "Origin": origin_header,
                },
                method="POST",
            )
            with urllib.request.urlopen(register_request, timeout=5) as response:
                self.assertEqual(response.status, 202)
                self.assertTrue(json.loads(response.read())["accepted"])
            connection = self.fixture.service.database.connect()
            try:
                connection.execute(
                    "UPDATE users SET mfa_enrolled_at = NULL WHERE id = ?",
                    (self.fixture.admin["id"],),
                )
            finally:
                connection.close()
            login_payload = json.dumps(
                {"email": self.fixture.admin["email"], "password": "Owner-Test-Password-42!"}
            ).encode()
            login_request = urllib.request.Request(
                f"{origin}/api/v1/auth/login",
                data=login_payload,
                headers={"Content-Type": "application/json", "Origin": origin_header},
                method="POST",
            )
            with urllib.request.urlopen(login_request, timeout=5) as response:
                cookies = {
                    item.split("=", 1)[0]: item.split(";", 1)[0].split("=", 1)[1]
                    for item in response.headers.get_all("Set-Cookie", [])
                }
                self.assertIn("coresome_session", cookies)
                self.assertIn("coresome_csrf", cookies)
            connection = self.fixture.service.database.connect()
            try:
                connection.execute(
                    "UPDATE users SET mfa_enrolled_at = ? WHERE id = ?",
                    (time.time(), self.fixture.admin["id"]),
                )
            finally:
                connection.close()
            cookie_header = "; ".join(
                f"{name}={value}" for name, value in cookies.items()
            )
            overview_request = urllib.request.Request(
                f"{origin}/api/v1/admin/legal/overview",
                headers={"Cookie": cookie_header, "Origin": origin_header},
            )
            with urllib.request.urlopen(overview_request, timeout=5) as response:
                overview = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertIn("vendors", overview)
            retention_request = urllib.request.Request(
                f"{origin}/api/v1/admin/legal/retention/run",
                data=json.dumps({"dry_run": True}).encode(),
                headers={
                    "Content-Type": "application/json",
                    "Origin": origin_header,
                    "Cookie": cookie_header,
                    "X-CSRF-Token": cookies["coresome_csrf"],
                },
                method="POST",
            )
            with urllib.request.urlopen(retention_request, timeout=5) as response:
                result = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertTrue(result["dry_run"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
