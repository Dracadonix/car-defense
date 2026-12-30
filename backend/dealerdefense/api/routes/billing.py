from __future__ import annotations

import json
import re
import time
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from pydantic import ValidationError
from sqlalchemy import select

from ...core.config import get_settings
from ...core.errors import DomainError, Invalid, NotConfigured
from ...core.security import sign
from ...models import DealerThread, Plan
from ...schemas.api import CheckoutIn, InboundEmail, Ok, PlanOut, UrlOut
from ...services import billing, negotiation
from ...services.audit import security_event
from ..deps import CurrentUser, Db, rate

router = APIRouter(tags=["billing"])


@router.get("/plans")
def plans(db: Db) -> list[PlanOut]:
    ready = get_settings().stripe_configured
    return [PlanOut.model_validate(p).model_copy(update={"available": p.code == "free" or (ready and bool(p.stripe_price_id))}) for p in db.scalars(select(Plan).where(Plan.is_public).order_by(Plan.sort_order))]


@router.get("/billing")
def my_billing(user: CurrentUser, db: Db) -> dict[str, Any]:
    s = billing.subscription_for(db, user)
    db.commit()
    return {"plan": s.plan_code, "status": s.status, "source": s.source, "current_period_end": s.current_period_end, "cancel_at_period_end": s.cancel_at_period_end, "can_manage": bool(s.stripe_customer_id)}


@router.post("/billing/checkout")
def checkout(body: CheckoutIn, user: CurrentUser, db: Db) -> UrlOut:
    return UrlOut(url=billing.checkout_url(db, user, body.plan))


@router.post("/billing/portal")
def portal(user: CurrentUser, db: Db) -> UrlOut:
    return UrlOut(url=billing.portal_url(db, user))



@router.post("/webhooks/stripe", dependencies=[rate("stripe-webhook", 600, 60)])
async def stripe_webhook(request: Request, db: Db, stripe_signature: Annotated[str | None, Header()] = None) -> Ok:
    from starlette.concurrency import run_in_threadpool

    payload = await request.body()
    return Ok(message=await run_in_threadpool(billing.handle_webhook, db, payload, stripe_signature))


@router.post("/webhooks/inbound-email", dependencies=[rate("inbound-email", 300, 60)])
async def inbound_email(request: Request, db: Db, x_dd_timestamp: Annotated[str, Header()] = "", x_dd_signature: Annotated[str, Header()] = "") -> Ok:
    from starlette.concurrency import run_in_threadpool

    payload = await request.body()
    return await run_in_threadpool(_inbound, db, payload, x_dd_timestamp, x_dd_signature)


def _inbound(db, payload: bytes, timestamp: str, signature: str) -> Ok:
    import hmac

    s = get_settings()
    if not s.inbound_email_configured or s.inbound_webhook_secret is None:
        raise NotConfigured("Inbound email is not configured")
    expected = sign(timestamp.encode() + b"." + payload, s.inbound_webhook_secret.get_secret_value())
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > 300 or not hmac.compare_digest(expected.encode(), signature.encode()):
        security_event(db, "inbound_signature_invalid", "warning")
        db.commit()
        raise DomainError("Invalid signature")
    try:
        mail = InboundEmail.model_validate(json.loads(payload))
    except (ValueError, ValidationError) as exc:
        raise Invalid("Malformed message") from exc
    m = re.search(r"negotiate\+([a-z0-9]{10,40})@", mail.to.lower())
    thread = db.scalar(select(DealerThread).where(DealerThread.reply_token == m.group(1))) if m else None
    if thread is None:
        return Ok(message="ignored")  # Accepted, so the mail service does not retry forever.
    negotiation.receive(db, thread, strip_quoted(mail.text), sender=mail.sender, external_id=mail.message_id)
    db.commit()
    return Ok(message="accepted")


def strip_quoted(text: str) -> str:
    """Drops the quoted copy of our own message so its figures are not read as the dealer's."""
    out = []
    for line in text.splitlines():
        if re.match(r"^\s*(On .{5,120} wrote:|-{2,}\s*Original Message\s*-{2,}|_{10,})\s*$", line, re.I):
            break
        if not line.lstrip().startswith(">"):
            out.append(line)
    return "\n".join(out).strip() or text
