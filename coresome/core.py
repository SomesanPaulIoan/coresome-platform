from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import re
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from .cache_reservations import (
    approved_cache_manifest, expire_unclaimed_cache_jobs, pending_model_evictions,
    release_finished_cache_jobs,
)
from .cpu_pressure import admission_limit, evaluate_pressure
from .included_resources import GIB, MIN_WORKSPACE_GIB
from .model_cache import ModelCacheError
from .common import (
    INSTANCE_ACTIVE_STATES,
    utc_iso,
    utc_now,
    validate_ssh_public_key,
)
from .database import Database
from . import thermal_policy as thermal
from .scheduler import (
    ConflictError,
    Scheduler,
    SchedulingError,
)
from .state_machine import add_event, transition_gpu


class CoreError(RuntimeError):
    pass


class Orchestrator:
    def __init__(self, database: Database, config: dict[str, Any]) -> None:
        self.database = database
        self.config = config
        self.scheduler = Scheduler(database, config)
        self.command_condition = threading.Condition()
        self._monitor_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self.database.connect()
        try:
            yield connection
        finally:
            connection.close()

    def notify_commands(self) -> None:
        with self.command_condition:
            self.command_condition.notify_all()

    def create_enrollment_token(
        self,
        host_id: str,
        host_name: str,
        location: str,
        ttl_s: int = 3600,
    ) -> tuple[str, float]:
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = utc_now()
        expires = now + max(60, min(ttl_s, 86400))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO enrollment_tokens(
                        token_hash, host_id, host_name, location,
                        expires_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (token_hash, host_id, host_name, location, expires, now),
                )
                add_event(
                    connection,
                    "enrollment_token_created",
                    f"Enrollment token created for {host_id}",
                    host_id=host_id,
                    detail={"expires_at": utc_iso(expires)},
                )
            return token, expires
        finally:
            connection.close()

    def validate_enrollment_token(
        self, host_id: str, token: str
    ) -> sqlite3.Row:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM enrollment_tokens
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if (
                row is None
                or row["host_id"] != host_id
                or row["used_at"] is not None
                or row["expires_at"] <= utc_now()
            ):
                raise CoreError("invalid or expired enrollment token")
            return row
        finally:
            connection.close()

    def complete_enrollment(
        self,
        *,
        host_id: str,
        token: str,
        cert_fingerprint: str,
        cert_pem: str,
    ) -> dict[str, Any]:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = utc_now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                updated = connection.execute(
                    """
                    UPDATE enrollment_tokens SET used_at = ?
                    WHERE token_hash = ? AND host_id = ?
                      AND used_at IS NULL AND expires_at > ?
                    """,
                    (now, token_hash, host_id, now),
                )
                if updated.rowcount != 1:
                    raise CoreError("invalid, used, or expired enrollment token")
                token_row = connection.execute(
                    "SELECT * FROM enrollment_tokens WHERE token_hash = ?",
                    (token_hash,),
                ).fetchone()
                existing = connection.execute(
                    "SELECT host_id FROM hosts WHERE cert_fingerprint = ?",
                    (cert_fingerprint,),
                ).fetchone()
                if existing and existing["host_id"] != host_id:
                    raise CoreError("certificate fingerprint belongs to another host")
                connection.execute(
                    """
                    INSERT INTO hosts(
                        host_id, name, location, status, cert_fingerprint,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, 'OFFLINE', ?, ?, ?)
                    ON CONFLICT(host_id) DO UPDATE SET
                        name = excluded.name,
                        location = excluded.location,
                        cert_fingerprint = excluded.cert_fingerprint,
                        updated_at = excluded.updated_at
                    """,
                    (
                        host_id,
                        token_row["host_name"],
                        token_row["location"],
                        cert_fingerprint,
                        now,
                        now,
                    ),
                )
                add_event(
                    connection,
                    "host_enrolled",
                    f"Host {host_id} enrolled",
                    host_id=host_id,
                )
            return {"host_id": host_id, "enrolled": True, "cert_pem": cert_pem}
        finally:
            connection.close()

    def authenticate_host(self, fingerprint: str) -> str | None:
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT host_id
                FROM hosts
                WHERE cert_fingerprint = ?
                   OR (
                       previous_cert_fingerprint = ?
                       AND previous_cert_valid_until > ?
                   )
                LIMIT 1
                """,
                (fingerprint, fingerprint, utc_now()),
            ).fetchone()
            return row["host_id"] if row else None
        finally:
            connection.close()

    def accept_request_nonce(
        self,
        host_id: str,
        nonce: str,
        timestamp: int,
    ) -> None:
        if (
            len(nonce) < 32
            or len(nonce) > 128
            or any(character not in "0123456789abcdef" for character in nonce)
        ):
            raise CoreError("invalid replay-protection nonce")
        now = utc_now()
        window = max(30, min(int(self.config.get("replay_window_s", 300)), 900))
        if abs(now - timestamp) > window:
            raise CoreError("request timestamp is outside the allowed window")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "DELETE FROM request_nonces WHERE seen_at < ?",
                    (now - (2 * window),),
                )
                try:
                    connection.execute(
                        """
                        INSERT INTO request_nonces(host_id, nonce, seen_at)
                        VALUES (?, ?, ?)
                        """,
                        (host_id, nonce, now),
                    )
                except sqlite3.IntegrityError as error:
                    raise CoreError("replayed request") from error
        finally:
            connection.close()

    def rotate_host_certificate(
        self,
        host_id: str,
        old_fingerprint: str,
        new_fingerprint: str,
        grace_s: int = 3600,
    ) -> None:
        if old_fingerprint == new_fingerprint:
            raise CoreError("rotation must use a new certificate")
        now = utc_now()
        grace = max(300, min(int(grace_s), 86400))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = connection.execute(
                    """
                    SELECT cert_fingerprint, previous_cert_fingerprint,
                           previous_cert_valid_until
                    FROM hosts WHERE host_id = ?
                    """,
                    (host_id,),
                ).fetchone()
                if host is None:
                    raise CoreError("host is not enrolled")
                old_is_current = host["cert_fingerprint"] == old_fingerprint
                old_is_previous = (
                    host["previous_cert_fingerprint"] == old_fingerprint
                    and host["previous_cert_valid_until"] is not None
                    and host["previous_cert_valid_until"] > now
                )
                if not old_is_current and not old_is_previous:
                    raise CoreError("certificate is not eligible for rotation")
                conflict = connection.execute(
                    """
                    SELECT host_id FROM hosts
                    WHERE host_id != ?
                      AND (
                          cert_fingerprint = ?
                          OR previous_cert_fingerprint = ?
                      )
                    """,
                    (host_id, new_fingerprint, new_fingerprint),
                ).fetchone()
                if conflict is not None:
                    raise CoreError(
                        "new certificate fingerprint belongs to another host"
                    )
                connection.execute(
                    """
                    UPDATE hosts
                    SET previous_cert_fingerprint = ?,
                        previous_cert_valid_until = ?,
                        cert_fingerprint = ?,
                        updated_at = ?
                    WHERE host_id = ?
                    """,
                    (old_fingerprint, now + grace, new_fingerprint, now, host_id),
                )
                add_event(
                    connection,
                    "host_certificate_rotated",
                    f"Host {host_id} rotated its client certificate",
                    host_id=host_id,
                    detail={"grace_until": utc_iso(now + grace)},
                )
        finally:
            connection.close()

    def revoke_host_certificate(self, host_id: str) -> None:
        now = utc_now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                updated = connection.execute(
                    """
                    UPDATE hosts
                    SET cert_fingerprint = NULL,
                        previous_cert_fingerprint = NULL,
                        previous_cert_valid_until = NULL,
                        status = 'MAINTENANCE',
                        updated_at = ?
                    WHERE host_id = ?
                    """,
                    (now, host_id),
                )
                if updated.rowcount != 1:
                    raise CoreError("host is not enrolled")
                add_event(
                    connection,
                    "host_certificate_revoked",
                    f"Host {host_id} certificate access was revoked",
                    host_id=host_id,
                    severity="warning",
                )
        finally:
            connection.close()

    def set_host_operator_state(
        self,
        host_id: str,
        state: object,
        reason: object,
        *,
        actor: str,
    ) -> dict[str, Any]:
        """Fence future allocations without interrupting running workloads."""
        normalized = str(state or "").strip().upper()
        if normalized not in {"NORMAL", "DRAINING", "MAINTENANCE"}:
            raise CoreError("host operator state must be NORMAL, DRAINING or MAINTENANCE")
        clean_reason = " ".join(str(reason or "").split())
        if len(clean_reason) < 3 or len(clean_reason) > 200:
            raise CoreError("host operator reason must be between 3 and 200 characters")
        clean_actor = str(actor or "operator").strip()[:80]
        now = utc_now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = connection.execute(
                    "SELECT * FROM hosts WHERE host_id = ?", (host_id,)
                ).fetchone()
                if host is None:
                    raise CoreError("host not found")
                scheduling_enabled = 1 if normalized == "NORMAL" else 0
                connection.execute(
                    """
                    UPDATE hosts
                    SET scheduling_enabled = ?, operator_state = ?,
                        operator_state_reason = ?, operator_state_changed_at = ?,
                        operator_state_changed_by = ?, updated_at = ?
                    WHERE host_id = ?
                    """,
                    (
                        scheduling_enabled,
                        normalized,
                        clean_reason,
                        now,
                        clean_actor,
                        now,
                        host_id,
                    ),
                )
                add_event(
                    connection,
                    "host_operator_state_changed",
                    f"Host {host_id} scheduling state changed to {normalized}",
                    severity="warning" if normalized != "NORMAL" else "info",
                    host_id=host_id,
                    detail={
                        "previous_state": host["operator_state"],
                        "state": normalized,
                        "scheduling_enabled": bool(scheduling_enabled),
                        "reason": clean_reason,
                        "actor": clean_actor,
                    },
                )
        finally:
            connection.close()
        return {
            "host_id": host_id,
            "operator_state": normalized,
            "scheduling_enabled": bool(scheduling_enabled),
            "reason": clean_reason,
            "changed_at": utc_iso(now),
            "changed_by": clean_actor,
        }

    def set_gpu_operator_state(
        self,
        gpu_uuid: str,
        action: object,
        reason: object,
        *,
        actor: str,
        sanitization_status: object = None,
        evidence: object = None,
    ) -> dict[str, Any]:
        """Quarantine a GPU or restore it after an explicit requalification."""
        normalized_action = str(action or "").strip().lower()
        if normalized_action not in {"quarantine", "requalify"}:
            raise CoreError("GPU operator action must be quarantine or requalify")
        clean_reason = " ".join(str(reason or "").split())
        clean_evidence = " ".join(str(evidence or "").split())
        if len(clean_reason) < 3 or len(clean_reason) > 200:
            raise CoreError("GPU operator reason must be between 3 and 200 characters")
        if normalized_action == "requalify" and not 3 <= len(clean_evidence) <= 500:
            raise CoreError(
                "GPU requalification requires evidence between 3 and 500 characters"
            )
        clean_actor = str(actor or "operator").strip()[:80]
        now = utc_now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                gpu = connection.execute(
                    "SELECT * FROM gpus WHERE gpu_uuid = ?", (gpu_uuid,)
                ).fetchone()
                if gpu is None:
                    raise CoreError("GPU not found")
                claim = connection.execute(
                    "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ? LIMIT 1",
                    (gpu_uuid,),
                ).fetchone()
                if normalized_action == "quarantine":
                    connection.execute(
                        """
                        UPDATE gpus
                        SET operator_quarantine = 1,
                            operator_quarantine_reason = ?,
                            operator_quarantine_changed_at = ?,
                            operator_quarantine_changed_by = ?,
                            commercial_qualified = 0,
                            qualification_reason = ?,
                            sanitization_status = 'quarantined',
                            updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (
                            clean_reason,
                            now,
                            clean_actor,
                            clean_reason,
                            now,
                            gpu_uuid,
                        ),
                    )
                    target_sanitization = "quarantined"
                else:
                    if gpu["health_status"] == "unhealthy":
                        raise CoreError(
                            "an unhealthy GPU cannot be restored to commercial scheduling"
                        )
                    if claim is not None:
                        raise CoreError(
                            "release the active GPU claim before requalification"
                        )
                    target_sanitization = str(
                        sanitization_status or "qualified_unsanitized"
                    ).strip()
                    if target_sanitization not in {
                        "qualified_unsanitized",
                        "sanitization_verified",
                    }:
                        raise CoreError(
                            "requalification status must be qualified_unsanitized or sanitization_verified"
                        )
                    if (
                        target_sanitization == "sanitization_verified"
                        and len(clean_evidence) < 10
                    ):
                        raise CoreError(
                            "sanitization_verified requires detailed measured evidence"
                        )
                    static_quarantine = self.config.get("quarantined_gpu_uuids") or {}
                    static_reason = static_quarantine.get(gpu_uuid)
                    commercial_qualified = 0 if static_reason else 1
                    qualification_reason = static_reason
                    connection.execute(
                        """
                        UPDATE gpus
                        SET operator_quarantine = 0,
                            operator_quarantine_reason = NULL,
                            operator_quarantine_changed_at = ?,
                            operator_quarantine_changed_by = ?,
                            sanitization_status = ?,
                            sanitization_evidence = ?,
                            commercial_qualified = ?,
                            qualification_reason = ?,
                            updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (
                            now,
                            clean_actor,
                            target_sanitization,
                            clean_evidence,
                            commercial_qualified,
                            qualification_reason,
                            now,
                            gpu_uuid,
                        ),
                    )
                add_event(
                    connection,
                    "gpu_operator_state_changed",
                    f"GPU {gpu_uuid} operator action {normalized_action}",
                    severity=(
                        "warning"
                        if normalized_action == "quarantine"
                        else "info"
                    ),
                    host_id=gpu["host_id"],
                    gpu_uuid=gpu_uuid,
                    detail={
                        "action": normalized_action,
                        "reason": clean_reason,
                        "evidence": clean_evidence,
                        "sanitization_status": target_sanitization,
                        "active_claim": bool(claim),
                        "actor": clean_actor,
                    },
                )
        finally:
            connection.close()
        return {
            "gpu_uuid": gpu_uuid,
            "action": normalized_action,
            "operator_quarantine": normalized_action == "quarantine",
            "sanitization_status": target_sanitization,
            "reason": clean_reason,
            "evidence": clean_evidence or None,
            "active_claim_preserved": bool(claim),
            "changed_at": utc_iso(now),
            "changed_by": clean_actor,
        }

    def record_gpu_sanitization(
        self,
        gpu_uuid: str,
        payload: dict[str, Any],
        *,
        actor: str,
        approved_by: str,
    ) -> dict[str, Any]:
        """Record append-only sanitization evidence and fail closed on failure."""
        if not isinstance(payload, dict):
            raise CoreError("sanitization payload must be an object")
        procedure = str(payload.get("procedure") or "").strip()
        procedure_version = str(payload.get("procedure_version") or "").strip()
        scope = str(payload.get("scope") or "").strip().upper()
        outcome = str(payload.get("outcome") or "").strip().upper()
        clean_actor = str(actor or "").strip()[:80]
        clean_approver = str(approved_by or "").strip()[:80]
        evidence = payload.get("evidence")
        marker_hash = str(payload.get("synthetic_marker_hash") or "").strip().lower()
        if len(procedure) < 3 or len(procedure) > 160 or len(procedure_version) > 80:
            raise CoreError("sanitization procedure and version are required")
        if scope not in {"ISOLATED_CANARY", "APPROVED_MAINTENANCE"}:
            raise CoreError("sanitization scope is invalid")
        if outcome not in {"PASSED", "FAILED", "RECOVERY_REQUIRED", "UNSUPPORTED"}:
            raise CoreError("sanitization outcome is invalid")
        if not isinstance(evidence, dict):
            raise CoreError("sanitization evidence must be a JSON object")
        if len(clean_actor) < 3 or len(clean_approver) < 3:
            raise CoreError("sanitization actor and approver are required")

        def reject_secret_material(value: object, path: str = "evidence") -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    lowered = str(key).lower()
                    if any(
                        token in lowered
                        for token in (
                            "password",
                            "api_key",
                            "private_key",
                            "access_token",
                            "authorization",
                            "secret",
                        )
                    ):
                        raise CoreError(
                            f"sanitization evidence cannot contain credential field {path}.{key}"
                        )
                    reject_secret_material(child, f"{path}.{key}")
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    reject_secret_material(child, f"{path}[{index}]")

        reject_secret_material(evidence)
        if outcome == "PASSED":
            required_true = {
                "exact_gpu_uuid_verified": True,
                "previous_workload_stopped": True,
                "processes_terminated": True,
                "sessions_and_grants_revoked": True,
                "contexts_released": True,
                "adjacent_devices_idle": True,
                "synthetic_marker_written": True,
                "marker_recovery_blocked": True,
                "post_cleanup_cuda_ok": True,
                "siblings_preserved": True,
                "no_hardware_error_increment": True,
            }
            missing = [
                key
                for key, expected in required_true.items()
                if evidence.get(key) is not expected
            ]
            if missing:
                raise CoreError(
                    "sanitization PASSED evidence is incomplete: "
                    + ", ".join(missing)
                )
            for key in ("driver_version", "kernel_version", "reset_mechanism", "gpu_model"):
                if len(str(evidence.get(key) or "").strip()) < 1:
                    raise CoreError(f"sanitization PASSED requires evidence.{key}")
            if not re.fullmatch(r"[0-9a-f]{64}", marker_hash):
                raise CoreError(
                    "sanitization PASSED requires a SHA-256 synthetic marker hash"
                )
            if len(str(evidence.get("pre_state") or "")) < 1 or len(
                str(evidence.get("post_state") or "")
            ) < 1:
                raise CoreError(
                    "sanitization PASSED requires measured pre_state and post_state evidence"
                )
            if scope == "APPROVED_MAINTENANCE" and len(
                str(evidence.get("owner_approval_reference") or "").strip()
            ) < 6:
                raise CoreError(
                    "approved-maintenance sanitization requires an owner approval reference"
                )
        else:
            if len(str(evidence.get("failure_reason") or "").strip()) < 5:
                raise CoreError("failed sanitization requires evidence.failure_reason")

        captured_raw = payload.get("captured_at")
        try:
            captured_at = (
                float(captured_raw)
                if captured_raw is not None
                else utc_now()
            )
        except (TypeError, ValueError) as error:
            raise CoreError("sanitization captured_at must be an epoch timestamp") from error
        if not math.isfinite(captured_at) or captured_at <= 0:
            raise CoreError("sanitization captured_at must be a positive timestamp")
        now = utc_now()
        canonical = json.dumps(
            {
                "gpu_uuid": gpu_uuid,
                "procedure": procedure,
                "procedure_version": procedure_version,
                "scope": scope,
                "outcome": outcome,
                "synthetic_marker_hash": marker_hash or None,
                "evidence": evidence,
                "operator_id": clean_actor,
                "approved_by": clean_approver,
                "captured_at": captured_at,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        evidence_sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                gpu = connection.execute(
                    "SELECT * FROM gpus WHERE gpu_uuid = ?", (gpu_uuid,)
                ).fetchone()
                if gpu is None:
                    raise CoreError("GPU not found")
                claim = connection.execute(
                    "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ? LIMIT 1",
                    (gpu_uuid,),
                ).fetchone()
                if outcome == "PASSED":
                    if claim is not None:
                        raise CoreError(
                            "release the active GPU claim before recording a passed sanitization"
                        )
                    if str(gpu["health_status"]) == "unhealthy":
                        raise CoreError("an unhealthy GPU cannot be sanitization-verified")
                evidence_id = f"san-{uuid.uuid4()}"
                target_operator_quarantine = False
                try:
                    connection.execute(
                        """
                        INSERT INTO gpu_sanitization_evidence(
                            id, gpu_uuid, host_id, procedure, procedure_version,
                            scope, outcome, synthetic_marker_hash, evidence_sha256,
                            evidence_json, operator_id, approved_by,
                            captured_at, recorded_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            evidence_id,
                            gpu_uuid,
                            gpu["host_id"],
                            procedure,
                            procedure_version,
                            scope,
                            outcome,
                            marker_hash or None,
                            evidence_sha256,
                            canonical,
                            clean_actor,
                            clean_approver,
                            captured_at,
                            now,
                        ),
                    )
                except sqlite3.IntegrityError as error:
                    raise CoreError("identical GPU sanitization evidence already exists") from error

                static_quarantine = self.config.get("quarantined_gpu_uuids") or {}
                if outcome == "PASSED":
                    operator_quarantined = bool(gpu["operator_quarantine"])
                    operator_reason = str(gpu["operator_quarantine_reason"] or "")
                    sanitization_related_quarantine = operator_quarantined and operator_reason.lower().startswith(
                        "sanitization"
                    )
                    target_operator_quarantine = bool(
                        operator_quarantined
                        and not sanitization_related_quarantine
                    )
                    target_status = "sanitization_verified"
                    commercial_qualified = (
                        0
                        if (operator_quarantined and not sanitization_related_quarantine)
                        or gpu_uuid in static_quarantine
                        else 1
                    )
                    qualification_reason = static_quarantine.get(gpu_uuid)
                    connection.execute(
                        """
                        UPDATE gpus
                        SET sanitization_status = 'sanitization_verified',
                            sanitization_evidence = ?,
                            operator_quarantine = ?,
                            operator_quarantine_reason = ?,
                            operator_quarantine_changed_at = ?,
                            operator_quarantine_changed_by = ?,
                            commercial_qualified = ?,
                            qualification_reason = ?,
                            updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (
                            json.dumps(
                                {
                                    "evidence_id": evidence_id,
                                    "evidence_sha256": evidence_sha256,
                                    "procedure": procedure,
                                    "procedure_version": procedure_version,
                                    "scope": scope,
                                    "approved_by": clean_approver,
                                    "recorded_at": now,
                                },
                                sort_keys=True,
                            ),
                            1 if target_operator_quarantine else 0,
                            operator_reason if (operator_quarantined and not sanitization_related_quarantine) else None,
                            now,
                            clean_actor,
                            commercial_qualified,
                            qualification_reason,
                            now,
                            gpu_uuid,
                        ),
                    )
                else:
                    target_operator_quarantine = True
                    target_status = {
                        "FAILED": "quarantined",
                        "RECOVERY_REQUIRED": "recovery_required",
                        "UNSUPPORTED": "unsupported",
                    }[outcome]
                    reason = f"sanitization {outcome.lower()}: {procedure}"[:200]
                    connection.execute(
                        """
                        UPDATE gpus
                        SET operator_quarantine = 1,
                            operator_quarantine_reason = ?,
                            operator_quarantine_changed_at = ?,
                            operator_quarantine_changed_by = ?,
                            sanitization_status = ?,
                            sanitization_evidence = ?,
                            commercial_qualified = 0,
                            qualification_reason = ?,
                            updated_at = ?
                        WHERE gpu_uuid = ?
                        """,
                        (
                            reason,
                            now,
                            clean_actor,
                            target_status,
                            json.dumps(
                                {
                                    "evidence_sha256": evidence_sha256,
                                    "procedure": procedure,
                                    "outcome": outcome,
                                    "approved_by": clean_approver,
                                },
                                sort_keys=True,
                            ),
                            reason,
                            now,
                            gpu_uuid,
                        ),
                    )
                add_event(
                    connection,
                    "gpu_sanitization_recorded",
                    f"GPU {gpu_uuid} sanitization recorded: {outcome}",
                    severity="info" if outcome == "PASSED" else "warning",
                    host_id=gpu["host_id"],
                    gpu_uuid=gpu_uuid,
                    detail={
                        "procedure": procedure,
                        "procedure_version": procedure_version,
                        "scope": scope,
                        "outcome": outcome,
                        "evidence_sha256": evidence_sha256,
                        "operator_id": clean_actor,
                        "approved_by": clean_approver,
                        "active_claim_preserved": bool(claim),
                    },
                )
        finally:
            connection.close()
        return {
            "gpu_uuid": gpu_uuid,
            "outcome": outcome,
            "sanitization_status": target_status,
            "evidence_sha256": evidence_sha256,
            "operator_quarantine": target_operator_quarantine,
            "recorded_at": utc_iso(now),
        }

    def heartbeat(self, host_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise CoreError("heartbeat body must be an object")
        now = utc_now()
        cpu_threads = max(1, int(payload.get("cpu_threads") or 0))
        memory_total_mb = max(0, int(payload.get("memory_total_mb") or 0))
        memory_available_mb = max(
            0,
            int(payload.get("memory_available_mb") or memory_total_mb),
        )
        cpu_load_1m = max(0.0, float(payload.get("cpu_load_1m") or 0))
        disk_free_gb = max(0.0, float(payload.get("disk_free_gb") or 0))
        storage = payload.get("storage") or {}
        if not isinstance(storage, dict):
            storage = {}
        workspace_sample = storage.get("workspace_filesystem")
        workspace_sample_json = None
        if isinstance(workspace_sample, dict):
            total = int(workspace_sample["total_bytes"])
            available = int(workspace_sample["available_bytes"])
            materialized = workspace_sample["materialized_by_instance"]
            if not isinstance(materialized, dict) or not 0 <= available <= total:
                raise CoreError("invalid workspace filesystem sample")
            workspace_sample_json = json.dumps({
                "total_bytes": total,
                "available_bytes": available,
                "filesystem_device": workspace_sample.get("filesystem_device"),
                "sample_received_at": now,
                "materialized_by_instance": {
                    str(instance_id): max(0, int(size))
                    for instance_id, size in materialized.items()
                },
            }, sort_keys=True)
        cache_finished = payload.get("finished_cache_reservations") or []
        if not isinstance(cache_finished, list) or len(cache_finished) > 256 or any(
            not isinstance(item, str) or not re.fullmatch(r"cmd-[a-f0-9-]{36}", item)
            for item in cache_finished
        ):
            raise CoreError("invalid finished model cache reservations")
        model_cache = payload.get("model_cache") or {}
        if not isinstance(model_cache, dict):
            model_cache = {}
        model_cache_json = json.dumps(model_cache, sort_keys=True)
        if len(model_cache_json.encode("utf-8")) > 1_048_576:
            raise CoreError("model cache heartbeat is too large")
        storage_total_bytes = int(
            storage.get("physical_total_bytes")
            or payload.get("disk_total_bytes")
            or int(float(payload.get("disk_total_gb") or 0) * 1024**3)
        )
        storage_available_bytes = int(
            storage.get("physical_available_bytes")
            or payload.get("disk_available_bytes")
            or int(float(payload.get("disk_free_gb") or 0) * 1024**3)
        )
        storage_root_used_bytes = int(
            storage.get("root_used_bytes")
            or max(0, storage_total_bytes - storage_available_bytes)
        )
        storage_docker_used_bytes = int(
            storage.get("docker_filesystem_used_bytes") or 0
        )
        storage_docker_images_bytes = int(
            storage.get("images_bytes") or 0
        )
        storage_docker_containers_bytes = int(
            storage.get("containers_bytes") or 0
        )
        storage_docker_volumes_bytes = int(
            storage.get("volumes_bytes") or 0
        )
        storage_docker_build_cache_bytes = int(
            storage.get("build_cache_bytes") or 0
        )
        storage_docker_backing_bytes = int(
            storage.get("docker_backing_physical_bytes") or 0
        )
        storage_infrastructure_used_bytes = int(
            storage.get("infrastructure_used_bytes") or 0
        )
        storage_customer_reserved_bytes = int(
            storage.get("customer_reserved_bytes") or 0
        )
        storage_customer_actual_bytes = int(
            storage.get("customer_actual_bytes") or 0
        )
        storage_customer_materialized_bytes = int(
            storage.get("customer_materialized_bytes") or 0
        )
        storage_unmaterialized_reserved_bytes = int(
            storage.get("unmaterialized_reserved_bytes") or 0
        )
        storage_unused_reserved_bytes = int(
            storage.get("unused_reserved_bytes") or 0
        )
        reserve_cpu = int(self.config.get("host_vcpu_reserve", 4))
        reserve_mem = int(self.config.get("host_memory_reserve_mb", 8192))
        reserve_disk = float(
            self.config.get(
                "storage_infrastructure_reserve_gb",
                self.config.get("host_disk_reserve_gb", 50),
            )
        )
        storage_infrastructure_reserve_bytes = int(reserve_disk * 1024**3)
        storage_uncommitted_bytes = int(
            storage.get("remaining_uncommitted_bytes")
            or max(
                0,
                storage_available_bytes
                - storage_infrastructure_reserve_bytes,
            )
        )
        pressure = payload.get("cpu_pressure")
        if not isinstance(pressure, dict):
            # Older agents have no windowed counters. Retain the previous
            # conservative limit until the agent upgrade is acknowledged.
            usable_vcpus = max(1, cpu_threads - reserve_cpu - math.ceil(cpu_load_1m))
        usable_memory_mb = max(
            1024,
            min(
                memory_total_mb - reserve_mem,
                memory_available_mb - reserve_mem,
            ),
        )
        usable_disk_gb = max(0.0, storage_uncommitted_bytes / 1024**3)
        gpus = payload.get("gpus") or []
        if not isinstance(gpus, list):
            raise CoreError("heartbeat gpus must be a list")
        metrics = payload.get("instances") or []
        if not isinstance(metrics, list):
            raise CoreError("heartbeat instances must be a list")
        local_claims_present = "local_claims" in payload
        local_claims = payload.get("local_claims") or []
        if not isinstance(local_claims, list):
            raise CoreError("heartbeat local_claims must be a list")
        quarantine = self.config.get("quarantined_gpu_uuids") or {}

        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = self._thermal_host(connection,host_id)
                if host is None:
                    raise CoreError("host is not enrolled")
                thermal_limits = json.loads(host["metadata_json"] or "{}").get("thermal_limits",{})
                metadata = dict(payload.get("metadata") or {},thermal_limits=thermal_limits)
                metadata.pop("cpu_pressure", None)
                metadata.pop("allocation_cpu", None)
                if isinstance(pressure, dict):
                    old_metadata = json.loads(host["metadata_json"] or "{}")
                    pressure = evaluate_pressure(pressure, old_metadata.get("cpu_pressure", {}), now)
                    usable_vcpus = admission_limit(cpu_threads, reserve_cpu, pressure)
                    metadata["cpu_pressure"] = pressure
                    previous = old_metadata.get("allocation_cpu", {})
                    history = {}
                    for item in metrics:
                        allocation = item.get("allocation_id")
                        value = item.get("cpu_percent")
                        if not allocation or not item.get("running") or not isinstance(value, (int, float)):
                            continue
                        if not 0 <= value <= cpu_threads * 100:
                            continue
                        series = previous.get(allocation, [])
                        if series and now - series[-1][0] > 30:
                            series = []
                        history[allocation] = [x for x in series if now - x[0] <= 90][-90:] + [[now, value/100]]
                    metadata["allocation_cpu"] = history
                old_status = host["status"]
                connection.execute(
                    """
                    UPDATE hosts SET
                        hostname = ?, status = 'ONLINE', agent_version = ?,
                        last_seen = ?, cpu_model = ?, cpu_threads = ?,
                        memory_total_mb = ?, memory_available_mb = ?,
                        cpu_load_1m = ?, disk_total_gb = ?, disk_free_gb = ?,
                        usable_vcpus = ?, usable_memory_mb = ?,
                        usable_disk_gb = ?, network_json = ?,
                        metadata_json = ?, storage_total_bytes = ?,
                        storage_available_bytes = ?, storage_root_used_bytes = ?,
                        storage_docker_used_bytes = ?,
                        storage_docker_images_bytes = ?,
                        storage_docker_containers_bytes = ?,
                        storage_docker_volumes_bytes = ?,
                        storage_docker_build_cache_bytes = ?,
                        storage_docker_backing_bytes = ?,
                        storage_infrastructure_used_bytes = ?,
                        storage_customer_reserved_bytes = ?,
                        storage_customer_actual_bytes = ?,
                        storage_customer_materialized_bytes = ?,
                        storage_unmaterialized_reserved_bytes = ?,
                        workspace_filesystem_json = ?,
                        storage_unused_reserved_bytes = ?,
                        storage_uncommitted_bytes = ?,
                        storage_updated_at = ?, topology_json = ?,
                        model_cache_json = ?, updated_at = ?
                    WHERE host_id = ?
                    """,
                    (
                        str(payload.get("hostname") or ""),
                        str(payload.get("agent_version") or "unknown"),
                        now,
                        str(payload.get("cpu_model") or ""),
                        cpu_threads,
                        memory_total_mb,
                        memory_available_mb,
                        cpu_load_1m,
                        float(payload.get("disk_total_gb") or 0),
                        disk_free_gb,
                        usable_vcpus,
                        usable_memory_mb,
                        usable_disk_gb,
                        json.dumps(payload.get("network") or {}, sort_keys=True),
                        json.dumps(metadata, sort_keys=True),
                        storage_total_bytes,
                        storage_available_bytes,
                        storage_root_used_bytes,
                        storage_docker_used_bytes,
                        storage_docker_images_bytes,
                        storage_docker_containers_bytes,
                        storage_docker_volumes_bytes,
                        storage_docker_build_cache_bytes,
                        storage_docker_backing_bytes,
                        storage_infrastructure_used_bytes,
                        storage_customer_reserved_bytes,
                        storage_customer_actual_bytes,
                        storage_customer_materialized_bytes,
                        storage_unmaterialized_reserved_bytes,
                        workspace_sample_json,
                        storage_unused_reserved_bytes,
                        storage_uncommitted_bytes,
                        now,
                        json.dumps(payload.get("topology") or {}, sort_keys=True),
                        model_cache_json,
                        now,
                        host_id,
                    ),
                )
                if old_status == "OFFLINE":
                    add_event(
                        connection,
                        "host_online",
                        f"Host {host_id} is online",
                        host_id=host_id,
                    )

                observed_uuids: set[str] = set()
                for gpu in gpus:
                    if not isinstance(gpu, dict):
                        continue
                    gpu_uuid = str(gpu.get("uuid") or "").strip()
                    if not gpu_uuid.startswith("GPU-"):
                        continue
                    observed_uuids.add(gpu_uuid)
                    self._upsert_gpu_from_heartbeat(
                        connection,
                        host_id,
                        gpu,
                        now,
                        quarantine,
                    )

                if local_claims_present:
                    self._sync_agent_local_claims(
                        connection,
                        host_id,
                        local_claims,
                        observed_uuids,
                        now,
                    )

                # A software thermal interlock is independent of operator quarantine.
                # This permission never changes the scheduler's admission state.
                review_ids = {}
                configured = self.config.get("thermal_review_uuids_by_host") or {}
                scope = configured.get(host_id) if isinstance(configured, dict) else None
                if (
                    isinstance(scope, list) and local_claims_present
                    and host["operator_state"] == "NORMAL" and host["scheduling_enabled"]
                ):
                    for uid in observed_uuids.intersection(x for x in scope if isinstance(x, str)):
                        if uid in quarantine:
                            continue
                        entry = connection.execute(
                            """SELECT topology_json FROM gpus
                               WHERE host_id = ? AND gpu_uuid = ? AND operator_quarantine = 0
                               AND health_status = 'ok' AND mining_enabled = 1
                               AND sanitization_status IN ('qualified_unsanitized', 'sanitization_verified')
                               AND state IN ('MINING', 'AVAILABLE')
                               AND NOT EXISTS (SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?)
                               AND NOT EXISTS (SELECT 1 FROM agent_local_claims WHERE gpu_uuid = ?)""",
                            (host_id, uid, uid, uid),
                        ).fetchone()
                        if entry is None:
                            continue
                        info = json.loads(entry["topology_json"] or "{}").get("thermal") or {}
                        incident = info.get("review_id")
                        if (isinstance(incident, str) and re.fullmatch(r"[a-f0-9]{32}", incident)
                                and info.get("status") == "inspection"
                                and info.get("isolate") is True and info.get("blocked") is True):
                            review_ids[uid] = incident

                known_rows = connection.execute(
                    "SELECT gpu_uuid, state FROM gpus WHERE host_id = ?",
                    (host_id,),
                ).fetchall()
                for row in known_rows:
                    if row["gpu_uuid"] in observed_uuids:
                        continue
                    claim = connection.execute(
                        "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?",
                        (row["gpu_uuid"],),
                    ).fetchone()
                    local_claim = connection.execute(
                        """
                        SELECT 1 FROM agent_local_claims
                        WHERE host_id = ? AND gpu_uuid = ?
                        """,
                        (host_id, row["gpu_uuid"]),
                    ).fetchone()
                    if (
                        claim is None
                        and local_claim is None
                        and row["state"] != "OFFLINE"
                    ):
                        transition_gpu(
                            connection,
                            row["gpu_uuid"],
                            "OFFLINE",
                            reason="GPU absent from agent inventory",
                            actor="control-plane",
                            timestamp=now,
                        )

                self._ingest_instance_metrics(
                    connection, host_id, metrics, now
                )
                if (
                    workspace_sample_json
                    and workspace_sample.get("filesystem_device") is not None
                    and workspace_sample["filesystem_device"] == model_cache.get("filesystem_device")
                ):
                    release_finished_cache_jobs(connection, host_id, cache_finished, now)
                auto_cache_ids = (self.config.get("model_cache_auto_hosts") or {}).get(host_id) or []
                if workspace_sample_json and auto_cache_ids and model_cache.get("reservation_protocol") == 1:
                    self._schedule_approved_cache(connection, host_id, auto_cache_ids, now)
            return {
                **({"thermal_review_ids": review_ids} if review_ids else {}),
                "thermal_limits": {
                    uid:thermal.limits(thermal_limits.get("*",{}),thermal_limits.get(uid,{}))
                    for uid in observed_uuids
                } if thermal_limits else {},
                "heartbeat_interval_s": float(host["heartbeat_interval_s"]),
                "poll_interval_s": float(host["poll_interval_s"]),
                "server_time": now,
            }
        finally:
            connection.close()

    @staticmethod
    def _agent_claim_matches(
        connection: sqlite3.Connection,
        host_id: str,
        allocation_id: str,
        instance_id: str | None,
        gpu_uuids: set[str],
    ) -> bool:
        allocation = connection.execute(
            """
            SELECT a.instance_id, a.host_id
            FROM allocations a
            JOIN instances i ON i.id = a.instance_id
            WHERE a.id = ? AND a.host_id = ?
              AND a.status IN (
                  'RESERVED', 'PREPARING', 'PROVISIONING', 'ACTIVE',
                  'TERMINATING'
              )
              AND i.status NOT IN ('TERMINATED', 'FAILED')
            """,
            (allocation_id, host_id),
        ).fetchone()
        if allocation is None:
            return False
        if instance_id is not None and allocation["instance_id"] != instance_id:
            return False
        expected = {
            row["gpu_uuid"]
            for row in connection.execute(
                """
                SELECT gpu_uuid FROM instance_gpus
                WHERE allocation_id = ?
                """,
                (allocation_id,),
            ).fetchall()
        }
        return bool(gpu_uuids) and expected == gpu_uuids

    def _sync_agent_local_claims(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        claims: list[dict[str, Any]],
        observed_gpu_uuids: set[str],
        now: float,
    ) -> None:
        previous_rows = connection.execute(
            """
            SELECT allocation_id, gpu_uuid FROM agent_local_claims
            WHERE host_id = ?
            """,
            (host_id,),
        ).fetchall()
        previous_allocations = {
            row["allocation_id"] for row in previous_rows
        }
        previous_gpus = {row["gpu_uuid"] for row in previous_rows}
        old_first_seen = {
            (row["allocation_id"], row["gpu_uuid"]): row["first_seen_at"]
            for row in connection.execute(
                """
                SELECT allocation_id, gpu_uuid, first_seen_at
                FROM agent_local_claims WHERE host_id = ?
                """,
                (host_id,),
            ).fetchall()
        }
        connection.execute(
            "DELETE FROM agent_local_claims WHERE host_id = ?", (host_id,)
        )

        current_gpus: set[str] = set()
        orphan_gpus: set[str] = set()
        seen_allocations: set[str] = set()
        for item in claims:
            if not isinstance(item, dict):
                continue
            allocation_id = str(item.get("allocation_id") or "").strip()
            instance_id = str(item.get("instance_id") or "").strip() or None
            raw_gpu_uuids = item.get("gpu_uuids") or []
            if (
                not allocation_id
                or not isinstance(raw_gpu_uuids, list)
            ):
                continue
            gpu_uuids = {
                str(gpu_uuid).strip()
                for gpu_uuid in raw_gpu_uuids
                if str(gpu_uuid).startswith("GPU-")
                and str(gpu_uuid) in observed_gpu_uuids
            }
            if not gpu_uuids:
                continue
            known_allocation = connection.execute(
                "SELECT status FROM allocations WHERE id = ?",
                (allocation_id,),
            ).fetchone()
            if known_allocation and known_allocation["status"] == "RELEASED":
                # A heartbeat can have been assembled before the agent
                # confirmed cleanup. Once release is acknowledged, an older
                # snapshot must not recreate a local claim and hide the GPU.
                continue
            desired_state = str(item.get("desired_state") or "") or None
            try:
                ssh_port = (
                    int(item["ssh_port"])
                    if item.get("ssh_port") is not None
                    else None
                )
            except (TypeError, ValueError):
                ssh_port = None
            matches = self._agent_claim_matches(
                connection,
                host_id,
                allocation_id,
                instance_id,
                gpu_uuids,
            )
            if not matches:
                orphan_gpus.update(gpu_uuids)
                if allocation_id not in previous_allocations:
                    add_event(
                        connection,
                        "orphaned_local_claim",
                        f"Host reported unknown local allocation {allocation_id}",
                        severity="warning",
                        host_id=host_id,
                        instance_id=instance_id,
                        detail={
                            "allocation_id": allocation_id,
                            "gpu_uuids": sorted(gpu_uuids),
                        },
                    )
            for gpu_uuid in sorted(gpu_uuids):
                current_gpus.add(gpu_uuid)
                first_seen = old_first_seen.get(
                    (allocation_id, gpu_uuid), now
                )
                connection.execute(
                    """
                    INSERT INTO agent_local_claims(
                        host_id, allocation_id, gpu_uuid, instance_id,
                        desired_state, ssh_port, first_seen_at, observed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        host_id,
                        allocation_id,
                        gpu_uuid,
                        instance_id,
                        desired_state,
                        ssh_port,
                        first_seen,
                        now,
                    ),
                )
            seen_allocations.add(allocation_id)

        for gpu_uuid in orphan_gpus:
            db_claim = connection.execute(
                "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()
            gpu = connection.execute(
                "SELECT state FROM gpus WHERE gpu_uuid = ?", (gpu_uuid,)
            ).fetchone()
            if (
                db_claim is None
                and gpu is not None
                and gpu["state"] in {"AVAILABLE", "MINING"}
            ):
                transition_gpu(
                    connection,
                    gpu_uuid,
                    "MAINTENANCE",
                    reason="agent holds an unowned local workload claim",
                    actor="control-plane",
                    timestamp=now,
                )

        for gpu_uuid in previous_gpus - current_gpus:
            db_claim = connection.execute(
                "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()
            gpu = connection.execute(
                "SELECT state, mining_active FROM gpus WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()
            if (
                db_claim is None
                and gpu is not None
                and gpu["state"] == "MAINTENANCE"
            ):
                transition_gpu(
                    connection,
                    gpu_uuid,
                    "MINING" if gpu["mining_active"] else "AVAILABLE",
                    reason="agent local claim reconciled",
                    actor="control-plane",
                    timestamp=now,
                )

    def _thermal_host(self, connection, host_id):
        lock = " FOR UPDATE" if self.database.backend == "postgresql" else ""
        return connection.execute(
            "SELECT * FROM hosts WHERE host_id = ?" + lock, (host_id,)
        ).fetchone()

    def tighten_thermal_policy(self, uid, body, actor):
        scope = body.get("scope")
        reason = " ".join(str(body.get("reason") or "").split())
        if (scope not in ("host", "gpu") or not 3 <= len(reason) <= 200
                or not body.get("limits") or set(body) != {"limits", "scope", "reason"}):
            raise CoreError("Invalid thermal settings request")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                gpu = connection.execute("SELECT host_id FROM gpus WHERE gpu_uuid = ?", (uid,)).fetchone()
                if not gpu:
                    raise CoreError("Unknown board")
                host_id = gpu["host_id"]
                host = self._thermal_host(connection, host_id)
                metadata = json.loads(host["metadata_json"] or "{}")
                policies = metadata.setdefault("thermal_limits", {})
                key = "*" if scope == "host" else uid
                try:
                    current = thermal.limits(policies.get("*",{}), policies.get(key,{}))
                    desired = thermal.limits(current, body["limits"])
                    if desired == current or any(desired[k] != v for k,v in body["limits"].items()):
                        raise ValueError("Only stricter thermal settings are permitted")
                    policies[key] = desired
                    for policy in policies.values():
                        thermal.limits(policies.get("*",{}),policy)
                except ValueError as exc:
                    raise CoreError(str(exc)) from exc
                connection.execute("UPDATE hosts SET metadata_json = ? WHERE host_id = ?",
                                   (json.dumps(metadata),host_id))
                add_event(connection,"thermal_settings","Thermal protection tightened",
                          host_id=host_id,gpu_uuid=uid,detail=dict(actor=actor,reason=reason,
                          scope=scope,previous=current,limits=desired))
                return {"limits":desired,"scope":scope,"pending_heartbeat":True}
        finally:
            connection.close()

    def _upsert_gpu_from_heartbeat(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        gpu: dict[str, Any],
        now: float,
        quarantine: dict[str, str],
    ) -> None:
        gpu_uuid = gpu["uuid"]
        health = gpu.get("health") or {}
        health_status = str(health.get("status") or "unknown")
        health_detail = str(health.get("detail") or "")
        if health_status not in {"ok", "warning", "unhealthy", "unknown"}:
            health_status = "unknown"
        mining_active = 1 if bool(gpu.get("mining_active")) else 0
        mining_enabled = 1 if bool(gpu.get("mining_enabled")) else 0
        existing = connection.execute(
            "SELECT * FROM gpus WHERE gpu_uuid = ?", (gpu_uuid,)
        ).fetchone()
        operator_quarantined = bool(
            existing is not None and existing["operator_quarantine"]
        )
        operator_reason = (
            str(existing["operator_quarantine_reason"] or "")
            if operator_quarantined and existing is not None
            else ""
        )
        is_quarantined = gpu_uuid in quarantine
        if operator_quarantined:
            commercial_qualified = 0
            qualification_reason = operator_reason or "operator quarantine"
        elif is_quarantined:
            commercial_qualified = 0
            qualification_reason = quarantine[gpu_uuid]
        elif health_status == "unhealthy":
            commercial_qualified = 0
            qualification_reason = health_detail or "agent reported unhealthy"
        else:
            commercial_qualified = 1
            qualification_reason = None
        topology = thermal.topology_only(gpu.get("topology") or {})
        previous = json.loads(existing["topology_json"] or "{}").get("thermal") if existing else None
        if "thermal" in gpu or previous is not None:
            reported = gpu.get("thermal")
            if not isinstance(reported,dict) or len(json.dumps(reported)) > 24576:
                reported = {}
            view = thermal.projection(
                reported, now, host_id=host_id, uuid=gpu_uuid, model=gpu.get("model")
            )
            last_event = (previous or {}).get("last_event_at",0)
            for event in (view.get("events") or [])[-12:]:
                if (not isinstance(event,dict) or not thermal.number(event.get("at"))
                        or not last_event < event["at"] <= now+2):
                    continue
                last_event = event["at"]
                kind = str(event.get("kind") or "unknown")[:32]
                severity = ("error" if kind in {"critical","inspection","unavailable","urgent","maintenance","review_aborted"}
                            else "info" if kind in {"healthy","recovering","inspected","review_passed"} else "warning")
                add_event(connection,"thermal_protection","GPU thermal state: "+kind,
                          severity=severity,host_id=host_id,gpu_uuid=gpu_uuid,detail=event)
            topology["thermal"] = dict(view,last_event_at=last_event)
            if commercial_qualified and not thermal.eligible(view,now):
                commercial_qualified = 0
                qualification_reason = "Thermal protection: " + str(view.get("reason") or "allocation on hold")[:128]
        common_values = {
            "alias": gpu.get("alias"),
            "pci_bus_id": gpu.get("pci_bus_id"),
            "model": str(gpu.get("model") or "unknown"),
            "vram_mb": int(gpu.get("vram_mb") or 0),
            "vram_used_mb": gpu.get("vram_used_mb"),
            "gpu_utilization_percent": gpu.get("gpu_utilization_percent"),
            "gpu_utilization_reported_percent": gpu.get(
                "gpu_utilization_reported_percent"
            ),
            "gpu_utilization_quality": str(
                gpu.get("gpu_utilization_quality") or "unknown"
            ),
            "gpu_utilization_reason": gpu.get(
                "gpu_utilization_reason"
            ),
            "gpu_memory_utilization_percent": gpu.get(
                "gpu_memory_utilization_percent"
            ),
            "gpu_performance_state": gpu.get("gpu_performance_state"),
            "gpu_sm_clock_mhz": gpu.get("gpu_sm_clock_mhz"),
            "gpu_memory_clock_mhz": gpu.get("gpu_memory_clock_mhz"),
            "gpu_compute_process_count": gpu.get(
                "gpu_compute_process_count"
            ),
            "driver_version": gpu.get("driver_version"),
            "mining_enabled": mining_enabled,
            "mining_active": mining_active,
            "hashrate_hs": float(gpu.get("hashrate_hs") or 0),
            "accepted_shares": int(gpu.get("accepted_shares") or 0),
            "rejected_shares": int(gpu.get("rejected_shares") or 0),
            "temperature_c": gpu.get("temperature_c"),
            "power_draw_w": gpu.get("power_draw_w"),
            "power_limit_w": gpu.get("power_limit_w"),
            "pcie_gen_current": gpu.get("pcie_gen_current"),
            "pcie_gen_max": gpu.get("pcie_gen_max"),
            "pcie_width_current": gpu.get("pcie_width_current"),
            "pcie_width_max": gpu.get("pcie_width_max"),
            "topology_json": json.dumps(
                topology, sort_keys=True
            ),
            "health_status": health_status,
            "health_detail": (
                operator_reason
                if operator_quarantined
                else (
                    quarantine[gpu_uuid] if is_quarantined else health_detail
                )
            ),
            "commercial_qualified": commercial_qualified,
            "qualification_reason": qualification_reason,
            "last_seen": now,
            "telemetry_collected_at": now,
            "updated_at": now,
        }
        if existing is None:
            initial_state = (
                "UNHEALTHY"
                if health_status == "unhealthy"
                else ("MINING" if mining_active else "AVAILABLE")
            )
            connection.execute(
                """
                INSERT INTO gpus(
                    gpu_uuid, host_id, alias, pci_bus_id, model, vram_mb,
                    vram_used_mb, gpu_utilization_percent, driver_version,
                    state, desired_mining, mining_enabled,
                    mining_active, hashrate_hs, accepted_shares, rejected_shares,
                    temperature_c, power_draw_w, power_limit_w,
                    pcie_gen_current, pcie_gen_max, pcie_width_current,
                    pcie_width_max, health_status, health_detail,
                    commercial_qualified, qualification_reason,
                    topology_json, last_seen, created_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    gpu_uuid,
                    host_id,
                    common_values["alias"],
                    common_values["pci_bus_id"],
                    common_values["model"],
                    common_values["vram_mb"],
                    common_values["vram_used_mb"],
                    common_values["gpu_utilization_percent"],
                    common_values["driver_version"],
                    initial_state,
                    common_values["mining_enabled"],
                    common_values["mining_enabled"],
                    common_values["mining_active"],
                    common_values["hashrate_hs"],
                    common_values["accepted_shares"],
                    common_values["rejected_shares"],
                    common_values["temperature_c"],
                    common_values["power_draw_w"],
                    common_values["power_limit_w"],
                    common_values["pcie_gen_current"],
                    common_values["pcie_gen_max"],
                    common_values["pcie_width_current"],
                    common_values["pcie_width_max"],
                    common_values["health_status"],
                    common_values["health_detail"],
                    commercial_qualified,
                    qualification_reason,
                    common_values["topology_json"],
                    common_values["last_seen"],
                    now,
                    now,
                ),
            )
            add_event(
                connection,
                "gpu_registered",
                f"Registered {common_values['model']} {gpu_uuid}",
                host_id=host_id,
                gpu_uuid=gpu_uuid,
                detail={
                    "state": initial_state,
                    "commercial_qualified": bool(commercial_qualified),
                    "health_status": health_status,
                },
            )
            return

        assignments = ", ".join(f"{key} = ?" for key in common_values)
        connection.execute(
            f"UPDATE gpus SET {assignments} WHERE gpu_uuid = ?",
            (*common_values.values(), gpu_uuid),
        )
        if (
            int(existing["commercial_qualified"] or 0)
            != int(commercial_qualified)
            or str(existing["qualification_reason"] or "")
            != str(qualification_reason or "")
        ):
            add_event(
                connection,
                "gpu_commercial_qualification_changed",
                (
                    f"{common_values['model']} {gpu_uuid} qualified for "
                    "commercial allocation"
                    if commercial_qualified
                    else f"{common_values['model']} {gpu_uuid} excluded from "
                    "commercial allocation"
                ),
                severity="info" if commercial_qualified else "warning",
                host_id=host_id,
                gpu_uuid=gpu_uuid,
                detail={
                    "previous_commercial_qualified": bool(
                        existing["commercial_qualified"]
                    ),
                    "new_commercial_qualified": bool(commercial_qualified),
                    "previous_reason": existing["qualification_reason"],
                    "new_reason": qualification_reason,
                },
            )
        claim = connection.execute(
            "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?", (gpu_uuid,)
        ).fetchone()
        if claim is not None:
            return
        if (
            mining_active
            and not int(existing["desired_mining"] or 0)
            and existing["state"] in {"AVAILABLE", "MINING"}
        ):
            # Reconcile a stale desired flag only from observed running
            # mining intent with no customer claim. A manually stopped or
            # masked unit reports mining_active=0 and remains stopped.
            connection.execute(
                "UPDATE gpus SET desired_mining = 1 WHERE gpu_uuid = ?",
                (gpu_uuid,),
            )
        current_state = existing["state"]
        try:
            if health_status == "unhealthy":
                if current_state != "UNHEALTHY":
                    transition_gpu(
                        connection,
                        gpu_uuid,
                        "UNHEALTHY",
                        reason=health_detail or "agent health check failed",
                        actor="agent",
                        timestamp=now,
                    )
            elif current_state == "UNHEALTHY":
                # A previously unhealthy GPU requires explicit maintenance clearance.
                pass
            elif current_state == "OFFLINE":
                target = "MINING" if mining_active else "AVAILABLE"
                transition_gpu(
                    connection,
                    gpu_uuid,
                    target,
                    reason="agent heartbeat restored GPU",
                    actor="agent",
                    timestamp=now,
                )
            elif current_state in {"MINING", "AVAILABLE"}:
                target = "MINING" if mining_active else "AVAILABLE"
                if target != current_state:
                    transition_gpu(
                        connection,
                        gpu_uuid,
                        target,
                        reason="observed mining state",
                        actor="agent",
                        timestamp=now,
                    )
        except RuntimeError as error:
            add_event(
                connection,
                "gpu_transition_error",
                str(error),
                severity="warning",
                host_id=host_id,
                gpu_uuid=gpu_uuid,
            )

    def _ingest_instance_metrics(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        metrics: list[dict[str, Any]],
        now: float,
    ) -> None:
        observed_ids: set[str] = set()
        for metric in metrics:
            if not isinstance(metric, dict):
                continue
            instance_id = str(metric.get("instance_id") or "")
            if not instance_id:
                continue
            instance = connection.execute(
                "SELECT * FROM instances WHERE id = ? AND host_id = ?",
                (instance_id, host_id),
            ).fetchone()
            if instance is None:
                continue
            observed_ids.add(instance_id)
            previous = connection.execute(
                """
                SELECT collected_at, cpu_percent, memory_mb, detail_json
                FROM instance_metrics
                WHERE instance_id = ?
                ORDER BY id DESC LIMIT 1
                """,
                (instance_id,),
            ).fetchone()
            running = 1 if bool(metric.get("running")) else 0
            connection.execute(
                """
                INSERT INTO instance_metrics(
                    instance_id, collected_at, container_state, running,
                    cpu_percent, memory_mb, disk_used_gb, pids, detail_json,
                    storage_used_bytes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    instance_id,
                    now,
                    metric.get("container_state"),
                    running,
                    metric.get("cpu_percent"),
                    metric.get("memory_mb"),
                    metric.get("disk_used_gb"),
                    metric.get("pids"),
                    json.dumps(metric, sort_keys=True),
                    metric.get("storage_used_bytes"),
                ),
            )
            signals = self._instance_abuse_signals(
                instance,
                metric,
                previous,
                now,
            )
            if signals:
                recent = connection.execute(
                    """
                    SELECT 1 FROM system_events
                    WHERE instance_id = ? AND kind = 'abuse_signal'
                      AND created_at >= ?
                    LIMIT 1
                    """,
                    (
                        instance_id,
                        now
                        - max(
                            30,
                            min(
                                int(
                                    self.config.get(
                                        "abuse_alert_cooldown_s",
                                        300,
                                    )
                                ),
                                3600,
                            ),
                        ),
                    ),
                ).fetchone()
                if recent is None:
                    add_event(
                        connection,
                        "abuse_signal",
                        f"Resource-abuse signal detected for {instance_id}",
                        severity="warning",
                        host_id=host_id,
                        instance_id=instance_id,
                        detail={"signals": signals},
                    )
            if instance["status"] == "READY":
                if running:
                    self._ensure_open_usage_interval(
                        connection, instance, started_at=now
                    )
                elif (metric.get("allocation_id") == instance["allocation_id"]
                      and thermal.number(metric.get("thermal_stop_at"))
                      and float(instance["ready_at"] or instance["updated_at"]) <= metric["thermal_stop_at"] <= now+2):
                    stopped_at = min(now,metric["thermal_stop_at"])
                    self._close_usage_intervals(connection,instance_id,stopped_at,"thermal_protection")
                    self._revoke_instance_workspace_access(connection,instance_id,now)
                    connection.execute(
                        "UPDATE instances SET status = 'INTERRUPTED', status_reason = 'thermal_protection', "
                        "updated_at = ? WHERE id = ?", (now,instance_id))
                    add_event(connection,"thermal_interruption","Host isolated the workload",
                              severity="error",host_id=host_id,instance_id=instance_id,
                              detail={"stopped_at":stopped_at})
                elif now - float(instance["ready_at"] or instance["updated_at"]) > 15:
                    self._close_usage_intervals(
                        connection, instance_id, now, "unexpected_interruption"
                    )
                    connection.execute(
                        """
                        UPDATE instances SET status = 'INTERRUPTED',
                            status_reason = 'container_not_running',
                            updated_at = ? WHERE id = ?
                        """,
                        (now, instance_id),
                    )
                    add_event(
                        connection,
                        "unexpected_interruption",
                        f"Instance {instance_id} is not running",
                        severity="error",
                        host_id=host_id,
                        instance_id=instance_id,
                    )

        active_rows = connection.execute(
            """
            SELECT id, status FROM instances
            WHERE host_id = ? AND status = 'READY'
            """,
            (host_id,),
        ).fetchall()
        for row in active_rows:
            if row["id"] in observed_ids:
                continue
            instance = connection.execute(
                "SELECT ready_at, updated_at FROM instances WHERE id = ?",
                (row["id"],),
            ).fetchone()
            if (
                instance is not None
                and now - float(instance["ready_at"] or instance["updated_at"])
                <= 15
            ):
                continue
            self._close_usage_intervals(
                connection, row["id"], now, "unexpected_interruption"
            )
            connection.execute(
                """
                UPDATE instances SET status = 'INTERRUPTED',
                    status_reason = 'missing_from_agent',
                    updated_at = ? WHERE id = ?
                """,
                (now, row["id"]),
            )
            add_event(
                connection,
                "unexpected_interruption",
                f"Instance {row['id']} missing from agent metrics",
                severity="error",
                host_id=host_id,
                instance_id=row["id"],
            )

    def _instance_abuse_signals(
        self,
        instance: sqlite3.Row,
        metric: dict[str, Any],
        previous: sqlite3.Row | None,
        now: float,
    ) -> list[dict[str, Any]]:
        signals: list[dict[str, Any]] = []
        cpu = metric.get("cpu_percent")
        cpu_threshold = float(self.config.get("abuse_cpu_percent", 95))
        if cpu is not None and float(cpu) >= cpu_threshold:
            signals.append(
                {
                    "kind": "cpu",
                    "value_percent": round(float(cpu), 3),
                    "threshold_percent": cpu_threshold,
                }
            )
        memory = metric.get("memory_mb")
        allocated = int(instance["memory_mb"] or 0)
        memory_threshold = float(self.config.get("abuse_memory_fraction", 0.95))
        if memory is not None and allocated > 0:
            fraction = float(memory) / allocated
            if fraction >= memory_threshold:
                signals.append(
                    {
                        "kind": "memory",
                        "value_percent": round(fraction * 100, 3),
                        "threshold_percent": round(memory_threshold * 100, 3),
                    }
                )
        if previous is None:
            return signals
        elapsed = max(0.001, now - float(previous["collected_at"]))
        try:
            old = json.loads(previous["detail_json"] or "{}")
        except json.JSONDecodeError:
            old = {}
        for field, threshold_key, default_mbps, label in (
            ("network_tx_bytes", "abuse_upload_mbps", 200, "upload"),
            ("network_rx_bytes", "abuse_download_mbps", 800, "download"),
            (
                "block_write_bytes",
                "abuse_block_write_mbps",
                750,
                "block_write",
            ),
        ):
            current_value = metric.get(field)
            old_value = old.get(field)
            if current_value is None or old_value is None:
                continue
            delta = max(0, int(current_value) - int(old_value))
            rate_mbps = delta * 8 / elapsed / 1_000_000
            threshold = float(self.config.get(threshold_key, default_mbps))
            if rate_mbps >= threshold:
                signals.append(
                    {
                        "kind": label,
                        "value_mbps": round(rate_mbps, 3),
                        "threshold_mbps": threshold,
                    }
                )
        return signals

    def claim_command(self, host_id: str) -> dict[str, Any] | None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                now = utc_now()
                timeout = float(self.config.get("command_timeout_s", 45))
                expire_unclaimed_cache_jobs(connection, now, host_id)
                row = connection.execute(
                    """
                    SELECT * FROM commands
                    WHERE host_id = ? AND (
                        (state = 'pending' AND available_at <= ?)
                        OR (state = 'inflight' AND claimed_at < ?)
                    )
                    ORDER BY created_at
                    LIMIT 1
                    """,
                    (host_id, now, now - timeout),
                ).fetchone()
                if row is None:
                    return None
                connection.execute(
                    """
                    UPDATE commands SET state = 'inflight',
                        attempts = attempts + 1, claimed_at = ?
                    WHERE id = ?
                    """,
                    (now, row["id"]),
                )
                return {
                    "id": row["id"],
                    "kind": row["kind"],
                    "host_id": row["host_id"],
                    "allocation_id": row["allocation_id"],
                    "instance_id": row["instance_id"],
                    "fence_token": row["fence_token"],
                    "idempotency_key": row["idempotency_key"],
                    "payload": json.loads(row["payload_json"]),
                    "created_at": utc_iso(row["created_at"]),
                    "attempt": int(row["attempts"]) + 1,
                }
        finally:
            connection.close()

    def command_result(
        self,
        host_id: str,
        command_id: str,
        *,
        success: bool,
        result: dict[str, Any] | None,
        error: str | None,
    ) -> dict[str, Any]:
        command_result = result or {}
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                command = connection.execute(
                    "SELECT * FROM commands WHERE id = ? AND host_id = ?",
                    (command_id, host_id),
                ).fetchone()
                if command is None:
                    raise CoreError("unknown command for host")
                if command["state"] in {"completed", "failed"}:
                    return {
                        "id": command["id"],
                        "state": command["state"],
                        "idempotent": True,
                    }
                if command["state"] == "cancelled":
                    return {
                        "id": command["id"],
                        "state": "cancelled",
                        "idempotent": True,
                    }
                if command["allocation_id"] and command["fence_token"]:
                    allocation = connection.execute(
                        "SELECT fence_token FROM allocations WHERE id = ?",
                        (command["allocation_id"],),
                    ).fetchone()
                    if (
                        allocation is None
                        or allocation["fence_token"] != command["fence_token"]
                    ):
                        raise CoreError("stale command fence token")
                now = utc_now()
                state = "completed" if success else "failed"
                connection.execute(
                    """
                    UPDATE commands SET state = ?, completed_at = ?,
                        result_json = ?, error = ?
                    WHERE id = ?
                    """,
                    (
                        state,
                        now,
                        json.dumps(command_result, sort_keys=True),
                        None if success else (error or "agent command failed"),
                        command_id,
                    ),
                )
                self._advance_after_command(
                    connection,
                    command,
                    success=success,
                    result=command_result,
                    error=error,
                    now=now,
                )
                connection.execute(
                    "UPDATE commands SET processed_at = ? WHERE id = ?",
                    (now, command_id),
                )
                return {"id": command_id, "state": state}
        finally:
            connection.close()

    def _advance_after_command(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        *,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        kind = command["kind"]
        if kind == "prepare_gpus":
            self._after_prepare(
                connection, command, success, result, error, now
            )
        elif kind == "provision_instance":
            self._after_provision(
                connection, command, success, result, error, now
            )
        elif kind == "cleanup_allocation":
            self._after_cleanup(
                connection, command, success, result, error, now
            )
        elif kind == "terminate_instance":
            self._after_terminate(
                connection, command, success, result, error, now
            )
        elif kind == "stop_instance":
            self._after_stop(connection, command, success, result, error, now)
        elif kind == "start_instance":
            self._after_start(connection, command, success, result, error, now)
        elif kind == "install_access_key":
            payload = json.loads(command["payload_json"] or "{}")
            access_id = str(payload.get("access_id") or "")
            if access_id:
                connection.execute(
                    """
                    UPDATE workspace_access_sessions
                    SET state = ?, endpoint_json = ?, error = ?
                    WHERE id = ? AND state IN ('REQUESTED', 'ACTIVE')
                    """,
                    (
                        "ACTIVE" if success else "FAILED",
                        json.dumps(result or {}, sort_keys=True),
                        None if success else (error or "access preparation failed"),
                        access_id,
                    ),
                )
        elif kind == "revoke_access_key":
            payload = json.loads(command["payload_json"] or "{}")
            access_id = str(payload.get("access_id") or "")
            if access_id:
                connection.execute(
                    """
                    UPDATE workspace_access_sessions
                    SET state = 'REVOKED', revoked_at = COALESCE(revoked_at, ?),
                        error = CASE WHEN ? THEN error ELSE ? END
                    WHERE id = ?
                    """,
                    (
                        now,
                        bool(success),
                        error or "access revocation failed",
                        access_id,
                    ),
                )
        elif kind in {"instance_logs", "update_agent_config"}:
            return

    def _after_prepare(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        allocation = connection.execute(
            "SELECT * FROM allocations WHERE id = ?", (command["allocation_id"],)
        ).fetchone()
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if allocation is None or instance is None:
            return
        if not success:
            if allocation["status"] != "RESERVED" or instance["status"] not in {
                "PROVISIONING",
                "STARTING",
            }:
                if instance["status"] == "TERMINATING":
                    self._enqueue_terminate(
                        connection, instance, allocation, now
                    )
                elif instance["status"] == "FAILED":
                    self._enqueue_cleanup(
                        connection,
                        allocation,
                        instance,
                        now,
                        reason=error or "stale preparation failed",
                    )
                return
            self._handle_failure(
                connection,
                allocation,
                instance,
                f"GPU preparation failed: {error or 'unknown error'}",
                now,
            )
            return
        if allocation["status"] != "RESERVED" or instance["status"] not in {
            "PROVISIONING",
            "STARTING",
        }:
            if instance["status"] == "TERMINATING":
                self._enqueue_terminate(
                    connection, instance, allocation, now
                )
            elif instance["status"] == "FAILED":
                self._enqueue_cleanup(
                    connection,
                    allocation,
                    instance,
                    now,
                    reason="allocation became terminal before preparation result",
                )
            return
        provisioning_timeout = float(
            self.config.get("provisioning_timeout_s", 900)
        )
        provisioning_deadline = now + max(1.0, provisioning_timeout)
        connection.execute(
            """
            UPDATE allocations
            SET status = 'PROVISIONING', prepared_at = ?,
                reservation_expires_at = NULL,
                provisioning_deadline_at = ?
            WHERE id = ?
            """,
            (now, provisioning_deadline, allocation["id"]),
        )
        connection.execute(
            """
            UPDATE instances SET provisioning_started_at = ?,
                status_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                now,
                (
                    "starting_instance"
                    if instance["status"] == "STARTING"
                    else "provisioning_instance"
                ),
                now,
                instance["id"],
            ),
        )
        for gpu in connection.execute(
            "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ?",
            (instance["id"],),
        ):
            transition_gpu(
                connection,
                gpu["gpu_uuid"],
                "PROVISIONING",
                reason="mining stopped and GPU released",
                actor="agent",
                instance_id=instance["id"],
                allocation_id=allocation["id"],
                fence_token=allocation["fence_token"],
                timestamp=now,
            )
        host = connection.execute(
            "SELECT network_json FROM hosts WHERE host_id = ?",
            (allocation["host_id"],),
        ).fetchone()
        network = json.loads(host["network_json"] or "{}") if host else {}
        gpu_uuids = [
            row["gpu_uuid"]
            for row in connection.execute(
                "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ? ORDER BY gpu_uuid",
                (instance["id"],),
            )
        ]
        self._enqueue(
            connection,
            allocation["host_id"],
            "provision_instance",
            idempotency_key=(
                f"provision:{allocation['id']}:g"
                f"{int(allocation['compute_generation'] or 1)}"
            ),
            allocation_id=allocation["id"],
            instance_id=instance["id"],
            fence_token=allocation["fence_token"],
            payload={
                "allocation_id": allocation["id"],
                "instance_id": instance["id"],
                "fence_token": allocation["fence_token"],
                "name": instance["name"],
                "image": instance["image"],
                "gpu_uuids": gpu_uuids,
                "vcpus": instance["vcpus"],
                "memory_mb": instance["memory_mb"],
                "disk_gb": instance["disk_gb"],
                "storage_bytes": instance["storage_bytes"],
                "ssh_public_key": instance["ssh_public_key"],
                "access_path_id": instance["access_path_id"],
                "env": json.loads(instance["env_json"] or "{}"),
                "tailscale_ip": network.get("tailscale_ip"),
                "ssh_port": instance["ssh_port"],
                "template_qualification": json.loads(
                    allocation["template_qualification_json"] or "{}"
                ),
                "compute_generation": int(
                    allocation["compute_generation"] or 1
                ),
                "model_cache_ids": json.loads(
                    allocation["model_cache_json"] or "[]"
                ),
                "model_id": allocation["model_id"],
            },
            now=now,
        )
        add_event(
            connection,
            "gpu_release_confirmed",
            f"GPUs released for {instance['name']}",
            host_id=allocation["host_id"],
            instance_id=instance["id"],
            detail={
                "latencies_s": result.get("latencies_s", {}),
                "release": result.get("release", {}),
            },
        )

    def _after_provision(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        allocation = connection.execute(
            "SELECT * FROM allocations WHERE id = ?", (command["allocation_id"],)
        ).fetchone()
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if allocation is None or instance is None:
            return
        if not success:
            if instance["status"] in {
                "TERMINATING",
                "TERMINATED",
                "FAILED",
            } or allocation["status"] in {"RELEASED", "TERMINATING", "FAILED"}:
                if instance["status"] == "TERMINATING":
                    self._enqueue_terminate(
                        connection, instance, allocation, now
                    )
                elif instance["status"] == "FAILED":
                    self._enqueue_cleanup(
                        connection,
                        allocation,
                        instance,
                        now,
                        reason=error or "stale provisioning failed",
                    )
                return
            self._handle_failure(
                connection,
                allocation,
                instance,
                f"Instance provisioning failed: {error or 'unknown error'}",
                now,
            )
            return
        if (
            instance["status"] not in {"PROVISIONING", "STARTING"}
            or allocation["status"] != "PROVISIONING"
        ):
            if instance["status"] == "TERMINATING":
                self._enqueue_terminate(
                    connection, instance, allocation, now
                )
            elif instance["status"] == "FAILED":
                self._enqueue_cleanup(
                    connection,
                    allocation,
                    instance,
                    now,
                    reason="allocation became terminal before provisioning result",
                )
            return
        ready_at = float(result.get("ready_at") or now)
        connection.execute(
            """
            UPDATE allocations SET status = 'ACTIVE', provisioned_at = ?,
                provisioning_deadline_at = NULL
            WHERE id = ?
            """,
            (ready_at, allocation["id"]),
        )
        connection.execute(
            """
            UPDATE instances SET status = 'READY', status_reason = 'ready',
                ready_at = ?, ssh_host = ?, ssh_port = ?,
                ssh_host_key_fingerprint = ?, container_name = ?,
                stopped_at = NULL, updated_at = ?, error = NULL
            WHERE id = ?
            """,
            (
                ready_at,
                result.get("ssh_host"),
                result.get("ssh_port") or instance["ssh_port"],
                result.get("ssh_host_key_fingerprint"),
                result.get("container_name"),
                now,
                instance["id"],
            ),
        )
        for gpu in connection.execute(
            "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ?",
            (instance["id"],),
        ):
            transition_gpu(
                connection,
                gpu["gpu_uuid"],
                "RENTED",
                reason="instance ready",
                actor="agent",
                instance_id=instance["id"],
                allocation_id=allocation["id"],
                fence_token=allocation["fence_token"],
                timestamp=ready_at,
            )
        updated_instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (instance["id"],)
        ).fetchone()
        self._ensure_open_usage_interval(
            connection, updated_instance, started_at=ready_at
        )
        add_event(
            connection,
            "instance_ready",
            f"Instance {instance['name']} is ready",
            host_id=allocation["host_id"],
            instance_id=instance["id"],
            detail={
                "ssh_host": result.get("ssh_host"),
                "ssh_port": result.get("ssh_port"),
                "image_cached": result.get("image_cached"),
                "latencies_s": result.get("latencies_s", {}),
            },
        )

    def _handle_failure(
        self,
        connection: sqlite3.Connection,
        allocation: sqlite3.Row,
        instance: sqlite3.Row,
        message: str,
        now: float,
    ) -> None:
        if (
            instance["stop_mode"] == "storage_only"
            and int(instance["compute_generation"] or 1) > 1
        ):
            # A failed restart must fence and release only the attempted
            # compute generation. The retained encrypted workspace stays on
            # its original host and remains available through storage access.
            connection.execute(
                """
                UPDATE allocations SET status = 'ACTIVE', error = ?,
                    reservation_expires_at = NULL,
                    provisioning_deadline_at = NULL
                WHERE id = ?
                """,
                (message, allocation["id"]),
            )
            connection.execute(
                """
                UPDATE instances SET status = 'STOPPING',
                    status_reason = 'start_failed_retaining_files',
                    error = ?, updated_at = ? WHERE id = ?
                """,
                (message, now, instance["id"]),
            )
            restart_map = {
                row["gpu_uuid"]: bool(row["previous_desired_mining"])
                for row in connection.execute(
                    """
                    SELECT gpu_uuid, previous_desired_mining
                    FROM gpu_claims WHERE allocation_id = ?
                    """,
                    (allocation["id"],),
                ).fetchall()
            }
            for gpu_uuid in restart_map:
                try:
                    transition_gpu(
                        connection,
                        gpu_uuid,
                        "CLEANING",
                        reason="restart failure cleanup",
                        actor="control-plane",
                        instance_id=instance["id"],
                        allocation_id=allocation["id"],
                        fence_token=allocation["fence_token"],
                        timestamp=now,
                    )
                except RuntimeError:
                    pass
            self._enqueue(
                connection,
                allocation["host_id"],
                "stop_instance",
                idempotency_key=(
                    f"restart-failure:{instance['id']}:generation:"
                    f"{int(instance['compute_generation'] or 1)}"
                ),
                allocation_id=allocation["id"],
                instance_id=instance["id"],
                fence_token=allocation["fence_token"],
                payload={
                    "instance_id": instance["id"],
                    "allocation_id": allocation["id"],
                    "fence_token": allocation["fence_token"],
                    "compute_generation": int(
                        instance["compute_generation"] or 1
                    ),
                    "container_name": instance["container_name"],
                    "release_compute": True,
                    "restart_mining_by_gpu": restart_map,
                    "start_failure": True,
                },
                now=now,
            )
            add_event(
                connection,
                "instance_start_recovery",
                f"Restart failed for {instance['name']}; retained files are preserved",
                severity="warning",
                host_id=allocation["host_id"],
                instance_id=instance["id"],
                detail={"error": message},
            )
            return
        connection.execute(
            """
            UPDATE allocations SET status = 'FAILED', error = ?,
                reservation_expires_at = NULL,
                provisioning_deadline_at = NULL
            WHERE id = ?
            """,
            (message, allocation["id"]),
        )
        connection.execute(
            """
            UPDATE instances SET status = 'FAILED', status_reason = ?,
                error = ?, updated_at = ? WHERE id = ?
            """,
            (message, message, now, instance["id"]),
        )
        gpus = [
            row["gpu_uuid"]
            for row in connection.execute(
                "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ?",
                (instance["id"],),
            )
        ]
        for gpu_uuid in gpus:
            try:
                transition_gpu(
                    connection,
                    gpu_uuid,
                    "CLEANING",
                    reason="provisioning failure cleanup",
                    actor="control-plane",
                    instance_id=instance["id"],
                    allocation_id=allocation["id"],
                    fence_token=allocation["fence_token"],
                    timestamp=now,
                )
            except RuntimeError:
                pass
        self._enqueue_cleanup(
            connection, allocation, instance, now, reason=message
        )
        add_event(
            connection,
            "provisioning_failed",
            message,
            severity="error",
            host_id=allocation["host_id"],
            instance_id=instance["id"],
        )

    def _enqueue_cleanup(
        self,
        connection: sqlite3.Connection,
        allocation: sqlite3.Row,
        instance: sqlite3.Row,
        now: float,
        *,
        reason: str,
    ) -> str:
        existing = connection.execute(
            """
            SELECT id FROM commands
            WHERE allocation_id = ?
              AND kind IN ('cleanup_allocation', 'terminate_instance')
              AND state IN ('pending', 'inflight', 'completed')
            ORDER BY created_at LIMIT 1
            """,
            (allocation["id"],),
        ).fetchone()
        if existing:
            return existing["id"]
        failed_count = int(
            connection.execute(
                """
                SELECT COUNT(*) FROM commands
                WHERE allocation_id = ? AND state = 'failed'
                """,
                (allocation["id"],),
            ).fetchone()[0]
        )
        gpu_uuids = [
            row["gpu_uuid"]
            for row in connection.execute(
                "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ? ORDER BY gpu_uuid",
                (instance["id"],),
            )
        ]
        restart_map = {
            row["gpu_uuid"]: bool(row["previous_desired_mining"])
            for row in connection.execute(
                """
                SELECT gpu_uuid, previous_desired_mining
                FROM gpu_claims WHERE allocation_id = ?
                """,
                (allocation["id"],),
            ).fetchall()
        }
        idempotency_key = (
            f"cleanup:{allocation['id']}"
            if failed_count == 0
            else f"cleanup:{allocation['id']}:retry:{failed_count}"
        )
        return self._enqueue(
            connection,
            allocation["host_id"],
            "cleanup_allocation",
            idempotency_key=idempotency_key,
            allocation_id=allocation["id"],
            instance_id=instance["id"],
            fence_token=allocation["fence_token"],
            payload={
                "allocation_id": allocation["id"],
                "instance_id": instance["id"],
                "fence_token": allocation["fence_token"],
                "gpu_uuids": gpu_uuids,
                "restart_mining": True,
                "restart_mining_by_gpu": restart_map,
                "reason": reason,
            },
            now=now,
        )

    def _after_cleanup(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        allocation = connection.execute(
            "SELECT * FROM allocations WHERE id = ?", (command["allocation_id"],)
        ).fetchone()
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if allocation is None or instance is None:
            return
        if not success:
            add_event(
                connection,
                "cleanup_failed",
                f"Cleanup failed: {error or 'unknown error'}",
                severity="error",
                host_id=allocation["host_id"],
                instance_id=instance["id"],
            )
            return
        self._release_allocation(
            connection,
            allocation,
            instance,
            final_instance_status=(
                "TERMINATED"
                if instance["status"] == "TERMINATING"
                else "FAILED"
            ),
            mining_recovered=bool(result.get("mining_recovered", True)),
            mining_result=result,
            now=now,
        )
        add_event(
            connection,
            "allocation_cleaned",
            f"Allocation {allocation['id']} cleaned",
            host_id=allocation["host_id"],
            instance_id=instance["id"],
            detail={"latencies_s": result.get("latencies_s", {})},
        )

    def _release_allocation(
        self,
        connection: sqlite3.Connection,
        allocation: sqlite3.Row,
        instance: sqlite3.Row,
        *,
        final_instance_status: str,
        mining_recovered: bool,
        mining_result: dict[str, Any] | None = None,
        now: float,
    ) -> None:
        mining_started = (mining_result or {}).get("mining_started_by_gpu")
        for row in connection.execute(
            "SELECT gpu_uuid FROM gpu_claims WHERE allocation_id = ?",
            (allocation["id"],),
        ).fetchall():
            gpu_uuid = row["gpu_uuid"]
            claim = connection.execute(
                """
                SELECT fence_token, previous_desired_mining
                FROM gpu_claims WHERE gpu_uuid = ?
                """,
                (gpu_uuid,),
            ).fetchone()
            if claim is None or claim["fence_token"] != allocation["fence_token"]:
                continue
            connection.execute(
                "DELETE FROM gpu_claims WHERE gpu_uuid = ? AND fence_token = ?",
                (gpu_uuid, allocation["fence_token"]),
            )
            gpu = connection.execute(
                "SELECT state, health_status, commercial_qualified FROM gpus WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()
            restart_expected = bool(claim["previous_desired_mining"])
            if isinstance(mining_started, dict):
                restart_ok = bool(mining_started.get(gpu_uuid))
            else:
                restart_ok = mining_recovered
            if gpu["health_status"] == "unhealthy":
                target = "MAINTENANCE"
            elif restart_expected and restart_ok:
                target = "MINING"
            else:
                target = "AVAILABLE"
            connection.execute(
                "UPDATE gpus SET desired_mining = ? WHERE gpu_uuid = ?",
                (
                    1
                    if restart_expected and restart_ok and target == "MINING"
                    else 0,
                    gpu_uuid,
                ),
            )
            try:
                transition_gpu(
                    connection,
                    gpu_uuid,
                    target,
                    reason="allocation released",
                    actor="control-plane",
                    instance_id=instance["id"],
                    allocation_id=allocation["id"],
                    fence_token=allocation["fence_token"],
                    timestamp=now,
                )
            except RuntimeError as transition_error:
                add_event(
                    connection,
                    "gpu_transition_error",
                    str(transition_error),
                    severity="warning",
                    gpu_uuid=gpu_uuid,
                )
        self._close_usage_intervals(
            connection, instance["id"], now, final_instance_status.lower()
        )
        connection.execute(
            """
            UPDATE allocations SET status = 'RELEASED', released_at = ?,
                reservation_expires_at = NULL,
                provisioning_deadline_at = NULL
            WHERE id = ?
            """,
            (now, allocation["id"]),
        )
        connection.execute(
            "DELETE FROM allocation_ports WHERE allocation_id = ?",
            (allocation["id"],),
        )
        connection.execute(
            "DELETE FROM agent_local_claims WHERE allocation_id = ?",
            (allocation["id"],),
        )
        connection.execute(
            """
            UPDATE instances SET status = ?, status_reason = 'allocation_released',
                terminated_at = ?, stopped_at = COALESCE(stopped_at, ?),
                storage_state = 'RELEASED', storage_released_at = ?,
                ssh_port = NULL, container_name = NULL,
                updated_at = ? WHERE id = ?
            """,
            (final_instance_status, now, now, now, now, instance["id"]),
        )
        connection.execute(
            """
            UPDATE storage_allocations
            SET state = 'RELEASED', released_at = COALESCE(released_at, ?),
                updated_at = ?
            WHERE instance_id = ?
            """,
            (now, now, instance["id"]),
        )

    def _after_terminate(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        allocation = connection.execute(
            "SELECT * FROM allocations WHERE id = ?", (command["allocation_id"],)
        ).fetchone()
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if allocation is None or instance is None:
            return
        if not success:
            connection.execute(
                "UPDATE instances SET status_reason = ?, error = ?, updated_at = ? WHERE id = ?",
                (
                    "termination_retry_pending",
                    error or "termination failed",
                    now,
                    instance["id"],
                ),
            )
            add_event(
                connection,
                "termination_failed",
                f"Termination failed: {error or 'unknown error'}",
                severity="error",
                host_id=allocation["host_id"],
                instance_id=instance["id"],
            )
            return
        terminated_at = float(result.get("terminated_at") or now)
        self._release_allocation(
            connection,
            allocation,
            instance,
            final_instance_status="TERMINATED",
            mining_recovered=bool(result.get("mining_recovered", True)),
            mining_result=result,
            now=terminated_at,
        )
        add_event(
            connection,
            "instance_terminated",
            f"Instance {instance['name']} terminated",
            host_id=allocation["host_id"],
            instance_id=instance["id"],
            detail={"latencies_s": result.get("latencies_s", {})},
        )

    def _after_stop(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if instance is None:
            return
        if instance["status"] != "STOPPING":
            return
        if not success:
            if instance["stop_mode"] == "storage_only":
                connection.execute(
                    """
                    UPDATE instances
                    SET status_reason = 'stop_recovery_required', error = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (error or "stop failed", now, instance["id"]),
                )
                add_event(
                    connection,
                    "instance_stop_recovery_required",
                    "Stop requires reconciliation before GPU resources are released",
                    severity="error",
                    host_id=instance["host_id"],
                    instance_id=instance["id"],
                    detail={"error": error or "unknown error"},
                )
                return
            connection.execute(
                "UPDATE instances SET status = 'READY', status_reason = ?, error = ?, updated_at = ? WHERE id = ?",
                (
                    "stop_failed",
                    error or "stop failed",
                    now,
                    instance["id"],
                ),
            )
            add_event(
                connection,
                "instance_stop_failed",
                f"Stop failed: {error or 'unknown error'}",
                severity="error",
                instance_id=instance["id"],
            )
            return
        stopped_at = float(result.get("stopped_at") or now)
        self._close_usage_intervals(
            connection, instance["id"], stopped_at, "instance_stopped"
        )
        if instance["stop_mode"] == "storage_only":
            self._release_compute_for_stop(
                connection,
                instance,
                result=result,
                stopped_at=stopped_at,
                now=now,
            )
            return
        connection.execute(
            """
            UPDATE instances SET status = 'STOPPED', status_reason = 'stopped',
                stopped_at = ?, updated_at = ?, error = NULL WHERE id = ?
            """,
            (stopped_at, now, instance["id"]),
        )

    def _release_compute_for_stop(
        self,
        connection: sqlite3.Connection,
        instance: sqlite3.Row,
        *,
        result: dict[str, Any],
        stopped_at: float,
        now: float,
    ) -> None:
        allocation = connection.execute(
            "SELECT * FROM allocations WHERE id = ?",
            (instance["allocation_id"],),
        ).fetchone()
        if allocation is None:
            raise CoreError("allocation is unavailable during storage-only stop")
        mining_started = result.get("mining_started_by_gpu")
        mining_recovered = bool(result.get("mining_recovered", True))
        released_gpu_uuids: list[str] = []
        for claim in connection.execute(
            "SELECT * FROM gpu_claims WHERE allocation_id = ?",
            (allocation["id"],),
        ).fetchall():
            gpu_uuid = str(claim["gpu_uuid"])
            if claim["fence_token"] != allocation["fence_token"]:
                continue
            released_gpu_uuids.append(gpu_uuid)
            connection.execute(
                "DELETE FROM gpu_claims WHERE gpu_uuid = ? AND fence_token = ?",
                (gpu_uuid, allocation["fence_token"]),
            )
            gpu = connection.execute(
                "SELECT health_status, desired_mining FROM gpus WHERE gpu_uuid = ?",
                (gpu_uuid,),
            ).fetchone()
            restart_expected = bool(claim["previous_desired_mining"])
            if isinstance(mining_started, dict):
                restart_ok = bool(mining_started.get(gpu_uuid))
            else:
                restart_ok = mining_recovered
            if gpu["health_status"] == "unhealthy":
                target = "MAINTENANCE"
            elif restart_expected and restart_ok:
                target = "MINING"
            else:
                target = "AVAILABLE"
            connection.execute(
                "UPDATE gpus SET desired_mining = ?, updated_at = ? WHERE gpu_uuid = ?",
                (
                    1 if restart_expected and restart_ok else 0,
                    now,
                    gpu_uuid,
                ),
            )
            try:
                current_gpu = connection.execute(
                    "SELECT state FROM gpus WHERE gpu_uuid = ?",
                    (gpu_uuid,),
                ).fetchone()
                if current_gpu and current_gpu["state"] not in {
                    "CLEANING",
                    "MINING",
                    "AVAILABLE",
                }:
                    transition_gpu(
                        connection,
                        gpu_uuid,
                        "CLEANING",
                        reason="storage-only stop confirms workload shutdown",
                        actor="agent",
                        instance_id=instance["id"],
                        allocation_id=allocation["id"],
                        fence_token=allocation["fence_token"],
                        timestamp=stopped_at,
                    )
                transition_gpu(
                    connection,
                    gpu_uuid,
                    target,
                    reason="storage-only stop released compute",
                    actor="agent",
                    instance_id=instance["id"],
                    allocation_id=allocation["id"],
                    fence_token=allocation["fence_token"],
                    timestamp=stopped_at,
                )
            except RuntimeError as transition_error:
                add_event(
                    connection,
                    "gpu_transition_error",
                    str(transition_error),
                    severity="warning",
                    gpu_uuid=gpu_uuid,
                )
        connection.execute(
            """
            UPDATE allocations
            SET status = 'RELEASED', released_at = ?, error = NULL,
                reservation_expires_at = NULL,
                provisioning_deadline_at = NULL
            WHERE id = ?
            """,
            (stopped_at, allocation["id"]),
        )
        connection.execute(
            "DELETE FROM allocation_ports WHERE allocation_id = ?",
            (allocation["id"],),
        )
        connection.execute(
            "DELETE FROM agent_local_claims WHERE allocation_id = ?",
            (allocation["id"],),
        )
        connection.execute(
            """
            INSERT INTO compute_releases(
                id, instance_id, allocation_id, compute_generation,
                gpu_uuids_json, reason, mining_recovered, released_at
            ) VALUES (?, ?, ?, ?, ?, 'storage_only_stop', ?, ?)
            """,
            (
                f"release-{uuid.uuid4()}",
                instance["id"],
                allocation["id"],
                int(allocation["compute_generation"] or 1),
                json.dumps(sorted(released_gpu_uuids)),
                int(mining_recovered),
                stopped_at,
            ),
        )
        connection.execute(
            """
            UPDATE instances
            SET status = 'STOPPED', status_reason = 'files_retained',
                stopped_at = ?, compute_released_at = ?, storage_state = 'RETAINED',
                ssh_port = NULL, container_name = NULL,
                updated_at = ?, error = NULL
            WHERE id = ?
            """,
            (stopped_at, stopped_at, now, instance["id"]),
        )
        connection.execute(
            """
            UPDATE storage_allocations
            SET state = 'RETAINED', updated_at = ?
            WHERE instance_id = ?
            """,
            (now, instance["id"]),
        )
        add_event(
            connection,
            "compute_released_storage_retained",
            f"Compute released for {instance['name']}; encrypted files retained",
            host_id=instance["host_id"],
            instance_id=instance["id"],
            detail={
                "compute_generation": int(allocation["compute_generation"] or 1),
                "gpu_uuids": sorted(released_gpu_uuids),
                "storage_bytes": int(instance["storage_bytes"]),
                "mining_recovered": mining_recovered,
            },
        )

    def _after_start(
        self,
        connection: sqlite3.Connection,
        command: sqlite3.Row,
        success: bool,
        result: dict[str, Any],
        error: str | None,
        now: float,
    ) -> None:
        instance = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (command["instance_id"],)
        ).fetchone()
        if instance is None:
            return
        if instance["status"] != "STARTING":
            return
        if not success:
            connection.execute(
                "UPDATE instances SET status = 'STOPPED', status_reason = ?, error = ?, updated_at = ? WHERE id = ?",
                (
                    "start_failed",
                    error or "start failed",
                    now,
                    instance["id"],
                ),
            )
            add_event(
                connection,
                "instance_start_failed",
                f"Start failed: {error or 'unknown error'}",
                severity="error",
                instance_id=instance["id"],
            )
            return
        started_at = float(result.get("started_at") or now)
        connection.execute(
            """
            UPDATE instances SET status = 'READY', status_reason = 'running',
                ready_at = ?, stopped_at = NULL,
                ssh_host_key_fingerprint =
                    COALESCE(?, ssh_host_key_fingerprint),
                updated_at = ?, error = NULL
            WHERE id = ?
            """,
            (
                started_at,
                result.get("ssh_host_key_fingerprint"),
                now,
                instance["id"],
            ),
        )
        updated = connection.execute(
            "SELECT * FROM instances WHERE id = ?", (instance["id"],)
        ).fetchone()
        self._ensure_open_usage_interval(
            connection, updated, started_at=started_at
        )

    def _ensure_open_usage_interval(
        self,
        connection: sqlite3.Connection,
        instance: sqlite3.Row,
        *,
        started_at: float | None = None,
    ) -> None:
        existing = connection.execute(
            "SELECT id FROM usage_intervals WHERE instance_id = ? AND stopped_at IS NULL",
            (instance["id"],),
        ).fetchone()
        if existing:
            return
        gpus = connection.execute(
            "SELECT model FROM instance_gpus WHERE instance_id = ?",
            (instance["id"],),
        ).fetchall()
        connection.execute(
            """
            INSERT INTO usage_intervals(
                id, instance_id, allocation_id, started_at,
                gpu_count, gpu_models_json, vcpus, memory_mb, disk_gb,
                storage_bytes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"usage-{uuid.uuid4()}",
                instance["id"],
                instance["allocation_id"],
                started_at or utc_now(),
                len(gpus),
                json.dumps([row["model"] for row in gpus]),
                instance["vcpus"],
                instance["memory_mb"],
                instance["disk_gb"],
                instance["storage_bytes"],
            ),
        )

    def _close_usage_intervals(
        self,
        connection: sqlite3.Connection,
        instance_id: str,
        stopped_at: float,
        reason: str,
    ) -> None:
        connection.execute(
            """
            UPDATE usage_intervals SET stopped_at = ?, reason = ?
            WHERE instance_id = ? AND stopped_at IS NULL
            """,
            (stopped_at, reason, instance_id),
        )

    def request_stop(self, instance_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            instance = connection.execute(
                "SELECT * FROM instances WHERE id = ?", (instance_id,)
            ).fetchone()
        finally:
            connection.close()
        if instance is None:
            raise CoreError("unknown instance")
        if instance["stop_mode"] == "storage_only":
            return self._request_storage_only_stop(instance_id)
        return self._request_transition(
            instance_id,
            allowed=("READY",),
            target="STOPPING",
            command_kind="stop_instance",
            command_prefix="stop",
        )

    def request_start(self, instance_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            instance = connection.execute(
                "SELECT * FROM instances WHERE id = ?", (instance_id,)
            ).fetchone()
        finally:
            connection.close()
        if instance is None:
            raise CoreError("unknown instance")
        if instance["stop_mode"] == "storage_only":
            if instance["status"] == "STARTING":
                return self.scheduler.get_instance(instance_id)
            result = self.scheduler.reserve_restart(instance_id)
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    self._revoke_instance_workspace_access(
                        connection, instance_id, utc_now()
                    )
            finally:
                connection.close()
            self.notify_commands()
            return result
        return self._request_transition(
            instance_id,
            allowed=("STOPPED",),
            target="STARTING",
            command_kind="start_instance",
            command_prefix="start",
        )

    def _request_storage_only_stop(
        self, instance_id: str
    ) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    "SELECT * FROM instances WHERE id = ?", (instance_id,)
                ).fetchone()
                if instance is None:
                    raise CoreError("unknown instance")
                if instance["status"] == "STOPPED":
                    return self.scheduler.get_instance_in_connection(
                        connection, instance_id
                    )
                if instance["status"] == "STOPPING":
                    if instance["status_reason"] != "stop_recovery_required":
                        return self.scheduler.get_instance_in_connection(
                            connection, instance_id
                        )
                elif instance["status"] != "READY":
                    raise ConflictError(
                        f"instance is {instance['status']}, expected READY"
                    )
                allocation = connection.execute(
                    "SELECT * FROM allocations WHERE id = ?",
                    (instance["allocation_id"],),
                ).fetchone()
                if allocation is None:
                    raise CoreError("compute allocation is unavailable")
                now = utc_now()
                connection.execute(
                    """
                    UPDATE instances
                    SET status = 'STOPPING', status_reason = 'stop_requested',
                        updated_at = ?, error = NULL
                    WHERE id = ?
                    """,
                    (now, instance_id),
                )
                self._revoke_instance_workspace_access(
                    connection, instance_id, now
                )
                restart_map = {
                    row["gpu_uuid"]: bool(row["previous_desired_mining"])
                    for row in connection.execute(
                        """
                        SELECT gpu_uuid, previous_desired_mining
                        FROM gpu_claims WHERE allocation_id = ?
                        """,
                        (allocation["id"],),
                    ).fetchall()
                }
                failed_count = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM commands
                        WHERE allocation_id = ? AND kind = 'stop_instance'
                          AND state = 'failed'
                        """,
                        (allocation["id"],),
                    ).fetchone()[0]
                )
                self._enqueue(
                    connection,
                    allocation["host_id"],
                    "stop_instance",
                    idempotency_key=(
                        f"storage-stop:{instance_id}:"
                        f"{int(allocation['compute_generation'] or 1)}:"
                        f"{failed_count}"
                    ),
                    allocation_id=allocation["id"],
                    instance_id=instance_id,
                    fence_token=allocation["fence_token"],
                    payload={
                        "instance_id": instance_id,
                        "allocation_id": allocation["id"],
                        "fence_token": allocation["fence_token"],
                        "compute_generation": int(
                            allocation["compute_generation"] or 1
                        ),
                        "container_name": instance["container_name"],
                        "release_compute": True,
                        "restart_mining_by_gpu": restart_map,
                    },
                    now=now,
                )
                return self.scheduler.get_instance_in_connection(
                    connection, instance_id
                )
        finally:
            connection.close()

    def request_terminate(self, instance_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    "SELECT * FROM instances WHERE id = ?", (instance_id,)
                ).fetchone()
                if instance is None:
                    raise CoreError("unknown instance")
                if instance["status"] == "TERMINATED":
                    return self.scheduler.get_instance_in_connection(
                        connection, instance_id
                    )
                allocation = connection.execute(
                    "SELECT * FROM allocations WHERE id = ?",
                    (instance["allocation_id"],),
                ).fetchone()
                if instance["status"] == "FAILED":
                    remaining_claim = connection.execute(
                        """
                        SELECT 1 FROM gpu_claims
                        WHERE allocation_id = ? LIMIT 1
                        """,
                        (allocation["id"],),
                    ).fetchone()
                    if remaining_claim is None:
                        return self.scheduler.get_instance_in_connection(
                            connection, instance_id
                        )
                now = utc_now()
                connection.execute(
                    """
                    UPDATE commands SET state = 'cancelled',
                        completed_at = ?, processed_at = ?,
                        result_json = '{}',
                        error = 'allocation termination requested before claim'
                    WHERE allocation_id = ?
                      AND kind IN ('prepare_gpus', 'provision_instance')
                      AND state = 'pending' AND attempts = 0
                    """,
                    (now, now, allocation["id"]),
                )
                connection.execute(
                    """
                    UPDATE instances SET status = 'TERMINATING',
                        status_reason = 'termination_requested', updated_at = ?
                    WHERE id = ?
                    """,
                    (now, instance_id),
                )
                self._revoke_instance_workspace_access(
                    connection, instance_id, now
                )
                connection.execute(
                    """
                    UPDATE allocations SET status = 'TERMINATING',
                        reservation_expires_at = NULL,
                        provisioning_deadline_at = NULL
                    WHERE id = ?
                    """,
                    (allocation["id"],),
                )
                for gpu in connection.execute(
                    """
                    SELECT g.gpu_uuid, g.state
                    FROM instance_gpus ig
                    JOIN gpus g ON g.gpu_uuid = ig.gpu_uuid
                    JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
                    WHERE ig.instance_id = ?
                      AND c.allocation_id = ?
                    """,
                    (instance_id, allocation["id"]),
                ).fetchall():
                    if gpu["state"] != "CLEANING":
                        transition_gpu(
                            connection,
                            gpu["gpu_uuid"],
                            "CLEANING",
                            reason="instance termination requested",
                            actor="control-plane",
                            instance_id=instance_id,
                            allocation_id=allocation["id"],
                            fence_token=allocation["fence_token"],
                            timestamp=now,
                        )
                if (
                    allocation["status"] == "RELEASED"
                    and instance["stop_mode"] != "storage_only"
                ):
                    self._release_allocation(
                        connection,
                        allocation,
                        instance,
                        final_instance_status="TERMINATED",
                        mining_recovered=True,
                        now=now,
                    )
                else:
                    self._enqueue_terminate(
                        connection,
                        instance,
                        allocation,
                        now,
                    )
                return self.scheduler.get_instance_in_connection(
                    connection, instance_id
                )
        finally:
            connection.close()

    def _request_transition(
        self,
        instance_id: str,
        *,
        allowed: tuple[str, ...],
        target: str,
        command_kind: str,
        command_prefix: str,
    ) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    "SELECT * FROM instances WHERE id = ?", (instance_id,)
                ).fetchone()
                if instance is None:
                    raise CoreError("unknown instance")
                if instance["status"] not in allowed:
                    if instance["status"] in {target, "READY", "STOPPED"}:
                        return self.scheduler.get_instance_in_connection(
                            connection, instance_id
                        )
                    raise ConflictError(
                        f"instance is {instance['status']}, expected {'/'.join(allowed)}"
                    )
                now = utc_now()
                if target == "STARTING":
                    devices = connection.execute(
                        "SELECT g.topology_json FROM gpus g JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid "
                        "WHERE c.allocation_id = ?",(instance["allocation_id"],)).fetchall()
                    if any(not thermal.admitted(json.loads(row["topology_json"] or "{}"),now) for row in devices):
                        raise ConflictError("GPU temporarily unavailable under thermal policy")
                connection.execute(
                    "UPDATE instances SET status = ?, status_reason = ?, updated_at = ? WHERE id = ?",
                    (target, f"{command_prefix}_requested", now, instance_id),
                )
                if command_kind == "stop_instance":
                    self._revoke_instance_workspace_access(
                        connection, instance_id, now
                    )
                allocation = connection.execute(
                    "SELECT * FROM allocations WHERE id = ?",
                    (instance["allocation_id"],),
                ).fetchone()
                self._enqueue(
                    connection,
                    allocation["host_id"],
                    command_kind,
                    idempotency_key=f"{command_prefix}:{instance_id}:{now:.6f}",
                    allocation_id=allocation["id"],
                    instance_id=instance_id,
                    fence_token=allocation["fence_token"],
                    payload={
                        "instance_id": instance_id,
                        "allocation_id": allocation["id"],
                        "fence_token": allocation["fence_token"],
                        "container_name": instance["container_name"],
                    },
                    now=now,
                )
                return self.scheduler.get_instance_in_connection(
                    connection, instance_id
                )
        finally:
            connection.close()

    def _enqueue_terminate(
        self,
        connection: sqlite3.Connection,
        instance: sqlite3.Row,
        allocation: sqlite3.Row,
        now: float,
    ) -> str:
        existing = connection.execute(
            """
            SELECT id FROM commands
            WHERE allocation_id = ?
              AND kind IN ('cleanup_allocation', 'terminate_instance')
              AND state IN ('pending', 'inflight', 'completed')
            ORDER BY created_at LIMIT 1
            """,
            (allocation["id"],),
        ).fetchone()
        if existing:
            return existing["id"]
        failed_count = int(
            connection.execute(
                """
                SELECT COUNT(*) FROM commands
                WHERE allocation_id = ? AND state = 'failed'
                """,
                (allocation["id"],),
            ).fetchone()[0]
        )
        gpu_uuids = [
            row["gpu_uuid"]
            for row in connection.execute(
                "SELECT gpu_uuid FROM instance_gpus WHERE instance_id = ? ORDER BY gpu_uuid",
                (instance["id"],),
            )
        ]
        restart_map = {
            row["gpu_uuid"]: bool(row["previous_desired_mining"])
            for row in connection.execute(
                """
                SELECT gpu_uuid, previous_desired_mining
                FROM gpu_claims WHERE allocation_id = ?
                """,
                (allocation["id"],),
            ).fetchall()
        }
        idempotency_key = (
            f"terminate:{allocation['id']}"
            if failed_count == 0
            else f"terminate:{allocation['id']}:retry:{failed_count}"
        )
        return self._enqueue(
            connection,
            allocation["host_id"],
            "terminate_instance",
            idempotency_key=idempotency_key,
            allocation_id=allocation["id"],
            instance_id=instance["id"],
            fence_token=allocation["fence_token"],
            payload={
                "instance_id": instance["id"],
                "allocation_id": allocation["id"],
                "fence_token": allocation["fence_token"],
                "gpu_uuids": gpu_uuids,
                "container_name": instance["container_name"],
                "restart_mining": bool(restart_map),
                "restart_mining_by_gpu": restart_map,
                "storage_only": instance["stop_mode"] == "storage_only",
                "skip_mining_recovery": not bool(restart_map),
            },
            now=now,
        )

    def request_workspace_access(
        self,
        instance_id: str,
        *,
        tool: str,
        public_key: str,
        ttl_s: int = 3600,
    ) -> dict[str, Any]:
        """Install one deployment-scoped, short-lived SSH key.

        The gateway owns the matching private key. This request cannot create,
        stop, start, or terminate infrastructure.
        """
        if tool not in {
            "terminal",
            "files",
            "jupyter",
            "application",
            "ssh",
        }:
            raise CoreError("unsupported workspace access tool")
        try:
            key = validate_ssh_public_key(public_key)
        except ValueError as error:
            raise CoreError(str(error)) from error
        if not key.startswith("ssh-ed25519 "):
            raise CoreError("workspace access requires an Ed25519 public key")
        maximum_ttl = (
            max(
                3600,
                min(
                    int(
                        self.config.get(
                            "public_ssh_access_ttl_s", 28_800
                        )
                    ),
                    28_800,
                ),
            )
            if tool == "ssh"
            else 3600
        )
        ttl = max(60, min(int(ttl_s), maximum_ttl))
        key_fingerprint = hashlib.sha256(key.encode("utf-8")).hexdigest()
        now = utc_now()
        expires_at = now + ttl
        access_id = f"access-{uuid.uuid4()}"
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    """
                    SELECT i.*, a.id AS allocation_id, a.host_id,
                           a.fence_token, h.network_json AS host_network_json
                    FROM instances i
                    JOIN allocations a ON a.id = i.allocation_id
                    LEFT JOIN hosts h ON h.host_id = a.host_id
                    WHERE i.id = ?
                    """,
                    (instance_id,),
                ).fetchone()
                if instance is None:
                    raise CoreError("unknown instance")
                storage_only_access = bool(
                    instance["status"] == "STOPPED"
                    and instance["stop_mode"] == "storage_only"
                    and instance["storage_state"] == "RETAINED"
                    and tool == "files"
                )
                if instance["status"] != "READY" and not storage_only_access:
                    raise ConflictError(
                        "this workspace tool requires a running instance; only files are available while stopped"
                    )
                active = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM workspace_access_sessions
                        WHERE instance_id = ?
                          AND state IN ('REQUESTED', 'ACTIVE')
                          AND expires_at > ?
                        """,
                        (instance_id, now),
                    ).fetchone()[0]
                )
                maximum = max(
                    1,
                    int(
                        self.config.get(
                            "workspace_access_max_per_instance", 32
                        )
                    ),
                )
                if active >= maximum:
                    raise ConflictError(
                        "workspace access session quota reached for this instance"
                    )
                network = json.loads(instance["host_network_json"] or "{}")
                source_ips: list[str] = []
                for candidate in [
                    *list(
                        self.config.get("workspace_access_source_ips")
                        or []
                    ),
                    network.get("tailscale_ip"),
                ]:
                    if not candidate:
                        continue
                    try:
                        address = ipaddress.ip_address(str(candidate))
                    except ValueError as error:
                        raise CoreError(
                            "workspace access source address is invalid"
                        ) from error
                    if address.is_global:
                        raise CoreError(
                            "workspace access source must be a private address"
                        )
                    text = str(address)
                    if text not in source_ips:
                        source_ips.append(text)
                if not source_ips:
                    raise CoreError(
                        "workspace access source addresses are unavailable"
                    )
                command_id = self._enqueue(
                    connection,
                    instance["host_id"],
                    "install_access_key",
                    idempotency_key=f"access-install:{access_id}",
                    allocation_id=instance["allocation_id"],
                    instance_id=instance_id,
                    fence_token=instance["fence_token"],
                    payload={
                        "access_id": access_id,
                        "instance_id": instance_id,
                        "tool": tool,
                        "public_key": key,
                        "expires_at": expires_at,
                        "source_ips": source_ips,
                        "storage_only_access": storage_only_access,
                    },
                    now=now,
                )
                connection.execute(
                    """
                    INSERT INTO workspace_access_sessions(
                        id, instance_id, host_id, tool, public_key,
                        key_fingerprint, state, command_id, created_at,
                        expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'REQUESTED', ?, ?, ?)
                    """,
                    (
                        access_id,
                        instance_id,
                        instance["host_id"],
                        tool,
                        key,
                        key_fingerprint,
                        command_id,
                        now,
                        expires_at,
                    ),
                )
                add_event(
                    connection,
                    "workspace_access_requested",
                    f"Workspace {tool} access requested",
                    host_id=instance["host_id"],
                    instance_id=instance_id,
                    detail={"access_id": access_id, "tool": tool},
                )
        finally:
            connection.close()
        self.notify_commands()
        return self.workspace_access_status(access_id)

    def workspace_access_status(self, access_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM workspace_access_sessions
                WHERE id = ?
                """,
                (access_id,),
            ).fetchone()
            if row is None:
                raise CoreError("unknown workspace access session")
            endpoint = json.loads(row["endpoint_json"] or "{}")
            return {
                "id": row["id"],
                "instance_id": row["instance_id"],
                "tool": row["tool"],
                "state": row["state"],
                "created_at": utc_iso(row["created_at"]),
                "expires_at": utc_iso(row["expires_at"]),
                "revoked_at": utc_iso(row["revoked_at"]),
                "error": row["error"],
                "endpoint": endpoint if row["state"] == "ACTIVE" else None,
            }
        finally:
            connection.close()

    def revoke_workspace_access(self, access_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        command_id: str | None = None
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT s.*, a.id AS allocation_id, a.fence_token
                    FROM workspace_access_sessions s
                    JOIN instances i ON i.id = s.instance_id
                    JOIN allocations a ON a.id = i.allocation_id
                    WHERE s.id = ?
                    """,
                    (access_id,),
                ).fetchone()
                if row is None:
                    raise CoreError("unknown workspace access session")
                if row["state"] in {"REVOKED", "FAILED"}:
                    return self.workspace_access_status(access_id)
                now = utc_now()
                existing = connection.execute(
                    "SELECT id FROM commands WHERE idempotency_key = ?",
                    (f"access-revoke:{access_id}",),
                ).fetchone()
                if existing is not None:
                    command_id = existing["id"]
                else:
                    command_id = self._enqueue(
                        connection,
                        row["host_id"],
                        "revoke_access_key",
                        idempotency_key=f"access-revoke:{access_id}",
                        allocation_id=row["allocation_id"],
                        instance_id=row["instance_id"],
                        fence_token=row["fence_token"],
                        payload={
                            "access_id": access_id,
                            "instance_id": row["instance_id"],
                        },
                        now=now,
                    )
                connection.execute(
                    """
                    UPDATE workspace_access_sessions
                    SET state = 'REVOKING',
                        revoked_at = COALESCE(revoked_at, ?)
                    WHERE id = ?
                      AND state IN ('REQUESTED', 'ACTIVE', 'REVOKING')
                    """,
                    (now, access_id),
                )
        finally:
            connection.close()
        if command_id:
            self.notify_commands()
        return self.workspace_access_status(access_id)

    @staticmethod
    def _revoke_instance_workspace_access(
        connection: sqlite3.Connection,
        instance_id: str,
        now: float,
    ) -> None:
        connection.execute(
            """
            UPDATE workspace_access_sessions
            SET state = 'REVOKED',
                revoked_at = COALESCE(revoked_at, ?)
            WHERE instance_id = ?
              AND state IN ('REQUESTED', 'ACTIVE', 'REVOKING')
            """,
            (now, instance_id),
        )

    def request_logs(
        self, instance_id: str, tail: int = 200
    ) -> dict[str, Any]:
        tail = max(1, min(int(tail), 2000))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                instance = connection.execute(
                    "SELECT * FROM instances WHERE id = ?", (instance_id,)
                ).fetchone()
                if instance is None:
                    raise CoreError("unknown instance")
                allocation = connection.execute(
                    "SELECT * FROM allocations WHERE id = ?",
                    (instance["allocation_id"],),
                ).fetchone()
                command_id = f"cmd-{uuid.uuid4()}"
                now = utc_now()
                connection.execute(
                    """
                    INSERT INTO commands(
                        id, host_id, kind, allocation_id, instance_id,
                        fence_token, idempotency_key, payload_json,
                        state, available_at, created_at
                    ) VALUES (?, ?, 'instance_logs', ?, ?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (
                        command_id,
                        allocation["host_id"],
                        allocation["id"],
                        instance_id,
                        allocation["fence_token"],
                        f"logs:{instance_id}:{command_id}",
                        json.dumps(
                            {
                                "instance_id": instance_id,
                                "container_name": instance["container_name"],
                                "tail": tail,
                            },
                            sort_keys=True,
                        ),
                        now,
                        now,
                    ),
                )
                return {"command_id": command_id, "instance_id": instance_id}
        finally:
            connection.close()

    def command_status(self, command_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM commands WHERE id = ?", (command_id,)
            ).fetchone()
            if row is None:
                raise CoreError("unknown command")
            return {
                "id": row["id"],
                "state": row["state"],
                "kind": row["kind"],
                "result": json.loads(row["result_json"])
                if row["result_json"]
                else None,
                "error": row["error"],
                "created_at": utc_iso(row["created_at"]),
                "completed_at": utc_iso(row["completed_at"]),
            }
        finally:
            connection.close()

    def request_agent_config(
        self, host_id: str, payload: dict[str, Any]
    ) -> str:
        heartbeat = max(
            1.0, min(float(payload.get("heartbeat_interval_s", 5)), 60.0)
        )
        poll = max(
            0.25, min(float(payload.get("poll_interval_s", 1)), 30.0)
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = connection.execute(
                    "SELECT 1 FROM hosts WHERE host_id = ?", (host_id,)
                ).fetchone()
                if host is None:
                    raise CoreError("unknown host")
                command_id = self._enqueue(
                    connection,
                    host_id,
                    "update_agent_config",
                    idempotency_key=f"agent-config:{host_id}:{uuid.uuid4()}",
                    payload={
                        "heartbeat_interval_s": heartbeat,
                        "poll_interval_s": poll,
                    },
                )
                add_event(
                    connection,
                    "agent_config_requested",
                    f"Requested agent config update for {host_id}",
                    host_id=host_id,
                    detail={
                        "heartbeat_interval_s": heartbeat,
                        "poll_interval_s": poll,
                    },
                )
                return command_id
        finally:
            connection.close()

    def request_agent_update(
        self, host_id: str, payload: dict[str, Any]
    ) -> str:
        version = str(payload.get("version") or "")
        sha256 = str(payload.get("sha256") or "").lower()
        if not version or len(sha256) != 64:
            raise CoreError("version and sha256 are required")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = connection.execute(
                    "SELECT 1 FROM hosts WHERE host_id = ?", (host_id,)
                ).fetchone()
                if host is None:
                    raise CoreError("unknown host")
                command_id = self._enqueue(
                    connection,
                    host_id,
                    "stage_agent_update",
                    idempotency_key=f"agent-update:{host_id}:{version}",
                    payload={"version": version, "sha256": sha256},
                )
                add_event(
                    connection,
                    "agent_update_requested",
                    f"Requested controlled update to {version} for {host_id}",
                    host_id=host_id,
                    detail={"version": version, "sha256": sha256},
                )
                return command_id
        finally:
            connection.close()

    def _reserve_model_cache(
        self, connection: sqlite3.Connection, host_id: str, cache_id: str, now: float
    ) -> dict[str, Any]:
        host = connection.execute("SELECT * FROM hosts WHERE host_id = ?", (host_id,)).fetchone()
        if host is None:
            raise CoreError("unknown host")
        sample = json.loads(host["workspace_filesystem_json"] or "{}")
        cache = json.loads(host["model_cache_json"] or "{}")
        if (
            cache.get("reservation_protocol") != 1
            or sample.get("filesystem_device") is None
            or sample["filesystem_device"] != cache.get("filesystem_device")
            or now - float(sample.get("sample_received_at") or 0) > float(self.config.get("heartbeat_timeout_s", 30))
        ):
            raise CoreError("model cache needs a current shared-filesystem sample from a compatible host")
        if cache_id in pending_model_evictions(connection, host_id):
            raise CoreError("this model is already queued for cache eviction")
        try:
            artifact = approved_cache_manifest(self.config.get("model_cache_manifest_dir", ""), cache_id)
        except ModelCacheError as error:
            raise CoreError(str(error)) from error
        expire_unclaimed_cache_jobs(connection, now, host_id)
        existing = connection.execute(
            """
            SELECT command_id, cache_id, revision, manifest_sha256
            FROM model_cache_storage_reservations
            WHERE host_id = ? AND released_at IS NULL
            """,
            (host_id,),
        ).fetchone()
        if existing:
            if all(existing[field] == artifact[field] for field in ("cache_id", "revision", "manifest_sha256")):
                return {"host_id": host_id, "action": "sync", "command_id": existing["command_id"], "state": "pending"}
            raise CoreError("another model cache reservation is active on this host")
        for entry in cache.get("entries", []):
            if entry.get("cache_id") == cache_id and entry.get("revision") == artifact["revision"] and entry.get("state") == "ready":
                return {"host_id": host_id, "action": "sync", "state": "ready", "cache_id": cache_id}
        budget = self.scheduler.included_storage_budget(connection, host)
        reserved = artifact["reserved_bytes"]
        capacity = budget.get("included_allocatable_bytes", 0)
        workspace_floor = len(budget.get("included_eligible_gpu_uuids", [])) * MIN_WORKSPACE_GIB * GIB
        cache_free = max(0, int(cache.get("budget_bytes") or 0) - int(cache.get("used_bytes") or 0))
        if reserved > capacity - workspace_floor or artifact["artifact_bytes"] > cache_free:
            raise CoreError("insufficient cache capacity after workspace commitments and the filesystem reserve")
        command_id = self._enqueue(
            connection, host_id, "model_cache_reserved_sync",
            idempotency_key=f"model-cache-reservation:{uuid.uuid4()}",
            payload={
                **artifact, "valid_until": now + 3600,
                "filesystem_device": sample["filesystem_device"],
            },
        )
        connection.execute(
            """
            INSERT INTO model_cache_storage_reservations(
                command_id, host_id, cache_id, revision, manifest_sha256,
                artifact_bytes, reserved_bytes, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (command_id, host_id, cache_id, artifact["revision"], artifact["manifest_sha256"],
             artifact["artifact_bytes"], reserved, now, now + 300),
        )
        add_event(connection, "model_cache_storage_reserved", "Shared model storage reserved",
                  host_id=host_id, detail={"cache_id": cache_id, "bytes": reserved, "command_id": command_id})
        return {"host_id": host_id, "action": "sync", "command_id": command_id, "state": "pending"}

    def _schedule_approved_cache(
        self, connection: sqlite3.Connection, host_id: str, cache_ids: list[str], now: float
    ) -> None:
        # Keep at most one writer per host and avoid retrying failed providers on every heartbeat.
        if connection.execute(
            """
            SELECT 1 FROM model_cache_storage_reservations
            WHERE host_id = ? AND (released_at IS NULL OR released_at > ?)
            """,
            (host_id, now - 900),
        ).fetchone() is not None:
            return
        for cache_id in cache_ids:
            try:
                artifact = approved_cache_manifest(self.config.get("model_cache_manifest_dir", ""), cache_id)
            except ModelCacheError:
                continue
            recent = connection.execute(
                """
                SELECT c.state FROM model_cache_storage_reservations r
                JOIN commands c ON c.id = r.command_id
                WHERE r.host_id = ? AND r.cache_id = ? AND r.manifest_sha256 = ?
                ORDER BY r.created_at DESC LIMIT 3
                """,
                (host_id, cache_id, artifact["manifest_sha256"]),
            ).fetchall()
            if len(recent) == 3 and all(row["state"] in {"failed", "cancelled"} for row in recent):
                continue
            try:
                status = self._reserve_model_cache(connection, host_id, cache_id, now)
            except CoreError:
                continue
            if status["state"] == "pending":
                return

    def request_model_cache_action(
        self,
        host_id: str,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if action not in {"sync", "cleanup", "verify"}:
            raise CoreError("unsupported model cache action")
        payload = payload or {}
        raw_ids = payload.get("cache_ids") or []
        if not isinstance(raw_ids, list) or any(
            not isinstance(item, str) for item in raw_ids
        ):
            raise CoreError("cache_ids must be a list of strings")
        cache_ids = sorted(set(raw_ids))
        if len(cache_ids) > 32 or any(
            not re.fullmatch(r"[a-z0-9][a-z0-9._-]{1,63}", item)
            for item in cache_ids
        ):
            raise CoreError("cache_ids contains an invalid identifier")
        if action == "sync" and not cache_ids:
            raise CoreError("model cache sync requires explicit cache_ids")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                host = connection.execute(
                    "SELECT host_id FROM hosts WHERE host_id = ?", (host_id,)
                ).fetchone()
                if host is None:
                    raise CoreError("unknown host")
                if action == "sync":
                    if len(cache_ids) != 1:
                        raise CoreError("choose one approved model for each cache reservation")
                    return self._reserve_model_cache(connection, host_id, cache_ids[0], utc_now())
                if action == "cleanup":
                    references = connection.execute(
                        """
                        SELECT a.model_cache_json FROM allocations a
                        JOIN instances i ON i.allocation_id = a.id
                        WHERE a.host_id = ? AND i.status NOT IN ('FAILED', 'TERMINATED')
                        """,
                        (host_id,),
                    ).fetchall()
                    active_cache_ids = {
                        cache_id for row in references for cache_id in json.loads(row["model_cache_json"] or "[]")
                    }
                    active_cache_ids.update(row["cache_id"] for row in connection.execute(
                        "SELECT cache_id FROM model_cache_storage_reservations WHERE host_id = ? AND released_at IS NULL",
                        (host_id,),
                    ).fetchall())
                    if active_cache_ids.intersection(cache_ids):
                        raise CoreError("at least one requested cache artifact is referenced or being imported")
                command_id = f"cmd-{uuid.uuid4()}"
                kind = f"model_cache_{action}"
                command_payload: dict[str, Any] = {
                    "cache_ids": cache_ids,
                    "requested_at": utc_now(),
                }
                if action == "verify":
                    command_payload["full"] = bool(
                        payload.get("full_checksum") or False
                    )
                enqueued_command_id = self._enqueue(
                    connection,
                    host_id,
                    kind,
                    idempotency_key=f"model-cache:{action}:{host_id}:{command_id}",
                    payload=command_payload,
                )
                add_event(
                    connection,
                    "model_cache_action_requested",
                    f"Requested model cache {action} on {host_id}",
                    host_id=host_id,
                    detail={
                        "command_id": enqueued_command_id,
                        "request_id": command_id,
                        "action": action,
                        "cache_ids": cache_ids,
                    },
                )
                return {
                    "host_id": host_id,
                    "action": action,
                    "command_id": enqueued_command_id,
                    "state": "pending",
                }
        finally:
            connection.close()

    def standard_package_policy(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM standard_package_policy WHERE id = 1"
            ).fetchone()
            if row is None:
                raise CoreError("standard package policy is not configured")
            return {
                "vcpus_per_gpu": int(row["vcpus_per_gpu"]),
                "ram_ratio_to_nominal_vram": float(
                    row["ram_ratio_to_nominal_vram"]
                ),
                "included_storage_gib_per_gpu": int(
                    row["included_storage_gib_per_gpu"]
                ),
                "min_vcpus_per_gpu": int(
                    row["min_vcpus_per_gpu"]
                    if "min_vcpus_per_gpu" in row.keys()
                    else 2
                ),
                "min_memory_gib_per_gpu": int(
                    row["min_memory_gib_per_gpu"]
                    if "min_memory_gib_per_gpu" in row.keys()
                    else 8
                ),
                "max_gpus_per_allocation": int(
                    row["max_gpus_per_allocation"]
                    if "max_gpus_per_allocation" in row.keys()
                    else 64
                ),
                "policy_version": int(row["policy_version"]),
                "updated_at": utc_iso(row["updated_at"]),
            }
        finally:
            connection.close()

    def update_standard_package_policy(
        self, payload: dict[str, Any], *, actor: str
    ) -> dict[str, Any]:
        try:
            vcpus = int(payload.get("vcpus_per_gpu"))
            ram_ratio = round(
                float(payload.get("ram_ratio_to_nominal_vram")), 4
            )
            included_storage = int(
                payload.get("included_storage_gib_per_gpu")
            )
        except (TypeError, ValueError) as error:
            raise CoreError("invalid standard package policy") from error
        if not (1 <= vcpus <= 64):
            raise CoreError("vcpus_per_gpu must be between 1 and 64")
        if not (1.0 <= ram_ratio <= 4.0):
            raise CoreError("ram_ratio_to_nominal_vram must be 1.0 through 4.0")
        if not (0 <= included_storage <= 1024):
            raise CoreError(
                "included_storage_gib_per_gpu must be between 0 and 1024"
            )
        min_vcpus = int(payload.get("min_vcpus_per_gpu", 2))
        min_memory = int(payload.get("min_memory_gib_per_gpu", 8))
        max_gpus = int(payload.get("max_gpus_per_allocation", 64))
        if not (1 <= min_vcpus <= vcpus):
            raise CoreError("min_vcpus_per_gpu must not exceed vcpus_per_gpu")
        if not (1 <= min_memory <= 1024):
            raise CoreError("min_memory_gib_per_gpu is out of range")
        if not (1 <= max_gpus <= 256):
            raise CoreError("max_gpus_per_allocation is out of range")
        now = utc_now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                current = connection.execute(
                    "SELECT * FROM standard_package_policy WHERE id = 1"
                ).fetchone()
                if current is None:
                    raise CoreError("standard package policy is not configured")
                connection.execute(
                    """
                    UPDATE standard_package_policy
                    SET vcpus_per_gpu = ?,
                        ram_ratio_to_nominal_vram = ?,
                        included_storage_gib_per_gpu = ?,
                        min_vcpus_per_gpu = ?,
                        min_memory_gib_per_gpu = ?,
                        max_gpus_per_allocation = ?,
                        policy_version = policy_version + 1,
                        updated_at = ?, updated_by = ?
                    WHERE id = 1
                    """,
                    (
                        vcpus,
                        ram_ratio,
                        included_storage,
                        min_vcpus,
                        min_memory,
                        max_gpus,
                        now,
                        actor,
                    ),
                )
                add_event(
                    connection,
                    "standard_package_policy_updated",
                    "Customer standard GPU package policy updated",
                    detail={
                        "previous": {
                            "vcpus_per_gpu": current["vcpus_per_gpu"],
                            "ram_ratio_to_nominal_vram": current[
                                "ram_ratio_to_nominal_vram"
                            ],
                            "included_storage_gib_per_gpu": current[
                                "included_storage_gib_per_gpu"
                            ],
                            "policy_version": current["policy_version"],
                        },
                        "new": {
                            "vcpus_per_gpu": vcpus,
                            "ram_ratio_to_nominal_vram": ram_ratio,
                            "included_storage_gib_per_gpu": included_storage,
                            "min_vcpus_per_gpu": min_vcpus,
                            "min_memory_gib_per_gpu": min_memory,
                            "max_gpus_per_allocation": max_gpus,
                        },
                    },
                )
                row = connection.execute(
                    "SELECT * FROM standard_package_policy WHERE id = 1"
                ).fetchone()
                return {
                    "vcpus_per_gpu": int(row["vcpus_per_gpu"]),
                    "ram_ratio_to_nominal_vram": float(
                        row["ram_ratio_to_nominal_vram"]
                    ),
                    "included_storage_gib_per_gpu": int(
                        row["included_storage_gib_per_gpu"]
                    ),
                    "min_vcpus_per_gpu": int(row["min_vcpus_per_gpu"]),
                    "min_memory_gib_per_gpu": int(
                        row["min_memory_gib_per_gpu"]
                    ),
                    "max_gpus_per_allocation": int(
                        row["max_gpus_per_allocation"]
                    ),
                    "policy_version": int(row["policy_version"]),
                    "updated_at": utc_iso(row["updated_at"]),
                }
        finally:
            connection.close()

    def _enqueue(
        self,
        connection: sqlite3.Connection,
        host_id: str,
        kind: str,
        *,
        idempotency_key: str,
        payload: dict[str, Any],
        allocation_id: str | None = None,
        instance_id: str | None = None,
        fence_token: str | None = None,
        now: float | None = None,
    ) -> str:
        existing = connection.execute(
            "SELECT id FROM commands WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            return existing["id"]
        command_id = f"cmd-{uuid.uuid4()}"
        timestamp = now or utc_now()
        connection.execute(
            """
            INSERT INTO commands(
                id, host_id, kind, allocation_id, instance_id, fence_token,
                idempotency_key, payload_json, state, available_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                command_id,
                host_id,
                kind,
                allocation_id,
                instance_id,
                fence_token,
                idempotency_key,
                json.dumps(payload, sort_keys=True),
                timestamp,
                timestamp,
            ),
        )
        return command_id

    def _expire_reservations(
        self, connection: sqlite3.Connection, now: float
    ) -> None:
        rows = connection.execute(
            """
            SELECT i.*, a.id AS allocation_id, a.host_id AS allocation_host_id,
                   a.fence_token, a.reservation_expires_at,
                   c.id AS prepare_command_id, c.state AS prepare_state,
                   c.attempts AS prepare_attempts
            FROM instances i
            JOIN allocations a ON a.id = i.allocation_id
            LEFT JOIN commands c
              ON c.idempotency_key = 'prepare:' || a.id
            WHERE i.status = 'PROVISIONING'
              AND a.status = 'RESERVED'
              AND a.reservation_expires_at IS NOT NULL
              AND a.reservation_expires_at <= ?
            """,
            (now,),
        ).fetchall()
        for instance in rows:
            allocation = connection.execute(
                "SELECT * FROM allocations WHERE id = ?",
                (instance["allocation_id"],),
            ).fetchone()
            if allocation is None:
                continue
            command_state = instance["prepare_state"]
            attempts = int(instance["prepare_attempts"] or 0)
            never_claimed = (
                command_state in {None, "pending"} and attempts == 0
            )
            if never_claimed:
                if instance["prepare_command_id"]:
                    connection.execute(
                        """
                        UPDATE commands SET state = 'cancelled',
                            completed_at = ?, processed_at = ?,
                            result_json = '{}',
                            error = 'reservation expired before agent claim'
                        WHERE id = ? AND state = 'pending' AND attempts = 0
                        """,
                        (now, now, instance["prepare_command_id"]),
                    )
                restart_map = {
                    row["gpu_uuid"]: bool(row["previous_desired_mining"])
                    for row in connection.execute(
                        """
                        SELECT gpu_uuid, previous_desired_mining
                        FROM gpu_claims WHERE allocation_id = ?
                        """,
                        (allocation["id"],),
                    ).fetchall()
                }
                self._release_allocation(
                    connection,
                    allocation,
                    instance,
                    final_instance_status="FAILED",
                    mining_recovered=True,
                    mining_result={
                        "mining_started_by_gpu": restart_map
                    },
                    now=now,
                )
                add_event(
                    connection,
                    "reservation_expired",
                    f"Unclaimed reservation {allocation['id']} expired",
                    severity="warning",
                    host_id=allocation["host_id"],
                    instance_id=instance["id"],
                    detail={"gpu_uuids": sorted(restart_map)},
                )
                continue
            if (
                instance["prepare_command_id"]
                and command_state == "pending"
            ):
                connection.execute(
                    """
                    UPDATE commands SET state = 'cancelled',
                        completed_at = ?, processed_at = ?,
                        result_json = '{}',
                        error = 'reservation expired while command was queued'
                    WHERE id = ? AND state = 'pending'
                    """,
                    (now, now, instance["prepare_command_id"]),
                )
            self._handle_failure(
                connection,
                allocation,
                instance,
                "Reservation expired after agent interaction; cleanup required",
                now,
            )
            add_event(
                connection,
                "reservation_expired",
                f"Reservation {allocation['id']} expired; resources remain fenced pending cleanup",
                severity="warning",
                host_id=allocation["host_id"],
                instance_id=instance["id"],
            )

    def _timeout_provisioning(
        self, connection: sqlite3.Connection, now: float
    ) -> None:
        rows = connection.execute(
            """
            SELECT i.*, a.id AS allocation_id
            FROM instances i
            JOIN allocations a ON a.id = i.allocation_id
            WHERE i.status = 'PROVISIONING'
              AND a.status = 'PROVISIONING'
              AND a.provisioning_deadline_at IS NOT NULL
              AND a.provisioning_deadline_at <= ?
            """,
            (now,),
        ).fetchall()
        for instance in rows:
            allocation = connection.execute(
                "SELECT * FROM allocations WHERE id = ?",
                (instance["allocation_id"],),
            ).fetchone()
            queued_provision = connection.execute(
                """
                SELECT id, state, attempts FROM commands
                WHERE idempotency_key = ?
                """,
                (f"provision:{allocation['id']}",),
            ).fetchone()
            if (
                queued_provision is not None
                and queued_provision["state"] == "pending"
                and int(queued_provision["attempts"] or 0) == 0
            ):
                connection.execute(
                    """
                    UPDATE commands SET state = 'cancelled',
                        completed_at = ?, processed_at = ?,
                        result_json = '{}',
                        error = 'provisioning deadline exceeded before claim'
                    WHERE id = ? AND state = 'pending' AND attempts = 0
                    """,
                    (now, now, queued_provision["id"]),
                )
            self._handle_failure(
                connection,
                allocation,
                instance,
                "Provisioning deadline exceeded",
                now,
            )
            add_event(
                connection,
                "provisioning_timed_out",
                f"Provisioning timed out for {instance['id']}",
                severity="warning",
                host_id=allocation["host_id"],
                instance_id=instance["id"],
            )

    def _retry_failed_cleanups(
        self, connection: sqlite3.Connection, now: float
    ) -> None:
        rows = connection.execute(
            """
            SELECT i.*
            FROM instances i
            WHERE i.status IN ('FAILED', 'TERMINATING')
              AND EXISTS (
                  SELECT 1 FROM gpu_claims c
                  WHERE c.allocation_id = i.allocation_id
              )
            """
        ).fetchall()
        for instance in rows:
            allocation = connection.execute(
                "SELECT * FROM allocations WHERE id = ?",
                (instance["allocation_id"],),
            ).fetchone()
            if instance["status"] == "TERMINATING":
                self._enqueue_terminate(
                    connection, instance, allocation, now
                )
            else:
                self._enqueue_cleanup(
                    connection,
                    allocation,
                    instance,
                    now,
                    reason=instance["error"] or "failed allocation cleanup",
                )

    def _cleanup_orphaned_local_claims(
        self, connection: sqlite3.Connection, now: float
    ) -> None:
        grace = max(
            0.0, float(self.config.get("orphan_claim_grace_s", 300))
        )
        rows = connection.execute(
            """
            SELECT * FROM agent_local_claims
            WHERE first_seen_at <= ?
            ORDER BY host_id, allocation_id
            """,
            (now - grace,),
        ).fetchall()
        grouped: dict[tuple[str, str], list[sqlite3.Row]] = {}
        for row in rows:
            grouped.setdefault(
                (row["host_id"], row["allocation_id"]), []
            ).append(row)
        for (host_id, allocation_id), claim_rows in grouped.items():
            allocation = connection.execute(
                "SELECT status, host_id FROM allocations WHERE id = ?",
                (allocation_id,),
            ).fetchone()
            if allocation is not None and allocation["status"] in {
                "RESERVED",
                "PREPARING",
                "PROVISIONING",
                "ACTIVE",
                "TERMINATING",
            }:
                continue
            gpu_uuids = sorted(
                {row["gpu_uuid"] for row in claim_rows}
            )
            instance_id = next(
                (
                    row["instance_id"]
                    for row in claim_rows
                    if row["instance_id"]
                ),
                None,
            )
            failed_count = int(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM commands
                    WHERE allocation_id = ? AND state = 'failed'
                    """,
                    (allocation_id,),
                ).fetchone()[0]
            )
            existing = connection.execute(
                """
                SELECT id FROM commands
                WHERE allocation_id = ?
                  AND kind IN ('cleanup_allocation', 'terminate_instance')
                  AND state IN ('pending', 'inflight', 'completed')
                LIMIT 1
                """,
                (allocation_id,),
            ).fetchone()
            if existing:
                continue
            key = (
                f"orphan-cleanup:{allocation_id}"
                if failed_count == 0
                else f"orphan-cleanup:{allocation_id}:retry:{failed_count}"
            )
            self._enqueue(
                connection,
                host_id,
                "cleanup_allocation",
                idempotency_key=key,
                allocation_id=allocation_id,
                instance_id=instance_id,
                payload={
                    "allocation_id": allocation_id,
                    "instance_id": instance_id,
                    "gpu_uuids": gpu_uuids,
                    "restart_mining": True,
                    "reason": "orphaned local workload claim",
                },
                now=now,
            )
            add_event(
                connection,
                "orphan_cleanup_enqueued",
                f"Cleanup requested for orphaned local allocation {allocation_id}",
                severity="warning",
                host_id=host_id,
                instance_id=instance_id,
                detail={"gpu_uuids": gpu_uuids},
            )

    def maintenance_tick(self) -> None:
        now = utc_now()
        timeout = float(self.config.get("heartbeat_timeout_s", 30))
        command_timeout = float(self.config.get("command_timeout_s", 45))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                offline_hosts = connection.execute(
                    """
                    SELECT host_id FROM hosts
                    WHERE status = 'ONLINE' AND last_seen < ?
                    """,
                    (now - timeout,),
                ).fetchall()
                for host in offline_hosts:
                    host_id = host["host_id"]
                    connection.execute(
                        "UPDATE hosts SET status = 'OFFLINE', updated_at = ? WHERE host_id = ?",
                        (now, host_id),
                    )
                    add_event(
                        connection,
                        "host_offline",
                        f"Host {host_id} missed heartbeat timeout",
                        severity="error",
                        host_id=host_id,
                    )
                    for gpu in connection.execute(
                        "SELECT gpu_uuid, state FROM gpus WHERE host_id = ?",
                        (host_id,),
                    ).fetchall():
                        claim = connection.execute(
                            "SELECT 1 FROM gpu_claims WHERE gpu_uuid = ?",
                            (gpu["gpu_uuid"],),
                        ).fetchone()
                        if claim is None and gpu["state"] in {"AVAILABLE", "MINING"}:
                            transition_gpu(
                                connection,
                                gpu["gpu_uuid"],
                                "OFFLINE",
                                reason="host heartbeat timeout",
                                actor="control-plane",
                                timestamp=now,
                            )

                connection.execute(
                    """
                    UPDATE commands SET state = 'pending', claimed_at = NULL,
                        available_at = ?
                    WHERE state = 'inflight' AND claimed_at < ?
                      AND kind <> 'model_cache_reserved_sync'
                    """,
                    (now, now - command_timeout),
                )

                expire_unclaimed_cache_jobs(connection, now)
                self._expire_reservations(connection, now)
                self._timeout_provisioning(connection, now)
                self._retry_failed_cleanups(connection, now)
                self._cleanup_orphaned_local_claims(connection, now)
        finally:
            connection.close()

    def overview(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            hosts = [
                {
                    "host_id": row["host_id"],
                    "name": row["name"],
                    "hostname": row["hostname"],
                    "location": row["location"],
                    "status": row["status"],
                    "scheduling_enabled": bool(row["scheduling_enabled"]),
                    "operator_state": row["operator_state"],
                    "operator_state_reason": row["operator_state_reason"],
                    "operator_state_changed_at": utc_iso(
                        row["operator_state_changed_at"]
                    ),
                    "operator_state_changed_by": row[
                        "operator_state_changed_by"
                    ],
                    "agent_version": row["agent_version"],
                    "last_seen": utc_iso(row["last_seen"]),
                    "cpu_model": row["cpu_model"],
                    "cpu_threads": row["cpu_threads"],
                    "memory_total_mb": row["memory_total_mb"],
                    "memory_available_mb": row["memory_available_mb"],
                    "cpu_load_1m": row["cpu_load_1m"],
                    "disk_free_gb": row["disk_free_gb"],
                    "usable_vcpus": row["usable_vcpus"],
                    "usable_memory_mb": row["usable_memory_mb"],
                    "usable_disk_gb": row["usable_disk_gb"],
                    "network": json.loads(row["network_json"] or "{}"),
                    "topology": json.loads(row["topology_json"] or "{}"),
                    "model_cache": json.loads(
                        row["model_cache_json"] or "{}"
                    ),
                    "storage": {
                        "unit": "bytes",
                        **self.scheduler.included_storage_budget(connection, row),
                        "physical_total_bytes": row["storage_total_bytes"],
                        "physical_available_bytes": row["storage_available_bytes"],
                        "root_used_bytes": row["storage_root_used_bytes"],
                        "docker_filesystem_used_bytes": row["storage_docker_used_bytes"],
                        "docker_images_bytes": row["storage_docker_images_bytes"],
                        "docker_containers_bytes": row["storage_docker_containers_bytes"],
                        "docker_volumes_bytes": row["storage_docker_volumes_bytes"],
                        "docker_build_cache_bytes": row["storage_docker_build_cache_bytes"],
                        "docker_backing_physical_bytes": row["storage_docker_backing_bytes"],
                        "infrastructure_used_bytes": row["storage_infrastructure_used_bytes"],
                        "customer_reserved_bytes": row["storage_customer_reserved_bytes"],
                        "customer_actual_bytes": row["storage_customer_actual_bytes"],
                        "customer_materialized_bytes": row[
                            "storage_customer_materialized_bytes"
                        ],
                        "unmaterialized_reserved_bytes": row[
                            "storage_unmaterialized_reserved_bytes"
                        ],
                        "unused_reserved_bytes": row["storage_unused_reserved_bytes"],
                        "remaining_uncommitted_bytes": row["storage_uncommitted_bytes"],
                        "updated_at": utc_iso(row["storage_updated_at"]),
                    },
                }
                for row in connection.execute(
                    "SELECT * FROM hosts ORDER BY host_id"
                ).fetchall()
            ]
            observed_at = utc_now()
            gpus = [
                {
                    "uuid": row["gpu_uuid"],
                    "host_id": row["host_id"],
                    "host_name": row["host_name"],
                    "alias": row["alias"],
                    "pci_bus_id": row["pci_bus_id"],
                    "model": row["model"],
                    "driver_version": row["driver_version"],
                    "vram_mb": row["vram_mb"],
                    "vram_used_mb": row["vram_used_mb"],
                    "gpu_utilization_percent": row["gpu_utilization_percent"],
                    "gpu_utilization_reported_percent": row[
                        "gpu_utilization_reported_percent"
                    ],
                    "gpu_utilization_quality": row[
                        "gpu_utilization_quality"
                    ],
                    "gpu_utilization_reason": row[
                        "gpu_utilization_reason"
                    ],
                    "gpu_memory_utilization_percent": row[
                        "gpu_memory_utilization_percent"
                    ],
                    "gpu_performance_state": row[
                        "gpu_performance_state"
                    ],
                    "gpu_sm_clock_mhz": row["gpu_sm_clock_mhz"],
                    "gpu_memory_clock_mhz": row[
                        "gpu_memory_clock_mhz"
                    ],
                    "gpu_compute_process_count": row[
                        "gpu_compute_process_count"
                    ],
                    "telemetry_collected_at": utc_iso(
                        row["telemetry_collected_at"]
                    ),
                    "last_seen": utc_iso(row["last_seen"]),
                    "state": row["state"],
                    "commercial_qualified": bool(row["commercial_qualified"]) and thermal.admitted(topology,observed_at),
                    "thermal": thermal.projection(
                        topology["thermal"], observed_at, host_id=row["host_id"],
                        uuid=row["gpu_uuid"], model=row["model"],
                    ) if "thermal" in topology else None,
                    "qualification_reason": row["qualification_reason"],
                    "operator_quarantine": bool(row["operator_quarantine"]),
                    "operator_quarantine_reason": row[
                        "operator_quarantine_reason"
                    ],
                    "operator_quarantine_changed_at": utc_iso(
                        row["operator_quarantine_changed_at"]
                    ),
                    "operator_quarantine_changed_by": row[
                        "operator_quarantine_changed_by"
                    ],
                    "sanitization_status": row["sanitization_status"],
                    "sanitization_evidence": row["sanitization_evidence"],
                    "health_status": row["health_status"],
                    "health_detail": row["health_detail"],
                    "hashrate_hs": row["hashrate_hs"],
                    "temperature_c": row["temperature_c"],
                    "power_draw_w": row["power_draw_w"],
                    "power_limit_w": row["power_limit_w"],
                    "pcie": {
                        "gen_current": row["pcie_gen_current"],
                        "gen_max": row["pcie_gen_max"],
                        "width_current": row["pcie_width_current"],
                        "width_max": row["pcie_width_max"],
                    },
                    "topology": thermal.topology_only(topology),
                    "accepted_shares": row["accepted_shares"],
                    "rejected_shares": row["rejected_shares"],
                    "instance_id": row["instance_id"],
                    "orphaned_local_claim": bool(
                        row["orphaned_local_claim"]
                    ),
                }
                for row in connection.execute(
                    """
                    SELECT g.*, c.instance_id, h.name AS host_name,
                           EXISTS (
                               SELECT 1 FROM agent_local_claims local
                               WHERE local.host_id = g.host_id
                                 AND local.gpu_uuid = g.gpu_uuid
                                 AND NOT EXISTS (
                                     SELECT 1 FROM gpu_claims known
                                     WHERE known.gpu_uuid = local.gpu_uuid
                                       AND known.allocation_id =
                                           local.allocation_id
                                 )
                           ) AS orphaned_local_claim
                    FROM gpus g
                    JOIN hosts h ON h.host_id = g.host_id
                    LEFT JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
                    ORDER BY g.host_id, g.gpu_uuid
                    """
                ).fetchall()
                for topology in [json.loads(row["topology_json"] or "{}")]
            ]
            instances = [
                self.scheduler.get_instance_in_connection(connection, row["id"])
                for row in connection.execute(
                    "SELECT id FROM instances ORDER BY created_at DESC LIMIT 200"
                ).fetchall()
            ]
            events = [
                {
                    "id": row["id"],
                    "created_at": utc_iso(row["created_at"]),
                    "severity": row["severity"],
                    "kind": row["kind"],
                    "host_id": row["host_id"],
                    "gpu_uuid": row["gpu_uuid"],
                    "instance_id": row["instance_id"],
                    "message": row["message"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                }
                for row in connection.execute(
                    "SELECT * FROM system_events ORDER BY id DESC LIMIT 200"
                ).fetchall()
            ]
            groups_rows = connection.execute(
                """
                SELECT g.host_id, h.name AS host_name, g.model,
                       COUNT(*) AS available_count,
                       SUM(g.vram_mb) AS aggregate_vram_mb
                FROM gpus g
                JOIN hosts h ON h.host_id = g.host_id
                LEFT JOIN gpu_claims c ON c.gpu_uuid = g.gpu_uuid
                WHERE h.status = 'ONLINE'
                  AND g.commercial_qualified = 1
                  AND g.health_status IN ('ok', 'warning', 'unknown')
                  AND g.state IN ('MINING', 'AVAILABLE')
                  AND c.gpu_uuid IS NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM agent_local_claims local
                      WHERE local.host_id = g.host_id
                        AND local.gpu_uuid = g.gpu_uuid
                        AND NOT EXISTS (
                            SELECT 1 FROM gpu_claims known
                            WHERE known.gpu_uuid = local.gpu_uuid
                              AND known.allocation_id = local.allocation_id
                        )
                  )
                GROUP BY g.host_id, h.name, g.model
                ORDER BY g.host_id, g.model
                """
            ).fetchall()
            available_groups = [
                {
                    "host_id": row["host_id"],
                    "host_name": row["host_name"],
                    "model": row["model"],
                    # PostgreSQL returns NUMERIC for SUM(BIGINT), while SQLite
                    # returns an integer. The API contract is an integer MiB.
                    "count": int(row["available_count"] or 0),
                    "aggregate_vram_mb": int(row["aggregate_vram_mb"] or 0),
                    "vram_note": "Aggregate VRAM is physically distributed across GPUs",
                    "topology": {
                        "gpu_uuids": [
                            gpu["uuid"]
                            for gpu in gpus
                            if gpu["host_id"] == row["host_id"]
                            and gpu["model"] == row["model"]
                            and gpu["state"] in {"MINING", "AVAILABLE"}
                            and gpu["commercial_qualified"]
                            and gpu["instance_id"] is None
                            and not gpu["orphaned_local_claim"]
                        ],
                        "pcie_parents": sorted(
                            {
                                str(gpu["topology"].get("pcie_parent"))
                                for gpu in gpus
                                if gpu["host_id"] == row["host_id"]
                                and gpu["model"] == row["model"]
                                and gpu["topology"].get("pcie_parent")
                            }
                        ),
                        "iommu_groups": sorted(
                            {
                                str(gpu["topology"].get("iommu_group"))
                                for gpu in gpus
                                if gpu["host_id"] == row["host_id"]
                                and gpu["model"] == row["model"]
                                and gpu["topology"].get("iommu_group") is not None
                            }
                        ),
                        "physical_slot_groups": sorted(
                            {
                                str(gpu["topology"].get("physical_slot_group"))
                                for gpu in gpus
                                if gpu["host_id"] == row["host_id"]
                                and gpu["model"] == row["model"]
                                and gpu["topology"].get("physical_slot_group")
                            }
                        ),
                        "sharing_note": "Shared PCIe/IOMMU topology is informational for native Docker",
                    },
                }
                for row in groups_rows
            ]
            summary = {
                "hosts_total": len(hosts),
                "hosts_online": sum(host["status"] == "ONLINE" for host in hosts),
                "gpus_total": len(gpus),
                "gpus_available": sum(
                    gpu["state"] in {"MINING", "AVAILABLE"}
                    and gpu["commercial_qualified"]
                    and not gpu["orphaned_local_claim"]
                    for gpu in gpus
                ),
                "gpus_mining": sum(gpu["state"] == "MINING" for gpu in gpus),
                "gpus_rented": sum(gpu["state"] == "RENTED" for gpu in gpus),
                "instances_active": sum(
                    instance["status"]
                    in {"PROVISIONING", "READY", "STOPPING", "STARTING", "TERMINATING", "INTERRUPTED"}
                    for instance in instances
                ),
                "stopped_workspaces": sum(
                    instance["status"] == "STOPPED"
                    and instance.get("storage_state") == "RETAINED"
                    for instance in instances
                ),
                "reserved_customer_storage_bytes": sum(
                    int((host.get("storage") or {}).get("customer_reserved_bytes") or 0)
                    for host in hosts
                ),
                "model_cache_used_bytes": sum(
                    int((host.get("model_cache") or {}).get("used_bytes") or 0)
                    for host in hosts
                ),
                "remaining_allocatable_storage_bytes": sum(
                    int((host.get("storage") or {}).get("remaining_uncommitted_bytes") or 0)
                    for host in hosts
                ),
                "total_hashrate_hs": sum(
                    float(gpu["hashrate_hs"] or 0) for gpu in gpus
                ),
                "total_power_w": sum(
                    float(gpu["power_draw_w"] or 0) for gpu in gpus
                ),
            }
            return {
                "summary": summary,
                "hosts": hosts,
                "gpus": gpus,
                "available_groups": available_groups,
                "instances": instances,
                "events": events,
                "generated_at": utc_iso(utc_now()),
            }
        finally:
            connection.close()

    def list_gpu_events(self, limit: int = 200) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            return [
                {
                    "id": row["id"],
                    "gpu_uuid": row["gpu_uuid"],
                    "from_state": row["from_state"],
                    "to_state": row["to_state"],
                    "reason": row["reason"],
                    "actor": row["actor"],
                    "instance_id": row["instance_id"],
                    "allocation_id": row["allocation_id"],
                    "created_at": utc_iso(row["created_at"]),
                }
                for row in connection.execute(
                    "SELECT * FROM gpu_state_events ORDER BY id DESC LIMIT ?",
                    (max(1, min(limit, 1000)),),
                ).fetchall()
            ]
        finally:
            connection.close()

    def start_monitor(self) -> None:
        if self._monitor_thread and self._monitor_thread.is_alive():
            return
        self._stop_event.clear()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            name="coresome-maintenance",
            daemon=True,
        )
        self._monitor_thread.start()

    def stop_monitor(self) -> None:
        self._stop_event.set()

    def _monitor_loop(self) -> None:
        while not self._stop_event.wait(5):
            try:
                self.maintenance_tick()
            except Exception:
                # Keep the monitor alive; the next command/API call will surface state.
                time.sleep(1)

