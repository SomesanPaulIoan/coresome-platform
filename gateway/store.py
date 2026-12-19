from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from typing import Any

from coresome.database import Database


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class GatewayStore:
    def __init__(self, database_path: str, migrations_dir: str) -> None:
        self.database = Database(database_path, migrations_dir)
        self.database.migrate()

    @staticmethod
    def _now() -> float:
        return time.time()

    @staticmethod
    def _audit(
        connection,
        action: str,
        *,
        actor_user_id: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        ip_hash: str = "",
        detail: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO gateway_audit(
                actor_user_id, action, target_type, target_id, outcome,
                ip_hash, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_user_id,
                action,
                target_type,
                target_id,
                outcome,
                ip_hash,
                json.dumps(detail or {}, sort_keys=True),
                now or time.time(),
            ),
        )

    def create_grant(
        self,
        payload: dict[str, Any],
        *,
        origin_role: str,
        connect_ttl_s: int,
        ip_hash: str = "",
    ) -> tuple[str, dict[str, Any]]:
        code = secrets.token_urlsafe(32)
        grant_id = f"grant-{uuid.uuid4()}"
        now = self._now()
        connect_expires_at = now + max(30, min(int(connect_ttl_s), 120))
        session_expires_at = float(payload["expires_at"])
        if session_expires_at <= now + 30 or session_expires_at > now + 28_800:
            raise ValueError("workspace session expiry is out of range")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO access_grants(
                        id, code_hash, authorization_id, user_id,
                        session_hash, deployment_id, infra_instance_id,
                        workspace_path_id, tool, origin_role, application_kind,
                        created_at, connect_expires_at, session_expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        grant_id,
                        token_hash(code),
                        payload["authorization_id"],
                        payload["user_id"],
                        payload["session_hash"],
                        payload["deployment_id"],
                        payload["infra_instance_id"],
                        payload["workspace_path_id"],
                        payload["tool"],
                        origin_role,
                        payload.get("application_kind"),
                        now,
                        connect_expires_at,
                        session_expires_at,
                    ),
                )
                self._audit(
                    connection,
                    "workspace.grant_created",
                    actor_user_id=str(payload["user_id"]),
                    target_type="deployment",
                    target_id=str(payload["deployment_id"]),
                    ip_hash=ip_hash,
                    detail={
                        "authorization_id": payload["authorization_id"],
                        "tool": payload["tool"],
                        "application_kind": payload.get("application_kind"),
                    },
                    now=now,
                )
        finally:
            connection.close()
        return code, {
            "id": grant_id,
            "expires_at": connect_expires_at,
            "session_expires_at": session_expires_at,
        }

    def consume_grant(
        self,
        code: str,
        *,
        origin_role: str,
        session_max_s: int,
        ip_hash: str = "",
    ) -> dict[str, Any]:
        now = self._now()
        code_digest = token_hash(code)
        session_id = f"ws-{uuid.uuid4()}"
        browser_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                grant = connection.execute(
                    """
                    SELECT * FROM access_grants
                    WHERE code_hash = ? AND revoked_at IS NULL
                    """,
                    (code_digest,),
                ).fetchone()
                if grant is None:
                    self._audit(
                        connection,
                        "workspace.grant_consumed",
                        outcome="denied",
                        ip_hash=ip_hash,
                        detail={"reason": "unknown_grant"},
                        now=now,
                    )
                    raise LookupError("unknown_grant")
                if grant["consumed_at"] is not None:
                    self._audit(
                        connection,
                        "workspace.grant_consumed",
                        actor_user_id=grant["user_id"],
                        target_type="deployment",
                        target_id=grant["deployment_id"],
                        outcome="denied",
                        ip_hash=ip_hash,
                        detail={"reason": "replayed_grant"},
                        now=now,
                    )
                    raise LookupError("replayed_grant")
                if float(grant["connect_expires_at"]) <= now:
                    raise LookupError("expired_grant")
                if grant["origin_role"] != origin_role:
                    raise LookupError("wrong_origin")
                expires_at = min(
                    float(grant["session_expires_at"]),
                    now + max(300, min(int(session_max_s), 28_800)),
                )
                connection.execute(
                    """
                    UPDATE access_grants
                    SET consumed_at = ?
                    WHERE id = ? AND consumed_at IS NULL
                    """,
                    (now, grant["id"]),
                )
                connection.execute(
                    """
                    INSERT INTO browser_sessions(
                        id, token_hash, grant_id, authorization_id,
                        user_id, session_hash, deployment_id,
                        infra_instance_id, workspace_path_id, tool,
                        origin_role, application_kind, csrf_token,
                        created_at, expires_at, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        token_hash(browser_token),
                        grant["id"],
                        grant["authorization_id"],
                        grant["user_id"],
                        grant["session_hash"],
                        grant["deployment_id"],
                        grant["infra_instance_id"],
                        grant["workspace_path_id"],
                        grant["tool"],
                        grant["origin_role"],
                        grant["application_kind"],
                        csrf_token,
                        now,
                        expires_at,
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "workspace.grant_consumed",
                    actor_user_id=grant["user_id"],
                    target_type="deployment",
                    target_id=grant["deployment_id"],
                    ip_hash=ip_hash,
                    detail={
                        "session_id": session_id,
                        "tool": grant["tool"],
                    },
                    now=now,
                )
                return {
                    "id": session_id,
                    "browser_token": browser_token,
                    "csrf_token": csrf_token,
                    "authorization_id": grant["authorization_id"],
                    "user_id": grant["user_id"],
                    "session_hash": grant["session_hash"],
                    "deployment_id": grant["deployment_id"],
                    "infra_instance_id": grant["infra_instance_id"],
                    "workspace_path_id": grant["workspace_path_id"],
                    "tool": grant["tool"],
                    "application_kind": grant["application_kind"],
                    "origin_role": grant["origin_role"],
                    "expires_at": expires_at,
                }
        finally:
            connection.close()

    def authenticate_session(
        self, browser_token: str
    ) -> dict[str, Any] | None:
        if not browser_token or len(browser_token) > 256:
            return None
        now = self._now()
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT * FROM browser_sessions
                WHERE token_hash = ? AND revoked_at IS NULL
                """,
                (token_hash(browser_token),),
            ).fetchone()
            if row is None:
                return None
            if float(row["expires_at"]) <= now:
                connection.execute(
                    """
                    UPDATE browser_sessions
                    SET revoked_at = ?, revoke_reason = 'expired'
                    WHERE id = ? AND revoked_at IS NULL
                    """,
                    (now, row["id"]),
                )
                return None
            if now - float(row["last_seen_at"]) >= 30:
                connection.execute(
                    "UPDATE browser_sessions SET last_seen_at = ? WHERE id = ?",
                    (now, row["id"]),
                )
            return dict(row)
        finally:
            connection.close()

    def revoke_authorization(
        self,
        authorization_id: str,
        reason: str,
        *,
        ip_hash: str = "",
    ) -> list[str]:
        return self._revoke(
            reason=reason,
            clauses=["authorization_id = ?"],
            values=[authorization_id],
            ip_hash=ip_hash,
        )

    def revoke_authorizations(
        self,
        authorization_ids: list[str],
        reason: str,
        *,
        ip_hash: str = "",
    ) -> list[str]:
        ids = [value for value in authorization_ids if value]
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        return self._revoke(
            reason=reason,
            clauses=[f"authorization_id IN ({placeholders})"],
            values=ids,
            ip_hash=ip_hash,
        )

    def revoke_scope(
        self,
        *,
        reason: str,
        user_id: str | None = None,
        session_hash: str | None = None,
        deployment_id: str | None = None,
        ip_hash: str = "",
    ) -> list[str]:
        clauses: list[str] = []
        values: list[Any] = []
        if user_id:
            clauses.append("user_id = ?")
            values.append(user_id)
        if session_hash:
            clauses.append("session_hash = ?")
            values.append(session_hash)
        if deployment_id:
            clauses.append("deployment_id = ?")
            values.append(deployment_id)
        if not clauses:
            raise ValueError("revocation scope is required")
        return self._revoke(
            reason=reason,
            clauses=clauses,
            values=values,
            ip_hash=ip_hash,
        )

    def _revoke(
        self,
        *,
        reason: str,
        clauses: list[str],
        values: list[Any],
        ip_hash: str,
    ) -> list[str]:
        now = self._now()
        where = " AND ".join(clauses)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    f"""
                    SELECT id, user_id, deployment_id
                    FROM browser_sessions
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    values,
                ).fetchall()
                ids = [str(row["id"]) for row in rows]
                connection.execute(
                    f"""
                    UPDATE browser_sessions
                    SET revoked_at = ?, revoke_reason = ?
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    [now, reason[:200], *values],
                )
                connection.execute(
                    f"""
                    UPDATE access_grants
                    SET revoked_at = COALESCE(revoked_at, ?),
                        revoke_reason = COALESCE(revoke_reason, ?)
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    [now, reason[:200], *values],
                )
                for row in rows:
                    self._audit(
                        connection,
                        "workspace.session_revoked",
                        actor_user_id=row["user_id"],
                        target_type="deployment",
                        target_id=row["deployment_id"],
                        outcome="success",
                        ip_hash=ip_hash,
                        detail={
                            "session_id": row["id"],
                            "reason": reason[:120],
                        },
                        now=now,
                    )
                return ids
        finally:
            connection.close()

    def audit(
        self,
        action: str,
        *,
        actor_user_id: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        ip_hash: str = "",
        detail: dict[str, Any] | None = None,
    ) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    action,
                    actor_user_id=actor_user_id,
                    target_type=target_type,
                    target_id=target_id,
                    outcome=outcome,
                    ip_hash=ip_hash,
                    detail=detail,
                )
        finally:
            connection.close()

    def cleanup_expired(self) -> dict[str, int]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                grants = connection.execute(
                    """
                    UPDATE access_grants
                    SET revoked_at = ?, revoke_reason = 'connect_expired'
                    WHERE revoked_at IS NULL AND consumed_at IS NULL
                      AND connect_expires_at <= ?
                    """,
                    (now, now),
                ).rowcount
                sessions = connection.execute(
                    """
                    UPDATE browser_sessions
                    SET revoked_at = ?, revoke_reason = 'expired'
                    WHERE revoked_at IS NULL AND expires_at <= ?
                    """,
                    (now, now),
                ).rowcount
                return {"grants": grants, "sessions": sessions}
        finally:
            connection.close()
