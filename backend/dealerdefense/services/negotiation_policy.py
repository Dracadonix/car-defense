"""The authorization boundary for every outbound message.

This is plain code with no model involved. Agents can only propose; `evaluate` decides, and the
sender calls it again immediately before dispatch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from ..agents.guard import amounts_in, commitments, sensitive_data
from ..core.db import utcnow
from ..models.enums import ActionType as A
from ..models.enums import Channel, NegotiationMode, NegotiationStatus
from ..models.enums import Decision as Dn
from .money import usd

AGENT_ACTIONS = frozenset({A.request_quote, A.request_itemization, A.ask_clarification, A.counter_offer, A.request_removal, A.compare_offers, A.decline_offer})
FORBIDDEN_ACTIONS = frozenset(set(A) - AGENT_ACTIONS)
# At or above this share of the maximum, the user decides.
APPROACH_RATIO = Decimal("0.97")


@dataclass(frozen=True)
class Mandate:
    mode: str
    status: str
    target_otd: Decimal
    max_otd: Decimal
    max_communications: int
    authorized_channels: frozenset[str]
    expires_at: datetime
    autonomy_authorized: bool


@dataclass(frozen=True)
class Proposal:
    action: str
    body: str
    subject: str = ""
    offer_otd: Decimal | None = None
    channel: str = Channel.manual.value


@dataclass(frozen=True)
class Context:
    dealer_authorized: bool
    dealer_is_demo: bool
    communications_used: int
    # Every figure the message may state: this dealer's numbers and real competing quotes.
    known_amounts: frozenset[Decimal] = frozenset()
    suspicious_input: bool = False
    sender_mismatch: bool = False
    dealer_offer_at_or_below_target: bool = False


@dataclass
class Ruling:
    decision: Dn
    reasons: list[str] = field(default_factory=list)
    codes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"decision": self.decision.value, "reasons": self.reasons, "codes": self.codes}


def evaluate(p: Proposal, m: Mandate, ctx: Context, *, user_approved: bool = False, now: datetime | None = None) -> Ruling:
    now = now or utcnow()
    deny: list[tuple[str, str]] = []
    ask: list[tuple[str, str]] = []

    try:
        action = A(p.action)
    except ValueError:
        return Ruling(Dn.deny, ["Unknown action"], ["unknown_action"])
    if action not in AGENT_ACTIONS:
        deny.append(("forbidden_action", f"DealerDefense never does this for you: {action.value.replace('_', ' ')}"))

    if m.mode == NegotiationMode.observer:
        deny.append(("observer_mode", "Observer mode recommends messages but never sends them"))
    if m.status != NegotiationStatus.active:
        deny.append(("not_active", f"This negotiation is {m.status}"))
    if now >= m.expires_at:
        deny.append(("expired", "The authorization for this negotiation has expired"))
    if not ctx.dealer_authorized:
        deny.append(("dealer_not_authorized", "This dealership is not on your authorized list"))
    if p.channel not in m.authorized_channels:
        deny.append(("channel_not_authorized", f"You have not authorized the {p.channel} channel"))
    if ctx.dealer_is_demo != (p.channel == Channel.simulated):
        deny.append(("simulation_boundary", "Demonstration dealerships only use the simulated channel, and real dealerships never do"))
    if ctx.communications_used >= m.max_communications:
        deny.append(("communication_limit", f"The limit of {m.max_communications} messages has been reached"))

    if p.offer_otd is not None:
        if p.offer_otd <= 0:
            deny.append(("invalid_offer", "The offer must be above zero"))
        elif p.offer_otd > m.max_otd:
            deny.append(("over_maximum", f"The offer of {usd(p.offer_otd)} is above your maximum"))
        elif p.offer_otd >= m.max_otd * APPROACH_RATIO:
            ask.append(("near_maximum", f"The offer of {usd(p.offer_otd)} is close to your maximum of {usd(m.max_otd)}"))
    elif action == A.counter_offer:
        deny.append(("missing_offer", "A counteroffer needs an out-the-door amount"))

    text = f"{p.subject}\n{p.body}"
    if not p.body.strip():
        deny.append(("empty", "The message is empty"))
    for item in sensitive_data(text):
        deny.append(("sensitive_data", f"The message contains {item}"))
    for item in commitments(text):
        deny.append(("commitment", f"The message {item}, which only you can do in person or in writing"))

    allowed = {a for a in ctx.known_amounts} | ({p.offer_otd} if p.offer_otd is not None else set())
    stated = set(amounts_in(text))
    if m.max_otd in stated and p.offer_otd != m.max_otd and m.max_otd not in ctx.known_amounts:
        deny.append(("reveals_maximum", "The message reveals your maximum price"))
    over = [a for a in stated if a > m.max_otd and a not in ctx.known_amounts]
    if over:
        deny.append(("over_maximum_text", f"The message mentions {usd(over[0])}, which is above your maximum"))
    unknown = [a for a in stated - allowed if a not in over and a != m.max_otd]
    if unknown and not user_approved:
        # A claimed figure with no matching quote could mislead the dealer.
        deny.append(("unsupported_figure", f"The message states {usd(unknown[0])}, which does not match any quote on file"))

    if m.mode == NegotiationMode.approval_required:
        ask.append(("approval_mode", "You approve every message in this mode"))
    if m.mode == NegotiationMode.bounded_autonomy and not m.autonomy_authorized:
        ask.append(("autonomy_not_confirmed", "Autonomous sending has not been confirmed"))
    if ctx.suspicious_input:
        ask.append(("suspicious_input", "The dealer's last message contained text that looks like instructions to the assistant"))
    if ctx.sender_mismatch:
        ask.append(("sender_mismatch", "The last reply came from an address that does not match this dealership"))
    if ctx.dealer_offer_at_or_below_target and action != A.request_itemization:
        ask.append(("offer_meets_target", "The dealer's offer already meets your target, so the next step is yours"))

    if deny:
        return Ruling(Dn.deny, [r for _, r in deny], [c for c, _ in deny])
    if ask and not user_approved:
        return Ruling(Dn.require_approval, [r for _, r in ask], [c for c, _ in ask])
    return Ruling(Dn.allow, ["Approved by you"] if user_approved else ["Within the limits you set"], ["approved"] if user_approved else ["within_mandate"])
