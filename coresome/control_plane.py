from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import signal
import ssl
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .alerting_store import AlertingStore, allowed_monitor_hosts
from .common import load_json, utc_now
from .core import CoreError, Orchestrator
from .database import Database
from .http_server import BoundedThreadingHTTPServer
from .pki import PKIError, Phase1PKI
from .scheduler import ConflictError, SchedulingError

LOG = logging.getLogger("coresome.control")
NONCE_RE = re.compile(r"^[0-9a-f]{32,128}$")


class CoresomeHTTPServer(BoundedThreadingHTTPServer):
    pass


class BaseHandler(BaseHTTPRequestHandler):
    server_version = "Coresome"
    sys_version = ""
    timeout = 15

    @property
    def ctx(self) -> dict:
        return self.server.context  # type: ignore[attr-defined]

    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self, max_bytes: int = 1_048_576) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise CoreError("invalid Content-Length") from error
        if length < 0 or length > max_bytes:
            raise CoreError("request body too large")
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CoreError("invalid JSON body") from error
        if not isinstance(value, dict):
            raise CoreError("JSON body must be an object")
        return value

    def log_message(self, fmt: str, *args: object) -> None:
        LOG.info("%s %s", self.address_string(), fmt % args)


class AgentHandler(BaseHandler):
    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        try:
            if path == "/api/v1/enroll":
                self._enroll()
                return
            host_id = self._authenticated_host()
            if host_id is None:
                self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "client certificate required"})
                return
            self._authenticate_request(host_id)
            if path == "/api/v1/agent/heartbeat":
                response = self.ctx["core"].heartbeat(host_id, self.read_json(2_097_152))
                self.send_json(HTTPStatus.OK, response)
            elif path == "/api/v1/agent/certificate/rotate":
                self._rotate_certificate(host_id)
            elif path == "/api/v1/agent/ping":
                self.send_json(
                    HTTPStatus.OK,
                    {"ok": True, "host_id": host_id, "time": utc_now()},
                )
            elif path == "/api/v1/agent/external-monitor/sync":
                if host_id not in allowed_monitor_hosts(self.ctx["config"]):
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "host is not enrolled as an external monitor"},
                    )
                    return
                report = self.read_json(1_048_576)
                store: AlertingStore = self.ctx["alerting"]
                stored = store.record_sync(host_id, report)
                self.send_json(
                    HTTPStatus.OK,
                    {
                        **store.sync_context(
                            self.ctx["core"].overview(), host_id=host_id
                        ),
                        "report": stored,
                    },
                )
            elif path == "/api/v1/agent/commands/claim":
                self._claim(host_id)
            elif path.startswith("/api/v1/agent/commands/") and path.endswith("/result"):
                command_id = path.split("/")[-2]
                body = self.read_json(4_194_304)
                response = self.ctx["core"].command_result(
                    host_id,
                    command_id,
                    success=bool(body.get("success")),
                    result=body.get("result") if isinstance(body.get("result"), dict) else {},
                    error=str(body.get("error") or "") or None,
                )
                self.send_json(HTTPStatus.OK, response)
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except (CoreError, SchedulingError, ConflictError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
        except Exception as error:
            LOG.exception("agent request failed")
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "internal server error"},
            )

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        host_id = self._authenticated_host()
        if host_id is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "client certificate required"})
            return
        if path.startswith("/api/v1/agent/releases/"):
            version = path.rsplit("/", 1)[-1]
            releases = Path(self.ctx["config"]["releases_dir"])
            candidate = releases / f"coresome-agent-{version}.tar.gz"
            if candidate.parent != releases or not candidate.is_file():
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "release not found"})
                return
            body = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/x-python")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _enroll(self) -> None:
        body = self.read_json()
        host_id = str(body.get("host_id") or "")
        token = str(body.get("token") or "")
        csr_pem = str(body.get("csr_pem") or "")
        core: Orchestrator = self.ctx["core"]
        core.validate_enrollment_token(host_id, token)
        cert_pem, fingerprint = self.ctx["pki"].sign_agent_csr(csr_pem, host_id)
        core.complete_enrollment(
            host_id=host_id,
            token=token,
            cert_fingerprint=fingerprint,
            cert_pem=cert_pem,
        )
        self.send_json(
            HTTPStatus.CREATED,
            {
                "host_id": host_id,
                "certificate": cert_pem,
                "ca_certificate": self.ctx["pki"].ca_pem(),
                "fingerprint": fingerprint,
            },
        )

    def _authenticated_host(self) -> str | None:
        tls_socket = self.connection
        try:
            der = tls_socket.getpeercert(binary_form=True)
        except AttributeError:
            return None
        if not der:
            return None
        fingerprint = hashlib.sha256(der).hexdigest()
        return self.ctx["core"].authenticate_host(fingerprint)

    def _authenticated_fingerprint(self) -> str:
        der = self.connection.getpeercert(binary_form=True)
        if not der:
            raise CoreError("client certificate required")
        return hashlib.sha256(der).hexdigest()

    def _authenticate_request(self, host_id: str) -> None:
        nonce = self.headers.get("X-Coresome-Nonce", "")
        timestamp_text = self.headers.get("X-Coresome-Timestamp", "")
        present = bool(nonce or timestamp_text)
        required = bool(self.ctx["config"].get("replay_protection_required", False))
        if not present and not required:
            return
        if not NONCE_RE.fullmatch(nonce) or not timestamp_text.isdigit():
            raise CoreError("replay-protection headers are required")
        self.ctx["core"].accept_request_nonce(
            host_id,
            nonce,
            int(timestamp_text),
        )

    def _rotate_certificate(self, host_id: str) -> None:
        body = self.read_json()
        csr_pem = str(body.get("csr_pem") or "")
        cert_pem, new_fingerprint = self.ctx["pki"].sign_agent_csr(
            csr_pem, host_id
        )
        self.ctx["core"].rotate_host_certificate(
            host_id,
            self._authenticated_fingerprint(),
            new_fingerprint,
            grace_s=int(self.ctx["config"].get("certificate_overlap_s", 3600)),
        )
        self.send_json(
            HTTPStatus.OK,
            {
                "host_id": host_id,
                "certificate": cert_pem,
                "fingerprint": new_fingerprint,
            },
        )

    def _claim(self, host_id: str) -> None:
        deadline = time.monotonic() + float(self.ctx["config"].get("claim_wait_s", 10))
        while True:
            command = self.ctx["core"].claim_command(host_id)
            if command is not None:
                self.send_json(HTTPStatus.OK, command)
                return
            if time.monotonic() >= deadline:
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            time.sleep(0.25)


class AdminHandler(BaseHandler):
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == "/":
            body = Path(self.ctx["config"]["admin_html"]).read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'",
            )
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/healthz":
            self.send_json(HTTPStatus.OK, {"ok": True, "time": utc_now()})
            return
        scope = self._auth_scope()
        if scope is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "admin bearer token required"})
            return
        if scope == "gateway":
            if re.fullmatch(r"/api/v1/access/sessions/[^/]+", path):
                try:
                    self.send_json(
                        HTTPStatus.OK,
                        self.ctx["core"].workspace_access_status(
                            path.rsplit("/", 1)[-1]
                        ),
                    )
                except CoreError as error:
                    self.send_json(
                        HTTPStatus.NOT_FOUND, {"error": str(error)}
                    )
                return
            self.send_json(
                HTTPStatus.FORBIDDEN,
                {
                    "error": (
                        "gateway token is not allowed to read this resource"
                    )
                },
            )
            return
        if scope == "commercial" and not self._commercial_get_allowed(path):
            self.send_json(
                HTTPStatus.FORBIDDEN,
                {"error": "commercial token is not allowed to read this resource"},
            )
            return
        if scope == "model_cache":
            self.send_json(
                HTTPStatus.FORBIDDEN,
                {
                    "error": (
                        "model-cache token is restricted to cache "
                        "maintenance actions"
                    )
                },
            )
            return
        try:
            core: Orchestrator = self.ctx["core"]
            if path == "/api/v1/overview":
                self.send_json(HTTPStatus.OK, core.overview())
            elif path == "/api/v1/hosts":
                self.send_json(HTTPStatus.OK, {"hosts": core.overview()["hosts"]})
            elif path == "/api/v1/gpus":
                self.send_json(HTTPStatus.OK, {"gpus": core.overview()["gpus"]})
            elif path == "/api/v1/instances":
                self.send_json(
                    HTTPStatus.OK,
                    {"instances": core.overview()["instances"]},
                )
            elif path.startswith("/api/v1/instances/") and path.endswith("/logs"):
                instance_id = path.split("/")[-2]
                query = parse_qs(parsed.query)
                tail = int((query.get("tail") or ["200"])[0])
                request = core.request_logs(instance_id, tail=tail)
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    command = core.command_status(request["command_id"])
                    if command["state"] in {"completed", "failed"}:
                        if command["state"] == "failed":
                            self.send_json(
                                HTTPStatus.BAD_GATEWAY,
                                {"error": command["error"] or "logs failed"},
                            )
                        else:
                            self.send_json(
                                HTTPStatus.OK,
                                {
                                    "logs": (command["result"] or {}).get("logs", ""),
                                    "command": command,
                                },
                            )
                        return
                    time.sleep(0.25)
                self.send_json(HTTPStatus.ACCEPTED, request)
            elif path.startswith("/api/v1/instances/") and path.endswith("/metrics"):
                instance_id = path.split("/")[-2]
                self._metrics(instance_id)
            elif path.startswith("/api/v1/instances/"):
                instance_id = path.split("/")[-1]
                self.send_json(
                    HTTPStatus.OK, core.scheduler.get_instance(instance_id)
                )
            elif path.startswith("/api/v1/commands/"):
                self.send_json(
                    HTTPStatus.OK,
                    core.command_status(path.split("/")[-1]),
                )
            elif path == "/api/v1/events":
                self.send_json(HTTPStatus.OK, {"events": core.overview()["events"]})
            elif path == "/api/v1/gpu-events":
                self.send_json(
                    HTTPStatus.OK,
                    {"events": core.list_gpu_events()},
                )
            elif path == "/api/v1/usage":
                self._usage()
            elif path == "/api/v1/database-health":
                database = self.ctx["database"]
                backend = str(getattr(database, "backend", "sqlite"))
                connection = self.ctx["database"].connect()
                try:
                    integrity = connection.execute(
                        "PRAGMA quick_check"
                    ).fetchone()[0]
                    counts = dict(
                        connection.execute(
                            """
                            SELECT
                                (SELECT count(*) FROM hosts) AS hosts,
                                (SELECT count(*) FROM gpus) AS gpus,
                                (SELECT count(*) FROM gpu_claims) AS gpu_claims,
                                (SELECT count(*) FROM request_nonces) AS request_nonces
                            """
                        ).fetchone()
                    )
                    postgres_metrics: dict[str, Any] = {}
                    if backend == "postgresql":
                        storage = connection.execute(
                            "SELECT pg_database_size(current_database()) AS size_bytes"
                        ).fetchone()
                        sessions = connection.execute(
                            """
                            SELECT count(*) AS active_connections
                            FROM pg_stat_activity WHERE datname = current_database()
                            """
                        ).fetchone()
                        limit_row = connection.execute(
                            "SELECT current_setting('max_connections') AS value"
                        ).fetchone()
                        postgres_metrics = {
                            "database_size_bytes": int(storage["size_bytes"] or 0),
                            "connections_current": int(sessions["active_connections"] or 0),
                            "connections_limit": int(limit_row["value"]),
                        }
                finally:
                    connection.close()
                if backend == "postgresql":
                    payload = {
                        "integrity": integrity,
                        "counts": counts,
                        "backend": "postgresql",
                        **postgres_metrics,
                    }
                else:
                    database_path = Path(self.ctx["config"]["database"])
                    wal_path = Path(f"{database_path}-wal")
                    payload = {
                        "integrity": integrity,
                        "counts": counts,
                        "backend": "sqlite",
                        "size_bytes": database_path.stat().st_size,
                        "wal_size_bytes": wal_path.stat().st_size
                        if wal_path.exists()
                        else 0,
                    }
                self.send_json(HTTPStatus.OK, payload)
            elif path == "/api/v1/operations-status":
                self._operations_status()
            elif path == "/api/v1/notification-settings":
                self.send_json(
                    HTTPStatus.OK,
                    {"settings": self.ctx["alerting"].get_settings()},
                )
            elif path == "/api/v1/notification-status":
                self.send_json(
                    HTTPStatus.OK, self.ctx["alerting"].status()
                )
            elif path == "/api/v1/standard-package-policy":
                self.send_json(
                    HTTPStatus.OK, core.standard_package_policy()
                )
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except CoreError as error:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": str(error)})
        except Exception as error:
            LOG.exception("admin GET failed")
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "internal server error"},
            )

    def do_POST(self) -> None:
        scope = self._auth_scope()
        if scope is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "admin bearer token required"})
            return
        path = urlsplit(self.path).path
        core: Orchestrator = self.ctx["core"]
        try:
            if scope == "model_cache":
                match = re.fullmatch(
                    r"/api/v1/model-cache/hosts/([^/]+)/(sync|cleanup|verify)",
                    path,
                )
                if not match:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {
                            "error": (
                                "model-cache token is restricted to cache "
                                "maintenance actions"
                            )
                        },
                    )
                    return
                result = core.request_model_cache_action(
                    match.group(1), match.group(2), self.read_json()
                )
                core.notify_commands()
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            if scope == "gateway":
                if path == "/api/v1/access/sessions":
                    body = self.read_json()
                    try:
                        ttl_s = int(body.get("ttl_s") or 3600)
                    except (TypeError, ValueError) as error:
                        raise CoreError(
                            "ttl_s must be an integer"
                        ) from error
                    result = core.request_workspace_access(
                        str(body.get("instance_id") or ""),
                        tool=str(body.get("tool") or ""),
                        public_key=str(body.get("public_key") or ""),
                        ttl_s=ttl_s,
                    )
                    self.send_json(HTTPStatus.ACCEPTED, result)
                    return
                match = re.fullmatch(
                    r"/api/v1/access/sessions/([^/]+)/revoke", path
                )
                if match:
                    result = core.revoke_workspace_access(match.group(1))
                    self.send_json(HTTPStatus.ACCEPTED, result)
                    return
                self.send_json(
                    HTTPStatus.FORBIDDEN,
                    {
                        "error": (
                            "gateway token is not allowed to perform this action"
                        )
                    },
                )
                return
            if path == "/api/v1/commercial/observations":
                if scope != "commercial":
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "commercial token is required for this observation stream"},
                    )
                    return
                result = self.ctx["alerting"].record_commercial_observations(
                    self.read_json(262_144)
                )
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            if path == "/api/v1/commercial/founder-relay":
                if scope != "commercial":
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "commercial token is required for founder relay"},
                    )
                    return
                body = self.read_json(1_048_576)
                try:
                    result = self.ctx["alerting"].enqueue_founder_messages(
                        body.get("messages")
                    )
                except ValueError as error:
                    self.send_json(
                        HTTPStatus.BAD_REQUEST, {"error": str(error)}
                    )
                    return
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            if path == "/api/v1/commercial/founder-relay/status":
                if scope != "commercial":
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "commercial token is required for founder relay"},
                    )
                    return
                body = self.read_json(131_072)
                ids = body.get("ids")
                if not isinstance(ids, list):
                    self.send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "ids must be a list of founder relay message ids"},
                    )
                    return
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "messages": self.ctx["alerting"].founder_message_status(
                            ids
                        )
                    },
                )
                return
            if path == "/api/v1/notification-settings":
                if scope not in {"admin", "commercial"}:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "notification settings are forbidden"},
                    )
                    return
                body = self.read_json()
                result = self.ctx["alerting"].update_settings(
                    body.get("settings", body),
                    actor=f"{scope}:notifications",
                )
                self.send_json(HTTPStatus.OK, result)
                return
            if path == "/api/v1/notification-tests":
                if scope not in {"admin", "commercial"}:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "notification tests are forbidden"},
                    )
                    return
                body = self.read_json()
                result = self.ctx["alerting"].enqueue_test(
                    str(body.get("id") or ""),
                    actor=f"{scope}:{body.get('actor') or 'operator'}",
                )
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            operator_host_match = re.fullmatch(
                r"/api/v1/hosts/([^/]+)/operator-state", path
            )
            if operator_host_match:
                if scope not in {"admin", "commercial"}:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "host operations are forbidden for this token"},
                    )
                    return
                body = self.read_json()
                result = core.set_host_operator_state(
                    operator_host_match.group(1),
                    body.get("state"),
                    body.get("reason"),
                    actor=f"{scope}:operations",
                )
                self.send_json(HTTPStatus.OK, result)
                return
            policy_match = re.fullmatch(r"/api/v1/gpus/([^/]+)/thermal-policy",path)
            if policy_match:
                if scope not in {"admin","commercial"}:
                    self.send_json(HTTPStatus.FORBIDDEN,{"error":"GPU operations forbidden"})
                    return
                result = core.tighten_thermal_policy(policy_match[1],self.read_json(),f"{scope}:operations")
                self.send_json(HTTPStatus.OK,result)
                return
            operator_gpu_match = re.fullmatch(
                r"/api/v1/gpus/([^/]+)/operator-state", path
            )
            if operator_gpu_match:
                if scope not in {"admin", "commercial"}:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "GPU operations are forbidden for this token"},
                    )
                    return
                body = self.read_json()
                result = core.set_gpu_operator_state(
                    operator_gpu_match.group(1),
                    body.get("action"),
                    body.get("reason"),
                    actor=f"{scope}:operations",
                    sanitization_status=body.get("sanitization_status"),
                    evidence=body.get("evidence"),
                )
                self.send_json(HTTPStatus.OK, result)
                return
            if path == "/api/v1/instances":
                body = self.read_json()
                if scope == "commercial":
                    owner = str(body.get("owner") or "")
                    if not re.fullmatch(
                        r"customer:[A-Za-z0-9_-]{8,80}", owner
                    ):
                        self.send_json(
                            HTTPStatus.FORBIDDEN,
                            {
                                "error": (
                                    "commercial token must create customer-owned "
                                    "instances"
                                )
                            },
                        )
                        return
                key = self.headers.get("Idempotency-Key")
                instance = core.scheduler.create_instance(body, key)
                core.notify_commands()
                self.send_json(HTTPStatus.ACCEPTED, instance)
                return
            if path.startswith("/api/v1/instances/"):
                parts = path.split("/")
                instance_id = parts[-2] if parts[-1] in {"stop", "start", "terminate"} else ""
                action = parts[-1]
                if scope == "commercial" and action not in {
                    "stop",
                    "start",
                    "terminate",
                }:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {
                            "error": (
                                "commercial token is not allowed to modify "
                                "this resource"
                            )
                        },
                    )
                    return
                if action == "stop":
                    result = core.request_stop(instance_id)
                elif action == "start":
                    result = core.request_start(instance_id)
                elif action == "terminate":
                    result = core.request_terminate(instance_id)
                else:
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return
                core.notify_commands()
                self.send_json(HTTPStatus.ACCEPTED, result)
                return
            if path == "/api/v1/standard-package-policy":
                if scope not in {"admin", "commercial"}:
                    self.send_json(
                        HTTPStatus.FORBIDDEN,
                        {"error": "standard package policy is forbidden"},
                    )
                    return
                result = core.update_standard_package_policy(
                    self.read_json(),
                    actor=f"{scope}:standard-package",
                )
                self.send_json(HTTPStatus.OK, result)
                return
            if scope == "commercial":
                self.send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "commercial token is not allowed to perform this action"},
                )
                return
            if path == "/api/v1/enrollment-tokens":
                body = self.read_json()
                token, expires = core.create_enrollment_token(
                    str(body.get("host_id") or ""),
                    str(body.get("name") or body.get("host_id") or ""),
                    str(body.get("location") or "internal"),
                    int(body.get("ttl_s") or 3600),
                )
                self.send_json(
                    HTTPStatus.CREATED,
                    {"token": token, "expires_at": expires},
                )
                return
            if path.startswith("/api/v1/hosts/"):
                parts = path.split("/")
                if len(parts) == 6 and parts[-1] == "config":
                    body = self.read_json()
                    command_id = core.request_agent_config(parts[-2], body)
                    self.send_json(
                        HTTPStatus.ACCEPTED, {"command_id": command_id}
                    )
                    return
                if len(parts) == 6 and parts[-1] == "update":
                    body = self.read_json()
                    command_id = core.request_agent_update(parts[-2], body)
                    self.send_json(
                        HTTPStatus.ACCEPTED, {"command_id": command_id}
                    )
                    return
                if len(parts) == 6 and parts[-1] == "revoke-certificate":
                    core.revoke_host_certificate(parts[-2])
                    self.send_json(
                        HTTPStatus.OK,
                        {"host_id": parts[-2], "revoked": True},
                    )
                    return
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except (CoreError, SchedulingError, ConflictError) as error:
            self.send_json(HTTPStatus.CONFLICT, {"error": str(error)})
        except Exception as error:
            LOG.exception("admin POST failed")
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "internal server error"},
            )

    def _auth_scope(self) -> str | None:
        provided = self.headers.get("Authorization", "")
        expected = f"Bearer {self.ctx['admin_token']}"
        if hmac.compare_digest(expected, provided):
            return "admin"
        commercial_token = self.ctx.get("commercial_token")
        if commercial_token:
            expected = f"Bearer {commercial_token}"
            if hmac.compare_digest(expected, provided):
                return "commercial"
        gateway_token = self.ctx.get("gateway_token")
        if gateway_token:
            expected = f"Bearer {gateway_token}"
            if hmac.compare_digest(expected, provided):
                return "gateway"
        model_cache_token = self.ctx.get("model_cache_token")
        if model_cache_token:
            expected = f"Bearer {model_cache_token}"
            if hmac.compare_digest(expected, provided):
                return "model_cache"
        return None

    @staticmethod
    def _commercial_get_allowed(path: str) -> bool:
        if path in {
            "/api/v1/overview",
            "/api/v1/instances",
            "/api/v1/gpu-events",
            "/api/v1/operations-status",
            "/api/v1/notification-settings",
            "/api/v1/notification-status",
            "/api/v1/standard-package-policy",
            "/api/v1/usage",
        }:
            return True
        if re.fullmatch(r"/api/v1/instances/[^/]+", path):
            return True
        if re.fullmatch(r"/api/v1/instances/[^/]+/(metrics|logs)", path):
            return True
        return False

    def _metrics(self, instance_id: str) -> None:
        connection = self.ctx["database"].connect()
        try:
            rows = connection.execute(
                """
                SELECT collected_at, container_state, running, cpu_percent,
                       memory_mb, disk_used_gb, storage_used_bytes,
                       pids, detail_json
                FROM instance_metrics
                WHERE instance_id = ?
                ORDER BY id DESC LIMIT 200
                """,
                (instance_id,),
            ).fetchall()
            self.send_json(
                HTTPStatus.OK,
                {
                    "instance_id": instance_id,
                    "metrics": [
                        {**dict(row), "detail": json.loads(row["detail_json"])}
                        for row in rows
                    ],
                },
            )
        finally:
            connection.close()

    def _usage(self) -> None:
        connection = self.ctx["database"].connect()
        try:
            rows = connection.execute(
                """
                SELECT u.*, i.name, i.owner, i.status
                FROM usage_intervals u
                JOIN instances i ON i.id = u.instance_id
                ORDER BY u.started_at DESC LIMIT 500
                """
            ).fetchall()
            now = utc_now()
            data = []
            for row in rows:
                end = row["stopped_at"] if row["stopped_at"] is not None else now
                seconds = max(0.0, float(end) - float(row["started_at"]))
                data.append(
                    {
                        "id": row["id"],
                        "instance_id": row["instance_id"],
                        "name": row["name"],
                        "owner": row["owner"],
                        "instance_status": row["status"],
                        "started_at": row["started_at"],
                        "stopped_at": row["stopped_at"],
                        "billable_seconds": seconds,
                        "billable_gpu_seconds": seconds * int(row["gpu_count"]),
                        "gpu_count": row["gpu_count"],
                        "gpu_models": json.loads(row["gpu_models_json"]),
                        "vcpus": row["vcpus"],
                        "memory_mb": row["memory_mb"],
                        "disk_gb": row["disk_gb"],
                        "storage_bytes": row["storage_bytes"],
                        "reason": row["reason"],
                    }
                )
            self.send_json(HTTPStatus.OK, {"intervals": data})
        finally:
            connection.close()

    def _operations_status(self) -> None:
        connection = self.ctx["database"].connect()
        try:
            integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
            counts = dict(
                connection.execute(
                    """
                    SELECT
                        (SELECT count(*) FROM hosts) AS hosts,
                        (SELECT count(*) FROM gpus) AS gpus,
                        (SELECT count(*) FROM gpu_claims) AS gpu_claims
                    """
                ).fetchone()
            )
        finally:
            connection.close()
        database_path = Path(self.ctx["config"]["database"])
        state_root = database_path.parent

        def safe_json(config_key: str, default_name: str) -> dict[str, Any] | None:
            configured = self.ctx["config"].get(config_key)
            path = Path(configured) if configured else state_root / default_name
            try:
                if path.stat().st_size > 65_536:
                    return None
                value = json.loads(path.read_text(encoding="utf-8"))
                return value if isinstance(value, dict) else None
            except (FileNotFoundError, OSError, json.JSONDecodeError):
                return None

        self.send_json(
            HTTPStatus.OK,
            {
                "controller": {
                    "state": "running",
                    "checked_at": utc_now(),
                    "database_integrity": integrity,
                    "counts": counts,
                },
                "backup": safe_json("backup_status_file", "backup-status.json"),
                "monitor": safe_json("monitor_state_file", "monitoring/latest.json"),
            },
        )


def _server_context_agent(
    cert: str, key: str, ca: str
) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    context.load_verify_locations(ca)
    context.verify_mode = ssl.CERT_OPTIONAL
    return context


def _server_context_admin(cert: str, key: str) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


def run_control_plane(config_path: str) -> None:
    config = load_json(Path(config_path))
    if not isinstance(config, dict):
        raise RuntimeError("control plane config is missing or invalid")
    database = Database(config["database"], config["migrations_dir"])
    applied = database.migrate()
    LOG.info("database migrations applied: %s", ",".join(applied) or "none")
    pki = Phase1PKI(config["pki"])
    core = Orchestrator(database, config)
    admin_token = Path(config["admin_token_file"]).read_text(encoding="utf-8").strip()
    if len(admin_token) < 32:
        raise RuntimeError("admin token is missing or too short")
    commercial_token = None
    commercial_token_file = config.get("commercial_token_file")
    if commercial_token_file:
        commercial_token = Path(commercial_token_file).read_text(
            encoding="utf-8"
        ).strip()
        if len(commercial_token) < 32:
            raise RuntimeError("commercial token is missing or too short")
        if hmac.compare_digest(admin_token, commercial_token):
            raise RuntimeError("commercial and admin tokens must be distinct")
    gateway_token = None
    gateway_token_file = config.get("gateway_token_file")
    if gateway_token_file:
        gateway_token = Path(gateway_token_file).read_text(
            encoding="utf-8"
        ).strip()
        if len(gateway_token) < 32:
            raise RuntimeError("gateway token is missing or too short")
        if hmac.compare_digest(admin_token, gateway_token) or (
            commercial_token
            and hmac.compare_digest(commercial_token, gateway_token)
        ):
            raise RuntimeError(
                "gateway, commercial, and admin tokens must be distinct"
            )
    model_cache_token = None
    model_cache_token_file = config.get("model_cache_token_file")
    if model_cache_token_file:
        model_cache_token = Path(model_cache_token_file).read_text(
            encoding="utf-8"
        ).strip()
        if len(model_cache_token) < 32:
            raise RuntimeError("model-cache token is missing or too short")
        for existing in (admin_token, commercial_token, gateway_token):
            if existing and hmac.compare_digest(model_cache_token, existing):
                raise RuntimeError("model-cache token must be distinct")
    context = {
        "config": config,
        "database": database,
        "core": core,
        "alerting": AlertingStore(database),
        "pki": pki,
        "admin_token": admin_token,
        "commercial_token": commercial_token,
        "gateway_token": gateway_token,
        "model_cache_token": model_cache_token,
    }
    agent_server = CoresomeHTTPServer(
        (config["agent_bind"], int(config["agent_port"])),
        AgentHandler,
        context,
    )
    agent_server.socket = _server_context_agent(
        config["pki"]["server_cert"],
        config["pki"]["server_key"],
        config["pki"]["ca_cert"],
    ).wrap_socket(agent_server.socket, server_side=True)
    admin_server = CoresomeHTTPServer(
        (config["admin_bind"], int(config["admin_port"])),
        AdminHandler,
        context,
    )
    admin_server.socket = _server_context_admin(
        config["pki"]["server_cert"],
        config["pki"]["server_key"],
    ).wrap_socket(admin_server.socket, server_side=True)
    core.start_monitor()
    threads = [
        threading.Thread(
            target=agent_server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-agent-api",
            daemon=True,
        ),
        threading.Thread(
            target=admin_server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-admin-api",
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()
    LOG.info(
        "control plane listening agent=%s:%s admin=%s:%s",
        config["agent_bind"],
        config["agent_port"],
        config["admin_bind"],
        config["admin_port"],
    )

    stop = threading.Event()

    def handle_signal(_signum: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    try:
        while not stop.wait(1):
            pass
    finally:
        core.stop_monitor()
        agent_server.shutdown()
        admin_server.shutdown()
        agent_server.server_close()
        admin_server.server_close()


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("CORESOME_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config_path = os.environ.get(
        "CORESOME_CONTROL_CONFIG", "/etc/coresome-control-plane/config.json"
    )
    run_control_plane(config_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

