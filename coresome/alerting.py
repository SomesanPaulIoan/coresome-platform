from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import hashlib
import html
import json
import os
from pathlib import Path
import re
import secrets
import smtplib
import ssl
import stat
import time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_RECIPIENT = "paul.somesan02@gmail.com"
DEFAULT_ADMIN_URL = "http://100.119.169.43:8443/admin?tab=notifications"
BRAND_NAME = "Coresome"
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
SENSITIVE_KEY_RE = re.compile(
    r"(?i)(?:password|passwd|token|secret|api[_-]?key|authorization|private[_-]?key)"
)
SEVERITIES = ("info", "warning", "error", "critical")
SEVERITY_RANK = {value: index for index, value in enumerate(SEVERITIES)}
SEVERITY_LABELS = {
    "info": "INFO",
    "warning": "WARNING",
    "error": "ERROR",
    "critical": "CRITICAL",
    "resolved": "RESOLVED",
}
SEVERITY_COLORS = {
    "info": "#2563eb",
    "warning": "#b86e00",
    "error": "#c2410c",
    "critical": "#b42318",
    "resolved": "#087443",
}

# The rule catalogue is intentionally data-driven. The external monitor emits
# observations using these identifiers; settings can enable/disable rules,
# tune the minimum duration and choose severity without changing code.
CATEGORY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "fleet.host_offline": {
        "group": "Hardware and fleet", "label": "Host offline",
        "severity": "critical", "min_duration_s": 60,
        "action": "Check rig power, network, SSH/recovery console and Tailscale; keep claimed GPUs fenced until the agent returns.",
    },
    "fleet.agent_heartbeat_timeout": {
        "group": "Hardware and fleet", "label": "Agent heartbeat timeout",
        "severity": "critical", "min_duration_s": 60,
        "action": "Verify coresome-agent.service and mTLS connectivity on the affected rig; do not release GPU claims on timeout alone.",
    },
    "fleet.gpu_failure": {
        "group": "Hardware and fleet", "label": "GPU failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect nvidia-smi, kernel Xid and Remapped Rows; quarantine the exact GPU UUID before any reuse.",
    },
    "fleet.gpu_xid": {
        "group": "Hardware and fleet", "label": "GPU Xid error",
        "severity": "critical", "min_duration_s": 60,
        "action": "Preserve kernel/NVRM evidence, quarantine the GPU and inspect adjacent PCIe/IOMMU peers before reset planning.",
    },
    "fleet.gpu_quarantine": {
        "group": "Hardware and fleet", "label": "GPU quarantined",
        "severity": "warning", "min_duration_s": 0,
        "action": "Confirm the quarantine reason and schedule measured requalification; do not restore allocation until evidence is attached.",
    },
    "fleet.gpu_temperature": {
        "group": "Hardware and fleet", "label": "GPU temperature elevated",
        "severity": "warning", "min_duration_s": 300,
        "action": "Check airflow, fan/power limits and sustained load; reduce or stop the workload if temperature continues rising.",
    },
    "fleet.ssd_health": {
        "group": "Hardware and fleet", "label": "SSD health degradation",
        "severity": "error", "min_duration_s": 60,
        "action": "Inspect SMART/NVMe health, filesystem errors and backup integrity; avoid provisioning new workspaces on this host.",
    },
    "fleet.storage_capacity": {
        "group": "Hardware and fleet", "label": "Critical local storage capacity",
        "severity": "error", "min_duration_s": 120,
        "action": "Drain the host, inspect Docker/root/infrastructure usage and preserve existing customer workspaces.",
    },
    "fleet.mining_interruption": {
        "group": "Hardware and fleet", "label": "Unexpected mining interruption",
        "severity": "warning", "min_duration_s": 120,
        "action": "Confirm no active customer claim exists, inspect the independent miner unit/container and restore only the affected GPU.",
    },
    "fleet.gpu_release_failure": {
        "group": "Hardware and fleet", "label": "GPU release or reassignment failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Keep the GPU fenced, inspect the agent cleanup result and require acknowledged recovery before reuse.",
    },
    "workload.provisioning_failed": {
        "group": "Customer workloads", "label": "Failed provisioning",
        "severity": "error", "min_duration_s": 60,
        "action": "Inspect deployment events, agent command result, image/signature verification and host capacity before retrying.",
    },
    "workload.unexpected_termination": {
        "group": "Customer workloads", "label": "Unexpected instance termination",
        "severity": "error", "min_duration_s": 60,
        "action": "Inspect instance status/error, host agent events and container state; preserve any retained encrypted workspace.",
    },
    "workload.restart_failed": {
        "group": "Customer workloads", "label": "Failed workload restart",
        "severity": "error", "min_duration_s": 60,
        "action": "Keep the workspace retained and inspect scheduler/agent restart errors; do not create a duplicate allocation.",
    },
    "workload.allocation_failed": {
        "group": "Customer workloads", "label": "Failed GPU allocation",
        "severity": "error", "min_duration_s": 60,
        "action": "Check scheduler capacity, exact GPU claims and transaction errors; confirm no partial state remains.",
    },
    "workload.orphaned_container": {
        "group": "Customer workloads", "label": "Orphaned customer container",
        "severity": "critical", "min_duration_s": 60,
        "action": "Keep resources fenced and inspect local claims; clean only the exact orphan after ownership is established.",
    },
    "workload.resource_inconsistency": {
        "group": "Customer workloads", "label": "Resource allocation inconsistency",
        "severity": "critical", "min_duration_s": 60,
        "action": "Run scheduler reconciliation and inspect GPU/storage/port ownership before releasing anything.",
    },
    "workload.failure_rate": {
        "group": "Customer workloads", "label": "Abnormal workload failure rate",
        "severity": "error", "min_duration_s": 300,
        "action": "Review recent deployment failures by host/image and pause new allocations if the rate remains elevated.",
    },
    "platform.public_website": {
        "group": "Platform operations", "label": "Public website unavailable",
        "severity": "critical", "min_duration_s": 60,
        "action": "Check the public HTTPS relay, DNS/certificate and protected Caddy route without restarting unrelated services.",
    },
    "platform.commercial_api": {
        "group": "Platform operations", "label": "Commercial API unavailable",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect the isolated commercial unit and its loopback health endpoint; preserve zle-prod.",
    },
    "platform.control_plane": {
        "group": "Platform operations", "label": "Control plane unavailable",
        "severity": "critical", "min_duration_s": 60,
        "action": "Check the controller unit, mTLS agent endpoint and database availability; agents retain local GPU fences.",
    },
    "platform.public_ssh": {
        "group": "Platform operations", "label": "Public SSH gateway unavailable",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect the dedicated public SSH unit and broker socket; do not expose a raw rig SSH endpoint.",
    },
    "platform.gateway": {
        "group": "Platform operations", "label": "Browser gateway unavailable",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect the gateway unit and private health endpoint; session grants fail closed until it returns.",
    },
    "platform.database": {
        "group": "Platform operations", "label": "Database unavailable or unhealthy",
        "severity": "critical", "min_duration_s": 60,
        "action": "Check database connectivity/integrity, locks and backup freshness; do not start a second scheduler authority.",
    },
    "platform.api_errors": {
        "group": "Platform operations", "label": "Excessive API errors",
        "severity": "error", "min_duration_s": 300,
        "action": "Inspect recent audit/application errors, dependency health and request IDs; avoid speculative reloads.",
    },
    "platform.latency": {
        "group": "Platform operations", "label": "Abnormal request latency",
        "severity": "warning", "min_duration_s": 300,
        "action": "Compare database, CPU, disk and upstream latencies; investigate before latency becomes an outage.",
    },
    "platform.scheduler_reconciliation": {
        "group": "Platform operations", "label": "Scheduler reconciliation failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect reconciliation/system events and keep uncertain resources fenced until acknowledged cleanup.",
    },
    "platform.background_job": {
        "group": "Platform operations", "label": "Background job failure",
        "severity": "error", "min_duration_s": 120,
        "action": "Inspect the service journal for the failed billing/sync/reconciliation job and its last successful run.",
    },
    "billing.payment_webhook_failed": {
        "group": "Payments and billing", "label": "Payment webhook processing failure",
        "severity": "error", "min_duration_s": 120,
        "action": "Inspect the registered Revolut webhook, raw-body signature checks and the commercial service journal. Never credit from a redirect or forged callback.",
    },
    "billing.reconciliation_discrepancy": {
        "group": "Payments and billing", "label": "Payment or refund reconciliation discrepancy",
        "severity": "critical", "min_duration_s": 120,
        "action": "Compare the immutable Coresome order with Revolut's authoritative server-side state. Keep financial gates closed until the discrepancy is explained.",
    },
    "billing.invoice_failure": {
        "group": "Payments and billing", "label": "SmartBill invoice processing failure",
        "severity": "error", "min_duration_s": 120,
        "action": "Inspect the durable invoice queue and reconcile SmartBill before retrying. Never retry an ambiguous submission blindly.",
    },
    "billing.duplicate_event_attempt": {
        "group": "Payments and billing", "label": "Repeated financial event delivery",
        "severity": "warning", "min_duration_s": 300,
        "action": "Confirm the duplicates were suppressed by event fingerprints and inspect provider delivery health; do not create additional credits.",
    },
    "billing.ledger_inconsistency": {
        "group": "Payments and billing", "label": "Financial ledger inconsistency",
        "severity": "critical", "min_duration_s": 60,
        "action": "Freeze real-balance spending, preserve the append-only ledger and reconcile the exact entry chain before accepting further financial mutations.",
    },
    "email.delivery_failure": {
        "group": "Payments and billing", "label": "Transactional email delivery failure",
        "severity": "error", "min_duration_s": 300,
        "action": "Inspect Purelymail SMTP authentication, the exact identity credential and the commercial outbox; verify one controlled delivery after repair.",
    },
    "email.mailbox_failure": {
        "group": "Payments and billing", "label": "Support or contact mailbox synchronization failure",
        "severity": "error", "min_duration_s": 300,
        "action": "Inspect TLS-only IMAP connectivity and the mailbox UID state. Keep customer replies available through the authenticated workspace.",
    },
    "email.queue_backlog": {
        "group": "Payments and billing", "label": "Transactional email queue backlog",
        "severity": "warning", "min_duration_s": 600,
        "action": "Inspect outbox age, worker progress, SMTP rate limits and retry scheduling. Avoid duplicate manual sends.",
    },
    "platform.tls_certificate": {
        "group": "Platform operations", "label": "TLS certificate approaching expiration",
        "severity": "warning", "min_duration_s": 0,
        "action": "Verify certificate issuance/renewal and the public relay; renew before the remaining validity falls below one week.",
    },
    "backup.failure": {
        "group": "Backup and security", "label": "Backup failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect the backup unit and VPS/Rig 2 connectivity; preserve the last known-good encrypted archive.",
    },
    "backup.integrity": {
        "group": "Backup and security", "label": "Backup integrity failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Do not rotate out the last known-good copy; investigate checksum, encryption key and archive integrity.",
    },
    "backup.restore_verification": {
        "group": "Backup and security", "label": "Restore verification failed",
        "severity": "critical", "min_duration_s": 60,
        "action": "Stop relying on that archive, decrypt/inspect in a root-only isolated environment and rerun the restore drill.",
    },
    "security.suspicious_auth": {
        "group": "Backup and security", "label": "Suspicious authentication activity",
        "severity": "warning", "min_duration_s": 120,
        "action": "Review rate-limit/audit events, source hashes and affected accounts without exposing credentials.",
    },
    "security.authorization_anomaly": {
        "group": "Backup and security", "label": "Authorization anomaly",
        "severity": "critical", "min_duration_s": 60,
        "action": "Inspect cross-account/denied-access audit events and revoke affected sessions or keys if abuse is confirmed.",
    },
    "security.agent_failure": {
        "group": "Backup and security", "label": "Security-related agent failure",
        "severity": "critical", "min_duration_s": 60,
        "action": "Keep the affected host fenced, inspect certificate/command/authentication errors and preserve the agent journal.",
    },
    "security.critical_vulnerability": {
        "group": "Backup and security", "label": "Critical vulnerability requires attention",
        "severity": "critical", "min_duration_s": 0,
        "action": "Review the vulnerability report and remediation policy; do not deploy an unqualified image or driver change automatically.",
    },
    "security.admin_mfa_failure": {
        "group": "Backup and security", "label": "Repeated administrator MFA failures",
        "severity": "warning", "min_duration_s": 60,
        "action": "Review the hashed source and administrator audit events, preserve rate limits and verify whether the owner is attempting legitimate enrollment or login.",
    },
    "security.unauthorized_access": {
        "group": "Backup and security", "label": "Repeated unauthorized access attempts",
        "severity": "warning", "min_duration_s": 120,
        "action": "Review denied API, public-SSH and gateway audit events by source hash. Revoke affected credentials if abuse is confirmed.",
    },
}

DEFAULT_THRESHOLDS = {
    "gpu_temperature_c": 85,
    "storage_free_bytes": 50 * 1024**3,
    "api_error_rate_percent": 5,
    "api_latency_ms": 2000,
    "workload_failure_rate_percent": 20,
}
RETRY_BACKOFF_S = (60, 300, 900, 3600, 7200)
MAX_DELIVERY_ATTEMPTS = len(RETRY_BACKOFF_S)


def _bounded_int(value: object, default: int, *, low: int, high: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(low, min(high, parsed))


def _parse_iso(value: object) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def default_settings() -> dict[str, Any]:
    categories: dict[str, dict[str, Any]] = {}
    for category, definition in CATEGORY_DEFINITIONS.items():
        categories[category] = {
            "enabled": True,
            "severity": definition["severity"],
            "min_duration_s": int(definition["min_duration_s"]),
        }
    return {
        "version": 1,
        "enabled": True,
        "recipient": DEFAULT_RECIPIENT,
        "minimum_severity": "info",
        "grouping_window_s": 120,
        "reminder_interval_s": 21_600,
        "admin_url": DEFAULT_ADMIN_URL,
        "thresholds": dict(DEFAULT_THRESHOLDS),
        "categories": categories,
        "maintenance_windows": [],
    }


def validate_settings(
    value: object, *, base: dict[str, Any] | None = None
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("notification settings must be an object")
    defaults = default_settings()
    merged = {**defaults, **json.loads(json.dumps(base or {}))}
    merged.update(value)
    recipient = str(merged.get("recipient") or "").strip().lower()
    if len(recipient) > 254 or not EMAIL_RE.fullmatch(recipient):
        raise ValueError("a valid email recipient is required")
    if recipient != DEFAULT_RECIPIENT:
        raise ValueError(
            f"operational alerts must be delivered to {DEFAULT_RECIPIENT}"
        )
    minimum_severity = str(merged.get("minimum_severity") or "info").lower()
    if minimum_severity not in SEVERITY_RANK:
        raise ValueError("minimum_severity is invalid")
    admin_url = str(merged.get("admin_url") or "").strip()
    if admin_url and not re.match(r"^https?://[A-Za-z0-9.:\[\]_-]+(?:/\S*)?$", admin_url):
        raise ValueError("admin_url must be an HTTP(S) URL")
    thresholds = dict(DEFAULT_THRESHOLDS)
    raw_thresholds = merged.get("thresholds") or {}
    if not isinstance(raw_thresholds, dict):
        raise ValueError("thresholds must be an object")
    for key, default in DEFAULT_THRESHOLDS.items():
        if key in raw_thresholds:
            try:
                thresholds[key] = max(0, float(raw_thresholds[key]))
            except (TypeError, ValueError) as error:
                raise ValueError(f"threshold {key} must be numeric") from error
    raw_categories = merged.get("categories") or {}
    if not isinstance(raw_categories, dict):
        raise ValueError("categories must be an object")
    categories: dict[str, dict[str, Any]] = {}
    for category in CATEGORY_DEFINITIONS:
        raw = raw_categories.get(category)
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ValueError(f"category {category} must be an object")
        severity = str(raw.get("severity") or CATEGORY_DEFINITIONS[category]["severity"]).lower()
        if severity not in SEVERITY_RANK:
            raise ValueError(f"category {category} severity is invalid")
        categories[category] = {
            "enabled": bool(raw.get("enabled", True)),
            "severity": severity,
            "min_duration_s": _bounded_int(
                raw.get("min_duration_s", CATEGORY_DEFINITIONS[category]["min_duration_s"]),
                int(CATEGORY_DEFINITIONS[category]["min_duration_s"]),
                low=0,
                high=86_400,
            ),
        }
    raw_windows = merged.get("maintenance_windows") or []
    if not isinstance(raw_windows, list) or len(raw_windows) > 64:
        raise ValueError("maintenance_windows must be a bounded list")
    windows: list[dict[str, Any]] = []
    for index, item in enumerate(raw_windows):
        if not isinstance(item, dict):
            raise ValueError("maintenance window must be an object")
        start = _parse_iso(item.get("start"))
        end = _parse_iso(item.get("end"))
        if start is None or end is None or end <= start:
            raise ValueError(f"maintenance window {index + 1} has an invalid range")
        cats = item.get("categories") or []
        if not isinstance(cats, list) or any(c not in CATEGORY_DEFINITIONS for c in cats):
            raise ValueError(f"maintenance window {index + 1} has invalid categories")
        subjects = item.get("subjects") or []
        if not isinstance(subjects, list) or len(subjects) > 64 or any(
            not isinstance(x, str) or len(x) > 128 for x in subjects
        ):
            raise ValueError(f"maintenance window {index + 1} has invalid subjects")
        reason = " ".join(str(item.get("reason") or "scheduled maintenance").split())[:200]
        windows.append(
            {
                "start": datetime.fromtimestamp(start, timezone.utc).isoformat().replace("+00:00", "Z"),
                "end": datetime.fromtimestamp(end, timezone.utc).isoformat().replace("+00:00", "Z"),
                "start_ts": start,
                "end_ts": end,
                "categories": sorted(set(cats)),
                "subjects": [x.strip() for x in subjects if x.strip()],
                "reason": reason,
            }
        )
    return {
        "version": 1,
        "enabled": bool(merged.get("enabled", True)),
        "recipient": recipient,
        "minimum_severity": minimum_severity,
        "grouping_window_s": _bounded_int(merged.get("grouping_window_s"), 120, low=0, high=3600),
        "reminder_interval_s": _bounded_int(merged.get("reminder_interval_s"), 21_600, low=300, high=604_800),
        "admin_url": admin_url,
        "thresholds": thresholds,
        "categories": categories,
        "maintenance_windows": windows,
    }


def public_settings(settings: dict[str, Any]) -> dict[str, Any]:
    """Return settings without internal derived timestamps."""
    result = json.loads(json.dumps(settings))
    for window in result.get("maintenance_windows") or []:
        window.pop("start_ts", None)
        window.pop("end_ts", None)
    return result


def severity_allowed(settings: dict[str, Any], category: str, severity: str) -> bool:
    rule = settings["categories"].get(category)
    if not settings.get("enabled") or rule is None or not rule.get("enabled"):
        return False
    threshold = settings.get("minimum_severity", "info")
    return SEVERITY_RANK.get(severity, 99) >= SEVERITY_RANK.get(threshold, 0)


def maintenance_suppression(
    settings: dict[str, Any],
    observation: dict[str, Any],
    now: float,
) -> str | None:
    for window in settings.get("maintenance_windows") or []:
        if not (float(window["start_ts"]) <= now < float(window["end_ts"])):
            continue
        categories = window.get("categories") or []
        if categories and observation["category"] not in categories:
            continue
        subjects = window.get("subjects") or []
        if subjects and not any(
            subject in {
                observation.get("subject_id"),
                observation.get("subject_name"),
                observation.get("host"),
            }
            for subject in subjects
        ):
            continue
        return str(window.get("reason") or "maintenance window")
    return None


def observation_fingerprint(observation: dict[str, Any]) -> str:
    raw = "|".join(
        str(observation.get(key) or "")
        for key in ("category", "subject_id", "condition")
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def incident_reference(fingerprint: str, first_seen: float) -> str:
    stamp = datetime.fromtimestamp(first_seen, timezone.utc).strftime("%Y%m%d")
    return f"CNS-{stamp}-{fingerprint[:8].upper()}"


def new_state() -> dict[str, Any]:
    return {
        "version": 4,
        "incidents": {},
        "outbox": [],
        "history": [],
        "event_receipts": {},
        "delivery": {
            "configured": False,
            "ready": False,
            "credentials_pending": True,
            "last_attempt_at": None,
            "last_success_at": None,
            "last_error": None,
            "pending_queue": 0,
            "failed_24h": 0,
        },
    }


def load_state(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return new_state()
    if not isinstance(raw, dict) or raw.get("version") not in {3, 4}:
        return new_state()
    state = new_state()
    state["incidents"] = raw.get("incidents") if isinstance(raw.get("incidents"), dict) else {}
    state["outbox"] = raw.get("outbox") if isinstance(raw.get("outbox"), list) else []
    state["history"] = raw.get("history") if isinstance(raw.get("history"), list) else []
    state["event_receipts"] = (
        raw.get("event_receipts")
        if isinstance(raw.get("event_receipts"), dict)
        else {}
    )
    if isinstance(raw.get("delivery"), dict):
        state["delivery"].update(raw["delivery"])
    return state


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    temporary.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def _iso(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(float(timestamp), timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_value(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return str(value)
    text = " ".join(str(value or "").split())
    # Alert payloads must never become a secret/customer-data exfiltration path.
    text = re.sub(
        r"(?i)(password|passwd|token|secret|api[_-]?key|authorization|private[_-]?key)\s*[:=]\s*\S+",
        r"\1=[redacted]",
        text,
    )
    return text[:300]


def _safe_measurements(values: object) -> dict[str, str]:
    if not isinstance(values, dict):
        return {}
    result: dict[str, str] = {}
    for key, value in values.items():
        safe_key = _safe_value(key)
        result[safe_key] = (
            "[redacted]"
            if SENSITIVE_KEY_RE.search(str(key)) or SENSITIVE_KEY_RE.search(safe_key)
            else _safe_value(value)
        )
    return result


def _local_time(timestamp: float) -> str:
    try:
        zone = ZoneInfo("Europe/Bucharest")
    except ZoneInfoNotFoundError:
        zone = timezone(timedelta(hours=2), name="Europe/Bucharest")
    local = datetime.fromtimestamp(timestamp, zone)
    return local.strftime("%d %b %Y, %H:%M:%S %Z (%z)")


def _utc_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _duration_text(seconds: float) -> str:
    value = max(0, int(round(seconds)))
    if value < 60:
        return f"{value}s"
    if value < 3600:
        return f"{value // 60}m {value % 60}s"
    if value < 86_400:
        return f"{value // 3600}h {(value % 3600) // 60}m"
    return f"{value // 86_400}d {(value % 86_400) // 3600}h"


def _event_incidents(event: dict[str, Any]) -> list[dict[str, Any]]:
    stored = event.get("incidents")
    if isinstance(stored, list):
        return [item for item in stored if isinstance(item, dict)]
    return []


def _incident_title(incident: dict[str, Any], kind: str) -> str:
    subject = str(incident.get("subject_name") or incident.get("subject_id") or "Coresome service")
    category = str(incident.get("category") or "")
    label = str(CATEGORY_DEFINITIONS.get(category, {}).get("label") or category)
    if kind == "resolved":
        if category == "fleet.host_offline":
            return f"{subject} is back online"
        return f"{subject} recovered"
    if kind == "reminder":
        return f"{subject} is still failing"
    if kind == "test":
        return "Coresome email notifications test"
    if category == "fleet.host_offline":
        return f"{subject} is offline"
    return f"{subject} — {label.lower()}"


def render_email(
    event: dict[str, Any],
    settings: dict[str, Any],
    *,
    sender: str = "alerts@coresome.eu",
) -> EmailMessage:
    incidents = _event_incidents(event)
    kind = str(event.get("kind") or "firing")
    if not incidents:
        raise ValueError("alert event has no incident payload")
    highest = max(
        (str(item.get("severity") or "warning") for item in incidents),
        key=lambda item: SEVERITY_RANK.get(item, 0),
    )
    severity_label = SEVERITY_LABELS["resolved"] if kind == "resolved" else SEVERITY_LABELS[highest]
    if kind == "test":
        subject = "[Coresome] TEST — Email notification delivery"
    elif len(incidents) == 1:
        title = _incident_title(incidents[0], kind)
        subject = f"[Coresome] {severity_label} — {title}"
    else:
        subject = f"[Coresome] {severity_label} — {len(incidents)} incidents require attention"

    now = float(event.get("sent_at") or event.get("created_at") or time.time())
    recipient = str(settings["recipient"])
    text_lines = [
        f"{BRAND_NAME} Operations Alert",
        "",
        f"Recipient: {recipient}",
        f"Severity: {severity_label}",
        f"Event: {kind.upper()}",
        f"Detection time (Europe/Bucharest): {_local_time(float(incidents[0].get('first_seen') or now))}",
        f"Detection time (UTC): {_utc_time(float(incidents[0].get('first_seen') or now))}",
        "",
    ]
    html_incidents: list[str] = []
    for incident in incidents:
        category = str(incident.get("category") or "platform.control_plane")
        definition = (
            {"group": "Notification test", "label": "Email delivery test", "action": incident.get("action")}
            if kind == "test"
            else CATEGORY_DEFINITIONS.get(category, {})
        )
        detected = float(incident.get("first_seen") or now)
        resolved = float(incident.get("resolved_at") or now)
        duration_s = max(0.0, resolved - detected)
        reference = str(incident.get("reference") or "CNS-UNKNOWN")
        measured = incident.get("measured") if isinstance(incident.get("measured"), dict) else {}
        measured_lines = [
            f"  - {_safe_value(key)}: {_safe_value(value)}"
            for key, value in sorted(measured.items())
        ] or ["  - No additional measurements were reported."]
        explanation = str(incident.get("summary") or definition.get("label") or category)
        action = str(incident.get("action") or definition.get("action") or "Inspect the affected service and confirm recovery.")
        service = str(incident.get("service") or incident.get("host") or incident.get("subject_name") or "Coresome")
        text_lines.extend(
            [
                f"Incident: {reference}",
                f"Severity: {SEVERITY_LABELS.get(str(incident.get('severity') or highest), str(incident.get('severity')).upper())}",
                f"Category: {definition.get('group', 'Platform operations')} / {definition.get('label', category)}",
                f"Affected service/host/GPU: {service}",
                f"Detected: {_local_time(detected)} | {_utc_time(detected)}",
                f"Duration: {_duration_text(duration_s)}",
                f"Explanation: {_safe_value(explanation)}",
                "Measured values:",
                *measured_lines,
                f"Recommended action: {_safe_value(action)}",
                f"Administration: {settings.get('admin_url') or DEFAULT_ADMIN_URL}",
                "",
            ]
        )
        color = SEVERITY_COLORS.get(str(incident.get("severity") or highest), "#2563eb")
        measured_html = "".join(
            f"<tr><td style='padding:4px 8px;color:#52637a'>{html.escape(_safe_value(key))}</td>"
            f"<td style='padding:4px 8px;font-weight:600'>{html.escape(_safe_value(value))}</td></tr>"
            for key, value in sorted(measured.items())
        ) or "<tr><td colspan='2' style='padding:4px 8px;color:#52637a'>No additional measurements were reported.</td></tr>"
        html_incidents.append(
            f"""<div style="border:1px solid #dbe3ee;border-left:5px solid {color};border-radius:8px;padding:16px;margin:14px 0">
<div style="font-size:12px;color:#52637a">{html.escape(reference)}</div>
<h2 style="font-size:18px;margin:4px 0 12px">{html.escape(_incident_title(incident, kind))}</h2>
<table style="width:100%;border-collapse:collapse;font-size:14px">
<tr><td style="padding:4px 8px;color:#52637a;width:180px">Severity</td><td style="padding:4px 8px;font-weight:700;color:{color}">{html.escape(SEVERITY_LABELS.get(str(incident.get('severity') or highest), str(incident.get('severity')).upper()))}</td></tr>
<tr><td style="padding:4px 8px;color:#52637a">Category</td><td style="padding:4px 8px">{html.escape(str(definition.get('group', 'Platform operations')))} / {html.escape(str(definition.get('label', category)))}</td></tr>
<tr><td style="padding:4px 8px;color:#52637a">Affected</td><td style="padding:4px 8px">{html.escape(service)}</td></tr>
<tr><td style="padding:4px 8px;color:#52637a">Detected</td><td style="padding:4px 8px">{html.escape(_local_time(detected))}<br><span style="color:#52637a">{html.escape(_utc_time(detected))}</span></td></tr>
<tr><td style="padding:4px 8px;color:#52637a">Duration</td><td style="padding:4px 8px">{html.escape(_duration_text(duration_s))}</td></tr>
</table>
<p style="margin:14px 0 8px"><strong>Explanation</strong><br>{html.escape(_safe_value(explanation))}</p>
<p style="margin:8px 0"><strong>Measured values</strong></p>
<table style="border-collapse:collapse;font-size:13px">{measured_html}</table>
<p style="margin:14px 0 0"><strong>Recommended operator action</strong><br>{html.escape(_safe_value(action))}</p>
</div>"""
        )

    body_text = "\n".join(text_lines).rstrip()
    admin_url = html.escape(str(settings.get("admin_url") or DEFAULT_ADMIN_URL))
    body_html = f"""<!doctype html><html><body style="margin:0;background:#f4f7fb;color:#172033;font-family:Inter,Arial,sans-serif">
<div style="max-width:720px;margin:0 auto;padding:28px 16px">
<div style="background:#0b1728;color:#fff;padding:20px 24px;border-radius:10px 10px 0 0">
<div style="font-size:20px;font-weight:750;letter-spacing:-.02em">Coresome<span style="color:#73a7ff">.eu</span></div>
<div style="font-size:13px;color:#b7c5dc;margin-top:4px">Operations notification</div>
</div>
<div style="background:#fff;padding:22px 24px;border:1px solid #dbe3ee;border-top:0;border-radius:0 0 10px 10px">
<div style="font-size:13px;letter-spacing:.08em;font-weight:700;color:{SEVERITY_COLORS.get('resolved' if kind=='resolved' else highest)};margin-bottom:8px">{severity_label} · {kind.upper()}</div>
{''.join(html_incidents)}
<p style="margin:20px 0 6px"><a href="{admin_url}" style="color:#075dcc;font-weight:600">Open Coresome Operations</a></p>
<p style="font-size:12px;color:#6b7890;margin-top:16px">Automated operational message. Do not reply. Never include passwords, tokens, private keys or customer file contents in alert replies.</p>
</div></div></body></html>"""

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message["Date"] = formatdate(now, localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1] if "@" in sender else "coresome.local")
    message["Auto-Submitted"] = "auto-generated"
    message["X-Coresome-Event"] = kind
    message["X-Coresome-Incident"] = ",".join(
        str(item.get("reference") or "") for item in incidents[:8]
    )
    message.set_content(body_text)
    message.add_alternative(body_html, subtype="html")
    return message


def _event_incident_snapshot(incident: dict[str, Any], now: float, *, resolved: bool = False) -> dict[str, Any]:
    snapshot = {
        key: incident.get(key)
        for key in (
            "fingerprint", "reference", "category", "subject_id", "subject_name",
            "condition", "severity", "summary", "action", "service", "host",
            "gpu", "measured", "first_seen", "last_seen",
        )
    }
    snapshot["duration_s"] = max(0.0, now - float(incident.get("first_seen") or now))
    if resolved:
        snapshot["resolved_at"] = now
    return snapshot


def _event_kind_is_open(kind: str) -> bool:
    return kind in {"firing", "reminder"}


def _queue_event(
    state: dict[str, Any],
    kind: str,
    incident: dict[str, Any],
    settings: dict[str, Any],
    now: float,
    *,
    resolved: bool = False,
) -> dict[str, Any]:
    category = str(incident.get("category") or "")
    group = str(CATEGORY_DEFINITIONS.get(category, {}).get("group") or "Operations")
    snapshot = _event_incident_snapshot(incident, now, resolved=resolved)
    group_key = f"{group}:{kind if kind != 'reminder' else 'firing'}"
    window = int(settings.get("grouping_window_s", 120))
    if _event_kind_is_open(kind):
        for existing in state["outbox"]:
            if (
                existing.get("kind") in {"firing", "reminder"}
                and existing.get("group_key") == group_key
                and now - float(existing.get("created_at") or 0) <= window
                and existing.get("delivery_status") in {"pending", "retrying", "pending_credentials"}
            ):
                existing.setdefault("incidents", []).append(snapshot)
                existing["updated_at"] = now
                existing["grouped"] = len(existing["incidents"]) > 1
                return existing
    event = {
        "id": f"evt-{datetime.fromtimestamp(now, timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}",
        "kind": kind,
        "group_key": group_key,
        "created_at": now,
        "updated_at": now,
        "not_before": now,
        "incidents": [snapshot],
        "attempts": 0,
        "delivery_status": "pending",
        "delivery_error": None,
        "last_attempt_at": None,
        "sent_at": None,
        "grouped": False,
    }
    state["outbox"].append(event)
    return event


def evaluate_observations(
    state: dict[str, Any],
    observations: list[dict[str, Any]],
    settings: dict[str, Any],
    *,
    now: float | None = None,
) -> list[str]:
    """Update incidents and queue deduplicated/grouped email events.

    The function is deliberately independent of SMTP so threshold and
    incident lifecycle behavior can be tested deterministically.
    """
    observed = time.time() if now is None else float(now)
    seen: dict[str, dict[str, Any]] = {}
    one_shot: list[dict[str, Any]] = []
    for raw in observations:
        if not isinstance(raw, dict) or not raw.get("category"):
            continue
        category = str(raw["category"])
        if category not in CATEGORY_DEFINITIONS:
            continue
        observation = dict(raw)
        observation.setdefault("subject_id", observation.get("host") or observation.get("service") or "coresome")
        observation.setdefault("subject_name", observation.get("host") or observation.get("service") or "Coresome")
        observation.setdefault("condition", "unhealthy")
        observation.setdefault("summary", "")
        observation.setdefault("action", CATEGORY_DEFINITIONS[category]["action"])
        observation.setdefault("service", observation.get("subject_name"))
        observation.setdefault("measured", {})
        for field_name in (
            "subject_id",
            "subject_name",
            "condition",
            "service",
            "host",
            "gpu",
        ):
            if observation.get(field_name) is not None:
                observation[field_name] = _safe_value(observation[field_name])[:160]
        observation["fingerprint"] = observation_fingerprint(observation)
        if bool(observation.get("one_shot")):
            one_shot.append(observation)
            continue
        seen[observation["fingerprint"]] = observation

    incidents = state.setdefault("incidents", {})
    # Recover incidents absent from the current healthy observation set.
    for fingerprint in list(incidents.keys()):
        incident = incidents[fingerprint]
        if fingerprint in seen:
            continue
        category = str(incident.get("category") or "")
        rule = settings.get("categories", {}).get(category) or {}
        suppressed_reason = maintenance_suppression(
            settings,
            {
                "category": category,
                "subject_id": incident.get("subject_id"),
                "subject_name": incident.get("subject_name"),
                "host": incident.get("host"),
            },
            observed,
        )
        if incident.get("state") == "firing" and not suppressed_reason:
            _queue_event(state, "resolved", incident, settings, observed, resolved=True)
        incidents.pop(fingerprint, None)

    queued: list[str] = []
    receipts = state.setdefault("event_receipts", {})
    if not isinstance(receipts, dict):
        receipts = {}
        state["event_receipts"] = receipts
    for observation in one_shot:
        fingerprint = str(observation["fingerprint"])
        if fingerprint in receipts:
            continue
        # One-shot failures are discrete operational events. Record the receipt
        # so repeated snapshots do not re-alert and an absent snapshot never
        # emits a misleading recovery message.
        receipts[fingerprint] = observed
        category = observation["category"]
        rule = settings["categories"].get(category) or {}
        severity = str(
            observation.get("severity")
            or rule.get("severity")
            or CATEGORY_DEFINITIONS[category]["severity"]
        ).lower()
        if severity not in SEVERITY_RANK:
            severity = "critical"
        if not severity_allowed(settings, category, severity):
            continue
        if maintenance_suppression(settings, observation, observed):
            continue
        incident = {
            "fingerprint": fingerprint,
            "reference": incident_reference(fingerprint, observed),
            "category": category,
            "subject_id": observation["subject_id"],
            "subject_name": observation["subject_name"],
            "condition": observation["condition"],
            "severity": severity,
            "summary": _safe_value(observation.get("summary")),
            "action": _safe_value(observation.get("action")),
            "service": observation.get("service"),
            "host": observation.get("host"),
            "gpu": observation.get("gpu"),
            "measured": _safe_measurements(observation.get("measured")),
            "first_seen": observed,
            "last_seen": observed,
            "state": "firing",
            "one_shot": True,
            "last_notified": None,
            "last_attempt_at": None,
            "next_reminder_at": None,
            "delivery_status": "pending",
            "delivery_error": None,
            "suppressed": False,
            "suppressed_reason": None,
        }
        _queue_event(state, "firing", incident, settings, observed)
        queued.append(fingerprint)
    receipt_cutoff = observed - 14 * 86_400
    receipts = {
        key: value
        for key, value in receipts.items()
        if float(value or 0) >= receipt_cutoff
    }
    if len(receipts) > 1000:
        receipts = dict(
            sorted(receipts.items(), key=lambda item: float(item[1]))[-1000:]
        )
    state["event_receipts"] = receipts
    for fingerprint, observation in seen.items():
        category = observation["category"]
        rule = settings["categories"].get(category) or {}
        severity = str(observation.get("severity") or rule.get("severity") or CATEGORY_DEFINITIONS[category]["severity"]).lower()
        if severity not in SEVERITY_RANK:
            severity = "critical"
        if not severity_allowed(settings, category, severity):
            # Disabled/below-threshold observations do not create incidents.
            # If a rule was disabled while an incident was open, clear it
            # without emitting a misleading recovery message.
            incidents.pop(fingerprint, None)
            continue
        incident = incidents.get(fingerprint)
        if incident is None:
            incident = {
                "fingerprint": fingerprint,
                "reference": incident_reference(fingerprint, observed),
                "category": category,
                "subject_id": observation["subject_id"],
                "subject_name": observation["subject_name"],
                "condition": observation["condition"],
                "severity": severity,
                "summary": _safe_value(observation.get("summary")),
                "action": _safe_value(observation.get("action")),
                "service": observation.get("service"),
                "host": observation.get("host"),
                "gpu": observation.get("gpu"),
                "measured": _safe_measurements(observation.get("measured")),
                "first_seen": observed,
                "last_seen": observed,
                "state": "pending",
                "last_notified": None,
                "last_attempt_at": None,
                "next_reminder_at": None,
                "delivery_status": "pending",
                "delivery_error": None,
                "suppressed": False,
                "suppressed_reason": None,
            }
            incidents[fingerprint] = incident
        else:
            incident["last_seen"] = observed
            incident["severity"] = severity
            incident["summary"] = _safe_value(observation.get("summary"))
            incident["action"] = _safe_value(observation.get("action"))
            incident["service"] = observation.get("service")
            incident["host"] = observation.get("host")
            incident["gpu"] = observation.get("gpu")
            incident["measured"] = _safe_measurements(
                observation.get("measured")
            )

        suppressed_reason = maintenance_suppression(settings, observation, observed)
        if suppressed_reason:
            incident["suppressed"] = True
            incident["suppressed_reason"] = suppressed_reason
            continue
        incident["suppressed"] = False
        incident["suppressed_reason"] = None
        minimum_duration = int(rule.get("min_duration_s", CATEGORY_DEFINITIONS[category]["min_duration_s"]))
        if incident["state"] == "pending" and observed - float(incident["first_seen"]) >= minimum_duration:
            incident["state"] = "firing"
            _queue_event(state, "firing", incident, settings, observed)
            queued.append(fingerprint)
            continue
        if incident["state"] == "firing":
            # Do not enqueue a new event while an earlier event for this
            # incident is still waiting for delivery.
            has_open_outbox = any(
                item.get("kind") in {"firing", "reminder"}
                and any(
                    str(entry.get("fingerprint")) == fingerprint
                    for entry in _event_incidents(item)
                )
                for item in state["outbox"]
            )
            if has_open_outbox:
                continue
            reminder_interval = int(settings.get("reminder_interval_s", 21_600))
            last_notified = incident.get("last_notified")
            if last_notified is None or observed - float(last_notified) >= reminder_interval:
                _queue_event(state, "reminder", incident, settings, observed)
                queued.append(fingerprint)
    return queued


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    from_address: str
    username: str = ""
    password: str = field(default="", repr=False)
    security: str = "starttls"
    timeout_s: int = 15
    allow_insecure_loopback: bool = False


def load_smtp_config(
    path: Path,
    *,
    allow_insecure_loopback: bool = False,
) -> SMTPConfig | None:
    """Load SMTP credentials without exposing them in logs or API output."""
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("SMTP config must be a JSON object")
    if os.geteuid() == 0:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise ValueError("SMTP config must be mode 0600 or stricter")
    host = str(raw.get("host") or "").strip()
    from_address = str(raw.get("from_address") or "").strip().lower()
    security = str(raw.get("security") or "starttls").lower()
    try:
        port = int(raw.get("port") or (465 if security == "ssl" else 587))
        timeout_s = max(3, min(60, int(raw.get("timeout_s") or 15)))
    except (TypeError, ValueError) as error:
        raise ValueError("SMTP port/timeout is invalid") from error
    if not host or len(host) > 253:
        raise ValueError("SMTP host is invalid")
    if not EMAIL_RE.fullmatch(from_address):
        raise ValueError("SMTP from_address is invalid")
    if security not in {"starttls", "ssl", "none"}:
        raise ValueError("SMTP security must be starttls, ssl or none")
    loopback = host in {"127.0.0.1", "::1", "localhost"}
    if security == "none" and not (loopback and allow_insecure_loopback):
        raise ValueError("SMTP TLS is required outside an explicit loopback test")
    username = str(raw.get("username") or "").strip()
    password = ""
    password_file = raw.get("password_file")
    if password_file:
        password_path = Path(str(password_file))
        if not password_path.is_absolute():
            raise ValueError("SMTP password_file must be absolute")
        if not password_path.is_file():
            raise FileNotFoundError("SMTP password file is missing")
        if os.geteuid() == 0:
            mode = stat.S_IMODE(password_path.stat().st_mode)
            if mode & 0o077:
                raise ValueError("SMTP password_file must be mode 0600 or stricter")
        password = password_path.read_text(encoding="utf-8").rstrip("\r\n")
    if username and not password:
        raise ValueError("SMTP username requires a password_file")
    return SMTPConfig(
        host=host,
        port=port,
        from_address=from_address,
        username=username,
        password=password,
        security=security,
        timeout_s=timeout_s,
        allow_insecure_loopback=allow_insecure_loopback,
    )


class SMTPTransport:
    def __init__(self, config: SMTPConfig) -> None:
        self.config = config

    def send(self, message: EmailMessage) -> None:
        config = self.config
        context = ssl.create_default_context()
        if config.security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                config.host, config.port, timeout=config.timeout_s, context=context
            )
        else:
            client = smtplib.SMTP(config.host, config.port, timeout=config.timeout_s)
        try:
            client.ehlo()
            if config.security == "starttls":
                client.starttls(context=context)
                client.ehlo()
            if config.username:
                client.login(config.username, config.password)
            client.send_message(message)
        finally:
            try:
                client.quit()
            except Exception:
                client.close()


def _refresh_delivery_health(state: dict[str, Any], settings: dict[str, Any], smtp: SMTPConfig | None) -> None:
    delivery = state.setdefault("delivery", {})
    delivery["configured"] = smtp is not None
    delivery["credentials_pending"] = smtp is None
    delivery["smtp_security"] = smtp.security if smtp else None
    delivery["sender_address"] = smtp.from_address if smtp else None
    delivery["recipient"] = settings.get("recipient")
    if smtp is None:
        delivery["ready"] = False
    delivery["pending_queue"] = sum(1 for item in state.get("outbox", []) if item.get("delivery_status") in {"pending", "retrying", "pending_credentials"})


def deliver_outbox(
    state: dict[str, Any],
    settings: dict[str, Any],
    smtp: SMTPConfig | None,
    *,
    transport: Any | None = None,
    now: float | None = None,
    max_events: int = 20,
) -> list[dict[str, Any]]:
    observed = time.time() if now is None else float(now)
    _refresh_delivery_health(state, settings, smtp)
    if smtp is None:
        for event in state.get("outbox", []):
            if event.get("delivery_status") in {"pending", "retrying"}:
                event["delivery_status"] = "pending_credentials"
                event["delivery_error"] = "credentials_pending"
                event["not_before"] = observed + 300
            for incident_snapshot in _event_incidents(event):
                fingerprint = str(incident_snapshot.get("fingerprint") or "")
                incident = state.get("incidents", {}).get(fingerprint)
                if incident is not None and incident.get("state") == "firing":
                    incident["delivery_status"] = "pending_credentials"
                    incident["delivery_error"] = "credentials_pending"
        _refresh_delivery_health(state, settings, smtp)
        return []
    sender = transport or SMTPTransport(smtp)
    outcomes: list[dict[str, Any]] = []
    for event in list(state.get("outbox", [])):
        if len(outcomes) >= max_events:
            break
        if event.get("delivery_status") not in {"pending", "retrying", "pending_credentials"}:
            continue
        if float(event.get("not_before") or 0) > observed:
            continue
        event["last_attempt_at"] = observed
        event["attempts"] = int(event.get("attempts") or 0) + 1
        try:
            message = render_email(event, settings, sender=smtp.from_address)
            sender.send(message)
        except Exception as error:
            event["delivery_error"] = type(error).__name__
            event["delivery_status"] = "failed" if event["attempts"] >= MAX_DELIVERY_ATTEMPTS else "retrying"
            delay = RETRY_BACKOFF_S[min(event["attempts"] - 1, len(RETRY_BACKOFF_S) - 1)]
            event["not_before"] = observed + delay
            state["delivery"]["last_attempt_at"] = _iso(observed)
            state["delivery"]["last_error"] = type(error).__name__
            state["delivery"]["ready"] = False
            outcome = {"id": event["id"], "kind": event["kind"], "status": event["delivery_status"], "attempts": event["attempts"], "error": type(error).__name__}
            outcomes.append(outcome)
            if event["delivery_status"] == "failed":
                for incident_snapshot in _event_incidents(event):
                    fingerprint = str(
                        incident_snapshot.get("fingerprint") or ""
                    )
                    incident = state.get("incidents", {}).get(fingerprint)
                    if incident is not None:
                        incident["last_attempt_at"] = observed
                        incident["delivery_status"] = "failed"
                        incident["delivery_error"] = type(error).__name__
                        if event.get("kind") in {"firing", "reminder"}:
                            # Do not start a fresh retry cycle on every
                            # monitor tick. The normal reminder cadence queues
                            # the next bounded delivery attempt.
                            incident["last_notified"] = observed
                            incident["next_reminder_at"] = observed + int(
                                settings.get("reminder_interval_s", 21_600)
                            )
                state["history"].append({**json.loads(json.dumps(event)), "delivered_at": _iso(observed), "final_status": "failed"})
                state["outbox"].remove(event)
            continue
        event["delivery_status"] = "delivered"
        event["delivery_error"] = None
        event["sent_at"] = observed
        state["delivery"]["last_attempt_at"] = _iso(observed)
        state["delivery"]["last_success_at"] = _iso(observed)
        state["delivery"]["last_error"] = None
        state["delivery"]["ready"] = True
        for incident_snapshot in _event_incidents(event):
            fingerprint = str(incident_snapshot.get("fingerprint") or "")
            incident = state.get("incidents", {}).get(fingerprint)
            if incident is not None:
                incident["last_notified"] = observed
                incident["last_attempt_at"] = observed
                incident["delivery_status"] = "delivered"
                incident["delivery_error"] = None
                if event.get("kind") in {"firing", "reminder"}:
                    incident["next_reminder_at"] = observed + int(settings.get("reminder_interval_s", 21_600))
        history_entry = {**json.loads(json.dumps(event)), "delivered_at": _iso(observed), "final_status": "delivered"}
        state["history"].append(history_entry)
        state["outbox"].remove(event)
        outcomes.append({"id": event["id"], "kind": event["kind"], "status": "delivered", "attempts": event["attempts"]})
    state["history"] = state.get("history", [])[-500:]
    _refresh_delivery_health(state, settings, smtp)
    # Count recent failed delivery records for operator display.
    cutoff = observed - 86_400
    state["delivery"]["failed_24h"] = sum(
        1 for item in state["history"]
        if item.get("final_status") == "failed" and float(item.get("last_attempt_at") or 0) >= cutoff
    )
    return outcomes


def make_test_request_event(settings: dict[str, Any], request_id: str, now: float | None = None) -> dict[str, Any]:
    observed = time.time() if now is None else float(now)
    reference_id = hashlib.sha256(request_id.encode("utf-8")).hexdigest()[:12].upper()
    incident = {
        "fingerprint": f"test:{request_id}",
        "reference": f"CNS-TEST-{reference_id}",
        "category": "platform.control_plane",
        "subject_id": "coresome-alerting-test",
        "subject_name": "Coresome email notification test",
        "condition": "test",
        "severity": "info",
        "summary": "This is a clearly labelled delivery test for Coresome operational email notifications.",
        "action": "No action is required. Confirm this message reached the configured recipient and that the administration Notification settings show SMTP ready.",
        "service": "Coresome external monitor",
        "host": "rig2",
        "gpu": None,
        "measured": {"delivery_test": True, "request_id": request_id},
        "first_seen": observed,
        "last_seen": observed,
    }
    return {
        "id": f"test-{request_id}",
        "kind": "test",
        "group_key": "test",
        "created_at": observed,
        "updated_at": observed,
        "not_before": observed,
        "incidents": [incident],
        "attempts": 0,
        "delivery_status": "pending",
        "delivery_error": None,
        "last_attempt_at": None,
        "sent_at": None,
        "grouped": False,
    }


def send_test_email(
    settings: dict[str, Any],
    smtp: SMTPConfig | None,
    request_id: str,
    *,
    transport: Any | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    observed = time.time() if now is None else float(now)
    if smtp is None:
        return {
            "id": request_id,
            "status": "pending_credentials",
            "message": "SMTP sender credentials are not configured; no email was sent.",
            "attempted_at": _iso(observed),
        }
    try:
        message = render_email(
            make_test_request_event(settings, request_id, observed),
            settings,
            sender=smtp.from_address,
        )
        (transport or SMTPTransport(smtp)).send(message)
        return {
            "id": request_id,
            "status": "delivered",
            "message": "One clearly labelled test message was accepted by the SMTP server.",
            "attempted_at": _iso(observed),
        }
    except Exception as error:
        return {
            "id": request_id,
            "status": "failed",
            "error": type(error).__name__,
            "message": "The test message could not be delivered.",
            "attempted_at": _iso(observed),
        }


def snapshot_summary(
    state: dict[str, Any],
    settings: dict[str, Any],
    *,
    smtp_configured: bool,
) -> dict[str, Any]:
    return {
        "recipient": settings.get("recipient"),
        "enabled": bool(settings.get("enabled")),
        "smtp_configured": smtp_configured,
        "delivery": state.get("delivery") or {},
        "active_incidents": [
            {
                key: incident.get(key)
                for key in (
                    "fingerprint", "reference", "category", "severity",
                    "subject_name", "host", "gpu", "summary", "first_seen",
                    "last_seen", "last_notified", "delivery_status", "suppressed",
                    "suppressed_reason",
                )
            }
            for incident in (state.get("incidents") or {}).values()
        ],
        "outbox": [
            {
                key: event.get(key)
                for key in (
                    "id", "kind", "created_at", "delivery_status",
                    "delivery_error", "attempts", "not_before", "sent_at",
                )
            }
            for event in (state.get("outbox") or [])[-100:]
        ],
        "history": (state.get("history") or [])[-100:],
    }
