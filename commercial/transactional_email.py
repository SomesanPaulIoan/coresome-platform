from __future__ import annotations

import html
import json
import time
import uuid
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any

from coresome.alerting import SMTPConfig, SMTPTransport, load_smtp_config


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    text: str
    html: str


def _brand_shell(title: str, intro: str, body: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{html.escape(title)}</title></head>
<body style="margin:0;background:#f4f7fc;font-family:Inter,Arial,sans-serif;color:#0b1628">
<div style="max-width:620px;margin:0 auto;padding:32px 18px">
  <div style="padding:22px 24px;border-radius:14px 14px 0 0;background:#07101d;color:#fff">
    <div style="font-size:20px;font-weight:800;letter-spacing:-0.02em">Coresome<span style="color:#73a7ff">.eu</span></div>
    <div style="margin-top:5px;color:#9fb6d8;font-size:13px">European GPU Cloud</div>
  </div>
  <div style="padding:26px 24px;background:#fff;border:1px solid #dbe5f3;border-top:0;border-radius:0 0 14px 14px">
    <h1 style="margin:0 0 10px;font-size:22px;line-height:1.25">{html.escape(title)}</h1>
    <p style="margin:0 0 18px;color:#42526a;line-height:1.6">{html.escape(intro)}</p>
    {body}
  </div>
  <p style="margin:18px 5px 0;color:#66758c;font-size:11px;line-height:1.5">
    Operated by ZECE LA GRILE S.R.L. · CIF 53193948 · Str. Împăratul Traian nr. 27, Bistrița, România.
    This is an automated service message. Never share one-time links or security codes.
  </p>
</div></body></html>"""


def _button(url: str, label: str) -> str:
    safe = html.escape(url, quote=True)
    return f'<p style="margin:22px 0"><a href="{safe}" style="display:inline-block;padding:12px 18px;border-radius:9px;background:#0061fe;color:#fff;text-decoration:none;font-weight:700">{html.escape(label)}</a></p>'


def render_template(template: str, variables: dict[str, Any], *, base_url: str) -> RenderedEmail:
    name = str(variables.get("display_name") or "Coresome customer").strip()[:120]
    if template == "email_verification":
        token = str(variables.get("token") or "")
        link = f"{base_url.rstrip('/')}/verify-email?token={token}"
        return RenderedEmail(
            "Verify your Coresome email address",
            f"Hello {name},\n\nVerify your Coresome email address using this one-time link:\n{link}\n\nThe link expires in 24 hours.",
            _brand_shell("Verify your email", f"Hello {name}, confirm the email address associated with your Coresome account.", _button(link, "Verify email") + '<p style="color:#66758c;font-size:12px">This one-time link expires in 24 hours.</p>'),
        )
    if template == "password_reset":
        token = str(variables.get("token") or "")
        link = f"{base_url.rstrip('/')}/reset-password?token={token}"
        return RenderedEmail(
            "Reset your Coresome password",
            f"Hello {name},\n\nUse this one-time password reset link:\n{link}\n\nThe link expires in one hour. If you did not request it, ignore this email.",
            _brand_shell("Reset your password", f"Hello {name}, a password reset was requested for your Coresome account.", _button(link, "Reset password") + '<p style="color:#66758c;font-size:12px">The link expires in one hour. Coresome staff will never ask you to share it.</p>'),
        )
    if template == "welcome":
        return RenderedEmail(
            "Welcome to Coresome",
            f"Hello {name},\n\nYour Coresome email is verified. Account access remains subject to operator approval and launch controls.",
            _brand_shell("Welcome to Coresome", f"Hello {name}, your email address is verified.", '<p style="line-height:1.65">Your account remains subject to the documented approval and launch controls. Coresome will notify you when an approved service becomes available.</p>'),
        )
    if template == "password_changed":
        return RenderedEmail(
            "Your Coresome password was changed",
            f"Hello {name},\n\nYour Coresome password was changed and existing sessions were revoked. If this was not you, contact support immediately.",
            _brand_shell("Password changed", f"Hello {name}, your Coresome password was changed and existing sessions were revoked.", '<p style="line-height:1.65;color:#b12d3d">If you did not make this change, contact Coresome support immediately and secure your email account.</p>'),
        )
    if template == "security_notification":
        title = str(variables.get("title") or "Security notification")[:180]
        message = str(variables.get("message") or "A security-relevant account event occurred.")[:1200]
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{message}\n\nIf this was not you, contact Coresome support immediately.",
            _brand_shell(title, f"Hello {name},", f'<p style="line-height:1.65">{html.escape(message)}</p><p style="line-height:1.65;color:#b12d3d">If this was not you, contact Coresome support immediately.</p>'),
        )
    raise ValueError(f"unsupported transactional email template: {template}")


def render_billing_notification(kind: str, payload: dict[str, Any], *, display_name: str, base_url: str) -> RenderedEmail:
    if kind == "PAYMENT_CONFIRMED":
        credits = str(payload.get("credit_usd") or "0.00")
        order_id = str(payload.get("order_id") or "")
        return RenderedEmail(
            "Payment confirmed — Coresome credits added",
            f"Hello {display_name},\n\nYour verified payment added ${credits} in Coresome USD service credits.\nOrder: {order_id}",
            _brand_shell("Payment confirmed", f"Hello {display_name}, Revolut server verification succeeded and ${credits} in USD service credits is now on your Coresome balance.", _button(f"{base_url.rstrip('/')}/dashboard/billing", "Open billing") + f'<p style="color:#66758c;font-size:12px">Payment order: {html.escape(order_id)}</p>'),
        )
    if kind == "INVOICE_ISSUED":
        number = str(payload.get("number") or "available")
        return RenderedEmail(
            "Your Coresome invoice is ready",
            f"Hello {display_name},\n\nInvoice {number} is available in Usage & Billing.",
            _brand_shell("Invoice ready", f"Hello {display_name}, invoice {number} has been issued and can be downloaded from Usage & Billing.", _button(f"{base_url.rstrip('/')}/dashboard/billing", "View invoice")),
        )
    if kind in {"LOW_BALANCE", "BALANCE_EXHAUSTED"}:
        exhausted = kind == "BALANCE_EXHAUSTED"
        available = str(payload.get("available_usd") or "0.00")
        title = "Coresome USD credit exhausted" if exhausted else "Coresome USD credit is running low"
        text = (
            f"Hello {display_name},\n\nYour available USD service credit is ${available}. Running compute is stopped automatically at zero while encrypted storage is retained and storage charges continue until you add credits or terminate."
            if exhausted
            else f"Hello {display_name},\n\nYour available USD service credit is ${available}. Add credits before the configured reserve is exhausted."
        )
        return RenderedEmail(title, text, _brand_shell(title, f"Hello {display_name}, your available USD service credit is ${available}.", f'<p style="line-height:1.65">{"Running compute is stopped automatically at zero. Encrypted files remain retained; storage charges continue until you add credits or terminate." if exhausted else "Add credits before the configured minimum runtime reserve is exhausted. Running compute stops at zero without deleting encrypted files."}</p>' + _button(f"{base_url.rstrip('/')}/dashboard/billing", "Manage billing")))
    if kind == "STORAGE_RETENTION_WARNING":
        return RenderedEmail(
            "Coresome retained-storage notice",
            f"Hello {display_name},\n\nYour stopped workspace retains encrypted storage and continues to incur the disclosed storage-only charge. Automatic deletion for non-payment is not currently active.",
            _brand_shell("Retained-storage notice", f"Hello {display_name}, your encrypted workspace remains retained while the instance is stopped.", '<p style="line-height:1.65">Storage-only charges continue. Automatic deletion for non-payment is not currently active; download important files and terminate explicitly when no longer needed.</p>' + _button(f"{base_url.rstrip('/')}/dashboard/billing", "Review storage billing")),
        )
    raise ValueError(f"unsupported billing notification kind: {kind}")


class TransactionalEmailService:
    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        smtp_config: SMTPConfig | None = None,
        transport: Any | None = None,
        clock: Any | None = None,
    ) -> None:
        self.database = database
        self.config = config["email_delivery"]
        self.clock = clock or time.time
        self._smtp_override = smtp_config
        self._transport_override = transport

    def _now(self) -> float:
        return float(self.clock())

    def smtp_config(self) -> SMTPConfig | None:
        if not self.config.get("enabled"):
            return None
        smtp = self._smtp_override
        if smtp is None:
            try:
                smtp = load_smtp_config(Path(str(self.config.get("smtp_config_file") or "")))
            except Exception:
                return None
        if smtp is None:
            return None
        sender = smtp.from_address.lower().rsplit("@", 1)[-1]
        allowed = {str(item).lower() for item in self.config.get("allowed_sender_domains") or []}
        if sender not in allowed:
            return None
        return smtp

    def available(self) -> bool:
        return self.smtp_config() is not None

    def public_status(self) -> dict[str, Any]:
        smtp = self.smtp_config()
        connection = self.database.connect()
        try:
            pending = connection.execute(
                "SELECT count(*) FROM transactional_email_outbox WHERE status IN ('PENDING_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            billing_pending = connection.execute(
                "SELECT count(*) FROM billing_notification_events WHERE status IN ('PENDING_EMAIL_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
        finally:
            connection.close()
        return {
            "enabled": bool(self.config.get("enabled")),
            "configured": smtp is not None,
            "credentials_pending": smtp is None,
            "sender_domain_allowed": smtp is not None,
            "pending_account_messages": int(pending),
            "pending_billing_messages": int(billing_pending),
        }

    @staticmethod
    def _message(smtp: SMTPConfig, recipient: str, rendered: RenderedEmail) -> EmailMessage:
        message = EmailMessage()
        message["From"] = smtp.from_address
        message["To"] = recipient
        message["Subject"] = rendered.subject
        message["Date"] = formatdate(localtime=False)
        domain = smtp.from_address.rsplit("@", 1)[-1]
        message["Message-ID"] = make_msgid(domain=domain)
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(rendered.text)
        message.add_alternative(rendered.html, subtype="html")
        return message

    def queue_account_email(
        self,
        connection: Any,
        *,
        user_id: str | None,
        recipient_email: str,
        template: str,
        variables: dict[str, Any],
        deduplication_key: str,
        now: float,
    ) -> bool:
        if not self.config.get("enabled"):
            return False
        rendered = render_template(
            template,
            variables,
            base_url=str(self.config.get("public_base_url") or "https://coresome.eu"),
        )
        status = "QUEUED" if self.available() else "PENDING_CREDENTIALS"
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO transactional_email_outbox(
                id, user_id, recipient_email, template, subject, variables_json,
                deduplication_key, status, next_attempt_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"mail-{uuid.uuid4()}",
                user_id,
                recipient_email,
                template,
                rendered.subject,
                json.dumps(variables, sort_keys=True),
                deduplication_key,
                status,
                now if status == "QUEUED" else None,
                now,
                now,
            ),
        )
        return bool(inserted.rowcount)

    def _claim(self, table: str, pending_statuses: tuple[str, ...], now: float, limit: int) -> list[Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                placeholders = ",".join("?" for _ in pending_statuses)
                rows = connection.execute(
                    f"""
                    SELECT * FROM {table}
                    WHERE status IN ({placeholders})
                      AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                      AND (locked_until IS NULL OR locked_until <= ?)
                    ORDER BY created_at ASC LIMIT ?
                    """,
                    (*pending_statuses, now, now, max(1, min(int(limit), 50))),
                ).fetchall()
                for row in rows:
                    connection.execute(
                        f"UPDATE {table} SET status = 'SENDING', locked_until = ?, updated_at = ? WHERE id = ?"
                        if table == "transactional_email_outbox"
                        else "UPDATE billing_notification_events SET status = 'QUEUED', locked_until = ?, updated_at = ? WHERE id = ?",
                        (now + 300, now, row["id"]),
                    )
                return rows
        finally:
            connection.close()

    def process_due(self, *, limit: int = 20) -> dict[str, int]:
        smtp = self.smtp_config()
        if smtp is None:
            return self._pending_counts()
        now = self._now()
        rows = self._claim(
            "transactional_email_outbox",
            ("PENDING_CREDENTIALS", "QUEUED", "FAILED"),
            now,
            limit,
        )
        result = {"account_processed": len(rows), "account_sent": 0, "billing_processed": 0, "billing_sent": 0}
        transport = self._transport_override or SMTPTransport(smtp)
        base_url = str(self.config.get("public_base_url") or "https://coresome.eu")
        for row in rows:
            try:
                variables = json.loads(row["variables_json"] or "{}")
                rendered = render_template(row["template"], variables, base_url=base_url)
                message = self._message(smtp, row["recipient_email"], rendered)
                transport.send(message)
            except Exception as error:
                self._fail_account(row, str(error), now)
                continue
            self._sent_account(row, message.get("Message-ID", ""), now)
            result["account_sent"] += 1

        billing_rows = self._claim(
            "billing_notification_events",
            ("PENDING_EMAIL_CREDENTIALS", "QUEUED", "FAILED"),
            now,
            limit,
        )
        result["billing_processed"] = len(billing_rows)
        for row in billing_rows:
            try:
                recipient = self._billing_recipient(row["user_id"])
                display_name = self._billing_display_name(row["user_id"])
                payload = json.loads(row["payload_json"] or "{}")
                rendered = render_billing_notification(row["kind"], payload, display_name=display_name, base_url=base_url)
                message = self._message(smtp, recipient, rendered)
                transport.send(message)
            except Exception as error:
                self._fail_billing(row, str(error), now)
                continue
            self._sent_billing(row, message.get("Message-ID", ""), now)
            result["billing_sent"] += 1
        return result

    def _pending_counts(self) -> dict[str, int]:
        connection = self.database.connect()
        try:
            account = connection.execute(
                "SELECT count(*) FROM transactional_email_outbox WHERE status IN ('PENDING_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            billing = connection.execute(
                "SELECT count(*) FROM billing_notification_events WHERE status IN ('PENDING_EMAIL_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            return {"account_processed": 0, "account_sent": 0, "billing_processed": 0, "billing_sent": 0, "pending_account": int(account), "pending_billing": int(billing)}
        finally:
            connection.close()

    def _billing_recipient(self, user_id: str) -> str:
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise ValueError("billing notification user not found")
            return str(row["email"])
        finally:
            connection.close()

    def _billing_display_name(self, user_id: str) -> str:
        connection = self.database.connect()
        try:
            row = connection.execute("SELECT display_name FROM users WHERE id = ?", (user_id,)).fetchone()
            return str(row["display_name"] if row is not None else "Coresome customer")
        finally:
            connection.close()

    def _sent_account(self, row: Any, message_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE transactional_email_outbox SET status='SENT', variables_json='{}', attempt_count=attempt_count+1, locked_until=NULL, last_error=NULL, message_id=?, updated_at=?, sent_at=? WHERE id=? AND status='SENDING'",
                    (message_id[:300], now, now, row["id"]),
                )
        finally:
            connection.close()

    def _fail_account(self, row: Any, error: str, now: float) -> None:
        attempt = int(row["attempt_count"]) + 1
        base = max(30, int(self.config.get("retry_base_seconds", 120)))
        maximum = max(base, int(self.config.get("retry_max_seconds", 21600)))
        delay = min(maximum, base * (2 ** min(attempt - 1, 10)))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE transactional_email_outbox SET status='FAILED', attempt_count=?, locked_until=NULL, next_attempt_at=?, last_error=?, updated_at=? WHERE id=? AND status='SENDING'",
                    (attempt, now + delay, error[:400], now, row["id"]),
                )
        finally:
            connection.close()

    def _sent_billing(self, row: Any, message_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE billing_notification_events SET status='SENT', attempt_count=attempt_count+1, locked_until=NULL, last_error=NULL, message_id=?, sent_at=?, updated_at=? WHERE id=? AND status='QUEUED'",
                    (message_id[:300], now, now, row["id"]),
                )
        finally:
            connection.close()

    def _fail_billing(self, row: Any, error: str, now: float) -> None:
        attempt = int(row["attempt_count"]) + 1
        base = max(30, int(self.config.get("retry_base_seconds", 120)))
        maximum = max(base, int(self.config.get("retry_max_seconds", 21600)))
        delay = min(maximum, base * (2 ** min(attempt - 1, 10)))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE billing_notification_events SET status='FAILED', attempt_count=?, locked_until=NULL, next_attempt_at=?, last_error=?, updated_at=? WHERE id=? AND status='QUEUED'",
                    (attempt, now + delay, error[:400], now, row["id"]),
                )
        finally:
            connection.close()
