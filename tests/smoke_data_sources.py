"""Prueba de humo REAL de PRJ-12 · fuentes oficiales.

A diferencia de ``backend/tests/test_data_sources.py`` (que usa mocks
explícitos), este script consulta los servicios oficiales en vivo:

- GeoBosques / MINAM (ArcGIS Interoperabilidad)
- Sentinel-2 / Copernicus Data Space (STAC API)
- MIDAGRI / Plataforma Nacional de Datos Abiertos (CKAN)

Requiere la API en ejecución y conectividad a Internet. No importa datasets
nuevos: valida conexión, catálogo, búsqueda real, persistencia y separación de
orígenes sobre los datos ya importados.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []
NOTES: list[str] = []


def call(method: str, path: str, body=None, expect=200, auth=True, token=None):
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    active = token if token is not None else TOKEN
    if auth and active:
        headers["Authorization"] = f"Bearer {active}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = response.read()
            status_code = response.status
            content_type = response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status_code = exc.code
        content_type = exc.headers.get("content-type", "")
    except Exception as exc:  # noqa: BLE001 - la API debe estar arriba
        FAILS.append(f"{method} {path} -> error de red: {exc}")
        return None
    if status_code != expect:
        FAILS.append(f"{method} {path} -> {status_code} (esperado {expect}) {payload[:300]!r}")
        return None
    if "application/json" in content_type and payload:
        return json.loads(payload)
    return payload


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def main() -> int:
    global TOKEN

    print("== Autenticación ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    check("login", bool(login and login.get("access_token")), str(login)[:200])
    if not login:
        return 1
    TOKEN = login["access_token"]

    # --- Tres fuentes oficiales ------------------------------------------
    print("== Fuentes oficiales ==")
    sources = call("GET", "/data-sources")
    codes = {item["code"] for item in (sources or {}).get("items", [])}
    check("se listan las tres fuentes", codes == {"geobosques", "sentinel-2", "midagri"}, str(codes))
    for item in (sources or {}).get("items", []):
        check(
            f"{item['code']} exige validación previa",
            item["connected"] is (item["status"] == "conectado"),
            f"status={item['status']} connected={item['connected']}",
        )
        check(f"{item['code']} declara institución", bool(item["institution"]))
        check(f"{item['code']} declara categoría", bool(item["category"]))
        check(f"{item['code']} es oficial", item["source_type"] == "oficial")

    # --- Conexión real contra cada servicio -------------------------------
    print("== Verificación de conexión real ==")
    online: dict[str, dict] = {}
    for code in ("geobosques", "sentinel-2", "midagri"):
        status = call("GET", f"/data-sources/{code}/status?refresh=true")
        online[code] = status or {}
        if status and status.get("connected"):
            check(f"{code} conectado al servicio oficial", True)
            print(f"   {code}: conectado ({status.get('latency_ms')} ms) · {status.get('endpoint')}")
        else:
            detail = (status or {}).get("detail", "sin respuesta")
            NOTES.append(f"{code}: no conectado o requiere configuración → {detail}")
            print(f"   {code}: NO conectado → {detail}")

    # --- Catálogos institucionales --------------------------------------
    print("== Catálogos institucionales ==")
    if online.get("geobosques", {}).get("connected"):
        catalog = call("GET", "/data-sources/geobosques/catalog?page_size=50")
        check(
            "GeoBosques devuelve servicios de interoperabilidad",
            bool(catalog and catalog.get("total", 0) > 0),
            str(catalog)[:200],
        )
        if catalog and catalog.get("items"):
            first = catalog["items"][0]
            check("GeoBosques identifica institución", "Ambiente" in first.get("institucion", ""))
            check("GeoBosques declara ficha técnica", bool(first.get("ficha_tecnica")))

    if online.get("midagri", {}).get("connected"):
        catalog = call("GET", "/data-sources/midagri/catalog?page_size=10")
        check(
            "MIDAGRI devuelve paquetes oficiales CKAN",
            bool(catalog and catalog.get("total", 0) > 0),
            str(catalog)[:200],
        )
        if catalog and catalog.get("items"):
            first = catalog["items"][0]
            check("MIDAGRI declara estadística agregada", first["ficha_tecnica"].get("alcance") == "estadistica_agregada_nacional_o_regional")
            check("MIDAGRI declara recursos", bool(first["ficha_tecnica"].get("recursos")))

    # --- Búsqueda real ---------------------------------------------------
    print("== Búsqueda real ==")
    if online.get("geobosques", {}).get("connected"):
        result = call(
            "POST",
            "/data-sources/geobosques/search",
            {"filters": {"lat": -8.38, "lon": -74.55, "area_ha": 2500}, "page": 1, "page_size": 10},
        )
        check("GeoBosques responde a búsqueda espacial", bool(result and result.get("total", 0) > 0), str(result)[:200])
        items = (result or {}).get("items", [])
        if items:
            sample = items[0].get("ficha_tecnica", {}).get("muestra_espacial")
            check("GeoBosques entrega muestra identify real", bool(sample), str(items[0])[:200])

    if online.get("sentinel-2", {}).get("connected"):
        result = call(
            "POST",
            "/data-sources/sentinel-2/search",
            {
                "filters": {
                    "bbox": [-77.10, -12.10, -76.90, -11.90],
                    "date_from": "2026-09-01",
                    "date_to": "2026-10-31",
                    "cloud_max": 40,
                    "producto": "sentinel-2-l2a",
                },
                "page": 1,
                "page_size": 5,
            },
        )
        check("Sentinel-2 responde con productos STAC", bool(result and result.get("total", 0) > 0), str(result)[:200])
        items = (result or {}).get("items", [])
        if items:
            ficha = items[0].get("ficha_tecnica", {})
            check("Sentinel-2 declara nubosidad real", ficha.get("nubosidad_pct") is not None)
            check("Sentinel-2 declara resolución", ficha.get("resolucion_m") in (10, 20, 60))
            check("Sentinel-2 identifica producto", bool(items[0].get("external_id")))

    # --- Datasets importados y separación de orígenes --------------------
    print("== Datasets importados ==")
    imported = call("GET", "/datasets/imported?page_size=20")
    check("hay datasets importados", bool(imported and imported.get("total", 0) >= 1), str(imported)[:200])
    items = (imported or {}).get("items", [])
    real_origins = {item["origin"] for item in items if str(item.get("origin", "")).startswith("real:")}
    check(
        "se conservan orígenes reales por fuente",
        bool(real_origins),
        str(real_origins),
    )
    print(f"   orígenes reales persistidos: {sorted(real_origins)}")

    if items:
        dataset = items[0]
        detail = call("GET", f"/datasets/imported/{dataset['id']}")
        check("detalle de dataset importado", bool(detail and detail.get("id") == dataset["id"]))
        assets = (detail or {}).get("assets", [])
        check("activos conservados en disco", bool(assets))
        check("activos con SHA-256", all(asset.get("sha256") for asset in assets), str(assets)[:200])
        logs = call("GET", f"/datasets/imported/{dataset['id']}/import-logs")
        check("bitácora de importación", bool(logs and logs.get("items")))
        metadata = call("GET", f"/datasets/imported/{dataset['id']}/metadata")
        check("metadatos institucionales", bool(metadata and metadata.get("metadata") is not None))

    summary = call("GET", "/datasets/imported/summary")
    check("resumen separa real/sintético/manual", bool(summary and "origins" in summary), str(summary)[:200])

    # --- Filtros de origen en el módulo de imágenes ----------------------
    print("== Separación de orígenes en datasets de imágenes ==")
    for origin in ("real:geobosques", "real:sentinel2", "synthetic", "manual", "real:midagri"):
        response = call("GET", f"/image-datasets?origin={origin.replace(':', '%3A')}")
        check(f"filtro image-datasets origin={origin}", response is not None, str(response)[:200])
        if response is not None:
            print(f"   {origin}: {response.get('total', 0)} dataset(s)")

    # --- Resultado -------------------------------------------------------
    print()
    print(f"PRUEBAS OK: {len(PASSES)}")
    if NOTES:
        print("NOTAS:")
        for note in NOTES:
            print(f" - {note}")
    if FAILS:
        print("FALLOS:")
        for fail in FAILS:
            print(f" - {fail}")
        return 1
    print("Todas las verificaciones reales pasaron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
