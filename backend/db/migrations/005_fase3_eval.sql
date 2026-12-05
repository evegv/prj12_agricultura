-- ===========================================================================
-- SYMOS · Fase 3 · tablas del módulo de evaluación (PostgreSQL 16)
-- Migración incremental de la Fase 3: evaluaciones, modelos evaluados, predicciones
-- congeladas, métricas, clases, matrices, curvas, pruebas, comparaciones, intervalos,
-- explicaciones, modelos seleccionados y reportes.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 005_fase3_eval.sql
-- ===========================================================================

BEGIN;

-- Tabla: eval_runs
CREATE TABLE eval_runs (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	dataset_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	config JSONB NOT NULL, 
	classes JSONB NOT NULL, 
	experiments_count INTEGER NOT NULL, 
	predictions_count INTEGER NOT NULL, 
	error_message TEXT NOT NULL, 
	created_by INTEGER, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_eval_run_status CHECK (status IN ('en_proceso','completado','error')), 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_eval_runs_code ON eval_runs (code);
CREATE INDEX ix_eval_runs_dataset_id ON eval_runs (dataset_id);

-- Tabla: eval_class_metrics
CREATE TABLE eval_class_metrics (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	fold INTEGER, 
	class_name VARCHAR(80) NOT NULL, 
	precision FLOAT NOT NULL, 
	recall FLOAT NOT NULL, 
	f1 FLOAT NOT NULL, 
	support INTEGER NOT NULL, 
	specificity FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_class_metric UNIQUE (eval_id, experiment_id, scope, fold, class_name), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_class_metrics_eval_id ON eval_class_metrics (eval_id);

-- Tabla: eval_confidence_intervals
CREATE TABLE eval_confidence_intervals (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	metric VARCHAR(40) NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	mean FLOAT NOT NULL, 
	lower FLOAT NOT NULL, 
	upper FLOAT NOT NULL, 
	method VARCHAR(60) NOT NULL, 
	n INTEGER NOT NULL, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_confidence_intervals_eval_id ON eval_confidence_intervals (eval_id);

-- Tabla: eval_confusion_matrices
CREATE TABLE eval_confusion_matrices (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	fold INTEGER, 
	labels JSONB NOT NULL, 
	matrix JSONB NOT NULL, 
	normalized JSONB NOT NULL, 
	totals JSONB NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_confusion UNIQUE (eval_id, experiment_id, scope, fold), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_confusion_matrices_eval_id ON eval_confusion_matrices (eval_id);

-- Tabla: eval_metrics
CREATE TABLE eval_metrics (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	fold INTEGER, 
	n INTEGER NOT NULL, 
	accuracy FLOAT NOT NULL, 
	precision_macro FLOAT NOT NULL, 
	recall_macro FLOAT NOT NULL, 
	f1_macro FLOAT NOT NULL, 
	f1_weighted FLOAT NOT NULL, 
	balanced_accuracy FLOAT NOT NULL, 
	roc_auc_ovr FLOAT, 
	pr_auc FLOAT, 
	specificity FLOAT NOT NULL, 
	kappa FLOAT, 
	mcc FLOAT, 
	log_loss FLOAT, 
	brier FLOAT, 
	metrics JSONB NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_metric UNIQUE (eval_id, experiment_id, scope, fold), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_metrics_eval_id ON eval_metrics (eval_id);
CREATE INDEX ix_eval_metrics_experiment_id ON eval_metrics (experiment_id);

-- Tabla: eval_model_comparisons
CREATE TABLE eval_model_comparisons (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	model_a INTEGER NOT NULL, 
	model_b INTEGER NOT NULL, 
	metric VARCHAR(40) NOT NULL, 
	mean_a FLOAT NOT NULL, 
	mean_b FLOAT NOT NULL, 
	delta FLOAT NOT NULL, 
	ci_low FLOAT, 
	ci_high FLOAT, 
	p_value FLOAT, 
	p_adjusted FLOAT, 
	both_correct INTEGER NOT NULL, 
	a_only INTEGER NOT NULL, 
	b_only INTEGER NOT NULL, 
	both_wrong INTEGER NOT NULL, 
	mcnemar_p FLOAT, 
	winner VARCHAR(60) NOT NULL, 
	verdict VARCHAR(40) NOT NULL, 
	notes TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_model_comparisons_eval_id ON eval_model_comparisons (eval_id);

-- Tabla: eval_models
CREATE TABLE eval_models (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	model_code VARCHAR(60) NOT NULL, 
	label VARCHAR(160) NOT NULL, 
	n_params INTEGER NOT NULL, 
	checkpoint_size_mb FLOAT NOT NULL, 
	inference_ms FLOAT NOT NULL, 
	folds INTEGER NOT NULL, 
	predictions INTEGER NOT NULL, 
	integrity JSONB NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_model_experiment UNIQUE (eval_id, experiment_id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_models_eval_id ON eval_models (eval_id);
CREATE INDEX ix_eval_models_experiment_id ON eval_models (experiment_id);

-- Tabla: eval_pr_curves
CREATE TABLE eval_pr_curves (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	fold INTEGER, 
	class_name VARCHAR(80) NOT NULL, 
	recall JSONB NOT NULL, 
	precision JSONB NOT NULL, 
	ap FLOAT NOT NULL, 
	baseline FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_pr_curves_eval_id ON eval_pr_curves (eval_id);
CREATE INDEX ix_eval_pr_eval_model_scope ON eval_pr_curves (eval_id, experiment_id, scope);

-- Tabla: eval_predictions
CREATE TABLE eval_predictions (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	image_uid VARCHAR(40) NOT NULL, 
	image_id INTEGER, 
	fold INTEGER NOT NULL, 
	y_true VARCHAR(80) NOT NULL, 
	y_pred VARCHAR(80) NOT NULL, 
	correct BOOLEAN NOT NULL, 
	confidence FLOAT NOT NULL, 
	proba JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_prediction UNIQUE (eval_id, experiment_id, image_uid), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(image_id) REFERENCES images (id) ON DELETE SET NULL
);
CREATE INDEX ix_eval_predictions_eval_id ON eval_predictions (eval_id);
CREATE INDEX ix_eval_predictions_experiment_id ON eval_predictions (experiment_id);
CREATE INDEX ix_eval_predictions_eval_model ON eval_predictions (eval_id, experiment_id);
CREATE INDEX ix_eval_predictions_image_uid ON eval_predictions (image_uid);

-- Tabla: eval_reports
CREATE TABLE eval_reports (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	format VARCHAR(10) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sections JSONB NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_eval_reports_eval_id ON eval_reports (eval_id);

-- Tabla: eval_roc_curves
CREATE TABLE eval_roc_curves (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	scope VARCHAR(10) NOT NULL, 
	fold INTEGER, 
	class_name VARCHAR(80) NOT NULL, 
	fpr JSONB NOT NULL, 
	tpr JSONB NOT NULL, 
	thresholds JSONB NOT NULL, 
	auc FLOAT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_roc_curves_eval_id ON eval_roc_curves (eval_id);
CREATE INDEX ix_eval_roc_eval_model_scope ON eval_roc_curves (eval_id, experiment_id, scope);

-- Tabla: eval_selected_models
CREATE TABLE eval_selected_models (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	rank INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	weights JSONB NOT NULL, 
	criteria JSONB NOT NULL, 
	recommended BOOLEAN NOT NULL, 
	justification TEXT NOT NULL, 
	conditions TEXT NOT NULL, 
	statistical_evidence TEXT NOT NULL, 
	selected_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_selected_model UNIQUE (eval_id, experiment_id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(selected_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_eval_selected_models_eval_id ON eval_selected_models (eval_id);

-- Tabla: eval_stat_tests
CREATE TABLE eval_stat_tests (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	test_name VARCHAR(60) NOT NULL, 
	metric VARCHAR(40) NOT NULL, 
	model_a INTEGER, 
	model_b INTEGER, 
	statistic FLOAT, 
	statistic_name VARCHAR(40) NOT NULL, 
	df FLOAT, 
	p_value FLOAT, 
	p_adjusted FLOAT, 
	alpha FLOAT NOT NULL, 
	decision VARCHAR(40) NOT NULL, 
	effect_size FLOAT, 
	effect_name VARCHAR(60) NOT NULL, 
	details JSONB NOT NULL, 
	interpretation TEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE
);
CREATE INDEX ix_eval_stat_tests_eval_id ON eval_stat_tests (eval_id);

-- Tabla: eval_xai
CREATE TABLE eval_xai (
	id SERIAL NOT NULL, 
	eval_id INTEGER NOT NULL, 
	experiment_id INTEGER NOT NULL, 
	image_uid VARCHAR(40) NOT NULL, 
	fold INTEGER NOT NULL, 
	method VARCHAR(30) NOT NULL, 
	predicted_label VARCHAR(80) NOT NULL, 
	real_label VARCHAR(80) NOT NULL, 
	confidence FLOAT NOT NULL, 
	proba JSONB NOT NULL, 
	original_path VARCHAR(400) NOT NULL, 
	heatmap_path VARCHAR(400) NOT NULL, 
	overlay_path VARCHAR(400) NOT NULL, 
	regions JSONB NOT NULL, 
	interpretation TEXT NOT NULL, 
	warnings JSONB NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_eval_xai UNIQUE (eval_id, experiment_id, image_uid, method), 
	FOREIGN KEY(eval_id) REFERENCES eval_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_eval_xai_image_uid ON eval_xai (image_uid);
CREATE INDEX ix_eval_xai_eval_id ON eval_xai (eval_id);

COMMIT;
