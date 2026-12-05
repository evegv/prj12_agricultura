"""Infraestructura común de los adaptadores de fuentes oficiales (PRJ-12).

Incluye:
- Cliente HTTPX asíncrono con timeout, reintentos, caché de consultas, límite de
  descarga y control de tasa por host.
- Validación de URL permitidas (protección SSRF): solo HTTPS y hosts oficiales.
- Contratos normalizados de estado, catálogo, búsqueda e importación.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import math
import random
import time
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, ClassVar
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import settings

USER_AGENT = "SYMOS/1.0 (plataforma de trazabilidad agroproductiva; contacto: soporte@symos.pe)"

REDIRECT_CODES = {301, 302, 303, 307, 308}
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504}


class SourceError(Exception):
    """Error controlado de una fuente oficial, apto para devolverse al cliente."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "source_error",
        status_code: int = 502,
        requires_configuration: bool = False,
        missing_config: list[str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.requires_configuration = requires_configuration
        self.missing_config = missing_config or []
        self.details = details or {}


def utc_iso(value: datetime | None = None) -> str:
    value = value or datetime.now(timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    for candidate in (text, text.replace("Z", "+00:00"), text[:19]):
        try:
            parsed = datetime.fromisoformat(candidate)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _host_allowed(host: str, allowed: set[str]) -> bool:
    host = host.lower().strip(".")
    if host in allowed:
        return True
    # Se permite un subdominio directo de un host oficial declarado.
    return any(host.endswith(f".{entry}") for entry in allowed)


def allowed_hosts() -> set[str]:
    raw = settings.datasource_allowed_hosts or ""
    return {part.strip().lower() for part in raw.split(",") if part.strip()}


def validate_url(url: str) -> str:
    """Valida esquema, host y puerto antes de cualquier petición (anti-SSRF)."""
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise SourceError(
            "Solo se permiten conexiones HTTPS a servicios oficiales",
            code="url_no_permitida",
            status_code=400,
        )
    host = (parsed.hostname or "").lower()
    if not host or not _host_allowed(host, allowed_hosts()):
        raise SourceError(
            f"Host no autorizado para fuentes oficiales: {host or '(vacío)'}",
            code="host_no_permitido",
            status_code=400,
        )
    if parsed.port not in (None, 443):
        raise SourceError(
            "Puerto no permitido para servicios oficiales",
            code="puerto_no_permitido",
            status_code=400,
        )
    return url


@dataclass
class CachedResponse:
    expires_at: float
    payload: Any
    content_type: str = ""
    final_url: str = ""


class OfficialHttpClient:
    """Cliente HTTPX acotado a los hosts oficiales configurados."""

    def __init__(
        self,
        *,
        timeout: float | None = None,
        retries: int | None = None,
        cache_ttl: int | None = None,
        rate_limit_per_minute: int | None = None,
        max_download_bytes: int | None = None,
    ) -> None:
        self.timeout = timeout or settings.datasource_timeout_seconds
        self.retries = settings.datasource_max_retries if retries is None else retries
        self.cache_ttl = settings.datasource_cache_ttl_seconds if cache_ttl is None else cache_ttl
        self.rate_limit = rate_limit_per_minute or settings.datasource_rate_limit_per_minute
        self.max_download_bytes = max_download_bytes or settings.datasource_max_download_mb * 1024 * 1024
        self._cache: dict[str, CachedResponse] = {}
        self._cache_lock = asyncio.Lock()
        self._host_lock = asyncio.Lock()
        self._host_hits: dict[str, deque[float]] = {}
        self._semaphore = asyncio.Semaphore(4)

    def _cache_key(self, method: str, url: str, params: dict | None, body: Any) -> str:
        return repr((method.upper(), url, sorted((params or {}).items()), body))

    async def _cache_get(self, key: str) -> CachedResponse | None:
        async with self._cache_lock:
            entry = self._cache.get(key)
            if entry and entry.expires_at > time.time():
                return entry
            if entry:
                self._cache.pop(key, None)
        return None

    async def _cache_put(self, key: str, payload: Any, ttl: int, content_type: str, final_url: str) -> None:
        async with self._cache_lock:
            if len(self._cache) > 512:
                self._cache.clear()
            self._cache[key] = CachedResponse(
                expires_at=time.time() + max(1, ttl),
                payload=payload,
                content_type=content_type,
                final_url=final_url,
            )

    async def _throttle(self, host: str) -> None:
        async with self._host_lock:
            hits = self._host_hits.setdefault(host, deque())
            now = time.monotonic()
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= self.rate_limit:
                wait = 60 - (now - hits[0]) + 0.05
            else:
                hits.append(now)
                wait = 0
        if wait > 0:
            await asyncio.sleep(min(wait, 10))
            async with self._host_lock:
                self._host_hits.setdefault(host, deque()).append(time.monotonic())

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        stream: bool = False,
        max_bytes: int | None = None,
    ) -> httpx.Response:
        validate_url(url)
        attempts = max(1, self.retries + 1)
        last_error: Exception | None = None
        for attempt in range(attempts):
            current = url
            redirects = 0
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(self.timeout, connect=min(10, self.timeout)),
                    follow_redirects=False,
                    headers={"User-Agent": USER_AGENT, **(headers or {})},
                ) as client:
                    while True:
                        await self._throttle((urlsplit(current).hostname or "").lower())
                        async with self._semaphore:
                            if stream:
                                request = client.build_request(method, current, params=params, json=json_body)
                                response = await client.send(request, stream=True)
                            else:
                                response = await client.request(method, current, params=params, json=json_body)
                        if response.status_code in REDIRECT_CODES and response.headers.get("location"):
                            redirects += 1
                            if redirects > 3:
                                raise SourceError(
                                    "Demasiadas redirecciones del servicio oficial",
                                    code="redireccion_excesiva",
                                )
                            current = validate_url(urljoin(current, response.headers["location"]))
                            if stream:
                                await response.aclose()
                            continue
                        if response.status_code in RETRY_STATUS and attempt < attempts - 1:
                            retry_after = response.headers.get("retry-after")
                            delay = min(float(retry_after), 3.0) if retry_after and retry_after.isdigit() else 0.4 * (2**attempt)
                            if stream:
                                await response.aclose()
                            await asyncio.sleep(delay + random.uniform(0, 0.2))
                            break
                        if response.status_code >= 400:
                            body_preview = ""
                            if not stream:
                                body_preview = (response.text or "")[:300]
                            requested = current
                            raise SourceError(
                                f"El servicio oficial respondió HTTP {response.status_code}",
                                code="error_servicio_oficial",
                                status_code=502,
                                details={"status": response.status_code, "url": requested, "body": body_preview},
                            )
                        return response
            except SourceError:
                raise
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < attempts - 1:
                    await asyncio.sleep(0.4 * (2**attempt) + random.uniform(0, 0.2))
                    continue
                raise SourceError(
                    f"No fue posible conectar con el servicio oficial: {type(exc).__name__}",
                    code="sin_conexion",
                    status_code=503,
                ) from exc
        raise SourceError(
            f"No fue posible conectar con el servicio oficial: {last_error}",
            code="sin_conexion",
            status_code=503,
        )

    async def request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        cache_ttl: int | None = None,
        cache: bool = True,
    ) -> Any:
        key = self._cache_key(method, url, params, json_body)
        if cache:
            cached = await self._cache_get(key)
            if cached is not None:
                return copy.deepcopy(cached.payload)
        response = await self._request(method, url, params=params, json_body=json_body, headers=headers)
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceError(
                "El servicio oficial no devolvió JSON válido",
                code="respuesta_invalida",
                details={"url": str(response.url), "body": (response.text or "")[:300]},
            ) from exc
        if cache:
            await self._cache_put(
                key, payload, cache_ttl if cache_ttl is not None else self.cache_ttl,
                response.headers.get("content-type", ""), str(response.url),
            )
        return payload

    async def request_bytes(
        self,
        url: str,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        max_bytes: int | None = None,
    ) -> tuple[bytes, str, str]:
        """Descarga acotada. Devuelve ``(bytes, content_type, final_url)``.

        A diferencia de ``_request``, el cliente HTTPX permanece abierto mientras
        se consumen los bytes; de lo contrario el flujo se cerraría antes de leer.
        """
        limit = max_bytes or self.max_download_bytes
        validate_url(url)
        attempts = max(1, self.retries + 1)
        last_error: Exception | None = None
        for attempt in range(attempts):
            current = url
            redirects = 0
            retry_attempt = False
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(self.timeout, connect=min(10, self.timeout)),
                    follow_redirects=False,
                    headers={"User-Agent": USER_AGENT, **(headers or {})},
                ) as client:
                    while True:
                        await self._throttle((urlsplit(current).hostname or "").lower())
                        async with self._semaphore:
                            request = client.build_request(
                                method, current, params=params, json=json_body
                            )
                            response = await client.send(request, stream=True)
                        if response.status_code in REDIRECT_CODES and response.headers.get("location"):
                            redirects += 1
                            await response.aclose()
                            if redirects > 3:
                                raise SourceError(
                                    "Demasiadas redirecciones del servicio oficial",
                                    code="redireccion_excesiva",
                                )
                            current = validate_url(urljoin(current, response.headers["location"]))
                            continue
                        if response.status_code in RETRY_STATUS and attempt < attempts - 1:
                            retry_after = response.headers.get("retry-after")
                            delay = (
                                min(float(retry_after), 3.0)
                                if retry_after and retry_after.isdigit()
                                else 0.4 * (2**attempt)
                            )
                            await response.aclose()
                            await asyncio.sleep(delay + random.uniform(0, 0.2))
                            retry_attempt = True
                            break
                        if response.status_code >= 400:
                            body_preview = (await response.aread())[:300].decode("utf-8", "replace")
                            await response.aclose()
                            raise SourceError(
                                f"El servicio oficial respondió HTTP {response.status_code}",
                                code="error_servicio_oficial",
                                status_code=502,
                                details={
                                    "status": response.status_code,
                                    "url": current,
                                    "body": body_preview,
                                },
                            )
                        content_type = response.headers.get("content-type", "")
                        final_url = str(response.url)
                        chunks: list[bytes] = []
                        total = 0
                        try:
                            async for chunk in response.aiter_bytes():
                                total += len(chunk)
                                if total > limit:
                                    raise SourceError(
                                        f"La descarga excede el límite configurado "
                                        f"({limit // (1024 * 1024)} MB)",
                                        code="descarga_excesiva",
                                        status_code=413,
                                    )
                                chunks.append(chunk)
                        except SourceError:
                            raise
                        except httpx.HTTPError as exc:
                            last_error = exc
                            retry_attempt = True
                        finally:
                            await response.aclose()
                        if not retry_attempt:
                            return b"".join(chunks), content_type, final_url
                        break
            except SourceError:
                raise
            except httpx.HTTPError as exc:
                last_error = exc
                retry_attempt = True
            if retry_attempt and attempt < attempts - 1:
                await asyncio.sleep(0.4 * (2**attempt) + random.uniform(0, 0.2))
                continue
            if retry_attempt:
                raise SourceError(
                    "La descarga desde el servicio oficial se interrumpió; intente nuevamente",
                    code="descarga_interrumpida",
                    status_code=503,
                    details={"error": type(last_error).__name__ if last_error else "desconocido"},
                ) from last_error
        raise SourceError(
            "La descarga desde el servicio oficial no pudo completarse",
            code="descarga_interrumpida",
            status_code=503,
            details={"error": str(last_error)[:200]},
        )

    async def request_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        cache_ttl: int | None = None,
    ) -> str:
        key = self._cache_key("GET", url, params, None)
        cached = await self._cache_get(key)
        if cached is not None and isinstance(cached.payload, str):
            return cached.payload
        response = await self._request("GET", url, params=params, headers=headers)
        text = response.text
        await self._cache_put(key, text, cache_ttl or self.cache_ttl, response.headers.get("content-type", ""), str(response.url))
        return text


@dataclass
class ImportAsset:
    filename: str
    data: bytes
    kind: str = "data"
    mime_type: str = "application/octet-stream"
    external_url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class ImportBundle:
    external_id: str
    name: str
    assets: list[ImportAsset]
    description: str = ""
    category: str = ""
    coverage_period: str = ""
    data_format: str = ""
    license: str = ""
    update_date: date | None = None
    record_count: int | None = None
    scope: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    technical: dict[str, Any] = field(default_factory=dict)
    link_images: bool = False


def normalize_item(
    *,
    external_id: str,
    name: str,
    institution: str,
    category: str,
    period: str = "",
    data_format: str = "",
    records: int | None = None,
    updated_at: str | None = None,
    size_bytes: int | None = None,
    availability: str = "disponible",
    external_url: str = "",
    requires_download: bool = False,
    variables: list[str] | None = None,
    technical: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "external_id": external_id,
        "nombre": name,
        "institucion": institution,
        "categoria": category,
        "periodo": period or "—",
        "formato": data_format or "—",
        "registros": records,
        "actualizacion": updated_at,
        "tamano_bytes": size_bytes,
        "disponibilidad": availability,
        "tipo": "Oficial",
        "fuente": "Oficial",
        "url_externa": external_url,
        "requiere_descarga": requires_download,
        "variables": variables or [],
        "ficha_tecnica": technical or {},
        "advertencias": warnings or [],
    }


def paginate_items(items: list[dict], page: int, page_size: int) -> dict[str, Any]:
    total = len(items)
    pages = max(1, math.ceil(total / page_size)) if total else 0
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def polygon_area_km2(coordinates: list[list[float]] | list[tuple[float, float]]) -> float:
    """Área esférica aproximada de un polígono lon/lat (sin dependencias SIG)."""
    points = [(float(p[0]), float(p[1])) for p in coordinates if len(p) >= 2]
    if len(points) < 3:
        return 0.0
    if points[0] != points[-1]:
        points.append(points[0])
    radius = 6371.0088
    total = 0.0
    for index in range(len(points) - 1):
        lon1, lat1 = math.radians(points[index][0]), math.radians(points[index][1])
        lon2, lat2 = math.radians(points[index + 1][0]), math.radians(points[index + 1][1])
        total += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return abs(total * radius * radius / 2.0)


def bbox_area_km2(bbox: list[float]) -> float:
    if len(bbox) != 4:
        return 0.0
    min_lon, min_lat, max_lon, max_lat = (float(v) for v in bbox)
    return polygon_area_km2(
        [(min_lon, min_lat), (max_lon, min_lat), (max_lon, max_lat), (min_lon, max_lat)]
    )


class BaseAdapter(ABC):
    """Contrato de un adaptador de fuente oficial."""

    code: ClassVar[str]
    name: ClassVar[str]
    institution: ClassVar[str]
    category: ClassVar[str]
    description: ClassVar[str]
    docs_url: ClassVar[str] = ""
    base_url: ClassVar[str] = ""
    license: ClassVar[str] = ""
    requires_credentials: ClassVar[bool] = False
    required_config: ClassVar[tuple[str, ...]] = ()

    def __init__(self, client: OfficialHttpClient | None = None) -> None:
        self.client = client or OfficialHttpClient()

    # --- Estado -----------------------------------------------------------
    def missing_config(self) -> list[str]:
        return []

    def configured(self) -> bool:
        return not self.missing_config()

    def source_card(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "institution": self.institution,
            "category": self.category,
            "description": self.description,
            "source_type": "oficial",
            "docs_url": self.docs_url,
            "base_url": self.base_url,
            "license": self.license,
            "requires_credentials": self.requires_credentials,
        }

    @abstractmethod
    async def probe(self) -> dict[str, Any]:
        """Comprueba la conexión real. Debe devolver ``detail`` y ``notes``."""

    async def check_status(self) -> dict[str, Any]:
        started = time.perf_counter()
        missing = self.missing_config()
        if missing:
            return {
                "connected": False,
                "status": "requiere_configuracion",
                "status_label": "Requiere configuración",
                "detail": (
                    "La fuente está disponible pero requiere credenciales o variables de entorno "
                    "para completar la conexión."
                ),
                "endpoint": self.base_url,
                "latency_ms": None,
                "requires_credentials": self.requires_credentials,
                "missing_config": missing,
                "notes": [],
            }
        try:
            result = await self.probe()
            latency = int((time.perf_counter() - started) * 1000)
            return {
                "connected": bool(result.get("connected", True)),
                "status": "conectado" if result.get("connected", True) else "error",
                "status_label": "Conectado" if result.get("connected", True) else "Error de conexión",
                "detail": result.get("detail", "Conexión validada contra el servicio oficial."),
                "endpoint": result.get("endpoint", self.base_url),
                "latency_ms": latency,
                "requires_credentials": self.requires_credentials,
                "missing_config": [],
                "notes": result.get("notes", []),
            }
        except SourceError as exc:
            return {
                "connected": False,
                "status": "requiere_configuracion" if exc.requires_configuration else "error",
                "status_label": "Requiere configuración" if exc.requires_configuration else "Error de conexión",
                "detail": exc.message,
                "endpoint": self.base_url,
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "requires_credentials": self.requires_credentials,
                "missing_config": exc.missing_config,
                "notes": [],
            }
        except Exception as exc:  # noqa: BLE001 - se informa sin exponer trazas
            return {
                "connected": False,
                "status": "error",
                "status_label": "Error de conexión",
                "detail": f"Error inesperado al verificar la fuente: {type(exc).__name__}",
                "endpoint": self.base_url,
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "requires_credentials": self.requires_credentials,
                "missing_config": [],
                "notes": [],
            }

    # --- Catálogo y consulta ---------------------------------------------
    @abstractmethod
    async def catalog(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Catálogo institucional completo (o filtrado) como ítems normalizados."""

    async def search(self, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        items = await self.catalog(filters or {})
        return {"items": items, "warnings": []}

    # --- Importación ------------------------------------------------------
    @abstractmethod
    async def build_import(self, external_id: str, options: dict[str, Any] | None = None) -> ImportBundle:
        """Descarga únicamente los datos necesarios y devuelve el paquete a persistir."""

    def find_catalog_item(self, items: list[dict[str, Any]], external_id: str) -> dict[str, Any] | None:
        for item in items:
            if item.get("external_id") == external_id:
                return item
        return None
