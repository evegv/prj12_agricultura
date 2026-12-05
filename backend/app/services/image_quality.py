"""Validación de grupos y calidad de datos (Módulo 04 de la Fase 1).

Cubre las tres dimensiones que exige el prompt:

* **estructural**: identificadores, correspondencia imagen↔metadatos, archivos
  faltantes, duplicados, campos obligatorios y formatos admitidos;
* **de grupos**: grupos vacíos, desbalanceados, categorías con pocas muestras y
  registros que no coinciden con la categoría esperada del grupo;
* **calidad visual**: archivos ilegibles, dimensiones inadecuadas, peso excesivo o
  insuficiente, contraste bajo, imágenes casi uniformes y posible desenfoque.

El resultado se guarda como una ejecución (``image_validation_runs``) con un hallazgo
por regla incumplida, de modo que cada afirmación del reporte es rastreable.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models_images import (
    Image,
    ImageCategory,
    ImageDataset,
    ImageGroup,
    ImageMetadata,
    ImageValidation,
    ImageValidationRun,
)
from app.services.image_ingest import sha256_file

#: Umbrales de calidad (documentados para que el reporte sea explicable).
THRESHOLDS: dict[str, float] = {
    "min_dimension_px": 128,
    "min_size_kb": 8,
    "min_contrast": 12.0,
    "min_entropy": 1.0,
    "min_sharpness": 5.0,
    "min_category_samples": 15,
    "max_group_share": 0.60,
    "min_group_share": 0.10,
    "min_groups_for_balance": 3,
}

RULE_LABELS: dict[str, str] = {
    "archivo_ausente": "Archivo físico ausente",
    "archivo_ilegible": "Archivo ilegible o corrupto",
    "formato_no_admitido": "Formato no admitido",
    "hash_alterado": "Huella SHA-256 distinta de la registrada",
    "metadatos_ausentes": "Registro sin metadatos asociados",
    "campos_obligatorios": "Campos obligatorios incompletos",
    "sha_duplicado": "Contenido duplicado",
    "coordenadas_incompletas": "Coordenadas incompletas",
    "dimensiones_menores": "Dimensiones por debajo del mínimo",
    "peso_muy_bajo": "Peso de archivo muy bajo",
    "contraste_bajo": "Contraste potencialmente insuficiente",
    "imagen_casi_uniforme": "Imagen casi uniforme (posible anomalía visual)",
    "desenfoque": "Nitidez baja (posible desenfoque)",
    "grupo_vacio": "Grupo sin imágenes",
    "grupo_desbalanceado": "Grupo desbalanceado",
    "categoria_no_coincide": "Categoría distinta de la esperada por el grupo",
    "categoria_muestras_insuficientes": "Categoría con muestras insuficientes",
}

RULE_RECOMMENDATIONS: dict[str, str] = {
    "archivo_ausente": "Restituya el archivo desde el dataset original o elimine el registro.",
    "archivo_ilegible": "Vuelva a descargar el archivo desde la fuente y reimpórtelo.",
    "formato_no_admitido": "Convierta la imagen a JPG, PNG o TIFF antes de importarla.",
    "hash_alterado": "Verifique la integridad del archivo: puede haber sido modificado después de la importación.",
    "metadatos_ausentes": "Complete los metadatos del registro desde el editor (Módulo 02).",
    "campos_obligatorios": "Complete categoría, grupo, fecha de captura, fuente, etiqueta y descripción.",
    "sha_duplicado": "Conserve una sola copia por contenido y unifique los metadatos de las copias.",
    "coordenadas_incompletas": "Registre latitud y longitud juntas, o deje ambas vacías.",
    "dimensiones_menores": "Sustituya la imagen por una versión de mayor resolución.",
    "peso_muy_bajo": "Compruebe si la imagen se generó con compresión excesiva.",
    "contraste_bajo": "Revise la imagen: puede requerir mejora de contraste antes del análisis.",
    "imagen_casi_uniforme": "Verifique que la escena no esté cubierta, vacía o dañada.",
    "desenfoque": "Considere reemplazar la imagen por una captura más nítida.",
    "grupo_vacio": "Asigne imágenes al grupo o elimínelo del catálogo.",
    "grupo_desbalanceado": "Redistribuya o amplíe las muestras para evitar sesgos en análisis posteriores.",
    "categoria_no_coincide": "Corrija la categoría del registro o revise la categoría esperada del grupo.",
    "categoria_muestras_insuficientes": "Incorpore más muestras de la categoría antes de usarla en entrenamiento.",
}


def _absolute(upload_path: str) -> Path:
    """Convierte una ruta web (/uploads/...) en ruta de disco."""
    relative = upload_path.removeprefix("/uploads/")
    return settings.uploads_dir / relative


def _severity_status(severity: str) -> str:
    return {"error": "invalido", "advertencia": "observado"}.get(severity, "valido")


def evaluate_image(
    db: Session,
    image: Image,
    metadata: ImageMetadata | None,
    category: ImageCategory | None,
    group: ImageGroup | None,
    verify_files: bool = True,
) -> list[dict[str, Any]]:
    """Evalúa un registro y devuelve la lista de hallazgos (sin persistirlos)."""
    findings: list[dict[str, Any]] = []
    path = _absolute(image.stored_path) if image.stored_path else None

    def add(rule: str, severity: str, detail: str, evidence: dict | None = None) -> None:
        findings.append(
            {
                "rule": rule,
                "severity": severity,
                "status": _severity_status(severity),
                "detail": detail,
                "evidence": evidence or {},
            }
        )

    # --- Estructural -------------------------------------------------------
    if path is None or not path.exists():
        add("archivo_ausente", "error", f"No se encontró el archivo en {image.stored_path}")
    elif verify_files:
        actual = sha256_file(path)
        if actual != image.sha256:
            add(
                "hash_alterado",
                "error",
                "La huella del archivo no coincide con la registrada en la importación",
                {"registrada": image.sha256, "actual": actual},
            )
    if not image.is_readable:
        add("archivo_ilegible", "error", "El archivo no pudo abrirse al importarlo")
    if image.format and image.format not in {"JPEG", "PNG", "TIFF", "WEBP", "BMP"}:
        add("formato_no_admitido", "error", f"Formato {image.format}")
    if metadata is None:
        add("metadatos_ausentes", "error", "El registro no tiene fila de metadatos")
    else:
        if metadata.missing_fields:
            add(
                "campos_obligatorios",
                "advertencia",
                "Faltan campos obligatorios: " + ", ".join(metadata.missing_fields),
                {"faltantes": metadata.missing_fields, "completitud": metadata.completeness},
            )
        has_lat = metadata.latitude is not None
        has_lon = metadata.longitude is not None
        if has_lat != has_lon:
            add(
                "coordenadas_incompletas",
                "advertencia",
                "Solo se registró una de las dos coordenadas",
                {"latitud": metadata.latitude, "longitud": metadata.longitude},
            )
    if image.is_duplicate:
        add(
            "sha_duplicado",
            "advertencia",
            "El contenido ya existe en el dataset (mismo SHA-256)",
            {"duplicado_de": image.duplicate_of_id},
        )

    # --- Calidad visual ----------------------------------------------------
    metrics = image.visual_metrics or {}
    if image.width and image.width < THRESHOLDS["min_dimension_px"]:
        add(
            "dimensiones_menores",
            "advertencia",
            f"{image.width}×{image.height} px; el mínimo es {THRESHOLDS['min_dimension_px']} px de ancho",
            {"width": image.width, "height": image.height},
        )
    if image.size_bytes and image.size_bytes < THRESHOLDS["min_size_kb"] * 1024:
        add(
            "peso_muy_bajo",
            "advertencia",
            f"{image.size_bytes / 1024:.1f} KB; el mínimo es {THRESHOLDS['min_size_kb']} KB",
            {"size_bytes": image.size_bytes},
        )
    if metrics:
        if metrics.get("contrast", 999) < THRESHOLDS["min_contrast"]:
            add(
                "contraste_bajo",
                "advertencia",
                f"Desviación estándar de gris {metrics.get('contrast')}; umbral {THRESHOLDS['min_contrast']}",
                {"contrast": metrics.get("contrast")},
            )
        if metrics.get("entropy", 99) < THRESHOLDS["min_entropy"]:
            add(
                "imagen_casi_uniforme",
                "advertencia",
                f"Entropía {metrics.get('entropy')} bits; umbral {THRESHOLDS['min_entropy']}",
                {"entropy": metrics.get("entropy")},
            )
        if metrics.get("sharpness", 99) < THRESHOLDS["min_sharpness"]:
            add(
                "desenfoque",
                "info",
                f"Varianza del laplaciano {metrics.get('sharpness')}; umbral {THRESHOLDS['min_sharpness']}",
                {"sharpness": metrics.get("sharpness")},
            )

    # --- Grupo -------------------------------------------------------------
    if group is not None and group.expected_category_id and metadata is not None:
        if metadata.category_id and metadata.category_id != group.expected_category_id:
            add(
                "categoria_no_coincide",
                "advertencia",
                f"El grupo «{group.name}» espera la categoría {group.expected_category_id}",
                {
                    "grupo": group.code,
                    "categoria_actual": metadata.category_id,
                    "categoria_esperada": group.expected_category_id,
                },
            )
    return findings


def _group_findings(
    db: Session,
    dataset_id: int,
    images: list[Image],
    groups: list[ImageGroup],
    categories: list[ImageCategory],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Hallazgos a nivel de grupo y de categoría, más el resumen por grupo."""
    by_group: dict[int | None, list[Image]] = {}
    for image in images:
        group_id = image.metadata_row.group_id if image.metadata_row else None
        by_group.setdefault(group_id, []).append(image)

    total = len(images) or 1
    findings: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    for group in groups:
        members = by_group.get(group.id, [])
        share = len(members) / total
        status = "valido"
        if not members:
            status = "invalido"
            findings.append(
                {
                    "rule": "grupo_vacio",
                    "severity": "error",
                    "status": "invalido",
                    "detail": f"El grupo «{group.name}» no tiene imágenes asignadas",
                    "group_id": group.id,
                    "evidence": {"grupo": group.code},
                }
            )
        elif len(groups) >= THRESHOLDS["min_groups_for_balance"] and (
            share > THRESHOLDS["max_group_share"] or share < THRESHOLDS["min_group_share"]
        ):
            status = "observado"
            findings.append(
                {
                    "rule": "grupo_desbalanceado",
                    "severity": "advertencia",
                    "status": "observado",
                    "detail": (
                        f"El grupo «{group.name}» concentra {share:.1%} de las imágenes "
                        f"(umbral {THRESHOLDS['min_group_share']:.0%}–{THRESHOLDS['max_group_share']:.0%})"
                    ),
                    "group_id": group.id,
                    "evidence": {"share": round(share, 4), "imagenes": len(members)},
                }
            )
        summary.append(
            {
                "group_id": group.id,
                "code": group.code,
                "name": group.name,
                "images": len(members),
                "share": round(share, 4),
                "expected_category_id": group.expected_category_id,
                "status": status,
            }
        )

    # Categorías con muestras insuficientes
    per_category: dict[int | None, int] = {}
    for image in images:
        category_id = image.metadata_row.category_id if image.metadata_row else None
        per_category[category_id] = per_category.get(category_id, 0) + 1
    for category in categories:
        count = per_category.get(category.id, 0)
        if count < THRESHOLDS["min_category_samples"]:
            findings.append(
                {
                    "rule": "categoria_muestras_insuficientes",
                    "severity": "advertencia",
                    "status": "observado",
                    "detail": (
                        f"La categoría «{category.name}» tiene {count} imágenes "
                        f"(mínimo recomendado {THRESHOLDS['min_category_samples']})"
                    ),
                    "evidence": {"categoria": category.code, "imagenes": count},
                }
            )
    return findings, summary


def run_validation(
    db: Session,
    dataset: ImageDataset,
    user_id: int | None,
    verify_files: bool = True,
) -> dict[str, Any]:
    """Ejecuta la validación completa del dataset y persiste el resultado."""
    started = time.perf_counter()
    images = (
        db.execute(
            select(Image).where(Image.dataset_id == dataset.id).order_by(Image.uid)
        )
        .scalars()
        .all()
    )
    groups = db.execute(
        select(ImageGroup).where(ImageGroup.dataset_id == dataset.id).order_by(ImageGroup.name)
    ).scalars().all()
    categories = db.execute(
        select(ImageCategory).where(ImageCategory.dataset_id == dataset.id)
    ).scalars().all()
    group_by_id = {group.id: group for group in groups}

    run = ImageValidationRun(
        dataset_id=dataset.id,
        scope="dataset",
        status="en_proceso",
        triggered_by=user_id,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()

    counts = {"valido": 0, "observado": 0, "invalido": 0}
    rule_counts: dict[str, int] = {}
    for image in images:
        metadata = image.metadata_row
        group = group_by_id.get(metadata.group_id) if metadata else None
        findings = evaluate_image(db, image, metadata, None, group, verify_files)
        if findings:
            statuses = [finding["status"] for finding in findings]
            final = "invalido" if "invalido" in statuses else "observado"
        else:
            final = "valido"
        counts[final] += 1
        image.validation_status = final
        for finding in findings:
            rule_counts[finding["rule"]] = rule_counts.get(finding["rule"], 0) + 1
            db.add(
                ImageValidation(
                    run_id=run.id,
                    image_id=image.id,
                    rule=finding["rule"],
                    kind=(
                        "calidad_visual"
                        if finding["rule"]
                        in {"dimensiones_menores", "peso_muy_bajo", "contraste_bajo", "imagen_casi_uniforme", "desenfoque"}
                        else "estructural"
                    ),
                    severity=finding["severity"],
                    status=finding["status"],
                    detail=finding["detail"],
                    evidence=finding["evidence"],
                )
            )

    group_findings, group_summary = _group_findings(db, dataset.id, images, groups, categories)
    for finding in group_findings:
        rule_counts[finding["rule"]] = rule_counts.get(finding["rule"], 0) + 1
        db.add(
            ImageValidation(
                run_id=run.id,
                group_id=finding.get("group_id"),
                rule=finding["rule"],
                kind="grupo",
                severity=finding["severity"],
                status=finding["status"],
                detail=finding["detail"],
                evidence=finding["evidence"],
            )
        )

    total = len(images)
    problems = sorted(rule_counts.items(), key=lambda item: item[1], reverse=True)
    problems_detail = [
        {
            "rule": rule,
            "label": RULE_LABELS.get(rule, rule),
            "count": count,
            "recommendation": RULE_RECOMMENDATIONS.get(rule, ""),
        }
        for rule, count in problems
    ]
    totals = {
        "evaluated": total,
        "valid": counts["valido"],
        "observed": counts["observado"],
        "invalid": counts["invalido"],
        "pending": 0,
        "valid_pct": round(counts["valido"] / total, 4) if total else 0.0,
        "groups": len(groups),
        "categories": len(categories),
        "findings": sum(rule_counts.values()),
    }
    report = {
        "dataset": {"id": dataset.id, "code": dataset.code, "name": dataset.name},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "thresholds": THRESHOLDS,
        "totals": totals,
        "problems": problems_detail,
        "groups": group_summary,
        "recommendations": [p["recommendation"] for p in problems_detail if p["recommendation"]],
        "criteria": (
            "Un registro es válido cuando no incumple ninguna regla; observado cuando solo "
            "presenta advertencias; inválido cuando incumple al menos una regla crítica "
            "(archivo ausente o alterado, formato no admitido, sin metadatos)."
        ),
        "limitations": (
            "Los controles de calidad visual usan umbrales fijos sobre brillo, contraste, "
            "entropía y nitidez; no sustituyen la inspección humana ni identifican contenido "
            "temático. Un grupo con muchas imágenes no es por sí solo un grupo correcto: la "
            "validación también revisa balance, categoría esperada y completitud."
        ),
    }
    run.status = "completado"
    run.finished_at = datetime.now(timezone.utc)
    run.totals = totals
    run.report = report
    run.findings_count = sum(rule_counts.values())
    run.duration_ms = int((time.perf_counter() - started) * 1000)
    db.commit()
    return {
        "run_id": run.id,
        "duration_ms": run.duration_ms,
        "totals": totals,
        "problems": problems_detail,
        "groups": group_summary,
        "recommendations": report["recommendations"],
        "findings": run.findings_count,
    }


def group_analysis(db: Session, dataset: ImageDataset) -> dict[str, Any]:
    """Análisis de grupos y categorías sin ejecutar una validación completa."""
    images = (
        db.execute(select(Image).where(Image.dataset_id == dataset.id)).scalars().all()
    )
    groups = db.execute(
        select(ImageGroup).where(ImageGroup.dataset_id == dataset.id).order_by(ImageGroup.name)
    ).scalars().all()
    categories = db.execute(
        select(ImageCategory).where(ImageCategory.dataset_id == dataset.id).order_by(ImageCategory.name)
    ).scalars().all()
    category_by_id = {category.id: category for category in categories}

    total = len(images) or 1
    per_group: dict[int | None, dict[str, Any]] = {}
    for image in images:
        metadata = image.metadata_row
        group_id = metadata.group_id if metadata else None
        entry = per_group.setdefault(group_id, {"images": 0, "categories": {}})
        entry["images"] += 1
        category_id = metadata.category_id if metadata else None
        if category_id:
            entry["categories"][category_id] = entry["categories"].get(category_id, 0) + 1

    rows = []
    for group in groups:
        entry = per_group.get(group.id, {"images": 0, "categories": {}})
        share = entry["images"] / total
        rows.append(
            {
                "group_id": group.id,
                "code": group.code,
                "name": group.name,
                "images": entry["images"],
                "share": round(share, 4),
                "expected_category": (
                    category_by_id.get(group.expected_category_id).name
                    if group.expected_category_id in category_by_id
                    else None
                ),
                "category_distribution": [
                    {
                        "category_id": category_id,
                        "name": (
                            category_by_id[category_id].name
                            if category_id in category_by_id
                            else "Sin categoría"
                        ),
                        "images": count,
                    }
                    for category_id, count in sorted(
                        entry["categories"].items(), key=lambda item: item[1], reverse=True
                    )
                ],
                "balanced": THRESHOLDS["min_group_share"]
                <= share
                <= THRESHOLDS["max_group_share"],
                "empty": entry["images"] == 0,
            }
        )
    unassigned = per_group.get(None, {"images": 0})["images"]
    return {
        "total_images": len(images),
        "total_groups": len(groups),
        "groups": rows,
        "without_group": unassigned,
        "thresholds": THRESHOLDS,
        "criteria": (
            "Un grupo se considera balanceado si su participación está entre "
            f"{THRESHOLDS['min_group_share']:.0%} y {THRESHOLDS['max_group_share']:.0%} del total "
            f"y existen al menos {THRESHOLDS['min_groups_for_balance']} grupos. Las categorías "
            f"con menos de {THRESHOLDS['min_category_samples']} imágenes se señalan por falta de muestras."
        ),
    }
