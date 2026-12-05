-- ===========================================================================
-- SYMOS · Fase 7 · tablas del módulo Optuna UI (PostgreSQL 16)
-- Migración incremental de la Fase 7: objetivos autorizados, estudios, espacio de búsqueda,
-- ejecuciones, anotaciones de trials, eventos y exportaciones.
-- Las tablas propias de Optuna se crean en el esquema `optuna` mediante RDBStorage.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 009_fase7_optuna.sql
-- ===========================================================================

BEGIN;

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

COMMIT;
