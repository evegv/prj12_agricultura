"""Motor de severidad de la Fase 6.

Puntuación configurable:  S = Σ w_i · r_i  con r_i ∈ [0, 1] normalizado por criterio. Los pesos
y umbrales son **parámetros iniciales configurables**, no valores validados científicamente: así
se declara en la base, en la ficha y en el informe.

Reglas de decisión:
* sin predicción no hay severidad;
* si la información disponible cubre menos del 60 % del peso total, el resultado es
  «Severidad no determinada: información insuficiente»;
* una entrada fuera de distribución limita el nivel a 2 (moderado) y obliga a revisión;
* la falta de metadatos impide asignar el nivel 0 y se registra como alerta.
"""
from __future__ import annotations

import numpy as np

LEVELS = [
    {"level": 0, "label": "Sin riesgo identificado", "min_score": 0.0, "max_score": 0.15,
     "description": "No se identifican evidencias suficientes de la condición evaluada.",
     "action": "Registrar el resultado y mantener seguimiento ordinario.", "priority": "ordinaria"},
    {"level": 1, "label": "Bajo", "min_score": 0.15, "max_score": 0.35,
     "description": "Evidencia limitada o de baja relevancia.",
     "action": "Mantener monitoreo periódico.", "priority": "baja"},
    {"level": 2, "label": "Moderado", "min_score": 0.35, "max_score": 0.60,
     "description": "Evidencia que requiere seguimiento.",
     "action": "Programar revisión de información y evidencias.", "priority": "media"},
    {"level": 3, "label": "Alto", "min_score": 0.60, "max_score": 0.80,
     "description": "Evidencia relevante que requiere verificación prioritaria.",
     "action": "Priorizar verificación territorial y documental.", "priority": "alta"},
    {"level": 4, "label": "Crítico", "min_score": 0.80, "max_score": 1.0001,
     "description": "Evidencia que requiere evaluación y atención inmediata.",
     "action": "Solicitar evaluación especializada y verificación prioritaria.", "priority": "crítica"},
]

#: Contenido de cada criterio. Los valores son parámetros iniciales, no una validación científica.
DEFAULT_CRITERIA = [
    {
        "code": "clase_riesgo",
        "name": "Clase identificada por el modelo",
        "description": "Relevancia ambiental asociada a la clase predicha.",
        "source": "Modelo de clasificación aprobado (Fase 3)",
        "variable": "clase predicha",
        "unit": "categoría nominal",
        "rule": (
            "Deforestación → 1,00; Suelo desnudo → 0,75; Agricultura → 0,25; Cuerpos de agua → 0,10; "
            "Bosque → 0,00. Correspondencia configurable por clase."
        ),
        "weight": 0.30,
        "thresholds": {"deforestacion": 1.0, "suelo_desnudo": 0.75, "agricultura": 0.25,
                       "cuerpos_de_agua": 0.10, "bosque": 0.0},
        "justification": (
            "La clase es la evidencia visual directa del modelo. El peso alto refleja que el resto de "
            "criterios matizan esta señal, no la sustituyen."
        ),
        "evidence_quality": "media",
    },
    {
        "code": "probabilidad_calibrada",
        "name": "Probabilidad calibrada de la clase",
        "description": "Confianza calibrada de la predicción principal.",
        "source": "Inferencia + calibración de la Fase 6",
        "variable": "probabilidad calibrada",
        "unit": "proporción (0–1)",
        "rule": "p < 0,50 → 0,25; 0,50–0,70 → 0,50; 0,70–0,85 → 0,75; p ≥ 0,85 → 1,00.",
        "weight": 0.20,
        "thresholds": {"bajo": 0.50, "medio": 0.70, "alto": 0.85},
        "justification": (
            "Una probabilidad alta no equivale a certeza; el criterio premia la confianza calibrada y "
            "evita que una predicción débil eleve la severidad."
        ),
        "evidence_quality": "alta",
    },
    {
        "code": "extension_area",
        "name": "Extensión del área analizada",
        "description": "Superficie del lote o polígono evaluado.",
        "source": "Registro del caso (metadatos del lote)",
        "variable": "área",
        "unit": "hectáreas (ha)",
        "rule": "Normalización logarítmica: 0 ha → 0; 1 ha → 0,33; 10 ha → 0,66; ≥ 100 ha → 1,00.",
        "weight": 0.15,
        "thresholds": {"baja": 1.0, "media": 10.0, "alta": 100.0},
        "justification": (
            "La magnitud del área modula la relevancia de la evidencia: el mismo patrón no tiene el "
            "mismo alcance en 0,5 ha que en 200 ha. La escala logarítmica evita que los lotes grandes "
            "dominen la puntuación."
        ),
        "evidence_quality": "media",
    },
    {
        "code": "cercania_sensibles",
        "name": "Cercanía a zonas ambientalmente sensibles",
        "description": "Proximidad a áreas protegidas o de conservación.",
        "source": "Registro del caso o capa territorial",
        "variable": "distancia a zona sensible",
        "unit": "kilómetros (km)",
        "rule": "≥ 5 km o no sensible → 0,00; 2–5 km → 0,40; < 2 km → 0,75; dentro del área → 1,00.",
        "weight": 0.10,
        "thresholds": {"muy_cerca": 2.0, "cerca": 5.0},
        "justification": (
            "La cercanía a zonas sensibles incrementa la consecuencia potencial del cambio detectado. "
            "Requiere una capa territorial verificada; si no existe, el criterio queda sin dato."
        ),
        "evidence_quality": "baja",
    },
    {
        "code": "incertidumbre",
        "name": "Incertidumbre de la predicción",
        "description": "Entropía, margen y resultado OOD de la inferencia.",
        "source": "Motor de incertidumbre y detección OOD (Fase 6)",
        "variable": "entropía normalizada y estado OOD",
        "unit": "proporción (0–1) y booleano",
        "rule": (
            "Entropía normalizada < 0,3 → 0,00; 0,3–0,5 → 0,40; 0,5–0,7 → 0,70; ≥ 0,7 → 1,00. "
            "Si la entrada es OOD, el criterio se fija en 1,00."
        ),
        "weight": 0.10,
        "thresholds": {"baja": 0.30, "media": 0.50, "alta": 0.70},
        "justification": (
            "La incertidumbre no es evidencia de riesgo, pero sí de fragilidad de la evidencia: un caso "
            "incierto exige revisión antes de concluir."
        ),
        "evidence_quality": "alta",
    },
    {
        "code": "consistencia_datos",
        "name": "Consistencia de los datos disponibles",
        "description": "Completitud de los metadatos del caso (fecha, coordenadas, sensor, CRS).",
        "source": "Metadatos del caso",
        "variable": "proporción de campos completos",
        "unit": "proporción (0–1)",
        "rule": "r = 1 − completitud; con menos de la mitad de los campos, el criterio no se evalúa.",
        "weight": 0.15,
        "thresholds": {"minimo_campos": 0.5},
        "justification": (
            "La ausencia de información no equivale a ausencia de riesgo. Este criterio impide que un "
            "caso mal documentado se clasifique como «sin riesgo»."
        ),
        "evidence_quality": "media",
    },
]

CLASS_RISK = {
    "deforestación": 1.0,
    "deforestacion": 1.0,
    "suelo desnudo": 0.75,
    "agricultura": 0.25,
    "cuerpos de agua": 0.10,
    "bosque": 0.0,
}

MIN_WEIGHT = 0.65


def _band(value: float, low: float, mid: float, high: float) -> float:
    if value < low:
        return 0.0
    if value < mid:
        return 0.40
    if value < high:
        return 0.70
    return 1.0


def _field(item, key, default=None):
    """Lee el valor tanto de un objeto ORM como de un diccionario."""
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _criterion_rows(db_criteria: list) -> list[dict]:
    rows = []
    for item in db_criteria:
        rows.append({
            "code": _field(item, "code"),
            "name": _field(item, "name"),
            "description": _field(item, "description", ""),
            "source": _field(item, "source", ""),
            "variable": _field(item, "variable", ""),
            "unit": _field(item, "unit", ""),
            "rule": _field(item, "rule", ""),
            "weight": float(_field(item, "weight", 0.0)),
            "thresholds": _field(item, "thresholds", {}) or {},
            "justification": _field(item, "justification", ""),
            "evidence_quality": _field(item, "evidence_quality", "media"),
            "is_active": bool(_field(item, "is_active", True)),
        })
    return rows


def evaluate(case: dict, criteria: list, levels: list | None = None) -> dict:
    """Calcula la severidad de un caso.

    ``case`` admite: predicted_class, calibrated_probability, probability, area_ha,
    near_sensitive, sensitive_distance_km, normalized_entropy, is_ood, metadata_completeness.
    """
    rows = [row for row in _criterion_rows(criteria) if row.get("is_active", True)]
    scale = levels or LEVELS
    predicted = (case.get("predicted_class") or "").strip()
    alerts: list[str] = []
    missing: list[str] = []
    evaluated: list[dict] = []

    if not predicted:
        return _undetermined(rows, scale, ["No existe predicción del modelo para el caso."])

    for row in rows:
        code = row["code"]
        weight = float(row["weight"])
        score = None
        value = None
        note = ""
        available = True
        if code == "clase_riesgo":
            value = predicted
            score = CLASS_RISK.get(predicted.lower())
            if score is None:
                score = 0.25
                note = "Clase sin correspondencia explícita: se asigna el valor mínimo de la escala."
        elif code == "probabilidad_calibrada":
            probability = case.get("calibrated_probability")
            if probability is None:
                probability = case.get("probability")
                note = "Se usa la probabilidad sin calibrar; la calibración no estaba disponible."
            if probability is None:
                available = False
                missing.append("probabilidad de la clase predicha")
            else:
                value = round(float(probability), 4)
                thresholds = row["thresholds"]
                band = _band(float(probability), float(thresholds.get("bajo", 0.5)),
                             float(thresholds.get("medio", 0.7)), float(thresholds.get("alto", 0.85)))
                class_risk = CLASS_RISK.get(predicted.lower(), 0.25)
                # La confianza solo aporta riesgo cuando la clase es relevante: una predicción
                # segura de «Bosque» no debe aumentar la severidad.
                score = band * (1.0 if class_risk >= 0.5 else 0.0)
                if class_risk < 0.5:
                    note = (
                        "Clase de riesgo bajo o nulo: la confianza no incrementa la severidad, "
                        "solo la respalda."
                    )
        elif code == "extension_area":
            area = case.get("area_ha")
            if area is None:
                available = False
                missing.append("extensión del área (ha)")
            else:
                value = round(float(area), 4)
                score = float(np.clip(np.log10(max(float(area), 1e-3)) / 2.0, 0.0, 1.0))
        elif code == "cercania_sensibles":
            distance = case.get("sensitive_distance_km")
            near = case.get("near_sensitive")
            if distance is None and near is None:
                available = False
                missing.append("distancia a zonas sensibles")
            elif distance is None:
                value = "sensible" if near else "no sensible"
                score = 1.0 if near else 0.0
                note = "Sin distancia: se usa el indicador booleano del registro."
            else:
                value = round(float(distance), 4)
                if float(distance) < 2:
                    score = 1.0
                elif float(distance) < 5:
                    score = 0.40
                else:
                    score = 0.0
        elif code == "incertidumbre":
            entropy = case.get("normalized_entropy")
            if case.get("is_ood"):
                score = 1.0
                value = "OOD"
                note = "Entrada fuera de distribución: la incertidumbre se fija en el máximo."
            elif entropy is None:
                available = False
                missing.append("entropía predictiva")
            else:
                value = round(float(entropy), 4)
                thresholds = row["thresholds"]
                score = _band(float(entropy), float(thresholds.get("baja", 0.3)),
                              float(thresholds.get("media", 0.5)), float(thresholds.get("alta", 0.7)))
        elif code == "consistencia_datos":
            completeness = case.get("metadata_completeness")
            if completeness is None:
                available = False
                missing.append("completitud de metadatos")
            else:
                value = round(float(completeness), 4)
                score = float(np.clip(1.0 - float(completeness), 0.0, 1.0))
                if float(completeness) < 0.5:
                    available = False
                    missing.append("metadatos suficientes")
                    note = "Menos del 50 % de los campos: no se evalúa, pero se registra la carencia."
        elif code == "cobertura_vegetal":
            # Criterio opcional si se configura en la base.
            group = predicted.lower()
            if group in {"bosque", "agricultura"}:
                score, value = 0.0, "cobertura presente"
            elif group in {"deforestación", "deforestacion", "suelo desnudo"}:
                score, value = 1.0, "cobertura ausente o reducida"
            else:
                available = False
                missing.append("información de cobertura vegetal")

        evaluated.append({
            **row,
            "value": value,
            "score": round(float(score), 4) if score is not None else None,
            "available": available,
            "note": note,
            "contribution": round(weight * float(score), 4) if (score is not None and available) else None,
        })
        if available and score is not None and score >= 0.7 and weight >= 0.10:
            alerts.append(f"{row['name']}: valor {value} (aporte {weight * float(score):.2f}).")

    available_rows = [row for row in evaluated if row["available"] and row["score"] is not None]
    available_weight = sum(row["weight"] for row in available_rows)
    if available_weight < MIN_WEIGHT:
        return _undetermined(
            evaluated, scale,
            [f"Solo se pudo evaluar el {available_weight * 100:.0f} % del peso de los criterios."] + missing,
            alerts=alerts,
        )

    score = sum(row["weight"] * row["score"] for row in available_rows) / available_weight
    score = float(np.clip(score, 0.0, 1.0))
    level = _level_for(score, scale)
    rules: list[str] = [f"Puntuación normalizada sobre el peso disponible ({available_weight:.2f})."]

    if case.get("is_ood") and level > 2:
        level = 2
        rules.append("Regla: una entrada OOD limita el nivel a 2 (moderado) y exige revisión.")
        alerts.append("Entrada fuera de distribución: severidad limitada a moderado.")
    if missing and level == 0:
        level = 1
        rules.append("Regla: con información faltante no se asigna el nivel 0.")
        alerts.append("Información incompleta: no se asigna «sin riesgo identificado».")
    if case.get("high_uncertainty"):
        alerts.append("Incertidumbre elevada: se recomienda revisión humana.")

    label = next((item["label"] for item in scale if item["level"] == level), "")
    justification = _justification(predicted, score, level, label, evaluated, alerts, missing, case)
    return {
        "score": round(score, 4),
        "level": level,
        "label": label,
        "status": "determinada",
        "criteria": evaluated,
        "alerts": alerts,
        "missing": missing,
        "justification": justification,
        "rules_applied": rules,
        "config_snapshot": {
            "weights": {row["code"]: row["weight"] for row in evaluated},
            "available_weight": round(available_weight, 4),
            "min_weight": MIN_WEIGHT,
            "levels": [{"level": item["level"], "min": item["min_score"], "max": item["max_score"]} for item in scale],
        },
    }


def _level_for(score: float, scale: list) -> int:
    for item in scale:
        if float(item["min_score"]) <= score < float(item["max_score"]):
            return int(item["level"])
    return int(scale[-1]["level"])


def _undetermined(rows: list, scale: list, reasons: list[str], alerts: list[str] | None = None) -> dict:
    return {
        "score": None,
        "level": None,
        "label": "Severidad no determinada: información insuficiente",
        "status": "no_determinada",
        "criteria": rows if rows and rows and rows[0].get("score") is not None else [
            {**row, "value": None, "score": None, "available": False,
             "note": "No evaluado: datos insuficientes.", "contribution": None}
            for row in rows
        ],
        "alerts": alerts or [],
        "missing": reasons,
        "justification": (
            "No se asigna nivel de severidad porque la información disponible no cubre el mínimo "
            "requerido. La ausencia de datos no se interpreta como ausencia de riesgo."
        ),
        "rules_applied": ["Regla: sin datos suficientes no se determina la severidad."],
        "config_snapshot": {"levels": [{"level": item["level"]} for item in scale]},
    }


def _justification(predicted: str, score: float, level: int, label: str, rows: list,
                   alerts: list[str], missing: list[str], case: dict) -> str:
    contributing = sorted(
        [row for row in rows if row["available"] and row["score"] is not None],
        key=lambda row: row["weight"] * row["score"],
        reverse=True,
    )[:3]
    parts = [
        f"El caso presenta una severidad {label.lower()} (nivel {level}) con una puntuación de "
        f"{score:.3f} sobre 1, calculada con los criterios configurados."
    ]
    if contributing:
        detail = "; ".join(
            f"{row['name']} = {row['value']} (r = {row['score']:.2f}, peso {row['weight']:.2f})"
            for row in contributing
        )
        parts.append(f"Los criterios de mayor aporte son: {detail}.")
    if case.get("is_ood"):
        parts.append("La entrada se detectó como fuera de distribución, por lo que la evidencia es frágil.")
    if missing:
        parts.append("Faltan datos para: " + ", ".join(sorted(set(missing))) + ".")
    if alerts:
        parts.append("Alertas registradas: " + " ".join(alerts))
    parts.append(
        "La escala y los pesos son parámetros iniciales configurables, no una clasificación oficial; "
        "la decisión final corresponde a la revisión especializada."
    )
    return " ".join(parts)


def recommendation(level: int | None, status: str, high_uncertainty: bool, is_ood: bool) -> dict:
    if status == "no_determinada" or level is None:
        return {
            "action": "Completar la información del caso y repetir la evaluación antes de emitir una conclusión.",
            "priority": "media",
            "pending": ["severidad determinada", "metadatos completos"],
            "next_step": "Revisión de datos y nueva inferencia",
            "disclaimer": "Sin información suficiente no se emite recomendación de riesgo.",
        }
    level_row = next(item for item in LEVELS if item["level"] == level)
    pending: list[str] = []
    if is_ood:
        pending.append("verificación de que la imagen corresponde al área y fecha declaradas")
    if high_uncertainty:
        pending.append("revisión por especialista por incertidumbre elevada")
    if level >= 3:
        pending.append("contraste con registros oficiales (Geobosques, MIDAGRI)")
    if level >= 2:
        pending.append("verificación territorial del polígono")
    return {
        "action": level_row["action"],
        "priority": level_row["priority"],
        "pending": pending,
        "next_step": "Validación del especialista",
        "disclaimer": (
            "Recomendación orientativa. Una alerta del modelo no es una infracción comprobada ni una "
            "conclusión normativa; debe contrastarse con evidencia territorial y documental."
        ),
    }
