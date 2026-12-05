"""Aplicación FastAPI de SYMOS."""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text

from app.api import (
    alerts,
    auth,
    dashboard,
    data_sources,
    datasets,
    documents,
    evaluation,
    events,
    exports,
    farms,
    image_datasets,
    image_stats_api,
    image_validation,
    images,
    maintenance,
    ml,
    inference,
    ml_training,
    optuna,
    reports_center,
    xai,
    plots,
    producers,
    qr,
    reports,
    risks,
    users,
)
from app.core.config import settings
from app.core.db import Base, SessionLocal, check_database, engine
from app.models import Plot, Producer, User
from app.services.audit import log_event

logger = logging.getLogger("symos")


def _ensure_schema() -> None:
    """Crea las tablas que falten (las migraciones SQL siguen siendo la referencia)."""
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo verificar el esquema: %s", exc)


def _ensure_source_schema() -> None:
    """Aplica cambios idempotentes de PRJ-12 sobre una base ya existente.

    ``create_all`` crea las tablas nuevas, pero no añade columnas a tablas
    existentes; por eso la columna de origen se agrega de forma explícita.
    """
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE image_datasets "
                    "ADD COLUMN IF NOT EXISTS origin VARCHAR(40) NOT NULL DEFAULT 'manual'"
                )
            )
            conn.execute(
                text(
                    "UPDATE image_datasets SET origin = 'synthetic' "
                    "WHERE source_type = 'sintetico' AND origin = 'manual'"
                )
            )
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_image_datasets_origin ON image_datasets (origin)")
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo actualizar el esquema de fuentes oficiales: %s", exc)


def _sync_sources() -> None:
    """Registra las tres fuentes oficiales sin inventar su estado de conexión."""
    try:
        from app.services.datasources.storage import ensure_sources

        with SessionLocal() as db:
            created = ensure_sources(db)
        logger.info("Fuentes oficiales sincronizadas: %s nuevas", created)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudieron registrar las fuentes oficiales: %s", exc)


def _sync_catalog() -> None:
    """Añade permisos nuevos y sus asignaciones sin recrear la base."""
    try:
        from app.seed_demo import seed_datasets, sync_catalog

        with SessionLocal() as db:
            created = seed_datasets(db)
            linked = sync_catalog(db)
        if created or linked["permissions_created"] or linked["links_created"]:
            logger.info("Catálogo sincronizado: %s fuentes, %s", created, linked)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo sincronizar el catálogo de permisos: %s", exc)


def _sync_ml_catalog() -> None:
    """Registra las arquitecturas de la Fase 2 y reconcilia experimentos huérfanos."""
    try:
        from app.core.ml_catalog import seed_ml_models
        from app.services.ml_experiments import reconcile

        with SessionLocal() as db:
            result = seed_ml_models(db)
            stale = reconcile(db)
        if result["created"] or result["updated"]:
            logger.info("Catálogo de modelos sincronizado: %s", result)
        if stale["reconciled"]:
            logger.warning("Experimentos sin proceso final: %s", stale["reconciled"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo sincronizar el catálogo de modelos: %s", exc)



def _auto_seed() -> None:
    """Siembra datos de demostración solo si la base está vacía y está habilitado."""
    if not settings.seed_demo_data:
        return
    with SessionLocal() as db:
        producers = db.execute(select(func.count(Producer.id))).scalar_one()
        users_count = db.execute(select(func.count(User.id))).scalar_one()
    if producers or users_count:
        return
    logger.info("Base vacía: sembrando datos de demostración")
    from app.seed_demo import seed_all

    counts = seed_all()
    logger.info("Datos semilla creados: %s", counts)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        info = check_database()
        logger.info("Base de datos conectada: %s (PostGIS=%s)", info["version"][:40], info["postgis"])
        app.state.postgis = info["postgis"]
    except Exception as exc:  # noqa: BLE001
        logger.error("No se pudo conectar a la base de datos: %s", exc)
        raise
    _ensure_schema()
    _ensure_source_schema()
    _sync_catalog()
    _sync_sources()
    _sync_ml_catalog()
    _auto_seed()
    from app.ml.service import active_model_service

    if active_model_service.available:
        logger.info("Modelo activo cargado: %s", active_model_service.meta.get("selected"))
    else:
        logger.warning("No hay modelo de IA activo. Ejecute python -m app.ml.train")
    yield


app = FastAPI(
    title="SYMOS API",
    description=(
        "Plataforma Inteligente de Trazabilidad Agroproductiva y Evaluación de Riesgos "
        "Ambientales. API REST con autenticación JWT, control de acceso por roles, "
        "trazabilidad de la cadena, evaluación de riesgos con IA explicable, QR verificable, "
        "auditoría con cadena de hashes y reportes PDF/Word/Excel."
    ),
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUDITED_PREFIXES = {
    "producers": "productores",
    "farm-units": "unidades productivas",
    "plots": "lotes",
    "events": "trazabilidad",
    "documents": "documentos",
    "risks": "riesgos",
    "alerts": "alertas",
    "users": "usuarios",
    "roles": "usuarios",
    "audit": "auditoría",
    "ml": "modelos",
    "reports": "reportes",
    "qr": "qr",
    "dashboard": "panel",
    "auth": "autenticación",
    "datasets": "datos",
    "exports": "exportación",
    "maintenance": "mantenimiento",
    "image-datasets": "datasets de imágenes",
    "images": "imágenes",
    "image-validation": "validación de imágenes",
    "image-stats": "estadística de imágenes",
    "training": "entrenamiento",
    "evaluation": "evaluación de modelos",
    "xai": "explicabilidad de modelos",
    "reports-center": "reportes científicos",
    "inference": "inferencia y severidad",
    "optuna": "optimización de hiperparámetros",
}


def _module_from_path(path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2 or parts[0] != "api":
        return None
    return AUDITED_PREFIXES.get(parts[1])


@app.middleware("http")
async def audit_requests(request: Request, call_next):
    request.state.request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Response-Time-ms"] = f"{elapsed_ms:.0f}"
    # Las operaciones de escritura ya se auditan de forma explícita en cada endpoint.
    if request.method != "GET":
        return response
    module = _module_from_path(request.url.path)
    if module is None or request.url.path.startswith(("/api/docs", "/api/redoc", "/api/openapi")):
        return response
    try:
        with SessionLocal() as db:
            log_event(
                db,
                module=module,
                action=f"acceso de consulta a {module}",
                operation_type="consulta",
                entity=module,
                ip_address=request.headers.get("x-forwarded-for", request.client.host if request.client else None),
                user_agent=request.headers.get("user-agent"),
                result="exito" if response.status_code < 400 else f"http_{response.status_code}",
                detail=f"{request.method} {request.url.path} · {elapsed_ms:.0f} ms · id={request.state.request_id}",
                commit=True,
            )
    except Exception as exc:  # noqa: BLE001 - la auditoría nunca debe tumbar la petición
        logger.warning("No se pudo registrar auditoría: %s", exc)
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    """Errores de validación legibles y correlacionables por identificador."""
    request_id = getattr(request.state, "request_id", "-")
    details = []
    for error in exc.errors():
        location = " → ".join(str(part) for part in error.get("loc", []) if part not in {"body", "query", "path"})
        details.append(f"{location}: {error.get('msg')}")
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Datos inválidos: " + "; ".join(details),
            "errors": details,
            "request_id": request_id,
        },
    )


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    """Nunca expone trazas internas al cliente; deja el detalle en el registro."""
    request_id = getattr(request.state, "request_id", "-")
    logger.exception("Error no controlado [%s] en %s %s", request_id, request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "Error interno del servidor. Consulte el identificador de la petición con el administrador.",
            "request_id": request_id,
        },
    )


@app.get("/api/health", tags=["Sistema"], summary="Estado del servicio")
def health():
    db_info: dict = {"ok": False}
    try:
        db_info = check_database()
        db_info["ok"] = True
    except Exception as exc:  # noqa: BLE001
        db_info = {"ok": False, "error": str(exc)[:200]}
    from app.ml.service import active_model_service

    return {
        "status": "ok" if db_info.get("ok") else "degradado",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "database": {
            "connected": db_info.get("ok", False),
            "postgis": db_info.get("postgis", False),
        },
        "ml_model": active_model_service.meta.get("selected") if active_model_service.available else None,
    }


for module_router in (
    auth.router,
    users.router,
    producers.router,
    farms.router,
    plots.router,
    events.router,
    documents.router,
    risks.router,
    alerts.router,
    dashboard.router,
    ml.router,
    reports.router,
    qr.router,
    # PRJ-12 · fuentes oficiales (antes del router /datasets para evitar conflictos)
    data_sources.imported_router,
    data_sources.router,
    datasets.router,
    exports.router,
    maintenance.router,
    # Fase 1 · gestión, exploración y validación de datasets de imágenes
    image_datasets.router,
    images.router,
    image_validation.router,
    image_stats_api.router,
    # Fase 2 · entrenamiento de modelos de IA
    ml_training.router,
    # Fase 3 · evaluación y validación estadística
    evaluation.router,
    # Fase 4 · explicabilidad e interpretabilidad
    xai.router,
    # Fase 5 · generación de reportes
    reports_center.router,
    # Fase 6 · inferencia y severidad
    inference.router,
    # Fase 7 · Optuna UI
    optuna.router,
):
    app.include_router(module_router, prefix=settings.api_prefix)

app.include_router(qr.public_router, prefix=settings.api_prefix)

app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")
app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")

if settings.frontend_dist.exists():
    app.mount("/app", StaticFiles(directory=str(settings.frontend_dist), html=True), name="frontend")

    @app.get("/", include_in_schema=False)
    def root():
        return FileResponse(settings.frontend_dist / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path.startswith(("api", "static", "uploads", "app")):
            return JSONResponse(status_code=404, content={"detail": "No encontrado"})
        candidate = settings.frontend_dist / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(settings.frontend_dist / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def root_placeholder():
        return {
            "app": settings.app_name,
            "docs": "/api/docs",
            "message": "Interfaz no compilada. Ejecute el build del frontend o use el servidor de desarrollo.",
        }
