from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SUPPORTED_API_VERSION = "2025-12-04"
WEBHOOK_TOLERANCE_MS = 5 * 60 * 1000
WEBHOOK_ORDER_EVENTS = (
    "ORDER_COMPLETED",
    "ORDER_AUTHORISED",
    "ORDER_CANCELLED",
    "ORDER_FAILED",
    "ORDER_PAYMENT_AUTHENTICATION_CHALLENGED",
    "ORDER_PAYMENT_AUTHENTICATED",
    "ORDER_PAYMENT_AUTHORISATION_STARTED",
    "ORDER_PAYMENT_DECLINED",
    "ORDER_PAYMENT_FAILED",
)
# Revolut represents refunds as Order objects with type=refund. Their
# ORDER_COMPLETED, ORDER_FAILED and ORDER_CANCELLED role is reconciled by
# fetching the provider order and following related_order_id.
WEBHOOK_DISPUTE_EVENTS = (
    "DISPUTE_ACTION_REQUIRED",
    "DISPUTE_UNDER_REVIEW",
    "DISPUTE_WON",
    "DISPUTE_LOST",
)
WEBHOOK_EVENTS = WEBHOOK_ORDER_EVENTS + WEBHOOK_DISPUTE_EVENTS


class RevolutError(RuntimeError):
    def __init__(self, message: str, *, status: int = 0, code: str = "REVOLUT_ERROR") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


def read_secret_file(path: str | Path, *, label: str) -> str:
    secret_path = Path(path)
    try:
        info = secret_path.stat()
    except OSError as error:
        raise RevolutError(f"{label} secret file is unavailable") from error
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
        raise RevolutError(f"{label} secret file must be a regular file with mode 0600/0640 and no public access")
    value = secret_path.read_text(encoding="utf-8").strip()
    if not value or len(value) > 4096:
        raise RevolutError(f"{label} secret is invalid")
    return value


def verify_webhook_signature(
    raw_body: bytes,
    signature_header: str,
    timestamp_header: str,
    secret: str,
    *,
    now_ms: int | None = None,
    tolerance_ms: int = WEBHOOK_TOLERANCE_MS,
) -> bool:
    if not secret or not signature_header or not timestamp_header:
        return False
    if not re.fullmatch(r"[0-9]{10,16}", timestamp_header.strip()):
        return False
    timestamp = int(timestamp_header.strip())
    current = int(__import__("time").time() * 1000) if now_ms is None else int(now_ms)
    if abs(current - timestamp) > max(1_000, int(tolerance_ms)):
        return False
    expected = "v1=" + hmac.new(
        secret.encode("utf-8"),
        b"v1." + timestamp_header.strip().encode("ascii") + b"." + raw_body,
        hashlib.sha256,
    ).hexdigest()
    for candidate in signature_header.split(","):
        candidate = candidate.strip()
        if len(candidate) == len(expected) and hmac.compare_digest(candidate, expected):
            return True
    return False


@dataclass(frozen=True)
class RevolutConfig:
    base_url: str = "https://merchant.revolut.com"
    secret_key: str = ""
    webhook_secret: str = ""
    api_version: str = SUPPORTED_API_VERSION
    environment: str = "production"
    timeout_s: float = 15.0

    def validate(self, *, require_webhook: bool = False) -> None:
        parsed = urllib.parse.urlsplit(self.base_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise RevolutError("Revolut base URL must be an HTTPS origin")
        if self.api_version != SUPPORTED_API_VERSION:
            raise RevolutError(f"unsupported Revolut API version; expected {SUPPORTED_API_VERSION}")
        expected_host = (
            "sandbox-merchant.revolut.com"
            if self.environment == "sandbox"
            else "merchant.revolut.com"
        )
        if self.environment not in {"production", "sandbox"} or parsed.hostname != expected_host:
            raise RevolutError("Revolut environment does not match the configured API origin")
        if not self.secret_key:
            raise RevolutError("Revolut secret key is not configured")
        if require_webhook and not self.webhook_secret:
            raise RevolutError("Revolut webhook secret is not configured")


class RevolutClient:
    def __init__(self, config: RevolutConfig, *, opener: Any | None = None) -> None:
        self.config = config
        self.opener = opener or urllib.request.urlopen

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        idempotency_key: str = "",
        expect_list: bool = False,
    ) -> Any:
        self.config.validate()
        url = self.config.base_url.rstrip("/") + path
        headers = {
            "Authorization": f"Bearer {self.config.secret_key}",
            "Revolut-Api-Version": self.config.api_version,
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener(request, timeout=self.config.timeout_s) as response:
                raw = response.read(1_048_577)
        except urllib.error.HTTPError as error:
            body = error.read(8192)
            try:
                parsed = json.loads(body.decode("utf-8"))
                code = str(parsed.get("code") or f"HTTP_{error.code}")[:100]
            except Exception:
                code = f"HTTP_{error.code}"
            raise RevolutError("Revolut rejected the request", status=error.code, code=code) from error
        except Exception as error:
            raise RevolutError("Revolut request outcome is uncertain", code="REVOLUT_UNAVAILABLE") from error
        if len(raw) > 1_048_576:
            raise RevolutError("Revolut response is too large")
        try:
            result = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RevolutError("Revolut returned invalid JSON") from error
        if expect_list:
            if not isinstance(result, list):
                raise RevolutError("Revolut returned an unexpected response")
            return result
        if not isinstance(result, dict):
            raise RevolutError("Revolut returned an unexpected response")
        return result

    def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        description: str,
        redirect_url: str,
        customer_name: str,
        customer_email: str,
        merchant_reference: str,
        expire_pending_after: str = "",
    ) -> dict[str, Any]:
        if currency not in {"RON", "USD"} or int(amount_minor) <= 0:
            raise RevolutError("unsupported checkout amount or currency")
        if expire_pending_after and not re.fullmatch(r"PT[1-9][0-9]{0,6}S", expire_pending_after):
            raise RevolutError("invalid pending-order expiration duration")
        payload: dict[str, Any] = {
            "amount": int(amount_minor),
            "currency": currency,
            "description": description[:256],
            "redirect_url": redirect_url,
            "customer": {"full_name": customer_name[:200], "email": customer_email[:254]},
            "merchant_order_data": {"reference": merchant_reference[:256]},
        }
        if expire_pending_after:
            payload["expire_pending_after"] = expire_pending_after
        return self._request("POST", "/api/orders", payload)

    def get_order(self, order_id: str) -> dict[str, Any]:
        if not order_id or len(order_id) > 128:
            raise RevolutError("invalid Revolut order id")
        return self._request("GET", f"/api/orders/{urllib.parse.quote(order_id, safe='')}")

    def find_order_by_reference(self, reference: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({"limit": 20, "merchant_order_data_reference": reference})
        result = self._request("GET", f"/api/orders?{query}")
        orders = result.get("orders")
        if not isinstance(orders, list):
            return None
        for item in orders:
            if not isinstance(item, dict):
                continue
            metadata = item.get("merchant_order_data") or item.get("metadata") or {}
            if isinstance(metadata, dict) and metadata.get("reference") == reference:
                return item
        return None

    def cancel_order(self, order_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/orders/{urllib.parse.quote(order_id, safe='')}/cancel", {})

    def refund_order(self, order_id: str, *, amount_minor: int, currency: str, idempotency_key: str, description: str) -> dict[str, Any]:
        if currency not in {"RON", "USD"} or int(amount_minor) <= 0:
            raise RevolutError("unsupported refund amount or currency")
        if not idempotency_key or len(idempotency_key) > 180:
            raise RevolutError("refund idempotency key is required")
        return self._request(
            "POST",
            f"/api/orders/{urllib.parse.quote(order_id, safe='')}/refund",
            {"amount": int(amount_minor), "currency": currency, "description": description[:256]},
            idempotency_key=idempotency_key,
        )

    def list_webhooks(self) -> list[dict[str, Any]]:
        result = self._request("GET", "/api/webhooks")
        webhooks = result.get("webhooks")
        if not isinstance(webhooks, list):
            raise RevolutError("Revolut returned an invalid webhook list")
        return [item for item in webhooks if isinstance(item, dict)]

    def create_webhook(self, *, url: str, events: tuple[str, ...] = WEBHOOK_EVENTS) -> dict[str, Any]:
        parsed = urllib.parse.urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or not events
            or any(event not in WEBHOOK_EVENTS for event in events)
        ):
            raise RevolutError("invalid webhook registration")
        return self._request("POST", "/api/webhooks", {"url": url, "events": list(events)})

    def update_webhook(
        self,
        webhook_id: str,
        *,
        url: str,
        events: tuple[str, ...] = WEBHOOK_EVENTS,
    ) -> dict[str, Any]:
        parsed = urllib.parse.urlsplit(url)
        if (
            not webhook_id
            or len(webhook_id) > 128
            or parsed.scheme != "https"
            or not parsed.hostname
            or not events
            or any(event not in WEBHOOK_EVENTS for event in events)
        ):
            raise RevolutError("invalid webhook update")
        return self._request(
            "PATCH",
            f"/api/webhooks/{urllib.parse.quote(webhook_id, safe='')}",
            {"url": url, "events": list(events)},
        )

    def rotate_webhook_secret(self, webhook_id: str, *, overlap_hours: int = 24) -> dict[str, Any]:
        if not webhook_id or len(webhook_id) > 128:
            raise RevolutError("invalid Revolut webhook id")
        if not (0 <= int(overlap_hours) <= 168):
            raise RevolutError("webhook secret rotation overlap must be between 0 and 168 hours")
        payload: dict[str, Any] = {}
        if overlap_hours:
            payload["expiration_period"] = f"PT{int(overlap_hours)}H"
        return self._request(
            "POST",
            f"/api/webhooks/{urllib.parse.quote(webhook_id, safe='')}/rotate-signing-secret",
            payload,
        )

    def get_dispute(self, dispute_id: str) -> dict[str, Any]:
        if not dispute_id or len(dispute_id) > 128:
            raise RevolutError("invalid Revolut dispute id")
        return self._request("GET", f"/api/disputes/{urllib.parse.quote(dispute_id, safe='')}")

    def list_disputes(self, *, limit: int = 100) -> list[dict[str, Any]]:
        disputes = self._request(
            "GET",
            f"/api/disputes?{urllib.parse.urlencode({'limit': max(1, min(int(limit), 500))})}",
            expect_list=True,
        )
        return [item for item in disputes if isinstance(item, dict)]
