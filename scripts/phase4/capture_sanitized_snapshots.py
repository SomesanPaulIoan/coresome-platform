#!/usr/bin/env python3
"""Create consistent, sanitized local snapshots for PostgreSQL rehearsal.

Raw VPS database bytes are received and sanitized in memory. Only sanitized
SQLite snapshots are written to the requested output directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any


DATABASES = ("control", "commercial", "gateway")
REMOTE_READER = r"""
import json
import sqlite3
import sys

configs = {
    "control": "/etc/coresome/config.json",
    "commercial": "/etc/coresome-commercial/config.json",
    "gateway": "/etc/coresome-gateway/config.json",
}
path = json.load(open(configs[sys.argv[1]], encoding="utf-8"))["database"]
source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
snapshot = sqlite3.connect(":memory:")
source.backup(snapshot)
source.close()
sys.stdout.buffer.write(snapshot.serialize())
"""


def digest(value: object) -> str:
    return hashlib.sha256(
        ("coresome-phase4-rehearsal-v1:" + str(value)).encode("utf-8")
    ).hexdigest()


def sanitized_value(rule: str, value: object) -> Any:
    if value is None:
        return None
    if value == "":
        return ""
    token = digest(value)
    if rule == "hash":
        return token
    if rule == "password":
        return "sanitized-password-hash"
    if rule == "email":
        return f"anon-{token[:16]}@example.invalid"
    if rule == "name":
        return f"Anonymized {token[:8]}"
    if rule == "hostname":
        return f"host-{token[:12]}.invalid"
    if rule == "route":
        return f"cs-anon-{token[:16]}"
    if rule == "public-key":
        return f"ssh-ed25519 coresome-sanitized-{token[:32]}"
    if rule == "json-empty":
        return "{}"
    if rule == "null":
        return None
    if rule == "text":
        return f"sanitized-{token[:16]}"
    raise ValueError(f"unknown sanitization rule: {rule}")


COMMON_RULES = {
    "token_hash": "hash",
    "code_hash": "hash",
    "csrf_hash": "hash",
    "csrf_token": "hash",
    "session_hash": "hash",
    "ip_hash": "hash",
    "key_fingerprint": "hash",
    "key_base64": "hash",
    "public_key": "public-key",
    "cert_fingerprint": "hash",
    "previous_cert_fingerprint": "hash",
    "nonce": "hash",
    "idempotency_key": "hash",
    "merchant_reference": "hash",
    "provider_order_id": "hash",
    "provider_refund_id": "hash",
    "provider_dispute_id": "hash",
    "event_fingerprint": "hash",
}

TABLE_RULES: dict[tuple[str, str], str] = {
    ("hosts", "name"): "name",
    ("hosts", "hostname"): "hostname",
    ("hosts", "network_json"): "json-empty",
    ("hosts", "metadata_json"): "json-empty",
    ("enrollment_tokens", "token_hash"): "hash",
    ("commands", "idempotency_key"): "hash",
    ("commands", "payload_json"): "json-empty",
    ("commands", "result_json"): "json-empty",
    ("commands", "error"): "text",
    ("allocations", "idempotency_key"): "hash",
    ("allocations", "error"): "text",
    ("instances", "name"): "name",
    ("instances", "ssh_public_key"): "public-key",
    ("instances", "env_json"): "json-empty",
    ("instances", "ssh_host"): "hostname",
    ("instances", "ssh_host_key_fingerprint"): "hash",
    ("instances", "access_path_id"): "hash",
    ("instances", "error"): "text",
    ("workspace_access_sessions", "public_key"): "public-key",
    ("workspace_access_sessions", "key_fingerprint"): "hash",
    ("workspace_access_sessions", "endpoint_json"): "json-empty",
    ("workspace_access_sessions", "error"): "text",
    ("system_events", "message"): "text",
    ("system_events", "detail_json"): "json-empty",
    ("users", "email"): "email",
    ("users", "display_name"): "name",
    ("users", "password_hash"): "password",
    ("users", "mfa_secret"): "null",
    ("users", "mfa_pending_secret"): "null",
    ("users", "suspension_reason"): "text",
    ("mfa_recovery_codes", "code_hash"): "hash",
    ("invitations", "email"): "email",
    ("invitations", "code_hash"): "hash",
    ("ssh_keys", "name"): "name",
    ("ssh_keys", "public_key"): "public-key",
    ("ssh_keys", "fingerprint"): "hash",
    ("ssh_keys", "revoke_reason"): "text",
    ("deployments", "name"): "name",
    ("deployments", "infra_idempotency_key"): "hash",
    ("deployments", "workspace_path_id"): "hash",
    ("deployments", "public_ssh_route"): "route",
    ("deployment_events", "message"): "text",
    ("deployment_events", "detail_json"): "json-empty",
    ("billing_entries", "description"): "text",
    ("billing_entries", "metadata_json"): "json-empty",
    ("audit_events", "user_agent"): "text",
    ("audit_events", "detail_json"): "json-empty",
    ("restart_jobs", "error"): "text",
    ("support_tickets", "subject"): "text",
    ("support_tickets", "description"): "text",
    ("support_messages", "body"): "text",
    ("auth_rate_limits", "key"): "hash",
    ("support_rate_limits", "key"): "hash",
    ("workspace_sessions", "revoke_reason"): "text",
    ("access_grants", "authorization_id"): "hash",
    ("access_grants", "code_hash"): "hash",
    ("access_grants", "session_hash"): "hash",
    ("access_grants", "workspace_path_id"): "hash",
    ("browser_sessions", "token_hash"): "hash",
    ("browser_sessions", "authorization_id"): "hash",
    ("browser_sessions", "session_hash"): "hash",
    ("browser_sessions", "workspace_path_id"): "hash",
    ("browser_sessions", "csrf_token"): "hash",
    ("gateway_audit", "detail_json"): "json-empty",
    ("public_ssh_grants", "route_username"): "route",
    ("public_ssh_grants", "token_hash"): "hash",
    ("public_ssh_grants", "key_base64"): "hash",
    ("public_ssh_grants", "key_fingerprint"): "hash",
    ("public_ssh_leases", "route_username"): "route",
    ("public_ssh_leases", "key_fingerprint"): "hash",
    ("public_ssh_rate_limits", "route_username"): "route",
    ("gpus", "sanitization_evidence"): "text",
    ("gpu_sanitization_evidence", "operator_id"): "name",
    ("gpu_sanitization_evidence", "approved_by"): "name",
    ("gpu_sanitization_evidence", "evidence_json"): "json-empty",
    ("billing_profiles", "full_name"): "name",
    ("billing_profiles", "legal_company_name"): "name",
    ("billing_profiles", "billing_email"): "email",
    ("billing_profiles", "region"): "text",
    ("billing_profiles", "city"): "text",
    ("billing_profiles", "postal_code"): "text",
    ("billing_profiles", "address_line1"): "text",
    ("billing_profiles", "address_line2"): "text",
    ("billing_profiles", "tax_id"): "hash",
    ("billing_profiles", "vat_id"): "hash",
    ("billing_profiles", "trade_registry_number"): "hash",
    ("payment_orders", "merchant_reference"): "hash",
    ("payment_orders", "billing_snapshot_json"): "json-empty",
    ("payment_orders", "provider_order_id"): "hash",
    ("payment_orders", "provider_checkout_url"): "text",
    ("payment_orders", "failure_reason"): "text",
    ("payment_order_events", "actor"): "name",
    ("payment_order_events", "provider_order_id"): "hash",
    ("payment_order_events", "detail_json"): "json-empty",
    ("payment_webhook_events", "event_fingerprint"): "hash",
    ("payment_webhook_events", "provider_order_id"): "hash",
    ("payment_webhook_events", "merchant_reference"): "hash",
    ("payment_webhook_events", "failure_reason"): "text",
    ("real_credit_ledger", "idempotency_key"): "hash",
    ("real_credit_ledger", "reference_id"): "hash",
    ("real_credit_ledger", "description"): "text",
    ("real_credit_ledger", "metadata_json"): "json-empty",
    ("real_credit_ledger", "created_by"): "name",
    ("invoice_records", "customer_snapshot_json"): "json-empty",
    ("invoice_records", "lines_json"): "json-empty",
    ("invoice_records", "external_id"): "hash",
    ("invoice_records", "external_number"): "hash",
    ("invoice_records", "external_pdf_url"): "text",
    ("invoice_records", "last_error"): "text",
    ("invoice_events", "actor"): "name",
    ("invoice_events", "detail_json"): "json-empty",
    ("payment_refunds", "provider_refund_id"): "hash",
    ("payment_refunds", "idempotency_key"): "hash",
    ("payment_refunds", "reason"): "text",
    ("payment_disputes", "provider_dispute_id"): "hash",
    ("payment_disputes", "reason"): "text",
    ("billing_notification_events", "payload_json"): "json-empty",
}


def sanitize_database(raw: bytes) -> tuple[bytes, dict[str, int]]:
    if not raw.startswith(b"SQLite format 3\x00"):
        raise RuntimeError("downloaded database is not a SQLite snapshot")
    # The live services use WAL. A consistent backup serialized from an
    # in-memory connection still carries WAL version bytes (2), which would
    # make SQLite look for a nonexistent :memory:-wal sidecar. The snapshot is
    # already complete, so mark the in-memory copy as a rollback-journal file.
    if len(raw) >= 20 and raw[18:20] == b"\x02\x02":
        mutable = bytearray(raw)
        mutable[18:20] = b"\x01\x01"
        raw = bytes(mutable)
    connection = sqlite3.connect(":memory:")
    connection.deserialize(raw)
    connection.execute("PRAGMA foreign_keys = OFF")
    before_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
    if before_errors:
        connection.close()
        raise RuntimeError(
            f"source snapshot has {len(before_errors)} foreign-key errors"
        )
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    counts: dict[str, int] = {}
    with connection:
        for table in sorted(tables):
            columns = {
                row[1]
                for row in connection.execute(
                    'PRAGMA table_info("' + table.replace('"', '""') + '")'
                ).fetchall()
            }
            counts[table] = int(
                connection.execute(
                    'SELECT count(*) FROM "' + table.replace('"', '""') + '"'
                ).fetchone()[0]
            )
            for column in sorted(columns):
                rule = TABLE_RULES.get((table, column)) or COMMON_RULES.get(
                    column
                )
                if not rule:
                    continue
                quoted_table = table.replace('"', '""')
                quoted_column = column.replace('"', '""')
                rows = connection.execute(
                    f'SELECT rowid, "{quoted_column}" FROM "{quoted_table}"'
                ).fetchall()
                for rowid, value in rows:
                    if value is None:
                        continue
                    connection.execute(
                        f'UPDATE "{quoted_table}" SET "{quoted_column}" = ? '
                        "WHERE rowid = ?",
                        (sanitized_value(rule, value), rowid),
                    )
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        connection.close()
        raise RuntimeError("sanitized snapshot failed integrity_check")
    output = connection.serialize()
    connection.close()
    return output, counts


def fetch_database(
    label: str,
    *,
    ssh_target: str,
    identity: Path,
    known_hosts: Path,
) -> bytes:
    command = [
        "ssh",
        "-i",
        str(identity),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"UserKnownHostsFile={known_hosts}",
        ssh_target,
        f"python3 - {label}",
    ]
    completed = subprocess.run(
        command,
        input=REMOTE_READER.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"could not read {label} database over SSH: "
            + completed.stderr.decode("utf-8", errors="replace")[-300:]
        )
    return completed.stdout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--ssh-target", default="root@100.119.169.43")
    parser.add_argument(
        "--identity",
        default=str(Path.home() / ".ssh" / "pcg-hostinger-edge-ed25519"),
        type=Path,
    )
    parser.add_argument(
        "--known-hosts",
        default=str(Path.home() / ".ssh" / "known_hosts"),
        type=Path,
    )
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit("output directory already exists; choose a new path")
    if not args.identity.is_file() or not args.known_hosts.is_file():
        raise SystemExit("SSH identity or known_hosts file is missing")
    args.output_dir.mkdir(parents=True, mode=0o700)
    summary: dict[str, Any] = {"databases": {}}
    for label in DATABASES:
        raw = fetch_database(
            label,
            ssh_target=args.ssh_target,
            identity=args.identity,
            known_hosts=args.known_hosts,
        )
        sanitized, counts = sanitize_database(raw)
        destination = args.output_dir / f"{label}.db"
        descriptor = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
            0o600,
        )
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(sanitized)
            stream.flush()
            os.fsync(stream.fileno())
        summary["databases"][label] = {
            "tables": len(counts),
            "rows": sum(counts.values()),
            "size_bytes": len(sanitized),
        }
        del raw, sanitized
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
