"""State tax and fee rules. Data lives in data/state_rules.json with its sources and confidence."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from .money import ZERO, D, cents

DATA = Path(__file__).resolve().parent.parent / "data" / "state_rules.json"


@lru_cache
def rules() -> dict[str, Any]:
    return json.loads(DATA.read_text())


def state_rule(state: str | None) -> dict[str, Any] | None:
    return rules()["states"].get((state or "").upper())


def trade_in_tax_credit(state: str | None, allowance: Decimal, on: date | None = None) -> tuple[Decimal, str]:
    """How much of a trade-in allowance comes off the taxable amount, and why."""
    rule = state_rule(state)
    if allowance <= 0:
        return ZERO, "No trade-in entered."
    if rule is None:
        return ZERO, "State not set, so no trade-in tax credit is assumed."
    if not rule["trade_in_credit"]:
        return ZERO, f"{rule['name']} is listed as taxing the full price before the trade-in."
    caps = rule.get("trade_in_credit_cap")
    if caps:
        year = str((on or date.today()).year)  # noqa: DTZ011 - a tax year, not a timestamp
        known = caps.get(year) or caps[max(caps)]
        suffix = "" if year in caps else f" The {year} cap is not in our data, so the latest known cap is used."
        return min(allowance, D(known)), f"{rule['name']} caps the trade-in tax credit at ${known}.{suffix}"
    return allowance, f"{rule['name']} is listed as taxing the price after the trade-in."


def sales_tax(state: str | None, taxable: Decimal, rate: Decimal) -> tuple[Decimal, list[str]]:
    rule = state_rule(state) or {}
    notes = []
    tax = cents(max(taxable, ZERO) * rate)
    if rule.get("tax_cap") and tax > D(rule["tax_cap"]):
        tax = cents(D(rule["tax_cap"]))
        notes.append(f"{rule['name']} caps this tax at ${rule['tax_cap']}.")
    return tax, notes


def base_rate(state: str | None, price: Decimal) -> Decimal | None:
    rule = state_rule(state)
    if rule is None or rule["tax_rate"] is None:
        return None
    high = rule.get("high_price_rate")
    if high and price > D(high["over"]):
        return D(high["rate"])
    return D(rule["tax_rate"])


def check_doc_fee(state: str | None, amount: Decimal) -> dict[str, Any]:
    """Compares a documentation fee with the published cap. Disagreeing sources never yield a firm verdict."""
    rule = state_rule(state)
    if rule is None:
        return {"status": "unknown", "text": "Set your state to compare this fee with any state cap."}
    cap = rule.get("doc_fee_cap")
    if cap is None:
        return {
            "status": "no_cap",
            "text": f"No documentation fee cap is listed for {rule['name']}. The dealer sets this fee, and you can negotiate the vehicle price to offset it.",
        }
    low, high = D(cap["low"]), D(cap["high"]) if cap["high"] else None
    if cap["confidence"] == "agreed" and amount > low:
        return {
            "status": "over_cap",
            "over_by": amount - low,
            "text": f"Published sources list a {rule['name']} documentation fee cap of ${low}. This fee is ${amount - low} higher. Ask the dealer for the rule that allows it, and check with the state.",
        }
    if amount <= low:
        return {"status": "within_cap", "text": f"At or below the lowest published {rule['name']} cap of ${low}."}
    if high is not None and amount > high:
        return {
            "status": "over_cap",
            "over_by": amount - high,
            "text": f"Published {rule['name']} caps range from ${low} to ${high}, and this fee is above both. Confirm the current figure with the state.",
        }
    return {
        "status": "uncertain",
        "text": f"Published sources disagree on the current {rule['name']} cap (${low} is one figure, and some states adjust it each year). Confirm the current figure with the state.",
    }
