from datetime import timedelta

from dealerdefense.core.db import utcnow
from dealerdefense.services import jobs


def demo_listing(api, **criteria):
    r = api.post("/vehicles/search", {"make": "Honda", "model": "Civic", "condition": "used", "zip_code": "60601", "radius": 100, **criteria})
    assert r["listings"]
    return r["listings"][0]


def manual_setup(api, *, price=30000, email="sales@realdealer.com", channel="manual"):
    dealer = api.post("/dealerships", {"name": "Real Dealer", "state": "IL", "zip_code": "60601", "email": email})
    listing = api.post("/vehicles", {"year": 2024, "make": "Subaru", "model": "Outback", "trim": "Limited", "condition": "used", "mileage": 21000, "price": price, "dealership_id": dealer["id"]})
    return dealer, listing


def negotiation_body(listing, dealers, **over):
    return {
        "listing_id": listing["id"], "mode": "approval_required", "buyer_name": "Test Buyer", "target_otd": 28000, "max_otd": 32000, "max_communications": 20,
        "expires_at": (utcnow() + timedelta(days=7)).isoformat(), "dealers": dealers, **over,
    }


def run_jobs():
    return jobs.run_pending()
