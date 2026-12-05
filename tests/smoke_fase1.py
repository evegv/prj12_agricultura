"""Prueba de humo de la Fase 1 contra la API en ejecución (subida de archivos incluida).

Recorre los cinco módulos del MVP de extremo a extremo: registro del dataset,
importación individual y masiva, detección de duplicados, metadatos, validación de
calidad, análisis estadístico y exportación de reportes. Al final elimina el dataset
de prueba para no dejar residuos en la base.

Uso:
    python tests/smoke_fase1.py
"""
from __future__ import annotations

import io
import json
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

BASE = "http://127.0.0.1:8000/api"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []


def call(method: str, path: str, body=None, expect=200, auth=True, raw=False, headers=None):
    url = f"{BASE}{path}"
    data = None
    sent = {"Accept": "application/json"}
    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body).encode()
            sent["Content-Type"] = "application/json"
    if headers:
        sent.update(headers)
    if auth and TOKEN:
        sent["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, data=data, headers=sent, method=method)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = response.read()
            status = response.status
            content_type = response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
        content_type = exc.headers.get("content-type", "")
    if status != expect:
        FAILS.append(f"{method} {path} -> {status} (esperado {expect}) {payload[:300]!r}")
        return None
    if raw:
        return payload
    if "application/json" in content_type and payload:
        return json.loads(payload)
    return payload


def upload(path: str, filename: str, content: bytes, field: str = "file", expect=200):
    boundary = f"----symos{uuid.uuid4().hex}"
    body = bytearray()
    body.extend(f"--{boundary}\r\n".encode())
    body.extend(f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'.encode())
    body.extend(b"Content-Type: application/octet-stream\r\n\r\n")
    body.extend(content)
    body.extend(f"\r\n--{boundary}--\r\n".encode())
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(body)),
    }
    return call("POST", path, body=bytes(body), expect=expect, headers=headers)


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def make_png(color: tuple[int, int, int], size: tuple[int, int] = (240, 180)) -> bytes:
    """PNG mínimo generado a mano (sin Pillow) para probar la carga real."""
    width, height = size
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            shift = (x + y) % 40
            raw.extend(
                (
                    max(0, min(255, color[0] + shift)),
                    max(0, min(255, color[1] + shift)),
                    max(0, min(255, color[2] - shift)),
                )
            )

    def chunk(tag: bytes, payload: bytes) -> bytes:
        import zlib

        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    import zlib

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def main() -> int:
    global TOKEN
    suffix = str(int(time.time()))[-6:]
    print("== Autenticación ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    if not login:
        print("No se pudo autenticar")
        return 1
    TOKEN = login["access_token"]
    check("login", bool(TOKEN))
    check("permisos de imágenes", "images:write" in login["user"]["permissions"])

    print("== Módulo 01 · dataset e importación ==")
    dataset = call(
        "POST",
        "/image-datasets",
        {
            "code": f"F1-SMOKE-{suffix}",
            "name": "Dataset de prueba de humo",
            "source": "Generado por tests/smoke_fase1.py",
            "institution": "SYMOS · pruebas",
            "download_date": "2025-07-01",
            "description": "Dataset temporal para verificar los cinco módulos.",
            "thematic_category": "Pruebas",
            "license": "Datos de prueba",
            "version": "1.0",
            "source_type": "sintetico",
        },
        expect=201,
    )
    check("crear dataset", bool(dataset and dataset.get("id")), str(dataset)[:200])
    if not dataset:
        return 1
    dataset_id = dataset["id"]

    png_a = make_png((30, 90, 60))
    png_b = make_png((90, 60, 30))
    import_a = upload(f"/image-datasets/{dataset_id}/import/images", "bosque_a.png", png_a, field="files")
    check("importar imagen individual", bool(import_a and import_a["imported"] == 1), str(import_a)[:200])
    uid_a = import_a["results"][0]["uid"] if import_a and import_a["results"] else None

    duplicate = upload(f"/image-datasets/{dataset_id}/import/images", "duplicado.png", png_a, field="files")
    check(
        "detectar duplicado por SHA-256",
        bool(duplicate and duplicate["duplicates"] == 1 and duplicate["imported"] == 0),
        str(duplicate)[:200],
    )

    rejected = upload(f"/image-datasets/{dataset_id}/import/images", "notas.txt", b"texto plano", field="files")
    check(
        "rechazar extensión no admitida",
        bool(rejected and rejected["rejected"] == 1),
        str(rejected)[:200],
    )

    archive = make_zip({"bosque_b.png": png_b, "notas.txt": b"x"})
    zip_report = upload(f"/image-datasets/{dataset_id}/import/zip", "lote.zip", archive)
    check(
        "importar ZIP con validación por archivo",
        bool(zip_report and zip_report["imported"] == 1 and zip_report["rejected"] == 1),
        str(zip_report)[:200],
    )

    csv_rows = (
        "archivo;categoria;grupo;fecha_captura;fuente;etiqueta;descripcion;latitud;longitud\n"
        "bosque_a.png;Bosque;Grupo A;2025-03-01;CSV de prueba;Bosque;Escena importada por CSV;-8.40;-74.60\n"
        "bosque_b.png;Agua;Grupo B;2025-03-02;CSV de prueba;Agua;Segunda escena;-6.42;-76.52\n"
    ).encode("utf-8")
    metadata_report = upload(f"/image-datasets/{dataset_id}/import/metadata", "metadatos.csv", csv_rows)
    check("importar metadatos CSV", bool(metadata_report and metadata_report["rows"] >= 2), str(metadata_report)[:200])

    summary = call("GET", f"/image-datasets/{dataset_id}/summary")
    check("resumen del dataset", bool(summary and summary["images"] >= 3), str(summary)[:200])
    check("categorías creadas desde CSV", bool(summary and summary["categories"] >= 2), str(summary)[:200])

    print("== Módulo 02 · metadatos ==")
    listing = call("GET", f"/images?dataset_id={dataset_id}&page_size=50")
    check("listar imágenes", bool(listing and listing["total"] >= 3), str(listing)[:200])
    first = listing["items"][0] if listing and listing["items"] else None
    check("imagen trae metadatos", bool(first and "metadata" in first))

    patch = call(
        "PATCH",
        f"/images/{first['id']}/metadata",
        {"label": "Etiqueta corregida", "observations": "Revisado en la prueba", "territory": "Ucayali"},
    )
    check("editar metadatos", bool(patch and patch["metadata"]["label"] == "Etiqueta corregida"), str(patch)[:200])
    history = call("GET", f"/images/{first['id']}/history")
    check("historial de cambios", bool(history and history["total"] >= 2), str(history)[:200])

    bulk = call(
        "POST",
        "/images/bulk-metadata",
        {"image_ids": [item["id"] for item in listing["items"]], "changes": {"territory": "Ucayali · prueba"}},
    )
    check("edición masiva", bool(bulk and bulk["updated"] >= 3), str(bulk)[:200])

    categories = call("GET", f"/image-datasets/{dataset_id}/catalogs")
    check("catálogo del dataset", bool(categories and categories["categories"]))
    category_id = categories["categories"][0]["id"]
    group_id = categories["groups"][0]["id"] if categories["groups"] else None

    status_change = call(
        "POST",
        "/images/bulk-status",
        {"image_ids": [first["id"]], "status": "observado", "reason": "prueba de humo"},
    )
    check("cambio de estado", bool(status_change and status_change["updated"] == 1), str(status_change)[:200])

    print("== Módulo 03 · indicadores ==")
    kpis = call("GET", f"/images/kpis?dataset_id={dataset_id}")
    check("kpis", bool(kpis and kpis["total_images"] >= 3), str(kpis)[:200])
    compare = call("GET", f"/images/compare?ids={','.join(str(i['id']) for i in listing['items'][:2])}")
    check("comparación", bool(compare and len(compare["images"]) == 2), str(compare)[:200])

    print("== Módulo 04 · validación ==")
    run = call("POST", "/image-validation/run", {"dataset_id": dataset_id, "verify_files": True})
    check("ejecutar validación", bool(run and run["totals"]["evaluated"] >= 3), str(run)[:200])
    check(
        "validación clasifica estados",
        bool(run and run["totals"]["valid"] + run["totals"]["observed"] + run["totals"]["invalid"] == run["totals"]["evaluated"]),
        str(run["totals"] if run else None),
    )
    report = call("GET", f"/image-validation/report?dataset_id={dataset_id}")
    check("reporte con recomendaciones", bool(report and "recommendations" in report), str(report)[:200])
    groups = call("GET", f"/image-validation/groups?dataset_id={dataset_id}")
    check("análisis de grupos", bool(groups and groups["total_groups"] >= 1), str(groups)[:200])
    findings = call("GET", f"/image-validation/runs/{run['run_id']}?page_size=5")
    check(
        "hallazgos paginados",
        bool(findings and findings["findings"]["total"] == findings["findings_count"]),
        str(findings["findings"]["total"] if findings else None),
    )
    check("hallazgos por tipo", bool(findings and findings["by_kind"]))

    print("== Módulo 05 · estadística ==")
    analysis = call("GET", f"/image-stats/analysis?dataset_id={dataset_id}")
    check("análisis descriptivo", bool(analysis and analysis["records"] >= 3), str(analysis)[:200] if analysis else "")
    check("diez tablas", bool(analysis and len(analysis["tables"]) == 10), str(len(analysis["tables"]) if analysis else 0))
    check("nueve gráficos", bool(analysis and len(analysis["charts"]) == 9), str(len(analysis["charts"]) if analysis else 0))
    check("interpretaciones", bool(analysis and len(analysis["interpretations"]) >= 4))
    check("explicabilidad", bool(analysis and analysis["explainability"]["formulas"]))

    registered = call("POST", "/image-stats/run", {"dataset_id": dataset_id, "kind": "descriptivo"})
    check("registrar resultado estadístico", bool(registered and registered.get("id")), str(registered)[:200])

    print("== Exportaciones ==")
    pdf = call("GET", f"/image-stats/export?dataset_id={dataset_id}&format=pdf", raw=True)
    check("reporte PDF válido", bool(pdf and pdf[:4] == b"%PDF"), str(pdf[:8] if pdf else None))
    xlsx = call("GET", f"/image-stats/export?dataset_id={dataset_id}&format=xlsx", raw=True)
    check("reporte Excel válido", bool(xlsx and xlsx[:2] == b"PK"), str(xlsx[:8] if xlsx else None))
    csv_data = call("GET", f"/image-stats/export?dataset_id={dataset_id}&format=csv", raw=True)
    check("reporte CSV", bool(csv_data and len(csv_data) > 100), str(len(csv_data) if csv_data else 0))
    validation_pdf = call("GET", f"/image-validation/export?dataset_id={dataset_id}&format=pdf", raw=True)
    check("validación en PDF", bool(validation_pdf and validation_pdf[:4] == b"%PDF"))
    metadata_csv = call("GET", f"/images/export?dataset_id={dataset_id}&format=csv", raw=True)
    check("metadatos en CSV", bool(metadata_csv and b"bosque_a" in metadata_csv), str(len(metadata_csv) if metadata_csv else 0))
    metadata_xlsx = call("GET", f"/images/export?dataset_id={dataset_id}&format=xlsx", raw=True)
    check("metadatos en Excel", bool(metadata_xlsx and metadata_xlsx[:2] == b"PK"))

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, auth=False)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/image-datasets", {"code": "X-1", "name": "No permitido", "source": "x"}, expect=403)
    check("RBAC bloquea escritura a consultor", forbidden is not None)
    readable = call("GET", f"/image-datasets/{dataset_id}/summary")
    check("RBAC permite lectura a consultor", readable is not None)
    TOKEN = admin_token

    print("== Limpieza ==")
    removed = call("DELETE", f"/image-datasets/{dataset_id}", expect=204)
    check("eliminar dataset de prueba", removed is not None)

    # Los archivos no viven en la base: al borrar el dataset hay que retirarlos del disco.
    try:
        import shutil

        from app.core.config import settings

        shutil.rmtree(settings.uploads_dir / "fase1" / dataset["code"], ignore_errors=True)
        shutil.rmtree(settings.uploads_dir / "fase1_miniaturas" / dataset["code"], ignore_errors=True)
    except Exception:  # noqa: BLE001 - la limpieza no debe invalidar la prueba
        pass

    print()
    for failure in FAILS:
        print("FALLO:", failure)
    print(f"\nPRUEBAS OK: {len(PASSES)}")
    if FAILS:
        print(f"FALLOS: {len(FAILS)}")
        return 1
    print("Todas las verificaciones pasaron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
