"""Provider adapters, the Claude client and Stripe, all against mocked HTTP."""

from __future__ import annotations

import json
import time
from datetime import timedelta
from decimal import Decimal as D

import anthropic
import httpx
import httpx2
import pytest
import respx
import stripe
from pydantic import BaseModel, SecretStr
from sqlalchemy import select, update

from dealerdefense.agents.llm import ClaudeLLM, LLMError, Tool
from dealerdefense.core.cache import get_store
from dealerdefense.core.db import utcnow
from dealerdefense.core.errors import ProviderError
from dealerdefense.core.http import get_json
from dealerdefense.models import Notification, Plan, ProviderCall, SavedSearch, Subscription
from dealerdefense.services import billing
from dealerdefense.workers import main as worker

MC = "https://api.marketcheck.com/v2/search/car/active"
VIN = "1HGCM82633A004352"


@pytest.fixture(autouse=True)
def _proxy(monkeypatch):
    # Skips DNS in tests; respx answers every request.
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid")


def mc_listing(i=1, price=24000, **over):
    return {
        "id": f"mc-{i}", "vin": VIN if i == 1 else None, "price": price, "miles": 30000 + i, "inventory_type": "used", "carfax_clean_title": True, "carfax_1_owner": False, "dom_active": 20,
        "vdp_url": "javascript:alert(1)" if i == 2 else "https://dealer.example/car", "build": {"year": 2022, "make": "Honda", "model": "Accord", "trim": "EX", "drivetrain": "FWD"},
        "dealer": {"id": 77, "name": "Real Motors", "city": "Chicago", "state": "IL", "zip": "60601", "latitude": "41.88", "longitude": "-87.62", "website": "realmotors.example"}, **over,
    }


@respx.mock
def test_marketcheck_search(user, settings, db):
    settings(marketcheck_api_key=SecretStr("mc-secret"), demo_data=False)
    route = respx.get(url__startswith=MC).mock(return_value=httpx.Response(200, json={"num_found": 40, "listings": [mc_listing(1), mc_listing(2), {"bad": 1}, "junk"]}))
    r = user.post("/vehicles/search", {"make": "Honda", "model": "Accord", "year_min": 2020, "price_max": 30000, "zip_code": "60601", "drivetrain": "AWD", "sort": "distance"})
    q = dict(route.calls.last.request.url.params)
    assert q["make"] == "Honda" and q["year_range"].startswith("2020-") and q["price_range"] == "1-30000" and q["drivetrain"] == "4WD" and q["zip"] == "60601"
    assert len(r["listings"]) == 2 and r["errors"] == []
    a = next(x for x in r["listings"] if x["vin"])
    assert a["is_demo"] is False and a["provenance"]["price"]["level"] == "dealer_advertised" and a["provenance"]["vin"]["level"] == "provider_reported"
    assert a["distance"] < 5 and a["dealership"]["website"] == "https://realmotors.example"
    assert next(x for x in r["listings"] if not x["vin"])["listing_url"] is None
    user.post("/vehicles/search", {"make": "Honda", "model": "Accord", "year_min": 2020, "price_max": 30000, "zip_code": "60601", "drivetrain": "AWD", "sort": "distance"})
    assert "mc-secret" not in json.dumps(r)


@pytest.mark.parametrize("resp", [httpx.Response(500), httpx.Response(429), httpx.Response(401), httpx.Response(200, text="<html>"), httpx.Response(200, json=[]), httpx.ConnectError("x")])
@respx.mock
def test_provider_failures_are_reported_not_invented(user, settings, db, resp):
    settings(marketcheck_api_key=SecretStr("mc-secret"), demo_data=False)
    respx.get(url__startswith=MC).mock(**({"side_effect": resp} if isinstance(resp, Exception) else {"return_value": resp}))
    r = user.call("POST", "/vehicles/search", json={"make": "Honda"})
    assert "mc-secret" not in r.text
    if r.status_code == 200:
        assert r.json()["listings"] == [] and r.json()["errors"]
    else:
        assert r.status_code == 502
    assert db.scalar(select(ProviderCall.ok).where(ProviderCall.provider == "marketcheck")) is False


def test_no_provider_configured(user, settings):
    settings(demo_data=False)
    r = user.call("POST", "/vehicles/search", 503, json={"make": "Honda"})
    assert "MarketCheck" in r.json()["error"]["message"]


@respx.mock
def test_vin_decode_and_recalls(user):
    respx.get(url__startswith="https://vpic.nhtsa.dot.gov/").mock(return_value=httpx.Response(200, json={"Results": [{"ModelYear": "2003", "Make": "HONDA", "Model": "Accord", "ErrorCode": "0"}]}))
    r = user.get(f"/vehicles/decode/{VIN.lower()}")
    assert r["fields"]["make"] == {"value": "HONDA", "level": "verified", "source": "NHTSA vPIC"} and r["check_digit_ok"] is True
    user.call("GET", "/vehicles/decode/NOTAVIN", 422)
    respx.get(url__startswith="https://api.nhtsa.gov/").mock(return_value=httpx.Response(200, json={"results": [{"NHTSACampaignNumber": "20V001", "Component": "AIR BAGS", "Summary": "s"}]}))
    item = user.post("/vehicles", {"year": 2003, "make": "Honda", "model": "Accord", "condition": "used"}, 201)
    assert user.get(f"/vehicles/{item['id']}/recalls")[0]["campaign"] == "20V001"
    get_store().clear()
    respx.get(url__startswith="https://vpic.nhtsa.dot.gov/").mock(return_value=httpx.Response(503))
    user.call("GET", f"/vehicles/decode/{VIN}", 502)


@pytest.mark.parametrize("url", ["http://api.nhtsa.gov/x", "https://169.254.169.254/latest", "https://localhost/x", "https://api.nhtsa.gov@evil.com/", "https://evil.com/", "https://api.nhtsa.gov:8443/", "file:///etc/passwd"])
def test_ssrf_is_blocked(url):
    with pytest.raises(ProviderError, match="blocked"):
        get_json(url, provider="x")


def test_private_resolution_is_blocked(monkeypatch):
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 443))])
    with pytest.raises(ProviderError, match="private"):
        get_json("https://api.nhtsa.gov/x", provider="x")


@respx.mock
def test_monitoring_alerts(pro, settings, db):
    settings(marketcheck_api_key=SecretStr("k"), demo_data=False)
    route = respx.get(url__startswith=MC).mock(return_value=httpx.Response(200, json={"num_found": 1, "listings": [mc_listing(1)]}))
    s = pro.post("/saved-searches", {"name": "Accords", "criteria": {"make": "Honda"}, "monitor": True}, 201)
    worker.run_periodic("monitor", worker.monitor_searches)
    pro.post("/saved-vehicles", {"listing_id": pro.post("/vehicles/search", {"make": "Honda"})["listings"][0]["id"]}, 201)
    route.mock(return_value=httpx.Response(200, json={"num_found": 2, "listings": [mc_listing(1, 22000), mc_listing(3)]}))
    get_store().clear()
    db.execute(update(SavedSearch).values(last_run_at=utcnow() - timedelta(days=1)))
    db.commit()
    worker.run_periodic("monitor", worker.monitor_searches)
    kinds = [n.title for n in db.scalars(select(Notification))]
    assert any("Accords" in k for k in kinds) and any("rice" in k for k in kinds), kinds
    assert pro.get("/saved-searches")[0]["id"] == s["id"]


# --- Claude ---



class Answer(BaseModel):
    price: int


class Empty(BaseModel):
    pass


def reply(content, stop="end_turn"):
    return httpx2.Response(200, json={"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": content, "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}})


class Wire:
    """Answers in order and repeats the last answer. The SDK never touches the network."""

    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def __call__(self, request):
        self.requests.append(request)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a

    def client(self, sink=None):
        return ClaudeLLM(sink, anthropic.Anthropic(api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(self))))

    def bodies(self):
        return [json.loads(r.content) for r in self.requests]


def test_claude_structured_request():
    wire, seen = Wire(reply([{"type": "text", "text": '{"price": 5}'}])), []
    assert wire.client(seen.append).structured("analyst", "sys", [{"type": "text", "text": "x"}], Answer).price == 5
    body = wire.bodies()[0]
    assert body["model"] == "claude-opus-5-6" and body["output_config"]["effort"] == "medium" and body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default" and "temperature" not in body and "tool_choice" not in body
    assert "server-side-fallback-2026-07-01" in wire.requests[0].headers["anthropic-beta"]
    assert seen[0].ok and seen[0].input_tokens == 10


def api_error(status, kind):
    return httpx2.Response(status, json={"type": "error", "error": {"type": kind, "message": "x"}})


@pytest.mark.parametrize("resp", [
    api_error(429, "rate_limit_error"), api_error(401, "authentication_error"), api_error(529, "overloaded_error"), httpx2.ConnectError("x"),
    reply([], "refusal"), reply([{"type": "text", "text": '{"pri'}], "max_tokens"), reply([], "schema_enforcement_failed"), reply([{"type": "text", "text": '{"price": "many"}'}]),
])
def test_claude_failures_become_one_error(resp):
    with pytest.raises(LLMError):
        Wire(resp).client().structured("analyst", "sys", [{"type": "text", "text": "x"}], Answer)


def test_claude_tool_loop_validates_and_is_append_only():
    ran = []
    tool = Tool("echo", "d", Answer, lambda a: ran.append(a.price) or "ok")
    use = [{"type": "tool_use", "id": "t1", "name": "echo", "input": {"price": 3}}, {"type": "tool_use", "id": "t2", "name": "echo", "input": {"price": "bad"}}, {"type": "tool_use", "id": "t3", "name": "send_money", "input": {}}]
    wire = Wire(reply(use, "tool_use"), reply([{"type": "text", "text": "done"}]))
    assert wire.client().run_tools("negotiator", "sys", "go", [tool]) == "done"
    assert ran == [3]
    first, second = (b["messages"] for b in wire.bodies())
    assert second[0] == first[0]
    assert [r["is_error"] for r in second[2]["content"]] == [False, True, True]


def test_claude_loop_is_bounded(settings):
    settings(ai_max_agent_turns=2)
    wire = Wire(reply([{"type": "tool_use", "id": "t", "name": "e", "input": {}}], "tool_use"))
    with pytest.raises(LLMError, match="step limit"):
        wire.client().run_tools("negotiator", "s", "p", [Tool("e", "d", Empty, lambda _: "ok")])
    assert len(wire.requests) == 2


# --- Stripe ---

SECRET = "whsec_test"


@pytest.fixture
def paid(settings, db):
    settings(stripe_secret_key=SecretStr("sk_test_x"), stripe_webhook_secret=SecretStr(SECRET))
    db.execute(update(Plan).where(Plan.code == "pro").values(stripe_price_id="price_pro"))
    db.commit()


def customer(db, user):
    db.execute(update(Subscription).where(Subscription.user_id == user.id).values(stripe_customer_id="cus_1"))
    db.commit()


def event(kind="updated", *, eid="evt_1", created=None, status="active", sub="sub_1", price="price_pro"):
    obj = {"id": sub, "object": "subscription", "customer": "cus_1", "status": status, "cancel_at_period_end": False, "items": {"object": "list", "data": [{"id": "si", "price": {"id": price}, "current_period_end": int(time.time()) + 86400}]}}
    return json.dumps({"id": eid, "object": "event", "type": f"customer.subscription.{kind}", "created": created or int(time.time()), "data": {"object": obj}}).encode()


def hook(anon, payload, secret=SECRET):
    ts = int(time.time())
    sig = stripe.WebhookSignature._compute_signature(f"{ts}.{payload.decode()}", secret)
    return anon.post("/api/webhooks/stripe", content=payload, headers={"Stripe-Signature": f"t={ts},v1={sig}"})


def test_stripe_subscription_lifecycle(user, anon, db, paid):
    customer(db, user)
    assert hook(anon, event(), "whsec_wrong").status_code == 400
    assert user.get("/billing")["plan"] == "free"
    now = int(time.time())
    assert hook(anon, event(created=now)).json()["message"] == "ok"
    assert user.get("/billing")["plan"] == "pro" and user.get("/auth/me")["features"]["bounded_autonomy"]
    assert hook(anon, event(created=now)).json()["message"] == "duplicate"
    hook(anon, event(eid="evt_old", created=now - 500, status="incomplete"))
    assert user.get("/billing")["status"] == "active"  # A late, older event changes nothing.
    hook(anon, event(eid="evt_2", created=now + 5, status="unpaid"))
    assert user.get("/auth/me")["plan"] == "free"
    hook(anon, event("deleted", eid="evt_3", created=now + 9))
    b = user.get("/billing")
    assert (b["plan"], b["status"]) == ("free", "canceled")


def test_unknown_price_is_retried(user, anon, db, paid):
    customer(db, user)
    assert hook(anon, event(price="price_other")).status_code == 400
    db.execute(update(Plan).where(Plan.code == "plus").values(stripe_price_id="price_other"))
    db.commit()
    assert hook(anon, event(price="price_other")).json()["message"] == "ok"


def test_checkout(user, paid, monkeypatch, db):
    calls = []

    class Fake:
        class v1:
            class customers:
                create = staticmethod(lambda p: calls.append(p) or stripe.Customer.construct_from({"id": "cus_9"}, "k"))

            class checkout:
                class sessions:
                    create = staticmethod(lambda p: calls.append(p) or stripe.checkout.Session.construct_from({"url": "https://checkout.stripe.com/x"}, "k"))

    monkeypatch.setattr(billing, "client", lambda: Fake)
    assert user.post("/billing/checkout", {"plan": "pro"})["url"].startswith("https://checkout.stripe.com")
    assert calls[1]["line_items"][0]["price"] == "price_pro" and calls[1]["customer"] == "cus_9"
    user.call("POST", "/billing/checkout", 503, json={"plan": "plus"})
    user.call("POST", "/billing/checkout", 422, json={"plan": "free"})


def test_billing_not_configured(user, anon):
    user.call("POST", "/billing/checkout", 503, json={"plan": "pro"})
    assert anon.post("/api/webhooks/stripe", content=b"{}").status_code == 503
    assert all(p["monthly_price"] is None or D(p["monthly_price"]) >= 0 for p in anon.get("/api/plans").json())
