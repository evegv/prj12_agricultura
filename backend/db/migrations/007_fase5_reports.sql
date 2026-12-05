-- ===========================================================================
-- SYMOS · Fase 5 · tablas del modulo de reportes (PostgreSQL 16)
-- Migracion incremental de la Fase 5: plantillas, configuraciones, reportes, secciones,
-- tablas y figuras de informe, interpretaciones, archivos generados, versiones,
-- historial de exportaciones y usuarios vinculados.
-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)
-- Aplicar manualmente: psql -U symos -d symos -f 007_fase5_reports.sql
-- ===========================================================================

BEGIN;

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
CREATE INDEX ix_rpt_reports_type_status ON rpt_reports (report_type, status);
CREATE UNIQUE INDEX ix_rpt_reports_code ON rpt_reports (code);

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

COMMIT;
