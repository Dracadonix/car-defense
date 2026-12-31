"""Pricing, financing and trade-in endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter
from sqlalchemy import or_, select

from ...core.db import utcnow
from ...models import FinanceScenario, Listing, PriceAnalysis, TradeIn
from ...schemas.api import (
    FinanceCompareIn,
    Ok,
    PriceAnalysisIn,
    SaveScenarioIn,
    ScenarioOut,
    TradeInIn,
    TradeInOut,
)
from ...services import detection, finance, pricing, usage, vehicles
from ...services.market import Comp, Subject, analyze_market
from ...services.money import D, jsonable
from ...services.ownership import owned, visible_listing
from ...services.tradein import evaluate_trade_in
from ..deps import CurrentUser, Db, heavy

router = APIRouter(tags=["analysis"])


@router.post("/pricing/otd")
def otd(body: pricing.OtdInput, _: CurrentUser) -> dict[str, Any]:
    """Pure calculation. Nothing is stored."""
    return jsonable(pricing.calculate_otd(body))


@router.post("/pricing/analyses", status_code=201, dependencies=[heavy("analysis", 20)])
def analyze_price(body: PriceAnalysisIn, user: CurrentUser, db: Db) -> dict[str, Any]:
    listing = visible_listing(db, body.listing_id, user) if body.listing_id else None
    usage.consume(db, user.id, "price_analyses")
    calc = pricing.calculate_otd(body.otd)
    market = vehicles.market_for(db, listing, user, user.zip_code) if listing else None
    findings = detection.scan_charges([ln for ln in calc["lines"] if ln["group"] not in ("vehicle", "incentive", "tax")], body.otd.state)
    if listing:
        findings += detection.compare_prices(listing.price, body.otd.vehicle_price)
    result = jsonable({"calculation": calc, "market": market, "findings": detection.ordered(findings)})
    row = PriceAnalysis(user_id=user.id, listing_id=listing.id if listing else None, inputs=body.otd.model_dump(mode="json"), result=result)
    db.add(row)
    db.commit()
    return {"id": row.id, "created_at": row.created_at, "inputs": row.inputs, "result": result}


@router.get("/pricing/analyses")
def price_analyses(user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    rows = db.scalars(select(PriceAnalysis).where(PriceAnalysis.user_id == user.id).order_by(PriceAnalysis.created_at.desc()).limit(50))
    return [{"id": r.id, "listing_id": r.listing_id, "created_at": r.created_at, "otd_price": r.result["calculation"]["otd_price"], "verdict": (r.result.get("market") or {}).get("verdict")} for r in rows]


@router.get("/pricing/analyses/{analysis_id}")
def price_analysis(analysis_id: uuid.UUID, user: CurrentUser, db: Db) -> dict[str, Any]:
    r = owned(db, PriceAnalysis, analysis_id, user)
    return {"id": r.id, "listing_id": r.listing_id, "created_at": r.created_at, "inputs": r.inputs, "result": r.result}


@router.post("/finance/compare")
def finance_compare(body: FinanceCompareIn, _: CurrentUser) -> dict[str, Any]:
    return jsonable(finance.compare(list(body.scenarios)))


@router.get("/finance/scenarios")
def scenarios(user: CurrentUser, db: Db) -> list[ScenarioOut]:
    return [ScenarioOut.model_validate(s) for s in db.scalars(select(FinanceScenario).where(FinanceScenario.user_id == user.id).order_by(FinanceScenario.created_at.desc()).limit(100))]


@router.post("/finance/scenarios", status_code=201)
def save_scenario(body: SaveScenarioIn, user: CurrentUser, db: Db) -> ScenarioOut:
    result = finance.analyze(body.scenario)
    result.pop("schedule", None)
    s = FinanceScenario(user_id=user.id, name=body.name, kind=body.scenario.kind, inputs=body.scenario.model_dump(mode="json"), result=jsonable(result))
    db.add(s)
    db.commit()
    return ScenarioOut.model_validate(s)


@router.delete("/finance/scenarios/{scenario_id}")
def delete_scenario(scenario_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    db.delete(owned(db, FinanceScenario, scenario_id, user))
    db.commit()
    return Ok()


@router.post("/trade-ins", status_code=201, dependencies=[heavy("tradein", 20)])
def create_trade_in(body: TradeInIn, user: CurrentUser, db: Db) -> TradeInOut:
    v = body.vehicle
    market = None
    if v.make and v.model and v.year:
        rows = db.scalars(
            select(Listing).where(
                or_(Listing.owner_id.is_(None), Listing.owner_id == user.id), Listing.is_demo.is_(False), Listing.make.ilike(vehicles._like(v.make)), Listing.model.ilike(vehicles._like(v.model)),
                Listing.year.between(v.year - 1, v.year + 1), Listing.condition != "new", Listing.price.is_not(None),
            ).limit(200)
        )
        market = analyze_market(Subject(None, v.year, v.trim, v.mileage, "used"), [Comp(str(r.id), D(r.price), r.year, r.trim, r.mileage, r.condition, r.last_seen_at, None, r.vin) for r in rows], utcnow())
    result = evaluate_trade_in(body.offers, body.loan_balance, market if market and market["estimate"] else None)
    if market is not None and not market["estimate"]:
        result["notes"].append("There are not enough comparable listings on file to estimate a retail asking price for this car.")
    t = TradeIn(user_id=user.id, vehicle=body.vehicle.model_dump(mode="json"), loan_balance=body.loan_balance, offers=jsonable([o.model_dump() for o in body.offers]), result=jsonable(result))
    db.add(t)
    db.commit()
    return TradeInOut.model_validate(t)


@router.get("/trade-ins")
def trade_ins(user: CurrentUser, db: Db) -> list[TradeInOut]:
    return [TradeInOut.model_validate(t) for t in db.scalars(select(TradeIn).where(TradeIn.user_id == user.id).order_by(TradeIn.created_at.desc()).limit(50))]


@router.delete("/trade-ins/{trade_id}")
def delete_trade_in(trade_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    db.delete(owned(db, TradeIn, trade_id, user))
    db.commit()
    return Ok()
