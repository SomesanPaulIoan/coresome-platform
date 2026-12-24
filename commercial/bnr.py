from __future__ import annotations

import hashlib
import re
import ssl
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Callable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


BNR_XML_URL = "https://curs.bnr.ro/nbrfxrates.xml"
BNR_MAX_BYTES = 2 * 1024 * 1024
BNR_RATE_SCALE = 100_000_000
BNR_FETCH_TTL_SECONDS = 6 * 3600
BNR_MAX_PUBLICATION_AGE_DAYS = 7


class BNRUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class BNRRate:
    currency: str
    publication_date: str
    rate: Decimal
    rate_units: int
    source_url: str
    retrieved_at: float
    response_sha256: str
    cache_used: bool = False


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_bnr_rates_xml(raw: bytes) -> tuple[str, dict[str, Decimal]]:
    if not raw or len(raw) > BNR_MAX_BYTES:
        raise BNRUnavailable("BNR response size is invalid")
    upper = raw[:4096].upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise BNRUnavailable("BNR XML declarations with entities are not allowed")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise BNRUnavailable("BNR returned invalid XML") from error
    if _local_name(root.tag) != "DataSet":
        raise BNRUnavailable("BNR XML root element is invalid")
    candidates: dict[date, dict[str, Decimal]] = {}
    for cube in root.iter():
        if _local_name(cube.tag) != "Cube" or not cube.attrib.get("date"):
            continue
        try:
            published = date.fromisoformat(cube.attrib["date"])
        except ValueError:
            continue
        for rate_node in list(cube):
            currency = str(rate_node.attrib.get("currency") or "").strip().upper()
            if _local_name(rate_node.tag) != "Rate" or not re.fullmatch(r"[A-Z]{3}", currency):
                continue
            multiplier = Decimal(rate_node.attrib.get("multiplier") or "1")
            try:
                value = Decimal((rate_node.text or "").strip()) * multiplier
            except (InvalidOperation, ValueError):
                continue
            if not value.is_finite() or value <= Decimal("0.000001") or value >= Decimal("1000000"):
                continue
            if currency == "USD" and not (Decimal("0.1") <= value < Decimal("100")):
                continue
            candidates.setdefault(published, {})[currency] = value
    if not candidates:
        raise BNRUnavailable("BNR XML does not contain valid exchange rates")
    published = max(candidates)
    rates = candidates[published]
    if not rates:
        raise BNRUnavailable("BNR XML does not contain valid exchange rates")
    return published.isoformat(), rates


def parse_bnr_xml(raw: bytes) -> tuple[str, Decimal]:
    published, rates = parse_bnr_rates_xml(raw)
    value = rates.get("USD")
    if value is None:
        raise BNRUnavailable("BNR XML does not contain a valid USD/RON rate")
    return published, value


def _fetch_bnr(url: str, timeout: float = 15.0) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "curs.bnr.ro" or parsed.port not in (None, 443):
        raise BNRUnavailable("BNR source URL is not the official HTTPS endpoint")
    context = ssl.create_default_context()
    if hasattr(ssl, "TLSVersion"):
        context.minimum_version = ssl.TLSVersion.TLSv1_2
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/xml,text/xml;q=0.9",
            "User-Agent": "Coresome-BNR/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            content_type = response.headers.get_content_type()
            if content_type not in {"application/xml", "text/xml"}:
                raise BNRUnavailable("BNR returned an unexpected content type")
            data = response.read(BNR_MAX_BYTES + 1)
    except BNRUnavailable:
        raise
    except Exception as error:
        raise BNRUnavailable("BNR exchange-rate source is unavailable") from error
    if len(data) > BNR_MAX_BYTES:
        raise BNRUnavailable("BNR response exceeds the accepted size")
    return data


fetch_bnr_xml = _fetch_bnr


class BNRService:
    def __init__(
        self,
        database: Any,
        *,
        source_url: str = BNR_XML_URL,
        fetcher: Callable[[str], bytes] | None = None,
        clock: Callable[[], datetime] | None = None,
        refresh_ttl_seconds: int = BNR_FETCH_TTL_SECONDS,
        max_publication_age_days: int = BNR_MAX_PUBLICATION_AGE_DAYS,
    ) -> None:
        self.database = database
        self.source_url = source_url
        self.fetcher = fetcher or _fetch_bnr
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.refresh_ttl_seconds = max(300, int(refresh_ttl_seconds))
        self.max_publication_age_days = max(1, int(max_publication_age_days))

    def _now(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def _cached_latest(self, connection: Any) -> BNRRate | None:
        row = connection.execute(
            """
            SELECT * FROM bnr_exchange_rates
            WHERE currency = 'USD'
            ORDER BY publication_date DESC, retrieved_at DESC LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return BNRRate(
            currency="USD",
            publication_date=str(row["publication_date"]),
            rate=Decimal(str(row["rate_ron_per_usd"])),
            rate_units=int(row["rate_units"]),
            source_url=str(row["source_url"]),
            retrieved_at=float(row["retrieved_at"]),
            response_sha256=str(row["response_sha256"]),
            cache_used=True,
        )

    def _validate_freshness(self, publication_date: str, now: datetime) -> None:
        try:
            published = date.fromisoformat(publication_date)
        except ValueError as error:
            raise BNRUnavailable("BNR publication date is invalid") from error
        local_today = now.astimezone(ZoneInfo("Europe/Bucharest")).date()
        if published > local_today + timedelta(days=1):
            raise BNRUnavailable("BNR publication date is in the future")
        if (local_today - published).days > self.max_publication_age_days:
            raise BNRUnavailable("BNR exchange rate is unexpectedly stale")

    def _store(self, connection: Any, *, publication_date: str, rate: Decimal, raw: bytes, now: datetime) -> BNRRate:
        rate_units = int((rate * Decimal(BNR_RATE_SCALE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        digest = hashlib.sha256(raw).hexdigest()
        retrieved_at = now.timestamp()
        connection.execute(
            """
            INSERT INTO bnr_exchange_rates(
                id, currency, publication_date, rate_ron_per_usd, rate_units,
                source_url, retrieved_at, response_sha256
            ) VALUES (?, 'USD', ?, ?, ?, ?, ?, ?)
            """,
            (
                f"bnr-{int(retrieved_at * 1_000_000)}-{digest[:12]}",
                publication_date,
                format(rate, "f"),
                rate_units,
                self.source_url,
                retrieved_at,
                digest,
            ),
        )
        return BNRRate(
            currency="USD",
            publication_date=publication_date,
            rate=rate,
            rate_units=rate_units,
            source_url=self.source_url,
            retrieved_at=retrieved_at,
            response_sha256=digest,
            cache_used=False,
        )

    def current_usd_ron(self) -> BNRRate:
        now = self._now()
        connection = self.database.connect()
        try:
            cached = self._cached_latest(connection)
            if cached is not None and now.timestamp() - cached.retrieved_at < self.refresh_ttl_seconds:
                self._validate_freshness(cached.publication_date, now)
                cached = BNRRate(**{**cached.__dict__, "cache_used": True})
                return cached
            try:
                raw = self.fetcher(self.source_url)
                publication_date, rate = parse_bnr_xml(raw)
                self._validate_freshness(publication_date, now)
                with self.database.transaction(connection):
                    return self._store(
                        connection,
                        publication_date=publication_date,
                        rate=rate,
                        raw=raw,
                        now=now,
                    )
            except BNRUnavailable:
                if cached is None:
                    raise
                # A verified previously published rate may cover weekends and
                # public holidays. Never substitute an estimated value.
                self._validate_freshness(cached.publication_date, now)
                return BNRRate(**{**cached.__dict__, "cache_used": True})
        finally:
            connection.close()
