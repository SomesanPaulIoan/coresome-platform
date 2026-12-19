from __future__ import annotations

import json
import ipaddress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


DEFAULTS: dict[str, Any] = {
    "workspace_bind": "127.0.0.7",
    "workspace_port": 29481,
    "jupyter_bind": "127.0.0.8",
    "jupyter_port": 29482,
    "internal_bind": "127.0.0.11",
    "internal_port": 29483,
    "workspace_origin": "https://100.119.169.43:9444",
    "jupyter_origin": "https://coresome-jupyter.example.invalid:9445",
    "commercial_origin": "https://100.119.169.43:8443",
    "workspace_origins": [],
    "jupyter_origins": [],
    "allow_public_origins": False,
    "cookie_secure": True,
    "connect_code_ttl_s": 60,
    "workspace_session_max_s": 28_800,
    "authorization_cache_s": 1.0,
    "request_rate_limit": 180,
    "request_rate_window_s": 10,
    "max_websockets_per_user": 24,
    "max_websockets_per_deployment": 8,
    "max_concurrent_uploads_per_session": 4,
    "upload_chunk_max_bytes": 8 * 1024 * 1024,
    "json_max_bytes": 262_144,
    "ssh_command_timeout_s": 30,
    "ssh_connect_timeout_s": 8,
    "access_ttl_s": 3600,
    "access_prepare_timeout_s": 20,
    "terminal_max_message_bytes": 65_536,
    "public_ssh_enabled": False,
    "public_ssh_socket": "/run/coresome-gateway/public-ssh.sock",
    "public_ssh_socket_group": "",
    "public_ssh_client_uid": -1,
    "public_ssh_auth_ttl_s": 30,
    "public_ssh_idle_timeout_s": 30,
    "public_ssh_access_ttl_s": 28_800,
    "public_ssh_auth_ip_limit": 30,
    "public_ssh_auth_route_limit": 20,
    "public_ssh_auth_window_s": 60,
    "deny_public_access": True,
}


def _origin(origin: str, label: str) -> str:
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            f"{label} must be an absolute HTTPS origin without a path"
        )
    return f"https://{parsed.netloc}".rstrip("/")


def _hostname(origin: str, label: str = "gateway origin") -> str:
    normalized = _origin(origin, label)
    return str(urlsplit(normalized).hostname or "").casefold()


def _is_private_host(host: str) -> bool:
    if host.endswith((".ts.net", ".internal", ".local")):
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def _configured_origins(
    merged: dict[str, Any],
    *,
    base_key: str,
    list_key: str,
) -> list[str]:
    raw = [merged[base_key]]
    values = merged.get(list_key, [])
    if not isinstance(values, list):
        raise RuntimeError(f"{list_key} must be a list of HTTPS origins")
    raw.extend(values)
    origins: list[str] = []
    for item in raw:
        normalized = _origin(str(item), list_key)
        if normalized not in origins:
            origins.append(normalized)
    return origins


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RuntimeError("gateway config must be a JSON object")
    merged = {**DEFAULTS, **raw}
    required = {
        "database",
        "migrations_dir",
        "static_dir",
        "commercial",
        "control_plane",
        "service_token_file",
    }
    missing = sorted(required - merged.keys())
    if missing:
        raise RuntimeError(
            f"gateway config is missing: {', '.join(missing)}"
        )
    workspace_origins = _configured_origins(
        merged,
        base_key="workspace_origin",
        list_key="workspace_origins",
    )
    jupyter_origins = _configured_origins(
        merged,
        base_key="jupyter_origin",
        list_key="jupyter_origins",
    )
    merged["workspace_origins"] = workspace_origins
    merged["jupyter_origins"] = jupyter_origins
    jupyter_host = _hostname(str(merged["jupyter_origin"]))
    commercial_host = _hostname(
        str(merged["commercial_origin"]), "commercial_origin"
    )
    if jupyter_host == commercial_host:
        raise RuntimeError(
            "Jupyter origin must use a distinct hostname from the privileged "
            "account dashboard origin"
        )
    if merged.get("private_only", True):
        for origin_key in ("workspace_origin", "jupyter_origin", "commercial_origin"):
            host = _hostname(str(merged[origin_key]), origin_key)
            if not _is_private_host(host):
                raise RuntimeError(
                    f"{origin_key} must use a private/Tailscale hostname "
                    "until public launch approval is recorded"
                )
        for origin_key in ("workspace_origins", "jupyter_origins"):
            for origin in merged[origin_key]:
                host = _hostname(origin, origin_key)
                if not _is_private_host(host) and not merged.get(
                    "allow_public_origins", False
                ):
                    raise RuntimeError(
                        f"{origin_key} contains a public origin without "
                        "allow_public_origins"
                    )
    for key in ("workspace_bind", "jupyter_bind", "internal_bind"):
        bind = str(merged[key])
        if not bind.startswith("127."):
            raise RuntimeError(
                "gateway listeners must bind explicit loopback addresses"
            )
    if not merged.get("allow_insecure_loopback", False):
        for key in ("tls_cert_file", "tls_key_file"):
            value = merged.get(key)
            if not isinstance(value, str) or not Path(value).is_file():
                raise RuntimeError(
                    "trusted TLS is required; configure tls_cert_file and "
                    "tls_key_file instead of bypassing certificate validation"
                )
    if not Path(str(merged["service_token_file"])).is_file():
        raise RuntimeError("gateway service token file is unavailable")
    return merged
