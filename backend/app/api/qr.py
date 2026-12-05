"""Códigos QR verificables y consulta pública autorizada."""
from __future__ import annotations

import hashlib
import hmac
import io
from datetime import datetime, timezone

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import EVENT_TYPES, RISK_LEVEL_LABELS
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import Plot, User
from app.schemas import VerifyQRResponse
from app.services.audit import log_event
from app.services.risk_engine import latest_assessments

router = APIRouter(prefix="/qr", tags=["QR"])
public_router = APIRouter(prefix="/public", tags=["Verificación pública"])


def sign_token(token: str) -> str:
    """Firma corta del token para detectar alteración del contenido del QR."""
    return hmac.new(settings.secret_key.encode(), token.encode(), hashlib.sha256).hexdigest()[:32]


def build_payload(plot: Plot) -> dict:
    return {
        "v": 1,
        "t": plot.qr_token,
        "s": sign_token(plot.qr_token),
        "code": plot.code,
        "url": f"{settings.public_base_url}/verificar/{plot.qr_token}",
    }


def _trace(plot: Plot, db: Session) -> dict:
    unit = plot.farm_unit
    producer = unit.producer if unit else None
    risk = latest_assessments(db, [plot.id]).get(plot.id)
    events = sorted(plot.events, key=lambda e: e.event_date)
    # Protección de datos: solo información autorizada y sin datos personales
    # ni comerciales sensibles (cantidades, contrapartes, teléfonos, documentos).
    masked_producer = None
    if producer and producer.full_name:
        parts = producer.full_name.split()
        masked_producer = f"{parts[0]} {parts[1][0]}." if len(parts) > 1 else parts[0]
    return {
        "valid": True,
        "plot_code": plot.code,
        "product": f"{plot.crop}{' (' + plot.variety + ')' if plot.variety else ''}",
        "origin": {
            "department": unit.department if unit else None,
            "province": unit.province if unit else None,
            "district": unit.district if unit else None,
            "latitude": float(plot.latitude),
            "longitude": float(plot.longitude),
            "area_ha": float(plot.area_ha),
            "producer": masked_producer,
            "organization": producer.organization if producer else None,
            "harvest_year": plot.harvest_year,
        },
        "traceability_status": plot.traceability_status,
        "verification_status": plot.verification_status,
        "events": [
            {
                "event_type": event.event_type,
                "label": EVENT_TYPES.get(event.event_type, event.event_type),
                "date": event.event_date.isoformat(),
                "verified": event.is_verified,
                "location": event.location_name,
            }
            for event in events
        ],
        "documents": [
            {
                "doc_type": document.doc_type,
                "title": document.title,
                "status": document.status,
                "issued_date": document.issued_date.isoformat() if document.issued_date else None,
            }
            for document in plot.documents
            if document.status == "validado"
        ],
        "risk_level": risk.risk_level if risk else None,
        "risk_label": RISK_LEVEL_LABELS.get(risk.risk_level) if risk else None,
        "issued_at": plot.created_at,
        "integrity": "firma_hmac_verificada" if plot.qr_token else None,
        "message": (
            "Información autorizada para consulta pública. Los datos personales y comerciales "
            "se omiten por diseño. La consulta acredita el registro en la plataforma, no la "
            "veracidad del origen ni la ausencia de riesgo ambiental."
        ),
    }


@router.get("/plot/{plot_id}", summary="Imagen QR del lote", response_class=Response)
def qr_image(
    plot_id: int,
    size: int = Query(320, ge=120, le=1024),
    db: Session = Depends(get_db),
    user: User = Depends(require("qr:read")),
):
    plot = db.get(Plot, plot_id)
    if plot is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    payload = build_payload(plot)
    generator = qrcode.QRCode(version=None, box_size=10, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    generator.add_data(payload["url"])
    generator.make(fit=True)
    image = generator.make_image(fill_color="#1a3d2b", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Response(
        content=buffer.getvalue(),
        media_type="image/png",
        headers={"Content-Disposition": f"inline; filename=qr-{plot.code}.png", "Cache-Control": "no-store"},
    )


@router.get("/plot/{plot_id}/payload", summary="Contenido firmado del QR")
def qr_payload(
    plot_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("qr:read")),
):
    plot = db.get(Plot, plot_id)
    if plot is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    return build_payload(plot)


@public_router.get(
    "/verify/{token}",
    response_model=VerifyQRResponse,
    summary="Verificación pública de un código QR",
)
def verify_public(
    token: str,
    sig: str | None = Query(None, description="Firma incluida en el QR"),
    request: Request = None,
    db: Session = Depends(get_db),
):
    plot = db.execute(select(Plot).where(Plot.qr_token == token)).scalar_one_or_none()
    if plot is None:
        raise HTTPException(status_code=404, detail="Código no reconocido en la plataforma")
    if sig and not hmac.compare_digest(sig, sign_token(token)):
        log_event(
            db, module="verificación pública", action="verificación de QR con firma inválida",
            operation_type="consulta", entity="plots", entity_id=plot.id,
            ip_address=client_ip(request) if request else None, result="fallido",
            detail="Firma HMAC no coincide (posible alteración del código)", commit=True,
        )
        raise HTTPException(
            status_code=400,
            detail="La firma del código no coincide: el contenido pudo ser alterado",
        )
    result = _trace(plot, db)
    result["integrity"] = "firma_verificada" if sig else "sin_firma"
    log_event(
        db, module="verificación pública", action="consulta pública de trazabilidad por QR",
        operation_type="consulta", entity="plots", entity_id=plot.id,
        ip_address=client_ip(request) if request else None, result="exito", commit=True,
    )
    return result
