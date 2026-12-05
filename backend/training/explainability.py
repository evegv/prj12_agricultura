"""Explicabilidad: Grad-CAM e Integrated Gradients.

Ambos métodos se calculan sobre el checkpoint del fold externo indicado, con la misma
normalización usada al entrenar (guardada en el checkpoint). Los mapas muestran las
regiones que más influyen en la respuesta del modelo; no demuestran causalidad ni
verifican por sí mismos un fenómeno ambiental.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
import torch
from PIL import Image

matplotlib.use("Agg")
from matplotlib import colormaps  # noqa: E402

from training.augmentation import build_eval_transform  # noqa: E402
from training.checkpoint_manager import load_checkpoint  # noqa: E402
from training.model_selector import build_model, find_gradcam_target  # noqa: E402

REGIONS = ("superior izquierda", "superior centro", "superior derecha",
           "media izquierda", "centro", "media derecha",
           "inferior izquierda", "inferior centro", "inferior derecha")


def load_fold_model(checkpoint_path: str, device: torch.device | None = None):
    """Reconstruye el modelo del fold desde su checkpoint."""
    device = device or torch.device("cpu")
    payload = torch.load(checkpoint_path, map_location=device, weights_only=False)
    meta = payload.get("meta", {})
    classes = meta.get("classes") or []
    model, _head, _report = build_model(
        meta.get("model_code", "resnet50"),
        n_classes=max(2, len(classes)),
        dropout=float((meta.get("params") or {}).get("dropout", 0.3)),
        use_pretrained=False,          # los pesos vienen del checkpoint
        strategy="full",
    )
    load_checkpoint(checkpoint_path, model, device)
    return model.to(device).eval(), meta


def prepare_input(image_path: Path, image_size: int, mean, std) -> torch.Tensor:
    from torchvision.transforms import v2

    with Image.open(image_path) as handle:
        image = handle.convert("RGB")
    # Las transformaciones de evaluación operan sobre tensores uint8 [C,H,W];
    # por eso la imagen PIL se convierte antes de aplicar Normalize.
    tensor = v2.functional.pil_to_tensor(image)
    transform = build_eval_transform(image_size, tuple(mean), tuple(std))
    return transform(tensor).unsqueeze(0)


def _to_heatmap(tensor: torch.Tensor, size: int) -> np.ndarray:
    array = tensor.detach().cpu().numpy()
    array = np.maximum(array, 0)
    if array.max() > 0:
        array = array / array.max()
    return np.asarray(Image.fromarray((array * 255).astype(np.uint8)).resize((size, size), Image.BILINEAR)) / 255.0


def _activation_map(activations: torch.Tensor) -> torch.Tensor:
    """Reduce activaciones [B,C,H,W] o [B,N,C] a un mapa 2D."""
    if activations.dim() == 4:
        return activations
    # Vision Transformer: descarta el token CLS y reconstruye la rejilla
    tokens = activations[:, 1:, :]
    side = int(round(tokens.shape[1] ** 0.5))
    if side * side != tokens.shape[1]:
        side = int(np.floor(tokens.shape[1] ** 0.5))
        tokens = tokens[:, : side * side, :]
    batch, _n, channels = tokens.shape
    return tokens.reshape(batch, side, side, channels).permute(0, 3, 1, 2).contiguous()


def grad_cam(model, tensor: torch.Tensor, model_code: str, class_index: int | None = None):
    """Devuelve (mapa, probabilidades, clase predicha)."""
    target = find_gradcam_target(model, model_code)
    store: dict[str, torch.Tensor] = {}

    def forward_hook(_module, _inputs, output):
        store["activations"] = output

    def backward_hook(_module, _grad_input, grad_output):
        store["gradients"] = grad_output[0]

    handle_forward = target.register_forward_hook(forward_hook)
    handle_backward = target.register_full_backward_hook(backward_hook)
    try:
        model.zero_grad(set_to_none=True)
        output = model(tensor)
        probabilities = torch.softmax(output, dim=1)[0]
        predicted = int(output.argmax(dim=1).item()) if class_index is None else int(class_index)
        score = output[0, predicted]
        score.backward(retain_graph=False)
        activations = _activation_map(store["activations"])
        gradients = _activation_map(store["gradients"])
        weights = gradients.mean(dim=(2, 3), keepdim=True)
        cam = torch.relu((weights * activations).sum(dim=1))[0]
        heatmap = _to_heatmap(cam, tensor.shape[-1])
    finally:
        handle_forward.remove()
        handle_backward.remove()
    return heatmap, probabilities.detach().cpu().numpy(), predicted


def integrated_gradients(model, tensor: torch.Tensor, steps: int = 24):
    """Atribución por integración de gradientes desde una línea base negra."""
    baseline = torch.zeros_like(tensor)
    total = torch.zeros_like(tensor)
    model.zero_grad(set_to_none=True)
    for alpha in np.linspace(1.0 / steps, 1.0, steps):
        interpolated = (baseline + alpha * (tensor - baseline)).requires_grad_(True)
        output = model(interpolated)
        predicted = int(output.argmax(dim=1).item())
        output[0, predicted].backward()
        total += interpolated.grad.detach()
        model.zero_grad(set_to_none=True)
    average = total / steps
    attribution = (tensor - baseline) * average
    attribution = attribution.abs().sum(dim=1)[0]
    return _to_heatmap(attribution, tensor.shape[-1]), predicted


def render(original_path: Path, heatmap: np.ndarray, output_dir: Path, stem: str, static_root: Path) -> dict:
    """Guarda imagen original, mapa de calor y superposición; devuelve rutas web."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(original_path) as handle:
        original = handle.convert("RGB").resize((heatmap.shape[1], heatmap.shape[0]))
    original.save(output_dir / f"{stem}_original.png")

    coloured = (colormaps["jet"](heatmap)[:, :, :3] * 255).astype(np.uint8)
    heat_image = Image.fromarray(coloured)
    heat_image.save(output_dir / f"{stem}_heatmap.png")

    overlay = Image.blend(original, heat_image, alpha=0.45)
    overlay.save(output_dir / f"{stem}_overlay.png")
    relative = output_dir.relative_to(static_root).as_posix()
    return {
        "original": f"/static/{relative}/{stem}_original.png",
        "heatmap": f"/static/{relative}/{stem}_heatmap.png",
        "overlay": f"/static/{relative}/{stem}_overlay.png",
    }


def regions(heatmap: np.ndarray) -> list[dict]:
    """Participación de la activación en una rejilla 3×3 (interpretación legible)."""
    side = heatmap.shape[0]
    step = max(1, side // 3)
    total = float(heatmap.sum()) or 1.0
    result = []
    for row in range(3):
        for column in range(3):
            block = heatmap[row * step : (row + 1) * step, column * step : (column + 1) * step]
            share = float(block.sum()) / total
            result.append(
                {
                    "region": REGIONS[row * 3 + column],
                    "share": round(share, 4),
                }
            )
    return sorted(result, key=lambda item: item["share"], reverse=True)


def interpret(predicted: str, real: str | None, confidence: float, top_regions: list[dict], method: str) -> str:
    """Interpretación en lenguaje natural a partir de los datos calculados."""
    method_label = "Grad-CAM" if method == "grad_cam" else "Integrated Gradients"
    top = top_regions[0] if top_regions else None
    pieces = [
        f"El modelo predijo «{predicted}» con una confianza de {confidence * 100:.1f} %."
    ]
    if real:
        pieces.append(
            "La clase real coincide con la predicción."
            if real == predicted
            else f"La clase real era «{real}», por lo que se trata de un error de clasificación."
        )
    if top:
        pieces.append(
            f"Con {method_label}, la mayor contribución a esa respuesta se concentra en la región "
            f"{top['region']} ({top['share'] * 100:.1f} % de la activación total)."
        )
    pieces.append(
        "El mapa señala regiones asociadas a la respuesta del modelo, no una prueba causal ni "
        "una verificación del fenómeno ambiental."
    )
    return " ".join(pieces)
