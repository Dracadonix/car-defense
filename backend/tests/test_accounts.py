"""Accounts, isolation between users, admin rights and request protections."""

from __future__ import annotations

import json
import re
import uuid
from datetime import timedelta

import pytest
from conftest import PASSWORD, Api
from helpers import demo_listing, manual_setup, negotiation_body, run_jobs
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select, update

from dealerdefense import cli
from dealerdefense.api.app import app
from dealerdefense.core.cache import get_store
from dealerdefense.core.config import Settings
from dealerdefense.core.db import Base, utcnow
from dealerdefense.core.logging import redact
from dealerdefense.integrations import email
from dealerdefense.models import ErrorEvent, SecurityEvent, User, UserSession
from dealerdefense.workers import main as worker


def link(kind):
    return re.search(rf"/{kind}#(\S+)", email.dev_outbox[-1].get_content()).group(1)


def test_registration_requires_verification_and_hides_existing(anon):
    body = {"email": "New@Example.com", "password": PASSWORD}
    first = anon.post("/api/auth/register", json=body)
    login = {"email": "new@example.com", "password": PASSWORD}
    assert anon.post("/api/auth/login", json=login).status_code == 403
    token = link("verify")
    again = anon.post("/api/auth/register", json=body)
    assert (first.status_code, first.json()) == (again.status_code, again.json())
    assert "already have" in email.dev_outbox[-1]["Subject"]
    assert anon.post("/api/auth/verify", json={"token": token}).status_code == 200
    assert anon.post("/api/auth/verify", json={"token": token}).status_code == 422
    r = anon.post("/api/auth/login", json=login)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


@pytest.mark.parametrize("pw", ["short", "aaaaaaaaaaaaaaa", "passwordpassword", "weak@example.com"])
def test_weak_passwords(anon, pw):
    assert anon.post("/api/auth/register", json={"email": "weak@example.com", "password": pw}).status_code == 422


def test_password_reset_signs_out_everywhere(user, anon):
    known = anon.post("/api/auth/forgot", json={"email": user.email}).json()
    token = link("reset")
    n = len(email.dev_outbox)
    assert anon.post("/api/auth/forgot", json={"email": "nobody@example.com"}).json() == known
    assert len(email.dev_outbox) == n
    assert anon.post("/api/auth/reset", json={"token": token, "password": "another good phrase 1"}).status_code == 200
    user.call("GET", "/auth/me", 401)
    assert anon.post("/api/auth/login", json={"email": user.email, "password": PASSWORD}).status_code == 401
    assert anon.post("/api/auth/reset", json={"token": token, "password": "another good phrase 2"}).status_code == 422


def test_sessions(user, db):
    second = Api(user.email).login()
    rows = user.get("/account/sessions")
    assert len(rows) == 2 and sum(r["current"] for r in rows) == 1
    user.call("DELETE", f"/account/sessions/{next(r['id'] for r in rows if not r['current'])}", 200)
    second.call("GET", "/auth/me", 401)
    user.post("/account/password", {"current_password": PASSWORD, "new_password": "a brand new phrase 7"})
    user.get("/auth/me")
    db.execute(update(UserSession).values(last_seen_at=utcnow() - timedelta(hours=80)))
    db.commit()
    user.call("GET", "/auth/me", 401)


def test_logout(user):
    user.post("/auth/logout")
    user.call("GET", "/auth/me", 401)


def test_profile_and_preferences(user):
    out = user.call("PATCH", "/account", 200, json={"state": "IL", "zip_code": "60601", "preferences": {"theme": "light"}, "document_retention_days": 30}).json()
    assert out["state"] == "IL"
    assert user.get("/auth/me")["user"]["preferences"]["theme"] == "light"
    p = user.post("/profiles", {"name": "Commuter", "criteria": {"makes": ["Honda"], "budget_max": 30000, "transmission": "manual"}}, 201)
    user.call("PUT", f"/profiles/{p['id']}", 200, json={"name": "Weekend", "criteria": {"makes": ["Mazda"]}})
    assert user.get("/profiles")[0]["name"] == "Weekend"
    user.call("PATCH", "/account", 422, json={"role": "admin"})
    user.call("PATCH", "/account", 422, json={"email": "x@y.com"})


def test_csrf_origin_and_limits(user, settings):
    csrf, user.csrf = user.csrf, "wrong"
    assert user.call("POST", "/profiles", 403, json={"name": "x", "criteria": {}}).json()["error"]["details"]["reason"] == "csrf"
    user.csrf = csrf
    assert user.call("POST", "/profiles", 403, json={"name": "x", "criteria": {}}, headers={"Origin": "https://evil.example"}).json()["error"]["code"] == "bad_origin"
    user.call("POST", "/profiles", 201, json={"name": "x", "criteria": {}}, headers={"Origin": "http://localhost:3000"})
    user.call("POST", "/profiles", 413, content=b"x" * (20 * 1024 * 1024))
    r = user.call("GET", "/auth/me", 200)
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store" and "default-src 'none'" in r.headers["content-security-policy"]


def test_login_rate_limit(anon, settings, user):
    settings(rate_limit_enabled=True)
    get_store().clear()
    codes = [anon.post("/api/auth/login", json={"email": user.email, "password": "wrong password"}).status_code for _ in range(30)]
    assert codes[0] == 401 and codes[-1] == 429


def test_every_route_needs_sign_in(anon):
    public = {"/api/health/live", "/api/health/ready", "/api/metrics", "/api/config", "/api/plans", "/api/webhooks/stripe", "/api/webhooks/inbound-email"}
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in public or path.startswith("/api/auth/"):
            continue
        url = re.sub(r"\{vin\}", "1HGCM82633A004352", path)
        url = re.sub(r"\{\w+\}", str(uuid.uuid4()), url)
        for method in ops:
            r = anon.request(method.upper(), url, json={})
            assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
            checked += 1
    assert checked > 60


def test_users_cannot_reach_each_others_data(pro, other):
    dealer, listing = manual_setup(pro)
    n = pro.post("/negotiations", negotiation_body(listing, [{"dealership_id": dealer["id"], "channel": "manual"}]), 201)
    pro.post(f"/negotiations/{n['id']}/start")
    run_jobs()
    d = pro.get(f"/negotiations/{n['id']}")
    t, m = d["threads"][0]["id"], d["threads"][0]["messages"][0]["id"]
    report = pro.post(f"/negotiations/{n['id']}/reports", expect=201)["id"]
    doc = pro.post("/documents", expect=201, files={"file": ("q.txt", b"Vehicle price: $20,000")}, data={"doc_type": "dealer_quote"})["id"]
    quote = pro.post("/quotes", {"dealership_id": dealer["id"], "otd_price": 30000}, 201)["quote"]["id"]
    search = pro.post("/saved-searches", {"name": "s", "criteria": {}}, 201)["id"]
    scenario = pro.post("/finance/scenarios", {"name": "s", "scenario": {"kind": "cash", "purchase_total": 100}}, 201)["id"]
    trade = pro.post("/trade-ins", {"vehicle": {"mileage": 1000, "condition": "good"}}, 201)["id"]
    analysis = pro.post("/pricing/analyses", {"otd": {"vehicle_price": 20000}}, 201)["id"]
    profile = pro.post("/profiles", {"name": "p", "criteria": {}}, 201)["id"]
    otd = {"action_type": "request_quote", "subject": "s", "body": "b"}
    attempts = [
        ("GET", f"/negotiations/{n['id']}", None), ("POST", f"/negotiations/{n['id']}/pause", None), ("PATCH", f"/negotiations/{n['id']}", {}), ("POST", f"/negotiations/{n['id']}/briefing", None),
        ("GET", f"/negotiations/{n['id']}/audit", None), ("GET", f"/negotiations/{n['id']}/analytics", None), ("POST", f"/negotiations/{n['id']}/reports", None),
        ("POST", f"/negotiations/{n['id']}/threads/{t}/advance", None), ("POST", f"/negotiations/{n['id']}/threads/{t}/messages", otd), ("POST", f"/negotiations/{n['id']}/threads/{t}/replies", {"body": "x"}),
        ("POST", f"/negotiations/{n['id']}/complete", {}), ("POST", f"/messages/{m}/approve", {}), ("POST", f"/messages/{m}/reject", None), ("POST", f"/messages/{m}/sent", None),
        ("GET", f"/reports/{report}", None), ("GET", f"/reports/{report}/download.pdf", None), ("GET", f"/documents/{doc}", None), ("GET", f"/documents/{doc}/file", None), ("GET", f"/documents/{doc}/text", None),
        ("POST", f"/documents/{doc}/reanalyze", None), ("DELETE", f"/documents/{doc}", None), ("GET", f"/vehicles/{listing['id']}", None), ("GET", f"/vehicles/{listing['id']}/market", None),
        ("POST", "/saved-vehicles", {"listing_id": listing["id"]}), ("PUT", f"/dealerships/{dealer['id']}", {"name": "x"}), ("DELETE", f"/quotes/{quote}", None), ("DELETE", f"/saved-searches/{search}", None),
        ("DELETE", f"/finance/scenarios/{scenario}", None), ("DELETE", f"/trade-ins/{trade}", None), ("GET", f"/pricing/analyses/{analysis}", None), ("DELETE", f"/profiles/{profile}", None),
        ("POST", "/quotes", {"dealership_id": dealer["id"], "otd_price": 1}), ("POST", "/negotiations", negotiation_body(listing, [{"dealership_id": dealer["id"]}])),
        ("POST", "/vehicles", {"year": 2020, "make": "a", "model": "b", "condition": "used", "dealership_id": dealer["id"]}),
    ]
    for method, path, body in attempts:
        r = other.call(method, path, json=body)
        assert r.status_code == 404, f"{method} {path} -> {r.status_code} {r.text}"
    other.call("POST", "/documents", 404, files={"file": ("q.txt", b"x")}, data={"doc_type": "other", "negotiation_id": n["id"]})
    for path in ("/negotiations", "/documents", "/reports", "/quotes", "/saved-vehicles", "/saved-searches", "/trade-ins", "/pricing/analyses", "/finance/scenarios", "/notifications", "/profiles"):
        assert other.get(path) == [], path
    assert all(d["dealership"]["id"] != dealer["id"] for d in other.get("/dealerships"))


def test_admin_rights(user, other, db):
    for path in ("/admin/overview", "/admin/users", "/admin/plans", "/admin/flags", "/admin/settings", "/admin/security-events", "/admin/errors"):
        user.call("GET", path, 403)
    user.call("PATCH", f"/admin/users/{user.id}", 403, json={"role": "admin"})
    assert db.scalar(select(func.count()).select_from(SecurityEvent).where(SecurityEvent.kind == "admin_access_denied")) >= 7
    db.execute(update(User).where(User.email == user.email).values(role="admin"))
    db.commit()
    for path in ("/admin/overview", "/admin/users?q=other", "/admin/plans", "/admin/flags", "/admin/settings", "/admin/security-events", "/admin/errors"):
        user.call("GET", path, 200)
    user.call("PATCH", f"/admin/users/{user.id}", 422, json={"role": "user"})
    user.call("PATCH", "/admin/plans/free", 200, json={"limits": {"vehicle_searches": 1}, "monthly_price": 0})
    user.call("PATCH", f"/admin/users/{other.id}", 200, json={"plan": "free"})
    demo_listing(other)
    assert other.call("POST", "/vehicles/search", 402, json={"make": "Honda"}).json()["error"]["details"]["limit"] == 1
    user.call("PUT", "/admin/settings/announcement", 200, json={"value": {"text": "Maintenance tonight"}})
    assert other.get("/announcement")["text"] == "Maintenance tonight"
    user.call("PUT", "/admin/flags/inventory_search", 200, json={"enabled": False})
    user.call("POST", "/vehicles/search", 403, json={"make": "Honda"})
    user.call("PATCH", f"/admin/users/{other.id}", 200, json={"is_active": False})
    other.call("GET", "/auth/me", 401)


def test_make_admin_command(user, db, monkeypatch):
    monkeypatch.setattr("sys.argv", ["cli", "make-admin", user.email])
    cli.main()
    assert db.scalar(select(User.role)) == "admin"


def test_export_and_delete(pro, db):
    dealer, listing = manual_setup(pro)
    pro.post("/negotiations", negotiation_body(listing, [{"dealership_id": dealer["id"], "channel": "manual"}]), 201)
    pro.post("/documents", expect=201, files={"file": ("q.txt", b"Vehicle price: $20,000")}, data={"doc_type": "dealer_quote"})
    run_jobs()
    out = pro.call("GET", "/account/export", 200).text
    assert pro.email in out and "argon2" not in out and pro.csrf not in out
    assert "Subaru" in out and '"negotiations"' in out
    pro.call("POST", "/account/delete", 422, json={"password": "wrong", "confirm": "DELETE"})
    pro.post("/account/delete", {"password": PASSWORD, "confirm": "DELETE"})
    pro.call("GET", "/auth/me", 401)
    for table in Base.metadata.sorted_tables:
        col = table.c.get("user_id") if "user_id" in table.c else table.c.get("owner_id")
        if col is not None and table.name != "security_events":
            assert db.scalar(select(func.count()).select_from(table).where(col == uuid.UUID(pro.id))) == 0, table.name
    assert db.scalar(select(func.count(User.id))) == 0


def test_errors_do_not_leak(user, monkeypatch, db):
    from dealerdefense.services import usage as u

    def boom(*_a):
        raise RuntimeError("secret internal detail 123-45-6789")

    monkeypatch.setattr(u, "usage_summary", boom)
    r = user.call("GET", "/account/usage", 500)
    assert "secret" not in r.text and r.json()["error"]["request_id"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "123-45-6789" not in db.scalar(select(ErrorEvent.message))


def test_log_redaction():
    out = redact(json.dumps({"password": "x1", "msg": "ssn 123-45-6789 mail a@b.com card 4111 1111 1111 1111", "nested": {"api_key": "k9"}}))
    for secret in ("x1", "123-45-6789", "a@b.com", "4111", "k9"):
        assert secret not in out


def test_production_config_guards():
    with pytest.raises(ValidationError) as e:
        Settings(environment="production", demo_data=True, _env_file=None)
    text = str(e.value)
    for part in ("SECRET_KEY", "ENCRYPTION_KEYS", "https://", "DEMO_DATA", "SMTP", "REDIS"):
        assert part in text
    assert "x" * 40 not in str(Settings(secret_key=SecretStr("x" * 40), _env_file=None))


def test_metrics_need_a_token(anon, settings):
    assert anon.get("/api/metrics").status_code == 404
    settings(metrics_token=SecretStr("m" * 20))
    assert anon.get("/api/metrics", headers={"Authorization": "Bearer nope"}).status_code == 404
    assert "dd_http_requests_total" in anon.get("/api/metrics", headers={"Authorization": "Bearer " + "m" * 20}).text


def test_periodic_tasks_run(pro, db):
    demo_listing(pro)
    pro.post("/saved-searches", {"name": "Civics", "criteria": {"make": "Honda", "model": "Civic"}, "monitor": True}, 201)
    for name, _, fn in worker.PERIODIC:
        with worker.session_factory()() as s:
            fn(s)
            s.commit()
        worker.run_periodic(name, fn)
    s = pro.get("/saved-searches")[0]
    assert s["last_result_count"] == 48 and s["last_error"] is None
