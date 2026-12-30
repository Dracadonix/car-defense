"""Scripted replies for demonstration dealerships.

Only dealerships with is_demo set can reach this code, and every reply is stored with is_simulated.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..models import DealerThread, Message
from ..models.enums import ActionType as A
from ..services import jobs, negotiation
from ..services.money import D, cents, usd

ADDONS = (("Nitrogen tire fill", Decimal(199)), ("Protection package", Decimal(995)))


def _quote_text(price: Decimal, addons: bool, intro: str) -> str:
    items = [("Documentation fee", Decimal(349)), *(ADDONS if addons else ()), ("Title and registration", Decimal(220))]
    tax = cents((price + Decimal(349) + sum((a for _, a in ADDONS), Decimal(0)) * int(addons)) * Decimal("0.0625"))
    total = price + sum((a for _, a in items), Decimal(0)) + tax
    lines = "\n".join(f"{label}: {usd(a)}" for label, a in [*items, ("Sales tax", tax)])
    return f"{intro}\n\nVehicle price: {usd(price)}\n{lines}\nTotal out-the-door price: {usd(total)}\n\n[Simulated reply from a demonstration dealership]"


def reply_text(thread: DealerThread, action: str, offer: Decimal | None, base: Decimal, prior_counters: int) -> str:
    if action in (A.request_quote, A.request_itemization):
        return _quote_text(base, True, "Thanks for reaching out! Yes, it is available. The protection package comes on all our cars. What monthly payment are you looking for?")
    if action == A.request_removal:
        return _quote_text(base - 100, False, "We can take those items off for you.")
    if action == A.compare_offers:
        return _quote_text(base - 500, False, "We want your business and can sharpen the price.")
    if action == A.counter_offer:
        cut = min(Decimal(400) * (prior_counters + 1), Decimal(1200))
        return _quote_text(base - 500 - cut, False, "I spoke with my manager and this is what we can do.")
    if action == A.decline_offer:
        return "Understood. Let us know if anything changes.\n\n[Simulated reply from a demonstration dealership]"
    return "Happy to help. What else would you like to know?\n\n[Simulated reply from a demonstration dealership]"


@jobs.handler("simulate_reply")
def simulate_reply(db: Session, payload: dict[str, Any]) -> None:
    out = db.get(Message, uuid.UUID(payload["message_id"]))
    if out is None:
        return
    thread = db.get(DealerThread, out.thread_id)
    if thread is None or not thread.dealership.is_demo:
        raise jobs.PermanentJobError("The simulator only answers for demonstration dealerships")
    prior = sum(m.action_type == A.counter_offer and m.id != out.id and m.status == "sent" for m in negotiation._messages(db, thread))
    base = thread.advertised_price or D(thread.negotiation.vehicle.get("price")) or thread.negotiation.max_otd
    negotiation.receive(db, thread, reply_text(thread, out.action_type or "", out.offer_otd, base, prior), external_id=f"sim-{out.id}", simulated=True)
