"""Arranca la plataforma SYMOS (API + SPA) como proceso independiente.

Existe para poder lanzar el servidor desde fuera de una consola interactiva (por
ejemplo con Win32_Process) sin depender de variables de entorno heredadas: el
propio script resuelve las rutas del repositorio, fija sys.path y redirige la
salida a logs/server.log, de modo que uvicorn tenga siempre flujos válidos.

Uso:
    python scripts/serve.py [puerto]

Equivale a `powershell -File scripts/run_backend.ps1`, pero sin consola.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
LIBS = ROOT / ".pylibs"

for entry in (str(LIBS), str(BACKEND)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

os.chdir(BACKEND)
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("MPLBACKEND", "Agg")

logs = ROOT / "logs"
logs.mkdir(exist_ok=True)
handle = open(logs / "server.log", "a", buffering=1, encoding="utf-8", errors="replace")
sys.stdout = handle
sys.stderr = handle

port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("SYMOS_PORT", "8000"))

import uvicorn  # noqa: E402  (después de ajustar sys.path)

if __name__ == "__main__":
    print(f"\n=== SYMOS {port} · inicio ===", flush=True)
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="info")
