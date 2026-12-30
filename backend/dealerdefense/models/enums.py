from enum import StrEnum


class Role(StrEnum):
    user = "user"
    admin = "admin"


class Provenance(StrEnum):
    """How much a value can be trusted. Shown next to every vehicle fact."""

    verified = "verified"
    provider_reported = "provider_reported"
    dealer_advertised = "dealer_advertised"
    user_entered = "user_entered"
    ai_estimated = "ai_estimated"
    unknown = "unknown"


class NegotiationMode(StrEnum):
    observer = "observer"
    approval_required = "approval_required"
    bounded_autonomy = "bounded_autonomy"


class NegotiationStatus(StrEnum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"
    expired = "expired"


class ThreadStatus(StrEnum):
    not_contacted = "not_contacted"
    awaiting_dealer = "awaiting_dealer"
    awaiting_user = "awaiting_user"
    dealer_replied = "dealer_replied"
    offer_acceptable = "offer_acceptable"
    declined = "declined"
    closed = "closed"


class Channel(StrEnum):
    email = "email"
    manual = "manual"  # The user sends a prepared message themselves and records the reply.
    simulated = "simulated"  # Demonstration dealerships only.


class MessageStatus(StrEnum):
    draft = "draft"
    pending_approval = "pending_approval"
    approved = "approved"
    ready_to_send = "ready_to_send"  # Manual channel: waiting for the user to send it.
    queued = "queued"
    sent = "sent"
    failed = "failed"
    rejected = "rejected"
    received = "received"
    blocked = "blocked"


class ActionType(StrEnum):
    # May run without the user, inside the mandate.
    request_quote = "request_quote"
    request_itemization = "request_itemization"
    ask_clarification = "ask_clarification"
    counter_offer = "counter_offer"
    request_removal = "request_removal"
    compare_offers = "compare_offers"
    decline_offer = "decline_offer"
    # Never available to an agent.
    accept_agreement = "accept_agreement"
    sign_document = "sign_document"
    apply_credit = "apply_credit"
    submit_financing = "submit_financing"
    share_ssn = "share_ssn"
    share_banking = "share_banking"
    authorize_payment = "authorize_payment"
    agree_deposit = "agree_deposit"


class Decision(StrEnum):
    allow = "allow"
    require_approval = "require_approval"
    deny = "deny"


class ChargeClass(StrEnum):
    legally_required = "legally_required"
    manufacturer_required = "manufacturer_required"
    dealer_imposed = "dealer_imposed"
    optional_product = "optional_product"
    negotiable_product = "negotiable_product"
    unverified = "unverified"


class DocumentType(StrEnum):
    purchase_agreement = "purchase_agreement"
    buyers_order = "buyers_order"
    financing_disclosure = "financing_disclosure"
    lease_agreement = "lease_agreement"
    window_sticker = "window_sticker"
    dealer_quote = "dealer_quote"
    vehicle_listing = "vehicle_listing"
    trade_in_offer = "trade_in_offer"
    warranty = "warranty"
    email = "email"
    text_messages = "text_messages"
    other = "other"


class DocumentStatus(StrEnum):
    uploaded = "uploaded"
    processing = "processing"
    ready = "ready"
    failed = "failed"
    quarantined = "quarantined"
