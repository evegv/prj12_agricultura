"""Prueba de humo del cliente Streamlit contra la API en ejecución.

No lanza entrenamientos ni inferencias: recorre las diez páginas del cliente con
la sesión autenticada y comprueba que ninguna produce excepciones. Además,
verifica que los recursos estáticos que el cliente muestra (figuras de
experimentos, Grad-CAM, miniaturas, informe PDF) respondan 200.

Requiere:
    - backend activo en http://127.0.0.1:8000/api
    - Streamlit instalado en .pylibs

Uso:
    python tests/smoke_streamlit.py
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIBS = ROOT / ".pylibs"
if str(LIBS) not in sys.path:
    sys.path.insert(0, str(LIBS))

BASE = "http://127.0.0.1:8000/api"
HOST = "http://127.0.0.1:8000"
EMAIL = "admin@symos.pe"
PASSWORD = "Symos.Admin2025"

PAGES = [
    "Panel general",
    "Datasets reales",
    "Experimentos",
    "Evaluacion y estadistica",
    "XAI y reportes",
    "Inferencia",
    "Motor de riesgo v2",
    "Optuna",
    "Nuevo experimento",
    "Acerca de la aplicacion",
]

FAILS: list[str] = []
PASSES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSES.append(name)
    else:
        FAILS.append(f"{name}: {detail}")


def call(method: str, path: str, body=None, token: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode())


def head(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


def main() -> int:
    print("== Backend y dependencias ==")
    try:
        from streamlit.testing.v1 import AppTest
    except ModuleNotFoundError:
        print("FALLO: Streamlit no esta instalado en .pylibs")
        return 1
    import streamlit

    check("streamlit instalado", streamlit.__version__ >= "1.30", streamlit.__version__)

    try:
        health = call("GET", "/health")
    except Exception as exc:  # noqa: BLE001
        print(f"FALLO: backend no disponible en {BASE}: {exc}")
        return 1
    check("API operativa", health.get("status") == "ok", str(health.get("status")))
    check("base de datos conectada", bool(health.get("database", {}).get("connected")))

    login = call("POST", "/auth/login", {"email": EMAIL, "password": PASSWORD})
    token = login["access_token"]
    check("login", bool(token))
    check("permisos de administrador", "training:write" in login["user"]["permissions"])

    print("== Recursos estaticos que muestra el cliente ==")
    experiments = call("GET", "/training/experiments?page_size=100", token=token)["items"]
    results = call("GET", f"/training/experiments/{experiments[0]['id']}/results", token=token)
    figures = results.get("figures") or []
    if figures:
        status, mime = head(HOST + figures[0]["path"])
        check("figura de experimento", status == 200 and "image" in mime, f"{status} {mime}")

    evaluations = call("GET", "/evaluation/runs?page_size=100", token=token)["items"]
    xai_ok = False
    for run in evaluations:
        explanations = call("GET", f"/evaluation/runs/{run['id']}/explanations", token=token)
        for item in explanations.get("items", []):
            if item.get("overlay_path"):
                status, mime = head(HOST + item["overlay_path"])
                check("overlay Grad-CAM", status == 200 and "image" in mime, f"{status} {mime}")
                xai_ok = True
                break
        if xai_ok:
            break
    check("explicacion XAI disponible", xai_ok)

    reports = call("GET", "/reports-center?page_size=100", token=token)["items"]
    check("informes generados", bool(reports), str(len(reports)))
    if reports:
        detail = call("GET", f"/reports-center/{reports[0]['id']}", token=token)
        files = detail.get("files") or []
        if files:
            status, mime = head(HOST + files[0]["url"])
            check("documento del informe", status == 200, f"{status} {mime}")

    datasets = call("GET", "/image-datasets?page_size=50", token=token)["items"]
    check("datasets reales", len(datasets) >= 3, str(len(datasets)))
    if datasets:
        images = call("GET", f"/inference/datasets/{datasets[0]['id']}/images?limit=1", token=token)
        items = images.get("items") or []
        if items:
            status, mime = head(HOST + (items[0].get("thumbnail") or items[0].get("stored_path")))
            check("miniatura de dataset", status == 200 and "image" in mime, f"{status} {mime}")

    print("== Render de las paginas del cliente ==")
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=300)
    at.run()
    check("pagina de login sin excepciones", not at.exception, str([e.value for e in at.exception]))

    at.text_input(key="login_api_url").set_value(BASE)
    at.text_input(key="login_email").set_value(EMAIL)
    at.text_input(key="login_password").set_value(PASSWORD)
    [button for button in at.button if button.label == "Entrar"][0].click()
    at.run()
    check("sesion iniciada en el cliente", bool(at.session_state.get("token")))
    check("post-login sin excepciones", not at.exception, str([e.value for e in at.exception]))

    for page in PAGES:
        if not at.sidebar.radio:
            FAILS.append("sin navegacion lateral")
            break
        at.sidebar.radio[0].set_value(page)
        at.run()
        check(
            f"pagina {page}",
            not at.exception,
            "; ".join(str(exc.value) for exc in at.exception),
        )

    print()
    for failure in FAILS:
        print("FALLO:", failure)
    print(f"\nPRUEBAS OK: {len(PASSES)}")
    if FAILS:
        print(f"FALLOS: {len(FAILS)}")
        return 1
    print("Todas las verificaciones pasaron.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
