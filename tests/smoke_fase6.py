"""Prueba de humo de la Fase 6 contra la API en ejecución.

Verifica el registro del modelo, la inferencia individual, la severidad, la incertidumbre, la
detección OOD, la explicabilidad, la robustez, la validación del especialista, la ficha PDF y
el control de acceso.

Uso:
    python tests/smoke_fase6.py
"""
from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
import uuid

BASE = "http://127.0.0.1:8000/api"
ROOT = "http://127.0.0.1:8000"
TOKEN = None
FAILS: list[str] = []
PASSES: list[str] = []


def call(method, path, body=None, expect=(200, 201), raw=False, files=None, form=None):
    expected = tuple(expect) if isinstance(expect, (tuple, list, set)) else (expect,)
    headers = {"Accept": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if files is not None:
        boundary = f"----symos{uuid.uuid4().hex}"
        chunks = []
        for key, value in (form or {}).items():
            chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
        for key, (filename, content) in files.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n".encode()
            )
            chunks.append(content)
            chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode())
        data = b"".join(chunks)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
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


def served(path) -> bool:
    if not path:
        return False
    try:
        with urllib.request.urlopen(f"{ROOT}{path}", timeout=60) as response:
            return response.status == 200 and len(response.read()) > 500
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    global TOKEN
    print("== Autenticación y permisos ==")
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, expect=200)
    if not login:
        print("No se pudo autenticar")
        return 1
    TOKEN = login["access_token"]
    check("login", bool(TOKEN))
    check("permisos de inferencia", {"inf:read", "inf:run", "inf:validate", "inf:admin"} <= set(login["user"]["permissions"]))

    print("== Módulo 01 · catálogo y modelos ==")
    catalog = call("GET", "/inference/catalog")
    check("catálogo con modelos", bool(catalog["models"]), str(catalog)[:150])
    check("selección automática", bool(catalog["auto_selection"]), str(catalog["auto_selection"])[:120])
    check("cinco niveles de severidad", len(catalog["severity"]["levels"]) == 5, str(len(catalog["severity"]["levels"])))
    check("seis criterios", len(catalog["severity"]["criteria"]) == 6, str(len(catalog["severity"]["criteria"])))
    check("pesos normalizados", catalog["severity"]["weights_normalized"] is True, str(catalog["severity"]["total_weight"]))
    check("advertencia de parámetros", "configurables" in catalog["severity"]["disclaimer"])

    models = call("GET", "/inference/models")
    registered = [item for item in models["items"] if item["registered"]]
    if not registered:
        print("No hay modelo registrado; registrando el recomendado")
        experiment = models["auto_selection"]["experiment_id"]
        created = call("POST", "/inference/models/register", {"experiment_id": experiment}, expect=(201,))
        check("registro de modelo", bool(created and created.get("version")), str(created)[:200])
        if not created:
            return 1
        model_id = created["model_id"]
    else:
        model_id = registered[0]["model_id"]
    check("modelo disponible para inferencia", bool(model_id))

    calibration = call("GET", f"/inference/models/{model_id}/calibration")
    check("calibración disponible", bool(calibration and calibration["calibration"].get("available")), str(calibration)[:200])
    check("ECE calculado", calibration["calibration"]["ece"]["ece"] is not None)
    check("protocolo de calibración", "no se usa para ajustar" in (calibration["calibration"].get("protocol") or ""))

    images = call("GET", f"/inference/datasets/{registered[0]['dataset_id'] if registered else 2}/images?limit=10")
    check("imágenes del dataset", images["total"] > 0, str(images["total"]))
    target = images["items"][0]

    print("== Módulo 02 · inferencia individual ==")
    inference = call("POST", "/inference", {
        "model_id": model_id, "image_id": target["id"], "source": "dataset",
        "plot_id": 501, "latitude": -12.0464, "longitude": -77.0428, "area_ha": 8.5,
        "near_sensitive": True, "sensitive_distance_km": 1.2, "sensor": "Sentinel-2",
        "crs": "EPSG:32718",
    }, expect=(201,))
    check("inferencia ejecutada", bool(inference and inference.get("id")), str(inference)[:200])
    if not inference:
        return 1
    inference_id = inference["id"]
    check("código de inferencia", inference["code"].startswith("INF-"), inference["code"])
    check("probabilidades por clase", len(inference["prediction"]["probabilities"]) == 5,
          str(len(inference["prediction"]["probabilities"])))
    check("clase predicha informada", bool(inference["prediction"]["predicted_class"]))
    check("probabilidad en rango", 0 <= inference["prediction"]["probability"] <= 1)
    check("probabilidad calibrada", inference["prediction"]["calibrated_probability"] is not None)
    check("calibrada no es certeza", inference["prediction"]["calibrated_probability"] < 1.0)
    check("incertidumbre calculada", inference["uncertainty"]["normalized_entropy"] is not None)
    check("OOD evaluado", inference["ood"] is not None and "distance" in inference["ood"])
    check("severidad determinada", inference["severity"]["status"] in {"determinada", "no_determinada"})
    check("justificación de severidad", len(inference["severity"]["justification"]) > 80)
    check("criterios evaluados", len(inference["severity"]["criteria"]) == 6)
    check("mapa servido", served(inference["maps"]["overlay"]))
    check("máscara servida", served(inference["mask"]["overlay"]))
    check("explicación estructurada", all(inference["explanation"][key] for key in
                                          ("what", "confidence", "regions_text", "evidence", "limitations", "recommendation")))
    check("distinción modelo/severidad", "distintas" in inference["explanation"]["model_vs_severity"]
          or "no justifica" in inference["explanation"]["model_vs_severity"])
    check("recomendación", bool(inference["recommendation"]["action"]))
    check("validación inicial pendiente", inference["validation"]["state"] == "pendiente")

    print("== OOD con imagen sintética ==")
    from PIL import Image

    canvas = Image.new("RGB", (96, 96), (128, 128, 128))
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    upload = call("POST", "/inference/upload", files={"file": ("gris.png", buffer.getvalue())}, expect=(201,))
    check("carga validada", bool(upload and upload["metadata"]["width"] == 96), str(upload)[:200])
    if upload:
        ood_case = call("POST", "/inference", {
            "model_id": model_id, "upload_path": upload["path"], "source": "carga",
        }, expect=(201,))
        check("inferencia sobre imagen cargada", bool(ood_case))
        if ood_case:
            check("OOD detectado en imagen sintética", ood_case["ood"]["is_ood"] is True,
                  str(ood_case["ood"]))
            check("severidad limitada por OOD", (ood_case["severity"]["level"] or 0) <= 2,
                  str(ood_case["severity"]["level"]))
            check("advertencia de OOD en la explicación", "distribución" in ood_case["explanation"]["limitations"]
                  or "OOD" in " ".join(ood_case["severity"]["alerts"]))
            check("sin coordenadas no se inventan", ood_case["case"]["georeferenced"] is False)

    print("== Módulo 05 · robustez y validación ==")
    tests = call("POST", f"/inference/{inference_id}/robustness", {})
    check("nueve perturbaciones", bool(tests and len(tests["tests"]) == 9), str(tests["summary"] if tests else None))
    check("tasa de inestabilidad", tests["summary"]["unstable_rate"] is not None)
    validation = call("POST", f"/inference/{inference_id}/validate",
                      {"state": "requiere_informacion", "observations": "Falta verificación territorial"})
    check("validación registrada", bool(validation and validation["state"] == "requiere_informacion"), str(validation))
    refreshed = call("GET", f"/inference/{inference_id}")
    check("estado persistido", refreshed["validation"]["state"] == "requiere_informacion")
    check("robustez persistida", len(refreshed["robustness"]) == 9, str(len(refreshed["robustness"])))

    print("== Módulo 08 · ficha PDF ==")
    pdf = call("GET", f"/inference/{inference_id}/report", raw=True)
    check("ficha en PDF", bool(pdf and pdf[:4] == b"%PDF" and len(pdf) > 20000), str(len(pdf) if pdf else 0))

    print("== Módulos 07 y 10 · dashboard y deriva ==")
    dashboard = call("GET", "/inference/dashboard")
    check("kpis del dashboard", dashboard["kpis"]["inferences"] >= 1, str(dashboard["kpis"])[:200])
    check("distribución por nivel", len(dashboard["by_level"]) == 5)
    check("calibración en el dashboard", dashboard["calibration"] is not None)
    check("limitaciones declaradas", len(dashboard["limitations"]) >= 4)
    drift = call("GET", "/inference/drift?days=7")
    check("deriva evaluada", "available" in drift, str(drift)[:200])

    print("== Filtros y trazabilidad ==")
    listing = call("GET", "/inference?page_size=20")
    check("historial de inferencias", listing["total"] >= 2, str(listing["total"]))
    filtered = call("GET", f"/inference?severity={inference['severity']['level']}")
    check("filtro por severidad", filtered is not None)
    ood_filter = call("GET", "/inference?ood=true")
    check("filtro OOD", ood_filter["total"] >= 1, str(ood_filter["total"]))
    check("huella de la imagen registrada", len(refreshed["image"]["sha256"]) == 64)

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, expect=200)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/inference", {"model_id": model_id, "image_id": target["id"]}, expect=403)
    check("RBAC bloquea inferencia a consultor", forbidden is not None)
    readable = call("GET", f"/inference/{inference_id}")
    check("RBAC permite lectura a consultor", readable is not None)
    validate_forbidden = call("POST", f"/inference/{inference_id}/validate", {"state": "confirmado"}, expect=403)
    check("RBAC bloquea validación a consultor", validate_forbidden is not None)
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
