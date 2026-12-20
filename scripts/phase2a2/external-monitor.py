#!/usr/bin/env python3
"""Independent Rig 2 monitor for VPS, production site, and encrypted backups."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


VPS_URL = "https://100.119.169.43:9443/api/v1/agent/ping"
PRODUCTION_URL = "https://zecelaexamene.ro"
BACKUP_DIR = Path("/var/backups/coresome/vps")
ALERT_ROOT = Path(
    os.environ.get("CORESOME_ALERT_STATE_DIR", "/var/lib/coresome-alerts")
)
WEBHOOK_CONFIG = Path(
    os.environ.get(
        "CORESOME_ALERT_CONFIG", "/etc/coresome-alerting/webhook.json"
    )
)
REMINDER_S = max(
    300, int(os.environ.get("CORESOME_ALERT_REMINDER_S", "21600"))
)
CHECK_SEVERITY = {
    "controller": "critical",
    "production_site": "critical",
    "backup": "critical",
}


def check_controller() -> dict:
    context = ssl.create_default_context(cafile="/etc/coresome-agent/ca.crt")
    context.load_cert_chain(
        "/etc/coresome-agent/agent.crt",
        "/etc/coresome-agent/agent.key",
    )
    started = time.monotonic()
    request = urllib.request.Request(
        VPS_URL,
        data=b"{}",
        headers={
            "Content-Type": "application/json",
            "X-Coresome-Nonce": secrets.token_hex(16),
            "X-Coresome-Timestamp": str(int(time.time())),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, context=context, timeout=6) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return {
        "ok": bool(payload.get("ok")),
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
    }


def check_production() -> dict:
    started = time.monotonic()
    parsed = urllib.parse.urlsplit(PRODUCTION_URL)
    connection = http.client.HTTPSConnection(
        parsed.hostname or "",
        parsed.port or 443,
        timeout=8,
        context=ssl.create_default_context(),
    )
    try:
        connection.request(
            "GET",
            parsed.path or "/",
            headers={"User-Agent": "Coresome-External-Monitor/2"},
        )
        response = connection.getresponse()
        response.read(256 * 1024)
        certificate = connection.sock.getpeercert() if connection.sock else {}
        not_after = certificate.get("notAfter") if isinstance(certificate, dict) else None
        days_remaining = (
            round((ssl.cert_time_to_seconds(not_after) - time.time()) / 86400, 2)
            if not_after
            else None
        )
        return {
            "ok": 200 <= response.status < 400
            and (days_remaining is None or days_remaining > 14),
            "status": response.status,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "certificate_days_remaining": days_remaining,
        }
    finally:
        connection.close()


def check_backup() -> dict:
    candidates = sorted(
        path
        for path in BACKUP_DIR.glob("control-plane-*.tar.gz.gpg")
        if path.is_file()
    )
    if not candidates:
        return {"ok": False, "error": "no encrypted backup found"}
    latest = candidates[-1]
    age = max(0.0, time.time() - latest.stat().st_mtime)
    sidecar = Path(f"{latest}.sha256")
    expected = ""
    if sidecar.is_file():
        fields = sidecar.read_text(encoding="utf-8").split()
        expected = fields[0] if fields else ""
    digest = hashlib.sha256(latest.read_bytes()).hexdigest()
    return {
        "ok": age <= 36 * 3600 and bool(expected) and digest == expected,
        "file": latest.name,
        "age_s": round(age, 2),
        "size_bytes": latest.stat().st_size,
        "checksum": digest == expected,
    }


def _safe_channel_name(value: object, fallback: str) -> str:
    name = str(value or fallback).strip()
    if not name or len(name) > 64 or any(ord(ch) < 32 for ch in name):
        raise ValueError("alert channel name is invalid")
    return name


def load_alert_channels(path: Path | None = None) -> list[dict[str, Any]]:
    config_path = path or WEBHOOK_CONFIG
    if not config_path.is_file():
        return []
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("alert config must be a JSON object")
    if "channels" in raw:
        values = raw["channels"]
    elif raw.get("url"):
        # Backward compatibility with the original single-webhook file.
        values = [
            {
                "type": "webhook",
                "name": "owner",
                "url": raw.get("url"),
                "token_file": raw.get("token_file"),
            }
        ]
    else:
        raise ValueError("alert config has no channels")
    if not isinstance(values, list) or not values or len(values) > 16:
        raise ValueError("alert channels must be a bounded non-empty list")
    channels: list[dict[str, Any]] = []
    names: set[str] = set()
    for index, item in enumerate(values):
        if not isinstance(item, dict):
            raise ValueError("alert channel must be an object")
        kind = str(item.get("type") or "webhook")
        name = _safe_channel_name(item.get("name"), f"channel-{index + 1}")
        if name in names:
            raise ValueError("alert channel names must be unique")
        names.add(name)
        severities = item.get("severities") or ["critical", "warning"]
        if not isinstance(severities, list) or any(
            value not in {"critical", "warning", "info"} for value in severities
        ):
            raise ValueError("alert channel severities are invalid")
        channel = dict(item)
        channel["type"] = kind
        channel["name"] = name
        channel["severities"] = severities
        if kind == "webhook":
            url = str(channel.get("url") or "")
            if not url.startswith("https://"):
                raise ValueError("alert webhook must use HTTPS")
            token_file = channel.get("token_file")
            if token_file and not Path(str(token_file)).is_absolute():
                raise ValueError("alert token_file must be absolute")
        elif kind == "telegram":
            if not str(channel.get("chat_id") or "").strip():
                raise ValueError("Telegram alert channel requires chat_id")
            token_file = Path(str(channel.get("bot_token_file") or ""))
            if not token_file.is_absolute():
                raise ValueError(
                    "Telegram alert channel requires an absolute bot_token_file"
                )
        else:
            raise ValueError("unsupported alert channel type")
        channels.append(channel)
    return channels


def _post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, sort_keys=True).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return {"ok": 200 <= response.status < 300, "status": response.status}


def deliver_event(
    event: dict[str, Any], channels: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for channel in channels:
        if event["severity"] not in channel["severities"]:
            continue
        try:
            if channel["type"] == "webhook":
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": "Coresome-External-Monitor/2",
                }
                token_file = channel.get("token_file")
                if token_file:
                    token = Path(str(token_file)).read_text(
                        encoding="utf-8"
                    ).strip()
                    headers["Authorization"] = "Bearer " + token
                result = _post_json(str(channel["url"]), event, headers)
            else:
                token = Path(str(channel["bot_token_file"])).read_text(
                    encoding="utf-8"
                ).strip()
                if not token or any(ch.isspace() for ch in token):
                    raise ValueError("Telegram bot token is invalid")
                text = (
                    f"[{event['severity'].upper()}] {event['summary']} "
                    f"event={event['event']} source={event['source']} "
                    f"time={event['created_at']}"
                )
                result = _post_json(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    {
                        "chat_id": str(channel["chat_id"]),
                        "text": text,
                        "disable_web_page_preview": True,
                    },
                    {
                        "Content-Type": "application/json",
                        "User-Agent": "Coresome-External-Monitor/2",
                    },
                )
            results.append(
                {
                    "channel": channel["name"],
                    "ok": bool(result.get("ok")),
                    "status": result.get("status"),
                }
            )
        except Exception as error:
            # Return only the exception type: URLs and token paths must not
            # enter logs or alert state.
            results.append(
                {
                    "channel": channel["name"],
                    "ok": False,
                    "error": type(error).__name__,
                }
            )
    return results


def _alert_state(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {"version": 2, "active": {}, "pending_resolved": {}}
    if isinstance(value, dict) and value.get("version") == 2:
        return {
            "version": 2,
            "active": value.get("active") or {},
            "pending_resolved": value.get("pending_resolved") or {},
        }
    return {"version": 2, "active": {}, "pending_resolved": {}}


def process_alerts(
    checks: dict[str, dict[str, Any]],
    *,
    channels: list[dict[str, Any]],
    now: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    observed = time.time() if now is None else float(now)
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(observed))
    state = _alert_state(ALERT_ROOT / "state.json")
    active: dict[str, dict[str, Any]] = dict(state["active"])
    pending_resolved: dict[str, dict[str, Any]] = dict(
        state["pending_resolved"]
    )
    attempted: list[dict[str, Any]] = []

    def event_for(
        name: str,
        event_type: str,
        summary: str,
        record: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "created_at": timestamp,
            "event": event_type,
            "fingerprint": str(record.get("fingerprint") or name),
            "severity": CHECK_SEVERITY.get(name, "critical"),
            "source": "coresome-rig2-external-monitor",
            "summary": summary,
            "check": name,
            "result": checks.get(name, {}),
        }

    for name in sorted(CHECK_SEVERITY):
        result = checks.get(name) or {}
        failing = not bool(result.get("ok"))
        severity = CHECK_SEVERITY.get(name, "critical")
        targets = [
            channel for channel in channels if severity in channel["severities"]
        ]
        target_names = {channel["name"] for channel in targets}
        if failing:
            record = active.get(name)
            if record is None:
                record = {
                    "active": True,
                    "first_seen": observed,
                    "fingerprint": f"{name}:{int(observed)}",
                    "last_sent": None,
                    "delivered": [],
                }
            reminder_due = record.get("last_sent") is None or (
                observed - float(record["last_sent"]) >= REMINDER_S
            )
            if reminder_due and targets:
                if record.get("last_sent") is not None:
                    # A new reminder cycle notifies every configured channel.
                    record["delivered"] = []
                delivered = set(record.get("delivered") or [])
                pending_channels = [
                    channel
                    for channel in targets
                    if channel["name"] not in delivered
                ]
                if not pending_channels:
                    pending_channels = targets
                event = event_for(
                    name,
                    "firing",
                    (
                        f"Coresome {name} check remains failing"
                        if record.get("last_sent") is not None
                        else f"Coresome {name} check is failing"
                    ),
                    record,
                )
                delivery = deliver_event(event, pending_channels)
                attempted.append({**event, "delivery": delivery})
                delivered.update(
                    item["channel"] for item in delivery if item.get("ok")
                )
                if target_names.issubset(delivered):
                    record["last_sent"] = observed
                    record["delivered"] = []
                else:
                    record["delivered"] = sorted(delivered)
            active[name] = record
        else:
            record = active.pop(name, None)
            if record is not None and targets:
                pending_resolved[name] = {**record, "delivered": []}
            pending = pending_resolved.get(name)
            if pending is not None:
                delivered = set(pending.get("delivered") or [])
                pending_channels = [
                    channel
                    for channel in targets
                    if channel["name"] not in delivered
                ]
                if pending_channels:
                    event = event_for(
                        name,
                        "resolved",
                        f"Coresome {name} check recovered",
                        pending,
                    )
                    delivery = deliver_event(event, pending_channels)
                    attempted.append({**event, "delivery": delivery})
                    delivered.update(
                        item["channel"]
                        for item in delivery
                        if item.get("ok")
                    )
                if target_names.issubset(delivered):
                    pending_resolved.pop(name, None)
                else:
                    pending["delivered"] = sorted(delivered)

    state_value = {
        "version": 2,
        "active": active,
        "pending_resolved": pending_resolved,
    }
    ALERT_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = ALERT_ROOT / ".state.json.new"
    temporary.write_text(
        json.dumps(state_value, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(temporary, 0o600)
    temporary.replace(ALERT_ROOT / "state.json")
    return state_value, attempted


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    ALERT_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
    checks: dict[str, dict[str, Any]] = {}
    for name, check in (
        ("controller", check_controller),
        ("production_site", check_production),
        ("backup", check_backup),
    ):
        try:
            result = check()
        except urllib.error.HTTPError as error:
            result = {"ok": False, "status": error.code}
        except Exception as error:
            result = {"ok": False, "error": type(error).__name__}
        checks[name] = result
    failures = [name for name, result in checks.items() if not result.get("ok")]
    notification_error: str | None = None
    try:
        channels = load_alert_channels()
    except Exception as error:
        channels = []
        notification_error = type(error).__name__
    _, attempted = process_alerts(checks, channels=channels)
    delivery_failures = sum(
        1
        for event in attempted
        for result in event.get("delivery", [])
        if not result.get("ok")
    )
    report = {
        "host": socket.gethostname(),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "checks": checks,
        "failures": failures,
        "notification": {
            "configured": bool(channels),
            "ready": bool(channels)
            and notification_error is None
            and delivery_failures == 0,
            "channels": [channel["name"] for channel in channels],
            "events_attempted": len(attempted),
            "delivery_failures": delivery_failures,
            "configuration_error": notification_error,
        },
    }
    if attempted:
        alerts_log = ALERT_ROOT / "alerts.jsonl"
        with alerts_log.open(
            "a", encoding="utf-8"
        ) as stream:
            for event in attempted:
                stream.write(json.dumps(event, sort_keys=True) + "\n")
        os.chmod(alerts_log, 0o600)
    last_check = ALERT_ROOT / "last-check.json"
    last_check.write_text(
        json.dumps(report, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(last_check, 0o600)
    print(json.dumps(report, sort_keys=True))
    if notification_error or delivery_failures:
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
