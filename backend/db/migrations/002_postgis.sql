-- ===========================================================================
-- SYMOS · Migración 002 (opcional): PostGIS
--
-- La aplicación funciona sin PostGIS: almacena latitud/longitud (WGS84) y el
-- polígono del lote en texto WKT. Esta migración materializa esas geometrías
-- como columnas nativas cuando la extensión está instalada, habilitando
-- consultas espaciales e índices GiST sin cambiar la API.
--
-- Requisitos: paquete PostGIS para PostgreSQL 16 y privilegios de superusuario.
-- Aplicar:  psql -U postgres -d symos -f 002_postgis.sql
-- ===========================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Lotes: punto y polígono
ALTER TABLE plots
    ADD COLUMN IF NOT EXISTS geom_point geography(Point, 4326),
    ADD COLUMN IF NOT EXISTS geom_polygon geography(Polygon, 4326);

UPDATE plots
   SET geom_point = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
 WHERE geom_point IS NULL AND latitude IS NOT NULL AND longitude IS NOT NULL;

UPDATE plots
   SET geom_polygon = ST_GeogFromText(geometry_wkt)
 WHERE geom_polygon IS NULL AND geometry_wkt IS NOT NULL;

-- Eventos y productores
ALTER TABLE chain_events
    ADD COLUMN IF NOT EXISTS geom_point geography(Point, 4326);
UPDATE chain_events
   SET geom_point = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
 WHERE geom_point IS NULL AND latitude IS NOT NULL AND longitude IS NOT NULL;

ALTER TABLE producers
    ADD COLUMN IF NOT EXISTS geom_point geography(Point, 4326);
UPDATE producers
   SET geom_point = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
 WHERE geom_point IS NULL AND latitude IS NOT NULL AND longitude IS NOT NULL;

-- Áreas protegidas: buffer de referencia para proximidad
ALTER TABLE protected_areas
    ADD COLUMN IF NOT EXISTS geom_point geography(Point, 4326),
    ADD COLUMN IF NOT EXISTS geom_buffer geography(Polygon, 4326);
UPDATE protected_areas
   SET geom_point = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography
 WHERE geom_point IS NULL;
UPDATE protected_areas
   SET geom_buffer = ST_Buffer(geom_point, radius_km * 1000)::geography
 WHERE geom_buffer IS NULL AND geom_point IS NOT NULL;

-- Índices espaciales
CREATE INDEX IF NOT EXISTS ix_plots_geom_point ON plots USING GIST (geom_point);
CREATE INDEX IF NOT EXISTS ix_plots_geom_polygon ON plots USING GIST (geom_polygon);
CREATE INDEX IF NOT EXISTS ix_events_geom_point ON chain_events USING GIST (geom_point);
CREATE INDEX IF NOT EXISTS ix_producers_geom_point ON producers USING GIST (geom_point);
CREATE INDEX IF NOT EXISTS ix_protected_geom_buffer ON protected_areas USING GIST (geom_buffer);

-- Vista de proximidad lote ↔ área protegida (usada por el motor de riesgo)
CREATE OR REPLACE VIEW v_plot_protected_proximity AS
SELECT p.id AS plot_id,
       p.code AS plot_code,
       a.id AS protected_area_id,
       a.name AS protected_area,
       ST_Distance(p.geom_point, a.geom_point) / 1000.0 AS distance_km,
       ST_Intersects(p.geom_point, a.geom_buffer) AS inside_buffer
  FROM plots p
  CROSS JOIN protected_areas a
 WHERE p.geom_point IS NOT NULL;

COMMIT;
