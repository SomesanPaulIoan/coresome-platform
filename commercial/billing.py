from __future__ import annotations

import hashlib
import csv
import base64
import hmac
import io
import json
import re
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable

from coresome.common import utc_iso

from .bnr import BNRService, BNRUnavailable
from .balance_notifications import (
    BalanceNotificationError,
    BalanceNotificationManager,
)
from .countries import (
    COUNTRY_NAMES,
    EU_COUNTRIES,
    POSTAL_CODE_OPTIONAL_COUNTRIES,
    REGION_REQUIRED_COUNTRIES,
    ROMANIAN_COUNTIES,
    UAE_EMIRATES,
    US_STATE_NAMES,
    normalize_us_region,
    public_country_options,
    public_country_rules,
)
from .fiscal_thresholds import FiscalThresholdError
from .financial_ledger import FinancialLedger, LedgerError
from .invoicing import InvoiceProcessor, SmartBillError
from .money import (
    MoneyError,
    UNITS_PER_USD,
    as_decimal,
    format_minor,
    minor_to_units,
    multiply_minor,
    parse_credit_usd,
    units_to_decimal,
    units_to_display,
    units_to_usd,
    usd_to_units,
)
from .promotions import PromotionError, PromotionPlatform
from .revolut import (
    RevolutClient,
    RevolutConfig,
    RevolutError,
    read_secret_file,
    verify_webhook_signature,
)
from .vies import VIESClient, VIESError


REVOLUT_ORDER_EVENTS = {
    "ORDER_COMPLETED",
    "ORDER_AUTHORISED",
    "ORDER_CANCELLED",
    "ORDER_FAILED",
    "ORDER_PAYMENT_AUTHENTICATION_CHALLENGED",
    "ORDER_PAYMENT_AUTHENTICATED",
    "ORDER_PAYMENT_AUTHORISATION_STARTED",
    "ORDER_PAYMENT_DECLINED",
    "ORDER_PAYMENT_FAILED",
}
REVOLUT_DISPUTE_EVENTS = {
    "DISPUTE_ACTION_REQUIRED",
    "DISPUTE_UNDER_REVIEW",
    "DISPUTE_WON",
    "DISPUTE_LOST",
}
QUOTE_TOKEN_PREFIX = "coresome-quote-v1."
POLICY_GROUP_COUNTRIES = {
    "EU": frozenset(EU_COUNTRIES - {"RO"}),
    "XX": frozenset(COUNTRY_NAMES) - EU_COUNTRIES,
}


def _json_string_list(raw: object, *, upper: bool = True) -> list[str]:
    try:
        value = json.loads(str(raw or "[]"))
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(value, list):
        return []
    items = [str(item).strip() for item in value if str(item).strip()]
    return [item.upper() for item in items] if upper else items


class BillingError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.details = details or {}


class BillingPlatform:
    """Real commercial wallet, checkout, ledger, invoices and reconciliation."""

    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        bnr: BNRService | None = None,
        revolut: RevolutClient | None = None,
        invoices: InvoiceProcessor | None = None,
        vies: VIESClient | None = None,
        threshold_monitor: Any | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.config = config
        self.payments_config = config["payments"]
        self.billing_config = config["billing"]
        self.invoicing_config = config["invoicing"]
        self.company = config["legal_company"]
        self.ledger = FinancialLedger(database)
        self.clock = clock or time.time
        self.promotions = PromotionPlatform(
            database,
            str(config.get("public_origin") or "https://coresome.eu"),
            clock=self.clock,
        )
        self.bnr = bnr or BNRService(database, source_url="https://curs.bnr.ro/nbrfxrates.xml")
        self._revolut = revolut
        self._vies = vies
        self._threshold_monitor = threshold_monitor
        self._checkout_compliance_lock = threading.Lock()
        self.invoices = invoices or InvoiceProcessor(
            database, config, clock=self.clock, bnr=self.bnr
        )
        self.balance_notifications = BalanceNotificationManager(
            database, self.billing_config, clock=self.clock
        )
        self._last_due_reconcile = 0.0

    def _now(self) -> float:
        return float(self.clock())

    @staticmethod
    def _iso(value: float | int | None) -> str | None:
        return utc_iso(float(value)) if value is not None else None

    def _audit(
        self,
        connection: Any,
        action: str,
        *,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        detail: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                actor_user_id, actor_role, action, target_type, target_id,
                outcome, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_user_id,
                actor_role,
                action,
                target_type,
                target_id,
                outcome,
                json.dumps(detail or {}, sort_keys=True),
                now or self._now(),
            ),
        )

    def _revolut_client(self, *, require_webhook: bool = False) -> RevolutClient:
        if self._revolut is None:
            secret_key = read_secret_file(
                self.payments_config["secret_key_file"], label="Revolut secret key"
            )
            webhook_secret = ""
            if require_webhook or self.payments_config.get("webhook_secret_file"):
                webhook_secret = read_secret_file(
                    self.payments_config["webhook_secret_file"],
                    label="Revolut webhook secret",
                )
            self._revolut = RevolutClient(
                RevolutConfig(
                    base_url=str(self.payments_config["api_base_url"]),
                    secret_key=secret_key,
                    webhook_secret=webhook_secret,
                    api_version=str(self.payments_config["api_version"]),
                    environment=str(self.payments_config.get("environment") or "production"),
                )
            )
        return self._revolut

    def _vies_client(self) -> VIESClient:
        if self._vies is None:
            self._vies = VIESClient()
        return self._vies

    def set_threshold_monitor(self, monitor: Any) -> None:
        self._threshold_monitor = monitor

    def checkout_allowed(self, user_id: str) -> bool:
        """Return whether commercial checkout is enabled for an approved account.

        Customer authentication and account approval are enforced before this
        method is reached. Eligibility for a particular country, customer type
        and VAT classification is separately required when a quote is built.
        ``user_id`` remains in the signature to keep existing wallet and service
        callers stable; it is deliberately not used as a beta allowlist.
        """
        del user_id
        return bool(
            self.payments_config.get("enabled")
            and self.payments_config.get("checkout_enabled")
        )

    def payment_options(self) -> dict[str, Any]:
        billing = self.billing_config
        minimum = Decimal(str(self.payments_config["minimum_credit_usd"]))
        maximum = Decimal(str(self.payments_config["maximum_credit_usd"]))
        return {
            "payments_enabled": bool(self.payments_config.get("enabled")),
            "checkout_enabled": bool(self.payments_config.get("checkout_enabled")),
            "checkout_scope": "all_approved_accounts",
            "provider": "revolut",
            "environment": str(self.payments_config.get("environment") or "production"),
            "api_version": self.payments_config["api_version"],
            "return_url": self.payments_config.get("return_url"),
            "cancel_url": self.payments_config.get("cancel_url"),
            "webhook_url": self.payments_config.get("webhook_url"),
            "currency": "USD",
            "minimum_credit_usd": format(minimum, ".2f"),
            "maximum_credit_usd": format(maximum, ".2f"),
            "suggested_credit_usd": [
                format(Decimal(str(value)), ".2f")
                for value in self.payments_config["suggested_credit_usd"]
            ],
            "low_balance_threshold_usd": format(
                Decimal(str(billing["low_balance_threshold_usd"])), ".2f"
            ),
            "terms_version": billing["terms_version"],
            "privacy_version": billing["privacy_version"],
            "invoicing_enabled": bool(self.invoicing_config.get("enabled")),
            "countries": public_country_options(),
            "romanian_counties": list(ROMANIAN_COUNTIES),
            "country_rules": public_country_rules(),
            "checkout_contexts": self._checkout_contexts(),
            "legal_company": {
                "legal_name": self.company["legal_name"],
                "tax_id": self.company["tax_id"],
                "trade_registry_number": self.company["trade_registry_number"],
                "registered_address": self.company["registered_address"],
                "country_code": self.company["country_code"],
            },
        }

    def _validate_profile_payload(self, payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise BillingError(400, "INVALID_BILLING_PROFILE", "Billing profile must be an object")
        account_type = str(payload.get("account_type") or "").strip().upper()
        if account_type not in {"INDIVIDUAL", "BUSINESS"}:
            raise BillingError(400, "INVALID_BILLING_PROFILE", "Select Individual or Business")

        def text(field: str, *, required: bool = True, maximum: int = 200) -> str:
            value = str(payload.get(field) or "").strip()
            if required and not value:
                raise BillingError(400, "INVALID_BILLING_PROFILE", f"{field.replace('_', ' ')} is required")
            if len(value) > maximum or "\n" in value or "\r" in value:
                raise BillingError(400, "INVALID_BILLING_PROFILE", f"{field.replace('_', ' ')} is invalid")
            return value

        country_code = text("country_code", maximum=2).upper()
        if country_code not in COUNTRY_NAMES:
            raise BillingError(400, "INVALID_COUNTRY", "Select a valid ISO country code")
        email = text("billing_email", maximum=254).lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise BillingError(400, "INVALID_BILLING_PROFILE", "Billing email is invalid")
        full_name = text("full_name", maximum=200)
        region = text("region", required=False, maximum=120)
        if country_code == "RO":
            if not region or region not in ROMANIAN_COUNTIES:
                raise BillingError(400, "INVALID_REGION", "Select a Romanian county or București")
        elif country_code == "AE":
            if not region or region not in UAE_EMIRATES:
                raise BillingError(400, "INVALID_REGION", "Select a United Arab Emirates emirate")
        elif country_code == "US":
            normalized_us_state = normalize_us_region(region)
            if not normalized_us_state:
                raise BillingError(400, "INVALID_REGION", "Select a valid U.S. state")
            region = normalized_us_state
        elif country_code in REGION_REQUIRED_COUNTRIES and not region:
            raise BillingError(400, "INVALID_REGION", "County, state or province is required for this country")
        city = text("city", maximum=120)
        postal = text(
            "postal_code",
            required=country_code not in POSTAL_CODE_OPTIONAL_COUNTRIES,
            maximum=24,
        )
        if country_code == "RO" and not re.fullmatch(r"[0-9]{6}", postal):
            raise BillingError(400, "INVALID_POSTAL_CODE", "Romanian postal codes must contain 6 digits")
        if country_code == "US" and not re.fullmatch(r"[0-9]{5}(?:-[0-9]{4})?", postal):
            raise BillingError(400, "INVALID_POSTAL_CODE", "US ZIP codes must be 5 digits or ZIP+4")
        if country_code == "CA" and not re.fullmatch(r"[A-Za-z][0-9][A-Za-z] ?[0-9][A-Za-z][0-9]", postal):
            raise BillingError(400, "INVALID_POSTAL_CODE", "Canadian postal code is invalid")
        if country_code == "AE" and postal and not re.fullmatch(r"[A-Za-z0-9 .-]{3,24}", postal):
            raise BillingError(
                400,
                "INVALID_POSTAL_CODE",
                "Enter a valid UAE postal address or P.O. Box, or leave it blank",
            )
        address1 = text("address_line1", maximum=200)
        address2 = text("address_line2", required=False, maximum=200)
        legal_company_name = text("legal_company_name", required=False, maximum=240)
        tax_id = text("tax_id", required=False, maximum=64)
        vat_id = text("vat_id", required=False, maximum=64)
        trade_registry_number = text("trade_registry_number", required=False, maximum=80)
        profile_label = text("profile_label", required=False, maximum=120)
        requested_vat_status = str(payload.get("vat_status") or "").strip().upper()
        if account_type == "INDIVIDUAL":
            vat_status = "NOT_APPLICABLE"
        else:
            if not requested_vat_status:
                requested_vat_status = (
                    "VAT_REGISTERED"
                    if vat_id
                    else "NOT_VAT_REGISTERED"
                )
            if requested_vat_status not in {
                "VAT_REGISTERED",
                "NOT_VAT_REGISTERED",
            }:
                raise BillingError(
                    400,
                    "INVALID_VAT_STATUS",
                    "Select VAT registered or not VAT registered for this business",
                )
            vat_status = requested_vat_status
        if account_type == "BUSINESS":
            if len(legal_company_name) < 2:
                raise BillingError(
                    400,
                    "INVALID_BILLING_PROFILE",
                    "Legal company name is required for business billing",
                )
            if country_code == "RO" and len(tax_id) < 2:
                raise BillingError(
                    400,
                    "INVALID_TAX_ID",
                    "The Romanian company tax identification number is required",
                )
            if vat_status == "VAT_REGISTERED" and country_code in EU_COUNTRIES:
                normalized_vat = re.sub(r"[\s.-]+", "", vat_id).upper()
                prefix = normalized_vat[:2]
                expected_prefix = {"GR": {"EL", "GR"}}.get(
                    country_code, {country_code}
                )
                if (
                    not normalized_vat
                    or prefix not in expected_prefix
                    or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,13}", normalized_vat)
                ):
                    raise BillingError(
                        400,
                        "INVALID_VAT_ID",
                        "Enter a valid VAT identification number beginning with the customer's country code",
                    )
                vat_id = normalized_vat
            elif vat_status == "VAT_REGISTERED" and country_code == "AE":
                if not re.fullmatch(r"[0-9]{15}", tax_id):
                    raise BillingError(
                        400,
                        "INVALID_TAX_ID",
                        "Enter the 15-digit United Arab Emirates Tax Registration Number",
                    )
            elif vat_status == "VAT_REGISTERED" and len(vat_id) < 2:
                raise BillingError(
                    400,
                    "INVALID_VAT_ID",
                    "Enter the customer's VAT or tax registration number",
                )
            if vat_status == "NOT_VAT_REGISTERED":
                vat_id = ""
        else:
            legal_company_name = ""
            tax_id = ""
            vat_id = ""
            trade_registry_number = ""
        return {
            "id": str(payload.get("id") or "").strip() or None,
            "account_type": account_type,
            "full_name": full_name,
            "legal_company_name": legal_company_name or None,
            "billing_email": email,
            "country_code": country_code,
            "region": region,
            "city": city,
            "postal_code": postal,
            "address_line1": address1,
            "address_line2": address2,
            "tax_id": tax_id or None,
            "vat_id": vat_id or None,
            "trade_registry_number": trade_registry_number or None,
            "profile_label": profile_label,
            "vat_status": vat_status,
            "is_default": bool(payload.get("is_default", False)),
        }

    def save_billing_profile(self, user_id: str, payload: Any) -> dict[str, Any]:
        profile = self._validate_profile_payload(payload)
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = None
                if profile["id"]:
                    existing = connection.execute(
                        "SELECT * FROM billing_profiles WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                        (profile["id"], user_id),
                    ).fetchone()
                    if existing is None:
                        raise BillingError(404, "BILLING_PROFILE_NOT_FOUND", "Billing profile not found")
                count = connection.execute(
                    "SELECT count(*) FROM billing_profiles WHERE user_id = ? AND archived_at IS NULL",
                    (user_id,),
                ).fetchone()[0]
                make_default = bool(
                    profile["is_default"]
                    or int(count) == 0
                    or (existing is not None and bool(existing["is_default"]))
                )
                if make_default:
                    connection.execute(
                        "UPDATE billing_profiles SET is_default = 0, updated_at = ? WHERE user_id = ? AND is_default = 1",
                        (now, user_id),
                    )
                profile_id = profile["id"] or f"bp-{uuid.uuid4()}"
                values = (
                    profile["account_type"], profile["full_name"], profile["legal_company_name"],
                    profile["billing_email"], profile["country_code"], profile["region"],
                    profile["city"], profile["postal_code"], profile["address_line1"],
                    profile["address_line2"], profile["tax_id"], profile["vat_id"],
                    profile["trade_registry_number"], profile["profile_label"],
                    profile["vat_status"], int(make_default), now,
                )
                if existing is None:
                    connection.execute(
                        """
                        INSERT INTO billing_profiles(
                            account_type, full_name, legal_company_name, billing_email,
                            country_code, region, city, postal_code, address_line1,
                            address_line2, tax_id, vat_id, trade_registry_number,
                            profile_label, vat_status, is_default, updated_at,
                            id, user_id, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        values + (profile_id, user_id, now),
                    )
                else:
                    connection.execute(
                        """
                        UPDATE billing_profiles SET
                            account_type = ?, full_name = ?, legal_company_name = ?,
                            billing_email = ?, country_code = ?, region = ?, city = ?,
                            postal_code = ?, address_line1 = ?, address_line2 = ?,
                            tax_id = ?, vat_id = ?, trade_registry_number = ?,
                            profile_label = ?, vat_status = ?, is_default = ?,
                            updated_at = ?
                        WHERE id = ? AND user_id = ?
                        """,
                        values + (profile_id, user_id),
                    )
                self._audit(
                    connection,
                    "billing.profile_saved",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="billing_profile",
                    target_id=profile_id,
                    detail={
                        "country_code": profile["country_code"],
                        "account_type": profile["account_type"],
                "vat_status": profile["vat_status"],
                        "is_default": make_default,
                    },
                    now=now,
                )
                row = connection.execute("SELECT * FROM billing_profiles WHERE id = ?", (profile_id,)).fetchone()
                return self._profile_public(row)
        finally:
            connection.close()

    @staticmethod
    def _profile_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "account_type": row["account_type"],
            "full_name": row["full_name"],
            "legal_company_name": row["legal_company_name"] or "",
            "billing_email": row["billing_email"],
            "country_code": row["country_code"],
            "country_name": COUNTRY_NAMES.get(row["country_code"], row["country_code"]),
            "region": row["region"],
            "city": row["city"],
            "postal_code": row["postal_code"],
            "address_line1": row["address_line1"],
            "address_line2": row["address_line2"],
            "tax_id": row["tax_id"] or "",
            "vat_id": row["vat_id"] or "",
            "trade_registry_number": row["trade_registry_number"] or "",
            "profile_label": (
                row["profile_label"]
                if "profile_label" in row.keys() and row["profile_label"]
                else ""
            ),
            "vat_status": (
                str(row["vat_status"])
                if "vat_status" in row.keys() and row["vat_status"]
                else "NOT_APPLICABLE"
                if row["account_type"] == "INDIVIDUAL"
                else "VAT_REGISTERED"
                if row["vat_id"]
                else "NOT_VAT_REGISTERED"
            ),
            "is_default": bool(row["is_default"]),
            "created_at": utc_iso(float(row["created_at"])),
            "updated_at": utc_iso(float(row["updated_at"])),
        }

    def list_billing_profiles(self, user_id: str) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM billing_profiles WHERE user_id = ? AND archived_at IS NULL "
                "ORDER BY is_default DESC, updated_at DESC",
                (user_id,),
            ).fetchall()
            contexts = self._checkout_contexts(connection)
            exceptions = self._active_checkout_exceptions(connection)
            return [
                self._profile_with_checkout_status(
                    self._profile_public(row), contexts, exceptions
                )
                for row in rows
            ]
        finally:
            connection.close()

    def set_default_billing_profile(
        self, user_id: str, profile_id: str
    ) -> dict[str, Any]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM billing_profiles "
                    "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                    (profile_id, user_id),
                ).fetchone()
                if row is None:
                    raise BillingError(
                        404,
                        "BILLING_PROFILE_NOT_FOUND",
                        "Billing profile not found",
                    )
                connection.execute(
                    "UPDATE billing_profiles SET is_default = 0, updated_at = ? "
                    "WHERE user_id = ? AND archived_at IS NULL AND is_default = 1",
                    (now, user_id),
                )
                connection.execute(
                    "UPDATE billing_profiles SET is_default = 1, updated_at = ? "
                    "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                    (now, profile_id, user_id),
                )
                self._audit(
                    connection,
                    "billing.profile_set_default",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="billing_profile",
                    target_id=profile_id,
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM billing_profiles WHERE id = ?",
                    (profile_id,),
                ).fetchone()
                return self._profile_public(updated)
        finally:
            connection.close()

    def archive_billing_profile(
        self, user_id: str, profile_id: str
    ) -> dict[str, Any]:
        """Soft-archive a profile; historical orders and invoices stay intact."""
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM billing_profiles "
                    "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                    (profile_id, user_id),
                ).fetchone()
                if row is None:
                    raise BillingError(
                        404,
                        "BILLING_PROFILE_NOT_FOUND",
                        "Billing profile not found",
                    )
                was_default = bool(row["is_default"])
                connection.execute(
                    "UPDATE billing_profiles "
                    "SET archived_at = ?, is_default = 0, updated_at = ? "
                    "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                    (now, now, profile_id, user_id),
                )
                replacement_id: str | None = None
                if was_default:
                    replacement = connection.execute(
                        "SELECT id FROM billing_profiles "
                        "WHERE user_id = ? AND archived_at IS NULL "
                        "ORDER BY updated_at DESC, created_at DESC LIMIT 1",
                        (user_id,),
                    ).fetchone()
                    if replacement is not None:
                        replacement_id = str(replacement["id"])
                        connection.execute(
                            "UPDATE billing_profiles SET is_default = 1, updated_at = ? "
                            "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                            (now, replacement_id, user_id),
                        )
                self._audit(
                    connection,
                    "billing.profile_archived",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="billing_profile",
                    target_id=profile_id,
                    detail={
                        "was_default": was_default,
                        "default_profile_id": replacement_id,
                    },
                    now=now,
                )
                return {
                    "id": profile_id,
                    "archived": True,
                    "default_profile_id": replacement_id,
                }
        finally:
            connection.close()

    @staticmethod
    def _checkout_tax_policy_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "version": int(row["version"]),
            "country_code": row["country_code"],
            "customer_type": row["customer_type"],
            "vat_registered": row["vat_registered"],
            "treatment": row["treatment"],
            "tax_rate_percent": format(
                Decimal(int(row["rate_basis_points"])) / Decimal(100), ".2f"
            ),
            "tax_inclusive": bool(row["tax_inclusive"]),
            "reverse_charge": bool(row["reverse_charge"]),
            "invoice_note": row["invoice_note"] or "",
            "reporting_note": (
                row["reporting_note"]
                if "reporting_note" in row.keys()
                else ""
            ),
            "smartbill_tax_name": (
                row["smartbill_tax_name"]
                if "smartbill_tax_name" in row.keys()
                else ""
            ),
            "revolut_currency_ready": bool(
                row["revolut_currency_ready"]
                if "revolut_currency_ready" in row.keys()
                else 0
            ),
            "smartbill_currency_ready": bool(
                row["smartbill_currency_ready"]
                if "smartbill_currency_ready" in row.keys()
                else 0
            ),
            "vies_required": bool(
                row["vies_required"]
                if "vies_required" in row.keys()
                else 0
            ),
            "fiscal_group_id": (
                row["fiscal_group_id"]
                if "fiscal_group_id" in row.keys()
                else None
            ),
            "country_codes": _json_string_list(
                row["country_codes_json"]
                if "country_codes_json" in row.keys()
                else "[]"
            ),
            "region_codes": _json_string_list(
                row["region_codes_json"]
                if "region_codes_json" in row.keys()
                else "[]"
            ),
            "turnover_policy_id": (
                row["turnover_policy_id"]
                if "turnover_policy_id" in row.keys()
                else None
            ),
            "seller_declaration_id": (
                row["seller_declaration_id"]
                if "seller_declaration_id" in row.keys()
                else None
            ),
            "status": row["status"],
            "approved_by": row["approved_by"],
            "approved_at": (
                utc_iso(float(row["approved_at"]))
                if row["approved_at"] is not None
                else None
            ),
            "evidence_ref": row["evidence_ref"],
        }

    def checkout_tax_policy_overview(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            groups = connection.execute(
                "SELECT * FROM fiscal_policy_groups ORDER BY "
                "CASE region_scope WHEN 'RO' THEN 1 WHEN 'EU' THEN 2 ELSE 3 END, "
                "CASE customer_type WHEN 'INDIVIDUAL' THEN 1 ELSE 2 END"
            ).fetchall()
            rows = connection.execute(
                "SELECT * FROM tax_policies "
                "WHERE status <> 'RETIRED' "
                "ORDER BY country_code, customer_type, vat_registered, version DESC"
            ).fetchall()
            exception_rows = connection.execute(
                "SELECT * FROM checkout_policy_exceptions "
                "WHERE status = 'ACTIVE' ORDER BY fiscal_group_id, country_code, id"
            ).fetchall()
            policies = [self._checkout_tax_policy_public(row) for row in rows]
            by_group: dict[str, list[dict[str, Any]]] = {}
            for policy in policies:
                grouped = str(policy.get("fiscal_group_id") or "")
                if grouped:
                    by_group.setdefault(grouped, []).append(policy)
            return {
                "groups": [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "region_scope": row["region_scope"],
                        "customer_type": row["customer_type"],
                        "vat_registered": row["vat_registered"],
                        "checkout_currency": row["checkout_currency"],
                        "status": row["status"],
                        "prerequisite_code": row["prerequisite_code"],
                        "prerequisite_detail": row["prerequisite_detail"],
                        "evidence_ref": row["evidence_ref"],
                        "policies": by_group.get(str(row["id"]), []),
                    }
                    for row in groups
                ],
                "exceptions": [
                    {
                        "id": row["id"],
                        "fiscal_group_id": row["fiscal_group_id"],
                        "country_code": row["country_code"],
                        "region_code": row["region_code"],
                        "customer_type": row["customer_type"],
                        "vat_registered": row["vat_registered"],
                        "reason_code": row["reason_code"],
                        "customer_message": row["customer_message"],
                        "evidence_ref": row["evidence_ref"],
                        "status": row["status"],
                    }
                    for row in exception_rows
                ],
                "policies": policies,
                "checkout_contexts": self._checkout_contexts(connection),
            }
        finally:
            connection.close()

    def activate_checkout_tax_policy(
        self,
        payload: Any,
        *,
        actor: str,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise BillingError(
                400,
                "INVALID_TAX_POLICY",
                "Checkout policy must be an object",
            )
        country_code = str(payload.get("country_code") or "").strip().upper()
        if country_code not in COUNTRY_NAMES and country_code not in {"EU", "XX"}:
            raise BillingError(
                400,
                "INVALID_COUNTRY",
                "Select a valid country or fiscal group",
            )
        account_type = str(payload.get("customer_type") or "").strip().upper()
        if account_type not in {"INDIVIDUAL", "BUSINESS"}:
            raise BillingError(
                400,
                "INVALID_CUSTOMER_TYPE",
                "Select Individual or Business",
            )
        vat_registered = str(payload.get("vat_registered") or "").strip().upper()
        if vat_registered not in {"YES", "NO", "ANY"}:
            raise BillingError(
                400,
                "INVALID_VAT_STATUS",
                "Select VAT registered or not VAT registered",
            )
        if account_type == "INDIVIDUAL" and vat_registered != "NO":
            raise BillingError(
                400,
                "INVALID_VAT_STATUS",
                "Individual checkout categories must use the non-VAT customer classification",
            )
        if vat_registered == "ANY" and not (
            account_type == "BUSINESS" and country_code == "XX"
        ):
            raise BillingError(
                400,
                "INVALID_VAT_STATUS",
                "An all-VAT business group is supported only for an assessed non-EU territory group",
            )
        treatment = str(payload.get("treatment") or "").strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{2,79}", treatment):
            raise BillingError(
                400,
                "INVALID_TAX_TREATMENT",
                "Enter a stable tax treatment code",
            )
        try:
            percent = Decimal(str(payload.get("tax_rate_percent", "")))
            if not percent.is_finite() or percent < 0 or percent > 100:
                raise InvalidOperation
            if percent != percent.quantize(Decimal("0.01")):
                raise InvalidOperation
            basis_points = int(percent * Decimal(100))
        except (InvalidOperation, ValueError):
            raise BillingError(
                400,
                "INVALID_TAX_RATE",
                "Tax rate must be between 0 and 100 percent with at most two decimals",
            ) from None
        tax_inclusive = payload.get("tax_inclusive", False)
        reverse_charge = payload.get("reverse_charge", False)
        vies_required = payload.get("vies_required", False)
        if not isinstance(tax_inclusive, bool) or not isinstance(
            reverse_charge, bool
        ) or not isinstance(vies_required, bool):
            raise BillingError(
                400,
                "INVALID_TAX_OPTIONS",
                "Tax-inclusive, reverse-charge and VIES options must be booleans",
            )
        if reverse_charge and basis_points != 0:
            raise BillingError(
                400,
                "INVALID_REVERSE_CHARGE",
                "A reverse-charge policy must have a zero supplier VAT rate",
            )
        if vies_required and not (
            account_type == "BUSINESS"
            and vat_registered == "YES"
            and (country_code == "EU" or country_code in EU_COUNTRIES)
            and reverse_charge
        ):
            raise BillingError(
                400,
                "INVALID_VIES_POLICY",
                "VIES verification is available only for VAT-registered EU business reverse-charge policies",
            )
        region_codes_raw = payload.get("region_codes", [])
        if isinstance(region_codes_raw, str):
            region_codes_raw = [
                item.strip() for item in region_codes_raw.split(",") if item.strip()
            ]
        if not isinstance(region_codes_raw, list) or len(region_codes_raw) > 100:
            raise BillingError(
                400,
                "INVALID_POLICY_REGIONS",
                "Policy region codes must be a bounded list",
            )
        region_codes = sorted(
            {str(item).strip().upper() for item in region_codes_raw if str(item).strip()}
        )
        country_codes_raw = payload.get("country_codes", [])
        if isinstance(country_codes_raw, str):
            country_codes_raw = [
                item.strip() for item in country_codes_raw.split(",") if item.strip()
            ]
        if not isinstance(country_codes_raw, list) or len(country_codes_raw) > 250:
            raise BillingError(
                400,
                "INVALID_POLICY_COUNTRIES",
                "Policy country codes must be a bounded list",
            )
        country_codes = sorted(
            {str(item).strip().upper() for item in country_codes_raw if str(item).strip()}
        )
        if country_code in {"EU", "XX"} and (country_codes or region_codes):
            raise BillingError(
                400,
                "USE_TARGETED_EXCEPTION",
                "Shared international groups are global. Record a targeted legal or provider exception instead of adding a geographic allowlist",
            )
        if country_code not in {"EU", "XX"} and country_codes:
            raise BillingError(
                400,
                "INVALID_POLICY_COUNTRIES",
                "Country lists are no longer accepted on tax policies",
            )
        if region_codes and (
            country_code != "US"
            or any(code not in US_STATE_NAMES for code in region_codes)
        ):
            raise BillingError(
                400,
                "INVALID_POLICY_REGIONS",
                "Region-scoped policies are supported only for valid U.S. state codes",
            )
        turnover_policy_id = str(payload.get("turnover_policy_id") or "").strip()
        seller_declaration_id = str(
            payload.get("seller_declaration_id") or ""
        ).strip()
        if bool(turnover_policy_id) != bool(seller_declaration_id):
            raise BillingError(
                400,
                "INVALID_FISCAL_DECLARATION_LINK",
                "A threshold-controlled policy must link both its threshold policy and active seller declaration",
            )
        fiscal_group_id = str(payload.get("fiscal_group_id") or "").strip().upper()
        if not fiscal_group_id:
            if country_code == "RO":
                fiscal_group_id = (
                    "RO_INDIVIDUAL"
                    if account_type == "INDIVIDUAL"
                    else "RO_BUSINESS"
                )
            elif country_code in POLICY_GROUP_COUNTRIES["EU"] or country_code == "EU":
                fiscal_group_id = (
                    "EU_INDIVIDUAL"
                    if account_type == "INDIVIDUAL"
                    else "EU_BUSINESS"
                )
            else:
                fiscal_group_id = (
                    "NON_EU_INDIVIDUAL"
                    if account_type == "INDIVIDUAL"
                    else "NON_EU_BUSINESS"
                )
        invoice_note = str(payload.get("invoice_note") or "").strip()
        reporting_note = str(payload.get("reporting_note") or "").strip()
        smartbill_tax_name = str(payload.get("smartbill_tax_name") or "").strip()
        evidence_ref = str(payload.get("evidence_ref") or "").strip()
        if len(invoice_note) < 8 or len(invoice_note) > 500:
            raise BillingError(
                400,
                "INVOICE_NOTE_REQUIRED",
                "Record customer-readable invoice wording for this approved policy",
            )
        if len(evidence_ref) < 8 or len(evidence_ref) > 500:
            raise BillingError(
                400,
                "APPROVAL_EVIDENCE_REQUIRED",
                "Record the official rule or company registration evidence reference",
            )
        if len(reporting_note) < 8 or len(reporting_note) > 500:
            raise BillingError(
                400,
                "REPORTING_NOTE_REQUIRED",
                "Record the applicable VAT/OSS/local reporting obligations",
            )
        if basis_points > 0 and len(smartbill_tax_name) < 2:
            raise BillingError(
                400,
                "SMARTBILL_TAX_NAME_REQUIRED",
                "Record the exact SmartBill tax-rate name for a positive tax rate",
            )
        revolut_currency_ready = payload.get("revolut_currency_ready")
        smartbill_currency_ready = payload.get("smartbill_currency_ready")
        if not (
            revolut_currency_ready is True
            and smartbill_currency_ready is True
        ):
            raise BillingError(
                400,
                "PROVIDER_CURRENCY_NOT_VERIFIED",
                "Verify RON and USD support and configuration with both Revolut and SmartBill before activating this policy",
            )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                group_row = connection.execute(
                    "SELECT * FROM fiscal_policy_groups WHERE id = ?",
                    (fiscal_group_id,),
                ).fetchone()
                if group_row is None or str(group_row["customer_type"]) != account_type:
                    raise BillingError(
                        400,
                        "INVALID_FISCAL_GROUP",
                        "Select a fiscal group that applies to this customer category",
                    )
                if turnover_policy_id:
                    threshold_policy = connection.execute(
                        "SELECT * FROM fiscal_threshold_policies "
                        "WHERE id = ? AND enabled = 1",
                        (turnover_policy_id,),
                    ).fetchone()
                    declaration = connection.execute(
                        "SELECT * FROM seller_fiscal_declarations "
                        "WHERE id = ? AND status = 'ACTIVE' ORDER BY version DESC LIMIT 1",
                        (seller_declaration_id,),
                    ).fetchone()
                    if threshold_policy is None or declaration is None:
                        raise BillingError(
                            409,
                            "CHECKOUT_FISCAL_DECLARATION_REQUIRED",
                            "The threshold and active seller factual declaration must be recorded before this policy can activate",
                        )
                latest = connection.execute(
                    """
                    SELECT * FROM tax_policies
                    WHERE country_code = ? AND customer_type = ?
                      AND vat_registered = ? AND status = 'APPROVED'
                    ORDER BY version DESC LIMIT 1
                    """,
                    (country_code, account_type, vat_registered),
                ).fetchone()
                if (
                    latest is not None
                    and str(latest["treatment"]) == treatment
                    and int(latest["rate_basis_points"]) == basis_points
                    and bool(latest["tax_inclusive"]) == tax_inclusive
                    and bool(latest["reverse_charge"]) == reverse_charge
                    and bool(
                        latest["vies_required"]
                        if "vies_required" in latest.keys()
                        else 0
                    )
                    == vies_required
                    and json.loads(
                        str(
                            latest["region_codes_json"]
                            if "region_codes_json" in latest.keys()
                            else "[]"
                        )
                        or "[]"
                    )
                    == region_codes
                    and sorted(
                        _json_string_list(
                            latest["country_codes_json"]
                            if "country_codes_json" in latest.keys()
                            else "[]"
                        )
                    )
                    == country_codes
                    and str(
                        (
                            latest["fiscal_group_id"]
                            if "fiscal_group_id" in latest.keys()
                            else ""
                        )
                        or ""
                    )
                    == fiscal_group_id
                    and str(
                        (
                            latest["turnover_policy_id"]
                            if "turnover_policy_id" in latest.keys()
                            else ""
                        )
                        or ""
                    ) == turnover_policy_id
                    and str(
                        (
                            latest["seller_declaration_id"]
                            if "seller_declaration_id" in latest.keys()
                            else ""
                        )
                        or ""
                    ) == seller_declaration_id
                    and str(latest["invoice_note"] or "") == invoice_note
                    and str(
                        latest["reporting_note"] or ""
                    ) == reporting_note
                    and str(
                        latest["smartbill_tax_name"] or ""
                    ) == smartbill_tax_name
                    and str(latest["evidence_ref"] or "") == evidence_ref
                    and bool(latest["revolut_currency_ready"])
                    and bool(latest["smartbill_currency_ready"])
                ):
                    return self._checkout_tax_policy_public(latest) | {
                        "checkout_contexts": self._checkout_contexts(connection),
                        "created": False,
                    }
                current = connection.execute(
                    """
                    SELECT COALESCE(MAX(version), 0) AS version
                    FROM tax_policies
                    WHERE country_code = ? AND customer_type = ?
                      AND vat_registered = ?
                    """,
                    (country_code, account_type, vat_registered),
                ).fetchone()
                version = int(current["version"] or 0) + 1
                policy_id = (
                    f"approved-{country_code.lower()}-"
                    f"{account_type.lower()}-{vat_registered.lower()}-v{version}"
                )
                connection.execute(
                    """
                    INSERT INTO tax_policies(
                        id, version, country_code, customer_type, vat_registered,
                        treatment, rate_basis_points, tax_inclusive,
                        reverse_charge, invoice_note, status, approved_by,
                        approved_at, evidence_ref, reporting_note,
                        smartbill_tax_name, revolut_currency_ready,
                        smartbill_currency_ready, created_at, updated_at
                        , vies_required, region_codes_json,
                        turnover_policy_id, seller_declaration_id,
                        fiscal_group_id, country_codes_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'APPROVED',
                              ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        policy_id,
                        version,
                        country_code,
                        account_type,
                        vat_registered,
                        treatment,
                        basis_points,
                        int(tax_inclusive),
                        int(reverse_charge),
                        invoice_note,
                        actor,
                        now,
                        evidence_ref,
                        reporting_note,
                        smartbill_tax_name,
                        1,
                        1,
                        now,
                        now,
                        int(vies_required),
                        json.dumps(region_codes, separators=(",", ":")),
                        turnover_policy_id or None,
                        seller_declaration_id or None,
                        fiscal_group_id,
                        json.dumps(country_codes, separators=(",", ":")),
                    ),
                )
                self._audit(
                    connection,
                    "admin.checkout_tax_policy_activated",
                    actor_user_id=actor,
                    actor_role="admin",
                    target_type="tax_policy",
                    target_id=policy_id,
                    detail={
                        "country_code": country_code,
                        "customer_type": account_type,
                        "vat_registered": vat_registered,
                        "treatment": treatment,
                        "rate_basis_points": basis_points,
                        "reverse_charge": reverse_charge,
                        "evidence_ref": evidence_ref,
                        "reporting_note": reporting_note,
                        "smartbill_tax_name": smartbill_tax_name,
                        "revolut_currency_ready": True,
                        "smartbill_currency_ready": True,
                        "vies_required": vies_required,
                        "region_codes": region_codes,
                        "country_codes": country_codes,
                        "fiscal_group_id": fiscal_group_id,
                        "turnover_policy_id": turnover_policy_id or None,
                        "seller_declaration_id": seller_declaration_id or None,
                    },
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM tax_policies WHERE id = ?", (policy_id,)
                ).fetchone()
                contexts = self._checkout_contexts(connection)
                return self._checkout_tax_policy_public(row) | {
                    "checkout_contexts": contexts,
                    "created": True,
                }
        finally:
            connection.close()

    @staticmethod
    def _vat_registered_value(
        account_type: str,
        vat_status: str | None = None,
        *,
        vat_id: str = "",
    ) -> str:
        status = str(vat_status or "").strip().upper()
        if account_type != "BUSINESS":
            return "NO"
        if status == "VAT_REGISTERED":
            return "YES"
        if status == "NOT_VAT_REGISTERED":
            return "NO"
        return "YES" if vat_id else "NO"

    @staticmethod
    def _profile_vat_registered(profile: dict[str, Any]) -> str:
        return BillingPlatform._vat_registered_value(
            str(profile.get("account_type") or ""),
            str(profile.get("vat_status") or ""),
            vat_id=str(profile.get("vat_id") or ""),
        )

    @staticmethod
    def _fiscal_group_id(
        country_code: str, account_type: str, vat_registered: str
    ) -> str:
        if country_code == "RO":
            return "RO_INDIVIDUAL" if account_type == "INDIVIDUAL" else "RO_BUSINESS"
        if country_code in EU_COUNTRIES:
            return "EU_INDIVIDUAL" if account_type == "INDIVIDUAL" else "EU_BUSINESS"
        return (
            "NON_EU_INDIVIDUAL"
            if account_type == "INDIVIDUAL"
            else "NON_EU_BUSINESS"
        )

    def _active_checkout_exceptions(
        self, connection: Any, *, now: float | None = None
    ) -> list[dict[str, Any]]:
        current = self._now() if now is None else float(now)
        rows = connection.execute(
            """
            SELECT * FROM checkout_policy_exceptions
            WHERE status = 'ACTIVE'
              AND effective_from <= ?
              AND (effective_to IS NULL OR effective_to > ?)
            ORDER BY fiscal_group_id, country_code, id
            """,
            (current, current),
        ).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]

    @classmethod
    def _matching_checkout_exception_from_rows(
        cls,
        exceptions: list[dict[str, Any]],
        *,
        fiscal_group_id: str,
        country_code: str,
        account_type: str,
        vat_registered: str,
        region: str,
    ) -> dict[str, Any] | None:
        matches: list[tuple[int, int, int, int, float, dict[str, Any]]] = []
        normalized_region = normalize_us_region(region) if country_code == "US" else region.upper()
        for row in exceptions:
            if str(row.get("fiscal_group_id") or "") != fiscal_group_id:
                continue
            exception_country = str(row.get("country_code") or "").upper()
            if exception_country and exception_country != country_code:
                continue
            exception_region = str(row.get("region_code") or "").upper()
            if exception_region:
                candidate_region = (
                    normalize_us_region(region)
                    if exception_country == "US"
                    else normalized_region
                )
                if candidate_region != exception_region:
                    continue
            customer_type = str(row.get("customer_type") or "ANY")
            if customer_type not in {account_type, "ANY"}:
                continue
            exception_vat = str(row.get("vat_registered") or "ANY")
            if exception_vat not in {vat_registered, "ANY"}:
                continue
            matches.append(
                (
                    int(bool(exception_country)),
                    int(bool(exception_region)),
                    int(customer_type == account_type),
                    int(exception_vat == vat_registered),
                    float(row.get("effective_from") or 0),
                    row,
                )
            )
        return max(matches, key=lambda item: item[:5])[5] if matches else None

    def _exception_for_profile(
        self,
        exceptions: list[dict[str, Any]],
        profile: dict[str, Any],
    ) -> dict[str, Any] | None:
        country_code = str(profile.get("country_code") or "").upper()
        account_type = str(profile.get("account_type") or "").upper()
        vat_registered = self._profile_vat_registered(profile)
        return self._matching_checkout_exception_from_rows(
            exceptions,
            fiscal_group_id=self._fiscal_group_id(
                country_code, account_type, vat_registered
            ),
            country_code=country_code,
            account_type=account_type,
            vat_registered=vat_registered,
            region=str(profile.get("region") or ""),
        )

    def _checkout_contexts(self, connection: Any | None = None) -> list[dict[str, Any]]:
        owns = connection is None
        if connection is None:
            connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT DISTINCT country_code, customer_type, vat_registered,
                       region_codes_json, fiscal_group_id
                FROM tax_policies
                WHERE status = 'APPROVED'
                  AND revolut_currency_ready = 1
                  AND smartbill_currency_ready = 1
                ORDER BY country_code, customer_type, vat_registered
                """
            ).fetchall()
            exceptions = self._active_checkout_exceptions(connection)
            grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
            for row in rows:
                policy_country = str(row["country_code"])
                if policy_country in POLICY_GROUP_COUNTRIES:
                    candidates = set(POLICY_GROUP_COUNTRIES[policy_country])
                    policy_is_group = True
                else:
                    candidates = {policy_country}
                    policy_is_group = False
                region_codes = set() if policy_is_group else set(
                    _json_string_list(
                        row["region_codes_json"]
                        if "region_codes_json" in row.keys()
                        else "[]"
                    )
                )
                customer_types = (
                    ["INDIVIDUAL", "BUSINESS"]
                    if str(row["customer_type"]) == "ANY"
                    else [str(row["customer_type"])]
                )
                for expanded_country in candidates:
                    for account_type in customer_types:
                        vat_values = (
                            ["NO"]
                            if account_type == "INDIVIDUAL"
                            else ["YES", "NO"]
                            if str(row["vat_registered"]) == "ANY"
                            else [str(row["vat_registered"])]
                        )
                        for vat_registered in vat_values:
                            if policy_is_group:
                                group_id = str(row["fiscal_group_id"] or "")
                                if not group_id:
                                    group_id = self._fiscal_group_id(
                                        expanded_country,
                                        account_type,
                                        vat_registered,
                                    )
                                if self._matching_checkout_exception_from_rows(
                                    exceptions,
                                    fiscal_group_id=group_id,
                                    country_code=expanded_country,
                                    account_type=account_type,
                                    vat_registered=vat_registered,
                                    region="",
                                ) is not None:
                                    continue
                            key = (expanded_country, account_type, vat_registered)
                            state = grouped.setdefault(
                                key, {"regions": set(), "unrestricted": False}
                            )
                            if region_codes:
                                state["regions"].update(region_codes)
                            else:
                                state["unrestricted"] = True
            contexts: list[dict[str, Any]] = []
            for (country_code, account_type, vat_registered), state in sorted(
                grouped.items()
            ):
                context: dict[str, Any] = {
                    "country_code": country_code,
                    "account_type": account_type,
                    "vat_registered": vat_registered,
                }
                if not state["unrestricted"] and state["regions"]:
                    ordered = sorted(state["regions"])
                    context["region_codes"] = ordered
                    context["region_names"] = [
                        US_STATE_NAMES.get(code, code) for code in ordered
                    ]
                contexts.append(context)
            return contexts
        finally:
            if owns:
                connection.close()

    def _profile_with_checkout_status(
        self,
        profile: dict[str, Any],
        contexts: list[dict[str, Any]],
        exceptions: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        vat_registered = self._profile_vat_registered(profile)
        available = any(
            context["country_code"] == profile.get("country_code")
            and context["account_type"] in {profile.get("account_type"), "ANY"}
            and context["vat_registered"] in {vat_registered, "ANY"}
            and self._profile_region_matches(
                str(profile.get("country_code") or ""),
                str(profile.get("region") or ""),
                context.get("region_codes") or [],
            )
            for context in contexts
        )
        exception = (
            self._exception_for_profile(exceptions, profile)
            if exceptions and not available
            else None
        )
        unavailable_message = (
            str(exception["customer_message"])
            if exception is not None
            else "Online checkout is not available for this billing profile. You can still save it and try again later; no payment will be taken."
        )
        return {
            **profile,
            "checkout_available": available,
            "checkout_message": (
                None
                if available
                else unavailable_message
            ),
        }

    @staticmethod
    def _profile_region_matches(
        country_code: str, region: str, region_codes: list[str]
    ) -> bool:
        if not region_codes:
            return True
        if country_code != "US":
            return False
        return normalize_us_region(region) in set(region_codes)

    @classmethod
    def _policy_matches_profile(
        cls, row: Any, country_code: str, region: str
    ) -> bool:
        policy_country = str(row["country_code"] or "").upper()
        if policy_country in POLICY_GROUP_COUNTRIES:
            return country_code in POLICY_GROUP_COUNTRIES[policy_country]
        elif policy_country != country_code:
            return False
        region_codes = _json_string_list(
            row["region_codes_json"]
            if "region_codes_json" in row.keys()
            else "[]"
        )
        return cls._profile_region_matches(country_code, region, region_codes)

    def _approved_tax_policy(
        self,
        connection: Any,
        country_code: str,
        account_type: str,
        vat_status: str | None = None,
        *,
        vat_id: str = "",
        region: str = "",
    ) -> Any:
        vat_registered = self._vat_registered_value(
            account_type, vat_status, vat_id=vat_id
        )
        group_code = (
            "EU"
            if country_code in EU_COUNTRIES and country_code != "RO"
            else "XX"
            if country_code not in EU_COUNTRIES
            else ""
        )
        rows = connection.execute(
            """
            SELECT * FROM tax_policies
            WHERE country_code IN (?, ?) AND status = 'APPROVED'
              AND customer_type IN (?, 'ANY')
              AND vat_registered IN (?, 'ANY')
            """,
            (country_code, group_code, account_type, vat_registered),
        ).fetchall()
        if not rows:
            return None
        rows = [
            row
            for row in rows
            if self._policy_matches_profile(row, country_code, region)
        ]
        if not rows:
            return None
        policy = max(
            rows,
            key=lambda row: (
                int(row["country_code"] == country_code),
                int(row["customer_type"] == account_type),
                int(row["vat_registered"] == vat_registered),
                int(row["version"]),
            ),
        )
        policy_country = str(policy["country_code"] or "").upper()
        if policy_country in POLICY_GROUP_COUNTRIES:
            exceptions = self._active_checkout_exceptions(connection)
            matching = self._matching_checkout_exception_from_rows(
                exceptions,
                fiscal_group_id=str(policy["fiscal_group_id"] or ""),
                country_code=country_code,
                account_type=account_type,
                vat_registered=vat_registered,
                region=region,
            )
            if matching is not None:
                return None
        return policy

    def _validate_customer_for_policy(
        self, policy: Any, profile: dict[str, Any]
    ) -> None:
        """Run customer-specific checks required by an active tax policy."""
        if not bool(
            policy["vies_required"]
            if "vies_required" in policy.keys()
            else 0
        ):
            return
        try:
            result = self._vies_client().verify(
                str(profile.get("country_code") or ""),
                str(profile.get("vat_id") or ""),
            )
        except VIESError as error:
            if error.code in {"INVALID_VAT_COUNTRY", "INVALID_VAT_ID", "VIES_INVALID_VAT_ID"}:
                raise BillingError(
                    409,
                    "VAT_ID_NOT_VALID",
                    "The VAT identification number could not be validated for this billing profile.",
                ) from error
            raise BillingError(
                503,
                "VAT_VALIDATION_UNAVAILABLE",
                "VAT-number verification is temporarily unavailable. No payment was created; try again later.",
            ) from error
        if not result.valid:
            raise BillingError(
                409,
                "VAT_ID_NOT_VALID",
                "The VAT identification number could not be validated for this billing profile.",
            )

    def _revalidate_quote_policy(
        self,
        connection: Any,
        quote: dict[str, Any],
        profile: dict[str, Any],
        *,
        now: float,
    ) -> None:
        policy = connection.execute(
            "SELECT * FROM tax_policies WHERE id = ? AND status = 'APPROVED'",
            (str(quote["tax_policy_id"]),),
        ).fetchone()
        if policy is None:
            raise BillingError(
                409,
                "QUOTE_TAX_POLICY_CHANGED",
                "The billing treatment for this profile changed. Request a fresh quote before paying.",
            )
        if not (
            bool(policy["revolut_currency_ready"])
            and bool(policy["smartbill_currency_ready"])
        ):
            raise BillingError(
                409,
                "CHECKOUT_CURRENCY_UNAVAILABLE",
                "Online checkout for this payment currency is not yet available. You can still save the profile and try again later.",
                {"currency": quote["checkout_currency"]},
            )
        self._validate_customer_for_policy(policy, profile)
        self._validate_policy_turnover(
            policy,
            subtotal_minor=int(quote["checkout_subtotal_minor"]),
            currency=str(quote["checkout_currency"]),
            now=now,
        )

    def _validate_policy_turnover(
        self,
        policy: Any,
        *,
        subtotal_minor: int,
        currency: str,
        now: float,
    ) -> None:
        turnover_policy_id = str(
            (
                policy["turnover_policy_id"]
                if "turnover_policy_id" in policy.keys()
                else ""
            )
            or ""
        ).strip()
        seller_declaration_id = str(
            (
                policy["seller_declaration_id"]
                if "seller_declaration_id" in policy.keys()
                else ""
            )
            or ""
        ).strip()
        if not turnover_policy_id and not seller_declaration_id:
            return
        if not turnover_policy_id or not seller_declaration_id:
            raise BillingError(
                409,
                "CHECKOUT_FISCAL_DECLARATION_REQUIRED",
                "This billing profile cannot be used for online payment right now. No payment was created; choose another billing profile.",
            )
        connection = self.database.connect()
        try:
            declaration = connection.execute(
                "SELECT * FROM seller_fiscal_declarations "
                "WHERE id = ? AND status = 'ACTIVE' ORDER BY version DESC LIMIT 1",
                (seller_declaration_id,),
            ).fetchone()
        finally:
            connection.close()
        if declaration is None:
            raise BillingError(
                409,
                "CHECKOUT_FISCAL_DECLARATION_REQUIRED",
                "This billing profile cannot be used for online payment right now. No payment was created; choose another billing profile.",
            )
        try:
            declaration_data = json.loads(str(declaration["declaration_json"] or "{}"))
        except json.JSONDecodeError as error:
            raise BillingError(
                409,
                "CHECKOUT_FISCAL_DECLARATION_INVALID",
                "This billing profile cannot be used for online payment right now. No payment was created; choose another billing profile.",
            ) from error
        if not isinstance(declaration_data, dict) or not (
            declaration_data.get("established_exclusively_in_romania") is True
            and declaration_data.get("standard_romanian_vat_registered") is False
            and declaration_data.get("company_wide_cross_border_b2c_below_10000_eur") is True
            and declaration_data.get("current_year_below_10000_eur") is True
            and declaration_data.get("prior_year_below_10000_eur") is True
            and declaration_data.get("destination_vat_option_enabled") is False
        ):
            raise BillingError(
                409,
                "CHECKOUT_FISCAL_DECLARATION_INVALID",
                "This billing profile cannot be used for online payment right now. No payment was created; choose another billing profile.",
            )
        if self._threshold_monitor is None:
            raise BillingError(
                503,
                "EU_B2C_THRESHOLD_UNAVAILABLE",
                "Online payment is temporarily unavailable. No payment was created; try again later.",
            )
        try:
            self._threshold_monitor.assert_eu_b2c_capacity(
                proposed_subtotal_minor=subtotal_minor,
                currency=currency,
                now=now,
            )
        except FiscalThresholdError as error:
            customer_message = (
                "Online payment is temporarily unavailable for this billing profile. No payment was created; choose another profile or try again later."
                if error.code == "EU_B2C_THRESHOLD_REACHED"
                else "Online payment is temporarily unavailable. No payment was created; try again later."
            )
            raise BillingError(
                error.status,
                error.code,
                customer_message,
                error.details,
            ) from error
        except BNRUnavailable as error:
            raise BillingError(
                503,
                "EU_B2C_THRESHOLD_UNAVAILABLE",
                "Online payment is temporarily unavailable. No payment was created; try again later.",
            ) from error

    def _calculate_quote(self, profile: dict[str, Any], credit_input: Any, now: float) -> dict[str, Any]:
        minimum = Decimal(str(self.payments_config["minimum_credit_usd"]))
        maximum = Decimal(str(self.payments_config["maximum_credit_usd"]))
        try:
            credit_minor, credit_units = parse_credit_usd(credit_input)
        except MoneyError as error:
            raise BillingError(400, "INVALID_CREDIT_AMOUNT", str(error)) from error
        credit_decimal = Decimal(credit_minor) / Decimal(100)
        if not (minimum <= credit_decimal <= maximum):
            raise BillingError(
                400,
                "CREDIT_AMOUNT_OUT_OF_RANGE",
                f"Credit amount must be between ${minimum:.2f} and ${maximum:.2f}",
                {"minimum_credit_usd": format(minimum, ".2f"), "maximum_credit_usd": format(maximum, ".2f")},
            )
        connection = self.database.connect()
        policy_exception: dict[str, Any] | None = None
        try:
            policy = self._approved_tax_policy(
                connection,
                profile["country_code"],
                profile["account_type"],
                profile.get("vat_status") or "",
                vat_id=profile.get("vat_id") or "",
                region=profile.get("region") or "",
            )
            if policy is None:
                policy_exception = self._exception_for_profile(
                    self._active_checkout_exceptions(connection, now=now), profile
                )
        finally:
            connection.close()
        if policy is None:
            unavailable_message = (
                str(policy_exception["customer_message"])
                if policy_exception is not None
                else "Online checkout is not available for this billing profile. You can still save it and use it later; no payment will be taken."
            )
            raise BillingError(
                409,
                "CHECKOUT_REGION_UNAVAILABLE",
                unavailable_message,
                {
                    "country_code": profile["country_code"],
                    "account_type": profile["account_type"],
                },
            )
        self._validate_customer_for_policy(policy, profile)
        currency = "RON" if profile["country_code"] == "RO" else "USD"
        if not (
            bool(policy["revolut_currency_ready"])
            and bool(policy["smartbill_currency_ready"])
        ):
            raise BillingError(
                409,
                "CHECKOUT_CURRENCY_UNAVAILABLE",
                "Online checkout for this payment currency is not yet available. You can still save the profile and try again later.",
                {"currency": currency},
            )
        fx_rate_units: int | None = None
        fx_rate_decimal: str | None = None
        fx_publication_date: str | None = None
        fx_retrieved_at: float | None = None
        fx_source_url: str | None = None
        if currency == "RON":
            try:
                rate = self.bnr.current_usd_ron()
            except BNRUnavailable as error:
                raise BillingError(
                    503,
                    "BNR_RATE_UNAVAILABLE",
                    "The official BNR USD/RON rate is unavailable. New Romanian payment quotes are temporarily disabled.",
                ) from error
            subtotal_minor = multiply_minor(credit_minor, rate.rate)
            fx_rate_units = rate.rate_units
            fx_rate_decimal = str(rate.rate)
            fx_publication_date = rate.publication_date
            fx_retrieved_at = rate.retrieved_at
            fx_source_url = rate.source_url
        else:
            subtotal_minor = credit_minor
        self._validate_policy_turnover(
            policy,
            subtotal_minor=subtotal_minor,
            currency=currency,
            now=now,
        )
        basis_points = int(policy["rate_basis_points"])
        inclusive = bool(policy["tax_inclusive"])
        reverse_charge = bool(policy["reverse_charge"])
        if reverse_charge or basis_points == 0:
            tax_minor = 0
            total_minor = subtotal_minor
        elif inclusive:
            total_minor = subtotal_minor
            tax_minor = int(
                (
                    Decimal(total_minor)
                    * Decimal(basis_points)
                    / Decimal(10000 + basis_points)
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
        else:
            tax_minor = int(
                (Decimal(subtotal_minor) * Decimal(basis_points) / Decimal(10000))
                .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            total_minor = subtotal_minor + tax_minor
        if total_minor <= 0:
            raise BillingError(409, "INVALID_TAX_CALCULATION", "The calculated payment amount is invalid")
        return {
            "requested_credit_minor": credit_minor,
            "credit_amount_units": credit_units,
            "checkout_currency": currency,
            "checkout_subtotal_minor": subtotal_minor,
            "checkout_tax_minor": tax_minor,
            "checkout_total_minor": total_minor,
            "tax_policy_id": policy["id"],
            "tax_treatment": policy["treatment"],
            "tax_rate_basis_points": basis_points,
            "tax_inclusive": int(inclusive),
            "reverse_charge": int(reverse_charge),
            "fx_rate_units": fx_rate_units,
            "fx_rate_decimal": fx_rate_decimal,
            "fx_publication_date": fx_publication_date,
            "fx_retrieved_at": fx_retrieved_at,
            "fx_source_url": fx_source_url,
            "quote_expires_at": now + max(300, int(self.payments_config["quote_ttl_seconds"])),
        }

    @staticmethod
    def _profile_fingerprint(profile: dict[str, Any]) -> str:
        fields = (
            "account_type",
            "full_name",
            "legal_company_name",
            "billing_email",
            "country_code",
            "region",
            "city",
            "postal_code",
            "address_line1",
            "address_line2",
            "tax_id",
            "vat_id",
            "trade_registry_number",
            "vat_status",
        )
        normalized = {field: profile.get(field) or "" for field in fields}
        return hashlib.sha256(
            json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def _sign_quote_token(self, quote: dict[str, Any], *, user_id: str, profile: dict[str, Any]) -> str:
        payload = {
            "version": 1,
            "user_id": user_id,
            "profile_fingerprint": self._profile_fingerprint(profile),
            "requested_credit_minor": int(quote["requested_credit_minor"]),
            "credit_amount_units": int(quote["credit_amount_units"]),
            "checkout_currency": str(quote["checkout_currency"]),
            "checkout_subtotal_minor": int(quote["checkout_subtotal_minor"]),
            "checkout_tax_minor": int(quote["checkout_tax_minor"]),
            "checkout_total_minor": int(quote["checkout_total_minor"]),
            "tax_policy_id": str(quote["tax_policy_id"]),
            "tax_treatment": str(quote["tax_treatment"]),
            "tax_rate_basis_points": int(quote["tax_rate_basis_points"]),
            "tax_inclusive": int(quote["tax_inclusive"]),
            "reverse_charge": int(quote["reverse_charge"]),
            "fx_rate_units": quote["fx_rate_units"],
            "fx_rate_decimal": quote["fx_rate_decimal"],
            "fx_publication_date": quote["fx_publication_date"],
            "fx_retrieved_at": quote["fx_retrieved_at"],
            "fx_source_url": quote["fx_source_url"],
            "quote_expires_at": float(quote["quote_expires_at"]),
        }
        encoded = base64.urlsafe_b64encode(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).rstrip(b"=").decode("ascii")
        secret = self._quote_signing_key()
        signature = base64.urlsafe_b64encode(
            hmac.new(
                secret,
                QUOTE_TOKEN_PREFIX.encode("ascii") + encoded.encode("ascii"),
                hashlib.sha256,
            ).digest()
        ).rstrip(b"=").decode("ascii")
        return f"{encoded}.{signature}"

    def _verify_quote_token(
        self,
        token: str,
        *,
        user_id: str,
        profile: dict[str, Any],
        credit_input: Any,
    ) -> dict[str, Any]:
        if not token or len(token) > 4096 or token.count(".") != 1:
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote is invalid")
        encoded, supplied_signature = token.split(".", 1)
        secret = self._quote_signing_key()
        expected = base64.urlsafe_b64encode(
            hmac.new(
                secret,
                QUOTE_TOKEN_PREFIX.encode("ascii") + encoded.encode("ascii"),
                hashlib.sha256,
            ).digest()
        ).rstrip(b"=").decode("ascii")
        try:
            supplied_bytes = supplied_signature.encode("ascii")
        except UnicodeEncodeError as error:
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote could not be verified") from error
        if not hmac.compare_digest(supplied_bytes, expected.encode("ascii")):
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote could not be verified")
        try:
            decoded = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            payload = json.loads(decoded.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote is invalid") from error
        if not isinstance(payload, dict) or payload.get("version") != 1:
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote is invalid")
        if str(payload.get("user_id") or "") != user_id:
            raise BillingError(409, "QUOTE_ACCOUNT_MISMATCH", "This payment quote belongs to another account")
        if str(payload.get("profile_fingerprint") or "") != self._profile_fingerprint(profile):
            raise BillingError(409, "QUOTE_PROFILE_CHANGED", "Review the billing details again before paying")
        try:
            credit_minor, credit_units = parse_credit_usd(credit_input)
        except MoneyError as error:
            raise BillingError(400, "INVALID_CREDIT_AMOUNT", str(error)) from error
        if credit_minor != int(payload.get("requested_credit_minor") or -1):
            raise BillingError(409, "QUOTE_AMOUNT_CHANGED", "Review the credit amount again before paying")
        if credit_units != int(payload.get("credit_amount_units") or -1):
            raise BillingError(400, "INVALID_QUOTE_TOKEN", "The payment quote is invalid")
        if self._now() > float(payload.get("quote_expires_at") or 0):
            raise BillingError(409, "QUOTE_EXPIRED", "This payment quote has expired. Request a fresh quote before paying.")
        return {
            "requested_credit_minor": int(payload["requested_credit_minor"]),
            "credit_amount_units": int(payload["credit_amount_units"]),
            "checkout_currency": str(payload["checkout_currency"]),
            "checkout_subtotal_minor": int(payload["checkout_subtotal_minor"]),
            "checkout_tax_minor": int(payload["checkout_tax_minor"]),
            "checkout_total_minor": int(payload["checkout_total_minor"]),
            "tax_policy_id": str(payload["tax_policy_id"]),
            "tax_treatment": str(payload["tax_treatment"]),
            "tax_rate_basis_points": int(payload["tax_rate_basis_points"]),
            "tax_inclusive": int(payload["tax_inclusive"]),
            "reverse_charge": int(payload["reverse_charge"]),
            "fx_rate_units": payload.get("fx_rate_units"),
            "fx_rate_decimal": payload.get("fx_rate_decimal"),
            "fx_publication_date": payload.get("fx_publication_date"),
            "fx_retrieved_at": payload.get("fx_retrieved_at"),
            "fx_source_url": payload.get("fx_source_url"),
            "quote_expires_at": float(payload["quote_expires_at"]),
        }

    def _quote_signing_key(self) -> bytes:
        raw = self._revolut_client().config.secret_key.encode("utf-8")
        return hmac.new(raw, b"coresome-payment-quote-signing-v1", hashlib.sha256).digest()

    def quote(self, payload: dict[str, Any], *, user_id: str = "") -> dict[str, Any]:
        if not self.payments_config.get("enabled"):
            raise BillingError(503, "PAYMENTS_DISABLED", "Real credit purchases are not enabled")
        if not self.payments_config.get("checkout_enabled"):
            raise BillingError(503, "CHECKOUT_DISABLED", "Real checkout is not enabled")
        profile = self._validate_profile_payload(payload.get("billing_profile") or {})
        quote = self._calculate_quote(profile, payload.get("credit_amount_usd"), self._now())
        public = self._quote_public(quote, profile)
        if user_id:
            public["quote_token"] = self._sign_quote_token(quote, user_id=user_id, profile=profile)
        return public

    @staticmethod
    def _quote_public(quote: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        friendly_tax = InvoiceProcessor.customer_tax_treatment_label(
            str(quote.get("tax_treatment") or ""),
            currency=str(quote["checkout_currency"]),
            tax_minor=int(quote["checkout_tax_minor"]),
            tax_rate_basis_points=int(quote["tax_rate_basis_points"]),
        )
        return {
            "requested_credit_usd": f"{Decimal(int(quote['requested_credit_minor'])) / Decimal(100):.2f}",
            "checkout_currency": quote["checkout_currency"],
            "checkout_subtotal": f"{Decimal(int(quote['checkout_subtotal_minor'])) / Decimal(100):.2f}",
            "tax_amount": f"{Decimal(int(quote['checkout_tax_minor'])) / Decimal(100):.2f}",
            "checkout_total": f"{Decimal(int(quote['checkout_total_minor'])) / Decimal(100):.2f}",
            "tax_treatment": friendly_tax,
            "tax_rate_basis_points": quote["tax_rate_basis_points"],
            "tax_inclusive": bool(quote["tax_inclusive"]),
            "reverse_charge": bool(quote["reverse_charge"]),
            "exchange_rate": quote.get("fx_rate_decimal"),
            "exchange_rate_publication_date": quote.get("fx_publication_date"),
            "exchange_rate_source": (
                "Banca Națională a României (official XML)"
                if quote.get("fx_source_url")
                else None
            ),
            "quote_expires_at": utc_iso(float(quote["quote_expires_at"])),
            "country_code": profile["country_code"],
            "account_type": profile["account_type"],
        }

    def create_payment_order(
        self,
        user_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        # The production commercial service has one scheduler/billing authority.
        # Serializing the compliance recheck and immutable order insertion makes
        # simultaneous requests unable to overbook the EUR 10,000 EU threshold.
        with self._checkout_compliance_lock:
            return self._create_payment_order_locked(
                user_id,
                payload,
                idempotency_key=idempotency_key,
            )

    def _create_payment_order_locked(
        self,
        user_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if not (self.payments_config.get("enabled") and self.payments_config.get("checkout_enabled")):
            raise BillingError(503, "CHECKOUT_DISABLED", "Real checkout is not enabled")
        key = str(idempotency_key or "").strip()
        if not key or len(key) > 160:
            raise BillingError(400, "IDEMPOTENCY_KEY_REQUIRED", "An Idempotency-Key header is required")
        existing = self._order_by_idempotency(user_id, key)
        if existing is not None:
            return self._ensure_provider_order(existing["id"])
        if payload.get("accept_terms") is not True or payload.get("acknowledge_privacy") is not True:
            raise BillingError(
                400,
                "LEGAL_ACCEPTANCE_REQUIRED",
                "Explicit Terms acceptance and Privacy Policy acknowledgement are required",
            )
        if str(payload.get("terms_version") or "") != str(self.billing_config["terms_version"]):
            raise BillingError(409, "TERMS_VERSION_CHANGED", "Review and accept the current Terms and Conditions")
        if str(payload.get("privacy_version") or "") != str(self.billing_config["privacy_version"]):
            raise BillingError(409, "PRIVACY_VERSION_CHANGED", "Review and acknowledge the current Privacy Policy")
        profile_id = str(payload.get("billing_profile_id") or "").strip()
        if profile_id:
            connection = self.database.connect()
            try:
                profile_row = connection.execute(
                    "SELECT * FROM billing_profiles "
                    "WHERE id = ? AND user_id = ? AND archived_at IS NULL",
                    (profile_id, user_id),
                ).fetchone()
            finally:
                connection.close()
            if profile_row is None:
                raise BillingError(404, "BILLING_PROFILE_NOT_FOUND", "Billing profile not found")
            profile = self._profile_public(profile_row)
            saved_profile_id = str(profile_row["id"])
        else:
            profile = self._validate_profile_payload(payload.get("billing_profile") or {})
            saved_profile_id = ""
        save_profile = payload.get("save_profile", True)
        if not isinstance(save_profile, bool):
            raise BillingError(
                400,
                "INVALID_SAVE_PROFILE_OPTION",
                "save_profile must be true or false",
            )
        now = self._now()
        quote_token = str(payload.get("quote_token") or "").strip()
        quote_token_hash: str | None = None
        if quote_token:
            quote = self._verify_quote_token(
                quote_token,
                user_id=user_id,
                profile=profile,
                credit_input=payload.get("credit_amount_usd"),
            )
            quote_token_hash = hashlib.sha256(quote_token.encode("utf-8")).hexdigest()
        else:
            quote = self._calculate_quote(profile, payload.get("credit_amount_usd"), now)
        policy_connection = self.database.connect()
        try:
            self._revalidate_quote_policy(
                policy_connection, quote, profile, now=now
            )
        finally:
            policy_connection.close()
        if not saved_profile_id:
            profile = self.save_billing_profile(
                user_id,
                {
                    **(payload.get("billing_profile") or {}),
                    "profile_label": (
                        (profile.get("profile_label") or "")
                        if save_profile
                        else ""
                    ),
                },
            )
            saved_profile_id = str(profile["id"])
            if not save_profile:
                self.archive_billing_profile(user_id, saved_profile_id)
        order_id = f"pay-{uuid.uuid4()}"
        merchant_reference = str(self.payments_config["order_reference_prefix"]) + str(uuid.uuid4())
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                quoted = None
                if quote_token_hash:
                    quoted = connection.execute(
                        "SELECT id FROM payment_orders WHERE quote_token_hash = ?",
                        (quote_token_hash,),
                    ).fetchone()
                raced = connection.execute(
                    "SELECT id FROM payment_orders WHERE user_id = ? AND idempotency_key = ?",
                    (user_id, key),
                ).fetchone()
                if quoted is not None:
                    order_id = str(quoted["id"])
                elif raced is not None:
                    order_id = str(raced["id"])
                else:
                    connection.execute(
                        """
                        INSERT INTO payment_orders(
                            id, user_id, billing_profile_id, idempotency_key,
                            merchant_reference, requested_credit_minor,
                            credit_amount_units, checkout_currency,
                            checkout_subtotal_minor, checkout_tax_minor,
                            checkout_total_minor, tax_policy_id, tax_treatment,
                            tax_rate_basis_points, tax_inclusive, reverse_charge,
                            fx_rate_units, fx_rate_decimal, fx_publication_date,
                            fx_retrieved_at, fx_source_url, quote_expires_at,
                            billing_snapshot_json, terms_version, terms_accepted_at,
                            privacy_version, privacy_acknowledged_at, quote_token_hash,
                            created_at, updated_at
                        ) VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                            ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                        """,
                        (
                            order_id, user_id, saved_profile_id, key, merchant_reference,
                            quote["requested_credit_minor"], quote["credit_amount_units"],
                            quote["checkout_currency"], quote["checkout_subtotal_minor"],
                            quote["checkout_tax_minor"], quote["checkout_total_minor"],
                            quote["tax_policy_id"], quote["tax_treatment"],
                            quote["tax_rate_basis_points"], quote["tax_inclusive"],
                            quote["reverse_charge"], quote["fx_rate_units"],
                            quote["fx_rate_decimal"], quote["fx_publication_date"],
                            quote["fx_retrieved_at"], quote["fx_source_url"],
                            quote["quote_expires_at"],
                            json.dumps(profile, sort_keys=True), self.billing_config["terms_version"],
                            now, self.billing_config["privacy_version"], now,
                            quote_token_hash, now, now,
                        ),
                    )
                    self._order_event(
                        connection, order_id, "order.created", "customer",
                        detail={"currency": quote["checkout_currency"], "total_minor": quote["checkout_total_minor"]},
                        now=now,
                    )
                    self._audit(
                        connection, "billing.payment_order_created", actor_user_id=user_id,
                        actor_role="customer", target_type="payment_order", target_id=order_id,
                        detail={"currency": quote["checkout_currency"], "total_minor": quote["checkout_total_minor"]}, now=now,
                    )
        finally:
            connection.close()
        return self._ensure_provider_order(order_id)

    def _order_by_idempotency(self, user_id: str, key: str) -> Any | None:
        connection = self.database.connect()
        try:
            return connection.execute(
                "SELECT * FROM payment_orders WHERE user_id = ? AND idempotency_key = ?",
                (user_id, key),
            ).fetchone()
        finally:
            connection.close()

    @staticmethod
    def _order_event(
        connection: Any,
        order_id: str,
        event_type: str,
        actor: str,
        *,
        provider_event_type: str | None = None,
        provider_order_id: str | None = None,
        outcome: str = "success",
        detail: dict[str, Any] | None = None,
        now: float,
    ) -> None:
        connection.execute(
            """
            INSERT INTO payment_order_events(
                order_id, event_type, actor, provider_event_type,
                provider_order_id, outcome, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id, event_type, actor, provider_event_type, provider_order_id,
                outcome, json.dumps(detail or {}, sort_keys=True), now,
            ),
        )

    def _attach_provider_order(self, order_id: str, provider_order: dict[str, Any]) -> None:
        provider_id = str(provider_order.get("id") or "").strip()
        checkout_url = str(
            provider_order.get("checkout_url")
            or provider_order.get("public_checkout_url")
            or provider_order.get("url")
            or ""
        ).strip()
        if not provider_id or not checkout_url:
            raise BillingError(502, "PAYMENT_PROVIDER_INVALID_RESPONSE", "Revolut returned an incomplete order")
        connection = self.database.connect()
        try:
            order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
            if order is None:
                raise BillingError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found")
            self._verify_provider_identity(order, provider_order)
            now = self._now()
            with self.database.transaction(connection):
                current = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
                if current["provider_order_id"] and str(current["provider_order_id"]) != provider_id:
                    raise BillingError(409, "PAYMENT_ORDER_CONFLICT", "Payment order is attached to another provider order")
                connection.execute(
                    """
                    UPDATE payment_orders
                    SET provider_order_id = ?, provider_checkout_url = ?,
                        provider_state = ?, status = CASE WHEN status = 'CREATING' THEN 'PENDING' ELSE status END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (provider_id, checkout_url, str(provider_order.get("state") or "pending").upper(), now, order_id),
                )
                self._order_event(
                    connection, order_id, "order.provider_attached", "system",
                    provider_order_id=provider_id, detail={"state": str(provider_order.get("state") or "pending")}, now=now,
                )
        finally:
            connection.close()

    def _verify_provider_identity(self, order: Any, provider_order: dict[str, Any]) -> None:
        if provider_order.get("type") and str(provider_order["type"]).lower() != "payment":
            raise BillingError(
                409,
                "PAYMENT_ORDER_MISMATCH",
                "Revolut returned a non-payment order for a credit purchase",
            )
        if provider_order.get("id") and str(provider_order["id"]) != str(order["provider_order_id"] or provider_order["id"]):
            raise BillingError(409, "PAYMENT_ORDER_MISMATCH", "Revolut order identity does not match the Coresome order")
        if provider_order.get("amount") is not None and int(provider_order["amount"]) != int(order["checkout_total_minor"]):
            raise BillingError(409, "PAYMENT_AMOUNT_MISMATCH", "Revolut order amount does not match the immutable quote")
        if provider_order.get("currency") is not None and str(provider_order["currency"]).upper() != str(order["checkout_currency"]):
            raise BillingError(409, "PAYMENT_CURRENCY_MISMATCH", "Revolut order currency does not match the immutable quote")
        metadata = provider_order.get("merchant_order_data") or provider_order.get("metadata") or {}
        if isinstance(metadata, dict) and metadata.get("reference"):
            if str(metadata["reference"]) != str(order["merchant_reference"]):
                raise BillingError(409, "PAYMENT_REFERENCE_MISMATCH", "Revolut merchant reference does not match")

    def _ensure_provider_order(self, order_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
        finally:
            connection.close()
        if order is None:
            raise BillingError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found")
        if order["provider_order_id"] and order["provider_checkout_url"]:
            return self._order_public(order)
        now = self._now()
        lock_token = f"create-{uuid.uuid4()}"
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                claimed = connection.execute(
                    """
                    UPDATE payment_orders
                    SET provider_create_lock_token = ?, provider_create_lock_until = ?, updated_at = ?
                    WHERE id = ? AND provider_order_id IS NULL
                      AND (provider_create_lock_until IS NULL OR provider_create_lock_until <= ?)
                    """,
                    (lock_token, now + 45, now, order_id, now),
                )
                if claimed.rowcount != 1:
                    current = connection.execute(
                        "SELECT * FROM payment_orders WHERE id = ?", (order_id,)
                    ).fetchone()
                    if current is not None and current["provider_order_id"] and current["provider_checkout_url"]:
                        return self._order_public(current)
                    raise BillingError(
                        409,
                        "PAYMENT_CREATION_IN_PROGRESS",
                        "Revolut checkout is already being prepared. Retry with the same payment request.",
                    )
        finally:
            connection.close()
        try:
            client = self._revolut_client()
            existing = client.find_order_by_reference(str(order["merchant_reference"]))
            if existing is not None:
                full_existing = client.get_order(str(existing.get("id") or ""))
                self._attach_provider_order(order_id, full_existing)
            else:
                base_return_url = str(
                    self.payments_config.get("return_url")
                    or "https://coresome.eu/dashboard/billing?payment=return"
                )
                return_parts = urllib.parse.urlsplit(base_return_url)
                return_query = urllib.parse.parse_qsl(
                    return_parts.query, keep_blank_values=True
                )
                return_query.append(("order", order_id))
                redirect_url = urllib.parse.urlunsplit(
                    (
                        return_parts.scheme,
                        return_parts.netloc,
                        return_parts.path,
                        urllib.parse.urlencode(return_query),
                        "",
                    )
                )
                profile = json.loads(order["billing_snapshot_json"])
                customer_name = (
                    profile.get("legal_company_name")
                    if profile.get("account_type") == "BUSINESS"
                    else profile.get("full_name")
                ) or profile.get("full_name") or "Coresome customer"
                created = client.create_order(
                    amount_minor=int(order["checkout_total_minor"]),
                    currency=str(order["checkout_currency"]),
                    description=f"Coresome European GPU Cloud USD service credits ${int(order['requested_credit_minor']) / 100:.2f}",
                    redirect_url=redirect_url,
                    customer_name=str(customer_name),
                    customer_email=str(profile.get("billing_email") or ""),
                    merchant_reference=str(order["merchant_reference"]),
                    expire_pending_after=f"PT{max(60, min(86400, int(max(0.0, float(order['quote_expires_at']) - now) or 60)))}S",
                )
                self._attach_provider_order(order_id, created)
        except (RevolutError, BillingError) as error:
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    now = self._now()
                    connection.execute(
                        "UPDATE payment_orders SET failure_reason = ?, updated_at = ? WHERE id = ? AND status IN ('CREATING', 'PENDING')",
                        (str(error)[:300], now, order_id),
                    )
                    self._order_event(
                        connection, order_id, "order.provider_error", "system", outcome="failure",
                        detail={"code": getattr(error, "code", "provider_error")}, now=now,
                    )
            finally:
                connection.close()
            raise BillingError(503, "PAYMENT_PROVIDER_UNAVAILABLE", "Revolut checkout could not be prepared. Retry with the same payment request.") from error
        finally:
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE payment_orders
                        SET provider_create_lock_until = NULL, provider_create_lock_token = NULL
                        WHERE id = ? AND provider_create_lock_token = ?
                        """,
                        (order_id, lock_token),
                    )
            finally:
                connection.close()
        connection = self.database.connect()
        try:
            order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
            return self._order_public(order)
        finally:
            connection.close()

    def get_order(self, user_id: str, order_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            order = connection.execute(
                "SELECT * FROM payment_orders WHERE id = ? AND user_id = ?", (order_id, user_id)
            ).fetchone()
            if order is None:
                raise BillingError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found")
            return self._order_public(order)
        finally:
            connection.close()

    def list_orders(self, user_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM payment_orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(int(limit), 200))),
            ).fetchall()
            return [self._order_public(row) for row in rows]
        finally:
            connection.close()

    @staticmethod
    def _order_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "merchant_reference": row["merchant_reference"],
            "status": row["status"],
            "provider_state": row["provider_state"],
            "provider_order_id": row["provider_order_id"],
            "requested_credit_usd": f"{Decimal(int(row['requested_credit_minor'])) / Decimal(100):.2f}",
            "checkout_currency": row["checkout_currency"],
            "checkout_subtotal": f"{Decimal(int(row['checkout_subtotal_minor'])) / Decimal(100):.2f}",
            "tax_amount": f"{Decimal(int(row['checkout_tax_minor'])) / Decimal(100):.2f}",
            "checkout_total": f"{Decimal(int(row['checkout_total_minor'])) / Decimal(100):.2f}",
            "tax_treatment": InvoiceProcessor.customer_tax_treatment_label(
                str(row["tax_treatment"] or ""),
                currency=str(row["checkout_currency"]),
                tax_minor=int(row["checkout_tax_minor"]),
                tax_rate_basis_points=int(row["tax_rate_basis_points"]),
            ),
            "exchange_rate": row["fx_rate_decimal"],
            "exchange_rate_publication_date": row["fx_publication_date"],
            "quote_expires_at": utc_iso(float(row["quote_expires_at"])),
            "checkout_url": row["provider_checkout_url"],
            "terms_version": row["terms_version"],
            "privacy_version": row["privacy_version"],
            "created_at": utc_iso(float(row["created_at"])),
            "updated_at": utc_iso(float(row["updated_at"])),
            "completed_at": utc_iso(float(row["completed_at"])) if row["completed_at"] is not None else None,
        }

    def reconcile_order(self, order_id: str, *, actor: str = "system") -> dict[str, Any]:
        connection = self.database.connect()
        try:
            order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
        finally:
            connection.close()
        if order is None:
            raise BillingError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found")
        if order["status"] == "COMPLETED" and order["provider_order_id"]:
            return self._reconcile_provider_refunds(order, actor=actor)
        now = self._now()
        client = self._revolut_client()
        provider_order = None
        if order["provider_order_id"]:
            provider_order = client.get_order(str(order["provider_order_id"]))
        else:
            provider_order = client.find_order_by_reference(str(order["merchant_reference"]))
            if provider_order is not None:
                full_provider_order = client.get_order(str(provider_order.get("id") or ""))
                self._attach_provider_order(order_id, full_provider_order)
                provider_order = full_provider_order
        if provider_order is None:
            if now > float(order["quote_expires_at"]):
                self._set_order_status(order_id, "EXPIRED", provider_state="EXPIRED", actor=actor)
            connection = self.database.connect()
            try:
                return self._order_public(connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone())
            finally:
                connection.close()
        self._verify_provider_identity(order, provider_order)
        provider_id = str(provider_order.get("id") or order["provider_order_id"] or "")
        state = str(provider_order.get("state") or provider_order.get("status") or "").lower()
        if state == "completed":
            self._complete_order(order, provider_order, actor=actor)
        elif state in {"cancelled", "canceled"}:
            self._set_order_status(order_id, "CANCELLED", provider_state=state.upper(), provider_order_id=provider_id, actor=actor)
        elif state == "failed":
            self._set_order_status(order_id, "FAILED", provider_state=state.upper(), provider_order_id=provider_id, actor=actor)
        elif state in {"pending", "processing", "authorised", "authorized"}:
            if now > float(order["quote_expires_at"]) and state == "pending":
                try:
                    client.cancel_order(provider_id)
                    refreshed = client.get_order(provider_id)
                    if str(refreshed.get("state") or "").lower() in {"cancelled", "canceled"}:
                        self._set_order_status(order_id, "EXPIRED", provider_state="CANCELLED", provider_order_id=provider_id, actor=actor)
                except RevolutError:
                    pass
            else:
                self._set_order_status(order_id, "PENDING", provider_state=state.upper(), provider_order_id=provider_id, actor=actor)
        connection = self.database.connect()
        try:
            current = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
            if current["status"] == "COMPLETED":
                return self._reconcile_provider_refunds(current, actor=actor)
            return self._order_public(current)
        finally:
            connection.close()

    def _set_order_status(
        self,
        order_id: str,
        status: str,
        *,
        provider_state: str,
        provider_order_id: str | None = None,
        actor: str,
    ) -> None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                current = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
                if current["status"] in {"COMPLETED", "REFUNDED", "PARTIALLY_REFUNDED", "CHARGEBACK"}:
                    return
                connection.execute(
                    """
                    UPDATE payment_orders
                    SET status = ?, provider_state = ?, provider_order_id = COALESCE(provider_order_id, ?),
                        updated_at = ?, failure_reason = CASE WHEN ? IN ('FAILED', 'CANCELLED', 'EXPIRED') THEN failure_reason ELSE NULL END
                    WHERE id = ?
                    """,
                    (status, provider_state, provider_order_id, now, status, order_id),
                )
                self._order_event(connection, order_id, "order.status_changed", actor, provider_order_id=provider_order_id, detail={"status": status, "provider_state": provider_state}, now=now)
                if status == "FAILED" and current["status"] != "FAILED":
                    self._queue_billing_email(
                        connection,
                        user_id=str(current["user_id"]),
                        identity="billing",
                        kind="PAYMENT_FAILED",
                        deduplication_key=f"payment_failed:{order_id}",
                        payload={
                            "order_id": order_id,
                            "amount": f"{Decimal(int(current['checkout_total_minor'])) / Decimal(100):.2f}",
                            "currency": current["checkout_currency"],
                        },
                        now=now,
                    )
        finally:
            connection.close()

    @staticmethod
    def _queue_billing_email(
        connection: Any,
        *,
        user_id: str,
        identity: str,
        kind: str,
        deduplication_key: str,
        payload: dict[str, Any],
        now: float,
    ) -> None:
        connection.execute(
            """
            INSERT OR IGNORE INTO billing_notification_events(
                id, user_id, identity, kind, deduplication_key,
                payload_json, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
            """,
            (
                f"notif-{uuid.uuid4()}",
                user_id,
                identity,
                kind,
                deduplication_key,
                json.dumps(payload, sort_keys=True),
                now,
            ),
        )

    def _complete_order(self, observed_order: Any, provider_order: dict[str, Any], *, actor: str) -> None:
        now = self._now()
        provider_id = str(provider_order.get("id") or observed_order["provider_order_id"])
        state = str(provider_order.get("state") or "completed").upper()
        connection = self.database.connect()
        completed_user_id: str | None = None
        try:
            with self.database.transaction(connection):
                order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (observed_order["id"],)).fetchone()
                if order["status"] == "COMPLETED":
                    return
                self._verify_provider_identity(order, provider_order)
                payout_minor = int(provider_order.get("outstanding_amount") or 0)
                if provider_order.get("outstanding_amount") is not None and payout_minor != 0:
                    raise BillingError(409, "PAYMENT_NOT_SETTLED", "Revolut reports an outstanding amount")
                connection.execute(
                    """
                    UPDATE payment_orders
                    SET status = 'COMPLETED', provider_state = ?, provider_order_id = ?,
                        completed_at = ?, updated_at = ?, failure_reason = NULL
                    WHERE id = ?
                    """,
                    (state, provider_id, now, now, order["id"]),
                )
                self._order_event(
                    connection, order["id"], "order.completed", actor,
                    provider_order_id=provider_id, detail={"verified_by": "server_to_server"}, now=now,
                )
                try:
                    _entry, credited = self.ledger.append(
                        connection,
                        user_id=str(order["user_id"]),
                        entry_type="CREDIT_PURCHASE",
                        amount_units=int(order["credit_amount_units"]),
                        idempotency_key=f"payment:{order['id']}",
                        description=f"Purchased USD service credits ({format_minor(int(order['requested_credit_minor']), 'USD')})",
                        reference_type="payment_order",
                        reference_id=str(order["id"]),
                        metadata={"currency": order["checkout_currency"], "provider": "revolut", "provider_order_id": provider_id},
                        created_by=actor,
                        now=now,
                    )
                except LedgerError as error:
                    raise BillingError(409, "LEDGER_CONFLICT", str(error)) from error
                billing_snapshot = json.loads(order["billing_snapshot_json"])
                invoice_client = {
                    "name": billing_snapshot.get("legal_company_name") if billing_snapshot.get("account_type") == "BUSINESS" else billing_snapshot.get("full_name"),
                    "vatCode": billing_snapshot.get("vat_id") or billing_snapshot.get("tax_id") or "",
                    "isTaxPayer": bool(
                        billing_snapshot.get("vat_status") == "VAT_REGISTERED"
                        or billing_snapshot.get("vat_id")
                    ),
                    "regCom": billing_snapshot.get("trade_registry_number") or "",
                    "address": " ".join(x for x in (billing_snapshot.get("address_line1"), billing_snapshot.get("address_line2")) if x),
                    "city": billing_snapshot.get("city"),
                    "county": billing_snapshot.get("region"),
                    "country": billing_snapshot.get("country_code"),
                    "email": billing_snapshot.get("billing_email"),
                    "saveToDb": False,
                }
                customer_snapshot = {"billing": billing_snapshot, "invoice_client": invoice_client}
                tax_policy = connection.execute(
                    "SELECT * FROM tax_policies WHERE id = ?", (order["tax_policy_id"],)
                ).fetchone()
                self.invoices.enqueue_for_order(
                    connection, order, customer_snapshot=customer_snapshot, tax_policy=tax_policy, now=now
                )
                connection.execute(
                    """
                    INSERT OR IGNORE INTO billing_notification_events(
                        id, user_id, kind, deduplication_key, payload_json, status, created_at
                    ) VALUES (?, ?, 'PAYMENT_CONFIRMED', ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
                    """,
                    (
                        f"notif-{uuid.uuid4()}", order["user_id"], f"payment:{order['id']}",
                        json.dumps({"order_id": order["id"], "credit_usd": f"{Decimal(int(order['requested_credit_minor'])) / Decimal(100):.2f}"}),
                        now,
                    ),
                )
                self._audit(
                    connection, "billing.payment_completed", actor_user_id=str(order["user_id"]),
                    actor_role="customer", target_type="payment_order", target_id=str(order["id"]),
                    detail={"credit_units": int(order["credit_amount_units"]), "verified_by": "server_to_server"}, now=now,
                )
                if credited:
                    completed_user_id = str(order["user_id"])
        finally:
            connection.close()
        if completed_user_id is not None:
            try:
                self.balance_notifications.rearm_after_topup(completed_user_id)
            except Exception:
                # The purchase confirmation remains authoritative; warning
                # state can be rebuilt by the next reconciliation tick.
                pass

    def _reconcile_provider_refunds(self, order: Any, *, actor: str) -> dict[str, Any]:
        client = self._revolut_client()
        provider_order = client.get_order(str(order["provider_order_id"]))
        self._verify_provider_identity(order, provider_order)
        connection = self.database.connect()
        try:
            completed_local_minor = int(
                connection.execute(
                    """
                    SELECT COALESCE(SUM(amount_minor), 0) FROM payment_refunds
                    WHERE payment_order_id = ? AND status = 'COMPLETED'
                    """,
                    (order["id"],),
                ).fetchone()[0]
            )
        finally:
            connection.close()
        provider_refunded_minor = int(provider_order.get("refunded_amount") or 0)
        # The original order's aggregate can lag its refund order webhook. A
        # locally COMPLETED refund is itself backed by an authoritative
        # provider refund-order lookup, so use the larger verified total.
        refunded_minor = max(provider_refunded_minor, completed_local_minor)
        if refunded_minor <= 0:
            connection = self.database.connect()
            try:
                return self._order_public(connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order["id"],)).fetchone())
            finally:
                connection.close()
        total_minor = int(order["checkout_total_minor"])
        if refunded_minor > total_minor:
            raise BillingError(409, "REFUND_EXCEEDS_PAYMENT", "Revolut refunded amount exceeds the payment")
        target_units = int(
            (Decimal(int(order["credit_amount_units"])) * Decimal(refunded_minor) / Decimal(total_minor))
            .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT COALESCE(SUM(-amount_units), 0) FROM real_credit_ledger "
                    "WHERE reference_type = 'payment_order' AND reference_id = ? AND entry_type = 'REFUND'",
                    (order["id"],),
                ).fetchone()[0]
                delta = target_units - int(existing)
                now = self._now()
                if delta > 0:
                    self.ledger.append(
                        connection,
                        user_id=str(order["user_id"]),
                        entry_type="REFUND",
                        amount_units=-delta,
                        idempotency_key=f"refund:{order['id']}:{refunded_minor}",
                        description=f"Revolut refund reconciled ({format_minor(refunded_minor, order['checkout_currency'])})",
                        reference_type="payment_order",
                        reference_id=str(order["id"]),
                        metadata={"provider_refunded_minor": refunded_minor},
                        created_by=actor,
                        allow_negative=True,
                        now=now,
                    )
                    self._queue_billing_email(
                        connection,
                        user_id=str(order["user_id"]),
                        identity="billing",
                        kind="REFUND_CONFIRMED",
                        deduplication_key=f"refund_confirmed:{order['id']}:{refunded_minor}",
                        payload={
                            "order_id": str(order["id"]),
                            "amount": f"{Decimal(refunded_minor) / Decimal(100):.2f}",
                            "currency": str(order["checkout_currency"]),
                        },
                        now=now,
                    )
                status = "REFUNDED" if refunded_minor == total_minor else "PARTIALLY_REFUNDED"
                connection.execute(
                    "UPDATE payment_orders SET status = ?, provider_state = ?, updated_at = ? WHERE id = ?",
                    (status, str(provider_order.get("state") or "completed").upper(), now, order["id"]),
                )
                self._order_event(connection, order["id"], "order.refund_reconciled", actor, provider_order_id=str(order["provider_order_id"]), detail={"refunded_minor": refunded_minor, "status": status}, now=now)
                current = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order["id"],)).fetchone()
                return self._order_public(current)
        finally:
            connection.close()

    def handle_webhook(self, raw_body: bytes, headers: Any) -> None:
        try:
            client = self._revolut_client(require_webhook=True)
        except RevolutError as error:
            raise BillingError(
                503,
                "WEBHOOK_NOT_CONFIGURED",
                "Revolut webhook verification is not configured",
            ) from error
        signature = str(headers.get("Revolut-Signature") or headers.get("revolut-signature") or "")
        timestamp = str(headers.get("Revolut-Request-Timestamp") or headers.get("revolut-request-timestamp") or "")
        if len(raw_body) > 1_048_576 or not verify_webhook_signature(
            raw_body, signature, timestamp, client.config.webhook_secret
        ):
            raise BillingError(401, "INVALID_WEBHOOK_SIGNATURE", "Webhook signature or timestamp is invalid")
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise BillingError(400, "INVALID_WEBHOOK_PAYLOAD", "Webhook payload is invalid") from error
        if not isinstance(payload, dict):
            raise BillingError(400, "INVALID_WEBHOOK_PAYLOAD", "Webhook payload must be an object")
        event = str(payload.get("event") or "").strip().upper()
        order_id = str(payload.get("order_id") or "").strip()
        reference = str(payload.get("merchant_order_ext_ref") or "").strip()
        if not event or not (order_id or reference or payload.get("dispute_id")):
            raise BillingError(400, "INVALID_WEBHOOK_PAYLOAD", "Webhook event is incomplete")
        fingerprint = hashlib.sha256(
            json.dumps({"event": event, "order_id": order_id, "reference": reference, "dispute_id": payload.get("dispute_id")}, sort_keys=True).encode("utf-8")
            + b"\0" + hashlib.sha256(raw_body).digest()
        ).hexdigest()
        now = self._now()
        connection = self.database.connect()
        try:
            inserted = connection.execute(
                """
                INSERT OR IGNORE INTO payment_webhook_events(
                    event_fingerprint, provider, provider_event_type,
                    provider_order_id, merchant_reference,
                    signature_timestamp_ms, received_at, outcome
                ) VALUES (?, 'revolut', ?, ?, ?, ?, ?, 'RECEIVED')
                """,
                (fingerprint, event, order_id or None, reference or None, int(timestamp), now),
            ).rowcount
            if inserted == 0:
                connection.execute(
                    """
                    UPDATE payment_webhook_events
                    SET duplicate_count = duplicate_count + 1, last_duplicate_at = ?
                    WHERE event_fingerprint = ?
                    """,
                    (now, fingerprint),
                )
            row = connection.execute(
                "SELECT * FROM payment_webhook_events WHERE event_fingerprint = ?", (fingerprint,)
            ).fetchone()
            if row is not None and row["outcome"] in {"PROCESSED", "IGNORED"}:
                return
        finally:
            connection.close()
        try:
            if event in REVOLUT_ORDER_EVENTS:
                if not order_id and not reference:
                    raise BillingError(400, "INVALID_WEBHOOK_PAYLOAD", "Order webhook lacks an order reference")
                connection = self.database.connect()
                try:
                    local = None
                    if order_id:
                        local = connection.execute("SELECT * FROM payment_orders WHERE provider_order_id = ?", (order_id,)).fetchone()
                    if local is None and reference:
                        local = connection.execute("SELECT * FROM payment_orders WHERE merchant_reference = ?", (reference,)).fetchone()
                    if local is not None and reference and str(local["merchant_reference"]) != reference:
                        raise BillingError(
                            409,
                            "WEBHOOK_ORDER_ASSOCIATION_MISMATCH",
                            "Webhook order and merchant reference belong to different payment orders",
                        )
                finally:
                    connection.close()
                if local is None:
                    handled_refund = bool(
                        order_id
                        and self._reconcile_refund_order_webhook(
                            order_id, actor="revolut_webhook"
                        )
                    )
                    outcome = "PROCESSED" if handled_refund else "IGNORED"
                else:
                    self.reconcile_order(str(local["id"]), actor="revolut_webhook")
                    outcome = "PROCESSED"
            elif event in REVOLUT_DISPUTE_EVENTS:
                dispute_id = str(payload.get("dispute_id") or "").strip()
                if not dispute_id:
                    raise BillingError(400, "INVALID_WEBHOOK_PAYLOAD", "Dispute webhook lacks a dispute id")
                dispute = self._revolut_client().get_dispute(dispute_id)
                self._reconcile_dispute(dispute, actor="revolut_webhook")
                outcome = "PROCESSED"
            else:
                outcome = "IGNORED"
        except Exception as error:
            self._finish_webhook(fingerprint, "RETRY_PENDING", str(error)[:300])
            raise
        self._finish_webhook(fingerprint, outcome, None)

    def _reconcile_refund_order_webhook(
        self, provider_refund_id: str, *, actor: str
    ) -> bool:
        """Process a signed webhook for a Revolut order whose type is refund."""
        client = self._revolut_client()
        provider_refund = client.get_order(provider_refund_id)
        if str(provider_refund.get("type") or "").lower() != "refund":
            return False
        related_order_id = str(provider_refund.get("related_order_id") or "").strip()
        if not related_order_id:
            raise BillingError(
                409,
                "REFUND_ORDER_MISMATCH",
                "Revolut refund order does not identify the original payment",
            )
        connection = self.database.connect()
        try:
            original = connection.execute(
                "SELECT * FROM payment_orders WHERE provider_order_id = ?",
                (related_order_id,),
            ).fetchone()
        finally:
            connection.close()
        if original is None:
            return False
        amount_minor = int(provider_refund.get("amount") or 0)
        currency = str(provider_refund.get("currency") or "").upper()
        if amount_minor <= 0 or currency != str(original["checkout_currency"]):
            raise BillingError(
                409,
                "REFUND_AMOUNT_MISMATCH",
                "Revolut refund amount or currency does not match the original payment",
            )
        self._verify_provider_refund(
            original,
            provider_refund,
            provider_refund_id=provider_refund_id,
            amount_minor=amount_minor,
            currency=currency,
        )
        state = str(
            provider_refund.get("state") or provider_refund.get("status") or "pending"
        ).lower()
        status = (
            "COMPLETED"
            if state in {"completed", "succeeded", "success"}
            else "FAILED"
            if state in {"failed", "cancelled", "canceled"}
            else "PENDING"
        )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT * FROM payment_refunds WHERE provider_refund_id = ?",
                    (provider_refund_id,),
                ).fetchone()
                if existing is None:
                    # A refund API response and its webhook can race. If the
                    # local request row exists without a provider ID, attach it
                    # instead of creating a duplicate.
                    existing = connection.execute(
                        """
                        SELECT * FROM payment_refunds
                        WHERE payment_order_id = ? AND provider_refund_id IS NULL
                          AND amount_minor = ? AND currency = ?
                          AND status IN ('REQUESTED', 'PENDING')
                        ORDER BY created_at ASC LIMIT 1
                        """,
                        (original["id"], amount_minor, currency),
                    ).fetchone()
                if existing is not None:
                    refund_record_id = str(existing["id"])
                    connection.execute(
                        """
                        UPDATE payment_refunds
                        SET provider_refund_id = ?, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (provider_refund_id, status, now, refund_record_id),
                    )
                else:
                    refund_record_id = f"ref-webhook-{uuid.uuid4()}"
                    connection.execute(
                        """
                        INSERT INTO payment_refunds(
                            id, payment_order_id, provider_refund_id, amount_minor,
                            currency, status, idempotency_key, reason, created_at,
                            updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            refund_record_id,
                            original["id"],
                            provider_refund_id,
                            amount_minor,
                            currency,
                            status,
                            f"revolut-webhook-refund:{provider_refund_id}",
                            "Revolut refund observed through signed webhook",
                            now,
                            now,
                        ),
                    )
                self._order_event(
                    connection,
                    str(original["id"]),
                    "refund.webhook_reconciled",
                    actor,
                    provider_order_id=provider_refund_id,
                    detail={
                        "refund_id": refund_record_id,
                        "status": status,
                        "provider_state": state.upper(),
                    },
                    now=now,
                )
        finally:
            connection.close()
        if status == "COMPLETED":
            self._reconcile_provider_refunds(original, actor=actor)
        return True

    def _finish_webhook(self, fingerprint: str, outcome: str, reason: str | None) -> None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE payment_webhook_events SET processed_at = ?, outcome = ?, failure_reason = ? WHERE event_fingerprint = ?",
                    (now, outcome, reason, fingerprint),
                )
        finally:
            connection.close()

    def record_real_usage(
        self,
        connection: Any,
        deployment: Any,
        *,
        snapshot_id: str,
        charge_kind: str,
        cost_usd: Any,
        now: float,
    ) -> None:
        # Old deployments retain their historical funding_mode value for audit
        # separation. They are not eligible for real-ledger accrual, even if a
        # stale scheduler interval appears after the cleanup migration.
        legacy_mode = (
            str(deployment["funding_mode"])
            if "funding_mode" in deployment.keys()
            else ""
        )
        if legacy_mode != "REAL":
            return
        try:
            target_units = int(
                (as_decimal(cost_usd, label="usage cost") * Decimal(UNITS_PER_USD))
                .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
        except MoneyError:
            target_units = 0
        if target_units <= 0:
            return
        meter = connection.execute(
            "SELECT * FROM real_usage_meter WHERE usage_interval_id = ?", (snapshot_id,)
        ).fetchone()
        charged = int(meter["charged_units"]) if meter is not None else 0
        delta = target_units - charged
        if delta == 0:
            return
        is_storage = "STORAGE" in charge_kind
        entry_type = "STORAGE_USAGE" if is_storage else "GPU_USAGE"
        if delta > 0:
            # Expiring promotional credit is consumed first. The remaining
            # amount is charged to the paid USD service-credit ledger. Both
            # entries are idempotent and committed in the caller's transaction.
            try:
                promotional_units = self.promotions.consume_usage(
                    connection,
                    user_id=str(deployment["user_id"]),
                    amount_units=delta,
                    snapshot_id=snapshot_id,
                    operation_key=(
                        f"promo:usage:{snapshot_id}:{charged}:{target_units}"
                    ),
                    now=now,
                    charge_kind=charge_kind,
                )
            except PromotionError as error:
                raise LedgerError(str(error)) from error
            paid_delta = delta - promotional_units
            key = f"real-usage:{snapshot_id}:{charged}:{target_units}"
            amount = -paid_delta
            description = f"{charge_kind.replace('_', ' ').title()} usage for {deployment['name']}"
            kind = entry_type
        else:
            shortfall = -delta
            paid_row = connection.execute(
                """
                SELECT COALESCE(-SUM(amount_units), 0)
                FROM real_credit_ledger
                WHERE user_id = ? AND reference_type = 'usage_snapshot'
                  AND reference_id = ?
                  AND entry_type IN ('GPU_USAGE', 'STORAGE_USAGE', 'CORRECTION')
                """,
                (str(deployment["user_id"]), snapshot_id),
            ).fetchone()
            paid_consumed = max(0, int(paid_row[0] or 0))
            paid_restore = min(shortfall, paid_consumed)
            if paid_restore > 0:
                self.ledger.append(
                    connection,
                    user_id=str(deployment["user_id"]),
                    entry_type="CORRECTION",
                    amount_units=paid_restore,
                    idempotency_key=(
                        f"real-usage-adjust:{snapshot_id}:{charged}:{target_units}"
                    ),
                    description=f"Usage correction for {deployment['name']}",
                    reference_type="usage_snapshot",
                    reference_id=snapshot_id,
                    metadata={
                        "deployment_id": deployment["id"],
                        "charge_kind": charge_kind,
                        "target_units": target_units,
                    },
                    created_by="usage_reconciler",
                    allow_negative=True,
                    now=now,
                )
            promotional_restore = shortfall - paid_restore
            if promotional_restore > 0:
                try:
                    self.promotions.restore_usage(
                        connection,
                        user_id=str(deployment["user_id"]),
                        amount_units=promotional_restore,
                        snapshot_id=snapshot_id,
                        operation_key=(
                            f"promo:usage-reversal:{snapshot_id}:{charged}:{target_units}"
                        ),
                        now=now,
                        charge_kind=charge_kind,
                    )
                except PromotionError as error:
                    raise LedgerError(str(error)) from error
        if delta > 0 and amount != 0:
            self.ledger.append(
                connection,
                user_id=str(deployment["user_id"]),
                entry_type=kind,
                amount_units=amount,
                idempotency_key=key,
                description=description,
                reference_type="usage_snapshot",
                reference_id=snapshot_id,
                metadata={
                    "deployment_id": deployment["id"],
                    "charge_kind": charge_kind,
                    "target_units": target_units,
                },
                created_by="usage_reconciler",
                allow_negative=True,
                now=now,
            )
        connection.execute(
            """
            INSERT INTO real_usage_meter(
                usage_interval_id, deployment_id, user_id, charged_units,
                last_cost_units, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(usage_interval_id) DO UPDATE SET
                charged_units = excluded.charged_units,
                last_cost_units = excluded.last_cost_units,
                updated_at = excluded.updated_at
            """,
            (snapshot_id, deployment["id"], deployment["user_id"], target_units, target_units, now),
        )

    def real_balance_units(self, connection: Any, user_id: str) -> int:
        return self.ledger.balance_units(connection, user_id)

    def real_balance_usd(self, connection: Any, user_id: str) -> Decimal:
        return units_to_decimal(self.ledger.balance_units(connection, user_id))

    def promotional_balance_units(self, connection: Any, user_id: str) -> int:
        return self.promotions.active_balance_units(
            connection, user_id, now=self._now()
        )

    def promotional_balance_usd(self, connection: Any, user_id: str) -> Decimal:
        return units_to_decimal(
            self.promotional_balance_units(connection, user_id)
        )

    def spendable_balance_units(self, connection: Any, user_id: str) -> int:
        return self.ledger.balance_units(
            connection, user_id
        ) + self.promotional_balance_units(connection, user_id)

    def spendable_balance_usd(self, connection: Any, user_id: str) -> Decimal:
        return units_to_decimal(self.spendable_balance_units(connection, user_id))

    def minimum_deployment_balance(self, hourly_usd: Any) -> Decimal:
        configured = Decimal(str(self.billing_config["minimum_deployment_balance_usd"]))
        reserve_hours = max(1, int(self.billing_config.get("minimum_runtime_reserve_hours", 1)))
        return max(configured, Decimal(str(hourly_usd)) * Decimal(reserve_hours))

    def wallet_summary(self, user_id: str, *, current_spending_rate_usd: float = 0.0, estimated_remaining_seconds: float | None = None) -> dict[str, Any]:
        balance_state: dict[str, Any] | None = None
        try:
            balance_state = self.balance_notifications.evaluate_user(user_id)
        except Exception:
            # Notification state must never make real balances unavailable.
            balance_state = None
        connection = self.database.connect()
        try:
            paid_balance_units = self.ledger.balance_units(connection, user_id)
            promotional_balance_units = self.promotions.active_balance_units(
                connection, user_id, now=self._now()
            )
            balance_units = paid_balance_units + promotional_balance_units
            open_row = connection.execute(
                """
                SELECT COALESCE(SUM(u.cost_usd), 0) FROM usage_snapshots u
                JOIN deployments d ON d.id = u.deployment_id
                WHERE u.user_id = ? AND u.stopped_at IS NULL
                """,
                (user_id,),
            ).fetchone()
            pending_units = int(
                (as_decimal(open_row[0], label="pending usage") * Decimal(UNITS_PER_USD))
                .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            available_units = balance_units - pending_units
            paid_available_units = paid_balance_units - pending_units
            ledger_rows = self.ledger.entries_for_user(connection, user_id, limit=200)
            promotional_rows = self.promotions.ledger_for_user(
                connection, user_id, limit=200
            )
            invoice_rows = connection.execute(
                "SELECT * FROM invoice_records WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
                (user_id,),
            ).fetchall()
            refund_rows = connection.execute(
                """
                SELECT r.* FROM payment_refunds r
                JOIN payment_orders o ON o.id = r.payment_order_id
                WHERE o.user_id = ? ORDER BY r.created_at DESC LIMIT 100
                """,
                (user_id,),
            ).fetchall()
            dispute_rows = connection.execute(
                """
                SELECT d.* FROM payment_disputes d
                JOIN payment_orders o ON o.id = d.payment_order_id
                WHERE o.user_id = ? ORDER BY d.created_at DESC LIMIT 100
                """,
                (user_id,),
            ).fetchall()
            spending = connection.execute(
                """
                SELECT
                  COALESCE(SUM(CASE WHEN entry_type = 'GPU_USAGE' THEN -amount_units ELSE 0 END), 0) AS gpu_units,
                  COALESCE(SUM(CASE WHEN entry_type = 'STORAGE_USAGE' THEN -amount_units ELSE 0 END), 0) AS storage_units
                FROM real_credit_ledger
                WHERE user_id = ? AND created_at >= ?
                """,
                (user_id, self._now() - 30 * 86400),
            ).fetchone()
            promotional_spending = self.promotions.usage_summary(
                connection,
                user_id,
                since=self._now() - 30 * 86400,
            )
            profile_rows = connection.execute(
                "SELECT * FROM billing_profiles WHERE user_id = ? AND archived_at IS NULL "
                "ORDER BY is_default DESC, updated_at DESC",
                (user_id,),
            ).fetchall()
            threshold = Decimal(str(self.billing_config["low_balance_threshold_usd"]))
            available_usd = units_to_decimal(available_units)
            low = bool(current_spending_rate_usd > 0 and available_usd <= threshold)
            usage_chart = self.ledger.daily_series(connection, user_id, days=30)
            chart_by_day = {str(item["date"]): item for item in usage_chart}
            for day, amounts in promotional_spending["daily"].items():
                item = chart_by_day.setdefault(
                    day,
                    {
                        "date": day,
                        "purchases_usd": 0.0,
                        "gpu_usage_usd": 0.0,
                        "storage_usage_usd": 0.0,
                        "other_usd": 0.0,
                    },
                )
                item["gpu_usage_usd"] = round(
                    item["gpu_usage_usd"]
                    + float(units_to_usd(int(amounts["gpu_units"]))),
                    8,
                )
                item["storage_usage_usd"] = round(
                    item["storage_usage_usd"]
                    + float(units_to_usd(int(amounts["storage_units"]))),
                    8,
                )
            usage_chart = [chart_by_day[key] for key in sorted(chart_by_day)]
            if estimated_remaining_seconds is None and balance_state:
                estimated_remaining_seconds = balance_state.get(
                    "estimated_remaining_seconds"
                )
            return {
                "checkout_allowed": self.checkout_allowed(user_id),
                "balance_usd": float(units_to_usd(paid_balance_units)),
                "balance_exact_usd": units_to_display(paid_balance_units),
                "promotional_balance_usd": float(
                    units_to_usd(promotional_balance_units)
                ),
                "promotional_balance_exact_usd": units_to_display(
                    promotional_balance_units
                ),
                "spendable_balance_usd": float(units_to_usd(balance_units)),
                "spendable_balance_exact_usd": units_to_display(balance_units),
                "pending_usage_usd": float(units_to_usd(pending_units)),
                "available_after_open_usage_usd": float(units_to_usd(available_units)),
                "available_exact_usd": units_to_display(available_units),
                "paid_available_after_open_usage_usd": float(
                    units_to_usd(paid_available_units)
                ),
                "current_spending_rate_usd": round(float(current_spending_rate_usd), 8),
                "estimated_remaining_seconds": estimated_remaining_seconds,
                "low_balance": low,
                "low_balance_threshold_usd": float(threshold),
                "gpu_spending_30d_usd": float(
                    units_to_usd(
                        int(spending["gpu_units"])
                        + int(promotional_spending["gpu_units"])
                    )
                ),
                "storage_spending_30d_usd": float(
                    units_to_usd(
                        int(spending["storage_units"])
                        + int(promotional_spending["storage_units"])
                    )
                ),
                "usage_chart": usage_chart,
                "transactions": [
                    self.ledger.public_entry(self.ledger._row(row), iso=utc_iso)
                    for row in ledger_rows
                ],
                "promotional_transactions": promotional_rows,
                "payment_orders": self.list_orders_for_connection(connection, user_id),
                "invoices": [self._invoice_public(row) for row in invoice_rows],
                "refunds": [self._refund_public(row) for row in refund_rows],
                "disputes": [self._dispute_public(row) for row in dispute_rows],
                "billing_profiles": [self._profile_public(row) for row in profile_rows],
            }
        finally:
            connection.close()

    def list_orders_for_connection(self, connection: Any, user_id: str) -> list[dict[str, Any]]:
        rows = connection.execute(
            "SELECT * FROM payment_orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
            (user_id,),
        ).fetchall()
        return [self._order_public(row) for row in rows]

    @staticmethod
    def _invoice_public(row: Any) -> dict[str, Any]:
        pdf_status = (
            str(row["pdf_status"])
            if "pdf_status" in row.keys()
            else "PENDING"
        )
        pdf_available = bool(
            pdf_status == "AVAILABLE"
            and "pdf_bytes" in row.keys()
            and row["pdf_bytes"] is not None
            and row["external_number"]
            and row["status"] in {"ISSUED", "CREDITED"}
        )
        return {
            "id": row["id"],
            "payment_order_id": row["payment_order_id"],
            "status": row["status"],
            "series": row["series"],
            "number": row["external_number"],
            "currency": row["currency"],
            "subtotal": f"{Decimal(int(row['subtotal_minor'])) / Decimal(100):.2f}",
            "tax_amount": f"{Decimal(int(row['tax_minor'])) / Decimal(100):.2f}",
            "total": f"{Decimal(int(row['total_minor'])) / Decimal(100):.2f}",
            "tax_treatment": InvoiceProcessor.customer_tax_treatment_label(
                str(row["tax_treatment"] or ""),
                currency=str(row["currency"]),
                tax_minor=int(row["tax_minor"]),
                tax_rate_basis_points=int(row["tax_rate_basis_points"]),
            ),
            "issued_at": utc_iso(float(row["issued_at"])) if row["issued_at"] is not None else None,
            "pdf_status": pdf_status,
            "pdf_preparing": bool(
                row["status"] in {"ISSUED", "CREDITED"}
                and pdf_status in {"PENDING", "FETCHING", "FAILED"}
            ),
            "download_available": pdf_available,
            "created_at": utc_iso(float(row["created_at"])),
        }

    def list_invoices(self, user_id: str) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM invoice_records WHERE user_id = ? ORDER BY created_at DESC LIMIT 200",
                (user_id,),
            ).fetchall()
            return [self._invoice_public(row) for row in rows]
        finally:
            connection.close()

    def download_invoice_pdf(self, user_id: str, invoice_id: str) -> tuple[bytes, str, str]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM invoice_records WHERE id = ? AND user_id = ?",
                (invoice_id, user_id),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise BillingError(404, "INVOICE_NOT_FOUND", "Invoice not found")
        pdf_status = str(row["pdf_status"] or "PENDING")
        if pdf_status != "AVAILABLE":
            raise BillingError(
                409,
                "INVOICE_PDF_PREPARING",
                "Your invoice is being prepared.",
                details={"pdf_status": pdf_status},
            )
        try:
            data, digest = self.invoices.download_pdf(invoice_id)
        except SmartBillError as error:
            status = 409 if error.code == "PDF_PENDING" else 503
            raise BillingError(status, error.code, str(error)) from error
        number = re.sub(r"[^A-Za-z0-9._-]+", "_", str(row["external_number"] or invoice_id))
        filename = number + ".pdf"
        return data, filename, digest

    def _resend_invoice(
        self,
        invoice_id: str,
        *,
        actor: str,
        actor_user_id: str,
        actor_role: str,
        requester: str,
        cooldown_seconds: int,
        user_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                query = "SELECT * FROM invoice_records WHERE id = ?"
                params: tuple[Any, ...] = (invoice_id,)
                if user_id is not None:
                    query += " AND user_id = ?"
                    params += (user_id,)
                row = connection.execute(query, params).fetchone()
                if row is None:
                    raise BillingError(404, "INVOICE_NOT_FOUND", "Invoice not found")
                if row["status"] not in {"ISSUED", "CREDITED"} or not row["external_number"]:
                    raise BillingError(
                        409,
                        "INVOICE_NOT_ISSUED",
                        "The invoice has not been issued yet",
                    )
                connection.execute(
                    """
                    INSERT OR IGNORE INTO invoice_delivery_controls(
                        invoice_id, customer_last_requested_at,
                        customer_request_count, admin_last_requested_at,
                        admin_request_count, updated_at
                    ) VALUES (?, NULL, 0, NULL, 0, ?)
                    """,
                    (invoice_id, now),
                )
                if requester == "customer":
                    updated = connection.execute(
                        """
                        UPDATE invoice_delivery_controls
                        SET customer_last_requested_at = ?,
                            customer_request_count = customer_request_count + 1,
                            updated_at = ?
                        WHERE invoice_id = ?
                          AND (customer_last_requested_at IS NULL OR customer_last_requested_at <= ?)
                        """,
                        (now, now, invoice_id, now - cooldown_seconds),
                    )
                else:
                    updated = connection.execute(
                        """
                        UPDATE invoice_delivery_controls
                        SET admin_last_requested_at = ?,
                            admin_request_count = admin_request_count + 1,
                            updated_at = ?
                        WHERE invoice_id = ?
                          AND (admin_last_requested_at IS NULL OR admin_last_requested_at <= ?)
                        """,
                        (now, now, invoice_id, now - cooldown_seconds),
                    )
                if updated.rowcount != 1:
                    raise BillingError(
                        429,
                        "INVOICE_RESEND_RATE_LIMITED",
                        "This invoice was resent recently. Please wait before requesting another copy.",
                    )
                queued = self.invoices.queue_resend(
                    connection,
                    invoice_id,
                    actor=actor,
                    now=now,
                )
                if not queued:
                    raise BillingError(
                        409,
                        "INVOICE_RESEND_NOT_QUEUED",
                        "The invoice email could not be queued",
                    )
                self._audit(
                    connection,
                    "invoice.email_resend_queued",
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    target_type="invoice",
                    target_id=invoice_id,
                    detail={
                        "requester": requester,
                        "number": str(row["external_number"]),
                        **(detail or {}),
                    },
                    now=now,
                )
                delivery = connection.execute(
                    """
                    SELECT status, attempt_count, sent_at, created_at
                    FROM transactional_email_outbox
                    WHERE user_id = ? AND template = 'invoice_delivery'
                      AND attachments_json LIKE ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (row["user_id"], f'%"invoice_id": "{invoice_id}"%'),
                ).fetchone()
                return {
                    "invoice_id": invoice_id,
                    "number": str(row["external_number"]),
                    "queued": True,
                    "delivery": (
                        self._invoice_delivery_public(delivery)
                        if delivery is not None
                        else {"status": "QUEUED"}
                    ),
                }
        finally:
            connection.close()

    def resend_invoice(self, user_id: str, invoice_id: str) -> dict[str, Any]:
        return self._resend_invoice(
            invoice_id,
            actor=user_id,
            actor_user_id=user_id,
            actor_role="customer",
            requester="customer",
            cooldown_seconds=900,
            user_id=user_id,
        )

    def admin_resend_invoice(
        self,
        invoice_id: str,
        *,
        actor: str,
        reason: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        if confirmed is not True:
            raise BillingError(
                400,
                "RESEND_CONFIRMATION_REQUIRED",
                "Confirm that the original invoice should be emailed again",
            )
        reason = str(reason or "").strip()
        if len(reason) < 8:
            raise BillingError(
                400,
                "RESEND_REASON_REQUIRED",
                "Record why the invoice is being resent",
            )
        return self._resend_invoice(
            invoice_id,
            actor=actor,
            actor_user_id=actor,
            actor_role="admin",
            requester="admin",
            cooldown_seconds=60,
            detail={"reason": reason[:300]},
        )

    @staticmethod
    def _invoice_delivery_public(row: Any | None) -> dict[str, Any]:
        if row is None:
            return {
                "status": "NOT_QUEUED",
                "attempt_count": 0,
                "created_at": None,
                "sent_at": None,
                "accepted_by_smtp": False,
                "delivery_confirmed": False,
            }
        status = str(row["status"] or "PENDING_CREDENTIALS")
        return {
            "status": status,
            "attempt_count": int(row["attempt_count"] or 0),
            "created_at": utc_iso(float(row["created_at"])) if row["created_at"] is not None else None,
            "sent_at": utc_iso(float(row["sent_at"])) if row["sent_at"] is not None else None,
            "accepted_by_smtp": status == "SENT",
            "delivery_confirmed": False,
            "last_error": row["last_error"] if "last_error" in row.keys() else None,
        }

    @staticmethod
    def _invoice_collection_public(row: Any | None) -> dict[str, Any]:
        if row is None:
            return {
                "status": "NOT_CONFIGURED",
                "provider_reference": None,
                "attempt_count": 0,
                "recorded_at": None,
                "last_error": None,
            }
        return {
            "status": str(row["status"] or "PENDING"),
            "provider_reference": row["provider_reference"],
            "attempt_count": int(row["attempt_count"] or 0),
            "amount": f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f}",
            "currency": str(row["currency"] or ""),
            "recorded_at": (
                utc_iso(float(row["recorded_at"]))
                if row["recorded_at"] is not None
                else None
            ),
            "last_error": row["last_error"],
        }

    def invoice_delivery_status(self, invoice_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM transactional_email_outbox
                WHERE template = 'invoice_delivery'
                  AND attachments_json LIKE ?
                ORDER BY created_at DESC
                """,
                (f'%"invoice_id": "{invoice_id}"%',),
            ).fetchall()
        finally:
            connection.close()
        latest = self._invoice_delivery_public(rows[0] if rows else None)
        latest["deliveries"] = [self._invoice_delivery_public(row) for row in rows]
        return latest

    def admin_download_invoice_pdf(
        self, invoice_id: str, *, actor: str
    ) -> tuple[bytes, str, str]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise BillingError(404, "INVOICE_NOT_FOUND", "Invoice not found")
        if row["pdf_status"] != "AVAILABLE":
            raise BillingError(
                409,
                "INVOICE_PDF_PREPARING",
                "The invoice PDF is being prepared.",
                details={"pdf_status": str(row["pdf_status"] or "PENDING")},
            )
        try:
            data, digest = self.invoices.download_pdf(invoice_id)
        except SmartBillError as error:
            status = 409 if error.code == "PDF_PENDING" else 503
            raise BillingError(status, error.code, str(error)) from error
        number = re.sub(
            r"[^A-Za-z0-9._-]+",
            "_",
            str(row["external_number"] or invoice_id),
        )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.invoice_pdf_downloaded",
                    actor_user_id=actor,
                    actor_role="admin",
                    target_type="invoice",
                    target_id=invoice_id,
                    detail={"number": str(row["external_number"] or "")},
                    now=now,
                )
        finally:
            connection.close()
        return data, number + ".pdf", digest

    def reconcile_due(self) -> dict[str, int]:
        now = self._now()
        interval = max(10.0, float(self.payments_config.get("reconcile_interval_seconds", 60)))
        if now - self._last_due_reconcile < interval:
            return {"orders_checked": 0, "orders_completed": 0, "invoices_issued": 0}
        self._last_due_reconcile = now
        try:
            self.promotions.expire_due(now=now)
        except Exception:
            pass
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT id FROM payment_orders
                WHERE status IN ('CREATING', 'PENDING')
                  AND updated_at <= ?
                ORDER BY updated_at ASC LIMIT 50
                """,
                (now - 5,),
            ).fetchall()
        finally:
            connection.close()
        result = {"orders_checked": len(rows), "orders_completed": 0, "invoices_issued": 0}
        for row in rows:
            try:
                public = self.reconcile_order(str(row["id"]), actor="reconciler")
                if public["status"] == "COMPLETED":
                    result["orders_completed"] += 1
            except Exception:
                continue
        try:
            invoice_result = self.invoices.process_due(limit=20)
            result["invoices_issued"] = invoice_result["issued"]
        except Exception:
            pass
        self._reconcile_refunds()
        try:
            disputes = self._revolut_client().list_disputes(limit=100)
            for dispute in disputes:
                if str(dispute.get("state") or "") in {"needs_response", "under_review", "won", "lost"}:
                    self._reconcile_dispute(dispute, actor="reconciler")
        except Exception:
            pass
        return result

    def refund_payment_order(
        self,
        order_id: str,
        *,
        amount_minor: int,
        reason: str,
        idempotency_key: str,
        actor: str,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9._:-]{8,180}", idempotency_key or ""):
            raise BillingError(400, "IDEMPOTENCY_KEY_REQUIRED", "A bounded refund idempotency key is required")
        reason = str(reason or "").strip()
        if len(reason) < 8 or len(reason) > 500:
            raise BillingError(400, "REFUND_REASON_REQUIRED", "Enter a detailed refund reason")
        connection = self.database.connect()
        try:
            order = connection.execute("SELECT * FROM payment_orders WHERE id = ?", (order_id,)).fetchone()
            if order is None:
                raise BillingError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found")
            existing = connection.execute(
                "SELECT * FROM payment_refunds WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing is not None:
                if str(existing["payment_order_id"]) != order_id:
                    raise BillingError(409, "REFUND_IDEMPOTENCY_CONFLICT", "Refund idempotency key belongs to another order")
                if existing["provider_refund_id"] or existing["status"] in {"PENDING", "COMPLETED"}:
                    return self._refund_public(existing)
            if order["status"] not in {"COMPLETED", "PARTIALLY_REFUNDED"}:
                raise BillingError(409, "PAYMENT_NOT_REFUNDABLE", "Only a completed payment can be refunded")
            if int(amount_minor) <= 0 or int(amount_minor) > int(order["checkout_total_minor"]):
                raise BillingError(400, "INVALID_REFUND_AMOUNT", "Refund amount is outside the payment total")
            now = self._now()
            refund_id = str(existing["id"]) if existing is not None else f"ref-{uuid.uuid4()}"
            if existing is None:
                with self.database.transaction(connection):
                    committed = connection.execute(
                        """
                        SELECT COALESCE(SUM(amount_minor), 0)
                        FROM payment_refunds
                        WHERE payment_order_id = ? AND status <> 'FAILED'
                        """,
                        (order_id,),
                    ).fetchone()[0]
                    if int(committed) + int(amount_minor) > int(order["checkout_total_minor"]):
                        raise BillingError(
                            409,
                            "REFUND_EXCEEDS_PAYMENT",
                            "The requested refund would exceed the original payment total",
                        )
                    connection.execute(
                        """
                        INSERT INTO payment_refunds(
                            id, payment_order_id, amount_minor, currency, status,
                            idempotency_key, reason, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'REQUESTED', ?, ?, ?, ?)
                        """,
                        (refund_id, order_id, int(amount_minor), order["checkout_currency"], idempotency_key, reason, now, now),
                    )
                    self._order_event(
                        connection, order_id, "refund.requested", actor,
                        detail={"refund_id": refund_id, "amount_minor": int(amount_minor)}, now=now,
                    )
                    self._audit(
                        connection, "admin.refund_requested", actor_user_id=actor,
                        actor_role="admin", target_type="payment_order", target_id=order_id,
                        detail={"refund_id": refund_id, "amount_minor": int(amount_minor)}, now=now,
                    )
        finally:
            connection.close()
        try:
            response = self._revolut_client().refund_order(
                str(order["provider_order_id"]),
                amount_minor=int(amount_minor),
                currency=str(order["checkout_currency"]),
                idempotency_key=idempotency_key,
                description=reason,
            )
        except RevolutError as error:
            raise BillingError(503, "REFUND_PROVIDER_UNAVAILABLE", "Revolut refund status is uncertain; retry with the same idempotency key") from error
        provider_id = str(response.get("id") or response.get("order_id") or "").strip()
        if not provider_id:
            raise BillingError(502, "REFUND_PROVIDER_INVALID_RESPONSE", "Revolut returned an incomplete refund response")
        self._verify_provider_refund(
            order,
            response,
            provider_refund_id=provider_id,
            amount_minor=int(amount_minor),
            currency=str(order["checkout_currency"]),
        )
        state = str(response.get("state") or response.get("status") or "pending").upper()
        status = "COMPLETED" if state in {"COMPLETED", "SUCCEEDED", "SUCCESS"} else "FAILED" if state == "FAILED" else "PENDING"
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE payment_refunds SET provider_refund_id = ?, status = ?, updated_at = ? WHERE id = ?",
                    (provider_id, status, now, refund_id),
                )
                self._order_event(
                    connection, order_id, "refund.provider_created", actor,
                    provider_order_id=provider_id, detail={"status": status, "refund_id": refund_id}, now=now,
                )
        finally:
            connection.close()
        if status == "COMPLETED":
            return self.reconcile_order(order_id, actor=actor)
        connection = self.database.connect()
        try:
            return self._refund_public(
                connection.execute(
                    "SELECT * FROM payment_refunds WHERE id = ?", (refund_id,)
                ).fetchone()
            )
        finally:
            connection.close()

    @staticmethod
    def _verify_provider_refund(
        order: Any,
        refund_order: dict[str, Any],
        *,
        provider_refund_id: str,
        amount_minor: int,
        currency: str,
    ) -> None:
        if refund_order.get("id") and str(refund_order["id"]) != provider_refund_id:
            raise BillingError(409, "REFUND_IDENTITY_MISMATCH", "Revolut refund identity does not match")
        if refund_order.get("type") and str(refund_order["type"]).lower() != "refund":
            raise BillingError(409, "REFUND_IDENTITY_MISMATCH", "Revolut returned a non-refund order")
        related = str(refund_order.get("related_order_id") or "").strip()
        if related and related != str(order["provider_order_id"]):
            raise BillingError(409, "REFUND_ORDER_MISMATCH", "Revolut refund belongs to another payment order")
        if refund_order.get("amount") is not None and int(refund_order["amount"]) != int(amount_minor):
            raise BillingError(409, "REFUND_AMOUNT_MISMATCH", "Revolut refund amount does not match the request")
        if refund_order.get("currency") and str(refund_order["currency"]).upper() != currency:
            raise BillingError(409, "REFUND_CURRENCY_MISMATCH", "Revolut refund currency does not match the payment")

    @staticmethod
    def _refund_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "payment_order_id": row["payment_order_id"],
            "provider_refund_id": row["provider_refund_id"],
            "amount": f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f}",
            "currency": row["currency"],
            "status": row["status"],
            "reason": row["reason"],
            "created_at": utc_iso(float(row["created_at"])),
            "updated_at": utc_iso(float(row["updated_at"])),
        }

    def _reconcile_refunds(self) -> None:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM payment_refunds WHERE status IN ('REQUESTED', 'PENDING') "
                "AND provider_refund_id IS NOT NULL LIMIT 50"
            ).fetchall()
        finally:
            connection.close()
        for row in rows:
            try:
                connection = self.database.connect()
                try:
                    original_order = connection.execute(
                        "SELECT * FROM payment_orders WHERE id = ?", (row["payment_order_id"],)
                    ).fetchone()
                finally:
                    connection.close()
                if original_order is None:
                    continue
                observed = self._revolut_client().get_order(str(row["provider_refund_id"]))
                self._verify_provider_refund(
                    original_order,
                    observed,
                    provider_refund_id=str(row["provider_refund_id"]),
                    amount_minor=int(row["amount_minor"]),
                    currency=str(row["currency"]),
                )
            except (RevolutError, BillingError):
                continue
            state = str(observed.get("state") or "").upper()
            status = "COMPLETED" if state in {"COMPLETED", "SUCCEEDED", "SUCCESS"} else "FAILED" if state in {"FAILED", "CANCELLED"} else "PENDING"
            now = self._now()
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        "UPDATE payment_refunds SET status = ?, updated_at = ? WHERE id = ?",
                        (status, now, row["id"]),
                    )
            finally:
                connection.close()
            if status == "COMPLETED" and original_order is not None:
                try:
                    self._reconcile_provider_refunds(original_order, actor="refund_reconciler")
                except Exception:
                    pass

    def _reconcile_dispute(self, dispute: dict[str, Any], *, actor: str) -> None:
        dispute_id = str(dispute.get("id") or "").strip()
        payment = dispute.get("payment") if isinstance(dispute.get("payment"), dict) else {}
        provider_order_id = str(payment.get("order_id") or dispute.get("order_id") or "").strip()
        if not dispute_id or not provider_order_id:
            return
        connection = self.database.connect()
        try:
            order = connection.execute(
                "SELECT * FROM payment_orders WHERE provider_order_id = ?", (provider_order_id,)
            ).fetchone()
            if order is None:
                return
            amount_minor = int(dispute.get("amount") or 0)
            currency = str(dispute.get("currency") or order["checkout_currency"]).upper()
            if currency != str(order["checkout_currency"]) or amount_minor <= 0:
                raise BillingError(409, "DISPUTE_AMOUNT_MISMATCH", "Dispute amount or currency does not match the payment")
            state = str(dispute.get("state") or "under_review").lower()
            reason = str(dispute.get("reason_description") or dispute.get("reason_code") or "")[:300]
            now = self._now()
            existing = connection.execute("SELECT * FROM payment_disputes WHERE provider_dispute_id = ?", (dispute_id,)).fetchone()
            with self.database.transaction(connection):
                if existing is None:
                    connection.execute(
                        """
                        INSERT INTO payment_disputes(
                            id, payment_order_id, provider_dispute_id, amount_minor,
                            currency, status, reason, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (f"dsp-{uuid.uuid4()}", order["id"], dispute_id, amount_minor, currency, state, reason, now, now),
                    )
                else:
                    connection.execute(
                        "UPDATE payment_disputes SET status = ?, reason = ?, updated_at = ? WHERE provider_dispute_id = ?",
                        (state, reason, now, dispute_id),
                    )
                if state == "lost":
                    target_units = int(
                        (Decimal(int(order["credit_amount_units"])) * Decimal(amount_minor) / Decimal(int(order["checkout_total_minor"])))
                        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    )
                    self.ledger.append(
                        connection,
                        user_id=str(order["user_id"]),
                        entry_type="CHARGEBACK",
                        amount_units=-target_units,
                        idempotency_key=f"chargeback:{dispute_id}",
                        description=f"Revolut dispute lost for {order['merchant_reference']}",
                        reference_type="payment_dispute",
                        reference_id=dispute_id,
                        metadata={"payment_order_id": order["id"], "amount_minor": amount_minor, "currency": currency},
                        created_by=actor,
                        allow_negative=True,
                        now=now,
                    )
                    connection.execute(
                        "UPDATE payment_orders SET status = 'CHARGEBACK', updated_at = ? WHERE id = ?",
                        (now, order["id"]),
                    )
                    self._queue_billing_email(
                        connection,
                        user_id=str(order["user_id"]),
                        identity="billing",
                        kind="CHARGEBACK_RESOLVED",
                        deduplication_key=f"chargeback_resolved:{dispute_id}:lost",
                        payload={
                            "order_id": str(order["id"]),
                            "dispute_id": dispute_id,
                            "amount": f"{Decimal(amount_minor) / Decimal(100):.2f}",
                            "currency": currency,
                        },
                        now=now,
                    )
                elif state in {"won", "needs_response", "under_review"}:
                    connection.execute(
                        "UPDATE payment_orders SET status = 'DISPUTED', updated_at = ? WHERE id = ? AND status = 'COMPLETED'",
                        (now, order["id"]),
                    )
                    if state == "won":
                        chargeback = connection.execute(
                            "SELECT * FROM real_credit_ledger WHERE idempotency_key = ?",
                            (f"chargeback:{dispute_id}",),
                        ).fetchone()
                        if chargeback is not None and int(chargeback["amount_units"]) < 0:
                            self.ledger.append(
                                connection,
                                user_id=str(order["user_id"]),
                                entry_type="REVERSAL",
                                amount_units=-int(chargeback["amount_units"]),
                                idempotency_key=f"dispute-won:{dispute_id}",
                                description=f"Revolut dispute won for {order['merchant_reference']}",
                                reference_type="payment_dispute",
                                reference_id=dispute_id,
                                metadata={"payment_order_id": order["id"]},
                                created_by=actor,
                                now=now,
                            )
                        connection.execute(
                            "UPDATE payment_orders SET status = 'COMPLETED', updated_at = ? "
                            "WHERE id = ? AND status IN ('DISPUTED', 'CHARGEBACK')",
                            (now, order["id"]),
                        )
                    if existing is None and state in {"needs_response", "under_review"}:
                        self._queue_billing_email(
                            connection,
                            user_id=str(order["user_id"]),
                            identity="billing",
                            kind="CHARGEBACK_OPENED",
                            deduplication_key=f"chargeback_opened:{dispute_id}",
                            payload={
                                "order_id": str(order["id"]),
                                "dispute_id": dispute_id,
                                "amount": f"{Decimal(amount_minor) / Decimal(100):.2f}",
                                "currency": currency,
                            },
                            now=now,
                        )
                    if state == "won":
                        self._queue_billing_email(
                            connection,
                            user_id=str(order["user_id"]),
                            identity="billing",
                            kind="CHARGEBACK_RESOLVED",
                            deduplication_key=f"chargeback_resolved:{dispute_id}:won",
                            payload={
                                "order_id": str(order["id"]),
                                "dispute_id": dispute_id,
                                "amount": f"{Decimal(amount_minor) / Decimal(100):.2f}",
                                "currency": currency,
                            },
                            now=now,
                        )
        finally:
            connection.close()

    def retry_invoice(self, invoice_id: str, *, actor: str) -> dict[str, Any]:
        if not self.invoices.issuance_ready():
            raise BillingError(409, "INVOICING_GATED", "Automatic invoicing is disabled by the fiscal review gate")
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)).fetchone()
            if row is None:
                raise BillingError(404, "INVOICE_NOT_FOUND", "Invoice not found")
            if row["status"] == "AMBIGUOUS":
                raise BillingError(409, "INVOICE_AMBIGUOUS", "Reconcile the provider record manually before any new submission")
            if row["status"] not in {"FAILED", "PENDING_FISCAL_REVIEW"}:
                raise BillingError(409, "INVOICE_NOT_RETRYABLE", "Invoice is not in a retryable state")
            now = self._now()
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE invoice_records SET status = 'QUEUED', next_attempt_at = ?, locked_until = NULL, updated_at = ? WHERE id = ?",
                    (now, now, invoice_id),
                )
                self.invoices._event(connection, invoice_id, "invoice.manual_retry", actor, {}, now)
            return self._invoice_admin_public(connection.execute("SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)).fetchone())
        finally:
            connection.close()

    def resolve_ambiguous_invoice(
        self,
        invoice_id: str,
        *,
        external_number: str,
        evidence: str,
        actor: str,
    ) -> dict[str, Any]:
        if not self.invoices.issuance_ready():
            raise BillingError(409, "INVOICING_GATED", "Automatic invoicing is disabled by the fiscal review gate")
        try:
            result = self.invoices.resolve_ambiguous(
                invoice_id,
                external_number=external_number,
                evidence=evidence,
                actor=actor,
            )
        except SmartBillError as error:
            status = 404 if error.code == "INVOICE_NOT_FOUND" else 409 if error.code in {
                "INVOICE_NOT_AMBIGUOUS",
                "SMARTBILL_TOTAL_MISMATCH",
                "INVOICE_NUMBER_CONFLICT",
                "INVOICING_GATED",
            } else 503
            raise BillingError(status, error.code, str(error)) from error
        return self._invoice_admin_public(result)

    def update_invoice_efactura_status(
        self,
        invoice_id: str,
        payload: Any,
        *,
        actor: str,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("confirm") is not True:
            raise BillingError(
                400,
                "EFACTURA_CONFIRMATION_REQUIRED",
                "Explicit confirmation is required when recording e-Factura status",
            )
        status = str(payload.get("status") or "").strip().upper()
        allowed = {
            "REVIEW_REQUIRED",
            "NOT_REQUIRED",
            "MANUAL_SUBMISSION_REQUIRED",
            "SUBMITTED",
            "ACCEPTED",
            "REJECTED",
        }
        if status not in allowed:
            raise BillingError(
                400,
                "INVALID_EFACTURA_STATUS",
                "Select a valid manually verified e-Factura status",
            )
        note = str(payload.get("note") or "").strip()
        evidence_ref = str(payload.get("evidence_ref") or "").strip()
        if len(note) < 8 or len(note) > 500:
            raise BillingError(
                400,
                "EFACTURA_NOTE_REQUIRED",
                "Record the accountant or operator explanation for this status",
            )
        minimum_evidence = 12 if status == "ACCEPTED" else 8
        if len(evidence_ref) < minimum_evidence or len(evidence_ref) > 500:
            raise BillingError(
                400,
                "EFACTURA_EVIDENCE_REQUIRED",
                "Record the SmartBill/SPV reference or approval evidence; never claim submission without it",
            )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
                ).fetchone()
                if row is None:
                    raise BillingError(404, "INVOICE_NOT_FOUND", "Invoice not found")
                connection.execute(
                    """
                    UPDATE invoice_records
                    SET efactura_status = ?, efactura_note = ?,
                        efactura_evidence_ref = ?, efactura_updated_by = ?,
                        efactura_updated_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, note, evidence_ref, actor, now, now, invoice_id),
                )
                self.invoices._event(
                    connection,
                    invoice_id,
                    "invoice.efactura_status_recorded",
                    actor,
                    {
                        "status": status,
                        "evidence_ref": evidence_ref,
                        "note": note,
                    },
                    now,
                )
                self._audit(
                    connection,
                    "admin.invoice_efactura_status_updated",
                    actor_user_id=actor,
                    actor_role="admin",
                    target_type="invoice",
                    target_id=invoice_id,
                    detail={"status": status, "evidence_ref": evidence_ref},
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
                ).fetchone()
                return self._invoice_admin_public(updated)
        finally:
            connection.close()

    def manual_adjust_real_credit(
        self,
        user_id: str,
        *,
        amount_usd: Any,
        entry_type: str,
        reason: str,
        actor: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if entry_type not in {"ADMIN_ADJUSTMENT", "CORRECTION"}:
            raise BillingError(400, "INVALID_ADJUSTMENT_TYPE", "Unsupported financial adjustment type")
        try:
            parsed_amount = as_decimal(amount_usd, label="adjustment")
            units = usd_to_units(parsed_amount, label="adjustment")
        except MoneyError as error:
            raise BillingError(400, "INVALID_ADJUSTMENT_AMOUNT", str(error)) from error
        if len(str(reason or "").strip()) < 8:
            raise BillingError(400, "ADJUSTMENT_REASON_REQUIRED", "Enter a detailed adjustment reason")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                entry, created = self.ledger.append(
                    connection,
                    user_id=user_id,
                    entry_type=entry_type,
                    amount_units=units,
                    idempotency_key=idempotency_key,
                    description=f"{entry_type.replace('_', ' ').title()}: {reason.strip()}",
                    reference_type="admin_adjustment",
                    reference_id=idempotency_key,
                    created_by=actor,
                    allow_negative=units < 0,
                    now=now,
                )
                self._audit(
                    connection, "admin.real_credit_adjustment", actor_user_id=actor,
                    actor_role="admin", target_type="customer_wallet", target_id=user_id,
                    detail={"entry_id": entry.id, "entry_type": entry_type, "amount_units": units, "created": created}, now=now,
                )
                balance = self.ledger.balance_usd(connection, user_id)
            return {"entry_id": entry.id, "created": created, "balance_usd": balance}
        finally:
            connection.close()

    @staticmethod
    def _invoice_admin_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "payment_order_id": row["payment_order_id"],
            "user_id": row["user_id"],
            "provider": row["provider"],
            "company_key": row["company_key"],
            "series": row["series"],
            "status": row["status"],
            "number": row["external_number"],
            "currency": row["currency"],
            "subtotal": f"{Decimal(int(row['subtotal_minor'])) / Decimal(100):.2f}",
            "tax": f"{Decimal(int(row['tax_minor'])) / Decimal(100):.2f}",
            "total": f"{Decimal(int(row['total_minor'])) / Decimal(100):.2f}",
            "tax_treatment": InvoiceProcessor.customer_tax_treatment_label(
                str(row["tax_treatment"] or ""),
                currency=str(row["currency"]),
                tax_minor=int(row["tax_minor"]),
                tax_rate_basis_points=int(row["tax_rate_basis_points"]),
            ),
            "tax_treatment_code": row["tax_treatment"],
            "pdf_status": row["pdf_status"] if "pdf_status" in row.keys() else "PENDING",
            "pdf_attempt_count": int(row["pdf_attempt_count"] or 0) if "pdf_attempt_count" in row.keys() else 0,
            "pdf_last_error": row["pdf_last_error"] if "pdf_last_error" in row.keys() else None,
            "pdf_fetched_at": (
                utc_iso(float(row["pdf_fetched_at"]))
                if "pdf_fetched_at" in row.keys() and row["pdf_fetched_at"] is not None
                else None
            ),
            "pdf_sha256": row["pdf_sha256"] if "pdf_sha256" in row.keys() else None,
            "attempt_count": int(row["attempt_count"]),
            "last_error": row["last_error"],
            "resolution_evidence": row["resolution_evidence"] if "resolution_evidence" in row.keys() else None,
            "resolved_by": row["resolved_by"] if "resolved_by" in row.keys() else None,
            "resolved_at": (
                utc_iso(float(row["resolved_at"]))
                if "resolved_at" in row.keys() and row["resolved_at"] is not None
                else None
            ),
            "efactura_status": (
                str(row["efactura_status"])
                if "efactura_status" in row.keys() and row["efactura_status"]
                else "REVIEW_REQUIRED"
            ),
            "efactura_note": (
                row["efactura_note"]
                if "efactura_note" in row.keys()
                else ""
            ),
            "efactura_evidence_ref": (
                row["efactura_evidence_ref"]
                if "efactura_evidence_ref" in row.keys()
                else ""
            ),
            "efactura_updated_by": (
                row["efactura_updated_by"]
                if "efactura_updated_by" in row.keys()
                else None
            ),
            "efactura_updated_at": (
                utc_iso(float(row["efactura_updated_at"]))
                if "efactura_updated_at" in row.keys()
                and row["efactura_updated_at"] is not None
                else None
            ),
            "issued_at": utc_iso(float(row["issued_at"])) if row["issued_at"] is not None else None,
            "created_at": utc_iso(float(row["created_at"])),
        }

    def admin_financial_overview(self, *, gpu_inventory: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            collected_rows = connection.execute(
                "SELECT checkout_currency, count(*) AS count, COALESCE(SUM(checkout_total_minor), 0) AS total_minor "
                "FROM payment_orders WHERE status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED', 'DISPUTED', 'CHARGEBACK') "
                "GROUP BY checkout_currency"
            ).fetchall()
            status_rows = connection.execute(
                "SELECT status, count(*) AS count, COALESCE(SUM(checkout_total_minor), 0) AS amount_minor "
                "FROM payment_orders GROUP BY status ORDER BY status"
            ).fetchall()
            ledger_totals = connection.execute(
                """
                SELECT entry_type, COALESCE(SUM(amount_units), 0) AS signed_units,
                       COALESCE(SUM(CASE WHEN amount_units < 0 THEN -amount_units ELSE 0 END), 0) AS debit_units
                FROM real_credit_ledger GROUP BY entry_type ORDER BY entry_type
                """
            ).fetchall()
            outstanding_row = connection.execute(
                """
                SELECT u.id, u.email, u.display_name, u.status,
                       COALESCE(SUM(l.amount_units), 0) AS balance_units
                FROM users u LEFT JOIN real_credit_ledger l ON l.user_id = u.id
                WHERE u.role = 'customer'
                GROUP BY u.id ORDER BY balance_units DESC, u.email ASC LIMIT 500
                """
            ).fetchall()
            orders = connection.execute(
                """
                SELECT o.*, u.email AS customer_email, u.display_name AS customer_name
                FROM payment_orders o JOIN users u ON u.id = o.user_id
                ORDER BY o.created_at DESC LIMIT 300
                """
            ).fetchall()
            refunds = connection.execute(
                "SELECT r.*, o.merchant_reference FROM payment_refunds r "
                "JOIN payment_orders o ON o.id = r.payment_order_id ORDER BY r.created_at DESC LIMIT 300"
            ).fetchall()
            disputes = connection.execute(
                "SELECT d.*, o.merchant_reference FROM payment_disputes d "
                "JOIN payment_orders o ON o.id = d.payment_order_id ORDER BY d.created_at DESC LIMIT 300"
            ).fetchall()
            invoices = connection.execute(
                "SELECT i.*, u.email AS customer_email FROM invoice_records i "
                "JOIN users u ON u.id = i.user_id ORDER BY i.created_at DESC LIMIT 300"
            ).fetchall()
            invoice_delivery_rows = connection.execute(
                "SELECT * FROM transactional_email_outbox "
                "WHERE template = 'invoice_delivery' ORDER BY created_at DESC LIMIT 1000"
            ).fetchall()
            invoice_deliveries: dict[str, list[Any]] = {}
            for delivery_row in invoice_delivery_rows:
                try:
                    attachment_items = json.loads(
                        delivery_row["attachments_json"] or "[]"
                    )
                except (TypeError, json.JSONDecodeError):
                    attachment_items = []
                for attachment_item in attachment_items:
                    if isinstance(attachment_item, dict) and attachment_item.get("kind") == "invoice_pdf":
                        invoice_deliveries.setdefault(
                            str(attachment_item.get("invoice_id") or ""), []
                        ).append(delivery_row)
            collection_rows = connection.execute(
                "SELECT * FROM invoice_collections ORDER BY created_at DESC"
            ).fetchall()
            collections_by_invoice = {
                str(row["invoice_id"]): row for row in collection_rows
            }
            adjustments = connection.execute(
                "SELECT l.*, u.email AS customer_email FROM real_credit_ledger l JOIN users u ON u.id = l.user_id "
                "WHERE l.entry_type IN ('PROMOTIONAL_CREDIT', 'ADMIN_ADJUSTMENT', 'CORRECTION', 'REVERSAL') "
                "ORDER BY l.created_at DESC LIMIT 300"
            ).fetchall()
            rate_rows = connection.execute(
                "SELECT * FROM bnr_exchange_rates ORDER BY publication_date DESC, retrieved_at DESC LIMIT 100"
            ).fetchall()
            revenue_rows = connection.execute(
                """
                SELECT d.id AS deployment_id, d.host_id, d.gpu_uuids_json, d.gpu_count,
                       l.entry_type, COALESCE(SUM(-l.amount_units), 0) AS revenue_units
                FROM real_credit_ledger l
                JOIN usage_snapshots u ON u.usage_interval_id = l.reference_id
                JOIN deployments d ON d.id = u.deployment_id
                WHERE l.reference_type = 'usage_snapshot'
                  AND l.entry_type IN ('GPU_USAGE', 'STORAGE_USAGE')
                GROUP BY d.id, l.entry_type
                """
            ).fetchall()
            completed_missing_credit = connection.execute(
                """
                SELECT o.id, o.merchant_reference FROM payment_orders o
                LEFT JOIN real_credit_ledger l ON l.idempotency_key = 'payment:' || o.id
                WHERE o.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED')
                  AND l.id IS NULL
                """
            ).fetchall()
            completed_missing_invoice = connection.execute(
                """
                SELECT o.id, o.merchant_reference FROM payment_orders o
                LEFT JOIN invoice_records i ON i.payment_order_id = o.id
                WHERE o.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED')
                  AND i.id IS NULL
                """
            ).fetchall()
            negative_wallets = connection.execute(
                """
                SELECT user_id, SUM(amount_units) AS balance_units
                FROM real_credit_ledger GROUP BY user_id HAVING SUM(amount_units) < 0
                """
            ).fetchall()
            pending_webhooks = connection.execute(
                "SELECT * FROM payment_webhook_events WHERE outcome IN ('RECEIVED', 'RETRY_PENDING') ORDER BY received_at DESC LIMIT 100"
            ).fetchall()
            recent_webhooks = connection.execute(
                "SELECT * FROM payment_webhook_events ORDER BY received_at DESC LIMIT 300"
            ).fetchall()
            payment_event_rows = connection.execute(
                """
                SELECT e.*, o.merchant_reference
                FROM payment_order_events e
                JOIN payment_orders o ON o.id = e.order_id
                ORDER BY e.created_at DESC, e.id DESC LIMIT 500
                """
            ).fetchall()
        finally:
            connection.close()

        totals = {str(row["entry_type"]): row for row in ledger_totals}
        outstanding_units = sum(int(row["balance_units"]) for row in outstanding_row)
        rig_revenue: dict[str, dict[str, int]] = {}
        gpu_revenue: dict[str, int] = {}
        for row in revenue_rows:
            host = str(row["host_id"])
            bucket = rig_revenue.setdefault(host, {"gpu_units": 0, "storage_units": 0})
            if row["entry_type"] == "GPU_USAGE":
                units = int(row["revenue_units"])
                bucket["gpu_units"] += units
                try:
                    uuids = json.loads(row["gpu_uuids_json"] or "[]")
                except Exception:
                    uuids = []
                if isinstance(uuids, list) and uuids:
                    share = units // len(uuids)
                    remainder = units - share * len(uuids)
                    for index, gpu_uuid in enumerate(uuids):
                        gpu_revenue[str(gpu_uuid)] = gpu_revenue.get(str(gpu_uuid), 0) + share + (remainder if index == 0 else 0)
            else:
                bucket["storage_units"] += int(row["revenue_units"])

        inventory_by_uuid = {str(item.get("uuid") or item.get("gpu_uuid")): item for item in (gpu_inventory or [])}
        gpu_rows = []
        for gpu_uuid, revenue_units in sorted(gpu_revenue.items()):
            item = inventory_by_uuid.get(gpu_uuid, {})
            gpu_rows.append({
                "gpu_uuid": gpu_uuid,
                "host_id": item.get("host_id") or item.get("host_name"),
                "model": item.get("model"),
                "state": item.get("state"),
                "gpu_rental_revenue_usd": float(units_to_decimal(revenue_units)),
            })
        for gpu_uuid, item in inventory_by_uuid.items():
            if gpu_uuid not in gpu_revenue:
                gpu_rows.append({
                    "gpu_uuid": gpu_uuid,
                    "host_id": item.get("host_id") or item.get("host_name"),
                    "model": item.get("model"),
                    "state": item.get("state"),
                    "gpu_rental_revenue_usd": 0.0,
                })

        issues: list[str] = []
        if completed_missing_credit:
            issues.append(f"{len(completed_missing_credit)} completed payment orders lack a purchase ledger entry")
        if completed_missing_invoice:
            issues.append(f"{len(completed_missing_invoice)} completed payment orders lack an invoice record")
        if pending_webhooks:
            issues.append(f"{len(pending_webhooks)} webhook events await processing")
        if negative_wallets:
            issues.append(f"{len(negative_wallets)} customer wallets have a negative real balance")

        latest_rate = rate_rows[0] if rate_rows else None
        latest_webhook = recent_webhooks[0] if recent_webhooks else None
        payment_secret_ok = self._secret_file_available(self.payments_config.get("secret_key_file"))
        webhook_secret_ok = self._secret_file_available(self.payments_config.get("webhook_secret_file"))
        invoice_secret_ok = self._secret_file_available(self.invoicing_config.get("username_file")) and self._secret_file_available(self.invoicing_config.get("token_file"))

        customer_balances: list[dict[str, Any]] = []
        balance_connection = self.database.connect()
        try:
            balance_now = self._now()
            for row in outstanding_row:
                paid_units = int(row["balance_units"])
                promotional_units = self.promotions.active_balance_units(
                    balance_connection,
                    str(row["id"]),
                    now=balance_now,
                )
                customer_balances.append(
                    {
                        "user_id": row["id"],
                        "email": row["email"],
                        "display_name": row["display_name"],
                        "status": row["status"],
                        "balance_usd": float(units_to_decimal(paid_units)),
                        "balance_exact": units_to_display(paid_units),
                        "promotional_balance_usd": float(
                            units_to_decimal(promotional_units)
                        ),
                        "promotional_balance_exact": units_to_display(
                            promotional_units
                        ),
                        "spendable_balance_usd": float(
                            units_to_decimal(paid_units + promotional_units)
                        ),
                    }
                )
        finally:
            balance_connection.close()

        return {
            "generated_at": utc_iso(self._now()),
            "revenue": {
                "funds_collected_by_currency": {
                    str(row["checkout_currency"]): {
                        "orders": int(row["count"]),
                        "amount": f"{Decimal(int(row['total_minor'])) / Decimal(100):.2f}",
                        "amount_minor": int(row["total_minor"]),
                    }
                    for row in collected_rows
                },
                "outstanding_customer_credits_usd": float(units_to_decimal(outstanding_units)),
                "outstanding_customer_credits_exact": units_to_display(outstanding_units),
                "gpu_consumed_usd": float(units_to_decimal(int(totals["GPU_USAGE"]["debit_units"]))) if "GPU_USAGE" in totals else 0.0,
                "storage_consumed_usd": float(units_to_decimal(int(totals["STORAGE_USAGE"]["debit_units"]))) if "STORAGE_USAGE" in totals else 0.0,
                "refunds_usd": float(units_to_decimal(int(totals["REFUND"]["debit_units"]))) if "REFUND" in totals else 0.0,
                "chargebacks_usd": float(units_to_decimal(int(totals["CHARGEBACK"]["debit_units"]))) if "CHARGEBACK" in totals else 0.0,
                "payment_processing_fees": {
                    "available": False,
                    "reason": "Revolut fee statements are not yet ingested into the authoritative ledger",
                },
            },
            "payment_statuses": [dict(row) for row in status_rows],
            "orders": [self._admin_order_public(row) for row in orders],
            "pending_payments": [self._admin_order_public(row) for row in orders if row["status"] in {"CREATING", "PENDING"}],
            "failed_payments": [self._admin_order_public(row) for row in orders if row["status"] in {"FAILED", "CANCELLED", "EXPIRED"}],
            "refunds": [self._refund_public(row) | {"merchant_reference": row["merchant_reference"]} for row in refunds],
            "disputes": [self._dispute_public(row) for row in disputes],
            "invoices": [
                self._invoice_admin_public(row)
                | {
                    "customer_email": row["customer_email"],
                    "email_delivery": self._invoice_delivery_public(
                        invoice_deliveries.get(str(row["id"]), [None])[0]
                    ),
                    "email_delivery_count": len(
                        invoice_deliveries.get(str(row["id"]), [])
                    ),
                    "collection": (
                        self._invoice_collection_public(
                            collections_by_invoice.get(str(row["id"]))
                        )
                    ),
                }
                for row in invoices
            ],
            "customer_balances": customer_balances,
            "adjustments": [self.ledger.public_entry(self.ledger._row(row), iso=utc_iso) | {"customer_email": row["customer_email"]} for row in adjustments],
            "webhooks": [self._webhook_admin_public(row) for row in recent_webhooks],
            "payment_events": [self._payment_event_public(row) for row in payment_event_rows],
            "revenue_by_rig": {
                host: {
                    "gpu_rental_revenue_usd": float(units_to_decimal(values["gpu_units"])),
                    "storage_revenue_usd": float(units_to_decimal(values["storage_units"])),
                }
                for host, values in sorted(rig_revenue.items())
            },
            "revenue_by_gpu": gpu_rows,
            "exchange_rates": [
                {
                    "publication_date": row["publication_date"],
                    "currency": row["currency"],
                    "rate": row["rate_ron_per_usd"],
                    "source_url": row["source_url"],
                    "retrieved_at": utc_iso(float(row["retrieved_at"])),
                    "sha256": row["response_sha256"],
                }
                for row in rate_rows
            ],
            "reconciliation": {
                "ok": not issues,
                "issues": issues,
                "completed_orders_missing_credit": [dict(row) for row in completed_missing_credit],
                "completed_orders_missing_invoice": [dict(row) for row in completed_missing_invoice],
                "pending_webhooks": [dict(row) for row in pending_webhooks],
                "negative_wallets": [dict(row) for row in negative_wallets],
            },
            "integration_health": {
                "payments_enabled": bool(self.payments_config.get("enabled")),
                "checkout_enabled": bool(self.payments_config.get("checkout_enabled")),
                "checkout_scope": "all_approved_accounts",
                "revolut_api_version": self.payments_config.get("api_version"),
                "revolut_secret_configured": payment_secret_ok,
                "revolut_webhook_secret_configured": webhook_secret_ok,
                "revolut_webhook_path": self.payments_config.get("webhook_path"),
                "revolut_webhook_url": self.payments_config.get("webhook_url"),
                "payment_return_url": self.payments_config.get("return_url"),
                "payment_cancel_url": self.payments_config.get("cancel_url"),
                "last_webhook": dict(latest_webhook) if latest_webhook is not None else None,
                "invoicing_enabled": bool(self.invoicing_config.get("enabled")),
                "smartbill_secret_configured": invoice_secret_ok,
                "invoice_series": self.invoicing_config.get("series"),
                "bnr_latest": dict(latest_rate) if latest_rate is not None else None,
            },
        }

    def operational_observations(self) -> list[dict[str, Any]]:
        """Return sanitized, bounded observations for the external alert pipeline."""
        now = self._now()
        recent = now - 900
        connection = self.database.connect()
        try:
            webhook_failures = int(
                connection.execute(
                    """
                    SELECT count(*) FROM payment_webhook_events
                    WHERE outcome = 'RETRY_PENDING' AND received_at >= ?
                      AND (processed_at IS NULL OR processed_at < ?)
                    """,
                    (recent, now - 120),
                ).fetchone()[0]
            )
            duplicate_attempts = int(
                connection.execute(
                    """
                    SELECT COALESCE(SUM(duplicate_count), 0) FROM payment_webhook_events
                    WHERE last_duplicate_at >= ?
                    """,
                    (now - 3600,),
                ).fetchone()[0]
            )
            missing_credits = int(
                connection.execute(
                    """
                    SELECT count(*) FROM payment_orders o
                    LEFT JOIN real_credit_ledger l ON l.idempotency_key = 'payment:' || o.id
                    WHERE o.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED', 'DISPUTED', 'CHARGEBACK')
                      AND l.id IS NULL
                    """
                ).fetchone()[0]
            )
            missing_invoices = int(
                connection.execute(
                    """
                    SELECT count(*) FROM payment_orders o
                    LEFT JOIN invoice_records i ON i.payment_order_id = o.id
                    WHERE o.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED', 'DISPUTED', 'CHARGEBACK')
                      AND i.id IS NULL
                    """
                ).fetchone()[0]
            )
            negative_wallets = int(
                connection.execute(
                    "SELECT count(*) FROM (SELECT user_id FROM real_credit_ledger "
                    "GROUP BY user_id HAVING SUM(amount_units) < 0)"
                ).fetchone()[0]
            )
            ledger_mismatches = int(
                connection.execute(
                    """
                    SELECT count(*) FROM (
                        SELECT balance_after_units,
                               SUM(amount_units) OVER (
                                   PARTITION BY user_id ORDER BY created_at, id
                                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                               ) AS running_units
                        FROM real_credit_ledger
                    ) WHERE balance_after_units <> running_units
                    """
                ).fetchone()[0]
            )
            failed_invoices = int(
                connection.execute(
                    "SELECT count(*) FROM invoice_records WHERE status = 'FAILED' AND updated_at <= ?",
                    (now - 300,),
                ).fetchone()[0]
            )
            ambiguous_invoices = int(
                connection.execute(
                    "SELECT count(*) FROM invoice_records WHERE status = 'AMBIGUOUS'"
                ).fetchone()[0]
            )
            stale_refunds = int(
                connection.execute(
                    "SELECT count(*) FROM payment_refunds WHERE status IN ('REQUESTED', 'PENDING') AND updated_at <= ?",
                    (now - 86400,),
                ).fetchone()[0]
            )
        finally:
            connection.close()
        observations: list[dict[str, Any]] = []
        if webhook_failures:
            observations.append(
                {
                    "category": "billing.payment_webhook_failed",
                    "subject_id": "revolut-webhook",
                    "subject_name": "Revolut payment webhook",
                    "condition": "retry_pending",
                    "service": "Coresome commercial billing",
                    "severity": "error",
                    "summary": "Verified Revolut webhook events failed processing and require reconciliation.",
                    "measured": {"failed_events": webhook_failures},
                }
            )
        if duplicate_attempts >= 3:
            observations.append(
                {
                    "category": "billing.duplicate_event_attempt",
                    "subject_id": "revolut-webhook",
                    "subject_name": "Revolut payment webhook",
                    "condition": "duplicate_delivery_rate",
                    "service": "Coresome commercial billing",
                    "severity": "warning",
                    "summary": "Repeated signed financial event deliveries were suppressed by event fingerprints.",
                    "measured": {"duplicate_attempts_1h": duplicate_attempts},
                }
            )
        if missing_credits or negative_wallets or ledger_mismatches:
            observations.append(
                {
                    "category": "billing.ledger_inconsistency",
                    "subject_id": "real-credit-ledger",
                    "subject_name": "Append-only USD service-credit ledger",
                    "condition": "ledger_reconciliation_failed",
                    "service": "Coresome commercial billing",
                    "severity": "critical",
                    "summary": "Financial ledger totals, balance snapshots or completed-order credits do not reconcile.",
                    "measured": {
                        "completed_missing_credit": missing_credits,
                        "negative_wallets": negative_wallets,
                        "balance_snapshot_mismatches": ledger_mismatches,
                    },
                }
            )
        if missing_invoices or stale_refunds:
            observations.append(
                {
                    "category": "billing.reconciliation_discrepancy",
                    "subject_id": "provider-reconciliation",
                    "subject_name": "Revolut and SmartBill reconciliation",
                    "condition": "durable_record_missing_or_stale",
                    "service": "Coresome commercial billing",
                    "severity": "critical",
                    "summary": "Completed payments lack an invoice record or provider refunds remain unresolved.",
                    "measured": {
                        "missing_invoice_records": missing_invoices,
                        "stale_refunds": stale_refunds,
                    },
                }
            )
        if failed_invoices or ambiguous_invoices:
            observations.append(
                {
                    "category": "billing.invoice_failure",
                    "subject_id": "smartbill-invoices",
                    "subject_name": "SmartBill invoice queue",
                    "condition": "ambiguous" if ambiguous_invoices else "failed",
                    "service": "Coresome commercial billing",
                    "severity": "error",
                    "summary": "SmartBill invoice processing has failed or requires manual reconciliation before retry.",
                    "measured": {
                        "failed_invoices": failed_invoices,
                        "ambiguous_invoices": ambiguous_invoices,
                    },
                }
            )
        return observations

    @staticmethod
    def _admin_order_public(row: Any) -> dict[str, Any]:
        return BillingPlatform._order_public(row) | {
            "user_id": row["user_id"],
            "customer_email": row["customer_email"] if "customer_email" in row.keys() else None,
            "customer_name": row["customer_name"] if "customer_name" in row.keys() else None,
            "tax_policy_id": row["tax_policy_id"],
            "tax_treatment_code": row["tax_treatment"],
            "reverse_charge": bool(row["reverse_charge"]),
        }

    @staticmethod
    def _webhook_admin_public(row: Any) -> dict[str, Any]:
        return {
            "provider_event_type": row["provider_event_type"],
            "provider_order_id": row["provider_order_id"],
            "merchant_reference": row["merchant_reference"],
            "outcome": row["outcome"],
            "failure_reason": row["failure_reason"],
            "duplicate_count": int(row["duplicate_count"] or 0),
            "last_duplicate_at": (
                utc_iso(float(row["last_duplicate_at"]))
                if row["last_duplicate_at"] is not None
                else None
            ),
            "received_at": utc_iso(float(row["received_at"])),
            "processed_at": (
                utc_iso(float(row["processed_at"]))
                if row["processed_at"] is not None
                else None
            ),
        }

    @staticmethod
    def _payment_event_public(row: Any) -> dict[str, Any]:
        try:
            detail = json.loads(row["detail_json"] or "{}")
        except (TypeError, ValueError):
            detail = {}
        if not isinstance(detail, dict):
            detail = {}
        safe_detail = {
            str(key): value
            for key, value in detail.items()
            if not re.search(r"(?i)(secret|token|password|private.?key)", str(key))
        }
        return {
            "order_id": row["order_id"],
            "merchant_reference": row["merchant_reference"],
            "event_type": row["event_type"],
            "actor": row["actor"],
            "provider_event_type": row["provider_event_type"],
            "provider_order_id": row["provider_order_id"],
            "outcome": row["outcome"],
            "detail": safe_detail,
            "created_at": utc_iso(float(row["created_at"])),
        }

    @staticmethod
    def _dispute_public(row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "payment_order_id": row["payment_order_id"],
            "provider_dispute_id": row["provider_dispute_id"],
            "amount": f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f}",
            "currency": row["currency"],
            "status": row["status"],
            "reason": row["reason"],
            "created_at": utc_iso(float(row["created_at"])),
            "updated_at": utc_iso(float(row["updated_at"])),
        }

    @staticmethod
    def _secret_file_available(path: Any) -> bool:
        if not path:
            return False
        try:
            info = Path(str(path)).stat()
        except OSError:
            return False
        return bool(info.st_mode & 0o004 == 0 and info.st_size > 0)

    def export_financial_csv(self, dataset: str) -> tuple[str, bytes]:
        datasets = {"ledger", "payment_orders", "invoices", "balances", "exchange_rates", "adjustments"}
        if dataset not in datasets:
            raise BillingError(400, "INVALID_EXPORT_DATASET", "Unsupported financial CSV dataset")
        connection = self.database.connect()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        try:
            if dataset == "ledger":
                writer.writerow(["id", "created_at", "user_id", "email", "entry_type", "amount_usd", "balance_after_usd", "reference_type", "reference_id", "description", "created_by"])
                for row in connection.execute("SELECT l.*, u.email FROM real_credit_ledger l JOIN users u ON u.id = l.user_id ORDER BY l.created_at, l.id"):
                    writer.writerow([row["id"], utc_iso(float(row["created_at"])), row["user_id"], row["email"], row["entry_type"], units_to_display(int(row["amount_units"])), units_to_display(int(row["balance_after_units"])), row["reference_type"] or "", row["reference_id"] or "", row["description"], row["created_by"]])
            elif dataset == "adjustments":
                writer.writerow(["id", "created_at", "email", "entry_type", "amount_usd", "description", "created_by", "reference_id"])
                for row in connection.execute("SELECT l.*, u.email FROM real_credit_ledger l JOIN users u ON u.id = l.user_id WHERE l.entry_type IN ('PROMOTIONAL_CREDIT','ADMIN_ADJUSTMENT','CORRECTION','REVERSAL') ORDER BY l.created_at"):
                    writer.writerow([row["id"], utc_iso(float(row["created_at"])), row["email"], row["entry_type"], units_to_display(int(row["amount_units"])), row["description"], row["created_by"], row["reference_id"] or ""])
            elif dataset == "payment_orders":
                writer.writerow(["id", "created_at", "completed_at", "user_id", "email", "merchant_reference", "provider_order_id", "status", "requested_credit_usd", "checkout_currency", "subtotal", "tax", "total", "tax_policy_id", "tax_treatment", "fx_rate", "fx_publication_date", "terms_version", "privacy_version"])
                for row in connection.execute("SELECT o.*, u.email FROM payment_orders o JOIN users u ON u.id = o.user_id ORDER BY o.created_at"):
                    writer.writerow([row["id"], utc_iso(float(row["created_at"])), utc_iso(float(row["completed_at"])) if row["completed_at"] else "", row["user_id"], row["email"], row["merchant_reference"], row["provider_order_id"] or "", row["status"], f"{Decimal(int(row['requested_credit_minor']))/Decimal(100):.2f}", row["checkout_currency"], f"{Decimal(int(row['checkout_subtotal_minor']))/Decimal(100):.2f}", f"{Decimal(int(row['checkout_tax_minor']))/Decimal(100):.2f}", f"{Decimal(int(row['checkout_total_minor']))/Decimal(100):.2f}", row["tax_policy_id"], row["tax_treatment"], row["fx_rate_decimal"] or "", row["fx_publication_date"] or "", row["terms_version"], row["privacy_version"]])
            elif dataset == "invoices":
                writer.writerow(["id", "payment_order_id", "user_id", "email", "provider", "company_key", "series", "number", "status", "currency", "subtotal", "tax", "total", "tax_treatment", "issued_at", "attempt_count", "last_error", "pdf_status", "pdf_fetched_at", "efactura_status", "efactura_evidence_ref", "collection_status", "collection_recorded_at", "collection_reference"])
                for row in connection.execute(
                    "SELECT i.*, u.email, c.status AS collection_status, "
                    "c.recorded_at AS collection_recorded_at, "
                    "c.provider_reference AS collection_reference "
                    "FROM invoice_records i JOIN users u ON u.id = i.user_id "
                    "LEFT JOIN invoice_collections c ON c.invoice_id = i.id "
                    "ORDER BY i.created_at"
                ):
                    writer.writerow([
                        row["id"], row["payment_order_id"], row["user_id"], row["email"],
                        row["provider"], row["company_key"], row["series"], row["external_number"] or "",
                        row["status"], row["currency"],
                        f"{Decimal(int(row['subtotal_minor']))/Decimal(100):.2f}",
                        f"{Decimal(int(row['tax_minor']))/Decimal(100):.2f}",
                        f"{Decimal(int(row['total_minor']))/Decimal(100):.2f}",
                        row["tax_treatment"],
                        utc_iso(float(row["issued_at"])) if row["issued_at"] else "",
                        row["attempt_count"], row["last_error"] or "",
                        row["pdf_status"] if "pdf_status" in row.keys() else "",
                        utc_iso(float(row["pdf_fetched_at"]))
                        if "pdf_fetched_at" in row.keys() and row["pdf_fetched_at"] else "",
                        row["efactura_status"] if "efactura_status" in row.keys() else "",
                        row["efactura_evidence_ref"] if "efactura_evidence_ref" in row.keys() else "",
                        row["collection_status"] or "",
                        utc_iso(float(row["collection_recorded_at"]))
                        if row["collection_recorded_at"] else "",
                        row["collection_reference"] or "",
                    ])
            elif dataset == "balances":
                writer.writerow(["user_id", "email", "display_name", "status", "real_credit_balance_usd"])
                for row in connection.execute("SELECT u.id, u.email, u.display_name, u.status, COALESCE(SUM(l.amount_units),0) AS balance_units FROM users u LEFT JOIN real_credit_ledger l ON l.user_id=u.id WHERE u.role='customer' GROUP BY u.id ORDER BY u.email"):
                    writer.writerow([row["id"], row["email"], row["display_name"], row["status"], units_to_display(int(row["balance_units"]))])
            else:
                writer.writerow(["publication_date", "currency", "ron_per_usd", "source_url", "retrieved_at", "response_sha256"])
                for row in connection.execute("SELECT * FROM bnr_exchange_rates ORDER BY publication_date, retrieved_at"):
                    writer.writerow([row["publication_date"], row["currency"], row["rate_ron_per_usd"], row["source_url"], utc_iso(float(row["retrieved_at"])), row["response_sha256"]])
        finally:
            connection.close()
        filename = f"coresome-{dataset.replace('_', '-')}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.csv"
        return filename, output.getvalue().encode("utf-8")
