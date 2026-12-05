"""Genera la evidencia real de la Fase 7 a través de la API.

Crea (si no existen) dos estudios: uno con TPE y otro con muestreo aleatorio, ejecuta la
optimización, resume los resultados y genera las exportaciones.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
TOKEN = None


def call(method, path, body=None, expect=(200, 201), raw=False):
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
    if status not in (expect if isinstance(expect, tuple) else (expect,)):
        raise SystemExit(f"{method} {path} -> {status}: {content[:300]!r}")
    if raw:
        return content
    return json.loads(content) if content else None


def ensure_study(catalog, name: str, sampler: str, trials: int, seed: int) -> dict:
    existing = call("GET", "/optuna/studies?page_size=50")
    for item in existing["items"]:
        if item["name"] == name:
            return call("GET", f"/optuna/studies/{item['id']}")
    payload = {
        "name": name,
        "description": "Estudio de evidencia para la documentación de la fase 7",
        "objective_code": "sklearn_proxy",
        "model_code": "efficientnet_b0",
        "dataset_id": catalog["datasets"][0]["id"],
        "metric": "f1_macro",
        "direction": "maximize",
        "max_trials": trials,
        "seed": seed,
        "sampler": sampler,
        "sampler_params": {"n_startup_trials": 2},
        "pruner": "median",
        "pruner_params": {"n_startup_trials": 1, "n_warmup_steps": 1},
        "search_space": [
            {"name": "n_estimators", "param_type": "int", "low": 20, "high": 160},
            {"name": "max_depth", "param_type": "int", "low": 2, "high": 14},
            {"name": "min_samples_leaf", "param_type": "int", "low": 1, "high": 8},
            {"name": "max_features", "param_type": "categorical", "choices": ["sqrt", "log2", 0.5]},
        ],
    }
    study = call("POST", "/optuna/studies", payload, expect=(201,))
    call("POST", f"/optuna/studies/{study['id']}/optimize", {})
    deadline = time.time() + 300
    while time.time() < deadline:
        time.sleep(2)
        detail = call("GET", f"/optuna/studies/{study['id']}")
        if detail["status"] in {"completado", "detenido", "error"} and not detail["running_now"]:
            return detail
    return call("GET", f"/optuna/studies/{study['id']}")


def summarize(study: dict) -> None:
    stats = study["statistics"] or {}
    print(f"== {study['code']} · {study['name']} ==")
    print(f"  sampler {study['sampler']} · pruner {study['pruner']} · {study['trials_done']}/{study['max_trials']} trials "
          f"· pruned {study['trials_pruned']} · fallidos {study['trials_failed']}")
    print(f"  mejor {stats.get('best_value')} (trial {stats.get('best_trial')}) · media {stats.get('mean')} "
          f"· mediana {stats.get('median')} · desv {stats.get('std')} · tiempo medio {stats.get('mean_duration_s')} s")
    if stats.get("best_params"):
        print(f"  mejores hiperparámetros: {stats['best_params']}")


def main() -> int:
    global TOKEN
    TOKEN = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})["access_token"]
    catalog = call("GET", "/optuna/catalog")
    print(f"== catálogo ==\n  objetivos {len(catalog['objectives'])} · samplers {len(catalog['samplers'])} "
          f"· pruners {len(catalog['pruners'])} · métricas {len(catalog['metrics'])}")

    tpe = ensure_study(catalog, "Comparación de muestreadores · TPE", "tpe", 10, 42)
    summarize(tpe)
    random_study = ensure_study(catalog, "Comparación de muestreadores · aleatorio", "random", 10, 42)
    summarize(random_study)

    print("== comparación ==")
    comparison = call("GET", f"/optuna/compare?ids={tpe['id']},{random_study['id']}")
    print(f"  comparables: {comparison['comparable']} · advertencias {comparison['warnings']}")
    for row in comparison["rows"]:
        print(f"  {row['code']}: {row['sampler']:<7} mejor {row['best_value']} · completados {row['complete']}")

    print("== visualizaciones del estudio TPE ==")
    plots = call("GET", f"/optuna/studies/{tpe['id']}/plots")
    print(f"  historia {plots['history'].get('available')} · importancia {plots['importance'].get('available')} "
          f"· paralelas {plots['parallel'].get('available')} · edf {plots['edf'].get('available')} "
          f"· dispersión {plots['scatter'].get('available')}")
    if plots["importance"].get("available"):
        print("  importancia:", [(row["param"], row["importance"]) for row in plots["importance"]["items"]])

    print("== exportaciones ==")
    for fmt in ("csv", "xlsx", "json", "png", "pdf"):
        blob = call("GET", f"/optuna/studies/{tpe['id']}/export?format={fmt}", raw=True)
        print(f"  {fmt:<5} {len(blob):>8} bytes · firma {blob[:4]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
