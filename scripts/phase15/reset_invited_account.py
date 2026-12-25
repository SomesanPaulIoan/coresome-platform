#!/usr/bin/env python3
"""Pseudonymize one invited account and reissue its used invitation code.

Financial and deployment history is retained. The old promotional grant is
revoked with an append-only reversal so the same invitation can create one new
active grant under a newly registered account.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import uuid
from pathlib import Path
from typing import Any


DSN_FILE = Path("/etc/coresome-commercial/postgres.dsn")
ACTIVE_DEPLOYMENT_STATUSES = (
    "PROVISIONING",
    "READY",
    "STOPPING",
    "STOPPED",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
)


class ResetError(RuntimeError):
    pass


def redacted_email(user_id: str) -> str:
    digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    return f"deleted+{digest[:16]}@invalid.coresome"


def _count(cursor: Any, sql: str, params: tuple[Any, ...]) -> int:
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return int((row[0] if row else 0) or 0)


def _operator_id(
    cursor: Any, requested: str | None
) -> tuple[str, str]:
    if requested:
        cursor.execute(
            "SELECT id, email FROM users WHERE id = %s AND role = 'admin' "
            "AND status = 'APPROVED' AND mfa_enrolled_at IS NOT NULL",
            (requested,),
        )
        row = cursor.fetchone()
        if row is None:
            raise ResetError("operator must be an approved MFA-enrolled administrator")
        return str(row[0]), str(row[1])
    cursor.execute(
        "SELECT id, email FROM users WHERE role = 'admin' AND status = 'APPROVED' "
        "AND mfa_enrolled_at IS NOT NULL ORDER BY created_at"
    )
    rows = cursor.fetchall()
    if len(rows) != 1:
        raise ResetError(
            "provide --operator-user-id because the MFA-approved administrator is ambiguous"
        )
    return str(rows[0][0]), str(rows[0][1])


def reset_invited_account(
    dsn: str,
    *,
    email: str,
    expected_invitation_prefix: str,
    reason: str,
    operator_user_id: str | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    normalized_email = email.strip().lower()
    normalized_reason = " ".join(reason.split())
    prefix = expected_invitation_prefix.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise ResetError("a valid account email is required")
    if len(normalized_reason) < 8 or len(normalized_reason) > 500:
        raise ResetError("reason must be between 8 and 500 characters")
    if not re.fullmatch(r"[0-9a-f]{8,64}", prefix):
        raise ResetError("expected invitation prefix must be 8-64 lowercase hex characters")

    import psycopg

    timestamp = time.time() if now is None else float(now)
    with psycopg.connect(dsn, autocommit=False) as connection:
        with connection.transaction():
            cursor = connection.cursor()
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (normalized_email,),
            )
            operator_id, operator_email = _operator_id(cursor, operator_user_id)
            cursor.execute(
                "SELECT id, status, closed_at FROM users "
                "WHERE lower(email) = %s FOR UPDATE",
                (normalized_email,),
            )
            user = cursor.fetchone()
            if user is None:
                raise ResetError("account was not found or was already reset")
            user_id, status, closed_at = str(user[0]), str(user[1]), user[2]
            if closed_at is not None:
                raise ResetError("account is already closed or pseudonymized")

            placeholders = ",".join("%s" for _ in ACTIVE_DEPLOYMENT_STATUSES)
            active_deployments = _count(
                cursor,
                "SELECT count(*) FROM deployments "
                f"WHERE user_id = %s AND status IN ({placeholders})",
                (user_id, *ACTIVE_DEPLOYMENT_STATUSES),
            )
            if active_deployments:
                raise ResetError("terminate active deployments before resetting the account")
            open_usage = _count(
                cursor,
                "SELECT count(*) FROM usage_snapshots "
                "WHERE user_id = %s AND stopped_at IS NULL",
                (user_id,),
            )
            if open_usage:
                raise ResetError("close active usage snapshots before resetting the account")
            holds = _count(
                cursor,
                "SELECT count(*) FROM legal_holds WHERE user_id = %s "
                "AND status = 'ACTIVE' AND (scope_type = 'ACCOUNT' "
                "OR classification IN ('SECURITY','LITIGATION','AUTHORITY'))",
                (user_id,),
            )
            if holds:
                raise ResetError("active legal hold prevents account reset")
            open_tickets = _count(
                cursor,
                "SELECT count(*) FROM support_tickets WHERE user_id = %s "
                "AND status NOT IN ('RESOLVED','CLOSED')",
                (user_id,),
            )
            if open_tickets:
                raise ResetError("resolve open support tickets before resetting the account")

            cursor.execute(
                "SELECT code_hash, email, campaign_id, expires_at, used_at, revoked_at "
                "FROM invitations WHERE used_by = %s ORDER BY used_at DESC FOR UPDATE",
                (user_id,),
            )
            invitations = cursor.fetchall()
            if len(invitations) != 1:
                raise ResetError(
                    f"expected exactly one redeemed invitation for the account, found {len(invitations)}"
                )
            invitation_hash = str(invitations[0][0])
            if not invitation_hash.startswith(prefix):
                raise ResetError("invitation does not match the expected hash prefix")
            campaign_id = invitations[0][2]
            expires_at = invitations[0][3]
            if campaign_id is None:
                raise ResetError("account invitation is not a promotional campaign invitation")
            if invitations[0][5] is not None:
                raise ResetError("invitation is revoked")
            if expires_at is None or float(expires_at) <= timestamp:
                raise ResetError("invitation is expired and must be renewed before account reset")
            cursor.execute(
                "SELECT c.enabled, c.archived_at, a.redemptions_enabled, "
                "a.beta_provisioning_enabled FROM promotion_campaigns c "
                "JOIN promotion_access_controls a ON a.id = 1 WHERE c.id = %s",
                (campaign_id,),
            )
            controls = cursor.fetchone()
            if (
                controls is None
                or int(controls[0] or 0) != 1
                or controls[1] is not None
                or int(controls[2] or 0) != 1
                or int(controls[3] or 0) != 1
            ):
                raise ResetError("promotion campaign or redemption controls are not active")

            cursor.execute(
                "SELECT id, user_id, revoked_at FROM promotional_credit_grants "
                "WHERE user_id = %s FOR UPDATE",
                (user_id,),
            )
            grants = cursor.fetchall()
            revoked_grants: list[str] = []
            reversed_units = 0
            for grant in grants:
                grant_id = str(grant[0])
                if grant[2] is not None:
                    continue
                balance = _count(
                    cursor,
                    "SELECT COALESCE(SUM(amount_units), 0) "
                    "FROM promotional_credit_ledger WHERE grant_id = %s",
                    (grant_id,),
                )
                if balance < 0:
                    raise ResetError("promotional grant balance is negative")
                if balance > 0:
                    cursor.execute(
                        """
                        INSERT INTO promotional_credit_ledger(
                            id, grant_id, user_id, entry_type, amount_units,
                            balance_after_units, idempotency_key, reference_type,
                            reference_id, description, metadata_json, created_by,
                            created_at
                        ) VALUES (
                            %s, %s, %s, 'ADMIN_REVERSAL', %s,
                            0, %s, 'account_reset', %s, %s, %s, %s, %s
                        )
                        """,
                        (
                            f"promo-ledger-{uuid.uuid4()}",
                            grant_id,
                            user_id,
                            -balance,
                            f"promo:revoke:{grant_id}",
                            user_id,
                            f"Promotional grant revoked for owner-approved account reset: {normalized_reason}",
                            json.dumps({"reason": normalized_reason}, sort_keys=True),
                            operator_id,
                            timestamp,
                        ),
                    )
                    reversed_units += balance
                cursor.execute(
                    "UPDATE promotional_credit_grants SET revoked_at = %s, "
                    "revoked_by = %s, revoke_reason = %s WHERE id = %s",
                    (timestamp, operator_id, normalized_reason, grant_id),
                )
                revoked_grants.append(grant_id)

            redacted = redacted_email(user_id)
            cursor.execute(
                "UPDATE sessions SET revoked_at = %s "
                "WHERE user_id = %s AND revoked_at IS NULL",
                (timestamp, user_id),
            )
            sessions_revoked = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE workspace_sessions SET state = 'REVOKED', revoked_at = %s, "
                "revoke_reason = 'owner_account_reset' WHERE user_id = %s "
                "AND state = 'ACTIVE'",
                (timestamp, user_id),
            )
            workspace_revoked = max(0, int(cursor.rowcount or 0))
            cursor.execute("DELETE FROM account_tokens WHERE user_id = %s", (user_id,))
            tokens_deleted = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "DELETE FROM ssh_keys WHERE user_id = %s AND id NOT IN ("
                "SELECT ssh_key_id FROM deployments "
                "WHERE user_id = %s AND ssh_key_id IS NOT NULL)",
                (user_id, user_id),
            )
            keys_deleted = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE ssh_keys SET name = 'Retained deleted-account key', "
                "public_key = 'deleted:' || id, fingerprint = 'DELETED:' || id, "
                "last_used_at = NULL WHERE user_id = %s",
                (user_id,),
            )
            keys_redacted = max(0, int(cursor.rowcount or 0))
            cursor.execute("DELETE FROM support_tickets WHERE user_id = %s", (user_id,))
            support_deleted = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE billing_profiles SET full_name = 'Deleted account', "
                "legal_company_name = NULL, billing_email = %s, region = '', "
                "city = '', postal_code = '', address_line1 = 'Deleted', "
                "address_line2 = '', tax_id = NULL, vat_id = NULL, "
                "trade_registry_number = NULL, updated_at = %s WHERE user_id = %s",
                (redacted, timestamp, user_id),
            )
            profiles_redacted = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE transactional_email_outbox SET status = 'CANCELLED', "
                "recipient_email = %s, variables_json = '{}', "
                "subject = 'Cancelled after account reset', updated_at = %s "
                "WHERE user_id = %s AND status IN ('PENDING_CREDENTIALS','QUEUED')",
                (redacted, timestamp, user_id),
            )
            pending_email_cancelled = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE transactional_email_outbox SET recipient_email = %s, "
                "variables_json = '{}', updated_at = %s WHERE user_id = %s",
                (redacted, timestamp, user_id),
            )
            terminal_email_redacted = max(0, int(cursor.rowcount or 0))
            cursor.execute(
                "UPDATE users SET email = %s, display_name = 'Deleted account', "
                "password_hash = '!closed!', status = 'SUSPENDED', "
                "email_verified = 0, failed_login_count = 0, "
                "login_locked_until = %s, "
                "suspended_at = COALESCE(suspended_at, %s), "
                "suspension_reason = %s, closed_at = COALESCE(closed_at, %s), "
                "closure_reason = %s, updated_at = %s WHERE id = %s",
                (
                    redacted,
                    timestamp,
                    timestamp,
                    normalized_reason,
                    timestamp,
                    normalized_reason,
                    timestamp,
                    user_id,
                ),
            )
            cursor.execute(
                "UPDATE invitations SET used_by = NULL, used_at = NULL "
                "WHERE code_hash = %s AND used_by = %s",
                (invitation_hash, user_id),
            )
            if int(cursor.rowcount or 0) != 1:
                raise ResetError("invitation was not reset exactly once")

            detail = {
                "source": "owner_cli",
                "reason": normalized_reason,
                "original_email_hash": hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()[:16],
                "invitation_id": invitation_hash[:16],
                "revoked_grants": revoked_grants,
                "reversed_units": reversed_units,
            }
            cursor.execute(
                """
                INSERT INTO audit_events(
                    actor_user_id, actor_role, action, target_type, target_id,
                    outcome, ip_hash, user_agent, detail_json, created_at
                ) VALUES (
                    %s, 'admin', 'admin.invited_account_reset', 'account', %s,
                    'success', '', %s, %s, %s
                )
                """,
                (
                    operator_id,
                    user_id,
                    "owner CLI invitation reset",
                    json.dumps(detail, sort_keys=True),
                    timestamp,
                ),
            )
            return {
                "reset_completed": True,
                "account_id": user_id,
                "previous_status": status,
                "redacted_email": redacted,
                "invitation_id_prefix": invitation_hash[:16],
                "invitation_reissued_unexpired": True,
                "revoked_grants": revoked_grants,
                "reversed_units": reversed_units,
                "sessions_revoked": sessions_revoked,
                "workspace_sessions_revoked": workspace_revoked,
                "tokens_deleted": tokens_deleted,
                "ssh_keys_deleted": keys_deleted,
                "ssh_keys_redacted": keys_redacted,
                "support_tickets_deleted": support_deleted,
                "billing_profiles_redacted": profiles_redacted,
                "pending_email_cancelled": pending_email_cancelled,
                "email_history_redacted": terminal_email_redacted,
                "operator_user_id": operator_id,
                "operator_email_hash": hashlib.sha256(operator_email.lower().encode("utf-8")).hexdigest()[:16],
            }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dsn-file", type=Path, default=DSN_FILE)
    parser.add_argument("--email", required=True)
    parser.add_argument("--expected-invitation-prefix", required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--operator-user-id")
    args = parser.parse_args()
    result = reset_invited_account(
        args.dsn_file.read_text(encoding="utf-8").strip(),
        email=args.email,
        expected_invitation_prefix=args.expected_invitation_prefix,
        reason=args.reason,
        operator_user_id=args.operator_user_id,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
