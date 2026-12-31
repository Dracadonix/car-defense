"""Worker process: runs queued jobs and periodic maintenance. Several can run at once."""

from __future__ import annotations

import logging
import signal
import threading
import time
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from .. import registry  # noqa: F401
from ..core.config import get_settings
from ..core.db import session_factory, utcnow
from ..core.logging import configure_logging
from ..models import EmailToken, ErrorEvent, Job, ProviderCall, SavedSearch, SecurityEvent, UserSession
from ..services import documents, jobs, negotiation, vehicles

log = logging.getLogger(__name__)
MONITOR_EVERY = timedelta(hours=6)


def monitor_searches(db: Session) -> None:
    due = db.scalars(select(SavedSearch).where(SavedSearch.monitor, or_(SavedSearch.last_run_at.is_(None), SavedSearch.last_run_at < utcnow() - MONITOR_EVERY)).limit(25))
    for s in list(due):
        vehicles.run_monitor(db, s)
        db.commit()
    vehicles.check_saved_prices(db)


def retention(db: Session) -> None:
    documents.purge_expired(db)
    now = utcnow()
    db.execute(delete(UserSession).where(UserSession.expires_at < now - timedelta(days=30)))
    db.execute(delete(EmailToken).where(EmailToken.expires_at < now - timedelta(days=7)))
    db.execute(delete(Job).where(Job.status.in_(("done", "cancelled")), Job.created_at < now - timedelta(days=30)))
    db.execute(delete(ProviderCall).where(ProviderCall.created_at < now - timedelta(days=400)))
    db.execute(delete(ErrorEvent).where(ErrorEvent.created_at < now - timedelta(days=90)))
    db.execute(delete(SecurityEvent).where(SecurityEvent.created_at < now - timedelta(days=365)))


def expire(db: Session) -> None:
    negotiation.expire_due(db)


PERIODIC: list[tuple[str, int, Callable[[Session], None]]] = [("expire", 60, expire), ("monitor", 300, monitor_searches), ("retention", 3600, retention)]


def run_periodic(name: str, fn: Callable[[Session], None]) -> None:
    """A session-level advisory lock keeps two workers from doing the same maintenance at once."""
    with session_factory()() as lock_db:
        if not lock_db.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:n, 1))"), {"n": name}):
            return
        try:
            with session_factory()() as db:
                fn(db)
                db.commit()
        except Exception:  # noqa: BLE001 - one failing task must not stop the worker
            log.exception("periodic task failed", extra={"data": {"task": name}})
        finally:
            lock_db.execute(text("SELECT pg_advisory_unlock(hashtextextended(:n, 1))"), {"n": name})


def main() -> None:
    configure_logging(get_settings().log_level)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    last: dict[str, float] = {}
    log.info("worker started")
    while not stop.is_set():
        try:
            for name, every, fn in PERIODIC:
                if time.monotonic() - last.get(name, -1e9) >= every:
                    last[name] = time.monotonic()
                    run_periodic(name, fn)
            if not jobs.run_one():
                stop.wait(1)
        except Exception:  # noqa: BLE001 - for example a database restart
            log.exception("worker loop error")
            stop.wait(5)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
