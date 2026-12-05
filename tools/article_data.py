"""Recopila los datos del artículo y genera las figuras operativas adicionales.

Salida:
  docs/articulo/datos_articulo.json   (todas las tablas y cifras)
  docs/articulo/figuras/*.png          (figuras 6 y 7 generadas desde la base)
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.ml.features import FEATURES, build_feature_frame, missing_features_report, rule_flags
from app.models import (
    Alert,
    ChainEvent,
    DatasetSource,
    Document,
    FarmUnit,
    Plot,
    Producer,
    RiskAssessment,
)

ROOT = Path(__file__).resolve().parent.parent

OUT_DIR = ROOT / "docs" / "articulo"
FIG_DIR = OUT_DIR / "figuras"
ML_DIR = ROOT / "backend" / "ml_artifacts"

GREEN = "#1a3d2b"
GREEN_MID = "#2d6a4f"
GREEN_LIGHT = "#58a377"
GREEN_PALE = "#8bc3a0"
CLAY = "#c97b4a"
AMBER = "#d69e2e"
ORANGE = "#dd6b20"
RED = "#c53030"
GREY = "#94a3b8"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "axes.edgecolor": "#cbd5e0",
        "axes.grid": True,
        "grid.color": "#e2e8f0",
        "grid.linewidth": 0.6,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.dpi": 300,
    }
)


def save(fig, name: str) -> str:
    path = FIG_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return str(path)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    meta = json.loads((ML_DIR / "active_meta.json").read_text(encoding="utf-8"))
    data: dict = {"modelo": meta}

    with SessionLocal() as db:
        counts = {
            "productores": db.execute(select(func.count(Producer.id))).scalar_one(),
            "unidades": db.execute(select(func.count(FarmUnit.id))).scalar_one(),
            "lotes": db.execute(select(func.count(Plot.id))).scalar_one(),
            "eventos": db.execute(select(func.count(ChainEvent.id))).scalar_one(),
            "documentos": db.execute(select(func.count(Document.id))).scalar_one(),
            "evaluaciones": db.execute(select(func.count(RiskAssessment.id))).scalar_one(),
            "alertas": db.execute(select(func.count(Alert.id))).scalar_one(),
        }
        data["conteos"] = counts

        # --- trazabilidad y documentación ---------------------------------
        plots = db.execute(select(Plot)).scalars().all()
        complete = [p for p in plots if p.traceability_status == "completa"]
        incomplete = [p for p in plots if p.traceability_status != "completa"]
        verified = [p for p in plots if p.verification_status == "verificado"]
        data["trazabilidad"] = {
            "lotes": len(plots),
            "completos": len(complete),
            "incompletos": len(incomplete),
            "tasa_completos": round(len(complete) / len(plots) * 100, 1) if plots else 0,
            "verificados": len(verified),
            "tasa_verificados": round(len(verified) / len(plots) * 100, 1) if plots else 0,
            "superficie_total_ha": round(sum(float(p.area_ha) for p in plots), 2),
        }

        documents = db.execute(select(Document)).scalars().all()
        today = __import__("datetime").date.today()
        expired = [d for d in documents if d.expiry_date and d.expiry_date < today]
        by_status = Counter(d.status for d in documents)
        data["documentos"] = {
            "total": len(documents),
            "vencidos": len(expired),
            "tasa_vencidos": round(len(expired) / len(documents) * 100, 1) if documents else 0,
            "por_estado": dict(by_status),
            "por_tipo": dict(Counter(d.doc_type for d in documents)),
        }

        events = db.execute(select(ChainEvent)).scalars().all()
        data["eventos"] = {
            "total": len(events),
            "por_tipo": dict(Counter(e.event_type for e in events)),
            "sin_verificar": sum(1 for e in events if not e.is_verified),
            "tasa_sin_verificar": round(
                sum(1 for e in events if not e.is_verified) / len(events) * 100, 1
            ) if events else 0,
        }

        # --- riesgo por nivel y departamento ------------------------------
        latest_subq = (
            select(func.max(RiskAssessment.id).label("max_id"))
            .group_by(RiskAssessment.plot_id)
            .subquery()
        )
        latest = (
            db.execute(select(RiskAssessment).where(RiskAssessment.id.in_(select(latest_subq.c.max_id))))
            .scalars()
            .all()
        )
        plot_dept = {
            row[0]: row[1]
            for row in db.execute(
                select(Plot.id, FarmUnit.department).join(FarmUnit, Plot.farm_unit_id == FarmUnit.id)
            ).all()
        }
        plot_crop = {p.id: p.crop for p in plots}
        level_by_plot = {r.plot_id: r.risk_level for r in latest}
        data["riesgo"] = {
            "evaluados": len(latest),
            "por_nivel": dict(Counter(r.risk_level for r in latest)),
            "por_estado": dict(Counter(r.status for r in latest)),
            "puntaje_medio": round(sum(r.risk_score for r in latest) / len(latest), 2) if latest else 0,
            "confianza_media": round(sum(r.confidence for r in latest) / len(latest), 3) if latest else 0,
        }

        by_dept: dict[str, dict] = defaultdict(lambda: {"lotes": 0, "bajo": 0, "medio": 0, "alto": 0, "critico": 0, "scores": []})
        for plot in plots:
            department = plot_dept.get(plot.id, "—")
            entry = by_dept[department]
            entry["lotes"] += 1
            level = level_by_plot.get(plot.id)
            if level:
                entry[level] += 1
            risk = next((r for r in latest if r.plot_id == plot.id), None)
            if risk:
                entry["scores"].append(risk.risk_score)
        data["riesgo_departamento"] = [
            {
                "departamento": dept,
                "lotes": entry["lotes"],
                "bajo": entry["bajo"],
                "medio": entry["medio"],
                "alto": entry["alto"],
                "critico": entry["critico"],
                "puntaje_medio": round(float(np.mean(entry["scores"])), 2) if entry["scores"] else 0,
                "alto_critico_pct": round(
                    (entry["alto"] + entry["critico"]) / entry["lotes"] * 100, 1
                ) if entry["lotes"] else 0,
            }
            for dept, entry in sorted(by_dept.items(), key=lambda kv: -kv[1]["lotes"])
        ]

        # --- alertas por tipo y severidad ---------------------------------
        alerts = db.execute(select(Alert)).scalars().all()
        matrix: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for alert in alerts:
            matrix[alert.alert_type][alert.severity] += 1
        data["alertas"] = {
            "total": len(alerts),
            "por_tipo_severidad": {k: dict(v) for k, v in matrix.items()},
            "por_estado": dict(Counter(a.status for a in alerts)),
        }

        # --- fuentes de datos ---------------------------------------------
        datasets = db.execute(select(DatasetSource)).scalars().all()
        data["fuentes"] = [
            {
                "codigo": d.code,
                "nombre": d.name,
                "proveedor": d.provider,
                "tipo": d.source_type,
                "licencia": d.license,
                "cobertura": d.coverage_period,
                "registros": d.records_count,
                "calidad": d.quality_status,
                "incorporada": d.is_incorporated,
            }
            for d in datasets
        ]

        # --- EDA ----------------------------------------------------------
        frame = build_feature_frame(db)
        data["eda"] = {
            "filas": int(len(frame)),
            "variables": len(FEATURES),
            "estadisticas": missing_features_report(frame),
            "banderas": {
                column: int(rule_flags(frame)[column].sum())
                for column in rule_flags(frame).columns
                if column != "plot_id"
            },
        }

    # ---------------------------------------------------------------------
    # Figura 6: riesgo por departamento
    # ---------------------------------------------------------------------
    depts = data["riesgo_departamento"]
    labels = [d["departamento"] for d in depts]
    bajo = np.array([d["bajo"] for d in depts])
    medio = np.array([d["medio"] for d in depts])
    alto = np.array([d["alto"] for d in depts])
    critico = np.array([d["critico"] for d in depts])

    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    y = np.arange(len(labels))
    ax.barh(y, bajo, color=GREEN_MID, label="Bajo")
    ax.barh(y, medio, left=bajo, color=AMBER, label="Medio")
    ax.barh(y, alto, left=bajo + medio, color=ORANGE, label="Alto")
    ax.barh(y, critico, left=bajo + medio + alto, color=RED, label="Crítico")
    ax.set_yticks(y, labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Número de lotes evaluados")
    ax.set_title("Distribución del nivel de riesgo ambiental por departamento")
    ax.legend(ncol=4, fontsize=8, frameon=False, loc="lower right")
    ax.grid(axis="x", alpha=0.4)
    ax.grid(axis="y", visible=False)
    data["figuras_generadas"] = {"riesgo_departamento": save(fig, "fig_riesgo_departamento")}

    # ---------------------------------------------------------------------
    # Figura 7: panel operativo (trazabilidad, documentos y alertas)
    # ---------------------------------------------------------------------
    fig, axes = plt.subplots(1, 3, figsize=(9.6, 3.2))

    ax = axes[0]
    valores = [data["trazabilidad"]["completos"], data["trazabilidad"]["incompletos"]]
    wedges, texts, autotexts = ax.pie(
        valores,
        colors=[GREEN_MID, CLAY],
        autopct="%1.1f%%",
        startangle=90,
        pctdistance=0.62,
        textprops={"fontsize": 8, "color": "white", "weight": "bold"},
        wedgeprops={"edgecolor": "white", "linewidth": 1.4},
    )
    ax.legend(
        wedges,
        [f"Completa ({valores[0]})", f"Incompleta ({valores[1]})"],
        loc="lower center",
        bbox_to_anchor=(0.5, -0.16),
        ncol=2,
        fontsize=7,
        frameon=False,
    )
    ax.set_title("Estado de trazabilidad")

    ax = axes[1]
    tipos = ["origen", "propiedad", "ambiental", "certificado", "fotografia"]
    etiquetas = ["Origen", "Propiedad", "Ambiental", "Certificado", "Fotografía"]
    totales = [data["documentos"]["por_tipo"].get(t, 0) for t in tipos]
    estados = ["validado", "pendiente", "observado", "rechazado"]
    colores = [GREEN_LIGHT, AMBER, ORANGE, RED]
    bottom = np.zeros(len(tipos))
    for estado, color in zip(estados, colores):
        valores_estado = []
        for tipo in tipos:
            with SessionLocal() as db:
                conteo = db.execute(
                    select(func.count(Document.id)).where(
                        Document.doc_type == tipo, Document.status == estado
                    )
                ).scalar_one()
            valores_estado.append(conteo)
        ax.bar(etiquetas, valores_estado, bottom=bottom, color=color, label=estado)
        bottom += np.array(valores_estado, dtype=float)
    ax.set_title("Documentos por tipo y estado")
    ax.set_ylabel("Documentos")
    ax.tick_params(axis="x", labelrotation=30, labelsize=8)
    ax.legend(fontsize=7, frameon=False)
    ax.grid(axis="y", alpha=0.4)
    ax.grid(axis="x", visible=False)

    ax = axes[2]
    severidades = ["baja", "media", "alta", "critica"]
    conteo_sev = [sum(v.get(s, 0) for v in data["alertas"]["por_tipo_severidad"].values()) for s in severidades]
    ax.bar(["Baja", "Media", "Alta", "Crítica"], conteo_sev, color=[GREEN_PALE, AMBER, ORANGE, RED])
    ax.set_title("Alertas por severidad")
    ax.set_ylabel("Alertas")
    ax.grid(axis="y", alpha=0.4)
    ax.grid(axis="x", visible=False)
    for index, value in enumerate(conteo_sev):
        ax.text(index, value + max(conteo_sev) * 0.02, str(value), ha="center", fontsize=8)

    data["figuras_generadas"]["panel_operativo"] = save(fig, "fig_panel_operativo")

    # ---------------------------------------------------------------------
    # Figura 8: cumplimiento por regla de auditoría
    # ---------------------------------------------------------------------
    banderas = data["eda"]["banderas"]
    etiquetas_reglas = {
        "falta_evento_obligatorio": "Evento obligatorio faltante",
        "documentacion_incompleta": "Documentación incompleta",
        "documento_invalido": "Documento inválido/vencido",
        "secuencia_invalida": "Secuencia inválida",
        "desvio_geografico": "Desvío geográfico > 5 km",
        "eventos_sin_verificar": "Eventos sin verificar",
        "balance_cantidades": "Balance de cantidades",
    }
    claves = list(etiquetas_reglas)
    valores = [banderas.get(k, 0) for k in claves]
    fig, ax = plt.subplots(figsize=(7.6, 3.4))
    barras = ax.barh([etiquetas_reglas[k] for k in claves][::-1], valores[::-1], color=GREEN_LIGHT)
    ax.set_xlabel("Lotes con la regla activada")
    ax.set_title("Prevalencia de inconsistencias detectadas por reglas de auditoría")
    ax.grid(axis="x", alpha=0.4)
    ax.grid(axis="y", visible=False)
    for barra, valor in zip(barras, valores[::-1]):
        ax.text(valor + max(valores) * 0.01, barra.get_y() + barra.get_height() / 2,
                f"{valor} ({valor / data['trazabilidad']['lotes'] * 100:.0f} %)",
                va="center", fontsize=8)
    data["reglas"] = {"claves": claves, "valores": valores, "etiquetas": etiquetas_reglas}
    data["figuras_generadas"]["reglas_auditoria"] = save(fig, "fig_reglas_auditoria")

    (OUT_DIR / "datos_articulo.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("Conteos:", counts)
    print("Trazabilidad:", data["trazabilidad"])
    print("Riesgo:", data["riesgo"])
    print("Departamentos:", len(depts))
    print("Figuras generadas:", list(data["figuras_generadas"].values()))
    print("Datos escritos en", OUT_DIR / "datos_articulo.json")


if __name__ == "__main__":
    main()
