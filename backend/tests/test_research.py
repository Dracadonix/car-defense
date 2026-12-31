"""Vehicles, pricing, dealerships, financing and trade-ins through the API, plus the whole buying journey."""

from __future__ import annotations

from decimal import Decimal as D

from helpers import demo_listing, manual_setup, negotiation_body, run_jobs
from test_documents import pdf


def test_demo_results_are_labelled(user):
    r = user.post("/vehicles/search", {"make": "honda", "model": "civic", "transmission": "manual", "zip_code": "60601"})
    assert r["total"] == 24 and all(x["is_demo"] and x["dealership"]["is_demo"] for x in r["listings"])
    assert any(s.get("is_demo") for s in r["sources"])
    assert user.post("/vehicles/search", {"make": "Honda", "vin": "1HGCM82633A004352"})["listings"] == []


def test_market_and_compare(user):
    listing = demo_listing(user)
    m = user.get(f"/vehicles/{listing['id']}/market")
    assert m["estimate"] and m["confidence"]["level"] in ("low", "medium", "high") and m["comparables"] and m["reasons"]
    assert m == user.get(f"/vehicles/{listing['id']}/market") or m["estimate"] == user.get(f"/vehicles/{listing['id']}/market")["estimate"]
    second = demo_listing(user, model="Civic", condition="certified")
    c = user.post("/vehicles/compare", {"listing_ids": [listing["id"], second["id"]]})
    assert len(c) == 2 and c[0]["market"]["verdict"]
    d = user.get(f"/vehicles/{listing['id']}")
    assert d["accident_history"]["status"] == "unavailable"


def test_unknown_market_says_so(user):
    _, listing = manual_setup(user)
    m = user.get(f"/vehicles/{listing['id']}/market")
    assert m["estimate"] is None and m["verdict"] not in ("overpriced", "underpriced")


def test_price_analysis(user):
    listing = demo_listing(user)
    body = {"listing_id": listing["id"], "otd": {"vehicle_price": listing["price"], "state": "IL", "charges": [{"label": "VIN etching", "amount": 299}, {"label": "Doc fee", "amount": 350}]}}
    r = user.post("/pricing/analyses", body, 201)
    assert D(r["result"]["calculation"]["otd_price"]) > D(listing["price"]) + 649
    assert "optional_charge" in {f["code"] for f in r["result"]["findings"]}
    assert user.get(f"/pricing/analyses/{r['id']}")["result"]["calculation"] == r["result"]["calculation"]
    user.call("POST", "/pricing/otd", 422, json={"vehicle_price": -5})


def test_dealership_comparison_and_quotes(user):
    demo_listing(user)
    rows = user.get("/dealerships?make=Honda&model=Civic&zip_code=60601&radius=20")
    assert rows == sorted(rows, key=lambda r: r["dealership"]["distance"]) and all(r["dealership"]["distance"] <= 20 for r in rows)
    assert rows[0]["inventory_count"] and rows[0]["reviews"]["status"] == "unavailable"
    dealer, listing = manual_setup(user)
    q = user.post("/quotes", {"dealership_id": dealer["id"], "listing_id": listing["id"], "vehicle_price": 31000, "otd_price": 34000, "line_items": [{"label": "Nitrogen", "amount": 199}]}, 201)
    assert {"optional_charge", "price_mismatch"} <= {f["code"] for f in q["findings"]}
    mine = next(r for r in user.get("/dealerships?zip_code=60601") if r["dealership"]["id"] == dealer["id"])
    assert D(mine["best_quote_otd"]) == 34000 and mine["editable"]
    demo = rows[0]["dealership"]["id"]
    user.call("POST", "/quotes", 422, json={"dealership_id": demo, "otd_price": 20000})
    user.call("PUT", f"/dealerships/{demo}", 403, json={"name": "Hacked"})
    user.call("DELETE", f"/quotes/{q['quote']['id']}", 200)


def test_finance_and_trade_in(user):
    r = user.post("/finance/compare", {"scenarios": [
        {"kind": "loan", "label": "Bank", "source": "bank", "purchase_total": 30000, "down_payment": 3000, "apr": 5.9, "term_months": 60},
        {"kind": "loan", "label": "Dealer", "source": "dealer", "purchase_total": 30000, "down_payment": 3000, "apr": 8.9, "term_months": 84},
        {"kind": "cash", "label": "Cash", "purchase_total": 30000},
    ]})
    assert r["ranking"] == ["Cash", "Bank", "Dealer"] and "lowest payment" in " ".join(r["notes"])
    t = user.post("/trade-ins", {"vehicle": {"year": 2019, "make": "Honda", "model": "Fit", "mileage": 60000, "condition": "good"}, "loan_balance": 9000, "offers": [{"source": "Dealer A", "kind": "dealer", "amount": 7000}]}, 201)
    assert D(t["result"]["negative_equity"]) == 2000


def test_whole_buying_journey(pro):
    """The eleven steps from the specification, through the public API."""
    pro.call("PATCH", "/account", 200, json={"state": "IL", "zip_code": "60601"})
    pro.post("/saved-searches", {"name": "Civic", "criteria": {"make": "Honda", "model": "Civic", "condition": "used"}, "monitor": True}, 201)
    listing = demo_listing(pro)
    analysis = pro.post("/pricing/analyses", {"listing_id": listing["id"], "otd": {"vehicle_price": listing["price"], "state": "IL"}}, 201)
    assert analysis["result"]["market"]["estimate"]
    dealers = pro.get("/dealerships?make=Honda&model=Civic&zip_code=60601")
    limits = pro.post("/negotiations/suggest-limits", {"listing_id": listing["id"]})
    n = pro.post("/negotiations", negotiation_body(listing, [{"dealership_id": d["dealership"]["id"], "channel": "simulated"} for d in dealers[:2]], target_otd=limits["target_otd"], max_otd=str(D(limits["max_otd"]) + 1500)), 201)
    pro.post(f"/negotiations/{n['id']}/start")
    actions = set()
    for _ in range(8):
        run_jobs()
        waiting = [m for t in pro.get(f"/negotiations/{n['id']}")["threads"] for m in t["messages"] if m["status"] == "pending_approval"]
        if not waiting:
            break
        for m in waiting:
            actions.add(m["action_type"])
            pro.post(f"/messages/{m['id']}/approve", {})
    d = pro.get(f"/negotiations/{n['id']}")
    assert "counter_offer" in actions and all(m["is_simulated"] for t in d["threads"] for m in t["messages"])
    best = min(d["threads"], key=lambda t: D(t["current_otd"]))
    otd = D(best["current_otd"])
    lines = [f"Vehicle price: ${D(best['quotes'][-1]['vehicle_price']):,.2f}", "Paint protection: $899.00", f"Total out-the-door price: ${otd + 899:,.2f}"]
    doc = pro.post("/documents", expect=201, files={"file": ("agreement.pdf", pdf(lines))}, data={"doc_type": "purchase_agreement", "thread_id": best["id"]})
    run_jobs()
    c = pro.get(f"/documents/{doc['id']}")["comparison"]
    assert D(c["total_impact"]) == 899 and c["reference_is_simulated"] is True
    pro.post(f"/negotiations/{n['id']}/complete", {"purchased_thread_id": best["id"]})
    r = pro.post(f"/negotiations/{n['id']}/reports", expect=201)
    text = pro.call("GET", f"/reports/{r['id']}", 200).text
    assert "Paint protection" in text and '"is_simulated":true' in text.replace(" ", "")
    dash = pro.get("/dashboard")
    assert dash["savings"]["verified"] is None and dash["best_offers"] and dash["document_alerts"]


def test_simultaneous_searches_neither_fail_nor_duplicate(pro, db):
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import func, select, update

    from dealerdefense.core.db import session_factory
    from dealerdefense.models import Listing, PriceObservation
    from dealerdefense.schemas.api import SearchCriteria
    from dealerdefense.services import vehicles

    def run(i):
        with session_factory()() as s:
            return len(vehicles.search(s, SearchCriteria(make="Honda", zip_code="60601", radius=500, sort="price" if i % 2 else "mileage"), None)["listings"])

    # The two sort orders return different pages of cars, so load both before counting.
    expected = [run(0), run(1)]
    count = lambda m: db.scalar(select(func.count()).select_from(m))  # noqa: E731
    before = count(Listing), count(PriceObservation)
    # Every row looks changed, so all of the searches write.
    db.execute(update(Listing).values(exterior_color="Old"))
    db.commit()
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(run, range(16)))
    assert found == expected * 8 and min(expected) > 0
    db.rollback()
    assert (count(Listing), count(PriceObservation)) == before
