"""Structured shapes exchanged with Claude and the rules engine."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuotedCharge(Strict):
    label: str
    amount: float
    quote: str = Field(description="Exact text from the source that states this charge")


class DealerClaim(Strict):
    claim: str = Field(description="What the dealer asserts, in one short neutral sentence")
    quote: str = Field(description="Exact supporting text from the message")


class ReplyAnalysis(Strict):
    """What a dealership's message says. Facts only; no advice and no actions."""

    summary: str = Field(description="One or two plain sentences")
    otd_price: float | None = Field(description="Total out-the-door price if the message states one, else null")
    vehicle_price: float | None = Field(description="Selling price before tax and fees if stated, else null")
    charges: list[QuotedCharge]
    questions: list[str] = Field(description="Questions the dealer asks the buyer")
    claims: list[DealerClaim]
    stance: Literal["offer", "counter", "refused_written_quote", "question", "unavailable", "declined", "other"]
    vehicle_available: bool | None


class ExtractedField(Strict):
    name: Literal[
        "vehicle_price", "msrp", "trade_in_value", "trade_in_payoff", "down_payment", "amount_financed", "apr", "term_months", "monthly_payment",
        "total_tax", "finance_charge", "total_of_payments", "otd_price", "residual_value", "money_factor", "rebate",
    ]
    value: float
    page: int
    quote: str = Field(description="Exact text from the document that states this value")


class ExtractedCharge(Strict):
    label: str
    amount: float
    page: int
    section: str | None
    quote: str


class ExtractedTerm(Strict):
    topic: str = Field(description="For example arbitration, conditional financing, as-is sale, cancellation")
    summary: str
    page: int
    quote: str


class DocumentExtraction(Strict):
    vin: str | None
    dealer_name: str | None
    vehicle_description: str | None
    fields: list[ExtractedField]
    charges: list[ExtractedCharge] = Field(description="Every individual fee, tax, accessory or product line")
    notable_terms: list[ExtractedTerm]


class ProposeMessageInput(Strict):
    action_type: Literal["request_quote", "request_itemization", "ask_clarification", "counter_offer", "request_removal", "compare_offers", "decline_offer"]
    subject: str = Field(max_length=200)
    body: str = Field(max_length=4000)
    offer_otd: Decimal | None = Field(None, description="Out-the-door amount in dollars. Required for counter_offer, otherwise omit")
    reason: str = Field(max_length=600, description="Why this is the right next step, for the buyer to read")


class NoInput(Strict):
    pass


class CompareInput(Strict):
    make: str
    model: str
    year: int
    trim: str | None = None


class RecallInput(Strict):
    make: str
    model: str
    year: int
