"""Deterministic counterparts of the Claude agents.

Used when Claude is not configured or fails, so every workflow still runs. Results are labelled "rules".
"""

from __future__ import annotations

import re
from decimal import Decimal

from ..services.fees import match_rule
from .schemas import (
    DealerClaim,
    DocumentExtraction,
    ExtractedCharge,
    ExtractedField,
    ExtractedTerm,
    QuotedCharge,
    ReplyAnalysis,
)

_AMOUNT = r"\$?\s?(-?\(?\d{1,3}(?:,\d{3})+(?:\.\d{2})?\)?|-?\(?\d+(?:\.\d{2})?\)?)"
_OTD = re.compile(r"(?:out[- ]the[- ]door|\bo\.?t\.?d\.?\b|total (?:cash )?(?:price|due|sale price|purchase price)|grand total|all[- ]in|drive[- ]?off total)[^\n$\d]{0,40}" + _AMOUNT + r"(\s?k\b)?", re.I)
_OTD_AFTER = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{2})?)(\s?k\b)?\s*(?:is\s*(?:the|our)\s*)?(?:total\s*)?(?:out[- ]the[- ]door|\botd\b|all[- ]in)", re.I)
_PRICE = re.compile(r"(?:selling price|sale price|vehicle price|cash price of vehicle|price of (?:the )?vehicle|our price|internet price|best price|dealer price)[^\n$\d]{0,30}" + _AMOUNT, re.I)
_LINE = re.compile(r"^\s*[-*•]?\s*(?P<label>[A-Za-z][^\n$:]{1,80}?)\s*[:.\-–—]*\s*\$\s?(?P<amount>\d[\d,]*(?:\.\d{1,2})?)\s*$", re.M)
_SUMMARY_LABEL = re.compile(r"\b(sub\s*total|total|price|balance|amount (financed|due)|payment|msrp|down|trade|payoff|residual|cap(italized)?\s*cost|finance charge|deposit|discount|value|rent charge)\b", re.I)


def _num(text: str, thousands: bool = False) -> Decimal | None:
    neg = text.strip().startswith(("(", "-"))
    cleaned = re.sub(r"[^\d.]", "", text)
    if not cleaned or cleaned == ".":
        return None
    v = Decimal(cleaned) * (1000 if thousands else 1)
    return -v if neg else v


def _line_of(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return " ".join(text[start : end if end != -1 else len(text)].split())[:300]


def _is_charge(label: str) -> bool:
    return match_rule(label) is not None or not _SUMMARY_LABEL.search(label)


def analyze_reply(text: str) -> ReplyAnalysis:
    otd = None
    if m := _OTD.search(text):
        otd = _num(m.group(1), bool(m.group(2)))
    elif m := _OTD_AFTER.search(text):
        otd = _num(m.group(1), bool(m.group(2)))
    price = _num(m.group(1)) if (m := _PRICE.search(text)) else None
    # Ignore stray small numbers such as "OTD in 2 days".
    otd = otd if otd and otd >= 500 else None
    price = price if price and price >= 500 else None
    charges = [
        QuotedCharge(label=m.group("label").strip(), amount=float(v), quote=_line_of(text, m.start("label")))
        for m in _LINE.finditer(text)
        if (v := _num(m.group("amount"))) and _is_charge(m.group("label"))
    ]
    questions = [q.strip()[:300] for q in re.findall(r"[^.?!\n]*\?", text) if len(q.strip()) > 5][:8]
    claims = [
        DealerClaim(claim=label, quote=_line_of(text, m.start()))
        for pattern, label in (
            (r"(mandatory|required|can(?:'|no)?t be removed|on all (?:of )?our)", "Says some charges cannot be removed"),
            (r"(lowest|best) (?:possible )?price|no room|rock bottom|firm price|price is firm|losing money", "Says the price cannot go lower"),
            (r"(today only|another (?:buyer|customer)|won'?t last)", "Says the offer or car may go soon"),
        )
        if (m := re.search(pattern, text, re.I))
    ]
    unavailable = bool(re.search(r"\b(already sold|has been sold|was sold|no longer available|sold (?:it|the|that) )", text, re.I))
    refused = bool(re.search(r"(can(?:'|no)?t|don'?t|do not|won'?t|unable to|not able to)[^.?!\n]{0,60}(quote|price|numbers)|(price|numbers|quote)[^.?!\n]{0,40}in person", text, re.I))
    if unavailable:
        stance, summary = "unavailable", "The dealer says the vehicle is no longer available."
    elif otd:
        stance, summary = "offer", f"The dealer quotes ${otd:,.0f} out the door."
    elif price:
        stance, summary = "offer", f"The dealer quotes a vehicle price of ${price:,.0f} without an out-the-door total."
    elif refused:
        stance, summary = "refused_written_quote", "The dealer does not give a written price."
    elif questions:
        stance, summary = "question", "The dealer asks a question and gives no price."
    else:
        stance, summary = "other", "The dealer's message contains no price."
    return ReplyAnalysis(
        summary=summary, otd_price=float(otd) if otd else None, vehicle_price=float(price) if price else None, charges=charges,
        questions=questions, claims=claims, stance=stance, vehicle_available=False if unavailable else None,  # type: ignore[arg-type]
    )


_FIELDS: tuple[tuple[str, str], ...] = (
    ("otd_price", r"(?:total )?out[- ]the[- ]door(?: price| total)?|\botd\b(?: price| total)?|total (?:cash )?(?:sale )?price(?: delivered)?|total purchase price|total due(?! at signing)|grand total|total cash price"),
    ("vehicle_price", r"(?:vehicle |cash |agreed )?selling price|sale price(?: of vehicle)?|cash price(?: of (?:the )?(?:motor )?vehicle)?|vehicle price|price of (?:the )?vehicle|agreed upon value"),
    ("msrp", r"\bmsrp\b|manufacturer'?s suggested retail(?: price)?|total vehicle price"),
    ("trade_in_payoff", r"(?:trade[- ]?in )?(?:loan )?pay-?off(?: amount)?|balance owed on trade"),
    ("trade_in_value", r"trade[- ]?in (?:allowance|value|amount)|gross trade[- ]?in|trade allowance"),
    ("down_payment", r"(?:cash )?down payment|cash down|customer cash"),
    ("amount_financed", r"(?:total )?amount financed"),
    ("finance_charge", r"finance charge"),
    ("total_of_payments", r"total of payments"),
    ("monthly_payment", r"(?:base |total )?monthly payment(?: amount)?|amount of (?:each )?payments?"),
    ("total_tax", r"(?:total |state |sales )*(?:sales |use )?tax(?:es)?(?: total)?"),
    ("residual_value", r"residual(?: value)?"),
    ("rebate", r"(?:manufacturer(?:'?s)? )?(?:rebate|customer cash|incentive)s?"),
)
_FIELD_RE = [(name, re.compile(rf"(?:^|\n|\s{{2,}}|\|)\s*(?:[-*•\d.()]+\s*)?(?:{p})\b[^\n$\d]{{0,60}}?\$?\s?(\(?-?\d{{1,3}}(?:,\d{{3}})+(?:\.\d{{2}})?\)?|\(?-?\d+\.\d{{2}}\)?|(?<=\$)\d+|(?<=\$ )\d+)", re.I)) for name, p in _FIELDS]
_APR = re.compile(r"(?:annual percentage rate|\bapr\b)[^\n\d%]{0,40}(\d{1,2}(?:\.\d{1,4})?)\s*%|(\d{1,2}(?:\.\d{1,4})?)\s*%\s*(?:annual percentage rate|apr)", re.I)
_TERM = re.compile(r"(?:term|number of payments|loan length)[^\n\d]{0,30}(\d{2,3})(?:\s*(?:months?|mos?\b|payments))?|\b(\d{2,3})\s*(?:months?|monthly payments)\b", re.I)
_MF = re.compile(r"money factor[^\n\d.]{0,20}(0?\.\d{4,7})", re.I)
_VIN = re.compile(r"\b(?=[A-HJ-NPR-Z0-9]*\d)[A-HJ-NPR-Z0-9]{17}\b")
_TERMS: tuple[tuple[str, str, str], ...] = (
    ("Conditional financing", r"(subject to|contingent (?:up)?on)[^.\n]{0,60}(financ\w+|credit approval|assignment|lender)|spot delivery|bailment", "The sale may depend on a lender's later approval."),
    ("Sold as is", r"\bas[- ]is\b", "The car may be sold without a dealer warranty."),
    ("Arbitration", r"\barbitrat\w+", "Disputes may go to arbitration instead of court."),
    ("Cancellation", r"\b(no cooling[- ]off|right to cancel|cancellation|non-?refundable)\b", "The document addresses cancelling or refunds."),
    ("Adjustable trade-in value", r"\b(re-?apprais\w+|trade[- ]?in[^.\n]{0,60}(adjust|change))", "The trade-in value may change before delivery."),
)


def extract_document(pages: list[str]) -> DocumentExtraction:
    fields: dict[str, ExtractedField] = {}
    charges: list[ExtractedCharge] = []
    terms: list[ExtractedTerm] = []
    vin = None
    for number, raw in enumerate(pages, 1):
        text = raw.replace("\u00a0", " ")
        for name, pattern in _FIELD_RE:
            if name in fields:
                continue
            if (m := pattern.search(text)) and (v := _num(m.group(1))) is not None:
                fields[name] = ExtractedField(name=name, value=abs(float(v)), page=number, quote=_line_of(text, m.start(1)))  # type: ignore[arg-type]
        for name, pattern in (("apr", _APR), ("term_months", _TERM), ("money_factor", _MF)):
            if name not in fields and (m := pattern.search(text)):
                value = float(next(g for g in m.groups() if g))
                if name != "term_months" or 6 <= value <= 120:
                    fields[name] = ExtractedField(name=name, value=value, page=number, quote=_line_of(text, m.start()))  # type: ignore[arg-type]
        section = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and stripped.isupper() and not re.search(r"\d", stripped) and len(stripped) < 60:
                section = stripped.title()
            m = re.match(r"^\s*[-*•]?\s*(?P<label>[A-Za-z][^$\n]{1,90}?)[\s.:_\-–—|]*\$?\s?(?P<amount>\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2}|(?<=\$)\d+|(?<=\$ )\d+)\s*$", line)
            if m and (v := _num(m.group("amount"))) and _is_charge(m.group("label")):
                label = m.group("label").strip(" .:-|")
                rule = match_rule(label)
                if rule and rule.code == "rebate":
                    continue
                charges.append(ExtractedCharge(label=label, amount=float(v), page=number, section=section, quote=" ".join(stripped.split())[:300]))
        for topic, term_pattern, summary in _TERMS:
            if not any(t.topic == topic for t in terms) and (m := re.search(term_pattern, text, re.I)):
                terms.append(ExtractedTerm(topic=topic, summary=summary, page=number, quote=_line_of(text, m.start())))
        if vin is None and (m := _VIN.search(text)):
            vin = m.group(0)
    return DocumentExtraction(vin=vin, dealer_name=None, vehicle_description=None, fields=list(fields.values()), charges=charges, notable_terms=terms)


