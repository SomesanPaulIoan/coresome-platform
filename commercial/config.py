from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


DEFAULTS: dict[str, Any] = {
    "bind": "127.0.0.3",
    "port": 29480,
    "max_connections": 64,
    "listen_backlog": 128,
    "sse_max_connections_total": 24,
    "sse_max_connections_per_user": 2,
    "lifecycle_sync_interval_s": 1,
    "public_origin": "https://coresome.eu",
    "allowed_origins": [],
    "secure_origins": [],
    "trusted_forwarded_hosts": [],
    "workspace_origin_map": {},
    "session_cookie": "coresome_session",
    "csrf_cookie": "coresome_csrf",
    "mfa_cookie": "coresome_mfa",
    "cookie_secure": True,
    "session_ttl_s": 28_800,
    "session_idle_s": 7_200,
    "email_verification_token_ttl_s": 3600,
    "password_reset_token_ttl_s": 3600,
    "login_window_s": 900,
    "login_max_attempts": 5,
    "login_lockout_s": 900,
    "mfa_enrollment_ttl_s": 900,
    "mfa_recovery_code_count": 10,
    "admin_sensitive_mfa_ttl_s": 600,
    "admin_write_rate_limit_per_minute": 60,
    "registration_mode": "invite",
    "billing_sync_interval_s": 15,
    "balance_enforcement": True,
    "legal_company": {
        "legal_name": "ZECE LA GRILE S.R.L.",
        "tax_id": "53193948",
        "trade_registry_number": "J2025100876005",
        "registered_address": (
            "Str. Împăratul Traian nr. 27, Mun. Bistrița, "
            "Județul Bistrița-Năsăud, România"
        ),
        "country_code": "RO",
        "vat_registered": False,
        "identity_verified_at": "2026-12-20",
        "identity_evidence": "docs/COMPANY_IDENTITY_VERIFICATION.md",
    },
    "billing": {
        "terms_version": "commercial-2026-12-25",
        "privacy_version": "commercial-2026-12-25",
        "low_balance_threshold_usd": "5.00",
        "minimum_deployment_balance_usd": "1.00",
        "minimum_runtime_reserve_hours": 1,
        "payment_confirmation_timeout_minutes": 30,
        "storage_retention_grace_days": 7,
        "storage_retention_notice_days": 3,
    },
    "legal_operations": {
        "package_version": "commercial-2026-12-25",
        "publication_date": "2026-12-25",
        "effective_date": "2026-12-25",
        "manifest_path": "docs/legal/manifest.json",
        "active_language": "en",
        "reacceptance_required": True,
        "reacceptance_slugs": ["terms", "privacy"],
        "contract_notice_enabled": True,
        "document_versions": {},
        "immediate_performance_version": "service-credit-immediate-2026-12-25",
        "immediate_performance_statement": (
            "I expressly request immediate performance of this purchase. "
            "I understand that Coresome may charge a proportionate amount "
            "for service actually supplied before any statutory withdrawal."
        ),
        "withdrawal_period_days": 14,
        "privacy_request_due_days": 30,
        "privacy_export_ttl_days": 7,
        "retention_apply_enabled": False,
        "retention_run_interval_seconds": 86400,
    },
    "payments": {
        "enabled": False,
        "checkout_enabled": False,
        "provider": "revolut",
        "environment": "production",
        "api_base_url": "https://merchant.revolut.com",
        "api_version": "2025-12-04",
        "secret_key_file": "",
        "webhook_secret_file": "",
        "webhook_path": "/api/v1/payments/revolut/webhook",
        "webhook_url": "https://coresome.eu/api/v1/payments/revolut/webhook",
        "return_url": "https://coresome.eu/dashboard/billing?payment=return",
        "cancel_url": "https://coresome.eu/dashboard/billing?payment=cancelled",
        "merchant_account_reference": "zlg-coresome",
        "order_reference_prefix": "CORESOME-",
        "minimum_credit_usd": "5.00",
        "maximum_credit_usd": "10000.00",
        "suggested_credit_usd": ["10.00", "25.00", "50.00", "100.00", "250.00", "500.00"],
        "quote_ttl_seconds": 1800,
        "reconcile_interval_seconds": 60,
    },
    "invoicing": {
        "enabled": False,
        "provider": "smartbill",
        "company_key": "zlg-coresome",
        "series": "CORE",
        "base_url": "https://ws.smartbill.ro/SBORO/api",
        "username_file": "",
        "token_file": "",
        "company_tax_id": "53193948",
        "tax_name": "",
        "retry_base_seconds": 300,
        "retry_max_seconds": 21600,
        "pdf_retry_base_seconds": 30,
        "record_collection": False,
        "collection_retry_seconds": 300,
    },
    "email_delivery": {
        "provider": "purelymail",
        "enabled": False,
        "identity_config_dir": "/etc/coresome-commercial/email",
        "smtp_config_file": "",
        "attachment_dir": "/var/lib/coresome-commercial/email-attachments",
        "public_base_url": "https://coresome.eu",
        "allowed_sender_domains": ["coresome.eu"],
        "test_recipient": "paul.somesan02@gmail.com",
        "fiscal_alert_recipient": "paul.somesan02@gmail.com",
        "suppress_test_recipient_domains": False,
        "imap_sync_enabled": True,
        "imap_sync_interval_s": 60,
        "max_inbound_bytes": 10 * 1024 * 1024,
        "max_attachment_bytes": 5 * 1024 * 1024,
        "max_attachments": 5,
        "retry_base_seconds": 120,
        "retry_max_seconds": 21600,
    },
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
        "Independent review and explicit approval of the browser workspace ingress",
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


def _https_url(value: object, label: str) -> str:
    text = str(value or "").strip()
    parsed = urlsplit(text)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise RuntimeError(f"{label} must be an absolute HTTPS URL")
    return text


def _decimal_setting(value: object, label: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise RuntimeError(f"{label} must be a decimal amount") from error
    if not amount.is_finite() or amount <= 0:
        raise RuntimeError(f"{label} must be a positive decimal amount")
    return amount


def _validate_financial_settings(
    merged: dict[str, Any], *, require_billing_match: bool = False
) -> None:
    legacy_funding_mode = str(merged.pop("funding_mode", "real")).strip().lower()
    if legacy_funding_mode != "real":
        raise RuntimeError(
            "legacy funding mode is unsupported; only real and promotional credit are supported"
        )

    billing = merged.get("billing")
    payments = merged.get("payments")
    invoicing = merged.get("invoicing")
    email_delivery = merged.get("email_delivery")
    company = merged.get("legal_company")
    legal_operations = merged.get("legal_operations")
    if not all(isinstance(item, dict) for item in (billing, payments, invoicing, email_delivery, company, legal_operations)):
        raise RuntimeError("legal_company, billing, payments, invoicing, email_delivery and legal_operations must be objects")

    for key in ("low_balance_threshold_usd", "minimum_deployment_balance_usd"):
        _decimal_setting(billing.get(key), f"billing.{key}")
    if not str(billing.get("terms_version") or "").strip():
        raise RuntimeError("billing.terms_version is required")
    if not str(billing.get("privacy_version") or "").strip():
        raise RuntimeError("billing.privacy_version is required")
    package_version = str(legal_operations.get("package_version") or "").strip()
    if package_version:
        if not re.fullmatch(r"commercial-\d{4}-\d{2}-\d{2}(?:-phase\d+(?:-\d+)?)?", package_version):
            raise RuntimeError("legal_operations.package_version is invalid")
        for key in ("publication_date", "effective_date"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(legal_operations.get(key) or "")):
                raise RuntimeError(f"legal_operations.{key} must use YYYY-MM-DD")
        if str(legal_operations.get("active_language") or "en") not in {"en", "ro"}:
            raise RuntimeError("legal_operations.active_language must be en or ro")
        if require_billing_match:
            versions = legal_operations.get("document_versions") or {}
            for slug in ("terms", "privacy"):
                expected = versions.get(slug, package_version)
                if str(billing.get(f"{slug}_version") or "") != expected:
                    raise RuntimeError(f"billing.{slug}_version must match the active legal document")

    minimum = _decimal_setting(payments.get("minimum_credit_usd"), "payments.minimum_credit_usd")
    maximum = _decimal_setting(payments.get("maximum_credit_usd"), "payments.maximum_credit_usd")
    if minimum > maximum:
        raise RuntimeError("payments.minimum_credit_usd cannot exceed maximum_credit_usd")
    suggested = payments.get("suggested_credit_usd")
    if not isinstance(suggested, list) or not suggested or len(suggested) > 8:
        raise RuntimeError("payments.suggested_credit_usd must contain 1-8 amounts")
    for index, value in enumerate(suggested):
        amount = _decimal_setting(value, f"payments.suggested_credit_usd[{index}]")
        if not (minimum <= amount <= maximum):
            raise RuntimeError("suggested credit amounts must be within the purchase limits")
    if payments.get("provider") != "revolut":
        raise RuntimeError("payments.provider must be revolut")
    environment = str(payments.get("environment") or "production").strip().lower()
    if environment not in {"production", "sandbox"}:
        raise RuntimeError("payments.environment must be production or sandbox")
    payments["environment"] = environment
    if payments.get("api_version") != "2025-12-04":
        raise RuntimeError("payments.api_version must be pinned to 2025-12-04")
    api_url = urlsplit(str(payments.get("api_base_url") or ""))
    if api_url.scheme != "https" or not api_url.hostname or api_url.path not in {"", "/"}:
        raise RuntimeError("payments.api_base_url must be an HTTPS origin")
    expected_revolut_host = (
        "sandbox-merchant.revolut.com"
        if environment == "sandbox"
        else "merchant.revolut.com"
    )
    if str(api_url.hostname).lower() != expected_revolut_host:
        raise RuntimeError(
            "payments.api_base_url host does not match payments.environment"
        )
    # Account-level beta allowlists were retired for commercial checkout.
    # Ignore legacy fields in deployed configuration so an old config file
    # cannot silently restore a hidden owner-only gate. Approval, eligibility,
    # currency, tax and provider checks remain authoritative below and in the
    # database-backed checkout policy engine.
    payments.pop("checkout_restrict_to_allowlist", None)
    payments.pop("checkout_allowed_user_ids", None)
    # This legacy boolean duplicated the audited policy rows and enabled flag.
    # Ignore it so an old configuration cannot create a second activation gate.
    invoicing.pop("fiscal_gate_approved", None)
    for key in ("return_url", "cancel_url", "webhook_url"):
        payments[key] = _https_url(
            payments.get(key) or DEFAULTS["payments"][key],
            f"payments.{key}",
        )
    if urlsplit(str(payments["webhook_url"])).path != str(
        payments.get("webhook_path") or ""
    ):
        raise RuntimeError("payments.webhook_url path must match payments.webhook_path")
    if billing.get("terms_version", "").startswith("phase5-draft") or billing.get("privacy_version", "").startswith("phase5-draft"):
        if payments.get("checkout_enabled"):
            raise RuntimeError("checkout cannot be enabled while legal document versions are drafts")
    if payments.get("checkout_enabled"):
        if not merged["public_origin"].startswith("https://"):
            raise RuntimeError("real checkout requires an HTTPS public_origin")
        for key in ("secret_key_file", "webhook_secret_file"):
            if not str(payments.get(key) or ""):
                raise RuntimeError(f"payments.{key} is required for checkout")

    if not str(company.get("legal_name") or "").strip() or not str(company.get("tax_id") or "").strip():
        raise RuntimeError("legal company name and tax id are required")
    if invoicing.get("enabled"):
        if str(invoicing.get("series") or "") != "CORE":
            raise RuntimeError("Coresome invoicing must use the dedicated CORE series")
        if str(invoicing.get("company_tax_id") or "") != str(company.get("tax_id") or ""):
            raise RuntimeError("invoicing company tax id does not match the verified operating company")
    if email_delivery.get("enabled"):
        email_base = urlsplit(str(email_delivery.get("public_base_url") or ""))
        if email_base.scheme != "https" or not email_base.hostname or email_base.path not in {"", "/"}:
            raise RuntimeError("email_delivery.public_base_url must be an HTTPS origin")
        email_origin = f"{email_base.scheme}://{email_base.netloc}".rstrip("/")
        approved_origins = {
            str(merged.get("public_origin") or "").strip().rstrip("/"),
            *(
                str(item).strip().rstrip("/")
                for item in merged.get("allowed_origins") or []
            ),
            *(
                str(item).strip().rstrip("/")
                for item in merged.get("secure_origins") or []
            ),
        }
        approved_origins.discard("")
        if email_origin not in approved_origins:
            raise RuntimeError(
                "email_delivery.public_base_url must be an approved HTTPS origin"
            )
        if str(email_delivery.get("provider") or "").strip().lower() != "purelymail":
            raise RuntimeError("email_delivery.provider must be purelymail")
        identity_dir = str(email_delivery.get("identity_config_dir") or "").strip()
        if not identity_dir or not Path(identity_dir).is_absolute():
            raise RuntimeError(
                "email_delivery.identity_config_dir must be an absolute path"
            )
        attachment_dir = str(email_delivery.get("attachment_dir") or "").strip()
        if not attachment_dir or not Path(attachment_dir).is_absolute():
            raise RuntimeError("email_delivery.attachment_dir must be an absolute path")


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RuntimeError("commercial config must be a JSON object")
    merged = {**DEFAULTS, **raw}
    for nested_key in ("legal_company", "billing", "payments", "invoicing", "email_delivery", "legal_operations"):
        default_value = DEFAULTS.get(nested_key)
        provided = raw.get(nested_key)
        if isinstance(default_value, dict) and provided is not None:
            if not isinstance(provided, dict):
                raise RuntimeError(f"commercial {nested_key} must be an object")
            merged[nested_key] = {**default_value, **provided}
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
    configured_admin_origin = _origin(
        merged.get("admin_origin") or public_origin,
        "commercial admin_origin",
    )
    if configured_admin_origin not in allowed_origins:
        raise RuntimeError(
            "commercial admin_origin must be included in allowed_origins"
        )
    # Browser administration uses the same trusted public application origin.
    # Private recovery listeners remain allowed through allowed_origins and do
    # not create a second administration destination for the dashboard.
    admin_origin = public_origin
    sensitive_mfa_ttl = int(merged.get("admin_sensitive_mfa_ttl_s", 600))
    if not 60 <= sensitive_mfa_ttl <= 3600:
        raise RuntimeError(
            "commercial admin_sensitive_mfa_ttl_s must be between 60 and 3600"
        )
    write_limit = int(merged.get("admin_write_rate_limit_per_minute", 60))
    if not 1 <= write_limit <= 6000:
        raise RuntimeError(
            "commercial admin_write_rate_limit_per_minute must be between 1 and 6000"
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
    merged["admin_sensitive_mfa_ttl_s"] = sensitive_mfa_ttl
    merged["admin_write_rate_limit_per_minute"] = write_limit
    merged["allowed_origins"] = allowed_origins
    merged["secure_origins"] = secure_origins
    merged["trusted_forwarded_hosts"] = trusted_hosts
    merged["workspace_origin_map"] = normalized_map
    _validate_financial_settings(
        merged,
        require_billing_match=bool(
            (raw.get("legal_operations") or {}).get("package_version")
        ),
    )
    return merged
