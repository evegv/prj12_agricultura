"""Genera la evidencia real de la Fase 6 a través de la API.

Crea inferencias sobre imágenes de distintas clases, un caso con información insuficiente, un
caso fuera de distribución, pruebas de robustez, validaciones del especialista y fichas PDF.
"""
from __future__ import annotations

import io
import json
import sys
import urllib.error
import urllib.request
import uuid

from PIL import Image

BASE = "http://127.0.0.1:8000/api"
TOKEN = None


def call(method, path, body=None, expect=(200, 201), raw=False, files=None, form=None):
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
    except urllib.error.HTTPError as exc:
        content = exc.read()
        status = exc.code
    if status not in expect:
        raise SystemExit(f"{method} {path} -> {status}: {content[:400]!r}")
    if raw:
        return content
    return json.loads(content) if content else None


def pick_images(experiment_id: int) -> list[dict]:
    """Elige una imagen por clase real desde las predicciones del experimento indicado."""
    from app.core.db import SessionLocal
    from app.models_images import Image
    from app.models_ml import MLPrediction

    with SessionLocal() as db:
        rows = db.execute(
            __import__("sqlalchemy").select(MLPrediction).where(MLPrediction.experiment_id == experiment_id)
        ).scalars().all()
        seen: dict[str, dict] = {}
        for row in rows:
            if row.y_true in seen:
                continue
            image = db.get(Image, row.image_id)
            if image is None:
                continue
            seen[row.y_true] = {"image_id": image.id, "uid": image.uid, "real": row.y_true}
        return list(seen.values())


def main() -> int:
    global TOKEN
    TOKEN = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})["access_token"]
    catalog = call("GET", "/inference/catalog")
    registered = [item for item in catalog["models"] if item["registered"]]
    if registered:
        model_id = registered[0]["model_id"]
    else:
        created = call("POST", "/inference/models/register",
                       {"experiment_id": catalog["auto_selection"]["experiment_id"]}, expect=(201,))
        model_id = created["model_id"]
        catalog = call("GET", "/inference/catalog")
    model = next(item for item in catalog["models"] if item["model_id"] == model_id)
    print(f"== modelo {model['model_name']} v{model['active_version']} ==")
    print(f"  F1 {model['metrics']['f1_macro']} · balanced {model['metrics']['balanced_accuracy']}")
    print(f"  calibración ECE {model['calibration']['ece']['ece']} · Brier {model['calibration']['brier']} · T {model['calibration'].get('temperature')}")

    images = pick_images(model["experiment_id"])
    print(f"== inferencias sobre {len(images)} clases ==")
    created = []
    for index, item in enumerate(images):
        inference = call("POST", "/inference", {
            "model_id": model_id,
            "image_id": item["image_id"],
            "source": "dataset",
            "plot_id": 600 + index,
            "latitude": -12.0 - index * 0.01,
            "longitude": -77.0 - index * 0.01,
            "area_ha": [2.0, 15.0, 60.0, 4.0, 120.0][index % 5],
            "near_sensitive": index % 2 == 0,
            "sensitive_distance_km": 1.0 if index % 2 == 0 else 8.0,
            "sensor": "Sentinel-2",
            "crs": "EPSG:32718",
        }, expect=(201,))
        created.append(inference)
        severity = inference["severity"]
        print(f"  {item['real']:<16} → {inference['prediction']['predicted_class']:<16} "
              f"p={inference['prediction']['probability']:.3f} calibrada={inference['prediction']['calibrated_probability']:.3f} "
              f"· severidad {severity['label']} ({severity['score']})")

    print("== caso con información insuficiente ==")
    insufficient = call("POST", "/inference", {
        "model_id": model_id, "image_id": images[0]["image_id"], "source": "dataset",
    }, expect=(201,))
    print(f"  severidad: {insufficient['severity']['label']} · estado {insufficient['severity']['status']}")
    print(f"  datos faltantes: {insufficient['severity']['missing']}")

    print("== caso fuera de distribución ==")
    canvas = Image.new("RGB", (96, 96), (90, 90, 90))
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    upload = call("POST", "/inference/upload", files={"file": ("sintetica.png", buffer.getvalue())}, expect=(201,))
    ood_case = call("POST", "/inference", {"model_id": model_id, "upload_path": upload["path"], "source": "carga"}, expect=(201,))
    print(f"  OOD: {ood_case['ood']['is_ood']} · distancia {ood_case['ood']['distance']} (umbral {ood_case['ood']['threshold']})")
    print(f"  severidad: {ood_case['severity']['label']} · alertas {len(ood_case['severity']['alerts'])}")

    print("== robustez ==")
    for inference in created[:2]:
        result = call("POST", f"/inference/{inference['id']}/robustness", {})
        print(f"  {inference['code']}: inestabilidad {result['summary']['unstable_rate']} · "
              f"delta medio {result['summary']['mean_abs_delta']}")

    print("== validación del especialista ==")
    print("  " + str(call("POST", f"/inference/{created[0]['id']}/validate",
                         {"state": "confirmado", "observations": "Verificado con Geobosques"})))
    print("  " + str(call("POST", f"/inference/{created[1]['id']}/validate",
                         {"state": "requiere_informacion", "observations": "Falta polígono del lote"})))

    print("== fichas PDF ==")
    for inference in created[:3] + [insufficient, ood_case]:
        pdf = call("GET", f"/inference/{inference['id']}/report", raw=True)
        print(f"  {inference['code']}: {len(pdf)} bytes · firma {pdf[:4]!r}")

    print("== dashboard ==")
    dashboard = call("GET", "/inference/dashboard")
    kpis = dashboard["kpis"]
    print(f"  inferencias {kpis['inferences']} · altas {kpis['level_3']} · críticas {kpis['level_4']} · "
          f"no determinadas {kpis['undetermined']} · OOD {kpis['ood']} · pendientes {kpis['pending']}")
    print(f"  calibración ECE {dashboard['calibration']['ece']} · MCE {dashboard['calibration']['mce']}")
    for item in dashboard["interpretations"]:
        print(f"  [{item['id']}] {item['title']}: {item['text'][:150]}")
    print("== deriva ==")
    print("  " + str(call("GET", "/inference/drift?days=7"))[:220])
    return 0


if __name__ == "__main__":
    sys.exit(main())
