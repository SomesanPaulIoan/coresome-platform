from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


UNITS_PER_USD = 100_000_000  # 1e-8 USD, the authoritative internal precision
USD_QUANTUM = Decimal("0.00000001")
CREDIT_QUANTUM = Decimal("0.01")


class MoneyError(ValueError):
    pass


def as_decimal(value: Any, *, label: str = "amount") -> Decimal:
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, bool):
        raise MoneyError(f"{label} must be a decimal number")
    else:
        text = str(value).strip()
        if not text:
            raise MoneyError(f"{label} is required")
        try:
            result = Decimal(text)
        except (InvalidOperation, ValueError) as error:
            raise MoneyError(f"{label} must be a decimal number") from error
    if not result.is_finite():
        raise MoneyError(f"{label} must be finite")
    return result


def usd_to_units(value: Any, *, label: str = "USD amount") -> int:
    amount = as_decimal(value, label=label)
    scaled = amount * Decimal(UNITS_PER_USD)
    if scaled != scaled.to_integral_value():
        raise MoneyError(f"{label} exceeds the supported 8-decimal precision")
    return int(scaled)


def units_to_usd(units: int) -> Decimal:
    return (Decimal(int(units)) / Decimal(UNITS_PER_USD)).quantize(
        USD_QUANTUM, rounding=ROUND_HALF_UP
    )


def units_to_decimal(units: int) -> Decimal:
    return Decimal(int(units)) / Decimal(UNITS_PER_USD)


def units_to_display(units: int, digits: int = 8) -> str:
    quantum = Decimal(1).scaleb(-digits)
    return format(units_to_decimal(units).quantize(quantum, rounding=ROUND_HALF_UP), "f")


def parse_credit_usd(value: Any) -> tuple[int, int]:
    """Return (USD cents, internal USD units) for a customer purchase amount."""
    amount = as_decimal(value, label="credit amount")
    quantized = amount.quantize(CREDIT_QUANTUM, rounding=ROUND_HALF_UP)
    if amount != quantized:
        raise MoneyError("credit amount may have at most two decimal places")
    minor = int(quantized * 100)
    return minor, minor * 1_000_000


def minor_to_units(minor: int) -> int:
    return int(minor) * 1_000_000


def multiply_minor(amount_minor: int, rate: Decimal) -> int:
    """Convert a minor-unit amount with an exact exchange rate and half-up rounding."""
    return int(
        (Decimal(int(amount_minor)) * rate).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def format_minor(minor: int, currency: str) -> str:
    amount = (Decimal(int(minor)) / Decimal(100)).quantize(
        CREDIT_QUANTUM, rounding=ROUND_HALF_UP
    )
    return f"{amount:.2f} {currency}"
