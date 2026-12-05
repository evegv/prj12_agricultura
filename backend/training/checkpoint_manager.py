"""Gestión de checkpoints: guardado atómico, huella y carga."""
from __future__ import annotations

import hashlib
from pathlib import Path

import torch


def checkpoint_dir(base: Path, experiment_code: str) -> Path:
    target = base / experiment_code
    target.mkdir(parents=True, exist_ok=True)
    return target


def save_checkpoint(model: torch.nn.Module, path: Path, meta: dict) -> dict:
    """Guarda el estado del modelo y devuelve tamaño y SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    torch.save({"state_dict": model.state_dict(), "meta": meta}, temporary)
    temporary.replace(path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "epoch": int(meta.get("epoch", 0)),
        "val_loss": float(meta.get("val_loss", 0.0)),
        "val_f1_macro": float(meta.get("val_f1_macro", 0.0)),
    }


def load_checkpoint(path: str | Path, model: torch.nn.Module, device: torch.device) -> dict:
    payload = torch.load(Path(path), map_location=device, weights_only=False)
    model.load_state_dict(payload["state_dict"])
    model.to(device)
    model.eval()
    return payload.get("meta", {})
