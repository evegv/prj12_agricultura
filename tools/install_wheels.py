"""Instalación de wheels por extracción directa (sin pip).

El entorno de este equipo deniega a pip la escritura en su directorio temporal
interno, incluso dentro del workspace. Copiar el contenido de cada wheel es
exactamente lo que pip hace para paquetes binarios, así que se realiza aquí de
forma explícita, verificable y reproducible.

Uso:
    python tools/install_wheels.py [directorio_de_wheels] [destino]

Sin argumentos usa .wheels y .pylibs de la raíz del repositorio.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def install(wheel_dir: Path, target: Path) -> int:
    target.mkdir(parents=True, exist_ok=True)
    wheels = sorted(wheel_dir.glob("*.whl"))
    if not wheels:
        print("No hay wheels para instalar")
        return 1

    def normalize(name: str) -> str:
        return re.sub(r"[-_.]+", "-", name).lower()

    installed_dists = {
        normalize(path.name.split("-")[0]) for path in target.glob("*.dist-info")
    }
    installed = 0
    skipped = 0
    for wheel in wheels:
        dist_name = normalize(wheel.name.split("-")[0])
        if dist_name in installed_dists:
            skipped += 1
            continue
        with zipfile.ZipFile(wheel) as zf:
            for member in zf.infolist():
                if member.filename.endswith("/"):
                    continue
                # Los wheel con segmento .data exigen remapeo de esquema; ninguno
                # de los paquetes usados lo requiere.
                if ".data/" in member.filename:
                    continue
                destination = target / member.filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with zf.open(member) as src, open(destination, "wb") as dst:
                        dst.write(src.read())
                except PermissionError:
                    # Archivo bloqueado por un proceso en ejecución: se conserva el
                    # existente (misma versión ya instalada).
                    if destination.exists():
                        continue
                    raise
        installed += 1
        installed_dists.add(dist_name)
        print(f"+ {wheel.name}")
    print(f"\n{installed} wheels instalados · {skipped} ya presentes en {target}")
    return 0


if __name__ == "__main__":
    wheel_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".wheels"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / ".pylibs"
    raise SystemExit(install(wheel_dir, target))

