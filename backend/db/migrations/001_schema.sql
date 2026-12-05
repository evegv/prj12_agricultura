-- ===========================================================================
-- SYMOS · Esquema relacional inicial (PostgreSQL 16)
-- Generado automáticamente desde app/models.py con SQLAlchemy.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 001_schema.sql
-- ===========================================================================

BEGIN;

-- Tabla: forest_loss_records
CREATE TABLE forest_loss_records (
	id SERIAL NOT NULL, 
	department VARCHAR(80) NOT NULL, 
	province VARCHAR(80) NOT NULL, 
	district VARCHAR(80) NOT NULL, 
	year INTEGER NOT NULL, 
	loss_ha FLOAT NOT NULL, 
	forest_cover_ha FLOAT, 
	source VARCHAR(200) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_loss_scope_year UNIQUE (department, province, district, year)
);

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

-- Tabla: model_registry
CREATE TABLE model_registry (
	id SERIAL NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	version VARCHAR(40) NOT NULL, 
	algorithm VARCHAR(80) NOT NULL, 
	family VARCHAR(40) NOT NULL, 
	target VARCHAR(60) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	trained_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	metrics JSONB NOT NULL, 
	hyperparams JSONB NOT NULL, 
	features JSONB NOT NULL, 
	dataset_info JSONB NOT NULL, 
	artifact_path VARCHAR(300), 
	notes TEXT, 
	PRIMARY KEY (id)
);

-- Tabla: opt_objectives
CREATE TABLE opt_objectives (
	id SERIAL NOT NULL, 
	code VARCHAR(50) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	kind VARCHAR(30) NOT NULL, 
	metric VARCHAR(40) NOT NULL, 
	requires_gpu BOOLEAN NOT NULL, 
	supports_pruning BOOLEAN NOT NULL, 
	default_params JSONB NOT NULL, 
	notes TEXT NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_opt_objective_kind CHECK (kind IN ('transfer_learning','sklearn_proxy'))
);
CREATE UNIQUE INDEX ix_opt_objectives_code ON opt_objectives (code);

-- Tabla: permissions
CREATE TABLE permissions (
	id SERIAL NOT NULL, 
	code VARCHAR(80) NOT NULL, 
	module VARCHAR(60) NOT NULL, 
	description VARCHAR(200) NOT NULL, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_permissions_code ON permissions (code);

-- Tabla: protected_areas
CREATE TABLE protected_areas (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	category VARCHAR(80) NOT NULL, 
	department VARCHAR(80) NOT NULL, 
	latitude NUMERIC(10, 6) NOT NULL, 
	longitude NUMERIC(10, 6) NOT NULL, 
	radius_km FLOAT NOT NULL, 
	source VARCHAR(200) NOT NULL, 
	PRIMARY KEY (id)
);

-- Tabla: roles
CREATE TABLE roles (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	description VARCHAR(250) NOT NULL, 
	is_system BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
);

-- Tabla: role_permissions
CREATE TABLE role_permissions (
	role_id INTEGER NOT NULL, 
	permission_id INTEGER NOT NULL, 
	PRIMARY KEY (role_id, permission_id), 
	FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE, 
	FOREIGN KEY(permission_id) REFERENCES permissions (id) ON DELETE CASCADE
);

-- Tabla: users
CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(160) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	hashed_password VARCHAR(255) NOT NULL, 
	role_id INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	must_change_password BOOLEAN NOT NULL, 
	failed_attempts INTEGER NOT NULL, 
	locked_until TIMESTAMP WITH TIME ZONE, 
	last_login_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX ix_users_email ON users (email);

-- Tabla: audit_logs
CREATE TABLE audit_logs (
	id SERIAL NOT NULL, 
	occurred_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	user_id INTEGER, 
	user_email VARCHAR(160), 
	module VARCHAR(60) NOT NULL, 
	action VARCHAR(160) NOT NULL, 
	operation_type VARCHAR(30) NOT NULL, 
	entity VARCHAR(60), 
	entity_id VARCHAR(60), 
	ip_address VARCHAR(60), 
	user_agent VARCHAR(250), 
	result VARCHAR(20) NOT NULL, 
	detail TEXT, 
	prev_hash VARCHAR(64), 
	record_hash VARCHAR(64) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_audit_when ON audit_logs (occurred_at);

-- Tabla: dataset_sources
CREATE TABLE dataset_sources (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	provider VARCHAR(160) NOT NULL, 
	source_type VARCHAR(24) NOT NULL, 
	license VARCHAR(200) NOT NULL, 
	license_url VARCHAR(300), 
	access_url VARCHAR(300), 
	download_date DATE, 
	coverage_period VARCHAR(80), 
	variables JSONB NOT NULL, 
	records_count INTEGER, 
	quality_status VARCHAR(24) NOT NULL, 
	quality_notes TEXT, 
	update_frequency VARCHAR(80), 
	used_by_modules JSONB NOT NULL, 
	is_incorporated BOOLEAN NOT NULL, 
	owner_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_dataset_sources_code ON dataset_sources (code);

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
CREATE INDEX ix_image_datasets_source ON image_datasets (source);
CREATE UNIQUE INDEX ix_image_datasets_code ON image_datasets (code);

-- Tabla: producers
CREATE TABLE producers (
	id SERIAL NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	doc_type VARCHAR(20) NOT NULL, 
	doc_number VARCHAR(24) NOT NULL, 
	phone VARCHAR(30), 
	email VARCHAR(160), 
	organization VARCHAR(160), 
	activity VARCHAR(80) NOT NULL, 
	address VARCHAR(200), 
	department VARCHAR(80) NOT NULL, 
	province VARCHAR(80) NOT NULL, 
	district VARCHAR(80) NOT NULL, 
	latitude NUMERIC(10, 6), 
	longitude NUMERIC(10, 6), 
	total_area_ha NUMERIC(12, 2) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_producer_doc UNIQUE (doc_number), 
	CONSTRAINT ck_producer_area CHECK (total_area_ha >= 0), 
	UNIQUE (code), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_producers_location ON producers (department, province, district);

-- Tabla: reports
CREATE TABLE reports (
	id SERIAL NOT NULL, 
	kind VARCHAR(60) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	fmt VARCHAR(10) NOT NULL, 
	params JSONB NOT NULL, 
	file_path VARCHAR(300), 
	generated_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(generated_by) REFERENCES users (id) ON DELETE SET NULL
);

-- Tabla: rpt_templates
CREATE TABLE rpt_templates (
	id SERIAL NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	report_type VARCHAR(20) NOT NULL, 
	description TEXT NOT NULL, 
	sections JSONB NOT NULL, 
	default_config JSONB NOT NULL, 
	is_system BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rpt_template_type CHECK (report_type IN ('tecnico','estadistico','cientifico','evaluacion','explicabilidad','ejecutivo')), 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_rpt_templates_code ON rpt_templates (code);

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
CREATE INDEX ix_eval_runs_dataset_id ON eval_runs (dataset_id);
CREATE UNIQUE INDEX ix_eval_runs_code ON eval_runs (code);

-- Tabla: farm_units
CREATE TABLE farm_units (
	id SERIAL NOT NULL, 
	producer_id INTEGER NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	department VARCHAR(80) NOT NULL, 
	province VARCHAR(80) NOT NULL, 
	district VARCHAR(80) NOT NULL, 
	latitude NUMERIC(10, 6) NOT NULL, 
	longitude NUMERIC(10, 6) NOT NULL, 
	total_area_ha NUMERIC(12, 2) NOT NULL, 
	tenure_type VARCHAR(40) NOT NULL, 
	altitude_m NUMERIC(8, 1), 
	status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_farmunit_producer_code UNIQUE (producer_id, code), 
	FOREIGN KEY(producer_id) REFERENCES producers (id) ON DELETE CASCADE
);
CREATE INDEX ix_farm_units_producer_id ON farm_units (producer_id);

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
CREATE INDEX ix_images_dataset_status ON images (dataset_id, validation_status);
CREATE INDEX ix_images_dataset_id ON images (dataset_id);
CREATE INDEX ix_images_validation_status ON images (validation_status);
CREATE INDEX ix_images_sha256 ON images (sha256);
CREATE UNIQUE INDEX ix_images_uid ON images (uid);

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

-- Tabla: rpt_configs
CREATE TABLE rpt_configs (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	template_id INTEGER, 
	phases JSONB NOT NULL, 
	experiment_ids JSONB NOT NULL, 
	dataset_ids JSONB NOT NULL, 
	evaluation_run_ids JSONB NOT NULL, 
	metrics JSONB NOT NULL, 
	categories JSONB NOT NULL, 
	period_start TIMESTAMP WITH TIME ZONE, 
	period_end TIMESTAMP WITH TIME ZONE, 
	figure_dpi INTEGER NOT NULL, 
	figure_formats JSONB NOT NULL, 
	page_orientation VARCHAR(20) NOT NULL, 
	font_family VARCHAR(80) NOT NULL, 
	font_size INTEGER NOT NULL, 
	margins_mm FLOAT NOT NULL, 
	style VARCHAR(30) NOT NULL, 
	include_xai BOOLEAN NOT NULL, 
	include_raw_data BOOLEAN NOT NULL, 
	logo_path VARCHAR(400) NOT NULL, 
	author VARCHAR(160) NOT NULL, 
	institution VARCHAR(160) NOT NULL, 
	extra JSONB NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rpt_config_dpi CHECK (figure_dpi BETWEEN 72 AND 1200), 
	FOREIGN KEY(template_id) REFERENCES rpt_templates (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);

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
CREATE INDEX ix_eval_pr_eval_model_scope ON eval_pr_curves (eval_id, experiment_id, scope);
CREATE INDEX ix_eval_pr_curves_eval_id ON eval_pr_curves (eval_id);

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
CREATE INDEX ix_eval_predictions_eval_model ON eval_predictions (eval_id, experiment_id);
CREATE INDEX ix_eval_predictions_image_uid ON eval_predictions (image_uid);
CREATE INDEX ix_eval_predictions_eval_id ON eval_predictions (eval_id);
CREATE INDEX ix_eval_predictions_experiment_id ON eval_predictions (experiment_id);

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
CREATE INDEX ix_image_history_image_time ON image_history (image_id, changed_at);
CREATE INDEX ix_image_history_image_id ON image_history (image_id);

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
CREATE UNIQUE INDEX ix_inf_models_code ON inf_models (code);
CREATE INDEX ix_inf_models_experiment_id ON inf_models (experiment_id);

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
CREATE INDEX ix_ml_train_metrics_exp_fold ON ml_train_metrics (experiment_id, outer_fold, phase);
CREATE INDEX ix_ml_train_metrics_experiment_id ON ml_train_metrics (experiment_id);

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
CREATE INDEX ix_ml_trials_experiment_id ON ml_trials (experiment_id);
CREATE INDEX ix_ml_trials_experiment_fold ON ml_trials (experiment_id, outer_fold);

-- Tabla: opt_studies
CREATE TABLE opt_studies (
	id SERIAL NOT NULL, 
	code VARCHAR(48) NOT NULL, 
	name VARCHAR(180) NOT NULL, 
	description TEXT NOT NULL, 
	objective_id INTEGER, 
	objective_code VARCHAR(50) NOT NULL, 
	model_code VARCHAR(60) NOT NULL, 
	dataset_id INTEGER, 
	experiment_id INTEGER, 
	metric VARCHAR(40) NOT NULL, 
	direction VARCHAR(10) NOT NULL, 
	secondary_metrics JSONB NOT NULL, 
	max_trials INTEGER NOT NULL, 
	timeout_s INTEGER, 
	seed INTEGER NOT NULL, 
	sampler VARCHAR(20) NOT NULL, 
	sampler_params JSONB NOT NULL, 
	pruner VARCHAR(24) NOT NULL, 
	pruner_params JSONB NOT NULL, 
	validation JSONB NOT NULL, 
	search_space JSONB NOT NULL, 
	optuna_name VARCHAR(120) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	progress FLOAT NOT NULL, 
	trials_planned INTEGER NOT NULL, 
	trials_done INTEGER NOT NULL, 
	trials_running INTEGER NOT NULL, 
	trials_failed INTEGER NOT NULL, 
	trials_pruned INTEGER NOT NULL, 
	best_trial INTEGER, 
	best_value FLOAT, 
	elapsed_s FLOAT NOT NULL, 
	stop_requested BOOLEAN NOT NULL, 
	created_by INTEGER, 
	started_at TIMESTAMP WITH TIME ZONE, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	error_message TEXT NOT NULL, 
	environment JSONB NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_opt_study_direction CHECK (direction IN ('maximize','minimize')), 
	CONSTRAINT ck_opt_study_status CHECK (status IN ('borrador','en_cola','ejecutando','pausado','detenido','completado','error')), 
	CONSTRAINT ck_opt_study_sampler CHECK (sampler IN ('tpe','random','cmaes','grid')), 
	FOREIGN KEY(objective_id) REFERENCES opt_objectives (id) ON DELETE SET NULL, 
	FOREIGN KEY(dataset_id) REFERENCES image_datasets (id) ON DELETE SET NULL, 
	FOREIGN KEY(experiment_id) REFERENCES ml_experiments (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_opt_studies_code ON opt_studies (code);
CREATE INDEX ix_opt_studies_status ON opt_studies (status);

-- Tabla: plots
CREATE TABLE plots (
	id SERIAL NOT NULL, 
	farm_unit_id INTEGER NOT NULL, 
	code VARCHAR(32) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	crop VARCHAR(80) NOT NULL, 
	variety VARCHAR(80), 
	area_ha NUMERIC(10, 2) NOT NULL, 
	establishment_date DATE, 
	latitude NUMERIC(10, 6) NOT NULL, 
	longitude NUMERIC(10, 6) NOT NULL, 
	geometry_wkt TEXT, 
	status VARCHAR(20) NOT NULL, 
	verification_status VARCHAR(20) NOT NULL, 
	traceability_status VARCHAR(20) NOT NULL, 
	qr_token VARCHAR(64) NOT NULL, 
	harvest_year INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_plot_code UNIQUE (code), 
	CONSTRAINT ck_plot_area_positive CHECK (area_ha > 0), 
	FOREIGN KEY(farm_unit_id) REFERENCES farm_units (id) ON DELETE CASCADE, 
	UNIQUE (qr_token)
);
CREATE INDEX ix_plots_geo ON plots (latitude, longitude);
CREATE INDEX ix_plots_farm_unit_id ON plots (farm_unit_id);

-- Tabla: rpt_reports
CREATE TABLE rpt_reports (
	id SERIAL NOT NULL, 
	code VARCHAR(48) NOT NULL, 
	title VARCHAR(240) NOT NULL, 
	report_type VARCHAR(20) NOT NULL, 
	template_id INTEGER, 
	config_id INTEGER, 
	status VARCHAR(20) NOT NULL, 
	version INTEGER NOT NULL, 
	parent_id INTEGER, 
	phases JSONB NOT NULL, 
	experiments JSONB NOT NULL, 
	models JSONB NOT NULL, 
	dataset_versions JSONB NOT NULL, 
	evaluation_runs JSONB NOT NULL, 
	integrity JSONB NOT NULL, 
	summary TEXT NOT NULL, 
	output_dir VARCHAR(400) NOT NULL, 
	tables_count INTEGER NOT NULL, 
	figures_count INTEGER NOT NULL, 
	interpretations_count INTEGER NOT NULL, 
	created_by INTEGER, 
	approved_by INTEGER, 
	generated_at TIMESTAMP WITH TIME ZONE, 
	approved_at TIMESTAMP WITH TIME ZONE, 
	error_message TEXT NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rpt_report_type CHECK (report_type IN ('tecnico','estadistico','cientifico','evaluacion','explicabilidad','ejecutivo')), 
	CONSTRAINT ck_rpt_report_status CHECK (status IN ('borrador','generando','revision','aprobado','error')), 
	FOREIGN KEY(template_id) REFERENCES rpt_templates (id) ON DELETE SET NULL, 
	FOREIGN KEY(config_id) REFERENCES rpt_configs (id) ON DELETE SET NULL, 
	FOREIGN KEY(parent_id) REFERENCES rpt_reports (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
	FOREIGN KEY(approved_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX ix_rpt_reports_code ON rpt_reports (code);
CREATE INDEX ix_rpt_reports_type_status ON rpt_reports (report_type, status);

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

-- Tabla: alerts
CREATE TABLE alerts (
	id SERIAL NOT NULL, 
	plot_id INTEGER, 
	alert_type VARCHAR(40) NOT NULL, 
	severity VARCHAR(20) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT NOT NULL, 
	evidence JSONB NOT NULL, 
	model_name VARCHAR(80), 
	score FLOAT, 
	status VARCHAR(24) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	resolved_at TIMESTAMP WITH TIME ZONE, 
	resolved_by INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plot_id) REFERENCES plots (id) ON DELETE CASCADE, 
	FOREIGN KEY(resolved_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_alerts_plot_id ON alerts (plot_id);

-- Tabla: chain_events
CREATE TABLE chain_events (
	id SERIAL NOT NULL, 
	plot_id INTEGER NOT NULL, 
	event_type VARCHAR(40) NOT NULL, 
	event_date DATE NOT NULL, 
	responsible VARCHAR(160) NOT NULL, 
	location_name VARCHAR(160), 
	latitude NUMERIC(10, 6), 
	longitude NUMERIC(10, 6), 
	description TEXT, 
	quantity_kg NUMERIC(12, 2), 
	counterpart VARCHAR(160), 
	document_ref VARCHAR(120), 
	is_verified BOOLEAN NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_event_plot_type_date UNIQUE (plot_id, event_type, event_date), 
	FOREIGN KEY(plot_id) REFERENCES plots (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_chain_events_plot_id ON chain_events (plot_id);
CREATE INDEX ix_events_plot_date ON chain_events (plot_id, event_date);

-- Tabla: documents
CREATE TABLE documents (
	id SERIAL NOT NULL, 
	plot_id INTEGER, 
	producer_id INTEGER, 
	doc_type VARCHAR(60) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	file_path VARCHAR(300), 
	file_sha256 VARCHAR(64), 
	issued_date DATE, 
	expiry_date DATE, 
	status VARCHAR(20) NOT NULL, 
	version INTEGER NOT NULL, 
	notes TEXT, 
	uploaded_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plot_id) REFERENCES plots (id) ON DELETE CASCADE, 
	FOREIGN KEY(producer_id) REFERENCES producers (id) ON DELETE CASCADE, 
	FOREIGN KEY(uploaded_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_documents_producer_id ON documents (producer_id);
CREATE INDEX ix_documents_plot_id ON documents (plot_id);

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
CREATE INDEX ix_image_validations_image_id ON image_validations (image_id);
CREATE INDEX ix_image_validations_run_id ON image_validations (run_id);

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
CREATE INDEX ix_inf_model_versions_model_id ON inf_model_versions (model_id);
CREATE INDEX ix_inf_model_versions_active ON inf_model_versions (model_id, is_active);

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
CREATE INDEX ix_ml_inner_folds_trial_id ON ml_inner_folds (trial_id);
CREATE INDEX ix_ml_inner_folds_experiment_id ON ml_inner_folds (experiment_id);

-- Tabla: opt_exports
CREATE TABLE opt_exports (
	id SERIAL NOT NULL, 
	study_id INTEGER NOT NULL, 
	format VARCHAR(10) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_opt_export_format CHECK (format IN ('csv','xlsx','json','png','svg','pdf')), 
	FOREIGN KEY(study_id) REFERENCES opt_studies (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_opt_exports_study_id ON opt_exports (study_id);

-- Tabla: opt_logs
CREATE TABLE opt_logs (
	id SERIAL NOT NULL, 
	study_id INTEGER, 
	level VARCHAR(10) NOT NULL, 
	message TEXT NOT NULL, 
	context JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(study_id) REFERENCES opt_studies (id) ON DELETE CASCADE
);
CREATE INDEX ix_opt_logs_study_id ON opt_logs (study_id);
CREATE INDEX ix_opt_logs_study_created ON opt_logs (study_id, created_at);

-- Tabla: opt_runs
CREATE TABLE opt_runs (
	id SERIAL NOT NULL, 
	study_id INTEGER NOT NULL, 
	run_number INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	trials_target INTEGER NOT NULL, 
	trials_done INTEGER NOT NULL, 
	pid INTEGER, 
	started_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	message TEXT NOT NULL, 
	user_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(study_id) REFERENCES opt_studies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_opt_runs_study_id ON opt_runs (study_id);

-- Tabla: opt_search_params
CREATE TABLE opt_search_params (
	id SERIAL NOT NULL, 
	study_id INTEGER NOT NULL, 
	name VARCHAR(60) NOT NULL, 
	param_type VARCHAR(20) NOT NULL, 
	low FLOAT, 
	high FLOAT, 
	step FLOAT, 
	choices JSONB NOT NULL, 
	condition_param VARCHAR(60), 
	condition_value VARCHAR(80), 
	log_base FLOAT, 
	position INTEGER NOT NULL, 
	description TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opt_param_name UNIQUE (study_id, name), 
	CONSTRAINT ck_opt_param_type CHECK (param_type IN ('float','int','categorical','log_float','log_int')), 
	FOREIGN KEY(study_id) REFERENCES opt_studies (id) ON DELETE CASCADE
);
CREATE INDEX ix_opt_search_params_study_id ON opt_search_params (study_id);

-- Tabla: opt_trial_notes
CREATE TABLE opt_trial_notes (
	id SERIAL NOT NULL, 
	study_id INTEGER NOT NULL, 
	trial_number INTEGER NOT NULL, 
	note TEXT NOT NULL, 
	user_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_opt_trial_note UNIQUE (study_id, trial_number), 
	FOREIGN KEY(study_id) REFERENCES opt_studies (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_opt_trial_notes_study_id ON opt_trial_notes (study_id);

-- Tabla: risk_assessments
CREATE TABLE risk_assessments (
	id SERIAL NOT NULL, 
	plot_id INTEGER NOT NULL, 
	assessed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	risk_level VARCHAR(20) NOT NULL, 
	risk_score FLOAT NOT NULL, 
	confidence FLOAT NOT NULL, 
	factors JSONB NOT NULL, 
	evidence JSONB NOT NULL, 
	model_name VARCHAR(80) NOT NULL, 
	model_version VARCHAR(40) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	reviewed_by INTEGER, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	reviewer_note TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(plot_id) REFERENCES plots (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_risk_plot_date ON risk_assessments (plot_id, assessed_at);
CREATE INDEX ix_risk_assessments_plot_id ON risk_assessments (plot_id);

-- Tabla: rpt_files
CREATE TABLE rpt_files (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	format VARCHAR(10) NOT NULL, 
	path VARCHAR(400) NOT NULL, 
	size_bytes INTEGER NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	figure_dpi INTEGER NOT NULL, 
	pages INTEGER, 
	version INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rpt_file_format CHECK (format IN ('pdf','docx','xlsx')), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE
);
CREATE INDEX ix_rpt_files_report_id ON rpt_files (report_id);

-- Tabla: rpt_interpretations
CREATE TABLE rpt_interpretations (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	target_type VARCHAR(20) NOT NULL, 
	target_code VARCHAR(60) NOT NULL, 
	target_id INTEGER, 
	kind VARCHAR(20) NOT NULL, 
	text TEXT NOT NULL, 
	method VARCHAR(60) NOT NULL, 
	evidence JSONB NOT NULL, 
	version INTEGER NOT NULL, 
	review_status VARCHAR(20) NOT NULL, 
	reviewed_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rpt_interpretation_kind CHECK (kind IN ('estadistica','modelo','inferencial','xai','conclusion')), 
	CONSTRAINT ck_rpt_interpretation_target CHECK (target_type IN ('tabla','figura','seccion','conclusion')), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_interpretations_report_id ON rpt_interpretations (report_id);

-- Tabla: rpt_sections
CREATE TABLE rpt_sections (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	code VARCHAR(60) NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	position INTEGER NOT NULL, 
	body TEXT NOT NULL, 
	body_edited TEXT, 
	edited_by INTEGER, 
	edited_at TIMESTAMP WITH TIME ZONE, 
	review_status VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rpt_section_code UNIQUE (report_id, code), 
	CONSTRAINT ck_rpt_section_review CHECK (review_status IN ('generada','revisada','editada','aprobada')), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(edited_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_sections_report_id ON rpt_sections (report_id);

-- Tabla: rpt_users
CREATE TABLE rpt_users (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	role VARCHAR(30) NOT NULL, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rpt_user_role UNIQUE (report_id, user_id, role), 
	CONSTRAINT ck_rpt_user_role CHECK (role IN ('autor','revisor','aprobador')), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_rpt_users_report_id ON rpt_users (report_id);

-- Tabla: rpt_versions
CREATE TABLE rpt_versions (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	snapshot JSONB NOT NULL, 
	files JSONB NOT NULL, 
	tables_count INTEGER NOT NULL, 
	figures_count INTEGER NOT NULL, 
	interpretations_count INTEGER NOT NULL, 
	change_note TEXT NOT NULL, 
	created_by INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rpt_version UNIQUE (report_id, version), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_versions_report_id ON rpt_versions (report_id);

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

-- Tabla: document_history
CREATE TABLE document_history (
	id SERIAL NOT NULL, 
	document_id INTEGER NOT NULL, 
	version INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	changed_by INTEGER, 
	changed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	note TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(document_id) REFERENCES documents (id) ON DELETE CASCADE, 
	FOREIGN KEY(changed_by) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_document_history_document_id ON document_history (document_id);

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

-- Tabla: rpt_exports
CREATE TABLE rpt_exports (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	file_id INTEGER, 
	action VARCHAR(30) NOT NULL, 
	format VARCHAR(10) NOT NULL, 
	user_id INTEGER, 
	ip_address VARCHAR(60) NOT NULL, 
	detail TEXT NOT NULL, 
	duration_ms INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(file_id) REFERENCES rpt_files (id) ON DELETE SET NULL, 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_exports_report_id ON rpt_exports (report_id);

-- Tabla: rpt_figures
CREATE TABLE rpt_figures (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	section_id INTEGER, 
	number INTEGER NOT NULL, 
	code VARCHAR(60) NOT NULL, 
	title VARCHAR(240) NOT NULL, 
	description TEXT NOT NULL, 
	legend TEXT NOT NULL, 
	axes JSONB NOT NULL, 
	color_scale VARCHAR(120) NOT NULL, 
	source VARCHAR(240) NOT NULL, 
	procedure TEXT NOT NULL, 
	interpretation TEXT NOT NULL, 
	limitations TEXT NOT NULL, 
	dpi INTEGER NOT NULL, 
	width_px INTEGER NOT NULL, 
	height_px INTEGER NOT NULL, 
	formats JSONB NOT NULL, 
	paths JSONB NOT NULL, 
	evidence JSONB NOT NULL, 
	position INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rpt_figure_code UNIQUE (report_id, code), 
	CONSTRAINT ck_rpt_figure_dpi CHECK (dpi BETWEEN 72 AND 1200), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(section_id) REFERENCES rpt_sections (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_figures_report_id ON rpt_figures (report_id);

-- Tabla: rpt_tables
CREATE TABLE rpt_tables (
	id SERIAL NOT NULL, 
	report_id INTEGER NOT NULL, 
	section_id INTEGER, 
	number INTEGER NOT NULL, 
	code VARCHAR(60) NOT NULL, 
	title VARCHAR(240) NOT NULL, 
	description TEXT NOT NULL, 
	variables JSONB NOT NULL, 
	units VARCHAR(120) NOT NULL, 
	sample_size INTEGER NOT NULL, 
	source VARCHAR(240) NOT NULL, 
	procedure TEXT NOT NULL, 
	notes TEXT NOT NULL, 
	interpretation TEXT NOT NULL, 
	style VARCHAR(30) NOT NULL, 
	headers JSONB NOT NULL, 
	rows JSONB NOT NULL, 
	evidence JSONB NOT NULL, 
	position INTEGER NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_rpt_table_code UNIQUE (report_id, code), 
	FOREIGN KEY(report_id) REFERENCES rpt_reports (id) ON DELETE CASCADE, 
	FOREIGN KEY(section_id) REFERENCES rpt_sections (id) ON DELETE SET NULL
);
CREATE INDEX ix_rpt_tables_report_id ON rpt_tables (report_id);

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
