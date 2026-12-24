#!/usr/bin/env python3
"""Apply the explicitly owner-approved Phase 9 commercial configuration.

Run as root on the Coresome VPS after the immutable release and migration are
installed. This script uses the same audited domain methods as the private
application, changes only the approved Romanian categories and collection
workflow, restarts only the isolated commercial service, and records explicit
manual-review state for e-Factura.
"""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
import pwd
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from commercial.billing import BillingError, BillingPlatform
from commercial.config import load_config
from commercial.invoicing import InvoiceProcessor
from coresome.database import Database


CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
BACKUP_ROOT = Path("/var/backups/coresome-commercial")
SERVICE = "coresome-commercial.service"
SERVICE_GROUP = "coresome-commercial"
OWNER_RECORD = Path(
    "/opt/coresome-commercial/current/docs/"
    "PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-24.md"
)
ACTOR = "phase9-owner-approved-release"


def run(args: list[str], *, timeout: int = 60) -> str:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(args[:3])}")
    return completed.stdout.strip()


def verify_owner_record(expected_sha256: str) -> str:
    raw = OWNER_RECORD.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256.lower():
        raise RuntimeError("owner activation record checksum does not match")
    text = raw.decode("utf-8")
    required = (
        "ZECE LA GRILE S.R.L.",
        "53193948",
        "not registered for standard Romanian VAT",
        "Romanian individual purchases",
        "Romanian business purchases",
        "No EU individual, EU business, non-EU individual, or non-EU business policy is approved",
    )
    missing = [item for item in required if item not in text]
    if missing:
        raise RuntimeError("owner activation record is missing required confirmation text")
    return digest


def validate_commercial_invariants(config: dict[str, Any]) -> None:
    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    if not (payments.get("enabled") and payments.get("checkout_enabled")):
        raise RuntimeError("approved production checkout is not enabled")
    if not payments.get("checkout_restrict_to_allowlist"):
        raise RuntimeError("checkout allowlist must remain enforced")
    if not payments.get("checkout_allowed_user_ids"):
        raise RuntimeError("checkout allowlist is empty")
    if payments.get("webhook_url") != "https://coresome.eu/api/v1/payments/revolut/webhook":
        raise RuntimeError("Revolut production webhook URL changed")
    if not (
        invoicing.get("enabled")
        and invoicing.get("fiscal_gate_approved")
        and invoicing.get("series") == "CORE"
        and str(invoicing.get("company_tax_id")) == "53193948"
    ):
        raise RuntimeError("approved CORE invoicing configuration is incomplete")
    if str((config.get("legal_company") or {}).get("legal_name")) != "ZECE LA GRILE S.R.L.":
        raise RuntimeError("operating legal entity is not ZECE LA GRILE S.R.L.")


def activate_romanian_policies(
    database: Database,
    config: dict[str, Any],
    owner_record_digest: str,
) -> dict[str, Any]:
    billing = BillingPlatform(database, config)
    evidence = (
        "docs/PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-24.md#sha256:"
        + owner_record_digest
    )
    common = {
        "tax_rate_percent": "0.00",
        "tax_inclusive": False,
        "reverse_charge": False,
        "invoice_note": "Supplier is not registered for standard Romanian VAT; no VAT charged.",
        "reporting_note": (
            "Romanian domestic sale outside the supplier's standard VAT registration. "
            "Monitor the Romanian small-business threshold and confirm any periodic reporting with the accountant."
        ),
        "smartbill_tax_name": "",
        "evidence_ref": evidence,
        "revolut_currency_ready": True,
        "smartbill_currency_ready": True,
        "confirm_activation": True,
    }
    results = []
    for customer_type, vat_registered, treatment in (
        ("INDIVIDUAL", "NO", "RO_SMALL_BUSINESS_NON_VAT_INDIVIDUAL"),
        ("BUSINESS", "NO", "RO_SMALL_BUSINESS_NON_VAT_BUSINESS"),
        ("BUSINESS", "YES", "RO_SMALL_BUSINESS_NON_VAT_BUSINESS"),
    ):
        result = billing.activate_checkout_tax_policy(
            {
                **common,
                "country_code": "RO",
                "customer_type": customer_type,
                "vat_registered": vat_registered,
                "treatment": treatment,
            },
            actor=ACTOR,
        )
        results.append(
            {
                "id": result["id"],
                "country_code": "RO",
                "customer_type": customer_type,
                "vat_registered": vat_registered,
                "created": bool(result.get("created")),
            }
        )

    # Retire the temporary owner-test wording only after the three general
    # domestic policies exist. Historical orders keep their immutable policy.
    connection = database.connect()
    try:
        with database.transaction(connection):
            changed = connection.execute(
                """
                UPDATE tax_policies
                SET status = 'RETIRED', updated_at = ?
                WHERE id = 'ro-individual-owner-test-2026-12-23'
                  AND status = 'APPROVED'
                """,
                (time.time(),),
            )
            if changed.rowcount:
                connection.execute(
                    """
                    INSERT INTO audit_events(
                        actor_user_id, actor_role, action, target_type,
                        target_id, outcome, detail_json, created_at
                    ) VALUES (?, 'system', 'tax_policy_owner_test_retired',
                              'tax_policy', 'ro-individual-owner-test-2026-12-23',
                              'success', ?, ?)
                    """,
                    (
                        ACTOR,
                        json.dumps(
                            {"replacement_policies": results, "evidence_ref": evidence},
                            sort_keys=True,
                        ),
                        time.time(),
                    ),
                )
    finally:
        connection.close()

    contexts = billing.payment_options()["checkout_contexts"]
    expected = {
        ("RO", "INDIVIDUAL", "NO"),
        ("RO", "BUSINESS", "NO"),
        ("RO", "BUSINESS", "YES"),
    }
    observed = {
        (
            str(item["country_code"]),
            str(item["account_type"]),
            str(item["vat_registered"]),
        )
        for item in contexts
    }
    if observed != expected:
        raise RuntimeError(
            f"checkout contexts differ from approved Romanian categories: {sorted(observed)}"
        )
    return {"policies": results, "checkout_contexts": contexts}


def enable_collection(config: dict[str, Any]) -> dict[str, Any]:
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    invoicing = raw.setdefault("invoicing", {})
    existing = bool(invoicing.get("record_collection"))
    invoicing["record_collection"] = True
    invoicing["collection_retry_seconds"] = 300

    timestamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    backup = BACKUP_ROOT / f"config-before-phase9-{timestamp}.json"
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    os.chmod(backup, 0o600)

    candidate = CONFIG_PATH.with_name(f".config.phase9.{os.getpid()}.json")
    try:
        candidate.write_text(json.dumps(raw, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(candidate, 0o600)
        load_config(candidate)
        group = grp.getgrnam(SERVICE_GROUP)
        pwd.getpwnam(SERVICE_GROUP)
        os.chown(candidate, 0, group.gr_gid)
        os.chmod(candidate, 0o640)
        os.replace(candidate, CONFIG_PATH)
    finally:
        candidate.unlink(missing_ok=True)

    result = {
        "record_collection_enabled": True,
        "was_enabled": existing,
        "backup_file": str(backup),
    }
    if not existing:
        run(["systemctl", "restart", SERVICE], timeout=60)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.3:29480/healthz", timeout=2
                ) as response:
                    if response.status == 200:
                        result["service_restarted"] = True
                        return result
            except Exception:
                time.sleep(0.5)
        raise RuntimeError("commercial service health check failed after collection activation")
    result["service_restarted"] = False
    return result


def reconcile_core_0001(config: dict[str, Any]) -> dict[str, Any]:
    database = Database(config["database"], config["migrations_dir"])
    try:
        processor = InvoiceProcessor(database, config)
        processed = processor.process_due(limit=50)
        connection = database.connect()
        try:
            invoice = connection.execute(
                "SELECT id FROM invoice_records WHERE external_number = 'CORE-0001'"
            ).fetchone()
            if invoice is None:
                raise RuntimeError("CORE-0001 is missing from the invoice ledger")
            collection = connection.execute(
                "SELECT * FROM invoice_collections WHERE invoice_id = ?",
                (invoice["id"],),
            ).fetchone()
        finally:
            connection.close()
        if collection is None:
            raise RuntimeError("CORE-0001 collection record was not created")
        provider = processor._configured_client().invoice_payment_status("CORE-0001")
        result = {
            "processor": processed,
            "collection_status": str(collection["status"]),
            "provider_reference": collection["provider_reference"],
            "collection_currency": str(collection["currency"]),
            "collection_amount_minor": int(collection["amount_minor"]),
            "provider_paid": bool(provider["paid"]),
            "provider_paid_minor": int(provider["paid_minor"]),
            "provider_unpaid_minor": int(provider["unpaid_minor"]),
        }
        if result["collection_status"] != "RECORDED" or not result["provider_paid"]:
            raise RuntimeError(
                f"CORE-0001 collection requires reconciliation: {result['collection_status']}"
            )
        if result["provider_paid_minor"] != result["collection_amount_minor"]:
            raise RuntimeError("CORE-0001 provider paid amount does not match the invoice")
        return result
    finally:
        database.close()


def record_efactura_review(config: dict[str, Any], owner_record_digest: str) -> dict[str, Any]:
    database = Database(config["database"], config["migrations_dir"])
    try:
        billing = BillingPlatform(database, config)
        connection = database.connect()
        try:
            row = connection.execute(
                "SELECT id FROM invoice_records WHERE external_number = 'CORE-0001'"
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise RuntimeError("CORE-0001 is missing from the invoice ledger")
        result = billing.update_invoice_efactura_status(
            str(row["id"]),
            {
                "status": "REVIEW_REQUIRED",
                "note": (
                    "SmartBill V1 OpenAPI exposes no e-Factura submission endpoint. "
                    "No SmartBill/SPV submission or acceptance evidence has been recorded; "
                    "the owner/accountant must verify applicability and submit manually if required."
                ),
                "evidence_ref": (
                    "docs/PHASE_9_COMMERCIAL_ACTIVATION_REPORT.md#"
                    + owner_record_digest[:16]
                ),
                "confirm": True,
            },
            actor=ACTOR,
        )
        return {
            "status": result["efactura_status"],
            "evidence_ref": result["efactura_evidence_ref"],
            "submission_claimed": False,
        }
    finally:
        database.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--expected-owner-record-sha256", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    owner_digest = verify_owner_record(args.expected_owner_record_sha256)
    os.environ.setdefault(
        "CORESOME_DATABASE_URL_FILE",
        "/etc/coresome-commercial/postgres.dsn",
    )
    config = load_config(CONFIG_PATH)
    validate_commercial_invariants(config)
    database = Database(config["database"], config["migrations_dir"])
    database.migrate()
    try:
        categories = activate_romanian_policies(database, config, owner_digest)
    finally:
        database.close()

    collection_config = enable_collection(config)
    config = load_config(CONFIG_PATH)
    collection = reconcile_core_0001(config)
    efactura = record_efactura_review(config, owner_digest)
    result = {
        "activated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "actor": ACTOR,
        "owner_record_sha256": owner_digest,
        "categories": categories,
        "unapproved_international_contexts": [],
        "checkout_allowlist_preserved": True,
        "collection_configuration": collection_config,
        "core_0001_collection": collection,
        "core_0001_efactura": efactura,
    }
    evidence = BACKUP_ROOT / "phase9-commercial-activation.json"
    evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(evidence, 0o600)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
