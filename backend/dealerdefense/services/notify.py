from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import Notification


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str = "", link: str | None = None, *, needs_action: bool = False) -> None:
    db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link, needs_action=needs_action))
