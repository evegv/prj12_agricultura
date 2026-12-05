"""Configuración central de SYMOS.

Todas las credenciales se leen de variables de entorno (ver .env.example).
No se almacenan secretos en el repositorio.
"""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Aplicación -------------------------------------------------------
    app_name: str = "SYMOS"
    app_version: str = "1.0.0"
    app_env: str = "development"
    debug: bool = False
    api_prefix: str = "/api"
    public_base_url: str = "http://127.0.0.1:8000"

    # --- Base de datos ----------------------------------------------------
    database_url: str = "postgresql+psycopg://symos:symos@127.0.0.1:5432/symos"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # --- Seguridad --------------------------------------------------------
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    password_min_length: int = 10
    max_login_attempts: int = 8
    login_lock_minutes: int = 15

    # --- CORS -------------------------------------------------------------
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000"

    # --- Datos y artefactos ----------------------------------------------
    seed_demo_data: bool = True
    uploads_dir: Path = BASE_DIR / "uploads"
    ml_dir: Path = BASE_DIR / "ml_artifacts"
    figures_dir: Path = BASE_DIR / "static" / "figures"
    reports_dir: Path = BASE_DIR / "static" / "reports"
    static_dir: Path = BASE_DIR / "static"
    frontend_dist: Path = BASE_DIR.parent / "frontend" / "dist"
    datasources_dir: Path = BASE_DIR / "uploads" / "data_sources"

    # --- PRJ-12 · Fuentes oficiales --------------------------------------
    geobosques_base_url: str = (
        "https://gis.bosques.gob.pe/server/rest/services/Interoperabilidad"
    )
    sentinel2_stac_url: str = "https://stac.dataspace.copernicus.eu/v1"
    sentinel_hub_token_url: str = (
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    )
    sentinel_hub_process_url: str = (
        "https://sh.dataspace.copernicus.eu/api/v1/process"
    )
    midagri_ckan_url: str = "https://www.datosabiertos.gob.pe/api/3/action"
    copernicus_client_id: str = ""
    copernicus_client_secret: str = ""
    datasource_timeout_seconds: int = 45
    datasource_max_retries: int = 2
    datasource_cache_ttl_seconds: int = 300
    datasource_rate_limit_per_minute: int = 30
    datasource_max_download_mb: int = 80
    datasource_allowed_hosts: str = (
        "gis.bosques.gob.pe,geobosques.minam.gob.pe,"
        "stac.dataspace.copernicus.eu,datahub.creodias.eu,zipper.creodias.eu,"
        "download.creodias.eu,"
        "catalogue.dataspace.copernicus.eu,download.dataspace.copernicus.eu,"
        "identity.dataspace.copernicus.eu,sh.dataspace.copernicus.eu,"
        "www.datosabiertos.gob.pe,datosabiertos.gob.pe"
    )

    @field_validator("secret_key")
    @classmethod
    def _reject_short_secret(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY debe tener al menos 32 caracteres")
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_dirs(self) -> None:
        for path in (
            self.uploads_dir,
            self.ml_dir,
            self.figures_dir,
            self.reports_dir,
            self.static_dir,
            self.datasources_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings


settings = get_settings()
