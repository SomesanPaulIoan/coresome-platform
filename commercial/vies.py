from __future__ import annotations

import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Callable


VIES_ENDPOINT = "https://ec.europa.eu/taxation_customs/vies/services/checkVatService"
SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
VIES_NS = "urn:ec.europa.eu:taxud:vies:services:checkVat:types"


class VIESError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class VIESResult:
    valid: bool
    country_code: str
    vat_number: str
    request_date: str


def normalize_vat_id(country_code: str, vat_id: str) -> tuple[str, str]:
    country = str(country_code or "").strip().upper()
    normalized = re.sub(r"[\s.-]+", "", str(vat_id or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise VIESError("INVALID_VAT_COUNTRY", "VAT country code is invalid")
    allowed_prefixes = {"GR": {"EL", "GR"}}.get(country, {country})
    if (
        normalized[:2] not in allowed_prefixes
        or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,13}", normalized)
    ):
        raise VIESError(
            "INVALID_VAT_ID",
            "VAT identification number does not match the billing country",
        )
    return country, normalized[2:]


class VIESClient:
    """Official VIES SOAP client that retains only validity metadata.

    The returned member-state name and address are deliberately discarded. VIES
    is consulted only to corroborate a VAT identifier supplied for a legitimate
    billing purpose, and full identity data is therefore never persisted or
    emitted in logs.
    """

    def __init__(
        self,
        *,
        endpoint: str = VIES_ENDPOINT,
        timeout_seconds: float = 8.0,
        opener: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self.endpoint = endpoint
        self.timeout_seconds = max(1.0, float(timeout_seconds))
        self.opener = opener

    def verify(self, country_code: str, vat_id: str) -> VIESResult:
        country, number = normalize_vat_id(country_code, vat_id)
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
            'xmlns:urn="urn:ec.europa.eu:taxud:vies:services:checkVat:types">'
            '<soapenv:Header/><soapenv:Body><urn:checkVat>'
            f'<urn:countryCode>{country}</urn:countryCode>'
            f'<urn:vatNumber>{number}</urn:vatNumber>'
            '</urn:checkVat></soapenv:Body></soapenv:Envelope>'
        ).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": '"urn:ec.europa.eu:taxud:vies:services:checkVat:types#checkVat"',
                "Accept": "text/xml",
            },
        )
        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                raw = response.read(512 * 1024 + 1)
        except urllib.error.HTTPError as error:
            if error.code == 400:
                raise VIESError("VIES_INVALID_VAT_ID", "VIES rejected the VAT identifier") from error
            raise VIESError("VIES_UNAVAILABLE", "VIES is temporarily unavailable") from error
        except Exception as error:
            raise VIESError("VIES_UNAVAILABLE", "VIES is temporarily unavailable") from error
        if not raw or len(raw) > 512 * 1024:
            raise VIESError("VIES_UNAVAILABLE", "VIES returned an invalid response")
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as error:
            raise VIESError("VIES_UNAVAILABLE", "VIES returned an invalid response") from error
        fault = root.find(f".//{{{SOAP_ENV}}}Fault")
        if fault is not None:
            raise VIESError("VIES_UNAVAILABLE", "VIES is temporarily unavailable")
        response_node = root.find(f".//{{{VIES_NS}}}checkVatResponse")
        if response_node is None:
            raise VIESError("VIES_UNAVAILABLE", "VIES returned an unexpected response")
        valid = (response_node.findtext(f"{{{VIES_NS}}}valid") or "").strip().lower()
        request_date = (response_node.findtext(f"{{{VIES_NS}}}requestDate") or "").strip()
        if valid not in {"true", "false"} or not request_date:
            raise VIESError("VIES_UNAVAILABLE", "VIES returned an incomplete response")
        return VIESResult(
            valid=valid == "true",
            country_code=country,
            vat_number=number,
            request_date=request_date,
        )

