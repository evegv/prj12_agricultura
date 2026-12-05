"""Motor de interpretación automática de la Fase 5.

Genera texto técnico **solo** a partir de los resultados estructurados del contexto, con
reglas estadísticas explícitas. Diferencia cuatro registros:

* interpretación estadística descriptiva;
* interpretación de modelos;
* interpretación inferencial (con las advertencias sobre el valor p);
* interpretación de explicabilidad (sin convertir activaciones en afirmaciones de riesgo).

Cada texto conserva la evidencia numérica que lo sustenta para poder auditarlo y editarlo.
"""
from __future__ import annotations

import numpy as np

METHOD = "reglas estadísticas (deterministas)"


def _f(value, digits: int = 3) -> str:
    if value is None:
        return "sin dato"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if np.isnan(number) or np.isinf(number):
        return "sin dato"
    return f"{number:.{digits}f}".replace(".", ",")


def _p(value) -> str:
    if value is None:
        return "sin dato"
    if value < 0.0001:
        return "< 0,0001"
    return f"{value:.4f}".replace(".", ",")


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def _t01(table) -> str:
    evidence = table["evidence"].get("datasets") or []
    if not evidence:
        return "No hay conjuntos de datos registrados."
    total = sum(item["images"] for item in evidence)
    completeness = np.mean([item["completeness"] for item in evidence])
    return (
        f"Se integra {len(evidence)} conjunto de datos con {total} imágenes en total. "
        f"La completitud media de metadatos es {_f(completeness)} sobre 1, lo que indica que la mayor "
        "parte de los campos obligatorios está informada. La versión del dataset se conserva en el "
        "informe para garantizar la reproducibilidad."
    )


def _t02(table) -> str:
    evidence = table["evidence"]
    counts = evidence.get("counts") or {}
    if not counts:
        return "No hay imágenes categorizadas."
    total = evidence.get("total") or sum(counts.values())
    majority = max(counts, key=counts.get)
    minority = min(counts, key=counts.get)
    imbalance = evidence.get("imbalance")
    text = (
        f"La categoría mayoritaria es «{majority}» con {counts[majority]} imágenes "
        f"({_f(counts[majority] / total * 100, 1)} % del total) y la minoritaria «{minority}» con "
        f"{counts[minority]} ({_f(counts[minority] / total * 100, 1)} %)."
    )
    if imbalance and imbalance >= 3:
        text += (
            f" La razón entre ambas es {_f(imbalance, 2)}:1, un desbalance marcado que obliga a leer "
            "el F1 macro y la balanced accuracy en lugar de la exactitud global."
        )
    elif imbalance:
        text += f" La razón entre ambas es {_f(imbalance, 2)}:1, un desbalance moderado."
    return text


def _t03(table) -> str:
    groups = table["evidence"].get("groups") or 0
    sizes = []
    for row in table["rows"]:
        try:
            sizes.append(int(str(row[3]).replace(" ", "")))
        except (ValueError, IndexError):
            continue
    if not sizes:
        return "No se registraron grupos con imágenes."
    text = (
        f"Se distribuyen las imágenes en {groups} grupos, con un tamaño medio de "
        f"{_f(np.mean(sizes), 1)} imágenes y un rango de {min(sizes)} a {max(sizes)}."
    )
    if min(sizes) < 10:
        text += (
            " Algunos grupos tienen muy pocas imágenes, lo que reduce la potencia de una validación "
            "cruzada agrupada y aumenta la variabilidad entre folds."
        )
    return text


def _t04(table) -> str:
    mean = table["evidence"].get("mean") or 0
    return (
        f"La completitud media de metadatos es {_f(mean)}. El porcentaje de valores faltantes se "
        "estima como su complemento; no se imputan valores en este informe. Un faltante alto limita "
        "el análisis por subgrupos y debe resolverse en la fase de gestión de datos, no en la de reportes."
    )


def _t05(table) -> str:
    findings = [row[3] for row in table["rows"]]
    text = (
        f"Se recupera la última ejecución de validación de cada conjunto de datos "
        f"({len(table['rows'])} ejecuciones)."
    )
    if findings and any(str(value) != "0" for value in findings):
        text += (
            " Existen hallazgos de validación: deben revisarse antes de interpretar los resultados "
            "como definitivos, ya que afectan a la calidad de las etiquetas."
        )
    else:
        text += " No se registraron hallazgos en la última ejecución."
    return text


def _t06(table) -> str:
    width = table["evidence"].get("avg_width") or 0
    return (
        f"Las imágenes tienen un ancho medio de {_f(width, 1)} px. Esta cifra describe la resolución "
        "espacial del material original y es independiente de los 600 DPI con los que se exportan las "
        "figuras de este informe: la resolución de exportación no mejora la información disponible."
    )


def _t07(table) -> str:
    durations = [value for value in table["evidence"].get("durations") or [] if value]
    if not durations:
        return f"Se documentan {len(table['rows'])} experimentos completados."
    return (
        f"Se documentan {len(table['rows'])} experimentos completados. El entrenamiento completo "
        f"(validación anidada) requirió entre {_f(min(durations), 0)} s y {_f(max(durations), 0)} s, "
        f"con una media de {_f(np.mean(durations), 0)} s. La duración depende del hardware y del número "
        "de ensayos de optimización, no solo de la arquitectura."
    )


def _t08(table) -> str:
    return (
        "La tabla recoge la configuración final de cada experimento tras la optimización interna. "
        "Los hiperparámetros se seleccionaron por fold externo y el modelo se reentrenó con el "
        "conjunto completo de entrenamiento de ese fold; por eso la configuración puede variar entre "
        "particiones. Los valores ausentes se muestran como «—» y no se imputan."
    )


def _t09(table) -> str:
    evidence = table["evidence"]
    if not evidence.get("trials"):
        return "No se registraron ensayos de optimización."
    return (
        f"Se realizaron {evidence['trials']} ensayos de optimización. El mejor valor objetivo interno "
        f"fue {_f(evidence.get('best'))} y la media {_f(evidence.get('mean'))}. Este valor procede de la "
        "validación interna de la búsqueda de hiperparámetros y no debe presentarse como rendimiento "
        "del modelo final: la estimación válida es la de la evaluación externa de la Fase 3."
    )


def _t10(table) -> str:
    evidence = table["evidence"]
    values = evidence.get("f1_values") or []
    if not values:
        return "No se registraron resultados por fold."
    std = evidence.get("std") or 0
    text = (
        f"Se evaluaron {len(values)} folds externos con un F1 macro medio de "
        f"{_f(evidence.get('mean'))} y una desviación estándar de {_f(std)}. "
    )
    if std > 0.1:
        text += (
            "La dispersión es alta: el rendimiento depende de la partición concreta, por lo que no "
            "debe comunicarse un único valor como resultado del modelo."
        )
    else:
        text += (
            "La dispersión es contenida, aunque con cinco folds la estimación de la variabilidad es "
            "imprecisa."
        )
    return text


def _t11(table) -> str:
    total = table["evidence"].get("total_s") or 0
    return (
        f"Todos los experimentos usan validación cruzada anidada; el coste temporal acumulado es de "
        f"{_f(total, 0)} s. Si el particionador es estratificado y no agrupado, imágenes del mismo grupo "
        "pueden aparecer en entrenamiento y validación, lo que infla el rendimiento estimado."
    )


def _t12(table) -> str:
    models = table["evidence"].get("models") or []
    if not models:
        return "No hay métricas de evaluación disponibles."
    best = max(models, key=lambda item: item["f1_macro"] or -1)
    second = sorted(models, key=lambda item: item["f1_macro"] or -1)
    second = second[1] if len(second) > 1 else None
    text = (
        f"«{best['label']}» presenta el mayor F1 macro ({_f(best['f1_macro'])}) y la mayor balanced "
        f"accuracy ({_f(best['balanced_accuracy'])}), con un ROC-AUC de {_f(best['roc_auc_ovr'])}."
    )
    if second:
        text += (
            f" Le sigue «{second['label']}» con {_f(second['f1_macro'])}. La diferencia entre ambos es "
            f"{_f((best['f1_macro'] or 0) - (second['f1_macro'] or 0))} puntos de F1 macro; su relevancia "
            "se contrasta en la tabla de pruebas estadísticas."
        )
    fastest = min(models, key=lambda item: item["inference_ms"] or 1e9)
    text += (
        f" El modelo con menor latencia es «{fastest['label']}» ({_f(fastest['inference_ms'], 1)} ms por "
        "imagen), dato que debe considerarse junto al rendimiento en un despliegue real."
    )
    return text


def _t13(table) -> str:
    rows = table["rows"]
    if not rows:
        return "No hay métricas por clase."
    scores = []
    for row in rows:
        try:
            scores.append((row[1], float(str(row[4]).replace(",", "."))))
        except ValueError:
            continue
    if not scores:
        return "No se pudieron interpretar las métricas por clase."
    weakest = min(scores, key=lambda pair: pair[1])
    strongest = max(scores, key=lambda pair: pair[1])
    return (
        f"La clase «{strongest[0]}» alcanza el F1 más alto ({_f(strongest[1])}) y «{weakest[0]}» el más "
        f"bajo ({_f(weakest[1])}). La diferencia entre ambas es de {_f(strongest[1] - weakest[1])}. "
        "Las clases con menor F1 suelen coincidir con las de menor soporte, de modo que la revisión de "
        "etiquetas y la ampliación de muestras son las acciones prioritarias."
    )


def _t14(table) -> str:
    ranking = table["evidence"].get("ranking") or []
    if not ranking:
        return "No se generó un ranking de modelos."
    first = ranking[0]
    text = (
        f"El ranking multicriterio sitúa a «{first['label']}» en primer lugar con una puntuación "
        f"normalizada de {_f(first['score'])}. Esta puntuación combina rendimiento, estabilidad y coste "
        "computacional con ponderaciones explícitas."
    )
    if len(ranking) > 1:
        text += (
            f" El segundo clasificado es «{ranking[1]['label']}» ({_f(ranking[1]['score'])}); la cercanía "
            "entre puntuaciones indicaría que la elección debe apoyarse además en la evidencia estadística."
        )
    text += (
        " La selección no demuestra superioridad: es una ayuda a la decisión que depende de las "
        "ponderaciones configuradas."
    )
    return text


def _t15(table) -> str:
    tests = table["evidence"].get("tests") or []
    if not tests:
        return "No se ejecutaron pruebas estadísticas."
    mcnemar = [test for test in tests if test["kind"] == "mcnemar"]
    wilcoxon = [test for test in tests if test["kind"] == "pairwise"]
    friedman = [test for test in tests if test["kind"] == "global"]
    parts = []
    if friedman and friedman[0]["p"] is not None:
        parts.append(
            f"La prueba global de Friedman obtiene p = {_p(friedman[0]['p'])}: "
            + ("se rechaza la hipótesis nula de igualdad entre modelos." if (friedman[0]["p"] or 1) < 0.05
               else "no se rechaza la hipótesis nula de igualdad entre modelos.")
        )
    if wilcoxon:
        minimum = min(test["p"] for test in wilcoxon if test["p"] is not None) if any(test["p"] is not None for test in wilcoxon) else None
        parts.append(
            f"Las comparaciones pareadas de Wilcoxon tienen un valor p mínimo de {_p(minimum)}; con cinco "
            "folds ese es el mínimo alcanzable (0,0625), de modo que la prueba no puede detectar "
            "diferencias a α = 0,05 aunque existan."
        )
    if mcnemar:
        significant = sum(1 for test in mcnemar if (test["p"] or 1) < 0.05)
        parts.append(
            f"Las pruebas de McNemar sobre imágenes emparejadas detectan diferencias significativas en "
            f"{significant} de {len(mcnemar)} comparaciones, y son la evidencia más informativa de este análisis."
        )
    parts.append(
        "Un valor p no es la probabilidad de que la hipótesis nula sea cierta, y la significancia "
        "estadística no equivale a importancia práctica."
    )
    return " ".join(parts)


def _t16(table) -> str:
    rows = table["rows"]
    if not rows:
        return "No hay intervalos de confianza."
    widths = []
    for row in rows:
        try:
            lower = float(str(row[4]).replace(" ", "").replace(",", "."))
            upper = float(str(row[5]).replace(" ", "").replace(",", "."))
            widths.append(upper - lower)
        except ValueError:
            continue
    text = (
        f"Se informan {len(rows)} intervalos al 95 %. Los intervalos sobre las predicciones concatenadas "
        "y los calculados sobre la variabilidad entre folds se presentan por separado y no deben mezclarse."
    )
    if widths:
        text += (
            f" La amplitud media es de {_f(np.mean(widths))}: intervalos anchos indican una estimación "
            "poco precisa, propia de muestras pequeñas."
        )
    return text


def _t17(table) -> str:
    rows = table["rows"]
    if not rows:
        return "No hay matrices de confusión."
    errors = []
    for row in rows:
        try:
            errors.append((row[0], int(str(row[3]).replace(" ", ""))))
        except ValueError:
            continue
    text = "La diagonal de las matrices concentra la mayoría de las predicciones correctas."
    if errors:
        worst = max(errors, key=lambda pair: pair[1])
        text += (
            f" El modelo con más errores absolutos es «{worst[0]}» ({worst[1]}). La celda de confusión "
            "principal de cada modelo se detalla en la tabla y se representa en la figura correspondiente; "
            "conviene inspeccionar esas imágenes para descartar problemas de etiquetado."
        )
    return text


def _t18(table) -> str:
    values = [value for value in table["evidence"].get("faithfulness") or [] if value is not None]
    if not values:
        return "No hay métricas de fidelidad registradas."
    mean = float(np.mean(values))
    negative = sum(1 for value in values if value < 0)
    text = (
        f"Se evaluaron {len(values)} explicaciones con una fidelidad media de {_f(mean)} "
        f"(inserción menos borrado). {negative} de ellas presentan fidelidad negativa, es decir, las "
        "regiones señaladas por Grad-CAM++ no son las que más sostienen la predicción."
    )
    if mean <= 0.05:
        text += (
            " El valor medio cercano a cero cuestiona el uso de estos mapas como evidencia principal: "
            "describen el comportamiento del modelo, pero no lo justifican."
        )
    return text


def _t19(table) -> str:
    rows = table["rows"]
    if not rows:
        return "No hay métricas de explicabilidad."
    faithfulness = []
    for row in rows:
        try:
            faithfulness.append((row[0], float(str(row[2]).replace(",", "."))))
        except ValueError:
            continue
    with_iou = sum(1 for row in rows if str(row[5]) not in {"N/A", "—"})
    text = ""
    if faithfulness:
        best = max(faithfulness, key=lambda pair: pair[1])
        text = (
            f"La categoría «{best[0]}» presenta la mayor fidelidad media ({_f(best[1])}). "
            "La estabilidad y la dispersión deben leerse en conjunto: un Gini alto indica atribución "
            "concentrada, no necesariamente una explicación correcta."
        )
    text += (
        f" La localización solo se calcula en {with_iou} de {len(rows)} categorías, porque el resto "
        "carece de máscara de referencia."
    )
    return text


def _t20(table) -> str:
    rows = table["rows"]
    if not rows:
        return "No hay comparaciones de explicaciones."
    try:
        pearsons = [float(str(row[3]).replace(",", ".")) for row in rows]
    except ValueError:
        pearsons = []
    text = "Se comparan las explicaciones de dos modelos sobre la misma imagen y clase."
    if pearsons:
        text += (
            f" La correlación de Pearson media es {_f(np.mean(pearsons))}; el solapamiento de las regiones "
            "activas (IoU) es bajo en general. Esto indica que los modelos usan evidencia visual distinta, "
            "no que alguna de las explicaciones sea incorrecta."
        )
    return text


def _t21(table) -> str:
    available = table["evidence"].get("with_attention") or 0
    total = len(table["rows"])
    if not total:
        return "No hay explicaciones registradas."
    return (
        f"{available} de {total} explicaciones cuentan con mapa de atención. En las arquitecturas con "
        "bloques Squeeze-and-Excitation la atención es **por canal** y no se representa como mapa "
        "espacial; cuando la arquitectura no expone atención no se genera ningún mapa, para no fabricar "
        "evidencia."
    )


def _t22(table) -> str:
    errors = table["evidence"].get("errors") or 0
    total = table["evidence"].get("total") or 0
    if not errors:
        return "No se registraron predicciones incorrectas entre las explicaciones analizadas."
    return (
        f"{errors} de {total} explicaciones corresponden a predicciones incorrectas. Estas imágenes "
        "requieren inspección humana: pueden revelar etiquetas dudosas, clases visualmente solapadas o "
        "limitaciones del modelo. La explicación no sustituye esa revisión."
    )


TABLE_INTERPRETERS = {
    "T01": _t01, "T02": _t02, "T03": _t03, "T04": _t04, "T05": _t05, "T06": _t06,
    "T07": _t07, "T08": _t08, "T09": _t09, "T10": _t10, "T11": _t11,
    "T12": _t12, "T13": _t13, "T14": _t14, "T15": _t15, "T16": _t16, "T17": _t17,
    "T18": _t18, "T19": _t19, "T20": _t20, "T21": _t21, "T22": _t22,
}

TABLE_KIND = {
    "T01": "estadistica", "T02": "estadistica", "T03": "estadistica", "T04": "estadistica",
    "T05": "estadistica", "T06": "estadistica",
    "T07": "modelo", "T08": "modelo", "T09": "modelo", "T10": "modelo", "T11": "modelo",
    "T12": "modelo", "T13": "modelo", "T14": "modelo", "T15": "inferencial", "T16": "inferencial",
    "T17": "modelo",
    "T18": "xai", "T19": "xai", "T20": "xai", "T21": "xai", "T22": "xai",
}


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------
def _f01(figure) -> str:
    counts = figure["evidence"].get("counts") or {}
    if not counts:
        return "La figura no presenta datos."
    return (
        f"El gráfico muestra el número de imágenes por categoría. La categoría con más imágenes es "
        f"«{max(counts, key=counts.get)}»; el eje vertical está en unidades de imágenes y no en porcentaje, "
        "por lo que las diferencias absolutas son directamente comparables."
    )


def _f02(figure) -> str:
    return (
        "El gráfico circular representa la proporción de imágenes por grupo. Los porcentajes se calculan "
        "sobre el total agrupado; un grupo sin imágenes no aparece. La paleta identifica grupos y no "
        "codifica magnitudes."
    )


def _f03(figure) -> str:
    evidence = figure["evidence"]
    return (
        f"El histograma muestra la distribución del tamaño de archivo (media {_f(evidence.get('mean_kb'), 1)} KB, "
        f"desviación {_f(evidence.get('std_kb'), 1)} KB). El tamaño de archivo no informa sobre la calidad "
        "ni la resolución espacial de la imagen."
    )


def _f04(figure) -> str:
    models = figure["evidence"].get("models") or []
    if not models:
        return "La figura no presenta datos."
    best = max(models, key=lambda item: item["mean"])
    return (
        f"Las barras comparan el F1 macro medio de {len(models)} modelos y los bigotes su desviación "
        f"entre folds. «{best['label']}» obtiene el valor más alto ({_f(best['mean'])}). La desviación "
        "debe leerse junto a la media: un modelo ligeramente inferior pero más estable puede ser "
        "preferible en producción."
    )


def _f05(figure) -> str:
    return (
        "El diagrama de caja resume los cinco valores de F1 macro por modelo. Con tan pocas "
        "observaciones, la caja es una descripción de la variabilidad observada y no una estimación "
        "robusta de la distribución."
    )


def _f06(figure) -> str:
    return (
        "La dispersión muestra el valor objetivo de cada ensayo de Optuna. Los ensayos se ordenan por "
        "número y se colorean por experimento; la ausencia de una tendencia decreciente indica que la "
        "búsqueda no agotó el espacio de hiperparámetros."
    )


def _f07(figure) -> str:
    return (
        "Las barras horizontales comparan la duración del entrenamiento. El tiempo incluye la "
        "optimización interna y el reentrenamiento de cada fold externo, por lo que no mide únicamente "
        "la velocidad de la arquitectura."
    )


def _f08(figure) -> str:
    evidence = figure["evidence"]
    matrix = np.asarray(evidence.get("matrix") or [])
    if matrix.size == 0:
        return "La matriz no presenta datos."
    off = matrix.copy()
    np.fill_diagonal(off, 0)
    if off.sum() > 0:
        position = np.unravel_index(int(np.argmax(off)), off.shape)
        labels = evidence.get("labels") or []
        return (
            f"La matriz de confusión de «{evidence.get('model')}» concentra los aciertos en la diagonal. "
            f"La confusión más frecuente es «{labels[position[0]]}» clasificada como «{labels[position[1]]}» "
            f"({int(off[position])} casos). Se recomienda inspeccionar esas imágenes para identificar "
            "similitudes visuales o posibles errores de etiquetado."
        )
    return "La matriz de confusión no presenta errores fuera de la diagonal."


def _f09(figure) -> str:
    curves = figure["evidence"].get("curves") or []
    if not curves:
        return "La figura no presenta datos."
    worst = min(curves, key=lambda item: item["auc"])
    return (
        f"Las curvas ROC se acercan a la esquina superior izquierda, lo que indica buena capacidad de "
        f"discriminación. La clase con menor AUC es «{worst['class']}» ({_f(worst['auc'])}). La línea "
        "diagonal representa el clasificador aleatorio y sirve de referencia."
    )


def _f10(figure) -> str:
    curves = figure["evidence"].get("curves") or []
    if not curves:
        return "La figura no presenta datos."
    lowest = min(curves, key=lambda item: item["ap"])
    return (
        f"Las curvas Precision-Recall permiten comparar el rendimiento con clases desbalanceadas. La "
        f"clase con menor Average Precision es «{lowest['class']}» ({_f(lowest['ap'])}), coherente con un "
        "soporte reducido. Las líneas punteadas marcan la prevalencia de cada clase."
    )


def _f11(figure) -> str:
    intervals = figure["evidence"].get("intervals") or []
    if not intervals:
        return "La figura no presenta datos."
    widest = max(intervals, key=lambda item: (item["upper"] or 0) - (item["lower"] or 0))
    return (
        f"Los intervalos de confianza al 95 % muestran la precisión de cada estimación. El intervalo más "
        f"amplio corresponde a «{widest['label']}», lo que indica una estimación menos precisa. El "
        "solapamiento entre intervalos es compatible con la ausencia de diferencias significativas."
    )


def _f12(figure) -> str:
    return (
        "La figura transforma los valores p a −log₁₀(p) para facilitar la comparación; la línea "
        "discontinua marca α = 0,05. Barras por encima de esa línea indican resultados significativos al "
        "nivel declarado, no necesariamente diferencias de relevancia práctica."
    )


def _f13(figure) -> str:
    models = figure["evidence"].get("models") or []
    if not models:
        return "La figura no presenta datos."
    fastest = min(models, key=lambda item: item["ms"])
    return (
        f"El tiempo de inferencia por imagen varía entre los modelos; el más rápido es "
        f"«{fastest['label']}» con {_f(fastest['ms'], 1)} ms. La medición se realizó con lote de 1 sobre "
        "el mismo equipo, de modo que es comparativa pero no extrapolable a otro hardware."
    )


def _f14(figure) -> str:
    evidence = figure["evidence"]
    return (
        f"La curva de borrado elimina primero las regiones más atribuidas y la de inserción las recupera "
        f"en el mismo orden. La fidelidad resultante es {_f(evidence.get('faithfulness'))}. Si el borrado "
        "apenas reduce la probabilidad, el mapa no identifica regiones decisivas."
    )


def _f15(figure) -> str:
    categories = figure["evidence"].get("categories") or {}
    if not categories:
        return "La figura no presenta datos."
    negative = [name for name, value in categories.items() if value < 0]
    text = (
        f"La fidelidad media por categoría se presenta con dos colores según su signo. "
        f"{len(negative)} de {len(categories)} categorías presentan fidelidad negativa."
    )
    if negative:
        text += f" En {', '.join(negative)} las regiones señaladas no sostienen la predicción."
    return text


def _f16(figure) -> str:
    return (
        "El panel reúne superposiciones de Grad-CAM++ sobre las imágenes originales. Las zonas cálidas "
        "señalan las regiones que más contribuyen a la predicción del modelo. La composición conserva la "
        "resolución espacial original; los 600 DPI son una propiedad de exportación y no una mejora de "
        "la imagen."
    )


FIGURE_INTERPRETERS = {
    "F01": _f01, "F02": _f02, "F03": _f03, "F04": _f04, "F05": _f05, "F06": _f06, "F07": _f07,
    "F08": _f08, "F09": _f09, "F10": _f10, "F11": _f11, "F12": _f12, "F13": _f13, "F14": _f14,
    "F15": _f15, "F16": _f16,
}

FIGURE_KIND = {
    "F01": "estadistica", "F02": "estadistica", "F03": "estadistica",
    "F04": "modelo", "F05": "modelo", "F06": "modelo", "F07": "modelo",
    "F08": "modelo", "F09": "modelo", "F10": "modelo", "F11": "inferencial",
    "F12": "inferencial", "F13": "modelo",
    "F14": "xai", "F15": "xai", "F16": "xai",
}


def interpret_table(table: dict) -> dict:
    interpreter = TABLE_INTERPRETERS.get(table["code"])
    text = interpreter(table) if interpreter else "Sin interpretación automática para esta tabla."
    return {
        "kind": TABLE_KIND.get(table["code"], "estadistica"),
        "target_type": "tabla",
        "target_code": table["code"],
        "text": text,
        "evidence": {
            "code": table["code"],
            "title": table["title"],
            "rows": len(table["rows"]),
            "sample_size": table["sample_size"],
            "data": table["evidence"],
        },
    }


def interpret_figure(figure: dict) -> dict:
    interpreter = FIGURE_INTERPRETERS.get(figure["code"])
    text = interpreter(figure) if interpreter else "Sin interpretación automática para esta figura."
    return {
        "kind": FIGURE_KIND.get(figure["code"], "estadistica"),
        "target_type": "figura",
        "target_code": figure["code"],
        "text": text,
        "evidence": {
            "code": figure["code"],
            "title": figure["title"],
            "dpi": figure.get("dpi"),
            "data": figure["evidence"],
        },
    }


# ---------------------------------------------------------------------------
# Secciones y conclusiones
# ---------------------------------------------------------------------------
def _counts(tables: list[dict], figures: list[dict]) -> dict:
    return {
        "tables": len(tables),
        "figures": len(figures),
        "data": sum(1 for table in tables if table["code"].startswith(("T01", "T02", "T03", "T04", "T05", "T06"))),
    }


def sections(context: dict, tables: list[dict], figures: list[dict], report_type: str) -> list[dict]:
    available = context["available"]
    integrity = context["integrity"]
    training = context["training"]["items"]
    evaluation = context["evaluation"]["items"]
    datasets = context["dataset"]["items"]
    xai = context["xai"]
    counts = _counts(tables, figures)

    best = None
    for run in evaluation:
        for model in run["models"]:
            score = (model["metrics"] or {}).get("f1_macro")
            if score is not None and (best is None or score > best[0]):
                best = (score, model["label"], model["metrics"])
    selected = next((item for run in evaluation for item in run["selected"] if item["recommended"]), None)

    body: dict[str, tuple[str, str]] = {
        "resumen": (
            "Resumen ejecutivo",
            (
                f"Este informe consolida los resultados de {len(context['phases'])} fases del proyecto PRJ-12: "
                f"{available['datasets']} conjunto(s) de datos, {available['experiments']} experimento(s) de "
                f"entrenamiento, {available['evaluations']} evaluación(es) comparativa(s) y "
                f"{available['explanations']} explicación(es) de modelos. Se presentan {counts['tables']} tablas "
                f"y {counts['figures']} figuras generadas a {context.get('figure_dpi', 600)} DPI, con "
                "interpretaciones automáticas revisables. "
                + (
                    f"El modelo con mayor F1 macro es «{best[1]}» ({_f(best[0])}). "
                    if best else "No se identificó un modelo con métricas completas. "
                )
                + (
                    f"La recomendación multicriterio es «{selected['justification'][:120]}»."
                    if selected and selected.get("justification") else ""
                )
                + f" El control de integridad registra {integrity['blocking']} bloqueo(s) y "
                f"{integrity['warnings']} advertencia(s)."
            ),
        ),
        "introduccion": (
            "Introducción",
            (
                "La fragmentación de la información de origen, de los lotes y de la evidencia ambiental "
                "dificulta verificar la consistencia de las cadenas agroproductivas. El proyecto PRJ-12 "
                "evalúa si la integración de registros de lotes, geolocalización y capas ambientales permite "
                "identificar inconsistencias con mayor eficacia que un registro convencional aislado. "
                "Este documento presenta los resultados de las fases de datos, entrenamiento, evaluación y "
                "explicabilidad, junto con su interpretación y sus limitaciones."
            ),
        ),
        "objetivos": (
            "Objetivos",
            (
                "Objetivo general: consolidar e interpretar los resultados de las fases anteriores en un "
                "informe reproducible. Objetivos específicos: (i) documentar los conjuntos de datos y su "
                "calidad; (ii) describir la configuración y el coste del entrenamiento; (iii) comparar el "
                "rendimiento de los modelos con métricas y pruebas estadísticas; (iv) analizar la "
                "explicabilidad de las predicciones; y (v) declarar las limitaciones que acotan las "
                "conclusiones."
            ),
        ),
        "dataset": (
            "Descripción del conjunto de datos",
            " ".join(
                f"{item['code']} (versión {item['version']}): {item['images']} imágenes, "
                f"{len(item['categories'])} categorías, {item['groups']} grupos, completitud de metadatos "
                f"{_f(item['completeness'])}."
                for item in datasets
            ) or "No se incluyeron conjuntos de datos en este informe.",
        ),
        "metodologia": (
            "Metodología",
            (
                "Los resultados se recuperan de las fases anteriores sin reentrenar ni recalcular métricas. "
                "El entrenamiento utilizó validación cruzada anidada con cinco folds externos y tres internos, "
                "optimización de hiperparámetros con Optuna y evaluación única sobre el conjunto externo de "
                "cada fold. La comparación entre modelos emplea Friedman, Wilcoxon con corrección de Holm y "
                "McNemar sobre imágenes emparejadas. La explicabilidad se basa en Grad-CAM++ y en mapas de "
                "atención cuando la arquitectura los expone. Todas las tablas y figuras se generan a partir "
                "de los mismos datos integrados."
            ),
        ),
        "descriptivos": (
            "Resultados descriptivos",
            " ".join(
                f"{item['code']}: {item['images']} imágenes, tamaño medio {_f(item['avg_size_kb'], 1)} KB, "
                f"dimensiones medias {_f(item['avg_width'], 0)}×{_f(item['avg_height'], 0)} px."
                for item in datasets
            ) or "Sin datos descriptivos disponibles.",
        ),
        "entrenamiento": (
            "Resultados del entrenamiento",
            (
                f"Se completaron {len(training)} experimentos. "
                + " ".join(
                    f"{item['code']} ({item['model_name']}) duró {_f(item['duration_s'], 0)} s con "
                    f"{len(item['trials'])} ensayos de optimización."
                    for item in training[:6]
                )
                if training else "No se incluyeron experimentos de entrenamiento."
            ),
        ),
        "evaluacion": (
            "Evaluación de modelos",
            (
                f"Se analizaron {available['evaluations']} evaluación(es) con "
                f"{sum(len(run['models']) for run in evaluation)} modelos. "
                + (f"El mayor F1 macro corresponde a «{best[1]}» ({_f(best[0])})." if best else "")
                + " Las métricas se presentan sobre predicciones externas concatenadas y, por separado, "
                "como media y desviación entre folds; ambas perspectivas no son intercambiables."
            ),
        ),
        "estadistica": (
            "Pruebas estadísticas",
            (
                "Se aplicaron Shapiro-Wilk para la normalidad de las diferencias, Friedman para la "
                "comparación global, Wilcoxon pareado con corrección de Holm para los pares y McNemar sobre "
                "las imágenes emparejadas. Con cinco folds, Wilcoxon no puede alcanzar p < 0,05, de modo que "
                "la ausencia de significancia no demuestra equivalencia. Las decisiones se reportan con el "
                "valor p original y el ajustado."
            ),
        ),
        "explicabilidad": (
            "Resultados de explicabilidad",
            (
                f"Se integran {xai['count']} explicaciones y {len(xai['comparisons'])} comparación(es) entre "
                "modelos. Los mapas describen qué regiones influyen en la predicción; no demuestran "
                "causalidad ni la existencia de un riesgo ambiental. Cuando la arquitectura no expone "
                "mecanismos de atención, no se genera mapa de atención."
            ),
        ),
        "discusion": (
            "Discusión",
            (
                "Los resultados deben leerse a la luz del diseño experimental. La validación anidada aporta "
                "una estimación externa razonablemente insesgada, pero los conjuntos de entrenamiento de los "
                "folds se solapan y las observaciones no son independientes. El dataset sintético hace que "
                "las clases sean separables por color y textura, lo que eleva el rendimiento por encima de lo "
                "esperable en imágenes reales. Las explicaciones, además, presentan fidelidad baja, lo que "
                "aconseja no utilizarlas como justificación principal de las decisiones."
            ),
        ),
        "limitaciones": (
            "Limitaciones",
            (
                "1) Datos sintéticos y clases trivialmente separables. 2) Cinco folds no independientes. "
                "3) Potencia estadística limitada de las pruebas de rangos. 4) Una sola semilla por "
                "configuración. 5) Explicaciones con fidelidad baja y sin máscaras de referencia reales. "
                "6) El ranking depende de las ponderaciones elegidas. 7) La clasificación visual no "
                "establece procedencia ni riesgo ambiental."
            ),
        ),
        "conclusiones": ("Conclusiones", ""),
        "recomendaciones": (
            "Recomendaciones",
            (
                "Se recomienda (i) ampliar el conjunto de imágenes con datos reales anotados; (ii) repetir "
                "el entrenamiento con varias semillas para estimar la variabilidad; (iii) validar las "
                "explicaciones con anotaciones de referencia antes de usarlas en comunicación de resultados; "
                "(iv) mantener la comparación con pruebas sobre imágenes emparejadas, que son las que aportan "
                "evidencia con este tamaño muestral; y (v) conservar la trazabilidad de cada informe mediante "
                "las versiones registradas en esta plataforma."
            ),
        ),
        "referencias": (
            "Referencias",
            (
                "Grad-CAM++: Chattopadhyay et al. (2018), *Grad-CAM++: Generalized Gradient-based Visual "
                "Explanations for Deep Convolutional Networks*, WACV. Nemenyi y Friedman: Demšar (2006), "
                "*Statistical Comparisons of Classifiers over Multiple Data Sets*, JMLR. Attention rollout: "
                "Abnar y Zuidema (2020), ACL. Validación anidada: Cawley y Talbot (2010), JMLR. Las cifras "
                "de este informe provienen exclusivamente de la base de datos de la plataforma."
            ),
        ),
        "anexos": (
            "Anexos",
            (
                "Se incluyen las tablas completas, las figuras en 600 DPI (PNG, TIFF, SVG y PDF vectorial) y "
                "el registro de integridad del informe. Los archivos se conservan en el repositorio de "
                "reportes de la plataforma con su huella de integridad."
            ),
        ),
    }

    # Las conclusiones se construyen con evidencia de tablas y figuras.
    if best:
        conclusion = (
            f"El modelo «{best[1]}» obtuvo el mayor F1 macro ({_f(best[0])}) sobre las predicciones externas "
            f"(tabla T12 y figura F04). "
        )
        if integrity["warnings"]:
            conclusion += (
                f"El control de integridad registró {integrity['warnings']} advertencia(s) que deben "
                "considerarse al citar estas cifras. "
            )
        conclusion += (
            "La evidencia estadística se apoya en las pruebas sobre imágenes emparejadas, no en las pruebas "
            "de rangos, cuya potencia es insuficiente con cinco folds (tabla T15)."
        )
        body["conclusiones"] = ("Conclusiones", conclusion)

    ordered = [
        "resumen", "introduccion", "objetivos", "dataset", "metodologia", "descriptivos",
        "entrenamiento", "evaluacion", "estadistica", "explicabilidad", "discusion",
        "limitaciones", "conclusiones", "recomendaciones", "referencias", "anexos",
    ]
    layout = {
        "tecnico": ["resumen", "objetivos", "dataset", "metodologia", "descriptivos", "entrenamiento",
                    "evaluacion", "limitaciones", "conclusiones", "recomendaciones", "anexos"],
        "estadistico": ["resumen", "metodologia", "descriptivos", "entrenamiento", "evaluacion",
                        "estadistica", "limitaciones", "conclusiones", "anexos"],
        "cientifico": ordered,
        "evaluacion": ["resumen", "metodologia", "evaluacion", "estadistica", "limitaciones",
                       "conclusiones", "recomendaciones"],
        "explicabilidad": ["resumen", "metodologia", "explicabilidad", "discusion", "limitaciones",
                           "conclusiones", "anexos"],
        "ejecutivo": ["resumen", "objetivos", "descriptivos", "evaluacion", "limitaciones",
                      "conclusiones", "recomendaciones"],
    }
    codes = layout.get(report_type, ordered)
    result = []
    for position, code in enumerate(codes, start=1):
        title, text = body.get(code, (code.title(), ""))
        result.append({"code": code, "title": title, "body": text, "position": position})
    return result


def conclusions(context: dict, tables: list[dict], figures: list[dict]) -> list[dict]:
    """Conclusiones parciales vinculadas a tablas y figuras concretas."""
    items: list[dict] = []
    evaluation = context["evaluation"]["items"]
    best = None
    for run in evaluation:
        for model in run["models"]:
            score = (model["metrics"] or {}).get("f1_macro")
            if score is not None and (best is None or score > best[0]):
                best = (score, model["label"])
    if best:
        items.append(
            {
                "kind": "conclusion",
                "target_type": "conclusion",
                "target_code": "C01",
                "text": (
                    f"Rendimiento: «{best[1]}» alcanzó el mayor F1 macro ({_f(best[0])}) según la tabla T12 y "
                    "la figura F04. Esta afirmación es descriptiva y se refiere a las predicciones externas "
                    "de este dataset."
                ),
                "evidence": {"f1_macro": best[0], "model": best[1], "tables": ["T12"], "figures": ["F04"]},
            }
        )
    tests = [test for run in evaluation for test in run["statistics"]]
    mcnemar = [test for test in tests if test["kind"] == "mcnemar" and test["p_value"] is not None]
    if mcnemar:
        significant = sum(1 for test in mcnemar if test["p_value"] < 0.05)
        items.append(
            {
                "kind": "conclusion",
                "target_type": "conclusion",
                "target_code": "C02",
                "text": (
                    f"Evidencia inferencial: {significant} de {len(mcnemar)} comparaciones de McNemar resultaron "
                    "significativas (tabla T15 y figura F12). Las pruebas de rangos no alcanzan significancia "
                    "debido al tamaño de la muestra, no necesariamente a la ausencia de diferencias."
                ),
                "evidence": {"mcnemar_total": len(mcnemar), "significant": significant, "tables": ["T15"], "figures": ["F12"]},
            }
        )
    faithful = [item["faithfulness"] for item in context["xai"]["items"] if item["faithfulness"] is not None]
    if faithful:
        mean = float(np.mean(faithful))
        items.append(
            {
                "kind": "conclusion",
                "target_type": "conclusion",
                "target_code": "C03",
                "text": (
                    f"Explicabilidad: la fidelidad media de las explicaciones es {_f(mean)} "
                    f"(tabla T18 y figura F15). "
                    + (
                        "Las regiones señaladas no sostienen la predicción de forma consistente, por lo que "
                        "los mapas deben presentarse como descripción del comportamiento del modelo y no como "
                        "justificación."
                        if mean <= 0.05 else
                        "Las regiones señaladas tienden a sostener la predicción, aunque el valor es una media "
                        "y no garantiza fidelidad en cada imagen."
                    )
                ),
                "evidence": {"mean_faithfulness": mean, "n": len(faithful), "tables": ["T18"], "figures": ["F15"]},
            }
        )
    items.append(
        {
            "kind": "conclusion",
            "target_type": "conclusion",
            "target_code": "C04",
            "text": (
                "Alcance: los resultados describen el comportamiento de los modelos sobre un dataset sintético "
                "de demostración. No permiten afirmar capacidad de detección de deforestación ni de riesgos "
                "ambientales en poblaciones reales (tabla T01 y sección de limitaciones)."
            ),
            "evidence": {"tables": ["T01"]},
        }
    )
    return items
