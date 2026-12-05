"""Gestión documental: metadatos, archivos, versiones y validación."""
from __future__ import annotations

import hashlib
import shutil
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.config import settings
from app.core.constants import DOCUMENT_TYPES
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import Document, DocumentHistory, Plot, Producer, User
from app.schemas import DocumentCreate, DocumentOut, DocumentUpdate, Message, Page
from app.services.audit import log_event
from app.services.traceability import recalc_plot

router = APIRouter(prefix="/documents", tags=["Documentos"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".xlsx"}
MAX_FILE_BYTES = 10 * 1024 * 1024


def _decorate(db: Session, documents: list[Document]) -> list[DocumentOut]:
    if not documents:
        return []
    plot_ids = {d.plot_id for d in documents if d.plot_id}
    codes = (
        {p.id: p.code for p in db.execute(select(Plot).where(Plot.id.in_(plot_ids))).scalars()}
        if plot_ids
        else {}
    )
    out = []
    for document in documents:
        payload = DocumentOut.model_validate(document)
        payload.plot_code = codes.get(document.plot_id) if document.plot_id else None
        out.append(payload)
    return out


@router.get("/catalog", summary="Catálogo de tipos documentales")
def document_catalog(user: User = Depends(require("documents:read"))):
    return [
        {"code": code, "label": label, "required": code in {"origen", "propiedad"}}
        for code, label in DOCUMENT_TYPES.items()
    ]


@router.get("", response_model=Page[DocumentOut], summary="Listar documentos")
def list_documents(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    plot_id: int | None = None,
    producer_id: int | None = None,
    doc_type: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    q: str | None = Query(None),
    expiring: bool = Query(False, description="Solo documentos que vencen en 60 días"),
    user: User = Depends(require("documents:read")),
):
    stmt = select(Document)
    if plot_id:
        stmt = stmt.where(Document.plot_id == plot_id)
    if producer_id:
        stmt = stmt.where(Document.producer_id == producer_id)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(or_(Document.title.ilike(pattern), Document.notes.ilike(pattern)))
    if expiring:
        stmt = stmt.where(Document.expiry_date.is_not(None), Document.expiry_date <= date.today().replace(year=date.today().year + 1))
    stmt = stmt.order_by(Document.id.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED, summary="Registrar documento")
def create_document(
    payload: DocumentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("documents:write")),
):
    if payload.doc_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail="Tipo documental no reconocido")
    if payload.plot_id:
        get_or_404(db, Plot, payload.plot_id, "Lote")
    if payload.producer_id:
        get_or_404(db, Producer, payload.producer_id, "Productor")
    document = Document(**payload.model_dump(), uploaded_by=current.id, version=1)
    db.add(document)
    db.flush()
    db.add(
        DocumentHistory(
            document_id=document.id, version=1, status=document.status,
            changed_by=current.id, note="Registro inicial",
        )
    )
    if payload.plot_id:
        recalc_plot(db, get_or_404(db, Plot, payload.plot_id, "Lote"))
    db.commit()
    db.refresh(document)
    log_event(
        db, user=current, module="documentos", action="registro de documento",
        operation_type="creacion", entity="documents", entity_id=document.id,
        ip_address=client_ip(request), detail=document.title, commit=True,
    )
    return _decorate(db, [document])[0]


@router.patch("/{document_id}", response_model=DocumentOut, summary="Actualizar o validar documento")
def update_document(
    document_id: int,
    payload: DocumentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("documents:write")),
):
    document = get_or_404(db, Document, document_id, "Documento")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(document, key, value)
    if "status" in data:
        document.version += 1
        db.add(
            DocumentHistory(
                document_id=document.id, version=document.version, status=document.status,
                changed_by=current.id, note=f"Cambio de estado a {document.status}",
            )
        )
    if document.plot_id:
        recalc_plot(db, get_or_404(db, Plot, document.plot_id, "Lote"))
    db.commit()
    db.refresh(document)
    log_event(
        db, user=current, module="documentos", action="modificación de documento",
        operation_type="modificacion", entity="documents", entity_id=document.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return _decorate(db, [document])[0]


@router.post("/{document_id}/file", response_model=DocumentOut, summary="Adjuntar archivo de evidencia")
def upload_file(
    document_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current: User = Depends(require("documents:write")),
):
    document = get_or_404(db, Document, document_id, "Documento")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Formato no permitido. Use: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    target = settings.uploads_dir / f"{uuid.uuid4().hex}{suffix}"
    digest = hashlib.sha256()
    size = 0
    with open(target, "wb") as buffer:
        while chunk := file.file.read(1024 * 256):
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                buffer.close()
                target.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="El archivo supera 10 MB")
            digest.update(chunk)
            buffer.write(chunk)
    document.file_path = str(target.relative_to(settings.static_dir.parent))
    document.file_sha256 = digest.hexdigest()
    document.version += 1
    db.add(
        DocumentHistory(
            document_id=document.id, version=document.version, status=document.status,
            changed_by=current.id, note=f"Archivo adjuntado: {file.filename}",
        )
    )
    db.commit()
    db.refresh(document)
    log_event(
        db, user=current, module="documentos", action="carga de archivo de evidencia",
        operation_type="modificacion", entity="documents", entity_id=document.id,
        ip_address=client_ip(request),
        detail=f"{file.filename} · {size} bytes · sha256={document.file_sha256[:16]}…", commit=True,
    )
    return _decorate(db, [document])[0]


@router.get("/{document_id}/download", summary="Descargar archivo de evidencia")
def download_file(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("documents:read")),
):
    document = get_or_404(db, Document, document_id, "Documento")
    if not document.file_path:
        raise HTTPException(status_code=404, detail="El documento no tiene archivo adjunto")
    path = Path(document.file_path)
    if not path.is_absolute():
        path = settings.static_dir.parent / path
    if not path.exists():
        raise HTTPException(status_code=404, detail="El archivo ya no está disponible")
    return FileResponse(path, filename=f"{document.doc_type}-{document.id}{path.suffix}")


@router.get("/{document_id}/history", summary="Historial de versiones")
def document_history(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("documents:read")),
):
    get_or_404(db, Document, document_id, "Documento")
    rows = (
        db.execute(
            select(DocumentHistory)
            .where(DocumentHistory.document_id == document_id)
            .order_by(DocumentHistory.version)
        )
        .scalars()
        .all()
    )
    return [
        {
            "version": row.version,
            "status": row.status,
            "changed_at": row.changed_at.isoformat() if row.changed_at else None,
            "note": row.note,
        }
        for row in rows
    ]


@router.delete("/{document_id}", response_model=Message, summary="Eliminar documento")
def delete_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("documents:write")),
):
    document = get_or_404(db, Document, document_id, "Documento")
    if document.file_path:
        path = Path(document.file_path)
        if not path.is_absolute():
            path = settings.static_dir.parent / path
        if path.exists():
            path.unlink()
    plot_id = document.plot_id
    db.delete(document)
    db.flush()
    if plot_id:
        plot = db.get(Plot, plot_id)
        if plot:
            recalc_plot(db, plot)
    db.commit()
    log_event(
        db, user=current, module="documentos", action="eliminación de documento",
        operation_type="eliminacion", entity="documents", entity_id=document_id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(detail="Documento eliminado")
