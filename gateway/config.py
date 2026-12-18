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
    "deny_public_access": True,
}


def _hostname(origin: str) -> str:
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RuntimeError("gateway origins must be absolute HTTPS URLs")
    return parsed.hostname.casefold()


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
    workspace_host = _hostname(str(merged["workspace_origin"]))
    jupyter_host = _hostname(str(merged["jupyter_origin"]))
    commercial_host = _hostname(str(merged["commercial_origin"]))
    if jupyter_host == commercial_host:
        raise RuntimeError(
            "Jupyter origin must use a distinct hostname from the privileged "
            "account dashboard origin"
        )
    if merged.get("private_only", True):
        for origin_key in (
            "workspace_origin",
            "jupyter_origin",
            "commercial_origin",
        ):
            host = _hostname(str(merged[origin_key]))
            private_name = host.endswith((".ts.net", ".internal", ".local"))
            try:
                address = ipaddress.ip_address(host)
                private_address = not address.is_global
            except ValueError:
                private_address = False
            if not (private_name or private_address):
                raise RuntimeError(
                    f"{origin_key} must use a private/Tailscale hostname "
                    "until public launch approval is recorded"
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
