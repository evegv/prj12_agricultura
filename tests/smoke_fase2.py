"""Prueba de humo de la Fase 2 contra la API en ejecución.

Verifica el catálogo de modelos, la comprobación del dataset, los resultados de un
experimento real ya ejecutado (5 folds externos), la explicabilidad, los reportes y
el control de permisos. No lanza un entrenamiento completo: reutiliza los
experimentos completados y, para probar la cancelación, duplica uno y lo cancela.

Uso:
    python tests/smoke_fase2.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
ROOT = "http://127.0.0.1:8000"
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
        with urllib.request.urlopen(request, timeout=300) as response:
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
    print("== Autenticación ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    if not login:
        print("No se pudo autenticar")
        return 1
    TOKEN = login["access_token"]
    check("login", bool(TOKEN))
    check("permisos de entrenamiento", "training:write" in login["user"]["permissions"])

    print("== Módulo 01 · catálogo de arquitecturas ==")
    catalog = call("GET", "/training/catalog")
    check("catálogo de modelos", bool(catalog and len(catalog["models"]) >= 5), str(len(catalog["models"]) if catalog else 0))
    codes = {item["code"] for item in (catalog or {}).get("models", [])}
    check("cinco arquitecturas exigidas", {"resnet50", "efficientnet_b0", "mobilenet_v3_large", "densenet121", "convnext_tiny"} <= codes, str(sorted(codes)))
    check("torch disponible", bool(catalog and catalog["runtime"].get("torch")), str((catalog or {}).get("runtime")))
    check("optuna disponible", bool(catalog and catalog["runtime"].get("optuna")))

    print("== Dataset de la Fase 1 ==")
    feasibility = call("GET", "/training/datasets/2/feasibility?outer_folds=5&inner_folds=3&min_class_samples=5")
    check("comprobación del dataset", bool(feasibility and feasibility["ok"]), str(feasibility)[:200])
    check("clases utilizables", bool(feasibility and feasibility["usable_classes"] >= 2), str(feasibility["usable_classes"] if feasibility else None))
    check("advertencia de grupos", bool(feasibility and feasibility["warnings"]), str(feasibility["warnings"])[:200] if feasibility else "")

    print("== Módulo 03/04 · experimentos ejecutados ==")
    listing = call("GET", "/training/experiments?page_size=20")
    check("listar experimentos", bool(listing and listing["total"] >= 1), str(listing)[:200])
    completed = [item for item in (listing or {}).get("items", []) if item["status"] == "completado"]
    check("experimentos completados", bool(completed), str(len(completed)))
    if not completed:
        return 1
    experiment = completed[0]
    experiment_id = experiment["id"]
    check("cinco folds externos", len(experiment["fold_results"]) == 5, str(len(experiment["fold_results"])))
    check("métricas agregadas", bool(experiment["metrics_agg"]["metrics"]["f1_macro"]["mean"] is not None))
    check("configuración persistida", bool(experiment["config"]["nested_cv"]["outer_folds"] == 5))
    check("entorno registrado", bool(experiment["environment"].get("torch")))

    progress = call("GET", f"/training/experiments/{experiment_id}/progress")
    check("progreso", bool(progress and progress["progress"] == 100.0), str(progress)[:150])

    metrics = call("GET", f"/training/experiments/{experiment_id}/metrics")
    check("series de entrenamiento", bool(metrics and metrics["folds"]), str(metrics)[:150])
    check("trials de Optuna registrados", bool(metrics and metrics["trials_total"] >= 1), str(metrics["trials_total"] if metrics else 0))

    print("== Módulo 07 · resultados y figuras ==")
    results = call("GET", f"/training/experiments/{experiment_id}/results")
    check("resultados externos", bool(results and len(results["folds"]) == 5), str(len(results["folds"]) if results else 0))
    check("matriz de confusión", bool(results and results["confusion"] and len(results["confusion"]) >= 2))
    check("curvas ROC", bool(results and results["curves"]["roc"]), str(list((results or {}).get("curves", {}).get("roc", {}))[:5]))
    check("interpretaciones automáticas", bool(results and len(results["interpretations"]) >= 4), str(len(results["interpretations"]) if results else 0))
    check("figuras con ficha", bool(results and results["figures"] and results["figures"][0]["procedure"]))
    check("checkpoints", bool(results and len(results["checkpoints"]) == 5), str(len(results["checkpoints"]) if results else 0))

    print("== Reportes ==")
    for fmt, prefix in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("csv", None)):
        blob = call("GET", f"/training/experiments/{experiment_id}/report?format={fmt}", raw=True)
        if prefix is None:
            check(f"reporte {fmt}", bool(blob and len(blob) > 300), str(len(blob) if blob else 0))
        else:
            check(f"reporte {fmt}", bool(blob and blob[:2 if fmt == 'xlsx' else 4] == prefix), str(blob[:4] if blob else None))

    print("== Módulo 06 · explicabilidad ==")
    explanation = call("POST", f"/training/experiments/{experiment_id}/explain", {"method": "grad_cam"})
    check("Grad-CAM", bool(explanation and explanation["overlay_path"]), str(explanation)[:200])
    if explanation:
        check("regiones identificadas", bool(explanation["top_regions"]), str(explanation["top_regions"])[:150])
        check("interpretación en lenguaje natural", bool(explanation["interpretation"] and len(explanation["interpretation"]) > 60))
        with urllib.request.urlopen(f"{ROOT}{explanation['overlay_path']}", timeout=60) as response:
            check("imagen de superposición servida", response.status == 200 and len(response.read()) > 1000)
        detail = call("GET", f"/training/experiments/{experiment_id}/explanations")
        check("explicaciones almacenadas", bool(detail and detail["total"] >= 1), str(detail)[:150])
    integrated = call("POST", f"/training/experiments/{experiment_id}/explain", {"method": "integrated_gradients"})
    check("Integrated Gradients", bool(integrated and integrated["heatmap_path"]), str(integrated)[:200])

    print("== Módulo 08 · repositorio y comparación ==")
    predictions = call("GET", f"/training/experiments/{experiment_id}/predictions?limit=20")
    check("predicciones externas", bool(predictions and predictions["items"]), str(predictions)[:150])
    logs = call("GET", f"/training/experiments/{experiment_id}/logs")
    check("registros del entrenamiento", bool(logs and logs["items"]), str(len(logs["items"]) if logs else 0))
    if len(completed) >= 2:
        comparison = call("GET", f"/training/compare?ids={completed[0]['id']},{completed[1]['id']}")
        check("comparación de experimentos", bool(comparison and len(comparison["items"]) == 2), str(comparison)[:200])
        check("conclusión automática", bool(comparison and comparison["conclusion"]))

    print("== Cancelación ==")
    duplicate = call("POST", f"/training/experiments/{experiment_id}/duplicate", {"name": "Copia cancelada de prueba"}, expect=201)
    check("duplicar experimento", bool(duplicate and duplicate["id"]), str(duplicate)[:200])
    if duplicate:
        time.sleep(3)
        cancelled = call("POST", f"/training/experiments/{duplicate['id']}/cancel", {})
        check("cancelar experimento", bool(cancelled and cancelled["cancelled"]), str(cancelled)[:200])
        final = None
        for _ in range(20):
            time.sleep(3)
            final = call("GET", f"/training/experiments/{duplicate['id']}/progress")
            if final and final["terminal"]:
                break
        check(
            "estado cancelado",
            bool(final and final["status"] in {"cancelado", "error"}),
            str(final["status"] if final else None),
        )
        # Limpieza: se elimina la copia de prueba para no dejar residuos
        try:
            from app.core.db import SessionLocal
            from app.models_ml import MLExperiment

            with SessionLocal() as db:
                row = db.get(MLExperiment, duplicate["id"])
                if row is not None:
                    db.delete(row)
                    db.commit()
        except Exception:  # noqa: BLE001
            pass

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, auth=False)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/training/experiments", {"name": "No permitido", "dataset_id": 2, "model": "resnet50"}, expect=403)
    check("RBAC bloquea creación a consultor", forbidden is not None)
    readable = call("GET", "/training/catalog")
    check("RBAC permite lectura a consultor", readable is not None)
    TOKEN = admin_token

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
