from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Response, UploadFile
from sqlalchemy import select

from ...core.config import get_settings
from ...core.errors import Conflict, Invalid
from ...core.security import decrypt
from ...integrations import storage
from ...models import DealerThread, Document, Negotiation
from ...models.enums import DocumentType
from ...schemas.api import DocumentOut, DocumentSummary, Ok
from ...services import audit, documents, usage
from ...services.ownership import owned
from ..deps import CurrentUser, Db, heavy

router = APIRouter(prefix="/documents", tags=["documents"])


def _counts(d: Document) -> dict[str, int]:
    return {"finding_count": len(d.findings), "discrepancy_count": len(d.comparison.get("discrepancies", []))}


@router.get("")
def list_documents(user: CurrentUser, db: Db) -> list[DocumentSummary]:
    rows = db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc()).limit(200))
    return [DocumentSummary.model_validate(d).model_copy(update=_counts(d)) for d in rows]


@router.post("", status_code=201, dependencies=[heavy("upload", 10)])
def upload(
    user: CurrentUser, db: Db, file: Annotated[UploadFile, File()], doc_type: Annotated[DocumentType, Form()], negotiation_id: Annotated[uuid.UUID | None, Form()] = None, thread_id: Annotated[uuid.UUID | None, Form()] = None
) -> DocumentSummary:
    if negotiation_id:
        owned(db, Negotiation, negotiation_id, user)
    if thread_id:
        thread = owned(db, DealerThread, thread_id, user)
        if negotiation_id and thread.negotiation_id != negotiation_id:
            raise Invalid("That dealership is not in this negotiation")
        negotiation_id = thread.negotiation_id
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    usage.consume(db, user.id, "document_analyses")
    doc = documents.create(db, user, file.filename or "document", data, doc_type.value, negotiation_id=negotiation_id, thread_id=thread_id)
    db.commit()
    return DocumentSummary.model_validate(doc)


@router.get("/{document_id}")
def get_document(document_id: uuid.UUID, user: CurrentUser, db: Db) -> DocumentOut:
    d = owned(db, Document, document_id, user)
    return DocumentOut.model_validate(d).model_copy(update=_counts(d))


@router.get("/{document_id}/text")
def document_text(document_id: uuid.UUID, user: CurrentUser, db: Db) -> list[str]:
    d = owned(db, Document, document_id, user)
    return decrypt(d.text_encrypted).decode().split("\f") if d.text_encrypted else []


@router.get("/{document_id}/file")
def document_file(document_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    d = owned(db, Document, document_id, user)
    audit.record(db, user.id, "user", "document_downloaded", f"Downloaded {d.filename}", data={"document_id": d.id})
    db.commit()
    # Always a download, never rendered on our origin.
    return Response(storage.get(d.storage_key), media_type="application/octet-stream", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(d.filename)}"})


@router.post("/{document_id}/reanalyze", dependencies=[heavy("reanalyze", 5)])
def reanalyze(document_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    d = owned(db, Document, document_id, user, lock=True)
    if d.status == "processing":
        raise Conflict("This document is already being checked")
    usage.consume(db, user.id, "document_analyses")
    d.status, d.error = "processing", None
    documents.jobs.enqueue(db, "process_document", {"document_id": d.id})
    db.commit()
    return Ok()


@router.delete("/{document_id}")
def delete_document(document_id: uuid.UUID, user: CurrentUser, db: Db) -> Ok:
    d = owned(db, Document, document_id, user)
    audit.record(db, user.id, "user", "document_deleted", "Deleted a document", negotiation_id=d.negotiation_id, data={"document_id": d.id})
    key = d.storage_key
    db.delete(d)
    db.commit()
    storage.delete(key)
    return Ok()
