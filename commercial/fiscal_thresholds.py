from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Callable
from zoneinfo import ZoneInfo

from coresome.alerting import DEFAULT_RECIPIENT

from .bnr import (
    BNR_MAX_PUBLICATION_AGE_DAYS,
    BNR_XML_URL,
    BNRUnavailable,
    fetch_bnr_xml,
    parse_bnr_rates_xml,
)
from .countries import COUNTRY_NAMES, EU_COUNTRIES


ALLOWED_CURRENCIES = {"RON", "EUR", "USD"}
ALLOWED_SCOPES = {
    "EU_B2C_TBE",
    "RO_PLATFORM_TURNOVER",
    "COUNTRY_B2C",
    "COUNTRY_B2B",
    "COUNTRY_ALL",
}
COMPLETED_ORDER_STATUSES = (
    "COMPLETED",
    "PARTIALLY_REFUNDED",
    "REFUNDED",
    "DISPUTED",
    "CHARGEBACK",
)
CAPACITY_ORDER_STATUSES = (
    "CREATING",
    "PENDING",
    *COMPLETED_ORDER_STATUSES,
)


class FiscalThresholdError(RuntimeError):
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


def _minor_to_decimal(value: int) -> Decimal:
    return (Decimal(int(value)) / Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _format_minor(value: int | None, currency: str) -> str:
    if value is None:
        return "Not configured"
    return f"{_minor_to_decimal(int(value)):.2f} {currency}"


def _calendar_period(now: float) -> tuple[str, float, float]:
    local = datetime.fromtimestamp(now, timezone.utc).astimezone(
        ZoneInfo("Europe/Bucharest")
    )
    start = datetime(local.year, 1, 1, tzinfo=ZoneInfo("Europe/Bucharest"))
    end = datetime(local.year + 1, 1, 1, tzinfo=ZoneInfo("Europe/Bucharest"))
    return str(local.year), start.timestamp(), end.timestamp()


def _calendar_period_for_year(year: int) -> tuple[str, float, float]:
    start = datetime(year, 1, 1, tzinfo=ZoneInfo("Europe/Bucharest"))
    end = datetime(year + 1, 1, 1, tzinfo=ZoneInfo("Europe/Bucharest"))
    return str(year), start.timestamp(), end.timestamp()


class FiscalThresholdMonitor:
    """Evaluate statutory turnover thresholds from completed Coresome sales.

    The monitor never enables checkout and never records a legal approval. It
    measures the platform's own completed, pre-tax checkout subtotals, emits
    configurable early-warning bands, and persists deduplication state so a
    restart or duplicate worker tick cannot repeat an alert.
    """

    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        email_service: Any | None = None,
        fetcher: Callable[[str], bytes] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.config = config
        self.email_service = email_service
        self.fetcher = fetcher or fetch_bnr_xml
        self.clock = clock or time.time

    def _now(self) -> float:
        return float(self.clock())

    def _recipient(self) -> str:
        email = self.config.get("email_delivery") or {}
        return str(
            email.get("fiscal_alert_recipient")
            or email.get("test_recipient")
            or DEFAULT_RECIPIENT
        ).strip()

    @staticmethod
    def _policy_public(row: Any, state: Any | None) -> dict[str, Any]:
        threshold_currency = str(row["threshold_currency"])
        threshold_minor = (
            int(row["threshold_amount_minor"])
            if row["threshold_amount_minor"] is not None
            else None
        )
        bands = json.loads(str(row["warning_percentages_json"] or "[]"))
        external_current = (
            int(row["current_external_turnover_minor"])
            if "current_external_turnover_minor" in row.keys()
            and row["current_external_turnover_minor"] is not None
            else None
        )
        company_wide_scope = str(row["scope_type"]) in {
            "EU_B2C_TBE",
            "RO_PLATFORM_TURNOVER",
        }
        state_public: dict[str, Any] = {
            "measured_by_currency": {},
            "measured_amount": "0.00",
            "converted_amount": None,
            "projected_period_end_amount": None,
            "utilization_percent": None,
            "highest_crossed_band": None,
            "last_notified_band": None,
            "conversion": {},
            "conversion_rate_date": None,
            "conversion_source": None,
            "conversion_response_sha256": None,
            "last_evaluated_at": None,
            "last_error": None,
        }
        if state is not None:
            source_totals = json.loads(str(state["source_totals_json"] or "{}"))
            conversion = json.loads(str(state["conversion_json"] or "{}"))
            measured_source = sum(int(value) for value in source_totals.values()) if source_totals else 0
            state_public.update(
                {
                    "measured_by_currency": {
                        currency: {
                            "amount_minor": int(amount_minor),
                            "amount": f"{_minor_to_decimal(int(amount_minor)):.2f}",
                        }
                        for currency, amount_minor in source_totals.items()
                    },
                    "measured_amount": (
                        f"{_minor_to_decimal(int(state['converted_net_minor'])):.2f}"
                        if state["converted_net_minor"] is not None
                        else f"{_minor_to_decimal(measured_source):.2f}"
                    ),
                    "converted_amount": _format_minor(
                        state["converted_net_minor"], threshold_currency
                    )
                    if state["converted_net_minor"] is not None
                    else None,
                    "projected_period_end_amount": _format_minor(
                        state["projected_period_end_minor"], threshold_currency
                    )
                    if state["projected_period_end_minor"] is not None
                    else None,
                    "utilization_percent": (
                        f"{Decimal(int(state['utilization_basis_points'])) / Decimal(100):.2f}"
                        if state["utilization_basis_points"] is not None
                        else None
                    ),
                    "highest_crossed_band": (
                        int(state["highest_crossed_band"])
                        if state["highest_crossed_band"] is not None
                        else None
                    ),
                    "last_notified_band": (
                        int(state["last_notified_band"])
                        if state["last_notified_band"] is not None
                        else None
                    ),
                    "conversion": conversion,
                    "conversion_rate_date": state["conversion_rate_date"],
                    "conversion_source": state["conversion_source"],
                    "conversion_response_sha256": state["conversion_response_sha256"],
                    "last_evaluated_at": float(state["last_evaluated_at"]),
                    "last_error": state["last_error"],
                }
            )
        return {
            "id": row["id"],
            "version": int(row["version"]),
            "name": row["name"],
            "scope_type": row["scope_type"],
            "scope_value": row["scope_value"],
            "threshold_amount_minor": threshold_minor,
            "threshold_amount": _format_minor(threshold_minor, threshold_currency),
            "threshold_currency": threshold_currency,
            "current_external_turnover_minor": (
                int(row["current_external_turnover_minor"])
                if "current_external_turnover_minor" in row.keys()
                and row["current_external_turnover_minor"] is not None
                else None
            ),
            "current_external_turnover": (
                _format_minor(external_current, threshold_currency)
                if external_current is not None
                else "Not entered"
            ),
            "measurement_complete": (
                external_current is not None if company_wide_scope else True
            ),
            "prior_external_turnover_minor": (
                int(row["prior_external_turnover_minor"])
                if "prior_external_turnover_minor" in row.keys()
                and row["prior_external_turnover_minor"] is not None
                else None
            ),
            "prior_external_turnover": (
                _format_minor(
                    int(row["prior_external_turnover_minor"]),
                    threshold_currency,
                )
                if "prior_external_turnover_minor" in row.keys()
                and row["prior_external_turnover_minor"] is not None
                else "Not entered"
            ),
            "warning_percentages": bands,
            "enabled": bool(row["enabled"]),
            "legal_basis": row["legal_basis"],
            "resolution_requirement": row["resolution_requirement"],
            "evidence_ref": row["evidence_ref"],
            "state": state_public,
        }

    def _rate_snapshot(self, current: float) -> dict[str, Any]:
        try:
            raw = self.fetcher(BNR_XML_URL)
            published, rates = parse_bnr_rates_xml(raw)
        except BNRUnavailable:
            raise
        except Exception as error:
            raise BNRUnavailable("BNR exchange-rate source is unavailable") from error
        local_today = datetime.fromtimestamp(current, timezone.utc).astimezone(
            ZoneInfo("Europe/Bucharest")
        ).date()
        published_date = date.fromisoformat(published)
        if published_date > local_today + timedelta(days=1) or (
            local_today - published_date
        ).days > BNR_MAX_PUBLICATION_AGE_DAYS:
            raise BNRUnavailable("BNR exchange-rate publication is stale")
        return {
            "publication_date": published,
            "rates": rates,
            "source": BNR_XML_URL,
            "response_sha256": hashlib.sha256(raw).hexdigest(),
        }

    @staticmethod
    def _matches_scope(snapshot: dict[str, Any], policy: Any) -> bool:
        country = str(snapshot.get("country_code") or "").upper()
        account_type = str(snapshot.get("account_type") or "").upper()
        scope_type = str(policy["scope_type"])
        scope_value = str(policy["scope_value"] or "").upper()
        if scope_type == "EU_B2C_TBE":
            business_vat_registered = account_type == "BUSINESS" and bool(
                snapshot.get("vat_id")
                or str(snapshot.get("vat_status") or "").upper() == "VAT_REGISTERED"
            )
            return (
                country in EU_COUNTRIES
                and country != "RO"
                and not business_vat_registered
            )
        if scope_type == "RO_PLATFORM_TURNOVER":
            return country == "RO"
        if scope_type == "COUNTRY_B2C":
            return country == scope_value and account_type == "INDIVIDUAL"
        if scope_type == "COUNTRY_B2B":
            return country == scope_value and account_type == "BUSINESS"
        if scope_type == "COUNTRY_ALL":
            return country == scope_value
        return False

    def _source_totals(
        self,
        connection: Any,
        policy: Any,
        *,
        period_start: float,
        period_end: float,
    ) -> dict[str, int]:
        placeholders = ",".join("?" for _ in COMPLETED_ORDER_STATUSES)
        rows = connection.execute(
            f"""
            SELECT checkout_subtotal_minor, checkout_currency, billing_snapshot_json
            FROM payment_orders
            WHERE completed_at IS NOT NULL
              AND completed_at >= ? AND completed_at < ?
              AND status IN ({placeholders})
            """,
            (period_start, period_end, *COMPLETED_ORDER_STATUSES),
        ).fetchall()
        totals: dict[str, int] = {}
        for row in rows:
            try:
                snapshot = json.loads(str(row["billing_snapshot_json"] or "{}"))
            except json.JSONDecodeError as error:
                raise FiscalThresholdError(
                    409,
                    "FISCAL_THRESHOLD_SOURCE_INVALID",
                    "A completed payment has an unreadable immutable billing snapshot",
                ) from error
            if not isinstance(snapshot, dict):
                raise FiscalThresholdError(
                    409,
                    "FISCAL_THRESHOLD_SOURCE_INVALID",
                    "A completed payment billing snapshot is invalid",
                )
            if not self._matches_scope(snapshot, policy):
                continue
            currency = str(row["checkout_currency"] or "").upper()
            if currency not in ALLOWED_CURRENCIES:
                raise FiscalThresholdError(
                    409,
                    "FISCAL_THRESHOLD_CURRENCY_UNSUPPORTED",
                    "A completed payment uses an unsupported checkout currency",
                )
            totals[currency] = totals.get(currency, 0) + int(
                row["checkout_subtotal_minor"] or 0
            )
        return totals

    def _capacity_source_totals(
        self,
        connection: Any,
        policy: Any,
        *,
        period_start: float,
        period_end: float,
        include_open_orders: bool,
    ) -> dict[str, int]:
        statuses = (
            CAPACITY_ORDER_STATUSES
            if include_open_orders
            else COMPLETED_ORDER_STATUSES
        )
        placeholders = ",".join("?" for _ in statuses)
        rows = connection.execute(
            f"""
            SELECT checkout_subtotal_minor, checkout_currency, billing_snapshot_json
            FROM payment_orders
            WHERE status IN ({placeholders})
              AND COALESCE(completed_at, created_at) >= ?
              AND COALESCE(completed_at, created_at) < ?
            """,
            (*statuses, period_start, period_end),
        ).fetchall()
        totals: dict[str, int] = {}
        for row in rows:
            try:
                snapshot = json.loads(str(row["billing_snapshot_json"] or "{}"))
            except json.JSONDecodeError as error:
                raise FiscalThresholdError(
                    409,
                    "FISCAL_THRESHOLD_SOURCE_INVALID",
                    "A payment order has an unreadable immutable billing snapshot",
                ) from error
            if not isinstance(snapshot, dict) or not self._matches_scope(snapshot, policy):
                continue
            currency = str(row["checkout_currency"] or "").upper()
            if currency not in ALLOWED_CURRENCIES:
                raise FiscalThresholdError(
                    409,
                    "FISCAL_THRESHOLD_CURRENCY_UNSUPPORTED",
                    "A payment order uses an unsupported checkout currency",
                )
            totals[currency] = totals.get(currency, 0) + int(
                row["checkout_subtotal_minor"] or 0
            )
        return totals

    def assert_eu_b2c_capacity(
        self,
        *,
        proposed_subtotal_minor: int,
        currency: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Fail closed before new EU B2C orders exceed the declared threshold.

        Current-year capacity conservatively counts open provider orders as well
        as completed sales so concurrent checkout creation cannot overbook the
        threshold. The preceding year is checked from completed sales.
        """
        current = self._now() if now is None else float(now)
        proposed = int(proposed_subtotal_minor)
        proposed_currency = str(currency or "").upper()
        if proposed <= 0 or proposed_currency not in ALLOWED_CURRENCIES:
            raise FiscalThresholdError(
                409,
                "INVALID_EU_B2C_CAPACITY_REQUEST",
                "The EU B2C threshold check received an invalid amount",
            )
        current_year = datetime.fromtimestamp(current, timezone.utc).astimezone(
            ZoneInfo("Europe/Bucharest")
        ).year
        connection = self.database.connect()
        try:
            policy_row = connection.execute(
                """
                SELECT * FROM fiscal_threshold_policies
                WHERE scope_type = 'EU_B2C_TBE' AND enabled = 1
                ORDER BY id LIMIT 1
                """
            ).fetchone()
            if (
                policy_row is None
                or policy_row["threshold_amount_minor"] is None
                or int(policy_row["threshold_amount_minor"]) <= 0
            ):
                raise FiscalThresholdError(
                    503,
                    "EU_B2C_THRESHOLD_UNAVAILABLE",
                    "The EU B2C threshold control is unavailable",
                )
            policy = {key: policy_row[key] for key in policy_row.keys()}
            threshold_minor = int(policy["threshold_amount_minor"])
            target_currency = str(policy["threshold_currency"])
            rate_snapshot: dict[str, Any] | None = None
            previous_result: dict[str, Any] | None = None
            for year, include_open in (
                (current_year, True),
                (current_year - 1, False),
            ):
                period_key, period_start, period_end = _calendar_period_for_year(year)
                totals = self._capacity_source_totals(
                    connection,
                    policy,
                    period_start=period_start,
                    period_end=period_end,
                    include_open_orders=include_open,
                )
                if include_open:
                    totals[proposed_currency] = totals.get(proposed_currency, 0) + proposed
                needs_conversion = any(
                    source_currency != target_currency for source_currency in totals
                )
                if needs_conversion and rate_snapshot is None:
                    rate_snapshot = self._rate_snapshot(current)
                converted_minor, conversion = self._convert_totals(
                    totals,
                    target_currency,
                    rate_snapshot,
                )
                external_minor = int(
                    (
                        policy.get("current_external_turnover_minor")
                        if include_open
                        else policy.get("prior_external_turnover_minor")
                    )
                    or 0
                )
                if external_minor:
                    converted_minor += external_minor
                    conversion["external_company_turnover_minor"] = external_minor
                result = {
                    "period_key": period_key,
                    "converted_minor": converted_minor,
                    "threshold_minor": threshold_minor,
                    "currency": target_currency,
                    "conversion": conversion,
                }
                if include_open:
                    current_result = result
                else:
                    previous_result = result
                if converted_minor > threshold_minor:
                    raise FiscalThresholdError(
                        409,
                        "EU_B2C_THRESHOLD_REACHED",
                        "Online checkout is temporarily unavailable because this billing category would exceed the EU B2C threshold. No payment was created.",
                    )
            return {
                "current_year": current_result,
                "previous_year": previous_result,
            }
        finally:
            connection.close()

    @staticmethod
    def _convert_totals(
        totals: dict[str, int],
        target_currency: str,
        rate_snapshot: dict[str, Any] | None,
    ) -> tuple[int, dict[str, Any]]:
        converted = 0
        evidence: dict[str, Any] = {}
        for source_currency, source_minor in sorted(totals.items()):
            if source_currency == target_currency:
                converted += source_minor
                evidence[source_currency] = {
                    "source_minor": source_minor,
                    "rate_to_threshold": "1",
                }
                continue
            if rate_snapshot is None:
                raise BNRUnavailable("An official BNR rate is required for threshold conversion")
            rates = rate_snapshot["rates"]
            source_rate = rates.get(source_currency)
            target_rate = rates.get(target_currency)
            if source_rate is None or target_rate is None or target_rate <= 0:
                raise BNRUnavailable(
                    "The official BNR rate set does not contain the required currencies"
                )
            cross_rate = Decimal(source_rate) / Decimal(target_rate)
            result = int(
                (
                    Decimal(source_minor) * cross_rate
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            converted += result
            evidence[source_currency] = {
                "source_minor": source_minor,
                "converted_minor": result,
                "rate_to_threshold": format(cross_rate, "f"),
                "source_ron_rate": format(Decimal(source_rate), "f"),
                "target_ron_rate": format(Decimal(target_rate), "f"),
            }
        return converted, evidence

    @staticmethod
    def _save_state(
        connection: Any,
        policy: Any,
        *,
        period_key: str,
        period_start: float,
        period_end: float,
        converted_minor: int,
        projected_minor: int,
        utilization_basis_points: int,
        highest_band: int,
        last_notified_band: int,
        source_totals: dict[str, int],
        conversion: dict[str, Any],
        rate_snapshot: dict[str, Any] | None,
        error: str | None,
        now: float,
    ) -> None:
        connection.execute(
            """
            INSERT INTO fiscal_threshold_states(
                policy_id, policy_version, period_key, period_start_at,
                period_end_at, threshold_currency, threshold_amount_minor,
                measured_net_minor, converted_net_minor,
                projected_period_end_minor, source_totals_json,
                utilization_basis_points, highest_crossed_band,
                last_notified_band, conversion_json, conversion_rate_date,
                conversion_source, conversion_response_sha256, last_error,
                last_evaluated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(policy_id, period_key) DO UPDATE SET
                policy_version = excluded.policy_version,
                period_start_at = excluded.period_start_at,
                period_end_at = excluded.period_end_at,
                threshold_currency = excluded.threshold_currency,
                threshold_amount_minor = excluded.threshold_amount_minor,
                measured_net_minor = excluded.measured_net_minor,
                converted_net_minor = excluded.converted_net_minor,
                projected_period_end_minor = excluded.projected_period_end_minor,
                source_totals_json = excluded.source_totals_json,
                utilization_basis_points = excluded.utilization_basis_points,
                highest_crossed_band = excluded.highest_crossed_band,
                last_notified_band = excluded.last_notified_band,
                conversion_json = excluded.conversion_json,
                conversion_rate_date = excluded.conversion_rate_date,
                conversion_source = excluded.conversion_source,
                conversion_response_sha256 = excluded.conversion_response_sha256,
                last_error = excluded.last_error,
                last_evaluated_at = excluded.last_evaluated_at
            """,
            (
                policy["id"],
                int(policy["version"]),
                period_key,
                period_start,
                period_end,
                policy["threshold_currency"],
                policy["threshold_amount_minor"],
                sum(source_totals.values()),
                converted_minor,
                projected_minor,
                json.dumps(source_totals, sort_keys=True),
                utilization_basis_points,
                highest_band,
                last_notified_band,
                json.dumps(conversion, sort_keys=True),
                rate_snapshot["publication_date"] if rate_snapshot else None,
                rate_snapshot["source"] if rate_snapshot else None,
                rate_snapshot["response_sha256"] if rate_snapshot else None,
                error,
                now,
            ),
        )

    def _queue_alert(
        self,
        connection: Any,
        email_service: Any,
        policy: Any,
        *,
        period_key: str,
        band: int,
        converted_minor: int,
        projected_minor: int,
        utilization_basis_points: int,
        now: float,
    ) -> bool:
        threshold_minor = int(policy["threshold_amount_minor"])
        currency = str(policy["threshold_currency"])
        dedupe = (
            f"fiscal-threshold:{policy['id']}:v{int(policy['version'])}:"
            f"{period_key}:{band}"
        )
        percentage = Decimal(utilization_basis_points) / Decimal(100)
        body = (
            f"Coresome platform turnover for '{policy['name']}' reached "
            f"{percentage:.2f}% of the configured threshold.\n\n"
            f"Measured checkout subtotal plus recorded other company turnover: "
            f"{_format_minor(converted_minor, currency)}\n"
            f"Configured threshold: {_format_minor(threshold_minor, currency)}\n"
            f"Straight-line calendar-period projection: "
            f"{_format_minor(projected_minor, currency)}\n"
            f"Warning band: {band}%\n"
            f"Calendar year: {period_key}\n\n"
            + (
                "Other company turnover has not been entered for this company-wide "
                "threshold. The measured value above is therefore a lower bound.\n\n"
                if policy.get("current_external_turnover_minor") is None
                and str(policy.get("scope_type")) in {"EU_B2C_TBE", "RO_PLATFORM_TURNOVER"}
                else ""
            )
            + f"Legal basis: {policy['legal_basis']}\n"
            f"Required action: {policy['resolution_requirement']}\n\n"
            "This monitor does not by itself approve or enable a tax category.\n\n"
            f"Review private administration: "
            f"{str(self.config.get('public_origin') or 'https://coresome.eu').rstrip('/')}"
            "/admin?tab=financial"
        )
        queued = email_service.queue_account_email(
            connection,
            user_id=None,
            recipient_email=self._recipient(),
            template="conversation",
            variables={
                "display_name": "Coresome owner",
                "subject": (
                    f"Fiscal threshold alert: {policy['name']} at "
                    f"{percentage:.2f}%"
                ),
                "body_text": body,
            },
            deduplication_key=dedupe,
            now=now,
            identity="billing",
            reply_to="billing@coresome.eu",
        )
        if not queued:
            return False
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO fiscal_threshold_notifications(
                id, policy_id, policy_version, period_key, band_percent,
                recipient_email, deduplication_key, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"fiscal-alert-{uuid.uuid4()}",
                policy["id"],
                int(policy["version"]),
                period_key,
                band,
                self._recipient(),
                dedupe,
                now,
            ),
        )
        return bool(inserted.rowcount)

    def evaluate_due(
        self,
        *,
        now: float | None = None,
        email_service: Any | None = None,
    ) -> dict[str, Any]:
        current = self._now() if now is None else float(now)
        period_key, period_start, period_end = _calendar_period(current)
        email = email_service or self.email_service
        connection = self.database.connect()
        evaluated: list[str] = []
        alerted: list[dict[str, Any]] = []
        rate_snapshot: dict[str, Any] | None = None
        rate_loaded = False
        try:
            policies = connection.execute(
                "SELECT * FROM fiscal_threshold_policies ORDER BY id"
            ).fetchall()
            for raw_policy in policies:
                policy = {
                    key: raw_policy[key]
                    for key in raw_policy.keys()
                }
                if not policy["enabled"]:
                    continue
                threshold_minor = policy.get("threshold_amount_minor")
                if threshold_minor is None or int(threshold_minor) <= 0:
                    continue
                previous = connection.execute(
                    """
                    SELECT * FROM fiscal_threshold_states
                    WHERE policy_id = ? AND period_key = ?
                    """,
                    (policy["id"], period_key),
                ).fetchone()
                last_notified = (
                    int(previous["last_notified_band"] or 0)
                    if previous is not None
                    and int(previous["policy_version"]) == int(policy["version"])
                    else 0
                )
                try:
                    totals = self._source_totals(
                        connection,
                        policy,
                        period_start=period_start,
                        period_end=period_end,
                    )
                    target_currency = str(policy["threshold_currency"])
                    needs_conversion = any(
                        currency != target_currency for currency in totals
                    )
                    if needs_conversion and not rate_loaded:
                        rate_snapshot = self._rate_snapshot(current)
                        rate_loaded = True
                    converted_minor, conversion = self._convert_totals(
                        totals,
                        target_currency,
                        rate_snapshot,
                    )
                    external_minor = int(
                        policy.get("current_external_turnover_minor") or 0
                    )
                    if (
                        policy.get("current_external_turnover_minor") is None
                        and str(policy.get("scope_type"))
                        in {"EU_B2C_TBE", "RO_PLATFORM_TURNOVER"}
                    ):
                        conversion["external_company_turnover_missing"] = True
                    if external_minor:
                        converted_minor += external_minor
                        conversion["external_company_turnover_minor"] = external_minor
                    elapsed = max(1.0, current - period_start)
                    duration = max(1.0, period_end - period_start)
                    projected_minor = int(
                        (
                            Decimal(converted_minor) * Decimal(duration) / Decimal(elapsed)
                        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    )
                    utilization_bp = int(
                        (
                            Decimal(converted_minor)
                            * Decimal(10_000)
                            / Decimal(int(threshold_minor))
                        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    )
                    bands = sorted(
                        {
                            int(value)
                            for value in json.loads(
                                str(policy["warning_percentages_json"] or "[]")
                            )
                        }
                    )
                    crossed = [band for band in bands if utilization_bp >= band * 100]
                    highest_band = max(crossed) if crossed else 0
                    new_last_notified = last_notified
                    if (
                        highest_band > last_notified
                        and email is not None
                        and bool((self.config.get("email_delivery") or {}).get("enabled"))
                    ):
                        with self.database.transaction(connection):
                            queued = self._queue_alert(
                                connection,
                                email,
                                policy,
                                period_key=period_key,
                                band=highest_band,
                                converted_minor=converted_minor,
                                projected_minor=projected_minor,
                                utilization_basis_points=utilization_bp,
                                now=current,
                            )
                        if queued:
                            new_last_notified = highest_band
                            alerted.append(
                                {
                                    "policy_id": policy["id"],
                                    "band_percent": highest_band,
                                    "utilization_percent": str(
                                        Decimal(utilization_bp) / Decimal(100)
                                    ),
                                }
                            )
                        elif connection.execute(
                            """
                            SELECT 1 FROM fiscal_threshold_notifications
                            WHERE policy_id = ? AND policy_version = ?
                              AND period_key = ? AND band_percent = ?
                            """,
                            (
                                policy["id"],
                                int(policy["version"]),
                                period_key,
                                highest_band,
                            ),
                        ).fetchone() is not None:
                            # The outbox insert and state update are separate
                            # commits. Recover the high-water mark after a
                            # crash without enqueueing a second email.
                            new_last_notified = highest_band
                    with self.database.transaction(connection):
                        self._save_state(
                            connection,
                            policy,
                            period_key=period_key,
                            period_start=period_start,
                            period_end=period_end,
                            converted_minor=converted_minor,
                            projected_minor=projected_minor,
                            utilization_basis_points=utilization_bp,
                            highest_band=highest_band,
                            last_notified_band=new_last_notified,
                            source_totals=totals,
                            conversion=conversion,
                            rate_snapshot=rate_snapshot if needs_conversion else None,
                            error=None,
                            now=current,
                        )
                    evaluated.append(str(policy["id"]))
                except (BNRUnavailable, FiscalThresholdError) as error:
                    with self.database.transaction(connection):
                        self._save_state(
                            connection,
                            policy,
                            period_key=period_key,
                            period_start=period_start,
                            period_end=period_end,
                            converted_minor=0,
                            projected_minor=0,
                            utilization_basis_points=0,
                            highest_band=0,
                            last_notified_band=last_notified,
                            source_totals={},
                            conversion={},
                            rate_snapshot=rate_snapshot if rate_loaded else None,
                            error=str(error),
                            now=current,
                        )
        finally:
            connection.close()
        return {
            "evaluated_at": current,
            "period_key": period_key,
            "evaluated": evaluated,
            "alerts_queued": alerted,
        }

    def overview(self, *, now: float | None = None) -> dict[str, Any]:
        current = self._now() if now is None else float(now)
        self.evaluate_due(now=current, email_service=None)
        period_key, _, _ = _calendar_period(current)
        connection = self.database.connect()
        try:
            policies = connection.execute(
                "SELECT * FROM fiscal_threshold_policies ORDER BY id"
            ).fetchall()
            states = {
                str(row["policy_id"]): row
                for row in connection.execute(
                    "SELECT * FROM fiscal_threshold_states WHERE period_key = ?",
                    (period_key,),
                ).fetchall()
            }
            return {
                "period_key": period_key,
                "owner_alert_recipient_configured": bool(self._recipient()),
                "sender": "Coresome Billing <billing@coresome.eu>",
                "policies": [
                    self._policy_public(row, states.get(str(row["id"])))
                    for row in policies
                ],
            }
        finally:
            connection.close()

    def update_policy(
        self,
        policy_id: str,
        payload: Any,
        *,
        actor: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("confirm") is not True:
            raise FiscalThresholdError(
                400,
                "CONFIRMATION_REQUIRED",
                "Explicit confirmation is required before changing fiscal threshold monitoring",
            )
        identifier = str(policy_id or "").strip()
        currency = str(payload.get("threshold_currency") or "").strip().upper()
        if currency not in ALLOWED_CURRENCIES:
            raise FiscalThresholdError(400, "INVALID_THRESHOLD_CURRENCY", "Select RON, EUR or USD")
        enabled = payload.get("enabled")
        if not isinstance(enabled, bool):
            raise FiscalThresholdError(400, "INVALID_ENABLED_STATE", "Enabled must be a boolean")
        amount_text = str(payload.get("threshold_amount") or "").strip()
        threshold_minor: int | None = None
        if amount_text:
            try:
                amount = Decimal(amount_text)
                if (
                    not amount.is_finite()
                    or amount <= 0
                    or amount > Decimal("1000000000000")
                    or amount != amount.quantize(Decimal("0.01"))
                ):
                    raise InvalidOperation
                threshold_minor = int(
                    (amount * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                )
            except (InvalidOperation, ValueError):
                raise FiscalThresholdError(
                    400,
                    "INVALID_THRESHOLD_AMOUNT",
                    "Threshold amount must be positive with at most two decimal places",
                ) from None
        if enabled and threshold_minor is None:
            raise FiscalThresholdError(
                400,
                "THRESHOLD_AMOUNT_REQUIRED",
                "Enter the confirmed threshold amount before enabling monitoring",
            )
        raw_bands = payload.get("warning_percentages")
        if not isinstance(raw_bands, list) or not (1 <= len(raw_bands) <= 5):
            raise FiscalThresholdError(
                400,
                "INVALID_WARNING_BANDS",
                "Provide between one and five warning percentages",
            )
        try:
            bands = sorted({int(value) for value in raw_bands})
        except (TypeError, ValueError):
            bands = []
        if not bands or any(value <= 0 or value > 200 for value in bands):
            raise FiscalThresholdError(
                400,
                "INVALID_WARNING_BANDS",
                "Warning bands must be whole percentages between 1 and 200",
            )
        evidence_ref = str(payload.get("evidence_ref") or "").strip()
        if len(evidence_ref) < 8 or len(evidence_ref) > 500:
            raise FiscalThresholdError(
                400,
                "APPROVAL_EVIDENCE_REQUIRED",
                "Record the official rule, administrator declaration or company turnover report reference",
            )

        def optional_turnover(field: str) -> tuple[bool, int | None]:
            if field not in payload:
                return False, None
            raw_text = str(payload.get(field) or "").strip()
            if not raw_text:
                return True, None
            try:
                value = Decimal(raw_text)
                if (
                    not value.is_finite()
                    or value < 0
                    or value > Decimal("1000000000000")
                    or value != value.quantize(Decimal("0.01"))
                ):
                    raise InvalidOperation
                return True, int(
                    (value * Decimal(100)).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
            except (InvalidOperation, ValueError):
                raise FiscalThresholdError(
                    400,
                    "INVALID_EXTERNAL_TURNOVER",
                    "Other company turnover must be zero or positive with at most two decimal places",
                ) from None

        current_external_provided, current_external = optional_turnover(
            "current_external_turnover"
        )
        prior_external_provided, prior_external = optional_turnover(
            "prior_external_turnover"
        )
        current = self._now() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT * FROM fiscal_threshold_policies WHERE id = ?",
                    (identifier,),
                ).fetchone()
                if existing is None:
                    raise FiscalThresholdError(404, "THRESHOLD_POLICY_NOT_FOUND", "Fiscal threshold policy not found")
                saved_current_external = (
                    current_external
                    if current_external_provided
                    else existing["current_external_turnover_minor"]
                )
                saved_prior_external = (
                    prior_external
                    if prior_external_provided
                    else existing["prior_external_turnover_minor"]
                )
                changed_basis = (
                    threshold_minor != existing["threshold_amount_minor"]
                    or currency != existing["threshold_currency"]
                    or saved_current_external
                    != existing["current_external_turnover_minor"]
                    or saved_prior_external
                    != existing["prior_external_turnover_minor"]
                )
                new_version = int(existing["version"]) + 1
                connection.execute(
                    """
                    UPDATE fiscal_threshold_policies
                    SET version = ?, threshold_amount_minor = ?, threshold_currency = ?,
                        warning_percentages_json = ?, enabled = ?, evidence_ref = ?,
                        current_external_turnover_minor = ?,
                        prior_external_turnover_minor = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        new_version,
                        threshold_minor,
                        currency,
                        json.dumps(bands),
                        int(enabled),
                        evidence_ref,
                        saved_current_external,
                        saved_prior_external,
                        current,
                        identifier,
                    ),
                )
                if changed_basis:
                    connection.execute(
                        "UPDATE fiscal_threshold_states SET policy_version = ?, last_notified_band = NULL WHERE policy_id = ?",
                        (new_version, identifier),
                    )
                else:
                    connection.execute(
                        "UPDATE fiscal_threshold_states SET policy_version = ? WHERE policy_id = ?",
                        (new_version, identifier),
                    )
                connection.execute(
                    """
                    INSERT INTO audit_events(
                        actor_user_id, actor_role, action, target_type, target_id,
                        outcome, detail_json, created_at
                    ) VALUES (?, 'admin', 'admin.fiscal_threshold_updated',
                              'fiscal_threshold_policy', ?, 'success', ?, ?)
                    """,
                    (
                        actor,
                        identifier,
                        json.dumps(
                            {
                                "version": new_version,
                                "threshold_amount_minor": threshold_minor,
                                "threshold_currency": currency,
                                "warning_percentages": bands,
                                "enabled": enabled,
                                "evidence_ref": evidence_ref,
                                "current_external_turnover_minor": saved_current_external,
                                "prior_external_turnover_minor": saved_prior_external,
                            },
                            sort_keys=True,
                        ),
                        current,
                    ),
                )
        finally:
            connection.close()
        return self.overview(now=current)
