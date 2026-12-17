from __future__ import annotations

import calendar
import json
import math
import sqlite3
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from coresome.database import Database

from .infra import InfraClient, InfraError
from .security import (
    ValidationError,
    hash_password,
    new_token,
    normalize_email,
    privacy_hash,
    ssh_fingerprint,
    token_hash,
    validate_display_name,
    validate_password,
    validate_ssh_key_name,
    verify_password,
)


ACTIVE_INSTANCE_STATUSES = {
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
}

MODEL_BENCHMARKS = {
    "NVIDIA GeForce RTX 4080": {
        "cuda_memory_copy_gbps": "610–635",
        "host_to_device_up_to_gbps": "7.8",
        "note": "Measured on Rig 1 with the validated CUDA probe.",
    },
    "NVIDIA GeForce RTX 4080 SUPER": {
        "cuda_memory_copy_gbps": "610–635",
        "host_to_device_up_to_gbps": "7.8",
        "note": "Measured on Rig 1 with the validated CUDA probe.",
    },
    "NVIDIA GeForce RTX 4090": {
        "cuda_memory_copy_gbps": "927–928",
        "host_to_device_up_to_gbps": "15.4",
        "nccl_all_reduce_4gpu_gbps": "2.92",
        "note": "Four-GPU PyTorch/NCCL and single-GPU CUDA qualification passed.",
    },
    "NVIDIA GeForce RTX 5080": {
        "cuda_memory_copy_gbps": "821–823",
        "host_to_device_up_to_gbps": "10.7",
        "nccl_all_reduce_2gpu_gbps": "3.85",
        "note": "Two-GPU shared-PCIe PyTorch/NCCL and single-GPU CUDA qualification passed.",
    },
}


class ServiceError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code


class CommercialService:
    def __init__(
        self,
        config: dict[str, Any],
        *,
        infra: InfraClient | None = None,
    ) -> None:
        self.config = config
        self.database = Database(
            config["database"], config["migrations_dir"]
        )
        self.database.migrate()
        self.infra = infra or InfraClient(config["infra"])
        self._dummy_password_hash = hash_password(new_token())
        self._background_lock = threading.Lock()

    @staticmethod
    def _now() -> float:
        return time.time()

    def _connection(self) -> sqlite3.Connection:
        return self.database.connect()

    def _audit(
        self,
        connection: sqlite3.Connection,
        action: str,
        *,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        ip_hash: str = "",
        user_agent: str = "",
        detail: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                actor_user_id, actor_role, action, target_type, target_id,
                outcome, ip_hash, user_agent, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_user_id,
                actor_role,
                action,
                target_type,
                target_id,
                outcome,
                ip_hash,
                user_agent[:240],
                json.dumps(detail or {}, sort_keys=True),
                now or self._now(),
            ),
        )

    @staticmethod
    def _user_public(row: sqlite3.Row, credit: float = 0.0) -> dict[str, Any]:
        status = row["status"]
        return {
            "id": row["id"],
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "status": status,
            "email_verified": bool(row["email_verified"]),
            "can_deploy": (
                row["role"] == "admin"
                or (status == "APPROVED" and bool(row["email_verified"]))
            ),
            "credit_balance_usd": round(float(credit), 6),
            "created_at": row["created_at"],
            "approved_at": row["approved_at"],
            "last_login_at": row["last_login_at"],
        }

    def _auth_context(
        self, connection: sqlite3.Connection, row: sqlite3.Row
    ) -> dict[str, Any]:
        credit = connection.execute(
            "SELECT balance_usd FROM credit_accounts WHERE user_id = ?",
            (row["id"],),
        ).fetchone()
        return {
            "session_hash": row["token_hash"],
            "csrf_hash": row["csrf_hash"],
            "user": self._user_public(
                row, float(credit["balance_usd"]) if credit else 0.0
            ),
        }

    def register(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        if self.config.get("registration_mode") != "invite":
            raise ServiceError(
                403,
                "REGISTRATION_DISABLED",
                "Registration is disabled; an internal invitation is required",
            )
        try:
            email = normalize_email(payload.get("email"))
            display_name = validate_display_name(payload.get("display_name"))
            password = validate_password(payload.get("password"))
            invite_code = str(payload.get("invite_code") or "").strip()
        except ValidationError as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        if len(invite_code) < 20:
            raise ServiceError(
                403, "INVITE_REQUIRED", "A valid internal invitation is required"
            )
        now = self._now()
        user_id = f"usr-{uuid.uuid4()}"
        password_hash = hash_password(password)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                invite = connection.execute(
                    "SELECT * FROM invitations WHERE code_hash = ?",
                    (token_hash(invite_code),),
                ).fetchone()
                if (
                    invite is None
                    or invite["used_at"] is not None
                    or invite["expires_at"] <= now
                    or (
                        invite["email"] is not None
                        and str(invite["email"]).lower() != email
                    )
                ):
                    self._audit(
                        connection,
                        "account.register",
                        target_type="invite",
                        outcome="rejected",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"reason": "invalid_invite"},
                        now=now,
                    )
                    raise ServiceError(
                        403,
                        "INVITE_REQUIRED",
                        "A valid internal invitation is required",
                    )
                existing = connection.execute(
                    "SELECT id FROM users WHERE email = ?", (email,)
                ).fetchone()
                if existing is None:
                    connection.execute(
                        """
                        INSERT INTO users(
                            id, email, display_name, password_hash, role, status,
                            email_verified, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'customer', 'PENDING', 0, ?, ?)
                        """,
                        (
                            user_id,
                            email,
                            display_name,
                            password_hash,
                            now,
                            now,
                        ),
                    )
                    connection.execute(
                        "INSERT INTO credit_accounts(user_id, balance_usd, updated_at) VALUES (?, 0, ?)",
                        (user_id, now),
                    )
                    verification = new_token()
                    connection.execute(
                        """
                        INSERT INTO account_tokens(
                            token_hash, user_id, purpose, created_at, expires_at
                        ) VALUES (?, ?, 'verify_email', ?, ?)
                        """,
                        (token_hash(verification), user_id, now, now + 86_400),
                    )
                    connection.execute(
                        "UPDATE invitations SET used_by = ?, used_at = ? WHERE code_hash = ?",
                        (user_id, now, token_hash(invite_code)),
                    )
                    self._audit(
                        connection,
                        "account.register",
                        actor_user_id=user_id,
                        actor_role="customer",
                        target_type="account",
                        target_id=user_id,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"status": "PENDING"},
                        now=now,
                    )
        finally:
            connection.close()
        # Avoid account enumeration. Verification delivery is intentionally
        # provider-neutral and is completed by the operator approval flow.
        return {
            "accepted": True,
            "message": (
                "Registration received. An administrator must approve this "
                "internal test account before infrastructure access is enabled."
            ),
        }

    def _login_rate_check(
        self, connection: sqlite3.Connection, email: str, now: float
    ) -> str:
        key = "login:" + token_hash(email)
        row = connection.execute(
            "SELECT * FROM auth_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        if row and row["blocked_until"] and row["blocked_until"] > now:
            raise ServiceError(
                429,
                "RATE_LIMITED",
                "Too many login attempts. Try again after the lockout period.",
            )
        window = float(self.config.get("login_window_s", 900))
        if row is None or row["window_started_at"] + window <= now:
            connection.execute(
                """
                INSERT INTO auth_rate_limits(
                    key, attempts, window_started_at, blocked_until
                ) VALUES (?, 0, ?, NULL)
                ON CONFLICT(key) DO UPDATE SET
                    attempts = 0,
                    window_started_at = excluded.window_started_at,
                    blocked_until = NULL
                """,
                (key, now),
            )
        return key

    def _login_failed(
        self, connection: sqlite3.Connection, key: str, now: float
    ) -> None:
        row = connection.execute(
            "SELECT attempts FROM auth_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        attempts = int(row["attempts"] if row else 0) + 1
        maximum = int(self.config.get("login_max_attempts", 5))
        blocked_until = (
            now + float(self.config.get("login_lockout_s", 900))
            if attempts >= maximum
            else None
        )
        connection.execute(
            """
            UPDATE auth_rate_limits
            SET attempts = ?, blocked_until = ?
            WHERE key = ?
            """,
            (attempts, blocked_until, key),
        )

    def login(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        try:
            email = normalize_email(payload.get("email"))
        except ValidationError:
            email = str(payload.get("email") or "").strip().lower()[:254]
        password = str(payload.get("password") or "")[:256]
        now = self._now()
        connection = self._connection()
        invalid = False
        result: dict[str, Any] | None = None
        try:
            with self.database.transaction(connection):
                rate_key = self._login_rate_check(connection, email, now)
                user = connection.execute(
                    "SELECT * FROM users WHERE email = ?", (email,)
                ).fetchone()
                stored = (
                    user["password_hash"]
                    if user is not None
                    else self._dummy_password_hash
                )
                valid = verify_password(password, stored)
                if user is None or not valid:
                    self._login_failed(connection, rate_key, now)
                    if user is not None:
                        connection.execute(
                            """
                            UPDATE users
                            SET failed_login_count = failed_login_count + 1,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (now, user["id"]),
                        )
                    self._audit(
                        connection,
                        "auth.login",
                        actor_user_id=user["id"] if user is not None else None,
                        actor_role=user["role"] if user is not None else None,
                        target_type="account",
                        target_id=user["id"] if user is not None else None,
                        outcome="failed",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"email_hash": token_hash(email)},
                        now=now,
                    )
                    invalid = True
                if not invalid:
                    connection.execute(
                        "DELETE FROM auth_rate_limits WHERE key = ?", (rate_key,)
                    )
                    session_token = new_token(32)
                    csrf_token = new_token(24)
                    ttl = int(self.config.get("session_ttl_s", 28_800))
                    connection.execute(
                        """
                        INSERT INTO sessions(
                            token_hash, user_id, csrf_hash, created_at,
                            last_seen_at, expires_at, ip_hash, user_agent
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            token_hash(session_token),
                            user["id"],
                            token_hash(csrf_token),
                            now,
                            now,
                            now + ttl,
                            ip_hash,
                            user_agent[:240],
                        ),
                    )
                    connection.execute(
                        """
                        UPDATE users
                        SET failed_login_count = 0, login_locked_until = NULL,
                            last_login_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (now, now, user["id"]),
                    )
                    self._audit(
                        connection,
                        "auth.login",
                        actor_user_id=user["id"],
                        actor_role=user["role"],
                        target_type="account",
                        target_id=user["id"],
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        now=now,
                    )
                    credit = connection.execute(
                        "SELECT balance_usd FROM credit_accounts WHERE user_id = ?",
                        (user["id"],),
                    ).fetchone()
                    result = {
                        "session_token": session_token,
                        "csrf_token": csrf_token,
                        "expires_at": now + ttl,
                        "user": self._user_public(
                            user,
                            float(credit["balance_usd"]) if credit else 0.0,
                        ),
                    }
        finally:
            connection.close()
        if invalid or result is None:
            raise ServiceError(
                401, "INVALID_CREDENTIALS", "Email or password is incorrect"
            )
        return result

    def authenticate(self, session_token: str | None) -> dict[str, Any] | None:
        if not session_token or len(session_token) > 256:
            return None
        now = self._now()
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT s.token_hash, s.csrf_hash, s.created_at, s.last_seen_at,
                       s.expires_at, s.revoked_at, u.*
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash(session_token),),
            ).fetchone()
            if row is None or row["revoked_at"] is not None or row["expires_at"] <= now:
                return None
            idle = float(self.config.get("session_idle_s", 7_200))
            if row["last_seen_at"] + idle <= now:
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE token_hash = ?",
                    (now, row["token_hash"]),
                )
                return None
            if now - row["last_seen_at"] >= 60:
                connection.execute(
                    "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                    (now, row["token_hash"]),
                )
            return self._auth_context(connection, row)
        finally:
            connection.close()

    def logout(
        self,
        auth: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> None:
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE token_hash = ?",
                    (self._now(), auth["session_hash"]),
                )
                self._audit(
                    connection,
                    "auth.logout",
                    actor_user_id=auth["user"]["id"],
                    actor_role=auth["user"]["role"],
                    target_type="account",
                    target_id=auth["user"]["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                )
        finally:
            connection.close()

    def forgot_password(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        try:
            email = normalize_email(payload.get("email"))
        except ValidationError:
            return {
                "accepted": True,
                "message": "If the account exists, a reset request was recorded.",
            }
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                user = connection.execute(
                    "SELECT id, role FROM users WHERE email = ?", (email,)
                ).fetchone()
                if user is not None:
                    token = new_token()
                    connection.execute(
                        """
                        INSERT INTO account_tokens(
                            token_hash, user_id, purpose, created_at, expires_at
                        ) VALUES (?, ?, 'reset_password', ?, ?)
                        """,
                        (
                            token_hash(token),
                            user["id"],
                            now,
                            now + 3600,
                        ),
                    )
                    self._audit(
                        connection,
                        "auth.password_reset_requested",
                        actor_user_id=user["id"],
                        actor_role=user["role"],
                        target_type="account",
                        target_id=user["id"],
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        now=now,
                    )
        finally:
            connection.close()
        return {
            "accepted": True,
            "message": "If the account exists, a reset request was recorded.",
        }

    def reset_password(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        token = str(payload.get("token") or "").strip()
        try:
            password = validate_password(payload.get("new_password"))
        except ValidationError as error:
            raise ServiceError(400, "INVALID_PASSWORD", str(error)) from error
        if len(token) < 20:
            raise ServiceError(400, "INVALID_TOKEN", "Reset token is invalid or expired")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT t.user_id, u.role
                    FROM account_tokens t
                    JOIN users u ON u.id = t.user_id
                    WHERE t.token_hash = ? AND t.purpose = 'reset_password'
                      AND t.used_at IS NULL AND t.expires_at > ?
                    """,
                    (token_hash(token), now),
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        400, "INVALID_TOKEN", "Reset token is invalid or expired"
                    )
                connection.execute(
                    "UPDATE account_tokens SET used_at = ? WHERE token_hash = ?",
                    (now, token_hash(token)),
                )
                connection.execute(
                    """
                    UPDATE users
                    SET password_hash = ?, failed_login_count = 0,
                        login_locked_until = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (hash_password(password), now, row["user_id"]),
                )
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now, row["user_id"]),
                )
                self._audit(
                    connection,
                    "auth.password_reset",
                    actor_user_id=row["user_id"],
                    actor_role=row["role"],
                    target_type="account",
                    target_id=row["user_id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
        finally:
            connection.close()
        return {"reset": True}

    def verify_email(
        self, payload: dict[str, Any], *, ip_hash: str = "", user_agent: str = ""
    ) -> dict[str, Any]:
        token = str(payload.get("token") or "").strip()
        if len(token) < 20:
            raise ServiceError(400, "INVALID_TOKEN", "Verification token is invalid")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT t.user_id, u.role
                    FROM account_tokens t
                    JOIN users u ON u.id = t.user_id
                    WHERE t.token_hash = ? AND t.purpose = 'verify_email'
                      AND t.used_at IS NULL AND t.expires_at > ?
                    """,
                    (token_hash(token), now),
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        400, "INVALID_TOKEN", "Verification token is invalid"
                    )
                connection.execute(
                    "UPDATE account_tokens SET used_at = ? WHERE token_hash = ?",
                    (now, token_hash(token)),
                )
                connection.execute(
                    "UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?",
                    (now, row["user_id"]),
                )
                self._audit(
                    connection,
                    "account.email_verified",
                    actor_user_id=row["user_id"],
                    actor_role=row["role"],
                    target_type="account",
                    target_id=row["user_id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
        finally:
            connection.close()
        return {"verified": True}

    def _require_user(
        self,
        auth: dict[str, Any] | None,
        *,
        deploy: bool = False,
        admin: bool = False,
    ) -> dict[str, Any]:
        if auth is None:
            raise ServiceError(
                401, "AUTH_REQUIRED", "Sign in to continue"
            )
        user = auth["user"]
        if admin and user["role"] != "admin":
            raise ServiceError(
                403, "ADMIN_REQUIRED", "Administrator access is required"
            )
        if user["status"] == "SUSPENDED":
            raise ServiceError(
                403,
                "ACCOUNT_SUSPENDED",
                "This account is suspended. Contact Coresome support.",
            )
        if deploy:
            if user["role"] != "admin" and user["status"] != "APPROVED":
                raise ServiceError(
                    403,
                    "APPROVAL_REQUIRED",
                    "This internal test account has not been approved for compute.",
                )
            if not user["email_verified"] and user["role"] != "admin":
                raise ServiceError(
                    403,
                    "EMAIL_VERIFICATION_REQUIRED",
                    "Verify the account email before deploying compute.",
                )
        return user

    def _overview(self) -> dict[str, Any]:
        try:
            return self.infra.overview()
        except InfraError as error:
            raise ServiceError(
                error.status if error.status in {503, 504} else 502,
                "INFRA_UNAVAILABLE",
                str(error),
            ) from error

    @staticmethod
    def _opaque_offer_id(host_id: str, model: str) -> str:
        return "off_" + token_hash(f"{host_id}\x00{model}")[:20]

    def _sync_offer_ids(
        self,
        connection: sqlite3.Connection,
        overview: dict[str, Any],
        now: float,
    ) -> None:
        pairs = {
            (str(gpu["host_id"]), str(gpu["model"]))
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") and gpu.get("model")
        }
        for host_id, model in sorted(pairs):
            connection.execute(
                """
                INSERT INTO offers(
                    public_id, host_id, model, created_at, updated_at, active
                ) VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(host_id, model) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (
                    self._opaque_offer_id(host_id, model),
                    host_id,
                    model,
                    now,
                    now,
                ),
            )

    @staticmethod
    def _offer_gpu_available(gpu: dict[str, Any]) -> bool:
        return (
            bool(gpu.get("commercial_qualified"))
            and gpu.get("health_status") in {"ok", "warning", "unknown"}
            and gpu.get("state") in {"MINING", "AVAILABLE"}
            and gpu.get("instance_id") is None
            and not bool(gpu.get("orphaned_local_claim"))
        )

    @staticmethod
    def _active_instance_cpu_memory(
        instances: Iterable[dict[str, Any]],
    ) -> dict[str, tuple[int, int, int]]:
        used: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for instance in instances:
            if instance.get("status") not in ACTIVE_INSTANCE_STATUSES:
                continue
            host_id = str(instance.get("host_id") or "")
            if not host_id:
                continue
            used[host_id][0] += int(instance.get("vcpus") or 0)
            used[host_id][1] += int(instance.get("memory_mb") or 0)
            used[host_id][2] += int(
                instance.get("storage_bytes")
                or int(instance.get("disk_gb") or 0) * 1024**3
            )
        return {host_id: tuple(values) for host_id, values in used.items()}

    def public_status(self) -> dict[str, Any]:
        overview = self._overview()
        summary = overview["summary"]
        qualified = [
            gpu
            for gpu in overview.get("gpus", [])
            if gpu.get("commercial_qualified")
        ]
        internal_only = [
            gpu
            for gpu in overview.get("gpus", [])
            if not gpu.get("commercial_qualified")
        ]
        hosts = overview.get("hosts", [])
        cpu_models = sorted(
            {
                str(host.get("cpu_model"))
                for host in hosts
                if host.get("cpu_model")
            }
        )
        storage_bytes = sum(
            int((host.get("storage") or {}).get("physical_available_bytes") or 0)
            for host in hosts
        )
        return {
            "platform_state": "private-internal-testing",
            "public_launch_blocked": True,
            "public_access": False,
            "checked_at": overview.get("generated_at"),
            "fleet": {
                "hosts_total": summary.get("hosts_total", 0),
                "hosts_online": summary.get("hosts_online", 0),
                "gpus_installed": summary.get("gpus_total", 0),
                "hardware_qualified_gpus": len(qualified),
                "currently_available_gpus": summary.get("gpus_available", 0),
                "reserved_or_rented_gpus": sum(
                    1
                    for gpu in overview.get("gpus", [])
                    if gpu.get("state")
                    in {
                        "RESERVED",
                        "PROVISIONING",
                        "RENTED",
                        "CLEANING",
                    }
                ),
                "internal_only_gpus": len(internal_only),
                "physical_storage_available_bytes": storage_bytes,
                "cpu_models": cpu_models,
            },
            "services": {
                "control_plane": summary.get("hosts_online")
                == summary.get("hosts_total")
                and summary.get("hosts_total", 0) > 0,
                "gpu_agents": {
                    "online": summary.get("hosts_online", 0),
                    "total": summary.get("hosts_total", 0),
                },
                "customer_api": True,
            },
            "launch_blockers": list(self.config.get("launch_blockers") or []),
        }

    def _pricing_rows(
        self, connection: sqlite3.Connection
    ) -> dict[str, sqlite3.Row]:
        return {
            row["model"]: row
            for row in connection.execute(
                "SELECT * FROM pricing WHERE active = 1"
            ).fetchall()
        }

    @staticmethod
    def _pricing_public(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "gpu_hour_usd": round(float(row["gpu_hour_usd"]), 6),
            "vcpu_hour_usd": round(float(row["vcpu_hour_usd"]), 6),
            "memory_gb_hour_usd": round(float(row["memory_gb_hour_usd"]), 6),
            "storage_gb_hour_usd": round(
                float(row["storage_gb_hour_usd"]), 6
            ),
            "currency": "USD",
            "test_pricing": True,
        }

    @staticmethod
    def _resource_estimate(
        pricing: dict[str, Any],
        *,
        gpu_count: int,
        vcpus: int,
        memory_mb: int,
        storage_gb: int,
    ) -> dict[str, float]:
        gpu = float(pricing["gpu_hour_usd"]) * gpu_count
        cpu = float(pricing["vcpu_hour_usd"]) * vcpus
        memory = (
            float(pricing["memory_gb_hour_usd"]) * memory_mb / 1024.0
        )
        storage = float(pricing["storage_gb_hour_usd"]) * storage_gb
        return {
            "gpu_hour_usd": round(gpu, 6),
            "cpu_hour_usd": round(cpu, 6),
            "memory_hour_usd": round(memory, 6),
            "storage_hour_usd": round(storage, 6),
            "hourly_usd": round(gpu + cpu + memory + storage, 6),
            "daily_usd": round((gpu + cpu + memory + storage) * 24, 6),
        }

    def _build_offers(
        self,
        overview: dict[str, Any],
        *,
        query: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        query = query or {}
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._sync_offer_ids(connection, overview, now)
            offer_rows = connection.execute(
                "SELECT * FROM offers WHERE active = 1"
            ).fetchall()
            pricing = self._pricing_rows(connection)
        finally:
            connection.close()
        hosts = {row["host_id"]: row for row in overview.get("hosts", [])}
        gpus_by_offer: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for gpu in overview.get("gpus", []):
            gpus_by_offer[
                self._opaque_offer_id(str(gpu["host_id"]), str(gpu["model"]))
            ].append(gpu)
        labels = self.config.get("location_labels") or {}
        result: list[dict[str, Any]] = []
        for row in offer_rows:
            public_id = row["public_id"]
            host = hosts.get(row["host_id"])
            gpus = gpus_by_offer.get(public_id, [])
            if host is None or not gpus:
                continue
            model = row["model"]
            price_row = pricing.get(model)
            if price_row is None:
                continue
            online = host.get("status") == "ONLINE"
            qualified = [
                gpu for gpu in gpus if bool(gpu.get("commercial_qualified"))
            ]
            available = [
                gpu
                for gpu in gpus
                if online and self._offer_gpu_available(gpu)
            ]
            occupied = sum(
                1
                for gpu in qualified
                if gpu.get("state")
                in {"RESERVED", "PROVISIONING", "RENTED", "CLEANING"}
            )
            internal_only = sum(
                1 for gpu in gpus if not bool(gpu.get("commercial_qualified"))
            )
            vram_mb = int(gpus[0].get("vram_mb") or 0)
            storage = host.get("storage") or {}
            links = sorted(
                {
                    f"Gen{int(gpu['pcie']['gen_current'])} x{int(gpu['pcie']['width_current'])}"
                    for gpu in available
                    if (gpu.get("pcie") or {}).get("gen_current") is not None
                    and (gpu.get("pcie") or {}).get("width_current") is not None
                }
            )
            max_quantity = min(6, len(qualified))
            price = self._pricing_public(price_row)
            offer = {
                "id": public_id,
                "model": model,
                "vram_per_gpu_mb": vram_mb,
                "vram_per_gpu_gb": round(vram_mb / 1024, 1),
                "available_count": len(available),
                "hardware_qualified_count": len(qualified),
                "reserved_or_rented_count": occupied,
                "internal_only_count": internal_only,
                "max_gpu_count": max_quantity,
                "supported_gpu_counts": list(range(1, max_quantity + 1)),
                "aggregate_vram_available_mb": len(available) * vram_mb,
                "aggregate_vram_available_gb": round(
                    len(available) * vram_mb / 1024, 1
                ),
                "aggregate_vram_note": (
                    "VRAM remains physically distributed across individual "
                    "GPUs and requires compatible multi-GPU software."
                ),
                "location": labels.get(row["host_id"], "EU private cloud"),
                "availability": (
                    "AVAILABLE"
                    if online and len(available) > 0
                    else ("RESERVED" if online else "OFFLINE")
                ),
                "deployable": bool(online and len(available) > 0),
                "available_vcpus": int(host.get("usable_vcpus") or 0),
                "available_memory_gb": round(
                    int(host.get("usable_memory_mb") or 0) / 1024, 1
                ),
                "available_storage_gb": round(
                    int(storage.get("remaining_uncommitted_bytes") or 0)
                    / 1024**3,
                    1,
                ),
                "pcie_links": links,
                "price": price,
                "benchmarks": MODEL_BENCHMARKS.get(model, {}),
                "internal_testing_only": True,
            }
            if not self._offer_matches(offer, query):
                continue
            result.append(offer)
        sort = query.get("sort", "recommended")
        if sort == "price":
            result.sort(
                key=lambda item: (
                    item["price"]["gpu_hour_usd"],
                    -item["available_count"],
                    item["id"],
                )
            )
        elif sort == "vram":
            result.sort(
                key=lambda item: (
                    -item["vram_per_gpu_mb"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        elif sort == "capacity":
            result.sort(
                key=lambda item: (
                    -item["available_count"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        else:
            result.sort(
                key=lambda item: (
                    -item["available_count"],
                    -item["vram_per_gpu_mb"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        return result

    @staticmethod
    def _offer_matches(offer: dict[str, Any], query: dict[str, str]) -> bool:
        model = str(query.get("model") or "").strip().lower()
        if model and model not in offer["model"].lower():
            return False
        location = str(query.get("location") or "").strip().lower()
        if location and location not in offer["location"].lower():
            return False
        numeric_filters = (
            ("min_gpus", "available_count"),
            ("min_vram_gb", "vram_per_gpu_gb"),
            ("max_price", None),
            ("min_ram_gb", "available_memory_gb"),
            ("min_storage_gb", "available_storage_gb"),
        )
        for query_key, field in numeric_filters:
            if query_key not in query:
                continue
            try:
                expected = float(query[query_key])
            except (TypeError, ValueError):
                continue
            actual = (
                offer["price"]["gpu_hour_usd"]
                if field is None
                else float(offer[field])
            )
            if query_key == "max_price":
                if actual > expected:
                    return False
            elif actual < expected:
                return False
        if str(query.get("multi_gpu") or "").lower() in {"1", "true", "yes"}:
            if offer["max_gpu_count"] < 2:
                return False
        return True

    def public_offers(
        self, query: dict[str, str] | None = None
    ) -> dict[str, Any]:
        overview = self._overview()
        offers = self._build_offers(overview, query=query)
        return {
            "offers": offers,
            "count": len(offers),
            "filters": {
                "models": sorted({offer["model"] for offer in offers}),
                "locations": sorted({offer["location"] for offer in offers}),
                "sort": ["recommended", "price", "vram", "capacity"],
            },
            "access": "private-internal-testing",
            "generated_at": overview.get("generated_at"),
        }

    def public_pricing(self) -> dict[str, Any]:
        connection = self._connection()
        try:
            rows = connection.execute(
                "SELECT * FROM pricing WHERE active = 1 ORDER BY model"
            ).fetchall()
        finally:
            connection.close()
        return {
            "test_pricing": True,
            "notice": (
                "Illustrative internal test pricing. These are not final "
                "commercial rates and no real payment is accepted."
            ),
            "models": [
                {"model": row["model"], **self._pricing_public(row)}
                for row in rows
            ],
            "resources": {
                "cpu_unit": "per vCPU-hour",
                "memory_unit": "per GiB-hour",
                "storage_unit": "per GiB-hour",
            },
        }

    def public_templates(
        self, auth: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        overview = self._overview()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._sync_offer_ids(connection, overview, self._now())
            rows = connection.execute(
                "SELECT * FROM templates ORDER BY active DESC, name"
            ).fetchall()
            offer_rows = connection.execute(
                "SELECT host_id, model FROM offers"
            ).fetchall()
        finally:
            connection.close()
        models_by_host: dict[str, set[str]] = defaultdict(set)
        for offer in offer_rows:
            models_by_host[offer["host_id"]].add(offer["model"])
        approved = bool(
            auth
            and (
                auth["user"]["role"] == "admin"
                or (
                    auth["user"]["status"] == "APPROVED"
                    and auth["user"]["email_verified"]
                )
            )
        )
        templates = []
        for row in rows:
            hosts = json.loads(row["qualified_hosts_json"] or "[]")
            qualified_models = sorted(
                {
                    model
                    for host_id in hosts
                    for model in models_by_host.get(host_id, set())
                }
            )
            templates.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "description": row["description"],
                    "runtime_profile": row["runtime_profile"],
                    "qualification": row["qualification"],
                    "qualification_note": row["qualification_note"],
                    "min_gpu_count": row["min_gpu_count"],
                    "max_gpu_count": row["max_gpu_count"],
                    "qualified_models": qualified_models,
                    "available_for_internal_testing": bool(
                        row["active"]
                        and row["qualification"] == "internal-qualified"
                    ),
                    "deployable_for_current_account": bool(
                        approved
                        and row["active"]
                        and row["qualification"] == "internal-qualified"
                    ),
                    "commercial_supply_chain_qualified": False,
                    "internal_supply_chain_note": (
                        "Trusted-internal image qualification only. Digest-only "
                        "registry publication, signature enforcement, SBOM, and "
                        "vulnerability gates remain launch blockers."
                    ),
                }
            )
        return {
            "templates": templates,
            "custom_images_enabled": False,
        }

    def _offer_record(
        self, connection: sqlite3.Connection, public_id: str
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM offers WHERE public_id = ? AND active = 1",
            (public_id,),
        ).fetchone()
        if row is None:
            raise ServiceError(404, "OFFER_NOT_FOUND", "This GPU offer is unavailable")
        return row

    @staticmethod
    def _sha256_host_usage(
        overview: dict[str, Any], host_id: str
    ) -> tuple[int, int, int]:
        used_cpu = 0
        used_memory = 0
        used_storage = 0
        for instance in overview.get("instances", []):
            if instance.get("host_id") != host_id:
                continue
            if instance.get("status") not in ACTIVE_INSTANCE_STATUSES:
                continue
            used_cpu += int(instance.get("vcpus") or 0)
            used_memory += int(instance.get("memory_mb") or 0)
            used_storage += int(
                instance.get("storage_bytes")
                or int(instance.get("disk_gb") or 0) * 1024**3
            )
        return used_cpu, used_memory, used_storage

    def _offer_eligible_gpu_uuids(
        self, overview: dict[str, Any], host_id: str, model: str
    ) -> list[str]:
        return sorted(
            str(gpu["uuid"])
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == host_id
            and gpu.get("model") == model
            and self._offer_gpu_available(gpu)
        )

    def _host_fair_share_limits(
        self,
        overview: dict[str, Any],
        host_id: str,
        gpu_count: int,
    ) -> dict[str, int]:
        host = next(
            (
                row
                for row in overview.get("hosts", [])
                if row.get("host_id") == host_id
            ),
            None,
        )
        if host is None or host.get("status") != "ONLINE":
            raise ServiceError(
                409, "OFFER_CHANGED", "This offer is no longer online"
            )
        remaining_gpus = sum(
            1
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == host_id
            and bool(gpu.get("commercial_qualified"))
            and gpu.get("health_status") in {"ok", "warning", "unknown"}
            and gpu.get("state") in {"AVAILABLE", "MINING"}
            and gpu.get("instance_id") is None
            and not bool(gpu.get("orphaned_local_claim"))
        )
        if remaining_gpus < gpu_count:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "Capacity changed while you were configuring this instance",
            )
        used_cpu, used_memory, used_storage = self._sha256_host_usage(
            overview, host_id
        )
        free_cpu = max(0, int(host.get("usable_vcpus") or 0) - used_cpu)
        free_memory = max(
            0, int(host.get("usable_memory_mb") or 0) - used_memory
        )
        storage = host.get("storage") or {}
        uncommitted = int(storage.get("remaining_uncommitted_bytes") or 0)
        if uncommitted <= 0:
            uncommitted = int(float(host.get("disk_free_gb") or 0) * 1024**3)
        agent_reserved = int(storage.get("customer_reserved_bytes") or 0)
        unmaterialized = max(0, used_storage - agent_reserved)
        free_storage = max(0, uncommitted - unmaterialized)
        fraction = float(self.config.get("fair_share_fraction", 1.0))
        fraction = min(1.0, max(0.1, fraction))
        # Follow the scheduler's GPU-proportional upper bound. The scheduler
        # still rechecks everything under its live reservation transaction
        # using its authoritative configuration.
        ratio = gpu_count / remaining_gpus * fraction
        free_cpu = max(0, int(free_cpu * ratio))
        free_memory = max(0, int(free_memory * ratio))
        free_storage = max(0, int(free_storage * ratio))
        return {
            "max_vcpus": min(256, free_cpu),
            "max_memory_mb": min(1_048_576, free_memory),
            "max_storage_gb": min(8192, free_storage // 1024**3),
        }

    def configuration_constraints(
        self,
        offer_id: str,
        template_id: str,
        gpu_count: int,
    ) -> dict[str, Any]:
        if not (1 <= gpu_count <= 6):
            raise ServiceError(
                400, "INVALID_GPU_COUNT", "Choose between one and six GPUs"
            )
        overview = self._overview()
        connection = self._connection()
        try:
            offer = self._offer_record(connection, offer_id)
            template = connection.execute(
                """
                SELECT * FROM templates
                WHERE id = ? AND active = 1
                  AND qualification = 'internal-qualified'
                """,
                (template_id,),
            ).fetchone()
            pricing_row = connection.execute(
                "SELECT * FROM pricing WHERE model = ? AND active = 1",
                (offer["model"],),
            ).fetchone()
        finally:
            connection.close()
        if template is None:
            raise ServiceError(
                409,
                "TEMPLATE_UNAVAILABLE",
                "This template is not qualified for deployment",
            )
        hosts = json.loads(template["qualified_hosts_json"] or "[]")
        if offer["host_id"] not in hosts:
            raise ServiceError(
                409,
                "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
                "This template has not been qualified on the selected GPU offer",
            )
        if not (
            int(template["min_gpu_count"])
            <= gpu_count
            <= int(template["max_gpu_count"])
        ):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                "The selected template does not support that GPU count",
            )
        eligible = self._offer_eligible_gpu_uuids(
            overview, offer["host_id"], offer["model"]
        )
        if len(eligible) < gpu_count:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "The selected offer no longer has the requested GPU count",
            )
        limits = self._host_fair_share_limits(
            overview, offer["host_id"], gpu_count
        )
        if limits["max_vcpus"] < 1 or limits["max_memory_mb"] < 512:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "This host cannot currently preserve fair-share resources",
            )
        if limits["max_storage_gb"] < 5:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "This host does not currently have enough fair-share storage",
            )
        if pricing_row is None:
            raise ServiceError(
                503, "PRICING_UNAVAILABLE", "Pricing is not configured for this GPU"
            )
        sample = {
            "gpu_count": gpu_count,
            "vcpus": min(limits["max_vcpus"], gpu_count * 4),
            "memory_mb": min(limits["max_memory_mb"], gpu_count * 8192),
            "storage_gb": min(limits["max_storage_gb"], gpu_count * 40),
        }
        vram = int(eligible and next(
            gpu["vram_mb"]
            for gpu in overview["gpus"]
            if gpu["uuid"] == eligible[0]
        ))
        return {
            "offer_id": offer_id,
            "template_id": template_id,
            "gpu_count": gpu_count,
            "limits": {
                **limits,
                "min_vcpus": 1,
                "min_memory_mb": 512,
                "min_storage_gb": 5,
            },
            "suggested": sample,
            "estimate": self._resource_estimate(
                self._pricing_public(pricing_row), **sample
            ),
            "aggregate_vram_gb": round(vram * gpu_count / 1024, 1),
            "vram_note": (
                "Aggregate VRAM is the sum of physically separate GPU memory."
            ),
            "fair_share_note": (
                "Limits are calculated from the current scheduler snapshot and "
                "may tighten if capacity changes. The scheduler revalidates "
                "everything inside the reservation transaction."
            ),
        }

    def list_ssh_keys(self, auth: dict[str, Any]) -> list[dict[str, Any]]:
        user = self._require_user(auth)
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT id, name, public_key, fingerprint, created_at, last_used_at
                FROM ssh_keys WHERE user_id = ? ORDER BY created_at DESC
                """,
                (user["id"],),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def add_ssh_key(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            name = validate_ssh_key_name(payload.get("name"))
            public_key = str(payload.get("public_key") or "").strip()
            fingerprint = ssh_fingerprint(public_key)
        except (ValidationError, ValueError) as error:
            raise ServiceError(400, "INVALID_SSH_KEY", str(error)) from error
        now = self._now()
        key_id = f"key-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                count = connection.execute(
                    "SELECT count(*) FROM ssh_keys WHERE user_id = ?",
                    (user["id"],),
                ).fetchone()[0]
                if count >= 20:
                    raise ServiceError(
                        409,
                        "SSH_KEY_LIMIT",
                        "An account may store at most 20 SSH public keys",
                    )
                try:
                    connection.execute(
                        """
                        INSERT INTO ssh_keys(
                            id, user_id, name, public_key, fingerprint, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            key_id,
                            user["id"],
                            name,
                            public_key,
                            fingerprint,
                            now,
                        ),
                    )
                except sqlite3.IntegrityError as error:
                    raise ServiceError(
                        409, "SSH_KEY_EXISTS", "This SSH public key is already saved"
                    ) from error
                self._audit(
                    connection,
                    "account.ssh_key_added",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="ssh_key",
                    target_id=key_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"fingerprint": fingerprint},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM ssh_keys WHERE id = ?", (key_id,)
                ).fetchone()
                return dict(row)
        finally:
            connection.close()

    def delete_ssh_key(
        self,
        auth: dict[str, Any],
        key_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT id FROM ssh_keys WHERE id = ? AND user_id = ?",
                    (key_id, user["id"]),
                ).fetchone()
                if row is None:
                    raise ServiceError(404, "SSH_KEY_NOT_FOUND", "SSH key not found")
                in_use = connection.execute(
                    """
                    SELECT count(*) FROM deployments
                    WHERE ssh_key_id = ? AND status NOT IN ('TERMINATED', 'FAILED')
                    """,
                    (key_id,),
                ).fetchone()[0]
                if in_use:
                    raise ServiceError(
                        409,
                        "SSH_KEY_IN_USE",
                        "This key is used by an active deployment and cannot be removed",
                    )
                connection.execute(
                    "DELETE FROM ssh_keys WHERE id = ? AND user_id = ?",
                    (key_id, user["id"]),
                )
                self._audit(
                    connection,
                    "account.ssh_key_deleted",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="ssh_key",
                    target_id=key_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=self._now(),
                )
        finally:
            connection.close()
        return {"deleted": True}

    def account_events(
        self, auth: dict[str, Any], limit: int = 100
    ) -> list[dict[str, Any]]:
        user = self._require_user(auth)
        limit = max(1, min(int(limit), 200))
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT id, action, target_type, target_id, outcome,
                       detail_json, created_at
                FROM audit_events
                WHERE actor_user_id = ? OR target_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (user["id"], user["id"], limit),
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "action": row["action"],
                    "target_type": row["target_type"],
                    "target_id": row["target_id"],
                    "outcome": row["outcome"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        finally:
            connection.close()

    def account_summary(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return {
            "user": auth["user"],
            "ssh_key_count": len(self.list_ssh_keys(auth)),
            "billing": self.billing_summary(auth),
        }

    @staticmethod
    def _iso(timestamp: float | None) -> str | None:
        if timestamp is None:
            return None
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))

    @staticmethod
    def _timestamp(value: float | str | None) -> float | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        try:
            return float(
                calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%SZ"))
            )
        except (TypeError, ValueError):
            return None

    def _pricing_snapshot(
        self, connection: sqlite3.Connection, model: str
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM pricing WHERE model = ? AND active = 1", (model,)
        ).fetchone()
        if row is None:
            raise ServiceError(
                503, "PRICING_UNAVAILABLE", "Pricing is not configured for this GPU"
            )
        return {
            "model": model,
            "gpu_hour_usd": float(row["gpu_hour_usd"]),
            "vcpu_hour_usd": float(row["vcpu_hour_usd"]),
            "memory_gb_hour_usd": float(row["memory_gb_hour_usd"]),
            "storage_gb_hour_usd": float(row["storage_gb_hour_usd"]),
            "snapshot_at": self._now(),
            "test_pricing": True,
        }

    @staticmethod
    def _usage_cost(
        pricing: dict[str, Any],
        *,
        billable_seconds: float,
        gpu_seconds: float,
        vcpus: int,
        memory_mb: int,
        disk_gb: int,
    ) -> float:
        hours = max(0.0, billable_seconds) / 3600.0
        return round(
            max(0.0, gpu_seconds)
            / 3600.0
            * float(pricing["gpu_hour_usd"])
            + hours * vcpus * float(pricing["vcpu_hour_usd"])
            + hours
            * (memory_mb / 1024.0)
            * float(pricing["memory_gb_hour_usd"])
            + hours * disk_gb * float(pricing["storage_gb_hour_usd"]),
            6,
        )

    @staticmethod
    def _balance(
        connection: sqlite3.Connection, user_id: str
    ) -> float:
        row = connection.execute(
            "SELECT balance_usd FROM credit_accounts WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return float(row["balance_usd"]) if row else 0.0

    def _sync_usage_and_ledger(
        self,
        usage_payload: dict[str, Any] | None = None,
    ) -> None:
        intervals = (
            (usage_payload or self.infra.usage()).get("intervals", [])
        )
        by_instance: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for interval in intervals:
            by_instance[str(interval.get("instance_id") or "")].append(interval)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                deployments = connection.execute(
                    """
                    SELECT * FROM deployments
                    WHERE infra_instance_id IS NOT NULL
                    """
                ).fetchall()
                for deployment in deployments:
                    pricing = json.loads(deployment["pricing_json"])
                    for interval in by_instance.get(
                        deployment["infra_instance_id"], []
                    ):
                        stopped = interval.get("stopped_at")
                        seconds = float(interval.get("billable_seconds") or 0)
                        gpu_seconds = float(
                            interval.get("billable_gpu_seconds")
                            or seconds * int(interval.get("gpu_count") or 0)
                        )
                        cost = self._usage_cost(
                            pricing,
                            billable_seconds=seconds,
                            gpu_seconds=gpu_seconds,
                            vcpus=int(interval.get("vcpus") or 0),
                            memory_mb=int(interval.get("memory_mb") or 0),
                            disk_gb=int(
                                interval.get("disk_gb")
                                or round(
                                    float(interval.get("storage_bytes") or 0)
                                    / 1024**3
                                )
                            ),
                        )
                        connection.execute(
                            """
                            INSERT INTO usage_snapshots(
                                usage_interval_id, deployment_id, user_id,
                                started_at, stopped_at, billable_seconds,
                                gpu_seconds, gpu_count, gpu_models_json, vcpus,
                                memory_mb, disk_gb, cost_usd, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(usage_interval_id) DO UPDATE SET
                                stopped_at = excluded.stopped_at,
                                billable_seconds = excluded.billable_seconds,
                                gpu_seconds = excluded.gpu_seconds,
                                cost_usd = excluded.cost_usd,
                                updated_at = excluded.updated_at
                            """,
                            (
                                interval["id"],
                                deployment["id"],
                                deployment["user_id"],
                                float(interval["started_at"]),
                                stopped,
                                seconds,
                                gpu_seconds,
                                int(interval.get("gpu_count") or 0),
                                json.dumps(interval.get("gpu_models") or []),
                                int(interval.get("vcpus") or 0),
                                int(interval.get("memory_mb") or 0),
                                int(
                                    interval.get("disk_gb")
                                    or round(
                                        float(interval.get("storage_bytes") or 0)
                                        / 1024**3
                                    )
                                ),
                                cost,
                                now,
                            ),
                        )
                        if stopped is not None and cost > 0:
                            entry_id = f"bill-{uuid.uuid4()}"
                            inserted = connection.execute(
                                """
                                INSERT OR IGNORE INTO billing_entries(
                                    id, user_id, kind, amount_usd, reference_id,
                                    description, metadata_json, simulated, created_at
                                ) VALUES (
                                    ?, ?, 'USAGE', ?, ?, ?, ?, 1, ?
                                )
                                """,
                                (
                                    entry_id,
                                    deployment["user_id"],
                                    -cost,
                                    interval["id"],
                                    (
                                        f"Simulated usage charge for "
                                        f"{deployment['name']}"
                                    ),
                                    json.dumps(
                                        {
                                            "deployment_id": deployment["id"],
                                            "gpu_seconds": gpu_seconds,
                                        },
                                        sort_keys=True,
                                    ),
                                    now,
                                ),
                            )
                            if inserted.rowcount:
                                connection.execute(
                                    """
                                    UPDATE credit_accounts
                                    SET balance_usd = balance_usd - ?, updated_at = ?
                                    WHERE user_id = ?
                                    """,
                                    (cost, now, deployment["user_id"]),
                                )
                            connection.execute(
                                "UPDATE usage_snapshots SET billed = 1 WHERE usage_interval_id = ?",
                                (interval["id"],),
                            )
        finally:
            connection.close()

    def _deployment_cost(
        self, connection: sqlite3.Connection, deployment_id: str
    ) -> float:
        row = connection.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_snapshots WHERE deployment_id = ?",
            (deployment_id,),
        ).fetchone()
        return round(float(row[0] or 0), 6)

    def _deployment_public(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        live: dict[str, Any] | None = None,
        *,
        include_events: bool = False,
    ) -> dict[str, Any]:
        live = live or {}
        status = row["status"]
        if live.get("status"):
            status = live["status"]
        ssh = live.get("ssh") or {}
        ssh_public = None
        if status in {"READY", "STOPPED", "STOPPING", "STARTING"} and ssh.get(
            "host"
        ):
            ssh_public = {
                "host": ssh.get("host"),
                "port": ssh.get("port"),
                "user": ssh.get("user") or "root",
                "command": ssh.get("command"),
                "scp_example": (
                    "scp -P "
                    f"{ssh.get('port')} -i <private-key-file> "
                    f"<local-file> root@{ssh.get('host')}:/workspace/"
                ),
                "sftp_command": (
                    f"sftp -P {ssh.get('port')} -i <private-key-file> "
                    f"root@{ssh.get('host')}"
                ),
                "private_path": "Coresome Tailscale test path",
                "publicly_exposed": False,
            }
        pricing = json.loads(row["pricing_json"])
        ready_at = live.get("ready_at")
        if ready_at and row["ready_at"] is None:
            # SQLite rows are read-only; the caller persists the timestamp.
            pass
        model = row["model"]
        vram_mb = next(
            (
                int(item.get("vram_mb") or 0)
                for item in (live.get("gpus") or [])
                if item.get("model") == model
            ),
            0,
        )
        events: list[dict[str, Any]] = []
        if include_events:
            events = [
                {
                    "id": event["id"],
                    "kind": event["kind"],
                    "message": event["message"],
                    "created_at": self._iso(event["created_at"]),
                }
                for event in connection.execute(
                    """
                    SELECT * FROM deployment_events
                    WHERE deployment_id = ? ORDER BY id ASC LIMIT 100
                    """,
                    (row["id"],),
                ).fetchall()
            ]
        return {
            "id": row["id"],
            "name": row["name"],
            "status": status,
            "status_reason": live.get("status_reason") or row["status_reason"],
            "gpu": {
                "model": model,
                "count": row["gpu_count"],
                "vram_per_gpu_mb": vram_mb,
                "aggregate_vram_mb": vram_mb * row["gpu_count"],
                "aggregate_vram_note": (
                    "Physically distributed GPU memory; compatible multi-GPU "
                    "software is required."
                ),
            },
            "resources": {
                "vcpus": row["vcpus"],
                "memory_mb": row["memory_mb"],
                "storage_gb": row["storage_gb"],
                "storage_type": "local encrypted ephemeral SSD",
            },
            "template_id": row["template_id"],
            "location": (self.config.get("location_labels") or {}).get(
                row["host_id"], "EU private cloud"
            ),
            "created_at": self._iso(row["created_at"]),
            "updated_at": self._iso(row["updated_at"]),
            "ready_at": self._iso(
                self._timestamp(
                    live.get("ready_at")
                    if live.get("ready_at")
                    else row["ready_at"]
                )
            ),
            "terminated_at": self._iso(
                self._timestamp(
                    live.get("terminated_at")
                    if live.get("terminated_at")
                    else row["terminated_at"]
                )
            ),
            "estimated_cost_usd": self._deployment_cost(
                connection, row["id"]
            ),
            "hourly_estimate_usd": self._resource_estimate(
                pricing,
                gpu_count=row["gpu_count"],
                vcpus=row["vcpus"],
                memory_mb=row["memory_mb"],
                storage_gb=row["storage_gb"],
            )["hourly_usd"],
            "pricing_test_data": True,
            "ssh": ssh_public,
            "stopped_resource_policy": (
                "GPU, CPU, RAM, storage, and SSH port remain reserved while an "
                "instance is stopped. Usage billing stops."
            ),
            "terminated_data_policy": (
                "Permanent termination destroys the encrypted local volume and "
                "cannot be undone."
            ),
            "progress": self._deployment_progress(status, live, events),
            "events": events,
        }

    @staticmethod
    def _deployment_progress(
        status: str,
        live: dict[str, Any],
        events: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        event_kinds = {event["kind"] for event in events}
        ready = status in {
            "READY",
            "STOPPING",
            "STOPPED",
            "STARTING",
            "TERMINATING",
            "TERMINATED",
        } or live.get("ready_at") is not None
        released = ready or "gpu_release_confirmed" in event_kinds
        return [
            {
                "id": "reserve",
                "label": "Reserving GPU, CPU, RAM, SSD, and SSH port",
                "state": "complete",
            },
            {
                "id": "release",
                "label": "Stopping mining on selected GPU UUIDs",
                "state": "complete"
                if released
                else ("active" if status in {"REQUESTING", "PROVISIONING"} else "pending"),
            },
            {
                "id": "provision",
                "label": (
                    "Preparing encrypted storage, verifying image, launching "
                    "workload, validating GPU access, and establishing SSH"
                ),
                "state": (
                    "complete"
                    if ready
                    else (
                        "active"
                        if status in {"REQUESTING", "PROVISIONING"}
                        else "pending"
                    )
                ),
            },
            {
                "id": "ready",
                "label": "Instance ready",
                "state": "complete" if ready else "pending",
            },
        ]

    def _persist_live_status(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        live: dict[str, Any],
        now: float,
    ) -> None:
        status = str(live.get("status") or row["status"])
        ready_at = row["ready_at"]
        live_ready = self._timestamp(live.get("ready_at"))
        if live_ready is not None:
            ready_at = live_ready
        terminated_at = row["terminated_at"]
        live_terminated = self._timestamp(live.get("terminated_at"))
        if live_terminated is not None:
            terminated_at = live_terminated
        connection.execute(
            """
            UPDATE deployments
            SET status = ?, status_reason = ?, updated_at = ?,
                ready_at = COALESCE(?, ready_at),
                terminated_at = COALESCE(?, terminated_at)
            WHERE id = ?
            """,
            (
                status,
                live.get("status_reason"),
                now,
                ready_at,
                terminated_at,
                row["id"],
            ),
        )

    def _owned_deployment(
        self,
        connection: sqlite3.Connection,
        auth: dict[str, Any],
        deployment_id: str,
    ) -> sqlite3.Row:
        user = self._require_user(auth)
        row = connection.execute(
            """
            SELECT * FROM deployments
            WHERE id = ? AND user_id = ?
            """,
            (deployment_id, user["id"]),
        ).fetchone()
        if row is None:
            # Return 404 rather than revealing whether another account owns it.
            raise ServiceError(404, "INSTANCE_NOT_FOUND", "Instance not found")
        return row

    def deploy_instance(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        client_key = str(idempotency_key or "").strip()
        if (
            len(client_key) < 8
            or len(client_key) > 120
            or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-:" for ch in client_key)
        ):
            raise ServiceError(
                400,
                "IDEMPOTENCY_KEY_REQUIRED",
                "A valid Idempotency-Key header is required",
            )
        infra_idempotency = (
            f"commercial:{user['id']}:{token_hash(client_key)[:40]}"
        )
        connection = self._connection()
        try:
            existing = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? AND infra_idempotency_key = ?
                """,
                (user["id"], infra_idempotency),
            ).fetchone()
            if existing is not None:
                return self._deployment_public(connection, existing)
        finally:
            connection.close()

        try:
            name = str(payload.get("name") or "").strip()
            if not name or len(name) > 80 or "\n" in name or "\r" in name:
                raise ValidationError(
                    "Instance name is required and must be at most 80 characters"
                )
            offer_id = str(payload.get("offer_id") or "")
            template_id = str(payload.get("template_id") or "")
            ssh_key_id = str(payload.get("ssh_key_id") or "")
            gpu_count = int(payload.get("gpu_count"))
            vcpus = int(payload.get("vcpus"))
            memory_mb = int(payload.get("memory_mb"))
            storage_gb = int(payload.get("storage_gb"))
            env = payload.get("env") or {}
            if not isinstance(env, dict):
                raise ValidationError("Environment variables must be a JSON object")
        except (TypeError, ValueError, ValidationError) as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        if not (1 <= gpu_count <= 6):
            raise ServiceError(400, "INVALID_INPUT", "GPU count must be 1 through 6")
        if not (1 <= vcpus <= 256):
            raise ServiceError(400, "INVALID_INPUT", "vCPU count must be 1 through 256")
        if not (512 <= memory_mb <= 1_048_576):
            raise ServiceError(
                400, "INVALID_INPUT", "Memory must be between 512 and 1048576 MiB"
            )
        if not (5 <= storage_gb <= 8192):
            raise ServiceError(
                400, "INVALID_INPUT", "Storage must be between 5 and 8192 GiB"
            )

        overview = self._overview()
        connection = self._connection()
        try:
            offer = self._offer_record(connection, offer_id)
            template = connection.execute(
                """
                SELECT * FROM templates
                WHERE id = ? AND active = 1
                  AND qualification = 'internal-qualified'
                """,
                (template_id,),
            ).fetchone()
            ssh_key = connection.execute(
                "SELECT * FROM ssh_keys WHERE id = ? AND user_id = ?",
                (ssh_key_id, user["id"]),
            ).fetchone()
            pricing = self._pricing_snapshot(connection, offer["model"])
            balance = self._balance(connection, user["id"])
        finally:
            connection.close()
        if template is None:
            raise ServiceError(
                409,
                "TEMPLATE_UNAVAILABLE",
                "This container template is not qualified for deployment",
            )
        if ssh_key is None:
            raise ServiceError(
                400,
                "SSH_KEY_REQUIRED",
                "Select an SSH public key owned by this account",
            )
        qualified_hosts = json.loads(template["qualified_hosts_json"] or "[]")
        if offer["host_id"] not in qualified_hosts:
            raise ServiceError(
                409,
                "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
                "This template is not qualified on the selected GPU offer",
            )
        if not (
            int(template["min_gpu_count"])
            <= gpu_count
            <= int(template["max_gpu_count"])
        ):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                "The selected template does not support that GPU count",
            )
        eligible = self._offer_eligible_gpu_uuids(
            overview, offer["host_id"], offer["model"]
        )
        if len(eligible) < gpu_count:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "Availability changed. Refresh the GPU offer and try again.",
            )
        limits = self._host_fair_share_limits(
            overview, offer["host_id"], gpu_count
        )
        if (
            vcpus > limits["max_vcpus"]
            or memory_mb > limits["max_memory_mb"]
            or storage_gb > limits["max_storage_gb"]
        ):
            raise ServiceError(
                409,
                "RESOURCE_LIMIT_CHANGED",
                (
                    "The scheduler's fair-share limits changed while you were "
                    "configuring this instance. Refresh the estimate."
                ),
            )
        estimate = self._resource_estimate(
            pricing,
            gpu_count=gpu_count,
            vcpus=vcpus,
            memory_mb=memory_mb,
            storage_gb=storage_gb,
        )
        if balance + 1e-9 < estimate["hourly_usd"]:
            raise ServiceError(
                402,
                "INSUFFICIENT_TEST_BALANCE",
                (
                    "The simulated test balance must cover at least one "
                    "estimated hour. Add test credit before deploying."
                ),
            )
        now = self._now()
        deployment_id = f"dep-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                raced = connection.execute(
                    """
                    SELECT * FROM deployments
                    WHERE user_id = ? AND infra_idempotency_key = ?
                    """,
                    (user["id"], infra_idempotency),
                ).fetchone()
                if raced is not None:
                    return self._deployment_public(connection, raced)
                connection.execute(
                    """
                    INSERT INTO deployments(
                        id, user_id, offer_public_id, host_id, model,
                        template_id, name, gpu_count, vcpus, memory_mb,
                        storage_gb, image, ssh_key_id, status, status_reason,
                        infra_idempotency_key, pricing_json, created_at,
                        updated_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        'REQUESTING', 'contacting_scheduler', ?, ?, ?, ?
                    )
                    """,
                    (
                        deployment_id,
                        user["id"],
                        offer["public_id"],
                        offer["host_id"],
                        offer["model"],
                        template["id"],
                        name,
                        gpu_count,
                        vcpus,
                        memory_mb,
                        storage_gb,
                        template["image"],
                        ssh_key["id"],
                        infra_idempotency,
                        json.dumps(pricing, sort_keys=True),
                        now,
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, 'deployment_requested', ?, ?)
                    """,
                    (
                        deployment_id,
                        "Customer deployment request queued for the scheduler",
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "instance.deploy_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "gpu_count": gpu_count,
                        "vcpus": vcpus,
                        "memory_mb": memory_mb,
                        "storage_gb": storage_gb,
                        "template_id": template_id,
                    },
                    now=now,
                )
        finally:
            connection.close()

        request = {
            "owner": f"customer:{user['id']}",
            "name": name,
            "image": template["image"],
            "gpu_count": gpu_count,
            "gpu_uuids": eligible[:gpu_count],
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "storage_gb": storage_gb,
            "ssh_public_key": ssh_key["public_key"],
            "env": env,
            "preferred_host": offer["host_id"],
            "same_model_only": True,
        }
        try:
            created = self.infra.create_instance(request, infra_idempotency)
        except InfraError as error:
            message = (
                "Availability changed. Refresh the GPU offer and try again."
                if error.status == 409
                else "The scheduler could not accept this deployment."
            )
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE deployments
                        SET status = 'FAILED', status_reason = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (message, self._now(), deployment_id),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployment_events(
                            deployment_id, kind, message, created_at
                        ) VALUES (?, 'deployment_rejected', ?, ?)
                        """,
                        (deployment_id, message, self._now()),
                    )
            finally:
                connection.close()
            raise ServiceError(
                409 if error.status == 409 else 503,
                "OFFER_CHANGED" if error.status == 409 else "SCHEDULER_UNAVAILABLE",
                message,
            ) from error

        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE deployments
                    SET infra_instance_id = ?, allocation_id = ?, status = ?,
                        status_reason = ?, gpu_uuids_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        created["id"],
                        created["allocation_id"],
                        created["status"],
                        created.get("status_reason"),
                        json.dumps(
                            sorted(gpu["gpu_uuid"] for gpu in created["gpus"])
                        ),
                        now,
                        deployment_id,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, 'scheduler_reserved', ?, ?)
                    """,
                    (
                        deployment_id,
                        "Scheduler atomically reserved the requested resources",
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "instance.deploy_accepted",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": created["status"]},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?", (deployment_id,)
                ).fetchone()
                return self._deployment_public(connection, row, created)
        finally:
            connection.close()

    def list_instances(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        overview = self._overview()
        live_by_id = {
            item["id"]: item for item in overview.get("instances", [])
        }
        now = self._now()
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? ORDER BY created_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            with self.database.transaction(connection):
                for row in rows:
                    live = live_by_id.get(row["infra_instance_id"] or "")
                    if live is not None and row["status"] not in {
                        "TERMINATED",
                        "FAILED",
                    }:
                        self._persist_live_status(connection, row, live, now)
            rows = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? ORDER BY created_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            return {
                "instances": [
                    self._deployment_public(
                        connection,
                        row,
                        live_by_id.get(row["infra_instance_id"] or ""),
                    )
                    for row in rows
                ]
            }
        finally:
            connection.close()

    def _live_owned_deployment(
        self,
        auth: dict[str, Any],
        deployment_id: str,
    ) -> tuple[sqlite3.Row, dict[str, Any] | None]:
        connection = self._connection()
        try:
            row = self._owned_deployment(connection, auth, deployment_id)
            infra_id = row["infra_instance_id"]
        finally:
            connection.close()
        if not infra_id:
            return row, None
        try:
            live = self.infra.instance(infra_id)
        except InfraError as error:
            if error.status == 404:
                live = None
            else:
                raise ServiceError(
                    503,
                    "INFRA_UNAVAILABLE",
                    "Instance state is temporarily unavailable",
                ) from error
        if live is not None:
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    row = self._owned_deployment(
                        connection, auth, deployment_id
                    )
                    self._persist_live_status(
                        connection, row, live, self._now()
                    )
                    row = connection.execute(
                        "SELECT * FROM deployments WHERE id = ?",
                        (deployment_id,),
                    ).fetchone()
            finally:
                connection.close()
        return row, live

    def instance_detail(
        self, auth: dict[str, Any], deployment_id: str
    ) -> dict[str, Any]:
        row, live = self._live_owned_deployment(auth, deployment_id)
        overview = self._overview()
        infra_events = [
            event
            for event in overview.get("events", [])
            if row["infra_instance_id"]
            and event.get("instance_id") == row["infra_instance_id"]
            and event.get("kind")
            in {
                "gpu_release_confirmed",
                "instance_ready",
                "instance_failed",
                "instance_terminated",
                "gpu_released",
            }
        ]
        connection = self._connection()
        try:
            payload = self._deployment_public(
                connection,
                row,
                live,
                include_events=True,
            )
        finally:
            connection.close()
        payload["infrastructure_events"] = [
            {
                "kind": event.get("kind"),
                "message": event.get("message"),
                "created_at": event.get("created_at"),
            }
            for event in infra_events
        ]
        if any(
            event.get("kind") == "gpu_release_confirmed"
            for event in infra_events
        ) and payload["progress"][1]["state"] != "complete":
            payload["progress"][1]["state"] = "complete"
            payload["progress"][2]["state"] = (
                "complete" if payload["progress"][2]["state"] == "complete" else "active"
            )
        return payload

    def instance_metrics(
        self, auth: dict[str, Any], deployment_id: str
    ) -> dict[str, Any]:
        row, _live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_READY", "Telemetry is available after provisioning starts"
            )
        try:
            metrics_payload = self.infra.metrics(row["infra_instance_id"])
        except InfraError as error:
            raise ServiceError(
                503, "TELEMETRY_UNAVAILABLE", "Telemetry is temporarily unavailable"
            ) from error
        rows = sorted(
            metrics_payload.get("metrics", []),
            key=lambda item: float(item.get("collected_at") or 0),
        )[-120:]
        output = []
        previous = None
        for item in rows:
            detail = item.get("detail") or {}
            rx = detail.get("network_rx_bytes")
            tx = detail.get("network_tx_bytes")
            upload_mbps = None
            download_mbps = None
            if previous is not None:
                elapsed = float(item["collected_at"]) - float(
                    previous["collected_at"]
                )
                if elapsed > 0:
                    previous_detail = previous.get("detail") or {}
                    if (
                        rx is not None
                        and previous_detail.get("network_rx_bytes") is not None
                    ):
                        download_mbps = max(
                            0.0,
                            (float(rx) - float(previous_detail["network_rx_bytes"]))
                            * 8
                            / elapsed
                            / 1_000_000,
                        )
                    if (
                        tx is not None
                        and previous_detail.get("network_tx_bytes") is not None
                    ):
                        upload_mbps = max(
                            0.0,
                            (float(tx) - float(previous_detail["network_tx_bytes"]))
                            * 8
                            / elapsed
                            / 1_000_000,
                        )
            output.append(
                {
                    "collected_at": self._iso(item["collected_at"]),
                    "container_state": item.get("container_state"),
                    "running": bool(item.get("running")),
                    "cpu_percent": item.get("cpu_percent"),
                    "memory_mb": item.get("memory_mb"),
                    "storage_used_bytes": item.get("storage_used_bytes"),
                    "pids": item.get("pids"),
                    "network_rx_bytes": rx,
                    "network_tx_bytes": tx,
                    "upload_mbps": (
                        round(upload_mbps, 3)
                        if upload_mbps is not None
                        else None
                    ),
                    "download_mbps": (
                        round(download_mbps, 3)
                        if download_mbps is not None
                        else None
                    ),
                }
            )
            previous = item
        overview = self._overview()
        gpu_uuids = set(json.loads(row["gpu_uuids_json"] or "[]"))
        gpu_telemetry = [
            {
                "model": gpu.get("model"),
                "utilization_percent": gpu.get("gpu_utilization_percent"),
                "vram_used_mb": gpu.get("vram_used_mb"),
                "vram_total_mb": gpu.get("vram_mb"),
                "temperature_c": gpu.get("temperature_c"),
                "power_draw_w": gpu.get("power_draw_w"),
                "power_limit_w": gpu.get("power_limit_w"),
                "state": gpu.get("state"),
            }
            for gpu in overview.get("gpus", [])
            if gpu.get("uuid") in gpu_uuids
        ]
        return {
            "deployment_id": deployment_id,
            "metrics": output,
            "gpu": gpu_telemetry,
            "latest": output[-1] if output else None,
            "sampled_at": self._iso(self._now()),
            "refresh_after_s": 15,
        }

    def instance_logs(
        self, auth: dict[str, Any], deployment_id: str, tail: int = 200
    ) -> dict[str, Any]:
        row, _live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(409, "NOT_READY", "Logs are not available yet")
        try:
            result = self.infra.logs(row["infra_instance_id"], tail=tail)
        except InfraError as error:
            raise ServiceError(
                503, "LOGS_UNAVAILABLE", "Instance logs are temporarily unavailable"
            ) from error
        if result.get("error") or result.get("command_id"):
            raise ServiceError(
                503, "LOGS_PENDING", "The host agent is still collecting bounded logs"
            )
        return {
            "deployment_id": deployment_id,
            "logs": str(result.get("logs") or ""),
        }

    def _transition_deployment(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        action: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
        confirm: bool = False,
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        row, live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_PROVISIONED", "The scheduler has not accepted this instance"
            )
        status = (live or {}).get("status") or row["status"]
        if status in {"TERMINATED", "FAILED"} and action != "terminate":
            raise ServiceError(
                409, "INSTANCE_TERMINATED", "This instance has permanently ended"
            )
        if action == "terminate" and not confirm:
            raise ServiceError(
                400,
                "DATA_LOSS_ACKNOWLEDGEMENT_REQUIRED",
                (
                    "Confirm that all local instance data will be permanently "
                    "deleted before terminating"
                ),
            )
        if action == "start":
            hourly = self._resource_estimate(
                json.loads(row["pricing_json"]),
                gpu_count=row["gpu_count"],
                vcpus=row["vcpus"],
                memory_mb=row["memory_mb"],
                storage_gb=row["storage_gb"],
            )["hourly_usd"]
            connection = self._connection()
            try:
                balance = self._balance(connection, user["id"])
            finally:
                connection.close()
            if (
                self.config.get("balance_enforcement", True)
                and balance + 1e-9 < hourly
            ):
                raise ServiceError(
                    402,
                    "INSUFFICIENT_TEST_BALANCE",
                    "Add simulated test credit before starting this instance",
                )
        if status == {
            "stop": "STOPPED",
            "start": "READY",
            "terminate": "TERMINATED",
        }[action]:
            connection = self._connection()
            try:
                return self._deployment_public(connection, row, live)
            finally:
                connection.close()
        try:
            accepted = self.infra.transition(row["infra_instance_id"], action)
        except InfraError as error:
            raise ServiceError(
                409 if error.status == 409 else 503,
                "TRANSITION_REJECTED"
                if error.status == 409
                else "SCHEDULER_UNAVAILABLE",
                str(error),
            ) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE deployments
                    SET status = ?, status_reason = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        accepted.get("status") or row["status"],
                        accepted.get("status_reason")
                        or f"{action}_requested",
                        now,
                        deployment_id,
                        user["id"],
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (
                        deployment_id,
                        f"{action}_requested",
                        {
                            "stop": "Stop requested through the authoritative scheduler",
                            "start": "Start requested through the authoritative scheduler",
                            "terminate": "Permanent termination requested through the authoritative scheduler",
                        }[action],
                        now,
                    ),
                )
                self._audit(
                    connection,
                    f"instance.{action}_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "previous_status": status,
                        "accepted_status": accepted.get("status"),
                        "data_loss_acknowledged": confirm,
                    },
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?",
                    (deployment_id,),
                ).fetchone()
                accepted_live = {
                    **(live or {}),
                    "status": accepted.get("status") or row["status"],
                    "status_reason": accepted.get("status_reason")
                    or f"{action}_requested",
                }
                return self._deployment_public(
                    connection, updated, accepted_live
                )
        finally:
            connection.close()

    def stop_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "stop",
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def start_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "start",
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def terminate_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        acknowledge_data_loss: bool,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "terminate",
            ip_hash=ip_hash,
            user_agent=user_agent,
            confirm=bool(acknowledge_data_loss),
        )

    def restart_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        row, live = self._live_owned_deployment(auth, deployment_id)
        status = (live or {}).get("status") or row["status"]
        if status != "READY":
            raise ServiceError(
                409,
                "INSTANCE_NOT_RUNNING",
                "Only a running instance can be restarted",
            )
        now = self._now()
        job_id = f"rst-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    DELETE FROM restart_jobs
                    WHERE deployment_id = ? AND state IN ('COMPLETED', 'FAILED')
                    """,
                    (deployment_id,),
                )
                existing = connection.execute(
                    "SELECT * FROM restart_jobs WHERE deployment_id = ?",
                    (deployment_id,),
                ).fetchone()
                if existing is not None:
                    return {
                        "deployment_id": deployment_id,
                        "restart": {
                            "id": existing["id"],
                            "state": existing["state"],
                        },
                    }
                connection.execute(
                    """
                    INSERT INTO restart_jobs(
                        id, deployment_id, user_id, state, requested_at, updated_at
                    ) VALUES (?, ?, ?, 'STOP_REQUESTED', ?, ?)
                    """,
                    (job_id, deployment_id, user["id"], now, now),
                )
                self._audit(
                    connection,
                    "instance.restart_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
        finally:
            connection.close()
        try:
            self.infra.transition(row["infra_instance_id"], "stop")
        except InfraError as error:
            connection = self._connection()
            try:
                connection.execute(
                    """
                    UPDATE restart_jobs
                    SET state = 'FAILED', error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (str(error), self._now(), job_id),
                )
            finally:
                connection.close()
            raise ServiceError(
                503, "RESTART_FAILED", "The restart could not be queued"
            ) from error
        connection = self._connection()
        try:
            connection.execute(
                """
                UPDATE restart_jobs
                SET state = 'WAITING_STOP', updated_at = ?
                WHERE id = ?
                """,
                (self._now(), job_id),
            )
        finally:
            connection.close()
        return {
            "deployment_id": deployment_id,
            "restart": {
                "id": job_id,
                "state": "WAITING_STOP",
                "message": (
                    "Restart queued. The scheduler will start the instance only "
                    "after confirmed stop."
                ),
            },
        }

    def billing_summary(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            self._sync_usage_and_ledger()
        except InfraError:
            # The stored ledger remains visible if the controller is briefly
            # unavailable. No inferred usage is charged.
            pass
        connection = self._connection()
        try:
            balance = self._balance(connection, user["id"])
            entries = connection.execute(
                """
                SELECT * FROM billing_entries
                WHERE user_id = ? ORDER BY created_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            usage = connection.execute(
                """
                SELECT u.*, d.name AS deployment_name
                FROM usage_snapshots u
                JOIN deployments d ON d.id = u.deployment_id
                WHERE u.user_id = ? ORDER BY u.started_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            open_cost = connection.execute(
                """
                SELECT COALESCE(SUM(cost_usd), 0)
                FROM usage_snapshots
                WHERE user_id = ? AND stopped_at IS NULL
                """,
                (user["id"],),
            ).fetchone()[0]
        finally:
            connection.close()
        return {
            "simulated": True,
            "notice": (
                "All balances, top-ups, usage charges, and transactions are "
                "simulated internal test data. No payment is accepted."
            ),
            "balance_usd": round(balance, 6),
            "available_after_open_usage_usd": round(
                balance - float(open_cost or 0), 6
            ),
            "open_usage_usd": round(float(open_cost or 0), 6),
            "transactions": [
                {
                    "id": row["id"],
                    "kind": row["kind"],
                    "amount_usd": round(float(row["amount_usd"]), 6),
                    "description": row["description"],
                    "reference_id": row["reference_id"],
                    "simulated": bool(row["simulated"]),
                    "created_at": self._iso(row["created_at"]),
                }
                for row in entries
            ],
            "usage": [
                {
                    "id": row["usage_interval_id"],
                    "deployment_id": row["deployment_id"],
                    "deployment_name": row["deployment_name"],
                    "started_at": self._iso(row["started_at"]),
                    "stopped_at": self._iso(row["stopped_at"]),
                    "billable_seconds": round(
                        float(row["billable_seconds"]), 3
                    ),
                    "gpu_seconds": round(float(row["gpu_seconds"]), 3),
                    "gpu_count": row["gpu_count"],
                    "gpu_models": json.loads(row["gpu_models_json"] or "[]"),
                    "vcpus": row["vcpus"],
                    "memory_mb": row["memory_mb"],
                    "storage_gb": row["disk_gb"],
                    "cost_usd": round(float(row["cost_usd"]), 6),
                    "open": row["stopped_at"] is None,
                    "simulated": True,
                }
                for row in usage
            ],
        }

    def topup_test_credit(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        try:
            amount = round(float(payload.get("amount_usd")), 2)
        except (TypeError, ValueError):
            amount = 0.0
        if amount not in {10.0, 25.0, 50.0}:
            raise ServiceError(
                400,
                "INVALID_TOPUP",
                "Simulated test top-ups must be $10, $25, or $50",
            )
        now = self._now()
        entry_id = f"topup-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                recent = connection.execute(
                    """
                    SELECT COALESCE(SUM(amount_usd), 0)
                    FROM billing_entries
                    WHERE user_id = ? AND kind = 'TEST_TOPUP'
                      AND created_at >= ?
                    """,
                    (user["id"], now - 86_400),
                ).fetchone()[0]
                if float(recent or 0) + amount > 500:
                    raise ServiceError(
                        429,
                        "TOPUP_LIMIT",
                        "The simulated daily test top-up limit is $500",
                    )
                connection.execute(
                    """
                    INSERT INTO billing_entries(
                        id, user_id, kind, amount_usd, description,
                        metadata_json, simulated, created_at
                    ) VALUES (?, ?, 'TEST_TOPUP', ?, ?, '{}', 1, ?)
                    """,
                    (
                        entry_id,
                        user["id"],
                        amount,
                        "Simulated internal test credit top-up",
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO credit_accounts(user_id, balance_usd, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        balance_usd = balance_usd + excluded.balance_usd,
                        updated_at = excluded.updated_at
                    """,
                    (user["id"], amount, now),
                )
                self._audit(
                    connection,
                    "billing.test_topup",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="credit_account",
                    target_id=user["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"amount_usd": amount, "simulated": True},
                    now=now,
                )
                balance = self._balance(connection, user["id"])
        finally:
            connection.close()
        return {
            "simulated": True,
            "entry_id": entry_id,
            "amount_usd": amount,
            "balance_usd": round(balance, 6),
        }

    def _admin_overview_data(self) -> dict[str, Any]:
        overview = self._overview()
        try:
            operations = self.infra.operations_status()
        except InfraError:
            operations = {
                "controller": {"state": "unavailable"},
                "backup": None,
                "monitor": None,
            }
        return self._admin_overview_from(overview, operations)

    def _admin_overview_from(
        self,
        overview: dict[str, Any],
        operations: dict[str, Any],
    ) -> dict[str, Any]:
        now = self._now()
        connection = self._connection()
        try:
            users = connection.execute(
                """
                SELECT u.id, u.email, u.display_name, u.role, u.status,
                       u.email_verified, u.created_at, u.approved_at,
                       u.suspension_reason,
                       COALESCE(c.balance_usd, 0) AS balance_usd
                FROM users u
                LEFT JOIN credit_accounts c ON c.user_id = u.id
                ORDER BY u.created_at DESC LIMIT 500
                """
            ).fetchall()
            deployments = connection.execute(
                """
                SELECT d.*, u.email AS customer_email
                FROM deployments d
                JOIN users u ON u.id = d.user_id
                ORDER BY d.created_at DESC LIMIT 500
                """
            ).fetchall()
            pricing = connection.execute(
                "SELECT * FROM pricing ORDER BY model"
            ).fetchall()
            templates = connection.execute(
                "SELECT * FROM templates ORDER BY id"
            ).fetchall()
            audits = connection.execute(
                """
                SELECT * FROM audit_events
                ORDER BY id DESC LIMIT 200
                """
            ).fetchall()
            deployment_costs = {
                deployment["id"]: self._deployment_cost(
                    connection, deployment["id"]
                )
                for deployment in deployments
            }
        finally:
            connection.close()
        infra_instances = {
            row["id"]: row for row in overview.get("instances", [])
        }
        customers = []
        for user in users:
            customers.append(
                {
                    "id": user["id"],
                    "email": user["email"],
                    "display_name": user["display_name"],
                    "role": user["role"],
                    "status": user["status"],
                    "email_verified": bool(user["email_verified"]),
                    "balance_usd": round(float(user["balance_usd"]), 6),
                    "created_at": self._iso(user["created_at"]),
                    "approved_at": self._iso(user["approved_at"]),
                    "suspension_reason": user["suspension_reason"],
                }
            )
        admin_instances = []
        for row in deployments:
            live = infra_instances.get(row["infra_instance_id"] or "")
            status = (live or {}).get("status") or row["status"]
            admin_instances.append(
                {
                    "id": row["id"],
                    "customer_id": row["user_id"],
                    "customer_email": row["customer_email"],
                    "name": row["name"],
                    "status": status,
                    "model": row["model"],
                    "gpu_count": row["gpu_count"],
                    "host_id": row["host_id"],
                    "location": (self.config.get("location_labels") or {}).get(
                        row["host_id"], "EU private cloud"
                    ),
                    "template_id": row["template_id"],
                    "vcpus": row["vcpus"],
                    "memory_mb": row["memory_mb"],
                    "storage_gb": row["storage_gb"],
                    "created_at": self._iso(row["created_at"]),
                    "ready_at": self._iso(
                        self._timestamp(
                            row["ready_at"]
                            if row["ready_at"] is not None
                            else (live or {}).get("ready_at")
                        )
                    ),
                    "estimated_cost_usd": deployment_costs.get(row["id"], 0),
                }
            )
        return {
            "generated_at": self._iso(now),
            "infrastructure": {
                "summary": overview.get("summary", {}),
                "hosts": [
                    {
                        "host_id": host["host_id"],
                        "name": host["name"],
                        "location": host["location"],
                        "status": host["status"],
                        "agent_version": host.get("agent_version"),
                        "last_seen": host.get("last_seen"),
                        "cpu_model": host.get("cpu_model"),
                        "cpu_threads": host.get("cpu_threads"),
                        "memory_total_mb": host.get("memory_total_mb"),
                        "usable_vcpus": host.get("usable_vcpus"),
                        "usable_memory_mb": host.get("usable_memory_mb"),
                        "storage": host.get("storage", {}),
                    }
                    for host in overview.get("hosts", [])
                ],
                "gpus": [
                    {
                        "uuid": gpu["uuid"],
                        "host_id": gpu["host_id"],
                        "model": gpu["model"],
                        "vram_mb": gpu["vram_mb"],
                        "vram_used_mb": gpu.get("vram_used_mb"),
                        "gpu_utilization_percent": gpu.get(
                            "gpu_utilization_percent"
                        ),
                        "state": gpu["state"],
                        "commercial_qualified": gpu["commercial_qualified"],
                        "qualification_reason": gpu.get(
                            "qualification_reason"
                        ),
                        "health_status": gpu["health_status"],
                        "temperature_c": gpu.get("temperature_c"),
                        "power_draw_w": gpu.get("power_draw_w"),
                        "instance_id": gpu.get("instance_id"),
                        "orphaned_local_claim": gpu.get(
                            "orphaned_local_claim"
                        ),
                    }
                    for gpu in overview.get("gpus", [])
                ],
                "infrastructure_events": overview.get("events", [])[:200],
                "operations": operations,
            },
            "customers": customers,
            "instances": admin_instances,
            "pricing": [
                {
                    "model": row["model"],
                    **self._pricing_public(row),
                    "active": bool(row["active"]),
                    "updated_at": self._iso(row["updated_at"]),
                }
                for row in pricing
            ],
            "templates": [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "image": row["image"],
                    "qualification": row["qualification"],
                    "qualified_hosts": json.loads(
                        row["qualified_hosts_json"] or "[]"
                    ),
                    "min_gpu_count": row["min_gpu_count"],
                    "max_gpu_count": row["max_gpu_count"],
                    "qualification_note": row["qualification_note"],
                    "active": bool(row["active"]),
                }
                for row in templates
            ],
            "security_events": [
                {
                    "id": row["id"],
                    "actor_user_id": row["actor_user_id"],
                    "actor_role": row["actor_role"],
                    "action": row["action"],
                    "target_type": row["target_type"],
                    "target_id": row["target_id"],
                    "outcome": row["outcome"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                    "created_at": self._iso(row["created_at"]),
                }
                for row in audits
            ],
            "launch_state": {
                "public_access": False,
                "public_launch_blocked": True,
                "blockers": list(self.config.get("launch_blockers") or []),
            },
        }

    def admin_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        return self._admin_overview_data()

    def admin_update_account(
        self,
        auth: dict[str, Any],
        user_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        status = str(payload.get("status") or "").upper()
        if status not in {"PENDING", "APPROVED", "SUSPENDED", "REJECTED"}:
            raise ServiceError(
                400, "INVALID_STATUS", "Choose a valid account status"
            )
        reason = str(payload.get("reason") or "").strip()
        if status in {"SUSPENDED", "REJECTED"} and len(reason) < 3:
            raise ServiceError(
                400,
                "REASON_REQUIRED",
                "A reason is required for suspension or rejection",
            )
        if user_id == actor["id"] and status != "APPROVED":
            raise ServiceError(
                409,
                "SELF_LOCKOUT",
                "An administrator cannot suspend or reject their own account",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                target = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                if target is None:
                    raise ServiceError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                if target["role"] == "admin" and status != "APPROVED":
                    other_admins = connection.execute(
                        """
                        SELECT count(*) FROM users
                        WHERE role = 'admin' AND status = 'APPROVED' AND id != ?
                        """,
                        (user_id,),
                    ).fetchone()[0]
                    if other_admins == 0:
                        raise ServiceError(
                            409,
                            "LAST_ADMIN",
                            "The last approved administrator cannot be disabled",
                        )
                approved_at = target["approved_at"]
                approved_by = target["approved_by"]
                email_verified = target["email_verified"]
                suspended_at = target["suspended_at"]
                suspension_reason = target["suspension_reason"]
                if status == "APPROVED":
                    approved_at = approved_at or now
                    approved_by = approved_by or actor["id"]
                    email_verified = 1
                    suspended_at = None
                    suspension_reason = None
                elif status == "SUSPENDED":
                    suspended_at = now
                    suspension_reason = reason
                connection.execute(
                    """
                    UPDATE users
                    SET status = ?, approved_at = ?, approved_by = ?,
                        email_verified = ?, suspended_at = ?,
                        suspension_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        approved_at,
                        approved_by,
                        email_verified,
                        suspended_at,
                        suspension_reason,
                        now,
                        user_id,
                    ),
                )
                if status in {"SUSPENDED", "REJECTED"}:
                    connection.execute(
                        """
                        UPDATE sessions SET revoked_at = ?
                        WHERE user_id = ? AND revoked_at IS NULL
                        """,
                        (now, user_id),
                    )
                self._audit(
                    connection,
                    "admin.account_status",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="account",
                    target_id=user_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "previous_status": target["status"],
                        "status": status,
                        "reason": reason,
                    },
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                balance = self._balance(connection, user_id)
                return self._user_public(updated, balance)
        finally:
            connection.close()

    def admin_create_invite(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        email_value = payload.get("email")
        try:
            email = normalize_email(email_value) if email_value else None
        except ValidationError as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        try:
            ttl_hours = max(1, min(int(payload.get("ttl_hours", 24)), 168))
        except (TypeError, ValueError):
            ttl_hours = 24
        code = "inv_" + new_token(24)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        token_hash(code),
                        email,
                        actor["id"],
                        now,
                        now + ttl_hours * 3600,
                    ),
                )
                self._audit(
                    connection,
                    "admin.invite_created",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invite",
                    target_id=token_hash(code)[:16],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "email": email,
                        "ttl_hours": ttl_hours,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "invite_code": code,
            "email": email,
            "expires_at": self._iso(now + ttl_hours * 3600),
            "notice": "Share this one-time internal invitation through a secure channel.",
        }

    def admin_update_pricing(
        self,
        auth: dict[str, Any],
        model: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        fields = {
            "gpu_hour_usd": payload.get("gpu_hour_usd"),
            "vcpu_hour_usd": payload.get("vcpu_hour_usd"),
            "memory_gb_hour_usd": payload.get("memory_gb_hour_usd"),
            "storage_gb_hour_usd": payload.get("storage_gb_hour_usd"),
        }
        try:
            clean = {key: round(float(value), 6) for key, value in fields.items()}
        except (TypeError, ValueError) as error:
            raise ServiceError(
                400, "INVALID_PRICING", "All pricing values must be numeric"
            ) from error
        if any(value < 0 or value > 100 for value in clean.values()):
            raise ServiceError(
                400,
                "INVALID_PRICING",
                "Test prices must be between $0 and $100 per unit-hour",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                previous = connection.execute(
                    "SELECT * FROM pricing WHERE model = ?", (model,)
                ).fetchone()
                if previous is None:
                    raise ServiceError(
                        404, "PRICING_NOT_FOUND", "GPU pricing model not found"
                    )
                connection.execute(
                    """
                    UPDATE pricing
                    SET gpu_hour_usd = ?, vcpu_hour_usd = ?,
                        memory_gb_hour_usd = ?, storage_gb_hour_usd = ?,
                        updated_at = ?, updated_by = ?
                    WHERE model = ?
                    """,
                    (
                        clean["gpu_hour_usd"],
                        clean["vcpu_hour_usd"],
                        clean["memory_gb_hour_usd"],
                        clean["storage_gb_hour_usd"],
                        now,
                        actor["id"],
                        model,
                    ),
                )
                previous_public = self._pricing_public(previous)
                connection.execute(
                    """
                    INSERT INTO pricing_events(
                        model, previous_json, new_json, actor_user_id, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        model,
                        json.dumps(previous_public, sort_keys=True),
                        json.dumps(clean, sort_keys=True),
                        actor["id"],
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "admin.pricing_updated",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="pricing",
                    target_id=model,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"previous": previous_public, "new": clean},
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM pricing WHERE model = ?", (model,)
                ).fetchone()
                return {
                    "model": model,
                    **self._pricing_public(updated),
                    "updated_at": self._iso(now),
                }
        finally:
            connection.close()

    def admin_toggle_template(
        self,
        auth: dict[str, Any],
        template_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        active = payload.get("active")
        if not isinstance(active, bool):
            raise ServiceError(400, "INVALID_INPUT", "active must be boolean")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM templates WHERE id = ?", (template_id,)
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        404, "TEMPLATE_NOT_FOUND", "Template not found"
                    )
                if active and row["qualification"] != "internal-qualified":
                    raise ServiceError(
                        409,
                        "TEMPLATE_NOT_QUALIFIED",
                        "A pending template cannot be enabled by configuration alone",
                    )
                connection.execute(
                    "UPDATE templates SET active = ?, updated_at = ? WHERE id = ?",
                    (1 if active else 0, now, template_id),
                )
                self._audit(
                    connection,
                    "admin.template_toggled",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="template",
                    target_id=template_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"active": active},
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM templates WHERE id = ?", (template_id,)
                ).fetchone()
                return {
                    "id": updated["id"],
                    "active": bool(updated["active"]),
                    "qualification": updated["qualification"],
                }
        finally:
            connection.close()

    def admin_adjust_credit(
        self,
        auth: dict[str, Any],
        user_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        try:
            amount = round(float(payload.get("amount_usd")), 2)
        except (TypeError, ValueError) as error:
            raise ServiceError(
                400, "INVALID_AMOUNT", "Credit amount must be numeric"
            ) from error
        reason = str(payload.get("reason") or "").strip()
        if amount == 0 or abs(amount) > 1000:
            raise ServiceError(
                400,
                "INVALID_AMOUNT",
                "Adjustment must be nonzero and at most $1000",
            )
        if len(reason) < 3 or len(reason) > 240:
            raise ServiceError(
                400, "REASON_REQUIRED", "Enter a clear credit adjustment reason"
            )
        now = self._now()
        entry_id = f"adj-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                target = connection.execute(
                    "SELECT id FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                if target is None:
                    raise ServiceError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                connection.execute(
                    """
                    INSERT INTO billing_entries(
                        id, user_id, kind, amount_usd, description,
                        metadata_json, simulated, created_at
                    ) VALUES (?, ?, 'ADJUSTMENT', ?, ?, ?, 1, ?)
                    """,
                    (
                        entry_id,
                        user_id,
                        amount,
                        "Administrator simulated credit adjustment",
                        json.dumps({"reason": reason}, sort_keys=True),
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO credit_accounts(user_id, balance_usd, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        balance_usd = balance_usd + excluded.balance_usd,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, amount, now),
                )
                self._audit(
                    connection,
                    "admin.credit_adjusted",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="account",
                    target_id=user_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"amount_usd": amount, "reason": reason},
                    now=now,
                )
                balance = self._balance(connection, user_id)
        finally:
            connection.close()
        return {
            "user_id": user_id,
            "entry_id": entry_id,
            "amount_usd": amount,
            "balance_usd": round(balance, 6),
            "simulated": True,
        }

    def admin_transition_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        action: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if action not in {"stop", "start", "terminate"}:
            raise ServiceError(400, "INVALID_ACTION", "Unsupported action")
        if str(payload.get("confirm_instance_id") or "") != deployment_id:
            raise ServiceError(
                400,
                "CONFIRMATION_REQUIRED",
                "Type the exact instance ID to confirm this infrastructure action",
            )
        connection = self._connection()
        try:
            row = connection.execute(
                "SELECT * FROM deployments WHERE id = ?", (deployment_id,)
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise ServiceError(404, "INSTANCE_NOT_FOUND", "Instance not found")
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_PROVISIONED", "Instance has no scheduler identity"
            )
        try:
            accepted = self.infra.transition(row["infra_instance_id"], action)
        except InfraError as error:
            raise ServiceError(503, "ACTION_FAILED", str(error)) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET status = ?, updated_at = ? WHERE id = ?",
                    (
                        accepted.get("status") or row["status"],
                        now,
                        deployment_id,
                    ),
                )
                self._audit(
                    connection,
                    f"admin.instance_{action}",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "customer_id": row["user_id"],
                        "confirmed_instance_id": deployment_id,
                        "action": action,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "id": deployment_id,
            "action": action,
            "accepted_status": accepted.get("status"),
            "audit_created": True,
        }

    def background_tick(self) -> None:
        if not self._background_lock.acquire(blocking=False):
            return
        try:
            overview = self._overview()
            try:
                usage = self.infra.usage()
                self._sync_usage_and_ledger(usage)
            except InfraError:
                usage = None
            now = self._now()
            live_by_id = {
                item["id"]: item for item in overview.get("instances", [])
            }
            connection = self._connection()
            try:
                rows = connection.execute(
                    """
                    SELECT * FROM deployments
                    WHERE infra_instance_id IS NOT NULL
                      AND status NOT IN ('TERMINATED', 'FAILED')
                    """
                ).fetchall()
                with self.database.transaction(connection):
                    for row in rows:
                        live = live_by_id.get(row["infra_instance_id"])
                        if live is not None:
                            self._persist_live_status(connection, row, live, now)
                jobs = connection.execute(
                    """
                    SELECT r.*, d.infra_instance_id
                    FROM restart_jobs r
                    JOIN deployments d ON d.id = r.deployment_id
                    WHERE r.state IN ('WAITING_STOP', 'START_REQUESTED')
                    """
                ).fetchall()
            finally:
                connection.close()
            for job in jobs:
                live = live_by_id.get(job["infra_instance_id"])
                if live is None:
                    continue
                if job["state"] == "WAITING_STOP" and live.get("status") == "STOPPED":
                    try:
                        self.infra.transition(job["infra_instance_id"], "start")
                    except InfraError as error:
                        connection = self._connection()
                        try:
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'FAILED', error = ?, updated_at = ?
                                WHERE id = ?
                                """,
                                (str(error), self._now(), job["id"]),
                            )
                        finally:
                            connection.close()
                    else:
                        connection = self._connection()
                        try:
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'START_REQUESTED', updated_at = ?
                                WHERE id = ?
                                """,
                                (self._now(), job["id"]),
                            )
                        finally:
                            connection.close()
                elif (
                    job["state"] == "START_REQUESTED"
                    and live.get("status") == "READY"
                ):
                    connection = self._connection()
                    try:
                        connection.execute(
                            """
                            UPDATE restart_jobs
                            SET state = 'COMPLETED', updated_at = ?
                            WHERE id = ?
                            """,
                            (self._now(), job["id"]),
                        )
                    finally:
                        connection.close()
                elif live.get("status") in {"FAILED", "TERMINATED"}:
                    connection = self._connection()
                    try:
                        connection.execute(
                            """
                            UPDATE restart_jobs
                            SET state = 'FAILED', error = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                f"Instance entered {live.get('status')}",
                                self._now(),
                                job["id"],
                            ),
                        )
                    finally:
                        connection.close()
            if self.config.get("balance_enforcement", True):
                self._enforce_simulated_balances()
        finally:
            self._background_lock.release()

    def _enforce_simulated_balances(self) -> None:
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT d.id, d.user_id, d.infra_instance_id,
                       COALESCE(c.balance_usd, 0) AS balance_usd,
                       COALESCE((
                           SELECT SUM(s.cost_usd) FROM usage_snapshots s
                           WHERE s.deployment_id = d.id AND s.stopped_at IS NULL
                       ), 0) AS open_cost
                FROM deployments d
                LEFT JOIN credit_accounts c ON c.user_id = d.user_id
                WHERE d.status = 'READY' AND d.infra_instance_id IS NOT NULL
                """
            ).fetchall()
        finally:
            connection.close()
        for row in rows:
            if float(row["balance_usd"]) - float(row["open_cost"]) > 0:
                continue
            try:
                self.infra.transition(row["infra_instance_id"], "stop")
            except InfraError:
                continue
            now = self._now()
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE deployments
                        SET status = 'STOPPING',
                            status_reason = 'simulated_balance_exhausted',
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now, row["id"]),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployment_events(
                            deployment_id, kind, message, created_at
                        ) VALUES (?, 'balance_exhausted_stop', ?, ?)
                        """,
                        (
                            row["id"],
                            (
                                "Simulated test balance was exhausted; the "
                                "workload was stopped while resources and data "
                                "remain reserved."
                            ),
                            now,
                        ),
                    )
                    self._audit(
                        connection,
                        "billing.balance_exhausted_stop",
                        actor_user_id=row["user_id"],
                        actor_role="customer",
                        target_type="deployment",
                        target_id=row["id"],
                        detail={"simulated": True, "action": "stop"},
                        now=now,
                    )
            finally:
                connection.close()

    def create_user_direct(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        role: str = "customer",
        status: str = "PENDING",
        email_verified: bool = False,
    ) -> dict[str, Any]:
        clean_email = normalize_email(email)
        clean_name = validate_display_name(display_name)
        clean_password = validate_password(password)
        if role not in {"customer", "admin"}:
            raise ValueError("role must be customer or admin")
        if status not in {"PENDING", "APPROVED", "SUSPENDED", "REJECTED"}:
            raise ValueError("invalid account status")
        now = self._now()
        user_id = f"usr-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, created_at, updated_at, approved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        clean_email,
                        clean_name,
                        hash_password(clean_password),
                        role,
                        status,
                        1 if email_verified or status == "APPROVED" else 0,
                        now,
                        now,
                        now if status == "APPROVED" else None,
                    ),
                )
                connection.execute(
                    "INSERT INTO credit_accounts(user_id, balance_usd, updated_at) VALUES (?, 0, ?)",
                    (user_id, now),
                )
                self._audit(
                    connection,
                    "operator.account_created",
                    actor_role="operator",
                    target_type="account",
                    target_id=user_id,
                    detail={"role": role, "status": status},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                return self._user_public(
                    row, 0.0
                )
        finally:
            connection.close()

    def issue_invite_direct(
        self,
        *,
        created_by: str,
        email: str | None = None,
        ttl_hours: int = 24,
    ) -> dict[str, Any]:
        clean_email = normalize_email(email) if email else None
        ttl_hours = max(1, min(int(ttl_hours), 168))
        code = "inv_" + new_token(24)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                creator = connection.execute(
                    "SELECT id FROM users WHERE id = ?", (created_by,)
                ).fetchone()
                if creator is None:
                    raise ServiceError(
                        404, "ADMIN_NOT_FOUND", "Invite creator was not found"
                    )
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        token_hash(code),
                        clean_email,
                        created_by,
                        now,
                        now + ttl_hours * 3600,
                    ),
                )
                self._audit(
                    connection,
                    "operator.invite_created",
                    actor_user_id=created_by,
                    actor_role="operator",
                    target_type="invite",
                    target_id=token_hash(code)[:16],
                    detail={"email": clean_email},
                    now=now,
                )
        finally:
            connection.close()
        return {"invite_code": code, "email": clean_email, "expires_at": self._iso(now + ttl_hours * 3600)}

    def issue_account_token_direct(
        self, *, email: str, purpose: str
    ) -> dict[str, Any]:
        if purpose not in {"verify_email", "reset_password"}:
            raise ValueError("unsupported token purpose")
        clean_email = normalize_email(email)
        token = new_token()
        now = self._now()
        ttl = 3600 if purpose == "reset_password" else 86_400
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                user = connection.execute(
                    "SELECT id FROM users WHERE email = ?", (clean_email,)
                ).fetchone()
                if user is None:
                    raise ServiceError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                connection.execute(
                    """
                    INSERT INTO account_tokens(
                        token_hash, user_id, purpose, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (token_hash(token), user["id"], purpose, now, now + ttl),
                )
                self._audit(
                    connection,
                    f"operator.{purpose}_token",
                    target_type="account",
                    target_id=user["id"],
                    actor_role="operator",
                    now=now,
                )
        finally:
            connection.close()
        return {"token": token, "purpose": purpose, "expires_at": self._iso(now + ttl)}
