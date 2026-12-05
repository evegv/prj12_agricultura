"""Prueba de humo de la Fase 7 contra la API en ejecución.

Verifica el catálogo, la validación del espacio, la creación y ejecución real de un estudio,
el monitoreo, las visualizaciones, las exportaciones, la comparación y el control de acceso.

Uso:
    python tests/smoke_fase7.py
"""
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
    check("permisos optuna", {"optuna:read", "optuna:run", "optuna:export", "optuna:admin"} <= set(login["user"]["permissions"]))

    print("== Módulo 1 · catálogo ==")
    catalog = call("GET", "/optuna/catalog")
    check("objetivos registrados", len(catalog["objectives"]) >= 2, str(len(catalog["objectives"])))
    check("samplers", {item["value"] for item in catalog["samplers"]} == {"tpe", "random", "cmaes", "grid"})
    check("pruners", {item["value"] for item in catalog["pruners"]} == {"none", "median", "successive_halving", "hyperband"})
    check("métricas", len(catalog["metrics"]) >= 6, str(len(catalog["metrics"])))
    check("parametros sugeridos", any(item["suggested_params"] for item in catalog["objectives"]))
    check("nota de separación", any("esquema" in note for note in catalog["notes"]))

    print("== Validación del espacio de búsqueda ==")
    invalid = call("POST", "/optuna/studies", {
        "name": "Estudio inválido", "objective_code": "sklearn_proxy", "dataset_id": catalog["datasets"][0]["id"],
        "max_trials": 3, "search_space": [{"name": "x", "param_type": "float", "low": 5, "high": 1}],
    }, expect=(400,))
    check("rechaza rango invertido", bool(invalid and invalid.get("detail")), str(invalid)[:120])
    invalid_log = call("POST", "/optuna/studies", {
        "name": "Estudio inválido 2", "objective_code": "sklearn_proxy", "dataset_id": catalog["datasets"][0]["id"],
        "max_trials": 3, "search_space": [{"name": "opt", "param_type": "categorical", "choices": ["a"]}],
    }, expect=(400,))
    check("rechaza categórico con una opción", bool(invalid_log and invalid_log.get("detail")), str(invalid_log)[:120])

    print("== Módulos 1 y 2 · creación y ejecución ==")
    study = call("POST", "/optuna/studies", {
        "name": "Estudio de prueba de humo",
        "description": "Validación del flujo completo",
        "objective_code": "sklearn_proxy",
        "model_code": "efficientnet_b0",
        "dataset_id": catalog["datasets"][0]["id"],
        "metric": "f1_macro",
        "direction": "maximize",
        "max_trials": 6,
        "seed": 7,
        "sampler": "tpe",
        "sampler_params": {"n_startup_trials": 2},
        "pruner": "median",
        "pruner_params": {"n_startup_trials": 1, "n_warmup_steps": 1},
        "search_space": [
            {"name": "n_estimators", "param_type": "int", "low": 20, "high": 120},
            {"name": "max_depth", "param_type": "int", "low": 2, "high": 12},
            {"name": "min_samples_leaf", "param_type": "int", "low": 1, "high": 6},
            {"name": "max_features", "param_type": "categorical", "choices": ["sqrt", "log2"]},
        ],
    }, expect=(201,))
    check("estudio creado", bool(study and study.get("id")), str(study)[:200])
    if not study:
        return 1
    study_id = study["id"]
    check("parámetros persistidos", len(study["parameters"]) == 4, str(len(study["parameters"])))
    check("estado inicial", study["status"] in {"borrador", "en_cola"}, study["status"])

    started = call("POST", f"/optuna/studies/{study_id}/optimize", {})
    check("optimización iniciada", bool(started and started.get("started")), str(started))
    deadline = time.time() + 180
    detail = None
    while time.time() < deadline:
        time.sleep(2)
        detail = call("GET", f"/optuna/studies/{study_id}")
        if detail["status"] in {"completado", "detenido", "error"} and not detail["running_now"]:
            break
    check("estudio finalizado", detail["status"] == "completado", f"{detail['status']} · {detail.get('error_message')}")
    check("trials completados", detail["trials_done"] >= 5, str(detail["trials_done"]))
    check("mejor valor calculado", detail["best_value"] is not None, str(detail["best_value"]))
    check("sin errores", not detail["error_message"], detail["error_message"])
    check("eventos registrados", len(detail["logs"]) >= 2, str(len(detail["logs"])))

    print("== Módulo 2 · monitoreo ==")
    trials = call("GET", f"/optuna/studies/{study_id}/trials?page_size=10")
    check("listado de trials", trials["total"] >= 5, str(trials["total"]))
    check("estados informados", "COMPLETE" in trials["states"], str(trials["states"]))
    check("nota sobre pruning", "PRUNED" in trials["note"])
    first = trials["items"][0]
    trial_detail = call("GET", f"/optuna/studies/{study_id}/trials/{first['number']}")
    check("detalle del trial", bool(trial_detail and trial_detail["params"]), str(trial_detail)[:150])
    noted = call("POST", f"/optuna/studies/{study_id}/trials/{first['number']}/note", {"note": "Revisar estabilidad"})
    check("anotación guardada", bool(noted and noted["note"] == "Revisar estabilidad"))
    best = call("GET", f"/optuna/studies/{study_id}/best-trial")
    check("mejor trial", best["available"] is True and best["params"], str(best)[:150])

    print("== Módulo 3 · visualizaciones ==")
    plots = call("GET", f"/optuna/studies/{study_id}/plots")
    check("estadísticas", plots["statistics"]["complete"] >= 5)
    check("historia disponible", plots["history"]["available"] is True)
    check("importancia disponible", plots["importance"]["available"] is True, str(plots["importance"].get("reason")))
    check("paralelas disponibles", plots["parallel"]["available"] is True)
    check("edf disponible", plots["edf"]["available"] is True)
    check("ranking disponible", plots["ranking"]["available"] is True)
    check("dispersión disponible", plots["scatter"]["available"] is True, str(plots["scatter"].get("reason")))

    print("== Exportaciones ==")
    for fmt, signature in (("csv", b"\xef\xbb\xbf"), ("xlsx", b"PK"), ("json", b"{"), ("pdf", b"%PDF"), ("png", b"\x89PNG")):
        blob = call("GET", f"/optuna/studies/{study_id}/export?format={fmt}", raw=True)
        check(f"export {fmt}", bool(blob and blob[: len(signature)] == signature and len(blob) > 500),
              str(blob[:8] if blob else None))

    print("== Comparación y duplicación ==")
    duplicate = call("POST", f"/optuna/studies/{study_id}/duplicate", {}, expect=(201,))
    check("duplicado creado", bool(duplicate and duplicate["id"] != study_id), str(duplicate)[:120])
    comparison = call("GET", f"/optuna/compare?ids={study_id},{duplicate['id']}")
    check("comparación disponible", comparison["available"] is True)
    check("estudios comparables", comparison["comparable"] is True, str(comparison["warnings"]))
    check("filas de comparación", len(comparison["rows"]) == 2)

    print("== Seguimiento en tiempo real (SSE) ==")
    try:
        request = urllib.request.Request(
            f"{BASE}/optuna/studies/{study_id}/stream?token={TOKEN}", headers={"Accept": "text/event-stream"}
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            content_type = response.headers.get("content-type", "")
            chunk = response.read(200).decode("utf-8", errors="replace")
        check("SSE responde text/event-stream", "text/event-stream" in content_type, content_type)
        check("SSE emite datos", "data:" in chunk or "event:" in chunk, chunk[:80])
    except Exception as exc:  # noqa: BLE001
        check("SSE responde text/event-stream", False, str(exc))

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, expect=200)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/optuna/studies", {
        "name": "No permitido", "objective_code": "sklearn_proxy", "dataset_id": catalog["datasets"][0]["id"],
        "max_trials": 2, "search_space": [{"name": "x", "param_type": "int", "low": 1, "high": 5}],
    }, expect=(403,))
    check("RBAC bloquea creación a consultor", bool(forbidden and forbidden.get("detail")), str(forbidden)[:100])
    readable = call("GET", f"/optuna/studies/{study_id}")
    check("RBAC permite lectura a consultor", readable is not None)
    export_forbidden = call("GET", f"/optuna/studies/{study_id}/export?format=csv", expect=(403,))
    check("RBAC bloquea exportación a consultor", bool(export_forbidden and export_forbidden.get("detail")), str(export_forbidden)[:100])
    delete_forbidden = call("DELETE", f"/optuna/studies/{study_id}", expect=(403,))
    check("RBAC bloquea eliminación a consultor", bool(delete_forbidden and delete_forbidden.get("detail")), str(delete_forbidden)[:100])
    TOKEN = admin_token

    print("== Limpieza ==")
    removed = call("DELETE", f"/optuna/studies/{duplicate['id']}")
    check("duplicado eliminado", bool(removed and removed.get("deleted") == duplicate["id"]))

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
