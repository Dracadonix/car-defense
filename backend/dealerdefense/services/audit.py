"""Hash-chained audit trail and security events."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..core.db import utcnow
from ..models import AuditEntry, SecurityEvent
from .money import jsonable

GENESIS = "0" * 64


def _digest(e: AuditEntry) -> str:
    body = json.dumps(
        [e.prev_hash, e.created_at.isoformat(), str(e.user_id), str(e.negotiation_id), str(e.thread_id), e.actor, e.action, e.decision, e.summary, e.data],
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(body.encode()).hexdigest()


def record(
    db: Session, user_id: uuid.UUID, actor: str, action: str, summary: str, *, negotiation_id: uuid.UUID | None = None,
    thread_id: uuid.UUID | None = None, decision: str | None = None, data: dict[str, Any] | None = None,
) -> AuditEntry:
    """Adds an entry in the caller's transaction. An advisory lock serialises each user's chain."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"audit:{user_id}"})
    prev = db.scalar(select(AuditEntry.entry_hash).where(AuditEntry.user_id == user_id).order_by(AuditEntry.id.desc()).limit(1))
    entry = AuditEntry(
        created_at=utcnow(), user_id=user_id, negotiation_id=negotiation_id, thread_id=thread_id, actor=actor, action=action,
        decision=decision, summary=summary, data=jsonable(data or {}), prev_hash=prev or GENESIS,
    )
    entry.entry_hash = _digest(entry)
    db.add(entry)
    db.flush()
    return entry


def verify_chain(db: Session, user_id: uuid.UUID) -> dict[str, Any]:
    prev, count = GENESIS, 0
    for e in db.scalars(select(AuditEntry).where(AuditEntry.user_id == user_id).order_by(AuditEntry.id)):
        if e.prev_hash != prev or _digest(e) != e.entry_hash:
            return {"intact": False, "entries": count, "broken_at": e.id}
        prev, count = e.entry_hash, count + 1
    return {"intact": True, "entries": count, "broken_at": None}


def security_event(db: Session, kind: str, severity: str = "info", *, user_id: uuid.UUID | None = None, ip_hash: str | None = None, **detail: Any) -> None:
    db.add(SecurityEvent(kind=kind, severity=severity, user_id=user_id, ip_hash=ip_hash, detail=jsonable(detail)))
