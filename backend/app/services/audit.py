"""Bitácora de auditoría con cadena de hashes (tamper-evident).

Cada registro incluye el hash del registro anterior; alterar o eliminar un
registro intermedio rompe la cadena y queda evidenciado por /audit/verify.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, User

GENESIS = "0" * 64


def _payload(
    *,
    occurred_at: str,
    user_email: str | None,
    module: str,
    action: str,
    operation_type: str,
    entity: str | None,
    entity_id: str | None,
    ip_address: str | None,
    result: str,
    detail: str | None,
    prev_hash: str,
) -> str:
    return json.dumps(
        {
            "occurred_at": occurred_at,
            "user_email": user_email,
            "module": module,
            "action": action,
            "operation_type": operation_type,
            "entity": entity,
            "entity_id": entity_id,
            "ip_address": ip_address,
            "result": result,
            "detail": detail,
            "prev_hash": prev_hash,
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


def log_event(
    db: Session,
    *,
    user: User | None = None,
    user_email: str | None = None,
    module: str,
    action: str,
    operation_type: str,
    entity: str | None = None,
    entity_id: str | int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    result: str = "exito",
    detail: str | None = None,
    commit: bool = False,
) -> AuditLog:
    # Serializa la inserción para que dos peticiones concurrentes no calculen el
    # mismo prev_hash (la cadena debe ser estrictamente lineal).
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('symos_audit_chain'))"))
    except Exception:  # noqa: BLE001 - si el lock falla, se continúa y se verifica después
        pass
    last = db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).scalar_one_or_none()
    prev_hash = last.record_hash if last else GENESIS
    occurred = datetime.now(timezone.utc)
    email = user_email or (user.email if user else None)
    payload = _payload(
        occurred_at=occurred.isoformat(),
        user_email=email,
        module=module,
        action=action,
        operation_type=operation_type,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        ip_address=ip_address,
        result=result,
        detail=detail,
        prev_hash=prev_hash,
    )
    record = AuditLog(
        occurred_at=occurred,
        user_id=user.id if user else None,
        user_email=email,
        module=module,
        action=action,
        operation_type=operation_type,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:250] or None,
        result=result,
        detail=detail,
        prev_hash=prev_hash,
        record_hash=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    )
    db.add(record)
    if commit:
        db.commit()
    else:
        db.flush()
    return record


def verify_chain(db: Session, limit: int | None = None) -> dict[str, Any]:
    """Recalcula la cadena completa y reporta el primer registro inconsistente."""
    stmt = select(AuditLog).order_by(AuditLog.id.asc())
    if limit:
        stmt = stmt.limit(limit)
    records = db.execute(stmt).scalars().all()
    expected_prev = GENESIS
    broken: list[dict[str, Any]] = []
    for record in records:
        occurred = record.occurred_at
        if occurred.tzinfo is None:
            occurred = occurred.replace(tzinfo=timezone.utc)
        payload = _payload(
            occurred_at=occurred.astimezone(timezone.utc).isoformat(),
            user_email=record.user_email,
            module=record.module,
            action=record.action,
            operation_type=record.operation_type,
            entity=record.entity,
            entity_id=record.entity_id,
            ip_address=record.ip_address,
            result=record.result,
            detail=record.detail,
            prev_hash=record.prev_hash or "",
        )
        recomputed = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        if record.prev_hash != expected_prev:
            broken.append({"id": record.id, "issue": "prev_hash_no_coincide"})
        elif recomputed != record.record_hash:
            broken.append({"id": record.id, "issue": "hash_alterado"})
        expected_prev = record.record_hash
    return {
        "total": len(records),
        "valid": not broken,
        "broken": broken[:20],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
