"""Sembrado de datos de demostración de SYMOS.

IMPORTANTE: todos los registros generados aquí son **sintéticos** y se marcan
como demostrativos. La estructura es idéntica a la que usarán los datos reales,
de modo que el reemplazo por un conjunto piloto no exige cambios de arquitectura.

Uso:
    python -m app.seed_demo            # crea datos si la base está vacía
    python -m app.seed_demo --force    # recrea los datos de demostración
"""
from __future__ import annotations

import argparse
import math
import random
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from app.core.constants import (
    DOCUMENT_TYPES,
    EVENT_TYPES,
    PERMISSION_CATALOG,
    ROLE_DEFINITIONS,
)
from app.core.db import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models import (
    ChainEvent,
    DatasetSource,
    Document,
    DocumentHistory,
    FarmUnit,
    ForestLossRecord,
    Permission,
    Plot,
    Producer,
    ProtectedArea,
    Role,
    RolePermission,
    User,
)

SEED = 20241031
rng = random.Random(SEED)

DEMO_USERS = [
    ("admin@symos.pe", "Ana Lucía Ríos Campos", "admin_general", "Symos.Admin2025"),
    ("plataforma@symos.pe", "Carlos Mendoza Vela", "admin_plataforma", "Symos.Plataforma2025"),
    ("auditor@symos.pe", "Rosa Elena Tuesta Silva", "auditor", "Symos.Auditor2025"),
    ("ambiental@symos.pe", "Jorge Luis Panduro Ruiz", "analista_ambiental", "Symos.Ambiental2025"),
    ("produccion@symos.pe", "María Fernanda Cárdenas Loayza", "responsable_produccion", "Symos.Produccion2025"),
    ("productor@symos.pe", "Herminio Salazar Yumbato", "productor", "Symos.Productor2025"),
    ("consultor@symos.pe", "Diego Alonso Ferreyra Pinto", "consultor", "Symos.Consultor2025"),
]

# Zonas productivas reales (coordenadas aproximadas de la capital distrital)
ZONES = [
    {"department": "Ucayali", "province": "Coronel Portillo", "district": "Campo Verde", "lat": -8.4833, "lon": -74.8000, "loss_factor": 1.00, "altitude": 220},
    {"department": "Ucayali", "province": "Coronel Portillo", "district": "Yarinacocha", "lat": -8.3500, "lon": -74.5833, "loss_factor": 0.85, "altitude": 180},
    {"department": "Ucayali", "province": "Padre Abad", "district": "Aguaytía", "lat": -9.0333, "lon": -75.5000, "loss_factor": 0.70, "altitude": 260},
    {"department": "San Martín", "province": "San Martín", "district": "Tarapoto", "lat": -6.4833, "lon": -76.3667, "loss_factor": 0.80, "altitude": 350},
    {"department": "San Martín", "province": "Lamas", "district": "Lamas", "lat": -6.4167, "lon": -76.5333, "loss_factor": 0.60, "altitude": 814},
    {"department": "San Martín", "province": "Moyobamba", "district": "Moyobamba", "lat": -6.0333, "lon": -76.9667, "loss_factor": 0.55, "altitude": 860},
    {"department": "Loreto", "province": "Maynas", "district": "Punchana", "lat": -3.7333, "lon": -73.2500, "loss_factor": 0.95, "altitude": 106},
    {"department": "Loreto", "province": "Alto Amazonas", "district": "Yurimaguas", "lat": -5.9000, "lon": -76.0833, "loss_factor": 0.75, "altitude": 130},
    {"department": "Huánuco", "province": "Leoncio Prado", "district": "Rupa-Rupa", "lat": -9.2833, "lon": -75.9833, "loss_factor": 0.78, "altitude": 660},
    {"department": "Junín", "province": "Satipo", "district": "Satipo", "lat": -11.2500, "lon": -74.6333, "loss_factor": 0.66, "altitude": 630},
    {"department": "Junín", "province": "Chanchamayo", "district": "Pichanaqui", "lat": -10.9167, "lon": -74.8667, "loss_factor": 0.58, "altitude": 525},
    {"department": "Cusco", "province": "La Convención", "district": "Santa Ana", "lat": -12.8667, "lon": -72.6833, "loss_factor": 0.72, "altitude": 950},
    {"department": "Puno", "province": "Sandia", "district": "Sandia", "lat": -14.2833, "lon": -69.4333, "loss_factor": 0.30, "altitude": 2100},
    {"department": "Lambayeque", "province": "Chiclayo", "district": "Monsefú", "lat": -6.8667, "lon": -79.8667, "loss_factor": 0.05, "altitude": 15},
    {"department": "La Libertad", "province": "Trujillo", "district": "Virú", "lat": -8.4167, "lon": -78.7500, "loss_factor": 0.06, "altitude": 80},
    {"department": "Amazonas", "province": "Bagua", "district": "La Peca", "lat": -5.6167, "lon": -78.4333, "loss_factor": 0.45, "altitude": 900},
]

PROTECTED_AREAS = [
    ("Parque Nacional Sierra del Divisor", "Parque Nacional", "Ucayali", -7.2000, -74.0000, 60),
    ("Parque Nacional Cordillera Azul", "Parque Nacional", "San Martín", -7.5000, -75.9000, 70),
    ("Reserva Comunal El Sira", "Reserva Comunal", "Ucayali", -9.4000, -74.6000, 45),
    ("Reserva Nacional Pacaya Samiria", "Reserva Nacional", "Loreto", -4.9000, -74.4000, 70),
    ("Bosque de Protección Alto Mayo", "Bosque de Protección", "San Martín", -5.7500, -77.6000, 35),
    ("Santuario Nacional Megantoni", "Santuario Nacional", "Cusco", -11.9000, -72.9000, 40),
    ("Reserva Nacional Tambopata", "Reserva Nacional", "Madre de Dios", -12.8300, -69.2800, 55),
    ("Parque Nacional Río Abiseo", "Parque Nacional", "San Martín", -7.3000, -77.1000, 40),
]

CROPS = ["cacao", "café", "palma aceitera", "arroz", "maíz", "papa", "quinua", "soya"]
ORGANIZATIONS = [
    "Cooperativa Agraria Industrial Naranjillo",
    "Asociación de Productores de Cacao VRAEM",
    "Cooperativa Cafetalera Selva Alta",
    "Asociación Agropecuaria Río Shanusi",
    "Empresa Comunitaria Bosques del Ucayali",
    None,
]

FIRST_NAMES = "José María Carlos Rosa Ana Luis Elena Pedro Lucía Jorge Carmen Miguel Sofía Raúl Teresa Wilmer Yolanda Hernán Gladys Édgar".split()
LAST_NAMES = [
    "Quispe", "Yumbato", "Ríos", "Paredes", "Tananta", "Flores", "Sangama", "Huamán",
    "Vásquez", "Mendoza", "Cárdenas", "Amasifuén", "Tuanuibe", "Pinedo", "Rengifo",
    "Chávez", "Salazar", "Panduro", "Zegarra", "Lozano",
]

#: Catálogo de fuentes de datos (sección 5 del prompt maestro).
#: Cada entrada declara procedencia, licencia, cobertura, variables y calidad.
DATASETS = [
    {
        "code": "symos-seed",
        "name": "Registros operativos de demostración SYMOS",
        "provider": "Generado por el equipo SYMOS (script determinista, semilla 20241031)",
        "source_type": "sintetico",
        "license": "Uso interno del proyecto, fines demostrativos",
        "license_url": None,
        "access_url": "backend/app/seed_demo.py",
        "download_date": None,
        "coverage_period": "2021-01-01 a 2026-12-31 (fechas simuladas)",
        "variables": [
            "productor (48)", "unidad productiva (61)", "lote (170)", "evento de cadena (1196)",
            "documento (474)", "coordenadas WGS84", "área (ha)", "cultivo",
        ],
        "records_count": 170,
        "quality_status": "sintetico",
        "quality_notes": (
            "Datos generados con distribuciones realistas por distrito y cadena de eventos "
            "coherente. No corresponden a productores reales ni a lotes existentes."
        ),
        "update_frequency": "Bajo demanda (python -m app.seed_demo)",
        "used_by_modules": ["productores", "unidades", "lotes", "trazabilidad", "documentos", "riesgos"],
        "is_incorporated": True,
    },
    {
        "code": "geobosques",
        "name": "Pérdida de cobertura forestal por distrito (GeoBosques)",
        "provider": "Ministerio del Ambiente — Programa Nacional de Conservación de Bosques (PNCB)",
        "source_type": "referencia",
        "license": "Datos abiertos del Estado peruano (consulta de atribución a la fuente)",
        "license_url": "https://www.gob.pe/minam",
        "access_url": "https://geobosques.minam.gob.pe/",
        "download_date": None,
        "coverage_period": "2018-2024 (estructura anual por distrito)",
        "variables": ["departamento", "provincia", "distrito", "año", "pérdida (ha)", "cobertura remanente (ha)"],
        "records_count": 112,
        "quality_status": "referencia",
        "quality_notes": (
            "Capa de REFERENCIA con la estructura oficial: los valores son demostrativos. "
            "La integración real requiere descargar la serie por distrito y sustituir los registros; "
            "el motor de riesgo y los modelos no requieren cambios."
        ),
        "update_frequency": "Anual (según publicación oficial)",
        "used_by_modules": ["riesgos ambientales", "modelos de IA", "reportes"],
        "is_incorporated": False,
    },
    {
        "code": "sernanp-anp",
        "name": "Áreas naturales protegidas y buffer de referencia",
        "provider": "SERNANP — Servicio Nacional de Áreas Naturales Protegidas por el Estado",
        "source_type": "referencia",
        "license": "Datos abiertos del Estado peruano (consulta de atribución a la fuente)",
        "license_url": "https://www.gob.pe/sernanp",
        "access_url": "https://geo.sernanp.gob.pe/",
        "download_date": None,
        "coverage_period": "Vigencia actual de las ANP (8 áreas de referencia)",
        "variables": ["nombre", "categoría", "departamento", "latitud", "longitud", "radio de buffer (km)"],
        "records_count": 8,
        "quality_status": "referencia",
        "quality_notes": (
            "Se usan centroides y buffer circular como aproximación; la geometría oficial permitiría "
            "intersecciones exactas al activar PostGIS (migración 002)."
        ),
        "update_frequency": "Anual o ante creación de nuevas ANP",
        "used_by_modules": ["riesgos ambientales", "mapa geoespacial"],
        "is_incorporated": False,
    },
    {
        "code": "midagri-cadenas",
        "name": "Referencia metodológica de cadenas productivas (MIDAGRI)",
        "provider": "Ministerio de Desarrollo Agrario y Riego",
        "source_type": "referencia",
        "license": "Datos abiertos del Estado peruano (consulta de atribución a la fuente)",
        "license_url": "https://www.gob.pe/midagri",
        "access_url": "https://www.gob.pe/midagri",
        "download_date": None,
        "coverage_period": "No aplica (documento metodológico)",
        "variables": ["cultivo", "cadena productiva", "departamento productor"],
        "records_count": None,
        "quality_status": "referencia",
        "quality_notes": (
            "Se utiliza como marco de referencia para cultivos y territorios; no se ha cargado "
            "ningún padrón oficial de productores."
        ),
        "update_frequency": "No aplica",
        "used_by_modules": ["catálogos", "reportes"],
        "is_incorporated": False,
    },
    {
        "code": "sentinel-2",
        "name": "Imágenes satelitales Sentinel-2 (NDVI por lote)",
        "provider": "Copernicus / Agencia Espacial Europea (ESA)",
        "source_type": "real",
        "license": "Copernicus Data Policy: uso libre con atribución",
        "license_url": "https://sentinel.esa.int/documents/247904/690755/Sentinel_Data_Legal_Notice",
        "access_url": "https://dataspace.copernicus.eu/",
        "download_date": None,
        "coverage_period": "Serie completa desde 2015 (no descargada en esta entrega)",
        "variables": ["NDVI", "NDWI", "reflectancia de bandas", "serie temporal por polígono"],
        "records_count": 0,
        "quality_status": "pendiente",
        "quality_notes": (
            "NO INCORPORADO. Requiere descarga por polígono, corrección atmosférica y cálculo de "
            "índices; la tabla de características está preparada para añadir NDVI sin rediseño."
        ),
        "update_frequency": "Cada 5 días (paso del satélite)",
        "used_by_modules": ["riesgos ambientales (previsto)"],
        "is_incorporated": False,
    },
]



def seed_reference_data(db) -> None:
    seed_datasets(db)
    if db.execute(select(func.count(ProtectedArea.id))).scalar_one() == 0:
        for name, category, dept, lat, lon, radius in PROTECTED_AREAS:
            db.add(
                ProtectedArea(
                    name=name, category=category, department=dept,
                    latitude=round(lat, 6), longitude=round(lon, 6), radius_km=radius,
                    source="SERNANP (referencia demostrativa)",
                )
            )
    if db.execute(select(func.count(ForestLossRecord.id))).scalar_one() == 0:
        for zone in ZONES:
            base_loss = 60 + 520 * zone["loss_factor"]
            cover = 8000 + 42000 * zone["loss_factor"]
            for offset, year in enumerate(range(2018, 2025)):
                trend = 1 + 0.06 * offset
                noise = rng.uniform(0.85, 1.18)
                loss = round(base_loss * trend * noise, 1)
                db.add(
                    ForestLossRecord(
                        department=zone["department"],
                        province=zone["province"],
                        district=zone["district"],
                        year=year,
                        loss_ha=loss,
                        forest_cover_ha=round(max(cover - offset * loss, 500), 1),
                        source="GeoBosques / PNCB (referencia demostrativa)",
                    )
                )
    db.commit()


def seed_datasets(db) -> int:
    """Registra el catálogo de fuentes de datos si aún no existe."""
    existing = {
        code for (code,) in db.execute(select(DatasetSource.code)).all()
    }
    created = 0
    for entry in DATASETS:
        if entry["code"] in existing:
            continue
        db.add(DatasetSource(**entry))
        created += 1
    if created:
        db.commit()
    return created


def sync_catalog(db) -> dict[str, int]:
    """Upsert idempotente de permisos y su asignación a los roles del sistema.

    Permite incorporar nuevos permisos (por ejemplo al añadir un módulo) sin
    recrear la base ni perder asignaciones personalizadas.
    """
    permissions = {
        permission.code: permission
        for permission in db.execute(select(Permission)).scalars()
    }
    created = 0
    for code, module, description in PERMISSION_CATALOG:
        if code not in permissions:
            permission = Permission(code=code, module=module, description=description)
            db.add(permission)
            db.flush()
            permissions[code] = permission
            created += 1
    db.commit()

    roles = {role.code: role for role in db.execute(select(Role)).scalars()}
    linked = 0
    for definition in ROLE_DEFINITIONS:
        role = roles.get(definition["code"])
        if role is None:
            continue
        assigned = {
            link.permission_id
            for link in db.execute(
                select(RolePermission).where(RolePermission.role_id == role.id)
            ).scalars()
        }
        codes = list(permissions) if "*" in definition["permissions"] else definition["permissions"]
        for code in codes:
            permission = permissions.get(code)
            if permission is None or permission.id in assigned:
                continue
            db.add(RolePermission(role_id=role.id, permission_id=permission.id))
            linked += 1
    db.commit()
    return {"permissions_created": created, "links_created": linked}


def seed_roles_and_users(db) -> None:
    if db.execute(select(func.count(Role.id))).scalar_one() == 0:
        permissions = {}
        for code, module, description in PERMISSION_CATALOG:
            permission = Permission(code=code, module=module, description=description)
            db.add(permission)
            permissions[code] = permission
        db.flush()
        for definition in ROLE_DEFINITIONS:
            role = Role(
                code=definition["code"],
                name=definition["name"],
                description=definition["description"],
                is_system=True,
            )
            db.add(role)
            db.flush()
            codes = (
                list(permissions)
                if "*" in definition["permissions"]
                else definition["permissions"]
            )
            for code in codes:
                if code in permissions:
                    db.add(RolePermission(role_id=role.id, permission_id=permissions[code].id))
        db.commit()

    if db.execute(select(func.count(User.id))).scalar_one() == 0:
        roles = {role.code: role for role in db.execute(select(Role)).scalars()}
        for email, full_name, role_code, password in DEMO_USERS:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(password),
                    role_id=roles[role_code].id,
                    is_active=True,
                    must_change_password=True,
                )
            )
        db.commit()


def _plot_polygon(lat: float, lon: float, area_ha: float) -> str:
    side_km = math.sqrt(max(area_ha, 0.2) * 0.01)  # 1 ha = 0.01 km²
    dlat = side_km / 111.32
    dlon = side_km / (111.32 * max(0.2, math.cos(math.radians(lat))))
    corners = [
        (lat - dlat / 2, lon - dlon / 2),
        (lat - dlat / 2, lon + dlon / 2),
        (lat + dlat / 2, lon + dlon / 2),
        (lat + dlat / 2, lon - dlon / 2),
        (lat - dlat / 2, lon - dlon / 2),
    ]
    coords = ", ".join(f"{lon:.6f} {lat2:.6f}" for lat2, lon in corners)
    return f"POLYGON (({coords}))"


def seed_operational_data(db) -> None:
    if db.execute(select(func.count(Producer.id))).scalar_one() > 0:
        return
    roles = {role.code: role for role in db.execute(select(Role)).scalars()}
    producer_role = roles["productor"]
    operator = db.execute(select(User).where(User.role_id == roles["responsable_produccion"].id)).scalars().first()

    producer_total = 48
    for index in range(producer_total):
        zone = ZONES[index % len(ZONES)]
        full_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} {rng.choice(LAST_NAMES)}"
        doc_number = f"{rng.randint(10000000, 79999999)}"
        farm_units_count = rng.choice([1, 1, 2])
        producer = Producer(
            code=f"PRD-{index + 1:04d}",
            full_name=full_name,
            doc_type="DNI",
            doc_number=doc_number,
            phone=f"9{rng.randint(10000000, 99999999)}",
            email=f"productor{index + 1:03d}@correo-demo.pe",
            organization=rng.choice(ORGANIZATIONS),
            activity=rng.choice(["agricultura", "agroforestería", "agricultura familiar"]),
            address=f"Caserío {rng.choice(['Nueva Esperanza', 'Alto Purús', 'San Juan', 'El Porvenir', 'Buenos Aires'])}, km {rng.randint(2, 42)}",
            department=zone["department"],
            province=zone["province"],
            district=zone["district"],
            latitude=round(zone["lat"] + rng.uniform(-0.05, 0.05), 6),
            longitude=round(zone["lon"] + rng.uniform(-0.05, 0.05), 6),
            total_area_ha=round(rng.uniform(4, 42), 2),
            status="activo",
            created_by=operator.id if operator else None,
        )
        db.add(producer)
        db.flush()

        for unit_index in range(farm_units_count):
            unit_lat = zone["lat"] + rng.uniform(-0.045, 0.045)
            unit_lon = zone["lon"] + rng.uniform(-0.045, 0.045)
            farm_unit = FarmUnit(
                producer_id=producer.id,
                code=f"UP-{index + 1:03d}-{unit_index + 1}",
                name=f"Unidad productiva {rng.choice(['La Esperanza', 'El Mirador', 'San Isidro', 'Santa Rosa', 'Nueva Alianza'])} {unit_index + 1}",
                department=zone["department"],
                province=zone["province"],
                district=zone["district"],
                latitude=round(unit_lat, 6),
                longitude=round(unit_lon, 6),
                total_area_ha=round(rng.uniform(2, 20), 2),
                tenure_type=rng.choice(["propiedad", "posesion", "arrendamiento", "comunidad"]),
                altitude_m=round(zone["altitude"] + rng.uniform(-90, 90), 1),
                status="activo",
            )
            db.add(farm_unit)
            db.flush()

            plot_count = rng.choice([2, 2, 3, 4])
            for plot_index in range(plot_count):
                plot_lat = unit_lat + rng.uniform(-0.02, 0.02)
                plot_lon = unit_lon + rng.uniform(-0.02, 0.02)
                area = round(rng.uniform(0.4, 8.5), 2)
                harvest_year = rng.choice([2022, 2023, 2024, 2024, 2025])
                crop = rng.choice(CROPS) if zone["altitude"] < 1600 else rng.choice(["papa", "quinua", "maíz"])
                plot = Plot(
                    farm_unit_id=farm_unit.id,
                    code=f"LOTE-{index + 1:03d}-{unit_index + 1}{plot_index + 1}",
                    name=f"Lote {plot_index + 1} {crop}",
                    crop=crop,
                    variety=rng.choice([None, "CCN-51", "Criollo", "Tipo Común", "INIAP-101"]),
                    area_ha=area,
                    establishment_date=date(harvest_year - 1, rng.randint(1, 12), rng.randint(1, 27)),
                    latitude=round(plot_lat, 6),
                    longitude=round(plot_lon, 6),
                    geometry_wkt=_plot_polygon(plot_lat, plot_lon, area),
                    status="activo",
                    verification_status=rng.choices(
                        ["pendiente", "verificado", "observado"], weights=[25, 60, 15]
                    )[0],
                    qr_token=f"SYMOS-{index + 1:03d}-{unit_index + 1}{plot_index + 1}-{rng.getrandbits(40):010x}",
                    harvest_year=harvest_year,
                )
                db.add(plot)
                db.flush()
                _seed_events(db, plot, harvest_year, operator)
                _seed_documents(db, plot, producer, operator)
    db.commit()


def _seed_events(db, plot: Plot, harvest_year: int, operator: User | None) -> None:
    """Genera una cadena de eventos con calidad variable (datos demostrativos)."""
    quality = rng.random()
    base = date(harvest_year - 1, rng.randint(2, 6), rng.randint(1, 25))
    chain = ["preparacion_terreno", "siembra", "aplicacion_insumos", "mantenimiento", "cosecha"]
    if quality > 0.25:
        chain.append("almacenamiento")
    if quality > 0.35:
        chain.append("transporte")
    if quality > 0.55:
        chain.append("comercializacion")
    if quality > 0.85:
        chain.append("transferencia")

    current = base
    quantities = {}
    for event_type in chain:
        current = current + timedelta(days=rng.randint(12, 75))
        qty = None
        if event_type == "cosecha":
            qty = round(plot.area_ha * rng.uniform(400, 1400), 2)
            quantities["cosecha"] = qty
        elif event_type == "comercializacion":
            base_qty = quantities.get("cosecha", plot.area_ha * 900)
            qty = round(base_qty * rng.uniform(0.72, 1.0), 2)
        unverified = rng.random() < (0.55 if quality < 0.4 else 0.18)
        db.add(
            ChainEvent(
                plot_id=plot.id,
                event_type=event_type,
                event_date=current,
                responsible=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                location_name=f"{plot.name} - {rng.choice(['parcela', 'centro de acopio', 'planta local'])}",
                latitude=round(float(plot.latitude) + rng.uniform(-0.008, 0.008), 6),
                longitude=round(float(plot.longitude) + rng.uniform(-0.008, 0.008), 6),
                description=f"Registro de {EVENT_TYPES[event_type].lower()} demostrativo",
                quantity_kg=qty,
                counterpart=rng.choice([None, "Acopiador local", "Cooperativa", "Planta procesadora"]),
                document_ref=f"DOC-{rng.randint(1000, 9999)}" if rng.random() > 0.4 else None,
                is_verified=not unverified,
                created_by=operator.id if operator else None,
            )
        )
    # Inconsistencia ocasional: cosecha anterior a la siembra
    if rng.random() < 0.07:
        db.add(
            ChainEvent(
                plot_id=plot.id,
                event_type="comercializacion",
                event_date=base + timedelta(days=rng.randint(5, 40)),
                responsible="Registro sin verificación",
                location_name="Dato con fecha inconsistente",
                description="Evento demostrativo con fecha anterior a la siembra (inconsistencia intencional)",
                quantity_kg=round(plot.area_ha * 100, 2),
                is_verified=False,
                created_by=operator.id if operator else None,
            )
        )


def _seed_documents(db, plot: Plot, producer: Producer, operator: User | None) -> None:
    quality = rng.random()
    doc_types = ["origen"]
    if quality > 0.2:
        doc_types.append("propiedad")
    if quality > 0.5:
        doc_types.append("ambiental")
    if quality > 0.7:
        doc_types.append("certificado")
    if quality > 0.85:
        doc_types.append("fotografia")
    today = date.today()
    for doc_type in doc_types:
        # Emisión reciente y vigencia plurianual: una minoría queda vencida, lo que
        # reproduce el caso real de documentación desactualizada sin distorsionar el EDA.
        issued = today - timedelta(days=rng.randint(20, 700))
        validity = rng.choice([180, 365, 730, 1095, 1460, 1825])
        status = rng.choices(["pendiente", "validado", "observado", "rechazado"], weights=[30, 55, 10, 5])[0]
        document = Document(
            plot_id=plot.id,
            producer_id=producer.id,
            doc_type=doc_type,
            title=f"{DOCUMENT_TYPES[doc_type]} — {plot.code}",
            issued_date=issued,
            expiry_date=issued + timedelta(days=validity),
            status=status,
            version=1,
            notes="Documento demostrativo (sin archivo adjunto)",
            uploaded_by=operator.id if operator else None,
        )
        db.add(document)
        db.flush()
        db.add(
            DocumentHistory(
                document_id=document.id,
                version=1,
                status=status,
                changed_by=operator.id if operator else None,
                note="Carga inicial de demostración",
            )
        )


def update_traceability(db) -> int:
    """Recalcula el estado de trazabilidad con la MISMA lógica que la API.

    Se delega en `compute_traceability` para que el sembrado y el servicio no
    discrepen (por ejemplo, al considerar documentos vencidos).
    """
    from app.services.traceability import compute_traceability

    plots = db.execute(select(Plot)).scalars().all()
    updated = 0
    for plot in plots:
        status, _ = compute_traceability(plot)
        if plot.traceability_status != status:
            plot.traceability_status = status
            updated += 1
    db.commit()
    return updated


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)


def seed_all(force: bool = False) -> dict[str, int]:
    create_schema()
    with SessionLocal() as db:
        if force:
            for model in (
                ChainEvent, DocumentHistory, Document, Plot, FarmUnit, Producer,
            ):
                db.execute(model.__table__.delete())
            db.commit()
        seed_reference_data(db)
        seed_roles_and_users(db)
        catalog = sync_catalog(db)
        seed_operational_data(db)
        counts = {
            "protected_areas": db.execute(select(func.count(ProtectedArea.id))).scalar_one(),
            "forest_records": db.execute(select(func.count(ForestLossRecord.id))).scalar_one(),
            "dataset_sources": db.execute(select(func.count(DatasetSource.id))).scalar_one(),
            "users": db.execute(select(func.count(User.id))).scalar_one(),
            "producers": db.execute(select(func.count(Producer.id))).scalar_one(),
            "farm_units": db.execute(select(func.count(FarmUnit.id))).scalar_one(),
            "plots": db.execute(select(func.count(Plot.id))).scalar_one(),
            "events": db.execute(select(func.count(ChainEvent.id))).scalar_one(),
            "documents": db.execute(select(func.count(Document.id))).scalar_one(),
        }
        counts["traceability_updated"] = update_traceability(db)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Siembra datos de demostración de SYMOS")
    parser.add_argument("--force", action="store_true", help="Recrea productores, lotes y eventos")
    args = parser.parse_args()
    counts = seed_all(force=args.force)
    print("Datos de demostración disponibles:")
    for key, value in counts.items():
        print(f"  {key:>22}: {value}")
    print("\nUsuarios (cambiar contraseña en el primer ingreso):")
    for email, _, role_code, _ in DEMO_USERS:
        print(f"  {email:<28} rol={role_code}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
