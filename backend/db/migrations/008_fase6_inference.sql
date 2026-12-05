-- ===========================================================================
-- SYMOS · Fase 6 · tablas del módulo de inferencia (PostgreSQL 16)
-- Migración incremental de la Fase 6: modelos y versiones de inferencia, inferencias,
-- predicciones y probabilidades, niveles y criterios de severidad, puntuaciones,
-- incertidumbre, OOD, explicaciones, mapas, máscaras, robustez, validaciones,
-- recomendaciones e historial.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 008_fase6_inference.sql
-- ===========================================================================

BEGIN;

-- Tabla: inf_severity_criteria
CREATE TABLE inf_severity_criteria (
	id SERIAL NOT NULL, 
	code VARCHAR(50) NOT NULL, 
	name VARCHAR(140) NOT NULL, 
	description TEXT NOT NULL, 
	source VARCHAR(200) NOT NULL, 
	variable VARCHAR(80) NOT NULL, 
	unit VARCHAR(60) NOT NULL, 
	rule TEXT NOT NULL, 
	weight FLOAT NOT NULL, 
	thresholds JSONB NOT NULL, 
	justification TEXT NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	evidence_quality VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_criterion_weight CHECK (weight >= 0 AND weight <= 1)
);
CREATE UNIQUE INDEX ix_inf_severity_criteria_code ON inf_severity_criteria (code);

-- Tabla: inf_severity_levels
CREATE TABLE inf_severity_levels (
	id SERIAL NOT NULL, 
	level INTEGER NOT NULL, 
	label VARCHAR(60) NOT NULL, 
	description TEXT NOT NULL, 
	min_score FLOAT NOT NULL, 
	max_score FLOAT NOT NULL, 
	action VARCHAR(200) NOT NULL, 
	priority VARCHAR(40) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_level_range CHECK (level BETWEEN 0 AND 4), 
	UNIQUE (level)
);

-- Tabla: inf_models
CREATE TABLE inf_models (
	id SERIAL NOT NULL, 
	code VARCHAR(48) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	architecture VARCHAR(60) NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	dataset_id INTEGER, 
	status VARCHAR(20) NOT NULL, 
	classes JSONB NOT NULL, 
	metrics JSONB NOT NULL, 
	calibration JSONB NOT NULL, 
	preprocessing JSONB NOT NULL, 
	checkpoint_dir VARCHAR(400) NOT NULL, 
	trained_at TIMESTAMP WITH TIME ZONE, 
	approved_at TIMESTAMP WITH TIME ZONE, 
	approved_by INTEGER, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_model_status CHECK (status IN ('aprobado','experimental','retirado')), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE SET NULL, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_inf_models_experiment_id ON inf_models (experiment_id);
CREATE UNIQUE INDEX ix_inf_models_code ON inf_models (code);

-- Tabla: inf_model_versions
CREATE TABLE inf_model_versions (
	id SERIAL NOT NULL, 
	model_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	checkpoint_path VARCHAR(400) NOT NULL, 
	checkpoint_sha256 VARCHAR(64) NOT NULL, 
	image_size INTEGER NOT NULL, 
	mean JSONB NOT NULL, 
	std JSONB NOT NULL, 
	metrics JSONB NOT NULL, 
	calibration JSONB NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	frozen_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	approved_by INTEGER, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_inf_model_version UNIQUE (model_id, version), 
	FOREIGN KEY(model_id) REFERENCES inf_models (id) ON DELETE CASCADE, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_inf_model_versions_active ON inf_model_versions (model_id, is_active);
CREATE INDEX ix_inf_model_versions_model_id ON inf_model_versions (model_id);

-- Tabla: inf_inferences
CREATE TABLE inf_inferences (
	id SERIAL NOT NULL, 
	code VARCHAR(48) NOT NULL, 
	model_id INTEGER NOT NULL, 
	version_id INTEGER, 
	image_id INTEGER, 
	image_uid VARCHAR(60) NOT NULL, 
	source VARCHAR(30) NOT NULL, 
	original_path VARCHAR(400) NOT NULL, 
	file_sha256 VARCHAR(64) NOT NULL, 
	plot_id INTEGER, 
	producer_id INTEGER, 
	latitude FLOAT, 
	longitude FLOAT, 
	altitude FLOAT, 
	capture_date TIMESTAMP WITH TIME ZONE, 
	sensor VARCHAR(120) NOT NULL, 
	spatial_resolution VARCHAR(80) NOT NULL, 
	crs VARCHAR(40) NOT NULL, 
	area_ha FLOAT, 
	near_sensitive BOOLEAN, 
	sensitive_distance_km FLOAT, 
	extra_metadata JSONB NOT NULL, 
	preprocess JSONB NOT NULL, 
	elapsed_ms INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	error_message TEXT NOT NULL, 
	created_by INTEGER, 
	supersedes_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_inference_status CHECK (status IN ('completado','error')), 
	FOREIGN KEY(model_id) REFERENCES inf_models (id) ON DELETE CASCADE, 
	FOREIGN KEY(version_id) REFERENCES inf_model_versions (id) ON DELETE SET NULL, 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(supersedes_id) REFERENCES inf_inferences (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_inf_inferences_code ON inf_inferences (code);
CREATE INDEX ix_inf_inferences_created ON inf_inferences (created_at);
CREATE INDEX ix_inf_inferences_model_id ON inf_inferences (model_id);

-- Tabla: inf_activation_maps
CREATE TABLE inf_activation_maps (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	kind VARCHAR(30) NOT NULL, 
	layer VARCHAR(120) NOT NULL, 
	heatmap_path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	attention_path VARCHAR(400) NOT NULL, 
	attention_kind VARCHAR(30) NOT NULL, 
	entropy FLOAT NOT NULL, 
	stats JSONB NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);
CREATE INDEX ix_inf_activation_maps_inference_id ON inf_activation_maps (inference_id);

-- Tabla: inf_explanations
CREATE TABLE inf_explanations (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	method VARCHAR(50) NOT NULL, 
	layer VARCHAR(120) NOT NULL, 
	what TEXT NOT NULL, 
	confidence_text TEXT NOT NULL, 
	regions JSONB NOT NULL, 
	regions_text TEXT NOT NULL, 
	evidence_text TEXT NOT NULL, 
	limitations_text TEXT NOT NULL, 
	recommendation_text TEXT NOT NULL, 
	severity_explanation TEXT NOT NULL, 
	model_vs_severity TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_history
CREATE TABLE inf_history (
	id SERIAL NOT NULL, 
	inference_id INTEGER, 
	action VARCHAR(60) NOT NULL, 
	detail TEXT NOT NULL, 
	params JSONB NOT NULL, 
	user_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_inf_history_inference_id ON inf_history (inference_id);

-- Tabla: inf_masks
CREATE TABLE inf_masks (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	area_ratio FLOAT NOT NULL, 
	iou FLOAT, 
	dice FLOAT, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_mask_kind CHECK (kind IN ('atribucion','referencia','prediccion')), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);
CREATE INDEX ix_inf_masks_inference_id ON inf_masks (inference_id);

-- Tabla: inf_ood_results
CREATE TABLE inf_ood_results (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	distance FLOAT NOT NULL, 
	threshold FLOAT NOT NULL, 
	is_ood BOOLEAN NOT NULL, 
	nearest_class VARCHAR(80) NOT NULL, 
	method VARCHAR(60) NOT NULL, 
	reference_size INTEGER NOT NULL, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_predictions
CREATE TABLE inf_predictions (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	predicted_class VARCHAR(80) NOT NULL, 
	predicted_index INTEGER NOT NULL, 
	probability FLOAT NOT NULL, 
	calibrated_probability FLOAT, 
	temperature FLOAT, 
	margin FLOAT NOT NULL, 
	confidence_label VARCHAR(30) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_probabilities
CREATE TABLE inf_probabilities (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	class_name VARCHAR(80) NOT NULL, 
	probability FLOAT NOT NULL, 
	calibrated FLOAT, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_inf_probability UNIQUE (inference_id, class_name), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);
CREATE INDEX ix_inf_probabilities_inference_id ON inf_probabilities (inference_id);

-- Tabla: inf_recommendations
CREATE TABLE inf_recommendations (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	action TEXT NOT NULL, 
	priority VARCHAR(40) NOT NULL, 
	pending JSONB NOT NULL, 
	next_step VARCHAR(200) NOT NULL, 
	disclaimer TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_robustness_tests
CREATE TABLE inf_robustness_tests (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	perturbation VARCHAR(40) NOT NULL, 
	magnitude FLOAT NOT NULL, 
	predicted_class VARCHAR(80) NOT NULL, 
	probability FLOAT NOT NULL, 
	probability_delta FLOAT NOT NULL, 
	class_changed BOOLEAN NOT NULL, 
	severity_level INTEGER, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_inf_robustness UNIQUE (inference_id, perturbation), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);
CREATE INDEX ix_inf_robustness_tests_inference_id ON inf_robustness_tests (inference_id);

-- Tabla: inf_severity_scores
CREATE TABLE inf_severity_scores (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	score FLOAT, 
	level INTEGER, 
	label VARCHAR(60) NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	criteria JSONB NOT NULL, 
	alerts JSONB NOT NULL, 
	missing JSONB NOT NULL, 
	justification TEXT NOT NULL, 
	rules_applied JSONB NOT NULL, 
	config_snapshot JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_severity_status CHECK (status IN ('determinada','no_determinada')), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_uncertainty
CREATE TABLE inf_uncertainty (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	entropy FLOAT NOT NULL, 
	normalized_entropy FLOAT NOT NULL, 
	margin FLOAT NOT NULL, 
	mc_samples INTEGER NOT NULL, 
	mc_std FLOAT, 
	mc_mean_probability FLOAT, 
	conformal_set JSONB NOT NULL, 
	conformal_alpha FLOAT NOT NULL, 
	high_uncertainty BOOLEAN NOT NULL, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (inference_id), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE
);

-- Tabla: inf_validations
CREATE TABLE inf_validations (
	id SERIAL NOT NULL, 
	inference_id INTEGER NOT NULL, 
	state VARCHAR(30) NOT NULL, 
	reviewer_id INTEGER, 
	observations TEXT NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_inf_validation_state CHECK (state IN ('pendiente','confirmado','no_confirmado','requiere_informacion')), 
	FOREIGN KEY(inference_id) REFERENCES inf_inferences (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewer_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_inf_validations_inference_id ON inf_validations (inference_id);

COMMIT;
