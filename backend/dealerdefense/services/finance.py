"""Loan, lease, refinance and cash calculations.

All figures here are calculated from the inputs. They are never lender offers.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from .money import ZERO, cents, usd

ONE = Decimal(1)


class LoanInput(BaseModel):
    kind: Literal["loan"] = "loan"
    label: str = Field("Loan", max_length=120)
    lender_type: Literal["dealer", "credit_union", "bank", "other"] = "other"
    purchase_total: Decimal = Field(gt=0, le=5_000_000, description="Out-the-door price")
    down_payment: Decimal = Field(ZERO, ge=0)
    trade_equity: Decimal = Field(ZERO, description="Trade-in allowance minus payoff; negative when upside down")
    apr: Decimal = Field(ge=0, le=60, description="Percent, for example 6.9")
    term_months: int = Field(ge=1, le=120)
    lender_fees: Decimal = Field(ZERO, ge=0)
    quoted_payment: Decimal | None = Field(None, gt=0, description="Payment stated by the lender, if any")

    @model_validator(mode="after")
    def _positive(self) -> LoanInput:
        if self.purchase_total - self.down_payment - self.trade_equity + self.lender_fees <= 0:
            raise ValueError("The down payment and trade-in cover the whole price, so there is nothing to finance")
        return self


class LeaseInput(BaseModel):
    kind: Literal["lease"] = "lease"
    label: str = Field("Lease", max_length=120)
    msrp: Decimal = Field(gt=0, le=5_000_000)
    negotiated_price: Decimal = Field(gt=0, le=5_000_000)
    residual_percent: Decimal = Field(gt=0, lt=100)
    money_factor: Decimal | None = Field(None, ge=0, lt=Decimal("0.05"))
    apr_equivalent: Decimal | None = Field(None, ge=0, le=60)
    term_months: int = Field(ge=6, le=72)
    capitalized_fees: Decimal = Field(ZERO, ge=0)
    acquisition_fee: Decimal = Field(ZERO, ge=0)
    acquisition_fee_capitalized: bool = True
    disposition_fee: Decimal = Field(ZERO, ge=0)
    cap_cost_reduction: Decimal = Field(ZERO, ge=0)
    due_at_signing_fees: Decimal = Field(ZERO, ge=0)
    payment_tax_rate: Decimal = Field(ZERO, ge=0, le=Decimal("0.2"))
    allowed_miles_per_year: int = Field(12_000, ge=1_000, le=50_000)
    expected_miles_per_year: int = Field(12_000, ge=0, le=100_000)
    excess_mile_charge: Decimal = Field(Decimal("0.25"), ge=0, le=5)

    @model_validator(mode="after")
    def _rate(self) -> LeaseInput:
        if (self.money_factor is None) == (self.apr_equivalent is None):
            raise ValueError("Enter either a money factor or an APR equivalent, not both")
        return self


class RefinanceInput(BaseModel):
    kind: Literal["refinance"] = "refinance"
    label: str = Field("Refinance", max_length=120)
    balance: Decimal = Field(gt=0, le=5_000_000)
    current_apr: Decimal = Field(ge=0, le=60)
    remaining_months: int = Field(ge=1, le=120)
    new_apr: Decimal = Field(ge=0, le=60)
    new_term_months: int = Field(ge=1, le=120)
    fees: Decimal = Field(ZERO, ge=0)


class CashInput(BaseModel):
    kind: Literal["cash"] = "cash"
    label: str = Field("Cash", max_length=120)
    purchase_total: Decimal = Field(gt=0, le=5_000_000)
    trade_equity: Decimal = ZERO


def payment(principal: Decimal, apr: Decimal, months: int) -> Decimal:
    r = apr / 1200
    if r == 0:
        return cents(principal / months)
    return cents(principal * r / (1 - (ONE + r) ** -months))


def amortize(principal: Decimal, apr: Decimal, months: int) -> tuple[list[dict[str, Any]], Decimal]:
    """Month-by-month schedule with cent rounding. The final payment absorbs the rounding."""
    r, pay, balance, interest_total = apr / 1200, payment(principal, apr, months), principal, ZERO
    rows = []
    for n in range(1, months + 1):
        interest = cents(balance * r)
        principal_part = balance if n == months else min(pay - interest, balance)
        balance -= principal_part
        interest_total += interest
        rows.append({"month": n, "payment": principal_part + interest, "interest": interest, "principal": principal_part, "balance": cents(balance)})
    return rows, cents(interest_total)


def implied_apr(principal: Decimal, monthly: Decimal, months: int) -> Decimal | None:
    """The APR that turns this principal into this payment. None when the payment does not repay it."""
    if monthly * months < principal:
        return None
    lo, hi = ZERO, Decimal(100)
    if payment(principal, hi, months) < monthly:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if payment(principal, mid, months) < monthly:
            lo = mid
        else:
            hi = mid
    return hi.quantize(Decimal("0.01"))


def money_factor_to_apr(mf: Decimal) -> Decimal:
    return mf * 2400


def apr_to_money_factor(apr: Decimal) -> Decimal:
    return apr / 2400


def analyze_loan(d: LoanInput) -> dict[str, Any]:
    financed = cents(d.purchase_total - d.down_payment - d.trade_equity + d.lender_fees)
    rows, interest = amortize(financed, d.apr, d.term_months)
    monthly = payment(financed, d.apr, d.term_months)
    total_paid = financed + interest
    warnings = []
    if d.trade_equity < 0:
        warnings.append(f"{usd(-d.trade_equity)} still owed on the old car is rolled into this loan.")
    if d.term_months > 72:
        warnings.append("Terms over 72 months lower the payment but raise total interest and the time you owe more than the car is worth.")
    result: dict[str, Any] = {
        "kind": "loan",
        "amount_financed": financed,
        "monthly_payment": monthly,
        "total_interest": interest,
        "total_of_payments": total_paid,
        "total_cost": cents(total_paid + d.down_payment),
        "schedule": rows,
        "warnings": warnings,
        "assumptions": [
            "Fixed rate, equal monthly payments, first payment one month after signing.",
            "The rate you entered is treated as an interest rate that already includes any prepaid finance charges.",
            "Calculated by DealerDefense from your inputs. This is not a lender offer.",
        ],
    }
    if d.quoted_payment is not None:
        diff = d.quoted_payment - monthly
        apr = implied_apr(financed, d.quoted_payment, d.term_months)
        check: dict[str, Any] = {
            "quoted_payment": d.quoted_payment,
            "calculated_payment": monthly,
            "difference_per_month": diff,
            "difference_over_term": cents(diff * d.term_months),
            "implied_apr": apr,
        }
        if diff > ONE:
            # What extra principal at the stated rate would explain the higher payment?
            factor = payment(Decimal(1_000_000), d.apr, d.term_months) / Decimal(1_000_000)
            check["implied_extra_principal"] = cents(diff / factor)
            check["text"] = (
                f"The quoted payment is {usd(diff)} a month higher than these terms produce. That could be a higher rate"
                f"{f' (about {apr}% APR)' if apr is not None else ''}, or about {usd(check['implied_extra_principal'])} of products or fees added to the loan. Ask which."
            )
            warnings.append(check["text"])
        elif diff < -ONE:
            check["text"] = "The quoted payment is lower than these terms produce. Ask whether it has a longer term, a balloon payment or a larger down payment."
            warnings.append(check["text"])
        else:
            check["text"] = "The quoted payment matches these terms."
        result["payment_check"] = check
    return result


def analyze_lease(d: LeaseInput) -> dict[str, Any]:
    mf = d.money_factor if d.money_factor is not None else apr_to_money_factor(d.apr_equivalent or ZERO)
    residual = cents(d.msrp * d.residual_percent / 100)
    gross = d.negotiated_price + d.capitalized_fees + (d.acquisition_fee if d.acquisition_fee_capitalized else ZERO)
    adjusted = gross - d.cap_cost_reduction
    depreciation = cents((adjusted - residual) / d.term_months)
    rent = cents((adjusted + residual) * mf)
    base = depreciation + rent
    monthly = cents(base * (1 + d.payment_tax_rate))
    upfront = d.cap_cost_reduction + d.due_at_signing_fees + (ZERO if d.acquisition_fee_capitalized else d.acquisition_fee)
    excess_miles = max(d.expected_miles_per_year - d.allowed_miles_per_year, 0) * d.term_months // 12
    mileage_penalty = cents(excess_miles * d.excess_mile_charge)
    payments = cents(monthly * d.term_months)
    total = cents(payments + upfront + d.disposition_fee + mileage_penalty)
    warnings = []
    if d.cap_cost_reduction > 0:
        warnings.append("Money put down on a lease can be lost if the car is totaled early. Compare the lease with nothing down.")
    if mileage_penalty > 0:
        warnings.append(f"Your expected driving is {excess_miles:,} miles over the limit, which adds {usd(mileage_penalty)}.")
    if adjusted <= residual:
        warnings.append("The adjusted price is at or below the residual value. Check the numbers.")
    return {
        "kind": "lease",
        "gross_capitalized_cost": cents(gross),
        "adjusted_capitalized_cost": cents(adjusted),
        "residual_value": residual,
        "money_factor": mf.quantize(Decimal("0.000001")),
        "apr_equivalent": money_factor_to_apr(mf).quantize(Decimal("0.01")),
        "monthly_depreciation": depreciation,
        "monthly_rent_charge": rent,
        "monthly_payment": monthly,
        "total_rent_charge": cents(rent * d.term_months),
        "due_at_signing": cents(upfront + monthly),
        "total_payments": payments,
        "disposition_fee": d.disposition_fee,
        "acquisition_fee": d.acquisition_fee,
        "excess_miles": excess_miles,
        "mileage_penalty": mileage_penalty,
        "total_cost": total,
        "effective_monthly_cost": cents(total / d.term_months),
        "warnings": warnings,
        "assumptions": [
            "Tax is applied to each payment. Some states tax the full price or the total of payments up front.",
            "The first payment is due at signing. You own nothing at the end of the lease.",
            "Calculated by DealerDefense from your inputs. This is not a lessor offer.",
        ],
    }


def analyze_refinance(d: RefinanceInput) -> dict[str, Any]:
    _, cur_interest = amortize(d.balance, d.current_apr, d.remaining_months)
    new_principal = d.balance + d.fees
    _, new_interest = amortize(new_principal, d.new_apr, d.new_term_months)
    old_pay, new_pay = payment(d.balance, d.current_apr, d.remaining_months), payment(new_principal, d.new_apr, d.new_term_months)
    saving = cents(cur_interest - new_interest - d.fees)
    warnings = []
    if new_pay < old_pay and saving < 0:
        warnings.append(f"The payment drops by {usd(old_pay - new_pay)}, but you would pay {usd(-saving)} more overall.")
    return {
        "kind": "refinance",
        "amount_financed": new_principal,
        "current_payment": old_pay,
        "monthly_payment": new_pay,
        "current_remaining_interest": cur_interest,
        "total_interest": new_interest,
        "lifetime_saving": saving,
        "total_cost": cents(new_principal + new_interest),
        "warnings": warnings,
        "assumptions": ["Fees are added to the new loan.", "Calculated by DealerDefense from your inputs. This is not a lender offer."],
    }


def analyze_cash(d: CashInput) -> dict[str, Any]:
    return {
        "kind": "cash",
        "amount_financed": ZERO,
        "monthly_payment": ZERO,
        "total_interest": ZERO,
        "total_cost": cents(d.purchase_total),
        "cash_needed": cents(d.purchase_total - d.trade_equity),
        "warnings": [],
        "assumptions": ["Some advertised prices require dealer financing. Confirm the cash price in writing."],
    }


Scenario = LoanInput | LeaseInput | RefinanceInput | CashInput


def analyze(d: Scenario) -> dict[str, Any]:
    if isinstance(d, LoanInput):
        return analyze_loan(d)
    if isinstance(d, LeaseInput):
        return analyze_lease(d)
    if isinstance(d, RefinanceInput):
        return analyze_refinance(d)
    return analyze_cash(d)


def compare(scenarios: list[Scenario]) -> dict[str, Any]:
    results = [{"label": s.label, "inputs": s.model_dump(mode="json"), "result": analyze(s)} for s in scenarios]
    owned = [r for r in results if r["result"]["kind"] in ("loan", "cash")]  # type: ignore[index]
    notes = ["Options are ordered by total cost, not by monthly payment."]
    if any(r["result"]["kind"] == "lease" for r in results) and owned:  # type: ignore[index]
        notes.append("A lease total covers the lease period only, and you do not own the car at the end, so it is not directly comparable with buying.")
    ranked = sorted(owned, key=lambda r: r["result"]["total_cost"])  # type: ignore[index]
    if len(ranked) > 1:
        cheapest = ranked[0]
        lowest_payment = min((r for r in ranked if r["result"]["kind"] == "loan"), key=lambda r: r["result"]["monthly_payment"], default=None)  # type: ignore[index]
        if lowest_payment and lowest_payment is not cheapest:
            extra = lowest_payment["result"]["total_cost"] - cheapest["result"]["total_cost"]  # type: ignore[index]
            if extra > 0:
                notes.append(f"{lowest_payment['label']} has the lowest payment but costs {usd(extra)} more in total than {cheapest['label']}.")
    return {"scenarios": results, "ranking": [r["label"] for r in ranked], "notes": notes}
