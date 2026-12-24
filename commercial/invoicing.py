from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .bnr import BNRService, BNRUnavailable
from .revolut import read_secret_file


class SmartBillError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        code: str = "SMARTBILL_ERROR",
        uncertain: bool = False,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.uncertain = uncertain
        self.retryable = retryable


@dataclass(frozen=True)
class SmartBillConfig:
    base_url: str
    username: str
    token: str
    company_tax_id: str
    series: str
    tax_name: str
    timeout_s: float = 20.0

    def validate(self) -> None:
        parsed = urllib.parse.urlsplit(self.base_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise SmartBillError("SmartBill base URL must be an HTTPS origin")
        if not self.username or not self.token:
            raise SmartBillError("SmartBill credentials are not configured")
        if not self.company_tax_id:
            raise SmartBillError("SmartBill company tax id is not configured")
        if self.series != "CORE":
            raise SmartBillError("Coresome invoices must use the dedicated CORE series")


@dataclass(frozen=True)
class IssuedInvoice:
    external_id: str | None
    number: str
    series: str
    pdf_url: str


def _exact_json(value: Any) -> str:
    """Serialize financial payloads without converting Decimal to binary float."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise SmartBillError("SmartBill payload contains a non-finite decimal")
        return format(value, "f")
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_exact_json(item) for item in value) + "]"
    if isinstance(value, dict):
        encoded: list[str] = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise SmartBillError("SmartBill payload keys must be strings")
            encoded.append(json.dumps(key, ensure_ascii=False) + ":" + _exact_json(item))
        return "{" + ",".join(encoded) + "}"
    raise SmartBillError(f"unsupported SmartBill payload type: {type(value).__name__}")


class SmartBillClient:
    def __init__(self, config: SmartBillConfig, *, opener: Any | None = None) -> None:
        self.config = config
        self.opener = opener or urllib.request.urlopen

    def _authorization(self) -> str:
        raw = f"{self.config.username}:{self.config.token}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _json_request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.config.validate()
        request = urllib.request.Request(
            self.config.base_url.rstrip("/") + path,
            data=_exact_json(payload).encode("utf-8") if payload is not None else None,
            headers={
                "Authorization": self._authorization(),
                "Accept": "application/json",
            } | ({"Content-Type": "application/json"} if payload is not None else {}),
            method=method,
        )
        try:
            with self.opener(request, timeout=self.config.timeout_s) as response:
                raw = response.read(1_048_577)
        except urllib.error.HTTPError as error:
            raw = error.read(65_536)
            try:
                parsed = json.loads(raw.decode("utf-8"))
                error_items = parsed.get("errors") if isinstance(parsed, dict) else None
                first_error = error_items[0] if isinstance(error_items, list) and error_items else {}
                message = str(
                    parsed.get("errorText")
                    or parsed.get("message")
                    or (first_error.get("message") if isinstance(first_error, dict) else "")
                    or ""
                )[:300]
            except Exception:
                message = ""
            raise SmartBillError(
                message or f"SmartBill rejected the request ({error.code})",
                status=error.code,
                code="SMARTBILL_REJECTED",
                uncertain=error.code >= 500,
            ) from error
        except Exception as error:
            raise SmartBillError(
                "SmartBill request outcome is uncertain",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
            ) from error
        if len(raw) > 1_048_576:
            raise SmartBillError(
                "SmartBill returned an oversized response",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
            )
        try:
            result = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SmartBillError(
                "SmartBill returned an uncertain response",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
            ) from error
        if not isinstance(result, dict) or result.get("errorText"):
            raise SmartBillError(
                str(result.get("errorText") if isinstance(result, dict) else "SmartBill error")[:300],
                code="SMARTBILL_REJECTED",
            )
        return result

    def create_invoice(
        self,
        *,
        client: dict[str, Any],
        lines: list[dict[str, Any]],
        currency: str,
        order_reference: str,
        exchange_rate: str | None = None,
    ) -> IssuedInvoice:
        today = datetime.now(timezone.utc).date().isoformat()
        products = []
        tax_notes: list[str] = []
        for line in lines:
            note = str(line.get("tax_note") or "").strip()
            if note and note not in tax_notes:
                tax_notes.append(note)
            tax_percentage = (
                Decimal(int(line.get("tax_rate_basis_points") or 0)) / Decimal(100)
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            product = {
                "name": str(line["name"])[:200],
                "isService": True,
                "quantity": Decimal(1),
                "measuringUnitName": "buc",
                "currency": currency,
                "price": (
                    Decimal(int(line["total_minor"])) / Decimal(100)
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "isTaxIncluded": bool(line.get("tax_inclusive", False)),
                "taxPercentage": tax_percentage,
                "saveToDb": False,
            }
            tax_name = str(
                line.get("smartbill_tax_name") or self.config.tax_name or ""
            ).strip()
            if tax_name:
                product["taxName"] = tax_name
            products.append(product)
        if currency != "RON":
            if not exchange_rate:
                raise SmartBillError(
                    "A reporting exchange rate is required for a foreign-currency SmartBill invoice",
                    code="REPORTING_RATE_REQUIRED",
                )
            try:
                decimal_rate = Decimal(str(exchange_rate))
            except InvalidOperation as error:
                raise SmartBillError(
                    "The reporting exchange rate is invalid",
                    code="REPORTING_RATE_INVALID",
                ) from error
            if not decimal_rate.is_finite() or decimal_rate <= 0:
                raise SmartBillError(
                    "The reporting exchange rate is invalid",
                    code="REPORTING_RATE_INVALID",
                )
        payload = {
            "companyVatCode": self.config.company_tax_id,
            "client": client,
            "issueDate": today,
            "dueDate": today,
            "deliveryDate": today,
            "seriesName": self.config.series,
            "currency": currency,
            "isDraft": False,
            "observations": (
                f"Coresome.eu European GPU Cloud credit order {order_reference}"
                + (" | " + " | ".join(tax_notes) if tax_notes else "")
            )[:500],
            "products": products,
        }
        if currency != "RON":
            payload["exchangeRate"] = Decimal(str(exchange_rate))
        result = self._json_request("POST", "/invoice/v2", payload)
        number = str(result.get("number") or "").strip()
        series = str(result.get("seriesName") or result.get("series") or self.config.series).strip()
        if not number:
            raise SmartBillError(
                "SmartBill response did not contain an invoice number",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
            )
        external_number = f"{series}-{number}"
        pdf_url = str(result.get("documentViewUrl") or "").strip()
        if not pdf_url:
            pdf_url = (
                self.config.base_url.rstrip("/")
                + "/invoice/pdf?"
                + urllib.parse.urlencode(
                    {"cif": self.config.company_tax_id, "seriesname": series, "number": number}
                )
            )
        return IssuedInvoice(
            external_id=str(result.get("documentId") or result.get("id") or "") or None,
            number=external_number,
            series=series,
            pdf_url=pdf_url,
        )

    @staticmethod
    def _split_external_number(external_number: str) -> tuple[str, str]:
        value = str(external_number or "").strip()
        if "-" not in value:
            raise SmartBillError("invoice number is invalid", code="INVALID_INVOICE_NUMBER")
        series, number = value.split("-", 1)
        if series != "CORE" or not number or len(number) > 32 or not number.isalnum():
            raise SmartBillError("invoice number is invalid", code="INVALID_INVOICE_NUMBER")
        return series, number

    def verify_existing_invoice(self, external_number: str, *, expected_total_minor: int) -> IssuedInvoice:
        """Verify a manually reported SmartBill invoice before resolving ambiguity."""
        series, number = self._split_external_number(external_number)
        status = self.invoice_payment_status(f"{series}-{number}")
        observed_total = status["invoice_total_minor"]
        expected_total = (
            Decimal(int(expected_total_minor)) / Decimal(100)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if Decimal(int(observed_total)) / Decimal(100) != expected_total:
            raise SmartBillError(
                "The existing SmartBill invoice total does not match the Coresome payment",
                code="SMARTBILL_TOTAL_MISMATCH",
            )
        return IssuedInvoice(
            external_id=None,
            number=f"{series}-{number}",
            series=series,
            pdf_url=(
                self.config.base_url.rstrip("/")
                + "/invoice/pdf?"
                + urllib.parse.urlencode(
                    {"cif": self.config.company_tax_id, "seriesname": series, "number": number}
                )
            ),
        )

    def invoice_payment_status(self, external_number: str) -> dict[str, Any]:
        """Read SmartBill's authoritative paid/unpaid status without mutating it."""
        series, number = self._split_external_number(external_number)
        query = urllib.parse.urlencode(
            {"cif": self.config.company_tax_id, "seriesname": series, "number": number}
        )
        result = self._json_request("GET", "/invoice/paymentstatus?" + query)
        try:
            total = Decimal(str(result.get("invoiceTotalAmount"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            paid = Decimal(str(result.get("paidAmount"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            unpaid = Decimal(str(result.get("unpaidAmount"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        except (InvalidOperation, ValueError) as error:
            raise SmartBillError(
                "SmartBill returned an invalid invoice payment status",
                code="SMARTBILL_PAYMENT_STATUS_INVALID",
                uncertain=True,
            ) from error
        return {
            "invoice_total_minor": int((total * Decimal(100)).quantize(Decimal("1"))),
            "paid_minor": int((paid * Decimal(100)).quantize(Decimal("1"))),
            "unpaid_minor": int((unpaid * Decimal(100)).quantize(Decimal("1"))),
            "paid": bool(result.get("paid")) or unpaid <= 0,
            "raw_paid": bool(result.get("paid")),
        }

    def record_invoice_collection(
        self,
        external_number: str,
        *,
        issue_date: str,
    ) -> dict[str, Any]:
        """Record an existing card payment against an existing invoice."""
        series, number = self._split_external_number(external_number)
        result = self._json_request(
            "POST",
            "/payment",
            {
                "companyVatCode": self.config.company_tax_id,
                "issueDate": issue_date,
                "type": "Card",
                "useInvoiceDetails": True,
                "invoicesList": [{"seriesName": series, "number": number}],
            },
        )
        reference = str(
            result.get("id")
            or result.get("number")
            or f"CARD:{series}-{number}"
        )[:200]
        return {
            "provider_reference": reference,
            "message": str(result.get("message") or "")[:300],
        }

    def reverse_invoice(self, external_number: str) -> IssuedInvoice:
        """Issue a SmartBill storno document for a full invoice reversal."""
        series, number = self._split_external_number(external_number)
        result = self._json_request(
            "POST",
            "/invoice/reverse",
            {
                "companyVatCode": self.config.company_tax_id,
                "seriesName": series,
                "number": number,
            },
        )
        reverse_series = str(result.get("series") or result.get("seriesName") or series).strip()
        reverse_number = str(result.get("number") or "").strip()
        if not reverse_number:
            raise SmartBillError(
                "SmartBill storno response did not contain an invoice number",
                code="SMARTBILL_UNCERTAIN",
                uncertain=True,
            )
        external = f"{reverse_series}-{reverse_number}"
        pdf_url = str(result.get("documentViewUrl") or "").strip()
        if not pdf_url:
            pdf_url = (
                self.config.base_url.rstrip("/")
                + "/invoice/pdf?"
                + urllib.parse.urlencode(
                    {
                        "cif": self.config.company_tax_id,
                        "seriesname": reverse_series,
                        "number": reverse_number,
                    }
                )
            )
        return IssuedInvoice(
            external_id=str(result.get("documentId") or result.get("id") or "") or None,
            number=external,
            series=reverse_series,
            pdf_url=pdf_url,
        )

    def download_invoice_pdf(self, external_number: str) -> bytes:
        self.config.validate()
        series, number = self._split_external_number(external_number)
        query = urllib.parse.urlencode(
            {"cif": self.config.company_tax_id, "seriesname": series, "number": number}
        )
        # SmartBill documents /invoice/pdf as returning application/octet-stream.
        # The service rejects Accept: application/pdf with HTTP 406 even for a
        # completely valid invoice. Preserve the number as a string so leading
        # zeroes (for example CORE-0001 -> "0001") are never normalized.
        request = urllib.request.Request(
            self.config.base_url.rstrip("/") + "/invoice/pdf?" + query,
            headers={
                "Authorization": self._authorization(),
                "Accept": "application/octet-stream",
            },
        )
        try:
            with self.opener(request, timeout=self.config.timeout_s) as response:
                data = response.read(5 * 1024 * 1024 + 1)
                content_type = ""
                headers = getattr(response, "headers", None)
                if headers is not None:
                    try:
                        content_type = str(headers.get_content_type() or "").lower()
                    except Exception:
                        content_type = str(headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        except urllib.error.HTTPError as error:
            status = int(error.code)
            code = (
                "PDF_TEMPORARY_ERROR"
                if status == 429 or status >= 500
                else "PDF_NOT_AVAILABLE"
                if status in {404, 410}
                else "PDF_REQUEST_REJECTED"
            )
            raise SmartBillError(
                f"SmartBill invoice PDF request returned HTTP {status}",
                status=status,
                code=code,
                retryable=status == 429 or status >= 500,
            ) from error
        except Exception as error:
            raise SmartBillError(
                "SmartBill invoice PDF request failed temporarily",
                code="PDF_TEMPORARY_ERROR",
                retryable=True,
            ) from error
        if content_type and content_type not in {
            "application/octet-stream",
            "application/pdf",
            "application/x-pdf",
        }:
            raise SmartBillError(
                f"SmartBill returned {content_type} instead of an invoice PDF",
                code="PDF_INVALID",
                retryable=True,
            )
        if (
            not data
            or len(data) > 5 * 1024 * 1024
            or not data.startswith(b"%PDF-")
            or b"%%EOF" not in data[-2048:]
        ):
            raise SmartBillError(
                "SmartBill returned invalid invoice PDF content",
                code="PDF_INVALID",
                retryable=True,
            )
        return data


class InvoiceProcessor:
    """Durable, idempotent invoice queue for verified credit purchases."""

    def __init__(
        self,
        database: Any,
        config: dict[str, Any],
        *,
        client: Any | None = None,
        clock: Any | None = None,
        bnr: BNRService | None = None,
    ) -> None:
        self.database = database
        self.config = config
        self.invoicing = config["invoicing"]
        self.clock = clock or time.time
        self._client = client
        self.bnr = bnr or BNRService(
            database, source_url="https://curs.bnr.ro/nbrfxrates.xml"
        )

    def _configured_client(self) -> Any:
        if self._client is not None:
            return self._client
        username = read_secret_file(self.invoicing["username_file"], label="SmartBill username")
        token = read_secret_file(self.invoicing["token_file"], label="SmartBill token")
        self._client = SmartBillClient(
            SmartBillConfig(
                base_url=str(self.invoicing["base_url"]),
                username=username,
                token=token,
                company_tax_id=str(self.invoicing["company_tax_id"]),
                series=str(self.invoicing["series"]),
                tax_name=str(self.invoicing.get("tax_name") or ""),
            )
        )
        return self._client

    @staticmethod
    def customer_tax_treatment_label(
        treatment: str,
        *,
        currency: str,
        tax_minor: int,
        tax_rate_basis_points: int | None = None,
    ) -> str:
        """Return a customer-readable description without internal policy IDs."""
        value = str(treatment or "").upper()
        if "US_OR_NH_NO_GENERAL_SALES_TAX" in value:
            return "No U.S. federal VAT or general state sales tax charged"
        if "NON_EU_BUSINESS_CUSTOMER_SELF_ACCOUNTED" in value:
            return "Customer accounts for applicable local tax under self-assessment"
        if (
            "NON_EU_GLOBAL_NO_LOCAL_TAX_COLLECTED" in value
            or "NON_EU_ELIGIBLE_TERRITORY_NO_DESTINATION_TAX" in value
        ):
            return "No Romanian VAT or destination tax is collected by Coresome for this transaction"
        if "EU_B2C_RO_SMALL_BUSINESS" in value:
            return "No VAT charged under the Romanian small-business exemption"
        if "NON_VAT" in value or "NON-VAT" in value:
            return "Supplier is not registered for VAT; no VAT charged"
        if "REVERSE_CHARGE" in value:
            return "Reverse charge; VAT is accounted for by the customer"
        if int(tax_minor) == 0:
            return "No VAT charged under the approved billing treatment"
        rate = (
            f"{Decimal(int(tax_rate_basis_points)) / Decimal(100):.2f}%"
            if tax_rate_basis_points is not None
            else "the approved rate"
        )
        if "AE" in value and "VAT" in value:
            return f"UAE VAT at {rate}"
        if currency == "RON":
            return f"VAT at {rate} under the approved Romanian treatment"
        return f"Tax at {rate} under the approved treatment for this billing profile"

    @staticmethod
    def _money(minor: int) -> str:
        return f"{Decimal(int(minor)) / Decimal(100):.2f}"

    def _queue_invoice_delivery_row(
        self,
        connection: Any,
        invoice_id: str,
        *,
        now: float,
        deduplication_key: str | None = None,
        delivery_kind: str = "invoice",
    ) -> bool:
        """Queue one durable original-PDF email in the transactional outbox."""
        row = connection.execute(
            """
            SELECT i.*, o.requested_credit_minor, o.checkout_currency,
                   o.checkout_subtotal_minor, o.checkout_tax_minor,
                   o.checkout_total_minor, o.fx_rate_decimal,
                   o.fx_publication_date, o.completed_at AS order_completed_at,
                   u.email AS recipient_email, u.display_name AS user_name
            FROM invoice_records i
            JOIN payment_orders o ON o.id = i.payment_order_id
            JOIN users u ON u.id = i.user_id
            WHERE i.id = ? AND i.status IN ('ISSUED', 'CREDITED')
              AND i.external_number IS NOT NULL
            """,
            (invoice_id,),
        ).fetchone()
        if row is None:
            return False
        try:
            customer = json.loads(row["customer_snapshot_json"] or "{}")
        except (TypeError, json.JSONDecodeError):
            customer = {}
        invoice_client = customer.get("invoice_client") if isinstance(customer, dict) else {}
        if not isinstance(invoice_client, dict):
            invoice_client = {}
        customer_name = str(
            invoice_client.get("name") or row["user_name"] or "Coresome customer"
        ).strip()[:200]
        number = str(row["external_number"]).strip()
        issued_at = float(row["issued_at"] or now)
        invoice_date = datetime.fromtimestamp(issued_at, timezone.utc).strftime("%Y-%m-%d")
        variables = {
            "billing_url": (
                str(self.config.get("public_origin") or "https://coresome.eu").rstrip("/")
                + "/dashboard/billing"
            ),
            "credit_usd": self._money(int(row["requested_credit_minor"])),
            "customer_name": customer_name,
            "exchange_rate": str(row["fx_rate_decimal"] or ""),
            "exchange_rate_publication_date": str(row["fx_publication_date"] or ""),
            "invoice_date": invoice_date,
            "invoice_id": invoice_id,
            "invoice_number": number,
            "payment_amount": self._money(int(row["checkout_total_minor"])),
            "payment_currency": str(row["checkout_currency"] or "USD"),
            "tax_amount": self._money(int(row["checkout_tax_minor"])),
            "tax_treatment": self.customer_tax_treatment_label(
                str(row["tax_treatment"] or ""),
                currency=str(row["checkout_currency"] or "USD"),
                tax_minor=int(row["checkout_tax_minor"]),
            ),
            "total": self._money(int(row["checkout_total_minor"])),
            "total_currency": str(row["checkout_currency"] or "USD"),
        }
        key = deduplication_key or f"invoice-delivery:{invoice_id}:original"
        attachment = [
            {
                "content_type": "application/pdf",
                "filename": f"{number}.pdf",
                "invoice_id": invoice_id,
                "kind": "invoice_pdf",
            }
        ]
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO transactional_email_outbox(
                id, user_id, recipient_email, identity, template, subject,
                variables_json, deduplication_key, status, next_attempt_at,
                message_id, reply_to, headers_json, attachments_json,
                delivery_kind, created_at, updated_at
            ) VALUES (?, ?, ?, 'billing', 'invoice_delivery', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"mail-{uuid.uuid4()}",
                row["user_id"],
                row["recipient_email"],
                f"Your Coresome invoice {number}",
                json.dumps(variables, sort_keys=True),
                key,
                "PENDING_CREDENTIALS",
                now,
                f"<invoice-{uuid.uuid4().hex}@coresome.eu>",
                "billing@coresome.eu",
                "{}",
                json.dumps(attachment, sort_keys=True),
                delivery_kind,
                now,
                now,
            ),
        )
        if inserted.rowcount:
            self._event(
                connection,
                invoice_id,
                "invoice.email_queued" if delivery_kind == "invoice" else "invoice.email_resend_queued",
                "system",
                {"outbox_key": key, "recipient": "billing_account"},
                now,
            )
            return True
        return False

    def issuance_ready(self) -> bool:
        return bool(
            self.invoicing.get("enabled")
            and self.invoicing.get("username_file")
            and self.invoicing.get("token_file")
        )

    def enqueue_for_order(
        self,
        connection: Any,
        order: Any,
        *,
        customer_snapshot: dict[str, Any],
        tax_policy: Any,
        now: float,
    ) -> str:
        existing = connection.execute(
            "SELECT id FROM invoice_records WHERE payment_order_id = ?",
            (order["id"],),
        ).fetchone()
        if existing is not None:
            return str(existing["id"])
        invoice_id = f"inv-{__import__('uuid').uuid4()}"
        status = "QUEUED" if self.issuance_ready() else "PENDING_FISCAL_REVIEW"
        base_name = "Coresome.eu European GPU Cloud USD service credits"
        lines: list[dict[str, Any]] = [
            {
                "name": f"{base_name} — ${int(order['requested_credit_minor']) / 100:.2f}",
                "total_minor": int(order["checkout_subtotal_minor"]),
                "tax_rate_basis_points": int(order["tax_rate_basis_points"]),
                "tax_inclusive": bool(order["tax_inclusive"]),
                "smartbill_tax_name": (
                    str(tax_policy["smartbill_tax_name"] or "").strip()
                    if "smartbill_tax_name" in tax_policy.keys()
                    else ""
                ),
                "tax_note": str(tax_policy["invoice_note"] or "")[:300],
            }
        ]
        connection.execute(
            """
            INSERT INTO invoice_records(
                id, payment_order_id, user_id, provider, company_key, series,
                status, currency, subtotal_minor, tax_minor, total_minor,
                tax_treatment, tax_rate_basis_points, customer_snapshot_json,
                lines_json, reporting_currency, next_attempt_at, created_at,
                updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice_id,
                order["id"],
                order["user_id"],
                "smartbill",
                self.invoicing["company_key"],
                self.invoicing["series"],
                status,
                order["checkout_currency"],
                int(order["checkout_subtotal_minor"]),
                int(order["checkout_tax_minor"]),
                int(order["checkout_total_minor"]),
                order["tax_treatment"],
                int(order["tax_rate_basis_points"]),
                json.dumps(customer_snapshot, sort_keys=True),
                json.dumps(lines, sort_keys=True),
                order["checkout_currency"],
                now if status == "QUEUED" else None,
                now,
                now,
            ),
        )
        self._event(connection, invoice_id, "invoice.queued", "system", {"status": status}, now)
        return invoice_id

    @staticmethod
    def _event(connection: Any, invoice_id: str, event_type: str, actor: str, detail: dict[str, Any], now: float) -> None:
        connection.execute(
            "INSERT INTO invoice_events(invoice_id, event_type, actor, detail_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (invoice_id, event_type, actor, json.dumps(detail, sort_keys=True), now),
        )

    def _claim_due(self, now: float, limit: int) -> list[Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT * FROM invoice_records
                    WHERE status IN ('QUEUED', 'FAILED')
                      AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                      AND (locked_until IS NULL OR locked_until <= ?)
                    ORDER BY created_at ASC LIMIT ?
                    """,
                    (now, now, max(1, min(int(limit), 50))),
                ).fetchall()
                for row in rows:
                    connection.execute(
                        "UPDATE invoice_records SET status = 'SUBMITTING', "
                        "locked_until = ?, updated_at = ? WHERE id = ?",
                        (now + 300, now, row["id"]),
                    )
                return rows
        finally:
            connection.close()

    def process_due(self, *, limit: int = 20) -> dict[str, int]:
        if not self.issuance_ready():
            return {
                "processed": 0,
                "issued": 0,
                "retry": 0,
                "ambiguous": 0,
                "pdf_fetched": 0,
                "pdf_retry": 0,
                "delivery_queued": 0,
                "collections_recorded": 0,
            }
        now = float(self.clock())
        rows = self._claim_due(now, limit)
        result = {
            "processed": len(rows),
            "issued": 0,
            "retry": 0,
            "ambiguous": 0,
            "pdf_fetched": 0,
            "pdf_retry": 0,
            "delivery_queued": 0,
            "collections_recorded": 0,
        }
        if rows:
            try:
                client = self._configured_client()
            except Exception as error:
                for row in rows:
                    self._mark_retry(row, str(error), now)
                    result["retry"] += 1
                client = None
        else:
            client = None
        for row in rows if client is not None else []:
            try:
                customer = json.loads(row["customer_snapshot_json"])
                lines = json.loads(row["lines_json"])
                reporting_rate: str | None = None
                if row["currency"] != "RON":
                    try:
                        bnr_rate = self.bnr.current_usd_ron()
                    except BNRUnavailable as error:
                        raise SmartBillError(
                            "The official reporting exchange rate is unavailable",
                            code="REPORTING_RATE_UNAVAILABLE",
                            retryable=True,
                        ) from error
                    reporting_rate = str(bnr_rate.rate)
                issued = client.create_invoice(
                    client=customer["invoice_client"],
                    lines=lines,
                    currency=row["currency"],
                    order_reference=str(row["payment_order_id"]),
                    exchange_rate=reporting_rate,
                )
            except SmartBillError as error:
                if error.uncertain:
                    self._mark_ambiguous(row, str(error), now)
                    result["ambiguous"] += 1
                else:
                    self._mark_retry(row, str(error), now)
                    result["retry"] += 1
                continue
            except Exception as error:
                self._mark_ambiguous(row, type(error).__name__, now)
                result["ambiguous"] += 1
                continue
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE invoice_records
                        SET status = 'ISSUED', external_id = ?, external_number = ?,
                            external_pdf_url = ?, issued_at = ?, locked_until = NULL,
                            next_attempt_at = NULL, last_error = NULL,
                            reporting_currency = ?,
                            reporting_exchange_rate = ?,
                            reporting_exchange_rate_date = ?,
                            reporting_exchange_rate_source = ?,
                            pdf_status = 'PENDING', pdf_next_attempt_at = ?,
                            pdf_locked_until = NULL, pdf_last_error = NULL,
                            attempt_count = attempt_count + 1, updated_at = ?
                        WHERE id = ? AND status = 'SUBMITTING'
                        """,
                        (
                            issued.external_id,
                            issued.number,
                            issued.pdf_url,
                            now,
                            row["currency"],
                            reporting_rate if row["currency"] != "RON" else None,
                            bnr_rate.publication_date if reporting_rate else None,
                            bnr_rate.source_url if reporting_rate else None,
                            now,
                            now,
                            row["id"],
                        ),
                    )
                    self._event(
                        connection,
                        row["id"],
                        "invoice.issued",
                        "system",
                        {"external_number": issued.number},
                        now,
                    )
                    if self._queue_invoice_delivery_row(
                        connection, str(row["id"]), now=now
                    ):
                        result["delivery_queued"] += 1
                    if self.collection_recording_enabled():
                        self._ensure_collection_row(
                            connection, str(row["id"]), now=now
                        )
            finally:
                connection.close()
            result["issued"] += 1
        pdf_result = self.process_pdf_due(now=now, limit=limit)
        result["pdf_fetched"] = pdf_result["fetched"]
        result["pdf_retry"] = pdf_result["retry"]
        result["delivery_queued"] += self.reconcile_invoice_delivery_queue(now=now)
        collection_result = self.process_collection_due(now=now, limit=limit)
        result["collections_recorded"] = collection_result["recorded"]
        return result

    def _claim_pdf_due(self, now: float, limit: int) -> list[Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT * FROM invoice_records
                    WHERE status IN ('ISSUED', 'CREDITED')
                      AND external_number IS NOT NULL
                      AND pdf_status IN ('PENDING', 'FAILED')
                      AND (pdf_next_attempt_at IS NULL OR pdf_next_attempt_at <= ?)
                      AND (pdf_locked_until IS NULL OR pdf_locked_until <= ?)
                    ORDER BY COALESCE(issued_at, created_at) ASC
                    LIMIT ?
                    """,
                    (now, now, max(1, min(int(limit), 50))),
                ).fetchall()
                for row in rows:
                    connection.execute(
                        """
                        UPDATE invoice_records
                        SET pdf_status = 'FETCHING', pdf_locked_until = ?,
                            pdf_attempt_count = pdf_attempt_count + 1,
                            updated_at = ?
                        WHERE id = ? AND pdf_status IN ('PENDING', 'FAILED')
                        """,
                        (now + 300, now, row["id"]),
                    )
                return rows
        finally:
            connection.close()

    def process_pdf_due(self, *, now: float | None = None, limit: int = 20) -> dict[str, int]:
        current = float(self.clock()) if now is None else float(now)
        rows = self._claim_pdf_due(current, limit)
        result = {"processed": len(rows), "fetched": 0, "retry": 0}
        if not rows:
            return result
        try:
            client = self._configured_client()
        except Exception as error:
            for row in rows:
                self._mark_pdf_retry(row, str(error), current)
                result["retry"] += 1
            return result
        for row in rows:
            try:
                data = client.download_invoice_pdf(str(row["external_number"]))
            except Exception as error:
                self._mark_pdf_retry(row, str(error), current)
                result["retry"] += 1
                continue
            if (
                not data
                or len(data) > 5 * 1024 * 1024
                or not data.startswith(b"%PDF-")
                or b"%%EOF" not in data[-2048:]
            ):
                self._mark_pdf_retry(row, "SmartBill returned invalid invoice PDF content", current)
                result["retry"] += 1
                continue
            digest = hashlib.sha256(data).hexdigest()
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    connection.execute(
                        """
                        UPDATE invoice_records
                        SET pdf_status = 'AVAILABLE', pdf_bytes = ?,
                            pdf_sha256 = ?, pdf_fetched_at = ?,
                            pdf_locked_until = NULL, pdf_next_attempt_at = NULL,
                            pdf_last_error = NULL, updated_at = ?
                        WHERE id = ? AND pdf_status = 'FETCHING'
                        """,
                        (data, digest, current, current, row["id"]),
                    )
                    self._event(
                        connection,
                        str(row["id"]),
                        "invoice.pdf_cached",
                        "system",
                        {"sha256": digest, "size_bytes": len(data)},
                        current,
                    )
                    self._queue_invoice_delivery_row(
                        connection, str(row["id"]), now=current
                    )
            finally:
                connection.close()
            result["fetched"] += 1
        return result

    def _mark_pdf_retry(self, row: Any, error: str, now: float) -> None:
        attempt = int(row["pdf_attempt_count"] or 0) + 1
        base = max(15, int(self.invoicing.get("pdf_retry_base_seconds", 30)))
        maximum = max(base, int(self.invoicing.get("retry_max_seconds", 21600)))
        delay = min(maximum, base * (2 ** min(max(0, attempt - 1), 10)))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE invoice_records
                    SET pdf_status = 'FAILED', pdf_locked_until = NULL,
                        pdf_next_attempt_at = ?, pdf_last_error = ?,
                        updated_at = ?
                    WHERE id = ? AND pdf_status = 'FETCHING'
                    """,
                    (now + delay, str(error)[:400], now, row["id"]),
                )
                self._event(
                    connection,
                    str(row["id"]),
                    "invoice.pdf_retry_scheduled",
                    "system",
                    {"attempt": attempt, "delay_s": delay},
                    now,
                )
        finally:
            connection.close()

    def reconcile_invoice_delivery_queue(self, *, now: float | None = None) -> int:
        current = float(self.clock()) if now is None else float(now)
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT i.id FROM invoice_records i
                WHERE i.status IN ('ISSUED', 'CREDITED')
                  AND i.external_number IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM transactional_email_outbox e
                      WHERE e.deduplication_key = ('invoice-delivery:' || i.id || ':original')
                  )
                ORDER BY COALESCE(i.issued_at, i.created_at) ASC LIMIT 100
                """
            ).fetchall()
        finally:
            connection.close()
        queued = 0
        for row in rows:
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    if self._queue_invoice_delivery_row(
                        connection, str(row["id"]), now=current
                    ):
                        queued += 1
            finally:
                connection.close()
        return queued

    def collection_recording_enabled(self) -> bool:
        return bool(self.invoicing.get("record_collection"))

    def _ensure_collection_row(
        self,
        connection: Any,
        invoice_id: str,
        *,
        now: float,
    ) -> bool:
        invoice = connection.execute(
            "SELECT total_minor, currency FROM invoice_records WHERE id = ?",
            (invoice_id,),
        ).fetchone()
        if invoice is None:
            return False
        inserted = connection.execute(
            """
            INSERT OR IGNORE INTO invoice_collections(
                id, invoice_id, provider, status, amount_minor, currency,
                next_attempt_at, created_at, updated_at
            ) VALUES (?, ?, 'smartbill', 'PENDING', ?, ?, ?, ?, ?)
            """,
            (
                f"col-{uuid.uuid4()}",
                invoice_id,
                int(invoice["total_minor"]),
                str(invoice["currency"]),
                now,
                now,
                now,
            ),
        )
        return bool(inserted.rowcount)

    def reconcile_collection_queue(self, *, now: float | None = None) -> int:
        if not self.collection_recording_enabled():
            return 0
        current = float(self.clock()) if now is None else float(now)
        connection = self.database.connect()
        try:
            rows = connection.execute(
                """
                SELECT i.id FROM invoice_records i
                WHERE i.status IN ('ISSUED', 'CREDITED')
                  AND i.external_number IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM invoice_collections c WHERE c.invoice_id = i.id
                  )
                ORDER BY COALESCE(i.issued_at, i.created_at) ASC LIMIT 100
                """
            ).fetchall()
            queued = 0
            with self.database.transaction(connection):
                for row in rows:
                    if self._ensure_collection_row(
                        connection, str(row["id"]), now=current
                    ):
                        queued += 1
            return queued
        finally:
            connection.close()

    def _claim_collection_due(self, now: float, limit: int) -> list[Any]:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                rows = connection.execute(
                    """
                    SELECT * FROM invoice_collections
                    WHERE status IN ('PENDING', 'FAILED', 'RECORDING', 'VERIFYING', 'UNCERTAIN')
                      AND (next_attempt_at IS NULL OR next_attempt_at <= ?)
                      AND (locked_until IS NULL OR locked_until <= ?)
                    ORDER BY created_at ASC LIMIT ?
                    """,
                    (now, now, max(1, min(int(limit), 50))),
                ).fetchall()
                for row in rows:
                    connection.execute(
                        """
                        UPDATE invoice_collections
                        SET status = CASE WHEN status = 'RECORDING' THEN 'UNCERTAIN' ELSE status END,
                            locked_until = ?, attempt_count = attempt_count + 1,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (now + 300, now, row["id"]),
                    )
                return rows
        finally:
            connection.close()

    def _finish_collection(
        self,
        collection_id: str,
        invoice_id: str,
        *,
        status: str,
        evidence: dict[str, Any],
        provider_reference: str | None,
        error: str | None,
        next_attempt_at: float | None,
        now: float,
    ) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE invoice_collections
                    SET status = ?, evidence_json = ?, provider_reference = ?,
                        last_error = ?, next_attempt_at = ?, locked_until = NULL,
                        recorded_at = CASE WHEN ? = 'RECORDED' THEN ? ELSE recorded_at END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        json.dumps(evidence, sort_keys=True),
                        provider_reference,
                        error[:400] if error else None,
                        next_attempt_at,
                        status,
                        now,
                        now,
                        collection_id,
                    ),
                )
                self._event(
                    connection,
                    invoice_id,
                    f"invoice.collection_{status.lower()}",
                    "system",
                    {
                        "provider_reference": provider_reference,
                        "paid_minor": evidence.get("paid_minor"),
                        "unpaid_minor": evidence.get("unpaid_minor"),
                    },
                    now,
                )
        finally:
            connection.close()

    def process_collection_due(
        self, *, now: float | None = None, limit: int = 20
    ) -> dict[str, int]:
        current = float(self.clock()) if now is None else float(now)
        self.reconcile_collection_queue(now=current)
        if not self.collection_recording_enabled():
            return {"processed": 0, "recorded": 0, "uncertain": 0, "retry": 0}
        rows = self._claim_collection_due(current, limit)
        result = {"processed": len(rows), "recorded": 0, "uncertain": 0, "retry": 0}
        if not rows:
            return result
        try:
            client = self._configured_client()
        except Exception as error:
            for row in rows:
                self._finish_collection(
                    row["id"], row["invoice_id"], status="FAILED", evidence={},
                    provider_reference=None, error=str(error),
                    next_attempt_at=current + max(60, int(self.invoicing.get("collection_retry_seconds", 300))),
                    now=current,
                )
                result["retry"] += 1
            return result
        for row in rows:
            connection = self.database.connect()
            try:
                invoice = connection.execute(
                    "SELECT * FROM invoice_records WHERE id = ?",
                    (row["invoice_id"],),
                ).fetchone()
            finally:
                connection.close()
            if invoice is None or not invoice["external_number"]:
                continue
            try:
                status = client.invoice_payment_status(str(invoice["external_number"]))
            except SmartBillError as error:
                next_status = (
                    "UNCERTAIN" if str(row["status"]) in {"RECORDING", "VERIFYING", "UNCERTAIN"}
                    else "FAILED"
                )
                self._finish_collection(
                    row["id"], row["invoice_id"], status=next_status,
                    evidence={}, provider_reference=None, error=str(error),
                    next_attempt_at=current + max(60, int(self.invoicing.get("collection_retry_seconds", 300))),
                    now=current,
                )
                result["uncertain" if next_status == "UNCERTAIN" else "retry"] += 1
                continue
            if int(status["invoice_total_minor"]) != int(row["amount_minor"]):
                self._finish_collection(
                    row["id"], row["invoice_id"], status="FAILED",
                    evidence=status, provider_reference=None,
                    error="SmartBill invoice total does not match the recorded payment",
                    next_attempt_at=None, now=current,
                )
                result["retry"] += 1
                continue
            if status["paid"] and int(status["paid_minor"]) >= int(row["amount_minor"]):
                self._finish_collection(
                    row["id"], row["invoice_id"], status="RECORDED",
                    evidence=status,
                    provider_reference=f"CARD:{invoice['external_number']}",
                    error=None, next_attempt_at=None, now=current,
                )
                result["recorded"] += 1
                continue
            # A prior uncertain POST is reconciled read-only. It is never
            # submitted again because SmartBill has no provider idempotency
            # key for /payment.
            if str(row["status"]) in {"RECORDING", "UNCERTAIN", "VERIFYING"}:
                self._finish_collection(
                    row["id"], row["invoice_id"], status="UNCERTAIN",
                    evidence=status, provider_reference=None,
                    error="Collection outcome is awaiting SmartBill reconciliation",
                    next_attempt_at=current + max(300, int(self.invoicing.get("collection_retry_seconds", 300))),
                    now=current,
                )
                result["uncertain"] += 1
                continue
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    claimed = connection.execute(
                        """
                        UPDATE invoice_collections
                        SET status = 'RECORDING', locked_until = ?, updated_at = ?
                        WHERE id = ? AND status IN ('PENDING', 'FAILED')
                        """,
                        (current + 300, current, row["id"]),
                    )
            finally:
                connection.close()
            if claimed.rowcount != 1:
                continue
            issue_date = datetime.fromtimestamp(
                float(invoice["issued_at"] or current), timezone.utc
            ).strftime("%Y-%m-%d")
            try:
                posted = client.record_invoice_collection(
                    str(invoice["external_number"]), issue_date=issue_date
                )
            except SmartBillError as error:
                next_status = "UNCERTAIN" if error.uncertain else "FAILED"
                self._finish_collection(
                    row["id"], row["invoice_id"], status=next_status,
                    evidence=status, provider_reference=None, error=str(error),
                    next_attempt_at=current + max(60, int(self.invoicing.get("collection_retry_seconds", 300))),
                    now=current,
                )
                result["uncertain" if next_status == "UNCERTAIN" else "retry"] += 1
                continue
            try:
                verified = client.invoice_payment_status(str(invoice["external_number"]))
            except SmartBillError:
                verified = status
            if verified["paid"] and int(verified["paid_minor"]) >= int(row["amount_minor"]):
                self._finish_collection(
                    row["id"], row["invoice_id"], status="RECORDED",
                    evidence={"before": status, "after": verified, "response": posted},
                    provider_reference=posted["provider_reference"],
                    error=None, next_attempt_at=None, now=current,
                )
                result["recorded"] += 1
            else:
                self._finish_collection(
                    row["id"], row["invoice_id"], status="VERIFYING",
                    evidence={"before": status, "after": verified, "response": posted},
                    provider_reference=posted["provider_reference"],
                    error="SmartBill accepted the collection; payment status verification is pending",
                    next_attempt_at=current + max(60, int(self.invoicing.get("collection_retry_seconds", 300))),
                    now=current,
                )
                result["retry"] += 1
        return result

    def _mark_retry(self, row: Any, error: str, now: float) -> None:
        attempt = int(row["attempt_count"]) + 1
        base = max(30, int(self.invoicing.get("retry_base_seconds", 300)))
        maximum = max(base, int(self.invoicing.get("retry_max_seconds", 21600)))
        delay = min(maximum, base * (2 ** min(attempt - 1, 10)))
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE invoice_records
                    SET status = 'FAILED', attempt_count = ?, next_attempt_at = ?,
                        locked_until = NULL, last_error = ?, updated_at = ?
                    WHERE id = ? AND status = 'SUBMITTING'
                    """,
                    (attempt, now + delay, error[:400], now, row["id"]),
                )
                self._event(connection, row["id"], "invoice.retry_scheduled", "system", {"attempt": attempt, "delay_s": delay}, now)
        finally:
            connection.close()

    def _mark_ambiguous(self, row: Any, error: str, now: float) -> None:
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    UPDATE invoice_records
                    SET status = 'AMBIGUOUS', attempt_count = attempt_count + 1,
                        locked_until = NULL, last_error = ?, updated_at = ?
                    WHERE id = ? AND status = 'SUBMITTING'
                    """,
                    (error[:400], now, row["id"]),
                )
                self._event(connection, row["id"], "invoice.reconciliation_required", "system", {"reason": error[:200]}, now)
        finally:
            connection.close()

    def download_pdf(self, invoice_id: str) -> tuple[bytes, str]:
        connection = self.database.connect()
        try:
            row = connection.execute(
                """
                SELECT pdf_status, pdf_bytes, pdf_sha256
                FROM invoice_records
                WHERE id = ? AND status IN ('ISSUED', 'CREDITED')
                """,
                (invoice_id,),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise SmartBillError("invoice PDF is not available", code="PDF_NOT_AVAILABLE")
        if row["pdf_status"] != "AVAILABLE" or row["pdf_bytes"] is None:
            raise SmartBillError(
                "Your invoice is being prepared.",
                code="PDF_PENDING",
                retryable=row["pdf_status"] in {"PENDING", "FETCHING", "FAILED"},
            )
        data = bytes(row["pdf_bytes"])
        digest = hashlib.sha256(data).hexdigest()
        if (
            not data.startswith(b"%PDF-")
            or b"%%EOF" not in data[-2048:]
            or not row["pdf_sha256"]
            or str(row["pdf_sha256"]) != digest
        ):
            raise SmartBillError(
                "The cached invoice PDF failed integrity verification",
                code="PDF_CACHE_CORRUPT",
            )
        return data, digest

    def queue_resend(
        self,
        connection: Any,
        invoice_id: str,
        *,
        actor: str,
        now: float,
    ) -> bool:
        key = f"invoice-delivery:{invoice_id}:resend:{uuid.uuid4()}"
        queued = self._queue_invoice_delivery_row(
            connection,
            invoice_id,
            now=now,
            deduplication_key=key,
            delivery_kind="invoice_resend",
        )
        if queued:
            self._event(
                connection,
                invoice_id,
                "invoice.email_resend_queued",
                actor,
                {"outbox_key": key},
                now,
            )
        return queued

    def resolve_ambiguous(
        self,
        invoice_id: str,
        *,
        external_number: str,
        evidence: str,
        actor: str,
    ) -> dict[str, Any]:
        if not self.issuance_ready():
            raise SmartBillError("Invoice processing is disabled by the fiscal gate", code="INVOICING_GATED")
        evidence = str(evidence or "").strip()
        if len(evidence) < 12 or len(evidence) > 500:
            raise SmartBillError(
                "Record the manual SmartBill reconciliation evidence",
                code="RECONCILIATION_EVIDENCE_REQUIRED",
            )
        connection = self.database.connect()
        try:
            row = connection.execute(
                "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            raise SmartBillError("Invoice not found", code="INVOICE_NOT_FOUND")
        if row["status"] != "AMBIGUOUS":
            raise SmartBillError("Only an ambiguous invoice can be resolved manually", code="INVOICE_NOT_AMBIGUOUS")
        client = self._configured_client()
        try:
            issued = client.verify_existing_invoice(
                external_number,
                expected_total_minor=int(row["total_minor"]),
            )
        except SmartBillError:
            raise
        now = float(self.clock())
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                conflict = connection.execute(
                    "SELECT id FROM invoice_records WHERE external_number = ? AND id <> ?",
                    (issued.number, invoice_id),
                ).fetchone()
                if conflict is not None:
                    raise SmartBillError(
                        "That SmartBill invoice is already associated with another payment",
                        code="INVOICE_NUMBER_CONFLICT",
                    )
                connection.execute(
                    """
                    UPDATE invoice_records
                    SET status = 'ISSUED', external_id = ?, external_number = ?,
                        external_pdf_url = ?, issued_at = ?, locked_until = NULL,
                        next_attempt_at = NULL, last_error = NULL,
                        pdf_status = 'PENDING', pdf_next_attempt_at = ?,
                        pdf_locked_until = NULL, pdf_last_error = NULL,
                        resolution_evidence = ?, resolved_by = ?, resolved_at = ?,
                        updated_at = ?
                    WHERE id = ? AND status = 'AMBIGUOUS'
                    """,
                    (
                        issued.external_id,
                        issued.number,
                        issued.pdf_url,
                        now,
                        now,
                        evidence,
                        actor[:200],
                        now,
                        now,
                        invoice_id,
                    ),
                )
                self._event(
                    connection,
                    invoice_id,
                    "invoice.manually_reconciled",
                    actor,
                    {"external_number": issued.number, "evidence": evidence[:200]},
                    now,
                )
                self._queue_invoice_delivery_row(connection, invoice_id, now=now)
                updated = connection.execute(
                    "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
                ).fetchone()
                return dict(updated)
        finally:
            connection.close()
