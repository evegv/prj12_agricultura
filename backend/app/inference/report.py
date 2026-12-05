"""Ficha individual de inferencia en PDF (Fase 6).

Estructura A–F del enunciado: identificación, predicción, severidad, explicabilidad, validación
y recomendación. Incluye la imagen, la superposición Grad-CAM++ y la máscara de atribución,
además de la distinción explícita entre predicción, evidencia y decisión especializada.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#eef4f0")
GREY = colors.HexColor("#5a6b7b")
LEVEL_COLORS = {0: "#2d6a4f", 1: "#58a377", 2: "#d69e2e", 3: "#c97b4a", 4: "#9b2c2c"}


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=15,
                                textColor=GREEN, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=8.5,
                              textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11,
                             textColor=GREEN, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.4, leading=11.2),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.4,
                               leading=9.6, textColor=GREY),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.4, leading=9),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.4,
                                leading=9, textColor=colors.white),
        "level": ParagraphStyle("lv", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13,
                                textColor=colors.white, alignment=TA_CENTER),
    }


def _f(value, digits: int = 3) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(value)


def _table(rows: list[list], styles, widths=None) -> Table:
    body = [[Paragraph(str(cell), styles["cell"]) for cell in row] for row in rows]
    table = Table(body, colWidths=widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
        ("BACKGROUND", (0, 0), (0, -1), PALE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return table


def _image(path: str, static_root: Path, width: float) -> RLImage | None:
    if not path:
        return None
    candidate = static_root / path.removeprefix("/static/")
    if not candidate.is_file():
        return None
    try:
        return RLImage(str(candidate), width=width, height=width, kind="proportional")
    except Exception:  # noqa: BLE001
        return None


def build(payload: dict, target: Path, static_root: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(target), pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm,
        topMargin=1.5 * cm, bottomMargin=1.4 * cm,
        title=f"Ficha de inferencia {payload['code']}", author="SYMOS",
    )
    story: list = []
    prediction = payload.get("prediction") or {}
    severity = payload.get("severity") or {}
    model = payload.get("model") or {}
    case = payload.get("case") or {}
    uncertainty = payload.get("uncertainty") or {}
    ood = payload.get("ood") or {}
    explanation = payload.get("explanation") or {}
    validation = payload.get("validation") or {}
    recommendation = payload.get("recommendation") or {}

    story.append(Paragraph("SYMOS · PRJ-12 · Ficha individual de inferencia", styles["title"]))
    story.append(Paragraph(
        f"{payload['code']} · {str(payload.get('created_at'))[:19].replace('T', ' ')} · "
        f"modelo {model.get('name', '')} v{model.get('version', '')}", styles["sub"]))
    story.append(Spacer(1, 8))

    # A. Identificación
    story.append(Paragraph("A. Identificación", styles["h1"]))
    story.append(_table([
        ["ID de inferencia", payload["code"]],
        ["ID de imagen", payload["image"]["image_uid"] or "cargada por el usuario"],
        ["ID de lote", case.get("plot_id") or "no declarado"],
        ["Fuente", payload.get("source") or ""],
        ["Fecha", str(payload.get("created_at"))[:19].replace("T", " ")],
        ["Coordenadas", f"{_f(case.get('latitude'), 5)}, {_f(case.get('longitude'), 5)}"
         if case.get("georeferenced") else "no disponibles (no se asignan coordenadas)"],
        ["Huella SHA-256 de la imagen", (payload["image"].get("sha256") or "")[:32] + "…"],
    ], styles, widths=[5.0 * cm, 12.6 * cm]))

    # B. Predicción
    story.append(Paragraph("B. Predicción", styles["h1"]))
    story.append(_table([
        ["Modelo", f"{model.get('name', '')} ({model.get('architecture', '')}) v{model.get('version', '')}"],
        ["Clase predicha", prediction.get("predicted_class", "")],
        ["Probabilidad", _f(prediction.get("probability"), 4)],
        ["Probabilidad calibrada", _f(prediction.get("calibrated_probability"), 4)],
        ["Confianza", prediction.get("confidence_label", "")],
        ["Incertidumbre (entropía normalizada)", _f(uncertainty.get("normalized_entropy"), 4)],
        ["Margen entre las dos clases principales", _f(uncertainty.get("margin"), 4)],
        ["Estado OOD", "fuera de distribución" if ood.get("is_ood") else "dentro de la distribución"],
    ], styles, widths=[6.0 * cm, 11.6 * cm]))
    if prediction.get("probabilities"):
        rows = [["Clase", "Probabilidad", "Calibrada"]]
        for row in prediction["probabilities"]:
            rows.append([row["class_name"], _f(row["probability"], 4), _f(row.get("calibrated"), 4)])
        story.append(Spacer(1, 4))
        story.append(_table(rows, styles, widths=[7.0 * cm, 4.0 * cm, 4.0 * cm]))
    if uncertainty.get("conformal_set"):
        story.append(Paragraph(
            f"Conjunto conformal al {int((1 - (uncertainty.get('conformal_alpha') or 0.1)) * 100)} %: "
            + ", ".join(uncertainty["conformal_set"]), styles["note"]))

    # C. Severidad
    story.append(Paragraph("C. Severidad", styles["h1"]))
    level = severity.get("level")
    color = LEVEL_COLORS.get(level, "#5a6b7b") if level is not None else "#5a6b7b"
    banner = Table([[Paragraph(
        f"{severity.get('label', 'Severidad no determinada')} · puntuación {_f(severity.get('score'))}",
        styles["level"])]], colWidths=[17.6 * cm])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(color)),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(banner)
    story.append(Spacer(1, 4))
    criteria_rows = [["Criterio", "Valor", "r", "Peso", "Aporte"]]
    for row in severity.get("criteria") or []:
        criteria_rows.append([
            row.get("name", ""), str(row.get("value") if row.get("value") is not None else "sin dato"),
            _f(row.get("score"), 2), _f(row.get("weight"), 2), _f(row.get("contribution"), 3),
        ])
    if len(criteria_rows) > 1:
        story.append(_table(criteria_rows, styles, widths=[7.4 * cm, 4.2 * cm, 2.0 * cm, 2.0 * cm, 2.0 * cm]))
    story.append(Paragraph(severity.get("justification", ""), styles["body"]))
    if severity.get("missing"):
        story.append(Paragraph("Datos faltantes: " + ", ".join(severity["missing"]), styles["note"]))
    if severity.get("alerts"):
        story.append(Paragraph("Alertas: " + " ".join(severity["alerts"]), styles["note"]))
    story.append(Paragraph(
        "Los pesos y umbrales son parámetros iniciales configurables, no una clasificación oficial.",
        styles["note"]))

    # D. Explicabilidad
    story.append(PageBreak())
    story.append(Paragraph("D. Explicabilidad", styles["h1"]))
    maps = payload.get("maps") or {}
    mask = payload.get("mask") or {}
    panels = []
    original = _image(payload["image"].get("original_path"), static_root, 5.4 * cm)
    overlay = _image(maps.get("overlay"), static_root, 5.4 * cm)
    mask_image = _image(mask.get("overlay"), static_root, 5.4 * cm)
    cells = []
    titles = []
    for item, title in ((original, "Imagen original"), (overlay, "Grad-CAM++"), (mask_image, "Máscara de atribución")):
        if item is not None:
            cells.append(item)
            titles.append(Paragraph(title, styles["note"]))
    if cells:
        panels.append(titles)
        panels.append(cells)
        grid = Table(panels, colWidths=[5.8 * cm] * len(cells))
        grid.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(grid)
    story.append(Paragraph(f"<b>¿Qué predijo el modelo?</b> {explanation.get('what', '')}", styles["body"]))
    story.append(Paragraph(f"<b>¿Con qué confianza?</b> {explanation.get('confidence', '')}", styles["body"]))
    story.append(Paragraph(f"<b>¿Qué regiones influyeron?</b> {explanation.get('regions_text', '')}", styles["body"]))
    story.append(Paragraph(f"<b>¿Qué evidencia adicional existe?</b> {explanation.get('evidence', '')}", styles["body"]))
    story.append(Paragraph(f"<b>¿Qué limitaciones tiene la predicción?</b> {explanation.get('limitations', '')}", styles["body"]))
    story.append(Paragraph(f"<b>¿Qué se recomienda hacer?</b> {explanation.get('recommendation', '')}", styles["body"]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"<b>Explicación de la severidad.</b> {explanation.get('severity_explanation', '')}", styles["body"]))
    story.append(Paragraph(explanation.get("model_vs_severity", ""), styles["note"]))

    # E. Validación
    story.append(Paragraph("E. Validación del especialista", styles["h1"]))
    story.append(_table([
        ["Estado", validation.get("state", "pendiente")],
        ["Responsable", validation.get("reviewer_id") or "sin asignar"],
        ["Observaciones", validation.get("observations") or "—"],
        ["Fecha de validación", str(validation.get("reviewed_at") or "—")[:19].replace("T", " ")],
    ], styles, widths=[5.0 * cm, 12.6 * cm]))

    # F. Recomendación
    story.append(Paragraph("F. Recomendación", styles["h1"]))
    story.append(_table([
        ["Acción sugerida", recommendation.get("action", "")],
        ["Prioridad", recommendation.get("priority", "")],
        ["Información pendiente", "; ".join(recommendation.get("pending") or []) or "—"],
        ["Próximo procedimiento", recommendation.get("next_step", "")],
    ], styles, widths=[5.0 * cm, 12.6 * cm]))
    story.append(Paragraph(recommendation.get("disclaimer", ""), styles["note"]))

    # Robustez e historial
    if payload.get("robustness"):
        story.append(Paragraph("Pruebas de robustez", styles["h1"]))
        rows = [["Perturbación", "Clase", "Probabilidad", "Δ", "Cambia"]]
        for row in payload["robustness"]:
            rows.append([row["perturbation"], row["predicted_class"], _f(row["probability"], 4),
                         _f(row["delta"], 4), "sí" if row["class_changed"] else "no"])
        story.append(_table(rows, styles, widths=[5.6 * cm, 4.4 * cm, 3.0 * cm, 2.4 * cm, 2.2 * cm]))

    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"Documento generado el {datetime.now().strftime('%Y-%m-%d %H:%M')}. La predicción es una "
        "estimación del modelo sobre la apariencia visual de la imagen; no constituye verificación "
        "territorial, prueba de incumplimiento normativo ni conclusión sobre trazabilidad. La "
        "decisión final corresponde al especialista.", styles["note"]))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.7 * cm, 0.9 * cm, f"Ficha de inferencia · {payload['code']}")
        canvas.drawRightString(A4[0] - 1.7 * cm, 0.9 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target
