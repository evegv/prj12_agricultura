# -*- coding: utf-8 -*-
"""Contenido central de los entregables PRJ-12.

Toda afirmación de estado se apoya en un archivo verificable del repositorio.
Los resultados experimentales sin etiquetas expertas se marcan como PENDIENTE.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTO = ROOT / "docs" / "protocolo"
OUT = ROOT / "entregables" / "PRJ-12"
FECHA = "29 de noviembre de 2026"

PRJ_TITULO = "PRJ-12. Trazabilidad digital y evaluación de riesgos ambientales en cadenas agroproductivas"
PRJ_AREA = "Producción responsable · trazabilidad digital"
PRJ_FUENTE = "docs/referencias/prj-12-extraido.txt (verificado contra el .docx adjunto el 28/11/2026)"


def md(nombre: str) -> str:
    return (PROTO / nombre).read_text(encoding="utf-8")


def seccion(nombre: str, titulo: str) -> str:
    """Devuelve el contenido de un apartado markdown entre su encabezado y el siguiente equivalente."""
    lineas = md(nombre).splitlines()
    inicio = None
    nivel = 0
    for i, linea in enumerate(lineas):
        m = re.match(r"^(#{1,6})\s+(.*)$", linea)
        if m and titulo.lower() in m.group(2).lower():
            inicio, nivel = i + 1, len(m.group(1))
            break
    if inicio is None:
        raise ValueError(f"No se encontró el apartado {titulo!r} en {nombre}")
    fin = len(lineas)
    for j in range(inicio, len(lineas)):
        m = re.match(r"^(#{1,6})\s+", lineas[j])
        if m and len(m.group(1)) <= nivel:
            fin = j
            break
    return "\n".join(lineas[inicio:fin]).strip()


def advertencia() -> str:
    return (
        "> **Regla de evidencia.** Este informe distingue tres niveles: (a) procedimientos "
        "**documentados y verificables** en el repositorio; (b) código **implementado y "
        "comprobado** con pruebas ligeras; y (c) resultados **pendientes**, porque no existe "
        "piloto autorizado con etiquetas expertas. Las cifras de `active_meta.json` proceden "
        "de etiquetas sintéticas declaradas y se citan solo como referencia **demostrativa**."
    )


# ---------------------------------------------------------------------------
# Diagramas de bloques (7 obligatorios)
# ---------------------------------------------------------------------------

class N:
    def __init__(self, codigo, titulo, cuerpo, entrada, salida, control=None):
        self.codigo, self.titulo, self.cuerpo = codigo, titulo, cuerpo
        self.entrada, self.salida, self.control = entrada, salida, control


class E:
    def __init__(self, origen, destino, etiqueta="", retro=False):
        self.origen, self.destino = origen, destino
        self.etiqueta, self.retro = etiqueta, retro


def _diagrama(clave, numero, titulo, objetivo, filas, nodos, aristas, tecnica, nota, cols=None):
    return {
        "clave": clave, "numero": numero, "titulo": titulo, "objetivo": objetivo,
        "filas": filas, "nodos": nodos, "aristas": aristas,
        "tecnica": tecnica, "nota": nota, "cols": cols or max(len(f) for f in filas),
    }


DIAGRAMAS = [
    _diagrama(
        "figura1_arquitectura_metodologica", "Figura 1",
        "Arquitectura metodológica general del proyecto PRJ-12",
        "Integrar comprensión del problema, datos, partición 70/15/15, modelamiento, validación, "
        "selección, explicabilidad, despliegue, auditoría y retroalimentación en un solo flujo "
        "trazable, con el conjunto de prueba aislado hasta la evaluación final.",
        [
            ["A1", "A2", "A3", "A4", "A5"],
            ["A6", "A7", "A8", "A9", "A10"],
            ["A11", "A12", "A13", "A14", "A15"],
            ["A16", "A17", "A18", "A19", "A20"],
        ],
        [
            N("A1", "1. Comprensión", "Problema · pregunta\nHipótesis · criterios", "Documento PRJ-12", "Ficha de caracterización", "Sin sustituir el objetivo original"),
            N("A2", "2. Adquisición", "BD SYMOS · fuentes oficiales\nPiloto autorizado", "Fuentes identificadas", "Datasets manifestados", "SHA-256 y licencia registrados"),
            N("A3", "3. Calidad preliminar", "Estructura · faltantes\nDuplicados · dominio", "Datasets cargados", "Informe de calidad", "Aceptación antes de modelar"),
            N("A4", "4. Partición 70/15/15", "Entrenamiento · validación\nPrueba aislada", "Frame depurado", "split_indices.json", "Semilla 42; sin fuga"),
            N("A5", "5. EDA detallado", "Descriptiva · correlación\nGeoespacial", "Datos de entrenamiento", "Figuras y hallazgos", "Transformaciones solo en train"),
            N("A6", "6. Preparación", "Imputación · escalado\nCodificación · features", "EDA detallado", "Pipeline ajustado", "Ajuste dentro de cada fold"),
            N("A7", "7. Selección de algoritmos", "3 individuales · 2 híbridos\nBaseline documentado", "Naturaleza del problema", "Zoológico de modelos", "Justificación científica documentada"),
            N("A8", "8. Hiperparámetros iniciales", "Valores iniciales\nEspacios de búsqueda", "Modelos candidatos", "Configuración inicial", "No presentar como óptimos"),
            N("A9", "9. Entrenamiento", "Ajuste · CV interna\nEarly stopping", "Configuración inicial", "Modelos ajustados", "Condiciones de parada"),
            N("A10", "10. Validación cruzada", "Stratified / Group / TimeSeries\nMétricas por fold", "Modelos ajustados", "Métricas agregadas", "Mismas particiones"),
            N("A11", "11. Optimización", "Optuna TPE · poda\nFunción objetivo", "Métricas de CV", "Mejor configuración", "Solo dentro del 70 %"),
            N("A12", "12. Evaluación y comparación", "Métricas primarias\nMatrices de confusión", "Configuración seleccionada", "Tabla comparativa", "Prueba aún cerrada"),
            N("A13", "13. Validación estadística", "Hipótesis · supuestos\nPruebas pareadas", "Métricas comparables", "p · efecto · IC", "α = 0,05; corrección múltiple"),
            N("A14", "14. Selección del modelo", "Criterios previamente pesados\nAnálisis de sensibilidad", "Evidencia estadística", "Modelo candidato congelado", "Preferir modelo simple si hay empate"),
            N("A15", "15. Ajuste final y prueba", "Reentrenamiento train+val\nEvaluación 15 %", "Modelo congelado", "Métricas finales", "Criterios definidos antes de abrir"),
            N("A16", "16. XAI", "Importancia · SHAP alternativo\nPDP / contrafactuales", "Modelo final", "Explicaciones", "Asociación ≠ causalidad"),
            N("A17", "17. Despliegue", "FastAPI · Streamlit\nModel Card", "Modelo validado", "Servicio de inferencia", "Consistencia train/serving"),
            N("A18", "18. Monitorización", "Latencia · drift\nErrores · degradación", "Inferencias en producción", "Alertas de operación", "Etiquetas tardías consideradas"),
            N("A19", "19. Auditoría", "Bitácora · hash · semillas\nVersiones · tiempos", "Todos los bloques", "Evidencia reproducible", "Sin resultados inventados"),
            N("A20", "20. Retroalimentación", "Reentrenamiento controlado\nNuevo ciclo", "Señales de monitorización", "Nuevo ciclo de mejora", "Nueva prueba independiente"),
        ],
        [
            E("A1", "A2"), E("A2", "A3"), E("A3", "A4"), E("A4", "A5"),
            E("A5", "A6"), E("A6", "A7"), E("A7", "A8"), E("A8", "A9"), E("A9", "A10"),
            E("A10", "A11"), E("A11", "A12"), E("A12", "A13"), E("A13", "A14"), E("A14", "A15"),
            E("A15", "A16"), E("A16", "A17"), E("A17", "A18"), E("A18", "A19"), E("A19", "A20"),
            E("A20", "A9", "reentrenamiento", True), E("A10", "A11", "iteración", True),
        ],
        "CRISP-DM · scikit-learn · XGBoost · Optuna · FastAPI · Streamlit",
        "El 15 % de prueba permanece aislado desde la partición hasta la evaluación final; el entrenamiento, "
        "la validación cruzada y la optimización son procesos iterativos, no etapas aisladas.",
    ),
    _diagrama(
        "figura2_protocolo_eda", "Figura 2",
        "Protocolo de análisis exploratorio y preparación de datos",
        "Verificar estructura, calidad y procedencia de los datos antes del modelamiento y documentar "
        "las decisiones de preparación sin contaminar la partición de prueba.",
        [["E1", "E2", "E3", "E4"], ["E5", "E6", "E7", "E8"]],
        [
            N("E1", "1. Entradas", "BD SYMOS persistida\nFuentes oficiales\nEtiqueta experta", "Registros y capas de referencia", "Datasets cargados", "Sin piloto: modo demostrativo"),
            N("E2", "2. Frame de variables", "27 variables FEATURES\nUnión por lote", "Datasets cargados", "Frame analítico", "Orden canónico de features"),
            N("E3", "3. Calidad", "Faltantes · IQR\nDominio · duplicados", "Frame analítico", "Informe de calidad", "Criterios de aceptación"),
            N("E4", "4. Descriptiva", "Media · mediana · DE\nMínimo · máximo", "Variables numéricas", "Tabla descriptiva", "Estadísticos por tipo"),
            N("E5", "5. Bivariado", "Spearman · correlación\nMulticolinealidad", "Tabla descriptiva", "Matriz de correlación", "Solo datos de entrenamiento"),
            N("E6", "6. Visualizaciones", "Balance · cajas\nMapa geoespacial", "Informe de calidad", "Figuras PNG/SVG/PDF", "Título, unidades e interpretación"),
            N("E7", "7. Preparación", "Imputación · escalado\nCodificación · outliers", "Hallazgos del EDA", "Pipeline de features", "Ajustado solo en train/fold"),
            N("E8", "8. Salidas", "GET /api/ml/eda\nArtefactos y dictamen", "Pipeline y figuras", "EDA documentado", "Aceptación o retroalimentación"),
        ],
        [E("E1", "E2"), E("E2", "E3"), E("E3", "E4"), E("E4", "E5"),
         E("E5", "E6"), E("E6", "E7"), E("E7", "E8"), E("E3", "E6", "calidad → figuras", True)],
        "pandas · NumPy · SciPy · Matplotlib · GeoPandas (cuando exista capa válida)",
        "El EDA preliminar verifica estructura; el EDA detallado toma decisiones de modelamiento. "
        "Toda transformación aprendida se ajusta exclusivamente con entrenamiento.",
    ),
    _diagrama(
        "figura3_protocolo_entrenamiento", "Figura 3",
        "Protocolo de entrenamiento de los modelos de inteligencia artificial",
        "Definir la inicialización, el ajuste, el control de calidad, las condiciones de parada y la persistencia de cada modelo "
        "de forma reproducible y sin fuga de información.",
        [["T1", "T2", "T3", "T4"], ["T5", "T6", "T7", "T8"]],
        [
            N("T1", "1. Entradas", "70 % train + 15 % val\nEtiquetas expertas", "Partición manifestada", "Datos de ajuste", "Prueba 15 % cerrada"),
            N("T2", "2. Configuración", "Semilla 42\nHiperparámetros iniciales", "Configuración propuesta", "Experimento declarado", "Valores iniciales ≠ óptimos"),
            N("T3", "3. Pipeline", "Imputación · escalado\nCodificación", "Datos de ajuste", "Pipeline ajustado", "fit solo en entrenamiento"),
            N("T4", "4. Ajuste", "RF · XGB · IForest\nHíbridos · baseline", "Pipeline ajustado", "Modelo ajustado", "Sin usar validación para fit"),
            N("T5", "5. CV interna", "Folds stratificados\npor grupo/tiempo", "Modelo ajustado", "Métricas por fold", "Preproceso dentro del fold"),
            N("T6", "6. Early stopping", "Monitor F1/PR-AUC\nPatience y min_delta", "Métricas de CV", "Mejor iteración", "Subconjunto interno"),
            N("T7", "7. Parada", "Max iteraciones\nTolerancia · timeout", "Señales de convergencia", "Criterio de parada", "Registrado por modelo"),
            N("T8", "8. Persistencia", "Modelo · métricas\nHash · bitácora", "Modelo seleccionado", "Artefacto versionado", "active_meta.json"),
        ],
        [E("T1", "T2"), E("T2", "T3"), E("T3", "T4"), E("T4", "T5"),
         E("T5", "T6"), E("T6", "T7"), E("T7", "T8"), E("T5", "T4", "reajuste", True)],
        "scikit-learn · XGBoost · joblib · JSON de auditoría",
        "Las condiciones de parada y los hiperparámetros iniciales se registran antes del ajuste; "
        "el modelo final no se evalúa contra prueba hasta congelar su configuración.",
    ),
    _diagrama(
        "figura4_validacion_cruzada", "Figura 4",
        "Protocolo de validación cruzada de los modelos de inteligencia Artificial",
        "Obtener estimaciones estables del rendimiento dentro del 70 % de entrenamiento y evitar "
        "fuga mediante preprocesamiento y selección de características internos a cada fold.",
        [["C1", "C2", "C3", "C4"], ["C5", "C6", "C7", "C8"]],
        [
            N("C1", "1. Dominio", "70 % de entrenamiento\nValidación 15 % apartada", "Partición manifestada", "Pool de CV", "Prueba excluida"),
            N("C2", "2. Folds", "Stratified / Group\nTimeSeries Split", "Pool de CV", "Folds definidos", "K justificado por tamaño"),
            N("C3", "3. Preproceso interno", "fit en train del fold\ntransform en valid", "Folds definidos", "Datos del fold", "Sin estadísticos globales"),
            N("C4", "4. Entrenamiento", "Un modelo por fold\nMisma configuración", "Datos del fold", "Modelos por fold", "Semilla declarada"),
            N("C5", "5. Evaluación", "F1 · ROC-AUC · PR-AUC\nPor fold", "Modelos por fold", "Métricas por fold", "Métrica principal fija"),
            N("C6", "6. Agregación", "Media · mediana · DE\nIC bootstrap", "Métricas por fold", "Resumen de CV", "Folds no independientes"),
            N("C7", "7. Estabilidad", "Varianza · sensibilidad\nSemillas adicionales", "Resumen de CV", "Dictamen de estabilidad", "Sin pseudorreplicación"),
            N("C8", "8. Selección", "Configuración elegida\nPara validación 15 %", "Dictamen de estabilidad", "Configuración final", "Mismas particiones para comparar"),
        ],
        [E("C1", "C2"), E("C2", "C3"), E("C3", "C4"), E("C4", "C5"),
         E("C5", "C6"), E("C6", "C7"), E("C7", "C8"), E("C8", "C2", "nueva configuración", True)],
        "scikit-learn model_selection · GroupKFold · StratifiedKFold · TimeSeriesSplit",
        "Los folds de validación cruzada no se tratan como observaciones independientes; la agregación "
        "y las pruebas estadísticas respetan esa dependencia.",
    ),
    _diagrama(
        "figura5_optimizacion_hiperparametros", "Figura 5",
        "Protocolo de búsqueda y optimización de hiperparámetros",
        "Recorrer configuraciones candidatas con presupuesto comparable, evaluarlas dentro del 70 % "
        "y registrar ensayos, poda y razones de descarte.",
        [["H1", "H2", "H3", "H4"], ["H5", "H6", "H7", "H8"]],
        [
            N("H1", "1. Espacio", "Distribuciones · escalas\nRestricciones", "Hiperparámetros iniciales", "Espacio declarado", "Presupuesto por modelo"),
            N("H2", "2. Ensayo TPE", "Optuna · semilla 42\nConfiguración candidata", "Espacio declarado", "Ensayo generado", "Mismo presupuesto"),
            N("H3", "3. CV del ensayo", "Folds dentro del 70 %\nPreproceso interno", "Ensayo generado", "Métricas del ensayo", "Sin usar prueba"),
            N("H4", "4. Función objetivo", "F1/PR-AUC promedio\nDirección: maximizar", "Métricas del ensayo", "Valor objetivo", "Métrica principal única"),
            N("H5", "5. Poda y parada", "Median pruning\nMax trials · timeout", "Valor objetivo", "Ensayos conservados", "Condiciones registradas"),
            N("H6", "6. Mejor configuración", "Mejores parámetros\nCongelación", "Ensayos conservados", "Configuración óptima", "Óptimo experimental"),
            N("H7", "7. Registro", "Todos los ensayos\nRazones de descarte", "Configuración óptima", "Bitácora Optuna", "Trazabilidad completa"),
            N("H8", "8. Distinguir", "Inicial vs obtenido\nTabla comparativa", "Bitácora Optuna", "Informe de optimización", "No invertir los papeles"),
        ],
        [E("H1", "H2"), E("H2", "H3"), E("H3", "H4"), E("H4", "H5"),
         E("H5", "H6"), E("H6", "H7"), E("H7", "H8"), E("H5", "H2", "siguiente ensayo", True)],
        "Optuna TPE · MedianPruner · scikit-learn Pipelines",
        "El bucle de retroalimentación entre ensayo, validación cruzada y poda se ejecuta únicamente "
        "sobre entrenamiento; la configuración óptima se declara solo tras el experimento.",
    ),
    _diagrama(
        "figura6_validacion_estadistica", "Figura 6",
        "Protocolo de validación estadística y comparación de modelos",
        "Determinar si las diferencias entre modelos son estadística y prácticamente relevantes, "
        "respetando dependencias, supuestos y corrección por comparaciones múltiples.",
        [["S1", "S2", "S3"], ["S4", "S5", "S6"], ["S7", "S8", "S9"]],
        [
            N("S1", "1. Métricas", "Métricas por modelo\nDiferencias pareadas", "Resultados de CV/prueba", "Vectores comparables", "Sin inventar resultados"),
            N("S2", "2. Unidad experimental", "Lote · grupo · bloque\nNo folds", "Vectores comparables", "Unidad definida", "Evitar pseudorreplicación"),
            N("S3", "3. Hipótesis", "H0: sin diferencia\nH1: existe diferencia", "Unidad definida", "Contraste formulado", "α = 0,05"),
            N("S4", "4. Dependencias", "Grupos · tiempo · espacio\nFolds correlacionados", "Contraste formulado", "Estructura de dependencia", "Prueba acorde al diseño"),
            N("S5", "5. Supuestos", "Normalidad · varianza\nIndependencia · Q-Q", "Estructura de dependencia", "Dictamen de supuestos", "No aplicar pruebas irrelevantes"),
            N("S6", "6. Selección", "Friedman · Wilcoxon\nMcNemar · bootstrap", "Dictamen de supuestos", "Prueba seleccionada", "Justificación previa"),
            N("S7", "7. Contraste", "Estadístico · valor p\nRegla de decisión", "Prueba seleccionada", "Resultado del contraste", "No pescar p pequeño"),
            N("S8", "8. Post hoc", "Nemenyi · Holm\nBonferroni", "Resultado del contraste", "p ajustado", "Corrección declarada"),
            N("S9", "9. Efecto e IC", "Cohen d · Cliff δ\nIC 95 % · conclusión", "p ajustado", "Conclusión estadística", "p ≠ relevancia práctica"),
        ],
        [E("S1", "S2"), E("S2", "S3"), E("S3", "S4"), E("S4", "S5"),
         E("S5", "S6"), E("S6", "S7"), E("S7", "S8"), E("S8", "S9"),
         E("S4", "S6", "dependencia → prueba", True)],
        "SciPy · statsmodels · scikit-learn · bootstrap pareado/por grupos",
        "La falta de significancia no demuestra equivalencia; la significancia no implica relevancia "
        "práctica. La prueba se elige por diseño, no por el valor p obtenido.",
    ),
    _diagrama(
        "figura7_despliegue_monitoreo", "Figura 7",
        "Protocolo de despliegue, inferencia y monitorización del modelo seleccionado",
        "Llevar el modelo congelado a producción con trazabilidad, explicabilidad, auditoría y "
        "criterios de reentrenamiento compatibles con etiquetas tardías.",
        [["D1", "D2", "D3"], ["D4", "D5", "D6"], ["D7", "D8", "D9"]],
        [
            N("D1", "1. Validación final", "Prueba 15 %\nCriterios predefinidos", "Modelo congelado", "Modelo aceptado", "Sin reajustar con prueba"),
            N("D2", "2. Serialización", "joblib · versión\nHash del artefacto", "Modelo aceptado", "Artefacto versionado", "Pipeline incluido"),
            N("D3", "3. Documentación", "Model Card\nMétricas y límites", "Artefacto versionado", "Modelo documentado", "Uso previsto declarado"),
            N("D4", "4. Carga", "FastAPI · Streamlit\nValidación de esquema", "Modelo documentado", "Servicio listo", "Mismo preproceso"),
            N("D5", "5. Entradas", "Dominio · rangos\nErrores controlados", "Solicitud de inferencia", "Entrada válida", "Rechazo de inválidos"),
            N("D6", "6. Transformación", "Pipeline persistido\nSin fuga de escalado", "Entrada válida", "Vector de features", "Consistencia train/serving"),
            N("D7", "7. Inferencia + XAI", "Predicción · probabilidad\nImportancia local", "Vector de features", "Resultado explicado", "Asociación, no causalidad"),
            N("D8", "8. Auditoría", "Log · reporte\nQR y procedencia", "Resultado explicado", "Registro auditable", "Protección comercial"),
            N("D9", "9. Monitorización", "Latencia · drift\nDegradación · rollback", "Registro auditable", "Señales de reentrenamiento", "Etiquetas pueden tardar"),
        ],
        [E("D1", "D2"), E("D2", "D3"), E("D3", "D4"), E("D4", "D5"),
         E("D5", "D6"), E("D6", "D7"), E("D7", "D8"), E("D8", "D9"),
         E("D9", "D1", "nuevo ciclo", True)],
        "FastAPI · Streamlit · joblib · SHAP/permutation importance · auditoría SYMOS",
        "El reentrenamiento solo se activa con evidencia de drift o degradación y conserva una nueva "
        "evaluación independiente; las etiquetas de expertos pueden llegar después de la inferencia.",
    ),
]


# ---------------------------------------------------------------------------
# Configuraciones (YAML/JSON)
# ---------------------------------------------------------------------------

CONFIGS = {
    "01_dataset_manifest.yaml": """dataset_id: PRJ12-TABULAR-PILOTO
estado: PENDIENTE_DE_MANIFESTACION
fuente: piloto autorizado de eventos de trazabilidad (a definir)
licencia: "Uso restringido; protocolo de proteccion comercial (PRJ-12)"
sha256: null
fecha_corte: null
filas: null
unidad_analisis: lote
claves:
  etiqueta: backend/ml_artifacts/real_labels.csv
  grupo_primario: farm_unit_id   # requiere ampliacion de build_feature_frame
  grupo_secundario: plot_id
  tiempo: harvest_year
target: inconsistencia
etiqueta_origen: revision_experta
prohibido: "LATENT_WEIGHTS / ruido sintetico / umbral 0.5 como etiqueta cientifica"
nota: "No generar active_meta.json ni figuras hasta existir etiquetas reales autorizadas."
""",
    "02_particion.yaml": """estrategia: temporal_agrupada_estratificada
semilla: 42
objetivo:
  entrenamiento: 0.70
  validacion: 0.15
  prueba: 0.15
reglas:
  - "Prueba aislada hasta la evaluacion final."
  - "Un mismo grupo no puede aparecer en dos subconjuntos."
  - "Si un bloque es indivisible, documentar la proporcion efectiva."
salida: backend/ml_artifacts/split_indices.json
estado_actual: "Codigo implementado en app/ml/split.py; sin ejecucion con etiquetas reales."
""",
    "03_entrenamiento.yaml": """target: inconsistencia
metrica_principal: f1
metrica_secundaria: roc_auc
validacion_interna: "CV dentro del 70 %; early stopping en el 15 % de validacion"
semilla: 42
modelos:
  rf:
    n_estimators: 300
    max_depth: null
    min_samples_leaf: 1
    class_weight: balanced_subsample
  xgb:
    n_estimators: 300
    max_depth: 4
    learning_rate: 0.12
    subsample: 0.9
    colsample_bytree: 0.9
  iforest:
    n_estimators: 200
    contamination: auto
  hybrid_rf_iforest: {fusion: "promedio de scores calibrados"}
  hybrid_xgb_geo: {fusion: "XGBoost + variables geoespaciales"}
  baseline: "registro convencional aislado (regla determinista documentada)"
estado: "Valores iniciales propuestos; no son optimos experimentales."
""",
    "04_validacion_cruzada.yaml": """estrategia_por_dominio:
  tabular_agrupada: "StratifiedGroupKFold"
  tabular_temporal: "TimeSeriesSplit"
  imagenes: "GroupKFold estratificado por especie/sitio"
k_folds: 5
repeticiones: 2
semillas: [42, 123, 2026]
metrica_principal: f1
agregacion: [media, mediana, desviacion_estandar, ic95_bootstrap]
advertencia: "Los folds no son observaciones independientes."
preprocesamiento: "fit exclusivamente en el fold de entrenamiento"
estado: "Diseno documentado; ejecucion completa pendiente de etiquetas reales."
""",
    "05_optimizacion.yaml": """metodo: "Optuna TPE"
direccion: maximize
metrica_objetivo: "f1 promedio de CV"
n_trials: 50
timeout_segundos: 1800
pruner: MedianPruner
semilla: 42
espacios:
  rf:
    n_estimators: {tipo: int, bajo: 100, alto: 600, escala: lineal}
    max_depth: {tipo: int, bajo: 3, alto: 12, escala: lineal}
    min_samples_leaf: {tipo: int, bajo: 1, alto: 20, escala: lineal}
  xgb:
    n_estimators: {tipo: int, bajo: 100, alto: 600, escala: lineal}
    max_depth: {tipo: int, bajo: 2, alto: 8, escala: lineal}
    learning_rate: {tipo: float, bajo: 0.01, alto: 0.3, escala: log}
    subsample: {tipo: float, bajo: 0.6, alto: 1.0, escala: lineal}
salida: backend/ml_artifacts/optuna_studies/
estado: "Espacios propuestos; ningun optimo declarado sin experimento."
""",
    "06_pruebas_estadisticas.yaml": """alpha: 0.05
confianza: 0.95
diseno: pareado_por_misma_particion
comparacion_global: "Friedman (o equivalentes segun diseno)"
post_hoc: "Nemenyi / Wilcoxon con Holm"
comparacion_binaria: "McNemar exacto para clasificadores; DeLong para ROC correlacionadas"
correccion_multiple: Holm
tamanio_efecto: [diferencia_absoluta, cliffs_delta, kendall_w]
intervalos: "bootstrap pareado/por bloques, 2000 replicas"
supuestos: [shapiro_wilk, levene, qq_plot, analisis_de_dependencia]
reglas:
  - "No tratar folds como muestras independientes."
  - "No usar semillas como datasets independientes."
  - "No seleccionar la prueba por el valor p."
estado: "Protocolo definido; resultados pendientes."
""",
    "07_despliegue.yaml": """servicio: FastAPI
cliente: Streamlit
carga_modelo: "joblib + pipeline de preprocesamiento"
validacion_entrada: "esquema, dominio y rangos de las 27 variables"
salida: "etiqueta, probabilidad, explicacion local y registro de auditoria"
monitoreo:
  metricas: [latencia, tasa_error, data_drift, concept_drift, degradacion_f1]
  umbral_reentrenamiento: "degradacion sostenida o drift confirmado"
  etiquetas: "pueden llegar de forma tardia; no asumir disponibilidad inmediata"
rollback: version_anterior_del_artefacto
estado: "Arquitectura real documentada; umbrales numericos pendientes de definicion con datos reales."
""",
}

CONFIGS_JSON = {
    "08_registro_experimentos.json": {
        "proyecto": "PRJ-12",
        "estado": "PENDIENTE_DE_EJECUCION_REAL",
        "semilla": 42,
        "etiqueta": "revision_experta (no sintetica)",
        "dataset_manifest": "PENDIENTE",
        "experimentos": [],
        "reglas": [
            "Registrar hash del dataset, codigo, semillas, indices de particion y versiones de librerias.",
            "Registrar configuraciones evaluadas, metricas, tiempos y condiciones de parada.",
            "No registrar resultados no ejecutados como si fueran observados.",
        ],
    }
}


# ---------------------------------------------------------------------------
# Matriz final de cumplimiento
# ---------------------------------------------------------------------------

def matriz_cumplimiento():
    E = "entregables/PRJ-12"
    filas = [
        ("Correspondencia con el documento PRJ", "Cumple", "docs/referencias/prj-12-extraido.txt; .docx verificado 28/11/2026", "Caracterización y pregunta original conservadas."),
        ("Coherencia con objetivos científicos", "Cumple", f"{E}/01_Informe_Tecnico_Cientifico/Informe_Tecnico_PRJ12.md §4", "No se sustituye el problema por un objetivo solo predictivo."),
        ("Pertinencia de los algoritmos", "Cumple parcialmente", "docs/protocolo/02_seleccion_algoritmos.md §2.1-2.5", "Selección demostrativa; requiere repetir con etiquetas expertas."),
        ("Calidad del protocolo EDA", "Cumple", f"{E}/02_Diagramas_de_Bloques/Figura_2_Protocolo_EDA.md; docs/protocolo/01 §1.3", "EDA preliminar y detallado diferenciados."),
        ("Corrección de la partición de datos", "Cumple", "backend/app/ml/split.py; docs/protocolo/03 §3.1", "70/15/15 implementado; proporción efectiva registrada."),
        ("Especificación de parámetros iniciales", "Cumple", "docs/protocolo/03 §3.5; 04 §4.5; 06_Configuraciones/03_entrenamiento.yaml", "Declarados como iniciales, nunca como óptimos."),
        ("Condiciones de parada", "Cumple parcialmente", "docs/protocolo/03 §3.5; Figura 3", "Definidas en el protocolo; ejecución pendiente."),
        ("Pertinencia de la validación cruzada", "Cumple parcialmente", "docs/protocolo/04 §4.2-4.3; 06_Configuraciones/04_validacion_cruzada.yaml", "Diseño documentado; CV completa no ejecutada."),
        ("Prevención de fuga de información", "Cumple parcialmente", "backend/app/ml/split.py; train.py; docs/protocolo/03 §3.6", "Código preparado y comprobado; falta ejecución real."),
        ("Definición de espacios de búsqueda", "Cumple", "docs/protocolo/04 §4.5; 06_Configuraciones/05_optimizacion.yaml", "Sin óptimos experimentales declarados."),
        ("Corrección del diseño estadístico", "Cumple", "docs/protocolo/07 §7.5; Figura 6", "Unidad experimental y dependencias definidas."),
        ("Pertinencia de pruebas estadísticas", "Cumple parcialmente", "docs/protocolo/07 §7.5; 06_Configuraciones/06_pruebas_estadisticas.yaml", "Pruebas propuestas; valores p demostrativos no reutilizados como evidencia."),
        ("Criterios de selección de modelos", "Cumple", "docs/protocolo/07 §7.4; Figura 1", "Pesos y sensibilidad propuestos antes de evaluar."),
        ("Explicabilidad", "Cumple parcialmente", "docs/protocolo/07 §7.6.2; 06_implementacion §6.5 ejemplo 8", "SHAP no instalado; se documenta alternativa de importancia."),
        ("Despliegue", "Cumple parcialmente", "docs/protocolo/06 §6.1-6.6; Figura 7", "API y cliente reales; umbrales de monitorización pendientes."),
        ("Reproducibilidad", "Cumple parcialmente", "docs/protocolo/06 §6.7; 06_Configuraciones/01_dataset_manifest.yaml", "Falta hash/versión del dataset tabular real."),
        ("Existencia de los siete diagramas obligatorios", "Cumple", f"{E}/02_Diagramas_de_Bloques/", "7 diagramas en Mermaid/SVG/PDF/PNG."),
        ("Interpretación de figuras y tablas", "Cumple", f"{E}/02_Diagramas_de_Bloques/Interpretaciones_y_especificacion.md", "13 campos por figura más tabla de especificación de bloques."),
        ("Trazabilidad con software y artículo", "Cumple", f"{E}/03_Matrices_Excel/Matrices_PRJ12.xlsx (hoja Trazabilidad)", "Evidencia por objetivo/requerimiento."),
        ("Verificación de referencias bibliográficas", "Cumple", "docs/protocolo/09_bibliografia_verificada.md", "13/13 fuentes verificadas; DOI McNemar corregido."),
        ("Integridad de los archivos generados", "Cumple", f"{E}/MANIFEST_SHA256.txt", "Se entrega hash de cada archivo del paquete."),
        ("No inventar resultados experimentales", "Cumple", "active_meta.json:27; 06_Configuraciones/08_registro_experimentos.json", "Resultados reales marcados PENDIENTE."),
        ("Etiquetas expertas para EDA y entrenamiento", "Pendiente", "backend/ml_artifacts/real_labels.csv.example; README_REAL_LABELS.md", "No existe archivo autorizado; el código falla si está inválido."),
        ("Dataset tabular real manifestado", "Pendiente", "06_Configuraciones/01_dataset_manifest.yaml", "Sin dataset_id, SHA-256 ni fecha de corte."),
        ("Demostrar mejora frente al registro convencional", "Pendiente", "docs/protocolo/07 §7.3-7.7", "Requiere piloto autorizado y prueba final abierta."),
        ("Informe técnico (24 apartados) DOCX y PDF", "Cumple", f"{E}/01_Informe_Tecnico_Cientifico/", "Generado con el contenido verificado disponible."),
        ("Matrices de especificaciones (.xlsx)", "Cumple", f"{E}/03_Matrices_Excel/Matrices_PRJ12.xlsx", "13 hojas exigidas + matriz final."),
        ("Documento metodológico para el artículo", "Cumple", f"{E}/04_Metodologia_Articulo_Cientifico/", "DOCX, Markdown y diagramas."),
        ("Especificaciones de implementación y configuraciones", "Cumple", f"{E}/05_Especificaciones_Implementacion/; 06_Configuraciones/", "Arquitectura, pseudocódigo, YAML/JSON."),
        ("Paquete consolidado ZIP", "Cumple", f"{E}/PRJ-12_Entregables.zip", "Incluye los siete subdirectorios y manifiesto."),
        ("PostGIS / NDVI-NDWI reales", "No aplicable", "docs/prj12/README.md §1.2", "Sin credenciales Sentinel Hub; no se generan valores sintéticos."),
        ("Blockchain como componente obligatorio", "No aplicable", "docs/referencias/prj-12-extraido.txt línea 6", "El PRJ lo declara opcional; no se incorpora sin problema de confianza."),
    ]
    return [
        ["Requisito", "Estado", "Evidencia", "Observaciones"],
        *[list(f) for f in filas],
    ]
