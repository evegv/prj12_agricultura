# -*- coding: utf-8 -*-
"""Construcción de los documentos Markdown y de las matrices de datos."""
from __future__ import annotations

import re
from pathlib import Path

from contenido import (CONFIGS, CONFIGS_JSON, DIAGRAMAS, FECHA, OUT, PRJ_AREA,
                       PRJ_FUENTE, PRJ_TITULO, advertencia, matriz_cumplimiento,
                       seccion)


def _bloque(*partes: str) -> str:
    return "\n\n".join(p.strip() for p in partes if p and p.strip())


def documento_informe() -> str:
    s = []
    s.append(f"# Informe técnico-científico — {PRJ_TITULO}")
    s.append(
        f"**Versión:** 1.0 · **Fecha:** {FECHA} · **Proyecto:** PRJ-12 · "
        "**Elaboración:** propia, sobre evidencia verificable del repositorio SYMOS."
    )
    s.append(advertencia())

    # 1. Carátula
    s.append("## 1. Carátula")
    caratula = [
        ("Código del proyecto", "PRJ-12"),
        ("Título", PRJ_TITULO),
        ("Área y línea", PRJ_AREA),
        ("Documento", "Protocolo científico, cómputo y diagramas de bloques"),
        ("Marco de referencia", "CRISP-DM, con diseño experimental pareado"),
        ("Estado de la evidencia", "Protocolo documentado; experimentos reales pendientes"),
        ("Fecha", FECHA),
        ("Fuente obligatoria", PRJ_FUENTE),
        ("Autoría", "Elaboración propia"),
    ]
    s.append("| Campo | Contenido |\n|---|---|\n" +
             "\n".join(f"| {k} | {v} |" for k, v in caratula))

    # 2. Índice
    s.append("## 2. Índice")
    indice = [
        "3. Resumen ejecutivo", "4. Caracterización del proyecto PRJ-12",
        "5. Fundamentación metodológica", "6. Selección de algoritmos",
        "7. Protocolo de análisis exploratorio de datos",
        "8. Preparación y partición de datos", "9. Protocolo de entrenamiento",
        "10. Parámetros iniciales y condiciones de parada",
        "11. Protocolo de validación cruzada",
        "12. Protocolo de optimización de hiperparámetros",
        "13. Métricas de evaluación", "14. Protocolo de validación estadística",
        "15. Selección del modelo óptimo", "16. Inteligencia artificial explicable",
        "17. Protocolo de despliegue", "18. Reproducibilidad y auditoría",
        "19. Articulación con el artículo científico", "20. Matriz de trazabilidad",
        "21. Conclusiones metodológicas", "22. Recomendaciones",
        "23. Referencias bibliográficas", "24. Anexos técnicos",
    ]
    s.append("\n".join(f"{i}." if False else f"- {x}" for i, x in enumerate(indice, 1)))

    # 3. Resumen ejecutivo
    s.append("## 3. Resumen ejecutivo")
    s.append(_bloque(
        "PRJ-12 evalúa si la integración de registros de lotes, geolocalización y capas ambientales "
        "permite identificar inconsistencias de trazabilidad con mayor eficacia que un registro "
        "convencional aislado. El documento fuente no presupone blockchain y advierte que la "
        "tecnología no garantiza la veracidad del dato de origen, por lo que exige auditoría y "
        "protección de información comercial. La respuesta metodológica propuesta organiza el "
        "trabajo en CRISP-DM, con un componente tabular supervisado, un componente de detección "
        "de anomalías y un componente geoespacial de contexto.",
        "El protocolo define una partición 70 % / 15 % / 15 % con semilla 42, agrupación por "
        "unidad productiva o lote y orden cronológico cuando la estructura lo permite; el 15 % "
        "de prueba permanece aislado hasta la evaluación final. La validación cruzada y la "
        "búsqueda de hiperparámetros ocurren exclusivamente dentro del 70 % de entrenamiento. "
        "La comparación estadística usa la misma partición para todos los modelos, reconoce que "
        "los folds no son independientes y combina valor p, tamaño del efecto e intervalos de "
        "confianza con corrección por comparaciones múltiples.",
        "La auditoría delsoftware identificó implementación real del motor tabular, del motor "
        "de riesgo v2, de endpoints y del cliente Streamlit, así como código preparado para "
        "consumir etiquetas expertas y ejecutar la partición requerida. No obstante, no existe "
        "un piloto autorizado con etiquetas de experto ni un manifiesto del dataset tabular real. "
        "Las métricas actualmente persistidas derivan de un proceso latente sintético y se "
        "clasifican como demostrativas. En consecuencia, este informe no declara superioridad "
        "de modelo alguno: todos los resultados experimentales definitivos figuran como "
        "PENDIENTE y las figuras no se regeneran hasta disponer de etiquetas autorizadas.",
    ).replace("auditoría delsoftware", "auditoría del software"))

    # 4. Caracterización
    s.append("## 4. Caracterización del proyecto PRJ-12")
    s.append(_bloque(
        seccion("01_analisis_proyecto.md", "1.1 Problema científico y objetivo"),
        seccion("01_analisis_proyecto.md", "1.2 Pregunta de investigación"),
        seccion("01_analisis_proyecto.md", "1.3 Variables y características"),
        seccion("01_analisis_proyecto.md", "1.5 Tipos de datos"),
    ))
    elementos = [
        ("Área", PRJ_AREA, "Explícito"),
        ("Arquitectura", "React; FastAPI; PostgreSQL/PostGIS; QR; validación; auditoría", "Explícito"),
        ("Datasets", "Geobosques, Sentinel y fuentes oficiales de MIDAGRI", "Explícito"),
        ("Evaluación", "Trazabilidad completa, inconsistencias conocidas, tiempo de verificación, precisión de alertas", "Explícito"),
        ("Viabilidad / riesgo", "Media / la tecnología no garantiza la veracidad del origen", "Explícito"),
        ("Unidad de análisis", "Lote, con agrupación por unidad productiva y periodo", "Inferido de código y PRJ"),
        ("Etiqueta objetivo", "Revisión experta de inconsistencias de trazabilidad", "Pendiente de autorización"),
    ]
    s.append("| Elemento del PRJ | Contenido literal | Clasificación |\n|---|---|---|\n" +
             "\n".join(f"| {a} | {b} | {c} |" for a, b, c in elementos))
    s.append(
        "**Conteos operativos documentados (corte 28/11/2026):** 50 productores, 67 unidades "
        "productivas, 177 lotes, 1.227 eventos, 494 documentos, 425 alertas, 177 evaluaciones, "
        "3.576 imágenes, 21 experimentos, 10 evaluaciones de modelo y 6.544 eventos de auditoría "
        "(docs/protocolo/08_estructura_informe_final.md, apartado 4). Estas cifras describen el "
        "estado operativo, no un dataset etiquetado para entrenamiento."
    )

    # 5. Fundamentación
    s.append("## 5. Fundamentación metodológica")
    s.append(_bloque(
        "Se adopta CRISP-DM porque el problema combina comprensión de un dominio regulatorio, "
        "datos operativos fragmentados, preparación con fuentes públicas, modelamiento, "
        "evaluación y despliegue en una aplicación existente. La elección se justifica además "
        "por la necesidad de trazabilidad entre el documento PRJ, el software y el artículo: "
        "cada fase produce un artefacto auditable.",
        "El problema se formaliza como detección de inconsistencias de trazabilidad. El "
        "componente supervisado responde a la pregunta con etiquetas de revisión experta; el "
        "componente de anomalías explora eventos atípicos sin presuponer etiquetas; y el "
        "componente geoespacial aporta contexto ambiental. Esta separación evita confundir "
        "detección de anomalías con clasificación supervisada y evita invocar algoritmos que "
        "el problema no requiere.",
        seccion("06_implementacion_python_streamlit.md", "6.1 Stack tecnológico verificado"),
    ))

    # 6. Selección de algoritmos
    s.append("## 6. Selección de algoritmos")
    s.append(_bloque(
        seccion("02_seleccion_algoritmos.md", "2.1 Criterios de decisión"),
        seccion("02_seleccion_algoritmos.md", "2.2 Inventario de técnicas"),
        seccion("02_seleccion_algoritmos.md", "2.3 Comparación empírica disponible"),
        seccion("02_seleccion_algoritmos.md", "2.4 Selección por tarea"),
        seccion("02_seleccion_algoritmos.md", "2.5 Justificación del modelo principal"),
    ))
    s.append(
        "La comparación empírica citada es demostrativa: la variable objetivo fue generada con "
        "`LATENT_WEIGHTS`, ruido gaussiano σ = 1,05 y umbral 0,5 (`active_meta.json:27`). "
        "`hybrid_xgb_geo` permanece como candidato operativo, no como modelo científico definitivo."
    )

    # 7. EDA
    s.append("## 7. Protocolo de análisis exploratorio de datos")
    s.append(_bloque(
        "El EDA se divide en preliminar y detallado. El preliminar verifica estructura, tipos, "
        "claves, procedencia, licencias, duplicados, valores fuera de dominio, faltantes y "
        "atípicos IQR. El detallado calcula estadísticos apropiados por tipo de variable, "
        "correlaciones de Spearman, multicolinealidad, dependencia temporal y espacial, y "
        "produce figuras con título, unidades e interpretación. Las decisiones dependientes de "
        "los datos —imputación, escalado, codificación, selección de variables y tratamiento de "
        "outliers— se ajustan solo con el subconjunto de entrenamiento o con cada fold.",
        "La línea tabular usa las 27 variables canónicas de `backend/app/ml/features.py`, "
        "cuyo orden es compartido por entrenamiento e inferencia. El endpoint `GET /api/ml/eda` "
        "distingue entre etiqueta experta y datos demostrativos; sin `real_labels.csv`, el "
        "endpoint declara el origen y no presenta el balance como evidencia científica.",
        "**Figura 2.** Protocolo de análisis exploratorio y preparación de datos. Véase "
        "`02_Diagramas_de_Bloques/figura2_protocolo_eda.*`."
    ))

    # 8. Preparación y partición
    s.append("## 8. Preparación y partición de datos")
    s.append(_bloque(
        seccion("03_protocolo_entrenamiento.md", "3.1 Distribución 70 %"),
        seccion("03_protocolo_entrenamiento.md", "3.3 Preprocesamiento común"),
    ))
    s.append(
        "El código `backend/app/ml/split.py` implementa la estrategia con semilla 42, registra "
        "la proporción efectiva cuando un bloque temporal o un grupo es indivisible y garantiza "
        "que ningún grupo comparta subconjuntos. La verificación ligera comprobó tres modos "
        "(estratificado exacto, temporal con prueba aislada y agrupado sin grupos compartidos) "
        "sin entrenar modelos ni regenerar artefactos."
    )

    # 9. Entrenamiento
    s.append("## 9. Protocolo de entrenamiento")
    s.append(_bloque(
        seccion("03_protocolo_entrenamiento.md", "3.2 Estrategia por dominio"),
        seccion("03_protocolo_entrenamiento.md", "3.4 Fichas por modelo"),
        "**Figura 3.** Protocolo de entrenamiento de los modelos de IA. Véase "
        "`02_Diagramas_de_Bloques/figura3_protocolo_entrenamiento.*`.",
    ))

    # 10. Parámetros y parada
    s.append("## 10. Parámetros iniciales y condiciones de parada")
    s.append(_bloque(
        seccion("03_protocolo_entrenamiento.md", "3.5 Tabla de hiperparámetros"),
        seccion("04_validacion_optimizacion.md", "4.5 Tablas de hiperparámetros"),
    ))
    s.append(
        "Los valores mostrados son **iniciales**, obtenidos del código y de la configuración "
        "propuesta. Las condiciones de parada —máximo de iteraciones, tolerancia numérica, "
        "paciencia, min_delta y tiempo máximo— se registran antes del ajuste; su ejecución "
        "queda pendiente de un piloto con etiquetas reales."
    )

    # 11. CV
    s.append("## 11. Protocolo de validación cruzada")
    s.append(_bloque(
        seccion("04_validacion_optimizacion.md", "4.1 Principios generales"),
        seccion("04_validacion_optimizacion.md", "4.2 Justificación del número de folds"),
        seccion("04_validacion_optimizacion.md", "4.3 Estrategia de validación"),
        "**Figura 4.** Protocolo de validación cruzada. Véase "
        "`02_Diagramas_de_Bloques/figura4_validacion_cruzada.*`.",
    ))

    # 12. Optimización
    s.append("## 12. Protocolo de optimización de hiperparámetros")
    s.append(_bloque(
        seccion("04_validacion_optimizacion.md", "4.4 Estrategia de optimización"),
        seccion("04_validacion_optimizacion.md", "4.6 Referencia demostrativa"),
        "**Figura 5.** Protocolo de búsqueda y optimización. Véase "
        "`02_Diagramas_de_Bloques/figura5_optimizacion_hiperparametros.*`.",
    ))

    # 13. Métricas
    s.append("## 13. Métricas de evaluación")
    s.append(_bloque(
        seccion("05_metricas_evaluacion.md", "5.1 Clasificación"),
        seccion("05_metricas_evaluacion.md", "5.2 Regresión"),
        seccion("05_metricas_evaluacion.md", "5.3 Detección de anomalías"),
        seccion("05_metricas_evaluacion.md", "5.4 Análisis geoespacial"),
        seccion("05_metricas_evaluacion.md", "5.6 Evaluación final"),
    ))

    # 14. Estadística
    s.append("## 14. Protocolo de validación estadística")
    s.append(_bloque(
        seccion("07_diseno_experimental_comparativo.md", "7.1 Objetivo e hipótesis"),
        seccion("07_diseno_experimental_comparativo.md", "7.5 Pruebas estadísticas"),
        "**Figura 6.** Protocolo de validación estadística y comparación de modelos. Véase "
        "`02_Diagramas_de_Bloques/figura6_validacion_estadistica.*`.",
    ))
    s.append(
        "Los valores p y tamaños del efecto actualmente persistidos son demostrativos y no se "
        "reutilizan como conclusión. La unidad experimental es el lote o el grupo, nunca un fold "
        "de validación cruzada ni una semilla aleatoria."
    )

    # 15. Selección
    s.append("## 15. Selección del modelo óptimo")
    s.append(_bloque(
        seccion("07_diseno_experimental_comparativo.md", "7.4 Criterio de selección multicriterio"),
        seccion("07_diseno_experimental_comparativo.md", "7.7 Justificación del modelo definitivo"),
    ))

    # 16. XAI
    s.append("## 16. Inteligencia artificial explicable")
    s.append(
        "Se priorizan técnicas compatibles con los modelos tabulares: importancia por "
        "permutación e `feature_importances_` como explicación global, e importancia local "
        "basada en contribuciones por característica como alternativa.SHAP se documenta como "
        "técnica deseable, pero no está instalada en el entorno verificado; por ello no se afirma "
        "que esté implementada. Las explicaciones se presentan como asociación predictiva, nunca "
        "como evidencia causal. Para el componente de imágenes se conserva la referencia a "
        "Grad-CAM del artículo Q1, sujeta a sus propias condiciones de ejecución."
    )

    # 17. Despliegue
    s.append("## 17. Protocolo de despliegue")
    s.append(_bloque(
        seccion("06_implementacion_python_streamlit.md", "6.2 Arquitectura por capas"),
        seccion("06_implementacion_python_streamlit.md", "6.6 Integración Streamlit"),
        "**Figura 7.** Protocolo de despliegue, inferencia y monitorización. Véase "
        "`02_Diagramas_de_Bloques/figura7_despliegue_monitoreo.*`.",
    ))

    # 18. Reproducibilidad
    s.append("## 18. Reproducibilidad y auditoría")
    s.append(_bloque(
        seccion("06_implementacion_python_streamlit.md", "6.7 Reproducibilidad y comandos"),
        "Se registran identificador de proyecto y experimento, fecha y hora, versión y hash del "
        "dataset, versión del código, semillas, índices de partición, versiones de librerías, "
        "configuración de hardware y software, transformaciones, hiperparámetros evaluados, "
        "métricas, tiempos, condiciones de parada, errores, modelos y versiones desplegadas. "
        "El manifiesto `01_dataset_manifest.yaml` permanece incompleto hasta que exista el "
        "piloto autorizado; esa ausencia se declara explícitamente.",
        "Los ejemplos 3 y 5 del documento `06_implementacion_python_streamlit.md` están marcados "
        "como *Propuesto* en ese archivo. Con posterioridad se implementaron `backend/app/ml/"
        "labels.py`, `backend/app/ml/split.py` y la integración en `backend/app/ml/train.py`; "
        "el estado actual es **código implementado y comprobado con pruebas ligeras, sin "
        "ejecución con etiquetas expertas**."
    ))

    # 19. Artículo
    s.append("## 19. Articulación con el artículo científico")
    s.append(_bloque(
        seccion("08_estructura_informe_final.md", "8.1 Estructura de 14 apartados"),
        seccion("08_estructura_informe_final.md", "8.2 Reglas de redacción"),
        seccion("08_estructura_informe_final.md", "8.4 Mapa protocolo"),
        "La propuesta de redacción IMRyD se entrega por separado en "
        "`04_Metodologia_Articulo_Cientifico/`. Los apartados no ejecutados se redactan en futuro "
        "o como protocolo; el tiempo verbal pasado se reserva para lo efectivamente comprobado."
    ))

    # 20. Trazabilidad
    s.append("## 20. Matriz de trazabilidad")
    filas = [
        ("Describir el problema y la pregunta", "Ficha de caracterización", "Protocolo 01; informe §4", "Figura 1", "documento PRJ", "Evidencia documental", "Introducción"),
        ("Evaluar contexto territorial", "EDA y capas oficiales", "Protocolo 01 §1.4; informe §7", "Figura 2", "app/ml/features.py; API EDA", "Figuras EDA y dictamen", "Materiales y métodos 24.3"),
        ("Asegurar trazabilidad de origen", "Reglas de auditoría y QR", "Protocolo 05 §5.5", "Figura 7", "servicio de validación", "Registros de auditoría", "Materiales y métodos 24.11"),
        ("Detectar inconsistencias", "Clasificación supervisada", "Protocolo 02; informe §6", "Figura 3", "app/ml/train.py; labels.py", "F1 y ROC-AUC (pendientes)", "Materiales y métodos 24.5-24.6"),
        ("Explorar eventos atípicos", "Detección de anomalías", "Protocolo 05 §5.3", "Figura 3", "Isolation Forest", "FPR y PR-AUC (pendientes)", "Materiales y métodos 24.5"),
        ("Evitar fuga y sobreajuste", "Partición 70/15/15 y CV", "Protocolo 03; informe §8", "Figura 1, 4", "app/ml/split.py", "split_indices.json", "Materiales y métodos 24.4, 24.7"),
        ("Comparar modelos con rigor", "Diseño pareado y pruebas", "Protocolo 04; informe §14", "Figura 6", "eval_metrics.py", "p, efecto e IC (pendientes)", "Materiales y métodos 24.9"),
        ("Seleccionar modelo final", "Matriz multicriterio", "Protocolo 07; informe §15", "Figura 1", "active_meta.json (demostrativo)", "Criterios predefinidos", "Resultados y discusión"),
        ("Explicar predicciones", "Importancia y PDP", "Informe §16", "Figura 7", "app/ml/service.py", "Explicaciones locales", "Materiales y métodos 24.10"),
        ("Desplegar y monitorizar", "FastAPI + Streamlit", "Protocolo 06; informe §17", "Figura 7", "backend/app; streamlit_app.py", "Latencia y drift (pendientes)", "Materiales y métodos 24.11"),
        ("Auditar y reproducir", "Bitácora y hashes", "Informe §18", "Figura 1", "MANIFEST_SHA256.txt", "Manifiesto y registros", "Materiales y métodos 24.2"),
        ("No inventar resultados", "Regla de evidencia", "Informe §3 y §18", "Figura 6", "Configuración 08", "Estados PENDIENTE", "Todas las secciones"),
    ]
    s.append("| Objetivo o requerimiento PRJ | Técnica o procedimiento | Protocolo | Diagrama | Módulo del software | Métrica o evidencia | Sección del artículo |\n|---|---|---|---|---|---|---|\n" +
             "\n".join("| " + " | ".join(f) + " |" for f in filas))

    # 21-22
    s.append("## 21. Conclusiones metodológicas")
    s.append(_bloque(
        "El protocolo propuesto es concreto para PRJ-12: respeta el problema original, separa "
        "las tres tareas de IA, fija 70/15/15 con aislamiento de prueba, define CV y optimización "
        "dentro de entrenamiento y trata la comparación estadística como un diseño pareado con "
        "unidad experimental en el lote o grupo. Los siete diagramas enlazan el diseño con el "
        "software y el artículo.",
        "La conclusión científica sobre superioridad de un modelo no puede emitirse todavía: "
        "no hay etiquetas de experto ni dataset tabular manifestado. El candidato operativo "
        "`hybrid_xgb_geo` es útil para demostrar la tubería, no para sustentar una afirmación "
        "de investigación."
    ))
    s.append("## 22. Recomendaciones")
    for r in [
        "Autorizar y versionar un piloto con revisión experta en `backend/ml_artifacts/real_labels.csv`, sin usar `LATENT_WEIGHTS`.",
        "Completar `01_dataset_manifest.yaml` con dataset_id, fuente, licencia, SHA-256, fecha de corte, filas y claves de grupo.",
        "Ampliar `build_feature_frame` con `farm_unit_id` o `producer_id` para aplicar partición agrupada real.",
        "Ejecutar `python -m app.ml.train --require-real-labels` solo después de los dos puntos anteriores y revisar `split_indices.json`.",
        "Registrar todas las semillas, ensayos Optuna y condiciones de parada antes de comparar modelos.",
        "Definir umbrales numéricos de aceptación y monitorización con el piloto, no con datos sintéticos.",
        "Mantener el conjunto de prueba cerrado hasta la evaluación final y documentar cualquier reajuste como nuevo ciclo.",
    ]:
        s.append(f"- {r}")

    # 23. Referencias
    s.append("## 23. Referencias bibliográficas")
    s.append(seccion("09_bibliografia_verificada.md", "9.5 Referencias listas"))

    # 24. Anexos
    s.append("## 24. Anexos técnicos")
    anexos = [
        ("Sección 1 del protocolo", "docs/protocolo/01_analisis_proyecto.md", "Verificado"),
        ("Sección 2 del protocolo", "docs/protocolo/02_seleccion_algoritmos.md", "Verificado"),
        ("Sección 3 del protocolo", "docs/protocolo/03_protocolo_entrenamiento.md", "Verificado"),
        ("Sección 4 del protocolo", "docs/protocolo/04_validacion_optimizacion.md", "Verificado"),
        ("Sección 5 del protocolo", "docs/protocolo/05_metricas_evaluacion.md", "Verificado"),
        ("Sección 6 del protocolo", "docs/protocolo/06_implementacion_python_streamlit.md", "Verificado con obsolescencia parcial de ejemplos 3 y 5"),
        ("Sección 7 del protocolo", "docs/protocolo/07_diseno_experimental_comparativo.md", "Verificado"),
        ("Sección 8 del protocolo", "docs/protocolo/08_estructura_informe_final.md", "Verificado"),
        ("Sección 9 del protocolo", "docs/protocolo/09_bibliografia_verificada.md", "13/13 fuentes verificadas"),
        ("Siete diagramas", "entregables/PRJ-12/02_Diagramas_de_Bloques/", "SVG, PDF, PNG y Mermaid"),
        ("Configuraciones", "entregables/PRJ-12/06_Configuraciones/", "YAML/JSON propuestos"),
        ("Matrices Excel", "entregables/PRJ-12/03_Matrices_Excel/Matrices_PRJ12.xlsx", "13 hojas + matriz final"),
        ("Manifiesto de integridad", "entregables/PRJ-12/MANIFEST_SHA256.txt", "Generado al empaquetar"),
    ]
    s.append("| Anexo | Archivo | Estado |\n|---|---|---|\n" +
             "\n".join("| " + " | ".join(a) + " |" for a in anexos))
    return "\n\n".join(s) + "\n"


def documento_articulo() -> str:
    s = []
    s.append("# Propuesta de redacción científica — Materiales y métodos (PRJ-12)")
    s.append(
        f"**Proyecto:** {PRJ_TITULO} · **Fecha:** {FECHA} · "
        "**Uso:** sección de Materiales y métodos para un artículo indexado en Scopus/Web of Science."
    )
    s.append(advertencia())
    s.append(
        "> Regla de tiempo verbal: se emplea futuro o formulación de protocolo para los "
        "procedimientos no ejecutados. El pretérito se reserva para la extracción del documento "
        "PRJ, la auditoría del código, la verificación bibliográfica y las pruebas ligeras ya "
        "realizadas."
    )
    s.append("## 24.1 Diseño metodológico")
    s.append(
        "Se adoptó CRISP-DM como marco organizador y se diseñó un experimento comparativo "
        "pareado. La unidad de análisis es el lote, agrupado por unidad productiva y ordenado "
        "por año de cosecha cuando la disponibilidad de datos lo permite. La pregunta de "
        "investigación se evaluará comparando la integración de registros, geolocalización y "
        "capas ambientales frente a un registro convencional aislado, sin presuponer que la "
        "tecnología garantice la veracidad del origen."
    )
    s.append("## 24.2 Fuentes de datos")
    s.append(
        "Se utilizarán los registros operativos de SYMOS (productores, lotes, eventos, "
        "documentos y alertas) y las fuentes públicas GeoBosques, Sentinel-2 y MIDAGRI "
        "ya conectadas en el sistema. Los datos públicos aportan contexto territorial; los "
        "eventos reales de producción y transferencia requieren un conjunto piloto autorizado. "
        "Cada dataset se manifestará con identificador, licencia, SHA-256, fecha de corte y "
        "número de filas. Las etiquetas de inconsistencia provendrán de revisión experta; "
        "no se emplearán etiquetas generadas por `LATENT_WEIGHTS` como evidencia científica."
    )
    s.append("## 24.3 Análisis exploratorio de datos")
    s.append(
        "El EDA preliminar verificará estructura, tipos, claves, procedencia, calidad y "
        "licencias. El EDA detallado calculará estadísticos descriptivos por tipo de variable, "
        "correlaciones de Spearman, multicolinealidad, dependencia temporal y espacial, y "
        "visualizaciones con unidades e interpretación. Se emplearán las 27 variables canónicas "
        "de `app/ml/features.py`. El procedimiento se resume en la Figura 2."
    )
    s.append("![Figura 2](../02_Diagramas_de_Bloques/figura2_protocolo_eda.png)")
    s.append("## 24.4 Preparación y partición")
    s.append(
        "Se aplicará una partición 70 % / 15 % / 15 % con semilla 42. La estrategia será "
        "temporal cuando exista cronología y agrupada por unidad productiva, lote o celda "
        "geográfica cuando existan observaciones repetidas. El 15 % de prueba permanecerá "
        "aislado hasta la evaluación final. Toda transformación aprendida se ajustará "
        "exclusivamente con entrenamiento o con cada fold. Si un bloque indivisible impide "
        "la proporción exacta, se documentará la distribución efectiva."
    )
    s.append("## 24.5 Modelos de inteligencia artificial")
    s.append(
        "Se compararán Random Forest, XGBoost e Isolation Forest como modelos individuales, "
        "dos híbridos (RF + Isolation Forest y XGBoost + geoespacial) y un baseline de registro "
        "convencional aislado. La detección de anomalías se tratará como tarea no supervisada "
        "distinta de la clasificación. Alternativas como LightGBM, LOF y DBSCAN quedaron "
        "documentadas como descartadas por naturaleza de datos, interpretabilidad o costo."
    )
    s.append("## 24.6 Entrenamiento")
    s.append(
        "Cada modelo se entrenará con hiperparámetros iniciales declarados, semilla 42 y "
        "condiciones de parada verificables: número máximo de iteraciones, tolerancia numérica, "
        "paciencia, mejora mínima y tiempo máximo. El early stopping usará un subconjunto interno "
        "del entrenamiento o el 15 % de validación, sin contaminar el conjunto usado para "
        "estimar el rendimiento final. El procedimiento se muestra en la Figura 3."
    )
    s.append("![Figura 3](../02_Diagramas_de_Bloques/figura3_protocolo_entrenamiento.png)")
    s.append("## 24.7 Validación cruzada")
    s.append(
        "Se aplicarán Stratified K-Fold, Stratified Group K-Fold o Time Series Split según la "
        "estructura de dependencia, con K y repeticiones justificados por el tamaño del piloto. "
        "El preprocesamiento se ajustará dentro de cada fold. Se utilizarán las mismas "
        "particiones para todos los modelos y se agregarán media, mediana, desviación estándar "
        "e intervalos de confianza bootstrap, reconociendo que los folds no son independientes "
        "(Figura 4)."
    )
    s.append("![Figura 4](../02_Diagramas_de_Bloques/figura4_validacion_cruzada.png)")
    s.append("## 24.8 Optimización de hiperparámetros")
    s.append(
        "Se empleará Optuna TPE con presupuesto comparable entre modelos, poda por mediana y "
        "función objetivo basada en la métrica principal de validación cruzada. Se registrarán "
        "todas las configuraciones evaluadas y las razones de descarte. Los valores iniciales "
        "y los óptimos obtenidos se presentarán en tablas separadas (Figura 5)."
    )
    s.append("![Figura 5](../02_Diagramas_de_Bloques/figura5_optimizacion_hiperparametros.png)")
    s.append("## 24.9 Evaluación estadística")
    s.append(
        "Se formularán hipótesis globales y pareadas con α = 0,05. La selección de la prueba "
        "seguirá al diseño: Friedman o equivalente para comparación global, Wilcoxon o McNemar "
        "para comparaciones pareadas, Nemenyi o Holm para post hoc y bootstrap para intervalos. "
        "Se evaluarán supuestos cuando correspondan y se informarán tamaños del efecto e "
        "intervalos de confianza. No se interpretará la ausencia de significancia como "
        "equivalencia, ni se usarán semillas como réplicas independientes (Figura 6)."
    )
    s.append("![Figura 6](../02_Diagramas_de_Bloques/figura6_validacion_estadistica.png)")
    s.append("## 24.10 Inteligencia artificial explicable")
    s.append(
        "Se obtendrán explicaciones globales mediante importancia por permutación e importancia "
        "intrínseca, y explicaciones locales para casos individuales. SHAP se considerará cuando "
        "la dependencia esté disponible; en el entorno verificado no lo está, por lo que no se "
        "afirmará su uso. Las explicaciones se interpretarán como asociación predictiva, no como "
        "causalidad."
    )
    s.append("## 24.11 Despliegue")
    s.append(
        "El modelo seleccionado se serializará junto con su pipeline, se registrará en una "
        "Model Card y se integrará en FastAPI y Streamlit. La inferencia validará esquema y "
        "dominio, aplicará el mismo preprocesamiento del entrenamiento, presentará resultados "
        "explicables y registrará auditoría. La monitorización considerará latencia, errores, "
        "data drift, concept drift y degradación, con criterios de reentrenamiento que no "
        "supongan etiquetas inmediatas (Figura 7)."
    )
    s.append("![Figura 7](../02_Diagramas_de_Bloques/figura7_despliegue_monitoreo.png)")
    s.append(
        "**Tablas y figuras.** No se incluyen resultados experimentales en esta propuesta. "
        "Las tablas de métricas, pruebas estadísticas y comparación de modelos se completarán "
        "con el piloto autorizado; mientras tanto se registran como pendientes en el archivo "
        "`03_Matrices_Excel/Matrices_PRJ12.xlsx`."
    )
    return "\n\n".join(s) + "\n"


def _campos_diagrama(d) -> list[tuple[str, str]]:
    """Los trece campos exigidos para cada figura, reutilizados por ambos documentos."""
    return [
        ("1. Número de figura", d["numero"]),
        ("2. Título", d["titulo"]),
        ("3. Objetivo", d["objetivo"]),
        ("4. Descripción", "Flujo modular de entradas, procesos, decisiones de control, "
         "salidas y retroalimentación, con conectores direccionales y ciclos iterativos."),
        ("5. Datos de entrada", "; ".join(n.entrada for n in d["nodos"][:2])),
        ("6. Descripción detallada de los bloques", "Los bloques numerados se especifican en la tabla siguiente; "
         "cada uno transforma una entrada verificable en una salida registrada."),
        ("7. Decisiones y condiciones", "; ".join(n.control for n in d["nodos"] if n.control)),
        ("8. Datos de salida", "; ".join(n.salida for n in d["nodos"][-2:])),
        ("9. Interpretación científica", "La figura hace explícita la cadena de evidencia entre el problema, "
         "los datos, el modelo y la conclusión, de modo que cada afirmación pueda rastrearse a un artefacto."),
        ("10. Interpretación técnica", "La arquitectura es implementable con el stack verificado y separa la "
         "lógica científica de la interfaz; las rutas de retroalimentación evitan tratar el flujo como lineal."),
        ("11. Relación con el problema de investigación", "Responde a la pregunta PRJ-12 sobre la eficacia de "
         "integrar registros, geolocalización y capas ambientales, preservando la comparación con el registro aislado."),
        ("12. Relación con la implementación del software", "Los bloques se corresponden con módulos reales de "
         "backend/app y con el cliente Streamlit; los pendientes se declaran como tales."),
        ("13. Fuente o autoría", "Elaboración propia, sobre los protocolos documentados en docs/protocolo/ y el código inspeccionado."),
    ]


def _tabla_bloques(d) -> str:
    filas_bloques = []
    for n in d["nodos"]:
        proceso = n.cuerpo.replace("\n", " ").replace("|", "/")
        filas_bloques.append("| " + " | ".join([
            n.codigo, n.titulo.replace("|", "/"), n.entrada.replace("|", "/"),
            proceso, n.salida.replace("|", "/"), d["tecnica"].replace("|", "/"),
            (n.control or "—").replace("|", "/"),
        ]) + " |")
    return ("| Código del bloque | Nombre | Entrada | Proceso | Salida | Técnica o algoritmo | "
            "Control o condición |\n|---|---|---|---|---|---|---|\n" + "\n".join(filas_bloques))


def documento_interpretaciones() -> str:
    s = ["# Interpretación y especificación de los siete diagramas de bloques",
         f"**Proyecto:** PRJ-12 · **Fecha:** {FECHA} · **Fuente:** Elaboración propia.",
         "Cada figura incluye los trece campos exigidos y una tabla de especificación de bloques. "
         "Los códigos coinciden con los nodos del archivo Mermaid y de la imagen."]
    for d in DIAGRAMAS:
        cod = d["clave"]
        s.append(f"## {d['numero']}. {d['titulo']}")
        for k, v in _campos_diagrama(d):
            s.append(f"- **{k}:** {v}")
        s.append(
            f"**Archivos:** `{cod}.mmd` · `{cod}.svg` · `{cod}.pdf` · `{cod}.png` (300 dpi)."
        )
        s.append(_tabla_bloques(d))
        s.append(f"**Nota de lectura:** {d['nota']}")
    return "\n\n".join(s) + "\n"


_DETALLE_FASE = {
    "A3": "Figura 2", "A4": "Figura 2", "A5": "Figura 2", "A6": "Figura 2",
    "A8": "Figura 5", "A9": "Figura 3", "A10": "Figura 4", "A11": "Figura 5",
    "A12": "Figura 6", "A13": "Figura 6", "A14": "Figura 6", "A15": "Figura 6",
    "A17": "Figura 7", "A18": "Figura 7", "A19": "Figura 7", "A20": "Figura 7",
}


def _tabla_secuencia_metodologica() -> str:
    """Secuencia fase por fase derivada de los bloques A1-A20 de la Figura 1."""
    general = next(d for d in DIAGRAMAS if d["numero"] == "Figura 1")
    filas = []
    for n in general["nodos"]:
        filas.append("| " + " | ".join([
            n.codigo,
            n.titulo.replace("|", "/"),
            n.entrada.replace("|", "/"),
            n.cuerpo.replace("\n", " ").replace("|", "/"),
            n.salida.replace("|", "/"),
            (n.control or "—").replace("|", "/"),
            _DETALLE_FASE.get(n.codigo, "Figura 1"),
        ]) + " |")
    return ("| Orden | Fase | Entrada | Proceso | Salida | Control o condición | "
            "Figura de detalle |\n|---|---|---|---|---|---|---|\n" + "\n".join(filas))


_ENFOQUE_DIAGRAMAS = {
    "figura1_arquitectura_metodologica": (
        "Figura integradora: muestra cómo el EDA, el entrenamiento, la validación cruzada, la "
        "optimización, la validación estadística y el despliegue se encadenan sin fugar el "
        "conjunto de prueba."
    ),
    "figura2_protocolo_eda": (
        "EDA: verifica procedencia, calidad, estructura, dominio y relaciones antes de cualquier "
        "ajuste; las transformaciones aprendidas se derivan solo del entrenamiento."
    ),
    "figura3_protocolo_entrenamiento": (
        "Entrenamiento: fija semilla 42, hiperparámetros iniciales y condiciones de parada, y "
        "registra cada ensayo sin usar etiquetas sintéticas como evidencia científica."
    ),
    "figura4_validacion_cruzada": (
        "Validación cruzada: aplica K-Fold estratificado, agrupado o temporal según la estructura "
        "de dependencia, ajusta el preprocesamiento dentro de cada fold y agrega resultados."
    ),
    "figura5_optimizacion_hiperparametros": (
        "Hiperparámetros: busca configuraciones con Optuna TPE y poda por mediana, dentro del 70 % "
        "de entrenamiento, conservando un presupuesto comparable entre modelos."
    ),
    "figura6_validacion_estadistica": (
        "Pruebas estadísticas para la validación de los modelos: compara con diseño pareado, "
        "corrige por comparaciones múltiples e informa valor p, tamaño del efecto e intervalos."
    ),
    "figura7_despliegue_monitoreo": (
        "Despliegue: serializa modelo y pipeline, expone inferencia en FastAPI/Streamlit, registra "
        "auditoría y monitoriza latencia, errores y deriva con criterios de reentrenamiento."
    ),
}


def documento_diagramas() -> str:
    """Documento Word/PDF/MD centrado en los seis diagramas solicitados y el general."""
    s = [
        "# Diagramas de bloques del protocolo científico-cómputacional — PRJ-12",
        f"**Proyecto:** PRJ-12 · **Fecha:** {FECHA} · **Componentes:** EDA, entrenamiento, "
        "validación cruzada, hiperparámetros, pruebas estadísticas y despliegue · **Elaboración:** propia.",
        advertencia(),
        _bloque(
            "Este documento presenta los seis diagramas de bloques solicitados —análisis exploratorio "
            "de datos, entrenamiento, validación cruzada, optimización de hiperparámetros, pruebas "
            "estadísticas para la validación de los modelos y despliegue— junto con la Figura 1, que "
            "los integra en un único flujo trazable. La Figura 1 se incluye porque el PROMPT MAESTRO "
            "exige un diagrama general que articule todas las fases.",
            "Cada figura se incrusta en el documento e incluye los trece campos exigidos y una tabla "
            "de especificación de bloques. Los códigos de los bloques coinciden con los nodos del "
            "archivo Mermaid y con las etiquetas visibles en la imagen PNG/SVG/PDF a 300 dpi.",
            "El estado del contenido es de protocolo documentado: la partición 70 % / 15 % / 15 % "
            "con semilla 42, la agrupación o el orden temporal y el aislamiento del 15 % de prueba "
            "se respetan en todos los diagramas. No se presentan resultados experimentales "
            "definitivos: las métricas y las decisiones finales permanecen como PENDIENTE hasta "
            "disponer de etiquetas expertas autorizadas.",
        ),
        "## 1. Modelo de secuencia metodológica — fase por fase",
        _bloque(
            "La secuencia metodológica se deriva de los bloques A1 a A20 de la Figura 1 y constituye "
            "el modelo ordenado de ejecución del protocolo. Cada fase transforma una entrada "
            "verificable en una salida registrada y está sujeta a un control. El orden no es "
            "estrictamente lineal: la validación cruzada y la optimización iteran sobre el "
            "entrenamiento, y la retroalimentación de monitorización puede reiniciar un ciclo con "
            "una prueba independiente.",
            "Las fases correspondientes a los seis componentes solicitados se detallan en las "
            "figuras indicadas en la última columna; la Figura 1 conserva la visión integradora "
            "de todo el recorrido. Los nombres, entradas, procesos, salidas y controles provienen "
            "de los nodos ya verificados en `contenido.py`; no se introducen fases nuevas.",
        ),
        _tabla_secuencia_metodologica(),
        "**Lectura de la secuencia.** La partición 70 % / 15 % / 15 % se crea en A4 y el 15 % de "
        "prueba permanece aislado hasta A15; el entrenamiento (A9), la validación cruzada (A10) y "
        "la optimización (A11) operan solo dentro del 70 % de entrenamiento. La comparación "
        "estadística (A13) antecede a la congelación del modelo (A14), y el despliegue (A17) "
        "hereda el mismo pipeline validado en entrenamiento.",
        "## 2. Secuencia de figuras",
    ]
    componentes = {
        "figura1_arquitectura_metodologica": "General integrador",
        "figura2_protocolo_eda": "EDA",
        "figura3_protocolo_entrenamiento": "Entrenamiento",
        "figura4_validacion_cruzada": "Validación cruzada",
        "figura5_optimizacion_hiperparametros": "Hiperparámetros",
        "figura6_validacion_estadistica": "Pruebas estadísticas",
        "figura7_despliegue_monitoreo": "Despliegue",
    }
    filas = []
    for d in DIAGRAMAS:
        componente = componentes.get(d["clave"], d["titulo"])
        filas.append("| " + " | ".join([
            d["numero"], componente, str(len(d["nodos"])), d["objetivo"], "Protocolo; ejecución PENDIENTE",
        ]) + " |")
    s.append("| Figura | Componente | Bloques | Propósito | Estado |\n|---|---|---|---|---|\n" +
             "\n".join(filas))
    s.append(
        "Nota: la columna «Componente» identifica la fase solicitada; la Figura 1 cumple la función "
        "integradora exigida por el PROMPT MAESTRO."
    )

    for d in DIAGRAMAS:
        cod = d["clave"]
        s.append(f"## {d['numero']}. {d['titulo']}")
        s.append(f"![{d['numero']}. {d['titulo']}]({cod}.png)")
        s.append(f"**Enfoque de este bloque.** {_ENFOQUE_DIAGRAMAS.get(cod, d['objetivo'])}")
        for k, v in _campos_diagrama(d):
            s.append(f"- **{k}:** {v}")
        s.append(
            f"**Archivos:** `{cod}.mmd` · `{cod}.svg` · `{cod}.pdf` · `{cod}.png` (300 dpi)."
        )
        s.append(_tabla_bloques(d))
        s.append(f"**Nota de lectura:** {d['nota']}")

    s.append("## 3. Coherencia entre los diagramas")
    s.append(_bloque(
        "La Figura 1 sitúa a las Figuras 2 a 7 dentro de un mismo ciclo: el EDA alimenta la preparación "
        "y la partición; el entrenamiento usa esos datos con semilla y parada declaradas; la validación "
        "cruzada produce métricas internas; la optimización ajusta hiperparámetros sin tocar la prueba; "
        "las pruebas estadísticas comparan modelos sobre la misma partición; y el despliegue conserva "
        "la consistencia entre entrenamiento e inferencia.",
        "En conjunto, los siete diagramas cumplen la solicitud de bloques para EDA, entrenamiento, "
        "validación cruzada, hiperparámetros, pruebas estadísticas y despliegue, y mantienen como "
        "PENDIENTE todo resultado que requiera datos etiquetados por expertos. No se regeneraron "
        "`active_meta.json` ni figuras EDA carentes de autorización.",
    ))
    return "\n\n".join(s) + "\n"


def _features() -> list[tuple[str, str, str, str]]:
    texto = (Path(__file__).resolve().parents[2] / "backend" / "app" / "ml" / "features.py").read_text(encoding="utf-8")
    lista = re.search(r"FEATURES:\s*list\[str\]\s*=\s*\[(.*?)\]", texto, re.S).group(1)
    nombres = re.findall(r'"([^"]+)"', lista)
    items = re.findall(r'"([^"]+)":\s*\{\s*"label":\s*"([^"]*)",\s*"unit":\s*"([^"]*)",\s*"group":\s*"([^"]*)"', texto)
    metadatos = {item[0]: (item[1], item[2], item[3]) for item in items}
    return [(n, metadatos.get(n, ("", "", ""))[0], metadatos.get(n, ("", "", ""))[1],
             metadatos.get(n, ("", "", ""))[2]) for n in nombres]


def matrices() -> dict[str, list[list[str]]]:
    m: dict[str, list[list[str]]] = {}

    m["Caracterización del proyecto"] = [
        ["Campo", "Valor", "Clasificación", "Evidencia"],
        ["Código", "PRJ-12", "Explícito", PRJ_FUENTE],
        ["Título", PRJ_TITULO, "Explícito", PRJ_FUENTE],
        ["Área", PRJ_AREA, "Explícito", PRJ_FUENTE],
        ["Problema científico", "Información fragmentada y difícil de verificar en cadenas productivas", "Explícito", PRJ_FUENTE],
        ["Pregunta", "¿La integración permite identificar inconsistencias con mayor eficacia que el registro aislado?", "Explícito", PRJ_FUENTE],
        ["Novedad", "Verificación de registros + riesgo geoespacial; blockchain no presupuesto", "Explícito", PRJ_FUENTE],
        ["Arquitectura", "React, FastAPI, PostgreSQL/PostGIS, QR, validación, auditoría", "Explícito", PRJ_FUENTE],
        ["Módulos", "Productores, lotes, eventos, geolocalización, documentos, riesgo, QR, auditoría", "Explícito", PRJ_FUENTE],
        ["Fuentes", "Geobosques, Sentinel, MIDAGRI; piloto autorizado requerido", "Explícito", PRJ_FUENTE],
        ["Evaluación", "Trazabilidad completa, inconsistencias conocidas, tiempo de verificación, precisión de alertas", "Explícito", PRJ_FUENTE],
        ["Impacto / viabilidad / riesgo", "Transparencia y verificabilidad / media / veracidad del origen no garantizada", "Explícito", PRJ_FUENTE],
        ["Unidad de análisis", "Lote; agrupación por unidad productiva y año de cosecha", "Inferido", "backend/app/ml/split.py"],
        ["Etiqueta", "Revisión experta (pendiente)", "Pendiente", "backend/ml_artifacts/real_labels.csv.example"],
    ]

    m["Diccionario de datos"] = [["Variable", "Etiqueta", "Unidad", "Grupo", "Tipo", "Estado"]]
    for nombre, etiqueta, unidad, grupo in _features():
        tipo = "0/1" if unidad == "0/1" else ("0-1" if unidad == "0-1" else "numérica")
        m["Diccionario de datos"].append([nombre, etiqueta, unidad, grupo, tipo, "Verificada en código"])
    m["Diccionario de datos"].append(["inconsistencia", "Etiqueta objetivo de revisión experta", "0/1", "objetivo", "binaria", "PENDIENTE: actualmente sintética en active_meta.json"])
    m["Diccionario de datos"].append(["farm_unit_id / producer_id", "Clave de agrupación recomendada", "identificador", "clave", "texto", "PENDIENTE: ampliar build_feature_frame"])

    m["Selección de modelos"] = [
        ["Modelo", "Familia", "Aprendizaje", "Justificación", "Estado", "Evidencia"],
        ["Random Forest", "Ensemble de árboles", "Supervisado", "Robusto, interpretable, tolera desbalance", "Candidato implementado", "backend/app/ml/train.py"],
        ["XGBoost", "Gradient boosting", "Supervisado", "Alto rendimiento tabular; regularización", "Candidato implementado", "backend/app/ml/train.py"],
        ["Isolation Forest", "Aislamiento", "No supervisado", "Detecta eventos atípicos sin etiquetas", "Candidato implementado", "backend/app/ml/train.py"],
        ["Híbrido RF + Isolation Forest", "Combinación", "Mixto", "Combina señal supervisada y anomalía", "Candidato implementado", "backend/app/ml/train.py"],
        ["Híbrido XGBoost + geoespacial", "Combinación", "Supervisado", "Integra variables ambientales del PRJ", "Candidato operativo (demostrativo)", "active_meta.json:2-3,27"],
        ["Baseline registro aislado", "Regla determinista", "No supervisado", "Contrasta la integración frente al registro convencional", "Pendiente de ejecución", "docs/protocolo/07 §7.3"],
        ["LightGBM / LOF / DBSCAN", "Alternativas", "Mixto", "Evaluadas y descartadas por datos, interpretabilidad o costo", "No incorporadas", "docs/protocolo/02 §2.2.2"],
    ]

    m["Parámetros iniciales"] = [
        ["Modelo", "Parámetro o hiperparámetro", "Valor inicial", "Dominio permitido", "Unidad", "Justificación", "Efecto esperado"],
        ["RF", "n_estimators", "300", "100-600", "árboles", "Estabilidad sin costo excesivo", "Reduce varianza"],
        ["RF", "max_depth", "null", "3-12", "niveles", "Control de sobreajuste", "Profundidad libre en la base"],
        ["RF", "min_samples_leaf", "1", "1-20", "observaciones", "Regularización", "Suaviza particiones"],
        ["RF", "class_weight", "balanced_subsample", "balanced / None", "modo", "Desbalance de clases", "Favorece clase minoritaria"],
        ["XGBoost", "n_estimators", "300", "100-600", "árboles", "Valor de la línea actual", "Más capacidad de ajuste"],
        ["XGBoost", "max_depth", "4", "2-8", "niveles", "Control de complejidad", "Limita interacciones"],
        ["XGBoost", "learning_rate", "0.12", "0.01-0.3 (log)", "tasa", "Compromiso velocidad/precisión", "Convergencia más rápida"],
        ["XGBoost", "subsample / colsample_bytree", "0.9 / 0.9", "0.6-1.0", "fracción", "Regularización estocástica", "Reduce sobreajuste"],
        ["Isolation Forest", "n_estimators", "200", "100-500", "árboles", "Estabilidad de scores", "Anomalías más estables"],
        ["Isolation Forest", "contamination", "auto", "auto / 0-0.5", "fracción", "Sin etiquetas confiables", "Evita fijar tasa inventada"],
        ["Semilla global", "random_state", "42", "entero", "semilla", "Referencia del PROMPT", "Reproducibilidad"],
    ]

    m["Condiciones de parada"] = [
        ["Modelo", "Condición", "Métrica monitorizada", "Umbral/regla", "Estado"],
        ["RF", "Máximo de estimadores", "n_estimators", "300 (inicial)", "Declarada; ejecución pendiente"],
        ["XGBoost", "Early stopping", "F1 de validación interna", "patience=20, min_delta=0.001", "Propuesta; ejecución pendiente"],
        ["XGBoost", "Convergencia numérica", "Pérdida", "tol=1e-4", "Propuesta; ejecución pendiente"],
        ["Isolation Forest", "Máximo de estimadores", "n_estimators", "200", "Declarada; ejecución pendiente"],
        ["Híbridos", "Estabilidad de fusión", "F1 de CV", "Sin mejora en 2 repeticiones", "Propuesta; ejecución pendiente"],
        ["Optuna", "Presupuesto", "Objetivo TPE", "50 ensayos o 1800 s", "Propuesta; ejecución pendiente"],
        ["Global", "Tiempo máximo", "Duración del experimento", "Definir con el piloto", "PENDIENTE"],
    ]

    m["Validación cruzada"] = [
        ["Dominio", "Técnica", "K", "Repeticiones", "Semillas", "Métrica principal", "Preproceso", "Estado"],
        ["Tabular agrupada", "StratifiedGroupKFold", "5", "2", "42, 123, 2026", "F1", "fit dentro del fold", "Diseñada; pendiente de ejecución"],
        ["Tabular temporal", "TimeSeriesSplit", "5", "1", "42", "F1", "fit dentro del fold", "Diseñada; pendiente de ejecución"],
        ["Imágenes", "GroupKFold estratificado", "5", "1", "42", "F1 macro", "aumento dentro del fold", "Documentado en artículo Q1"],
        ["Agregación", "Media, mediana, DE, IC bootstrap", "—", "—", "—", "F1", "—", "Definida; folds no independientes"],
    ]

    m["Espacios de búsqueda"] = [
        ["Modelo", "Hiperparámetro", "Valor inicial", "Espacio de búsqueda", "Distribución", "Escala", "Justificación"],
        ["RF", "n_estimators", "300", "100-600", "Uniform", "Lineal", "Costo acotado"],
        ["RF", "max_depth", "null", "3-12", "Uniform enteros", "Lineal", "Control de profundidad"],
        ["RF", "min_samples_leaf", "1", "1-20", "Uniform enteros", "Lineal", "Regularización"],
        ["XGBoost", "n_estimators", "300", "100-600", "Uniform enteros", "Lineal", "Presupuesto comparable"],
        ["XGBoost", "max_depth", "4", "2-8", "Uniform enteros", "Lineal", "Evita sobreajuste"],
        ["XGBoost", "learning_rate", "0.12", "0.01-0.3", "LogUniform", "Logarítmica", "Sensibilidad en escala baja"],
        ["XGBoost", "subsample", "0.9", "0.6-1.0", "Uniform", "Lineal", "Regularización estocástica"],
        ["Optuna", "n_trials", "—", "50", "Fijo", "—", "Presupuesto comparable entre modelos"],
        ["Optuna", "pruner", "—", "MedianPruner", "Fijo", "—", "Descarta ensayos poco prometedores"],
    ]

    m["Métricas"] = [
        ["Métrica", "Definición / fórmula", "Unidad", "Dirección", "Uso en PRJ-12", "Estado"],
        ["Accuracy", "(TP+TN)/(TP+TN+FP+FN)", "0-1", "Maximizar", "Informativa solo con clases equilibradas", "Demostrativa / pendiente real"],
        ["Precision", "TP/(TP+FP)", "0-1", "Maximizar", "Coste de alertas falsas", "Demostrativa / pendiente real"],
        ["Recall", "TP/(TP+FN)", "0-1", "Maximizar", "Detección de inconsistencias", "Demostrativa / pendiente real"],
        ["F1-score", "2·P·R/(P+R)", "0-1", "Maximizar", "Métrica principal", "Demostrativa / pendiente real"],
        ["ROC-AUC", "Área bajo curva ROC", "0-1", "Maximizar", "Ranking de riesgo", "Demostrativa / pendiente real"],
        ["PR-AUC", "Área bajo curva precisión-recall", "0-1", "Maximizar", "Clases desbalanceadas", "Demostrativa / pendiente real"],
        ["FPR", "FP/(FP+TN)", "0-1", "Minimizar", "Anomalías y alertas", "Demostrativa / pendiente real"],
        ["Tiempo de verificación", "Tiempo por lote", "segundos", "Minimizar", "Indicador PRJ", "Pendiente de medición"],
        ["Trazabilidad completa", "Lotes con evidencia completa / lotes", "0-1", "Maximizar", "Indicador PRJ", "Pendiente de piloto"],
        ["Precisión de alertas ambientales", "Alertas correctas / alertas emitidas", "0-1", "Maximizar", "Indicador PRJ", "Pendiente de experto"],
    ]

    m["Pruebas estadísticas"] = [
        ["Prueba", "Objetivo", "H0", "H1", "Supuestos", "Estadístico", "α", "Unidad experimental", "Corrección", "Tamaño del efecto", "Librería", "Estado"],
        ["Friedman", "Comparación global de modelos", "Rendimientos iguales", "Al menos uno difiere", "Bloques pareados", "χ² de rangos", "0.05", "Lote/grupo", "Post hoc Nemenyi", "Kendall W", "scipy.stats", "Protocolo definido; resultados pendientes"],
        ["Wilcoxon pareado", "Dos modelos, misma partición", "Diferencias simétricas", "Diferencia sistemática", "Diferencias pareadas", "W", "0.05", "Lote/grupo", "Holm", "Cliff delta", "scipy.stats", "Protocolo definido"],
        ["McNemar exacto", "Dos clasificadores, mismos casos", "b=c", "b≠c", "Emparejamiento", "Binomial", "0.05", "Lote", "Holm", "Diferencia absoluta", "statsmodels", "Demostrativo b=1,c=1,p=1.0"],
        ["DeLong", "Comparar ROC correlacionadas", "AUC iguales", "AUC distintos", "Curvas del mismo conjunto", "Z", "0.05", "Lote", "Holm", "ΔAUC", "scipy/statsmodels", "Propuesta; no ejecutada"],
        ["Bootstrap pareado", "IC de métricas y diferencias", "—", "—", "Remuestreo por bloque", "Percentiles", "IC 95%", "Grupo/bloque", "—", "IC y Δ", "numpy", "Propuesta; no ejecutada"],
        ["Shapiro-Wilk / Levene", "Evaluar supuestos", "Normalidad / varianzas iguales", "Incumplimiento", "Diseño aplicable", "W / F", "0.05", "Residuos o diferencias", "—", "—", "scipy.stats", "Solo si corresponde al diseño"],
    ]

    m["Selección del modelo óptimo"] = [
        ["Criterio", "Peso propuesto", "Dirección", "Justificación", "Estado"],
        ["F1 en validación", "0.30", "Maximizar", "Métrica principal", "Pendiente de datos reales"],
        ["ROC-AUC / PR-AUC", "0.15", "Maximizar", "Calidad de ranking", "Pendiente de datos reales"],
        ["Estabilidad CV", "0.15", "Minimizar DE", "Generalización", "Pendiente de datos reales"],
        ["Significancia y tamaño del efecto", "0.15", "Favorable", "Evita diferencias triviales", "Pendiente de datos reales"],
        ["Interpretabilidad", "0.10", "Favorable", "Auditoría del PRJ", "Criterio cualitativo"],
        ["Tiempo de entrenamiento e inferencia", "0.10", "Minimizar", "Viabilidad operativa", "Pendiente de medición"],
        ["Complejidad y despliegue", "0.05", "Minimizar", "Mantenimiento", "Criterio cualitativo"],
        ["Análisis de sensibilidad", "—", "Obligatorio", "Verificar robustez de pesos", "Propuesto"],
        ["Candidato operativo actual", "—", "—", "hybrid_xgb_geo sobre etiqueta sintética", "No es selección científica"],
    ]

    m["Despliegue"] = [
        ["Componente", "Especificación", "Librería/servicio", "Control", "Estado"],
        ["Preparación del modelo", "Ajuste final y validación 15%", "scikit-learn / XGBoost", "Criterios previamente definidos", "Pendiente"],
        ["Serialización", "Modelo + pipeline + versión + hash", "joblib", "Artefacto inmutable", "Arquitectura documentada"],
        ["Model Card", "Uso previsto, métricas, límites", "Markdown", "Revisión experta", "Pendiente"],
        ["Carga", "FastAPI y Streamlit", "FastAPI / Streamlit", "Mismo preprocesamiento", "Implementado"],
        ["Validación de entradas", "27 variables, dominio y rangos", "Pydantic", "Rechazo de inválidos", "Parcial"],
        ["Inferencia y XAI", "Etiqueta, probabilidad, importancia", "app/ml/service.py", "Sin causalidad automática", "Parcial"],
        ["Auditoría", "Log, reporte, QR y procedencia", "log_event", "Protección comercial", "Implementado"],
        ["Monitorización", "Latencia, drift, degradación", "Pendiente de instrumentar", "Umbrales por definir", "Pendiente"],
        ["Rollback", "Versión anterior del artefacto", "Repositorio de modelos", "Registro de cambio", "Diseñado"],
    ]

    m["Trazabilidad"] = [
        ["Objetivo o requerimiento PRJ", "Técnica o procedimiento", "Protocolo", "Diagrama", "Módulo del software", "Métrica o evidencia", "Sección del artículo", "Estado"],
        ["Pregunta de investigación", "Diseño comparativo pareado", "Informe §4-5", "Figura 1", "Documento PRJ", "Ficha de caracterización", "24.1", "Documentado"],
        ["Contexto territorial", "EDA y fuentes oficiales", "Informe §7", "Figura 2", "app/ml/features.py; API EDA", "Figuras y dictamen", "24.3", "Documentado"],
        ["Detección de inconsistencias", "Clasificación supervisada", "Informe §6, §9", "Figura 3", "app/ml/train.py; labels.py", "F1 y ROC-AUC pendientes", "24.5-24.6", "Código preparado"],
        ["Eventos atípicos", "Detección de anomalías", "Informe §13", "Figura 3", "Isolation Forest", "FPR y PR-AUC pendientes", "24.5", "Código preparado"],
        ["Anti-fuga", "Partición 70/15/15 y CV", "Informe §8, §11", "Figura 1, 4", "app/ml/split.py", "split_indices.json", "24.4, 24.7", "Implementado y verificado"],
        ["Comparación de modelos", "Pruebas pareadas", "Informe §14", "Figura 6", "eval_metrics.py", "p, efecto e IC pendientes", "24.9", "Diseñado"],
        ["Selección", "Matriz multicriterio", "Informe §15", "Figura 1", "active_meta.json", "Criterios predefinidos", "Resultados", "Diseñado"],
        ["Explicabilidad", "Importancia y PDP", "Informe §16", "Figura 7", "app/ml/service.py", "Explicaciones locales", "24.10", "Parcial"],
        ["Despliegue", "FastAPI + Streamlit", "Informe §17", "Figura 7", "backend/app; streamlit_app.py", "Latencia y drift pendientes", "24.11", "Parcial"],
        ["Auditoría", "Bitácora y hashes", "Informe §18", "Figura 1", "MANIFEST_SHA256.txt", "Manifiesto", "24.2", "Generado"],
    ]

    m["Registro de experimentos"] = [
        ["experimento_id", "fecha", "dataset_id", "dataset_sha256", "codigo_version", "semilla", "etiqueta_origen", "modelo", "configuracion", "fold", "metrica_principal", "tiempo_s", "condicion_parada", "estado"],
        ["PENDIENTE", "PENDIENTE", "PENDIENTE", "PENDIENTE", "PENDIENTE", "42", "revision_experta", "PENDIENTE", "PENDIENTE", "PENDIENTE", "PENDIENTE", "PENDIENTE", "PENDIENTE", "Sin ejecutar con datos reales"],
    ]
    m["Matriz final de cumplimiento"] = matriz_cumplimiento()
    return m


def checklist_corregido() -> str:
    filas = [
        (1, 1, "Resultados esperados mediante IA", "Implementado y verificado", "docs/protocolo/01 §1.6", "Descripción de resultados esperados, no resultados observados."),
        (2, 1, "Posibles tareas de aprendizaje automático", "Implementado y verificado", "docs/protocolo/01 §1.7", "Clasificación, anomalías y geoespacial diferenciadas."),
        (3, 1, "No presuponer etiqueta; limitaciones y datos adicionales", "Implementado y verificado", "docs/protocolo/01 §1.8; active_meta.json:27", "Etiqueta sintética declarada; piloto pendiente."),
        (4, 2, "Evaluar LightGBM, LOF, DBSCAN u otros", "Implementado parcialmente", "docs/protocolo/02 §2.2.2", "Evaluación documentada; no implementados."),
        (5, 2, "Justificación por naturaleza, etiquetas, interpretabilidad, coste y sobreajuste", "Implementado y verificado", "docs/protocolo/02 §2.1", "Criterios explícitos."),
        (6, 2, "Modelo principal y alternativas por tarea", "Implementado parcialmente", "docs/protocolo/02 §2.4-2.5", "Selección demostrativa; requiere repetir con etiquetas reales."),
        (7, 3, "Distribución 70 % / 15 % / 15 %", "Implementado y verificado", "backend/app/ml/split.py; docs/protocolo/03 §3.1", "Código comprobado con pruebas ligeras; sin ejecución real."),
        (8, 3, "Partición agrupada o temporal", "Implementado y verificado", "backend/app/ml/split.py", "Tres modos verificados; falta clave de unidad productiva en features."),
        (9, 3, "Evitar fugas en la línea tabular", "Implementado parcialmente", "train.py; split.py; docs/protocolo/03 §3.6", "Código preparado; evaluación final no ejecutada."),
        (10, 3, "Fichas por modelo", "Implementado y verificado", "docs/protocolo/03 §3.4", "Entradas, target y preproceso documentados."),
        (11, 3, "Parámetros, pérdida, convergencia y parada", "Implementado parcialmente", "docs/protocolo/03 §3.5; 04 §4.5", "Valores iniciales y reglas definidas; ejecución pendiente."),
        (12, 3, "Prevención de sobreajuste y clases desbalanceadas", "Implementado parcialmente", "docs/protocolo/03 §3.6; 05_optimizacion.yaml", "Mecanismos propuestos, no validados con datos reales."),
        (13, 3, "No confundir anomalía con clasificación", "Implementado y verificado", "docs/protocolo/02 §2.2; 05 §5.3", "Tareas separadas explícitamente."),
        (14, 4, "CV declarada y justificada", "Implementado y verificado", "docs/protocolo/04 §4.2-4.3", "K y técnica justificados."),
        (15, 4, "Stratified / Group / Time Series", "Implementado parcialmente", "docs/protocolo/04 §4.3; 04_validacion_cruzada.yaml", "Diseño documentado; CV completa no ejecutada."),
        (16, 4, "Tabla inicial / rango / óptimo esperado", "Implementado y verificado", "docs/protocolo/04 §4.5", "Óptimo esperado declarado como a obtenerse."),
        (17, 5, "Regresión con descarte documentado", "Implementado y verificado", "docs/protocolo/05 §5.2", "Métricas definidas y tarea descartada."),
        (18, 5, "FPR como métrica nominal de anomalía", "Implementado y verificado", "docs/protocolo/05 §5.3", "Definido."),
        (19, 5, "Métricas geo y precisión de alertas", "Implementado parcialmente", "docs/protocolo/05 §5.4", "Precisión de alertas requiere revisión experta."),
        (20, 5, "Indicadores PRJ-12 instrumentados", "Implementado parcialmente", "docs/protocolo/05 §5.5", "Tiempo de verificación y alertas sin medición real."),
        (21, 5, "Evaluación final solo con el 15 % de prueba", "Implementado parcialmente", "backend/app/ml/train.py; docs/protocolo/05 §5.6", "Código preparado; no ejecutado."),
        (22, 6, "GeoPandas / Rasterio / PyProj / LightGBM", "No implementado", "docs/protocolo/06 §6.1; 02 §2.2.2", "No instalados o descartados; se documenta en lugar de afirmar uso."),
        (23, 6, "Ejemplos de código 1–9 comentados", "Implementado parcialmente", "docs/protocolo/06 §6.5", "Ejemplos 3 y 5 estaban propuestos; luego implementados en split.py/labels.py."),
        (24, 6, "Integración Streamlit del protocolo tabular", "Implementado parcialmente", "docs/protocolo/06 §6.6; streamlit_app.py", "Cliente real; pestaña experimental no verificada."),
        (25, 7, "Modelo de referencia", "Implementado parcialmente", "docs/protocolo/07 §7.3", "Propuesto; sin ejecución."),
        (26, 7, "Estabilidad con holdout agrupado/temporal", "Implementado parcialmente", "docs/protocolo/07 §7.8; split.py", "Partición lista; estabilidad no medida."),
        (27, 7, "Interpretabilidad SHAP o alternativa", "Implementado parcialmente", "docs/protocolo/07 §7.6.2; 06 §6.5", "SHAP no instalado; alternativa documentada."),
        (28, 7, "Demostrar mejora frente al registro aislado", "Pendiente de verificación", "docs/protocolo/07 §7.7", "Sin etiquetas expertas ni prueba final."),
        (29, 8, "Informe final con 24 apartados", "Implementado y verificado", "entregables/PRJ-12/01_Informe_Tecnico_Cientifico/", "DOCX, PDF y Markdown generados."),
        (30, 8, "Bibliografía verificable", "Implementado y verificado", "docs/protocolo/09_bibliografia_verificada.md", "13/13 fuentes; DOI McNemar corregido."),
        (31, "General", "No inventar datasets, variables ni métricas", "Implementado y verificado", "active_meta.json:27; registro de experimentos", "Resultados reales marcados PENDIENTE."),
        (32, "General", "No igualar anomalía y clasificación", "Implementado y verificado", "docs/protocolo/02 §2.2; 05 §5.3", "Regla aplicada."),
        (33, "General", "Evitar fuga entre train, validación y prueba", "Implementado parcialmente", "split.py; train.py", "Preparado y comprobado; pendiente de ejecución real."),
        (34, "General", "Conjunto piloto autorizado", "Pendiente de verificación", "backend/ml_artifacts/real_labels.csv.example", "No existe archivo de etiquetas reales."),
        (35, "General", "Justificación científica de cada decisión", "Implementado y verificado", "docs/protocolo/01-09", "Criterios y evidencia por sección."),
        (36, "General", "Referencias y documentación técnica verificables", "Implementado y verificado", "docs/protocolo/09; docs/prj12/README.md", "Fuentes y código inspeccionado."),
    ]
    s = ["# Checklist maestro corregido — estados verificados PRJ-12",
         f"**Fecha:** {FECHA} · **Criterio:** un estado solo se eleva si existe evidencia inspeccionable.",
         "> Corrección: el listado anterior marcaba todos los requerimientos como «✅ Implementado». "
         "Esa afirmación no era sostenible para los conceptos propuestos, las ejecuciones no realizadas "
         "o los datos no autorizados. Se sustituye por estados verificables y su evidencia.",
         "| # | Sección | Requerimiento | Estado real | Evidencia | Observación |",
         "|---|---|---|---|---|---|"]
    s.extend("| " + " | ".join(str(x) for x in f) + " |" for f in filas)
    return "\n".join(s) + "\n"
