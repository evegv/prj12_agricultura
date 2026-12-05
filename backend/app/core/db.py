"""Conexión a PostgreSQL mediante SQLAlchemy 2.0."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_pre_ping=True,
    echo=settings.db_echo,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base declarativa de todos los modelos."""


@event.listens_for(engine, "connect")
def _set_session_utc(dbapi_connection, _record) -> None:  # pragma: no cover - infraestructura
    """Fuerza UTC en cada conexión para que las marcas de auditoría sean comparables."""
    try:
        with dbapi_connection.cursor() as cursor:
            cursor.execute("SET TIME ZONE 'UTC'")
    except Exception:
        # En motores sin soporte de zona horaria (p. ej. SQLite en pruebas) se ignora.
        pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> dict[str, object]:
    """Comprueba conectividad y detecta la disponibilidad de PostGIS."""
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version()")).scalar_one()
        postgis = conn.execute(
            text("SELECT count(*) FROM pg_extension WHERE extname = 'postgis'")
        ).scalar_one()
    return {"version": str(version), "postgis": bool(postgis)}
