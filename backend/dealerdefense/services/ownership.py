"""The only way handlers load user data. Another user's record is reported as missing, not forbidden."""

from __future__ import annotations

import uuid
from typing import Any, TypeVar

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.errors import NotFound
from ..models import Dealership, Listing, User

T = TypeVar("T")


def owned[T](db: Session, model: type[T], item_id: uuid.UUID, user: User, *, lock: bool = False) -> T:
    m: Any = model
    stmt = select(m).where(m.id == item_id, m.user_id == user.id)
    if lock:
        stmt = stmt.with_for_update(of=m)
    item = db.scalar(stmt)
    if item is None:
        raise NotFound(f"{model.__name__} not found")
    return item


def visible_listing(db: Session, listing_id: uuid.UUID, user: User) -> Listing:
    item = db.scalar(select(Listing).where(Listing.id == listing_id, or_(Listing.owner_id.is_(None), Listing.owner_id == user.id)))
    if item is None:
        raise NotFound("Vehicle not found")
    return item


def visible_dealership(db: Session, dealership_id: uuid.UUID, user: User) -> Dealership:
    item = db.scalar(select(Dealership).where(Dealership.id == dealership_id, or_(Dealership.owner_id.is_(None), Dealership.owner_id == user.id)))
    if item is None:
        raise NotFound("Dealership not found")
    return item
