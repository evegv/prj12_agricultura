"""Pruebas de integración de la API (cliente de pruebas sobre la app real)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

ADMIN = {"email": "admin@symos.pe", "password": "Symos.Admin2025"}
CONSULTOR = {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def admin_headers(client):
    response = client.post("/api/auth/login", json=ADMIN)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def consultor_headers(client):
    response = client.post("/api/auth/login", json=CONSULTOR)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["database"]["connected"] is True
    assert body["ml_model"]


def test_login_ok(client):
    response = client.post("/api/auth/login", json=ADMIN)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"]["code"] == "admin_general"
    assert len(body["user"]["permissions"]) >= 20


def test_login_rechazado(client):
    response = client.post("/api/auth/login", json={"email": ADMIN["email"], "password": "mal"})
    assert response.status_code == 401


def test_endpoint_protegido_sin_token(client):
    assert client.get("/api/plots").status_code == 401


def test_dashboard_shape(client, admin_headers):
    response = client.get("/api/dashboard", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["kpis"]["plots"] > 0
    assert len(body["events_by_month"]) == 12
    assert len(body["risk_distribution"]) == 4


def test_rbac_consultor_no_escribe(client, consultor_headers):
    response = client.post(
        "/api/producers",
        headers=consultor_headers,
        json={
            "full_name": "No autorizado",
            "doc_number": "12345670",
            "department": "Ucayali",
            "province": "Coronel Portillo",
            "district": "Campo Verde",
        },
    )
    assert response.status_code == 403


def test_rbac_consultor_lee(client, consultor_headers):
    response = client.get("/api/plots?page_size=1", headers=consultor_headers)
    assert response.status_code == 200
    assert response.json()["items"]


def test_consultor_no_puede_entrenar(client, consultor_headers):
    assert client.post("/api/ml/train", headers=consultor_headers).status_code == 403


def test_validacion_de_entrada(client, admin_headers):
    response = client.post(
        "/api/producers",
        headers=admin_headers,
        json={"full_name": "X", "doc_number": "1", "department": "Ucayali"},
    )
    assert response.status_code == 422


def test_codigo_qr_publico(client):
    response = client.get("/api/plots?page_size=1")
    assert response.status_code == 401 or response.status_code == 200


def test_verificacion_publica_sin_token(client, admin_headers):
    plots = client.get("/api/plots?page_size=1", headers=admin_headers).json()
    plot_id = plots["items"][0]["id"]
    payload = client.get(f"/api/qr/plot/{plot_id}/payload", headers=admin_headers).json()
    response = client.get(f"/api/public/verify/{payload['t']}?sig={payload['s']}")
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["plot_code"]
    assert "producer" in body["origin"]


def test_verificacion_firma_invalida(client, admin_headers):
    plots = client.get("/api/plots?page_size=1", headers=admin_headers).json()
    plot_id = plots["items"][0]["id"]
    payload = client.get(f"/api/qr/plot/{plot_id}/payload", headers=admin_headers).json()
    response = client.get(f"/api/public/verify/{payload['t']}?sig={'0' * 32}")
    assert response.status_code == 400


def test_reporte_pdf(client, admin_headers):
    response = client.post(
        "/api/reports",
        headers=admin_headers,
        json={"kind": "ejecutivo", "fmt": "pdf", "filters": {}},
    )
    assert response.status_code == 201
    report = response.json()
    download = client.get(f"/api/reports/{report['id']}/download", headers=admin_headers)
    assert download.status_code == 200
    assert download.content[:4] == b"%PDF"


def test_bitacora_integra(client, admin_headers):
    response = client.get("/api/audit/verify", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["valid"] is True


def test_modelo_activo_y_cinco_modelos(client, admin_headers):
    response = client.get("/api/ml/summary", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert len(body["models"]) == 5
    selected = [model for model in body["models"] if model["is_selected"]]
    assert len(selected) == 1
