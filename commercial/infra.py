from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


class InfraError(RuntimeError):
    def __init__(self, status: int, message: str, payload: Any = None) -> None:
        super().__init__(message)
        self.status = int(status)
        self.payload = payload


class InfraClient:
    """Narrow client for the control plane's commercial-scoped loopback API."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.base_url = str(config["base_url"]).rstrip("/")
        self.timeout = float(config.get("timeout_s", 15))
        self.token = Path(config["token_file"]).read_text(encoding="utf-8").strip()
        if len(self.token) < 32:
            raise RuntimeError("commercial control-plane token is too short")
        token_path = config.get("model_cache_token_file")
        self.model_cache_token = (
            Path(token_path).read_text(encoding="utf-8").strip()
            if token_path
            else ""
        )
        self.context = ssl.create_default_context(cafile=config["ca_cert"])
        # The controller certificate is pinned through the private CA, while
        # the listener address itself is a non-DNS loopback address.
        self.context.check_hostname = False

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        timeout: float | None = None,
        scope: str = "commercial",
    ) -> Any:
        data = None
        token = self.model_cache_token if scope == "model_cache" else self.token
        if scope == "model_cache" and not token:
            raise InfraError(503, "Model cache maintenance is not configured")
        headers = {"Authorization": f"Bearer {token}"}
        if body is not None:
            data = json.dumps(body, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        request = urllib.request.Request(
            self.base_url + path,
            method=method,
            data=data,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(
                request,
                context=self.context,
                timeout=timeout or self.timeout,
            ) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else None
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
                message = str(payload.get("error") or f"control plane returned {error.code}")
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                payload = None
                message = f"control plane returned {error.code}"
            raise InfraError(error.code, message, payload) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise InfraError(
                503, "The infrastructure control plane is temporarily unavailable"
            ) from error

    def overview(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/overview")

    def operations_status(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/operations-status")

    def gpu_events(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/api/v1/gpu-events")
        events = payload.get("events") if isinstance(payload, dict) else None
        return events if isinstance(events, list) else []

    def host_operator_state(
        self, host_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/hosts/"
            + urllib.parse.quote(host_id, safe="")
            + "/operator-state",
            body=payload,
        )

    def thermal_policy(
        self, gpu_uuid: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/gpus/"
            + urllib.parse.quote(gpu_uuid, safe="")
            + "/thermal-policy",
            body=payload,
        )

    def gpu_operator_state(
        self, gpu_uuid: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/gpus/"
            + urllib.parse.quote(gpu_uuid, safe="")
            + "/operator-state",
            body=payload,
        )

    def standard_package_policy(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/standard-package-policy")

    def update_standard_package_policy(
        self, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/standard-package-policy",
            body=payload,
        )

    def notification_settings(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/notification-settings")

    def notification_status(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/notification-status")

    def update_notification_settings(
        self, settings: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/notification-settings",
            body={"settings": settings},
        )

    def enqueue_notification_test(
        self, request_id: str, *, actor: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/notification-tests",
            body={"id": request_id, "actor": actor},
        )

    def submit_commercial_observations(
        self, payload: dict[str, Any]
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/commercial/observations",
            body=payload,
            timeout=8,
        )

    def submit_founder_relay(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/commercial/founder-relay",
            body={"messages": messages},
            timeout=8,
        )

    def founder_relay_status(self, ids: list[str]) -> list[dict[str, Any]]:
        result = self._request(
            "POST",
            "/api/v1/commercial/founder-relay/status",
            body={"ids": ids},
            timeout=8,
        )
        messages = result.get("messages") if isinstance(result, dict) else None
        return messages if isinstance(messages, list) else []

    def instance(self, instance_id: str) -> dict[str, Any]:
        return self._request(
            "GET", "/api/v1/instances/" + urllib.parse.quote(instance_id, safe="")
        )

    def metrics(self, instance_id: str) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/instances/"
            + urllib.parse.quote(instance_id, safe="")
            + "/metrics",
        )

    def logs(self, instance_id: str, tail: int = 200) -> dict[str, Any]:
        tail = max(10, min(int(tail), 500))
        return self._request(
            "GET",
            "/api/v1/instances/"
            + urllib.parse.quote(instance_id, safe="")
            + f"/logs?tail={tail}",
            timeout=15,
        )

    def usage(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/usage")

    def create_instance(
        self, payload: dict[str, Any], idempotency_key: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/instances",
            body=payload,
            idempotency_key=idempotency_key,
            timeout=20,
        )

    def transition(self, instance_id: str, action: str) -> dict[str, Any]:
        if action not in {"stop", "start", "terminate"}:
            raise ValueError("unsupported instance action")
        return self._request(
            "POST",
            "/api/v1/instances/"
            + urllib.parse.quote(instance_id, safe="")
            + "/"
            + action,
            body={},
        )

    def model_cache_action(
        self,
        host_id: str,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if action not in {"sync", "cleanup", "verify"}:
            raise ValueError("unsupported model cache action")
        return self._request(
            "POST",
            "/api/v1/model-cache/hosts/"
            + urllib.parse.quote(host_id, safe="")
            + "/"
            + action,
            body=payload or {},
            scope="model_cache",
        )
