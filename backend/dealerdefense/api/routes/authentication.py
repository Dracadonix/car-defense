from __future__ import annotations

from fastapi import APIRouter, Request, Response

from ...core.config import get_settings
from ...core.security import keyed_hash
from ...schemas.api import EmailIn, LoginIn, MeOut, Ok, RegisterIn, ResetIn, TokenIn, UserOut
from ...services import auth, usage
from ...services.auth import normalize_email
from ..deps import CurrentAuth, Db, cookie_name, ip_hash, limit, rate

router = APIRouter(prefix="/auth", tags=["authentication"])


def _me(db, user, session) -> MeOut:
    plan = usage.current_plan(db, user.id)
    return MeOut(user=UserOut.model_validate(user), csrf_token=session.csrf_token, plan=plan.code, features=plan.features)


@router.post("/register", status_code=202, dependencies=[rate("register", 10, 3600)])
def register(body: RegisterIn, db: Db) -> Ok:
    auth.register(db, body.email, body.password, body.full_name)
    return Ok(message="Check your email to continue." if get_settings().require_email_verification else "You can sign in now.")


@router.post("/verify", dependencies=[rate("verify", 20, 3600)])
def verify(body: TokenIn, db: Db) -> Ok:
    auth.verify_email(db, body.token)
    return Ok(message="Your email is confirmed. You can sign in.")


@router.post("/resend-verification", status_code=202, dependencies=[rate("resend", 5, 3600)])
def resend(body: EmailIn, db: Db) -> Ok:
    auth.resend_verification(db, body.email)
    return Ok(message="If the account needs confirming, a new link is on its way.")


@router.post("/login", dependencies=[rate("login", 20, 900)])
def login(body: LoginIn, request: Request, response: Response, db: Db) -> MeOut:
    # A second limit per account slows guessing that is spread over many addresses.
    limit(f"login-account:{keyed_hash(normalize_email(body.email), 'login')}", 10, 900)
    token, session, user = auth.login(db, body.email, body.password, client=request.headers.get("user-agent", ""), ip_hash=ip_hash(request))
    s = get_settings()
    response.set_cookie(cookie_name(), token, max_age=s.session_ttl_hours * 3600, httponly=True, secure=s.is_production, samesite="lax", path="/")
    return _me(db, user, session)


@router.get("/me")
def me(a: CurrentAuth, db: Db) -> MeOut:
    return _me(db, a.user, a.session)


@router.post("/logout")
def logout(a: CurrentAuth, response: Response, db: Db) -> Ok:
    auth.revoke_sessions(db, a.user.id, only=a.session.id)
    db.commit()
    response.delete_cookie(cookie_name(), path="/", secure=get_settings().is_production, httponly=True, samesite="lax")
    return Ok()


@router.post("/forgot", status_code=202, dependencies=[rate("forgot", 5, 3600)])
def forgot(body: EmailIn, db: Db) -> Ok:
    auth.request_reset(db, body.email)
    return Ok(message="If that address has an account, a reset link is on its way.")


@router.post("/reset", dependencies=[rate("reset", 10, 3600)])
def reset(body: ResetIn, db: Db) -> Ok:
    auth.reset_password(db, body.token, body.password)
    return Ok(message="Your password is changed. Sign in with the new one.")
