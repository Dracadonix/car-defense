from __future__ import annotations

import secrets
from typing import Any

import redis
from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from ...core.cache import get_store
from ...core.config import get_settings
from ...core.db import utcnow
from ...core.errors import NotFound
from ...integrations.vehicles import inventory_providers
from ...models import Job
from ...services.state_rules import rules
from ..deps import CurrentUser, Db

router = APIRouter(tags=["meta"])
JOBS = Gauge("dd_jobs", "Background jobs by state", ["status"])
JOB_LAG = Gauge("dd_job_lag_seconds", "How long the most overdue job has waited. Growth means the worker is down or too slow.")


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(db: Db, response: Response) -> dict[str, Any]:
    checks = {"database": True, "cache": True}
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        checks["database"] = False
    try:
        get_store().ping()
    except redis.RedisError:
        checks["cache"] = False
    ok = all(checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ok" if ok else "degraded", "checks": checks}


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request, db: Db) -> Response:
    token = get_settings().metrics_token
    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    if token is None or not secrets.compare_digest(given.encode(), token.get_secret_value().encode()):
        raise NotFound("Not found")
    JOBS.clear()
    for status, count in db.execute(select(Job.status, func.count()).group_by(Job.status)):
        JOBS.labels(status).set(count)
    due = db.scalar(select(func.min(Job.run_at)).where(Job.status == "queued"))
    JOB_LAG.set(max((utcnow() - due).total_seconds(), 0) if due else 0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/config")
def public_config() -> dict[str, Any]:
    """What this server can do. The UI uses it to describe missing integrations truthfully."""
    s = get_settings()
    providers = inventory_providers()
    return {
        "ai": s.ai_configured, "email": s.email_configured, "inbound_email": s.inbound_email_configured, "inventory": bool(providers), "real_inventory": any(not p.is_demo for p in providers),
        "demo_data": s.demo_data, "nhtsa": s.nhtsa_enabled, "vehicle_history": False, "billing": s.stripe_configured, "malware_scan": s.clamav_host is not None, "max_upload_mb": s.max_upload_mb,
    }


@router.get("/state-rules")
def state_rules(_: CurrentUser) -> dict[str, Any]:
    return rules()
