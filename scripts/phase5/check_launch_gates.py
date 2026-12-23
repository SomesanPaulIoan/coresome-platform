#!/usr/bin/env python3
"""Fail closed when production commercial flags exceed recorded launch gates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
ALLOWED_STATUSES = {
    "IMPLEMENTED",
    "AUTOMATED_TESTS_PASSED",
    "LIVE_VERIFIED",
    "DEPLOYED",
    "BLOCKED_OWNER_ACTION_REQUIRED",
    "BLOCKED_EXTERNAL_REVIEW_REQUIRED",
    "UNSUPPORTED_DOCUMENTED_LIMITATION",
}
REQUIRED_GATES = {
    "revolut_legal_entity_verified",
    "dedicated_payment_credentials",
    "webhook_signature_verification",
    "production_webhook_registered",
    "controlled_real_payment_completed",
    "fiscal_policy_approved",
    "smartbill_core_invoicing_verified",
    "owner_mfa_enrolled",
    "gpu_sanitization_status",
    "customer_image_security",
    "independent_security_review",
    "owner_residual_docker_nvidia_risk_acceptance",
    "real_wallet_cutover",
    "invitation_promotions_controls",
    "webhook_event_subscriptions_revalidated",
    "payment_lifecycle_automated_tests",
    "production_backup_verified",
    "controlled_20_gpu_concurrency",
    "legal_documents_approved",
    "public_registration_approved",
    "email_credential_rotation",
    "fleet_hardware_warning_disposition",
    "simulated_funding_removed",
    "owner_restricted_payment_activation",
}


def evaluate(
    checklist: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    gates_raw = checklist.get("gates")
    if not isinstance(gates_raw, list):
        raise ValueError("launch checklist gates must be a list")
    gates: dict[str, dict[str, Any]] = {}
    for item in gates_raw:
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError("launch gate entry is invalid")
        gate_id = str(item["id"])
        if gate_id in gates:
            raise ValueError(f"duplicate launch gate: {gate_id}")
        status = str(item.get("status") or "")
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"invalid launch gate status: {gate_id}")
        if not isinstance(item.get("satisfied"), bool):
            raise ValueError(f"launch gate satisfied must be boolean: {gate_id}")
        gates[gate_id] = item
    missing = sorted(REQUIRED_GATES - set(gates))
    if missing:
        raise ValueError("missing required launch gates: " + ", ".join(missing))

    violations: list[str] = []

    def require(gate_id: str, condition: bool, reason: str) -> None:
        if condition and not gates[gate_id]["satisfied"]:
            violations.append(f"{gate_id}: {reason}")

    payments = config.get("payments") or {}
    invoicing = config.get("invoicing") or {}
    payments_enabled = bool(payments.get("enabled"))
    checkout_enabled = bool(payments.get("checkout_enabled"))
    invoicing_enabled = bool(invoicing.get("enabled"))
    if "funding_mode" in config and str(config.get("funding_mode")).lower() != "real":
        violations.append("funding_mode: simulated funding has been removed")
    real_funding = True

    require(
        "revolut_legal_entity_verified",
        payments_enabled or checkout_enabled or real_funding,
        "payment funding requires verified ZECE LA GRILE S.R.L. merchant ownership",
    )
    require(
        "dedicated_payment_credentials",
        payments_enabled or checkout_enabled or real_funding,
        "payment funding requires dedicated installed Revolut credentials",
    )
    require(
        "real_wallet_cutover",
        real_funding,
        "real wallet funding requires the audited production cutover evidence",
    )
    require(
        "invitation_promotions_controls",
        real_funding,
        "real funding requires the deployed non-convertible promotional controls",
    )
    require(
        "simulated_funding_removed",
        real_funding,
        "production funding requires permanent simulated-funding removal",
    )
    require(
        "production_backup_verified",
        real_funding or payments_enabled or checkout_enabled or invoicing_enabled,
        "financial activation requires a fresh verified encrypted backup",
    )
    require(
        "webhook_signature_verification",
        payments_enabled or checkout_enabled,
        "hosted checkout requires qualified webhook verification",
    )
    require(
        "webhook_event_subscriptions_revalidated",
        payments_enabled or checkout_enabled,
        "hosted checkout requires live event-subscription revalidation",
    )
    require(
        "payment_lifecycle_automated_tests",
        payments_enabled or checkout_enabled,
        "hosted checkout requires passing payment lifecycle tests",
    )
    require(
        "production_webhook_registered",
        payments_enabled or checkout_enabled,
        "payment activation requires the dedicated production webhook and signing secret",
    )
    require(
        "controlled_real_payment_completed",
        checkout_enabled,
        "checkout activation requires the controlled reconciled real payment",
    )
    require(
        "owner_restricted_payment_activation",
        checkout_enabled,
        "controlled checkout requires the verified owner-only activation record",
    )
    require(
        "fiscal_policy_approved",
        checkout_enabled or invoicing_enabled,
        "checkout and invoicing require approved customer/category fiscal policy",
    )
    require(
        "legal_documents_approved",
        checkout_enabled or invoicing_enabled,
        "checkout and invoicing require approved customer-facing legal documents",
    )
    require(
        "smartbill_core_invoicing_verified",
        invoicing_enabled,
        "live invoicing requires approved SmartBill CORE qualification",
    )
    if str(config.get("registration_mode") or "invite") != "invite":
        for gate_id in (
            "owner_mfa_enrolled",
            "independent_security_review",
            "owner_residual_docker_nvidia_risk_acceptance",
            "customer_image_security",
            "public_registration_approved",
            "controlled_20_gpu_concurrency",
            "legal_documents_approved",
            "email_credential_rotation",
            "fleet_hardware_warning_disposition",
        ):
            require(gate_id, True, "public or open onboarding requires completed launch gates")

    return {
        "ok": not violations,
        "violations": violations,
        "flags": {
            "payments_enabled": payments_enabled,
            "checkout_enabled": checkout_enabled,
            "invoicing_enabled": invoicing_enabled,
            "funding_mode": "real",
            "registration_mode": str(config.get("registration_mode") or "invite"),
        },
        "unsatisfied_gates": [
            gate_id for gate_id, item in sorted(gates.items()) if not item["satisfied"]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify commercial flags against the machine-readable launch checklist."
    )
    parser.add_argument(
        "--checklist",
        type=Path,
        default=ROOT / "docs" / "COMMERCIAL_LAUNCH_GATES.json",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("/etc/coresome-commercial/config.json"),
    )
    parser.add_argument("--allow-pending", action="store_true")
    args = parser.parse_args()
    result = evaluate(
        json.loads(args.checklist.read_text(encoding="utf-8")),
        json.loads(args.config.read_text(encoding="utf-8")),
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["ok"] and not args.allow_pending:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
