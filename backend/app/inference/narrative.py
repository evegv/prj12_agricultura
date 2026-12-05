"""Generación de explicaciones textuales de una inferencia individual.

Se distinguen explícitamente dos explicaciones que no deben confundirse:

* la **explicación del modelo**, que describe qué predijo, con qué confianza y qué regiones
  influyeron (Grad-CAM++); y
* la **explicación de la severidad**, que describe qué criterios configurados dieron lugar al
  nivel asignado.

Una activación no es una causa y tampoco una prueba de riesgo ambiental.
"""
from __future__ import annotations


def _f(value, digits: int = 3) -> str:
    if value is None:
        return "sin dato"
    try:
        return f"{float(value):.{digits}f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(value)


def confidence_band(probability: float | None) -> str:
    if probability is None:
        return "no disponible"
    if probability >= 0.85:
        return "alta"
    if probability >= 0.70:
        return "media"
    if probability >= 0.50:
        return "baja"
    return "muy baja"


def model_explanation(case: dict, prediction: dict, uncertainty: dict, ood: dict,
                      regions: list[dict], attention_kind: str | None) -> dict:
    """Construye las seis partes de la explicación del modelo."""
    predicted = prediction.get("predicted_class", "")
    raw = prediction.get("probability")
    calibrated = prediction.get("calibrated_probability")
    what = (
        f"El modelo clasificó la imagen como «{predicted}» con una probabilidad de {_f(raw)}"
        + (f" y una probabilidad calibrada de {_f(calibrated)}" if calibrated is not None else
           " (sin calibración disponible)")
        + "."
    )
    confidence = (
        f"La confianza se considera {confidence_band(calibrated if calibrated is not None else raw)}. "
        f"La entropía normalizada es {_f(uncertainty.get('normalized_entropy'))} y el margen entre las dos "
        f"clases principales es {_f(uncertainty.get('margin'))}."
    )
    if uncertainty.get("mc_std") is not None:
        confidence += (
            f" Monte Carlo Dropout añade una desviación media de {_f(uncertainty['mc_std'])} sobre "
            f"{uncertainty.get('mc_samples')} pasadas."
        )
    if uncertainty.get("conformal_set"):
        confidence += (
            " El conjunto conformal al "
            f"{int((1 - uncertainty.get('conformal_alpha', 0.1)) * 100)} % incluye: "
            + ", ".join(uncertainty["conformal_set"]) + "."
        )
    if uncertainty.get("high_uncertainty"):
        confidence += " La incertidumbre se marca como elevada: el caso requiere revisión humana."

    if regions:
        top = regions[:3]
        regions_text = (
            "Las regiones con mayor activación son: "
            + "; ".join(f"{row['region']} ({_f(row.get('share', 0) * 100, 1)} % de la atribución)" for row in top)
            + "."
        )
        if attention_kind:
            regions_text += (
                f" La arquitectura expone atención de tipo «{attention_kind}»; se muestra como señal "
                "interna complementaria, no como una segunda prueba."
            )
        else:
            regions_text += (
                " La arquitectura no expone mecanismos de atención: no se genera mapa de atención para "
                "no fabricar evidencia."
            )
    else:
        regions_text = "No se identificaron regiones de activación relevantes."

    evidence_parts = []
    if case.get("latitude") is not None and case.get("longitude") is not None:
        evidence_parts.append(
            f"coordenadas {_f(case['latitude'], 5)}, {_f(case['longitude'], 5)}"
        )
    if case.get("area_ha") is not None:
        evidence_parts.append(f"área declarada {_f(case['area_ha'], 2)} ha")
    if case.get("plot_id"):
        evidence_parts.append(f"lote {case['plot_id']}")
    if case.get("capture_date"):
        evidence_parts.append(f"fecha de captura {str(case['capture_date'])[:10]}")
    evidence = (
        "Evidencia adicional disponible: " + "; ".join(evidence_parts) + "."
        if evidence_parts else
        "No se aportaron metadatos geográficos o de lote que permitan contextualizar la predicción."
    )

    limitations = []
    if ood.get("is_ood"):
        limitations.append(
            "la imagen se detectó como fuera de distribución, por lo que la predicción no debe "
            "considerarse confiable sin verificación"
        )
    if uncertainty.get("high_uncertainty"):
        limitations.append("la incertidumbre del modelo es elevada")
    if calibrated is None:
        limitations.append("no hay calibración de probabilidades para esta versión del modelo")
    if not case.get("latitude") or not case.get("longitude"):
        limitations.append("faltan coordenadas verificadas del caso")
    if not case.get("capture_date"):
        limitations.append("no consta la fecha de captura de la imagen")
    limitations.append("el modelo clasifica apariencia visual: no verifica territorio ni normativa")
    limitations_text = "Limitaciones: " + "; ".join(limitations) + "."

    return {
        "what": what,
        "confidence_text": confidence,
        "regions_text": regions_text,
        "evidence_text": evidence,
        "limitations_text": limitations_text,
    }


def severity_text(severity: dict) -> str:
    if severity.get("status") != "determinada":
        return (
            "Severidad no determinada: " + "; ".join(severity.get("missing") or ["información insuficiente"])
            + ". No se asigna un nivel porque la ausencia de datos no implica ausencia de riesgo."
        )
    rows = severity.get("criteria") or []
    used = [row for row in rows if row.get("available") and row.get("score") is not None]
    detail = "; ".join(
        f"{row['name']} = {row.get('value')} → r = {_f(row.get('score'), 2)} (peso {_f(row.get('weight'), 2)})"
        for row in used
    )
    return (
        f"La puntuación de severidad es {_f(severity.get('score'))} sobre 1 y corresponde al nivel "
        f"{severity.get('level')} («{severity.get('label')}»). Criterios evaluados: {detail}. "
        + (f"Alertas: {' '.join(severity.get('alerts') or [])} " if severity.get("alerts") else "")
        + (f"Datos faltantes: {', '.join(severity.get('missing') or [])}." if severity.get("missing") else "")
    )


def distinction() -> str:
    return (
        "La explicación del modelo describe por qué la red asignó una clase (regiones de la imagen "
        "que más contribuyeron). La explicación de la severidad describe qué criterios configurados "
        "dieron lugar al nivel asignado. Son dos cadenas de razonamiento distintas: un mapa de "
        "activación no justifica por sí mismo un riesgo ambiental."
    )


def recommendation_text(recommendation: dict) -> str:
    pending = recommendation.get("pending") or []
    text = f"Acción sugerida ({recommendation.get('priority', 'sin prioridad')}): {recommendation.get('action', '')}"
    if pending:
        text += " Información pendiente: " + "; ".join(pending) + "."
    text += " " + (recommendation.get("disclaimer") or "")
    return text


def full(case: dict, prediction: dict, uncertainty: dict, ood: dict, regions: list[dict],
         attention_kind: str | None, severity: dict, recommendation: dict) -> dict:
    model = model_explanation(case, prediction, uncertainty, ood, regions, attention_kind)
    return {
        **model,
        "severity_explanation": severity_text(severity),
        "model_vs_severity": distinction(),
        "recommendation_text": recommendation_text(recommendation),
        "structured": [
            ("¿Qué predijo el modelo?", model["what"]),
            ("¿Con qué confianza?", model["confidence_text"]),
            ("¿Qué regiones influyeron?", model["regions_text"]),
            ("¿Qué evidencia adicional existe?", model["evidence_text"]),
            ("¿Qué limitaciones tiene la predicción?", model["limitations_text"]),
            ("¿Qué se recomienda hacer?", recommendation_text(recommendation)),
        ],
    }
