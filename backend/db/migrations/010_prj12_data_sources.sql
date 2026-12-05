-- ===========================================================================
-- PRJ-12 · Fuentes de datos oficiales (GeoBosques, Sentinel-2, MIDAGRI)
-- Migración compatible: no elimina ni reemplaza tablas existentes.
--
-- Notas:
-- * Los archivos originales viven en disco (uploads/data_sources); en la base
--   solo se guardan rutas, SHA-256, metadatos y la referencia institucional.
-- * PostGIS no está instalado en esta instalación. La geometría se conserva
--   como JSONB/WKT en `datasets.dataset_metadata`; si PostGIS está disponible
--   puede añadirse una columna geometry en una migración posterior.
-- ===========================================================================

CREATE TABLE IF NOT EXISTS data_sources (
    id                    SERIAL PRIMARY KEY,
    code                  VARCHAR(40)  NOT NULL UNIQUE,
    name                  VARCHAR(160) NOT NULL,
    institution           VARCHAR(200) NOT NULL,
    category              VARCHAR(120) NOT NULL,
    source_type           VARCHAR(20)  NOT NULL DEFAULT 'oficial',
    description           TEXT         NOT NULL DEFAULT '',
    base_url              VARCHAR(500) NOT NULL,
    docs_url              VARCHAR(500) NOT NULL DEFAULT '',
    license               VARCHAR(300) NOT NULL DEFAULT '',
    requires_credentials  BOOLEAN      NOT NULL DEFAULT FALSE,
    status                VARCHAR(24)  NOT NULL DEFAULT 'sin_verificar',
    status_detail         TEXT         NOT NULL DEFAULT '',
    last_checked_at       TIMESTAMPTZ,
    last_success_at       TIMESTAMPTZ,
    last_latency_ms       INTEGER,
    config                JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at            TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_data_sources_status CHECK (
        status IN ('sin_verificar','conectado','requiere_configuracion','error')
    )
);

CREATE INDEX IF NOT EXISTS ix_data_sources_status ON data_sources (status);
CREATE INDEX IF NOT EXISTS ix_data_sources_code   ON data_sources (code);

CREATE TABLE IF NOT EXISTS datasets (
    id                SERIAL PRIMARY KEY,
    code              VARCHAR(48)  NOT NULL UNIQUE,
    name              VARCHAR(300) NOT NULL,
    description       TEXT         NOT NULL DEFAULT '',
    source_id         INTEGER      REFERENCES data_sources(id) ON DELETE SET NULL,
    external_id       VARCHAR(400) NOT NULL,
    origin            VARCHAR(40)  NOT NULL DEFAULT 'manual',
    source_type       VARCHAR(20)  NOT NULL DEFAULT 'real',
    institution       VARCHAR(200) NOT NULL DEFAULT '',
    category          VARCHAR(120) NOT NULL DEFAULT '',
    coverage_period   VARCHAR(120) NOT NULL DEFAULT '',
    data_format       VARCHAR(60)  NOT NULL DEFAULT '',
    record_count      INTEGER,
    size_bytes        INTEGER,
    update_date       DATE,
    acquired_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    license           VARCHAR(300) NOT NULL DEFAULT '',
    sha256            VARCHAR(64),
    storage_path      VARCHAR(500) NOT NULL DEFAULT '',
    scope             VARCHAR(60)  NOT NULL DEFAULT '',
    dataset_metadata  JSONB        NOT NULL DEFAULT '{}'::jsonb,
    technical_details JSONB        NOT NULL DEFAULT '{}'::jsonb,
    image_dataset_id  INTEGER      REFERENCES image_datasets(id) ON DELETE SET NULL,
    created_by        INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_dataset_source_external_hash UNIQUE (source_id, external_id, sha256)
);

CREATE INDEX IF NOT EXISTS ix_datasets_code            ON datasets (code);
CREATE INDEX IF NOT EXISTS ix_datasets_source_id       ON datasets (source_id);
CREATE INDEX IF NOT EXISTS ix_datasets_external_id     ON datasets (external_id);
CREATE INDEX IF NOT EXISTS ix_datasets_origin          ON datasets (origin);
CREATE INDEX IF NOT EXISTS ix_datasets_sha256          ON datasets (sha256);
CREATE INDEX IF NOT EXISTS ix_datasets_origin_acquired ON datasets (origin, acquired_at);

CREATE TABLE IF NOT EXISTS dataset_assets (
    id             SERIAL PRIMARY KEY,
    dataset_id     INTEGER      NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    kind           VARCHAR(30)  NOT NULL DEFAULT 'data',
    filename       VARCHAR(255) NOT NULL,
    stored_path    VARCHAR(500) NOT NULL DEFAULT '',
    public_url     VARCHAR(500) NOT NULL DEFAULT '',
    sha256         VARCHAR(64)  NOT NULL,
    size_bytes     INTEGER      NOT NULL DEFAULT 0,
    mime_type      VARCHAR(120) NOT NULL DEFAULT '',
    external_url   VARCHAR(1000) NOT NULL DEFAULT '',
    asset_metadata JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_dataset_assets_dataset_id ON dataset_assets (dataset_id);
CREATE INDEX IF NOT EXISTS ix_dataset_assets_sha256     ON dataset_assets (sha256);
CREATE INDEX IF NOT EXISTS ix_dataset_assets_sha_kind   ON dataset_assets (sha256, kind);

CREATE TABLE IF NOT EXISTS dataset_import_logs (
    id               SERIAL PRIMARY KEY,
    dataset_id       INTEGER      REFERENCES datasets(id) ON DELETE SET NULL,
    source_id        INTEGER      REFERENCES data_sources(id) ON DELETE SET NULL,
    external_id      VARCHAR(400) NOT NULL DEFAULT '',
    action           VARCHAR(40)  NOT NULL DEFAULT 'import',
    status           VARCHAR(24)  NOT NULL DEFAULT 'exitoso',
    records_imported INTEGER      NOT NULL DEFAULT 0,
    records_skipped  INTEGER      NOT NULL DEFAULT 0,
    duplicates       INTEGER      NOT NULL DEFAULT 0,
    detail           TEXT         NOT NULL DEFAULT '',
    request_payload  JSONB        NOT NULL DEFAULT '{}'::jsonb,
    response_summary JSONB        NOT NULL DEFAULT '{}'::jsonb,
    started_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    duration_ms      INTEGER,
    user_id          INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    ip_address       VARCHAR(64),
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT ck_dataset_import_logs_status CHECK (
        status IN ('exitoso','duplicado','parcial','error')
    )
);

CREATE INDEX IF NOT EXISTS ix_dataset_import_logs_dataset_id ON dataset_import_logs (dataset_id);
CREATE INDEX IF NOT EXISTS ix_dataset_import_logs_source_id  ON dataset_import_logs (source_id);

-- ---------------------------------------------------------------------------
-- Clasificación de origen en los datasets de imágenes existentes.
-- Los conjuntos sintéticos se marcan explícitamente para no mezclarlos con
-- datos reales; el resto queda como 'manual' hasta que se demuestre lo contrario.
-- ---------------------------------------------------------------------------
ALTER TABLE image_datasets
    ADD COLUMN IF NOT EXISTS origin VARCHAR(40) NOT NULL DEFAULT 'manual';

UPDATE image_datasets
   SET origin = 'synthetic'
 WHERE source_type = 'sintetico'
   AND origin = 'manual';

CREATE INDEX IF NOT EXISTS ix_image_datasets_origin ON image_datasets (origin);

-- Vista de lectura para separar datos reales de sintéticos/manuales.
CREATE OR REPLACE VIEW v_dataset_origins AS
SELECT d.id,
       d.code,
       d.name,
       d.origin,
       d.source_type,
       ds.code AS source_code,
       d.record_count,
       d.acquired_at,
       (d.origin LIKE 'real:%') AS is_real
  FROM datasets d
  LEFT JOIN data_sources ds ON ds.id = d.source_id;
