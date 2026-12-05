"""Pruebas de los módulos añadidos: fuentes de datos, exportación y mantenimiento."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []


def call(method: str, path: str, body=None, expect=200, auth=True, raw=False, token=None):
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
            request_id = response.headers.get("x-request-id")
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status_code = exc.code
        content_type = exc.headers.get("content-type", "")
        request_id = exc.headers.get("x-request-id")
    if status_code != expect:
        FAILS.append(f"{method} {path} -> {status_code} (esperado {expect}) {payload[:300]!r}")
        return None
    if raw:
        return payload
    if "application/json" in content_type and payload:
        parsed = json.loads(payload)
        if isinstance(parsed, dict):
            parsed["_request_id"] = request_id
        return parsed
    return payload


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def main() -> int:
    global TOKEN
    suffix = str(int(time.time()))[-6:]

    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    check("login", bool(login and login.get("access_token")), str(login)[:200])
    if not login:
        return 1
    TOKEN = login["access_token"]
    check("permisos nuevos en el token", {"datasets:read", "exports:generate", "maintenance:run"} <= set(login["user"]["permissions"]))

    # --- Fuentes de datos -------------------------------------------------
    datasets = call("GET", "/datasets?page_size=20")
    check("catálogo de fuentes", datasets and datasets["total"] >= 5, str(datasets)[:200])
    summary = call("GET", "/datasets/summary")
    check("resumen de fuentes", summary and summary["total"] >= 5 and "by_type" in summary)
    check("fuentes declaran licencia", all(item["license"] for item in datasets["items"]))
    check("fuentes declaran procedencia", all(item["provider"] for item in datasets["items"]))
    pending = [item for item in datasets["items"] if not item["is_incorporated"]]
    check("fuentes no incorporadas identificadas", len(pending) >= 1, str(pending)[:120])

    created = call(
        "POST",
        "/datasets",
        {
            "code": f"prueba-{suffix}",
            "name": "Fuente de prueba automatizada",
            "provider": "Equipo de pruebas",
            "source_type": "derivado",
            "license": "Uso interno de pruebas",
            "coverage_period": f"2026-{suffix}",
            "variables": ["variable_a", "variable_b"],
            "quality_status": "parcial",
            "is_incorporated": False,
        },
        expect=201,
    )
    check("registrar fuente", created and created["code"].startswith("prueba-"), str(created)[:200])

    duplicate = call(
        "POST",
        "/datasets",
        {
            "code": f"prueba-{suffix}",
            "name": "Duplicada",
            "provider": "Equipo de pruebas",
            "source_type": "derivado",
            "license": "Uso interno",
        },
        expect=409,
    )
    check("código de fuente duplicado rechazado", duplicate is not None)

    updated = call(
        "PATCH",
        f"/datasets/{created['id']}",
        {"quality_status": "verificado", "is_incorporated": True},
    )
    check("actualizar fuente", updated and updated["quality_status"] == "verificado" and updated["is_incorporated"])
    variables = call("GET", f"/datasets/{created['id']}/variables")
    check("variables documentadas", variables and variables["variables"] == ["variable_a", "variable_b"])

    # --- Exportación de tablas a Excel -----------------------------------
    catalog = call("GET", "/exports")
    check("catálogo de exportaciones", catalog and len(catalog) >= 10, str(catalog)[:150])

    for kind in ("productores", "eventos", "riesgos", "auditoria"):
        blob = call("GET", f"/exports/{kind}", raw=True)
        check(f"exportación {kind}", blob is not None and blob[:2] == b"PK", f"{len(blob) if blob else 0} bytes")

    filtered = call("GET", "/exports/riesgos?risk_level=critico", raw=True)
    check("exportación con filtros", filtered is not None and filtered[:2] == b"PK")

    unknown_export = call("GET", "/exports/no-existe", expect=404)
    check("exportación inexistente rechazada", unknown_export is not None)

    # --- Mantenimiento ----------------------------------------------------
    status = call("GET", "/maintenance/status")
    check("estado de mantenimiento", status and "plots_total" in status and "open_alerts" in status)
    result = call("POST", "/maintenance/run?stale_days=90&limit=20")
    check("mantenimiento ejecutado", result and "plots_evaluated" in result, str(result)[:250])
    check("mantenimiento devuelve duración", result and result["details"]["duration_seconds"] >= 0)

    # --- Manejo de errores y trazabilidad de la petición ------------------
    invalid = call("GET", "/producers?page=0", expect=422)
    check("validación devuelve 422", invalid is not None)
    check("respuesta de validación incluye request_id", bool(invalid and invalid.get("_request_id")), str(invalid)[:200])

    missing = call("GET", "/producers/999999", expect=404)
    check("recurso inexistente devuelve 404", missing is not None)

    # --- Panel con la nueva serie ----------------------------------------
    dashboard = call("GET", "/dashboard")
    check("panel incluye evolución de registros", dashboard and len(dashboard["records_by_month"]) == 12)
    check(
        "serie con las tres métricas",
        dashboard and {"producers", "plots", "risk_assessments"} <= set(dashboard["records_by_month"][0]),
    )

    # --- RBAC sobre los módulos nuevos -----------------------------------
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, auth=False)
    consultant_token = consultant["access_token"]
    readable = call("GET", "/datasets", token=consultant_token)
    check("consultor puede leer fuentes", readable is not None)
    forbidden = call("POST", "/datasets", {"code": f"x-{suffix}", "name": "No permitido", "provider": "x", "source_type": "real", "license": "x"}, expect=403, token=consultant_token)
    check("consultor no puede registrar fuentes", forbidden is not None)
    forbidden_export = call("GET", "/exports/productores", expect=403, token=consultant_token)
    check("consultor no puede exportar tablas", forbidden_export is not None)
    forbidden_maint = call("POST", "/maintenance/run", expect=403, token=consultant_token)
    check("consultor no puede ejecutar mantenimiento", forbidden_maint is not None)

    print(f"\nPRUEBAS OK: {len(PASSES)}")
    if FAILS:
        print(f"\nFALLOS: {len(FAILS)}")
        for item in FAILS:
            print(" -", item)
        return 1
    print("Todas las verificaciones pasaron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
