from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULTS: dict[str, Any] = {
    "bind": "127.0.0.3",
    "port": 29480,
    "public_origin": "https://100.119.169.43:8443",
    "session_cookie": "coresome_session",
    "csrf_cookie": "coresome_csrf",
    "cookie_secure": True,
    "session_ttl_s": 28_800,
    "session_idle_s": 7_200,
    "login_window_s": 900,
    "login_max_attempts": 5,
    "login_lockout_s": 900,
    "registration_mode": "invite",
    "billing_sync_interval_s": 15,
    "balance_enforcement": True,
    "location_labels": {
        "rig1": "EU West · Site A",
        "rig2": "EU West · Site B",
        "rig3": "EU West · Site C",
        "rig4": "EU West · Site D",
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
    if not str(merged["public_origin"]).startswith(("https://", "http://")):
        raise RuntimeError("commercial public_origin must be an absolute URL")
    return merged
