"""Transactional job queue on PostgreSQL (SELECT ... FOR UPDATE SKIP LOCKED)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..core.db import session_factory, utcnow
from ..models import ErrorEvent, Job
from .money import jsonable

log = logging.getLogger(__name__)
Handler = Callable[[Session, dict[str, Any]], None]
handlers: dict[str, Handler] = {}
STALE_AFTER = timedelta(minutes=15)


class PermanentJobError(Exception):
    """Retrying cannot help."""


def handler(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        handlers[kind] = fn
        return fn

    return register


def enqueue(db: Session, kind: str, payload: dict[str, Any], *, run_at: datetime | None = None, dedupe_key: str | None = None) -> None:
    db.execute(
        insert(Job)
        .values(kind=kind, payload=jsonable(payload), run_at=run_at or utcnow(), dedupe_key=dedupe_key)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
    )


def _claim(db: Session) -> Job | None:
    now = utcnow()
    job = db.scalar(
        select(Job)
        .where(or_((Job.status == "queued") & (Job.run_at <= now), (Job.status == "running") & (Job.locked_at < now - STALE_AFTER)))
        .order_by(Job.run_at).limit(1).with_for_update(skip_locked=True)
    )
    if job:
        job.status, job.locked_at, job.attempts = "running", now, job.attempts + 1
        db.commit()
    return job


def run_one() -> bool:
    """Runs the next due job. Returns False when there is nothing to do."""
    with session_factory()() as db:
        job = _claim(db)
        if job is None:
            return False
        job_id, kind, payload = job.id, job.kind, job.payload
    error: Exception | None = None
    with session_factory()() as db:
        try:
            fn = handlers.get(kind)
            if fn is None:
                raise PermanentJobError(f"No handler for {kind}")
            fn(db, payload)
            db.commit()
        except Exception as exc:  # noqa: BLE001 - every failure is recorded and retried or parked
            db.rollback()
            error = exc
            log.exception("job failed", extra={"data": {"kind": kind, "job": str(job_id)}})
    with session_factory()() as db:
        job = db.get(Job, job_id)
        if job is None:
            return True
        if error is None:
            job.status, job.error = "done", None
        else:
            job.error = f"{type(error).__name__}: {error}"[:300]
            if isinstance(error, PermanentJobError) or job.attempts >= job.max_attempts:
                job.status = "failed"
                db.add(ErrorEvent(location=f"job:{kind}", error_type=type(error).__name__, message=str(error)[:500]))
            else:
                job.status, job.run_at = "queued", utcnow() + timedelta(seconds=30 * 2**job.attempts)
        db.commit()
    return True


def run_pending(limit: int = 100) -> int:
    n = 0
    while n < limit and run_one():
        n += 1
    return n
