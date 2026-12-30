from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path
from sqlalchemy import func, or_, select

from ...core.errors import DomainError, Forbidden, Invalid
from ...integrations.vehicles import SearchCriteria, inventory_providers
from ...models import Dealership, DealerThread, Listing, PriceObservation, Quote, SavedSearch, SavedVehicle
from ...schemas.api import (
    CompareIn,
    DealershipIn,
    DealershipOut,
    ListingIn,
    ListingOut,
    Ok,
    QuoteIn,
    QuoteOut,
    SavedSearchIn,
    SavedSearchOut,
    SavedVehicleIn,
    SavedVehicleOut,
    SearchOut,
)
from ...services import audit, detection, negotiation, usage, vehicles
from ...services.money import jsonable
from ...services.ownership import owned, visible_dealership, visible_listing
from ..deps import CurrentUser, Db, heavy

router = APIRouter(tags=["vehicles"])
VinPath = Annotated[str, Path(pattern=r"^[A-HJ-NPR-Za-hj-npr-z0-9]{17}$")]


def listing_out(item: Listing, origin=None, saved: set[uuid.UUID] | None = None) -> ListingOut:
    out = ListingOut.model_validate(item)
    d = vehicles.distance(item.dealership, origin)
    out.distance, out.saved = d, item.id in (saved or set())
    if out.dealership:
        out.dealership.distance = d
    return out


def _saved_ids(db, user) -> set[uuid.UUID]:
    return set(db.scalars(select(SavedVehicle.listing_id).where(SavedVehicle.user_id == user.id)))


@router.post("/vehicles/search", dependencies=[heavy("search", 30)])
def search(body: SearchCriteria, user: CurrentUser, db: Db) -> SearchOut:
    if not usage.flag(db, "inventory_search"):
        raise Forbidden("Vehicle search is paused")
    usage.consume(db, user.id, "vehicle_searches")
    r = vehicles.search(db, body, user.id)
    saved = _saved_ids(db, user)
    return SearchOut(listings=[listing_out(x, r["origin"], saved) for x in r["listings"]], total=r["total"], sources=r["sources"], errors=r["errors"])


@router.get("/vehicles/decode/{vin}", dependencies=[heavy("vin", 30)])
def decode(vin: VinPath, user: CurrentUser) -> dict[str, Any]:
    return vehicles.decode_vin(vin, user.id)


@router.post("/vehicles", status_code=201)
def add_listing(body: ListingIn, user: CurrentUser, db: Db) -> ListingOut:
    if body.dealership_id:
        visible_dealership(db, body.dealership_id, user)
    data = body.model_dump()
    item = Listing(
        **data, owner_id=user.id, source="manual", external_id=str(uuid.uuid4()),
        provenance={k: {"level": "user_entered", "source": "you"} for k, v in data.items() if v is not None and k != "dealership_id"},
    )
    db.add(item)
    db.flush()
    if body.price is not None:
        db.add(PriceObservation(listing_id=item.id, price=body.price, mileage=body.mileage, source="manual"))
    db.add(SavedVehicle(user_id=user.id, listing_id=item.id, last_price=body.price))
    db.commit()
    db.refresh(item)
    return listing_out(item, vehicles.locate(user.zip_code), {item.id})


@router.get("/vehicles/{listing_id}")
def vehicle(listing_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    item = visible_listing(db, listing_id, user)
    history = db.scalars(select(PriceObservation).where(PriceObservation.listing_id == item.id).order_by(PriceObservation.observed_at))
    return {
        "listing": listing_out(item, vehicles.locate(user.zip_code), _saved_ids(db, user)),
        "price_history": [{"at": h.observed_at, "price": h.price, "mileage": h.mileage, "source": h.source} for h in history],
        "accident_history": {"status": "unavailable", "text": "No licensed vehicle-history provider is connected. Get a report from an approved NMVTIS provider before you buy."},
    }


@router.get("/vehicles/{listing_id}/market", dependencies=[heavy("market", 30)])
def market(listing_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    return jsonable(vehicles.market_for(db, visible_listing(db, listing_id, user), user, user.zip_code))


@router.get("/vehicles/{listing_id}/recalls", dependencies=[heavy("recalls", 30)])
def listing_recalls(listing_id: uuid.UUID, user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    item = visible_listing(db, listing_id, user)
    if not (item.make and item.model and item.year):
        raise Invalid("The make, model and year are needed to look up recalls")
    return vehicles.recalls(item.make, item.model, item.year, user.id)


@router.get("/vehicles/{listing_id}/listing-history", dependencies=[heavy("history", 10)])
def listing_history(listing_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    item = visible_listing(db, listing_id, user)
    provider = next((p for p in inventory_providers() if not p.is_demo), None)
    if not item.vin or provider is None:
        return {"available": False, "reason": "A VIN is needed" if provider else "No inventory provider with listing history is configured", "entries": []}
    return {"available": True, "reason": None, "entries": jsonable(provider.history(item.vin))}


@router.post("/vehicles/compare", dependencies=[heavy("compare", 20)])
def compare(body: CompareIn, user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    items = [visible_listing(db, i, user) for i in dict.fromkeys(body.listing_ids)]
    origin = vehicles.locate(user.zip_code)
    out = []
    for item in items:
        m = vehicles.market_for(db, item, user, user.zip_code)
        out.append({"listing": listing_out(item, origin), "market": jsonable({k: v for k, v in m.items() if k not in ("comparables", "steps")})})
    return out


@router.get("/saved-vehicles")
def saved_vehicles(user: CurrentUser, db: Db) -> list[SavedVehicleOut]:
    origin = vehicles.locate(user.zip_code)
    rows = db.scalars(select(SavedVehicle).where(SavedVehicle.user_id == user.id).order_by(SavedVehicle.created_at.desc()))
    return [SavedVehicleOut(id=r.id, notes=r.notes, created_at=r.created_at, listing=listing_out(r.listing, origin, {r.listing_id})) for r in rows]


@router.post("/saved-vehicles", status_code=201)
def save_vehicle(body: SavedVehicleIn, user: CurrentUser, db: Db) -> Ok:
    item = visible_listing(db, body.listing_id, user)
    row = db.scalar(select(SavedVehicle).where(SavedVehicle.user_id == user.id, SavedVehicle.listing_id == item.id))
    if row is None:
        db.add(SavedVehicle(user_id=user.id, listing_id=item.id, notes=body.notes, last_price=item.price))
    else:
        row.notes = body.notes
    db.commit()
    return Ok()


@router.delete("/saved-vehicles/{listing_id}")
def unsave_vehicle(listing_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    row = db.scalar(select(SavedVehicle).where(SavedVehicle.user_id == user.id, SavedVehicle.listing_id == listing_id))
    if row:
        db.delete(row)
        db.commit()
    return Ok()


# --- saved searches ---


def _check_monitor(db, user, exclude: uuid.UUID | None = None) -> None:
    n = db.scalar(select(func.count(SavedSearch.id)).where(SavedSearch.user_id == user.id, SavedSearch.monitor, SavedSearch.id != (exclude or uuid.UUID(int=0)))) or 0
    usage.check_cap(db, user, "monitored_searches", n)


@router.get("/saved-searches")
def saved_searches(user: CurrentUser, db: Db) -> list[SavedSearchOut]:
    return [SavedSearchOut.model_validate(s) for s in db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.created_at.desc()))]


@router.post("/saved-searches", status_code=201)
def create_search(body: SavedSearchIn, user: CurrentUser, db: Db) -> SavedSearchOut:
    if (db.scalar(select(func.count(SavedSearch.id)).where(SavedSearch.user_id == user.id)) or 0) >= 50:
        raise Invalid("You can keep up to 50 saved searches")
    if body.monitor:
        _check_monitor(db, user)
    s = SavedSearch(user_id=user.id, name=body.name, criteria=body.criteria.model_dump(mode="json", exclude_none=True), monitor=body.monitor)
    db.add(s)
    db.commit()
    return SavedSearchOut.model_validate(s)


@router.put("/saved-searches/{search_id}")
def update_search(search_id: uuid.UUID, body: SavedSearchIn, user: CurrentUser, db: Db) -> SavedSearchOut:
    s = owned(db, SavedSearch, search_id, user)
    if body.monitor and not s.monitor:
        _check_monitor(db, user, s.id)
    criteria = body.criteria.model_dump(mode="json", exclude_none=True)
    if criteria != s.criteria:
        s.known_listing_ids, s.last_run_at = [], None
    s.name, s.criteria, s.monitor = body.name, criteria, body.monitor
    db.commit()
    return SavedSearchOut.model_validate(s)


@router.delete("/saved-searches/{search_id}")
def delete_search(search_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    db.delete(owned(db, SavedSearch, search_id, user))
    db.commit()
    return Ok()


# --- dealerships and quotes ---


@router.get("/dealerships")
def dealerships(user: CurrentUser, db: Db, make: str | None = None, model: str | None = None, zip_code: str | None = None, radius: int = 100) -> list[dict[str, Any]]:
    """Dealerships known to carry a vehicle, nearest first, with their stock and your quotes."""
    stmt = select(Dealership).where(or_(Dealership.owner_id.is_(None), Dealership.owner_id == user.id))
    if make or model:
        ls = select(Listing.dealership_id).where(or_(Listing.owner_id.is_(None), Listing.owner_id == user.id))
        if make:
            ls = ls.where(Listing.make.ilike(vehicles._like(make)))
        if model:
            ls = ls.where(Listing.model.ilike(vehicles._like(model)))
        stmt = stmt.where(Dealership.id.in_(ls))
    origin = vehicles.locate(zip_code or user.zip_code)
    rows = []
    for d in db.scalars(stmt.order_by(Dealership.name).limit(1000)):
        dist = vehicles.distance(d, origin)
        if dist is None or dist <= radius or d.owner_id == user.id:
            rows.append((dist, d))
    rows.sort(key=lambda x: (x[0] is None, x[0] or 0))
    rows = rows[:100]
    ids = [d.id for _, d in rows]
    stock: dict[uuid.UUID, list[Listing]] = {}
    lq = select(Listing).where(Listing.dealership_id.in_(ids), or_(Listing.owner_id.is_(None), Listing.owner_id == user.id)).order_by(Listing.price)
    if make:
        lq = lq.where(Listing.make.ilike(vehicles._like(make)))
    if model:
        lq = lq.where(Listing.model.ilike(vehicles._like(model)))
    for item in db.scalars(lq.limit(3000)):
        stock.setdefault(item.dealership_id, []).append(item)  # type: ignore[arg-type]
    quotes: dict[uuid.UUID, list[Quote]] = {}
    for q in db.scalars(select(Quote).where(Quote.user_id == user.id, Quote.dealership_id.in_(ids)).order_by(Quote.created_at.desc())):
        quotes.setdefault(q.dealership_id, []).append(q)
    out = []
    for dist, d in rows:
        items, qs = stock.get(d.id, []), quotes.get(d.id, [])
        prices = [i.price for i in items if i.price is not None]
        otds = [q.otd_price for q in qs if q.otd_price is not None]
        dealer = DealershipOut.model_validate(d)
        dealer.distance = dist
        out.append({
            "dealership": dealer, "editable": d.owner_id == user.id, "inventory_count": len(items), "lowest_price": min(prices, default=None), "highest_price": max(prices, default=None),
            "configurations": sorted({" ".join(str(x) for x in (i.year, i.model, i.trim) if x) for i in items})[:12], "inventory": [listing_out(i) for i in items[:10]],
            "quote_count": len(qs), "best_quote_otd": min(otds, default=None), "last_quote_at": qs[0].created_at if qs else None,
            "reviews": {"status": "unavailable", "text": "No licensed review source is connected."},
        })
    return out


@router.post("/dealerships", status_code=201)
def add_dealership(body: DealershipIn, user: CurrentUser, db: Db) -> DealershipOut:
    here = vehicles.locate(body.zip_code)
    d = Dealership(**body.model_dump(), owner_id=user.id, source="manual", external_id=str(uuid.uuid4()), latitude=here[0] if here else None, longitude=here[1] if here else None)
    db.add(d)
    db.commit()
    return DealershipOut.model_validate(d)


@router.put("/dealerships/{dealership_id}")
def update_dealership(dealership_id: uuid.UUID, body: DealershipIn, user: CurrentUser, db: Db) -> DealershipOut:
    d = visible_dealership(db, dealership_id, user)
    if d.owner_id != user.id:
        raise Forbidden("Provider records cannot be edited. Add your own dealership instead.")
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    here = vehicles.locate(body.zip_code)
    d.latitude, d.longitude = here if here else (None, None)
    db.commit()
    return DealershipOut.model_validate(d)


@router.get("/quotes")
def quotes(user: CurrentUser, db: Db) -> list[QuoteOut]:
    return [QuoteOut.model_validate(q) for q in db.scalars(select(Quote).where(Quote.user_id == user.id).order_by(Quote.created_at.desc()).limit(200))]


@router.post("/quotes", status_code=201)
def add_quote(body: QuoteIn, user: CurrentUser, db: Db) -> dict[str, Any]:
    dealer = visible_dealership(db, body.dealership_id, user)
    listing = visible_listing(db, body.listing_id, user) if body.listing_id else None
    thread = owned(db, DealerThread, body.thread_id, user) if body.thread_id else None
    if thread and thread.dealership_id != dealer.id:
        raise Invalid("That conversation belongs to another dealership")
    if dealer.is_demo:
        raise Invalid("Quotes for demonstration dealerships only come from the simulator")
    if body.expires_at and body.expires_at.tzinfo is None:
        raise DomainError("Include a time zone in the expiry date")
    items = negotiation.itemize([(i.label, i.amount) for i in body.line_items], user.state)
    q = Quote(
        user_id=user.id, dealership_id=dealer.id, listing_id=body.listing_id, thread_id=body.thread_id, vehicle_price=body.vehicle_price, otd_price=body.otd_price, line_items=jsonable(items),
        trade_in_allowance=body.trade_in_allowance, is_written=body.is_written, expires_at=body.expires_at, notes=body.notes, source="manual",
    )
    db.add(q)
    db.flush()
    if thread:
        negotiation.apply_quote(thread, q)
        audit.record(db, user.id, "user", "quote_entered", f"Entered a quote from {dealer.name}", negotiation_id=thread.negotiation_id, thread_id=thread.id, data={"quote_id": q.id, "otd_price": q.otd_price})
    db.commit()
    findings = detection.ordered(detection.scan_charges(items, user.state) + detection.compare_prices(listing.price if listing else None, body.vehicle_price))
    return {"quote": QuoteOut.model_validate(q), "findings": jsonable(findings)}


@router.delete("/quotes/{quote_id}")
def delete_quote(quote_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    q = owned(db, Quote, quote_id, user)
    if q.thread_id:
        raise Invalid("This quote is part of a negotiation record and cannot be deleted on its own")
    db.delete(q)
    db.commit()
    return Ok()


