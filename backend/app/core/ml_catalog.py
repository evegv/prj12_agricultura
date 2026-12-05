"""Catálogo de arquitecturas de visión disponibles para la Fase 2.

Los datos de parámetros y tamaño son los de torchvision con pesos ImageNet; el
tamaño es aproximado (pesos en FP32). Las ventajas, limitaciones y requisitos son
concretos para este equipo (CPU de 4 hilos, sin GPU).
"""
from __future__ import annotations

MODEL_CATALOG: list[dict] = [
    {
        "code": "resnet50",
        "name": "ResNet-50",
        "family": "CNN residual",
        "description": (
            "Red residual de 50 capas con bloques bottleneck. Referencia clásica de la "
            "visión por computadora y línea base robusta para transfer learning."
        ),
        "params_millions": 25.56,
        "size_mb": 97.8,
        "weights_id": "IMAGENET1K_V2",
        "advantages": (
            "Arquitectura muy estudiada y estable; buen equilibrio entre precisión y "
            "capacidad; pesos ImageNet V2 con mejor exactitud que V1."
        ),
        "limitations": (
            "25,6 M de parámetros: es el más lento de la terna CNN en CPU y el que más "
            "memoria consume durante el reentrenamiento."
        ),
        "compute_requirements": (
            "≈4,0 s por paso de batch 32 a 96 px con 4 hilos; GPU recomendada para 224 px."
        ),
        "gpu_compatible": True,
        "recommended_strategy": (
            "Congelar el backbone 1–2 épocas, después fine-tuning completo con learning "
            "rate diferenciado (backbone × 0,1)."
        ),
        "default_image_size": 224,
        "is_optional": False,
        "sort_order": 10,
    },
    {
        "code": "efficientnet_b0",
        "name": "EfficientNet-B0",
        "family": "CNN con compound scaling",
        "description": (
            "Escalado compuesto de profundidad, anchura y resolución. Obtiene exactitud "
            "alta con muy pocos parámetros."
        ),
        "params_millions": 5.29,
        "size_mb": 20.5,
        "weights_id": "IMAGENET1K_V1",
        "advantages": "Mejor relación precisión/parámetros del catálogo; rápido de ajustar con pocos datos.",
        "limitations": "Los bloques MBConv con depthwise son menos eficientes de lo esperado en CPU x86.",
        "compute_requirements": "≈2,0 s por paso de batch 32 a 96 px con 4 hilos.",
        "gpu_compatible": True,
        "recommended_strategy": "Fine-tuning parcial (últimos bloques) con label smoothing y dropout moderado.",
        "default_image_size": 224,
        "is_optional": False,
        "sort_order": 20,
    },
    {
        "code": "mobilenet_v3_large",
        "name": "MobileNetV3-Large",
        "family": "CNN ligera (NAS)",
        "description": (
            "Red diseñada para dispositivos con recursos limitados mediante búsqueda de "
            "arquitectura; incluye bloques squeeze-and-excitation."
        ),
        "params_millions": 5.48,
        "size_mb": 21.1,
        "weights_id": "IMAGENET1K_V2",
        "advantages": "La más rápida en CPU de este equipo; ideal para iterar muchos trials de Optuna.",
        "limitations": "Menor capacidad absoluta: puede confundir clases visualmente próximas.",
        "compute_requirements": "≈1,2 s por paso de batch 32 a 96 px con 4 hilos.",
        "gpu_compatible": True,
        "recommended_strategy": "Fine-tuning completo con AdamW y learning rate bajo; es la opción recomendada cuando no hay GPU.",
        "default_image_size": 224,
        "is_optional": False,
        "sort_order": 30,
    },
    {
        "code": "densenet121",
        "name": "DenseNet-121",
        "family": "CNN densamente conectada",
        "description": (
            "Cada capa recibe las salidas de todas las anteriores, favorece la reutilización "
            "de características y el flujo de gradiente."
        ),
        "params_millions": 7.98,
        "size_mb": 30.8,
        "weights_id": "IMAGENET1K_V1",
        "advantages": "Buen comportamiento con datasets pequeños por la reutilización de rasgos.",
        "limitations": "Alto consumo de memoria por activaciones; más lento que MobileNet o EfficientNet.",
        "compute_requirements": "≈4,5 s por paso de batch 32 a 96 px con 4 hilos.",
        "gpu_compatible": True,
        "recommended_strategy": "Congelar el primer bloque denso y ajustar el resto con learning rate moderado.",
        "default_image_size": 224,
        "is_optional": False,
        "sort_order": 40,
    },
    {
        "code": "convnext_tiny",
        "name": "ConvNeXt-Tiny",
        "family": "CNN moderna (inspiración transformer)",
        "description": (
            "CNN con bloques de convolución profunda, normalización LayerNorm y parches "
            "grandes; compite con Vision Transformer manteniendo la convolución."
        ),
        "params_millions": 28.59,
        "size_mb": 110.0,
        "weights_id": "IMAGENET1K_V1",
        "advantages": "Representaciones muy ricas; buen techo de rendimiento con fine-tuning cuidadoso.",
        "limitations": "Es el más pesado del catálogo tras ResNet: con 100 imágenes tiende a sobreajustar.",
        "compute_requirements": "≈5,0 s por paso de batch 32 a 96 px con 4 hilos.",
        "gpu_compatible": True,
        "recommended_strategy": "Fine-tuning con dropout alto, weight decay y early stopping agresivo.",
        "default_image_size": 224,
        "is_optional": False,
        "sort_order": 50,
    },
    {
        "code": "vit_b_16",
        "name": "Vision Transformer B/16",
        "family": "Transformer de visión",
        "description": (
            "Parches de 16×16 proyectados y procesados por 12 bloques de auto-atención. "
            "Se ofrece como arquitectura experimental opcional."
        ),
        "params_millions": 86.57,
        "size_mb": 330.3,
        "weights_id": "IMAGENET1K_V1",
        "advantages": "Atención global: captura relaciones de largo alcance entre regiones.",
        "limitations": (
            "Requiere muchos datos o fine-tuning muy cuidadoso; en CPU es inviable para "
            "un barrido de hiperparámetros y puede no converger con 100 imágenes."
        ),
        "compute_requirements": ">10 s por paso de batch 32 a 96 px en CPU; GPU prácticamente necesaria.",
        "gpu_compatible": True,
        "recommended_strategy": "Solo con GPU y ≥1 000 imágenes; congelar casi todo el encoder.",
        "default_image_size": 224,
        "is_optional": True,
        "sort_order": 90,
    },
]

MODEL_CODES: tuple[str, ...] = tuple(item["code"] for item in MODEL_CATALOG)


def seed_ml_models(db) -> dict:
    """Upsert idempotente del catálogo de arquitecturas."""
    from sqlalchemy import select

    from app.models_ml import MLModel

    existing = {row.code: row for row in db.execute(select(MLModel)).scalars()}
    created = 0
    updated = 0
    for item in MODEL_CATALOG:
        row = existing.get(item["code"])
        if row is None:
            db.add(MLModel(**item))
            created += 1
            continue
        changed = False
        for key, value in item.items():
            if getattr(row, key) != value:
                setattr(row, key, value)
                changed = True
        if changed:
            updated += 1
    db.commit()
    return {"created": created, "updated": updated, "total": len(MODEL_CATALOG)}
