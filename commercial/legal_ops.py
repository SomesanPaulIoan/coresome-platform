from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import re
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from coresome.common import utc_iso

from .money import MoneyError, as_decimal, units_to_usd, usd_to_units
from .security import normalize_email, privacy_hash, token_hash


ACTIVE_DEPLOYMENT_STATUSES = {
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
}

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

DOCUMENT_DEFINITIONS = (
    ("terms", "Terms and Conditions", "Commercial Terms", "/terms", 1, 1),
    ("privacy", "Privacy Policy", "Privacy and Data Protection", "/privacy", 1, 1),
    ("acceptable-use", "Acceptable Use Policy", "Acceptable Use", "/acceptable-use", 0, 1),
    ("payment-credit-policy", "Payment and Credit Policy", "Payments and Refunds", "/payment-credit-policy", 0, 1),
    ("refund-policy", "Refund Policy", "Payments and Refunds", "/refund-policy", 0, 1),
    ("storage-retention-policy", "Storage Retention and Deletion Policy", "Storage and Data Retention", "/storage-retention-policy", 0, 1),
    ("security-shared-responsibility", "Security and Shared Responsibility", "Security and Shared Responsibility", "/security-shared-responsibility", 0, 1),
)

RETENTION_DEFAULTS = (
    (
        "AUTH_RATE_LIMITS",
        "Expired authentication rate-limit counters",
        7, 1, 1,
        "Operational security minimum necessary to prevent repeated abuse",
    ),
    (
        "AUTH_SESSIONS",
        "Expired or revoked authenticated browser sessions",
        7, 1, 1,
        "Operational account security record",
    ),
    (
        "ACCOUNT_TOKENS",
        "Expired or used verification and password-reset tokens",
        7, 1, 1,
        "One-time account-security token record",
    ),
    (
        "WORKSPACE_ACCESS_RECORDS",
        "Expired or revoked deployment-scoped browser-workspace sessions",
        30, 7, 1,
        "Operational tenant-access evidence",
    ),
    (
        "PRIVACY_EXPORT_ARTIFACTS",
        "Expired downloadable personal-data export payloads",
        7, 1, 1,
        "Temporary privacy-service delivery artifact",
    ),
    (
        "OPERATIONAL_EMAIL_OUTBOX",
        "Terminal transactional-email delivery payloads",
        90, 30, 0,
        "Operational mail delivery evidence; enable only after owner retention approval",
    ),
    (
        "BILLING_NOTIFICATION_RECORDS",
        "Terminal low-balance and billing-notification delivery records",
        180, 90, 0,
        "Financial-supporting evidence; finance approval required before automatic disposal",
    ),
    (
        "OPERATIONAL_AUDIT_EVENTS",
        "Successful non-financial operational account and workspace audit events",
        365, 180, 0,
        "Security and accountability evidence; legal approval required before automatic disposal",
    ),
    (
        "FINANCIAL_AND_TAX_RECORDS",
        "Ledger, payment, refund, invoice and tax evidence retained for statutory periods",
        3650, 3650, 0,
        "Romanian accounting/tax and legal-claim retention; handler is preserve-only",
    ),
)

VENDOR_DEFAULTS = (
    {
        "id": "hostinger",
        "vendor_name": "Hostinger",
        "legal_entity": "Hostinger International Ltd. or contract-specific Hostinger affiliate",
        "role": "PROCESSOR",
        "service_purpose": "VPS hosting for the Coresome control-plane service",
        "data_categories": "Account, billing, control-plane, security and operational metadata hosted on the VPS",
        "data_subjects": "Coresome customers, authorised users and administrators",
        "processing_location": "Coresome VPS location and contracting affiliate require current provider evidence",
        "transfer_mechanism": "Hostinger public DPA offers EU SCC modules; executed applicability and location evidence required",
        "contract_status": "CONTRACT_CONFIRMATION_REQUIRED",
        "verification_status": "EXTERNAL_ACTION_REQUIRED",
        "evidence_url": "https://www.hostinger.com/legal/dpa",
        "notes": "Official DPA identifies Hostinger International Ltd., Hostinger UK Limited or Hostinger Global S.a r.l. as possible contracting entities and states the processor role.",
    },
    {
        "id": "revolut",
        "vendor_name": "Revolut Merchant hosted checkout",
        "legal_entity": "Revolut contracting/payment entity; EEA privacy controller identified publicly as Revolut Bank UAB",
        "role": "PROCESSOR_AND_CONTROLLER",
        "service_purpose": "Hosted checkout, payment processing, refunds, disputes and financial-crime obligations",
        "data_categories": "Customer name, contact details, order, currency, amount, payment status and transaction identifiers; card details remain with Revolut",
        "data_subjects": "Customers completing checkout",
        "processing_location": "EEA services and contract-specific Revolut entity; final merchant contract location evidence required",
        "transfer_mechanism": "Final merchant agreement, processor annex and any non-EEA transfer mechanism require contract evidence",
        "contract_status": "CONTRACT_CONFIRMATION_REQUIRED",
        "verification_status": "EXTERNAL_ACTION_REQUIRED",
        "evidence_url": "https://www.revolut.com/lv-LV/legal/pay-with-revolut-checkout-privacy/",
        "notes": "Official checkout notice states Revolut acts as both controller and processor and that maker-specific privacy details may differ.",
    },
    {
        "id": "smartbill",
        "vendor_name": "SmartBill",
        "legal_entity": "Intelligent IT S.R.L.",
        "role": "PROCESSOR",
        "service_purpose": "Invoice issuance, original PDF retrieval and invoice collections under the dedicated CORE series",
        "data_categories": "Customer identity, billing contact, company name, tax identifier, address, order, invoice amount and tax treatment",
        "data_subjects": "Customers and billing contacts",
        "processing_location": "Romania",
        "transfer_mechanism": "EEA processing; provider agreement and processor-role confirmation required for Coresome account",
        "contract_status": "CONTRACT_CONFIRMATION_REQUIRED",
        "verification_status": "EXTERNAL_ACTION_REQUIRED",
        "evidence_url": "https://www.smartbill.ro/politica-de-confidentialitate",
        "notes": "Official privacy notice identifies Intelligent IT S.R.L. and states that it acts as controller for its own service records; Coresome invoice-processing role requires the executed account agreement.",
    },
    {
        "id": "purelymail",
        "vendor_name": "Purelymail",
        "legal_entity": "Add Rabbit LLC",
        "role": "PROCESSOR",
        "service_purpose": "Official SMTP/IMAP mailboxes, invoices, support replies and verification/security notices",
        "data_categories": "Email addresses, message content and headers, attachments, verification/receipt links and delivery metadata",
        "data_subjects": "Customers, contacts and administrators",
        "processing_location": "Public policy identifies Add Rabbit LLC but does not establish Coresome mailbox storage locations",
        "transfer_mechanism": "Processor DPA/SCC or adequacy evidence must be confirmed for the actual mailbox locations",
        "contract_status": "CONTRACT_CONFIRMATION_REQUIRED",
        "verification_status": "EXTERNAL_ACTION_REQUIRED",
        "evidence_url": "https://purelymail.com/privacy",
        "notes": "Official policy identifies Purelymail by Add Rabbit LLC, 30-day diagnostic-log deletion, immediate account-data deletion and up-to-30-day backup retention.",
    },
    {
        "id": "tailscale",
        "vendor_name": "Tailscale",
        "legal_entity": "Tailscale Inc.",
        "role": "PROCESSOR",
        "service_purpose": "Private tailnet transport for administration and host-agent communication",
        "data_categories": "User/device identifiers, network metadata and encrypted wireguard/administrative traffic metadata",
        "data_subjects": "Administrators and service agents",
        "processing_location": "Tailscale policy identifies Canada, Germany, the United States and the United Kingdom",
        "transfer_mechanism": "Tailscale public DPA and applicable SCC/transfer terms; Coresome account acceptance and TIA evidence required",
        "contract_status": "PUBLIC_TERMS_ONLY",
        "verification_status": "EXTERNAL_ACTION_REQUIRED",
        "evidence_url": "https://tailscale.com/legal/dpa",
        "notes": "Official privacy policy states that Tailscale acts as data processor or service provider and lists Canada, Germany, US and UK processing.",
    },
    {
        "id": "google-public-dns",
        "vendor_name": "Google Public DNS",
        "legal_entity": "Google LLC",
        "role": "PUBLIC_SOURCE_OR_AUTHORITY",
        "service_purpose": "Public recursive DNS for host or approved workload Internet egress when configured",
        "data_categories": "Queried domain names and ordinary resolver network metadata",
        "data_subjects": "Customer workloads whose traffic uses that resolver",
        "processing_location": "Global Google service; current transfer safeguards require provider evidence",
        "transfer_mechanism": "Public transfer framework; not a Coresome customer-file subprocessor",
        "contract_status": "NOT_A_SUBPROCESSOR",
        "verification_status": "VERIFIED_PUBLIC",
        "evidence_url": "https://policies.google.com/privacy/frameworks",
        "notes": "Records the actual public resolver path for workload DNS metadata; no customer Workspace content is sent as a resolver API payload.",
    },
    {
        "id": "opendns-cisco",
        "vendor_name": "OpenDNS / Cisco",
        "legal_entity": "Cisco Systems, Inc. and applicable Cisco affiliate",
        "role": "PUBLIC_SOURCE_OR_AUTHORITY",
        "service_purpose": "Secondary public recursive DNS for host or approved workload Internet egress when configured",
        "data_categories": "Queried domain names and ordinary resolver network metadata",
        "data_subjects": "Customer workloads whose traffic uses that resolver",
        "processing_location": "Global Cisco service; current transfer and logging evidence requires provider review",
        "transfer_mechanism": "Public Cisco privacy/data-protection terms; not a Coresome customer-file subprocessor",
        "contract_status": "NOT_A_SUBPROCESSOR",
        "verification_status": "VERIFIED_PUBLIC",
        "evidence_url": "https://www.opendns.com/privacy-policy/",
        "notes": "Records the resolver recipient; public DNS logging behavior is controlled by Cisco and must be reflected in workload notices.",
    },
    {
        "id": "vies-european-commission",
        "vendor_name": "EU VIES validation service",
        "legal_entity": "European Commission and participating national tax authorities",
        "role": "PUBLIC_SOURCE_OR_AUTHORITY",
        "service_purpose": "Validation of business VAT identifiers used by approved reverse-charge tax policies",
        "data_categories": "Business VAT identifier and validation result; member-state name/address discarded by Coresome",
        "data_subjects": "Business billing contacts and sole traders where applicable",
        "processing_location": "EU public verification service",
        "transfer_mechanism": "Public authority verification service",
        "contract_status": "NOT_A_SUBPROCESSOR",
        "verification_status": "VERIFIED_PUBLIC",
        "evidence_url": "https://ec.europa.eu/taxation_customs/vies/",
        "notes": "Coresome retains only validity and request metadata; final fiscal use remains subject to accountant/counsel approval.",
    },
)


class LegalOperationsError(RuntimeError):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.details = details or {}


class LegalOperationsPlatform:
    """Versioned legal acknowledgements and customer-rights operations."""

    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.config = config
        self.clock = clock or time.time
        self.legal_config = config.get("legal_operations") or {}
        self.billing: Any | None = None
        self._last_retention_run_at = 0.0
        self.schema_ready = self._legal_schema_ready()
        if self.schema_ready:
            self.ensure_active_documents()
            self.ensure_retention_policies()
            self.ensure_vendor_register()

    def _legal_schema_ready(self) -> bool:
        """Keep legacy migration-audit tests readable before migration 047."""
        connection = self.database.connect()
        try:
            connection.execute("SELECT 1 FROM legal_documents LIMIT 1").fetchone()
            return True
        except sqlite3.OperationalError:
            return False
        finally:
            connection.close()

    def _now(self) -> float:
        return float(self.clock())

    @staticmethod
    def _iso(value: Any) -> str | None:
        return utc_iso(float(value)) if value is not None else None

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _decode(value: Any, default: Any) -> Any:
        if value in {None, ""}:
            return default
        try:
            return json.loads(str(value))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _sha(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def bind_billing(self, billing: Any) -> None:
        self.billing = billing

    @staticmethod
    def _connected_row(connection: Any, table: str, identifier: str) -> Any:
        return connection.execute(
            f"SELECT * FROM {table} WHERE id = ?", (identifier,)
        ).fetchone()

    def _audit(
        self,
        connection: Any,
        action: str,
        *,
        actor_user_id: str | None,
        actor_role: str,
        target_type: str,
        target_id: str,
        detail: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                actor_user_id, actor_role, action, target_type, target_id,
                outcome, ip_hash, user_agent, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, 'success', '', '', ?, ?)
            """,
            (
                actor_user_id,
                actor_role,
                action,
                target_type,
                target_id,
                self._json(detail or {}),
                now or self._now(),
            ),
        )

    # ------------------------------------------------------------------
    # Versioned legal documents and acceptances
    # ------------------------------------------------------------------

    def _document_versions(self) -> dict[str, str]:
        billing = self.config.get("billing") or {}
        default_version = str(
            billing.get("terms_version") or "phase5-draft-2026-12-20"
        ).strip()
        privacy_version = str(
            billing.get("privacy_version") or default_version
        ).strip()
        versions = {
            "terms": default_version,
            "privacy": privacy_version,
        }
        configured = self.legal_config.get("document_versions") or {}
        if isinstance(configured, dict):
            for slug, version in configured.items():
                if str(version or "").strip():
                    versions[str(slug)] = str(version).strip()
        return versions

    @staticmethod
    def _approved_body(text: str) -> str:
        end = text.find("\n---\n", 4) if text.startswith("---\n") else -1
        if end < 0:
            raise RuntimeError("approved legal document has invalid front matter")
        document_body = text[end + 5 :].lstrip("\n")
        if not document_body.strip():
            raise RuntimeError("approved legal document body is empty")
        return document_body

    @staticmethod
    def _date_timestamp(value: object, label: str) -> float:
        try:
            return datetime.strptime(str(value), "%Y-%m-%d").replace(
                tzinfo=timezone.utc
            ).timestamp()
        except ValueError as error:
            raise RuntimeError(f"{label} must use YYYY-MM-DD") from error

    def _package_manifest(self) -> tuple[Path, dict[str, Any]]:
        relative = str(
            self.legal_config.get("manifest_path")
            or "docs/legal/manifest.json"
        ).strip()
        manifest_path = (REPOSITORY_ROOT / relative).resolve()
        try:
            manifest_path.relative_to(REPOSITORY_ROOT.resolve())
        except ValueError as error:
            raise RuntimeError("legal manifest path escapes the release") from error
        if not manifest_path.is_file():
            raise RuntimeError("approved legal manifest is unavailable")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        package_version = str(self.legal_config.get("package_version") or "")
        if manifest.get("status") != "ACTIVE":
            raise RuntimeError("approved legal manifest is not ACTIVE")
        if str(manifest.get("package_version") or "") != package_version:
            raise RuntimeError("legal manifest does not match the configured package")
        if not isinstance(manifest.get("documents"), list) or len(manifest["documents"]) != 15:
            raise RuntimeError("approved legal manifest must contain 15 document pairs")
        return manifest_path, manifest

    def _published_document_rows(
        self,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        manifest_path, manifest = self._package_manifest()
        package_version = str(manifest["package_version"])
        published_at = self._date_timestamp(
            self.legal_config.get("publication_date")
            or manifest.get("publication_date"),
            "legal publication date",
        )
        effective_at = self._date_timestamp(
            self.legal_config.get("effective_date")
            or manifest.get("effective_date"),
            "legal effective date",
        )
        rows: list[dict[str, Any]] = []
        for item in manifest["documents"]:
            if not isinstance(item, dict):
                raise RuntimeError("legal manifest contains a non-object document")
            slug = str(item.get("slug") or "")
            version = str(item.get("version") or "")
            configured_version = (self.legal_config.get("document_versions") or {}).get(slug)
            if version != package_version and (
                not configured_version or version != configured_version
            ):
                raise RuntimeError("legal document version does not match the configured publication")
            for language in ("en", "ro"):
                relative = str(item.get(language) or "")
                path = (manifest_path.parent / relative).resolve()
                try:
                    source_relative = path.relative_to(REPOSITORY_ROOT.resolve()).as_posix()
                except ValueError as error:
                    raise RuntimeError("legal document path escapes the release") from error
                if not path.is_file():
                    raise RuntimeError(f"approved legal document is missing: {relative}")
                document_body = self._approved_body(path.read_text(encoding="utf-8"))
                content_hash = hashlib.sha256(
                    document_body.encode("utf-8")
                ).hexdigest()
                public_path = str(item.get(f"public_path_{language}") or "")
                if public_path != f"/legal/{language}/{slug}":
                    raise RuntimeError("approved legal document public route is invalid")
                rows.append(
                    {
                        "id": f"doc-{slug}-{language}-{token_hash(version)[:16]}",
                        "slug": slug,
                        "title": str(
                            item.get("title" if language == "en" else "title_ro")
                            or item.get("title")
                            or slug
                        ),
                        "category": str(item.get("category") or "Legal"),
                        "version": version,
                        "language": language,
                        "body_source": source_relative,
                        "public_path": public_path,
                        "content_sha256": content_hash,
                        "required_at_registration": bool(
                            item.get("required_at_registration")
                        )
                        if language == "en"
                        else False,
                        "required_at_checkout": bool(
                            item.get("required_at_checkout")
                        ),
                        "metadata": {
                            "document_id": str(item.get("id") or ""),
                            "package_version": package_version,
                            "publication_date": manifest.get("publication_date"),
                            "effective_date": manifest.get("effective_date"),
                            "bilingual_pair": slug,
                        },
                    }
                )
        return {
            "published_at": published_at,
            "effective_at": effective_at,
            "package_version": package_version,
            "manifest": manifest,
        }, rows

    def _ensure_published_documents(self) -> None:
        context, desired = self._published_document_rows()
        keys = {
            (row["slug"], row["version"], row["language"])
            for row in desired
        }
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                for row in connection.execute(
                    "SELECT * FROM legal_documents WHERE status = 'ACTIVE'"
                ).fetchall():
                    key = (row["slug"], row["version"], row["language"])
                    if key not in keys:
                        connection.execute(
                            "UPDATE legal_documents SET status = 'RETIRED', updated_at = ? WHERE id = ?",
                            (now, row["id"]),
                        )
                for item in desired:
                    existing = connection.execute(
                        "SELECT * FROM legal_documents WHERE id = ?",
                        (item["id"],),
                    ).fetchone()
                    if existing is not None:
                        immutable = (
                            "slug", "title", "category", "version", "language",
                            "body_source", "public_path", "content_sha256",
                            "required_at_registration", "required_at_checkout",
                        )
                        if any(existing[key] != item[key] for key in immutable):
                            raise RuntimeError(
                                f"approved legal document version is immutable: {item['id']}"
                            )
                        connection.execute(
                            """
                            UPDATE legal_documents
                            SET status = 'ACTIVE',
                                published_at = COALESCE(published_at, ?),
                                effective_at = COALESCE(effective_at, ?),
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                context["published_at"],
                                context["effective_at"],
                                now,
                                item["id"],
                            ),
                        )
                        continue
                    connection.execute(
                        """
                        INSERT INTO legal_documents(
                            id, slug, title, category, version, language,
                            status, body_source, public_path, content_sha256,
                            required_at_registration, required_at_checkout,
                            published_at, effective_at, metadata_json,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?,
                                  ?, ?, ?, ?, ?)
                        """,
                        (
                            item["id"], item["slug"], item["title"],
                            item["category"], item["version"], item["language"],
                            item["body_source"], item["public_path"],
                            item["content_sha256"],
                            int(item["required_at_registration"]),
                            int(item["required_at_checkout"]),
                            context["published_at"], context["effective_at"],
                            self._json(item["metadata"]), now, now,
                        ),
                    )
        finally:
            connection.close()

    def ensure_active_documents(self) -> None:
        if str(self.legal_config.get("package_version") or "").strip():
            self._ensure_published_documents()
            return
        versions = self._document_versions()
        language = str(self.legal_config.get("active_language") or "en")
        if language not in {"en", "ro"}:
            language = "en"
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                for slug, title, category, path, reg_required, checkout_required in DOCUMENT_DEFINITIONS:
                    version = versions.get(slug) or versions["terms"]
                    existing = connection.execute(
                        """
                        SELECT id FROM legal_documents
                        WHERE slug = ? AND version = ? AND language = ?
                        """,
                        (slug, version, language),
                    ).fetchone()
                    connection.execute(
                        """
                        UPDATE legal_documents
                        SET status = 'RETIRED', updated_at = ?
                        WHERE slug = ? AND language = ? AND status = 'ACTIVE'
                          AND version <> ?
                        """,
                        (now, slug, language, version),
                    )
                    if existing is None:
                        document_id = f"doc-{slug}-{language}-{token_hash(version)[:16]}"
                        content_hash = self._sha(
                            f"{slug}|{version}|{language}|{path}|legacy-public"
                        )
                        connection.execute(
                            """
                            INSERT INTO legal_documents(
                                id, slug, title, category, version, language,
                                status, body_source, public_path, content_sha256,
                                required_at_registration, required_at_checkout,
                                published_at, effective_at, metadata_json,
                                created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', 'public-page', ?, ?,
                                      ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                document_id,
                                slug,
                                title,
                                category,
                                version,
                                language,
                                path,
                                content_hash,
                                reg_required,
                                checkout_required,
                                now,
                                now,
                                self._json({
                                    "source": "current-public-legal-page",
                                    "binding_version": version,
                                }),
                                now,
                                now,
                            ),
                        )
                    else:
                        connection.execute(
                            """
                            UPDATE legal_documents
                            SET status = 'ACTIVE', published_at = COALESCE(published_at, ?),
                                effective_at = COALESCE(effective_at, ?), updated_at = ?
                            WHERE id = ?
                            """,
                            (now, now, now, existing["id"]),
                        )
        finally:
            connection.close()

    def _public_document(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "slug": row["slug"],
            "title": row["title"],
            "category": row["category"],
            "version": row["version"],
            "language": row["language"],
            "status": row["status"],
            "public_path": row["public_path"],
            "content_sha256": row["content_sha256"],
            "required_at_registration": bool(row["required_at_registration"]),
            "required_at_checkout": bool(row["required_at_checkout"]),
            "published_at": self._iso(row["published_at"]),
            "effective_at": self._iso(row["effective_at"]),
        }

    def _public_document_content(self, row: Any) -> dict[str, Any]:
        source = str(row["body_source"] or "")
        if not source or source == "public-page":
            raise LegalOperationsError(
                404,
                "LEGAL_DOCUMENT_CONTENT_UNAVAILABLE",
                "This historical document is preserved in the legal archive.",
            )
        path = (REPOSITORY_ROOT / source).resolve()
        try:
            path.relative_to(REPOSITORY_ROOT.resolve())
        except ValueError as error:
            raise LegalOperationsError(
                404, "LEGAL_DOCUMENT_NOT_FOUND", "Legal document not found"
            ) from error
        if not path.is_file():
            raise LegalOperationsError(
                404,
                "LEGAL_DOCUMENT_CONTENT_UNAVAILABLE",
                "Legal document content is unavailable",
            )
        try:
            document_body = self._approved_body(path.read_text(encoding="utf-8"))
        except RuntimeError as error:
            raise LegalOperationsError(
                500,
                "LEGAL_DOCUMENT_INVALID",
                "Published legal document is unavailable",
            ) from error
        digest = hashlib.sha256(document_body.encode("utf-8")).hexdigest()
        if not secrets.compare_digest(digest, str(row["content_sha256"])):
            raise LegalOperationsError(
                500,
                "LEGAL_DOCUMENT_HASH_MISMATCH",
                "Published legal document failed integrity verification",
            )
        result = self._public_document(row)
        result["body_markdown"] = document_body
        return result

    def public_catalog(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM legal_documents
                WHERE status = 'ACTIVE'
                ORDER BY category, title, slug
                """
            ).fetchall()
        finally:
            connection.close()
        documents = [self._public_document(row) for row in rows]
        return {
            "package": {
                "id": "coresome-legal-framework",
                "version": str(self.legal_config.get("package_version") or ""),
                "publication_date": self.legal_config.get("publication_date"),
                "effective_date": self.legal_config.get("effective_date"),
                "status": "ACTIVE",
            },
            "documents": documents,
            "registration_requirements": [
                item
                for item in documents
                if item["required_at_registration"] and item["language"] == "en"
            ],
            "checkout_requirements": [
                item
                for item in documents
                if item["required_at_checkout"] and item["language"] == "en"
            ],
            "immediate_performance": self.immediate_performance_terms(),
        }

    def public_document(
        self,
        language: str,
        slug: str,
        *,
        version: str | None = None,
    ) -> dict[str, Any]:
        if language not in {"en", "ro"}:
            raise LegalOperationsError(
                404, "LEGAL_DOCUMENT_NOT_FOUND", "Legal document not found"
            )
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise LegalOperationsError(
                404, "LEGAL_DOCUMENT_NOT_FOUND", "Legal document not found"
            )
        connection = self.database.connect()
        try:
            if version:
                if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", version):
                    raise LegalOperationsError(
                        404, "LEGAL_DOCUMENT_NOT_FOUND", "Legal document not found"
                    )
                row = connection.execute(
                    """
                    SELECT * FROM legal_documents
                    WHERE slug = ? AND language = ? AND version = ?
                    """,
                    (slug, language, version),
                ).fetchone()
            else:
                row = connection.execute(
                    """
                    SELECT * FROM legal_documents
                    WHERE slug = ? AND language = ? AND status = 'ACTIVE'
                    ORDER BY effective_at DESC LIMIT 1
                    """,
                    (slug, language),
                ).fetchone()
            if row is None:
                raise LegalOperationsError(
                    404, "LEGAL_DOCUMENT_NOT_FOUND", "Legal document not found"
                )
            languages = [
                str(item["language"])
                for item in connection.execute(
                    """
                    SELECT language FROM legal_documents
                    WHERE slug = ? AND version = ? AND status = 'ACTIVE'
                    ORDER BY language
                    """,
                    (row["slug"], row["version"]),
                ).fetchall()
            ]
        finally:
            connection.close()
        result = self._public_document_content(row)
        result["available_languages"] = languages
        return result

    def immediate_performance_terms(self) -> dict[str, Any]:
        statement = str(
            self.legal_config.get("immediate_performance_statement") or ""
        ).strip()
        version = str(
            self.legal_config.get("immediate_performance_version") or ""
        ).strip()
        return {
            "version": version,
            "statement": statement,
            "statement_sha256": self._sha(statement),
            "separate_from_terms": True,
        }

    def _active_required_documents(
        self, connection: Any, context: str
    ) -> list[Any]:
        column = (
            "required_at_registration"
            if context == "REGISTRATION"
            else "required_at_checkout"
        )
        return connection.execute(
            f"""
            SELECT * FROM legal_documents
            WHERE status = 'ACTIVE' AND {column} = 1 AND language = 'en'
            ORDER BY slug
            """
        ).fetchall()

    def validate_registration_acceptance(self, payload: dict[str, Any]) -> None:
        if payload.get("accept_terms") is not True:
            raise LegalOperationsError(
                400,
                "TERMS_ACCEPTANCE_REQUIRED",
                "Explicit acceptance of the Terms and Conditions is required",
            )
        if payload.get("acknowledge_privacy") is not True:
            raise LegalOperationsError(
                400,
                "PRIVACY_ACK_REQUIRED",
                "Explicit acknowledgement of the Privacy Policy is required",
            )
        connection = self.database.connect()
        try:
            docs = {
                row["slug"]: row
                for row in self._active_required_documents(connection, "REGISTRATION")
            }
        finally:
            connection.close()
        expected_terms = str(docs["terms"]["version"])
        expected_privacy = str(docs["privacy"]["version"])
        if str(payload.get("terms_version") or "") != expected_terms:
            raise LegalOperationsError(
                409,
                "TERMS_VERSION_CHANGED",
                "Review and accept the current Terms and Conditions",
            )
        if str(payload.get("privacy_version") or "") != expected_privacy:
            raise LegalOperationsError(
                409,
                "PRIVACY_VERSION_CHANGED",
                "Review and acknowledge the current Privacy Policy",
            )

    def _acceptance_kind(self, row: Any) -> str:
        if row["slug"] == "terms":
            return "CONTRACT_ACCEPTANCE"
        if row["slug"] == "privacy":
            return "PRIVACY_ACKNOWLEDGEMENT"
        return "INCORPORATED_POLICY"

    def _insert_acceptance(
        self,
        connection: Any,
        *,
        user_id: str,
        row: Any,
        context: str,
        order_reference: str,
        ip_hash: str,
        user_agent: str,
        now: float,
    ) -> dict[str, Any]:
        evidence_key = f"{context}:{user_id}:{row['slug']}:{row['version']}:{order_reference}"
        acceptance_id = f"lacc-{uuid.uuid4()}"
        connection.execute(
            """
            INSERT INTO legal_acceptances(
                id, user_id, document_id, document_slug, document_version,
                language, context, order_reference, acceptance_kind,
                evidence_key, content_sha256, ip_hash, user_agent,
                evidence_json, accepted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(evidence_key) DO NOTHING
            """,
            (
                acceptance_id,
                user_id,
                row["id"],
                row["slug"],
                row["version"],
                row["language"],
                context,
                order_reference,
                self._acceptance_kind(row),
                evidence_key,
                row["content_sha256"],
                ip_hash,
                user_agent[:240],
                self._json({
                    "versioned_publication": True,
                    "required": True,
                }),
                now,
            ),
        )
        stored = connection.execute(
            "SELECT id FROM legal_acceptances WHERE evidence_key = ?",
            (evidence_key,),
        ).fetchone()
        return {
            "id": str(stored["id"]) if stored is not None else acceptance_id,
            "document_slug": row["slug"],
            "version": row["version"],
            "acceptance_kind": self._acceptance_kind(row),
        }

    def record_registration_acceptances(
        self,
        connection: Any,
        *,
        user_id: str,
        ip_hash: str,
        user_agent: str,
        now: float,
    ) -> list[dict[str, Any]]:
        return [
            self._insert_acceptance(
                connection,
                user_id=user_id,
                row=row,
                context="REGISTRATION",
                order_reference="",
                ip_hash=ip_hash,
                user_agent=user_agent,
                now=now,
            )
            for row in self._active_required_documents(connection, "REGISTRATION")
        ]

    def record_checkout_acceptances(
        self,
        connection: Any,
        *,
        user_id: str,
        order_id: str,
        payload: dict[str, Any],
        ip_hash: str,
        user_agent: str,
        now: float,
    ) -> list[dict[str, Any]]:
        acceptances = [
            self._insert_acceptance(
                connection,
                user_id=user_id,
                row=row,
                context="CHECKOUT",
                order_reference=order_id,
                ip_hash=ip_hash,
                user_agent=user_agent,
                now=now,
            )
            for row in self._active_required_documents(connection, "CHECKOUT")
        ]
        requested = payload.get("request_immediate_performance") is True
        acknowledged = (
            payload.get("immediate_performance_acknowledged") is True
        )
        if acknowledged and not requested:
            raise LegalOperationsError(
                400,
                "IMMEDIATE_PERFORMANCE_REQUEST_REQUIRED",
                "Immediate performance requires a separate explicit request",
            )
        if requested:
            if not acknowledged:
                raise LegalOperationsError(
                    400,
                    "IMMEDIATE_PERFORMANCE_ACK_REQUIRED",
                    "Acknowledge the immediate-performance consequences before continuing",
                )
            terms = self.immediate_performance_terms()
            consent_id = f"ipc-{uuid.uuid4()}"
            evidence_key = f"CHECKOUT:{order_id}:{user_id}:{terms['version']}"
            connection.execute(
                """
                INSERT INTO immediate_performance_consents(
                    id, user_id, contract_reference, service_type,
                    consent_version, statement, statement_sha256,
                    immediate_requested, acknowledgement_given,
                    evidence_key, ip_hash, user_agent, evidence_json, granted_at
                ) VALUES (?, ?, ?, 'SERVICE_CREDIT_PURCHASE', ?, ?, ?,
                          1, 1, ?, ?, ?, ?, ?)
                """,
                (
                    consent_id,
                    user_id,
                    order_id,
                    terms["version"],
                    terms["statement"],
                    terms["statement_sha256"],
                    evidence_key,
                    ip_hash,
                    user_agent[:240],
                    self._json({"separate_from_terms": True}),
                    now,
                ),
            )
        return acceptances

    def _reacceptance_rows(
        self, connection: Any, user_id: str
    ) -> list[Any]:
        configured = self.legal_config.get("reacceptance_slugs") or [
            "terms",
            "privacy",
        ]
        if not isinstance(configured, list):
            raise RuntimeError("legal reacceptance_slugs must be a list")
        slugs = [
            str(item)
            for item in configured
            if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(item))
        ]
        if not slugs:
            return []
        placeholders = ",".join("?" for _ in slugs)
        return connection.execute(
            f"""
            SELECT d.*
            FROM legal_documents d
            WHERE d.status = 'ACTIVE' AND d.language = 'en'
              AND d.slug IN ({placeholders})
              AND NOT EXISTS (
                  SELECT 1 FROM legal_acceptances a
                  WHERE a.user_id = ? AND a.document_id = d.id
              )
            ORDER BY d.slug
            """,
            (*slugs, user_id),
        ).fetchall()

    def reacceptance_requirements(self, user_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            rows = self._reacceptance_rows(connection, user_id)
        finally:
            connection.close()
        return {
            "required": bool(rows) and bool(
                self.legal_config.get("reacceptance_required", False)
            ),
            "package_version": str(
                self.legal_config.get("package_version") or ""
            ),
            "effective_date": self.legal_config.get("effective_date"),
            "documents": [self._public_document(row) for row in rows],
        }

    def record_reacceptance(
        self,
        user_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        if not self.legal_config.get("reacceptance_required", False):
            raise LegalOperationsError(
                409,
                "LEGAL_REACCEPTANCE_NOT_REQUIRED",
                "No renewed legal acceptance is currently required",
            )
        if payload.get("accept_terms") is not True:
            raise LegalOperationsError(
                400,
                "TERMS_ACCEPTANCE_REQUIRED",
                "Explicit acceptance of the current Terms of Service is required",
            )
        if payload.get("acknowledge_privacy") is not True:
            raise LegalOperationsError(
                400,
                "PRIVACY_ACK_REQUIRED",
                "Explicit acknowledgement of the current Privacy Policy is required",
            )
        package_version = str(
            self.legal_config.get("package_version") or ""
        )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = {
                    str(row["slug"]): row
                    for row in connection.execute(
                        """
                        SELECT * FROM legal_documents
                        WHERE status = 'ACTIVE' AND language = 'en'
                          AND slug IN ('terms', 'privacy')
                        """
                    ).fetchall()
                }
                if set(rows) != {"terms", "privacy"}:
                    raise LegalOperationsError(
                        503,
                        "LEGAL_DOCUMENTS_UNAVAILABLE",
                        "Current legal documents are unavailable",
                    )
                if str(payload.get("terms_version") or "") != str(
                    rows["terms"]["version"]
                ):
                    raise LegalOperationsError(
                        409,
                        "TERMS_VERSION_CHANGED",
                        "Review and accept the current Terms of Service",
                    )
                if str(payload.get("privacy_version") or "") != str(
                    rows["privacy"]["version"]
                ):
                    raise LegalOperationsError(
                        409,
                        "PRIVACY_VERSION_CHANGED",
                        "Review and acknowledge the current Privacy Policy",
                    )
                acceptances = [
                    self._insert_acceptance(
                        connection,
                        user_id=user_id,
                        row=rows["terms"],
                        context="REACCEPTANCE",
                        order_reference=package_version,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        now=now,
                    ),
                    self._insert_acceptance(
                        connection,
                        user_id=user_id,
                        row=rows["privacy"],
                        context="REACCEPTANCE",
                        order_reference=package_version,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        now=now,
                    ),
                ]
                self._audit(
                    connection,
                    "legal.reacceptance_completed",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="legal_package",
                    target_id=package_version,
                    detail={
                        "documents": [item["document_slug"] for item in acceptances],
                        "version": package_version,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "accepted": True,
            "package_version": package_version,
            "acceptances": acceptances,
            "pending": self.reacceptance_requirements(user_id),
        }

    def ensure_contract_change_notices(self, transactional_email: Any) -> int:
        if not (
            self.legal_config.get("reacceptance_required", False)
            and self.legal_config.get("contract_notice_enabled", False)
        ):
            return 0
        package_version = str(
            self.legal_config.get("package_version") or ""
        )
        if not package_version:
            return 0
        now = self._now()
        queued = 0
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                users = connection.execute(
                    """
                    SELECT id, email, display_name FROM users
                    WHERE role = 'customer' AND email_verified = 1
                      AND status IN ('APPROVED', 'SUSPENDED')
                      AND closed_at IS NULL
                    ORDER BY id
                    """
                ).fetchall()
                for user in users:
                    if not self._reacceptance_rows(connection, str(user["id"])):
                        continue
                    deduplication_key = (
                        f"legal-reacceptance:{user['id']}:{package_version}"
                    )
                    existing = connection.execute(
                        """
                        SELECT id, status, last_error
                        FROM transactional_email_outbox
                        WHERE deduplication_key = ?
                        """,
                        (deduplication_key,),
                    ).fetchone()
                    if (
                        existing is not None
                        and existing["status"] == "CANCELLED"
                        and existing["last_error"] == "legal_package_rollback"
                    ):
                        status = (
                            "QUEUED"
                            if transactional_email.available("noreply")
                            else "PENDING_CREDENTIALS"
                        )
                        connection.execute(
                            """
                            UPDATE transactional_email_outbox
                            SET status = ?, attempt_count = 0,
                                next_attempt_at = ?, locked_until = NULL,
                                last_error = NULL, sent_at = NULL,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                status,
                                now if status == "QUEUED" else None,
                                now,
                                existing["id"],
                            ),
                        )
                        queued += 1
                        continue
                    inserted = transactional_email.queue_account_email(
                        connection,
                        user_id=str(user["id"]),
                        recipient_email=str(user["email"]),
                        template="legal_notice",
                        variables={
                            "display_name": str(user["display_name"]),
                            "package_version": package_version,
                            "effective_date": str(
                                self.legal_config.get("effective_date") or ""
                            ),
                            "terms_path": "/legal/en/terms",
                            "privacy_path": "/legal/en/privacy",
                            "review_path": "/dashboard/legal",
                            "message": (
                                "Coresome has published an updated legal framework. "
                                "Review the Terms of Service and Privacy Policy and "
                                "confirm the updated versions in your account before "
                                "your next checkout. Historical acceptances remain unchanged."
                            ),
                        },
                        deduplication_key=deduplication_key,
                        now=now,
                    )
                    queued += int(bool(inserted))
        finally:
            connection.close()
        return queued

    def list_acceptances_for_user(self, user_id: str) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT * FROM legal_acceptances
                WHERE user_id = ? ORDER BY accepted_at DESC, id DESC
                """,
                (user_id,),
            ).fetchall()
        finally:
            connection.close()
        return [
            {
                "id": row["id"],
                "document_slug": row["document_slug"],
                "version": row["document_version"],
                "language": row["language"],
                "context": row["context"],
                "order_reference": row["order_reference"] or None,
                "acceptance_kind": row["acceptance_kind"],
                "content_sha256": row["content_sha256"],
                "accepted_at": self._iso(row["accepted_at"]),
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Withdrawals
    # ------------------------------------------------------------------

    def _withdrawal_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "consumer_name": row["consumer_name"],
            "contract_type": row["contract_type"],
            "contract_reference": row["contract_reference"],
            "service_description": row["service_description"],
            "request_source": row["request_source"],
            "contract_matched": bool(row["contract_matched"]),
            "received_at": self._iso(row["received_at"]),
            "period_expires_at": self._iso(row["period_expires_at"]),
            "status": row["status"],
            "decision_basis": row["decision_basis"],
            "effective_at": self._iso(row["effective_at"]),
            "completed_at": self._iso(row["completed_at"]),
        }

    def _withdrawal_receipt(self, connection: Any, request_id: str) -> Any:
        return connection.execute(
            "SELECT * FROM consumer_withdrawal_receipts WHERE request_id = ?",
            (request_id,),
        ).fetchone()

    def submit_withdrawal(
        self,
        payload: dict[str, Any],
        *,
        auth_user_id: str | None = None,
        idempotency_key: str = "",
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        if payload.get("confirm_withdrawal") is not True:
            raise LegalOperationsError(
                400,
                "WITHDRAWAL_CONFIRMATION_REQUIRED",
                "Confirm the withdrawal request explicitly",
            )
        if payload.get("acknowledge_effect") is not True:
            raise LegalOperationsError(
                400,
                "WITHDRAWAL_EFFECT_ACK_REQUIRED",
                "Acknowledge that withdrawal ends the covered contract obligations",
            )
        name = re.sub(r"\s+", " ", str(payload.get("consumer_name") or "")).strip()
        if len(name) < 2 or len(name) > 200:
            raise LegalOperationsError(400, "INVALID_NAME", "Enter the consumer name")
        try:
            email = normalize_email(payload.get("email"))
        except Exception as error:
            raise LegalOperationsError(400, "INVALID_EMAIL", "Enter a valid email address") from error
        reference = str(payload.get("contract_reference") or "").strip()
        if len(reference) < 4 or len(reference) > 200:
            raise LegalOperationsError(
                400,
                "CONTRACT_REFERENCE_REQUIRED",
                "Enter the payment or instance reference",
            )
        description = str(payload.get("service_description") or "").strip()
        if len(description) < 4 or len(description) > 500:
            raise LegalOperationsError(
                400,
                "SERVICE_DESCRIPTION_REQUIRED",
                "Describe the Coresome service covered by the withdrawal",
            )
        reason = str(payload.get("reason") or "").strip()
        if len(reason) > 1000:
            reason = reason[:1000]
        now = self._now()
        period_days = max(1, min(int(self.legal_config.get("withdrawal_period_days", 14)), 30))
        email_hash = self._sha(email)
        submission_key = token_hash(
            "|".join(
                (
                    "withdrawal",
                    email_hash,
                    reference.casefold(),
                    description.casefold(),
                    idempotency_key or secrets.token_hex(16),
                )
            )
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rate_actor = (
                    ip_hash
                    if re.fullmatch(r"[0-9a-f]{64}", ip_hash or "")
                    else email_hash
                )
                rate_key = "public_withdrawal:" + rate_actor
                rate_row = connection.execute(
                    "SELECT * FROM auth_rate_limits WHERE key = ?",
                    (rate_key,),
                ).fetchone()
                if rate_row and rate_row["blocked_until"] and float(rate_row["blocked_until"]) > now:
                    raise LegalOperationsError(
                        429,
                        "RATE_LIMITED",
                        "Too many withdrawal submissions. Try again later.",
                    )
                if rate_row is None or float(rate_row["window_started_at"]) + 900 <= now:
                    connection.execute(
                        """
                        INSERT INTO auth_rate_limits(
                            key, attempts, window_started_at, blocked_until
                        ) VALUES (?, 1, ?, NULL)
                        ON CONFLICT(key) DO UPDATE SET
                            attempts = 1,
                            window_started_at = excluded.window_started_at,
                            blocked_until = NULL
                        """,
                        (rate_key, now),
                    )
                else:
                    attempts = int(rate_row["attempts"]) + 1
                    connection.execute(
                        """
                        UPDATE auth_rate_limits
                        SET attempts = ?, blocked_until = ?
                        WHERE key = ?
                        """,
                        (attempts, now + 900 if attempts >= 10 else None, rate_key),
                    )
                existing = connection.execute(
                    "SELECT * FROM consumer_withdrawal_requests WHERE submission_key = ?",
                    (submission_key,),
                ).fetchone()
                if existing is not None:
                    receipt = self._withdrawal_receipt(connection, existing["id"])
                    return {
                        "accepted": True,
                        "request": self._withdrawal_public(existing),
                        "receipt": self._decode(receipt["receipt_json"], {}),
                        "matched_user_id": existing["user_id"],
                        "idempotent_replay": True,
                    }
                user = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (auth_user_id,)
                ).fetchone() if auth_user_id else connection.execute(
                    "SELECT * FROM users WHERE email = ?", (email,)
                ).fetchone()
                if auth_user_id and user is None:
                    raise LegalOperationsError(401, "AUTH_REQUIRED", "Sign in to continue")
                if user is not None and str(user["email"]).casefold() != email.casefold():
                    if auth_user_id:
                        raise LegalOperationsError(
                            400,
                            "WITHDRAWAL_EMAIL_MISMATCH",
                            "Use the email address of the signed-in account",
                        )
                    user = None
                contract_type = "OTHER"
                contract_started_at = None
                matched = False
                if user is not None:
                    order = connection.execute(
                        """
                        SELECT * FROM payment_orders
                        WHERE user_id = ? AND (
                            id = ? OR merchant_reference = ? OR provider_order_id = ?
                        )
                        """,
                        (user["id"], reference, reference, reference),
                    ).fetchone()
                    if order is not None:
                        contract_type = "PAYMENT_ORDER"
                        contract_started_at = float(order["created_at"])
                        matched = True
                    else:
                        deployment = connection.execute(
                            "SELECT * FROM deployments WHERE user_id = ? AND id = ?",
                            (user["id"], reference),
                        ).fetchone()
                        if deployment is not None:
                            contract_type = "INSTANCE"
                            contract_started_at = float(deployment["created_at"])
                            matched = True
                user_id = str(user["id"]) if user is not None else None
                request_id = f"wdr-{uuid.uuid4()}"
                duplicate = None
                if user_id:
                    duplicate = connection.execute(
                        """
                        SELECT id FROM consumer_withdrawal_requests
                        WHERE user_id = ? AND contract_reference = ?
                          AND status IN ('RECEIVED','UNDER_REVIEW','NEEDS_INFORMATION','APPROVED')
                        ORDER BY received_at ASC LIMIT 1
                        """,
                        (user_id, reference),
                    ).fetchone()
                period_expires = (
                    contract_started_at + period_days * 86400
                    if contract_started_at is not None
                    else None
                )
                connection.execute(
                    """
                    INSERT INTO consumer_withdrawal_requests(
                        id, user_id, contact_email_hash, consumer_name,
                        contract_type, contract_reference, service_description,
                        request_source, request_reason, submission_key,
                        contract_matched, contract_started_at, received_at,
                        period_expires_at, status, duplicate_of, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                              'RECEIVED', ?, ?, ?)
                    """,
                    (
                        request_id,
                        user_id,
                        email_hash,
                        name,
                        contract_type,
                        reference,
                        description,
                        "AUTHENTICATED" if auth_user_id else "ONLINE",
                        reason,
                        submission_key,
                        1 if matched else 0,
                        contract_started_at,
                        now,
                        period_expires,
                        duplicate["id"] if duplicate is not None else None,
                        now,
                        now,
                    ),
                )
                receipt_reference = (
                    "WDR-"
                    + datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y%m%d")
                    + "-"
                    + secrets.token_hex(4).upper()
                )
                receipt_payload = {
                    "receipt_reference": receipt_reference,
                    "request_id": request_id,
                    "received_at": self._iso(now),
                    "contract_reference": reference,
                    "service_description": description,
                    "status": "RECEIVED",
                    "confirmation": (
                        "Coresome received your withdrawal request. This receipt "
                        "records receipt; it does not decide identity, the "
                        "applicable period or any proportionate deduction."
                    ),
                    "next_steps": (
                        "Coresome will review the covered contract and any service "
                        "supplied. A mandatory refund or correction is handled "
                        "separately from promotional credit."
                    ),
                }
                receipt_json = self._json(receipt_payload)
                connection.execute(
                    """
                    INSERT INTO consumer_withdrawal_receipts(
                        id, request_id, receipt_reference, receipt_json,
                        content_sha256, issued_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"wreceipt-{uuid.uuid4()}",
                        request_id,
                        receipt_reference,
                        receipt_json,
                        self._sha(receipt_json),
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO consumer_withdrawal_events(
                        request_id, event_type, actor_user_id, actor_role,
                        detail_json, created_at
                    ) VALUES (?, 'RECEIVED', ?, ?, ?, ?)
                    """,
                    (
                        request_id,
                        user_id,
                        "customer" if user_id else "public",
                        self._json({
                            "source": "AUTHENTICATED" if auth_user_id else "ONLINE",
                            "contract_matched": bool(matched),
                        }),
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "consumer.withdrawal_received",
                    actor_user_id=user_id,
                    actor_role="customer" if user_id else "public",
                    target_type="consumer_withdrawal",
                    target_id=request_id,
                    detail={"contract_matched": bool(matched), "source": "ONLINE"},
                    now=now,
                )
                row = self._connected_row(connection, "consumer_withdrawal_requests", request_id)
                return {
                    "accepted": True,
                    "request": self._withdrawal_public(row),
                    "receipt": receipt_payload,
                    "matched_user_id": user_id,
                    "idempotent_replay": False,
                }
        finally:
            connection.close()

    def list_withdrawals_for_user(self, user_id: str) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT r.*, p.receipt_reference, p.receipt_json
                FROM consumer_withdrawal_requests r
                LEFT JOIN consumer_withdrawal_receipts p ON p.request_id = r.id
                WHERE r.user_id = ? ORDER BY r.received_at DESC
                """,
                (user_id,),
            ).fetchall()
        finally:
            connection.close()
        return [
            self._withdrawal_public(row)
            | {
                "receipt_reference": row["receipt_reference"],
                "receipt": self._decode(row["receipt_json"], None),
            }
            for row in rows
        ]

    def admin_review_withdrawal(
        self,
        actor_user_id: str,
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        status = str(payload.get("status") or "").upper()
        if status not in {
            "UNDER_REVIEW",
            "NEEDS_INFORMATION",
            "APPROVED",
            "COMPLETED",
            "REJECTED",
        }:
            raise LegalOperationsError(400, "INVALID_STATUS", "Choose a valid withdrawal status")
        basis = str(payload.get("decision_basis") or "").strip()
        if status in {"APPROVED", "COMPLETED", "REJECTED"} and len(basis) < 8:
            raise LegalOperationsError(
                400,
                "DECISION_BASIS_REQUIRED",
                "Record the factual and legal basis for this decision",
            )
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "consumer_withdrawal_requests", request_id)
                if row is None:
                    raise LegalOperationsError(404, "WITHDRAWAL_NOT_FOUND", "Withdrawal request not found")
                if row["status"] in {"COMPLETED", "REJECTED"} and status != row["status"]:
                    raise LegalOperationsError(409, "WITHDRAWAL_FINAL", "This withdrawal request is final")
                connection.execute(
                    """
                    UPDATE consumer_withdrawal_requests
                    SET status = ?, decision_basis = CASE WHEN ? <> '' THEN ? ELSE decision_basis END,
                        effective_at = CASE WHEN ? IN ('APPROVED','COMPLETED') THEN COALESCE(effective_at, ?) ELSE effective_at END,
                        completed_at = CASE WHEN ? = 'COMPLETED' THEN ? ELSE completed_at END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (status, basis, basis, status, now, status, now, now, request_id),
                )
                connection.execute(
                    """
                    INSERT INTO consumer_withdrawal_events(
                        request_id, event_type, actor_user_id, actor_role,
                        detail_json, created_at
                    ) VALUES (?, ?, ?, 'admin', ?, ?)
                    """,
                    (request_id, status, actor_user_id, self._json({"decision_basis": basis[:500]}), now),
                )
                case = connection.execute(
                    "SELECT id FROM compensation_cases WHERE withdrawal_request_id = ?",
                    (request_id,),
                ).fetchone()
                if (
                    status == "APPROVED"
                    and row["user_id"] is not None
                    and case is None
                ):
                    case_id = f"case-{uuid.uuid4()}"
                    connection.execute(
                        """
                        INSERT INTO compensation_cases(
                            id, user_id, case_type, status, withdrawal_request_id,
                            summary, requested_remedy, decision_basis,
                            reviewer_user_id, created_at, updated_at
                        ) VALUES (?, ?, 'WITHDRAWAL', 'UNDER_REVIEW', ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            case_id,
                            row["user_id"],
                            request_id,
                            f"Statutory withdrawal for {row['service_description']}",
                            "Apply mandatory withdrawal remedy without promotional substitution",
                            basis,
                            actor_user_id,
                            now,
                            now,
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO compensation_case_events(
                            case_id, event_type, actor_user_id, actor_role,
                            detail_json, created_at
                        ) VALUES (?, 'CASE_CREATED_FROM_WITHDRAWAL', ?, 'admin', ?, ?)
                        """,
                        (case_id, actor_user_id, self._json({"withdrawal_request_id": request_id}), now),
                    )
                self._audit(
                    connection,
                    "admin.withdrawal_reviewed",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="consumer_withdrawal",
                    target_id=request_id,
                    detail={"status": status},
                    now=now,
                )
                current = self._connected_row(connection, "consumer_withdrawal_requests", request_id)
                return self._withdrawal_public(current)
        finally:
            connection.close()

    # ------------------------------------------------------------------
    # Account closure, privacy requests and legal holds
    # ------------------------------------------------------------------

    def _active_deployment_count(self, connection: Any, user_id: str) -> int:
        placeholders = ",".join("?" for _ in ACTIVE_DEPLOYMENT_STATUSES)
        row = connection.execute(
            f"""
            SELECT count(*) AS count FROM deployments
            WHERE user_id = ? AND status IN ({placeholders})
            """,
            (user_id, *sorted(ACTIVE_DEPLOYMENT_STATUSES)),
        ).fetchone()
        return int(row["count"] or 0)

    def _closure_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "status": row["status"],
            "reason": row["reason"],
            "active_instance_count": int(row["active_instance_count"]),
            "decision_note": row["decision_note"],
            "created_at": self._iso(row["created_at"]),
            "reviewed_at": self._iso(row["reviewed_at"]),
            "completed_at": self._iso(row["completed_at"]),
        }

    def create_closure_request(
        self,
        user_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if payload.get("confirm_closure") is not True:
            raise LegalOperationsError(
                400,
                "CLOSURE_CONFIRMATION_REQUIRED",
                "Confirm the account closure request explicitly",
            )
        if payload.get("acknowledge_access_loss") is not True:
            raise LegalOperationsError(
                400,
                "CLOSURE_ACK_REQUIRED",
                "Acknowledge that the account will no longer be accessible",
            )
        reason = str(payload.get("reason") or "").strip()[:1000]
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                user = connection.execute(
                    "SELECT id FROM users WHERE id = ? AND closed_at IS NULL",
                    (user_id,),
                ).fetchone()
                if user is None:
                    raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Active account not found")
                existing = connection.execute(
                    """
                    SELECT * FROM account_closure_requests
                    WHERE user_id = ? AND status IN (
                        'REQUESTED','UNDER_REVIEW','BLOCKED_ACTIVE_RESOURCES',
                        'BLOCKED_LEGAL_HOLD','APPROVED'
                    ) ORDER BY created_at DESC LIMIT 1
                    """,
                    (user_id,),
                ).fetchone()
                if existing is not None:
                    return self._closure_public(existing)
                active_count = self._active_deployment_count(connection, user_id)
                status = "BLOCKED_ACTIVE_RESOURCES" if active_count else "REQUESTED"
                request_id = f"closure-{uuid.uuid4()}"
                connection.execute(
                    """
                    INSERT INTO account_closure_requests(
                        id, user_id, status, reason, active_instance_count,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (request_id, user_id, status, reason, active_count, now, now),
                )
                connection.execute(
                    """
                    INSERT INTO account_closure_events(
                        request_id, event_type, actor_user_id, actor_role,
                        detail_json, created_at
                    ) VALUES (?, 'REQUESTED', ?, 'customer', ?, ?)
                    """,
                    (
                        request_id,
                        user_id,
                        self._json({"active_instance_count": active_count}),
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "account.closure_requested",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="account_closure",
                    target_id=request_id,
                    detail={"active_instance_count": active_count},
                    now=now,
                )
                row = self._connected_row(connection, "account_closure_requests", request_id)
                return self._closure_public(row)
        finally:
            connection.close()

    def cancel_closure_request(self, user_id: str, request_id: str) -> dict[str, Any]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "account_closure_requests", request_id)
                if row is None or str(row["user_id"]) != user_id:
                    raise LegalOperationsError(404, "CLOSURE_NOT_FOUND", "Closure request not found")
                if row["status"] not in {
                    "REQUESTED",
                    "UNDER_REVIEW",
                    "BLOCKED_ACTIVE_RESOURCES",
                    "BLOCKED_LEGAL_HOLD",
                    "APPROVED",
                }:
                    raise LegalOperationsError(409, "CLOSURE_FINAL", "This closure request can no longer be cancelled")
                connection.execute(
                    "UPDATE account_closure_requests SET status = 'CANCELLED', updated_at = ? WHERE id = ?",
                    (now, request_id),
                )
                connection.execute(
                    """
                    INSERT INTO account_closure_events(
                        request_id, event_type, actor_user_id, actor_role,
                        detail_json, created_at
                    ) VALUES (?, 'CANCELLED', ?, 'customer', '{}', ?)
                    """,
                    (request_id, user_id, now),
                )
                current = self._connected_row(connection, "account_closure_requests", request_id)
                return self._closure_public(current)
        finally:
            connection.close()

    def _revoke_account_access(self, connection: Any, user_id: str, now: float, reason: str) -> dict[str, int]:
        sessions = connection.execute(
            """
            UPDATE sessions SET revoked_at = ?
            WHERE user_id = ? AND revoked_at IS NULL
            """,
            (now, user_id),
        ).rowcount
        workspace = connection.execute(
            """
            UPDATE workspace_sessions SET state = 'REVOKED', revoked_at = ?, revoke_reason = ?
            WHERE user_id = ? AND state = 'ACTIVE'
            """,
            (now, reason[:120], user_id),
        ).rowcount
        tokens = connection.execute(
            "DELETE FROM account_tokens WHERE user_id = ?", (user_id,)
        ).rowcount
        ssh_keys = connection.execute(
            """
            DELETE FROM ssh_keys
            WHERE user_id = ? AND id NOT IN (
                SELECT ssh_key_id FROM deployments WHERE user_id = ?
            )
            """,
            (user_id, user_id),
        ).rowcount
        ssh_keys_redacted = connection.execute(
            """
            UPDATE ssh_keys
            SET name = 'Retained deleted-account key',
                public_key = 'deleted:' || id,
                fingerprint = 'DELETED:' || id,
                last_used_at = NULL
            WHERE user_id = ?
            """,
            (user_id,),
        ).rowcount
        return {
            "sessions_revoked": int(sessions),
            "workspace_sessions_revoked": int(workspace),
            "account_tokens_deleted": int(tokens),
            "ssh_keys_deleted": int(ssh_keys),
            "ssh_keys_redacted_for_retained_deployment_history": int(
                ssh_keys_redacted
            ),
        }

    def admin_update_closure(
        self,
        actor_user_id: str,
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        action = str(payload.get("action") or "").upper()
        if action not in {"REVIEW", "APPROVE", "REJECT", "COMPLETE"}:
            raise LegalOperationsError(400, "INVALID_ACTION", "Choose a valid closure action")
        note = str(payload.get("decision_note") or "").strip()
        if action in {"APPROVE", "REJECT", "COMPLETE"} and len(note) < 8:
            raise LegalOperationsError(400, "DECISION_NOTE_REQUIRED", "Record the closure decision basis")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "account_closure_requests", request_id)
                if row is None:
                    raise LegalOperationsError(404, "CLOSURE_NOT_FOUND", "Closure request not found")
                if row["status"] in {"COMPLETED", "CANCELLED", "REJECTED"}:
                    raise LegalOperationsError(409, "CLOSURE_FINAL", "This closure request is final")
                user_id = str(row["user_id"])
                active_count = self._active_deployment_count(connection, user_id)
                if action in {"APPROVE", "COMPLETE"} and active_count:
                    connection.execute(
                        """
                        UPDATE account_closure_requests
                        SET status = 'BLOCKED_ACTIVE_RESOURCES', active_instance_count = ?,
                            decision_note = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (active_count, note, actor_user_id, now, now, request_id),
                    )
                    connection.execute(
                        """
                        INSERT INTO account_closure_events(
                            request_id, event_type, actor_user_id, actor_role,
                            detail_json, created_at
                        ) VALUES (?, 'BLOCKED_ACTIVE_RESOURCES', ?, 'admin', ?, ?)
                        """,
                        (request_id, actor_user_id, self._json({"active_instance_count": active_count}), now),
                    )
                    current = self._connected_row(connection, "account_closure_requests", request_id)
                    return self._closure_public(current)
                if action == "COMPLETE":
                    hold = connection.execute(
                        """
                        SELECT id FROM legal_holds
                        WHERE user_id = ? AND status = 'ACTIVE' AND scope_type = 'ACCOUNT'
                          AND classification IN ('LITIGATION','AUTHORITY','SECURITY')
                        LIMIT 1
                        """,
                        (user_id,),
                    ).fetchone()
                    if hold is not None:
                        raise LegalOperationsError(
                            409,
                            "ACCOUNT_HOLD_ACTIVE",
                            "Resolve the active account security, litigation or authority hold before closing the account",
                        )
                    cleanup = self._revoke_account_access(
                        connection, user_id, now, "account_closed"
                    )
                    connection.execute(
                        """
                        UPDATE users
                        SET status = 'SUSPENDED', closed_at = ?, closure_reason = ?,
                            suspended_at = COALESCE(suspended_at, ?),
                            suspension_reason = 'Account closed by verified request',
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now, note[:500], now, now, user_id),
                    )
                    connection.execute(
                        """
                        UPDATE account_closure_requests
                        SET status = 'COMPLETED', active_instance_count = 0,
                            decision_note = ?, reviewed_by = ?, reviewed_at = ?,
                            completed_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (note, actor_user_id, now, now, now, request_id),
                    )
                    event_type = "COMPLETED"
                    detail = cleanup
                else:
                    new_status = {"REVIEW": "UNDER_REVIEW", "APPROVE": "APPROVED", "REJECT": "REJECTED"}[action]
                    connection.execute(
                        """
                        UPDATE account_closure_requests
                        SET status = ?, active_instance_count = ?, decision_note = ?,
                            reviewed_by = ?, reviewed_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (new_status, active_count, note, actor_user_id, now, now, request_id),
                    )
                    event_type = new_status
                    detail = {"decision_note": note[:500]}
                connection.execute(
                    """
                    INSERT INTO account_closure_events(
                        request_id, event_type, actor_user_id, actor_role,
                        detail_json, created_at
                    ) VALUES (?, ?, ?, 'admin', ?, ?)
                    """,
                    (request_id, event_type, actor_user_id, self._json(detail), now),
                )
                self._audit(
                    connection,
                    "admin.account_closure_updated",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="account_closure",
                    target_id=request_id,
                    detail={"action": action, **detail},
                    now=now,
                )
                current = self._connected_row(connection, "account_closure_requests", request_id)
                return self._closure_public(current)
        finally:
            connection.close()

    def list_closures_for_user(self, user_id: str) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM account_closure_requests WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        finally:
            connection.close()
        return [self._closure_public(row) for row in rows]

    def _privacy_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "request_type": row["request_type"],
            "status": row["status"],
            "received_at": self._iso(row["received_at"]),
            "due_at": self._iso(row["due_at"]),
            "extended_until": self._iso(row["extended_until"]),
            "response_summary": row["response_summary"],
            "completed_at": self._iso(row["completed_at"]),
        }

    def _privacy_event(
        self,
        connection: Any,
        request_id: str,
        event_type: str,
        *,
        actor_user_id: str | None,
        actor_role: str,
        detail: dict[str, Any] | None = None,
        now: float,
    ) -> None:
        connection.execute(
            """
            INSERT INTO privacy_request_events(
                request_id, event_type, actor_user_id, actor_role,
                detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (request_id, event_type, actor_user_id, actor_role, self._json(detail or {}), now),
        )

    def _export_snapshot(self, connection: Any, user_id: str) -> dict[str, Any]:
        def rows(sql: str, parameters: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

        user = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Account not found")
        safe_user = {
            "id": user["id"],
            "email": user["email"],
            "display_name": user["display_name"],
            "role": user["role"],
            "status": user["status"],
            "email_verified": bool(user["email_verified"]),
            "theme_preference": user["theme_preference"],
            "created_at": self._iso(user["created_at"]),
            "updated_at": self._iso(user["updated_at"]),
            "approved_at": self._iso(user["approved_at"]),
            "closed_at": self._iso(user["closed_at"]),
        }
        profiles = rows(
            "SELECT * FROM billing_profiles WHERE user_id = ? ORDER BY created_at",
            (user_id,),
        )
        orders = rows(
            """
            SELECT id, billing_profile_id, merchant_reference, requested_credit_minor,
                   checkout_currency, checkout_subtotal_minor, checkout_tax_minor,
                   checkout_total_minor, tax_treatment, tax_rate_basis_points,
                   reverse_charge, fx_rate_decimal, fx_publication_date,
                   terms_version, terms_accepted_at, privacy_version,
                   privacy_acknowledged_at, status, created_at, completed_at
            FROM payment_orders WHERE user_id = ? ORDER BY created_at
            """,
            (user_id,),
        )
        ledger = rows(
            """
            SELECT id, entry_type, amount_units, balance_after_units, reference_type,
                   reference_id, description, created_at
            FROM real_credit_ledger WHERE user_id = ? ORDER BY created_at
            """,
            (user_id,),
        )
        referrals = rows(
            "SELECT id, campaign_id, initial_units, expires_at, created_at FROM promotional_credit_grants WHERE user_id = ?",
            (user_id,),
        )
        promotional_ledger = rows(
            """
            SELECT id, grant_id, entry_type, amount_units, balance_after_units,
                   reference_type, reference_id, description, created_at
            FROM promotional_credit_ledger WHERE user_id = ? ORDER BY created_at
            """,
            (user_id,),
        )
        invoices = rows(
            """
            SELECT i.id, i.payment_order_id, i.provider, i.series,
                   i.external_number, i.status, i.currency, i.subtotal_minor,
                   i.tax_minor, i.total_minor, i.tax_treatment, i.issued_at,
                   i.created_at
            FROM invoice_records i
            JOIN payment_orders o ON o.id = i.payment_order_id
            WHERE o.user_id = ? ORDER BY i.created_at
            """,
            (user_id,),
        )
        refunds = rows(
            """
            SELECT r.id, r.payment_order_id, r.amount_minor, r.currency,
                   r.status, r.reason, r.created_at, r.updated_at
            FROM payment_refunds r
            JOIN payment_orders o ON o.id = r.payment_order_id
            WHERE o.user_id = ? ORDER BY r.created_at
            """,
            (user_id,),
        )
        disputes = rows(
            """
            SELECT d.id, d.payment_order_id, d.amount_minor, d.currency,
                   d.status, d.reason, d.created_at, d.updated_at
            FROM payment_disputes d
            JOIN payment_orders o ON o.id = d.payment_order_id
            WHERE o.user_id = ? ORDER BY d.created_at
            """,
            (user_id,),
        )
        support = rows(
            """
            SELECT t.id, t.deployment_id, t.subject, t.category, t.status,
                   t.created_at, t.updated_at
            FROM support_tickets t WHERE t.user_id = ? ORDER BY t.created_at
            """,
            (user_id,),
        )
        ticket_ids = [str(item["id"]) for item in support]
        messages: list[dict[str, Any]] = []
        if ticket_ids:
            placeholders = ",".join("?" for _ in ticket_ids)
            messages = rows(
                f"""
                SELECT id, ticket_id, author_role, body, created_at
                FROM support_messages WHERE ticket_id IN ({placeholders})
                ORDER BY created_at
                """,
                tuple(ticket_ids),
            )
        audit = rows(
            """
            SELECT action, target_type, target_id, outcome, detail_json, created_at
            FROM audit_events WHERE actor_user_id = ? OR (
                target_type = 'account' AND target_id = ?
            ) ORDER BY created_at
            """,
            (user_id, user_id),
        )
        return {
            "schema": "coresome-personal-data-export-v1",
            "generated_at": self._iso(self._now()),
            "controller": {
                "name": self.config.get("legal_company", {}).get("legal_name")
                or "ZECE LA GRILE S.R.L.",
                "tax_id": self.config.get("legal_company", {}).get("tax_id")
                or "53193948",
            },
            "notice": (
                "This export covers Coresome controller records. Customer "
                "Workspace contents are exported separately from the Files tool. "
                "Passwords, session secrets and private SSH keys are never included."
            ),
            "account": safe_user,
            "billing_profiles": profiles,
            "payment_orders": orders,
            "paid_credit_ledger": ledger,
            "promotional_grants": referrals,
            "promotional_credit_ledger": promotional_ledger,
            "invoices": invoices,
            "payment_refunds": refunds,
            "payment_disputes": disputes,
            "support_tickets": support,
            "support_messages": messages,
            "account_audit_events": audit,
            "legal_acceptances": self.list_acceptances_for_user(user_id),
            "immediate_performance_consents": self._list_immediate_consents(connection, user_id),
            "withdrawal_requests": rows(
                "SELECT * FROM consumer_withdrawal_requests WHERE user_id = ? ORDER BY received_at",
                (user_id,),
            ),
            "account_closure_requests": rows(
                "SELECT * FROM account_closure_requests WHERE user_id = ? ORDER BY created_at",
                (user_id,),
            ),
            "privacy_requests": rows(
                "SELECT * FROM privacy_requests WHERE user_id = ? ORDER BY received_at",
                (user_id,),
            ),
        }

    def _list_immediate_consents(self, connection: Any, user_id: str) -> list[dict[str, Any]]:
        rows = connection.execute(
            "SELECT * FROM immediate_performance_consents WHERE user_id = ? ORDER BY granted_at DESC",
            (user_id,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "contract_reference": row["contract_reference"],
                "service_type": row["service_type"],
                "consent_version": row["consent_version"],
                "statement": row["statement"],
                "statement_sha256": row["statement_sha256"],
                "granted_at": self._iso(row["granted_at"]),
            }
            for row in rows
        ]

    def _create_export_artifact(
        self, connection: Any, request_id: str, user_id: str, now: float
    ) -> Any:
        payload = self._export_snapshot(connection, user_id)
        payload_json = self._json(payload)
        ttl_days = max(1, min(int(self.legal_config.get("privacy_export_ttl_days", 7)), 30))
        artifact_id = f"pexport-{uuid.uuid4()}"
        connection.execute(
            """
            INSERT INTO privacy_export_artifacts(
                id, request_id, user_id, payload_json, content_sha256,
                created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                artifact_id,
                request_id,
                user_id,
                payload_json,
                self._sha(payload_json),
                now,
                now + ttl_days * 86400,
            ),
        )
        return connection.execute(
            "SELECT * FROM privacy_export_artifacts WHERE id = ?", (artifact_id,)
        ).fetchone()

    def create_privacy_request(
        self, user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        request_type = str(payload.get("request_type") or "").upper()
        if request_type not in {
            "ACCESS",
            "EXPORT",
            "DELETION",
            "ERASURE",
            "RECTIFICATION",
            "RESTRICTION",
            "OBJECTION",
        }:
            raise LegalOperationsError(400, "INVALID_REQUEST_TYPE", "Choose a valid privacy request type")
        details = payload.get("details")
        if details is not None and not isinstance(details, (str, dict, list)):
            raise LegalOperationsError(400, "INVALID_DETAILS", "Privacy request details are invalid")
        if isinstance(details, str) and len(details) > 5000:
            raise LegalOperationsError(400, "DETAILS_TOO_LONG", "Privacy request details are too long")
        normalized_details = details if isinstance(details, dict) else {"description": str(details or "")[:5000]}
        now = self._now()
        due_days = max(1, min(int(self.legal_config.get("privacy_request_due_days", 30)), 30))
        request_id = f"priv-{uuid.uuid4()}"
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                user = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
                if user is None:
                    raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                active_count = self._active_deployment_count(connection, user_id)
                if request_type in {"DELETION", "ERASURE"} and active_count:
                    status = "BLOCKED_ACTIVE_RESOURCES"
                elif request_type in {"EXPORT", "ACCESS"}:
                    status = "IN_PROGRESS"
                else:
                    status = "RECEIVED"
                connection.execute(
                    """
                    INSERT INTO privacy_requests(
                        id, user_id, request_type, status, details_json,
                        received_at, due_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        request_id,
                        user_id,
                        request_type,
                        status,
                        self._json(normalized_details),
                        now,
                        now + due_days * 86400,
                        now,
                    ),
                )
                self._privacy_event(
                    connection,
                    request_id,
                    "RECEIVED",
                    actor_user_id=user_id,
                    actor_role="customer",
                    detail={"request_type": request_type, "active_instance_count": active_count},
                    now=now,
                )
                artifact_meta = None
                if request_type in {"EXPORT", "ACCESS"}:
                    artifact = self._create_export_artifact(connection, request_id, user_id, now)
                    connection.execute(
                        """
                        UPDATE privacy_requests
                        SET status = 'COMPLETED', response_summary = ?,
                            outcome_json = ?, completed_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            "Personal-data export generated as a temporary authenticated download.",
                            self._json({"artifact_id": artifact["id"], "expires_at": self._iso(artifact["expires_at"])}),
                            now,
                            now,
                            request_id,
                        ),
                    )
                    self._privacy_event(
                        connection,
                        request_id,
                        "EXPORT_GENERATED",
                        actor_user_id=user_id,
                        actor_role="system",
                        detail={"artifact_id": artifact["id"]},
                        now=now,
                    )
                    artifact_meta = {
                        "id": artifact["id"],
                        "content_sha256": artifact["content_sha256"],
                        "expires_at": self._iso(artifact["expires_at"]),
                        "download_available": True,
                    }
                self._audit(
                    connection,
                    "privacy.request_created",
                    actor_user_id=user_id,
                    actor_role="customer",
                    target_type="privacy_request",
                    target_id=request_id,
                    detail={"request_type": request_type},
                    now=now,
                )
                row = self._connected_row(connection, "privacy_requests", request_id)
                return self._privacy_public(row) | {"artifact": artifact_meta}
        finally:
            connection.close()

    def privacy_export_download(
        self, user_id: str, artifact_id: str
    ) -> tuple[bytes, str]:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "privacy_export_artifacts", artifact_id)
                if row is None or str(row["user_id"]) != user_id:
                    raise LegalOperationsError(404, "EXPORT_NOT_FOUND", "Export not found")
                if float(row["expires_at"]) <= now:
                    raise LegalOperationsError(410, "EXPORT_EXPIRED", "This export has expired; request a new one")
                connection.execute(
                    """
                    INSERT INTO privacy_export_downloads(artifact_id, user_id, downloaded_at)
                    VALUES (?, ?, ?)
                    """,
                    (artifact_id, user_id, now),
                )
                return str(row["payload_json"]).encode("utf-8"), f"coresome-personal-data-{artifact_id}.json"
        finally:
            connection.close()

    def _active_blocking_holds(self, connection: Any, user_id: str) -> list[Any]:
        return connection.execute(
            """
            SELECT * FROM legal_holds
            WHERE user_id = ? AND status = 'ACTIVE' AND (
                scope_type = 'ACCOUNT'
                OR classification IN ('SECURITY','LITIGATION','AUTHORITY')
            ) ORDER BY created_at
            """,
            (user_id,),
        ).fetchall()

    def _erase_account_records(
        self, connection: Any, user_id: str, reason: str, now: float
    ) -> dict[str, Any]:
        user = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Account not found")
        holds = self._active_blocking_holds(connection, user_id)
        if holds:
            raise LegalOperationsError(
                409,
                "LEGAL_HOLD_ACTIVE",
                "An active security, litigation or authority hold prevents erasure of the account identity",
                details={"hold_ids": [row["id"] for row in holds]},
            )
        open_tickets = connection.execute(
            """
            SELECT count(*) AS count FROM support_tickets
            WHERE user_id = ? AND status NOT IN ('RESOLVED','CLOSED')
            """,
            (user_id,),
        ).fetchone()["count"]
        if int(open_tickets):
            raise LegalOperationsError(
                409,
                "OPEN_SUPPORT_RECORDS",
                "Resolve open support tickets before completing account erasure",
            )
        cleanup = self._revoke_account_access(connection, user_id, now, "privacy_erasure")
        support_deleted = connection.execute(
            "DELETE FROM support_tickets WHERE user_id = ?", (user_id,)
        ).rowcount
        profiles_redacted = connection.execute(
            """
            UPDATE billing_profiles
            SET full_name = 'Deleted account', legal_company_name = NULL,
                billing_email = ?, region = '', city = '', postal_code = '',
                address_line1 = 'Deleted', address_line2 = '', tax_id = NULL,
                vat_id = NULL, trade_registry_number = NULL, updated_at = ?
            WHERE user_id = ?
            """,
            (f"deleted+{token_hash(user_id)[:16]}@invalid.coresome", now, user_id),
        ).rowcount
        pending_cancelled = connection.execute(
            """
            UPDATE transactional_email_outbox
            SET status = 'CANCELLED', recipient_email = ?, variables_json = '{}',
                subject = 'Cancelled after account erasure', updated_at = ?
            WHERE user_id = ? AND status IN ('PENDING_CREDENTIALS','QUEUED')
            """,
            (f"deleted+{token_hash(user_id)[:16]}@invalid.coresome", now, user_id),
        ).rowcount
        terminal_redacted = connection.execute(
            """
            UPDATE transactional_email_outbox
            SET recipient_email = ?, variables_json = '{}', updated_at = ?
            WHERE user_id = ?
            """,
            (f"deleted+{token_hash(user_id)[:16]}@invalid.coresome", now, user_id),
        ).rowcount
        connection.execute(
            """
            UPDATE users
            SET email = ?, display_name = 'Deleted account', password_hash = '!closed!',
                status = 'SUSPENDED', email_verified = 0, failed_login_count = 0,
                login_locked_until = ?, suspended_at = COALESCE(suspended_at, ?),
                suspension_reason = ?, closed_at = COALESCE(closed_at, ?),
                closure_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                f"deleted+{token_hash(user_id)[:16]}@invalid.coresome",
                now,
                now,
                reason[:500],
                now,
                reason[:500],
                now,
                user_id,
            ),
        )
        return {
            **cleanup,
            "support_tickets_deleted": int(support_deleted),
            "billing_profiles_redacted": int(profiles_redacted),
            "pending_email_records_cancelled": int(pending_cancelled),
            "terminal_email_records_redacted": int(terminal_redacted),
            "retained_categories": [
                "payment orders, invoices and tax corrections for statutory periods",
                "credit ledger, refunds, chargebacks and financial audit",
                "legal acceptances, withdrawals, privacy requests and closure evidence",
                "security and incident audit records and active legal holds",
            ],
            "external_cleanup_required": [
                "Purelymail mailbox copies require operator deletion after support-lawful review",
                "SmartBill and Revolut statutory financial records remain retained",
            ],
        }

    def admin_update_privacy_request(
        self,
        actor_user_id: str,
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        action = str(payload.get("action") or "").upper()
        if action not in {"START", "EXTEND", "COMPLETE", "PARTIAL", "REJECT", "CANCEL", "EXECUTE_ERASURE"}:
            raise LegalOperationsError(400, "INVALID_ACTION", "Choose a valid privacy action")
        note = str(payload.get("response_summary") or "").strip()
        if action in {"COMPLETE", "PARTIAL", "REJECT", "EXECUTE_ERASURE"} and len(note) < 8:
            raise LegalOperationsError(400, "RESPONSE_SUMMARY_REQUIRED", "Record a clear response summary")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "privacy_requests", request_id)
                if row is None:
                    raise LegalOperationsError(404, "PRIVACY_REQUEST_NOT_FOUND", "Privacy request not found")
                if row["status"] in {"COMPLETED", "PARTIALLY_COMPLETED", "REJECTED", "CANCELLED"}:
                    raise LegalOperationsError(409, "PRIVACY_REQUEST_FINAL", "This privacy request is final")
                user_id = str(row["user_id"])
                outcome = self._decode(row["outcome_json"], {})
                new_status = str(row["status"])
                extended_until = row["extended_until"]
                completed_at = row["completed_at"]
                if action == "START":
                    new_status = "IN_PROGRESS"
                elif action == "EXTEND":
                    reason = str(payload.get("extension_reason") or "").strip()
                    if len(reason) < 8:
                        raise LegalOperationsError(400, "EXTENSION_REASON_REQUIRED", "Explain why the statutory response period is extended")
                    maximum = float(row["received_at"]) + 90 * 86400
                    requested = payload.get("extended_until")
                    try:
                        target = float(requested) if requested is not None else min(maximum, max(now, float(row["due_at"])) + 60 * 86400)
                    except (TypeError, ValueError) as error:
                        raise LegalOperationsError(400, "INVALID_EXTENSION", "Extension deadline is invalid") from error
                    if target <= now or target > maximum:
                        raise LegalOperationsError(400, "EXTENSION_OUT_OF_RANGE", "Extension must be within the applicable two-month window")
                    extended_until = target
                    outcome["extension_reason"] = reason
                    outcome["original_due_at"] = self._iso(row["due_at"])
                    new_status = "IN_PROGRESS"
                elif action in {"COMPLETE", "REJECT", "CANCEL"}:
                    new_status = {"COMPLETE": "COMPLETED", "REJECT": "REJECTED", "CANCEL": "CANCELLED"}[action]
                    completed_at = now
                elif action == "PARTIAL":
                    new_status = "PARTIALLY_COMPLETED"
                    completed_at = now
                elif action == "EXECUTE_ERASURE":
                    if not {str(row["request_type"]).upper()} & {"DELETION", "ERASURE"}:
                        raise LegalOperationsError(409, "NOT_A_DELETION_REQUEST", "This request is not for deletion or erasure")
                    active_count = self._active_deployment_count(connection, user_id)
                    if active_count:
                        connection.execute(
                            "UPDATE privacy_requests SET status = 'BLOCKED_ACTIVE_RESOURCES', response_summary = ?, updated_at = ? WHERE id = ?",
                            (f"Terminate the remaining {active_count} instance(s) before account erasure.", now, request_id),
                        )
                        self._privacy_event(
                            connection, request_id, "BLOCKED_ACTIVE_RESOURCES",
                            actor_user_id=actor_user_id, actor_role="admin",
                            detail={"active_instance_count": active_count}, now=now,
                        )
                        current = self._connected_row(connection, "privacy_requests", request_id)
                        return self._privacy_public(current)
                    holds = self._active_blocking_holds(connection, user_id)
                    if holds:
                        connection.execute(
                            "UPDATE privacy_requests SET status = 'BLOCKED_LEGAL_HOLD', response_summary = ?, updated_at = ? WHERE id = ?",
                            ("An active security, litigation or authority hold must be reviewed before account erasure.", now, request_id),
                        )
                        self._privacy_event(
                            connection, request_id, "BLOCKED_LEGAL_HOLD",
                            actor_user_id=actor_user_id, actor_role="admin",
                            detail={"hold_ids": [item["id"] for item in holds]}, now=now,
                        )
                        current = self._connected_row(connection, "privacy_requests", request_id)
                        return self._privacy_public(current)
                    outcome = self._erase_account_records(
                        connection, user_id, note or "Verified privacy erasure request", now
                    )
                    new_status = "PARTIALLY_COMPLETED"
                    completed_at = now
                connection.execute(
                    """
                    UPDATE privacy_requests
                    SET status = ?, extended_until = ?, response_summary = CASE
                            WHEN ? <> '' THEN ? ELSE response_summary END,
                        outcome_json = ?, completed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        new_status,
                        extended_until,
                        note,
                        note,
                        self._json(outcome),
                        completed_at,
                        now,
                        request_id,
                    ),
                )
                self._privacy_event(
                    connection,
                    request_id,
                    action,
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    detail={"status": new_status, "has_outcome": bool(outcome)},
                    now=now,
                )
                self._audit(
                    connection,
                    "admin.privacy_request_updated",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="privacy_request",
                    target_id=request_id,
                    detail={"action": action, "status": new_status},
                    now=now,
                )
                current = self._connected_row(connection, "privacy_requests", request_id)
                result = self._privacy_public(current)
                result["outcome"] = self._decode(current["outcome_json"], {})
                return result
        finally:
            connection.close()

    def list_privacy_requests_for_user(self, user_id: str) -> list[dict[str, Any]]:
        now = self._now()
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT r.*, a.id AS artifact_id, a.content_sha256 AS artifact_sha256,
                       a.expires_at AS artifact_expires_at
                FROM privacy_requests r
                LEFT JOIN privacy_export_artifacts a ON a.request_id = r.id
                WHERE r.user_id = ? ORDER BY r.received_at DESC
                """,
                (user_id,),
            ).fetchall()
        finally:
            connection.close()
        result = []
        for row in rows:
            item = self._privacy_public(row)
            item["export"] = (
                {
                    "artifact_id": row["artifact_id"],
                    "content_sha256": row["artifact_sha256"],
                    "expires_at": self._iso(row["artifact_expires_at"]),
                    "download_available": bool(row["artifact_id"] and float(row["artifact_expires_at"]) > now),
                }
                if row["artifact_id"]
                else None
            )
            result.append(item)
        return result

    def account_legal_overview(self, user_id: str) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            consents = self._list_immediate_consents(connection, user_id)
            active_hold_count = connection.execute(
                "SELECT count(*) AS count FROM legal_holds WHERE user_id = ? AND status = 'ACTIVE'",
                (user_id,),
            ).fetchone()["count"]
        finally:
            connection.close()
        return {
            "catalog": self.public_catalog(),
            "reacceptance": self.reacceptance_requirements(user_id),
            "acceptances": self.list_acceptances_for_user(user_id),
            "immediate_performance_consents": consents,
            "withdrawal_requests": self.list_withdrawals_for_user(user_id),
            "closure_requests": self.list_closures_for_user(user_id),
            "privacy_requests": self.list_privacy_requests_for_user(user_id),
            "legal_hold_active": bool(active_hold_count),
            "retention": {
                "workspace": "Customer Workspaces persist across Stop and are deleted by explicit permanent Terminate.",
                "automatic_non_payment_deletion": False,
            },
        }

    def admin_create_hold(
        self, actor_user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        user_id = str(payload.get("user_id") or "").strip()
        scope_type = str(payload.get("scope_type") or "").upper()
        classification = str(payload.get("classification") or "").upper()
        reason = str(payload.get("reason") or "").strip()
        data_category = str(payload.get("data_category") or "").strip().upper()
        if scope_type not in {"ACCOUNT", "DATA_CATEGORY"}:
            raise LegalOperationsError(400, "INVALID_HOLD_SCOPE", "Choose ACCOUNT or DATA_CATEGORY")
        if classification not in {"FINANCIAL", "SECURITY", "LITIGATION", "AUTHORITY", "TAX", "LEGAL_CLAIM"}:
            raise LegalOperationsError(400, "INVALID_HOLD_CLASSIFICATION", "Choose a valid hold classification")
        if scope_type == "DATA_CATEGORY" and not data_category:
            raise LegalOperationsError(400, "HOLD_CATEGORY_REQUIRED", "Name the held data category")
        if len(reason) < 8 or len(reason) > 2000:
            raise LegalOperationsError(400, "HOLD_REASON_REQUIRED", "Record a specific legal hold reason")
        try:
            review_at = float(payload.get("review_at"))
        except (TypeError, ValueError) as error:
            raise LegalOperationsError(400, "HOLD_REVIEW_REQUIRED", "Set the next review timestamp") from error
        now = self._now()
        if review_at <= now or review_at > now + 90 * 86400:
            raise LegalOperationsError(400, "HOLD_REVIEW_OUT_OF_RANGE", "Review the hold within the next 90 days")
        hold_id = f"hold-{uuid.uuid4()}"
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                if user_id:
                    user = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
                    if user is None:
                        raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                connection.execute(
                    """
                    INSERT INTO legal_holds(
                        id, user_id, scope_type, data_category, classification,
                        reason, authority_reference, evidence_reference, status,
                        created_by, created_at, review_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?)
                    """,
                    (
                        hold_id,
                        user_id or None,
                        scope_type,
                        data_category,
                        classification,
                        reason,
                        str(payload.get("authority_reference") or "").strip()[:500],
                        str(payload.get("evidence_reference") or "").strip()[:500],
                        actor_user_id,
                        now,
                        review_at,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO legal_hold_events(hold_id, event_type, actor_user_id, detail_json, created_at)
                    VALUES (?, 'CREATED', ?, ?, ?)
                    """,
                    (hold_id, actor_user_id, self._json({"classification": classification, "scope_type": scope_type}), now),
                )
                self._audit(
                    connection,
                    "admin.legal_hold_created",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="legal_hold",
                    target_id=hold_id,
                    detail={"classification": classification, "scope_type": scope_type, "user_id": user_id or None},
                    now=now,
                )
                row = self._connected_row(connection, "legal_holds", hold_id)
                return self._hold_public(row)
        finally:
            connection.close()

    def _hold_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "scope_type": row["scope_type"],
            "data_category": row["data_category"],
            "classification": row["classification"],
            "reason": row["reason"],
            "authority_reference": row["authority_reference"],
            "evidence_reference": row["evidence_reference"],
            "status": row["status"],
            "created_at": self._iso(row["created_at"]),
            "review_at": self._iso(row["review_at"]),
            "released_at": self._iso(row["released_at"]),
            "release_reason": row["release_reason"],
        }

    def admin_release_hold(
        self, actor_user_id: str, hold_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        reason = str(payload.get("release_reason") or "").strip()
        if len(reason) < 8:
            raise LegalOperationsError(400, "RELEASE_REASON_REQUIRED", "Record why the legal hold may be released")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                row = self._connected_row(connection, "legal_holds", hold_id)
                if row is None:
                    raise LegalOperationsError(404, "HOLD_NOT_FOUND", "Legal hold not found")
                if row["status"] == "RELEASED":
                    return self._hold_public(row)
                connection.execute(
                    """
                    UPDATE legal_holds
                    SET status = 'RELEASED', released_by = ?, released_at = ?, release_reason = ?
                    WHERE id = ?
                    """,
                    (actor_user_id, now, reason[:1000], hold_id),
                )
                connection.execute(
                    """
                    INSERT INTO legal_hold_events(hold_id, event_type, actor_user_id, detail_json, created_at)
                    VALUES (?, 'RELEASED', ?, ?, ?)
                    """,
                    (hold_id, actor_user_id, self._json({"release_reason": reason[:500]}), now),
                )
                self._audit(
                    connection,
                    "admin.legal_hold_released",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="legal_hold",
                    target_id=hold_id,
                    detail={"release_reason": reason[:500]},
                    now=now,
                )
                current = self._connected_row(connection, "legal_holds", hold_id)
                return self._hold_public(current)
        finally:
            connection.close()

    # ------------------------------------------------------------------
    # Compensation cases and linked billing actions
    # ------------------------------------------------------------------

    @staticmethod
    def _case_public(row: Any, iso: Callable[[Any], str | None]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "case_type": row["case_type"],
            "status": row["status"],
            "incident_reference": row["incident_reference"],
            "deployment_id": row["deployment_id"],
            "withdrawal_request_id": row["withdrawal_request_id"],
            "affected_start_at": iso(row["affected_start_at"]),
            "affected_end_at": iso(row["affected_end_at"]),
            "summary": row["summary"],
            "evidence": json.loads(str(row["evidence_json"] or "{}")),
            "requested_remedy": row["requested_remedy"],
            "decision_basis": row["decision_basis"],
            "reviewer_user_id": row["reviewer_user_id"],
            "approver_user_id": row["approver_user_id"],
            "approved_at": iso(row["approved_at"]),
            "completed_at": iso(row["completed_at"]),
            "created_at": iso(row["created_at"]),
            "updated_at": iso(row["updated_at"]),
        }

    @staticmethod
    def _action_public(row: Any, iso: Callable[[Any], str | None]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "case_id": row["case_id"],
            "action_type": row["action_type"],
            "status": row["status"],
            "amount_units": row["amount_units"],
            "amount_minor": row["amount_minor"],
            "currency": row["currency"],
            "reference_type": row["reference_type"],
            "reference_id": row["reference_id"],
            "external_reference": row["external_reference"],
            "reason": row["reason"],
            "idempotency_key": row["idempotency_key"],
            "evidence": json.loads(str(row["evidence_json"] or "{}")),
            "outcome": json.loads(str(row["outcome_json"] or "{}")),
            "approved_by": row["approved_by"],
            "approved_at": iso(row["approved_at"]),
            "executed_by": row["executed_by"],
            "executed_at": iso(row["executed_at"]),
            "failed_at": iso(row["failed_at"]),
            "failure_reason": row["failure_reason"],
            "created_at": iso(row["created_at"]),
            "updated_at": iso(row["updated_at"]),
        }

    def _case_event(
        self,
        connection: Any,
        case_id: str,
        event_type: str,
        *,
        actor_user_id: str,
        detail: dict[str, Any] | None = None,
        action_id: str | None = None,
        now: float,
    ) -> None:
        connection.execute(
            """
            INSERT INTO compensation_case_events(
                case_id, action_id, event_type, actor_user_id, actor_role,
                detail_json, created_at
            ) VALUES (?, ?, ?, ?, 'admin', ?, ?)
            """,
            (case_id, action_id, event_type, actor_user_id, self._json(detail or {}), now),
        )

    def create_compensation_case(
        self, actor_user_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        user_id = str(payload.get("user_id") or "").strip()
        case_type = str(payload.get("case_type") or "").upper()
        if case_type not in {
            "INFRASTRUCTURE_INCIDENT",
            "BILLING_ERROR",
            "DUPLICATE_CHARGE",
            "SERVICE_DISCONTINUATION",
            "WITHDRAWAL",
            "OTHER",
        }:
            raise LegalOperationsError(400, "INVALID_CASE_TYPE", "Choose a valid case type")
        summary = str(payload.get("summary") or "").strip()
        if len(summary) < 8 or len(summary) > 2000:
            raise LegalOperationsError(400, "CASE_SUMMARY_REQUIRED", "Record a specific factual case summary")
        deployment_id = str(payload.get("deployment_id") or "").strip() or None
        withdrawal_id = str(payload.get("withdrawal_request_id") or "").strip() or None
        evidence = payload.get("evidence")
        if evidence is not None and not isinstance(evidence, dict):
            raise LegalOperationsError(400, "INVALID_EVIDENCE", "Case evidence must be an object")
        now = self._now()
        case_id = f"case-{uuid.uuid4()}"
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                user = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
                if user is None:
                    raise LegalOperationsError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                if deployment_id:
                    deployment = connection.execute(
                        "SELECT id FROM deployments WHERE id = ? AND user_id = ?",
                        (deployment_id, user_id),
                    ).fetchone()
                    if deployment is None:
                        raise LegalOperationsError(404, "DEPLOYMENT_NOT_FOUND", "Deployment not found for this account")
                if withdrawal_id:
                    withdrawal = connection.execute(
                        """
                        SELECT id FROM consumer_withdrawal_requests
                        WHERE id = ? AND user_id = ?
                        """,
                        (withdrawal_id, user_id),
                    ).fetchone()
                    if withdrawal is None:
                        raise LegalOperationsError(404, "WITHDRAWAL_NOT_FOUND", "Withdrawal request not found")
                connection.execute(
                    """
                    INSERT INTO compensation_cases(
                        id, user_id, case_type, status, incident_reference,
                        deployment_id, withdrawal_request_id, affected_start_at,
                        affected_end_at, summary, evidence_json, requested_remedy,
                        reviewer_user_id, created_at, updated_at
                    ) VALUES (?, ?, ?, 'OPEN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        case_id,
                        user_id,
                        case_type,
                        str(payload.get("incident_reference") or "").strip()[:200],
                        deployment_id,
                        withdrawal_id,
                        payload.get("affected_start_at"),
                        payload.get("affected_end_at"),
                        summary,
                        self._json(evidence or {}),
                        str(payload.get("requested_remedy") or "").strip()[:500],
                        actor_user_id,
                        now,
                        now,
                    ),
                )
                self._case_event(
                    connection,
                    case_id,
                    "CASE_CREATED",
                    actor_user_id=actor_user_id,
                    detail={"case_type": case_type},
                    now=now,
                )
                self._audit(
                    connection,
                    "admin.compensation_case_created",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="compensation_case",
                    target_id=case_id,
                    detail={"user_id": user_id, "case_type": case_type},
                    now=now,
                )
                row = self._connected_row(connection, "compensation_cases", case_id)
                return self._case_public(row, self._iso)
        finally:
            connection.close()

    def add_compensation_action(
        self,
        actor_user_id: str,
        case_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9._:-]{8,180}", idempotency_key or ""):
            raise LegalOperationsError(400, "IDEMPOTENCY_KEY_REQUIRED", "A bounded Idempotency-Key is required")
        action_type = str(payload.get("action_type") or "").upper()
        if action_type not in {
            "CREDIT_RESTORE",
            "MONETARY_REFUND",
            "INVOICE_CORRECTION",
            "CHARGE_REVERSAL",
            "NO_ACTION",
        }:
            raise LegalOperationsError(400, "INVALID_ACTION_TYPE", "Choose a valid remedy action")
        reason = str(payload.get("reason") or "").strip()
        if len(reason) < 8 or len(reason) > 1000:
            raise LegalOperationsError(400, "ACTION_REASON_REQUIRED", "Record a specific action reason")
        evidence = payload.get("evidence")
        if evidence is not None and not isinstance(evidence, dict):
            raise LegalOperationsError(400, "INVALID_EVIDENCE", "Action evidence must be an object")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                case = self._connected_row(connection, "compensation_cases", case_id)
                if case is None:
                    raise LegalOperationsError(404, "CASE_NOT_FOUND", "Compensation case not found")
                if case["status"] in {"COMPLETED", "REJECTED", "WITHDRAWN"}:
                    raise LegalOperationsError(409, "CASE_FINAL", "This compensation case is final")
                existing = connection.execute(
                    "SELECT * FROM compensation_case_actions WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    if str(existing["case_id"]) != case_id:
                        raise LegalOperationsError(409, "IDEMPOTENCY_CONFLICT", "This idempotency key belongs to another case")
                    return self._action_public(existing, self._iso)
                user_id = str(case["user_id"])
                amount_units: int | None = None
                amount_minor: int | None = None
                currency: str | None = None
                reference_type = str(payload.get("reference_type") or "").strip()[:80]
                reference_id = str(payload.get("reference_id") or "").strip()[:200]
                external_reference = str(payload.get("external_reference") or "").strip()[:200]
                if action_type in {"CREDIT_RESTORE", "CHARGE_REVERSAL"}:
                    try:
                        amount = as_decimal(payload.get("amount_usd"), label="remedy amount")
                        parsed_units = usd_to_units(amount, label="remedy amount")
                    except MoneyError as error:
                        raise LegalOperationsError(400, "INVALID_REMEDY_AMOUNT", str(error)) from error
                    if action_type == "CREDIT_RESTORE" and parsed_units <= 0:
                        raise LegalOperationsError(400, "INVALID_REMEDY_AMOUNT", "Credit restoration must be positive")
                    if action_type == "CHARGE_REVERSAL" and parsed_units >= 0:
                        raise LegalOperationsError(400, "INVALID_REMEDY_AMOUNT", "Use a negative amount for a charge reversal")
                    amount_units = parsed_units
                    currency = "USD"
                    reference_type = reference_type or "compensation_case"
                    reference_id = reference_id or case_id
                elif action_type == "MONETARY_REFUND":
                    try:
                        amount_minor = int(payload.get("amount_minor"))
                    except (TypeError, ValueError) as error:
                        raise LegalOperationsError(400, "INVALID_REFUND_AMOUNT", "amount_minor must be an integer") from error
                    if amount_minor <= 0:
                        raise LegalOperationsError(400, "INVALID_REFUND_AMOUNT", "Refund must be positive")
                    order = connection.execute(
                        "SELECT * FROM payment_orders WHERE id = ? AND user_id = ?",
                        (reference_id, user_id),
                    ).fetchone()
                    if order is None:
                        raise LegalOperationsError(404, "PAYMENT_ORDER_NOT_FOUND", "Payment order not found for this account")
                    if amount_minor > int(order["checkout_total_minor"]):
                        raise LegalOperationsError(400, "INVALID_REFUND_AMOUNT", "Refund exceeds the original payment total")
                    currency = str(order["checkout_currency"])
                    reference_type = "payment_order"
                    duplicate = connection.execute(
                        """
                        SELECT a.id FROM compensation_case_actions a
                        JOIN compensation_cases c ON c.id = a.case_id
                        WHERE c.user_id = ? AND a.action_type = 'MONETARY_REFUND'
                          AND a.reference_id = ? AND a.amount_minor = ?
                          AND a.status IN ('APPROVED','EXECUTING','EXECUTED')
                        LIMIT 1
                        """,
                        (user_id, reference_id, amount_minor),
                    ).fetchone()
                    if duplicate is not None:
                        raise LegalOperationsError(409, "DUPLICATE_REMEDY", "A matching monetary refund action already exists")
                elif action_type == "INVOICE_CORRECTION":
                    invoice = connection.execute(
                        """
                        SELECT i.* FROM invoice_records i
                        JOIN payment_orders o ON o.id = i.payment_order_id
                        WHERE i.id = ? AND o.user_id = ?
                        """,
                        (reference_id, user_id),
                    ).fetchone()
                    if invoice is None:
                        raise LegalOperationsError(404, "INVOICE_NOT_FOUND", "Invoice not found for this account")
                    if len(external_reference) < 4:
                        raise LegalOperationsError(
                            400,
                            "INVOICE_CORRECTION_REFERENCE_REQUIRED",
                            "Record the verified SmartBill storno, credit-note or corrected-invoice reference",
                        )
                    reference_type = "invoice"
                    currency = str(invoice["currency"])
                elif action_type == "NO_ACTION":
                    reference_type = reference_type or "compensation_case"
                    reference_id = reference_id or case_id
                action_id = f"caseact-{uuid.uuid4()}"
                connection.execute(
                    """
                    INSERT INTO compensation_case_actions(
                        id, case_id, action_type, status, amount_units,
                        amount_minor, currency, reference_type, reference_id,
                        external_reference, reason, idempotency_key,
                        evidence_json, created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, 'PROPOSED', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        action_id,
                        case_id,
                        action_type,
                        amount_units,
                        amount_minor,
                        currency,
                        reference_type,
                        reference_id,
                        external_reference,
                        reason,
                        idempotency_key,
                        self._json(evidence or {}),
                        actor_user_id,
                        now,
                        now,
                    ),
                )
                self._case_event(
                    connection,
                    case_id,
                    "ACTION_PROPOSED",
                    actor_user_id=actor_user_id,
                    action_id=action_id,
                    detail={"action_type": action_type, "amount_units": amount_units, "amount_minor": amount_minor},
                    now=now,
                )
                row = self._connected_row(connection, "compensation_case_actions", action_id)
                return self._action_public(row, self._iso)
        finally:
            connection.close()

    def approve_compensation_case(
        self, actor_user_id: str, case_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        if payload.get("confirm_approval") is not True:
            raise LegalOperationsError(400, "APPROVAL_CONFIRMATION_REQUIRED", "Confirm the case approval explicitly")
        basis = str(payload.get("decision_basis") or "").strip()
        if len(basis) < 8:
            raise LegalOperationsError(400, "DECISION_BASIS_REQUIRED", "Record the factual and legal approval basis")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                case = self._connected_row(connection, "compensation_cases", case_id)
                if case is None:
                    raise LegalOperationsError(404, "CASE_NOT_FOUND", "Compensation case not found")
                if case["status"] in {"COMPLETED", "REJECTED", "WITHDRAWN"}:
                    raise LegalOperationsError(409, "CASE_FINAL", "This compensation case is final")
                actions = connection.execute(
                    "SELECT * FROM compensation_case_actions WHERE case_id = ?",
                    (case_id,),
                ).fetchall()
                if not actions:
                    raise LegalOperationsError(409, "CASE_ACTIONS_REQUIRED", "Add at least one remedy or no-action decision")
                if any(row["status"] == "PROPOSED" for row in actions):
                    raise LegalOperationsError(409, "ACTION_APPROVAL_REQUIRED", "Approve every proposed action before approving the case")
                connection.execute(
                    """
                    UPDATE compensation_cases
                    SET status = 'APPROVED', decision_basis = ?, approver_user_id = ?,
                        approved_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (basis, actor_user_id, now, now, case_id),
                )
                self._case_event(
                    connection,
                    case_id,
                    "CASE_APPROVED",
                    actor_user_id=actor_user_id,
                    detail={"decision_basis": basis[:500]},
                    now=now,
                )
                current = self._connected_row(connection, "compensation_cases", case_id)
                return self._case_public(current, self._iso)
        finally:
            connection.close()

    def review_compensation_action(
        self,
        actor_user_id: str,
        action_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        decision = str(payload.get("decision") or "").upper()
        if decision not in {"APPROVE", "REJECT", "RETRY"}:
            raise LegalOperationsError(400, "INVALID_DECISION", "Choose APPROVE, REJECT or RETRY")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                action = self._connected_row(connection, "compensation_case_actions", action_id)
                if action is None:
                    raise LegalOperationsError(404, "ACTION_NOT_FOUND", "Compensation action not found")
                retry = decision == "RETRY"
                if retry and action["status"] != "FAILED":
                    raise LegalOperationsError(409, "ACTION_NOT_FAILED", "Only a failed action can be retried")
                if not retry and action["status"] != "PROPOSED":
                    raise LegalOperationsError(409, "ACTION_NOT_PROPOSED", "Only a proposed action can be reviewed")
                case = self._connected_row(connection, "compensation_cases", str(action["case_id"]))
                if case is None:
                    raise LegalOperationsError(404, "CASE_NOT_FOUND", "Compensation case not found")
                if decision == "APPROVE" and action["action_type"] == "MONETARY_REFUND":
                    duplicate = connection.execute(
                        """
                        SELECT a.id FROM compensation_case_actions a
                        JOIN compensation_cases c ON c.id = a.case_id
                        WHERE c.user_id = ? AND a.id <> ?
                          AND a.action_type = 'MONETARY_REFUND'
                          AND a.reference_id = ? AND a.amount_minor = ?
                          AND a.status IN ('APPROVED','EXECUTING','EXECUTED')
                        LIMIT 1
                        """,
                        (
                            case["user_id"],
                            action_id,
                            action["reference_id"],
                            action["amount_minor"],
                        ),
                    ).fetchone()
                    if duplicate is not None:
                        raise LegalOperationsError(
                            409,
                            "DUPLICATE_REMEDY",
                            "A matching approved or executed monetary refund already exists",
                        )
                if (
                    decision == "APPROVE"
                    and action["action_type"] == "CREDIT_RESTORE"
                    and str(case["incident_reference"] or "").strip()
                ):
                    duplicate = connection.execute(
                        """
                        SELECT a.id FROM compensation_case_actions a
                        JOIN compensation_cases c ON c.id = a.case_id
                        WHERE c.user_id = ? AND c.incident_reference = ?
                          AND a.id <> ? AND a.action_type = 'CREDIT_RESTORE'
                          AND a.amount_units = ?
                          AND a.status IN ('APPROVED','EXECUTING','EXECUTED')
                        LIMIT 1
                        """,
                        (
                            case["user_id"],
                            case["incident_reference"],
                            action_id,
                            action["amount_units"],
                        ),
                    ).fetchone()
                    if duplicate is not None:
                        raise LegalOperationsError(
                            409,
                            "DUPLICATE_REMEDY",
                            "The same incident already has an approved credit restoration for this amount",
                        )
                status = "APPROVED" if decision in {"APPROVE", "RETRY"} else "REJECTED"
                connection.execute(
                    """
                    UPDATE compensation_case_actions
                    SET status = ?, approved_by = CASE WHEN ? = 'APPROVED' THEN ? ELSE approved_by END,
                        approved_at = CASE WHEN ? = 'APPROVED' THEN ? ELSE approved_at END,
                        failed_at = CASE WHEN ? = 'APPROVED' THEN NULL ELSE failed_at END,
                        failure_reason = CASE WHEN ? = 'APPROVED' THEN '' ELSE failure_reason END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (status, status, actor_user_id, status, now, status, status, now, action_id),
                )
                self._case_event(
                    connection,
                    str(action["case_id"]),
                    f"ACTION_{status}",
                    actor_user_id=actor_user_id,
                    action_id=action_id,
                    now=now,
                )
                current = self._connected_row(connection, "compensation_case_actions", action_id)
                return self._action_public(current, self._iso)
        finally:
            connection.close()

    def execute_compensation_action(
        self,
        actor_user_id: str,
        action_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if self.billing is None:
            raise LegalOperationsError(503, "BILLING_UNAVAILABLE", "Financial action executor is unavailable")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                action = self._connected_row(connection, "compensation_case_actions", action_id)
                if action is None:
                    raise LegalOperationsError(404, "ACTION_NOT_FOUND", "Compensation action not found")
                if action["status"] == "EXECUTED":
                    return self._action_public(action, self._iso)
                if action["status"] != "APPROVED":
                    raise LegalOperationsError(409, "ACTION_NOT_APPROVED", "Approve the action before execution")
                case = self._connected_row(connection, "compensation_cases", str(action["case_id"]))
                if case is None or case["status"] != "APPROVED":
                    raise LegalOperationsError(409, "CASE_NOT_APPROVED", "Approve the compensation case before execution")
                if action["action_type"] == "MONETARY_REFUND" and payload.get("confirm_provider_refund") is not True:
                    raise LegalOperationsError(400, "PROVIDER_REFUND_CONFIRMATION_REQUIRED", "Confirm the provider refund execution explicitly")
                connection.execute(
                    "UPDATE compensation_case_actions SET status = 'EXECUTING', updated_at = ? WHERE id = ?",
                    (now, action_id),
                )
                self._case_event(
                    connection,
                    str(action["case_id"]),
                    "ACTION_EXECUTION_STARTED",
                    actor_user_id=actor_user_id,
                    action_id=action_id,
                    now=now,
                )
                user_id = str(case["user_id"])
                case_summary = str(case["summary"])
                action_type = str(action["action_type"])
                idempotency = str(action["idempotency_key"])
        finally:
            connection.close()
        outcome: dict[str, Any]
        try:
            if action_type == "CREDIT_RESTORE":
                amount_usd = format(units_to_usd(int(action["amount_units"])), "f")
                outcome = self.billing.manual_adjust_real_credit(
                    user_id,
                    amount_usd=amount_usd,
                    entry_type="CORRECTION",
                    reason=f"Compensation case {action['case_id']}: {case_summary}",
                    actor=actor_user_id,
                    idempotency_key=idempotency,
                )
            elif action_type == "CHARGE_REVERSAL":
                amount_usd = format(units_to_usd(int(action["amount_units"])), "f")
                outcome = self.billing.manual_adjust_real_credit(
                    user_id,
                    amount_usd=amount_usd,
                    entry_type="CORRECTION",
                    reason=f"Compensation correction {action['case_id']}: {case_summary}",
                    actor=actor_user_id,
                    idempotency_key=idempotency,
                )
            elif action_type == "MONETARY_REFUND":
                outcome = self.billing.refund_payment_order(
                    str(action["reference_id"]),
                    amount_minor=int(action["amount_minor"]),
                    reason=f"Compensation case {action['case_id']}: {case_summary}",
                    idempotency_key=idempotency,
                    actor=actor_user_id,
                )
            elif action_type == "INVOICE_CORRECTION":
                outcome = {
                    "recorded": True,
                    "invoice_id": action["reference_id"],
                    "external_reference": action["external_reference"],
                    "provider_side_correction": False,
                    "verification_required": True,
                }
            elif action_type == "NO_ACTION":
                outcome = {"recorded": True, "financial_effect": False}
            else:  # pragma: no cover - protected by migration and add_action
                raise LegalOperationsError(400, "UNSUPPORTED_ACTION", "Unsupported compensation action")
        except Exception as error:
            failed_at = self._now()
            failure_reason = str(error)[:1000]
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE compensation_case_actions
                        SET status = 'FAILED', failed_at = ?, failure_reason = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (failed_at, failure_reason, failed_at, action_id),
                    )
                    self._case_event(
                        connection,
                        str(action["case_id"]),
                        "ACTION_FAILED",
                        actor_user_id=actor_user_id,
                        action_id=action_id,
                        detail={"failure_reason": failure_reason},
                        now=failed_at,
                    )
            finally:
                connection.close()
            raise LegalOperationsError(
                503,
                "REMEDY_EXECUTION_FAILED",
                "The remedy action failed and is preserved for reconciliation",
                details={"action_id": action_id, "failure": failure_reason},
            ) from error
        executed_at = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE compensation_case_actions
                    SET status = 'EXECUTED', executed_by = ?, executed_at = ?,
                        outcome_json = ?, failure_reason = '', updated_at = ?
                    WHERE id = ?
                    """,
                    (actor_user_id, executed_at, self._json(outcome), executed_at, action_id),
                )
                self._case_event(
                    connection,
                    str(action["case_id"]),
                    "ACTION_EXECUTED",
                    actor_user_id=actor_user_id,
                    action_id=action_id,
                    detail={"action_type": action_type},
                    now=executed_at,
                )
                self._audit(
                    connection,
                    "admin.compensation_action_executed",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="compensation_action",
                    target_id=action_id,
                    detail={"case_id": action["case_id"], "action_type": action_type},
                    now=executed_at,
                )
                current = self._connected_row(connection, "compensation_case_actions", action_id)
                return self._action_public(current, self._iso)
        finally:
            connection.close()

    def complete_compensation_case(
        self, actor_user_id: str, case_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        if payload.get("confirm_completion") is not True:
            raise LegalOperationsError(400, "COMPLETION_CONFIRMATION_REQUIRED", "Confirm case completion explicitly")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                case = self._connected_row(connection, "compensation_cases", case_id)
                if case is None:
                    raise LegalOperationsError(404, "CASE_NOT_FOUND", "Compensation case not found")
                if case["status"] != "APPROVED":
                    raise LegalOperationsError(409, "CASE_NOT_APPROVED", "Approve the compensation case before execution")
                actions = connection.execute(
                    "SELECT * FROM compensation_case_actions WHERE case_id = ?",
                    (case_id,),
                ).fetchall()
                pending = [
                    row["id"]
                    for row in actions
                    if row["status"] not in {"EXECUTED", "REJECTED"}
                ]
                if pending:
                    raise LegalOperationsError(
                        409,
                        "CASE_ACTIONS_PENDING",
                        "Execute or reject every case action before completion",
                        details={"action_ids": pending},
                    )
                connection.execute(
                    """
                    UPDATE compensation_cases
                    SET status = 'COMPLETED', completed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, case_id),
                )
                self._case_event(
                    connection,
                    case_id,
                    "CASE_COMPLETED",
                    actor_user_id=actor_user_id,
                    detail={"actions": len(actions)},
                    now=now,
                )
                current = self._connected_row(connection, "compensation_cases", case_id)
                return self._case_public(current, self._iso)
        finally:
            connection.close()

    def reject_compensation_case(
        self, actor_user_id: str, case_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        basis = str(payload.get("decision_basis") or "").strip()
        if len(basis) < 8 or payload.get("confirm_rejection") is not True:
            raise LegalOperationsError(400, "REJECTION_REQUIRED", "Confirm the rejection and record its basis")
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                case = self._connected_row(connection, "compensation_cases", case_id)
                if case is None:
                    raise LegalOperationsError(404, "CASE_NOT_FOUND", "Compensation case not found")
                executed = connection.execute(
                    "SELECT count(*) AS count FROM compensation_case_actions WHERE case_id = ? AND status = 'EXECUTED'",
                    (case_id,),
                ).fetchone()["count"]
                if int(executed):
                    raise LegalOperationsError(409, "EXECUTED_ACTION_EXISTS", "A case with an executed remedy cannot be rejected")
                connection.execute(
                    "UPDATE compensation_cases SET status = 'REJECTED', decision_basis = ?, updated_at = ? WHERE id = ?",
                    (basis, now, case_id),
                )
                self._case_event(
                    connection,
                    case_id,
                    "CASE_REJECTED",
                    actor_user_id=actor_user_id,
                    detail={"decision_basis": basis[:500]},
                    now=now,
                )
                current = self._connected_row(connection, "compensation_cases", case_id)
                return self._case_public(current, self._iso)
        finally:
            connection.close()

    # ------------------------------------------------------------------
    # Retention policy engine
    # ------------------------------------------------------------------

    def ensure_retention_policies(self) -> None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                for (
                    data_class,
                    description,
                    retention_days,
                    minimum_days,
                    enabled,
                    legal_basis,
                ) in RETENTION_DEFAULTS:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO retention_policies(
                            data_class, description, retention_days, minimum_days,
                            enabled, legal_basis, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            data_class,
                            description,
                            retention_days,
                            minimum_days,
                            enabled,
                            legal_basis,
                            now,
                        ),
                    )
        finally:
            connection.close()

    def _retention_public(self, row: Any) -> dict[str, Any]:
        return {
            "data_class": row["data_class"],
            "description": row["description"],
            "retention_days": int(row["retention_days"]),
            "minimum_days": int(row["minimum_days"]),
            "enabled": bool(row["enabled"]),
            "legal_basis": row["legal_basis"],
            "last_run_at": self._iso(row["last_run_at"]),
            "last_deleted_count": int(row["last_deleted_count"]),
            "updated_at": self._iso(row["updated_at"]),
        }

    def list_retention_policies(self) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM retention_policies ORDER BY data_class"
            ).fetchall()
        finally:
            connection.close()
        return [self._retention_public(row) for row in rows]

    def update_retention_policy(
        self,
        actor_user_id: str,
        data_class: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        data_class = data_class.upper()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                current = connection.execute(
                    "SELECT * FROM retention_policies WHERE data_class = ?",
                    (data_class,),
                ).fetchone()
                if current is None:
                    raise LegalOperationsError(404, "RETENTION_POLICY_NOT_FOUND", "Retention policy not found")
                try:
                    retention_days = int(payload.get("retention_days"))
                except (TypeError, ValueError) as error:
                    raise LegalOperationsError(400, "INVALID_RETENTION_DAYS", "retention_days must be an integer") from error
                minimum = int(current["minimum_days"])
                if retention_days < minimum or retention_days > 36500:
                    raise LegalOperationsError(
                        400,
                        "RETENTION_OUT_OF_RANGE",
                        f"Retention must be between {minimum} and 36500 days",
                    )
                enabled = bool(payload.get("enabled"))
                if data_class == "FINANCIAL_AND_TAX_RECORDS" and enabled:
                    raise LegalOperationsError(
                        409,
                        "PRESERVE_ONLY_POLICY",
                        "Financial and tax evidence is preserve-only in this engine",
                    )
                basis = str(current["legal_basis"])
                reason = str(payload.get("change_reason") or "").strip()
                if retention_days != int(current["retention_days"]) or enabled != bool(current["enabled"]):
                    if len(reason) < 8:
                        raise LegalOperationsError(400, "CHANGE_REASON_REQUIRED", "Record why this retention policy changes")
                    basis = f"{basis}; owner change: {reason[:500]}"
                now = self._now()
                connection.execute(
                    """
                    UPDATE retention_policies
                    SET retention_days = ?, enabled = ?, legal_basis = ?,
                        updated_by = ?, updated_at = ?
                    WHERE data_class = ?
                    """,
                    (retention_days, 1 if enabled else 0, basis, actor_user_id, now, data_class),
                )
                self._audit(
                    connection,
                    "admin.retention_policy_updated",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="retention_policy",
                    target_id=data_class,
                    detail={"retention_days": retention_days, "enabled": enabled, "reason": reason[:300]},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM retention_policies WHERE data_class = ?",
                    (data_class,),
                ).fetchone()
                return self._retention_public(row)
        finally:
            connection.close()

    def _held_users(self, connection: Any) -> set[str]:
        rows = connection.execute(
            """
            SELECT DISTINCT user_id FROM legal_holds
            WHERE status = 'ACTIVE' AND user_id IS NOT NULL
              AND (
                  scope_type = 'ACCOUNT'
                  OR classification IN ('SECURITY','LITIGATION','AUTHORITY')
              )
            """
        ).fetchall()
        return {str(row["user_id"]) for row in rows}

    def _retention_candidates(
        self, connection: Any, data_class: str, cutoff: float
    ) -> list[dict[str, Any]]:
        if data_class == "AUTH_RATE_LIMITS":
            rows = connection.execute(
                """
                SELECT key AS record_id, NULL AS user_id FROM auth_rate_limits
                WHERE COALESCE(blocked_until, window_started_at) < ?
                ORDER BY window_started_at LIMIT 5000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "AUTH_SESSIONS":
            rows = connection.execute(
                """
                SELECT token_hash AS record_id, user_id FROM sessions
                WHERE expires_at < ? OR (revoked_at IS NOT NULL AND revoked_at < ?)
                ORDER BY expires_at LIMIT 5000
                """,
                (cutoff, cutoff),
            ).fetchall()
        elif data_class == "ACCOUNT_TOKENS":
            rows = connection.execute(
                """
                SELECT token_hash AS record_id, user_id FROM account_tokens
                WHERE expires_at < ? ORDER BY expires_at LIMIT 5000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "WORKSPACE_ACCESS_RECORDS":
            rows = connection.execute(
                """
                SELECT id AS record_id, user_id FROM workspace_sessions
                WHERE expires_at < ? OR (revoked_at IS NOT NULL AND revoked_at < ?)
                ORDER BY expires_at LIMIT 5000
                """,
                (cutoff, cutoff),
            ).fetchall()
        elif data_class == "PRIVACY_EXPORT_ARTIFACTS":
            rows = connection.execute(
                """
                SELECT id AS record_id, user_id FROM privacy_export_artifacts
                WHERE expires_at < ? ORDER BY expires_at LIMIT 5000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "OPERATIONAL_EMAIL_OUTBOX":
            rows = connection.execute(
                """
                SELECT id AS record_id, user_id FROM transactional_email_outbox
                WHERE status IN ('SENT','FAILED','CANCELLED','DELIVERY_UNCERTAIN')
                  AND updated_at < ? ORDER BY updated_at LIMIT 2000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "BILLING_NOTIFICATION_RECORDS":
            rows = connection.execute(
                """
                SELECT id AS record_id, user_id FROM billing_notification_events
                WHERE status IN ('SENT','FAILED','CANCELLED')
                  AND COALESCE(sent_at, updated_at, created_at) < ?
                ORDER BY created_at LIMIT 5000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "OPERATIONAL_AUDIT_EVENTS":
            rows = connection.execute(
                """
                SELECT id AS record_id,
                       CASE WHEN target_type = 'account' THEN target_id ELSE actor_user_id END AS user_id
                FROM audit_events
                WHERE outcome = 'success' AND action IN (
                    'account.login','account.logout','account.email_verified',
                    'account.password_reset_completed','workspace.grant_created',
                    'support.ticket_created','support.ticket_updated'
                ) AND created_at < ? ORDER BY created_at LIMIT 5000
                """,
                (cutoff,),
            ).fetchall()
        elif data_class == "FINANCIAL_AND_TAX_RECORDS":
            return []
        else:
            return []
        return [
            {
                "record_id": str(row["record_id"]),
                "user_id": str(row["user_id"]) if row["user_id"] else None,
            }
            for row in rows
        ]

    @staticmethod
    def _retention_delete_sql(data_class: str) -> tuple[str, str]:
        mapping = {
            "AUTH_RATE_LIMITS": ("auth_rate_limits", "key"),
            "AUTH_SESSIONS": ("sessions", "token_hash"),
            "ACCOUNT_TOKENS": ("account_tokens", "token_hash"),
            "WORKSPACE_ACCESS_RECORDS": ("workspace_sessions", "id"),
            "PRIVACY_EXPORT_ARTIFACTS": ("privacy_export_artifacts", "id"),
            "OPERATIONAL_EMAIL_OUTBOX": ("transactional_email_outbox", "id"),
            "BILLING_NOTIFICATION_RECORDS": ("billing_notification_events", "id"),
            "OPERATIONAL_AUDIT_EVENTS": ("audit_events", "id"),
        }
        if data_class not in mapping:
            raise LegalOperationsError(409, "NO_DELETE_HANDLER", "This retention class is preserve-only")
        return mapping[data_class]

    def run_retention(
        self,
        *,
        actor_user_id: str | None,
        actor_role: str,
        dry_run: bool,
        requested_classes: set[str] | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        run_id = f"ret-{uuid.uuid4()}"
        connection = self.database.connect()
        items: list[dict[str, Any]] = []
        try:
            policies = connection.execute(
                "SELECT * FROM retention_policies ORDER BY data_class"
            ).fetchall()
            selected = [
                row
                for row in policies
                if bool(row["enabled"])
                and (
                    requested_classes is None
                    or str(row["data_class"]) in requested_classes
                )
            ]
            snapshot = [
                {
                    "data_class": row["data_class"],
                    "retention_days": int(row["retention_days"]),
                    "enabled": bool(row["enabled"]),
                }
                for row in selected
            ]
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO retention_runs(
                        id, actor_user_id, actor_role, dry_run, started_at,
                        status, policy_snapshot_json
                    ) VALUES (?, ?, ?, ?, ?, 'RUNNING', ?)
                    """,
                    (run_id, actor_user_id, actor_role, 1 if dry_run else 0, now, self._json(snapshot)),
                )
                held_users = self._held_users(connection)
                for policy in selected:
                    data_class = str(policy["data_class"])
                    retention_days = int(policy["retention_days"])
                    cutoff = now - retention_days * 86400
                    candidates = self._retention_candidates(connection, data_class, cutoff)
                    eligible = [
                        item for item in candidates
                        if not item["user_id"] or item["user_id"] not in held_users
                    ]
                    held_skipped = len(candidates) - len(eligible)
                    deleted = 0
                    if not dry_run and eligible and data_class != "FINANCIAL_AND_TAX_RECORDS":
                        table, key = self._retention_delete_sql(data_class)
                        ids = [item["record_id"] for item in eligible]
                        placeholders = ",".join("?" for _ in ids)
                        deleted = int(
                            connection.execute(
                                f"DELETE FROM {table} WHERE {key} IN ({placeholders})",
                                tuple(ids),
                            ).rowcount
                        )
                    item = {
                        "data_class": data_class,
                        "retention_days": retention_days,
                        "candidates": len(candidates),
                        "deleted": deleted,
                        "held_skipped": held_skipped,
                    }
                    items.append(item)
                    connection.execute(
                        """
                        INSERT INTO retention_run_items(
                            run_id, data_class, retention_days, candidates,
                            deleted, held_skipped, detail_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_id,
                            data_class,
                            retention_days,
                            len(candidates),
                            deleted,
                            held_skipped,
                            self._json({"cutoff": self._iso(cutoff), "dry_run": dry_run}),
                        ),
                    )
                    if not dry_run:
                        connection.execute(
                            """
                            UPDATE retention_policies
                            SET last_run_at = ?, last_deleted_count = ?, updated_at = ?
                            WHERE data_class = ?
                            """,
                            (now, deleted, now, data_class),
                        )
                total_candidates = sum(item["candidates"] for item in items)
                total_deleted = sum(item["deleted"] for item in items)
                connection.execute(
                    """
                    UPDATE retention_runs
                    SET completed_at = ?, total_candidates = ?, total_deleted = ?, status = 'COMPLETED'
                    WHERE id = ?
                    """,
                    (self._now(), total_candidates, total_deleted, run_id),
                )
                self._audit(
                    connection,
                    "legal.retention_run",
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    target_type="retention_run",
                    target_id=run_id,
                    detail={
                        "dry_run": dry_run,
                        "candidates": total_candidates,
                        "deleted": total_deleted,
                    },
                    now=now,
                )
        except Exception as error:
            connection.execute(
                "UPDATE retention_runs SET completed_at = ?, status = 'FAILED', error = ? WHERE id = ?",
                (self._now(), str(error)[:1000], run_id),
            )
            raise
        finally:
            connection.close()
        return {
            "id": run_id,
            "dry_run": dry_run,
            "status": "COMPLETED",
            "total_candidates": sum(item["candidates"] for item in items),
            "total_deleted": sum(item["deleted"] for item in items),
            "items": items,
        }

    def run_configured_retention(self) -> dict[str, Any] | None:
        if not bool(self.legal_config.get("retention_apply_enabled")):
            return None
        now = self._now()
        interval = max(
            3600,
            min(
                int(self.legal_config.get("retention_run_interval_seconds", 86400)),
                7 * 86400,
            ),
        )
        if now - self._last_retention_run_at < interval:
            return None
        result = self.run_retention(
            actor_user_id=None,
            actor_role="system",
            dry_run=False,
        )
        self._last_retention_run_at = now
        return result

    # ------------------------------------------------------------------
    # Vendor and data-processing register
    # ------------------------------------------------------------------

    def ensure_vendor_register(self) -> None:
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                for vendor in VENDOR_DEFAULTS:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO data_processing_vendors(
                            id, vendor_name, legal_entity, role, service_purpose,
                            data_categories, data_subjects, processing_location,
                            transfer_mechanism, contract_status, verification_status,
                            evidence_url, evidence_reference, owner_role,
                            verified_at, next_review_at, notes, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 'privacy', ?, ?, ?, ?)
                        """,
                        (
                            vendor["id"],
                            vendor["vendor_name"],
                            vendor["legal_entity"],
                            vendor["role"],
                            vendor["service_purpose"],
                            vendor["data_categories"],
                            vendor["data_subjects"],
                            vendor["processing_location"],
                            vendor["transfer_mechanism"],
                            vendor["contract_status"],
                            vendor["verification_status"],
                            vendor["evidence_url"],
                            now,
                            now + 180 * 86400,
                            vendor["notes"],
                            now,
                        ),
                    )
        finally:
            connection.close()

    def _vendor_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": row["id"],
            "vendor_name": row["vendor_name"],
            "legal_entity": row["legal_entity"],
            "role": row["role"],
            "service_purpose": row["service_purpose"],
            "data_categories": row["data_categories"],
            "data_subjects": row["data_subjects"],
            "processing_location": row["processing_location"],
            "transfer_mechanism": row["transfer_mechanism"],
            "contract_status": row["contract_status"],
            "verification_status": row["verification_status"],
            "evidence_url": row["evidence_url"],
            "evidence_reference": row["evidence_reference"],
            "owner_role": row["owner_role"],
            "verified_at": self._iso(row["verified_at"]),
            "next_review_at": self._iso(row["next_review_at"]),
            "notes": row["notes"],
            "updated_at": self._iso(row["updated_at"]),
        }

    def list_vendors(self) -> list[dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM data_processing_vendors ORDER BY vendor_name"
            ).fetchall()
        finally:
            connection.close()
        return [self._vendor_public(row) for row in rows]

    def update_vendor(
        self,
        actor_user_id: str,
        vendor_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        allowed_contract = {
            "VERIFIED_EXECUTED",
            "PUBLIC_TERMS_ONLY",
            "CONTRACT_CONFIRMATION_REQUIRED",
            "NOT_A_SUBPROCESSOR",
        }
        allowed_verification = {
            "VERIFIED_PUBLIC",
            "VERIFIED_CORESOME_EVIDENCE",
            "EXTERNAL_ACTION_REQUIRED",
        }
        text_fields = {
            "legal_entity",
            "service_purpose",
            "data_categories",
            "data_subjects",
            "processing_location",
            "transfer_mechanism",
            "evidence_url",
            "evidence_reference",
            "owner_role",
            "notes",
        }
        now = self._now()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                current = self._connected_row(connection, "data_processing_vendors", vendor_id)
                if current is None:
                    raise LegalOperationsError(404, "VENDOR_NOT_FOUND", "Vendor register entry not found")
                updates: dict[str, Any] = {}
                for field in text_fields:
                    if field in payload:
                        value = str(payload.get(field) or "").strip()
                        if len(value) > 2000:
                            raise LegalOperationsError(400, "VENDOR_FIELD_TOO_LONG", f"{field} is too long")
                        if field in {"legal_entity", "service_purpose", "data_categories", "data_subjects", "processing_location", "transfer_mechanism", "evidence_url", "owner_role"} and len(value) < 3:
                            raise LegalOperationsError(400, "VENDOR_FIELD_REQUIRED", f"{field} is required")
                        updates[field] = value
                contract_status = str(payload.get("contract_status") or current["contract_status"]).upper()
                verification_status = str(payload.get("verification_status") or current["verification_status"]).upper()
                if contract_status not in allowed_contract or verification_status not in allowed_verification:
                    raise LegalOperationsError(400, "INVALID_VENDOR_STATUS", "Vendor status is invalid")
                evidence_reference = str(updates.get("evidence_reference", current["evidence_reference"]) or "").strip()
                if contract_status == "VERIFIED_EXECUTED" and len(evidence_reference) < 8:
                    raise LegalOperationsError(
                        400,
                        "VENDOR_EVIDENCE_REQUIRED",
                        "Record the protected contract evidence reference before marking a vendor agreement executed",
                    )
                if verification_status == "VERIFIED_CORESOME_EVIDENCE" and len(evidence_reference) < 8:
                    raise LegalOperationsError(400, "VENDOR_EVIDENCE_REQUIRED", "Record the verification evidence reference")
                updates["contract_status"] = contract_status
                updates["verification_status"] = verification_status
                updates["updated_by"] = actor_user_id
                updates["updated_at"] = now
                if payload.get("verified_now") is True:
                    updates["verified_at"] = now
                try:
                    next_review = float(payload.get("next_review_at")) if payload.get("next_review_at") is not None else now + 180 * 86400
                except (TypeError, ValueError) as error:
                    raise LegalOperationsError(400, "INVALID_REVIEW_DATE", "next_review_at is invalid") from error
                if next_review <= now or next_review > now + 365 * 86400:
                    raise LegalOperationsError(400, "REVIEW_DATE_OUT_OF_RANGE", "Schedule the next review within one year")
                updates["next_review_at"] = next_review
                assignments = ", ".join(f"{field} = ?" for field in updates)
                connection.execute(
                    f"UPDATE data_processing_vendors SET {assignments} WHERE id = ?",
                    (*updates.values(), vendor_id),
                )
                connection.execute(
                    """
                    INSERT INTO vendor_review_events(vendor_id, actor_user_id, event_type, detail_json, created_at)
                    VALUES (?, ?, 'UPDATED', ?, ?)
                    """,
                    (
                        vendor_id,
                        actor_user_id,
                        self._json({"contract_status": contract_status, "verification_status": verification_status}),
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "admin.vendor_register_updated",
                    actor_user_id=actor_user_id,
                    actor_role="admin",
                    target_type="data_processing_vendor",
                    target_id=vendor_id,
                    detail={"contract_status": contract_status, "verification_status": verification_status},
                    now=now,
                )
                row = self._connected_row(connection, "data_processing_vendors", vendor_id)
                return self._vendor_public(row)
        finally:
            connection.close()

    # ------------------------------------------------------------------
    # Administrative overview
    # ------------------------------------------------------------------

    def admin_overview(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            def rows(sql: str, parameters: tuple[Any, ...] = ()) -> list[Any]:
                return connection.execute(sql, parameters).fetchall()

            withdrawals = rows(
                """
                SELECT r.*, u.email AS customer_email, p.receipt_reference,
                       p.receipt_json
                FROM consumer_withdrawal_requests r
                LEFT JOIN users u ON u.id = r.user_id
                LEFT JOIN consumer_withdrawal_receipts p ON p.request_id = r.id
                ORDER BY r.received_at DESC LIMIT 300
                """
            )
            closures = rows(
                """
                SELECT c.*, u.email AS customer_email
                FROM account_closure_requests c JOIN users u ON u.id = c.user_id
                ORDER BY c.created_at DESC LIMIT 300
                """
            )
            privacy = rows(
                """
                SELECT r.*, u.email AS customer_email
                FROM privacy_requests r JOIN users u ON u.id = r.user_id
                ORDER BY r.received_at DESC LIMIT 300
                """
            )
            holds = rows(
                """
                SELECT h.*, u.email AS customer_email
                FROM legal_holds h LEFT JOIN users u ON u.id = h.user_id
                ORDER BY h.created_at DESC LIMIT 300
                """
            )
            cases = rows(
                """
                SELECT c.*, u.email AS customer_email
                FROM compensation_cases c JOIN users u ON u.id = c.user_id
                ORDER BY c.updated_at DESC LIMIT 300
                """
            )
            actions = rows(
                "SELECT * FROM compensation_case_actions ORDER BY created_at DESC LIMIT 1000"
            )
            accounts = rows(
                """
                SELECT id, email, display_name, status FROM users
                WHERE role = 'customer' ORDER BY email COLLATE NOCASE LIMIT 500
                """
            )
            acceptances = connection.execute(
                "SELECT count(*) AS count FROM legal_acceptances"
            ).fetchone()["count"]
            consents = connection.execute(
                "SELECT count(*) AS count FROM immediate_performance_consents"
            ).fetchone()["count"]
            runs = rows("SELECT * FROM retention_runs ORDER BY started_at DESC LIMIT 50")
            run_items = rows(
                "SELECT * FROM retention_run_items ORDER BY id DESC LIMIT 500"
            )
        finally:
            connection.close()
        by_case: dict[str, list[dict[str, Any]]] = {}
        for row in actions:
            by_case.setdefault(str(row["case_id"]), []).append(self._action_public(row, self._iso))
        case_list = []
        for row in cases:
            item = self._case_public(row, self._iso)
            item["customer_email"] = row["customer_email"]
            item["actions"] = by_case.get(str(row["id"]), [])
            case_list.append(item)
        withdrawal_list = []
        for row in withdrawals:
            item = self._withdrawal_public(row)
            item["customer_email"] = row["customer_email"]
            item["receipt_reference"] = row["receipt_reference"]
            item["receipt"] = self._decode(row["receipt_json"], None)
            withdrawal_list.append(item)
        closure_list = []
        for row in closures:
            item = self._closure_public(row)
            item["customer_email"] = row["customer_email"]
            closure_list.append(item)
        privacy_list = []
        for row in privacy:
            item = self._privacy_public(row)
            item["customer_email"] = row["customer_email"]
            item["outcome"] = self._decode(row["outcome_json"], {})
            privacy_list.append(item)
        hold_list = []
        for row in holds:
            item = self._hold_public(row)
            item["customer_email"] = row["customer_email"]
            hold_list.append(item)
        return {
            "summary": {
                "legal_acceptances": int(acceptances),
                "immediate_performance_consents": int(consents),
                "withdrawals_open": sum(
                    item["status"] in {"RECEIVED", "UNDER_REVIEW", "NEEDS_INFORMATION"}
                    for item in withdrawal_list
                ),
                "closure_requests_open": sum(
                    item["status"] in {"REQUESTED", "UNDER_REVIEW", "BLOCKED_ACTIVE_RESOURCES", "APPROVED"}
                    for item in closure_list
                ),
                "privacy_requests_open": sum(
                    item["status"] not in {"COMPLETED", "PARTIALLY_COMPLETED", "REJECTED", "CANCELLED"}
                    for item in privacy_list
                ),
                "active_legal_holds": sum(item["status"] == "ACTIVE" for item in hold_list),
                "open_compensation_cases": sum(
                    item["status"] not in {"COMPLETED", "REJECTED", "WITHDRAWN"}
                    for item in case_list
                ),
                "vendor_contract_confirmations_required": sum(
                    item["contract_status"] == "CONTRACT_CONFIRMATION_REQUIRED"
                    for item in self.list_vendors()
                ),
            },
            "catalog": self.public_catalog(),
            "accounts": [
                {
                    "id": row["id"],
                    "email": row["email"],
                    "display_name": row["display_name"],
                    "status": row["status"],
                }
                for row in accounts
            ],
            "withdrawals": withdrawal_list,
            "closures": closure_list,
            "privacy_requests": privacy_list,
            "legal_holds": hold_list,
            "compensation_cases": case_list,
            "retention_policies": self.list_retention_policies(),
            "retention_runs": [
                {
                    "id": row["id"],
                    "dry_run": bool(row["dry_run"]),
                    "status": row["status"],
                    "started_at": self._iso(row["started_at"]),
                    "completed_at": self._iso(row["completed_at"]),
                    "total_candidates": int(row["total_candidates"]),
                    "total_deleted": int(row["total_deleted"]),
                    "error": row["error"],
                    "items": [
                        {
                            "data_class": item["data_class"],
                            "retention_days": int(item["retention_days"]),
                            "candidates": int(item["candidates"]),
                            "deleted": int(item["deleted"]),
                            "held_skipped": int(item["held_skipped"]),
                        }
                        for item in run_items
                        if str(item["run_id"]) == str(row["id"])
                    ],
                }
                for row in runs
            ],
            "vendors": self.list_vendors(),
        }
