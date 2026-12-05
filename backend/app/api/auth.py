"""Autenticación, sesión y contraseñas."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import (
    client_ip,
    collect_permissions,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas import LoginRequest, Message, PasswordChange, TokenResponse, UserOut
from app.services.audit import log_event

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def _serialize_user(user: User) -> UserOut:
    payload = UserOut.model_validate(user)
    payload.permissions = sorted(collect_permissions(user))
    return payload


@router.post("/login", response_model=TokenResponse, summary="Iniciar sesión")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if user is None:
        log_event(
            db, user_email=email, module="autenticación", action="intento de inicio de sesión",
            operation_type="login", ip_address=client_ip(request),
            user_agent=request.headers.get("user-agent"), result="fallido",
            detail="Usuario inexistente", commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales incorrectas"
        )

    if user.locked_until and user.locked_until > now:
        log_event(
            db, user=user, module="autenticación", action="inicio de sesión bloqueado",
            operation_type="login", ip_address=client_ip(request), result="fallido",
            detail="Cuenta temporalmente bloqueada", commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="La cuenta está bloqueada temporalmente por intentos fallidos. Intente más tarde.",
        )

    if not verify_password(payload.password, user.hashed_password):
        user.failed_attempts += 1
        if user.failed_attempts >= settings.max_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
            user.failed_attempts = 0
            detail = "Bloqueo por intentos fallidos"
        else:
            detail = f"Contraseña incorrecta (intento {user.failed_attempts})"
        db.commit()
        log_event(
            db, user=user, module="autenticación", action="inicio de sesión fallido",
            operation_type="login", ip_address=client_ip(request),
            user_agent=request.headers.get("user-agent"), result="fallido", detail=detail, commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales incorrectas"
        )

    if not user.is_active:
        log_event(
            db, user=user, module="autenticación", action="inicio de sesión de usuario inactivo",
            operation_type="login", ip_address=client_ip(request), result="fallido", commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="El usuario está desactivado"
        )

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.commit()

    token, expires_in = create_access_token(user.email, extra={"role": user.role.code})
    log_event(
        db, user=user, module="autenticación", action="inicio de sesión exitoso",
        operation_type="login", ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"), result="exito", commit=True,
    )
    return TokenResponse(access_token=token, expires_in=expires_in, user=_serialize_user(user))


@router.post("/logout", response_model=Message, summary="Cerrar sesión")
def logout(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log_event(
        db, user=user, module="autenticación", action="cierre de sesión",
        operation_type="logout", ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"), commit=True,
    )
    return Message(detail="Sesión finalizada. El token deja de usarse en el cliente.")


@router.get("/me", response_model=UserOut, summary="Perfil del usuario autenticado")
def me(user: User = Depends(get_current_user)):
    return _serialize_user(user)


@router.post("/change-password", response_model=Message, summary="Cambiar contraseña")
def change_password(
    payload: PasswordChange,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.hashed_password):
        log_event(
            db, user=user, module="autenticación", action="cambio de contraseña rechazado",
            operation_type="modificacion", ip_address=client_ip(request),
            result="fallido", detail="Contraseña actual incorrecta", commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="La contraseña actual no es correcta"
        )
    if verify_password(payload.new_password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser distinta de la actual",
        )
    user.hashed_password = hash_password(payload.new_password)
    user.must_change_password = False
    db.commit()
    log_event(
        db, user=user, module="autenticación", action="cambio de contraseña",
        operation_type="modificacion", entity="users", entity_id=user.id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(detail="Contraseña actualizada correctamente")


@router.post(
    "/forgot-password",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Solicitar recuperación de contraseña",
)
def forgot_password(payload: dict, db: Session = Depends(get_db)):
    """Registra la solicitud sin revelar si el correo existe (anti-enumeración).

    El envío de correo requiere un proveedor SMTP configurado; la solicitud queda
    auditada para que el administrador gestione la restauración.
    """
    email = str(payload.get("email", "")).lower().strip()
    log_event(
        db, user_email=email or None, module="autenticación",
        action="solicitud de recuperación de contraseña", operation_type="consulta",
        result="exito", detail="Solicitud registrada para gestión administrativa", commit=True,
    )
    return Message(
        detail="Si el correo está registrado, el administrador gestionará la recuperación."
    )
