"""Carga y partición del dataset de imágenes para la Fase 2.

Reglas de integridad aplicadas antes de cualquier entrenamiento:

* solo imágenes con categoría declarada y archivo presente en disco;
* se excluyen los duplicados por SHA-256 (evitan fuga entre folds);
* se excluyen los registros marcados como inválidos por la validación de la Fase 1;
* las clases con menos muestras que el mínimo configurado se descartan y se informan;
* si no es posible construir los folds solicitados, se lanza ``DatasetError`` con la
  explicación, sin reducir el número de folds en silencio.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models_images import Image as ImageRow
from app.models_images import ImageCategory, ImageDataset, ImageMetadata


class DatasetError(RuntimeError):
    """El dataset no permite ejecutar la validación cruzada solicitada."""


@dataclass
class DatasetBundle:
    dataset_id: int
    dataset_code: str
    dataset_name: str
    classes: list[str]
    uids: list[str]
    image_ids: list[int]
    paths: list[str]
    groups: list[str] | None
    labels: torch.Tensor
    images: torch.Tensor            # uint8 [N, 3, H, W]
    image_size: int
    exclusions: dict = field(default_factory=dict)

    @property
    def n_samples(self) -> int:
        return int(self.labels.numel())

    @property
    def n_classes(self) -> int:
        return len(self.classes)

    def summary(self) -> dict:
        counts = np.bincount(self.labels.numpy(), minlength=self.n_classes)
        group_values = sorted({value for value in (self.groups or []) if value})
        return {
            "dataset_id": self.dataset_id,
            "dataset_code": self.dataset_code,
            "dataset_name": self.dataset_name,
            "samples": self.n_samples,
            "classes": self.classes,
            "class_counts": {name: int(counts[index]) for index, name in enumerate(self.classes)},
            "groups": group_values,
            "image_size": self.image_size,
            "exclusions": self.exclusions,
        }


def _absolute(upload_path: str) -> Path:
    return settings.uploads_dir / upload_path.removeprefix("/uploads/")


def describe_dataset(db: Session, dataset_id: int, min_class_samples: int = 5) -> dict:
    """Resumen ligero del dataset (sin cargar píxeles) y comprobación de folds.

    Se usa en la interfaz antes de lanzar un experimento: informa de las clases
    utilizables, los grupos disponibles y si es posible construir 5×3 particiones.
    """
    dataset = db.get(ImageDataset, dataset_id)
    if dataset is None:
        raise DatasetError(f"El dataset {dataset_id} no existe")
    categories = {
        row.id: row.name
        for row in db.execute(
            select(ImageCategory).where(ImageCategory.dataset_id == dataset_id)
        ).scalars()
    }
    rows = db.execute(
        select(ImageRow, ImageMetadata)
        .join(ImageMetadata, ImageMetadata.image_id == ImageRow.id)
        .where(ImageRow.dataset_id == dataset_id)
    ).all()

    counts: dict[str, int] = {}
    groups: dict[str, int] = {}
    class_groups: dict[str, set[str]] = {}
    excluded = {"sin_categoria": 0, "duplicadas": 0, "invalidas": 0}
    for image, metadata in rows:
        if not metadata or not metadata.category_id or metadata.category_id not in categories:
            excluded["sin_categoria"] += 1
            continue
        if image.is_duplicate:
            excluded["duplicadas"] += 1
            continue
        if image.validation_status == "invalido":
            excluded["invalidas"] += 1
            continue
        name = categories[metadata.category_id]
        counts[name] = counts.get(name, 0) + 1
        if metadata.group_id:
            key = f"g{metadata.group_id}"
            groups[key] = groups.get(key, 0) + 1
            class_groups.setdefault(name, set()).add(key)

    usable = {name: count for name, count in counts.items() if count >= min_class_samples}
    total_usable = sum(usable.values())
    # La separación por grupos solo es viable si cada clase aparece en más de un
    # grupo; de lo contrario una partición dejaría clases fuera de algún fold.
    compatible = bool(groups) and all(
        len(class_groups.get(name, set())) >= 2 for name in usable
    )
    return {
        "dataset": {"id": dataset.id, "code": dataset.code, "name": dataset.name, "source_type": dataset.source_type},
        "total_images": len(rows),
        "usable_images": total_usable,
        "classes": [
            {"name": name, "images": count, "usable": count >= min_class_samples,
             "groups": len(class_groups.get(name, set()))}
            for name, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)
        ],
        "usable_classes": len(usable),
        "min_class_samples": min_class_samples,
        "groups": [{"key": key, "images": count} for key, count in sorted(groups.items())],
        "has_groups": bool(groups),
        "grouping_compatible": compatible,
        "excluded": excluded,
        "ready_for_nested_cv": len(usable) >= 2 and all(count >= 5 for count in usable.values()),
    }


def load_bundle(
    db: Session,
    dataset_id: int,
    image_size: int = 224,
    min_class_samples: int = 5,
    include_invalid: bool = False,
    use_groups: bool = True,
    cache_dir: Path | None = None,
) -> DatasetBundle:
    """Construye el conjunto de imágenes en memoria (uint8) y sus etiquetas."""
    dataset = db.get(ImageDataset, dataset_id)
    if dataset is None:
        raise DatasetError(f"El dataset {dataset_id} no existe")

    categories = {
        row.id: row.name
        for row in db.execute(
            select(ImageCategory).where(ImageCategory.dataset_id == dataset_id)
        ).scalars()
    }
    rows = db.execute(
        select(ImageRow, ImageMetadata)
        .join(ImageMetadata, ImageMetadata.image_id == ImageRow.id)
        .where(ImageRow.dataset_id == dataset_id)
        .order_by(ImageRow.uid)
    ).all()

    exclusions = {
        "sin_categoria": 0,
        "duplicadas": 0,
        "invalidas": 0,
        "archivo_ausente": 0,
        "ilegibles": 0,
        "clase_pequena": 0,
    }
    candidates: list[dict] = []
    for image, metadata in rows:
        if not metadata or not metadata.category_id or metadata.category_id not in categories:
            exclusions["sin_categoria"] += 1
            continue
        if image.is_duplicate:
            exclusions["duplicadas"] += 1
            continue
        if not include_invalid and image.validation_status == "invalido":
            exclusions["invalidas"] += 1
            continue
        path = _absolute(image.stored_path) if image.stored_path else None
        if path is None or not path.is_file():
            exclusions["archivo_ausente"] += 1
            continue
        candidates.append(
            {
                "image_id": image.id,
                "uid": image.uid,
                "path": path,
                "label": categories[metadata.category_id],
                "group": (
                    f"g{metadata.group_id}" if use_groups and metadata.group_id else None
                ),
                "sha256": image.sha256,
            }
        )

    if not candidates:
        raise DatasetError(
            "El dataset no tiene imágenes utilizables: todas están sin categoría, "
            "duplicadas, inválidas o con el archivo ausente."
        )

    # Clases con muestras suficientes
    counts: dict[str, int] = {}
    for item in candidates:
        counts[item["label"]] = counts.get(item["label"], 0) + 1
    usable_labels = sorted(name for name, count in counts.items() if count >= min_class_samples)
    exclusions["clase_pequena"] = sum(count for name, count in counts.items() if name not in usable_labels)
    if len(usable_labels) < 2:
        raise DatasetError(
            "Se necesitan al menos dos clases con "
            f"{min_class_samples} imágenes o más; encontradas: "
            + ", ".join(f"{name} ({count})" for name, count in sorted(counts.items()))
        )
    candidates = [item for item in candidates if item["label"] in usable_labels]

    # Deduplicación defensiva por hash (por si la marca is_duplicate no estuviera puesta)
    seen: set[str] = set()
    unique: list[dict] = []
    for item in candidates:
        if item["sha256"] in seen:
            exclusions["duplicadas"] += 1
            continue
        seen.add(item["sha256"])
        unique.append(item)
    candidates = unique

    classes = usable_labels
    label_index = {name: index for index, name in enumerate(classes)}
    tensors: list[torch.Tensor] = []
    labels: list[int] = []
    keep: list[dict] = []
    for item in candidates:
        try:
            with Image.open(item["path"]) as handle:
                image = handle.convert("RGB")
                if image.size != (image_size, image_size):
                    image = image.resize((image_size, image_size), Image.BILINEAR)
                array = np.asarray(image, dtype=np.uint8)
        except Exception:  # noqa: BLE001 - un archivo ilegible no detiene el resto
            exclusions["ilegibles"] += 1
            continue
        tensors.append(torch.from_numpy(np.array(array, dtype=np.uint8, copy=True)).permute(2, 0, 1).contiguous())
        labels.append(label_index[item["label"]])
        keep.append(item)

    if len(keep) < 4:
        raise DatasetError("Quedan menos de 4 imágenes legibles: no es posible entrenar.")

    bundle = DatasetBundle(
        dataset_id=dataset.id,
        dataset_code=dataset.code,
        dataset_name=dataset.name,
        classes=classes,
        uids=[item["uid"] for item in keep],
        image_ids=[item["image_id"] for item in keep],
        paths=[str(item["path"]) for item in keep],
        # Las imágenes sin grupo declarado reciben un grupo propio: así nunca dos de
        # ellas caen en lados distintos de una partición agrupada por error.
        groups=(
            [item["group"] or f"individual-{item['uid']}" for item in keep]
            if use_groups and any(item["group"] for item in keep)
            else None
        ),
        labels=torch.tensor(labels, dtype=torch.long),
        images=torch.stack(tensors),
        image_size=image_size,
        exclusions=exclusions,
    )
    return bundle


def choose_splitter(
    labels: torch.Tensor,
    groups: list[str] | None,
    n_splits: int,
    seed: int,
    requested: str = "auto",
) -> tuple[str, str]:
    """Elige la estrategia de partición viable y explica el motivo.

    La separación por grupos es preferible, pero solo si cada partición conserva
    todas las clases en entrenamiento. Cuando las clases están anidadas en los
    grupos (por ejemplo, todas las imágenes de una categoría pertenecen al mismo
    grupo), esa estrategia es inviable y se recurre a la partición estratificada
    dejando constancia del motivo.
    """
    if requested == "stratified" or not groups:
        return "stratified", (
            "Se usa StratifiedKFold" + ("" if groups else " porque el dataset no declara grupos")
            + "; las particiones conservan la proporción de clases."
        )
    n_classes = len(set(labels.tolist()))
    try:
        split_iter = make_splits(labels, groups, n_splits, seed, "stratified_group")
        complete = all(len(set(labels[train].tolist())) == n_classes for train, _ in split_iter)
    except DatasetError as exc:
        complete = False
        reason = str(exc)
    if complete:
        return "stratified_group", (
            "Se usa StratifiedGroupKFold: ninguna imagen del mismo grupo aparece a la vez "
            "en entrenamiento y validación."
        )
    if requested == "stratified_group":
        raise DatasetError(
            "La separación por grupos no conserva todas las clases en cada fold "
            "(las clases están anidadas en pocos grupos). Cambie la estrategia a "
            "estratificada o revise los grupos del dataset."
        )
    return "stratified", (
        "No fue posible separar por grupos sin perder clases dentro de cada fold, porque las "
        "categorías están anidadas en unos pocos grupos. Se usa StratifiedKFold para garantizar "
        "que todas las clases estén representadas; el riesgo de dependencia por grupo queda "
        "documentado en las limitaciones del experimento."
    )


def make_splits(
    labels: torch.Tensor,
    groups: list[str] | None,
    n_splits: int,
    seed: int,
    splitter: str = "auto",
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Devuelve los pares (entrenamiento, validación) con la estrategia indicada."""
    from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

    y = labels.numpy()
    counts = np.bincount(y)
    if counts.min() < n_splits:
        raise DatasetError(
            f"La clase menos representada tiene {counts.min()} imágenes y se piden "
            f"{n_splits} particiones. Ajuste el número de folds o el mínimo por clase."
        )

    strategy = splitter
    if strategy == "auto":
        strategy = "stratified_group" if groups else "stratified"
    if strategy == "stratified_group":
        if not groups:
            raise DatasetError("No hay grupos disponibles para StratifiedGroupKFold")
        unique_groups = len(set(groups))
        if unique_groups < n_splits:
            raise DatasetError(
                f"Hay {unique_groups} grupos y se piden {n_splits} particiones: "
                "no es posible separar por grupo sin reutilizarlos."
            )
        splitter_obj = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
        return list(splitter_obj.split(np.zeros(len(y)), y, groups=groups))
    splitter_obj = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    return list(splitter_obj.split(np.zeros(len(y)), y))


def feasibility_report(bundle: DatasetBundle, outer_folds: int, inner_folds: int, seed: int, splitter: str) -> dict:
    """Comprueba si el dataset permite la validación anidada solicitada."""
    report: dict = {"ok": False, "problems": [], "warnings": [], "outer_folds": []}
    try:
        outer = make_splits(bundle.labels, bundle.groups, outer_folds, seed, splitter)
    except DatasetError as exc:
        report["problems"].append(str(exc))
        return report

    for fold_index, (train_idx, val_idx) in enumerate(outer, start=1):
        info = {
            "fold": fold_index,
            "n_train": int(len(train_idx)),
            "n_val": int(len(val_idx)),
            "class_counts_val": {},
        }
        inner_ok = True
        try:
            make_splits(bundle.labels[train_idx], None, inner_folds, seed, "stratified")
        except DatasetError as exc:
            inner_ok = False
            report["problems"].append(f"Fold externo {fold_index}: {exc}")
        for class_index, class_name in enumerate(bundle.classes):
            info["class_counts_val"][class_name] = int((bundle.labels[val_idx] == class_index).sum())
        info["inner_ok"] = inner_ok
        report["outer_folds"].append(info)

    report["ok"] = not report["problems"]
    if bundle.groups:
        report["grouping"] = {
            "strategy": "StratifiedGroupKFold",
            "groups": len(set(bundle.groups)),
            "detail": (
                "Las particiones respetan los grupos declarados en los metadatos, de modo "
                "que ninguna imagen del mismo grupo cae a la vez en entrenamiento y validación."
            ),
        }
    else:
        report["grouping"] = {
            "strategy": "StratifiedKFold",
            "groups": 0,
            "detail": (
                "El dataset no tiene grupos declarados: se usa partición estratificada por "
                "clase con semilla reproducible."
            ),
        }
    report["summary"] = bundle.summary()
    return report
