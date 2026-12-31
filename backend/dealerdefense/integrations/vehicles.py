"""Vehicle data provider adapters.

Each adapter returns NormalizedListing records and says how every field may be trusted.
Adding a provider means adding a class here and registering it in `inventory_providers`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from ..core.config import get_settings
from ..core.errors import NotConfigured, ProviderError
from ..core.http import get_json
from ..models.enums import Provenance as P

VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
_VIN_VALUES = {**{str(i): i for i in range(10)}, **dict(zip("ABCDEFGH", range(1, 9), strict=True)), **dict(zip("JKLMN", range(1, 6), strict=True)), "P": 7, "R": 9, **dict(zip("STUVWXYZ", range(2, 10), strict=True))}
_VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)


def vin_check_digit_ok(vin: str) -> bool:
    if not VIN_RE.match(vin):
        return False
    rem = sum(_VIN_VALUES[c] * w for c, w in zip(vin, _VIN_WEIGHTS, strict=True)) % 11
    return vin[8] == ("X" if rem == 10 else str(rem))


class SearchCriteria(BaseModel):
    make: str | None = Field(None, max_length=60)
    model: str | None = Field(None, max_length=80)
    year_min: int | None = Field(None, ge=1950, le=2100)
    year_max: int | None = Field(None, ge=1950, le=2100)
    trim: str | None = Field(None, max_length=120)
    vin: str | None = Field(None, pattern=r"^[A-HJ-NPR-Za-hj-npr-z0-9]{17}$")
    mileage_max: int | None = Field(None, ge=0, le=1_000_000)
    price_min: int | None = Field(None, ge=0, le=5_000_000)
    price_max: int | None = Field(None, ge=0, le=5_000_000)
    transmission: str | None = Field(None, max_length=40)
    drivetrain: Literal["FWD", "RWD", "AWD", "4WD"] | None = None
    body_style: str | None = Field(None, max_length=40)
    condition: Literal["new", "used", "certified"] | None = None
    zip_code: str | None = Field(None, pattern=r"^\d{5}$")
    radius: int = Field(50, ge=5, le=500)
    clean_title: bool | None = None
    one_owner: bool | None = None
    sort: Literal["price", "mileage", "distance"] = "price"
    limit: int = Field(25, ge=1, le=50)
    offset: int = Field(0, ge=0, le=1000)


@dataclass
class NormalizedDealer:
    external_id: str
    name: str
    street: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None


@dataclass
class NormalizedListing:
    external_id: str
    fields: dict[str, Any]
    levels: dict[str, P]
    dealer: NormalizedDealer | None
    history: list[tuple[datetime, Decimal]] = field(default_factory=list)


class InventoryProvider(Protocol):
    name: str
    is_demo: bool

    def search(self, criteria: SearchCriteria) -> tuple[list[NormalizedListing], int]: ...
    def history(self, vin: str) -> list[dict[str, Any]]: ...


def _dec(v: Any) -> Decimal | None:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return d if d.is_finite() and 0 < d < 10_000_000 else None


def _int(v: Any) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _s(v: Any, n: int) -> str | None:
    return str(v).strip()[:n] or None if v not in (None, "") else None


# Who asserted each field when a listing comes from an inventory feed.
FEED_LEVELS: dict[str, P] = {
    **dict.fromkeys(("price", "msrp", "mileage", "condition", "exterior_color", "trim", "listing_url"), P.dealer_advertised),
    **dict.fromkeys(("vin", "year", "make", "model", "body_style", "transmission", "drivetrain", "engine", "fuel_type", "clean_title", "one_owner", "days_on_market"), P.provider_reported),
}


class MarketCheckProvider:
    """https://docs.marketcheck.com/docs/api/cars/inventory/inventory-search (licensed, needs an API key)."""

    name = "marketcheck"
    is_demo = False
    base = "https://api.marketcheck.com/v2"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    def search(self, criteria: SearchCriteria) -> tuple[list[NormalizedListing], int]:
        c = criteria
        params: dict[str, Any] = {"api_key": self._key, "rows": c.limit, "start": c.offset, "country": "us"}
        simple = {"make": c.make, "model": c.model, "trim": c.trim, "vin": c.vin, "transmission": c.transmission, "body_type": c.body_style, "car_type": c.condition}
        params |= {k: v for k, v in simple.items() if v}
        if c.drivetrain:
            params["drivetrain"] = "4WD" if c.drivetrain == "AWD" else c.drivetrain  # The feed groups AWD with 4WD.
        if c.year_min or c.year_max:
            params["year_range"] = f"{c.year_min or 1950}-{c.year_max or datetime.now(UTC).year + 2}"
        if c.price_min or c.price_max:
            params["price_range"] = f"{c.price_min or 1}-{c.price_max or 5_000_000}"
        if c.mileage_max is not None:
            params["miles_range"] = f"0-{c.mileage_max}"
        if c.zip_code:
            params |= {"zip": c.zip_code, "radius": c.radius}
        if c.clean_title:
            params["carfax_clean_title"] = "true"
        if c.one_owner:
            params["carfax_1_owner"] = "true"
        sort = {"price": "price", "mileage": "miles", "distance": "dist"}[c.sort]
        if sort != "dist" or c.zip_code:
            params |= {"sort_by": sort, "sort_order": "asc"}
        data = get_json(f"{self.base}/search/car/active", params, provider="MarketCheck")
        if not isinstance(data, dict) or not isinstance(data.get("listings"), list):
            raise ProviderError("MarketCheck returned an unexpected response")
        out = [n for raw in data["listings"] if isinstance(raw, dict) and (n := self._normalize(raw))]
        return out, _int(data.get("num_found")) or len(out)

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> NormalizedListing | None:
        ext = _s(raw.get("id"), 120)
        if not ext:
            return None
        b, d = raw.get("build") or {}, raw.get("dealer") or {}
        url = _s(raw.get("vdp_url"), 1000)
        vin = (_s(raw.get("vin"), 17) or "").upper()
        fields = {
            "vin": vin if VIN_RE.match(vin) else None,
            "year": _int(b.get("year")), "make": _s(b.get("make"), 60), "model": _s(b.get("model"), 80), "trim": _s(b.get("trim"), 120),
            "body_style": _s(b.get("body_type"), 60), "transmission": _s(b.get("transmission"), 60), "drivetrain": _s(b.get("drivetrain"), 20),
            "engine": _s(b.get("engine"), 120), "fuel_type": _s(b.get("fuel_type"), 40), "exterior_color": _s(raw.get("exterior_color"), 80),
            "condition": "certified" if raw.get("is_certified") else _s(raw.get("inventory_type"), 16),
            "mileage": _int(raw.get("miles")), "price": _dec(raw.get("price")), "msrp": _dec(raw.get("msrp")),
            "clean_title": raw.get("carfax_clean_title") if isinstance(raw.get("carfax_clean_title"), bool) else None,
            "one_owner": raw.get("carfax_1_owner") if isinstance(raw.get("carfax_1_owner"), bool) else None,
            "days_on_market": _int(raw.get("dom_active") if raw.get("dom_active") is not None else raw.get("dom")),
            "listing_url": url if url and url.startswith(("https://", "http://")) else None,
        }
        dealer = None
        if (did := _s(d.get("id"), 120)) and (dname := _s(d.get("name"), 200)):
            site = _s(d.get("website"), 480)
            dealer = NormalizedDealer(
                did, dname, _s(d.get("street"), 200), _s(d.get("city"), 100), _s(d.get("state"), 2), _s(d.get("zip"), 10),
                _float(d.get("latitude")), _float(d.get("longitude")), _s(d.get("phone"), 40), None,
                None if not site else site if site.startswith(("https://", "http://")) else f"https://{site}",
            )
        return NormalizedListing(ext, fields, FEED_LEVELS, dealer)

    def history(self, vin: str) -> list[dict[str, Any]]:
        data = get_json(f"{self.base}/history/car/{vin}", {"api_key": self._key}, provider="MarketCheck")
        if not isinstance(data, list):
            raise ProviderError("MarketCheck returned an unexpected response")
        return [
            {"price": _dec(r.get("price")), "mileage": _int(r.get("miles")), "first_seen": _s(r.get("first_seen_at_date"), 40), "last_seen": _s(r.get("last_seen_at_date"), 40), "seller": _s(r.get("seller_name"), 200), "city": _s(r.get("city"), 100), "state": _s(r.get("state"), 2)}
            for r in data if isinstance(r, dict)
        ]


def _float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class DemoProvider:
    """Invented inventory for demonstrations and tests. Every record is flagged is_demo and labelled in the UI."""

    name = "demo"
    is_demo = True

    DEALERS = [
        ("d1", "Demo Lakeside Motors", "100 Example Ave", "Chicago", "IL", "60601", 41.8858, -87.6181),
        ("d2", "Demo Northgate Auto", "200 Sample Blvd", "Evanston", "IL", "60201", 42.0546, -87.6943),
        ("d3", "Demo Prairie Cars", "300 Placeholder Rd", "Naperville", "IL", "60540", 41.7662, -88.141),
        ("d4", "Demo Harbor Vehicles", "400 Fictional St", "Oak Park", "IL", "60302", 41.8948, -87.7898),
    ]
    MODELS = [
        ("Honda", "Civic", "Sport", "Sedan", "Manual", "FWD", 25_900),
        ("Honda", "Civic", "EX", "Sedan", "Automatic", "FWD", 27_400),
        ("Toyota", "RAV4", "XLE", "SUV", "Automatic", "AWD", 33_900),
        ("Ford", "F-150", "XLT", "Pickup", "Automatic", "4WD", 48_700),
        ("Mazda", "MX-5 Miata", "Club", "Convertible", "Manual", "RWD", 34_600),
    ]

    def _all(self) -> list[NormalizedListing]:
        now = datetime.now(UTC)
        this_year = now.year
        out = []
        n = 0
        for mi, (make, model, trim, body, trans, drive, base) in enumerate(self.MODELS):
            for year_back, condition in ((0, "new"), (2, "used"), (3, "certified")):
                for di, dealer in enumerate(self.DEALERS):
                    for k in range(2):
                        n += 1
                        step = (mi * 7 + di * 5 + k * 3 + year_back * 2) % 9 - 4  # Deterministic spread, not market data.
                        miles = 12 + n % 40 if condition == "new" else 11_500 * year_back + step * 1_350 + k * 900
                        factor = 1.0 if condition == "new" else 0.86 - 0.055 * year_back
                        price = Decimal(round(base * factor * (1 + step * 0.012) - (0 if condition == "new" else miles * 0.04)))
                        fields = {
                            "vin": None, "year": this_year - year_back, "make": make, "model": model, "trim": trim, "body_style": body,
                            "transmission": trans, "drivetrain": drive, "engine": None, "fuel_type": "Gasoline",
                            "exterior_color": ("Gray", "White", "Blue")[n % 3], "condition": condition, "mileage": miles, "price": price,
                            "msrp": Decimal(base + 600) if condition == "new" else None, "clean_title": None if condition == "new" else True,
                            "one_owner": None if condition == "new" else k == 0, "days_on_market": 6 + (n * 11) % 90, "listing_url": None,
                        }
                        out.append(
                            NormalizedListing(
                                f"demo-{n}", fields, FEED_LEVELS,
                                NormalizedDealer(dealer[0], dealer[1], *dealer[2:6], dealer[6], dealer[7], None, None, None),  # type: ignore[arg-type]
                                history=[(now - timedelta(days=30), price + 700), (now - timedelta(days=12), price + 300)] if n % 3 == 0 else [],
                            )
                        )
        return out

    def search(self, criteria: SearchCriteria) -> tuple[list[NormalizedListing], int]:
        c = criteria

        def eq(a: str | None, b: Any) -> bool:
            return not a or a.strip().lower() == str(b or "").lower()

        rows = [
            r for r in self._all()
            if (f := r.fields) and eq(c.make, f["make"]) and eq(c.model, f["model"]) and eq(c.trim, f["trim"])
            and eq(c.transmission, f["transmission"]) and eq(c.drivetrain, f["drivetrain"]) and eq(c.body_style, f["body_style"]) and eq(c.condition, f["condition"])
            and (c.year_min or 0) <= f["year"] <= (c.year_max or 9999) and (c.price_min or 0) <= f["price"] <= (c.price_max or 10**9)
            and (c.mileage_max is None or f["mileage"] <= c.mileage_max) and not c.vin
            and (not c.clean_title or f["clean_title"]) and (not c.one_owner or f["one_owner"])
        ]
        rows.sort(key=lambda r: r.fields["mileage" if c.sort == "mileage" else "price"])
        return rows[c.offset : c.offset + c.limit], len(rows)

    def history(self, vin: str) -> list[dict[str, Any]]:
        return []


def inventory_providers() -> list[InventoryProvider]:
    s = get_settings()
    out: list[InventoryProvider] = []
    if s.marketcheck_api_key:
        out.append(MarketCheckProvider(s.marketcheck_api_key.get_secret_value()))
    if s.demo_data:
        out.append(DemoProvider())
    return out


def require_inventory_providers() -> list[InventoryProvider]:
    providers = inventory_providers()
    if not providers:
        raise NotConfigured("Vehicle search needs an inventory provider. Add a MarketCheck API key, or add vehicles by hand.")
    return providers


class NhtsaClient:
    """Free federal data: VIN decoding and open recall campaigns."""

    name = "nhtsa"
    VIN_FIELDS = {
        "year": "ModelYear", "make": "Make", "model": "Model", "trim": "Trim", "body_style": "BodyClass", "transmission": "TransmissionStyle",
        "drivetrain": "DriveType", "fuel_type": "FuelTypePrimary", "doors": "Doors", "cylinders": "EngineCylinders", "displacement_l": "DisplacementL",
        "horsepower": "EngineHP", "manufacturer": "Manufacturer", "plant_country": "PlantCountry", "vehicle_type": "VehicleType", "gvwr": "GVWR", "series": "Series",
    }

    def _enabled(self) -> None:
        if not get_settings().nhtsa_enabled:
            raise NotConfigured("NHTSA lookups are turned off")

    def decode_vin(self, vin: str) -> dict[str, Any]:
        self._enabled()
        data = get_json(f"https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}", {"format": "json"}, provider="NHTSA")
        results = data.get("Results") if isinstance(data, dict) else None
        if not isinstance(results, list) or not results or not isinstance(results[0], dict):
            raise ProviderError("NHTSA returned an unexpected response")
        raw = results[0]
        fields = {k: _s(raw.get(src), 160) for k, src in self.VIN_FIELDS.items()}
        codes = [c.strip() for c in str(raw.get("ErrorCode", "")).split(",") if c.strip()]
        return {"fields": fields, "clean_decode": codes in ([], ["0"]), "messages": [] if codes in ([], ["0"]) else [_s(raw.get("ErrorText"), 500)]}

    def recalls(self, make: str, model: str, year: int) -> list[dict[str, Any]]:
        self._enabled()
        data = get_json("https://api.nhtsa.gov/recalls/recallsByVehicle", {"make": make, "model": model, "modelYear": year}, provider="NHTSA")
        if not isinstance(data, dict):
            raise ProviderError("NHTSA returned an unexpected response")
        rows = data.get("results") or data.get("Results") or []
        return [
            {"campaign": _s(r.get("NHTSACampaignNumber"), 40), "component": _s(r.get("Component"), 200), "summary": _s(r.get("Summary"), 2000), "consequence": _s(r.get("Consequence"), 1000), "remedy": _s(r.get("Remedy"), 1000), "reported": _s(r.get("ReportReceivedDate"), 40)}
            for r in rows if isinstance(r, dict)
        ]


class VehicleHistoryProvider(Protocol):
    """Licensed title and accident history (for example an approved NMVTIS provider).

    No adapter ships yet: these services need a signed agreement before their API can be used or documented.
    """

    name: str

    def report(self, vin: str) -> dict[str, Any]: ...


def history_provider() -> VehicleHistoryProvider | None:
    return None
