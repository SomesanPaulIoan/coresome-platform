"""Customer key management and the gateway's narrow authorization contract."""

from __future__ import annotations

import json
import re
import uuid
from decimal import Decimal

from coresome.inference_profiles import inference_enabled_for, inference_origin, matched_profile
from .security import new_token, token_hash
from .service import ServiceError


def profile_for_deployment(row):
    contract = json.loads(row["qualification_json"] or "{}")
    if contract.get("managed_inference") is True:
        return matched_profile(row["model_id"], contract, row["gpu_count"])
    return None


class InferenceAccess:
    def __init__(self, service):
        self.service = service
        self.origin = inference_origin(service.config)

    def customer(self, auth, deployment_id, action, body, *, ip_hash="", user_agent=""):
        service = self.service
        user = service._require_user(auth, deploy=True)
        now = service._now()
        connection = service._connection()
        try:
            if action == "view":
                row = service._owned_deployment(connection, auth, deployment_id)
                return self._view(connection, row)
            with service.database.transaction(connection):
                row = service._owned_deployment(connection, auth, deployment_id)
                if not inference_enabled_for(service.config, user["id"], row["model_id"]) or profile_for_deployment(row) is None:
                    raise ServiceError(404, "INFERENCE_UNAVAILABLE", "API Access is unavailable for this instance.")
                if action != "revoke" and row["status"] in {"TERMINATING", "TERMINATED", "FAILED"}:
                    raise ServiceError(409, "INSTANCE_UNAVAILABLE", "This instance cannot enable API access.")
                connection.execute(
                    "INSERT INTO inference_access(deployment_id) VALUES (?) ON CONFLICT DO NOTHING",
                    (deployment_id,),
                )
                # A row lock serializes key limits and access changes on PostgreSQL.
                connection.execute(
                    "UPDATE inference_access SET enabled = enabled WHERE deployment_id = ?",
                    (deployment_id,),
                )
                detail = {}
                response = {}
                if action == "create":
                    response = self._create(connection, deployment_id, body, now)
                    detail = {"key_id": response["id"], "prefix": response["prefix"]}
                elif action == "settings":
                    enabled = body.get("enabled")
                    if type(enabled) is not bool:
                        raise ServiceError(400, "INVALID_INPUT", "Choose whether to enable API access.")
                    connection.execute(
                        "UPDATE inference_access SET enabled = ? WHERE deployment_id = ?",
                        (int(enabled), deployment_id),
                    )
                    detail = {"enabled": enabled}
                elif action == "revoke":
                    key_id = body["key_id"]
                    updated = connection.execute(
                        "UPDATE inference_keys SET revoked_at = COALESCE(revoked_at, ?) "
                        "WHERE deployment_id = ? AND id = ?", (now, deployment_id, key_id),
                    )
                    if updated.rowcount != 1:
                        raise ServiceError(404, "API_KEY_NOT_FOUND", "API key not found.")
                    detail = {"key_id": key_id}
                service._audit(
                    connection, f"inference.{action}", actor_user_id=user["id"],
                    actor_role=user["role"], target_type="deployment", target_id=deployment_id,
                    ip_hash=ip_hash, user_agent=user_agent, detail=detail, now=now,
                )
                return response or self._view(connection, row)
        finally:
            connection.close()

    def _create(self, connection, deployment_id, body, now):
        name = body.get("name")
        expires = body.get("expires_in_days")
        # Explicit zero days makes older services reject short keys on rollback.
        short = type(expires) is int and expires == 0 and type(body.get("expires_in_minutes")) is int and body["expires_in_minutes"] == 5
        if (not isinstance(name, str) or not re.fullmatch(r"[\w .()-]{1,60}", name.strip())
                or (not short and ("expires_in_minutes" in body
                    or (expires is not None and (type(expires) is not int or not 1 <= expires <= 365))))):
            raise ServiceError(400, "INVALID_INPUT", "Enter a key name and an optional expiration of five minutes or 1–365 days.")
        counts = connection.execute(
            "SELECT count(*), SUM(CASE WHEN revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?) "
            "THEN 1 ELSE 0 END) FROM inference_keys WHERE deployment_id = ?", (now, deployment_id),
        ).fetchone()
        if counts[0] >= 100 or (counts[1] or 0) >= 10:
            raise ServiceError(409, "API_KEY_LIMIT", "This instance has reached its API key limit.")
        key_id = str(uuid.uuid4())
        secret = "cs_inf_" + new_token(32)
        prefix = secret[:18]
        expiry = now + 300 if short else (now + expires * 86400 if expires else None)
        connection.execute(
            "INSERT INTO inference_keys(id, deployment_id, secret_hash, prefix, name, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", (key_id, deployment_id, token_hash(secret), prefix, name.strip(), now, expiry),
        )
        return {"id": key_id, "prefix": prefix, "secret": secret}

    def _view(self, connection, row):
        profile = (profile_for_deployment(row)
                   if inference_enabled_for(self.service.config, row["user_id"], row["model_id"]) else None)
        if not profile:
            return {"supported": False}
        deployment_id = row["id"]
        settings = connection.execute(
            "SELECT * FROM inference_access WHERE deployment_id = ?", (deployment_id,),
        ).fetchone()
        keys = connection.execute(
            "SELECT id, name, prefix, created_at, expires_at, last_used_at, revoked_at "
            "FROM inference_keys WHERE deployment_id = ? ORDER BY created_at DESC LIMIT 100",
            (deployment_id,),
        ).fetchall()
        activity = connection.execute(
            "SELECT finished_at, outcome, latency_ms, ttft_ms, input_tokens, output_tokens FROM inference_activity "
            "WHERE deployment_id = ? ORDER BY finished_at DESC LIMIT 16", (deployment_id,),
        ).fetchall()
        return {
            "supported": True, "short_expiry_minutes": 5, "enabled": bool(settings and settings["enabled"]),
            "status": row["status"], "base_url": f"{self.origin}/inference/{deployment_id}/v1",
            "model": profile.model, "context_tokens": profile.context, "max_output_tokens": profile.output_limit,
            "keys": [dict(key) for key in keys], "activity": [dict(item) for item in activity],
            "requests": settings["requests"] if settings else 0,
            "successful": settings["successful"] if settings else 0,
            "input_tokens": settings["input_tokens"] if settings and settings["token_samples"] else None,
            "output_tokens": settings["output_tokens"] if settings and settings["token_samples"] else None,
        }

    def authorize(self, body):
        deployment_id = body.get("deployment_id")
        digest = body.get("key_hash")
        if (not self.origin or not isinstance(deployment_id, str)
                or not re.fullmatch(r"dep-[0-9a-f-]{36}", deployment_id)
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            return {"status": 401}
        now = self.service._now()
        connection = self.service._connection()
        try:
            row = connection.execute(
                """SELECT d.*, k.id AS key_id, a.enabled, u.status AS account_status,
                          u.email_verified, u.closed_at, k.revoked_at, k.expires_at
                   FROM inference_keys k
                   JOIN inference_access a ON a.deployment_id = k.deployment_id
                   JOIN deployments d ON d.id = a.deployment_id
                   JOIN users u ON u.id = d.user_id
                   WHERE k.secret_hash = ? AND d.id = ?""", (digest, deployment_id),
            ).fetchone()
            if (not row or not inference_enabled_for(self.service.config, row["user_id"], row["model_id"])
                    or row["revoked_at"] is not None or row["status"] in {"TERMINATING", "TERMINATED"}
                    or (row["expires_at"] is not None and row["expires_at"] <= now)):
                return {"status": 401}
            if (not row["enabled"] or row["account_status"] != "APPROVED"
                    or not row["email_verified"] or row["closed_at"] is not None):
                return {"status": 403}
            profile = profile_for_deployment(row)
            if profile is None or row["status"] != "READY" or not row["infra_instance_id"]:
                return {"status": 409}
            if row["funding_mode"] == "REAL" and self.service.config.get("balance_enforcement", True):
                accrued = connection.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_snapshots "
                    "WHERE user_id = ? AND stopped_at IS NULL", (row["user_id"],),
                ).fetchone()[0]
                if self.service._available_funding_balance(connection, row["user_id"]) <= Decimal(str(accrued)):
                    return {"status": 402}
        finally:
            connection.close()
        if not self.service._live_instance_ready(row["infra_instance_id"], use_cache=False):
            return {"status": 409}
        return {
            "status": 200, "account_id": row["user_id"], "infra_id": row["infra_instance_id"],
            "key_id": row["key_id"], "profile_id": row["model_id"], "ready_at": row["ready_at"],
        }

    def record(self, body):
        key_id = body.get("key_id")
        deployment = body.get("deployment_id")
        result = body.get("outcome")
        latency = body.get("latency_ms")
        first = body.get("ttft_ms")
        tokens = (body.get("input_tokens"), body.get("output_tokens"))
        if (
            not isinstance(key_id, str) or not isinstance(deployment, str)
            or result not in ("success", "rejected", "timeout", "canceled", "unavailable")
            or type(latency) is not int or not 0 <= latency <= 360000
            or (first is not None and (type(first) is not int or not 0 <= first <= latency))
            or any(t is not None and (type(t) is not int or not 0 <= t <= 32768) for t in tokens)
        ):
            raise ServiceError(400, "INVALID_INPUT", "Invalid inference usage record.")
        now = self.service._now()
        connection = self.service._connection()
        try:
            with self.service.database.transaction(connection):
                connection.execute(
                    "UPDATE inference_access SET enabled = enabled WHERE deployment_id = ?",
                    (deployment,),
                )
                updated = connection.execute(
                    "UPDATE inference_keys SET last_used_at = ? WHERE id = ? AND deployment_id = ?",
                    (now, key_id, deployment),
                )
                if updated.rowcount != 1:
                    return {}
                connection.execute(
                    "UPDATE inference_access SET requests = requests + 1, successful = successful + ?, "
                    "input_tokens = input_tokens + ?, output_tokens = output_tokens + ?, "
                    "token_samples = token_samples + ? WHERE deployment_id = ?",
                    (int(result == "success"), tokens[0] or 0, tokens[1] or 0,
                     int(all(t is not None for t in tokens)), deployment),
                )
                connection.execute(
                    "INSERT INTO inference_activity VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(uuid.uuid4()), deployment, now, result, latency, first, *tokens),
                )
                connection.execute(
                    "DELETE FROM inference_activity WHERE deployment_id = ? AND id NOT IN "
                    "(SELECT id FROM inference_activity WHERE deployment_id = ? ORDER BY finished_at DESC, id LIMIT 64)",
                    (deployment, deployment),
                )
        finally:
            connection.close()
        return {}
