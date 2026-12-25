from __future__ import annotations

import json
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Callable

from .money import UNITS_PER_USD, units_to_display
from .pricing import legacy_quote_snapshot, normalize_snapshot, quote_snapshot


LEVEL_RANK = {"NONE": 0, "LOW": 1, "EARLY": 2, "CRITICAL": 3, "EXHAUSTED": 4}
ACTIVE_BILLING_STATUSES = ("READY", "STOPPING", "STOPPED", "STARTING", "INTERRUPTED")


class BalanceNotificationError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code


def _quantize_units(value: Decimal) -> int:
    return int(
        (value * Decimal(UNITS_PER_USD)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _runtime_text(seconds: int) -> str:
    if seconds <= 0:
        return "less than one hour"
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes = max(1, remainder // 60) if hours == 0 and remainder else remainder // 60
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} hour" + ("" if hours == 1 else "s"))
    if minutes:
        parts.append(f"{minutes} minute" + ("" if minutes == 1 else "s"))
    return " and ".join(parts) or "less than one minute"


class BalanceNotificationManager:
    """Usage-aware, persistent notification episodes for service-credit balances."""

    def __init__(
        self,
        database: Any,
        billing_config: dict[str, Any],
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.billing_config = billing_config
        self.clock = clock or __import__("time").time
        self.founder_notifications: Any | None = None

    def _now(self) -> float:
        return float(self.clock())

    @staticmethod
    def _quote(row: Any) -> dict[str, Any]:
        pricing = normalize_snapshot(json.loads(row["pricing_json"] or "{}"))
        if int(pricing.get("engine_version") or 1) >= 3:
            return quote_snapshot(
                pricing,
                gpu_count=int(row["gpu_count"]),
                storage_gb=int(row["storage_gb"]),
                vcpus=int(row["vcpus"]),
                memory_mb=int(row["memory_mb"]),
                gpu_hour_override_usd=pricing.get("mixed_rate_total_gpu_hour_usd"),
            )
        return legacy_quote_snapshot(
            pricing,
            gpu_count=int(row["gpu_count"]),
            vcpus=int(row["vcpus"]),
            memory_mb=int(row["memory_mb"]),
            storage_gb=int(row["storage_gb"]),
        )

    def _billable_usage(
        self, connection: Any, user_id: str
    ) -> tuple[Decimal, list[str]]:
        placeholders = ",".join("?" for _ in ACTIVE_BILLING_STATUSES)
        rows = connection.execute(
            f"""
            SELECT * FROM deployments
            WHERE user_id = ? AND funding_mode = 'REAL'
              AND status IN ({placeholders})
            ORDER BY created_at ASC
            """,
            (user_id, *ACTIVE_BILLING_STATUSES),
        ).fetchall()
        total_hour = Decimal("0")
        resources: list[str] = []
        for row in rows:
            quote = self._quote(row)
            selected = (
                quote.get("stopped_totals") or {}
                if row["status"] == "STOPPED"
                else quote["totals"]
            )
            hourly = Decimal(str(selected.get("per_hour_usd") or 0))
            if hourly <= 0:
                continue
            total_hour += hourly
            name = str(row["name"] or row["id"])[:120]
            if row["status"] == "STOPPED":
                resources.append(
                    f"Retained encrypted storage for {name} "
                    f"({int(row['storage_gb'])} GiB) — ${hourly:.4f}/hour"
                )
            else:
                resources.append(
                    f"{name} — {int(row['gpu_count'])} GPU"
                    f"{'s' if int(row['gpu_count']) != 1 else ''}, "
                    f"{int(row['storage_gb'])} GiB storage — ${hourly:.4f}/hour"
                )
        return total_hour, resources

    @staticmethod
    def _grant_order(row: Any) -> tuple[Decimal, str]:
        return Decimal(str(row["expires_at"])), str(row["id"])

    def _estimate_remaining_seconds(
        self,
        *,
        paid_units: int,
        grant_rows: list[Any],
        pending_units: int,
        hourly_units: Decimal,
        now: float,
    ) -> int | None:
        if hourly_units <= 0:
            return None
        paid = Decimal(max(0, int(paid_units)))
        grants = [
            {
                "expires": max(Decimal("0"), Decimal(str(row["expires_at"])) - Decimal(str(now))),
                "remaining": Decimal(max(0, int(row["balance_units"] or 0))),
                "order": self._grant_order(row),
            }
            for row in sorted(grant_rows, key=self._grant_order)
        ]

        def consume(units: Decimal) -> Decimal:
            nonlocal paid
            left = max(Decimal("0"), units)
            for grant in sorted(grants, key=lambda item: item["order"]):
                if left <= 0:
                    break
                take = min(left, grant["remaining"])
                grant["remaining"] -= take
                left -= take
            if left > 0:
                paid_take = min(left, paid)
                paid -= paid_take
                left -= paid_take
            return left

        # Open, uncharged usage is committed before the future forecast.
        consume(Decimal(max(0, int(pending_units))))
        elapsed = Decimal("0")
        rate_per_second = hourly_units / Decimal(3600)
        while rate_per_second > 0:
            remaining = paid + sum(
                (grant["remaining"] for grant in grants), Decimal("0")
            )
            if remaining <= 0:
                return int(elapsed.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            future = sorted(
                (
                    grant["expires"]
                    for grant in grants
                    if grant["expires"] > elapsed and grant["remaining"] > 0
                )
            )
            seconds_to_zero = remaining / rate_per_second
            if not future or elapsed + seconds_to_zero <= future[0]:
                return int(
                    (elapsed + seconds_to_zero).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
            expiry = future[0]
            consume((expiry - elapsed) * rate_per_second)
            elapsed = expiry
            for grant in grants:
                if grant["expires"] <= elapsed:
                    grant["remaining"] = Decimal("0")
        return None

    def settings(self, connection: Any | None = None) -> dict[str, int]:
        owns = connection is None
        if connection is None:
            connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM balance_notification_settings WHERE id = 1"
            ).fetchone()
            if row is not None:
                return {
                    "low_balance_threshold_units": int(row["low_balance_threshold_units"]),
                    "early_warning_seconds": int(row["early_warning_seconds"]),
                    "critical_warning_seconds": int(row["critical_warning_seconds"]),
                }
        finally:
            if owns:
                connection.close()
        low = Decimal(str(self.billing_config.get("low_balance_threshold_usd") or "5.00"))
        return {
            "low_balance_threshold_units": _quantize_units(low),
            "early_warning_seconds": 3 * 3600,
            "critical_warning_seconds": 3600,
        }

    def public_settings(self, connection: Any | None = None) -> dict[str, Any]:
        values = self.settings(connection)
        return {
            "low_balance_threshold_usd": units_to_display(
                values["low_balance_threshold_units"]
            ),
            "early_warning_hours": values["early_warning_seconds"] / 3600,
            "critical_warning_hours": values["critical_warning_seconds"] / 3600,
        }

    def update_settings(
        self, payload: dict[str, Any], *, actor: str, now: float | None = None
    ) -> dict[str, Any]:
        current = self.public_settings()
        try:
            low = Decimal(str(payload.get("low_balance_threshold_usd", current["low_balance_threshold_usd"])))
            early = Decimal(str(payload.get("early_warning_hours", current["early_warning_hours"])))
            critical = Decimal(str(payload.get("critical_warning_hours", current["critical_warning_hours"])))
        except (InvalidOperation, ValueError) as error:
            raise BalanceNotificationError(
                400, "INVALID_BALANCE_THRESHOLD", "Balance warning thresholds must be numbers"
            ) from error
        if low <= 0 or low > Decimal("1000"):
            raise BalanceNotificationError(
                400,
                "INVALID_BALANCE_THRESHOLD",
                "Low-balance threshold must be greater than $0 and at most $1,000",
            )
        if early <= 0 or critical <= 0 or critical > early or early > Decimal("168"):
            raise BalanceNotificationError(
                400,
                "INVALID_BALANCE_THRESHOLD",
                "Runtime thresholds must satisfy 0 < critical <= early <= 168 hours",
            )
        values = (
            _quantize_units(low),
            int((early * Decimal(3600)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            int((critical * Decimal(3600)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            str(actor)[:200],
            float(self._now() if now is None else now),
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE balance_notification_settings
                    SET low_balance_threshold_units = ?,
                        early_warning_seconds = ?,
                        critical_warning_seconds = ?,
                        updated_by = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    values,
                )
        finally:
            connection.close()
        return self.public_settings()

    def evaluate_user(self, user_id: str) -> dict[str, Any]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                settings = self.settings(connection)
                hourly_usd, resources = self._billable_usage(connection, user_id)
                hourly_units = (
                    hourly_usd * Decimal(UNITS_PER_USD)
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                paid_units = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units), 0) FROM real_credit_ledger WHERE user_id = ?",
                        (user_id,),
                    ).fetchone()[0]
                    or 0
                )
                grant_rows = connection.execute(
                    """
                    SELECT g.id, g.expires_at,
                           COALESCE((
                               SELECT SUM(l.amount_units)
                               FROM promotional_credit_ledger l
                               WHERE l.grant_id = g.id
                           ), 0) AS balance_units
                    FROM promotional_credit_grants g
                    WHERE g.user_id = ? AND g.revoked_at IS NULL
                      AND g.expires_at > ?
                    ORDER BY g.expires_at ASC, g.id ASC
                    """,
                    (user_id, now),
                ).fetchall()
                grant_rows = [
                    row for row in grant_rows if int(row["balance_units"] or 0) > 0
                ]
                promotional_units = sum(int(row["balance_units"] or 0) for row in grant_rows)
                pending = connection.execute(
                    """
                    SELECT COALESCE(SUM(u.cost_usd), 0)
                    FROM usage_snapshots u
                    JOIN deployments d ON d.id = u.deployment_id
                    WHERE u.user_id = ? AND u.stopped_at IS NULL
                      AND d.funding_mode = 'REAL'
                    """,
                    (user_id,),
                ).fetchone()[0]
                pending_units = _quantize_units(Decimal(str(pending or 0)))
                available_units = paid_units + promotional_units - pending_units
                estimate = self._estimate_remaining_seconds(
                    paid_units=paid_units,
                    grant_rows=grant_rows,
                    pending_units=pending_units,
                    hourly_units=hourly_units,
                    now=now,
                )
                state = connection.execute(
                    "SELECT * FROM balance_notification_states WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                previous_units = (
                    int(state["last_available_units"])
                    if state is not None and state["last_available_units"] is not None
                    else None
                )
                episode_active = bool(state["episode_active"]) if state is not None else False
                episode_id = str(state["episode_id"] or "") if state is not None else ""
                last_notified = str(state["last_notified_level"] or "NONE") if state is not None else "NONE"
                suppress_above = (
                    int(state["suppress_above_units"])
                    if state is not None and state["suppress_above_units"] is not None
                    else None
                )
                active = hourly_units > 0
                topup_suppressed = bool(
                    active and suppress_above is not None and available_units >= suppress_above
                )
                if suppress_above is not None and (
                    not active or available_units < suppress_above
                ):
                    suppress_above = None
                healthy = active and available_units > settings["low_balance_threshold_units"] and (
                    estimate is None or estimate > settings["early_warning_seconds"]
                )

                desired = "NONE"
                if active and not topup_suppressed and available_units > 0:
                    if estimate is not None and estimate <= settings["critical_warning_seconds"]:
                        desired = "CRITICAL"
                    elif estimate is not None and estimate <= settings["early_warning_seconds"]:
                        desired = "EARLY"
                    elif (
                        available_units <= settings["low_balance_threshold_units"]
                        and previous_units is not None
                        and previous_units > settings["low_balance_threshold_units"]
                        and available_units < previous_units
                    ):
                        desired = "LOW"

                if not active or healthy:
                    episode_active = False
                    episode_id = ""
                    current_level = "NONE"
                    last_notified = "NONE"
                    episode_started_at = None
                    suppress_above = None
                else:
                    current_level = desired if desired != "NONE" else (
                        str(state["current_level"] or "NONE") if state is not None else "NONE"
                    )
                    if not episode_active and desired != "NONE":
                        episode_active = True
                        episode_id = f"ep-{uuid.uuid4()}"
                        episode_started_at = now
                        last_notified = "NONE"
                    else:
                        episode_started_at = (
                            state["episode_started_at"] if state is not None else None
                        )
                    if episode_active and LEVEL_RANK.get(desired, 0) > LEVEL_RANK.get(last_notified, 0):
                        connection.execute(
                            """
                            INSERT OR IGNORE INTO billing_notification_events(
                                id, user_id, identity, kind, deduplication_key,
                                payload_json, status, created_at
                            ) VALUES (?, ?, 'billing', 'LOW_BALANCE', ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
                            """,
                            (
                                f"notif-{uuid.uuid4()}",
                                user_id,
                                f"balance:{user_id}:{episode_id}:{desired}",
                                json.dumps(
                                    {
                                        "available_usd": units_to_display(max(0, available_units)),
                                        "billable_resources": resources,
                                        "current_hourly_spending_usd": format(hourly_usd, ".4f"),
                                        "estimated_remaining_seconds": estimate,
                                        "estimated_runtime": _runtime_text(estimate or 0),
                                        "warning_level": desired,
                                    },
                                    sort_keys=True,
                                ),
                                now,
                            ),
                        )
                        last_notified = desired
                connection.execute(
                    """
                    INSERT INTO balance_notification_states(
                        user_id, episode_id, episode_active, current_level,
                        last_notified_level, last_available_units,
                        suppress_above_units,
                        hourly_rate_units, estimated_remaining_seconds,
                        active_usage, episode_started_at, last_notified_at,
                        last_evaluated_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        episode_id = excluded.episode_id,
                        episode_active = excluded.episode_active,
                        current_level = excluded.current_level,
                        last_notified_level = excluded.last_notified_level,
                        last_available_units = excluded.last_available_units,
                        suppress_above_units = excluded.suppress_above_units,
                        hourly_rate_units = excluded.hourly_rate_units,
                        estimated_remaining_seconds = excluded.estimated_remaining_seconds,
                        active_usage = excluded.active_usage,
                        episode_started_at = excluded.episode_started_at,
                        last_notified_at = CASE WHEN excluded.last_notified_level <> ?
                            THEN excluded.updated_at ELSE balance_notification_states.last_notified_at END,
                        last_evaluated_at = excluded.last_evaluated_at,
                        updated_at = excluded.updated_at
                    """,
                    (
                        user_id,
                        episode_id or None,
                        int(episode_active),
                        current_level,
                        last_notified,
                        int(available_units),
                        suppress_above,
                        int(hourly_units),
                        estimate,
                        int(active),
                        episode_started_at,
                        now if last_notified != "NONE" else None,
                        now,
                        now,
                        str(state["last_notified_level"] or "NONE") if state is not None else "NONE",
                    ),
                )
                return {
                    "active_usage": active,
                    "available_units": available_units,
                    "current_level": current_level,
                    "estimated_remaining_seconds": estimate,
                    "hourly_rate_units": int(hourly_units),
                    "resources": resources,
                    "low_balance": active
                    and available_units <= settings["low_balance_threshold_units"],
                }
        finally:
            connection.close()

    def record_exhaustion(
        self,
        user_id: str,
        *,
        stopped_resource: str,
        retained_storage_gb: int,
    ) -> bool:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                state = connection.execute(
                    "SELECT * FROM balance_notification_states WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                if state is not None and str(state["last_notified_level"] or "") == "EXHAUSTED":
                    return False
                episode_id = (
                    str(state["episode_id"])
                    if state is not None and bool(state["episode_active"]) and state["episode_id"]
                    else f"ep-{uuid.uuid4()}"
                )
                paid_units = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units), 0) FROM real_credit_ledger WHERE user_id = ?",
                        (user_id,),
                    ).fetchone()[0]
                    or 0
                )
                promotional_units = int(
                    connection.execute(
                        """
                        SELECT COALESCE(SUM(COALESCE((
                            SELECT SUM(l.amount_units) FROM promotional_credit_ledger l
                            WHERE l.grant_id = g.id
                        ), 0)), 0)
                        FROM promotional_credit_grants g
                        WHERE g.user_id = ? AND g.revoked_at IS NULL AND g.expires_at > ?
                        """,
                        (user_id, now),
                    ).fetchone()[0]
                    or 0
                )
                pending = connection.execute(
                    """
                    SELECT COALESCE(SUM(u.cost_usd), 0)
                    FROM usage_snapshots u
                    JOIN deployments d ON d.id = u.deployment_id
                    WHERE u.user_id = ? AND u.stopped_at IS NULL
                      AND d.funding_mode = 'REAL'
                    """,
                    (user_id,),
                ).fetchone()[0]
                available_units = paid_units + promotional_units - _quantize_units(
                    Decimal(str(pending or 0))
                )
                resources = [
                    f"{stopped_resource}: running compute stopped; GPU capacity was released",
                    (
                        f"Encrypted storage: {max(0, int(retained_storage_gb))} GiB retained "
                        "and billed under the disclosed storage policy until you add credits or terminate"
                    ),
                ]
                inserted = connection.execute(
                    """
                    INSERT OR IGNORE INTO billing_notification_events(
                        id, user_id, identity, kind, deduplication_key,
                        payload_json, status, created_at
                    ) VALUES (?, ?, 'billing', 'BALANCE_EXHAUSTED', ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
                    """,
                    (
                        f"notif-{uuid.uuid4()}",
                        user_id,
                        f"balance:{user_id}:{episode_id}:EXHAUSTED",
                        json.dumps(
                            {
                                "available_usd": units_to_display(max(0, available_units)),
                                "billable_resources": resources,
                                "current_hourly_spending_usd": "0.0000",
                                "estimated_runtime": "zero credit remaining",
                                "warning_level": "EXHAUSTED",
                            },
                            sort_keys=True,
                        ),
                        now,
                    ),
                )
                if inserted.rowcount and self.founder_notifications is not None:
                    prior_hourly = (
                        int(state["hourly_rate_units"] or 0)
                        if state is not None and "hourly_rate_units" in state.keys()
                        else 0
                    )
                    self.founder_notifications.capture_credit_exhausted(
                        connection,
                        user_id=user_id,
                        stopped_resource=stopped_resource,
                        retained_storage_gb=retained_storage_gb,
                        available_usd="$"
                        + units_to_display(max(0, available_units), digits=2),
                        hourly_usd="$" + units_to_display(prior_hourly, digits=2),
                        now=now,
                    )
                connection.execute(
                    """
                    INSERT INTO balance_notification_states(
                        user_id, episode_id, episode_active, current_level,
                        last_notified_level, last_available_units,
                        hourly_rate_units, estimated_remaining_seconds,
                        active_usage, episode_started_at, last_notified_at,
                        last_evaluated_at, updated_at
                    ) VALUES (?, ?, 1, 'EXHAUSTED', 'EXHAUSTED', ?, 0, 0, 1, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        episode_id = excluded.episode_id,
                        episode_active = 1,
                        current_level = 'EXHAUSTED',
                        last_notified_level = 'EXHAUSTED',
                        last_available_units = excluded.last_available_units,
                        estimated_remaining_seconds = 0,
                        last_notified_at = excluded.last_notified_at,
                        last_evaluated_at = excluded.last_evaluated_at,
                        updated_at = excluded.updated_at
                    """,
                    (
                        user_id,
                        episode_id,
                        int(available_units),
                        now,
                        now,
                        now,
                        now,
                    ),
                )
                return bool(inserted.rowcount)
        finally:
            connection.close()

    def rearm_after_topup(self, user_id: str) -> None:
        """Clear the current episode without turning a purchase into a warning."""
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                paid_units = int(
                    connection.execute(
                        "SELECT COALESCE(SUM(amount_units), 0) FROM real_credit_ledger WHERE user_id = ?",
                        (user_id,),
                    ).fetchone()[0]
                    or 0
                )
                promotional_units = int(
                    connection.execute(
                        """
                        SELECT COALESCE(SUM(COALESCE((
                            SELECT SUM(l.amount_units) FROM promotional_credit_ledger l
                            WHERE l.grant_id = g.id
                        ), 0)), 0)
                        FROM promotional_credit_grants g
                        WHERE g.user_id = ? AND g.revoked_at IS NULL AND g.expires_at > ?
                        """,
                        (user_id, now),
                    ).fetchone()[0]
                    or 0
                )
                pending = connection.execute(
                    """
                    SELECT COALESCE(SUM(u.cost_usd), 0)
                    FROM usage_snapshots u
                    JOIN deployments d ON d.id = u.deployment_id
                    WHERE u.user_id = ? AND u.stopped_at IS NULL
                      AND d.funding_mode = 'REAL'
                    """,
                    (user_id,),
                ).fetchone()[0]
                available_units = paid_units + promotional_units - _quantize_units(
                    Decimal(str(pending or 0))
                )
                connection.execute(
                    """
                    INSERT INTO balance_notification_states(
                        user_id, episode_id, episode_active, current_level,
                        last_notified_level, last_available_units,
                        suppress_above_units, hourly_rate_units,
                        estimated_remaining_seconds, active_usage,
                        episode_started_at, last_notified_at,
                        last_evaluated_at, updated_at
                    ) VALUES (?, NULL, 0, 'NONE', 'NONE', ?, ?, 0, NULL, 0, NULL, NULL, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        episode_id = NULL,
                        episode_active = 0,
                        current_level = 'NONE',
                        last_notified_level = 'NONE',
                        last_available_units = excluded.last_available_units,
                        suppress_above_units = excluded.suppress_above_units,
                        hourly_rate_units = 0,
                        estimated_remaining_seconds = NULL,
                        active_usage = 0,
                        episode_started_at = NULL,
                        last_notified_at = NULL,
                        last_evaluated_at = excluded.last_evaluated_at,
                        updated_at = excluded.updated_at
                    """,
                    (
                        user_id,
                        int(available_units),
                        max(0, int(available_units)),
                        now,
                        now,
                    ),
                )
        finally:
            connection.close()

    def evaluate_due(self, *, interval_seconds: float = 60.0) -> dict[str, int]:
        connection = self.database.connect()
        try:
            last = connection.execute(
                "SELECT MAX(last_evaluated_at) FROM balance_notification_states"
            ).fetchone()[0]
            if last is not None and float(last) > self._now() - max(10.0, interval_seconds):
                return {"accounts_evaluated": 0}
            users = connection.execute(
                """
                SELECT id FROM users
                UNION
                SELECT user_id FROM balance_notification_states
                """
            ).fetchall()
        finally:
            connection.close()
        count = 0
        for row in users:
            self.evaluate_user(str(row[0]))
            count += 1
        return {"accounts_evaluated": count}
