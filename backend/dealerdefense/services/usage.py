"""Plan entitlements, metered usage and provider-call records."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..agents.llm import LLM, ClaudeLLM, LLMError, Usage
from ..core.config import get_settings
from ..core.db import session_factory, utcnow
from ..core.errors import PlanLimit
from ..models import FeatureFlag, Plan, ProviderCall, Subscription, UsageCounter, User

METRICS = {
    "vehicle_searches": "Vehicle searches",
    "price_analyses": "Price analyses",
    "document_analyses": "Document analyses",
    "ai_actions": "AI-assisted steps",
}
CAPS = {"active_negotiations": "Active negotiations", "dealers_per_negotiation": "Dealerships per negotiation", "monitored_searches": "Monitored searches"}
FEATURES = {
    "negotiation": "Negotiation assistance",
    "bounded_autonomy": "Bounded autonomous negotiation",
    "advanced_reports": "Downloadable reports",
    "ai": "Claude-powered analysis",
}
DEFAULT_PLANS: list[dict[str, Any]] = [
    {"code": "free", "name": "Free", "description": "Research a car and check a deal by hand.", "sort_order": 0,
     "limits": {"vehicle_searches": 25, "price_analyses": 10, "document_analyses": 2, "ai_actions": 5, "active_negotiations": 1, "dealers_per_negotiation": 2, "monitored_searches": 0},
     "features": {"negotiation": True, "bounded_autonomy": False, "advanced_reports": False, "ai": True}},
    {"code": "plus", "name": "Consumer Plus", "description": "More research, more document checks and negotiation help.", "sort_order": 1,
     "limits": {"vehicle_searches": 300, "price_analyses": 150, "document_analyses": 25, "ai_actions": 150, "active_negotiations": 3, "dealers_per_negotiation": 5, "monitored_searches": 5},
     "features": {"negotiation": True, "bounded_autonomy": False, "advanced_reports": True, "ai": True}},
    {"code": "pro", "name": "Consumer Pro", "description": "Bounded autonomous negotiation across many dealerships.", "sort_order": 2,
     "limits": {"vehicle_searches": None, "price_analyses": None, "document_analyses": 100, "ai_actions": 1000, "active_negotiations": 10, "dealers_per_negotiation": 15, "monitored_searches": 25},
     "features": {"negotiation": True, "bounded_autonomy": True, "advanced_reports": True, "ai": True}},
]
DEFAULT_FLAGS = {
    "registration": "Allow new accounts",
    "autonomous_sending": "Allow bounded-autonomy messages to be sent without approval",
    "ai_agents": "Use Claude when it is configured",
    "inventory_search": "Allow searches against inventory providers",
}
LIVE_STATUSES = {"active", "trialing", "past_due"}


def current_plan(db: Session, user_id: uuid.UUID) -> Plan:
    sub = db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    code = sub.plan_code if sub and sub.status in LIVE_STATUSES else "free"
    plan = db.get(Plan, code) or db.get(Plan, "free")
    if plan is None:
        raise RuntimeError("Plans are not seeded. Run: python -m dealerdefense.cli seed")
    return plan


def period() -> str:
    return utcnow().strftime("%Y-%m")


def flag(db: Session, key: str) -> bool:
    row = db.get(FeatureFlag, key)
    return row.enabled if row else key in DEFAULT_FLAGS


def has_feature(db: Session, user: User, feature: str) -> bool:
    return bool(current_plan(db, user.id).features.get(feature))


def require_feature(db: Session, user: User, feature: str) -> None:
    if not has_feature(db, user, feature):
        raise PlanLimit(f"{FEATURES[feature]} is not part of your plan", details={"feature": feature})


def consume(db: Session, user_id: uuid.UUID, metric: str) -> None:
    """Counts one use atomically, or raises when the monthly limit is reached. Rolls back with the request."""
    limit = current_plan(db, user_id).limits.get(metric, 0)
    label = METRICS[metric].lower()
    stmt = insert(UsageCounter).values(user_id=user_id, period=period(), metric=metric, count=1)
    upsert = stmt.on_conflict_do_update(
        index_elements=["user_id", "period", "metric"], set_={"count": UsageCounter.count + 1},
        where=None if limit is None else UsageCounter.count < limit,
    ).returning(UsageCounter.count)
    if limit == 0 or db.scalar(upsert) is None:
        raise PlanLimit(f"You have used all {limit} {label} in your plan this month", details={"metric": metric, "limit": limit})


def check_cap(db: Session, user: User, cap: str, current: int) -> None:
    limit = current_plan(db, user.id).limits.get(cap, 0)
    if limit is not None and current >= limit:
        raise PlanLimit(f"Your plan allows {limit} {CAPS[cap].lower()}", details={"cap": cap, "limit": limit})


def usage_summary(db: Session, user_id: uuid.UUID) -> list[dict[str, Any]]:
    plan = current_plan(db, user_id)
    rows = {r.metric: r.count for r in db.scalars(select(UsageCounter).where(UsageCounter.user_id == user_id, UsageCounter.period == period()))}
    return [{"metric": m, "label": label, "used": rows.get(m, 0), "limit": plan.limits.get(m, 0)} for m, label in METRICS.items()]


def record_call(provider: str, operation: str, ok: bool, *, user_id: uuid.UUID | None = None, error: str | None = None, model: str | None = None,
                input_tokens: int = 0, output_tokens: int = 0, duration_ms: int = 0) -> None:
    """Saved in its own transaction so failed requests are still counted."""
    with session_factory()() as db:
        db.add(ProviderCall(provider=provider, operation=operation, ok=ok, user_id=user_id, error=error, model=model, input_tokens=input_tokens, output_tokens=output_tokens, duration_ms=duration_ms))
        db.commit()


# Tests replace this to supply a scripted model.
llm_factory: Callable[[Callable[[Usage], None]], LLM] | None = None


def get_llm(db: Session, user_id: uuid.UUID) -> tuple[LLM | None, str | None]:
    """Claude for this user, or (None, reason) when the rules engine should run instead."""
    if llm_factory is None and not get_settings().ai_configured:
        return None, "Claude is not configured, so the built-in rules engine was used."
    if not flag(db, "ai_agents") or not current_plan(db, user_id).features.get("ai"):
        return None, "Claude analysis is turned off, so the built-in rules engine was used."
    try:
        consume(db, user_id, "ai_actions")
    except PlanLimit as exc:
        return None, f"{exc.message}, so the built-in rules engine was used."

    def sink(u: Usage) -> None:
        record_call("anthropic", u.agent, u.ok, user_id=user_id, error=u.error, model=u.model, input_tokens=u.input_tokens, output_tokens=u.output_tokens, duration_ms=u.duration_ms)

    try:
        return (llm_factory(sink) if llm_factory else ClaudeLLM(sink)), None
    except LLMError as exc:
        return None, str(exc)
