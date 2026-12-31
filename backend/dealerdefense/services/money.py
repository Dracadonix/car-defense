from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

CENT = Decimal("0.01")
ZERO = Decimal("0")


def D(value: Any) -> Decimal:
    if value is None:
        return ZERO
    return value if isinstance(value, Decimal) else Decimal(str(value))


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def usd(value: Any) -> str:
    v = cents(D(value))
    text = f"{abs(v):,.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    return f"-${text}" if v < 0 else f"${text}"


def jsonable(value: Any) -> Any:
    """Decimals become strings so JSON columns and API responses never lose cents."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
