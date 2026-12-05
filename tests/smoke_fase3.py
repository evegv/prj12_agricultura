"""Prueba de humo de la Fase 3 contra la API en ejecución.

Verifica la recuperación de experimentos, la creación de la evaluación, las métricas
(con comprobación independiente contra scikit-learn), las matrices, las curvas, las
pruebas estadísticas, el ranking, la explicabilidad y los cuatro formatos de reporte.

Uso:
    python tests/smoke_fase3.py
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

import numpy as np
from sklearn.metrics import accuracy_score, f1_score

BASE = "http://127.0.0.1:8000/api"
ROOT = "http://127.0.0.1:8000"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []


def call(method: str, path: str, body=None, expect=200, auth=True, raw=False):
    expected = tuple(expect) if isinstance(expect, (tuple, list, set)) else (expect,)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    if auth and TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            payload = response.read()
            status = response.status
            content_type = response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
        content_type = exc.headers.get("content-type", "")
    if status not in expected:
        FAILS.append(f"{method} {path} -> {status} (esperado {expected}) {payload[:300]!r}")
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
    print("== Autenticación y permisos ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, auth=False)
    if not login:
        print("No se pudo autenticar")
        return 1
    TOKEN = login["access_token"]
    check("login", bool(TOKEN))
    check("permisos de evaluación", {"eval:read", "eval:run", "eval:explain", "eval:export"} <= set(login["user"]["permissions"]))

    print("== Módulo 01 · recuperación de experimentos ==")
    candidates = call("GET", "/evaluation/candidates")
    check("catálogo de experimentos", bool(candidates and candidates["items"]), str(candidates)[:200])
    ready = [item for item in (candidates or {}).get("items", []) if item["ready"]]
    check("al menos tres experimentos evaluables", len(ready) >= 3, str(len(ready)))
    check("cada experimento tiene cinco folds", all(len(item["folds"]) == 5 for item in ready), str([item["folds"] for item in ready]))

    experiment_ids = [item["experiment_id"] for item in ready[:3]]
    audit = call("POST", "/evaluation/audit", {"experiment_ids": experiment_ids})
    check("auditoría sin bloqueos", bool(audit and not audit["problems"]), str(audit)[:200])
    check("particiones comparables", bool(audit and audit["same_folds"]))

    print("== Módulos 02–04 · creación de la evaluación ==")
    created = call(
        "POST", "/evaluation/runs",
        {"experiment_ids": experiment_ids, "name": "Evaluación de prueba de humo", "alpha": 0.05, "bootstrap": 500},
        expect=(201,),
    )
    check("crear evaluación", bool(created and created.get("run")), str(created)[:200])
    if not created:
        return 1
    run_id = created["run"]["id"]
    table = created.get("table", [])
    check("tres modelos evaluados", len(table) == 3, str(len(table)))
    check("kpis calculados", bool(created["kpis"]["mean_f1_macro"] is not None))
    check("ranking generado", len(created.get("ranking", [])) == 3, str(len(created.get("ranking", []))))
    check("recomendación única", sum(1 for row in created["ranking"] if row["recommended"]) == 1)
    check("interpretaciones automáticas", len(created.get("interpretations", [])) >= 4, str(len(created.get("interpretations", []))))
    check("limitaciones declaradas", len(created.get("limitations", [])) >= 4)

    print("== Resultados y verificación independiente ==")
    results = call("GET", f"/evaluation/runs/{run_id}/results")
    check("resultados completos", bool(results and len(results["models"]) == 3), str(len(results["models"]) if results else 0))
    best = results["models"][0]
    metrics_pooled = best["metrics_pooled"]
    check("bloque de 19 métricas", len(metrics_pooled) >= 17, str(len(metrics_pooled)))
    check("métricas clave presentes", {"accuracy", "f1_macro", "balanced_accuracy", "kappa", "mcc"} <= set(metrics_pooled))

    total_support = sum(row["support"] for row in best["classes"])
    check("soporte por clase", total_support == best["predictions"], f"{total_support} vs {best['predictions']}")
    pooled_confusion = next(item for item in best["confusion"] if item["scope"] == "pooled")
    matrix = np.asarray(pooled_confusion["matrix"])
    check("matriz suma las predicciones", int(matrix.sum()) == best["predictions"], str(int(matrix.sum())))
    check("matriz normalizada", all(abs(sum(row) - 1) < 1e-3 for row in pooled_confusion["normalized"]))
    check("curvas ROC por clase", len(best["roc"]) >= 2 * len(results["classes"]), str(len(best["roc"])))
    check("curvas PR por clase", len(best["pr"]) >= 2 * len(results["classes"]), str(len(best["pr"])))
    check("intervalos de confianza", len(best["ci"]) >= 4, str(len(best["ci"])))

    # Comprobación independiente: recalcular accuracy y F1 macro desde las predicciones de la Fase 2.
    predictions = call("GET", f"/training/experiments/{best['experiment_id']}/predictions?limit=1000")
    if predictions and predictions["items"]:
        y_true = [row["real"] for row in predictions["items"]]
        y_pred = [row["predicted"] for row in predictions["items"]]
        classes = sorted(set(y_true))
        index = {name: position for position, name in enumerate(classes)}
        expected_accuracy = accuracy_score([index[v] for v in y_true], [index[v] for v in y_pred])
        expected_f1 = f1_score([index[v] for v in y_true], [index[v] for v in y_pred], average="macro", zero_division=0)
        check(
            "accuracy coincide con sklearn",
            abs(expected_accuracy - metrics_pooled["accuracy"]) < 1e-3,
            f"{expected_accuracy} vs {metrics_pooled['accuracy']}",
        )
        check(
            "F1 macro coincide con sklearn",
            abs(expected_f1 - metrics_pooled["f1_macro"]) < 1e-3,
            f"{expected_f1} vs {metrics_pooled['f1_macro']}",
        )

    print("== Módulos 05–06 · estadística y errores ==")
    statistics = call("GET", f"/evaluation/runs/{run_id}/statistics")
    kinds = [test["kind"] for test in statistics["tests"]]
    check("pruebas de normalidad", kinds.count("normalidad") == 3, str(kinds.count("normalidad")))
    check("prueba global de Friedman", kinds.count("global") == 1)
    check("pruebas pareadas", kinds.count("pairwise") == 3, str(kinds.count("pairwise")))
    check("pruebas de McNemar", kinds.count("mcnemar") == 3, str(kinds.count("mcnemar")))
    check("post hoc de Nemenyi", kinds.count("posthoc") >= 1, str(kinds.count("posthoc")))
    friedman = next(test for test in statistics["tests"] if test["kind"] == "global")
    check("Friedman con grados de libertad", friedman["df"] == 2, str(friedman["df"]))
    check("Friedman con interpretación", bool(friedman["interpretation"]))
    wilcoxon = [test for test in statistics["tests"] if test["kind"] == "pairwise"]
    check(
        "Wilcoxon con p ajustado",
        all(test["p_adjusted"] is not None for test in wilcoxon),
        str([test["p_adjusted"] for test in wilcoxon]),
    )
    check(
        "p mínimo de Wilcoxon respetado",
        all(test["p_value"] is None or test["p_value"] >= 0.0624 for test in wilcoxon),
        str([test["p_value"] for test in wilcoxon]),
    )
    mcnemar = [test for test in statistics["tests"] if test["kind"] == "mcnemar"]
    check("McNemar informa discordancias", all("a_only" in (test["details"] or {}) for test in mcnemar))

    labels = pooled_confusion["labels"]
    errors = call(
        "GET",
        f"/evaluation/runs/{run_id}/errors?experiment_id={best['experiment_id']}&real={labels[0]}&predicted={labels[0]}",
    )
    check("inspección de una celda", bool(errors and errors["total"] == pooled_confusion["matrix"][0][0]), str(errors["total"] if errors else None))

    print("== Módulo 08 · ranking y selección ==")
    ranking = call("GET", f"/evaluation/runs/{run_id}/ranking?w_f1=0&w_balanced=0&w_auc=0&w_pr=0&w_stability=0&w_speed=1&w_size=0&w_interp=0")
    check("ranking con ponderaciones", bool(ranking and len(ranking["items"]) == 3), str(ranking)[:200])
    if ranking:
        fastest = min(table, key=lambda item: item["inference_ms"] or 1e9)
        check("con peso en velocidad gana el más rápido", ranking["items"][0]["experiment_id"] == fastest["experiment_id"], str(ranking["items"][0]))
    selected = call("POST", f"/evaluation/runs/{run_id}/select", {"weights": {"f1_macro": 0.5, "speed": 0.5}})
    check("guardar recomendación", bool(selected and selected["ranking"][0]["recommended"]), str(selected)[:150])

    print("== Módulo 06 · explicabilidad ==")
    explanation = call("POST", f"/evaluation/runs/{run_id}/explain", {"experiment_id": best["experiment_id"], "method": "grad_cam"})
    check("Grad-CAM", bool(explanation and explanation["overlay_path"]), str(explanation)[:200])
    if explanation:
        with urllib.request.urlopen(f"{ROOT}{explanation['overlay_path']}", timeout=60) as response:
            check("imagen de superposición servida", response.status == 200 and len(response.read()) > 1000)
        check("regiones identificadas", bool(explanation["regions"]))
        check("advertencias XAI", isinstance(explanation["warnings"], list))
    integrated = call("POST", f"/evaluation/runs/{run_id}/explain", {"experiment_id": best["experiment_id"], "method": "integrated_gradients"})
    check("Integrated Gradients", bool(integrated and integrated["heatmap_path"]))
    stored = call("GET", f"/evaluation/runs/{run_id}/explanations")
    check("explicaciones almacenadas", bool(stored and stored["total"] >= 2), str(stored["total"] if stored else None))

    print("== Módulo 09 · reportes ==")
    for fmt, prefix in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("csv", None), ("json", b"{")):
        blob = call("GET", f"/evaluation/runs/{run_id}/report?format={fmt}", raw=True)
        if prefix is None:
            check(f"reporte {fmt}", bool(blob and len(blob) > 500), str(len(blob) if blob else 0))
        else:
            check(f"reporte {fmt}", bool(blob and blob[: len(prefix)] == prefix), str(blob[:8] if blob else None))

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, auth=False)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/evaluation/runs", {"experiment_ids": experiment_ids}, expect=403)
    check("RBAC bloquea creación a consultor", forbidden is not None)
    readable = call("GET", f"/evaluation/runs/{run_id}")
    check("RBAC permite lectura a consultor", readable is not None)
    TOKEN = admin_token

    print("== Limpieza ==")
    try:
        from app.core.db import SessionLocal
        from app.models_eval import EvalRun

        with SessionLocal() as db:
            row = db.get(EvalRun, run_id)
            if row is not None:
                db.delete(row)
                db.commit()
        check("evaluación de prueba eliminada", True)
    except Exception as exc:  # noqa: BLE001
        check("evaluación de prueba eliminada", False, str(exc))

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
