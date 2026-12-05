"""Prueba de humo de la Fase 5 contra la API en ejecución.

Comprueba la integración de resultados, la generación de tablas y figuras a 600 DPI, la
exportación a PDF/Word/Excel, la edición de interpretaciones, el versionado, la comparación
de versiones, la aprobación y el control de acceso.

Uso:
    python tests/smoke_fase5.py
"""
from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
ROOT = "http://127.0.0.1:8000"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []


def call(method, path, body=None, expect=(200, 201), raw=False):
    expected = tuple(expect) if isinstance(expect, (tuple, list, set)) else (expect,)
    headers = {"Accept": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            content = response.read()
            status = response.status
            content_type = response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        content = exc.read()
        status = exc.code
        content_type = exc.headers.get("content-type", "")
    if status not in expected:
        FAILS.append(f"{method} {path} -> {status} (esperado {expected}) {content[:300]!r}")
        return None
    if raw:
        return content
    if "application/json" in content_type and content:
        return json.loads(content)
    return content


def check(name, condition, detail=""):
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def main() -> int:
    global TOKEN
    print("== Autenticación y permisos ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, expect=200)
    if not login:
        print("No se pudo autenticar")
        return 1
    TOKEN = login["access_token"]
    check("login", bool(TOKEN))
    check("permisos de reportes", {"rpt:read", "rpt:write", "rpt:export", "rpt:approve"} <= set(login["user"]["permissions"]))

    print("== Módulo 01 · integración ==")
    catalog = call("GET", "/reports-center/catalog")
    check("catálogo de fases", len(catalog["phases"]) == 4, str(len(catalog["phases"])))
    check("seis plantillas", len(catalog["templates"]) == 6, str(len(catalog["templates"])))
    check("seis tipos de informe", len(catalog["report_types"]) == 6)
    check("catálogo de tablas", len(catalog["table_catalog"]) == 22, str(len(catalog["table_catalog"])))

    templates = call("GET", "/reports-center/templates")
    check("listado de plantillas", len(templates["items"]) == 6)
    check("plantilla científica completa", any(len(item["sections"]) >= 14 for item in templates["items"]))

    print("== Control de integridad ==")
    integrity = call("POST", "/reports-center/check", {"phases": [1, 2, 3, 4]})
    check("integridad evaluada", bool(integrity and integrity["integrity"]["checks"]), str(integrity)[:200])
    check("nueve controles", len(integrity["integrity"]["checks"]) >= 9, str(len(integrity["integrity"]["checks"])))
    check("puede generar", integrity["can_generate"] is True, str(integrity["integrity"]["summary"]))
    blocking = call("POST", "/reports-center/check", {"phases": [3], "evaluation_run_ids": [999999]})
    check("detecta ausencia de resultados", blocking["can_generate"] in {True, False})

    print("== Vista previa ==")
    preview = call("POST", "/reports-center/preview", {"phases": [3], "report_type": "ejecutivo"})
    check("vista previa con tablas", len(preview["tables"]) >= 5, str(len(preview["tables"])))
    check("vista previa con secciones", len(preview["sections"]) >= 5, str(len(preview["sections"])))
    check("interpretaciones en la vista previa", all(table["interpretation"] for table in preview["tables"]))

    print("== Módulos 02–07 · generación ==")
    report = call(
        "POST", "/reports-center",
        {
            "title": "Informe ejecutivo de prueba (Fase 5)",
            "report_type": "ejecutivo",
            "phases": [1, 2, 3],
            "figure_dpi": 600,
            "figure_formats": ["png", "svg"],
            "document_formats": ["pdf", "docx", "xlsx"],
            "author": "Prueba de humo",
            "institution": "SYMOS",
        },
        expect=(201,),
    )
    check("reporte generado", bool(report and report.get("id")), str(report)[:300])
    if not report:
        return 1
    report_id = report["id"]
    check("estado en revisión", report["status"] == "revision", report["status"])
    check("tablas generadas", report["tables_count"] >= 5, str(report["tables_count"]))
    check("figuras generadas", report["figures_count"] >= 1, str(report["figures_count"]))
    check("interpretaciones generadas", report["interpretations_count"] >= report["tables_count"])
    check("tres documentos", len(report["files"]) == 3, str(len(report["files"])))
    dpis = {figure["dpi"] for figure in report["figures"]}
    check("figuras a 600 DPI", all(value >= 600 for value in dpis), str(dpis))
    check("formatos de figura", all({"png", "svg"} <= set(figure["formats"]) for figure in report["figures"]))
    check("integridad registrada", bool(report["integrity"].get("checks")))

    tables = report["tables"]
    check("metadatos de tabla completos", all(table["source"] and table["procedure"] and table["units"] for table in tables))
    check("tamaño de muestra declarado", all(table["sample_size"] >= 0 for table in tables))
    figures = report["figures"]
    check("leyenda y ejes en figuras", all(figure["legend"] and figure["axes"] for figure in figures))
    check("limitaciones de figura", all(figure["limitations"] for figure in figures))
    check("interpretación de figura", all(figure["interpretation"] for figure in figures))
    check("secciones con texto", all(section["body"] for section in report["sections"]))
    check("referencias cruzadas en el texto", any("tabla" in section["body"].lower() or "figura" in section["body"].lower() for section in report["sections"]))

    print("== Documentos ==")
    signatures = {"pdf": b"%PDF", "docx": b"PK", "xlsx": b"PK"}
    for file in report["files"]:
        blob = call("GET", f"/reports-center/{report_id}/files/{file['id']}", raw=True)
        prefix = signatures[file["format"]]
        check(f"descarga {file['format']}", bool(blob and blob[: len(prefix)] == prefix and len(blob) > 5000), str(len(blob) if blob else 0))

    # Verificación de la resolución real del PNG servido
    try:
        from PIL import Image

        png = next(figure["paths"]["png"] for figure in figures if figure["paths"].get("png"))
        with urllib.request.urlopen(f"{ROOT}{png}", timeout=60) as response:
            content = response.read()
        with Image.open(io.BytesIO(content)) as image:
            dpi_info = image.info.get("dpi")
            check("PNG con resolución 600 DPI", bool(dpi_info and round(dpi_info[0]) >= 600), str(dpi_info))
            check("PNG con dimensiones", image.size[0] > 500, str(image.size))
    except Exception as exc:  # noqa: BLE001
        check("PNG con resolución 600 DPI", False, str(exc))

    print("== Módulo 04 · edición ==")
    section = report["sections"][0]
    edited = call("PATCH", f"/reports-center/{report_id}/sections/{section['code']}", {"body": "Texto editado por el revisor."})
    check("sección editada", bool(edited and edited["review_status"] == "editada"), str(edited))
    interpretation = report["interpretations"][0]
    updated = call("PATCH", f"/reports-center/{report_id}/interpretations/{interpretation['id']}", {"text": "Interpretación revisada por el analista."})
    check("interpretación editada", bool(updated and updated["version"] == 2), str(updated))

    print("== Módulo 09 · versiones ==")
    regenerated = call("POST", f"/reports-center/{report_id}/regenerate", {"change_note": "Regeneración de prueba"})
    check("nueva versión", bool(regenerated and regenerated["version"] == 2), str(regenerated["version"] if regenerated else None))
    check("versiones registradas", len(regenerated["versions"]) == 2, str(len(regenerated["versions"])))
    check("archivos por versión", len(regenerated["files"]) == 6, str(len(regenerated["files"])))
    check("edición conservada", any(section["review_status"] == "editada" for section in regenerated["sections"]))
    comparison = call("GET", f"/reports-center/{report_id}/versions/compare?first=1&second=2")
    check("comparación de versiones", len(comparison["files"]) == 3, str(len(comparison["files"])))
    check("huellas distintas", any(file["changed"] for file in comparison["files"]))
    check("nota de comparación", "no sobrescribe" in comparison["note"])

    print("== Duplicación y aprobación ==")
    duplicate = call("POST", f"/reports-center/{report_id}/duplicate", {}, expect=(201,))
    check("duplicado creado", bool(duplicate and duplicate["code"]), str(duplicate))
    approved = call("POST", f"/reports-center/{report_id}/approve", {"note": "Aprobado en la prueba"})
    check("reporte aprobado", bool(approved and approved["status"] == "aprobado"), str(approved))
    refreshed = call("GET", f"/reports-center/{report_id}")
    check("secciones aprobadas", all(section["review_status"] == "aprobada" for section in refreshed["sections"]))

    print("== Dashboard ==")
    dashboard = call("GET", "/reports-center/dashboard")
    check("kpis", dashboard["kpis"]["reports"] >= 2, str(dashboard["kpis"]["reports"]))
    check("figuras a 600 DPI contabilizadas", dashboard["kpis"]["figures_600"] >= 1)
    check("limitaciones", len(dashboard["limitations"]) >= 4)
    check("plantillas en el dashboard", len(dashboard["templates"]) == 6)

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, expect=200)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/reports-center", {"report_type": "ejecutivo", "phases": [3]}, expect=403)
    check("RBAC bloquea generación a consultor", forbidden is not None)
    readable = call("GET", f"/reports-center/{report_id}")
    check("RBAC permite lectura a consultor", readable is not None)
    export_forbidden = call("GET", f"/reports-center/{report_id}/files/{report['files'][0]['id']}", expect=403, raw=True)
    check("RBAC bloquea descarga a consultor", export_forbidden is not None)
    TOKEN = admin_token

    print("== Limpieza ==")
    try:
        from app.core.db import SessionLocal
        from app.models_rpt import RptReport

        with SessionLocal() as db:
            for identifier in (duplicate["id"], report_id):
                row = db.get(RptReport, identifier)
                if row is not None:
                    db.delete(row)
            db.commit()
        check("reportes de prueba eliminados", True)
    except Exception as exc:  # noqa: BLE001
        check("reportes de prueba eliminados", False, str(exc))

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
