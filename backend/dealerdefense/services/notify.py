from __future__ import annotations

import uuid

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..core.db import utcnow
from ..models import Notification


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str = "", link: str | None = None, *, needs_action: bool = False) -> None:
    db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link, needs_action=needs_action))


def resolve(db: Session, user_id: uuid.UUID, link: str, *kinds: str, about: str = "") -> None:
    """Clears to-do items the user has just dealt with, so the dashboard lists only open ones."""
    db.flush()
    stmt = update(Notification).where(Notification.user_id == user_id, Notification.link == link, Notification.needs_action, Notification.read_at.is_(None))
    if kinds:
        stmt = stmt.where(Notification.kind.in_(kinds))
    if about:
        stmt = stmt.where(Notification.title.contains(about, autoescape=True))
    db.execute(stmt.values(read_at=utcnow()).execution_options(synchronize_session=False))
