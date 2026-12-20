from __future__ import annotations

import email
import hashlib
import html
import imaplib
import json
import os
import re
import ssl
import time
import uuid
from email import policy
from email.errors import MessageParseError
from email.parser import BytesParser
from email.utils import getaddresses, make_msgid, parseaddr
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from .email_identities import IDENTITY_ADDRESSES
from .email_delivery import TEST_RECIPIENT, _error_label, _safe_text
from .security import normalize_email, token_hash, ValidationError


MAILBOX_IDENTITIES = ("support", "contact")
PROVIDER_NOISE_DOMAINS = frozenset({"purelymail.com"})
AUTOMATED_SENDER_LOCAL_PARTS = frozenset({
    "auth-results",
    "do-not-reply",
    "mailer-daemon",
    "no-reply",
    "noreply",
    "postmaster",
})
UNSET = object()
SUPPORT_CATEGORIES = {
    "technical_issue",
    "deployment_issue",
    "billing",
    "account_security",
    "general_inquiry",
}
BLOCKED_ATTACHMENT_EXTENSIONS = {
    ".exe",
    ".bat",
    ".cmd",
    ".com",
    ".scr",
    ".ps1",
    ".vbs",
    ".js",
    ".jar",
    ".msi",
    ".lnk",
    ".reg",
    ".dll",
    ".so",
    ".app",
    ".appimage",
    ".desktop",
    ".pif",
}


class EmailInboxError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.message = message


class _SafeHtmlText(HTMLParser):
    def __init__(self, limit: int = 40_000) -> None:
        super().__init__(convert_charrefs=True)
        self.limit = limit
        self.skip_depth = 0
        self.parts: list[str] = []
        self.length = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.casefold()
        if name in {"script", "style", "head", "title", "noscript", "template"}:
            self.skip_depth += 1
            return
        if self.skip_depth == 0 and name in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._append("\n")

    def handle_endtag(self, tag: str) -> None:
        name = tag.casefold()
        if name in {"script", "style", "head", "title", "noscript", "template"}:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth == 0 and name in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth == 0:
            self._append(data)

    def _append(self, value: str) -> None:
        if self.length >= self.limit:
            return
        chunk = value[: self.limit - self.length]
        self.parts.append(chunk)
        self.length += len(chunk)

    def text(self) -> str:
        value = "".join(self.parts).replace("\r\n", "\n").replace("\r", "\n")
        value = re.sub(r"[ \t]+", " ", value)
        value = re.sub(r"\n{3,}", "\n\n", value)
        return value.strip()[: self.limit]


def sanitize_html_to_text(value: str, *, limit: int = 40_000) -> str:
    parser = _SafeHtmlText(limit=limit)
    try:
        parser.feed(value)
        parser.close()
    except Exception:
        return ""
    return parser.text()


def normalize_subject(value: object) -> str:
    subject = _safe_text(value, 500)
    previous = None
    while previous != subject:
        previous = subject
        subject = re.sub(r"^\s*(re|fw|fwd)\s*:\s*", "", subject, flags=re.IGNORECASE)
    subject = re.sub(r"^\s*\[[^\]]{1,80}\]\s*", "", subject)
    subject = re.sub(r"\s+", " ", subject).strip()
    return subject.casefold()[:300] or "no subject"


def _message_ids(value: str | None) -> list[str]:
    if not value:
        return []
    return [
        item.strip().lower()
        for item in re.findall(r"<[^<>\r\n]{1,300}>", value)
        if item.strip()
    ]


def _references_header(chain: list[str], message_id: str | None) -> str | None:
    values: list[str] = []
    for item in [*chain, message_id or ""]:
        clean = item.strip()
        if clean and clean not in values:
            values.append(clean)
    if not values:
        return None
    value = " ".join(values[-20:])
    return value[:2000]


def _safe_filename(value: str, fallback: str = "attachment.bin") -> str:
    name = Path(value.replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "_", name)
    name = re.sub(r"[^A-Za-z0-9._() -]+", "_", name).strip(" .")
    if not name:
        name = fallback
    return name[:160]


def _infer_support_category(subject: str, body: str) -> str:
    text = f"{subject} {body}".casefold()
    if any(word in text for word in ("invoice", "billing", "payment", "refund", "credit")):
        return "billing"
    if any(word in text for word in ("password", "login", "security", "hacked", "suspended")):
        return "account_security"
    if any(word in text for word in ("deploy", "start", "stop", "instance", "gpu", "container")):
        return "deployment_issue"
    if any(word in text for word in ("error", "failed", "crash", "bug")):
        return "technical_issue"
    return "general_inquiry"


def _extract_email_parts(
    message: Any,
    *,
    max_inbound_bytes: int,
    max_attachment_bytes: int,
    max_attachments: int,
) -> tuple[str, bool, list[dict[str, Any]], int]:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[dict[str, Any]] = []
    skipped = 0
    total_attachment_bytes = 0
    for part in message.walk():
        if part.is_multipart():
            continue
        content_type = str(part.get_content_type() or "application/octet-stream").lower()
        disposition = part.get_content_disposition()
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        if disposition == "attachment" or filename:
            safe_name = _safe_filename(str(filename or "attachment.bin"))
            extension = Path(safe_name).suffix.casefold()
            if (
                not payload
                or len(attachments) >= max_attachments
                or len(payload) > max_attachment_bytes
                or total_attachment_bytes + len(payload) > max_inbound_bytes
                or extension in BLOCKED_ATTACHMENT_EXTENSIONS
            ):
                skipped += 1
                continue
            attachments.append(
                {
                    "filename": safe_name,
                    "content_type": content_type[:120],
                    "data": payload,
                    "size_bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            )
            total_attachment_bytes += len(payload)
            continue
        if payload is None:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, "replace")
        except LookupError:
            text = payload.decode("utf-8", "replace")
        if content_type == "text/plain":
            plain_parts.append(text)
        elif content_type == "text/html":
            html_parts.append(text)
    plain = "\n".join(plain_parts).strip()
    sanitized_html = False
    if not plain and html_parts:
        plain = sanitize_html_to_text("\n".join(html_parts))
        sanitized_html = True
    return plain[:50_000], sanitized_html, attachments, skipped


def _fetch_payload(data: Any) -> bytes | None:
    if isinstance(data, list):
        for item in data:
            if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                return item[1]
            if isinstance(item, bytes) and b"\n" in item and b":" in item:
                return item
    return None


class EmailInboxService:
    def __init__(
        self,
        database: Any,
        transactional_email: Any,
        config: dict[str, Any],
        *,
        imap_factory: Callable[[Any], Any] | None = None,
        clock: Any | None = None,
    ) -> None:
        self.database = database
        self.transactional = transactional_email
        self.config = config["email_delivery"]
        self.clock = clock or time.time
        self.imap_factory = imap_factory or self._default_imap_factory
        self.attachment_dir = Path(
            str(self.config.get("attachment_dir") or "/var/lib/coresome-commercial/email-attachments")
        )

    def _now(self) -> float:
        return float(self.clock())

    @staticmethod
    def _default_imap_factory(config: Any) -> Any:
        return imaplib.IMAP4_SSL(
            config.host,
            config.port,
            ssl_context=ssl.create_default_context(),
            timeout=config.timeout_s,
        )

    def _connection(self) -> Any:
        return self.database.connect()

    def _record_event(
        self,
        *,
        identity: str,
        direction: str,
        event_type: str,
        status: str,
        detail: dict[str, Any],
        now: float,
        message_id: str | None = None,
    ) -> None:
        self.transactional._record_event(
            identity=identity,
            direction=direction,
            event_type=event_type,
            status=status,
            correlation_id=None,
            message_id=message_id,
            detail=detail,
            now=now,
        )

    def _rate_limit(
        self,
        connection: Any,
        *,
        key: str,
        limit: int,
        window_s: int,
        now: float,
    ) -> None:
        row = connection.execute(
            "SELECT * FROM support_rate_limits WHERE key = ?", (key,)
        ).fetchone()
        if row is not None and row["blocked_until"] is not None and float(row["blocked_until"]) > now:
            raise EmailInboxError(429, "RATE_LIMITED", "Please wait before sending another enquiry.")
        if row is None or float(row["window_started_at"]) + window_s <= now:
            if row is None:
                connection.execute(
                    "INSERT INTO support_rate_limits(key, attempts, window_started_at, blocked_until) VALUES (?, 1, ?, NULL)",
                    (key, now),
                )
            else:
                connection.execute(
                    "UPDATE support_rate_limits SET attempts = 1, window_started_at = ?, blocked_until = NULL WHERE key = ?",
                    (now, key),
                )
            return
        if int(row["attempts"]) >= limit:
            raise EmailInboxError(429, "RATE_LIMITED", "Please wait before sending another enquiry.")
        connection.execute(
            "UPDATE support_rate_limits SET attempts = attempts + 1 WHERE key = ?",
            (key,),
        )

    def _save_attachments(
        self,
        raw_attachments: list[dict[str, Any]],
        *,
        identity: str,
        now: float,
    ) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        if not raw_attachments:
            return saved
        self.attachment_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(self.attachment_dir, 0o700)
        for item in raw_attachments:
            attachment_id = f"att-{uuid.uuid4()}"
            destination = self.attachment_dir / attachment_id
            descriptor = os.open(
                destination,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
                0o600,
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(item["data"])
                    stream.flush()
                    os.fsync(stream.fileno())
            except Exception:
                try:
                    destination.unlink()
                except OSError:
                    pass
                raise
            os.chmod(destination, 0o600)
            saved.append(
                {
                    "id": attachment_id,
                    "identity": identity,
                    "filename": item["filename"],
                    "content_type": item["content_type"],
                    "size_bytes": item["size_bytes"],
                    "sha256": item["sha256"],
                    "storage_path": str(destination),
                    "created_at": now,
                }
            )
        return saved

    def _cleanup_saved_attachments(self, saved: list[dict[str, Any]]) -> None:
        for item in saved:
            try:
                Path(str(item["storage_path"])).unlink()
            except OSError:
                pass

    @staticmethod
    def _public_attachments(saved: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "id": item["id"],
                "filename": item["filename"],
                "content_type": item["content_type"],
                "size_bytes": item["size_bytes"],
                "sha256": item["sha256"],
            }
            for item in saved
        ]

    def _insert_attachments(
        self,
        connection: Any,
        saved: list[dict[str, Any]],
        *,
        thread_id: str,
        email_message_id: str,
    ) -> None:
        for item in saved:
            connection.execute(
                """
                INSERT INTO email_attachments(
                    id, identity, thread_id, email_message_id, filename,
                    content_type, size_bytes, sha256, storage_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["identity"],
                    thread_id,
                    email_message_id,
                    item["filename"],
                    item["content_type"],
                    item["size_bytes"],
                    item["sha256"],
                    item["storage_path"],
                    item["created_at"],
                ),
            )

    @staticmethod
    def _find_thread(
        connection: Any,
        *,
        identity: str,
        from_email: str,
        subject_key: str,
        references: list[str],
    ) -> Any | None:
        for message_id in reversed(references):
            row = connection.execute(
                """
                SELECT t.* FROM email_messages m
                JOIN email_threads t ON t.id = m.thread_id
                WHERE m.identity = ? AND m.message_id = ?
                ORDER BY m.created_at DESC LIMIT 1
                """,
                (identity, message_id),
            ).fetchone()
            if row is not None:
                return row
        return connection.execute(
            """
            SELECT * FROM email_threads
            WHERE identity = ? AND external_email = ? AND normalized_subject = ?
            ORDER BY updated_at DESC LIMIT 1
            """,
            (identity, from_email, subject_key),
        ).fetchone()

    def _create_thread(
        self,
        connection: Any,
        *,
        identity: str,
        external_email: str,
        subject_key: str,
        now: float,
    ) -> str:
        thread_id = f"thr-{uuid.uuid4()}"
        connection.execute(
            """
            INSERT INTO email_threads(
                id, identity, external_email, normalized_subject, status,
                created_at, updated_at, last_message_at
            ) VALUES (?, ?, ?, ?, 'OPEN', ?, ?, ?)
            """,
            (thread_id, identity, external_email, subject_key, now, now, now),
        )
        return thread_id

    def _queue_outbound(
        self,
        connection: Any,
        *,
        thread_id: str,
        identity: str,
        recipient: str,
        subject: str,
        body_text: str,
        template: str,
        variables: dict[str, Any],
        deduplication_key: str,
        in_reply_to: str | None,
        references_header: str | None,
        now: float,
        user_id: str | None = None,
        reply_to: str | None = None,
    ) -> str | None:
        message_id = make_msgid(domain="coresome.eu")
        queued = self.transactional.queue_conversation_email(
            connection,
            user_id=user_id,
            recipient_email=recipient,
            identity=identity,
            template=template,
            variables=variables,
            deduplication_key=deduplication_key,
            now=now,
            reply_to=reply_to or IDENTITY_ADDRESSES[identity],
            in_reply_to=in_reply_to,
            references_header=references_header,
            message_id=message_id,
            headers={"X-Coresome-Thread": thread_id},
            delivery_kind=identity,
        )
        if not queued:
            return None
        connection.execute(
            """
            INSERT OR IGNORE INTO email_messages(
                id, thread_id, identity, direction, dedupe_key, message_id,
                in_reply_to, references_header, from_address, to_json,
                cc_json, subject, body_text, sanitized_html,
                attachments_json, content_sha256, received_at, created_at
            ) VALUES (?, ?, ?, 'OUTBOUND', ?, ?, ?, ?, ?, ?, '[]', ?, ?, 0, '[]', ?, NULL, ?)
            """,
            (
                f"em-{uuid.uuid4()}",
                thread_id,
                identity,
                "out:" + message_id.lower(),
                message_id,
                in_reply_to,
                references_header,
                IDENTITY_ADDRESSES[identity],
                json.dumps([recipient]),
                subject[:500],
                body_text[:50_000],
                hashlib.sha256(body_text.encode("utf-8")).hexdigest(),
                now,
            ),
        )
        connection.execute(
            "UPDATE email_threads SET updated_at = ?, last_message_at = ? WHERE id = ?",
            (now, now, thread_id),
        )
        return message_id

    def _latest_thread_message(self, connection: Any, thread_id: str) -> Any | None:
        return connection.execute(
            """
            SELECT * FROM email_messages WHERE thread_id = ?
            ORDER BY created_at DESC, id DESC LIMIT 1
            """,
            (thread_id,),
        ).fetchone()

    def _thread_reply_context(
        self,
        connection: Any,
        thread_id: str,
        fallback_subject: str,
    ) -> tuple[str, str | None, str | None]:
        latest = self._latest_thread_message(connection, thread_id)
        if latest is None:
            return fallback_subject, None, None
        subject = _safe_text(latest["subject"], 400) or fallback_subject
        if not re.match(r"^\s*re\s*:", subject, flags=re.IGNORECASE):
            subject = "Re: " + subject
        in_reply_to = str(latest["message_id"] or "") or None
        chain = _message_ids(str(latest["references_header"] or ""))
        if in_reply_to:
            chain.append(in_reply_to.lower())
        return subject[:400], in_reply_to, _references_header(chain, None)

    def _ensure_ticket_thread(
        self,
        connection: Any,
        ticket: Any,
        *,
        external_email: str,
        now: float,
    ) -> Any:
        thread = connection.execute(
            "SELECT * FROM email_threads WHERE ticket_id = ? ORDER BY updated_at DESC LIMIT 1",
            (ticket["id"],),
        ).fetchone()
        if thread is not None:
            return thread
        subject_key = normalize_subject(ticket["subject"])
        thread_id = self._create_thread(
            connection,
            identity="support",
            external_email=external_email,
            subject_key=subject_key,
            now=now,
        )
        connection.execute(
            "UPDATE email_threads SET ticket_id = ? WHERE id = ?",
            (ticket["id"], thread_id),
        )
        return connection.execute(
            "SELECT * FROM email_threads WHERE id = ?", (thread_id,)
        ).fetchone()

    def queue_ticket_confirmation(
        self,
        connection: Any,
        *,
        ticket: Any,
        user: Any,
        now: float,
    ) -> bool:
        thread = self._ensure_ticket_thread(
            connection,
            ticket,
            external_email=str(user["email"]),
            now=now,
        )
        dedupe = f"support-auto:{thread['id']}"
        existing = connection.execute(
            "SELECT 1 FROM transactional_email_outbox WHERE deduplication_key = ?",
            (dedupe,),
        ).fetchone()
        if existing is not None:
            return False
        subject, in_reply_to, references_header = self._thread_reply_context(
            connection, str(thread["id"]), str(ticket["subject"])
        )
        message_id = self._queue_outbound(
            connection,
            thread_id=str(thread["id"]),
            identity="support",
            recipient=str(user["email"]),
            subject="Re: " + str(ticket["subject"]) if not subject.lower().startswith("re:") else subject,
            body_text=f"Your support ticket {ticket['id']} was created: {ticket['subject']}",
            template="support_auto_reply",
            variables={
                "display_name": str(user["display_name"]),
                "ticket_id": str(ticket["id"]),
                "ticket_subject": str(ticket["subject"]),
            },
            deduplication_key=dedupe,
            in_reply_to=in_reply_to,
            references_header=references_header,
            now=now,
            user_id=str(user["id"]),
            reply_to=IDENTITY_ADDRESSES["support"],
        )
        return bool(message_id)

    def queue_ticket_reply(
        self,
        connection: Any,
        *,
        ticket: Any,
        customer: Any,
        admin_user: Any,
        body: str,
        now: float,
    ) -> str | None:
        thread = self._ensure_ticket_thread(
            connection,
            ticket,
            external_email=str(customer["email"]),
            now=now,
        )
        subject, in_reply_to, references_header = self._thread_reply_context(
            connection, str(thread["id"]), str(ticket["subject"])
        )
        message_id = make_msgid(domain="coresome.eu")
        queued = self.transactional.queue_conversation_email(
            connection,
            user_id=str(customer["id"]),
            recipient_email=str(customer["email"]),
            identity="support",
            template="support_reply",
            variables={
                "display_name": str(customer["display_name"]),
                "ticket_id": str(ticket["id"]),
                "ticket_subject": str(ticket["subject"]),
                "message": body,
            },
            deduplication_key=f"support-reply:{message_id}",
            now=now,
            reply_to=IDENTITY_ADDRESSES["support"],
            in_reply_to=in_reply_to,
            references_header=references_header,
            message_id=message_id,
            headers={"X-Coresome-Thread": str(thread["id"]), "X-Coresome-Event": "support-reply"},
            delivery_kind="support",
        )
        if not queued:
            return None
        connection.execute(
            """
            INSERT OR IGNORE INTO email_messages(
                id, thread_id, identity, direction, dedupe_key, message_id,
                in_reply_to, references_header, from_address, to_json,
                cc_json, subject, body_text, sanitized_html,
                attachments_json, content_sha256, received_at, created_at
            ) VALUES (?, ?, 'support', 'OUTBOUND', ?, ?, ?, ?, ?, ?, '[]', ?, ?, 0, '[]', ?, NULL, ?)
            """,
            (
                f"em-{uuid.uuid4()}",
                str(thread["id"]),
                "out:" + message_id.lower(),
                message_id,
                in_reply_to,
                references_header,
                IDENTITY_ADDRESSES["support"],
                json.dumps([str(customer["email"])]),
                subject,
                body[:50_000],
                hashlib.sha256(body.encode("utf-8")).hexdigest(),
                now,
            ),
        )
        connection.execute(
            "UPDATE email_threads SET updated_at = ?, last_message_at = ? WHERE id = ?",
            (now, now, str(thread["id"])),
        )
        return message_id

    def ingest_parsed_message(
        self,
        connection: Any,
        *,
        identity: str,
        from_name: str,
        from_email: str,
        subject: str,
        body_text: str,
        sanitized_html: bool,
        raw_attachments: list[dict[str, Any]],
        message_id_header: str | None,
        in_reply_to: str | None,
        references: list[str],
        received_at: float,
        now: float,
        imap_uidvalidity: str | None = None,
        imap_uid: int | None = None,
    ) -> dict[str, Any]:
        subject_key = normalize_subject(subject)
        message_recorded_at = now + 0.001
        thread = self._find_thread(
            connection,
            identity=identity,
            from_email=from_email,
            subject_key=subject_key,
            references=references,
        )
        created_thread = thread is None
        if thread is None:
            thread_id = self._create_thread(
                connection,
                identity=identity,
                external_email=from_email,
                subject_key=subject_key,
                now=now,
            )
        else:
            thread_id = str(thread["id"])

        saved_attachments = self._save_attachments(
            raw_attachments, identity=identity, now=now
        )
        public_attachments = self._public_attachments(saved_attachments)
        attachments_json = json.dumps(public_attachments, sort_keys=True)
        references_header = _references_header(references, message_id_header)
        message_row_id = f"em-{uuid.uuid4()}"
        try:
            target_kind = "none"
            target_id: str | None = None
            user = connection.execute(
                "SELECT id, email, display_name FROM users WHERE lower(email) = lower(?) LIMIT 1",
                (from_email,),
            ).fetchone()
            if identity == "support":
                if thread is not None and thread["enquiry_id"]:
                    # An email-only support conversation remains in the
                    # commercial inbox even if the sender later registers.
                    user = None
                ticket = None
                if thread is not None and thread["ticket_id"]:
                    ticket = connection.execute(
                        "SELECT * FROM support_tickets WHERE id = ?",
                        (thread["ticket_id"],),
                    ).fetchone()
                if ticket is not None and ticket["status"] != "CLOSED":
                    connection.execute(
                        """
                        INSERT INTO support_messages(
                            id, ticket_id, author_user_id, author_role, body,
                            source, message_id, in_reply_to, references_header,
                            attachments_json, created_at
                        ) VALUES (?, ?, ?, 'customer', ?, 'email', ?, ?, ?, ?, ?)
                        """,
                        (
                            f"msg-{uuid.uuid4()}",
                            ticket["id"],
                            ticket["user_id"],
                            body_text[:50_000],
                            message_id_header,
                            in_reply_to,
                            references_header,
                            attachments_json,
                            now,
                        ),
                    )
                    connection.execute(
                        """
                        UPDATE support_tickets
                        SET status = 'WAITING_FOR_SUPPORT', admin_unread = admin_unread + 1,
                            customer_unread = 0, closed_at = NULL,
                            last_customer_message_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (now, now, ticket["id"]),
                    )
                    target_kind, target_id = "ticket", str(ticket["id"])
                elif user is not None and (
                    ticket is None or ticket["status"] == "CLOSED"
                ):
                    ticket_id = f"sup-{uuid.uuid4()}"
                    connection.execute(
                        """
                        INSERT INTO support_tickets(
                            id, user_id, deployment_id, subject, category,
                            description, status, customer_unread, admin_unread,
                            created_at, updated_at, last_customer_message_at,
                            source, requester_email
                        ) VALUES (?, ?, NULL, ?, ?, ?, 'OPEN', 0, 1, ?, ?, ?, 'email', ?)
                        """,
                        (
                            ticket_id,
                            user["id"],
                            subject or "Support request",
                            _infer_support_category(subject, body_text),
                            body_text[:10_000],
                            now,
                            now,
                            now,
                            from_email,
                        ),
                    )
                    connection.execute(
                        """
                        INSERT INTO support_messages(
                            id, ticket_id, author_user_id, author_role, body,
                            source, message_id, in_reply_to, references_header,
                            attachments_json, created_at
                        ) VALUES (?, ?, ?, 'customer', ?, 'email', ?, ?, ?, ?, ?)
                        """,
                        (
                            f"msg-{uuid.uuid4()}",
                            ticket_id,
                            user["id"],
                            body_text[:50_000],
                            message_id_header,
                            in_reply_to,
                            references_header,
                            attachments_json,
                            now,
                        ),
                    )
                    connection.execute(
                        "UPDATE email_threads SET ticket_id = ?, updated_at = ?, last_message_at = ? WHERE id = ?",
                        (ticket_id, now, now, thread_id),
                    )
                    target_kind, target_id = "ticket", ticket_id
                else:
                    existing_enquiry = (
                        connection.execute(
                            "SELECT * FROM contact_enquiries WHERE id = ?",
                            (thread["enquiry_id"],),
                        ).fetchone()
                        if thread is not None and thread["enquiry_id"]
                        else None
                    )
                    if existing_enquiry is None:
                        enquiry_id = f"enq-{uuid.uuid4()}"
                        connection.execute(
                            """
                            INSERT INTO contact_enquiries(
                                id, identity, user_id, name, email, company,
                                subject, status, admin_unread, created_at,
                                updated_at, last_customer_message_at
                            ) VALUES (?, 'support', ?, ?, ?, '', ?, 'OPEN', 1, ?, ?, ?)
                            """,
                            (
                                enquiry_id,
                                user["id"] if user is not None else None,
                                from_name or from_email,
                                from_email,
                                subject or "Support request",
                                now,
                                now,
                                now,
                            ),
                        )
                        connection.execute(
                            "UPDATE email_threads SET enquiry_id = ?, updated_at = ?, last_message_at = ? WHERE id = ?",
                            (enquiry_id, now, now, thread_id),
                        )
                    else:
                        enquiry_id = str(existing_enquiry["id"])
                        connection.execute(
                            """
                            UPDATE contact_enquiries
                            SET status = 'OPEN', admin_unread = admin_unread + 1,
                                last_customer_message_at = ?, updated_at = ?
                            WHERE id = ?
                            """,
                            (now, now, enquiry_id),
                        )
                    connection.execute(
                        """
                        INSERT INTO contact_messages(
                            id, enquiry_id, author_role, author_user_id,
                            author_name, author_email, body, attachments_json,
                            message_id, in_reply_to, references_header, created_at
                        ) VALUES (?, ?, 'customer', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"cmsg-{uuid.uuid4()}",
                            enquiry_id,
                            user["id"] if user is not None else None,
                            from_name or from_email,
                            from_email,
                            body_text[:50_000],
                            attachments_json,
                            message_id_header,
                            in_reply_to,
                            references_header,
                            now,
                        ),
                    )
                    target_kind, target_id = "enquiry", enquiry_id
            else:
                existing_enquiry = (
                    connection.execute(
                        "SELECT * FROM contact_enquiries WHERE id = ?",
                        (thread["enquiry_id"],),
                    ).fetchone()
                    if thread is not None and thread["enquiry_id"]
                    else None
                )
                if existing_enquiry is None:
                    enquiry_id = f"enq-{uuid.uuid4()}"
                    connection.execute(
                        """
                        INSERT INTO contact_enquiries(
                            id, identity, user_id, name, email, company,
                            subject, status, admin_unread, created_at,
                            updated_at, last_customer_message_at
                        ) VALUES (?, 'contact', ?, ?, ?, '', ?, 'OPEN', 1, ?, ?, ?)
                        """,
                        (
                            enquiry_id,
                            user["id"] if user is not None else None,
                            from_name or from_email,
                            from_email,
                            subject or "Commercial enquiry",
                            now,
                            now,
                            now,
                        ),
                    )
                    connection.execute(
                        "UPDATE email_threads SET enquiry_id = ?, updated_at = ?, last_message_at = ? WHERE id = ?",
                        (enquiry_id, now, now, thread_id),
                    )
                else:
                    enquiry_id = str(existing_enquiry["id"])
                    connection.execute(
                        """
                        UPDATE contact_enquiries
                        SET status = 'OPEN', admin_unread = admin_unread + 1,
                            last_customer_message_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (now, now, enquiry_id),
                    )
                connection.execute(
                    """
                    INSERT INTO contact_messages(
                        id, enquiry_id, author_role, author_user_id,
                        author_name, author_email, body, attachments_json,
                        message_id, in_reply_to, references_header, created_at
                    ) VALUES (?, ?, 'customer', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"cmsg-{uuid.uuid4()}",
                        enquiry_id,
                        user["id"] if user is not None else None,
                        from_name or from_email,
                        from_email,
                        body_text[:50_000],
                        attachments_json,
                        message_id_header,
                        in_reply_to,
                        references_header,
                        now,
                    ),
                )
                target_kind, target_id = "enquiry", enquiry_id

            dedupe_key = (
                "mid:" + identity + ":" + str(message_id_header).strip().lower()
                if message_id_header
                else "sha:"
                + hashlib.sha256(
                    (identity + "\0" + from_email + "\0" + subject + "\0" + body_text).encode("utf-8")
                ).hexdigest()
            )
            connection.execute(
                """
                INSERT INTO email_messages(
                    id, thread_id, identity, direction, dedupe_key, message_id,
                    in_reply_to, references_header, from_address, to_json,
                    cc_json, subject, body_text, sanitized_html,
                    attachments_json, content_sha256, imap_uidvalidity,
                    imap_uid, received_at, created_at
                ) VALUES (?, ?, ?, 'INBOUND', ?, ?, ?, ?, ?, '[]', '[]', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_row_id,
                    thread_id,
                    identity,
                    dedupe_key,
                    message_id_header,
                    in_reply_to,
                    references_header,
                    from_email,
                    subject[:500],
                    body_text[:50_000],
                    int(sanitized_html),
                    attachments_json,
                    hashlib.sha256(body_text.encode("utf-8")).hexdigest(),
                    imap_uidvalidity,
                    imap_uid,
                    received_at,
                    message_recorded_at,
                ),
            )
            self._insert_attachments(
                connection,
                saved_attachments,
                thread_id=thread_id,
                email_message_id=message_row_id,
            )
            connection.execute(
                "UPDATE email_threads SET updated_at = ?, last_message_at = ? WHERE id = ?",
                (message_recorded_at, message_recorded_at, thread_id),
            )
            return {
                "thread_id": thread_id,
                "target_kind": target_kind,
                "target_id": target_id,
                "attachments": len(saved_attachments),
                "created_thread": created_thread,
            }
        except Exception:
            self._cleanup_saved_attachments(saved_attachments)
            raise

    def create_public_enquiry(
        self,
        payload: dict[str, Any],
        *,
        ip_hash: str = "",
        user_agent: str = "",
    ) -> dict[str, Any]:
        if str(payload.get("website") or "").strip():
            return {"accepted": True}
        name = _safe_text(payload.get("name"), 120)
        company = _safe_text(payload.get("company"), 160)
        subject = _safe_text(payload.get("subject"), 180)
        message = str(payload.get("message") or "").replace("\r\n", "\n").strip()
        if len(name) < 2:
            raise EmailInboxError(400, "INVALID_NAME", "Enter your name.")
        try:
            email_address = normalize_email(payload.get("email"))
        except ValidationError as error:
            raise EmailInboxError(400, "INVALID_EMAIL", str(error)) from error
        if len(subject) < 4:
            raise EmailInboxError(400, "INVALID_SUBJECT", "Enter a subject.")
        if len(message) < 20 or len(message) > 5000:
            raise EmailInboxError(400, "INVALID_MESSAGE", "Enter a message between 20 and 5000 characters.")
        if payload.get("privacy_acknowledged") is not True:
            raise EmailInboxError(400, "PRIVACY_ACK_REQUIRED", "Acknowledge the Privacy Policy to continue.")
        now = self._now()
        enquiry_id = f"enq-{uuid.uuid4()}"
        thread_id = f"thr-{uuid.uuid4()}"
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                self._rate_limit(
                    connection,
                    key="contact:ip:" + token_hash(ip_hash or "unknown")[:24],
                    limit=5,
                    window_s=3600,
                    now=now,
                )
                self._rate_limit(
                    connection,
                    key="contact:email:" + token_hash(email_address)[:24],
                    limit=3,
                    window_s=3600,
                    now=now,
                )
                connection.execute(
                    """
                    INSERT INTO email_threads(
                        id, identity, external_email, normalized_subject, status,
                        created_at, updated_at, last_message_at
                    ) VALUES (?, 'contact', ?, ?, 'OPEN', ?, ?, ?)
                    """,
                    (thread_id, email_address, normalize_subject(subject), now, now, now),
                )
                connection.execute(
                    """
                    INSERT INTO contact_enquiries(
                        id, identity, user_id, name, email, company, subject,
                        status, admin_unread, created_at, updated_at,
                        last_customer_message_at
                    ) VALUES (?, 'contact', NULL, ?, ?, ?, ?, 'OPEN', 1, ?, ?, ?)
                    """,
                    (
                        enquiry_id,
                        name,
                        email_address,
                        company,
                        subject,
                        now,
                        now,
                        now,
                    ),
                )
                connection.execute(
                    "UPDATE email_threads SET enquiry_id = ? WHERE id = ?",
                    (enquiry_id, thread_id),
                )
                connection.execute(
                    """
                    INSERT INTO contact_messages(
                        id, enquiry_id, author_role, author_user_id,
                        author_name, author_email, body, attachments_json,
                        message_id, in_reply_to, references_header, created_at
                    ) VALUES (?, ?, 'customer', NULL, ?, ?, ?, '[]', NULL, NULL, NULL, ?)
                    """,
                    (f"cmsg-{uuid.uuid4()}", enquiry_id, name, email_address, message, now),
                )
                self._queue_outbound(
                    connection,
                    thread_id=thread_id,
                    identity="contact",
                    recipient=email_address,
                    subject="Re: " + subject,
                    body_text="Thank you for contacting Coresome. Our commercial team will review your enquiry.",
                    template="contact_acknowledgement",
                    variables={
                        "display_name": name,
                        "enquiry_subject": subject,
                        "reference_id": enquiry_id,
                    },
                    deduplication_key=f"contact-auto:{enquiry_id}",
                    in_reply_to=None,
                    references_header=None,
                    now=now,
                )
        finally:
            connection.close()
        return {"accepted": True, "reference": enquiry_id}

    def _extract_fetch(self, data: Any) -> bytes | None:
        return _fetch_payload(data)

    def sync_identity(
        self,
        identity: str,
        *,
        limit: int = 20,
        now: float | None = None,
    ) -> dict[str, Any]:
        if identity not in MAILBOX_IDENTITIES:
            raise ValueError("IMAP synchronization supports support and contact only")
        now = self._now() if now is None else float(now)
        config = self.transactional._identity_imap_config(identity, require_enabled=True)
        if config is None:
            self.transactional._update_health(
                identity,
                imap_status="PENDING_CREDENTIALS",
                imap_error="credentials_pending",
                now=now,
            )
            return {"identity": identity, "status": "PENDING_CREDENTIALS", "processed": 0}
        client = None
        processed = 0
        saved_uids: list[int] = []
        try:
            client = self.imap_factory(config)
            status, _ = client.login(config.username, config.password)
            if status != "OK":
                raise imaplib.IMAP4.error("IMAP login was rejected")
            status, _ = client.select(config.mailbox, readonly=True)
            if status != "OK":
                raise imaplib.IMAP4.error("IMAP mailbox selection failed")
            uidvalidity = None
            try:
                _kind, values = client.response("UIDVALIDITY")
                uidvalidity = str(values[0].decode() if isinstance(values[0], bytes) else values[0]) if values else None
            except Exception:
                uidvalidity = None
            connection = self._connection()
            try:
                state = connection.execute(
                    "SELECT * FROM email_mailbox_state WHERE identity = ?", (identity,)
                ).fetchone()
                last_uid = 0
                if state is not None and (uidvalidity is None or str(state["uidvalidity"] or "") == uidvalidity):
                    last_uid = int(state["last_uid"] or 0)
                elif state is not None and uidvalidity is not None:
                    connection.execute(
                        "UPDATE email_mailbox_state SET uidvalidity = ?, last_uid = 0, updated_at = ? WHERE identity = ?",
                        (uidvalidity, now, identity),
                    )
                search = "ALL" if last_uid == 0 else f"UID {last_uid + 1}:*"
                status, data = client.uid("search", None, search)
                if status != "OK":
                    raise imaplib.IMAP4.error("IMAP search failed")
                uids: list[int] = []
                for chunk in data or []:
                    if isinstance(chunk, bytes):
                        for token in chunk.split():
                            if token.isdigit():
                                value = int(token)
                                if value > last_uid:
                                    uids.append(value)
                uids = sorted(set(uids))[: max(1, min(int(limit), 50))]
            finally:
                connection.close()

            max_inbound = int(self.config.get("max_inbound_bytes") or 10 * 1024 * 1024)
            max_attachment = int(self.config.get("max_attachment_bytes") or 5 * 1024 * 1024)
            max_attachments = int(self.config.get("max_attachments") or 5)
            for index, uid in enumerate(uids):
                message_time = now + index * 0.001
                status, fetch_data = client.uid("fetch", str(uid), "(BODY.PEEK[])")
                if status != "OK":
                    continue
                raw = self._extract_fetch(fetch_data)
                if not raw or len(raw) > max_inbound:
                    self._record_event(
                        identity=identity,
                        direction="INBOUND",
                        event_type="IMAP_FETCH",
                        status="SKIPPED_SIZE",
                        detail={"uid": uid, "bytes": len(raw or b"")},
                        now=now,
                    )
                    saved_uids.append(uid)
                    continue
                try:
                    message = BytesParser(policy=policy.default).parsebytes(raw)
                    addresses = getaddresses([str(message.get("From") or "")])
                    pairs = [(name, address) for name, address in addresses if address]
                    if len(pairs) != 1:
                        saved_uids.append(uid)
                        continue
                    from_name_raw, from_address = pairs[0]
                    try:
                        from_email = normalize_email(from_address)
                    except ValidationError:
                        saved_uids.append(uid)
                        continue
                    from_name = _safe_text(from_name_raw, 120)
                    auto_submitted = str(message.get("Auto-Submitted") or "").split(";", 1)[0].strip().lower()
                    precedence = str(message.get("Precedence") or "").strip().lower()
                    sender_local_part = from_email.split("@", 1)[0].split("+", 1)[0]
                    if (
                        from_email in set(IDENTITY_ADDRESSES.values())
                        or from_email.rsplit("@", 1)[-1] in PROVIDER_NOISE_DOMAINS
                        or sender_local_part in AUTOMATED_SENDER_LOCAL_PARTS
                        or (auto_submitted and auto_submitted != "no")
                        or precedence in {"bulk", "list", "junk"}
                        or message.get("List-Id")
                        or message.get("X-Autoreply")
                        or message.get("X-Autoresponder")
                    ):
                        saved_uids.append(uid)
                        continue
                    subject = _safe_text(message.get("Subject") or "", 500)
                    body_text, sanitized_html, raw_attachments, skipped = _extract_email_parts(
                        message,
                        max_inbound_bytes=max_inbound,
                        max_attachment_bytes=max_attachment,
                        max_attachments=max_attachments,
                    )
                    if not body_text.strip():
                        body_text = "[No plain-text body was included.]"
                    message_id_header = str(message.get("Message-ID") or "").strip()[:300] or None
                    in_reply_to_values = _message_ids(str(message.get("In-Reply-To") or ""))
                    in_reply_to = in_reply_to_values[-1] if in_reply_to_values else None
                    references = _message_ids(str(message.get("References") or ""))
                    if in_reply_to and in_reply_to not in references:
                        references.append(in_reply_to)
                    received_at = now
                    dedupe_key = (
                        "mid:" + identity + ":" + message_id_header.lower()
                        if message_id_header
                        else "sha:"
                        + hashlib.sha256((identity + "\0" + from_email + "\0" + subject + "\0" + body_text).encode("utf-8")).hexdigest()
                    )
                    connection = self._connection()
                    try:
                        duplicate = connection.execute(
                            "SELECT 1 FROM email_messages WHERE identity = ? AND dedupe_key = ? LIMIT 1",
                            (identity, dedupe_key),
                        ).fetchone()
                        if duplicate is not None:
                            saved_uids.append(uid)
                            continue
                        with self.database.transaction(connection):
                            self.ingest_parsed_message(
                                connection,
                                identity=identity,
                                from_name=from_name,
                                from_email=from_email,
                                subject=subject,
                                body_text=body_text,
                                sanitized_html=sanitized_html,
                                raw_attachments=raw_attachments,
                                message_id_header=message_id_header,
                                in_reply_to=in_reply_to,
                                references=references,
                                received_at=message_time,
                                now=message_time,
                                imap_uidvalidity=uidvalidity,
                                imap_uid=uid,
                            )
                    finally:
                        connection.close()
                    processed += 1
                    saved_uids.append(uid)
                    if skipped:
                        self._record_event(
                            identity=identity,
                            direction="INBOUND",
                            event_type="ATTACHMENT_FILTER",
                            status="FILTERED",
                            detail={"uid": uid, "skipped": skipped},
                            now=now,
                        )
                    self._record_event(
                        identity=identity,
                        direction="INBOUND",
                        event_type="IMAP_DELIVERY",
                        status="ACCEPTED",
                        message_id=message_id_header,
                        detail={"uid": uid},
                        now=now,
                    )
                except (MessageParseError, UnicodeError, ValueError) as error:
                    self._record_event(
                        identity=identity,
                        direction="INBOUND",
                        event_type="IMAP_FETCH",
                        status="REJECTED",
                        detail={"uid": uid, "error": _error_label(error)},
                        now=now,
                    )
                    saved_uids.append(uid)
                except Exception as error:
                    # Operational database/network failures must leave the UID
                    # unadvanced so a subsequent synchronization retries it.
                    self._record_event(
                        identity=identity,
                        direction="INBOUND",
                        event_type="IMAP_FETCH",
                        status="FAILED",
                        detail={"uid": uid, "error": _error_label(error)},
                        now=now,
                    )
                    break

            highest = max(saved_uids) if saved_uids else (int(state["last_uid"] or 0) if state is not None else 0)
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO email_mailbox_state(
                            identity, uidvalidity, last_uid, last_success_at,
                            last_error, updated_at
                        ) VALUES (?, ?, ?, ?, NULL, ?)
                        """,
                        (identity, uidvalidity, highest, now, now),
                    )
                    connection.execute(
                        """
                        UPDATE email_mailbox_state
                        SET uidvalidity = COALESCE(?, uidvalidity), last_uid = ?,
                            last_success_at = ?, last_error = NULL, updated_at = ?
                        WHERE identity = ?
                        """,
                        (uidvalidity, highest, now, now, identity),
                    )
            finally:
                connection.close()
            self.transactional._update_health(
                identity,
                imap_status="READY",
                imap_success=True,
                imap_error=None,
                now=now,
            )
            self._record_event(
                identity=identity,
                direction="INBOUND",
                event_type="IMAP_SYNC",
                status="COMPLETED",
                detail={"processed": processed},
                now=now + max(len(uids), 1) * 0.001,
            )
            return {"identity": identity, "status": "COMPLETED", "processed": processed}
        except Exception as error:
            label = _error_label(error)
            connection = self._connection()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO email_mailbox_state(
                            identity, uidvalidity, last_uid, last_success_at,
                            last_error, updated_at
                        ) VALUES (?, NULL, 0, NULL, ?, ?)
                        """,
                        (identity, label, now),
                    )
                    connection.execute(
                        "UPDATE email_mailbox_state SET last_error = ?, updated_at = ? WHERE identity = ?",
                        (label, now, identity),
                    )
            finally:
                connection.close()
            self.transactional._update_health(
                identity,
                imap_status="FAILED",
                imap_success=False,
                imap_error=label,
                now=now,
            )
            self._record_event(
                identity=identity,
                direction="INBOUND",
                event_type="IMAP_SYNC",
                status="FAILED",
                detail={"error": label},
                now=now,
            )
            return {"identity": identity, "status": "FAILED", "error": label, "processed": processed}
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass

    def sync_due(
        self,
        *,
        limit: int = 20,
        now: float | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        if not self.config.get("enabled") or not self.config.get("imap_sync_enabled", True):
            return {"enabled": False, "mailboxes": []}
        now = self._now() if now is None else float(now)
        interval = max(15, int(self.config.get("imap_sync_interval_s") or 60))
        results: list[dict[str, Any]] = []
        for identity in MAILBOX_IDENTITIES:
            connection = self._connection()
            try:
                row = connection.execute(
                    "SELECT updated_at FROM email_mailbox_state WHERE identity = ?",
                    (identity,),
                ).fetchone()
            finally:
                connection.close()
            if not force and row is not None and now - float(row["updated_at"] or 0) < interval:
                continue
            results.append(self.sync_identity(identity, limit=limit, now=now))
        return {"enabled": True, "mailboxes": results}

    def list_enquiries(
        self,
        *,
        identity: str = "",
        status: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        where: list[str] = ["1 = 1"]
        params: list[Any] = []
        if identity:
            if identity not in MAILBOX_IDENTITIES:
                raise EmailInboxError(400, "INVALID_IDENTITY", "Choose a valid email identity.")
            where.append("e.identity = ?")
            params.append(identity)
        if status:
            status = status.strip().upper()
            if status not in {"OPEN", "WAITING_FOR_CUSTOMER", "WAITING_FOR_ADMIN", "CLOSED"}:
                raise EmailInboxError(400, "INVALID_STATUS", "Choose a valid enquiry status.")
            where.append("e.status = ?")
            params.append(status)
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
        clause = " AND ".join(where)
        connection = self._connection()
        try:
            total = connection.execute(
                f"SELECT count(*) FROM contact_enquiries e WHERE {clause}", params
            ).fetchone()[0]
            rows = connection.execute(
                f"""
                SELECT e.*, u.display_name AS assigned_name,
                       (SELECT count(*) FROM contact_messages m WHERE m.enquiry_id = e.id) AS message_count,
                       (SELECT m.body FROM contact_messages m WHERE m.enquiry_id = e.id ORDER BY m.created_at DESC, m.id DESC LIMIT 1) AS last_message
                FROM contact_enquiries e
                LEFT JOIN users u ON u.id = e.assigned_to_user_id
                WHERE {clause}
                ORDER BY e.updated_at DESC, e.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        finally:
            connection.close()
        return {
            "enquiries": [
                {
                    "id": row["id"],
                    "identity": row["identity"],
                    "name": row["name"],
                    "email": row["email"],
                    "company": row["company"],
                    "subject": row["subject"],
                    "status": row["status"],
                    "unread": bool(row["admin_unread"]),
                    "message_count": int(row["message_count"] or 0),
                    "last_message": _safe_text(row["last_message"] or "", 180),
                    "assigned_to": (
                        {"id": row["assigned_to_user_id"], "display_name": row["assigned_name"]}
                        if row["assigned_to_user_id"]
                        else None
                    ),
                    "created_at": self._iso(row["created_at"]),
                    "updated_at": self._iso(row["updated_at"]),
                }
                for row in rows
            ],
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(rows) < int(total),
        }

    @staticmethod
    def _iso(value: Any) -> str | None:
        if value is None:
            return None
        from datetime import datetime, timezone

        return datetime.fromtimestamp(float(value), timezone.utc).isoformat().replace("+00:00", "Z")

    def get_enquiry(self, enquiry_id: str) -> dict[str, Any]:
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT e.*, u.display_name AS assigned_name
                FROM contact_enquiries e
                LEFT JOIN users u ON u.id = e.assigned_to_user_id
                WHERE e.id = ?
                """,
                (enquiry_id,),
            ).fetchone()
            if row is None:
                raise EmailInboxError(404, "ENQUIRY_NOT_FOUND", "Email enquiry not found.")
            messages = connection.execute(
                "SELECT * FROM contact_messages WHERE enquiry_id = ? ORDER BY created_at ASC, id ASC",
                (enquiry_id,),
            ).fetchall()
            with self.database.transaction(connection):
                connection.execute(
                    "UPDATE contact_enquiries SET admin_unread = 0 WHERE id = ?",
                    (enquiry_id,),
                )
        finally:
            connection.close()
        return {
            "id": row["id"],
            "identity": row["identity"],
            "name": row["name"],
            "email": row["email"],
            "company": row["company"],
            "subject": row["subject"],
            "status": row["status"],
            "assigned_to": (
                {"id": row["assigned_to_user_id"], "display_name": row["assigned_name"]}
                if row["assigned_to_user_id"]
                else None
            ),
            "created_at": self._iso(row["created_at"]),
            "updated_at": self._iso(row["updated_at"]),
            "closed_at": self._iso(row["closed_at"]),
            "messages": [
                {
                    "id": message["id"],
                    "author_role": message["author_role"],
                    "author_name": message["author_name"],
                    "author_email": message["author_email"],
                    "body": message["body"],
                    "attachments": json.loads(message["attachments_json"] or "[]"),
                    "created_at": self._iso(message["created_at"]),
                }
                for message in messages
            ],
        }

    def reply_to_enquiry(
        self,
        enquiry_id: str,
        *,
        admin_user: dict[str, Any],
        body: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        now = self._now() if now is None else float(now)
        body = str(body or "").strip()
        if not body or len(body) > 10_000:
            raise EmailInboxError(400, "INVALID_MESSAGE", "Enter a reply between 1 and 10000 characters.")
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                enquiry = connection.execute(
                    "SELECT * FROM contact_enquiries WHERE id = ?", (enquiry_id,)
                ).fetchone()
                if enquiry is None:
                    raise EmailInboxError(404, "ENQUIRY_NOT_FOUND", "Email enquiry not found.")
                if enquiry["status"] == "CLOSED":
                    raise EmailInboxError(409, "ENQUIRY_CLOSED", "Reopen the enquiry before replying.")
                thread = connection.execute(
                    "SELECT * FROM email_threads WHERE enquiry_id = ? LIMIT 1",
                    (enquiry_id,),
                ).fetchone()
                if thread is None:
                    thread_id = self._create_thread(
                        connection,
                        identity=str(enquiry["identity"]),
                        external_email=str(enquiry["email"]),
                        subject_key=normalize_subject(enquiry["subject"]),
                        now=now,
                    )
                    connection.execute(
                        "UPDATE email_threads SET enquiry_id = ? WHERE id = ?",
                        (enquiry_id, thread_id),
                    )
                else:
                    thread_id = str(thread["id"])
                subject, in_reply_to, references_header = self._thread_reply_context(
                    connection, thread_id, str(enquiry["subject"])
                )
                connection.execute(
                    """
                    INSERT INTO contact_messages(
                        id, enquiry_id, author_role, author_user_id,
                        author_name, author_email, body, attachments_json,
                        message_id, in_reply_to, references_header, created_at
                    ) VALUES (?, ?, 'admin', ?, ?, ?, ?, '[]', NULL, NULL, NULL, ?)
                    """,
                    (
                        f"cmsg-{uuid.uuid4()}",
                        enquiry_id,
                        str(admin_user["id"]),
                        str(admin_user.get("display_name") or "Coresome support"),
                        str(admin_user.get("email") or "support@coresome.eu"),
                        body,
                        now,
                    ),
                )
                connection.execute(
                    """
                    UPDATE contact_enquiries
                    SET status = 'WAITING_FOR_CUSTOMER', admin_unread = 0,
                        last_support_message_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, now, enquiry_id),
                )
                identity = str(enquiry["identity"])
                template = "support_reply" if identity == "support" else "contact_reply"
                variables = (
                    {
                        "display_name": str(enquiry["name"]),
                        "ticket_id": enquiry_id,
                        "ticket_subject": str(enquiry["subject"]),
                        "message": body,
                    }
                    if identity == "support"
                    else {
                        "display_name": str(enquiry["name"]),
                        "enquiry_subject": str(enquiry["subject"]),
                        "reference_id": enquiry_id,
                        "message": body,
                    }
                )
                message_id = self._queue_outbound(
                    connection,
                    thread_id=thread_id,
                    identity=identity,
                    recipient=str(enquiry["email"]),
                    subject=subject,
                    body_text=body,
                    template=template,
                    variables=variables,
                    deduplication_key=f"{identity}-reply:{make_msgid(domain='coresome.eu')}",
                    in_reply_to=in_reply_to,
                    references_header=references_header,
                    now=now,
                    user_id=str(enquiry["user_id"]) if enquiry["user_id"] else None,
                )
                if message_id is None:
                    raise EmailInboxError(
                        503,
                        "EMAIL_DELIVERY_DISABLED",
                        "Email delivery is not enabled; the reply was not queued.",
                    )
        finally:
            connection.close()
        return self.get_enquiry(enquiry_id)

    def update_enquiry(
        self,
        enquiry_id: str,
        *,
        status: str | None = None,
        assigned_to_user_id: Any = UNSET,
        now: float | None = None,
    ) -> dict[str, Any]:
        now = self._now() if now is None else float(now)
        connection = self._connection()
        try:
            with self.database.transaction(connection):
                row = connection.execute(
                    "SELECT * FROM contact_enquiries WHERE id = ?", (enquiry_id,)
                ).fetchone()
                if row is None:
                    raise EmailInboxError(404, "ENQUIRY_NOT_FOUND", "Email enquiry not found.")
                updates = ["updated_at = ?"]
                params: list[Any] = [now]
                if status is not None:
                    normalized = status.strip().upper()
                    if normalized not in {"OPEN", "WAITING_FOR_CUSTOMER", "WAITING_FOR_ADMIN", "CLOSED"}:
                        raise EmailInboxError(400, "INVALID_STATUS", "Choose a valid enquiry status.")
                    updates.append("status = ?")
                    params.append(normalized)
                    if normalized == "CLOSED":
                        updates.append("closed_at = ?")
                        params.append(now)
                    elif row["status"] == "CLOSED":
                        updates.append("closed_at = NULL")
                if assigned_to_user_id is not UNSET:
                    assigned = assigned_to_user_id or None
                    if assigned is not None:
                        admin = connection.execute(
                            "SELECT 1 FROM users WHERE id = ? AND role = 'admin'", (assigned,)
                        ).fetchone()
                        if admin is None:
                            raise EmailInboxError(400, "INVALID_ASSIGNEE", "Assign only to an administrator.")
                    updates.append("assigned_to_user_id = ?")
                    params.append(assigned)
                params.append(enquiry_id)
                connection.execute(
                    f"UPDATE contact_enquiries SET {', '.join(updates)} WHERE id = ?",
                    params,
                )
        finally:
            connection.close()
        return self.get_enquiry(enquiry_id)

    def get_attachment(self, attachment_id: str) -> dict[str, Any]:
        connection = self._connection()
        try:
            row = connection.execute(
                """
                SELECT a.*, t.ticket_id AS ticket_id, t.enquiry_id AS enquiry_id
                FROM email_attachments a
                JOIN email_threads t ON t.id = a.thread_id
                WHERE a.id = ?
                """,
                (attachment_id,),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise EmailInboxError(404, "ATTACHMENT_NOT_FOUND", "Attachment not found.")
        path = Path(str(row["storage_path"]))
        if path.is_symlink() or not path.is_file():
            raise EmailInboxError(404, "ATTACHMENT_NOT_FOUND", "Attachment not found.")
        root = self.attachment_dir.resolve()
        resolved = path.resolve()
        if root not in resolved.parents:
            raise EmailInboxError(404, "ATTACHMENT_NOT_FOUND", "Attachment not found.")
        return {
            "id": row["id"],
            "filename": row["filename"],
            "content_type": row["content_type"],
            "size_bytes": int(row["size_bytes"]),
            "sha256": row["sha256"],
            "path": resolved,
            "thread_id": row["thread_id"],
            "ticket_id": row["ticket_id"],
            "enquiry_id": row["enquiry_id"],
        }
