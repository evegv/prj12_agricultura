"""Crea la evaluación de la Fase 3 por la API y resume los resultados."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"


def call(method, path, body=None, token=None, expect=(200, 201)):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            payload = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
    if status not in expect:
        raise SystemExit(f"{method} {path} -> {status}: {payload[:600]!r}")
    return json.loads(payload) if payload else None


def main() -> int:
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})
    token = login["access_token"]

    print("== candidatos ==")
    candidates = call("GET", "/evaluation/candidates", token=token)
    ready = [item for item in candidates["items"] if item["ready"]]
    for item in candidates["items"]:
        print(f"  {item['experiment_id']:>3} · {item['model_code']:<20} · folds={len(item['folds'])} "
              f"· pred={item['predictions']} · listo={item['ready']}")
    if len(ready) < 2:
        print("Se necesitan al menos dos experimentos listos")
        return 1
    ids = [item["experiment_id"] for item in ready[:3]]
    print(f"\n== evaluación con experimentos {ids} ==")

    audit = call("POST", "/evaluation/audit", {"experiment_ids": ids}, token=token)
    print("auditoría:", audit["problems"], audit["warnings"])

    started = time.perf_counter()
    dashboard = call(
        "POST", "/evaluation/runs",
        {"experiment_ids": ids, "name": "Evaluación comparativa de modelos (Fase 3)", "alpha": 0.05, "bootstrap": 1000},
        token=token, expect=(201,),
    )
    elapsed = time.perf_counter() - started
    run = dashboard["run"]
    print(f"evaluación {run['id']} · {run['code']} · {elapsed:.1f} s")

    print("\n== tabla comparativa ==")
    for row in dashboard["table"]:
        print(f"  {row['label'][:40]:<42} F1={row['f1_macro_mean']} ± {row['f1_macro_std']} "
              f"acc={row['accuracy']} bal={row['balanced_accuracy']} auc={row['roc_auc_ovr']} "
              f"ms={row['inference_ms']}")
    print("\n== ranking ==")
    for row in dashboard["ranking"]:
        print(f"  {row['rank']} · exp {row['experiment_id']} · {row['score']} · recomendado={row['recommended']}")
    print("\n== interpretaciones ==")
    for item in dashboard["interpretations"]:
        print(f"  [{item['id']}] {item['title']}: {item['text'][:220]}")

    stats = call("GET", f"/evaluation/runs/{run['id']}/statistics", token=token)
    print("\n== pruebas estadísticas ==")
    for test in stats["tests"]:
        print(f"  {test['test_name']:<14} {test['kind']:<10} p={test['p_value']} "
              f"padj={test['p_adjusted']} · {test['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
