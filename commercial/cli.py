from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import load_config
from .service import CommercialService, ServiceError


def _read_password(path: str) -> str:
    value = Path(path).read_text(encoding="utf-8").strip()
    if not value:
        raise SystemExit("password file is empty")
    return value


def _admin_auth(service: CommercialService, email: str) -> dict:
    connection = service._connection()
    try:
        row = connection.execute(
            """
            SELECT id, email, display_name, role, status, email_verified
            FROM users WHERE email = ? AND role = 'admin'
            """,
            (email.lower(),),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        raise ServiceError(404, "ADMIN_NOT_FOUND", "Admin account not found")
    return {
        "session_hash": "",
        "csrf_hash": "",
        "user": {
            "id": row["id"],
            "email": row["email"],
            "display_name": row["display_name"],
            "role": row["role"],
            "status": row["status"],
            "email_verified": bool(row["email_verified"]),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Coresome commercial operator commands"
    )
    parser.add_argument(
        "--config",
        default="/etc/coresome-commercial/config.json",
        help="path to the commercial service configuration",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-user", help="create an internal account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--password-file", required=True)
    create.add_argument(
        "--role", choices=("customer", "admin"), default="customer"
    )
    create.add_argument(
        "--status",
        choices=("PENDING", "APPROVED", "SUSPENDED", "REJECTED"),
        default="PENDING",
    )
    create.add_argument("--email-verified", action="store_true")

    invite = sub.add_parser("issue-invite", help="issue a one-time invitation")
    invite.add_argument("--created-by", required=True, help="admin email")
    invite.add_argument("--email")
    invite.add_argument("--ttl-hours", type=int, default=24)

    token = sub.add_parser("issue-token", help="issue an email or reset token")
    token.add_argument("--email", required=True)
    token.add_argument(
        "--purpose",
        choices=("verify_email", "reset_password"),
        required=True,
    )
    credit = sub.add_parser(
        "adjust-credit", help="apply audited simulated test credit"
    )
    credit.add_argument("--actor-email", required=True)
    credit.add_argument("--email", required=True)
    credit.add_argument("--amount-usd", required=True, type=float)
    credit.add_argument("--reason", required=True)

    status = sub.add_parser(
        "set-status", help="change an account approval or suspension state"
    )
    status.add_argument("--actor-email", required=True)
    status.add_argument("--email", required=True)
    status.add_argument(
        "--status",
        choices=("PENDING", "APPROVED", "SUSPENDED", "REJECTED"),
        required=True,
    )
    status.add_argument("--reason", default="")

    mfa_begin = sub.add_parser(
        "mfa-begin", help="start TOTP enrollment for an administrator"
    )
    mfa_begin.add_argument("--email", required=True)

    mfa_confirm = sub.add_parser(
        "mfa-confirm", help="confirm TOTP enrollment and issue recovery codes"
    )
    mfa_confirm.add_argument("--email", required=True)
    mfa_confirm.add_argument("--code", required=True)

    mfa_reset = sub.add_parser(
        "mfa-reset", help="break-glass reset of an administrator's MFA"
    )
    mfa_reset.add_argument("--email", required=True)
    mfa_reset.add_argument("--reason", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    service = CommercialService(config)
    try:
        if args.command == "create-user":
            user = service.create_user_direct(
                email=args.email,
                display_name=args.name,
                password=_read_password(args.password_file),
                role=args.role,
                status=args.status,
                email_verified=args.email_verified or args.status == "APPROVED",
            )
            print(
                f"ACCOUNT_CREATED id={user['id']} email={user['email']} "
                f"role={user['role']} status={user['status']}"
            )
            return 0
        if args.command == "issue-invite":
            connection = service._connection()
            try:
                creator = connection.execute(
                    "SELECT id FROM users WHERE email = ? AND role = 'admin'",
                    (args.created_by.lower(),),
                ).fetchone()
            finally:
                connection.close()
            if creator is None:
                raise ServiceError(
                    404, "ADMIN_NOT_FOUND", "Admin account not found"
                )
            result = service.issue_invite_direct(
                created_by=creator["id"],
                email=args.email,
                ttl_hours=args.ttl_hours,
            )
            print(
                f"INVITE_CREATED email={result['email'] or '*'} "
                f"expires_at={result['expires_at']}"
            )
            print(result["invite_code"])
            return 0
        if args.command == "issue-token":
            result = service.issue_account_token_direct(
                email=args.email, purpose=args.purpose
            )
            print(
                f"TOKEN_CREATED purpose={result['purpose']} "
                f"expires_at={result['expires_at']}"
            )
            print(result["token"])
            return 0
        if args.command == "adjust-credit":
            actor = _admin_auth(service, args.actor_email)
            connection = service._connection()
            try:
                target = connection.execute(
                    "SELECT id FROM users WHERE email = ?",
                    (args.email.lower(),),
                ).fetchone()
            finally:
                connection.close()
            if target is None:
                raise ServiceError(
                    404, "ACCOUNT_NOT_FOUND", "Account not found"
                )
            result = service.admin_adjust_credit(
                actor,
                target["id"],
                {
                    "amount_usd": args.amount_usd,
                    "reason": args.reason,
                },
            )
            print(
                f"CREDIT_ADJUSTED user_id={target['id']} "
                f"balance_usd={result['balance_usd']:.6f} simulated=true"
            )
            return 0
        if args.command == "set-status":
            actor = _admin_auth(service, args.actor_email)
            connection = service._connection()
            try:
                target = connection.execute(
                    "SELECT id FROM users WHERE email = ?",
                    (args.email.lower(),),
                ).fetchone()
            finally:
                connection.close()
            if target is None:
                raise ServiceError(
                    404, "ACCOUNT_NOT_FOUND", "Account not found"
                )
            result = service.admin_update_account(
                actor,
                target["id"],
                {"status": args.status, "reason": args.reason},
            )
            print(
                f"ACCOUNT_STATUS user_id={target['id']} "
                f"status={result['status']}"
            )
            return 0
        if args.command == "mfa-begin":
            result = service.admin_mfa_begin(args.email)
            print(f"MFA_SETUP email={result['email']} expires_at={result['expires_at']}")
            print(f"secret={result['secret']}")
            print(f"uri={result['provisioning_uri']}")
            print(
                "The current MFA configuration remains active until mfa-confirm succeeds."
            )
            return 0
        if args.command == "mfa-confirm":
            result = service.admin_mfa_confirm(args.email, args.code)
            print(
                f"MFA_ENABLED email={result['email']} "
                f"sessions_revoked={result['sessions_revoked']}"
            )
            print("Save these one-time recovery codes now; they will not be shown again:")
            for recovery_code in result["recovery_codes"]:
                print(recovery_code)
            return 0
        if args.command == "mfa-reset":
            result = service.admin_mfa_reset(args.email, args.reason)
            print(
                f"MFA_RESET email={result['email']} enabled=false "
                f"sessions_revoked={result['sessions_revoked']}"
            )
            return 0
    except ServiceError as error:
        print(f"ERROR {error.code}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
