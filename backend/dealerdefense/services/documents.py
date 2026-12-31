"""Upload validation, text extraction, auditing and comparison with the negotiated deal."""

from __future__ import annotations

import io
import logging
import os
import uuid
import zipfile
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pypdfium2 as pdfium
import pytesseract
from docx import Document as Docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image, ImageOps
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import guard
from ..agents.agents import audit_document
from ..agents.schemas import DocumentExtraction
from ..core.config import get_settings
from ..core.db import utcnow
from ..core.errors import Invalid
from ..core.security import encrypt
from ..integrations import storage
from ..models import DealerThread, Document, Negotiation, Quote, User
from . import audit, detection, jobs, usage
from .fees import classify_charge
from .finance import implied_apr, payment
from .money import D, cents, jsonable, usd
from .notify import notify

log = logging.getLogger(__name__)
# One thread per page is faster than several fighting for the same cores.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
Image.MAX_IMAGE_PIXELS = 50_000_000
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "TIFF": "image/tiff", "GIF": "image/gif"}
MAX_TEXT = 400_000


def sniff(data: bytes, filename: str) -> str:
    """Decides the type from content. The extension and the browser's claim are never trusted."""
    s = get_settings()
    if not data:
        raise Invalid("The file is empty")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise Invalid(f"The file is larger than {s.max_upload_mb} MB")
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = z.infolist()
                if len(infos) > 2000 or sum(i.file_size for i in infos) > 100 * 1024 * 1024:
                    raise Invalid("The document expands to an unsafe size")
                names = {i.filename for i in infos}
                if any(n.lower().endswith("vbaproject.bin") for n in names):
                    raise Invalid("Documents with macros are not accepted")
                if "word/document.xml" in names:
                    return DOCX_TYPE
        except zipfile.BadZipFile as exc:
            raise Invalid("The document is damaged") from exc
        raise Invalid("Only PDF, DOCX, TXT and image files are accepted")
    try:
        with Image.open(io.BytesIO(data)) as img:
            kind = IMAGE_TYPES.get(img.format or "")
            img.verify()
        if kind:
            return kind
    except Image.DecompressionBombError as exc:
        raise Invalid("The image is too large") from exc
    except Exception:  # noqa: BLE001, S110 - not an image; fall through to the text check
        pass
    if filename.lower().endswith((".txt", ".eml", ".text")) and b"\x00" not in data:
        try:
            data.decode("utf-8")
            return "text/plain"
        except UnicodeDecodeError:
            pass
    raise Invalid("Only PDF, DOCX, TXT and image files are accepted")


def _ocr(img: Image.Image) -> str:
    img = ImageOps.exif_transpose(img).convert("L")
    if img.width < 1200:
        img = img.resize((img.width * 2, img.height * 2))
    try:
        return pytesseract.image_to_string(img, config="--psm 6", timeout=60)
    except pytesseract.TesseractNotFoundError as exc:
        raise Invalid("Text recognition is not installed on this server, so scans and photos cannot be read") from exc
    except RuntimeError as exc:
        raise Invalid("Text recognition took too long on this file") from exc


def extract_pages(data: bytes, media_type: str) -> tuple[list[str], str]:
    limit = get_settings().max_document_pages
    if media_type == "text/plain":
        return [data.decode("utf-8", errors="replace")[:MAX_TEXT]], "text"
    if media_type == DOCX_TYPE:
        return [_docx_text(data)[:MAX_TEXT]], "docx"
    if media_type == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise Invalid("The PDF is password protected. Upload an unlocked copy.")
            count = len(reader.pages)
            if count > limit:
                raise Invalid(f"The PDF has {count} pages. The limit is {limit}.")
            pages = [(p.extract_text(extraction_mode="layout") or "") for p in reader.pages]
        except (PyPdfError, ValueError, KeyError, RecursionError) as exc:
            raise Invalid("The PDF could not be read") from exc
        method = "pdf_text"
        sparse = [i for i, t in enumerate(pages) if len(t.strip()) < 40]
        if sparse:
            pdf = pdfium.PdfDocument(data)
            try:
                for i in sparse:
                    page = pdf[i]
                    if page.get_width() * page.get_height() > 5_000_000:
                        raise Invalid("A page in the PDF is too large to read")
                    text = _ocr(page.render(scale=200 / 72).to_pil())
                    pages[i] = text if len(text.strip()) > len(pages[i].strip()) else pages[i]
            finally:
                pdf.close()
            method = "ocr" if len(sparse) == len(pages) else "pdf_text+ocr"
        return pages, method
    with Image.open(io.BytesIO(data)) as img:
        frames = []
        for i in range(min(getattr(img, "n_frames", 1), limit)):
            img.seek(i)
            frames.append(_ocr(img.copy()))
        return frames, "ocr"


def _docx_text(data: bytes) -> str:
    out = []
    for block in Docx(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Paragraph):
            out.append(block.text)
        elif isinstance(block, Table):
            for row in block.rows:
                cells: list[str] = []
                for c in row.cells:
                    if not cells or cells[-1] != c.text:
                        cells.append(c.text)
                out.append("  ".join(cells))
    return "\n".join(out)


def create(db: Session, user: User, filename: str, data: bytes, doc_type: str, *, negotiation_id: uuid.UUID | None, thread_id: uuid.UUID | None) -> Document:
    import hashlib

    media = sniff(data, filename)
    s = get_settings()
    try:
        scan_status, signature = storage.scan(data)
    except storage.ScanError as exc:
        audit.security_event(db, "malware_scan_unavailable", "warning", user_id=user.id)
        db.commit()
        raise Invalid("The file could not be checked for malware. Try again later.") from exc
    if scan_status == "infected":
        audit.security_event(db, "malware_blocked", "critical", user_id=user.id, signature=signature)
        db.commit()
        raise Invalid("The file was rejected because the malware scanner flagged it")
    if scan_status == "not_scanned" and s.require_malware_scan:
        raise Invalid("Malware scanning is required but not configured")
    safe = "".join(ch for ch in filename.replace("\\", "/").rsplit("/", 1)[-1] if ch.isprintable() and ch not in '<>:"|?*')[:200] or "document"
    key = storage.put(data)
    doc = Document(
        user_id=user.id, negotiation_id=negotiation_id, thread_id=thread_id, filename=safe, doc_type=doc_type, media_type=media, size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(), storage_key=key, scan_status=scan_status, status="processing",
        delete_after=utcnow() + timedelta(days=user.document_retention_days) if user.document_retention_days else None,
    )
    db.add(doc)
    db.flush()
    audit.record(db, user.id, "user", "document_uploaded", f"Uploaded {safe}", negotiation_id=negotiation_id, data={"document_id": str(doc.id), "type": doc_type, "scan": scan_status})
    jobs.enqueue(db, "process_document", {"document_id": doc.id}, dedupe_key=f"document:{doc.id}")
    return doc


@jobs.handler("process_document")
def process_document(db: Session, payload: dict[str, Any]) -> None:
    doc = db.get(Document, uuid.UUID(payload["document_id"]))
    if doc is None or doc.status == "ready":
        return
    try:
        pages, method = extract_pages(storage.get(doc.storage_key), doc.media_type)
        if not any(p.strip() for p in pages):
            raise Invalid("No readable text was found. Try a sharper photo or the original PDF.")
    except Exception as exc:  # noqa: BLE001 - parsers fail in many ways on hostile files, and the user needs an answer
        if not isinstance(exc, Invalid):
            log.warning("document could not be parsed", extra={"data": {"document": str(doc.id), "error": type(exc).__name__}})
        message = exc.message if isinstance(exc, Invalid) else "The file could not be read. It may be damaged."
        doc.status, doc.error = "failed", message[:300]
        notify(db, doc.user_id, "document_failed", f"Could not read {doc.filename}", message, f"/documents/{doc.id}", needs_action=True)
        return
    doc.page_count, doc.extraction_method = len(pages), method
    doc.text_encrypted = encrypt("\f".join(pages).encode())
    analyze(db, doc, pages)


def analyze(db: Session, doc: Document, pages: list[str]) -> None:
    user = db.get(User, doc.user_id)
    llm, note = usage.get_llm(db, doc.user_id)
    images = None
    if llm is not None and get_settings().ai_send_document_images and doc.media_type in ("image/png", "image/jpeg", "image/webp"):
        images = [(doc.media_type, storage.get(doc.storage_key))]
    ex, method, detail = audit_document(llm, pages, images)
    text = "\n".join(pages)
    if signals := guard.injection_signals(text):
        audit.security_event(db, "prompt_injection_suspected", "warning", user_id=doc.user_id, document_id=doc.id, count=len(signals))
    state = user.state if user else None
    charges = [{**c.model_dump(), "amount": D(c.amount), **{k: v for k, v in classify_charge(c.label, D(c.amount), state).items() if k != "name"}} for c in ex.charges]
    fields: dict[str, dict[str, Any]] = {f.name: {"value": D(f.value), "page": f.page, "quote": f.quote} for f in ex.fields}
    findings = detection.scan_charges(charges, state) + check_arithmetic(fields)
    if doc.doc_type in ("email", "text_messages", "dealer_quote", "other", "vehicle_listing"):
        for i, page in enumerate(pages, 1):
            findings += detection.scan_text(guard.clean_untrusted(page), page=i)
    if signals:
        findings.append(detection.finding("embedded_instructions", "high", "Text that addresses an AI assistant", "The document contains wording that looks like instructions to software. DealerDefense ignored it. Ask who added it and why.", [{"quote": q} for q in signals[:3]]))
    doc.extracted = jsonable(
        {"method": method, "note": detail or note, "vin": ex.vin, "dealer_name": ex.dealer_name, "vehicle_description": ex.vehicle_description, "fields": fields, "charges": charges, "notable_terms": [t.model_dump() for t in ex.notable_terms], "derived": derive(fields)}
    )
    doc.findings = jsonable(detection.ordered(findings))
    doc.comparison = jsonable(compare_with_deal(db, doc, ex))
    doc.status, doc.error = "ready", None
    high = sum(f["severity"] == "high" for f in doc.findings) + sum(d["impact"] is not None and D(d["impact"]) > 0 for d in doc.comparison.get("discrepancies", []))
    audit.record(db, doc.user_id, "agent:auditor", "audit_document", f"Checked {doc.filename}", negotiation_id=doc.negotiation_id, data={"document_id": str(doc.id), "engine": method, "findings": len(doc.findings), "discrepancies": len(doc.comparison.get("discrepancies", []))})
    notify(db, doc.user_id, "document_ready", f"{doc.filename} is checked", f"{high} items need your attention." if high else "No urgent items were found. Read the full document before you sign.", f"/documents/{doc.id}", needs_action=high > 0)


def derive(fields: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Totals the document may not print. Always labelled as calculated."""
    v = {k: f["value"] for k, f in fields.items()}
    out: dict[str, Any] = {}
    if "monthly_payment" in v and "term_months" in v:
        total = cents(v["monthly_payment"] * v["term_months"])
        out["total_of_payments"] = total
        out["total_contract_cost"] = total + v.get("down_payment", Decimal(0))
        if "amount_financed" in v:
            out["finance_charge"] = total - v["amount_financed"]
            out["implied_apr"] = implied_apr(v["amount_financed"], v["monthly_payment"], int(v["term_months"]))
    return out


def check_arithmetic(fields: dict[str, dict[str, Any]]) -> list[detection.Finding]:
    v = {k: f["value"] for k, f in fields.items()}
    out = []

    def ev(*names: str) -> list[dict[str, Any]]:
        return [{"quote": fields[n]["quote"], "page": fields[n]["page"]} for n in names if n in fields]

    if {"amount_financed", "apr", "term_months", "monthly_payment"} <= v.keys() and v["amount_financed"] > 0 and 1 <= v["term_months"] <= 120:
        expected = payment(v["amount_financed"], v["apr"], int(v["term_months"]))
        diff = v["monthly_payment"] - expected
        if abs(diff) > max(Decimal(2), expected * Decimal("0.005")):
            total = cents(diff * v["term_months"])
            out.append(detection.finding(
                "payment_mismatch", "high" if diff > 0 else "medium", "The payment does not match the loan terms",
                f"{usd(v['amount_financed'])} at {v['apr']}% for {int(v['term_months'])} months should be about {usd(expected)} a month. The document says {usd(v['monthly_payment'])}, a difference of {usd(abs(total))} over the loan. A first payment later than one month can explain a small gap. Ask for an explanation of the rest.",
                ev("amount_financed", "apr", "term_months", "monthly_payment"), impact=total if diff > 0 else None,
            ))
    if v.get("apr", Decimal(0)) >= 15:
        out.append(detection.finding("high_apr", "medium", "High interest rate", f"The APR is {v['apr']}%. Compare it with a quote from a bank or credit union before you sign.", ev("apr")))
    if v.get("term_months", Decimal(0)) > 72 and "apr" in v:
        out.append(detection.finding("long_term", "low", "Long loan term", f"The loan runs {int(v['term_months'])} months. Longer loans cost more interest and leave you owing more than the car is worth for longer.", ev("term_months")))
    if "trade_in_payoff" in v and "trade_in_value" in v and v["trade_in_payoff"] > v["trade_in_value"]:
        gap = v["trade_in_payoff"] - v["trade_in_value"]
        out.append(detection.finding("negative_equity", "medium", "Negative equity on the trade-in", f"You owe {usd(gap)} more than the trade-in allowance. Check whether that amount is added to the new loan.", ev("trade_in_value", "trade_in_payoff"), impact=gap))
    return out


_COMPARED = (
    ("vehicle_price", "Vehicle price", 1), ("otd_price", "Out-the-door price", 1), ("trade_in_value", "Trade-in value", -1), ("apr", "APR", 1), ("term_months", "Loan term", 1),
    ("down_payment", "Down payment", 1), ("monthly_payment", "Monthly payment", 1),
)


def negotiated_terms(db: Session, doc: Document) -> tuple[dict[str, Any], Quote | None]:
    stmt = select(Quote).where(Quote.user_id == doc.user_id, Quote.otd_price.is_not(None), Quote.document_id.is_distinct_from(doc.id)).order_by(Quote.created_at.desc())
    if doc.thread_id:
        stmt = stmt.where(Quote.thread_id == doc.thread_id)
    elif doc.negotiation_id:
        stmt = stmt.join(DealerThread, DealerThread.id == Quote.thread_id).where(DealerThread.negotiation_id == doc.negotiation_id, DealerThread.current_otd == Quote.otd_price).order_by(None).order_by(Quote.otd_price)
    else:
        return {}, None
    quote = db.scalars(stmt).first()
    neg = db.get(Negotiation, doc.negotiation_id) if doc.negotiation_id else None
    terms: dict[str, Any] = dict(neg.outcome.get("agreed_terms", {})) if neg else {}
    if quote:
        terms |= {k: v for k, v in {"vehicle_price": quote.vehicle_price, "otd_price": quote.otd_price, "trade_in_value": quote.trade_in_allowance}.items() if v is not None}
    return terms, quote


def compare_with_deal(db: Session, doc: Document, ex: DocumentExtraction) -> dict[str, Any]:
    if doc.doc_type not in ("purchase_agreement", "buyers_order", "financing_disclosure", "lease_agreement", "dealer_quote"):
        return {"status": "not_applicable", "discrepancies": []}
    terms, quote = negotiated_terms(db, doc)
    if not terms:
        return {"status": "no_reference", "discrepancies": [], "text": "Link this document to a negotiation with a written quote to compare them."}
    neg = db.get(Negotiation, doc.negotiation_id) if doc.negotiation_id else None
    return {**compare_terms(ex, terms, quote.line_items if quote else [], (neg.vehicle.get("vin") if neg else None)), "quote_id": str(quote.id) if quote else None, "reference_is_simulated": bool(quote and quote.is_simulated)}


def compare_terms(ex: DocumentExtraction, terms: dict[str, Any], quoted_items: list[dict[str, Any]], expected_vin: str | None) -> dict[str, Any]:
    fields = {f.name: f for f in ex.fields}
    out: list[dict[str, Any]] = []
    matched: list[str] = []
    for name, label, direction in _COMPARED:
        f, expected = fields.get(name), terms.get(name)  # type: ignore[call-overload]
        if f is None or expected is None:
            continue
        actual, expected = D(f.value), D(expected)
        diff = actual - expected
        if abs(diff) < (Decimal("0.01") if name == "apr" else Decimal(1)):
            matched.append(label)
            continue
        is_money = name not in ("apr", "term_months")
        shown = (usd(expected), usd(actual)) if is_money else (f"{expected.normalize():f}", f"{actual.normalize():f}")
        worse = diff * direction > 0
        impact = abs(diff) if is_money and name not in ("monthly_payment", "down_payment") else None
        out.append({
            "field": label, "expected": shown[0], "actual": shown[1], "impact": impact if worse else (-impact if impact else None), "worse_for_buyer": worse, "page": f.page, "section": None, "quote": f.quote,
            "explanation": f"The agreed {label.lower()} was {shown[0]}, and the document says {shown[1]}. " + ("Ask the dealer to correct it before you sign." if worse else "This is in your favor, but ask why it changed."),
        })
    known = {_key(i["label"], i.get("code")): D(i["amount"]) for i in quoted_items}
    if quoted_items:
        for c in ex.charges:
            cls = classify_charge(c.label)
            k, amount = _key(c.label, cls["code"]), D(c.amount)
            if k not in known:
                out.append({"field": c.label, "expected": "Not in the quote", "actual": usd(amount), "impact": amount, "worse_for_buyer": True, "page": c.page, "section": c.section, "quote": c.quote,
                            "explanation": f"{c.label} ({usd(amount)}) is not in the written quote. " + ("It is normally optional, so ask for it to be removed." if cls["removable"] else "Ask what it covers and why it was added.")})
            elif amount - known[k] >= 1:
                out.append({"field": c.label, "expected": usd(known[k]), "actual": usd(amount), "impact": amount - known[k], "worse_for_buyer": True, "page": c.page, "section": c.section, "quote": c.quote,
                            "explanation": f"{c.label} rose from {usd(known[k])} to {usd(amount)}."})
            else:
                matched.append(c.label)
    if ex.vin and expected_vin and ex.vin != expected_vin:
        out.append({"field": "VIN", "expected": expected_vin, "actual": ex.vin, "impact": None, "worse_for_buyer": True, "page": None, "section": None, "quote": ex.vin, "explanation": "The VIN in the document is not the car you negotiated. Do not sign until this is resolved."})
    # The OTD difference already contains the line-item differences, so it is the total when present.
    otd = next((d for d in out if d["field"] == "Out-the-door price"), None)
    total = otd["impact"] if otd else sum((d["impact"] for d in out if d["impact"]), Decimal(0))
    return {
        "status": "differences" if out else "matches" if matched else "nothing_comparable", "discrepancies": out, "matched": matched, "total_impact": total,
        "text": "This compares figures only. It is not legal advice and does not say whether the document is valid.",
    }


def _key(label: str, code: str | None) -> str:
    return code if code and code not in ("unrecognized", "accessory_package", "government", "tire_wheel") else " ".join(label.lower().split())


def delete(db: Session, doc: Document) -> None:
    storage.delete(doc.storage_key)
    db.delete(doc)


def purge_expired(db: Session) -> int:
    docs = list(db.scalars(select(Document).where(Document.delete_after <= utcnow())))
    for d in docs:
        delete(db, d)
    return len(docs)
