from __future__ import annotations

import imaplib
import json
import re
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any

from coresome.alerting import SMTPConfig, SMTPTransport

from .email_identities import (
    IDENTITY_ADDRESSES,
    IDENTITY_NAMES,
    IMAP_IDENTITIES,
    EmailIdentityError,
    EmailIdentityRegistry,
)


TEST_RECIPIENT = "paul.somesan02@gmail.com"
TRANSACTIONAL_IDENTITY_NAMES = ("billing", "noreply", "support", "contact")
NON_DELIVERABLE_TEST_SUFFIXES = ("test", "invalid", "example", "localhost")
AUTO_REPLY_TEMPLATES = {
    "support_auto_reply",
    "contact_acknowledgement",
}
MANUAL_CONVERSATION_TEMPLATES = {
    "support_reply",
    "contact_reply",
    "conversation",
}
ALLOWED_CUSTOM_HEADERS = {
    "List-Unsubscribe",
    "List-Unsubscribe-Post",
    "Precedence",
    "X-Coresome-Event",
    "X-Coresome-Thread",
}
MAILBOX_IDENTITIES = {"support", "contact"}


def _safe_text(value: object, limit: int = 500) -> str:
    return re.sub(r"[\r\n\t]+", " ", str(value or "")).strip()[:limit]


def _safe_header(value: object, limit: int = 900) -> str:
    text = str(value or "").strip()
    if any(character in text for character in "\r\n\x00") or len(text) > limit:
        raise ValueError("email header value is invalid")
    return text


def _sanitize_headers(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    clean: dict[str, str] = {}
    for raw_name, raw_value in value.items():
        name = str(raw_name).strip()
        if name not in ALLOWED_CUSTOM_HEADERS:
            continue
        try:
            clean[name] = _safe_header(raw_value)
        except ValueError:
            continue
    return clean


def _mask_email(value: str) -> str:
    address = _safe_text(value, 254)
    if "@" not in address:
        return "[redacted]"
    local, domain = address.rsplit("@", 1)
    return f"{local[:1]}***@{domain}"


def _error_label(error: BaseException) -> str:
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return "SMTP_AUTHENTICATION_FAILED"
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return "SMTP_RECIPIENT_REFUSED"
    if isinstance(error, smtplib.SMTPServerDisconnected):
        return "SMTP_DISCONNECTED"
    if isinstance(error, smtplib.SMTPException):
        return f"SMTP_{type(error).__name__.upper()}"
    if isinstance(error, imaplib.IMAP4.error):
        return "IMAP_AUTHENTICATION_OR_PROTOCOL_FAILED"
    if isinstance(error, ssl.SSLError):
        return "TLS_ERROR"
    if isinstance(error, OSError):
        return f"NETWORK_{type(error).__name__.upper()}"
    return type(error).__name__.upper()[:80]


def _safe_error_text(error: BaseException, secret: str | None = None) -> str:
    label = _error_label(error)
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return label
    raw = _safe_text(str(error), 360)
    if secret:
        raw = raw.replace(secret, "[redacted]")
    raw = re.sub(
        r"(?i)\b(password|passwd|token|secret)\s*[:=]\s*\S+",
        r"\1=[redacted]",
        raw,
    )
    return f"{label}: {raw}" if raw else label


def _permanent_smtp_failure(error: BaseException) -> bool:
    """Return true only for a definite SMTP 5xx rejection."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        codes = [
            int(item[0])
            for item in error.recipients.values()
            if isinstance(item, (list, tuple))
            and item
            and str(item[0]).isdigit()
        ]
        return bool(codes) and all(500 <= code < 600 for code in codes)
    if isinstance(error, smtplib.SMTPResponseException):
        return 500 <= int(error.smtp_code) < 600
    return False


def _default_reply_to(identity: str) -> str:
    if identity == "noreply":
        return "support@coresome.eu"
    if identity == "billing":
        return "billing@coresome.eu"
    if identity in {"support", "contact"}:
        return IDENTITY_ADDRESSES[identity]
    return "support@coresome.eu"


def verify_smtp_connection(config: SMTPConfig) -> None:
    context = ssl.create_default_context()
    if config.security == "ssl":
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            config.host, config.port, timeout=config.timeout_s, context=context
        )
    else:
        client = smtplib.SMTP(config.host, config.port, timeout=config.timeout_s)
    try:
        client.ehlo()
        if config.security == "starttls":
            client.starttls(context=context)
            client.ehlo()
        if config.username:
            client.login(config.username, config.password)
    finally:
        try:
            client.quit()
        except Exception:
            client.close()


def verify_imap_connection(config: Any) -> None:
    context = ssl.create_default_context()
    client = imaplib.IMAP4_SSL(
        config.host,
        config.port,
        ssl_context=context,
        timeout=config.timeout_s,
    )
    try:
        status, _data = client.login(config.username, config.password)
        if status != "OK":
            raise imaplib.IMAP4.error("IMAP login was rejected")
        status, _data = client.list()
        if status != "OK":
            raise imaplib.IMAP4.error("IMAP mailbox listing failed")
    finally:
        try:
            client.logout()
        except Exception:
            client.shutdown()


def _render_template(template: str, variables: dict[str, Any], *, base_url: str) -> Any:
    from .transactional_email import render_template

    return render_template(template, variables, base_url=base_url)


def _render_billing(kind: str, payload: dict[str, Any], *, display_name: str, base_url: str) -> Any:
    from .transactional_email import render_billing_notification

    return render_billing_notification(
        kind, payload, display_name=display_name, base_url=base_url
    )


class TransactionalEmailService:
    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        smtp_config: SMTPConfig | None = None,
        transport: Any | None = None,
        clock: Any | None = None,
        identity_registry: EmailIdentityRegistry | None = None,
        invoice_processor: Any | None = None,
    ) -> None:
        self.database = database
        self.commercial_config = config
        self.config = config["email_delivery"]
        self.clock = clock or time.time
        self._transport_override = transport
        self._invoice_processor = invoice_processor
        self.identities = identity_registry or EmailIdentityRegistry(
            self.config,
            smtp_override=smtp_config,
        )

    def _now(self) -> float:
        return float(self.clock())

    def _allowed_sender(self, sender: str) -> bool:
        domain = sender.lower().rsplit("@", 1)[-1]
        allowed = {
            str(item).lower()
            for item in self.config.get("allowed_sender_domains") or []
        }
        return domain in allowed

    def _suppress_test_recipient(self, recipient: str) -> bool:
        if not self.config.get("suppress_test_recipient_domains"):
            return False
        address = str(recipient or "").strip().lower()
        if "@" not in address:
            return False
        domain = address.rsplit("@", 1)[-1].rstrip(".")
        return any(
            domain == suffix or domain.endswith("." + suffix)
            for suffix in NON_DELIVERABLE_TEST_SUFFIXES
        )

    def _identity_smtp_config(
        self, identity: str, *, require_enabled: bool = True
    ) -> SMTPConfig | None:
        if require_enabled and not self.config.get("enabled"):
            return None
        if identity not in IDENTITY_NAMES:
            return None
        try:
            smtp = self.identities.smtp_config(identity)
        except (EmailIdentityError, OSError, ValueError):
            return None
        if smtp is None or not self._allowed_sender(smtp.from_address):
            return None
        return smtp

    def _identity_imap_config(
        self, identity: str, *, require_enabled: bool = True
    ) -> Any | None:
        if require_enabled and not self.config.get("enabled"):
            return None
        if identity not in MAILBOX_IDENTITIES:
            return None
        try:
            return self.identities.imap_config(identity)
        except (EmailIdentityError, OSError, ValueError):
            return None

    def smtp_config(self, identity: str = "noreply") -> SMTPConfig | None:
        return self._identity_smtp_config(identity, require_enabled=True)

    def available(self, identity: str = "noreply") -> bool:
        return self.smtp_config(identity) is not None

    def _identity_health_rows(self) -> dict[str, dict[str, Any]]:
        connection = self.database.connect()
        try:
            rows = connection.execute(
                "SELECT * FROM email_identity_health"
            ).fetchall()
            return {str(row["identity"]): dict(row) for row in rows}
        finally:
            connection.close()

    def _identity_statuses(
        self, *, remote_alerting: dict[str, Any] | None = None
    ) -> dict[str, dict[str, Any]]:
        configured = self.identities.status()
        health = self._identity_health_rows()
        for identity, item in configured.items():
            row = health.get(identity) or {}
            item["smtp_configured"] = bool(
                item.get("smtp_configured")
                and self._identity_smtp_config(identity, require_enabled=False)
                is not None
            )
            item.update(
                {
                    "smtp_status": row.get("smtp_status") or (
                        "CONFIGURED" if item.get("smtp_configured") else "PENDING_CREDENTIALS"
                    ),
                    "imap_status": row.get("imap_status") or (
                        "NOT_APPLICABLE"
                        if identity not in MAILBOX_IDENTITIES
                        else "CONFIGURED" if item.get("imap_configured") else "PENDING_CREDENTIALS"
                    ),
                    "smtp_last_checked_at": row.get("smtp_last_checked_at"),
                    "smtp_last_success_at": row.get("smtp_last_success_at"),
                    "smtp_last_error": row.get("smtp_last_error"),
                    "imap_last_checked_at": row.get("imap_last_checked_at"),
                    "imap_last_success_at": row.get("imap_last_success_at"),
                    "imap_last_error": row.get("imap_last_error"),
                    "last_test_at": row.get("last_test_at"),
                    "last_test_status": row.get("last_test_status"),
                    "last_test_error": row.get("last_test_error"),
                }
            )
            if identity == "alerts":
                item["remote_manager"] = "external_monitor"
                if not item.get("smtp_configured") and isinstance(
                    remote_alerting, dict
                ):
                    remote_configured = bool(remote_alerting.get("configured"))
                    remote_ready = bool(remote_alerting.get("ready"))
                    item.update(
                        {
                            "smtp_configured": remote_configured,
                            "smtp_status": str(
                                remote_alerting.get("smtp_status")
                                or (
                                    "READY"
                                    if remote_ready
                                    else "CONFIGURED"
                                    if remote_configured
                                    else "PENDING_CREDENTIALS"
                                )
                            ),
                            "smtp_last_checked_at": remote_alerting.get(
                                "last_attempt_at"
                            ),
                            "smtp_last_success_at": remote_alerting.get(
                                "last_success_at"
                            ),
                            "smtp_last_error": remote_alerting.get("last_error"),
                            "last_test_status": remote_alerting.get(
                                "last_test_status"
                            ),
                            "last_test_at": remote_alerting.get("last_test_at"),
                            "last_test_error": remote_alerting.get(
                                "last_test_error"
                            ),
                        }
                    )
        return configured

    def public_status(
        self, *, remote_alerting: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        identities = self._identity_statuses(remote_alerting=remote_alerting)
        configured_all = all(
            bool(identities[name].get("smtp_configured")) for name in IDENTITY_NAMES
        )
        connection = self.database.connect()
        try:
            pending = connection.execute(
                "SELECT count(*) FROM transactional_email_outbox WHERE status IN ('PENDING_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            billing_pending = connection.execute(
                "SELECT count(*) FROM billing_notification_events WHERE status IN ('PENDING_EMAIL_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            outbox_rows = connection.execute(
                "SELECT status, count(*) AS count FROM transactional_email_outbox GROUP BY status"
            ).fetchall()
            billing_rows = connection.execute(
                "SELECT status, count(*) AS count FROM billing_notification_events GROUP BY status"
            ).fetchall()
            last_sent = connection.execute(
                "SELECT max(sent_at) AS value FROM transactional_email_outbox WHERE status='SENT'"
            ).fetchone()["value"]
        finally:
            connection.close()
        return {
            "enabled": bool(self.config.get("enabled")),
            "provider": str(self.config.get("provider") or "purelymail"),
            "configured": configured_all,
            "credentials_pending": not configured_all,
            "sender_domain_allowed": configured_all,
            "pending_account_messages": int(pending),
            "pending_billing_messages": int(billing_pending),
            "identities": identities,
            "outbox": {
                "transactional": {str(row["status"]): int(row["count"]) for row in outbox_rows},
                "billing": {str(row["status"]): int(row["count"]) for row in billing_rows},
            },
            "last_success_at": last_sent,
            "test_recipient": TEST_RECIPIENT,
        }

    def operational_observations(self) -> list[dict[str, Any]]:
        if not self.config.get("enabled"):
            return []
        now = self._now()
        recent = now - 900
        connection = self.database.connect()
        try:
            transaction = connection.execute(
                """
                SELECT count(*) AS pending_count, MIN(created_at) AS oldest_at
                FROM transactional_email_outbox
                WHERE status IN ('PENDING_CREDENTIALS', 'QUEUED', 'FAILED')
                """
            ).fetchone()
            billing = connection.execute(
                """
                SELECT count(*) AS pending_count, MIN(created_at) AS oldest_at
                FROM billing_notification_events
                WHERE status IN ('PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'FAILED')
                """
            ).fetchone()
            failures = int(
                connection.execute(
                    """
                    SELECT count(*) FROM email_delivery_events
                    WHERE status = 'FAILED' AND created_at >= ?
                    """,
                    (recent,),
                ).fetchone()[0]
            )
            identities = connection.execute(
                "SELECT * FROM email_identity_health"
            ).fetchall()
        finally:
            connection.close()
        pending = int(transaction["pending_count"] or 0) + int(billing["pending_count"] or 0)
        oldest_candidates = [
            float(value)
            for value in (transaction["oldest_at"], billing["oldest_at"])
            if value is not None
        ]
        oldest_age = max(0.0, now - min(oldest_candidates)) if oldest_candidates else 0.0
        observations: list[dict[str, Any]] = []
        if pending >= 100 or (pending > 0 and oldest_age >= 900):
            observations.append(
                {
                    "category": "email.queue_backlog",
                    "subject_id": "transactional-outbox",
                    "subject_name": "Coresome transactional email queue",
                    "condition": "oldest_pending" if oldest_age >= 900 else "queue_depth",
                    "service": "Coresome transactional email",
                    "severity": "warning",
                    "summary": "Transactional or billing email messages remain pending beyond the delivery objective.",
                    "measured": {
                        "pending_messages": pending,
                        "oldest_pending_seconds": round(oldest_age, 1),
                    },
                }
            )
        if failures:
            observations.append(
                {
                    "category": "email.delivery_failure",
                    "subject_id": "purelymail-smtp",
                    "subject_name": "Purelymail transactional delivery",
                    "condition": "recent_delivery_failures",
                    "service": "Coresome transactional email",
                    "severity": "error",
                    "summary": "Recent transactional email attempts failed and remain in the durable retry queue.",
                    "measured": {"failed_attempts_15m": failures},
                }
            )
        smtp_failed = [
            str(row["identity"])
            for row in identities
            if row["smtp_last_error"]
            and row["smtp_last_checked_at"] is not None
            and float(row["smtp_last_checked_at"]) >= now - 3600
            and str(row["identity"]) != "alerts"
        ]
        imap_failed = [
            str(row["identity"])
            for row in identities
            if row["imap_last_error"]
            and row["imap_last_checked_at"] is not None
            and float(row["imap_last_checked_at"]) >= now - 3600
        ]
        if smtp_failed:
            observations.append(
                {
                    "category": "email.delivery_failure",
                    "subject_id": "purelymail-smtp-auth",
                    "subject_name": "Purelymail SMTP authentication",
                    "condition": "identity_failure",
                    "service": "Coresome transactional email",
                    "severity": "error",
                    "summary": "One or more Purelymail sending identities failed a recent health check.",
                    "measured": {"failed_identity_count": len(smtp_failed)},
                }
            )
        if imap_failed:
            observations.append(
                {
                    "category": "email.mailbox_failure",
                    "subject_id": "purelymail-imap",
                    "subject_name": "Purelymail support and contact mailboxes",
                    "condition": "identity_failure",
                    "service": "Coresome support inbox",
                    "severity": "error",
                    "summary": "One or more Purelymail IMAP mailbox health checks failed recently.",
                    "measured": {"failed_mailbox_count": len(imap_failed)},
                }
            )
        return observations

    def _message(
        self,
        smtp: SMTPConfig,
        recipient: str,
        rendered: Any,
        *,
        from_name: str | None = None,
        reply_to: str | None = None,
        in_reply_to: str | None = None,
        references_header: str | None = None,
        message_id: str | None = None,
        auto_submitted: str | None = "auto-generated",
        headers: dict[str, str] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        binary_attachments: list[tuple[bytes, str, str]] | None = None,
    ) -> EmailMessage:
        message = EmailMessage()
        message["From"] = (
            f"{_safe_header(from_name, 120)} <{smtp.from_address}>"
            if from_name
            else smtp.from_address
        )
        message["To"] = _safe_header(recipient, 254)
        message["Subject"] = _safe_header(rendered.subject, 200)
        message["Date"] = formatdate(localtime=False)
        domain = smtp.from_address.rsplit("@", 1)[-1]
        message["Message-ID"] = _safe_header(
            message_id or make_msgid(domain=domain), 300
        )
        if reply_to:
            message["Reply-To"] = _safe_header(reply_to, 254)
        if in_reply_to:
            message["In-Reply-To"] = _safe_header(in_reply_to, 900)
        if references_header:
            message["References"] = _safe_header(references_header, 2000)
        if auto_submitted:
            message["Auto-Submitted"] = _safe_header(auto_submitted, 40)
        for name, value in _sanitize_headers(headers).items():
            message[name] = value
        message.set_content(rendered.text)
        message.add_alternative(rendered.html, subtype="html")

        attachment_root = str(self.config.get("attachment_dir") or "").strip()
        for item in attachments or []:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            path = Path(str(item["path"])).resolve()
            if attachment_root:
                root = Path(attachment_root).resolve()
                if root not in path.parents:
                    raise ValueError("outbound attachment path is outside storage")
            if not path.is_file() or path.is_symlink():
                raise ValueError("outbound attachment is unavailable")
            content = path.read_bytes()
            if len(content) > 5 * 1024 * 1024:
                raise ValueError("outbound attachment exceeds the size limit")
            content_type = str(item.get("content_type") or "application/octet-stream")
            maintype, _, subtype = content_type.partition("/")
            if not maintype or not subtype:
                maintype, subtype = "application", "octet-stream"
            filename = _safe_text(item.get("filename") or path.name, 160)
            message.add_attachment(
                content,
                maintype=maintype,
                subtype=subtype,
                filename=filename,
            )
        for content, content_type, filename in binary_attachments or []:
            if len(content) > 5 * 1024 * 1024:
                raise ValueError("outbound binary attachment exceeds the size limit")
            maintype, _, subtype = content_type.partition("/")
            if not maintype or not subtype:
                maintype, subtype = "application", "octet-stream"
            message.add_attachment(
                content,
                maintype=maintype,
                subtype=subtype,
                filename=_safe_text(filename, 160),
            )
        return message

    def _queue_row(
        self,
        connection: Any,
        *,
        user_id: str | None,
        recipient_email: str,
        identity: str,
        template: str,
        variables: dict[str, Any],
        deduplication_key: str,
        now: float,
        reply_to: str | None = None,
        in_reply_to: str | None = None,
        references_header: str | None = None,
        message_id: str | None = None,
        headers: dict[str, str] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        delivery_kind: str = "transactional",
    ) -> bool:
        if not self.config.get("enabled"):
            return False
        if self._suppress_test_recipient(recipient_email):
            return False
        if identity not in IDENTITY_NAMES:
            raise ValueError("unsupported email identity")
        rendered = _render_template(
            template,
            variables,
            base_url=str(self.config.get("public_base_url") or "https://coresome.eu"),
        )
        status = "QUEUED" if self.available(identity) else "PENDING_CREDENTIALS"
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO transactional_email_outbox(
                id, user_id, recipient_email, identity, template, subject,
                variables_json, deduplication_key, status, next_attempt_at,
                message_id, reply_to, in_reply_to, references_header,
                headers_json, attachments_json, delivery_kind,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"mail-{uuid.uuid4()}",
                user_id,
                recipient_email,
                identity,
                template,
                rendered.subject,
                json.dumps(variables, sort_keys=True),
                deduplication_key,
                status,
                now if status == "QUEUED" else None,
                message_id,
                reply_to or _default_reply_to(identity),
                in_reply_to,
                references_header,
                json.dumps(_sanitize_headers(headers), sort_keys=True),
                json.dumps(attachments or [], sort_keys=True),
                delivery_kind,
                now,
                now,
            ),
        )
        return bool(inserted.rowcount)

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
        identity: str = "noreply",
        reply_to: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> bool:
        return self._queue_row(
            connection,
            user_id=user_id,
            recipient_email=recipient_email,
            identity=identity,
            template=template,
            variables=variables,
            deduplication_key=deduplication_key,
            now=now,
            reply_to=reply_to,
            headers=headers,
        )

    def queue_conversation_email(
        self,
        connection: Any,
        *,
        user_id: str | None,
        recipient_email: str,
        identity: str,
        template: str,
        variables: dict[str, Any],
        deduplication_key: str,
        now: float,
        reply_to: str | None = None,
        in_reply_to: str | None = None,
        references_header: str | None = None,
        message_id: str | None = None,
        headers: dict[str, str] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        delivery_kind: str = "conversation",
    ) -> bool:
        return self._queue_row(
            connection,
            user_id=user_id,
            recipient_email=recipient_email,
            identity=identity,
            template=template,
            variables=variables,
            deduplication_key=deduplication_key,
            now=now,
            reply_to=reply_to,
            in_reply_to=in_reply_to,
            references_header=references_header,
            message_id=message_id or make_msgid(domain="coresome.eu"),
            headers=headers,
            attachments=attachments,
            delivery_kind=delivery_kind,
        )

    def _claim(
        self,
        table: str,
        pending_statuses: tuple[str, ...],
        now: float,
        limit: int,
        identities: list[str],
    ) -> list[Any]:
        if not identities:
            return []
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                status_placeholders = ",".join("?" for _ in pending_statuses)
                identity_placeholders = ",".join("?" for _ in identities)
                rows = connection.execute(
                    f"""
                    SELECT * FROM {table}
                    WHERE status IN ({status_placeholders})
                      AND identity IN ({identity_placeholders})
                      AND (
                          (status <> 'FAILED' AND (next_attempt_at IS NULL OR next_attempt_at <= ?))
                          OR (status = 'FAILED' AND next_attempt_at IS NOT NULL AND next_attempt_at <= ?)
                      )
                      AND (locked_until IS NULL OR locked_until <= ?)
                    ORDER BY created_at ASC LIMIT ?
                    """,
                    (
                        *pending_statuses,
                        *identities,
                        now,
                        now,
                        now,
                        max(1, min(int(limit), 50)),
                    ),
                ).fetchall()
                claimed: list[Any] = []
                pending_clause = ",".join("?" for _ in pending_statuses)
                for row in rows:
                    if table == "transactional_email_outbox":
                        updated = connection.execute(
                            f"""
                            UPDATE transactional_email_outbox
                            SET status = 'SENDING', locked_until = ?, updated_at = ?
                            WHERE id = ? AND status IN ({pending_clause})
                            """,
                            (
                                now + 300,
                                now,
                                row["id"],
                                *pending_statuses,
                            ),
                        )
                    else:
                        updated = connection.execute(
                            f"""
                            UPDATE billing_notification_events
                            SET status = 'QUEUED', locked_until = ?, updated_at = ?
                            WHERE id = ? AND status IN ({pending_clause})
                            """,
                            (
                                now + 300,
                                now,
                                row["id"],
                                *pending_statuses,
                            ),
                        )
                    if updated.rowcount == 1:
                        claimed.append(row)
                return claimed
        finally:
            connection.close()

    def process_due(self, *, limit: int = 20) -> dict[str, Any]:
        available = [
            identity
            for identity in (*TRANSACTIONAL_IDENTITY_NAMES, "alerts")
            if self._identity_smtp_config(identity, require_enabled=True) is not None
        ]
        if not available:
            return self._pending_counts()
        now = self._now()
        rows = self._claim(
            "transactional_email_outbox",
            ("PENDING_CREDENTIALS", "QUEUED", "FAILED"),
            now,
            limit,
            available,
        )
        result: dict[str, Any] = {
            "account_processed": len(rows),
            "account_sent": 0,
            "billing_processed": 0,
            "billing_sent": 0,
        }
        base_url = str(self.config.get("public_base_url") or "https://coresome.eu")
        for row in rows:
            identity = str(row["identity"] or "noreply")
            smtp = self._identity_smtp_config(identity, require_enabled=True)
            if smtp is None:
                self._requeue_account(row["id"], now)
                continue
            if self._suppress_test_recipient(str(row["recipient_email"] or "")):
                self._cancel_account(row["id"], now, "recipient_domain_suppressed")
                continue
            transport = self._transport_override or SMTPTransport(smtp)
            try:
                variables = json.loads(row["variables_json"] or "{}")
                reply_to = str(row["reply_to"] or "") or None
                if row["template"] == "email_verification" and variables.get("pending_welcome") is True:
                    token = self.welcome_activation(row["user_id"], row["recipient_email"])
                    if not token:
                        self._cancel_account(row["id"], now, "welcome_verification_inactive")
                        continue
                    variables["token"] = token
                owner_notice = row["template"] == "conversation" and "early_owner_request" in variables
                if owner_notice:
                    rid = variables["early_owner_request"]
                    if row["identity"] != "contact" or row["deduplication_key"] != f"early:{rid}:owner":
                        self._cancel_account(row["id"], now, "invalid_owner_notice")
                        continue
                    contact = self.early_links("early_owner", rid, recipient=row["recipient_email"])
                    if not contact:
                        self._cancel_account(row["id"], now, "early_request_inactive")
                        continue
                    variables.update(contact)
                    reply_to = contact["applicant_email"]
                if str(row["template"]).startswith("early_"):
                    links = self.early_links(row["template"], variables["request"], mail_key=row["deduplication_key"])
                    if not links:
                        self._cancel_account(row["id"], now, "early_request_inactive")
                        continue
                    variables.update(links)
                if str(row["template"]) == "invoice_delivery":
                    variables.setdefault(
                        "display_name",
                        str(variables.get("customer_name") or "Coresome customer"),
                    )
                rendered = _render_template(
                    str(row["template"]),
                    variables,
                    base_url=base_url,
                )
                auto_submitted = (
                    None
                    if str(row["template"]) in MANUAL_CONVERSATION_TEMPLATES and not owner_notice
                    else "auto-replied"
                    if str(row["template"]) in AUTO_REPLY_TEMPLATES
                    else "auto-generated"
                )
                attachments = json.loads(row["attachments_json"] or "[]")
                binary_attachments: list[tuple[bytes, str, str]] = []
                file_attachments: list[dict[str, Any]] = []
                for attachment in attachments:
                    if not isinstance(attachment, dict):
                        continue
                    if attachment.get("kind") == "invoice_pdf":
                        invoice_id = str(attachment.get("invoice_id") or "")
                        if not invoice_id:
                            raise ValueError("invoice attachment lacks an invoice id")
                        from .invoicing import InvoiceProcessor

                        processor = self._invoice_processor or InvoiceProcessor(
                            self.database, self.commercial_config, clock=self.clock
                        )
                        pdf, _digest = processor.download_pdf(invoice_id)
                        filename = str(
                            attachment.get("filename")
                            or f"{variables.get('invoice_number') or invoice_id}.pdf"
                        )
                        binary_attachments.append(
                            (pdf, "application/pdf", filename)
                        )
                    else:
                        file_attachments.append(attachment)
                headers = json.loads(row["headers_json"] or "{}")
                message = self._message(
                    smtp,
                    str(row["recipient_email"]),
                    rendered,
                    from_name=(
                        "Coresome Founder Notifications"
                        if str(row["delivery_kind"] or "") == "founder"
                        else "Coresome Billing"
                        if str(row["template"]) == "invoice_delivery"
                        or str(row["identity"]) == "billing"
                        else None
                    ),
                    reply_to=reply_to,
                    in_reply_to=str(row["in_reply_to"] or "") or None,
                    references_header=str(row["references_header"] or "") or None,
                    message_id=str(row["message_id"] or "") or None,
                    auto_submitted=auto_submitted,
                    headers=headers,
                    attachments=file_attachments,
                    binary_attachments=binary_attachments,
                )
                transport.send(message)
            except Exception as error:
                label = _safe_error_text(error, smtp.password)
                if isinstance(error, smtplib.SMTPServerDisconnected) or isinstance(
                    error, TimeoutError
                ) or (
                    isinstance(error, OSError)
                    and not isinstance(error, smtplib.SMTPException)
                ):
                    self._uncertain_account(row, label, now)
                else:
                    self._fail_account(
                        row,
                        label,
                        now,
                        permanent=(
                            str(row["delivery_kind"] or "") == "founder"
                            and _permanent_smtp_failure(error)
                        ),
                    )
                continue
            message_id = str(message.get("Message-ID") or "")
            self._sent_account(row, message_id, now)
            self._record_event(
                identity=identity,
                direction="OUTBOUND",
                event_type="TRANSACTIONAL_DELIVERY",
                status="ACCEPTED",
                correlation_id=str(row["id"]),
                message_id=message_id,
                detail={"template": str(row["template"])},
                now=now,
            )
            result["account_sent"] += 1

        billing_rows = self._claim(
            "billing_notification_events",
            ("PENDING_EMAIL_CREDENTIALS", "QUEUED", "FAILED"),
            now,
            limit,
            available,
        )
        result["billing_processed"] = len(billing_rows)
        for row in billing_rows:
            identity = (
                "billing"
                if str(row["kind"]) in {"LOW_BALANCE", "BALANCE_EXHAUSTED"}
                else str(row["identity"] or "billing")
            )
            smtp = self._identity_smtp_config(identity, require_enabled=True)
            if smtp is None:
                self._requeue_billing(row["id"], now)
                continue
            try:
                recipient = self._billing_recipient(row["user_id"])
                display_name = self._billing_display_name(row["user_id"])
            except Exception as error:
                label = _safe_error_text(error, smtp.password)
                if isinstance(error, (smtplib.SMTPServerDisconnected, TimeoutError, OSError)):
                    self._uncertain_billing(row, label, now)
                else:
                    self._fail_billing(row, label, now)
                continue
            if self._suppress_test_recipient(recipient):
                self._defer_billing_test_recipient(row, now)
                continue
            transport = self._transport_override or SMTPTransport(smtp)
            try:
                payload = json.loads(row["payload_json"] or "{}")
                binary_attachments: list[tuple[bytes, str, str]] = []
                if str(row["kind"]) == "INVOICE_ISSUED":
                    invoice_id = str(payload.get("invoice_id") or "")
                    if not invoice_id:
                        raise ValueError("invoice notification lacks an invoice id")
                    from .invoicing import InvoiceProcessor

                    processor = self._invoice_processor or InvoiceProcessor(
                        self.database, self.commercial_config, clock=self.clock
                    )
                    pdf, _digest = processor.download_pdf(invoice_id)
                    number = _safe_text(payload.get("number") or invoice_id, 100)
                    number = re.sub(r"[^A-Za-z0-9._-]+", "_", number) or invoice_id
                    binary_attachments.append(
                        (pdf, "application/pdf", f"Coresome-{number}.pdf")
                    )
                rendered = _render_billing(
                    row["kind"],
                    payload,
                    display_name=display_name,
                    base_url=base_url,
                )
                message = self._message(
                    smtp,
                    recipient,
                    rendered,
                    from_name=(
                        "Coresome Billing" if identity == "billing" else None
                    ),
                    reply_to=_default_reply_to(identity),
                    binary_attachments=binary_attachments,
                )
                transport.send(message)
            except Exception as error:
                self._fail_billing(
                    row, _safe_error_text(error, smtp.password), now
                )
                continue
            message_id = str(message.get("Message-ID") or "")
            self._sent_billing(row, message_id, now)
            self._record_event(
                identity=identity,
                direction="OUTBOUND",
                event_type="BILLING_DELIVERY",
                status="ACCEPTED",
                correlation_id=str(row["id"]),
                message_id=message_id,
                detail={"kind": str(row["kind"])},
                now=now,
            )
            result["billing_sent"] += 1
        return result

    def _pending_counts(self) -> dict[str, Any]:
        connection = self.database.connect()
        try:
            account = connection.execute(
                "SELECT count(*) FROM transactional_email_outbox WHERE status IN ('PENDING_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            billing = connection.execute(
                "SELECT count(*) FROM billing_notification_events WHERE status IN ('PENDING_EMAIL_CREDENTIALS','QUEUED','FAILED')"
            ).fetchone()[0]
            return {
                "account_processed": 0,
                "account_sent": 0,
                "billing_processed": 0,
                "billing_sent": 0,
                "pending_account": int(account),
                "pending_billing": int(billing),
            }
        finally:
            connection.close()

    def _billing_recipient(self, user_id: str) -> str:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT email FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise ValueError("billing notification user not found")
            return str(row["email"])
        finally:
            connection.close()

    def _billing_display_name(self, user_id: str) -> str:
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT display_name FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            return str(
                row["display_name"] if row is not None else "Coresome customer"
            )
        finally:
            connection.close()

    def _sent_account(self, row: Any, message_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE transactional_email_outbox
                    SET status='SENT', variables_json='{}',
                        attempt_count=attempt_count+1, locked_until=NULL,
                        last_error=NULL, message_id=?, updated_at=?, sent_at=?
                    WHERE id=? AND status='SENDING'
                    """,
                    (message_id[:300], now, now, row["id"]),
                )
        finally:
            connection.close()

    def _requeue_account(self, row_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE transactional_email_outbox SET status='PENDING_CREDENTIALS', locked_until=NULL, updated_at=? WHERE id=? AND status='SENDING'",
                    (now, row_id),
                )
        finally:
            connection.close()

    def _cancel_account(self, row_id: str, now: float, reason: str) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE transactional_email_outbox
                    SET status='CANCELLED', last_error=?, locked_until=NULL,
                        next_attempt_at=NULL, updated_at=?
                    WHERE id=? AND status='SENDING'
                    """,
                    (_safe_text(reason, 240), now, row_id),
                )
        finally:
            connection.close()

    def _fail_account(
        self, row: Any, error: str, now: float, *, permanent: bool = False
    ) -> None:
        attempt = int(row["attempt_count"]) + 1
        base = max(30, int(self.config.get("retry_base_seconds", 120)))
        maximum = max(base, int(self.config.get("retry_max_seconds", 21600)))
        delay = min(maximum, base * (2 ** min(attempt - 1, 10)))
        error_text = _safe_text(
            ("PERMANENT_FAILURE: " if permanent else "") + error, 400
        )
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE transactional_email_outbox
                    SET status='FAILED', attempt_count=?, locked_until=NULL,
                        next_attempt_at=?, last_error=?, updated_at=?
                    WHERE id=? AND status='SENDING'
                    """,
                    (
                        attempt,
                        None if permanent else now + delay,
                        error_text,
                        now,
                        row["id"],
                    ),
                )
        finally:
            connection.close()
        self._record_event(
            identity=str(row["identity"] or "noreply"),
            direction="OUTBOUND",
            event_type="TRANSACTIONAL_DELIVERY",
            status="FAILED",
            correlation_id=str(row["id"]),
            message_id=str(row["message_id"] or "") or None,
            detail={"template": str(row["template"]), "error": _safe_text(error, 180)},
            now=now,
        )

    def _uncertain_account(self, row: Any, error: str, now: float) -> None:
        """Stop automatic retries when SMTP may already have accepted the message."""
        message = "DELIVERY_UNCERTAIN: " + _safe_text(error, 330)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE transactional_email_outbox
                    SET status='DELIVERY_UNCERTAIN', attempt_count=attempt_count+1,
                        locked_until=NULL, next_attempt_at=NULL,
                        last_error=?, updated_at=?
                    WHERE id=? AND status='SENDING'
                    """,
                    (_safe_text(message, 400), now, row["id"]),
                )
        finally:
            connection.close()
        self._record_event(
            identity=str(row["identity"] or "billing"),
            direction="OUTBOUND",
            event_type="TRANSACTIONAL_DELIVERY",
            status="UNCERTAIN",
            correlation_id=str(row["id"]),
            message_id=str(row["message_id"] or "") or None,
            detail={
                "template": str(row["template"]),
                "error": _safe_text(error, 180),
                "automatic_retry_suppressed": True,
            },
            now=now,
        )

    def _sent_billing(self, row: Any, message_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE billing_notification_events
                    SET status='SENT', attempt_count=attempt_count+1,
                        locked_until=NULL, last_error=NULL, message_id=?,
                        sent_at=?, updated_at=?
                    WHERE id=? AND status='QUEUED'
                    """,
                    (message_id[:300], now, now, row["id"]),
                )
        finally:
            connection.close()

    def _requeue_billing(self, row_id: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE billing_notification_events SET status='PENDING_EMAIL_CREDENTIALS', locked_until=NULL, updated_at=? WHERE id=?",
                    (now, row_id),
                )
        finally:
            connection.close()

    def _defer_billing_test_recipient(self, row: Any, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE billing_notification_events
                    SET status='CANCELLED', attempt_count=attempt_count+1,
                        locked_until=NULL, next_attempt_at=NULL,
                        last_error='recipient_domain_suppressed', updated_at=?
                    WHERE id=? AND status='QUEUED'
                    """,
                    (now, row["id"]),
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
                    """
                    UPDATE billing_notification_events
                    SET status='FAILED', attempt_count=?, locked_until=NULL,
                        next_attempt_at=?, last_error=?, updated_at=?
                    WHERE id=? AND status='QUEUED'
                    """,
                    (attempt, now + delay, _safe_text(error, 400), now, row["id"]),
                )
        finally:
            connection.close()
        self._record_event(
            identity=str(row["identity"] or "billing"),
            direction="OUTBOUND",
            event_type="BILLING_DELIVERY",
            status="FAILED",
            correlation_id=str(row["id"]),
            message_id=str(row["message_id"] or "") or None,
            detail={"kind": str(row["kind"]), "error": _safe_text(error, 180)},
            now=now,
        )

    def _uncertain_billing(self, row: Any, error: str, now: float) -> None:
        message = "DELIVERY_UNCERTAIN: " + _safe_text(error, 330)
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE billing_notification_events
                    SET status='FAILED', attempt_count=attempt_count+1,
                        locked_until=NULL, next_attempt_at=NULL,
                        last_error=?, updated_at=?
                    WHERE id=? AND status='QUEUED'
                    """,
                    (_safe_text(message, 400), now, row["id"]),
                )
        finally:
            connection.close()
        self._record_event(
            identity=str(row["identity"] or "billing"),
            direction="OUTBOUND",
            event_type="BILLING_DELIVERY",
            status="UNCERTAIN",
            correlation_id=str(row["id"]),
            message_id=str(row["message_id"] or "") or None,
            detail={
                "kind": str(row["kind"]),
                "error": _safe_text(error, 180),
                "automatic_retry_suppressed": True,
            },
            now=now,
        )

    def _record_event(
        self,
        *,
        identity: str,
        direction: str,
        event_type: str,
        status: str,
        correlation_id: str | None,
        message_id: str | None,
        detail: dict[str, Any],
        now: float,
    ) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO email_delivery_events(
                        id, identity, direction, event_type, status,
                        correlation_id, message_id, detail_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"evt-{uuid.uuid4()}",
                        identity,
                        direction,
                        _safe_text(event_type, 80),
                        _safe_text(status, 60),
                        _safe_text(correlation_id, 160) or None,
                        _safe_text(message_id, 300) or None,
                        json.dumps(
                            {
                                str(key)[:80]: _safe_text(value, 300)
                                for key, value in (detail or {}).items()
                            },
                            sort_keys=True,
                        ),
                        now,
                    ),
                )
                # Keep the sanitized operational log bounded.
                tail = (
                    "LIMIT -1 OFFSET 5000"
                    if self.database.backend == "sqlite"
                    else "OFFSET 5000"
                )
                connection.execute(
                    f"""
                    DELETE FROM email_delivery_events
                    WHERE id IN (
                        SELECT id FROM email_delivery_events
                        ORDER BY created_at DESC, id DESC {tail}
                    )
                    """
                )
        finally:
            connection.close()

    def _update_health(
        self,
        identity: str,
        *,
        smtp_status: str | None = None,
        imap_status: str | None = None,
        smtp_success: bool | None = None,
        imap_success: bool | None = None,
        smtp_error: str | None = None,
        imap_error: str | None = None,
        test_status: str | None = None,
        test_error: str | None = None,
        now: float,
    ) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT OR IGNORE INTO email_identity_health(
                        identity, address, provider, smtp_status, imap_status, updated_at
                    ) VALUES (?, ?, 'purelymail', ?, ?, ?)
                    """,
                    (
                        identity,
                        IDENTITY_ADDRESSES[identity],
                        smtp_status or "PENDING_CREDENTIALS",
                        imap_status or ("NOT_APPLICABLE" if identity not in IMAP_IDENTITIES else "PENDING_CREDENTIALS"),
                        now,
                    ),
                )
                updates = ["updated_at = ?"]
                params: list[Any] = [now]
                if smtp_status is not None:
                    updates += ["smtp_status = ?", "smtp_last_checked_at = ?"]
                    params += [smtp_status, now]
                    if smtp_success:
                        updates.append("smtp_last_success_at = ?")
                        params.append(now)
                    updates.append("smtp_last_error = ?")
                    params.append(_safe_text(smtp_error, 240) or None)
                if imap_status is not None:
                    updates += ["imap_status = ?", "imap_last_checked_at = ?"]
                    params += [imap_status, now]
                    if imap_success:
                        updates.append("imap_last_success_at = ?")
                        params.append(now)
                    updates.append("imap_last_error = ?")
                    params.append(_safe_text(imap_error, 240) or None)
                if test_status is not None:
                    updates += ["last_test_at = ?", "last_test_status = ?", "last_test_error = ?"]
                    params += [now, test_status, _safe_text(test_error, 240) or None]
                params.append(identity)
                connection.execute(
                    f"UPDATE email_identity_health SET {', '.join(updates)} WHERE identity = ?",
                    params,
                )
        finally:
            connection.close()

    def probe_identity(self, identity: str, *, now: float | None = None) -> dict[str, Any]:
        now = self._now() if now is None else float(now)
        if identity not in IDENTITY_NAMES:
            raise ValueError("unsupported email identity")
        result: dict[str, Any] = {
            "identity": identity,
            "address": IDENTITY_ADDRESSES[identity],
            "smtp": "PENDING_CREDENTIALS",
            "imap": "NOT_APPLICABLE" if identity not in IMAP_IDENTITIES else "PENDING_CREDENTIALS",
        }
        smtp: SMTPConfig | None = None
        imap: Any | None = None
        smtp_error: str | None = None
        imap_error: str | None = None
        try:
            smtp = self.identities.smtp_config(identity)
            if smtp is None:
                smtp_error = "credentials_pending"
                result["smtp"] = "PENDING_CREDENTIALS"
            else:
                verify_smtp_connection(smtp)
                result["smtp"] = "AUTHENTICATED"
        except Exception as error:
            smtp_error = _error_label(error)
            result["smtp"] = smtp_error
        if identity in IMAP_IDENTITIES:
            try:
                imap = self.identities.imap_config(identity)
                if imap is None:
                    imap_error = "credentials_pending"
                    result["imap"] = "PENDING_CREDENTIALS"
                else:
                    verify_imap_connection(imap)
                    result["imap"] = "READY"
            except Exception as error:
                imap_error = _error_label(error)
                result["imap"] = imap_error
        self._update_health(
            identity,
            smtp_status=str(result["smtp"]),
            imap_status=str(result["imap"]),
            smtp_success=result["smtp"] == "AUTHENTICATED",
            imap_success=result["imap"] == "READY",
            smtp_error=smtp_error,
            imap_error=imap_error,
            now=now,
        )
        self._record_event(
            identity=identity,
            direction="OUTBOUND",
            event_type="PROVIDER_PROBE",
            status=(
                "AUTHENTICATED"
                if result["smtp"] == "AUTHENTICATED"
                else "FAILED"
            ),
            correlation_id=None,
            message_id=None,
            detail={"smtp": result["smtp"], "imap": result["imap"]},
            now=now,
        )
        return result

    def probe_all(self, *, now: float | None = None) -> list[dict[str, Any]]:
        return [
            self.probe_identity(identity, now=now)
            for identity in TRANSACTIONAL_IDENTITY_NAMES
        ]

    def send_test(self, identity: str, *, now: float | None = None) -> dict[str, Any]:
        now = self._now() if now is None else float(now)
        if identity not in IDENTITY_NAMES:
            raise ValueError("unsupported email identity")
        started = time.monotonic()
        result: dict[str, Any] = {
            "identity": identity,
            "address": IDENTITY_ADDRESSES[identity],
            "recipient": TEST_RECIPIENT,
            "status": "FAILED",
            "latency_ms": None,
            "error": None,
        }
        try:
            smtp = self.identities.smtp_config(identity)
        except Exception as error:
            smtp = None
            result["status"] = "INVALID_CONFIGURATION"
            result["error"] = _error_label(error)
        if smtp is None:
            result["status"] = "PENDING_CREDENTIALS"
            self._update_health(
                identity,
                smtp_status="PENDING_CREDENTIALS",
                test_status="PENDING_CREDENTIALS",
                test_error="credentials_pending",
                now=now,
            )
            return result
        try:
            rendered = _render_template(
                "conversation",
                {
                    "display_name": "Coresome operator",
                    "subject": f"Coresome {identity}@coresome.eu SMTP verification",
                    "body_text": (
                        f"This is a controlled SMTP verification for {IDENTITY_ADDRESSES[identity]}. "
                        "No customer data or financial transaction is involved."
                    ),
                },
                base_url=str(self.config.get("public_base_url") or "https://coresome.eu"),
            )
            message = self._message(
                smtp,
                TEST_RECIPIENT,
                rendered,
                reply_to=IDENTITY_ADDRESSES[identity],
                auto_submitted="auto-generated",
                headers={"X-Coresome-Event": "smtp-verification"},
            )
            (self._transport_override or SMTPTransport(smtp)).send(message)
            latency_ms = round((time.monotonic() - started) * 1000, 2)
            result.update(
                {
                    "status": "ACCEPTED",
                    "latency_ms": latency_ms,
                    "message_id": str(message.get("Message-ID") or ""),
                }
            )
            self._update_health(
                identity,
                smtp_status="READY",
                smtp_success=True,
                smtp_error=None,
                test_status="ACCEPTED",
                test_error=None,
                now=now,
            )
            self._record_event(
                identity=identity,
                direction="OUTBOUND",
                event_type="SMTP_TEST",
                status="ACCEPTED",
                correlation_id=f"test-{uuid.uuid4()}",
                message_id=result["message_id"],
                detail={"latency_ms": latency_ms},
                now=now,
            )
        except Exception as error:
            label = _error_label(error)
            result["status"] = "FAILED"
            result["error"] = label
            self._update_health(
                identity,
                smtp_status="FAILED",
                smtp_success=False,
                smtp_error=label,
                test_status="FAILED",
                test_error=label,
                now=now,
            )
            self._record_event(
                identity=identity,
                direction="OUTBOUND",
                event_type="SMTP_TEST",
                status="FAILED",
                correlation_id=f"test-{uuid.uuid4()}",
                message_id=None,
                detail={"error": label},
                now=now,
            )
        return result

    def admin_status(
        self, *, remote_alerting: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        payload = self.public_status(remote_alerting=remote_alerting)
        connection = self.database.connect()
        try:
            failed: list[dict[str, Any]] = []
            for source, sql in (
                (
                    "transactional",
                    """
                    SELECT id, identity, recipient_email, template, subject, status,
                           attempt_count, last_error, updated_at
                    FROM transactional_email_outbox
                    WHERE status IN ('FAILED','PENDING_CREDENTIALS')
                    ORDER BY updated_at DESC LIMIT 20
                    """,
                ),
                (
                    "billing",
                    """
                    SELECT id, identity, kind AS template, payload_json, status,
                           attempt_count, last_error, updated_at, user_id
                    FROM billing_notification_events
                    WHERE status IN ('FAILED','PENDING_EMAIL_CREDENTIALS')
                    ORDER BY updated_at DESC LIMIT 20
                    """,
                ),
            ):
                rows = connection.execute(sql).fetchall()
                for row in rows:
                    item = dict(row)
                    item["source"] = source
                    item["id"] = str(item.get("id") or "")
                    item["identity"] = str(item.get("identity") or ("billing" if source == "billing" else "noreply"))
                    item["error"] = _safe_text(item.pop("last_error", ""), 240) or None
                    item["updated_at"] = item.get("updated_at")
                    item.pop("payload_json", None)
                    item["recipient"] = (
                        _mask_email(str(item.get("recipient_email") or ""))
                        if item.get("recipient_email")
                        else None
                    )
                    item.pop("recipient_email", None)
                    failed.append(item)
            events = [
                {
                    "id": row["id"],
                    "identity": row["identity"],
                    "direction": row["direction"],
                    "event_type": row["event_type"],
                    "status": row["status"],
                    "message_id": row["message_id"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                    "created_at": row["created_at"],
                }
                for row in connection.execute(
                    "SELECT * FROM email_delivery_events ORDER BY created_at DESC LIMIT 60"
                ).fetchall()
            ]
            mailboxes = {
                str(row["identity"]): dict(row)
                for row in connection.execute(
                    "SELECT * FROM email_mailbox_state ORDER BY identity"
                ).fetchall()
            }
        finally:
            connection.close()
        failed.sort(key=lambda item: float(item.get("updated_at") or 0), reverse=True)
        payload.update(
            {
                "failed_messages": failed[:30],
                "events": events,
                "mailboxes": mailboxes,
                "test_recipient": TEST_RECIPIENT,
            }
        )
        return payload

    def retry_failed(self, *, source: str, message_id: str, now: float | None = None) -> dict[str, Any]:
        now = self._now() if now is None else float(now)
        if source == "transactional":
            table = "transactional_email_outbox"
            sql = """
                UPDATE transactional_email_outbox
                SET status='QUEUED', next_attempt_at=?, locked_until=NULL, updated_at=?
                WHERE id=? AND status IN ('FAILED','PENDING_CREDENTIALS')
            """
        elif source == "billing":
            table = "billing_notification_events"
            sql = """
                UPDATE billing_notification_events
                SET status='QUEUED', next_attempt_at=?, locked_until=NULL, updated_at=?
                WHERE id=? AND status IN ('FAILED','PENDING_EMAIL_CREDENTIALS')
            """
        else:
            raise ValueError("unsupported outbox source")
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                updated = connection.execute(sql, (now, now, message_id))
            return {"source": source, "id": message_id, "retried": bool(updated.rowcount)}
        finally:
            connection.close()

    def refresh_health(self, *, max_age_s: int = 300, now: float | None = None) -> list[dict[str, Any]]:
        now = self._now() if now is None else float(now)
        rows = self._identity_health_rows()
        refreshed: list[dict[str, Any]] = []
        for identity in TRANSACTIONAL_IDENTITY_NAMES:
            row = rows.get(identity) or {}
            smtp_checked = float(row.get("smtp_last_checked_at") or 0)
            imap_checked = float(row.get("imap_last_checked_at") or 0)
            smtp_fresh = now - smtp_checked < max_age_s
            imap_fresh = (
                identity not in IMAP_IDENTITIES
                or now - imap_checked < max_age_s
            )
            if smtp_fresh and imap_fresh:
                continue
            refreshed.append(self.probe_identity(identity, now=now))
        return refreshed
