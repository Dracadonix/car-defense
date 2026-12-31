"""Accounts, sessions, email verification, recovery, export and deletion."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import Base, utcnow
from ..core.errors import Forbidden, Invalid, Unauthorized
from ..core.security import hash_password, keyed_hash, new_token, verify_password
from ..integrations import storage
from ..integrations.email import send_account_email
from ..models import Document, EmailToken, Job, Subscription, User, UserSession
from .audit import security_event
from .billing import cancel_for_deletion
from .money import jsonable
from .usage import flag

VERIFY_TTL, RESET_TTL = timedelta(hours=48), timedelta(hours=1)
COMMON = {"password", "123456789012", "qwertyuiop12", "passwordpassword", "letmeinletmein", "dealerdefense"}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def check_password(password: str, email: str) -> None:
    low = password.lower()
    if len(password) < 12:
        raise Invalid("Use at least 12 characters for your password")
    if low in COMMON or low == email or len(set(low)) < 5:
        raise Invalid("That password is too easy to guess")


def _email_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    db.execute(update(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None)).values(used_at=utcnow()))
    token = new_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=keyed_hash(token, purpose), expires_at=utcnow() + ttl))
    return token


def _use_token(db: Session, token: str, purpose: str) -> User:
    now = utcnow()
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == keyed_hash(token, purpose), EmailToken.purpose == purpose, EmailToken.used_at.is_(None), EmailToken.expires_at > now).with_for_update())
    user = db.get(User, row.user_id) if row else None
    if row is None or user is None or not user.is_active:
        raise Invalid("This link is invalid or has expired")
    row.used_at = now
    return user


def register(db: Session, email: str, password: str, full_name: str | None) -> None:
    """Gives the same answer whether or not the address is taken; the email tells the owner which."""
    if not flag(db, "registration"):
        raise Forbidden("New accounts are paused")
    email = normalize_email(email)
    check_password(password, email)
    user_id = db.scalar(
        insert(User).values(email=email, password_hash=hash_password(password), full_name=full_name, email_verified_at=None if get_settings().require_email_verification else utcnow())
        .on_conflict_do_nothing(index_elements=["email"]).returning(User.id)
    )
    if user_id is None:
        db.commit()
        send_account_email(email, "You already have a DealerDefense account", f"Someone tried to register with this address. If it was you, sign in or reset your password at {get_settings().app_url}/login")
        return
    db.add(Subscription(user_id=user_id, plan_code="free"))
    user = db.get(User, user_id)
    assert user is not None
    token = _email_token(db, user, "verify", VERIFY_TTL) if user.email_verified_at is None else None
    db.commit()
    if token:
        _send_verify(email, token)


def _send_verify(email: str, token: str) -> None:
    # Tokens go after the # so they never reach server logs or referrer headers.
    send_account_email(email, "Confirm your DealerDefense account", f"Confirm your email address:\n{get_settings().app_url}/verify#{token}\n\nThe link works for 48 hours. If you did not create this account, ignore this message.")


def resend_verification(db: Session, email: str) -> None:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user and user.is_active and user.email_verified_at is None:
        token = _email_token(db, user, "verify", VERIFY_TTL)
        db.commit()
        _send_verify(user.email, token)


def verify_email(db: Session, token: str) -> None:
    user = _use_token(db, token, "verify")
    user.email_verified_at = user.email_verified_at or utcnow()
    db.commit()


def login(db: Session, email: str, password: str, *, client: str, ip_hash: str) -> tuple[str, UserSession, User]:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if not verify_password(password, user.password_hash if user else None) or user is None or not user.is_active:
        security_event(db, "login_failed", "info", user_id=user.id if user else None, ip_hash=ip_hash)
        db.commit()
        raise Unauthorized("The email or password is not correct")
    if user.email_verified_at is None:
        raise Forbidden("Confirm your email address first", details={"reason": "email_unverified"})
    user.last_login_at = utcnow()
    token, session = create_session(db, user, client, ip_hash)
    security_event(db, "login", user_id=user.id, ip_hash=ip_hash)
    db.commit()
    return token, session, user


def create_session(db: Session, user: User, client: str, ip_hash: str | None) -> tuple[str, UserSession]:
    token = new_token()
    session = UserSession(user_id=user.id, token_hash=keyed_hash(token, "session"), csrf_token=new_token(24), client=client[:200], ip_hash=ip_hash, expires_at=utcnow() + timedelta(hours=get_settings().session_ttl_hours))
    db.add(session)
    db.flush()
    return token, session


def authenticate(db: Session, token: str | None) -> tuple[User, UserSession]:
    if not token:
        raise Unauthorized("Sign in to continue")
    s = get_settings()
    now = utcnow()
    session = db.scalar(select(UserSession).where(UserSession.token_hash == keyed_hash(token, "session"), UserSession.revoked_at.is_(None), UserSession.expires_at > now, UserSession.last_seen_at > now - timedelta(hours=s.session_idle_hours)))
    user = db.get(User, session.user_id) if session else None
    if session is None or user is None or not user.is_active:
        raise Unauthorized("Your session has ended. Sign in again.")
    if now - session.last_seen_at > timedelta(minutes=5):
        session.last_seen_at = now
        db.commit()
    return user, session


def revoke_sessions(db: Session, user_id: uuid.UUID, *, keep: uuid.UUID | None = None, only: uuid.UUID | None = None) -> None:
    stmt = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if keep:
        stmt = stmt.where(UserSession.id != keep)
    if only:
        stmt = stmt.where(UserSession.id == only)
    db.execute(stmt.values(revoked_at=utcnow()))


def request_reset(db: Session, email: str) -> None:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user and user.is_active:
        token = _email_token(db, user, "reset", RESET_TTL)
        security_event(db, "password_reset_requested", user_id=user.id)
        db.commit()
        send_account_email(user.email, "Reset your DealerDefense password", f"Set a new password:\n{get_settings().app_url}/reset#{token}\n\nThe link works for one hour. If you did not ask for this, ignore this message.")


def reset_password(db: Session, token: str, password: str) -> None:
    user = _use_token(db, token, "reset")
    check_password(password, user.email)
    user.password_hash = hash_password(password)
    user.email_verified_at = user.email_verified_at or utcnow()  # The link proves control of the address.
    revoke_sessions(db, user.id)
    security_event(db, "password_reset", "warning", user_id=user.id)
    db.commit()


def change_password(db: Session, user: User, session: UserSession, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise Invalid("Your current password is not correct")
    check_password(new, user.email)
    user.password_hash = hash_password(new)
    revoke_sessions(db, user.id, keep=session.id)
    security_event(db, "password_changed", "warning", user_id=user.id)
    db.commit()


_EXPORT_SKIP = {"password_hash", "token_hash", "csrf_token", "ip_hash", "storage_key", "text_encrypted", "reply_token", "entry_hash", "prev_hash"}
_EXPORT_TABLES_SKIP = {"user_sessions", "email_tokens"}


def export_data(db: Session, user: User) -> dict[str, Any]:
    """Every row this user owns, found from the schema, so new tables are included automatically."""
    out: dict[str, Any] = {"exported_at": utcnow().isoformat(), "note": "Uploaded files can be downloaded separately from Documents."}
    for table in Base.metadata.sorted_tables:
        if table.name in _EXPORT_TABLES_SKIP:
            continue
        col = table.c.get("user_id") if "user_id" in table.c else table.c.get("owner_id")
        if table.name == "users":
            col = table.c.id
        if col is None:
            continue
        rows = db.execute(select(table).where(col == user.id)).mappings()
        out[table.name] = [jsonable({k: v for k, v in r.items() if k not in _EXPORT_SKIP}) for r in rows]
    return out


def delete_account(db: Session, user: User, password: str) -> None:
    if not verify_password(password, user.password_hash):
        raise Invalid("Your password is not correct")
    cancel_for_deletion(db, user)
    keys = list(db.scalars(select(Document.storage_key).where(Document.user_id == user.id)))
    # The audit trail is append-only; this transaction-local setting lets its trigger accept an account erasure.
    db.execute(text("SELECT set_config('dealerdefense.allow_audit_purge', 'on', true)"))
    db.execute(update(Job).where(Job.payload["user_id"].astext == str(user.id), Job.status == "queued").values(status="cancelled"))
    db.delete(user)
    db.commit()
    for key in keys:
        storage.delete(key)
