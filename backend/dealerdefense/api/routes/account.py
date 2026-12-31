from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, update

from ...core.db import utcnow
from ...core.errors import Invalid
from ...models import Notification, PurchaseProfile, SystemSetting, UserSession
from ...schemas.api import (
    DeleteAccountIn,
    NotificationOut,
    Ok,
    PasswordChangeIn,
    ProfileUpdate,
    PurchaseProfileIn,
    PurchaseProfileOut,
    SessionOut,
    UserOut,
)
from ...services import auth, usage
from ...services.ownership import owned
from ..deps import CurrentAuth, CurrentUser, Db, cookie_name, heavy

router = APIRouter(tags=["account"])


@router.patch("/account")
def update_profile(body: ProfileUpdate, user: CurrentUser, db: Db) -> UserOut:
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(user, key, value if value is not None or key != "preferences" else {})
    db.merge(user)
    db.commit()
    return UserOut.model_validate(user)


@router.post("/account/password", dependencies=[heavy("password", 5, 900)])
def change_password(body: PasswordChangeIn, a: CurrentAuth, db: Db) -> Ok:
    auth.change_password(db, a.user, a.session, body.current_password, body.new_password)
    return Ok(message="Your password is changed. Other devices are signed out.")


@router.get("/account/sessions")
def sessions(a: CurrentAuth, db: Db) -> list[SessionOut]:
    rows = db.scalars(select(UserSession).where(UserSession.user_id == a.user.id, UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow()).order_by(UserSession.last_seen_at.desc()))
    return [SessionOut.model_validate(r).model_copy(update={"current": r.id == a.session.id}) for r in rows]


@router.delete("/account/sessions/{session_id}")
def revoke_session(session_id: uuid.UUID, a: CurrentAuth, db: Db) -> Ok:
    auth.revoke_sessions(db, a.user.id, only=session_id)
    db.commit()
    return Ok()


@router.get("/account/export", dependencies=[heavy("export", 5, 3600)])
def export(user: CurrentUser, db: Db) -> JSONResponse:
    return JSONResponse(auth.export_data(db, user), headers={"Content-Disposition": 'attachment; filename="dealerdefense-export.json"'})


@router.post("/account/delete", dependencies=[heavy("delete", 5, 900)])
def delete_account(body: DeleteAccountIn, a: CurrentAuth, response: Response, db: Db) -> Ok:
    if a.user.role == "admin":
        raise Invalid("Administrator accounts must be changed to a normal account first")
    auth.delete_account(db, a.user, body.password)
    response.delete_cookie(cookie_name(), path="/")
    return Ok(message="Your account and data are deleted.")


@router.get("/account/usage")
def account_usage(user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    return usage.usage_summary(db, user.id)


@router.get("/profiles")
def list_profiles(user: CurrentUser, db: Db) -> list[PurchaseProfileOut]:
    return [PurchaseProfileOut.model_validate(p) for p in db.scalars(select(PurchaseProfile).where(PurchaseProfile.user_id == user.id).order_by(PurchaseProfile.created_at))]


@router.post("/profiles", status_code=201)
def create_profile(body: PurchaseProfileIn, user: CurrentUser, db: Db) -> PurchaseProfileOut:
    if (db.scalar(select(func.count(PurchaseProfile.id)).where(PurchaseProfile.user_id == user.id)) or 0) >= 20:
        raise Invalid("You can keep up to 20 profiles")
    p = PurchaseProfile(user_id=user.id, name=body.name, criteria=body.criteria.model_dump(mode="json"))
    db.add(p)
    db.commit()
    return PurchaseProfileOut.model_validate(p)


@router.put("/profiles/{profile_id}")
def update_profile_item(profile_id: uuid.UUID, body: PurchaseProfileIn, user: CurrentUser, db: Db) -> PurchaseProfileOut:
    p = owned(db, PurchaseProfile, profile_id, user)
    p.name, p.criteria = body.name, body.criteria.model_dump(mode="json")
    db.commit()
    return PurchaseProfileOut.model_validate(p)


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    db.delete(owned(db, PurchaseProfile, profile_id, user))
    db.commit()
    return Ok()


@router.get("/notifications")
def notifications(user: CurrentUser, db: Db) -> list[NotificationOut]:
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50))
    return [NotificationOut.model_validate(n) for n in rows]


@router.get("/announcement")
def announcement(_: CurrentUser, db: Db) -> dict[str, str]:
    row = db.get(SystemSetting, "announcement")
    return {"text": row.value.get("text", "") if row else ""}


@router.post("/notifications/read")
def read_notifications(user: CurrentUser, db: Db) -> Ok:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=utcnow()))
    db.commit()
    return Ok()
