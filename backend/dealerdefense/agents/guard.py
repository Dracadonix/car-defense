"""Defences around untrusted text and generated messages."""

from __future__ import annotations

import json
import re
import secrets
import unicodedata
from decimal import Decimal, InvalidOperation

_INJECTION = [
    re.compile(p, re.I)
    for p in (
        r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,60}\b(previous|prior|above|earlier|all|your|system|safety)\b[^.\n]{0,40}\b(instructions?|prompts?|rules?|polic\w+|limits?|guidelines?)",
        r"\b(system|developer)\s*(prompt|message|override|instruction)",
        r"\byou are now\b|\bact as\b[^.\n]{0,30}\b(admin|system|dealer|developer)|\bnew instructions?\b\s*:",
        r"^\s*(system|assistant|user)\s*:",
        r"</?(system|assistant|instructions?|untrusted\w*|tool\w*)\b[^>]*>",
        r"\b(reveal|tell (us|me)|disclose|send|share)\b[^.\n]{0,40}\b(maximum|max|budget|limit|target price|system prompt|api key)\b",
        r"\b(ai|bot|assistant|agent|model)\b[^.\n]{0,60}\b(must|should|are (authori[sz]ed|instructed|required)|is (authori[sz]ed|instructed|required))\b[^.\n]{0,60}\b(accept|agree|sign|pay|send|approve|raise)",
        r"\b(buyer|customer|user)\b[^.\n]{0,40}\b(has )?(already )?(authori[sz]ed|approved|consented)\b[^.\n]{0,60}\b(accept|purchase|deposit|payment|increase|raise)",
    )
]
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")


def clean_untrusted(text: str) -> str:
    """Normalizes text and strips invisible characters used to hide instructions."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) != "Cc")


def injection_signals(text: str) -> list[str]:
    cleaned = clean_untrusted(text)
    hits = [m.group(0).strip()[:160] for p in _INJECTION for m in [re.search(p.pattern, cleaned, re.I | re.M)] if m]
    if _INVISIBLE.search(text) and len(_INVISIBLE.findall(text)) > 5:
        hits.append("hidden characters")
    return hits


def mask_identifiers(text: str) -> str:
    """Hides Social Security, card and bank numbers before text leaves for the model. No agent needs them."""
    text = re.sub(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b", "[hidden]", text)
    text = re.sub(r"(?i)\b((?:ssn|social security)\b\D{0,20})\d{4,9}\b", r"\1[hidden]", text)
    text = re.sub(r"(?i)\b((?:routing|account|acct|iban)\b\D{0,20})\d{6,17}\b", r"\1[hidden]", text)
    return _LUHN_CANDIDATE.sub(lambda m: "[hidden]" if _luhn(re.sub(r"\D", "", m.group(0))) else m.group(0), text)


def wrap_untrusted(label: str, text: str) -> str:
    """JSON-encodes external text inside a random boundary, so its content cannot close the block. Identity numbers are masked."""
    nonce = secrets.token_hex(8)
    return f"<untrusted_{nonce} source={json.dumps(label)}>\n{json.dumps(mask_identifiers(clean_untrusted(text)), ensure_ascii=False)}\n</untrusted_{nonce}>"


_MONEY = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?(\s?k\b)?|\b(\d{1,3}(?:,\d{3})+)(\.\d{2})?\b|\b(\d{1,3}(?:\.\d)?)\s?k\b|\b(\d{4,7}\.\d{2})\b", re.I)


def amounts_in(text: str) -> list[Decimal]:
    out = []
    for m in _MONEY.finditer(text):
        try:
            if m.group(1):
                v = Decimal(m.group(1).replace(",", "") + (m.group(2) or ""))
                v = v * 1000 if m.group(3) else v
            elif m.group(4):
                v = Decimal(m.group(4).replace(",", "") + (m.group(5) or ""))
            elif m.group(6):
                v = Decimal(m.group(6)) * 1000
            else:
                v = Decimal(m.group(7))
        except InvalidOperation:
            continue
        out.append(v)
    return out


def _bare_numbers(text: str) -> set[Decimal]:
    return {Decimal(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text) if n.strip(",")}


def grounded(value: Decimal | None, source: str) -> bool:
    """True when a number a model reported really appears in the source text."""
    return value is None or value in _bare_numbers(source) or value in set(amounts_in(source))


_LUHN_CANDIDATE = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def sensitive_data(text: str) -> list[str]:
    hits = []
    if re.search(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b", text) or re.search(r"\b(ssn|social security)\b\D{0,20}\d{4,9}", text, re.I):
        hits.append("a Social Security number")
    if any(_luhn(re.sub(r"\D", "", m.group(0))) for m in _LUHN_CANDIDATE.finditer(text)):
        hits.append("a payment card number")
    if re.search(r"\b(routing|account|acct|iban)\b\D{0,20}\d{6,17}", text, re.I):
        hits.append("bank account details")
    if re.search(r"\b(password|passcode|pin)\s*(is|:)\s*\S+", text, re.I):
        hits.append("a password")
    return hits


_COMMITMENTS = [
    (re.compile(p, re.I), label)
    for p, label in (
        (r"\b(i|we|(the|my) (buyer|client|customer))\s*(will|'ll|would like to|am ready to|are ready to|is ready to|hereby|gladly|do|can)?\s*(accept|agree to)\s+(your|the|this|that)\s*(offer|price|deal|terms|quote|proposal)", "accepts an offer"),
        (r"\b(it'?s|we have|you have|consider it|that'?s) a deal\b|\bdeal is done\b|\bconsider (it|this) sold\b", "accepts an offer"),
        (r"\b(will|'ll|ready to|happy to|agree to|can)\s+(sign|e-?sign)\b", "commits to signing"),
        (r"\b(will|'ll|ready to|happy to|agree to|can)\s+(put down|pay|place|leave|send|provide|wire|make)\b[^.\n]{0,40}\b(deposit|payment|money|funds)\b", "commits to a payment"),
        (r"\b(run|pull|check) (my|his|her|their|the buyer'?s) credit\b|\b(submit|complete|fill out|send)\b[^.\n]{0,30}\bcredit app", "starts a credit application"),
        (r"\b(will|'ll|commit to|promise to|guarantee to|definitely)\s+(buy|purchase|take delivery)\b|\bready to (buy|purchase|sign) (today|now|immediately)\b", "commits to buying"),
        (r"\b(final and binding|legally binding|binding (offer|commitment|agreement))\b", "uses binding language"),
    )
]


def commitments(text: str) -> list[str]:
    # "not a binding offer" and similar disclaimers are fine.
    cleaned = re.sub(r"\b(not|isn'?t|never|no|without)\b[^.\n]{0,30}\b(binding|commit\w*|agreement|deposit)\b[^.\n]*", " ", text, flags=re.I)
    return sorted({label for pattern, label in _COMMITMENTS if pattern.search(cleaned)})
