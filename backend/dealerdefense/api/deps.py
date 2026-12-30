from __future__ import annotations

import ipaddress
import secrets
from dataclasses import dataclass
from typing import Annotated

import redis
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..core.cache import get_store
from ..core.config import get_settings
from ..core.db import get_db
from ..core.errors import Forbidden, RateLimited
from ..core.security import keyed_hash
from ..models import User, UserSession
from ..services import auth
from ..services.audit import security_event

Db = Annotated[Session, Depends(get_db)]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def cookie_name() -> str:
    # The __Host- prefix makes browsers refuse the cookie unless it is Secure, host-only and path=/.
    return "__Host-dd_session" if get_settings().is_production else "dd_session"


def client_ip(request: Request) -> str:
    """Trusts only as many X-Forwarded-For hops as the deployment declares."""
    hops = get_settings().trusted_proxy_hops
    peer = request.client.host if request.client else "unknown"
    if hops:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= hops:
            try:
                return str(ipaddress.ip_address(chain[-hops]))
            except ValueError:
                return peer
    return peer


def ip_hash(request: Request) -> str:
    return keyed_hash(client_ip(request), "ip")


def limit(key: str, maximum: int, window: int) -> None:
    if not get_settings().rate_limit_enabled:
        return
    try:
        count = get_store().incr(f"rl:{key}", window)
    except redis.RedisError as exc:
        raise RateLimited("The service is busy. Try again in a moment.") from exc
    if count > maximum:
        raise RateLimited("Too many requests. Wait a moment and try again.")


def rate(name: str, maximum: int, window: int):
    """Per-address limit for routes that work without signing in."""

    def dep(request: Request) -> None:
        limit(f"{name}:{ip_hash(request)}", maximum, window)

    return Depends(dep)


@dataclass
class Auth:
    user: User
    session: UserSession


def current_auth(request: Request, db: Db) -> Auth:
    user, session = auth.authenticate(db, request.cookies.get(cookie_name()))
    if request.method not in SAFE_METHODS and not secrets.compare_digest(request.headers.get("x-csrf-token", "").encode(), session.csrf_token.encode()):
        raise Forbidden("The security token is missing or out of date. Reload the page.", details={"reason": "csrf"})
    limit(f"user:{user.id}", 300, 60)
    return Auth(user, session)


CurrentAuth = Annotated[Auth, Depends(current_auth)]


def current_user(a: CurrentAuth) -> User:
    return a.user


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(request: Request, db: Db, user: CurrentUser) -> User:
    if user.role != "admin":
        security_event(db, "admin_access_denied", "warning", user_id=user.id, ip_hash=ip_hash(request), path=request.url.path)
        db.commit()
        raise Forbidden("Administrators only")
    return user


AdminUser = Annotated[User, Depends(admin_user)]


def heavy(name: str, maximum: int, window: int = 60):
    """Tighter per-user limit for expensive routes."""

    def dep(user: CurrentUser) -> None:
        limit(f"{name}:{user.id}", maximum, window)

    return Depends(dep)
