from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import time
from typing import Any

from .alerting import (
    CATEGORY_DEFINITIONS,
    DEFAULT_THRESHOLDS,
    SENSITIVE_KEY_RE,
    _safe_value,
    default_settings,
    public_settings,
    validate_settings,
)
from .database import Database


TEST_REQUEST_RE = re.compile(r"^[0-9a-f]{16,64}$")
MONITOR_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
ALLOWED_TEST_STATUSES = {"delivered", "failed", "pending_credentials"}
FOUNDER_RELAY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,180}$")
FOUNDER_RELAY_STATUSES = {"delivered", "failed", "failed_permanent", "pending_credentials"}
FAILURE_EVENT_ALERT_WINDOW_S = 3600
COMMERCIAL_OBSERVATION_PREFIXES = ("billing.", "email.", "security.", "platform.database")
COMMERCIAL_OBSERVATION_MAX_AGE_S = 1800


def _clean(value: Any, *, depth: int = 0, limit: int = 1000) -> Any:
    """Bound and redact monitor-provided data before persistence/display."""
    if depth > 7:
        return None
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        numeric = float(value)
        return value if math.isfinite(numeric) else None
    if isinstance(value, str):
        return _safe_value(value)[:limit]
    if isinstance(value, list):
        return [
            _clean(item, depth=depth + 1, limit=limit)
            for item in value[:200]
        ]
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in list(value.items())[:200]:
            clean_key = _safe_value(key)[:100]
            if clean_key:
                result[clean_key] = (
                    "[redacted]"
                    if SENSITIVE_KEY_RE.search(str(key))
                    or SENSITIVE_KEY_RE.search(clean_key)
                    else _clean(item, depth=depth + 1, limit=limit)
                )
        return result
    return _safe_value(value)[:limit]


def _parse_iso(value: object) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def build_fleet_observations(
    overview: dict[str, Any], settings: dict[str, Any], *, now: float | None = None
) -> list[dict[str, Any]]:
    """Build alert observations from one authoritative scheduler snapshot.

    Only measurements relevant to operator response are included. No customer
    identity, command payload, secret, or file content is copied into email.
    """
    observed = time.time() if now is None else float(now)
    thresholds = {**DEFAULT_THRESHOLDS, **(settings.get("thresholds") or {})}
    observations: list[dict[str, Any]] = []
    hosts = overview.get("hosts") if isinstance(overview.get("hosts"), list) else []
    gpus = overview.get("gpus") if isinstance(overview.get("gpus"), list) else []
    instances = (
        overview.get("instances")
        if isinstance(overview.get("instances"), list)
        else []
    )

    online_hosts: set[str] = set()
    for host in hosts:
        if not isinstance(host, dict):
            continue
        host_id = str(host.get("host_id") or "unknown-host")
        name = str(host.get("name") or host_id)
        status = str(host.get("status") or "UNKNOWN").upper()
        if status == "ONLINE":
            online_hosts.add(host_id)
        else:
            observations.append(
                {
                    "category": "fleet.host_offline",
                    "subject_id": host_id,
                    "subject_name": name,
                    "condition": f"status:{status}",
                    "host": host_id,
                    "service": name,
                    "severity": "critical",
                    "summary": f"{name} is reporting {status} instead of ONLINE.",
                    "measured": {
                        "status": status,
                        "last_seen": host.get("last_seen"),
                        "agent_version": host.get("agent_version"),
                    },
                }
            )
        storage = host.get("storage") if isinstance(host.get("storage"), dict) else {}
        available = storage.get("physical_available_bytes")
        if available is None and host.get("disk_free_gb") is not None:
            try:
                available = int(float(host["disk_free_gb"]) * 1024**3)
            except (TypeError, ValueError):
                available = None
        if available is not None and float(available) < float(thresholds["storage_free_bytes"]):
            observations.append(
                {
                    "category": "fleet.storage_capacity",
                    "subject_id": host_id,
                    "subject_name": name,
                    "condition": "physical_available_below_threshold",
                    "host": host_id,
                    "service": name,
                    "severity": "error",
                    "summary": f"{name} has less storage available than the configured critical threshold.",
                    "measured": {
                        "available_bytes": int(available),
                        "threshold_bytes": int(thresholds["storage_free_bytes"]),
                        "remaining_uncommitted_bytes": storage.get(
                            "remaining_uncommitted_bytes"
                        ),
                    },
                }
            )

        reserve = int(storage.get("mandatory_reserve_bytes") or 0)
        workspace_available = int(storage.get("workspace_filesystem_available_bytes") or 0)
        allocatable = int(storage.get("included_allocatable_bytes") or 0)
        if reserve > 0 and allocatable < int(thresholds["storage_free_bytes"]):
            observations.append({
                "category": "fleet.storage_capacity",
                "subject_id": host_id,
                "subject_name": name,
                "condition": "workspace_capacity_near_reserve",
                "host": host_id,
                "service": name,
                "severity": "error" if workspace_available <= reserve else "warning",
                "summary": f"{name} has low SSD capacity for new workspaces after reserves and commitments.",
                "measured": {
                    "available_bytes": workspace_available,
                    "mandatory_reserve_bytes": reserve,
                    "outstanding_reserved_bytes": storage.get("workspace_outstanding_bytes"),
                    "allocatable_bytes": allocatable,
                },
            })

    for gpu in gpus:
        if not isinstance(gpu, dict):
            continue
        uuid = str(gpu.get("uuid") or "unknown-gpu")
        host_id = str(gpu.get("host_id") or "unknown-host")
        model = str(gpu.get("model") or "NVIDIA GPU")
        display = f"{model} {uuid[:16]} on {gpu.get('host_name') or host_id}"
        health = str(gpu.get("health_status") or "unknown").lower()
        detail = str(gpu.get("health_detail") or "")
        xid_match = re.search(r"(?i)\bxid\s*[:#-]?\s*([0-9]+)", detail)
        if health not in {"ok", "unknown", "", "warning"} or (
            health == "warning" and xid_match
        ):
            category = "fleet.gpu_xid" if xid_match else "fleet.gpu_failure"
            observations.append(
                {
                    "category": category,
                    "subject_id": uuid,
                    "subject_name": display,
                    "condition": f"health:{health}",
                    "host": host_id,
                    "gpu": uuid,
                    "service": f"{host_id} GPU",
                    "severity": "critical",
                    "summary": detail or f"GPU health state is {health}.",
                    "measured": {
                        "gpu_model": model,
                        "health_status": health,
                        "xid": xid_match.group(1) if xid_match else None,
                        "temperature_c": gpu.get("temperature_c"),
                        "power_draw_w": gpu.get("power_draw_w"),
                    },
                }
            )
        if bool(gpu.get("operator_quarantine")):
            observations.append(
                {
                    "category": "fleet.gpu_quarantine",
                    "subject_id": uuid,
                    "subject_name": display,
                    "condition": "operator_quarantine",
                    "host": host_id,
                    "gpu": uuid,
                    "service": f"{host_id} GPU",
                    "severity": "warning",
                    "summary": str(
                        gpu.get("operator_quarantine_reason")
                        or "GPU is quarantined by an operator."
                    ),
                    "measured": {
                        "sanitization_status": gpu.get("sanitization_status"),
                        "quarantined_at": gpu.get(
                            "operator_quarantine_changed_at"
                        ),
                    },
                }
            )
        board = gpu.get("thermal") or {}
        incidents = {entry["kind"]:entry for entry in board.get("events") or []
                     if entry.get("kind") in {"urgent","slowdown","critical","persistent","maintenance",
                                              "inspection","unavailable","protecting"}
                     and 0 <= observed-entry["at"] <= 300}
        if board.get("status") in {"urgent","critical","inspection","unavailable","protecting"}:
            incidents[board["status"]] = board
        for kind, reading in incidents.items():
            observations.append({
                "category":"fleet.gpu_temperature", "condition":"thermal_"+kind,
                "subject_id":uuid,"subject_name":display,"host":host_id,"gpu":uuid,
                "service":f"{host_id} GPU",
                "severity":"critical" if kind in {"critical","inspection","unavailable"} else
                           "error" if kind in {"urgent","persistent","maintenance"} else "warning",
                "summary":f"{display} · {reading.get('reason') or kind} · {reading.get('role','unknown')} "
                          f"· cap {reading.get('cap','—')} W",
                "measured":{key:reading.get(key) for key in ("core","memory","margin","draw","cap","role","xid")}
            })
        temperature = gpu.get("temperature_c")
        if temperature is not None:
            try:
                hot = float(temperature) >= float(
                    thresholds["gpu_temperature_c"]
                )
            except (TypeError, ValueError):
                hot = False
            if hot:
                observations.append(
                    {
                        "category": "fleet.gpu_temperature",
                        "subject_id": uuid,
                        "subject_name": display,
                        "condition": "temperature_threshold",
                        "host": host_id,
                        "gpu": uuid,
                        "service": f"{host_id} GPU",
                        "severity": "warning",
                        "summary": f"GPU temperature reached {temperature} °C.",
                        "measured": {
                            "temperature_c": temperature,
                            "threshold_c": thresholds["gpu_temperature_c"],
                            "power_draw_w": gpu.get("power_draw_w"),
                            "power_limit_w": gpu.get("power_limit_w"),
                        },
                    }
                )
        if bool(gpu.get("orphaned_local_claim")):
            observations.append(
                {
                    "category": "workload.orphaned_container",
                    "subject_id": uuid,
                    "subject_name": display,
                    "condition": "orphaned_local_claim",
                    "host": host_id,
                    "gpu": uuid,
                    "service": f"{host_id} GPU",
                    "severity": "critical",
                    "summary": "A host-local claim exists without a matching scheduler claim.",
                    "measured": {"gpu_state": gpu.get("state")},
                }
            )
        sanitization = str(gpu.get("sanitization_status") or "")
        if sanitization == "recovery_required":
            observations.append(
                {
                    "category": "fleet.gpu_release_failure",
                    "subject_id": uuid,
                    "subject_name": display,
                    "condition": "recovery_required",
                    "host": host_id,
                    "gpu": uuid,
                    "service": f"{host_id} GPU",
                    "severity": "critical",
                    "summary": "GPU release is fenced and requires acknowledged recovery.",
                    "measured": {
                        "sanitization_status": sanitization,
                        "gpu_state": gpu.get("state"),
                    },
                }
            )
        if (
            host_id in online_hosts
            and bool(gpu.get("commercial_qualified"))
            and not gpu.get("instance_id")
            and not bool(gpu.get("operator_quarantine"))
            and str(gpu.get("state") or "").upper()
            not in {"MINING", "AVAILABLE", "RESERVED", "RENTED", "CLEANING"}
        ):
            observations.append(
                {
                    "category": "fleet.mining_interruption",
                    "subject_id": uuid,
                    "subject_name": display,
                    "condition": f"unexpected_state:{gpu.get('state')}",
                    "host": host_id,
                    "gpu": uuid,
                    "service": f"{host_id} GPU",
                    "severity": "warning",
                    "summary": "An unallocated qualified GPU is not mining or awaiting an allocation.",
                    "measured": {
                        "gpu_state": gpu.get("state"),
                        "hashrate_hs": gpu.get("hashrate_hs"),
                    },
                }
            )

    for instance in instances:
        if not isinstance(instance, dict):
            continue
        status = str(instance.get("status") or "").upper()
        if status not in {"FAILED", "INTERRUPTED"}:
            continue
        observed_at = _parse_iso(
            instance.get("updated_at") or instance.get("created_at")
        )
        if (
            status == "FAILED"
            and (
                observed_at is None
                or observed - observed_at > FAILURE_EVENT_ALERT_WINDOW_S
            )
        ):
            continue
        instance_id = str(instance.get("id") or "unknown-instance")
        category = (
            "workload.unexpected_termination"
            if status == "INTERRUPTED"
            or instance.get("ready_at") is not None
            else "workload.provisioning_failed"
        )
        observations.append(
            {
                "category": category,
                "subject_id": instance_id,
                "subject_name": f"Customer instance {instance_id[:12]}",
                "condition": f"status:{status}",
                "host": instance.get("host_id"),
                "service": "Coresome scheduler",
                "severity": "error",
                "one_shot": status == "FAILED",
                "summary": str(
                    instance.get("error")
                    or instance.get("status_reason")
                    or f"Customer workload entered {status}."
                ),
                "measured": {
                    "status": status,
                    "host_id": instance.get("host_id"),
                    "gpu_count": len(instance.get("gpus") or []),
                    "created_at": instance.get("created_at"),
                    "updated_at": instance.get("updated_at"),
                },
            }
        )
    return observations


class AlertingStore:
    def __init__(self, database: Database) -> None:
        self.database = database

    def _settings_row(self, connection) -> dict[str, Any] | None:
        row = connection.execute(
            "SELECT * FROM alert_notification_settings WHERE id = 1"
        ).fetchone()
        if row is None:
            return None
        try:
            stored = json.loads(row["settings_json"])
            settings = validate_settings(public_settings(stored))
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError("stored notification settings are invalid") from error
        return {
            "settings": public_settings(settings),
            "version": int(row["version"]),
            "updated_at": row["updated_at"],
            "updated_by": row["updated_by"],
        }

    def get_settings(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            row = self._settings_row(connection)
        finally:
            connection.close()
        if row is None:
            return public_settings(default_settings())
        return row["settings"]

    def update_settings(
        self, value: object, *, actor: str, now: float | None = None
    ) -> dict[str, Any]:
        observed = time.time() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = self._settings_row(connection)
                settings = validate_settings(
                    value,
                    base=(existing or {}).get("settings"),
                )
                public = public_settings(settings)
                connection.execute(
                    """
                    INSERT INTO alert_notification_settings(
                        id, settings_json, version, updated_at, updated_by
                    ) VALUES (1, ?, 1, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        settings_json = excluded.settings_json,
                        version = alert_notification_settings.version + 1,
                        updated_at = excluded.updated_at,
                        updated_by = excluded.updated_by
                    """,
                    (json.dumps(public, sort_keys=True), observed, actor),
                )
                row = self._settings_row(connection)
        finally:
            connection.close()
        assert row is not None
        return {
            "settings": row["settings"],
            "version": row["version"],
            "updated_at": datetime.fromtimestamp(
                float(row["updated_at"]), timezone.utc
            ).isoformat().replace("+00:00", "Z"),
            "updated_by": row["updated_by"],
        }

    def enqueue_test(
        self, request_id: str, *, actor: str, now: float | None = None
    ) -> dict[str, Any]:
        if not TEST_REQUEST_RE.fullmatch(request_id):
            raise ValueError("test request id is invalid")
        clean_actor = re.sub(r"[^A-Za-z0-9:_.-]", "", str(actor))[:80]
        if not clean_actor:
            raise ValueError("test requester is invalid")
        observed = time.time() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT OR IGNORE INTO alert_test_requests(
                        id, status, requested_by, requested_at
                    ) VALUES (?, 'queued', ?, ?)
                    """,
                    (request_id, clean_actor, observed),
                )
        finally:
            connection.close()
        return {
            "id": request_id,
            "status": "queued",
            "requested_at": datetime.fromtimestamp(
                observed, timezone.utc
            ).isoformat().replace("+00:00", "Z"),
        }

    def pending_tests(self, limit: int = 10) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT id, requested_by, requested_at
                FROM alert_test_requests
                WHERE status = 'queued'
                ORDER BY requested_at ASC
                LIMIT ?
                """,
                (max(1, min(int(limit), 25)),),
            ).fetchall()
        finally:
            connection.close()
        return [
            {
                "id": row["id"],
                "requested_by": row["requested_by"],
                "requested_at": datetime.fromtimestamp(
                    float(row["requested_at"]), timezone.utc
                ).isoformat().replace("+00:00", "Z"),
            }
            for row in rows
        ]

    def enqueue_founder_messages(
        self, messages: object, *, now: float | None = None
    ) -> dict[str, Any]:
        observed = time.time() if now is None else float(now)
        if not isinstance(messages, list) or not messages:
            raise ValueError("founder relay messages must be a non-empty list")
        if len(messages) > 50:
            raise ValueError("founder relay batch is too large")
        clean: list[dict[str, Any]] = []
        for raw in messages:
            if not isinstance(raw, dict):
                raise ValueError("founder relay message must be an object")
            message_id = str(raw.get("id") or "").strip()
            event_id = str(raw.get("event_id") or "").strip()
            recipient = str(raw.get("recipient_email") or "").strip().lower()
            subject = str(raw.get("subject") or "").strip()
            text_body = str(raw.get("text_body") or "")
            html_body = str(raw.get("html_body") or "")
            smtp_message_id = str(raw.get("message_id") or "").strip()
            if not FOUNDER_RELAY_ID_RE.fullmatch(message_id):
                raise ValueError("founder relay message id is invalid")
            if not FOUNDER_RELAY_ID_RE.fullmatch(event_id):
                raise ValueError("founder relay event id is invalid")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient) or len(recipient) > 254:
                raise ValueError("founder relay recipient is invalid")
            if not subject or len(subject) > 200:
                raise ValueError("founder relay subject is invalid")
            if not text_body or len(text_body) > 200_000 or len(html_body) > 300_000:
                raise ValueError("founder relay body is invalid")
            if not smtp_message_id or len(smtp_message_id) > 300:
                raise ValueError("founder relay Message-ID is invalid")
            clean.append(
                {
                    "id": message_id,
                    "event_id": event_id,
                    "recipient_email": recipient,
                    "subject": subject,
                    "text_body": text_body,
                    "html_body": html_body,
                    "message_id": smtp_message_id,
                }
            )
        connection = self.database.connect()
        inserted = 0
        try:
            with self.database.transaction(connection):
                for item in clean:
                    changed = connection.execute(
                        """
                        INSERT INTO alert_founder_messages(
                            id, event_id, recipient_email, subject, text_body,
                            html_body, message_id, status, attempts,
                            next_attempt_at, locked_until, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, NULL, ?, ?)
                        ON CONFLICT(id) DO UPDATE SET
                            status = 'pending', attempts = 0,
                            next_attempt_at = excluded.next_attempt_at,
                            locked_until = NULL, last_error = NULL,
                            updated_at = excluded.updated_at
                        WHERE alert_founder_messages.status <> 'delivered'
                        """,
                        (
                            item["id"],
                            item["event_id"],
                            item["recipient_email"],
                            item["subject"],
                            item["text_body"],
                            item["html_body"],
                            item["message_id"],
                            observed,
                            observed,
                            observed,
                        ),
                    )
                    inserted += int(changed.rowcount)
        finally:
            connection.close()
        return {"accepted": len(clean), "queued": inserted}

    def claim_founder_messages(
        self, host_id: str, *, limit: int = 20, now: float | None = None
    ) -> list[dict[str, Any]]:
        if not MONITOR_HOST_RE.fullmatch(host_id):
            raise ValueError("monitor host identity is invalid")
        observed = time.time() if now is None else float(now)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT * FROM alert_founder_messages
                    WHERE (
                        status = 'pending'
                        OR (status = 'failed' AND next_attempt_at IS NOT NULL
                            AND next_attempt_at <= ?)
                        OR (status = 'queued' AND locked_until IS NOT NULL
                            AND locked_until <= ?)
                    )
                    ORDER BY created_at ASC, id ASC LIMIT ?
                    """,
                    (observed, observed, max(1, min(int(limit), 25))),
                ).fetchall()
                result: list[dict[str, Any]] = []
                for row in rows:
                    changed = connection.execute(
                        """
                        UPDATE alert_founder_messages
                        SET status = 'queued', attempts = attempts + 1,
                            locked_until = ?, updated_at = ?
                        WHERE id = ?
                          AND (
                              status IN ('pending', 'failed')
                              OR (status = 'queued' AND locked_until <= ?)
                          )
                        """,
                        (observed + 300, observed, row["id"], observed),
                    )
                    if changed.rowcount != 1:
                        continue
                    result.append(
                        {
                            "id": str(row["id"]),
                            "event_id": str(row["event_id"]),
                            "recipient_email": str(row["recipient_email"]),
                            "subject": str(row["subject"]),
                            "text_body": str(row["text_body"]),
                            "html_body": str(row["html_body"]),
                            "message_id": str(row["message_id"]),
                            "attempt": int(row["attempts"] or 0) + 1,
                        }
                    )
                return result
        finally:
            connection.close()

    @staticmethod
    def _record_founder_results_connection(
        connection: Any, results: list[dict[str, Any]], now: float
    ) -> int:
        updated = 0
        for raw in results[:50]:
            if not isinstance(raw, dict):
                continue
            message_id = str(raw.get("id") or "")
            status = str(raw.get("status") or "")
            if not FOUNDER_RELAY_ID_RE.fullmatch(message_id):
                continue
            row = connection.execute(
                "SELECT * FROM alert_founder_messages WHERE id = ?",
                (message_id,),
            ).fetchone()
            if row is None or row["status"] == "delivered":
                continue
            error = _safe_value(raw.get("error") or "")[:400] or None
            delivered_at = row["delivered_at"]
            if status == "delivered":
                next_status = "delivered"
                next_attempt = None
                delivered_at = now
                error = None
            elif status == "pending_credentials":
                next_status = "pending"
                next_attempt = now + 300
            elif status == "failed_permanent" or bool(raw.get("permanent")):
                next_status = "failed_permanent"
                next_attempt = None
                error = error or "permanent_delivery_failure"
            elif status == "failed":
                next_status = "failed"
                attempt = max(1, int(row["attempts"] or 1))
                next_attempt = now + min(3600, 60 * (2 ** min(attempt - 1, 6)))
                error = error or "delivery_failed"
            else:
                continue
            updated += int(
                connection.execute(
                    """
                    UPDATE alert_founder_messages
                    SET status = ?, last_error = ?, next_attempt_at = ?,
                        locked_until = NULL, delivered_at = ?, updated_at = ?
                    WHERE id = ? AND status <> 'delivered'
                    """,
                    (
                        next_status,
                        error,
                        next_attempt,
                        delivered_at,
                        now,
                        message_id,
                    ),
                ).rowcount
            )
        return updated

    def founder_message_status(
        self, ids: list[str], *, now: float | None = None
    ) -> list[dict[str, Any]]:
        clean = [str(item) for item in ids if FOUNDER_RELAY_ID_RE.fullmatch(str(item))][:200]
        if not clean:
            return []
        placeholders = ",".join("?" for _ in clean)
        connection = self.database.connect()
        try:
            rows = connection.execute(
                f"SELECT * FROM alert_founder_messages WHERE id IN ({placeholders})",
                tuple(clean),
            ).fetchall()
        finally:
            connection.close()
        return [
            {
                "id": str(row["id"]),
                "status": str(row["status"]),
                "attempts": int(row["attempts"] or 0),
                "last_error": row["last_error"],
                "next_attempt_at": row["next_attempt_at"],
                "delivered_at": row["delivered_at"],
                "message_id": str(row["message_id"]),
            }
            for row in rows
        ]

    def record_sync(
        self,
        host_id: str,
        payload: dict[str, Any],
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        if not MONITOR_HOST_RE.fullmatch(host_id):
            raise ValueError("monitor host identity is invalid")
        observed = time.time() if now is None else float(now)
        generated_at = str(payload.get("generated_at") or "")[:64]
        generated_ts = _parse_iso(generated_at)
        if generated_ts is None:
            raise ValueError("external report generated_at is invalid")
        checks = payload.get("checks")
        if not isinstance(checks, dict) or len(checks) > 32:
            raise ValueError("external report checks must be a bounded object")
        failures = payload.get("failures")
        if failures is None:
            failures = []
        if not isinstance(failures, list) or len(failures) > 32:
            raise ValueError("external report failures must be a bounded list")

        report = {
            "host_id": host_id,
            "generated_at": datetime.fromtimestamp(
                generated_ts, timezone.utc
            ).isoformat().replace("+00:00", "Z"),
            "checks": _clean(checks),
            "failures": [str(item)[:80] for item in failures],
            "notification": _clean(payload.get("notification") or {}),
            "alert_state": _clean(payload.get("alert_state") or {}),
            "fleet_observations": int(payload.get("fleet_observations") or 0),
        }
        test_results = payload.get("test_results") or []
        if not isinstance(test_results, list) or len(test_results) > 25:
            raise ValueError("test_results must be a bounded list")
        founder_results = payload.get("founder_delivery_results") or []
        if not isinstance(founder_results, list) or len(founder_results) > 50:
            raise ValueError("founder delivery results must be a bounded list")

        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT generated_at FROM alert_external_reports WHERE id = 1"
                ).fetchone()
                if existing is not None:
                    existing_ts = _parse_iso(existing["generated_at"])
                    if existing_ts is not None and generated_ts < existing_ts:
                        raise ValueError("external report is older than the stored report")
                connection.execute(
                    """
                    INSERT INTO alert_external_reports(
                        id, host_id, generated_at, received_at, report_json
                    ) VALUES (1, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        host_id = excluded.host_id,
                        generated_at = excluded.generated_at,
                        received_at = excluded.received_at,
                        report_json = excluded.report_json
                    """,
                    (
                        host_id,
                        report["generated_at"],
                        observed,
                        json.dumps(report, sort_keys=True),
                    ),
                )
                processed = 0
                self._record_founder_results_connection(
                    connection, founder_results, observed
                )
                for raw in test_results:
                    if not isinstance(raw, dict):
                        continue
                    request_id = str(raw.get("id") or "")
                    status = str(raw.get("status") or "")
                    if not TEST_REQUEST_RE.fullmatch(request_id):
                        continue
                    if status not in ALLOWED_TEST_STATUSES:
                        continue
                    result = {
                        "status": status,
                        "error": _safe_value(raw.get("error"))[:80]
                        if raw.get("error")
                        else None,
                        "message": _safe_value(raw.get("message"))[:300]
                        if raw.get("message")
                        else None,
                        "attempted_at": _safe_value(raw.get("attempted_at"))[:64]
                        if raw.get("attempted_at")
                        else None,
                    }
                    changed = connection.execute(
                        """
                        UPDATE alert_test_requests
                        SET status = ?, processed_at = ?, result_json = ?
                        WHERE id = ? AND status = 'queued'
                        """,
                        (status, observed, json.dumps(result, sort_keys=True), request_id),
                    ).rowcount
                    processed += max(0, int(changed or 0))
        finally:
            connection.close()
        return {"stored": True, "test_results_processed": processed}

    def status(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            settings_row = self._settings_row(connection)
            report_row = connection.execute(
                "SELECT * FROM alert_external_reports WHERE id = 1"
            ).fetchone()
            tests = connection.execute(
                """
                SELECT * FROM alert_test_requests
                ORDER BY requested_at DESC LIMIT 25
                """
            ).fetchall()
        finally:
            connection.close()
        report = None
        if report_row is not None:
            try:
                report = json.loads(report_row["report_json"])
            except json.JSONDecodeError:
                report = None
        return {
            "settings": (
                settings_row["settings"]
                if settings_row is not None
                else public_settings(default_settings())
            ),
            "settings_version": (
                settings_row["version"] if settings_row is not None else 0
            ),
            "settings_updated_at": (
                datetime.fromtimestamp(
                    float(settings_row["updated_at"]), timezone.utc
                ).isoformat().replace("+00:00", "Z")
                if settings_row is not None
                else None
            ),
            "external": report,
            "test_requests": [
                {
                    "id": row["id"],
                    "status": row["status"],
                    "requested_by": row["requested_by"],
                    "requested_at": datetime.fromtimestamp(
                        float(row["requested_at"]), timezone.utc
                    ).isoformat().replace("+00:00", "Z"),
                    "processed_at": (
                        datetime.fromtimestamp(
                            float(row["processed_at"]), timezone.utc
                        ).isoformat().replace("+00:00", "Z")
                        if row["processed_at"] is not None
                        else None
                    ),
                    "result": json.loads(row["result_json"] or "{}"),
                }
                for row in tests
            ],
            "category_definitions": {
                key: {
                    "group": value["group"],
                    "label": value["label"],
                    "severity": value["severity"],
                    "min_duration_s": value["min_duration_s"],
                    "action": value["action"],
                }
                for key, value in CATEGORY_DEFINITIONS.items()
            },
        }

    def record_commercial_observations(
        self,
        payload: dict[str, Any],
        *,
        now: float | None = None,
    ) -> dict[str, Any]:
        observed = time.time() if now is None else float(now)
        source = re.sub(r"[^A-Za-z0-9_.-]", "", str(payload.get("source") or "commercial"))[:64]
        if not source:
            raise ValueError("commercial observation source is invalid")
        generated_at = str(payload.get("generated_at") or "")[:64]
        generated_ts = _parse_iso(generated_at)
        if generated_ts is None:
            raise ValueError("commercial observation generated_at is invalid")
        raw_observations = payload.get("observations")
        if not isinstance(raw_observations, list) or len(raw_observations) > 50:
            raise ValueError("commercial observations must be a bounded list")
        cleaned: list[dict[str, Any]] = []
        for raw in raw_observations:
            if not isinstance(raw, dict):
                continue
            category = str(raw.get("category") or "")
            if (
                category not in CATEGORY_DEFINITIONS
                or not category.startswith(COMMERCIAL_OBSERVATION_PREFIXES)
            ):
                continue
            subject_id = re.sub(r"[^A-Za-z0-9_.:@-]", "", str(raw.get("subject_id") or ""))[:120]
            if not subject_id:
                continue
            definition = CATEGORY_DEFINITIONS[category]
            severity = str(raw.get("severity") or definition["severity"]).lower()
            if severity not in {"warning", "error", "critical"}:
                severity = definition["severity"]
            cleaned.append(
                _clean(
                    {
                        "category": category,
                        "subject_id": subject_id,
                        "subject_name": str(raw.get("subject_name") or category)[:160],
                        "condition": str(raw.get("condition") or "commercial_health_failed")[:120],
                        "service": str(raw.get("service") or "Coresome commercial service")[:160],
                        "severity": severity,
                        "summary": str(raw.get("summary") or definition["label"])[:600],
                        "action": definition["action"],
                        "measured": raw.get("measured") if isinstance(raw.get("measured"), dict) else {},
                    }
                )
            )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    "SELECT generated_at FROM alert_commercial_observations WHERE id = 1"
                ).fetchone()
                if existing is not None:
                    existing_ts = _parse_iso(existing["generated_at"])
                    if existing_ts is not None and generated_ts < existing_ts:
                        raise ValueError("commercial observation report is older than the stored report")
                connection.execute(
                    """
                    INSERT INTO alert_commercial_observations(
                        id, source, generated_at, received_at, observations_json
                    ) VALUES (1, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        source = excluded.source,
                        generated_at = excluded.generated_at,
                        received_at = excluded.received_at,
                        observations_json = excluded.observations_json
                    """,
                    (
                        source,
                        datetime.fromtimestamp(generated_ts, timezone.utc)
                        .isoformat()
                        .replace("+00:00", "Z"),
                        observed,
                        json.dumps(cleaned, sort_keys=True),
                    ),
                )
        finally:
            connection.close()
        return {
            "stored": True,
            "source": source,
            "observations": len(cleaned),
            "received_at": datetime.fromtimestamp(observed, timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
        }

    def _commercial_observations(self, overview: dict[str, Any]) -> list[dict[str, Any]]:
        del overview
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM alert_commercial_observations WHERE id = 1"
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            return []
        generated = _parse_iso(row["generated_at"])
        if generated is None or time.time() - generated > COMMERCIAL_OBSERVATION_MAX_AGE_S:
            return []
        try:
            observations = json.loads(row["observations_json"] or "[]")
        except (TypeError, json.JSONDecodeError):
            return []
        return [item for item in observations if isinstance(item, dict)][:50]

    def sync_context(
        self, overview: dict[str, Any], *, host_id: str = "rig2", now: float | None = None
    ) -> dict[str, Any]:
        settings = self.get_settings()
        return {
            "settings": settings,
            "test_requests": self.pending_tests(),
            "founder_messages": self.claim_founder_messages(
                host_id, limit=20, now=now
            ),
            "fleet_observations": (
                build_fleet_observations(overview, validate_settings(settings))
                + self._commercial_observations(overview)
            )[:500],
            "generated_at": datetime.now(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
        }


def allowed_monitor_hosts(config: dict[str, Any]) -> set[str]:
    configured = config.get("external_monitor_hosts")
    if configured is None:
        configured = config.get("external_monitor_host_id", "rig2")
    if isinstance(configured, str):
        values = [configured]
    elif isinstance(configured, list):
        values = configured
    else:
        return set()
    return {
        value
        for value in (str(item).strip() for item in values)
        if MONITOR_HOST_RE.fullmatch(value)
    }
