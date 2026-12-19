from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class GatewayError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)


class GatewayClient:
    """Narrow commercial-to-gateway service interface on loopback."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.base_url = str(config["base_url"]).rstrip("/")
        self.timeout = float(config.get("timeout_s", 8))
        token_path = config.get("client_token_file") or config.get(
            "service_token_file"
        )
        if not token_path:
            raise RuntimeError("gateway client token file is required")
        token = Path(str(token_path)).read_text(
            encoding="utf-8"
        ).strip()
        if len(token) < 32:
            raise RuntimeError("gateway service token is missing or too short")
        self.token = token

    def _request(
        self, method: str, path: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base_url + path,
            method=method,
            data=json.dumps(payload, sort_keys=True).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout
            ) as response:
                raw = response.read()
                value = json.loads(raw.decode("utf-8")) if raw else {}
                if not isinstance(value, dict):
                    raise GatewayError(
                        502, "gateway returned an invalid response"
                    )
                return value
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read().decode("utf-8"))
                message = str(body.get("message") or body.get("error") or error.code)
            except Exception:
                message = f"gateway returned HTTP {error.code}"
            raise GatewayError(error.code, message) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise GatewayError(
                503, "The browser workspace gateway is temporarily unavailable"
            ) from error

    def create_grant(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/internal/v1/grants", payload)

    def revoke_authorization(
        self, authorization_id: str, reason: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/internal/v1/revoke",
            {"authorization_id": authorization_id, "reason": reason},
        )

    def revoke_authorizations(
        self,
        authorization_ids: list[str],
        reason: str = "access_revoked",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/internal/v1/revoke-authorizations",
            {
                "authorization_ids": authorization_ids[:256],
                "reason": reason,
            },
        )

    def revoke_scope(
        self,
        *,
        user_id: str | None = None,
        session_hash: str | None = None,
        deployment_id: str | None = None,
        reason: str = "access_revoked",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"reason": reason}
        if user_id:
            payload["user_id"] = user_id
        if session_hash:
            payload["session_hash"] = session_hash
        if deployment_id:
            payload["deployment_id"] = deployment_id
        return self._request("POST", "/internal/v1/revoke-scope", payload)

    def revoke_public_ssh_key(
        self,
        *,
        user_id: str,
        key_fingerprint: str,
        reason: str = "ssh_key_revoked",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/internal/v1/revoke-public-ssh-key",
            {
                "user_id": user_id,
                "key_fingerprint": key_fingerprint,
                "reason": reason,
            },
        )
