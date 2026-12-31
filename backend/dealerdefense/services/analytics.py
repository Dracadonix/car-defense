"""Negotiation performance. Each kind of saving is reported on its own, and only documented ones count as verified."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import utcnow
from ..models import AuditEntry, DealerThread, Document, Message, Negotiation, Quote
from .money import D, cents, jsonable, usd
from .negotiation import vehicle_name

ZERO = Decimal(0)


def _removable(q: Quote) -> dict[str, Decimal]:
    return {i["label"].lower(): D(i["amount"]) for i in q.line_items if i.get("removable") and D(i["amount"]) > 0}


def _dealer_fees(q: Quote) -> Decimal:
    return sum((D(i["amount"]) for i in q.line_items if i.get("charge_class") == "dealer_imposed" and not i.get("removable")), ZERO)


def split_savings(first: Quote | None, last: Quote | None) -> dict[str, Decimal | None]:
    """Splits the fall between the first and last written OTD quote. Parts never add up to more than the total."""
    if first is None or last is None or first.otd_price is None or last.otd_price is None:
        return {"negotiated_total": None, "avoided_optional_charges": None, "reduced_fees": None, "negotiated_discount": None}
    total = first.otd_price - last.otd_price
    optional = fees = ZERO
    if first.line_items and last.line_items:
        before, after = _removable(first), _removable(last)
        optional = sum((max(a - after.get(k, ZERO), ZERO) for k, a in before.items()), ZERO)
        fees = max(_dealer_fees(first) - _dealer_fees(last), ZERO)
    capped = max(total, ZERO)
    optional = min(optional, capped)
    fees = min(fees, capped - optional)
    return {"negotiated_total": total, "avoided_optional_charges": optional, "reduced_fees": fees, "negotiated_discount": total - optional - fees}


def negotiation_metrics(db: Session, neg: Negotiation) -> dict[str, Any]:
    threads = list(db.scalars(select(DealerThread).where(DealerThread.negotiation_id == neg.id).order_by(DealerThread.created_at)))
    rows: list[dict[str, Any]] = []
    first_sent = last_event = None
    total_messages = 0
    for t in threads:
        quotes = [q for q in db.scalars(select(Quote).where(Quote.thread_id == t.id).order_by(Quote.created_at)) if q.otd_price is not None]
        messages = list(db.scalars(select(Message).where(Message.thread_id == t.id).order_by(Message.created_at)))
        sent = [m for m in messages if m.direction == "outbound" and m.status == "sent"]
        received = [m for m in messages if m.direction == "inbound"]
        total_messages += len(sent)
        for m in [*sent, *received]:
            when = m.sent_at or m.created_at
            first_sent = min(first_sent or when, when)
            last_event = max(last_event or when, when)
        first, last = (quotes[0], quotes[-1]) if quotes else (None, None)
        removed = sorted(set(_removable(first)) - set(_removable(last))) if first and last and last.line_items else []
        rows.append({
            "thread_id": t.id, "dealer": t.dealership.name, "status": t.status, "is_simulated": t.dealership.is_demo, "advertised_price": t.advertised_price,
            "initial_otd": first.otd_price if first else None, "final_otd": last.otd_price if last else None, "quotes": len(quotes),
            "otd_history": [{"at": q.created_at, "otd": q.otd_price} for q in quotes], "removed_addons": removed, "messages_sent": len(sent), "replies": len(received), **split_savings(first, last),
        })
    priced = [r for r in rows if r["final_otd"] is not None]
    best = min(priced, key=lambda r: r["final_otd"], default=None)

    agreement = None
    for doc in db.scalars(select(Document).where(Document.negotiation_id == neg.id, Document.status == "ready", Document.doc_type.in_(("purchase_agreement", "buyers_order"))).order_by(Document.created_at.desc())):
        otd = doc.extracted.get("fields", {}).get("otd_price", {}).get("value")
        if otd:
            agreement = {"document_id": doc.id, "filename": doc.filename, "otd": D(otd)}
            break
    # Verified needs three things: a signed-stage document, the user's confirmation, and an initial written quote.
    purchased = neg.outcome.get("purchased_thread_id")
    bought = next((r for r in rows if str(r["thread_id"]) == purchased), None)
    verified = cents(bought["initial_otd"] - agreement["otd"]) if bought and agreement and bought["initial_otd"] is not None else None

    v = neg.vehicle
    msrp, price = (D(v[k]) if v.get(k) else None for k in ("msrp", "price"))
    market = neg.strategy.get("market") or {}
    final_vehicle_price = None
    if best:
        q = db.scalars(select(Quote).where(Quote.thread_id == best["thread_id"], Quote.otd_price == best["final_otd"]).order_by(Quote.created_at.desc())).first()
        final_vehicle_price = q.vehicle_price if q else None
    simulated = any(r["is_simulated"] for r in rows)
    return {
        "vehicle": vehicle_name(v), "status": neg.status, "is_simulated": simulated, "threads": rows, "best": best,
        "competing_offers": len(priced), "messages_sent": total_messages, "hours_elapsed": round((last_event - first_sent).total_seconds() / 3600, 1) if first_sent and last_event else None,
        "savings": {
            "advertised_discount": cents(msrp - price) if msrp and price else None,
            "negotiated_discount": best["negotiated_discount"] if best else None,
            "avoided_optional_charges": best["avoided_optional_charges"] if best else None,
            "reduced_fees": best["reduced_fees"] if best else None,
            "negotiated_total": best["negotiated_total"] if best else None,
            "verified_purchase_savings": verified,
            "estimated_market_savings": cents(D(market["estimate"]) - final_vehicle_price) if market.get("estimate") and final_vehicle_price is not None else None,
        },
        "definitions": {
            "advertised_discount": "MSRP minus the advertised price. Available to anyone, so it is not counted as a saving.",
            "negotiated_discount": "Fall in the best dealer's written out-the-door price after removing the two rows below, including related tax.",
            "avoided_optional_charges": "Optional products in that dealer's first written quote that are gone from the latest one.",
            "reduced_fees": "Dealer fees that went down between the first and latest written quotes.",
            "negotiated_total": "First written out-the-door quote minus the latest one. The three rows above add up to this.",
            "verified_purchase_savings": "First written quote minus the total in your uploaded purchase document. Shown only after you confirm the purchase.",
            "estimated_market_savings": "Middle of comparable asking prices minus the negotiated vehicle price. An estimate, not a realized saving.",
        },
        "agreement": agreement,
    }


def build_report(db: Session, neg: Negotiation) -> dict[str, Any]:
    entries = db.scalars(select(AuditEntry).where(AuditEntry.negotiation_id == neg.id).order_by(AuditEntry.id))
    docs = db.scalars(select(Document).where(Document.negotiation_id == neg.id, Document.status == "ready"))
    return jsonable({
        "generated_at": utcnow(),
        "negotiation": {"id": neg.id, "title": neg.title, "mode": neg.mode, "status": neg.status, "target_otd": neg.target_otd, "max_otd": neg.max_otd, "created_at": neg.created_at},
        "metrics": negotiation_metrics(db, neg),
        "documents": [{"filename": d.filename, "type": d.doc_type, "findings": d.findings, "comparison": d.comparison} for d in docs],
        "timeline": [{"at": e.created_at, "actor": e.actor, "action": e.action, "decision": e.decision, "summary": e.summary} for e in entries],
    })


def report_csv(data: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)

    def safe(v: Any) -> Any:
        # Spreadsheet apps run cells that start with these characters as formulas.
        return f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t") and not v.lstrip("-").replace(".", "").isdigit() else v

    w.writerow(["Dealership", "Simulated", "Status", "Advertised price", "First OTD", "Latest OTD", "Negotiated discount", "Avoided optional charges", "Reduced fees", "Messages sent"])
    for r in data["metrics"]["threads"]:
        w.writerow([safe(r[k]) for k in ("dealer", "is_simulated", "status", "advertised_price", "initial_otd", "final_otd", "negotiated_discount", "avoided_optional_charges", "reduced_fees", "messages_sent")])
    w.writerow([])
    w.writerow(["Saving", "Amount", "What it means"])
    for k, v in data["metrics"]["savings"].items():
        w.writerow([k.replace("_", " ").capitalize(), v, data["metrics"]["definitions"].get(k, "")])
    return buf.getvalue().encode("utf-8-sig")


def report_pdf(title: str, data: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=title, author="DealerDefense", leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.8 * inch, bottomMargin=0.8 * inch)
    ss = getSampleStyleSheet()
    m = data["metrics"]

    def p(text: Any, style: str = "BodyText") -> Paragraph:
        return Paragraph(escape(str(text)), ss[style])

    def money(v: Any) -> str:
        return "Not available" if v is None else usd(v)

    def table(rows: list[list[Any]], widths: list[float]) -> Table:
        t = Table([[c if isinstance(c, Paragraph) else p(c) for c in r] for r in rows], colWidths=[w * inch for w in widths], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF3")), ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CCD6")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    story: list[Any] = [p("DealerDefense negotiation report", "Title"), p(f"{m['vehicle']}, generated {data['generated_at'][:10]}")]
    if m["is_simulated"]:
        story += [Spacer(1, 6), Paragraph("<b>SIMULATED: this report includes demonstration dealerships. The quotes and savings are not real.</b>", ss["BodyText"])]
    story += [p("Offers", "Heading2"), table([["Dealership", "First OTD", "Latest OTD", "Messages"]] + [[r["dealer"], money(r["initial_otd"]), money(r["final_otd"]), r["messages_sent"]] for r in m["threads"]], [3.0, 1.4, 1.4, 1.0])]
    story += [p("Savings", "Heading2"), table([["Kind", "Amount", "Meaning"]] + [[k.replace("_", " ").capitalize(), money(v), m["definitions"].get(k, "")] for k, v in m["savings"].items()], [1.8, 1.1, 3.9])]
    for d in data["documents"]:
        story += [p(f"Document: {d['filename']}", "Heading2")]
        diffs = d["comparison"].get("discrepancies", [])
        if diffs:
            story.append(table([["Item", "Agreed", "Document", "Page"]] + [[x["field"], x["expected"], x["actual"], x.get("page") or ""] for x in diffs], [2.4, 1.7, 1.7, 1.0]))
        for f in d["findings"][:20]:
            story.append(p(f"{f['title']}. {f['explanation']}"))
    story += [p("Audit trail", "Heading2"), table([["Time (UTC)", "Actor", "Event"]] + [[e["at"][:16].replace("T", " "), e["actor"], e["summary"][:300]] for e in data["timeline"][:300]], [1.3, 1.4, 4.1])]
    story += [Spacer(1, 10), p("Asking prices are not sale prices. This report is information, not legal, tax or financial advice.")]
    doc.build(story)
    return buf.getvalue()
