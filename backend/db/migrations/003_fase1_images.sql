-- ===========================================================================
-- SYMOS · Fase 1 · tablas image* (PostgreSQL 16)
-- Migración incremental de la Fase 1 (gestión, exploración y validación de
-- datasets de imágenes). Se puede aplicar sobre una base ya existente.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 003_fase1_images.sql
-- ===========================================================================

BEGIN;

-- Tabla: image_datasets
CREATE TABLE image_datasets (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	source VARCHAR(160) NOT NULL, 
	institution VARCHAR(160) NOT NULL, 
	download_date DATE, 
	description TEXT NOT NULL, 
	thematic_category VARCHAR(80) NOT NULL, 
	license TEXT NOT NULL, 
	license_url VARCHAR(250) NOT NULL, 
	version VARCHAR(40) NOT NULL, 
	declared_format VARCHAR(40) NOT NULL, 
	declared_resolution VARCHAR(60) NOT NULL, 
	coverage_period VARCHAR(80) NOT NULL, 
	source_type VARCHAR(20) NOT NULL, 
	notes TEXT NOT NULL, 
	storage_dir VARCHAR(250) NOT NULL, 
	owner_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_image_dataset_source_type CHECK (source_type IN ('real','sintetico','derivado','referencia')), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_image_datasets_code ON image_datasets (code);
CREATE INDEX ix_image_datasets_source ON image_datasets (source);

-- Tabla: image_categories
CREATE TABLE image_categories (
	id SERIAL NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	color VARCHAR(9) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_image_category_code UNIQUE (dataset_id, code), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE
);
CREATE INDEX ix_image_categories_dataset_id ON image_categories (dataset_id);

-- Tabla: image_stat_results
CREATE TABLE image_stat_results (
	id SERIAL NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	kind VARCHAR(40) NOT NULL, 
	payload JSONB NOT NULL, 
	records_count INTEGER NOT NULL, 
	method_notes TEXT NOT NULL, 
	generated_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(generated_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_image_stat_results_dataset_id ON image_stat_results (dataset_id);

-- Tabla: image_validation_runs
CREATE TABLE image_validation_runs (
	id SERIAL NOT NULL, 
	dataset_id INTEGER, 
	scope VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	totals JSONB NOT NULL, 
	report JSONB NOT NULL, 
	findings_count INTEGER NOT NULL, 
	duration_ms INTEGER NOT NULL, 
	started_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITHOUT TIME ZONE, 
	triggered_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(triggered_by) REFERENCES users (id) ON DELETE SET NULL
);

-- Tabla: images
CREATE TABLE images (
	id SERIAL NOT NULL, 
	uid VARCHAR(40) NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	stored_path VARCHAR(400) NOT NULL, 
	thumbnail_path VARCHAR(400) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	format VARCHAR(20) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	is_readable BOOLEAN NOT NULL, 
	is_duplicate BOOLEAN NOT NULL, 
	duplicate_of_id INTEGER, 
	validation_status VARCHAR(20) NOT NULL, 
	visual_metrics JSONB NOT NULL, 
	ingestion_notes TEXT NOT NULL, 
	ingested_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_image_validation_status CHECK (validation_status IN ('pendiente','valido','observado','invalido')), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(duplicate_of_id) REFERENCES images (id) ON DELETE SET NULL, 
	FOREIGN KEY(ingested_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_images_validation_status ON images (validation_status);
CREATE INDEX ix_images_dataset_status ON images (dataset_id, validation_status);
CREATE UNIQUE INDEX ix_images_uid ON images (uid);
CREATE INDEX ix_images_sha256 ON images (sha256);
CREATE INDEX ix_images_dataset_id ON images (dataset_id);

-- Tabla: image_groups
CREATE TABLE image_groups (
	id SERIAL NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	expected_category_id INTEGER, 
	territory VARCHAR(120) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_image_group_code UNIQUE (dataset_id, code), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(expected_category_id) REFERENCES image_categories (id) ON DELETE SET NULL
);
CREATE INDEX ix_image_groups_dataset_id ON image_groups (dataset_id);

-- Tabla: image_history
CREATE TABLE image_history (
	id SERIAL NOT NULL, 
	image_id INTEGER NOT NULL, 
	field VARCHAR(60) NOT NULL, 
	old_value TEXT, 
	new_value TEXT, 
	reason VARCHAR(200) NOT NULL, 
	changed_by INTEGER, 
	changed_at TIMESTAMP WITHOUT TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE CASCADE, 
	FOREIGN KEY(changed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_image_history_image_id ON image_history (image_id);
CREATE INDEX ix_image_history_image_time ON image_history (image_id, changed_at);

-- Tabla: image_metadata
CREATE TABLE image_metadata (
	id SERIAL NOT NULL, 
	image_id INTEGER NOT NULL, 
	category_id INTEGER, 
	group_id INTEGER, 
	subcategory VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	capture_date DATE, 
	source VARCHAR(160) NOT NULL, 
	label VARCHAR(120) NOT NULL, 
	observations TEXT NOT NULL, 
	latitude FLOAT, 
	longitude FLOAT, 
	altitude FLOAT, 
	crs VARCHAR(40) NOT NULL, 
	spatial_resolution FLOAT, 
	satellite_date DATE, 
	platform VARCHAR(80) NOT NULL, 
	territory VARCHAR(120) NOT NULL, 
	completeness FLOAT NOT NULL, 
	missing_fields JSONB NOT NULL, 
	updated_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_image_metadata_latitude CHECK (latitude IS NULL OR (latitude >= -90 AND latitude <= 90)), 
	CONSTRAINT ck_image_metadata_longitude CHECK (longitude IS NULL OR (longitude >= -180 AND longitude <= 180)), 
	UNIQUE (image_id), 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES image_categories (id) ON DELETE SET NULL, 
	FOREIGN KEY(group_id) REFERENCES image_groups (id) ON DELETE SET NULL, 
	FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);

-- Tabla: image_validations
CREATE TABLE image_validations (
	id SERIAL NOT NULL, 
	run_id INTEGER NOT NULL, 
	image_id INTEGER, 
	group_id INTEGER, 
	rule VARCHAR(60) NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	severity VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	detail TEXT NOT NULL, 
	evidence JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(run_id) REFERENCES image_validation_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE CASCADE, 
	FOREIGN KEY(group_id) REFERENCES image_groups (id) ON DELETE SET NULL
);
CREATE INDEX ix_image_validations_run_id ON image_validations (run_id);
CREATE INDEX ix_image_validations_image_id ON image_validations (image_id);

COMMIT;
