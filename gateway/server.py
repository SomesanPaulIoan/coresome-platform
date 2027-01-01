from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import posixpath
import pty
import re
import secrets
import selectors
import signal
import socket
import ssl
import stat
import struct
import subprocess
import termios
import threading
import time
import urllib.parse
import zlib
from http import HTTPStatus
from http.client import HTTPException, HTTPResponse, parse_headers
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .clients import (
    CommercialClient,
    ControlPlaneAccessClient,
    ServiceClientError,
)
from .config import load_config
from .inference import InferenceGateway
from .public_ssh import PublicSshBroker
from .ssh import (
    LeaseManager,
    SshLease,
    SshTransportError,
    ssh_environment,
    spawn_workspace_command,
    start_download,
)
from .store import GatewayStore
from .websocket import (
    WebSocketConnection,
    WebSocketError,
    accept_key,
    validate_upgrade,
)


LOG = logging.getLogger("coresome.gateway")
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,256}$")
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")
PATH_ID_RE = re.compile(r"^[0-9a-f]{32}$")
COOKIE_PATH_RE = re.compile(
    r"^/(?:w/[A-Za-z0-9_-]+|workspace/[0-9a-f]{32})$"
)
APPLICATION_FILE_ROOTS = {
    "comfyui": ("/ComfyUI/input", "/ComfyUI/output"),
    "audio": ("/audio/input", "/audio/output"),
    "training": ("/Training/input",),
}
APPLICATION_UPLOAD_NAME_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,180}$"
)
APPLICATION_MAX_UPLOAD_BYTES = 8 * 1024 * 1024 * 1024
APPLICATION_ARCHIVE_MAX_FILES = 100
APPLICATION_ARCHIVE_MAX_BYTES = 2 * 1024 * 1024 * 1024
APPLICATION_ARCHIVE_TTL_S = 120
APPLICATION_INLINE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".webm": "video/webm",
    ".mp4": "video/mp4",
}
BRAND_ASSETS = frozenset(
    {
        "coresome-eu-horizontal-dark.svg",
        "coresome-eu-horizontal-light.svg",
        "coresome-horizontal-dark.svg",
        "coresome-horizontal-light.svg",
        "coresome-symbol-dark.svg",
        "coresome-symbol-light.svg",
        "favicon-dark.svg",
        "favicon-light.svg",
    }
)
ZIP_FLAGS = 0x0808  # UTF-8 names plus streaming data descriptors
ZIP_LOCAL_HEADER = struct.Struct("<IHHHHHIIIHH")
ZIP_DATA_DESCRIPTOR = struct.Struct("<IIII")
ZIP_CENTRAL_HEADER = struct.Struct("<IHHHHHHIIIHHHHHII")
ZIP_END_RECORD = struct.Struct("<IHHHHIIH")


def _dos_datetime(timestamp: float | None = None) -> tuple[int, int]:
    value = time.localtime(timestamp if timestamp is not None else time.time())
    year = max(1980, min(2107, value.tm_year))
    dos_time = (value.tm_hour << 11) | (value.tm_min << 5) | (value.tm_sec // 2)
    dos_date = ((year - 1980) << 9) | (value.tm_mon << 5) | value.tm_mday
    return dos_time, dos_date


def _zip_local_header(
    name: bytes, dos_time: int, dos_date: int
) -> bytes:
    return ZIP_LOCAL_HEADER.pack(
        0x04034B50,
        20,
        ZIP_FLAGS,
        0,
        dos_time,
        dos_date,
        0,
        0,
        0,
        len(name),
        0,
    ) + name


def _zip_data_descriptor(crc: int, size: int) -> bytes:
    return ZIP_DATA_DESCRIPTOR.pack(0x08074B50, crc & 0xFFFFFFFF, size, size)


def _zip_central_header(
    name: bytes,
    dos_time: int,
    dos_date: int,
    crc: int,
    size: int,
    offset: int,
) -> bytes:
    return ZIP_CENTRAL_HEADER.pack(
        0x02014B50,
        20,
        20,
        ZIP_FLAGS,
        0,
        dos_time,
        dos_date,
        crc & 0xFFFFFFFF,
        size,
        size,
        len(name),
        0,
        0,
        0,
        0,
        0,
        offset,
    ) + name


def _zip_end_record(count: int, size: int, offset: int) -> bytes:
    return ZIP_END_RECORD.pack(
        0x06054B50, 0, 0, count, count, size, offset, 0
    )


def _project_receipt_key(path: str) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                or info.st_uid not in (0, os.geteuid()) or info.st_size != 32):
            raise ValueError("Invalid project transfer key")
        key = os.read(fd, 33)
        if len(key) != 32:
            raise ValueError("Invalid project transfer key")
        return key
    finally:
        os.close(fd)


def project_receipt(key: bytes, owner: str, digest: str) -> str:
    """Bind the archive to a verified account without putting an account ID in it."""
    if len(key) != 32 or not owner or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid project transfer.")
    scope = json.dumps(["coresome-project-v1", owner, digest], separators=(",", ":")).encode()
    return hmac.digest(key, scope, "sha256").hex()


def privacy_hash(value: str) -> str:
    return hashlib.sha256(
        ("coresome-gateway-audit-v1:" + value).encode("utf-8")
    ).hexdigest()


def _split_cookie(value: str) -> tuple[str, str]:
    if "=" not in value:
        return "", value
    name, raw = value.split("=", 1)
    return name.strip(), raw.strip()


class GatewayRuntime:
    def __init__(
        self,
        config: dict[str, Any],
        store: GatewayStore,
        commercial: CommercialClient,
        leases: LeaseManager,
    ) -> None:
        self.config = config
        self.store = store
        self.commercial = commercial
        self.leases = leases
        self.inference = InferenceGateway(config, commercial, leases)
        self._lock = threading.RLock()
        self._authorization_cache: dict[
            str, tuple[float, dict[str, Any]]
        ] = {}
        self._closers: dict[str, set[Any]] = {}
        self._websockets_by_user: dict[str, int] = {}
        self._websockets_by_deployment: dict[str, int] = {}
        self._rate: dict[tuple[str, str, int], int] = {}
        self._uploads = threading.BoundedSemaphore(
            max(1, int(config.get("max_global_uploads", 8)))
        )
        self._jupyter_http_slots = threading.BoundedSemaphore(
            max(1, int(config.get("jupyter_http_concurrency", 8)))
        )
        self.storyboard_slots = threading.BoundedSemaphore(2)
        self._application_archives: dict[
            str, tuple[float, str, list[tuple[str, str, int]]]
        ] = {}
        self._stop = threading.Event()
        self._cleanup = threading.Thread(
            target=self._cleanup_loop,
            name="coresome-gateway-cleanup",
            daemon=True,
        )
        self._cleanup.start()

    def _cleanup_loop(self) -> None:
        while not self._stop.wait(15):
            try:
                self.store.cleanup_expired()
                self._prune_rate_limits()
                if self.inference.enabled:
                    self.leases.prune_expired("inference:")
                now = time.time()
                with self._lock:
                    self._application_archives = {
                        key: value
                        for key, value in self._application_archives.items()
                        if value[0] > now
                    }
            except Exception:
                LOG.warning("gateway maintenance failed")

    def _prune_rate_limits(self) -> None:
        window = max(
            1, int(self.config.get("request_rate_window_s", 10))
        )
        current = int(time.time() // window)
        with self._lock:
            self._rate = {
                key: value
                for key, value in self._rate.items()
                if key[2] >= current - 1
            }

    def close(self) -> None:
        self._stop.set()
        self.leases.close_all()

    def rate_allowed(self, session_id: str, bucket: str) -> bool:
        window = max(
            1, int(self.config.get("request_rate_window_s", 10))
        )
        limit = max(1, int(self.config.get("request_rate_limit", 180)))
        key = (session_id, bucket, int(time.time() // window))
        with self._lock:
            count = self._rate.get(key, 0) + 1
            self._rate[key] = count
            return count <= limit

    def register_closer(
        self,
        *,
        session_id: str,
        closer: Any,
        user_id: str | None = None,
        deployment_id: str | None = None,
        websocket: bool = False,
    ) -> None:
        with self._lock:
            if websocket:
                user_count = self._websockets_by_user.get(user_id or "", 0)
                deployment_count = self._websockets_by_deployment.get(
                    deployment_id or "", 0
                )
                if user_count >= int(
                    self.config.get("max_websockets_per_user", 24)
                ):
                    raise PermissionError(
                        "WebSocket session quota reached for this account"
                    )
                if deployment_count >= int(
                    self.config.get(
                        "max_websockets_per_deployment", 8
                    )
                ):
                    raise PermissionError(
                        "WebSocket session quota reached for this instance"
                    )
                self._websockets_by_user[user_id or ""] = user_count + 1
                self._websockets_by_deployment[
                    deployment_id or ""
                ] = (deployment_count + 1)
            self._closers.setdefault(session_id, set()).add(closer)

    def unregister_closer(
        self,
        *,
        session_id: str,
        closer: Any,
        user_id: str | None = None,
        deployment_id: str | None = None,
        websocket: bool = False,
    ) -> None:
        with self._lock:
            closers = self._closers.get(session_id)
            if closers is not None:
                closers.discard(closer)
                if not closers:
                    self._closers.pop(session_id, None)
            if websocket:
                for mapping, key in (
                    (self._websockets_by_user, user_id or ""),
                    (
                        self._websockets_by_deployment,
                        deployment_id or "",
                    ),
                ):
                    count = max(0, mapping.get(key, 0) - 1)
                    if count:
                        mapping[key] = count
                    else:
                        mapping.pop(key, None)

    def disconnect(self, session_ids: list[str]) -> None:
        with self._lock:
            closers = [
                closer
                for session_id in session_ids
                for key, values in self._closers.items()
                if key == session_id or key.startswith(session_id + ":")
                for closer in values
            ]
            for session_id in session_ids:
                self._authorization_cache.pop(session_id, None)
        for closer in closers:
            try:
                closer()
            except Exception:
                pass
        self.leases.release_many(session_ids)

    def issue_application_archive(
        self,
        session_id: str,
        entries: list[tuple[str, str, int]],
    ) -> tuple[str, float]:
        token = secrets.token_hex(24)
        expires_at = time.time() + APPLICATION_ARCHIVE_TTL_S
        with self._lock:
            if len(self._application_archives) >= 256:
                oldest = min(
                    self._application_archives,
                    key=lambda key: self._application_archives[key][0],
                )
                self._application_archives.pop(oldest, None)
            self._application_archives[token] = (
                expires_at,
                session_id,
                list(entries),
            )
        return token, expires_at

    def consume_application_archive(
        self, token: str, session_id: str
    ) -> list[tuple[str, str, int]]:
        with self._lock:
            value = self._application_archives.pop(token, None)
        if value is None:
            raise ServiceClientError(
                404, "The download archive has expired or was already used"
            )
        expires_at, owner_session, entries = value
        if expires_at <= time.time() or owner_session != session_id:
            raise ServiceClientError(
                403, "The download archive is not valid for this session"
            )
        return entries

    def authorize(self, session: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
        session_id = str(session["id"])
        cache_ttl = max(
            0.0,
            min(
                float(self.config.get("authorization_cache_s", 1.0)),
                5.0,
            ),
        )
        now = time.monotonic()
        with self._lock:
            cached = self._authorization_cache.get(session_id)
            if not force and cached and cached[0] > now:
                return cached[1]
        try:
            result = self.commercial.authorize(
                str(session["authorization_id"])
            )
        except ServiceClientError:
            result = {
                "active": False,
                "reason": "authorization_service_unavailable",
            }
        valid = bool(
            result.get("active")
            and str(result.get("user_id") or "") == session["user_id"]
            and str(result.get("deployment_id") or "")
            == session["deployment_id"]
            and str(result.get("infra_instance_id") or "")
            == session["infra_instance_id"]
            and str(result.get("workspace_path_id") or "")
            == session["workspace_path_id"]
            and str(result.get("tool") or "") == session["tool"]
            and str(result.get("application_kind") or "")
            == str(session.get("application_kind") or "")
        )
        normalized = {**result, "active": valid}
        with self._lock:
            self._authorization_cache[session_id] = (
                now + cache_ttl,
                normalized,
            )
        if not valid:
            self.store.revoke_authorization(
                str(session["authorization_id"]),
                str(result.get("reason") or "authorization_denied"),
            )
            self.disconnect([session_id])
        return normalized

    def acquire_upload(self) -> bool:
        return self._uploads.acquire(blocking=False)

    def release_upload(self) -> None:
        self._uploads.release()

    def acquire_jupyter_http(self) -> bool:
        return self._jupyter_http_slots.acquire(timeout=15)

    def release_jupyter_http(self) -> None:
        self._jupyter_http_slots.release()


class GatewayHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        role: str,
        context: dict[str, Any],
    ) -> None:
        self.role = role
        self.context = context
        self.connection_slots = threading.BoundedSemaphore(
            max(8, int(context["config"].get("max_connections", 128)))
        )
        super().__init__(address, Handler)

    def process_request(self, request, client_address) -> None:
        if not self.connection_slots.acquire(blocking=False):
            try:
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
                )
            except OSError:
                pass
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connection_slots.release()


class Handler(BaseHTTPRequestHandler):
    server: GatewayHTTPServer
    server_version = "CoresomeGateway/1.0"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    @property
    def role(self) -> str:
        return self.server.role

    @property
    def config(self) -> dict[str, Any]:
        return self.server.context["config"]

    @property
    def store(self) -> GatewayStore:
        return self.server.context["store"]

    @property
    def runtime(self) -> GatewayRuntime:
        return self.server.context["runtime"]

    @property
    def leases(self) -> LeaseManager:
        return self.server.context["leases"]

    @property
    def expected_origin(self) -> str:
        if self.role == "jupyter":
            return str(self.config["jupyter_origin"]).rstrip("/")
        return str(self.config["workspace_origin"]).rstrip("/")

    @property
    def allowed_origins(self) -> set[str]:
        key = "jupyter_origins" if self.role == "jupyter" else "workspace_origins"
        values = self.config.get(key) or [self.expected_origin]
        return {str(value).rstrip("/") for value in values}

    def _request_origin(self) -> str:
        origin = self.headers.get("Origin", "").rstrip("/")
        if origin in self.allowed_origins:
            return origin
        forwarded = self.headers.get("X-Forwarded-Proto", "").casefold()
        host = self.headers.get("Host", "")
        if forwarded in {"http", "https"} and host:
            candidate = f"{forwarded}://{host}".rstrip("/")
            if candidate in self.allowed_origins:
                return candidate
        return self.expected_origin

    def log_message(self, _fmt: str, *_args: object) -> None:
        # Customer file names and Jupyter paths can contain private data.
        LOG.info("gateway %s request", self.command)

    def _ip_hash(self) -> str:
        return privacy_hash(self.client_address[0])

    def _cookie_header(
        self, name: str, value: str, *, path: str, max_age: int
    ) -> str:
        suffix = "; Secure" if self.config.get("cookie_secure", True) else ""
        return (
            f"{name}={value}; Path={path}; Max-Age={max_age}; "
            f"HttpOnly; SameSite=Strict{suffix}"
        )

    def _csrf_cookie_header(
        self, name: str, value: str, *, path: str, max_age: int
    ) -> str:
        suffix = "; Secure" if self.config.get("cookie_secure", True) else ""
        return (
            f"{name}={value}; Path={path}; Max-Age={max_age}; "
            f"SameSite=Strict{suffix}"
        )

    def _cookies(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for part in self.headers.get("Cookie", "").split(";"):
            if "=" not in part:
                continue
            name, value = part.strip().split("=", 1)
            if name:
                result[name] = value
        return result

    @staticmethod
    def _session_cookie_name(
        deployment_id: str, tool: str
    ) -> str:
        digest = hashlib.sha256(
            f"{deployment_id}:{tool}".encode("utf-8")
        ).hexdigest()[:16]
        return f"coresome_ws_{digest}"

    @staticmethod
    def _csrf_cookie_name(deployment_id: str, tool: str) -> str:
        digest = hashlib.sha256(
            f"{deployment_id}:{tool}:csrf".encode("utf-8")
        ).hexdigest()[:16]
        return f"coresome_csrf_{digest}"

    def _common_headers(
        self,
        *,
        content_type: str,
        cache: str = "no-store",
        csp: str | None = None,
        frame: str = "DENY",
    ) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", frame)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        if csp:
            self.send_header("Content-Security-Policy", csp)
        self.send_header("Connection", "close")
        self.close_connection = True

    def _embedded_frame_ancestors(self) -> str:
        """Return only the configured Coresome dashboard origins.

        Terminal and File Manager use a resizable iframe in the instance page.
        Public hosting can use the same origin, while the private deployment
        uses distinct dashboard and workspace origins. Application and Jupyter
        documents do not use this allowlist.
        """
        candidates = [self.config.get("commercial_origin")]
        candidates.extend(self.config.get("workspace_origins") or [])
        allowed = ["'self'"]
        for candidate in candidates:
            text = str(candidate or "").strip()
            if not text:
                continue
            parsed = urllib.parse.urlsplit(text)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                continue
            origin = f"{parsed.scheme}://{parsed.netloc.lower()}"
            if origin not in allowed:
                allowed.append(origin)
        return " ".join(allowed)

    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(
            payload, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        self.send_response(status)
        self._common_headers(
            content_type="application/json; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error_json(
        self, status: int, code: str, message: str
    ) -> None:
        self.send_json(
            status, {"error": code, "message": message}
        )

    def _check_origin(self, *, required: bool = True) -> None:
        origin = self.headers.get("Origin", "")
        if not origin and not required:
            return
        if origin.rstrip("/") not in self.allowed_origins:
            raise ServiceClientError(
                403, "Request origin is not allowed"
            )

    def _read_body(self, maximum: int) -> bytes:
        if self.headers.get("Transfer-Encoding"):
            raise ServiceClientError(
                400, "Chunked browser request bodies are not supported"
            )
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError as error:
            raise ServiceClientError(
                400, "Invalid Content-Length"
            ) from error
        if length < 0 or length > maximum:
            raise ServiceClientError(413, "Request body is too large")
        return self.rfile.read(length) if length else b""

    def _read_json(self) -> dict[str, Any]:
        raw = self._read_body(
            int(self.config.get("json_max_bytes", 262_144))
        )
        if not raw:
            return {}
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ServiceClientError(400, "Invalid JSON body") from error
        if not isinstance(value, dict):
            raise ServiceClientError(
                400, "JSON body must be an object"
            )
        return value

    def _service_authorized(self) -> bool:
        expected = self.server.context["service_token"]
        provided = self.headers.get("Authorization", "")
        return hmac.compare_digest(
            provided, f"Bearer {expected}"
        )

    def _require_service(self) -> None:
        if self.role not in {"workspace", "internal"} or not self._service_authorized():
            raise ServiceClientError(
                403, "Gateway service authentication is required"
            )

    def _authenticate_session(
        self,
        *,
        deployment_id: str,
        tool: str,
        origin_role: str,
    ) -> dict[str, Any]:
        cookie_name = self._session_cookie_name(deployment_id, tool)
        token = self._cookies().get(cookie_name, "")
        session = self.store.authenticate_session(token)
        if session is None:
            raise ServiceClientError(
                401, "Browser workspace session is missing or expired"
            )
        if (
            session["deployment_id"] != deployment_id
            or session["tool"] != tool
            or session["origin_role"] != origin_role
        ):
            raise ServiceClientError(
                403, "Browser workspace session scope does not match"
            )
        if not self.runtime.authorize(session)["active"]:
            raise ServiceClientError(
                403,
                "Browser workspace access was revoked or the instance is not READY",
            )
        return session

    def _require_csrf(self, session: dict[str, Any]) -> None:
        self._check_origin(required=True)
        scope = (
            str(session["workspace_path_id"])
            if str(session.get("tool") or "") == "jupyter"
            else str(session["deployment_id"])
        )
        cookie_name = self._csrf_cookie_name(
            scope, str(session["tool"])
        )
        cookie_value = self._cookies().get(cookie_name, "")
        header_value = self.headers.get("X-Coresome-CSRF", "")
        expected = str(session["csrf_token"])
        if not (
            cookie_value
            and header_value
            and hmac.compare_digest(cookie_value, header_value)
            and hmac.compare_digest(header_value, expected)
        ):
            raise ServiceClientError(
                403, "Workspace CSRF validation failed"
            )

    def _serve_bytes(
        self,
        body: bytes,
        content_type: str,
        *,
        cache: str,
        csp: str | None,
        frame: str = "DENY",
    ) -> None:
        self.send_response(HTTPStatus.OK)
        self._common_headers(
            content_type=content_type,
            cache=cache,
            csp=csp,
            frame=frame,
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _serve_ui(self, path: str) -> None:
        static_root = Path(self.config["static_dir"]).resolve()
        relative = path.lstrip("/")
        candidate = (static_root / relative).resolve()
        if static_root not in candidate.parents or not candidate.is_file():
            raise ServiceClientError(404, "Workspace asset not found")
        content_type = (
            mimetypes.guess_type(candidate.name)[0]
            or "application/octet-stream"
        )
        if candidate.name == "index.html":
            content_type = "text/html; charset=utf-8"
            cache = "no-store"
        else:
            cache = "public, max-age=31536000, immutable"
        frame = "DENY"
        csp = (
            "default-src 'self'; script-src 'self'; style-src 'self' "
            "'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
            "connect-src 'self'; worker-src 'self' blob:; object-src 'none'; "
            "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        if candidate.name == "index.html":
            frame = "SAMEORIGIN"
            csp = (
                "default-src 'self'; script-src 'self'; style-src 'self' "
                "'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
                "connect-src 'self'; worker-src 'self' blob:; object-src 'none'; "
                "base-uri 'self'; frame-ancestors "
                + self._embedded_frame_ancestors()
                + "; form-action 'self'"
            )
        self._serve_bytes(
            candidate.read_bytes(),
            content_type,
            cache=cache,
            csp=csp,
            frame=frame,
        )

    def handle_expect_100(self) -> bool:
        if self.role == "jupyter" and self.path.startswith("/inference/"):
            self.close_connection = True
            self.send_error_json(400, "INVALID_REQUEST", "Use a fixed-length JSON request.")
            return False
        return super().handle_expect_100()

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if self.role == "jupyter" and path.startswith("/inference/"):
            self.runtime.inference.serve(self)
            return
        try:
            if path == "/healthz":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "role": self.role,
                        "time": time.time(),
                    },
                )
                return
            if path == "/connect":
                self._serve_gateway_static("connect.html")
                return
            if path == "/connect.js":
                self._serve_gateway_static("connect.js")
                return
            if path.startswith("/static-brand/"):
                asset = path.removeprefix("/static-brand/")
                if asset not in BRAND_ASSETS:
                    raise ServiceClientError(404, "Gateway asset not found")
                self._serve_gateway_static("brand/" + asset)
                return
            if self.role == "workspace":
                if path.startswith("/workspace-ui/"):
                    self._serve_ui(path.removeprefix("/workspace-ui/"))
                    return
                if path.startswith("/assets/"):
                    self._serve_ui(path)
                    return
                match = re.fullmatch(
                    r"/w/([A-Za-z0-9_-]{6,120})/(terminal|files)",
                    path,
                )
                if match:
                    deployment_id, tool = match.groups()
                    self._authenticate_session(
                        deployment_id=deployment_id,
                        tool=tool,
                        origin_role="workspace",
                    )
                    self._serve_ui("/index.html")
                    return
                if path.startswith("/w/"):
                    self._handle_workspace_get(parsed)
                    return
                raise ServiceClientError(404, "Resource not found")
            if path.startswith("/workspace/"):
                self._handle_jupyter(parsed)
                return
            raise ServiceClientError(404, "Resource not found")
        except ServiceClientError as error:
            self.send_error_json(error.status, "REQUEST_DENIED", str(error))
        except Exception:
            LOG.exception("gateway GET failed")
            self.send_error_json(
                500,
                "INTERNAL_ERROR",
                "The request could not be completed",
            )

    def do_POST(self) -> None:
        self._handle_write("POST")

    def do_PUT(self) -> None:
        self._handle_write("PUT")

    def do_DELETE(self) -> None:
        self._handle_write("DELETE")

    def _handle_write(self, method: str) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if self.role == "jupyter" and path.startswith("/inference/"):
            self.runtime.inference.serve(self)
            return
        try:
            if path.startswith("/internal/"):
                self._handle_internal(method, path)
                return
            if path == "/session/consume" and method == "POST":
                self._consume_session()
                return
            if self.role == "workspace" and path.startswith("/w/"):
                self._handle_workspace_write(method, path)
                return
            if self.role == "jupyter" and path.startswith("/workspace/"):
                self._handle_jupyter(urllib.parse.urlsplit(self.path))
                return
            raise ServiceClientError(404, "Resource not found")
        except ServiceClientError as error:
            self.send_error_json(error.status, "REQUEST_DENIED", str(error))
        except Exception:
            LOG.exception("gateway write failed")
            self.send_error_json(
                500,
                "INTERNAL_ERROR",
                "The request could not be completed",
            )

    def _serve_gateway_static(self, name: str) -> None:
        root = (Path(__file__).resolve().parent / "static").resolve()
        candidate = (root / name).resolve()
        if root not in candidate.parents or not candidate.is_file():
            raise ServiceClientError(404, "Gateway asset not found")
        body = candidate.read_bytes()
        frame = "DENY"
        csp = (
            "default-src 'self'; script-src 'self'; style-src 'self' "
            "'unsafe-inline'; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'none'"
        )
        if name == "connect.html":
            script = (root / "connect.js").read_text(encoding="utf-8")
            body = body.replace(
                b"<!-- CONNECT_SCRIPT -->",
                f"<script>{script}</script>".encode("utf-8"),
            )
            frame = "SAMEORIGIN"
            csp = (
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors "
                + self._embedded_frame_ancestors()
                + "; form-action 'none'"
            )
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
        }.get(candidate.suffix, "application/octet-stream")
        self._serve_bytes(
            body,
            content_type,
            cache="no-store",
            csp=csp,
            frame=frame,
        )

    def _consume_session(self) -> None:
        self._check_origin(required=True)
        body = self._read_json()
        code = str(body.get("code") or "")
        if code.startswith("code="):
            fragment = urllib.parse.parse_qs(code, keep_blank_values=False)
            code = (fragment.get("code") or [""])[0]
        if not SAFE_TOKEN_RE.fullmatch(code):
            raise ServiceClientError(
                400, "The one-time workspace code is invalid"
            )
        try:
            session = self.store.consume_grant(
                code,
                origin_role=self.role,
                session_max_s=int(
                    self.config.get("workspace_session_max_s", 28_800)
                ),
                ip_hash=self._ip_hash(),
            )
        except LookupError:
            raise ServiceClientError(
                403, "This workspace link is expired or already used"
            )
        authorized = self.runtime.authorize(session)
        if not authorized.get("active"):
            self.runtime.disconnect([session["id"]])
            raise ServiceClientError(
                403, "Workspace access is no longer authorized"
            )
        max_age = max(
            0,
            int(float(session["expires_at"]) - time.time()),
        )
        cookie_path = (
            f"/workspace/{session['workspace_path_id']}"
            if session["tool"] == "jupyter"
            else f"/w/{session['deployment_id']}"
        )
        if not COOKIE_PATH_RE.fullmatch(cookie_path):
            raise ServiceClientError(500, "Workspace cookie path is invalid")
        cookie_scope = (
            str(session["workspace_path_id"])
            if session["tool"] == "jupyter"
            else str(session["deployment_id"])
        )
        session_cookie = self._session_cookie_name(
            cookie_scope, session["tool"]
        )
        csrf_cookie = self._csrf_cookie_name(
            cookie_scope, session["tool"]
        )
        self.send_response(HTTPStatus.CREATED)
        self._common_headers(
            content_type="application/json; charset=utf-8"
        )
        self.send_header(
            "Set-Cookie",
            self._cookie_header(
                session_cookie,
                str(session["browser_token"]),
                path=cookie_path,
                max_age=max_age,
            ),
        )
        self.send_header(
            "Set-Cookie",
            self._csrf_cookie_header(
                csrf_cookie,
                str(session["csrf_token"]),
                path=cookie_path,
                max_age=max_age,
            ),
        )
        next_path = (
            f"/workspace/{session['workspace_path_id']}/"
            if session["tool"] == "jupyter"
            else f"/w/{session['deployment_id']}/{session['tool']}"
        )
        body_bytes = json.dumps(
            {
                "next": next_path,
                "csrf_cookie": csrf_cookie,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def _handle_internal(
        self, method: str, path: str
    ) -> None:
        self._require_service()
        if method != "POST":
            raise ServiceClientError(405, "Method not allowed")
        body = self._read_json()
        if path == "/internal/v1/grants":
            self._internal_create_grant(body)
            return
        if path == "/internal/v1/revoke":
            authorization_id = str(
                body.get("authorization_id") or ""
            )
            if not authorization_id:
                raise ServiceClientError(
                    400, "authorization_id is required"
                )
            sessions = self.store.revoke_authorization(
                authorization_id,
                str(body.get("reason") or "authorization_revoked"),
                ip_hash=self._ip_hash(),
            )
            self.runtime.disconnect(sessions)
            self.send_json(
                HTTPStatus.OK,
                {"revoked_sessions": len(sessions)},
            )
            return
        if path == "/internal/v1/revoke-authorizations":
            raw_ids = body.get("authorization_ids")
            if not isinstance(raw_ids, list) or len(raw_ids) > 256:
                raise ServiceClientError(
                    400, "authorization_ids must be a bounded list"
                )
            sessions = self.store.revoke_authorizations(
                [str(item) for item in raw_ids],
                str(body.get("reason") or "authorizations_revoked"),
                ip_hash=self._ip_hash(),
            )
            self.runtime.disconnect(sessions)
            self.send_json(
                HTTPStatus.OK,
                {"revoked_sessions": len(sessions)},
            )
            return
        if path == "/internal/v1/revoke-scope":
            sessions = self.store.revoke_scope(
                reason=str(body.get("reason") or "scope_revoked"),
                user_id=str(body.get("user_id") or "") or None,
                session_hash=str(body.get("session_hash") or "")
                or None,
                deployment_id=str(body.get("deployment_id") or "")
                or None,
                ip_hash=self._ip_hash(),
            )
            self.runtime.disconnect(sessions)
            broker = self.server.context.get("public_ssh")
            if broker is not None and (
                body.get("user_id") or body.get("deployment_id")
            ):
                broker.revoke_scope(
                    reason=str(body.get("reason") or "scope_revoked"),
                    user_id=str(body.get("user_id") or "") or None,
                    deployment_id=str(body.get("deployment_id") or "")
                    or None,
                    ip_hash=self._ip_hash(),
                )
            self.send_json(
                HTTPStatus.OK,
                {"revoked_sessions": len(sessions)},
            )
            return
        if path == "/internal/v1/revoke-public-ssh-key":
            broker = self.server.context.get("public_ssh")
            if broker is None:
                self.send_json(
                    HTTPStatus.OK,
                    {"revoked": 0, "public_ssh_enabled": False},
                )
                return
            user_id = str(body.get("user_id") or "")
            fingerprint = str(body.get("key_fingerprint") or "")
            if not user_id or not fingerprint.startswith("SHA256:"):
                raise ServiceClientError(
                    400, "user_id and key_fingerprint are required"
                )
            result = broker.revoke_scope(
                reason=str(body.get("reason") or "ssh_key_revoked"),
                user_id=user_id,
                key_fingerprint=fingerprint,
                ip_hash=self._ip_hash(),
            )
            self.send_json(HTTPStatus.OK, result)
            return
        raise ServiceClientError(404, "Resource not found")

    def _internal_create_grant(
        self, body: dict[str, Any]
    ) -> None:
        required = {
            "authorization_id",
            "user_id",
            "session_hash",
            "deployment_id",
            "infra_instance_id",
            "workspace_path_id",
            "tool",
            "expires_at",
        }
        missing = sorted(key for key in required if body.get(key) in (None, ""))
        if missing:
            raise ServiceClientError(
                400,
                "Workspace grant metadata is incomplete: "
                + ", ".join(missing),
            )
        tool = str(body["tool"])
        if tool not in {"terminal", "files", "jupyter"}:
            raise ServiceClientError(400, "Unsupported workspace tool")
        application_kind = str(body.get("application_kind") or "")
        if application_kind and (
            tool != "jupyter"
            or application_kind not in {"comfyui", "ollama", "audio", "training"}
        ):
            raise ServiceClientError(
                400, "Unsupported application workspace kind"
            )
        if not PATH_ID_RE.fullmatch(str(body["workspace_path_id"])):
            raise ServiceClientError(
                400, "Workspace path identifier is invalid"
            )
        origin_role = "jupyter" if tool == "jupyter" else "workspace"
        default_origin = (
            str(self.config["jupyter_origin"])
            if origin_role == "jupyter"
            else str(self.config["workspace_origin"])
        ).rstrip("/")
        origin = str(body.get("grant_origin") or default_origin).rstrip("/")
        configured_origins = (
            self.config.get("jupyter_origins")
            if origin_role == "jupyter"
            else self.config.get("workspace_origins")
        ) or [default_origin]
        allowed = {
            str(item).rstrip("/") for item in configured_origins
        }
        if origin not in allowed:
            raise ServiceClientError(
                400, "Workspace grant origin is not allowed"
            )
        payload = dict(body)
        if application_kind:
            payload["application_kind"] = application_kind
        theme_preference = str(body.get("theme_preference") or "dark").strip().lower()
        if theme_preference == "system":
            theme_preference = "dark"
        if theme_preference not in {"light", "dark"}:
            raise ServiceClientError(
                400, "Unsupported workspace theme preference"
            )
        try:
            code, grant = self.store.create_grant(
                payload,
                origin_role=origin_role,
                connect_ttl_s=int(
                    self.config.get("connect_code_ttl_s", 60)
                ),
                ip_hash=self._ip_hash(),
            )
        except ValueError as error:
            raise ServiceClientError(400, str(error)) from error
        self.send_json(
            HTTPStatus.CREATED,
            {
                "id": grant["id"],
                # The code is in the URL fragment so it never reaches a
                # reverse-proxy access log and is consumed exactly once.
                "url": (
                    f"{origin}/connect#"
                    + urllib.parse.urlencode(
                        {"code": code, "theme": theme_preference}
                    )
                ),
                "expires_at": grant["expires_at"],
            },
        )

    def _workspace_route(
        self, path: str
    ) -> tuple[str, str, str]:
        match = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/(terminal|files|api)(/.*)?",
            path,
        )
        if not match:
            raise ServiceClientError(404, "Resource not found")
        deployment_id, area, remainder = match.groups()
        tool = "files" if area in {"api", "files"} else "terminal"
        return deployment_id, tool, remainder or ""

    def _handle_workspace_get(
        self, parsed: urllib.parse.SplitResult
    ) -> None:
        path = parsed.path
        match = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/(terminal|files)/api/session",
            path,
        )
        if match:
            deployment_id, tool = match.groups()
            session = self._authenticate_session(
                deployment_id=deployment_id,
                tool=tool,
                origin_role="workspace",
            )
            if not self.runtime.rate_allowed(
                session["id"], "http"
            ):
                raise ServiceClientError(
                    429, "Workspace request rate limit reached"
                )
            self.send_json(
                HTTPStatus.OK,
                {
                    "deployment_id": deployment_id,
                    "tool": tool,
                    "csrf_cookie": self._csrf_cookie_name(
                        deployment_id, tool
                    ),
                    "csrf_token": session["csrf_token"],
                    "expires_at": session["expires_at"],
                },
            )
            return
        ws_match = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/ws/terminal", path
        )
        if ws_match:
            self._terminal_websocket(ws_match.group(1))
            return
        upload_status = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/files/api/uploads/([a-f0-9]{32})",
            path,
        )
        if upload_status:
            deployment_id, upload_id = upload_status.groups()
            session = self._authenticate_files_session(deployment_id)
            self.send_json(
                HTTPStatus.OK,
                self._workspace_command(
                    session,
                    {"op": "upload-status", "upload_id": upload_id},
                ),
            )
            return
        match = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/files/api/(list|usage|search|download|preview|archive)",
            path,
        )
        if match:
            deployment_id, operation = match.groups()
            session = self._authenticate_files_session(deployment_id)
            return self._files_get(
                session, operation, parsed.query
            )
        raise ServiceClientError(404, "Resource not found")

    def _authenticate_files_session(
        self, deployment_id: str
    ) -> dict[str, Any]:
        session = self._authenticate_session(
            deployment_id=deployment_id,
            tool="files",
            origin_role="workspace",
        )
        if not self.runtime.rate_allowed(session["id"], "http"):
            raise ServiceClientError(
                429, "Workspace request rate limit reached"
            )
        return session

    def _query(self, query: str) -> dict[str, str]:
        return {
            key: values[-1]
            for key, values in urllib.parse.parse_qs(
                query, keep_blank_values=True
            ).items()
        }

    def _workspace_command(
        self,
        session: dict[str, Any],
        request: dict[str, Any],
        *,
        body: bytes | None = None,
        timeout: float = 300,
    ) -> dict[str, Any]:
        lease = self.leases.acquire(
            str(session["id"]),
            str(session["infra_instance_id"]),
            "files",
        )
        holder: dict[str, Any] = {"process": None, "socket": self.connection}

        def close_operation() -> None:
            process = holder["process"]
            if process is not None and process.poll() is None:
                process.kill()
            try:
                holder["socket"].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        self.runtime.register_closer(
            session_id=str(session["id"]), closer=close_operation
        )
        try:
            value, _process = spawn_workspace_command(
                lease,
                request,
                body=body,
                timeout=timeout,
                on_process=lambda process: holder.__setitem__(
                    "process", process
                ),
            )
            return value
        except SshTransportError as error:
            raise ServiceClientError(502, str(error)) from error
        finally:
            self.runtime.unregister_closer(
                session_id=str(session["id"]),
                closer=close_operation,
            )

    def _files_get(
        self,
        session: dict[str, Any],
        operation: str,
        query_string: str,
    ) -> None:
        query = self._query(query_string)
        if operation == "download":
            self._download_file(session, query)
            return
        if operation == "preview":
            self._download_file(session, query, inline=True)
            return
        if operation == "archive":
            token = query.get("token", "")
            if not token:
                raise ServiceClientError(400, "Archive token is required")
            entries = self.runtime.consume_application_archive(
                token, str(session["id"])
            )
            self._stream_application_archive(
                session,
                session,
                entries,
                path_resolver=lambda value: str(value),
                audit_action="workspace.archive_completed",
            )
            return
        if operation == "list":
            request = {
                "op": "list",
                "path": query.get("path", "/"),
            }
        elif operation == "usage":
            request = {"op": "usage"}
        else:
            request = {
                "op": "search",
                "path": query.get("path", "/"),
                "query": query.get("query", ""),
            }
        self.send_json(
            HTTPStatus.OK,
            self._workspace_command(session, request),
        )

    def _download_file(
        self,
        session: dict[str, Any],
        query: dict[str, str],
        *,
        inline: bool = False,
    ) -> None:
        path = query.get("path", "")
        if not path:
            raise ServiceClientError(400, "A file path is required")
        offset = 0
        length: int | None = None
        range_header = self.headers.get("Range")
        partial = False
        if range_header:
            match = re.fullmatch(
                r"bytes=(\d+)-(\d*)", range_header.strip()
            )
            if not match:
                self._range_error()
                return
            offset = int(match.group(1))
            if match.group(2):
                end = int(match.group(2))
                if end < offset:
                    self._range_error()
                    return
                length = end - offset + 1
            partial = True
        request: dict[str, Any] = {
            "op": "download",
            "path": path,
            "offset": offset,
        }
        if length is not None:
            request["length"] = length
        lease = self.leases.acquire(
            str(session["id"]),
            str(session["infra_instance_id"]),
            "files",
        )
        closer = {"process": None, "socket": self.connection}

        def close_download() -> None:
            process = closer["process"]
            if process is not None and process.poll() is None:
                process.kill()
            try:
                closer["socket"].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        self.runtime.register_closer(
            session_id=str(session["id"]), closer=close_download
        )
        try:
            header, process = start_download(lease, request)
            closer["process"] = process
            size = int(header.get("size") or 0)
            start = int(header.get("offset") or 0)
            amount = int(header.get("length") or 0)
            entry = header.get("entry") or {}
            filename = str(entry.get("name") or "download")
            safe_name = filename.replace("\r", "").replace("\n", "")
            suffix = Path(safe_name).suffix.casefold()
            content_type = (
                APPLICATION_INLINE_TYPES.get(
                    suffix, "application/octet-stream"
                )
                if inline
                else "application/octet-stream"
            )
            disposition = "inline" if inline else "attachment"
            self.store.audit(
                "workspace.file_download_started",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"bytes": int(header.get("length") or 0)},
            )
            status = HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK
            self.send_response(status)
            self.send_header("Content-Length", str(amount))
            self.send_header("Accept-Ranges", "bytes")
            if partial:
                end = start + amount - 1 if amount else start
                self.send_header(
                    "Content-Range", f"bytes {start}-{end}/{size}"
                )
            self.send_header(
                "Content-Disposition",
                disposition
                + "; filename=\"download\"; filename*=UTF-8''"
                + urllib.parse.quote(safe_name, safe=""),
            )
            self._common_headers(
                content_type=content_type,
                csp="default-src 'none'; sandbox",
            )
            self.end_headers()
            remaining = amount
            assert process.stdout is not None
            last_check = time.monotonic()
            while remaining:
                chunk = process.stdout.read1(min(65_536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)
                if time.monotonic() - last_check >= 2.0:
                    if not self.runtime.authorize(session)["active"]:
                        process.kill()
                        return
                    last_check = time.monotonic()
            process.wait(timeout=10)
        except BrokenPipeError:
            closer["process"].kill()
        except SshTransportError as error:
            raise ServiceClientError(502, str(error)) from error
        finally:
            process = closer["process"]
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            self.runtime.unregister_closer(
                session_id=str(session["id"]), closer=close_download
            )

    def _range_error(self) -> None:
        self.send_json(
            HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
            {
                "error": "INVALID_RANGE",
                "message": "The requested download range is invalid",
            },
        )

    def _handle_workspace_write(
        self, method: str, path: str
    ) -> None:
        match = re.fullmatch(
            r"/w/([A-Za-z0-9_-]{6,120})/files/api/"
            r"(mkdir|rename|move|copy|delete|archive|uploads/init|uploads)"
            r"(?:/([a-f0-9]{32}))?",
            path,
        )
        if not match:
            raise ServiceClientError(404, "Resource not found")
        deployment_id = match.group(1)
        operation = match.group(2)
        upload_id = match.group(3)
        session = self._authenticate_files_session(deployment_id)
        self._require_csrf(session)
        if operation.startswith("uploads"):
            self._upload_write(
                session, method, operation, upload_id
            )
            return
        if method != "POST":
            raise ServiceClientError(405, "Method not allowed")
        body = self._read_json()
        if operation == "archive":
            raw_paths = body.get("paths")
            if (
                not isinstance(raw_paths, list)
                or not raw_paths
                or len(raw_paths) > APPLICATION_ARCHIVE_MAX_FILES
                or any(not isinstance(value, str) for value in raw_paths)
            ):
                raise ServiceClientError(
                    400, "Select between 1 and 100 workspace files"
                )
            entries: list[tuple[str, str, int]] = []
            total = 0
            for value in raw_paths:
                stat = self._workspace_command(
                    session, {"op": "stat", "path": value}
                )
                entry = stat.get("entry") or {}
                if (
                    entry.get("type") != "file"
                    or entry.get("unavailable")
                ):
                    raise ServiceClientError(
                        400, "ZIP downloads support regular files only"
                    )
                size = int(entry.get("size") or 0)
                total += size
                if total > APPLICATION_ARCHIVE_MAX_BYTES:
                    raise ServiceClientError(
                        413,
                        "The selected files are too large for one ZIP download",
                    )
                entries.append(
                    (
                        str(value),
                        str(entry.get("name") or Path(str(value)).name),
                        size,
                    )
                )
            token, expires_at = self.runtime.issue_application_archive(
                str(session["id"]), entries
            )
            self.store.audit(
                "workspace.archive_requested",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"count": len(entries), "bytes": total},
            )
            self.send_json(
                HTTPStatus.OK,
                {
                    "url": (
                        f"/w/{session['deployment_id']}"
                        f"/files/api/archive?token={token}"
                    ),
                    "count": len(entries),
                    "total_bytes": total,
                    "expires_at": expires_at,
                },
            )
            return
        if operation == "mkdir":
            request = {"op": "mkdir", "path": body.get("path")}
        elif operation in {"rename", "move"}:
            request = {
                "op": operation,
                "source": body.get("source"),
                "destination": body.get("destination"),
            }
        elif operation == "copy":
            request = {
                "op": "copy",
                "source": body.get("source"),
                "destination": body.get("destination"),
            }
        elif operation == "delete":
            request = {"op": "delete", "path": body.get("path")}
        else:
            raise ServiceClientError(404, "Resource not found")
        result = self._workspace_command(session, request)
        self.send_json(HTTPStatus.OK, result)

    def _upload_write(
        self,
        session: dict[str, Any],
        method: str,
        operation: str,
        upload_id: str,
        *,
        path_override: str = "",
    ) -> None:
        query = self._query(
            urllib.parse.urlsplit(self.path).query
        )
        if operation == "uploads/init" and method == "POST":
            body = self._read_json()
            candidate = str(body.get("upload_id") or "")
            if not UPLOAD_ID_RE.fullmatch(candidate):
                raise ServiceClientError(
                    400, "A 32-character hexadecimal upload identifier is required"
                )
            self._workspace_command(
                session,
                {"op": "cleanup", "max_age_s": 86_400},
            )
            result = self._workspace_command(
                session,
                {"op": "upload-status", "upload_id": candidate},
            )
            result["upload_id"] = candidate
            result["max_chunk_bytes"] = int(
                self.config.get(
                    "upload_chunk_max_bytes", 8 * 1024 * 1024
                )
            )
            self.send_json(HTTPStatus.CREATED, result)
            return
        if operation == "uploads" and method == "PUT":
            if not UPLOAD_ID_RE.fullmatch(upload_id):
                raise ServiceClientError(
                    400, "Upload identifier is invalid"
                )
            if not self.runtime.acquire_upload():
                raise ServiceClientError(
                    429, "The gateway upload concurrency limit is reached"
                )
            try:
                body = self._read_body(
                    int(
                        self.config.get(
                            "upload_chunk_max_bytes", 8 * 1024 * 1024
                        )
                    )
                )
            except BaseException:
                self.runtime.release_upload()
                raise
            path = path_override or query.get("path", "")
            try:
                offset = int(query.get("offset", "0"))
                expected_size = int(query.get("size", "0"))
            except ValueError as error:
                raise ServiceClientError(
                    400, "Upload range values must be integers"
                ) from error
            try:
                result = self._workspace_command(
                    session,
                    {
                        "op": "upload",
                        "upload_id": upload_id,
                        "path": path,
                        "offset": offset,
                        "length": len(body),
                        "expected_size": expected_size,
                        "final": query.get("final", "false").casefold()
                        == "true",
                        "sha256": query.get("sha256", ""),
                    },
                    body=body,
                    timeout=180,
                )
            finally:
                self.runtime.release_upload()
            if result.get("finalized"):
                self.store.audit(
                    "workspace.file_upload_completed",
                    actor_user_id=str(session["user_id"]),
                    target_type="deployment",
                    target_id=str(session["deployment_id"]),
                    ip_hash=self._ip_hash(),
                    detail={"bytes": int(result.get("offset") or 0)},
                )
            self.send_json(HTTPStatus.OK, result)
            return
        if operation == "uploads" and method == "DELETE":
            result = self._workspace_command(
                session,
                {"op": "discard-upload", "upload_id": upload_id},
            )
            self.send_json(HTTPStatus.OK, result)
            return
        raise ServiceClientError(405, "Method not allowed")

    def _terminal_websocket(
        self, deployment_id: str
    ) -> None:
        try:
            key = validate_upgrade(self.headers, self.allowed_origins)
        except WebSocketError as error:
            raise ServiceClientError(403, str(error)) from error
        session = self._authenticate_session(
            deployment_id=deployment_id,
            tool="terminal",
            origin_role="workspace",
        )
        if not self.runtime.rate_allowed(session["id"], "websocket"):
            raise ServiceClientError(
                429, "Workspace WebSocket rate limit reached"
            )
        connection_id = f"{session['id']}:terminal:{secrets.token_hex(8)}"
        lease = self.leases.acquire(
            connection_id,
            str(session["infra_instance_id"]),
            "terminal",
        )
        websocket = WebSocketConnection(
            self.connection,
            int(self.config.get("terminal_max_message_bytes", 65_536)),
        )
        child_pid = 0
        primary_closer: dict[str, Any] = {
            "websocket": websocket,
            "pid": 0,
        }

        def close_terminal() -> None:
            websocket.force_close()
            pid = int(primary_closer["pid"])
            if pid > 0:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass

        try:
            self.runtime.register_closer(
                session_id=str(session["id"]),
                closer=close_terminal,
                user_id=str(session["user_id"]),
                deployment_id=str(session["deployment_id"]),
                websocket=True,
            )
        except PermissionError as error:
            self.leases.release(connection_id)
            raise ServiceClientError(429, str(error)) from error
        self.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept_key(key))
        self.end_headers()
        self.close_connection = True
        self.store.audit(
            "workspace.terminal_connected",
            actor_user_id=str(session["user_id"]),
            target_type="deployment",
            target_id=str(session["deployment_id"]),
            ip_hash=self._ip_hash(),
            detail={"tool": "terminal"},
        )
        master_fd: int | None = None
        reader: threading.Thread | None = None
        stop_watchdog = threading.Event()
        watchdog: threading.Thread | None = None
        try:
            child_pid, master_fd = pty.fork()
            if child_pid == 0:
                argv = lease.command_argv(allocate_pty=True)
                environment = {
                    **ssh_environment(),
                    "TERM": "xterm-256color",
                    "COLORTERM": "truecolor",
                    "LANG": "C.UTF-8",
                }
                os.execve(argv[0], argv, environment)
            primary_closer["pid"] = child_pid
            fcntl.ioctl(
                master_fd,
                termios.TIOCSWINSZ,
                struct.pack("HHHH", 32, 120, 0, 0),
            )
            websocket.send_text(
                json.dumps(
                    {"type": "status", "state": "connected"},
                    separators=(",", ":"),
                )
            )

            def pty_reader() -> None:
                try:
                    while True:
                        data = os.read(master_fd, 65_536)
                        if not data:
                            break
                        websocket.send_binary(data)
                except (OSError, WebSocketError):
                    pass
                finally:
                    try:
                        websocket.send_text(
                            json.dumps(
                                {
                                    "type": "status",
                                    "state": "disconnected",
                                },
                                separators=(",", ":"),
                            )
                        )
                    except Exception:
                        pass
                    websocket.close()
                    websocket.force_close()

            reader = threading.Thread(
                target=pty_reader,
                name="coresome-terminal-output",
                daemon=True,
            )
            reader.start()

            def authorization_watchdog() -> None:
                while not stop_watchdog.wait(2.0):
                    if not self.runtime.authorize(session)["active"]:
                        close_terminal()
                        return

            watchdog = threading.Thread(
                target=authorization_watchdog,
                name="coresome-terminal-authorization",
                daemon=True,
            )
            watchdog.start()
            while True:
                message = websocket.receive()
                if message is None:
                    break
                opcode, payload = message
                if opcode == -1:
                    break
                if opcode == 1:
                    try:
                        control = json.loads(payload.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
                    if control.get("type") == "resize":
                        cols = max(20, min(int(control.get("cols", 120)), 400))
                        rows = max(5, min(int(control.get("rows", 32)), 200))
                        fcntl.ioctl(
                            master_fd,
                            termios.TIOCSWINSZ,
                            struct.pack("HHHH", rows, cols, 0, 0),
                        )
                elif opcode == 2:
                    view = memoryview(payload)
                    while view:
                        written = os.write(master_fd, view)
                        view = view[written:]
        finally:
            stop_watchdog.set()
            try:
                websocket.close()
            except Exception:
                pass
            if master_fd is not None:
                try:
                    os.close(master_fd)
                except OSError:
                    pass
            if child_pid > 0:
                try:
                    os.kill(child_pid, signal.SIGTERM)
                except OSError:
                    pass
                try:
                    os.waitpid(child_pid, 0)
                except ChildProcessError:
                    pass
            if reader is not None:
                reader.join(timeout=2)
            if watchdog is not None:
                watchdog.join(timeout=3)
            self.runtime.unregister_closer(
                session_id=str(session["id"]),
                closer=close_terminal,
                user_id=str(session["user_id"]),
                deployment_id=str(session["deployment_id"]),
                websocket=True,
            )
            self.leases.release(connection_id)
            self.store.audit(
                "workspace.terminal_disconnected",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"tool": "terminal"},
            )

    def _jupyter_session(
        self, path: str
    ) -> tuple[dict[str, Any], str]:
        match = re.fullmatch(
            r"/workspace/([0-9a-f]{32})(/.*)?", path
        )
        if not match:
            parts = [part for part in path.split("/") if part]
            LOG.info(
                "Jupyter route layout rejected segments=%s leading=%s next_length=%s",
                len(parts),
                parts[0] if parts else "",
                len(parts[1]) if len(parts) > 1 else 0,
            )
            raise ServiceClientError(404, "Resource not found")
        path_id, remainder = match.groups()
        cookie_name = self._session_cookie_name(path_id, "jupyter")
        token = self._cookies().get(cookie_name, "")
        session = self.store.authenticate_session(token)
        if (
            session is None
            or session["origin_role"] != "jupyter"
            or session["tool"] != "jupyter"
            or session["workspace_path_id"] != path_id
        ):
            raise ServiceClientError(
                401,
                "Jupyter workspace session is missing or expired",
            )
        if not self.runtime.authorize(session)["active"]:
            raise ServiceClientError(
                403, "Jupyter workspace access was revoked"
            )
        return session, remainder or "/"

    def _jupyter_request_bytes(
        self,
        session: dict[str, Any],
        *,
        upgrade: bool,
        body: bytes,
    ) -> bytes:
        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qsl(
            parsed.query, keep_blank_values=True
        )
        query = [
            (key, value)
            for key, value in query
            if key.casefold() != "token"
        ]
        target = urllib.parse.urlunsplit(
            ("", "", parsed.path, urllib.parse.urlencode(query), "")
        )
        lines = [f"{self.command} {target} HTTP/1.1"]
        hop_by_hop = {
            "host",
            "origin",
            "authorization",
            "proxy-authorization",
            "proxy-connection",
            "connection",
            "keep-alive",
            "transfer-encoding",
            "content-length",
            "te",
            "trailer",
        }
        if upgrade:
            hop_by_hop.discard("connection")
        for name, value in self.headers.items():
            lower = name.casefold()
            if lower.startswith("x-coresome-") or lower in hop_by_hop:
                continue
            lines.append(f"{name}: {value}")
        lines.append("Host: 127.0.0.1:8888")
        lines.append("Origin: http://127.0.0.1:8888")
        lines.append("Connection: Upgrade" if upgrade else "Connection: close")
        if not upgrade and (body or self.command in {"POST", "PUT", "PATCH"}):
            lines.append(f"Content-Length: {len(body)}")
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body

    def _handle_jupyter(
        self, parsed: urllib.parse.SplitResult
    ) -> None:
        upgrade = (
            self.headers.get("Upgrade", "").casefold() == "websocket"
        )
        if upgrade:
            try:
                validate_upgrade(self.headers, self.allowed_origins)
            except WebSocketError as error:
                raise ServiceClientError(403, str(error)) from error
        else:
            if self.command in {"POST", "PUT", "DELETE", "PATCH"}:
                self._check_origin(required=True)
        session, _remainder = self._jupyter_session(parsed.path)
        if session.get("application_kind"):
            self._handle_application(session, parsed, upgrade)
            return
        if not self.runtime.rate_allowed(
            session["id"], "jupyter:" + self.command
        ):
            raise ServiceClientError(
                429, "Jupyter request rate limit reached"
            )
        body = b""
        if not upgrade and self.command in {"POST", "PUT", "PATCH"}:
            body = self._read_body(
                int(self.config.get("upload_chunk_max_bytes", 8 * 1024 * 1024))
            )
        lease = self.leases.acquire(
            str(session["id"]),
            str(session["infra_instance_id"]),
            "jupyter",
        )
        request_bytes = self._jupyter_request_bytes(
            session, upgrade=upgrade, body=body
        )
        if upgrade:
            self._jupyter_websocket(session, lease, request_bytes)
            return
        idempotent = self.command in {"GET", "HEAD"}
        attempts = 3 if idempotent else 1
        for attempt in range(attempts):
            try:
                self._jupyter_http(session, lease, request_bytes)
                return
            except ServiceClientError as error:
                if (
                    error.status != 502
                    or not idempotent
                    or attempt + 1 >= attempts
                ):
                    raise
                time.sleep(0.15 * (attempt + 1))

    def _storyboard_provider(
        self, source: dict[str, Any], *, generate: bool,
    ) -> None:
        if source.get("application_kind") != "comfyui":
            raise ServiceClientError(404, "Storyboard planning is unavailable")
        if generate:
            self._require_csrf(source)
        if not self.runtime.rate_allowed(source["id"], "application:" + self.command):
            raise ServiceClientError(429, "Application request rate limit reached")
        targets = {
            session["deployment_id"]: session
            for session in self.store.storyboard_sessions(source)
        }
        if not generate:
            workspaces = []
            for target in targets.values():
                authorization = self.runtime.authorize(target)
                if authorization["active"]:
                    workspaces.append({
                        "id": target["deployment_id"], "name": authorization.get("deployment_name"),
                    })
            self.send_json(HTTPStatus.OK, {"workspaces": workspaces})
            return
        body = self._read_json()
        target_id = body.get("workspace")
        target = targets.get(target_id) if isinstance(target_id, str) else None
        if not target or not self.runtime.authorize(target)["active"]:
            raise ServiceClientError(404, "Open an authorized Ollama workspace to plan this storyboard")
        prompt = body.get("prompt")
        count = body.get("count")
        durations = body.get("durations")
        if (
            not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 2000
            or type(count) is not int or not 1 <= count <= 8
            or not isinstance(durations, list) or not 1 <= len(durations) <= 2
            or any(type(value) not in (int, float) or value not in (2.0417, 3.375) for value in durations)
        ):
            raise ServiceClientError(400, "Choose a story, scene count and supported clip duration")
        if not self.runtime.rate_allowed(target["id"], "application:POST"):
            raise ServiceClientError(429, "Ollama workspace request rate limit reached")
        payload = json.dumps({
            "model": "qwen2.5-coder:7b", "prompt": prompt, "count": count, "durations": durations,
        }).encode()
        if not self.runtime.storyboard_slots.acquire(blocking=False):
            raise ServiceClientError(429, "Storyboard planning is busy. Try again shortly.")
        try:
            lease = self.leases.acquire(str(target["id"]), str(target["infra_instance_id"]), "application")
            self.store.audit(
                "workspace.storyboard_requested", actor_user_id=str(source["user_id"]),
                target_type="deployment", target_id=str(target["deployment_id"]),
                ip_hash=self._ip_hash(), detail={"studio_deployment_id": source["deployment_id"]},
            )
            status, result = self._request_storyboard(source, target, lease, payload)
            self.send_json(status, result)
        finally:
            self.runtime.storyboard_slots.release()

    def _request_storyboard(self, source, target, lease, payload):
        process = subprocess.Popen(
            lease.command_argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, close_fds=True, env=ssh_environment(),
        )

        def close_request():
            if process.poll() is None:
                process.kill()

        class BridgeResponse:
            def makefile(self, _mode):
                return process.stdout

        registered = []
        finished = threading.Event()

        def watch_authorization():
            deadline = time.monotonic() + 210
            while not finished.wait(2):
                if time.monotonic() >= deadline or not all(
                    self.runtime.authorize(session)["active"] for session in (source, target)
                ):
                    close_request()
                    return

        watchdog = threading.Thread(target=watch_authorization, daemon=True)
        try:
            for session in (source, target):
                self.runtime.register_closer(
                    session_id=str(session["id"]), closer=close_request,
                    user_id=str(session["user_id"]), deployment_id=str(session["deployment_id"]),
                )
                registered.append(session)
            watchdog.start()
            assert process.stdin is not None
            process.stdin.write(
                b"POST /api/storyboard HTTP/1.1\r\nHost: 127.0.0.1:8899\r\n"
                b"Origin: http://127.0.0.1:8899\r\nConnection: close\r\n"
                b"Content-Type: application/json\r\nContent-Length: "
                + str(len(payload)).encode("ascii") + b"\r\n\r\n" + payload
            )
            process.stdin.close()
            with HTTPResponse(BridgeResponse()) as response:
                response.begin()
                data = response.read(32769)
                if len(data) > 32768 or response.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid storyboard response")
                result = json.loads(data)
                status = response.status
            if not all(self.runtime.authorize(session)["active"] for session in (source, target)):
                raise ServiceClientError(403, "Storyboard workspace access is no longer authorized")
            if status in (400, 409) and isinstance(result, dict) and isinstance(result.get("error"), str):
                raise ServiceClientError(status, result["error"][:240])
            if status != 200 or not isinstance(result, dict) or set(result) != {"scenes"}:
                raise ValueError("Invalid storyboard response")
            return HTTPStatus.OK, result
        except (HTTPException, OSError, ValueError) as error:
            raise ServiceClientError(502, "The Ollama workspace could not return a storyboard. Check the workspace and try again.") from error
        finally:
            finished.set()
            close_request()
            try:
                process.wait(timeout=2)
            finally:
                for session in registered:
                    self.runtime.unregister_closer(session_id=str(session["id"]), closer=close_request)

    def _handle_application(
        self,
        session: dict[str, Any],
        parsed: urllib.parse.SplitResult,
        upgrade: bool,
    ) -> None:
        path_id = str(session["workspace_path_id"])
        base = f"/workspace/{path_id}"
        if not upgrade and parsed.path == base + "/creator-planners" and self.command in {"GET", "POST"}:
            self._storyboard_provider(session, generate=self.command == "POST")
            return
        if not upgrade and self.command in {"GET", "HEAD"}:
            if parsed.path == base:
                self.send_response(HTTPStatus.PERMANENT_REDIRECT)
                self.send_header("Location", base + "/")
                self.send_header("Content-Length", "0")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            if parsed.path == base + "/":
                self._serve_application_asset("application.html")
                return
            if parsed.path == base + "/application.js":
                self._serve_application_asset("application.js")
                return
            if parsed.path == base + "/application-theme-init.js":
                self._serve_application_asset("application-theme-init.js")
                return
            if parsed.path in {base + "/image-studio.js", base + "/coresome-assets.js", base + "/image-export.js", base + "/image-render.js", base + "/image-studio.css"}:
                self._serve_application_asset(parsed.path.rsplit("/", 1)[-1])
                return
            if parsed.path == base + "/creator-editor.js":
                self._serve_application_asset("creator-editor.js")
                return
            if parsed.path == base + "/creator-studio.js":
                self._serve_application_asset("creator-studio.js")
                return
            if parsed.path == base + "/creator-budget" and self.command == "GET":
                if session.get("application_kind") != "comfyui":
                    raise ServiceClientError(404, "Creator budget is unavailable")
                if not self.runtime.rate_allowed(session["id"], "application:GET"):
                    raise ServiceClientError(429, "Application request rate limit reached")
                values = urllib.parse.parse_qs(parsed.query)
                raw = (values.get("seconds") or [""])[0]
                if raw and not re.fullmatch(r"[0-9]{1,6}", raw):
                    raise ServiceClientError(400, "Invalid generation duration")
                details = self.runtime.commercial.authorize(
                    str(session["authorization_id"]), creator_budget=True,
                    seconds=int(raw) if raw else None,
                )
                if (
                    not details.get("active")
                    or details.get("user_id") != session["user_id"]
                    or details.get("deployment_id") != session["deployment_id"]
                    or details.get("workspace_path_id") != path_id
                    or details.get("application_kind") != "comfyui"
                    or not isinstance(details.get("creator_budget"), dict)
                ):
                    raise ServiceClientError(404, "Creator budget is unavailable")
                self._serve_bytes(
                    json.dumps(details["creator_budget"], separators=(",", ":")).encode(),
                    "application/json; charset=utf-8", cache="no-store", csp=None,
                )
                return
            if parsed.path.startswith(base + "/brand/"):
                asset = parsed.path.removeprefix(base + "/brand/")
                if asset not in BRAND_ASSETS:
                    raise ServiceClientError(404, "Application asset not found")
                self._serve_application_asset("brand/" + asset)
                return
        files_prefix = base + "/files"
        if parsed.path == files_prefix or parsed.path.startswith(
            files_prefix + "/"
        ):
            if upgrade:
                raise ServiceClientError(
                    400, "WebSocket upgrades are not supported for file routes"
                )
            if self.command in {"GET", "HEAD"}:
                self._handle_application_files_get(
                    session, parsed, base
                )
            else:
                self._handle_application_files_write(
                    session, parsed, base
                )
            return
        prefix = base + "/proxy/"
        if not parsed.path.startswith(prefix):
            raise ServiceClientError(404, "Application route not found")
        if upgrade:
            try:
                validate_upgrade(self.headers, self.allowed_origins)
            except WebSocketError as error:
                raise ServiceClientError(403, str(error)) from error
        elif self.command in {"POST", "PUT", "DELETE", "PATCH"}:
            route = parsed.path.removeprefix(prefix)
            if route.startswith(("api/creator/", "api/training/")) or route in {
                "api/storyboard", "api/chat/stream", "api/chat/history", "api/chat/history/clear",
            }:
                self._require_csrf(session)
            else:
                self._check_origin(required=True)
        if not self.runtime.rate_allowed(
            session["id"], "application:" + self.command
        ):
            raise ServiceClientError(429, "Application request rate limit reached")
        body = b""
        if not upgrade and self.command in {"POST", "PUT", "PATCH"}:
            maximum = int(self.config.get("application_upload_max_bytes", 32 * 1024 * 1024))
            rendering = parsed.path.startswith(prefix + "api/creator/image/render/")
            if rendering or parsed.path in {prefix + "api/creator/references/upload", prefix + "api/creator/image/upload"}:
                if not self.runtime.acquire_upload():
                    raise ServiceClientError(429, "Too many uploads in progress")
                try:
                    body = self._read_body(min(maximum, (4 if rendering else 16) * 1024 * 1024))
                finally:
                    self.runtime.release_upload()
            elif parsed.path in {prefix + "api/chat/stream", prefix + "api/chat/history", prefix + "api/chat/history/clear"}:
                if session.get("application_kind") != "ollama":
                    raise ServiceClientError(404, "Chat is unavailable in this workspace")
                body = self._read_body(min(maximum, 128 * 1024))
            elif parsed.path.startswith(prefix + "api/training/"):
                if session.get("application_kind") != "training":
                    raise ServiceClientError(404, "Training is unavailable in this workspace")
                body = self._read_body(min(maximum, 16384))
            elif parsed.path.startswith(prefix + "api/creator/image/"):
                body = self._read_body(min(maximum, 512 * 1024))
            elif parsed.path.startswith(prefix + "api/creator/portable/"):
                body = self._read_body(min(maximum, 4096))
            else:
                body = self._read_body(maximum)
        lease = self.leases.acquire(
            str(session["id"]),
            str(session["infra_instance_id"]),
            "application",
        )
        request_bytes = self._application_request_bytes(
            session, parsed, upgrade=upgrade, body=body
        )
        if upgrade:
            self._jupyter_websocket(session, lease, request_bytes)
            return
        idempotent = self.command in {"GET", "HEAD"}
        attempts = 3 if idempotent else 1
        for attempt in range(attempts):
            try:
                self._jupyter_http(session, lease, request_bytes)
                return
            except ServiceClientError as error:
                if (
                    error.status != 502
                    or not idempotent
                    or attempt + 1 >= attempts
                ):
                    raise
                time.sleep(0.15 * (attempt + 1))

    @staticmethod
    def _application_filename(value: object) -> str:
        raw = str(value or "")
        if (
            not raw
            or len(raw) > 512
            or any(character in raw for character in "\x00\r\n")
        ):
            raise ServiceClientError(400, "Choose a valid file name")
        base = raw.replace("\\", "/").rsplit("/", 1)[-1].strip()
        cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip(" .")
        if not cleaned:
            raise ServiceClientError(400, "Choose a valid file name")
        if not cleaned[0].isalnum():
            cleaned = "file-" + cleaned
        if len(cleaned) > 180:
            suffix = Path(cleaned).suffix[:24]
            stem = cleaned[: 180 - len(suffix)]
            cleaned = stem.rstrip(" .") + suffix
        if not APPLICATION_UPLOAD_NAME_RE.fullmatch(cleaned):
            raise ServiceClientError(400, "Choose a valid file name")
        return cleaned

    @staticmethod
    def _application_file_path(
        value: object, *, allow_root: bool = False, application_kind: str = "comfyui"
    ) -> str:
        raw = str(value or "")
        if (
            not raw.startswith("/")
            or len(raw.encode("utf-8")) > 1024
            or "\x00" in raw
            or "\r" in raw
            or "\n" in raw
            or "\\" in raw
        ):
            raise ServiceClientError(400, "Choose a workspace file")
        parts = raw.split("/")
        if any(part == ".." for part in parts):
            raise ServiceClientError(403, "Parent-directory traversal is not allowed")
        if ".coresome-transfers" in parts:
            raise ServiceClientError(403, "Reserved workspace paths are not accessible")
        normalized = posixpath.normpath(raw)
        if normalized != raw.rstrip("/"):
            raise ServiceClientError(400, "Choose a normalized workspace path")
        for root in APPLICATION_FILE_ROOTS.get(application_kind, ()):
            if normalized == root and allow_root:
                return normalized
            if normalized.startswith(root + "/") and normalized != root:
                return normalized
        raise ServiceClientError(
            403, "This route only exposes the creative Inputs and Outputs folders"
        )

    @staticmethod
    def _application_files_session(
        session: dict[str, Any],
    ) -> dict[str, Any]:
        # Keep the file transport lease separate from the long-polling
        # application API lease; LeaseManager revocation expands the suffix.
        return {**session, "id": str(session["id"]) + ":application-files"}

    @staticmethod
    def _application_upload_path(name: object, application_kind: str = "comfyui") -> str:
        root = APPLICATION_FILE_ROOTS.get(application_kind, ("/ComfyUI/input",))[0]
        return root + "/" + Handler._application_filename(name)

    def _handle_application_files_get(
        self,
        session: dict[str, Any],
        parsed: urllib.parse.SplitResult,
        base: str,
    ) -> None:
        if not self.runtime.rate_allowed(
            str(session["id"]), "application-files:get"
        ):
            raise ServiceClientError(429, "File request rate limit reached")
        suffix = parsed.path[len(base):]
        query = self._query(parsed.query)
        transport = self._application_files_session(session)
        application_kind = str(session.get("application_kind") or "comfyui")
        if suffix == "/files/usage":
            self.send_json(
                HTTPStatus.OK,
                self._workspace_command(transport, {"op": "usage"}),
            )
            return
        if suffix == "/files/list":
            default_root = APPLICATION_FILE_ROOTS.get(application_kind, ("/ComfyUI/input",))[0]
            path = self._application_file_path(
                query.get("path") or default_root,
                allow_root=True,
                application_kind=application_kind,
            )
            self.send_json(
                HTTPStatus.OK,
                self._workspace_command(
                    transport, {"op": "list", "path": path}
                ),
            )
            return
        upload_match = re.fullmatch(
            r"/files/uploads/([a-f0-9]{32})", suffix
        )
        if upload_match:
            self.send_json(
                HTTPStatus.OK,
                self._workspace_command(
                    transport,
                    {
                        "op": "upload-status",
                        "upload_id": upload_match.group(1),
                    },
                ),
            )
            return
        if suffix == "/files/download":
            path = self._application_file_path(
                query.get("path"), application_kind=application_kind
            )
            query = {**query, "path": path}
            self._download_file(
                transport,
                query,
                inline=query.get("inline") == "1",
            )
            return
        if suffix == "/files/archive":
            token = str(query.get("token") or "")
            if not re.fullmatch(r"[a-f0-9]{48}", token):
                raise ServiceClientError(404, "Download archive not found")
            entries = self.runtime.consume_application_archive(
                token, str(session["id"])
            )
            self._stream_application_archive(
                transport,
                session,
                entries,
                path_resolver=lambda value: self._application_file_path(
                    value, application_kind=application_kind
                ),
            )
            return
        raise ServiceClientError(404, "Application file route not found")

    def _handle_application_files_write(
        self,
        session: dict[str, Any],
        parsed: urllib.parse.SplitResult,
        base: str,
    ) -> None:
        self._require_csrf(session)
        if not self.runtime.rate_allowed(
            str(session["id"]), "application-files:" + self.command
        ):
            raise ServiceClientError(429, "File request rate limit reached")
        suffix = parsed.path[len(base):]
        query = self._query(parsed.query)
        transport = self._application_files_session(session)
        application_kind = str(session.get("application_kind") or "comfyui")
        if suffix == "/files/uploads/init" and self.command == "POST":
            body = self._read_json()
            upload_id = str(body.get("upload_id") or "")
            if not UPLOAD_ID_RE.fullmatch(upload_id):
                raise ServiceClientError(
                    400, "A 32-character hexadecimal upload identifier is required"
                )
            directory = str(body.get("directory") or "")
            if directory != "input":
                raise ServiceClientError(
                    400, "Creative uploads are limited to the Inputs folder"
                )
            destination = self._application_upload_path(
                body.get("name"), application_kind
            )
            try:
                size = int(body.get("size"))
            except (TypeError, ValueError) as error:
                raise ServiceClientError(400, "File size is invalid") from error
            if size < 0 or size > APPLICATION_MAX_UPLOAD_BYTES:
                raise ServiceClientError(
                    413, "That file exceeds the supported upload size"
                )
            result = self._workspace_command(
                transport, {"op": "upload-status", "upload_id": upload_id}
            )
            result.update(
                {
                    "upload_id": upload_id,
                    "path": destination,
                    "max_chunk_bytes": min(
                        4 * 1024 * 1024,
                        int(
                            self.config.get(
                                "upload_chunk_max_bytes", 8 * 1024 * 1024
                            )
                        ),
                    ),
                }
            )
            self.send_json(HTTPStatus.CREATED, result)
            return
        upload_match = re.fullmatch(
            r"/files/uploads/([a-f0-9]{32})", suffix
        )
        if upload_match:
            upload_id = upload_match.group(1)
            if self.command in {"PUT", "DELETE"}:
                destination = ""
                if self.command == "PUT":
                    if str(query.get("directory") or "") != "input":
                        raise ServiceClientError(
                            400,
                            "Creative uploads are limited to the Inputs folder",
                        )
                    destination = self._application_upload_path(
                        query.get("name"), application_kind
                    )
                self._upload_write(
                    transport,
                    self.command,
                    "uploads",
                    upload_id,
                    path_override=destination,
                )
                return
        if suffix == "/files/delete" and self.command == "POST":
            body = self._read_json()
            raw_paths = body.get("paths")
            if not isinstance(raw_paths, list) or not raw_paths or len(raw_paths) > 100:
                raise ServiceClientError(
                    400, "Choose between 1 and 100 files to delete"
                )
            paths = [
                self._application_file_path(
                    value, application_kind=application_kind
                )
                for value in raw_paths
            ]
            storage: dict[str, Any] | None = None
            for path in dict.fromkeys(paths):
                result = self._workspace_command(
                    transport, {"op": "delete", "path": path}, timeout=180
                )
                storage = result.get("storage") or storage
            self.store.audit(
                "workspace.application_files_deleted",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"count": len(set(paths))},
            )
            self.send_json(
                HTTPStatus.OK,
                {"deleted": len(set(paths)), "storage": storage},
            )
            return
        if suffix == "/files/archive" and self.command == "POST":
            body = self._read_json()
            raw_paths = body.get("paths")
            if (
                not isinstance(raw_paths, list)
                or not raw_paths
                or len(raw_paths) > APPLICATION_ARCHIVE_MAX_FILES
            ):
                raise ServiceClientError(
                    400,
                    f"Choose between 1 and {APPLICATION_ARCHIVE_MAX_FILES} files for a ZIP download",
                )
            entries: list[tuple[str, str, int]] = []
            total = 0
            for value in dict.fromkeys(raw_paths):
                path = self._application_file_path(
                    value, application_kind=application_kind
                )
                stat = self._workspace_command(
                    transport, {"op": "stat", "path": path}
                )
                entry = stat.get("entry") or {}
                if entry.get("type") != "file":
                    raise ServiceClientError(
                        400, "Folders and special files cannot be included in a ZIP"
                    )
                size = int(entry.get("size") or 0)
                if size < 0 or total + size > APPLICATION_ARCHIVE_MAX_BYTES:
                    raise ServiceClientError(
                        413, "The selected files are too large for one ZIP download"
                    )
                total += size
                entries.append(
                    (path, str(entry.get("display_name") or Path(path).name), size)
                )
            token, expires_at = self.runtime.issue_application_archive(
                str(session["id"]), entries
            )
            self.store.audit(
                "workspace.application_archive_requested",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"count": len(entries), "bytes": total},
            )
            self.send_json(
                HTTPStatus.OK,
                {
                    "url": (
                        f"/workspace/{session['workspace_path_id']}"
                        f"/files/archive?token={token}"
                    ),
                    "count": len(entries),
                    "total_bytes": total,
                    "expires_at": expires_at,
                },
            )
            return
        raise ServiceClientError(404, "Application file route not found")

    def _stream_application_archive(
        self,
        transport: dict[str, Any],
        original_session: dict[str, Any],
        entries: list[tuple[str, str, int]],
        *,
        path_resolver=None,
        audit_action: str = "workspace.application_archive_completed",
    ) -> None:
        if not entries:
            raise ServiceClientError(404, "No files were selected for download")
        if not self.runtime.acquire_jupyter_http():
            raise ServiceClientError(
                503, "The gateway download concurrency limit is reached"
            )
        lease: SshLease | None = None
        process: subprocess.Popen[bytes] | None = None
        registered = False
        headers_sent = False
        closer: dict[str, Any] = {"process": None}

        def close_archive() -> None:
            current = closer.get("process")
            if current is not None and current.poll() is None:
                current.kill()

        try:
            lease = self.leases.acquire(
                str(transport["id"]),
                str(transport["infra_instance_id"]),
                "files",
            )
            self.runtime.register_closer(
                session_id=str(transport["id"]), closer=close_archive
            )
            registered = True
            used_names: set[str] = set()
            central: list[
                tuple[bytes, int, int, int, int, int]
            ] = []
            offset = 0
            total = 0
            for index, (raw_path, raw_name, _expected_size) in enumerate(entries):
                if not self.runtime.authorize(original_session)["active"]:
                    raise ServiceClientError(403, "Workspace access was revoked")
                path = (
                    path_resolver(raw_path)
                    if path_resolver is not None
                    else self._application_file_path(raw_path)
                )
                header, process = start_download(
                    lease, {"op": "download", "path": path}
                )
                closer["process"] = process
                size = int(header.get("size") or 0)
                amount = int(header.get("length") or size)
                if (
                    size < 0
                    or amount != size
                    or total + size > APPLICATION_ARCHIVE_MAX_BYTES
                ):
                    raise ServiceClientError(
                        413, "The selected files are too large for one ZIP download"
                    )
                candidate = Path(raw_name).name or Path(path).name
                if (
                    not candidate
                    or candidate in {".", ".."}
                    or "/" in candidate
                    or "\\" in candidate
                    or "\x00" in candidate
                ):
                    candidate = Path(path).name or f"file-{index + 1}"
                if candidate in used_names:
                    stem = Path(candidate).stem
                    suffix = Path(candidate).suffix
                    number = 2
                    while f"{stem}-{number}{suffix}" in used_names:
                        number += 1
                    candidate = f"{stem}-{number}{suffix}"
                used_names.add(candidate)
                name_bytes = candidate.encode("utf-8", "replace")
                dos_time, dos_date = _dos_datetime()
                local_offset = offset
                if not headers_sent:
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header(
                        "Content-Disposition",
                        'attachment; filename="coresome-files.zip"',
                    )
                    self._common_headers(
                        content_type="application/zip",
                        csp="default-src 'none'; sandbox",
                    )
                    self.end_headers()
                    headers_sent = True
                local = _zip_local_header(name_bytes, dos_time, dos_date)
                self.wfile.write(local)
                offset += len(local)
                assert process.stdout is not None
                crc = 0
                written = 0
                last_check = time.monotonic()
                while written < amount:
                    chunk = process.stdout.read1(min(65_536, amount - written))
                    if not chunk:
                        raise RuntimeError(
                            "the workspace file ended before its declared size"
                        )
                    crc = zlib.crc32(chunk, crc) & 0xFFFFFFFF
                    self.wfile.write(chunk)
                    written += len(chunk)
                    offset += len(chunk)
                    if time.monotonic() - last_check >= 2.0:
                        if not self.runtime.authorize(original_session)["active"]:
                            raise ServiceClientError(
                                403, "Workspace access was revoked"
                            )
                        last_check = time.monotonic()
                process.wait(timeout=10)
                if process.returncode != 0:
                    raise RuntimeError("the workspace file stream did not complete")
                descriptor = _zip_data_descriptor(crc, size)
                self.wfile.write(descriptor)
                offset += len(descriptor)
                self.wfile.flush()
                central.append(
                    (name_bytes, dos_time, dos_date, crc, size, local_offset)
                )
                total += size
                closer["process"] = None
                process = None
            central_offset = offset
            for name_bytes, dos_time, dos_date, crc, size, local_offset in central:
                record = _zip_central_header(
                    name_bytes,
                    dos_time,
                    dos_date,
                    crc,
                    size,
                    local_offset,
                )
                self.wfile.write(record)
                offset += len(record)
            self.wfile.write(
                _zip_end_record(len(central), offset - central_offset, central_offset)
            )
            self.wfile.flush()
            self.store.audit(
                audit_action,
                actor_user_id=str(original_session["user_id"]),
                target_type="deployment",
                target_id=str(original_session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"count": len(central), "bytes": total},
            )
        except SshTransportError as error:
            if not headers_sent:
                raise ServiceClientError(404, str(error)) from error
            LOG.warning("application archive transport ended early")
        except ServiceClientError:
            if not headers_sent:
                raise
            LOG.warning("application archive authorization ended stream")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            if not headers_sent:
                raise
            LOG.warning("application archive stream failed")
        finally:
            current = closer.get("process")
            if current is not None and current.poll() is None:
                current.kill()
                try:
                    current.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            if registered:
                self.runtime.unregister_closer(
                    session_id=str(transport["id"]), closer=close_archive
                )
            self.runtime.release_jupyter_http()

    def _application_request_bytes(
        self,
        session: dict[str, Any],
        parsed: urllib.parse.SplitResult,
        *,
        upgrade: bool,
        body: bytes,
    ) -> bytes:
        path_id = str(session["workspace_path_id"])
        prefix = f"/workspace/{path_id}/proxy"
        target_path = parsed.path[len(prefix):]
        if not target_path:
            target_path = "/"
        if not target_path.startswith("/") or "\x00" in target_path:
            raise ServiceClientError(400, "Invalid application path")
        decoded = urllib.parse.unquote(target_path)
        if any(part in {".", ".."} for part in decoded.split("/")):
            raise ServiceClientError(400, "Invalid application path")
        query = [
            (key, value)
            for key, value in urllib.parse.parse_qsl(
                parsed.query, keep_blank_values=True
            )
            if key.casefold() != "token"
        ]
        target = urllib.parse.urlunsplit(
            ("", "", target_path, urllib.parse.urlencode(query), "")
        )
        lines = [f"{self.command} {target} HTTP/1.1"]
        hop_by_hop = {
            "host",
            "origin",
            "authorization",
            "proxy-authorization",
            "proxy-connection",
            "connection",
            "keep-alive",
            "transfer-encoding",
            "content-length",
            "te",
            "trailer",
            "cookie",
            "referer",
        }
        for name, value in self.headers.items():
            lower = name.casefold()
            if lower.startswith("x-coresome-") or lower in {"x-project-receipt", "x-image-export-seconds"} or lower in hop_by_hop:
                continue
            lines.append(f"{name}: {value}")
        if target_path == "/api/creator/image/exports/start" and self.command == "POST":
            try:
                seconds = json.loads(body)["seconds"]
                if type(seconds) is not int or not 0 <= seconds <= 100_000:
                    raise ValueError
            except (KeyError, TypeError, ValueError, RecursionError) as error:
                raise ServiceClientError(400, "Invalid export duration") from error
            if seconds:
                details = self.runtime.commercial.authorize(
                    str(session["authorization_id"]), creator_budget=True, seconds=seconds,
                )
                if (not details.get("active") or details.get("user_id") != session["user_id"]
                        or details.get("deployment_id") != session["deployment_id"]
                        or details.get("workspace_path_id") != path_id
                        or details.get("application_kind") != "comfyui"):
                    raise ServiceClientError(404, "Workspace access ended")
                budget = details.get("creator_budget") or {}
                remaining = budget.get("estimated_remaining_seconds")
                cost = budget.get("estimated_cost_usd")
                credit = budget.get("available_credit_usd")
                if (type(remaining) not in (int, float) or type(cost) not in (int, float)
                        or type(credit) not in (int, float) or not (remaining >= seconds and 0 < cost <= credit)):
                    raise ServiceClientError(409, "Insufficient rental credit. Choose fewer images or Original resolution.")
                # Browser-supplied export headers were stripped above. The
                # workspace requires this exact duration from its own saved plan.
                lines.append(f"X-Image-Export-Seconds: {seconds}")
        if decoded.startswith("/api/creator/portable/"):
            operation = target_path.removeprefix("/api/creator/portable/")
            key_file = self.config.get("creator_transfer_key_file")
            settings = self.config.get("creator_portability")
            accounts = settings.get("allow_account_ids") if isinstance(settings, dict) else None
            if (not isinstance(accounts, list) or settings.get("enabled") is not True
                    or not session.get("user_id")
                    or not key_file or session.get("application_kind") != "comfyui"
                    or operation not in {"prepare", "export", "inspect", "import"} or upgrade
                    or self.command != "POST" or len(body) > 4096 or parsed.query or parsed.fragment):
                raise ServiceClientError(404, "Project transfer unavailable")
            authorized = self.runtime.authorize(session, force=True)
            if not authorized["active"]:
                raise ServiceClientError(403, "Workspace access ended")
            if session["user_id"] not in accounts and authorized.get("image_portability") is not True:
                raise ServiceClientError(404, "Project transfer unavailable")
            try:
                key = _project_receipt_key(key_file)
            except (OSError, TypeError, ValueError) as error:
                raise ServiceClientError(503, "Project transfer unavailable") from error
            if operation != "prepare":
                try:
                    digest = json.loads(body)["digest"]
                    receipt = project_receipt(key, session["user_id"], digest)
                except (KeyError, TypeError, OSError, ValueError) as error:
                    raise ServiceClientError(400, "Unable to verify this project") from error
                lines.append("X-Project-Receipt: " + receipt)
        lines.append("Host: 127.0.0.1:8899")
        lines.append("Origin: http://127.0.0.1:8899")
        lines.append("Connection: Upgrade" if upgrade else "Connection: close")
        if not upgrade and (body or self.command in {"POST", "PUT", "PATCH"}):
            lines.append(f"Content-Length: {len(body)}")
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body

    def _serve_application_asset(self, name: str) -> None:
        root = (Path(__file__).resolve().parent / "static").resolve()
        candidate = (root / name).resolve()
        if root not in candidate.parents or not candidate.is_file():
            raise ServiceClientError(404, "Application asset not found")
        body = candidate.read_bytes()
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
        }.get(candidate.suffix, "application/octet-stream")
        csp = (
            "default-src 'self'; script-src 'self'; style-src 'self' "
            "'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        self._serve_bytes(body, content_type, cache="no-store", csp=csp)

    def _jupyter_http(
        self,
        session: dict[str, Any],
        lease: SshLease,
        request_bytes: bytes,
    ) -> None:
        if not self.runtime.acquire_jupyter_http():
            raise ServiceClientError(
                503, "Jupyter upstream concurrency limit reached"
            )
        try:
            process = subprocess.Popen(
                lease.command_argv(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                close_fds=True,
                env=ssh_environment(),
            )
        except BaseException:
            self.runtime.release_jupyter_http()
            raise
        assert process.stdin is not None
        assert process.stdout is not None
        assert process.stderr is not None
        active = True

        def close_request() -> None:
            nonlocal active
            active = False
            if process.poll() is None:
                process.kill()

        self.runtime.register_closer(
            session_id=str(session["id"]),
            closer=close_request,
            user_id=str(session["user_id"]),
            deployment_id=str(session["deployment_id"]),
        )
        try:
            process.stdin.write(request_bytes)
            process.stdin.close()
            status_line = process.stdout.readline(8193)
            if not status_line or len(status_line) > 8192:
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
                detail = process.stderr.read(400).decode(
                    "utf-8", "replace"
                )
                LOG.warning(
                    "Jupyter bridge returned no status line rc=%s detail=%s",
                    process.returncode,
                    detail.replace("\n", " ")[:300],
                )
                raise ServiceClientError(
                    502, "Jupyter returned an invalid response"
                )
            parts = status_line.decode("latin-1").split(" ", 2)
            if len(parts) < 2 or not parts[0].startswith("HTTP/"):
                raise ServiceClientError(
                    502, "Jupyter returned an invalid status line"
                )
            status = int(parts[1])
            reason = parts[2].strip() if len(parts) > 2 else ""
            headers: list[tuple[str, str]] = []
            total = 0
            while True:
                line = process.stdout.readline(8193)
                total += len(line)
                if not line or total > 65_536:
                    raise ServiceClientError(
                        502, "Jupyter returned oversized headers"
                    )
                if line in {b"\r\n", b"\n"}:
                    break
                raw = line.decode("latin-1").rstrip("\r\n")
                if ":" not in raw:
                    continue
                name, value = raw.split(":", 1)
                headers.append((name.strip(), value.strip()))
            self.send_response(status, reason)
            for name, value in headers:
                lower = name.casefold()
                if lower in {
                    "connection",
                    "keep-alive",
                    "proxy-authenticate",
                    "upgrade",
                }:
                    continue
                if lower == "location":
                    value = self._safe_jupyter_location(value)
                if lower == "set-cookie":
                    safe_cookie = self._safe_jupyter_cookie(
                        value, session
                    )
                    if safe_cookie is None:
                        continue
                    value = safe_cookie
                self.send_header(name, value)
            self.send_header("Connection", "close")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.close_connection = True
            last_check = time.monotonic()
            while active:
                chunk = process.stdout.read1(65_536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                if time.monotonic() - last_check >= 2.0:
                    if not self.runtime.authorize(session)["active"]:
                        break
                    last_check = time.monotonic()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            self.runtime.unregister_closer(
                session_id=str(session["id"]), closer=close_request
            )
            self.runtime.release_jupyter_http()

    def _safe_jupyter_location(self, value: str) -> str:
        parsed = urllib.parse.urlsplit(value)
        query = [
            (key, item)
            for key, item in urllib.parse.parse_qsl(
                parsed.query, keep_blank_values=True
            )
            if key.casefold() != "token"
        ]
        if parsed.netloc in {"127.0.0.1:8888", "localhost:8888"}:
            return urllib.parse.urlunsplit(
                (
                    "",
                    "",
                    parsed.path,
                    urllib.parse.urlencode(query),
                    "",
                )
            )
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            # Never let an upstream redirect escape the isolated Jupyter origin.
            return self._request_origin() + "/"
        if parsed.netloc:
            return "/"
        return urllib.parse.urlunsplit(
            (
                "",
                "",
                parsed.path,
                urllib.parse.urlencode(query),
                parsed.fragment,
            )
        )

    @staticmethod
    def _safe_jupyter_cookie(
        value: str, session: dict[str, Any]
    ) -> str | None:
        parts = [part.strip() for part in value.split(";") if part.strip()]
        if not parts or "=" not in parts[0]:
            return None
        name, cookie_value = parts[0].split("=", 1)
        if (
            name.casefold().startswith("coresome_")
            or "token=" in parts[0].casefold()
        ):
            return None
        kept = [f"{name}={cookie_value}"]
        path_seen = False
        for attribute in parts[1:]:
            lower = attribute.casefold()
            if lower.startswith("domain="):
                continue
            if lower.startswith("path="):
                kept.append(
                    f"Path=/workspace/{session['workspace_path_id']}"
                )
                path_seen = True
                continue
            kept.append(attribute)
        if not path_seen:
            kept.append(
                f"Path=/workspace/{session['workspace_path_id']}"
            )
        return "; ".join(kept)

    def _jupyter_websocket(
        self,
        session: dict[str, Any],
        lease: SshLease,
        request_bytes: bytes,
    ) -> None:
        process = subprocess.Popen(
            lease.command_argv(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            close_fds=True,
            env=ssh_environment(),
        )
        assert process.stdin is not None
        assert process.stdout is not None
        assert process.stderr is not None
        closer = {"process": process, "socket": self.connection}
        jupyter_connected = False

        def close_websocket() -> None:
            if process.poll() is None:
                process.kill()
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        try:
            self.runtime.register_closer(
                session_id=str(session["id"]),
                closer=close_websocket,
                user_id=str(session["user_id"]),
                deployment_id=str(session["deployment_id"]),
                websocket=True,
            )
        except PermissionError as error:
            process.kill()
            process.wait(timeout=2)
            self.leases.release(str(session["id"]))
            raise ServiceClientError(429, str(error)) from error
        try:
            process.stdin.write(request_bytes)
            process.stdin.flush()
            response_header = bytearray()
            while b"\r\n\r\n" not in response_header:
                chunk = process.stdout.read(1)
                if not chunk:
                    raise ServiceClientError(
                        502, "Jupyter WebSocket handshake failed"
                    )
                response_header.extend(chunk)
                if len(response_header) > 65_536:
                    raise ServiceClientError(
                        502, "Jupyter WebSocket headers are too large"
                    )
            first_line = bytes(response_header).split(b"\r\n", 1)[0]
            parts = first_line.decode("latin-1").split(" ", 2)
            if len(parts) < 2 or parts[1] != "101":
                LOG.warning(
                    "Jupyter WebSocket handshake rejected status=%s",
                    parts[1] if len(parts) > 1 else "invalid",
                )
                self.connection.sendall(bytes(response_header))
                return
            cleaned = self._clean_upgrade_response(
                bytes(response_header)
            )
            self.connection.sendall(cleaned)
            self.close_connection = True
            jupyter_connected = True
            self.store.audit(
                "workspace.jupyter_websocket_connected",
                actor_user_id=str(session["user_id"]),
                target_type="deployment",
                target_id=str(session["deployment_id"]),
                ip_hash=self._ip_hash(),
                detail={"tool": "jupyter"},
            )
            stop = threading.Event()

            def browser_to_upstream() -> None:
                try:
                    while not stop.is_set():
                        data = self.connection.recv(65_536)
                        if not data:
                            break
                        process.stdin.write(data)
                        process.stdin.flush()
                except (OSError, BrokenPipeError):
                    pass
                finally:
                    stop.set()

            def upstream_to_browser() -> None:
                try:
                    while not stop.is_set():
                        data = process.stdout.read1(65_536)
                        if not data:
                            break
                        self.connection.sendall(data)
                except (OSError, BrokenPipeError):
                    pass
                finally:
                    stop.set()

            browser_thread = threading.Thread(
                target=browser_to_upstream, daemon=True
            )
            upstream_thread = threading.Thread(
                target=upstream_to_browser, daemon=True
            )
            browser_thread.start()
            upstream_thread.start()
            while not stop.wait(1.0):
                if not self.runtime.authorize(session)["active"]:
                    stop.set()
                    close_websocket()
                    break
            browser_thread.join(timeout=3)
            upstream_thread.join(timeout=3)
        except ServiceClientError:
            raise
        except (BrokenPipeError, OSError):
            pass
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
            self.runtime.unregister_closer(
                session_id=str(session["id"]),
                closer=close_websocket,
                user_id=str(session["user_id"]),
                deployment_id=str(session["deployment_id"]),
                websocket=True,
            )
            if jupyter_connected:
                self.store.audit(
                    "workspace.jupyter_websocket_disconnected",
                    actor_user_id=str(session["user_id"]),
                    target_type="deployment",
                    target_id=str(session["deployment_id"]),
                    ip_hash=self._ip_hash(),
                    detail={"tool": "jupyter"},
                )

    def _clean_upgrade_response(self, raw: bytes) -> bytes:
        head = raw.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        lines = head.split("\r\n")
        kept = [lines[0]]
        for line in lines[1:]:
            if not line or ":" not in line:
                continue
            name, value = line.split(":", 1)
            if name.casefold() in {"set-cookie"} and "token=" in value.casefold():
                continue
            kept.append(f"{name}: {value.strip()}")
        kept.extend(
            [
                "X-Content-Type-Options: nosniff",
                "Referrer-Policy: no-referrer",
            ]
        )
        return ("\r\n".join(kept) + "\r\n\r\n").encode("latin-1")


def _maintenance(runtime: GatewayRuntime, stop: threading.Event) -> None:
    while not stop.wait(30):
        try:
            runtime.store.cleanup_expired()
            runtime._prune_rate_limits()
        except Exception:
            LOG.warning("gateway maintenance failed")


def run_server(config_path: str) -> None:
    config = load_config(config_path)
    store = GatewayStore(
        str(config["database"]), str(config["migrations_dir"])
    )
    commercial = CommercialClient(config["commercial"])
    access = ControlPlaneAccessClient(config["control_plane"])
    runtime_dir = str(
        config.get("runtime_dir", "/run/coresome-gateway/sessions")
    )
    leases = LeaseManager(
        access_client=access,
        runtime_dir=runtime_dir,
        connect_timeout_s=float(
            config.get("ssh_connect_timeout_s", 8)
        ),
        socks5_proxy=config.get("ssh_socks5_proxy"),
    )
    runtime = GatewayRuntime(config, store, commercial, leases)
    public_ssh = None
    if config.get("public_ssh_enabled", False):
        public_ssh = PublicSshBroker(config, store, commercial, access)
        public_ssh.start()
    service_token = Path(config["service_token_file"]).read_text(
        encoding="utf-8"
    ).strip()
    context = {
        "config": config,
        "store": store,
        "runtime": runtime,
        "leases": leases,
        "public_ssh": public_ssh,
        "service_token": service_token,
    }
    workspace_server = GatewayHTTPServer(
        (
            str(config["workspace_bind"]),
            int(config["workspace_port"]),
        ),
        "workspace",
        context,
    )
    jupyter_server = GatewayHTTPServer(
        (
            str(config["jupyter_bind"]),
            int(config["jupyter_port"]),
        ),
        "jupyter",
        context,
    )
    internal_server = GatewayHTTPServer(
        (
            str(config["internal_bind"]),
            int(config["internal_port"]),
        ),
        "internal",
        context,
    )
    if not config.get("allow_insecure_loopback", False):
        tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls_context.minimum_version = ssl.TLSVersion.TLSv1_2
        tls_context.load_cert_chain(
            str(config["tls_cert_file"]),
            str(config["tls_key_file"]),
        )
        workspace_server.socket = tls_context.wrap_socket(
            workspace_server.socket, server_side=True
        )
        jupyter_server.socket = tls_context.wrap_socket(
            jupyter_server.socket, server_side=True
        )
    stop = threading.Event()
    threads = [
        threading.Thread(
            target=workspace_server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-gateway-workspace",
            daemon=True,
        ),
        threading.Thread(
            target=jupyter_server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-gateway-jupyter",
            daemon=True,
        ),
        threading.Thread(
            target=internal_server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-gateway-internal",
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()
    LOG.info(
        "gateway listening workspace=%s:%s jupyter=%s:%s internal=%s:%s",
        config["workspace_bind"],
        config["workspace_port"],
        config["jupyter_bind"],
        config["jupyter_port"],
        config["internal_bind"],
        config["internal_port"],
    )

    def handle_signal(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    try:
        stop.wait()
    finally:
        stop.set()
        workspace_server.shutdown()
        jupyter_server.shutdown()
        internal_server.shutdown()
        workspace_server.server_close()
        jupyter_server.server_close()
        internal_server.server_close()
        runtime.close()
        if public_ssh is not None:
            public_ssh.close()
        for thread in threads:
            thread.join(timeout=5)


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("CORESOME_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config_path = os.environ.get(
        "CORESOME_GATEWAY_CONFIG",
        "/etc/coresome-gateway/config.json",
    )
    run_server(config_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
