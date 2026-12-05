"""Renderizado de mapas, superposiciones, máscaras y comparaciones.

Todas las figuras se guardan en ``backend/static/fase4/`` y se sirven por la API estática.
Se usa una escala verde coherente con el resto de la plataforma.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

GREEN_STOPS = [
    (0.00, (247, 252, 249)),
    (0.30, (198, 229, 211)),
    (0.55, (116, 196, 143)),
    (0.78, (244, 196, 106)),
    (0.90, (219, 128, 74)),
    (1.00, (150, 52, 40)),
]


def _palette(value: np.ndarray) -> np.ndarray:
    values = np.clip(np.asarray(value, dtype=np.float32), 0, 1)
    output = np.zeros(values.shape + (3,), dtype=np.uint8)
    stops = np.array([stop[0] for stop in GREEN_STOPS])
    colors = np.array([stop[1] for stop in GREEN_STOPS], dtype=np.float32)
    for channel in range(3):
        output[..., channel] = np.interp(values, stops, colors[:, channel]).astype(np.uint8)
    return output


def stretch(heatmap: np.ndarray, low: float = 0.15, high: float = 0.95) -> np.ndarray:
    """Reescala el mapa entre sus percentiles para que las zonas activas destaquen."""
    array = np.asarray(heatmap, dtype=np.float32)
    lower = float(np.percentile(array, low * 100))
    upper = float(np.percentile(array, high * 100))
    if upper <= lower:
        return np.zeros_like(array)
    return np.clip((array - lower) / (upper - lower), 0.0, 1.0)


def to_heatmap_image(
    heatmap: np.ndarray, size: tuple[int, int] | None = None, apply_stretch: bool = True
) -> Image.Image:
    array = np.asarray(heatmap, dtype=np.float32)
    image = Image.fromarray((np.clip(array, 0, 1) * 255).astype(np.uint8), mode="L")
    if size and image.size != size:
        image = image.resize(size, resample=Image.BICUBIC)
    array = np.asarray(image, dtype=np.float32) / 255.0
    if apply_stretch:
        array = stretch(array)
    return Image.fromarray(_palette(array), mode="RGB")


def overlay(image: Image.Image, heatmap: np.ndarray, alpha: float = 0.45) -> Image.Image:
    base = image.convert("RGB")
    colored = to_heatmap_image(heatmap, base.size)
    return Image.blend(base, colored, alpha=alpha)


def highlighted(image: Image.Image, mask: np.ndarray, alpha: float = 0.5) -> Image.Image:
    base = np.asarray(image.convert("RGB"), dtype=np.float32)
    mask_array = np.asarray(mask, dtype=bool)
    tint = np.zeros_like(base)
    tint[..., 1] = 200
    tint[..., 2] = 120
    output = base.copy()
    output[mask_array] = base[mask_array] * (1 - alpha) + tint[mask_array] * alpha
    return Image.fromarray(output.clip(0, 255).astype(np.uint8))


def mask_overlay(image: Image.Image, mask: np.ndarray) -> Image.Image:
    return highlighted(image, mask, alpha=0.45)


def mask_image(mask: np.ndarray) -> Image.Image:
    """Máscara binaria como imagen en blanco sobre negro."""
    return Image.fromarray((np.asarray(mask, dtype=bool) * 255).astype(np.uint8), mode="L").convert("RGB")


def comparison_panel(images: list[tuple[str, Image.Image]], size: tuple[int, int] = (256, 256)) -> Image.Image:
    """Panel horizontal con títulos, para comparar explicaciones."""
    columns = len(images)
    margin, title_height = 8, 22
    width = columns * size[0] + (columns + 1) * margin
    height = size[1] + title_height + 2 * margin
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    for index, (title, image) in enumerate(images):
        x = margin + index * (size[0] + margin)
        canvas.paste(image.convert("RGB").resize(size, resample=Image.BICUBIC), (x, margin + title_height))
        draw.text((x + 4, margin + 4), title[:40], fill=(26, 61, 43))
    return canvas


def channel_attention_chart(values: np.ndarray, path: Path, top: int = 24, title: str = "Atención por canal") -> Path:
    """Gráfico de barras de los canales más activados (atención por canal, no espacial)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    array = np.asarray(values, dtype=float)
    order = np.argsort(array)[::-1][:top]
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(7.0, 2.8), dpi=170)
    axis.bar([str(index) for index in order], array[order], color="#2d6a4f")
    axis.set_title(title, fontsize=9, color="#1a3d2b")
    axis.set_xlabel("Canal", fontsize=8)
    axis.set_ylabel("Peso de atención", fontsize=8)
    axis.tick_params(labelsize=6)
    axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    figure.savefig(path, facecolor="white")
    plt.close(figure)
    return path


def save(image: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path
