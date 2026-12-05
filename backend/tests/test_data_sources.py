"""Pruebas de PRJ-12 · fuentes oficiales.

IMPORTANTE: estas pruebas usan **mocks explícitos**. No realizan peticiones de
red a GeoBosques, Copernicus ni MIDAGRI. El objetivo es verificar el contrato de
los adaptadores, la construcción de filtros/consultas y la clasificación de
origen sin depender de la disponibilidad externa.

Las pruebas de conexión real se ejecutan aparte con ``smoke_data_sources.py``.
"""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.datasources.base import OfficialHttpClient, SourceError, paginate_items, validate_url
from app.services.datasources.geobosques import GeoBosquesAdapter
from app.services.datasources.midagri import MidagriAdapter
from app.services.datasources.sentinel2 import Sentinel2Adapter
from app.services.datasources.storage import sha256_bytes

ADMIN = {"email": "admin@symos.pe", "password": "Symos.Admin2025"}


# ---------------------------------------------------------------------------
# Utilidades de prueba (mocks explícitos)
# ---------------------------------------------------------------------------
class StubClient:
    """Cliente falso: registra la petición y devuelve una respuesta preparada."""

    def __init__(self, json_payload=None, bytes_payload=b"", content_type="application/octet-stream"):
        self.json_payload = json_payload
        self.bytes_payload = bytes_payload
        self.content_type = content_type
        self.calls: list[dict] = []

    async def request_json(self, url, *, method="GET", params=None, json_body=None, cache_ttl=None, **kwargs):
        self.calls.append({"url": url, "method": method, "params": params, "json": json_body})
        return self.json_payload

    async def request_bytes(self, url, *, method="GET", params=None, json_body=None, headers=None, max_bytes=None):
        self.calls.append({"url": url, "method": method, "params": params, "max_bytes": max_bytes})
        return self.bytes_payload, self.content_type, url


def _run(coro):
    return asyncio.run(coro)


def _sentinel_feature(item_id="S2A_TEST_20260923"):
    return {
        "id": item_id,
        "bbox": [-77.05, -12.05, -76.95, -11.95],
        "properties": {
            "datetime": "2026-09-23T15:19:31Z",
            "eo:cloud_cover": 3.97,
            "gsd": 10,
            "platform": "sentinel-2a",
            "product:type": "L2A",
            "grid:code": "MGRS-18LTM",
            "updated": "2026-09-24T00:00:00Z",
            "_private": {"product_name": "S2A_TEST_PRODUCT", "product_size": 12345},
        },
        "assets": {
            "B04_10m": {"href": "https://download.dataspace.copernicus.eu/B04.tif", "type": "image/tiff"},
            "thumbnail": {"href": "https://datahub.creodias.eu/thumb.jpg", "type": "image/jpeg"},
        },
        "links": [
            {
                "rel": "self",
                "href": f"https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a/items/{item_id}",
            }
        ],
    }


def _midagri_package():
    return {
        "title": "MIDAGRI-17: Consolidado de campañas agrícolas 2009-2026",
        "notes": "Estadística agregada de cultivos por departamento.",
        "metadata_modified": "2026-01-15T10:00:00",
        "license_title": "Datos abiertos",
        "url": "https://www.datosabiertos.gob.pe/dataset/midagri-17",
        "organization": {"title": "MIDAGRI"},
        "resources": [
            {
                "id": "res-xlsx",
                "name": "Anexo de produccion por cultivo",
                "format": "xlsx",
                "size": "10 KB",
                "url": "https://www.datosabiertos.gob.pe/files/diccionario.xlsx",
            },
            {
                "id": "res-csv",
                "name": "Consolidado campañas agrícolas",
                "format": "csv",
                "size": "3200 KB",
                "url": "https://www.datosabiertos.gob.pe/files/campanas.csv",
            },
        ],
    }


# ---------------------------------------------------------------------------
# Contratos comunes y seguridad anti-SSRF
# ---------------------------------------------------------------------------
def test_validate_url_rejects_unsafe_or_unknown_hosts():
    with pytest.raises(SourceError) as exc:
        validate_url("http://gis.bosques.gob.pe/server")
    assert exc.value.code == "url_no_permitida"

    with pytest.raises(SourceError) as exc:
        validate_url("https://sitio-no-oficial.example.com/data.csv")
    assert exc.value.code == "host_no_permitido"

    assert validate_url("https://gis.bosques.gob.pe/server/rest") == "https://gis.bosques.gob.pe/server/rest"


def test_paginate_items_returns_page_metadata():
    items = [{"external_id": str(index)} for index in range(45)]
    page = paginate_items(items, page=3, page_size=20)
    assert page["page"] == 3
    assert page["pages"] == 3
    assert page["total"] == 45
    assert [item["external_id"] for item in page["items"]] == [str(index) for index in range(40, 45)]


def test_sha256_is_stable_for_duplicate_detection():
    assert sha256_bytes(b"archivo-oficial") == sha256_bytes(b"archivo-oficial")
    assert sha256_bytes(b"archivo-oficial") != sha256_bytes(b"archivo-distinto")


# ---------------------------------------------------------------------------
# GeoBosques · mocks de metadatos e identify
# ---------------------------------------------------------------------------
def test_geobosques_catalog_uses_official_metadata(monkeypatch):
    adapter = GeoBosquesAdapter(client=StubClient())

    async def fake_directory():
        return ["bosque_humedo_2025"]

    async def fake_meta(service):
        return {
            "layers": [{"id": 0, "name": "Bosque húmedo 2025", "type": "Raster Layer"}],
            "spatialReference": {"latestWkid": 4326},
            "capabilities": "Map,Query",
            "documentInfo": {"Title": "Bosque húmedo"},
            "fullExtent": {"xmin": -81.5, "ymin": -18.5, "xmax": -68.5, "ymax": 0.2},
        }

    monkeypatch.setattr(adapter, "_directory", fake_directory)
    monkeypatch.setattr(adapter, "_service_meta", fake_meta)

    items = _run(adapter.catalog({}))
    assert len(items) == 1
    item = items[0]
    assert item["external_id"] == "bosque_humedo_2025"
    assert item["fuente"] == "Oficial"
    assert item["institucion"].startswith("Ministerio del Ambiente")
    assert item["periodo"] == "2025"
    assert item["ficha_tecnica"]["consulta_espacial"] == "identify"


def test_geobosques_search_with_point_uses_identify(monkeypatch):
    adapter = GeoBosquesAdapter(client=StubClient())

    async def fake_directory():
        return ["bosque_humedo_2025"]

    async def fake_meta(service):
        return {"layers": [{"id": 0, "name": "Bosque húmedo 2025", "type": "Raster Layer"}]}

    async def fake_identify(service, lat, lon):
        return [{"capa": "Bosque húmedo 2025", "valores": {"Value": 1}}]

    monkeypatch.setattr(adapter, "_directory", fake_directory)
    monkeypatch.setattr(adapter, "_service_meta", fake_meta)
    monkeypatch.setattr(adapter, "_identify", fake_identify)

    result = _run(adapter.search({"lat": -8.38, "lon": -74.55}))
    item = result["items"][0]
    assert item["ficha_tecnica"]["muestra_espacial"]["lat"] == -8.38
    assert item["ficha_tecnica"]["consulta_real"] == "identify"
    assert result["warnings"]


# ---------------------------------------------------------------------------
# Sentinel-2 · mock STAC
# ---------------------------------------------------------------------------
def test_sentinel_search_builds_stac_query(monkeypatch):
    client = StubClient(json_payload={"features": [_sentinel_feature()]})
    adapter = Sentinel2Adapter(client=client)

    result = _run(
        adapter.search(
            {
                "bbox": [-77.05, -12.05, -76.95, -11.95],
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                "cloud_max": 20,
                "resolucion": "10",
                "producto": "sentinel-2-l2a",
            }
        )
    )

    call = client.calls[0]
    assert call["url"].endswith("/search")
    body = call["json"]
    assert body["collections"] == ["sentinel-2-l2a"]
    assert body["bbox"] == [-77.05, -12.05, -76.95, -11.95]
    assert body["datetime"] == "2026-09-01T00:00:00Z/2026-09-30T23:59:59Z"
    assert body["query"]["eo:cloud_cover"]["lt"] == 20.0

    item = result["items"][0]
    assert item["external_id"] == "S2A_TEST_20260923"
    assert item["ficha_tecnica"]["nubosidad_pct"] == 3.97
    assert item["ficha_tecnica"]["resolucion_m"] == 10
    assert item["ficha_tecnica"]["area_huella_km2"] > 0


def test_sentinel_import_without_credentials_does_not_invent_indices(monkeypatch):
    client = StubClient(bytes_payload=b"\xff\xd8\xff\xe0fake-jpeg", content_type="image/jpeg")
    adapter = Sentinel2Adapter(client=client)

    async def fake_fetch_item(external_id):
        return "sentinel-2-l2a", _sentinel_feature(external_id)

    monkeypatch.setattr(adapter, "_fetch_item", fake_fetch_item)
    monkeypatch.setattr(adapter, "_hub_configured", lambda: False)
    monkeypatch.setattr(adapter, "_hub_missing", lambda: ["COPERNICUS_CLIENT_ID", "COPERNICUS_CLIENT_SECRET"])

    bundle = _run(adapter.build_import("S2A_TEST_20260923", {}))
    kinds = [asset.kind for asset in bundle.assets]
    assert "stac-item" in kinds
    assert "preview" in kinds
    assert "statistics" not in kinds
    assert bundle.metadata["indices"]["disponible"] is False
    assert bundle.metadata["indices"]["requiere_configuracion"]


# ---------------------------------------------------------------------------
# MIDAGRI · mock CKAN
# ---------------------------------------------------------------------------
def test_midagri_catalog_exposes_official_statistics(monkeypatch):
    adapter = MidagriAdapter(client=StubClient())

    async def fake_list():
        return ["midagri-17-campanas", "otro-dataset"]

    async def fake_show(name):
        return _midagri_package()

    monkeypatch.setattr(adapter, "_package_list", fake_list)
    monkeypatch.setattr(adapter, "_package_show", fake_show)

    items = _run(adapter.catalog({}))
    assert len(items) == 1
    item = items[0]
    assert item["external_id"] == "midagri-17-campanas"
    assert item["fuente"] == "Oficial"
    assert item["categoria"] == "Seguro agrícola" or item["categoria"] == "Estadísticas agrarias"
    assert item["ficha_tecnica"]["alcance"] == "estadistica_agregada_nacional_o_regional"
    assert any("agregada" in warning for warning in item["advertencias"])


def test_midagri_resource_selection_honours_explicit_id():
    adapter = MidagriAdapter(client=StubClient())
    package = _midagri_package()
    default = adapter._choose_resource(package, {})
    assert default["id"] == "res-csv"
    requested = adapter._choose_resource(package, {"resource_id": "res-xlsx"})
    assert requested["id"] == "res-xlsx"


def test_midagri_import_counts_real_rows(monkeypatch):
    csv = (
        "campania_agricola;departamento;cultivo_mayoritario\n"
        "2024-2025;Huancavelica;papa\n"
        "2024-2025;Ayacucho;maiz\n"
    ).encode("utf-8")
    client = StubClient(bytes_payload=csv, content_type="text/csv")
    adapter = MidagriAdapter(client=client)

    async def fake_show(name):
        return _midagri_package()

    monkeypatch.setattr(adapter, "_package_show", fake_show)

    bundle = _run(adapter.build_import("midagri-17-campanas", {}))
    assert bundle.record_count == 2
    assert bundle.scope == "national_statistics"
    assert "campania_agricola" in bundle.metadata["columnas"]
    assert bundle.link_images is False
    assert any(asset.kind == "data" for asset in bundle.assets)


# ---------------------------------------------------------------------------
# API · solo base de datos, sin red
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def admin_headers(client):
    response = client.post("/api/auth/login", json=ADMIN)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_sources_endpoint_requires_authentication(client):
    response = client.get("/api/data-sources")
    assert response.status_code in (401, 403)


def test_sources_endpoint_lists_three_official_sources(client, admin_headers):
    response = client.get("/api/data-sources", headers=admin_headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    codes = {item["code"] for item in payload["items"]}
    assert codes == {"geobosques", "sentinel-2", "midagri"}
    assert payload["total"] == 3
    for item in payload["items"]:
        assert item["source_type"] == "oficial"
        assert item["institution"]
        assert item["category"]
        assert item["connected"] is (item["status"] == "conectado")


def test_imported_datasets_summary_separates_origins(client, admin_headers):
    response = client.get("/api/datasets/imported/summary", headers=admin_headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "origins" in payload
    assert "real" in payload["origins"]
    assert "synthetic" in payload["origins"]
    assert "manual" in payload["origins"]
