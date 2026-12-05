"""Pruebas de seguridad: hash de contraseñas y tokens JWT."""
from __future__ import annotations

import time

import pytest
from fastapi import HTTPException

from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_hash_is_salted_and_verifiable():
    password = "ClaveSegura2025"
    first = hash_password(password)
    second = hash_password(password)
    assert first != second, "cada hash debe usar una sal distinta"
    assert first.startswith("pbkdf2_sha256$")
    assert verify_password(password, first)
    assert verify_password(password, second)


def test_wrong_password_is_rejected():
    stored = hash_password("ClaveSegura2025")
    assert not verify_password("ClaveSegura2026", stored)
    assert not verify_password("", stored)


def test_short_password_is_rejected():
    with pytest.raises(ValueError):
        hash_password("corta")


def test_corrupted_hash_does_not_raise():
    assert not verify_password("ClaveSegura2025", "formato-invalido")


def test_token_roundtrip():
    token, expires_in = create_access_token("usuario@symos.pe", extra={"role": "auditor"})
    assert expires_in > 0
    payload = decode_token(token)
    assert payload["sub"] == "usuario@symos.pe"
    assert payload["role"] == "auditor"
    assert payload["iss"] == "symos"
    assert payload["jti"]


def test_tampered_token_is_rejected():
    token, _ = create_access_token("usuario@symos.pe")
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    with pytest.raises(HTTPException) as exc:
        decode_token(tampered)
    assert exc.value.status_code == 401


def test_expired_token_is_rejected(monkeypatch):
    from app.core import security

    monkeypatch.setattr(security.settings, "access_token_expire_minutes", -1)
    token, _ = create_access_token("usuario@symos.pe")
    time.sleep(0.01)
    with pytest.raises(HTTPException) as exc:
        decode_token(token)
    assert exc.value.status_code == 401
    assert "expirado" in str(exc.value.detail).lower()
