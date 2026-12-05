"""Genera e importa el dataset de imágenes de demostración de la Fase 1.

El conjunto es **sintético** y está declarado como tal: sirve para probar los cinco
módulos del MVP sin depender de una descarga externa. Se genera de forma determinista
(semilla fija), por lo que el mismo comando reproduce el mismo dataset.

Incluye casos límite de forma deliberada para que la validación tenga algo que
encontrar: contenido duplicado, una imagen diminuta, una de contraste mínimo, un
registro sin metadatos, un archivo alterado después de la importación y un archivo
faltante en disco.

Uso:
    python -m app.seed_fase1            # crea el dataset si no existe
    python -m app.seed_fase1 --force    # lo recrea desde cero
"""
from __future__ import annotations

import hashlib
import io
import random
import sys
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import func, select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import User
from app.models_images import Image as ImageRow
from app.models_images import ImageCategory, ImageDataset, ImageGroup
from app.services import image_ingest

DATASET_CODE = "DEMO-COBERTURA"
SEED = 20241102

CATEGORIES = [
    ("bosque", "Bosque", "Cobertura forestal densa", "#1a3d2b"),
    ("deforestacion", "Deforestación", "Áreas con pérdida de cobertura", "#c97b4a"),
    ("agricultura", "Agricultura", "Parcelas de cultivo", "#d69e2e"),
    ("agua", "Cuerpos de agua", "Ríos, lagunas y humedales", "#2b6cb0"),
    ("suelo_desnudo", "Suelo desnudo", "Superficie sin cobertura vegetal", "#8b6f47"),
    ("infraestructura", "Infraestructura", "Vías, asentamientos y obras", "#6b7280"),
]

GROUPS = [
    ("G-A", "Grupo A · Ucayali", "Escenas de bosque en Ucayali", "bosque"),
    ("G-B", "Grupo B · San Martín", "Escenas de deforestación en San Martín", "deforestacion"),
    ("G-C", "Grupo C · Mixto", "Escenas mixtas sin categoría esperada", None),
    ("G-D", "Grupo D · Piloto", "Grupo piloto con pocas muestras", "agua"),
    ("G-E", "Grupo E · Reservado", "Grupo sin imágenes (caso de validación)", None),
]

#: Distribución por categoría (imágenes normales).
PLAN = {
    "bosque": 40,
    "deforestacion": 28,
    "agricultura": 25,
    "agua": 15,
    "suelo_desnudo": 8,
    "infraestructura": 4,
}

DEPARTMENTS = [
    ("Ucayali", "Coronel Portillo", -8.38, -74.55),
    ("San Martín", "Lamas", -6.42, -76.52),
    ("Loreto", "Maynas", -3.75, -73.25),
    ("Huánuco", "Leoncio Prado", -9.30, -75.99),
    ("Junín", "Satipo", -11.25, -74.64),
    ("Cusco", "La Convención", -12.86, -72.69),
]


def _texture(category: str, size: int, rng: np.random.Generator) -> Image.Image:
    """Genera una textura procedural coherente con la categoría (datos de prueba)."""
    base = {
        "bosque": (26, 61, 43),
        "deforestacion": (150, 116, 78),
        "agricultura": (196, 160, 74),
        "agua": (32, 82, 128),
        "suelo_desnudo": (139, 111, 71),
        "infraestructura": (130, 136, 142),
    }[category]
    noise = rng.normal(0, 26, (size, size, 1))
    gradient = np.linspace(-18, 18, size).reshape(size, 1, 1)
    canvas = np.clip(np.array(base, dtype=float) + noise + gradient, 0, 255).astype(np.uint8)
    image = Image.fromarray(canvas, mode="RGB")
    draw = ImageDraw.Draw(image)
    if category == "bosque":
        for _ in range(140):
            x, y = rng.integers(0, size, 2)
            radius = int(rng.integers(3, 9))
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(18, 52, 36))
    elif category == "deforestacion":
        for _ in range(22):
            x, y = rng.integers(0, size, 2)
            w, h = rng.integers(size // 10, size // 4, 2)
            draw.rectangle((x, y, x + w, y + h), outline=(120, 84, 52), width=2)
    elif category == "agricultura":
        step = max(8, size // 12)
        for offset in range(0, size, step):
            draw.line((0, offset, size, offset), fill=(168, 132, 52), width=2)
            draw.line((offset, 0, offset, size), fill=(168, 132, 52), width=1)
    elif category == "agua":
        for offset in range(0, size, max(10, size // 10)):
            draw.arc((0, offset, size, offset + size // 3), 0, 180, fill=(64, 116, 168), width=1)
    elif category == "suelo_desnudo":
        for _ in range(120):
            x, y = rng.integers(0, size, 2)
            draw.point((x, y), fill=(112, 88, 56))
    else:
        for offset in range(0, size, max(24, size // 5)):
            draw.line((0, offset, size, offset + size // 6), fill=(92, 98, 104), width=3)
    return image.filter(ImageFilter.GaussianBlur(radius=0.4))


def _jpeg(image: Image.Image, quality: int = 88) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def build_plan() -> list[dict]:
    """Construye la lista de imágenes a importar, con sus metadatos declarados."""
    rng = np.random.default_rng(SEED)
    random.seed(SEED)
    plan: list[dict] = []
    index = 0
    for category, count in PLAN.items():
        for _ in range(count):
            index += 1
            size = int(rng.choice([256, 320, 384, 480, 512]))
            image = _texture(category, size, rng)
            quality = int(rng.integers(70, 94))
            department, province, lat, lon = DEPARTMENTS[index % len(DEPARTMENTS)]
            capture = date(2024 + (index % 2), 1 + (index * 3) % 12, 1 + (index * 7) % 27)
            group = (
                "G-A" if category == "bosque"
                else "G-B" if category == "deforestacion"
                else "G-D" if category == "agua"
                else "G-C"
            ) if category != "suelo_desnudo" else None
            plan.append(
                {
                    "filename": f"{category}_{index:03d}.jpg",
                    "bytes": _jpeg(image, quality),
                    "category": category,
                    "group": group,
                    "capture_date": capture,
                    "department": department,
                    "province": province,
                    "latitude": round(lat + float(rng.normal(0, 0.35)), 5),
                    "longitude": round(lon + float(rng.normal(0, 0.35)), 5),
                    "platform": "Sentinel-2 L2A (referencia)" if index % 3 else "Fotografía de campo",
                    "territory": f"{department} · {province}",
                    "label": category.replace("_", " ").title(),
                }
            )
    # --- Casos límite -----------------------------------------------------
    tiny = Image.new("RGB", (96, 72), (120, 130, 120))
    plan.append(
        {
            "filename": "caso_diminuta_001.jpg",
            "bytes": _jpeg(tiny, 60),
            "category": "bosque",
            "group": "G-A",
            "capture_date": date(2025, 2, 10),
            "department": "Ucayali",
            "province": "Coronel Portillo",
            "latitude": -8.4,
            "longitude": -74.6,
            "platform": "Fotografía de campo",
            "territory": "Ucayali · Coronel Portillo",
            "label": "Bosque",
            "note": "Dimensiones por debajo del mínimo (caso de prueba).",
        }
    )
    flat = Image.new("RGB", (256, 256), (128, 128, 128))
    plan.append(
        {
            "filename": "caso_sin_contraste_001.jpg",
            "bytes": _jpeg(flat, 85),
            "category": "suelo_desnudo",
            "group": "G-C",
            "capture_date": date(2025, 3, 4),
            "department": "Ica",
            "province": "Ica",
            "latitude": -14.07,
            "longitude": -75.73,
            "platform": "Fotografía de campo",
            "territory": "Ica · Ica",
            "label": "Suelo desnudo",
            "note": "Contraste mínimo (caso de prueba).",
        }
    )
    plan.append(
        {
            "filename": "caso_sin_metadatos_001.jpg",
            "bytes": _jpeg(_texture("agricultura", 320, rng)),
            "category": None,
            "group": None,
            "capture_date": None,
            "note": "Registro sin metadatos (caso de prueba).",
        }
    )
    return plan


def seed(force: bool = False) -> dict:
    with SessionLocal() as db:
        existing = db.execute(
            select(ImageDataset).where(ImageDataset.code == DATASET_CODE)
        ).scalars().first()
        if existing is not None:
            if not force:
                count = db.execute(
                    select(func.count(ImageRow.id)).where(ImageRow.dataset_id == existing.id)
                ).scalar_one()
                return {
                    "dataset": DATASET_CODE,
                    "created": False,
                    "images": int(count),
                    "detail": "El dataset de demostración ya existe",
                }
            db.delete(existing)
            db.commit()

        admin = db.execute(select(User).order_by(User.id)).scalars().first()
        owner_id = admin.id if admin else None

        dataset = ImageDataset(
            code=DATASET_CODE,
            name="Cobertura y uso del suelo — conjunto de demostración",
            source="Generado sintéticamente para el MVP (semilla 20241102)",
            institution="SYMOS · equipo del proyecto PRJ-12",
            download_date=date(2025, 6, 30),
            description=(
                "Conjunto de imágenes sintéticas que imita escenas de cobertura vegetal, "
                "deforestación, agricultura, agua, suelo desnudo e infraestructura. Se usa "
                "para demostrar los cinco módulos del MVP; no proviene de GeoBosques, "
                "Sentinel ni MIDAGRI y no describe explotaciones reales."
            ),
            thematic_category="Cobertura y uso del suelo",
            license="Datos de demostración generados para este proyecto; uso libre con fines académicos.",
            license_url="",
            version="1.0",
            declared_format="JPEG",
            declared_resolution="96–512 px de lado",
            coverage_period="2024-01 a 2025-06",
            source_type="sintetico",
            origin="synthetic",
            notes=(
                "Incluye casos límite intencionales: duplicados, imagen diminuta, imagen de "
                "contraste mínimo, registro sin metadatos, archivo alterado y archivo faltante."
            ),
            owner_id=owner_id,
        )
        dataset.storage_dir = f"fase1/{dataset.code}"
        db.add(dataset)
        db.flush()

        category_rows = {}
        for code, name, description, color in CATEGORIES:
            row = ImageCategory(dataset_id=dataset.id, code=code, name=name, description=description, color=color)
            db.add(row)
            category_rows[code] = row
        db.flush()

        group_rows = {}
        for code, name, description, expected in GROUPS:
            row = ImageGroup(
                dataset_id=dataset.id,
                code=code,
                name=name,
                description=description,
                expected_category_id=category_rows[expected].id if expected else None,
                territory=description.split("·")[-1].strip() if "·" in description else "",
            )
            db.add(row)
            group_rows[code] = row
        db.commit()

        plan = build_plan()
        imported = 0
        for item in plan:
            report = image_ingest.register_image(
                db, dataset, item["filename"], item["bytes"], owner_id, source=dataset.source
            )
            if report["status"] != "importada":
                continue
            image = db.execute(
                select(ImageRow).where(ImageRow.uid == report["uid"])
            ).scalars().one()
            metadata = image.metadata_row
            if item["category"]:
                metadata.category_id = category_rows[item["category"]].id
            if item["group"]:
                metadata.group_id = group_rows[item["group"]].id
            metadata.capture_date = item.get("capture_date")
            metadata.label = item.get("label", "")
            metadata.description = (
                f"Escena de demostración: {item['category'] or 'sin categoría'} "
                f"({item['filename']})."
            )
            metadata.observations = item.get("note", "")
            metadata.latitude = item.get("latitude")
            metadata.longitude = item.get("longitude")
            metadata.platform = item.get("platform", "")
            metadata.territory = item.get("territory", "")
            metadata.crs = "EPSG:4326" if item.get("latitude") is not None else ""
            metadata.spatial_resolution = 10.0 if item.get("platform", "").startswith("Sentinel") else None
            metadata.source = dataset.source
            image_ingest.refresh_completeness(metadata)
            imported += 1
            if imported == 1:
                # Duplicado exacto del primer archivo, con otro nombre.
                image_ingest.register_image(
                    db, dataset, "duplicado_exacto_001.jpg", item["bytes"], owner_id
                )
        db.commit()

        # --- Artefactos de los casos límite de validación -------------------
        images = db.execute(
            select(ImageRow).where(ImageRow.dataset_id == dataset.id, ImageRow.is_duplicate.is_(False))
        ).scalars().all()
        tampered = next((row for row in images if row.filename.startswith("caso_diminuta")), None)
        missing = next((row for row in images if row.filename.startswith("caso_sin_contraste")), None)
        if tampered:
            path = settings.uploads_dir / tampered.stored_path.removeprefix("/uploads/")
            if path.is_file():
                path.write_bytes(path.read_bytes() + b"\x00ALTERADO")
        if missing:
            path = settings.uploads_dir / missing.stored_path.removeprefix("/uploads/")
            if path.is_file():
                path.unlink()

        total = db.execute(
            select(func.count(ImageRow.id)).where(ImageRow.dataset_id == dataset.id)
        ).scalar_one()
        duplicates = db.execute(
            select(func.count(ImageRow.id)).where(
                ImageRow.dataset_id == dataset.id, ImageRow.is_duplicate.is_(True)
            )
        ).scalar_one()
        digest = hashlib.sha256("".join(sorted(row.uid for row in images)).encode()).hexdigest()[:12]
        return {
            "dataset": DATASET_CODE,
            "dataset_id": dataset.id,
            "created": True,
            "images": int(total),
            "duplicates": int(duplicates),
            "categories": len(CATEGORIES),
            "groups": len(GROUPS),
            "content_fingerprint": digest,
            "detail": "Dataset de demostración generado e importado",
        }


def build_sample_pack() -> dict:
    """Crea un ZIP y un CSV de ejemplo para probar la importación masiva."""
    rng = np.random.default_rng(SEED + 1)
    folder = settings.static_dir / "fase1" / "muestras"
    folder.mkdir(parents=True, exist_ok=True)
    import zipfile

    archive_path = folder / "pack_adicional.zip"
    names: list[str] = []
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for index in range(1, 7):
            category = list(PLAN)[index % len(PLAN)]
            payload = _jpeg(_texture(category, 320, rng), 85)
            name = f"adicional_{category}_{index:02d}.jpg"
            archive.writestr(name, payload)
            names.append(name)
        archive.writestr("LEEME.txt", "Paquete de 6 imágenes sintéticas para probar la importación ZIP.\n")

    csv_path = folder / "metadatos_ejemplo.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        handle.write("archivo;categoria;grupo;fecha_captura;fuente;etiqueta;descripcion;latitud;longitud\n")
        for index, name in enumerate(names, start=1):
            handle.write(
                f"{name};Bosque;Grupo A · Ucayali;2025-0{index if index < 10 else 1}-15;"
                f"Paquete adicional;Bosque;Escena incorporada desde el ZIP;-8.40;-74.60\n"
            )
    return {
        "zip": str(archive_path.relative_to(settings.static_dir)),
        "csv": str(csv_path.relative_to(settings.static_dir)),
        "files": names,
    }


if __name__ == "__main__":
    result = seed(force="--force" in sys.argv)
    pack = build_sample_pack()
    print(result)
    print(pack)
