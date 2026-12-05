"""Utilidades geoespaciales (sin dependencia obligatoria de PostGIS).

El sistema almacena coordenadas WGS84 y polígonos en WKT. Cuando la extensión
PostGIS está disponible, `db/migrations/002_postgis.sql` crea las columnas
`geography` y sus índices GiST; la aplicación funciona igual sin ella.
"""
from __future__ import annotations

import math
from typing import Iterable

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia ortodrómica en kilómetros entre dos puntos WGS84."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def point_in_bbox(lat: float, lon: float, bbox: tuple[float, float, float, float]) -> bool:
    min_lat, min_lon, max_lat, max_lon = bbox
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


def nearest_distance_km(lat: float, lon: float, points: Iterable[tuple[float, float]]) -> float | None:
    distances = [haversine_km(lat, lon, plat, plon) for plat, plon in points]
    return min(distances) if distances else None


def polygon_area_ha(wkt: str) -> float | None:
    """Área aproximada de un polígono WKT simple (anillo exterior) en hectáreas."""
    try:
        body = wkt[wkt.index("((") + 2 : wkt.index("))")]
        ring = []
        for pair in body.split(","):
            lon, lat = (float(x) for x in pair.strip().split()[:2])
            ring.append((lat, lon))
        if len(ring) < 3:
            return None
        # Fórmula esférica del exceso (aproximación de área sobre esfera).
        area = 0.0
        for i in range(len(ring)):
            lat1, lon1 = ring[i]
            lat2, lon2 = ring[(i + 1) % len(ring)]
            area += math.radians(lon2 - lon1) * (
                2 + math.sin(math.radians(lat1)) + math.sin(math.radians(lat2))
            )
        return abs(area * EARTH_RADIUS_KM**2 / 2) * 100
    except (ValueError, IndexError):
        return None
