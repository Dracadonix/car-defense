from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from ...agents.agents import run_researcher
from ...agents.llm import LLMError, Tool
from ...agents.schemas import NoInput
from ...core.db import utcnow
from ...core.errors import Conflict, DomainError, Forbidden, Invalid
from ...core.security import new_token
from ...models import (
    AuditEntry,
    DealerThread,
    Document,
    Message,
    Negotiation,
    Notification,
    Quote,
    Report,
    SavedSearch,
    SavedVehicle,
)
from ...models.enums import MessageStatus, NegotiationMode, NegotiationStatus
from ...schemas.api import (
    ApproveIn,
    CompleteIn,
    ComposeIn,
    DealerTargetIn,
    Limits,
    MessageOut,
    NegotiationIn,
    NegotiationOut,
    NegotiationSummary,
    NegotiationUpdate,
    NotificationOut,
    Ok,
    QuoteOut,
    ReplyIn,
    ReportOut,
    ThreadOut,
)
from ...services import analytics, audit, pricing, usage, vehicles
from ...services import negotiation as engine
from ...services.money import D, jsonable, usd
from ...services.negotiation_strategy import suggest_limits
from ...services.notify import resolve
from ...services.ownership import owned, visible_dealership, visible_listing
from ..deps import CurrentUser, Db, heavy

router = APIRouter(tags=["negotiations"])
LIVE = (NegotiationStatus.active, NegotiationStatus.paused, NegotiationStatus.draft)


def _summary(db, neg: Negotiation) -> dict[str, Any]:
    otds = [t.current_otd for t in neg.threads if t.current_otd is not None]
    pending = db.scalar(select(func.count(Message.id)).join(DealerThread, DealerThread.id == Message.thread_id).where(DealerThread.negotiation_id == neg.id, Message.status == MessageStatus.pending_approval)) or 0
    return {"dealer_count": len(neg.threads), "best_otd": min(otds, default=None), "pending_approvals": pending, "is_simulated": any(t.dealership.is_demo for t in neg.threads)}


def _detail(db, neg: Negotiation) -> NegotiationOut:
    db.expire(neg, ["threads"])
    threads = []
    for t in neg.threads:
        db.expire(t, ["messages"])
        out = ThreadOut.model_validate(t)
        for m, mo in zip(t.messages, out.messages, strict=True):
            if m.direction == "outbound":
                mo.full_text = engine.render_body(neg, m)
        out.quotes = [QuoteOut.model_validate(q) for q in engine.thread_quotes(db, t)]
        threads.append(out)
    base = {c.name: getattr(neg, c.name) for c in Negotiation.__table__.columns}
    return NegotiationOut.model_validate({**base, **_summary(db, neg), "threads": threads, "communications_used": engine.communications_used(db, neg)})


def _authorize_mode(db, user, mode: str, confirmed: bool) -> None:
    if mode == NegotiationMode.bounded_autonomy:
        usage.require_feature(db, user, "bounded_autonomy")
        if not usage.flag(db, "autonomous_sending"):
            raise Forbidden("Autonomous sending is paused for everyone right now. Choose approval mode.")
        if not confirmed:
            raise Invalid("Confirm that messages may be sent within your limits without asking you first")


def _check_limits(limits: Limits) -> None:
    now = utcnow()
    if limits.expires_at <= now:
        raise Invalid("The end date must be in the future")
    if (limits.expires_at - now).days > 90:
        raise Invalid("The end date can be at most 90 days away")


@router.post("/negotiations/suggest-limits", dependencies=[heavy("suggest", 20)])
def suggest(body: dict[str, uuid.UUID], user: CurrentUser, db: Db) -> dict[str, Any]:
    if "listing_id" not in body:
        raise Invalid("Choose a vehicle")
    listing = visible_listing(db, body["listing_id"], user)
    market = vehicles.market_for(db, listing, user, user.zip_code)
    basis = listing.price or (D(market["estimate"]) if market["estimate"] else None)
    overhead, calc = Decimal(0), None
    if basis:
        calc = pricing.calculate_otd(pricing.OtdInput(vehicle_price=basis, state=user.state))
        overhead = calc["otd_price"] - basis
    s = suggest_limits(market, listing.price, overhead)
    if calc:
        s["reasons"].append("Tax uses the statewide rate only. Dealer fees and registration are not included, so leave room for them." if calc["tax_included"] else "Set your state in Settings to include tax in these figures.")
    return jsonable({**s, "market": {k: v for k, v in market.items() if k not in ("comparables",)}})


@router.get("/negotiations")
def list_negotiations(user: CurrentUser, db: Db) -> list[NegotiationSummary]:
    rows = db.scalars(select(Negotiation).where(Negotiation.user_id == user.id).order_by(Negotiation.created_at.desc()).limit(100))
    return [NegotiationSummary.model_validate(n).model_copy(update=_summary(db, n)) for n in rows]


def _add_thread(db, user, neg: Negotiation, d: DealerTargetIn) -> DealerThread:
    dealer = visible_dealership(db, d.dealership_id, user)
    email = d.contact_email or dealer.email
    engine.validate_channel(d.channel, is_demo=dealer.is_demo, contact_email=email)
    listing = visible_listing(db, d.listing_id or neg.listing_id, user)  # type: ignore[arg-type]
    if listing.dealership_id and listing.dealership_id != dealer.id and d.listing_id:
        raise Invalid(f"That vehicle is not listed by {dealer.name}")
    if not engine.configuration_accepted(neg, listing.trim):
        raise Invalid(f"The trim {listing.trim or '(unknown)'} is not in your list of acceptable configurations")
    same = listing.dealership_id in (None, dealer.id)
    thread = DealerThread(
        user_id=user.id, dealership_id=dealer.id, listing_id=listing.id if same else None, channel=d.channel, contact_email=email, reply_token=new_token(18).replace("-", "a").replace("_", "b").lower(),
        advertised_price=listing.price if same else None, dealership=dealer,
    )
    if dealer.is_demo and not same:
        thread.advertised_price = listing.price
    neg.threads.append(thread)
    return thread


@router.post("/negotiations", status_code=201, dependencies=[heavy("negotiation-create", 10)])
def create(body: NegotiationIn, user: CurrentUser, db: Db) -> NegotiationOut:
    usage.require_feature(db, user, "negotiation")
    live = db.scalar(select(func.count(Negotiation.id)).where(Negotiation.user_id == user.id, Negotiation.status.in_(LIVE))) or 0
    usage.check_cap(db, user, "active_negotiations", live)
    usage.check_cap(db, user, "dealers_per_negotiation", len(body.dealers) - 1)
    _authorize_mode(db, user, body.mode, body.confirm_autonomy)
    _check_limits(body)
    if len({d.dealership_id for d in body.dealers}) != len(body.dealers):
        raise Invalid("Each dealership can be added once")
    listing = visible_listing(db, body.listing_id, user)
    snapshot = engine.listing_snapshot(listing)
    market = vehicles.market_for(db, listing, user, user.zip_code)
    neg = Negotiation(
        user_id=user.id, listing_id=listing.id, title=body.title or engine.vehicle_name(snapshot), vehicle=snapshot, mode=body.mode.value, status=NegotiationStatus.draft.value,
        **body.model_dump(include=set(Limits.model_fields)), authorized_channels=sorted({d.channel for d in body.dealers}), autonomy_authorized_at=utcnow() if body.mode == NegotiationMode.bounded_autonomy else None,
        buyer_name=body.buyer_name, strategy=jsonable({"market": {k: v for k, v in market.items() if k != "comparables"}}),
    )
    db.add(neg)
    for d in body.dealers:
        _add_thread(db, user, neg, d)
    db.flush()
    audit.record(db, user.id, "user", "mandate_created", f"Created a negotiation in {body.mode.value.replace('_', ' ')} mode", negotiation_id=neg.id, data=_mandate_data(neg))
    db.commit()
    return _detail(db, neg)


def _mandate_data(neg: Negotiation) -> dict[str, Any]:
    keys = ("mode", "target_otd", "max_otd", "max_total_fees", "acceptable_configurations", "acceptable_fee_labels", "max_communications", "authorized_channels", "expires_at")
    return {k: getattr(neg, k) for k in keys} | {"dealerships": [t.dealership.name for t in neg.threads]}


@router.get("/negotiations/{negotiation_id}")
def detail(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> NegotiationOut:
    return _detail(db, owned(db, Negotiation, negotiation_id, user))


@router.patch("/negotiations/{negotiation_id}")
def update(negotiation_id: uuid.UUID, body: NegotiationUpdate, user: CurrentUser, db: Db) -> NegotiationOut:
    neg = owned(db, Negotiation, negotiation_id, user, lock=True)
    if neg.status in (NegotiationStatus.completed, NegotiationStatus.cancelled):
        raise Conflict(f"This negotiation is {neg.status}")
    if body.mode and body.mode != neg.mode:
        _authorize_mode(db, user, body.mode, body.confirm_autonomy)
        neg.mode = body.mode.value
        neg.autonomy_authorized_at = utcnow() if body.mode == NegotiationMode.bounded_autonomy else None
    if body.limits:
        _check_limits(body.limits)
        raised = body.limits.max_otd > neg.max_otd or body.limits.max_communications > neg.max_communications or body.limits.expires_at > neg.expires_at
        if neg.mode == NegotiationMode.bounded_autonomy and raised and not body.confirm_autonomy:
            raise Invalid("Confirm the wider limits for autonomous messages")
        for k, v in body.limits.model_dump().items():
            setattr(neg, k, v)
        if neg.status == NegotiationStatus.expired:
            neg.status = NegotiationStatus.paused.value
    audit.record(db, user.id, "user", "mandate_updated", "Changed the limits or mode", negotiation_id=neg.id, data=_mandate_data(neg))
    db.commit()
    return _detail(db, neg)


@router.post("/negotiations/{negotiation_id}/dealers", status_code=201)
def add_dealer(negotiation_id: uuid.UUID, body: DealerTargetIn, user: CurrentUser, db: Db) -> NegotiationOut:
    neg = owned(db, Negotiation, negotiation_id, user, lock=True)
    if neg.status not in LIVE:
        raise Conflict(f"This negotiation is {neg.status}")
    usage.check_cap(db, user, "dealers_per_negotiation", len(neg.threads))
    if any(t.dealership_id == body.dealership_id for t in neg.threads):
        raise Conflict("That dealership is already in this negotiation")
    thread = _add_thread(db, user, neg, body)
    neg.authorized_channels = sorted({*neg.authorized_channels, body.channel})
    db.flush()
    audit.record(db, user.id, "user", "dealer_authorized", f"Authorized contact with {thread.dealership.name}", negotiation_id=neg.id, thread_id=thread.id)
    if neg.status == NegotiationStatus.active:
        engine.jobs.enqueue(db, "advance", {"negotiation_id": neg.id, "thread_id": thread.id})
    db.commit()
    return _detail(db, neg)


def _transition(db, user, negotiation_id: uuid.UUID, allowed: tuple[NegotiationStatus, ...], to: NegotiationStatus, label: str) -> Negotiation:
    neg = owned(db, Negotiation, negotiation_id, user, lock=True)
    if neg.status not in allowed:
        raise Conflict(f"This negotiation is {neg.status}")
    neg.status = to.value
    if to in (NegotiationStatus.completed, NegotiationStatus.cancelled):
        resolve(db, user.id, engine.link(neg.id))
    audit.record(db, user.id, "user", label, f"Negotiation {to.value}", negotiation_id=neg.id)
    return neg


@router.post("/negotiations/{negotiation_id}/start")
def start(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> NegotiationOut:
    neg = _transition(db, user, negotiation_id, (NegotiationStatus.draft, NegotiationStatus.paused), NegotiationStatus.active, "started")
    if neg.expires_at <= utcnow():
        raise Conflict("The end date has passed. Choose a new one first.")
    engine.start(db, neg)
    db.commit()
    return _detail(db, neg)


@router.post("/negotiations/{negotiation_id}/pause")
def pause(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> NegotiationOut:
    neg = _transition(db, user, negotiation_id, (NegotiationStatus.active,), NegotiationStatus.paused, "paused")
    db.commit()
    return _detail(db, neg)


@router.post("/negotiations/{negotiation_id}/cancel")
def cancel(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> NegotiationOut:
    neg = _transition(db, user, negotiation_id, (*LIVE, NegotiationStatus.expired), NegotiationStatus.cancelled, "cancelled")
    neg.completed_at = utcnow()
    db.commit()
    return _detail(db, neg)


@router.post("/negotiations/{negotiation_id}/complete")
def complete(negotiation_id: uuid.UUID, body: CompleteIn, user: CurrentUser, db: Db) -> NegotiationOut:
    """Records what the user decided. It tells no one and accepts nothing."""
    neg = _transition(db, user, negotiation_id, (NegotiationStatus.active, NegotiationStatus.paused, NegotiationStatus.expired), NegotiationStatus.completed, "completed")
    if body.purchased_thread_id and not any(t.id == body.purchased_thread_id for t in neg.threads):
        raise Invalid("That dealership is not in this negotiation")
    neg.outcome = {"purchased_thread_id": str(body.purchased_thread_id) if body.purchased_thread_id else None, "agreed_terms": body.agreed_terms.model_dump(mode="json", exclude_none=True)}
    neg.completed_at = utcnow()
    db.commit()
    return _detail(db, neg)


def _thread(db, user, negotiation_id: uuid.UUID, thread_id: uuid.UUID) -> tuple[Negotiation, DealerThread]:
    neg = owned(db, Negotiation, negotiation_id, user)
    thread = owned(db, DealerThread, thread_id, user)
    if thread.negotiation_id != neg.id:
        raise Invalid("That dealership is not in this negotiation")
    return neg, thread


@router.post("/negotiations/{negotiation_id}/threads/{thread_id}/advance", dependencies=[heavy("advance", 10)])
def advance(negotiation_id: uuid.UUID, thread_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    neg, thread = _thread(db, user, negotiation_id, thread_id)
    result = engine.advance(db, neg.id, thread.id)
    db.commit()
    return result


@router.post("/negotiations/{negotiation_id}/threads/{thread_id}/messages", status_code=201)
def compose(negotiation_id: uuid.UUID, thread_id: uuid.UUID, body: ComposeIn, user: CurrentUser, db: Db) -> MessageOut:
    """A message the user writes. It follows the same limits, and still waits for an explicit send."""
    _, thread = _thread(db, user, negotiation_id, thread_id)
    neg = engine.lock(db, negotiation_id)
    msg = Message(user_id=user.id, thread_id=thread.id, direction="outbound", channel=thread.channel, status=MessageStatus.pending_approval.value, action_type=body.action_type.value, subject=body.subject, body=body.body, offer_otd=body.offer_otd, author="user", is_simulated=thread.dealership.is_demo, policy={"reason": "Written by you"})
    db.add(msg)
    db.flush()
    audit.record(db, user.id, "user", "compose_message", "Wrote a message", negotiation_id=neg.id, thread_id=thread.id, data={"message_id": msg.id, "action": msg.action_type})
    db.commit()
    return MessageOut.model_validate(msg)


@router.post("/negotiations/{negotiation_id}/threads/{thread_id}/replies", status_code=201)
def record_reply(negotiation_id: uuid.UUID, thread_id: uuid.UUID, body: ReplyIn, user: CurrentUser, db: Db) -> MessageOut:
    """The user pastes a reply that reached them outside DealerDefense."""
    _, thread = _thread(db, user, negotiation_id, thread_id)
    msg = engine.receive(db, thread, body.body, entered_by_user=True)
    db.commit()
    return MessageOut.model_validate(msg)


@router.post("/messages/{message_id}/approve")
def approve(message_id: uuid.UUID, body: ApproveIn, user: CurrentUser, db: Db) -> MessageOut:
    msg = owned(db, Message, message_id, user)
    try:
        engine.approve(db, user, msg, subject=body.subject, body=body.body, offer=body.offer_otd)
    except Invalid as exc:
        # Keep the audit entry for the refused approval, but not the edit itself.
        db.rollback()
        thread = owned(db, DealerThread, msg.thread_id, user)
        audit.record(db, user.id, "user", "approve_message", "Approval refused by policy", negotiation_id=thread.negotiation_id, thread_id=thread.id, decision="deny", data={"message_id": message_id, "codes": exc.details.get("codes", [])})
        db.commit()
        raise
    db.commit()
    return MessageOut.model_validate(msg)


@router.post("/messages/{message_id}/reject")
def reject(message_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    engine.reject(db, user, owned(db, Message, message_id, user))
    db.commit()
    return Ok()


@router.post("/messages/{message_id}/sent")
def mark_sent(message_id: uuid.UUID, user: CurrentUser, db: Db) -> MessageOut:
    """Manual channel: the user confirms that they sent the prepared message."""
    msg = owned(db, Message, message_id, user)
    thread = owned(db, DealerThread, msg.thread_id, user)
    neg = engine.lock(db, thread.negotiation_id)
    db.refresh(msg)
    if msg.status != MessageStatus.ready_to_send:
        raise Conflict("This message is not waiting to be sent")
    engine.mark_sent(db, neg, thread, msg, actor="user")
    db.commit()
    return MessageOut.model_validate(msg)


@router.post("/negotiations/{negotiation_id}/briefing", dependencies=[heavy("briefing", 5)])
def briefing(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    neg = owned(db, Negotiation, negotiation_id, user)
    market = neg.strategy.get("market") or {}
    llm, note = usage.get_llm(db, user.id)
    text, method = None, "rules"

    def recalls_tool(_: Any) -> str:
        import json

        v = neg.vehicle
        try:
            return json.dumps(vehicles.recalls(v["make"], v["model"], v["year"], user.id)[:10])
        except (DomainError, KeyError) as exc:
            return f"No recall data: {getattr(exc, 'message', 'missing vehicle details')}"

    if llm:
        import json

        tools = [
            Tool("get_vehicle", "The vehicle being negotiated, with its advertised price and MSRP.", NoInput, lambda _: json.dumps(neg.vehicle)),
            Tool("get_price_analysis", "Market analysis from comparable advertised listings, including confidence and method.", NoInput, lambda _: json.dumps(market)),
            Tool("get_recalls", "Open recall campaigns from NHTSA for this make, model and year.", NoInput, recalls_tool),
        ]
        try:
            text, method = run_researcher(llm, tools), "claude"
        except LLMError as exc:
            note = str(exc)
    if text is None:
        text = _rules_briefing(neg, market)
    neg.strategy = {**neg.strategy, "briefing": {"text": text, "method": method, "note": note, "at": utcnow().isoformat()}}
    audit.record(db, user.id, "agent:researcher", "briefing", "Prepared a briefing", negotiation_id=neg.id, data={"engine": method})
    db.commit()
    return neg.strategy["briefing"]


def _rules_briefing(neg: Negotiation, market: dict[str, Any]) -> str:
    parts = [market.get("headline", "There is no market analysis for this vehicle.") + "."]
    parts += market.get("reasons", [])
    if market.get("estimate"):
        parts.append(f"The middle of the comparable asking prices is {usd(market['estimate'])}, with {market['confidence']['level']} confidence. Asking prices are not sale prices.")
    dom = neg.vehicle.get("days_on_market")
    if dom:
        parts.append(f"The car has been listed for {dom} days.")
    parts.append("Ask every dealership for an itemized out-the-door price in writing first. Question optional products next, and discuss the vehicle price last. Keep financing and any trade-in separate.")
    return "\n\n".join(parts)


@router.get("/negotiations/{negotiation_id}/audit")
def audit_trail(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    neg = owned(db, Negotiation, negotiation_id, user)
    rows = db.scalars(select(AuditEntry).where(AuditEntry.negotiation_id == neg.id, AuditEntry.user_id == user.id).order_by(AuditEntry.id.desc()).limit(500))
    return {"chain": audit.verify_chain(db, user.id), "entries": [{"id": e.id, "at": e.created_at, "actor": e.actor, "action": e.action, "decision": e.decision, "summary": e.summary, "data": e.data, "thread_id": e.thread_id} for e in rows]}


@router.get("/negotiations/{negotiation_id}/analytics")
def negotiation_analytics(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    return jsonable(analytics.negotiation_metrics(db, owned(db, Negotiation, negotiation_id, user)))


@router.post("/negotiations/{negotiation_id}/reports", status_code=201)
def create_report(negotiation_id: uuid.UUID, user: CurrentUser, db: Db) -> ReportOut:
    neg = owned(db, Negotiation, negotiation_id, user)
    r = Report(user_id=user.id, negotiation_id=neg.id, title=f"{neg.title} report", data=analytics.build_report(db, neg))
    db.add(r)
    db.commit()
    return ReportOut.model_validate(r)


@router.get("/reports")
def reports(user: CurrentUser, db: Db) -> list[ReportOut]:
    return [ReportOut.model_validate(r) for r in db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(100))]


@router.get("/reports/{report_id}")
def report(report_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    r = owned(db, Report, report_id, user)
    return {"id": r.id, "title": r.title, "created_at": r.created_at, "data": r.data}


@router.get("/reports/{report_id}/download.{fmt}")
def download_report(report_id: uuid.UUID, fmt: str, user: CurrentUser, db: Db) -> Response:
    r = owned(db, Report, report_id, user)
    usage.require_feature(db, user, "advanced_reports")
    if fmt == "pdf":
        content, media = analytics.report_pdf(r.title, r.data), "application/pdf"
    elif fmt == "csv":
        content, media = analytics.report_csv(r.data), "text/csv; charset=utf-8"
    else:
        raise Invalid("Choose pdf or csv")
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="dealerdefense-report-{str(r.id)[:8]}.{fmt}"'})


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: Db) -> dict[str, Any]:
    negs = list(db.scalars(select(Negotiation).where(Negotiation.user_id == user.id).order_by(Negotiation.created_at.desc()).limit(50)))
    live = [n for n in negs if n.status in LIVE]
    summaries = [NegotiationSummary.model_validate(n).model_copy(update=_summary(db, n)) for n in live]
    offers = db.scalars(select(Quote).where(Quote.user_id == user.id, Quote.otd_price.is_not(None)).order_by(Quote.otd_price).limit(5))
    replies = db.scalars(select(Message).where(Message.user_id == user.id, Message.direction == "inbound").order_by(Message.created_at.desc()).limit(5))
    actions = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.needs_action, Notification.read_at.is_(None)).order_by(Notification.created_at.desc()).limit(10))
    alerts = db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc()).limit(20))
    metrics = {n.id: analytics.negotiation_metrics(db, n) for n in negs[:20]}
    real = [m for m in metrics.values() if not m["is_simulated"]]

    def total(items, key):
        vals = [D(m["savings"][key]) for m in items if m["savings"][key] is not None]
        return sum(vals, Decimal(0)) if vals else None

    return jsonable({
        "negotiations": [s.model_dump() for s in summaries],
        "saved_vehicles": db.scalar(select(func.count(SavedVehicle.id)).where(SavedVehicle.user_id == user.id)),
        "saved_searches": db.scalar(select(func.count(SavedSearch.id)).where(SavedSearch.user_id == user.id)),
        "best_offers": [QuoteOut.model_validate(q).model_dump() for q in offers],
        "recent_replies": [{"id": m.id, "negotiation_id": m.thread.negotiation_id, "dealer": m.thread.dealership.name, "summary": (m.analysis.get("result") or {}).get("summary") or "Being analyzed", "at": m.created_at, "is_simulated": m.is_simulated} for m in replies],
        "actions": [NotificationOut.model_validate(a).model_dump() for a in actions],
        "document_alerts": [{"id": d.id, "filename": d.filename, "high": sum(f["severity"] == "high" for f in d.findings), "discrepancies": len(d.comparison.get("discrepancies", [])), "status": d.status} for d in alerts if d.status == "failed" or d.findings or d.comparison.get("discrepancies")][:5],
        "savings": {"negotiated": total(real, "negotiated_total"), "verified": total(real, "verified_purchase_savings"), "simulated_negotiated": total([m for m in metrics.values() if m["is_simulated"]], "negotiated_total")},
    })
