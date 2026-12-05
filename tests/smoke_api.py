"""Prueba de humo de extremo a extremo contra la API en ejecución."""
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


def call(method: str, path: str, body=None, expect=200, auth=True, raw=False):
    url = f"{BASE}{path}"
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if auth and TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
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


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def main() -> int:
    global TOKEN
    # Sufijo único por ejecución: evita chocar con restricciones de unicidad
    suffix = str(int(time.time()))[-6:]

    health = call("GET", "/health", auth=False)
    check("health", health and health.get("database", {}).get("connected"), str(health))

    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    check("login", bool(login and login.get("access_token")), str(login)[:200])
    if not login:
        return 1
    TOKEN = login["access_token"]
    check("login devuelve permisos", len(login["user"]["permissions"]) > 0)
    check("login rol", login["user"]["role"]["code"] == "admin_general")

    me = call("GET", "/auth/me")
    check("perfil", me and me["email"] == "admin@symos.pe")

    bad = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "incorrecta"}, expect=401, auth=False)
    check("login rechazado", bad is not None)

    dashboard = call("GET", "/dashboard")
    check("dashboard", dashboard and dashboard["kpis"]["plots"] > 0, str(dashboard)[:200])
    check("dashboard series", len(dashboard["events_by_month"]) == 12)

    catalogs = call("GET", "/meta/catalogs")
    check("catálogos", catalogs and len(catalogs["event_types"]) == 9)

    producers = call("GET", "/producers?page_size=5")
    check("productores", producers and producers["total"] > 40, str(producers)[:120])

    new_producer = call(
        "POST",
        "/producers",
        {
            "full_name": "Productor de Prueba Automatizada",
            "doc_type": "DNI",
            "doc_number": f"9{suffix}001",
            "department": "Ucayali",
            "province": "Coronel Portillo",
            "district": "Campo Verde",
            "latitude": -8.48,
            "longitude": -74.80,
            "total_area_ha": 12.5,
        },
        expect=201,
    )
    check("crear productor", new_producer and new_producer["code"].startswith("PRD-"), str(new_producer)[:200])

    duplicate = call(
        "POST",
        "/producers",
        {
            "full_name": "Duplicado",
            "doc_number": f"9{suffix}001",
            "department": "Ucayali",
            "province": "Coronel Portillo",
            "district": "Campo Verde",
        },
        expect=409,
    )
    check("documento duplicado rechazado", duplicate is not None)

    unit = call(
        "POST",
        "/farm-units",
        {
            "producer_id": new_producer["id"],
            "code": f"UP-TEST-{suffix}",
            "name": "Unidad de prueba",
            "department": "Ucayali",
            "province": "Coronel Portillo",
            "district": "Campo Verde",
            "latitude": -8.48,
            "longitude": -74.80,
            "total_area_ha": 12.5,
        },
        expect=201,
    )
    check("crear unidad", unit and unit["id"], str(unit)[:200])

    plot = call(
        "POST",
        "/plots",
        {
            "farm_unit_id": unit["id"],
            "code": f"LOTE-TEST-{suffix}",
            "name": "Lote de prueba",
            "crop": "cacao",
            "area_ha": 3.5,
            "latitude": -8.481,
            "longitude": -74.801,
            "harvest_year": 2024,
        },
        expect=201,
    )
    check("crear lote", plot and plot["qr_token"], str(plot)[:250])
    check("lote trazabilidad inicial", plot and plot["traceability_status"] == "incompleta")

    for event_type, day in (("siembra", "2024-01-15"), ("cosecha", "2024-07-20"), ("transporte", "2024-08-05")):
        event = call(
            "POST",
            "/events",
            {
                "plot_id": plot["id"],
                "event_type": event_type,
                "event_date": day,
                "responsible": "Operador de prueba",
                "quantity_kg": 1200 if event_type == "cosecha" else None,
                "is_verified": True,
            },
            expect=201,
        )
        check(f"evento {event_type}", event and event["id"], str(event)[:150])

    for doc_type in ("origen", "propiedad"):
        document = call(
            "POST",
            "/documents",
            {
                "plot_id": plot["id"],
                "doc_type": doc_type,
                "title": f"Documento {doc_type} de prueba",
                "issued_date": "2024-01-01",
                "expiry_date": "2099-12-31",
                "status": "validado",
            },
            expect=201,
        )
        check(f"documento {doc_type}", document and document["id"])

    refreshed = call("GET", f"/plots/{plot['id']}")
    check("trazabilidad completa tras eventos y documentos", refreshed and refreshed["traceability_status"] == "completa", str(refreshed)[:250])

    timeline = call("GET", f"/plots/{plot['id']}/timeline")
    check("línea de tiempo", timeline and len(timeline["nodes"]) >= 6, str(len(timeline["nodes"]) if timeline else None))

    risk = call("POST", f"/risks/evaluate/{plot['id']}")
    check("evaluación de riesgo", risk and risk["risk_level"] in {"bajo", "medio", "alto", "critico"}, str(risk)[:250])
    check("factores explicados", risk and len(risk["factors"]) >= 3)
    check("evidencia", risk and "forest_loss_rate" in risk["evidence"])

    prediction = call("POST", f"/ml/predict/{plot['id']}")
    check("predicción ML", prediction and 0 <= prediction["inconsistency_probability"] <= 1, str(prediction)[:250])
    check("explicación local", prediction and len(prediction["top_factors"]) >= 3)

    ml_summary = call("GET", "/ml/summary")
    check("modelo activo", ml_summary and ml_summary.get("available"), str(ml_summary)[:200])
    check("cinco modelos", ml_summary and len(ml_summary["models"]) == 5)
    check("figuras", ml_summary and len(ml_summary.get("figures", [])) >= 6)

    eda = call("GET", "/ml/eda")
    check("EDA", eda and eda["rows"] > 100)

    qr_payload = call("GET", f"/qr/plot/{plot['id']}/payload")
    check("payload QR firmado", qr_payload and qr_payload["s"], str(qr_payload)[:200])

    image = call("GET", f"/qr/plot/{plot['id']}", raw=True)
    check("imagen QR", image and image[:4] == b"\x89PNG", str(image[:8] if image else None))

    # verificación pública con y sin firma
    public = call("GET", f"/public/verify/{plot['qr_token']}?sig={qr_payload['s']}", auth=False)
    check("verificación pública", public and public["valid"] and public["plot_code"] == f"LOTE-TEST-{suffix}", str(public)[:200])
    check("verificación oculta datos personales", public and "responsible" not in json.dumps(public["events"]))

    tampered = call("GET", f"/public/verify/{plot['qr_token']}?sig={'0' * 32}", expect=400, auth=False)
    check("firma alterada rechazada", tampered is not None)

    alerts = call("POST", "/alerts/generate?limit=50")
    check("generación de alertas", alerts is not None and "created" in alerts)

    alert_list = call("GET", "/alerts?page_size=5")
    check("listar alertas", alert_list is not None and "total" in alert_list)

    risks = call("GET", "/risks?page_size=5")
    check("listar riesgos", risks and risks["total"] > 0)
    if risks and risks["items"]:
        assessment_id = risks["items"][0]["id"]
        reviewed = call("POST", f"/risks/{assessment_id}/review", {"status": "descartado", "reviewer_note": "Prueba automatizada"})
        check("revisión humana", reviewed and reviewed["status"] == "descartado")

    risk_summary = call("GET", "/risks/summary")
    check("resumen de riesgos", risk_summary and "by_level" in risk_summary)

    # reportes en los tres formatos
    for kind, fmt in (("ejecutivo", "pdf"), ("productores", "docx"), ("riesgos", "xlsx")):
        report = call("POST", "/reports", {"kind": kind, "fmt": fmt, "filters": {}}, expect=201)
        check(f"reporte {kind}.{fmt}", report and report.get("download_url"), str(report)[:200])
        if report:
            blob = call("GET", f"/reports/{report['id']}/download", raw=True)
            check(f"descarga {fmt}", blob and len(blob) > 3000, f"{len(blob) if blob else 0} bytes")
            if fmt == "pdf":
                check("PDF válido", blob[:4] == b"%PDF")

    audit = call("GET", "/audit?page_size=5")
    check("bitácora", audit and audit["total"] > 10)
    verify = call("GET", "/audit/verify")
    check("cadena de auditoría íntegra", verify and verify["valid"], str(verify)[:300])

    stats = call("GET", "/audit/stats")
    check("estadísticas de auditoría", stats and stats["total"] > 0)

    users = call("GET", "/users?page_size=10")
    check("usuarios", users and users["total"] >= 7)
    roles = call("GET", "/roles")
    check("roles", roles and len(roles) == 7)

    new_user = call(
        "POST",
        "/users",
        {
            "email": f"prueba.auto.{suffix}@symos.pe",
            "full_name": "Usuario de Prueba",
            "password": "PruebaSegura2025",
            "role_id": [r for r in roles if r["code"] == "consultor"][0]["id"],
            "must_change_password": True,
        },
        expect=201,
    )
    check("crear usuario", new_user and new_user["role"]["code"] == "consultor")

    # el rol consultor no puede escribir
    call("POST", "/auth/logout")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, auth=False)
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/producers", {"full_name": "No permitido", "doc_number": f"8{suffix}002", "department": "Ucayali", "province": "Coronel Portillo", "district": "Campo Verde"}, expect=403)
    check("RBAC bloquea escritura a consultor", forbidden is not None)
    readable = call("GET", "/plots?page_size=1")
    check("RBAC permite lectura a consultor", readable is not None)

    TOKEN = None
    anonymous = call("GET", "/plots", expect=401, auth=False)
    check("endpoint protegido sin token", anonymous is not None)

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
