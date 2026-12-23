from __future__ import annotations

import hashlib
import hmac
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from commercial.bnr import BNRService, BNRUnavailable, parse_bnr_xml
from commercial.financial_ledger import FinancialLedger, LedgerError
from commercial.money import parse_credit_usd, units_to_display
from commercial.revolut import verify_webhook_signature
from coresome.database import Database


ROOT = Path(__file__).resolve().parents[1]
COMMERCIAL_MIGRATIONS = ROOT / "commercial" / "migrations"

BNR_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<DataSet xmlns="http://www.bnr.ro/xsd">
  <Header><Publisher>National Bank of Romania</Publisher></Header>
  <Body>
    <Subject>Reference exchange rates</Subject>
    <OrigCurrency>RON</OrigCurrency>
    <Cube date="2026-12-18">
      <Rate currency="EUR">5.0810</Rate>
      <Rate currency="USD">4.5965</Rate>
    </Cube>
  </Body>
</DataSet>
"""


class FinancialCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Database(
            Path(self.temporary.name) / "commercial.db",
            COMMERCIAL_MIGRATIONS,
        )
        self.database.migrate()
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                connection.execute(
                    """
                    INSERT INTO users(
                        id, email, display_name, password_hash, role, status,
                        email_verified, created_at, updated_at
                    ) VALUES ('usr-1', 'customer@example.test', 'Customer',
                              'unused', 'customer', 'APPROVED', 1, 1, 1)
                    """
                )
        finally:
            connection.close()
        self.ledger = FinancialLedger(self.database)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _append(self, key: str, units: int, *, allow_negative: bool = False):
        connection = self.database.connect()
        try:
            with self.database.transaction(connection):
                return self.ledger.append(
                    connection,
                    user_id="usr-1",
                    entry_type="CREDIT_PURCHASE" if units > 0 else "GPU_USAGE",
                    amount_units=units,
                    idempotency_key=key,
                    description="test entry",
                    allow_negative=allow_negative,
                    now=100.0,
                )
        finally:
            connection.close()

    def test_exact_money_and_credit_parsing(self) -> None:
        minor, units = parse_credit_usd("50.00")
        self.assertEqual((minor, units), (5000, 5_000_000_000))
        self.assertEqual(units_to_display(units), "50.00000000")
        with self.assertRaises(ValueError):
            parse_credit_usd("50.001")

    def test_real_ledger_is_append_only_and_legacy_simulated_tables_are_retired(self) -> None:
        entry, created = self._append("purchase-1", 5_000_000_000)
        self.assertTrue(created)
        self.assertEqual(entry.balance_after_units, 5_000_000_000)
        duplicate, created_again = self._append("purchase-1", 5_000_000_000)
        self.assertFalse(created_again)
        self.assertEqual(duplicate.id, entry.id)
        connection = self.database.connect()
        try:
            balance = self.ledger.balance_usd(connection, "usr-1")
            self.assertEqual(balance, "50.00000000")
            retired = connection.execute(
                "SELECT count(*) FROM sqlite_master WHERE type = 'table' "
                "AND name IN ('credit_accounts', 'billing_entries')"
            ).fetchone()[0]
            self.assertEqual(retired, 0)
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM archive_simulated_credit_accounts"
                ).fetchone()[0],
                0,
            )
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE real_credit_ledger SET amount_units = 1 WHERE id = ?",
                    (entry.id,),
                )
        finally:
            connection.close()

    def test_concurrent_usage_cannot_overdraw_real_credit(self) -> None:
        self._append("funding", 10_000_000_000)  # $100
        outcomes: list[str] = []
        lock = threading.Lock()

        def charge(index: int) -> None:
            connection = self.database.connect()
            try:
                with self.database.transaction(connection):
                    self.ledger.append(
                        connection,
                        user_id="usr-1",
                        entry_type="GPU_USAGE",
                        amount_units=-7_000_000_000,
                        idempotency_key=f"usage-{index}",
                        description="concurrent test",
                    )
                result = "ok"
            except LedgerError:
                result = "insufficient"
            finally:
                connection.close()
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=charge, args=(index,)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(outcomes), ["insufficient", "ok"])
        connection = self.database.connect()
        try:
            self.assertEqual(self.ledger.balance_usd(connection, "usr-1"), "30.00000000")
        finally:
            connection.close()

    def test_bnr_xml_is_parsed_exactly_and_rejects_entities(self) -> None:
        publication, rate = parse_bnr_xml(BNR_XML)
        self.assertEqual(publication, "2026-12-18")
        self.assertEqual(rate, Decimal("4.5965"))
        with self.assertRaises(BNRUnavailable):
            parse_bnr_xml(b'<!DOCTYPE x [<!ENTITY y "z">]><DataSet/>')
        with self.assertRaises(BNRUnavailable):
            parse_bnr_xml(b"<NotBnr/>")

    def test_bnr_uses_verified_cache_on_weekend_and_rejects_stale_cache(self) -> None:
        clock = [datetime(2026, 12, 18, 15, 0, tzinfo=timezone.utc)]
        service = BNRService(
            self.database,
            fetcher=lambda _url: BNR_XML,
            clock=lambda: clock[0],
            refresh_ttl_seconds=300,
            max_publication_age_days=7,
        )
        initial = service.current_usd_ron()
        self.assertFalse(initial.cache_used)
        self.assertEqual(initial.rate_units, 459_650_000)

        clock[0] = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

        def unavailable(_url: str) -> bytes:
            raise BNRUnavailable("simulated upstream outage")

        service.fetcher = unavailable
        cached = service.current_usd_ron()
        self.assertTrue(cached.cache_used)
        self.assertEqual(cached.publication_date, "2026-12-18")

        clock[0] = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
        with self.assertRaises(BNRUnavailable):
            service.current_usd_ron()

    def test_revolut_webhook_signature_timestamp_and_replay_window(self) -> None:
        secret = "whsec_test_only"
        raw = b'{"event":"ORDER_COMPLETED","order_id":"order-1"}'
        timestamp = "1797772800000"
        digest = hmac.new(
            secret.encode(),
            b"v1." + timestamp.encode() + b"." + raw,
            hashlib.sha256,
        ).hexdigest()
        self.assertTrue(
            verify_webhook_signature(
                raw,
                f"v1=deadbeef,v1={digest}",
                timestamp,
                secret,
                now_ms=int(timestamp),
            )
        )
        self.assertFalse(
            verify_webhook_signature(
                raw,
                f"v1={digest}",
                timestamp,
                secret,
                now_ms=int(timestamp) + 6 * 60 * 1000,
            )
        )
        self.assertFalse(
            verify_webhook_signature(raw, f"v1={digest}", timestamp, "wrong-secret", now_ms=int(timestamp))
        )


if __name__ == "__main__":
    unittest.main()
