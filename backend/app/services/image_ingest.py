"""Ingesta de imágenes y metadatos (Módulo 01 de la Fase 1).

Responsabilidades:
* validar formato, tamaño y legibilidad del archivo antes de registrarlo;
* calcular el SHA-256 y detectar duplicados sin volver a copiar el archivo;
* guardar el archivo y su miniatura en un árbol de directorios estable;
* importar metadatos desde CSV, Excel o JSON y aplicarlos por ID o por nombre;
* calcular la completitud de metadatos y registrar el historial de cambios.

Las imágenes nunca se almacenan en PostgreSQL: solo su ruta, su hash y sus metadatos.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image as PILImage
from PIL import UnidentifiedImageError
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models_images import (
    ALLOWED_IMAGE_FORMATS,
    REQUIRED_METADATA_FIELDS,
    Image,
    ImageCategory,
    ImageDataset,
    ImageGroup,
    ImageHistory,
    ImageMetadata,
)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
MAX_IMAGE_BYTES = 25 * 1024 * 1024          # 25 MB por imagen
MAX_ZIP_BYTES = 300 * 1024 * 1024           # 300 MB por ZIP
MAX_ZIP_MEMBERS = 2000
THUMBNAIL_SIZE = (400, 400)

#: Nombres de columna aceptados al importar metadatos (normalizados).
COLUMN_ALIASES: dict[str, str] = {
    "id": "uid",
    "id_imagen": "uid",
    "uid": "uid",
    "identificador": "uid",
    "archivo": "filename",
    "nombre_archivo": "filename",
    "filename": "filename",
    "nombre": "filename",
    "categoria": "category",
    "category": "category",
    "subcategoria": "subcategory",
    "subcategory": "subcategory",
    "grupo": "group",
    "group": "group",
    "descripcion": "description",
    "description": "description",
    "fecha_captura": "capture_date",
    "fecha_de_captura": "capture_date",
    "capture_date": "capture_date",
    "fuente": "source",
    "source": "source",
    "etiqueta": "label",
    "clase": "label",
    "label": "label",
    "observaciones": "observations",
    "observations": "observations",
    "latitud": "latitude",
    "latitude": "latitude",
    "longitud": "longitude",
    "longitude": "longitude",
    "altitud": "altitude",
    "altitude": "altitude",
    "crs": "crs",
    "resolucion_espacial": "spatial_resolution",
    "spatial_resolution": "spatial_resolution",
    "fecha_satelital": "satellite_date",
    "satellite_date": "satellite_date",
    "plataforma": "platform",
    "platform": "platform",
    "sensor": "platform",
    "territorio": "territory",
    "territory": "territory",
}

DATE_FIELDS = ("capture_date", "satellite_date")
NUMERIC_FIELDS = ("latitude", "longitude", "altitude", "spatial_resolution")


# ---------------------------------------------------------------------------
# Utilidades de archivo
# ---------------------------------------------------------------------------
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_key(value: str) -> str:
    """Normaliza encabezados y etiquetas: sin acentos, minúsculas y guiones bajos."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return text


def safe_name(filename: str) -> str:
    """Nombre de archivo seguro (sin rutas ni caracteres problemáticos)."""
    base = Path(str(filename or "archivo")).name
    stem = normalize_key(Path(base).stem)[:80] or "imagen"
    suffix = Path(base).suffix.lower()
    return f"{stem}{suffix}"


def dataset_root(dataset: ImageDataset) -> Path:
    root = settings.uploads_dir / "fase1" / dataset.code
    (root / "originales").mkdir(parents=True, exist_ok=True)
    return root


def thumb_root(dataset: ImageDataset) -> Path:
    root = settings.uploads_dir / "fase1_miniaturas" / dataset.code
    root.mkdir(parents=True, exist_ok=True)
    return root


# ---------------------------------------------------------------------------
# Validación y métricas de la imagen
# ---------------------------------------------------------------------------
def inspect_image(data: bytes, filename: str) -> dict[str, Any]:
    """Comprueba que el archivo es una imagen legible y extrae sus propiedades.

    Devuelve un diccionario con ``ok`` (bool), ``error`` (motivo legible) y, si la
    imagen es válida, formato, dimensiones, modo y métricas visuales básicas.
    """
    result: dict[str, Any] = {
        "ok": False,
        "error": "",
        "format": "",
        "width": 0,
        "height": 0,
        "mode": "",
        "metrics": {},
    }
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        result["error"] = f"Extensión no admitida ({suffix or 'sin extensión'})"
        return result
    if not data:
        result["error"] = "Archivo vacío"
        return result
    if len(data) > MAX_IMAGE_BYTES:
        result["error"] = f"Archivo demasiado grande ({len(data) / 1048576:.1f} MB; máximo 25 MB)"
        return result
    try:
        with PILImage.open(io.BytesIO(data)) as probe:
            probe.verify()  # detecta archivos truncados o corruptos
        with PILImage.open(io.BytesIO(data)) as image:
            image.load()
            result["format"] = image.format or suffix.lstrip(".").upper()
            result["width"], result["height"] = image.size
            result["mode"] = image.mode
            result["metrics"] = visual_metrics(image)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        result["error"] = f"Archivo ilegible o corrupto: {type(exc).__name__}"
        return result
    if result["format"] not in ALLOWED_IMAGE_FORMATS:
        result["error"] = f"Formato no admitido ({result['format']})"
        return result
    result["ok"] = True
    return result


def visual_metrics(image: PILImage.Image) -> dict[str, float]:
    """Métricas visuales usadas por la validación de calidad (Módulo 04).

    Se calculan con NumPy sobre la imagen en escala de grises, sin dependencias
    nativas adicionales (OpenCV no está disponible en este entorno; ver README).
    """
    try:
        gray = np.asarray(image.convert("L").resize((256, 256)), dtype=np.float32)
    except Exception:  # noqa: BLE001 - una imagen rara no debe tumbar la importación
        return {}
    mean = float(gray.mean())
    std = float(gray.std())
    histogram, _ = np.histogram(gray, bins=256, range=(0, 256))
    probabilities = histogram / max(histogram.sum(), 1)
    probabilities = probabilities[probabilities > 0]
    entropy = float(-(probabilities * np.log2(probabilities)).sum())
    # Varianza del laplaciano: aproximación de nitidez / posible desenfoque.
    laplacian = (
        np.roll(gray, 1, axis=0)
        + np.roll(gray, -1, axis=0)
        + np.roll(gray, 1, axis=1)
        + np.roll(gray, -1, axis=1)
        - 4 * gray
    )
    return {
        "brightness": round(mean, 2),
        "contrast": round(std, 2),
        "entropy": round(entropy, 3),
        "sharpness": round(float(laplacian.var()), 2),
    }


def build_thumbnail(data: bytes, destination: Path) -> bool:
    try:
        with PILImage.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail(THUMBNAIL_SIZE)
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.save(destination, format="JPEG", quality=82, optimize=True)
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------
# Registro de imágenes
# ---------------------------------------------------------------------------
def _next_uid(db: Session, dataset: ImageDataset) -> int:
    """Último sufijo numérico usado en los UID del dataset (0 si aún no hay)."""
    prefix = f"IMG-{dataset.id:03d}-"
    last = db.execute(
        select(func.max(cast(func.substr(Image.uid, len(prefix) + 1), Integer))).where(
            Image.uid.like(f"{prefix}%")
        )
    ).scalar()
    return int(last or 0)


def register_image(
    db: Session,
    dataset: ImageDataset,
    filename: str,
    data: bytes,
    user_id: int | None,
    source: str = "",
) -> dict[str, Any]:
    """Registra una imagen: valida, calcula hash, detecta duplicado y guarda.

    Devuelve un informe por archivo apto para mostrarse como progreso:
    ``{"filename", "status": importada|duplicada|rechazada, "detail", "uid"}``.
    """
    inspection = inspect_image(data, filename)
    digest = sha256_bytes(data)
    if not inspection["ok"]:
        return {
            "filename": filename,
            "status": "rechazada",
            "detail": inspection["error"],
            "sha256": digest,
            "uid": None,
        }

    existing = db.execute(select(Image).where(Image.sha256 == digest)).scalars().first()
    if existing is not None:
        counter = _next_uid(db, dataset) + 1
        uid = f"IMG-{dataset.id:03d}-{counter:05d}"
        image = Image(
            uid=uid,
            dataset_id=dataset.id,
            filename=safe_name(filename),
            stored_path=existing.stored_path,
            thumbnail_path=existing.thumbnail_path,
            sha256=digest,
            size_bytes=len(data),
            format=inspection["format"],
            width=inspection["width"],
            height=inspection["height"],
            mode=inspection["mode"],
            is_readable=True,
            is_duplicate=True,
            duplicate_of_id=existing.id,
            validation_status="observado",
            visual_metrics=inspection["metrics"],
            ingestion_notes="Contenido idéntico a otra imagen (mismo SHA-256); no se copió el archivo.",
            ingested_by=user_id,
        )
        db.add(image)
        db.flush()
        _ensure_metadata(db, image, dataset, source=source, user_id=user_id)
        db.commit()
        return {
            "filename": filename,
            "status": "duplicada",
            "detail": f"Duplicado de {existing.uid}",
            "sha256": digest,
            "uid": uid,
        }

    counter = _next_uid(db, dataset) + 1
    uid = f"IMG-{dataset.id:03d}-{counter:05d}"
    target_dir = dataset_root(dataset) / digest[:2]
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{uid}_{safe_name(filename)}"
    target.write_bytes(data)
    thumbnail = thumb_root(dataset) / f"{uid}.jpg"
    build_thumbnail(data, thumbnail)

    image = Image(
        uid=uid,
        dataset_id=dataset.id,
        filename=safe_name(filename),
        stored_path=f"/uploads/{target.relative_to(settings.uploads_dir).as_posix()}",
        thumbnail_path=(
            f"/uploads/{thumbnail.relative_to(settings.uploads_dir).as_posix()}"
            if thumbnail.exists()
            else ""
        ),
        sha256=digest,
        size_bytes=len(data),
        format=inspection["format"],
        width=inspection["width"],
        height=inspection["height"],
        mode=inspection["mode"],
        is_readable=True,
        is_duplicate=False,
        validation_status="pendiente",
        visual_metrics=inspection["metrics"],
        ingested_by=user_id,
    )
    db.add(image)
    db.flush()
    _ensure_metadata(db, image, dataset, source=source, user_id=user_id)
    db.commit()
    return {
        "filename": filename,
        "status": "importada",
        "detail": f"{inspection['format']} {inspection['width']}×{inspection['height']}",
        "sha256": digest,
        "uid": uid,
    }


def _ensure_metadata(
    db: Session,
    image: Image,
    dataset: ImageDataset,
    source: str = "",
    user_id: int | None = None,
) -> ImageMetadata:
    metadata = ImageMetadata(image_id=image.id, source=source or dataset.source, updated_by=user_id)
    refresh_completeness(metadata)
    db.add(metadata)
    return metadata


def refresh_completeness(metadata: ImageMetadata) -> ImageMetadata:
    """Recalcula el porcentaje de metadatos completos y la lista de campos ausentes."""
    missing: list[str] = []
    for field in REQUIRED_METADATA_FIELDS:
        value = getattr(metadata, field, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(field)
    metadata.missing_fields = missing
    metadata.completeness = round(
        (len(REQUIRED_METADATA_FIELDS) - len(missing)) / len(REQUIRED_METADATA_FIELDS), 4
    )
    return metadata


# ---------------------------------------------------------------------------
# Importación masiva desde ZIP
# ---------------------------------------------------------------------------
def is_zip(data: bytes, filename: str) -> bool:
    return Path(filename).suffix.lower() == ".zip" and zipfile.is_zipfile(io.BytesIO(data))


def import_zip(
    db: Session,
    dataset: ImageDataset,
    data: bytes,
    user_id: int | None,
) -> dict[str, Any]:
    """Importa las imágenes de un ZIP; ignora directorios y archivos no admitidos."""
    if len(data) > MAX_ZIP_BYTES:
        return {
            "ok": False,
            "detail": f"El ZIP supera el máximo de {MAX_ZIP_BYTES // 1048576} MB",
            "results": [],
        }
    results: list[dict[str, Any]] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) > MAX_ZIP_MEMBERS:
            return {
                "ok": False,
                "detail": f"El ZIP contiene {len(members)} archivos; el máximo es {MAX_ZIP_MEMBERS}",
                "results": [],
            }
        for member in members:
            name = Path(member.filename).name
            suffix = Path(name).suffix.lower()
            if suffix not in ALLOWED_EXTENSIONS:
                # Los archivos no admitidos se informan, no se descartan en silencio.
                results.append(
                    {
                        "filename": member.filename,
                        "status": "rechazada",
                        "detail": f"Extensión no admitida ({suffix or 'sin extensión'})",
                        "uid": None,
                    }
                )
                continue
            try:
                payload = archive.read(member)
            except (RuntimeError, zipfile.BadZipFile) as exc:  # ZIP cifrado o dañado
                results.append(
                    {
                        "filename": member.filename,
                        "status": "rechazada",
                        "detail": f"No se pudo extraer: {exc}",
                        "uid": None,
                    }
                )
                continue
            results.append(register_image(db, dataset, name, payload, user_id))
    imported = sum(1 for r in results if r["status"] == "importada")
    duplicates = sum(1 for r in results if r["status"] == "duplicada")
    rejected = sum(1 for r in results if r["status"] == "rechazada")
    return {
        "ok": True,
        "detail": f"{imported} importadas · {duplicates} duplicadas · {rejected} rechazadas",
        "imported": imported,
        "duplicates": duplicates,
        "rejected": rejected,
        "results": results,
    }


# ---------------------------------------------------------------------------
# Importación de metadatos (CSV / XLSX / JSON)
# ---------------------------------------------------------------------------
def parse_metadata_file(data: bytes, filename: str) -> list[dict[str, Any]]:
    """Lee un archivo de metadatos y devuelve filas con claves normalizadas."""
    suffix = Path(filename).suffix.lower()
    rows: list[dict[str, Any]] = []
    if suffix == ".csv":
        text = data.decode("utf-8-sig", errors="replace")
        sample = text[:4096]
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        rows = [dict(row) for row in reader]
    elif suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = workbook[workbook.sheetnames[0]]
        values = list(sheet.iter_rows(values_only=True))
        if values:
            headers = [str(cell or "").strip() for cell in values[0]]
            for line in values[1:]:
                if not any(cell not in (None, "") for cell in line):
                    continue
                rows.append({headers[i]: line[i] for i in range(min(len(headers), len(line)))})
        workbook.close()
    elif suffix == ".json":
        payload = json.loads(data.decode("utf-8", errors="replace"))
        if isinstance(payload, dict):
            payload = payload.get("items") or payload.get("rows") or payload.get("data") or []
        if not isinstance(payload, list):
            raise ValueError("El JSON debe contener una lista de objetos")
        rows = [row for row in payload if isinstance(row, dict)]
    else:
        raise ValueError("Formato de metadatos no admitido (use CSV, XLSX o JSON)")

    normalized: list[dict[str, Any]] = []
    for row in rows:
        clean: dict[str, Any] = {}
        for key, value in row.items():
            if key is None:
                continue
            alias = COLUMN_ALIASES.get(normalize_key(key))
            if alias is None:
                continue
            clean[alias] = value
        if clean:
            normalized.append(clean)
    return normalized


def _coerce(field: str, value: Any) -> Any:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if field in DATE_FIELDS:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value).strip()[:10]
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None
    if field in NUMERIC_FIELDS:
        try:
            return float(str(value).replace(",", "."))
        except ValueError:
            return None
    return str(value).strip()


def apply_metadata_rows(
    db: Session,
    dataset: ImageDataset,
    rows: Iterable[dict[str, Any]],
    user_id: int | None,
) -> dict[str, Any]:
    """Aplica filas de metadatos por UID o por nombre de archivo.

    Las categorías y los grupos que no existan se crean, para que la importación
    desde CSV no exija preparar el catálogo antes.
    """
    images = db.execute(select(Image).where(Image.dataset_id == dataset.id)).scalars().all()
    by_uid = {image.uid.lower(): image for image in images}
    # Los nombres se comparan normalizados (sin acentos, minúsculas, separadores
    # unificados), de modo que "Bosque 001.JPG" coincide con "bosque_001.jpg".
    by_name: dict[str, Image] = {}
    for image in images:
        by_name.setdefault(normalize_key(image.filename), image)
        by_name.setdefault(normalize_key(Path(image.filename).stem), image)

    applied = 0
    unmatched: list[str] = []
    changed_fields = 0
    for row in rows:
        uid = str(row.get("uid") or "").strip().lower()
        filename = str(row.get("filename") or "").strip()
        image = by_uid.get(uid) if uid else None
        if image is None and filename:
            image = (
                by_name.get(normalize_key(Path(filename).name))
                or by_name.get(normalize_key(Path(filename).stem))
            )
        if image is None:
            unmatched.append(row.get("uid") or row.get("filename") or "(sin identificador)")
            continue
        metadata = image.metadata_row
        if metadata is None:
            metadata = ImageMetadata(image_id=image.id)
            db.add(metadata)
        for field, value in row.items():
            if field in {"uid", "filename"}:
                continue
            if field == "category":
                category = _resolve_category(db, dataset, value)
                if category is not None:
                    metadata.category_id = category.id
                continue
            if field == "group":
                group = _resolve_group(db, dataset, value)
                if group is not None:
                    metadata.group_id = group.id
                continue
            if not hasattr(metadata, field):
                continue
            coerced = _coerce(field, value)
            old = getattr(metadata, field)
            if coerced is not None and coerced != old:
                setattr(metadata, field, coerced)
                _record_history(db, image.id, field, old, coerced, "importación de metadatos", user_id)
                changed_fields += 1
        refresh_completeness(metadata)
        applied += 1
    db.commit()
    return {
        "rows": applied,
        "unmatched": unmatched,
        "changed_fields": changed_fields,
        "detail": (
            f"{applied} filas aplicadas · {changed_fields} campos actualizados · "
            f"{len(unmatched)} filas sin coincidencia"
        ),
    }


def _resolve_category(db: Session, dataset: ImageDataset, value: Any) -> ImageCategory | None:
    name = str(value or "").strip()
    if not name:
        return None
    code = normalize_key(name)[:40]
    category = db.execute(
        select(ImageCategory).where(
            ImageCategory.dataset_id == dataset.id, ImageCategory.code == code
        )
    ).scalars().first()
    if category is None:
        category = ImageCategory(dataset_id=dataset.id, code=code, name=name.title())
        db.add(category)
        db.flush()
    return category


def _resolve_group(db: Session, dataset: ImageDataset, value: Any) -> ImageGroup | None:
    name = str(value or "").strip()
    if not name:
        return None
    code = normalize_key(name)[:40]
    group = db.execute(
        select(ImageGroup).where(ImageGroup.dataset_id == dataset.id, ImageGroup.code == code)
    ).scalars().first()
    if group is None:
        group = ImageGroup(dataset_id=dataset.id, code=code, name=name.title())
        db.add(group)
        db.flush()
    return group


def _record_history(
    db: Session,
    image_id: int,
    field: str,
    old: Any,
    new: Any,
    reason: str,
    user_id: int | None,
) -> None:
    def text(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        return str(value)

    db.add(
        ImageHistory(
            image_id=image_id,
            field=field,
            old_value=text(old),
            new_value=text(new),
            reason=reason[:200],
            changed_by=user_id,
        )
    )


def update_metadata(
    db: Session,
    image: Image,
    changes: dict[str, Any],
    user_id: int | None,
    reason: str = "edición de metadatos",
) -> ImageMetadata:
    """Aplica cambios individuales o masivos y deja rastro en el historial."""
    metadata = image.metadata_row
    if metadata is None:
        metadata = ImageMetadata(image_id=image.id)
        db.add(metadata)
        db.flush()
    for field, value in changes.items():
        if field == "category_id":
            old = metadata.category_id
            metadata.category_id = value
            if old != value:
                _record_history(db, image.id, field, old, value, reason, user_id)
            continue
        if field == "group_id":
            old = metadata.group_id
            metadata.group_id = value
            if old != value:
                _record_history(db, image.id, field, old, value, reason, user_id)
            continue
        if not hasattr(metadata, field):
            continue
        old = getattr(metadata, field)
        if old != value:
            setattr(metadata, field, value)
            _record_history(db, image.id, field, old, value, reason, user_id)
    refresh_completeness(metadata)
    metadata.updated_by = user_id
    return metadata


def storage_stats(dataset: ImageDataset) -> dict[str, Any]:
    root = settings.uploads_dir / "fase1" / dataset.code
    total = 0
    if root.exists():
        total = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    return {"bytes": total, "megabytes": round(total / 1048576, 2), "root": str(root)}
