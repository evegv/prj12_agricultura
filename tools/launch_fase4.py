"""Genera la evidencia real de la Fase 4 a través de la API.

Crea una explicación por clase sobre el mejor modelo, una comparación entre modelos, el
análisis global, el dashboard y los cuatro reportes. También importa una máscara de ejemplo
para demostrar el cálculo de IoU/Dice cuando existe referencia.
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE = "http://127.0.0.1:8000/api"
TOKEN = None


def call(method, path, body=None, expect=(200, 201), raw=False, files=None, form=None):
    headers = {"Accept": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if files is not None:
        boundary = f"----symos{uuid.uuid4().hex}"
        lines = []
        for key, value in (form or {}).items():
            lines.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n")
        for key, (filename, content) in files.items():
            lines.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n"
            )
            payload = "".join(lines).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
            data = payload
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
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


def main() -> int:
    global TOKEN
    TOKEN = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})["access_token"]
    catalog = call("GET", "/xai/catalog")
    print(f"== catálogo ==\n  modelos: {len(catalog['models'])} · métodos: {len(catalog['methods'])}")
    best = max(catalog["models"], key=lambda item: item["experiment_id"])
    second = [item for item in catalog["models"] if item["experiment_id"] != best["experiment_id"]]
    print(f"  modelo principal: {best['experiment_id']} · {best['model_code']} · atención {best['attention_kind']}")

    layers = call("GET", f"/xai/models/{best['experiment_id']}/layers")
    print(f"== capas ==\n  automática: {layers['automatic']} · opciones: {len(layers['options'])}")

    images = call("GET", f"/xai/images?experiment_id={best['experiment_id']}&limit=200")
    by_class: dict[str, list[dict]] = {}
    for item in images["items"]:
        by_class.setdefault(item["real"], []).append(item)
    print(f"== imágenes ==\n  total: {images['total']} · clases: {len(by_class)}")

    print("== generación de explicaciones (una por clase) ==")
    created = []
    per_class = int(__import__("os").environ.get("XAI_PER_CLASS", "3"))
    existing_rows = call("GET", f"/xai/explanations?experiment_id={best['experiment_id']}&page_size=200")
    existing = {
        row["image_uid"]: row for row in existing_rows["items"] if row["method"] == "grad_cam_plus_plus"
    }

    def ensure(image_uid: str) -> dict:
        """Crea la explicación solo si no existe (idempotente)."""
        if image_uid in existing:
            return call("GET", f"/xai/explanations/{existing[image_uid]['id']}")
        return call(
            "POST", "/xai/explanations",
            {
                "experiment_id": best["experiment_id"],
                "image_uid": image_uid,
                "method": "grad_cam_plus_plus",
                "with_quality": True,
                "with_attention": True,
                "mask_method": "percentile",
                "mask_value": 80,
            },
        )

    for real_class, candidates in sorted(by_class.items()):
        item = candidates[0]
        started = time.perf_counter()
        explanation = ensure(item["image_uid"])
        elapsed = time.perf_counter() - started
        quality = explanation.get("quality") or {}
        print(
            f"  {real_class:<16} {explanation['image_uid']:<16} capa {explanation['layer']:<12} "
            f"fidelidad {quality.get('faithfulness')} · estabilidad {quality.get('stability')} "
            f"· gini {quality.get('sparsity')} · {elapsed:.1f} s"
        )
        created.append(explanation)
        for extra in candidates[1:per_class]:
            try:
                other = ensure(extra["image_uid"])
                created.append(other)
                print(f"    + {real_class:<16} {other['image_uid']:<16} fidelidad {other['quality'].get('faithfulness')}")
            except SystemExit as exc:
                print(f"    ! {extra['image_uid']}: {exc}")

    print("== comparación entre modelos ==")
    comparison = call(
        "POST", "/xai/compare",
        {
            "image_uid": created[0]["image_uid"],
            "experiment_ids": [best["experiment_id"]] + [item["experiment_id"] for item in second[:2]],
            "method": "grad_cam_plus_plus",
            "with_attention": True,
        },
    )
    for pair in comparison["pairs"]:
        print(
            f"  {pair['experiment_a']} vs {pair['experiment_b']}: Pearson {pair['pearson']} · "
            f"SSIM {pair['ssim']} · IoU {pair['iou']} · coseno {pair['cosine']}"
        )
    print("  interpretación:", comparison["interpretation"][:200])

    print("== análisis global por categoría ==")
    analysis = call("GET", f"/xai/global/{best['experiment_id']}")
    for row in analysis["categories"]:
        print(
            f"  {row['category']:<16} n={row['explanations']} · consistencia {row['consistency']} "
            f"· dispersión {row['dispersion']} · pico {row['peak_region']} · gini {row['concentration']}"
        )
    print("  interpretación:", analysis["interpretation"][:220])

    print("== máscara de referencia de ejemplo ==")
    sample = Path("docs/fase4/ejemplos/mascara_ejemplo.png")
    if not sample.is_file():
        _write_sample_mask(sample)
    reference = call(
        "POST", "/xai/reference-masks",
        files={"file": ("mascara_ejemplo.png", sample.read_bytes())},
        form={
            "image_uid": created[0]["image_uid"],
            "name": "Máscara de ejemplo (cuadro central 40 %)",
            "notes": "Ejemplo sintético para demostrar IoU/Dice; no es una anotación real del dataset.",
            "is_synthetic": "true",
        },
    )
    print(f"  importada: id {reference['id']} · {reference['width']}x{reference['height']} · {reference['source']}")
    localization = call(
        "POST", f"/xai/reference-masks/{reference['id']}/evaluate/{created[0]['id']}"
    )
    metrics = localization["metrics"]
    print(f"  IoU {metrics['iou']} · Dice {metrics['dice']} · precisión {metrics['precision']} · recall {metrics['recall']}")

    print("== dashboard ==")
    dashboard = call("GET", "/xai/dashboard")
    kpis = dashboard["kpis"]
    print(f"  explicaciones {kpis['explanations']} · modelos {kpis['models']} · categorías {kpis['categories']}")
    print(f"  fidelidad media {kpis['mean_faithfulness']} · estabilidad {kpis['mean_stability']} · similitud {kpis['mean_similarity']}")
    for item in dashboard["interpretations"]:
        print(f"  [{item['id']}] {item['title']}: {item['text'][:170]}")

    print("== reportes ==")
    for scope, target, fmt in (
        ("explanation", created[0]["id"], "pdf"),
        ("model", best["experiment_id"], "pdf"),
        ("category", best["experiment_id"], "json"),
        ("consolidated", None, "xlsx"),
        ("consolidated", None, "csv"),
    ):
        query = f"?scope={scope}&format={fmt}" + (f"&target_id={target}" if target else "")
        blob = call("GET", f"/xai/reports{query}", raw=True)
        header = blob[:4]
        print(f"  {scope:<13} {fmt:<5} {len(blob):>8} bytes · firma {header!r}")
        if scope == "explanation":
            Path("backend/static/fase4/reportes").mkdir(parents=True, exist_ok=True)
            Path(f"backend/static/fase4/reportes/ejemplo_explicacion.pdf").write_bytes(blob)
        if scope == "category":
            Path("backend/static/fase4/reportes/ejemplo_categoria.json").write_bytes(blob)
    return 0


def _write_sample_mask(path: Path) -> None:
    from PIL import Image, ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("L", (480, 480), 0)
    draw = ImageDraw.Draw(canvas)
    inset = int(480 * 0.3)
    draw.rectangle([inset, inset, 480 - inset, 480 - inset], fill=255)
    canvas.save(path)
    print(f"  máscara de ejemplo creada en {path}")


if __name__ == "__main__":
    sys.exit(main())
