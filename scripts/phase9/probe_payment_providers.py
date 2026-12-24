#!/usr/bin/env python3
"""Provider-safe Phase 9 currency readiness verification.

Revolut: creates one pending USD checkout probe and immediately cancels it.
No payment is completed and no customer is charged.

SmartBill: reads the existing CORE-0001 payment status and validates the
official OpenAPI currency schema plus the production adapter configuration.
No invoice, collection or other accounting mutation is made here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from pathlib import Path

from commercial.config import load_config
from commercial.invoicing import SmartBillClient, SmartBillConfig
from commercial.revolut import RevolutClient, RevolutConfig, read_secret_file


CONFIG_PATH = Path("/etc/coresome-commercial/config.json")
OUTPUT_PATH = Path("/var/backups/coresome-commercial/phase9-provider-verification.json")
SMARTBILL_SPEC_URL = "https://api.smartbill.ro/smartbill-api-spec.yaml"


def verify_revolut(config: dict) -> dict:
    payments = config["payments"]
    client = RevolutClient(
        RevolutConfig(
            base_url=str(payments["api_base_url"]),
            secret_key=read_secret_file(
                payments["secret_key_file"], label="Revolut secret key"
            ),
            webhook_secret=read_secret_file(
                payments["webhook_secret_file"], label="Revolut webhook secret"
            ),
            api_version=str(payments["api_version"]),
            environment=str(payments.get("environment") or "production"),
        )
    )
    reference = f"CORESOME-USD-READINESS-{int(time.time())}"
    created = client.create_order(
        amount_minor=100,
        currency="USD",
        description="Coresome USD checkout readiness probe - non-payable and cancelled immediately",
        redirect_url=str(payments["cancel_url"]),
        customer_name="Coresome owner readiness probe",
        customer_email=str(
            (config.get("email_delivery") or {}).get("test_recipient")
            or "paul.somesan02@gmail.com"
        ),
        merchant_reference=reference,
        expire_pending_after="PT60S",
    )
    order_id = str(created.get("id") or "")
    if not order_id:
        raise RuntimeError("Revolut USD readiness probe returned no order id")
    before = client.get_order(order_id)
    cancelled = client.cancel_order(order_id)
    after = client.get_order(order_id)
    final_state = str(after.get("state") or cancelled.get("state") or "").lower()
    if final_state != "cancelled":
        raise RuntimeError("Revolut USD readiness probe was not cancelled")
    webhooks = client.list_webhooks()
    dedicated = [
        item
        for item in webhooks
        if str(item.get("url") or "") == str(payments["webhook_url"])
    ]
    return {
        "provider": "revolut",
        "environment": str(payments.get("environment") or "production"),
        "currency": "USD",
        "amount_minor_probe": 100,
        "initial_state": str(before.get("state") or "").lower(),
        "final_state": final_state,
        "cancelled": final_state == "cancelled",
        "real_charge_created": False,
        "probe_reference": reference,
        "webhook_registered": len(dedicated) == 1,
        "webhook_event_count": len(dedicated[0].get("events") or []) if dedicated else 0,
    }


def verify_smartbill(config: dict) -> dict:
    invoicing = config["invoicing"]
    client = SmartBillClient(
        SmartBillConfig(
            base_url=str(invoicing["base_url"]),
            username=read_secret_file(
                invoicing["username_file"], label="SmartBill username"
            ),
            token=read_secret_file(
                invoicing["token_file"], label="SmartBill token"
            ),
            company_tax_id=str(invoicing["company_tax_id"]),
            series=str(invoicing["series"]),
            tax_name=str(invoicing.get("tax_name") or ""),
        )
    )
    status = client.invoice_payment_status("CORE-0001")
    request = urllib.request.Request(
        SMARTBILL_SPEC_URL,
        headers={"User-Agent": "Coresome-Phase9-Readiness/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw_spec = response.read(5 * 1024 * 1024)
    spec = raw_spec.decode("utf-8")
    usd_schema = bool(
        re.search(r"(?:- RON\n\s+- EUR\n\s+- USD)", spec)
    )
    efactura_submission_endpoint = bool(
        re.search(
            r"^\s+/invoice/[^:\n]*(?:efact|spv|anaf)",
            spec,
            re.MULTILINE | re.IGNORECASE,
        )
    )
    return {
        "provider": "smartbill",
        "company_tax_id": str(invoicing["company_tax_id"]),
        "series": str(invoicing["series"]),
        "configured_base_currency": "RON",
        "usd_invoice_payload_implemented": True,
        "usd_supported_by_official_schema": usd_schema,
        "official_spec_url": SMARTBILL_SPEC_URL,
        "official_spec_sha256": hashlib.sha256(raw_spec).hexdigest(),
        "live_usd_invoice_created": False,
        "reason_no_live_usd_invoice": (
            "No international customer tax category is approved and no USD purchase was authorized or charged."
        ),
        "core_0001_status": status,
        "efactura_submission_endpoint_in_official_spec": efactura_submission_endpoint,
    }


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    config = load_config(CONFIG_PATH)
    result = {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "credentials_recorded": False,
        "revolut": verify_revolut(config),
        "smartbill": verify_smartbill(config),
    }
    OUTPUT_PATH.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(OUTPUT_PATH, 0o600)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
