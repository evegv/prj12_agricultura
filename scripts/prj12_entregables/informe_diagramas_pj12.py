# -*- coding: utf-8 -*-
"""Contenido del informe técnico de diagramas de bloques de la metodología IA de PJ12.

Toda la metodología se deriva de los protocolos y del código verificable de PRJ-12/PJ12.
No se incorporan datos, algoritmos ni porcentajes de PRJ-15.
"""
from __future__ import annotations

from contenido import DIAGRAMAS, FECHA
from render import diagrama_mermaid_formas

TITULO = ("INFORME DE DIAGRAMAS DE BLOQUES DE LA METODOLOGÍA DE "
          "INTELIGENCIA ARTIFICIAL – PROYECTO PJ12")

# Formas: entrada/salida = paralelogramo, decisión = rombo, resto = rectángulo.
# Los códigos son únicos entre los siete diagramas ya verificados de PRJ-12.
FORMAS = {
    "A1": "entrada", "A2": "entrada", "A3": "decision", "A14": "decision",
    "A15": "decision", "A20": "entrada",
    "E1": "entrada", "E3": "decision", "E7": "decision", "E8": "entrada",
    "T1": "entrada", "T2": "decision", "T7": "decision", "T8": "entrada",
    "C1": "entrada", "C2": "decision", "C7": "decision", "C8": "entrada",
    "H1": "entrada", "H5": "decision", "H6": "decision", "H8": "entrada",
    "S1": "entrada", "S3": "decision", "S6": "decision", "S7": "decision",
    "S9": "entrada",
    "D1": "entrada", "D5": "decision", "D9": "decision",
}

NOMBRES = {
    1: "Diagrama general de la metodología",
    2: "Análisis exploratorio de datos (EDA)",
    3: "Preprocesamiento y entrenamiento del modelo",
    4: "Validación del modelo",
    5: "Optimización de hiperparámetros",
    6: "Evaluación y análisis estadístico",
    7: "Implementación y despliegue",
}

ARCHIVOS = {
    1: "pj12_diagrama1_general",
    2: "pj12_diagrama2_eda",
    3: "pj12_diagrama3_entrenamiento",
    4: "pj12_diagrama4_validacion",
    5: "pj12_diagrama5_hiperparametros",
    6: "pj12_diagrama6_estadistica",
    7: "pj12_diagrama7_despliegue",
}


def _fig(numero: int):
    return next(d for d in DIAGRAMAS if d["numero"] == f"Figura {numero}")


def portada() -> str:
    filas = [
        ("Título", TITULO),
        ("Proyecto", "PJ12 (denominación solicitada); PRJ-12 en el repositorio verificado"),
        ("Documento", "Diagramas de bloques de la metodología de inteligencia artificial"),
        ("Fecha", FECHA),
        ("Marco metodológico", "CRISP-DM con diseño experimental pareado y partición 70 % / 15 % / 15 %"),
        ("Estado de la evidencia", "Protocolo documentado; código parcialmente implementado; resultados finales PENDIENTE"),
        ("Fuente obligatoria", "docs/referencias/prj-12-extraido.txt, verificado contra Proyecto 12.docx"),
        ("Autoría", "Elaboración propia, sobre evidencia verificable del repositorio SYMOS"),
    ]
    return "\n".join([
        f"# {TITULO}", "",
        "| Campo | Contenido |", "|---|---|",
        *[f"| {a} | {b} |" for a, b in filas], "",
        "> **Regla de alcance.** Este informe describe exclusivamente PJ12/PRJ-12. "
        "El documento PRJ-15, cuando se ha usado como referencia, solo sirve de modelo de "
        "organización y nivel de detalle; no aporta algoritmos, porcentajes, métricas ni resultados.",
    ])


def introduccion() -> str:
    return "\n".join([
        "## 1. Introducción", "",
        "PJ12 plantea evaluar si la integración de registros de lotes, geolocalización y capas "
        "ambientales permite identificar inconsistencias de trazabilidad con mayor eficacia que "
        "un registro convencional aislado. El documento fuente advierte que la tecnología no "
        "garantiza la veracidad del dato de origen y exige auditoría y protección de información "
        "comercial. En consecuencia, la metodología no se limita a ajustar un clasificador: "
        " combina un componente tabular supervisado, un componente de detección de anomalías y "
        "un componente geoespacial de contexto, todos trazables al problema original.",
        "",
        "La técnica de inteligencia artificial seleccionada es, para la tarea principal, "
        "**clasificación binaria supervisada de inconsistencias de trazabilidad** a nivel de lote, "
        "complementada con **detección de anomalías no supervisada** y **contexto geoespacial**. "
        "Los candidatos documentados son Random Forest, XGBoost e Isolation Forest, dos híbridos "
        "(RF + Isolation Forest y XGBoost + geoespacial) y un baseline de registro aislado. "
        "El ranking vigente en `active_meta.json` es demostrativo: proviene de una etiqueta "
        "latente sintética (`LATENT_WEIGHTS`, σ = 1,05, umbral 0,5), no de revisión experta.",
        "",
        "El protocolo define una partición **70 % entrenamiento / 15 % validación / 15 % prueba** "
        "con semilla 42, agrupada por unidad productiva o lote y ordenada cronológicamente cuando "
        "la estructura lo permite. El 15 % de prueba permanece cerrado hasta la evaluación final. "
        "La validación cruzada, la búsqueda de hiperparámetros y cualquier decisión de "
        "preprocesamiento ocurren exclusivamente dentro del 70 % de entrenamiento.",
        "",
        "La auditoría distingue dos niveles que no deben confundirse: el **protocolo propone** "
        "Optuna TPE con poda, mientras que la **línea tabular ejecutada** emplea "
        "`RandomizedSearchCV` con `cv=3` y `StratifiedKFold(5)` (`backend/app/ml/train.py`). "
        "Optuna existe en la línea de experimentos de imágenes, no en el entrenamiento tabular. "
        "Ambos hechos se conservan en los diagramas y se declaran en la auditoría.",
        "",
        "Se examinaron los protocolos `docs/protocolo/01`–`09`, el documento PRJ extraído, el "
        "código en `backend/app/ml/`, los endpoints en `backend/app/api/ml.py` y los artefactos "
        "en `backend/ml_artifacts/`. Los siete diagramas siguientes distinguen explícitamente "
        "entre lo **implementado y verificado**, lo **planificado en protocolo** y lo "
        "**PENDIENTE de ejecución con etiquetas reales**. No se completan vacíos mediante "
        "suposiciones.",
        "",
        "**Convención gráfica.** Rectángulo = proceso; paralelogramo = entrada/salida; rombo = "
        "decisión; flecha continua = flujo; flecha discontinua = retroalimentación. La secuencia "
        "es de izquierda a derecha y la paleta es sobria y coherente entre figuras.",
    ])


def _listado_nodos(d, campo: str, numero: int) -> str:
    valores = [getattr(n, campo) for n in d["nodos"] if getattr(n, campo)]
    return "; ".join(valores[:numero]) if valores else "No declarado en el bloque"


def _bloques(d) -> str:
    return "; ".join(f"{n.codigo} {n.titulo}" for n in d["nodos"])


def seccion_diagrama(numero: int, objetivo: str, estado: str, descripcion: str,
                     justificacion: str, correspondencia: str) -> str:
    """Genera los apartados A–G exigidos para un diagrama."""
    d = _fig(numero)
    codigo = diagrama_mermaid_formas(d, FORMAS)
    nombre = NOMBRES[numero]
    imagen = ARCHIVOS[numero]
    entradas = _listado_nodos(d, "entrada", 3)
    salidas = _listado_nodos(d, "salida", 3)
    decisiones = _listado_nodos(d, "control", 4)
    return "\n".join([
        f"## 2.{numero} {nombre}",
        "",
        f"**A. Nombre del diagrama.** {d['numero']}. {d['titulo']}",
        "",
        f"**B. Objetivo.** {objetivo}",
        "",
        f"**Estado.** {estado}",
        "",
        "**C. Diagrama gráfico.**",
        "",
        f"![{d['numero']}. {nombre}]({imagen}.png)",
        "",
        f"Bloques representados: {_bloques(d)}.",
        "",
        "**D. Código Mermaid editable.**",
        "",
        "```mermaid",
        codigo.rstrip(),
        "```",
        "",
        "**E. Descripción técnica.**",
        "",
        descripcion,
        "",
        f"- **Entradas:** {entradas}.",
        f"- **Procesos y algoritmos:** {d['tecnica']}.",
        f"- **Decisiones y condiciones:** {decisiones}.",
        f"- **Salidas:** {salidas}.",
        f"- **Retroalimentación:** {d['nota']}",
        "",
        "**F. Justificación metodológica.**",
        "",
        justificacion,
        "",
        "**G. Correspondencia con la implementación.**",
        "",
        correspondencia,
        "",
    ])


def diagrama_1() -> str:
    return seccion_diagrama(
        1,
        ("Representar el ciclo completo de PJ12, desde la comprensión del problema y la "
         "adquisición de datos hasta la generación de resultados, incluyendo partición, "
         "entrenamiento, validación, optimización, selección, explicabilidad, despliegue, "
         "auditoría y retroalimentación."),
        ("Flujo general **diseñado y documentado**; componentes reales verificados en "
         "`labels.py`, `split.py`, `train.py` y `/api/ml/eda`. Existe ejecución demostrativa con "
         "etiqueta sintética; la validación, optimización y métricas científicas definitivas "
         "siguen **PENDIENTE** con etiquetas expertas."),
        ("El flujo comienza con el documento PRJ-12 y las fuentes SYMOS/GeoBosques/Sentinel/"
         "MIDAGRI (A1–A2). La calidad preliminar (A3) decide si el dataset es aceptable antes de "
         "crear la partición 70/15/15 (A4). El EDA (A5) alimenta la preparación (A6) y la "
         "selección de algoritmos (A7); la configuración inicial (A8) no se presenta como óptima. "
         "El entrenamiento (A9), la validación cruzada (A10) y la optimización (A11) forman un "
         "bucle iterativo dentro del 70 % de entrenamiento. Después de la evaluación y la "
         "estadística (A12–A13), se congela el modelo (A14) y solo entonces se abre el 15 % de "
         "prueba (A15). La explicabilidad (A16), el despliegue (A17), la monitorización (A18), "
         "la auditoría (A19) y la retroalimentación (A20) cierran el ciclo."),
        ("CRISP-DM permite mantener la trazabilidad entre el problema regulatorio, los datos "
         "operativos y el artículo científico. El diseño pareado y el aislamiento de la prueba "
         "evitan que la búsqueda de un modelo aparentemente mejor contamine la estimación final. "
         "Las rutas de retroalimentación son necesarias porque la optimización y el "
         "reentrenamiento son procesos iterativos, no etapas lineales."),
        ("`docs/protocolo/01`–`09` respaldan A1–A20. El código verificado cubre A3–A4 "
         "(`backend/app/ml/labels.py`, `backend/app/ml/split.py`), A9 (`backend/app/ml/train.py`), "
         "A5 (`backend/app/api/ml.py`, endpoint EDA), A10–A13 (CV y estadística en `train.py` y "
         "`eval_stats.py`) y parte de A17–A19 (FastAPI, Streamlit y auditoría). La CV agrupada, "
         "la poda TPE y A15/A20 requieren ejecución con etiquetas reales."),
    )


def diagrama_2() -> str:
    return seccion_diagrama(
        2,
        ("Explorar la estructura, la calidad y las relaciones de los datos específicos de PJ12 "
         "antes del modelado, documentando hallazgos que condicionen la preparación sin usar "
         "el conjunto de prueba."),
        ("Estructura y endpoint **verificados**; figuras y dictamen con etiquetas expertas "
         "**PENDIENTE**; no se regeneraron artefactos sin autorización."),
        ("El bloque E1 recibe registros persistidos de SYMOS, fuentes oficiales y, cuando "
         "existan, etiquetas de revisión experta. E2 construye el frame con las 27 variables "
         "canónicas de `app/ml/features.py`, unidas por lote y en orden fijo. E3 verifica "
         "faltantes, duplicados, dominio y rangos (IQR); decide la aceptación del dataset. "
         "E4 calcula descriptivos por tipo de variable. E5 estudia correlaciones de Spearman y "
         "multicolinealidad solo con entrenamiento. E6 produce visualizaciones con título, "
         "unidades e interpretación, incluido el mapa geoespacial cuando hay capa válida. E7 "
         "convierte los hallazgos en imputación, escalado, codificación y tratamiento de "
         "atípidos ajustados únicamente en train/fold. E8 entrega el EDA documentado mediante "
         "`GET /api/ml/eda` y artefactos auditables."),
        ("El EDA preliminar evita modelar datos inaceptables; el EDA detallado justifica cada "
         "transformación. La restricción de ajuste dentro de entrenamiento o fold es la defensa "
         "contra fuga de información. Las visualizaciones con unidades e interpretación hacen "
         "que los hallazgos sean comunicables al equipo experto y al artículo."),
        ("`docs/protocolo/01` §1.5 y `docs/protocolo/03` §3.2 definen fuentes, variables y "
         "calidad. `backend/app/ml/features.py` contiene las 27 variables. "
         "`backend/app/api/ml.py` expone el endpoint de EDA. "
         "`backend/ml_artifacts/active_meta.json` y `LATENT_WEIGHTS` solo sustentan el modo "
         "demostrativo; `backend/ml_artifacts/real_labels.csv` no existe autorizado."),
    )


def diagrama_3() -> str:
    return seccion_diagrama(
        3,
        ("Detallar la carga, limpieza, transformación, codificación, construcción de particiones "
         "y entrenamiento de los modelos candidatos de PJ12, indicando los porcentajes reales "
         "del protocolo."),
        ("Partición y validación de etiquetas **implementadas**; `train.py` ejecuta un ciclo "
         "demostrativo con `RandomizedSearchCV`; entrenamiento con etiquetas expertas "
         "**PENDIENTE**."),
        ("T1 recibe el 70 % de entrenamiento, el 15 % de validación y etiquetas expertas; la "
         "prueba del 15 % queda cerrada. T2 fija semilla 42 e hiperparámetros iniciales, "
         "declarando que no son óptimos. T3 ajusta imputación, escalado y codificación solo con "
         "entrenamiento. T4 entrena RF, XGBoost, Isolation Forest, los híbridos y el baseline. "
         "T5 realiza CV interna con `StratifiedKFold(5)` por filas; T6 describe el early "
         "stopping previsto en el protocolo, que aún no está implementado en `train.py`; T7 "
         "aplica condiciones de parada por iteraciones, tolerancia y tiempo; T8 persiste modelo, "
         "pipeline, métricas, hash y bitácora. Existe una ejecución demostrativa con etiqueta "
         "sintética, pero no se registra ninguna métrica científica definitiva porque no se ha "
         "entrenado con etiquetas reales."),
        ("La partición 70/15/15 es la definida en el protocolo y se implementa con semilla 42 "
         "en `split.py`; no se sustituye por otro reparto. El preprocesamiento ajustado dentro "
         "de train/fold y la exclusión de la prueba garantizan ausencia de fuga. Separar "
         "configuración inicial de configuración óptima evita presentar valores propuestos como "
         "resultados experimentales."),
        ("`backend/app/ml/split.py` implementa `split_70_15_15` con estrategias temporal, "
         "agrupada y estratificada. `backend/app/ml/labels.py` valida cobertura, dominio 0/1 y "
         "unicidad de `plot_id`, y falla si el archivo es inválido: nunca cae a `LATENT_WEIGHTS`. "
         "`backend/app/ml/train.py` integra ambos módulos: ya invoca `partition_70_15_15`, "
         "utiliza `StratifiedKFold(5)` y ejecuta `RandomizedSearchCV(cv=3)` con etiqueta demo. "
         "`POST /api/ml/train` no fuerza `--require-real-labels`. "
         "`06_Configuraciones/03_entrenamiento.yaml` declara los valores iniciales."),
    )


def diagrama_4() -> str:
    return seccion_diagrama(
        4,
        ("Obtener estimaciones estables de generalización dentro del 70 % de entrenamiento, "
         "evitando fuga mediante preprocesamiento y selección internos a cada fold."),
        ("CV real ejecutada con `StratifiedKFold(5)` y `cv=3` en la búsqueda sobre etiqueta "
         "demo; CV agrupada **propuesta**; métricas científicas **PENDIENTE**."),
        ("C1 define el pool de validación cruzada a partir del 70 % de entrenamiento, con el 15 % "
         "de validación apartado y la prueba excluida. C2 elige entre Stratified K-Fold, "
         "Stratified Group K-Fold o Time Series Split según la dependencia del lote, grupo o "
         "tiempo; K se justifica por tamaño del piloto. En la línea tabular ejecutada, sin "
         "embargo, `train.py:571` usa `StratifiedKFold(5)` por filas y la búsqueda `cv=3`; la "
         "variante agrupada continúa propuesta. C3 ajusta el preproceso en el train de "
         "cada fold y lo transforma en la validación del fold. C4 entrena un modelo por fold con "
         "la misma configuración y semilla declarada. C5 calcula F1, ROC-AUC y PR-AUC por fold "
         "con una métrica principal fija. C6 agrega media, mediana, desviación estándar e "
         "intervalos bootstrap, reconociendo que los folds no son independientes. C7 evalúa "
         "varianza y sensibilidad sin usar semillas como réplicas. C8 entrega la configuración "
         "elegida para la validación 15 %."),
        ("La estrategia se elige por la estructura de datos: agrupación por unidad productiva "
         "o lote y orden cronológico cuando existe. Esto evita que observaciones relacionadas "
         "aparezcan en train y validación simultáneamente. La agregación respeta la dependencia "
         "de los folds, de modo que la estabilidad no se sobreestime."),
        ("`docs/protocolo/04` describe la estrategia; `06_Configuraciones/04_validacion_cruzada.yaml` "
         "declara K y las variantes. `backend/app/ml/split.py` aporta la partición base. "
         "`backend/app/ml/train.py:571,590-599` ejecuta `StratifiedKFold(5)` y "
         "`RandomizedSearchCV(cv=3)` con etiqueta demo; no hay CV agrupada ejecutada ni métricas "
         "agregadas científicas. `docs/protocolo/04` reconoce explícitamente esta diferencia."),
    )


def diagrama_5() -> str:
    return seccion_diagrama(
        5,
        ("Representar la búsqueda y optimización de hiperparámetros de PJ12, desde la definición del "
         "espacio hasta la selección de la mejor configuración experimental."),
        ("Método real ejecutado en la línea tabular: `RandomizedSearchCV(cv=3)`. Optuna TPE es "
         "**propuesto** en el protocolo y existe en la línea de imágenes; no se presenta ningún "
         "hiperparámetro como óptimo científico."),
        ("H1 declara distribuciones, escalas, restricciones y presupuesto por modelo. H2 genera "
         "ensayos: el gráfico muestra el TPE previsto, pero la ejecución tabular real usó "
         "`RandomizedSearchCV`. H3 evalúa cada ensayo mediante CV dentro del 70 %, sin tocar la "
         "prueba. H4 define una función objetivo única basada en F1 o PR-AUC promedio. H5 aplica "
         "poda por mediana en el protocolo; en la ejecución real rigió el número de iteraciones "
         "de la búsqueda. H6 congela la mejor configuración obtenida con etiqueta demo. H7 "
         "registra ensayos y razones de descarte. H8 separa valores iniciales de valores obtenidos."),
        ("El protocolo de PJ12 propone explícitamente Optuna TPE con `MedianPruner`; se conserva "
         "en el gráfico como diseño y se distingue de la ejecución real, que usó "
         "`RandomizedSearchCV` con `cv=3`. No se incorporan Grid Search ni Bayesian "
         "Optimization como métodos adicionales. El presupuesto comparable entre modelos evita "
         "ventajas artificiales. Tanto el bucle propuesto como el ejecutado quedan dentro del "
         "70 % de entrenamiento para preservar la validez de la evaluación final."),
        ("`docs/protocolo/05` y `06_Configuraciones/05_optimizacion.yaml` definen el espacio, "
         "TPE, poda y presupuesto. La ejecución tabular real está en "
         "`backend/app/ml/train.py:590-599` (`RandomizedSearchCV`); Optuna se encuentra en "
         "`backend/training/optuna_optimizer.py`, correspondiente a la línea de imágenes. "
         "Los óptimos científicos figuran como PENDIENTE. "
         "`06_Configuraciones/08_registro_experimentos.json` es la bitácora prevista."),
    )


def diagrama_6() -> str:
    return seccion_diagrama(
        6,
        ("Evaluar y comparar los modelos de PJ12 con métricas apropiadas a clasificación binaria "
         "desbalanceada y analizar la significancia de las diferencias."),
        ("Métricas y pruebas **definidas en protocolo**; ranking actual **demostrativo**; "
         "conclusión estadística definitiva **PENDIENTE**."),
        ("S1 reúne las métricas por modelo y las diferencias pareadas. S2 fija la unidad "
         "experimental en el lote o grupo, no en los folds, para evitar pseudorreplicación. S3 "
         "formula H0/H1 con α = 0,05. S4 identifica dependencias por grupo, tiempo, espacio y "
         "folds correlacionados. S5 evalúa supuestos de normalidad, varianza e independencia. "
         "S6 selecciona Friedman o equivalente para comparación global, Wilcoxon o McNemar para "
         "pareadas, y bootstrap para intervalos. S7 calcula estadístico, valor p y regla de "
         "decisión. S8 aplica Nemenyi, Holm o Bonferroni según corresponda. S9 informa tamaño "
         "del efecto e IC 95 % antes de concluir."),
        ("La etiqueta objetivo es binaria y el conteo de inconsistencias puede ser desbalanceado; "
         "por ello se seleccionan accuracy, precision, recall, F1, ROC-AUC y PR-AUC, con "
         "matriz de confusión e intervalos bootstrap. No se incluyen MAE, MSE, RMSE ni R² porque "
         "la tarea no es regresión. La prueba se elige por diseño, no por el valor p obtenido; "
         "la significancia no implica relevancia práctica y la ausencia de significancia no "
         "demuestra equivalencia."),
        ("`docs/protocolo/07` y `06_Configuraciones/06_pruebas_estadisticas.yaml` contienen el "
         "protocolo. `backend/ml_artifacts/active_meta.json` conserva un ranking demostrativo "
         "(`hybrid_xgb_geo` > `xgb` > `rf` > `hybrid_rf_iforest` > `iforest`) con Friedman "
         "p = 0,00589 y McNemar b=1, c=1, p=1,0, calculados sobre etiqueta latente sintética. "
         "`docs/protocolo/07` todavía registra p = 0,0051 y Wilcoxon 0,25: esa cifra está "
         "desactualizada frente al artefacto. El ranking no es evidencia científica y debe "
         "repetirse con `real_labels.csv`."),
    )


def diagrama_7() -> str:
    return seccion_diagrama(
        7,
        ("Integrar el modelo congelado en la arquitectura real de PJ12, con inferencia "
         "explicable, auditoría, reportes, monitoreo y criterios de reentrenamiento."),
        ("Arquitectura de servicio **verificada**; serialización del modelo definitivo e "
         "inferencia con etiquetas reales **PENDIENTE**."),
        ("D1 verifica la evaluación final del 15 % con criterios predefinidos, sin reajustar con "
         "prueba. D2 serializa modelo y pipeline con versión y hash. D3 documenta uso previsto, "
         "métricas y límites en la Model Card. D4 carga el artefacto en FastAPI y Streamlit con "
         "validación de esquema y el mismo preproceso de entrenamiento. D5 decide si la "
         "solicitud es válida según dominio y rangos, rechazando entradas inválidas. D6 aplica el "
         "pipeline persistido para construir el vector de features. D7 produce predicción, "
         "probabilidad e importancia local por permutación —SHAP exacto del ensamble no está "
         "verificado—, aclarando que es asociación predictiva, no causalidad. D8 registra log, "
         "reporte, QR y procedencia protegiendo información "
         "comercial. D9 monitoriza latencia, errores, drift y degradación; decide rollback o "
         "nuevo ciclo con evaluación independiente."),
        ("La separación entre FastAPI y Streamlit preserva la interfaz de usuario de la lógica "
         "científica. Reutilizar el pipeline persistido evita la divergencia train/serving, "
         "principal fuente de fallos silenciosos en producción. La auditoría es una exigencia "
         "explícita del PRJ porque la tecnología no garantiza la veracidad del dato de origen. "
         "El reentrenamiento no supone etiquetas inmediatas: puede activarse por drift y "
         "esperar etiquetas tardías."),
        ("El stack verificado incluye FastAPI en `backend/app/api/`, cliente Streamlit en "
         "`.pylibs`, frontend React, PostgreSQL y auditoría. PostGIS es detectado por "
         "`core/db.py`, pero `services/geo.py` calcula distancias con Haversine y "
         "`geometry_wkt` se guarda como texto: no está instrumentado en el modelo tabular. "
         "`backend/app/ml/service.py` implementa carga perezosa e importancia por permutación "
         "con fallback; `active_meta.json:577` contradice el rótulo de SHAP exacto. La página "
         "Streamlit específica del protocolo no existe. Las capas Sentinel reales requieren "
         "credenciales y se marcan PENDIENTE."),
    )


DIAGRAMAS_PJ12 = [diagrama_1, diagrama_2, diagrama_3, diagrama_4,
                  diagrama_5, diagrama_6, diagrama_7]


def secuencia_fase_por_fase() -> str:
    general = _fig(1)
    filas = []
    for n in general["nodos"]:
        filas.append("| " + " | ".join([
            n.codigo, n.titulo.replace("|", "/"),
            n.entrada.replace("|", "/"), n.cuerpo.replace("\n", " ").replace("|", "/"),
            n.salida.replace("|", "/"), (n.control or "—").replace("|", "/"),
        ]) + " |")
    return "\n".join([
        "## 2. Modelo de secuencia metodológica fase por fase", "",
        "La secuencia se deriva de los bloques A1–A20 del Diagrama 1 y constituye el modelo "
        "ordenado de ejecución. Cada fase transforma una entrada verificable en una salida "
        "registrada y está sujeta a un control. El orden no es estrictamente lineal: la "
        "validación cruzada y la optimización iteran, y la monitorización puede reiniciar un "
        "ciclo con una prueba independiente.", "",
        "| Orden | Fase | Entrada | Proceso | Salida | Control o condición |",
        "|---|---|---|---|---|---|", *filas, "",
        "**Lectura.** La partición 70/15/15 se crea en A4 y el 15 % de prueba permanece aislado "
        "hasta A15; entrenamiento, CV y optimización operan solo dentro del 70 %; la selección "
        "estadística antecede a la congelación del modelo.", "",
    ])


def matriz_correspondencia() -> str:
    filas = [
        ("1. General", "01–09", "labels.py · split.py · train.py · api/ml.py", "PRJ-12 extraído",
         "Diseñado; ejecución final PENDIENTE"),
        ("2. EDA", "01 §1.5 · 03 §3.2", "features.py · api/ml.py", "Figuras EDA vigentes (demo)",
         "Endpoint verificado; figuras reales PENDIENTE"),
        ("3. Preproc./entren.", "03 · 04 · 06", "labels.py · split.py · train.py",
         "03_entrenamiento.yaml; split_indices.json aún no existe", "Código verificado; demo ejecutada; real PENDIENTE"),
        ("4. Validación", "04", "train.py:571 StratifiedKFold(5)", "04_validacion_cruzada.yaml",
         "CV ejecutada por filas; agrupada propuesta"),
        ("5. Hiperparámetros", "05 · 06", "train.py:590 RandomizedSearchCV; Optuna en línea de imágenes",
         "05_optimizacion.yaml · 08_registro_experimentos.json", "Real: RandomizedSearchCV; TPE propuesto; óptimos científicos PENDIENTE"),
        ("6. Estadística", "07", "eval_stats.py: Holm/BH, Friedman, Wilcoxon, McNemar, bootstrap",
         "active_meta.json (p=0,00589; demostrativo)", "Protocolo definido; cifras antiguas desactualizadas; repetir con etiquetas reales"),
        ("7. Despliegue", "06 §6.4–6.7 · 08", "FastAPI · ml/service.py · auditoría SYMOS",
         "Model Card (pendiente); SHAP exacto no verificado", "Arquitectura verificada; artefacto final PENDIENTE"),
    ]
    return "\n".join([
        "## 4. Matriz de correspondencia entre diagramas, protocolo y sistema", "",
        "| Diagrama | Protocolo | Componente de código / arquitectura | Artefacto | Estado |",
        "|---|---|---|---|---|",
        *[ "| " + " | ".join(f) + " |" for f in filas ], "",
    ])


def auditoria() -> str:
    items = [
        "Los siete diagramas describen PJ12/PRJ-12. La búsqueda en texto plano del repositorio "
        "solo encuentra «PRJ-15» en las declaraciones de exclusión de este informe; no se tomaron "
        "algoritmos, porcentajes ni métricas de ese proyecto. La inspección de archivos binarios "
        "del ZIP queda PENDIENTE.",
        "La partición es 70 % / 15 % / 15 % con semilla 42 en todos los diagramas; no se inventó "
        "otro reparto. Está implementada en `split.py` y ya invocada en `train.py:560`.",
        "Los algoritmos representados (RF, XGBoost, Isolation Forest, híbridos y baseline) están "
        "documentados en el PRJ y en `docs/protocolo/02`; no se agregaron modelos ajenos.",
        "La optimización real de la línea tabular es `RandomizedSearchCV(cv=3)`; el protocolo "
        "propone Optuna TPE, que existe en la línea de imágenes. Se declaran ambas situaciones y "
        "no se presentan óptimos científicos inventados.",
        "La CV ejecutada es `StratifiedKFold(5)` por filas; `StratifiedGroupKFold` y el early "
        "stopping con paciencia son propuestos, no implementados en `train.py`.",
        "Las métricas son de clasificación binaria (matriz de confusión, accuracy, precision, "
        "recall, F1, ROC-AUC, PR-AUC e intervalos); se excluyeron métricas de regresión.",
        "No hay fuga de información en el diseño: preproceso y selección se ajustan dentro de "
        "entrenamiento o fold; la prueba se abre una sola vez en A15/D1.",
        "Las entradas y salidas son coherentes entre etapas: la salida de A4 alimenta A5–A15; "
        "la de A15 alimenta A17; la de D9 retroalimenta A9 con nueva prueba independiente.",
        "Se distingue metodología planificada de implementación real: etiquetas, partición, "
        "EDA, CV estratificada y búsqueda aleatoria están verificados con etiqueta demo; las "
        "métricas científicas siguen PENDIENTE.",
        "No existe `backend/ml_artifacts/real_labels.csv` autorizado; `LATENT_WEIGHTS` solo "
        "sustenta el modo demostrativo y `POST /api/ml/train` no fuerza `--require-real-labels`.",
        "Se detectó deriva interna de cifras: README, `DOCUMENTACION_TECNICA.md` y protocolos "
        "02/07 registran valores antiguos (XGBoost 0,8727; p=0,00541/0,0051; Wilcoxon 0,25), "
        "mientras `active_meta.json` registra `hybrid_xgb_geo`, p=0,00589 y Wilcoxon 0,5. "
        "Estas últimas cifras son demostrativas y requieren sincronización documental.",
        "`active_meta.json` fue generado por una versión anterior del código: `train.py` ya "
        "escribe `validation_rows`, campo ausente en el artefacto. Además, el rótulo de SHAP "
        "exacto contradice la nota de limitaciones, que declara importancia por permutación.",
        "Falta información crítica: manifiesto del dataset tabular con SHA-256, licencia y fecha; "
        "claves `farm_unit_id`/`producer_id` en `build_feature_frame`; credenciales Sentinel Hub; "
        "instrumentación real de PostGIS y la página Streamlit específica del protocolo.",
    ]
    return "\n".join([
        "## 5. Auditoría técnica y control de calidad", "",
        "Se realizó la auditoría solicitada sobre documentación, código y artefactos:", "",
        *[f"- {x}" for x in items], "",
        "**Conclusión de la auditoría.** El informe es metodológicamente coherente con PJ12 y no "
        "presenta contaminación por PRJ-15 en texto plano. Sí documenta la deriva interna de "
        "cifras y la diferencia entre diseño e implementación. Los vacíos se declaran como "
        "PENDIENTE y no se cubren con suposiciones.", "",
    ])


def conclusiones() -> str:
    return "\n".join([
        "## 6. Conclusiones", "",
        "La metodología de IA de PJ12 queda representada por siete diagramas enlazados: el "
        "general y los seis específicos solicitados. Todos comparten la misma partición, la misma "
        "unidad de análisis y la misma regla de aislamiento de la prueba. La secuencia fase por "
        "fase hace explícito que entrenamiento, validación cruzada y optimización son iterativos "
        "y que la evaluación estadística precede a la selección definitiva.",
        "",
        "La implementación real cubre la validación de etiquetas, la partición 70/15/15, el "
        "endpoint de EDA, la CV estratificada, la búsqueda `RandomizedSearchCV`, la inferencia y "
        "la auditoría, todo con etiqueta sintética. El resto del ciclo —CV agrupada, early "
        "stopping, Optuna TPE, manifiestos y métricas científicas— está diseñado pero requiere un "
        "piloto autorizado. Hasta entonces, cualquier ranking o valor p existente es "
        "demostrativo y no debe incorporarse como resultado científico.",
        "",
        "El siguiente paso verificable es obtener `real_labels.csv`, completar el manifiesto y "
        "las claves de agrupación, sincronizar las cifras de `active_meta.json` con README, "
        "documentación técnica, protocolos y entregables, y ejecutar "
        "`python -m app.ml.train --require-real-labels`. Solo con esa evidencia se podrán "
        "generar las figuras EDA definitivas, repetir las pruebas estadísticas y congelar el "
        "modelo para despliegue.", "",
    ])


def generar_markdown() -> str:
    partes = [portada(),
              "> " + "Este informe no ejecuta entrenamientos y no inventa resultados. "
              "Los estados PENDIENTE son parte del contenido verificable.",
              introduccion(),
              secuencia_fase_por_fase(),
              "## 3. Diagramas de bloques",
              ""]
    for funcion in DIAGRAMAS_PJ12:
        partes.append(funcion())
    partes.extend([matriz_correspondencia(), auditoria(), conclusiones()])
    return "\n".join(partes) + "\n"
