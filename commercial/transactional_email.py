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


def _welcome_invitation(variables: dict[str, Any], base_url: str) -> RenderedEmail:
    origin = base_url.rstrip("/")
    subject = "Welcome to Coresome — Your first $10 are on us!"
    name = str(variables.get("first_name") or "there")
    expires = variables.get("invitation_expires")
    expiry = ("This one-time invitation expires on " +
              datetime.fromtimestamp(float(expires), timezone.utc).strftime("%d %B %Y at %H:%M UTC") + "."
              if expires else "This one-time invitation expires seven days after issue.")
    validity = (f" Credits expire {int(variables['valid_days'])} days after activation."
                if variables.get("valid_days") else "")
    invite = variables.get("invite")
    preview = variables.get("preview") or not invite
    link = "" if preview else origin + "/register#invite=" + invite
    withdraw = "" if preview else origin + "/early-access#withdraw=" + variables["withdraw"]
    terms = origin + "/legal/en/promotional-credit-invitation-terms"
    greeting = f"Hi {name},"
    intro = "We're happy to welcome you to Coresome!"
    approved = "Your Founding Beta access has been approved, and we're excited to see what you'll build with our platform."
    gift = "As a welcome gift, we're giving you $10 in complimentary compute credits to explore Coresome."
    create = "Create your account using the secure invitation link below."
    activate = "Your $10 welcome credit will be added automatically once your account is activated."
    projects = "Whether you're creating AI videos, generating images, training models or running professional GPU workloads, we're here to help bring your ideas to life."
    reply = "If you have any questions, simply reply to this email."
    detail = "Use this email address and verify your new account. Credit applies to eligible workloads and has no cash value." + validity
    signature = "Welcome aboard!\n\nPaul Someșan\nFounder, Coresome\n" + origin
    plain = "\n\n".join([greeting, intro, approved, gift, create, "Activate your account\n" + link,
                         expiry, activate, projects, reply, signature, detail, "Support · support@coresome.eu",
                         "Offer terms\n" + terms])
    if withdraw:
        plain += "\n\nWithdraw this request\n" + withdraw
    esc = html.escape
    cta = ('<span' if preview else f'<a href="{esc(link)}"') + (
        ' style="display:inline-block;background:#095bea;color:white;font-size:16px;font-weight:bold;'
        'text-decoration:none;padding:14px 26px;border-radius:9px">Activate your account'
    ) + ('</span>' if preview else '</a>')
    opt_out = f' · <a style="color:#275495" href="{esc(withdraw)}">Withdraw request</a>' if withdraw else ""
    markup = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(subject)}</title>
<style>@media(max-width:520px){{.pad{{padding:24px 20px!important}}.banner{{font-size:30px!important}}.frame{{padding:0!important}}}}</style></head>
<body style="background:#eff3f9;margin:0;color:#233854;font:16px/1.55 Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td class="frame" align="center" style="padding:28px 12px">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:592px;background:#fff;border-radius:18px;text-align:left">
<tr><td class="pad" bgcolor="#081423" style="border-radius:16px 16px 0 0;padding:30px 38px;color:white;background:#081423 linear-gradient(120deg,#081423,#113068)">
<div style="font-size:21px;font-weight:bold;letter-spacing:-.7px">Coresome<span style="color:#87baff">.eu</span></div>
<div style="color:#9fcaff;letter-spacing:2px;font:bold 11px Arial;margin:26px 0 9px">FOUNDING BETA</div>
<div class="banner" style="font:bold 36px/1.14 Arial;letter-spacing:-1.3px">Your first <span style="color:#86c0ff">$10</span> are on us!</div></td></tr>
<tr><td class="pad" style="padding:30px 38px 20px;overflow-wrap:anywhere">
<p style="margin-top:0;font-weight:bold;color:#0c1a31">{esc(greeting)}</p>
<p>{esc(intro)}</p><p>{esc(approved)}</p><p>{esc(gift)}</p><p>{esc(create)}</p>
<div style="margin:22px 0 8px">{cta}</div><div style="font-size:13px;color:#516581">{esc(expiry)}</div>
<p style="font-weight:bold;color:#102852">{esc(activate)}</p><p>{esc(projects)}</p><p>{esc(reply)}</p>
<p>Welcome aboard!</p><p><strong style="color:#10213e">Paul Someșan</strong><br>Founder, Coresome<br><a style="color:#0958cf" href="{esc(origin)}">{esc(origin)}</a></p>
</td></tr><tr><td class="pad" style="border-top:1px solid #e1e9f4;padding:20px 38px 26px;font-size:13px;color:#526682">
{esc(detail)}<br><a style="color:#275495" href="mailto:support@coresome.eu">support@coresome.eu</a> · <a style="color:#275495" href="{esc(terms)}">Offer terms</a>{opt_out}
</td></tr></table></td></tr></table></body></html>"""
    return RenderedEmail(subject, plain, markup)


def render_template(template: str, variables: dict[str, Any], *, base_url: str) -> RenderedEmail:
    name = str(variables.get("display_name") or "Coresome customer").strip()[:120]
    if template == "invoice_delivery":
        customer_name = str(
            variables.get("customer_name") or name or "Coresome customer"
        ).strip()[:200]
        invoice_number = str(
            variables.get("invoice_number") or "invoice"
        ).strip()[:100]
        invoice_date = str(variables.get("invoice_date") or "").strip()[:40]
        credit_usd = str(variables.get("credit_usd") or "0.00").strip()[:32]
        payment_amount = str(variables.get("payment_amount") or "0.00").strip()[:32]
        payment_currency = str(variables.get("payment_currency") or "USD").strip()[:8]
        exchange_rate = str(variables.get("exchange_rate") or "").strip()[:32]
        exchange_date = str(
            variables.get("exchange_rate_publication_date") or ""
        ).strip()[:40]
        tax_amount = str(variables.get("tax_amount") or "0.00").strip()[:32]
        tax_treatment = str(variables.get("tax_treatment") or "").strip()[:240]
        total = str(variables.get("total") or payment_amount).strip()[:32]
        total_currency = str(
            variables.get("total_currency") or payment_currency
        ).strip()[:8]
        billing_url = str(
            variables.get("billing_url")
            or f"{base_url.rstrip('/')}/dashboard/billing"
        ).strip()[:500]
        exchange_line = ""
        if exchange_rate and payment_currency != "USD":
            exchange_line = (
                f"\nOfficial BNR USD/{payment_currency} rate: {exchange_rate}"
                + (f" (published {exchange_date})" if exchange_date else "")
            )
        plain = (
            f"Hello {customer_name},\n\n"
            f"Your payment succeeded and your Coresome invoice is attached.\n\n"
            f"Invoice: {invoice_number}\n"
            f"Invoice date: {invoice_date}\n"
            f"Credits purchased: ${credit_usd} USD\n"
            f"Payment received: {payment_amount} {payment_currency}"
            f"{exchange_line}\n"
            f"Tax: {tax_amount} {payment_currency} — {tax_treatment}\n"
            f"Final total: {total} {total_currency}\n\n"
            f"The original SmartBill invoice PDF is attached as {invoice_number}.pdf.\n"
            f"Sign in to view your invoice, payment history and service credit balance:\n"
            f"{billing_url}\n\n"
            "Coresome Billing"
        )
        rows = [
            ("Invoice", invoice_number),
            ("Invoice date", invoice_date),
            ("Credits purchased", f"${credit_usd} USD"),
            ("Payment received", f"{payment_amount} {payment_currency}"),
        ]
        if exchange_rate and payment_currency != "USD":
            rows.append(
                (
                    f"BNR USD/{payment_currency} rate",
                    exchange_rate + (f" · {exchange_date}" if exchange_date else ""),
                )
            )
        rows.extend(
            [
                ("Tax", f"{tax_amount} {payment_currency}"),
                ("Final total", f"{total} {total_currency}"),
            ]
        )
        table_rows = "".join(
            '<tr>'
            f'<td style="padding:7px 0;color:#66758c">{html.escape(label)}</td>'
            f'<td style="padding:7px 0;text-align:right;font-weight:700">{html.escape(value)}</td>'
            "</tr>"
            for label, value in rows
        )
        html_body = (
            '<p style="line-height:1.65">Your verified payment succeeded. '
            "Your original SmartBill invoice is attached for your records.</p>"
            f'<table role="presentation" style="width:100%;border-collapse:collapse;margin:18px 0">{table_rows}</table>'
            f'<p style="color:#66758c;font-size:12px">{html.escape(tax_treatment)}</p>'
            + _button(billing_url, "Open billing dashboard")
            + f'<p style="color:#66758c;font-size:12px">Attachment: {html.escape(invoice_number)}.pdf</p>'
        )
        return RenderedEmail(
            f"Your Coresome invoice {invoice_number}",
            plain,
            _brand_shell(
                f"Your Coresome invoice {invoice_number}",
                f"Hello {customer_name}, your payment succeeded and your original invoice is attached.",
                html_body,
            ),
        )
    if template == "conversation" and "early_owner_request" in variables:
        title = "New verified Founding Beta request"
        intro = f"{name} verified their email and requested Early Access."
        address = str(variables.get("applicant_email") or "")
        note = "Reply to this email to write to them directly. You can review their request and issue an invitation separately in Coresome."
        review = base_url.rstrip("/") + "/admin?tab=early-access"
        body = f"<p>{html.escape(address)}</p><p>{html.escape(note)}</p>" + _button(review, "Review requests")
        return RenderedEmail(title, f"{intro}\n{address}\n\n{note}\n{review}", _brand_shell(title, intro, body))
    if template == "early_issued":
        return _welcome_invitation(variables, base_url)
    if template in {"early_verify", "early_confirmed", "early_approved"}:
        title, intro, label = {
            "early_verify": (
                "One step closer to Coresome",
                "Verify your email within 24 hours so we can review your Founding Beta request. "
                "Eligible new customers receive $10 in complimentary compute credits after approval, "
                "invitation redemption and account verification. If you didn’t request access, ignore this email.",
                "Verify email",
            ),
            "early_confirmed": (
                "Your Founding Beta request is confirmed",
                "Thanks for verifying your email. We’ll review your request and email you if approved. "
                "Your $10 in complimentary compute credits will be available once you activate your invited account.",
                "",
            ),
            "early_approved": (
                "Your Founding Beta request is approved",
                "We’d love to welcome you to Coresome. Look for your separate invitation, then register "
                "and verify your account to receive $10 in complimentary compute credits.",
                "",
            ),
        }[template]
        origin = base_url.rstrip("/")
        link = origin + "/early-access#verify=" + variables.get("verify", "")
        withdraw = origin + "/early-access#withdraw=" + variables.get("withdraw", "")
        terms = origin + "/legal/en/promotional-credit-invitation-terms"
        body = (_button(link, label) if label else "") + (
            f'<p><a href="{html.escape(terms)}">Offer terms</a> · '
            f'<a href="{html.escape(withdraw)}">Withdraw this request</a></p>'
        )
        return RenderedEmail(
            title, intro + ("\n" + link if label else "") + f"\nOffer terms: {terms}\nWithdraw this request\n{withdraw}",
            _brand_shell(title, intro, body),
        )
    if template == "email_verification":
        token = str(variables.get("token") or "")
        welcome = variables.get("pending_welcome") is True
        link = base_url.rstrip("/") + "/verify-email" + ("#token=" if welcome else "?token=") + token
        intro = f"Hello {name}, verify your Coresome email address using this one-time link."
        if welcome:
            intro += " This activates your $10 in complimentary compute credits for eligible workloads."
        ttl = int(variables.get("verification_ttl", 3600))
        expiry = "This one-time link expires in one hour." if ttl == 3600 else f"This link expires in {ttl} seconds."
        return RenderedEmail(
            "Verify your Coresome email address",
            f"{intro}\n{link}\n\n{expiry}",
            _brand_shell("Verify your email", intro, _button(link, "Verify email") + f'<p>{expiry}</p>'),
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
        if variables.get("welcome_credit") is True:
            intro = f"Hello {name}, your $10 in complimentary compute credits are ready."
            detail = "Sign in to see your expiry date and explore eligible workloads. Credits have no cash value."
            return RenderedEmail(
                "Welcome to Coresome", intro + "\n" + detail,
                _brand_shell("Welcome to Coresome", intro, f"<p>{detail}</p>" + _button(base_url.rstrip("/") + "/login", "Sign in")),
            )
        return RenderedEmail(
            "Welcome to Coresome",
            f"Hello {name},\n\nYour Coresome email is verified. You can now sign in to access your dashboard, review any service credit and launch eligible compute.",
            _brand_shell("Welcome to Coresome", f"Hello {name}, your email address is verified.", '<p style="line-height:1.65">Your account is active. Sign in to access your dashboard, review any service credit and launch eligible compute.</p>'),
        )
    if template == "password_changed":
        return RenderedEmail(
            "Your Coresome password was changed",
            f"Hello {name},\n\nYour Coresome password was changed and existing sessions were revoked. If this was not you, contact support immediately.",
            _brand_shell("Password changed", f"Hello {name}, your Coresome password was changed and existing sessions were revoked.", '<p style="line-height:1.65;color:#b12d3d">If you did not make this change, contact Coresome support immediately and secure your email account.</p>'),
        )
    if template == "legal_notice":
        package_version = str(
            variables.get("package_version") or ""
        ).strip()[:80]
        effective_date = str(
            variables.get("effective_date") or ""
        ).strip()[:40]
        message = str(
            variables.get("message")
            or "Coresome has published updated legal documents."
        ).strip()[:1600]
        review_path = str(
            variables.get("review_path") or "/dashboard/legal"
        ).strip()[:300]
        terms_path = str(
            variables.get("terms_path") or "/legal/en/terms"
        ).strip()[:300]
        privacy_path = str(
            variables.get("privacy_path") or "/legal/en/privacy"
        ).strip()[:300]
        if not all(
            path.startswith("/") and not path.startswith("//")
            for path in (review_path, terms_path, privacy_path)
        ):
            raise ValueError("legal notice paths must be local application paths")
        base = base_url.rstrip("/")
        review_url = f"{base}{review_path}"
        terms_url = f"{base}{terms_path}"
        privacy_url = f"{base}{privacy_path}"
        title = "Coresome legal documents updated"
        effective_text = (
            f" Effective date: {effective_date}." if effective_date else ""
        )
        version_text = (
            f" Version: {package_version}." if package_version else ""
        )
        plain = (
            f"Hello {name},\n\n{message}{version_text}{effective_text}\n\n"
            f"Terms of Service: {terms_url}\n"
            f"Privacy Policy: {privacy_url}\n"
            f"Review and confirm in your account: {review_url}\n\n"
            "Your historical legal acceptances remain recorded and are not rewritten."
        )
        body_html = (
            _html_paragraphs(message)
            + f'<p style="color:#66758c;font-size:12px">{html.escape(version_text.strip())} {html.escape(effective_text.strip())}</p>'
            + f'<p style="line-height:1.65"><a href="{html.escape(terms_url, quote=True)}">Read the Terms of Service</a><br>'
            + f'<a href="{html.escape(privacy_url, quote=True)}">Read the Privacy Policy</a></p>'
            + _button(review_url, "Review updated documents")
            + '<p style="color:#66758c;font-size:12px">Historical acceptance records are preserved.</p>'
        )
        return RenderedEmail(
            title,
            plain,
            _brand_shell(
                title,
                f"Hello {name}, Coresome has published updated legal documents.",
                body_html,
            ),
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
    application_name = variables.get("application_name")
    if application_name:
        deployment_name = f"{application_name} ({deployment_name})"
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
                "Your Coresome workspace failed",
                f"{deployment_name} entered a failed state. Review the instance history for details.",
            ),
            "deployment_stopped": (
                "Your Coresome compute instance was stopped",
                f"{deployment_name} was stopped. Your encrypted workspace is retained under the stop terms of your accepted quote.",
            ),
            "deployment_started": (
                "Your Coresome compute instance was started",
                f"{deployment_name} started again.",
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
        if variables.get("founder_notification"):
            intro = str(
                variables.get("founder_intro")
                or "A new Coresome business event requires your attention."
            ).strip()[:500]
            note = str(variables.get("founder_note") or "").strip()[:1000]
            admin_url = str(
                variables.get("admin_url")
                or f"{base_url.rstrip('/')}/admin?tab=notifications"
            ).strip()[:500]
            test_label = str(variables.get("test_label") or "").strip()[:300]
            rows: list[tuple[str, str]] = []
            raw_rows = variables.get("rows") or []
            if isinstance(raw_rows, list):
                for item in raw_rows[:40]:
                    if isinstance(item, (list, tuple)) and len(item) == 2:
                        label = str(item[0]).strip()[:100]
                        value = str(item[1]).strip()[:800]
                        if label and value:
                            rows.append((label, value))
            plain_parts = ["Coresome founder notification", "", subject, "", intro]
            if test_label:
                plain_parts.extend(["", f"TEST MESSAGE: {test_label}"])
            if message:
                plain_parts.extend(["", message])
            if rows:
                plain_parts.extend(["", "Event details:"])
                plain_parts.extend(f"- {label}: {value}" for label, value in rows)
            if note:
                plain_parts.extend(["", note])
            plain_parts.extend(["", f"Open administration: {admin_url}"])
            html_body = ""
            if test_label:
                html_body += (
                    '<div style="margin:0 0 18px;padding:12px 14px;border:1px solid #e3b341;'
                    'border-radius:9px;background:#fff8df;color:#6b4f00;font-weight:700">'
                    f"TEST MESSAGE: {html.escape(test_label)}</div>"
                )
            if message:
                html_body += _html_paragraphs(message)
            if rows:
                table_rows = "".join(
                    '<tr>'
                    f'<td style="padding:8px 12px 8px 0;color:#66758c;vertical-align:top">{html.escape(label)}</td>'
                    f'<td style="padding:8px 0;text-align:right;font-weight:650;overflow-wrap:anywhere">{html.escape(value)}</td>'
                    "</tr>"
                    for label, value in rows
                )
                html_body += (
                    '<table role="presentation" style="width:100%;border-collapse:collapse;margin:18px 0;'
                    f'border-top:1px solid #dbe5f3;border-bottom:1px solid #dbe5f3">{table_rows}</table>'
                )
            if note:
                html_body += _html_paragraphs(note)
            html_body += _button(admin_url, "Open administration")
            return RenderedEmail(
                subject,
                "\n".join(plain_parts),
                _brand_shell(subject, intro, html_body),
            )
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
        warning_level = str(payload.get("warning_level") or "LOW").upper()
        hourly = str(payload.get("current_hourly_spending_usd") or "0.00")
        runtime = str(payload.get("estimated_runtime") or "")
        resources = payload.get("billable_resources") or []
        if exhausted:
            title = "Coresome service credit exhausted"
        elif warning_level == "CRITICAL":
            title = "Coresome balance supports about one hour or less"
        elif warning_level == "EARLY":
            title = "Coresome balance supports about three hours or less"
        else:
            title = "Coresome service credit is running low"
        resource_lines = [
            str(item).strip()[:200]
            for item in resources
            if str(item).strip()
        ][:12]
        usage_sentence = (
            f"Your current workloads are consuming ${hourly}/hour. "
            f"You have ${available} in available credits"
            + (f", enough for approximately {runtime}." if runtime else ".")
        )
        if exhausted:
            body_text = (
                usage_sentence
                + "\n\nCoresome exhausted the available credit and stopped the running workload resources listed below. "
                "Encrypted storage remains retained and storage billing continues until you add credits or terminate the instance."
            )
        else:
            body_text = (
                usage_sentence
                + "\n\nAdd service credits before the available balance runs out. If the balance reaches zero, running compute stops automatically while encrypted storage remains retained."
            )
        if resource_lines:
            body_text += "\n\nBillable resources:\n" + "\n".join(
                f"- {line}" for line in resource_lines
            )
        resource_html = ""
        if resource_lines:
            resource_html = (
                '<p style="line-height:1.65;margin-bottom:4px"><strong>Billable resources</strong></p>'
                "<ul style=\"line-height:1.65;padding-left:20px\">"
                + "".join(f"<li>{html.escape(item)}</li>" for item in resource_lines)
                + "</ul>"
            )
        return RenderedEmail(
            title,
            f"Hello {display_name},\n\n{body_text}",
            _brand_shell(
                title,
                f"Hello {display_name},",
                _html_paragraphs(body_text.split("\n\nBillable resources:", 1)[0])
                + resource_html
                + _button(f"{base_url.rstrip('/')}/dashboard/billing", "Add credits"),
            ),
        )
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
