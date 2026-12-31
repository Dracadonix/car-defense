"""Charge classification.

A label alone never proves wrongdoing: each result says what kind of charge it usually is,
how sure the match is, and what to ask.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from ..models.enums import ChargeClass as C
from .state_rules import check_doc_fee


@dataclass(frozen=True)
class FeeRule:
    code: str
    pattern: str
    charge_class: C
    name: str
    explanation: str
    question: str
    removable: bool = False


# Order matters: specific products come before generic words such as "protection" or "fee".
RULES: tuple[FeeRule, ...] = (
    FeeRule("vin_etch", r"\b(vin|window)\s*-?\s*etch(ing)?\b|\betch\b", C.optional_product, "VIN etching", "Etches the VIN on the glass. It is a dealer product, not a legal requirement, and inexpensive kits exist.", "Please remove VIN etching or show me the rule that requires it.", True),
    FeeRule("nitrogen", r"\bnitrogen\b|\bnitro\s*(fill|tires?)\b", C.optional_product, "Nitrogen tire fill", "Ordinary air is already about 78% nitrogen, so the benefit is small for normal driving.", "Please remove the nitrogen package.", True),
    FeeRule("paint_protection", r"\b(paint|ceramic|clear\s*coat|exterior)\s*(protection|sealant|coating|shield|film)\b|\bppf\b", C.optional_product, "Paint protection", "An appearance product sold by the dealer. Quality and price vary widely.", "Is this already on the car? If not, please remove it. If so, please remove the charge.", True),
    FeeRule("fabric_protection", r"\b(fabric|interior|leather|upholstery|scotch\s*gard)\s*(protection|protectant|guard|sealant|shield|treatment)?\b(?=.*(protect|guard|seal|shield|treat)|$)", C.optional_product, "Fabric or interior protection", "An interior treatment sold by the dealer.", "Please remove the interior protection.", True),
    FeeRule("theft_recovery", r"\b(lo\s*jack|theft|anti-?theft|gps\s*track\w*|recovery\s*(system|device|service)|karr|swat\s*security)\b", C.optional_product, "Theft-recovery product", "A tracking or alarm product that may carry a subscription.", "Please remove the theft-recovery product, or confirm in writing that it is free and has no subscription.", True),
    FeeRule("gap", r"\bg\.?a\.?p\.?\b(?!\s*year)|\bguaranteed asset\b", C.optional_product, "GAP coverage", "Covers the gap between the loan balance and the insurer's payout. It can be useful with a small down payment, and insurers and credit unions often sell it for less.", "Please quote GAP separately so I can compare it.", True),
    FeeRule("service_contract", r"\b(extended|service)\s*(warranty|contract|agreement|plan)\b|\bvsc\b|\bmaintenance\s*(plan|package|contract)\b|\bextended\s*protection\b", C.optional_product, "Service contract or extended warranty", "An optional contract, separate from the manufacturer's warranty. It is usually negotiable and can be bought later.", "Please remove the service contract and send its full terms and price separately.", True),
    FeeRule("tire_wheel", r"\b(tire\s*(and|&|/)\s*wheel|wheel\s*lock|key\s*(replacement|protection)|dent\s*(protection|repair)|windshield\s*protection|road\s*hazard)\b", C.optional_product, "Ancillary protection product", "An optional finance-office product.", "Please remove this optional product.", True),
    FeeRule("credit_insurance", r"\bcredit\s*(life|disability|insurance)\b|\bdebt\s*cancel", C.optional_product, "Credit insurance", "Optional insurance that repays the loan in certain events.", "Please remove credit insurance.", True),
    FeeRule("market_adjustment", r"\b(market\s*adjust\w*|adjusted\s*market|additional\s*dealer\s*mark\s*-?up|\badm\b|market\s*value\s*adj\w*|dealer\s*mark\s*-?up)\b", C.dealer_imposed, "Dealer market adjustment", "A markup the dealer adds above the sticker price. No law or manufacturer requires it.", "What would your price be without the market adjustment?", True),
    FeeRule("accessory_package", r"\b(protection|appearance|dealer|value|security|pro|lifetime|platinum|gold)\s*(package|pkg|pack|bundle)\b|\bdealer[- ]*installed\b|\baccessor(y|ies)\b|\baddendum\b|\bpin\s*strip\w*|\bmud\s*(flaps|guards)\b|\bwindow\s*tint\w*|\bdoor\s*edge\b", C.negotiable_product, "Dealer-installed package or accessory", "Added by the dealership rather than the factory. You may be able to have it removed or not pay for it.", "Please itemize this package and quote the car without it.", True),
    FeeRule("doc_fee", r"\bdoc(ument(ation|ary)?)?\.?\s*(fee|prep\w*|processing|service|charge)\b|\bprocessing\s*fee\b|\bconveyance\b|\bdealer\s*(service|handling)\s*fee\b|\badministrat\w*\s*fee\b", C.dealer_imposed, "Documentation fee", "The dealer's charge for paperwork. Some states cap it. Dealers often will not remove it, but can lower the price to offset it.", "Can you reduce the vehicle price to offset the documentation fee?"),
    FeeRule("destination", r"\b(destination|freight)\b", C.manufacturer_required, "Destination charge", "Set by the manufacturer and normally already part of the MSRP on the window sticker. It should not be charged twice.", "Please confirm that destination is not added on top of an MSRP that already includes it."),
    FeeRule("delivery", r"\bdeliver\w*\b|\btransport\w*\b|\bshipping\b", C.dealer_imposed, "Dealer delivery charge", "A dealer charge for moving the car, separate from the factory destination charge.", "What does this delivery charge cover, and is it in addition to destination?", True),
    FeeRule("prep", r"\b(dealer|vehicle|pre-?\s*delivery)\s*(prep\w*|inspection)\b|\bpdi\b|\brecondition\w*\b|\bcertification\s*fee\b|\bdetail(ing)?\s*fee\b", C.dealer_imposed, "Preparation or reconditioning fee", "Preparing a car for sale is normally a dealer's own cost. Manufacturers usually pay for new-car preparation.", "Please remove the preparation charge.", True),
    FeeRule("advertising", r"\b(advertis\w*|marketing|dealer\s*association|floor\s*plan)\b", C.dealer_imposed, "Advertising or overhead fee", "Passes a dealer's operating cost to you.", "Please remove the advertising charge or show it on the manufacturer's invoice.", True),
    FeeRule("electronic_filing", r"\b(electronic|e-?)\s*(filing|registration|title|vehicle)\b|\bevr\b|\bero?t\b", C.dealer_imposed, "Electronic filing charge", "Usually a dealer or vendor charge for submitting registration online. Rules differ by state.", "Is this charge optional, and does the state or the dealership receive it?"),
    FeeRule("sales_tax", r"\b(sales|use|excise|state|county|city|local|highway\s*use|titling)\s*(and\s*use\s*)?tax(es)?\b|\btavt\b|\btax(es)?\b", C.legally_required, "Sales or excise tax", "Set by state and local law. Check the rate and the amount it is applied to.", "Which rate and taxable amount did you use?"),
    FeeRule("registration", r"\b(registration|license\s*plates?|plates?|tags?|title\s*(fee|transfer|application)?|titling|dmv|bmv|license\s*fee|lien\s*(fee|filing|recording))\b", C.legally_required, "Title, registration or plate fee", "Paid to the state. The dealer should charge only the actual amount.", "Please show the state's fee for each item."),
    FeeRule("government", r"\b(tire\s*(fee|recycling|disposal|tax)|battery\s*fee|smog|emissions?|inspection\s*(fee|sticker)?|lemon\s*law|environmental\s*fee|luxury\s*tax|gas\s*guzzler)\b", C.legally_required, "Government or environmental fee", "Often set by the state, and usually small. Dealers sometimes use similar names for their own fees.", "Which agency receives this fee?"),
    FeeRule("acquisition", r"\bacquisition\s*fee\b|\bbank\s*fee\b", C.dealer_imposed, "Lease acquisition fee", "Charged by the leasing company. Some dealers mark it up.", "What is the leasing company's own acquisition fee?"),
    FeeRule("disposition", r"\bdisposition\s*fee\b", C.dealer_imposed, "Lease disposition fee", "Charged when you return a leased car, unless waived.", "Is the disposition fee waived if I lease or buy again?"),
    FeeRule("rebate", r"\b(rebate|incentive|customer\s*cash|bonus\s*cash|discount)\b", C.negotiable_product, "Rebate or discount", "Lowers the price. Check the conditions, such as financing with the dealer or trading in a car.", "Do I qualify for this, and does it depend on financing or a trade-in?"),
)
_COMPILED = [(re.compile(r.pattern, re.I), r) for r in RULES]


def match_rule(label: str) -> FeeRule | None:
    for pattern, rule in _COMPILED:
        if pattern.search(label):
            return rule
    return None


def classify_charge(label: str, amount: Decimal | None = None, state: str | None = None) -> dict[str, Any]:
    rule = match_rule(label)
    if rule is None:
        return {
            "code": "unrecognized",
            "name": label,
            "charge_class": C.unverified.value,
            "confidence": "low",
            "explanation": "We do not recognize this charge, so treat it as unverified, not as improper.",
            "question": f'What is "{label}" for, and is it required by law, by the manufacturer or by the dealership?',
            "removable": False,
        }
    result: dict[str, Any] = {
        "code": rule.code,
        "name": rule.name,
        "charge_class": rule.charge_class.value,
        "confidence": "high" if rule.code not in {"government", "electronic_filing", "accessory_package"} else "medium",
        "explanation": rule.explanation,
        "question": rule.question,
        "removable": rule.removable,
    }
    if rule.code == "doc_fee" and amount is not None:
        result["state_check"] = check_doc_fee(state, amount)
    return result
