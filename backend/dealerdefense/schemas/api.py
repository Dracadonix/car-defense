"""Request and response bodies."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from ..integrations.vehicles import SearchCriteria
from ..models.enums import ActionType, DocumentType, NegotiationMode
from ..services.finance import CashInput, LeaseInput, LoanInput, RefinanceInput
from ..services.pricing import OtdInput
from ..services.tradein import TradeOffer, TradeVehicle

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2)]
StateCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Zip = Annotated[str, StringConstraints(pattern=r"^\d{5}$")]
Vin = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-HJ-NPR-Z0-9]{17}$")]
HttpUrl = Annotated[str, StringConstraints(pattern=r"^https?://[^\s<>\"]+$", max_length=1000)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Ok(BaseModel):
    ok: bool = True
    message: str | None = None


# accounts
class RegisterIn(In):
    email: EmailStr
    password: str = Field(max_length=200)
    full_name: Name | None = None


class LoginIn(In):
    email: EmailStr
    password: str = Field(max_length=200)


class EmailIn(In):
    email: EmailStr


class TokenIn(In):
    token: str = Field(min_length=10, max_length=200)


class ResetIn(TokenIn):
    password: str = Field(max_length=200)


class PasswordChangeIn(In):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class DeleteAccountIn(In):
    password: str = Field(max_length=200)
    confirm: Literal["DELETE"]


class Preferences(In):
    theme: Literal["dark", "light", "system"] = "dark"
    desktop_notifications: bool = True


class ProfileUpdate(In):
    full_name: Name | None = None
    state: StateCode | None = None
    zip_code: Zip | None = None
    preferences: Preferences | None = None
    document_retention_days: int | None = Field(None, ge=1, le=3650)


class UserOut(Out):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: str
    state: str | None
    zip_code: str | None
    preferences: dict[str, Any]
    document_retention_days: int | None
    created_at: datetime


class MeOut(BaseModel):
    user: UserOut
    csrf_token: str
    plan: str
    features: dict[str, Any]


class SessionOut(Out):
    id: uuid.UUID
    client: str
    created_at: datetime
    last_seen_at: datetime
    current: bool = False


class ProfileCriteria(In):
    makes: list[Name] = Field(default_factory=list, max_length=20)
    models: list[Name] = Field(default_factory=list, max_length=40)
    year_min: int | None = Field(None, ge=1950, le=2100)
    year_max: int | None = Field(None, ge=1950, le=2100)
    trims: list[Name] = Field(default_factory=list, max_length=40)
    transmission: Literal["any", "automatic", "manual"] = "any"
    mileage_max: int | None = Field(None, ge=0)
    budget_max: Money | None = Field(None, gt=0)
    radius: int = Field(50, ge=5, le=500)
    preferred_dealerships: list[Name] = Field(default_factory=list, max_length=40)
    max_fees: Money | None = Field(None, ge=0)
    has_trade_in: bool = False
    trade_in_notes: str | None = Field(None, max_length=1000)
    financing: Literal["undecided", "cash", "own_lender", "dealer", "lease"] = "undecided"
    timeline: Literal["now", "this_month", "three_months", "researching"] = "researching"


class PurchaseProfileIn(In):
    name: Name
    criteria: ProfileCriteria


class PurchaseProfileOut(Out):
    id: uuid.UUID
    name: str
    criteria: dict[str, Any]
    created_at: datetime


# vehicles
class DealershipOut(Out):
    id: uuid.UUID
    name: str
    street: str | None
    city: str | None
    state: str | None
    zip_code: str | None
    phone: str | None
    email: str | None
    website: str | None
    source: str
    is_demo: bool
    owner_id: uuid.UUID | None = Field(exclude=True)
    distance: float | None = None


class DealershipIn(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    street: str | None = Field(None, max_length=200)
    city: str | None = Field(None, max_length=100)
    state: StateCode | None = None
    zip_code: Zip | None = None
    phone: str | None = Field(None, max_length=40)
    email: EmailStr | None = None
    website: HttpUrl | None = None


class ListingIn(In):
    vin: Vin | None = None
    year: int = Field(ge=1950, le=2100)
    make: Name
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    trim: str | None = Field(None, max_length=120)
    body_style: str | None = Field(None, max_length=60)
    transmission: str | None = Field(None, max_length=60)
    drivetrain: Literal["FWD", "RWD", "AWD", "4WD"] | None = None
    exterior_color: str | None = Field(None, max_length=80)
    condition: Literal["new", "used", "certified"]
    mileage: int | None = Field(None, ge=0, le=1_000_000)
    price: Money | None = Field(None, gt=0)
    msrp: Money | None = Field(None, gt=0)
    listing_url: HttpUrl | None = None
    dealership_id: uuid.UUID | None = None


class ListingOut(Out):
    id: uuid.UUID
    source: str
    is_demo: bool
    vin: str | None
    year: int | None
    make: str | None
    model: str | None
    trim: str | None
    body_style: str | None
    transmission: str | None
    drivetrain: str | None
    engine: str | None
    fuel_type: str | None
    exterior_color: str | None
    condition: str | None
    mileage: int | None
    price: Decimal | None
    msrp: Decimal | None
    clean_title: bool | None
    one_owner: bool | None
    days_on_market: int | None
    listing_url: str | None
    provenance: dict[str, Any]
    first_seen_at: datetime
    last_seen_at: datetime
    dealership: DealershipOut | None
    distance: float | None = None
    saved: bool = False


class SearchOut(BaseModel):
    listings: list[ListingOut]
    total: int
    sources: list[dict[str, Any]]
    errors: list[dict[str, Any]]


class SavedVehicleIn(In):
    listing_id: uuid.UUID
    notes: str | None = Field(None, max_length=2000)


class SavedVehicleOut(Out):
    id: uuid.UUID
    notes: str | None
    created_at: datetime
    listing: ListingOut


class SavedSearchIn(In):
    name: Name
    criteria: SearchCriteria
    monitor: bool = False


class SavedSearchOut(Out):
    id: uuid.UUID
    name: str
    criteria: dict[str, Any]
    monitor: bool
    last_run_at: datetime | None
    last_result_count: int | None
    last_error: str | None
    created_at: datetime


class CompareIn(In):
    listing_ids: list[uuid.UUID] = Field(min_length=2, max_length=5)


class PriceAnalysisIn(In):
    listing_id: uuid.UUID | None = None
    otd: OtdInput


class QuoteLineIn(In):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    amount: Money


class QuoteIn(In):
    dealership_id: uuid.UUID
    listing_id: uuid.UUID | None = None
    thread_id: uuid.UUID | None = None
    vehicle_price: Money | None = Field(None, gt=0)
    otd_price: Money | None = Field(None, gt=0)
    line_items: list[QuoteLineIn] = Field(default_factory=list, max_length=60)
    trade_in_allowance: Money | None = Field(None, ge=0)
    is_written: bool = False
    expires_at: datetime | None = None
    notes: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _has_price(self) -> QuoteIn:
        if self.vehicle_price is None and self.otd_price is None:
            raise ValueError("Enter a vehicle price or an out-the-door price")
        return self


class QuoteOut(Out):
    id: uuid.UUID
    dealership_id: uuid.UUID
    dealership: DealershipOut
    listing_id: uuid.UUID | None
    thread_id: uuid.UUID | None
    vehicle_price: Decimal | None
    otd_price: Decimal | None
    line_items: list[Any]
    trade_in_allowance: Decimal | None
    source: str
    is_simulated: bool
    is_written: bool
    expires_at: datetime | None
    notes: str | None
    created_at: datetime


# finance and trade-in
ScenarioIn = Annotated[LoanInput | LeaseInput | RefinanceInput | CashInput, Field(discriminator="kind")]


class FinanceCompareIn(In):
    scenarios: list[ScenarioIn] = Field(min_length=1, max_length=6)


class SaveScenarioIn(In):
    name: Name
    scenario: ScenarioIn


class ScenarioOut(Out):
    id: uuid.UUID
    name: str
    kind: str
    inputs: dict[str, Any]
    result: dict[str, Any]
    created_at: datetime


class TradeInIn(In):
    vehicle: TradeVehicle
    loan_balance: Money = Field(Decimal(0), ge=0)
    offers: list[TradeOffer] = Field(default_factory=list, max_length=20)


class TradeInOut(Out):
    id: uuid.UUID
    vehicle: dict[str, Any]
    loan_balance: Decimal
    offers: list[Any]
    result: dict[str, Any]
    created_at: datetime


# negotiations
class DealerTargetIn(In):
    dealership_id: uuid.UUID
    channel: Literal["email", "manual", "simulated"] = "manual"
    contact_email: EmailStr | None = None
    listing_id: uuid.UUID | None = None


class Limits(In):
    target_otd: Money = Field(gt=0)
    max_otd: Money = Field(gt=0)
    max_total_fees: Money | None = Field(None, ge=0)
    acceptable_configurations: list[Name] = Field(default_factory=list, max_length=20)
    acceptable_fee_labels: list[Name] = Field(default_factory=list, max_length=40)
    max_communications: int = Field(20, ge=1, le=200)
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Include a time zone")
        return v

    @model_validator(mode="after")
    def _order(self) -> Limits:
        if self.target_otd > self.max_otd:
            raise ValueError("Your target must not be higher than your maximum")
        return self


class NegotiationIn(Limits):
    title: str | None = Field(None, max_length=200)
    listing_id: uuid.UUID
    mode: NegotiationMode = NegotiationMode.approval_required
    buyer_name: Name
    dealers: list[DealerTargetIn] = Field(min_length=1, max_length=20)
    # Required for bounded autonomy: the user has seen what will be sent without asking.
    confirm_autonomy: bool = False


class NegotiationUpdate(In):
    mode: NegotiationMode | None = None
    limits: Limits | None = None
    confirm_autonomy: bool = False


class MessageOut(Out):
    id: uuid.UUID
    direction: str
    channel: str
    status: str
    action_type: str | None
    subject: str | None
    body: str
    offer_otd: Decimal | None
    author: str
    is_simulated: bool
    policy: dict[str, Any]
    analysis: dict[str, Any]
    sent_at: datetime | None
    error: str | None
    created_at: datetime
    full_text: str | None = None


class ThreadOut(Out):
    id: uuid.UUID
    dealership: DealershipOut
    channel: str
    contact_email: str | None
    status: str
    advertised_price: Decimal | None
    initial_otd: Decimal | None
    requested_otd: Decimal | None
    current_otd: Decimal | None
    outstanding_questions: list[Any]
    dealer_claims: list[Any]
    evidence: list[Any]
    last_analysis: dict[str, Any]
    messages: list[MessageOut]
    quotes: list[QuoteOut] = Field(default_factory=list)


class NegotiationSummary(Out):
    id: uuid.UUID
    title: str
    vehicle: dict[str, Any]
    mode: str
    status: str
    target_otd: Decimal
    max_otd: Decimal
    expires_at: datetime
    created_at: datetime
    dealer_count: int = 0
    best_otd: Decimal | None = None
    pending_approvals: int = 0
    is_simulated: bool = False


class NegotiationOut(NegotiationSummary):
    listing_id: uuid.UUID | None
    max_total_fees: Decimal | None
    acceptable_configurations: list[Any]
    acceptable_fee_labels: list[Any]
    max_communications: int
    communications_used: int = 0
    authorized_channels: list[Any]
    autonomy_authorized_at: datetime | None
    buyer_name: str
    strategy: dict[str, Any]
    outcome: dict[str, Any]
    completed_at: datetime | None
    threads: list[ThreadOut]


class ApproveIn(In):
    subject: str | None = Field(None, max_length=300)
    body: str | None = Field(None, max_length=6000)
    offer_otd: Money | None = Field(None, gt=0)


class ComposeIn(In):
    action_type: ActionType
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=6000)
    offer_otd: Money | None = Field(None, gt=0)


class ReplyIn(In):
    body: str = Field(min_length=1, max_length=20_000)


class AgreedTerms(In):
    apr: Decimal | None = Field(None, ge=0, le=60)
    term_months: int | None = Field(None, ge=1, le=120)
    monthly_payment: Money | None = Field(None, ge=0)
    down_payment: Money | None = Field(None, ge=0)
    trade_in_value: Money | None = Field(None, ge=0)


class CompleteIn(In):
    purchased_thread_id: uuid.UUID | None = None
    agreed_terms: AgreedTerms = Field(default_factory=AgreedTerms)


# documents, reports
class DocumentSummary(Out):
    id: uuid.UUID
    filename: str
    doc_type: DocumentType
    media_type: str
    size_bytes: int
    status: str
    scan_status: str
    page_count: int | None
    negotiation_id: uuid.UUID | None
    thread_id: uuid.UUID | None
    error: str | None
    delete_after: datetime | None
    created_at: datetime
    finding_count: int = 0
    discrepancy_count: int = 0


class DocumentOut(DocumentSummary):
    extraction_method: str | None
    extracted: dict[str, Any]
    findings: list[Any]
    comparison: dict[str, Any]


class ReportOut(Out):
    id: uuid.UUID
    title: str
    negotiation_id: uuid.UUID | None
    created_at: datetime


class NotificationOut(Out):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link: str | None
    needs_action: bool
    read_at: datetime | None
    created_at: datetime


# billing and admin
class CheckoutIn(In):
    plan: str = Field(max_length=32)


class UrlOut(BaseModel):
    url: str


class PlanOut(Out):
    code: str
    name: str
    description: str
    monthly_price: Decimal | None
    limits: dict[str, Any]
    features: dict[str, Any]
    available: bool = False


class PlanUpdate(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)] | None = None
    description: str | None = Field(None, max_length=1000)
    monthly_price: Money | None = Field(None, ge=0)
    stripe_price_id: str | None = Field(None, max_length=120, pattern=r"^price_[A-Za-z0-9]+$")
    limits: dict[str, Annotated[int, Field(ge=0)] | None] | None = None
    features: dict[str, bool] | None = None
    is_public: bool | None = None


class AdminUserUpdate(In):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None
    plan: str | None = Field(None, max_length=32)


class FlagUpdate(In):
    enabled: bool


class SettingUpdate(In):
    value: dict[str, Any]


class InboundEmail(BaseModel):
    to: str = Field(max_length=1000)
    sender: str = Field(alias="from", max_length=500)
    subject: str | None = Field(None, max_length=1000)
    text: str = Field(max_length=200_000)
    message_id: str = Field(min_length=3, max_length=280)
