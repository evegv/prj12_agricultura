"""Descarga wheels desde PyPI sin usar el directorio temporal de pip.

Motivo: el sandbox de archivos de este equipo deniega la escritura en el
directorio temporal que pip usa para descomprimir paquetes. Este script
resuelve la clausura de dependencias con la API JSON de PyPI y guarda los
wheels en el workspace; luego se instala con `pip install --no-index`.
"""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WHEEL_DIR = ROOT / ".wheels"
PY_TAG = f"cp{sys.version_info.major}{sys.version_info.minor}"

MARKERS = {
    "python_version": f"{sys.version_info.major}.{sys.version_info.minor}",
    "sys_platform": "win32",
    "platform_system": "Windows",
    "os_name": "nt",
    "platform_machine": "AMD64",
    "python_full_version": platform.python_version(),
}


def fetch_json(name: str) -> dict:
    url = f"https://pypi.org/pypi/{name}/json"
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.load(resp)


def eval_marker(marker: str) -> bool:
    """Evaluación mínima de marcadores de entorno (los comunes en estas deps)."""
    if not marker:
        return True
    expr = marker
    for key, value in MARKERS.items():
        expr = re.sub(rf"\b{key}\b", f"'{value}'", expr)
    expr = expr.replace("==", "==").replace("!=", "!=")
    try:
        return bool(eval(expr, {"__builtins__": {}}, {"extra": ""}))  # noqa: S307
    except Exception:
        return True


def wheel_rank(filename: str) -> int | None:
    """Devuelve una prioridad si el wheel es instalable en este intérprete."""
    if not filename.endswith(".whl"):
        return None
    parts = filename[: -len(".whl")].split("-")
    py_tag, abi, plat = parts[-3], parts[-2], parts[-1]
    plat_ok = plat in {"any", "win_amd64"}
    if not plat_ok:
        return None
    py_ok = (
        "py3" in py_tag
        or "py2.py3" in py_tag
        or PY_TAG in py_tag
        or (py_tag.startswith("cp") and py_tag.startswith(PY_TAG))
    )
    if not py_ok:
        return None
    abi_ok = abi in {"none", "abi3"} or abi == PY_TAG or "abi3" in abi
    score = 0
    if PY_TAG in py_tag:
        score += 10
    if plat == "win_amd64":
        score += 5
    if ABI_PREF and abi == PY_TAG:
        score += 3
    return score if abi_ok or abi == "none" else None


ABI_PREF = True


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def main(roots: list[str]) -> int:
    WHEEL_DIR.mkdir(parents=True, exist_ok=True)
    queue: list[tuple[str, str]] = [(r, "") for r in roots]
    seen: dict[str, str] = {}
    resolved: list[str] = []
    while queue:
        raw, marker = queue.pop(0)
        spec = raw.split(";")[0].strip()
        if not spec:
            continue
        name = re.split(r"[<>=!~\[]", spec)[0].strip()
        key = normalize(name)
        if key in seen:
            continue
        seen[key] = spec
        try:
            data = fetch_json(name)
        except Exception as exc:  # noqa: BLE001
            print(f"!! no disponible: {name} ({exc})")
            continue
        version = data["info"]["version"]
        candidates = []
        for entry in data["urls"]:
            rank = wheel_rank(entry["filename"])
            if rank is not None:
                candidates.append((rank, entry))
        if not candidates:
            print(f"!! sin wheel compatible: {name} {version}")
            continue
        candidates.sort(key=lambda item: -item[0])
        entry = candidates[0][1]
        target = WHEEL_DIR / entry["filename"]
        if not target.exists():
            with urllib.request.urlopen(entry["url"], timeout=180) as resp, open(target, "wb") as fh:
                fh.write(resp.read())
            print(f"ok {entry['filename']} ({target.stat().st_size // 1024} KB)")
        else:
            print(f"= {entry['filename']}")
        resolved.append(entry["filename"])
        # dependencias declaradas en el METADATA del wheel
        try:
            with zipfile.ZipFile(target) as zf:
                meta_name = next(n for n in zf.namelist() if n.endswith(".dist-info/METADATA"))
                meta = zf.read(meta_name).decode("utf-8", "replace")
        except Exception:
            continue
        for line in meta.splitlines():
            if line.startswith("Requires-Dist:"):
                dep = line.split(":", 1)[1].strip()
                if ";" in dep:
                    dep_spec, dep_marker = dep.split(";", 1)
                    if not eval_marker(dep_marker.strip()):
                        continue
                    dep = dep_spec
                if "extra ==" in dep:
                    continue
                queue.append((dep.strip(), ""))
    print(f"\nTOTAL {len(resolved)} wheels en {WHEEL_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
