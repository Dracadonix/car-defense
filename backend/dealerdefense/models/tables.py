"""Database tables. Every user-owned table carries user_id and is read through services.ownership."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base, IdMixin, utcnow

CASCADE = "CASCADE"


def user_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("users.id", ondelete=CASCADE), index=True)


# --- accounts ---------------------------------------------------------------


class User(IdMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16), default="user")
    is_active: Mapped[bool] = mapped_column(default=True)
    email_verified_at: Mapped[datetime | None]
    state: Mapped[str | None] = mapped_column(String(2))
    zip_code: Mapped[str | None] = mapped_column(String(5))
    preferences: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Days to keep uploaded documents; null keeps them until the user deletes them.
    document_retention_days: Mapped[int | None]
    last_login_at: Mapped[datetime | None]


class UserSession(IdMixin, Base):
    __tablename__ = "user_sessions"
    user_id: Mapped[uuid.UUID] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    client: Mapped[str] = mapped_column(String(200), default="")
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class EmailToken(IdMixin, Base):
    __tablename__ = "email_tokens"
    user_id: Mapped[uuid.UUID] = user_fk()
    purpose: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class PurchaseProfile(IdMixin, Base):
    __tablename__ = "purchase_profiles"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    criteria: Mapped[dict[str, Any]]


# --- vehicles ---------------------------------------------------------------


class Dealership(IdMixin, Base):
    __tablename__ = "dealerships"
    __table_args__ = (UniqueConstraint("source", "external_id"),)
    # Null owner: provider record visible to everyone. Set: entered by that user, private to them.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete=CASCADE), index=True)
    source: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(200))
    street: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    zip_code: Mapped[str | None] = mapped_column(String(10))
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(500))
    is_demo: Mapped[bool] = mapped_column(default=False)


class Listing(IdMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        UniqueConstraint("source", "external_id"),
        Index("ix_listings_mmy", "make", "model", "year"),
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete=CASCADE), index=True)
    dealership_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dealerships.id", ondelete="SET NULL"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    external_id: Mapped[str] = mapped_column(String(120))
    vin: Mapped[str | None] = mapped_column(String(17), index=True)
    year: Mapped[int | None]
    make: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(80))
    trim: Mapped[str | None] = mapped_column(String(120))
    body_style: Mapped[str | None] = mapped_column(String(60))
    transmission: Mapped[str | None] = mapped_column(String(60))
    drivetrain: Mapped[str | None] = mapped_column(String(20))
    engine: Mapped[str | None] = mapped_column(String(120))
    fuel_type: Mapped[str | None] = mapped_column(String(40))
    exterior_color: Mapped[str | None] = mapped_column(String(80))
    condition: Mapped[str | None] = mapped_column(String(16))  # new | used | certified
    mileage: Mapped[int | None]
    price: Mapped[Decimal | None]
    msrp: Mapped[Decimal | None]
    clean_title: Mapped[bool | None]
    one_owner: Mapped[bool | None]
    days_on_market: Mapped[int | None]
    listing_url: Mapped[str | None] = mapped_column(String(1000))
    provenance: Mapped[dict[str, Any]] = mapped_column(default=dict)  # field -> {level, source}
    is_demo: Mapped[bool] = mapped_column(default=False)
    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    dealership: Mapped[Dealership | None] = relationship(lazy="joined")


class PriceObservation(IdMixin, Base):
    __tablename__ = "price_observations"
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete=CASCADE), index=True)
    price: Mapped[Decimal]
    mileage: Mapped[int | None]
    source: Mapped[str] = mapped_column(String(40))
    observed_at: Mapped[datetime] = mapped_column(default=utcnow)


class SavedVehicle(IdMixin, Base):
    __tablename__ = "saved_vehicles"
    __table_args__ = (UniqueConstraint("user_id", "listing_id"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete=CASCADE))
    notes: Mapped[str | None] = mapped_column(Text)
    last_price: Mapped[Decimal | None]
    listing: Mapped[Listing] = relationship(lazy="joined")


class SavedSearch(IdMixin, Base):
    __tablename__ = "saved_searches"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    criteria: Mapped[dict[str, Any]]
    monitor: Mapped[bool] = mapped_column(default=False)
    known_listing_ids: Mapped[list[Any]] = mapped_column(default=list)
    last_run_at: Mapped[datetime | None]
    last_result_count: Mapped[int | None]
    last_error: Mapped[str | None] = mapped_column(String(300))


class PriceAnalysis(IdMixin, Base):
    __tablename__ = "price_analyses"
    user_id: Mapped[uuid.UUID] = user_fk()
    listing_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    inputs: Mapped[dict[str, Any]]
    result: Mapped[dict[str, Any]]


class Quote(IdMixin, Base):
    __tablename__ = "quotes"
    user_id: Mapped[uuid.UUID] = user_fk()
    dealership_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dealerships.id", ondelete=CASCADE), index=True)
    listing_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    thread_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dealer_threads.id", ondelete=CASCADE), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    vehicle_price: Mapped[Decimal | None]
    otd_price: Mapped[Decimal | None]
    line_items: Mapped[list[Any]] = mapped_column(default=list)  # [{label, amount, charge_class, ...}]
    trade_in_allowance: Mapped[Decimal | None]
    source: Mapped[str] = mapped_column(String(20))  # manual | email | document | simulated
    is_simulated: Mapped[bool] = mapped_column(default=False)
    is_written: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime | None]
    notes: Mapped[str | None] = mapped_column(Text)
    dealership: Mapped[Dealership] = relationship(lazy="joined")


# --- negotiations -----------------------------------------------------------


class Negotiation(IdMixin, Base):
    """A campaign for one vehicle: the user's mandate plus one DealerThread per dealership."""

    __tablename__ = "negotiations"
    user_id: Mapped[uuid.UUID] = user_fk()
    listing_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    vehicle: Mapped[dict[str, Any]]  # Snapshot, so history survives listing changes.
    mode: Mapped[str] = mapped_column(String(24), default="approval_required")
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    # The mandate. Only the user's own requests write these columns.
    target_otd: Mapped[Decimal]
    max_otd: Mapped[Decimal]
    max_total_fees: Mapped[Decimal | None]
    acceptable_configurations: Mapped[list[Any]] = mapped_column(default=list)
    acceptable_fee_labels: Mapped[list[Any]] = mapped_column(default=list)
    max_communications: Mapped[int] = mapped_column(default=20)
    authorized_channels: Mapped[list[Any]] = mapped_column(default=list)
    expires_at: Mapped[datetime]
    autonomy_authorized_at: Mapped[datetime | None]
    buyer_name: Mapped[str] = mapped_column(String(120))
    strategy: Mapped[dict[str, Any]] = mapped_column(default=dict)
    completed_at: Mapped[datetime | None]
    outcome: Mapped[dict[str, Any]] = mapped_column(default=dict)
    threads: Mapped[list[DealerThread]] = relationship(
        back_populates="negotiation", cascade="all, delete-orphan", order_by="DealerThread.created_at"
    )


class DealerThread(IdMixin, Base):
    __tablename__ = "dealer_threads"
    __table_args__ = (UniqueConstraint("negotiation_id", "dealership_id"),)
    user_id: Mapped[uuid.UUID] = user_fk()
    negotiation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("negotiations.id", ondelete=CASCADE), index=True)
    dealership_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dealerships.id", ondelete=CASCADE))
    listing_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("listings.id", ondelete="SET NULL"))
    channel: Mapped[str] = mapped_column(String(16))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    # Token in the reply-to address; ties an inbound email to this thread.
    reply_token: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(24), default="not_contacted")
    advertised_price: Mapped[Decimal | None]
    initial_otd: Mapped[Decimal | None]
    requested_otd: Mapped[Decimal | None]
    current_otd: Mapped[Decimal | None]
    outstanding_questions: Mapped[list[Any]] = mapped_column(default=list)
    dealer_claims: Mapped[list[Any]] = mapped_column(default=list)
    evidence: Mapped[list[Any]] = mapped_column(default=list)
    last_analysis: Mapped[dict[str, Any]] = mapped_column(default=dict)
    negotiation: Mapped[Negotiation] = relationship(back_populates="threads")
    dealership: Mapped[Dealership] = relationship(lazy="joined")
    messages: Mapped[list[Message]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", order_by="Message.created_at"
    )


class Message(IdMixin, Base):
    __tablename__ = "messages"
    user_id: Mapped[uuid.UUID] = user_fk()
    thread_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dealer_threads.id", ondelete=CASCADE), index=True)
    direction: Mapped[str] = mapped_column(String(8))  # outbound | inbound
    channel: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(20))
    action_type: Mapped[str | None] = mapped_column(String(32))
    subject: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    offer_otd: Mapped[Decimal | None]
    author: Mapped[str] = mapped_column(String(24))  # user | claude | rules | dealer | simulator
    is_simulated: Mapped[bool] = mapped_column(default=False)
    policy: Mapped[dict[str, Any]] = mapped_column(default=dict)
    analysis: Mapped[dict[str, Any]] = mapped_column(default=dict)
    external_id: Mapped[str | None] = mapped_column(String(300), unique=True)
    sent_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(String(300))
    thread: Mapped[DealerThread] = relationship(back_populates="messages")


class AuditEntry(Base):
    """Append-only, hash-chained per user. A database trigger rejects updates and stray deletes."""

    __tablename__ = "audit_entries"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    user_id: Mapped[uuid.UUID] = user_fk()
    negotiation_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    thread_id: Mapped[uuid.UUID | None]
    actor: Mapped[str] = mapped_column(String(40))  # user | system | agent:<name>
    action: Mapped[str] = mapped_column(String(60))
    decision: Mapped[str | None] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))


# --- documents and analysis -------------------------------------------------


class Document(IdMixin, Base):
    __tablename__ = "documents"
    user_id: Mapped[uuid.UUID] = user_fk()
    negotiation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("negotiations.id", ondelete="SET NULL"))
    thread_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dealer_threads.id", ondelete="SET NULL"))
    filename: Mapped[str] = mapped_column(String(255))
    doc_type: Mapped[str] = mapped_column(String(32))
    media_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16), default="uploaded")
    scan_status: Mapped[str] = mapped_column(String(16), default="not_scanned")
    page_count: Mapped[int | None]
    text_encrypted: Mapped[bytes | None]
    extraction_method: Mapped[str | None] = mapped_column(String(40))
    extracted: Mapped[dict[str, Any]] = mapped_column(default=dict)
    findings: Mapped[list[Any]] = mapped_column(default=list)
    comparison: Mapped[dict[str, Any]] = mapped_column(default=dict)
    error: Mapped[str | None] = mapped_column(String(300))
    delete_after: Mapped[datetime | None]


class FinanceScenario(IdMixin, Base):
    __tablename__ = "finance_scenarios"
    user_id: Mapped[uuid.UUID] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))  # cash | loan | lease | refinance
    inputs: Mapped[dict[str, Any]]
    result: Mapped[dict[str, Any]]


class TradeIn(IdMixin, Base):
    __tablename__ = "trade_ins"
    user_id: Mapped[uuid.UUID] = user_fk()
    vehicle: Mapped[dict[str, Any]]
    loan_balance: Mapped[Decimal] = mapped_column(default=Decimal(0))
    offers: Mapped[list[Any]] = mapped_column(default=list)
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Report(IdMixin, Base):
    __tablename__ = "reports"
    user_id: Mapped[uuid.UUID] = user_fk()
    negotiation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("negotiations.id", ondelete=CASCADE))
    title: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict[str, Any]]


class Notification(IdMixin, Base):
    __tablename__ = "notifications"
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str | None] = mapped_column(String(300))
    needs_action: Mapped[bool] = mapped_column(default=False)
    read_at: Mapped[datetime | None]


# --- commercial and operations ----------------------------------------------


class Plan(Base):
    __tablename__ = "plans"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    monthly_price: Mapped[Decimal | None]  # Null until an administrator sets it.
    stripe_price_id: Mapped[str | None] = mapped_column(String(120))
    limits: Mapped[dict[str, Any]] = mapped_column(default=dict)  # metric -> monthly limit, null is unlimited
    features: Mapped[dict[str, Any]] = mapped_column(default=dict)  # feature -> bool
    sort_order: Mapped[int] = mapped_column(default=0)
    is_public: Mapped[bool] = mapped_column(default=True)


class Subscription(IdMixin, Base):
    __tablename__ = "subscriptions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete=CASCADE), unique=True)
    plan_code: Mapped[str] = mapped_column(ForeignKey("plans.code"))
    status: Mapped[str] = mapped_column(String(24), default="active")
    source: Mapped[str] = mapped_column(String(16), default="free")  # free | stripe | admin
    stripe_customer_id: Mapped[str | None] = mapped_column(String(120), index=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    current_period_end: Mapped[datetime | None]
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete=CASCADE), primary_key=True)
    period: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM, UTC
    metric: Mapped[str] = mapped_column(String(40), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class ProviderCall(IdMixin, Base):
    """AI and data-provider usage. No prompts, documents or personal data are stored here."""

    __tablename__ = "provider_calls"
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    provider: Mapped[str] = mapped_column(String(40), index=True)
    operation: Mapped[str] = mapped_column(String(60))
    ok: Mapped[bool]
    error: Mapped[str | None] = mapped_column(String(200))
    model: Mapped[str | None] = mapped_column(String(80))
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int] = mapped_column(default=0)


class SecurityEvent(IdMixin, Base):
    __tablename__ = "security_events"
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(10))
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)


class ErrorEvent(IdMixin, Base):
    __tablename__ = "error_events"
    request_id: Mapped[str | None] = mapped_column(String(40))
    location: Mapped[str] = mapped_column(String(200))
    error_type: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(500))


class FeatureFlag(Base):
    __tablename__ = "feature_flags"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    enabled: Mapped[bool]
    description: Mapped[str] = mapped_column(String(300), default="")


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict[str, Any]]


class StripeEvent(Base):
    __tablename__ = "stripe_events"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Job(IdMixin, Base):
    """Transactional job queue: enqueued in the same commit as the change that needs it."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_ready", "run_at", postgresql_where=text("status = 'queued'")),)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    run_at: Mapped[datetime] = mapped_column(default=utcnow)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=5)
    locked_at: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(String(300))
    dedupe_key: Mapped[str | None] = mapped_column(String(120), unique=True)
