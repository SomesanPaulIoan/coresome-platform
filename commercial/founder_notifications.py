from __future__ import annotations

import copy
import json
import re
import time
import uuid
from datetime import datetime, time as datetime_time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import Any, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from coresome.alerting import DEFAULT_RECIPIENT
from coresome.common import utc_iso

from .email_identities import IDENTITY_ADDRESSES
from .money import UNITS_PER_USD, units_to_decimal, units_to_display, units_to_usd
from .security import ValidationError, normalize_email


FOUNDING_BETA_CAMPAIGN_ID = "founding-beta-001"
FOUNDER_SENDER_IDENTITY = "alerts"
FOUNDER_SENDER_ADDRESS = IDENTITY_ADDRESSES[FOUNDER_SENDER_IDENTITY]
DEFAULT_DIGEST_TIME = "09:00"
DEFAULT_DIGEST_TIMEZONE = "Europe/Bucharest"

CATEGORY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "customer_registration": {
        "label": "New customer registration",
        "description": "A customer successfully created an account.",
        "default_enabled": True,
        "critical": False,
    },
    "invitation_redemption": {
        "label": "Founding Beta redemption",
        "description": "A customer redeemed a Founding Beta invitation.",
        "default_enabled": True,
        "critical": False,
    },
    "first_instance_ready": {
        "label": "First GPU instance ready",
        "description": "A customer's first GPU instance completed provisioning.",
        "default_enabled": True,
        "critical": False,
    },
    "instance_launch": {
        "label": "Every instance launch",
        "description": "An existing customer instance reached READY after launch or Start.",
        "default_enabled": True,
        "critical": False,
    },
    "instance_termination": {
        "label": "Instance termination",
        "description": "A customer instance was permanently terminated.",
        "default_enabled": True,
        "critical": False,
    },
    "real_payment": {
        "label": "Successful real credit purchase",
        "description": "A verified Revolut webhook committed a real credit purchase.",
        "default_enabled": True,
        "critical": True,
    },
    "refunds": {
        "label": "Confirmed refunds",
        "description": "A provider-confirmed refund was reconciled.",
        "default_enabled": True,
        "critical": True,
    },
    "disputes": {
        "label": "Disputes and chargebacks",
        "description": "A new payment dispute or lost chargeback was recorded.",
        "default_enabled": True,
        "critical": True,
    },
    "invoice_issuance_failure": {
        "label": "Invoice issuance failure",
        "description": "SmartBill invoice issuance failed or became ambiguous.",
        "default_enabled": True,
        "critical": True,
    },
    "invoice_pdf_failure": {
        "label": "Invoice PDF retrieval failure",
        "description": "The original customer invoice PDF could not be retrieved.",
        "default_enabled": True,
        "critical": True,
    },
    "invoice_email_failure": {
        "label": "Customer invoice email failure",
        "description": "A customer invoice email failed or became uncertain.",
        "default_enabled": True,
        "critical": True,
    },
    "credit_exhausted": {
        "label": "Customer credit exhausted",
        "description": "Available paid and promotional credit was exhausted.",
        "default_enabled": False,
        "critical": True,
    },
    "instance_failure": {
        "label": "Confirmed instance failure",
        "description": "The scheduler reported a failed customer instance for review.",
        "default_enabled": False,
        "critical": True,
    },
}

CATEGORY_ORDER = tuple(CATEGORY_DEFINITIONS)


class FounderNotificationError(RuntimeError):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.details = details or {}


def _safe(value: Any, limit: int = 500) -> str:
    text = " ".join(str(value or "").split())
    text = re.sub(
        r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+",
        r"\1=[redacted]",
        text,
    )
    return text[:limit]


def _usd(units: int | Decimal) -> str:
    amount = units_to_decimal(int(units))
    return f"${amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def _minor(value: int | Decimal, currency: str) -> str:
    amount = (Decimal(int(value or 0)) / Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return f"{amount:.2f} {currency}"


def _hours(seconds: float) -> str:
    total = max(0, int(round(float(seconds or 0))))
    hours, remainder = divmod(total, 3600)
    minutes = remainder // 60
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def _format_cash_totals(items: Any) -> str:
    if not isinstance(items, list):
        return "No cash receipts"
    parts: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        currency = _safe(item.get("currency") or "USD", 8)
        parts.append(
            f"{currency} gross {_safe(item.get('gross') or '0.00', 40)}; "
            f"refunds {_safe(item.get('refunds') or '0.00', 40)}; "
            f"chargebacks {_safe(item.get('chargebacks') or '0.00', 40)}; "
            f"net {_safe(item.get('net') or '0.00', 40)}"
        )
    return "; ".join(parts) if parts else "No cash receipts"


def _format_model_utilization(value: Any) -> str:
    if not isinstance(value, dict) or not value:
        return "No rented GPU time recorded"
    return "; ".join(
        f"{_safe(model, 120)} {float(percent or 0):.1f}%"
        for model, percent in sorted(value.items())
    )


def _default_settings() -> dict[str, Any]:
    return {
        "enabled": True,
        "recipient_email": DEFAULT_RECIPIENT,
        "categories": {
            key: {
                "enabled": bool(definition["default_enabled"]),
                "delivery_mode": "immediate",
            }
            for key, definition in CATEGORY_DEFINITIONS.items()
        },
        "digest_enabled": True,
        "digest_time": DEFAULT_DIGEST_TIME,
        "digest_timezone": DEFAULT_DIGEST_TIMEZONE,
    }


def _validate_digest_time(value: Any) -> str:
    text = str(value or "").strip()
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", text):
        raise FounderNotificationError(
            400, "INVALID_DIGEST_TIME", "Digest time must use 24-hour HH:MM format"
        )
    return text


def _validate_timezone(value: Any) -> str:
    name = str(value or "").strip()
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise FounderNotificationError(
            400, "INVALID_DIGEST_TIMEZONE", "Select a valid IANA timezone"
        ) from error
    if not name or len(name) > 80:
        raise FounderNotificationError(
            400, "INVALID_DIGEST_TIMEZONE", "Select a valid IANA timezone"
        )
    return name


def _category_settings(
    current: dict[str, Any], payload_categories: Any
) -> dict[str, dict[str, Any]]:
    result = copy.deepcopy(current["categories"])
    if payload_categories is None:
        return result
    if not isinstance(payload_categories, dict):
        raise FounderNotificationError(
            400, "INVALID_FOUNDER_SETTINGS", "categories must be an object"
        )
    unknown = sorted(set(payload_categories) - set(CATEGORY_DEFINITIONS))
    if unknown:
        raise FounderNotificationError(
            400,
            "INVALID_FOUNDER_CATEGORY",
            "Unknown founder notification category: " + ", ".join(unknown),
        )
    for key, raw in payload_categories.items():
        if not isinstance(raw, dict):
            raise FounderNotificationError(
                400,
                "INVALID_FOUNDER_SETTINGS",
                f"Category {key} must be an object",
            )
        enabled = raw.get("enabled", result[key]["enabled"])
        if not isinstance(enabled, bool):
            raise FounderNotificationError(
                400,
                "INVALID_FOUNDER_SETTINGS",
                f"Category {key} enabled must be a boolean",
            )
        mode = str(raw.get("delivery_mode", result[key]["delivery_mode"])).lower()
        if mode not in {"immediate", "digest"}:
            raise FounderNotificationError(
                400,
                "INVALID_FOUNDER_DELIVERY_MODE",
                f"Category {key} delivery mode must be immediate or digest",
            )
        if CATEGORY_DEFINITIONS[key]["critical"] and mode != "immediate":
            raise FounderNotificationError(
                400,
                "CRITICAL_NOTIFICATION_REQUIRES_IMMEDIATE",
                f"{CATEGORY_DEFINITIONS[key]['label']} must use immediate delivery",
            )
        result[key] = {"enabled": enabled, "delivery_mode": mode}
    return result


def _merge_settings(current: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise FounderNotificationError(
            400, "INVALID_FOUNDER_SETTINGS", "Settings must be an object"
        )
    enabled = payload.get("enabled", current["enabled"])
    digest_enabled = payload.get("digest_enabled", current["digest_enabled"])
    if not isinstance(enabled, bool) or not isinstance(digest_enabled, bool):
        raise FounderNotificationError(
            400,
            "INVALID_FOUNDER_SETTINGS",
            "Enabled flags must be booleans",
        )
    recipient_raw = payload.get("recipient_email", current["recipient_email"])
    try:
        recipient = normalize_email(recipient_raw)
    except ValidationError as error:
        raise FounderNotificationError(
            400, "INVALID_FOUNDER_RECIPIENT", str(error)
        ) from error
    return {
        "enabled": enabled,
        "recipient_email": recipient,
        "categories": _category_settings(current, payload.get("categories")),
        "digest_enabled": digest_enabled,
        "digest_time": _validate_digest_time(
            payload.get("digest_time", current["digest_time"])
        ),
        "digest_timezone": _validate_timezone(
            payload.get("digest_timezone", current["digest_timezone"])
        ),
    }


def _cash_totals(
    connection: Any, start: float | None, end: float
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    payment_sql = (
        "SELECT checkout_currency AS currency, COUNT(*) AS count, "
        "COALESCE(SUM(checkout_total_minor),0) AS minor "
        "FROM payment_orders WHERE completed_at IS NOT NULL AND completed_at < ?"
    )
    refund_sql = (
        "SELECT currency, COUNT(*) AS count, COALESCE(SUM(amount_minor),0) AS minor "
        "FROM payment_refunds WHERE status='COMPLETED' AND updated_at < ?"
    )
    dispute_sql = (
        "SELECT currency, COUNT(*) AS count, COALESCE(SUM(amount_minor),0) AS minor "
        "FROM payment_disputes WHERE status='lost' AND updated_at < ?"
    )
    payment_params: list[Any] = [end]
    refund_params: list[Any] = [end]
    dispute_params: list[Any] = [end]
    if start is not None:
        payment_sql += " AND completed_at >= ?"
        refund_sql += " AND updated_at >= ?"
        dispute_sql += " AND updated_at >= ?"
        payment_params.append(start)
        refund_params.append(start)
        dispute_params.append(start)
    payment_sql += " GROUP BY checkout_currency"
    refund_sql += " GROUP BY currency"
    dispute_sql += " GROUP BY currency"
    payments = {
        str(row["currency"]).upper(): {
            "count": int(row["count"] or 0),
            "minor": int(row["minor"] or 0),
        }
        for row in connection.execute(payment_sql, tuple(payment_params)).fetchall()
    }
    refunds = {
        str(row["currency"]).upper(): {
            "count": int(row["count"] or 0),
            "minor": int(row["minor"] or 0),
        }
        for row in connection.execute(refund_sql, tuple(refund_params)).fetchall()
    }
    chargebacks = {
        str(row["currency"]).upper(): {
            "count": int(row["count"] or 0),
            "minor": int(row["minor"] or 0),
        }
        for row in connection.execute(dispute_sql, tuple(dispute_params)).fetchall()
    }
    currencies = sorted(set(payments) | set(refunds) | set(chargebacks))
    totals = []
    for currency in currencies:
        gross = payments.get(currency, {}).get("minor", 0)
        refunded = refunds.get(currency, {}).get("minor", 0)
        charged_back = chargebacks.get(currency, {}).get("minor", 0)
        net = gross - refunded - charged_back
        totals.append(
            {
                "currency": currency,
                "gross": f"{Decimal(gross) / Decimal(100):.2f}",
                "refunds": f"{Decimal(refunded) / Decimal(100):.2f}",
                "chargebacks": f"{Decimal(charged_back) / Decimal(100):.2f}",
                "net": f"{Decimal(net) / Decimal(100):.2f}",
                "gross_minor": gross,
                "net_minor": net,
            }
        )
    counts = {
        "payments": sum(item["count"] for item in payments.values()),
        "refunds": sum(item["count"] for item in refunds.values()),
        "chargebacks": sum(item["count"] for item in chargebacks.values()),
    }
    return totals, counts


def _sum_ledger_interval(
    connection: Any,
    *,
    table: str,
    entry_types: tuple[str, ...],
    start: float | None,
    end: float,
) -> int:
    placeholders = ",".join("?" for _ in entry_types)
    sql = (
        f"SELECT COALESCE(SUM(amount_units),0) FROM {table} "
        f"WHERE entry_type IN ({placeholders}) AND created_at < ?"
    )
    params: list[Any] = [*entry_types, end]
    if start is not None:
        sql += " AND created_at >= ?"
        params.append(start)
    return int(connection.execute(sql, tuple(params)).fetchone()[0] or 0)


class FounderNotificationService:
    """Durable founder business-event capture, digest scheduling and delivery."""

    def __init__(
        self,
        database: Any,
        transactional_email: Any,
        config: dict[str, Any],
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.email = transactional_email
        self.config = config
        self.clock = clock or time.time
        self.base_url = str(
            config.get("public_origin")
            or (config.get("email_delivery") or {}).get("public_base_url")
            or "https://coresome.eu"
        ).rstrip("/")
        self._submit_relay: Callable[[list[dict[str, Any]]], Any] | None = None
        self._relay_status: Callable[[list[str]], list[dict[str, Any]]] | None = None

    def _now(self) -> float:
        return float(self.clock())

    def configure_remote_relay(
        self,
        *,
        submit: Callable[[list[dict[str, Any]]], Any],
        status: Callable[[list[str]], list[dict[str, Any]]],
    ) -> None:
        self._submit_relay = submit
        self._relay_status = status

    def _ensure_settings(
        self, connection: Any, *, actor_id: str, now: float
    ) -> Any:
        row = connection.execute(
            "SELECT * FROM founder_notification_settings WHERE id = 1"
        ).fetchone()
        if row is None:
            settings = _default_settings()
            connection.execute(
                """
                INSERT OR IGNORE INTO founder_notification_settings(
                    id, enabled, recipient_email, categories_json,
                    digest_enabled, digest_time, digest_timezone,
                    updated_by, updated_at, version
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    int(settings["enabled"]),
                    settings["recipient_email"],
                    json.dumps(settings["categories"], sort_keys=True),
                    int(settings["digest_enabled"]),
                    settings["digest_time"],
                    settings["digest_timezone"],
                    actor_id,
                    now,
                ),
            )
            row = connection.execute(
                "SELECT * FROM founder_notification_settings WHERE id = 1"
            ).fetchone()
        return row

    def _settings(self, row: Any) -> dict[str, Any]:
        defaults = _default_settings()
        try:
            categories = json.loads(str(row["categories_json"] or "{}"))
        except (TypeError, ValueError):
            categories = {}
        for key, value in defaults["categories"].items():
            stored = categories.get(key) if isinstance(categories, dict) else None
            if isinstance(stored, dict):
                if isinstance(stored.get("enabled"), bool):
                    value["enabled"] = stored["enabled"]
                mode = str(stored.get("delivery_mode") or "immediate").lower()
                if mode in {"immediate", "digest"} and not (
                    CATEGORY_DEFINITIONS[key]["critical"] and mode == "digest"
                ):
                    value["delivery_mode"] = mode
        return {
            "enabled": bool(row["enabled"]),
            "recipient_email": str(row["recipient_email"]),
            "categories": defaults["categories"],
            "digest_enabled": bool(row["digest_enabled"]),
            "digest_time": str(row["digest_time"]),
            "digest_timezone": str(row["digest_timezone"]),
        }

    def public_settings(self, connection: Any | None = None) -> dict[str, Any]:
        owns = connection is None
        if connection is None:
            connection = self.database.connect()
        try:
            now = self._now()
            if owns:
                with self.database.transaction(connection):
                    row = self._ensure_settings(
                        connection, actor_id="founder-system", now=now
                    )
            else:
                row = self._ensure_settings(
                    connection, actor_id="founder-system", now=now
                )
            settings = self._settings(row)
            return {
                **settings,
                "sender_identity": FOUNDER_SENDER_IDENTITY,
                "sender_address": FOUNDER_SENDER_ADDRESS,
                "version": int(row["version"] or 1),
                "updated_at": utc_iso(float(row["updated_at"]))
                if row["updated_at"] is not None
                else None,
                "updated_by": row["updated_by"],
            }
        finally:
            if owns:
                connection.close()

    def update_settings(
        self,
        connection: Any,
        payload: dict[str, Any],
        *,
        actor_id: str,
        now: float,
    ) -> dict[str, Any]:
        row = self._ensure_settings(connection, actor_id=actor_id, now=now)
        current = self._settings(row)
        settings = _merge_settings(current, payload.get("settings", payload))
        connection.execute(
            """
            UPDATE founder_notification_settings
            SET enabled = ?, recipient_email = ?, categories_json = ?,
                digest_enabled = ?, digest_time = ?, digest_timezone = ?,
                updated_by = ?, updated_at = ?, version = version + 1
            WHERE id = 1
            """,
            (
                int(settings["enabled"]),
                settings["recipient_email"],
                json.dumps(settings["categories"], sort_keys=True),
                int(settings["digest_enabled"]),
                settings["digest_time"],
                settings["digest_timezone"],
                actor_id,
                now,
            ),
        )
        return self.public_settings(connection)

    def _content(
        self,
        event_type: str,
        category: str,
        payload: dict[str, Any],
    ) -> tuple[str, str, list[tuple[str, str]], str]:
        customer = payload.get("customer") if isinstance(payload.get("customer"), dict) else {}
        name = _safe(customer.get("name") or "Coresome customer", 120)
        email = _safe(customer.get("email") or "Unavailable", 254)
        if event_type == "founder.test":
            label = _safe(payload.get("category_label") or "delivery verification", 160)
            return (
                "Controlled founder notification delivery test",
                "This clearly labelled test was generated by a Coresome administrator. It is not a customer transaction, cash receipt or accounting record.",
                [
                    ("Test category", label),
                    ("Recipient", _safe(payload.get("recipient") or "Configured founder recipient", 254)),
                    ("Sender", FOUNDER_SENDER_ADDRESS),
                ],
                "A successful SMTP acceptance confirms delivery to the Purelymail server. It does not create or change any customer, payment, invoice or credit record.",
            )
        if event_type == "customer.registration":
            campaign = payload.get("campaign") if isinstance(payload.get("campaign"), dict) else {}
            rows = [
                ("Customer", name),
                ("Email", email),
                ("Registered", _safe(payload.get("registration_at"), 80)),
                ("Billing country", _safe(payload.get("billing_country") or "Not yet supplied", 80)),
                ("Acquisition source", _safe(payload.get("acquisition_source") or "Not recorded", 180)),
                ("Invitation campaign", _safe(campaign.get("name") or campaign.get("id") or "None", 160)),
                ("Internal note", _safe(campaign.get("internal_note") or "None", 500)),
                ("Promotional credit granted", _safe(payload.get("promotional_credit_usd") or "$0.00", 40)),
                ("Total registered customers", str(int(payload.get("total_registered_customers") or 0))),
                ("Total redeemed invitations", str(int(payload.get("total_redeemed_invitations") or 0))),
            ]
            return (
                f"{name} registered for Coresome",
                "A new customer account completed invitation-gated registration.",
                rows,
                "No invitation code, password, session token or authentication credential is included in this notification.",
            )
        if event_type == "invitation.redemption":
            campaign = payload.get("campaign") if isinstance(payload.get("campaign"), dict) else {}
            return (
                f"{name} redeemed a Founding Beta invitation",
                "A single-use Founding Beta invitation was redeemed and promotional credit was recorded.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Redeemed", _safe(payload.get("redeemed_at"), 80)),
                    ("Campaign", _safe(campaign.get("name") or campaign.get("id") or "Founding Beta", 160)),
                    ("Internal note", _safe(campaign.get("internal_note") or "None", 500)),
                    ("Promotional credit granted", _safe(payload.get("promotional_credit_usd") or "$10.00", 40)),
                    ("Total redeemed invitations", str(int(payload.get("total_redeemed_invitations") or 0))),
                    ("Total registered customers", str(int(payload.get("total_registered_customers") or 0))),
                ],
                "Promotional credit is separate from paid credit and real revenue.",
            )
        if event_type in {"instance.ready", "instance.failure"}:
            instance = payload.get("instance") if isinstance(payload.get("instance"), dict) else {}
            fleet = payload.get("fleet") if isinstance(payload.get("fleet"), dict) else {}
            first = bool(payload.get("first_instance"))
            title = (
                f"{name}'s first GPU instance is ready"
                if event_type == "instance.ready" and first
                else f"{name}'s GPU instance is ready"
                if event_type == "instance.ready"
                else f"Instance failure requires review — {_safe(instance.get('name'), 120)}"
            )
            rows = [
                ("Customer", name),
                ("Email", email),
                ("Instance", _safe(instance.get("name") or instance.get("id"), 160)),
                ("GPU", f"{int(instance.get('gpu_count') or 0)} × {_safe(instance.get('model') or 'GPU', 120)}"),
                ("Template", _safe(instance.get("template_id") or "Unavailable", 120)),
                ("Hourly price", _safe(instance.get("hourly_usd") or "Unavailable", 40)),
                ("Fleet occupancy", f"{int(fleet.get('occupied') or 0)} occupied / {int(fleet.get('total') or 0)} installed"),
                ("Available GPUs", str(int(fleet.get("available") or 0))),
                ("Rented GPUs", str(int(fleet.get("rented") or 0))),
                ("Recorded", _safe(payload.get("ready_at") or payload.get("failed_at"), 80)),
            ]
            if event_type == "instance.failure":
                rows.insert(3, ("Scheduler reason", _safe(payload.get("reason") or payload.get("status_reason") or "Unavailable", 500)))
            return (
                title,
                "The authoritative Coresome scheduler recorded an instance lifecycle transition.",
                rows,
                "Private host addresses, SSH private keys, Jupyter tokens and customer workload contents are never included.",
            )
        if event_type == "instance.terminated":
            instance = payload.get("instance") if isinstance(payload.get("instance"), dict) else {}
            fleet = payload.get("fleet") if isinstance(payload.get("fleet"), dict) else {}
            return (
                f"Instance terminated — {_safe(instance.get('name'), 120)}",
                "A customer instance was permanently terminated after confirmed lifecycle accounting.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Instance", _safe(instance.get("name") or instance.get("id"), 160)),
                    ("GPU", f"{int(instance.get('gpu_count') or 0)} × {_safe(instance.get('model') or 'GPU', 120)}"),
                    ("Template", _safe(instance.get("template_id") or "Unavailable", 120)),
                    ("Hourly price", _safe(instance.get("hourly_usd") or "Unavailable", 40)),
                    ("Runtime", _hours(float(payload.get("runtime_seconds") or 0))),
                    ("Actual billed amount", _safe(payload.get("billed_usd") or "$0.00", 40)),
                    ("Fleet occupancy", f"{int(fleet.get('occupied') or 0)} occupied / {int(fleet.get('total') or 0)} installed"),
                    ("Available GPUs", str(int(fleet.get("available") or 0))),
                    ("Rented GPUs", str(int(fleet.get("rented") or 0))),
                    ("Terminated", _safe(payload.get("terminated_at"), 80)),
                ],
                "This event reports the recorded billed total for the instance; it does not create an additional charge.",
            )
        if event_type == "credit.exhausted":
            return (
                f"Customer credit exhausted — {name}",
                "The customer's combined paid and active promotional balance was exhausted and running compute was stopped by policy.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Available credit", _safe(payload.get("available_usd") or "$0.00", 40)),
                    ("Hourly rate", _safe(payload.get("hourly_usd") or "$0.00", 40)),
                    ("Stopped resource", _safe(payload.get("stopped_resource") or "Running compute", 180)),
                    ("Retained storage", f"{int(payload.get('retained_storage_gb') or 0)} GiB"),
                    ("Recorded", _safe(payload.get("recorded_at"), 80)),
                ],
                "Encrypted storage retention and storage-only billing remain governed by the customer's recorded terms.",
            )
        if event_type == "payment.completed":
            first = bool(payload.get("first_purchase"))
            rows = [
                ("Customer", name),
                ("Email", email),
                ("Customer type", "First-time paying customer" if first else "Returning paying customer"),
                ("Billing country", _safe(payload.get("billing_country") or "Unavailable", 80)),
                ("Credits purchased", _safe(payload.get("credits_purchased_usd"), 40)),
                ("Actual payment", f"{_safe(payload.get('payment_amount'), 40)} {_safe(payload.get('payment_currency'), 8)}"),
                ("Payment reference", _safe(payload.get("payment_reference"), 120)),
                ("Paid credit balance", _safe(payload.get("paid_credit_balance_usd"), 40)),
                ("Invoice", _safe(payload.get("invoice_number") or "Not issued", 100)),
                ("Invoice status", _safe(payload.get("invoice_status") or "Not available", 100)),
                ("Payment timestamp", _safe(payload.get("payment_at"), 80)),
                ("Cumulative customer spending", _safe(payload.get("cumulative_spending"), 300)),
            ]
            if payload.get("exchange_rate"):
                rows.insert(6, ("BNR exchange rate", _safe(payload.get("exchange_rate"), 120)))
            return (
                "Verified Revolut payment",
                "A verified Revolut webhook committed this real credit purchase to the append-only financial ledger.",
                rows,
                "The email invoice status is reported exactly as recorded. Asynchronous issuance is never represented as a completed invoice.",
            )
        if event_type == "payment.refund":
            return (
                f"Confirmed refund — {name}",
                "A provider-confirmed refund was reconciled against the customer's original payment.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Refund amount", f"{_safe(payload.get('amount'), 40)} {_safe(payload.get('currency'), 8)}"),
                    ("Payment reference", _safe(payload.get("payment_reference"), 120)),
                    ("Total refunded", f"{_safe(payload.get('total_refunded'), 40)} {_safe(payload.get('currency'), 8)}"),
                    ("Reason", _safe(payload.get("reason") or "Provider-confirmed refund", 300)),
                    ("Recorded", _safe(payload.get("recorded_at"), 80)),
                ],
                "The refund and resulting credit adjustment remain in the append-only financial ledgers.",
            )
        if event_type in {"payment.dispute", "payment.chargeback"}:
            chargeback = event_type == "payment.chargeback"
            return (
                ("Chargeback recorded — " if chargeback else "Payment dispute opened — ") + name,
                "Revolut reported a payment dispute state change that requires financial review.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Amount", f"{_safe(payload.get('amount'), 40)} {_safe(payload.get('currency'), 8)}"),
                    ("Payment reference", _safe(payload.get("payment_reference"), 120)),
                    ("Status", _safe(payload.get("status") or ("lost" if chargeback else "open"), 80)),
                    ("Reason", _safe(payload.get("reason") or "Provider dispute", 300)),
                    ("Recorded", _safe(payload.get("recorded_at"), 80)),
                ],
                "The customer-facing billing notices and append-only ledgers remain authoritative.",
            )
        if event_type.startswith("invoice."):
            issue = event_type == "invoice.issuance.failure"
            pdf = event_type == "invoice.pdf.failure"
            email_failure = event_type == "invoice.email.failure"
            title = (
                "Invoice issuance requires attention"
                if issue
                else "Invoice PDF retrieval requires attention"
                if pdf
                else "Customer invoice email delivery requires attention"
            )
            return (
                f"{title} — {_safe(payload.get('invoice_number') or payload.get('order_reference'), 100)}",
                "An invoice workflow step failed or became uncertain. The original payment and ledger results are unchanged.",
                [
                    ("Customer", name),
                    ("Email", email),
                    ("Invoice", _safe(payload.get("invoice_number") or "Not yet issued", 100)),
                    ("Payment reference", _safe(payload.get("order_reference"), 120)),
                    ("Invoice status", _safe(payload.get("invoice_status") or "Unavailable", 100)),
                    ("PDF status", _safe(payload.get("pdf_status") or "Unavailable", 100)),
                    ("Failure", _safe(payload.get("error") or "Provider operation failed", 400)),
                    ("Attempts", str(int(payload.get("attempt_count") or 0))),
                    ("Recorded", _safe(payload.get("recorded_at"), 80)),
                ],
                "Retry state and accounting records remain authoritative in the administration and financial interfaces.",
            )
        if event_type == "daily.digest":
            report = payload.get("report") if isinstance(payload.get("report"), dict) else {}
            previous = report.get("previous_day") if isinstance(report.get("previous_day"), dict) else {}
            cumulative = report.get("cumulative") if isinstance(report.get("cumulative"), dict) else {}
            beta = report.get("founding_beta") if isinstance(report.get("founding_beta"), dict) else {}
            incidents = report.get("operational_incidents") or []
            errors = report.get("unresolved_financial_errors") or {}
            previous_counts = previous.get("payment_counts") if isinstance(previous.get("payment_counts"), dict) else {}
            cumulative_counts = cumulative.get("payment_counts") if isinstance(cumulative.get("payment_counts"), dict) else {}
            rows = [
                ("Report period", _safe(report.get("period_label") or "Previous day", 120)),
                ("New registrations (day / cumulative)", f"{int(previous.get('registrations') or 0)} / {int(cumulative.get('registrations') or 0)}"),
                ("New paying customers (day / cumulative)", f"{int(previous.get('new_paying_customers') or 0)} / {int(cumulative.get('new_paying_customers') or 0)}"),
                (
                    "Payments / refunds / chargebacks (day / cumulative)",
                    f"{int(previous_counts.get('payments') or 0)} / {int(previous_counts.get('refunds') or 0)} / {int(previous_counts.get('chargebacks') or 0)}; "
                    f"cumulative {int(cumulative_counts.get('payments') or 0)} / {int(cumulative_counts.get('refunds') or 0)} / {int(cumulative_counts.get('chargebacks') or 0)}",
                ),
                ("Cash receipts — gross, refunds, chargebacks, net (day)", _format_cash_totals(previous.get("cash_totals"))),
                ("Cash receipts — gross, refunds, chargebacks, net (cumulative)", _format_cash_totals(cumulative.get("cash_totals"))),
                (
                    "Purchased service credits (day / cumulative)",
                    f"{_safe(previous.get('purchased_credit_usd') or '$0.00', 40)} / {_safe(cumulative.get('purchased_credit_usd') or '$0.00', 40)}",
                ),
                (
                    "Net paid usage consumption (day / cumulative)",
                    f"{_safe(previous.get('paid_usage_consumed_usd') or '$0.00', 40)} / {_safe(cumulative.get('paid_usage_consumed_usd') or '$0.00', 40)}",
                ),
                (
                    "Promotional credit granted / consumed (day)",
                    f"{_safe(previous.get('promo_granted_usd') or '$0.00', 40)} / {_safe(previous.get('promo_consumed_usd') or '$0.00', 40)}",
                ),
                (
                    "Promotional credit granted / consumed (cumulative)",
                    f"{_safe(cumulative.get('promo_granted_usd') or '$0.00', 40)} / {_safe(cumulative.get('promo_consumed_usd') or '$0.00', 40)}",
                ),
                (
                    "Administrative adjustments, separate (day / cumulative)",
                    f"{_safe(previous.get('administrative_adjustments_usd') or '$0.00', 40)} / {_safe(cumulative.get('administrative_adjustments_usd') or '$0.00', 40)}",
                ),
                ("Accounting revenue", "Not calculated in this business-activity report"),
                ("GPU hours rented (day / cumulative)", f"{float(previous.get('gpu_hours') or 0):.2f} / {float(cumulative.get('gpu_hours') or 0):.2f}"),
                ("Fleet utilization (day / cumulative)", f"{float(previous.get('fleet_utilization_percent') or 0):.1f}% / {float(cumulative.get('fleet_utilization_percent') or 0):.1f}%"),
                ("GPU allocation by model (day)", _format_model_utilization(previous.get("gpu_utilization_by_model"))),
                ("GPU allocation by model (cumulative)", _format_model_utilization(cumulative.get("gpu_utilization_by_model"))),
                ("Active instances (day end / now)", f"{int(previous.get('active_instances_at_end') or 0)} / {int(cumulative.get('active_instances_now') or 0)}"),
                (
                    "Founding Beta invitations — generated / redeemed / unused / expired",
                    f"{int(beta.get('invitations_generated') or 0)} / {int(beta.get('invitations_redeemed') or 0)} / {int(beta.get('invitations_unused') or 0)} / {int(beta.get('invitations_expired') or 0)}",
                ),
                (
                    "Founding Beta promotional credit — granted / consumed",
                    f"{_safe(beta.get('promotional_credit_granted_usd') or '$0.00', 40)} / {_safe(beta.get('promotional_credit_consumed_usd') or '$0.00', 40)}",
                ),
                (
                    "Founding Beta customers — registered / launched / purchased",
                    f"{int(beta.get('registered_beta_customers') or 0)} / {int(beta.get('customers_launched') or 0)} / {int(beta.get('customers_purchased') or 0)}",
                ),
                (
                    "Founding Beta conversion — invite / first instance / paid",
                    f"{float(beta.get('invitation_to_registration_conversion_percent') or 0):.1f}% / "
                    f"{float(beta.get('registration_to_first_instance_conversion_percent') or 0):.1f}% / "
                    f"{float(beta.get('beta_to_paid_conversion_percent') or 0):.1f}%",
                ),
                ("Operational incidents", str(len(incidents))),
                ("Unresolved financial errors", str(sum(int(value or 0) for value in errors.values() if isinstance(errors, dict)))),
            ]
            body = (
                "Cash receipts are provider-confirmed Revolut payments only. "
                "Purchased service credits, consumed credits, promotional credits "
                "and administrative adjustments remain separate. Promotional credit "
                "and administrative adjustments are never counted as cash receipts "
                "or accounting revenue."
            )
            notes = []
            if incidents:
                notes.append("Operational incidents: " + "; ".join(_safe(item, 140) for item in incidents[:8]))
            return (
                "Daily business activity digest",
                body,
                rows,
                " ".join(notes)
                if notes
                else "No operational incident summaries were provided for this report.",
            )
        return (
            "Coresome business activity",
            "A production business event was recorded.",
            [("Customer", name), ("Email", email)],
            "",
        )

    def _template_variables(
        self,
        *,
        subject: str,
        event_type: str,
        category: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        intro, body, rows, note = self._content(event_type, category, payload)
        test_label = ""
        if event_type == "founder.test":
            test_label = _safe(payload.get("category_label") or "delivery verification", 240)
        return {
            "founder_notification": True,
            "subject": subject,
            "founder_intro": intro,
            "body_text": body,
            "rows": [[label, value] for label, value in rows],
            "founder_note": note,
            "admin_url": f"{self.base_url}/admin?tab=notifications",
            "test_label": test_label,
        }

    def _capture_event(
        self,
        connection: Any,
        *,
        event_key: str,
        event_type: str,
        category: str,
        customer_user_id: str | None,
        occurred_at: float,
        subject: str,
        payload: dict[str, Any],
        force: bool = False,
        force_immediate: bool = False,
        now: float | None = None,
    ) -> tuple[str, bool]:
        timestamp = self._now() if now is None else float(now)
        settings = self._settings(
            self._ensure_settings(
                connection, actor_id="founder-system", now=timestamp
            )
        )
        category_definition = CATEGORY_DEFINITIONS.get(category)
        if category in {"daily_digest", "test"} or force:
            enabled = True
            delivery_mode = "IMMEDIATE"
        else:
            configured = settings["categories"][category]
            enabled = bool(settings["enabled"] and configured["enabled"])
            delivery_mode = (
                "DIGEST"
                if configured["delivery_mode"] == "digest"
                and not (category_definition or {}).get("critical")
                else "IMMEDIATE"
            )
        if force_immediate:
            delivery_mode = "IMMEDIATE"
        status = (
            "PENDING"
            if enabled and delivery_mode == "IMMEDIATE"
            else "DIGEST_PENDING"
            if enabled
            else "SUPPRESSED"
        )
        if not enabled:
            delivery_mode = "NONE"
        event_id = f"fev-{uuid.uuid4()}"
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO founder_notification_events(
                id, event_key, event_type, category, customer_user_id,
                recipient_email, occurred_at, subject, payload_json,
                delivery_mode, status, failure_class, attempt_count,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NONE', 0, ?, ?)
            """,
            (
                event_id,
                event_key,
                event_type,
                category,
                customer_user_id,
                settings["recipient_email"],
                float(occurred_at),
                subject[:200],
                json.dumps(payload, sort_keys=True, separators=(",", ":")),
                delivery_mode,
                status,
                timestamp,
                timestamp,
            ),
        )
        row = connection.execute(
            "SELECT id FROM founder_notification_events WHERE event_key = ?",
            (event_key,),
        ).fetchone()
        if row is None:
            raise FounderNotificationError(
                500,
                "FOUNDER_EVENT_NOT_PERSISTED",
                "Founder notification event could not be persisted",
            )
        stored_id = str(row["id"])
        if not inserted.rowcount:
            return stored_id, False
        if status == "PENDING":
            self._queue_event(
                connection, stored_id, settings=settings, now=timestamp
            )
        return stored_id, True

    def _queue_event(
        self,
        connection: Any,
        event_id: str,
        *,
        settings: dict[str, Any],
        now: float,
    ) -> bool:
        row = connection.execute(
            "SELECT * FROM founder_notification_events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None or row["outbox_id"]:
            return bool(row and row["outbox_id"])
        try:
            payload = json.loads(str(row["payload_json"] or "{}"))
        except (TypeError, ValueError):
            payload = {}
        variables = self._template_variables(
            subject=str(row["subject"]),
            event_type=str(row["event_type"]),
            category=str(row["category"]),
            payload=payload,
        )
        try:
            queued = self.email.queue_conversation_email(
                connection,
                user_id=None,
                recipient_email=str(row["recipient_email"]),
                identity=FOUNDER_SENDER_IDENTITY,
                template="conversation",
                variables=variables,
                deduplication_key=f"founder:{event_id}",
                now=now,
                delivery_kind="founder",
            )
            outbox = connection.execute(
                "SELECT id, status FROM transactional_email_outbox WHERE deduplication_key = ?",
                (f"founder:{event_id}",),
            ).fetchone()
            if queued and outbox is not None:
                status = (
                    "PENDING_CREDENTIALS"
                    if str(outbox["status"]) == "PENDING_CREDENTIALS"
                    else "QUEUED"
                )
                connection.execute(
                    """
                    UPDATE founder_notification_events
                    SET outbox_id = ?, status = ?, next_attempt_at = NULL,
                        last_error = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (str(outbox["id"]), status, now, event_id),
                )
                return True
            connection.execute(
                """
                UPDATE founder_notification_events
                SET status = 'PENDING', last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                ("email_delivery_disabled", now, event_id),
            )
            return False
        except Exception as error:
            delay = max(
                30, int((self.config.get("email_delivery") or {}).get("retry_base_seconds", 120))
            )
            connection.execute(
                """
                UPDATE founder_notification_events
                SET status = 'PENDING', failure_class = 'TRANSIENT',
                    last_error = ?, next_attempt_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (_safe(error, 400), now + delay, now, event_id),
            )
            return False

    @staticmethod
    def _customer(connection: Any, user_id: str) -> dict[str, Any]:
        row = connection.execute(
            """
            SELECT u.id, u.display_name, u.email, u.created_at,
                   (
                       SELECT p.country_code FROM billing_profiles p
                       WHERE p.user_id = u.id AND p.archived_at IS NULL
                       ORDER BY p.is_default DESC, p.updated_at DESC LIMIT 1
                   ) AS billing_country
            FROM users u WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            return {}
        return {
            "id": str(row["id"]),
            "name": str(row["display_name"]),
            "email": str(row["email"]),
            "created_at": float(row["created_at"]),
            "billing_country": row["billing_country"],
        }

    @staticmethod
    def _campaign(connection: Any, campaign_id: str | None, note: str | None) -> dict[str, Any]:
        if not campaign_id:
            return {"id": None, "name": None, "internal_note": _safe(note or "", 500)}
        row = connection.execute(
            "SELECT id, name FROM promotion_campaigns WHERE id = ?",
            (campaign_id,),
        ).fetchone()
        return {
            "id": str(campaign_id),
            "name": str(row["name"]) if row is not None else str(campaign_id),
            "internal_note": _safe(note or "", 500),
        }

    def capture_registration(
        self,
        connection: Any,
        *,
        user_id: str,
        invitation: Any,
        promotion: dict[str, Any] | None,
        now: float,
    ) -> str | None:
        customer = self._customer(connection, user_id)
        if not customer:
            return None
        campaign = self._campaign(
            connection,
            invitation["campaign_id"] if invitation is not None else None,
            invitation["note"] if invitation is not None and "note" in invitation.keys() else None,
        )
        total_customers = int(
            connection.execute(
                "SELECT count(*) FROM users WHERE role = 'customer'"
            ).fetchone()[0]
        )
        redeemed_invitations = int(
            connection.execute(
                "SELECT count(*) FROM invitations WHERE used_at IS NOT NULL"
            ).fetchone()[0]
        )
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "registration_at": utc_iso(float(customer["created_at"])),
            "billing_country": customer["billing_country"],
            "acquisition_source": (
                "Founding Beta invitation"
                if campaign.get("id")
                else "Internal invitation"
            ),
            "campaign": campaign,
            "promotional_credit_usd": _usd(
                int((promotion or {}).get("credit_usd", 0) * UNITS_PER_USD)
            ),
            "total_registered_customers": total_customers,
            "total_redeemed_invitations": redeemed_invitations,
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=f"founder.customer.registration:{user_id}",
            event_type="customer.registration",
            category="customer_registration",
            customer_user_id=user_id,
            occurred_at=float(customer["created_at"]),
            subject=f"[Coresome] New customer registration — {_safe(customer['name'], 80)}",
            payload=payload,
            now=now,
        )
        return event_id

    def capture_invitation_redemption(
        self,
        connection: Any,
        *,
        user_id: str,
        invitation: Any,
        promotion: dict[str, Any],
        now: float,
    ) -> str | None:
        customer = self._customer(connection, user_id)
        if not customer:
            return None
        campaign = self._campaign(
            connection,
            invitation["campaign_id"],
            invitation["note"] if "note" in invitation.keys() else None,
        )
        redeemed_invitations = int(
            connection.execute(
                "SELECT count(*) FROM invitations WHERE used_at IS NOT NULL"
            ).fetchone()[0]
        )
        total_customers = int(
            connection.execute(
                "SELECT count(*) FROM users WHERE role = 'customer'"
            ).fetchone()[0]
        )
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "redeemed_at": utc_iso(now),
            "campaign": campaign,
            "promotional_credit_usd": str(
                promotion.get("credit_exact_usd") or "$10.00"
            ),
            "total_redeemed_invitations": redeemed_invitations,
            "total_registered_customers": total_customers,
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=(
                "founder.invitation.redemption:"
                + str(invitation["code_hash"])
            ),
            event_type="invitation.redemption",
            category="invitation_redemption",
            customer_user_id=user_id,
            occurred_at=now,
            subject=f"[Coresome] Founding Beta invitation redeemed — {_safe(customer['name'], 80)}",
            payload=payload,
            now=now,
        )
        return event_id

    @staticmethod
    def _fleet_snapshot(fleet_overview: dict[str, Any] | None) -> dict[str, int]:
        overview = fleet_overview if isinstance(fleet_overview, dict) else {}
        summary = overview.get("summary") if isinstance(overview.get("summary"), dict) else {}
        gpus = overview.get("gpus") if isinstance(overview.get("gpus"), list) else []
        total = int(summary.get("gpus_total") or len(gpus) or 0)
        states = [str(item.get("state") or "").upper() for item in gpus if isinstance(item, dict)]
        rented = int(
            summary.get("gpus_rented")
            if summary.get("gpus_rented") is not None
            else sum(state in {"RENTED", "RESERVED", "PROVISIONING", "CLEANING"} for state in states)
        )
        available = int(
            summary.get("gpus_available")
            if summary.get("gpus_available") is not None
            else sum(state in {"MINING", "AVAILABLE"} for state in states)
        )
        return {
            "total": total,
            "occupied": min(total, rented),
            "rented": min(total, rented),
            "available": max(0, available),
        }

    def capture_instance_ready(
        self,
        connection: Any,
        deployment: Any,
        *,
        customer_user_id: str,
        fleet_overview: dict[str, Any] | None,
        hourly_usd: float,
        now: float,
    ) -> str | None:
        customer = self._customer(connection, customer_user_id)
        if not customer:
            return None
        previous_ready = int(
            connection.execute(
                "SELECT count(*) FROM founder_notification_events "
                "WHERE customer_user_id = ? AND event_type = 'instance.ready'",
                (customer_user_id,),
            ).fetchone()[0]
        )
        first_instance = previous_ready == 0
        sequence = int(
            connection.execute(
                "SELECT count(*) FROM deployment_events WHERE deployment_id = ? "
                "AND kind IN ('scheduler_reserved', 'start_requested')",
                (deployment["id"],),
            ).fetchone()[0]
        )
        ready_at = (
            float(deployment["ready_at"])
            if deployment["ready_at"] is not None
            else now
        )
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "instance": {
                "id": str(deployment["id"]),
                "name": str(deployment["name"]),
                "model": str(deployment["model"]),
                "gpu_count": int(deployment["gpu_count"]),
                "template_id": str(deployment["template_id"]),
                "hourly_usd": f"${float(hourly_usd):.4f}/hour",
            },
            "first_instance": first_instance,
            "ready_at": utc_iso(ready_at),
            "fleet": self._fleet_snapshot(fleet_overview),
            "launch_sequence": sequence,
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=(
                f"founder.instance.ready:{deployment['id']}:{sequence}:{int(ready_at)}"
            ),
            event_type="instance.ready",
            category=(
                "first_instance_ready" if first_instance else "instance_launch"
            ),
            customer_user_id=customer_user_id,
            occurred_at=ready_at,
            subject=(
                f"[Coresome] First GPU instance ready — {_safe(customer['name'], 80)}"
                if first_instance
                else f"[Coresome] GPU instance launched — {_safe(deployment['name'], 100)}"
            ),
            payload=payload,
            now=now,
        )
        return event_id

    def capture_instance_terminated(
        self,
        connection: Any,
        deployment: Any,
        *,
        customer_user_id: str,
        fleet_overview: dict[str, Any] | None,
        hourly_usd: float,
        billed_usd: float,
        now: float,
    ) -> str | None:
        customer = self._customer(connection, customer_user_id)
        if not customer:
            return None
        terminated_at = (
            float(deployment["terminated_at"])
            if deployment["terminated_at"] is not None
            else now
        )
        started = (
            float(deployment["ready_at"])
            if deployment["ready_at"] is not None
            else float(deployment["created_at"])
        )
        runtime_seconds = max(0.0, terminated_at - started)
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "instance": {
                "id": str(deployment["id"]),
                "name": str(deployment["name"]),
                "model": str(deployment["model"]),
                "gpu_count": int(deployment["gpu_count"]),
                "template_id": str(deployment["template_id"]),
                "hourly_usd": f"${float(hourly_usd):.4f}/hour",
            },
            "runtime_seconds": runtime_seconds,
            "billed_usd": _usd(
                int((Decimal(str(billed_usd)) * UNITS_PER_USD).quantize(Decimal("1")))
            ),
            "terminated_at": utc_iso(terminated_at),
            "fleet": self._fleet_snapshot(fleet_overview),
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=f"founder.instance.terminated:{deployment['id']}:{int(terminated_at)}",
            event_type="instance.terminated",
            category="instance_termination",
            customer_user_id=customer_user_id,
            occurred_at=terminated_at,
            subject=f"[Coresome] Instance terminated — {_safe(deployment['name'], 100)}",
            payload=payload,
            now=now,
        )
        return event_id

    def capture_instance_failure(
        self,
        connection: Any,
        deployment: Any,
        *,
        customer_user_id: str,
        fleet_overview: dict[str, Any] | None,
        hourly_usd: float,
        now: float,
    ) -> str | None:
        customer = self._customer(connection, customer_user_id)
        if not customer:
            return None
        failed_at = now
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "instance": {
                "id": str(deployment["id"]),
                "name": str(deployment["name"]),
                "model": str(deployment["model"]),
                "gpu_count": int(deployment["gpu_count"]),
                "template_id": str(deployment["template_id"]),
                "hourly_usd": f"${float(hourly_usd):.4f}/hour",
            },
            "reason": _safe(deployment["status_reason"] or "Scheduler reported FAILED", 500),
            "failed_at": utc_iso(failed_at),
            "fleet": self._fleet_snapshot(fleet_overview),
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=f"founder.instance.failure:{deployment['id']}:{int(failed_at)}",
            event_type="instance.failure",
            category="instance_failure",
            customer_user_id=customer_user_id,
            occurred_at=failed_at,
            subject=f"[Coresome] Instance failure requires review — {_safe(deployment['name'], 100)}",
            payload=payload,
            now=now,
        )
        return event_id

    def capture_credit_exhausted(
        self,
        connection: Any,
        *,
        user_id: str,
        stopped_resource: str,
        retained_storage_gb: int,
        available_usd: str,
        hourly_usd: str,
        now: float,
    ) -> str | None:
        customer = self._customer(connection, user_id)
        if not customer:
            return None
        payload = {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "available_usd": available_usd,
            "hourly_usd": hourly_usd,
            "stopped_resource": _safe(stopped_resource, 240),
            "retained_storage_gb": max(0, int(retained_storage_gb)),
            "recorded_at": utc_iso(now),
        }
        event_id, _ = self._capture_event(
            connection,
            event_key=f"founder.credit.exhausted:{user_id}:{int(now)}",
            event_type="credit.exhausted",
            category="credit_exhausted",
            customer_user_id=user_id,
            occurred_at=now,
            subject=f"[Coresome] Customer credit exhausted — {_safe(customer['name'], 80)}",
            payload=payload,
            now=now,
        )
        return event_id

    def _cumulative_spending(self, connection: Any, user_id: str) -> str:
        payments = connection.execute(
            """
            SELECT checkout_currency AS currency,
                   COALESCE(SUM(checkout_total_minor), 0) AS minor
            FROM payment_orders
            WHERE user_id = ? AND completed_at IS NOT NULL
            GROUP BY checkout_currency
            """,
            (user_id,),
        ).fetchall()
        refunds = connection.execute(
            """
            SELECT r.currency, COALESCE(SUM(r.amount_minor), 0) AS minor
            FROM payment_refunds r JOIN payment_orders o ON o.id = r.payment_order_id
            WHERE o.user_id = ? AND r.status = 'COMPLETED'
            GROUP BY r.currency
            """,
            (user_id,),
        ).fetchall()
        chargebacks = connection.execute(
            """
            SELECT d.currency, COALESCE(SUM(d.amount_minor), 0) AS minor
            FROM payment_disputes d JOIN payment_orders o ON o.id = d.payment_order_id
            WHERE o.user_id = ? AND d.status = 'lost'
            GROUP BY d.currency
            """,
            (user_id,),
        ).fetchall()
        net = {str(row["currency"]).upper(): int(row["minor"] or 0) for row in payments}
        for row in refunds:
            currency = str(row["currency"]).upper()
            net[currency] = net.get(currency, 0) - int(row["minor"] or 0)
        for row in chargebacks:
            currency = str(row["currency"]).upper()
            net[currency] = net.get(currency, 0) - int(row["minor"] or 0)
        return ", ".join(
            _minor(value, currency) for currency, value in sorted(net.items())
        ) or "0.00 USD"

    def capture_verified_payment(self, order_id: str, *, now: float | None = None) -> str | None:
        timestamp = self._now() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                order = connection.execute(
                    """
                    SELECT o.*, u.display_name, u.email
                    FROM payment_orders o JOIN users u ON u.id = o.user_id
                    WHERE o.id = ?
                    """,
                    (order_id,),
                ).fetchone()
                if order is None or order["completed_at"] is None:
                    return None
                purchase = connection.execute(
                    "SELECT id FROM real_credit_ledger WHERE reference_type='payment_order' "
                    "AND reference_id=? AND entry_type='CREDIT_PURCHASE'",
                    (order_id,),
                ).fetchone()
                if purchase is None:
                    return None
                try:
                    billing = json.loads(str(order["billing_snapshot_json"] or "{}"))
                except (TypeError, ValueError):
                    billing = {}
                invoice = connection.execute(
                    "SELECT external_number, status FROM invoice_records WHERE payment_order_id = ?",
                    (order_id,),
                ).fetchone()
                prior = int(
                    connection.execute(
                        "SELECT count(*) FROM payment_orders WHERE user_id = ? "
                        "AND completed_at IS NOT NULL AND id <> ?",
                        (order["user_id"], order_id),
                    ).fetchone()[0]
                )
                balance = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units),0) FROM real_credit_ledger WHERE user_id = ?",
                        (order["user_id"],),
                    ).fetchone()[0]
                    or 0
                )
                credits = str(
                    (Decimal(int(order["requested_credit_minor"])) / Decimal(100)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                )
                payment_amount = str(
                    (Decimal(int(order["checkout_total_minor"])) / Decimal(100)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                )
                first = prior == 0
                exchange = None
                if str(order["checkout_currency"]).upper() != "USD" and order["fx_rate_decimal"]:
                    exchange = (
                        f"{order['fx_rate_decimal']} "
                        f"{(order['checkout_currency'])} per USD"
                        + (
                            f" (published {order['fx_publication_date']})"
                            if order["fx_publication_date"]
                            else ""
                        )
                    )
                payload = {
                    "customer": {
                        "id": str(order["user_id"]),
                        "name": str(order["display_name"]),
                        "email": str(order["email"]),
                    },
                    "first_purchase": first,
                    "billing_country": billing.get("country_code"),
                    "credits_purchased_usd": f"${credits}",
                    "payment_amount": payment_amount,
                    "payment_currency": str(order["checkout_currency"]),
                    "exchange_rate": exchange,
                    "payment_reference": str(order["merchant_reference"]),
                    "paid_credit_balance_usd": _usd(balance),
                    "invoice_number": invoice["external_number"] if invoice is not None else None,
                    "invoice_status": invoice["status"] if invoice is not None else "NOT_CREATED",
                    "payment_at": utc_iso(float(order["completed_at"])),
                    "cumulative_spending": self._cumulative_spending(
                        connection, str(order["user_id"])
                    ),
                }
                subject = (
                    f"[Coresome] New paying customer — ${credits}"
                    if first
                    else f"[Coresome] New payment received — ${credits}"
                )
                event_id, _ = self._capture_event(
                    connection,
                    event_key=f"founder.payment.completed:{order_id}",
                    event_type="payment.completed",
                    category="real_payment",
                    customer_user_id=str(order["user_id"]),
                    occurred_at=float(order["completed_at"]),
                    subject=subject,
                    payload=payload,
                    now=timestamp,
                )
                return event_id
        finally:
            connection.close()

    def _scan_derived_events(self, connection: Any, *, now: float) -> int:
        created = 0
        refunds = connection.execute(
            """
            SELECT r.*, o.user_id, o.merchant_reference,
                   u.display_name, u.email
            FROM payment_refunds r
            JOIN payment_orders o ON o.id = r.payment_order_id
            JOIN users u ON u.id = o.user_id
            WHERE r.status = 'COMPLETED'
              AND NOT EXISTS (
                  SELECT 1 FROM founder_notification_events e
                  WHERE e.event_key = 'founder.payment.refund:' || r.id
              )
            ORDER BY r.updated_at ASC LIMIT 100
            """
        ).fetchall()
        for row in refunds:
            total_minor = int(
                connection.execute(
                    "SELECT COALESCE(SUM(amount_minor),0) FROM payment_refunds "
                    "WHERE payment_order_id = ? AND status = 'COMPLETED'",
                    (row["payment_order_id"],),
                ).fetchone()[0]
                or 0
            )
            payload = {
                "customer": {
                    "id": str(row["user_id"]),
                    "name": str(row["display_name"]),
                    "email": str(row["email"]),
                },
                "amount": f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f}",
                "currency": str(row["currency"]),
                "payment_reference": str(row["merchant_reference"]),
                "total_refunded": f"{Decimal(total_minor) / Decimal(100):.2f}",
                "reason": _safe(row["reason"], 300),
                "recorded_at": utc_iso(float(row["updated_at"])),
            }
            _, inserted = self._capture_event(
                connection,
                event_key=f"founder.payment.refund:{row['id']}",
                event_type="payment.refund",
                category="refunds",
                customer_user_id=str(row["user_id"]),
                occurred_at=float(row["updated_at"]),
                subject=(
                    "[Coresome] Confirmed refund — "
                    f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f} {row['currency']}"
                ),
                payload=payload,
                now=now,
            )
            created += int(inserted)

        disputes = connection.execute(
            """
            SELECT d.*, o.user_id, o.merchant_reference,
                   u.display_name, u.email
            FROM payment_disputes d
            JOIN payment_orders o ON o.id = d.payment_order_id
            JOIN users u ON u.id = o.user_id
            WHERE NOT EXISTS (
                SELECT 1 FROM founder_notification_events e
                WHERE e.event_key = 'founder.payment.dispute:' || d.id
            ) ORDER BY d.updated_at ASC LIMIT 100
            """
        ).fetchall()
        for row in disputes:
            payload = {
                "customer": {
                    "id": str(row["user_id"]),
                    "name": str(row["display_name"]),
                    "email": str(row["email"]),
                },
                "amount": f"{Decimal(int(row['amount_minor'])) / Decimal(100):.2f}",
                "currency": str(row["currency"]),
                "payment_reference": str(row["merchant_reference"]),
                "status": str(row["status"]),
                "reason": _safe(row["reason"], 300),
                "recorded_at": utc_iso(float(row["updated_at"])),
            }
            _, inserted = self._capture_event(
                connection,
                event_key=f"founder.payment.dispute:{row['id']}",
                event_type="payment.dispute",
                category="disputes",
                customer_user_id=str(row["user_id"]),
                occurred_at=float(row["updated_at"]),
                subject=f"[Coresome] Payment dispute opened — {_safe(row['display_name'], 80)}",
                payload=payload,
                now=now,
            )
            created += int(inserted)
            if str(row["status"]).lower() == "lost":
                _, inserted = self._capture_event(
                    connection,
                    event_key=f"founder.payment.chargeback:{row['id']}",
                    event_type="payment.chargeback",
                    category="disputes",
                    customer_user_id=str(row["user_id"]),
                    occurred_at=float(row["updated_at"]),
                    subject=f"[Coresome] Chargeback recorded — {_safe(row['display_name'], 80)}",
                    payload=payload,
                    now=now,
                )
                created += int(inserted)

        invoices = connection.execute(
            """
            SELECT i.*, o.user_id, o.merchant_reference,
                   u.display_name, u.email
            FROM invoice_records i
            JOIN payment_orders o ON o.id = i.payment_order_id
            JOIN users u ON u.id = i.user_id
            WHERE (i.status IN ('FAILED', 'AMBIGUOUS')
                   OR i.pdf_status = 'FAILED')
              AND (
                  NOT EXISTS (
                      SELECT 1 FROM founder_notification_events e
                      WHERE e.event_key = 'founder.invoice.issue:' || i.id || ':' || i.status
                  ) OR NOT EXISTS (
                      SELECT 1 FROM founder_notification_events e
                      WHERE e.event_key = 'founder.invoice.pdf:' || i.id
                  )
              )
            ORDER BY i.updated_at ASC LIMIT 100
            """
        ).fetchall()
        for row in invoices:
            base = {
                "customer": {
                    "id": str(row["user_id"]),
                    "name": str(row["display_name"]),
                    "email": str(row["email"]),
                },
                "invoice_number": row["external_number"],
                "order_reference": str(row["merchant_reference"]),
                "invoice_status": str(row["status"]),
                "pdf_status": str(row["pdf_status"]),
                "attempt_count": int(row["attempt_count"] or 0),
                "recorded_at": utc_iso(float(row["updated_at"])),
            }
            if str(row["status"]) in {"FAILED", "AMBIGUOUS"}:
                payload = {
                    **base,
                    "error": _safe(row["last_error"] or "Invoice processing failed", 400),
                }
                _, inserted = self._capture_event(
                    connection,
                    event_key=f"founder.invoice.issue:{row['id']}:{row['status']}",
                    event_type="invoice.issuance.failure",
                    category="invoice_issuance_failure",
                    customer_user_id=str(row["user_id"]),
                    occurred_at=float(row["updated_at"]),
                    subject=f"[Coresome] Invoice issuance failed — {_safe(row['merchant_reference'], 100)}",
                    payload=payload,
                    now=now,
                )
                created += int(inserted)
            if str(row["pdf_status"]) == "FAILED":
                payload = {
                    **base,
                    "error": _safe(row["pdf_last_error"] or "Invoice PDF retrieval failed", 400),
                    "attempt_count": int(row["pdf_attempt_count"] or 0),
                }
                _, inserted = self._capture_event(
                    connection,
                    event_key=f"founder.invoice.pdf:{row['id']}",
                    event_type="invoice.pdf.failure",
                    category="invoice_pdf_failure",
                    customer_user_id=str(row["user_id"]),
                    occurred_at=float(row["pdf_next_attempt_at"] or now),
                    subject=f"[Coresome] Invoice PDF retrieval failed — {_safe(row['external_number'] or row['merchant_reference'], 100)}",
                    payload=payload,
                    now=now,
                )
                created += int(inserted)

        raw_outbox = connection.execute(
            """
            SELECT * FROM transactional_email_outbox
            WHERE template = 'invoice_delivery'
              AND status IN ('FAILED', 'DELIVERY_UNCERTAIN')
            ORDER BY updated_at ASC LIMIT 100
            """
        ).fetchall()
        email_failures: list[dict[str, Any]] = []
        for outbox_row in raw_outbox:
            event_key = f"founder.invoice.email:{outbox_row['id']}"
            if connection.execute(
                "SELECT 1 FROM founder_notification_events WHERE event_key = ?",
                (event_key,),
            ).fetchone() is not None:
                continue
            try:
                variables = json.loads(str(outbox_row["variables_json"] or "{}"))
            except (TypeError, ValueError):
                variables = {}
            invoice_id = str(variables.get("invoice_id") or "")
            if not invoice_id:
                continue
            joined = connection.execute(
                """
                SELECT i.id AS invoice_id, i.user_id, i.external_number,
                       i.status AS invoice_status, o.merchant_reference,
                       u.display_name, u.email
                FROM invoice_records i
                JOIN payment_orders o ON o.id = i.payment_order_id
                JOIN users u ON u.id = i.user_id
                WHERE i.id = ?
                """,
                (invoice_id,),
            ).fetchone()
            if joined is None:
                continue
            email_failures.append(
                {
                    "id": str(outbox_row["id"]),
                    "status": str(outbox_row["status"]),
                    "last_error": outbox_row["last_error"],
                    "attempt_count": int(outbox_row["attempt_count"] or 0),
                    "updated_at": outbox_row["updated_at"],
                    **dict(joined),
                }
            )
        for row in email_failures:
            delivery_id = str(row["id"])
            user_id = str(row["user_id"])
            display_name = str(row["display_name"])
            email_address = str(row["email"])
            merchant_reference = str(row["merchant_reference"])
            invoice_number = row.get("external_number")
            invoice_status = str(row.get("invoice_status") or "")
            error_text = row.get("last_error")
            attempt_count = row.get("attempt_count")
            updated_at = row.get("updated_at")
            payload = {
                "customer": {"id": user_id, "name": display_name, "email": email_address},
                "invoice_number": invoice_number,
                "order_reference": merchant_reference,
                "invoice_status": invoice_status,
                "pdf_status": "AVAILABLE",
                "error": _safe(error_text or "Customer invoice delivery failed", 400),
                "attempt_count": int(attempt_count or 0),
                "recorded_at": utc_iso(float(updated_at or now)),
            }
            _, inserted = self._capture_event(
                connection,
                event_key=f"founder.invoice.email:{delivery_id}",
                event_type="invoice.email.failure",
                category="invoice_email_failure",
                customer_user_id=user_id,
                occurred_at=float(updated_at or now),
                subject=f"[Coresome] Customer invoice email failed — {_safe(invoice_number or merchant_reference, 100)}",
                payload=payload,
                now=now,
            )
            created += int(inserted)
        return created

    def _flush_pending(self, connection: Any, *, settings: dict[str, Any], now: float) -> int:
        rows = connection.execute(
            """
            SELECT id FROM founder_notification_events
            WHERE status = 'PENDING' AND outbox_id IS NULL
              AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
            ORDER BY occurred_at ASC LIMIT 50
            """,
            (now,),
        ).fetchall()
        queued = 0
        for row in rows:
            queued += int(
                self._queue_event(
                    connection, str(row["id"]), settings=settings, now=now
                )
            )
        return queued

    def _relay_founder_messages(self, connection: Any, *, now: float) -> dict[str, int]:
        """Submit alerts-identity founder mail to the existing Rig 2 monitor relay."""
        if self._submit_relay is None or self._relay_status is None:
            return {"submitted": 0, "statuses_polled": 0}
        if self.email.available(FOUNDER_SENDER_IDENTITY):
            return {"submitted": 0, "statuses_polled": 0}
        rows = connection.execute(
            """
            SELECT * FROM transactional_email_outbox
            WHERE identity = 'alerts' AND delivery_kind = 'founder'
              AND 
              (
                  status = 'PENDING_CREDENTIALS'
                  OR (status = 'QUEUED' AND last_error IS NULL)
              )
            ORDER BY created_at ASC LIMIT 50
            """
        ).fetchall()
        submitted = 0
        if rows:
            from .transactional_email import render_template

            messages: list[dict[str, Any]] = []
            for row in rows:
                try:
                    variables = json.loads(str(row["variables_json"] or "{}"))
                except (TypeError, ValueError):
                    variables = {}
                rendered = render_template(
                    str(row["template"]),
                    variables,
                    base_url=self.base_url,
                )
                messages.append(
                    {
                        "id": str(row["id"]),
                        "event_id": str(row["deduplication_key"]).removeprefix("founder:"),
                        "recipient_email": str(row["recipient_email"]),
                        "subject": rendered.subject,
                        "text_body": rendered.text,
                        "html_body": rendered.html,
                        "message_id": str(row["message_id"]),
                    }
                )
            try:
                result = self._submit_relay(messages)
                accepted = (
                    int(result.get("accepted") or 0)
                    if isinstance(result, dict)
                    else len(messages)
                )
                if accepted == len(messages):
                    for row in rows:
                        connection.execute(
                            """
                            UPDATE transactional_email_outbox
                            SET status = 'QUEUED', next_attempt_at = NULL,
                                locked_until = NULL,
                                last_error = 'REMOTE_RELAY_QUEUED', updated_at = ?
                            WHERE id = ?
                            """,
                            (now, row["id"]),
                        )
                    submitted = accepted
                else:
                    for row in rows:
                        connection.execute(
                            """
                            UPDATE transactional_email_outbox
                            SET last_error = 'REMOTE_RELAY_PARTIAL', updated_at = ?
                            WHERE id = ?
                            """,
                            (now, row["id"]),
                        )
            except Exception as error:
                for row in rows:
                    connection.execute(
                        """
                        UPDATE transactional_email_outbox
                        SET last_error = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (_safe("REMOTE_RELAY_UNAVAILABLE: " + str(error), 300), now, row["id"]),
                    )
        relayed = connection.execute(
            """
            SELECT id FROM transactional_email_outbox
            WHERE identity = 'alerts' AND delivery_kind = 'founder'
              AND status IN ('QUEUED', 'FAILED')
            ORDER BY updated_at DESC LIMIT 200
            """
        ).fetchall()
        ids = [str(row["id"]) for row in relayed]
        polled = 0
        if ids:
            try:
                statuses = self._relay_status(ids)
            except Exception:
                statuses = []
            for outcome in statuses:
                if not isinstance(outcome, dict):
                    continue
                message_id = str(outcome.get("id") or "")
                status = str(outcome.get("status") or "")
                attempts = int(outcome.get("attempts") or 0)
                delivered_at = outcome.get("delivered_at")
                if status == "delivered":
                    connection.execute(
                        """
                        UPDATE transactional_email_outbox
                        SET status = 'SENT', variables_json = '{}',
                            attempt_count = ?, locked_until = NULL,
                            next_attempt_at = NULL, last_error = NULL,
                            message_id = COALESCE(NULLIF(?, ''), message_id),
                            updated_at = ?, sent_at = ?
                        WHERE id = ? AND identity = 'alerts'
                          AND delivery_kind = 'founder'
                        """,
                        (
                            max(1, attempts),
                            str(outcome.get("message_id") or ""),
                            now,
                            float(delivered_at or now),
                            message_id,
                        ),
                    )
                elif status in {"failed", "failed_permanent"}:
                    error = _safe(
                        outcome.get("last_error") or "Relay delivery failed", 400
                    )
                    if status == "failed_permanent":
                        error = "PERMANENT_FAILURE: " + error
                    connection.execute(
                        """
                        UPDATE transactional_email_outbox
                        SET status = 'FAILED', attempt_count = ?,
                            locked_until = NULL, next_attempt_at = ?,
                            last_error = ?, updated_at = ?
                        WHERE id = ? AND identity = 'alerts'
                          AND delivery_kind = 'founder' AND status <> 'SENT'
                        """,
                        (
                            max(1, attempts),
                            outcome.get("next_attempt_at"),
                            error,
                            now,
                            message_id,
                        ),
                    )
                elif status in {"pending", "queued"}:
                    connection.execute(
                        """
                        UPDATE transactional_email_outbox
                        SET status = 'QUEUED', attempt_count = ?,
                            locked_until = NULL, updated_at = ?
                        WHERE id = ? AND identity = 'alerts'
                          AND delivery_kind = 'founder' AND status <> 'SENT'
                        """,
                        (attempts, now, message_id),
                    )
                polled += 1
        return {"submitted": submitted, "statuses_polled": polled}

    def prepare_due(
        self,
        *,
        now: float | None = None,
        fleet_overview: dict[str, Any] | None = None,
        operational_context: dict[str, Any] | None = None,
        operational_context_provider: Callable[[], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                settings = self._settings(
                    self._ensure_settings(
                        connection, actor_id="founder-system", now=timestamp
                    )
                )
                derived = self._scan_derived_events(connection, now=timestamp)
                digest_created = self._maybe_schedule_digest(
                    connection,
                    settings=settings,
                    now=timestamp,
                    fleet_overview=fleet_overview or {},
                    operational_context=operational_context or {},
                    operational_context_provider=operational_context_provider,
                )
                queued = self._flush_pending(
                    connection, settings=settings, now=timestamp
                )
                relayed = self._relay_founder_messages(
                    connection, now=timestamp
                )
                return {
                    "derived_events": derived,
                    "digest_created": int(digest_created),
                    "queued": queued,
                    "relayed": relayed["submitted"],
                    "relay_statuses": relayed["statuses_polled"],
                }
        finally:
            connection.close()

    def sync_delivery_statuses(self, *, now: float | None = None) -> dict[str, int]:
        timestamp = self._now() if now is None else float(now)
        connection = self.database.connect()
        updated = 0
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT e.id, o.status, o.attempt_count, o.message_id,
                           o.last_error, o.next_attempt_at, o.sent_at
                    FROM founder_notification_events e
                    JOIN transactional_email_outbox o ON o.id = e.outbox_id
                    WHERE e.outbox_id IS NOT NULL
                    """
                ).fetchall()
                for row in rows:
                    outbox_status = str(row["status"])
                    error = str(row["last_error"] or "") or None
                    if outbox_status == "SENT":
                        status = "SENT"
                        failure_class = "NONE"
                    elif outbox_status == "FAILED":
                        permanent = bool(
                            error and error.startswith("PERMANENT_FAILURE:")
                        ) or row["next_attempt_at"] is None
                        status = "FAILED_PERMANENT" if permanent else "FAILED"
                        failure_class = "PERMANENT" if permanent else "TRANSIENT"
                    elif outbox_status == "DELIVERY_UNCERTAIN":
                        status = "FAILED_UNCERTAIN"
                        failure_class = "UNCERTAIN"
                    elif outbox_status == "CANCELLED":
                        status = "CANCELLED"
                        failure_class = "PERMANENT"
                    elif outbox_status == "PENDING_CREDENTIALS":
                        status = "PENDING_CREDENTIALS"
                        failure_class = "NONE"
                    else:
                        status = "QUEUED"
                        failure_class = "NONE"
                    updated += int(
                        connection.execute(
                            """
                            UPDATE founder_notification_events
                            SET status = ?, failure_class = ?, attempt_count = ?,
                                message_id = ?, last_error = ?, next_attempt_at = ?,
                                sent_at = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                status,
                                failure_class,
                                int(row["attempt_count"] or 0),
                                row["message_id"],
                                error,
                                row["next_attempt_at"],
                                row["sent_at"],
                                timestamp,
                                row["id"],
                            ),
                        ).rowcount
                    )
        finally:
            connection.close()
        return {"synchronized": updated}

    def _maybe_schedule_digest(
        self,
        connection: Any,
        *,
        settings: dict[str, Any],
        now: float,
        fleet_overview: dict[str, Any],
        operational_context: dict[str, Any],
        operational_context_provider: Callable[[], dict[str, Any]] | None = None,
    ) -> bool:
        if not settings["enabled"] or not settings["digest_enabled"]:
            return False
        zone = ZoneInfo(settings["digest_timezone"])
        local_now = datetime.fromtimestamp(now, tz=timezone.utc).astimezone(zone)
        hour, minute = (int(part) for part in settings["digest_time"].split(":"))
        scheduled = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if local_now < scheduled:
            return False
        local_date = local_now.date()
        event_key = f"founder.digest:{settings['digest_timezone']}:{local_date.isoformat()}"
        if connection.execute(
            "SELECT 1 FROM founder_notification_events WHERE event_key = ?",
            (event_key,),
        ).fetchone() is not None:
            return False
        if not operational_context and operational_context_provider is not None:
            try:
                supplied = operational_context_provider()
                if isinstance(supplied, dict):
                    operational_context = supplied
            except Exception:
                operational_context = {}
        previous_date = local_date - timedelta(days=1)
        period_start = datetime.combine(
            previous_date, datetime_time.min, tzinfo=zone
        ).timestamp()
        period_end = datetime.combine(
            local_date, datetime_time.min, tzinfo=zone
        ).timestamp()
        report = self._digest_report(
            connection,
            period_start=period_start,
            period_end=period_end,
            period_label=previous_date.strftime("%Y-%m-%d"),
            local_date=local_date,
            timezone_name=settings["digest_timezone"],
            fleet_overview=fleet_overview,
            operational_context=operational_context,
            now=now,
        )
        subject = f"[Coresome] Daily business digest — {previous_date.strftime('%d %b %Y')}"
        event_id, inserted = self._capture_event(
            connection,
            event_key=event_key,
            event_type="daily.digest",
            category="daily_digest",
            customer_user_id=None,
            occurred_at=now,
            subject=subject,
            payload={"test": False, "report": report},
            force=True,
            force_immediate=True,
            now=now,
        )
        if inserted:
            connection.execute(
                """
                UPDATE founder_notification_events
                SET status = 'DIGESTED', digest_event_id = ?, updated_at = ?
                WHERE delivery_mode = 'DIGEST' AND status = 'DIGEST_PENDING'
                  AND occurred_at < ? AND digest_event_id IS NULL
                """,
                (event_id, now, period_end),
            )
        return inserted

    def retry_event(
        self, event_id: str, *, actor_id: str, now: float | None = None
    ) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT e.*, o.status AS outbox_status
                    FROM founder_notification_events e
                    LEFT JOIN transactional_email_outbox o ON o.id = e.outbox_id
                    WHERE e.id = ?
                    """,
                    (event_id,),
                ).fetchone()
                if row is None:
                    raise FounderNotificationError(
                        404, "FOUNDER_NOTIFICATION_NOT_FOUND", "Founder notification not found"
                    )
                if row["outbox_id"]:
                    if str(row["outbox_status"] or "") not in {
                        "FAILED",
                        "PENDING_CREDENTIALS",
                    }:
                        raise FounderNotificationError(
                            409,
                            "FOUNDER_NOTIFICATION_NOT_RETRYABLE",
                            "Only failed or credential-pending messages can be retried automatically",
                        )
                    available = self.email.available(FOUNDER_SENDER_IDENTITY)
                    connection.execute(
                        """
                        UPDATE transactional_email_outbox
                        SET status = ?, next_attempt_at = ?, locked_until = NULL,
                            last_error = NULL, updated_at = ?
                        WHERE id = ? AND status IN ('FAILED', 'PENDING_CREDENTIALS')
                        """,
                        (
                            "QUEUED" if available else "PENDING_CREDENTIALS",
                            timestamp if available else None,
                            timestamp,
                            row["outbox_id"],
                        ),
                    )
                elif row["status"] not in {"PENDING", "FAILED", "PENDING_CREDENTIALS"}:
                    raise FounderNotificationError(
                        409,
                        "FOUNDER_NOTIFICATION_NOT_RETRYABLE",
                        "This notification cannot be retried automatically",
                    )
                settings = self._settings(
                    self._ensure_settings(
                        connection, actor_id=actor_id, now=timestamp
                    )
                )
                if not row["outbox_id"]:
                    self._queue_event(
                        connection, event_id, settings=settings, now=timestamp
                    )
                connection.execute(
                    """
                    UPDATE founder_notification_events
                    SET status = ?, failure_class = 'NONE', next_attempt_at = ?,
                        last_error = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        "QUEUED" if self.email.available(FOUNDER_SENDER_IDENTITY) else "PENDING_CREDENTIALS",
                        timestamp,
                        timestamp,
                        event_id,
                    ),
                )
                updated = connection.execute(
                    "SELECT * FROM founder_notification_events WHERE id = ?",
                    (event_id,),
                ).fetchone()
                return self._event_public(updated)
        finally:
            connection.close()

    def queue_test(
        self,
        *,
        category: str = "delivery",
        actor_id: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        selected = category if category in CATEGORY_DEFINITIONS else "delivery"
        label = (
            CATEGORY_DEFINITIONS[selected]["label"]
            if selected in CATEGORY_DEFINITIONS
            else "Founder notification delivery verification"
        )
        sample = self._sample_payload(selected)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                settings = self._settings(
                    self._ensure_settings(
                        connection, actor_id=actor_id, now=timestamp
                    )
                )
                sample["test"] = True
                sample["category_label"] = label
                sample["recipient"] = settings["recipient_email"]
                event_id, _ = self._capture_event(
                    connection,
                    event_key=f"founder.test:{uuid.uuid4()}",
                    event_type="founder.test",
                    category="test",
                    customer_user_id=None,
                    occurred_at=timestamp,
                    subject=f"[Coresome][TEST] Founder notification — {label}",
                    payload=sample,
                    force=True,
                    force_immediate=True,
                    now=timestamp,
                )
                row = connection.execute(
                    "SELECT * FROM founder_notification_events WHERE id = ?",
                    (event_id,),
                ).fetchone()
                return self._event_public(row)
        finally:
            connection.close()

    def _sample_payload(self, category: str) -> dict[str, Any]:
        customer = {"id": "sample-customer", "name": "Sample Customer", "email": "sample.customer@example.test"}
        base = {
            "customer": customer,
            "registration_at": "2026-12-25T08:15:00Z",
            "redeemed_at": "2026-12-25T08:20:00Z",
            "billing_country": "RO",
            "acquisition_source": "Founding Beta invitation",
            "campaign": {"id": FOUNDING_BETA_CAMPAIGN_ID, "name": "Coresome Founding Beta", "internal_note": "Sample internal note"},
            "promotional_credit_usd": "$10.00",
            "total_registered_customers": 42,
            "total_redeemed_invitations": 37,
            "instance": {"id": "sample-instance", "name": "Sample ML run", "model": "NVIDIA GeForce RTX 4090", "gpu_count": 1, "template_id": "pytorch-cuda", "hourly_usd": "$0.3500/hour"},
            "first_instance": category == "first_instance_ready",
            "ready_at": "2026-12-25T08:30:00Z",
            "fleet": {"total": 20, "occupied": 3, "rented": 3, "available": 17},
            "first_purchase": category == "real_payment",
            "credits_purchased_usd": "$10.00",
            "payment_amount": "50.88",
            "payment_currency": "RON",
            "exchange_rate": "5.0880 RON per USD (published 2026-12-25)",
            "payment_reference": "COR-SAMPLE-0001",
            "paid_credit_balance_usd": "$10.00",
            "invoice_number": None,
            "invoice_status": "PENDING_FISCAL_REVIEW",
            "payment_at": "2026-12-25T08:45:00Z",
            "cumulative_spending": "50.88 RON",
            "amount": "10.00",
            "currency": "USD",
            "total_refunded": "10.00",
            "reason": "Sample provider reason",
            "status": "under_review",
            "recorded_at": "2026-12-25T08:50:00Z",
            "pdf_status": "FAILED",
            "order_reference": "COR-SAMPLE-0001",
            "error": "Sample provider failure for template preview",
            "attempt_count": 2,
            "available_usd": "$0.00",
            "hourly_usd": "$0.3500/hour",
            "stopped_resource": "Sample ML run",
            "retained_storage_gb": 20,
        }
        if category == "daily_digest":
            base = {
                "test": False,
                "report": {
                    "period_label": "2026-12-24",
                    "previous_day": {
                        "registrations": 3,
                        "new_paying_customers": 1,
                        "cash_totals": [{"currency": "USD", "gross": "10.00", "net": "10.00"}],
                        "purchased_credit_usd": "$10.00",
                        "paid_usage_consumed_usd": "$1.25",
                        "promo_granted_usd": "$10.00",
                        "promo_consumed_usd": "$0.75",
                        "administrative_adjustments_usd": "$0.00",
                        "gpu_hours": 5.5,
                        "fleet_utilization_percent": 27.5,
                        "active_instances_at_end": 2,
                        "gpu_utilization_by_model": {"NVIDIA GeForce RTX 4090": 10.0},
                    },
                    "cumulative": {
                        "registrations": 42,
                        "new_paying_customers": 5,
                        "gpu_hours": 125.0,
                        "fleet_utilization_percent": 31.0,
                        "active_instances_now": 2,
                    },
                    "founding_beta": {
                        "invitations_generated": 100,
                        "invitations_redeemed": 37,
                        "registered_beta_customers": 35,
                        "customers_launched": 18,
                        "customers_purchased": 5,
                    },
                    "operational_incidents": [],
                    "unresolved_financial_errors": {"payment_webhooks": 0, "invoices": 0, "invoice_emails": 0},
                },
            }
        elif category in {
            "invoice_issuance_failure",
            "invoice_pdf_failure",
            "invoice_email_failure",
        }:
            base["invoice_status"] = "FAILED"
            base["pdf_status"] = "FAILED"
        elif category == "real_payment":
            base["invoice_status"] = "PENDING_FISCAL_REVIEW"
            base["pdf_status"] = "PENDING"
            base["invoice_number"] = None
        return base

    def preview_templates(self, *, now: float | None = None) -> list[dict[str, Any]]:
        timestamp = self._now() if now is None else float(now)
        templates: list[dict[str, Any]] = []
        for category, definition in CATEGORY_DEFINITIONS.items():
            payload = self._sample_payload(category)
            event_type = self._event_type_for_category(category)
            subject = self._preview_subject(category, payload)
            variables = self._template_variables(
                subject=subject,
                event_type=event_type,
                category=category,
                payload=payload,
            )
            from .transactional_email import render_template

            rendered = render_template(
                "conversation", variables, base_url=self.base_url
            )
            templates.append(
                {
                    "category": category,
                    "label": definition["label"],
                    "description": definition["description"],
                    "critical": definition["critical"],
                    "default_enabled": definition["default_enabled"],
                    "subject": rendered.subject,
                    "text": rendered.text,
                    "html": rendered.html,
                    "rows": variables["rows"],
                }
            )
        digest_payload = self._sample_payload("daily_digest")["report"]
        digest_variables = self._template_variables(
            subject="[Coresome] Daily business digest — 24 Dec 2026",
            event_type="daily.digest",
            category="daily_digest",
            payload={"report": digest_payload},
        )
        from .transactional_email import render_template

        rendered = render_template(
            "conversation", digest_variables, base_url=self.base_url
        )
        templates.append(
            {
                "category": "daily_digest",
                "label": "Daily founder digest",
                "description": "Optional daily business activity report",
                "critical": False,
                "default_enabled": True,
                "subject": rendered.subject,
                "text": rendered.text,
            "html": rendered.html,
                "rows": digest_variables["rows"],
            }
        )
        return templates

    @staticmethod
    def _event_type_for_category(category: str) -> str:
        return {
            "customer_registration": "customer.registration",
            "invitation_redemption": "invitation.redemption",
            "first_instance_ready": "instance.ready",
            "instance_launch": "instance.ready",
            "instance_termination": "instance.terminated",
            "real_payment": "payment.completed",
            "refunds": "payment.refund",
            "disputes": "payment.dispute",
            "invoice_issuance_failure": "invoice.issuance.failure",
            "invoice_pdf_failure": "invoice.pdf.failure",
            "invoice_email_failure": "invoice.email.failure",
            "credit_exhausted": "credit.exhausted",
            "instance_failure": "instance.failure",
        }[category]

    @staticmethod
    def _preview_subject(category: str, payload: dict[str, Any]) -> str:
        subjects = {
            "customer_registration": "[Coresome] New customer registration — Sample Customer",
            "invitation_redemption": "[Coresome] Founding Beta invitation redeemed — Sample Customer",
            "first_instance_ready": "[Coresome] First GPU instance ready — Sample Customer",
            "instance_launch": "[Coresome] GPU instance launched — Sample ML run",
            "instance_termination": "[Coresome] Instance terminated — Sample ML run",
            "real_payment": "[Coresome] New paying customer — $10.00",
            "refunds": "[Coresome] Confirmed refund — 10.00 USD",
            "disputes": "[Coresome] Payment dispute opened — Sample Customer",
            "invoice_issuance_failure": "[Coresome] Invoice issuance failed — COR-SAMPLE-0001",
            "invoice_pdf_failure": "[Coresome] Invoice PDF retrieval failed — COR-SAMPLE-0001",
            "invoice_email_failure": "[Coresome] Customer invoice email failed — COR-SAMPLE-0001",
            "credit_exhausted": "[Coresome] Customer credit exhausted — Sample Customer",
            "instance_failure": "[Coresome] Instance failure requires review — Sample ML run",
        }
        return subjects[category]

    def _event_public(self, row: Any) -> dict[str, Any]:
        try:
            payload = json.loads(str(row["payload_json"] or "{}"))
        except (TypeError, ValueError):
            payload = {}
        intro, body, rows, note = self._content(
            str(row["event_type"]), str(row["category"]), payload
        )
        return {
            "id": str(row["id"]),
            "event_key": str(row["event_key"]),
            "event_type": str(row["event_type"]),
            "category": str(row["category"]),
            "recipient_email": str(row["recipient_email"]),
            "occurred_at": utc_iso(float(row["occurred_at"])),
            "subject": str(row["subject"]),
            "delivery_mode": str(row["delivery_mode"]).lower(),
            "status": str(row["status"]),
            "failure_class": str(row["failure_class"] or "NONE"),
            "attempt_count": int(row["attempt_count"] or 0),
            "retried": int(row["attempt_count"] or 0) > 1,
            "last_error": row["last_error"],
            "next_attempt_at": utc_iso(float(row["next_attempt_at"]))
            if row["next_attempt_at"] is not None
            else None,
            "message_id": row["message_id"],
            "created_at": utc_iso(float(row["created_at"])),
            "updated_at": utc_iso(float(row["updated_at"])),
            "sent_at": utc_iso(float(row["sent_at"]))
            if row["sent_at"] is not None
            else None,
            "outbox_id": row["outbox_id"],
            "digest_event_id": row["digest_event_id"],
            "test": bool(payload.get("test")),
            "title": intro,
            "summary": body,
            "details": [[label, value] for label, value in rows],
            "note": note,
        }

    def overview(self, *, now: float | None = None) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        self.sync_delivery_statuses(now=timestamp)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                settings = self.public_settings(connection)
                founding_beta = self._founding_beta_summary(
                    connection, now=timestamp
                )
            rows = connection.execute(
                """
                SELECT * FROM founder_notification_events
                ORDER BY occurred_at DESC, id DESC LIMIT 250
                """
            ).fetchall()
            history = [self._event_public(row) for row in rows]
            status_rows = connection.execute(
                """
                SELECT status, count(*) AS count,
                       COALESCE(SUM(CASE WHEN attempt_count > 1 THEN 1 ELSE 0 END),0) AS retried
                FROM founder_notification_events GROUP BY status
                """
            ).fetchall()
        finally:
            connection.close()
        status_counts = {str(row["status"]): int(row["count"] or 0) for row in status_rows}
        pending = sum(
            status_counts.get(key, 0)
            for key in (
                "PENDING",
                "DIGEST_PENDING",
                "QUEUED",
                "PENDING_CREDENTIALS",
            )
        )
        failed = sum(
            status_counts.get(key, 0)
            for key in ("FAILED", "FAILED_PERMANENT", "FAILED_UNCERTAIN")
        )
        retried = sum(int(row["retried"] or 0) for row in status_rows)
        local_ready = self.email.available(FOUNDER_SENDER_IDENTITY)
        relay_ready = self._submit_relay is not None and self._relay_status is not None
        delivery_mode = (
            "local_smtp"
            if local_ready
            else "rig2_monitor_relay"
            if relay_ready
            else "unconfigured"
        )
        return {
            "generated_at": utc_iso(timestamp),
            "settings": settings,
            "definitions": [
                {
                    "id": key,
                    "label": value["label"],
                    "description": value["description"],
                    "critical": value["critical"],
                    "default_enabled": value["default_enabled"],
                }
                for key, value in CATEGORY_DEFINITIONS.items()
            ],
            "delivery": {
                "sender_address": FOUNDER_SENDER_ADDRESS,
                "mode": delivery_mode,
                "sender_ready": local_ready or relay_ready,
                "pending": pending,
                "sent": status_counts.get("SENT", 0),
                "failed": failed,
                "retried": retried,
                "suppressed": status_counts.get("SUPPRESSED", 0),
            },
            "founding_beta": founding_beta,
            "history": history,
            "templates": self.preview_templates(now=timestamp),
        }

    def _digest_report(
        self,
        connection: Any,
        *,
        period_start: float,
        period_end: float,
        period_label: str,
        local_date: Any,
        timezone_name: str,
        fleet_overview: dict[str, Any],
        operational_context: dict[str, Any],
        now: float,
    ) -> dict[str, Any]:
        def metrics(start: float | None, *, cumulative: bool) -> dict[str, Any]:
            registrations_sql = "SELECT count(*) FROM users WHERE role='customer' AND created_at < ?"
            params: list[Any] = [period_end]
            if start is not None:
                registrations_sql += " AND created_at >= ?"
                params.append(start)
            registrations = int(connection.execute(registrations_sql, tuple(params)).fetchone()[0])
            first_purchases = connection.execute(
                """
                SELECT user_id, MIN(created_at) AS first_at
                FROM real_credit_ledger
                WHERE entry_type='CREDIT_PURCHASE'
                GROUP BY user_id
                """
            ).fetchall()
            new_paying = sum(
                1
                for row in first_purchases
                if float(row["first_at"] or 0) < period_end
                and (start is None or float(row["first_at"] or 0) >= start)
            )
            cash_totals, cash_counts = _cash_totals(connection, start, period_end)
            purchased_units = _sum_ledger_interval(
                connection,
                table="real_credit_ledger",
                entry_types=("CREDIT_PURCHASE",),
                start=start,
                end=period_end,
            )
            usage_units = -_sum_ledger_interval(
                connection,
                table="real_credit_ledger",
                entry_types=("GPU_USAGE", "STORAGE_USAGE"),
                start=start,
                end=period_end,
            )
            correction_units = _sum_ledger_interval(
                connection,
                table="real_credit_ledger",
                entry_types=("CORRECTION", "REVERSAL"),
                start=start,
                end=period_end,
            )
            admin_units = _sum_ledger_interval(
                connection,
                table="real_credit_ledger",
                entry_types=("ADMIN_ADJUSTMENT",),
                start=start,
                end=period_end,
            )
            promo_granted = _sum_ledger_interval(
                connection,
                table="promotional_credit_ledger",
                entry_types=("GRANT",),
                start=start,
                end=period_end,
            )
            promo_consumed = -_sum_ledger_interval(
                connection,
                table="promotional_credit_ledger",
                entry_types=("PROMO_USAGE", "PROMO_USAGE_REVERSAL"),
                start=start,
                end=period_end,
            )
            snapshots = connection.execute(
                """
                SELECT deployment_id, started_at, stopped_at, gpu_count,
                       gpu_models_json, charge_kind
                FROM usage_snapshots
                WHERE started_at < ? AND (stopped_at IS NULL OR stopped_at > ?)
                """,
                (period_end, start if start is not None else -1e30),
            ).fetchall()
            gpu_seconds = 0.0
            model_seconds: dict[str, float] = {}
            earliest = None
            for row in snapshots:
                charge_kind = str(row["charge_kind"] or "COMPUTE_RUNNING")
                if charge_kind != "COMPUTE_RUNNING":
                    continue
                row_start = max(float(row["started_at"]), start if start is not None else float(row["started_at"]))
                row_end = min(
                    float(row["stopped_at"])
                    if row["stopped_at"] is not None
                    else period_end,
                    period_end,
                )
                overlap = max(0.0, row_end - row_start)
                if overlap <= 0:
                    continue
                count = max(0, int(row["gpu_count"] or 0))
                gpu_seconds += overlap * count
                earliest = row_start if earliest is None else min(earliest, row_start)
                try:
                    models = json.loads(str(row["gpu_models_json"] or "[]"))
                except (TypeError, ValueError):
                    models = []
                if not isinstance(models, list):
                    models = []
                if len(models) == count and count > 0:
                    for model in models:
                        name = str(model)
                        model_seconds[name] = model_seconds.get(name, 0.0) + overlap
                elif count > 0:
                    unique = [str(item) for item in models if str(item).strip()]
                    if unique:
                        share = overlap * count / len(unique)
                        for name in unique:
                            model_seconds[name] = model_seconds.get(name, 0.0) + share
            period_seconds = max(1.0, period_end - (start if start is not None else (earliest or period_end)))
            model_counts: dict[str, int] = {}
            for gpu in fleet_overview.get("gpus") or []:
                if isinstance(gpu, dict) and gpu.get("model"):
                    model_counts[str(gpu["model"])] = model_counts.get(str(gpu["model"]), 0) + 1
            total_gpus = sum(model_counts.values()) or int(
                (fleet_overview.get("summary") or {}).get("gpus_total") or 0
            )
            model_utilization = {
                model: round(
                    (model_seconds.get(model, 0.0) / (max(1, count) * period_seconds)) * 100,
                    2,
                )
                for model, count in sorted(model_counts.items())
            }
            if not model_utilization and model_seconds:
                model_utilization = {
                    model: round((seconds / period_seconds) * 100, 2)
                    for model, seconds in sorted(model_seconds.items())
                }
            at_end = connection.execute(
                """
                SELECT count(DISTINCT deployment_id) FROM usage_snapshots
                WHERE charge_kind='COMPUTE_RUNNING'
                  AND started_at <= ? AND (stopped_at IS NULL OR stopped_at > ?)
                """,
                (period_end - 0.001, period_end - 0.001),
            ).fetchone()[0]
            current_active = int(
                connection.execute(
                    "SELECT count(*) FROM deployments WHERE status = 'READY'"
                ).fetchone()[0]
            )
            return {
                "registrations": registrations,
                "new_paying_customers": new_paying,
                "cash_totals": [
                    {
                        "currency": item["currency"],
                        "gross": item["gross"],
                        "refunds": item["refunds"],
                        "chargebacks": item["chargebacks"],
                        "net": item["net"],
                    }
                    for item in cash_totals
                ],
                "payment_counts": cash_counts,
                "purchased_credit_usd": _usd(purchased_units),
                "purchased_credit_units": purchased_units,
                "paid_usage_consumed_usd": _usd(usage_units),
                "usage_corrections_usd": _usd(correction_units),
                "paid_usage_net_consumed_usd": _usd(usage_units - correction_units),
                "administrative_adjustments_usd": _usd(admin_units),
                "promo_granted_usd": _usd(promo_granted),
                "promo_consumed_usd": _usd(promo_consumed),
                "gpu_hours": round(gpu_seconds / 3600, 4),
                "fleet_utilization_percent": round(
                    (gpu_seconds / (max(1, total_gpus) * period_seconds)) * 100,
                    2,
                )
                if total_gpus
                else 0.0,
                "gpu_utilization_by_model": model_utilization,
                "active_instances_at_end": int(at_end or 0),
                "active_instances_now": current_active,
            }

        previous = metrics(period_start, cumulative=False)
        cumulative = metrics(None, cumulative=True)
        beta = self._founding_beta_summary(connection, now=now)
        financial_errors = {
            "payment_webhooks": int(
                connection.execute(
                    "SELECT count(*) FROM payment_webhook_events "
                    "WHERE outcome IN ('RECEIVED','RETRY_PENDING','FAILED')"
                ).fetchone()[0]
            ),
            "invoice_issuance": int(
                connection.execute(
                    "SELECT count(*) FROM invoice_records WHERE status IN ('FAILED','AMBIGUOUS')"
                ).fetchone()[0]
            ),
            "invoice_pdf": int(
                connection.execute(
                    "SELECT count(*) FROM invoice_records WHERE pdf_status='FAILED'"
                ).fetchone()[0]
            ),
            "invoice_email": int(
                connection.execute(
                    "SELECT count(*) FROM transactional_email_outbox "
                    "WHERE template='invoice_delivery' AND status IN ('FAILED','DELIVERY_UNCERTAIN')"
                ).fetchone()[0]
            ),
            "founder_delivery": int(
                connection.execute(
                    "SELECT count(*) FROM founder_notification_events "
                    "WHERE status IN ('FAILED','FAILED_PERMANENT','FAILED_UNCERTAIN')"
                ).fetchone()[0]
            ),
        }
        incidents = operational_context.get("incidents")
        if not isinstance(incidents, list):
            incidents = []
        return {
            "period_label": period_label,
            "period_start": utc_iso(period_start),
            "period_end": utc_iso(period_end),
            "timezone": timezone_name,
            "local_date": local_date.isoformat(),
            "previous_day": previous,
            "cumulative": cumulative,
            "founding_beta": beta,
            "operational_incidents": [
                _safe(item, 240) for item in incidents[:20]
            ],
            "unresolved_financial_errors": financial_errors,
        }

    def _founding_beta_summary(
        self, connection: Any, *, now: float | None = None
    ) -> dict[str, Any]:
        observed = self._now() if now is None else float(now)
        campaign_id = FOUNDING_BETA_CAMPAIGN_ID
        invitations = connection.execute(
            "SELECT * FROM invitations WHERE campaign_id = ?", (campaign_id,)
        ).fetchall()
        generated = len(invitations)
        redeemed = sum(row["used_at"] is not None for row in invitations)
        unused = sum(
            row["used_at"] is None
            and row["revoked_at"] is None
            and float(row["expires_at"]) > observed
            for row in invitations
        )
        expired = sum(
            row["used_at"] is None
            and row["revoked_at"] is None
            and float(row["expires_at"]) <= observed
            for row in invitations
        )
        revoked = sum(
            row["used_at"] is None and row["revoked_at"] is not None
            for row in invitations
        )
        beta_users = {
            str(row["used_by"])
            for row in invitations
            if row["used_by"] is not None
        }
        registered = len(beta_users)
        grants = connection.execute(
            "SELECT id, initial_units FROM promotional_credit_grants WHERE campaign_id = ?",
            (campaign_id,),
        ).fetchall()
        promo_granted = sum(int(row["initial_units"] or 0) for row in grants)
        promo_consumed = 0
        for grant in grants:
            promo_consumed += -int(
                connection.execute(
                    "SELECT COALESCE(SUM(amount_units),0) FROM promotional_credit_ledger "
                    "WHERE grant_id = ? AND entry_type IN ('PROMO_USAGE','PROMO_USAGE_REVERSAL')",
                    (grant["id"],),
                ).fetchone()[0]
                or 0
            )
        launched = 0
        purchased = 0
        for user_id in beta_users:
            if connection.execute(
                "SELECT 1 FROM deployments WHERE user_id = ? AND ready_at IS NOT NULL LIMIT 1",
                (user_id,),
            ).fetchone() is not None:
                launched += 1
            if connection.execute(
                "SELECT 1 FROM real_credit_ledger WHERE user_id = ? AND entry_type='CREDIT_PURCHASE' LIMIT 1",
                (user_id,),
            ).fetchone() is not None:
                purchased += 1
        return {
            "invitations_generated": generated,
            "invitations_redeemed": redeemed,
            "invitations_unused": unused,
            "invitations_expired": expired,
            "invitations_revoked": revoked,
            "registered_beta_customers": registered,
            "promotional_credit_granted_usd": _usd(promo_granted),
            "promotional_credit_consumed_usd": _usd(promo_consumed),
            "customers_launched": launched,
            "customers_purchased": purchased,
            "invitation_to_registration_conversion_percent": round(
                (registered / generated * 100) if generated else 0.0, 2
            ),
            "registration_to_first_instance_conversion_percent": round(
                (launched / registered * 100) if registered else 0.0, 2
            ),
            "beta_to_paid_conversion_percent": round(
                (purchased / registered * 100) if registered else 0.0, 2
            ),
        }


def founder_template_for_category(category: str) -> str:
    return FounderNotificationService._event_type_for_category(category)


def default_founder_settings() -> dict[str, Any]:
    return _default_settings()
