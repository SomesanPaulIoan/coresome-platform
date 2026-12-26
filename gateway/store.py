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

    def storyboard_sessions(self, source: dict[str, Any]) -> list[dict[str, Any]]:
        """Find established Ollama browser sessions for the same account login."""
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM browser_sessions
                WHERE user_id = ? AND session_hash = ? AND origin_role = 'jupyter'
                  AND tool = 'jupyter' AND application_kind = 'ollama'
                  AND revoked_at IS NULL AND expires_at > ?
                  AND infra_instance_id <> ?
                ORDER BY last_seen_at DESC, id
                LIMIT 32
                """,
                (source["user_id"], source["session_hash"], self._now(), source["infra_instance_id"]),
            ).fetchall()
            return list({row["deployment_id"]: dict(row) for row in reversed(rows)}.values())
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

    def create_public_ssh_grant(
        self,
        payload: dict[str, Any],
        *,
        ttl_s: int,
        ip_hash: str,
    ) -> tuple[str, dict[str, Any]]:
        token = secrets.token_urlsafe(32)
        grant_id = f"pssh-{uuid.uuid4()}"
        now = self._now()
        expires_at = now + max(10, min(int(ttl_s), 120))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO public_ssh_grants(
                        id, token_hash, route_username, key_type,
                        key_base64, key_fingerprint, user_id, deployment_id,
                        infra_instance_id, key_id, ip_hash, created_at,
                        expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        grant_id,
                        token_hash(token),
                        payload["route_username"],
                        payload["key_type"],
                        payload["key_base64"],
                        payload["key_fingerprint"],
                        payload["user_id"],
                        payload["deployment_id"],
                        payload["infra_instance_id"],
                        payload["key_id"],
                        ip_hash,
                        now,
                        expires_at,
                    ),
                )
        finally:
            connection.close()
        return token, {"id": grant_id, "expires_at": expires_at}

    def consume_public_ssh_grant(self, token: str) -> dict[str, Any] | None:
        if not token or len(token) > 256:
            return None
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT * FROM public_ssh_grants
                    WHERE token_hash = ? AND revoked_at IS NULL
                    """,
                    (token_hash(token),),
                ).fetchone()
                if row is None:
                    return None
                if row["consumed_at"] is not None:
                    self._audit(
                        connection,
                        "public_ssh.grant_replayed",
                        actor_user_id=row["user_id"],
                        target_type="deployment",
                        target_id=row["deployment_id"],
                        outcome="denied",
                        ip_hash=row["ip_hash"],
                        detail={"reason": "replayed"},
                        now=now,
                    )
                    return None
                if float(row["expires_at"]) <= now:
                    connection.execute(
                        """
                        UPDATE public_ssh_grants
                        SET revoked_at = ?, revoke_reason = 'expired'
                        WHERE id = ? AND revoked_at IS NULL
                        """,
                        (now, row["id"]),
                    )
                    return None
                connection.execute(
                    """
                    UPDATE public_ssh_grants SET consumed_at = ?
                    WHERE id = ? AND consumed_at IS NULL
                    """,
                    (now, row["id"]),
                )
                return dict(row)
        finally:
            connection.close()

    def create_public_ssh_lease(
        self,
        grant: dict[str, Any],
        *,
        access_id: str,
        expires_at: float,
    ) -> dict[str, Any]:
        lease_id = f"psl-{uuid.uuid4()}"
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO public_ssh_leases(
                        id, grant_id, access_id, route_username,
                        key_fingerprint, user_id, deployment_id,
                        infra_instance_id, key_id, ip_hash, created_at,
                        expires_at, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lease_id,
                        grant["id"],
                        access_id,
                        grant["route_username"],
                        grant["key_fingerprint"],
                        grant["user_id"],
                        grant["deployment_id"],
                        grant["infra_instance_id"],
                        grant["key_id"],
                        grant["ip_hash"],
                        now,
                        expires_at,
                        now,
                    ),
                )
        finally:
            connection.close()
        return {
            "id": lease_id,
            "access_id": access_id,
            "expires_at": expires_at,
        }

    def public_ssh_lease(self, lease_id: str) -> dict[str, Any] | None:
        if not lease_id or len(lease_id) > 128:
            return None
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT l.*, g.key_type, g.key_base64
                FROM public_ssh_leases l
                JOIN public_ssh_grants g ON g.id = l.grant_id
                WHERE l.id = ?
                """,
                (lease_id,),
            ).fetchone()
            return dict(row) if row is not None else None
        finally:
            connection.close()

    def touch_public_ssh_lease(self, lease_id: str) -> None:
        connection = self.database.connect()
        try:
            connection.execute(
                """
                UPDATE public_ssh_leases
                SET last_seen_at = ?
                WHERE id = ? AND revoked_at IS NULL AND closed_at IS NULL
                """,
                (self._now(), lease_id),
            )
        finally:
            connection.close()

    def close_public_ssh_lease(self, lease_id: str) -> str | None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT access_id FROM public_ssh_leases
                    WHERE id = ? AND closed_at IS NULL
                    """,
                    (lease_id,),
                ).fetchone()
                connection.execute(
                    """
                    UPDATE public_ssh_leases
                    SET closed_at = COALESCE(closed_at, ?)
                    WHERE id = ?
                    """,
                    (now, lease_id),
                )
                return str(row["access_id"]) if row is not None else None
        finally:
            connection.close()

    def revoke_public_ssh_lease(
        self, lease_id: str, reason: str
    ) -> str | None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT access_id, user_id, deployment_id, ip_hash
                    FROM public_ssh_leases
                    WHERE id = ? AND revoked_at IS NULL
                    """,
                    (lease_id,),
                ).fetchone()
                if row is None:
                    return None
                connection.execute(
                    """
                    UPDATE public_ssh_leases
                    SET revoked_at = ?, revoke_reason = ?
                    WHERE id = ? AND revoked_at IS NULL
                    """,
                    (now, reason[:200], lease_id),
                )
                self._audit(
                    connection,
                    "public_ssh.session_revoked",
                    actor_user_id=row["user_id"],
                    target_type="deployment",
                    target_id=row["deployment_id"],
                    outcome="success",
                    ip_hash=row["ip_hash"],
                    detail={"lease_id": lease_id, "reason": reason[:120]},
                    now=now,
                )
                return str(row["access_id"])
        finally:
            connection.close()

    def public_ssh_rate_allowed(
        self,
        *,
        ip_hash: str,
        route_username: str,
        ip_limit: int,
        route_limit: int,
        window_s: int,
    ) -> bool:
        now = self._now()
        cutoff = now - max(10, int(window_s))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                ip_count = int(
                    connection.execute(
                        """
                        SELECT count(*) FROM public_ssh_rate_limits
                        WHERE ip_hash = ? AND created_at > ?
                        """,
                        (ip_hash, cutoff),
                    ).fetchone()[0]
                )
                route_count = int(
                    connection.execute(
                        """
                        SELECT count(*) FROM public_ssh_rate_limits
                        WHERE route_username = ? AND created_at > ?
                        """,
                        (route_username, cutoff),
                    ).fetchone()[0]
                )
                allowed = ip_count < int(ip_limit) and route_count < int(route_limit)
                if allowed:
                    connection.execute(
                        """
                        INSERT INTO public_ssh_rate_limits(
                            ip_hash, route_username, outcome, created_at
                        ) VALUES (?, ?, 'attempt', ?)
                        """,
                        (ip_hash, route_username, now),
                    )
                return allowed
        finally:
            connection.close()

    def revoke_public_ssh_scope(
        self,
        *,
        reason: str,
        user_id: str | None = None,
        deployment_id: str | None = None,
        key_fingerprint: str | None = None,
        ip_hash: str = "",
    ) -> tuple[list[str], int]:
        clauses: list[str] = []
        values: list[Any] = []
        if user_id:
            clauses.append("user_id = ?")
            values.append(user_id)
        if deployment_id:
            clauses.append("deployment_id = ?")
            values.append(deployment_id)
        if key_fingerprint:
            clauses.append("key_fingerprint = ?")
            values.append(key_fingerprint)
        if not clauses:
            return [], 0
        where = " AND ".join(clauses)
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                lease_rows = connection.execute(
                    f"""
                    SELECT id, access_id, user_id, deployment_id
                    FROM public_ssh_leases
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    values,
                ).fetchall()
                grant_count = connection.execute(
                    f"""
                    UPDATE public_ssh_grants
                    SET revoked_at = COALESCE(revoked_at, ?),
                        revoke_reason = COALESCE(revoke_reason, ?)
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    [now, reason[:200], *values],
                ).rowcount
                connection.execute(
                    f"""
                    UPDATE public_ssh_leases
                    SET revoked_at = COALESCE(revoked_at, ?),
                        revoke_reason = COALESCE(revoke_reason, ?)
                    WHERE {where} AND revoked_at IS NULL
                    """,
                    [now, reason[:200], *values],
                )
                for row in lease_rows:
                    self._audit(
                        connection,
                        "public_ssh.session_revoked",
                        actor_user_id=row["user_id"],
                        target_type="deployment",
                        target_id=row["deployment_id"],
                        outcome="success",
                        ip_hash=ip_hash,
                        detail={
                            "lease_id": row["id"],
                            "reason": reason[:120],
                        },
                        now=now,
                    )
                return (
                    [str(row["access_id"]) for row in lease_rows],
                    grant_count + len(lease_rows),
                )
        finally:
            connection.close()

    def cleanup_public_ssh(self, idle_timeout_s: int) -> dict[str, Any]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                grants = connection.execute(
                    """
                    UPDATE public_ssh_grants
                    SET revoked_at = ?, revoke_reason = 'expired'
                    WHERE revoked_at IS NULL AND consumed_at IS NULL
                      AND expires_at <= ?
                    """,
                    (now, now),
                ).rowcount
                stale = connection.execute(
                    """
                    SELECT id, access_id FROM public_ssh_leases
                    WHERE revoked_at IS NULL AND closed_at IS NULL
                      AND (
                        expires_at <= ?
                        OR last_seen_at <= ?
                      )
                    """,
                    (now, now - max(10, int(idle_timeout_s))),
                ).fetchall()
                if stale:
                    ids = [str(row["id"]) for row in stale]
                    placeholders = ",".join("?" for _ in ids)
                    connection.execute(
                        f"""
                        UPDATE public_ssh_leases
                        SET revoked_at = ?, revoke_reason = 'lease_inactive'
                        WHERE id IN ({placeholders}) AND revoked_at IS NULL
                        """,
                        [now, *ids],
                    )
                connection.execute(
                    "DELETE FROM public_ssh_rate_limits WHERE created_at < ?",
                    (now - 3600,),
                )
                return {
                    "grants": grants,
                    "leases": [str(row["access_id"]) for row in stale],
                }
        finally:
            connection.close()

    def active_public_ssh_access_ids(self) -> list[str]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT access_id FROM public_ssh_leases
                WHERE revoked_at IS NULL AND closed_at IS NULL
                """
            ).fetchall()
            return [str(row["access_id"]) for row in rows]
        finally:
            connection.close()

    def revoke_all_public_ssh_leases(self, reason: str) -> list[str]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT access_id FROM public_ssh_leases
                    WHERE revoked_at IS NULL AND closed_at IS NULL
                    """
                ).fetchall()
                connection.execute(
                    """
                    UPDATE public_ssh_leases
                    SET revoked_at = COALESCE(revoked_at, ?),
                        revoke_reason = COALESCE(revoke_reason, ?)
                    WHERE revoked_at IS NULL
                    """,
                    (now, reason[:200]),
                )
                connection.execute(
                    """
                    UPDATE public_ssh_grants
                    SET revoked_at = COALESCE(revoked_at, ?),
                        revoke_reason = COALESCE(revoke_reason, ?)
                    WHERE revoked_at IS NULL
                    """,
                    (now, reason[:200]),
                )
                return [str(row["access_id"]) for row in rows]
        finally:
            connection.close()
