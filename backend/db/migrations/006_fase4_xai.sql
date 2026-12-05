-- ===========================================================================
-- SYMOS · Fase 4 · tablas del módulo de explicabilidad (PostgreSQL 16)
-- Migración incremental de la Fase 4: configuraciones de explicación, explicaciones,
-- mapas Grad-CAM++, mapas de atención y sus capas/cabezas, máscaras de referencia,
-- de atribución y de predicción, métricas de calidad, comparaciones, reportes e historial.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 006_fase4_xai.sql
-- ===========================================================================

BEGIN;

-- Tabla: xai_reports
CREATE TABLE xai_reports (
	id SERIAL NOT NULL, 
	scope VARCHAR(20) NOT NULL, 
	target_id INTEGER, 
	target_label VARCHAR(160) NOT NULL, 
	format VARCHAR(10) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sections JSONB NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

-- Tabla: xai_configs
CREATE TABLE xai_configs (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	model_code VARCHAR(60) NOT NULL, 
	method VARCHAR(40) NOT NULL, 
	layer VARCHAR(120) NOT NULL, 
	target_layer_kind VARCHAR(60) NOT NULL, 
	params JSONB NOT NULL, 
	library_versions JSONB NOT NULL, 
	notes TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_xai_config_method CHECK (method IN ('grad_cam_plus_plus','grad_cam','attention_rollout','attention_layer','attention_head')), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_xai_configs_code ON xai_configs (code);
CREATE INDEX ix_xai_configs_experiment_id ON xai_configs (experiment_id);

-- Tabla: xai_reference_masks
CREATE TABLE xai_reference_masks (
	id SERIAL NOT NULL, 
	image_id INTEGER, 
	image_uid VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	source VARCHAR(30) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	file_format VARCHAR(20) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	classes JSONB NOT NULL, 
	is_synthetic BOOLEAN NOT NULL, 
	notes TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_xai_reference_source CHECK (source IN ('importada','ejemplo_sintetico')), 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_xai_reference_masks_image_uid ON xai_reference_masks (image_uid);

-- Tabla: xai_explanations
CREATE TABLE xai_explanations (
	id SERIAL NOT NULL, 
	code VARCHAR(48) NOT NULL, 
	config_id INTEGER, 
	eval_run_id INTEGER, 
	experiment_id INTEGER NOT NULL, 
	model_code VARCHAR(60) NOT NULL, 
	dataset_id INTEGER, 
	image_id INTEGER, 
	image_uid VARCHAR(40) NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	method VARCHAR(40) NOT NULL, 
	method_family VARCHAR(20) NOT NULL, 
	target_class VARCHAR(80) NOT NULL, 
	predicted_class VARCHAR(80) NOT NULL, 
	real_class VARCHAR(80) NOT NULL, 
	confidence FLOAT NOT NULL, 
	proba JSONB NOT NULL, 
	correct BOOLEAN NOT NULL, 
	layer VARCHAR(120) NOT NULL, 
	checkpoint_path VARCHAR(400) NOT NULL, 
	checkpoint_sha256 VARCHAR(64) NOT NULL, 
	original_path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	interpretation TEXT NOT NULL, 
	warnings JSONB NOT NULL, 
	reproducible JSONB NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_xai_explanation_status CHECK (status IN ('completado','error')), 
	FOREIGN KEY(config_id) REFERENCES xai_configs (id) ON DELETE SET NULL, 
	FOREIGN KEY(eval_run_id) REFERENCES eval_runs (id) ON DELETE SET NULL, 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE SET NULL, 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_xai_explanations_code ON xai_explanations (code);
CREATE INDEX ix_xai_explanations_experiment_id ON xai_explanations (experiment_id);
CREATE INDEX ix_xai_explanations_image_uid ON xai_explanations (image_uid);
CREATE INDEX ix_xai_explanations_exp_image ON xai_explanations (experiment_id, image_uid);

-- Tabla: xai_attention_heads
CREATE TABLE xai_attention_heads (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	layer_index INTEGER NOT NULL, 
	head_index INTEGER NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	mean_attention FLOAT NOT NULL, 
	max_attention FLOAT NOT NULL, 
	entropy FLOAT NOT NULL, 
	stats JSONB NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_attention_heads_explanation_id ON xai_attention_heads (explanation_id);

-- Tabla: xai_attention_layers
CREATE TABLE xai_attention_layers (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	layer_index INTEGER NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	mean_attention FLOAT NOT NULL, 
	max_attention FLOAT NOT NULL, 
	entropy FLOAT NOT NULL, 
	stats JSONB NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_attention_layers_explanation_id ON xai_attention_layers (explanation_id);

-- Tabla: xai_attention_maps
CREATE TABLE xai_attention_maps (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	kind VARCHAR(30) NOT NULL, 
	layer_index INTEGER, 
	head_index INTEGER, 
	path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	stats JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_xai_attention_kind CHECK (kind IN ('vit_rollout','vit_layer','vit_head','se_channel')), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_attention_maps_explanation_id ON xai_attention_maps (explanation_id);

-- Tabla: xai_attribution_masks
CREATE TABLE xai_attribution_masks (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	threshold_method VARCHAR(20) NOT NULL, 
	threshold FLOAT NOT NULL, 
	smoothing_sigma FLOAT NOT NULL, 
	min_area INTEGER NOT NULL, 
	morphology VARCHAR(40) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	area_ratio FLOAT NOT NULL, 
	components INTEGER NOT NULL, 
	params JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_attribution_masks_explanation_id ON xai_attribution_masks (explanation_id);

-- Tabla: xai_comparisons
CREATE TABLE xai_comparisons (
	id SERIAL NOT NULL, 
	image_uid VARCHAR(40) NOT NULL, 
	target_class VARCHAR(80) NOT NULL, 
	explanation_a INTEGER, 
	explanation_b INTEGER, 
	experiment_a INTEGER, 
	experiment_b INTEGER, 
	pearson FLOAT, 
	ssim FLOAT, 
	iou FLOAT, 
	cosine FLOAT, 
	common_ratio FLOAT, 
	divergent_ratio FLOAT, 
	comparison_path VARCHAR(400) NOT NULL, 
	interpretation TEXT NOT NULL, 
	warnings JSONB NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_a) REFERENCES xai_explanations (id) ON DELETE SET NULL, 
	FOREIGN KEY(explanation_b) REFERENCES xai_explanations (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_xai_comparisons_image_uid ON xai_comparisons (image_uid);

-- Tabla: xai_gradcam_maps
CREATE TABLE xai_gradcam_maps (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	algorithm VARCHAR(30) NOT NULL, 
	layer VARCHAR(120) NOT NULL, 
	target_class VARCHAR(80) NOT NULL, 
	heatmap_path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	highlighted_path VARCHAR(400) NOT NULL, 
	width INTEGER NOT NULL, 
	height INTEGER NOT NULL, 
	min_value FLOAT NOT NULL, 
	max_value FLOAT NOT NULL, 
	mean_value FLOAT NOT NULL, 
	entropy FLOAT NOT NULL, 
	params JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_gradcam_maps_explanation_id ON xai_gradcam_maps (explanation_id);

-- Tabla: xai_history
CREATE TABLE xai_history (
	id SERIAL NOT NULL, 
	explanation_id INTEGER, 
	action VARCHAR(60) NOT NULL, 
	detail TEXT NOT NULL, 
	params JSONB NOT NULL, 
	user_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_xai_history_explanation_id ON xai_history (explanation_id);

-- Tabla: xai_prediction_masks
CREATE TABLE xai_prediction_masks (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	model_code VARCHAR(60) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	available BOOLEAN NOT NULL, 
	note TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);
CREATE INDEX ix_xai_prediction_masks_explanation_id ON xai_prediction_masks (explanation_id);

-- Tabla: xai_quality_metrics
CREATE TABLE xai_quality_metrics (
	id SERIAL NOT NULL, 
	explanation_id INTEGER NOT NULL, 
	faithfulness FLOAT, 
	deletion_auc FLOAT, 
	insertion_auc FLOAT, 
	deletion_curve JSONB NOT NULL, 
	insertion_curve JSONB NOT NULL, 
	stability FLOAT, 
	stability_std FLOAT, 
	sparsity FLOAT, 
	localization_iou FLOAT, 
	localization_dice FLOAT, 
	localization_precision FLOAT, 
	localization_recall FLOAT, 
	localization_status VARCHAR(40) NOT NULL, 
	notes TEXT NOT NULL, 
	computed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (explanation_id), 
	FOREIGN KEY(explanation_id) REFERENCES xai_explanations (id) ON DELETE CASCADE
);

COMMIT;
