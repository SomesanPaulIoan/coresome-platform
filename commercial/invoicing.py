from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .revolut import read_secret_file


class SmartBillError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        code: str = "SMARTBILL_ERROR",
        uncertain: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.uncertain = uncertain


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

    def create_invoice(self, *, client: dict[str, Any], lines: list[dict[str, Any]], currency: str, order_reference: str) -> IssuedInvoice:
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
                "isTaxIncluded": False,
                "taxPercentage": tax_percentage,
                "saveToDb": False,
            }
            if self.config.tax_name:
                product["taxName"] = self.config.tax_name
            products.append(product)
        payload = {
            "companyVatCode": self.config.company_tax_id,
            "client": client,
            "issueDate": today,
            "dueDate": today,
            "deliveryDate": today,
            "seriesName": self.config.series,
            "isDraft": False,
            "observations": (
                f"Coresome.eu European GPU Cloud credit order {order_reference}"
                + (" | " + " | ".join(tax_notes) if tax_notes else "")
            )[:500],
            "products": products,
        }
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
        query = urllib.parse.urlencode(
            {"cif": self.config.company_tax_id, "seriesname": series, "number": number}
        )
        result = self._json_request("GET", "/invoice/paymentstatus?" + query)
        raw_total = result.get("invoiceTotalAmount")
        try:
            observed_total = Decimal(str(raw_total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError) as error:
            raise SmartBillError(
                "SmartBill returned an invalid invoice total",
                code="SMARTBILL_TOTAL_INVALID",
                uncertain=True,
            ) from error
        expected_total = (
            Decimal(int(expected_total_minor)) / Decimal(100)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if observed_total != expected_total:
            raise SmartBillError(
                "The existing SmartBill invoice total does not match the Coresome payment",
                code="SMARTBILL_TOTAL_MISMATCH",
            )
        self.download_invoice_pdf(f"{series}-{number}")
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
        request = urllib.request.Request(
            self.config.base_url.rstrip("/") + "/invoice/pdf?" + query,
            headers={"Authorization": self._authorization(), "Accept": "application/pdf"},
        )
        try:
            with self.opener(request, timeout=self.config.timeout_s) as response:
                data = response.read(5 * 1024 * 1024 + 1)
        except Exception as error:
            raise SmartBillError("invoice PDF download failed", code="PDF_UNAVAILABLE") from error
        if len(data) > 5 * 1024 * 1024 or not data.startswith(b"%PDF-"):
            raise SmartBillError("SmartBill returned an invalid invoice PDF", code="PDF_INVALID")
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
    ) -> None:
        self.database = database
        self.config = config
        self.invoicing = config["invoicing"]
        self.clock = clock or time.time
        self._client = client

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

    def issuance_ready(self) -> bool:
        return bool(
            self.invoicing.get("enabled")
            and self.invoicing.get("fiscal_gate_approved")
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
                "tax_note": str(tax_policy["invoice_note"] or "")[:300],
            }
        ]
        connection.execute(
            """
            INSERT INTO invoice_records(
                id, payment_order_id, user_id, provider, company_key, series,
                status, currency, subtotal_minor, tax_minor, total_minor,
                tax_treatment, tax_rate_basis_points, customer_snapshot_json,
                lines_json, next_attempt_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            return {"processed": 0, "issued": 0, "retry": 0, "ambiguous": 0}
        now = float(self.clock())
        rows = self._claim_due(now, limit)
        result = {"processed": len(rows), "issued": 0, "retry": 0, "ambiguous": 0}
        if not rows:
            return result
        try:
            client = self._configured_client()
        except Exception as error:
            for row in rows:
                self._mark_retry(row, str(error), now)
                result["retry"] += 1
            return result
        for row in rows:
            try:
                customer = json.loads(row["customer_snapshot_json"])
                lines = json.loads(row["lines_json"])
                issued = client.create_invoice(
                    client=customer["invoice_client"],
                    lines=lines,
                    currency=row["currency"],
                    order_reference=str(row["payment_order_id"]),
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
                            attempt_count = attempt_count + 1, updated_at = ?
                        WHERE id = ? AND status = 'SUBMITTING'
                        """,
                        (
                            issued.external_id,
                            issued.number,
                            issued.pdf_url,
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
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO billing_notification_events(
                            id, user_id, kind, deduplication_key, payload_json,
                            status, created_at
                        ) VALUES (?, ?, 'INVOICE_ISSUED', ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
                        """,
                        (
                            f"notif-{__import__('uuid').uuid4()}",
                            row["user_id"],
                            f"invoice:{row['id']}",
                            json.dumps({"invoice_id": row["id"], "number": issued.number}),
                            now,
                        ),
                    )
            finally:
                connection.close()
            result["issued"] += 1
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
                "SELECT * FROM invoice_records WHERE id = ? AND status IN ('ISSUED', 'CREDITED')",
                (invoice_id,),
            ).fetchone()
        finally:
            connection.close()
        if row is None or not row["external_number"]:
            raise SmartBillError("invoice PDF is not available", code="PDF_NOT_AVAILABLE")
        data = self._configured_client().download_invoice_pdf(str(row["external_number"]))
        return data, hashlib.sha256(data).hexdigest()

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
                        resolution_evidence = ?, resolved_by = ?, resolved_at = ?,
                        updated_at = ?
                    WHERE id = ? AND status = 'AMBIGUOUS'
                    """,
                    (
                        issued.external_id,
                        issued.number,
                        issued.pdf_url,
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
                connection.execute(
                    """
                    INSERT OR IGNORE INTO billing_notification_events(
                        id, user_id, kind, deduplication_key, payload_json,
                        status, created_at
                    ) VALUES (?, ?, 'INVOICE_ISSUED', ?, ?, 'PENDING_EMAIL_CREDENTIALS', ?)
                    """,
                    (
                        f"notif-{__import__('uuid').uuid4()}",
                        row["user_id"],
                        f"invoice:{invoice_id}",
                        json.dumps({"invoice_id": invoice_id, "number": issued.number}),
                        now,
                    ),
                )
                updated = connection.execute(
                    "SELECT * FROM invoice_records WHERE id = ?", (invoice_id,)
                ).fetchone()
                return dict(updated)
        finally:
            connection.close()
