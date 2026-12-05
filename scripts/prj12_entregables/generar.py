# -*- coding: utf-8 -*-
"""Genera el paquete completo de entregables PRJ-12 (sin entrenar modelos)."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from contenido import (CONFIGS, CONFIGS_JSON, DIAGRAMAS, FECHA, OUT, ROOT,
                       matriz_cumplimiento, seccion)
sys.path.insert(1, str(ROOT / ".pylibs"))
from documentos import (checklist_corregido, documento_articulo,
                        documento_diagramas, documento_informe,
                        documento_interpretaciones, matrices)
from render import (docx_desde_markdown, diagrama_imagenes, diagrama_mermaid,
                    diagrama_mermaid_formas, empaquetar, escribir_xlsx,
                    pdf_desde_markdown)
from informe_diagramas_pj12 import (ARCHIVOS, FORMAS, TITULO, generar_markdown)

CARPETAS = [
    "01_Informe_Tecnico_Cientifico", "02_Diagramas_de_Bloques",
    "03_Matrices_Excel", "04_Metodologia_Articulo_Cientifico",
    "05_Especificaciones_Implementacion", "06_Configuraciones", "07_Referencias",
    "08_Informe_Diagramas_Bloques_Metodologia_IA",
]


def escribir(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    print("  escrito", ruta.relative_to(OUT))


def especificaciones() -> str:
    s = [
        "# Especificaciones para la implementación — PRJ-12",
        f"**Fecha:** {FECHA} · **Estado:** arquitectura verificada y protocolos propuestos; ejecución con etiquetas reales pendiente.",
        "",
        "## 1. Objetivo y principios",
        "Separar la interfaz de usuario de la lógica científica, conservar un único constructor de "
        "características para entrenamiento e inferencia, y registrar cada transformación, semilla "
        "y configuración en una bitácora auditable.",
        "",
        "## 2. Arquitectura por capas",
        seccion("06_implementacion_python_streamlit.md", "6.2 Arquitectura por capas"),
        "",
        "## 3. Estructura de directorios",
        seccion("06_implementacion_python_streamlit.md", "6.3 Estructura de carpetas"),
        "",
        "## 4. Guardado y carga de artefactos",
        seccion("06_implementacion_python_streamlit.md", "6.4 Guardado y carga de modelos"),
        "",
        "## 5. Flujo funcional (pseudocódigo)",
        "```python",
        "# 1) Preparación de datos y etiquetas — sin caer a etiquetas sintéticas",
        "frame = build_feature_frame(db)              # 27 variables canónicas",
        "y = load_real_labels(                        # app/ml/labels.py",
        "    Path('backend/ml_artifacts/real_labels.csv'),",
        "    expected_index=frame['plot_id'],",
        ")                                             # falla si el archivo es inválido",
        "",
        "# 2) Partición 70/15/15 con prueba aislada",
        "idx = split_70_15_15(                        # app/ml/split.py",
        "    frame, strategy='temporal_grouped', seed=42, groups='farm_unit_id',",
        ")                                             # guarda split_indices.json",
        "",
        "# 3) Modelado, CV y optimización SOLO dentro del 70 %",
        "for name, model in MODELS.items():",
        "    for trial in optuna_tpe(space[name], n_trials=50):",
        "        scores = grouped_cv(model, idx['train'], k=5, seed=42)",
        "        study.tell(trial, objective=mean(scores['f1']))",
        "best = study.best_params                      # óptimo experimental",
        "",
        "# 4) Selección en validación y evaluación final independiente",
        "chosen = select_on_validation(candidates, idx['val'], criteria=WEIGHTS)",
        "final_metrics = evaluate(chosen, idx['test']) # una sola apertura de prueba",
        "save_artifact(chosen, pipeline, final_metrics, audit_record)",
        "```",
        "",
        "## 6. Dependencias y controles",
        "| Módulo | Librería | Control principal | Manejo de excepción |",
        "|---|---|---|---|",
        "| Features | pandas, SQLAlchemy | Orden canónico de 27 variables | Error si falta una variable |",
        "| Etiquetas | pandas | Cobertura y dominio 0/1 | Error; nunca usa LATENT_WEIGHTS |",
        "| Partición | NumPy, scikit-learn | Sin grupos compartidos; proporción efectiva | Error si el grupo es ambiguo |",
        "| Entrenamiento | scikit-learn, XGBoost | Semilla y condiciones de parada | Registro y aborto del ensayo |",
        "| Optimización | Optuna | Presupuesto y poda | Persistencia parcial del study |",
        "| Evaluación | SciPy, NumPy | Prueba cerrada hasta el final | Rechazo de métricas incompletas |",
        "| API | FastAPI, Pydantic | Esquema de entrada | 422 con detalle |",
        "| Cliente | Streamlit | Consistencia con API | Mensaje de error sin inventar datos |",
        "",
        "## 7. Configuraciones entregadas",
        "| Archivo | Propósito | Estado |",
        "|---|---|---|",
    ]
    for nombre in CONFIGS:
        s.append(f"| `06_Configuraciones/{nombre}` | Configuración declarada | Propuesta |")
    s.append("| `06_Configuraciones/08_registro_experimentos.json` | Bitácora de experimentos | PENDIENTE de ejecución |")
    s.extend([
        "",
        "## 8. Criterios de aceptación del software",
        "- El loader de etiquetas rechaza dominio inválido, cobertura incompleta y `plot_id` duplicado.",
        "- La partición no comparte grupos entre subconjuntos y documenta la proporción efectiva.",
        "- El preprocesamiento se ajusta dentro de cada fold y se reutiliza idéntico en inferencia.",
        "- El conjunto de prueba solo se evalúa una vez, tras congelar la configuración.",
        "- Ningún artefacto de métricas se regenera sin etiquetas expertas autorizadas.",
        "",
        "## 9. Observación sobre ejemplos del protocolo",
        "Los ejemplos 3 y 5 de `docs/protocolo/06_implementacion_python_streamlit.md` se marcaron "
        "originalmente como *Propuesto*. Tras la auditoría se implementaron `backend/app/ml/labels.py`, "
        "`backend/app/ml/split.py` y su integración en `backend/app/ml/train.py`; se comprobaron con "
        "pruebas ligeras de sintaxis, importación, partición y validación, sin entrenamiento.",
        "",
        "## 10. Reproducibilidad",
        seccion("06_implementacion_python_streamlit.md", "6.7 Reproducibilidad y comandos"),
    ])
    return "\n".join(s) + "\n"


def readme_paquete() -> str:
    return "\n".join([
        "# PRJ-12 — Paquete consolidado de entregables",
        "",
        f"**Fecha:** {FECHA} · **Fuente obligatoria:** `docs/referencias/prj-12-extraido.txt`, verificada contra el `.docx` adjunto el 28/11/2026.",
        "",
        "> Este paquete diseña y documenta el protocolo científico-cómputacional. No ejecuta entrenamientos, no regenera `active_meta.json` y no inventa resultados. Las etiquetas expertas y el dataset tabular real están pendientes; por eso los resultados experimentales figuran como PENDIENTE.",
        "",
        "| Carpeta | Contenido |",
        "|---|---|",
        "| 01_Informe_Tecnico_Cientifico | Informe de 24 apartados en DOCX, PDF y Markdown |",
        "| 02_Diagramas_de_Bloques | 7 diagramas en Mermaid, SVG, PDF y PNG (300 dpi) + interpretaciones y especificación de bloques + documento Word/PDF/MD con imágenes incrustadas (`Diagramas_Bloques_PRJ12.docx`) |",
        "| 03_Matrices_Excel | 13 hojas exigidas + matriz final de cumplimiento |",
        "| 04_Metodologia_Articulo_Cientifico | Materiales y_methods en DOCX y Markdown, con figuras |",
        "| 05_Especificaciones_Implementacion | Arquitectura, pseudocódigo, dependencias y criterios de aceptación |",
        "| 06_Configuraciones | YAML/JSON de dataset, partición, entrenamiento, CV, optimización, estadística y despliegue |",
        "| 07_Referencias | Bibliografía verificada y documento PRJ extraído |",
        "| 08_Informe_Diagramas_Bloques_Metodologia_IA | Informe técnico PJ12 con siete diagramas con formas, código Mermaid, descripción A–G, auditoría y matriz de correspondencia (`Informe_Diagramas_Bloques_Metodologia_IA_PJ12.docx`) |",
        "| MANIFEST_SHA256.txt | Hash de integridad de cada archivo |",
        "| 00_Matriz_Final_Cumplimiento.md | Matriz Requisito / Estado / Evidencia / Observaciones |",
        "",
        "## Uso seguro",
        "1. No reemplazar `backend/ml_artifacts/active_meta.json` ni las figuras EDA sin etiquetas reales.",
        "2. Obtener `backend/ml_artifacts/real_labels.csv` de revisión experta autorizada.",
        "3. Completar `06_Configuraciones/01_dataset_manifest.yaml` con hash y versión del dataset.",
        "4. Solo entonces ejecutar `python -m app.ml.train --require-real-labels` y revisar `split_indices.json`.",
        "",
        "## Autoría",
        "Elaboración propia sobre evidencia verificable del repositorio SYMOS y el documento PRJ-12.",
    ]).replace("Materiales y_methods", "Materiales y métodos")


def main() -> None:
    for carpeta in CARPETAS:
        (OUT / carpeta).mkdir(parents=True, exist_ok=True)
    print("Raíz de entregables:", OUT)

    # Documentos Markdown fuente
    informe_md = OUT / "01_Informe_Tecnico_Cientifico" / "Informe_Tecnico_PRJ12.md"
    articulo_md = OUT / "04_Metodologia_Articulo_Cientifico" / "Metodologia_Articulo_PRJ12.md"
    escribir(informe_md, documento_informe())
    escribir(articulo_md, documento_articulo())
    escribir(OUT / "02_Diagramas_de_Bloques" / "Interpretaciones_y_especificacion.md",
             documento_interpretaciones())
    diagramas_md = OUT / "02_Diagramas_de_Bloques" / "Diagramas_Bloques_PRJ12.md"
    escribir(diagramas_md, documento_diagramas())
    informe_pj12_md = OUT / "08_Informe_Diagramas_Bloques_Metodologia_IA" / (
        "Informe_Diagramas_Bloques_Metodologia_IA_PJ12.md")
    escribir(informe_pj12_md, generar_markdown())
    escribir(OUT / "05_Especificaciones_Implementacion" / "Especificaciones_Implementacion_PRJ12.md",
             especificaciones())
    matriz = matriz_cumplimiento()
    matriz_md = [matriz[0], ["---"] * len(matriz[0]), *matriz[1:]]
    escribir(OUT / "00_Matriz_Final_Cumplimiento.md",
             "# Matriz final de cumplimiento — PRJ-12\n\n**Fecha:** " + FECHA +
             "\n\nEstados: Cumple · Cumple parcialmente · Pendiente · No aplicable.\n\n" +
             "\n".join("| " + " | ".join(f) + " |" for f in matriz_md) + "\n")
    escribir(OUT / "README.md", readme_paquete())

    # DOCX y PDF
    print("Renderizando DOCX/PDF…")
    docx_desde_markdown(informe_md.with_suffix(".docx"), "Informe técnico-científico PRJ-12", True, informe_md)
    pdf_desde_markdown(informe_md.with_suffix(".pdf"), "Informe técnico-científico PRJ-12", True, informe_md)
    docx_desde_markdown(articulo_md.with_suffix(".docx"), "Metodología para el artículo PRJ-12", False, articulo_md)
    pdf_desde_markdown(articulo_md.with_suffix(".pdf"), "Metodología para el artículo PRJ-12", False, articulo_md)
    print("  DOCX/PDF listos")

    # Diagramas
    print("Generando siete diagramas en cuatro formatos…")
    dest = OUT / "02_Diagramas_de_Bloques"
    for d in DIAGRAMAS:
        escribir(dest / f"{d['clave']}.mmd", diagrama_mermaid(d))
        diagrama_imagenes(d, dest)
        print("  diagrama", d["clave"])

    print("Generando siete diagramas con formas para el informe PJ12…")
    dest_pj12 = OUT / "08_Informe_Diagramas_Bloques_Metodologia_IA"
    for numero, d in enumerate(DIAGRAMAS, 1):
        nombre = ARCHIVOS[numero]
        escribir(dest_pj12 / f"{nombre}.mmd", diagrama_mermaid_formas(d, FORMAS))
        diagrama_imagenes(d, dest_pj12, FORMAS, nombre)
        print("  informe PJ12", nombre)

    print("Renderizando informe técnico de diagramas PJ12…")
    docx_desde_markdown(informe_pj12_md.with_suffix(".docx"), TITULO, True, informe_pj12_md)
    pdf_desde_markdown(informe_pj12_md.with_suffix(".pdf"), TITULO, True, informe_pj12_md)
    print("  informe PJ12 DOCX/PDF listo")

    print("Renderizando documento de diagramas con imágenes incrustadas…")
    docx_desde_markdown(diagramas_md.with_suffix(".docx"),
                        "Diagramas de bloques PRJ-12", True, diagramas_md)
    pdf_desde_markdown(diagramas_md.with_suffix(".pdf"),
                       "Diagramas de bloques PRJ-12", True, diagramas_md)
    print("  DOCX/PDF de diagramas listos")

    # Matrices
    print("Generando matrices Excel…")
    escribir_xlsx(OUT / "03_Matrices_Excel" / "Matrices_PRJ12.xlsx", matrices())
    print("  XLSX listo")

    # Configuraciones
    for nombre, texto in CONFIGS.items():
        escribir(OUT / "06_Configuraciones" / nombre, texto)
    for nombre, datos in CONFIGS_JSON.items():
        escribir(OUT / "06_Configuraciones" / nombre,
                 json.dumps(datos, ensure_ascii=False, indent=2) + "\n")

    # Referencias
    ref_dest = OUT / "07_Referencias"
    for origen, destino in [
        (ROOT / "docs" / "protocolo" / "09_bibliografia_verificada.md", "09_bibliografia_verificada.md"),
        (ROOT / "docs" / "referencias" / "prj-12-extraido.txt", "prj-12-extraido.txt"),
    ]:
        shutil.copy2(origen, ref_dest / destino)
        print("  copiado", destino)

    # Checklist corregido en el repositorio
    (ROOT / "docs" / "protocolo" / "00_checklist_estados.md").write_text(
        checklist_corregido(), encoding="utf-8")
    print("Checklist corregido: docs/protocolo/00_checklist_estados.md")

    # Manifiesto y ZIP
    manifest = OUT / "MANIFEST_SHA256.txt"
    lineas = ["# PRJ-12 · Manifiesto SHA-256 de entregables", "# Generado el " + FECHA, ""]
    for archivo in sorted(p for p in OUT.rglob("*") if p.is_file()
                          and p.name not in {"MANIFEST_SHA256.txt", "PRJ-12_Entregables.zip"}):
        h = hashlib.sha256(archivo.read_bytes()).hexdigest()
        lineas.append(f"{h}  {archivo.relative_to(OUT).as_posix()}")
    manifest.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    zip_path = empaquetar(OUT, OUT / "PRJ-12_Entregables.zip")
    print("Manifiesto:", manifest.name)
    print("ZIP:", zip_path.name, zip_path.stat().st_size, "bytes")
    print("Total de archivos:", sum(1 for p in OUT.rglob("*") if p.is_file()))


if __name__ == "__main__":
    main()
