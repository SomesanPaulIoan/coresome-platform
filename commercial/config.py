from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


DEFAULTS: dict[str, Any] = {
    "bind": "127.0.0.3",
    "port": 29480,
    "max_connections": 64,
    "listen_backlog": 128,
    "public_origin": "https://100.119.169.43:8443",
    "allowed_origins": [],
    "secure_origins": [],
    "trusted_forwarded_hosts": [],
    "workspace_origin_map": {},
    "session_cookie": "coresome_session",
    "csrf_cookie": "coresome_csrf",
    "cookie_secure": True,
    "session_ttl_s": 28_800,
    "session_idle_s": 7_200,
    "login_window_s": 900,
    "login_max_attempts": 5,
    "login_lockout_s": 900,
    "mfa_enrollment_ttl_s": 900,
    "mfa_recovery_code_count": 10,
    "registration_mode": "invite",
    "billing_sync_interval_s": 15,
    "balance_enforcement": True,
    "allocation_memory_headroom_mb": 2048,
    "location_labels": {
        "rig1": "Bistrița, Romania",
        "rig2": "Bistrița, Romania",
        "rig3": "Bistrița, Romania",
        "rig4": "Năsăud, Romania",
    },
    "launch_blockers": [
        "Independent security review for shared-kernel native Docker",
        "Verified per-GPU hardware sanitization before CPU/GPU reuse",
        "Production VM/microVM isolation canary",
        "Independent review and explicit approval of the browser workspace ingress",
        "PostgreSQL migration and highly available controller",
        "Second off-site encrypted backup copy",
        "Configured external paging destination and on-call owner",
    ],
}


def _origin(value: object, label: str) -> str:
    text = str(value or "").strip()
    parsed = urlsplit(text)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            f"{label} must be an absolute HTTP(S) origin without a path"
        )
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RuntimeError("commercial config must be a JSON object")
    merged = {**DEFAULTS, **raw}
    required = {
        "database",
        "migrations_dir",
        "static_dir",
        "infra",
    }
    missing = sorted(required - merged.keys())
    if missing:
        raise RuntimeError(f"commercial config is missing: {', '.join(missing)}")
    infra = merged["infra"]
    if not isinstance(infra, dict):
        raise RuntimeError("commercial config infra must be an object")
    for key in ("base_url", "ca_cert", "token_file"):
        if not isinstance(infra.get(key), str) or not infra[key]:
            raise RuntimeError(f"commercial config infra.{key} is required")
    gateway = merged.get("gateway")
    if gateway is not None:
        if not isinstance(gateway, dict):
            raise RuntimeError("commercial config gateway must be an object")
        for key in (
            "base_url",
            "client_token_file",
            "inbound_token_file",
        ):
            if not isinstance(gateway.get(key), str) or not gateway[key]:
                raise RuntimeError(
                    f"commercial config gateway.{key} is required"
                )
    public_origin = _origin(merged["public_origin"], "commercial public_origin")
    allowed_raw = merged.get("allowed_origins", [])
    if not isinstance(allowed_raw, list):
        raise RuntimeError("commercial allowed_origins must be a list")
    allowed_origins = [public_origin]
    for item in allowed_raw:
        normalized = _origin(item, "commercial allowed_origins")
        if normalized not in allowed_origins:
            allowed_origins.append(normalized)
    admin_origin = _origin(
        merged.get("admin_origin") or public_origin,
        "commercial admin_origin",
    )
    if admin_origin not in allowed_origins:
        raise RuntimeError(
            "commercial admin_origin must be included in allowed_origins"
        )
    secure_raw = merged.get("secure_origins", [])
    if not isinstance(secure_raw, list):
        raise RuntimeError("commercial secure_origins must be a list")
    secure_origins = [
        _origin(item, "commercial secure_origins") for item in secure_raw
    ]
    if any(item not in allowed_origins for item in secure_origins):
        raise RuntimeError(
            "commercial secure_origins must be included in allowed_origins"
        )
    trusted_hosts = merged.get("trusted_forwarded_hosts", [])
    if not isinstance(trusted_hosts, list) or any(
        not isinstance(item, str) or not item for item in trusted_hosts
    ):
        raise RuntimeError(
            "commercial trusted_forwarded_hosts must be a list of hosts"
        )
    origin_map = merged.get("workspace_origin_map", {})
    if not isinstance(origin_map, dict):
        raise RuntimeError("commercial workspace_origin_map must be an object")
    normalized_map: dict[str, dict[str, str | None]] = {}
    for raw_origin, tools in origin_map.items():
        origin = _origin(raw_origin, "workspace_origin_map origin")
        if origin not in allowed_origins:
            raise RuntimeError(
                "workspace_origin_map origins must be allowed browser origins"
            )
        if not isinstance(tools, dict):
            raise RuntimeError(
                "workspace_origin_map values must be tool objects"
            )
        mapped: dict[str, str | None] = {}
        for tool, target in tools.items():
            if tool not in {"terminal", "files", "jupyter", "application"}:
                raise RuntimeError(
                    f"workspace_origin_map has an unsupported tool: {tool}"
                )
            mapped[tool] = (
                None if target is None else _origin(target, f"workspace_origin_map.{tool}")
            )
        normalized_map[origin] = mapped
    merged["public_origin"] = public_origin
    merged["admin_origin"] = admin_origin
    merged["allowed_origins"] = allowed_origins
    merged["secure_origins"] = secure_origins
    merged["trusted_forwarded_hosts"] = trusted_hosts
    merged["workspace_origin_map"] = normalized_map
    return merged
