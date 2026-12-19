from __future__ import annotations

import base64
import binascii
import grp
import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import socketserver
import stat
import struct
import threading
import time
from pathlib import Path
from typing import Any

from .clients import (
    CommercialClient,
    ControlPlaneAccessClient,
    ServiceClientError,
)
from .store import GatewayStore


LOG = logging.getLogger("coresome.gateway.public_ssh")

ROUTE_RE = re.compile(r"^cs-[0-9a-f]{20}$")
SUPPORTED_KEY_TYPES = {
    "ssh-ed25519",
    "ssh-rsa",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
}
MAX_MESSAGE_BYTES = 65_536


def privacy_hash(value: str) -> str:
    return hashlib.sha256(
        ("coresome-gateway-audit-v1:" + value).encode("utf-8")
    ).hexdigest()


class BrokerRequestError(ValueError):
    pass


def _bounded_text(value: object, field: str, maximum: int) -> str:
    text = str(value or "").strip()
    if not text or len(text) > maximum or "\n" in text or "\r" in text:
        raise BrokerRequestError(f"{field} is invalid")
    return text


class PublicSshBroker:
    """Narrow local broker between the SSH ingress and existing authorities."""

    def __init__(
        self,
        config: dict[str, Any],
        store: GatewayStore,
        commercial: CommercialClient,
        access: ControlPlaneAccessClient,
    ) -> None:
        self.config = config
        self.store = store
        self.commercial = commercial
        self.access = access
        self.socket_path = Path(
            str(
                config.get(
                    "public_ssh_socket",
                    "/run/coresome-gateway/public-ssh.sock",
                )
            )
        )
        self.socket_group = str(
            config.get("public_ssh_socket_group") or ""
        )
        try:
            self.client_uid = int(config.get("public_ssh_client_uid", -1))
        except (TypeError, ValueError):
            self.client_uid = -1
        self.auth_ttl_s = max(
            10, min(int(config.get("public_ssh_auth_ttl_s", 30)), 120)
        )
        self.idle_timeout_s = max(
            15,
            min(
                int(config.get("public_ssh_idle_timeout_s", 30)),
                120,
            ),
        )
        self.access_ttl_s = max(
            60,
            min(int(config.get("public_ssh_access_ttl_s", 28_800)), 28_800),
        )
        self.ip_limit = max(
            1, int(config.get("public_ssh_auth_ip_limit", 30))
        )
        self.route_limit = max(
            1, int(config.get("public_ssh_auth_route_limit", 20))
        )
        self.rate_window_s = max(
            10, int(config.get("public_ssh_auth_window_s", 60))
        )
        proxy = str(config.get("ssh_socks5_proxy") or "")
        self.socks5_proxy = proxy if proxy else ""
        if self.socks5_proxy:
            host, port_text = self.socks5_proxy.rsplit(":", 1)
            if not ipaddress.ip_address(host).is_loopback:
                raise RuntimeError("public SSH SOCKS5 proxy must be loopback")
            if not (1024 <= int(port_text) <= 65_535):
                raise RuntimeError("public SSH SOCKS5 proxy port is invalid")
        self._stop = threading.Event()
        self._server: PublicSshUnixServer | None = None
        self._thread: threading.Thread | None = None
        self._cleanup_thread: threading.Thread | None = None

    def start(self) -> None:
        if self.client_uid <= 0:
            raise RuntimeError(
                "public SSH broker requires an explicit client UID"
            )
        if not self.socks5_proxy:
            raise RuntimeError(
                "public SSH broker requires the VPS loopback SOCKS5 proxy"
            )
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            metadata = self.socket_path.lstat()
        except FileNotFoundError:
            metadata = None
        if metadata is not None:
            if not stat.S_ISSOCK(metadata.st_mode):
                raise RuntimeError(
                    "public SSH broker path exists and is not a socket"
                )
            self.socket_path.unlink()

        # Clear credentials left by a previous process before accepting new
        # public SSH connections. The route can be re-authorized immediately.
        for access_id in self.store.revoke_all_public_ssh_leases(
            "gateway_restarted"
        ):
            self.access.revoke(access_id)

        self._server = PublicSshUnixServer(
            str(self.socket_path), PublicSshRequestHandler
        )
        self._server.broker = self
        os.chmod(self.socket_path, 0o660)
        if self.socket_group:
            try:
                group_id = grp.getgrnam(self.socket_group).gr_gid
                os.chown(self.socket_path, -1, group_id)
            except (KeyError, PermissionError) as error:
                self._server.server_close()
                self.socket_path.unlink(missing_ok=True)
                raise RuntimeError(
                    "public SSH broker socket group is unavailable"
                ) from error
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="coresome-gateway-public-ssh",
            daemon=True,
        )
        self._thread.start()
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop,
            name="coresome-gateway-public-ssh-cleanup",
            daemon=True,
        )
        self._cleanup_thread.start()
        LOG.info("public SSH broker listening at %s", self.socket_path)

    def close(self) -> None:
        self._stop.set()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        self.socket_path.unlink(missing_ok=True)
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._cleanup_thread is not None:
            self._cleanup_thread.join(timeout=5)

    def _cleanup_loop(self) -> None:
        while not self._stop.wait(5):
            try:
                result = self.store.cleanup_public_ssh(
                    self.idle_timeout_s
                )
                for access_id in result.get("leases") or []:
                    self.access.revoke(str(access_id))
            except Exception:
                LOG.warning("public SSH lease cleanup failed")

    @staticmethod
    def _validate_key(
        key_type: str, key_base64: str, fingerprint: str
    ) -> tuple[str, str]:
        if key_type not in SUPPORTED_KEY_TYPES:
            raise BrokerRequestError("unsupported public key type")
        if len(key_base64) > 16_384 or "\n" in key_base64 or " " in key_base64:
            raise BrokerRequestError("public key is invalid")
        try:
            raw = base64.b64decode(key_base64, validate=True)
        except (binascii.Error, ValueError) as error:
            raise BrokerRequestError("public key is malformed") from error
        if not (32 <= len(raw) <= 16_384):
            raise BrokerRequestError("public key length is invalid")
        computed = "SHA256:" + base64.b64encode(
            hashlib.sha256(raw).digest()
        ).decode("ascii").rstrip("=")
        if not fingerprint or fingerprint != computed:
            raise BrokerRequestError("public key fingerprint mismatch")
        return computed, key_base64

    def _commercial_authorize(
        self,
        *,
        route_username: str,
        key_type: str,
        key_base64: str,
        key_fingerprint: str,
        ip_hash: str,
        check_only: bool,
    ) -> dict[str, Any]:
        try:
            result = self.commercial.authorize_public_ssh(
                {
                    "route_username": route_username,
                    "key_type": key_type,
                    "key_base64": key_base64,
                    "key_fingerprint": key_fingerprint,
                    "ip_hash": ip_hash,
                    "check_only": check_only,
                }
            )
        except ServiceClientError:
            LOG.warning("commercial public SSH authorization unavailable")
            return {"active": False, "reason": "authorization_unavailable"}
        if not isinstance(result, dict):
            return {"active": False, "reason": "invalid_authorization"}
        if result.get("active") is not True:
            reason = str(result.get("reason") or "not_authorized")
            return {"active": False, "reason": reason[:80]}
        required = (
            "user_id",
            "deployment_id",
            "infra_instance_id",
            "key_id",
            "key_fingerprint",
        )
        if any(not result.get(field) for field in required):
            return {"active": False, "reason": "invalid_authorization"}
        if result["key_fingerprint"] != key_fingerprint:
            return {"active": False, "reason": "key_mismatch"}
        return result

    def authorize(self, request: dict[str, Any]) -> dict[str, Any]:
        route = _bounded_text(
            request.get("route_username"), "route_username", 64
        )
        if not ROUTE_RE.fullmatch(route):
            return {"ok": True, "active": False, "reason": "route_invalid"}
        key_type = _bounded_text(request.get("key_type"), "key_type", 64)
        key_base64 = _bounded_text(
            request.get("key_base64"), "key_base64", 16_384
        )
        fingerprint = _bounded_text(
            request.get("key_fingerprint"), "key_fingerprint", 128
        )
        fingerprint, key_base64 = self._validate_key(
            key_type, key_base64, fingerprint
        )
        source_ip = str(request.get("client_ip") or "")
        try:
            source_ip = str(ipaddress.ip_address(source_ip))
        except ValueError:
            return {"ok": True, "active": False, "reason": "source_invalid"}
        ip_hash = privacy_hash(source_ip)
        if not self.store.public_ssh_rate_allowed(
            ip_hash=ip_hash,
            route_username=route,
            ip_limit=self.ip_limit,
            route_limit=self.route_limit,
            window_s=self.rate_window_s,
        ):
            self.store.audit(
                "public_ssh.rate_limited",
                target_type="ssh_route",
                target_id=route,
                outcome="denied",
                ip_hash=ip_hash,
                detail={"reason": "rate_limit"},
            )
            return {"ok": True, "active": False, "reason": "rate_limited"}
        decision = self._commercial_authorize(
            route_username=route,
            key_type=key_type,
            key_base64=key_base64,
            key_fingerprint=fingerprint,
            ip_hash=ip_hash,
            check_only=False,
        )
        if not decision.get("active"):
            self.store.audit(
                "public_ssh.authorization_denied",
                target_type="ssh_route",
                target_id=route,
                outcome="denied",
                ip_hash=ip_hash,
                detail={"reason": str(decision.get("reason") or "denied")[:80]},
            )
            return {
                "ok": True,
                "active": False,
                "reason": str(decision.get("reason") or "denied"),
            }
        token, grant = self.store.create_public_ssh_grant(
            {
                "route_username": route,
                "key_type": key_type,
                "key_base64": key_base64,
                "key_fingerprint": fingerprint,
                "user_id": decision["user_id"],
                "deployment_id": decision["deployment_id"],
                "infra_instance_id": decision["infra_instance_id"],
                "key_id": decision["key_id"],
            },
            ttl_s=self.auth_ttl_s,
            ip_hash=ip_hash,
        )
        self.store.audit(
            "public_ssh.authorized",
            actor_user_id=decision["user_id"],
            target_type="deployment",
            target_id=decision["deployment_id"],
            outcome="success",
            ip_hash=ip_hash,
            detail={
                "grant_id": grant["id"],
                "key_id": decision["key_id"],
                "key_fingerprint": fingerprint,
            },
        )
        return {
            "ok": True,
            "active": True,
            "auth_token": token,
            "expires_at": grant["expires_at"],
        }

    def open_backend(self, request: dict[str, Any]) -> dict[str, Any]:
        token = _bounded_text(
            request.get("auth_token"), "auth_token", 256
        )
        grant = self.store.consume_public_ssh_grant(token)
        if grant is None:
            return {"ok": True, "active": False, "reason": "grant_invalid"}
        decision = self._commercial_authorize(
            route_username=str(grant["route_username"]),
            key_type=str(grant["key_type"]),
            key_base64=str(grant["key_base64"]),
            key_fingerprint=str(grant["key_fingerprint"]),
            ip_hash=str(grant["ip_hash"]),
            check_only=True,
        )
        if not decision.get("active") or any(
            str(decision.get(field) or "") != str(grant[field])
            for field in (
                "user_id",
                "deployment_id",
                "infra_instance_id",
                "key_id",
            )
        ):
            self.store.revoke_public_ssh_scope(
                reason="authorization_changed",
                user_id=str(grant["user_id"]),
                deployment_id=str(grant["deployment_id"]),
                key_fingerprint=str(grant["key_fingerprint"]),
                ip_hash=str(grant["ip_hash"]),
            )
            return {
                "ok": True,
                "active": False,
                "reason": str(decision.get("reason") or "not_authorized"),
            }
        try:
            endpoint = self.access.prepare(
                str(grant["infra_instance_id"]),
                "ssh",
                ttl_s=self.access_ttl_s,
            )
        except ServiceClientError as error:
            LOG.warning("public SSH backend preparation failed: %s", error)
            return {
                "ok": True,
                "active": False,
                "reason": "backend_unavailable",
            }
        lease = self.store.create_public_ssh_lease(
            grant,
            access_id=endpoint.access_id,
            expires_at=min(
                endpoint.expires_at,
                time.time() + self.access_ttl_s,
            ),
        )
        self.store.audit(
            "public_ssh.session_opened",
            actor_user_id=str(grant["user_id"]),
            target_type="deployment",
            target_id=str(grant["deployment_id"]),
            outcome="success",
            ip_hash=str(grant["ip_hash"]),
            detail={
                "lease_id": lease["id"],
                "key_id": str(grant["key_id"]),
            },
        )
        return {
            "ok": True,
            "active": True,
            "lease_id": lease["id"],
            "expires_at": lease["expires_at"],
            "backend": {
                "host": endpoint.ssh_host,
                "port": endpoint.ssh_port,
                "host_public_key": endpoint.host_public_key,
                "host_key_fingerprint": endpoint.host_key_fingerprint,
                "private_key": base64.b64encode(
                    endpoint.private_key
                ).decode("ascii"),
                "socks5_proxy": self.socks5_proxy,
            },
        }

    def status(self, request: dict[str, Any]) -> dict[str, Any]:
        lease_id = _bounded_text(request.get("lease_id"), "lease_id", 128)
        lease = self.store.public_ssh_lease(lease_id)
        now = time.time()
        if (
            lease is None
            or lease.get("revoked_at") is not None
            or lease.get("closed_at") is not None
            or float(lease["expires_at"]) <= now
        ):
            if lease is not None and lease.get("revoked_at") is None:
                self.store.revoke_public_ssh_lease(
                    lease_id, "lease_expired"
                )
                self.access.revoke(str(lease["access_id"]))
            return {"ok": True, "active": False, "reason": "lease_inactive"}
        decision = self._commercial_authorize(
            route_username=str(lease["route_username"]),
            key_type=str(lease["key_type"]),
            key_base64=str(lease["key_base64"]),
            key_fingerprint=str(lease["key_fingerprint"]),
            ip_hash=str(lease["ip_hash"]),
            check_only=True,
        )
        if not decision.get("active") or any(
            str(decision.get(field) or "") != str(lease[field])
            for field in (
                "user_id",
                "deployment_id",
                "infra_instance_id",
                "key_id",
            )
        ):
            self.store.revoke_public_ssh_lease(
                lease_id,
                str(decision.get("reason") or "authorization_lost"),
            )
            self.access.revoke(str(lease["access_id"]))
            return {
                "ok": True,
                "active": False,
                "reason": str(decision.get("reason") or "not_authorized"),
            }
        self.store.touch_public_ssh_lease(lease_id)
        return {"ok": True, "active": True}

    def close_backend(self, request: dict[str, Any]) -> dict[str, Any]:
        lease_id = _bounded_text(request.get("lease_id"), "lease_id", 128)
        access_id = self.store.close_public_ssh_lease(lease_id)
        if access_id:
            self.access.revoke(access_id)
        lease = self.store.public_ssh_lease(lease_id)
        if lease is not None:
            self.store.audit(
                "public_ssh.session_closed",
                actor_user_id=str(lease["user_id"]),
                target_type="deployment",
                target_id=str(lease["deployment_id"]),
                outcome="success",
                ip_hash=str(lease["ip_hash"]),
                detail={"lease_id": lease_id},
            )
        return {"ok": True, "closed": True}

    def revoke_scope(
        self,
        *,
        reason: str,
        user_id: str | None = None,
        deployment_id: str | None = None,
        key_fingerprint: str | None = None,
        ip_hash: str = "",
    ) -> dict[str, Any]:
        access_ids, count = self.store.revoke_public_ssh_scope(
            reason=reason,
            user_id=user_id,
            deployment_id=deployment_id,
            key_fingerprint=key_fingerprint,
            ip_hash=ip_hash,
        )
        for access_id in access_ids:
            self.access.revoke(access_id)
        return {"revoked": count}

    def dispatch(self, request: dict[str, Any]) -> dict[str, Any]:
        action = str(request.get("action") or "")
        if action == "authorize":
            return self.authorize(request)
        if action == "backend":
            return self.open_backend(request)
        if action == "status":
            return self.status(request)
        if action == "close":
            return self.close_backend(request)
        raise BrokerRequestError("unsupported broker action")


class PublicSshRequestHandler(socketserver.BaseRequestHandler):
    server: "PublicSshUnixServer"

    def handle(self) -> None:
        broker = self.server.broker
        try:
            credentials = self.request.getsockopt(
                socket.SOL_SOCKET,
                socket.SO_PEERCRED,
                struct.calcsize("3i"),
            )
            _, uid, _ = struct.unpack("3i", credentials)
        except (AttributeError, OSError, struct.error):
            return
        if uid != broker.client_uid:
            self._send({"ok": False, "reason": "peer_not_authorized"})
            return
        self.request.settimeout(10)
        payload = bytearray()
        try:
            while b"\n" not in payload:
                chunk = self.request.recv(
                    min(4096, MAX_MESSAGE_BYTES + 1 - len(payload))
                )
                if not chunk:
                    break
                payload.extend(chunk)
                if len(payload) > MAX_MESSAGE_BYTES:
                    raise BrokerRequestError("broker request is too large")
            raw = bytes(payload).split(b"\n", 1)[0]
            if not raw:
                raise BrokerRequestError("broker request is empty")
            request = json.loads(raw.decode("utf-8"))
            if not isinstance(request, dict):
                raise BrokerRequestError("broker request must be an object")
            response = broker.dispatch(request)
        except (BrokerRequestError, UnicodeDecodeError, json.JSONDecodeError) as error:
            response = {"ok": False, "reason": str(error)[:120]}
        except (OSError, socket.timeout):
            response = {"ok": False, "reason": "broker_io_error"}
        except Exception:
            LOG.exception("public SSH broker request failed")
            response = {"ok": False, "reason": "broker_internal_error"}
        self._send(response)

    def _send(self, response: dict[str, Any]) -> None:
        try:
            self.request.sendall(
                json.dumps(
                    response, separators=(",", ":"), sort_keys=True
                ).encode("utf-8")
                + b"\n"
            )
        except OSError:
            pass


class PublicSshUnixServer(
    socketserver.ThreadingMixIn, socketserver.UnixStreamServer
):
    daemon_threads = True
    allow_reuse_address = True
    broker: PublicSshBroker
