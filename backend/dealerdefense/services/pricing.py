"""Out-the-door price calculation. Every figure is returned with the formula that produced it."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from .fees import classify_charge
from .money import ZERO, cents, usd
from .state_rules import base_rate, rules, sales_tax, state_rule, trade_in_tax_credit

Money = Decimal


class ChargeIn(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    amount: Money = Field(ge=-1_000_000, le=1_000_000, max_digits=12, decimal_places=2)
    kind: Literal["fee", "accessory", "product", "government"] = "fee"
    taxable: bool | None = None


class OtdInput(BaseModel):
    vehicle_price: Money = Field(gt=0, le=5_000_000, max_digits=12, decimal_places=2)
    msrp: Money | None = Field(None, gt=0, le=5_000_000)
    dealer_discount: Money = Field(ZERO, ge=0)
    manufacturer_incentives: Money = Field(ZERO, ge=0)
    regional_incentives: Money = Field(ZERO, ge=0)
    incentives_reduce_tax: bool = False
    doc_fee: Money = Field(ZERO, ge=0)
    registration: Money = Field(ZERO, ge=0)
    delivery: Money = Field(ZERO, ge=0)
    charges: list[ChargeIn] = Field(default_factory=list, max_length=60)
    state: str | None = Field(None, pattern=r"^[A-Za-z]{2}$")
    tax_rate_override: Decimal | None = Field(None, ge=0, le=Decimal("0.2"))
    local_tax_rate: Decimal = Field(ZERO, ge=0, le=Decimal("0.1"))
    trade_in_allowance: Money = Field(ZERO, ge=0)
    trade_in_payoff: Money = Field(ZERO, ge=0)
    down_payment: Money = Field(ZERO, ge=0)


def calculate_otd(data: OtdInput, on: date | None = None) -> dict[str, Any]:
    lines: list[dict[str, Any]] = []
    assumptions: list[str] = []

    def add(label: str, amount: Decimal, group: str, formula: str, taxable: bool, **extra: Any) -> None:
        lines.append({"label": label, "amount": cents(amount), "group": group, "formula": formula, "taxable": taxable, **extra})

    add("Vehicle price", data.vehicle_price, "vehicle", "As entered", True)
    if data.dealer_discount:
        add("Dealer discount", -data.dealer_discount, "vehicle", "As entered", True)
    incentives = data.manufacturer_incentives + data.regional_incentives
    if incentives:
        add("Manufacturer and regional incentives", -incentives, "incentive", "Manufacturer + regional", data.incentives_reduce_tax)
        if not data.incentives_reduce_tax:
            assumptions.append("Incentives are treated as not reducing sales tax, which is the common rule. Some states differ.")
    if data.delivery:
        add("Delivery", data.delivery, "fee", "As entered", True, **_cls("Delivery", data.delivery, data.state))
    if data.doc_fee:
        add("Documentation fee", data.doc_fee, "fee", "As entered", True, **_cls("Documentation fee", data.doc_fee, data.state))
        assumptions.append("The documentation fee is treated as taxable. This varies by state.")
    for c in data.charges:
        taxable = c.taxable if c.taxable is not None else c.kind != "government"
        add(c.label, c.amount, c.kind, "As entered", taxable, **_cls(c.label, c.amount, data.state))
    if data.registration:
        add("Title and registration", data.registration, "government", "As entered", False, **_cls("Title and registration", data.registration, data.state))
    else:
        assumptions.append("No title or registration amount was entered, so the real total will be higher.")

    taxable_subtotal = sum((ln["amount"] for ln in lines if ln["taxable"]), ZERO)
    credit, credit_note = trade_in_tax_credit(data.state, data.trade_in_allowance, on)
    taxable_amount = max(taxable_subtotal - credit, ZERO)

    rule = state_rule(data.state)
    price = data.vehicle_price - data.dealer_discount
    rate_source: str
    if data.tax_rate_override is not None:
        rate: Decimal | None = data.tax_rate_override
        rate_source = "user_entered"
    else:
        state_part = base_rate(data.state, price)
        rate = None if state_part is None else state_part + data.local_tax_rate
        rate_source = "state_table" if state_part is not None else "unknown"
        if rate is not None and not data.local_tax_rate and rate > 0:
            assumptions.append("Only the statewide rate is used. City and county tax may add to it.")
    if rate is None:
        tax = ZERO
        assumptions.append("No tax rate is available for this state, so tax is NOT included. Enter your rate for a complete total.")
    else:
        tax, tax_notes = sales_tax(data.state, taxable_amount, rate)
        assumptions += tax_notes
        lines.append(
            {
                "label": "Sales or excise tax",
                "amount": tax,
                "group": "tax",
                "formula": f"{usd(taxable_amount)} x {(rate * 100).normalize():f}%",
                "taxable": False,
                **_cls("Sales tax", tax, data.state),
            }
        )
    if data.trade_in_allowance:
        assumptions.append(credit_note)
    if rule:
        if rule["confidence"] == "disputed":
            assumptions.append(f"Published figures for {rule['name']} disagree. Confirm the rate.")
        if rule.get("note"):
            assumptions.append(rule["note"])

    otd = cents(sum((ln["amount"] for ln in lines), ZERO))
    trade_equity = data.trade_in_allowance - data.trade_in_payoff
    due = cents(otd - trade_equity - data.down_payment)
    optional = sum((ln["amount"] for ln in lines if ln.get("removable") and ln["amount"] > 0), ZERO)
    return {
        "lines": lines,
        "taxable_amount": cents(taxable_amount),
        "trade_in_tax_credit": cents(credit),
        "tax_rate": rate,
        "tax_rate_source": rate_source,
        "tax": tax,
        "otd_price": otd,
        "tax_included": rate is not None,
        "trade_in": {
            "allowance": cents(data.trade_in_allowance),
            "payoff": cents(data.trade_in_payoff),
            "equity": cents(trade_equity),
            "negative_equity": cents(max(-trade_equity, ZERO)),
        },
        "down_payment": cents(data.down_payment),
        "balance_due": due,
        "optional_or_negotiable_total": cents(optional),
        "msrp_difference": None if data.msrp is None else cents(price - data.msrp),
        "assumptions": assumptions,
        "rules_version": rules()["version"],
        "formula": "OTD = vehicle price - discounts - incentives + fees + accessories + products + government fees + tax. The trade-in is shown separately and only changes the OTD price through the tax credit.",
    }


def _cls(label: str, amount: Decimal, state: str | None) -> dict[str, Any]:
    c = classify_charge(label, amount, state)
    keep = ("charge_class", "code", "explanation", "question", "removable", "confidence", "state_check")
    return {k: c[k] for k in keep if k in c}
