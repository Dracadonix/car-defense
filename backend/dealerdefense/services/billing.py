"""Stripe subscriptions. Card details stay on Stripe's hosted pages and never reach this application."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import stripe
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import Conflict, DomainError, Invalid, NotConfigured, ProviderError
from ..models import Plan, StripeEvent, Subscription, User
from .audit import security_event

log = logging.getLogger(__name__)


def client() -> stripe.StripeClient:
    s = get_settings()
    if not s.stripe_configured or s.stripe_secret_key is None:
        raise NotConfigured("Billing is not configured yet")
    return stripe.StripeClient(s.stripe_secret_key.get_secret_value(), max_network_retries=2)


def subscription_for(db: Session, user: User) -> Subscription:
    db.execute(insert(Subscription).values(user_id=user.id, plan_code="free").on_conflict_do_nothing(index_elements=["user_id"]))
    return db.scalars(select(Subscription).where(Subscription.user_id == user.id)).one()


def checkout_url(db: Session, user: User, plan_code: str) -> str:
    plan = db.get(Plan, plan_code)
    if plan is None or not plan.is_public or plan.code == "free":
        raise Invalid("That plan is not available")
    api = client()
    if not plan.stripe_price_id:
        raise NotConfigured("This plan has no Stripe price yet. An administrator can add one.")
    sub = subscription_for(db, user)
    if sub.source == "stripe" and sub.stripe_subscription_id and sub.status in ("active", "trialing", "past_due"):
        raise Conflict("You already have a subscription. Change it from the billing portal.")
    url = get_settings().app_url
    try:
        if not sub.stripe_customer_id:
            customer = api.v1.customers.create({"email": user.email, "metadata": {"user_id": str(user.id)}})
            sub.stripe_customer_id = customer.id
            db.commit()
        session = api.v1.checkout.sessions.create({
            "mode": "subscription", "customer": sub.stripe_customer_id, "line_items": [{"price": plan.stripe_price_id, "quantity": 1}], "client_reference_id": str(user.id),
            "subscription_data": {"metadata": {"user_id": str(user.id), "plan_code": plan.code}}, "success_url": f"{url}/account?billing=success", "cancel_url": f"{url}/account?billing=cancelled",
        })
    except stripe.StripeError as exc:
        log.warning("stripe checkout failed", extra={"data": {"code": getattr(exc, "code", None)}})
        raise ProviderError("Stripe could not start the checkout") from exc
    if not session.url:
        raise ProviderError("Stripe did not return a checkout page")
    return session.url


def portal_url(db: Session, user: User) -> str:
    sub = subscription_for(db, user)
    if not sub.stripe_customer_id:
        raise Conflict("There is no billing account yet")
    api = client()
    try:
        return api.v1.billing_portal.sessions.create({"customer": sub.stripe_customer_id, "return_url": f"{get_settings().app_url}/account"}).url
    except stripe.StripeError as exc:
        raise ProviderError("Stripe could not open the billing portal") from exc


def cancel_for_deletion(db: Session, user: User) -> None:
    """Stops billing before an account is deleted. Fails loudly, so nobody keeps paying for a deleted account."""
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user.id))
    if not sub or not sub.stripe_subscription_id or sub.status in ("canceled", "incomplete_expired"):
        return
    api = client()
    try:
        api.v1.subscriptions.cancel(sub.stripe_subscription_id)
    except stripe.InvalidRequestError:
        return  # Already gone at Stripe.
    except stripe.StripeError as exc:
        raise ProviderError("Your subscription could not be cancelled, so the account was not deleted. Try again.") from exc


def handle_webhook(db: Session, payload: bytes, signature: str | None) -> str:
    s = get_settings()
    if s.stripe_webhook_secret is None:
        raise NotConfigured("Billing is not configured yet")
    try:
        event: Any = stripe.Webhook.construct_event(payload, signature, s.stripe_webhook_secret.get_secret_value())
    except (ValueError, stripe.SignatureVerificationError) as exc:
        security_event(db, "stripe_signature_invalid", "warning")
        db.commit()
        raise DomainError("Invalid signature") from exc
    if db.scalar(insert(StripeEvent).values(id=event["id"]).on_conflict_do_nothing().returning(StripeEvent.id)) is None:
        return "duplicate"
    if event["type"].startswith("customer.subscription."):
        _sync(db, event["data"]["object"], deleted=event["type"].endswith(".deleted"), event_created=event["created"])
    db.commit()
    return "ok"


def _get(obj: Any, key: str) -> Any:
    try:
        return obj[key]
    except (KeyError, TypeError):
        return None


def _sync(db: Session, obj: Any, *, deleted: bool, event_created: int) -> None:
    sub = db.scalar(select(Subscription).where(Subscription.stripe_customer_id == obj["customer"]).with_for_update())
    if sub is None:
        log.warning("subscription event for an unknown customer")
        return
    when = datetime.fromtimestamp(event_created, UTC)
    # Stripe does not guarantee order, so an older event for the same subscription must not undo a newer one.
    if sub.source == "stripe" and sub.stripe_subscription_id == obj["id"] and sub.updated_at > when and not deleted:
        return
    if deleted and sub.stripe_subscription_id not in (None, obj["id"]):
        return
    item = obj["items"]["data"][0]
    plan = db.scalar(select(Plan).where(Plan.stripe_price_id == item["price"]["id"]))
    if plan is None and not deleted:
        log.error("no plan matches the Stripe price")
        raise DomainError("No plan matches this Stripe price")
    sub.source, sub.stripe_subscription_id, sub.updated_at = "stripe", obj["id"], when
    sub.status = "canceled" if deleted else obj["status"]
    sub.cancel_at_period_end = bool(_get(obj, "cancel_at_period_end"))
    if plan is not None:
        sub.plan_code = "free" if deleted else plan.code
    elif deleted:
        sub.plan_code = "free"
    end = _get(item, "current_period_end") or _get(obj, "current_period_end")
    sub.current_period_end = datetime.fromtimestamp(end, UTC) if end else None
