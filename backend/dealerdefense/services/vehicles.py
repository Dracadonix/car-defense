"""Vehicle discovery, persistence, market comparison and inventory monitoring."""

from __future__ import annotations

import math
import time
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import zipcodes
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..core.cache import cache_get, cache_set
from ..core.db import utcnow
from ..core.errors import Invalid, ProviderError
from ..integrations.vehicles import (
    InventoryProvider,
    NhtsaClient,
    NormalizedDealer,
    NormalizedListing,
    SearchCriteria,
    inventory_providers,
    require_inventory_providers,
    vin_check_digit_ok,
)
from ..models import Dealership, Listing, PriceObservation, SavedSearch, SavedVehicle, User
from ..models.enums import Provenance
from .market import Comp, Subject, analyze_market
from .notify import notify
from .usage import record_call

FACT_FIELDS = (
    "vin", "year", "make", "model", "trim", "body_style", "transmission", "drivetrain", "engine", "fuel_type", "exterior_color", "condition", "mileage", "price",
    "msrp", "clean_title", "one_owner", "days_on_market",
)


def locate(zip_code: str | None) -> tuple[float, float] | None:
    if not zip_code:
        return None
    try:
        rows = zipcodes.matching(zip_code)
    except (TypeError, ValueError):
        return None
    return (float(rows[0]["lat"]), float(rows[0]["long"])) if rows else None


def miles_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def distance(dealer: Dealership | None, origin: tuple[float, float] | None) -> float | None:
    if dealer is None or origin is None:
        return None
    here = (dealer.latitude, dealer.longitude) if dealer.latitude is not None and dealer.longitude is not None else locate((dealer.zip_code or "")[:5])
    return round(miles_between(origin, here), 1) if here else None  # type: ignore[arg-type]


_DEALER_FIELDS = ("name", "street", "city", "state", "zip_code", "latitude", "longitude", "phone", "email", "website")
FRESH = timedelta(hours=1)


def _store_dealers(db: Session, source: str, dealers: dict[str, NormalizedDealer], is_demo: bool) -> dict[str, uuid.UUID]:
    known = {d.external_id: d for d in db.scalars(select(Dealership).where(Dealership.source == source, Dealership.external_id.in_(dealers)))}
    out: dict[str, uuid.UUID] = {}
    for key in sorted(dealers):
        values = {k: getattr(dealers[key], k) for k in _DEALER_FIELDS}
        old = known.get(key)
        if old and all(getattr(old, k) == v for k, v in values.items()):
            out[key] = old.id
            continue
        stmt = insert(Dealership).values(source=source, external_id=key, is_demo=is_demo, **values)
        out[key] = db.scalars(stmt.on_conflict_do_update(index_elements=["source", "external_id"], set_=values).returning(Dealership.id)).one()
    return out


def store_listings(db: Session, source: str, rows: list[NormalizedListing], is_demo: bool) -> list[uuid.UUID]:
    """Saves provider results and returns their ids in the same order.

    Unchanged rows are not written again, so shoppers looking at the same cars do not wait for each other.
    The rest are written in one fixed order, so two searches at once cannot deadlock.
    """
    dealer_ids = _store_dealers(db, source, {r.dealer.external_id: r.dealer for r in rows if r.dealer}, is_demo)
    unique = {r.external_id: r for r in rows}
    known = {x.external_id: x for x in db.scalars(select(Listing).where(Listing.source == source, Listing.external_id.in_(unique)))}
    now, ids = utcnow(), {}
    for key in sorted(unique):
        n, old = unique[key], known.get(key)
        dealer_id = dealer_ids[n.dealer.external_id] if n.dealer else None
        if old and old.last_seen_at > now - FRESH and old.dealership_id == dealer_id and all(getattr(old, k) == v for k, v in n.fields.items()):
            ids[key] = old.id
            continue
        old_price = old.price if old else None
        present = {k: v for k, v in n.fields.items() if v is not None}
        provenance = {k: {"level": (n.levels.get(k, Provenance.unknown)).value, "source": source} for k in present}
        values = {**n.fields, "dealership_id": dealer_id, "provenance": provenance, "last_seen_at": now}
        stmt = insert(Listing).values(source=source, external_id=key, is_demo=is_demo, **values)
        ids[key] = db.scalars(stmt.on_conflict_do_update(index_elements=["source", "external_id"], set_=values).returning(Listing.id)).one()
        price = n.fields.get("price")
        if old_price is None:
            for when, p in n.history:
                db.add(PriceObservation(listing_id=ids[key], price=p, source=source, observed_at=when))
        if price is not None and price != old_price:
            db.add(PriceObservation(listing_id=ids[key], price=price, mileage=n.fields.get("mileage"), source=source))
    return [ids[r.external_id] for r in rows]


def _call(provider: InventoryProvider, criteria: SearchCriteria, user_id: uuid.UUID | None) -> tuple[list[NormalizedListing], int]:
    start = time.monotonic()
    ok, error = True, None
    try:
        return provider.search(criteria)
    except ProviderError as exc:
        ok, error = False, exc.message[:200]
        raise
    finally:
        record_call(provider.name, "search", ok, user_id=user_id, error=error, duration_ms=int((time.monotonic() - start) * 1000))


def search(db: Session, criteria: SearchCriteria, user_id: uuid.UUID | None) -> dict[str, Any]:
    """Queries every configured provider. One provider failing is reported, not hidden."""
    ids: list[uuid.UUID] = []
    total, sources, errors = 0, [], []
    for provider in require_inventory_providers():
        try:
            rows, count = _call(provider, criteria, user_id)
        except ProviderError as exc:
            errors.append({"provider": provider.name, "message": exc.message})
            continue
        ids += store_listings(db, provider.name, rows, provider.is_demo)
        total += count
        sources.append({"provider": provider.name, "count": count, "is_demo": provider.is_demo})
    if errors and not sources:
        raise ProviderError("Vehicle search failed: " + "; ".join(e["message"] for e in errors))
    db.commit()
    by_id = {x.id: x for x in db.scalars(select(Listing).where(Listing.id.in_(ids)))}
    listings = [by_id[i] for i in dict.fromkeys(ids)]
    origin = locate(criteria.zip_code)
    if origin:
        within = []
        for item in listings:
            d = distance(item.dealership, origin)
            if d is None or d <= criteria.radius:
                within.append(item)
        listings = within
        if criteria.sort == "distance":
            listings.sort(key=lambda x: distance(x.dealership, origin) or 1e9)
    return {"listings": listings, "total": total, "sources": sources, "errors": errors, "origin": origin}


def find_comparables(db: Session, listing: Listing, user: User, zip_code: str | None = None) -> tuple[list[Listing], list[str]]:
    """Refreshes comparables from providers, then reads recent ones from the database."""
    notes: list[str] = []
    if listing.make and listing.model and listing.year:
        key = f"comps:{listing.is_demo}:{listing.make}:{listing.model}:{listing.year}:{listing.condition == 'new'}:{zip_code}".lower()
        if cache_get(key) is None:
            criteria = SearchCriteria(make=listing.make, model=listing.model, year_min=listing.year - 1, year_max=listing.year + 1, condition="new" if listing.condition == "new" else None, zip_code=zip_code, radius=250, limit=50)
            for provider in inventory_providers():
                if provider.is_demo != listing.is_demo:
                    continue  # Demo prices never influence a real valuation.
                try:
                    rows, _ = _call(provider, criteria, user.id)
                    store_listings(db, provider.name, rows, provider.is_demo)
                    cache_set(key, True, 6 * 3600)
                except ProviderError as exc:
                    notes.append(exc.message)
            db.commit()
        if not any(p.is_demo == listing.is_demo for p in inventory_providers()):
            notes.append("No inventory provider is configured, so only listings already stored or entered by you are compared.")
    stmt = select(Listing).where(
        or_(Listing.owner_id.is_(None), Listing.owner_id == user.id), Listing.is_demo == listing.is_demo, Listing.make.ilike(_like(listing.make)), Listing.model.ilike(_like(listing.model)),
        Listing.year.between((listing.year or 0) - 1, (listing.year or 0) + 1), Listing.price.is_not(None), Listing.id != listing.id, Listing.last_seen_at >= utcnow() - timedelta(days=45),
    ).limit(200)
    return list(db.scalars(stmt)), notes


def _like(value: str | None) -> str:
    return (value or "").replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


def market_for(db: Session, listing: Listing, user: User, zip_code: str | None = None) -> dict[str, Any]:
    rows, notes = find_comparables(db, listing, user, zip_code)
    result = analyze_market(
        Subject(listing.price, listing.year, listing.trim, listing.mileage, listing.condition, listing.msrp, listing.vin),
        [Comp(str(r.id), r.price or Decimal(0), r.year, r.trim, r.mileage, r.condition, r.last_seen_at, r.dealership.name if r.dealership else None, r.vin) for r in rows],
    )
    result["notes"] = notes
    result["is_demo"] = listing.is_demo
    return result


def decode_vin(vin: str, user_id: uuid.UUID | None = None) -> dict[str, Any]:
    vin = vin.strip().upper()
    key = f"vin:{vin}"
    if cached := cache_get(key):
        return cached
    start = time.monotonic()
    ok, error = True, None
    try:
        data = NhtsaClient().decode_vin(vin)
    except ProviderError as exc:
        ok, error = False, exc.message
        raise
    finally:
        record_call("nhtsa", "decode_vin", ok, user_id=user_id, error=error, duration_ms=int((time.monotonic() - start) * 1000))
    check = vin_check_digit_ok(vin)
    # NHTSA decodes what the manufacturer filed for this VIN pattern, so a clean decode is the strongest identity evidence available here.
    level = Provenance.verified if data["clean_decode"] and check else Provenance.provider_reported
    result = {
        "vin": vin, "check_digit_ok": check, "clean_decode": data["clean_decode"], "messages": data["messages"] + ([] if check else ["The VIN check digit does not match. Check for a typing error."]),
        "fields": {k: {"value": v, "level": level.value if v else Provenance.unknown.value, "source": "NHTSA vPIC"} for k, v in data["fields"].items()},
    }
    cache_set(key, result, 30 * 86400)
    return result


def recalls(make: str, model: str, year: int, user_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    key = f"recalls:{make}:{model}:{year}".lower()
    if (cached := cache_get(key)) is not None:
        return cached
    try:
        rows = NhtsaClient().recalls(make, model, year)
        record_call("nhtsa", "recalls", True, user_id=user_id)
    except ProviderError as exc:
        record_call("nhtsa", "recalls", False, user_id=user_id, error=exc.message)
        raise
    cache_set(key, rows, 86400)
    return rows


def run_monitor(db: Session, saved: SavedSearch) -> int:
    """Checks one monitored search and announces new listings. Returns how many are new."""
    try:
        found = search(db, SearchCriteria.model_validate({**saved.criteria, "limit": 50, "offset": 0}), saved.user_id)
    except (ProviderError, Invalid) as exc:
        saved.last_error, saved.last_run_at = exc.message[:300], utcnow()
        return 0
    ids = [str(x.id) for x in found["listings"]]
    fresh = [i for i in ids if i not in set(saved.known_listing_ids)]
    first_run = saved.last_run_at is None
    saved.last_run_at, saved.last_result_count, saved.last_error = utcnow(), len(ids), None
    saved.known_listing_ids = (saved.known_listing_ids + fresh)[-1000:]
    if fresh and not first_run:
        notify(db, saved.user_id, "new_listings", f"{len(fresh)} new for {saved.name}", "New cars match your saved search.", "/discover?search=" + str(saved.id))
    return 0 if first_run else len(fresh)


def check_saved_prices(db: Session) -> int:
    n = 0
    for sv in db.scalars(select(SavedVehicle).join(Listing).where(Listing.price.is_not(None), SavedVehicle.last_price.is_not(None), Listing.price != SavedVehicle.last_price)):
        old, new = sv.last_price, sv.listing.price
        assert old is not None and new is not None
        name = " ".join(str(x) for x in (sv.listing.year, sv.listing.make, sv.listing.model) if x)
        notify(db, sv.user_id, "price_change", f"{name}: price {'down' if new < old else 'up'} ${abs(new - old):,.0f}", f"Was ${old:,.0f}, now ${new:,.0f}.", f"/vehicles/{sv.listing_id}")
        sv.last_price = new
        n += 1
    return n
