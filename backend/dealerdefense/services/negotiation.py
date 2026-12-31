"""Negotiation engine: state, proposals, approvals, dispatch and dealer replies."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agents import guard
from ..agents.agents import analyze_dealer_message, run_negotiator
from ..agents.llm import LLMError
from ..agents.schemas import ProposeMessageInput, ReplyAnalysis
from ..core.config import get_settings
from ..core.db import utcnow
from ..core.errors import Conflict, Invalid, NotConfigured, ProviderError
from ..integrations import email as mail
from ..models import DealerThread, Listing, Message, Negotiation, Quote, User
from ..models.enums import (
    ActionType,
    Channel,
    ChargeClass,
    Decision,
    MessageStatus,
    NegotiationStatus,
    ThreadStatus,
)
from . import audit, detection, jobs, usage
from .fees import classify_charge
from .money import D, cents, jsonable
from .negotiation_policy import Context, Mandate, Proposal, Ruling, evaluate
from .negotiation_strategy import Situation, compose, plan
from .notify import notify, resolve

# A message counts against the limit from the moment it is allowed to leave.
COUNTED = (MessageStatus.approved, MessageStatus.queued, MessageStatus.ready_to_send, MessageStatus.sent, MessageStatus.failed, "sending")
OPEN = (MessageStatus.draft, MessageStatus.pending_approval, MessageStatus.ready_to_send)


DEALER_CONTROLLED = (ChargeClass.dealer_imposed, ChargeClass.optional_product, ChargeClass.negotiable_product)


def configuration_accepted(neg: Negotiation, trim: str | None) -> bool:
    """True when the trim is on the user's list. An empty list accepts any; an unknown trim is not assumed to match."""
    wanted = {str(c).strip().lower() for c in neg.acceptable_configurations}
    return not wanted or (trim or "").strip().lower() in wanted


def lock(db: Session, negotiation_id: uuid.UUID) -> Negotiation:
    """Serialises sends for one negotiation, so parallel requests cannot exceed the message limit."""
    neg = db.scalar(select(Negotiation).where(Negotiation.id == negotiation_id).with_for_update().execution_options(populate_existing=True))
    if neg is None:
        raise Conflict("The negotiation no longer exists")
    return neg


def mandate(neg: Negotiation) -> Mandate:
    return Mandate(neg.mode, neg.status, neg.target_otd, neg.max_otd, neg.max_communications, frozenset(neg.authorized_channels), neg.expires_at, neg.autonomy_authorized_at is not None)


def communications_used(db: Session, neg: Negotiation, *, exclude: uuid.UUID | None = None) -> int:
    stmt = select(func.count(Message.id)).join(DealerThread, DealerThread.id == Message.thread_id).where(
        DealerThread.negotiation_id == neg.id, Message.direction == "outbound", Message.status.in_(COUNTED)
    )
    if exclude:
        stmt = stmt.where(Message.id != exclude)
    return db.scalar(stmt) or 0


def thread_quotes(db: Session, thread: DealerThread) -> list[Quote]:
    return list(db.scalars(select(Quote).where(Quote.thread_id == thread.id).order_by(Quote.created_at)))


def competing_offers(db: Session, thread: DealerThread) -> list[dict[str, Any]]:
    """Written quotes from the other dealerships in this negotiation. Demo and real quotes never mix."""
    out = []
    others = db.scalars(select(DealerThread).where(DealerThread.negotiation_id == thread.negotiation_id, DealerThread.id != thread.id))
    for other in others:
        if other.current_otd is None or other.dealership.is_demo != thread.dealership.is_demo or other.last_analysis.get("unavailable"):
            continue
        quotes = [q for q in thread_quotes(db, other) if q.otd_price == other.current_otd and q.is_written]
        if quotes and (quotes[-1].expires_at is None or quotes[-1].expires_at > utcnow()):
            out.append({"otd_price": other.current_otd, "received": quotes[-1].created_at.date().isoformat(), "dealer": other.dealership.name})
    return sorted(out, key=lambda o: o["otd_price"])


def _known_amounts(db: Session, thread: DealerThread) -> frozenset[Decimal]:
    amounts = {thread.advertised_price, thread.initial_otd, thread.requested_otd, thread.current_otd}
    for q in thread_quotes(db, thread):
        amounts |= {q.otd_price, q.vehicle_price, q.trade_in_allowance} | {D(i["amount"]) for i in q.line_items}
    amounts |= {o["otd_price"] for o in competing_offers(db, thread)}
    return frozenset(a for a in amounts if a is not None)


def _context(db: Session, neg: Negotiation, thread: DealerThread, exclude: uuid.UUID | None = None) -> Context:
    last = thread.last_analysis or {}
    return Context(
        dealer_authorized=thread.negotiation_id == neg.id,
        dealer_is_demo=thread.dealership.is_demo,
        communications_used=communications_used(db, neg, exclude=exclude),
        known_amounts=_known_amounts(db, thread),
        suspicious_input=bool(last.get("injection_signals")),
        sender_mismatch=bool(last.get("sender_mismatch")),
        dealer_offer_at_or_below_target=thread.current_otd is not None and thread.current_otd <= neg.target_otd,
    )


def vehicle_name(v: dict[str, Any]) -> str:
    return " ".join(str(v[k]) for k in ("year", "make", "model", "trim") if v.get(k)) or "vehicle"


def situation(db: Session, neg: Negotiation, thread: DealerThread) -> Situation:
    listing = db.get(Listing, thread.listing_id) if thread.listing_id else None
    quotes = thread_quotes(db, thread)
    latest = quotes[-1] if quotes else None
    itemized = [q for q in quotes if q.line_items]
    out = [m for m in _messages(db, thread) if m.direction == "outbound" and m.status in COUNTED]
    replied = any(m.direction == "inbound" for m in _messages(db, thread))
    source = latest if latest and latest.line_items else None
    removable = [(i["label"], D(i["amount"])) for i in (source.line_items if source else []) if i.get("removable") and D(i["amount"]) > 0 and i["label"].lower() not in {str(x).lower() for x in neg.acceptable_fee_labels}]
    offers = competing_offers(db, thread)
    compares = [m for m in out if m.action_type == ActionType.compare_offers]
    return Situation(
        vehicle=vehicle_name(neg.vehicle), dealer_name=thread.dealership.name, target_otd=neg.target_otd, max_otd=neg.max_otd,
        contacted=bool(out), dealer_replied=replied, current_otd=thread.current_otd, previous_otds=[q.otd_price for q in quotes if q.otd_price is not None],
        last_offer=max((m.offer_otd for m in out if m.offer_otd is not None), default=None), has_itemization=bool(itemized),
        asked_itemization=any(m.action_type == ActionType.request_itemization for m in out), removable=removable,
        asked_removal=any(m.action_type == ActionType.request_removal for m in out), best_competing=offers[0]["otd_price"] if offers else None,
        asked_compare_at=D(compares[-1].policy["competing"]) if compares and compares[-1].policy.get("competing") else None,
        rounds=sum(m.action_type == ActionType.counter_offer for m in out), unavailable=bool((thread.last_analysis or {}).get("unavailable")),
        quote_requests=sum(m.action_type == ActionType.request_quote for m in out),
        dealer_fees=sum((D(i["amount"]) for i in source.line_items if i.get("charge_class") in DEALER_CONTROLLED and D(i["amount"]) > 0), Decimal(0)) if source else None,
        max_fees=neg.max_total_fees, asked_fees=any(m.action_type == ActionType.ask_clarification for m in out),
        configuration_ok=configuration_accepted(neg, listing.trim if listing else neg.vehicle.get("trim")),
    )


def _messages(db: Session, thread: DealerThread) -> list[Message]:
    return list(db.scalars(select(Message).where(Message.thread_id == thread.id).order_by(Message.created_at)))


def link(neg_id: uuid.UUID) -> str:
    return f"/negotiations/{neg_id}"


# --- proposing ----------------------------------------------------------------


def propose(db: Session, neg: Negotiation, thread: DealerThread, *, action: str, subject: str, body: str, offer: Decimal | None, author: str, reason: str) -> tuple[Message, Ruling]:
    """Runs a proposed message through the policy and stores the result. Caller holds the negotiation lock."""
    for old in db.scalars(select(Message).where(Message.thread_id == thread.id, Message.direction == "outbound", Message.status.in_((MessageStatus.draft, MessageStatus.pending_approval)))):
        old.status, old.error = MessageStatus.rejected.value, "Replaced by a newer proposal"
    offer = cents(offer) if offer is not None else None
    ruling = evaluate(Proposal(action, body, subject, offer, thread.channel), mandate(neg), _context(db, neg, thread))
    if ruling.decision == Decision.deny:
        status = MessageStatus.draft if ruling.codes == ["observer_mode"] else MessageStatus.blocked
    elif ruling.decision == Decision.require_approval:
        status = MessageStatus.pending_approval
    else:
        status = MessageStatus.approved
    offers = competing_offers(db, thread)
    msg = Message(
        user_id=neg.user_id, thread_id=thread.id, direction="outbound", channel=thread.channel, status=status.value, action_type=action, subject=subject, body=body,
        offer_otd=offer, author=author, is_simulated=thread.dealership.is_demo,
        policy={**ruling.as_dict(), "reason": reason, **({"competing": str(offers[0]["otd_price"])} if action == ActionType.compare_offers and offers else {})},
    )
    db.add(msg)
    db.flush()
    audit.record(
        db, neg.user_id, "agent:negotiator" if author in ("claude", "rules") else "user", f"propose:{action}", reason or "Message proposed", negotiation_id=neg.id, thread_id=thread.id,
        decision=ruling.decision.value, data={"message_id": str(msg.id), "engine": author, "offer_otd": offer, "codes": ruling.codes, "reasons": ruling.reasons},
    )
    if status == MessageStatus.approved:
        dispatch(db, neg, thread, msg)
    elif status == MessageStatus.pending_approval:
        thread.status = ThreadStatus.awaiting_user.value
        notify(db, neg.user_id, "approval", f"Review a message to {thread.dealership.name}", ruling.reasons[0], link(neg.id), needs_action=True)
    return msg, ruling


def advance(db: Session, negotiation_id: uuid.UUID, thread_id: uuid.UUID) -> dict[str, Any]:
    """Works out and proposes the next step for one dealership."""
    neg = lock(db, negotiation_id)
    thread = db.get(DealerThread, thread_id)
    if thread is None or thread.negotiation_id != neg.id:
        raise Conflict("The dealership is not part of this negotiation")
    if neg.status != NegotiationStatus.active:
        raise Conflict(f"This negotiation is {neg.status}")
    if utcnow() >= neg.expires_at:
        raise Conflict("The authorization for this negotiation has expired. Extend it to continue.")
    s = situation(db, neg, thread)
    step = plan(s)
    if step.action is None:
        thread.status = {"offer_acceptable": ThreadStatus.offer_acceptable, "declined": ThreadStatus.declined}.get(step.stop or "", ThreadStatus.awaiting_user).value
        title = f"{thread.dealership.name} meets your target" if step.stop == "offer_acceptable" else f"Your decision on {thread.dealership.name}"
        notify(db, neg.user_id, step.stop or "needs_user", title, step.reason, link(neg.id), needs_action=True)
        audit.record(db, neg.user_id, "agent:negotiator", "stop", step.reason, negotiation_id=neg.id, thread_id=thread.id, decision="user_decides")
        return {"action": None, "reason": step.reason, "message_id": None, "engine": "rules", "note": None}

    llm, note = usage.get_llm(db, neg.user_id)
    if llm is not None:
        made: list[tuple[Message, Ruling]] = []

        def do_propose(args: ProposeMessageInput) -> str:
            if made and made[-1][1].decision != Decision.deny:
                return "A message has already been proposed. Finish now."
            msg, ruling = propose(db, neg, thread, action=args.action_type, subject=args.subject, body=args.body, offer=args.offer_otd, author="claude", reason=args.reason)
            made.append((msg, ruling))
            # Codes only: the readable reasons can contain the buyer's maximum.
            return json.dumps({"decision": ruling.decision.value, "codes": ruling.codes})

        try:
            run_negotiator(llm, lambda: _agent_state(db, neg, thread, s, step), lambda: json.dumps([{"otd_price": str(o["otd_price"]), "received": o["received"]} for o in competing_offers(db, thread)]), do_propose)
        except LLMError as exc:
            note = str(exc)
        usable = [m for m, r in made if r.decision != Decision.deny or m.status == MessageStatus.draft]
        if usable:
            return {"action": usable[-1].action_type, "reason": usable[-1].policy.get("reason"), "message_id": str(usable[-1].id), "engine": "claude", "note": note}
        note = note or "Claude did not produce a message within your limits, so the rules engine wrote it."

    subject, body = compose(step.action, s, step.offer)
    msg, _ = propose(db, neg, thread, action=step.action, subject=subject, body=body, offer=step.offer, author="rules", reason=step.reason)
    if step.stop == "declined":
        thread.status = ThreadStatus.declined.value if msg.status not in OPEN else thread.status
    return {"action": step.action, "reason": step.reason, "message_id": str(msg.id), "engine": "rules", "note": note}


def _agent_state(db: Session, neg: Negotiation, thread: DealerThread, s: Situation, step: Any) -> str:
    """What the negotiator may see. The buyer's maximum is left out on purpose, so it cannot leak into a message."""
    quotes = thread_quotes(db, thread)
    return json.dumps(
        jsonable(
            {
                "vehicle": neg.vehicle, "dealership": thread.dealership.name, "buyer_target_otd": neg.target_otd, "advertised_price": thread.advertised_price,
                "dealer_offers_otd": s.previous_otds, "current_offer_otd": thread.current_otd, "our_last_offer_otd": s.last_offer,
                "latest_line_items": [{"label": i["label"], "amount": i["amount"], "class": i.get("charge_class")} for i in (quotes[-1].line_items if quotes else [])],
                "optional_items_to_question": [{"label": a, "amount": b} for a, b in s.removable], "outstanding_questions": thread.outstanding_questions,
                "dealer_claims_quoted_data": thread.dealer_claims[-6:], "messages_sent": s.rounds + s.quote_requests,
                "suggested_step": {"action_type": step.action, "offer_otd": step.offer, "why": step.reason},
                "offer_limits": "Use the suggested offer_otd or a lower amount.",
            }
        )
    )


# --- approval and dispatch ------------------------------------------------------


def approve(db: Session, user: User, message: Message, *, subject: str | None, body: str | None, offer: Decimal | None) -> Message:
    thread = db.get(DealerThread, message.thread_id)
    assert thread is not None
    neg = lock(db, thread.negotiation_id)
    db.refresh(message)
    if message.direction != "outbound" or message.status != MessageStatus.pending_approval:
        raise Conflict("This message is no longer waiting for approval")
    edited = (body is not None and body != message.body) or (subject is not None and subject != message.subject) or (offer is not None and offer != message.offer_otd)
    message.subject, message.body = subject if subject is not None else message.subject, body if body is not None else message.body
    message.offer_otd = cents(offer) if offer is not None else message.offer_otd
    ruling = evaluate(
        Proposal(message.action_type or "", message.body, message.subject or "", message.offer_otd, thread.channel), mandate(neg), _context(db, neg, thread), user_approved=True
    )
    audit.record(db, user.id, "user", "approve_message", "Approved a message" + (" with edits" if edited else ""), negotiation_id=neg.id, thread_id=thread.id, decision=ruling.decision.value, data={"message_id": str(message.id), "codes": ruling.codes, "offer_otd": message.offer_otd})
    if ruling.decision == Decision.deny:
        raise Invalid("This message cannot be sent: " + "; ".join(ruling.reasons), details={"codes": ruling.codes, "reasons": ruling.reasons})
    message.policy = {**message.policy, **ruling.as_dict(), "approved_by_user": True, "edited": edited}
    message.status = MessageStatus.approved.value
    resolve(db, neg.user_id, link(neg.id), "approval", about=thread.dealership.name)
    dispatch(db, neg, thread, message)
    return message


def reject(db: Session, user: User, message: Message) -> None:
    if message.direction != "outbound" or message.status not in OPEN:
        raise Conflict("This message can no longer be rejected")
    message.status, message.error = MessageStatus.rejected.value, "Rejected by you"
    thread = db.get(DealerThread, message.thread_id)
    if thread:
        resolve(db, user.id, link(thread.negotiation_id), "approval", "ready_to_send", about=thread.dealership.name)
    audit.record(db, user.id, "user", "reject_message", "Rejected a message", negotiation_id=thread.negotiation_id if thread else None, thread_id=message.thread_id, data={"message_id": str(message.id)})


def reply_address(thread: DealerThread) -> str | None:
    s = get_settings()
    return f"negotiate+{thread.reply_token}@{s.inbound_email_domain}" if s.inbound_email_configured else None


def render_body(neg: Negotiation, message: Message) -> str:
    """Adds the signature and the disclosure in code, so no model or edit can drop them."""
    return (
        f"{message.body.rstrip()}\n\nThank you,\n{neg.buyer_name}\n\n--\nPrepared and sent with DealerDefense, an automated assistant working for {neg.buyer_name}. "
        "This message is a request for information or a proposal, not an acceptance or a commitment to buy. Only the buyer can agree to a purchase."
    )


def dispatch(db: Session, neg: Negotiation, thread: DealerThread, message: Message) -> None:
    if message.offer_otd is not None:
        thread.requested_otd = message.offer_otd
    if message.channel == Channel.manual:
        message.status = MessageStatus.ready_to_send.value
        thread.status = ThreadStatus.awaiting_user.value
        notify(db, neg.user_id, "ready_to_send", f"Send this message to {thread.dealership.name}", "Copy it, send it yourself, then mark it as sent.", link(neg.id), needs_action=True)
    elif message.channel == Channel.simulated:
        mark_sent(db, neg, thread, message)
        jobs.enqueue(db, "simulate_reply", {"message_id": message.id}, dedupe_key=f"simulate:{message.id}")
    else:
        message.status = MessageStatus.queued.value
        jobs.enqueue(db, "send_message", {"message_id": message.id}, dedupe_key=f"send:{message.id}")


def mark_sent(db: Session, neg: Negotiation, thread: DealerThread, message: Message, actor: str = "system") -> None:
    resolve(db, neg.user_id, link(neg.id), "ready_to_send", about=thread.dealership.name)
    message.status, message.sent_at = MessageStatus.sent.value, utcnow()
    if thread.status != ThreadStatus.declined or message.action_type != ActionType.decline_offer:
        thread.status = (ThreadStatus.declined if message.action_type == ActionType.decline_offer else ThreadStatus.awaiting_dealer).value
    verb = "Sent to the demo dealership (simulated)" if message.is_simulated else "Sent by email" if message.channel == Channel.email else "Marked as sent by the user"
    audit.record(db, neg.user_id, actor, "message_sent", f"{verb}: {thread.dealership.name}", negotiation_id=neg.id, thread_id=thread.id, data={"message_id": str(message.id), "channel": message.channel, "simulated": message.is_simulated})


@jobs.handler("send_message")
def send_message_job(db: Session, payload: dict[str, Any]) -> None:
    message = db.get(Message, uuid.UUID(payload["message_id"]))
    if message is None:
        return
    thread = db.get(DealerThread, message.thread_id)
    assert thread is not None
    neg = lock(db, thread.negotiation_id)
    db.refresh(message)
    if message.status == "sending":
        # A previous attempt died mid-send. Sending again could contact the dealer twice.
        message.status, message.error = MessageStatus.failed.value, "Delivery is uncertain, so it was not sent again"
        notify(db, neg.user_id, "send_failed", f"Check your message to {thread.dealership.name}", message.error, link(neg.id), needs_action=True)
        return
    if message.status != MessageStatus.queued:
        return
    # The mandate may have changed since approval.
    ruling = evaluate(
        Proposal(message.action_type or "", message.body, message.subject or "", message.offer_otd, message.channel), mandate(neg),
        _context(db, neg, thread, exclude=message.id), user_approved=bool(message.policy.get("approved_by_user")),
    )
    if ruling.decision != Decision.allow or not thread.contact_email:
        message.status = MessageStatus.blocked.value
        message.error = "; ".join(ruling.reasons)[:300] if thread.contact_email else "No email address for this dealership"
        audit.record(db, neg.user_id, "system", "send_blocked", message.error, negotiation_id=neg.id, thread_id=thread.id, decision="deny", data={"message_id": str(message.id), "codes": ruling.codes})
        return
    message.status = "sending"
    db.commit()
    try:
        msg_id = mail.send(mail.build(thread.contact_email, message.subject or "", render_body(neg, message), reply_to=reply_address(thread), from_name=f"{neg.buyer_name} via DealerDefense"))
    except (NotConfigured, ProviderError) as exc:
        message.status, message.error = MessageStatus.failed.value, exc.message[:300]
        notify(db, neg.user_id, "send_failed", f"Your message to {thread.dealership.name} was not sent", exc.message, link(neg.id), needs_action=True)
        audit.record(db, neg.user_id, "system", "send_failed", exc.message, negotiation_id=neg.id, thread_id=thread.id, data={"message_id": str(message.id)})
        return
    message.external_id = msg_id
    mark_sent(db, neg, thread, message)


# --- replies ---------------------------------------------------------------------


def receive(db: Session, thread: DealerThread, body: str, *, sender: str | None = None, external_id: str | None = None, simulated: bool = False, entered_by_user: bool = False) -> Message:
    """Stores a dealer reply and schedules its analysis."""
    if external_id and (existing := db.scalar(select(Message).where(Message.external_id == external_id))):
        return existing
    if simulated != thread.dealership.is_demo:
        raise Conflict("Simulated replies are only for demonstration dealerships, and real replies are not accepted for them")
    mismatch = False
    if sender is not None and not entered_by_user:
        expected = (thread.contact_email or "").rsplit("@", 1)[-1].lower()
        mismatch = not expected or sender.rsplit("@", 1)[-1].strip("<> ").lower() != expected
    msg = Message(
        user_id=thread.user_id, thread_id=thread.id, direction="inbound", channel=thread.channel, status=MessageStatus.received.value, body=body[:20_000],
        author="simulator" if simulated else "dealer", is_simulated=simulated, external_id=external_id, sent_at=utcnow(), analysis={"sender_mismatch": mismatch},
    )
    db.add(msg)
    db.flush()
    thread.status = ThreadStatus.dealer_replied.value
    audit.record(db, thread.user_id, "simulator" if simulated else "user" if entered_by_user else "dealer", "reply_received", f"Reply from {thread.dealership.name}" + (" (simulated)" if simulated else ""), negotiation_id=thread.negotiation_id, thread_id=thread.id, data={"message_id": str(msg.id), "sender_mismatch": mismatch})
    jobs.enqueue(db, "process_reply", {"message_id": msg.id}, dedupe_key=f"process:{msg.id}")
    return msg


@jobs.handler("process_reply")
def process_reply(db: Session, payload: dict[str, Any]) -> None:
    msg = db.get(Message, uuid.UUID(payload["message_id"]))
    if msg is None or msg.analysis.get("processed"):
        return
    thread = db.get(DealerThread, msg.thread_id)
    assert thread is not None
    neg = lock(db, thread.negotiation_id)
    user = db.get(User, neg.user_id)
    llm, note = usage.get_llm(db, neg.user_id)
    result, method, detail = analyze_dealer_message(llm, msg.body)
    signals = guard.injection_signals(msg.body)
    if signals:
        audit.security_event(db, "prompt_injection_suspected", "warning", user_id=neg.user_id, message_id=msg.id, count=len(signals))
    state = user.state if user else None
    line_items = [_line_item(c.label, D(c.amount), state) for c in result.charges]
    findings = detection.ordered(
        detection.scan_text(guard.clean_untrusted(msg.body)) + detection.scan_charges(line_items, state)
        + detection.compare_prices(thread.advertised_price, D(result.vehicle_price) if result.vehicle_price else None)
    )
    mismatch = bool(msg.analysis.get("sender_mismatch"))
    msg.analysis = jsonable({"processed": True, "method": method, "note": detail or note, "sender_mismatch": mismatch, "injection_signals": signals, "result": result.model_dump(), "findings": findings})
    if result.otd_price or result.vehicle_price:
        quote = Quote(
            user_id=neg.user_id, dealership_id=thread.dealership_id, listing_id=thread.listing_id or neg.listing_id, thread_id=thread.id,
            vehicle_price=D(result.vehicle_price) if result.vehicle_price else None, otd_price=D(result.otd_price) if result.otd_price else None,
            line_items=jsonable(line_items), source="simulated" if msg.is_simulated else "email" if msg.channel == Channel.email else "manual", is_simulated=msg.is_simulated, is_written=True,
        )
        db.add(quote)
        db.flush()
        apply_quote(thread, quote)
    _update_thread(thread, result, findings, signals, mismatch)
    audit.record(db, neg.user_id, "agent:analyst", "analyze_reply", result.summary, negotiation_id=neg.id, thread_id=thread.id, data={"message_id": str(msg.id), "engine": method, "otd_price": result.otd_price, "findings": [f["code"] for f in findings], "injection_signals": len(signals)})
    notify(db, neg.user_id, "dealer_reply", f"{thread.dealership.name} replied", result.summary, link(neg.id))
    if neg.status == NegotiationStatus.active and utcnow() < neg.expires_at:
        jobs.enqueue(db, "advance", {"negotiation_id": neg.id, "thread_id": thread.id}, dedupe_key=f"advance:{msg.id}")


def _line_item(label: str, amount: Decimal, state: str | None) -> dict[str, Any]:
    c = classify_charge(label, amount, state)
    return {"label": label, "amount": amount, "code": c["code"], "charge_class": c["charge_class"], "removable": c["removable"], "explanation": c["explanation"], "question": c["question"]}


def itemize(items: list[tuple[str, Decimal]], state: str | None) -> list[dict[str, Any]]:
    return [_line_item(label, amount, state) for label, amount in items]


def apply_quote(thread: DealerThread, quote: Quote) -> None:
    if quote.otd_price is None:
        return
    if thread.initial_otd is None:
        thread.initial_otd = quote.otd_price
    thread.current_otd = quote.otd_price
    thread.evidence = [*thread.evidence, {"type": "quote", "quote_id": str(quote.id), "otd_price": str(quote.otd_price), "at": utcnow().isoformat(), "simulated": quote.is_simulated}][-50:]


def _update_thread(thread: DealerThread, r: ReplyAnalysis, findings: list[dict[str, Any]], signals: list[str], mismatch: bool) -> None:
    thread.outstanding_questions = r.questions[:8]
    thread.dealer_claims = [*thread.dealer_claims, *(c.model_dump() for c in r.claims)][-20:]
    thread.last_analysis = jsonable({"summary": r.summary, "stance": r.stance, "unavailable": r.vehicle_available is False, "injection_signals": signals, "sender_mismatch": mismatch, "findings": findings})


# --- lifecycle -------------------------------------------------------------------


def start(db: Session, neg: Negotiation) -> None:
    for thread in neg.threads:
        jobs.enqueue(db, "advance", {"negotiation_id": neg.id, "thread_id": thread.id})


@jobs.handler("advance")
def advance_job(db: Session, payload: dict[str, Any]) -> None:
    try:
        advance(db, uuid.UUID(payload["negotiation_id"]), uuid.UUID(payload["thread_id"]))
    except Conflict as exc:
        raise jobs.PermanentJobError(exc.message) from exc


def expire_due(db: Session) -> int:
    n = 0
    for neg in db.scalars(select(Negotiation).where(Negotiation.status.in_((NegotiationStatus.active, NegotiationStatus.paused)), Negotiation.expires_at <= utcnow()).with_for_update(skip_locked=True)):
        neg.status = NegotiationStatus.expired.value
        audit.record(db, neg.user_id, "system", "expired", "The authorization expired, so messaging stopped", negotiation_id=neg.id)
        notify(db, neg.user_id, "expired", f"Negotiation expired: {neg.title}", "Extend the date to continue.", link(neg.id), needs_action=True)
        n += 1
    return n


def validate_channel(thread_channel: str, *, is_demo: bool, contact_email: str | None) -> None:
    if is_demo != (thread_channel == Channel.simulated):
        raise Invalid("Demonstration dealerships must use the simulated channel, and real dealerships cannot use it")
    if thread_channel == Channel.email:
        if not contact_email:
            raise Invalid("Add the dealership's email address, or use the manual channel")
        if not get_settings().email_configured:
            raise NotConfigured("Email sending is not configured. Use the manual channel to send prepared messages yourself.")


def listing_snapshot(listing: Listing) -> dict[str, Any]:
    keys = ("vin", "year", "make", "model", "trim", "mileage", "condition", "price", "msrp", "transmission", "drivetrain", "exterior_color")
    return jsonable({k: getattr(listing, k) for k in keys}) | {"is_demo": listing.is_demo}


