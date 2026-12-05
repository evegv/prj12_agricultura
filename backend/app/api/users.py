"""Gestión de usuarios, roles, permisos y actividad."""
from __future__ import annotations

import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, collect_permissions, get_current_user, hash_password, require
from app.models import AuditLog, Permission, Role, User
from app.schemas import (
    AuditOut,
    Message,
    Page,
    PermissionOut,
    RoleOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.services.audit import log_event

router = APIRouter(tags=["Usuarios y roles"])


def _serialize(user: User) -> UserOut:
    payload = UserOut.model_validate(user)
    payload.permissions = sorted(collect_permissions(user))
    return payload


@router.get("/roles", response_model=list[RoleOut], summary="Listar roles y permisos")
def list_roles(
    db: Session = Depends(get_db),
    user: User = Depends(require("users:read", "users:write")),
):
    roles = db.execute(select(Role).order_by(Role.id)).scalars().all()
    return [RoleOut.model_validate(role) for role in roles]


@router.get("/permissions", response_model=list[PermissionOut], summary="Catálogo de permisos")
def list_permissions(
    db: Session = Depends(get_db),
    user: User = Depends(require("users:read", "users:write")),
):
    permissions = db.execute(select(Permission).order_by(Permission.module, Permission.code)).scalars().all()
    return [PermissionOut.model_validate(p) for p in permissions]


@router.get("/users", response_model=Page[UserOut], summary="Listar usuarios")
def list_users(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None, description="Búsqueda por nombre o correo"),
    role_code: str | None = Query(None),
    is_active: bool | None = Query(None),
    user: User = Depends(require("users:read", "users:write")),
):
    stmt = select(User).join(Role)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
    if role_code:
        stmt = stmt.where(Role.code == role_code)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    stmt = stmt.order_by(User.id)
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = [_serialize(u) for u in result["items"]]
    return result


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear usuario",
)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("users:write")),
):
    email = payload.email.lower().strip()
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese correo")
    role = get_or_404(db, Role, payload.role_id, "Rol")
    if role.code == "admin_general" and current.role.code != "admin_general":
        raise HTTPException(
            status_code=403,
            detail="Solo un administrador general puede asignar el rol de administrador general",
        )
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        is_active=payload.is_active,
        must_change_password=payload.must_change_password,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_event(
        db, user=current, module="usuarios", action="creación de usuario",
        operation_type="creacion", entity="users", entity_id=user.id,
        ip_address=client_ip(request), detail=f"{user.email} rol={role.code}", commit=True,
    )
    return _serialize(user)


@router.patch("/users/{user_id}", response_model=UserOut, summary="Actualizar usuario")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("users:write")),
):
    user = get_or_404(db, User, user_id, "Usuario")
    changes: list[str] = []
    if payload.full_name:
        user.full_name = payload.full_name.strip()
        changes.append("full_name")
    if payload.role_id is not None and payload.role_id != user.role_id:
        role = get_or_404(db, Role, payload.role_id, "Rol")
        if role.code == "admin_general" and current.role.code != "admin_general":
            raise HTTPException(status_code=403, detail="No puede asignar el rol administrador general")
        user.role_id = role.id
        changes.append(f"role={role.code}")
    if payload.is_active is not None:
        if user.id == current.id and payload.is_active is False:
            raise HTTPException(status_code=400, detail="No puede desactivar su propio usuario")
        user.is_active = payload.is_active
        changes.append(f"is_active={payload.is_active}")
    db.commit()
    db.refresh(user)
    log_event(
        db, user=current, module="usuarios", action="modificación de usuario",
        operation_type="modificacion", entity="users", entity_id=user.id,
        ip_address=client_ip(request), detail=", ".join(changes) or "sin cambios", commit=True,
    )
    return _serialize(user)


@router.post("/users/{user_id}/reset-password", response_model=Message, summary="Restablecer contraseña")
def reset_password(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("users:write")),
):
    user = get_or_404(db, User, user_id, "Usuario")
    alphabet = string.ascii_letters + string.digits
    temporary = "Sy" + "".join(secrets.choice(alphabet) for _ in range(10)) + "2025"
    user.hashed_password = hash_password(temporary)
    user.must_change_password = True
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()
    log_event(
        db, user=current, module="usuarios", action="restablecimiento de contraseña",
        operation_type="modificacion", entity="users", entity_id=user.id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(
        detail=f"Contraseña temporal generada para {user.email}: {temporary} "
        "(se solicitará cambiarla en el siguiente ingreso)"
    )


@router.get(
    "/users/{user_id}/activity",
    response_model=Page[AuditOut],
    summary="Historial de actividad del usuario",
)
def user_activity(
    user_id: int,
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    current: User = Depends(require("users:read", "audit:read")),
):
    target = get_or_404(db, User, user_id, "Usuario")
    stmt = (
        select(AuditLog)
        .where(or_(AuditLog.user_id == target.id, AuditLog.user_email == target.email))
        .order_by(AuditLog.id.desc())
    )
    return paginate(db, stmt, pagination.page, pagination.page_size)


@router.get("/profiles/me/permissions", response_model=list[str], summary="Permisos efectivos")
def my_permissions(user: User = Depends(get_current_user)):
    return sorted(collect_permissions(user))
