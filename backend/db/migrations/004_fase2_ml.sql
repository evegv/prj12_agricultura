-- ===========================================================================
-- SYMOS · Fase 2 · tablas del módulo de entrenamiento (PostgreSQL 16)
-- Migración incremental de la Fase 2: catálogo de modelos, experimentos,
-- configuraciones, trials, folds, métricas, checkpoints, explicaciones y recursos.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 004_fase2_ml.sql
-- ===========================================================================

BEGIN;

-- Tabla: ml_models
CREATE TABLE ml_models (
	id SERIAL NOT NULL, 
	code VARCHAR(60) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	family VARCHAR(60) NOT NULL, 
	description TEXT NOT NULL, 
	params_millions FLOAT NOT NULL, 
	size_mb FLOAT NOT NULL, 
	weights_id VARCHAR(60) NOT NULL, 
	pretrained_available BOOLEAN NOT NULL, 
	advantages TEXT NOT NULL, 
	limitations TEXT NOT NULL, 
	compute_requirements TEXT NOT NULL, 
	gpu_compatible BOOLEAN NOT NULL, 
	recommended_strategy TEXT NOT NULL, 
	default_image_size INTEGER NOT NULL, 
	is_optional BOOLEAN NOT NULL, 
	sort_order INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_ml_models_code ON ml_models (code);

-- Tabla: ml_experiments
CREATE TABLE ml_experiments (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	model_id INTEGER, 
	model_code VARCHAR(60) NOT NULL, 
	task_type VARCHAR(40) NOT NULL, 
	status VARCHAR(40) NOT NULL, 
	stage_detail VARCHAR(200) NOT NULL, 
	progress FLOAT NOT NULL, 
	current_outer_fold INTEGER NOT NULL, 
	current_trial INTEGER NOT NULL, 
	current_epoch INTEGER NOT NULL, 
	total_outer_folds INTEGER NOT NULL, 
	trials_per_fold INTEGER NOT NULL, 
	seed INTEGER NOT NULL, 
	config JSONB NOT NULL, 
	environment JSONB NOT NULL, 
	metrics_agg JSONB NOT NULL, 
	best_params JSONB NOT NULL, 
	error_message TEXT NOT NULL, 
	cancel_requested BOOLEAN NOT NULL, 
	pid INTEGER, 
	log_path VARCHAR(400) NOT NULL, 
	checkpoint_dir VARCHAR(400) NOT NULL, 
	created_by INTEGER, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	duration_s FLOAT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ml_experiment_status CHECK (status IN ('pendiente','preparando_datos','ejecutando_optimizacion','entrenando_modelo','evaluando_fold','completado','cancelado','error')), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(model_id) REFERENCES ml_models (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_ml_experiments_dataset_id ON ml_experiments (dataset_id);
CREATE INDEX ix_ml_experiments_status ON ml_experiments (status);
CREATE INDEX ix_ml_experiments_model_id ON ml_experiments (model_id);
CREATE UNIQUE INDEX ix_ml_experiments_code ON ml_experiments (code);
CREATE INDEX ix_ml_experiments_status_created ON ml_experiments (status, created_at);

-- Tabla: ml_checkpoints
CREATE TABLE ml_checkpoints (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	epoch INTEGER NOT NULL, 
	val_loss FLOAT NOT NULL, 
	val_f1_macro FLOAT NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_checkpoints_experiment_id ON ml_checkpoints (experiment_id);

-- Tabla: ml_cv_configs
CREATE TABLE ml_cv_configs (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_folds INTEGER NOT NULL, 
	inner_folds INTEGER NOT NULL, 
	splitter VARCHAR(60) NOT NULL, 
	grouping_field VARCHAR(60) NOT NULL, 
	seed INTEGER NOT NULL, 
	min_class_samples INTEGER NOT NULL, 
	objective VARCHAR(40) NOT NULL, 
	n_samples INTEGER NOT NULL, 
	n_classes INTEGER NOT NULL, 
	classes JSONB NOT NULL, 
	exclusions JSONB NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ml_cv_outer CHECK (outer_folds >= 2), 
	CONSTRAINT ck_ml_cv_inner CHECK (inner_folds >= 2), 
	UNIQUE (experiment_id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);

-- Tabla: ml_eval_metrics
CREATE TABLE ml_eval_metrics (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	scope VARCHAR(20) NOT NULL, 
	n_samples INTEGER NOT NULL, 
	accuracy FLOAT NOT NULL, 
	precision_macro FLOAT NOT NULL, 
	recall_macro FLOAT NOT NULL, 
	f1_macro FLOAT NOT NULL, 
	f1_weighted FLOAT NOT NULL, 
	balanced_accuracy FLOAT NOT NULL, 
	roc_auc_ovr FLOAT, 
	pr_auc FLOAT, 
	sensitivity FLOAT NOT NULL, 
	specificity FLOAT NOT NULL, 
	metrics JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ml_eval_fold UNIQUE (experiment_id, outer_fold), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_eval_metrics_experiment_id ON ml_eval_metrics (experiment_id);

-- Tabla: ml_explanations
CREATE TABLE ml_explanations (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	image_uid VARCHAR(40) NOT NULL, 
	method VARCHAR(30) NOT NULL, 
	predicted_label VARCHAR(80) NOT NULL, 
	real_label VARCHAR(80) NOT NULL, 
	confidence FLOAT NOT NULL, 
	proba JSONB NOT NULL, 
	original_path VARCHAR(400) NOT NULL, 
	heatmap_path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	top_regions JSONB NOT NULL, 
	interpretation TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ml_explanation UNIQUE (experiment_id, outer_fold, image_uid, method), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_ml_explanations_experiment_id ON ml_explanations (experiment_id);
CREATE INDEX ix_ml_explanations_image_uid ON ml_explanations (image_uid);

-- Tabla: ml_logs
CREATE TABLE ml_logs (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	level VARCHAR(10) NOT NULL, 
	message TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_logs_experiment_id ON ml_logs (experiment_id);

-- Tabla: ml_model_configs
CREATE TABLE ml_model_configs (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	mode VARCHAR(20) NOT NULL, 
	hyperparameters JSONB NOT NULL, 
	transfer_learning JSONB NOT NULL, 
	augmentation JSONB NOT NULL, 
	resources JSONB NOT NULL, 
	loss_function VARCHAR(60) NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_ml_config_mode CHECK (mode IN ('auto','manual')), 
	UNIQUE (experiment_id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);

-- Tabla: ml_outer_folds
CREATE TABLE ml_outer_folds (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	fold_number INTEGER NOT NULL, 
	n_train INTEGER NOT NULL, 
	n_val INTEGER NOT NULL, 
	n_classes INTEGER NOT NULL, 
	best_params JSONB NOT NULL, 
	inner_score FLOAT NOT NULL, 
	inner_std FLOAT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	metrics JSONB NOT NULL, 
	confusion JSONB NOT NULL, 
	per_class JSONB NOT NULL, 
	class_labels JSONB NOT NULL, 
	duration_s FLOAT NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ml_outer_fold UNIQUE (experiment_id, fold_number), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_outer_folds_experiment_id ON ml_outer_folds (experiment_id);

-- Tabla: ml_predictions
CREATE TABLE ml_predictions (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	image_uid VARCHAR(40) NOT NULL, 
	image_id INTEGER, 
	y_true VARCHAR(80) NOT NULL, 
	y_pred VARCHAR(80) NOT NULL, 
	confidence FLOAT NOT NULL, 
	correct BOOLEAN NOT NULL, 
	proba JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ml_prediction UNIQUE (experiment_id, outer_fold, image_uid), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE SET NULL
);
CREATE INDEX ix_ml_predictions_experiment_id ON ml_predictions (experiment_id);
CREATE INDEX ix_ml_predictions_image_uid ON ml_predictions (image_uid);

-- Tabla: ml_resources
CREATE TABLE ml_resources (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	ts TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	cpu_percent FLOAT NOT NULL, 
	ram_mb FLOAT NOT NULL, 
	gpu_percent FLOAT, 
	vram_mb FLOAT, 
	threads INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_resources_experiment_id ON ml_resources (experiment_id);

-- Tabla: ml_train_metrics
CREATE TABLE ml_train_metrics (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	trial_number INTEGER, 
	phase VARCHAR(20) NOT NULL, 
	epoch INTEGER NOT NULL, 
	split VARCHAR(10) NOT NULL, 
	loss FLOAT NOT NULL, 
	accuracy FLOAT NOT NULL, 
	f1_macro FLOAT NOT NULL, 
	lr FLOAT NOT NULL, 
	duration_s FLOAT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_train_metrics_experiment_id ON ml_train_metrics (experiment_id);
CREATE INDEX ix_ml_train_metrics_exp_fold ON ml_train_metrics (experiment_id, outer_fold, phase);

-- Tabla: ml_trials
CREATE TABLE ml_trials (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	trial_number INTEGER NOT NULL, 
	state VARCHAR(20) NOT NULL, 
	params JSONB NOT NULL, 
	value FLOAT, 
	duration_s FLOAT NOT NULL, 
	inner_scores JSONB NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ml_trial UNIQUE (experiment_id, outer_fold, trial_number), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_trials_experiment_fold ON ml_trials (experiment_id, outer_fold);
CREATE INDEX ix_ml_trials_experiment_id ON ml_trials (experiment_id);

-- Tabla: ml_inner_folds
CREATE TABLE ml_inner_folds (
	id SERIAL NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	trial_id INTEGER NOT NULL, 
	outer_fold INTEGER NOT NULL, 
	inner_fold INTEGER NOT NULL, 
	metric FLOAT NOT NULL, 
	accuracy FLOAT NOT NULL, 
	f1_macro FLOAT NOT NULL, 
	loss FLOAT NOT NULL, 
	epochs_run INTEGER NOT NULL, 
	n_train INTEGER NOT NULL, 
	n_val INTEGER NOT NULL, 
	duration_s FLOAT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE, 
	FOREIGN KEY(trial_id) REFERENCES ml_trials (id) ON DELETE CASCADE
);
CREATE INDEX ix_ml_inner_folds_experiment_id ON ml_inner_folds (experiment_id);
CREATE INDEX ix_ml_inner_folds_trial_id ON ml_inner_folds (trial_id);

COMMIT;
