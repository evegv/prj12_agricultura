"""Exportación de tablas individuales a Excel."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.services.audit import log_event
from app.services.exports import EXPORTABLE, export_catalog, export_tables

router = APIRouter(prefix="/exports", tags=["Exportación"])


@router.get("", summary="Conjuntos de datos exportables")
def catalog(user: User = Depends(require("exports:generate"))):
    return export_catalog()


@router.get("/{kind}", summary="Descargar una tabla en Excel")
def download_table(
    kind: str,
    request: Request,
    table: str | None = Query(None, description="Identificador de la tabla (T1, T2, …)"),
    department: str | None = None,
    crop: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    risk_level: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current: User = Depends(require("exports:generate")),
):
    if kind not in EXPORTABLE:
        raise HTTPException(
            status_code=404,
            detail=f"Conjunto no exportable. Opciones: {', '.join(sorted(EXPORTABLE))}",
        )
    filters = {
        "department": department,
        "crop": crop,
        "date_from": date_from,
        "date_to": date_to,
        "risk_level": risk_level,
        "status": status_filter,
    }
    try:
        path, payload = export_tables(db, kind, filters, table_id=table)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log_event(
            db, user=current, module="exportación", action=f"exportación fallida de {kind}",
            operation_type="consulta", ip_address=client_ip(request), result="fallido",
            detail=str(exc)[:300], commit=True,
        )
        raise HTTPException(status_code=500, detail="No se pudo generar el archivo Excel") from exc

    log_event(
        db, user=current, module="exportación", action=f"exportación de tabla {kind}",
        operation_type="consulta", entity="reports", entity_id=path.name,
        ip_address=client_ip(request),
        detail=f"{len(payload['tables'])} tabla(s) · filtros={ {k: str(v) for k, v in filters.items() if v} }",
        commit=True,
    )
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )
