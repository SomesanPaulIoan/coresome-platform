from __future__ import annotations

import html
import imaplib
import json
import re
import smtplib
import ssl
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any

from coresome.alerting import SMTPConfig, SMTPTransport

from .email_identities import (
    IDENTITY_ADDRESSES,
    IDENTITY_NAMES,
    IMAPConfig,
    IMAP_IDENTITIES,
    EmailIdentityError,
    EmailIdentityRegistry,
)


TEST_RECIPIENT = "paul.somesan02@gmail.com"
ALLOWED_CUSTOM_HEADERS = {
    "List-Unsubscribe",
    "List-Unsubscribe-Post",
    "Precedence",
    "X-Coresome-Event",
    "X-Coresome-Thread",
}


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
    Coresome service message. Never share one-time links, passwords, or security codes.
  </p>
</div></body></html>"""


def _button(url: str, label: str) -> str:
    safe = html.escape(url, quote=True)
    return f'<p style="margin:22px 0"><a href="{safe}" style="display:inline-block;padding:12px 18px;border-radius:9px;background:#0061fe;color:#fff;text-decoration:none;font-weight:700">{html.escape(label)}</a></p>'


def _plain_paragraphs(value: object, limit: int = 10_000) -> str:
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n")[:limit]


def _html_paragraphs(value: object, limit: int = 10_000) -> str:
    text = _plain_paragraphs(value, limit)
    escaped = html.escape(text).replace("\n\n", "</p><p style=\"line-height:1.65\">")
    escaped = escaped.replace("\n", "<br>")
    return f'<p style="line-height:1.65">{escaped}</p>'


def render_template(template: str, variables: dict[str, Any], *, base_url: str) -> RenderedEmail:
    name = str(variables.get("display_name") or "Coresome customer").strip()[:120]
    if template == "email_verification":
        token = str(variables.get("token") or "")
        link = f"{base_url.rstrip('/')}/verify-email?token={token}"
        return RenderedEmail(
            "Verify your Coresome email address",
            f"Hello {name},\n\nVerify your Coresome email address using this one-time link:\n{link}\n\nThe link expires in one hour.",
            _brand_shell("Verify your email", f"Hello {name}, confirm the email address associated with your Coresome account.", _button(link, "Verify email") + '<p style="color:#66758c;font-size:12px">This one-time link expires in one hour.</p>'),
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
    if template == "login_notification":
        title = "New sign-in to your Coresome account"
        message = str(
            variables.get("message")
            or "A new browser session was created for your Coresome account."
        )[:1200]
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{message}\n\nIf this was not you, reset your password and contact support immediately.",
            _brand_shell(title, f"Hello {name},", _html_paragraphs(message) + '<p style="line-height:1.65;color:#b12d3d">If this was not you, reset your password and contact Coresome support immediately.</p>'),
        )
    deployment_id = str(variables.get("deployment_id") or "").strip()[:100]
    deployment_name = str(variables.get("deployment_name") or "Coresome instance").strip()[:160]
    short_id = deployment_id[:8]
    if template in {
        "deployment_confirmed",
        "deployment_ready",
        "deployment_failed",
        "deployment_stopped",
        "deployment_started",
        "deployment_restarted",
        "deployment_terminated",
    }:
        copy = {
            "deployment_confirmed": (
                "Deployment request received",
                f"Your deployment request for {deployment_name} was accepted.",
            ),
            "deployment_ready": (
                "Your Coresome instance is ready",
                f"{deployment_name} is ready to use.",
            ),
            "deployment_failed": (
                "Your Coresome deployment could not start",
                f"{deployment_name} did not complete provisioning. No running compute is being billed for the failed deployment.",
            ),
            "deployment_stopped": (
                "Your Coresome compute instance was stopped",
                f"{deployment_name} was stopped. Compute resources were released and retained encrypted storage continues under the disclosed storage policy.",
            ),
            "deployment_started": (
                "Your Coresome compute instance was started",
                f"{deployment_name} is starting again.",
            ),
            "deployment_restarted": (
                "Your Coresome compute instance was restarted",
                f"{deployment_name} was restarted with its existing encrypted workspace.",
            ),
            "deployment_terminated": (
                "Your Coresome instance was terminated",
                f"{deployment_name} was permanently terminated and its encrypted workspace was deleted.",
            ),
        }
        title, sentence = copy[template]
        detail = str(variables.get("detail") or "").strip()[:800]
        body_text = sentence + (f"\n\n{detail}" if detail else "")
        link = f"{base_url.rstrip('/')}/dashboard/instances"
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{body_text}",
            _brand_shell(
                title,
                f"Hello {name},",
                _html_paragraphs(body_text)
                + (f'<p style="color:#66758c;font-size:12px">Instance: {html.escape(short_id or deployment_name)}</p>' if short_id else "")
                + _button(link, "Open instances"),
            ),
        )
    if template in {"account_suspended", "account_reactivated"}:
        suspended = template == "account_suspended"
        title = "Coresome account suspended" if suspended else "Coresome account restored"
        message = str(variables.get("message") or "").strip()[:800]
        default = (
            "Access to Coresome infrastructure has been suspended. Existing encrypted storage remains preserved under the disclosed policy."
            if suspended
            else "Access to Coresome infrastructure has been restored."
        )
        body_text = message or default
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{body_text}\n\nContact support if you need clarification.",
            _brand_shell(title, f"Hello {name},", _html_paragraphs(body_text) + _button(f"{base_url.rstrip('/')}/dashboard/support", "Contact support")),
        )
    if template in {"support_auto_reply", "support_reply"}:
        ticket_id = str(variables.get("ticket_id") or "").strip()[:100]
        subject = str(variables.get("ticket_subject") or "Support ticket").strip()[:180]
        message = _plain_paragraphs(variables.get("message") or "")
        if template == "support_auto_reply":
            text = (
                f"Your message was received by Coresome support for ticket {ticket_id or '(pending id)'}: {subject}.\n\n"
                "We will reply in this email thread or in your Coresome workspace."
            )
            title = "Coresome support received your message"
        else:
            text = message
            title = f"Re: {subject}"
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{text}",
            _brand_shell(
                title,
                f"Hello {name},",
                _html_paragraphs(text)
                + '<p style="color:#66758c;font-size:12px">Reply to this message to continue the Coresome support conversation.</p>',
            ),
        )
    if template in {"contact_acknowledgement", "contact_reply"}:
        subject = str(variables.get("enquiry_subject") or "Commercial enquiry").strip()[:180]
        reference = str(variables.get("reference_id") or "").strip()[:80]
        message = _plain_paragraphs(variables.get("message") or "")
        if template == "contact_acknowledgement":
            title = "Coresome received your enquiry"
            text = (
                f"Thank you for contacting Coresome about: {subject}. "
                "Our commercial team will review your message and reply by email."
            )
        else:
            title = f"Re: {subject}"
            text = message
        return RenderedEmail(
            title,
            f"Hello {name},\n\n{text}" + (f"\n\nReference: {reference}" if reference else ""),
            _brand_shell(
                title,
                f"Hello {name},",
                _html_paragraphs(text)
                + (f'<p style="color:#66758c;font-size:12px">Reference: {html.escape(reference)}</p>' if reference else "")
                + '<p style="color:#66758c;font-size:12px">Reply to this message to continue the Coresome enquiry conversation.</p>',
            ),
        )
    if template == "conversation":
        subject = str(variables.get("subject") or "Coresome message").strip()[:180]
        message = _plain_paragraphs(variables.get("body_text") or "")
        return RenderedEmail(
            subject,
            f"Hello {name},\n\n{message}",
            _brand_shell(subject, f"Hello {name},", _html_paragraphs(message)),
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
    if kind == "REFUND_CONFIRMED":
        amount = str(payload.get("amount") or "0.00")
        currency = str(payload.get("currency") or "USD")[:3]
        order_id = str(payload.get("order_id") or "")[:120]
        return RenderedEmail(
            "Coresome refund confirmed",
            f"Hello {display_name},\n\nA refund of {amount} {currency} for payment order {order_id} was confirmed.",
            _brand_shell("Refund confirmed", f"Hello {display_name}, a refund of {amount} {currency} was confirmed.", f'<p style="line-height:1.65">Payment order: {html.escape(order_id)}</p>' + _button(f"{base_url.rstrip('/')}/dashboard/billing", "View billing")),
        )
    if kind == "PAYMENT_FAILED":
        order_id = str(payload.get("order_id") or "")[:120]
        return RenderedEmail(
            "Coresome payment could not be completed",
            f"Hello {display_name},\n\nPayment order {order_id} did not complete. No service credits were added for this failed payment. You can return to Usage & Billing to try again.",
            _brand_shell("Payment not completed", f"Hello {display_name}, payment order {order_id} did not complete and no credits were added.", _button(f"{base_url.rstrip('/')}/dashboard/billing", "Open billing")),
        )
    if kind in {"CHARGEBACK_OPENED", "CHARGEBACK_RESOLVED"}:
        opened = kind == "CHARGEBACK_OPENED"
        order_id = str(payload.get("order_id") or "")[:120]
        title = "Coresome payment dispute opened" if opened else "Coresome payment dispute resolved"
        return RenderedEmail(
            title,
            f"Hello {display_name},\n\nA payment dispute status changed for order {order_id}. Contact Coresome support through the workspace if you need help.",
            _brand_shell(title, f"Hello {display_name}, a payment dispute status changed for order {order_id}.", _button(f"{base_url.rstrip('/')}/dashboard/billing", "View billing")),
        )
    if kind == "CREDIT_ADJUSTMENT":
        amount = str(payload.get("amount_usd") or "0.00")
        reason = str(payload.get("reason") or "An audited adjustment was applied to your Coresome balance.")[:600]
        return RenderedEmail(
            "Coresome balance adjustment",
            f"Hello {display_name},\n\nAn audited account credit adjustment of ${amount} was recorded. {reason}",
            _brand_shell("Balance adjustment", f"Hello {display_name}, an audited credit adjustment of ${amount} was recorded.", _html_paragraphs(reason) + _button(f"{base_url.rstrip('/')}/dashboard/billing", "View ledger")),
        )
    raise ValueError(f"unsupported billing notification kind: {kind}")


from .email_delivery import TransactionalEmailService  # noqa: E402,F401
