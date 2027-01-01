from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import copy
import hmac
import json
import math
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Iterable

from coresome.alerting import (
    CATEGORY_DEFINITIONS,
    DEFAULT_RECIPIENT,
    default_settings,
    public_settings,
    validate_settings,
)
from coresome.common import utc_iso
from coresome.creator_capabilities import (
    VIDEO_SCOPES, catalog_workspace, compact_workspace, complete_studio_package, editor_contract, image_contract, image_access,
    profile_enabled, studio_comparison, studio_package,
)
from coresome.inference_profiles import inference_enabled_for, matched_profile
from coresome.database import Database
from coresome.included_resources import (
    GIB,
    MIN_WORKSPACE_GIB,
    RIG2_GPU_MODEL,
    RIG2_SYSTEM_RAM_GIB,
    SYSTEM_RAM_POLICY_KEY,
    VCPUS_PER_GPU,
    CPU_FLOOR,
    cpu_range,
    effective_at,
    included_system_ram_gib,
)

from .model_recommendations import rank_configurations
from .gateway_client import GatewayClient, GatewayError
from .infra import InfraClient, InfraError
from .lifecycle import LifecycleHub, LifecycleSubscription
from .billing import BillingError, BillingPlatform
from .legal_ops import LegalOperationsError, LegalOperationsPlatform
from .balance_notifications import BalanceNotificationError
from .config import DEFAULTS
from .email_delivery import TEST_RECIPIENT, TRANSACTIONAL_IDENTITY_NAMES
from .email_identities import IMAP_IDENTITIES
from .email_inbox import UNSET, EmailInboxError, EmailInboxService
from .fiscal_thresholds import FiscalThresholdError, FiscalThresholdMonitor
from .founder_notifications import (
    FounderNotificationError,
    FounderNotificationService,
)
from .transactional_email import TransactionalEmailService
from .pricing import (
    INCLUDED_RESOURCES_ENGINE_VERSION,
    PRICING_ENGINE_VERSION,
    interval_cost,
    legacy_quote_snapshot,
    nominal_vram_gib,
    normalize_snapshot,
    public_rate_card,
    quote_snapshot,
    snapshot_from_pricing_row,
    standard_resources,
    storage_rate_breakdown,
)
from .promotions import PromotionError
from .qualification import (
    TemplateQualificationDecision,
    evaluate_template_qualification,
)
from .security import (
    ValidationError,
    generate_browser_only_placeholder_key,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    new_token,
    normalize_email,
    normalize_recovery_code,
    privacy_hash,
    ssh_fingerprint,
    token_hash,
    totp_provisioning_uri,
    validate_display_name,
    validate_password,
    validate_ssh_key_name,
    verify_password,
    verify_totp,
)


ACTIVE_INSTANCE_STATUSES = {
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
}

QUALIFIED_TEMPLATE_STATES = {
    "internal-qualified",
    "production-qualified",
}

SUPPORT_CATEGORIES = {
    "technical_issue": "Technical issue",
    "deployment_issue": "Deployment issue",
    "billing": "Billing",
    "account_security": "Account and security",
    "general_inquiry": "General inquiry",
}
SUPPORT_FEEDBACK_SUBJECTS = {
    "dashboard": "Founding Beta feedback · Dashboard",
    "deployment": "Founding Beta feedback · Deployment",
}

SUPPORT_STATUSES = {
    "OPEN": "Open",
    "WAITING_FOR_SUPPORT": "Waiting for support",
    "WAITING_FOR_CUSTOMER": "Waiting for customer",
    "RESOLVED": "Resolved",
    "CLOSED": "Closed",
}

SUPPORT_MESSAGE_LIMIT = 200

MODEL_BENCHMARKS = {
    "NVIDIA GeForce RTX 4080": {
        "cuda_memory_copy_gbps": "610–635",
        "host_to_device_up_to_gbps": "7.8",
        "note": "Measured on Rig 1 with the validated CUDA probe.",
    },
    "NVIDIA GeForce RTX 4080 SUPER": {
        "cuda_memory_copy_gbps": "610–635",
        "host_to_device_up_to_gbps": "7.8",
        "note": "Measured on Rig 1 with the validated CUDA probe.",
    },
    "NVIDIA GeForce RTX 4090": {
        "cuda_memory_copy_gbps": "927–928",
        "host_to_device_up_to_gbps": "15.4",
        "nccl_all_reduce_4gpu_gbps": "2.92",
        "note": "Four-GPU PyTorch/NCCL and single-GPU CUDA qualification passed.",
    },
    "NVIDIA GeForce RTX 5080": {
        "cuda_memory_copy_gbps": "821–823",
        "host_to_device_up_to_gbps": "10.7",
        "nccl_all_reduce_2gpu_gbps": "3.85",
        "note": "Two-GPU shared-PCIe PyTorch/NCCL and single-GPU CUDA qualification passed.",
    },
}


def _portable_project_contract(config, user_id, host_id, model_id, gpu_count, contract):
    """Only mark new deployments explicitly selected by the operator."""
    settings = config.get("creator_portability")
    if not isinstance(settings, dict) or settings.get("enabled") is not True:
        return contract
    if (not model_id or not profile_enabled(settings, user_id, host_id, model_id, gpu_count)
            or contract.get("template_id") != "comfyui-video"
            or contract.get("gpu_count") != gpu_count
            or contract.get("signature_required") is not True
            or contract.get("sbom_required") is not True):
        return contract
    return {**contract, "creator_portability": True}


class ServiceError(RuntimeError):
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


def _reserve_error(balance: Decimal, required: Decimal) -> ServiceError:
    def amount(value: Decimal) -> str:
        whole, _, fraction = format(value, "f").partition(".")
        return whole + "." + fraction.rstrip("0").ljust(2, "0")

    return ServiceError(
        402, "INSUFFICIENT_SERVICE_CREDIT",
        f"This configuration needs a minimum runtime reserve of USD {amount(required)}. "
        f"You have USD {amount(balance)} in spendable credit. Check your balance in Usage & billing.",
        {"minimum_reserve_usd": amount(required), "spendable_credit_usd": amount(balance)},
    )


def _legacy_video_studio(row, contract: dict) -> bool:
    """The first video rentals predate the editor and creator_studio flags."""
    if (row["template_id"] != "comfyui-video" or contract.get("template_id") != row["template_id"]
            or contract.get("signature_required") is not True or contract.get("sbom_required") is not True):
        return False
    pins = contract.get("cache_revisions") or {}
    return any(
        (row["host_id"], row["model_id"], contract.get("gpu_count")) == (scope.host, scope.model_id, scope.count)
        and contract.get("gpu_model") == "NVIDIA GeForce " + scope.gpu
        and (contract.get("image_digest"), contract.get("registry_digest")) in scope.runtime_images
        and all(pins.get(key) == revision for key, revision in scope.caches)
        for scope in VIDEO_SCOPES
    )


def _saved_product(row) -> dict[str, str] | None:
    """Display identity from the accepted deployment, independent of today's catalog and access."""
    template_id = row["template_id"]
    if template_id not in {"comfyui-image", "comfyui-video"}:
        return None
    contract = json.loads(row["qualification_json"] or "{}") or {}
    model = json.loads(row["model_snapshot_json"] or "{}") or {}
    configuration = model.get("configuration") or {}
    if template_id == "comfyui-image" and (contract.get("image_studio") or configuration.get("image_studio")):
        return dict(id="image-studio", name="Coresome Image Studio", action_label="Open Image Studio",
                    summary="Generate, edit and export images in one workspace.")
    # Earlier Video Studio deployments predate the multitrack editor grant.
    # Their immutable model or configuration limits identify the studio.
    if (contract.get("creator_editor") or contract.get("creator_studio") is True
            or contract.get("creator_portability") is True
            or any((item.get("limits") or {}).get("creator_studio") is True for item in (configuration, model))
            or _legacy_video_studio(row, contract)):
        return dict(id="creator-studio", name="Coresome Video Studio", action_label="Open Video Studio",
                    summary="Create and edit media in your saved workspace.")
    return dict(id="comfyui", name="ComfyUI", action_label="Open ComfyUI",
                summary="Run the selected standalone workflow.")


class CommercialService:
    def __init__(
        self,
        config: dict[str, Any],
        *,
        infra: InfraClient | None = None,
        gateway: GatewayClient | None = None,
    ) -> None:
        # Preserve the caller's configuration object reference: existing
        # deployment and test harnesses intentionally update non-secret
        # settings (for example public_ssh) after construction.
        if not isinstance(config, dict):
            raise RuntimeError("commercial config must be an object")
        for default_key, default_value in DEFAULTS.items():
            config.setdefault(default_key, copy.deepcopy(default_value))
        for nested_key in ("legal_company", "billing", "payments", "invoicing", "email_delivery", "legal_operations"):
            provided = config.get(nested_key)
            if isinstance(provided, dict):
                config[nested_key] = {
                    **copy.deepcopy(DEFAULTS[nested_key]),
                    **provided,
                }
        self.config = config
        self.database = Database(
            self.config["database"], self.config["migrations_dir"]
        )
        self.database.migrate()
        self.infra = infra or InfraClient(self.config["infra"])
        signing_key_file = config.get("quote_signing_key_file")
        if signing_key_file:
            signing_material = Path(signing_key_file).read_bytes().strip()
        elif isinstance(self.infra, InfraClient):
            signing_material = self.infra.token.encode()
        else:
            signing_material = b""
        self._quote_signing_key = (
            hmac.digest(signing_material, b"coresome/deployment-quote/v1", "sha256")
            if len(signing_material) >= 32 else b""
        )
        if config.get("adaptive_cpu_effective_at") and not self._quote_signing_key:
            raise RuntimeError("Adaptive CPU requires a configured quote signing key")

        gateway_config = self.config.get("gateway")
        self.gateway = (
            gateway
            if gateway is not None
            else (GatewayClient(gateway_config) if gateway_config else None)
        )
        self._dummy_password_hash = hash_password(new_token())
        self._background_lock = threading.Lock()
        self._usage_sync_lock = threading.Lock()
        self._catalog_overview_lock = threading.Lock()
        self._catalog_overview_inflight: Future[dict[str, Any]] | None = None
        self._last_usage_sync_completed_at = 0.0
        self._last_fiscal_threshold_evaluation_at = 0.0
        self._last_commercial_observations_at = 0.0
        self._workspace_live_lock = threading.Lock()
        self._workspace_live_cache: dict[str, tuple[float, bool]] = {}
        self.lifecycle_hub = LifecycleHub(
            max_total=int(config.get("sse_max_connections_total", 24)),
            max_per_user=int(config.get("sse_max_connections_per_user", 2)),
        )
        self.billing = BillingPlatform(self.database, self.config)
        self.legal = self.billing.legal
        self.legal.bind_billing(self.billing)
        self.promotions = self.billing.promotions
        self.transactional_email = TransactionalEmailService(
            self.database, self.config
        )
        from .discovery import Discovery
        self.discovery = Discovery(self, signing_material)
        self.transactional_email.early_links = self.discovery.links
        self.transactional_email.welcome_activation = self.discovery.activation_link
        self.founder_notifications = FounderNotificationService(
            self.database,
            self.transactional_email,
            self.config,
            clock=self._now,
        )
        if hasattr(self.infra, "submit_founder_relay") and hasattr(
            self.infra, "founder_relay_status"
        ):
            self.founder_notifications.configure_remote_relay(
                submit=self.infra.submit_founder_relay,
                status=self.infra.founder_relay_status,
            )
        self.billing.founder_notifications = self.founder_notifications
        self.billing.balance_notifications.founder_notifications = (
            self.founder_notifications
        )
        if self.legal.schema_ready:
            self.legal.ensure_contract_change_notices(
                self.transactional_email
            )
        self.email_inbox = EmailInboxService(
            self.database, self.transactional_email, self.config
        )
        self.fiscal_thresholds = FiscalThresholdMonitor(
            self.database,
            self.config,
            email_service=self.transactional_email,
            clock=self._now,
        )
        self.billing.set_threshold_monitor(self.fiscal_thresholds)

    @staticmethod
    def _now() -> float:
        return time.time()

    def _connection(self) -> sqlite3.Connection:
        return self.database.connect()

    @staticmethod
    def _raise_billing(error: BillingError) -> None:
        raise ServiceError(
            error.status,
            error.code,
            str(error),
            details=error.details,
        ) from error

    @staticmethod
    def _raise_promotion(error: PromotionError) -> None:
        raise ServiceError(
            error.status,
            error.code,
            str(error),
            details=error.details,
        ) from error

    @staticmethod
    def _raise_founder(error: FounderNotificationError) -> None:
        raise ServiceError(
            error.status,
            error.code,
            str(error),
            details=error.details,
        ) from error

    @staticmethod
    def _raise_legal(error: LegalOperationsError) -> None:
        raise ServiceError(
            error.status,
            error.code,
            str(error),
            details=error.details,
        ) from error

    def _queue_account_notification(
        self,
        connection: sqlite3.Connection,
        user: Any,
        *,
        template: str,
        variables: dict[str, Any],
        deduplication_key: str,
        now: float,
        identity: str = "noreply",
    ) -> bool:
        try:
            if template.startswith("deployment_") and variables.get("deployment_id"):
                saved = connection.execute(
                    "SELECT template_id, host_id, model_id, qualification_json, model_snapshot_json FROM deployments "
                    "WHERE id = ? AND user_id = ?", (variables["deployment_id"], user["id"]),
                ).fetchone()
                product = _saved_product(saved) if saved else None
                if product:
                    variables = {**variables, "application_name": product["name"]}
            return self.transactional_email.queue_account_email(
                connection,
                user_id=str(user["id"]),
                recipient_email=str(user["email"]),
                template=template,
                variables=variables,
                deduplication_key=deduplication_key,
                now=now,
                identity=identity,
            )
        except Exception:
            # An email-template or outbox failure must not abort an already
            # authorized account, billing, deployment or security operation.
            return False

    def _available_funding_balance(
        self, connection: sqlite3.Connection, user_id: str
    ) -> Decimal:
        return self.billing.spendable_balance_usd(connection, user_id)

    def _refresh_balance_notifications(self, user_id: str) -> None:
        try:
            self.billing.balance_notifications.evaluate_user(user_id)
        except Exception:
            # Customer lifecycle operations are already committed. Warning
            # reconciliation is durable and retried by the background worker.
            pass

    def _audit(
        self,
        connection: sqlite3.Connection,
        action: str,
        *,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        target_type: str | None = None,
        target_id: str | None = None,
        outcome: str = "success",
        ip_hash: str = "",
        user_agent: str = "",
        detail: dict[str, Any] | None = None,
        now: float | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events(
                actor_user_id, actor_role, action, target_type, target_id,
                outcome, ip_hash, user_agent, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_user_id,
                actor_role,
                action,
                target_type,
                target_id,
                outcome,
                ip_hash,
                user_agent[:240],
                json.dumps(detail or {}, sort_keys=True),
                now or self._now(),
            ),
        )

    def _user_public(self, row: sqlite3.Row) -> dict[str, Any]:
        status = row["status"]
        user = {
            "id": row["id"],
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "status": status,
            "email_verified": bool(row["email_verified"]),
            "can_deploy": (
                row["role"] == "admin"
                or (status == "APPROVED" and bool(row["email_verified"]))
            ),
            "theme_preference": (
                str(row["theme_preference"])
                if "theme_preference" in row.keys()
                and str(row["theme_preference"]) in {"light", "dark"}
                else "dark"
            ),
            "created_at": self._iso(row["created_at"]),
            "approved_at": self._iso(row["approved_at"]),
            "last_login_at": self._iso(row["last_login_at"]),
            "mfa_enabled": bool(
                row["mfa_enrolled_at"]
                if "mfa_enrolled_at" in row.keys()
                else None
            ),
            "closed_at": (
                self._iso(row["closed_at"])
                if "closed_at" in row.keys()
                else None
            ),
        }
        if row["role"] == "admin":
            user["admin_origin"] = str(
                self.config.get("public_origin")
                or self.config.get("admin_origin")
                or ""
            ).rstrip("/")
        return user

    def _require_financial_admin(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth, admin=True)
        connection = self._connection()
        try:
            row = connection.execute(
                "SELECT id, email, display_name, role, mfa_enrolled_at "
                "FROM users WHERE id = ? AND role = 'admin'",
                (user["id"],),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise ServiceError(404, "ADMIN_NOT_FOUND", "Administrator not found")
        if row["mfa_enrolled_at"] is None:
            raise ServiceError(
                403,
                "ADMIN_MFA_REQUIRED",
                "Enroll administrator MFA before viewing or changing financial records",
            )
        return {
            "id": str(row["id"]),
            "email": str(row["email"]),
            "display_name": str(row["display_name"]),
            "role": str(row["role"]),
        }

    def _auth_context(
        self, connection: sqlite3.Connection, row: sqlite3.Row
    ) -> dict[str, Any]:
        return {
            "session_hash": row["token_hash"],
            "csrf_hash": row["csrf_hash"],
            "session_created_at": float(row["created_at"]),
            "session_expires_at": float(row["expires_at"]),
            "user": self._user_public(row),
        }

    def register(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        if self.config.get("registration_mode") != "invite":
            raise ServiceError(
                403,
                "REGISTRATION_DISABLED",
                "Registration is disabled; an internal invitation is required",
            )
        try:
            email = normalize_email(payload.get("email"))
            display_name = validate_display_name(payload.get("display_name"))
            password = validate_password(payload.get("password"))
            confirmation = payload.get("confirm_password")
            if not isinstance(confirmation, str) or not hmac.compare_digest(
                password.encode("utf-8"), confirmation.encode("utf-8")
            ):
                raise ServiceError(
                    400,
                    "PASSWORD_MISMATCH",
                    "Passwords do not match",
                )
            invite_code = str(payload.get("invite_code") or "").strip()
        except ValidationError as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        if len(invite_code) < 20:
            raise ServiceError(
                403, "INVITE_REQUIRED", "A valid internal invitation is required"
            )
        try:
            self.legal.validate_registration_acceptance(payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        now = self._now()
        user_id = f"usr-{uuid.uuid4()}"
        password_hash = hash_password(password)
        registration_rate_key = "register:" + (
            ip_hash
            if re.fullmatch(r"[0-9a-f]{64}", ip_hash or "")
            else token_hash(email)
        )
        pending_welcome = False
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._rate_limit_check(
                    connection, registration_rate_key, now
                )
                invite = self.promotions.invitation_for_redemption(
                    connection,
                    token_hash(invite_code),
                    email=email,
                    now=now,
                )
                if invite is None:
                    raise ServiceError(
                        403,
                        "INVITE_REQUIRED",
                        "A valid internal invitation is required",
                    )
                existing = connection.execute(
                    "SELECT id FROM users WHERE email = ?", (email,)
                ).fetchone()
                if existing is None:
                    connection.execute(
                        """
                        INSERT INTO users(
                            id, email, display_name, password_hash, role, status,
                            email_verified, theme_preference, created_at, updated_at,
                            approved_at
                        ) VALUES (?, ?, ?, ?, 'customer', 'APPROVED', 0, 'dark', ?, ?, ?)
                        """,
                        (
                            user_id,
                            email,
                            display_name,
                            password_hash,
                            now,
                            now,
                            now,
                        ),
                    )
                    try:
                        self.legal.record_registration_acceptances(
                            connection,
                            user_id=user_id,
                            ip_hash=ip_hash,
                            user_agent=user_agent,
                            now=now,
                        )
                    except LegalOperationsError as error:
                        self._raise_legal(error)
                    try:
                        promotion = self.promotions.redeem_invitation(
                            connection,
                            invite,
                            user_id=user_id,
                            now=now,
                            redeemer_email=email,
                        )
                    except PromotionError as error:
                        self._raise_promotion(error)
                    pending_welcome = bool(promotion and promotion.get("pending_verification"))
                    if invite["campaign_id"] is not None and not (
                        pending_welcome or (promotion and promotion.get("granted"))
                    ):
                        raise ServiceError(
                            409,
                            "INVITATION_UNAVAILABLE",
                            "This invitation is invalid, expired, revoked, or already redeemed",
                        )
                    verification = self.discovery.activation_token(user_id) if pending_welcome else new_token()
                    verification_ttl = max(
                        300,
                        min(
                            int(self.config.get("email_verification_token_ttl_s", 3600)),
                            86400,
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO account_tokens(
                            token_hash, user_id, purpose, created_at, expires_at
                        ) VALUES (?, ?, 'verify_email', ?, ?)
                        """,
                        (token_hash(verification), user_id, now, now + verification_ttl),
                    )
                    queued = self._queue_account_notification(
                        connection,
                        {"id": user_id, "email": email, "display_name": display_name},
                        template="email_verification",
                        variables={
                            "display_name": display_name,
                            **({"pending_welcome": True} if pending_welcome else {"token": verification}),
                            "verification_ttl": verification_ttl,
                        },
                        deduplication_key=f"verify_email:{user_id}",
                        now=now,
                    )
                    if pending_welcome and not queued:
                        raise ServiceError(503, "MAIL_UNAVAILABLE", "Please try again when verification email is available.")
                    if invite["campaign_id"] is None:
                        # The legacy internal-invite API remains available only
                        # to isolated operator tooling. Public campaign
                        # invitations are claimed by redeem_invitation itself.
                        claimed = connection.execute(
                            "UPDATE invitations SET used_by = ?, used_at = ? "
                            "WHERE code_hash = ? AND used_at IS NULL "
                            "AND revoked_at IS NULL AND expires_at > ?",
                            (user_id, now, token_hash(invite_code), now),
                        )
                        if claimed.rowcount != 1:
                            raise ServiceError(
                                403,
                                "INVITE_REQUIRED",
                                "A valid internal invitation is required",
                            )
                    self._audit(
                        connection,
                        "account.register",
                        actor_user_id=user_id,
                        actor_role="customer",
                        target_type="account",
                        target_id=user_id,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={
                            "status": "APPROVED",
                            "approval_source": "invitation",
                        },
                        now=now,
                    )
                    self._audit(
                        connection,
                        "account.approved",
                        actor_user_id=user_id,
                        actor_role="customer",
                        target_type="account",
                        target_id=user_id,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={
                            "source": "invitation",
                            "invitation_id": str(invite["code_hash"])[:16],
                            "campaign_id": invite["campaign_id"],
                        },
                        now=now,
                    )
                    self.founder_notifications.capture_registration(
                        connection,
                        user_id=user_id,
                        invitation=invite,
                        promotion=promotion,
                        now=now,
                    )
                    if promotion and promotion.get("granted"):
                        self._record_grant(connection, user_id, invite, promotion, ip_hash, user_agent, now)
                    connection.execute(
                        "DELETE FROM auth_rate_limits WHERE key = ?",
                        (registration_rate_key,),
                    )
        except ServiceError as error:
            if error.code == "INVITE_REQUIRED":
                with self.database.transaction(connection):
                    self._login_failed(
                        connection, registration_rate_key, now
                    )
                    self._audit(
                        connection,
                        "account.register",
                        target_type="invite",
                        outcome="rejected",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"reason": "invalid_invite"},
                        now=now,
                    )
            raise
        finally:
            connection.close()
        if pending_welcome:
            return {
                "accepted": True, "pending_verification": True,
                "message": "Check your inbox. Verify your account email to activate your $10 in complimentary compute credits.",
            }
        # Avoid account enumeration. A valid invitation is the approval
        # decision; email verification remains a separate security gate.
        return {
            "accepted": True,
            "message": (
                "Account activated. Check your email to verify your address, "
                "then sign in to access your dashboard, promotional credit and "
                "eligible GPU deployment."
            ),
        }

    def _record_grant(self, connection, user_id, invite, promotion, ip_hash, user_agent, now):
        self._audit(
            connection,
            "promotion.granted",
            actor_user_id=user_id,
            actor_role="customer",
            target_type="promotional_grant",
            target_id=str(promotion["grant_id"]),
            ip_hash=ip_hash,
            user_agent=user_agent,
            detail={
                "campaign_id": promotion["campaign_id"],
                "credit_exact_usd": promotion["credit_exact_usd"],
                "expires_at": promotion["expires_at"],
            },
            now=now,
        )
        self.founder_notifications.capture_invitation_redemption(
            connection,
            user_id=user_id,
            invitation=invite,
            promotion=promotion,
            now=now,
        )

    def _rate_limit_check(
        self, connection: sqlite3.Connection, key: str, now: float
    ) -> str:
        row = connection.execute(
            "SELECT * FROM auth_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        if row and row["blocked_until"] and row["blocked_until"] > now:
            raise ServiceError(
                429,
                "RATE_LIMITED",
                "Too many login attempts. Try again after the lockout period.",
            )
        window = float(self.config.get("login_window_s", 900))
        if row is None or row["window_started_at"] + window <= now:
            connection.execute(
                """
                INSERT INTO auth_rate_limits(
                    key, attempts, window_started_at, blocked_until
                ) VALUES (?, 0, ?, NULL)
                ON CONFLICT(key) DO UPDATE SET
                    attempts = 0,
                    window_started_at = excluded.window_started_at,
                    blocked_until = NULL
                """,
                (key, now),
            )
        return key

    def _login_rate_check(
        self, connection: sqlite3.Connection, email: str, now: float
    ) -> str:
        return self._rate_limit_check(
            connection, "login:" + token_hash(email), now
        )

    def _login_failed(
        self, connection: sqlite3.Connection, key: str, now: float
    ) -> None:
        row = connection.execute(
            "SELECT attempts FROM auth_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        attempts = int(row["attempts"] if row else 0) + 1
        maximum = int(self.config.get("login_max_attempts", 5))
        blocked_until = (
            now + float(self.config.get("login_lockout_s", 900))
            if attempts >= maximum
            else None
        )
        connection.execute(
            """
            UPDATE auth_rate_limits
            SET attempts = ?, blocked_until = ?
            WHERE key = ?
            """,
            (attempts, blocked_until, key),
        )

    def _verify_second_factor(
        self,
        connection: sqlite3.Connection,
        user: sqlite3.Row,
        code: object,
        now: float,
    ) -> tuple[str, int | None]:
        """Consume one valid TOTP or recovery code and apply shared MFA limits."""
        supplied = str(code or "").strip()[:64]
        rate_key = "mfa:" + str(user["id"])
        self._rate_limit_check(connection, rate_key, now)
        match = verify_totp(
            str(user["mfa_secret"] or ""),
            supplied,
            timestamp=now,
        )
        previous_step = (
            int(user["mfa_last_used_step"])
            if user["mfa_last_used_step"] is not None
            else -1
        )
        if match is not None and match > previous_step:
            return "totp", match
        normalized = normalize_recovery_code(supplied)
        if re.fullmatch(r"[0-9a-f]{32}", normalized):
            recovery = connection.execute(
                """
                SELECT id FROM mfa_recovery_codes
                WHERE user_id = ? AND code_hash = ? AND used_at IS NULL
                """,
                (user["id"], token_hash(normalized)),
            ).fetchone()
            if recovery is not None:
                connection.execute(
                    "UPDATE mfa_recovery_codes SET used_at = ? WHERE id = ?",
                    (now, recovery["id"]),
                )
                return "recovery_code", None
        self._login_failed(connection, rate_key, now)
        return "", None

    def login(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        try:
            email = normalize_email(payload.get("email"))
        except ValidationError:
            email = str(payload.get("email") or "").strip().lower()[:254]
        password = str(payload.get("password") or "")[:256]
        mfa_code = str(payload.get("mfa_code") or "").strip()[:64]
        now = self._now()
        connection = self._connection()
        invalid = False
        mfa_required = False
        mfa_failed = False
        result: dict[str, Any] | None = None
        try:
            with self.database.transaction(connection):
                rate_key = self._login_rate_check(connection, email, now)
                user = connection.execute(
                    "SELECT * FROM users WHERE email = ?", (email,)
                ).fetchone()
                stored = (
                    user["password_hash"]
                    if user is not None
                    else self._dummy_password_hash
                )
                valid = verify_password(password, stored)
                if user is None or not valid:
                    self._login_failed(connection, rate_key, now)
                    if user is not None:
                        connection.execute(
                            """
                            UPDATE users
                            SET failed_login_count = failed_login_count + 1,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (now, user["id"]),
                        )
                    self._audit(
                        connection,
                        "auth.login",
                        actor_user_id=user["id"] if user is not None else None,
                        actor_role=user["role"] if user is not None else None,
                        target_type="account",
                        target_id=user["id"] if user is not None else None,
                        outcome="failed",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"email_hash": token_hash(email)},
                        now=now,
                    )
                    invalid = True
                if not invalid:
                    mfa_method = ""
                    mfa_step: int | None = None
                    mfa_rate_key: str | None = None
                    mfa_valid = True
                    if user["role"] == "admin" and user["mfa_enrolled_at"]:
                        if not mfa_code:
                            mfa_required = True
                            mfa_valid = False
                        else:
                            mfa_rate_key = "mfa:" + str(user["id"])
                            mfa_method, mfa_step = self._verify_second_factor(
                                connection, user, mfa_code, now
                            )
                            if not mfa_method:
                                self._audit(
                                    connection,
                                    "auth.mfa",
                                    actor_user_id=user["id"],
                                    actor_role=user["role"],
                                    target_type="account",
                                    target_id=user["id"],
                                    outcome="failed",
                                    ip_hash=ip_hash,
                                    user_agent=user_agent,
                                    detail={"reason": "invalid_code"},
                                    now=now,
                                )
                                mfa_valid = False
                                mfa_failed = True
                                invalid = True
                    if mfa_valid:
                        connection.execute(
                            "DELETE FROM auth_rate_limits WHERE key = ?",
                            (rate_key,),
                        )
                        if mfa_rate_key:
                            connection.execute(
                                "DELETE FROM auth_rate_limits WHERE key = ?",
                                (mfa_rate_key,),
                            )
                        session_token = new_token(32)
                        csrf_token = new_token(24)
                        ttl = int(self.config.get("session_ttl_s", 28_800))
                        connection.execute(
                            """
                            INSERT INTO sessions(
                                token_hash, user_id, csrf_hash, created_at,
                                last_seen_at, expires_at, ip_hash, user_agent
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                token_hash(session_token),
                                user["id"],
                                token_hash(csrf_token),
                                now,
                                now,
                                now + ttl,
                                ip_hash,
                                user_agent[:240],
                            ),
                        )
                        connection.execute(
                            """
                            UPDATE users
                            SET failed_login_count = 0, login_locked_until = NULL,
                                last_login_at = ?, updated_at = ?,
                                mfa_last_used_step = COALESCE(?, mfa_last_used_step)
                            WHERE id = ?
                            """,
                            (now, now, mfa_step, user["id"]),
                        )
                        login_detail = (
                            {"mfa": mfa_method} if mfa_method else {}
                        )
                        self._audit(
                            connection,
                            "auth.login",
                            actor_user_id=user["id"],
                            actor_role=user["role"],
                            target_type="account",
                            target_id=user["id"],
                            ip_hash=ip_hash,
                            user_agent=user_agent,
                            detail=login_detail,
                            now=now,
                        )
                        signed_in_at = datetime.fromtimestamp(
                            now, timezone.utc
                        ).strftime("%Y-%m-%d %H:%M UTC")
                        self._queue_account_notification(
                            connection,
                            user,
                            template="login_notification",
                            variables={
                                "display_name": user["display_name"],
                                "message": (
                                    "A new browser session was created for your "
                                    f"Coresome account at {signed_in_at}."
                                ),
                            },
                            deduplication_key=(
                                "login_notification:"
                                + str(user["id"])
                                + ":"
                                + token_hash(ip_hash or user_agent or "session")[:16]
                                + ":"
                                + str(int(now // 3600))
                            ),
                            now=now,
                        )
                        result = {
                            "session_token": session_token,
                            "csrf_token": csrf_token,
                            "expires_at": now + ttl,
                            "mfa_verified_at": now if mfa_method else None,
                            "user": self._user_public(user),
                        }
        finally:
            connection.close()
        if mfa_required:
            raise ServiceError(
                401,
                "MFA_REQUIRED",
                "Enter a six-digit authenticator code or a recovery code",
            )
        if mfa_failed:
            raise ServiceError(
                401,
                "INVALID_MFA_CODE",
                "The authenticator or recovery code is invalid",
            )
        if invalid or result is None:
            raise ServiceError(
                401, "INVALID_CREDENTIALS", "Email or password is incorrect"
            )
        return result

    def authenticate(self, session_token: str | None) -> dict[str, Any] | None:
        if not session_token or len(session_token) > 256:
            return None
        now = self._now()
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT s.token_hash, s.csrf_hash, s.created_at, s.last_seen_at,
                       s.expires_at, s.revoked_at, u.*
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash(session_token),),
            ).fetchone()
            if row is None or row["revoked_at"] is not None or row["expires_at"] <= now:
                return None
            idle = float(self.config.get("session_idle_s", 7_200))
            if row["last_seen_at"] + idle <= now:
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE token_hash = ?",
                    (now, row["token_hash"]),
                )
                return None
            if now - row["last_seen_at"] >= 60:
                connection.execute(
                    "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                    (now, row["token_hash"]),
                )
            return self._auth_context(connection, row)
        finally:
            connection.close()

    def logout(
        self,
        auth: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> None:
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE token_hash = ?",
                    (self._now(), auth["session_hash"]),
                )
                self._revoke_workspace_rows(
                    connection,
                    reason="logout",
                    session_hash=auth["session_hash"],
                    now=self._now(),
                )
                self._audit(
                    connection,
                    "auth.logout",
                    actor_user_id=auth["user"]["id"],
                    actor_role=auth["user"]["role"],
                    target_type="account",
                    target_id=auth["user"]["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                )
        finally:
            connection.close()
        self._notify_gateway_revocation(
            session_hash=auth["session_hash"], reason="logout"
        )

    def forgot_password(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        try:
            email = normalize_email(payload.get("email"))
        except ValidationError:
            return {
                "accepted": True,
                "message": "If the account exists, a reset request was recorded.",
            }
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                suppressed = False
                for rate_key in (
                    "password-reset-ip:" + token_hash(ip_hash or "unknown")[:32],
                    "password-reset-email:" + token_hash(email)[:32],
                ):
                    try:
                        self._rate_limit_check(connection, rate_key, now)
                        self._login_failed(connection, rate_key, now)
                    except ServiceError:
                        suppressed = True
                        break
                user = (
                    connection.execute(
                        "SELECT id, role, email, display_name FROM users WHERE email = ?",
                        (email,),
                    ).fetchone()
                    if not suppressed
                    else None
                )
                if not suppressed and user is not None:
                    token = new_token()
                    reset_ttl = max(
                        300,
                        min(
                            int(self.config.get("password_reset_token_ttl_s", 3600)),
                            7200,
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO account_tokens(
                            token_hash, user_id, purpose, created_at, expires_at
                        ) VALUES (?, ?, 'reset_password', ?, ?)
                        """,
                        (
                            token_hash(token),
                            user["id"],
                            now,
                            now + reset_ttl,
                        ),
                    )
                    self._queue_account_notification(
                        connection,
                        user,
                        template="password_reset",
                        variables={
                            "display_name": user["display_name"],
                            "token": token,
                        },
                        deduplication_key=(
                            "password_reset:"
                            + str(user["id"])
                            + ":"
                            + token_hash(token)[:16]
                        ),
                        now=now,
                    )
                    self._audit(
                        connection,
                        "auth.password_reset_requested",
                        actor_user_id=user["id"],
                        actor_role=user["role"],
                        target_type="account",
                        target_id=user["id"],
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        now=now,
                    )
        finally:
            connection.close()
        return {
            "accepted": True,
            "message": "If the account exists, a reset request was recorded.",
        }

    def reset_password(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        token = str(payload.get("token") or "").strip()
        try:
            password = validate_password(payload.get("new_password"))
        except ValidationError as error:
            raise ServiceError(400, "INVALID_PASSWORD", str(error)) from error
        if len(token) < 20:
            raise ServiceError(400, "INVALID_TOKEN", "Reset token is invalid or expired")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT t.user_id, u.role, u.email, u.display_name
                    FROM account_tokens t
                    JOIN users u ON u.id = t.user_id
                    WHERE t.token_hash = ? AND t.purpose = 'reset_password'
                      AND t.used_at IS NULL AND t.expires_at > ?
                    """,
                    (token_hash(token), now),
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        400, "INVALID_TOKEN", "Reset token is invalid or expired"
                    )
                connection.execute(
                    "UPDATE account_tokens SET used_at = ? WHERE token_hash = ?",
                    (now, token_hash(token)),
                )
                connection.execute(
                    """
                    UPDATE users
                    SET password_hash = ?, failed_login_count = 0,
                        login_locked_until = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (hash_password(password), now, row["user_id"]),
                )
                connection.execute(
                    "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now, row["user_id"]),
                )
                self._audit(
                    connection,
                    "auth.password_reset",
                    actor_user_id=row["user_id"],
                    actor_role=row["role"],
                    target_type="account",
                    target_id=row["user_id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
                self.transactional_email.queue_account_email(
                    connection,
                    user_id=row["user_id"],
                    recipient_email=row["email"],
                    template="password_changed",
                    variables={"display_name": row["display_name"]},
                    deduplication_key="password_changed:"
                    + str(row["user_id"])
                    + ":"
                    + str(int(now * 1000)),
                    now=now,
                )
                self.transactional_email.queue_account_email(
                    connection,
                    user_id=row["user_id"],
                    recipient_email=row["email"],
                    template="security_notification",
                    variables={
                        "display_name": row["display_name"],
                        "title": "Coresome password changed",
                        "message": "Your Coresome password was changed and existing browser sessions were revoked.",
                    },
                    deduplication_key="security_password_changed:"
                    + str(row["user_id"])
                    + ":"
                    + str(int(now * 1000)),
                    now=now,
                )
        finally:
            connection.close()
        return {"reset": True}

    def verify_email(
        self, payload: dict[str, Any], *, ip_hash: str = "", user_agent: str = ""
    ) -> dict[str, Any]:
        token = str(payload.get("token") or "").strip()
        if len(token) < 20:
            raise ServiceError(400, "INVALID_TOKEN", "Verification token is invalid")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT t.user_id, u.role, u.email, u.display_name
                    FROM account_tokens t
                    JOIN users u ON u.id = t.user_id
                    WHERE t.token_hash = ? AND t.purpose = 'verify_email'
                      AND t.used_at IS NULL AND t.expires_at > ?
                    """,
                    (token_hash(token), now),
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        400, "INVALID_TOKEN", "Verification token is invalid"
                    )
                consumed = connection.execute(
                    "UPDATE account_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL",
                    (now, token_hash(token)),
                )
                if consumed.rowcount != 1:
                    raise ServiceError(400, "INVALID_TOKEN", "Verification token is invalid")
                connection.execute(
                    "UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?",
                    (now, row["user_id"]),
                )
                try:
                    welcome = self.promotions.activate_welcome(connection, row["user_id"], now)
                except PromotionError as error:
                    self._raise_promotion(error)
                if welcome:
                    invite, promotion = welcome
                    self._record_grant(connection, row["user_id"], invite, promotion, ip_hash, user_agent, now)
                self._audit(
                    connection,
                    "account.email_verified",
                    actor_user_id=row["user_id"],
                    actor_role=row["role"],
                    target_type="account",
                    target_id=row["user_id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
                self.transactional_email.queue_account_email(
                    connection,
                    user_id=row["user_id"],
                    recipient_email=row["email"],
                    template="welcome",
                    variables={"display_name": row["display_name"], "welcome_credit": bool(welcome)},
                    deduplication_key="welcome:" + str(row["user_id"]),
                    now=now,
                )
                self.transactional_email.queue_account_email(
                    connection,
                    user_id=row["user_id"],
                    recipient_email=row["email"],
                    template="security_notification",
                    variables={
                        "display_name": row["display_name"],
                        "title": "Email verified",
                        "message": "The email address for your Coresome account was verified.",
                    },
                    deduplication_key="security_email_verified:"
                    + str(row["user_id"]),
                    now=now,
                )
        finally:
            connection.close()
        return {"verified": True, **({"welcome_credit_usd": 10, "activated_user_id": row["user_id"]} if welcome else {})}

    def _admin_mfa_account(
        self, connection: sqlite3.Connection, email: str
    ) -> sqlite3.Row:
        try:
            normalized = normalize_email(email)
        except ValidationError as error:
            raise ServiceError(
                400, "INVALID_INPUT", "Enter a valid administrator email"
            ) from error
        row = connection.execute(
            "SELECT * FROM users WHERE email = ? AND role = 'admin'",
            (normalized,),
        ).fetchone()
        if row is None:
            raise ServiceError(
                404, "ADMIN_NOT_FOUND", "Administrator account not found"
            )
        return row

    def admin_mfa_begin(
        self,
        email: str,
        *,
        actor_user_id: str | None = None,
        actor_role: str = "operator",
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        now = self._now()
        secret = generate_totp_secret()
        ttl = max(
            120,
            min(3600, int(self.config.get("mfa_enrollment_ttl_s", 900))),
        )
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                user = self._admin_mfa_account(connection, email)
                if user["status"] != "APPROVED":
                    raise ServiceError(
                        409,
                        "ADMIN_NOT_ACTIVE",
                        "Only an approved administrator can enroll MFA",
                    )
                connection.execute(
                    """
                    UPDATE users
                    SET mfa_pending_secret = ?, mfa_pending_created_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (secret, now, now, user["id"]),
                )
                self._audit(
                    connection,
                    "admin.mfa_setup_started",
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    target_type="account",
                    target_id=user["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"replacing_enabled": bool(user["mfa_enrolled_at"])},
                    now=now,
                )
        finally:
            connection.close()
        return {
            "email": user["email"],
            "secret": secret,
            "provisioning_uri": totp_provisioning_uri(secret, user["email"]),
            "expires_at": self._iso(now + ttl),
            "mfa_currently_enabled": bool(user["mfa_enrolled_at"]),
        }

    def admin_mfa_confirm(
        self,
        email: str,
        code: object,
        *,
        actor_user_id: str | None = None,
        actor_role: str = "operator",
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        now = self._now()
        ttl = max(
            120,
            min(3600, int(self.config.get("mfa_enrollment_ttl_s", 900))),
        )
        recovery_count = max(
            6, min(20, int(self.config.get("mfa_recovery_code_count", 10)))
        )
        recovery_codes = generate_recovery_codes(recovery_count)
        connection = self._connection()
        invalid_code = False
        revoked = 0
        try:
            with self.database.transaction(connection):
                user = self._admin_mfa_account(connection, email)
                if (
                    not user["mfa_pending_secret"]
                    or user["mfa_pending_created_at"] is None
                    or float(user["mfa_pending_created_at"]) + ttl < now
                ):
                    raise ServiceError(
                        409,
                        "MFA_SETUP_EXPIRED",
                        "Start administrator MFA enrollment again",
                    )
                matched_step = verify_totp(
                    str(user["mfa_pending_secret"]), code, timestamp=now
                )
                if matched_step is None:
                    self._audit(
                        connection,
                        "admin.mfa_setup_confirmed",
                        actor_user_id=actor_user_id,
                        actor_role=actor_role,
                        target_type="account",
                        target_id=user["id"],
                        outcome="failed",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"reason": "invalid_code"},
                        now=now,
                    )
                    invalid_code = True
                else:
                    connection.execute(
                        "DELETE FROM mfa_recovery_codes WHERE user_id = ?",
                        (user["id"],),
                    )
                    for recovery_code in recovery_codes:
                        connection.execute(
                            """
                            INSERT INTO mfa_recovery_codes(
                                user_id, code_hash, created_at
                            ) VALUES (?, ?, ?)
                            """,
                            (user["id"], token_hash(recovery_code), now),
                        )
                    connection.execute(
                        """
                        UPDATE users
                        SET mfa_secret = mfa_pending_secret,
                            mfa_enrolled_at = ?,
                            mfa_last_used_step = ?,
                            mfa_pending_secret = NULL,
                            mfa_pending_created_at = NULL,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now, matched_step, now, user["id"]),
                    )
                    revoked = connection.execute(
                        """
                        UPDATE sessions SET revoked_at = ?
                        WHERE user_id = ? AND revoked_at IS NULL
                        """,
                        (now, user["id"]),
                    ).rowcount
                    self._audit(
                        connection,
                        "admin.mfa_enabled",
                        actor_user_id=actor_user_id,
                        actor_role=actor_role,
                        target_type="account",
                        target_id=user["id"],
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={
                            "recovery_codes": recovery_count,
                            "sessions_revoked": revoked,
                        },
                        now=now,
                    )
        finally:
            connection.close()
        if invalid_code:
            raise ServiceError(
                400,
                "INVALID_MFA_CODE",
                "The authenticator code did not verify",
            )
        return {
            "email": user["email"],
            "enabled": True,
            "enrolled_at": self._iso(now),
            "sessions_revoked": revoked,
            "recovery_codes": recovery_codes,
        }

    def admin_mfa_reset(self, email: str, reason: object) -> dict[str, Any]:
        clean_reason = " ".join(str(reason or "").split())
        if len(clean_reason) < 3 or len(clean_reason) > 200:
            raise ServiceError(
                400,
                "INVALID_INPUT",
                "A recovery reason between 3 and 200 characters is required",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                user = self._admin_mfa_account(connection, email)
                connection.execute(
                    "DELETE FROM mfa_recovery_codes WHERE user_id = ?",
                    (user["id"],),
                )
                connection.execute(
                    """
                    UPDATE users
                    SET mfa_secret = NULL, mfa_enrolled_at = NULL,
                        mfa_last_used_step = NULL,
                        mfa_pending_secret = NULL,
                        mfa_pending_created_at = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (now, user["id"]),
                )
                revoked = connection.execute(
                    """
                    UPDATE sessions SET revoked_at = ?
                    WHERE user_id = ? AND revoked_at IS NULL
                    """,
                    (now, user["id"]),
                ).rowcount
                self._audit(
                    connection,
                    "admin.mfa_reset",
                    actor_role="operator",
                    target_type="account",
                    target_id=user["id"],
                    detail={
                        "reason": clean_reason,
                        "sessions_revoked": revoked,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "email": user["email"],
            "enabled": False,
            "sessions_revoked": revoked,
        }

    def admin_mfa_status(self, auth: dict[str, Any]) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT email, mfa_enrolled_at, mfa_pending_created_at
                FROM users WHERE id = ?
                """,
                (actor["id"],),
            ).fetchone()
            remaining = connection.execute(
                """
                SELECT count(*) FROM mfa_recovery_codes
                WHERE user_id = ? AND used_at IS NULL
                """,
                (actor["id"],),
            ).fetchone()[0]
        finally:
            connection.close()
        if row is None:
            raise ServiceError(404, "ADMIN_NOT_FOUND", "Administrator account not found")
        return {
            "email": row["email"],
            "enabled": bool(row["mfa_enrolled_at"]),
            "enrolled_at": self._iso(row["mfa_enrolled_at"]),
            "enrollment_pending": row["mfa_pending_created_at"] is not None,
            "recovery_codes_remaining": int(remaining or 0),
        }

    def admin_mfa_begin_for_session(
        self,
        auth: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        return self.admin_mfa_begin(
            actor["email"],
            actor_user_id=actor["id"],
            actor_role=actor["role"],
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def admin_mfa_confirm_for_session(
        self,
        auth: dict[str, Any],
        code: object,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        return self.admin_mfa_confirm(
            actor["email"],
            code,
            actor_user_id=actor["id"],
            actor_role=actor["role"],
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def admin_mfa_verify_for_session(
        self,
        auth: dict[str, Any],
        code: object,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        """Step up an existing administrator session with a fresh MFA proof."""
        actor = self._require_user(auth, admin=True)
        now = self._now()
        invalid = False
        method = ""
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                # Resolve the immutable session identity again. Authorization is
                # never derived from a submitted email address.
                user = connection.execute(
                    "SELECT * FROM users WHERE id = ? AND role = 'admin'",
                    (actor["id"],),
                ).fetchone()
                if user is None:
                    raise ServiceError(
                        403,
                        "ADMIN_REQUIRED",
                        "Administrator access is required",
                    )
                if user["mfa_enrolled_at"] is None:
                    raise ServiceError(
                        403,
                        "ADMIN_MFA_REQUIRED",
                        "Enroll administrator MFA before continuing",
                    )
                method, step = self._verify_second_factor(
                    connection, user, code, now
                )
                if method:
                    if step is not None:
                        connection.execute(
                            """
                            UPDATE users
                            SET mfa_last_used_step = ?, updated_at = ?
                            WHERE id = ? AND role = 'admin'
                            """,
                            (step, now, user["id"]),
                        )
                    connection.execute(
                        "DELETE FROM auth_rate_limits WHERE key = ?",
                        ("mfa:" + str(user["id"]),),
                    )
                    self._audit(
                        connection,
                        "admin.mfa_step_up",
                        actor_user_id=user["id"],
                        actor_role=user["role"],
                        target_type="account",
                        target_id=user["id"],
                        outcome="success",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"mfa": method},
                        now=now,
                    )
                else:
                    self._audit(
                        connection,
                        "admin.mfa_step_up",
                        actor_user_id=user["id"],
                        actor_role=user["role"],
                        target_type="account",
                        target_id=user["id"],
                        outcome="failed",
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={"reason": "invalid_code"},
                        now=now,
                    )
                    invalid = True
        finally:
            connection.close()
        if invalid:
            raise ServiceError(
                401,
                "INVALID_MFA_CODE",
                "The authenticator or recovery code is invalid",
            )
        ttl = max(
            60,
            min(3600, int(self.config.get("admin_sensitive_mfa_ttl_s", 600))),
        )
        return {
            "verified_at": now,
            "expires_at": now + ttl,
            "method": method,
        }

    def enforce_admin_write_rate_limit(self, auth: dict[str, Any]) -> None:
        """Bound authenticated administrator writes per account and minute."""
        actor = self._require_user(auth, admin=True)
        now = self._now()
        window = 60.0
        maximum = max(
            1,
            int(self.config.get("admin_write_rate_limit_per_minute", 60)),
        )
        key = "admin-write:" + str(actor["id"])
        limited = False
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM auth_rate_limits WHERE key = ?",
                    (key,),
                ).fetchone()
                if row is None or float(row["window_started_at"]) + window <= now:
                    attempts = 1
                    started = now
                else:
                    attempts = int(row["attempts"] or 0) + 1
                    started = float(row["window_started_at"])
                connection.execute(
                    """
                    INSERT INTO auth_rate_limits(
                        key, attempts, window_started_at, blocked_until
                    ) VALUES (?, ?, ?, NULL)
                    ON CONFLICT(key) DO UPDATE SET
                        attempts = excluded.attempts,
                        window_started_at = excluded.window_started_at,
                        blocked_until = NULL
                    """,
                    (key, attempts, started),
                )
                limited = attempts > maximum
        finally:
            connection.close()
        if limited:
            raise ServiceError(
                429,
                "RATE_LIMITED",
                "Too many administrator changes were submitted. Wait briefly and try again.",
                {"retry_after_seconds": 60},
            )

    def _ensure_notification_settings(
        self,
        connection: sqlite3.Connection,
        *,
        actor_id: str,
        now: float,
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM notification_settings WHERE id = 1"
        ).fetchone()
        if row is None:
            defaults = public_settings(validate_settings(default_settings()))
            connection.execute(
                """
                INSERT OR IGNORE INTO notification_settings(
                    id, settings_json, version, synced_version,
                    last_sync_error, updated_at, updated_by
                ) VALUES (1, ?, 1, 0, NULL, ?, ?)
                """,
                (json.dumps(defaults, sort_keys=True), now, actor_id),
            )
            row = connection.execute(
                "SELECT * FROM notification_settings WHERE id = 1"
            ).fetchone()
        assert row is not None
        return row

    @staticmethod
    def _notification_settings_from_row(
        row: sqlite3.Row | dict[str, Any],
    ) -> dict[str, Any]:
        try:
            settings = validate_settings(
                public_settings(json.loads(str(row["settings_json"])))
            )
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ServiceError(
                500,
                "NOTIFICATION_SETTINGS_INVALID",
                "Stored notification settings are invalid",
            ) from error
        return public_settings(settings)

    @staticmethod
    def _mark_notification_sync(
        connection: sqlite3.Connection,
        *,
        version: int,
        success: bool,
        error: str | None = None,
    ) -> None:
        if success:
            connection.execute(
                """
                UPDATE notification_settings
                SET synced_version = ?, last_sync_error = NULL
                WHERE id = 1
                """,
                (version,),
            )
        else:
            connection.execute(
                """
                UPDATE notification_settings
                SET last_sync_error = ?
                WHERE id = 1
                """,
                (error or "control_plane_unavailable",),
            )

    def _try_sync_notification_settings(
        self, row: sqlite3.Row, settings: dict[str, Any]
    ) -> str | None:
        version = int(row["version"])
        if int(row["synced_version"]) >= version:
            return None
        error_name: str | None = None
        try:
            self.infra.update_notification_settings(settings)
        except InfraError as error:
            error_name = f"control_plane_http_{error.status}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._mark_notification_sync(
                    connection,
                    version=version,
                    success=error_name is None,
                    error=error_name,
                )
        finally:
            connection.close()
        return error_name

    def _notification_admin_payload(
        self,
        row: sqlite3.Row,
        *,
        control_status: dict[str, Any] | None,
        control_error: str | None,
    ) -> dict[str, Any]:
        settings = self._notification_settings_from_row(row)
        external = (
            control_status.get("external")
            if isinstance(control_status, dict)
            else None
        )
        external = external if isinstance(external, dict) else None
        remote_alerting = self._remote_alerting_identity(control_status)
        notification = (
            external.get("notification")
            if isinstance(external, dict)
            and isinstance(external.get("notification"), dict)
            else None
        )
        if notification is None:
            delivery = {
                "operational": False,
                "status": "awaiting_external_monitor",
                "configured": None,
                "credentials_pending": None,
                "ready": False,
                "note": (
                    "No independent Rig 2 notification report has been received yet."
                ),
            }
        elif not bool(notification.get("configured")):
            delivery = {
                "operational": False,
                "status": "pending_credentials",
                "configured": False,
                "credentials_pending": True,
                "ready": False,
                "recipient": settings["recipient"],
                "note": (
                    "Official Coresome.eu sender credentials are pending configuration."
                ),
            }
        else:
            delivery = {
                "operational": bool(notification.get("ready")),
                "status": (
                    "delivery_verified"
                    if notification.get("ready")
                    else "configured_not_yet_verified"
                ),
                "configured": True,
                "credentials_pending": False,
                "ready": bool(notification.get("ready")),
                "smtp_security": notification.get("smtp_security"),
                "sender_address": notification.get("sender_address"),
                "recipient": notification.get("recipient") or settings["recipient"],
                "last_attempt_at": notification.get("last_attempt_at"),
                "last_success_at": notification.get("last_success_at"),
                "last_error": notification.get("last_error"),
                "pending_queue": notification.get("pending_queue"),
                "failed_24h": notification.get("failed_24h"),
            }
        tests = (
            control_status.get("test_requests") or []
            if isinstance(control_status, dict)
            else []
        )
        synced = int(row["synced_version"]) >= int(row["version"])
        return {
            "settings": settings,
            "recipient": DEFAULT_RECIPIENT,
            "recipient_fixed": True,
            "category_definitions": {
                key: {
                    "group": value["group"],
                    "label": value["label"],
                    "default_severity": value["severity"],
                    "default_min_duration_s": value["min_duration_s"],
                    "action": value["action"],
                }
                for key, value in CATEGORY_DEFINITIONS.items()
            },
            "delivery": delivery,
            "transactional": self.transactional_email.public_status(
                remote_alerting=remote_alerting
            ),
            "email_integration": self.transactional_email.admin_status(
                remote_alerting=remote_alerting
            ),
            "control": {
                "available": control_status is not None,
                "error": control_error,
                "synced": synced,
                "sync_error": row["last_sync_error"],
                "settings_version": int(row["version"]),
                "synced_version": int(row["synced_version"]),
            },
            "monitor": (
                {
                    key: external.get(key)
                    for key in (
                        "host_id",
                        "generated_at",
                        "checks",
                        "failures",
                        "fleet_observations",
                    )
                }
                if external is not None
                else None
            ),
            "alert_state": (
                external.get("alert_state") if external is not None else None
            ),
            "test_requests": tests,
            "updated_at": self._iso(row["updated_at"]),
            "updated_by": row["updated_by"],
        }

    def _notification_control_status(
        self,
    ) -> tuple[dict[str, Any] | None, str | None]:
        try:
            return self.infra.notification_status(), None
        except InfraError as error:
            return None, f"control_plane_http_{error.status}"

    @staticmethod
    def _remote_alerting_identity(
        control_status: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if not isinstance(control_status, dict):
            return None
        external = control_status.get("external")
        if not isinstance(external, dict):
            return None
        notification = external.get("notification")
        if not isinstance(notification, dict):
            return None
        configured = bool(notification.get("configured"))
        ready = bool(notification.get("ready"))
        return {
            "configured": configured,
            "ready": ready,
            "smtp_status": (
                "READY"
                if ready
                else "CONFIGURED"
                if configured
                else "PENDING_CREDENTIALS"
            ),
            "last_attempt_at": notification.get("last_attempt_at"),
            "last_success_at": notification.get("last_success_at"),
            "last_error": notification.get("last_error"),
            "last_test_status": "ACCEPTED" if ready else None,
            "last_test_at": notification.get("last_success_at") if ready else None,
            "last_test_error": None if ready else notification.get("last_error"),
        }

    def admin_notification_settings(
        self, auth: dict[str, Any]
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = self._ensure_notification_settings(
                    connection, actor_id=actor["id"], now=now
                )
        finally:
            connection.close()
        settings = self._notification_settings_from_row(row)
        sync_error = self._try_sync_notification_settings(row, settings)
        control_status, control_error = self._notification_control_status()
        # Reload the row so the response reflects a successful lazy mirror sync.
        connection = self._connection()
        try:
            row = connection.execute(
                "SELECT * FROM notification_settings WHERE id = 1"
            ).fetchone()
        finally:
            connection.close()
        assert row is not None
        result = self._notification_admin_payload(
            row,
            control_status=control_status,
            control_error=control_error or sync_error,
        )
        return result

    def admin_update_notification_settings(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        candidate = payload.get("settings", payload)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                current = self._ensure_notification_settings(
                    connection, actor_id=actor["id"], now=now
                )
                base = self._notification_settings_from_row(current)
                try:
                    settings = public_settings(
                        validate_settings(candidate, base=base)
                    )
                except ValueError as error:
                    raise ServiceError(
                        400, "INVALID_NOTIFICATION_SETTINGS", str(error)
                    ) from error
                connection.execute(
                    """
                    UPDATE notification_settings
                    SET settings_json = ?, version = version + 1,
                        last_sync_error = NULL, updated_at = ?, updated_by = ?
                    WHERE id = 1
                    """,
                    (
                        json.dumps(settings, sort_keys=True),
                        now,
                        actor["id"],
                    ),
                )
                self._audit(
                    connection,
                    "admin.notification_settings_updated",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="notification_settings",
                    target_id="operational-email",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "enabled": settings["enabled"],
                        "enabled_categories": sum(
                            bool(item.get("enabled"))
                            for item in settings["categories"].values()
                        ),
                        "minimum_severity": settings["minimum_severity"],
                        "reminder_interval_s": settings["reminder_interval_s"],
                        "maintenance_windows": len(
                            settings["maintenance_windows"]
                        ),
                    },
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM notification_settings WHERE id = 1"
                ).fetchone()
        finally:
            connection.close()
        assert row is not None
        sync_error = self._try_sync_notification_settings(row, settings)
        control_status, control_error = self._notification_control_status()
        connection = self._connection()
        try:
            row = connection.execute(
                "SELECT * FROM notification_settings WHERE id = 1"
            ).fetchone()
        finally:
            connection.close()
        assert row is not None
        return self._notification_admin_payload(
            row,
            control_status=control_status,
            control_error=control_error or sync_error,
        )

    def admin_request_notification_test(
        self,
        auth: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        request_id = secrets.token_hex(16)
        try:
            queued = self.infra.enqueue_notification_test(
                request_id, actor=actor["id"]
            )
        except InfraError as error:
            raise ServiceError(
                error.status if error.status in {503, 504} else 502,
                "CONTROL_PLANE_UNAVAILABLE",
                "The independent monitor queue is temporarily unavailable",
            ) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.notification_test_requested",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="notification_test",
                    target_id=request_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"recipient": DEFAULT_RECIPIENT},
                    now=now,
                )
        finally:
            connection.close()
        return {
            "queued": True,
            "test": queued,
            "delivery_note": (
                "The independent Rig 2 monitor will deliver the test message "
                "and report the result on its next cycle."
            ),
        }

    def admin_founder_notifications(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        try:
            return self.founder_notifications.overview(now=self._now())
        except FounderNotificationError as error:
            self._raise_founder(error)
        raise AssertionError("unreachable")

    def admin_update_founder_notifications(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                settings = self.founder_notifications.update_settings(
                    connection, payload, actor_id=actor["id"], now=now
                )
                self._audit(
                    connection,
                    "admin.founder_notification_settings_updated",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="founder_notification_settings",
                    target_id="1",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "enabled": settings["enabled"],
                        "recipient_email": settings["recipient_email"],
                        "enabled_categories": sum(
                            1
                            for item in settings["categories"].values()
                            if item.get("enabled")
                        ),
                        "digest_enabled": settings["digest_enabled"],
                        "digest_time": settings["digest_time"],
                        "digest_timezone": settings["digest_timezone"],
                        "version": settings["version"],
                    },
                    now=now,
                )
        except FounderNotificationError as error:
            self._raise_founder(error)
        finally:
            connection.close()
        result = self.founder_notifications.overview(now=now)
        result["notice"] = "Founder notification preferences saved."
        return result

    def admin_request_founder_notification_test(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if payload.get("confirm_test") is not True:
            raise ServiceError(
                400,
                "FOUNDER_TEST_CONFIRMATION_REQUIRED",
                "Confirm that this is a clearly labelled non-financial test notification",
            )
        category = str(payload.get("category") or "delivery").strip()[:80]
        now = self._now()
        try:
            event = self.founder_notifications.queue_test(
                category=category, actor_id=actor["id"], now=now
            )
        except FounderNotificationError as error:
            self._raise_founder(error)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.founder_notification_test_queued",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="founder_notification_event",
                    target_id=str(event["id"]),
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "category": category,
                        "recipient_email": event["recipient_email"],
                        "test": True,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "queued": True,
            "test": True,
            "event": event,
            "notice": (
                "Clearly labelled test notification queued. It contains no customer "
                "or financial transaction data."
            ),
        }

    def admin_retry_founder_notification(
        self,
        auth: dict[str, Any],
        event_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        now = self._now()
        try:
            event = self.founder_notifications.retry_event(
                event_id, actor_id=actor["id"], now=now
            )
        except FounderNotificationError as error:
            self._raise_founder(error)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.founder_notification_retried",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="founder_notification_event",
                    target_id=event_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": event["status"]},
                    now=now,
                )
        finally:
            connection.close()
        return event

    def _require_user(
        self,
        auth: dict[str, Any] | None,
        *,
        deploy: bool = False,
        admin: bool = False,
    ) -> dict[str, Any]:
        if auth is None:
            raise ServiceError(
                401, "AUTH_REQUIRED", "Sign in to continue"
            )
        user = auth["user"]
        if admin and user["role"] != "admin":
            raise ServiceError(
                403, "ADMIN_REQUIRED", "Administrator access is required"
            )
        if user.get("closed_at"):
            raise ServiceError(
                403,
                "ACCOUNT_CLOSED",
                "This account has been closed. Contact Coresome support for data-rights help.",
            )
        if user["status"] == "SUSPENDED":
            raise ServiceError(
                403,
                "ACCOUNT_SUSPENDED",
                "This account is suspended. Contact Coresome support.",
            )
        if deploy:
            if user["role"] != "admin" and user["status"] != "APPROVED":
                raise ServiceError(
                    403,
                    "APPROVAL_REQUIRED",
                    "This internal test account has not been approved for compute.",
                )
            if not user["email_verified"] and user["role"] != "admin":
                raise ServiceError(
                    403,
                    "EMAIL_VERIFICATION_REQUIRED",
                    "Verify the account email before deploying compute.",
                )
        return user

    def _require_beta_provisioning_allowed(self, user: dict[str, Any]) -> None:
        now = self._now()
        connection = self._connection()
        try:
            controls = connection.execute(
                "SELECT beta_provisioning_enabled, reason "
                "FROM promotion_access_controls WHERE id = 1"
            ).fetchone()
            if controls is None or bool(controls["beta_provisioning_enabled"]):
                return
            active_grant = connection.execute(
                """
                SELECT 1 FROM promotional_credit_grants
                WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ?
                LIMIT 1
                """,
                (user["id"], now),
            ).fetchone()
        finally:
            connection.close()
        if active_grant is not None:
            raise ServiceError(
                503,
                "BETA_PROVISIONING_SUSPENDED",
                "New Founding Beta provisioning is temporarily suspended",
                details={
                    "reason": str(controls["reason"] or "Operator suspension"),
                },
            )

    def _overview(self) -> dict[str, Any]:
        try:
            return self.infra.overview()
        except InfraError as error:
            raise ServiceError(
                error.status if error.status in {503, 504} else 502,
                "INFRA_UNAVAILABLE",
                str(error),
            ) from error

    def _catalog_overview(self) -> dict[str, Any]:
        """Share a live inventory read among concurrent public catalog requests."""
        with self._catalog_overview_lock:
            current = self._catalog_overview_inflight
            if current is None:
                pending: Future[dict[str, Any]] = Future()
                self._catalog_overview_inflight = pending
        if current is not None:
            return current.result()
        try:
            overview = self._overview()
        except BaseException as error:
            pending.set_exception(error)
            raise
        else:
            pending.set_result(overview)
            return overview
        finally:
            with self._catalog_overview_lock:
                self._catalog_overview_inflight = None

    @staticmethod
    def _opaque_offer_id(host_id: str, model: str) -> str:
        return "off_" + token_hash(f"{host_id}\x00{model}")[:20]

    @staticmethod
    def _infrastructure_locations(
        connection: sqlite3.Connection,
    ) -> tuple[list[dict[str, str]], dict[str, dict[str, str]]]:
        """Load location metadata separately from individual host identities."""
        locations = [
            {
                "id": str(row["id"]),
                "display_name": str(row["display_name"]),
                "country_code": str(row["country_code"]),
            }
            for row in connection.execute(
                """
                SELECT id, display_name, country_code
                FROM infrastructure_locations
                WHERE active = 1
                ORDER BY display_name
                """
            ).fetchall()
        ]
        by_id = {item["id"]: item for item in locations}
        host_locations = {
            str(row["host_id"]): by_id[str(row["location_id"])]
            for row in connection.execute(
                "SELECT host_id, location_id FROM host_locations"
            ).fetchall()
            if str(row["location_id"]) in by_id
        }
        return locations, host_locations

    def _location_for_host(
        self,
        connection: sqlite3.Connection | None,
        host_id: str,
        mapping: dict[str, dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        if mapping is None:
            if connection is None:
                raise ValueError("connection is required without a mapping")
            _, mapping = self._infrastructure_locations(connection)
        location = mapping.get(host_id)
        if location is not None:
            return {
                "location_id": location["id"],
                "location": location["display_name"],
            }
        fallback = (self.config.get("location_labels") or {}).get(
            host_id, "Romania"
        )
        return {"location_id": None, "location": fallback}

    def _sync_offer_ids(
        self,
        connection: sqlite3.Connection,
        overview: dict[str, Any],
        now: float,
    ) -> None:
        mixed_models_by_host: dict[str, set[str]] = defaultdict(set)
        stored_offers = {}
        for row in connection.execute("SELECT * FROM offers").fetchall():
            stored_offers[(str(row["host_id"]), str(row["model"]))] = row
            if row["active"] and self._is_mixed_offer(row):
                mixed_models_by_host[str(row["host_id"])].update(
                    self._offer_model_names(row)
                )
        pairs: dict[tuple[str, str], int] = {}
        for gpu in overview.get("gpus", []):
            if not gpu.get("host_id") or not gpu.get("model"):
                continue
            key = (str(gpu["host_id"]), str(gpu["model"]))
            pairs[key] = max(
                pairs.get(key, 0), int(gpu.get("vram_mb") or 0)
            )
        for (host_id, model), nominal_vram_mb in sorted(pairs.items()):
            covered_by_series = model in mixed_models_by_host.get(
                host_id, set()
            )
            existing = stored_offers.get((host_id, model))
            if (
                existing is not None
                and int(existing["nominal_vram_mb"]) == nominal_vram_mb
                and (not covered_by_series or not existing["active"])
            ):
                continue
            update_active = ", active = 0" if covered_by_series else ""
            changed_active = " OR offers.active <> 0" if covered_by_series else ""
            connection.execute(
                f"""
                INSERT INTO offers(
                    public_id, host_id, model, nominal_vram_mb,
                    created_at, updated_at, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(host_id, model) DO UPDATE SET
                    nominal_vram_mb = excluded.nominal_vram_mb,
                    updated_at = excluded.updated_at
                    {update_active}
                WHERE offers.nominal_vram_mb <> excluded.nominal_vram_mb
                    {changed_active}
                """,
                (
                    self._opaque_offer_id(host_id, model),
                    host_id,
                    model,
                    nominal_vram_mb,
                    now,
                    now,
                    0 if covered_by_series else 1,
                ),
            )

    @staticmethod
    def _offer_gpu_available(gpu: dict[str, Any]) -> bool:
        return (
            bool(gpu.get("commercial_qualified"))
            and gpu.get("health_status") in {"ok", "warning", "unknown"}
            and gpu.get("state") in {"MINING", "AVAILABLE"}
            and gpu.get("instance_id") is None
            and not bool(gpu.get("orphaned_local_claim"))
        )

    @staticmethod
    def _standard_capacity_index(
        overview: dict[str, Any],
        policy_row: sqlite3.Row,
    ) -> dict[str, dict[str, Any]]:
        vcpus_per_gpu = int(policy_row["vcpus_per_gpu"])
        ram_ratio = float(policy_row["ram_ratio_to_nominal_vram"])
        min_vcpus_per_gpu = int(
            policy_row["min_vcpus_per_gpu"]
            if "min_vcpus_per_gpu" in policy_row.keys()
            else 2
        )
        min_memory_gib_per_gpu = int(
            policy_row["min_memory_gib_per_gpu"]
            if "min_memory_gib_per_gpu" in policy_row.keys()
            else 8
        )
        included_storage_gib = int(
            policy_row["included_storage_gib_per_gpu"]
        )
        included_storage_bytes = included_storage_gib * 1024**3
        hosts = {
            str(row["host_id"]): row for row in overview.get("hosts", [])
        }
        gpus_by_host: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for gpu in overview.get("gpus", []):
            gpus_by_host[str(gpu["host_id"])].append(gpu)
        usage = CommercialService._active_instance_cpu_memory(
            overview.get("instances", [])
        )
        result: dict[str, dict[str, Any]] = {}
        for host_id, host in hosts.items():
            ram_policy = dict(policy_row).get(SYSTEM_RAM_POLICY_KEY)
            qualified = [
                gpu
                for gpu in gpus_by_host.get(host_id, [])
                if bool(gpu.get("commercial_qualified"))
                and gpu.get("health_status") in {"ok", "warning", "unknown"}
            ]
            qualified.sort(
                key=lambda gpu: (
                    included_system_ram_gib(host_id, gpu["model"], int(gpu.get("vram_mb") or 0), bool(ram_policy)),
                    str(gpu.get("uuid") or ""),
                )
            )
            activated = dict(policy_row).get("included_resources_effective_at")
            if activated:
                storage = host.get("storage") or {}
                adaptive = dict(policy_row).get("adaptive_cpu_effective_at")
                matching_policy = (
                    storage.get("included_resources_effective_at") == activated
                    and storage.get("adaptive_cpu_effective_at") == adaptive
                    and storage.get(SYSTEM_RAM_POLICY_KEY) == ram_policy
                )
                cpu_per_gpu = int(storage.get("included_vcpus_per_gpu") or 0) if adaptive else VCPUS_PER_GPU
                per_gpu = int(storage.get("included_workspace_gib_per_gpu") or 0) if matching_policy else 0
                free_cpu = int(storage.get("free_vcpus") or 0)
                free_memory = int(storage.get("free_memory_mb") or 0)
                eligible = set(storage.get("included_eligible_gpu_uuids") or [])
                available = [
                    str(gpu["uuid"]) for gpu in qualified if str(gpu["uuid"]) in eligible
                    and CommercialService._offer_gpu_available(gpu)
                ] if per_gpu >= MIN_WORKSPACE_GIB else []
                dynamic = bool(adaptive and storage.get("cpu_policy_version") == 2)
                floor = CPU_FLOOR if dynamic else cpu_per_gpu
                maximum = (
                    min(len(available), free_cpu // floor, 8192 // per_gpu)
                    if cpu_per_gpu and per_gpu >= MIN_WORKSPACE_GIB else 0
                )
                names = {str(gpu["uuid"]): gpu for gpu in qualified}
                reserved_ram = 0
                for index, uuid in enumerate(available[:maximum]):
                    gpu = names[uuid]
                    reserved_ram += 1024 * included_system_ram_gib(
                        host_id, gpu["model"], int(gpu["vram_mb"]), bool(ram_policy)
                    )
                    if reserved_ram > free_memory:
                        maximum = index
                        break
                restrictions = []
                unclaimed = [gpu for gpu in qualified if CommercialService._offer_gpu_available(gpu)]
                if dynamic and unclaimed and len(unclaimed) > maximum:
                    pressure = storage.get("cpu_pressure") or {}
                    if pressure.get("state") == "pressure":
                        restrictions.append("New allocations are paused during sustained resource pressure or recovery.")
                    elif pressure.get("state") in ("warming","unavailable"):
                        restrictions.append("Waiting for fresh host CPU measurements.")
                    elif free_cpu < len(unclaimed)*floor:
                        restrictions.append(f"{free_cpu} vCPUs available. Each GPU needs at least {floor} vCPUs.")
                    if not storage.get("workspace_filesystem_total_bytes") and "workspace_filesystem_total_bytes" in storage:
                        restrictions.append("Workspace capacity is refreshing. Retry after provisioning finishes.")
                    elif per_gpu < MIN_WORKSPACE_GIB and eligible:
                        restrictions.append("Insufficient SSD capacity after keeping the filesystem reserve.")
                    needed = sum(included_system_ram_gib(host_id,g["model"],int(g["vram_mb"]),bool(ram_policy))
                                 for g in unclaimed)
                    if needed * 1024 > free_memory:
                        restrictions.append(f"{free_memory//1024} GiB RAM available. All free GPUs together need {needed} GiB.")
                if dynamic and any((g.get("thermal") or {}).get("blocked") for g in gpus_by_host[host_id]):
                    restrictions.append("Thermal protection is holding a GPU for recovery.")
                result[host_id] = {
                    "guaranteed_capacity": maximum,
                    "restrictions": restrictions,
                    "rentable_gpu_uuids": available,
                    "standard_package_capacity": maximum,
                    "standard_rentable_gpu_uuids": available,
                    "available_rentable_gpu_uuids": available,
                    "remaining_slots": maximum,
                    "hardware_qualified_count": len(qualified),
                    "capacity_shortfall": max(0, len(available) - maximum),
                    "standard_package_shortfall": max(0, len(available) - maximum),
                    "free_cpu": free_cpu,
                    "free_memory_mb": free_memory,
                    "free_storage_bytes": int(storage.get("included_allocatable_bytes") or 0),
                    "included_workspace_gib_per_gpu": per_gpu,
                    "included_vcpus_per_gpu": cpu_per_gpu,
                    "cpu_policy_version": 2 if dynamic else None,
                    "cpu_candidates": len(eligible),
                    "reserved_vcpus": storage.get("reserved_vcpus", 0),
                    "cpu_pressure": storage.get("cpu_pressure"),
                }
                continue
            usable_cpu = max(0, int(host.get("usable_vcpus") or 0))
            usable_memory = max(0, int(host.get("usable_memory_mb") or 0))
            storage = host.get("storage") or {}
            usable_storage = max(
                0, int(storage.get("remaining_uncommitted_bytes") or 0)
            )
            rentable: list[str] = []
            standard_rentable: list[str] = []
            minimum_cpu_cost = 0
            minimum_memory_cost = 0
            minimum_storage_cost = 0
            standard_cpu_cost = 0
            standard_memory_cost = 0
            standard_storage_cost = 0
            for gpu in qualified:
                if (
                    minimum_cpu_cost + min_vcpus_per_gpu <= usable_cpu
                    and minimum_memory_cost
                    + min_memory_gib_per_gpu * 1024
                    <= usable_memory
                    and minimum_storage_cost + included_storage_bytes
                    <= usable_storage
                ):
                    rentable.append(str(gpu["uuid"]))
                    minimum_cpu_cost += min_vcpus_per_gpu
                    minimum_memory_cost += min_memory_gib_per_gpu * 1024
                    minimum_storage_cost += included_storage_bytes
                ram_gib = int(
                    math.ceil(
                        nominal_vram_gib(int(gpu.get("vram_mb") or 0))
                        * ram_ratio
                    )
                )
                if (
                    standard_cpu_cost + vcpus_per_gpu > usable_cpu
                    or standard_memory_cost + ram_gib * 1024 > usable_memory
                    or standard_storage_cost + included_storage_bytes
                    > usable_storage
                ):
                    continue
                standard_rentable.append(str(gpu["uuid"]))
                standard_cpu_cost += vcpus_per_gpu
                standard_memory_cost += ram_gib * 1024
                standard_storage_cost += included_storage_bytes

            used_cpu, used_memory, used_storage = usage.get(
                host_id, (0, 0, 0)
            )
            free_cpu = max(0, usable_cpu - used_cpu)
            free_memory = max(0, usable_memory - used_memory)
            agent_reserved = int(
                storage.get("customer_reserved_bytes") or 0
            )
            unmaterialized = max(0, used_storage - agent_reserved)
            free_storage = max(0, usable_storage - unmaterialized)
            available_rentable: list[str] = []
            for uuid in rentable:
                gpu = next(
                    (
                        item
                        for item in gpus_by_host.get(host_id, [])
                        if item.get("uuid") == uuid
                    ),
                    None,
                )
                if gpu is None or not CommercialService._offer_gpu_available(
                    gpu
                ):
                    continue
                ram_gib = int(
                    math.ceil(
                        nominal_vram_gib(int(gpu.get("vram_mb") or 0))
                        * ram_ratio
                    )
                )
                if (
                    min_vcpus_per_gpu > free_cpu
                    or min_memory_gib_per_gpu * 1024 > free_memory
                    or included_storage_bytes > free_storage
                ):
                    break
                available_rentable.append(uuid)
                free_cpu -= min_vcpus_per_gpu
                free_memory -= min_memory_gib_per_gpu * 1024
                free_storage -= included_storage_bytes
            result[host_id] = {
                "guaranteed_capacity": len(rentable),
                "rentable_gpu_uuids": rentable,
                "standard_package_capacity": len(standard_rentable),
                "standard_rentable_gpu_uuids": standard_rentable,
                "available_rentable_gpu_uuids": available_rentable,
                "remaining_slots": len(available_rentable),
                "hardware_qualified_count": len(qualified),
                "capacity_shortfall": max(0, len(qualified) - len(rentable)),
                "standard_package_shortfall": max(
                    0, len(qualified) - len(standard_rentable)
                ),
                "free_cpu": max(0, usable_cpu - used_cpu),
                "free_memory_mb": max(0, usable_memory - used_memory),
                "free_storage_bytes": max(
                    0, usable_storage - unmaterialized
                ),
            }
        return result

    @staticmethod
    def _active_instance_cpu_memory(
        instances: Iterable[dict[str, Any]],
    ) -> dict[str, tuple[int, int, int]]:
        used: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        for instance in instances:
            if instance.get("status") not in ACTIVE_INSTANCE_STATUSES:
                continue
            host_id = str(instance.get("host_id") or "")
            if not host_id:
                continue
            storage_only_stopped = bool(
                instance.get("status") == "STOPPED"
                and instance.get("stop_mode") == "storage_only"
            )
            if not storage_only_stopped:
                used[host_id][0] += int(instance.get("vcpus") or 0)
                used[host_id][1] += int(instance.get("memory_mb") or 0)
            used[host_id][2] += int(
                instance.get("storage_bytes")
                or int(instance.get("disk_gb") or 0) * 1024**3
            )
        return {host_id: tuple(values) for host_id, values in used.items()}

    def _location_summary(
        self,
        locations: list[dict[str, str]],
        host_locations: dict[str, dict[str, str]],
        overview: dict[str, Any],
        capacity_index: dict[str, dict[str, Any]],
        *,
        include_hosts: bool = False,
    ) -> list[dict[str, Any]]:
        hosts = overview.get("hosts", [])
        gpus = overview.get("gpus", [])
        result: list[dict[str, Any]] = []
        for location in locations:
            location_id = location["id"]
            location_hosts = [
                host
                for host in hosts
                if (host_locations.get(str(host.get("host_id"))) or {}).get(
                    "id"
                )
                == location_id
            ]
            host_ids = {
                str(host.get("host_id")) for host in location_hosts
            }
            location_gpus = [
                gpu for gpu in gpus if str(gpu.get("host_id")) in host_ids
            ]
            online = sum(
                1 for host in location_hosts if host.get("status") == "ONLINE"
            )
            item: dict[str, Any] = {
                "id": location_id,
                "name": location["display_name"],
                "country_code": location["country_code"],
                "status": (
                    "OPERATIONAL"
                    if location_hosts and online == len(location_hosts)
                    else "DEGRADED"
                    if location_hosts
                    else "NO_HOSTS"
                ),
                "hosts_total": len(location_hosts),
                "hosts_online": online,
                "gpus_installed": len(location_gpus),
                "hardware_qualified_gpus": sum(
                    1
                    for gpu in location_gpus
                    if bool(gpu.get("commercial_qualified"))
                ),
                "standard_package_rentable_gpus": sum(
                    int(
                        (capacity_index.get(host_id) or {}).get(
                            "standard_package_capacity"
                        )
                        or 0
                    )
                    for host_id in host_ids
                ),
                "currently_available_gpus": sum(
                    int((capacity_index.get(host_id) or {}).get("remaining_slots") or 0)
                    for host_id in host_ids
                ),
                "reserved_or_rented_gpus": sum(
                    1
                    for gpu in location_gpus
                    if gpu.get("state")
                    in {"RESERVED", "PROVISIONING", "RENTED", "CLEANING"}
                ),
                "physical_storage_available_bytes": sum(
                    int(
                        (host.get("storage") or {}).get(
                            "physical_available_bytes"
                        )
                        or 0
                    )
                    for host in location_hosts
                ),
            }
            if include_hosts:
                item["hosts"] = [
                    {
                        "host_id": host.get("host_id"),
                        "name": host.get("name"),
                        "status": host.get("status"),
                        "last_seen": host.get("last_seen"),
                    }
                    for host in location_hosts
                ]
            result.append(item)
        return result

    def public_status(self) -> dict[str, Any]:
        overview = self._catalog_overview()
        summary = overview["summary"]
        qualified = [
            gpu
            for gpu in overview.get("gpus", [])
            if gpu.get("commercial_qualified")
        ]
        internal_only = [
            gpu
            for gpu in overview.get("gpus", [])
            if not gpu.get("commercial_qualified")
        ]
        hosts = overview.get("hosts", [])
        cpu_models = sorted(
            {
                str(host.get("cpu_model"))
                for host in hosts
                if host.get("cpu_model")
            }
        )
        storage_bytes = sum(
            int((host.get("storage") or {}).get("physical_available_bytes") or 0)
            for host in hosts
        )
        connection = self._connection()
        try:
            policy_row = self._standard_policy(connection)
            locations, host_locations = self._infrastructure_locations(
                connection
            )
        finally:
            connection.close()
        capacity = self._standard_capacity_index(overview, policy_row)
        commercially_rentable = sum(
            int(item["guaranteed_capacity"]) for item in capacity.values()
        )
        standard_rentable = sum(
            int(item["standard_package_capacity"])
            for item in capacity.values()
        )
        standard_available = sum(
            int(item["remaining_slots"]) for item in capacity.values()
        )
        capacity_shortfall = sum(
            int(item["capacity_shortfall"]) for item in capacity.values()
        )
        standard_shortfall = sum(
            int(item["standard_package_shortfall"])
            for item in capacity.values()
        )
        location_status = self._location_summary(
            locations,
            host_locations,
            overview,
            capacity,
            include_hosts=False,
        )
        return {
            "platform_state": "private-internal-testing",
            "public_launch_blocked": True,
            "public_access": False,
            "checked_at": overview.get("generated_at"),
            "fleet": {
                "hosts_total": summary.get("hosts_total", 0),
                "hosts_online": summary.get("hosts_online", 0),
                "gpus_installed": summary.get("gpus_total", 0),
                "hardware_qualified_gpus": len(qualified),
                "commercially_rentable_gpus": commercially_rentable,
                "standard_package_rentable_gpus": standard_rentable,
                "currently_available_gpus": standard_available,
                "capacity_shortfall": capacity_shortfall,
                "standard_package_capacity_shortfall": standard_shortfall,
                "reserved_or_rented_gpus": sum(
                    1
                    for gpu in overview.get("gpus", [])
                    if gpu.get("state")
                    in {
                        "RESERVED",
                        "PROVISIONING",
                        "RENTED",
                        "CLEANING",
                    }
                ),
                "internal_only_gpus": len(internal_only),
                "physical_storage_available_bytes": storage_bytes,
                "cpu_models": cpu_models,
                "locations_total": len(location_status),
            },
            "locations": location_status,
            "services": {
                "control_plane": summary.get("hosts_online")
                == summary.get("hosts_total")
                and summary.get("hosts_total", 0) > 0,
                "gpu_agents": {
                    "online": summary.get("hosts_online", 0),
                    "total": summary.get("hosts_total", 0),
                },
                "customer_api": True,
            },
            "launch_blockers": list(self.config.get("launch_blockers") or []),
        }

    def _pricing_rows(
        self, connection: sqlite3.Connection
    ) -> dict[str, sqlite3.Row]:
        return {
            row["model"]: row
            for row in connection.execute(
                "SELECT * FROM pricing WHERE active = 1"
            ).fetchall()
        }

    def _standard_policy(
        self, connection: sqlite3.Connection,
    ) -> Any:
        row = connection.execute(
            "SELECT * FROM standard_package_policy WHERE id = 1"
        ).fetchone()
        if row is None:
            raise ServiceError(
                503,
                "STANDARD_PACKAGE_UNAVAILABLE",
                "Standard GPU package policy is not configured",
            )
        activated = effective_at(self.config, self._now())
        if activated:
            return dict(row) | {
                "included_resources_effective_at": activated,
                "adaptive_cpu_effective_at": effective_at(self.config, self._now(), "adaptive_cpu_effective_at"),
                SYSTEM_RAM_POLICY_KEY: effective_at(self.config, self._now(), SYSTEM_RAM_POLICY_KEY),
                "vcpus_per_gpu": VCPUS_PER_GPU,
                "min_vcpus_per_gpu": VCPUS_PER_GPU,
                "ram_ratio_to_nominal_vram": 1.0,
                "included_storage_gib_per_gpu": 0,
                "additional_storage_gib_month_usd": 0,
            }
        return row

    @staticmethod
    def _max_gpus_per_allocation(policy_row: sqlite3.Row) -> int:
        return max(
            1,
            min(
                256,
                int(
                    policy_row["max_gpus_per_allocation"]
                    if "max_gpus_per_allocation" in policy_row.keys()
                    else 64
                ),
            ),
        )

    @staticmethod
    def _pricing_public(
        row: sqlite3.Row, policy_row: sqlite3.Row
    ) -> dict[str, Any]:
        return public_rate_card(row, policy_row)

    @staticmethod
    def _resource_estimate(
        pricing: dict[str, Any],
        *,
        gpu_count: int,
        vcpus: int,
        memory_mb: int,
        storage_gb: int,
    ) -> dict[str, float]:
        snapshot = normalize_snapshot(pricing)
        if int(snapshot.get("engine_version") or 1) >= 3:
            quote = quote_snapshot(
                snapshot,
                gpu_count=gpu_count,
                storage_gb=storage_gb,
                vcpus=vcpus,
                memory_mb=memory_mb,
                gpu_hour_override_usd=snapshot.get(
                    "mixed_rate_total_gpu_hour_usd"
                ),
            )
            components = {
                component["id"]: component
                for component in quote["components"]
            }
            return {
                "gpu_hour_usd": components["gpu"]["cost_per_hour_usd"],
                "cpu_hour_usd": 0.0,
                "memory_hour_usd": 0.0,
                "storage_hour_usd": components.get("additional_storage", {}).get(
                    "cost_per_hour_usd", 0
                ),
                "hourly_usd": quote["totals"]["per_hour_usd"],
                "daily_usd": quote["totals"]["per_24h_usd"],
            }
        rates = snapshot["rates"]
        gpu = float(rates["gpu_hour_usd"]) * gpu_count
        cpu = float(rates["vcpu_hour_usd"]) * vcpus
        memory = float(rates["memory_gib_hour_usd"]) * memory_mb / 1024.0
        storage = float(rates["storage_gib_hour_usd"]) * storage_gb
        hourly = gpu + cpu + memory + storage
        return {
            "gpu_hour_usd": round(gpu, 8),
            "cpu_hour_usd": round(cpu, 8),
            "memory_hour_usd": round(memory, 8),
            "storage_hour_usd": round(storage, 8),
            "hourly_usd": round(hourly, 8),
            "daily_usd": round(hourly * 24, 8),
        }

    def _build_offers(
        self,
        overview: dict[str, Any],
        *,
        query: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        query = query or {}
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._sync_offer_ids(connection, overview, now)
            offer_rows = connection.execute(
                "SELECT * FROM offers WHERE active = 1"
            ).fetchall()
            pricing = self._pricing_rows(connection)
            policy_row = self._standard_policy(connection)
            _, host_locations = self._infrastructure_locations(connection)
        finally:
            connection.close()
        capacity_index = self._standard_capacity_index(
            overview, policy_row
        )
        hosts = {row["host_id"]: row for row in overview.get("hosts", [])}
        gpus_by_offer: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for gpu in overview.get("gpus", []):
            gpus_by_offer[
                self._opaque_offer_id(str(gpu["host_id"]), str(gpu["model"]))
            ].append(gpu)
        result: list[dict[str, Any]] = []
        for row in offer_rows:
            public_id = row["public_id"]
            host = hosts.get(row["host_id"])
            mixed = self._is_mixed_offer(row)
            if mixed:
                allowed_mixed_models = set(
                    json.loads(row["gpu_models_json"] or "[]")
                )
                gpus = [
                    gpu
                    for gpu in overview.get("gpus", [])
                    if gpu.get("host_id") == row["host_id"]
                    and gpu.get("model") in allowed_mixed_models
                ]
            else:
                gpus = gpus_by_offer.get(public_id, [])
            if host is None or not gpus:
                continue
            model = row["model"]
            if mixed:
                candidate_prices = [
                    pricing.get(str(gpu.get("model")))
                    for gpu in gpus
                    if pricing.get(str(gpu.get("model"))) is not None
                ]
                price_row = (
                    min(
                        candidate_prices,
                        key=lambda item: float(item["gpu_hour_usd"]),
                    )
                    if candidate_prices
                    else None
                )
            else:
                price_row = pricing.get(model)
            if price_row is None:
                continue
            online = host.get("status") == "ONLINE"
            host_capacity = capacity_index.get(row["host_id"], {})
            available_rentable_set = set(
                host_capacity.get("available_rentable_gpu_uuids") or []
            )
            rentable_set = set(
                host_capacity.get("rentable_gpu_uuids") or []
            )
            qualified = [
                gpu for gpu in gpus if bool(gpu.get("commercial_qualified"))
            ]
            available = [
                gpu
                for gpu in gpus
                if online
                and self._offer_gpu_available(gpu)
                and str(gpu.get("uuid")) in available_rentable_set
            ]
            occupied = sum(
                1
                for gpu in qualified
                if gpu.get("state")
                in {"RESERVED", "PROVISIONING", "RENTED", "CLEANING"}
            )
            internal_only = sum(
                1 for gpu in gpus if not bool(gpu.get("commercial_qualified"))
            )
            vram_mb = int(gpus[0].get("vram_mb") or 0)
            if mixed:
                vram_mb = max(int(gpu.get("vram_mb") or 0) for gpu in gpus)
            storage = host.get("storage") or {}
            links = sorted(
                {
                    f"Gen{int(gpu['pcie']['gen_current'])} x{int(gpu['pcie']['width_current'])}"
                    for gpu in available
                    if (gpu.get("pcie") or {}).get("gen_current") is not None
                    and (gpu.get("pcie") or {}).get("width_current") is not None
                }
            )
            max_quantity = min(
                self._max_gpus_per_allocation(policy_row),
                len(available),
            )
            fixed = bool(dict(policy_row).get("included_resources_effective_at"))
            ram_policy = bool(dict(policy_row).get(SYSTEM_RAM_POLICY_KEY))
            included_ram = included_system_ram_gib(row["host_id"], model, vram_mb, ram_policy)
            if fixed:
                max_quantity = min(
                    max_quantity, int(host_capacity.get("remaining_slots") or 0),
                    int(host_capacity.get("free_memory_mb") or 0)
                    // (included_ram * 1024),
                )
            model_rentable_count = sum(
                1
                for gpu in qualified
                if str(gpu.get("uuid")) in rentable_set
            )
            model_capacity_shortfall = max(
                0, len(qualified) - model_rentable_count
            )
            capacity_shortfall = model_capacity_shortfall
            standard_rentable_set = set(
                host_capacity.get("standard_rentable_gpu_uuids") or []
            )
            model_standard_count = sum(
                1
                for gpu in qualified
                if str(gpu.get("uuid")) in standard_rentable_set
            )
            standard_package_shortfall = max(
                0, len(qualified) - model_standard_count
            )
            price = self._pricing_public(price_row, policy_row)
            location = self._location_for_host(
                None, row["host_id"], host_locations
            )
            availability_details = {
                "host_online": online,
                "hardware_qualified": len(qualified),
                "commercially_rentable": model_rentable_count,
                "standard_package_rentable": model_standard_count,
                "available_now": len(available),
                "reserved_or_rented": occupied,
                "internal_only": internal_only,
                "standard_package_capacity_shortfall": (
                    standard_package_shortfall
                ),
            }
            availability_reasons: list[str] = []
            if not online:
                availability_reasons.append("The host agent is offline.")
            if occupied:
                availability_reasons.append(
                    f"{occupied} qualified GPU"
                    f"{'s are' if occupied != 1 else ' is'} currently "
                    "reserved or rented."
                )
            if internal_only:
                availability_reasons.append(
                    f"{internal_only} GPU"
                    f"{'s are' if internal_only != 1 else ' is'} excluded "
                    "from commercial offers by health or qualification."
                )
            if model_capacity_shortfall:
                availability_reasons.append(
                    f"{model_capacity_shortfall} qualified GPU"
                    f"{'s are' if model_capacity_shortfall != 1 else ' is'} "
                    "not advertised because the host cannot guarantee even "
                    "the minimum safe CPU, RAM and SSD package."
                )
            if standard_package_shortfall and not model_capacity_shortfall:
                availability_reasons.append(
                    f"All {len(available)} GPUs are commercially rentable; "
                    f"{standard_package_shortfall} exceed the fixed standard "
                    "package and use the capacity-balanced CPU/RAM package "
                    "for full-host occupancy."
                )
            if online and not availability_reasons:
                availability_reasons.append(
                    f"{len(available)} qualified GPU"
                    f"{'s are' if len(available) != 1 else ' is'} available now."
                )
            if fixed:
                if max_quantity:
                    availability_reasons = [f"Up to {max_quantity} available with the included resources."]
                elif not online:
                    availability_reasons = ["This location is temporarily offline."]
                elif (
                    storage.get("included_eligible_gpu_uuids")
                    and int(host_capacity.get("included_workspace_gib_per_gpu") or 0) < MIN_WORKSPACE_GIB
                ):
                    availability_reasons = ["Insufficient SSD capacity after keeping the filesystem reserve."]
                else:
                    availability_reasons = ["No GPUs are currently available with the included resources."]
            if online and host_capacity.get("restrictions"):
                availability_reasons = host_capacity["restrictions"]
            gpu_rates = sorted(
                Decimal(str(pricing[str(gpu["model"])]["gpu_hour_usd"]))
                for gpu in available if str(gpu["model"]) in pricing
            )
            hourly_prices = {
                str(quantity): {
                    "hourly_usd": float(sum(gpu_rates[:quantity])),
                    "from": gpu_rates[:quantity] != gpu_rates[-quantity:],
                }
                for quantity in range(1, min(max_quantity, len(gpu_rates)) + 1)
            }
            unclaimed = [gpu for gpu in qualified if online and self._offer_gpu_available(gpu)]
            capacity_note = ""
            if fixed and 0 < max_quantity < len(unclaimed):
                ram_needed = 1024 * sum(
                    included_system_ram_gib(row["host_id"], gpu["model"], int(gpu["vram_mb"]), ram_policy)
                    for gpu in unclaimed
                )
                if ram_needed > int(host_capacity.get("free_memory_mb") or 0):
                    capacity_note = "Available system RAM limits this configuration to fewer GPUs."
            if host_capacity.get("restrictions"):
                capacity_note = " ".join(host_capacity["restrictions"])
            offer = {
                "id": public_id,
                "model": model,
                "pricing_mode": row["pricing_mode"],
                "gpu_models": json.loads(row["gpu_models_json"] or "[]"),
                "vram_per_gpu_mb": vram_mb,
                "vram_per_gpu_gb": round(vram_mb / 1024, 1),
                "available_count": max_quantity if fixed else len(available),
                "hardware_qualified_count": len(qualified),
                "currently_unclaimed_count": len(unclaimed),
                "capacity_note": capacity_note,
                "standard_package_rentable_count": model_standard_count,
                "reserved_or_rented_count": occupied,
                "internal_only_count": internal_only,
                "max_gpu_count": max_quantity,
                "supported_gpu_counts": list(range(1, max_quantity + 1)),
                "capacity_shortfall": capacity_shortfall,
                "host_capacity_shortfall": int(
                    host_capacity.get("capacity_shortfall") or 0
                ),
                "availability_details": availability_details,
                "availability_reasons": availability_reasons,
                "aggregate_vram_available_mb": len(available) * vram_mb,
                "aggregate_vram_available_gb": round(
                    len(available) * vram_mb / 1024, 1
                ),
                "aggregate_vram_note": (
                    "VRAM remains physically distributed across individual "
                    "GPUs and requires compatible multi-GPU software."
                ),
                "location_id": location["location_id"],
                "location": location["location"],
                "availability": (
                    "AVAILABLE"
                    if online and max_quantity > 0
                    else ("RESERVED" if online else "OFFLINE")
                ),
                "deployable": bool(online and max_quantity > 0),
                "available_vcpus": int(host_capacity.get("free_cpu") or 0),
                "available_memory_gb": round(
                    int(host.get("usable_memory_mb") or 0) / 1024, 1
                ),
                "available_storage_gb": round(
                    int(storage.get("remaining_uncommitted_bytes") or 0)
                    / 1024**3,
                    1,
                ),
                "pcie_links": links,
                "price": price,
                "hourly_price_by_gpu_count": hourly_prices,
                "standard_package": {
                    "vcpus_per_gpu": int(host_capacity.get("included_vcpus_per_gpu") or policy_row["vcpus_per_gpu"]),
                    "nominal_vram_gib_per_gpu": nominal_vram_gib(vram_mb),
                    "ram_gib_per_gpu": included_ram if fixed else int(
                        math.ceil(
                            nominal_vram_gib(vram_mb)
                            * float(
                                policy_row["ram_ratio_to_nominal_vram"]
                            )
                        )
                    ),
                    "included_storage_gib_per_gpu": int(
                        host_capacity["included_workspace_gib_per_gpu"]
                        if fixed else policy_row["included_storage_gib_per_gpu"]
                    ),
                    "additional_storage_gib_month_usd": float(
                        policy_row["additional_storage_gib_month_usd"]
                    ),
                    "included_in_gpu_price": True,
                },
                "benchmarks": MODEL_BENCHMARKS.get(model, {}),
                "internal_testing_only": True,
            }
            if not self._offer_matches(offer, query):
                continue
            result.append(offer)
        sort = query.get("sort", "recommended")
        if sort == "price":
            result.sort(
                key=lambda item: (
                    item["price"]["gpu_hour_usd"],
                    -item["available_count"],
                    item["id"],
                )
            )
        elif sort == "vram":
            result.sort(
                key=lambda item: (
                    -item["vram_per_gpu_mb"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        elif sort == "capacity":
            result.sort(
                key=lambda item: (
                    -item["available_count"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        else:
            result.sort(
                key=lambda item: (
                    -item["available_count"],
                    -item["vram_per_gpu_mb"],
                    item["price"]["gpu_hour_usd"],
                    item["id"],
                )
            )
        return result

    @staticmethod
    def _offer_matches(offer: dict[str, Any], query: dict[str, str]) -> bool:
        model = str(query.get("model") or "").strip().lower()
        if model and model not in offer["model"].lower():
            return False
        location = str(query.get("location") or "").strip().lower()
        if location and location not in offer["location"].lower():
            return False
        numeric_filters = (
            ("min_gpus", "available_count"),
            ("min_vram_gb", "vram_per_gpu_gb"),
            ("max_price", None),
            ("min_ram_gb", "available_memory_gb"),
            ("min_storage_gb", "available_storage_gb"),
        )
        for query_key, field in numeric_filters:
            if query_key not in query:
                continue
            try:
                expected = float(query[query_key])
            except (TypeError, ValueError):
                continue
            actual = (
                offer["price"]["gpu_hour_usd"]
                if field is None
                else float(offer[field])
            )
            if query_key == "max_price":
                if actual > expected:
                    return False
            elif actual < expected:
                return False
        if str(query.get("multi_gpu") or "").lower() in {"1", "true", "yes"}:
            if offer["max_gpu_count"] < 2:
                return False
        return True

    def public_offers(
        self, query: dict[str, str] | None = None
    ) -> dict[str, Any]:
        overview = self._catalog_overview()
        offers = self._build_offers(overview, query=query)
        return {
            "offers": offers,
            "count": len(offers),
            "fleet": self._public_fleet_counts(overview),
            "filters": {
                "models": sorted({offer["model"] for offer in offers}),
                "locations": sorted({offer["location"] for offer in offers}),
                "sort": ["recommended", "price", "vram", "capacity"],
            },
            "access": "private-internal-testing",
            "generated_at": overview.get("generated_at"),
        }

    def _public_fleet_counts(self, overview: dict[str, Any]) -> dict[str, int]:
        """Count physical GPUs once even when mixed and model offers overlap."""
        connection = self._connection()
        try:
            offers = connection.execute(
                "SELECT * FROM offers WHERE active = 1"
            ).fetchall()
            policy_row = self._standard_policy(connection)
        finally:
            connection.close()
        capacity_index = self._standard_capacity_index(overview, policy_row)
        hosts = {
            str(host.get("host_id")): host
            for host in overview.get("hosts", [])
        }
        covered_gpu_uuids: set[str] = set()
        for row in offers:
            host_id = str(row["host_id"])
            if self._is_mixed_offer(row):
                allowed_models = set(json.loads(row["gpu_models_json"] or "[]"))
                matching = [
                    gpu
                    for gpu in overview.get("gpus", [])
                    if str(gpu.get("host_id")) == host_id
                    and str(gpu.get("model")) in allowed_models
                ]
            else:
                matching = [
                    gpu
                    for gpu in overview.get("gpus", [])
                    if str(gpu.get("host_id")) == host_id
                    and str(gpu.get("model")) == str(row["model"])
                ]
            covered_gpu_uuids.update(str(gpu["uuid"]) for gpu in matching)
        qualified_uuids = {
            str(gpu["uuid"])
            for gpu in overview.get("gpus", [])
            if str(gpu["uuid"]) in covered_gpu_uuids
            and bool(gpu.get("commercial_qualified"))
        }
        available_uuids: dict[str, set[str]] = defaultdict(set)
        offered_host_ids: set[str] = set()
        for gpu in overview.get("gpus", []):
            uuid = str(gpu["uuid"])
            if uuid not in qualified_uuids:
                continue
            host_id = str(gpu.get("host_id"))
            offered_host_ids.add(host_id)
            host = hosts.get(host_id) or {}
            available_set = set(
                (capacity_index.get(host_id) or {}).get(
                    "available_rentable_gpu_uuids"
                )
                or []
            )
            if (
                host.get("status") == "ONLINE"
                and self._offer_gpu_available(gpu)
                and uuid in available_set
            ):
                available_uuids[host_id].add(uuid)
        return {
            "qualified_gpu_count": len(qualified_uuids),
            "available_gpu_count": sum(
                min(len(uuids), int(capacity_index[host_id]["remaining_slots"]))
                for host_id, uuids in available_uuids.items()
            ),
            "hosts_with_offers": len(offered_host_ids),
        }

    def public_pricing(self) -> dict[str, Any]:
        connection = self._connection()
        try:
            rows = connection.execute(
                "SELECT * FROM pricing WHERE active = 1 ORDER BY model"
            ).fetchall()
            policy_row = self._standard_policy(connection)
        finally:
            connection.close()
        return {
            "notice": (
                "Published commercial rates. Service-credit checkout may be "
                "unavailable while launch gates remain in review."
            ),
            "included_resources_effective_at": dict(policy_row).get("included_resources_effective_at"),
            "adaptive_cpu_effective_at": dict(policy_row).get("adaptive_cpu_effective_at"),
            SYSTEM_RAM_POLICY_KEY: dict(policy_row).get(SYSTEM_RAM_POLICY_KEY),
            "models": [
                {
                    "model": row["model"],
                    **self._pricing_public(row, policy_row),
                    **(
                        {"included_system_ram_gib_per_gpu": RIG2_SYSTEM_RAM_GIB}
                        if dict(policy_row).get(SYSTEM_RAM_POLICY_KEY) and row["model"] == RIG2_GPU_MODEL
                        else {}
                    ),
                }
                for row in rows
            ],
            "resources": {
                "cpu": (
                    "CPU is included. Choose an available allocation during GPU Cloud review"
                    if dict(policy_row).get("adaptive_cpu_effective_at") else "8 vCPU per rented GPU"
                ),
                "memory": (
                    "The RTX 4090 includes 20 GiB system RAM per GPU at its current location. "
                    "Other offers include system RAM equal to nominal GPU VRAM"
                    if dict(policy_row).get(SYSTEM_RAM_POLICY_KEY)
                    else "System RAM equals each GPU’s nominal VRAM"
                ),
                "included_storage": "Encrypted local SSD is included. Capacity is shown in the deployment quote.",
                "stopped_policy": "Stopped instances keep their workspace at no ongoing charge, subject to the retention policy.",
            } if dict(policy_row).get("included_resources_effective_at") else {
                "cpu": (
                    f"{int(policy_row['vcpus_per_gpu'])} vCPU per rented GPU "
                    "included in the GPU price"
                ),
                "memory": (
                    "Up to nominal GPU VRAM RAM per rented GPU, included in "
                    "the GPU price. Full-host allocations may use a transparent "
                    "capacity-balanced package above the documented minimum."
                ),
                "included_storage": (
                    f"{int(policy_row['included_storage_gib_per_gpu'])} GiB "
                    "local encrypted SSD per rented GPU, included"
                ),
                "additional_storage": (
                    f"${float(policy_row['additional_storage_gib_month_usd']):.4f} "
                    "per GiB per 30-day month (720 hours)"
                ),
                "month_definition": "30 days = 720 hours",
                "stopped_policy": (
                    "Stop releases compute and bills the entire reserved SSD "
                    "at the storage-only rate; files remain accessible."
                ),
            },
            "standard_package_policy": {
                "included_resources_effective_at": dict(policy_row).get("included_resources_effective_at"),
                "vcpus_per_gpu": int(policy_row["vcpus_per_gpu"]),
                "ram_ratio_to_nominal_vram": float(
                    policy_row["ram_ratio_to_nominal_vram"]
                ),
                "included_storage_gib_per_gpu": int(
                    policy_row["included_storage_gib_per_gpu"]
                ),
                "additional_storage_gib_month_usd": float(
                    policy_row["additional_storage_gib_month_usd"]
                ),
                "min_vcpus_per_gpu": int(policy_row["min_vcpus_per_gpu"]),
                "min_memory_gib_per_gpu": int(
                    policy_row["min_memory_gib_per_gpu"]
                ),
                "max_gpus_per_allocation": int(
                    policy_row["max_gpus_per_allocation"]
                ),
                "policy_version": int(policy_row["policy_version"]),
            },
        }

    def public_templates(
        self,
        auth: dict[str, Any] | None = None,
        *,
        offer_id: str = "",
        gpu_count: int | None = None,
    ) -> dict[str, Any]:
        overview = self._overview()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._sync_offer_ids(connection, overview, self._now())
            offer = (
                self._offer_record(connection, offer_id) if offer_id else None
            )
            policy_row = self._standard_policy(connection)
            rows = connection.execute(
                "SELECT * FROM templates ORDER BY active DESC, name"
            ).fetchall()
            rules_by_template: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for rule in connection.execute(
                "SELECT * FROM template_qualifications WHERE active = 1"
            ).fetchall():
                payload = dict(rule)
                payload["evidence"] = json.loads(
                    payload.pop("evidence_json") or "{}"
                )
                payload["validated_at"] = self._iso(
                    payload.get("validated_at")
                )
                rules_by_template[str(payload["template_id"])].append(payload)
        finally:
            connection.close()
        maximum_gpus = self._max_gpus_per_allocation(policy_row)
        if gpu_count is not None and not (1 <= gpu_count <= maximum_gpus):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                f"Choose between one and {maximum_gpus} GPUs",
            )
        approved = bool(
            auth
            and (
                auth["user"]["role"] == "admin"
                or (
                    auth["user"]["status"] == "APPROVED"
                    and auth["user"]["email_verified"]
                )
            )
        )
        capacity_index = self._standard_capacity_index(
            overview, policy_row
        )
        templates = []
        for row in rows:
            template = dict(row)
            template_max = self._template_max_gpu_count(row)
            commercial_supply_chain_qualified = bool(
                row["commercial_supply_chain_qualified"]
            )
            qualification_label = (
                "production-qualified"
                if commercial_supply_chain_qualified
                else str(row["qualification"])
            )
            template["active"] = bool(template["active"])
            template["template_version"] = template.get("template_version")
            template["cuda_version"] = template.get("cuda_version")
            template["image_digest"] = template.get("image_digest")
            template["capabilities"] = json.loads(
                template.get("capabilities_json") or "[]"
            )
            structural_decision: TemplateQualificationDecision | None = None
            decision: TemplateQualificationDecision | None = None
            compatible_gpu_counts: list[int] = []
            available_gpu_counts: list[int] = []
            if offer is not None and gpu_count is not None:
                structural_decision = self._evaluate_template_decision(
                    connection=None,
                    overview=overview,
                    offer=offer,
                    template=template,
                    rules=rules_by_template.get(template["id"], []),
                    gpu_count=gpu_count,
                    policy_row=policy_row,
                    capacity_index=capacity_index,
                    check_availability=False,
                )
                decision = self._evaluate_template_decision(
                    connection=None,
                    overview=overview,
                    offer=offer,
                    template=template,
                    rules=rules_by_template.get(template["id"], []),
                    gpu_count=gpu_count,
                    policy_row=policy_row,
                    capacity_index=capacity_index,
                )
            if offer is not None:
                lower = max(1, int(row["min_gpu_count"]))
                upper = template_max
                for candidate_count in range(lower, upper + 1):
                    if (
                        candidate_count == gpu_count
                        and structural_decision is not None
                    ):
                        candidate_structural = structural_decision
                    else:
                        candidate_structural = self._evaluate_template_decision(
                            connection=None,
                            overview=overview,
                            offer=offer,
                            template=template,
                            rules=rules_by_template.get(template["id"], []),
                            gpu_count=candidate_count,
                            policy_row=policy_row,
                            capacity_index=capacity_index,
                            check_availability=False,
                        )
                    if candidate_structural.qualified:
                        compatible_gpu_counts.append(candidate_count)
                        if (
                            candidate_count == gpu_count
                            and decision is not None
                        ):
                            candidate_live = decision
                        else:
                            candidate_live = self._evaluate_template_decision(
                                connection=None,
                                overview=overview,
                                offer=offer,
                                template=template,
                                rules=rules_by_template.get(template["id"], []),
                                gpu_count=candidate_count,
                                policy_row=policy_row,
                                capacity_index=capacity_index,
                            )
                        if candidate_live.qualified:
                            available_gpu_counts.append(candidate_count)
            declared_count_range = bool(
                gpu_count is not None
                and int(row["min_gpu_count"])
                <= gpu_count
                <= template_max
            )
            compatible = bool(
                structural_decision
                and structural_decision.qualified
                and declared_count_range
            )
            available = bool(
                compatible and decision and decision.qualified
            )
            disabled_reason = (
                (
                    f"Choose {int(row['min_gpu_count'])}–"
                    f"{template_max} GPUs for this environment, "
                    "or select a different template."
                )
                if structural_decision
                and structural_decision.qualified
                and not declared_count_range
                else structural_decision.reason
                if structural_decision and not structural_decision.qualified
                else decision.reason
                if compatible and decision and not decision.qualified and decision.code in ("RESOURCE_UNAVAILABLE", "SSD_UNAVAILABLE")
                else "Compatible — temporarily out of capacity."
                if compatible
                else (
                    ""
                    if structural_decision
                    else "Select a GPU offer and quantity to check compatibility."
                )
            )
            compatibility_status = (
                "available"
                if available
                else "temporarily_unavailable"
                if compatible
                else "not_qualified"
                if structural_decision
                and structural_decision.code
                in {
                    "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
                    "TEMPLATE_DISABLED",
                    "TEMPLATE_UNAVAILABLE",
                    "TEMPLATE_VERSION_MISMATCH",
                    "IMAGE_VERSION_MISMATCH",
                    "IMAGE_IDENTITY_MISMATCH",
                    "DRIVER_UNQUALIFIED",
                }
                else "incompatible"
                if offer is not None and gpu_count is not None
                else "unscoped"
            )
            display_decision = structural_decision or decision
            templates.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "description": row["description"],
                    "runtime_profile": row["runtime_profile"],
                    "template_version": row["template_version"],
                    "cuda_version": row["cuda_version"],
                    "registry_digest": row["registry_digest"],
                    "catalog_tier": row["catalog_tier"],
                    "browser_mode": row["application_browser_mode"],
                    "capabilities": template["capabilities"],
                    "qualification": qualification_label,
                    "qualification_note": row["qualification_note"],
                    "min_gpu_count": row["min_gpu_count"],
                    "max_gpu_count": template_max,
                    "compatible": compatible,
                    "available": available,
                    "compatibility_status": compatibility_status,
                    "disabled_reason": disabled_reason,
                    "qualification_checks": (
                        (
                            list(structural_decision.checks)
                            + (
                                [
                                    {
                                        "code": "live_capacity",
                                        "passed": available,
                                        "message": (
                                            "Resources are available now"
                                            if available
                                            else "Compatible, but capacity is temporarily unavailable"
                                        ),
                                    }
                                ]
                                if structural_decision.qualified
                                and (
                                    not declared_count_range
                                    or (
                                        decision is not None
                                        and not decision.qualified
                                    )
                                )
                                else []
                            )
                        )
                        if structural_decision
                        else []
                    ),
                    "qualification_summary": (
                        {
                            "gpu_model": display_decision.details.get("gpu_model") if display_decision else None,
                            "gpu_count": display_decision.details.get("gpu_count") if display_decision else None,
                            "driver_range": (
                                f">={display_decision.details.get('driver_min')} "
                                f"<{display_decision.details.get('driver_max_exclusive')}"
                                if display_decision and display_decision.details.get("driver_min")
                                else None
                            ),
                            "cuda_version": display_decision.details.get(
                                "cuda_version"
                            ) if display_decision else None,
                            "template_version": display_decision.details.get(
                                "template_version"
                            ) if display_decision else None,
                            "image_digest_qualified": bool(
                                display_decision
                                and display_decision.details.get("image_digest")
                            ),
                            "registry_digest": display_decision.details.get(
                                "registry_digest"
                            ) if display_decision else None,
                            "require_same_numa": bool(
                                display_decision
                                and display_decision.details.get(
                                    "require_same_numa"
                                )
                            ),
                            "topology": display_decision.details.get(
                                "shared_topology", []
                            ) if display_decision else [],
                        }
                        if compatible
                        else None
                    ),
                    "available_for_internal_testing": bool(
                        row["active"]
                        and row["qualification"] in QUALIFIED_TEMPLATE_STATES
                        and available
                    ),
                    "deployable_for_current_account": bool(
                        approved
                        and row["active"]
                        and row["qualification"] in QUALIFIED_TEMPLATE_STATES
                        and available
                    ),
                    "commercial_supply_chain_qualified": commercial_supply_chain_qualified,
                    "commercial_qualification": json.loads(
                        row["commercial_evidence_json"] or "{}"
                    ),
                    "signed_internal_image": (
                        row["supply_chain_state"] == "signed-internal"
                    ),
                    "internal_supply_chain_note": (
                        "Signed internal registry image with enforced SBOM "
                        "attestation; production commercial qualification "
                        "remains a launch blocker."
                        if (
                            not commercial_supply_chain_qualified
                            and row["supply_chain_state"] == "signed-internal"
                        )
                        else (
                            "Trusted-internal legacy image only. Digest-only "
                            "registry publication, signature enforcement, SBOM, "
                            "and vulnerability gates are not active for this "
                            "image."
                        )
                        if not commercial_supply_chain_qualified
                        else ""
                    ),
                    "compatible_gpu_counts": compatible_gpu_counts,
                    "available_gpu_counts": available_gpu_counts,
                    "max_compatible_gpu_count": (
                        max(compatible_gpu_counts)
                        if compatible_gpu_counts
                        else None
                    ),
                }
            )
        return {
            "offer_id": offer_id or None,
            "gpu_count": gpu_count,
            "generated_at": overview.get("generated_at"),
            "templates": templates,
            "custom_images_enabled": False,
        }

    def public_apps(self) -> dict[str, Any]:
        """Return the qualified application catalog from scheduler inventory."""
        overview = self._catalog_overview()
        offers = self._build_offers(overview)
        offer_by_id = {offer["id"]: offer for offer in offers}
        connection = self._connection()
        try:
            policy_row = self._standard_policy(connection)
            template_rows = connection.execute(
                """
                SELECT * FROM templates
                WHERE (active = 1 AND application_listed = 1)
                   OR (active = 0 AND application_browser_mode <> 'none')
                ORDER BY application_order, name
                """
            ).fetchall()
            rules: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for rule_row in connection.execute(
                "SELECT * FROM template_qualifications WHERE active = 1"
            ).fetchall():
                rule = dict(rule_row)
                rule["evidence"] = json.loads(
                    rule.pop("evidence_json") or "{}"
                )
                rules[str(rule["template_id"])].append(rule)
            offer_rows = {
                row["public_id"]: row
                for row in connection.execute(
                    "SELECT * FROM offers WHERE active = 1"
                ).fetchall()
            }
            pricing_rows = {
                str(row["model"]): row
                for row in connection.execute(
                    "SELECT * FROM pricing WHERE active = 1"
                ).fetchall()
            }
        finally:
            connection.close()
        capacity_index = self._standard_capacity_index(
            overview, policy_row
        )
        category_labels = {
            "image_video": "Image & Video Generation",
            "language_models": "Language Models",
            "ai_development": "AI Development",
            "training": "Training & Fine-Tuning",
            "audio": "Audio & Transcription",
        }
        apps: list[dict[str, Any]] = []
        for row in template_rows:
            template = dict(row)
            template["active"] = bool(template["active"])
            template_id = str(template["id"])
            candidates: list[dict[str, Any]] = []
            for offer in offers:
                if offer["id"] not in offer_rows:
                    continue
                minimum_vram = int(
                    row["application_min_vram_gb"] or 0
                )
                if float(offer.get("vram_per_gpu_gb") or 0) < minimum_vram:
                    continue
                minimum = max(1, int(row["min_gpu_count"]))
                maximum = min(
                    self._template_max_gpu_count(row),
                    max(
                        int(offer["max_gpu_count"]),
                        int(offer.get("hardware_qualified_count") or 0),
                    ),
                )
                for count in range(minimum, maximum + 1):
                    structural_decision = self._evaluate_template_decision(
                        connection=None,
                        overview=overview,
                        offer=offer_rows[offer["id"]],
                        template=template,
                        rules=rules.get(template_id, []),
                        gpu_count=count,
                        policy_row=policy_row,
                        capacity_index=capacity_index,
                        check_availability=False,
                    )
                    if not structural_decision.qualified:
                        continue
                    live_decision = self._evaluate_template_decision(
                        connection=None,
                        overview=overview,
                        offer=offer_rows[offer["id"]],
                        template=template,
                        rules=rules.get(template_id, []),
                        gpu_count=count,
                        policy_row=policy_row,
                        capacity_index=capacity_index,
                    )
                    selected_uuids = (
                        live_decision.selected_gpu_uuids if live_decision.qualified
                        else structural_decision.selected_gpu_uuids
                    )
                    selected_set = set(selected_uuids)
                    selected_models = [
                        str(gpu.get("model") or "")
                        for gpu in overview.get("gpus", [])
                        if str(gpu.get("uuid") or "") in selected_set
                    ]
                    if (
                        len(selected_models) != count
                        or any(
                            model not in pricing_rows
                            for model in selected_models
                        )
                    ):
                        continue
                    distinct_models = sorted(set(selected_models))
                    gpu_model = (
                        distinct_models[0]
                        if len(distinct_models) == 1
                        else str(offer["model"])
                    )
                    available_allocations = self._offer_allocation_available_count(
                        overview,
                        str(offer_rows[offer["id"]]["host_id"]),
                        selected_uuids,
                        capacity_index,
                    )
                    available_now = bool(live_decision.qualified and available_allocations >= count)
                    exact_hourly_usd = sum(
                        float(pricing_rows[model]["gpu_hour_usd"])
                        for model in selected_models
                    )
                    environment = template_id in {"jupyterlab", "pytorch-cuda", "ubuntu-cuda"}
                    resources = {}
                    if environment and available_now:
                        host_id = str(offer_rows[offer["id"]]["host_id"])
                        try:
                            limits = self._host_fair_share_limits(
                                overview, host_id, count, policy_row,
                                selected_gpu_uuids=list(selected_uuids),
                                capacity=capacity_index.get(host_id),
                                required_vcpus=live_decision.details["min_vcpus"],
                            )
                        except ServiceError as error:
                            if error.status != 409:
                                raise
                            available_now = False
                        else:
                            resources = {
                                "included_vcpus": limits.get("recommended_vcpus_total", count * limits["recommended_vcpus_per_gpu"]),
                                "included_memory_gib": limits.get(
                                    "recommended_memory_mb_total",
                                    count * limits["recommended_memory_gib_per_gpu"] * 1024,
                                ) / 1024,
                                "included_storage_gib": limits["included_storage_gb"],
                            }
                    candidates.append(
                        {
                            **resources,
                            "offer_id": offer["id"],
                            "gpu_model": gpu_model,
                            "gpu_count": count,
                            "location": offer["location"],
                            "location_id": offer["location_id"],
                            "vram_per_gpu_gb": offer["vram_per_gpu_gb"],
                            "aggregate_vram_gb": round(
                                offer["vram_per_gpu_gb"] * count, 1
                            ),
                            "available_count": available_allocations,
                            "available": available_now,
                            "availability_status": (
                                "available"
                                if available_now
                                else "temporarily_unavailable"
                            ),
                            "availability_reason": (
                                ""
                                if available_now
                                else "Compatible — temporarily out of capacity."
                            ),
                            "hourly_usd": round(exact_hourly_usd, 8),
                            "recommendation": "",
                        }
                    )
                    if not environment:
                        break
            recommended_target = int(
                row["application_recommended_vram_gb"] or 0
            )
            available_candidates = [item for item in candidates if item["available"]]
            headroom = [
                item
                for item in available_candidates
                if float(item["vram_per_gpu_gb"]) >= recommended_target
            ] or available_candidates
            recommended = min(
                headroom,
                key=lambda item: (
                    item["hourly_usd"],
                    -float(item["vram_per_gpu_gb"]),
                    item["location"],
                ),
                default=None,
            )
            for item in candidates:
                is_recommended = item is recommended
                item["recommended"] = is_recommended
                item["recommendation"] = (
                    (
                        f"Recommended: {item['gpu_model'].replace('NVIDIA GeForce ', '')} "
                        f"provides {item['vram_per_gpu_gb']} GB VRAM per GPU, "
                        f"meeting the {recommended_target} GB target at "
                        f"${item['hourly_usd']:.4f}/hour with live qualified capacity."
                    )
                    if is_recommended
                    else (
                        f"Qualified alternative: {item['gpu_model'].replace('NVIDIA GeForce ', '')} "
                        f"provides {item['vram_per_gpu_gb']} GB VRAM per GPU and "
                        f"costs ${item['hourly_usd']:.4f}/hour."
                    )
                )
            candidates.sort(
                key=lambda item: (
                    not item["recommended"],
                    item["hourly_usd"],
                    -float(item["vram_per_gpu_gb"]),
                )
            )
            compatible = bool(
                row["active"]
                and row["qualification"] in QUALIFIED_TEMPLATE_STATES
                and candidates
            )
            deployable = bool(
                row["active"]
                and row["qualification"] in QUALIFIED_TEMPLATE_STATES
                and available_candidates
            )
            disabled_reason = ""
            if row["qualification"] not in QUALIFIED_TEMPLATE_STATES:
                disabled_reason = row["qualification_note"]
            elif not row["active"]:
                disabled_reason = (
                    "This application is disabled pending qualification."
                )
            elif not candidates:
                disabled_reason = (
                    "Compatible configurations are temporarily out of capacity."
                )
            elif not available_candidates:
                disabled_reason = "Compatible — temporarily out of capacity."
            apps.append(
                {
                    "id": template_id,
                    "name": row["name"],
                    "category": row["application_category"],
                    "category_label": category_labels.get(
                        row["application_category"],
                        row["application_category"],
                    ),
                    "summary": row["application_summary"],
                    "description": row["description"],
                    "action_label": row["application_action_label"],
                    "browser_mode": row["application_browser_mode"],
                    "application_kind": row["application_kind"],
                    "models": json.loads(row["model_options_json"] or "[]"),
                    "qualification": (
                        "production-qualified"
                        if bool(row["commercial_supply_chain_qualified"])
                        else row["qualification"]
                    ),
                    "commercial_supply_chain_qualified": bool(
                        row["commercial_supply_chain_qualified"]
                    ),
                    "qualification_note": row["qualification_note"],
                    "featured": bool(row["application_featured"]),
                    "compatible": compatible,
                    "deployable": deployable,
                    "disabled_reason": disabled_reason,
                    "starting_hourly_usd": (
                        min(item["hourly_usd"] for item in available_candidates)
                        if available_candidates
                        else None
                    ),
                    "compatible_configurations": candidates,
                }
            )
        return {
            "apps": apps,
            "count": len(apps),
            "categories": category_labels,
            "generated_at": overview.get("generated_at"),
            "owned_infrastructure": True,
        }

    @staticmethod
    def _model_catalog_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        item = dict(row)
        return {
            "id": item["id"],
            "template_id": item["template_id"],
            "name": item["name"],
            "family": item["family"],
            "version": item["version"],
            "workload": item["workload"],
            "license": item["license"],
            "artifact_bytes": int(item.get("artifact_bytes") or 0),
            "precision": item["precision"],
            "required_vram_gb": int(item.get("required_vram_gb") or 0),
            "recommended_vram_gb": int(item.get("recommended_vram_gb") or 0),
            "supported_gpu_models": json.loads(
                item.get("supported_gpu_models_json") or "[]"
            ),
            "min_gpu_count": int(item.get("min_gpu_count") or 1),
            "max_gpu_count": int(item.get("max_gpu_count") or 1),
            "runtime_compatibility": item.get("runtime_compatibility") or "",
            "context_length": item.get("context_length"),
            "limits": json.loads(item.get("limits_json") or "{}"),
            "benchmarks": json.loads(item.get("benchmarks_json") or "{}"),
            "cache_id": item.get("cache_id"),
            "qualification_state": item.get("qualification_state") or "pending",
            "qualification": json.loads(
                item.get("qualification_json") or "{}"
            ),
        }

    @staticmethod
    def _host_cache_entries(host: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
        cache = (host or {}).get("model_cache") or {}
        return {
            str(entry.get("cache_id")): entry
            for entry in cache.get("entries") or []
            if isinstance(entry, dict) and entry.get("cache_id")
        }

    def _require_model_cache(
        self, overview: dict[str, Any], host_id: str, cache_ids: list[str],
        revisions: dict[str, str] | None = None,
    ) -> None:
        if not cache_ids:
            return
        host = next((item for item in overview.get("hosts", []) if item.get("host_id") == host_id), None)
        entries = self._host_cache_entries(host)
        if any(
            not self._model_cache_entry_ready(entries.get(cache_id), (revisions or {}).get(cache_id))
            for cache_id in cache_ids
        ):
            raise ServiceError(
                409, "MODEL_NOT_CACHED",
                "The approved model is not yet verified in this host's local cache. Choose another recommended host or wait for cache preparation.",
            )

    @staticmethod
    def _model_cache_entry_ready(entry: dict[str, Any] | None, revision: str | None) -> bool:
        return bool(
            entry and entry.get("state") == "ready"
            and (revision is None or entry.get("revision") == revision)
        )

    @staticmethod
    def _model_configuration_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        item = dict(row)
        return {
            "id": item["id"],
            "model_id": item["model_id"],
            "template_id": item["template_id"],
            "host_id": item["host_id"],
            "gpu_model": item["gpu_model"],
            "gpu_count": int(item["gpu_count"]),
            "parallelism": item["parallelism"],
            "parallel_size": int(item["parallel_size"]),
            "precision": item["precision"],
            "context_length": item.get("context_length"),
            "max_model_len": item.get("max_model_len"),
            "runtime_version": item["runtime_version"],
            "cache_ids": json.loads(item.get("cache_ids_json") or "[]"),
            "limits": json.loads(item.get("limits_json") or "{}"),
            "benchmarks": json.loads(item.get("benchmarks_json") or "{}"),
            "qualification_state": item.get("qualification_state") or "pending",
            "qualification": json.loads(
                item.get("qualification_json") or "{}"
            ),
        }

    @staticmethod
    def _studio_hardware_reason(config, host, overview, available, cache_ready, code):
        """Explain a failed live decision without disclosing internal placement or diagnostics."""
        if not host or host.get("status") != "ONLINE":
            return "Waiting for a fresh hardware check."
        if host.get("scheduling_enabled") is False or host.get("operator_state") == "MAINTENANCE":
            return "Hardware maintenance is in progress."
        matching = [
            gpu for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == config["host_id"] and gpu.get("model") == config["gpu_model"]
        ]
        needed = config["gpu_count"]
        if available < needed:
            prefix = f"{available} of {needed} GPUs available. " if needed > 1 else ""
            holds = [
                g["thermal"].get("status") for g in matching
                if (g.get("thermal") or {}).get("blocked") is True
            ]
            if len(matching) - len(holds) < needed and holds:
                if "unavailable" in holds:
                    return prefix + "Waiting for a fresh safety check."
                if any(status in ("inspection", "critical") for status in holds):
                    return prefix + "Hardware inspection required."
                return prefix + "Cooling checks in progress."
            if any(g.get("instance_id") or g.get("state") in ("RESERVED", "RENTED", "PROVISIONING")
                   for g in matching):
                return prefix + "Hardware is in use."
        if not cache_ready:
            return "Required models are temporarily unavailable."
        if code == "RESOURCE_UNAVAILABLE":
            return "Not enough CPU, memory or storage is free."
        if code == "GPU_TOPOLOGY_UNQUALIFIED" or needed > 1:
            return "No compatible GPU group is free."
        return "No compatible GPU is free."

    def _model_configuration_candidates(
        self,
        *,
        model: dict[str, Any],
        configurations: list[sqlite3.Row],
        offers: list[dict[str, Any]],
        offer_rows: dict[str, sqlite3.Row],
        hosts: dict[str, dict[str, Any]],
        templates: dict[str, dict[str, Any]],
        rules: dict[str, list[dict[str, Any]]],
        overview: dict[str, Any],
        policy_row: sqlite3.Row,
        capacity_index: dict[str, Any],
        pricing_rows: dict[str, sqlite3.Row],
        studio_user: str | None = None, studio_only: bool = False,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        candidates: list[dict[str, Any]] = []
        unavailable: list[str] = []
        for row in configurations:
            config = self._model_configuration_public(row)
            if config["qualification_state"] != "qualified":
                continue
            template = templates.get(config["template_id"])
            if not template or not template.get("active"):
                continue
            template, model_rules = self._model_runtime_selection(
                template, rules.get(config["template_id"], []), row,
            )
            offer = next(
                (
                    item
                    for item in offers
                    if item["id"] in offer_rows
                    and str(offer_rows[item["id"]]["host_id"])
                    == config["host_id"]
                    and self._offer_supports_gpu_model(
                        offer_rows[item["id"]], config["gpu_model"]
                    )
                ),
                None,
            )
            if not offer:
                continue
            count = config["gpu_count"]
            # Admission may temporarily exclude the entire host. Count only real
            # inventory for display, never pass this count into live qualification.
            visible_count = sum(
                1 for gpu in overview.get("gpus", [])
                if gpu.get("host_id") == config["host_id"] and gpu.get("model") == config["gpu_model"]
                and self._studio_display_gpu(gpu)
            ) if studio_only else 0
            if count > min(
                max(
                    int(offer.get("max_gpu_count") or 0),
                    int(offer.get("hardware_qualified_count") or 0), visible_count,
                ),
                self._template_max_gpu_count(template),
            ):
                continue
            host = hosts.get(config["host_id"]) or next(
                (
                    item
                    for item in overview.get("hosts", [])
                    if item.get("host_id") == config["host_id"]
                ),
                None,
            )
            host_cache = self._host_cache_entries(host)
            cache_revisions = model_rules[0].get("cache_revisions", {}) if model_rules else {}
            cache_ready = True
            for cache_id in config["cache_ids"]:
                if not self._model_cache_entry_ready(host_cache.get(str(cache_id)), cache_revisions.get(cache_id)):
                    cache_ready = False
                    unavailable.append(
                        f"{offer['location']} has not verified {cache_id} in its local cache"
                    )
                    break
            storage_gb = max(
                int(row["default_storage_gb"] or 20),
                count
                * int(policy_row["included_storage_gib_per_gpu"]),
            )
            pricing_row = pricing_rows.get(str(config["gpu_model"]))
            if pricing_row is None:
                unavailable.append(
                    f"Pricing is unavailable for {config['gpu_model']}"
                )
                continue
            snapshot = snapshot_from_pricing_row(
                pricing_row,
                self._pricing_policy_for_host(
                    policy_row, capacity_index.get(config["host_id"], {}),
                    config["host_id"], config["gpu_model"], int(offer["vram_per_gpu_mb"]),
                ),
                now=self._now(),
                nominal_vram_mb=int(offer["vram_per_gpu_mb"]),
            )
            requested_vcpus = int(row["recommended_vcpus"] or 0) or None
            requested_memory = int(row["recommended_memory_mb"] or 0) or None
            fixed = bool(dict(policy_row).get("included_resources_effective_at"))
            if fixed:
                storage_gb = count * int(
                    (capacity_index.get(config["host_id"]) or {}).get("included_workspace_gib_per_gpu") or 0
                )
                requested_vcpus = None
                requested_memory = None
            quote = quote_snapshot(
                snapshot,
                gpu_count=count,
                storage_gb=storage_gb,
                vcpus=requested_vcpus,
                memory_mb=requested_memory,
            )
            configuration = quote["configuration"]
            structural_decision = self._evaluate_template_decision(
                connection=None,
                overview=overview,
                offer=offer_rows[offer["id"]],
                template=template,
                rules=model_rules,
                gpu_count=count,
                policy_row=policy_row,
                capacity_index=capacity_index,
                required_gpu_model=str(config["gpu_model"]),
                check_availability=False, studio_display=studio_only,
            )
            if not structural_decision.qualified:
                unavailable.append(structural_decision.reason)
                continue
            grant = None
            image_bundle = None
            if studio_user and config["template_id"] == "comfyui-image":
                image_grant = image_contract(self.config, studio_user, config["host_id"], model["id"], count,
                                             structural_decision.contract(dict(template)), configuration_id=config["id"])
                if image_grant.get("image_studio") and all(
                    self._model_cache_entry_ready(host_cache.get(k), rev)
                    for k, rev in image_grant["cache_revisions"].items()
                ):
                    image_bundle = dict(release=image_grant["image_studio"], features=image_grant["image_features"],
                                        tier="Pro" if image_grant.get("image_pro_configuration") else "Essential",
                                        models=["FLUX.2 Klein 4B", "SDXL Base 1.0"] + [
                                            title for flag,title in (("zimage","Z-Image Turbo"),("base","Klein Base 4B"),
                                                                     ("qwen-edit","Qwen-Image-Edit-2511"))
                                            if flag in image_grant["image_features"]])
            # These placements qualified the signed editor only. Keep the
            # legacy guided catalog and public model list unchanged.
            if str(config["id"]).startswith("mc-image281-") and not image_bundle:
                continue
            if studio_user and config["template_id"] == "comfyui-video":
                grant = editor_contract(self.config, studio_user, config["host_id"], model["id"], count,
                                        structural_decision.contract(dict(template)))
                if grant.get("creator_editor"):
                    cache_revisions = grant["cache_revisions"]
                    cache_ready = cache_ready and all(
                        self._model_cache_entry_ready(host_cache.get(key), revision)
                        for key, revision in cache_revisions.items()
                    )
            if studio_only:
                package = studio_package(self.config, config["host_id"], model["id"], count,
                                         structural_decision.contract(dict(template)))
                if not package:
                    continue
                cache_ready = cache_ready and all(
                    self._model_cache_entry_ready(host_cache.get(key), revision)
                    for key, revision in package[1].items()
                )
            elif compact_workspace(config["host_id"], model["id"], count) and not (grant or {}).get("creator_editor"):
                continue
            host_capacity = capacity_index.get(config["host_id"], {})
            if host_capacity.get("cpu_policy_version") == 2:
                minimum, target, maximum = cpu_range(host_capacity["free_cpu"], host_capacity["cpu_candidates"],
                                                      count, structural_decision.details["min_vcpus"])
                if minimum <= maximum:
                    quote = quote_snapshot(snapshot, gpu_count=count, storage_gb=storage_gb, vcpus=target)
                    configuration = quote["configuration"]
            live_decision = self._evaluate_template_decision(
                connection=None,
                overview=overview,
                offer=offer_rows[offer["id"]],
                template=template,
                rules=model_rules,
                gpu_count=count,
                policy_row=policy_row,
                capacity_index=capacity_index,
                vcpus=int(configuration["vcpus"]),
                memory_mb=int(configuration["memory_mb"]),
                storage_bytes=storage_gb * 1024**3,
                required_gpu_model=str(config["gpu_model"]),
            )
            available_count = self._offer_model_available_count(
                overview,
                str(config["host_id"]),
                str(config["gpu_model"]),
                capacity_index,
            )
            available_now = bool(
                cache_ready
                and available_count >= count
                and live_decision.qualified
            )
            if not cache_ready:
                availability_reason = (
                    "The verified shared model cache is temporarily unavailable "
                    "on the qualified host."
                )
            elif not available_now:
                availability_reason = (
                    live_decision.reason if live_decision.code == "RESOURCE_UNAVAILABLE"
                    else "Temporarily out of capacity." if available_count < count
                    else live_decision.reason
                )
            else:
                availability_reason = ""
            studio = catalog_workspace(config["host_id"], config["gpu_model"], count, model["id"],
                                       cache_revisions, cache_ready, grant=grant) if config["template_id"] == "comfyui-video" else None
            if studio_only:
                studio = studio_comparison(package, cache_ready, complete_studio_package(package, grant))
                studio["hardware_available"] = available_now
                if not available_now:
                    availability_reason = self._studio_hardware_reason(
                        config, host, overview, available_count, cache_ready, live_decision.code,
                    )
                    if cache_ready and live_decision.code == "RESOURCE_UNAVAILABLE":
                        availability_reason = live_decision.reason
                    studio["hardware_reason"] = availability_reason
            # Compare only the identical cold, seeded production workload. The
            # legacy row and all outstanding quote snapshots remain untouched.
            if (config["id"] == "mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single"
                    and (studio_only or (grant or {}).get("creator_editor"))):
                config = {**config, "benchmarks": {
                    "width": 832, "height": 480, "frames": 49, "steps": 20, "fps": 24,
                    "benchmark_protocol": "wan22-5b-614275-832x480-49f-20steps-cold",
                    "generation_seconds": 33.615, "warm_generation_seconds": 26.129,
                    "peak_gpu_memory_mib": 23164, "peak_container_memory_bytes": 8453029888,
                }}
            benchmarks = {**model["benchmarks"], **config["benchmarks"]}
            candidates.append(
                {
                    "id": f"{config['id']}:{offer['id']}",
                    "configuration_id": config["id"],
                    **({"creative_workspace": studio} if studio else {}),
                    **({"image_workspace": image_bundle} if image_bundle else {}),
                    "template_id": config["template_id"],
                    "template_name": template.get("name"),
                    "offer_id": offer["id"],
                    "offer_model": offer["model"],
                    "gpu_model": config["gpu_model"],
                    "gpu_count": count,
                    "parallelism": config["parallelism"],
                    "parallel_size": config["parallel_size"],
                    "precision": config["precision"],
                    "runtime_version": config["runtime_version"],
                    "location": offer["location"],
                    "location_id": offer.get("location_id"),
                    "vram_per_gpu_gb": offer["vram_per_gpu_gb"],
                    "aggregate_vram_gb": round(
                        float(offer["vram_per_gpu_gb"]) * count, 1
                    ),
                    "available_count": available_count,
                    "available": available_now,
                    "availability_status": (
                        "available" if available_now else "temporarily_unavailable"
                    ),
                    "availability_reason": availability_reason,
                    "included_vcpus": configuration["vcpus"],
                    "included_memory_gib": configuration["memory_gib"],
                    "included_storage_gib": configuration[
                        "included_storage_gib"
                    ],
                    "hourly_usd": quote["totals"]["per_hour_usd"],
                    "gpu_hourly_usd": quote["totals"]["per_hour_usd"],
                    "daily_usd": quote["totals"]["per_24h_usd"],
                    "monthly_usd": quote["totals"]["per_30d_usd"],
                    "stopped_hourly_usd": quote["stopped_totals"][
                        "per_hour_usd"
                    ],
                    "stopped_monthly_usd": quote["stopped_totals"][
                        "per_30d_usd"
                    ],
                    "cache_ids": config["cache_ids"],
                    "cache_state": "pre_downloaded",
                    "context_length": config["max_model_len"],
                    "model_max_context": config["context_length"],
                    "limits": config["limits"],
                    "expected_performance": benchmarks,
                    "verified_performance": config["benchmarks"],
                    "configuration_benchmark": config["benchmarks"],
                    "recommended": False,
                    "lowest_cost": False,
                    "higher_performance": False,
                }
            )
        return candidates, unavailable

    def public_models(self, *, studio_only=False) -> dict[str, Any]:
        """Return model-first recommendations backed by live exact qualification."""
        overview = self._catalog_overview()
        offers = self._build_offers(overview)
        return self._public_models(overview, offers, studio_only=studio_only)

    def workspace_models(self, auth, *, studio_only=False):
        """Personalized catalog without changing the public cache, quote or scheduler."""
        user = self._require_user(auth, deploy=True)
        overview = self._catalog_overview()
        return self._public_models(overview, self._build_offers(overview), studio_user=user["id"], studio_only=studio_only)

    def _public_models(
        self, overview: dict[str, Any], offers: list[dict[str, Any]], *, model_id: str | None = None,
        studio_user: str | None = None, studio_only: bool = False,
    ) -> dict[str, Any]:
        offer_by_id = {offer["id"]: offer for offer in offers}
        connection = self._connection()
        try:
            policy_row = self._standard_policy(connection)
            model_rows = connection.execute(
                """
                SELECT m.*, t.name AS template_name, t.active AS template_active
                FROM model_catalog m
                JOIN templates t ON t.id = m.template_id
                WHERE m.active = 1 AND (m.id = ? OR ? = '')
                ORDER BY m.sort_order, m.name
                """,
                (model_id or "", model_id or ""),
            ).fetchall()
            offer_rows = {
                row["public_id"]: row
                for row in connection.execute(
                    "SELECT * FROM offers WHERE active = 1"
                ).fetchall()
            }
            pricing_rows = {
                str(row["model"]): row
                for row in connection.execute(
                    "SELECT * FROM pricing WHERE active = 1"
                ).fetchall()
            }
            rules: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for rule_row in connection.execute(
                "SELECT * FROM template_qualifications WHERE active = 1"
            ).fetchall():
                rule = dict(rule_row)
                rule["evidence"] = json.loads(
                    rule.pop("evidence_json") or "{}"
                )
                rules[str(rule["template_id"])].append(rule)
            templates = {
                row["id"]: dict(row)
                for row in connection.execute(
                    "SELECT * FROM templates"
                ).fetchall()
            }
            for scope in connection.execute(
                "SELECT * FROM model_runtime_qualifications WHERE active = 1"
            ).fetchall():
                rule = self._model_runtime_rule(scope)
                rules[str(rule["template_id"])].append(rule)
            configurations_by_model: dict[str, list[sqlite3.Row]] = defaultdict(list)
            for configuration_row in connection.execute(
                """
                SELECT c.*, r.id AS runtime_qualification_id
                FROM model_configurations c
                LEFT JOIN model_runtime_qualifications r ON r.configuration_id = c.id
                WHERE c.active = 1 AND (c.model_id = ? OR ? = '')
                ORDER BY c.sort_order, c.id
                """,
                (model_id or "", model_id or ""),
            ).fetchall():
                configurations_by_model[str(configuration_row["model_id"])].append(
                    configuration_row
                )
        finally:
            connection.close()
        capacity_index = self._standard_capacity_index(overview, policy_row)
        hosts = {
            str(host.get("host_id")): host
            for host in overview.get("hosts", [])
        }
        models: list[dict[str, Any]] = []
        for row in model_rows:
            model = self._model_catalog_public(row)
            if studio_only and model["template_id"] != "comfyui-video":
                continue
            template = templates.get(model["template_id"])
            candidates: list[dict[str, Any]] = []
            unavailable_reasons: list[str] = []
            model_configurations = configurations_by_model.get(model["id"]) or []
            if model_configurations and model["qualification_state"] != "disabled":
                candidates, unavailable_reasons = self._model_configuration_candidates(
                    model=model,
                    configurations=model_configurations,
                    offers=offers,
                    offer_rows=offer_rows,
                    hosts=hosts,
                    templates=templates,
                    rules=rules,
                    overview=overview,
                    policy_row=policy_row,
                    capacity_index=capacity_index,
                    pricing_rows=pricing_rows,
                    studio_user=studio_user, studio_only=studio_only,
                )
            if studio_only:
                if not candidates:
                    continue
                # One physical choice per tier. An occupied row stays in the catalog.
                groups = {}
                for item in sorted(candidates, key=lambda c: (not c["available"], c["hourly_usd"], c["id"])):
                    groups.setdefault((item["gpu_model"], item["gpu_count"]), item)
                candidates = list(groups.values())
            supported_models = set(model["supported_gpu_models"])
            for offer in (
                offers
                if not model_configurations
                and model["qualification_state"] == "qualified"
                else []
            ):
                if offer["id"] not in offer_rows:
                    continue
                offer_row = offer_rows[offer["id"]]
                compatible_models = [
                    gpu_model
                    for gpu_model in self._offer_model_names(offer_row)
                    if not supported_models or gpu_model in supported_models
                ]
                if not compatible_models:
                    continue
                offer_host_id = str(offer_row["host_id"])
                host = hosts.get(offer_host_id) or next(
                    (
                        item
                        for item in overview.get("hosts", [])
                        if item.get("host_id") == offer_host_id
                    ),
                    None,
                )
                cache_ready = True
                if model["cache_id"]:
                    cache_entry = self._host_cache_entries(host).get(
                        str(model["cache_id"])
                    )
                    if not cache_entry or cache_entry.get("state") != "ready":
                        cache_ready = False
                        unavailable_reasons.append(
                            f"{offer['location']} has not verified this model in its local cache"
                        )
                fixed = bool(dict(policy_row).get("included_resources_effective_at"))
                minimum = max(1, model["min_gpu_count"])
                maximum = min(
                    model["max_gpu_count"],
                    int(offer.get("hardware_qualified_count") or 0)
                    if fixed else int(offer.get("max_gpu_count") or 1),
                    self._template_max_gpu_count(template),
                )
                for exact_model in compatible_models:
                    pricing_row = pricing_rows.get(exact_model)
                    if pricing_row is None:
                        unavailable_reasons.append(
                            f"Pricing is unavailable for {exact_model}"
                        )
                        continue
                    exact_gpu = next(
                        (
                            gpu
                            for gpu in overview.get("gpus", [])
                            if str(gpu.get("host_id") or "")
                            == offer_host_id
                            and str(gpu.get("model") or "") == exact_model
                        ),
                        None,
                    )
                    exact_vram_mb = int(
                        (exact_gpu or {}).get("vram_mb")
                        or offer["vram_per_gpu_mb"]
                        or 0
                    )
                    if nominal_vram_gib(exact_vram_mb) < model["required_vram_gb"]:
                        unavailable_reasons.append(
                            "This model requires at least "
                            f"{model['required_vram_gb']} GB of GPU memory per device."
                        )
                        continue
                    available_count = self._offer_model_available_count(
                        overview,
                        offer_host_id,
                        exact_model,
                        capacity_index,
                    )
                    for count in range(minimum, maximum + 1):
                        included_storage = count * int(
                            policy_row["included_storage_gib_per_gpu"]
                        )
                        if fixed:
                            included_storage = count * int(
                                (capacity_index.get(offer_host_id) or {}).get("included_workspace_gib_per_gpu") or 0
                            )
                        quote = quote_snapshot(
                            snapshot_from_pricing_row(
                                pricing_row,
                                self._pricing_policy_for_host(
                                    policy_row, capacity_index.get(offer_host_id, {}),
                                    offer_host_id, exact_model, exact_vram_mb,
                                ),
                                now=self._now(),
                                nominal_vram_mb=exact_vram_mb,
                            ),
                            gpu_count=count,
                            storage_gb=included_storage,
                        )
                        configuration = quote["configuration"]
                        structural_decision = self._evaluate_template_decision(
                            connection=None,
                            overview=overview,
                            offer=offer_row,
                            template=template or {},
                            rules=[rule for rule in rules.get(model["template_id"], []) if not rule.get("runtime_image")],
                            gpu_count=count,
                            policy_row=policy_row,
                            capacity_index=capacity_index,
                            required_gpu_model=exact_model,
                            check_availability=False,
                        )
                        if not structural_decision.qualified:
                            unavailable_reasons.append(structural_decision.reason)
                            continue
                        decision = self._evaluate_template_decision(
                            connection=None,
                            overview=overview,
                            offer=offer_row,
                            template=template or {},
                            rules=[rule for rule in rules.get(model["template_id"], []) if not rule.get("runtime_image")],
                            gpu_count=count,
                            policy_row=policy_row,
                            capacity_index=capacity_index,
                            vcpus=int(configuration["vcpus"]),
                            memory_mb=int(configuration["memory_mb"]),
                            storage_bytes=included_storage * 1024**3,
                            required_gpu_model=exact_model,
                        )
                        if not decision.qualified:
                            available_now = False
                        else:
                            available_now = bool(
                                cache_ready and available_count >= count
                            )
                        candidates.append(
                            {
                                "id": f"{offer['id']}:{count}:{exact_model}",
                                "offer_id": offer["id"],
                                "offer_model": offer["model"],
                                "gpu_model": exact_model,
                                "gpu_count": count,
                                "location": offer["location"],
                                "location_id": offer.get("location_id"),
                                "vram_per_gpu_gb": round(
                                    exact_vram_mb / 1024, 1
                                ),
                                "aggregate_vram_gb": round(
                                    exact_vram_mb * count / 1024, 1
                                ),
                                "available_count": available_count,
                                "available": available_now,
                                "availability_status": (
                                    "available"
                                    if available_now
                                    else "temporarily_unavailable"
                                ),
                                "availability_reason": (
                                    ""
                                    if available_now
                                    else (
                                        "Compatible, but the verified shared model cache is temporarily unavailable."
                                        if not cache_ready
                                        else "Temporarily out of capacity." if available_count < count
                                        else decision.reason
                                    )
                                ),
                                "included_vcpus": configuration["vcpus"],
                                "included_memory_gib": configuration[
                                    "memory_gib"
                                ],
                                "included_storage_gib": configuration[
                                    "included_storage_gib"
                                ],
                                "hourly_usd": quote["totals"][
                                    "per_hour_usd"
                                ],
                                "gpu_hourly_usd": quote["totals"][
                                    "per_hour_usd"
                                ],
                                "daily_usd": quote["totals"][
                                    "per_24h_usd"
                                ],
                                "monthly_usd": quote["totals"][
                                    "per_30d_usd"
                                ],
                                "stopped_hourly_usd": quote[
                                    "stopped_totals"
                                ]["per_hour_usd"],
                                "stopped_monthly_usd": quote[
                                    "stopped_totals"
                                ]["per_30d_usd"],
                                "cache_state": (
                                    "pre_downloaded"
                                    if model["cache_id"]
                                    else "customer_download"
                                ),
                                "expected_performance": model[
                                    "benchmarks"
                                ],
                                "verified_performance": {},
                                "recommended": False,
                                "lowest_cost": False,
                                "higher_performance": False,
                            }
                        )
            runtime_available = bool(template and template.get("active"))
            if model_configurations:
                runtime_available = any(
                    bool(
                        (templates.get(str(configuration["template_id"])) or {}).get(
                            "active"
                        )
                    )
                    for configuration in model_configurations
                    if configuration["qualification_state"] == "qualified"
                )
            qualified = bool(
                (
                    model["qualification_state"] == "qualified"
                    or bool(model_configurations)
                    and any(
                        configuration["qualification_state"] == "qualified"
                        for configuration in model_configurations
                    )
                )
                and runtime_available
                and candidates
            )
            rank_configurations(candidates)
            if studio_only:
                for item in candidates:
                    if not item["creative_workspace"].get("editor"):
                        item.update(available=False, availability_status="temporarily_unavailable",
                                    availability_reason="Video Studio access required." if studio_user
                                    else "Sign in to check access.")
            disabled_reason = ""
            available_candidates = [
                item for item in candidates if item.get("available") is True
            ]
            if model["qualification_state"] == "disabled":
                disabled_reason = "This model is unavailable for deployment."
            elif not runtime_available:
                disabled_reason = "The application runtime for this model is unavailable."
            elif not candidates:
                disabled_reason = (
                    unavailable_reasons[0]
                    if unavailable_reasons
                    else (
                        model.get("qualification_note")
                        or "This model has not yet passed exact GPU and runtime qualification."
                    )
                )
            elif not available_candidates:
                disabled_reason = "Compatible — temporarily out of capacity."
                cache_missing = any(
                    "cache" in str(item.get("availability_reason") or "").lower()
                    for item in candidates
                )
                if cache_missing:
                    disabled_reason = (
                        "Compatible, but the verified shared model cache is "
                        "temporarily unavailable."
                    )
            model.update(
                {
                    "template_name": row["template_name"],
                    "available": bool(qualified and available_candidates),
                    "compatible": qualified,
                    "deployable": bool(qualified and available_candidates),
                    "compatibility_status": (
                        "available"
                        if qualified and available_candidates
                        else "temporarily_unavailable"
                        if qualified
                        else "not_qualified"
                    ),
                    "qualification_state": (
                        "qualified"
                        if qualified
                        else str(model.get("qualification_state") or "pending")
                    ),
                    "disabled_reason": disabled_reason,
                    "cache_availability": (
                        "pre_downloaded"
                        if model["cache_id"] and available_candidates
                        else "requires_download"
                        if not model["cache_id"] and qualified and available_candidates
                        else "not_available"
                    ),
                    "configurations": candidates,
                    "available_configuration_count": len(available_candidates),
                    "compatible_configuration_count": len(candidates),
                    "starting_hourly_usd": (
                        min(item["hourly_usd"] for item in (available_candidates or candidates))
                        if candidates
                        else None
                    ),
                    "has_pre_downloaded_base": bool(model["cache_id"]),
                }
            )
            models.append(model)
        return {
            "models": models,
            "count": len(models),
            "deployable_count": sum(item["deployable"] for item in models),
            "generated_at": overview.get("generated_at"),
            "owned_infrastructure": True,
        }

    def public_model_compatibility(self, model_id: str) -> dict[str, Any]:
        """Return the explicit GPU-family/count matrix for one model."""
        overview = self._catalog_overview()
        offers = self._build_offers(overview)
        catalog = self._public_models(overview, offers, model_id=model_id)
        model = next(
            (item for item in catalog["models"] if item["id"] == model_id),
            None,
        )
        if model is None:
            raise ServiceError(404, "MODEL_NOT_FOUND", "This model is not in the catalog")
        connection = self._connection()
        try:
            offer_rows = {
                str(row["public_id"]): dict(row)
                for row in connection.execute(
                    "SELECT * FROM offers WHERE active = 1"
                ).fetchall()
            }
            template_rows = connection.execute(
                "SELECT * FROM templates"
            ).fetchall()
        finally:
            connection.close()
        model_template_ids = {model["template_id"], *(item.get("template_id") for item in model["configurations"])}
        template_max = max(
            (self._template_max_gpu_count(row) for row in template_rows if row["id"] in model_template_ids),
            default=1,
        )
        configurations_by_key: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
        for configuration in model["configurations"]:
            configurations_by_key[
                (
                    str(configuration["offer_id"]),
                    str(configuration["gpu_model"]),
                    int(configuration["gpu_count"]),
                )
            ].append(configuration)
        model_qualified = model["qualification_state"] == "qualified"
        available_configs = [
            item for item in model["configurations"] if item.get("available") is True
        ]

        def alternative(exclude: tuple[str, str, int]) -> str:
            if not available_configs:
                return ""
            candidate = next(
                (
                    item
                    for item in available_configs
                    if (
                        str(item["offer_id"]),
                        str(item["gpu_model"]),
                        int(item["gpu_count"]),
                    )
                    != exclude
                ),
                available_configs[0],
            )
            return (
                f"Available with {candidate['gpu_count']} × "
                f"{str(candidate['gpu_model']).replace('NVIDIA GeForce ', '')}."
            )

        combinations: list[dict[str, Any]] = []
        for offer in offers:
            offer_row = offer_rows.get(str(offer["id"]))
            if offer_row is None:
                continue
            host_id = str(offer_row["host_id"])
            for gpu_model in self._offer_model_names(offer_row):
                model_gpus = [
                    gpu
                    for gpu in overview.get("gpus", [])
                    if str(gpu.get("host_id") or "") == host_id
                    and str(gpu.get("model") or "") == gpu_model
                    and bool(gpu.get("commercial_qualified"))
                ]
                if not model_gpus:
                    continue
                vram_gb = round(
                    max(int(gpu.get("vram_mb") or 0) for gpu in model_gpus)
                    / 1024,
                    1,
                )
                for count in range(1, len(model_gpus) + 1):
                    key = (str(offer["id"]), gpu_model, count)
                    configured = configurations_by_key.get(key, [])
                    if configured:
                        available_now = any(
                            item.get("available") is True for item in configured
                        )
                        combinations.append(
                            {
                                "offer_id": offer["id"],
                                "gpu_model": gpu_model,
                                "gpu_count": count,
                                "vram_per_gpu_gb": vram_gb,
                                "aggregate_vram_gb": round(vram_gb * count, 1),
                                "location": offer["location"],
                                "compatibility_status": (
                                    "available"
                                    if available_now
                                    else "temporarily_unavailable"
                                ),
                                "reason": (
                                    ""
                                    if available_now
                                    else next(
                                        (
                                            str(item.get("availability_reason") or "")
                                            for item in configured
                                            if item.get("availability_reason")
                                        ),
                                        "Compatible — temporarily out of capacity.",
                                    )
                                ),
                                "configuration_ids": [
                                    str(item.get("configuration_id") or "")
                                    for item in configured
                                ],
                                "recommendation": "",
                            }
                        )
                        continue
                    if model["qualification_state"] == "disabled":
                        status = "incompatible"
                        reason = "This model distribution is disabled."
                    elif count == 1 and vram_gb < float(model["required_vram_gb"]):
                        status = "incompatible"
                        reason = (
                            f"The current precision requires at least {model['required_vram_gb']} "
                            "GiB of GPU memory for a single-GPU deployment."
                        )
                    elif count > template_max:
                        status = "not_qualified"
                        reason = "The current serving runtime needs a qualified distribution profile for this GPU count."
                    elif not model_qualified:
                        status = "not_qualified"
                        reason = (
                            "This model has not yet passed measured GPU and "
                            "runtime qualification."
                        )
                    else:
                        status = "not_qualified"
                        reason = (
                            "This exact model, GPU family and GPU count has not "
                            "passed workload qualification."
                        )
                    combinations.append(
                        {
                            "offer_id": offer["id"],
                            "gpu_model": gpu_model,
                            "gpu_count": count,
                            "vram_per_gpu_gb": vram_gb,
                            "aggregate_vram_gb": round(vram_gb * count, 1),
                            "location": offer["location"],
                            "compatibility_status": status,
                            "reason": reason,
                            "configuration_ids": [],
                            "recommendation": alternative(key),
                        }
                    )
        combinations.sort(
            key=lambda item: (
                item["gpu_model"],
                item["location"],
                item["gpu_count"],
            )
        )
        return {
            "model_id": model_id,
            "model_name": model["name"],
            "required_vram_gb_per_device": model["required_vram_gb"],
            "aggregate_vram_is_not_unified": True,
            "combinations": combinations,
            "generated_at": catalog.get("generated_at"),
        }

    def _offer_record(
        self, connection: sqlite3.Connection, public_id: str
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM offers WHERE public_id = ? AND active = 1",
            (public_id,),
        ).fetchone()
        if row is None:
            raise ServiceError(404, "OFFER_NOT_FOUND", "This GPU offer is unavailable")
        return row

    @staticmethod
    def _template_rules(
        connection: sqlite3.Connection, template_id: str,
    ) -> list[dict[str, Any]]:
        rules = []
        for row in connection.execute(
            """
            SELECT * FROM template_qualifications
            WHERE template_id = ? AND active = 1
            ORDER BY id
            """,
            (template_id,),
        ).fetchall():
            rule = dict(row)
            rule["evidence"] = json.loads(
                rule.pop("evidence_json") or "{}"
            )
            rule["validated_at"] = utc_iso(
                rule.get("validated_at")
            )
            rules.append(rule)
        return rules

    @staticmethod
    def _model_runtime_rule(scope: sqlite3.Row) -> dict[str, Any]:
        rule = dict(scope)
        rule.update(
            min_gpu_count=scope["gpu_count"],
            max_gpu_count=scope["gpu_count"],
            qualification_state="production-qualified",
            signature_required=True,
            sbom_required=True,
            evidence=json.loads(rule.pop("evidence_json")),
            cache_revisions=json.loads(rule.pop("cache_revisions_json")),
            validated_at=utc_iso(scope["validated_at"]),
        )
        return rule

    @staticmethod
    def _model_runtime_selection(
        template: sqlite3.Row | dict[str, Any],
        rules: list[dict[str, Any]],
        configuration: sqlite3.Row | dict[str, Any] | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Resolve a signed runtime bound only to the exact model configuration."""
        selected = dict(template)
        config = dict(configuration) if configuration is not None else {}
        # A model may require more than the underlying signed environment.
        # Never lower the measured runtime floor or mutate a shared catalog rule.
        if config:
            rules = [dict(r, min_vcpus=max(int(r["min_vcpus"]), int(config.get("minimum_vcpus") or 0)),
                          min_memory_mb=max(int(r["min_memory_mb"]), int(config.get("minimum_memory_mb") or 0)))
                     for r in rules]
        qualification_id = config.get("runtime_qualification_id")
        if not qualification_id:
            return selected, [rule for rule in rules if not rule.get("runtime_image")]
        rule = next((item for item in rules if item["id"] == qualification_id), None)
        if (
            rule is None
            or not selected.get("commercial_supply_chain_qualified")
            or not rule.get("active")
            or not rule.get("runtime_image")
            or rule["configuration_id"] != config["id"]
            or rule["template_id"] != selected["id"]
            or rule["host_id"] != config["host_id"]
            or rule["gpu_model"] != config["gpu_model"]
            or rule["min_gpu_count"] != config["gpu_count"]
            or rule["max_gpu_count"] != config["gpu_count"]
        ):
            return selected, []
        revisions = rule.get("cache_revisions")
        if (
            not isinstance(revisions, dict)
            or not revisions
            or set(revisions) != set(json.loads(config["cache_ids_json"]))
            or any(not re.fullmatch(r"[a-f0-9]{40}|sha256:[a-f0-9]{64}", str(value)) for value in revisions.values())
        ):
            return selected, []
        selected.update(
            image=rule["runtime_image"],
            registry_digest=rule["registry_digest"],
            image_digest=rule["image_digest"],
            template_version=rule["template_version"],
            cuda_version=rule["cuda_version"],
            min_gpu_count=rule["min_gpu_count"],
            max_gpu_count_dynamic=rule["max_gpu_count"],
        )
        return selected, [rule]

    def _load_model_runtime(
        self,
        connection: sqlite3.Connection,
        template: sqlite3.Row,
        configuration: sqlite3.Row | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        runtime_id = configuration["runtime_qualification_id"] if configuration is not None else None
        if not runtime_id:
            return self._model_runtime_selection(template, self._template_rules(connection, template["id"]), configuration)
        scope = connection.execute(
            "SELECT * FROM model_runtime_qualifications WHERE configuration_id = ? AND id = ?",
            (configuration["id"], runtime_id),
        ).fetchone()
        rules = [self._model_runtime_rule(scope)] if scope is not None else []
        return self._model_runtime_selection(template, rules, configuration)

    @staticmethod
    def _template_max_gpu_count(
        template: sqlite3.Row | dict[str, Any] | None,
    ) -> int:
        if template is None:
            return 1
        values = dict(template)
        dynamic = int(values.get("max_gpu_count_dynamic") or 0)
        return dynamic if dynamic > 0 else int(values.get("max_gpu_count") or 1)

    @classmethod
    def _template_count_allowed(
        cls,
        template: sqlite3.Row | dict[str, Any],
        gpu_count: int,
    ) -> bool:
        values = dict(template)
        return (
            int(values.get("min_gpu_count") or 1)
            <= gpu_count
            <= cls._template_max_gpu_count(values)
        )

    @staticmethod
    def _is_mixed_offer(offer: sqlite3.Row | dict[str, Any]) -> bool:
        values = dict(offer)
        return values.get("pricing_mode") == "mixed_rates"

    @classmethod
    def _offer_model_names(
        cls, offer: sqlite3.Row | dict[str, Any]
    ) -> list[str]:
        """Return the concrete physical GPU models represented by an offer."""
        values = dict(offer)
        if cls._is_mixed_offer(values):
            return [
                str(model)
                for model in json.loads(values.get("gpu_models_json") or "[]")
                if model
            ]
        model = str(values.get("model") or "")
        return [model] if model else []

    @classmethod
    def _offer_supports_gpu_model(
        cls, offer: sqlite3.Row | dict[str, Any], gpu_model: str
    ) -> bool:
        return str(gpu_model) in cls._offer_model_names(offer)

    def _offer_model_configuration(
        self,
        connection: sqlite3.Connection,
        configuration_id: str,
        *,
        offer: sqlite3.Row | dict[str, Any],
        template_id: str,
        gpu_count: int,
    ) -> sqlite3.Row | None:
        """Validate an optional exact model configuration for a quote/deploy."""
        if not configuration_id:
            return None
        row = connection.execute(
            """
            SELECT c.*, r.id AS runtime_qualification_id, m.active AS model_active,
                   m.qualification_state AS model_qualification_state
            FROM model_configurations c
            JOIN model_catalog m ON m.id = c.model_id
            LEFT JOIN model_runtime_qualifications r ON r.configuration_id = c.id
            WHERE c.id = ?
            """,
            (configuration_id,),
        ).fetchone()
        values = dict(row) if row is not None else {}
        if (
            row is None
            or not bool(values.get("active"))
            or not bool(values.get("model_active"))
            or values.get("qualification_state") != "qualified"
            or values.get("model_qualification_state") not in {"qualified", "pending"}
            or str(values.get("template_id")) != str(template_id)
            or str(values.get("host_id")) != str(offer["host_id"])
            or int(values.get("gpu_count") or 0) != int(gpu_count)
            or not self._offer_supports_gpu_model(
                offer, str(values.get("gpu_model") or "")
            )
        ):
            raise ServiceError(
                409,
                "MODEL_CONFIGURATION_UNAVAILABLE",
                (
                    "This exact model, runtime, host, GPU model and GPU "
                    "count combination is not qualified"
                ),
            )
        return row

    @staticmethod
    def _offer_model_available_count(
        overview: dict[str, Any],
        host_id: str,
        gpu_model: str,
        capacity_index: dict[str, dict[str, Any]],
    ) -> int:
        available = set(
            (capacity_index.get(host_id) or {}).get(
                "available_rentable_gpu_uuids"
            )
            or []
        )
        return sum(
            1
            for gpu in overview.get("gpus", [])
            if str(gpu.get("host_id") or "") == str(host_id)
            and str(gpu.get("model") or "") == str(gpu_model)
            and str(gpu.get("uuid") or "") in available
            and CommercialService._offer_gpu_available(gpu)
        )

    @classmethod
    def _offer_allocation_available_count(
        cls,
        overview: dict[str, Any],
        host_id: str,
        selected_gpu_uuids: list[str] | tuple[str, ...],
        capacity_index: dict[str, dict[str, Any]],
    ) -> int:
        selected = list(selected_gpu_uuids)
        if not selected:
            return 0
        gpus_by_uuid = {
            str(gpu.get("uuid") or ""): gpu
            for gpu in overview.get("gpus", [])
            if str(gpu.get("host_id") or "") == str(host_id)
        }
        required: dict[str, int] = defaultdict(int)
        for gpu_uuid in selected:
            gpu = gpus_by_uuid.get(str(gpu_uuid))
            if gpu is None:
                return 0
            required[str(gpu.get("model") or "")] += 1
        return min(
            cls._offer_model_available_count(
                overview,
                host_id,
                gpu_model,
                capacity_index,
            )
            // count
            for gpu_model, count in required.items()
        )

    def _offer_candidate_gpu_uuids(
        self,
        overview: dict[str, Any],
        offer: sqlite3.Row | dict[str, Any],
        policy_row: sqlite3.Row,
        gpu_count: int,
        preferred: list[str] | None = None,
    ) -> list[str]:
        """Return the concrete GPUs used to size one offer quotation."""
        values = dict(offer)
        host_id = str(values.get("host_id") or "")
        capacity = self._standard_capacity_index(
            overview, policy_row
        ).get(host_id, {})
        available = set(capacity.get("available_rentable_gpu_uuids") or [])
        allowed_models = set(self._offer_model_names(values))
        candidates = [
            gpu
            for gpu in overview.get("gpus", [])
            if str(gpu.get("host_id") or "") == host_id
            and str(gpu.get("uuid") or "") in available
            and str(gpu.get("model") or "") in allowed_models
            and self._offer_gpu_available(gpu)
        ]
        candidates_by_uuid = {
            str(gpu["uuid"]): gpu for gpu in candidates
        }
        if preferred:
            selected = list(
                dict.fromkeys(str(gpu_uuid) for gpu_uuid in preferred)
            )[:gpu_count]
            if (
                len(selected) != gpu_count
                or any(
                    gpu_uuid not in candidates_by_uuid
                    for gpu_uuid in selected
                )
            ):
                raise ServiceError(
                    409,
                    "OFFER_CHANGED",
                    "The selected GPU set changed. Refresh the offer and try again.",
                )
            return selected
        candidates.sort(
            key=lambda gpu: (
                nominal_vram_gib(int(gpu.get("vram_mb") or 0)),
                str(gpu.get("model") or ""),
                str(gpu.get("uuid") or ""),
            )
        )
        return [str(gpu["uuid"]) for gpu in candidates[:gpu_count]]

    @staticmethod
    def _pricing_policy_for_host(
        policy: Any, capacity: dict[str, Any], host_id: str, model: str, vram_mb: int
    ) -> Any:
        if dict(policy).get("adaptive_cpu_effective_at"):
            included = int(capacity.get("included_vcpus_per_gpu") or 0)
            if included:
                policy = dict(policy) | {"vcpus_per_gpu": included, "min_vcpus_per_gpu": included}
                if capacity.get("cpu_policy_version") == 2:
                    policy.update(min_vcpus_per_gpu=CPU_FLOOR, cpu_policy_version=2)
        if dict(policy).get(SYSTEM_RAM_POLICY_KEY):
            policy = dict(policy) | {
                "fixed_ram_gib_per_gpu": included_system_ram_gib(host_id, model, vram_mb, True)
            }
        return policy

    def _offer_pricing_snapshot(
        self,
        connection: sqlite3.Connection,
        overview: dict[str, Any],
        offer: sqlite3.Row,
        policy_row: sqlite3.Row,
        gpu_count: int,
        *,
        preferred: list[str] | None = None,
        required_gpu_model: str | None = None,
    ) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
        capacity = self._standard_capacity_index(overview, policy_row).get(str(offer["host_id"]), {})
        policy_row = self._pricing_policy_for_host(
            policy_row, capacity, offer["host_id"], offer["model"], int(offer["nominal_vram_mb"])
        )
        if not self._is_mixed_offer(offer):
            if (
                required_gpu_model
                and str(required_gpu_model) != str(offer["model"])
            ):
                raise ServiceError(
                    409,
                    "OFFER_CHANGED",
                    "The selected GPU model is not part of this offer.",
                )
            row = connection.execute(
                "SELECT * FROM pricing WHERE model = ? AND active = 1",
                (offer["model"],),
            ).fetchone()
            if row is None:
                raise ServiceError(
                    503,
                    "PRICING_UNAVAILABLE",
                    "Pricing is not configured for this GPU",
                )
            return (
                snapshot_from_pricing_row(
                    row,
                    policy_row,
                    now=self._now(),
                    nominal_vram_mb=int(offer["nominal_vram_mb"]),
                ),
                [],
                [],
            )
        allowed_models = set(self._offer_model_names(offer))
        if required_gpu_model and required_gpu_model not in allowed_models:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "The selected GPU model is not part of this offer.",
            )
        available = set(capacity.get("available_rentable_gpu_uuids") or [])
        rate_rows = {
            str(row["model"]): row
            for row in connection.execute(
                "SELECT * FROM pricing WHERE active = 1"
            ).fetchall()
        }
        candidates = []
        for gpu in overview.get("gpus", []):
            model = str(gpu.get("model") or "")
            if (
                gpu.get("host_id") == offer["host_id"]
                and model in allowed_models
                and (
                    not required_gpu_model
                    or model == str(required_gpu_model)
                )
                and str(gpu.get("uuid")) in available
                and self._offer_gpu_available(gpu)
                and model in rate_rows
            ):
                candidates.append(
                    (
                        float(rate_rows[model]["gpu_hour_usd"]),
                        model,
                        str(gpu["uuid"]),
                        gpu,
                    )
                )
        if len(candidates) < gpu_count:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "The selected GPU offer no longer has enough eligible GPUs.",
            )
        if preferred is not None:
            candidates_by_uuid = {
                str(item[2]): item for item in candidates
            }
            selected_uuids = list(
                dict.fromkeys(str(gpu_uuid) for gpu_uuid in preferred)
            )[:gpu_count]
            if (
                len(selected_uuids) != gpu_count
                or any(
                    gpu_uuid not in candidates_by_uuid
                    for gpu_uuid in selected_uuids
                )
            ):
                raise ServiceError(
                    409,
                    "OFFER_CHANGED",
                    "The selected GPU set changed. Refresh the offer and try again.",
                )
            selected = [
                candidates_by_uuid[gpu_uuid]
                for gpu_uuid in selected_uuids
            ]
        else:
            candidates.sort(key=lambda item: (item[0], item[1], item[2]))
            selected = candidates[:gpu_count]
        components = []
        total_rate = 0.0
        nominal_total_mb = 0
        versions = []
        for rate, model, gpu_uuid, gpu in selected:
            row = rate_rows[model]
            total_rate += float(row["gpu_hour_usd"])
            nominal_total_mb += int(gpu.get("vram_mb") or 0)
            versions.append(int(row["pricing_version"]))
            components.append(
                {
                    "gpu_uuid": gpu_uuid,
                    "model": model,
                    "gpu_hour_usd": float(row["gpu_hour_usd"]),
                    "pricing_version": int(row["pricing_version"]),
                }
            )
        selected_uuids = [item[2] for item in selected]
        average_rate = round(total_rate / gpu_count, 8)
        nominal_average_mb = int(nominal_total_mb / gpu_count)
        offer_model = str(offer["model"])
        synthetic_row = {
            "model": offer_model,
            "gpu_hour_usd": average_rate,
            "pricing_version": max(versions or [1]),
        }
        snapshot = snapshot_from_pricing_row(
            synthetic_row,
            policy_row,
            now=self._now(),
            nominal_vram_mb=nominal_average_mb,
        )
        if dict(policy_row).get("included_resources_effective_at"):
            snapshot["fixed_memory_mb"] = 1024 * sum(
                included_system_ram_gib(
                    offer["host_id"], item[3]["model"], int(item[3]["vram_mb"]),
                    bool(dict(policy_row).get(SYSTEM_RAM_POLICY_KEY)),
                )
                for item in selected
            )
        snapshot["model"] = offer_model
        snapshot["mixed_components"] = components
        snapshot["mixed_rate_total_gpu_hour_usd"] = round(total_rate, 8)
        return snapshot, selected_uuids, components

    @staticmethod
    def _studio_display_gpu(gpu):
        # A thermal hold affects scheduling, not the published hardware profile.
        return bool(gpu.get("commercial_qualified") or (
            not gpu.get("operator_quarantine") and (gpu.get("thermal") or {}).get("blocked") is True
        ))

    def _evaluate_template_decision(
        self,
        *,
        connection: sqlite3.Connection | None,
        overview: dict[str, Any],
        offer: sqlite3.Row | dict[str, Any],
        template: sqlite3.Row | dict[str, Any],
        rules: list[dict[str, Any]] | None,
        gpu_count: int,
        policy_row: sqlite3.Row,
        capacity_index: dict[str, dict[str, Any]] | None = None,
        vcpus: int | None = None,
        memory_mb: int | None = None,
        storage_bytes: int | None = None,
        preferred_gpu_uuids: list[str] | None = None,
        required_gpu_model: str | None = None,
        check_availability: bool = True,
        studio_display: bool = False,
    ) -> TemplateQualificationDecision:
        host_id = str(offer["host_id"])
        mixed_offer = self._is_mixed_offer(offer)
        offer_models = self._offer_model_names(offer)
        model = "__MIXED__" if mixed_offer else str(offer["model"])
        if rules is None:
            if connection is None:
                raise ValueError("template rules require a database connection")
            rules = self._template_rules(connection, str(template["id"]))
        if capacity_index is None:
            capacity_index = self._standard_capacity_index(
                overview, policy_row
            )
        capacity = capacity_index.get(host_id) or {}
        available_rentable = set(
            capacity.get("available_rentable_gpu_uuids") or []
        )
        mixed_models = set(offer_models) if mixed_offer else set()
        eligible_gpus = [
            gpu
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == host_id
            and (
                (
                    mixed_offer
                    and gpu.get("model") in mixed_models
                )
                or (not mixed_offer and gpu.get("model") == model)
            )
            and (
                str(gpu.get("uuid")) in available_rentable
                if check_availability
                else self._studio_display_gpu(gpu) if studio_display
                else bool(gpu.get("commercial_qualified"))
            )
        ]
        if required_gpu_model:
            eligible_gpus = [
                gpu
                for gpu in eligible_gpus
                if str(gpu.get("model") or "") == str(required_gpu_model)
            ]
        positions = {
            str(gpu_uuid): index
            for index, gpu_uuid in enumerate(preferred_gpu_uuids or [])
        }
        eligible_gpus.sort(
            key=lambda gpu: (
                positions.get(str(gpu.get("uuid")), 10_000),
                str(gpu.get("model") or ""),
                str(gpu.get("uuid") or ""),
            )
        )
        host = next(
            (
                item
                for item in overview.get("hosts", [])
                if item.get("host_id") == host_id
            ),
            None,
        )
        template_payload = dict(template)
        template_payload["active"] = bool(template_payload.get("active"))

        if check_availability and len(eligible_gpus) < gpu_count and capacity.get("restrictions"):
            return TemplateQualificationDecision(False, "RESOURCE_UNAVAILABLE", " ".join(capacity["restrictions"]))

        def evaluate_scope(
            scope_model: str,
            scope_gpus: list[dict[str, Any]],
        ) -> TemplateQualificationDecision:
            decision = evaluate_template_qualification(
                template=template_payload,
                rules=rules or [],
                host=host,
                eligible_gpus=scope_gpus,
                gpu_model=scope_model,
                gpu_count=gpu_count,
                capacity=capacity if check_availability else None,
                vcpus=vcpus,
                memory_mb=memory_mb,
                storage_bytes=storage_bytes,
                require_online=check_availability,
            )

            if (
                decision.qualified and check_availability
                and dict(policy_row).get("included_resources_effective_at")
            ):
                try:
                    limits = self._host_fair_share_limits(
                        overview, host_id, gpu_count, policy_row,
                        selected_gpu_uuids=list(decision.selected_gpu_uuids),
                        capacity=capacity, required_vcpus=decision.details["min_vcpus"],
                    )
                except ServiceError as error:
                    return TemplateQualificationDecision(False, error.code, str(error))
                rule = next(rule for rule in rules if rule["id"] == decision.qualification_id)
                checks = (
                    ("vCPUs", int(rule["min_vcpus"]), limits["recommended_vcpus_total"]),
                    ("MiB RAM", int(rule["min_memory_mb"]), limits["recommended_memory_mb_total"]),
                    ("GiB SSD", math.ceil(int(rule["min_storage_bytes"])/GIB), limits["included_storage_gb"]),
                )
                for unit, need, have in checks:
                    if need > have:
                        return TemplateQualificationDecision(
                            False, "RESOURCE_UNAVAILABLE", f"This environment requires {need} {unit}. "
                            f"The host can provide {have} {unit} for this configuration.",
                        )
            return decision

        if not mixed_offer:
            return evaluate_scope(model, eligible_gpus)

        if required_gpu_model:
            required = str(required_gpu_model)
            if required not in mixed_models:
                return TemplateQualificationDecision(
                    False,
                    "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
                    (
                        "This template has not been qualified for the "
                        "selected concrete GPU model."
                    ),
                )
            return evaluate_scope(
                required,
                [
                    gpu
                    for gpu in eligible_gpus
                    if str(gpu.get("model") or "") == required
                ],
            )

        # Only rules that explicitly recorded a mixed scope may combine
        # different physical GPU models. General runtimes remain confined to
        # one concrete model even when the customer chose a series offer.
        mixed_decision = evaluate_scope("__MIXED__", eligible_gpus)
        if mixed_decision.qualified:
            return mixed_decision

        ordered_models: list[str] = []
        for gpu in eligible_gpus:
            gpu_model = str(gpu.get("model") or "")
            if gpu_model and gpu_model not in ordered_models:
                ordered_models.append(gpu_model)
        for offer_model in offer_models:
            if offer_model not in ordered_models:
                ordered_models.append(offer_model)

        concrete_decisions: list[TemplateQualificationDecision] = []
        for concrete_model in ordered_models:
            concrete_gpus = [
                gpu
                for gpu in eligible_gpus
                if str(gpu.get("model") or "") == concrete_model
            ]
            decision = evaluate_scope(concrete_model, concrete_gpus)
            if decision.qualified:
                return decision
            concrete_decisions.append(decision)

        candidates = [mixed_decision, *concrete_decisions]
        for decision in candidates:
            if decision.code != "TEMPLATE_NOT_QUALIFIED_ON_OFFER":
                return decision
        return concrete_decisions[0] if concrete_decisions else mixed_decision

    @staticmethod
    def _raise_unqualified_template(
        decision: TemplateQualificationDecision,
    ) -> None:
        status = 400 if decision.code == "INVALID_GPU_COUNT" else 409
        raise ServiceError(
            status,
            decision.code,
            decision.reason,
            details={
                "qualification_checks": list(decision.checks),
                "retryable": decision.code in {
                    "OFFER_CHANGED",
                    "RESOURCE_UNAVAILABLE",
                    "HOST_OFFLINE",
                },
            },
        )

    @staticmethod
    def _sha256_host_usage(
        overview: dict[str, Any], host_id: str
    ) -> tuple[int, int, int]:
        used_cpu = 0
        used_memory = 0
        used_storage = 0
        for instance in overview.get("instances", []):
            if instance.get("host_id") != host_id:
                continue
            if instance.get("status") not in ACTIVE_INSTANCE_STATUSES:
                continue
            used_cpu += int(instance.get("vcpus") or 0)
            used_memory += int(instance.get("memory_mb") or 0)
            used_storage += int(
                instance.get("storage_bytes")
                or int(instance.get("disk_gb") or 0) * 1024**3
            )
        return used_cpu, used_memory, used_storage

    def _offer_eligible_gpu_uuids(
        self, overview: dict[str, Any], host_id: str, model: str
    ) -> list[str]:
        return sorted(
            str(gpu["uuid"])
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == host_id
            and gpu.get("model") == model
            and self._offer_gpu_available(gpu)
        )

    def _host_fair_share_limits(
        self,
        overview: dict[str, Any],
        host_id: str,
        gpu_count: int,
        policy_row: sqlite3.Row,
        *,
        selected_gpu_uuids: list[str] | None = None,
        capacity: dict[str, Any] | None = None,
        required_vcpus: int = 0,
    ) -> dict[str, int]:
        host = next(
            (
                row
                for row in overview.get("hosts", [])
                if row.get("host_id") == host_id
            ),
            None,
        )
        if host is None or host.get("status") != "ONLINE":
            raise ServiceError(
                409, "OFFER_CHANGED", "This offer is no longer online"
            )
        if capacity is None:
            capacity = self._standard_capacity_index(overview, policy_row).get(host_id)
        if capacity is None:
            raise ServiceError(
                409, "OFFER_CHANGED", "This offer is no longer online"
            )
        if dict(policy_row).get("included_resources_effective_at"):
            per_gpu = int(capacity.get("included_workspace_gib_per_gpu") or 0)
            if per_gpu < MIN_WORKSPACE_GIB:
                raise ServiceError(
                    409, "SSD_UNAVAILABLE",
                    "This location has insufficient SSD capacity after keeping its filesystem reserve. Choose another location or try again later.",
                )
            available = capacity["available_rentable_gpu_uuids"]
            selected = available[:gpu_count] if selected_gpu_uuids is None else selected_gpu_uuids
            gpus = {str(gpu["uuid"]): gpu for gpu in overview.get("gpus", [])}
            if len(set(selected)) != gpu_count or not set(selected).issubset(available):
                raise ServiceError(409, "OFFER_CHANGED", "The selected GPUs are no longer available.")
            memory = sum(
                included_system_ram_gib(
                    host_id, gpus[uuid]["model"], int(gpus[uuid]["vram_mb"]),
                    bool(dict(policy_row).get(SYSTEM_RAM_POLICY_KEY)),
                )
                for uuid in selected
            )
            cpu_per_gpu = int(capacity.get("included_vcpus_per_gpu") or VCPUS_PER_GPU)
            cpu = cpu_per_gpu * gpu_count
            dynamic = capacity.get("cpu_policy_version") == 2
            minimum = maximum = cpu
            if dynamic:
                minimum, cpu, maximum = cpu_range(
                    capacity["free_cpu"], capacity["cpu_candidates"], gpu_count, required_vcpus
                )
            if minimum > maximum or cpu > capacity["free_cpu"]:
                raise ServiceError(409, "RESOURCE_UNAVAILABLE",
                    f"This configuration needs {minimum} vCPUs. Only {min(maximum, capacity['free_cpu'])} can be allocated now.")
            if memory * 1024 > capacity["free_memory_mb"]:
                raise ServiceError(409, "RESOURCE_UNAVAILABLE",
                    f"This configuration needs {memory} GiB RAM. Only {capacity['free_memory_mb'] // 1024} GiB is available.")
            if per_gpu * gpu_count > 8192:
                raise ServiceError(409, "SSD_UNAVAILABLE", "The included workspace exceeds the supported local volume size.")
            limits = {
                "available_standard_slots": capacity["remaining_slots"],
                "guaranteed_host_capacity": capacity["guaranteed_capacity"],
                "included_storage_gb": per_gpu * gpu_count,
                "max_storage_gb": per_gpu * gpu_count,
                "max_additional_storage_gb": 0,
            }
            for level in ("minimum", "maximum", "recommended", "standard"):
                limits[f"{level}_vcpus_per_gpu"] = cpu_per_gpu
                limits[f"{level}_memory_gib_per_gpu"] = memory // gpu_count
                limits[f"{level}_vcpus_total"] = cpu
                limits[f"{level}_memory_mb_total"] = memory * 1024
            if dynamic:
                limits.update(cpu_policy_version=2, minimum_vcpus_total=minimum,
                              maximum_vcpus_total=maximum, minimum_vcpus_per_gpu=math.ceil(minimum/gpu_count),
                              maximum_vcpus_per_gpu=maximum//gpu_count,
                              recommended_vcpus_per_gpu=cpu//gpu_count)
            return limits
        available_slots = len(capacity["available_rentable_gpu_uuids"])
        if available_slots < gpu_count:
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                (
                    "This host cannot guarantee another safe GPU package. "
                    "Capacity changed while you were configuring the instance."
                ),
            )
        included_storage = (
            gpu_count
            * int(policy_row["included_storage_gib_per_gpu"])
        )
        free_storage = int(capacity["free_storage_bytes"])
        fraction = float(self.config.get("fair_share_fraction", 1.0))
        fraction = min(1.0, max(0.1, fraction))
        slots = max(gpu_count, int(capacity["remaining_slots"]))
        fair_storage = int(free_storage * gpu_count / slots * fraction)
        max_storage_gb = min(
            8192,
            max(
                included_storage,
                fair_storage // 1024**3,
            ),
        )
        min_vcpus_per_gpu = int(
            policy_row["min_vcpus_per_gpu"]
            if "min_vcpus_per_gpu" in policy_row.keys()
            else 2
        )
        min_memory_gib_per_gpu = int(
            policy_row["min_memory_gib_per_gpu"]
            if "min_memory_gib_per_gpu" in policy_row.keys()
            else 8
        )
        standard_vcpus_per_gpu = int(policy_row["vcpus_per_gpu"])
        available_set = set(
            capacity["available_rentable_gpu_uuids"]
        )
        selected = list(
            dict.fromkeys(str(uuid) for uuid in selected_gpu_uuids or [])
        )[:gpu_count]
        if selected_gpu_uuids is None:
            selected = list(capacity["available_rentable_gpu_uuids"])[
                :gpu_count
            ]
        if (
            len(selected) != gpu_count
            or any(uuid not in available_set for uuid in selected)
        ):
            raise ServiceError(
                409,
                "OFFER_CHANGED",
                "The selected GPU set changed. Refresh the offer and try again.",
            )
        gpus_by_uuid = {
            str(gpu.get("uuid")): gpu
            for gpu in overview.get("gpus", [])
            if gpu.get("host_id") == host_id
        }
        selected_gpus = [gpus_by_uuid[uuid] for uuid in selected]
        standard_memory_gib_per_gpu = sum(
            int(
                math.ceil(
                    nominal_vram_gib(int(gpu.get("vram_mb") or 0))
                    * float(policy_row["ram_ratio_to_nominal_vram"])
                )
            )
            for gpu in selected_gpus
        ) // gpu_count
        max_total_vcpus = min(
            int(capacity["free_cpu"]),
            gpu_count * standard_vcpus_per_gpu,
        )
        max_total_memory_mb = min(
            max(
                0,
                int(capacity["free_memory_mb"])
                - int(
                    self.config.get(
                        "allocation_memory_headroom_mb", 2048
                    )
                ),
            ),
            gpu_count * standard_memory_gib_per_gpu * 1024,
        )
        max_vcpus_per_gpu = max_total_vcpus // gpu_count
        max_memory_gib_per_gpu = max_total_memory_mb // (gpu_count * 1024)
        if (
            max_vcpus_per_gpu < min_vcpus_per_gpu
            or max_memory_gib_per_gpu < min_memory_gib_per_gpu
        ):
            raise ServiceError(
                409,
                "RESOURCE_UNAVAILABLE",
                "The host cannot provide the minimum safe CPU and RAM package for this GPU count.",
            )
        return {
            "available_standard_slots": available_slots,
            "guaranteed_host_capacity": int(
                capacity["guaranteed_capacity"]
            ),
            "included_storage_gb": included_storage,
            "max_storage_gb": max_storage_gb,
            "max_additional_storage_gb": max(
                0, max_storage_gb - included_storage
            ),
            "minimum_vcpus_per_gpu": min_vcpus_per_gpu,
            "maximum_vcpus_per_gpu": max_vcpus_per_gpu,
            "recommended_vcpus_per_gpu": max_vcpus_per_gpu,
            "standard_vcpus_per_gpu": standard_vcpus_per_gpu,
            "minimum_memory_gib_per_gpu": min_memory_gib_per_gpu,
            "maximum_memory_gib_per_gpu": max_memory_gib_per_gpu,
            "recommended_memory_gib_per_gpu": max_memory_gib_per_gpu,
            "standard_memory_gib_per_gpu": standard_memory_gib_per_gpu,
            "minimum_vcpus_total": min_vcpus_per_gpu * gpu_count,
            "maximum_vcpus_total": max_vcpus_per_gpu * gpu_count,
            "minimum_memory_mb_total": min_memory_gib_per_gpu
            * gpu_count
            * 1024,
            "maximum_memory_mb_total": max_memory_gib_per_gpu
            * gpu_count
            * 1024,
        }

    def configuration_constraints(
        self,
        offer_id: str,
        template_id: str,
        gpu_count: int,
        *,
        model_configuration_id: str = "",
    ) -> dict[str, Any]:
        max_gpus = 256
        if not (1 <= gpu_count <= max_gpus):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                f"Choose between one and {max_gpus} GPUs",
            )
        overview = self._overview()
        connection = self._connection()
        try:
            offer = self._offer_record(connection, offer_id)
            template = connection.execute(
                """
                SELECT * FROM templates
                WHERE id = ? AND active = 1
                  AND qualification IN (
                      'internal-qualified', 'production-qualified'
                  )
                """,
                (template_id,),
            ).fetchone()
            policy_row = self._standard_policy(connection)
            model_configuration = (
                self._offer_model_configuration(
                    connection,
                    model_configuration_id,
                    offer=offer,
                    template_id=template_id,
                    gpu_count=gpu_count,
                )
                if template is not None
                else None
            )
            rules = []
            if template is not None:
                template, rules = self._load_model_runtime(connection, template, model_configuration)
            required_gpu_model = (
                str(model_configuration["gpu_model"])
                if model_configuration is not None
                else None
            )
        finally:
            connection.close()
        max_gpus = self._max_gpus_per_allocation(policy_row)
        if not (1 <= gpu_count <= max_gpus):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                f"Choose between one and {max_gpus} GPUs",
            )
        if template is None:
            raise ServiceError(
                409,
                "TEMPLATE_UNAVAILABLE",
                "This template is not qualified for deployment",
            )
        if not self._template_count_allowed(template, gpu_count):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                "The selected template does not support that GPU count",
            )
        if model_configuration is not None:
            self._require_model_cache(
                overview, str(offer["host_id"]),
                json.loads(model_configuration["cache_ids_json"] or "[]"),
                rules[0].get("cache_revisions") if rules else None,
            )
        pricing_connection = self._connection()
        try:
            _sample_snapshot, preferred_gpu_uuids, _breakdown = (
                self._offer_pricing_snapshot(
                    pricing_connection,
                    overview,
                    offer,
                    policy_row,
                    gpu_count,
                    required_gpu_model=required_gpu_model,
                )
            )
        finally:
            pricing_connection.close()
        decision = self._evaluate_template_decision(
            connection=None,
            overview=overview,
            offer=offer,
            template=template,
            rules=rules,
            gpu_count=gpu_count,
            policy_row=policy_row,
            preferred_gpu_uuids=preferred_gpu_uuids,
            required_gpu_model=required_gpu_model,
        )
        if not decision.qualified:
            self._raise_unqualified_template(decision)
        eligible = list(decision.selected_gpu_uuids)
        limits = self._host_fair_share_limits(
            overview,
            offer["host_id"],
            gpu_count,
            policy_row,
            selected_gpu_uuids=eligible,
            required_vcpus=decision.details["min_vcpus"],
        )
        included_storage = limits["included_storage_gb"]
        sample_vcpus = limits.get("recommended_vcpus_total", limits["recommended_vcpus_per_gpu"] * gpu_count)
        sample_memory_mb = (
            limits.get("recommended_memory_mb_total", limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
        )
        decision = self._evaluate_template_decision(
            connection=None,
            overview=overview,
            offer=offer,
            template=template,
            rules=rules,
            gpu_count=gpu_count,
            policy_row=policy_row,
            vcpus=sample_vcpus,
            memory_mb=sample_memory_mb,
            storage_bytes=included_storage * 1024**3,
            preferred_gpu_uuids=eligible,
            required_gpu_model=required_gpu_model,
        )
        if not decision.qualified:
            self._raise_unqualified_template(decision)
        eligible = list(decision.selected_gpu_uuids)
        limits = self._host_fair_share_limits(
            overview,
            offer["host_id"],
            gpu_count,
            policy_row,
            selected_gpu_uuids=eligible,
            required_vcpus=decision.details["min_vcpus"],
        )
        included_storage = limits["included_storage_gb"]
        sample_vcpus = limits.get("recommended_vcpus_total", limits["recommended_vcpus_per_gpu"] * gpu_count)
        sample_memory_mb = (
            limits.get("recommended_memory_mb_total", limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
        )
        pricing_connection = self._connection()
        try:
            sample_snapshot, _preferred, _breakdown = (
                self._offer_pricing_snapshot(
                    pricing_connection,
                    overview,
                    offer,
                    policy_row,
                    gpu_count,
                    preferred=eligible,
                    required_gpu_model=required_gpu_model,
                )
            )
        finally:
            pricing_connection.close()
        selected_gpus = {
            str(gpu["uuid"]): gpu
            for gpu in overview.get("gpus", [])
            if str(gpu.get("host_id")) == str(offer["host_id"])
        }
        vram_total_mb = sum(
            int((selected_gpus.get(gpu_uuid) or {}).get("vram_mb") or 0)
            for gpu_uuid in eligible
        )
        if vram_total_mb <= 0:
            vram_total_mb = int(offer["nominal_vram_mb"] or 0) * gpu_count
        sample_quote = quote_snapshot(
            sample_snapshot,
            gpu_count=gpu_count,
            storage_gb=included_storage,
            vcpus=sample_vcpus,
            memory_mb=sample_memory_mb,
            gpu_hour_override_usd=sample_snapshot.get(
                "mixed_rate_total_gpu_hour_usd"
            ),
        )
        sample_quote.update(
            {
                "selected_gpu_uuids": eligible,
                "gpu_breakdown": _breakdown,
            }
        )
        return {
            "offer_id": offer_id,
            "template_id": template_id,
            "gpu_count": gpu_count,
            "model_configuration_id": model_configuration_id or None,
            "selected_gpu_uuids": eligible,
            "gpu_breakdown": _breakdown,
            "limits": {
                "min_storage_gb": included_storage,
                "included_vcpus": limits["standard_vcpus_per_gpu"]
                * gpu_count,
                "included_memory_mb": limits[
                    "standard_memory_gib_per_gpu"
                ]
                * gpu_count
                * 1024,
                "standard_vcpus_per_gpu": limits[
                    "standard_vcpus_per_gpu"
                ],
                "standard_memory_gib_per_gpu": limits[
                    "standard_memory_gib_per_gpu"
                ],
                **limits,
            },
            "suggested": {
                "gpu_count": gpu_count,
                "storage_gb": included_storage,
                "additional_storage_gib": 0,
                "vcpus_included": sample_quote["configuration"]["vcpus"],
                "vcpus_per_gpu": limits["recommended_vcpus_per_gpu"],
                "memory_mb_included": sample_quote["configuration"][
                    "memory_mb"
                ],
                "memory_gib_per_gpu": limits[
                    "recommended_memory_gib_per_gpu"
                ],
            },
            "estimate": self._resource_estimate(
                sample_snapshot,
                gpu_count=gpu_count,
                vcpus=sample_quote["configuration"]["vcpus"],
                memory_mb=sample_quote["configuration"]["memory_mb"],
                storage_gb=included_storage,
            ),
            "quote": sample_quote,
            "standard_package": sample_quote["standard_package"],
            "aggregate_vram_gb": round(vram_total_mb / 1024, 1),
            "vram_note": (
                "Aggregate VRAM is the sum of physically separate GPU memory."
            ),
            "fair_share_note": (
                "Limits are calculated from the current scheduler snapshot and "
                "may tighten if capacity changes. The scheduler revalidates "
                "everything inside the reservation transaction."
            ),
        }

    def _deployment_quote_signature(
        self, quote_id: str, offer_id: str, template_id: str,
        model_configuration_id: str, qualification: dict[str, Any], expires_at: int,
    ) -> str:
        payload = json.dumps([
            "deployment-quote-v1", quote_id, offer_id, template_id,
            model_configuration_id, qualification, expires_at,
        ], sort_keys=True, separators=(",", ":")).encode()
        return hmac.digest(self._quote_signing_key, payload, "sha256").hex()

    def pricing_quote(
        self,
        offer_id: str,
        template_id: str,
        *,
        gpu_count: int,
        storage_gb: int,
        vcpus: int | None = None,
        memory_mb: int | None = None,
        model_configuration_id: str = "",
        gpu_model: str = "",
    ) -> dict[str, Any]:
        maximum_gpus = 256
        if not (1 <= gpu_count <= maximum_gpus):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                f"Choose between one and {maximum_gpus} GPUs",
            )
        if not (0 <= storage_gb <= 8192):
            raise ServiceError(
                400,
                "INVALID_STORAGE",
                "Storage must be between 0 and 8192 GiB",
            )
        connection = self._connection()
        try:
            offer = self._offer_record(connection, offer_id)
            if gpu_model and not self._offer_supports_gpu_model(offer, gpu_model):
                raise ServiceError(409, "MODEL_GPU_INCOMPATIBLE", "The selected GPU model is unavailable on this offer.")
            template = connection.execute(
                """
                SELECT * FROM templates
                WHERE id = ? AND active = 1
                  AND qualification IN (
                      'internal-qualified', 'production-qualified'
                  )
                """,
                (template_id,),
            ).fetchone()
            policy_row = self._standard_policy(connection)
            model_configuration = (
                self._offer_model_configuration(
                    connection,
                    model_configuration_id,
                    offer=offer,
                    template_id=template_id,
                    gpu_count=gpu_count,
                )
                if template is not None
                else None
            )
            rules = []
            if template is not None:
                template, rules = self._load_model_runtime(connection, template, model_configuration)
            required_gpu_model = (
                str(model_configuration["gpu_model"])
                if model_configuration is not None
                else gpu_model or None
            )
            if gpu_model and required_gpu_model != gpu_model:
                raise ServiceError(409, "MODEL_GPU_INCOMPATIBLE", "The GPU model does not match the selected configuration.")
        finally:
            connection.close()
        if template is None:
            raise ServiceError(
                409,
                "TEMPLATE_UNAVAILABLE",
                "This container template is not qualified for deployment",
            )
        if not self._template_count_allowed(template, gpu_count):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                "The selected template does not support that GPU count",
            )
        overview = self._overview()
        if model_configuration is not None:
            self._require_model_cache(
                overview, str(offer["host_id"]),
                json.loads(model_configuration["cache_ids_json"] or "[]"),
                rules[0].get("cache_revisions") if rules else None,
            )
        pricing_connection = self._connection()
        try:
            _sample_snapshot, preferred_gpu_uuids, _breakdown = (
                self._offer_pricing_snapshot(
                    pricing_connection,
                    overview,
                    offer,
                    policy_row,
                    gpu_count,
                    required_gpu_model=required_gpu_model,
                )
            )
            policy_row = self._standard_policy(pricing_connection)
        finally:
            pricing_connection.close()
        maximum_gpus = self._max_gpus_per_allocation(policy_row)
        if not (1 <= gpu_count <= maximum_gpus):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                f"Choose between one and {maximum_gpus} GPUs",
            )
        decision = self._evaluate_template_decision(
            connection=None,
            overview=overview,
            offer=offer,
            template=template,
            rules=rules,
            gpu_count=gpu_count,
            policy_row=policy_row,
            preferred_gpu_uuids=preferred_gpu_uuids,
            required_gpu_model=required_gpu_model,
        )
        if not decision.qualified:
            self._raise_unqualified_template(decision)
        selected_for_limits = list(decision.selected_gpu_uuids)
        limits = self._host_fair_share_limits(
            overview,
            offer["host_id"],
            gpu_count,
            policy_row,
            selected_gpu_uuids=selected_for_limits,
            required_vcpus=decision.details["min_vcpus"],
        )
        if dict(policy_row).get("included_resources_effective_at"):
            storage_gb = limits["included_storage_gb"]
        effective_vcpus = (
            limits.get("recommended_vcpus_total", gpu_count * limits["recommended_vcpus_per_gpu"])
            if vcpus is None
            else int(vcpus)
        )
        effective_memory_mb = (
            limits.get("recommended_memory_mb_total", limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
            if memory_mb is None
            else int(memory_mb)
        )

        def validate_resource_limits(current_limits: dict[str, int]) -> None:
            if not (
                current_limits["minimum_vcpus_total"]
                <= effective_vcpus
                <= current_limits["maximum_vcpus_total"]
            ):
                raise ServiceError(
                    400,
                    "INVALID_VCPU_ALLOCATION",
                    "Requested vCPU allocation is outside the host's safe range",
                )
            if not (
                current_limits["minimum_memory_mb_total"]
                <= effective_memory_mb
                <= current_limits["maximum_memory_mb_total"]
            ):
                raise ServiceError(
                    400,
                    "INVALID_MEMORY_ALLOCATION",
                    "Requested RAM allocation is outside the host's safe range",
                )

        validate_resource_limits(limits)
        decision = self._evaluate_template_decision(
            connection=None,
            overview=overview,
            offer=offer,
            template=template,
            rules=rules,
            gpu_count=gpu_count,
            policy_row=policy_row,
            vcpus=effective_vcpus,
            memory_mb=effective_memory_mb,
            storage_bytes=storage_gb * 1024**3,
            preferred_gpu_uuids=selected_for_limits,
            required_gpu_model=required_gpu_model,
        )
        if not decision.qualified:
            self._raise_unqualified_template(decision)
        selected_gpu_uuids = list(decision.selected_gpu_uuids)
        limits = self._host_fair_share_limits(
            overview,
            offer["host_id"],
            gpu_count,
            policy_row,
            selected_gpu_uuids=selected_gpu_uuids,
            required_vcpus=decision.details["min_vcpus"],
        )
        if vcpus is None:
            effective_vcpus = (
                limits.get("recommended_vcpus_total", gpu_count * limits["recommended_vcpus_per_gpu"])
            )
        if memory_mb is None:
            effective_memory_mb = (
                limits.get("recommended_memory_mb_total", limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
            )
        validate_resource_limits(limits)
        pricing_connection = self._connection()
        try:
            snapshot, selected_gpu_uuids, gpu_breakdown = (
                self._offer_pricing_snapshot(
                    pricing_connection,
                    overview,
                    offer,
                    policy_row,
                    gpu_count,
                    preferred=selected_gpu_uuids,
                    required_gpu_model=required_gpu_model,
                )
            )
        finally:
            pricing_connection.close()
        try:
            quote = quote_snapshot(
                snapshot,
                gpu_count=gpu_count,
                storage_gb=storage_gb,
                vcpus=effective_vcpus,
                memory_mb=effective_memory_mb,
                gpu_hour_override_usd=snapshot.get(
                    "mixed_rate_total_gpu_hour_usd"
                ),
            )
        except ValueError as error:
            raise ServiceError(400, "INVALID_STORAGE", str(error)) from error
        quote.update(
            {
                "offer_id": offer_id,
                "template_id": template_id,
                "model_configuration_id": model_configuration_id or None,
                "gpu_model": required_gpu_model,
                "calculated_at": self._iso(self._now()),
                "resource_limits": limits,
                "selected_gpu_uuids": selected_gpu_uuids,
                "gpu_breakdown": gpu_breakdown,
            }
        )
        if dict(policy_row).get("adaptive_cpu_effective_at"):
            expires = int(self._now()) + 600
            quote["signature_expires_at"] = expires
            quote["quote_signature"] = self._deployment_quote_signature(
                quote["quote_id"], offer_id, template_id, model_configuration_id,
                decision.contract(dict(template)), expires,
            )
        return quote

    def list_ssh_keys(self, auth: dict[str, Any]) -> list[dict[str, Any]]:
        user = self._require_user(auth)
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT id, name, public_key, fingerprint, created_at, last_used_at
                FROM ssh_keys
                WHERE user_id = ? AND managed_kind IS NULL
                  AND revoked_at IS NULL
                ORDER BY created_at DESC
                """,
                (user["id"],),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()

    def add_ssh_key(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            name = validate_ssh_key_name(payload.get("name"))
            public_key = str(payload.get("public_key") or "").strip()
            fingerprint = ssh_fingerprint(public_key)
        except (ValidationError, ValueError) as error:
            raise ServiceError(400, "INVALID_SSH_KEY", str(error)) from error
        now = self._now()
        key_id = f"key-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                existing = connection.execute(
                    """
                    SELECT * FROM ssh_keys
                    WHERE user_id = ? AND public_key = ?
                    """,
                    (user["id"], public_key),
                ).fetchone()
                if existing is not None and existing["revoked_at"] is None:
                    raise ServiceError(
                        409,
                        "SSH_KEY_EXISTS",
                        "This SSH public key is already saved",
                    )
                count = connection.execute(
                    """
                    SELECT count(*) FROM ssh_keys
                    WHERE user_id = ? AND revoked_at IS NULL
                      AND managed_kind IS NULL
                    """,
                    (user["id"],),
                ).fetchone()[0]
                if count >= 20:
                    raise ServiceError(
                        409,
                        "SSH_KEY_LIMIT",
                        "An account may store at most 20 SSH public keys",
                    )
                if existing is not None:
                    key_id = str(existing["id"])
                    connection.execute(
                        """
                        UPDATE ssh_keys
                        SET name = ?, public_key = ?, fingerprint = ?,
                            created_at = ?, last_used_at = NULL,
                            revoked_at = NULL, revoked_reason = NULL
                        WHERE id = ? AND user_id = ?
                        """,
                        (
                            name,
                            public_key,
                            fingerprint,
                            now,
                            key_id,
                            user["id"],
                        ),
                    )
                else:
                    try:
                        connection.execute(
                            """
                            INSERT INTO ssh_keys(
                                id, user_id, name, public_key, fingerprint,
                                created_at
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                key_id,
                                user["id"],
                                name,
                                public_key,
                                fingerprint,
                                now,
                            ),
                        )
                    except sqlite3.IntegrityError as error:
                        raise ServiceError(
                            409,
                            "SSH_KEY_EXISTS",
                            "This SSH public key is already saved",
                        ) from error
                self._audit(
                    connection,
                    (
                        "account.ssh_key_restored"
                        if existing is not None
                        else "account.ssh_key_added"
                    ),
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="ssh_key",
                    target_id=key_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"fingerprint": fingerprint},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM ssh_keys WHERE id = ?", (key_id,)
                ).fetchone()
                return dict(row)
        finally:
            connection.close()

    def delete_ssh_key(
        self,
        auth: dict[str, Any],
        key_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    """
                    SELECT id, managed_kind, fingerprint FROM ssh_keys
                    WHERE id = ? AND user_id = ?
                    """,
                    (key_id, user["id"]),
                ).fetchone()
                if row is None:
                    raise ServiceError(404, "SSH_KEY_NOT_FOUND", "SSH key not found")
                if row["managed_kind"] is not None:
                    raise ServiceError(
                        404,
                        "SSH_KEY_NOT_FOUND",
                        "SSH key not found",
                    )
                connection.execute(
                    """
                    UPDATE ssh_keys
                    SET revoked_at = ?, revoked_reason = 'customer_revoked'
                    WHERE id = ? AND user_id = ? AND revoked_at IS NULL
                    """,
                    (self._now(), key_id, user["id"]),
                )
                self._audit(
                    connection,
                    "account.ssh_key_revoked",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="ssh_key",
                    target_id=key_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"fingerprint": row["fingerprint"]},
                    now=self._now(),
                )
        finally:
            connection.close()
        if self.gateway is not None:
            try:
                self.gateway.revoke_public_ssh_key(
                    user_id=str(user["id"]),
                    key_fingerprint=str(row["fingerprint"]),
                    reason="ssh_key_revoked",
                )
            except GatewayError:
                # Public SSH authorization polling fails closed even if this
                # push is temporarily unavailable.
                pass
        return {"deleted": True, "revoked": True}

    def _public_ssh_settings(self) -> dict[str, Any]:
        raw = self.config.get("public_ssh")
        if not isinstance(raw, dict):
            return {"enabled": False, "reason": "not_configured"}
        enabled = raw.get("enabled") is True
        host = str(raw.get("host") or "").strip()
        port_raw = raw.get("port")
        fingerprint = str(raw.get("host_key_fingerprint") or "").strip()
        if (
            not host
            or len(host) > 253
            or any(character in host for character in "/@ \t\r\n")
        ):
            return {"enabled": False, "reason": "invalid_configuration"}
        try:
            port = int(port_raw)
        except (TypeError, ValueError):
            return {"enabled": False, "reason": "invalid_configuration"}
        if not (1 <= port <= 65_535):
            return {"enabled": False, "reason": "invalid_configuration"}
        if not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", fingerprint):
            return {"enabled": False, "reason": "invalid_configuration"}
        return {
            "enabled": enabled,
            "host": host,
            "port": port,
            "host_key_fingerprint": fingerprint,
            "host_key_algorithm": "ssh-ed25519",
        }

    def authorize_public_ssh(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
    ) -> dict[str, Any]:
        """Authorize one opaque deployment route and registered account key.

        This internal endpoint is reachable only with the separate gateway
        service token. It does not create browser sessions and does not depend
        on a browser login after the SSH connection has been authorized.
        """
        settings = self._public_ssh_settings()
        check_only = bool(payload.get("check_only"))
        route = str(payload.get("route_username") or "").strip()
        key_type = str(payload.get("key_type") or "").strip()
        key_base64 = str(payload.get("key_base64") or "").strip()
        provided_fingerprint = str(
            payload.get("key_fingerprint") or ""
        ).strip()

        def denied(reason: str, user_id: str | None = None) -> dict[str, Any]:
            if not check_only:
                connection = self._connection()
                try:
                    with self.database.transaction(connection):
                        self._audit(
                            connection,
                            "account.public_ssh_denied",
                            actor_user_id=user_id,
                            target_type="ssh_route",
                            target_id=route[:80] or "invalid",
                            outcome="denied",
                            ip_hash=ip_hash,
                            detail={"reason": reason[:80]},
                            now=self._now(),
                        )
                finally:
                    connection.close()
            return {"active": False, "reason": reason}

        if not settings.get("enabled"):
            return denied("public_ssh_disabled")
        if not re.fullmatch(r"cs-[0-9a-f]{20}", route):
            return denied("route_invalid")
        if key_type not in {
            "ssh-ed25519",
            "ssh-rsa",
            "ecdsa-sha2-nistp256",
            "ecdsa-sha2-nistp384",
            "ecdsa-sha2-nistp521",
        }:
            return denied("key_type_unsupported")
        try:
            expected_fingerprint = ssh_fingerprint(
                f"{key_type} {key_base64}"
            )
        except (ValidationError, ValueError):
            return denied("key_invalid")
        if provided_fingerprint != expected_fingerprint:
            return denied("key_fingerprint_mismatch")

        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT
                    d.id AS deployment_id, d.infra_instance_id, d.user_id,
                    d.status AS deployment_status, d.capabilities_json,
                    d.public_ssh_route,
                    u.role, u.status AS account_status,
                    u.email_verified,
                    k.id AS key_id, k.public_key, k.revoked_at AS key_revoked_at
                FROM deployments d
                JOIN users u ON u.id = d.user_id
                JOIN ssh_keys k ON k.user_id = d.user_id
                WHERE d.public_ssh_route = ?
                  AND k.fingerprint = ?
                  AND k.managed_kind IS NULL
                ORDER BY k.created_at DESC
                LIMIT 1
                """,
                (route, expected_fingerprint),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            return denied("route_or_key_not_authorized")
        stored_parts = str(row["public_key"] or "").split()
        if (
            len(stored_parts) < 2
            or stored_parts[0] != key_type
            or stored_parts[1] != key_base64
        ):
            return denied("key_mismatch", str(row["user_id"]))
        if row["key_revoked_at"] is not None:
            return denied("ssh_key_revoked", str(row["user_id"]))
        if (
            row["account_status"] != "APPROVED"
            and row["role"] != "admin"
        ) or not bool(row["email_verified"]):
            return denied("account_not_approved", str(row["user_id"]))
        if row["deployment_status"] != "READY":
            return denied("instance_not_ready", str(row["user_id"]))
        capabilities = {
            str(item)
            for item in json.loads(row["capabilities_json"] or "[]")
        }
        if "ssh" not in capabilities:
            return denied("tool_unavailable", str(row["user_id"]))
        infra_instance_id = str(row["infra_instance_id"] or "")
        if not infra_instance_id or not self._live_instance_ready(
            infra_instance_id
        ):
            return denied("instance_not_ready", str(row["user_id"]))

        if not check_only:
            now = self._now()
            audit_connection = self._connection()
            try:
                # This audit update does not participate in the serialized
                # financial writer invariant. Keep it MVCC-isolated so a slow
                # usage reconciliation cannot make SSH authorization unavailable.
                with self.database.transaction(
                    audit_connection, immediate=False
                ):
                    audit_connection.execute(
                        """
                        UPDATE ssh_keys
                        SET last_used_at = ?
                        WHERE id = ? AND user_id = ?
                          AND revoked_at IS NULL
                        """,
                        (now, row["key_id"], row["user_id"]),
                    )
                    self._audit(
                        audit_connection,
                        "account.public_ssh_authorized",
                        actor_user_id=str(row["user_id"]),
                        target_type="deployment",
                        target_id=str(row["deployment_id"]),
                        outcome="success",
                        ip_hash=ip_hash,
                        detail={
                            "key_id": row["key_id"],
                            "key_fingerprint": expected_fingerprint,
                        },
                        now=now,
                    )
            finally:
                audit_connection.close()
        return {
            "active": True,
            "user_id": str(row["user_id"]),
            "deployment_id": str(row["deployment_id"]),
            "infra_instance_id": infra_instance_id,
            "key_id": str(row["key_id"]),
            "key_fingerprint": expected_fingerprint,
            "route_username": route,
        }

    def account_events(
        self,
        auth: dict[str, Any],
        limit: int = 100,
        *,
        offset: int = 0,
        outcome: str = "",
        action_prefix: str = "",
    ) -> list[dict[str, Any]]:
        user = self._require_user(auth)
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        outcome = outcome.strip().lower()
        action_prefix = action_prefix.strip().lower()
        if outcome and outcome not in {"success", "failure"}:
            raise ServiceError(
                400, "INVALID_OUTCOME", "Choose a valid event outcome"
            )
        if action_prefix and not action_prefix.replace("_", "").isalnum():
            raise ServiceError(
                400, "INVALID_EVENT_CATEGORY", "Choose a valid event category"
            )
        clauses = ["(actor_user_id = ? OR target_id = ?)"]
        params: list[Any] = [user["id"], user["id"]]
        if outcome:
            clauses.append("outcome = ?")
            params.append(outcome)
        if action_prefix:
            clauses.append("action LIKE ?")
            params.append(f"{action_prefix}.%")
        connection = self._connection()
        try:
            rows = connection.execute(
                f"""
                SELECT id, action, target_type, target_id, outcome,
                       detail_json, created_at
                FROM audit_events
                WHERE {' AND '.join(clauses)}
                ORDER BY id DESC LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "action": row["action"],
                    "target_type": row["target_type"],
                    "target_id": row["target_id"],
                    "outcome": row["outcome"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                    "created_at": self._iso(row["created_at"]),
                }
                for row in rows
            ]
        finally:
            connection.close()

    @staticmethod
    def _support_user(
        auth: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if auth is None:
            raise ServiceError(401, "AUTH_REQUIRED", "Sign in to continue")
        # Suspended and pending accounts can still use support to resolve an
        # access or billing problem. All ticket operations remain owner-scoped.
        return auth["user"]

    @staticmethod
    def _support_text(
        payload: dict[str, Any],
        field: str,
        *,
        min_length: int,
        max_length: int,
    ) -> str:
        value = payload.get(field)
        if not isinstance(value, str):
            raise ServiceError(400, "INVALID_INPUT", f"{field} is required")
        text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
        if len(text) < min_length or len(text) > max_length:
            raise ServiceError(
                400,
                "INVALID_INPUT",
                f"{field} must be between {min_length} and {max_length} characters",
            )
        if "\x00" in text:
            raise ServiceError(
                400, "INVALID_INPUT", f"{field} contains invalid characters"
            )
        folded = text.casefold()
        if (
            "-----begin " in folded
            and "private key-----" in folded
        ):
            raise ServiceError(
                400,
                "SECRET_CONTENT_REJECTED",
                "Do not include private keys or credentials in a support ticket.",
            )
        return text

    @staticmethod
    def _support_category(payload: dict[str, Any]) -> str:
        category = str(payload.get("category") or "").strip()
        if category not in SUPPORT_CATEGORIES:
            raise ServiceError(
                400,
                "INVALID_CATEGORY",
                "Choose a valid support category",
            )
        return category

    @staticmethod
    def _support_rate_limit(
        connection: sqlite3.Connection,
        *,
        key: str,
        limit: int,
        window_s: int,
        now: float,
    ) -> None:
        row = connection.execute(
            "SELECT * FROM support_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        if row is None or now - float(row["window_started_at"]) >= window_s:
            connection.execute(
                """
                INSERT INTO support_rate_limits(
                    key, attempts, window_started_at, blocked_until
                ) VALUES (?, 1, ?, NULL)
                ON CONFLICT(key) DO UPDATE SET
                    attempts = 1,
                    window_started_at = excluded.window_started_at,
                    blocked_until = NULL
                """,
                (key, now),
            )
            return
        if int(row["attempts"]) >= limit:
            retry_after = max(
                1,
                int(math.ceil(float(row["window_started_at"]) + window_s - now)),
            )
            connection.execute(
                "UPDATE support_rate_limits SET blocked_until = ? WHERE key = ?",
                (now + retry_after, key),
            )
            raise ServiceError(
                429,
                "SUPPORT_RATE_LIMITED",
                "Too many support requests. Please wait before trying again.",
                details={"retry_after_s": retry_after},
            )
        connection.execute(
            "UPDATE support_rate_limits SET attempts = attempts + 1 WHERE key = ?",
            (key,),
        )

    @staticmethod
    def _support_message_public(
        row: sqlite3.Row,
        *,
        admin_view: bool,
    ) -> dict[str, Any]:
        role = str(row["author_role"])
        if role == "customer":
            author_name = str(row["author_display_name"] or "Customer")
        elif role == "admin":
            author_name = (
                str(row["author_display_name"] or "Coresome support")
                if admin_view
                else "Coresome support"
            )
        else:
            author_name = "Coresome"
        return {
            "id": row["id"],
            "author_role": role,
            "author_name": author_name,
            "body": row["body"],
            "source": str(row["source"] or "web"),
            "attachments": json.loads(row["attachments_json"] or "[]"),
            "created_at": CommercialService._iso(row["created_at"]),
        }

    @staticmethod
    def _support_ticket_base(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "subject": row["subject"],
            "category": row["category"],
            "category_label": SUPPORT_CATEGORIES.get(
                row["category"], row["category"]
            ),
            "status": row["status"],
            "status_label": SUPPORT_STATUSES.get(
                row["status"], row["status"]
            ),
            "created_at": CommercialService._iso(row["created_at"]),
            "updated_at": CommercialService._iso(row["updated_at"]),
            "closed_at": CommercialService._iso(row["closed_at"]),
            "message_count": int(row["message_count"] or 0),
            "source": str(row["source"] or "web"),
            "requester_email": row["requester_email"],
            "deployment": (
                {
                    "id": row["deployment_id"],
                    "name": row["deployment_name"],
                    "status": row["deployment_status"],
                }
                if row["deployment_id"]
                else None
            ),
        }

    def _support_ticket_detail(
        self,
        connection: sqlite3.Connection,
        ticket_id: str,
        *,
        admin_view: bool,
    ) -> dict[str, Any]:
        row = connection.execute(
            """
            SELECT t.*, d.name AS deployment_name,
                   d.status AS deployment_status,
                   (SELECT COUNT(*) FROM support_messages m
                    WHERE m.ticket_id = t.id) AS message_count
            FROM support_tickets t
            LEFT JOIN deployments d ON d.id = t.deployment_id
            WHERE t.id = ?
            """,
            (ticket_id,),
        ).fetchone()
        if row is None:
            raise ServiceError(404, "TICKET_NOT_FOUND", "Support ticket not found")
        payload = self._support_ticket_base(row)
        payload["description"] = row["description"]
        payload["unread"] = bool(
            row["admin_unread"] if admin_view else row["customer_unread"]
        )
        payload["can_reply"] = row["status"] != "CLOSED"
        payload["can_close"] = (
            not admin_view
            and row["status"] in {"RESOLVED", "WAITING_FOR_CUSTOMER"}
        )
        messages = connection.execute(
            """
            SELECT m.*, u.display_name AS author_display_name
            FROM support_messages m
            LEFT JOIN users u ON u.id = m.author_user_id
            WHERE m.ticket_id = ?
            ORDER BY m.created_at ASC, m.id ASC
            """,
            (ticket_id,),
        ).fetchall()
        payload["messages"] = [
            self._support_message_public(message, admin_view=admin_view)
            for message in messages
        ]
        if admin_view:
            customer = connection.execute(
                "SELECT id, email, display_name FROM users WHERE id = ?",
                (row["user_id"],),
            ).fetchone()
            assignee = (
                connection.execute(
                    "SELECT id, display_name FROM users WHERE id = ?",
                    (row["assigned_to_user_id"],),
                ).fetchone()
                if row["assigned_to_user_id"]
                else None
            )
            payload["customer"] = dict(customer) if customer else None
            payload["assigned_to"] = dict(assignee) if assignee else None
        return payload

    @staticmethod
    def _owned_support_ticket(
        connection: sqlite3.Connection,
        user_id: str,
        ticket_id: str,
    ) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM support_tickets WHERE id = ? AND user_id = ?",
            (ticket_id, user_id),
        ).fetchone()
        if row is None:
            # Do not reveal whether another account owns this ticket.
            raise ServiceError(404, "TICKET_NOT_FOUND", "Support ticket not found")
        return row

    def create_support_ticket(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._support_user(auth)
        description = self._support_text(
            payload, "description", min_length=10, max_length=10_000
        )
        feedback_context = payload.get("feedback_context")
        if feedback_context is None:
            subject = self._support_text(
                payload, "subject", min_length=4, max_length=140
            )
            category = self._support_category(payload)
            deployment_id = str(payload.get("deployment_id") or "").strip() or None
        else:
            if not isinstance(feedback_context, str) or feedback_context not in SUPPORT_FEEDBACK_SUBJECTS:
                raise ServiceError(400, "INVALID_INPUT", "Choose a valid feedback context")
            subject = SUPPORT_FEEDBACK_SUBJECTS[feedback_context]
            category = "general_inquiry"
            deployment_id = None
        now = self._now()
        ticket_id = f"sup-{uuid.uuid4()}"
        message_id = f"msg-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                if deployment_id:
                    owned = connection.execute(
                        "SELECT 1 FROM deployments WHERE id = ? AND user_id = ?",
                        (deployment_id, user["id"]),
                    ).fetchone()
                    if owned is None:
                        raise ServiceError(
                            404,
                            "INSTANCE_NOT_FOUND",
                            "The selected instance is not available",
                        )
                self._support_rate_limit(
                    connection,
                    key=f"support:ticket:{user['id']}",
                    limit=5,
                    window_s=3600,
                    now=now,
                )
                self._support_rate_limit(
                    connection,
                    key=f"support:message:{user['id']}",
                    limit=40,
                    window_s=3600,
                    now=now,
                )
                connection.execute(
                    """
                    INSERT INTO support_tickets(
                        id, user_id, deployment_id, subject, category,
                        description, status, customer_unread, admin_unread,
                        created_at, updated_at, last_customer_message_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'OPEN', 0, 1, ?, ?, ?)
                    """,
                    (
                        ticket_id,
                        user["id"],
                        deployment_id,
                        subject,
                        category,
                        description,
                        now,
                        now,
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO support_messages(
                        id, ticket_id, author_user_id, author_role, body,
                        created_at
                    ) VALUES (?, ?, ?, 'customer', ?, ?)
                    """,
                    (message_id, ticket_id, user["id"], description, now),
                )
                try:
                    ticket_row = connection.execute(
                        "SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)
                    ).fetchone()
                    self.email_inbox.queue_ticket_confirmation(
                        connection, ticket=ticket_row, user=user, now=now
                    )
                except Exception:
                    # The workspace ticket remains available while email
                    # delivery is unavailable or awaiting credentials.
                    pass
                self._audit(
                    connection,
                    "support.ticket_created",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=ticket_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "category": category,
                        "has_instance": bool(deployment_id),
                    },
                    now=now,
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=False
                )
        finally:
            connection.close()

    def list_support_tickets(
        self,
        auth: dict[str, Any],
        *,
        status: str = "",
        category: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        user = self._support_user(auth)
        status = status.strip().upper()
        category = category.strip()
        if status and status not in SUPPORT_STATUSES:
            raise ServiceError(400, "INVALID_STATUS", "Choose a valid ticket status")
        if category and category not in SUPPORT_CATEGORIES:
            raise ServiceError(400, "INVALID_CATEGORY", "Choose a valid support category")
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        where = ["t.user_id = ?"]
        params: list[Any] = [user["id"]]
        if status:
            where.append("t.status = ?")
            params.append(status)
        if category:
            where.append("t.category = ?")
            params.append(category)
        clause = " AND ".join(where)
        connection = self._connection()
        try:
            total = connection.execute(
                f"SELECT COUNT(*) FROM support_tickets t WHERE {clause}",
                params,
            ).fetchone()[0]
            rows = connection.execute(
                f"""
                SELECT t.*, d.name AS deployment_name,
                       d.status AS deployment_status,
                       (SELECT COUNT(*) FROM support_messages m
                        WHERE m.ticket_id = t.id) AS message_count
                FROM support_tickets t
                LEFT JOIN deployments d ON d.id = t.deployment_id
                WHERE {clause}
                ORDER BY t.updated_at DESC, t.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        finally:
            connection.close()
        tickets = []
        for row in rows:
            ticket = self._support_ticket_base(row)
            ticket["unread"] = bool(row["customer_unread"])
            tickets.append(ticket)
        return {
            "tickets": tickets,
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(tickets) < int(total),
            "categories": SUPPORT_CATEGORIES,
            "statuses": SUPPORT_STATUSES,
        }

    def get_support_ticket(
        self, auth: dict[str, Any], ticket_id: str
    ) -> dict[str, Any]:
        user = self._support_user(auth)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._owned_support_ticket(connection, user["id"], ticket_id)
                connection.execute(
                    "UPDATE support_tickets SET customer_unread = 0 WHERE id = ?",
                    (ticket_id,),
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=False
                )
        finally:
            connection.close()

    def reply_to_support_ticket(
        self,
        auth: dict[str, Any],
        ticket_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._support_user(auth)
        body = self._support_text(
            payload, "body", min_length=1, max_length=10_000
        )
        now = self._now()
        message_id = f"msg-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                ticket = self._owned_support_ticket(
                    connection, user["id"], ticket_id
                )
                if ticket["status"] == "CLOSED":
                    raise ServiceError(
                        409,
                        "TICKET_CLOSED",
                        "This ticket is closed. Create a new ticket if you still need help.",
                    )
                count = connection.execute(
                    "SELECT COUNT(*) FROM support_messages WHERE ticket_id = ?",
                    (ticket_id,),
                ).fetchone()[0]
                if int(count) >= SUPPORT_MESSAGE_LIMIT:
                    raise ServiceError(
                        409,
                        "TICKET_MESSAGE_LIMIT",
                        "This ticket has reached its message limit. Create a new ticket for further help.",
                    )
                self._support_rate_limit(
                    connection,
                    key=f"support:message:{user['id']}",
                    limit=40,
                    window_s=3600,
                    now=now,
                )
                connection.execute(
                    """
                    INSERT INTO support_messages(
                        id, ticket_id, author_user_id, author_role, body,
                        created_at
                    ) VALUES (?, ?, ?, 'customer', ?, ?)
                    """,
                    (message_id, ticket_id, user["id"], body, now),
                )
                connection.execute(
                    """
                    UPDATE support_tickets
                    SET status = 'WAITING_FOR_SUPPORT', customer_unread = 0,
                        admin_unread = admin_unread + 1,
                        last_customer_message_at = ?, updated_at = ?,
                        closed_at = NULL
                    WHERE id = ?
                    """,
                    (now, now, ticket_id),
                )
                self._audit(
                    connection,
                    "support.customer_reply",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=ticket_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=False
                )
        finally:
            connection.close()

    def close_support_ticket(
        self,
        auth: dict[str, Any],
        ticket_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._support_user(auth)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                ticket = self._owned_support_ticket(
                    connection, user["id"], ticket_id
                )
                if ticket["status"] == "CLOSED":
                    return self._support_ticket_detail(
                        connection, ticket_id, admin_view=False
                    )
                if ticket["status"] not in {
                    "RESOLVED",
                    "WAITING_FOR_CUSTOMER",
                }:
                    raise ServiceError(
                        409,
                        "TICKET_NOT_RESOLVED",
                        "Wait for support to respond before closing this ticket.",
                    )
                connection.execute(
                    """
                    UPDATE support_tickets
                    SET status = 'CLOSED', customer_unread = 0,
                        admin_unread = 0, closed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, ticket_id),
                )
                connection.execute(
                    """
                    INSERT INTO support_messages(
                        id, ticket_id, author_user_id, author_role, body,
                        created_at
                    ) VALUES (?, ?, ?, 'system', ?, ?)
                    """,
                    (
                        f"msg-{uuid.uuid4()}",
                        ticket_id,
                        user["id"],
                        "Ticket closed by the customer.",
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "support.closed_by_customer",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=ticket_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=False
                )
        finally:
            connection.close()

    def support_notifications(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._support_user(auth)
        try:
            self.billing.balance_notifications.evaluate_due(interval_seconds=10)
        except Exception:
            pass
        connection = self._connection()
        try:
            unread_count = connection.execute(
                """
                SELECT COUNT(*) FROM support_tickets
                WHERE user_id = ? AND customer_unread > 0
                """,
                (user["id"],),
            ).fetchone()[0]
            rows = connection.execute(
                """
                SELECT id, subject, status, updated_at
                FROM support_tickets
                WHERE user_id = ? AND customer_unread > 0
                ORDER BY updated_at DESC LIMIT 20
                """,
                (user["id"],),
            ).fetchall()
            balance_state = connection.execute(
                """
                SELECT current_level, last_notified_level, last_available_units,
                       hourly_rate_units, estimated_remaining_seconds, updated_at
                FROM balance_notification_states
                WHERE user_id = ? AND active_usage = 1
                  AND current_level IN ('LOW', 'EARLY', 'CRITICAL', 'EXHAUSTED')
                """,
                (user["id"],),
            ).fetchone()
        finally:
            connection.close()
        items = [
            {
                "id": row["id"],
                "kind": "support",
                "subject": row["subject"],
                "status": row["status"],
                "detail": f"Support replied · {row['status'].replace('_', ' ').lower()}",
                "updated_at": self._iso(row["updated_at"]),
                "href": f"/dashboard/support/{row['id']}",
            }
            for row in rows
        ]
        if balance_state is not None:
            level = str(balance_state["current_level"])
            remaining = balance_state["estimated_remaining_seconds"]
            hourly = float(balance_state["hourly_rate_units"] or 0) / 100_000_000
            available = float(balance_state["last_available_units"] or 0) / 100_000_000
            if level == "EXHAUSTED":
                subject = "Service credit exhausted"
                detail = "Add credits to continue; retained encrypted storage continues to bill."
            elif level == "CRITICAL":
                subject = "Service credit supports about one hour or less"
                detail = f"${available:.2f} available at ${hourly:.2f}/hour. Add credits to avoid interruption."
            elif level == "EARLY":
                subject = "Service credit supports about three hours or less"
                detail = f"${available:.2f} available at ${hourly:.2f}/hour. Add credits before the balance runs out."
            else:
                subject = "Service credit is running low"
                detail = f"${available:.2f} available while your workloads are using ${hourly:.2f}/hour."
            items.insert(
                0,
                {
                    "id": f"balance-{level.lower()}",
                    "kind": "balance",
                    "subject": subject,
                    "status": "ACTIVE",
                    "detail": detail,
                    "updated_at": self._iso(balance_state["updated_at"]),
                    "href": "/dashboard/billing",
                },
            )
        return {
            "unread_count": int(unread_count) + (1 if balance_state is not None else 0),
            "items": items,
        }

    @staticmethod
    def _raise_email_inbox(error: EmailInboxError) -> None:
        raise ServiceError(error.status, error.code, error.message) from error

    def create_public_contact_enquiry(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        try:
            return self.email_inbox.create_public_enquiry(
                payload,
                ip_hash=ip_hash,
                user_agent=user_agent,
            )
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")

    def admin_email_status(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        control_status, control_error = self._notification_control_status()
        remote_alerting = self._remote_alerting_identity(control_status)
        payload = self.transactional_email.admin_status(
            remote_alerting=remote_alerting
        )
        payload["alerting_monitor"] = {
            "available": control_status is not None,
            "error": control_error,
            "identity": remote_alerting,
        }
        return payload

    def admin_test_email(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        requested = str(payload.get("identity") or "all").strip().lower()
        if requested == "all":
            identities = list(TRANSACTIONAL_IDENTITY_NAMES)
        elif requested in TRANSACTIONAL_IDENTITY_NAMES:
            identities = [requested]
        elif requested == "alerts":
            raise ServiceError(
                409,
                "EXTERNAL_ALERTING_IDENTITY",
                "alerts@coresome.eu is managed and tested by the independent alerting monitor",
            )
        else:
            raise ServiceError(400, "INVALID_IDENTITY", "Choose a valid email identity")
        now = self._now()
        connection = self._connection()
        try:
            recent = connection.execute(
                "SELECT count(*) FROM email_delivery_events WHERE event_type = 'SMTP_TEST' AND created_at >= ?",
                (now - 3600,),
            ).fetchone()[0]
            if int(recent) + len(identities) > 20:
                raise ServiceError(
                    429,
                    "EMAIL_TEST_RATE_LIMITED",
                    "Too many SMTP test messages were sent in the last hour.",
                )
        finally:
            connection.close()
        results: list[dict[str, Any]] = []
        for identity in identities:
            result = self.transactional_email.send_test(identity, now=now)
            if identity in IMAP_IDENTITIES:
                probe = self.transactional_email.probe_identity(identity, now=now)
                result["imap_status"] = probe["imap"]
            results.append(result)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_test",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_identity",
                    target_id=requested,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "identities": identities,
                        "results": [
                            {"identity": item["identity"], "status": item["status"]}
                            for item in results
                        ],
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {"recipient": TEST_RECIPIENT, "results": results}

    def admin_probe_email(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        requested = str(payload.get("identity") or "all").strip().lower()
        if requested == "all":
            identities = list(TRANSACTIONAL_IDENTITY_NAMES)
        elif requested in TRANSACTIONAL_IDENTITY_NAMES:
            identities = [requested]
        elif requested == "alerts":
            raise ServiceError(
                409,
                "EXTERNAL_ALERTING_IDENTITY",
                "alerts@coresome.eu is managed and tested by the independent alerting monitor",
            )
        else:
            raise ServiceError(400, "INVALID_IDENTITY", "Choose a valid email identity")
        now = self._now()
        results = [
            self.transactional_email.probe_identity(identity, now=now)
            for identity in identities
        ]
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_probe",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_identity",
                    target_id=requested,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"identities": identities},
                    now=now,
                )
        finally:
            connection.close()
        return {"results": results}

    def admin_sync_email(
        self,
        auth: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        result = self.email_inbox.sync_due(force=True)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_imap_sync",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_mailboxes",
                    target_id="support,contact",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "results": [
                            {"identity": item.get("identity"), "status": item.get("status")}
                            for item in result.get("mailboxes", [])
                        ]
                    },
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def admin_retry_email(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        source = str(payload.get("source") or "").strip().lower()
        message_id = str(payload.get("id") or "").strip()
        if source not in {"transactional", "billing"} or not message_id:
            raise ServiceError(400, "INVALID_OUTBOX_ITEM", "Choose a failed message to retry")
        try:
            result = self.transactional_email.retry_failed(
                source=source, message_id=message_id
            )
        except ValueError as error:
            raise ServiceError(400, "INVALID_OUTBOX_ITEM", str(error)) from error
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_outbox_retry",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_outbox",
                    target_id=message_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"source": source, "retried": result["retried"]},
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def admin_email_enquiries(
        self,
        auth: dict[str, Any],
        *,
        identity: str = "",
        status: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        try:
            return self.email_inbox.list_enquiries(
                identity=identity, status=status, limit=limit, offset=offset
            )
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")

    def admin_email_enquiry(
        self, auth: dict[str, Any], enquiry_id: str
    ) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        try:
            return self.email_inbox.get_enquiry(enquiry_id)
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")

    def admin_reply_email_enquiry(
        self,
        auth: dict[str, Any],
        enquiry_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        body = self._support_text(payload, "body", min_length=1, max_length=10_000)
        try:
            result = self.email_inbox.reply_to_enquiry(
                enquiry_id, admin_user=actor, body=body
            )
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_enquiry_reply",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_enquiry",
                    target_id=enquiry_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def admin_update_email_enquiry(
        self,
        auth: dict[str, Any],
        enquiry_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if "status" not in payload and "assigned_to_user_id" not in payload:
            raise ServiceError(400, "INVALID_INPUT", "Provide a status or assignment update")
        try:
            result = self.email_inbox.update_enquiry(
                enquiry_id,
                status=payload.get("status") if "status" in payload else None,
                assigned_to_user_id=(
                    payload.get("assigned_to_user_id")
                    if "assigned_to_user_id" in payload
                    else UNSET
                ),
            )
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_enquiry_updated",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_enquiry",
                    target_id=enquiry_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": result.get("status")},
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def admin_email_attachment(
        self,
        auth: dict[str, Any],
        attachment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        try:
            result = self.email_inbox.get_attachment(attachment_id)
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.email_attachment_downloaded",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="email_attachment",
                    target_id=attachment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def customer_email_attachment(
        self,
        auth: dict[str, Any],
        attachment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            result = self.email_inbox.get_attachment(attachment_id)
        except EmailInboxError as error:
            self._raise_email_inbox(error)
            raise AssertionError("unreachable")
        ticket_id = result.get("ticket_id")
        connection = self._connection()
        try:
            owned = (
                connection.execute(
                    "SELECT 1 FROM support_tickets WHERE id = ? AND user_id = ?",
                    (ticket_id, user["id"]),
                ).fetchone()
                if ticket_id
                else None
            )
            if owned is None:
                raise ServiceError(404, "ATTACHMENT_NOT_FOUND", "Attachment not found")
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "support.attachment_downloaded",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=str(ticket_id),
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    def _admin_support_filters(
        self,
        *,
        status: str,
        category: str,
        date_from: str,
        date_to: str,
    ) -> tuple[list[str], list[Any]]:
        status = status.strip().upper()
        category = category.strip()
        if status and status not in SUPPORT_STATUSES:
            raise ServiceError(400, "INVALID_STATUS", "Choose a valid ticket status")
        if category and category not in SUPPORT_CATEGORIES and category != "beta_feedback":
            raise ServiceError(400, "INVALID_CATEGORY", "Choose a valid support category")
        where: list[str] = []
        params: list[Any] = []
        if status:
            where.append("t.status = ?")
            params.append(status)
        if category == "beta_feedback":
            where.append("t.category = ?")
            params.append("general_inquiry")
            placeholders = ", ".join("?" for _ in SUPPORT_FEEDBACK_SUBJECTS)
            where.append(f"t.subject IN ({placeholders})")
            params.extend(SUPPORT_FEEDBACK_SUBJECTS.values())
        elif category:
            where.append("t.category = ?")
            params.append(category)
        start = self._timestamp(date_from) if date_from.strip() else None
        end = self._timestamp(date_to) if date_to.strip() else None
        if date_from.strip() and start is None:
            raise ServiceError(400, "INVALID_DATE", "Start date is invalid")
        if date_to.strip() and end is None:
            raise ServiceError(400, "INVALID_DATE", "End date is invalid")
        if len(date_to.strip()) == 10 and end is not None:
            end += 86_400
        if start is not None:
            where.append("t.created_at >= ?")
            params.append(start)
        if end is not None:
            where.append("t.created_at < ?")
            params.append(end)
        if start is not None and end is not None and end < start:
            raise ServiceError(
                400, "INVALID_DATE_RANGE", "End date must follow start date"
            )
        return where, params

    def list_admin_support_tickets(
        self,
        auth: dict[str, Any],
        *,
        status: str = "",
        category: str = "",
        date_from: str = "",
        date_to: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        where, params = self._admin_support_filters(
            status=status,
            category=category,
            date_from=date_from,
            date_to=date_to,
        )
        clause = " AND ".join(where) if where else "1 = 1"
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        connection = self._connection()
        try:
            total = connection.execute(
                f"SELECT COUNT(*) FROM support_tickets t WHERE {clause}",
                params,
            ).fetchone()[0]
            rows = connection.execute(
                f"""
                SELECT t.*, d.name AS deployment_name,
                       d.status AS deployment_status,
                       u.email AS customer_email,
                       u.display_name AS customer_name,
                       a.display_name AS assigned_name,
                       (SELECT COUNT(*) FROM support_messages m
                        WHERE m.ticket_id = t.id) AS message_count
                FROM support_tickets t
                JOIN users u ON u.id = t.user_id
                LEFT JOIN deployments d ON d.id = t.deployment_id
                LEFT JOIN users a ON a.id = t.assigned_to_user_id
                WHERE {clause}
                ORDER BY t.admin_unread DESC, t.updated_at DESC, t.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        finally:
            connection.close()
        tickets = []
        for row in rows:
            ticket = self._support_ticket_base(row)
            ticket.update(
                {
                    "unread": bool(row["admin_unread"]),
                    "customer": {
                        "id": row["user_id"],
                        "email": row["customer_email"],
                        "display_name": row["customer_name"],
                    },
                    "assigned_to": (
                        {
                            "id": row["assigned_to_user_id"],
                            "display_name": row["assigned_name"],
                        }
                        if row["assigned_to_user_id"]
                        else None
                    ),
                }
            )
            tickets.append(ticket)
        return {
            "tickets": tickets,
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(tickets) < int(total),
            "categories": SUPPORT_CATEGORIES,
            "statuses": SUPPORT_STATUSES,
        }

    def get_admin_support_ticket(
        self, auth: dict[str, Any], ticket_id: str
    ) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                exists = connection.execute(
                    "SELECT 1 FROM support_tickets WHERE id = ?", (ticket_id,)
                ).fetchone()
                if exists is None:
                    raise ServiceError(
                        404, "TICKET_NOT_FOUND", "Support ticket not found"
                    )
                connection.execute(
                    "UPDATE support_tickets SET admin_unread = 0 WHERE id = ?",
                    (ticket_id,),
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=True
                )
        finally:
            connection.close()

    def admin_reply_support_ticket(
        self,
        auth: dict[str, Any],
        ticket_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, admin=True)
        body = self._support_text(
            payload, "body", min_length=1, max_length=10_000
        )
        now = self._now()
        connection = self._connection()
        email_queued = False
        try:
            with self.database.transaction(connection):
                ticket = connection.execute(
                    "SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)
                ).fetchone()
                if ticket is None:
                    raise ServiceError(
                        404, "TICKET_NOT_FOUND", "Support ticket not found"
                    )
                if ticket["status"] == "CLOSED":
                    raise ServiceError(
                        409,
                        "TICKET_CLOSED",
                        "Reopen the ticket before replying.",
                    )
                count = connection.execute(
                    "SELECT COUNT(*) FROM support_messages WHERE ticket_id = ?",
                    (ticket_id,),
                ).fetchone()[0]
                if int(count) >= SUPPORT_MESSAGE_LIMIT:
                    raise ServiceError(
                        409,
                        "TICKET_MESSAGE_LIMIT",
                        "This ticket has reached its message limit.",
                    )
                support_message_id = f"msg-{uuid.uuid4()}"
                connection.execute(
                    """
                    INSERT INTO support_messages(
                        id, ticket_id, author_user_id, author_role, body,
                        created_at
                    ) VALUES (?, ?, ?, 'admin', ?, ?)
                    """,
                    (support_message_id, ticket_id, user["id"], body, now),
                )
                connection.execute(
                    """
                    UPDATE support_tickets
                    SET status = 'WAITING_FOR_CUSTOMER',
                        customer_unread = customer_unread + 1,
                        admin_unread = 0, last_support_message_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, ticket_id),
                )
                try:
                    customer = connection.execute(
                        "SELECT id, email, display_name FROM users WHERE id = ?",
                        (ticket["user_id"],),
                    ).fetchone()
                    if customer is not None:
                        outbound_message_id = self.email_inbox.queue_ticket_reply(
                            connection,
                            ticket=ticket,
                            customer=customer,
                            admin_user=user,
                            body=body,
                            now=now,
                        )
                        email_queued = bool(outbound_message_id)
                        if outbound_message_id:
                            connection.execute(
                                "UPDATE support_messages SET message_id = ?, source = 'email' WHERE id = ?",
                                (outbound_message_id, support_message_id),
                            )
                except Exception:
                    email_queued = False
                self._audit(
                    connection,
                    "support.admin_reply",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=ticket_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
                detail = self._support_ticket_detail(
                    connection, ticket_id, admin_view=True
                )
                detail["email_queued"] = email_queued
                return detail
        finally:
            connection.close()

    def admin_update_support_ticket(
        self,
        auth: dict[str, Any],
        ticket_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, admin=True)
        has_status = "status" in payload
        has_assignment = "assigned_to_user_id" in payload
        if not has_status and not has_assignment:
            raise ServiceError(
                400, "INVALID_INPUT", "Provide a status or assignment update"
            )
        status = str(payload.get("status") or "").strip().upper()
        if has_status and status not in SUPPORT_STATUSES:
            raise ServiceError(400, "INVALID_STATUS", "Choose a valid ticket status")
        assigned = payload.get("assigned_to_user_id")
        if has_assignment and assigned not in {None, ""}:
            assigned = str(assigned)
        else:
            assigned = None
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                ticket = connection.execute(
                    "SELECT * FROM support_tickets WHERE id = ?", (ticket_id,)
                ).fetchone()
                if ticket is None:
                    raise ServiceError(
                        404, "TICKET_NOT_FOUND", "Support ticket not found"
                    )
                if has_assignment and assigned is not None:
                    assignee = connection.execute(
                        "SELECT 1 FROM users WHERE id = ? AND role = 'admin'",
                        (assigned,),
                    ).fetchone()
                    if assignee is None:
                        raise ServiceError(
                            400,
                            "INVALID_ASSIGNEE",
                            "Tickets may only be assigned to an administrator",
                        )
                updates = ["updated_at = ?"]
                params: list[Any] = [now]
                if has_status:
                    updates.append("status = ?")
                    params.append(status)
                    if status == "CLOSED":
                        updates.append("closed_at = ?")
                        updates.append("customer_unread = 0")
                        updates.append("admin_unread = 0")
                        params.append(now)
                    elif ticket["status"] == "CLOSED":
                        updates.append("closed_at = NULL")
                if has_assignment:
                    updates.append("assigned_to_user_id = ?")
                    params.append(assigned)
                params.append(ticket_id)
                connection.execute(
                    f"UPDATE support_tickets SET {', '.join(updates)} WHERE id = ?",
                    params,
                )
                self._audit(
                    connection,
                    "support.status_changed" if has_status else "support.assigned",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="support_ticket",
                    target_id=ticket_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "status": status if has_status else ticket["status"],
                        "assignment_changed": has_assignment,
                    },
                    now=now,
                )
                return self._support_ticket_detail(
                    connection, ticket_id, admin_view=True
                )
        finally:
            connection.close()

    def account_summary(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return {
            "user": auth["user"],
            "ssh_key_count": len(self.list_ssh_keys(auth)),
            "billing": self.billing_summary(auth),
        }

    def update_preferences(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        theme = str(payload.get("theme") or "").strip()
        if theme not in {"light", "dark"}:
            raise ServiceError(
                400,
                "INVALID_THEME",
                "Theme must be light or dark",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE users SET theme_preference = ?, updated_at = ? WHERE id = ?",
                    (theme, now, user["id"]),
                )
                self._audit(
                    connection,
                    "account.theme_updated",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="user",
                    target_id=user["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"theme_preference": theme},
                    now=now,
                )
        finally:
            connection.close()
        if isinstance(auth.get("user"), dict):
            auth["user"]["theme_preference"] = theme
        return {"theme_preference": theme, "updated_at": self._iso(now)}

    def account_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        """Back one first-class customer overview with authoritative data."""
        user = self._require_user(auth)
        instances = self.list_instances(auth)["instances"]
        billing = self.billing_summary(auth)
        activity = self.account_events(auth, limit=8)
        support = self.support_notifications(auth)
        active = [
            instance
            for instance in instances
            if instance["status"] in ACTIVE_INSTANCE_STATUSES
        ]
        compute_active = [
            instance
            for instance in instances
            if instance["status"]
            in {
                "PROVISIONING",
                "READY",
                "STOPPING",
                "STARTING",
                "TERMINATING",
                "INTERRUPTED",
            }
        ]
        running = [
            instance for instance in instances if instance["status"] == "READY"
        ]
        stopped = [
            instance
            for instance in instances
            if instance["status"] == "STOPPED"
        ]
        notifications: list[dict[str, str]] = []
        if user["role"] == "customer":
            reacceptance = self.legal.reacceptance_requirements(user["id"])
            if reacceptance["required"]:
                notifications.append(
                    {
                        "tone": "warning",
                        "title": "Updated legal documents require confirmation",
                        "message": (
                            "Review and accept the current Terms of Service and "
                            "Privacy Policy. Your historical acceptances remain "
                            "unchanged."
                        ),
                        "href": "/dashboard/legal",
                    }
                )
        if user["status"] == "SUSPENDED":
            notifications.append(
                {
                    "tone": "danger",
                    "title": "Account suspended",
                    "message": (
                        "Infrastructure actions are disabled until an "
                        "administrator restores the account."
                    ),
                    "href": "/dashboard/security",
                }
            )
        elif not user["can_deploy"]:
            notifications.append(
                {
                    "tone": "warning",
                    "title": "Approval required",
                    "message": (
                        "Deployment remains disabled until the account is "
                        "approved and the email address is verified."
                    ),
                    "href": "/dashboard/security",
                }
            )
        if stopped:
            notifications.append(
                {
                    "tone": "info",
                    "title": "Stopped workspaces retain files",
                    "message": (
                        f"{len(stopped)} stopped instance"
                        f"{'s retain' if len(stopped) != 1 else ' retains'} "
                        "encrypted storage without reserving a GPU. Only the "
                        "reserved SSD is billed; files stay accessible."
                    ),
                    "href": "/dashboard/instances",
                }
            )
        real_billing = billing.get("real") or {}
        real_available = float(
            real_billing.get("available_after_open_usage_usd") or 0
        )
        if real_available <= 0 and active:
            notifications.append(
                {
                    "tone": "danger",
                    "title": "Service credit exhausted",
                    "message": (
                        "Running workloads stop automatically, while their "
                        "encrypted files remain retained. Add credits or "
                        "terminate to release storage billing."
                    ),
                    "href": "/dashboard/billing",
                }
            )
        remaining = billing["estimated_remaining_seconds"]
        if real_billing.get("low_balance") and active:
            notifications.append(
                {
                    "tone": "warning",
                    "title": "Service credit is running low",
                    "message": (
                        "Add credits before the configured reserve is exhausted. "
                        "Running compute is stopped automatically at zero; "
                        "encrypted storage remains retained."
                    ),
                    "href": "/dashboard/billing",
                }
            )
        if support["unread_count"]:
            notifications.append(
                {
                    "tone": "info",
                    "title": "Support replied",
                    "message": (
                        f"{support['unread_count']} support ticket"
                        f"{'s have' if support['unread_count'] != 1 else ' has'} "
                        "a new reply."
                    ),
                    "href": (
                        support["items"][0]["href"]
                        if support.get("items")
                        else "/dashboard/support"
                    ),
                }
            )
        return {
            "generated_at": self._iso(self._now()),
            "summary": {
                "account_status": user["status"],
                "can_deploy": user["can_deploy"],
                "running_instances": len(running),
                "active_instances": len(active),
                "compute_active_instances": len(compute_active),
                "stopped_workspaces": len(stopped),
                "reserved_gpus": sum(
                    int(instance["gpu"]["count"])
                    for instance in compute_active
                ),
                "retained_storage_gb": sum(
                    int(instance["resources"]["storage_gb"])
                    for instance in stopped
                ),
                "balance_usd": billing["balance_usd"],
                "open_usage_usd": billing["open_usage_usd"],
                "available_after_open_usage_usd": billing[
                    "available_after_open_usage_usd"
                ],
                "current_spending_rate_usd": billing[
                    "current_spending_rate_usd"
                ],
                "estimated_remaining_seconds": remaining,
                "paid_balance_usd": real_billing.get("balance_usd", 0.0),
                "promotional_balance_usd": real_billing.get(
                    "promotional_balance_usd", 0.0
                ),
                "available_real_credit_usd": real_billing.get(
                    "available_after_open_usage_usd", 0.0
                ),
                "support_unread_count": support["unread_count"],
            },
            "recent_instances": instances[:5],
            "recent_activity": activity,
            "notifications": notifications,
        }

    def public_legal_documents(self) -> dict[str, Any]:
        return self.legal.public_catalog()

    def public_legal_document(
        self,
        language: str,
        slug: str,
        *,
        version: str | None = None,
    ) -> dict[str, Any]:
        try:
            return self.legal.public_document(
                language, slug, version=version
            )
        except LegalOperationsError as error:
            self._raise_legal(error)

    def accept_updated_legal_documents(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.legal.record_reacceptance(
                user["id"],
                payload,
                ip_hash=ip_hash,
                user_agent=user_agent,
            )
        except LegalOperationsError as error:
            self._raise_legal(error)

    def account_legal_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return self.legal.account_legal_overview(user["id"])

    def submit_consumer_withdrawal(
        self,
        payload: dict[str, Any],
        *,
        auth: dict[str, Any] | None = None,
        idempotency_key: str = "",
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        auth_user_id = auth["user"]["id"] if auth else None
        try:
            result = self.legal.submit_withdrawal(
                payload,
                auth_user_id=auth_user_id,
                idempotency_key=idempotency_key,
                ip_hash=ip_hash,
                user_agent=user_agent,
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        matched_user_id = result.pop("matched_user_id", None)
        if matched_user_id and not result.get("idempotent_replay"):
            connection = self._connection()
            try:
                user = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (matched_user_id,)
                ).fetchone()
                if user is not None:
                    receipt = result["receipt"]
                    with self.database.transaction(connection):
                        self._queue_account_notification(
                            connection,
                            user,
                            template="security_notification",
                            variables={
                                "title": "Withdrawal request received",
                                "message": (
                                    f"Coresome received withdrawal request "
                                    f"{receipt['receipt_reference']} for contract "
                                    f"{receipt['contract_reference']}. Keep this "
                                    "durable receipt reference."
                                ),
                            },
                            deduplication_key=f"withdrawal_receipt:{receipt['request_id']}",
                            now=self._now(),
                        )
            finally:
                connection.close()
        return result

    def create_account_closure_request(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.legal.create_closure_request(user["id"], payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def cancel_account_closure_request(
        self, auth: dict[str, Any], request_id: str
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.legal.cancel_closure_request(user["id"], request_id)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def create_privacy_request(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.legal.create_privacy_request(user["id"], payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def download_privacy_export(
        self, auth: dict[str, Any], artifact_id: str
    ) -> tuple[bytes, str]:
        user = self._require_user(auth)
        try:
            return self.legal.privacy_export_download(user["id"], artifact_id)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_legal_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_financial_admin(auth)
        return self.legal.admin_overview()

    def admin_review_consumer_withdrawal(
        self,
        auth: dict[str, Any],
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.admin_review_withdrawal(
                actor["id"], request_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_update_account_closure(
        self,
        auth: dict[str, Any],
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.admin_update_closure(
                actor["id"], request_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_update_privacy_request(
        self,
        auth: dict[str, Any],
        request_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.admin_update_privacy_request(
                actor["id"], request_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_create_legal_hold(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.admin_create_hold(actor["id"], payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_release_legal_hold(
        self,
        auth: dict[str, Any],
        hold_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.admin_release_hold(
                actor["id"], hold_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_create_compensation_case(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.create_compensation_case(actor["id"], payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_add_compensation_action(
        self,
        auth: dict[str, Any],
        case_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.add_compensation_action(
                actor["id"],
                case_id,
                payload,
                idempotency_key=idempotency_key,
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_review_compensation_action(
        self,
        auth: dict[str, Any],
        action_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.review_compensation_action(
                actor["id"], action_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_approve_compensation_case(
        self,
        auth: dict[str, Any],
        case_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.approve_compensation_case(
                actor["id"], case_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_execute_compensation_action(
        self,
        auth: dict[str, Any],
        action_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.execute_compensation_action(
                actor["id"], action_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_complete_compensation_case(
        self,
        auth: dict[str, Any],
        case_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.complete_compensation_case(
                actor["id"], case_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_reject_compensation_case(
        self,
        auth: dict[str, Any],
        case_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.reject_compensation_case(
                actor["id"], case_id, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_update_retention_policy(
        self,
        auth: dict[str, Any],
        data_class: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.update_retention_policy(
                actor["id"], data_class, payload
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_run_retention(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        dry_run = payload.get("dry_run") is not False
        requested = payload.get("data_classes")
        classes: set[str] | None = None
        if requested is not None:
            if not isinstance(requested, list):
                raise ServiceError(400, "INVALID_RETENTION_CLASSES", "data_classes must be a list")
            classes = {str(item).strip().upper() for item in requested if str(item).strip()}
        try:
            return self.legal.run_retention(
                actor_user_id=actor["id"],
                actor_role="admin",
                dry_run=dry_run,
                requested_classes=classes,
            )
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    def admin_update_vendor(
        self,
        auth: dict[str, Any],
        vendor_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.legal.update_vendor(actor["id"], vendor_id, payload)
        except LegalOperationsError as error:
            self._raise_legal(error)
        raise AssertionError("unreachable")

    @staticmethod
    def _timestamp(value: float | int | str | None) -> float | None:
        """Normalize legacy Unix seconds, Unix milliseconds and ISO values."""
        if value is None:
            return None
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            numeric = float(value)
            if not math.isfinite(numeric):
                return None
            return numeric / 1000 if abs(numeric) >= 1_000_000_000_000 else numeric
        if not isinstance(value, str):
            return None
        text = value.strip()
        if not text:
            return None
        try:
            numeric = float(text)
        except ValueError:
            numeric = None
        if numeric is not None:
            if not math.isfinite(numeric):
                return None
            return numeric / 1000 if abs(numeric) >= 1_000_000_000_000 else numeric
        normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).timestamp()

    @staticmethod
    def _iso(timestamp: float | int | str | None) -> str | None:
        parsed = CommercialService._timestamp(timestamp)
        if parsed is None:
            return None
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(parsed))

    def _pricing_snapshot(
        self,
        connection: sqlite3.Connection,
        model: str,
        nominal_vram_mb: int,
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM pricing WHERE model = ? AND active = 1", (model,)
        ).fetchone()
        if row is None:
            raise ServiceError(
                503, "PRICING_UNAVAILABLE", "Pricing is not configured for this GPU"
            )
        policy_row = self._standard_policy(connection)
        return snapshot_from_pricing_row(
            row,
            policy_row,
            now=self._now(),
            nominal_vram_mb=nominal_vram_mb,
        )

    @staticmethod
    def _usage_cost(
        pricing: dict[str, Any],
        *,
        billable_seconds: float,
        gpu_seconds: float,
        vcpus: int,
        memory_mb: int,
        disk_gb: int,
        charge_kind: str = "COMPUTE_RUNNING",
        gpu_count: int = 0,
    ) -> float:
        return interval_cost(
            pricing,
            charge_kind=charge_kind,
            seconds=max(0.0, billable_seconds),
            gpu_seconds=max(0.0, gpu_seconds),
            gpu_count=gpu_count,
            vcpus=vcpus,
            memory_mb=memory_mb,
            storage_gb=disk_gb,
        )

    @staticmethod
    def _upsert_usage_snapshot(
        connection: sqlite3.Connection,
        deployment: sqlite3.Row,
        *,
        snapshot_id: str,
        charge_kind: str,
        started_at: float,
        stopped_at: float | None,
        seconds: float,
        gpu_seconds: float,
        cost_usd: float,
        pricing: dict[str, Any],
        now: float,
    ) -> None:
        mixed_components = pricing.get("mixed_components") or []
        mixed_models = [
            str(item.get("model") or "")
            for item in mixed_components
            if item.get("gpu_uuid") and item.get("model")
        ]
        usage_gpu_models = (
            mixed_models
            if len(mixed_models) == int(deployment["gpu_count"])
            else [deployment["model"]] * int(deployment["gpu_count"])
        )
        connection.execute(
            """
            INSERT INTO usage_snapshots(
                usage_interval_id, deployment_id, user_id,
                started_at, stopped_at, billable_seconds,
                gpu_seconds, gpu_count, gpu_models_json, vcpus,
                memory_mb, disk_gb, cost_usd, updated_at,
                charge_kind, resource_rate_snapshot_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(usage_interval_id) DO UPDATE SET
                stopped_at = excluded.stopped_at,
                billable_seconds = excluded.billable_seconds,
                gpu_seconds = excluded.gpu_seconds,
                cost_usd = excluded.cost_usd,
                updated_at = excluded.updated_at,
                charge_kind = excluded.charge_kind,
                resource_rate_snapshot_json =
                    excluded.resource_rate_snapshot_json
            """,
            (
                snapshot_id,
                deployment["id"],
                deployment["user_id"],
                started_at,
                stopped_at,
                seconds,
                gpu_seconds,
                int(deployment["gpu_count"]),
                json.dumps(usage_gpu_models),
                int(deployment["vcpus"]),
                int(deployment["memory_mb"]),
                int(deployment["storage_gb"]),
                cost_usd,
                now,
                charge_kind,
                json.dumps(
                    {
                        "engine_version": pricing.get("engine_version"),
                        "pricing_version": pricing.get("pricing_version"),
                        "rates": pricing.get("rates") or {},
                    },
                    sort_keys=True,
                ),
            ),
        )

    def _bill_usage_snapshot(
        self,
        connection: sqlite3.Connection,
        deployment: sqlite3.Row,
        *,
        snapshot_id: str,
        charge_kind: str,
        stopped_at: float | None,
        cost_usd: float,
        gpu_seconds: float,
        now: float,
    ) -> None:
        if (
            str(deployment["funding_mode"])
            if "funding_mode" in deployment.keys()
            else ""
        ) != "REAL":
            return
        self.billing.record_real_usage(
            connection,
            deployment,
            snapshot_id=snapshot_id,
            charge_kind=charge_kind,
            cost_usd=cost_usd,
            now=now,
        )
        if stopped_at is not None:
            connection.execute(
                "UPDATE usage_snapshots SET billed = 1 WHERE usage_interval_id = ?",
                (snapshot_id,),
            )

    def _sync_usage_and_ledger(
        self,
        usage_payload: dict[str, Any] | None = None,
        overview: dict[str, Any] | None = None,
    ) -> None:
        requested_at = time.monotonic()
        if not self._usage_sync_lock.acquire(timeout=15):
            return
        try:
            # Coalesce the browser's concurrent billing-summary polls and the
            # background worker into one reconciliation. Waiting callers that
            # entered behind a successful cycle reuse its committed result
            # instead of queueing another database-wide writer transaction.
            if self._last_usage_sync_completed_at >= requested_at:
                return
            usage_payload = usage_payload or self.infra.usage()
            overview = overview or self._overview()
            intervals = usage_payload.get("intervals", [])
            by_instance: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for interval in intervals:
                by_instance[str(interval.get("instance_id") or "")].append(interval)
            live_by_id = {
                str(item.get("id") or ""): item
                for item in overview.get("instances", [])
            }
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    # Capture the ledger timestamp only after acquiring the
                    # serialized writer transaction so concurrent calls cannot
                    # produce out-of-order audit timestamps.
                    now = self._now()
                    deployments = connection.execute(
                        """
                        SELECT * FROM deployments d
                        WHERE d.infra_instance_id IS NOT NULL
                          AND d.funding_mode = 'REAL'
                          AND (
                              d.status NOT IN ('TERMINATED', 'FAILED')
                              OR EXISTS (
                                  SELECT 1 FROM usage_snapshots u
                                  WHERE u.deployment_id = d.id
                                    AND (u.billed = 0 OR u.stopped_at IS NULL)
                              )
                          )
                        """
                    ).fetchall()
                    for deployment in deployments:
                        pricing = normalize_snapshot(
                            json.loads(deployment["pricing_json"])
                        )
                        instance_intervals = sorted(
                            by_instance.get(deployment["infra_instance_id"], []),
                            key=lambda item: float(item.get("started_at") or 0),
                        )
                        live = live_by_id.get(deployment["infra_instance_id"] or "")
                        instance_status = str(
                            (live or {}).get("status") or deployment["status"]
                        )
                        terminated_at = self._timestamp(
                            (live or {}).get("terminated_at")
                            or deployment["terminated_at"]
                        )
                        is_terminated = (
                            instance_status == "TERMINATED"
                            or terminated_at is not None
                        )
                        if int(pricing.get("engine_version") or 1) < 3:
                            # Preserve grandfathered rental terms exactly: storage
                            # was embedded in the active interval and stopped time
                            # remained uncharged.
                            for interval in instance_intervals:
                                stopped = interval.get("stopped_at")
                                seconds = float(interval.get("billable_seconds") or 0)
                                gpu_seconds = float(
                                    interval.get("billable_gpu_seconds")
                                    or seconds * int(interval.get("gpu_count") or 0)
                                )
                                cost = self._usage_cost(
                                    pricing,
                                    billable_seconds=seconds,
                                    gpu_seconds=gpu_seconds,
                                    vcpus=int(interval.get("vcpus") or 0),
                                    memory_mb=int(interval.get("memory_mb") or 0),
                                    disk_gb=int(interval.get("disk_gb") or 0),
                                    charge_kind="COMPUTE_RUNNING",
                                    gpu_count=int(interval.get("gpu_count") or 0),
                                )
                                self._upsert_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=str(interval["id"]),
                                    charge_kind="COMPUTE_RUNNING",
                                    started_at=float(interval["started_at"]),
                                    stopped_at=stopped,
                                    seconds=seconds,
                                    gpu_seconds=gpu_seconds,
                                    cost_usd=cost,
                                    pricing=pricing,
                                    now=now,
                                )
                                self._bill_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=str(interval["id"]),
                                    charge_kind="COMPUTE_RUNNING",
                                    stopped_at=stopped,
                                    cost_usd=cost,
                                    gpu_seconds=gpu_seconds,
                                    now=now,
                                )
                            continue

                        if int(pricing.get("engine_version") or 1) >= 4:
                            # Engine v4 separates running compute, additional SSD
                            # while running, and full reserved SSD while stopped.
                            # No GPU or CPU/RAM charge exists in a stopped gap.
                            included_storage = int(deployment["gpu_count"]) * int(
                                pricing["standard_package"][
                                    "included_storage_gib_per_gpu"
                                ]
                            )
                            additional_storage = max(
                                0, int(deployment["storage_gb"]) - included_storage
                            )
                            for interval in instance_intervals:
                                stopped = interval.get("stopped_at")
                                seconds = float(interval.get("billable_seconds") or 0)
                                gpu_seconds = float(
                                    interval.get("billable_gpu_seconds")
                                    or seconds * int(interval.get("gpu_count") or 0)
                                )
                                compute_cost = interval_cost(
                                    pricing,
                                    charge_kind="COMPUTE_RUNNING",
                                    seconds=seconds,
                                    gpu_seconds=gpu_seconds,
                                    gpu_count=int(deployment["gpu_count"]),
                                    vcpus=int(deployment["vcpus"]),
                                    memory_mb=int(deployment["memory_mb"]),
                                    storage_gb=int(deployment["storage_gb"]),
                                )
                                compute_id = f"compute:{interval['id']}"
                                self._upsert_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=compute_id,
                                    charge_kind="COMPUTE_RUNNING",
                                    started_at=float(interval["started_at"]),
                                    stopped_at=stopped,
                                    seconds=seconds,
                                    gpu_seconds=gpu_seconds,
                                    cost_usd=compute_cost,
                                    pricing=pricing,
                                    now=now,
                                )
                                self._bill_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=compute_id,
                                    charge_kind="COMPUTE_RUNNING",
                                    stopped_at=stopped,
                                    cost_usd=compute_cost,
                                    gpu_seconds=gpu_seconds,
                                    now=now,
                                )
                                if additional_storage > 0:
                                    running_storage_cost = interval_cost(
                                        pricing,
                                        charge_kind="STORAGE",
                                        seconds=seconds,
                                        gpu_seconds=0,
                                        gpu_count=int(deployment["gpu_count"]),
                                        vcpus=int(deployment["vcpus"]),
                                        memory_mb=int(deployment["memory_mb"]),
                                        storage_gb=int(deployment["storage_gb"]),
                                    )
                                    running_storage_id = (
                                        f"running-storage:{interval['id']}"
                                    )
                                    self._upsert_usage_snapshot(
                                        connection,
                                        deployment,
                                        snapshot_id=running_storage_id,
                                        charge_kind="STORAGE",
                                        started_at=float(interval["started_at"]),
                                        stopped_at=stopped,
                                        seconds=seconds,
                                        gpu_seconds=0,
                                        cost_usd=running_storage_cost,
                                        pricing=pricing,
                                        now=now,
                                    )
                                    self._bill_usage_snapshot(
                                        connection,
                                        deployment,
                                        snapshot_id=running_storage_id,
                                        charge_kind="STORAGE",
                                        stopped_at=stopped,
                                        cost_usd=running_storage_cost,
                                        gpu_seconds=0,
                                        now=now,
                                    )

                            if int(pricing["engine_version"]) >= INCLUDED_RESOURCES_ENGINE_VERSION:
                                continue

                            for interval in instance_intervals:
                                gap_start = interval.get("stopped_at")
                                if gap_start is None:
                                    continue
                                gap_start = float(gap_start)
                                next_interval = next(
                                    (
                                        candidate
                                        for candidate in instance_intervals
                                        if float(candidate["started_at"])
                                        > gap_start
                                    ),
                                    None,
                                )
                                if next_interval is not None:
                                    gap_end = float(next_interval["started_at"])
                                    gap_stopped_at: float | None = gap_end
                                elif is_terminated:
                                    gap_end = max(gap_start, terminated_at or gap_start)
                                    gap_stopped_at = gap_end
                                else:
                                    gap_end = now
                                    gap_stopped_at = None
                                if gap_end <= gap_start and (
                                    next_interval is not None or not is_terminated
                                ):
                                    continue
                                gap_seconds = gap_end - gap_start
                                stopped_storage_cost = interval_cost(
                                    pricing,
                                    charge_kind="STOPPED_STORAGE",
                                    seconds=gap_seconds,
                                    gpu_seconds=0,
                                    gpu_count=int(deployment["gpu_count"]),
                                    vcpus=int(deployment["vcpus"]),
                                    memory_mb=int(deployment["memory_mb"]),
                                    storage_gb=int(deployment["storage_gb"]),
                                )
                                stopped_storage_id = (
                                    f"stopped-storage:{interval['id']}"
                                )
                                self._upsert_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=stopped_storage_id,
                                    charge_kind="STOPPED_STORAGE",
                                    started_at=gap_start,
                                    stopped_at=gap_stopped_at,
                                    seconds=gap_seconds,
                                    gpu_seconds=0,
                                    cost_usd=stopped_storage_cost,
                                    pricing=pricing,
                                    now=now,
                                )
                                self._bill_usage_snapshot(
                                    connection,
                                    deployment,
                                    snapshot_id=stopped_storage_id,
                                    charge_kind="STOPPED_STORAGE",
                                    stopped_at=gap_stopped_at,
                                    cost_usd=stopped_storage_cost,
                                    gpu_seconds=0,
                                    now=now,
                                )
                            continue

                        for interval in instance_intervals:
                            stopped = interval.get("stopped_at")
                            seconds = float(interval.get("billable_seconds") or 0)
                            gpu_seconds = float(
                                interval.get("billable_gpu_seconds")
                                or seconds * int(interval.get("gpu_count") or 0)
                            )
                            cost = interval_cost(
                                pricing,
                                charge_kind="COMPUTE_RUNNING",
                                seconds=seconds,
                                gpu_seconds=gpu_seconds,
                                gpu_count=int(deployment["gpu_count"]),
                                vcpus=int(deployment["vcpus"]),
                                memory_mb=int(deployment["memory_mb"]),
                                storage_gb=int(deployment["storage_gb"]),
                            )
                            snapshot_id = f"compute:{interval['id']}"
                            self._upsert_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=snapshot_id,
                                charge_kind="COMPUTE_RUNNING",
                                started_at=float(interval["started_at"]),
                                stopped_at=stopped,
                                seconds=seconds,
                                gpu_seconds=gpu_seconds,
                                cost_usd=cost,
                                pricing=pricing,
                                now=now,
                            )
                            self._bill_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=snapshot_id,
                                charge_kind="COMPUTE_RUNNING",
                                stopped_at=stopped,
                                cost_usd=cost,
                                gpu_seconds=gpu_seconds,
                                now=now,
                            )

                        if not instance_intervals:
                            continue
                        first_ready = float(instance_intervals[0]["started_at"])
                        included_storage = int(deployment["gpu_count"]) * int(
                            pricing["standard_package"][
                                "included_storage_gib_per_gpu"
                            ]
                        )
                        additional_storage = max(
                            0, int(deployment["storage_gb"]) - included_storage
                        )
                        if additional_storage > 0:
                            storage_end = terminated_at if is_terminated else now
                            storage_stopped_at = (
                                terminated_at if is_terminated else None
                            )
                            storage_seconds = max(0.0, storage_end - first_ready)
                            storage_cost = interval_cost(
                                pricing,
                                charge_kind="STORAGE",
                                seconds=storage_seconds,
                                gpu_seconds=0,
                                gpu_count=int(deployment["gpu_count"]),
                                vcpus=int(deployment["vcpus"]),
                                memory_mb=int(deployment["memory_mb"]),
                                storage_gb=int(deployment["storage_gb"]),
                            )
                            storage_id = f"storage:{deployment['id']}"
                            self._upsert_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=storage_id,
                                charge_kind="STORAGE",
                                started_at=first_ready,
                                stopped_at=storage_stopped_at,
                                seconds=storage_seconds,
                                gpu_seconds=0,
                                cost_usd=storage_cost,
                                pricing=pricing,
                                now=now,
                            )
                            self._bill_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=storage_id,
                                charge_kind="STORAGE",
                                stopped_at=storage_stopped_at,
                                cost_usd=storage_cost,
                                gpu_seconds=0,
                                now=now,
                            )

                        for index, interval in enumerate(instance_intervals):
                            gap_start = interval.get("stopped_at")
                            if gap_start is None:
                                continue
                            gap_start = float(gap_start)
                            next_interval = (
                                instance_intervals[index + 1]
                                if index + 1 < len(instance_intervals)
                                else None
                            )
                            if next_interval is not None:
                                gap_end = float(next_interval["started_at"])
                                gap_stopped_at = gap_end
                            elif is_terminated:
                                gap_end = max(gap_start, terminated_at or gap_start)
                                gap_stopped_at = gap_end
                            elif instance_status in {
                                "STOPPING",
                                "STOPPED",
                                "STARTING",
                            }:
                                gap_end = now
                                gap_stopped_at = None
                            else:
                                continue
                            if gap_end <= gap_start and (
                                next_interval is not None or not is_terminated
                            ):
                                continue
                            gap_seconds = gap_end - gap_start
                            gap_cost = interval_cost(
                                pricing,
                                charge_kind="STOPPED_RESERVATION",
                                seconds=gap_seconds,
                                gpu_seconds=gap_seconds
                                * int(deployment["gpu_count"]),
                                gpu_count=int(deployment["gpu_count"]),
                                vcpus=int(deployment["vcpus"]),
                                memory_mb=int(deployment["memory_mb"]),
                                storage_gb=int(deployment["storage_gb"]),
                            )
                            gap_id = f"stopped:{interval['id']}"
                            self._upsert_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=gap_id,
                                charge_kind="STOPPED_RESERVATION",
                                started_at=gap_start,
                                stopped_at=gap_stopped_at,
                                seconds=gap_seconds,
                                gpu_seconds=gap_seconds
                                * int(deployment["gpu_count"]),
                                cost_usd=gap_cost,
                                pricing=pricing,
                                now=now,
                            )
                            self._bill_usage_snapshot(
                                connection,
                                deployment,
                                snapshot_id=gap_id,
                                charge_kind="STOPPED_RESERVATION",
                                stopped_at=gap_stopped_at,
                                cost_usd=gap_cost,
                                gpu_seconds=gap_seconds
                                * int(deployment["gpu_count"]),
                                now=now,
                            )
            finally:
                connection.close()
            self._last_usage_sync_completed_at = time.monotonic()
        finally:
            self._usage_sync_lock.release()

    def _deployment_cost(
        self, connection: sqlite3.Connection, deployment_id: str
    ) -> float:
        row = connection.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_snapshots WHERE deployment_id = ?",
            (deployment_id,),
        ).fetchone()
        return round(float(row[0] or 0), 6)

    @staticmethod
    def _workspace_tool_allowed(
        capabilities_json: str,
        tool: str,
        *,
        application_kind: str = "",
    ) -> bool:
        capabilities = {
            str(item) for item in json.loads(capabilities_json or "[]")
        }
        if tool == "terminal":
            return "ssh" in capabilities or "python" in capabilities
        if tool == "files":
            return "python" in capabilities
        if tool == "jupyter":
            return "jupyterlab" in capabilities
        if tool == "application":
            return bool(
                application_kind in {"comfyui", "ollama", "audio", "training"}
                and "application-proxy" in capabilities
            )
        return False

    @staticmethod
    def _application_kind_for_template(template_id: str) -> str:
        if template_id in {"comfyui-image", "comfyui-video"}:
            return "comfyui"
        if template_id == "ollama":
            return "ollama"
        if template_id == "audio-transcribe":
            return "audio"
        if template_id == "pytorch-finetune":
            return "training"
        return ""

    @staticmethod
    def _workspace_revocation_where(
        *,
        user_id: str | None = None,
        session_hash: str | None = None,
        deployment_id: str | None = None,
        exclude_tool: str | None = None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        values: list[Any] = []
        if user_id:
            clauses.append("user_id = ?")
            values.append(user_id)
        if session_hash:
            clauses.append("session_hash = ?")
            values.append(session_hash)
        if deployment_id:
            clauses.append("deployment_id = ?")
            values.append(deployment_id)
        if exclude_tool:
            clauses.append("tool != ?")
            values.append(exclude_tool)
        if not clauses:
            raise ValueError("workspace revocation scope is required")
        return " AND ".join(clauses), values

    def _revoke_workspace_rows(
        self,
        connection: sqlite3.Connection,
        *,
        reason: str,
        user_id: str | None = None,
        session_hash: str | None = None,
        deployment_id: str | None = None,
        now: float | None = None,
        exclude_tool: str | None = None,
    ) -> list[str]:
        where, values = self._workspace_revocation_where(
            user_id=user_id,
            session_hash=session_hash,
            deployment_id=deployment_id,
            exclude_tool=exclude_tool,
        )
        rows = connection.execute(
            f"""
            SELECT id FROM workspace_sessions
            WHERE {where} AND state = 'ACTIVE'
            """,
            values,
        ).fetchall()
        ids = [str(row["id"]) for row in rows]
        if ids:
            timestamp = now or self._now()
            connection.execute(
                f"""
                UPDATE workspace_sessions
                SET state = 'REVOKED', revoked_at = ?, revoke_reason = ?
                WHERE {where} AND state = 'ACTIVE'
                """,
                [timestamp, reason[:200], *values],
            )
        return ids

    def _notify_gateway_revocation(
        self,
        *,
        reason: str,
        user_id: str | None = None,
        session_hash: str | None = None,
        deployment_id: str | None = None,
    ) -> None:
        if self.gateway is None:
            return
        try:
            self.gateway.revoke_scope(
                user_id=user_id,
                session_hash=session_hash,
                deployment_id=deployment_id,
                reason=reason,
            )
        except GatewayError:
            # Authorization polling remains fail-closed even if this push is
            # temporarily unavailable.
            pass

    def create_workspace_grant(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        payload: dict[str, Any],
        *,
        browser_origin: str = "",
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        tool = str(payload.get("tool") or "").strip()
        if tool not in {"terminal", "files", "jupyter", "application"}:
            raise ServiceError(
                400, "INVALID_WORKSPACE_TOOL", "Choose a supported browser tool"
            )
        if self.gateway is None:
            raise ServiceError(
                503,
                "WORKSPACE_GATEWAY_UNAVAILABLE",
                "The browser workspace gateway is not configured",
            )
        row, live = self._live_owned_deployment(auth, deployment_id)
        application_kind = (
            self._application_kind_for_template(str(row["template_id"]))
            if tool == "application"
            else ""
        )
        status = str((live or {}).get("status") or row["status"])
        pricing = normalize_snapshot(json.loads(row["pricing_json"]))
        storage_only_files = bool(
            status == "STOPPED"
            and tool == "files"
            and int(pricing.get("engine_version") or 1) >= 4
            and not pricing.get("policy", {}).get(
                "gpu_rental_charged_while_stopped", True
            )
        )
        if status != "READY" and not storage_only_files:
            raise ServiceError(
                409,
                "INSTANCE_NOT_READY",
                "Only File Manager is available while compute is stopped; "
                "start the instance for terminal or application access",
            )
        if not self._workspace_tool_allowed(
            row["capabilities_json"],
            tool,
            application_kind=application_kind,
        ):
            raise ServiceError(
                409,
                "WORKSPACE_TOOL_UNAVAILABLE",
                "This template does not provide that browser tool",
            )
        if not row["infra_instance_id"]:
            raise ServiceError(
                409,
                "INSTANCE_NOT_PROVISIONED",
                "The deployment has no running infrastructure identity",
            )
        grant_origin: str | None = None
        origin_map = self.config.get("workspace_origin_map") or {}
        if origin_map:
            browser_origin = browser_origin.rstrip("/")
            mapped = origin_map.get(browser_origin)
            if not isinstance(mapped, dict):
                raise ServiceError(
                    403,
                    "INVALID_ORIGIN",
                    "This browser origin is not configured for workspace access",
                )
            grant_origin = mapped.get(tool)
            if not grant_origin and tool == "application":
                grant_origin = mapped.get("jupyter")
            if not grant_origin:
                if tool == "jupyter":
                    message = (
                        "JupyterLab external access requires a separately "
                        "isolated browser origin."
                    )
                else:
                    message = "This browser origin does not expose that workspace tool."
                raise ServiceError(
                    409,
                    "WORKSPACE_ORIGIN_UNAVAILABLE",
                    message,
                )
        now = self._now()
        connection = self._connection()
        try:
            session_row = connection.execute(
                "SELECT expires_at FROM sessions WHERE token_hash = ?",
                (auth["session_hash"],),
            ).fetchone()
            if session_row is None:
                raise ServiceError(401, "AUTH_REQUIRED", "Sign in to continue")
            lifetime = max(
                300,
                min(
                    int(self.config.get("workspace_session_max_s", 28_800)),
                    28_800,
                ),
            )
            expires_at = min(
                now + lifetime, float(session_row["expires_at"])
            )
            authorization_id = f"ws-{uuid.uuid4()}"
            stored_tool = "jupyter" if tool == "application" else tool
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO workspace_sessions(
                        id, user_id, session_hash, deployment_id, tool,
                        application_kind, state, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (
                        authorization_id,
                        user["id"],
                        auth["session_hash"],
                        deployment_id,
                        stored_tool,
                        application_kind or None,
                        now,
                        expires_at,
                    ),
                )
                self._audit(
                    connection,
                    "workspace.grant_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "authorization_id": authorization_id,
                        "tool": tool,
                    },
                    now=now,
                )
        finally:
            connection.close()
        try:
            grant_payload = {
                "authorization_id": authorization_id,
                "user_id": user["id"],
                "session_hash": auth["session_hash"],
                "deployment_id": deployment_id,
                "infra_instance_id": row["infra_instance_id"],
                "workspace_path_id": row["workspace_path_id"],
                "tool": stored_tool,
                "expires_at": expires_at,
            }
            if application_kind:
                grant_payload["application_kind"] = application_kind
            theme_preference = str(user.get("theme_preference") or "dark")
            grant_payload["theme_preference"] = (
                theme_preference
                if theme_preference in {"light", "dark"}
                else "dark"
            )
            if grant_origin:
                grant_payload["grant_origin"] = grant_origin
            grant = self.gateway.create_grant(grant_payload)
        except GatewayError as error:
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE workspace_sessions
                        SET state = 'REVOKED', revoked_at = ?,
                            revoke_reason = 'gateway_grant_failed'
                        WHERE id = ? AND state = 'ACTIVE'
                        """,
                        (self._now(), authorization_id),
                    )
            finally:
                connection.close()
            raise ServiceError(
                503,
                "WORKSPACE_GATEWAY_UNAVAILABLE",
                str(error),
            ) from error
        connect_url = str(grant.get("url") or "")
        if not connect_url.startswith(("https://", "http://")):
            raise ServiceError(
                502,
                "WORKSPACE_GATEWAY_INVALID",
                "The browser workspace gateway returned an invalid launch URL",
            )
        return {
            "deployment_id": deployment_id,
            "tool": tool,
            "connect_url": connect_url,
            "expires_at": grant.get("expires_at"),
            "single_use": True,
        }

    def revoke_workspace_tool(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        tool: str,
        *,
        reason: str = "workspace_panel_closed",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        if tool not in {"terminal", "files", "application"}:
            raise ServiceError(
                400, "INVALID_WORKSPACE_TOOL", "Choose a supported browser tool"
            )
        row, _live = self._live_owned_deployment(auth, deployment_id)
        stored_tool = "jupyter" if tool == "application" else tool
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT id FROM workspace_sessions
                    WHERE deployment_id = ? AND user_id = ? AND tool = ?
                      AND state = 'ACTIVE'
                    """,
                    (deployment_id, user["id"], stored_tool),
                ).fetchall()
                authorization_ids = [str(item["id"]) for item in rows]
                if authorization_ids:
                    connection.execute(
                        """
                        UPDATE workspace_sessions
                        SET state = 'REVOKED', revoked_at = ?,
                            revoke_reason = ?
                        WHERE deployment_id = ? AND user_id = ? AND tool = ?
                          AND state = 'ACTIVE'
                        """,
                        (now, reason[:200], deployment_id, user["id"], stored_tool),
                    )
                self._audit(
                    connection,
                    "workspace.tool_revoked",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    detail={"tool": tool, "reason": reason},
                    now=now,
                )
        finally:
            connection.close()
        if authorization_ids and self.gateway is not None:
            try:
                self.gateway.revoke_authorizations(
                    authorization_ids, reason=reason
                )
            except GatewayError:
                pass
        return {
            "deployment_id": deployment_id,
            "tool": tool,
            "revoked": len(authorization_ids),
        }

    def _creator_budget(
        self, connection: sqlite3.Connection, user_id: str, deployment_id: str, seconds: Any,
    ) -> dict[str, Any]:
        if seconds is not None and (type(seconds) is not int or not 0 <= seconds <= 100_000):
            raise ServiceError(400, "INVALID_INPUT", "Invalid generation duration")
        deployments = connection.execute(
            """
            SELECT * FROM deployments WHERE user_id = ? AND funding_mode = 'REAL'
              AND status IN ('READY', 'STOPPING', 'STOPPED', 'STARTING', 'INTERRUPTED')
            """,
            (user_id,),
        ).fetchall()
        hourly = None
        current = Decimal(0)
        for deployment in deployments:
            quote = self._deployment_quote(deployment)
            rate = self._current_deployment_rates(quote, deployment["status"])
            current += Decimal(str(rate["per_hour_usd"]))
            if deployment["id"] == deployment_id:
                hourly = Decimal(str(quote["totals"]["per_hour_usd"]))
        row = connection.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM usage_snapshots WHERE user_id = ? AND stopped_at IS NULL",
            (user_id,),
        ).fetchone()
        available = max(Decimal(0), self._available_funding_balance(connection, user_id) - Decimal(str(row[0])))
        current_interval = connection.execute(
            "SELECT started_at FROM usage_snapshots WHERE deployment_id = ? AND user_id = ? "
            "AND stopped_at IS NULL AND gpu_count > 0 ORDER BY started_at DESC LIMIT 1",
            (deployment_id, user_id),
        ).fetchone()
        elapsed = max(0, self._now() - self._timestamp(current_interval[0])) if current_interval else None
        return {
            "ready_seconds": elapsed,
            "ready_estimate_usd": round(float(hourly * Decimal(str(elapsed)) / 3600), 8)
            if hourly is not None and elapsed is not None else None,
            "instance_hourly_usd": float(hourly) if hourly is not None else None,
            "account_hourly_usd": float(current),
            "available_credit_usd": float(available),
            "estimated_cost_usd": round(float(hourly * seconds / 3600), 8)
            if hourly is not None and seconds is not None else None,
            "estimated_remaining_seconds": round(float(available * 3600 / current)) if current > 0 else None,
            "sampled_at": self._now(),
        }

    def authorize_workspace_session(
        self, authorization_id: str, *, creator_budget: bool = False, seconds: Any = None,
    ) -> dict[str, Any]:
        now = self._now()
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT
                    w.id, w.user_id, w.session_hash, w.deployment_id,
                    w.tool, w.application_kind, w.state, w.expires_at,
                    u.role, u.status AS user_status,
                    u.email_verified,
                    s.revoked_at AS session_revoked_at,
                    s.expires_at AS session_expires_at,
                    d.infra_instance_id, d.workspace_path_id, d.name AS deployment_name,
                    d.status AS deployment_status,
                    d.capabilities_json, d.template_id, d.pricing_json, d.qualification_json
                FROM workspace_sessions w
                JOIN users u ON u.id = w.user_id
                JOIN sessions s ON s.token_hash = w.session_hash
                JOIN deployments d ON d.id = w.deployment_id
                WHERE w.id = ?
                """,
                (authorization_id,),
            ).fetchone()
            if row is None:
                return {"active": False, "reason": "unknown_session"}
            reason: str | None = None
            if row["state"] == "ACTIVE" and float(row["expires_at"]) <= now:
                connection.execute(
                    """
                    UPDATE workspace_sessions
                    SET state = 'EXPIRED', revoked_at = ?,
                        revoke_reason = 'expired'
                    WHERE id = ? AND state = 'ACTIVE'
                    """,
                    (now, authorization_id),
                )
                return {"active": False, "reason": "expired"}
            if row["state"] != "ACTIVE":
                reason = row["state"].lower()
            elif row["session_revoked_at"] is not None:
                reason = "login_revoked"
            elif float(row["session_expires_at"]) <= now:
                reason = "login_expired"
            elif (
                row["user_status"] != "APPROVED"
                and row["role"] != "admin"
            ) or not bool(row["email_verified"]):
                reason = "account_not_approved"
            elif row["deployment_status"] != "READY":
                pricing = normalize_snapshot(
                    json.loads(row["pricing_json"] or "{}")
                )
                storage_only_files = bool(
                    row["deployment_status"] == "STOPPED"
                    and row["tool"] == "files"
                    and int(pricing.get("engine_version") or 1) >= 4
                    and not pricing.get("policy", {}).get(
                        "gpu_rental_charged_while_stopped", True
                    )
                )
                if not storage_only_files:
                    reason = "instance_not_ready"
            elif not row["infra_instance_id"]:
                reason = "instance_not_provisioned"
            elif not self._live_instance_ready(
                str(row["infra_instance_id"])
            ) and not (
                row["deployment_status"] == "STOPPED"
                and row["tool"] == "files"
                and int(
                    normalize_snapshot(
                        json.loads(row["pricing_json"] or "{}")
                    ).get("engine_version")
                    or 1
                )
                >= 4
            ):
                reason = "instance_not_ready"
            elif row["application_kind"]:
                expected_kind = self._application_kind_for_template(
                    str(row["template_id"])
                )
                if (
                    row["tool"] != "jupyter"
                    or row["application_kind"] != expected_kind
                    or not self._workspace_tool_allowed(
                        row["capabilities_json"],
                        "application",
                        application_kind=expected_kind,
                    )
                ):
                    reason = "tool_unavailable"
            elif not self._workspace_tool_allowed(
                row["capabilities_json"], row["tool"]
            ):
                reason = "tool_unavailable"
            if reason:
                return {"active": False, "reason": reason}
            response = {
                "active": True,
                "authorization_id": row["id"],
                "user_id": row["user_id"],
                "session_hash": row["session_hash"],
                "deployment_id": row["deployment_id"],
                "infra_instance_id": row["infra_instance_id"],
                "workspace_path_id": row["workspace_path_id"],
                "deployment_name": row["deployment_name"],
                "tool": row["tool"],
                "application_kind": row["application_kind"],
                "expires_at": row["expires_at"],
            }
            if (row["template_id"] == "comfyui-image" and row["application_kind"] == "comfyui"
                    and image_access(self.config, row["user_id"])
                    and self.config["image_studio"].get("signed_projects") is True
                    and (self.config.get("creator_portability") or {}).get("enabled") is True):
                grant = json.loads(row["qualification_json"] or "{}")
                if (grant.get("image_studio") in (self.config["image_studio"]["release"], "image-28.1")
                        and "portable" in grant.get("image_features", [])):
                    response["image_portability"] = True
            if creator_budget and row["template_id"] in {"comfyui-video", "comfyui-image"} and row["application_kind"] == "comfyui":
                response["creator_budget"] = self._creator_budget(
                    connection, row["user_id"], row["deployment_id"], seconds,
                )
            return response
        finally:
            connection.close()

    def _live_instance_ready(self, infra_instance_id: str, *, use_cache: bool = True) -> bool:
        now = time.monotonic()
        with self._workspace_live_lock:
            cached = self._workspace_live_cache.get(infra_instance_id)
            if use_cache and cached and cached[0] > now:
                return cached[1]
        try:
            live = self.infra.instance(infra_instance_id)
            ready = str(live.get("status") or "") == "READY"
        except InfraError:
            ready = False
        with self._workspace_live_lock:
            self._workspace_live_cache[infra_instance_id] = (
                now + 2.0,
                ready,
            )
        return ready

    @staticmethod
    def _deployment_quote(row: sqlite3.Row) -> dict[str, Any]:
        pricing = normalize_snapshot(json.loads(row["pricing_json"]))
        if int(pricing.get("engine_version") or 1) >= 3:
            return quote_snapshot(
                pricing,
                gpu_count=row["gpu_count"],
                storage_gb=row["storage_gb"],
                vcpus=row["vcpus"],
                memory_mb=row["memory_mb"],
                gpu_hour_override_usd=pricing.get(
                    "mixed_rate_total_gpu_hour_usd"
                ),
            )
        return legacy_quote_snapshot(
            pricing,
            gpu_count=row["gpu_count"],
            vcpus=row["vcpus"],
            memory_mb=row["memory_mb"],
            storage_gb=row["storage_gb"],
        )

    @staticmethod
    def _current_deployment_rates(quote: dict[str, Any], status: str) -> dict[str, float]:
        if status == "STOPPED" or (
            quote["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION
            and status not in {"READY", "STOPPING"}
        ):
            return quote["stopped_totals"]
        return quote["totals"]

    @staticmethod
    def _deployment_gpu_summary(
        row: sqlite3.Row,
        live: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Return exact allocated models without exposing internal GPU UUIDs."""
        live = live or {}
        pricing = normalize_snapshot(
            json.loads(row["pricing_json"] or "{}")
        )
        components = pricing.get("mixed_components") or []
        component_map = {
            str(item.get("gpu_uuid") or ""): item
            for item in components
            if item.get("gpu_uuid") and item.get("model")
        }
        stored_uuids = [
            str(item)
            for item in json.loads(row["gpu_uuids_json"] or "[]")
            if item
        ]
        live_gpus = {
            str(item.get("gpu_uuid") or ""): item
            for item in (live.get("gpus") or [])
            if item.get("gpu_uuid")
        }
        nominal_vram_mb = (
            int(
                (pricing.get("standard_package") or {}).get(
                    "nominal_vram_gib_per_gpu"
                )
                or 0
            )
            * 1024
        )
        allocation: list[dict[str, Any]] = []
        if len(live_gpus) >= int(row["gpu_count"] or 0):
            for live_gpu in list(live_gpus.values())[: int(row["gpu_count"] or 0)]:
                allocation.append(
                    {
                        "model": str(live_gpu.get("model") or row["model"]),
                        "vram_per_gpu_mb": int(
                            live_gpu.get("vram_mb") or nominal_vram_mb or 0
                        ),
                    }
                )
        elif stored_uuids or component_map:
            ordered_uuids = list(stored_uuids)
            for component_uuid in component_map:
                if component_uuid not in ordered_uuids:
                    ordered_uuids.append(component_uuid)
            for gpu_uuid in ordered_uuids[: int(row["gpu_count"] or 0)]:
                component = component_map.get(gpu_uuid) or {}
                live_gpu = live_gpus.get(gpu_uuid) or {}
                model = str(
                    component.get("model")
                    or live_gpu.get("model")
                    or row["model"]
                )
                vram_mb = int(
                    live_gpu.get("vram_mb")
                    or nominal_vram_mb
                    or 0
                )
                allocation.append(
                    {
                        "model": model,
                        "vram_per_gpu_mb": vram_mb,
                    }
                )
        if not allocation:
            allocation = [
                {
                    "model": str(row["model"]),
                    "vram_per_gpu_mb": nominal_vram_mb,
                }
                for _ in range(int(row["gpu_count"] or 0))
            ]

        grouped: dict[str, dict[str, Any]] = {}
        for item in allocation:
            model = str(item["model"])
            group = grouped.setdefault(
                model,
                {
                    "model": model,
                    "count": 0,
                    "vram_per_gpu_mb": 0,
                },
            )
            group["count"] += 1
            group["vram_per_gpu_mb"] = max(
                int(group["vram_per_gpu_mb"]),
                int(item.get("vram_per_gpu_mb") or 0),
            )
        models = list(grouped.values())
        vram_per_gpu_mb = max(
            (int(item.get("vram_per_gpu_mb") or 0) for item in allocation),
            default=0,
        )
        aggregate_vram_mb = sum(
            int(item.get("vram_per_gpu_mb") or 0) for item in allocation
        )
        return {
            "model": models[0]["model"] if len(models) == 1 else row["model"],
            "models": models,
            "count": int(row["gpu_count"] or 0),
            "vram_per_gpu_mb": vram_per_gpu_mb,
            "aggregate_vram_mb": aggregate_vram_mb,
        }

    def _deployment_public(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        live: dict[str, Any] | None = None,
        *,
        include_events: bool = False,
    ) -> dict[str, Any]:
        live = live or {}
        status = row["status"]
        if live.get("status"):
            status = live["status"]
        active_restart = connection.execute(
            """
            SELECT state FROM restart_jobs
            WHERE deployment_id = ? AND state IN ('WAITING_STOP', 'START_REQUESTED')
            """,
            (row["id"],),
        ).fetchone()
        if (
            active_restart is not None
            and status not in {"TERMINATED", "FAILED", "TERMINATING"}
        ):
            status = "RESTARTING"
        pricing_quote = self._deployment_quote(row)
        storage_only_stopped = bool(
            status == "STOPPED"
            and not pricing_quote.get("policy", {}).get(
                "gpu_rental_charged_while_stopped"
            )
        )
        ssh = live.get("ssh") or {}
        ssh_key_record = connection.execute(
            "SELECT managed_kind, revoked_at FROM ssh_keys WHERE id = ?",
            (row["ssh_key_id"],),
        ).fetchone()
        personal_ssh_available = bool(
            ssh_key_record
            and ssh_key_record["managed_kind"] is None
            and ssh_key_record["revoked_at"] is None
        )
        public_ssh_settings = self._public_ssh_settings()
        active_public_keys = int(
            connection.execute(
                """
                SELECT count(*) FROM ssh_keys
                WHERE user_id = ? AND managed_kind IS NULL
                  AND revoked_at IS NULL
                """,
                (row["user_id"],),
            ).fetchone()[0]
        )
        public_capabilities = {
            str(item)
            for item in json.loads(row["capabilities_json"] or "[]")
        }
        public_reason = ""
        if not public_ssh_settings.get("enabled"):
            public_reason = "Public SSH ingress is not enabled on this deployment."
        elif status != "READY":
            public_reason = (
                "Public SSH is available only while this instance is READY."
            )
        elif "ssh" not in public_capabilities:
            public_reason = "This template does not include an SSH login."
        elif active_public_keys == 0:
            public_reason = (
                "Add an SSH public key in Account → SSH Keys. Browser access "
                "continues to work without one."
            )
        elif not row["public_ssh_route"]:
            public_reason = "The deployment route has not been prepared yet."
        public_available = not public_reason
        public_host = str(public_ssh_settings.get("host") or "")
        public_port = int(public_ssh_settings.get("port") or 0)
        public_fingerprint = str(
            public_ssh_settings.get("host_key_fingerprint") or ""
        )
        public_route = str(row["public_ssh_route"] or "")
        public_command = (
            f"ssh -p {public_port} -i ~/.ssh/coresome_customer "
            f"{public_route}@{public_host}"
            if public_available
            else ""
        )
        public_connection = {
            "mode": "public",
            "available": public_available,
            "reason": public_reason,
            "host": public_host,
            "port": public_port,
            "user": public_route if public_available else "",
            "route": public_route,
            "command": public_command,
            "host_key_fingerprint": public_fingerprint,
            "host_key_algorithm": str(
                public_ssh_settings.get("host_key_algorithm") or "ssh-ed25519"
            ),
            "workload_host_key_fingerprint": ssh.get(
                "host_key_fingerprint"
            ),
            "host_key_verification": (
                "On first connection, compare the SHA256 fingerprint shown "
                "by OpenSSH with this dashboard value before accepting it. "
                "The gateway also verifies the deployment's separate workload "
                "host key. Never disable host-key checking."
            ),
            "key_setup_command": (
                "ssh-keygen -t ed25519 -f ~/.ssh/coresome_customer"
            ),
            "scp_example": (
                f"scp -P {public_port} -i ~/.ssh/coresome_customer "
                f"<local-file> {public_route}@{public_host}:/workspace/"
                if public_available
                else ""
            ),
            "sftp_command": (
                f"sftp -P {public_port} -i ~/.ssh/coresome_customer "
                f"{public_route}@{public_host}"
                if public_available
                else ""
            ),
            "vs_code_config": (
                "Host coresome-" + str(row["id"]).removeprefix("dep-") + "\n"
                + f"  HostName {public_host}\n"
                + f"  Port {public_port}\n"
                + f"  User {public_route}\n"
                + "  IdentityFile ~/.ssh/coresome_customer\n"
                + "  IdentitiesOnly yes\n"
                + "  StrictHostKeyChecking yes"
                if public_available
                else ""
            ),
            "registered_keys": active_public_keys,
            "publicly_exposed": True,
        }
        ssh_public = None
        if public_ssh_settings.get("enabled"):
            if public_available:
                ssh_public = public_connection
            personal_ssh_available = public_available
        elif (
            personal_ssh_available
            and (
                status in {"READY", "STOPPING", "STARTING"}
                or (status == "STOPPED" and not storage_only_stopped)
            )
            and ssh.get("host")
        ):
            ssh_public = {
                "mode": "private",
                "available": True,
                "reason": "",
                "host": ssh.get("host"),
                "port": ssh.get("port"),
                "user": ssh.get("user") or "root",
                "route": "",
                "command": ssh.get("command"),
                "host_key_fingerprint": ssh.get(
                    "host_key_fingerprint"
                ),
                "workload_host_key_fingerprint": ssh.get(
                    "host_key_fingerprint"
                ),
                "host_key_algorithm": "ssh-ed25519",
                "host_key_verification": (
                    "On the first connection, compare the SHA256 fingerprint "
                    "shown by OpenSSH with this authoritative dashboard value "
                    "before accepting it. Never disable host-key checking."
                ),
                "key_setup_command": "",
                "scp_example": (
                    "scp -P "
                    f"{ssh.get('port')} -i <private-key-file> "
                    f"<local-file> root@{ssh.get('host')}:/workspace/"
                ),
                "sftp_command": (
                    f"sftp -P {ssh.get('port')} -i <private-key-file> "
                    f"root@{ssh.get('host')}"
                ),
                "vs_code_config": "",
                "registered_keys": active_public_keys,
                "private_path": "Coresome Tailscale test path",
                "publicly_exposed": False,
            }
        ready_at = live.get("ready_at")
        if ready_at and row["ready_at"] is None:
            # SQLite rows are read-only; the caller persists the timestamp.
            pass
        gpu_summary = self._deployment_gpu_summary(row, live)
        events: list[dict[str, Any]] = []
        if include_events:
            events = [
                {
                    "id": event["id"],
                    "kind": event["kind"],
                    "message": event["message"],
                    "created_at": self._iso(event["created_at"]),
                }
                for event in connection.execute(
                    """
                    SELECT * FROM deployment_events
                    WHERE deployment_id = ? ORDER BY id ASC LIMIT 100
                    """,
                    (row["id"],),
                ).fetchall()
            ]
        capabilities = {
            str(item)
            for item in json.loads(row["capabilities_json"] or "[]")
        }
        application_kind = self._application_kind_for_template(
            str(row["template_id"])
        )
        template_metadata = connection.execute(
            """
            SELECT name, application_action_label,
                   application_browser_mode, application_summary,
                   model_options_json, application_kind
            FROM templates WHERE id = ?
            """,
            (row["template_id"],),
        ).fetchone()
        selected_model = json.loads(row["model_snapshot_json"] or "{}") or None
        product = _saved_product(row)
        # Read the recorded compute duration separately from retained storage or reservation intervals.
        recorded = connection.execute(
            "SELECT SUM(billable_seconds) FROM usage_snapshots "
            "WHERE deployment_id = ? AND charge_kind = 'COMPUTE_RUNNING'", (row["id"],),
        ).fetchone()[0]
        workspace_ready = status == "READY"
        files_available = bool(
            (workspace_ready or storage_only_stopped)
            and "python" in capabilities
        )
        if workspace_ready:
            workspace_reason = ""
        elif storage_only_stopped:
            workspace_reason = (
                "Compute is stopped. File Manager and downloads remain "
                "available without a GPU; start the instance for terminal "
                "or application access."
            )
        elif status == "STOPPED":
            workspace_reason = (
                "Start the instance before opening browser workspace tools."
            )
        elif status in {
            "REQUESTING",
            "PROVISIONING",
            "STARTING",
        }:
            workspace_reason = (
                "Browser workspace tools become available when the instance "
                "is READY."
            )
        elif status == "TERMINATED":
            workspace_reason = (
                "This instance was permanently terminated; its browser "
                "sessions and workspace were destroyed."
            )
        elif status == "FAILED":
            workspace_reason = (
                "Browser tools are unavailable while the workspace is in a failed state."
            )
        else:
            workspace_reason = (
                "Browser workspace tools are unavailable during this lifecycle "
                "transition."
            )
        application_supported = bool(
            application_kind
            and "application-proxy" in capabilities
            and template_metadata
            and (template_metadata["application_browser_mode"] == "guided" or application_kind == "training")
        )
        workspace = {
            "available": workspace_ready or files_available,
            "reason": workspace_reason,
            "supported_tools": {
                "terminal": bool(
                    "ssh" in capabilities or "python" in capabilities
                ),
                "files": bool("python" in capabilities),
                "jupyter": bool("jupyterlab" in capabilities),
                "application": application_supported,
            },
            "tools": {
                "terminal": bool(
                    workspace_ready
                    and (
                        "ssh" in capabilities
                        or "python" in capabilities
                    )
                ),
                "files": bool(
                    files_available
                ),
                "jupyter": bool(
                    workspace_ready and "jupyterlab" in capabilities
                ),
                "application": bool(
                    workspace_ready and application_supported
                ),
            },
            "application_kind": application_kind or None,
            "application": (
                {
                    "kind": application_kind,
                    "template_id": row["template_id"],
                    "name": product["name"] if product else template_metadata["name"],
                    "summary": product["summary"] if product else template_metadata["application_summary"],
                    "action_label": (
                        product["action_label"] if product else
                        "Open Training Studio" if application_kind == "training" else
                        template_metadata["application_action_label"] or "Open application"
                    ),
                    "browser_tool": "application",
                    "available": workspace_ready and application_supported,
                    "reason": (
                        ""
                        if workspace_ready and application_supported
                        else workspace_reason
                    ),
                    "models": json.loads(
                        template_metadata["model_options_json"] or "[]"
                    ),
                }
                if application_supported
                else None
            ),
            "personal_ssh_available": personal_ssh_available,
            "closing_note": (
                "Closing a browser terminal, File Manager, or JupyterLab tab "
                "does not stop or terminate this instance and does not change "
                "its billing."
            ),
            "storage_note": (
                "Workspace files persist across Stop/Start and Restart and "
                "are permanently destroyed on termination. Local workspace "
                "storage is not an independent backup."
            ),
            "included_in_instance": True,
            "storage_only": storage_only_stopped,
            "files_without_compute": files_available,
        }
        deployment_location = self._location_for_host(
            connection, str(row["host_id"])
        )
        deployment_cache_ids = json.loads(
            row["model_cache_ids_json"] or "[]"
        ) or ([str(row["model_cache_id"])] if row["model_cache_id"] else [])
        return {
            "id": row["id"],
            "name": row["name"],
            "status": status,
            "status_reason": self._customer_status_reason(
                status, live.get("status_reason") or row["status_reason"]
            ),
            "gpu": {
                **gpu_summary,
                "aggregate_vram_note": (
                    "Physically distributed GPU memory; compatible multi-GPU "
                    "software is required."
                ),
            },
            "application_product": product,
            "recorded_compute_seconds": float(recorded) if recorded is not None else None,
            "selected_model": selected_model,
            "model_cache": (
                {
                    "cache_id": deployment_cache_ids[0]
                    if deployment_cache_ids
                    else None,
                    "cache_ids": deployment_cache_ids,
                    "pre_downloaded": bool(deployment_cache_ids),
                    "readiness": (
                        "pre_downloaded"
                        if deployment_cache_ids
                        else "downloaded_by_customer"
                    ),
                    "customer_quota_charge": False
                    if deployment_cache_ids
                    else None,
                }
                if selected_model
                else None
            ),
            "resources": {
                "vcpus": row["vcpus"],
                "memory_mb": row["memory_mb"],
                "storage_gb": row["storage_gb"],
                "storage_type": "local encrypted ephemeral SSD",
            },
            "template_id": row["template_id"],
            "template_version": row["template_version"],
            "image_digest_qualified": bool(row["image_digest"]),
            "qualification_id": json.loads(
                row["qualification_json"] or "{}"
            ).get("qualification_id"),
            "inference_api_supported": bool(
                inference_enabled_for(self.config, row["user_id"], row["model_id"])
                and json.loads(row["qualification_json"] or "{}").get("managed_inference") is True
                and matched_profile(row["model_id"], json.loads(row["qualification_json"]), row["gpu_count"])
            ),
            "location_id": deployment_location["location_id"],
            "location": deployment_location["location"],
            "created_at": self._iso(row["created_at"]),
            "updated_at": self._iso(row["updated_at"]),
            "ready_at": self._iso(
                self._timestamp(
                    live.get("ready_at")
                    if live.get("ready_at")
                    else row["ready_at"]
                )
            ),
            "terminated_at": self._iso(
                self._timestamp(
                    live.get("terminated_at")
                    if live.get("terminated_at")
                    else row["terminated_at"]
                )
            ),
            "estimated_cost_usd": self._deployment_cost(
                connection, row["id"]
            ),
            "hourly_estimate_usd": pricing_quote["totals"]["per_hour_usd"],
            "current_hourly_estimate_usd": self._current_deployment_rates(
                pricing_quote, status
            )["per_hour_usd"],
            "storage": {
                "reserved_gib": row["storage_gb"],
                "reserved_bytes": row["storage_gb"] * 1024**3,
                "state": (
                    "RETAINED"
                    if status == "STOPPED" and not storage_only_stopped
                    else "RETAINED"
                    if storage_only_stopped
                    else "ACTIVE"
                    if status != "TERMINATED"
                    else "RELEASED"
                ),
                "gpu_released": storage_only_stopped,
                "files_accessible_without_gpu": files_available,
                "storage_only_hourly_usd": pricing_quote["stopped_totals"][
                    "per_hour_usd"
                ],
                "storage_only_30d_usd": pricing_quote["stopped_totals"][
                    "per_30d_usd"
                ],
                "included_gib_while_running": pricing_quote["configuration"]["included_storage_gib"],
            },
            "pricing": pricing_quote,
            "ssh": ssh_public,
            "public_ssh": public_connection,
            "workspace": workspace,
            "stopped_resource_policy": (
                pricing_quote["policy"]["stopped_policy"]
                if int(pricing_quote["engine_version"]) >= INCLUDED_RESOURCES_ENGINE_VERSION
                else
                "Stop releases GPU, CPU, RAM and compute ports after confirmed "
                "shutdown. The encrypted workspace remains on its original "
                "host, GPU rental stops, and the entire reserved SSD continues "
                "at the storage-only rate until Start or permanent Terminate."
                if not pricing_quote.get("policy", {}).get(
                    "gpu_rental_charged_while_stopped"
                )
                else (
                    "Grandfathered pricing snapshot: Stop preserves the GPU "
                    "reservation, container and compute port; GPU package and "
                    "additional SSD charges continue until permanent termination."
                )
            ),
            "terminated_data_policy": (
                "Permanent termination destroys the encrypted local volume and "
                "cannot be undone."
            ),
            "progress": self._deployment_progress(status, live, events),
            "events": events,
        }

    @staticmethod
    def _deployment_progress(
        status: str,
        live: dict[str, Any],
        events: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        event_kinds = {event["kind"] for event in events}
        ever_ready = bool(live.get("ready_at")) or status in {
            "READY",
            "STOPPING",
            "STOPPED",
            "TERMINATING",
            "TERMINATED",
        }
        reserved = status != "REQUESTING" or "gpu_release_confirmed" in event_kinds
        prepared = ever_ready or "instance_ready" in event_kinds
        started = status in {
            "READY", "STOPPING", "STOPPED", "TERMINATING", "TERMINATED"
        }
        connected = status in {"READY", "STOPPING", "STOPPED"}
        return [
            {
                "id": "reserve",
                "label": "Reserving GPU resources",
                "state": "complete" if reserved else "active",
            },
            {
                "id": "prepare",
                "label": "Preparing environment",
                "state": (
                    "complete"
                    if prepared
                    else "active"
                    if reserved and status in {"PROVISIONING", "REQUESTING"}
                    else "pending"
                ),
            },
            {
                "id": "start",
                "label": "Starting instance",
                "state": (
                    "complete"
                    if started
                    else "active"
                    if prepared and status in {"STARTING", "RESTARTING"}
                    else "pending"
                ),
            },
            {
                "id": "connect",
                "label": "Connecting workspace",
                "state": (
                    "complete"
                    if connected
                    else "active"
                    if status == "READY"
                    else "pending"
                ),
            },
            {
                "id": "ready",
                "label": "Instance ready" if status == "READY" else "Workspace access",
                "state": "complete" if status == "READY" else "pending",
            },
        ]

    @staticmethod
    def _customer_status_reason(status: str, raw_reason: object = None) -> str:
        status = str(status or "").upper()
        if status == "REQUESTING":
            return "Waiting for the scheduler to reserve your resources."
        if status == "PROVISIONING":
            return "Preparing your encrypted workspace and starting the instance."
        if status == "STARTING":
            return "Starting the instance and its connection services."
        if status == "STOPPING":
            return "Saving the instance state and releasing compute resources."
        if status == "STOPPED":
            return "Compute is stopped. Your encrypted files remain available."
        if status == "RESTARTING":
            return "Restarting the instance while preserving your files."
        if status == "TERMINATING":
            return "Permanently removing the instance and its encrypted workspace."
        if status == "TERMINATED":
            return "The instance and its workspace were permanently removed."
        if status == "INTERRUPTED":
            return "The instance was interrupted. Review its state before retrying."
        if status == "FAILED":
            return (
                "The workspace entered a failed state. Check its lifecycle history "
                "or contact support with the instance name."
            )
        if status == "READY":
            return ""
        return "The instance state is being reconciled with the scheduler."

    def _persist_live_status(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        live: dict[str, Any],
        now: float,
        *,
        fleet_overview: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        status = str(live.get("status") or row["status"])
        ready_at = row["ready_at"]
        live_ready = self._timestamp(live.get("ready_at"))
        if live_ready is not None:
            ready_at = live_ready
        terminated_at = row["terminated_at"]
        live_terminated = self._timestamp(live.get("terminated_at"))
        if live_terminated is not None:
            terminated_at = live_terminated
        connection.execute(
            """
            UPDATE deployments
            SET status = ?, status_reason = ?, updated_at = ?,
                ready_at = COALESCE(?, ready_at),
                terminated_at = COALESCE(?, terminated_at)
            WHERE id = ?
            """,
            (
                status,
                live.get("status_reason"),
                now,
                ready_at,
                terminated_at,
                row["id"],
            ),
        )
        event_id = 0
        if (
            status != str(row["status"] or "")
            or str(live.get("status_reason") or "")
            != str(row["status_reason"] or "")
        ):
            event_row = connection.execute(
                """
                INSERT INTO deployment_events(
                    deployment_id, kind, message, created_at
                ) VALUES (?, ?, ?, ?)
                RETURNING id
                """,
                (
                    row["id"],
                    f"lifecycle_{status.lower()}",
                    self._customer_status_reason(
                        status, live.get("status_reason")
                    ),
                    now,
                ),
            ).fetchone()
            event_id = int(event_row["id"])
        if status != "READY":
            pricing = normalize_snapshot(
                json.loads(row["pricing_json"] or "{}")
            )
            preserve_stopped_files = bool(
                status == "STOPPED"
                and int(pricing.get("engine_version") or 1) >= 4
                and not pricing.get("policy", {}).get(
                    "gpu_rental_charged_while_stopped", True
                )
            )
            self._revoke_workspace_rows(
                connection,
                reason=f"lifecycle_{status.lower()}",
                deployment_id=row["id"],
                now=now,
                exclude_tool="files" if preserve_stopped_files else None,
            )
        template = {
            "READY": "deployment_ready",
            "FAILED": "deployment_failed",
            "STOPPED": "deployment_stopped",
            "TERMINATED": "deployment_terminated",
        }.get(status)
        if template and status != str(row["status"] or ""):
            customer = connection.execute(
                "SELECT id, email, display_name FROM users WHERE id = ?",
                (row["user_id"],),
            ).fetchone()
            if customer is not None:
                self._queue_account_notification(
                    connection,
                    customer,
                    template=template,
                    variables={
                        "display_name": customer["display_name"],
                        "deployment_id": row["id"],
                        "deployment_name": row["name"],
                        "detail": self._customer_status_reason(status) if status == "FAILED" else "",
                    },
                    deduplication_key=(
                        "deployment_status:"
                        + str(row["id"])
                        + ":"
                        + status
                        + ":"
                        + str(int(float(row["updated_at"] or 0)))
                    ),
                    now=now,
                )
                if self.founder_notifications is not None:
                    updated = connection.execute(
                        "SELECT * FROM deployments WHERE id = ?", (row["id"],)
                    ).fetchone()
                    if updated is not None:
                        hourly = self._resource_estimate(
                            json.loads(updated["pricing_json"]),
                            gpu_count=updated["gpu_count"],
                            vcpus=updated["vcpus"],
                            memory_mb=updated["memory_mb"],
                            storage_gb=updated["storage_gb"],
                        )["hourly_usd"]
                        if status == "READY":
                            self.founder_notifications.capture_instance_ready(
                                connection,
                                updated,
                                customer_user_id=str(row["user_id"]),
                                fleet_overview=fleet_overview,
                                hourly_usd=float(hourly),
                                now=now,
                            )
                        elif status == "TERMINATED":
                            self.founder_notifications.capture_instance_terminated(
                                connection,
                                updated,
                                customer_user_id=str(row["user_id"]),
                                fleet_overview=fleet_overview,
                                hourly_usd=float(hourly),
                                billed_usd=self._deployment_cost(
                                    connection, str(row["id"])
                                ),
                                now=now,
                            )
                        elif status == "FAILED":
                            self.founder_notifications.capture_instance_failure(
                                connection,
                                updated,
                                customer_user_id=str(row["user_id"]),
                                fleet_overview=fleet_overview,
                                hourly_usd=float(hourly),
                                now=now,
                            )
        return {
            "event_id": event_id,
            "deployment_id": row["id"],
            "status": status,
            "status_reason": self._customer_status_reason(
                status, live.get("status_reason")
            ),
            "updated_at": self._iso(now),
            "ready_at": self._iso(
                self._timestamp(ready_at) if ready_at is not None else None
            ),
            "terminated_at": self._iso(
                self._timestamp(terminated_at)
                if terminated_at is not None
                else None
            ),
        }

    @classmethod
    def _live_status_changed(
        cls, row: sqlite3.Row, live: dict[str, Any]
    ) -> bool:
        """Return whether persisting the live scheduler state changes the row."""
        status = str(live.get("status") or row["status"])
        live_ready = cls._timestamp(live.get("ready_at"))
        ready_at = (
            live_ready
            if live_ready is not None
            else cls._timestamp(row["ready_at"])
        )
        live_terminated = cls._timestamp(live.get("terminated_at"))
        terminated_at = (
            live_terminated
            if live_terminated is not None
            else cls._timestamp(row["terminated_at"])
        )
        reason = live.get("status_reason")
        normalized_reason = None if reason is None else str(reason)
        current_reason = row["status_reason"]
        return (
            status != str(row["status"] or "")
            or normalized_reason != current_reason
            or ready_at != cls._timestamp(row["ready_at"])
            or terminated_at != cls._timestamp(row["terminated_at"])
        )

    def _refresh_live_statuses(
        self,
        connection: sqlite3.Connection,
        rows: list[sqlite3.Row],
        live_by_id: dict[str, dict[str, Any]],
        now: float,
        *,
        fleet_overview: dict[str, Any] | None = None,
    ) -> None:
        """Persist only real status changes without the database writer lock.

        Status reconciliation is independent of the serialized financial
        writer invariant. PostgreSQL row locks keep concurrent refreshes of
        the same deployment ordered without blocking unrelated billing and
        provisioning transactions.
        """
        pending = [
            (row, live_by_id.get(row["infra_instance_id"] or ""))
            for row in rows
            if row["status"] not in {"TERMINATED", "FAILED"}
        ]
        pending = [
            (row, live)
            for row, live in pending
            if live is not None and self._live_status_changed(row, live)
        ]
        if not pending:
            return
        published: list[tuple[str, dict[str, Any]]] = []
        with self.database.transaction(connection, immediate=False):
            for row, live in pending:
                lock = (
                    " FOR UPDATE"
                    if getattr(self.database, "backend", "sqlite")
                    == "postgresql"
                    else ""
                )
                current = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?" + lock,
                    (row["id"],),
                ).fetchone()
                if (
                    current is None
                    or current["status"] in {"TERMINATED", "FAILED"}
                    or live is None
                    or not self._live_status_changed(current, live)
                ):
                    continue
                persisted = self._persist_live_status(
                    connection,
                    current,
                    live,
                    now,
                    fleet_overview=fleet_overview,
                )
                if int(persisted.get("event_id") or 0) > 0:
                    published.append((str(current["user_id"]), persisted))
        for user_id, payload in published:
            self.lifecycle_hub.publish(user_id, payload)

    def _owned_deployment(
        self,
        connection: sqlite3.Connection,
        auth: dict[str, Any],
        deployment_id: str,
    ) -> sqlite3.Row:
        user = self._require_user(auth)
        row = connection.execute(
            """
            SELECT * FROM deployments
            WHERE id = ? AND user_id = ?
            """,
            (deployment_id, user["id"]),
        ).fetchone()
        if row is None:
            # Return 404 rather than revealing whether another account owns it.
            raise ServiceError(404, "INSTANCE_NOT_FOUND", "Instance not found")
        return row

    @staticmethod
    def _instance_name_base(template_id: str) -> str:
        value = str(template_id or "").strip().lower()
        if value.startswith("pytorch"):
            return "pytorch"
        if value.startswith("jupyter"):
            return "jupyterlab"
        if value.startswith("ubuntu"):
            return "ubuntu"
        if value == "comfyui-video":
            return "wan-video"
        if value == "comfyui-image":
            return "image-studio"
        if value.startswith("comfyui"):
            return "comfyui"
        if value.startswith("vllm"):
            return "vllm"
        if value.startswith("ollama"):
            return "ollama"
        if value.startswith("audio"):
            return "audio"
        cleaned = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
        return (cleaned[:32].strip("-") or "instance")

    def _allocate_automatic_name_in_transaction(
        self,
        connection: sqlite3.Connection,
        *,
        user_id: str,
        base_name: str,
        now: float,
    ) -> tuple[str, str]:
        rows = connection.execute(
            "SELECT name FROM deployments WHERE user_id = ?",
            (user_id,),
        ).fetchall()
        pattern = re.compile(
            r"^" + re.escape(base_name) + r"-([1-9][0-9]*)$"
        )
        existing_max = max(
            (
                int(match.group(1))
                for row in rows
                if (match := pattern.fullmatch(str(row["name"] or "")))
            ),
            default=0,
        )
        desired = existing_max + 1
        updated = connection.execute(
            """
            INSERT INTO instance_name_sequences(
                user_id, base_name, last_suffix, updated_at
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, base_name) DO UPDATE SET
                last_suffix = CASE
                    WHEN instance_name_sequences.last_suffix < excluded.last_suffix
                    THEN excluded.last_suffix
                    ELSE instance_name_sequences.last_suffix + 1
                END,
                updated_at = excluded.updated_at
            RETURNING last_suffix
            """,
            (user_id, base_name, desired, now),
        ).fetchone()
        suffix = int(updated["last_suffix"])
        name = f"{base_name}-{suffix}"
        return name, base_name

    def allocate_instance_name(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Reserve the next per-account automatic name before the final step."""
        user = self._require_user(auth, deploy=True)
        template_id = str(payload.get("template_id") or "").strip()
        if not template_id:
            raise ServiceError(
                400, "TEMPLATE_REQUIRED", "Select an environment before naming the instance"
            )
        connection = self._connection()
        try:
            template = connection.execute(
                "SELECT id FROM templates WHERE id = ? AND active = 1",
                (template_id,),
            ).fetchone()
            if template is None:
                raise ServiceError(
                    404, "TEMPLATE_NOT_FOUND", "This environment is unavailable"
                )
            now = self._now()
            with self.database.transaction(connection):
                base_name = self._instance_name_base(template_id)
                name, base_name = self._allocate_automatic_name_in_transaction(
                    connection,
                    user_id=str(user["id"]),
                    base_name=base_name,
                    now=now,
                )
                reservation_id = f"nm-{uuid.uuid4()}"
                connection.execute(
                    """
                    INSERT INTO instance_name_reservations(
                        id, user_id, base_name, name, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (reservation_id, user["id"], base_name, name, now),
                )
            return {
                "name": name,
                "base_name": base_name,
                "source": "automatic",
                "reservation_token": reservation_id,
            }
        finally:
            connection.close()

    @staticmethod
    def _validate_custom_instance_name(value: object) -> str:
        name = str(value or "").strip()
        if (
            not name
            or len(name) > 80
            or any(ord(character) < 32 or ord(character) == 127 for character in name)
        ):
            raise ValidationError(
                "Enter an instance name up to 80 characters without line breaks or control characters"
            )
        return name

    def deploy_instance(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        client_key = str(idempotency_key or "").strip()
        if (
            len(client_key) < 8
            or len(client_key) > 120
            or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-:" for ch in client_key)
        ):
            raise ServiceError(
                400,
                "IDEMPOTENCY_KEY_REQUIRED",
                "A valid Idempotency-Key header is required",
            )
        infra_idempotency = (
            f"commercial:{user['id']}:{token_hash(client_key)[:40]}"
        )
        connection = self._connection()
        try:
            existing = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? AND infra_idempotency_key = ?
                """,
                (user["id"], infra_idempotency),
            ).fetchone()
            if existing is not None:
                return self._deployment_public(connection, existing)
        finally:
            connection.close()

        self._require_beta_provisioning_allowed(user)
        try:
            name_source = str(payload.get("name_source") or "custom").strip()
            if name_source not in {"custom", "automatic"}:
                raise ValidationError(
                    "Instance naming mode must be custom or automatic"
                )
            name_reservation_token = str(
                payload.get("name_reservation_token") or ""
            ).strip()
            name = (
                str(payload.get("name") or "").strip()
                if name_source == "automatic"
                else self._validate_custom_instance_name(payload.get("name"))
            )
            offer_id = str(payload.get("offer_id") or "")
            template_id = str(payload.get("template_id") or "")
            model_id = str(payload.get("model_id") or "").strip()
            requested_gpu_model = str(payload.get("gpu_model") or "").strip()
            if requested_gpu_model and not model_id:
                raise ValidationError("Select a model before choosing its GPU configuration")
            model_configuration_id = str(
                payload.get("model_configuration_id") or ""
            ).strip()
            image_release = payload.get("image_studio_release")
            if model_configuration_id.startswith("mc-image281-") and not image_release:
                raise ServiceError(409, "MODEL_CONFIGURATION_UNAVAILABLE",
                                   "Select this GPU through Image Studio and review the current quote.")
            if image_release is not None and (not isinstance(image_release, str) or not image_release
                    or template_id != "comfyui-image" or not model_configuration_id):
                raise ValidationError("Select an exact Image Studio workspace.")
            if image_release and payload.get("sdxl_terms") != "openrail++-m-2023-07-26":
                raise ValidationError("Review and accept the SDXL use restrictions.")
            require_studio = payload.get("require_creator_studio", False)
            if not isinstance(require_studio, bool) or (require_studio and (
                    template_id != "comfyui-video" or not model_id or not model_configuration_id)):
                raise ValidationError("Select an exact Video Studio workspace.")
            ssh_key_id = str(payload.get("ssh_key_id") or "")
            gpu_count = int(payload.get("gpu_count"))
            storage_gb = int(payload.get("storage_gb") or 0)
            expected_storage_gb = int(payload.get("expected_storage_gb") or storage_gb)
            requested_vcpus = (
                int(payload["vcpus"])
                if payload.get("vcpus") not in (None, "")
                else None
            )
            requested_memory_mb = (
                int(payload["memory_mb"])
                if payload.get("memory_mb") not in (None, "")
                else None
            )
            expected_vcpus = (
                int(payload["expected_vcpus"])
                if payload.get("expected_vcpus") not in (None, "")
                else None
            )
            expected_memory_mb = (
                int(payload["expected_memory_mb"])
                if payload.get("expected_memory_mb") not in (None, "")
                else None
            )
            expected_pricing_version = int(
                payload.get("expected_pricing_version")
            )
            expected_policy_version = int(
                payload.get("expected_policy_version")
            )
            expected_hourly_usd = float(payload.get("expected_hourly_usd"))
            confirm_price_change = bool(payload.get("confirm_price_change"))
            env = payload.get("env") or {}
            if not isinstance(env, dict):
                raise ValidationError("Environment variables must be a JSON object")
        except (TypeError, ValueError, ValidationError) as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        maximum_gpus = 256
        if not (1 <= gpu_count <= maximum_gpus):
            raise ServiceError(
                400,
                "INVALID_INPUT",
                f"GPU count must be 1 through {maximum_gpus}",
            )
        if not (0 <= storage_gb <= 8192):
            raise ServiceError(
                400, "INVALID_INPUT", "Storage must be between 0 and 8192 GiB"
            )
        if (
            expected_pricing_version < 1
            or expected_policy_version < 1
            or expected_hourly_usd < 0
        ):
            raise ServiceError(
                400,
                "QUOTE_REQUIRED",
                "Refresh the pricing quote before deploying",
            )

        overview = self._overview()
        connection = self._connection()
        required_gpu_model = requested_gpu_model or None
        try:
            offer = self._offer_record(connection, offer_id)
            if required_gpu_model and not self._offer_supports_gpu_model(offer, required_gpu_model):
                raise ServiceError(409, "MODEL_GPU_INCOMPATIBLE", "The selected GPU model is unavailable on this offer.")
            template = connection.execute(
                """
                SELECT * FROM templates
                WHERE id = ? AND active = 1
                  AND qualification IN (
                      'internal-qualified', 'production-qualified'
                  )
                """,
                (template_id,),
            ).fetchone()
            ssh_key = connection.execute(
                "SELECT * FROM ssh_keys WHERE id = ? AND user_id = ?",
                (ssh_key_id, user["id"]),
            ).fetchone() if ssh_key_id else None
            pricing_row = connection.execute(
                "SELECT * FROM pricing WHERE model = ? AND active = 1",
                (offer["model"],),
            ).fetchone()
            if pricing_row is None and not self._is_mixed_offer(offer):
                raise ServiceError(
                    503,
                    "PRICING_UNAVAILABLE",
                    "Pricing is not configured for this GPU",
                )
            policy_row = self._standard_policy(connection)
            maximum_gpus = self._max_gpus_per_allocation(policy_row)
            if not (1 <= gpu_count <= maximum_gpus):
                raise ServiceError(
                    400,
                    "INVALID_INPUT",
                    f"GPU count must be 1 through {maximum_gpus}",
                )
            model_configuration = (
                self._offer_model_configuration(
                    connection,
                    model_configuration_id,
                    offer=offer,
                    template_id=template_id,
                    gpu_count=gpu_count,
                )
                if template is not None
                else None
            )
            template_rules = []
            if template is not None:
                template, template_rules = self._load_model_runtime(connection, template, model_configuration)
            if model_configuration is not None:
                if (
                    not model_id
                    or str(model_configuration["model_id"])
                    != str(model_id)
                    or (required_gpu_model and required_gpu_model != model_configuration["gpu_model"])
                ):
                    raise ServiceError(
                        409,
                        "MODEL_CONFIGURATION_UNAVAILABLE",
                        (
                            "The selected model configuration does not belong "
                            "to the selected model"
                        ),
                    )
                required_gpu_model = str(model_configuration["gpu_model"])
            pricing = snapshot_from_pricing_row(
                pricing_row,
                policy_row,
                now=self._now(),
                nominal_vram_mb=int(offer["nominal_vram_mb"]),
            ) if pricing_row is not None else {}
            pricing_connection = self._connection()
            try:
                pricing, preferred_gpu_uuids, gpu_breakdown = (
                    self._offer_pricing_snapshot(
                        pricing_connection,
                        overview,
                        offer,
                        policy_row,
                        gpu_count,
                        required_gpu_model=required_gpu_model,
                    )
                )
            finally:
                pricing_connection.close()
            selected_for_limits = self._offer_candidate_gpu_uuids(
                overview,
                offer,
                policy_row,
                gpu_count,
                preferred_gpu_uuids,
            )
            limits = self._host_fair_share_limits(
                overview,
                offer["host_id"],
                gpu_count,
                policy_row,
                selected_gpu_uuids=selected_for_limits,
            )
            if dict(policy_row).get("included_resources_effective_at"):
                storage_gb = limits["included_storage_gb"]
                if limits.get("cpu_policy_version") != 2:
                    requested_vcpus = None
                elif requested_vcpus is None:
                    # Older clients omit the optional selection. Derive the
                    # same model-aware default as the signed quote.
                    scoped = self._evaluate_template_decision(
                        connection=None, overview=overview, offer=offer, template=template,
                        rules=template_rules, gpu_count=gpu_count, policy_row=policy_row,
                        preferred_gpu_uuids=preferred_gpu_uuids, required_gpu_model=required_gpu_model,
                    )
                    if not scoped.qualified:
                        self._raise_unqualified_template(scoped)
                    requested_vcpus = max(limits["recommended_vcpus_total"], scoped.details["min_vcpus"])
                requested_memory_mb = None
            effective_vcpus = (
                gpu_count * limits["recommended_vcpus_per_gpu"]
                if requested_vcpus is None
                else requested_vcpus
            )
            effective_memory_mb = (
                limits.get("recommended_memory_mb_total", limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
                if requested_memory_mb is None
                else requested_memory_mb
            )
            if not (
                limits["minimum_vcpus_total"]
                <= effective_vcpus
                <= limits["maximum_vcpus_total"]
            ):
                raise ValueError(
                    "requested vCPU allocation is outside the host's safe range"
                )
            if not (
                limits["minimum_memory_mb_total"]
                <= effective_memory_mb
                <= limits["maximum_memory_mb_total"]
            ):
                raise ValueError(
                    "requested RAM allocation is outside the host's safe range"
                )
            resources = standard_resources(
                pricing,
                gpu_count=gpu_count,
                total_storage_gib=storage_gb,
                vcpus=effective_vcpus,
                memory_mb=effective_memory_mb,
            )
            quote = quote_snapshot(
                pricing,
                gpu_count=gpu_count,
                storage_gb=storage_gb,
                vcpus=effective_vcpus,
                memory_mb=effective_memory_mb,
                gpu_hour_override_usd=pricing.get(
                    "mixed_rate_total_gpu_hour_usd"
                ),
            )
            model_row = None
            if model_id:
                model_row = connection.execute(
                    "SELECT * FROM model_catalog WHERE id = ? AND active = 1",
                    (model_id,),
                ).fetchone()
        except ValueError as error:
            raise ServiceError(400, "INVALID_STORAGE", str(error)) from error
        finally:
            connection.close()
        if template is None:
            raise ServiceError(
                409,
                "TEMPLATE_UNAVAILABLE",
                "This container template is not qualified for deployment",
            )
        model_snapshot: dict[str, Any] = {}
        model_cache_ids: list[str] = []
        if model_id:
            if model_row is None:
                raise ServiceError(
                    404,
                    "MODEL_NOT_FOUND",
                    "The selected model is not in the approved catalog",
                )
            if model_row["qualification_state"] != "qualified" and model_configuration is None:
                raise ServiceError(
                    409,
                    "MODEL_NOT_QUALIFIED",
                    "This model and runtime combination is not yet qualified",
                )
            model_snapshot = self._model_catalog_public(model_row)
            configuration_connection = self._connection()
            try:
                configuration_rows = configuration_connection.execute(
                    """
                    SELECT c.*, r.id AS runtime_qualification_id
                    FROM model_configurations c
                    LEFT JOIN model_runtime_qualifications r ON r.configuration_id = c.id
                    WHERE c.model_id = ? AND c.active = 1
                    ORDER BY c.sort_order, c.id
                    """,
                    (model_id,),
                ).fetchall()
            finally:
                configuration_connection.close()
            if configuration_rows:
                matching_configurations = [
                    configuration
                    for configuration in configuration_rows
                    if configuration["qualification_state"] == "qualified"
                    and configuration["template_id"] == template_id
                    and configuration["host_id"] == offer["host_id"]
                    and self._offer_supports_gpu_model(
                        offer, str(configuration["gpu_model"])
                    )
                    and (not required_gpu_model or required_gpu_model == configuration["gpu_model"])
                    and int(configuration["gpu_count"]) == gpu_count
                    and (
                        not model_configuration_id
                        or configuration["id"] == model_configuration_id
                    )
                ]
                if not matching_configurations:
                    raise ServiceError(
                        409,
                        "MODEL_CONFIGURATION_UNAVAILABLE",
                        "This exact model, runtime, host, GPU model and GPU count combination is not qualified",
                    )
                if matching_configurations[0]["runtime_qualification_id"] and model_configuration is None:
                    raise ServiceError(
                        409, "MODEL_CONFIGURATION_REQUIRED",
                        "Select the exact verified model configuration and request a new quote.",
                    )
                selected_configuration = self._model_configuration_public(
                    matching_configurations[0]
                )
                model_snapshot["qualification_state"] = "qualified"
                model_snapshot["configuration"] = selected_configuration
                model_cache_ids = list(selected_configuration["cache_ids"])
                self._require_model_cache(
                    overview, str(offer["host_id"]), model_cache_ids,
                    template_rules[0].get("cache_revisions") if template_rules else None,
                )
            else:
                if str(model_row["template_id"]) != template_id:
                    raise ServiceError(
                        400,
                        "MODEL_TEMPLATE_MISMATCH",
                        "The selected model does not belong to this application",
                    )
                supported_models = json.loads(
                    model_row["supported_gpu_models_json"] or "[]"
                )
                compatible_offer_models = [
                    gpu_model
                    for gpu_model in self._offer_model_names(offer)
                    if (not supported_models or gpu_model in supported_models)
                    and (not required_gpu_model or required_gpu_model == gpu_model)
                ]
                if not compatible_offer_models:
                    raise ServiceError(
                        409,
                        "MODEL_GPU_INCOMPATIBLE",
                        "This model is not qualified for the selected GPU model",
                    )
                if len(compatible_offer_models) == 1:
                    required_gpu_model = compatible_offer_models[0]
                if not (
                    int(model_row["min_gpu_count"])
                    <= gpu_count
                    <= int(model_row["max_gpu_count"])
                ):
                    raise ServiceError(
                        400,
                        "MODEL_GPU_COUNT_INVALID",
                        "The selected model does not support this GPU count",
                    )
                if int(offer["nominal_vram_mb"]) // 1024 < int(
                    model_row["required_vram_gb"]
                ):
                    raise ServiceError(
                        409,
                        "MODEL_VRAM_INSUFFICIENT",
                        "The selected GPU does not provide enough usable VRAM for this model",
                    )
                model_cache_id = model_row["cache_id"]
                if model_cache_id:
                    host = next(
                        (
                            item
                            for item in overview.get("hosts", [])
                            if item.get("host_id") == offer["host_id"]
                        ),
                        None,
                    )
                    cache_entry = self._host_cache_entries(host).get(
                        str(model_cache_id)
                    )
                    if not cache_entry or cache_entry.get("state") != "ready":
                        raise ServiceError(
                            409,
                            "MODEL_NOT_CACHED",
                            "The approved model is not yet verified in this host's local cache. Choose another recommended host or wait for cache preparation.",
                        )
                    model_cache_ids = [str(model_cache_id)]
        if ssh_key_id and ssh_key is None:
            raise ServiceError(
                400,
                "SSH_KEY_REQUIRED",
                "Select an SSH public key owned by this account",
            )
        if not self._template_count_allowed(template, gpu_count):
            raise ServiceError(
                400,
                "INVALID_GPU_COUNT",
                "The selected template does not support that GPU count",
            )
        decision = self._evaluate_template_decision(
            connection=None,
            overview=overview,
            offer=offer,
            template=template,
            rules=template_rules,
            gpu_count=gpu_count,
            policy_row=policy_row,
            vcpus=int(resources["vcpus"]),
            memory_mb=int(resources["memory_mb"]),
            storage_bytes=storage_gb * 1024**3,
            preferred_gpu_uuids=preferred_gpu_uuids,
            required_gpu_model=required_gpu_model,
        )
        if not decision.qualified:
            self._raise_unqualified_template(decision)
        eligible = list(decision.selected_gpu_uuids)
        qualification_contract = decision.contract(dict(template))
        limits = self._host_fair_share_limits(
            overview,
            offer["host_id"],
            gpu_count,
            policy_row,
            selected_gpu_uuids=eligible,
        )
        pricing_connection = self._connection()
        try:
            pricing, eligible, gpu_breakdown = (
                self._offer_pricing_snapshot(
                    pricing_connection,
                    overview,
                    offer,
                    policy_row,
                    gpu_count,
                    preferred=eligible,
                    required_gpu_model=required_gpu_model,
                )
            )
        finally:
            pricing_connection.close()
        resources = standard_resources(
            pricing,
            gpu_count=gpu_count,
            total_storage_gib=storage_gb,
            vcpus=int(resources["vcpus"]),
            memory_mb=int(resources["memory_mb"]),
        )
        quote = quote_snapshot(
            pricing,
            gpu_count=gpu_count,
            storage_gb=storage_gb,
            vcpus=int(resources["vcpus"]),
            memory_mb=int(resources["memory_mb"]),
            gpu_hour_override_usd=pricing.get(
                "mixed_rate_total_gpu_hour_usd"
            ),
        )
        if storage_gb > limits["max_storage_gb"]:
            raise ServiceError(
                409,
                "RESOURCE_LIMIT_CHANGED",
                (
                    "The additional SSD fair-share limit changed while you were "
                    "configuring this instance. Refresh the estimate."
                ),
            )
        connection = self._connection()
        try:
            balance = self._available_funding_balance(connection, user["id"])
        finally:
            connection.close()
        required = self.billing.minimum_deployment_balance(
            quote["totals"]["per_hour_usd"]
        )
        if balance < required:
            raise _reserve_error(balance, required)
        now = self._now()
        deployment_id = f"dep-{uuid.uuid4()}"
        workspace_path_id = uuid.uuid4().hex
        public_ssh_enabled = bool(
            self._public_ssh_settings().get("enabled")
        )
        public_ssh_route = f"cs-{secrets.token_hex(10)}"
        placeholder_key: tuple[str, str, str] | None = None
        if ssh_key is None or public_ssh_enabled:
            try:
                placeholder_public, placeholder_fingerprint = (
                    generate_browser_only_placeholder_key()
                )
            except ValidationError as error:
                raise ServiceError(
                    503,
                    "BROWSER_KEY_UNAVAILABLE",
                    str(error),
                ) from error
            placeholder_key = (
                f"browserkey-{uuid.uuid4()}",
                placeholder_public,
                placeholder_fingerprint,
            )
        accepted_gpu_uuids = list(eligible)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                raced = connection.execute(
                    """
                    SELECT * FROM deployments
                    WHERE user_id = ? AND infra_idempotency_key = ?
                    """,
                    (user["id"], infra_idempotency),
                ).fetchone()
                if raced is not None:
                    return self._deployment_public(connection, raced)
                current_pricing_row = (
                    None
                    if self._is_mixed_offer(offer)
                    else connection.execute(
                        "SELECT * FROM pricing WHERE model = ? AND active = 1",
                        (offer["model"],),
                    ).fetchone()
                )
                if current_pricing_row is None and not self._is_mixed_offer(offer):
                    raise ServiceError(
                        503,
                        "PRICING_UNAVAILABLE",
                        "Pricing is not configured for this GPU",
                    )
                current_policy_row = self._standard_policy(connection)
                current_snapshot, current_preferred, current_breakdown = (
                    self._offer_pricing_snapshot(
                        connection,
                        overview,
                        offer,
                        current_policy_row,
                        gpu_count,
                        required_gpu_model=required_gpu_model,
                    )
                )
                current_template = connection.execute(
                    "SELECT * FROM templates WHERE id = ?",
                    (template_id,),
                ).fetchone()
                if current_template is None:
                    raise ServiceError(
                        409,
                        "TEMPLATE_UNAVAILABLE",
                        "This template is no longer available. Refresh and choose again.",
                    )
                current_configuration = None
                if model_id:
                    current_model_row = connection.execute(
                        "SELECT * FROM model_catalog WHERE id = ? AND active = 1",
                        (model_id,),
                    ).fetchone()
                    if (
                        current_model_row is None
                        or current_model_row["qualification_state"] == "disabled"
                        or (
                            current_model_row["qualification_state"] != "qualified"
                            and model_configuration is None
                        )
                    ):
                        raise ServiceError(
                            409,
                            "MODEL_CHANGED",
                            "The selected model or its qualification changed. Review the catalog before deploying.",
                        )
                    current_model_snapshot = self._model_catalog_public(
                        current_model_row
                    )
                    if "configuration" in model_snapshot:
                        config_id = str(
                            (model_snapshot.get("configuration") or {}).get(
                                "id"
                            )
                            or ""
                        )
                        current_configuration = connection.execute(
                            """
                            SELECT c.*, r.id AS runtime_qualification_id
                            FROM model_configurations c
                            LEFT JOIN model_runtime_qualifications r ON r.configuration_id = c.id
                            WHERE c.id = ? AND c.model_id = ? AND c.active = 1
                            """,
                            (config_id, model_id),
                        ).fetchone()
                        if (
                            current_configuration is None
                            or current_configuration["qualification_state"]
                            != "qualified"
                        ):
                            raise ServiceError(
                                409,
                                "MODEL_CHANGED",
                                "The selected model configuration changed. Review the catalog before deploying.",
                            )
                        current_model_snapshot["qualification_state"] = "qualified"
                        current_model_snapshot["configuration"] = (
                            self._model_configuration_public(
                                current_configuration
                            )
                        )
                    if current_model_snapshot != model_snapshot:
                        raise ServiceError(
                            409,
                            "MODEL_CHANGED",
                            "The selected model or its qualification changed. Review the catalog before deploying.",
                        )
                current_template, current_rules = self._load_model_runtime(
                    connection, current_template, current_configuration,
                )
                current_selected_for_limits = (
                    self._offer_candidate_gpu_uuids(
                        overview,
                        offer,
                        current_policy_row,
                        gpu_count,
                        current_preferred,
                    )
                )
                current_limits = self._host_fair_share_limits(
                    overview,
                    offer["host_id"],
                    gpu_count,
                    current_policy_row,
                    selected_gpu_uuids=current_selected_for_limits,
                )
                accepted_vcpus = (
                    gpu_count * current_limits["recommended_vcpus_per_gpu"]
                    if requested_vcpus is None
                    else requested_vcpus
                )
                accepted_memory_mb = (
                    current_limits.get("recommended_memory_mb_total", current_limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
                    if requested_memory_mb is None
                    else requested_memory_mb
                )
                current_decision = self._evaluate_template_decision(
                    connection=None,
                    overview=overview,
                    offer=offer,
                    template=current_template,
                    rules=current_rules,
                    gpu_count=gpu_count,
                    policy_row=current_policy_row,
                    vcpus=int(accepted_vcpus),
                    memory_mb=int(accepted_memory_mb),
                    storage_bytes=storage_gb * 1024**3,
                    preferred_gpu_uuids=current_preferred,
                    required_gpu_model=required_gpu_model,
                )
                current_contract = (
                    current_decision.contract(dict(current_template))
                    if current_decision.qualified
                    else None
                )
                if (
                    not current_decision.qualified
                    or current_contract != qualification_contract
                ):
                    if not current_decision.qualified:
                        self._raise_unqualified_template(current_decision)
                    raise ServiceError(
                        409,
                        "TEMPLATE_CHANGED",
                        (
                            "This template or its qualification changed while "
                            "you were configuring the instance. Review the "
                            "current template before deploying."
                        ),
                    )
                accepted_gpu_uuids = list(
                    current_decision.selected_gpu_uuids
                )
                current_snapshot, current_preferred, current_breakdown = (
                    self._offer_pricing_snapshot(
                        connection,
                        overview,
                        offer,
                        current_policy_row,
                        gpu_count,
                        preferred=accepted_gpu_uuids,
                        required_gpu_model=required_gpu_model,
                    )
                )
                current_limits = self._host_fair_share_limits(
                    overview,
                    offer["host_id"],
                    gpu_count,
                    current_policy_row,
                    selected_gpu_uuids=accepted_gpu_uuids,
                )
                if requested_vcpus is None:
                    accepted_vcpus = (
                        gpu_count
                        * current_limits["recommended_vcpus_per_gpu"]
                    )
                if requested_memory_mb is None:
                    accepted_memory_mb = (
                        current_limits.get("recommended_memory_mb_total", current_limits["recommended_memory_gib_per_gpu"] * gpu_count * 1024)
                    )
                if current_limits.get("cpu_policy_version") == 2 and not (
                    current_limits["minimum_vcpus_total"] <= accepted_vcpus <= current_limits["maximum_vcpus_total"]
                ):
                    raise ServiceError(409, "RESOURCE_LIMIT_CHANGED", "CPU capacity changed. Refresh your quote.")
                accepted_snapshot = current_snapshot
                accepted_snapshot["snapshot_at"] = now
                accepted_resources = standard_resources(
                    accepted_snapshot,
                    gpu_count=gpu_count,
                    total_storage_gib=storage_gb,
                    vcpus=int(accepted_vcpus),
                    memory_mb=int(accepted_memory_mb),
                )
                accepted_quote = quote_snapshot(
                    accepted_snapshot,
                    gpu_count=gpu_count,
                    storage_gb=storage_gb,
                    vcpus=int(accepted_vcpus),
                    memory_mb=int(accepted_memory_mb),
                    gpu_hour_override_usd=accepted_snapshot.get(
                        "mixed_rate_total_gpu_hour_usd"
                    ),
                )
                if accepted_snapshot["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION:
                    if current_limits["included_storage_gb"] != storage_gb or expected_storage_gb != storage_gb:
                        raise ServiceError(
                            409, "RESOURCE_LIMIT_CHANGED",
                            "The included SSD capacity changed. Review the refreshed quote before deploying.",
                        )
                    accepted_snapshot["workspace_capacity_bytes"] = storage_gb * GIB
                if (
                    accepted_snapshot["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION
                    and payload.get("expected_quote_id") != accepted_quote["quote_id"]
                ):
                    raise ServiceError(
                        409, "PRICE_CHANGED",
                        "The deployment quote changed. Review the current quote and try again.",
                    )
                if accepted_snapshot["policy"].get("adaptive_cpu_effective_at"):
                    expires = payload.get("quote_signature_expires_at")
                    signature = payload.get("expected_quote_signature")
                    if (
                        not isinstance(expires, int) or not now <= expires <= now + 600
                        or not isinstance(signature, str) or not re.fullmatch(r"[a-f0-9]{64}", signature)
                        or not hmac.compare_digest(signature, self._deployment_quote_signature(
                            accepted_quote["quote_id"], offer_id, template_id, model_configuration_id,
                            current_contract, expires,
                        ))
                    ):
                        raise ServiceError(409, "QUOTE_CHANGED", "Refresh and review the current deployment quote.")
                pricing_changed = (
                    accepted_quote["pricing_version"]
                    != expected_pricing_version
                    or accepted_quote["policy_version"]
                    != expected_policy_version
                    or abs(
                        accepted_quote["totals"]["per_hour_usd"]
                        - expected_hourly_usd
                    )
                    > 0.00000001
                    or (
                        expected_vcpus is not None
                        and accepted_vcpus != expected_vcpus
                    )
                    or (
                        expected_memory_mb is not None
                        and accepted_memory_mb != expected_memory_mb
                    )
                )
                if pricing_changed and not confirm_price_change:
                    raise ServiceError(
                        409,
                        "PRICE_CHANGED",
                        (
                            "Pricing changed after this quote was generated. "
                            "Review the updated quote and confirm deployment."
                        ),
                        details={
                            "updated_quote": accepted_quote,
                            "expected_pricing_version": expected_pricing_version,
                            "expected_policy_version": expected_policy_version,
                            "expected_hourly_usd": expected_hourly_usd,
                        },
                    )
                current_balance = self._available_funding_balance(
                    connection, user["id"]
                )
                required_balance = self.billing.minimum_deployment_balance(
                    accepted_quote["totals"]["per_hour_usd"]
                )
                if current_balance < required_balance:
                    raise _reserve_error(current_balance, required_balance)
                vcpus = int(accepted_resources["vcpus"])
                memory_mb = int(accepted_resources["memory_mb"])
                accepted_snapshot["accepted_quote"] = {
                    "quote_id": accepted_quote["quote_id"],
                    "quoted_at": self._iso(now),
                    "accepted_hourly_usd": accepted_quote["totals"][
                        "per_hour_usd"
                    ],
                    "quoted_pricing_version": accepted_quote[
                        "pricing_version"
                    ],
                    "quoted_policy_version": accepted_quote[
                        "policy_version"
                    ],
                    "client_expected_pricing_version": expected_pricing_version,
                    "client_expected_policy_version": expected_policy_version,
                    "client_expected_hourly_usd": expected_hourly_usd,
                    "price_change_confirmed": pricing_changed
                    and confirm_price_change,
                }
                accepted_image_digest = (
                    current_decision.details.get("registry_digest")
                    or current_template["image_digest"]
                )
                if placeholder_key is not None:
                    connection.execute(
                        """
                        INSERT INTO ssh_keys(
                            id, user_id, name, public_key, fingerprint,
                            created_at, managed_kind
                        ) VALUES (?, ?, ?, ?, ?, ?, 'browser-only')
                        """,
                        (
                            placeholder_key[0],
                            user["id"],
                            "Browser access only (no personal SSH key)",
                            placeholder_key[1],
                            placeholder_key[2],
                            now,
                        ),
                    )
                    deployment_ssh_key_id = placeholder_key[0]
                    deployment_ssh_public_key = placeholder_key[1]
                else:
                    if ssh_key is None:
                        raise ServiceError(
                            503,
                            "SSH_KEY_UNAVAILABLE",
                            "The selected SSH key is unavailable",
                        )
                    deployment_ssh_key_id = str(ssh_key["id"])
                    deployment_ssh_public_key = str(
                        ssh_key["public_key"]
                    )
                if name_source == "automatic":
                    reservation = None
                    if name_reservation_token:
                        reservation_lock = (
                            " FOR UPDATE"
                            if getattr(self.database, "backend", "sqlite")
                            == "postgresql"
                            else ""
                        )
                        reservation = connection.execute(
                            "SELECT * FROM instance_name_reservations "
                            "WHERE id = ? AND user_id = ?"
                            + reservation_lock,
                            (name_reservation_token, user["id"]),
                        ).fetchone()
                    if reservation is not None and reservation["deployed_at"] is None:
                        name = str(reservation["name"])
                        connection.execute(
                            "UPDATE instance_name_reservations "
                            "SET deployed_at = ? WHERE id = ?",
                            (now, reservation["id"]),
                        )
                    else:
                        name, _base = self._allocate_automatic_name_in_transaction(
                            connection,
                            user_id=str(user["id"]),
                            base_name=self._instance_name_base(template["id"]),
                            now=now,
                        )
                capabilities_json = current_template["capabilities_json"]
                selected_limits = (model_snapshot.get("configuration") or {}).get("limits", {})
                if template_id == "pytorch-finetune" and selected_limits.get("guided_training") is True:
                    capabilities = json.loads(capabilities_json or "[]")
                    if "application-proxy" not in capabilities:
                        capabilities_json = json.dumps([*capabilities, "application-proxy"])
                if (
                    inference_enabled_for(self.config, user["id"], model_id)
                    and matched_profile(model_id, current_contract, gpu_count)
                ):
                    if env:
                        raise ServiceError(
                            400, "MANAGED_RUNTIME_ENV_UNSUPPORTED",
                            "Managed inference uses the qualified runtime environment. Remove custom deployment variables.",
                        )
                    qualification_contract = {**qualification_contract, "managed_inference": True}
                if image_release:
                    qualification_contract = image_contract(
                        self.config, user["id"], offer["host_id"], model_id, gpu_count, qualification_contract,
                        configuration_id=model_configuration_id,
                    )
                    if qualification_contract.get("image_studio") != image_release:
                        raise ServiceError(409, "MODEL_CONFIGURATION_UNAVAILABLE",
                                           "Image Studio access changed. Review the current hardware and models.")
                    pinned = qualification_contract["cache_revisions"]
                    model_cache_ids = list(pinned)
                    self._require_model_cache(overview, offer["host_id"], model_cache_ids, pinned)
                    model_snapshot["configuration"] = {
                        **model_snapshot["configuration"], "cache_ids": model_cache_ids,
                        "image_studio": image_release, "image_features": qualification_contract["image_features"],
                        "sdxl_terms": payload["sdxl_terms"], "terms_accepted_at": self._now(),
                    }
                if template_id == "comfyui-video":
                    qualification_contract = _portable_project_contract(
                        self.config, user["id"], offer["host_id"], model_id, gpu_count, qualification_contract,
                    )
                    qualification_contract = editor_contract(
                        self.config, user["id"], offer["host_id"], model_id, gpu_count, qualification_contract,
                    )
                    if require_studio and not complete_studio_package(
                        studio_package(self.config, offer["host_id"], model_id, gpu_count, qualification_contract),
                        qualification_contract,
                    ):
                        raise ServiceError(409, "MODEL_CONFIGURATION_UNAVAILABLE",
                                           "This Video Studio package changed. Review hardware and access again.")
                    if (compact_workspace(offer["host_id"], model_id, gpu_count)
                            and not qualification_contract.get("creator_editor")):
                        raise ServiceError(409, "MODEL_CONFIGURATION_UNAVAILABLE",
                                           "Choose an eligible Video Studio configuration and review a new quote.")
                    if qualification_contract.get("creator_editor"):
                        pinned = qualification_contract["cache_revisions"]
                        extras = [key for key in pinned if key not in model_cache_ids]
                        if extras:
                            model_cache_ids = [*model_cache_ids, *extras]
                            self._require_model_cache(overview, offer["host_id"], model_cache_ids, pinned)
                            model_snapshot["configuration"] = {
                                **model_snapshot["configuration"], "cache_ids": model_cache_ids,
                            }
                connection.execute(
                    """
                    INSERT INTO deployments(
                        id, user_id, offer_public_id, host_id, model,
                        template_id, name, gpu_count, vcpus, memory_mb,
                        storage_gb, image, ssh_key_id, status, status_reason,
                        infra_idempotency_key, pricing_json, template_version,
                        image_digest, qualification_json, workspace_path_id,
                        capabilities_json, model_id, model_snapshot_json,
                        model_cache_id, model_cache_ids_json, public_ssh_route,
                        funding_mode, name_source, created_at, updated_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        'REQUESTING', 'contacting_scheduler', ?, ?, ?, ?, ?, ?, ?
                        , ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        deployment_id,
                        user["id"],
                        offer["public_id"],
                        offer["host_id"],
                        offer["model"],
                        template["id"],
                        name,
                        gpu_count,
                        vcpus,
                        memory_mb,
                        storage_gb,
                        current_template["image"],
                        deployment_ssh_key_id,
                        infra_idempotency,
                        json.dumps(accepted_snapshot, sort_keys=True),
                        current_template["template_version"],
                        accepted_image_digest,
                        json.dumps(
                            qualification_contract,
                            sort_keys=True,
                        ),
                        workspace_path_id,
                        capabilities_json,
                        model_id or None,
                        json.dumps(model_snapshot, sort_keys=True),
                        str(model_snapshot.get("cache_id") or "") or None,
                        json.dumps(model_cache_ids),
                        public_ssh_route,
                        "REAL",
                        name_source,
                        now,
                        now,
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, 'deployment_requested', ?, ?)
                    """,
                    (
                        deployment_id,
                        "Customer deployment request queued for the scheduler",
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "instance.deploy_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "gpu_count": gpu_count,
                        "vcpus": vcpus,
                        "memory_mb": memory_mb,
                        "storage_gb": storage_gb,
                        "template_id": template_id,
                        "pricing_version": accepted_quote["pricing_version"],
                        "hourly_usd": accepted_quote["totals"][
                            "per_hour_usd"
                        ],
                        "price_change_confirmed": pricing_changed
                        and confirm_price_change,
                    },
                    now=now,
                )
        finally:
            connection.close()

        request = {
            "owner": f"customer:{user['id']}",
            "name": name,
            "image": qualification_contract["image"],
            "gpu_count": gpu_count,
            "gpu_uuids": accepted_gpu_uuids[:gpu_count],
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "storage_gb": storage_gb,
            "ssh_public_key": deployment_ssh_public_key,
            "access_path_id": workspace_path_id,
            "env": env,
            "preferred_host": offer["host_id"],
            "same_model_only": not self._is_mixed_offer(offer),
            "model_id": model_id or None,
            "model_cache_ids": model_cache_ids,
            "included_resources_effective_at": accepted_snapshot.get("policy", {}).get(
                "included_resources_effective_at"
            ),
            "adaptive_cpu_effective_at": accepted_snapshot.get("policy", {}).get("adaptive_cpu_effective_at"),
            SYSTEM_RAM_POLICY_KEY: accepted_snapshot.get("policy", {}).get(SYSTEM_RAM_POLICY_KEY),
            "stop_mode": (
                "storage_only"
                if int(accepted_snapshot.get("engine_version") or 1) >= 4
                else "retained_compute"
            ),
            "template_qualification": qualification_contract,
        }
        try:
            created = self.infra.create_instance(request, infra_idempotency)
        except InfraError as error:
            message = (
                "GPU or included SSD availability changed. Refresh the offer and review the current quote."
                if error.status == 409
                else "The scheduler could not accept this deployment."
            )
            connection = self._connection()
            rejected_event_id = 0
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE deployments
                        SET status = 'FAILED', status_reason = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (message, self._now(), deployment_id),
                    )
                    rejected_event = connection.execute(
                        """
                        INSERT INTO deployment_events(
                            deployment_id, kind, message, created_at
                        ) VALUES (?, 'deployment_rejected', ?, ?)
                        RETURNING id
                        """,
                        (deployment_id, message, self._now()),
                    ).fetchone()
                    rejected_event_id = int(rejected_event["id"])
                    self._queue_account_notification(
                        connection,
                        user,
                        template="deployment_failed",
                        variables={
                            "display_name": user["display_name"],
                            "deployment_id": deployment_id,
                            "deployment_name": name,
                            "detail": message,
                        },
                        deduplication_key=f"deployment_failed:{deployment_id}",
                        now=self._now(),
                    )
            finally:
                connection.close()
            self.lifecycle_hub.publish(
                str(user["id"]),
                {
                    "event_id": rejected_event_id,
                    "deployment_id": deployment_id,
                    "status": "FAILED",
                    "status_reason": self._customer_status_reason("FAILED"),
                    "updated_at": self._iso(self._now()),
                    "ready_at": None,
                    "terminated_at": None,
                },
            )
            raise ServiceError(
                409 if error.status == 409 else 503,
                "OFFER_CHANGED" if error.status == 409 else "SCHEDULER_UNAVAILABLE",
                message,
            ) from error

        now = self._now()
        connection = self._connection()
        published_event: dict[str, Any] | None = None
        public_result: dict[str, Any] | None = None
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE deployments
                    SET infra_instance_id = ?, allocation_id = ?, status = ?,
                        status_reason = ?, gpu_uuids_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        created["id"],
                        created["allocation_id"],
                        created["status"],
                        created.get("status_reason"),
                        json.dumps(
                            sorted(gpu["gpu_uuid"] for gpu in created["gpus"])
                        ),
                        now,
                        deployment_id,
                    ),
                )
                event_row = connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, 'scheduler_reserved', ?, ?)
                    RETURNING id
                    """,
                    (
                        deployment_id,
                        "Scheduler atomically reserved the requested resources",
                        now,
                    ),
                ).fetchone()
                self._audit(
                    connection,
                    "instance.deploy_accepted",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": created["status"]},
                    now=now,
                )
                self._queue_account_notification(
                    connection,
                    user,
                    template="deployment_confirmed",
                    variables={
                        "display_name": user["display_name"],
                        "deployment_id": deployment_id,
                        "deployment_name": name,
                    },
                    deduplication_key=f"deployment_confirmed:{deployment_id}",
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?", (deployment_id,)
                ).fetchone()
                public_result = self._deployment_public(
                    connection, row, created
                )
                published_event = {
                    "event_id": int(event_row["id"]),
                    "deployment_id": deployment_id,
                    "status": created["status"],
                    "status_reason": self._customer_status_reason(
                        created["status"], created.get("status_reason")
                    ),
                    "updated_at": self._iso(now),
                    "ready_at": None,
                    "terminated_at": None,
                }
        finally:
            connection.close()
        if published_event is not None:
            self.lifecycle_hub.publish(str(user["id"]), published_event)
        assert public_result is not None
        return public_result

    def list_instances(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        overview = self._overview()
        live_by_id = {
            item["id"]: item for item in overview.get("instances", [])
        }
        now = self._now()
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? ORDER BY created_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            self._refresh_live_statuses(
                connection, rows, live_by_id, now, fleet_overview=overview
            )
            return {
                "instances": [
                    self._deployment_public(
                        connection,
                        row,
                        live_by_id.get(row["infra_instance_id"] or ""),
                    )
                    for row in rows
                ]
            }
        finally:
            connection.close()

    def subscribe_lifecycle(
        self, auth: dict[str, Any]
    ) -> tuple[LifecycleSubscription, dict[str, Any]]:
        """Create a bounded account-scoped stream subscription and snapshot."""
        user = self._require_user(auth)
        subscription = self.lifecycle_hub.subscribe(str(user["id"]))
        if subscription is None:
            raise ServiceError(
                429,
                "TOO_MANY_EVENT_STREAMS",
                "Too many live update connections are open for this account. Close an old browser tab and retry.",
            )
        try:
            snapshot = self.list_instances(auth)
            connection = self._connection()
            try:
                cursor_row = connection.execute(
                    """
                    SELECT COALESCE(MAX(e.id), 0) AS event_cursor
                    FROM deployment_events e
                    JOIN deployments d ON d.id = e.deployment_id
                    WHERE d.user_id = ?
                    """,
                    (user["id"],),
                ).fetchone()
                snapshot["event_cursor"] = int(
                    cursor_row["event_cursor"] if cursor_row else 0
                )
            finally:
                connection.close()
            return subscription, snapshot
        except BaseException:
            self.lifecycle_hub.unsubscribe(subscription)
            raise

    def _live_owned_deployment(
        self,
        auth: dict[str, Any],
        deployment_id: str,
    ) -> tuple[sqlite3.Row, dict[str, Any] | None]:
        connection = self._connection()
        try:
            row = self._owned_deployment(connection, auth, deployment_id)
            infra_id = row["infra_instance_id"]
        finally:
            connection.close()
        if not infra_id:
            return row, None
        try:
            live = self.infra.instance(infra_id)
        except InfraError as error:
            if error.status == 404:
                live = None
            else:
                raise ServiceError(
                    503,
                    "INFRA_UNAVAILABLE",
                    "Instance state is temporarily unavailable",
                ) from error
        if live is not None:
            connection = self._connection()
            try:
                self._refresh_live_statuses(
                    connection,
                    [row],
                    {str(row["infra_instance_id"]): live},
                    self._now(),
                )
                row = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?",
                    (deployment_id,),
                ).fetchone()
            finally:
                connection.close()
        return row, live

    def instance_detail(
        self, auth: dict[str, Any], deployment_id: str
    ) -> dict[str, Any]:
        row, live = self._live_owned_deployment(auth, deployment_id)
        overview = self._overview()
        infra_events = [
            event
            for event in overview.get("events", [])
            if row["infra_instance_id"]
            and event.get("instance_id") == row["infra_instance_id"]
            and event.get("kind")
            in {
                "gpu_release_confirmed",
                "instance_ready",
                "instance_failed",
                "instance_terminated",
                "gpu_released",
                "compute_released_storage_retained",
            }
        ]
        connection = self._connection()
        try:
            policy_row = self._standard_policy(connection)
            payload = self._deployment_public(
                connection,
                row,
                live,
                include_events=True,
            )
        finally:
            connection.close()
        payload["infrastructure_events"] = [
            {
                "kind": event.get("kind"),
                "message": {
                    "gpu_release_confirmed": "Selected GPU resources were released after confirmed cleanup.",
                    "instance_ready": "Host verification passed and the instance is ready.",
                    "instance_failed": "Host provisioning did not complete; resources remain protected until cleanup is confirmed.",
                    "instance_terminated": "Instance resources were permanently removed.",
                    "gpu_released": "Selected GPUs were released for independent mining or another qualified instance.",
                    "compute_released_storage_retained": "Compute was released and encrypted storage was retained.",
                }.get(
                    str(event.get("kind") or ""),
                    "A scheduler lifecycle confirmation was recorded.",
                ),
                "created_at": self._iso(event.get("created_at")),
            }
            for event in infra_events
        ]
        if payload["status"] == "STOPPED" and not payload["pricing"].get(
            "policy", {}
        ).get("gpu_rental_charged_while_stopped"):
            compatible_gpus = [
                gpu
                for gpu in overview.get("gpus", [])
                if gpu.get("host_id") == row["host_id"]
                and gpu.get("model") == row["model"]
                and gpu.get("state") in {"MINING", "AVAILABLE"}
                and gpu.get("commercial_qualified")
                and gpu.get("health_status") in {"ok", "warning", "unknown"}
                and not gpu.get("instance_id")
                and not gpu.get("orphaned_local_claim")
            ]
            capacity = self._standard_capacity_index(
                overview, policy_row
            ).get(str(row["host_id"]), {})
            free_cpu = int(capacity.get("free_cpu") or 0)
            free_memory = int(capacity.get("free_memory_mb") or 0)
            required_cpu = int(row["vcpus"])
            required_memory = int(row["memory_mb"])
            resources_compatible = (
                free_cpu >= required_cpu and free_memory >= required_memory
            )
            compatible = (
                len(compatible_gpus) >= int(row["gpu_count"])
                and resources_compatible
            )
            if len(compatible_gpus) < int(row["gpu_count"]):
                restart_message = (
                    "No compatible GPU set is currently available on the "
                    "storage host. Your files remain accessible and no GPU "
                    "rental is charged while you wait."
                )
            elif not resources_compatible:
                restart_message = (
                    "Compatible GPUs are present, but the host cannot restore "
                    f"the retained {required_cpu} vCPU / "
                    f"{required_memory // 1024} GiB RAM configuration now. "
                    "Your files remain accessible and no GPU rental is charged "
                    "while you wait."
                )
            else:
                restart_message = (
                    "Compatible GPUs and sufficient CPU/RAM are currently "
                    "available on the storage host."
                )
            payload["restart_availability"] = {
                "compatible": compatible,
                "required_gpu_count": int(row["gpu_count"]),
                "available_compatible_gpu_count": len(compatible_gpus),
                "gpu_model": row["model"],
                "host_relation": "original_storage_host",
                "price_snapshot_preserved": True,
                "price_confirmation_required": False,
                "required_vcpus": required_cpu,
                "required_memory_mb": required_memory,
                "available_vcpus": free_cpu,
                "available_memory_mb": free_memory,
                "message": restart_message,
            }
        if any(
            event.get("kind") == "gpu_release_confirmed"
            for event in infra_events
        ) and payload["progress"][1]["state"] != "complete":
            payload["progress"][1]["state"] = "complete"
            payload["progress"][2]["state"] = (
                "complete" if payload["progress"][2]["state"] == "complete" else "active"
            )
        return payload

    def instance_metrics(
        self, auth: dict[str, Any], deployment_id: str
    ) -> dict[str, Any]:
        row, _live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_READY", "Telemetry is available after provisioning starts"
            )
        live = _live or {}
        ready = self._timestamp(live.get("ready_at"))
        current = (ready is not None and live.get("status") == "READY"
                   and live.get("id") == row["infra_instance_id"])
        # The controller timestamps GPU inventory and running-container samples
        # at heartbeat ingestion. Read the claim first, then correlate its
        # heartbeat with this deployment's own measured running intervals.
        overview = self._overview() if current else {}
        try:
            metrics_payload = self.infra.metrics(row["infra_instance_id"]) if current else {}
        except InfraError as error:
            raise ServiceError(
                503, "TELEMETRY_UNAVAILABLE", "Telemetry is temporarily unavailable"
            ) from error
        now = self._now()
        samples = (metrics_payload.get("metrics", [])
                   if metrics_payload.get("instance_id") == row["infra_instance_id"] else [])
        rows = sorted(
            (item for item in samples if item.get("running") and ready is not None
             and ready + 1 <= (self._timestamp(item.get("collected_at")) or 0) <= now),
            key=lambda item: float(item["collected_at"]),
        )[-120:]
        output = []
        previous = None
        entitled_vcpus = max(1, int(row["vcpus"] or 1))
        for item in rows:
            detail = item.get("detail") or {}
            rx = detail.get("network_rx_bytes")
            tx = detail.get("network_tx_bytes")
            upload_mbps = None
            download_mbps = None
            network_rate_reason = None
            if previous is not None:
                elapsed = float(item["collected_at"]) - float(
                    previous["collected_at"]
                )
                if elapsed > 0:
                    previous_detail = previous.get("detail") or {}
                    if (
                        rx is not None
                        and previous_detail.get("network_rx_bytes") is not None
                    ):
                        delta = float(rx) - float(
                            previous_detail["network_rx_bytes"]
                        )
                        if delta >= 0:
                            download_mbps = (
                                delta * 8 / elapsed / 1_000_000
                            )
                        else:
                            network_rate_reason = (
                                "Network counter reset; the next interval will "
                                "establish a fresh rate."
                            )
                    if (
                        tx is not None
                        and previous_detail.get("network_tx_bytes") is not None
                    ):
                        delta = float(tx) - float(
                            previous_detail["network_tx_bytes"]
                        )
                        if delta >= 0:
                            upload_mbps = delta * 8 / elapsed / 1_000_000
                        else:
                            network_rate_reason = (
                                "Network counter reset; the next interval will "
                                "establish a fresh rate."
                            )
            raw_cpu_percent = item.get("cpu_percent")
            normalized_cpu_percent = (
                max(0.0, float(raw_cpu_percent) / entitled_vcpus)
                if raw_cpu_percent is not None
                else None
            )
            output.append(
                {
                    "collected_at": self._iso(item["collected_at"]),
                    "container_state": item.get("container_state"),
                    "running": bool(item.get("running")),
                    "cpu_percent": normalized_cpu_percent,
                    "cpu_raw_percent": raw_cpu_percent,
                    "cpu_vcpus_entitled": entitled_vcpus,
                    "memory_mb": item.get("memory_mb"),
                    "memory_limit_mb": int(row["memory_mb"]),
                    "storage_used_bytes": item.get("storage_used_bytes"),
                    "storage_limit_bytes": int(row["storage_gb"])
                    * 1024**3,
                    "pids": item.get("pids"),
                    "network_rx_bytes": rx,
                    "network_tx_bytes": tx,
                    "upload_mbps": (
                        round(upload_mbps, 3)
                        if upload_mbps is not None
                        else None
                    ),
                    "download_mbps": (
                        round(download_mbps, 3)
                        if download_mbps is not None
                        else None
                    ),
                    "network_rate_reason": network_rate_reason,
                }
            )
            previous = item
        gpu_uuids = set(json.loads(row["gpu_uuids_json"] or "[]"))
        gpu_uuids &= {g.get("gpu_uuid") for g in live.get("gpus", [])}
        # Inventory is collected before container stats. Discard the first
        # running heartbeat after each READY transition, which can straddle
        # the handoff. The overview serializes timestamps to whole seconds.
        confirmed = {int(item["collected_at"]) for item in rows[1:]}
        gpu_telemetry = []
        for gpu in overview.get("gpus", []):
            if (gpu.get("uuid") not in gpu_uuids or gpu.get("state") != "RENTED"
                    or gpu.get("instance_id") != row["infra_instance_id"]
                    or gpu.get("host_id") != live.get("host_id")
                    or gpu.get("orphaned_local_claim")):
                continue
            collected_value = gpu.get("telemetry_collected_at")
            collected_at = self._timestamp(collected_value)
            if collected_at is None or int(collected_at) not in confirmed:
                continue
            age_seconds = now - collected_at
            if not 0 <= age_seconds <= 60:
                continue
            quality = str(
                gpu.get("gpu_utilization_quality") or "unverified"
            )
            effective_utilization = gpu.get("gpu_utilization_percent")
            if quality in {"unreliable", "unavailable"}:
                effective_utilization = None
            gpu_telemetry.append(
                {
                    "model": gpu.get("model"),
                    "utilization_percent": effective_utilization,
                    "utilization_reported_percent": gpu.get(
                        "gpu_utilization_reported_percent"
                    ),
                    "utilization_status": quality,
                    "utilization_reason": gpu.get(
                        "gpu_utilization_reason"
                    ),
                    "memory_utilization_percent": gpu.get(
                        "gpu_memory_utilization_percent"
                    ),
                    "vram_used_mb": gpu.get("vram_used_mb"),
                    "vram_total_mb": gpu.get("vram_mb"),
                    "temperature_c": gpu.get("temperature_c"),
                    "power_draw_w": gpu.get("power_draw_w"),
                    "power_limit_w": gpu.get("power_limit_w"),
                    "performance_state": gpu.get(
                        "gpu_performance_state"
                    ),
                    "sm_clock_mhz": gpu.get("gpu_sm_clock_mhz"),
                    "memory_clock_mhz": gpu.get(
                        "gpu_memory_clock_mhz"
                    ),
                    "compute_process_count": gpu.get(
                        "gpu_compute_process_count"
                    ),
                    "state": gpu.get("state"),
                    "collected_at": collected_value,
                    "age_seconds": (
                        round(age_seconds, 3)
                        if age_seconds is not None
                        else None
                    ),
                    "current": (
                        age_seconds is not None and age_seconds <= 60.0
                    ),
                }
            )
        gpu_sample_times = [
            self._timestamp(item.get("collected_at"))
            for item in gpu_telemetry
        ]
        gpu_sample_times = [
            value for value in gpu_sample_times if value is not None
        ]
        metric_sample_times = [
            value
            for value in (
                self._timestamp(item.get("collected_at"))
                for item in output
            )
            if value is not None
        ]
        sampled_at = max(
            metric_sample_times + gpu_sample_times, default=None
        )
        return {
            "deployment_id": deployment_id,
            "metrics": output,
            "gpu": gpu_telemetry,
            "latest": output[-1] if output else None,
            "sampled_at": self._iso(sampled_at),
            "limits": {
                "vcpus": entitled_vcpus,
                "memory_mb": int(row["memory_mb"]),
                "storage_bytes": int(row["storage_gb"]) * 1024**3,
            },
            "refresh_after_s": 15,
        }

    def instance_logs(
        self, auth: dict[str, Any], deployment_id: str, tail: int = 200
    ) -> dict[str, Any]:
        row, _live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(409, "NOT_READY", "Logs are not available yet")
        try:
            result = self.infra.logs(row["infra_instance_id"], tail=tail)
        except InfraError as error:
            raise ServiceError(
                503, "LOGS_UNAVAILABLE", "Instance logs are temporarily unavailable"
            ) from error
        if result.get("error") or result.get("command_id"):
            raise ServiceError(
                503, "LOGS_PENDING", "The host agent is still collecting bounded logs"
            )
        return {
            "deployment_id": deployment_id,
            "logs": str(result.get("logs") or ""),
        }

    def _transition_deployment(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        action: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
        confirm: bool = False,
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        row, live = self._live_owned_deployment(auth, deployment_id)
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_PROVISIONED", "The scheduler has not accepted this instance"
            )
        status = (live or {}).get("status") or row["status"]
        if status in {"TERMINATED", "FAILED"} and action != "terminate":
            raise ServiceError(
                409, "INSTANCE_TERMINATED", "This instance has permanently ended"
            )
        if action == "terminate" and not confirm:
            raise ServiceError(
                400,
                "DATA_LOSS_ACKNOWLEDGEMENT_REQUIRED",
                (
                    "Confirm that all local instance data will be permanently "
                    "deleted before terminating"
                ),
            )
        if action == "start":
            self._require_beta_provisioning_allowed(user)
            model_cache_ids = json.loads(row["model_cache_ids_json"] or "[]")
            if model_cache_ids:
                overview = self._overview()
                host = next(
                    (
                        item
                        for item in overview.get("hosts", [])
                        if item.get("host_id") == row["host_id"]
                    ),
                    None,
                )
                cache_entries = self._host_cache_entries(host)
                cache_revisions = json.loads(row["qualification_json"] or "{}").get("cache_revisions") or {}
                missing_cache = [
                    str(cache_id)
                    for cache_id in model_cache_ids
                    if not self._model_cache_entry_ready(
                        cache_entries.get(str(cache_id)), cache_revisions.get(cache_id),
                    )
                ]
                if missing_cache:
                    raise ServiceError(
                        409,
                        "MODEL_CACHE_UNAVAILABLE",
                        (
                            "Start requires the immutable shared model cache "
                            "on the original host. Wait for cache preparation "
                            "or ask an operator to restore: "
                            + ", ".join(sorted(missing_cache))
                        ),
                    )
            hourly = self._resource_estimate(
                json.loads(row["pricing_json"]),
                gpu_count=row["gpu_count"],
                vcpus=row["vcpus"],
                memory_mb=row["memory_mb"],
                storage_gb=row["storage_gb"],
            )["hourly_usd"]
            connection = self._connection()
            try:
                balance = self.billing.spendable_balance_usd(
                    connection, user["id"]
                )
            finally:
                connection.close()
            required = self.billing.minimum_deployment_balance(hourly)
            if (
                self.config.get("balance_enforcement", True)
                and balance < required
            ):
                raise _reserve_error(balance, required)
        if status == {
            "stop": "STOPPED",
            "start": "READY",
            "terminate": "TERMINATED",
        }[action]:
            connection = self._connection()
            try:
                return self._deployment_public(connection, row, live)
            finally:
                connection.close()
        try:
            accepted = self.infra.transition(row["infra_instance_id"], action)
        except InfraError as error:
            raise ServiceError(
                409 if error.status == 409 else 503,
                "TRANSITION_REJECTED"
                if error.status == 409
                else "SCHEDULER_UNAVAILABLE",
                (
                    "The instance cannot move to that state now. Refresh and review its current status."
                    if error.status == 409
                    else "The lifecycle service is temporarily unavailable. No further action was taken."
                ),
            ) from error
        now = self._now()
        connection = self._connection()
        published_event: dict[str, Any] | None = None
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE deployments
                    SET status = ?, status_reason = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        accepted.get("status") or row["status"],
                        accepted.get("status_reason")
                        or f"{action}_requested",
                        now,
                        deployment_id,
                        user["id"],
                    ),
                )
                if action != "start":
                    self._revoke_workspace_rows(
                        connection,
                        reason=f"instance_{action}_requested",
                        deployment_id=deployment_id,
                        now=now,
                    )
                event_row = connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (?, ?, ?, ?)
                    RETURNING id
                    """,
                    (
                        deployment_id,
                        f"{action}_requested",
                        {
                            "stop": "Stop requested through the authoritative scheduler",
                            "start": "Start requested through the authoritative scheduler",
                            "terminate": "Permanent termination requested through the authoritative scheduler",
                        }[action],
                        now,
                    ),
                ).fetchone()
                self._audit(
                    connection,
                    f"instance.{action}_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "previous_status": status,
                        "accepted_status": accepted.get("status"),
                        "data_loss_acknowledged": confirm,
                    },
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM deployments WHERE id = ?",
                    (deployment_id,),
                ).fetchone()
                accepted_live = {
                    **(live or {}),
                    "status": accepted.get("status") or row["status"],
                    "status_reason": accepted.get("status_reason")
                    or f"{action}_requested",
                }
                result = self._deployment_public(
                    connection, updated, accepted_live
                )
                accepted_status = str(
                    accepted.get("status") or row["status"]
                )
                published_event = {
                    "event_id": int(event_row["id"]),
                    "deployment_id": deployment_id,
                    "status": accepted_status,
                    "status_reason": self._customer_status_reason(
                        accepted_status,
                        accepted.get("status_reason") or f"{action}_requested",
                    ),
                    "updated_at": self._iso(now),
                    "ready_at": None,
                    "terminated_at": None,
                }
        finally:
            connection.close()
        self._notify_gateway_revocation(
            deployment_id=deployment_id,
            reason=f"instance_{action}_requested",
        )
        self._refresh_balance_notifications(str(user["id"]))
        if published_event is not None:
            self.lifecycle_hub.publish(str(user["id"]), published_event)
        return result

    def stop_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "stop",
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def start_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "start",
            ip_hash=ip_hash,
            user_agent=user_agent,
        )

    def terminate_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        acknowledge_data_loss: bool,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        return self._transition_deployment(
            auth,
            deployment_id,
            "terminate",
            ip_hash=ip_hash,
            user_agent=user_agent,
            confirm=bool(acknowledge_data_loss),
        )

    def restart_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth, deploy=True)
        row, live = self._live_owned_deployment(auth, deployment_id)
        status = (live or {}).get("status") or row["status"]
        if status != "READY":
            raise ServiceError(
                409,
                "INSTANCE_NOT_RUNNING",
                "Only a running instance can be restarted",
            )
        now = self._now()
        job_id = f"rst-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    DELETE FROM restart_jobs
                    WHERE deployment_id = ? AND state IN ('COMPLETED', 'FAILED')
                    """,
                    (deployment_id,),
                )
                existing = connection.execute(
                    "SELECT * FROM restart_jobs WHERE deployment_id = ?",
                    (deployment_id,),
                ).fetchone()
                if existing is not None:
                    return {
                        "deployment_id": deployment_id,
                        "restart": {
                            "id": existing["id"],
                            "state": existing["state"],
                        },
                    }
                connection.execute(
                    """
                    INSERT INTO restart_jobs(
                        id, deployment_id, user_id, state, requested_at, updated_at
                    ) VALUES (?, ?, ?, 'STOP_REQUESTED', ?, ?)
                    """,
                    (job_id, deployment_id, user["id"], now, now),
                )
                self._revoke_workspace_rows(
                    connection,
                    reason="instance_restart_requested",
                    deployment_id=deployment_id,
                    now=now,
                )
                self._audit(
                    connection,
                    "instance.restart_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    now=now,
                )
        finally:
            connection.close()
        try:
            self.infra.transition(row["infra_instance_id"], "stop")
        except InfraError as error:
            connection = self._connection()
            try:
                connection.execute(
                    """
                    UPDATE restart_jobs
                    SET state = 'FAILED', error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (str(error), self._now(), job_id),
                )
            finally:
                connection.close()
            raise ServiceError(
                503, "RESTART_FAILED", "The restart could not be queued"
            ) from error
        connection = self._connection()
        restart_event_id = 0
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE restart_jobs
                    SET state = 'WAITING_STOP', updated_at = ?
                    WHERE id = ?
                    """,
                    (self._now(), job_id),
                )
                event_row = connection.execute(
                    """
                    INSERT INTO deployment_events(
                        deployment_id, kind, message, created_at
                    ) VALUES (
                        ?, 'restart_requested',
                        'Restart requested while preserving the encrypted workspace', ?
                    ) RETURNING id
                    """,
                    (deployment_id, self._now()),
                ).fetchone()
                restart_event_id = int(event_row["id"])
        finally:
            connection.close()
        self._notify_gateway_revocation(
            deployment_id=deployment_id,
            reason="instance_restart_requested",
        )
        self.lifecycle_hub.publish(
            str(user["id"]),
            {
                "event_id": restart_event_id,
                "deployment_id": deployment_id,
                "status": "RESTARTING",
                "status_reason": self._customer_status_reason("RESTARTING"),
                "updated_at": self._iso(self._now()),
                "ready_at": None,
                "terminated_at": None,
            },
        )
        return {
            "deployment_id": deployment_id,
            "restart": {
                "id": job_id,
                "state": "WAITING_STOP",
                "message": (
                    "Restart queued. The scheduler will start the instance only "
                    "after confirmed stop."
                ),
            },
        }

    def billing_summary(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            self._sync_usage_and_ledger()
        except InfraError:
            # The stored real and promotional ledgers remain visible if the
            # controller is briefly unavailable. No inferred usage is charged.
            pass
        connection = self._connection()
        try:
            policy_row = self._standard_policy(connection)
            usage = connection.execute(
                """
                SELECT u.*, d.name AS deployment_name, d.template_id, d.host_id, d.model_id,
                       d.qualification_json, d.model_snapshot_json
                FROM usage_snapshots u
                JOIN deployments d ON d.id = u.deployment_id
                WHERE u.user_id = ? AND d.funding_mode = 'REAL'
                ORDER BY u.started_at DESC LIMIT 200
                """,
                (user["id"],),
            ).fetchall()
            open_cost = sum(
                float(row["cost_usd"] or 0)
                for row in usage
                if row["stopped_at"] is None
            )
            billable_rows = connection.execute(
                """
                SELECT * FROM deployments
                WHERE user_id = ? AND funding_mode = 'REAL'
                  AND status IN (
                      'READY', 'STOPPING', 'STOPPED', 'STARTING', 'INTERRUPTED'
                  )
                """,
                (user["id"],),
            ).fetchall()
        finally:
            connection.close()
        current_spending_totals = {
            "per_minute_usd": 0.0,
            "per_hour_usd": 0.0,
            "per_24h_usd": 0.0,
            "per_30d_usd": 0.0,
        }
        billable_count = 0
        for deployment in billable_rows:
            quote = self._deployment_quote(deployment)
            totals = self._current_deployment_rates(quote, deployment["status"])
            billable_count += int(totals["per_hour_usd"] > 0)
            for key in current_spending_totals:
                current_spending_totals[key] += float(totals[key])
        current_spending_totals = {
            key: round(value, 8)
            for key, value in current_spending_totals.items()
        }
        current_spending_rate = current_spending_totals["per_hour_usd"]
        balance_notification_state: dict[str, Any] | None = None
        if current_spending_rate > 0:
            try:
                balance_notification_state = (
                    self.billing.balance_notifications.evaluate_user(user["id"])
                )
            except Exception:
                balance_notification_state = None
        estimated_remaining_seconds = (
            balance_notification_state.get("estimated_remaining_seconds")
            if balance_notification_state is not None
            else None
        )
        try:
            real_billing = self.billing.wallet_summary(
                user["id"],
                current_spending_rate_usd=current_spending_rate,
                estimated_remaining_seconds=(
                    float(estimated_remaining_seconds)
                    if estimated_remaining_seconds is not None
                    else None
                ),
            )
        except Exception:
            real_billing = {"available": False}
        if isinstance(real_billing, dict) and real_billing.get("available") is not False:
            display_balance = float(
                real_billing.get("spendable_balance_usd") or 0
            )
            display_available = float(
                real_billing.get("available_after_open_usage_usd") or 0
            )
        else:
            display_balance = 0.0
            display_available = 0.0
        if estimated_remaining_seconds is not None:
            estimated_remaining_seconds = round(
                max(0.0, float(estimated_remaining_seconds)), 3
            )
        elif current_spending_rate > 0:
            estimated_remaining_seconds = None
        if isinstance(real_billing, dict):
            real_billing["estimated_remaining_seconds"] = (
                estimated_remaining_seconds
            )
        return {
            "currency": "USD",
            "notice": (
                "Paid service credits and active promotional grants are the "
                "only customer funding sources."
            ),
            "paid_balance_usd": float(
                real_billing.get("balance_usd") or 0
                if isinstance(real_billing, dict)
                else 0
            ),
            "promotional_balance_usd": float(
                real_billing.get("promotional_balance_usd") or 0
                if isinstance(real_billing, dict)
                else 0
            ),
            "balance_usd": display_balance,
            "available_after_open_usage_usd": display_available,
            "open_usage_usd": round(float(open_cost or 0), 6),
            "current_spending_rate_usd": current_spending_rate,
            "current_spending_totals": current_spending_totals,
            "billable_reservation_count": billable_count,
            "estimated_remaining_seconds": estimated_remaining_seconds,
            "estimated_remaining_hours": (
                round(estimated_remaining_seconds / 3600, 6)
                if estimated_remaining_seconds is not None
                else None
            ),
            "included_resources_effective_at": dict(policy_row).get("included_resources_effective_at"),
            "additional_storage_rates": storage_rate_breakdown(
                policy_row["additional_storage_gib_month_usd"]
            ),
            "real": real_billing,
            "usage": [
                {
                    "id": row["usage_interval_id"],
                    "deployment_id": row["deployment_id"],
                    "deployment_name": row["deployment_name"],
                    "application_name": (_saved_product(row) or {}).get("name"),
                    "started_at": self._iso(row["started_at"]),
                    "stopped_at": self._iso(row["stopped_at"]),
                    "billable_seconds": round(
                        float(row["billable_seconds"]), 3
                    ),
                    "gpu_seconds": round(float(row["gpu_seconds"]), 3),
                    "gpu_count": row["gpu_count"],
                    "gpu_models": json.loads(row["gpu_models_json"] or "[]"),
                    "vcpus": row["vcpus"],
                    "memory_mb": row["memory_mb"],
                    "storage_gb": row["disk_gb"],
                    "cost_usd": round(float(row["cost_usd"]), 6),
                    "charge_kind": row["charge_kind"],
                    "open": row["stopped_at"] is None,
                }
                for row in usage
            ],
        }

    def billing_options(self) -> dict[str, Any]:
        return self.billing.payment_options()

    def list_billing_profiles(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return {"profiles": self.billing.list_billing_profiles(user["id"])}

    def save_billing_profile(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.save_billing_profile(user["id"], payload)
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def set_default_billing_profile(
        self, auth: dict[str, Any], profile_id: str
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.set_default_billing_profile(
                user["id"], profile_id
            )
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def archive_billing_profile(
        self, auth: dict[str, Any], profile_id: str
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.archive_billing_profile(
                user["id"], profile_id
            )
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def quote_credit_purchase(
        self, auth: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.quote(payload, user_id=user["id"])
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def create_payment_order(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.create_payment_order(
                user["id"],
                payload,
                idempotency_key=idempotency_key,
                ip_hash=ip_hash,
                user_agent=user_agent,
            )
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def list_payment_orders(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return {"orders": self.billing.list_orders(user["id"])}

    def payment_order(self, auth: dict[str, Any], order_id: str) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.get_order(user["id"], order_id)
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def reconcile_payment_order(
        self, auth: dict[str, Any], order_id: str
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            self.billing.get_order(user["id"], order_id)
            return self.billing.reconcile_order(order_id, actor="customer_return")
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def list_invoices(self, auth: dict[str, Any]) -> dict[str, Any]:
        user = self._require_user(auth)
        return {"invoices": self.billing.list_invoices(user["id"])}

    def invoice_pdf(
        self, auth: dict[str, Any], invoice_id: str
    ) -> tuple[bytes, str, str]:
        user = self._require_user(auth)
        try:
            return self.billing.download_invoice_pdf(user["id"], invoice_id)
        except BillingError as error:
            self._raise_billing(error)
        raise AssertionError("unreachable")

    def resend_invoice(
        self, auth: dict[str, Any], invoice_id: str
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        try:
            return self.billing.resend_invoice(user["id"], invoice_id)
        except BillingError as error:
            self._raise_billing(error)
            raise AssertionError("unreachable")

    def admin_invoice_pdf(
        self,
        auth: dict[str, Any],
        invoice_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> tuple[bytes, str, str]:
        actor = self._require_financial_admin(auth)
        try:
            data, filename, digest = self.billing.admin_download_invoice_pdf(
                invoice_id, actor=actor["id"]
            )
        except BillingError as error:
            self._raise_billing(error)
            raise AssertionError("unreachable")
        return data, filename, digest

    def admin_resend_invoice(
        self,
        auth: dict[str, Any],
        invoice_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.billing.admin_resend_invoice(
                invoice_id,
                actor=actor["id"],
                reason=str(payload.get("reason") or ""),
                confirmed=payload.get("confirmed") is True,
            )
        except BillingError as error:
            self._raise_billing(error)
            raise AssertionError("unreachable")

    def admin_balance_notification_settings(
        self, auth: dict[str, Any]
    ) -> dict[str, Any]:
        self._require_financial_admin(auth)
        connection = self._connection()
        try:
            settings = self.billing.balance_notifications.public_settings(connection)
            active = connection.execute(
                "SELECT count(*) FROM balance_notification_states WHERE active_usage = 1"
            ).fetchone()[0]
            by_level_rows = connection.execute(
                "SELECT current_level, count(*) AS count FROM balance_notification_states "
                "WHERE active_usage = 1 GROUP BY current_level"
            ).fetchall()
        finally:
            connection.close()
        return {
            "settings": settings,
            "active_usage_accounts": int(active or 0),
            "states_by_level": {
                str(row["current_level"]): int(row["count"])
                for row in by_level_rows
            },
            "sender": "Coresome Billing <billing@coresome.eu>",
        }

    def admin_checkout_tax_policies(
        self, auth: dict[str, Any]
    ) -> dict[str, Any]:
        self._require_financial_admin(auth)
        return self.billing.checkout_tax_policy_overview()

    def admin_activate_checkout_tax_policy(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            return self.billing.activate_checkout_tax_policy(
                payload, actor=actor["id"]
            )
        except BillingError as error:
            self._raise_billing(error)
            raise AssertionError("unreachable")

    def admin_fiscal_thresholds(
        self, auth: dict[str, Any]
    ) -> dict[str, Any]:
        self._require_financial_admin(auth)
        return self.fiscal_thresholds.overview()

    def admin_update_fiscal_threshold(
        self,
        auth: dict[str, Any],
        policy_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            result = self.fiscal_thresholds.update_policy(
                policy_id,
                payload,
                actor=actor["id"],
            )
        except FiscalThresholdError as error:
            raise ServiceError(
                error.status,
                error.code,
                str(error),
                details=error.details,
            ) from error
        policy = next(
            (
                item
                for item in result.get("policies", [])
                if item.get("id") == policy_id
            ),
            None,
        )
        if policy is not None:
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    self._audit(
                        connection,
                        "admin.fiscal_threshold_settings_updated",
                        actor_user_id=actor["id"],
                        actor_role=actor["role"],
                        target_type="fiscal_threshold_policy",
                        target_id=policy_id,
                        ip_hash=ip_hash,
                        user_agent=user_agent,
                        detail={
                            "version": policy.get("version"),
                            "threshold_amount_minor": policy.get("threshold_amount_minor"),
                            "threshold_currency": policy.get("threshold_currency"),
                            "warning_percentages": policy.get("warning_percentages"),
                            "enabled": policy.get("enabled"),
                            "evidence_ref": policy.get("evidence_ref"),
                        },
                        now=self._now(),
                    )
            finally:
                connection.close()
        return result

    def admin_update_balance_notification_settings(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            settings = self.billing.balance_notifications.update_settings(
                payload, actor=actor["id"], now=self._now()
            )
        except BalanceNotificationError as error:
            raise ServiceError(error.status, error.code, str(error)) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.balance_notification_settings_updated",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="balance_notification_settings",
                    target_id="production",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail=settings,
                    now=now,
                )
        finally:
            connection.close()
        return self.admin_balance_notification_settings(auth)

    def handle_revolut_webhook(self, raw_body: bytes, headers: Any) -> None:
        try:
            self.billing.handle_webhook(raw_body, headers)
        except BillingError as error:
            self._raise_billing(error)

    def admin_financial_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_financial_admin(auth)
        overview = self._overview()
        data = self.billing.admin_financial_overview(
            gpu_inventory=list(overview.get("gpus") or [])
        )
        summary = overview.get("summary") or {}
        data["gpu_utilization"] = {
            "summary": {
                "gpus_total": int(summary.get("gpus_total") or 0),
                "gpus_available": int(summary.get("gpus_available") or 0),
                "gpus_mining": int(summary.get("gpus_mining") or 0),
                "gpus_rented": int(summary.get("gpus_rented") or 0),
            },
            "gpus": [
                {
                    "gpu_uuid": item.get("uuid"),
                    "host_id": item.get("host_id"),
                    "model": item.get("model"),
                    "state": item.get("state"),
                    "utilization_percent": item.get("gpu_utilization_percent"),
                    "utilization_quality": item.get("gpu_utilization_quality"),
                    "power_draw_w": item.get("power_draw_w"),
                    "temperature_c": item.get("temperature_c"),
                }
                for item in overview.get("gpus") or []
            ],
        }
        return data

    def admin_financial_export(
        self,
        auth: dict[str, Any],
        dataset: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> tuple[str, bytes]:
        actor = self._require_financial_admin(auth)
        try:
            filename, payload = self.billing.export_financial_csv(dataset)
        except BillingError as error:
            self._raise_billing(error)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.financial_export",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="financial_export",
                    target_id=dataset,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"dataset": dataset, "bytes": len(payload)},
                    now=now,
                )
        finally:
            connection.close()
        return filename, payload

    def admin_refund_payment(
        self,
        auth: dict[str, Any],
        order_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        if payload.get("confirm_refund") is not True:
            raise ServiceError(
                400,
                "REFUND_CONFIRMATION_REQUIRED",
                "Explicit refund confirmation is required",
            )
        try:
            amount_minor = int(payload.get("amount_minor"))
        except (TypeError, ValueError) as error:
            raise ServiceError(
                400, "INVALID_REFUND_AMOUNT", "amount_minor must be an integer"
            ) from error
        try:
            result = self.billing.refund_payment_order(
                order_id,
                amount_minor=amount_minor,
                reason=str(payload.get("reason") or ""),
                idempotency_key=idempotency_key,
                actor=actor["id"],
            )
        except BillingError as error:
            self._raise_billing(error)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.refund_reconciled",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="payment_order",
                    target_id=order_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"refund_id": result.get("id"), "amount_minor": amount_minor},
                    now=now,
                )
        finally:
            connection.close()
        return result

    def admin_adjust_real_credit(
        self,
        auth: dict[str, Any],
        user_id: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        if payload.get("confirm_adjustment") is not True:
            raise ServiceError(
                400,
                "ADJUSTMENT_CONFIRMATION_REQUIRED",
                "Explicit adjustment confirmation is required",
            )
        if not re.fullmatch(r"[A-Za-z0-9._:-]{8,180}", idempotency_key or ""):
            raise ServiceError(
                400,
                "IDEMPOTENCY_KEY_REQUIRED",
                "A bounded Idempotency-Key header is required",
            )
        try:
            result = self.billing.manual_adjust_real_credit(
                user_id,
                amount_usd=payload.get("amount_usd"),
                entry_type=str(payload.get("entry_type") or "ADMIN_ADJUSTMENT"),
                reason=str(payload.get("reason") or ""),
                actor=actor["id"],
                idempotency_key=idempotency_key,
            )
        except BillingError as error:
            self._raise_billing(error)
        return result

    def admin_retry_invoice(
        self,
        auth: dict[str, Any],
        invoice_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        if payload.get("confirm_retry") is not True:
            raise ServiceError(
                400,
                "INVOICE_RETRY_CONFIRMATION_REQUIRED",
                "Explicit invoice retry confirmation is required",
            )
        try:
            result = self.billing.retry_invoice(invoice_id, actor=actor["id"])
        except BillingError as error:
            self._raise_billing(error)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.invoice_retry",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invoice",
                    target_id=invoice_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": result.get("status")},
                    now=now,
                )
        finally:
            connection.close()
        return result

    def admin_resolve_ambiguous_invoice(
        self,
        auth: dict[str, Any],
        invoice_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        if payload.get("confirm_resolve") is not True:
            raise ServiceError(
                400,
                "INVOICE_RESOLVE_CONFIRMATION_REQUIRED",
                "Explicit reconciliation confirmation is required",
            )
        external_number = str(payload.get("external_number") or "").strip()
        evidence = str(payload.get("evidence") or "").strip()
        try:
            result = self.billing.resolve_ambiguous_invoice(
                invoice_id,
                external_number=external_number,
                evidence=evidence,
                actor=actor["id"],
            )
        except BillingError as error:
            self._raise_billing(error)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.invoice_ambiguity_resolved",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invoice",
                    target_id=invoice_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"external_number": external_number, "evidence": evidence[:200]},
                    now=now,
                )
        finally:
            connection.close()
        return result

    def admin_update_invoice_efactura_status(
        self,
        auth: dict[str, Any],
        invoice_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        try:
            result = self.billing.update_invoice_efactura_status(
                invoice_id, payload, actor=actor["id"]
            )
        except BillingError as error:
            self._raise_billing(error)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.invoice_efactura_request",
                    actor_user_id=actor["id"],
                    actor_role=actor["role"],
                    target_type="invoice",
                    target_id=invoice_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "status": result.get("efactura_status"),
                        "evidence_ref": result.get("efactura_evidence_ref"),
                    },
                    now=self._now(),
                )
        finally:
            connection.close()
        return result

    @staticmethod
    def _cpu_operations(overview, host_id, capacity):
        host = next(h for h in overview["hosts"] if h["host_id"] == host_id)
        gpus = [g for g in overview["gpus"] if g["host_id"] == host_id]
        free = capacity["free_cpu"]
        slots = capacity["remaining_slots"]
        pressure = capacity.get("cpu_pressure") or {}
        reasons = list(capacity.get("restrictions") or [])
        if host.get("status") != "ONLINE" or not host.get("scheduling_enabled", True):
            reasons.append("Host offline or scheduling paused")
        unclaimed = [g for g in gpus if CommercialService._offer_gpu_available(g)]
        candidates = capacity.get("cpu_candidates", len(unclaimed))
        if len(unclaimed) > slots and not reasons:
            reasons.append("GPU admission checks or workspace limits")
        return {
            "installed": len(gpus),
            "healthy": sum(g.get("health_status") in ("ok","warning") for g in gpus),
            "qualified": sum(bool(g.get("commercial_qualified")) for g in gpus),
            "rented": sum(g.get("state") == "RENTED" for g in gpus),
            "threads": host.get("cpu_threads"), "reserved_cpu": capacity.get("reserved_vcpus"),
            "allocatable_cpu": free, "pressure": pressure, "restrictions": reasons,
            "configurations": [
                {"count": n, "minimum": bounds[0], "balanced": bounds[1], "maximum": bounds[2]}
                for n in range(1, slots+1)
                for bounds in [cpu_range(free, candidates, n)]
                if capacity.get("cpu_policy_version") == 2 and bounds[0] <= bounds[2]
            ],
        }

    def _admin_overview_data(self) -> dict[str, Any]:
        overview = self._overview()
        try:
            gpu_history = self.infra.gpu_events()
        except InfraError:
            gpu_history = []
        try:
            operations = self.infra.operations_status()
        except InfraError:
            operations = {
                "controller": {"state": "unavailable"},
                "backup": None,
                "monitor": None,
            }
        return self._admin_overview_from(overview, operations, gpu_history)

    def _admin_overview_from(
        self,
        overview: dict[str, Any],
        operations: dict[str, Any],
        gpu_history: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        connection = self._connection()
        try:
            users = connection.execute(
                """
                SELECT u.id, u.email, u.display_name, u.role, u.status,
                       u.email_verified, u.created_at, u.approved_at,
                       u.suspension_reason
                FROM users u
                ORDER BY u.created_at DESC LIMIT 500
                """
            ).fetchall()
            deployments = connection.execute(
                """
                SELECT d.*, u.email AS customer_email
                FROM deployments d
                JOIN users u ON u.id = d.user_id
                ORDER BY d.created_at DESC LIMIT 500
                """
            ).fetchall()
            pricing = connection.execute(
                "SELECT * FROM pricing ORDER BY model"
            ).fetchall()
            policy_row = self._standard_policy(connection)
            locations, host_locations = self._infrastructure_locations(
                connection
            )
            templates = connection.execute(
                "SELECT * FROM templates ORDER BY id"
            ).fetchall()
            qualification_scopes: dict[str, list[dict[str, Any]]] = defaultdict(
                list
            )
            for scope in connection.execute(
                """
                SELECT * FROM template_qualifications
                WHERE active = 1 ORDER BY template_id, host_id, gpu_model
                """
            ).fetchall():
                qualification_scopes[scope["template_id"]].append(
                    {
                        "id": scope["id"],
                        "host_id": scope["host_id"],
                        "gpu_model": scope["gpu_model"],
                        "min_gpu_count": scope["min_gpu_count"],
                        "max_gpu_count": scope["max_gpu_count"],
                        "driver_min": scope["driver_min"],
                        "driver_max_exclusive": scope[
                            "driver_max_exclusive"
                        ],
                        "cuda_version": scope["cuda_version"],
                        "template_version": scope["template_version"],
                        "registry_digest": scope["registry_digest"],
                        "image_digest": scope["image_digest"],
                        "signature_required": bool(
                            scope["signature_required"]
                        ),
                        "sbom_required": bool(scope["sbom_required"]),
                        "require_same_numa": bool(
                            scope["require_same_numa"]
                        ),
                        "qualification_state": scope[
                            "qualification_state"
                        ],
                        "evidence": json.loads(
                            scope["evidence_json"] or "{}"
                        ),
                    }
                )
            audits = connection.execute(
                """
                SELECT * FROM audit_events
                ORDER BY id DESC LIMIT 200
                """
            ).fetchall()
            deployment_costs = {
                deployment["id"]: self._deployment_cost(
                    connection, deployment["id"]
                )
                for deployment in deployments
            }
            activation = connection.execute(
                """
                WITH customer_deployments AS (
                    SELECT d.user_id, COUNT(*) AS deployment_count
                    FROM deployments d
                    JOIN users u ON u.id = d.user_id
                    WHERE u.role = 'customer'
                    GROUP BY d.user_id
                ), first_compute AS (
                    SELECT s.user_id, MIN(s.started_at) AS started_at,
                           COUNT(DISTINCT s.deployment_id) AS ready_deployments,
                           SUM(s.gpu_seconds) AS gpu_seconds
                    FROM usage_snapshots s
                    JOIN users u ON u.id = s.user_id
                    WHERE u.role = 'customer' AND s.charge_kind = 'COMPUTE_RUNNING'
                      AND s.gpu_count > 0
                    GROUP BY s.user_id
                )
                SELECT (SELECT COUNT(*) FROM invitations) AS invitations_created,
                       (SELECT COUNT(*) FROM invitations WHERE used_at IS NOT NULL)
                           AS invitations_redeemed,
                       (SELECT COUNT(*) FROM users WHERE role = 'customer' AND email_verified = 1)
                           AS verified_customers,
                       (SELECT COUNT(*) FROM customer_deployments) AS customers_who_deployed,
                       COUNT(*) AS customers_who_reached_ready,
                       COUNT(CASE WHEN f.ready_deployments > 1 THEN 1 END) AS repeat_customers,
                       COALESCE(SUM(f.gpu_seconds), 0) AS gpu_seconds,
                       AVG(CASE WHEN f.started_at >= u.created_at THEN f.started_at - u.created_at END)
                           AS average_seconds_to_ready
                FROM first_compute f JOIN users u ON u.id = f.user_id
                """
            ).fetchone()
            support_summary = connection.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN admin_unread > 0 THEN 1 ELSE 0 END), 0)
                        AS unread,
                    COALESCE(SUM(CASE WHEN status IN (
                        'OPEN', 'WAITING_FOR_SUPPORT', 'WAITING_FOR_CUSTOMER'
                    ) THEN 1 ELSE 0 END), 0) AS active
                FROM support_tickets
                """
            ).fetchone()
            customer_wallets = {
                str(user["id"]): {
                    "paid": float(
                        self.billing.real_balance_usd(connection, user["id"])
                    ),
                    "promotional": float(
                        self.billing.promotional_balance_usd(
                            connection, user["id"]
                        )
                    ),
                    "spendable": float(
                        self.billing.spendable_balance_usd(
                            connection, user["id"]
                        )
                    ),
                }
                for user in users
            }
        finally:
            connection.close()
        infra_instances = {
            row["id"]: row for row in overview.get("instances", [])
        }
        capacity_index = self._standard_capacity_index(
            overview, policy_row
        )
        location_summary = self._location_summary(
            locations,
            host_locations,
            overview,
            capacity_index,
            include_hosts=True,
        )
        customers = []
        for user in users:
            wallet = customer_wallets[str(user["id"])]
            customers.append(
                {
                    "id": user["id"],
                    "email": user["email"],
                    "display_name": user["display_name"],
                    "role": user["role"],
                    "status": user["status"],
                    "email_verified": bool(user["email_verified"]),
                    "paid_balance_usd": round(wallet["paid"], 6),
                    "promotional_balance_usd": round(
                        wallet["promotional"], 6
                    ),
                    "spendable_balance_usd": round(
                        wallet["spendable"], 6
                    ),
                    "created_at": self._iso(user["created_at"]),
                    "approved_at": self._iso(user["approved_at"]),
                    "suspension_reason": user["suspension_reason"],
                }
            )
        admin_instances = []
        for row in deployments:
            live = infra_instances.get(row["infra_instance_id"] or "")
            status = (live or {}).get("status") or row["status"]
            location = host_locations.get(str(row["host_id"])) or {}
            admin_instances.append(
                {
                    "id": row["id"],
                    "customer_id": row["user_id"],
                    "customer_email": row["customer_email"],
                    "name": row["name"],
                    "status": status,
                    "status_reason": (
                        (live or {}).get("status_reason")
                        or row["status_reason"]
                    ),
                    "error": (live or {}).get("error"),
                    "model": row["model"],
                    "gpu_count": row["gpu_count"],
                    "host_id": row["host_id"],
                    "location_id": location.get("id"),
                    "location": location.get("display_name", "Romania"),
                    "template_id": row["template_id"],
                    "vcpus": row["vcpus"],
                    "memory_mb": row["memory_mb"],
                    "storage_gb": row["storage_gb"],
                    "created_at": self._iso(row["created_at"]),
                    "ready_at": self._iso(
                        self._timestamp(
                            row["ready_at"]
                            if row["ready_at"] is not None
                            else (live or {}).get("ready_at")
                        )
                    ),
                    "estimated_cost_usd": deployment_costs.get(row["id"], 0),
                }
            )
        active_compute_statuses = {
            "READY",
            "PROVISIONING",
            "STOPPING",
            "STARTING",
            "TERMINATING",
            "INTERRUPTED",
        }
        resolved_statuses = {item["id"]: item["status"] for item in admin_instances}
        stopped_retained = sum(
            status == "STOPPED" for status in resolved_statuses.values()
        )
        active_compute = sum(
            status in active_compute_statuses
            for status in resolved_statuses.values()
        )
        reserved_storage_bytes = sum(
            int(row["storage_gb"]) * 1024**3
            for row in deployments
            if resolved_statuses.get(row["id"])
            not in {"TERMINATED", "FAILED"}
        )
        model_cache_hosts = []
        model_cache_used_bytes = 0
        for host in overview.get("hosts", []):
            cache = host.get("model_cache") or {}
            storage = host.get("storage") or {}
            used = int(cache.get("used_bytes") or 0)
            model_cache_used_bytes += used
            model_cache_hosts.append(
                {
                    "host_id": host["host_id"],
                    "name": host["name"],
                    "budget_bytes": int(cache.get("budget_bytes") or 0),
                    "used_bytes": used,
                    "free_bytes": int(cache.get("free_bytes") or 0),
                    "filesystem_available_bytes": cache.get(
                        "filesystem_available_bytes", storage.get("physical_available_bytes")
                    ),
                    "reservation_protocol": cache.get("reservation_protocol"),
                    "reserved_bytes": int(storage.get("cache_outstanding_bytes") or 0),
                    "entries": cache.get("entries") or [],
                    "integrity_checked": cache.get("integrity_checked"),
                }
            )
        return {
            "generated_at": self._iso(now),
            "infrastructure": {
                "summary": {
                    **overview.get("summary", {}),
                    "active_compute_instances": active_compute,
                    "stopped_retained_workspaces": stopped_retained,
                    "reserved_customer_storage_bytes": reserved_storage_bytes,
                    "model_cache_used_bytes": model_cache_used_bytes,
                    "remaining_allocatable_storage_bytes": sum(
                        int(
                            (host.get("storage") or {}).get(
                                "remaining_uncommitted_bytes"
                            )
                            or 0
                        )
                        for host in overview.get("hosts", [])
                    ),
                },
                "hosts": [
                    {
                        "host_id": host["host_id"],
                        "name": host["name"],
                        "location_id": (
                            host_locations.get(str(host["host_id"])) or {}
                        ).get("id"),
                        "location": (
                            host_locations.get(str(host["host_id"])) or {}
                        ).get("display_name", "Romania"),
                        "status": host["status"],
                        "scheduling_enabled": bool(
                            host.get("scheduling_enabled", True)
                        ),
                        "operator_state": host.get("operator_state") or "NORMAL",
                        "operator_state_reason": host.get(
                            "operator_state_reason"
                        ),
                        "operator_state_changed_at": host.get(
                            "operator_state_changed_at"
                        ),
                        "operator_state_changed_by": host.get(
                            "operator_state_changed_by"
                        ),
                        "agent_version": host.get("agent_version"),
                        "last_seen": host.get("last_seen"),
                        "cpu_model": host.get("cpu_model"),
                        "cpu_threads": host.get("cpu_threads"),
                        "memory_total_mb": host.get("memory_total_mb"),
                        "usable_vcpus": host.get("usable_vcpus"),
                        "usable_memory_mb": host.get("usable_memory_mb"),
                        "storage": host.get("storage", {}),
                        "model_cache": host.get("model_cache", {}),
                    }
                    for host in overview.get("hosts", [])
                ],
                "gpus": [
                    {
                        "uuid": gpu["uuid"],
                        "host_id": gpu["host_id"],
                        "model": gpu["model"],
                        "vram_mb": gpu["vram_mb"],
                        "vram_used_mb": gpu.get("vram_used_mb"),
                        "gpu_utilization_percent": gpu.get(
                            "gpu_utilization_percent"
                        ),
                        "state": gpu["state"],
                        "commercial_qualified": gpu["commercial_qualified"],
                        "qualification_reason": gpu.get(
                            "qualification_reason"
                        ),
                        "operator_quarantine": bool(
                            gpu.get("operator_quarantine", False)
                        ),
                        "operator_quarantine_reason": gpu.get(
                            "operator_quarantine_reason"
                        ),
                        "operator_quarantine_changed_at": gpu.get(
                            "operator_quarantine_changed_at"
                        ),
                        "operator_quarantine_changed_by": gpu.get(
                            "operator_quarantine_changed_by"
                        ),
                        "sanitization_status": gpu.get(
                            "sanitization_status", "qualified_unsanitized"
                        ),
                        "sanitization_evidence": gpu.get(
                            "sanitization_evidence"
                        ),
                        "health_status": gpu["health_status"],
                        "temperature_c": gpu.get("temperature_c"),
                        "power_draw_w": gpu.get("power_draw_w"),
                        "instance_id": gpu.get("instance_id"),
                        "orphaned_local_claim": gpu.get(
                            "orphaned_local_claim"
                        ),
                    }
                    for gpu in overview.get("gpus", [])
                ],
                "infrastructure_events": overview.get("events", [])[:200],
                "gpu_history": (gpu_history or [])[:200],
                "operations": operations,
                "standard_package": {
                    "hardware_qualified_gpus": sum(
                        int(values["hardware_qualified_count"])
                        for values in capacity_index.values()
                    ),
                    "rentable_gpus": sum(
                        int(values["guaranteed_capacity"])
                        for values in capacity_index.values()
                    ),
                    "standard_package_rentable_gpus": sum(
                        int(values["standard_package_capacity"])
                        for values in capacity_index.values()
                    ),
                    "currently_available_gpus": sum(
                        int(values["remaining_slots"])
                        for values in capacity_index.values()
                    ),
                    "capacity_shortfall": sum(
                        int(values["capacity_shortfall"])
                        for values in capacity_index.values()
                    ),
                    "standard_package_capacity_shortfall": sum(
                        int(values["standard_package_shortfall"])
                        for values in capacity_index.values()
                    ),
                },
                "standard_capacity": [
                    {
                        "host_id": host_id,
                        **({"cpu": self._cpu_operations(overview, host_id, values)}
                           if values.get("cpu_policy_version") == 2 else {}),
                        "hardware_qualified_count": values[
                            "hardware_qualified_count"
                        ],
                        "guaranteed_capacity": values[
                            "guaranteed_capacity"
                        ],
                        "standard_package_capacity": values[
                            "standard_package_capacity"
                        ],
                        "capacity_shortfall": values["capacity_shortfall"],
                        "standard_package_shortfall": values[
                            "standard_package_shortfall"
                        ],
                    }
                    for host_id, values in sorted(capacity_index.items())
                ],
                "locations": location_summary,
                "model_cache": model_cache_hosts,
            },
            "customers": customers,
            "instances": admin_instances,
            "pricing": [
                {
                    "model": row["model"],
                    **self._pricing_public(row, policy_row),
                    "active": bool(row["active"]),
                    "updated_at": self._iso(row["updated_at"]),
                }
                for row in pricing
            ],
            "standard_package_policy": {
                "included_resources_effective_at": dict(policy_row).get("included_resources_effective_at"),
                "vcpus_per_gpu": int(policy_row["vcpus_per_gpu"]),
                "ram_ratio_to_nominal_vram": float(
                    policy_row["ram_ratio_to_nominal_vram"]
                ),
                "included_storage_gib_per_gpu": int(
                    policy_row["included_storage_gib_per_gpu"]
                ),
                "additional_storage_gib_month_usd": float(
                    policy_row["additional_storage_gib_month_usd"]
                ),
                "min_vcpus_per_gpu": int(policy_row["min_vcpus_per_gpu"]),
                "min_memory_gib_per_gpu": int(
                    policy_row["min_memory_gib_per_gpu"]
                ),
                "max_gpus_per_allocation": int(
                    policy_row["max_gpus_per_allocation"]
                ),
                "policy_version": int(policy_row["policy_version"]),
                "updated_at": self._iso(policy_row["updated_at"]),
            },
            "templates": [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "image": row["image"],
                    "qualification": (
                        "production-qualified"
                        if bool(row["commercial_supply_chain_qualified"])
                        else row["qualification"]
                    ),
                    "commercial_supply_chain_qualified": bool(
                        row["commercial_supply_chain_qualified"]
                    ),
                    "commercial_evidence": json.loads(
                        row["commercial_evidence_json"] or "{}"
                    ),
                    "qualified_at": self._iso(row["qualified_at"]),
                    "catalog_tier": row["catalog_tier"],
                    "qualified_hosts": json.loads(
                        row["qualified_hosts_json"] or "[]"
                    ),
                    "qualification_scopes": qualification_scopes[
                        row["id"]
                    ],
                    "template_version": row["template_version"],
                    "cuda_version": row["cuda_version"],
                    "image_digest": row["image_digest"],
                    "supply_chain_state": row["supply_chain_state"],
                    "registry_digest": row["registry_digest"],
                    "min_gpu_count": row["min_gpu_count"],
                    "max_gpu_count": self._template_max_gpu_count(row),
                    "qualification_note": row["qualification_note"],
                    "active": bool(row["active"]),
                }
                for row in templates
            ],
            "security_events": [
                {
                    "id": row["id"],
                    "actor_user_id": row["actor_user_id"],
                    "actor_role": row["actor_role"],
                    "action": row["action"],
                    "target_type": row["target_type"],
                    "target_id": row["target_id"],
                    "outcome": row["outcome"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                    "created_at": self._iso(row["created_at"]),
                }
                for row in audits
            ],
            "support": {
                "total_tickets": int(support_summary["total"] or 0),
                "active_tickets": int(support_summary["active"] or 0),
                "unread_tickets": int(support_summary["unread"] or 0),
            },
            "activation": {
                key: int(activation[key])
                for key in (
                    "invitations_created", "invitations_redeemed", "verified_customers",
                    "customers_who_deployed", "customers_who_reached_ready", "repeat_customers",
                )
            } | {
                "metered_gpu_hours": round(float(activation["gpu_seconds"]) / 3600, 2),
                "average_seconds_to_ready": (
                    round(float(activation["average_seconds_to_ready"]))
                    if activation["average_seconds_to_ready"] is not None else None
                ),
            },
            "launch_state": {
                "public_access": False,
                "public_launch_blocked": True,
                "blockers": list(self.config.get("launch_blockers") or []),
            },
        }

    def admin_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_user(auth, admin=True)
        return self._admin_overview_data()

    def admin_update_account(
        self,
        auth: dict[str, Any],
        user_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        status = str(payload.get("status") or "").upper()
        if status not in {"PENDING", "APPROVED", "SUSPENDED", "REJECTED"}:
            raise ServiceError(
                400, "INVALID_STATUS", "Choose a valid account status"
            )
        reason = str(payload.get("reason") or "").strip()
        if status in {"SUSPENDED", "REJECTED"} and len(reason) < 3:
            raise ServiceError(
                400,
                "REASON_REQUIRED",
                "A reason is required for suspension or rejection",
            )
        if user_id == actor["id"] and status != "APPROVED":
            raise ServiceError(
                409,
                "SELF_LOCKOUT",
                "An administrator cannot suspend or reject their own account",
            )
        now = self._now()
        connection = self._connection()
        result: dict[str, Any]
        try:
            with self.database.transaction(connection):
                target = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                if target is None:
                    raise ServiceError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                if target["role"] == "admin" and status != "APPROVED":
                    other_admins = connection.execute(
                        """
                        SELECT count(*) FROM users
                        WHERE role = 'admin' AND status = 'APPROVED' AND id != ?
                        """,
                        (user_id,),
                    ).fetchone()[0]
                    if other_admins == 0:
                        raise ServiceError(
                            409,
                            "LAST_ADMIN",
                            "The last approved administrator cannot be disabled",
                        )
                approved_at = target["approved_at"]
                approved_by = target["approved_by"]
                email_verified = target["email_verified"]
                suspended_at = target["suspended_at"]
                suspension_reason = target["suspension_reason"]
                if status == "APPROVED":
                    approved_at = approved_at or now
                    approved_by = approved_by or actor["id"]
                    email_verified = 1
                    suspended_at = None
                    suspension_reason = None
                elif status == "SUSPENDED":
                    suspended_at = now
                    suspension_reason = reason
                connection.execute(
                    """
                    UPDATE users
                    SET status = ?, approved_at = ?, approved_by = ?,
                        email_verified = ?, suspended_at = ?,
                        suspension_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        approved_at,
                        approved_by,
                        email_verified,
                        suspended_at,
                        suspension_reason,
                        now,
                        user_id,
                    ),
                )
                if status in {"SUSPENDED", "REJECTED"}:
                    connection.execute(
                        """
                        UPDATE sessions SET revoked_at = ?
                        WHERE user_id = ? AND revoked_at IS NULL
                        """,
                        (now, user_id),
                    )
                    self._revoke_workspace_rows(
                        connection,
                        reason="account_suspended",
                        user_id=user_id,
                        now=now,
                    )
                self._audit(
                    connection,
                    "admin.account_status",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="account",
                    target_id=user_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "previous_status": target["status"],
                        "status": status,
                        "reason": reason,
                    },
                    now=now,
                )
                if status == "SUSPENDED":
                    self._queue_account_notification(
                        connection,
                        target,
                        template="account_suspended",
                        variables={
                            "display_name": target["display_name"],
                            "message": reason[:800],
                        },
                        deduplication_key=f"account_suspended:{user_id}:{int(now)}",
                        now=now,
                    )
                elif status == "APPROVED" and target["status"] in {"SUSPENDED", "REJECTED"}:
                    self._queue_account_notification(
                        connection,
                        target,
                        template="account_reactivated",
                        variables={"display_name": target["display_name"]},
                        deduplication_key=f"account_reactivated:{user_id}:{int(now)}",
                        now=now,
                    )
                updated = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                result = self._user_public(updated)
        finally:
            connection.close()
        if status in {"SUSPENDED", "REJECTED"}:
            self._notify_gateway_revocation(
                user_id=user_id, reason="account_suspended"
            )
        return result

    def admin_create_invite(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        email_value = payload.get("email")
        try:
            email = normalize_email(email_value) if email_value else None
        except ValidationError as error:
            raise ServiceError(400, "INVALID_INPUT", str(error)) from error
        try:
            ttl_hours = max(1, min(int(payload.get("ttl_hours", 24)), 168))
        except (TypeError, ValueError):
            ttl_hours = 24
        code = "inv_" + new_token(24)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        token_hash(code),
                        email,
                        actor["id"],
                        now,
                        now + ttl_hours * 3600,
                    ),
                )
                self._audit(
                    connection,
                    "admin.invite_created",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invite",
                    target_id=token_hash(code)[:16],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "email": email,
                        "ttl_hours": ttl_hours,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return {
            "invite_code": code,
            "email": email,
            "expires_at": self._iso(now + ttl_hours * 3600),
            "notice": "Share this one-time internal invitation through a secure channel.",
        }

    def admin_promotions_overview(self, auth: dict[str, Any]) -> dict[str, Any]:
        self._require_financial_admin(auth)
        connection = self._connection()
        try:
            return self.promotions.campaign_overview(
                connection, now=self._now()
            )
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_create_promotion_campaign(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                # Every new campaign starts disabled. Activation is a separate,
                # explicit, MFA-gated and auditable action.
                campaign = self.promotions.create_campaign(
                    connection,
                    actor["id"],
                    {**payload, "enabled": False},
                    now=now,
                )
                self._audit(
                    connection,
                    "admin.promotion_campaign_created",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="promotion_campaign",
                    target_id=campaign["id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "name": campaign["name"],
                        "credit_exact_usd": campaign["credit_amount_exact_usd"],
                        "invitation_limit": campaign["invitation_limit"],
                        "redemption_limit": campaign["redemption_limit"],
                        "face_value_limit_exact_usd": campaign[
                            "face_value_limit_exact_usd"
                        ],
                        "enabled": False,
                    },
                    now=now,
                )
                campaign["notice"] = (
                    "Campaign created disabled. Review the terms and activate it "
                    "with a separate confirmed administrator action."
                )
                return campaign
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_update_promotion_campaign(
        self,
        auth: dict[str, Any],
        campaign_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        activating = payload.get("enabled") is True
        if activating:
            if payload.get("confirm_activation") is not True:
                raise ServiceError(
                    400,
                    "CAMPAIGN_ACTIVATION_CONFIRMATION_REQUIRED",
                    "Confirm activation explicitly before enabling a campaign",
                )
            if payload.get("activation_scope") != "RESTRICTED_BETA":
                raise ServiceError(
                    400,
                    "RESTRICTED_BETA_SCOPE_REQUIRED",
                    "The Founding Beta activation scope must be explicitly restricted to invited users",
                )
            if payload.get("acknowledge_beta_limitations") is not True:
                raise ServiceError(
                    400,
                    "BETA_LIMITATIONS_ACKNOWLEDGEMENT_REQUIRED",
                    "Acknowledge the shared-kernel, NVIDIA and GPU-sanitization limitations before activation",
                )
            if payload.get("confirm_credential_hygiene") is not True:
                raise ServiceError(
                    400,
                    "CREDENTIAL_HYGIENE_CONFIRMATION_REQUIRED",
                    "Confirm previously exposed production credentials are rotated or revoked before external invitations",
                )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                campaign = self.promotions.update_campaign(
                    connection, campaign_id, payload, now=now
                )
                acknowledgement = None
                if activating:
                    acknowledgement = self.promotions.record_beta_activation(
                        connection,
                        campaign_id,
                        actor["id"],
                        acknowledgements={
                            "credential_hygiene_attestation_scope": "owner_verified_before_external_onboarding",
                        },
                        now=now,
                    )
                    campaign["last_activation_acknowledgement"] = acknowledgement
                self._audit(
                    connection,
                    "admin.promotion_campaign_updated",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="promotion_campaign",
                    target_id=campaign_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "name": campaign["name"],
                        "status": campaign["status"],
                        "activation_scope": (
                            "RESTRICTED_BETA" if activating else None
                        ),
                        "activation_acknowledgement_id": (
                            acknowledgement["id"]
                            if acknowledgement is not None
                            else None
                        ),
                        "message_template_changed": (
                            "invitation_message_template" in payload
                        ),
                        "invitation_limit": campaign["invitation_limit"],
                        "redemption_limit": campaign["redemption_limit"],
                        "face_value_limit_exact_usd": campaign[
                            "face_value_limit_exact_usd"
                        ],
                    },
                    now=now,
                )
                return campaign
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_issue_promotion_batch(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                result = self.promotions.issue_batch(
                    connection, actor["id"], payload, now=now
                )
                self._audit(
                    connection,
                    "admin.promotion_batch_created",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invitation_batch",
                    target_id=result["batch_id"],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "campaign_id": result["campaign_id"],
                        "count": result["count"],
                        "face_value_exact_usd": result["face_value_exact_usd"],
                        "invitation_expires_days": result[
                            "invitation_expires_days"
                        ],
                    },
                    now=now,
                )
                return result
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_update_promotion_controls(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        disabling = any(
            payload.get(key) is False
            for key in ("redemptions_enabled", "beta_provisioning_enabled")
        )
        if disabling and payload.get("confirm_emergency_change") is not True:
            raise ServiceError(
                400,
                "EMERGENCY_CONTROL_CONFIRMATION_REQUIRED",
                "Confirm the emergency suspension explicitly",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                controls = self.promotions.update_access_controls(
                    connection,
                    actor["id"],
                    payload,
                    now=now,
                )
                self._audit(
                    connection,
                    "admin.promotion_controls_updated",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="promotion_access_controls",
                    target_id="1",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "redemptions_enabled": controls[
                            "redemptions_enabled"
                        ],
                        "beta_provisioning_enabled": controls[
                            "beta_provisioning_enabled"
                        ],
                        "reason": controls["reason"],
                        "version": controls["version"],
                    },
                    now=now,
                )
                return controls
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_revoke_promotion_invitation(
        self,
        auth: dict[str, Any],
        invitation_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_financial_admin(auth)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                result = self.promotions.revoke_invitation(
                    connection, actor["id"], invitation_id, now=now
                )
                self._audit(
                    connection,
                    "admin.promotion_invitation_revoked",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="invitation",
                    target_id=invitation_id[:16],
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"status": result["status"]},
                    now=now,
                )
                return result
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_promotion_invitations(
        self,
        auth: dict[str, Any],
        campaign_id: str,
        *,
        status: str = "",
        search: str = "",
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        self._require_financial_admin(auth)
        connection = self._connection()
        try:
            exists = connection.execute(
                "SELECT 1 FROM promotion_campaigns WHERE id = ?", (campaign_id,)
            ).fetchone()
            if exists is None:
                raise ServiceError(404, "CAMPAIGN_NOT_FOUND", "Promotion campaign not found")
            result = self.promotions.invitation_history(
                connection,
                campaign_id,
                status=status,
                search=search,
                limit=limit,
                offset=offset,
                now=self._now(),
            )
            return {"campaign_id": campaign_id, **result}
        except PromotionError as error:
            self._raise_promotion(error)
        finally:
            connection.close()

    def admin_export_promotion_campaign(
        self,
        auth: dict[str, Any],
        campaign_id: str,
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> tuple[str, bytes]:
        actor = self._require_financial_admin(auth)
        now = self._now()
        connection = self._connection()
        try:
            try:
                filename, payload = self.promotions.export_campaign_csv(
                    connection, campaign_id, now=now
                )
            except PromotionError as error:
                self._raise_promotion(error)
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.promotion_campaign_exported",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="promotion_campaign",
                    target_id=campaign_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"bytes": len(payload)},
                    now=now,
                )
            return filename, payload
        finally:
            connection.close()
        raise AssertionError("unreachable")

    def admin_update_pricing(
        self,
        auth: dict[str, Any],
        model: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        try:
            clean = {
                "gpu_hour_usd": round(
                    float(payload.get("gpu_hour_usd")), 6
                )
            }
        except (TypeError, ValueError) as error:
            raise ServiceError(
                400, "INVALID_PRICING", "All pricing values must be numeric"
            ) from error
        if any(value < 0 or value > 100 for value in clean.values()):
            raise ServiceError(
                400,
                "INVALID_PRICING",
                "Test prices must be between $0 and $100 per unit-hour",
            )
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                previous = connection.execute(
                    "SELECT * FROM pricing WHERE model = ?", (model,)
                ).fetchone()
                if previous is None:
                    raise ServiceError(
                        404, "PRICING_NOT_FOUND", "GPU pricing model not found"
                    )
                connection.execute(
                    """
                    UPDATE pricing
                    SET gpu_hour_usd = ?,
                        pricing_version = pricing_version + 1,
                        updated_at = ?, updated_by = ?
                    WHERE model = ?
                    """,
                    (
                        clean["gpu_hour_usd"],
                        now,
                        actor["id"],
                        model,
                    ),
                )
                policy_row = self._standard_policy(connection)
                previous_public = self._pricing_public(
                    previous, policy_row
                )
                connection.execute(
                    """
                    INSERT INTO pricing_events(
                        model, previous_json, new_json, actor_user_id, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        model,
                        json.dumps(previous_public, sort_keys=True),
                        json.dumps(clean, sort_keys=True),
                        actor["id"],
                        now,
                    ),
                )
                self._audit(
                    connection,
                    "admin.pricing_updated",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="pricing",
                    target_id=model,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"previous": previous_public, "new": clean},
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM pricing WHERE model = ?", (model,)
                ).fetchone()
                return {
                    "model": model,
                    **self._pricing_public(updated, policy_row),
                    "updated_at": self._iso(now),
                }
        finally:
            connection.close()

    def admin_update_standard_policy(
        self,
        auth: dict[str, Any],
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if effective_at(self.config, self._now()):
            raise ServiceError(
                409, "FIXED_INCLUDED_RESOURCES",
                "The included resource package is fixed by the active pricing policy.",
            )
        try:
            vcpus_per_gpu = int(payload.get("vcpus_per_gpu"))
            ram_ratio = round(
                float(payload.get("ram_ratio_to_nominal_vram")), 4
            )
            included_storage = int(
                payload.get("included_storage_gib_per_gpu")
            )
            additional_storage = round(
                float(payload.get("additional_storage_gib_month_usd")), 6
            )
            min_vcpus_per_gpu = int(payload.get("min_vcpus_per_gpu", 2))
            min_memory_gib_per_gpu = int(
                payload.get("min_memory_gib_per_gpu", 8)
            )
            max_gpus_per_allocation = int(
                payload.get("max_gpus_per_allocation", 64)
            )
        except (TypeError, ValueError) as error:
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "All standard-package policy values must be numeric",
            ) from error
        if not (1 <= vcpus_per_gpu <= 64):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "vCPU per GPU must be between 1 and 64",
            )
        if not (1.0 <= ram_ratio <= 4.0):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "RAM must be at least 1.0x nominal GPU VRAM and at most 4.0x",
            )
        if not (0 <= included_storage <= 1024):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "Included storage per GPU must be between 0 and 1024 GiB",
            )
        if not (0 <= additional_storage <= 100):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "Additional storage price must be between $0 and $100 per GiB-month",
            )
        if not (1 <= min_vcpus_per_gpu <= vcpus_per_gpu):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "Minimum vCPU per GPU must not exceed the standard vCPU per GPU",
            )
        if not (1 <= min_memory_gib_per_gpu <= 1024):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "Minimum RAM per GPU must be between 1 and 1024 GiB",
            )
        if not (1 <= max_gpus_per_allocation <= 256):
            raise ServiceError(
                400,
                "INVALID_POLICY",
                "Maximum GPU count per allocation must be between 1 and 256",
            )
        now = self._now()
        clean = {
            "vcpus_per_gpu": vcpus_per_gpu,
            "ram_ratio_to_nominal_vram": ram_ratio,
            "included_storage_gib_per_gpu": included_storage,
            "additional_storage_gib_month_usd": additional_storage,
            "min_vcpus_per_gpu": min_vcpus_per_gpu,
            "min_memory_gib_per_gpu": min_memory_gib_per_gpu,
            "max_gpus_per_allocation": max_gpus_per_allocation,
        }
        previous_connection = self._connection()
        try:
            previous_policy = self._standard_policy(previous_connection)
            previous_control_payload = {
                "vcpus_per_gpu": int(previous_policy["vcpus_per_gpu"]),
                "ram_ratio_to_nominal_vram": float(
                    previous_policy["ram_ratio_to_nominal_vram"]
                ),
                "included_storage_gib_per_gpu": int(
                    previous_policy["included_storage_gib_per_gpu"]
                ),
                "min_vcpus_per_gpu": int(
                    previous_policy["min_vcpus_per_gpu"]
                ),
                "min_memory_gib_per_gpu": int(
                    previous_policy["min_memory_gib_per_gpu"]
                ),
                "max_gpus_per_allocation": int(
                    previous_policy["max_gpus_per_allocation"]
                ),
            }
        finally:
            previous_connection.close()
        try:
            control_policy = self.infra.update_standard_package_policy(
                {
                    "vcpus_per_gpu": vcpus_per_gpu,
                    "ram_ratio_to_nominal_vram": ram_ratio,
                    "included_storage_gib_per_gpu": included_storage,
                    "min_vcpus_per_gpu": min_vcpus_per_gpu,
                    "min_memory_gib_per_gpu": min_memory_gib_per_gpu,
                    "max_gpus_per_allocation": max_gpus_per_allocation,
                }
            )
        except InfraError as error:
            raise ServiceError(
                503,
                "POLICY_UPDATE_FAILED",
                "The scheduler rejected the standard package policy update",
            ) from error
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                previous = self._standard_policy(connection)
                connection.execute(
                    """
                    UPDATE standard_package_policy
                    SET vcpus_per_gpu = ?,
                        ram_ratio_to_nominal_vram = ?,
                        included_storage_gib_per_gpu = ?,
                        additional_storage_gib_month_usd = ?,
                        min_vcpus_per_gpu = ?,
                        min_memory_gib_per_gpu = ?,
                        max_gpus_per_allocation = ?,
                        policy_version = ?,
                        updated_at = ?, updated_by = ?
                    WHERE id = 1
                    """,
                    (
                        vcpus_per_gpu,
                        ram_ratio,
                        included_storage,
                        additional_storage,
                        min_vcpus_per_gpu,
                        min_memory_gib_per_gpu,
                        max_gpus_per_allocation,
                        int(control_policy["policy_version"]),
                        now,
                        actor["id"],
                    ),
                )
                self._audit(
                    connection,
                    "admin.standard_policy_updated",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="standard_package_policy",
                    target_id="global",
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "previous": {
                            "vcpus_per_gpu": previous["vcpus_per_gpu"],
                            "ram_ratio_to_nominal_vram": previous[
                                "ram_ratio_to_nominal_vram"
                            ],
                            "included_storage_gib_per_gpu": previous[
                                "included_storage_gib_per_gpu"
                            ],
                            "additional_storage_gib_month_usd": previous[
                                "additional_storage_gib_month_usd"
                            ],
                            "min_vcpus_per_gpu": previous[
                                "min_vcpus_per_gpu"
                            ],
                            "min_memory_gib_per_gpu": previous[
                                "min_memory_gib_per_gpu"
                            ],
                            "max_gpus_per_allocation": previous[
                                "max_gpus_per_allocation"
                            ],
                            "policy_version": previous["policy_version"],
                        },
                        "new": clean,
                    },
                    now=now,
                )
                updated = self._standard_policy(connection)
                return {
                    **clean,
                    "policy_version": int(control_policy["policy_version"]),
                    "updated_at": self._iso(now),
                }
        except Exception:
            try:
                self.infra.update_standard_package_policy(
                    previous_control_payload
                )
            except InfraError:
                pass
            raise
        finally:
            connection.close()

    def admin_toggle_template(
        self,
        auth: dict[str, Any],
        template_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        active = payload.get("active")
        if not isinstance(active, bool):
            raise ServiceError(400, "INVALID_INPUT", "active must be boolean")
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM templates WHERE id = ?", (template_id,)
                ).fetchone()
                if row is None:
                    raise ServiceError(
                        404, "TEMPLATE_NOT_FOUND", "Template not found"
                    )
                if active and row["qualification"] not in QUALIFIED_TEMPLATE_STATES:
                    raise ServiceError(
                        409,
                        "TEMPLATE_NOT_QUALIFIED",
                        "A pending template cannot be enabled by configuration alone",
                    )
                connection.execute(
                    "UPDATE templates SET active = ?, updated_at = ? WHERE id = ?",
                    (1 if active else 0, now, template_id),
                )
                self._audit(
                    connection,
                    "admin.template_toggled",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="template",
                    target_id=template_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"active": active},
                    now=now,
                )
                updated = connection.execute(
                    "SELECT * FROM templates WHERE id = ?", (template_id,)
                ).fetchone()
                return {
                    "id": updated["id"],
                    "active": bool(updated["active"]),
                    "qualification": updated["qualification"],
                }
        finally:
            connection.close()

    def admin_transition_instance(
        self,
        auth: dict[str, Any],
        deployment_id: str,
        action: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if action not in {"stop", "start", "terminate"}:
            raise ServiceError(400, "INVALID_ACTION", "Unsupported action")
        if str(payload.get("confirm_instance_id") or "") != deployment_id:
            raise ServiceError(
                400,
                "CONFIRMATION_REQUIRED",
                "Type the exact instance ID to confirm this infrastructure action",
            )
        connection = self._connection()
        try:
            row = connection.execute(
                "SELECT * FROM deployments WHERE id = ?", (deployment_id,)
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise ServiceError(404, "INSTANCE_NOT_FOUND", "Instance not found")
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_PROVISIONED", "Instance has no scheduler identity"
            )
        try:
            accepted = self.infra.transition(row["infra_instance_id"], action)
        except InfraError as error:
            raise ServiceError(503, "ACTION_FAILED", str(error)) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET status = ?, updated_at = ? WHERE id = ?",
                    (
                        accepted.get("status") or row["status"],
                        now,
                        deployment_id,
                    ),
                )
                self._revoke_workspace_rows(
                    connection,
                    reason=f"admin_instance_{action}",
                    deployment_id=deployment_id,
                    now=now,
                )
                self._audit(
                    connection,
                    f"admin.instance_{action}",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "customer_id": row["user_id"],
                        "confirmed_instance_id": deployment_id,
                        "action": action,
                    },
                    now=now,
                )
        finally:
            connection.close()
        self._notify_gateway_revocation(
            deployment_id=deployment_id,
            reason=f"admin_instance_{action}",
        )
        return {
            "id": deployment_id,
            "action": action,
            "accepted_status": accepted.get("status"),
            "audit_created": True,
        }

    def admin_set_host_state(
        self,
        auth: dict[str, Any],
        host_id: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if str(payload.get("confirm_host_id") or "") != host_id:
            raise ServiceError(
                400,
                "CONFIRMATION_REQUIRED",
                "Confirm the exact host ID before changing scheduling state",
            )
        state = str(payload.get("state") or "").strip().upper()
        if state not in {"NORMAL", "DRAINING", "MAINTENANCE"}:
            raise ServiceError(
                400,
                "INVALID_HOST_STATE",
                "Host state must be NORMAL, DRAINING or MAINTENANCE",
            )
        reason = " ".join(str(payload.get("reason") or "").split())
        if len(reason) < 3 or len(reason) > 200:
            raise ServiceError(
                400,
                "INVALID_REASON",
                "Enter an operator reason between 3 and 200 characters",
            )
        try:
            result = self.infra.host_operator_state(
                host_id, {"state": state, "reason": reason}
            )
        except InfraError as error:
            status = error.status if error.status in {400, 404, 409} else 503
            raise ServiceError(
                status,
                (
                    "HOST_OPERATION_REJECTED"
                    if status < 500
                    else "CONTROL_PLANE_UNAVAILABLE"
                ),
                (
                    str(error)
                    if status < 500
                    else "The infrastructure control plane is temporarily unavailable"
                ),
            ) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.host_state_changed",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="host",
                    target_id=host_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "state": state,
                        "reason": reason,
                        "confirmed_host_id": host_id,
                        "scheduling_enabled": bool(
                            result.get("scheduling_enabled")
                        ),
                    },
                    now=now,
                )
        finally:
            connection.close()
        return result

    def admin_thermal(self, auth):
        self._require_user(auth,admin=True)
        return {"boards":[{key:gpu.get(key) for key in
                          ("uuid","model","host_id","thermal","instance_id","state","commercial_qualified","operator_quarantine")}
                          for gpu in self._overview().get("gpus",[])], "at":self._now()}

    def admin_tighten_thermal_policy(self, auth, gpu_uuid, payload, *, ip_hash="", user_agent=""):
        actor = self._require_user(auth,admin=True)
        if payload.get("confirm_gpu_uuid") != gpu_uuid or not gpu_uuid:
            raise ServiceError(400,"CONFIRMATION_REQUIRED","Confirm the exact board UUID")
        body = {k:v for k,v in payload.items() if k != "confirm_gpu_uuid"}
        try:
            result = self.infra.thermal_policy(gpu_uuid,body)
        except InfraError as error:
            status = error.status if error.status in (400,404,409) else 503
            raise ServiceError(status,"THERMAL_POLICY","Only stricter thermal settings are permitted"
                               if status<500 else "Controller unavailable") from error
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(connection,"admin.thermal_policy_tightened",actor_user_id=actor["id"],
                            actor_role="admin",target_type="gpu",target_id=gpu_uuid,ip_hash=ip_hash,
                            user_agent=user_agent,detail=body,now=self._now())
        finally:
            connection.close()
        return result

    def admin_set_gpu_operator_state(
        self,
        auth: dict[str, Any],
        gpu_uuid: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        actor = self._require_user(auth, admin=True)
        if str(payload.get("confirm_gpu_uuid") or "") != gpu_uuid:
            raise ServiceError(
                400,
                "CONFIRMATION_REQUIRED",
                "Confirm the exact GPU UUID before changing operator state",
            )
        action = str(payload.get("action") or "").strip().lower()
        if action not in {"quarantine", "requalify"}:
            raise ServiceError(
                400,
                "INVALID_GPU_ACTION",
                "GPU action must be quarantine or requalify",
            )
        reason = " ".join(str(payload.get("reason") or "").split())
        evidence = " ".join(str(payload.get("evidence") or "").split())
        sanitization_status = str(
            payload.get("sanitization_status") or "qualified_unsanitized"
        ).strip()
        if len(reason) < 3 or len(reason) > 200:
            raise ServiceError(
                400,
                "INVALID_REASON",
                "Enter an operator reason between 3 and 200 characters",
            )
        if action == "requalify" and len(evidence) < 3:
            raise ServiceError(
                400,
                "EVIDENCE_REQUIRED",
                "Requalification requires a measured evidence reference",
            )
        if sanitization_status not in {
            "qualified_unsanitized",
            "sanitization_verified",
        }:
            raise ServiceError(
                400,
                "INVALID_SANITIZATION_STATE",
                "Requalification status is not supported",
            )
        try:
            result = self.infra.gpu_operator_state(
                gpu_uuid,
                {
                    "action": action,
                    "reason": reason,
                    "evidence": evidence,
                    "sanitization_status": sanitization_status,
                },
            )
        except InfraError as error:
            status = error.status if error.status in {400, 404, 409} else 503
            raise ServiceError(
                status,
                (
                    "GPU_OPERATION_REJECTED"
                    if status < 500
                    else "CONTROL_PLANE_UNAVAILABLE"
                ),
                (
                    str(error)
                    if status < 500
                    else "The infrastructure control plane is temporarily unavailable"
                ),
            ) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    "admin.gpu_operator_state_changed",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="gpu",
                    target_id=gpu_uuid,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "action": action,
                        "reason": reason,
                        "evidence": evidence,
                        "sanitization_status": sanitization_status,
                        "confirmed_gpu_uuid": gpu_uuid,
                    },
                    now=now,
                )
        finally:
            connection.close()
        return result

    def admin_model_cache_action(
        self,
        auth: dict[str, Any],
        host_id: str,
        action: str,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        user = self._require_user(auth)
        if user["role"] != "admin":
            raise ServiceError(
                403, "ADMIN_REQUIRED", "Administrator access is required"
            )
        if action not in {"sync", "cleanup", "verify"}:
            raise ServiceError(
                400, "INVALID_CACHE_ACTION", "Unsupported model cache action"
            )
        overview = self._overview()
        if not any(host.get("host_id") == host_id for host in overview.get("hosts", [])):
            raise ServiceError(404, "HOST_NOT_FOUND", "Host was not found")
        raw_ids = payload.get("cache_ids") or []
        if not isinstance(raw_ids, list) or any(
            not isinstance(item, str) for item in raw_ids
        ):
            raise ServiceError(
                400, "INVALID_CACHE_IDS", "cache_ids must be a list"
            )
        cache_ids = sorted(set(raw_ids))
        try:
            result = self.infra.model_cache_action(
                host_id,
                action,
                {
                    "cache_ids": cache_ids,
                    "full_checksum": bool(payload.get("full_checksum")),
                },
            )
        except InfraError as error:
            raise ServiceError(
                503,
                "MODEL_CACHE_UNAVAILABLE",
                str(error),
            ) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._audit(
                    connection,
                    f"model_cache.{action}_requested",
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    target_type="host",
                    target_id=host_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={"cache_ids": cache_ids, "action": action},
                    now=now,
                )
        finally:
            connection.close()
        return {
            **result,
            "cache_ids": cache_ids,
            "accepted_at": self._iso(now),
        }
        if row is None:
            raise ServiceError(404, "INSTANCE_NOT_FOUND", "Instance not found")
        if not row["infra_instance_id"]:
            raise ServiceError(
                409, "NOT_PROVISIONED", "Instance has no scheduler identity"
            )
        try:
            accepted = self.infra.transition(row["infra_instance_id"], action)
        except InfraError as error:
            raise ServiceError(503, "ACTION_FAILED", str(error)) from error
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE deployments SET status = ?, updated_at = ? WHERE id = ?",
                    (
                        accepted.get("status") or row["status"],
                        now,
                        deployment_id,
                    ),
                )
                if action != "start":
                    self._revoke_workspace_rows(
                        connection,
                        reason=f"admin_instance_{action}",
                        deployment_id=deployment_id,
                        now=now,
                    )
                self._audit(
                    connection,
                    f"admin.instance_{action}",
                    actor_user_id=actor["id"],
                    actor_role="admin",
                    target_type="deployment",
                    target_id=deployment_id,
                    ip_hash=ip_hash,
                    user_agent=user_agent,
                    detail={
                        "customer_id": row["user_id"],
                        "confirmed_instance_id": deployment_id,
                        "action": action,
                    },
                    now=now,
                )
        finally:
            connection.close()
        if action != "start":
            self._notify_gateway_revocation(
                deployment_id=deployment_id,
                reason=f"admin_instance_{action}",
            )
        return {
            "id": deployment_id,
            "action": action,
            "accepted_status": accepted.get("status"),
            "audit_created": True,
        }

    def lifecycle_tick(self) -> int:
        """Reconcile transitional work at low latency without running billing."""
        if not self._background_lock.acquire(blocking=False):
            return 0
        try:
            overview = None
            now = self._now()
            connection = self._connection()
            try:
                rows = connection.execute(
                    """
                    SELECT DISTINCT d.*
                    FROM deployments d
                    LEFT JOIN restart_jobs r ON r.deployment_id = d.id
                    WHERE (
                        d.status IN (
                            'REQUESTING', 'PROVISIONING', 'STARTING',
                            'STOPPING', 'TERMINATING'
                        )
                        AND d.infra_instance_id IS NOT NULL
                    ) OR r.state IN ('WAITING_STOP', 'START_REQUESTED')
                    """
                ).fetchall()
                if not rows:
                    return 0
                overview = self._overview()
                live_by_id = {
                    item["id"]: item
                    for item in overview.get("instances", [])
                }
                self._refresh_live_statuses(
                    connection,
                    rows,
                    live_by_id,
                    now,
                    fleet_overview=overview,
                )
                jobs = connection.execute(
                    """
                    SELECT r.*, d.infra_instance_id, d.status AS deployment_status
                    FROM restart_jobs r
                    JOIN deployments d ON d.id = r.deployment_id
                    WHERE r.state IN ('WAITING_STOP', 'START_REQUESTED')
                    """
                ).fetchall()
            finally:
                connection.close()
            for job in jobs:
                live = live_by_id.get(str(job["infra_instance_id"] or "") or "")
                if live is None:
                    continue
                live_status = str(live.get("status") or "")
                if (
                    job["state"] == "WAITING_STOP"
                    and live_status == "STOPPED"
                ):
                    try:
                        self.infra.transition(
                            str(job["infra_instance_id"]), "start"
                        )
                    except InfraError as error:
                        connection = self._connection()
                        try:
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'FAILED', error = ?, updated_at = ?
                                WHERE id = ?
                                """,
                                (str(error), self._now(), job["id"]),
                            )
                        finally:
                            connection.close()
                    else:
                        connection = self._connection()
                        try:
                            with self.database.transaction(connection):
                                connection.execute(
                                    """
                                    UPDATE restart_jobs
                                    SET state = 'START_REQUESTED', updated_at = ?
                                    WHERE id = ?
                                    """,
                                    (self._now(), job["id"]),
                                )
                                event_row = connection.execute(
                                    """
                                    INSERT INTO deployment_events(
                                        deployment_id, kind, message, created_at
                                    ) VALUES (
                                        ?, 'restart_start_requested',
                                        'Restart accepted while preserving the encrypted workspace', ?
                                    ) RETURNING id
                                    """,
                                    (job["deployment_id"], self._now()),
                                ).fetchone()
                        finally:
                            connection.close()
                        self.lifecycle_hub.publish(
                            str(job["user_id"]),
                            {
                                "event_id": int(event_row["id"]),
                                "deployment_id": job["deployment_id"],
                                "status": "RESTARTING",
                                "status_reason": self._customer_status_reason(
                                    "RESTARTING"
                                ),
                                "updated_at": self._iso(self._now()),
                                "ready_at": None,
                                "terminated_at": None,
                            },
                        )
                elif (
                    job["state"] == "START_REQUESTED"
                    and live_status == "READY"
                ):
                    connection = self._connection()
                    try:
                        with self.database.transaction(connection):
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'COMPLETED', updated_at = ?
                                WHERE id = ?
                                """,
                                (self._now(), job["id"]),
                            )
                            event_row = connection.execute(
                                """
                                INSERT INTO deployment_events(
                                    deployment_id, kind, message, created_at
                                ) VALUES (
                                    ?, 'restart_completed',
                                    'Restart completed and the instance is ready', ?
                                ) RETURNING id
                                """,
                                (job["deployment_id"], self._now()),
                            ).fetchone()
                    finally:
                        connection.close()
                    self.lifecycle_hub.publish(
                        str(job["user_id"]),
                        {
                            "event_id": int(event_row["id"]),
                            "deployment_id": job["deployment_id"],
                            "status": "READY",
                            "status_reason": "",
                            "updated_at": self._iso(self._now()),
                            "ready_at": self._iso(self._now()),
                            "terminated_at": None,
                        },
                    )
                elif live_status in {"FAILED", "TERMINATED"}:
                    connection = self._connection()
                    try:
                        connection.execute(
                            """
                            UPDATE restart_jobs
                            SET state = 'FAILED', error = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                f"Instance entered {live_status}",
                                self._now(),
                                job["id"],
                            ),
                        )
                    finally:
                        connection.close()
            return len(rows)
        finally:
            self._background_lock.release()

    def background_tick(self) -> None:
        if not self._background_lock.acquire(blocking=False):
            return
        try:
            overview = self._overview()
            try:
                usage = self.infra.usage()
                self._sync_usage_and_ledger(usage, overview)
            except InfraError:
                usage = None
            now = self._now()
            live_by_id = {
                item["id"]: item for item in overview.get("instances", [])
            }
            connection = self._connection()
            try:
                rows = connection.execute(
                    """
                    SELECT * FROM deployments
                    WHERE infra_instance_id IS NOT NULL
                      AND status NOT IN ('TERMINATED', 'FAILED')
                    """
                ).fetchall()
                self._refresh_live_statuses(
                    connection, rows, live_by_id, now, fleet_overview=overview
                )
                jobs = connection.execute(
                    """
                    SELECT r.*, d.infra_instance_id
                    FROM restart_jobs r
                    JOIN deployments d ON d.id = r.deployment_id
                    WHERE r.state IN ('WAITING_STOP', 'START_REQUESTED')
                    """
                ).fetchall()
            finally:
                connection.close()
            for job in jobs:
                live = live_by_id.get(job["infra_instance_id"])
                if live is None:
                    continue
                if job["state"] == "WAITING_STOP" and live.get("status") == "STOPPED":
                    try:
                        self.infra.transition(job["infra_instance_id"], "start")
                    except InfraError as error:
                        connection = self._connection()
                        try:
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'FAILED', error = ?, updated_at = ?
                                WHERE id = ?
                                """,
                                (str(error), self._now(), job["id"]),
                            )
                        finally:
                            connection.close()
                    else:
                        connection = self._connection()
                        try:
                            connection.execute(
                                """
                                UPDATE restart_jobs
                                SET state = 'START_REQUESTED', updated_at = ?
                                WHERE id = ?
                                """,
                                (self._now(), job["id"]),
                            )
                        finally:
                            connection.close()
                elif (
                    job["state"] == "START_REQUESTED"
                    and live.get("status") == "READY"
                ):
                    connection = self._connection()
                    try:
                        connection.execute(
                            """
                            UPDATE restart_jobs
                            SET state = 'COMPLETED', updated_at = ?
                            WHERE id = ?
                            """,
                            (self._now(), job["id"]),
                        )
                    finally:
                        connection.close()
                elif live.get("status") in {"FAILED", "TERMINATED"}:
                    connection = self._connection()
                    try:
                        connection.execute(
                            """
                            UPDATE restart_jobs
                            SET state = 'FAILED', error = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                f"Instance entered {live.get('status')}",
                                self._now(),
                                job["id"],
                            ),
                        )
                    finally:
                        connection.close()
            if self.config.get("balance_enforcement", True):
                self._enforce_balances()
            try:
                self.billing.balance_notifications.evaluate_due()
            except Exception:
                # Persistent warning state is rebuilt on the next tick. A
                # notification failure must not interrupt usage reconciliation.
                pass
            try:
                self.billing.reconcile_due()
            except Exception:
                # Payment and invoice retries are durable; a transient provider
                # outage must not interrupt usage or scheduler reconciliation.
                pass
            try:
                self.founder_notifications.prepare_due(
                    now=now,
                    fleet_overview=overview,
                    operational_context_provider=self._founder_operational_context,
                )
            except Exception:
                # Founder event capture is durable and isolated from customer
                # billing, scheduling and lifecycle authority.
                pass
            try:
                self.discovery.cleanup()
            except Exception:
                # A deferred marketing purge must not block security or billing reconciliation.
                import logging
                logging.getLogger(__name__).warning("Early access retention will retry")
            try:
                self.legal.run_configured_retention()
            except Exception:
                # Retention runs are durably audited and bounded. A failed run
                # must not interrupt customer lifecycle or billing security.
                pass
            fiscal_now = self._now()
            if fiscal_now - self._last_fiscal_threshold_evaluation_at >= 60:
                try:
                    self.fiscal_thresholds.evaluate_due(now=fiscal_now)
                    self._last_fiscal_threshold_evaluation_at = fiscal_now
                except Exception:
                    # Threshold state is recalculated on the next bounded tick.
                    # Monitoring failure must not stop billing reconciliation.
                    pass
            try:
                self.transactional_email.process_due(limit=50)
            except Exception:
                # The outbox is durable and retries on the next tick when the
                # owner has configured official SMTP credentials.
                pass
            try:
                self.founder_notifications.sync_delivery_statuses(now=self._now())
            except Exception:
                # Delivery status mirrors remain refreshable on the next tick.
                pass
            try:
                self.transactional_email.refresh_health(max_age_s=300)
            except Exception:
                # Provider health probing is operational evidence; a transient
                # connection failure must not interrupt lifecycle or billing.
                pass
            try:
                self.email_inbox.sync_due(limit=20)
            except Exception:
                # IMAP failures are recorded by the email health store and must
                # not interrupt lifecycle reconciliation or billing.
                pass
            try:
                self._publish_commercial_observations()
            except Exception:
                # Monitoring export is isolated from scheduling and billing.
                # The bounded report is replaced on the next healthy tick.
                pass
        finally:
            self._background_lock.release()

    def _founder_operational_context(self) -> dict[str, Any]:
        control_status, _control_error = self._notification_control_status()
        incidents: list[str] = []
        if isinstance(control_status, dict):
            alert_state = control_status.get("alert_state")
            active = (
                alert_state.get("active_incidents")
                if isinstance(alert_state, dict)
                else None
            )
            if isinstance(active, list):
                for item in active[:20]:
                    if not isinstance(item, dict):
                        continue
                    severity = str(item.get("severity") or "warning").upper()
                    subject = str(
                        item.get("subject_name")
                        or item.get("category")
                        or "Operational incident"
                    )
                    incidents.append(f"{severity}: {subject[:180]}")
        return {"incidents": incidents}

    def _security_operational_observations(self, now: float) -> list[dict[str, Any]]:
        since = now - 900
        connection = self._connection()
        try:
            mfa_failures = int(
                connection.execute(
                    """
                    SELECT count(*) FROM audit_events
                    WHERE action IN ('auth.mfa', 'admin.mfa_step_up')
                      AND outcome = 'failed' AND created_at >= ?
                    """,
                    (since,),
                ).fetchone()[0]
            )
            login_failures = int(
                connection.execute(
                    """
                    SELECT count(*) FROM audit_events
                    WHERE action = 'auth.login' AND outcome = 'failed' AND created_at >= ?
                    """,
                    (since,),
                ).fetchone()[0]
            )
            access_denials = int(
                connection.execute(
                    """
                    SELECT count(*) FROM audit_events
                    WHERE action IN (
                        'account.public_ssh_denied', 'workspace.access_denied',
                        'gateway.access_denied'
                    ) AND outcome = 'denied' AND created_at >= ?
                    """,
                    (since,),
                ).fetchone()[0]
            )
        finally:
            connection.close()
        observations: list[dict[str, Any]] = []
        if mfa_failures >= 3:
            observations.append(
                {
                    "category": "security.admin_mfa_failure",
                    "subject_id": "administrator-mfa",
                    "subject_name": "Administrator TOTP verification",
                    "condition": "repeated_verification_failure",
                    "service": "Coresome commercial security",
                    "severity": "warning",
                    "summary": "Repeated failed administrator MFA attempts were recorded.",
                    "measured": {"failures_15m": mfa_failures},
                }
            )
        if login_failures >= 20:
            observations.append(
                {
                    "category": "security.suspicious_auth",
                    "subject_id": "customer-login",
                    "subject_name": "Coresome account authentication",
                    "condition": "repeated_login_failure",
                    "service": "Coresome commercial security",
                    "severity": "warning",
                    "summary": "An elevated number of failed customer sign-in attempts was recorded.",
                    "measured": {"failures_15m": login_failures},
                }
            )
        if access_denials >= 10:
            observations.append(
                {
                    "category": "security.unauthorized_access",
                    "subject_id": "public-workspace-access",
                    "subject_name": "Public SSH and browser workspace authorization",
                    "condition": "repeated_denied_access",
                    "service": "Coresome commercial security",
                    "severity": "warning",
                    "summary": "Repeated denied SSH or workspace access attempts were recorded.",
                    "measured": {"denials_15m": access_denials},
                }
            )
        return observations

    def _database_operational_observations(self) -> list[dict[str, Any]]:
        if self.database.backend != "postgresql":
            return []
        connection = self._connection()
        try:
            current_row = connection.execute(
                """
                SELECT count(*) AS current_connections
                FROM pg_stat_activity WHERE datname = current_database()
                """
            ).fetchone()
            limit_row = connection.execute(
                "SELECT current_setting('max_connections') AS connection_limit"
            ).fetchone()
        finally:
            connection.close()
        current = int(current_row["current_connections"] or 0)
        limit = max(1, int(limit_row["connection_limit"] or 1))
        ratio = current / limit
        if ratio < 0.8:
            return []
        return [
            {
                "category": "platform.database",
                "subject_id": "postgresql-connections",
                "subject_name": "Production PostgreSQL connection capacity",
                "condition": "connection_pressure",
                "service": "Coresome PostgreSQL",
                "severity": "error",
                "summary": "Production PostgreSQL connections are approaching the configured server limit.",
                "measured": {
                    "current_connections": current,
                    "connection_limit": limit,
                    "utilization_percent": round(ratio * 100, 1),
                },
            }
        ]

    def _publish_commercial_observations(self) -> None:
        now = self._now()
        if now - self._last_commercial_observations_at < 60:
            return
        submit = getattr(self.infra, "submit_commercial_observations", None)
        if not callable(submit):
            return
        self._last_commercial_observations_at = now
        observations = (
            self.billing.operational_observations()
            + self.transactional_email.operational_observations()
            + self._security_operational_observations(now)
            + self._database_operational_observations()
        )
        submit(
            {
                "source": "coresome-commercial",
                "generated_at": utc_iso(now),
                "observations": observations[:50],
            }
        )

    def _enforce_balances(self) -> None:
        now_for_balance = self._now()
        connection = self._connection()
        try:
            rows = connection.execute(
                """
                SELECT d.id, d.user_id, d.infra_instance_id, d.status, d.name,
                       d.storage_gb,
                       COALESCE((
                           SELECT SUM(l.amount_units) FROM real_credit_ledger l
                           WHERE l.user_id = d.user_id
                       ), 0) AS real_balance_units,
                       COALESCE((
                           SELECT SUM(
                               COALESCE((SELECT SUM(pl.amount_units)
                                         FROM promotional_credit_ledger pl
                                         WHERE pl.grant_id = g.id), 0)
                           )
                           FROM promotional_credit_grants g
                           WHERE g.user_id = d.user_id AND g.revoked_at IS NULL
                             AND g.expires_at > ?
                       ), 0) AS promotional_balance_units,
                       COALESCE((
                           SELECT SUM(s.cost_usd) FROM usage_snapshots s
                           WHERE s.deployment_id = d.id AND s.stopped_at IS NULL
                       ), 0) AS open_cost
                FROM deployments d
                WHERE d.funding_mode = 'REAL'
                  AND d.status IN ('READY', 'STOPPING', 'STOPPED', 'STARTING')
                  AND d.infra_instance_id IS NOT NULL
                """,
                (now_for_balance,),
            ).fetchall()
        finally:
            connection.close()
        for row in rows:
            open_units = int(
                (
                    Decimal(str(row["open_cost"] or 0))
                    * Decimal(100_000_000)
                ).quantize(Decimal("1"))
            )
            available_units = (
                int(row["real_balance_units"] or 0)
                + int(row["promotional_balance_units"] or 0)
                - open_units
            )
            if available_units > 0:
                continue
            if row["status"] != "READY":
                now = self._now()
                connection = self._connection()
                try:
                    with self.database.transaction(connection):
                        existing = connection.execute(
                            """
                            SELECT 1 FROM deployment_events
                            WHERE deployment_id = ?
                              AND kind = 'balance_exhausted_reservation'
                            """,
                            (row["id"],),
                        ).fetchone()
                        if existing is None:
                            connection.execute(
                                """
                                INSERT INTO deployment_events(
                                    deployment_id, kind, message, created_at
                                ) VALUES (?, 'balance_exhausted_reservation', ?, ?)
                                """,
                                (
                                    row["id"],
                                    (
                                        "Paid and promotional service-credit balance "
                                        "no longer covers open usage. Capacity stays "
                                        "reserved; terminate the instance to release "
                                        "it or add approved credit."
                                    ),
                                    now,
                                ),
                            )
                finally:
                    connection.close()
                continue
            try:
                self.infra.transition(row["infra_instance_id"], "stop")
            except InfraError:
                continue
            now = self._now()
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE deployments
                        SET status = 'STOPPING',
                            status_reason = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        ("service_credit_exhausted", now, row["id"]),
                    )
                    connection.execute(
                        """
                        INSERT INTO deployment_events(
                            deployment_id, kind, message, created_at
                        ) VALUES (?, 'balance_exhausted_stop', ?, ?)
                        """,
                        (
                            row["id"],
                            (
                                "The paid and promotional service-credit balance was "
                                "exhausted; the workload was stopped while encrypted "
                                "storage and its reservation remain."
                            ),
                            now,
                        ),
                    )
                    self._audit(
                        connection,
                        "billing.balance_exhausted_stop",
                        actor_user_id=row["user_id"],
                        actor_role="customer",
                        target_type="deployment",
                        target_id=row["id"],
                        detail={
                            "action": "stop",
                            "funding_sources": ["paid", "promotional"],
                        },
                        now=now,
                    )
            finally:
                connection.close()
            try:
                self.billing.balance_notifications.record_exhaustion(
                    str(row["user_id"]),
                    stopped_resource=str(row["name"] or row["id"]),
                    retained_storage_gb=int(row["storage_gb"] or 0),
                )
            except Exception:
                # The stop decision and audit trail are authoritative; the
                # durable notification state is retried on later ticks.
                pass

    def create_user_direct(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        role: str = "customer",
        status: str = "PENDING",
        email_verified: bool = False,
    ) -> dict[str, Any]:
        clean_email = normalize_email(email)
        clean_name = validate_display_name(display_name)
        clean_password = validate_password(password)
        if role not in {"customer", "admin"}:
            raise ValueError("role must be customer or admin")
        if status not in {"PENDING", "APPROVED", "SUSPENDED", "REJECTED"}:
            raise ValueError("invalid account status")
        now = self._now()
        user_id = f"usr-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, theme_preference, created_at, updated_at,
                        approved_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'dark', ?, ?, ?)
                    """,
                    (
                        user_id,
                        clean_email,
                        clean_name,
                        hash_password(clean_password),
                        role,
                        status,
                        1 if email_verified or status == "APPROVED" else 0,
                        now,
                        now,
                        now if status == "APPROVED" else None,
                    ),
                )
                self._audit(
                    connection,
                    "operator.account_created",
                    actor_role="operator",
                    target_type="account",
                    target_id=user_id,
                    detail={"role": role, "status": status},
                    now=now,
                )
                row = connection.execute(
                    "SELECT * FROM users WHERE id = ?", (user_id,)
                ).fetchone()
                return self._user_public(row)
        finally:
            connection.close()

    def issue_invite_direct(
        self,
        *,
        created_by: str,
        email: str | None = None,
        ttl_hours: int = 24,
    ) -> dict[str, Any]:
        clean_email = normalize_email(email) if email else None
        ttl_hours = max(1, min(int(ttl_hours), 168))
        code = "inv_" + new_token(24)
        now = self._now()
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                creator = connection.execute(
                    "SELECT id FROM users WHERE id = ?", (created_by,)
                ).fetchone()
                if creator is None:
                    raise ServiceError(
                        404, "ADMIN_NOT_FOUND", "Invite creator was not found"
                    )
                connection.execute(
                    """
                    INSERT INTO invitations(
                        code_hash, email, created_by, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        token_hash(code),
                        clean_email,
                        created_by,
                        now,
                        now + ttl_hours * 3600,
                    ),
                )
                self._audit(
                    connection,
                    "operator.invite_created",
                    actor_user_id=created_by,
                    actor_role="operator",
                    target_type="invite",
                    target_id=token_hash(code)[:16],
                    detail={"email": clean_email},
                    now=now,
                )
        finally:
            connection.close()
        return {"invite_code": code, "email": clean_email, "expires_at": self._iso(now + ttl_hours * 3600)}

    def issue_account_token_direct(
        self, *, email: str, purpose: str
    ) -> dict[str, Any]:
        if purpose not in {"verify_email", "reset_password"}:
            raise ValueError("unsupported token purpose")
        clean_email = normalize_email(email)
        token = new_token()
        now = self._now()
        ttl = (
            max(300, min(int(self.config.get("password_reset_token_ttl_s", 3600)), 7200))
            if purpose == "reset_password"
            else max(
                300,
                min(int(self.config.get("email_verification_token_ttl_s", 3600)), 86400),
            )
        )
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                user = connection.execute(
                    "SELECT id FROM users WHERE email = ?", (clean_email,)
                ).fetchone()
                if user is None:
                    raise ServiceError(404, "ACCOUNT_NOT_FOUND", "Account not found")
                connection.execute(
                    """
                    INSERT INTO account_tokens(
                        token_hash, user_id, purpose, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (token_hash(token), user["id"], purpose, now, now + ttl),
                )
                self._audit(
                    connection,
                    f"operator.{purpose}_token",
                    target_type="account",
                    target_id=user["id"],
                    actor_role="operator",
                    now=now,
                )
        finally:
            connection.close()
        return {"token": token, "purpose": purpose, "expires_at": self._iso(now + ttl)}
