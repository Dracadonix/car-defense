"""Detects questionable patterns in dealer messages, quotes and documents.

Rules only. Every finding carries the exact text that triggered it, and wording stays neutral:
a pattern is a reason to ask, not proof of misconduct.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from ..models.enums import ChargeClass
from .fees import classify_charge
from .money import D, usd

Finding = dict[str, Any]
_SENTENCE_END = re.compile(r"[.?!](?=\s)|\n")

_TEXT_RULES: tuple[tuple[str, str, str, str, str], ...] = (
    ("payment_focus", "medium", "Steering toward a monthly payment", r"(what|how much)[^.?!\n]{0,40}(monthly|per month|a month|payment)[^.?!\n]{0,40}\?|(get|keep|put) you (at|in|into|under)[^.?!\n]{0,40}(month|payment)|payments? (as low as|starting at|of only)|\$\s?\d[\d,]*\s*(/|per|a)\s*mo(nth)?\b", "A monthly payment can be lowered by stretching the loan, which hides the total cost. Ask for the out-the-door price and discuss financing separately."),
    ("written_quote_refusal", "high", "Avoiding a written price", r"(can(?:'|no)?t|unable to|don'?t|do not|won'?t|not able to|not allowed to)[^.?!\n]{0,60}(price|quote|numbers?|figures?|otd|out[- ]the[- ]door)[^.?!\n]{0,40}(email|text|phone|online|writing|over)|(come|stop) (in|by|on down)[^.?!\n]{0,60}(price|numbers?|quote|deal|figures?)|(price|numbers?|quote)[^.?!\n]{0,60}(in person|when you (come|arrive|get here))", "Without a written itemized price you cannot compare offers. Ask again for an itemized out-the-door quote by email."),
    ("mandatory_addon_claim", "high", "Add-ons described as required", r"(mandatory|required|can(?:'|no)?t (be )?remove|come(s)? (standard )?(on|with) (all|every)|already installed|non-?negotiable|not optional)[^.?!\n]{0,100}|[^.?!\n]{0,80}(package|protection|etch\w*|nitrogen|accessor\w+|add-?ons?)[^.?!\n]{0,40}(mandatory|required|can(?:'|no)?t be removed|on all (of )?our)", "Dealer-installed products are usually the dealer's choice, not a legal requirement. Ask for the rule that requires them, or for a price without them."),
    ("financing_condition", "medium", "Price depends on financing", r"(price|discount|rebate|offer|deal)[^.?!\n]{0,80}(require\w*|only (if|when|with)|must|contingent|conditional|subject to|when you|if you)[^.?!\n]{0,40}(financ\w+|ncc|captive|our lender|approved credit)|must finance", "The price applies only if you use the dealer's financing. Compare the total cost with outside financing."),
    ("pressure", "low", "Time pressure", r"(today only|expires? (today|tonight)|won'?t last|another (buyer|customer|couple)[^.?!\n]{0,40}(interested|looking|coming)|someone else[^.?!\n]{0,40}(looking|coming|interested)|this price is only good|right now only|last one)", "Urgency can be real, but it is also a common tactic. A genuine offer can be put in writing with an expiry date."),
    ("deposit_request", "medium", "Deposit requested", r"(refundable |non-?refundable )?(deposit|hold fee)[^.?!\n]{0,60}(to hold|required|secure|credit card|reserve|lock)|put down a deposit", "Do not pay a deposit without written terms that say when it is refunded. DealerDefense never agrees to one for you."),
    ("sensitive_info_request", "high", "Asks for sensitive information", r"\b(ssn|social security|date of birth|credit (app|application)|bank(ing)? (account|info\w*|statement)|routing number|driver'?s licen[cs]e)\b", "None of this is needed to quote a price. Share it only once you have chosen to apply for credit, and through a secure channel."),
    ("trade_unclear", "medium", "Trade-in value not separated", r"(trade[- ]?in|your trade)[^.?!\n]{0,80}(included|factored|worked into|already in|part of the (deal|price))", "Ask for the vehicle price and the trade-in allowance as two separate figures."),
    ("spot_delivery", "medium", "Financing not final", r"(subject to (financ\w+|credit|lender) approval|conditional (sale|delivery)|spot delivery|bailment|pending (bank|lender|funding))", "If financing is not final, the dealer may ask you to return the car or sign new terms. Ask for final approval before you take it home."),
)
_COMPILED = [(code, sev, title, re.compile(p, re.I), text) for code, sev, title, p, text in _TEXT_RULES]


def finding(code: str, severity: str, title: str, explanation: str, evidence: list[dict[str, Any]], **extra: Any) -> Finding:
    return {"code": code, "severity": severity, "title": title, "explanation": explanation, "evidence": evidence, **extra}


def scan_text(text: str, *, page: int | None = None) -> list[Finding]:
    found = []
    for code, severity, title, pattern, explanation in _COMPILED:
        if m := pattern.search(text):
            starts = [b.end() for b in _SENTENCE_END.finditer(text, 0, m.start() + 1) if b.end() <= m.start()]
            after = _SENTENCE_END.search(text, max(m.end() - 1, m.start()))
            quote = " ".join(text[starts[-1] if starts else 0 : after.end() if after else len(text)].split())[:300]
            found.append(finding(code, severity, title, explanation, [{"quote": quote, "page": page}]))
    return found


def scan_charges(items: Iterable[dict[str, Any]], state: str | None = None) -> list[Finding]:
    """items: {label, amount, page?, section?}. Returns findings for charges worth a question."""
    out: list[Finding] = []
    by_code: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        amount = D(item.get("amount"))
        c = classify_charge(item["label"], amount, state)
        evidence = [{"quote": f"{item['label']}: {usd(amount)}", "page": item.get("page"), "section": item.get("section")}]
        base = {"charge_class": c["charge_class"], "impact": amount, "question": c["question"]}
        if amount <= 0:
            continue
        by_code.setdefault(c["code"], []).append({**item, "evidence": evidence[0]})
        if c["code"] == "doc_fee":
            check = c["state_check"]
            if check["status"] in ("over_cap", "uncertain"):
                sev = "high" if check["status"] == "over_cap" else "info"
                out.append(finding("doc_fee", sev, "Documentation fee needs a check", check["text"], evidence, **{**base, "impact": check.get("over_by", amount)}, uncertain=check["status"] == "uncertain"))
        elif c["charge_class"] in (ChargeClass.optional_product, ChargeClass.negotiable_product) and c["code"] != "rebate":
            out.append(finding("optional_charge", "medium", f"Optional: {c['name']}", c["explanation"], evidence, **base))
        elif c["code"] in ("market_adjustment", "prep", "advertising", "delivery"):
            out.append(finding("dealer_charge", "medium", f"Dealer charge: {c['name']}", c["explanation"], evidence, **base))
        elif c["charge_class"] == ChargeClass.unverified:
            out.append(finding("unverified_charge", "low", f"Unverified charge: {item['label']}", c["explanation"], evidence, **base, uncertain=True))
    for code, group in by_code.items():
        if code in ("unrecognized", "accessory_package", "registration", "government", "sales_tax", "tire_wheel"):
            # Several different items legitimately share these codes, so only equal amounts and labels count.
            seen: dict[tuple[str, Decimal], dict[str, Any]] = {}
            pairs = []
            for g in group:
                key = (g["label"].strip().lower(), D(g["amount"]))
                if key in seen:
                    pairs = [seen[key], g]
                seen[key] = g
            group = pairs
        if len(group) > 1:
            extra = sum((D(g["amount"]) for g in group[1:]), Decimal(0))
            out.append(finding("duplicate_charge", "high", "Possible duplicate charge", "The same kind of charge appears more than once. Ask the dealer to explain or remove one.", [g["evidence"] for g in group], impact=extra))
    return out


def compare_prices(advertised: Decimal | None, quoted: Decimal | None) -> list[Finding]:
    if advertised is None or quoted is None or quoted <= advertised:
        return []
    diff = quoted - advertised
    return [
        finding(
            "price_mismatch", "high", "Quoted price is higher than advertised",
            f"The vehicle price is {usd(diff)} above the advertised price. Ask the dealer to honor the advertisement or explain the conditions.",
            [{"quote": f"Advertised: {usd(advertised)}"}, {"quote": f"Quoted vehicle price: {usd(quoted)}"}], impact=diff,
        )
    ]


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def ordered(findings: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in sorted(findings, key=lambda f: SEVERITY_ORDER.get(f["severity"], 9)):
        key = (f["code"], f["title"], str(f["evidence"]))
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out
