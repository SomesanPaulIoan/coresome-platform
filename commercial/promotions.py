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
        units = _credit_units(payload.get("credit_amount_usd", "10.00"))
        invitation_days = _integer(
            payload.get("invitation_expires_days", 14),
            "Invitation expiry",
            minimum=1,
            maximum=365,
        )
        credit_days = _integer(
            payload.get("credit_expires_days", 60),
            "Promotional credit expiry",
            minimum=1,
            maximum=730,
        )
        max_invitations = _integer(
            payload.get("max_invitations", 200),
            "Maximum invitations",
            minimum=1,
            maximum=200,
        )
        max_redemptions = _integer(
            payload.get("max_redemptions", max_invitations),
            "Maximum redemptions",
            minimum=1,
            maximum=200,
        )
        if max_redemptions > max_invitations:
            raise PromotionError(
                400,
                "INVALID_PROMOTION_BUDGET",
                "Maximum redemptions cannot exceed maximum invitations",
            )
        face_value_raw = payload.get("max_face_value_usd")
        max_face_value_units = (
            units * max_redemptions
            if face_value_raw in {None, ""}
            else _campaign_face_value_units(face_value_raw)
        )
        if max_face_value_units > units * max_redemptions:
            raise PromotionError(
                400,
                "INVALID_PROMOTION_BUDGET",
                "Maximum face value cannot exceed credit per redemption multiplied by maximum redemptions",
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
                max_invitations, max_redemptions, max_face_value_units,
                created_by, created_at, updated_at, enabled_at, archived_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                campaign_id,
                name,
                notes,
                1 if enabled_raw else 0,
                units,
                invitation_days,
                credit_days,
                max_invitations,
                max_redemptions,
                max_face_value_units,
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

    def update_campaign(
        self,
        connection: Any,
        campaign_id: str,
        payload: dict[str, Any],
        *,
        now: float,
    ) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
        ).fetchone()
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
        connection.execute(
            """
            UPDATE promotion_campaigns
            SET name = ?, notes = ?, enabled = ?, enabled_at = ?, archived_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                name,
                notes,
                1 if enabled and not archived else 0,
                row["enabled_at"] or (now if enabled and not archived else None),
                now if archived else None,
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
    ) -> dict[str, Any]:
        campaign_id = str(payload.get("campaign_id") or "").strip()
        campaign = connection.execute(
            "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
        ).fetchone()
        if campaign is None:
            raise PromotionError(404, "CAMPAIGN_NOT_FOUND", "Promotion campaign not found")
        if not campaign["enabled"] or campaign["archived_at"] is not None:
            raise PromotionError(409, "CAMPAIGN_NOT_ACTIVE", "Enable the campaign before generating invitation links")
        label = _text(payload.get("label") or "Invitation batch", "Batch label", minimum=2, maximum=120)
        raw_emails = payload.get("emails")
        emails: list[str | None]
        if raw_emails is not None:
            if not isinstance(raw_emails, list) or not raw_emails:
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "emails must be a non-empty list")
            if len(raw_emails) > 200:
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "A batch may contain at most 200 invitations")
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
                _integer(payload.get("count"), "Invitation count", minimum=1, maximum=200)
                if payload.get("count") is not None
                else count
            )
            if supplied_count != count:
                raise PromotionError(400, "INVALID_PROMOTION_INPUT", "count must match the supplied email list")
        else:
            count = _integer(payload.get("count", 1), "Invitation count", minimum=1, maximum=200)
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
        remaining = max(0, int(campaign["max_invitations"]) - issued_count)
        if count > remaining:
            raise PromotionError(
                409,
                "CAMPAIGN_INVITATION_LIMIT",
                (
                    "This campaign can issue no more than "
                    f"{int(campaign['max_invitations'])} unique invitations; "
                    f"{remaining} remain"
                ),
                details={
                    "maximum_invitations": int(campaign["max_invitations"]),
                    "issued_invitations": issued_count,
                    "remaining_invitations": remaining,
                },
            )
        batch_id = f"batch-{uuid.uuid4()}"
        expires_at = now + int(campaign["invitation_expires_days"]) * 86_400
        connection.execute(
            """
            INSERT INTO invitation_batches(
                id, campaign_id, label, requested_count, created_count,
                created_by, created_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                campaign_id,
                label,
                count,
                count,
                actor_id,
                now,
                json.dumps({"credit_units": int(campaign["credit_units"])}, sort_keys=True),
            ),
        )
        issued: list[dict[str, Any]] = []
        for email in emails:
            code = "cor_" + new_token(24)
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
                    "expires_at": self._iso(expires_at),
                }
            )
        return {
            "batch_id": batch_id,
            "campaign_id": campaign_id,
            "label": label,
            "count": count,
            "created_at": self._iso(now),
            "invitations": issued,
            "notice": "Invitation codes are shown once. Share each link through your approved private channel.",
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
            "SELECT * FROM invitations WHERE code_hash = ?", (invitation_id,)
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

    def redeem_invitation(
        self,
        connection: Any,
        invitation: Any,
        *,
        user_id: str,
        now: float,
    ) -> dict[str, Any] | None:
        campaign_id = invitation["campaign_id"] if "campaign_id" in invitation.keys() else None
        if not campaign_id:
            return None
        campaign = connection.execute(
            "SELECT * FROM promotion_campaigns WHERE id = ?", (campaign_id,)
        ).fetchone()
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
        units = int(invitation["promo_credit_units"] or 0)
        valid_days = int(invitation["promo_valid_days"] or 0)
        if units <= 0 or valid_days <= 0:
            return None
        existing = connection.execute(
            "SELECT id FROM promotional_credit_grants WHERE user_id = ?", (user_id,)
        ).fetchone()
        if existing is not None:
            return {
                "granted": False,
                "reason": "initial_promotional_grant_already_used",
                "balance_usd": 0.0,
            }
        if units > int(campaign["credit_units"]):
            raise PromotionError(
                409,
                "CAMPAIGN_GRANT_LIMIT",
                "This invitation exceeds the campaign's per-redemption grant limit",
            )
        grant_totals = connection.execute(
            """
            SELECT count(*) AS total,
                   COALESCE(SUM(initial_units), 0) AS units
            FROM promotional_credit_grants
            WHERE campaign_id = ?
            """,
            (campaign_id,),
        ).fetchone()
        if int(grant_totals["total"] or 0) >= int(campaign["max_redemptions"]):
            raise PromotionError(
                409,
                "CAMPAIGN_REDEMPTION_LIMIT",
                "This campaign has reached its maximum successful redemptions",
                details={
                    "maximum_redemptions": int(campaign["max_redemptions"]),
                    "successful_redemptions": int(grant_totals["total"] or 0),
                },
            )
        if (
            int(grant_totals["units"] or 0) + units
            > int(campaign["max_face_value_units"])
        ):
            raise PromotionError(
                409,
                "CAMPAIGN_FACE_VALUE_LIMIT",
                "This campaign has reached its maximum promotional face value",
                details={
                    "maximum_face_value_units": int(campaign["max_face_value_units"]),
                    "granted_face_value_units": int(grant_totals["units"] or 0),
                },
            )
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
            idempotency_key=f"promo:grant:{invitation_hash}",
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

    def campaign_overview(self, connection: Any, *, now: float | None = None) -> dict[str, Any]:
        timestamp = self._now() if now is None else float(now)
        campaigns = self.configured_campaigns(connection, now=timestamp)
        totals = {
            "campaigns": len(campaigns),
            "enabled_campaigns": sum(1 for item in campaigns if item["enabled"]),
            "invitations": sum(item["invitations_total"] for item in campaigns),
            "maximum_invitations": sum(item["max_invitations"] for item in campaigns),
            "redeemed": sum(item["invitations_redeemed"] for item in campaigns),
            "maximum_redemptions": sum(item["max_redemptions"] for item in campaigns),
            "approved_redemptions": sum(item["approved_redemptions"] for item in campaigns),
            "grants": sum(item["grants"] for item in campaigns),
            "initial_credit_usd": round(sum(item["initial_credit_usd"] for item in campaigns), 8),
            "maximum_face_value_usd": round(sum(item["max_face_value_usd"] for item in campaigns), 8),
            "remaining_credit_usd": round(sum(item["remaining_credit_usd"] for item in campaigns), 8),
            "consumed_credit_usd": round(sum(item["consumed_credit_usd"] for item in campaigns), 8),
            "expired_credit_usd": round(sum(item["expired_credit_usd"] for item in campaigns), 8),
        }
        return {
            "generated_at": self._iso(timestamp),
            "campaigns": campaigns,
            "totals": totals,
            "policy": {
                "initial_campaign_default": "disabled",
                "suggested_credit_usd": 10.0,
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
            "max_invitations": int(row["max_invitations"]),
            "max_redemptions": int(row["max_redemptions"]),
            "max_face_value_usd": float(units_to_usd(int(row["max_face_value_units"]))),
            "max_face_value_exact_usd": units_to_display(int(row["max_face_value_units"])),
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
              COALESCE(SUM(CASE WHEN used_at IS NULL AND revoked_at IS NULL AND expires_at > ? THEN 1 ELSE 0 END), 0) AS unused
            FROM invitations WHERE campaign_id = ?
            """,
            (now, now, row["id"]),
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
                       WHERE l.grant_id = g.id AND l.entry_type = 'PROMO_USAGE'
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
        base.update(
            {
                "invitations_total": int(invitation_counts["total"] or 0),
                "invitations_remaining": max(
                    0,
                    int(row["max_invitations"])
                    - int(invitation_counts["total"] or 0),
                ),
                "invitations_unused": int(invitation_counts["unused"] or 0),
                "invitations_expired": int(invitation_counts["expired"] or 0),
                "invitations_revoked": int(invitation_counts["revoked"] or 0),
                "invitations_redeemed": int(invitation_counts["redeemed"] or 0),
                "approved_redemptions": int(approved or 0),
                "conversion_rate": round(
                    int(approved or 0) / int(invitation_counts["total"] or 1),
                    6,
                ),
                "grants": int(grant_counts["grants"] or 0),
                "redemptions_remaining": max(
                    0,
                    int(row["max_redemptions"])
                    - int(grant_counts["grants"] or 0),
                ),
                "face_value_remaining_usd": float(
                    units_to_usd(
                        max(
                            0,
                            int(row["max_face_value_units"])
                            - int(grant_counts["initial_units"] or 0),
                        )
                    )
                ),
                "initial_credit_usd": float(units_to_usd(int(grant_counts["initial_units"] or 0))),
                "remaining_credit_usd": float(units_to_usd(int(grant_counts["remaining_units"] or 0))),
                "consumed_credit_usd": float(units_to_usd(int(grant_counts["consumed_units"] or 0))),
                "expired_credit_usd": float(units_to_usd(int(grant_counts["expired_units"] or 0))),
            }
        )
        return base

    def invitations_for_campaign(
        self,
        connection: Any,
        campaign_id: str,
        *,
        limit: int = 200,
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        timestamp = self._now() if now is None else float(now)
        rows = connection.execute(
            """
            SELECT * FROM invitations WHERE campaign_id = ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (campaign_id, max(1, min(int(limit), 500))),
        ).fetchall()
        return [self._invitation_public(row, now=timestamp) for row in rows]

    def _invitation_public(self, row: Any, *, now: float) -> dict[str, Any]:
        used = row["used_at"] is not None
        revoked = row["revoked_at"] is not None
        expired = float(row["expires_at"]) <= now
        status = "REDEEMED" if used else ("REVOKED" if revoked else ("EXPIRED" if expired else "UNUSED"))
        return {
            "id": str(row["code_hash"]),
            "campaign_id": row["campaign_id"],
            "batch_id": row["batch_id"],
            "email": row["email"],
            "status": status,
            "promo_credit_usd": float(units_to_usd(int(row["promo_credit_units"] or 0))),
            "promo_valid_days": int(row["promo_valid_days"] or 0),
            "note": str(row["note"] or ""),
            "created_at": self._iso(float(row["created_at"])),
            "expires_at": self._iso(float(row["expires_at"])),
            "used_by": row["used_by"],
            "used_at": self._iso(row["used_at"]),
            "revoked_at": self._iso(row["revoked_at"]),
        }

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
            "invitations_revoked", "invitations_redeemed", "approved_redemptions",
            "conversion_rate", "grants", "initial_credit_usd",
            "remaining_credit_usd", "consumed_credit_usd", "expired_credit_usd",
        ]
        writer.writerow(headers)
        writer.writerow([campaign.get(header, "") for header in headers])
        safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", campaign_id)
        return f"coresome-campaign-{safe_id}.csv", output.getvalue().encode("utf-8")
