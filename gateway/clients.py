from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ServiceClientError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)


def _request_json(
    url: str,
    *,
    method: str,
    token: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 10,
    context: ssl.SSLContext | None = None,
) -> Any:
    data = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if payload is not None:
        data = json.dumps(payload, sort_keys=True).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(
            request, timeout=timeout, context=context
        ) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as error:
        try:
            body = json.loads(error.read().decode("utf-8"))
            message = str(
                body.get("message")
                or body.get("error")
                or f"service returned HTTP {error.code}"
            )
        except Exception:
            message = f"service returned HTTP {error.code}"
        raise ServiceClientError(error.code, message) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ServiceClientError(
            503, "The required Coresome service is temporarily unavailable"
        ) from error


class CommercialClient:
    def __init__(self, config: dict[str, Any]) -> None:
        self.base_url = str(config["base_url"]).rstrip("/")
        # Public SSH authorization crosses the commercial service into the
        # control plane. Allow for a short control-plane scheduling stall while
        # still returning before the public SSH broker's 12-second deadline.
        self.timeout = float(config.get("timeout_s", 10))
        self.token = Path(config["service_token_file"]).read_text(
            encoding="utf-8"
        ).strip()
        if len(self.token) < 32:
            raise RuntimeError("commercial service token is too short")

    def authorize(
        self, authorization_id: str, *, creator_budget: bool = False, seconds: int | None = None,
    ) -> dict[str, Any]:
        payload = {"authorization_id": authorization_id}
        if creator_budget:
            payload.update(creator_budget=True, seconds=seconds)
        value = _request_json(
            self.base_url + "/internal/v1/workspace/authorize",
            method="POST",
            token=self.token,
            payload=payload,
            timeout=self.timeout,
        )
        if not isinstance(value, dict):
            raise ServiceClientError(
                502, "commercial authorization response is invalid"
            )
        return value

    def inference_authorize(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._inference_request("authorize", payload)

    def inference_usage(self, payload: dict[str, Any]) -> None:
        self._inference_request("usage", payload)

    def _inference_request(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        value = _request_json(
            f"{self.base_url}/internal/v1/inference/{action}", method="POST",
            token=self.token, payload=payload, timeout=min(2.0, self.timeout),
        )
        if not isinstance(value, dict):
            raise ServiceClientError(502, "commercial inference response is invalid")
        return value

    def authorize_public_ssh(
        self, payload: dict[str, Any]
    ) -> dict[str, Any]:
        value = _request_json(
            self.base_url + "/internal/v1/public-ssh/authorize",
            method="POST",
            token=self.token,
            payload=payload,
            timeout=self.timeout,
        )
        if not isinstance(value, dict):
            raise ServiceClientError(
                502, "commercial SSH authorization response is invalid"
            )
        return value


@dataclass(frozen=True)
class AccessEndpoint:
    access_id: str
    ssh_host: str
    ssh_port: int
    host_public_key: str
    host_key_fingerprint: str
    expires_at: float
    private_key: bytes
    public_key: str


class ControlPlaneAccessClient:
    """Very narrow credential broker client.

    Its bearer token can only request or revoke an ephemeral deployment access
    key. It cannot read instances, schedule GPUs, or manage hosts.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        self.base_url = str(config["base_url"]).rstrip("/")
        self.timeout = float(config.get("timeout_s", 10))
        self.token = Path(config["token_file"]).read_text(
            encoding="utf-8"
        ).strip()
        if len(self.token) < 32:
            raise RuntimeError("gateway control-plane token is too short")
        self.context = ssl.create_default_context(
            cafile=str(config["ca_cert"])
        )
        self.context.check_hostname = False
        self.access_ttl_s = int(config.get("access_ttl_s", 3600))
        self.prepare_timeout_s = float(
            config.get("access_prepare_timeout_s", 20)
        )

    @staticmethod
    def _ssh_fingerprint(public_key: str) -> str:
        parts = public_key.strip().split()
        if len(parts) < 2 or parts[0] != "ssh-ed25519":
            raise ServiceClientError(
                502, "workload host key is not Ed25519"
            )
        try:
            raw = base64.b64decode(parts[1], validate=True)
        except ValueError as error:
            raise ServiceClientError(
                502, "workload host key is malformed"
            ) from error
        return "SHA256:" + base64.b64encode(
            hashlib.sha256(raw).digest()
        ).decode("ascii").rstrip("=")

    @staticmethod
    def _generate_keypair() -> tuple[bytes, str]:
        with tempfile.TemporaryDirectory(
            prefix="coresome-gateway-key-"
        ) as temporary:
            private_path = Path(temporary) / "access_ed25519"
            completed = subprocess.run(
                [
                    "/usr/bin/ssh-keygen",
                    "-q",
                    "-t",
                    "ed25519",
                    "-N",
                    "",
                    "-C",
                    "coresome-gateway-ephemeral",
                    "-f",
                    str(private_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=15,
                check=False,
            )
            if completed.returncode != 0:
                raise ServiceClientError(
                    503, "Could not generate an ephemeral access key"
                )
            private_key = private_path.read_bytes()
            public_key = Path(str(private_path) + ".pub").read_text(
                encoding="utf-8"
            ).strip()
            return private_key, public_key

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        value = _request_json(
            self.base_url + path,
            method=method,
            token=self.token,
            payload=payload,
            timeout=self.timeout,
            context=self.context,
        )
        if not isinstance(value, dict):
            raise ServiceClientError(
                502, "control-plane access response is invalid"
            )
        return value

    def prepare(
        self,
        instance_id: str,
        tool: str,
        *,
        ttl_s: int | None = None,
    ) -> AccessEndpoint:
        private_key, public_key = self._generate_keypair()
        effective_ttl = max(
            60,
            min(
                int(ttl_s if ttl_s is not None else self.access_ttl_s),
                28_800,
            ),
        )
        created = self._request(
            "POST",
            "/api/v1/access/sessions",
            {
                "instance_id": instance_id,
                "tool": tool,
                "public_key": public_key,
                "ttl_s": effective_ttl,
            },
        )
        access_id = str(created.get("id") or "")
        if not access_id:
            raise ServiceClientError(
                502, "control plane returned no access session ID"
            )
        deadline = time.monotonic() + self.prepare_timeout_s
        state = created
        while state.get("state") == "REQUESTED":
            if time.monotonic() >= deadline:
                self.revoke(access_id)
                raise ServiceClientError(
                    504,
                    "The host agent did not prepare the workspace in time",
                )
            time.sleep(0.2)
            state = self._request(
                "GET",
                "/api/v1/access/sessions/"
                + urllib.parse.quote(access_id, safe=""),
            )
        if state.get("state") != "ACTIVE":
            self.revoke(access_id)
            raise ServiceClientError(
                502,
                str(
                    state.get("error")
                    or "The host agent refused the workspace access request"
                ),
            )
        endpoint = state.get("endpoint")
        if not isinstance(endpoint, dict):
            self.revoke(access_id)
            raise ServiceClientError(
                502, "The control plane returned no workload endpoint"
            )
        host = str(endpoint.get("ssh_host") or "")
        try:
            address = ipaddress.ip_address(host)
        except ValueError as error:
            self.revoke(access_id)
            raise ServiceClientError(
                502, "The workload endpoint address is invalid"
            ) from error
        if address.is_global:
            self.revoke(access_id)
            raise ServiceClientError(
                502, "The workload endpoint is not on the private network"
            )
        port = int(endpoint.get("ssh_port") or 0)
        if not (1 <= port <= 65_535):
            self.revoke(access_id)
            raise ServiceClientError(502, "The workload SSH port is invalid")
        host_public_key = str(endpoint.get("host_public_key") or "").strip()
        fingerprint = self._ssh_fingerprint(host_public_key)
        if fingerprint != str(endpoint.get("host_key_fingerprint") or ""):
            self.revoke(access_id)
            raise ServiceClientError(
                502, "The workload SSH host fingerprint did not match its key"
            )
        return AccessEndpoint(
            access_id=access_id,
            ssh_host=str(address),
            ssh_port=port,
            host_public_key=host_public_key,
            host_key_fingerprint=fingerprint,
            expires_at=float(endpoint.get("expires_at") or 0),
            private_key=private_key,
            public_key=public_key,
        )

    def revoke(self, access_id: str) -> None:
        if not access_id:
            return
        try:
            self._request(
                "POST",
                "/api/v1/access/sessions/"
                + urllib.parse.quote(access_id, safe="")
                + "/revoke",
                {},
            )
        except ServiceClientError:
            # The key has a server-enforced expiry and the gateway discards
            # its private half immediately, so revocation failure is bounded.
            pass
