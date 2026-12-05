"""Descarga wheels compatibles con este intérprete desde la API JSON de PyPI.

Se usa porque pip no puede escribir en su directorio temporal dentro del entorno de
este equipo. Resuelve las dependencias declaradas por cada paquete (sin extras) y
elige el archivo más adecuado: cp312-win_amd64, abi3-win_amd64 o py3-none-any.

Uso:
    python tools/fetch_ml_wheels.py                 # instala el stack de la Fase 2
    python tools/fetch_ml_wheels.py --list          # solo muestra lo que descargaría
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent
WHEELS = ROOT / ".wheels"
LIBS = ROOT / ".pylibs"

#: Paquetes raíz del módulo de entrenamiento (versiones verificadas entre sí).
TARGETS = [
    ("torch", "2.15.0"),
    ("torchvision", "0.29.2"),
    ("optuna", None),
]

SKIP_MARKERS = ("extra ==", "sys_platform == 'darwin'", "platform_system == 'Darwin'")


def _load(package: str, version: str | None = None) -> dict:
    url = f"https://pypi.org/pypi/{package}/{version}/json" if version else f"https://pypi.org/pypi/{package}/json"
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def _installed(package: str) -> bool:
    normalized = package.lower().replace("-", "_")
    if any((LIBS / f"{normalized}-{v}" ).exists() for v in ("",)):
        pass
    if (LIBS / normalized).is_dir():
        return True
    return any(
        path.name.lower().replace("-", "_").startswith(f"{normalized}-")
        for path in LIBS.glob("*.dist-info")
    )


def _score(filename: str) -> int | None:
    """Prioriza cp312 win_amd64; acepta pure-python; descarta otras plataformas."""
    name = filename.lower()
    if name.endswith(".tar.gz") or name.endswith(".zip"):
        return None
    if "win_amd64" in name and "cp312" in name:
        return 100
    if "win_amd64" in name and ("py3-none" in name or "abi3" in name):
        return 80
    if ("py3-none-any" in name or "py2.py3-none-any" in name) and "win" not in name:
        return 60
    return None


def _pick(data: dict) -> dict | None:
    best = None
    best_score = -1
    for item in data["urls"]:
        score = _score(item["filename"])
        if score is None or not item["filename"].endswith(".whl"):
            continue
        if score > best_score:
            best = item
            best_score = score
    return best


def resolve(roots: list[tuple[str, str | None]], limit: int = 120) -> list[dict]:
    queue = list(roots)
    selected: dict[str, dict] = {}
    seen: set[str] = set()
    while queue and len(seen) < limit:
        package, version = queue.pop(0)
        key = package.lower()
        if key in seen:
            continue
        seen.add(key)
        if _installed(package) and (package, version) not in roots:
            continue
        try:
            data = _load(package, version)
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {package}: no se pudo consultar ({exc})")
            continue
        wheel = _pick(data)
        if wheel is None:
            print(f"  ! {package}: sin wheel compatible (versión {data['info']['version']})")
            continue
        selected[key] = {"name": package, "version": data["info"]["version"], "url": wheel["url"],
                         "filename": wheel["filename"], "size": wheel["size"]}
        for raw in data["info"].get("requires_dist") or []:
            try:
                requirement = Requirement(raw)
            except Exception:  # noqa: BLE001
                continue
            if requirement.marker and not requirement.marker.evaluate():
                # Los marcadores de entorno (por ejemplo platform_system == 'Linux')
                # descartan las dependencias CUDA en Windows sin instalar nada.
                continue
            pinned = None
            for spec in requirement.specifier:
                if spec.operator in ("==", "==="):
                    pinned = spec.version.split(";")[0].strip()
            queue.append((requirement.name, pinned))
    return list(selected.values())


def download(items: list[dict], dry_run: bool) -> int:
    WHEELS.mkdir(exist_ok=True)
    total = 0
    for item in items:
        target = WHEELS / item["filename"]
        if target.exists() and target.stat().st_size == item["size"]:
            print(f"  = {item['filename']} (ya descargado)")
            total += 1
            continue
        print(f"  + {item['filename']} ({item['size'] / 1048576:.1f} MB)")
        if dry_run:
            total += 1
            continue
        with urllib.request.urlopen(item["url"], timeout=600) as response, target.open("wb") as handle:
            while True:
                block = response.read(1024 * 512)
                if not block:
                    break
                handle.write(block)
        total += 1
    return total


if __name__ == "__main__":
    dry_run = "--list" in sys.argv
    print(f"Resolviendo {len(TARGETS)} paquetes raíz…")
    items = resolve(TARGETS)
    print(f"\n{len(items)} wheels a descargar:")
    for item in items:
        print(f"  - {item['name']}=={item['version']}  {item['filename']}")
    print()
    count = download(items, dry_run)
    print(f"\n{count} wheels {'listados' if dry_run else 'en'} {WHEELS}")
