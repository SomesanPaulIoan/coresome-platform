#!/usr/bin/env python3
"""Independent Rig 2 monitor for Coresome public and infrastructure health.

The monitor runs outside the primary VPS failure domain. It uses the Rig 2
mTLS agent identity to exchange sanitized fleet context and test requests with
the controller, evaluates the shared alert lifecycle, and sends branded email
notifications through a root-only SMTP configuration outside the repository.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import smtplib
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from coresome.alerting import (
    CATEGORY_DEFINITIONS,
    DEFAULT_ADMIN_URL,
    DEFAULT_RECIPIENT,
    SMTPTransport,
    _safe_value,
    default_settings,
    deliver_outbox,
    evaluate_observations,
    load_smtp_config,
    load_state,
    make_test_request_event,
    public_settings,
    save_state,
    send_test_email,
    snapshot_summary,
    validate_settings,
)


VPS_PING_URL = "https://100.119.169.43:9443/api/v1/agent/ping"
VPS_SYNC_URL = "https://100.119.169.43:9443/api/v1/agent/external-monitor/sync"
PRODUCTION_URL = "https://zecelaexamene.ro"
PUBLIC_WEB_URL = os.environ.get(
    "CORESOME_PUBLIC_WEB_URL", "https://coresome.eu"
)
PUBLIC_API_URL = os.environ.get(
    "CORESOME_PUBLIC_API_URL",
    "https://coresome.eu/api/v1/public/status",
)
PUBLIC_SSH_HOST = os.environ.get("CORESOME_PUBLIC_SSH_HOST", "coresome.eu")
PUBLIC_SSH_PORT = int(os.environ.get("CORESOME_PUBLIC_SSH_PORT", "2222"))
EXPECTED_PUBLIC_SSH_FINGERPRINT = os.environ.get(
    "CORESOME_PUBLIC_SSH_FINGERPRINT",
    "SHA256:Vbg88RcVOIZkrmitYPiandl5J81QOfz4J90aIQZdtUs",
)
AGENT_CA = "/etc/coresome-agent/ca.crt"
AGENT_CERT = "/etc/coresome-agent/agent.crt"
AGENT_KEY = "/etc/coresome-agent/agent.key"
BACKUP_DIR = Path("/var/backups/coresome/vps")
ALERT_ROOT = Path(
    os.environ.get("CORESOME_ALERT_STATE_DIR", "/var/lib/coresome-alerts")
)
SMTP_CONFIG = Path(
    os.environ.get(
        "CORESOME_SMTP_CONFIG", "/etc/coresome-alerting/smtp.json"
    )
)
TLS_MAX_WARNING_DAYS = 14.0
TLS_MIN_WARNING_DAYS = 1.0
BACKUP_MAX_AGE_S = 36 * 3600
CHECK_TIMEOUT_S = 6.0
USER_AGENT = "Coresome-External-Monitor/4.1"

CHECK_FAILURE_CATEGORIES = {
    "controller": (
        "platform.control_plane",
        "Coresome control plane",
        "critical",
    ),
    "production_site": (
        "platform.public_website",
        "zecelaexamene.ro",
        "critical",
    ),
    "public_website": (
        "platform.public_website",
        "Coresome public website",
        "critical",
    ),
    "commercial_api": (
        "platform.commercial_api",
        "Coresome commercial API",
        "critical",
    ),
    "public_ssh": (
        "platform.public_ssh",
        "Coresome public SSH gateway",
        "critical",
    ),
    "backup": (
        "backup.failure",
        "Coresome encrypted control-plane backup",
        "critical",
    ),
}

SAFE_CHECK_FIELDS = {
    "ok",
    "status",
    "latency_ms",
    "certificate_days_remaining",
    "certificate_lifetime_days",
    "content_type",
    "html_rendered_marker",
    "json_contract",
    "port",
    "host",
    "key_type",
    "host_key_matches",
    "fingerprint",
    "banner_ok",
    "age_s",
    "size_bytes",
    "checksum",
    "fresh",
    "file",
    "error",
}


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def _https_get(url: str, *, max_bytes: int = 262_144) -> dict[str, Any]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("public checks require HTTPS URLs")
    started = time.monotonic()
    connection = http.client.HTTPSConnection(
        parsed.hostname,
        parsed.port or 443,
        timeout=CHECK_TIMEOUT_S,
        context=ssl.create_default_context(),
    )
    try:
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        connection.request(
            "GET",
            target,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        )
        response = connection.getresponse()
        body = response.read(max_bytes + 1)
        certificate = connection.sock.getpeercert() if connection.sock else {}
        not_before = (
            certificate.get("notBefore")
            if isinstance(certificate, dict)
            else None
        )
        not_after = (
            certificate.get("notAfter")
            if isinstance(certificate, dict)
            else None
        )
        days_remaining = (
            round(
                (ssl.cert_time_to_seconds(not_after) - time.time()) / 86400,
                2,
            )
            if not_after
            else None
        )
        lifetime_days = (
            round(
                (
                    ssl.cert_time_to_seconds(not_after)
                    - ssl.cert_time_to_seconds(not_before)
                )
                / 86400,
                2,
            )
            if not_before and not_after
            else None
        )
        return {
            "status": response.status,
            "content_type": response.getheader("Content-Type", ""),
            "body": body[:max_bytes],
            "body_truncated": len(body) > max_bytes,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
            "certificate_days_remaining": days_remaining,
            "certificate_lifetime_days": lifetime_days,
        }
    finally:
        connection.close()


def check_controller() -> dict[str, Any]:
    context = ssl.create_default_context(cafile=AGENT_CA)
    context.load_cert_chain(AGENT_CERT, AGENT_KEY)
    started = time.monotonic()
    request = urllib.request.Request(
        VPS_PING_URL,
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


def check_production() -> dict[str, Any]:
    result = _https_get(PRODUCTION_URL)
    days = result["certificate_days_remaining"]
    return {
        "ok": 200 <= result["status"] < 400
        and (days is None or days > 0),
        "status": result["status"],
        "latency_ms": result["latency_ms"],
        "certificate_days_remaining": days,
        "certificate_lifetime_days": result.get("certificate_lifetime_days"),
    }


def check_public_website() -> dict[str, Any]:
    result = _https_get(PUBLIC_WEB_URL)
    body = bytes(result["body"]).lower()
    days = result["certificate_days_remaining"]
    looks_html = b"<!doctype html" in body or b"<html" in body
    return {
        "ok": 200 <= result["status"] < 400
        and looks_html
        and (days is None or days > 0),
        "status": result["status"],
        "content_type": result["content_type"],
        "html_rendered_marker": looks_html,
        "latency_ms": result["latency_ms"],
        "certificate_days_remaining": days,
        "certificate_lifetime_days": result.get("certificate_lifetime_days"),
    }


def check_commercial_api() -> dict[str, Any]:
    result = _https_get(PUBLIC_API_URL)
    payload: Any = None
    parse_ok = False
    try:
        payload = json.loads(bytes(result["body"]).decode("utf-8"))
        parse_ok = (
            isinstance(payload, dict)
            and isinstance(payload.get("fleet"), dict)
            and bool(payload.get("platform_state"))
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        parse_ok = False
    return {
        "ok": 200 <= result["status"] < 400 and parse_ok,
        "status": result["status"],
        "json_contract": parse_ok,
        "latency_ms": result["latency_ms"],
        "certificate_days_remaining": result["certificate_days_remaining"],
        "certificate_lifetime_days": result.get("certificate_lifetime_days"),
    }


def _ssh_public_key_fingerprint(key_blob: str) -> str:
    try:
        raw = base64.b64decode(key_blob, validate=True)
    except ValueError as error:
        raise ValueError("SSH public key is not valid base64") from error
    digest = base64.b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode(
        "ascii"
    )
    return f"SHA256:{digest}"


def check_public_ssh() -> dict[str, Any]:
    started = time.monotonic()
    process = subprocess.run(
        [
            "ssh-keyscan",
            "-T",
            str(max(2, int(CHECK_TIMEOUT_S))),
            "-p",
            str(PUBLIC_SSH_PORT),
            "-t",
            "ed25519",
            PUBLIC_SSH_HOST,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=CHECK_TIMEOUT_S + 2,
        check=False,
    )
    fingerprint = ""
    for line in process.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "ssh-ed25519":
            fingerprint = _ssh_public_key_fingerprint(parts[2])
            break
    matched = bool(fingerprint) and secrets.compare_digest(
        fingerprint, EXPECTED_PUBLIC_SSH_FINGERPRINT
    )
    return {
        "ok": process.returncode == 0 and matched,
        "host": PUBLIC_SSH_HOST,
        "port": PUBLIC_SSH_PORT,
        "key_type": "ssh-ed25519" if fingerprint else None,
        "host_key_matches": matched,
        "fingerprint": fingerprint or None,
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
        "banner_ok": process.returncode == 0 and bool(fingerprint),
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def check_backup() -> dict[str, Any]:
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
    digest = _sha256_file(latest)
    checksum_ok = bool(expected) and secrets.compare_digest(digest, expected)
    return {
        "ok": age <= BACKUP_MAX_AGE_S and checksum_ok,
        "file": latest.name,
        "age_s": round(age, 2),
        "size_bytes": latest.stat().st_size,
        "checksum": checksum_ok,
        "fresh": age <= BACKUP_MAX_AGE_S,
    }


def sync_control(report: dict[str, Any]) -> dict[str, Any]:
    context = ssl.create_default_context(cafile=AGENT_CA)
    context.load_cert_chain(AGENT_CERT, AGENT_KEY)
    request = urllib.request.Request(
        VPS_SYNC_URL,
        data=json.dumps(report, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        ),
        headers={
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "X-Coresome-Nonce": secrets.token_hex(16),
            "X-Coresome-Timestamp": str(int(time.time())),
        },
        method="POST",
    )
    with urllib.request.urlopen(request, context=context, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("control-plane monitor response is not an object")
    return payload


def _clamp_report_value(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value
    return str(value)[:120]


def _sanitize_check_result(result: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in result.items():
        if key not in SAFE_CHECK_FIELDS:
            continue
        if isinstance(value, bool) or value is None:
            clean[key] = value
        elif isinstance(value, (int, float)):
            clean[key] = value
        elif key == "error":
            candidate = re.sub(r"[^A-Za-z0-9_.-]", "", str(value))[:80]
            clean[key] = candidate or "check_error"
        else:
            clean[key] = _safe_value(value)[:160]
    return clean


def external_observations(
    checks: dict[str, dict[str, Any]],
    settings: dict[str, Any],
    *,
    now: float | None = None,
) -> list[dict[str, Any]]:
    del settings
    observed = time.time() if now is None else float(now)
    observations: list[dict[str, Any]] = []
    for check_name, (category, subject_name, severity) in CHECK_FAILURE_CATEGORIES.items():
        result = checks.get(check_name) or {}
        if result.get("ok"):
            continue
        actual_category = category
        if check_name == "backup" and result.get("checksum") is False:
            actual_category = "backup.integrity"
        measured = {
            key: _clamp_report_value(value)
            for key, value in result.items()
            if key
            in {
                "status",
                "latency_ms",
                "age_s",
                "checksum",
                "fresh",
                "host_key_matches",
                "fingerprint",
                "port",
                "json_contract",
                "html_rendered_marker",
                "certificate_days_remaining",
                "certificate_lifetime_days",
            }
        }
        if result.get("error"):
            measured["error"] = _clamp_report_value(result["error"])
        definition = CATEGORY_DEFINITIONS[actual_category]
        observations.append(
            {
                "category": actual_category,
                "subject_id": f"external:{check_name}",
                "subject_name": subject_name,
                "condition": str(result.get("error") or "health_check_failed"),
                "service": subject_name,
                "severity": severity,
                "summary": (
                    f"Independent Rig 2 monitor check failed for {subject_name}."
                ),
                "action": definition["action"],
                "measured": measured,
            }
        )
    for check_name, subject_name in (
        ("production_site", "zecelaexamene.ro TLS certificate"),
        ("public_website", "Coresome public HTTPS certificate"),
    ):
        days = (checks.get(check_name) or {}).get(
            "certificate_days_remaining"
        )
        if days is None:
            continue
        try:
            remaining = float(days)
        except (TypeError, ValueError):
            continue
        lifetime = (checks.get(check_name) or {}).get(
            "certificate_lifetime_days"
        )
        try:
            lifetime_days = float(lifetime) if lifetime is not None else 90.0
        except (TypeError, ValueError):
            lifetime_days = 90.0
        # Public IP certificates can use the CA/B short-lived profile. Use a
        # proportional warning window so a normal six-day certificate does not
        # produce a false alert for its entire lifetime.
        warning_days = min(
            TLS_MAX_WARNING_DAYS,
            max(TLS_MIN_WARNING_DAYS, lifetime_days * 0.2),
        )
        if 0 < remaining < warning_days:
            observations.append(
                {
                    "category": "platform.tls_certificate",
                    "subject_id": f"tls:{check_name}",
                    "subject_name": subject_name,
                    "condition": f"days_below:{int(round(warning_days))}",
                    "service": subject_name,
                    "severity": "warning",
                    "summary": (
                        f"TLS certificate validity is down to {remaining:.2f} days."
                    ),
                    "action": CATEGORY_DEFINITIONS["platform.tls_certificate"][
                        "action"
                    ],
                    "measured": {
                        "certificate_days_remaining": remaining,
                        "warning_threshold_days": round(warning_days, 2),
                        "certificate_lifetime_days": lifetime_days,
                        "checked_at": _iso(observed),
                    },
                }
            )
    return observations


def _read_cached_context(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    path = root / "context-cache.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return public_settings(default_settings()), []
    if not isinstance(raw, dict) or raw.get("version") != 1:
        return public_settings(default_settings()), []
    try:
        settings = public_settings(validate_settings(raw.get("settings")))
    except ValueError:
        settings = public_settings(default_settings())
    observations = raw.get("fleet_observations")
    if not isinstance(observations, list):
        observations = []
    return settings, [item for item in observations if isinstance(item, dict)]


def _write_private_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    temporary.write_text(
        json.dumps(value, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def _write_cached_context(
    root: Path, settings: dict[str, Any], fleet_observations: list[dict[str, Any]]
) -> None:
    _write_private_json(
        root / "context-cache.json",
        {
            "version": 1,
            "saved_at": _iso(time.time()),
            "settings": public_settings(settings),
            "fleet_observations": fleet_observations[:500],
        },
    )


def _notification_summary(
    state: dict[str, Any],
    settings: dict[str, Any],
    smtp: Any | None,
    *,
    configuration_error: str | None,
    outcomes: list[dict[str, Any]],
) -> dict[str, Any]:
    delivery = state.get("delivery") or {}
    return {
        "configured": smtp is not None,
        "ready": bool(smtp is not None and delivery.get("ready")),
        "credentials_pending": smtp is None and configuration_error is None,
        "configuration_error": configuration_error,
        "smtp_security": smtp.security if smtp is not None else None,
        "sender_address": smtp.from_address if smtp is not None else None,
        "recipient": settings.get("recipient") or DEFAULT_RECIPIENT,
        "last_attempt_at": delivery.get("last_attempt_at"),
        "last_success_at": delivery.get("last_success_at"),
        "last_error": delivery.get("last_error"),
        "pending_queue": int(delivery.get("pending_queue") or 0),
        "failed_24h": int(delivery.get("failed_24h") or 0),
        "events_attempted": len(outcomes),
        "delivery_failures": sum(
            1
            for outcome in outcomes
            if outcome.get("status") not in {"delivered", "pending_credentials"}
        ),
    }


def _apply_test_outcome(
    state: dict[str, Any],
    settings: dict[str, Any],
    smtp: Any | None,
    outcome: dict[str, Any],
    *,
    now: float,
) -> None:
    status = str(outcome.get("status") or "failed")
    event = make_test_request_event(settings, str(outcome.get("id")), now)
    event["delivery_status"] = status
    event["final_status"] = status
    event["attempts"] = 0 if status == "pending_credentials" else 1
    event["delivery_error"] = outcome.get("error") or outcome.get("message")
    event["last_attempt_at"] = now
    event["sent_at"] = now if status == "delivered" else None
    state.setdefault("history", []).append(event)
    state["history"] = state["history"][-500:]
    delivery = state.setdefault("delivery", {})
    delivery["configured"] = smtp is not None
    delivery["credentials_pending"] = smtp is None
    delivery["recipient"] = settings.get("recipient")
    if status == "delivered":
        delivery["last_attempt_at"] = _iso(now)
        delivery["last_success_at"] = _iso(now)
        delivery["last_error"] = None
        delivery["ready"] = True
    elif status == "failed":
        delivery["last_attempt_at"] = _iso(now)
        delivery["last_error"] = str(outcome.get("error") or "delivery_failed")
        delivery["ready"] = False
    else:
        delivery["ready"] = False
        delivery["last_error"] = "credentials_pending"


def deliver_founder_messages(
    messages: list[dict[str, Any]],
    smtp: Any | None,
    root: Path,
    *,
    now: float,
) -> list[dict[str, Any]]:
    """Send founder alerts with the Rig 2 alerts identity and deduplicate by relay id."""
    if not messages:
        return []
    ledger_path = root / "founder-delivered.json"
    try:
        sent = json.loads(ledger_path.read_text(encoding="utf-8"))
        if not isinstance(sent, dict):
            sent = {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        sent = {}
    results: list[dict[str, Any]] = []
    for item in messages[:20]:
        message_id = str(item.get("id") or "")[:180]
        if not message_id:
            continue
        if message_id in sent:
            results.append(
                {
                    "id": message_id,
                    "status": "delivered",
                    "attempt": int(item.get("attempt") or 0),
                    "recovered": True,
                }
            )
            continue
        if smtp is None:
            results.append(
                {
                    "id": message_id,
                    "status": "pending_credentials",
                    "error": "alerts_identity_unavailable",
                }
            )
            continue
        recipient = str(item.get("recipient_email") or "").strip()
        subject = str(item.get("subject") or "").strip()[:200]
        text_body = str(item.get("text_body") or "")
        html_body = str(item.get("html_body") or "")
        relay_message_id = str(item.get("message_id") or "").strip()
        if not recipient or not subject or not text_body or not relay_message_id:
            results.append(
                {
                    "id": message_id,
                    "status": "failed_permanent",
                    "error": "invalid_relay_payload",
                }
            )
            continue
        email = EmailMessage()
        email["From"] = f"Coresome Founder Notifications <{smtp.from_address}>"
        email["To"] = recipient
        email["Subject"] = subject
        email["Date"] = formatdate(localtime=False)
        email["Message-ID"] = relay_message_id
        email["Reply-To"] = "support@coresome.eu"
        email["Auto-Submitted"] = "auto-generated"
        email["X-Coresome-Event"] = str(item.get("event_id") or "")[:180]
        email.set_content(text_body)
        email.add_alternative(html_body, subtype="html")
        try:
            SMTPTransport(smtp).send(email)
        except Exception as error:
            permanent = False
            if isinstance(error, smtplib.SMTPRecipientsRefused):
                codes = [
                    int(entry[0])
                    for entry in error.recipients.values()
                    if isinstance(entry, (list, tuple))
                    and entry
                    and str(entry[0]).isdigit()
                ]
                permanent = bool(codes) and all(500 <= code < 600 for code in codes)
            elif isinstance(error, smtplib.SMTPResponseException):
                permanent = 500 <= int(error.smtp_code) < 600
            results.append(
                {
                    "id": message_id,
                    "status": "failed_permanent" if permanent else "failed",
                    "permanent": permanent,
                    "error": type(error).__name__,
                }
            )
            continue
        sent[message_id] = {
            "message_id": relay_message_id,
            "accepted_at": _iso(now),
        }
        ledger_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        temporary = ledger_path.with_name(".founder-delivered.json.new")
        temporary.write_text(
            json.dumps(sent, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.chmod(temporary, 0o600)
        temporary.replace(ledger_path)
        results.append(
            {
                "id": message_id,
                "status": "delivered",
                "attempt": int(item.get("attempt") or 0),
            }
        )
    return results


def _normalize_context(payload: dict[str, Any]) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    settings = public_settings(validate_settings(payload.get("settings")))
    fleet = payload.get("fleet_observations")
    fleet_observations = (
        [item for item in fleet if isinstance(item, dict)]
        if isinstance(fleet, list)
        else []
    )
    tests = payload.get("test_requests")
    test_requests = (
        [item for item in tests if isinstance(item, dict) and item.get("id")]
        if isinstance(tests, list)
        else []
    )
    relay = payload.get("founder_messages")
    founder_messages = (
        [item for item in relay if isinstance(item, dict) and item.get("id")]
        if isinstance(relay, list)
        else []
    )
    return (
        settings,
        fleet_observations[:500],
        test_requests[:5],
        founder_messages[:20],
    )


def run_monitor(
    *,
    checkers: dict[str, Callable[[], dict[str, Any]]] | None = None,
    control_sync: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    smtp_loader: Callable[[], Any | None] | None = None,
    smtp_override: Any | None = None,
    root: Path | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    observed = time.time() if now is None else float(now)
    alert_root = (root or ALERT_ROOT).resolve()
    alert_root.mkdir(parents=True, mode=0o700, exist_ok=True)
    checkers = checkers or {
        "controller": check_controller,
        "production_site": check_production,
        "public_website": check_public_website,
        "commercial_api": check_commercial_api,
        "public_ssh": check_public_ssh,
        "backup": check_backup,
    }
    sync = control_sync or sync_control

    checks: dict[str, dict[str, Any]] = {}

    def run_check(name: str, check: Callable[[], dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        try:
            result = check()
            if not isinstance(result, dict):
                raise TypeError("check result is not an object")
            return name, _sanitize_check_result(result)
        except urllib.error.HTTPError as error:
            return name, {"ok": False, "status": error.code, "error": "http_error"}
        except Exception as error:
            return name, {"ok": False, "error": type(error).__name__}

    with ThreadPoolExecutor(max_workers=min(6, len(checkers) or 1)) as pool:
        futures = [
            pool.submit(run_check, name, check)
            for name, check in checkers.items()
        ]
        for future in futures:
            name, result = future.result()
            checks[name] = result

    smtp_error: str | None = None
    if smtp_override is not None:
        smtp = smtp_override
        configured_smtp = True
    else:
        loader = smtp_loader or (
            lambda: load_smtp_config(SMTP_CONFIG)
        )
        configured_smtp = False
        try:
            smtp = loader()
        except Exception as error:
            smtp = None
            smtp_error = type(error).__name__

    state = load_state(alert_root / "email-state.json")
    cached_settings, cached_fleet = _read_cached_context(alert_root)
    preliminary_notification = _notification_summary(
        state,
        cached_settings,
        smtp if configured_smtp else None,
        configuration_error=smtp_error,
        outcomes=[],
    )
    failures = sorted(
        name for name, result in checks.items() if not result.get("ok")
    )
    bootstrap_report = {
        "generated_at": _iso(observed),
        "checks": checks,
        "failures": failures,
        "notification": preliminary_notification,
        "alert_state": {"pending": True},
    }
    context: dict[str, Any] | None = None
    context_error: str | None = None
    try:
        response = sync(bootstrap_report)
        context = response if isinstance(response, dict) else None
        if context is None:
            raise ValueError("empty monitor context")
    except Exception as error:
        context_error = type(error).__name__

    if context is not None:
        try:
            settings, fleet_observations, test_requests, founder_messages = _normalize_context(
                context
            )
            _write_cached_context(alert_root, settings, fleet_observations)
        except Exception as error:
            context_error = type(error).__name__
            context = None
            settings, fleet_observations = cached_settings, cached_fleet
            test_requests = []
            founder_messages = []
    else:
        settings, fleet_observations = cached_settings, cached_fleet
        test_requests = []

    observations = external_observations(checks, settings, now=observed)
    observations.extend(fleet_observations)
    if context_error and (checks.get("controller") or {}).get("ok"):
        observations.append(
            {
                "category": "platform.control_plane",
                "subject_id": "external-monitor-sync",
                "subject_name": "Coresome control plane monitor sync",
                "condition": "external_monitor_sync_failed",
                "service": "Coresome control plane",
                "severity": "critical",
                "summary": "The controller answered mTLS ping but the external monitor sync failed.",
                "action": CATEGORY_DEFINITIONS["platform.control_plane"]["action"],
                "measured": {"error_type": context_error},
            }
        )
    evaluate_observations(
        state, observations, settings, now=observed
    )

    outcomes = deliver_outbox(state, settings, smtp, now=observed)
    test_results: list[dict[str, Any]] = []
    for request in test_requests:
        request_id = str(request.get("id") or "")
        if not request_id:
            continue
        result = send_test_email(
            settings, smtp, request_id, now=observed
        )
        test_results.append(result)
        _apply_test_outcome(
            state, settings, smtp, result, now=observed
        )
    founder_results = deliver_founder_messages(
        founder_messages,
        smtp,
        alert_root,
        now=observed,
    )

    notification = _notification_summary(
        state,
        settings,
        smtp,
        configuration_error=smtp_error,
        outcomes=outcomes,
    )
    alert_state = snapshot_summary(
        state, settings, smtp_configured=smtp is not None
    )
    report = {
        "host": socket.gethostname(),
        "timestamp": _iso(observed),
        "generated_at": _iso(observed),
        "checks": checks,
        "failures": failures,
        "notification": notification,
        "alert_state": alert_state,
        "alert_outcomes": outcomes,
        "test_results": test_results,
        "founder_delivery_results": founder_results,
        "fleet_observations": len(fleet_observations),
        "control_sync": {"context": "ok" if context is not None else context_error},
    }

    final_sync_error: str | None = None
    if context is not None:
        try:
            sync(report)
            report["control_sync"]["report"] = "ok"
        except Exception as error:
            final_sync_error = type(error).__name__
            report["control_sync"]["report"] = final_sync_error
    else:
        report["control_sync"]["report"] = "skipped"

    save_state(alert_root / "email-state.json", state)
    _write_private_json(alert_root / "last-check.json", report)
    return report


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    report = run_monitor()
    print(json.dumps(report, sort_keys=True))
    if report["failures"]:
        return 1
    if report["notification"].get("configuration_error"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
