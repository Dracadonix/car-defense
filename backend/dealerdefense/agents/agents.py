"""Specialised agents.

| Agent      | Reads untrusted text | Tools                     | Can cause a message |
| analyst    | yes                  | none                      | no                  |
| auditor    | yes                  | none                      | no                  |
| researcher | no                   | read-only                 | no                  |
| negotiator | no (analysis only)   | read-only + propose       | only via the policy |
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from typing import Any

from .guard import grounded, wrap_untrusted
from .llm import LLM, LLMError, Tool
from .prompts import ANALYST, AUDITOR, NEGOTIATOR, RESEARCHER
from .rules import analyze_reply, extract_document
from .schemas import DocumentExtraction, NoInput, ProposeMessageInput, ReplyAnalysis


def analyze_dealer_message(llm: LLM | None, text: str) -> tuple[ReplyAnalysis, str, str | None]:
    """Returns (analysis, method, note). Falls back to rules when Claude is missing or fails."""
    if llm is None:
        return analyze_reply(text), "rules", None
    try:
        a = llm.structured("analyst", ANALYST, [{"type": "text", "text": wrap_untrusted("dealership message", text)}], ReplyAnalysis)
    except LLMError as exc:
        return analyze_reply(text), "rules", str(exc)
    dropped = 0
    updates: dict[str, Any] = {}
    for name in ("otd_price", "vehicle_price"):
        v = getattr(a, name)
        if v is not None and not _grounded(v, text):
            updates[name] = None
            dropped += 1
    charges = [c for c in a.charges if _grounded(c.amount, text)]
    dropped += len(a.charges) - len(charges)
    a = a.model_copy(update={**updates, "charges": charges, "claims": [c for c in a.claims if _quoted(c.quote, text)]})
    return a, "claude", f"{dropped} figures were ignored because they do not appear in the message." if dropped else None


def _grounded(value: float, text: str) -> bool:
    from decimal import Decimal

    return grounded(abs(Decimal(str(value))), text)


def _quoted(quote: str, text: str) -> bool:
    squash = lambda s: "".join(s.lower().split())  # noqa: E731
    return bool(quote.strip()) and squash(quote) in squash(text)


def audit_document(llm: LLM | None, pages: list[str], images: list[tuple[str, bytes]] | None = None) -> tuple[DocumentExtraction, str, str | None]:
    if llm is None:
        return extract_document(pages), "rules", None
    content: list[dict[str, Any]] = [
        {"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.standard_b64encode(data).decode()}} for mt, data in images or []
    ]
    content.append({"type": "text", "text": wrap_untrusted("uploaded document", json.dumps([{"page": i, "text": t} for i, t in enumerate(pages, 1)], ensure_ascii=False))})
    try:
        ex = llm.structured("auditor", AUDITOR, content, DocumentExtraction)
    except LLMError as exc:
        return extract_document(pages), "rules", str(exc)
    if images:
        return ex, "claude", "Read from the image, so figures could not be matched against extracted text. Check them against the original."

    def on_page(page: int, value: float) -> bool:
        return 1 <= page <= len(pages) and _grounded(value, pages[page - 1])

    fields = [f for f in ex.fields if on_page(f.page, f.value)]
    charges = [c for c in ex.charges if on_page(c.page, c.amount)]
    dropped = len(ex.fields) - len(fields) + len(ex.charges) - len(charges)
    terms = [t for t in ex.notable_terms if 1 <= t.page <= len(pages) and _quoted(t.quote, pages[t.page - 1])]
    ex = ex.model_copy(update={"fields": fields, "charges": charges, "notable_terms": terms})
    return ex, "claude", f"{dropped} figures were ignored because they do not appear on the page cited." if dropped else None


def run_negotiator(llm: LLM, state: Callable[[], str], offers: Callable[[], str], propose: Callable[[ProposeMessageInput], str]) -> str:
    calls = 0

    def limited(args: ProposeMessageInput) -> str:
        nonlocal calls
        calls += 1
        if calls > 2:
            return "No more proposals are allowed in this run. Finish now."
        return propose(args)

    tools = [
        Tool("get_negotiation_state", "Current state of this negotiation: the vehicle, the buyer's target, every offer so far, open questions and what the dealer claims. Call this first.", NoInput, lambda _: state()),
        Tool("list_competing_offers", "Real quotes on file from other dealerships for this purchase. An empty list means you may not mention competition.", NoInput, lambda _: offers()),
        Tool("propose_message", "Propose the next message to this dealership. The system checks it against the buyer's limits and either sends it, holds it for the buyer's approval, or denies it with reasons.", ProposeMessageInput, limited),
    ]
    return llm.run_tools("negotiator", NEGOTIATOR, "Prepare the next step for this dealership.", tools)


def run_researcher(llm: LLM, tools: list[Tool]) -> str:
    return llm.run_tools("researcher", RESEARCHER, "Prepare the briefing for this vehicle.", tools)
