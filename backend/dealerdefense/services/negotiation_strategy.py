"""Deterministic negotiation strategy: targets, next step and message wording."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal
from typing import Any

from ..models.enums import ActionType as A
from .money import D, usd
from .negotiation_policy import APPROACH_RATIO

STEP = Decimal(50)
MAX_ROUNDS = 5


def round_down(v: Decimal, step: Decimal = STEP) -> Decimal:
    return (v / step).to_integral_value(ROUND_DOWN) * step


def suggest_limits(market: dict[str, Any] | None, asking: Decimal | None, otd_overhead: Decimal) -> dict[str, Any]:
    """Suggested target and maximum OTD. overhead is tax plus fees at the asking price."""
    estimate, low, high = (D(market[k]) if market and market.get(k) is not None else None for k in ("estimate", "range_low", "range_high"))
    if estimate is None or low is None or high is None:
        if asking is None:
            return {"target_otd": None, "max_otd": None, "basis": "none", "reasons": ["There is no price or market data to suggest limits from. Set them from your own budget."]}
        return {
            "target_otd": round_down(asking * Decimal("0.95") + otd_overhead), "max_otd": round_down(asking + otd_overhead), "basis": "asking_price",
            "reasons": ["There are too few comparable listings, so the target is 5% below the asking price as a starting point, not a market finding."],
        }
    target = min(low, asking * Decimal("0.98")) if asking else low
    ceiling = min(estimate, asking) if asking else estimate
    ceiling = max(ceiling, target)
    return {
        "target_otd": round_down(target + otd_overhead), "max_otd": round_down(ceiling + otd_overhead), "basis": "market",
        "reasons": [
            f"The target uses the lower end of comparable asking prices ({usd(low)}) plus estimated tax and fees of {usd(otd_overhead)}.",
            f"The maximum uses the middle of comparable asking prices ({usd(estimate)}), or the asking price if that is lower.",
        ],
    }


@dataclass(frozen=True)
class Situation:
    vehicle: str
    dealer_name: str
    target_otd: Decimal
    max_otd: Decimal
    contacted: bool
    dealer_replied: bool
    current_otd: Decimal | None
    previous_otds: list[Decimal] = field(default_factory=list)
    last_offer: Decimal | None = None
    has_itemization: bool = False
    asked_itemization: bool = False
    removable: list[tuple[str, Decimal]] = field(default_factory=list)
    asked_removal: bool = False
    best_competing: Decimal | None = None
    asked_compare_at: Decimal | None = None
    rounds: int = 0
    unavailable: bool = False
    quote_requests: int = 0
    dealer_fees: Decimal | None = None  # Charges the dealer controls in the latest itemized quote.
    max_fees: Decimal | None = None
    asked_fees: bool = False
    configuration_ok: bool = True


    @property
    def over_fee_limit(self) -> bool:
        return self.dealer_fees is not None and self.max_fees is not None and self.dealer_fees > self.max_fees


@dataclass(frozen=True)
class Plan:
    action: str | None  # None: nothing to send, the user decides.
    reason: str
    offer: Decimal | None = None
    stop: str | None = None  # offer_acceptable | declined | needs_user


def next_offer(s: Situation) -> Decimal:
    """Moves from the target toward the dealer in shrinking steps, and never reaches the approval zone by itself."""
    current = s.current_otd or s.target_otd
    ceiling = min(round_down(s.max_otd * APPROACH_RATIO) - STEP, current - STEP)
    if s.last_offer is None:
        offer = s.target_otd
    else:
        offer = s.last_offer + (min(current, s.max_otd) - s.last_offer) * Decimal("0.25")
    return max(round_down(min(offer, ceiling)), STEP)


def plan(s: Situation) -> Plan:
    if s.unavailable:
        return Plan(None, "The dealer says the car is no longer available.", stop="needs_user")
    if not s.configuration_ok:
        return Plan(None, "This vehicle is not one of the configurations you accept. Change the list or remove the dealership.", stop="needs_user")
    if not s.contacted:
        return Plan(A.request_quote, "Start with a written, itemized out-the-door price, so every dealership can be compared on the same total.")
    if s.current_otd is None:
        if s.quote_requests >= 3:
            return Plan(None, "The dealer has not given a written price after three requests. Consider moving on.", stop="needs_user")
        return Plan(A.request_quote, "The dealer replied without an out-the-door price, so ask again for one in writing.")
    if s.over_fee_limit and not s.asked_fees and not (s.removable and not s.asked_removal):
        return Plan(A.ask_clarification, f"The dealer's own fees come to {usd(s.dealer_fees)}, above your limit of {usd(s.max_fees)}. Ask for lower fees or a matching price cut.")
    if s.current_otd <= s.target_otd and s.over_fee_limit:
        return Plan(None, f"The total meets your target, but the dealer's own fees of {usd(s.dealer_fees)} are above your limit of {usd(s.max_fees)}. The decision is yours.", stop="needs_user")
    if s.current_otd <= s.target_otd:
        return Plan(None, f"The dealer's {usd(s.current_otd)} meets your target. Review the itemized quote and decide.", stop="offer_acceptable")
    if s.removable and not s.asked_removal:
        total = sum((a for _, a in s.removable), Decimal(0))
        return Plan(A.request_removal, f"Ask to remove optional items worth {usd(total)} before discussing the price of the car itself.")
    if not s.has_itemization and not s.asked_itemization:
        return Plan(A.request_itemization, "The dealer gave a total without a breakdown. Ask what is in it before you counter.")
    if s.best_competing is not None and s.best_competing < s.current_otd and s.asked_compare_at != s.best_competing:
        return Plan(A.compare_offers, f"Another dealership has quoted {usd(s.best_competing)}, which is {usd(s.current_otd - s.best_competing)} lower.")
    firm = len(s.previous_otds) >= 3 and len(set(s.previous_otds[-3:])) == 1
    if s.rounds >= MAX_ROUNDS or firm:
        if s.current_otd > s.max_otd:
            return Plan(A.decline_offer, "The dealer has stopped moving and the offer is still above your limit.", stop="declined")
        return Plan(None, f"The dealer appears firm at {usd(s.current_otd)}, which is within your limit. The decision is yours.", stop="needs_user")
    offer = next_offer(s)
    if s.last_offer is not None and offer <= s.last_offer:
        if s.current_otd > s.max_otd:
            return Plan(A.decline_offer, "There is no room left to raise the offer within your limits.", stop="declined")
        return Plan(None, "The next step would come close to your maximum, so it needs your decision.", stop="needs_user")
    return Plan(A.counter_offer, f"Counter the dealer's {usd(s.current_otd)} with {usd(offer)} out the door.", offer=offer)


def compose(action: str, s: Situation, offer: Decimal | None = None) -> tuple[str, str]:
    """(subject, body) for the rules engine. Disclosure and signature are added when the message is sent."""
    car, hello = s.vehicle, f"Hello {s.dealer_name},\n\n"
    if action == A.request_quote and not s.contacted:
        return f"Out-the-door price request: {car}", hello + (
            f"I am looking at the {car} and comparing written offers from several dealerships.\n\n"
            "Could you confirm that it is available and email an itemized out-the-door price? Please list the vehicle price, each fee, any installed accessories or packages, "
            "tax, and title and registration as separate lines.\n\nPlease leave out optional products. I will discuss financing and any trade-in separately."
        )
    if action == A.request_quote:
        return f"Written price for the {car}", hello + (
            "Thank you for the reply. To compare offers fairly, I need the total out-the-door price in writing, with each fee and accessory listed.\n\n"
            "Could you email that breakdown? A visit only makes sense once the numbers are clear."
        )
    if action == A.request_itemization:
        return f"Breakdown of your quote for the {car}", hello + (
            f"Thank you for the quote of {usd(s.current_otd)}. Could you send the breakdown behind that total? Please list the vehicle price, documentation fee, any accessories or packages, tax, and title and registration."
        )
    if action == A.request_removal:
        lines = "\n".join(f"- {label}: {usd(a)}" for label, a in s.removable)
        return f"Optional items on the {car} quote", hello + (
            f"Thank you for the itemized quote. I do not want these items:\n\n{lines}\n\nPlease send a revised out-the-door price without them. If you believe any of them is required, please tell me which rule requires it."
        )
    if action == A.ask_clarification and s.over_fee_limit:
        return f"Dealer fees on the {car} quote", hello + (
            f"Thank you for the itemized quote. The dealership's own fees add up to {usd(s.dealer_fees)}, which is more than I accept.\n\n"
            "Can you lower them, or reduce the vehicle price by the difference? Please send a revised itemized out-the-door price."
        )
    if action == A.compare_offers:
        return f"Your quote for the {car}", hello + (
            f"Thank you for your quote of {usd(s.current_otd)}. I have a written out-the-door quote of {usd(s.best_competing)} from another dealership for a comparable vehicle.\n\nCan you improve on that? If so, please send a revised itemized out-the-door price."
        )
    if action == A.counter_offer:
        return f"Counteroffer on the {car}", hello + (
            f"Thank you for the quote of {usd(s.current_otd)}. Based on comparable vehicles, I would like to see an out-the-door price of {usd(offer)}, including tax and all fees.\n\nCan you do that? If not, please send your best itemized out-the-door price."
        )
    if action == A.decline_offer:
        return f"Your quote for the {car}", hello + (
            "Thank you for your time. The current price does not work for this purchase, so I will look elsewhere. If your price changes, you are welcome to send a new itemized out-the-door quote."
        )
    return f"Question about the {car}", hello + "Could you clarify the open points in your last message, in writing?"
