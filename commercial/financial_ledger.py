from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from typing import Any

from .money import units_to_decimal, units_to_display, units_to_usd


ENTRY_TYPES = {
    "CREDIT_PURCHASE",
    "GPU_USAGE",
    "STORAGE_USAGE",
    "PROMOTIONAL_CREDIT",
    "ADMIN_ADJUSTMENT",
    "REFUND",
    "CHARGEBACK",
    "CORRECTION",
    "REVERSAL",
}


class LedgerError(RuntimeError):
    pass


@dataclass(frozen=True)
class LedgerEntry:
    id: str
    user_id: str
    entry_type: str
    amount_units: int
    balance_after_units: int
    idempotency_key: str
    reference_type: str | None
    reference_id: str | None
    description: str
    metadata: dict[str, Any]
    created_by: str
    created_at: float


class FinancialLedger:
    """Append-only USD service-credit ledger backed by exact 1e-8 USD units."""

    def __init__(self, database: Any) -> None:
        self.database = database

    @staticmethod
    def balance_units(connection: Any, user_id: str) -> int:
        row = connection.execute(
            "SELECT COALESCE(SUM(amount_units), 0) AS balance_units "
            "FROM real_credit_ledger WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return int(row["balance_units"]) if row is not None else 0

    @staticmethod
    def balance_usd(connection: Any, user_id: str) -> str:
        return units_to_display(FinancialLedger.balance_units(connection, user_id))

    def append(
        self,
        connection: Any,
        *,
        user_id: str,
        entry_type: str,
        amount_units: int,
        idempotency_key: str,
        description: str,
        reference_type: str | None = None,
        reference_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        created_by: str = "system",
        allow_negative: bool = False,
        now: float | None = None,
    ) -> tuple[LedgerEntry, bool]:
        if entry_type not in ENTRY_TYPES:
            raise LedgerError("unsupported ledger entry type")
        if amount_units == 0:
            raise LedgerError("ledger amount cannot be zero")
        if not idempotency_key or len(idempotency_key) > 240:
            raise LedgerError("ledger idempotency key is required and bounded")
        existing = connection.execute(
            "SELECT * FROM real_credit_ledger WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing is not None:
            if (
                str(existing["user_id"]) != user_id
                or str(existing["entry_type"]) != entry_type
                or int(existing["amount_units"]) != int(amount_units)
            ):
                raise LedgerError("ledger idempotency key conflicts with an existing entry")
            return self._row(existing), False
        current = self.balance_units(connection, user_id)
        after = current + int(amount_units)
        if after < 0 and not allow_negative:
            raise LedgerError("insufficient real credit balance")
        entry_id = f"led-{uuid.uuid4()}"
        timestamp = time.time() if now is None else float(now)
        safe_metadata = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"))
        connection.execute(
            """
            INSERT INTO real_credit_ledger(
                id, user_id, entry_type, amount_units, balance_after_units,
                idempotency_key, reference_type, reference_id, description,
                metadata_json, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                user_id,
                entry_type,
                int(amount_units),
                after,
                idempotency_key,
                reference_type,
                reference_id,
                description[:500],
                safe_metadata,
                created_by[:200],
                timestamp,
            ),
        )
        row = connection.execute(
            "SELECT * FROM real_credit_ledger WHERE id = ?", (entry_id,)
        ).fetchone()
        return self._row(row), True

    @staticmethod
    def _row(row: Any) -> LedgerEntry:
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except (TypeError, ValueError):
            metadata = {}
        return LedgerEntry(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            entry_type=str(row["entry_type"]),
            amount_units=int(row["amount_units"]),
            balance_after_units=int(row["balance_after_units"]),
            idempotency_key=str(row["idempotency_key"]),
            reference_type=row["reference_type"],
            reference_id=row["reference_id"],
            description=str(row["description"]),
            metadata=metadata if isinstance(metadata, dict) else {},
            created_by=str(row["created_by"]),
            created_at=float(row["created_at"]),
        )

    def public_entry(self, entry: LedgerEntry, *, iso: Any) -> dict[str, Any]:
        return {
            "id": entry.id,
            "entry_type": entry.entry_type,
            "amount_usd": float(units_to_usd(entry.amount_units)),
            "amount_exact": units_to_display(entry.amount_units),
            "balance_after_usd": float(units_to_usd(entry.balance_after_units)),
            "balance_after_exact": units_to_display(entry.balance_after_units),
            "reference_type": entry.reference_type,
            "reference_id": entry.reference_id,
            "description": entry.description,
            "created_at": iso(entry.created_at),
        }

    def entries_for_user(
        self, connection: Any, user_id: str, *, limit: int = 200
    ) -> list[Any]:
        return connection.execute(
            """
            SELECT * FROM real_credit_ledger
            WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?
            """,
            (user_id, max(1, min(int(limit), 500))),
        ).fetchall()

    @staticmethod
    def daily_series(connection: Any, user_id: str, *, days: int = 30) -> list[dict[str, Any]]:
        rows = connection.execute(
            """
            SELECT created_at, entry_type, amount_units
            FROM real_credit_ledger
            WHERE user_id = ?
              AND created_at >= ?
            """,
            (user_id, time.time() - max(1, min(int(days), 366)) * 86_400),
        ).fetchall()
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            day = __import__("datetime").datetime.fromtimestamp(
                float(row["created_at"]), tz=__import__("datetime").timezone.utc
            ).strftime("%Y-%m-%d")
            bucket = grouped.setdefault(
                day,
                {
                    "date": day,
                    "purchases_usd": 0.0,
                    "gpu_usage_usd": 0.0,
                    "storage_usage_usd": 0.0,
                    "other_usd": 0.0,
                },
            )
            amount = units_to_usd(int(row["amount_units"]))
            value = float(amount)
            kind = str(row["entry_type"])
            if kind == "CREDIT_PURCHASE":
                bucket["purchases_usd"] += value
            elif kind == "GPU_USAGE":
                bucket["gpu_usage_usd"] += abs(value)
            elif kind == "STORAGE_USAGE":
                bucket["storage_usage_usd"] += abs(value)
            else:
                bucket["other_usd"] += value
        return [
            {
                key: (round(value, 8) if isinstance(value, float) else value)
                for key, value in item.items()
            }
            for _, item in sorted(grouped.items())
        ]
