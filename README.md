# SYMOS

**Plataforma Inteligente de Trazabilidad Agroproductiva y Evaluación de Riesgos Ambientales**

Implementación funcional del proyecto **PRJ-12** (*Trazabilidad digital y evaluación de riesgos
ambientales en cadenas agroproductivas*) siguiendo la metodología **CRISP-DM**.

| | |
|---|---|
| Aplicación | <http://127.0.0.1:8000> |
| Documentación de API (OpenAPI) | <http://127.0.0.1:8000/api/docs> |
| Estado del servicio | <http://127.0.0.1:8000/api/health> |
| Frontend | React 19 + Tailwind CSS 3 (SPA servida por FastAPI) |
| Backend | Python 3.12 + FastAPI + SQLAlchemy 2 |
| Base de datos | PostgreSQL 16 (PostGIS opcional, ver más abajo) |
| Ciencia de datos | pandas, NumPy, scikit-learn, XGBoost, matplotlib |
| Fase 1 (MVP de imágenes) | 5 módulos · 9 tablas · 32 endpoints · [documentación](docs/fase1/README.md) |
| Fase 2 (entrenamiento IA) | 8 módulos · 14 tablas · 17 endpoints · PyTorch + Optuna · [documentación](docs/fase2/README.md) |
| Fase 3 (evaluación estadística) | 9 módulos · 14 tablas · 12 endpoints · pruebas estadísticas · [documentación](docs/fase3/README.md) |
| Fase 4 (explicabilidad XAI) | 10 módulos · 13 tablas · 15 rutas · Grad-CAM++ y atención · [documentación](docs/fase4/README.md) |
| Fase 5 (reportes científicos) | 9 módulos · 11 tablas · 14 rutas · PDF/Word/Excel a 600 DPI · [documentación](docs/fase5/README.md) |
| Fase 6 (inferencia y severidad) | 10 módulos · 17 tablas · 15 rutas · probabilidad calibrada, OOD y validación humana · [documentación](docs/fase6/README.md) |
| Fase 7 (Optuna UI) | 3 módulos · 7 tablas + esquema `optuna` · 15 rutas · estudios reales, monitoreo SSE y exportación · [documentación](docs/fase7/README.md) |
| PRJ-12 (fuentes oficiales) | 3 adaptadores · 4 tablas · `/api/data-sources` · GeoBosques, Sentinel-2 y MIDAGRI reales · origen y SHA-256 |
| Manual de uso | [`docs/prj12/MANUAL_DE_USO.md`](docs/prj12/MANUAL_DE_USO.md) |

---

## 1. Puesta en marcha

### 1.1 Requisitos
- PostgreSQL 16 en ejecución local (base `symos`, usuario `symos`).
- Python 3.12 con las dependencias de `backend/requirements.txt`.
- Streamlit 1.67.0 en `.pylibs` (cliente Streamlit de la consigna PRJ-12).
- Node.js 24 (solo para recompilar el frontend y verificar el render).

Los scripts de `scripts/` no dependen de rutas absolutas: resuelven el intérprete de
Python 3.12 y Node.js con `scripts/_env.ps1`, y funcionan con Windows PowerShell 5.1
(incluido en Windows) o con PowerShell 7 si está instalado. Si necesita imponer un
intérprete concreto, defina `$env:SYMOS_PYTHON` o `$env:SYMOS_NODE` antes de ejecutarlos.

### 1.2 Arranque de la plataforma

La plataforma son dos procesos: PostgreSQL (base `symos`) y el servidor que sirve la API y
el SPA compilado. El arranque recomendado levanta ambos **desacoplados de la consola**, de
modo que siguen en marcha cuando esa consola se cierra, y verifica el estado al terminar:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_platform.ps1
# Aplicación:    http://127.0.0.1:8000
# API (OpenAPI): http://127.0.0.1:8000/api/docs
```

Para desarrollo, con la salida del servidor en primer plano:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1
```

Para detenerlo: `Ctrl+C` en el modo interactivo o `Get-Process python | Stop-Process`.

#### Cliente Streamlit (consigna PRJ-12)

La consigna también exige una aplicación Streamlit terminada y funcionando. El cliente
`streamlit_app.py` consume la misma API (no duplica el motor ni cambia el esquema) y se
lanza con el backend ya en marcha:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_streamlit.ps1
# Aplicación Streamlit: http://127.0.0.1:8501
# Salud:               http://127.0.0.1:8501/_stcore/health
```

El lanzador valida Python, Streamlit y el backend, y fija `developmentMode = false` porque
las dependencias viven en `.pylibs` y no en `site-packages`. Opciones: `-Port 8502`,
`-ApiUrl http://127.0.0.1:8000/api`, `-Headless`. Dependencias en
`requirements-streamlit.txt`; configuración en `.streamlit/config.toml`. El procedimiento
completo está en `docs/prj12/MANUAL_DE_USO.md`, sección 11.

Notas de este equipo:

- **PostgreSQL no está registrado como servicio**: es una build portable en
  `%TEMP%\pg16` (`pgsql\bin\pg_ctl.exe`, datos en `%TEMP%\pg16\data`), así que no arranca
  solo al encender el equipo. `start_platform.ps1` lo levanta si el puerto 5432 no está
  escuchando (`-PgHome` o `$env:SYMOS_PG_HOME` si cambia de ubicación).
- La salida del servidor se escribe en `logs\server.log` y la del motor en
  `%TEMP%\pg16\startup.log`.
- Si `%TEMP%` se limpia, la base local desaparece; los respaldos de `backups\` permiten
  restaurarla siguiendo el `LEEME.txt` que genera `scripts\backup.ps1`.

### 1.3 Instalación desde cero

```powershell
# 1) Dependencias de Python en .pylibs (sin pip; ver §6 si pip falla en este equipo)
python tools\install_wheels.py

# 2) Configuración (nunca versione el .env real)
Copy-Item backend\.env.example backend\.env
#    Edite SECRET_KEY con: python -c "import secrets; print(secrets.token_urlsafe(48))"

# 3) Rol y base de datos, datos semilla y entrenamiento de los cinco modelos
powershell -ExecutionPolicy Bypass -File scripts\init_db.ps1

# 4) Frontend compilado (build reproducible sin Vite: ver §6)
powershell -ExecutionPolicy Bypass -File scripts\build_frontend.ps1

# 5) Servidor (API + SPA en el puerto 8000)
powershell -ExecutionPolicy Bypass -File scripts\start_platform.ps1
```

### 1.4 Usuarios de demostración
Todos solicitan cambio de contraseña en el primer ingreso.

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador general | `admin@symos.pe` | `Symos.Admin2025` |
| Administrador de plataforma | `plataforma@symos.pe` | `Symos.Plataforma2025` |
| Auditor | `auditor@symos.pe` | `Symos.Auditor2025` |
| Analista ambiental | `ambiental@symos.pe` | `Symos.Ambiental2025` |
| Responsable de producción | `produccion@symos.pe` | `Symos.Produccion2025` |
| Productor | `productor@symos.pe` | `Symos.Productor2025` |
| Consultor (solo lectura) | `consultor@symos.pe` | `Symos.Consultor2025` |

---

## 2. Módulos implementados

| Módulo | Ruta en la app | API |
|---|---|---|
| Panel principal (KPIs, series, riesgos prioritarios) | `/` | `GET /api/dashboard` |
| Mapa geoespacial (Leaflet) | `/mapa` | `GET /api/plots/map` |
| Productores (CRUD) | `/productores` | `/api/producers` |
| Unidades productivas (CRUD) | `/unidades` | `/api/farm-units` |
| Lotes agrícolas (CRUD, QR, polígono WKT) | `/lotes` | `/api/plots` |
| Trazabilidad (9 tipos de evento, verificación) | `/trazabilidad` | `/api/events` |
| Gestión documental (versiones, SHA-256, validación) | `/documentos` | `/api/documents` |
| Riesgos ambientales (evaluar, revisar) | `/riesgos` | `/api/risks` |
| Alertas de IA | `/alertas` | `/api/alerts` |
| Modelos de IA (métricas, figuras, EDA, reentrenar) | `/modelos` | `/api/ml` |
| Reportes PDF/Word/Excel (12 tipos) | `/reportes` | `/api/reports` |
| Auditoría con cadena de hashes | `/auditoria` | `/api/audit` |
| Usuarios, roles y permisos | `/usuarios` | `/api/users`, `/api/roles` |
| Fuentes de datos (procedencia, licencia, calidad) | `/datos` | `/api/datasets` |
| Exportación de cada tabla a Excel (con filtros) | botón en cada módulo | `/api/exports/{conjunto}` |
| Mantenimiento y monitoreo de datos | `/modelos` → Operación | `/api/maintenance/*` |
| Consulta pública de QR (sin sesión) | `/verificar/<token>` | `GET /api/public/verify/<token>` |
| **Fase 1** · Exploración de imágenes | `/imagenes` | `/api/images` |
| **Fase 1** · Datasets e importación | `/imagenes/datasets` | `/api/image-datasets` |
| **Fase 1** · Metadatos | `/imagenes/metadatos` | `/api/images/{id}/metadata` |
| **Fase 1** · Validación y calidad | `/imagenes/validacion` | `/api/image-validation` |
| **Fase 1** · Análisis estadístico | `/imagenes/estadistica` | `/api/image-stats` |
| **Fase 2** · Configurar entrenamiento | `/entrenamiento` | `/api/training/*` |
| **Fase 2** · Monitoreo, resultados y XAI | `/entrenamiento/<id>` | `/api/training/experiments/{id}/*` |
| **Fase 2** · Repositorio de experimentos | `/experimentos` | `/api/training/compare` |
| **Fase 3** · Evaluar modelos | `/evaluacion` | `/api/evaluation/*` |
| **Fase 3** · Dashboard comparativo | `/evaluacion/<id>` | `/api/evaluation/runs/{id}/*` |
| **Fase 4** · Explicar predicciones | `/xai` | `/api/xai/*` |
| **Fase 4** · Visor de explicación | `/xai/<id>` | `/api/xai/explanations/{id}` |
| **Fase 4** · Dashboard XAI | `/xai/panel` | `/api/xai/dashboard` |
| **Fase 5** · Generar informes | `/informes` | `/api/reports-center/*` |
| **Fase 5** · Visor del informe | `/informes/<id>` | `/api/reports-center/{id}` |
| **Fase 5** · Dashboard de reportes | `/informes/panel` | `/api/reports-center/dashboard` |
| **Fase 6** · Analizar un caso | `/inferencia` | `/api/inference/*` |
| **Fase 6** · Ficha de inferencia | `/inferencia/<id>` | `/api/inference/{id}` |
| **Fase 6** · Dashboard de inferencia | `/inferencia/panel` | `/api/inference/dashboard` |
| **Fase 7** · Optimización con Optuna | `/optuna` | `/api/optuna/*` |
| **Fase 7** · Estudio de optimización | `/optuna/<id>` | `/api/optuna/studies/{id}` |
| **PRJ-12** · Fuentes oficiales (GeoBosques, Sentinel-2, MIDAGRI) | `/imagenes/datasets` (panel superior) | `/api/data-sources/*`, `/api/datasets/imported/*` |

### Fase 1 · MVP de datasets de imágenes

La plataforma incorpora el **MVP de la Fase 1 del PRJ-12**: gestión, exploración y
validación de conjuntos de imágenes con estadística descriptiva, interpretabilidad y
explicabilidad. Son 5 módulos, 9 tablas y 32 endpoints nuevos sobre la misma autenticación,
RBAC y auditoría.

Documentación completa: [`docs/fase1/`](docs/fase1/README.md) · Dataset de demostración:
`DEMO-COBERTURA` (124 imágenes sintéticas reproducibles con `python -m app.seed_fase1`).

### Fase 2 · Entrenamiento de modelos de IA

Módulo experimental de **entrenamiento real** con PyTorch: cinco arquitecturas con transfer
learning, configuración manual o con Optuna, **validación cruzada anidada 5 × 3**, ejecución
en un proceso independiente, monitoreo por SSE, Grad-CAM e Integrated Gradients, tablas y
gráficos científicos, y repositorio reproducible de experimentos. Son 14 tablas y 17
endpoints nuevos.

Documentación completa: [`docs/fase2/`](docs/fase2/README.md). Resultados de referencia
(MobileNetV3-Large, 116 imágenes, 5 clases): **F1 macro 0,2886 ± 0,0181** con ROC-AUC 0,7674
en 238 s de CPU; comparado con una configuración de 64 px y aumento agresivo
(0,2324 ± 0,1327). Son resultados reales sobre datos sintéticos.

### Fase 3 · Evaluación y validación estadística

Módulo científico de **evaluación, comparación e interpretación** de los modelos de la Fase 2:
19 métricas, matrices de confusión con inspección de errores, curvas ROC y PR, pruebas
estadísticas (Shapiro-Wilk, Friedman, Wilcoxon, McNemar, Nemenyi, correcciones múltiples,
tamaños del efecto), intervalos de confianza bootstrap, Grad-CAM/IG, dashboard comparativo,
ranking multicriterio y reportes PDF/Excel/CSV/JSON. Son 14 tablas y 12 endpoints nuevos.

Documentación completa: [`docs/fase3/`](docs/fase3/README.md). Resultados: **Friedman
p = 0,0224** (diferencias globales), **McNemar hasta p < 0,0001**, EfficientNet-B0 recomendado
con F1 macro 0,9576 ± 0,0947 frente a 0,2886 y 0,2324 de los MobileNet.

### Fase 4 · Explicabilidad e interpretabilidad (XAI)

Módulo que explica **qué regiones influyen en cada predicción**: Grad-CAM++ implementado desde
cero, mapas de atención (rollout de ViT y atención por canal de los bloques
Squeeze-and-Excitation), máscaras de atribución, referencia y predicción, métricas de calidad
(fidelidad con curvas de borrado/inserción, estabilidad, dispersión, localización), comparación
entre modelos (Pearson, SSIM, IoU, coseno), interpretabilidad global por categoría, dashboard y
reportes PDF/Excel/CSV/JSON. Son 13 tablas y 15 rutas nuevas.

Documentación completa: [`docs/fase4/`](docs/fase4/README.md). Resultados sobre 18
explicaciones: fidelidad media **+0,0261**, estabilidad **0,4629**, coincidencia entre modelos
**Pearson −0,2029**. El módulo concluye que las explicaciones son **poco fieles** en este
dataset y lo declara, en lugar de presentarlas como evidencia causal.

### Fase 5 · Reportes científicos, estadísticos y técnicos

Consolida las cuatro fases anteriores en informes reproducibles: **22 tablas** con metadatos e
interpretación, **16 figuras a 600 DPI** en PNG, TIFF, SVG y PDF vectorial, **42
interpretaciones automáticas** revisables, índice automático y exportación a **PDF, Word y
Excel** (14 hojas). Incluye seis plantillas, control de integridad de diez puntos, versionado con
huellas SHA-256 y aprobación. Son 11 tablas y 14 rutas nuevas.

Documentación completa: [`docs/fase5/`](docs/fase5/README.md). Informe científico generado:
16 secciones, 22 tablas, 16 figuras, 42 interpretaciones y tres documentos de **5,7 MB (PDF, 30
páginas)**, **3,6 MB (Word)** y **50 KB (Excel)**; todas las figuras verificadas a 600 DPI.

### Fase 6 · Inferencia, predicción individual y severidad

Convierte los modelos aprobados en un sistema de evaluación de casos: ensemble de los cinco folds,
probabilidad calibrada (ECE, MCE, Brier, temperature scaling), incertidumbre (entropía, margen,
MC Dropout, conformal), detección **OOD**, motor de severidad de cinco niveles con criterios
ponderados, Grad-CAM++ por caso, nueve pruebas de robustez, monitoreo de deriva (PSI, KS,
Jensen-Shannon), validación del especialista y **ficha individual en PDF**. Son 17 tablas y 15
rutas nuevas.

Documentación completa: [`docs/fase6/`](docs/fase6/README.md). Resultados reales: ensemble
EfficientNet-B0 con F1 macro 0,9842, ECE **0,1155**; cinco inferencias con severidades
coherentes (Cuerpos de agua 0,1251 · Deforestación 0,6382), un caso **«no determinada»** por falta
de metadatos y una imagen sintética marcada **OOD** (1,1383 frente a umbral 1,0943).

### Fase 7 · Optimización de hiperparámetros con Optuna UI

Interfaz completa sobre Optuna: constructor de espacios de búsqueda con parámetros condicionales y
validación previa, cuatro samplers y cuatro pruners, ejecución real en segundo plano, monitoreo de
trials en vivo por SSE, analítica (historia, importancia, paralelas, contorno, EDF, ranking),
comparación con advertencias de incomparabilidad y exportación a CSV, Excel, JSON, PNG, SVG y PDF.
El componente experimental queda **aislado**: sus tablas viven en el esquema `optuna` y el backend
solo ejecuta funciones objetivo registradas.

Documentación completa: [`docs/fase7/`](docs/fase7/README.md). Dos estudios reales de 10 trials
(TPE y aleatorio) con mejor F1 macro **0,2949**, 1 trial podado por estudio y 7 tablas nuevas.

### PRJ-12 · Integración de fuentes oficiales

El módulo de datasets incorpora tres **adaptadores independientes** que consultan servicios
oficiales reales y registran el origen de cada dato:

| Fuente | Institución | Servicio oficial validado | Estado |
|---|---|---|---|
| **GeoBosques** | MINAM | ArcGIS Server de interoperabilidad: metadatos, `identify`, leyenda y `export` PNG | Conectado (26 servicios) |
| **Sentinel-2** | Copernicus / ESA | STAC API pública (`stac.dataspace.copernicus.eu`); Sentinel Hub Process API opcional para NDVI/NDWI | Conectado (L2A desde 2015-06-27); índices requieren credenciales OAuth |
| **MIDAGRI** | MIDAGRI | CKAN de la Plataforma Nacional de Datos Abiertos (`package_list` + `package_show`) | Conectado (15 paquetes `midagri-*`) |

Cada adaptador implementa verificación de conexión, metadatos, catálogo, filtros, resultados
normalizados, validación, importación y auditoría. Se reutilizan el cliente HTTPX con timeout,
reintentos, caché, paginación, control de tasa, límite de descarga y **lista de hosts permitidos
(protección SSRF)**; las credenciales solo viven en el servidor.

- **Persistencia** (`backend/db/migrations/010_prj12_data_sources.sql`): `data_sources`,
  `datasets`, `dataset_assets` y `dataset_import_logs`, más `image_datasets.origin` y la
  vista `v_dataset_origins`. Los archivos se guardan en disco (no en PostgreSQL) con ruta,
  SHA-256, tamaño, MIME y metadatos; el SHA-256 detecta duplicados antes de escribir.
- **Orígenes**: `real:geobosques`, `real:sentinel2`, `real:midagri`, `synthetic`, `manual`.
  Los datasets reales llevan la insignia verde **REAL** y se filtran por origen; el conjunto de
  demostración se conserva como **Sintético** y nunca se mezcla silenciosamente.
- **UI**: selector «FUENTES DE DATOS OFICIALES» sobre el panel de datasets, tres tarjetas con
  institución, categoría, tipo, estado de conexión, botón «Conectar fuente» y consulta por fuente;
  filtros propios, tabla paginada con selección, modal de detalle técnico, barra de progreso de
  importación y vista previa de los archivos oficiales importados.
- **Training**: los datasets de imágenes vinculados desde una importación aparecen en el catálogo
  del módulo de entrenamiento (`/api/training/datasets/{id}/feasibility`). Las etiquetas siguen
  siendo las del dataset; no se generan etiquetas de riesgo artificiales a partir de la fuente.
- **Verificación real** (`tests/smoke_data_sources.py`, 42 comprobaciones): conexión de las tres
  fuentes, catálogos institucionales, `identify` de GeoBosques, búsqueda STAC de Sentinel-2,
  catálogo CKAN de MIDAGRI, activos con SHA-256, bitácora y separación de orígenes.

**Limitaciones declaradas**:

1. **PostGIS no está instalado**; la geografía se conserva como WGS84/WKT/GeoJSON en JSONB.
2. **Sentinel Hub NDVI/NDWI** requiere `COPERNICUS_CLIENT_ID` y `COPERNICUS_CLIENT_SECRET`; sin
   ellos se importan el ítem STAC y la miniatura oficial, y la UI indica la configuración faltante.
   No se inventan índices ni estadísticas de píxeles.
3. **GeoBosques** no publica una API tabular de estadísticas por ubigeo (las rutas `ws/rest`
   responden 404); departamento/provincia/distrito se usan como contexto y la consulta espacial
   real se hace con `identify`/`export` sobre un punto o AOI.
4. **MIDAGRI** publica estadísticas agregadas (campañas, regiones, cultivos); no representan
   productores ni parcelas individuales. `package_search` responde 404, por lo que el catálogo se
   construye con `package_list` + `package_show`.
5. Los datasets reales importados son imágenes/observaciones sin etiquetas supervisadas; sirven
   para análisis y validación, pero no para entrenar clasificadores hasta que se etiqueten.

---

## 3. Resultados de los modelos (datos demostrativos)

Entrenamiento real ejecutado con 170 lotes, 27 variables y 68 positivos:

| Modelo | Familia | F1 | ROC-AUC | F1 CV (5 particiones) | Índice de selección |
|---|---|---|---|---|---|
| XGBoost | individual | 0.864 | 0.948 | 0.787 ± 0.078 | **0.8727 (seleccionado)** |
| Random Forest | individual | 0.864 | 0.897 | 0.819 ± 0.093 | 0.8499 |
| Híbrido XGBoost + geoespacial | híbrido | 0.837 | 0.952 | 0.818 ± 0.107 | 0.8378 |
| Híbrido RF + Isolation Forest | híbrido | 0.837 | 0.931 | 0.864 ± 0.054 | 0.8319 |
| Isolation Forest | individual | 0.480 | 0.582 | 0.645 ± 0.093 | 0.5490 |

- Etiquetas **sintéticas** con proceso latente documentado (`app/ml/train.py::LATENT_WEIGHTS`).
- Friedman sobre F1 de las particiones: **p = 0.00541**; McNemar entre los dos mejores: p = 1.0 (b=0, c=0).
- Explicabilidad: **TreeSHAP exacto** (XGBoost) por registro + importancia por permutación.
- Las métricas son **demostrativas**; no constituyen evidencia sobre datos reales.

---

## 4. Estructura del repositorio

```
<ruta del repositorio>\
├── backend
│   ├── app
│   │   ├── api/            # routers: auth, users, producers, farms, plots, events,
│   │   │                   # documents, risks, alerts, dashboard, ml, reports, qr,
│   │   │                   # datasets, data_sources, exports, maintenance
│   │   ├── core/           # config, db, security (JWT + PBKDF2), constants
│   │   ├── ml/             # features, models (híbridos), train (CRISP-DM), service
│   │   ├── services/       # risk_engine, alerts, reports, exports, maintenance,
│   │   │                   # audit, dashboard, traceability, geo, datasources
│   │   ├── main.py         # app FastAPI + auditoría + manejo de errores + SPA
│   │   ├── cli.py          # mantenimiento, estado e integridad por consola
│   │   ├── models.py       # 18 tablas con integridad referencial
│   │   ├── models_images.py # Fase 1: 9 tablas de datasets de imágenes
│   │   ├── models_sources.py # PRJ-12: 4 tablas de fuentes oficiales e importaciones
│   │   ├── models_ml.py    # Fase 2: 14 tablas de experimentos de entrenamiento
│   │   ├── models_eval.py  # Fase 3: 14 tablas de evaluación y validación
│   │   ├── models_xai.py   # Fase 4: 13 tablas de explicabilidad
│   │   ├── models_rpt.py   # Fase 5: 11 tablas de generación de reportes
│   │   ├── models_inf.py   # Fase 6: 17 tablas de inferencia y severidad
│   │   ├── models_opt.py   # Fase 7: 7 tablas de optimización Optuna
│   │   ├── schemas.py      # validación Pydantic v2
│   │   └── seed_demo.py    # datos semilla + catálogo de fuentes y permisos
│   ├── training/           # motor de la Fase 2 (13 módulos: nested_cv, optuna, XAI…)
│   ├── xai/               # motor de la Fase 4: gradcam_plus_plus, attention, masks, quality
│   ├── reports/           # motor de la Fase 5: integrator, tables, figures, interpretaciones y exportadores
│   ├── inference/         # motor de la Fase 6: registry, engine, calibration, ood, severity, robustness
│   ├── optuna_ui/        # motor de la Fase 7: space, objectives, runner, analytics, exports
│   ├── db/migrations/      # 001_schema.sql … 009_fase7_optuna.sql · 010_prj12_data_sources.sql
│   ├── ml_artifacts/       # modelo activo, registro de métricas y etiquetas
│   ├── ml_checkpoints/     # checkpoints por experimento y fold (Fase 2)
│   ├── static/figures/     # figuras PNG 300 dpi + SVG
│   ├── static/reports/     # reportes generados
│   ├── static/fase1/       # muestras (ZIP, CSV) y exportaciones de la fase 1
│   ├── static/fase2/       # figuras, reportes y explicaciones de la fase 2
│   ├── static/fase3/       # figuras, reportes y explicaciones de la fase 3
│   ├── static/fase4/       # mapas, máscaras, comparaciones y reportes de la fase 4
│   ├── static/fase5/       # figuras a 600 DPI y documentos de la fase 5
│   ├── static/fase6/       # mapas, fichas, referencia OOD e inferencias de la fase 6
│   ├── static/fase7/       # caché de descriptores y exportaciones de la fase 7
│   ├── uploads/fase1/      # imágenes y miniaturas de la fase 1
│   ├── uploads/data_sources/ # archivos oficiales importados (por fuente, con SHA-256)
│   ├── tests/              # 214 pruebas (41 plataforma + 25 F1 + 24 F2 + 17 F3 + 27 F4
│   │                       # + 17 F5 + 26 F6 + 24 F7 + 13 PRJ-12)
│   ├── requirements.txt
│   └── .env.example
├── frontend
│   ├── src/{components,lib,pages}
│   ├── src/pages/fase1/          # 5 vistas del MVP de imágenes + OfficialSourcesPanel (PRJ-12)
│   ├── src/pages/fase2/          # 3 vistas de entrenamiento
│   ├── src/pages/fase3/          # 2 vistas de evaluación
│   ├── src/pages/fase4/          # 3 vistas de explicabilidad
│   ├── src/pages/fase5/          # 3 vistas de reportes
│   ├── src/pages/fase6/          # 3 vistas de inferencia
│   ├── src/pages/fase7/          # 2 vistas de Optuna
│   ├── checks/render_check.mjs   # verificación de render con jsdom
│   └── dist/                     # build servido por FastAPI
├── docs/
│   ├── DOCUMENTACION_TECNICA.md
│   ├── ENTREGAS_POR_ETAPA.md     # entregables y criterios de aceptación
│   ├── fase1/                    # requisitos, arquitectura, manual y evaluación del MVP
│   ├── fase2/                    # arquitectura, manual y evaluación del entrenamiento
│   ├── fase3/                    # arquitectura, manual y evaluación estadística
│   ├── fase4/                    # arquitectura, manual y evaluación de explicabilidad
│   ├── fase5/                    # arquitectura, manual y evaluación de reportes
│   ├── fase6/                    # arquitectura, manual y evaluación de inferencia
│   ├── fase7/                    # arquitectura, manual y evaluación de Optuna
│   ├── articulo/                 # artículo de investigación (DOCX + datos + figuras)
│   └── capturas/
├── scripts/                # start_platform, run_backend, serve.py, build_frontend,
│                           # init_db, maintenance, backup, verify_render, _env
│                           # + run_streamlit.ps1 (cliente Streamlit)
├── tests/
│   ├── smoke_api.py        # 57 verificaciones de extremo a extremo
│   ├── smoke_new_modules.py # 30 verificaciones de datos, exportación y mantenimiento
│   ├── smoke_fase1.py      # 40 verificaciones del MVP de imágenes
│   ├── smoke_fase2.py      # 42 verificaciones del módulo de entrenamiento
│   ├── smoke_fase3.py      # 52 verificaciones de la evaluación estadística
│   ├── smoke_fase4.py      # 68 verificaciones de la explicabilidad
│   ├── smoke_fase5.py      # 56 verificaciones de los reportes
│   ├── smoke_fase6.py      # 55 verificaciones de la inferencia
│   ├── smoke_fase7.py      # 48 verificaciones de Optuna
│   └── smoke_data_sources.py # 42 verificaciones REALES de fuentes oficiales (red)
├── logs/server.log         # salida del servidor cuando se arranca desacoplado
├── logs/fase2/             # logs de cada experimento de entrenamiento
├── logs/streamlit.log      # salida del cliente Streamlit (si se redirige)
├── streamlit_app.py        # cliente Streamlit de la consigna PRJ-12 (9 páginas)
├── requirements-streamlit.txt  # streamlit==1.67.0 y requests
├── .streamlit/config.toml  # tema y servidor del cliente (puerto 8501)
└── .pylibs                 # dependencias instaladas del backend y de Streamlit
```

---

## 5. Verificación

```powershell
# Pruebas unitarias e integración (214: 41 plataforma + 25 F1 + 24 F2 + 17 F3 + 27 F4
# + 17 F5 + 26 F6 + 24 F7 + 13 PRJ-12 con mocks explícitos)
cd backend; python -m pytest

# Prueba de humo de extremo a extremo contra el servidor en ejecución (57 comprobaciones)
python ..\tests\smoke_api.py

# Módulos de datos, exportación, mantenimiento y manejo de errores (30 comprobaciones)
python ..\tests\smoke_new_modules.py

# MVP de la Fase 1: importación, metadatos, validación, estadística y exportaciones (40)
python ..\tests\smoke_fase1.py

# Fase 2: entrenamiento, resultados, explicabilidad y reportes (42 comprobaciones)
python ..\tests\smoke_fase2.py

# Fase 3: evaluación, estadística, XAI y reportes (52 comprobaciones)
python ..\tests\smoke_fase3.py

# Fase 4: explicabilidad, máscaras, comparación y reportes (68 comprobaciones)
python ..\tests\smoke_fase4.py

# Fase 5: generación de informes, versiones y exportaciones (56 comprobaciones)
python ..\tests\smoke_fase5.py

# Fase 6: inferencia, severidad, OOD y validación (55 comprobaciones)
python ..\tests\smoke_fase6.py

# Fase 7: Optuna UI (48 comprobaciones)
python ..\tests\smoke_fase7.py

# PRJ-12: conexión, catálogo, búsqueda e importación REAL contra las fuentes oficiales (42)
# Requiere Internet; no usa mocks. Si una fuente está caída, informa el motivo.
python ..\tests\smoke_data_sources.py

# Cliente Streamlit: login, recursos estáticos y las 9 páginas con AppTest (24)
# Requiere el backend en marcha y Streamlit en .pylibs.
python ..\tests\smoke_streamlit.py

# Render del SPA sin navegador (login)
node ..\frontend\checks\render_check.mjs --route=/login --expect="Iniciar sesión"

# Render de los 36 módulos autenticados, con evidencia en docs/capturas/render/
powershell -ExecutionPolicy Bypass -File ..\scripts\verify_render.ps1

# Dataset de imágenes de demostración (reproducible, semilla 20241102)
python -m app.seed_fase1

# Experimentos reproducibles de la Fase 2 (presets con validación anidada 5×3)
python ..\tools\run_fase2_experiment.py --preset=referencia
python ..\tools\run_fase2_experiment.py --preset=limpio

# Evaluación comparativa de la Fase 3 (métricas, estadística y ranking)
python ..\tools\run_fase3_evaluation.py

# Explicaciones, comparación y reportes de la Fase 4
python ..\tools\launch_fase4.py

# Informes de evidencia de la Fase 5 (PDF, Word y Excel)
python ..\tools\launch_fase5.py

# Inferencias de evidencia de la Fase 6 (fichas PDF y robustez)
python ..\tools\launch_fase6.py

# Estudios de evidencia de la Fase 7
python ..\tools\launch_fase7.py

# Estado e integridad desde la línea de comandos
python -m app.cli status
python -m app.cli verify-audit
```

### 5.1 Operación

```powershell
# Mantenimiento: recalcula trazabilidad, reevalúa riesgos vencidos y actualiza alertas
powershell -ExecutionPolicy Bypass -File scripts\maintenance.ps1

# Respaldo completo (dump + modelo + figuras + evidencias) con depuración automática
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Keep 14
```

El respaldo se verificó restaurándolo en una base limpia: **18 tablas y 3292 registros**
recuperados, sin registros de auditoría sin hash.

---

## 6. Notas de entorno (importantes para reproducir)

Este equipo tiene una política de sandbox que bloquea tres cosas y condiciona la
instalación. Cada una está resuelta y documentada:

1. **pip no puede escribir en su directorio temporal** → las dependencias se
   descargan con `tools/fetch_wheels.py` (API JSON de PyPI) y se instalan
   extrayendo los wheels con `tools/install_wheels.py` en `.pylibs`.
2. **No se pueden crear tuberías con nombre** → `joblib`/`loky` y `esbuild`
   fallan al lanzar procesos hijos. Por eso: entrenamiento con `N_JOBS = 1` y
   build del frontend con el binario nativo de `esbuild.exe` (sin Vite).
3. **pnpm no puede ejecutar scripts de instalación** → `pnpm install
   --ignore-scripts` con `nodeLinker: hoisted` (ver `frontend/pnpm-workspace.yaml`).

PostGIS no está instalado en este PostgreSQL. La aplicación funciona con
coordenadas WGS84 y polígonos WKT; `db/migrations/002_postgis.sql` activa
geometrías nativas e índices GiST cuando la extensión esté disponible, sin
cambiar el código de la API.

### 6.1 Variables de entorno de las fuentes oficiales (PRJ-12)

Todas se leen solo en el backend (`backend/.env`); ninguna se expone al navegador.
Las URLs y límites tienen valores por defecto seguros, pero se recomienda declararlos:

```ini
# Servicios oficiales (públicos)
GEOBOSQUES_BASE_URL=https://gis.bosques.gob.pe/server/rest/services/Interoperabilidad
SENTINEL2_STAC_URL=https://stac.dataspace.copernicus.eu/v1
MIDAGRI_CKAN_URL=https://www.datosabiertos.gob.pe/api/3/action

# Sentinel Hub (opcional): habilita NDVI/NDWI reales. Sin credenciales se importan
# el ítem STAC y la miniatura oficial, y la UI lo informa; no se inventan índices.
COPERNICUS_CLIENT_ID=
COPERNICUS_CLIENT_SECRET=
SENTINEL_HUB_TOKEN_URL=https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token
SENTINEL_HUB_PROCESS_URL=https://sh.dataspace.copernicus.eu/api/v1/process

# Control de red, caché, tasa y almacenamiento
DATASOURCE_TIMEOUT_SECONDS=45
DATASOURCE_MAX_RETRIES=2
DATASOURCE_CACHE_TTL_SECONDS=300
DATASOURCE_RATE_LIMIT_PER_MINUTE=30
DATASOURCE_MAX_DOWNLOAD_MB=80
DATASOURCES_DIR=uploads/data_sources
DATASOURCE_ALLOWED_HOSTS=gis.bosques.gob.pe,geobosques.minam.gob.pe,stac.dataspace.copernicus.eu,datahub.creodias.eu,zipper.creodias.eu,download.creodias.eu,catalogue.dataspace.copernicus.eu,download.dataspace.copernicus.eu,identity.dataspace.copernicus.eu,sh.dataspace.copernicus.eu,www.datosabiertos.gob.pe,datosabiertos.gob.pe
```

La migración `backend/db/migrations/010_prj12_data_sources.sql` es idempotente y se aplica al
arrancar la API (`_ensure_source_schema`). No es necesario ejecutarla a mano, pero puede
aplicarse con `psql -f` si se despliega en otro entorno.

---

## 7. Advertencia sobre los datos

Todos los registros operativos (productores, lotes, eventos, documentos) son
**datos semilla sintéticos** generados para demostrar el funcionamiento. Las
capas ambientales de demostración son referencias inspiradas en GeoBosques y
SERNANP, no descargas oficiales.

Desde PRJ-12, el módulo de datasets también contiene **datos reales** importados
desde GeoBosques, Sentinel-2 y MIDAGRI. Se identifican con `origin=real:*` y la
insignia verde **REAL**; nunca se mezclan con el conjunto sintético
`DEMO-COBERTURA`, que permanece marcado como **Sintético**. La plataforma declara
las limitaciones de cada fuente y de sus modelos.

---

## 8. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| El navegador dice «127.0.0.1 ha rechazado la conexión» | Los procesos no están en marcha (al cerrar la sesión o reiniciar el equipo). Ejecute `scripts\start_platform.ps1`; levanta PostgreSQL y el servidor y comprueba `/api/health`. |
| `SetNamedSecurityInfoW failed (Win32 5)` al ejecutar comandos | El permiso del workspace estaba incompleto; se reparó con el script de diagnóstico de ACL (revisado y verificado). Si reaparece, ejecute de nuevo ese procedimiento. |
| `pip` falla con `PermissionError` en su directorio temporal | Descargue e instale con `tools/fetch_wheels.py` + `tools/install_wheels.py`. |
| `spawn EPERM` al entrenar o compilar | El sandbox bloquea procesos hijos con tuberías: mantenga `N_JOBS = 1` y use `scripts/build_frontend.ps1` (esbuild nativo), no Vite. |
| `No hay modelo activo` en `/modelos` | Ejecute `python -m app.ml.train` dentro de `backend`. |
| El puerto 8000 está ocupado | `scripts/run_backend.ps1 -Port 8001` y ajuste `PUBLIC_BASE_URL` en `.env`. |
| `No se encontró un intérprete de Python 3.12…` | Las dependencias son wheels `cp312`. Instale con `python tools\install_wheels.py` o defina `$env:SYMOS_PYTHON` con la ruta al intérprete 3.12. |
| Todo comando falla al arrancar con el código `0xC0000142` | El modo restringido del sandbox no puede inicializar procesos en este equipo. Ejecute la sesión con acceso pleno mientras se trabaja con el proyecto. |

