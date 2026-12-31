"""Trade-in evaluation, kept separate from the purchase price on purpose."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from .money import ZERO, cents, usd


class TradeOffer(BaseModel):
    source: str = Field(min_length=1, max_length=120)
    kind: Literal["dealer", "instant_offer", "private_party", "guide"] = "dealer"
    amount: Decimal = Field(ge=0, le=2_000_000)
    # Same dealer, same purchase car: price with and without the trade reveals shifting.
    purchase_price_with_trade: Decimal | None = Field(None, gt=0)
    purchase_price_without_trade: Decimal | None = Field(None, gt=0)


class TradeVehicle(BaseModel):
    vin: str | None = Field(None, pattern=r"^[A-HJ-NPR-Za-hj-npr-z0-9]{17}$")
    year: int | None = Field(None, ge=1950, le=2100)
    make: str | None = Field(None, max_length=60)
    model: str | None = Field(None, max_length=80)
    trim: str | None = Field(None, max_length=120)
    mileage: int | None = Field(None, ge=0, le=1_000_000)
    condition: Literal["excellent", "good", "fair", "poor"] | None = None
    accident_history: Literal["none", "minor", "major", "unknown"] = "unknown"
    service_history: Literal["complete", "partial", "none", "unknown"] = "unknown"
    modifications: str | None = Field(None, max_length=500)


def evaluate_trade_in(offers: list[TradeOffer], loan_balance: Decimal, market: dict[str, Any] | None) -> dict[str, Any]:
    alerts: list[dict[str, Any]] = []
    rows = []
    wholesale = [o for o in offers if o.kind in ("dealer", "instant_offer")]
    for o in offers:
        effective, shift = o.amount, None
        if o.purchase_price_with_trade is not None and o.purchase_price_without_trade is not None:
            shift = o.purchase_price_with_trade - o.purchase_price_without_trade
            effective = o.amount - max(shift, ZERO)
            if shift > 0:
                alerts.append(
                    {
                        "code": "price_shift",
                        "severity": "high" if shift >= 500 else "medium",
                        "title": f"{o.source} raises the car's price when you trade in",
                        "explanation": f"The purchase price goes up by {usd(shift)} with a trade-in, so the {usd(o.amount)} allowance is really worth {usd(effective)}.",
                        "evidence": [
                            f"Price without trade-in: {usd(o.purchase_price_without_trade)}",
                            f"Price with trade-in: {usd(o.purchase_price_with_trade)}",
                        ],
                        "impact": shift,
                    }
                )
        rows.append({**o.model_dump(), "effective_value": cents(effective), "price_shift": shift, "equity": cents(effective - loan_balance)})
    best = max((r for r in rows if r["kind"] in ("dealer", "instant_offer")), key=lambda r: r["effective_value"], default=None)
    asking = market.get("estimate") if market else None
    if best and asking and best["effective_value"] > Decimal(str(market["range_high"])):  # type: ignore[index]
        alerts.append(
            {
                "code": "allowance_above_market",
                "severity": "medium",
                "title": "The best offer is above retail asking prices",
                "explanation": "An allowance above what similar cars are listed for can mean the extra is recovered in the price of the car you are buying. Ask for the purchase price without a trade-in.",
                "evidence": [f"Offer: {usd(best['effective_value'])}", f"Usual asking range tops out at {usd(market['range_high'])}"],  # type: ignore[index]
                "impact": None,
            }
        )
    if len(wholesale) == 1:
        alerts.append({"code": "single_offer", "severity": "info", "title": "Only one offer to compare", "explanation": "Get at least one offer from a buyer that is not selling you a car.", "evidence": ["1 dealer or instant offer entered"], "impact": None})
    value = best["effective_value"] if best else None
    equity = None if value is None else cents(value - loan_balance)
    return {
        "offers": sorted(rows, key=lambda r: r["effective_value"], reverse=True),
        "best_offer": best,
        "loan_balance": cents(loan_balance),
        "equity": equity,
        "negative_equity": None if equity is None else cents(max(-equity, ZERO)),
        "market": market,
        "alerts": alerts,
        "notes": [
            "Dealer offers are normally below private-party and retail asking prices, because the dealer has to recondition and resell the car.",
            "Negotiate the purchase price first, then the trade-in, and keep both amounts itemized.",
        ],
    }
