from __future__ import annotations

import hashlib
import hmac
import html
import ipaddress
import json
import logging
import mimetypes
import os
import queue
import re
import signal
import threading
import time
import urllib.parse
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

from .config import load_config
from .security import privacy_hash, token_hash
from .service import CommercialService, ServiceError
from .inference import InferenceAccess
from coresome.http_server import BoundedThreadingHTTPServer


LOG = logging.getLogger("coresome.commercial")
MAX_JSON_BYTES = 1_048_576


def public_pricing_payload(payload: dict[str, Any]) -> dict[str, Any]:
    result = {key: value for key, value in payload.items() if key != "selected_gpu_uuids"}
    if "gpu_breakdown" in result:
        result["gpu_breakdown"] = [
            {key: value for key, value in gpu.items() if key != "gpu_uuid"}
            for gpu in result["gpu_breakdown"]
        ]
    if "quote" in result:
        result["quote"] = public_pricing_payload(result["quote"])
    return result


class CommercialHTTPServer(BoundedThreadingHTTPServer):
    pass


class Handler(BaseHTTPRequestHandler):
    server: CommercialHTTPServer
    server_version = "CoresomeCommercial/0.1"
    sys_version = ""
    timeout = 15

    @property
    def service(self) -> CommercialService:
        return self.server.context["service"]

    @property
    def config(self) -> dict[str, Any]:
        return self.server.context["config"]

    def log_message(self, fmt: str, *args: object) -> None:
        # Do not log cookies, credentials, invitation codes, or request bodies.
        LOG.info("%s %s", self.command, urllib.parse.urlsplit(self.path).path)

    def _common_headers(self, *, content_type: str, cache: str = "no-store") -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' "
            "'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
            "connect-src 'self'; object-src 'none'; base-uri 'self'; "
            "frame-ancestors 'none'; form-action 'self'",
        )
        if self._is_secure_request():
            self.send_header("Strict-Transport-Security", "max-age=31536000")

    def send_json(
        self,
        status: int,
        payload: object,
        *,
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        self.send_response(status)
        self._common_headers(content_type="application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in extra_headers or []:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_lifecycle_stream(self, auth: dict[str, Any]) -> None:
        """Serve an authenticated, account-scoped Server-Sent Events stream."""
        if self.command == "HEAD":
            raise ServiceError(
                405, "METHOD_NOT_ALLOWED", "Use GET to subscribe to lifecycle events"
            )
        subscription, snapshot = self.service.subscribe_lifecycle(auth)
        try:
            self.send_response(HTTPStatus.OK)
            self._common_headers(
                content_type="text/event-stream; charset=utf-8",
                cache="no-cache, no-transform",
            )
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            def emit(
                event: str,
                payload: dict[str, Any],
                event_id: int | None = None,
            ) -> None:
                lines = []
                if event_id:
                    lines.append(f"id: {event_id}")
                lines.append(f"event: {event}")
                lines.append(
                    "data: "
                    + json.dumps(payload, separators=(",", ":"), sort_keys=True)
                )
                self.wfile.write(("\n".join(lines) + "\n\n").encode("utf-8"))
                self.wfile.flush()

            cursor = int(snapshot.get("event_cursor") or 0)
            emit("snapshot", snapshot, cursor or None)
            last_write = time.monotonic()
            while True:
                try:
                    event = subscription.events.get(timeout=1.0)
                except queue.Empty:
                    if time.monotonic() - last_write >= 5.0:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        last_write = time.monotonic()
                    continue
                event_id = int(event.get("event_id") or 0)
                if event_id <= cursor:
                    continue
                cursor = max(cursor, event_id)
                emit("lifecycle", event, event_id)
                last_write = time.monotonic()
        finally:
            self.service.lifecycle_hub.unsubscribe(subscription)

    def read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError as error:
            raise ServiceError(400, "INVALID_BODY", "Invalid request body") from error
        if length < 0 or length > MAX_JSON_BYTES:
            raise ServiceError(
                413, "BODY_TOO_LARGE", "Request body exceeds the allowed size"
            )
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ServiceError(400, "INVALID_JSON", "Request body is not valid JSON") from error
        if not isinstance(value, dict):
            raise ServiceError(400, "INVALID_JSON", "Request body must be a JSON object")
        return value

    def read_raw_body(self, maximum: int = MAX_JSON_BYTES) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError as error:
            raise ServiceError(400, "INVALID_BODY", "Invalid request body") from error
        if length < 0 or length > maximum:
            raise ServiceError(
                413, "BODY_TOO_LARGE", "Request body exceeds the allowed size"
            )
        return self.rfile.read(length)

    def send_pdf(self, data: bytes, filename: str) -> None:
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)[:120] or "invoice.pdf"
        self.send_response(HTTPStatus.OK)
        self._common_headers(content_type="application/pdf")
        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_csv(self, data: bytes, filename: str) -> None:
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)[:120] or "coresome-export.csv"
        self.send_response(HTTPStatus.OK)
        self._common_headers(content_type="text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_download(self, data: bytes, filename: str) -> None:
        safe_name = (
            re.sub(r"[^A-Za-z0-9._()-]+", "_", filename)[:160]
            or "coresome-attachment.bin"
        )
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy", "default-src 'none'; sandbox"
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _cookies(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for part in self.headers.get("Cookie", "").split(";"):
            if "=" not in part:
                continue
            key, value = part.strip().split("=", 1)
            if key:
                result[key] = value
        return result

    def _auth(self, required: bool = False) -> dict[str, Any] | None:
        cookies = self._cookies()
        session = cookies.get(self.config["session_cookie"])
        auth = self.service.authenticate(session)
        if required and auth is None:
            raise ServiceError(401, "AUTH_REQUIRED", "Sign in to continue")
        return auth

    def _allowed_origins(self) -> set[str]:
        values = [
            str(self.config.get("public_origin") or "").rstrip("/"),
            *(
                str(item).rstrip("/")
                for item in self.config.get("allowed_origins", [])
            ),
        ]
        return {item for item in values if item}

    def _request_origin(self) -> str:
        origin = self.headers.get("Origin", "").rstrip("/")
        if origin:
            return origin
        host = self.headers.get("Host", "").strip()
        forwarded = self.headers.get("X-Forwarded-Proto", "").strip().casefold()
        scheme = forwarded if forwarded in {"http", "https"} else "http"
        return f"{scheme}://{host}".rstrip("/") if host else ""

    def _is_secure_request(self) -> bool:
        origin = self._request_origin()
        secure_origins = {
            str(item).rstrip("/")
            for item in self.config.get("secure_origins", [])
        }
        if origin and origin in secure_origins:
            return True
        if secure_origins:
            return False
        return bool(self.config.get("cookie_secure", True))

    def _check_origin(self) -> None:
        origin = self.headers.get("Origin")
        if not origin:
            return
        if origin.rstrip("/") not in self._allowed_origins():
            raise ServiceError(403, "INVALID_ORIGIN", "Request origin is not allowed")

    def _check_csrf(self, auth: dict[str, Any] | None) -> None:
        if auth is None:
            return
        cookies = self._cookies()
        cookie_token = cookies.get(self.config["csrf_cookie"], "")
        header_token = self.headers.get("X-CSRF-Token", "")
        if (
            not cookie_token
            or not header_token
            or not hmac.compare_digest(cookie_token, header_token)
            or not hmac.compare_digest(
                token_hash(header_token), auth["csrf_hash"]
            )
        ):
            raise ServiceError(
                403,
                "CSRF_FAILED",
                "The security token is missing or expired. Refresh and try again.",
            )

    def _client_ip_hash(self) -> str:
        host = self.headers.get("Host", "").strip()
        trusted_hosts = {
            str(item) for item in self.config.get("trusted_forwarded_hosts", [])
        }
        if (
            host in trusted_hosts
            and self.headers.get("X-Forwarded-Proto", "").casefold() == "https"
        ):
            forwarded = self.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip()
            try:
                return privacy_hash(str(ipaddress.ip_address(forwarded)))
            except ValueError:
                pass
        # Tailscale Serve and local probes connect over loopback. We do not
        # trust forwarded headers outside the explicitly public proxy host.
        return privacy_hash(self.client_address[0])

    def _user_agent(self) -> str:
        return self.headers.get("User-Agent", "")[:240]

    def _set_login_cookies(self, login: dict[str, Any]) -> None:
        secure = self._is_secure_request()
        max_age = max(
            0, int(float(login["expires_at"]) - time.time())
        )
        suffix = "; Secure" if secure else ""
        session_cookie = (
            f"{self.config['session_cookie']}={login['session_token']}; "
            f"Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict{suffix}"
        )
        csrf_cookie = (
            f"{self.config['csrf_cookie']}={login['csrf_token']}; "
            f"Path=/; Max-Age={max_age}; SameSite=Strict{suffix}"
        )
        self.send_header("Set-Cookie", session_cookie)
        self.send_header("Set-Cookie", csrf_cookie)
        mfa_verified_at = login.get("mfa_verified_at")
        if mfa_verified_at:
            self._set_mfa_cookie(
                str(login["session_token"]),
                float(mfa_verified_at),
                float(login["expires_at"]),
            )

    @staticmethod
    def _mfa_cookie_value(session_token: str, verified_at: float) -> str:
        timestamp = str(int(verified_at))
        message = (
            "coresome-admin-mfa-v1\x00"
            + token_hash(session_token)
            + "\x00"
            + timestamp
        ).encode("utf-8")
        signature = hmac.new(
            session_token.encode("utf-8"), message, hashlib.sha256
        ).hexdigest()
        return f"v1.{timestamp}.{signature}"

    def _mfa_cookie_header(
        self, session_token: str, verified_at: float, session_expires_at: float
    ) -> str:
        suffix = "; Secure" if self._is_secure_request() else ""
        max_age = max(0, int(session_expires_at - time.time()))
        return (
            f"{self.config.get('mfa_cookie', 'coresome_mfa')}="
            f"{self._mfa_cookie_value(session_token, verified_at)}; "
            f"Path=/api/v1/admin; Max-Age={max_age}; HttpOnly; "
            f"SameSite=Strict{suffix}"
        )

    def _set_mfa_cookie(
        self, session_token: str, verified_at: float, session_expires_at: float
    ) -> None:
        self.send_header(
            "Set-Cookie",
            self._mfa_cookie_header(
                session_token, verified_at, session_expires_at
            ),
        )

    def _mfa_cookie_verified_at(self, session_token: str) -> float | None:
        raw = self._cookies().get(
            str(self.config.get("mfa_cookie") or "coresome_mfa"), ""
        )
        parts = raw.split(".")
        if len(parts) != 3 or parts[0] != "v1":
            return None
        try:
            verified_at = int(parts[1])
        except ValueError:
            return None
        if verified_at < 0 or verified_at > int(time.time()) + 60:
            return None
        expected = self._mfa_cookie_value(session_token, verified_at)
        if not hmac.compare_digest(expected, raw):
            return None
        return float(verified_at)

    def _require_admin_session(
        self,
        auth: dict[str, Any] | None,
        *,
        require_fresh: bool,
    ) -> dict[str, Any]:
        if auth is None:
            raise ServiceError(401, "AUTH_REQUIRED", "Sign in to continue")
        user = auth["user"]
        if user.get("role") != "admin":
            raise ServiceError(
                403, "ADMIN_REQUIRED", "Administrator access is required"
            )
        if not user.get("mfa_enabled"):
            raise ServiceError(
                403,
                "ADMIN_MFA_REQUIRED",
                "Enroll administrator MFA before accessing administration",
            )
        session_token = self._cookies().get(
            str(self.config.get("session_cookie") or "coresome_session"), ""
        )
        verified_at = self._mfa_cookie_verified_at(session_token)
        if verified_at is None:
            # Every administrator session for an MFA-enrolled account starts
            # only after a valid second-factor challenge. The separately signed
            # cookie records a later step-up without rotating that session.
            verified_at = float(auth.get("session_created_at") or 0)
        ttl = max(
            60,
            min(3600, int(self.config.get("admin_sensitive_mfa_ttl_s", 600))),
        )
        if verified_at <= 0 or (
            require_fresh and time.time() - verified_at > ttl
        ):
            raise ServiceError(
                403,
                "MFA_STEP_UP_REQUIRED",
                "Confirm your administrator MFA to continue this sensitive action.",
                {
                    "mfa_step_up_required": True,
                    "mfa_step_up_path": "/api/v1/admin/mfa/step-up",
                    "mfa_valid_for_seconds": ttl,
                },
            )
        result = dict(auth)
        result["mfa_verified_at"] = verified_at
        return result

    def _clear_login_cookies(self) -> None:
        suffix = "; Secure" if self._is_secure_request() else ""
        for name in (
            self.config["session_cookie"],
            self.config["csrf_cookie"],
        ):
            self.send_header(
                "Set-Cookie",
                f"{name}=; Path=/; Max-Age=0; SameSite=Strict{suffix}",
            )
        self.send_header(
            "Set-Cookie",
            f"{self.config.get('mfa_cookie', 'coresome_mfa')}=; "
            f"Path=/api/v1/admin; Max-Age=0; HttpOnly; SameSite=Strict{suffix}",
        )

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = {
            key: values[-1]
            for key, values in urllib.parse.parse_qs(
                parsed.query, keep_blank_values=True
            ).items()
        }
        try:
            if path == "/healthz":
                self.send_json(HTTPStatus.OK, {"ok": True, "time": time.time()})
                return
            if not path.startswith("/api/"):
                self._serve_static(path)
                return
            auth = self._auth()
            if path.startswith("/api/v1/admin/"):
                auth = self._require_admin_session(
                    auth, require_fresh=False
                )
            if path == "/api/v1/auth/session":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "authenticated": auth is not None,
                        "user": auth["user"] if auth else None,
                    },
                )
                return
            if path == "/api/v1/public/early-access":
                self.send_json(200, self.service.discovery.challenge(self._client_ip_hash()))
                return
            if path == "/api/v1/public/showcase" or path.startswith("/api/v1/public/showcase/"):
                from .gallery import public
                self.send_json(200, public(self.service.discovery, path[len("/api/v1/public/showcase/"):]))
                return
            if path == "/api/v1/admin/showcase":
                from .gallery import manage
                self.send_json(200, manage(self.service.discovery, auth))
                return
            if path == "/api/v1/public/status":
                self.send_json(HTTPStatus.OK, self.service.public_status())
                return
            if path == "/api/v1/public/legal-documents":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.public_legal_documents(),
                )
                return
            if path.startswith("/api/v1/public/legal-documents/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[5] and parts[6]:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.public_legal_document(
                            parts[5],
                            parts[6],
                            version=query.get("version"),
                        ),
                    )
                    return
            if path == "/api/v1/public/offers":
                self.send_json(HTTPStatus.OK, self.service.public_offers(query))
                return
            if path == "/api/v1/public/pricing":
                self.send_json(HTTPStatus.OK, self.service.public_pricing())
                return
            if path == "/api/v1/public/apps":
                self.send_json(HTTPStatus.OK, self.service.public_apps())
                return
            if path == "/api/v1/workspace/models":
                self.send_json(HTTPStatus.OK, self.service.workspace_models(self._auth(True), studio_only=query.get("view") == "studio"))
                return
            if path == "/api/v1/public/models":
                self.send_json(HTTPStatus.OK, self.service.public_models(studio_only=query.get("view") == "studio"))
                return
            if path.startswith("/api/v1/public/models/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[5] and parts[6] == "compatibility":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.public_model_compatibility(
                            urllib.parse.unquote(parts[5])
                        ),
                    )
                    return
            if path == "/api/v1/public/templates":
                try:
                    template_gpu_count = (
                        int(query["gpu_count"])
                        if query.get("gpu_count")
                        else None
                    )
                except ValueError as error:
                    raise ServiceError(
                        400,
                        "INVALID_INPUT",
                        "gpu_count must be an integer",
                    ) from error
                self.send_json(
                    HTTPStatus.OK,
                    self.service.public_templates(
                        auth,
                        offer_id=query.get("offer_id", ""),
                        gpu_count=template_gpu_count,
                    ),
                )
                return
            if path == "/api/v1/public/configuration":
                constraints = self.service.configuration_constraints(
                    query.get("offer_id", ""),
                    query.get("template_id", ""),
                    int(query.get("gpu_count", "1")),
                    model_configuration_id=query.get(
                        "model_configuration_id", ""
                    ),
                )
                self.send_json(HTTPStatus.OK, public_pricing_payload(constraints))
                return
            if path == "/api/v1/public/pricing/quote":
                try:
                    quote_args = {
                        "gpu_count": int(query.get("gpu_count", "1")),
                        "storage_gb": int(query.get("storage_gb", "0")),
                        "model_configuration_id": query.get(
                            "model_configuration_id", ""
                        ),
                        "gpu_model": query.get("gpu_model", ""),
                    }
                    if query.get("vcpus"):
                        quote_args["vcpus"] = int(query["vcpus"])
                    if query.get("memory_mb"):
                        quote_args["memory_mb"] = int(query["memory_mb"])
                except ValueError as error:
                    raise ServiceError(
                        400,
                        "INVALID_INPUT",
                        "Pricing quote resource values must be integers",
                    ) from error
                quote = self.service.pricing_quote(
                    query.get("offer_id", ""),
                    query.get("template_id", ""),
                    **quote_args,
                )
                self.send_json(HTTPStatus.OK, public_pricing_payload(quote))
                return
            if path == "/api/v1/instances/events":
                self.send_lifecycle_stream(self._auth(True))
                return
            if path == "/api/v1/account/summary":
                self.send_json(
                    HTTPStatus.OK, self.service.account_summary(self._auth(True))
                )
                return
            if path == "/api/v1/account/legal":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.account_legal_overview(self._auth(True)),
                )
                return
            if path.startswith("/api/v1/privacy/exports/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[5] and parts[6] == "download":
                    data, filename = self.service.download_privacy_export(
                        self._auth(True), parts[5]
                    )
                    self.send_download(data, filename)
                    return
            if path == "/api/v1/account/ssh-keys":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "ssh_keys": self.service.list_ssh_keys(self._auth(True))
                    },
                )
                return
            if path == "/api/v1/account/security-events":
                try:
                    event_limit = max(1, min(int(query.get("limit", "25")), 100))
                    event_offset = max(0, int(query.get("offset", "0")))
                except ValueError as error:
                    raise ServiceError(
                        400, "INVALID_INPUT", "Pagination values must be integers"
                    ) from error
                event_rows = self.service.account_events(
                    self._auth(True),
                    event_limit + 1,
                    offset=event_offset,
                    outcome=query.get("outcome", ""),
                    action_prefix=query.get("category", ""),
                )
                has_more = len(event_rows) > event_limit
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "events": event_rows[:event_limit],
                        "pagination": {
                            "limit": event_limit,
                            "offset": event_offset,
                            "has_more": has_more,
                        },
                        "filters": {
                            "outcomes": ["success", "failure"],
                            "categories": [
                                "auth",
                                "account",
                                "instance",
                                "billing",
                                "workspace",
                                "support",
                            ],
                        },
                    },
                )
                return
            if path == "/api/v1/account/notifications":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.support_notifications(self._auth(True)),
                )
                return
            if path.startswith("/api/v1/support/attachments/"):
                parts = path.split("/")
                if len(parts) == 6 and parts[5]:
                    attachment = self.service.customer_email_attachment(
                        self._auth(True),
                        parts[5],
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    )
                    data = Path(str(attachment["path"])).read_bytes()
                    self.send_download(data, str(attachment["filename"]))
                    return
            if path == "/api/v1/support/tickets":
                try:
                    support_limit = int(query.get("limit", "50"))
                    support_offset = int(query.get("offset", "0"))
                except ValueError as error:
                    raise ServiceError(
                        400, "INVALID_INPUT", "Pagination values must be integers"
                    ) from error
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_support_tickets(
                        self._auth(True),
                        status=query.get("status", ""),
                        category=query.get("category", ""),
                        limit=support_limit,
                        offset=support_offset,
                    ),
                )
                return
            if path.startswith("/api/v1/support/tickets/"):
                parts = path.split("/")
                if len(parts) == 6 and parts[5]:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.get_support_ticket(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
            if path == "/api/v1/dashboard":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.account_overview(self._auth(True)),
                )
                return
            if path == "/api/v1/instances":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_instances(self._auth(True)),
                )
                return
            inference = re.fullmatch(r"/api/v1/instances/([^/]+)/inference", path)
            if inference:
                self.send_json(HTTPStatus.OK, InferenceAccess(self.service).customer(
                    self._auth(True), inference[1], "view", {},
                ))
                return
            if path.startswith("/api/v1/instances/"):
                parts = path.split("/")
                deployment_id = parts[4]
                if len(parts) == 5:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.instance_detail(
                            self._auth(True), deployment_id
                        ),
                    )
                    return
                if len(parts) == 6 and parts[5] == "metrics":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.instance_metrics(
                            self._auth(True), deployment_id
                        ),
                    )
                    return
                if len(parts) == 6 and parts[5] == "logs":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.instance_logs(
                            self._auth(True),
                            deployment_id,
                            int(query.get("tail", "200")),
                        ),
                    )
                    return
            if path == "/api/v1/billing/summary":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.billing_summary(self._auth(True)),
                )
                return
            if path == "/api/v1/billing/options":
                self.send_json(HTTPStatus.OK, self.service.billing_options())
                return
            if path == "/api/v1/billing/profiles":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_billing_profiles(self._auth(True)),
                )
                return
            if path == "/api/v1/billing/payments":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_payment_orders(self._auth(True)),
                )
                return
            if path == "/api/v1/billing/invoices":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_invoices(self._auth(True)),
                )
                return
            if path.startswith("/api/v1/billing/invoices/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[6] == "pdf" and parts[5]:
                    data, filename, _digest = self.service.invoice_pdf(
                        self._auth(True), parts[5]
                    )
                    self.send_pdf(data, filename)
                    return
            if path.startswith("/api/v1/billing/payments/"):
                parts = path.split("/")
                if len(parts) == 6 and parts[5]:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.payment_order(self._auth(True), parts[5]),
                    )
                    return
            if path == "/api/v1/admin/thermal":
                self.send_json(HTTPStatus.OK,self.service.admin_thermal(auth))
                return
            if path == "/api/v1/admin/overview":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_overview(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/legal/overview":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_legal_overview(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/financial/overview":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_financial_overview(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/financial/balance-notifications":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_balance_notification_settings(
                        self._auth(True)
                    ),
                )
                return
            if path == "/api/v1/admin/financial/checkout-policies":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_checkout_tax_policies(
                        self._auth(True)
                    ),
                )
                return
            if path == "/api/v1/admin/financial/fiscal-thresholds":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_fiscal_thresholds(self._auth(True)),
                )
                return
            if path.startswith("/api/v1/admin/financial/invoices/"):
                parts = path.split("/")
                if (
                    len(parts) == 8
                    and parts[6]
                    and parts[7] == "pdf"
                ):
                    data, filename, _digest = self.service.admin_invoice_pdf(
                        self._auth(True),
                        parts[6],
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    )
                    self.send_pdf(data, filename)
                    return
            if path == "/api/v1/admin/financial/export":
                filename, payload = self.service.admin_financial_export(
                    self._auth(True),
                    query.get("dataset", ""),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                )
                self.send_csv(payload, filename)
                return
            if path == "/api/v1/admin/promotions":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_promotions_overview(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/promotions/invitations":
                try:
                    invitation_limit = int(query.get("limit", "200"))
                    invitation_offset = int(query.get("offset", "0"))
                except ValueError as error:
                    raise ServiceError(
                        400,
                        "INVALID_INPUT",
                        "Invitation pagination values must be integers",
                    ) from error
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_promotion_invitations(
                        self._auth(True),
                        query.get("campaign_id", ""),
                        status=query.get("status", ""),
                        search=query.get("search", ""),
                        limit=invitation_limit,
                        offset=invitation_offset,
                    ),
                )
                return
            if path == "/api/v1/admin/promotions/export":
                filename, payload = self.service.admin_export_promotion_campaign(
                    self._auth(True),
                    query.get("campaign_id", ""),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                )
                self.send_csv(payload, filename)
                return
            if path == "/api/v1/admin/notifications":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_notification_settings(
                        self._auth(True)
                    ),
                )
                return
            if path == "/api/v1/admin/founder-notifications":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_founder_notifications(
                        self._auth(True)
                    ),
                )
                return
            if path == "/api/v1/admin/email/status":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_email_status(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/email/enquiries":
                try:
                    enquiry_limit = int(query.get("limit", "50"))
                    enquiry_offset = int(query.get("offset", "0"))
                except ValueError as error:
                    raise ServiceError(
                        400, "INVALID_INPUT", "Pagination values must be integers"
                    ) from error
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_email_enquiries(
                        self._auth(True),
                        identity=query.get("identity", ""),
                        status=query.get("status", ""),
                        limit=enquiry_limit,
                        offset=enquiry_offset,
                    ),
                )
                return
            if path.startswith("/api/v1/admin/email/enquiries/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[6]:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.admin_email_enquiry(
                            self._auth(True), parts[6]
                        ),
                    )
                    return
            if path.startswith("/api/v1/admin/email/attachments/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[6]:
                    attachment = self.service.admin_email_attachment(
                        self._auth(True),
                        parts[6],
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    )
                    data = Path(str(attachment["path"])).read_bytes()
                    self.send_download(data, str(attachment["filename"]))
                    return
            if path == "/api/v1/admin/mfa":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_mfa_status(self._auth(True)),
                )
                return
            if path == "/api/v1/admin/support/tickets":
                try:
                    support_limit = int(query.get("limit", "50"))
                    support_offset = int(query.get("offset", "0"))
                except ValueError as error:
                    raise ServiceError(
                        400, "INVALID_INPUT", "Pagination values must be integers"
                    ) from error
                self.send_json(
                    HTTPStatus.OK,
                    self.service.list_admin_support_tickets(
                        self._auth(True),
                        status=query.get("status", ""),
                        category=query.get("category", ""),
                        date_from=query.get("date_from", ""),
                        date_to=query.get("date_to", ""),
                        limit=support_limit,
                        offset=support_offset,
                    ),
                )
                return
            if path.startswith("/api/v1/admin/support/tickets/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[6]:
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.get_admin_support_ticket(
                            self._auth(True), parts[6]
                        ),
                    )
                    return
            raise ServiceError(404, "NOT_FOUND", "Resource not found")
        except (BrokenPipeError, ConnectionResetError):
            # Browsers routinely close polling and navigation requests after
            # receiving or cancelling them. The peer is already gone, so do
            # not attempt to send a second error response.
            self.close_connection = True
            return
        except ServiceError as error:
            self.send_json(
                error.status,
                {
                    "error": error.code,
                    "message": str(error),
                    **error.details,
                },
            )
        except Exception:
            request_id = uuid.uuid4().hex[:12]
            LOG.exception("commercial GET failed request_id=%s", request_id)
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "error": "INTERNAL_ERROR",
                    "message": "The request could not be completed",
                    "request_id": request_id,
                },
            )

    def do_POST(self) -> None:
        self._handle_write("POST")

    def do_PUT(self) -> None:
        self._handle_write("PUT")

    def do_DELETE(self) -> None:
        self._handle_write("DELETE")

    def _handle_write(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            configured_webhook = str(
                self.config.get("payments", {}).get(
                    "webhook_path", "/api/v1/payments/revolut/webhook"
                )
            )
            if path == configured_webhook and method == "POST":
                raw_body = self.read_raw_body(MAX_JSON_BYTES)
                self.service.handle_revolut_webhook(raw_body, self.headers)
                self.send_response(HTTPStatus.NO_CONTENT)
                self._common_headers(content_type="application/json")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._check_origin()
            if method == "POST" and path in (
                "/api/v1/public/early-access", "/api/v1/public/early-access/confirm", "/api/v1/public/interaction",
                "/api/v1/public/early-access/resend", "/api/v1/public/early-access/invitation"
            ):
                if not self.headers.get("Origin") or self.headers.get_content_type() != "application/json":
                    raise ServiceError(403, "ORIGIN_REQUIRED", "Use the Coresome website.")
                self._check_csrf(self._auth())
                if not re.fullmatch(r"[0-9]{1,4}", self.headers.get("Content-Length", "")):
                    raise ServiceError(413, "BODY_TOO_LARGE", "Shorten your request.")
                discovery = self.service.discovery
                action = {"/api/v1/public/early-access": discovery.submit,
                          "/api/v1/public/early-access/confirm": discovery.process_link,
                          "/api/v1/public/early-access/resend": discovery.resend_verification,
                          "/api/v1/public/early-access/invitation": discovery.invitation_details,
                          "/api/v1/public/interaction": discovery.event}[path]
                self.send_json(202, action(self.read_json(), self._client_ip_hash()))
                return
            if path == "/api/v1/public/contact" and method == "POST":
                body = self.read_json()
                self.send_json(
                    HTTPStatus.ACCEPTED,
                    self.service.create_public_contact_enquiry(
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            auth = self._auth()
            body = self.read_json() if method in {"POST", "PUT"} else {}
            if path == "/api/v1/promotions/redeem" and method == "POST":
                raise ServiceError(
                    410,
                    "REGISTRATION_INVITATION_ONLY",
                    "Founding Beta invitations are applied during account registration.",
                )
            if path == "/api/v1/consumer-withdrawals" and method == "POST":
                self._check_csrf(auth)
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.submit_consumer_withdrawal(
                        body,
                        auth=auth,
                        idempotency_key=self.headers.get("Idempotency-Key", ""),
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path == "/api/v1/auth/register" and method == "POST" and auth:
                raise ServiceError(
                    409,
                    "ALREADY_SIGNED_IN",
                    "You are already signed in to Coresome.",
                )
            if path in {
                "/api/v1/auth/register",
                "/api/v1/auth/login",
                "/api/v1/auth/forgot-password",
                "/api/v1/auth/reset-password",
                "/api/v1/auth/verify-email",
            }:
                if method != "POST":
                    raise ServiceError(405, "METHOD_NOT_ALLOWED", "Method not allowed")
                self._handle_auth_post(path, body)
                return
            if path in {"/internal/v1/inference/authorize", "/internal/v1/inference/usage"} and method == "POST":
                if not self._gateway_service_authorized():
                    raise ServiceError(403, "SERVICE_AUTH_REQUIRED", "Gateway service authentication is required")
                inference = InferenceAccess(self.service)
                result = inference.authorize(body) if path.endswith("/authorize") else inference.record(body)
                self.send_json(HTTPStatus.OK, result)
                return
            if path == "/internal/v1/workspace/authorize" and method == "POST":
                if not self._gateway_service_authorized():
                    raise ServiceError(
                        403,
                        "SERVICE_AUTH_REQUIRED",
                        "Gateway service authentication is required",
                    )
                authorization_id = str(body.get("authorization_id") or "")
                if not authorization_id:
                    raise ServiceError(
                        400,
                        "INVALID_INPUT",
                        "authorization_id is required",
                    )
                self.send_json(
                    HTTPStatus.OK,
                    self.service.authorize_workspace_session(
                        authorization_id,
                        creator_budget=body.get("creator_budget") is True,
                        seconds=body.get("seconds"),
                    ),
                )
                return
            if path == "/internal/v1/public-ssh/authorize" and method == "POST":
                if not self._gateway_service_authorized():
                    raise ServiceError(
                        403,
                        "SERVICE_AUTH_REQUIRED",
                        "Gateway service authentication is required",
                    )
                supplied_ip_hash = str(body.get("ip_hash") or "")
                ip_hash = (
                    supplied_ip_hash
                    if re.fullmatch(r"[0-9a-f]{64}", supplied_ip_hash)
                    else self._client_ip_hash()
                )
                self.send_json(
                    HTTPStatus.OK,
                    self.service.authorize_public_ssh(
                        body, ip_hash=ip_hash
                    ),
                )
                return
            self._check_csrf(auth)
            admin_auth: dict[str, Any] | None = None
            if path.startswith("/api/v1/admin/"):
                step_up = path == "/api/v1/admin/mfa/step-up"
                admin_auth = self._require_admin_session(
                    auth, require_fresh=not step_up
                )
                # Searches may contain an email. Keep them out of query strings and logs.
                if method == "POST" and path == "/api/v1/admin/early-access/search":
                    self.send_json(200, self.service.discovery.overview(admin_auth, body))
                    return
                if not step_up:
                    self.service.enforce_admin_write_rate_limit(admin_auth)
                if method == "POST" and path == "/api/v1/admin/early-access":
                    self.send_json(200, self.service.discovery.review(admin_auth, body))
                    return
                if method == "POST" and path == "/api/v1/admin/showcase":
                    from .gallery import manage
                    self.send_json(200, manage(self.service.discovery, admin_auth, body))
                    return
            workspace_session_match = re.fullmatch(
                r"/api/v1/instances/([^/]+)/workspace/sessions", path
            )
            if workspace_session_match and method == "DELETE":
                query = urllib.parse.parse_qs(
                    urllib.parse.urlsplit(self.path).query
                )
                tool = (query.get("tool") or [""])[0]
                self.send_json(
                    HTTPStatus.OK,
                    self.service.revoke_workspace_tool(
                        self._auth(True), workspace_session_match.group(1), tool
                    ),
                )
                return
            if path == "/api/v1/auth/logout" and method == "POST":
                auth = self._auth(True)
                self.service.logout(
                    auth,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                )
                self._send_with_cookie_clear(HTTPStatus.OK, {"logged_out": True})
                return
            if path == "/api/v1/account/ssh-keys" and method == "POST":
                result = self.service.add_ssh_key(
                    self._auth(True),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                )
                self.send_json(HTTPStatus.CREATED, result)
                return
            if path == "/api/v1/account/preferences" and method == "PUT":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.update_preferences(
                        self._auth(True),
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path == "/api/v1/account/legal/reacceptance" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.accept_updated_legal_documents(
                        self._auth(True),
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path == "/api/v1/account/closure-requests" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.create_account_closure_request(
                        self._auth(True), body
                    ),
                )
                return
            if path.startswith("/api/v1/account/closure-requests/"):
                parts = path.split("/")
                if len(parts) == 7 and parts[5] and parts[6] == "cancel" and method == "POST":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.cancel_account_closure_request(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
            if path == "/api/v1/privacy/requests" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.create_privacy_request(
                        self._auth(True), body
                    ),
                )
                return
            if path == "/api/v1/support/tickets" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.create_support_ticket(
                        self._auth(True),
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path.startswith("/api/v1/support/tickets/"):
                parts = path.split("/")
                if (
                    len(parts) == 7
                    and parts[5]
                    and parts[6] == "messages"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.CREATED,
                        self.service.reply_to_support_ticket(
                            self._auth(True),
                            parts[5],
                            body,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        ),
                    )
                    return
                if (
                    len(parts) == 7
                    and parts[5]
                    and parts[6] == "close"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.close_support_ticket(
                            self._auth(True),
                            parts[5],
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        ),
                    )
                    return
            if path.startswith("/api/v1/account/ssh-keys/") and method == "DELETE":
                key_id = path.split("/")[-1]
                self.send_json(
                    HTTPStatus.OK,
                    self.service.delete_ssh_key(
                        self._auth(True),
                        key_id,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path == "/api/v1/instances" and method == "POST":
                result = self.service.deploy_instance(
                    self._auth(True),
                    body,
                    idempotency_key=self.headers.get("Idempotency-Key", ""),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                )
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            if path == "/api/v1/instance-names" and method == "POST":
                auth = self._auth(True)
                self._check_csrf(auth)
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.allocate_instance_name(auth, body),
                )
                return
            inference = re.fullmatch(r"/api/v1/instances/([^/]+)/inference(?:/keys(?:/([a-f0-9-]{36}))?)?", path)
            if inference:
                keys_route = "/keys" in path
                action = {("PUT", False): "settings", ("POST", True): "create",
                          ("DELETE", True): "revoke"}.get((method, keys_route))
                if not action or bool(inference[2]) != (action == "revoke"):
                    raise ServiceError(405, "METHOD_NOT_ALLOWED", "Method not allowed")
                result = InferenceAccess(self.service).customer(
                    self._auth(True), inference[1], action,
                    {"key_id": inference[2]} if action == "revoke" else body,
                    ip_hash=self._client_ip_hash(), user_agent=self._user_agent(),
                )
                self.send_json(HTTPStatus.CREATED if action == "create" else HTTPStatus.OK, result)
                return
            if path.startswith("/api/v1/instances/"):
                parts = path.split("/")
                if (
                    len(parts) == 7
                    and parts[4]
                    and parts[5] == "workspace"
                    and parts[6] == "grants"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.CREATED,
                        self.service.create_workspace_grant(
                            self._auth(True),
                            parts[4],
                            body,
                            browser_origin=self._request_origin(),
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        ),
                    )
                    return
                if (
                    len(parts) == 6
                    and parts[4]
                    and parts[5] in {"stop", "start", "restart", "terminate"}
                    and method == "POST"
                ):
                    deployment_id, action = parts[4], parts[5]
                    if action == "stop":
                        result = self.service.stop_instance(
                            self._auth(True),
                            deployment_id,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        )
                    elif action == "start":
                        result = self.service.start_instance(
                            self._auth(True),
                            deployment_id,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        )
                    elif action == "restart":
                        result = self.service.restart_instance(
                            self._auth(True),
                            deployment_id,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        )
                    else:
                        result = self.service.terminate_instance(
                            self._auth(True),
                            deployment_id,
                            acknowledge_data_loss=bool(
                                body.get("acknowledge_data_loss")
                            ),
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        )
                    self.send_json(HTTPStatus.ACCEPTED, result)
                    return
            if path == "/api/v1/billing/quote" and method == "POST":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.quote_credit_purchase(self._auth(True), body),
                )
                return
            if path == "/api/v1/billing/profiles" and method in {"POST", "PUT"}:
                self.send_json(
                    HTTPStatus.OK,
                    self.service.save_billing_profile(
                        self._auth(True),
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path.startswith("/api/v1/billing/profiles/"):
                parts = path.split("/")
                if (
                    len(parts) == 7
                    and parts[5]
                    and parts[6] == "default"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.set_default_billing_profile(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
                if len(parts) == 6 and parts[5] and method == "DELETE":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.archive_billing_profile(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
            if path == "/api/v1/billing/payments" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.create_payment_order(
                        self._auth(True),
                        body,
                        idempotency_key=self.headers.get("Idempotency-Key", ""),
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if path.startswith("/api/v1/billing/payments/"):
                parts = path.split("/")
                if (
                    len(parts) == 7
                    and parts[5]
                    and parts[6] == "reconcile"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.reconcile_payment_order(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
            if path.startswith("/api/v1/billing/invoices/"):
                parts = path.split("/")
                if (
                    len(parts) == 7
                    and parts[5]
                    and parts[6] == "resend"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.ACCEPTED,
                        self.service.resend_invoice(
                            self._auth(True), parts[5]
                        ),
                    )
                    return
            if path.startswith("/api/v1/admin/support/tickets/"):
                assert admin_auth is not None
                parts = path.split("/")
                if (
                    len(parts) == 8
                    and parts[6]
                    and parts[7] == "messages"
                    and method == "POST"
                ):
                    self.send_json(
                        HTTPStatus.CREATED,
                        self.service.admin_reply_support_ticket(
                            admin_auth,
                            parts[6],
                            body,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        ),
                    )
                    return
                if len(parts) == 7 and parts[6] and method == "PUT":
                    self.send_json(
                        HTTPStatus.OK,
                        self.service.admin_update_support_ticket(
                            admin_auth,
                            parts[6],
                            body,
                            ip_hash=self._client_ip_hash(),
                            user_agent=self._user_agent(),
                        ),
                    )
                    return
            if path.startswith("/api/v1/admin/"):
                assert admin_auth is not None
                self._handle_admin_write(method, path, body, admin_auth)
                return
            raise ServiceError(404, "NOT_FOUND", "Resource not found")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
            return
        except ServiceError as error:
            self.send_json(
                error.status,
                {
                    "error": error.code,
                    "message": str(error),
                    **error.details,
                },
            )
        except Exception:
            request_id = uuid.uuid4().hex[:12]
            LOG.exception("commercial write failed request_id=%s", request_id)
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {
                    "error": "INTERNAL_ERROR",
                    "message": "The request could not be completed",
                    "request_id": request_id,
                },
            )

    def _gateway_service_authorized(self) -> bool:
        gateway = self.config.get("gateway")
        if not isinstance(gateway, dict):
            return False
        token_file = gateway.get("inbound_token_file") or gateway.get(
            "service_token_file"
        )
        if not isinstance(token_file, str) or not token_file:
            return False
        try:
            expected = Path(token_file).read_text(encoding="utf-8").strip()
        except OSError:
            return False
        provided = self.headers.get("Authorization", "")
        return (
            len(expected) >= 32
            and hmac.compare_digest(provided, f"Bearer {expected}")
        )

    def _handle_auth_post(self, path: str, body: dict[str, Any]) -> None:
        if path == "/api/v1/auth/register":
            result = self.service.register(
                body,
                ip_hash=self._client_ip_hash(),
                user_agent=self._user_agent(),
            )
            self.send_json(HTTPStatus.ACCEPTED, result)
            return
        if path == "/api/v1/auth/login":
            result = self.service.login(
                body,
                ip_hash=self._client_ip_hash(),
                user_agent=self._user_agent(),
            )
            payload = {
                "user": result["user"],
                "expires_at": result["expires_at"],
            }
            body_bytes = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(HTTPStatus.OK)
            self._common_headers(content_type="application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body_bytes)))
            self._set_login_cookies(result)
            self.end_headers()
            self.wfile.write(body_bytes)
            return
        if path == "/api/v1/auth/forgot-password":
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.forgot_password(
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/auth/reset-password":
            self.send_json(
                HTTPStatus.OK,
                self.service.reset_password(
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/auth/verify-email":
            self.send_json(
                HTTPStatus.OK,
                self.service.verify_email(
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        raise ServiceError(404, "NOT_FOUND", "Resource not found")

    def _handle_admin_write(
        self,
        method: str,
        path: str,
        body: dict[str, Any],
        auth: dict[str, Any],
    ) -> None:
        parts = path.split("/")
        if path == "/api/v1/admin/mfa/step-up":
            if method != "POST":
                raise ServiceError(
                    405, "METHOD_NOT_ALLOWED", "Method not allowed"
                )
            result = self.service.admin_mfa_verify_for_session(
                auth,
                body.get("mfa_code") or body.get("code"),
                ip_hash=self._client_ip_hash(),
                user_agent=self._user_agent(),
            )
            session_token = self._cookies()[
                str(
                    self.config.get("session_cookie")
                    or "coresome_session"
                )
            ]
            self.send_json(
                HTTPStatus.OK,
                result,
                extra_headers=[
                    (
                        "Set-Cookie",
                        self._mfa_cookie_header(
                            session_token,
                            float(result["verified_at"]),
                            float(auth["session_expires_at"]),
                        ),
                    )
                ],
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "withdrawals"
            and parts[6]
            and parts[7] == "review"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_review_consumer_withdrawal(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "legal"
            and parts[5] == "closure-requests"
            and parts[6]
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_account_closure(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "legal"
            and parts[5] == "privacy-requests"
            and parts[6]
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_privacy_request(
                    auth, parts[6], body
                ),
            )
            return
        if path == "/api/v1/admin/legal/holds" and method == "POST":
            self.send_json(
                HTTPStatus.CREATED,
                self.service.admin_create_legal_hold(auth, body),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "holds"
            and parts[6]
            and parts[7] == "release"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_release_legal_hold(
                    auth, parts[6], body
                ),
            )
            return
        if path == "/api/v1/admin/legal/cases" and method == "POST":
            self.send_json(
                HTTPStatus.CREATED,
                self.service.admin_create_compensation_case(auth, body),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "cases"
            and parts[6]
            and parts[7] == "actions"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.CREATED,
                self.service.admin_add_compensation_action(
                    auth,
                    parts[6],
                    body,
                    idempotency_key=self.headers.get("Idempotency-Key", ""),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "cases"
            and parts[6]
            and parts[7] == "approve"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_approve_compensation_case(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "cases"
            and parts[6]
            and parts[7] == "complete"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_complete_compensation_case(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "cases"
            and parts[6]
            and parts[7] == "reject"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_reject_compensation_case(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "actions"
            and parts[6]
            and parts[7] == "review"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_review_compensation_action(
                    auth, parts[6], body
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "actions"
            and parts[6]
            and parts[7] == "execute"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_execute_compensation_action(
                    auth, parts[6], body
                ),
            )
            return
        if path == "/api/v1/admin/legal/retention/run" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_run_retention(auth, body),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "legal"
            and parts[5] == "retention"
            and parts[6] == "policies"
            and parts[7]
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_retention_policy(
                    auth, parts[7], body
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "legal"
            and parts[5] == "vendors"
            and parts[6]
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_vendor(auth, parts[6], body),
            )
            return
        if path == "/api/v1/admin/email/test" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_test_email(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/email/probe" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_probe_email(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/email/sync" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_sync_email(
                    auth,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/email/outbox/retry" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_retry_email(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path.startswith("/api/v1/admin/email/enquiries/"):
            if len(parts) == 8 and parts[6] and parts[7] == "messages" and method == "POST":
                self.send_json(
                    HTTPStatus.CREATED,
                    self.service.admin_reply_email_enquiry(
                        auth,
                        parts[6],
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
            if len(parts) == 7 and parts[6] and method == "PUT":
                self.send_json(
                    HTTPStatus.OK,
                    self.service.admin_update_email_enquiry(
                        auth,
                        parts[6],
                        body,
                        ip_hash=self._client_ip_hash(),
                        user_agent=self._user_agent(),
                    ),
                )
                return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "orders"
            and parts[7] == "refund"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_refund_payment(
                    auth,
                    parts[6],
                    body,
                    idempotency_key=self.headers.get("Idempotency-Key", ""),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "accounts"
            and parts[7] == "adjust"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_adjust_real_credit(
                    auth,
                    parts[6],
                    body,
                    idempotency_key=self.headers.get("Idempotency-Key", ""),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "invoices"
            and parts[7] == "retry"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_retry_invoice(
                    auth,
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "invoices"
            and parts[6]
            and parts[7] == "resend"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.admin_resend_invoice(
                    auth,
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            path == "/api/v1/admin/financial/balance-notifications"
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_balance_notification_settings(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            path == "/api/v1/admin/financial/checkout-policies"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_activate_checkout_tax_policy(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "financial"
            and parts[5] == "fiscal-thresholds"
            and parts[6]
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_fiscal_threshold(
                    auth,
                    urllib.parse.unquote(parts[6]),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "invoices"
            and parts[6]
            and parts[7] == "efactura"
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_invoice_efactura_status(
                    auth,
                    urllib.parse.unquote(parts[6]),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "financial"
            and parts[5] == "invoices"
            and parts[6]
            and parts[7] == "resolve"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_resolve_ambiguous_invoice(
                    auth,
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/notifications" and method == "PUT":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_notification_settings(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/notifications/test" and method == "POST":
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.admin_request_notification_test(
                    auth,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/founder-notifications" and method == "PUT":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_founder_notifications(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            path == "/api/v1/admin/founder-notifications/test"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.admin_request_founder_notification_test(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "founder-notifications"
            and parts[5]
            and parts[6] == "retry"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_retry_founder_notification(
                    auth,
                    parts[5],
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/mfa/begin" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_mfa_begin_for_session(
                    auth,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/mfa/confirm" and method == "POST":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_mfa_confirm_for_session(
                    auth,
                    body.get("mfa_code") or body.get("code"),
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/invites" and method == "POST":
            raise ServiceError(
                410,
                "LEGACY_INVITE_RETIRED",
                "Generate invitation codes from Administration → Invitations & promotions",
            )
        if path == "/api/v1/admin/promotions/controls" and method == "PUT":
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_promotion_controls(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/promotions/campaigns" and method == "POST":
            self.send_json(
                HTTPStatus.CREATED,
                self.service.admin_create_promotion_campaign(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "promotions"
            and parts[5] == "campaigns"
            and parts[6]
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_promotion_campaign(
                    auth,
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if path == "/api/v1/admin/promotions/batches" and method == "POST":
            self.send_json(
                HTTPStatus.CREATED,
                self.service.admin_issue_promotion_batch(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 8
            and parts[4] == "promotions"
            and parts[5] == "invitations"
            and parts[6]
            and parts[7] == "revoke"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_revoke_promotion_invitation(
                    auth,
                    parts[6],
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "accounts"
            and parts[6] == "status"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_account(
                    auth,
                    parts[5],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 6
            and parts[4] == "pricing"
            and method == "PUT"
        ):
            model = urllib.parse.unquote(parts[5])
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_pricing(
                    auth,
                    model,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            path == "/api/v1/admin/standard-package-policy"
            and method == "PUT"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_update_standard_policy(
                    auth,
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "templates"
            and parts[6] == "toggle"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_toggle_template(
                    auth,
                    parts[5],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "instances"
            and parts[6] in {"stop", "start", "terminate"}
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.admin_transition_instance(
                    auth,
                    parts[5],
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "model-cache"
            and parts[6] in {"sync", "cleanup", "verify"}
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.ACCEPTED,
                self.service.admin_model_cache_action(
                    auth,
                    parts[5],
                    parts[6],
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "hosts"
            and parts[6] == "operator-state"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_set_host_state(
                    auth,
                    urllib.parse.unquote(parts[5]),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "gpus"
            and parts[6] == "thermal-policy"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_tighten_thermal_policy(
                    auth,
                    urllib.parse.unquote(parts[5]),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        if (
            len(parts) == 7
            and parts[4] == "gpus"
            and parts[6] == "operator-state"
            and method == "POST"
        ):
            self.send_json(
                HTTPStatus.OK,
                self.service.admin_set_gpu_operator_state(
                    auth,
                    urllib.parse.unquote(parts[5]),
                    body,
                    ip_hash=self._client_ip_hash(),
                    user_agent=self._user_agent(),
                ),
            )
            return
        raise ServiceError(404, "NOT_FOUND", "Resource not found")

    def _send_with_cookie_clear(self, status: int, payload: object) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self._common_headers(content_type="application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._clear_login_cookies()
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path: str) -> None:
        static_root = Path(self.config["static_dir"]).resolve()
        decoded = urllib.parse.unquote(path)
        if "\x00" in decoded or "\\" in decoded:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "NOT_FOUND"})
            return
        relative = decoded.lstrip("/")
        if not relative:
            candidate = static_root / "index.html"
        else:
            parts = Path(relative).parts
            if any(
                part in {".", ".."} or part.startswith(".")
                for part in parts
            ):
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "NOT_FOUND"})
                return
            candidate = (static_root / relative).resolve()
            if static_root not in candidate.parents:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "NOT_FOUND"})
                return
            if not candidate.is_file():
                if relative.startswith("assets/"):
                    self.send_json(
                        HTTPStatus.NOT_FOUND, {"error": "NOT_FOUND"}
                    )
                    return
                candidate = static_root / "index.html"
        if not candidate.is_file():
            self.send_response(HTTPStatus.SERVICE_UNAVAILABLE)
            self._common_headers(content_type="text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"Coresome frontend assets have not been built yet.\n"
            )
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.name == "index.html":
            content_type = "text/html; charset=utf-8"
            cache = "no-store"
        elif relative.startswith("assets/"):
            cache = "public, max-age=31536000, immutable"
        else:
            cache = "public, max-age=86400"
        status = 200
        if candidate.name == "index.html" or relative == "sitemap.xml":
            from .gallery import PAGES, document
            if decoded.rstrip('/') in PAGES or decoded == '/' or decoded.startswith('/showcase/') or relative == "sitemap.xml":
                status, body = document(self.service.discovery, decoded, body)
            cache = "no-store"
        self.send_response(status)
        if status == 404 or re.match(r"^/(?:admin|dashboard|deploy|register|login|reset-password|verify-email)(?:/|$)", decoded):
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        self._common_headers(content_type=content_type, cache=cache)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def _worker_loop(
    service: CommercialService,
    config: dict[str, Any],
    stop: threading.Event,
) -> None:
    slow_interval = max(
        5.0, float(config.get("billing_sync_interval_s", 15))
    )
    lifecycle_interval = max(
        0.5, min(2.0, float(config.get("lifecycle_sync_interval_s", 1)))
    )
    last_slow_tick = time.monotonic()
    while not stop.wait(lifecycle_interval):
        try:
            service.lifecycle_tick()
        except Exception:
            LOG.exception("commercial lifecycle reconciliation failed")
        if time.monotonic() - last_slow_tick < slow_interval:
            continue
        try:
            service.background_tick()
        except Exception:
            LOG.exception("commercial background reconciliation failed")
        last_slow_tick = time.monotonic()


def run_server(config_path: str) -> None:
    config = load_config(config_path)
    service = CommercialService(config)
    server = CommercialHTTPServer(
        (config["bind"], int(config["port"])),
        Handler,
        {"service": service, "config": config},
    )
    stop = threading.Event()
    worker = threading.Thread(
        target=_worker_loop,
        args=(service, config, stop),
        name="coresome-commercial-reconciler",
        daemon=True,
    )
    worker.start()
    LOG.info(
        "commercial service listening on %s:%s",
        config["bind"],
        config["port"],
    )

    def handle_signal(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    server_failure: list[BaseException] = []

    def serve_http() -> None:
        try:
            server.serve_forever(poll_interval=0.25)
        except BaseException as error:
            server_failure.append(error)
            stop.set()

    http_thread = threading.Thread(
        target=serve_http,
        name="coresome-commercial-http",
        daemon=True,
    )
    http_thread.start()
    try:
        stop.wait()
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        http_thread.join(timeout=5)
        worker.join(timeout=5)
    if server_failure:
        raise server_failure[0]


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("CORESOME_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config_path = os.environ.get(
        "CORESOME_COMMERCIAL_CONFIG", "/etc/coresome-commercial/config.json"
    )
    run_server(config_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
