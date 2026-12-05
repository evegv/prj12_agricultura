"""Cliente Streamlit del motor SYMOS PRJ-12.

Este archivo NO contiene un motor de machine learning paralelo: es un cliente
sobre la API FastAPI existente (http://127.0.0.1:8000/api). Todas las cifras que
muestra se leen de los resultados ya persistidos por el motor: datasets,
experimentos, evaluaciones, pruebas estadisticas, explicaciones, reportes,
inferencias y estudios de Optuna.

Ejecucion recomendada (Windows):

    powershell -ExecutionPolicy Bypass -File scripts\\run_streamlit.ps1

Si Streamlit ya esta disponible en el interprete, tambien sirve:

    python -m streamlit run streamlit_app.py --server.port 8501

Las dependencias del proyecto viven en .pylibs; el lanzador agrega esa carpeta
al PYTHONPATH antes de iniciar Streamlit.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
LIBS = ROOT / ".pylibs"
if str(LIBS) not in sys.path:
    sys.path.insert(0, str(LIBS))

import pandas as pd
import requests
import streamlit as st

DEFAULT_API = os.environ.get("SYMOS_API_URL", "http://127.0.0.1:8000/api")
DEMO_EMAIL = "admin@symos.pe"
DEMO_PASSWORD = "Symos.Admin2025"
APP_VERSION = "1.1.0"

NAV_ITEMS = [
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


# ---------------------------------------------------------------------------
# Cliente HTTP
# ---------------------------------------------------------------------------
class ApiError(RuntimeError):
    """Error controlado de la API."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class AuthError(ApiError):
    """Token ausente, vencido o invalido."""


class Api:
    def __init__(self, base: str, token: str | None = None, timeout: int = 180):
        self.base = base.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base}{path}"
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            response = requests.request(
                method,
                url,
                params=params,
                json=json_body,
                files=files,
                data=data,
                headers=headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise ApiError(0, f"No se pudo conectar con {url}. Detalle: {exc}") from exc

        if response.status_code == 401:
            raise AuthError(401, "La sesion expiro o el token no es valido. Vuelva a iniciar sesion.")
        if response.status_code >= 400:
            detail: Any = response.text
            try:
                payload = response.json()
                detail = payload.get("detail") or payload.get("message") or payload
            except ValueError:
                pass
            if isinstance(detail, (dict, list)):
                detail = json.dumps(detail, ensure_ascii=False)
            raise ApiError(response.status_code, f"HTTP {response.status_code}: {detail}")

        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        return self.request("POST", path, json_body=payload)

    def patch(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        return self.request("PATCH", path, json_body=payload)


# ---------------------------------------------------------------------------
# Utilidades de sesion y formato
# ---------------------------------------------------------------------------
def api_base() -> str:
    return str(st.session_state.get("api_url", DEFAULT_API)).rstrip("/")


def api_root() -> str:
    base = api_base()
    return base[:-4] if base.endswith("/api") else base


def static_url(path: str | None) -> str:
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    return f"{api_root()}{path if path.startswith('/') else '/' + path}"


@st.cache_data(ttl=30, show_spinner=False)
def _cached_get(api_url: str, token: str, path: str, params_key: tuple) -> Any:
    params = dict(params_key) if params_key else None
    return Api(api_url, token).get(path, params=params)


def get(path: str, params: dict[str, Any] | None = None, ttl: int = 30) -> Any:
    key = tuple(sorted((str(k), str(v)) for k, v in (params or {}).items())) if params else ()
    if ttl <= 0:
        return Api(api_base(), st.session_state.token).get(path, params=dict(params or {}))
    return _cached_get(api_base(), st.session_state.token, path, key)


def post(path: str, payload: dict[str, Any] | None = None) -> Any:
    return Api(api_base(), st.session_state.token).post(path, payload)


def try_get(path: str, params: dict[str, Any] | None = None, default: Any = None, ttl: int = 30) -> Any:
    try:
        return get(path, params, ttl=ttl)
    except AuthError:
        raise
    except ApiError as exc:
        st.warning(f"No se pudo leer {path}: {exc.message}")
        return default


def fmt_pct(value: Any, digits: int = 1) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value) * 100:.{digits}f} %"
    except (TypeError, ValueError):
        return str(value)


def fmt_num(value: Any, digits: int = 4) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def fmt_int(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{int(value):,}".replace(",", " ")
    except (TypeError, ValueError):
        return str(value)


def short(text: Any, limit: int = 110) -> str:
    value = "" if text is None else str(text)
    return value if len(value) <= limit else value[: limit - 1] + "…"


def human_date(value: Any) -> str:
    if not value:
        return "—"
    text = str(value).replace("T", " ")
    return text[:19]


def dataset_label(item: dict[str, Any]) -> str:
    return f"{item.get('code', '?')} — {short(item.get('name', ''), 70)}"


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def logout() -> None:
    for key in ("token", "user", "health"):
        st.session_state.pop(key, None)
    st.cache_data.clear()


def auth_guard(exc: AuthError) -> None:
    logout()
    st.warning(exc.message)
    st.rerun()


# ---------------------------------------------------------------------------
# Inicio de sesion
# ---------------------------------------------------------------------------
def _fill_demo_credentials() -> None:
    st.session_state["login_email"] = DEMO_EMAIL
    st.session_state["login_password"] = DEMO_PASSWORD
    st.session_state["login_api_url"] = DEFAULT_API


def render_login() -> None:
    st.session_state.setdefault("login_email", DEMO_EMAIL)
    st.session_state.setdefault("login_password", "")
    st.session_state.setdefault("login_api_url", st.session_state.get("api_url", DEFAULT_API))
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.title("SYMOS PRJ-12")
        st.subheader("Aplicacion Streamlit del motor de IA")
        st.write(
            "Cliente web para operar y demostrar el motor Python de SYMOS sin duplicar el "
            "entrenamiento ni la base de datos. La aplicacion consume la API FastAPI existente "
            "y muestra resultados reales ya calculados: datasets publicos, experimentos, "
            "evaluacion estadistica, explicabilidad, reportes, inferencia y Optuna."
        )
        st.markdown(
            """
**Que permite hacer**

1. Iniciar sesion con el usuario administrador del sistema.
2. Revisar los datasets reales importados (DeepWeeds, PlantDoc y EuroSAT).
3. Consultar los experimentos y sus curvas de entrenamiento.
4. Comparar modelos con metricas, intervalos de confianza y 13 pruebas estadisticas.
5. Ver mapas Grad-CAM, informes PDF/Word/Excel, inferencias y estudios de Optuna.
6. Lanzar un experimento nuevo con presupuesto reducido desde el formulario.

**Requisito previo:** el backend debe estar escuchando en el puerto 8000.
En otra terminal ejecute `powershell -ExecutionPolicy Bypass -File scripts\\start_platform.ps1`.
            """
        )
    with right:
        st.subheader("Iniciar sesion")
        with st.form("login_form", clear_on_submit=False):
            api_url = st.text_input("URL de la API", key="login_api_url")
            email = st.text_input("Correo", key="login_email")
            password = st.text_input(
                "Contrasena",
                type="password",
                key="login_password",
                placeholder="Contrasena de demostracion",
            )
            submitted = st.form_submit_button("Entrar", width="stretch")
        st.button(
            "Rellenar credenciales de demostracion",
            width="stretch",
            on_click=_fill_demo_credentials,
        )
        st.caption(
            "Credenciales de demostracion: **admin@symos.pe** / **Symos.Admin2025**. "
            "Se documentan en el manual y pueden cambiarse en la base de datos."
        )
        if submitted:
            base = (api_url or DEFAULT_API).strip().rstrip("/")
            if not email or not password:
                st.error("Escriba el correo y la contrasena, o pulse el boton de credenciales de demostracion.")
            else:
                try:
                    result = Api(base).post(
                        "/auth/login",
                        {"email": email.strip().lower(), "password": password},
                    )
                except ApiError as exc:
                    st.error(f"No se pudo iniciar sesion. {exc.message}")
                else:
                    st.session_state["api_url"] = base
                    st.session_state["token"] = result["access_token"]
                    st.session_state["user"] = result.get("user", {})
                    st.cache_data.clear()
                    st.rerun()


def render_connection_error(exc: ApiError) -> None:
    st.error("No hay conexion con el backend del motor.")
    st.code(exc.message, language="text")
    st.info(
        "Inicie la plataforma con:\n\n"
        "```powershell\n"
        "powershell -ExecutionPolicy Bypass -File scripts\\start_platform.ps1\n"
        "```\n\n"
        "Verifique luego http://127.0.0.1:8000/api/health"
    )
    c1, c2 = st.columns(2)
    if c1.button("Reintentar", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    if c2.button("Cerrar sesion", width="stretch"):
        logout()
        st.rerun()


# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------
def render_sidebar(health: dict[str, Any]) -> str:
    with st.sidebar:
        st.markdown("## SYMOS · PRJ-12")
        st.caption("Motor Python + FastAPI + Streamlit")
        user = st.session_state.get("user", {})
        st.success(f"**{user.get('full_name') or user.get('email', 'Sesion activa')}**")
        st.caption(f"Rol: {user.get('role', {}).get('name', user.get('role', '—'))}")
        db = health.get("database", {})
        st.caption(
            f"API: {'conectada' if health.get('status') == 'ok' else 'con errores'} · "
            f"BD: {'conectada' if db.get('connected') else 'sin conexion'} · "
            f"PostGIS: {'si' if db.get('postgis') else 'no'}"
        )
        st.divider()
        nav = st.radio("Modulo", NAV_ITEMS, label_visibility="collapsed")
        st.divider()
        if st.button("Actualizar datos", width="stretch"):
            st.cache_data.clear()
            st.rerun()
        if st.button("Cerrar sesion", width="stretch"):
            try:
                Api(api_base(), st.session_state.get("token")).post("/auth/logout", {})
            except ApiError:
                pass
            logout()
            st.rerun()
        st.caption(f"v{APP_VERSION} · API {api_base()}")
    return nav


# ---------------------------------------------------------------------------
# Pagina: panel general
# ---------------------------------------------------------------------------
def page_panel() -> None:
    page_header(
        "Panel general",
        "Estado del sistema y resumen de la evidencia real que sustenta la demostracion.",
    )
    health = st.session_state.get("health", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Estado de la API", "Operativa" if health.get("status") == "ok" else "Revisar")
    c2.metric("Version", health.get("version", "—"))
    c3.metric("Base de datos", "Conectada" if health.get("database", {}).get("connected") else "Sin conexion")
    c4.metric("PostGIS", "Disponible" if health.get("database", {}).get("postgis") else "No disponible")

    datasets = try_get("/image-datasets", {"page_size": 50}, {"items": []})
    experiments = try_get("/training/experiments", {"page_size": 100}, {"items": []})
    evaluations = try_get("/evaluation/runs", {"page_size": 100}, {"items": []})
    reports = try_get("/reports-center", {"page_size": 100}, {"items": []})
    studies = try_get("/optuna/studies", {"page_size": 100}, {"items": []})
    inferences = try_get("/inference", {"page_size": 100}, {"items": []})

    st.divider()
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Datasets", len(datasets.get("items", [])))
    c2.metric("Experimentos", len(experiments.get("items", [])))
    c3.metric("Evaluaciones", len(evaluations.get("items", [])))
    c4.metric("Reportes", len(reports.get("items", [])))
    c5.metric("Estudios Optuna", len(studies.get("items", [])))

    st.subheader("Datasets reales disponibles")
    rows = []
    total_images = 0
    for item in datasets.get("items", []):
        summary = try_get(f"/image-datasets/{item['id']}/summary", default={})
        images = summary.get("images", 0)
        total_images += int(images or 0)
        rows.append(
            {
                "ID": item.get("id"),
                "Codigo": item.get("code"),
                "Nombre": short(item.get("name"), 64),
                "Tipo": item.get("source_type"),
                "Imagenes": images,
                "Categorias": summary.get("categories"),
                "Grupos": summary.get("groups"),
                "MB": summary.get("storage_mb"),
                "Fecha": item.get("download_date"),
            }
        )
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        st.caption(f"Total de imagenes en los datasets importados: {fmt_int(total_images)}.")
    else:
        st.info("No se encontraron datasets. Revise la Fase 1 en la API.")

    st.subheader("Ultimos experimentos")
    exp_rows = []
    for item in experiments.get("items", [])[:10]:
        metrics = (item.get("metrics_agg") or {}).get("metrics", {})
        exp_rows.append(
            {
                "ID": item.get("id"),
                "Codigo": item.get("code"),
                "Nombre": short(item.get("name"), 60),
                "Modelo": item.get("model_code"),
                "Estado": item.get("status_label"),
                "F1 macro": fmt_num((metrics.get("f1_macro") or {}).get("mean")),
                "ROC-AUC": fmt_num((metrics.get("roc_auc_ovr") or {}).get("mean")),
                "Dataset": item.get("dataset_id"),
            }
        )
    st.dataframe(pd.DataFrame(exp_rows), width="stretch", hide_index=True)

    st.subheader("Evidencia de la demostracion")
    st.markdown(
        """
| Evidencia | Donde verla en esta aplicacion |
|---|---|
| DeepWeeds (900 imagenes, 9 clases) | **Datasets reales** → DEEPWEEDS-900 |
| PlantDoc (674 imagenes, 27 clases) | **Datasets reales** → PLANTDOC-675 |
| 6 experimentos con 5 folds | **Experimentos** → IDs 15 a 20 |
| Evaluaciones 9 y 10 | **Evaluacion y estadistica** |
| 13 pruebas estadisticas por evaluacion | Pestana **Pruebas estadisticas** |
| Grad-CAM de evaluacion | **XAI y reportes** |
| Informes 10 y 11 (PDF, Word, Excel) | **XAI y reportes** → Reportes |
| Inferencias 12 a 14 | **Inferencia** |
| Estudios Optuna 7 y 8 | **Optuna** |
        """
    )
    st.caption(
        "Las cifras son las persistidas por el motor. No se simulan datos ni se recalcula el "
        "entrenamiento en esta aplicacion."
    )


# ---------------------------------------------------------------------------
# Pagina: datasets reales
# ---------------------------------------------------------------------------
def page_datasets() -> None:
    page_header(
        "Datasets reales",
        "Inventario, procedencia y distribucion de clases de los conjuntos publicos importados.",
    )
    payload = try_get("/image-datasets", {"page_size": 50}, {"items": []})
    items = payload.get("items", [])
    if not items:
        st.warning("La API no devolvio datasets.")
        return

    rows = []
    for item in items:
        summary = try_get(f"/image-datasets/{item['id']}/summary", default={})
        rows.append(
            {
                "ID": item.get("id"),
                "Codigo": item.get("code"),
                "Nombre": item.get("name"),
                "Fuente": item.get("source"),
                "Institucion": item.get("institution"),
                "Tipo": item.get("source_type"),
                "Origen": item.get("origin"),
                "Licencia": item.get("license"),
                "Imagenes": summary.get("images"),
                "Categorias": summary.get("categories"),
                "Grupos": summary.get("groups"),
                "MB": summary.get("storage_mb"),
                "Descarga": item.get("download_date"),
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    options = {dataset_label(item): item for item in items}
    selected_label = st.selectbox("Seleccione un dataset para inspeccionarlo", list(options))
    dataset = options[selected_label]
    dataset_id = dataset["id"]

    summary = try_get(f"/image-datasets/{dataset_id}/summary", default={})
    analysis = try_get("/image-stats/analysis", {"dataset_id": dataset_id}, default={})

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Imagenes", fmt_int(summary.get("images")))
    c2.metric("Categorias", fmt_int(summary.get("categories")))
    c3.metric("Grupos", fmt_int(summary.get("groups")))
    c4.metric("Duplicadas", fmt_int(summary.get("duplicates")))
    c5.metric("Almacenamiento", f"{fmt_num(summary.get('storage_mb'), 1)} MB")

    st.markdown(
        f"**Fuente:** {dataset.get('source')}  \n"
        f"**Institucion:** {dataset.get('institution')}  \n"
        f"**Licencia:** {dataset.get('license')}  \n"
        f"**Periodo:** {dataset.get('coverage_period') or 'no declarado por la fuente'}  \n"
        f"**Resolucion:** {dataset.get('declared_resolution') or 'variable'}"
    )
    with st.expander("Descripcion y notas de procedencia"):
        st.write(dataset.get("description", ""))
        st.write(dataset.get("notes", ""))
        st.caption("La fecha, coordenadas o grupo solo se muestran si la fuente los proporciona.")

    status = summary.get("by_status") or {}
    if status:
        st.markdown("**Estado de validacion:** " + " · ".join(f"{k}: {fmt_int(v)}" for k, v in status.items()))

    st.subheader("Distribucion de clases")
    tables = analysis.get("tables", []) if isinstance(analysis, dict) else []
    category_table = next((t for t in tables if "categoria" in str(t.get("title", "")).lower()), None)
    if category_table:
        frame = pd.DataFrame(category_table["rows"], columns=category_table["columns"])
        frame = frame.rename(columns={frame.columns[0]: "Clase", frame.columns[1]: "Imagenes"})
        st.bar_chart(frame.set_index("Clase")["Imagenes"], height=380)
        st.dataframe(frame, width="stretch", hide_index=True)
    else:
        catalogs = try_get(f"/image-datasets/{dataset_id}/catalogs", default={})
        names = [item.get("name") for item in catalogs.get("categories", [])]
        if names:
            st.write("Categorias registradas: " + ", ".join(names))
        else:
            st.info("No hay tabla de distribucion disponible para este dataset.")

    if analysis.get("interpretations"):
        st.subheader("Interpretacion descriptiva")
        for item in analysis["interpretations"][:4]:
            st.markdown(f"**{item.get('title', 'Hallazgo')}**")
            st.write(item.get("text", ""))

    with st.expander("Muestras de imagenes del dataset"):
        sample = try_get(f"/inference/datasets/{dataset_id}/images", {"limit": 12}, default={})
        images = sample.get("items", []) if isinstance(sample, dict) else []
        if not images:
            st.info("No se pudieron listar imagenes para este dataset.")
        else:
            cols = st.columns(4)
            for index, image in enumerate(images):
                with cols[index % 4]:
                    url = static_url(image.get("thumbnail") or image.get("stored_path"))
                    if url:
                        try:
                            st.image(url, caption=image.get("uid", ""), width="stretch")
                        except Exception:
                            st.caption(image.get("uid", ""))
                    st.caption(image.get("uid", ""))


# ---------------------------------------------------------------------------
# Pagina: experimentos
# ---------------------------------------------------------------------------
def page_experiments() -> None:
    page_header(
        "Experimentos de entrenamiento",
        "Resultados externos de los modelos entrenados con validacion cruzada anidada.",
    )
    payload = try_get("/training/experiments", {"page_size": 100}, {"items": []})
    items = payload.get("items", [])
    if not items:
        st.warning("No hay experimentos registrados.")
        return

    rows = []
    for item in items:
        metrics = (item.get("metrics_agg") or {}).get("metrics", {})
        rows.append(
            {
                "ID": item.get("id"),
                "Codigo": item.get("code"),
                "Nombre": item.get("name"),
                "Modelo": item.get("model_code"),
                "Dataset": item.get("dataset_id"),
                "Estado": item.get("status_label"),
                "F1 macro": fmt_num((metrics.get("f1_macro") or {}).get("mean")),
                "Desv. F1": fmt_num((metrics.get("f1_macro") or {}).get("std")),
                "Accuracy": fmt_num((metrics.get("accuracy") or {}).get("mean")),
                "ROC-AUC": fmt_num((metrics.get("roc_auc_ovr") or {}).get("mean")),
                "Folds": item.get("total_outer_folds"),
                "Duracion (s)": fmt_num(item.get("duration_s"), 1),
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    options = {f"{item['id']} · {item.get('code')} · {short(item.get('name'), 60)}": item for item in items}
    selected = st.selectbox("Seleccione un experimento", list(options))
    experiment = options[selected]
    experiment_id = experiment["id"]

    detail = try_get(f"/training/experiments/{experiment_id}", default=experiment)
    metrics = (detail.get("metrics_agg") or {}).get("metrics", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("F1 macro medio", fmt_num((metrics.get("f1_macro") or {}).get("mean")))
    c2.metric("Desviacion estandar", fmt_num((metrics.get("f1_macro") or {}).get("std")))
    c3.metric("Accuracy media", fmt_num((metrics.get("accuracy") or {}).get("mean")))
    c4.metric("ROC-AUC medio", fmt_num((metrics.get("roc_auc_ovr") or {}).get("mean")))

    st.markdown(
        f"**{detail.get('name')}**  \n"
        f"Codigo: `{detail.get('code')}` · Modelo: `{detail.get('model_code')}` · "
        f"Dataset: `{detail.get('dataset_id')}` · Estado: `{detail.get('status')}`  \n"
        f"Semilla: `{detail.get('seed')}` · Duracion: {fmt_num(detail.get('duration_s'), 1)} s · "
        f"Inicio: {human_date(detail.get('started_at'))}"
    )
    st.write(detail.get("description") or "")

    folds = detail.get("fold_results") or []
    if folds:
        st.subheader("Resultados por fold externo")
        frame = pd.DataFrame(folds)
        frame = frame.rename(
            columns={
                "fold": "Fold",
                "f1_macro": "F1 macro",
                "accuracy": "Accuracy",
                "balanced_accuracy": "Balanced accuracy",
                "n_samples": "Muestras",
            }
        )
        st.bar_chart(frame.set_index("Fold")[["F1 macro", "Accuracy"]], height=340)
        st.dataframe(frame, width="stretch", hide_index=True)

    results = try_get(f"/training/experiments/{experiment_id}/results", default={})
    if results:
        st.subheader("Agregado de metricas")
        agg_rows = []
        for key, value in (results.get("aggregate") or {}).items():
            if isinstance(value, dict):
                agg_rows.append(
                    {
                        "Metrica": value.get("label", key),
                        "Media": value.get("mean"),
                        "Desv.": value.get("std"),
                        "Min.": value.get("min"),
                        "Max.": value.get("max"),
                        "n": value.get("n"),
                    }
                )
        if agg_rows:
            st.dataframe(pd.DataFrame(agg_rows), width="stretch", hide_index=True)

        confusion = results.get("confusion") or []
        classes = results.get("classes") or []
        if confusion and classes:
            st.subheader("Matriz de confusion agregada")
            matrix = pd.DataFrame(confusion, index=classes, columns=classes)
            st.dataframe(matrix, width="stretch")
            st.caption("Filas: clase real. Columnas: clase predicha. Valores absolutos sobre los folds externos.")

        figures = results.get("figures") or []
        if figures:
            st.subheader("Figuras generadas por el motor")
            cols = st.columns(2)
            for index, figure in enumerate(figures[:6]):
                with cols[index % 2]:
                    url = static_url(figure.get("path"))
                    if url:
                        st.image(url, caption=figure.get("title", ""), width="stretch")
                    st.caption(figure.get("interpretation", ""))

        interpretations = results.get("interpretations") or []
        if interpretations:
            st.subheader("Interpretaciones")
            for item in interpretations[:6]:
                st.markdown(f"**{item.get('title', 'Hallazgo')}**")
                st.write(item.get("text", ""))

    with st.expander("Configuracion completa del experimento"):
        st.json(detail.get("config") or {})
        st.json(detail.get("environment") or {})


# ---------------------------------------------------------------------------
# Pagina: evaluacion y estadistica
# ---------------------------------------------------------------------------
def _model_name(experiment_id: Any, experiments: dict[int, dict[str, Any]]) -> str:
    item = experiments.get(int(experiment_id)) if experiment_id is not None else None
    return short(item.get("name", f"Experimento {experiment_id}"), 52) if item else f"Experimento {experiment_id}"


def page_evaluation() -> None:
    page_header(
        "Evaluacion comparativa y estadistica robusta",
        "Metricas congeladas, intervalos de confianza, Friedman, Wilcoxon-Holm, McNemar y ranking multicriterio.",
    )
    payload = try_get("/evaluation/runs", {"page_size": 100}, {"items": []})
    runs = payload.get("items", [])
    if not runs:
        st.warning("No hay evaluaciones registradas.")
        return

    rows = [
        {
            "ID": item.get("id"),
            "Codigo": item.get("code"),
            "Nombre": item.get("name"),
            "Dataset": item.get("dataset_code"),
            "Modelos": item.get("experiments"),
            "Predicciones": item.get("predictions"),
            "Estado": item.get("status"),
            "Creada": human_date(item.get("created_at")),
        }
        for item in runs
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    options = {f"{item['id']} · {item['code']} · {short(item.get('name'), 65)}": item for item in runs}
    selected = st.selectbox("Seleccione una evaluacion", list(options))
    run = options[selected]
    run_id = run["id"]

    dashboard = try_get(f"/evaluation/runs/{run_id}", default={})
    results = try_get(f"/evaluation/runs/{run_id}/results", default={})
    stats = try_get(f"/evaluation/runs/{run_id}/statistics", default={})
    ranking = try_get(f"/evaluation/runs/{run_id}/ranking", default={})

    experiments_payload = try_get("/training/experiments", {"page_size": 100}, {"items": []})
    experiments = {int(item["id"]): item for item in experiments_payload.get("items", [])}

    kpis = dashboard.get("kpis", {}) if isinstance(dashboard, dict) else {}
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Modelos", kpis.get("models", "—"))
    c2.metric("Predicciones", fmt_int(kpis.get("predictions")))
    c3.metric("F1 macro medio", fmt_num(kpis.get("mean_f1_macro")))
    c4.metric("Pruebas", kpis.get("statistical_tests", "—"))
    c5.metric("Explicaciones", kpis.get("explanations", "—"))

    dataset = kpis.get("dataset") or {}
    st.markdown(
        f"**Dataset:** `{dataset.get('code', '—')}` — {dataset.get('name', '')}  \n"
        f"**Estado:** `{run.get('status')}` · **Clases:** {len(run.get('classes') or [])} · "
        f"**Creada:** {human_date(run.get('created_at'))}"
    )

    best = kpis.get("best_model") or {}
    recommended = kpis.get("recommended") or {}
    if best:
        st.info(
            f"Mejor F1 macro: **{best.get('label')}** ({fmt_num(best.get('f1_macro'))}). "
            f"Recomendacion multicriterio: **#{recommended.get('rank', '—')}** "
            f"{recommended.get('justification', '')}"
        )

    table = dashboard.get("table") or []
    if table:
        st.subheader("Tabla comparativa")
        frame = pd.DataFrame(table)
        visible = [
            column
            for column in [
                "label", "model_code", "n", "accuracy", "balanced_accuracy",
                "f1_macro_pooled", "f1_macro_mean", "f1_macro_std", "roc_auc_ovr",
                "pr_auc", "kappa", "mcc", "inference_ms", "n_params",
                "checkpoint_size_mb", "folds",
            ]
            if column in frame.columns
        ]
        frame = frame[visible].rename(
            columns={
                "label": "Modelo",
                "model_code": "Arquitectura",
                "n": "n",
                "accuracy": "Accuracy",
                "balanced_accuracy": "Balanced accuracy",
                "f1_macro_pooled": "F1 macro (pooled)",
                "f1_macro_mean": "F1 macro (media folds)",
                "f1_macro_std": "Desv. F1",
                "roc_auc_ovr": "ROC-AUC",
                "pr_auc": "PR-AUC",
                "kappa": "Kappa",
                "mcc": "MCC",
                "inference_ms": "Inferencia (ms)",
                "n_params": "Parametros",
                "checkpoint_size_mb": "Checkpoint (MB)",
                "folds": "Folds",
            }
        )
        st.dataframe(frame, width="stretch", hide_index=True)
        chart = frame[["Modelo", "F1 macro (media folds)", "ROC-AUC"]].dropna()
        if not chart.empty:
            st.bar_chart(chart.set_index("Modelo"), height=360)

    tabs = st.tabs(["Pruebas estadisticas", "Ranking multicriterio", "Intervalos y McNemar", "Errores por clase"])

    with tabs[0]:
        hypotheses = (stats or {}).get("hypotheses", {})
        if hypotheses:
            st.markdown(
                f"**H0:** {hypotheses.get('h0', '')}  \n"
                f"**H1:** {hypotheses.get('h1', '')}  \n"
                f"**alpha:** {hypotheses.get('alpha', '—')}"
            )
        tests = (stats or {}).get("tests", [])
        if tests:
            test_rows = [
                {
                    "Tipo": item.get("kind"),
                    "Prueba": item.get("test_name"),
                    "Metrica": item.get("metric"),
                    "Modelo A": _model_name(item.get("model_a"), experiments) if item.get("model_a") else "—",
                    "Modelo B": _model_name(item.get("model_b"), experiments) if item.get("model_b") else "—",
                    "Estadistico": fmt_num(item.get("statistic")),
                    "gl": item.get("df"),
                    "p": fmt_num(item.get("p_value")),
                    "p ajustado": fmt_num(item.get("p_adjusted")),
                    "Decision": item.get("decision"),
                    "Tamano efecto": fmt_num(item.get("effect_size")),
                }
                for item in tests
            ]
            st.dataframe(pd.DataFrame(test_rows), width="stretch", hide_index=True)
            for item in tests:
                with st.expander(f"{item.get('test_name')} · {item.get('kind')} · p={fmt_num(item.get('p_value'))}"):
                    st.write(item.get("interpretation", ""))
                    details = item.get("details")
                    if details:
                        st.json(details)
        else:
            st.info("La evaluacion no tiene pruebas estadisticas registradas.")
        if (stats or {}).get("caveats"):
            st.warning("Limitaciones declaradas por el motor:\n\n- " + "\n- ".join(stats["caveats"]))

    with tabs[1]:
        items = (ranking or {}).get("items", [])
        if items:
            frame = pd.DataFrame(items)
            visible = [c for c in ["rank", "label", "model_code", "score", "f1_macro", "balanced_accuracy", "roc_auc_ovr", "pr_auc_macro", "inference_ms", "checkpoint_size_mb"] if c in frame.columns]
            st.dataframe(frame[visible], width="stretch", hide_index=True)
            st.bar_chart(frame.set_index("label")["score"], height=340)
            st.caption((ranking or {}).get("note", ""))
            with st.expander("Ponderaciones usadas"):
                st.json((ranking or {}).get("weights", {}))
                st.json((ranking or {}).get("criteria_labels", {}))
        else:
            st.info("No hay ranking registrado.")

    with tabs[2]:
        models = (results or {}).get("models", [])
        if models:
            for model in models:
                st.markdown(f"**{model.get('label')}**")
                cis = model.get("ci") or []
                if cis:
                    st.dataframe(pd.DataFrame(cis), width="stretch", hide_index=True)
                comparisons = (results or {}).get("comparisons") or []
                if comparisons:
                    st.markdown("**Comparaciones pareadas (McNemar):**")
                    comp_rows = [
                        {
                            "Modelo A": _model_name(item.get("model_a"), experiments),
                            "Modelo B": _model_name(item.get("model_b"), experiments),
                            "Metrica": item.get("metric"),
                            "Delta": fmt_num(item.get("delta")),
                            "IC bajo": fmt_num(item.get("ci_low")),
                            "IC alto": fmt_num(item.get("ci_high")),
                            "p McNemar": fmt_num(item.get("p_value")),
                            "p ajustado": fmt_num(item.get("p_adjusted")),
                            "Veredicto": item.get("verdict"),
                        }
                        for item in comparisons
                    ]
                    st.dataframe(pd.DataFrame(comp_rows), width="stretch", hide_index=True)
                    for item in comparisons:
                        with st.expander(f"Detalle {item.get('winner')} · p={fmt_num(item.get('p_value'))}"):
                            st.json(item)
                break
        else:
            st.info("No hay intervalos de confianza en los resultados.")
        if (results or {}).get("limitations"):
            st.warning("Limitaciones:\n\n- " + "\n- ".join(results["limitations"]))

    with tabs[3]:
        models = (results or {}).get("models", [])
        if models:
            choice = st.selectbox(
                "Modelo para inspeccionar clases",
                options=range(len(models)),
                format_func=lambda index: models[index].get("label", f"Modelo {index}"),
                key=f"class_model_{run_id}",
            )
            model = models[choice]
            classes = model.get("classes") or []
            if classes:
                frame = pd.DataFrame(classes).rename(
                    columns={
                        "class_name": "Clase",
                        "precision": "Precision",
                        "recall": "Recall",
                        "f1": "F1",
                        "support": "Soporte",
                        "specificity": "Especificidad",
                    }
                )
                st.dataframe(frame, width="stretch", hide_index=True)
                if "F1" in frame:
                    st.bar_chart(frame.set_index("Clase")["F1"], height=420)
            st.caption(
                "La inspeccion de celdas concretas de la matriz esta disponible en la API "
                "(`/evaluation/runs/{id}/errors`) y en el frontend React."
            )
        else:
            st.info("No hay metricas por clase.")

    st.download_button(
        "Descargar dashboard y resultados (JSON)",
        data=json.dumps({"dashboard": dashboard, "results": results, "statistics": stats, "ranking": ranking}, ensure_ascii=False, indent=2),
        file_name=f"evaluacion_{run_id}.json",
        mime="application/json",
        width="stretch",
    )


# ---------------------------------------------------------------------------
# Pagina: XAI y reportes
# ---------------------------------------------------------------------------
def page_xai_reports() -> None:
    page_header(
        "Explicabilidad y reportes",
        "Mapas Grad-CAM, interpretaciones y documentos generados por el motor a partir de datos reales.",
    )
    tab_xai, tab_reports = st.tabs(["Explicabilidad (XAI)", "Reportes cientificos"])

    with tab_xai:
        xai = try_get("/xai/dashboard", default={})
        evals = try_get("/evaluation/runs", {"page_size": 100}, {"items": []}).get("items", [])
        kpis = (xai or {}).get("kpis", {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Explicaciones XAI", kpis.get("explanations", "—"))
        c2.metric("Comparaciones", kpis.get("comparisons", "—"))
        c3.metric("Modelos", kpis.get("models", "—"))
        c4.metric("Similitud media", fmt_num(kpis.get("mean_similarity")))

        st.caption(
            "El modulo XAI independiente puede estar vacio; las explicaciones de la evaluacion "
            "se generan y consultan desde la Fase 3. A continuacion se muestran las reales."
        )
        if evals:
            options = {f"{item['id']} · {item['code']} · {short(item.get('name'), 60)}": item for item in evals}
            selected = st.selectbox("Evaluacion con explicaciones", list(options), key="xai_eval")
            run_id = options[selected]["id"]
            explanations = try_get(f"/evaluation/runs/{run_id}/explanations", default={})
            items = explanations.get("items", []) if isinstance(explanations, dict) else []
            if items:
                for item in items:
                    st.markdown(f"**{item.get('image_uid')}** · {item.get('method')} · fold {item.get('fold')}")
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Prediccion", item.get("predicted_label", "—"), f"confianza {fmt_pct(item.get('confidence'))}")
                    c2.metric("Clase real", item.get("real_label", "—"))
                    c3.metric("Acierto", "Si" if item.get("predicted_label") == item.get("real_label") else "No")
                    cols = st.columns(2)
                    if item.get("overlay_path"):
                        cols[0].image(static_url(item["overlay_path"]), caption="Overlay Grad-CAM", width="stretch")
                    if item.get("heatmap_path"):
                        cols[1].image(static_url(item["heatmap_path"]), caption="Mapa de calor", width="stretch")
                    st.write(item.get("interpretation", ""))
                    regions = item.get("regions") or []
                    if regions:
                        frame = pd.DataFrame(regions).rename(columns={"region": "Region", "share": "Participacion"})
                        st.dataframe(frame, width="stretch", hide_index=True)
                    for warning in item.get("warnings") or []:
                        st.warning(warning)
            else:
                st.info("Esta evaluacion no tiene explicaciones registradas.")
            if explanations.get("note"):
                st.caption(explanations["note"])
        else:
            st.info("No hay evaluaciones para consultar explicaciones.")

        if (xai or {}).get("limitations"):
            with st.expander("Limitaciones del modulo XAI"):
                for text in xai["limitations"]:
                    st.markdown(f"- {text}")

    with tab_reports:
        payload = try_get("/reports-center", {"page_size": 100}, {"items": []})
        reports = payload.get("items", [])
        if not reports:
            st.info("No hay reportes generados.")
        else:
            frame = pd.DataFrame(
                [
                    {
                        "ID": item.get("id"),
                        "Codigo": item.get("code"),
                        "Titulo": item.get("title"),
                        "Tipo": item.get("type_label"),
                        "Estado": item.get("status"),
                        "Version": item.get("version"),
                        "Fases": item.get("phases"),
                        "Tablas": item.get("tables"),
                        "Figuras": item.get("figures"),
                        "Generado": human_date(item.get("generated_at")),
                    }
                    for item in reports
                ]
            )
            st.dataframe(frame, width="stretch", hide_index=True)
            options = {f"{item['id']} · {item['code']} · {short(item['title'], 65)}": item for item in reports}
            selected = st.selectbox("Seleccione un reporte", list(options), key="report_select")
            report_id = options[selected]["id"]
            detail = try_get(f"/reports-center/{report_id}", default={})
            if detail:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Tablas", detail.get("tables_count", "—"))
                c2.metric("Figuras", detail.get("figures_count", "—"))
                c3.metric("Interpretaciones", detail.get("interpretations_count", "—"))
                c4.metric("Estado", detail.get("status", "—"))
                st.write(detail.get("summary", ""))
                integrity = detail.get("integrity") or {}
                if integrity:
                    level = st.success if integrity.get("ok") else st.error
                    level(f"Integridad: {integrity.get('summary', '')}")
                    with st.expander("Controles de integridad"):
                        st.dataframe(pd.DataFrame(integrity.get("checks", [])), width="stretch", hide_index=True)

                files = detail.get("files") or []
                if files:
                    st.subheader("Documentos generados")
                    cols = st.columns(min(3, len(files)))
                    for index, file in enumerate(files):
                        with cols[index % len(cols)]:
                            st.link_button(
                                f"Descargar {str(file.get('format', '')).upper()}",
                                static_url(file.get("url")),
                                width="stretch",
                            )
                            st.caption(f"{fmt_num(file.get('size', 0) / 1024, 0)} KB · v{file.get('version')}")

                sections = detail.get("sections") or []
                if sections:
                    st.subheader("Secciones del informe")
                    for section in sections:
                        with st.expander(section.get("title", section.get("code", "Seccion"))):
                            st.write(section.get("body", ""))

                figures = detail.get("figures") or []
                if figures:
                    st.subheader("Figuras del informe")
                    for figure in figures:
                        with st.expander(f"{figure.get('code')} · {figure.get('title')}"):
                            url = static_url(figure.get("preview") or (figure.get("paths") or {}).get("png"))
                            if url:
                                st.image(url, caption=figure.get("title", ""), width="stretch")
                            st.caption(
                                f"Fuente: {figure.get('source', '—')} · DPI declarado: {figure.get('dpi', '—')}"
                            )
                            st.write(figure.get("interpretation", ""))
                            if figure.get("limitations"):
                                st.warning(figure["limitations"])

                tables = detail.get("tables") or []
                if tables:
                    st.subheader("Tablas del informe")
                    headers = {f"{table.get('code')} · {table.get('title')}": table for table in tables}
                    selected_table = st.selectbox("Seleccione una tabla", list(headers), key=f"report_table_{report_id}")
                    table = headers[selected_table]
                    st.dataframe(
                        pd.DataFrame(table.get("rows", []), columns=table.get("headers", [])),
                        width="stretch",
                        hide_index=True,
                    )
                    st.caption(table.get("interpretation", ""))


# ---------------------------------------------------------------------------
# Pagina: inferencia
# ---------------------------------------------------------------------------
def page_inference() -> None:
    page_header(
        "Inferencia y severidad",
        "Prediccion sobre imagenes del dataset con el modelo aprobado, calibracion y monitoreo OOD.",
    )
    dashboard = try_get("/inference/dashboard", default={})
    kpis = (dashboard or {}).get("kpis", {})
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Inferencias", kpis.get("inferences", "—"))
    c2.metric("OOD", kpis.get("ood", "—"))
    c3.metric("Pendientes", kpis.get("pending", "—"))
    c4.metric("Prob. media", fmt_num(kpis.get("mean_probability")))
    c5.metric("Entropia media", fmt_num(kpis.get("mean_entropy")))

    payload = try_get("/inference", {"page_size": 100}, {"items": []})
    items = payload.get("items", [])
    rows = [
        {
            "ID": item.get("id"),
            "Codigo": item.get("code"),
            "Imagen": item.get("image_uid"),
            "Clase predicha": item.get("predicted_class"),
            "Probabilidad": fmt_pct(item.get("probability")),
            "Calibrada": fmt_pct(item.get("calibrated_probability")),
            "Severidad": item.get("severity_label"),
            "OOD": "Si" if item.get("is_ood") else "No",
            "Validacion": item.get("validation"),
            "Fecha": human_date(item.get("created_at")),
        }
        for item in items
    ]
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.info("Todavia no hay inferencias registradas.")

    if items:
        options = {f"{item['id']} · {item['code']} · {item.get('image_uid')}": item for item in items}
        selected = st.selectbox("Ver ficha de inferencia", list(options), key="inf_detail")
        inference_id = options[selected]["id"]
        detail = try_get(f"/inference/{inference_id}", default={})
        if detail:
            prediction = detail.get("prediction") or {}
            severity = detail.get("severity") or {}
            ood = detail.get("ood") or {}
            image = detail.get("image") or {}
            maps = detail.get("maps") or {}
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Clase", prediction.get("predicted_class", "—"))
            c2.metric("Probabilidad", fmt_pct(prediction.get("probability")))
            c3.metric("Calibrada", fmt_pct(prediction.get("calibrated_probability")))
            c4.metric("Severidad", severity.get("label") or "No determinada")
            if ood.get("is_ood"):
                st.warning(
                    "El motor marco esta prediccion como fuera de distribucion (OOD): la confianza "
                    "es baja y la severidad no se determina. Es un resultado real, no un error de la app."
                )
                st.caption(ood.get("notes", ""))
            cols = st.columns(2)
            if image.get("original_path"):
                cols[0].image(static_url(image["original_path"]), caption="Imagen original", width="stretch")
            if maps.get("overlay"):
                cols[1].image(static_url(maps["overlay"]), caption="Overlay Grad-CAM", width="stretch")
            with st.expander("Detalle completo"):
                st.json(detail)

    st.divider()
    st.subheader("Ejecutar una inferencia nueva")
    catalog = try_get("/inference/models", default={})
    models = [item for item in catalog.get("items", []) if item.get("registered") and item.get("model_id")]
    datasets = try_get("/image-datasets", {"page_size": 50}, {"items": []}).get("items", [])
    if not models:
        st.warning("No hay modelos registrados para inferencia. Registre un modelo aprobado en la Fase 6.")
        return
    if not datasets:
        st.warning("No hay datasets disponibles.")
        return

    model_options = {f"{item.get('name')} · modelo {item.get('model_id')} · {item.get('code')}": item for item in models}
    model_label = st.selectbox("Modelo aprobado", list(model_options), key="inf_model")
    model = model_options[model_label]
    dataset_options = {dataset_label(item): item for item in datasets}
    dataset_label_selected = st.selectbox("Dataset de origen", list(dataset_options), key="inf_dataset")
    dataset = dataset_options[dataset_label_selected]
    images = try_get(f"/inference/datasets/{dataset['id']}/images", {"limit": 40}, default={}).get("items", [])
    if not images:
        st.info("El dataset no devolvio imagenes legibles.")
        return
    image_options = {
        f"{item.get('uid')} · {item.get('capture_date') or 'sin fecha'} · {item.get('width')}x{item.get('height')}": item
        for item in images
    }
    image_label = st.selectbox("Imagen", list(image_options), key="inf_image")
    image = image_options[image_label]
    st.caption(
        "La inferencia crea un registro nuevo con el modelo aprobado. No reentrena ni modifica "
        "checkpoints; el resultado puede quedar como OOD si la imagen es ambigua."
    )
    if st.button("Ejecutar inferencia", type="primary", width="stretch"):
        try:
            result = post("/inference", {"model_id": model["model_id"], "image_id": image["id"], "source": "dataset"})
        except ApiError as exc:
            st.error(f"No se pudo ejecutar la inferencia. {exc.message}")
        else:
            prediction = result.get("prediction") or {}
            st.success(
                f"Inferencia {result.get('code')} creada: **{prediction.get('predicted_class')}** "
                f"({fmt_pct(prediction.get('probability'))})."
            )
            if result.get("is_ood"):
                st.warning("Resultado marcado como OOD; la severidad no se determina.")
            st.cache_data.clear()


# ---------------------------------------------------------------------------
# Pagina: Optuna
# ---------------------------------------------------------------------------
def page_optuna() -> None:
    page_header(
        "Optimizacion de hiperparametros (Optuna)",
        "Estudios, trials, mejores parametros y estadisticas del modulo de la Fase 7.",
    )
    payload = try_get("/optuna/studies", {"page_size": 100}, {"items": []})
    studies = payload.get("items", [])
    if not studies:
        st.info("No hay estudios de Optuna registrados.")
        return
    frame = pd.DataFrame(
        [
            {
                "ID": item.get("id"),
                "Codigo": item.get("code"),
                "Nombre": item.get("name"),
                "Objetivo": item.get("objective_code"),
                "Modelo": item.get("model_code"),
                "Dataset": item.get("dataset_id"),
                "Metrica": item.get("metric"),
                "Sampler": item.get("sampler"),
                "Pruner": item.get("pruner"),
                "Estado": item.get("status"),
                "Trials": item.get("max_trials"),
                "Completos": item.get("trials_done"),
                "Podados": item.get("trials_pruned"),
                "Mejor valor": item.get("best_value"),
                "Duracion (s)": item.get("elapsed_s"),
            }
            for item in studies
        ]
    )
    st.dataframe(frame, width="stretch", hide_index=True)

    options = {f"{item['id']} · {item['code']} · {short(item['name'], 65)}": item for item in studies}
    selected = st.selectbox("Seleccione un estudio", list(options), key="optuna_study")
    study_id = options[selected]["id"]
    detail = try_get(f"/optuna/studies/{study_id}", default={})
    stats_study = (detail or {}).get("statistics") or {}
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Trials", stats_study.get("trials", "—"))
    c2.metric("Completos", stats_study.get("complete", "—"))
    c3.metric("Podados", stats_study.get("pruned", "—"))
    c4.metric("Mejor valor", fmt_num(stats_study.get("best_value")))
    c5.metric("Media", fmt_num(stats_study.get("mean")))
    st.caption(stats_study.get("note", ""))
    if stats_study.get("best_params"):
        st.markdown("**Mejores parametros:**")
        st.json(stats_study["best_params"])

    trials_payload = try_get(f"/optuna/studies/{study_id}/trials", {"page_size": 100}, default={})
    trials = trials_payload.get("items", []) if isinstance(trials_payload, dict) else []
    if trials:
        rows = [
            {
                "Trial": item.get("number"),
                "Estado": item.get("state"),
                "Valor": item.get("value"),
                "Duracion (s)": item.get("duration_s"),
                "Parametros": json.dumps(item.get("params") or {}, ensure_ascii=False),
            }
            for item in trials
        ]
        st.subheader("Trials")
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        chart = pd.DataFrame(
            [{"Trial": item.get("number"), "Valor": item.get("value")} for item in trials if item.get("value") is not None]
        )
        if not chart.empty:
            st.line_chart(chart.set_index("Trial")["Valor"], height=320)
    else:
        st.info("El estudio no tiene trials registrados.")

    with st.expander("Espacio de busqueda y configuracion"):
        st.json((detail or {}).get("search_space") or (detail or {}).get("parameters") or {})
        st.json((detail or {}).get("validation") or {})
    if (detail or {}).get("statistics_note"):
        st.caption(detail["statistics_note"])


# ---------------------------------------------------------------------------
# Pagina: nuevo experimento
# ---------------------------------------------------------------------------
def page_new_experiment() -> None:
    page_header(
        "Lanzar un experimento nuevo",
        "Formulario que usa el endpoint real de entrenamiento. Presupuesto reducido para una demostracion en vivo.",
    )
    st.warning(
        "Este formulario entrena de verdad en el servidor. En CPU, con 5 folds y 2 epocas, puede "
        "tardar varios minutos. Use un presupuesto pequeno durante la exposicion. No se modifica "
        "el motor ni el esquema: solo se crea un experimento mediante la API existente."
    )
    datasets = try_get("/image-datasets", {"page_size": 50}, {"items": []}).get("items", [])
    catalog = try_get("/training/catalog", default={})
    models = catalog.get("models", []) if isinstance(catalog, dict) else []
    defaults = catalog.get("defaults", {}) if isinstance(catalog, dict) else {}
    if not datasets or not models:
        st.error("No se pudieron leer datasets o el catalogo de modelos.")
        return

    dataset_options = {dataset_label(item): item for item in datasets}
    model_options = {f"{item.get('name')} · {item.get('code')}": item for item in models}

    with st.form("new_experiment"):
        c1, c2 = st.columns(2)
        dataset_label_selected = c1.selectbox("Dataset", list(dataset_options))
        model_label_selected = c2.selectbox("Arquitectura", list(model_options))
        name = st.text_input("Nombre del experimento", value="Demostracion Streamlit - presupuesto reducido")
        description = st.text_area(
            "Descripcion",
            value="Experimento lanzado desde el cliente Streamlit para demostrar el motor sobre un dataset publico real.",
            height=70,
        )
        c1, c2, c3, c4 = st.columns(4)
        outer_folds = c1.number_input("Folds externos", min_value=2, max_value=5, value=int(defaults.get("outer_folds", 5)))
        inner_folds = c2.number_input("Folds internos", min_value=2, max_value=3, value=2)
        epochs = c3.number_input("Epocas", min_value=1, max_value=10, value=2)
        image_size = c4.selectbox("Resolucion", [64, 96, 128, 160, 224], index=2)
        c1, c2, c3 = st.columns(3)
        trials = c1.number_input("Trials por fold", min_value=1, max_value=3, value=1)
        batch_size = c2.selectbox("Batch size", [16, 32, 64], index=1)
        splitter = c3.selectbox("Particion", ["stratified", "auto", "stratified_group"], index=0)
        st.caption(
            "En DeepWeeds y PlantDoc se uso `stratified`: la particion por grupo no es viable porque "
            "las clases quedan contenidas en pocos grupos o fechas."
        )
        accepted = st.checkbox(
            "Entiendo que el entrenamiento consume CPU y puede tardar varios minutos.",
            value=False,
        )
        submitted = st.form_submit_button("Validar y lanzar experimento", type="primary", width="stretch")

    dataset = dataset_options[dataset_label_selected]
    model = model_options[model_label_selected]

    if submitted:
        if not accepted:
            st.error("Debe aceptar el aviso de consumo de recursos antes de lanzar el experimento.")
            return
        try:
            feasibility = get(
                f"/training/datasets/{dataset['id']}/feasibility",
                {
                    "outer_folds": int(outer_folds),
                    "inner_folds": int(inner_folds),
                    "min_class_samples": 5,
                    "splitter": splitter,
                },
                ttl=0,
            )
        except ApiError as exc:
            st.error(f"No se pudo validar el dataset. {exc.message}")
            return
        if feasibility.get("problems"):
            st.error("El dataset no es viable con esa configuracion:\n\n- " + "\n- ".join(feasibility["problems"]))
            return
        if feasibility.get("warnings"):
            st.warning("Advertencias de la validacion:\n\n- " + "\n- ".join(feasibility["warnings"]))

        payload = {
            "name": name,
            "description": description,
            "dataset_id": dataset["id"],
            "model": model["code"],
            "mode": "manual",
            "seed": 42,
            "nested_cv": {
                "outer_folds": int(outer_folds),
                "inner_folds": int(inner_folds),
                "splitter": splitter,
                "min_class_samples": 5,
                "objective": "f1_macro",
            },
            "resources": {
                "device": "cpu",
                "n_trials": int(trials),
                "num_workers": 0,
                "mixed_precision": False,
                "checkpoint_dir": "",
            },
            "hyperparameters": {
                "epochs": {"field": "epochs", "space": "fixed", "value": int(epochs)},
                "batch_size": {"field": "batch_size", "space": "fixed", "value": int(batch_size)},
                "image_size": {"field": "image_size", "space": "fixed", "value": int(image_size)},
                "lr": {"field": "lr", "space": "fixed", "value": 0.0005},
                "dropout": {"field": "dropout", "space": "fixed", "value": 0.3},
                "optimizer": {
                    "field": "optimizer",
                    "space": "categorical",
                    "value": "adamw",
                    "choices": ["adamw", "sgd"],
                },
                "scheduler": {"field": "scheduler", "space": "fixed", "value": "cosine"},
                "weight_decay": {"field": "weight_decay", "space": "fixed", "value": 0.0001},
                "early_stopping": {"field": "early_stopping", "space": "fixed", "value": 2},
                "label_smoothing": {"field": "label_smoothing", "space": "fixed", "value": 0.0},
            },
            "transfer_learning": {
                "use_pretrained": True,
                "strategy": "partial",
                "unfreeze_blocks": 2,
                "backbone_lr_factor": 0.1,
                "head": "dropout_linear",
            },
            "augmentation": {
                "horizontal_flip": True,
                "rotation": 10,
                "random_crop": True,
                "color_jitter": 0.2,
                "normalize": True,
            },
        }
        try:
            result = post("/training/experiments", payload)
        except ApiError as exc:
            st.error(f"No se pudo crear el experimento. {exc.message}")
            return
        st.session_state["last_experiment_id"] = result.get("id")
        st.success(
            f"Experimento creado: **{result.get('code')}** (ID {result.get('id')}). "
            f"Estado inicial: `{result.get('status')}`."
        )
        st.session_state["last_experiment"] = result
        st.cache_data.clear()

    last_id = st.session_state.get("last_experiment_id")
    if last_id:
        st.divider()
        st.subheader(f"Progreso del experimento {last_id}")
        if st.button("Actualizar progreso", width="stretch"):
            st.cache_data.clear()
        progress = try_get(f"/training/experiments/{last_id}/progress", default={}, ttl=0)
        if progress:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Estado", progress.get("status_label", "—"))
            c2.metric("Avance", f"{fmt_num(progress.get('progress'), 1)} %")
            c3.metric("Fold", progress.get("current_outer_fold", "—"))
            c4.metric("Epoca", progress.get("current_epoch", "—"))
            if progress.get("error_message"):
                st.error(progress["error_message"])
            if progress.get("terminal"):
                st.info("El experimento llego a un estado terminal. Revise la pagina Experimentos.")


# ---------------------------------------------------------------------------
# Pagina: acerca de
# ---------------------------------------------------------------------------
def page_about() -> None:
    page_header(
        "Acerca de la aplicacion",
        "Que es, que demuestra y que limites debe declarar en la exposicion.",
    )
    st.markdown(
        """
### Proposito

SYMOS PRJ-12 integra un motor de machine learning en Python con una API FastAPI, una base
PostgreSQL y una interfaz web. Esta aplicacion **Streamlit** es el cliente que faltaba para
cumplir la consigna docente: una aplicacion terminada y funcional que usa el motor con
datasets publicos reales y presenta resultados reales con pruebas estadisticas robustas.

La aplicacion no reimplementa el motor. Consume la API existente:

- `POST /api/auth/login`
- `GET /api/image-datasets`, `/image-stats/analysis`
- `GET /api/training/experiments`, `/training/experiments/{id}/results`
- `GET /api/evaluation/runs`, `/statistics`, `/results`, `/ranking`, `/explanations`
- `GET /api/reports-center`, `/reports-center/{id}`
- `GET /api/inference`, `/inference/dashboard`
- `GET /api/optuna/studies`, `/trials`
- `POST /api/training/experiments` y `POST /api/inference` para las acciones en vivo

### Datos y resultados

Los datasets DeepWeeds (900 imagenes, 9 clases) y PlantDoc (674 imagenes, 27 clases) son
subconjuntos reales de fuentes publicas, con licencia y procedencia documentadas. EuroSAT
RGB (2 000 imagenes, 10 clases) se conserva como referencia. No se inventaron etiquetas,
coordenadas ni fechas: cuando la fuente no las trae, se declara la ausencia.

Los experimentos 15 a 20 usaron validacion cruzada anidada de 5 folds externos, presupuesto
reducido (3 epocas, 128 px, 1 trial) y CPU. Por eso las metricas son bajas: miden la
viabilidad del flujo, no el rendimiento de produccion.

### Pruebas estadisticas

Cada evaluacion incluye 13 pruebas: Shapiro-Wilk, Friedman, Wilcoxon pareado con correccion
de Holm, McNemar sobre imagenes emparejadas, Nemenyi, bootstrap (300 o 1000 replicas),
tamanos de efecto e intervalos de confianza. Con n = 5 folds, Wilcoxon no puede alcanzar
p < 0,05 (minimo 0,0625). Por eso la ausencia de significancia no demuestra equivalencia.

### Limites que debe declarar

1. Los folds externos no son muestras independientes: los conjuntos de entrenamiento se
   superponen.
2. Las metricas corresponden a un presupuesto reducido y a subconjuntos pequenos.
3. Grad-CAM describe el comportamiento del modelo; no prueba causalidad.
4. La severidad fitosanitaria no se determina si falta informacion o si la prediccion es OOD.
5. El ranking multicriterio es una ayuda a la decision, no evidencia estadistica.
6. Sentinel Hub NDVI/NDWI requiere credenciales opcionales; sin ellas no se inventan indices.
        """
    )
    st.info(
        "Documentacion: `docs/prj12/MANUAL_DE_USO.md` · Evidencia: `docs/prj12/DATASETS_REALES.md` · "
        "Arranque del backend: `scripts/start_platform.ps1` · Arranque de Streamlit: `scripts/run_streamlit.ps1`."
    )
    st.caption(
        f"Cliente Streamlit v{APP_VERSION}. Motor y API: SYMOS 1.0.0. "
        "Las cifras mostradas se leen en tiempo de ejecucion desde la API."
    )


def page_risk_v2() -> None:
    """Segunda mejora del motor: calibración, abstención y procedencia."""
    from urllib.parse import urlencode

    page_header(
        "Motor de riesgo v2",
        "Segunda mejora del motor de riesgo: calibración por fiabilidad, abstención, "
        "procedencia de cada factor y prioridad de revisión. El motor v1 sigue intacto.",
    )

    summary = try_get("/risks/v2-summary", {"limit": 500}, default={})
    if not summary:
        st.info("No hay resumen v2 disponible. Verifique la conexion con el backend.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Lotes reales", summary.get("plots", 0))
    c2.metric("Puntuacion media v1", summary.get("mean_raw_score", 0))
    c3.metric("Puntuacion media v2", summary.get("mean_calibrated_score", 0))
    c4.metric("Abstenciones", summary.get("abstentions", 0))

    dist_v1 = summary.get("distribution_v1", {}) or {}
    dist_v2 = summary.get("distribution_v2", {}) or {}
    levels = sorted(set(dist_v1) | set(dist_v2))
    dist = pd.DataFrame(
        {
            "Nivel": levels,
            "v1": [dist_v1.get(level, 0) for level in levels],
            "v2": [dist_v2.get(level, 0) for level in levels],
        }
    )
    st.dataframe(dist, width="stretch", hide_index=True)
    st.caption(
        f"Fiabilidad media: {summary.get('mean_reliability', 0)} · "
        f"desplazamiento absoluto medio: {summary.get('mean_abs_shift', 0)} puntos · "
        f"version {summary.get('engine_version', '2.0.0')}"
    )
    st.download_button(
        "Descargar comparacion v1/v2 (JSON)",
        data=json.dumps(summary, ensure_ascii=False, indent=2),
        file_name="riesgo_v2_comparacion.json",
        mime="application/json",
        width="stretch",
    )

    st.subheader("Evaluar un lote con la mejora v2")
    plots_payload = try_get("/plots", {"page_size": 500}, {"items": []})
    items = plots_payload.get("items", []) if isinstance(plots_payload, dict) else []
    options: dict[str, int] = {}
    for item in items:
        plot_id = item.get("id")
        if plot_id is None:
            continue
        code = item.get("code") or item.get("plot_code") or f"Lote {plot_id}"
        options[f"{code} · #{plot_id}"] = int(plot_id)
    if not options:
        st.info("No hay lotes disponibles para evaluar.")
        return

    selected = st.selectbox("Lote", list(options))
    plot_id = options[selected]
    col1, col2 = st.columns(2)
    use_ood = col1.checkbox("Aplicar distancia OOD observada", value=False)
    ood_distance = col1.number_input("Distancia OOD", value=1.0, min_value=0.0, format="%.4f")
    ood_threshold = col2.number_input("Umbral OOD (percentil 95)", value=1.1, min_value=0.0, format="%.4f")
    persist = col2.checkbox("Persistir la evaluacion v2", value=False)

    if st.button("Evaluar con el motor v2", width="stretch"):
        params = {"persist": str(persist).lower()}
        if use_ood:
            params["ood_distance"] = str(ood_distance)
            params["ood_threshold"] = str(ood_threshold)
        path = f"/risks/evaluate-v2/{plot_id}?{urlencode(params)}"
        with st.spinner("Calculando calibracion y procedencia..."):
            result = post(path, {})
        v2 = result.get("v2", {})
        if v2.get("abstain"):
            st.warning("El motor se abstiene: " + "; ".join(v2.get("reasons", [])))
        else:
            st.success("Evaluacion v2 emitida: " + ", ".join(v2.get("reasons", [])))

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Puntuacion v1", result["v1"]["risk_score"])
        m2.metric("Puntuacion v2", v2.get("calibrated_score", 0))
        m3.metric("Fiabilidad", v2.get("reliability", 0))
        m4.metric("Prioridad revision", v2.get("review_priority", 0))
        st.caption(
            f"Nivel v1: {result['v1']['risk_level']} · Nivel v2: {v2.get('level')} · "
            f"incertidumbre: {v2.get('uncertainty', 0)}"
        )
        st.dataframe(
            pd.DataFrame(v2.get("reasons", []), columns=["Motivo de la decision"]),
            width="stretch",
            hide_index=True,
        )
        st.subheader("Procedencia de los factores")
        st.dataframe(pd.DataFrame(result.get("provenance", [])), width="stretch", hide_index=True)
        st.caption(result.get("limitations", ""))
        st.download_button(
            "Descargar evaluacion v2 (JSON)",
            data=json.dumps(result, ensure_ascii=False, indent=2),
            file_name=f"riesgo_v2_{result.get('plot_code', plot_id)}.json",
            mime="application/json",
            width="stretch",
        )


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------
PAGES = {
    "Panel general": page_panel,
    "Datasets reales": page_datasets,
    "Experimentos": page_experiments,
    "Evaluacion y estadistica": page_evaluation,
    "XAI y reportes": page_xai_reports,
    "Inferencia": page_inference,
    "Motor de riesgo v2": page_risk_v2,
    "Optuna": page_optuna,
    "Nuevo experimento": page_new_experiment,
    "Acerca de la aplicacion": page_about,
}


def main() -> None:
    st.set_page_config(
        page_title="SYMOS PRJ-12 · Motor de IA",
        page_icon="🌿",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.session_state.setdefault("api_url", DEFAULT_API)

    if "token" not in st.session_state:
        render_login()
        return

    try:
        health = get("/health", ttl=10)
    except AuthError as exc:
        auth_guard(exc)
        return
    except ApiError as exc:
        render_connection_error(exc)
        return

    st.session_state["health"] = health
    nav = render_sidebar(health)
    try:
        PAGES[nav]()
    except AuthError as exc:
        auth_guard(exc)
    except ApiError as exc:
        st.error(f"La operacion fallo: {exc.message}")
        if st.button("Reintentar", width="stretch"):
            st.cache_data.clear()
            st.rerun()


if __name__ == "__main__":
    main()
