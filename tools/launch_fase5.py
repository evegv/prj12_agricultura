"""Genera la evidencia real de la Fase 5 a través de la API.

Crea un informe científico completo (cuatro fases) y un informe ejecutivo, y resume sus
artefactos: tablas, figuras a 600 DPI, interpretaciones y documentos exportados.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
TOKEN = None


def call(method, path, body=None, expect=(200, 201)):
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
    except urllib.error.HTTPError as exc:
        content = exc.read()
        status = exc.code
    if status not in expect:
        raise SystemExit(f"{method} {path} -> {status}: {content[:400]!r}")
    return json.loads(content) if content else None


def summarize(report: dict) -> None:
    print(f"  código: {report['code']} · estado {report['status']} · v{report['version']}")
    print(f"  secciones: {len(report['sections'])} · tablas: {report['tables_count']} · figuras: {report['figures_count']} · interpretaciones: {report['interpretations_count']}")
    for file in report["files"]:
        print(f"    {file['format']:<5} {file['size']:>9} bytes · SHA {file['sha256'][:12]}")
    dpis = sorted({figure["dpi"] for figure in report["figures"]})
    formats = sorted({fmt for figure in report["figures"] for fmt in figure["formats"]})
    print(f"  figuras: dpi {dpis} · formatos {formats}")
    print(f"  integridad: {report['integrity'].get('summary')}")
    first = report["tables"][0]
    print(f"  primera tabla: {first['code']} {first['title']} · {len(first['rows'])} filas")
    print(f"  interpretación: {first['interpretation'][:150]}")


def main() -> int:
    global TOKEN
    TOKEN = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})["access_token"]

    check = call("POST", "/reports-center/check", {"phases": [1, 2, 3, 4]})
    print(f"== integridad ==\n  {check['integrity']['summary']} · puede generar: {check['can_generate']}")
    for item in check["integrity"]["checks"]:
        print(f"  {item['code']} {item['status']:<11} {item['detail'][:88]}")

    print("== informe científico (cuatro fases) ==")
    scientific = call("POST", "/reports-center", {
        "title": "Informe científico de resultados PRJ-12",
        "report_type": "cientifico",
        "phases": [1, 2, 3, 4],
        "figure_dpi": 600,
        "author": "Equipo PRJ-12",
        "institution": "Universidad Nacional Agraria",
    }, expect=(201,))
    summarize(scientific)

    print("== informe ejecutivo ==")
    executive = call("POST", "/reports-center", {
        "title": "Informe ejecutivo de resultados PRJ-12",
        "report_type": "ejecutivo",
        "phases": [1, 3],
        "figure_dpi": 600,
        "author": "Equipo PRJ-12",
        "institution": "Universidad Nacional Agraria",
    }, expect=(201,))
    summarize(executive)

    print("== dashboard ==")
    dashboard = call("GET", "/reports-center/dashboard")
    kpis = dashboard["kpis"]
    print(f"  reportes {kpis['reports']} · pdf {kpis['pdf']} · docx {kpis['docx']} · xlsx {kpis['xlsx']}")
    print(f"  tablas {kpis['tables']} · figuras {kpis['figures']} ({kpis['figures_600']} a 600 DPI) · interpretaciones {kpis['interpretations']}")
    for item in dashboard["interpretations"]:
        print(f"  [{item['id']}] {item['title']}: {item['text'][:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
