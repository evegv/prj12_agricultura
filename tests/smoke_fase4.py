"""Prueba de humo de la Fase 4 contra la API en ejecución.

Comprueba el catálogo, la generación de explicaciones con Grad-CAM++ real, los mapas de
atención, las máscaras y su evaluación con referencia, la comparación entre modelos, el
análisis global, el dashboard y los cuatro formatos de reporte.

Uso:
    python tests/smoke_fase4.py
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
            chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode("utf-8"))
        for key, (filename, content) in files.items():
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8")
            )
            chunks.append(content)
            chunks.append(b"\r\n")
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        data = b"".join(chunks)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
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


def served(path):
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
    check("permisos XAI", {"xai:read", "xai:run", "xai:export"} <= set(login["user"]["permissions"]))

    print("== Módulo 01 · catálogo ==")
    catalog = call("GET", "/xai/catalog")
    check("catálogo con modelos", bool(catalog and catalog["models"]), str(catalog)[:200])
    check("cinco métodos", len(catalog["methods"]) == 5, str(len(catalog["methods"])))
    check("modelos con checkpoints", all(item["checkpoints"] >= 1 for item in catalog["models"]))
    with_attention = [item for item in catalog["models"] if item["attention_kind"]]
    check("atención declarada por modelo", bool(with_attention))
    check("modelos sin atención declarados", all(item["attention_label"] for item in catalog["models"]))
    best = max(catalog["models"], key=lambda item: item["experiment_id"])
    others = [item["experiment_id"] for item in catalog["models"] if item["experiment_id"] != best["experiment_id"]]

    layers = call("GET", f"/xai/models/{best['experiment_id']}/layers")
    check("capas disponibles", bool(layers and layers["options"]), str(layers)[:200])
    check("capa automática resuelta", bool(layers["automatic"].startswith("features")), layers["automatic"])

    images = call("GET", f"/xai/images?experiment_id={best['experiment_id']}&limit=100")
    check("imágenes del experimento", images["total"] > 0, str(images["total"]))
    classes = sorted({item["real"] for item in images["items"]})
    check("clases recuperadas", len(classes) >= 3, str(classes))

    print("== Módulos 02–03 · explicaciones ==")
    target = images["items"][0]
    explanation = call(
        "POST", "/xai/explanations",
        {
            "experiment_id": best["experiment_id"], "image_uid": target["image_uid"],
            "method": "grad_cam_plus_plus", "with_quality": True, "with_attention": True,
            "mask_method": "percentile", "mask_value": 80,
        },
        expect=(201,),
    )
    check("explicación creada", bool(explanation and explanation.get("id")), str(explanation)[:200])
    if not explanation:
        return 1
    check("código único", explanation["code"].startswith("XAI-"), explanation["code"])
    check("capa registrada", bool(explanation["layer"]))
    check("probabilidades por clase", len(explanation["proba"]) == len(classes), str(len(explanation["proba"])))
    check("mapa servido", served(explanation["overlay_path"]))
    check("original servido", served(explanation["original_path"]))
    check("máscara servida", served(explanation["mask"]["path"]))
    check("máscara con área", 0 < explanation["mask"]["area_ratio"] < 1, str(explanation["mask"]["area_ratio"]))
    check("componentes de la máscara", explanation["mask"]["components"] >= 1)
    check("regiones identificadas", len(explanation["regions"]) >= 3, str(len(explanation["regions"])))
    quality = explanation["quality"]
    check("fidelidad calculada", quality["faithfulness"] is not None, str(quality))
    check("curvas de borrado e inserción", len(quality["deletion_curve"]) >= 5 and len(quality["insertion_curve"]) >= 5)
    check("estabilidad calculada", quality["stability"] is not None)
    check("dispersión calculada", quality["sparsity"] is not None)
    check("localización declarada sin referencia", quality["localization_status"] in {"sin_referencia", "con_referencia"})
    check("atención presente", explanation["attention"] is not None)
    if explanation["attention"]:
        check("atención por canal o transformer", explanation["attention"]["kind"] in {"se_channel", "vit_rollout"})
        check("gráfico de atención servido", served(explanation["attention"]["path"]))
        check("nota de atención", bool(explanation["attention"]["stats"].get("note")))
    check("máscara de predicción no fabricada", explanation["prediction_mask"]["available"] is False)
    check("reproducibilidad registrada", bool(explanation["reproducible"].get("checkpoint")))
    check("advertencias presentes", isinstance(explanation["warnings"], list) and len(explanation["warnings"]) >= 1)

    detail = call("GET", f"/xai/explanations/{explanation['id']}")
    check("detalle con historial", bool(detail and detail["history"]), str(detail.get("history") if detail else None))

    listing = call("GET", f"/xai/explanations?experiment_id={best['experiment_id']}")
    check("listado de explicaciones", listing["total"] >= 1, str(listing["total"]))

    print("== Módulo 04 · comparación ==")
    comparison = call(
        "POST", "/xai/compare",
        {
            "image_uid": target["image_uid"],
            "experiment_ids": [best["experiment_id"], others[0]],
            "method": "grad_cam_plus_plus",
            "with_attention": True,
        },
        expect=(201,),
    )
    check("comparación creada", bool(comparison and comparison.get("pairs")), str(comparison)[:200])
    if comparison:
        pair = comparison["pairs"][0]
        check("pearson en rango", -1 <= pair["pearson"] <= 1, str(pair["pearson"]))
        check("ssim en rango", -1 <= pair["ssim"] <= 1, str(pair["ssim"]))
        check("coseno en rango", -1 <= pair["cosine"] <= 1, str(pair["cosine"]))
        check("iou en rango", 0 <= pair["iou"] <= 1, str(pair["iou"]))
        check("panel comparativo servido", served(comparison["panel_path"]))
        check("interpretación de la comparación", bool(comparison["interpretation"]))
        check("advertencia de similitud", any("no demuestra" in item for item in comparison["warnings"]))

    print("== Módulo 05 · máscaras de referencia ==")
    from PIL import Image, ImageDraw

    canvas = Image.new("L", (480, 480), 0)
    ImageDraw.Draw(canvas).rectangle([120, 120, 360, 360], fill=255)
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    reference = call(
        "POST", "/xai/reference-masks",
        files={"file": ("mascara_prueba.png", buffer.getvalue())},
        form={"image_uid": target["image_uid"], "name": "Máscara de prueba", "notes": "Prueba de humo", "is_synthetic": "true"},
        expect=(201,),
    )
    check("máscara importada", bool(reference and reference.get("id")), str(reference)[:200])
    if reference:
        check("dimensiones de la máscara", reference["width"] == 480 and reference["height"] == 480)
        check("origen declarado", reference["source"] == "ejemplo_sintetico" and reference["synthetic"] is True)
        evaluation = call("POST", f"/xai/reference-masks/{reference['id']}/evaluate/{explanation['id']}")
        check("evaluación de localización", bool(evaluation and evaluation["metrics"]), str(evaluation)[:200])
        if evaluation:
            metrics = evaluation["metrics"]
            check("iou calculado", 0 <= metrics["iou"] <= 1, str(metrics["iou"]))
            check("dice calculado", 0 <= metrics["dice"] <= 1, str(metrics["dice"]))
        refreshed = call("GET", f"/xai/explanations/{explanation['id']}")
        check("estado de localización actualizado", refreshed["quality"]["localization_status"] == "con_referencia")

    print("== Módulo 07 · análisis global ==")
    analysis = call("GET", f"/xai/global/{best['experiment_id']}")
    check("categorías analizadas", bool(analysis and analysis["categories"]), str(analysis)[:200])
    if analysis:
        check("consistencia calculada", any(item["consistency"] is not None for item in analysis["categories"]))
        check("mapa medio servido", served(analysis["categories"][0]["mean_map_path"]))
        check("interpretación global", bool(analysis["interpretation"]))
        check("notas metodológicas", len(analysis["notes"]) >= 2)

    print("== Módulo 09 · dashboard ==")
    dashboard = call("GET", "/xai/dashboard")
    check("kpis del dashboard", dashboard["kpis"]["explanations"] >= 1, str(dashboard["kpis"])[:200])
    check("desglose por método", bool(dashboard["by_method"]))
    check("limitaciones declaradas", len(dashboard["limitations"]) >= 4)
    check("interpretaciones automáticas", len(dashboard["interpretations"]) >= 3)

    print("== Módulo 10 · reportes ==")
    for scope, target_id, fmt, prefix in (
        ("explanation", explanation["id"], "pdf", b"%PDF"),
        ("model", best["experiment_id"], "pdf", b"%PDF"),
        ("category", best["experiment_id"], "json", b"{"),
        ("consolidated", None, "xlsx", b"PK"),
        ("consolidated", None, "csv", b"\xef\xbb\xbf"),
    ):
        query = f"scope={scope}&format={fmt}" + (f"&target_id={target_id}" if target_id else "")
        blob = call("GET", f"/xai/reports?{query}", raw=True)
        check(f"reporte {scope} {fmt}", bool(blob and blob[: len(prefix)] == prefix and len(blob) > 500),
              str(blob[:8] if blob else None))

    print("== Seguridad ==")
    consultant = call("POST", "/auth/login", {"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}, expect=200)
    admin_token = TOKEN
    TOKEN = consultant["access_token"]
    forbidden = call("POST", "/xai/explanations", {"experiment_id": best["experiment_id"]}, expect=403)
    check("RBAC bloquea generación a consultor", forbidden is not None)
    readable = call("GET", f"/xai/explanations/{explanation['id']}")
    check("RBAC permite lectura a consultor", readable is not None)
    export_forbidden = call("GET", "/xai/reports?scope=consolidated&format=csv", expect=403, raw=True)
    check("RBAC bloquea exportación a consultor", export_forbidden is not None)
    TOKEN = admin_token

    print("== Limpieza ==")
    try:
        from app.core.db import SessionLocal
        from app.models_xai import XaiComparison, XaiExplanation, XaiReferenceMask

        comparison_id = comparison["id"] if comparison else None
        reference_id = reference["id"] if reference else None
        with SessionLocal() as db:
            if comparison_id:
                row = db.get(XaiComparison, comparison_id)
                if row is not None:
                    db.delete(row)
            if reference_id:
                row = db.get(XaiReferenceMask, reference_id)
                if row is not None:
                    db.delete(row)
            row = db.get(XaiExplanation, explanation["id"])
            if row is not None:
                db.delete(row)
            db.commit()
        check("datos de prueba eliminados", True)
    except Exception as exc:  # noqa: BLE001
        check("datos de prueba eliminados", False, str(exc))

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
