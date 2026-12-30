"""Market value estimate from comparable listings, with stated confidence.

Asking prices are not sale prices: results describe advertised inventory only.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from .money import cents, usd

MIN_COMPS = 3


@dataclass(frozen=True)
class Comp:
    id: str
    price: Decimal
    year: int | None
    trim: str | None
    mileage: int | None
    condition: str | None
    last_seen_at: datetime | None = None
    dealer: str | None = None
    vin: str | None = None


@dataclass(frozen=True)
class Subject:
    price: Decimal | None
    year: int | None
    trim: str | None
    mileage: int | None
    condition: str | None
    msrp: Decimal | None = None
    vin: str | None = None


def _norm(s: str | None) -> str:
    return " ".join((s or "").lower().split())


def _same_condition(a: str | None, b: str | None) -> bool:
    return (a == "new") == (b == "new")


def _quantile(values: list[float], q: float) -> float:
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _slope_per_mile(comps: list[Comp]) -> float | None:
    """Theil-Sen slope: the median of pairwise slopes, so single outliers do not steer it."""
    pts = [(c.mileage, float(c.price)) for c in comps if c.mileage is not None]
    slopes = [(p2 - p1) / (m2 - m1) for i, (m1, p1) in enumerate(pts) for m2, p2 in pts[i + 1 :] if abs(m2 - m1) >= 1000]
    if len(pts) < 8 or len(slopes) < 10:
        return None
    return max(min(statistics.median(slopes), 0.0), -0.75)


def analyze_market(subject: Subject, comps: list[Comp], now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    steps: list[str] = []
    pool = [c for c in comps if c.price > 0 and _same_condition(c.condition, subject.condition) and (not c.vin or c.vin != subject.vin)]
    same_year = [c for c in pool if c.year == subject.year]
    if len(same_year) >= 5:
        pool = same_year
        steps.append(f"Used {len(pool)} listings from the same model year.")
    else:
        pool = [c for c in pool if c.year and subject.year and abs(c.year - subject.year) <= 1]
        steps.append(f"Fewer than 5 same-year listings, so adjacent model years are included ({len(pool)} listings).")
    trim_matches = [c for c in pool if _norm(c.trim) == _norm(subject.trim)] if subject.trim else []
    if len(trim_matches) >= 5:
        pool = trim_matches
        steps.append(f"Narrowed to {len(pool)} listings with the same trim.")

    slope = _slope_per_mile(pool) if subject.mileage is not None and subject.condition != "new" else None
    adjusted: list[tuple[Comp, float]] = []
    for c in pool:
        price = float(c.price)
        if slope is not None and c.mileage is not None and subject.mileage is not None:
            price += slope * (subject.mileage - c.mileage)
        adjusted.append((c, price))
    if slope is not None:
        steps.append(f"Adjusted each price by {usd(round(abs(slope), 2))} per mile of mileage difference, measured from these listings.")
    elif subject.condition != "new":
        steps.append("Too few listings with mileage to measure a mileage adjustment, so none is applied.")

    if len(adjusted) >= 6:
        vals = [p for _, p in adjusted]
        q1, q3 = _quantile(vals, 0.25), _quantile(vals, 0.75)
        band = 3 * (q3 - q1)
        kept = [(c, p) for c, p in adjusted if q1 - band <= p <= q3 + band]
        if len(kept) < len(adjusted):
            steps.append(f"Left out {len(adjusted) - len(kept)} extreme prices.")
        adjusted = kept

    comparables = [
        {
            "id": c.id, "price": c.price, "adjusted_price": cents(Decimal(str(round(p, 2)))), "year": c.year, "trim": c.trim,
            "mileage": c.mileage, "dealer": c.dealer,
        }
        for c, p in sorted(adjusted, key=lambda x: x[1])
    ]
    if len(adjusted) < MIN_COMPS:
        return {
            "verdict": "insufficient_data",
            "headline": "Not enough comparable listings to judge this price",
            "reasons": [f"Found {len(adjusted)} comparable listings. At least {MIN_COMPS} are needed."],
            "confidence": {"level": "none", "score": 0, "factors": []},
            "estimate": None, "range_low": None, "range_high": None, "sample_size": len(adjusted),
            "comparables": comparables, "steps": steps, "basis": "advertised_prices",
        }

    values = [p for _, p in adjusted]
    mid, low, high = statistics.median(values), _quantile(values, 0.25), _quantile(values, 0.75)
    # A very tight market would flag trivial differences, so the fair band is at least +/-3%.
    low, high = min(low, mid * 0.97), max(high, mid * 1.03)
    confidence = _confidence(subject, [c for c, _ in adjusted], (high - low) / mid, slope, now)
    verdict, headline, reasons = _verdict(subject, mid, low, high, len(values))
    return {
        "verdict": verdict, "headline": headline, "reasons": reasons, "confidence": confidence,
        "estimate": cents(Decimal(str(round(mid, 2)))), "range_low": cents(Decimal(str(round(low, 2)))),
        "range_high": cents(Decimal(str(round(high, 2)))), "sample_size": len(values),
        "comparables": comparables, "steps": steps, "basis": "advertised_prices",
    }


def _confidence(s: Subject, comps: list[Comp], spread: float, slope: float | None, now: datetime) -> dict[str, Any]:
    n = len(comps)
    trim_share = sum(_norm(c.trim) == _norm(s.trim) for c in comps) / n if s.trim else 0
    fresh = [c for c in comps if c.last_seen_at and (now - c.last_seen_at).days <= 14]
    mileage_ok = s.condition == "new" or slope is not None
    factors: list[dict[str, Any]] = [
        {"name": "Number of listings", "score": min(n / 15, 1.0), "weight": 0.35, "detail": f"{n} comparable listings"},
        {"name": "Trim match", "score": trim_share, "weight": 0.25, "detail": f"{trim_share:.0%} share the same trim" if s.trim else "Trim unknown"},
        {"name": "Price agreement", "score": max(0.0, 1 - spread / 0.4), "weight": 0.2, "detail": f"Middle half spans {spread:.0%} of the estimate"},
        {"name": "Freshness", "score": len(fresh) / n, "weight": 0.1, "detail": f"{len(fresh)} of {n} seen in the last 14 days"},
        {"name": "Mileage adjustment", "score": 1.0 if mileage_ok else 0.0, "weight": 0.1, "detail": "Applied or not needed" if mileage_ok else "Not possible with this data"},
    ]
    score = sum(f["score"] * f["weight"] for f in factors)
    level = "high" if score >= 0.7 and n >= 10 else "medium" if score >= 0.45 and n >= 5 else "low"
    return {"level": level, "score": round(score, 2), "factors": [{**f, "score": round(f["score"], 2)} for f in factors]}


def _verdict(s: Subject, mid: float, low: float, high: float, n: int) -> tuple[str, str, list[str]]:
    if s.price is None:
        return "no_price", "The dealer has not advertised a price", ["Ask for a written out-the-door price."]
    price = float(s.price)
    diff = price - mid
    pct = diff / mid
    reasons = [f"The asking price of {usd(s.price)} is {usd(round(abs(diff)))} ({abs(pct):.1%}) {'above' if diff >= 0 else 'below'} the middle of {n} comparable listings."]
    if s.msrp:
        over = s.price - s.msrp
        if over > 0:
            reasons.append(f"It is {usd(over)} above MSRP. MSRP alone does not decide the verdict, because the comparable listings already show what this market is asking.")
        elif over < 0:
            reasons.append(f"It is {usd(-over)} below MSRP. That is an advertised discount, not proof of a good price.")
    if pct <= -0.25:
        reasons.append("A price this far below similar cars can mean conditions, missing fees, a title or damage issue, or an error. Ask for the out-the-door price in writing and check the history.")
        return "potentially_misleading", "Unusually low: check for conditions", reasons
    if pct >= 0.30:
        reasons.append("This is far outside the other listings. Check for equipment, mileage or trim differences the data does not show.")
        return "inconsistent", "Out of line with comparable cars", reasons
    if price < low:
        return "underpriced", "Priced below most comparable cars", reasons
    if price > high:
        return "overpriced", "Priced above most comparable cars", reasons
    reasons.append(f"The usual range for these listings is {usd(round(low))} to {usd(round(high))}.")
    return "fair", "In line with comparable cars", reasons
