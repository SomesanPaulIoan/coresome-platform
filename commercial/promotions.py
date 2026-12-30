from __future__ import annotations

import csv
import io
import json
import re
import time
import urllib.parse
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from coresome.common import utc_iso

from .money import MoneyError, UNITS_PER_USD, parse_credit_usd, units_to_decimal, units_to_display, units_to_usd
from .security import ValidationError, new_token, normalize_email, token_hash


PROMOTIONAL_ENTRY_TYPES = {
    "GRANT",
    "PROMO_USAGE",
    "PROMO_USAGE_REVERSAL",
    "PROMO_EXPIRY",
    "ADMIN_REVERSAL",
}

FOUNDING_BETA_CAMPAIGN_ID = "founding-beta-001"
FOUNDING_BETA_CREDIT_UNITS = 10 * UNITS_PER_USD
DEFAULT_INVITATION_EXPIRES_DAYS = 30
DEFAULT_CREDIT_EXPIRES_DAYS = 30
LIMITATIONS_VERSION = "founding-beta-2026-12-25"
MAX_BATCH_COUNT = 5000
DEFAULT_INVITATION_MESSAGE_TEMPLATE = """Hi!

I'm Paul, the founder of Coresome, a new European GPU cloud platform that I'm building with a simple vision: making powerful GPU infrastructure more accessible, affordable and enjoyable for developers, researchers and teams working with AI.

We've built our own infrastructure from the ground up, offering dedicated GPU resources, ready-to-use machine learning environments, direct SSH access, JupyterLab and transparent, usage-based pricing.

For our Founding Beta, we're making 20 GPUs available:

- 11 × NVIDIA RTX 5080
- 5 × NVIDIA RTX 4090
- 4 × NVIDIA RTX 4080

We're already prepared to expand to 40 GPUs for our full commercial launch, with an additional 8 RTX 5080s, 6 RTX 4090s and 6 RTX 3090s.

Looking further ahead, we're aiming to reach 70 GPUs by mid-February 2027, ideally by adding another 30 RTX 5080s with 24 GB of VRAM — assuming the rumored models become available. Fingers crossed!

As we're welcoming our first users, I'd genuinely love for you to be part of this journey.

As a welcome gift, I'd like to offer you $10 in complimentary GPU compute credits, with no obligation to make a purchase. Whether you're training models, running inference or experimenting with new ideas, I'd love for you to give Coresome a try.

Here's your personal invitation: [Invitation Link]

We're at the beginning of something exciting, and I want Coresome to grow alongside the people who actually use it. Your experience, feedback and ideas would mean a great deal to me personally.

Thank you for taking the time to read this. I hope to welcome you to the Coresome ecosystem!

Warm regards,

Paul-Ioan Someșan
Founder, Coresome
https://coresome.eu"""


class PromotionError(RuntimeError):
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


def _text(value: Any, label: str, *, minimum: int, maximum: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) < minimum or len(text) > maximum or any(ord(ch) < 32 for ch in text):
        raise PromotionError(
            400,
            "INVALID_PROMOTION_INPUT",
            f"{label} must be between {minimum} and {maximum} characters",
        )
    return text


def _integer(value: Any, label: str, *, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as error:
        raise PromotionError(400, "INVALID_PROMOTION_INPUT", f"{label} must be an integer") from error
    if number < minimum or number > maximum:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_INPUT",
            f"{label} must be between {minimum} and {maximum}",
        )
    return number


def _optional_integer(
    value: Any, label: str, *, minimum: int = 1
) -> int | None:
    if value in {None, ""}:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError) as error:
        raise PromotionError(
            400, "INVALID_PROMOTION_INPUT", f"{label} must be an integer"
        ) from error
    if number < minimum:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_INPUT",
            f"{label} must be at least {minimum} when configured",
        )
    return number


def _credit_units(value: Any) -> int:
    try:
        _minor, units = parse_credit_usd(value)
    except (MoneyError, ValueError) as error:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_CREDIT",
            "Promotional credit must be a positive USD amount with at most two decimal places",
        ) from error
    if units <= 0 or units > 10_000 * UNITS_PER_USD:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_CREDIT",
            "Promotional credit must be between $0.01 and $10,000.00",
        )
    return units


def _fixed_founding_beta_units(value: Any) -> int:
    units = _credit_units(value)
    if units != FOUNDING_BETA_CREDIT_UNITS:
        raise PromotionError(
            400,
            "PROMOTION_CREDIT_FIXED",
            "Founding Beta invitations must grant exactly $10.00 USD",
        )
    return units


def _campaign_face_value_units(value: Any) -> int:
    try:
        _minor, units = parse_credit_usd(value)
    except (MoneyError, ValueError) as error:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_BUDGET",
            "Campaign face value must be a positive USD amount with at most two decimal places",
        ) from error
    if units <= 0:
        raise PromotionError(
            400,
            "INVALID_PROMOTION_BUDGET",
            "Campaign face value must be greater than zero",
        )
    return units


def _optional_face_value_units(value: Any) -> int | None:
    if value in {None, ""}:
        return None
    return _campaign_face_value_units(value)


def _message_template(value: Any) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text or len(text) > 12000:
        raise PromotionError(
            400,
            "INVALID_INVITATION_MESSAGE_TEMPLATE",
            "Invitation message template must be between 1 and 12,000 characters",
        )
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in text):
        raise PromotionError(
            400,
            "INVALID_INVITATION_MESSAGE_TEMPLATE",
            "Invitation message template contains an unsupported control character",
        )
    if "[Invitation Link]" not in text:
        raise PromotionError(
            400,
            "INVITATION_LINK_PLACEHOLDER_REQUIRED",
            "Invitation message template must include [Invitation Link]",
        )
    if re.search(r"(?:cor_|inv_)[A-Za-z0-9_-]{20,}", text):
        raise PromotionError(
            400,
            "RAW_INVITATION_TOKEN_FORBIDDEN",
            "Do not store a live invitation code or link in the reusable template",
        )
    return text


class PromotionPlatform:
    """Invitation campaigns and an isolated promotional-credit ledger."""

    def __init__(
        self,
        database: Any,
        public_origin: str,
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.database = database
        self.public_origin = public_origin.rstrip("/")
        self.clock = clock or time.time

    def _now(self) -> float:
        return float(self.clock())

    def _share_url(self, code: str) -> str:
        # The one-time code is carried in the URL fragment, which browsers do
        # not send to the server, reverse proxy or access logs.
        return (
            f"{self.public_origin}/register#invite="
            f"{urllib.parse.quote(code, safe='')}"
        )

    @staticmethod
    def _iso(value: float | int | None) -> str | None:
        return utc_iso(float(value)) if value is not None else None

    def create_campaign(
        self,
        connection: Any,
        actor_id: str,
        payload: dict[str, Any],
        *,
        now: float,
    ) -> dict[str, Any]:
        name = _text(payload.get("name"), "Campaign name", minimum=2, maximum=120)
        notes = str(payload.get("notes") or "").strip()
        if len(notes) > 2000 or any(ord(ch) < 32 and ch not in "\n\t" for ch in notes):
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Campaign notes must be at most 2,000 characters")
        units = _fixed_founding_beta_units(
            payload.get("credit_amount_usd", "10.00")
        )
        invitation_days = _integer(
            payload.get(
                "invitation_expires_days", DEFAULT_INVITATION_EXPIRES_DAYS
            ),
            "Invitation expiry",
            minimum=1,
            maximum=365,
        )
        credit_days = _integer(
            payload.get(
                "credit_expires_days", DEFAULT_CREDIT_EXPIRES_DAYS
            ),
            "Promotional credit expiry",
            minimum=1,
            maximum=730,
        )
        invitation_limit = _optional_integer(
            payload.get("invitation_limit"), "Invitation limit"
        )
        redemption_limit = _optional_integer(
            payload.get("redemption_limit"), "Redemption limit"
        )
        face_value_limit_units = _optional_face_value_units(
            payload.get("face_value_limit_usd")
        )
        template_raw = payload.get("invitation_message_template")
        message_template = (
            DEFAULT_INVITATION_MESSAGE_TEMPLATE
            if template_raw in {None, ""}
            else _message_template(template_raw)
        )
        requested_identifier = str(payload.get("identifier") or "").strip().lower()
        if requested_identifier:
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", requested_identifier):
                raise PromotionError(
                    400,
                    "INVALID_CAMPAIGN_IDENTIFIER",
                    "Campaign identifier must use lowercase letters, numbers and hyphens",
                )
            campaign_id = requested_identifier
        else:
            campaign_id = f"camp-{uuid.uuid4()}"
        enabled_raw = payload.get("enabled", False)
        if not isinstance(enabled_raw, bool):
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Campaign enabled must be a boolean")
        if connection.execute(
            "SELECT 1 FROM promotion_campaigns WHERE id = ?", (campaign_id,)
        ).fetchone() is not None:
            raise PromotionError(
                409,
                "CAMPAIGN_IDENTIFIER_EXISTS",
                "A campaign with that identifier already exists",
            )
        connection.execute(
            """
            INSERT INTO promotion_campaigns(
                id, name, notes, enabled, credit_units,
                invitation_expires_days, credit_expires_days,
                invitation_limit, redemption_limit, face_value_limit_units,
                invitation_message_template,
                created_by, created_at, updated_at, enabled_at, archived_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                campaign_id,
                name,
                notes,
                1 if enabled_raw else 0,
                units,
                invitation_days,
                credit_days,
                invitation_limit,
                redemption_limit,
                face_value_limit_units,
                message_template,
                actor_id,
                now,
                now,
                now if enabled_raw else None,
            ),
        )
        return self._campaign_public(
            connection.execute(
                "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
            ).fetchone(),
            now=now,
        )

    def _campaign_for_write(self, connection, campaign_id):
        # Serialize even different codes competing for the last funded slot.
        lock = " FOR UPDATE" if self.database.backend == "postgresql" else ""
        return connection.execute(
            "SELECT * FROM promotion_campaigns WHERE id = ?" + lock, (campaign_id,)
        ).fetchone()

    @staticmethod
    def _pending(connection, campaign_id):
        # A claimed invitation remains committed until account verification.
        # This survives deletion of the enquiry and never creates spendable credit.
        return int(connection.execute(
            """SELECT COUNT(*) FROM invitations i
               WHERE i.campaign_id=? AND i.used_at IS NOT NULL AND i.revoked_at IS NULL
               AND NOT EXISTS (SELECT 1 FROM promotional_credit_grants g
                               WHERE g.user_id=i.used_by AND g.invitation_hash=i.code_hash)""",
            (campaign_id,),
        ).fetchone()[0])

    @staticmethod
    def _unclaimed_welcome(connection, campaign_id, now):
        # A request cannot be removed without cancelling its unused invitation.
        return int(connection.execute(
            """SELECT COUNT(*) FROM invitations i JOIN early_requests r ON r.invite_hash=i.code_hash
               WHERE i.campaign_id=? AND i.used_at IS NULL AND i.revoked_at IS NULL AND i.expires_at>?""",
            (campaign_id, now),
        ).fetchone()[0])

    @staticmethod
    def _welcome_batch(connection, invitation):
        if not invitation["batch_id"]:
            return False
        batch = connection.execute(
            "SELECT metadata_json FROM promotion_batches WHERE id=? AND campaign_id=?",
            (invitation["batch_id"], invitation["campaign_id"]),
        ).fetchone()
        return bool(batch and json.loads(batch[0]).get("grant_on_verification") is True)

    def welcome_budget(self, connection, campaign, now):
        """One calculation for the owner view and the locked issuance check."""
        if campaign is None:
            return dict(slots=0, remaining_usd=None, reason="Founding Beta campaign unavailable.")
        limit = campaign["face_value_limit_units"]
        reason = ""
        if limit is None:
            reason = "Set a face-value limit to fund welcome invitations."
        elif (not campaign["enabled"] or campaign["archived_at"] is not None
              or campaign["credit_units"] != FOUNDING_BETA_CREDIT_UNITS):
            reason = "Activate the $10 Founding Beta campaign to issue invitations."
        elif not connection.execute(
            """SELECT 1 FROM beta_activation_acknowledgements a, promotion_access_controls c
               WHERE a.campaign_id=? AND a.scope='RESTRICTED_BETA'
               AND c.id=1 AND c.redemptions_enabled=1""", (campaign["id"],)
        ).fetchone():
            reason = "Check the restricted beta acknowledgement and redemption controls."
        invites = connection.execute(
            """SELECT COUNT(*) AS issued, COUNT(CASE WHEN used_at IS NULL AND revoked_at IS NULL
               AND expires_at>? THEN 1 END) AS available FROM invitations WHERE campaign_id=?""",
            (now, campaign["id"]),
        ).fetchone()
        grants = connection.execute(
            "SELECT COUNT(*) AS granted, COALESCE(SUM(initial_units),0) AS units FROM promotional_credit_grants WHERE campaign_id=?",
            (campaign["id"],),
        ).fetchone()
        reserved = int(invites["available"]) + self._pending(connection, campaign["id"])
        remaining = max(0, int(limit or 0) - int(grants["units"]) - reserved * FOUNDING_BETA_CREDIT_UNITS)
        slots = remaining // FOUNDING_BETA_CREDIT_UNITS
        if not slots and not reason:
            reason = "There is less than $10 left after grants and reserved invitations."
        if campaign["redemption_limit"] is not None:
            slots = min(slots, int(campaign["redemption_limit"]) - int(grants["granted"]) - reserved)
        if campaign["invitation_limit"] is not None:
            slots = min(slots, int(campaign["invitation_limit"]) - int(invites["issued"]))
        if slots <= 0 and not reason:
            reason = "The invitation or redemption limit has been reached."
        return dict(id=campaign["id"], name=campaign["name"],
                    remaining_usd=float(units_to_usd(remaining)) if limit is not None else None,
                    slots=0 if reason else slots, reason=reason,
                    reserved=reserved, granted=int(grants["granted"]))

    def welcome_slots(self, connection, campaign, now):
        return self.welcome_budget(connection, campaign, now)["slots"]

    def update_campaign(
        self,
        connection: Any,
        campaign_id: str,
        payload: dict[str, Any],
        *,
        now: float,
    ) -> dict[str, Any]:
        row = self._campaign_for_write(connection, campaign_id)
        if row is None:
            raise PromotionError(404, "CAMPAIGN_NOT_FOUND", "Promotion campaign not found")
        if row["archived_at"] is not None:
            raise PromotionError(409, "CAMPAIGN_ARCHIVED", "Archived campaigns cannot be changed")
        name = _text(payload.get("name", row["name"]), "Campaign name", minimum=2, maximum=120)
        notes = str(payload.get("notes", row["notes"]) or "").strip()
        if len(notes) > 2000:
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Campaign notes must be at most 2,000 characters")
        enabled = payload.get("enabled", bool(row["enabled"]))
        if not isinstance(enabled, bool):
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Campaign enabled must be a boolean")
        archived = payload.get("archived", False)
        if not isinstance(archived, bool):
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Campaign archived must be a boolean")
        invitation_limit = (
            row["invitation_limit"]
            if "invitation_limit" not in payload
            else _optional_integer(
                payload.get("invitation_limit"), "Invitation limit"
            )
        )
        redemption_limit = (
            row["redemption_limit"]
            if "redemption_limit" not in payload
            else _optional_integer(
                payload.get("redemption_limit"), "Redemption limit"
            )
        )
        face_value_limit_units = (
            row["face_value_limit_units"]
            if "face_value_limit_usd" not in payload
            else _optional_face_value_units(payload.get("face_value_limit_usd"))
        )
        message_template = (
            str(row["invitation_message_template"] or "")
            if "invitation_message_template" not in payload
            else _message_template(payload.get("invitation_message_template"))
        )
        if not message_template:
            message_template = DEFAULT_INVITATION_MESSAGE_TEMPLATE
        if invitation_limit is not None:
            issued = int(
                connection.execute(
                    "SELECT count(*) FROM invitations WHERE campaign_id = ?",
                    (campaign_id,),
                ).fetchone()[0]
            )
            if invitation_limit < issued:
                raise PromotionError(
                    409,
                    "CAMPAIGN_INVITATION_LIMIT_BELOW_ISSUED",
                    "The invitation limit cannot be lower than the number already issued",
                    details={"issued_invitations": issued},
                )
        committed = self._pending(connection, campaign_id) + self._unclaimed_welcome(connection, campaign_id, now)
        if committed and face_value_limit_units is None:
            raise PromotionError(409, "WELCOME_BUDGET_REQUIRED", "Keep a budget for outstanding welcome invitations")
        if redemption_limit is not None:
            redeemed = int(
                connection.execute(
                    "SELECT count(*) FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign_id,),
                ).fetchone()[0]
            )
            if redemption_limit < redeemed + committed:
                raise PromotionError(
                    409,
                    "CAMPAIGN_REDEMPTION_LIMIT_BELOW_REDEEMED",
                    "The redemption limit cannot be lower than grants and outstanding welcome invitations",
                    details={"successful_redemptions": redeemed},
                )
        if face_value_limit_units is not None:
            granted_units = int(
                connection.execute(
                    "SELECT COALESCE(SUM(initial_units), 0) "
                    "FROM promotional_credit_grants WHERE campaign_id = ?",
                    (campaign_id,),
                ).fetchone()[0]
            )
            if face_value_limit_units < granted_units + committed * FOUNDING_BETA_CREDIT_UNITS:
                raise PromotionError(
                    409,
                    "CAMPAIGN_FACE_VALUE_LIMIT_BELOW_GRANTED",
                    "The promotional face-value limit cannot be lower than grants and outstanding welcome invitations",
                    details={"granted_face_value_units": granted_units},
                )
        connection.execute(
            """
            UPDATE promotion_campaigns
            SET name = ?, notes = ?, enabled = ?, enabled_at = ?, archived_at = ?,
                invitation_limit = ?, redemption_limit = ?,
                face_value_limit_units = ?, invitation_message_template = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                name,
                notes,
                1 if enabled and not archived else 0,
                (
                    now
                    if enabled and not archived and not row["enabled"]
                    else row["enabled_at"]
                ),
                now if archived else None,
                invitation_limit,
                redemption_limit,
                face_value_limit_units,
                message_template,
                now,
                campaign_id,
            ),
        )
        return self._campaign_public(
            connection.execute(
                "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
            ).fetchone(),
            now=now,
        )

    def issue_batch(
        self,
        connection: Any,
        actor_id: str,
        payload: dict[str, Any],
        *,
        now: float,
        delivery_code: str | None = None,
    ) -> dict[str, Any]:
        campaign_id = str(payload.get("campaign_id") or "").strip()
        campaign = self._campaign_for_write(connection, campaign_id)
        if campaign is None:
            raise PromotionError(404, "CAMPAIGN_NOT_FOUND", "Promotion campaign not found")
        if not campaign["enabled"] or campaign["archived_at"] is not None:
            raise PromotionError(409, "CAMPAIGN_NOT_ACTIVE", "Enable the campaign before generating invitation links")
        if delivery_code and not self.welcome_slots(connection, campaign, now):
            raise PromotionError(
                409, "WELCOME_UNAVAILABLE",
                "Choose an active Founding Beta campaign with a funded $10 slot in Promotions.",
            )
        label = _text(payload.get("label") or "Invitation batch", "Batch label", minimum=2, maximum=120)
        invitation_days = _integer(
            payload.get(
                "invitation_expires_days", campaign["invitation_expires_days"]
            ),
            "Invitation expiry",
            minimum=1,
            maximum=365,
        )
        raw_emails = payload.get("emails")
        emails: list[str | None]
        if raw_emails is not None:
            if not isinstance(raw_emails, list) or not raw_emails:
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "emails must be a non-empty list")
            if len(raw_emails) > MAX_BATCH_COUNT:
                raise PromotionError(
                    400,
                    "INVALID_PROMOTION_BATCH_SIZE",
                    f"A single request may generate at most {MAX_BATCH_COUNT:,} invitations; repeat for a larger total",
                )
            emails = []
            for value in raw_emails:
                if value in {None, ""}:
                    emails.append(None)
                    continue
                try:
                    emails.append(normalize_email(value))
                except ValidationError as error:
                    raise PromotionError(400, "INVALID_PROMOTION_INPUT", str(error)) from error
            if len({email for email in emails if email}) != len([email for email in emails if email]):
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Each email may appear only once in a batch")
            count = len(emails)
            supplied_count = (
                _integer(
                    payload.get("count"),
                    "Invitation count",
                    minimum=1,
                    maximum=MAX_BATCH_COUNT,
                )
                if payload.get("count") is not None
                else count
            )
            if supplied_count != count:
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "count must match the supplied email list")
        else:
            count = _integer(
                payload.get("count", 1),
                "Invitation count",
                minimum=1,
                maximum=MAX_BATCH_COUNT,
            )
            emails = [None] * count
        note = str(payload.get("note") or "").strip()
        if len(note) > 500:
            raise PromotionError(400, "INVALID_PROMOTION_INPUT", "Invitation note must be at most 500 characters")
        issued_count = int(
            connection.execute(
                "SELECT count(*) FROM invitations WHERE campaign_id = ?",
                (campaign_id,),
            ).fetchone()[0]
        )
        invitation_limit = campaign["invitation_limit"]
        if invitation_limit is not None:
            remaining = max(0, int(invitation_limit) - issued_count)
            if count > remaining:
                raise PromotionError(
                    409,
                    "CAMPAIGN_INVITATION_LIMIT",
                    (
                        "This campaign has an administrator-configured invitation limit of "
                        f"{int(invitation_limit)}; {remaining} remain"
                    ),
                    details={
                        "invitation_limit": int(invitation_limit),
                        "issued_invitations": issued_count,
                        "remaining_invitations": remaining,
                    },
                )
        batch_id = f"batch-{uuid.uuid4()}"
        expires_at = now + invitation_days * 86_400
        face_value_units = count * int(campaign["credit_units"])
        message_template = str(
            campaign["invitation_message_template"]
            or DEFAULT_INVITATION_MESSAGE_TEMPLATE
        )
        connection.execute(
            """
            INSERT INTO promotion_batches(
                id, campaign_id, label, requested_count, created_count,
                expires_at, created_by, created_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                campaign_id,
                label,
                count,
                count,
                expires_at,
                actor_id,
                now,
                json.dumps(
                    {
                        "grant_on_verification": bool(delivery_code),
                        "credit_units": int(campaign["credit_units"]),
                        "invitation_expires_days": invitation_days,
                        "face_value_units": face_value_units,
                        "uses_default_message_template": (
                            message_template
                            == DEFAULT_INVITATION_MESSAGE_TEMPLATE
                        ),
                    },
                    sort_keys=True,
                ),
            ),
        )
        issued: list[dict[str, Any]] = []
        for email in emails:
            # A server-derived, single-recipient code lets the mail worker regenerate
            # the fragment without storing it. Never take a code from the request.
            if delivery_code and (count != 1 or not email):
                raise ValueError("Mail delivery requires a single bound address")
            code = delivery_code or "cor_" + new_token(24)
            code_hash = token_hash(code)
            connection.execute(
                """
                INSERT INTO invitations(
                    code_hash, email, created_by, created_at, expires_at,
                    campaign_id, batch_id, promo_credit_units,
                    promo_valid_days, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code_hash,
                    email,
                    actor_id,
                    now,
                    expires_at,
                    campaign_id,
                    batch_id,
                    int(campaign["credit_units"]),
                    int(campaign["credit_expires_days"]),
                    note,
                ),
            )
            issued.append(
                {
                    "invitation_id": code_hash,
                    "invite_code": code,
                    "share_url": self._share_url(code),
                    "email": email,
                    "recipient_label": note,
                    "expires_at": self._iso(expires_at),
                }
            )
        return {
            "batch_id": batch_id,
            "campaign_id": campaign_id,
            "label": label,
            "count": count,
            "face_value_usd": float(units_to_usd(face_value_units)),
            "face_value_exact_usd": units_to_display(face_value_units),
            "invitation_expires_days": invitation_days,
            "invitation_message_template": message_template,
            "created_at": self._iso(now),
            "invitations": issued,
            "notice": "Invitation codes are shown once. Copy or download the CSV now; Coresome stores only cryptographic hashes.",
        }

    def revoke_invitation(
        self,
        connection: Any,
        actor_id: str,
        invitation_id: str,
        *,
        now: float,
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM invitations WHERE code_hash = ?"
            + (" FOR UPDATE" if self.database.backend == "postgresql" else ""), (invitation_id,)
        ).fetchone()
        if row is None:
            raise PromotionError(404, "INVITATION_NOT_FOUND", "Invitation not found")
        if row["used_at"] is not None:
            raise PromotionError(409, "INVITATION_ALREADY_REDEEMED", "Redeemed invitations cannot be revoked")
        if row["revoked_at"] is not None:
            return self._invitation_public(row, now=now)
        connection.execute(
            "UPDATE invitations SET revoked_at = ?, revoked_by = ? WHERE code_hash = ?",
            (now, actor_id, invitation_id),
        )
        return self._invitation_public(
            connection.execute(
                "SELECT * FROM invitations WHERE code_hash = ?", (invitation_id,)
            ).fetchone(),
            now=now,
        )

    def invitation_for_redemption(
        self,
        connection: Any,
        code_hash: str,
        *,
        email: str | None = None,
        now: float,
    ) -> Any | None:
        query = (
            "SELECT * FROM invitations "
            "WHERE code_hash = ? AND used_at IS NULL "
            "AND revoked_at IS NULL AND expires_at > ?"
        )
        if self.database.backend == "postgresql":
            query += " FOR UPDATE"
        row = connection.execute(query, (code_hash, now)).fetchone()
        if row is None:
            return None
        bound_email = row["email"]
        if bound_email is not None and (
            not email or str(bound_email).casefold() != str(email).casefold()
        ):
            return None
        return row

    def redeem_invitation(
        self,
        connection: Any,
        invitation: Any,
        *,
        user_id: str,
        now: float,
        redeemer_email: str | None = None,
    ) -> dict[str, Any] | None:
        campaign_id = invitation["campaign_id"] if "campaign_id" in invitation.keys() else None
        if not campaign_id:
            return None
        if (
            invitation["used_at"] is not None
            or invitation["revoked_at"] is not None
            or float(invitation["expires_at"]) <= now
            or (
                invitation["email"] is not None
                and (
                    not redeemer_email
                    or str(invitation["email"]).casefold()
                    != str(redeemer_email).casefold()
                )
            )
        ):
            raise PromotionError(
                409,
                "INVITATION_UNAVAILABLE",
                "This invitation is invalid, expired, revoked, or already redeemed",
            )
        welcome = self._welcome_batch(connection, invitation)
        result = self._apply_invitation(
            connection, invitation, user_id=user_id, now=now, defer=welcome,
        )
        if result.get("granted") or result.get("pending_verification"):
            claimed = connection.execute(
                """UPDATE invitations SET used_by = ?, used_at = ?
                   WHERE code_hash = ? AND used_at IS NULL AND revoked_at IS NULL""",
                (user_id, now, invitation["code_hash"]),
            )
            if claimed.rowcount != 1:
                raise PromotionError(409, "INVITATION_UNAVAILABLE", "This invitation is unavailable")
        return result

    def activate_welcome(self, connection, user_id, now):
        # Called in the same transaction that consumes the account verification token.
        invitation = connection.execute(
            """SELECT i.* FROM invitations i JOIN users u ON u.id=i.used_by
               WHERE i.used_by=? AND i.used_at IS NOT NULL AND i.campaign_id IS NOT NULL
               AND NOT EXISTS (SELECT 1 FROM promotional_credit_grants WHERE user_id=u.id)""",
            (user_id,),
        ).fetchone()
        if not invitation or not self._welcome_batch(connection, invitation):
            return None
        if invitation["revoked_at"] is not None or not connection.execute(
            """SELECT 1 FROM users WHERE id=? AND email=? AND role='customer'
               AND status='APPROVED' AND email_verified=1""",
            (user_id, invitation["email"]),
        ).fetchone():
            raise PromotionError(409, "WELCOME_INELIGIBLE", "Account is not eligible for activation")
        return invitation, self._apply_invitation(
            connection, invitation, user_id=user_id, now=now, activating=True,
        )

    def _apply_invitation(self, connection, invitation, *, user_id, now, defer=False, activating=False):
        campaign_id = invitation["campaign_id"]
        campaign = self._campaign_for_write(connection, campaign_id)
        if (
            campaign is None
            or not campaign["enabled"]
            or campaign["archived_at"] is not None
        ):
            raise PromotionError(
                409,
                "CAMPAIGN_NOT_ACTIVE",
                "This promotional invitation is not active",
            )
        controls = connection.execute(
            "SELECT redemptions_enabled FROM promotion_access_controls WHERE id = 1"
        ).fetchone()
        if controls is None or not bool(controls["redemptions_enabled"]):
            raise PromotionError(
                409,
                "INVITATION_REDEMPTIONS_SUSPENDED",
                "New invitation redemptions are temporarily suspended",
            )
        if (defer or activating) and campaign["face_value_limit_units"] is None:
            raise PromotionError(409, "WELCOME_UNAVAILABLE", "Welcome credit is temporarily unavailable")
        units = int(invitation["promo_credit_units"] or 0)
        valid_days = int(invitation["promo_valid_days"] or 0)
        if units <= 0 or valid_days <= 0:
            raise PromotionError(
                409,
                "INVITATION_UNAVAILABLE",
                "This invitation is invalid, expired, revoked, or already redeemed",
            )
        if units != FOUNDING_BETA_CREDIT_UNITS:
            raise PromotionError(
                409,
                "PROMOTION_CREDIT_FIXED",
                "Promotional invitations must grant exactly $10.00 USD",
            )
        existing = connection.execute(
            "SELECT id FROM promotional_credit_grants WHERE user_id = ?", (user_id,)
        ).fetchone()
        if existing is not None:
            return {
                "granted": False,
                "reason": "initial_promotional_grant_already_used",
                "balance_usd": 0.0,
            }
        grant_totals = connection.execute(
            """
            SELECT count(*) AS total,
                   COALESCE(SUM(initial_units), 0) AS units
            FROM promotional_credit_grants
            WHERE campaign_id = ?
            """,
            (campaign_id,),
        ).fetchone()
        # An activation consumes its own reserved slot, never another customer's.
        pending = self._pending(connection, campaign_id) - int(activating)
        if not (activating or defer):
            pending += self._unclaimed_welcome(connection, campaign_id, now)
        redemption_limit = campaign["redemption_limit"]
        if (
            redemption_limit is not None
            and int(grant_totals["total"] or 0) + pending >= int(redemption_limit)
        ):
            raise PromotionError(
                409,
                "CAMPAIGN_REDEMPTION_LIMIT",
                "This campaign has reached its administrator-configured redemption limit",
                details={
                    "redemption_limit": int(redemption_limit),
                    "successful_redemptions": int(grant_totals["total"] or 0),
                },
            )
        face_value_limit_units = campaign["face_value_limit_units"]
        if face_value_limit_units is not None and (
            int(grant_totals["units"] or 0) + (pending + 1) * units
            > int(face_value_limit_units)
        ):
            raise PromotionError(
                409,
                "CAMPAIGN_FACE_VALUE_LIMIT",
                "This campaign has reached its administrator-configured promotional face-value limit",
                details={
                    "face_value_limit_units": int(face_value_limit_units),
                    "granted_face_value_units": int(grant_totals["units"] or 0),
                },
            )
        if defer:
            return {"pending_verification": True, "granted": False, "campaign_id": campaign_id}
        invitation_hash = str(invitation["code_hash"])
        grant_id = f"promo-{uuid.uuid4()}"
        expires_at = now + valid_days * 86_400
        connection.execute(
            """
            INSERT INTO promotional_credit_grants(
                id, user_id, invitation_hash, campaign_id, initial_units,
                expires_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (grant_id, user_id, invitation_hash, campaign_id, units, expires_at, now),
        )
        self._append(
            connection,
            grant_id=grant_id,
            user_id=user_id,
            entry_type="GRANT",
            amount_units=units,
            idempotency_key=f"promo:grant:{grant_id}",
            description=f"Promotional credit grant from campaign {campaign['name']}",
            reference_type="invitation",
            reference_id=invitation_hash,
            metadata={"campaign_id": campaign_id, "expires_at": int(expires_at)},
            created_by="promotion_redemption",
            now=now,
        )
        return {
            "granted": True,
            "grant_id": grant_id,
            "campaign_id": campaign_id,
            "credit_usd": float(units_to_usd(units)),
            "credit_exact_usd": units_to_display(units),
            "expires_at": self._iso(expires_at),
            "balance_usd": float(units_to_usd(units)),
        }

    def revoke_grant(
        self,
        connection: Any,
        grant_id: str,
        *,
        actor: str,
        reason: str,
        now: float,
    ) -> dict[str, Any]:
        """Revoke one grant while preserving its append-only ledger history."""
        normalized_reason = " ".join(str(reason or "").split())
        if len(normalized_reason) < 3 or len(normalized_reason) > 500:
            raise PromotionError(
                400,
                "INVALID_PROMOTION_INPUT",
                "Promotional grant revocation requires a reason between 3 and 500 characters",
            )
        grant = connection.execute(
            "SELECT * FROM promotional_credit_grants WHERE id = ?",
            (grant_id,),
        ).fetchone()
        if grant is None:
            raise PromotionError(404, "PROMOTION_GRANT_NOT_FOUND", "Promotional grant not found")
        if grant["revoked_at"] is not None:
            return {
                "grant_id": str(grant["id"]),
                "revoked": True,
                "already_revoked": True,
                "reversed_units": 0,
                "balance_units": 0,
                "revoked_at": self._iso(float(grant["revoked_at"])),
            }
        balance = int(
            connection.execute(
                "SELECT COALESCE(SUM(amount_units), 0) "
                "FROM promotional_credit_ledger WHERE grant_id = ?",
                (grant_id,),
            ).fetchone()[0]
            or 0
        )
        if balance < 0:
            raise PromotionError(
                409,
                "PROMOTIONAL_LEDGER_CONFLICT",
                "Promotional grant balance is negative and cannot be revoked automatically",
            )
        reversed_units = 0
        if balance > 0:
            self._append(
                connection,
                grant_id=grant_id,
                user_id=str(grant["user_id"]),
                entry_type="ADMIN_REVERSAL",
                amount_units=-balance,
                idempotency_key=f"promo:revoke:{grant_id}",
                description=f"Promotional grant revoked: {normalized_reason}",
                reference_type="promotional_grant",
                reference_id=grant_id,
                metadata={"reason": normalized_reason},
                created_by=actor[:200],
                now=now,
            )
            reversed_units = balance
        connection.execute(
            """
            UPDATE promotional_credit_grants
            SET revoked_at = ?, revoked_by = ?, revoke_reason = ?
            WHERE id = ? AND revoked_at IS NULL
            """,
            (now, actor[:200], normalized_reason[:500], grant_id),
        )
        return {
            "grant_id": grant_id,
            "revoked": True,
            "already_revoked": False,
            "reversed_units": reversed_units,
            "balance_units": 0,
            "revoked_at": self._iso(now),
        }

    def _append(
        self,
        connection: Any,
        *,
        grant_id: str,
        user_id: str,
        entry_type: str,
        amount_units: int,
        idempotency_key: str,
        description: str,
        reference_type: str | None = None,
        reference_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        created_by: str = "system",
        now: float | None = None,
    ) -> tuple[dict[str, Any], bool]:
        if entry_type not in PROMOTIONAL_ENTRY_TYPES or int(amount_units) == 0:
            raise PromotionError(500, "INVALID_PROMOTIONAL_ENTRY", "Promotional ledger entry is invalid")
        existing = connection.execute(
            "SELECT * FROM promotional_credit_ledger WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing is not None:
            if (
                str(existing["grant_id"]) != grant_id
                or str(existing["user_id"]) != user_id
                or str(existing["entry_type"]) != entry_type
                or int(existing["amount_units"]) != int(amount_units)
            ):
                raise PromotionError(409, "PROMOTIONAL_LEDGER_CONFLICT", "Promotional ledger idempotency key conflicts")
            return self._ledger_entry_public(existing), False
        current = connection.execute(
            "SELECT COALESCE(SUM(amount_units), 0) FROM promotional_credit_ledger WHERE grant_id = ?",
            (grant_id,),
        ).fetchone()[0]
        after = int(current or 0) + int(amount_units)
        if after < 0:
            raise PromotionError(409, "INSUFFICIENT_PROMOTIONAL_CREDIT", "Promotional credit balance is insufficient")
        entry_id = f"promo-ledger-{uuid.uuid4()}"
        timestamp = self._now() if now is None else float(now)
        connection.execute(
            """
            INSERT INTO promotional_credit_ledger(
                id, grant_id, user_id, entry_type, amount_units,
                balance_after_units, idempotency_key, reference_type,
                reference_id, description, metadata_json, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                grant_id,
                user_id,
                entry_type,
                int(amount_units),
                after,
                idempotency_key[:240],
                reference_type,
                reference_id,
                description[:500],
                json.dumps(metadata or {}, sort_keys=True, separators=(",", ":")),
                created_by[:200],
                timestamp,
            ),
        )
        row = connection.execute(
            "SELECT * FROM promotional_credit_ledger WHERE id = ?", (entry_id,)
        ).fetchone()
        return self._ledger_entry_public(row), True

    def active_grant_rows(self, connection: Any, user_id: str, *, now: float) -> list[Any]:
        rows = connection.execute(
            """
            SELECT g.id, g.user_id, g.campaign_id, g.initial_units, g.expires_at,
                   g.revoked_at, g.created_at,
                   COALESCE((
                       SELECT SUM(l.amount_units) FROM promotional_credit_ledger l
                       WHERE l.grant_id = g.id
                   ), 0) AS balance_units
            FROM promotional_credit_grants g
            WHERE g.user_id = ?
            ORDER BY g.expires_at ASC, g.id ASC
            """,
            (user_id,),
        ).fetchall()
        return [
            row
            for row in rows
            if int(row["balance_units"] or 0) > 0
            and row["revoked_at"] is None
            and float(row["expires_at"]) > now
        ]

    def grants_for_user(
        self, connection: Any, user_id: str, *, now: float, limit: int = 20
    ) -> list[dict[str, Any]]:
        rows = connection.execute(
            """
            SELECT g.*, c.name AS campaign_name,
                   COALESCE((
                       SELECT SUM(l.amount_units)
                       FROM promotional_credit_ledger l
                       WHERE l.grant_id = g.id
                   ), 0) AS balance_units
            FROM promotional_credit_grants g
            LEFT JOIN promotion_campaigns c ON c.id = g.campaign_id
            WHERE g.user_id = ?
            ORDER BY g.expires_at DESC, g.id DESC LIMIT ?
            """,
            (user_id, max(1, min(int(limit), 100))),
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            expired = row["revoked_at"] is None and float(row["expires_at"]) <= now
            status = (
                "REVOKED"
                if row["revoked_at"] is not None
                else ("EXPIRED" if expired else "ACTIVE")
            )
            balance = max(0, int(row["balance_units"] or 0)) if status == "ACTIVE" else 0
            result.append(
                {
                    "id": str(row["id"]),
                    "campaign_id": str(row["campaign_id"]),
                    "campaign_name": str(row["campaign_name"] or "Promotional credit"),
                    "initial_credit_usd": float(
                        units_to_usd(int(row["initial_units"] or 0))
                    ),
                    "remaining_credit_usd": float(units_to_usd(balance)),
                    "status": status,
                    "created_at": self._iso(float(row["created_at"])),
                    "expires_at": self._iso(float(row["expires_at"])),
                }
            )
        return result

    def active_balance_units(self, connection: Any, user_id: str, *, now: float | None = None) -> int:
        timestamp = self._now() if now is None else float(now)
        return sum(int(row["balance_units"] or 0) for row in self.active_grant_rows(connection, user_id, now=timestamp))

    def consume_usage(
        self,
        connection: Any,
        *,
        user_id: str,
        amount_units: int,
        snapshot_id: str,
        operation_key: str,
        now: float,
        charge_kind: str = "",
    ) -> int:
        remaining = max(0, int(amount_units))
        if remaining == 0:
            return 0
        consumed = 0
        for grant in self.active_grant_rows(connection, user_id, now=now):
            if remaining <= 0:
                break
            take = min(remaining, int(grant["balance_units"] or 0))
            if take <= 0:
                continue
            self._append(
                connection,
                grant_id=str(grant["id"]),
                user_id=user_id,
                entry_type="PROMO_USAGE",
                amount_units=-take,
                idempotency_key=f"{operation_key}:{grant['id']}",
                description="Promotional credit applied before paid service credit",
                reference_type="usage_snapshot",
                reference_id=snapshot_id,
                metadata={
                    "snapshot_id": snapshot_id,
                    "campaign_id": grant["campaign_id"],
                    "charge_kind": charge_kind,
                },
                created_by="usage_reconciler",
                now=now,
            )
            remaining -= take
            consumed += take
        return consumed

    def restore_usage(
        self,
        connection: Any,
        *,
        user_id: str,
        amount_units: int,
        snapshot_id: str,
        operation_key: str,
        now: float,
        charge_kind: str = "",
    ) -> int:
        remaining = max(0, int(amount_units))
        if remaining == 0:
            return 0
        rows = connection.execute(
            """
            SELECT grant_id, -SUM(amount_units) AS consumed_units,
                   MAX(created_at) AS latest_at
            FROM promotional_credit_ledger
            WHERE user_id = ? AND reference_type = 'usage_snapshot'
              AND reference_id = ? AND entry_type IN ('PROMO_USAGE', 'PROMO_USAGE_REVERSAL')
            GROUP BY grant_id
            HAVING -SUM(amount_units) > 0
            ORDER BY latest_at DESC, grant_id DESC
            """,
            (user_id, snapshot_id),
        ).fetchall()
        restored = 0
        for row in rows:
            if remaining <= 0:
                break
            take = min(remaining, int(row["consumed_units"] or 0))
            if take <= 0:
                continue
            grant_id = str(row["grant_id"])
            self._append(
                connection,
                grant_id=grant_id,
                user_id=user_id,
                entry_type="PROMO_USAGE_REVERSAL",
                amount_units=take,
                idempotency_key=f"{operation_key}:{grant_id}",
                description="Promotional credit restored by a usage correction",
                reference_type="usage_snapshot",
                reference_id=snapshot_id,
                metadata={
                    "snapshot_id": snapshot_id,
                    "charge_kind": charge_kind,
                },
                created_by="usage_reconciler",
                now=now,
            )
            remaining -= take
            restored += take
        return restored

    def expire_due(self, *, now: float | None = None) -> dict[str, int]:
        timestamp = self._now() if now is None else float(now)
        connection = self.database.connect()
        expired = 0
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT g.id, g.user_id,
                           COALESCE((
                               SELECT SUM(l.amount_units) FROM promotional_credit_ledger l
                               WHERE l.grant_id = g.id
                           ), 0) AS balance_units
                    FROM promotional_credit_grants g
                    WHERE g.expires_at <= ? AND g.revoked_at IS NULL
                      AND NOT EXISTS (
                          SELECT 1 FROM promotional_credit_ledger l
                          WHERE l.grant_id = g.id AND l.entry_type = 'PROMO_EXPIRY'
                      )
                    ORDER BY g.expires_at ASC LIMIT 500
                    """,
                    (timestamp,),
                ).fetchall()
                for row in rows:
                    balance = int(row["balance_units"] or 0)
                    if balance <= 0:
                        continue
                    self._append(
                        connection,
                        grant_id=str(row["id"]),
                        user_id=str(row["user_id"]),
                        entry_type="PROMO_EXPIRY",
                        amount_units=-balance,
                        idempotency_key=f"promo:expiry:{row['id']}",
                        description="Promotional credit expired",
                        reference_type="promotional_grant",
                        reference_id=str(row["id"]),
                        created_by="promotion_reconciler",
                        now=timestamp,
                    )
                    expired += 1
        finally:
            connection.close()
        return {"expired_grants": expired}

    def ledger_for_user(self, connection: Any, user_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        rows = connection.execute(
            """
            SELECT * FROM promotional_credit_ledger
            WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?
            """,
            (user_id, max(1, min(int(limit), 500))),
        ).fetchall()
        return [self._ledger_entry_public(row) for row in rows]

    def usage_summary(
        self,
        connection: Any,
        user_id: str,
        *,
        since: float,
    ) -> dict[str, Any]:
        rows = connection.execute(
            """
            SELECT created_at, entry_type, amount_units, metadata_json
            FROM promotional_credit_ledger
            WHERE user_id = ? AND created_at >= ?
              AND entry_type IN ('PROMO_USAGE', 'PROMO_USAGE_REVERSAL')
            ORDER BY created_at ASC
            """,
            (user_id, since),
        ).fetchall()
        gpu_units = 0
        storage_units = 0
        daily: dict[str, dict[str, Any]] = {}
        for row in rows:
            signed = int(row["amount_units"])
            consumption = -signed if row["entry_type"] == "PROMO_USAGE" else signed
            try:
                metadata = json.loads(row["metadata_json"] or "{}")
            except (TypeError, ValueError):
                metadata = {}
            is_storage = "STORAGE" in str(metadata.get("charge_kind") or "")
            if is_storage:
                storage_units += consumption
            else:
                gpu_units += consumption
            day = __import__("datetime").datetime.fromtimestamp(
                float(row["created_at"]),
                tz=__import__("datetime").timezone.utc,
            ).strftime("%Y-%m-%d")
            bucket = daily.setdefault(day, {"gpu_units": 0, "storage_units": 0})
            if is_storage:
                bucket["storage_units"] += consumption
            else:
                bucket["gpu_units"] += consumption
        return {
            "gpu_units": max(0, gpu_units),
            "storage_units": max(0, storage_units),
            "daily": daily,
        }

    def configured_campaigns(self, connection: Any, *, now: float | None = None) -> list[dict[str, Any]]:
        timestamp = self._now() if now is None else float(now)
        rows = connection.execute(
            "SELECT * FROM promotion_campaigns ORDER BY created_at DESC"
        ).fetchall()
        return [self._campaign_public(row, now=timestamp, connection=connection) for row in rows]

    def access_controls(
        self, connection: Any, *, now: float | None = None
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM promotion_access_controls WHERE id = 1"
        ).fetchone()
        if row is None:
            return {
                "redemptions_enabled": False,
                "beta_provisioning_enabled": False,
                "reason": "Promotion controls are unavailable",
                "updated_at": None,
                "version": 0,
            }
        return {
            "redemptions_enabled": bool(row["redemptions_enabled"]),
            "beta_provisioning_enabled": bool(row["beta_provisioning_enabled"]),
            "reason": str(row["reason"] or ""),
            "updated_at": self._iso(row["updated_at"]),
            "updated_by": row["updated_by"],
            "version": int(row["version"] or 0),
        }

    def update_access_controls(
        self,
        connection: Any,
        actor_id: str,
        payload: dict[str, Any],
        *,
        now: float,
    ) -> dict[str, Any]:
        current = connection.execute(
            "SELECT * FROM promotion_access_controls WHERE id = 1"
        ).fetchone()
        if current is None:
            raise PromotionError(
                503,
                "PROMOTION_CONTROLS_UNAVAILABLE",
                "Promotion controls are unavailable",
            )
        requested: dict[str, bool] = {}
        for key in ("redemptions_enabled", "beta_provisioning_enabled"):
            if key in payload:
                value = payload[key]
                if not isinstance(value, bool):
                    raise PromotionError(
                        400,
                        "INVALID_PROMOTION_INPUT",
                        f"{key} must be a boolean",
                    )
                requested[key] = value
        if not requested:
            raise PromotionError(
                400,
                "INVALID_PROMOTION_INPUT",
                "Specify at least one promotion control",
            )
        next_redemptions = requested.get(
            "redemptions_enabled", bool(current["redemptions_enabled"])
        )
        next_provisioning = requested.get(
            "beta_provisioning_enabled",
            bool(current["beta_provisioning_enabled"]),
        )
        disabling = (
            (not next_redemptions and bool(current["redemptions_enabled"]))
            or (
                not next_provisioning
                and bool(current["beta_provisioning_enabled"])
            )
        )
        reason = " ".join(str(payload.get("reason") or "").split())
        if disabling and len(reason) < 3:
            raise PromotionError(
                400,
                "EMERGENCY_REASON_REQUIRED",
                "Record a short reason before suspending beta access",
            )
        if len(reason) > 500 or any(ord(ch) < 32 for ch in reason):
            raise PromotionError(
                400,
                "INVALID_PROMOTION_INPUT",
                "Control reason must be at most 500 characters",
            )
        connection.execute(
            """
            UPDATE promotion_access_controls
            SET redemptions_enabled = ?, beta_provisioning_enabled = ?,
                reason = ?, updated_by = ?, updated_at = ?,
                version = version + 1
            WHERE id = 1
            """,
            (
                1 if next_redemptions else 0,
                1 if next_provisioning else 0,
                reason,
                actor_id,
                now,
            ),
        )
        return self.access_controls(connection, now=now)

    def record_beta_activation(
        self,
        connection: Any,
        campaign_id: str,
        actor_id: str,
        *,
        acknowledgements: dict[str, Any],
        now: float,
    ) -> dict[str, Any]:
        acknowledgement_id = f"beta-ack-{uuid.uuid4()}"
        safe_acknowledgements = {
            **acknowledgements,
            "scope": "RESTRICTED_BETA",
            "independent_security_audit_status": "SCHEDULED_NOT_COMPLETED",
            "unrestricted_public_launch_ready": False,
            "shared_kernel_limitation_acknowledged": True,
            "rootful_docker_nvidia_driver_cdi_limitation_acknowledged": True,
            "gpu_sanitization_limitation_acknowledged": True,
            "sanitization_sensitive_workloads_prohibited": True,
            "credential_hygiene_owner_attested": True,
        }
        connection.execute(
            """
            INSERT INTO beta_activation_acknowledgements(
                id, campaign_id, actor_user_id, scope, limitations_version,
                independent_security_audit_status,
                unrestricted_public_launch_ready,
                acknowledgements_json, acknowledged_at
            ) VALUES (?, ?, ?, 'RESTRICTED_BETA', 'founding-beta-2026-12-25',
                      'SCHEDULED_NOT_COMPLETED', 0, ?, ?)
            """,
            (
                acknowledgement_id,
                campaign_id,
                actor_id,
                json.dumps(safe_acknowledgements, sort_keys=True),
                now,
            ),
        )
        return self._activation_public(
            connection.execute(
                "SELECT * FROM beta_activation_acknowledgements WHERE id = ?",
                (acknowledgement_id,),
            ).fetchone()
        )

    def _activation_public(self, row: Any) -> dict[str, Any]:
        try:
            acknowledgements = json.loads(row["acknowledgements_json"] or "{}")
        except (TypeError, ValueError):
            acknowledgements = {}
        return {
            "id": str(row["id"]),
            "campaign_id": str(row["campaign_id"]),
            "actor_user_id": str(row["actor_user_id"]),
            "scope": str(row["scope"]),
            "limitations_version": str(row["limitations_version"]),
            "independent_security_audit_status": str(
                row["independent_security_audit_status"]
            ),
            "unrestricted_public_launch_ready": False,
            "acknowledgements": acknowledgements,
            "acknowledged_at": self._iso(float(row["acknowledged_at"])),
        }

    def _paid_invitation_metrics(
        self, connection: Any, campaign_id: str | None = None
    ) -> dict[str, Any]:
        if campaign_id is None:
            query = """
                SELECT
                  COUNT(DISTINCT CASE WHEN l.entry_type = 'CREDIT_PURCHASE'
                                      THEN l.user_id END) AS paying_customers,
                  COALESCE(SUM(CASE
                    WHEN l.entry_type = 'CREDIT_PURCHASE' THEN l.amount_units
                    WHEN l.entry_type IN ('REFUND', 'CHARGEBACK') THEN l.amount_units
                    ELSE 0 END), 0) AS revenue_units
                FROM real_credit_ledger l
                WHERE l.user_id IN (
                    SELECT DISTINCT used_by FROM invitations
                    WHERE used_by IS NOT NULL
                )
            """
            params: tuple[Any, ...] = ()
        else:
            query = """
                SELECT
                  COUNT(DISTINCT CASE WHEN l.entry_type = 'CREDIT_PURCHASE'
                                      THEN l.user_id END) AS paying_customers,
                  COALESCE(SUM(CASE
                    WHEN l.entry_type = 'CREDIT_PURCHASE' THEN l.amount_units
                    WHEN l.entry_type IN ('REFUND', 'CHARGEBACK') THEN l.amount_units
                    ELSE 0 END), 0) AS revenue_units
                FROM real_credit_ledger l
                WHERE l.user_id IN (
                    SELECT DISTINCT used_by FROM invitations
                    WHERE campaign_id = ? AND used_by IS NOT NULL
                )
            """
            params = (campaign_id,)
        row = connection.execute(query, params).fetchone()
        return {
            "paying_customers_acquired": int(row["paying_customers"] or 0),
            "real_revenue_units": int(row["revenue_units"] or 0),
        }

    def campaign_overview(self, connection: Any, *, now: float | None = None) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        campaigns = self.configured_campaigns(connection, now=timestamp)
        paid_totals = self._paid_invitation_metrics(connection)
        invitations_total = sum(item["invitations_total"] for item in campaigns)
        invitations_redeemed = sum(item["invitations_redeemed"] for item in campaigns)
        totals = {
            "campaigns": len(campaigns),
            "enabled_campaigns": sum(1 for item in campaigns if item["enabled"]),
            "invitations": invitations_total,
            "invitations_available": sum(item["invitations_unused"] for item in campaigns),
            "invitations_expired": sum(item["invitations_expired"] for item in campaigns),
            "invitations_revoked": sum(item["invitations_revoked"] for item in campaigns),
            "redeemed": invitations_redeemed,
            "redemption_rate": round(
                invitations_redeemed / invitations_total, 6
            ) if invitations_total else 0.0,
            "approved_redemptions": sum(item["approved_redemptions"] for item in campaigns),
            "grants": sum(item["grants"] for item in campaigns),
            "face_value_issued_usd": round(
                sum(item["face_value_issued_usd"] for item in campaigns), 8
            ),
            "outstanding_promotional_exposure_usd": round(
                sum(item["outstanding_promotional_exposure_usd"] for item in campaigns),
                8,
            ),
            "initial_credit_usd": round(sum(item["initial_credit_usd"] for item in campaigns), 8),
            "remaining_credit_usd": round(sum(item["remaining_credit_usd"] for item in campaigns), 8),
            "consumed_credit_usd": round(sum(item["consumed_credit_usd"] for item in campaigns), 8),
            "expired_credit_usd": round(sum(item["expired_credit_usd"] for item in campaigns), 8),
            "paying_customers_acquired": paid_totals["paying_customers_acquired"],
            "real_revenue_usd": float(
                units_to_usd(paid_totals["real_revenue_units"])
            ),
        }
        return {
            "generated_at": self._iso(timestamp),
            "campaigns": campaigns,
            "totals": totals,
            "controls": self.access_controls(connection, now=timestamp),
            "readiness": {
                "restricted_beta": (
                    "ACTIVE"
                    if any(item["enabled"] for item in campaigns)
                    else "OWNER_ACTIVATION_REQUIRED"
                ),
                "independent_security_audit": {
                    "status": "SCHEDULED_NOT_COMPLETED",
                    "required_before": "UNRESTRICTED_PUBLIC_LAUNCH",
                },
                "unrestricted_public_launch_ready": False,
                "sanitization_sensitive_workloads_allowed": False,
            },
            "policy": {
                "initial_campaign_default": "disabled",
                "fixed_credit_usd": 10.0,
                "default_invitation_expiry_days": DEFAULT_INVITATION_EXPIRES_DAYS,
                "default_credit_expiry_days": DEFAULT_CREDIT_EXPIRES_DAYS,
                "campaign_limits_optional": True,
                "fixed_campaign_limits": False,
                "max_codes_per_generation_request": MAX_BATCH_COUNT,
                "default_invitation_message_template": DEFAULT_INVITATION_MESSAGE_TEMPLATE,
                "one_initial_grant_per_account": True,
                "withdrawable": False,
                "transferable": False,
                "cash_refundable": False,
                "paid_credit_conversion": False,
                "use_expiring_credit_first": True,
            },
        }

    def _campaign_public(
        self,
        row: Any,
        *,
        now: float,
        connection: Any | None = None,
    ) -> dict[str, Any]:
        base = {
            "id": str(row["id"]),
            "name": str(row["name"]),
            "notes": str(row["notes"]),
            "enabled": bool(row["enabled"]),
            "status": (
                "ARCHIVED"
                if row["archived_at"] is not None
                else ("ACTIVE" if row["enabled"] else "DISABLED")
            ),
            "credit_amount_usd": float(units_to_usd(int(row["credit_units"]))),
            "credit_amount_exact_usd": units_to_display(int(row["credit_units"])),
            "invitation_expires_days": int(row["invitation_expires_days"]),
            "credit_expires_days": int(row["credit_expires_days"]),
            "invitation_message_template": str(
                row["invitation_message_template"]
                or DEFAULT_INVITATION_MESSAGE_TEMPLATE
            ),
            "invitation_limit": (
                int(row["invitation_limit"])
                if row["invitation_limit"] is not None
                else None
            ),
            "redemption_limit": (
                int(row["redemption_limit"])
                if row["redemption_limit"] is not None
                else None
            ),
            "face_value_limit_usd": (
                float(units_to_usd(int(row["face_value_limit_units"])))
                if row["face_value_limit_units"] is not None
                else None
            ),
            "face_value_limit_exact_usd": (
                units_to_display(int(row["face_value_limit_units"]))
                if row["face_value_limit_units"] is not None
                else None
            ),
            "created_at": self._iso(float(row["created_at"])),
            "updated_at": self._iso(float(row["updated_at"])),
            "enabled_at": self._iso(row["enabled_at"]),
            "archived_at": self._iso(row["archived_at"]),
        }
        if connection is None:
            return base
        invitation_counts = connection.execute(
            """
            SELECT
              COUNT(*) AS total,
              COALESCE(SUM(CASE WHEN used_at IS NOT NULL THEN 1 ELSE 0 END), 0) AS redeemed,
              COALESCE(SUM(CASE WHEN used_at IS NULL AND revoked_at IS NOT NULL THEN 1 ELSE 0 END), 0) AS revoked,
              COALESCE(SUM(CASE WHEN used_at IS NULL AND revoked_at IS NULL AND expires_at <= ? THEN 1 ELSE 0 END), 0) AS expired,
              COALESCE(SUM(CASE WHEN used_at IS NULL AND revoked_at IS NULL AND expires_at > ? THEN 1 ELSE 0 END), 0) AS unused,
              COALESCE(SUM(promo_credit_units), 0) AS face_value_units,
              COALESCE(SUM(CASE WHEN used_at IS NULL AND revoked_at IS NULL AND expires_at > ? THEN promo_credit_units ELSE 0 END), 0) AS available_face_value_units
            FROM invitations WHERE campaign_id = ?
            """,
            (now, now, now, row["id"]),
        ).fetchone()
        grant_counts = connection.execute(
            """
            SELECT COUNT(*) AS grants,
                   COALESCE(SUM(initial_units), 0) AS initial_units,
                   COALESCE(SUM(CASE WHEN g.revoked_at IS NOT NULL OR g.expires_at <= ? THEN 0 ELSE (
                       SELECT COALESCE(SUM(l.amount_units), 0)
                       FROM promotional_credit_ledger l WHERE l.grant_id = g.id
                   ) END), 0) AS remaining_units,
                   COALESCE(SUM(CASE WHEN g.revoked_at IS NULL THEN (
                       SELECT COALESCE(-SUM(l.amount_units), 0)
                       FROM promotional_credit_ledger l
                       WHERE l.grant_id = g.id
                         AND l.entry_type IN ('PROMO_USAGE', 'PROMO_USAGE_REVERSAL')
                   ) ELSE 0 END), 0) AS consumed_units,
                   COALESCE(SUM(CASE WHEN (
                       SELECT COALESCE(-SUM(l.amount_units), 0)
                       FROM promotional_credit_ledger l
                       WHERE l.grant_id = g.id AND l.entry_type = 'PROMO_EXPIRY'
                   ) > 0 THEN initial_units ELSE 0 END), 0) AS expired_units
            FROM promotional_credit_grants g WHERE campaign_id = ?
            """,
            (now, row["id"]),
        ).fetchone()
        approved = connection.execute(
            """
            SELECT COUNT(*) FROM invitations i
            JOIN users u ON u.id = i.used_by
            WHERE i.campaign_id = ? AND u.status = 'APPROVED'
            """,
            (row["id"],),
        ).fetchone()[0]
        paid_metrics = self._paid_invitation_metrics(connection, str(row["id"]))
        activation_row = connection.execute(
            """
            SELECT * FROM beta_activation_acknowledgements
            WHERE campaign_id = ?
            ORDER BY acknowledged_at DESC, id DESC LIMIT 1
            """,
            (row["id"],),
        ).fetchone()
        invitation_limit = base["invitation_limit"]
        redemption_limit = base["redemption_limit"]
        face_value_limit_units = (
            int(row["face_value_limit_units"])
            if row["face_value_limit_units"] is not None
            else None
        )
        invitation_total = int(invitation_counts["total"] or 0)
        redeemed_total = int(invitation_counts["redeemed"] or 0)
        remaining_credit_units = int(grant_counts["remaining_units"] or 0)
        pending = self._pending(connection, row["id"])
        outstanding_exposure_units = (
            int(invitation_counts["available_face_value_units"] or 0)
            + pending * FOUNDING_BETA_CREDIT_UNITS
            + remaining_credit_units
        )
        base.update(
            {
                "invitations_total": invitation_total,
                "invitations_remaining": (
                    max(0, invitation_limit - invitation_total)
                    if invitation_limit is not None
                    else None
                ),
                "invitations_unused": int(invitation_counts["unused"] or 0),
                "invitations_expired": int(invitation_counts["expired"] or 0),
                "invitations_revoked": int(invitation_counts["revoked"] or 0),
                "invitations_redeemed": redeemed_total,
                "approved_redemptions": int(approved or 0),
                "redemption_rate": round(
                    redeemed_total / invitation_total, 6
                ) if invitation_total else 0.0,
                "conversion_rate": round(
                    int(approved or 0) / invitation_total,
                    6,
                ) if invitation_total else 0.0,
                "pending_activations": pending,
                "grants": int(grant_counts["grants"] or 0),
                "redemptions_remaining": (
                    max(0, redemption_limit - pending - int(grant_counts["grants"] or 0))
                    if redemption_limit is not None
                    else None
                ),
                "face_value_issued_usd": float(
                    units_to_usd(int(invitation_counts["face_value_units"] or 0))
                ),
                "outstanding_promotional_exposure_usd": float(
                    units_to_usd(outstanding_exposure_units)
                ),
                "face_value_remaining_usd": (
                    float(
                        units_to_usd(
                            max(
                                0,
                                face_value_limit_units
                                - int(grant_counts["initial_units"] or 0)
                                - pending * FOUNDING_BETA_CREDIT_UNITS,
                            )
                        )
                    )
                    if face_value_limit_units is not None
                    else None
                ),
                "initial_credit_usd": float(units_to_usd(int(grant_counts["initial_units"] or 0))),
                "remaining_credit_usd": float(units_to_usd(remaining_credit_units)),
                "consumed_credit_usd": float(units_to_usd(int(grant_counts["consumed_units"] or 0))),
                "expired_credit_usd": float(units_to_usd(int(grant_counts["expired_units"] or 0))),
                "paying_customers_acquired": paid_metrics["paying_customers_acquired"],
                "real_revenue_usd": float(
                    units_to_usd(paid_metrics["real_revenue_units"])
                ),
                "last_activation_acknowledgement": (
                    self._activation_public(activation_row)
                    if activation_row is not None
                    else None
                ),
            }
        )
        return base

    def invitations_for_campaign(
        self,
        connection: Any,
        campaign_id: str,
        *,
        status: str = "",
        search: str = "",
        limit: int = 200,
        offset: int = 0,
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        return self.invitation_history(
            connection,
            campaign_id,
            status=status,
            search=search,
            limit=limit,
            offset=offset,
            now=now,
        )["invitations"]

    def invitation_history(
        self,
        connection: Any,
        campaign_id: str,
        *,
        status: str = "",
        search: str = "",
        limit: int = 200,
        offset: int = 0,
        now: float | None = None,
    ) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        normalized_status = str(status or "").strip().upper()
        if normalized_status not in {"", "UNUSED", "REDEEMED", "EXPIRED", "REVOKED"}:
            raise PromotionError(
                400, "INVALID_PROMOTION_INPUT", "Invitation status filter is invalid"
            )
        needle = " ".join(str(search or "").split())[:120]
        clauses = ["i.campaign_id = ?"]
        params: list[Any] = [campaign_id]
        status_clauses = {
            "UNUSED": "i.used_at IS NULL AND i.revoked_at IS NULL AND i.expires_at > ?",
            "REDEEMED": "i.used_at IS NOT NULL",
            "EXPIRED": "i.used_at IS NULL AND i.revoked_at IS NULL AND i.expires_at <= ?",
            "REVOKED": "i.used_at IS NULL AND i.revoked_at IS NOT NULL",
        }
        if normalized_status:
            clauses.append(status_clauses[normalized_status])
            if normalized_status in {"UNUSED", "EXPIRED"}:
                params.append(timestamp)
        if needle:
            escaped = (
                needle.casefold()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            clauses.append(
                "("
                "LOWER(COALESCE(i.email, '')) LIKE ? ESCAPE '\\' OR "
                "LOWER(COALESCE(i.note, '')) LIKE ? ESCAPE '\\' OR "
                "LOWER(COALESCE(u.email, '')) LIKE ? ESCAPE '\\' OR "
                "LOWER(COALESCE(i.batch_id, '')) LIKE ? ESCAPE '\\'"
                ")"
            )
            params.extend([pattern, pattern, pattern, pattern])
        where = " AND ".join(clauses)
        total_for_campaign = int(
            connection.execute(
                "SELECT count(*) FROM invitations WHERE campaign_id = ?",
                (campaign_id,),
            ).fetchone()[0]
        )
        total_matching = int(
            connection.execute(
                f"""
                SELECT count(*)
                FROM invitations i
                LEFT JOIN users u ON u.id = i.used_by
                WHERE {where}
                """,
                tuple(params),
            ).fetchone()[0]
        )
        page_limit = max(1, min(int(limit), 500))
        page_offset = max(0, int(offset))
        rows = connection.execute(
            f"""
            SELECT i.*, u.email AS used_by_email,
                   g.id AS grant_id,
                   g.initial_units AS grant_initial_units,
                   g.expires_at AS grant_expires_at,
                   COALESCE((
                       SELECT SUM(l.amount_units)
                       FROM promotional_credit_ledger l
                       WHERE l.grant_id = g.id
                   ), 0) AS grant_balance_units
            FROM invitations i
            LEFT JOIN users u ON u.id = i.used_by
            LEFT JOIN promotional_credit_grants g
              ON g.id = (
                SELECT candidate.id
                FROM promotional_credit_grants candidate
                WHERE candidate.invitation_hash = i.code_hash
                ORDER BY
                  CASE WHEN candidate.revoked_at IS NULL THEN 0 ELSE 1 END,
                  candidate.created_at DESC,
                  candidate.id DESC
                LIMIT 1
              )
            WHERE {where}
            ORDER BY i.created_at DESC, i.code_hash DESC
            LIMIT ? OFFSET ?
            """,
            (*params, page_limit, page_offset),
        ).fetchall()
        return {
            "invitations": [
                self._invitation_public(row, now=timestamp) for row in rows
            ],
            "total_for_campaign": total_for_campaign,
            "total_matching": total_matching,
            "limit": page_limit,
            "offset": page_offset,
            "has_more": page_offset + len(rows) < total_matching,
            "filters": {
                "status": normalized_status or "ALL",
                "search": needle,
            },
        }

    def _invitation_public(self, row: Any, *, now: float) -> dict[str, Any]:
        used = row["used_at"] is not None
        revoked = row["revoked_at"] is not None
        expired = float(row["expires_at"]) <= now
        status = "REDEEMED" if used else ("REVOKED" if revoked else ("EXPIRED" if expired else "UNUSED"))
        result = {
            "id": str(row["code_hash"]),
            "campaign_id": row["campaign_id"],
            "batch_id": row["batch_id"],
            "email": row["email"],
            "status": status,
            "promo_credit_usd": float(units_to_usd(int(row["promo_credit_units"] or 0))),
            "promo_valid_days": int(row["promo_valid_days"] or 0),
            "note": str(row["note"] or ""),
            "recipient_label": str(row["note"] or ""),
            "created_at": self._iso(float(row["created_at"])),
            "expires_at": self._iso(float(row["expires_at"])),
            "used_by": row["used_by"],
            "used_at": self._iso(row["used_at"]),
            "revoked_at": self._iso(row["revoked_at"]),
        }
        keys = row.keys()
        if "used_by_email" in keys:
            result["used_by_email"] = row["used_by_email"]
        if "grant_id" in keys and row["grant_id"] is not None:
            result["redemption"] = {
                "grant_id": str(row["grant_id"]),
                "initial_credit_usd": float(
                    units_to_usd(int(row["grant_initial_units"] or 0))
                ),
                "remaining_credit_usd": float(
                    units_to_usd(max(0, int(row["grant_balance_units"] or 0)))
                ),
                "expires_at": self._iso(row["grant_expires_at"]),
            }
        return result

    def _ledger_entry_public(self, row: Any) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "grant_id": str(row["grant_id"]),
            "entry_type": str(row["entry_type"]),
            "amount_usd": float(units_to_usd(int(row["amount_units"]))),
            "amount_exact_usd": units_to_display(int(row["amount_units"])),
            "balance_after_usd": float(units_to_usd(int(row["balance_after_units"]))),
            "balance_after_exact_usd": units_to_display(int(row["balance_after_units"])),
            "reference_type": row["reference_type"],
            "reference_id": row["reference_id"],
            "description": str(row["description"]),
            "created_at": self._iso(float(row["created_at"])),
        }

    def export_campaign_csv(self, connection: Any, campaign_id: str, *, now: float | None = None) -> tuple[str, bytes]:
        timestamp = self._now() if now is None else float(now)
        row = connection.execute(
            "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
        ).fetchone()
        if row is None:
            raise PromotionError(404, "CAMPAIGN_NOT_FOUND", "Promotion campaign not found")
        campaign = self._campaign_public(row, now=timestamp, connection=connection)
        output = io.StringIO()
        writer = csv.writer(output)
        headers = [
            "campaign_id", "campaign_name", "enabled", "credit_amount_usd",
            "invitations_total", "invitations_unused", "invitations_expired",
            "invitations_revoked", "invitations_redeemed", "redemption_rate",
            "approved_redemptions", "conversion_rate", "face_value_issued_usd",
            "outstanding_promotional_exposure_usd", "grants",
            "initial_credit_usd", "remaining_credit_usd",
            "consumed_credit_usd", "expired_credit_usd",
            "paying_customers_acquired", "real_revenue_usd",
        ]
        writer.writerow(headers)
        writer.writerow([campaign.get(header, "") for header in headers])
        safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", campaign_id)
        return f"coresome-campaign-{safe_id}.csv", output.getvalue().encode("utf-8")
