from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter
from sqlalchemy import case, func, select

from ...core.config import get_settings
from ...core.db import utcnow
from ...core.errors import Invalid, NotFound
from ...models import (
    ErrorEvent,
    FeatureFlag,
    Job,
    Plan,
    ProviderCall,
    SecurityEvent,
    Subscription,
    SystemSetting,
    User,
)
from ...schemas.api import AdminUserUpdate, FlagUpdate, Ok, PlanUpdate, SettingUpdate
from ...services import auth, billing, usage
from ...services.audit import security_event
from ..deps import AdminUser, Db

router = APIRouter(prefix="/admin", tags=["admin"])
SETTINGS = {"announcement": "Banner shown to every signed-in user: {\"text\": \"...\"}"}


@router.get("/overview")
def overview(_: AdminUser, db: Db) -> dict[str, Any]:
    day, month = utcnow() - timedelta(days=1), utcnow() - timedelta(days=30)
    s = get_settings()
    calls = db.execute(
        select(ProviderCall.provider, func.count(), func.sum(case((ProviderCall.ok, 0), else_=1)), func.max(case((ProviderCall.ok, ProviderCall.created_at))), func.avg(ProviderCall.duration_ms))
        .where(ProviderCall.created_at > day).group_by(ProviderCall.provider)
    ).all()
    seen = {r[0]: {"calls_24h": r[1], "errors_24h": int(r[2] or 0), "last_success": r[3], "avg_ms": round(float(r[4] or 0))} for r in calls}
    configured = {"anthropic": s.ai_configured, "nhtsa": s.nhtsa_enabled, "marketcheck": s.marketcheck_api_key is not None, "smtp": s.email_configured, "inbound_email": s.inbound_email_configured, "stripe": s.stripe_configured, "clamav": s.clamav_host is not None, "redis": s.redis_url is not None, "sentry": s.sentry_dsn is not None, "demo": s.demo_data}
    ai = db.execute(select(ProviderCall.operation, ProviderCall.model, func.count(), func.sum(ProviderCall.input_tokens), func.sum(ProviderCall.output_tokens)).where(ProviderCall.provider == "anthropic", ProviderCall.created_at > month).group_by(ProviderCall.operation, ProviderCall.model)).all()
    return {
        "users": {"total": db.scalar(select(func.count(User.id))), "active_30d": db.scalar(select(func.count(User.id)).where(User.last_login_at > month))},
        "subscriptions": {code: n for code, n in db.execute(select(Subscription.plan_code, func.count()).group_by(Subscription.plan_code))},
        "integrations": [{"name": k, "configured": v, **seen.get(k, {"calls_24h": 0, "errors_24h": 0, "last_success": None, "avg_ms": 0})} for k, v in configured.items()],
        "ai_usage_30d": [{"agent": r[0], "model": r[1], "calls": r[2], "input_tokens": int(r[3] or 0), "output_tokens": int(r[4] or 0)} for r in ai],
        "jobs": {st: n for st, n in db.execute(select(Job.status, func.count()).group_by(Job.status))},
        "errors_24h": db.scalar(select(func.count(ErrorEvent.id)).where(ErrorEvent.created_at > day)),
    }


@router.get("/users")
def users(_: AdminUser, db: Db, q: str = "", offset: int = 0) -> list[dict[str, Any]]:
    stmt = select(User, Subscription).outerjoin(Subscription, Subscription.user_id == User.id).order_by(User.created_at.desc()).offset(max(offset, 0)).limit(50)
    if q:
        stmt = stmt.where(User.email.icontains(q, autoescape=True))
    return [{"id": u.id, "email": u.email, "role": u.role, "is_active": u.is_active, "verified": u.email_verified_at is not None, "created_at": u.created_at, "last_login_at": u.last_login_at, "plan": s.plan_code if s else "free", "subscription_source": s.source if s else "free"} for u, s in db.execute(stmt)]


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: AdminUserUpdate, admin: AdminUser, db: Db) -> Ok:
    u = db.get(User, user_id)
    if u is None:
        raise NotFound("User not found")
    if u.id == admin.id and (body.is_active is False or body.role == "user"):
        raise Invalid("You cannot remove your own access")
    if body.is_active is not None:
        u.is_active = body.is_active
        if not body.is_active:
            auth.revoke_sessions(db, u.id)
    if body.role and body.role != u.role:
        u.role = body.role
        auth.revoke_sessions(db, u.id, keep=None) if u.id != admin.id else None
    if body.plan:
        if db.get(Plan, body.plan) is None:
            raise Invalid("Unknown plan")
        sub = billing.subscription_for(db, u)
        if sub.source == "stripe" and sub.status in usage.LIVE_STATUSES:
            raise Invalid("This plan is paid through Stripe. Change it there.")
        sub.plan_code, sub.source, sub.status = body.plan, "free" if body.plan == "free" else "admin", "active"
    security_event(db, "admin_user_updated", "warning", user_id=u.id, admin=str(admin.id), changes=body.model_dump(exclude_none=True))
    db.commit()
    return Ok()


@router.get("/plans")
def plans(_: AdminUser, db: Db) -> dict[str, Any]:
    cols = ("code", "name", "description", "monthly_price", "stripe_price_id", "limits", "features", "is_public")
    return {"plans": [{c: getattr(p, c) for c in cols} for p in db.scalars(select(Plan).order_by(Plan.sort_order))], "metrics": usage.METRICS | usage.CAPS, "features": usage.FEATURES}


@router.patch("/plans/{code}")
def update_plan(code: str, body: PlanUpdate, admin: AdminUser, db: Db) -> Ok:
    p = db.get(Plan, code)
    if p is None:
        raise NotFound("Plan not found")
    data = body.model_dump(exclude_unset=True)
    if unknown := set(data.get("limits") or {}) - (usage.METRICS | usage.CAPS).keys() | set(data.get("features") or {}) - usage.FEATURES.keys():
        raise Invalid(f"Unknown setting: {sorted(unknown)[0]}")
    for k, v in data.items():
        setattr(p, k, {**getattr(p, k), **(v or {})} if k in ("limits", "features") else v)
    security_event(db, "admin_plan_updated", "info", user_id=admin.id, plan=code)
    db.commit()
    return Ok()


@router.get("/flags")
def flags(_: AdminUser, db: Db) -> list[dict[str, Any]]:
    return [{"key": k, "description": d, "enabled": usage.flag(db, k)} for k, d in usage.DEFAULT_FLAGS.items()]


@router.put("/flags/{key}")
def set_flag(key: str, body: FlagUpdate, admin: AdminUser, db: Db) -> Ok:
    if key not in usage.DEFAULT_FLAGS:
        raise NotFound("Unknown flag")
    db.merge(FeatureFlag(key=key, enabled=body.enabled, description=usage.DEFAULT_FLAGS[key]))
    security_event(db, "admin_flag_updated", "warning", user_id=admin.id, flag=key, enabled=body.enabled)
    db.commit()
    return Ok()


@router.get("/settings")
def settings(_: AdminUser, db: Db) -> list[dict[str, Any]]:
    return [{"key": k, "description": d, "value": row.value if (row := db.get(SystemSetting, k)) else {}} for k, d in SETTINGS.items()]


@router.put("/settings/{key}")
def set_setting(key: str, body: SettingUpdate, admin: AdminUser, db: Db) -> Ok:
    if key not in SETTINGS:
        raise NotFound("Unknown setting")
    text = body.value.get("text", "")
    if set(body.value) - {"text"} or not isinstance(text, str) or len(text) > 300:
        raise Invalid("The announcement must be text of up to 300 characters")
    db.merge(SystemSetting(key=key, value={"text": text}))
    security_event(db, "admin_setting_updated", "info", user_id=admin.id, setting=key)
    db.commit()
    return Ok()


@router.get("/security-events")
def security_events(_: AdminUser, db: Db) -> list[dict[str, Any]]:
    return [{"id": e.id, "at": e.created_at, "kind": e.kind, "severity": e.severity, "user_id": e.user_id, "detail": e.detail} for e in db.scalars(select(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(200))]


@router.get("/errors")
def errors(_: AdminUser, db: Db) -> list[dict[str, Any]]:
    return [{"id": e.id, "at": e.created_at, "location": e.location, "type": e.error_type, "message": e.message, "request_id": e.request_id} for e in db.scalars(select(ErrorEvent).order_by(ErrorEvent.created_at.desc()).limit(100))]
