"""Constantes de dominio compartidas por API, servicios y frontend."""
from __future__ import annotations

EVENT_TYPES: dict[str, str] = {
    "preparacion_terreno": "Preparación del terreno",
    "siembra": "Siembra",
    "aplicacion_insumos": "Aplicación de insumos",
    "mantenimiento": "Mantenimiento",
    "cosecha": "Cosecha",
    "almacenamiento": "Almacenamiento",
    "transporte": "Transporte",
    "comercializacion": "Comercialización",
    "transferencia": "Transferencia de propiedad o custodia",
}

#: Eventos obligatorios para considerar la trazabilidad de un lote como completa.
REQUIRED_EVENT_TYPES: tuple[str, ...] = ("siembra", "cosecha", "transporte")

DOCUMENT_TYPES: dict[str, str] = {
    "origen": "Documento de origen",
    "propiedad": "Documento de propiedad o autorización",
    "fotografia": "Evidencia fotográfica",
    "ambiental": "Documento ambiental",
    "certificado": "Certificado o registro de producción",
}

DOCUMENT_REQUIRED_TYPES: tuple[str, ...] = ("origen", "propiedad")

RISK_LEVELS: tuple[str, ...] = ("bajo", "medio", "alto", "critico")

RISK_LEVEL_LABELS: dict[str, str] = {
    "bajo": "Bajo",
    "medio": "Medio",
    "alto": "Alto",
    "critico": "Crítico",
}

RISK_STATUS = ("pendiente_revision", "confirmado", "descartado")

ALERT_TYPES: dict[str, str] = {
    "inconsistencia_trazabilidad": "Inconsistencia de trazabilidad",
    "riesgo_ambiental": "Riesgo ambiental",
    "anomalia_registro": "Anomalía de registro",
    "documento_invalido": "Documento inválido o vencido",
    "geolocalizacion": "Inconsistencia de geolocalización",
}

ROLE_DEFINITIONS: list[dict] = [
    {
        "code": "admin_general",
        "name": "Administrador general",
        "description": "Control total de la plataforma, usuarios y configuración.",
        "permissions": ["*"],
    },
    {
        "code": "admin_plataforma",
        "name": "Administrador de plataforma",
        "description": "Gestión operativa de datos, modelos y reportes sin administrar roles críticos.",
        "permissions": [
            "dashboard:read", "users:read", "producers:read", "producers:write",
            "plots:read", "plots:write", "events:read", "events:write",
            "documents:read", "documents:write", "risks:read", "risks:write",
            "risks:review", "alerts:read", "alerts:write", "qr:read",
            "reports:read", "reports:generate", "ml:read", "audit:read",
            "datasets:read", "datasets:write", "exports:generate", "maintenance:run",
            "images:read", "images:write", "images:validate", "images:stats", "images:export",
            "training:read", "training:write", "training:explain", "training:export",
            "eval:read", "eval:run", "eval:explain", "eval:export",
            "xai:read", "xai:run", "xai:export",
            "rpt:read", "rpt:write", "rpt:export", "rpt:approve",
            "inf:read", "inf:run", "inf:validate", "inf:admin",
            "optuna:read", "optuna:run", "optuna:export", "optuna:admin",
        ],
    },
    {
        "code": "auditor",
        "name": "Auditor",
        "description": "Revisa registros, evidencias y bitácora; no modifica datos productivos.",
        "permissions": [
            "dashboard:read", "producers:read", "plots:read", "events:read",
            "documents:read", "risks:read", "risks:review", "alerts:read",
            "qr:read", "reports:read", "reports:generate", "ml:read", "audit:read",
            "datasets:read", "exports:generate",
            "images:read", "images:validate", "images:stats", "images:export",
            "training:read", "training:explain", "training:export",
            "eval:read", "eval:explain", "eval:export",
            "xai:read", "xai:export",
            "rpt:read", "rpt:export",
            "inf:read", "inf:validate",
            "optuna:read", "optuna:export",
        ],
    },
    {
        "code": "analista_ambiental",
        "name": "Analista ambiental",
        "description": "Evalúa riesgos ambientales y valida alertas generadas por IA.",
        "permissions": [
            "dashboard:read", "producers:read", "plots:read", "plots:write",
            "events:read", "documents:read", "documents:write", "risks:read",
            "risks:write", "risks:review", "alerts:read", "alerts:write",
            "qr:read", "reports:read", "reports:generate", "ml:read",
            "datasets:read", "exports:generate",
            "images:read", "images:write", "images:validate", "images:stats", "images:export",
            "training:read", "training:write", "training:explain", "training:export",
            "eval:read", "eval:run", "eval:explain", "eval:export",
            "xai:read", "xai:run", "xai:export",
            "rpt:read", "rpt:write", "rpt:export", "rpt:approve",
            "inf:read", "inf:run", "inf:validate", "inf:admin",
            "optuna:read", "optuna:run", "optuna:export", "optuna:admin",
        ],
    },
    {
        "code": "responsable_produccion",
        "name": "Responsable de producción",
        "description": "Registra lotes, eventos de cadena y evidencias documentales.",
        "permissions": [
            "dashboard:read", "producers:read", "producers:write", "plots:read",
            "plots:write", "events:read", "events:write", "documents:read",
            "documents:write", "risks:read", "alerts:read", "qr:read",
            "reports:read", "reports:generate", "datasets:read", "exports:generate",
            "images:read", "images:write",
            "training:read",
            "eval:read", "xai:read", "rpt:read", "inf:read", "optuna:read",
        ],
    },
    {
        "code": "productor",
        "name": "Productor",
        "description": "Consulta y actualiza la información de sus propios lotes.",
        "permissions": [
            "dashboard:read", "producers:read", "plots:read", "plots:write",
            "events:read", "events:write", "documents:read", "documents:write",
            "risks:read", "alerts:read", "qr:read", "reports:read", "datasets:read",
            "images:read",
        ],
    },
    {
        "code": "consultor",
        "name": "Consultor o supervisor",
        "description": "Acceso de solo lectura para supervisión y análisis externo.",
        "permissions": [
            "dashboard:read", "producers:read", "plots:read", "events:read",
            "documents:read", "risks:read", "alerts:read", "qr:read",
            "reports:read", "ml:read", "datasets:read",
            "images:read", "images:stats", "images:export",
            "training:read",
            "eval:read", "xai:read", "rpt:read", "inf:read", "optuna:read",
        ],
    },
]

PERMISSION_CATALOG: list[dict] = [
    ("dashboard:read", "dashboard", "Ver panel principal e indicadores"),
    ("users:read", "usuarios", "Consultar usuarios, roles y actividad"),
    ("users:write", "usuarios", "Crear, editar y desactivar usuarios"),
    ("producers:read", "productores", "Consultar productores"),
    ("producers:write", "productores", "Registrar y modificar productores"),
    ("plots:read", "lotes", "Consultar unidades productivas y lotes"),
    ("plots:write", "lotes", "Registrar y modificar unidades productivas y lotes"),
    ("events:read", "trazabilidad", "Consultar eventos de la cadena"),
    ("events:write", "trazabilidad", "Registrar y modificar eventos de la cadena"),
    ("documents:read", "documentos", "Consultar documentos y evidencias"),
    ("documents:write", "documentos", "Cargar y validar documentos"),
    ("risks:read", "riesgos", "Consultar evaluaciones de riesgo ambiental"),
    ("risks:write", "riesgos", "Ejecutar evaluaciones de riesgo ambiental"),
    ("risks:review", "riesgos", "Revisar y clasificar alertas de riesgo"),
    ("alerts:read", "alertas", "Consultar alertas generadas por IA"),
    ("alerts:write", "alertas", "Gestionar el ciclo de vida de las alertas"),
    ("qr:read", "qr", "Generar y consultar códigos QR de lotes"),
    ("reports:read", "reportes", "Consultar reportes generados"),
    ("reports:generate", "reportes", "Generar y exportar reportes"),
    ("ml:read", "modelos", "Consultar modelos, métricas y explicaciones"),
    ("ml:train", "modelos", "Entrenar y activar modelos de IA"),
    ("audit:read", "auditoria", "Consultar la bitácora de auditoría"),
    ("datasets:read", "datos", "Consultar el catálogo de fuentes de datos"),
    ("datasets:write", "datos", "Registrar y modificar fuentes de datos"),
    ("images:read", "imagenes", "Consultar datasets, imágenes y sus metadatos"),
    ("images:write", "imagenes", "Importar imágenes y editar metadatos"),
    ("images:validate", "imagenes", "Ejecutar la validación de grupos y calidad"),
    ("images:stats", "imagenes", "Calcular y consultar el análisis estadístico descriptivo"),
    ("images:export", "imagenes", "Exportar metadatos y reportes del análisis"),
    ("training:read", "entrenamiento", "Consultar experimentos, progreso y resultados"),
    ("training:write", "entrenamiento", "Crear, duplicar y cancelar experimentos de entrenamiento"),
    ("training:explain", "entrenamiento", "Generar explicaciones Grad-CAM e Integrated Gradients"),
    ("training:export", "entrenamiento", "Descargar reportes y checkpoints de los experimentos"),
    ("eval:read", "evaluacion", "Consultar evaluaciones, métricas, curvas y pruebas estadísticas"),
    ("eval:run", "evaluacion", "Crear evaluaciones y guardar el modelo recomendado"),
    ("eval:explain", "evaluacion", "Generar explicaciones XAI sobre predicciones evaluadas"),
    ("eval:export", "evaluacion", "Descargar reportes científicos de la evaluación"),
    ("xai:read", "explicabilidad", "Consultar explicaciones, mapas y métricas XAI"),
    ("xai:run", "explicabilidad", "Generar explicaciones y comparaciones"),
    ("xai:export", "explicabilidad", "Descargar reportes de explicabilidad"),
    ("rpt:read", "reportes5", "Consultar reportes, tablas, figuras e interpretaciones"),
    ("rpt:write", "reportes5", "Crear y regenerar reportes y editar interpretaciones"),
    ("rpt:export", "reportes5", "Exportar reportes a PDF, Word y Excel"),
    ("rpt:approve", "reportes5", "Aprobar reportes y cerrar su revision"),
    ("inf:read", "inferencia", "Consultar inferencias, severidad y fichas"),
    ("inf:run", "inferencia", "Ejecutar inferencias y pruebas de robustez"),
    ("inf:validate", "inferencia", "Registrar la validacion del especialista"),
    ("inf:admin", "inferencia", "Aprobar modelos y configurar criterios de severidad"),
    ("optuna:read", "optuna", "Consultar estudios, trials y visualizaciones"),
    ("optuna:run", "optuna", "Crear estudios y ejecutar optimizaciones"),
    ("optuna:export", "optuna", "Exportar resultados de optimizacion"),
    ("optuna:admin", "optuna", "Eliminar estudios y supervisar ejecuciones"),
    ("exports:generate", "exportacion", "Exportar tablas individuales a Excel"),
    ("maintenance:run", "mantenimiento", "Ejecutar el mantenimiento de datos y modelos"),
]

CROPS: tuple[str, ...] = ("cacao", "café", "palma aceitera", "arroz", "maíz", "papa", "quinua", "soya")

DEPARTMENTS: dict[str, list[str]] = {
    "Ucayali": ["Coronel Portillo", "Padre Abad", "Atalaya"],
    "San Martín": ["San Martín", "Lamas", "Moyobamba"],
    "Loreto": ["Maynas", "Alto Amazonas", "Ucayali"],
    "Huánuco": ["Leoncio Prado", "Huánuco", "Pachitea"],
    "Junín": ["Chanchamayo", "Satipo", "Jauja"],
    "Cusco": ["La Convención", "Calca", "Urubamba"],
    "Puno": ["Sandia", "Puno", "Carabaya"],
    "Lambayeque": ["Chiclayo", "Lambayeque", "Ferreñafe"],
    "La Libertad": ["Trujillo", "Sánchez Carrión", "Virú"],
    "Amazonas": ["Bagua", "Utcubamba", "Rodríguez de Mendoza"],
}

VERIFICATION_STATUS = ("pendiente", "verificado", "observado", "rechazado")
