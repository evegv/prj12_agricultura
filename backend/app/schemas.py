"""Esquemas Pydantic (validación de entrada y contrato de salida)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class Message(BaseModel):
    detail: str


# ---------------------------------------------------------------------------
# Autenticación y usuarios
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("La contraseña debe combinar letras y números")
        return v


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    module: str
    description: str


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    description: str
    permissions: list[PermissionOut] = []


class RoleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None = None
    created_at: datetime
    role: RoleBrief
    permissions: list[str] = []


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    role_id: int
    is_active: bool = True
    must_change_password: bool = True


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=3, max_length=160)
    role_id: int | None = None
    is_active: bool | None = None


# ---------------------------------------------------------------------------
# Productores
# ---------------------------------------------------------------------------
class ProducerBase(BaseModel):
    full_name: str = Field(min_length=3, max_length=200)
    doc_type: Literal["DNI", "RUC", "CE", "PASAPORTE"] = "DNI"
    doc_number: str = Field(min_length=6, max_length=24)
    phone: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    organization: str | None = Field(default=None, max_length=160)
    activity: str = Field(default="agricultura", max_length=80)
    address: str | None = Field(default=None, max_length=200)
    department: str = Field(max_length=80)
    province: str = Field(max_length=80)
    district: str = Field(max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    total_area_ha: float = Field(default=0, ge=0, le=1_000_000)
    status: Literal["activo", "inactivo", "suspendido"] = "activo"

    @field_validator("doc_number")
    @classmethod
    def _doc_clean(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not cleaned.replace("-", "").isalnum():
            raise ValueError("El documento solo admite letras, números y guiones")
        return cleaned

    @model_validator(mode="after")
    def _coords_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitud y longitud deben informarse juntas")
        return self


class ProducerCreate(ProducerBase):
    pass


class ProducerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=3, max_length=200)
    phone: str | None = None
    email: EmailStr | None = None
    organization: str | None = None
    activity: str | None = None
    address: str | None = None
    department: str | None = None
    province: str | None = None
    district: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    total_area_ha: float | None = Field(default=None, ge=0)
    status: Literal["activo", "inactivo", "suspendido"] | None = None


class ProducerOut(ProducerBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    created_at: datetime
    updated_at: datetime
    plots_count: int = 0
    farm_units_count: int = 0


# ---------------------------------------------------------------------------
# Unidades productivas y lotes
# ---------------------------------------------------------------------------
class FarmUnitBase(BaseModel):
    producer_id: int
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=3, max_length=160)
    department: str
    province: str
    district: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    total_area_ha: float = Field(default=0, ge=0)
    tenure_type: str = Field(default="propiedad", max_length=40)
    altitude_m: float | None = Field(default=None, ge=-100, le=7000)
    status: Literal["activo", "inactivo"] = "activo"


class FarmUnitCreate(FarmUnitBase):
    pass


class FarmUnitUpdate(BaseModel):
    name: str | None = None
    department: str | None = None
    province: str | None = None
    district: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    total_area_ha: float | None = Field(default=None, ge=0)
    tenure_type: str | None = None
    altitude_m: float | None = None
    status: Literal["activo", "inactivo"] | None = None


class FarmUnitOut(FarmUnitBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    producer_name: str | None = None
    plots_count: int = 0


class PlotBase(BaseModel):
    farm_unit_id: int
    code: str = Field(min_length=3, max_length=32)
    name: str = Field(min_length=3, max_length=160)
    crop: str = Field(min_length=2, max_length=80)
    variety: str | None = Field(default=None, max_length=80)
    area_ha: float = Field(gt=0, le=100_000)
    establishment_date: date | None = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    geometry_wkt: str | None = None
    status: Literal["activo", "en_descanso", "inactivo"] = "activo"
    harvest_year: int | None = Field(default=None, ge=1990, le=2100)

    @model_validator(mode="after")
    def _dates(self):
        if self.establishment_date and self.establishment_date > date.today():
            raise ValueError("La fecha de establecimiento no puede ser futura")
        return self


class PlotCreate(PlotBase):
    pass


class PlotUpdate(BaseModel):
    name: str | None = None
    crop: str | None = None
    variety: str | None = None
    area_ha: float | None = Field(default=None, gt=0)
    establishment_date: date | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geometry_wkt: str | None = None
    status: Literal["activo", "en_descanso", "inactivo"] | None = None
    verification_status: Literal["pendiente", "verificado", "observado", "rechazado"] | None = None
    harvest_year: int | None = None


class PlotOut(PlotBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    qr_token: str
    verification_status: str
    traceability_status: str
    created_at: datetime
    updated_at: datetime
    producer_id: int | None = None
    producer_name: str | None = None
    farm_unit_name: str | None = None
    district: str | None = None
    department: str | None = None
    events_count: int = 0
    documents_count: int = 0
    last_risk_level: str | None = None


# ---------------------------------------------------------------------------
# Eventos y documentos
# ---------------------------------------------------------------------------
class ChainEventBase(BaseModel):
    plot_id: int
    event_type: str
    event_date: date
    responsible: str = Field(min_length=3, max_length=160)
    location_name: str | None = Field(default=None, max_length=160)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    description: str | None = None
    quantity_kg: float | None = Field(default=None, ge=0)
    counterpart: str | None = Field(default=None, max_length=160)
    document_ref: str | None = Field(default=None, max_length=120)
    is_verified: bool = False

    @model_validator(mode="after")
    def _date(self):
        if self.event_date > date.today():
            raise ValueError("La fecha del evento no puede ser futura")
        return self


class ChainEventCreate(ChainEventBase):
    pass


class ChainEventUpdate(BaseModel):
    event_date: date | None = None
    responsible: str | None = None
    location_name: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    description: str | None = None
    quantity_kg: float | None = Field(default=None, ge=0)
    counterpart: str | None = None
    document_ref: str | None = None
    is_verified: bool | None = None


class ChainEventOut(ChainEventBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    plot_code: str | None = None


class DocumentBase(BaseModel):
    plot_id: int | None = None
    producer_id: int | None = None
    doc_type: str
    title: str = Field(min_length=3, max_length=200)
    issued_date: date | None = None
    expiry_date: date | None = None
    status: Literal["pendiente", "validado", "observado", "rechazado"] = "pendiente"
    notes: str | None = None

    @model_validator(mode="after")
    def _scope(self):
        if self.plot_id is None and self.producer_id is None:
            raise ValueError("El documento debe asociarse a un lote o a un productor")
        if self.issued_date and self.expiry_date and self.expiry_date < self.issued_date:
            raise ValueError("La fecha de vencimiento no puede ser anterior a la emisión")
        return self


class DocumentCreate(DocumentBase):
    pass


class DocumentUpdate(BaseModel):
    title: str | None = None
    status: Literal["pendiente", "validado", "observado", "rechazado"] | None = None
    issued_date: date | None = None
    expiry_date: date | None = None
    notes: str | None = None


class DocumentOut(DocumentBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    file_path: str | None = None
    file_sha256: str | None = None
    uploaded_by: int | None = None
    created_at: datetime
    updated_at: datetime
    plot_code: str | None = None


# ---------------------------------------------------------------------------
# Riesgos y alertas
# ---------------------------------------------------------------------------
class RiskFactor(BaseModel):
    code: str
    label: str
    value: float | str | bool | None = None
    weight: float
    contribution: float
    direction: Literal["aumenta", "reduce", "neutral"]
    explanation: str


class RiskAssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    plot_id: int
    plot_code: str | None = None
    assessed_at: datetime
    risk_level: str
    risk_score: float
    confidence: float
    factors: dict[str, Any] | list[Any] = {}
    evidence: dict[str, Any] = {}
    model_name: str
    model_version: str
    status: str
    reviewed_by: int | None = None
    reviewed_at: datetime | None = None
    reviewer_note: str | None = None


class RiskReview(BaseModel):
    status: Literal["confirmado", "descartado"]
    reviewer_note: str | None = Field(default=None, max_length=1000)


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    plot_id: int | None = None
    plot_code: str | None = None
    alert_type: str
    severity: str
    title: str
    description: str
    evidence: dict[str, Any] = {}
    model_name: str | None = None
    score: float | None = None
    status: str
    created_at: datetime
    resolved_at: datetime | None = None


class AlertUpdate(BaseModel):
    status: Literal["abierta", "en_revision", "resuelta", "descartada"]


# ---------------------------------------------------------------------------
# Auditoría, modelos y reportes
# ---------------------------------------------------------------------------
class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    occurred_at: datetime
    user_email: str | None
    module: str
    action: str
    operation_type: str
    entity: str | None
    entity_id: str | None
    ip_address: str | None
    result: str
    detail: str | None
    record_hash: str
    prev_hash: str | None


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    version: str
    algorithm: str
    family: str
    target: str
    is_active: bool
    trained_at: datetime
    metrics: dict[str, Any] = {}
    hyperparams: dict[str, Any] = {}
    features: list[Any] = []
    dataset_info: dict[str, Any] = {}
    artifact_path: str | None = None
    notes: str | None = None


class PredictionRequest(BaseModel):
    plot_id: int


class PredictionOut(BaseModel):
    plot_id: int
    plot_code: str
    model_name: str
    model_version: str
    inconsistency_probability: float
    risk_level: str
    risk_score: float
    confidence: float
    top_factors: list[RiskFactor] = []
    explanation: str
    limitations: str
    generated_at: datetime


class ReportRequest(BaseModel):
    kind: str
    fmt: Literal["pdf", "docx", "xlsx"] = "pdf"
    filters: dict[str, Any] = {}
    title: str | None = None


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    title: str
    fmt: str
    params: dict[str, Any] = {}
    file_path: str | None = None
    created_at: datetime


class VerifyQRResponse(BaseModel):
    valid: bool
    plot_code: str | None = None
    product: str | None = None
    origin: dict[str, Any] = {}
    traceability_status: str | None = None
    events: list[dict[str, Any]] = []
    documents: list[dict[str, Any]] = []
    risk_level: str | None = None
    issued_at: datetime | None = None
    integrity: str | None = None
    message: str


# ---------------------------------------------------------------------------
# Fuentes de datos (procedencia, licencia y calidad)
# ---------------------------------------------------------------------------
QualityStatus = Literal["verificado", "parcial", "pendiente", "referencia", "sintetico"]


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    provider: str
    source_type: str
    license: str
    license_url: str | None = None
    access_url: str | None = None
    download_date: date | None = None
    coverage_period: str | None = None
    variables: list[Any] = []
    records_count: int | None = None
    quality_status: str
    quality_notes: str | None = None
    update_frequency: str | None = None
    used_by_modules: list[Any] = []
    is_incorporated: bool
    created_at: datetime
    updated_at: datetime


class DatasetCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=4, max_length=160)
    provider: str = Field(min_length=3, max_length=160)
    source_type: Literal["real", "sintetico", "derivado", "referencia"]
    license: str = Field(min_length=3, max_length=200)
    license_url: str | None = Field(default=None, max_length=300)
    access_url: str | None = Field(default=None, max_length=300)
    download_date: date | None = None
    coverage_period: str | None = Field(default=None, max_length=80)
    variables: list[str] = []
    records_count: int | None = Field(default=None, ge=0)
    quality_status: QualityStatus = "pendiente"
    quality_notes: str | None = None
    update_frequency: str | None = Field(default=None, max_length=80)
    used_by_modules: list[str] = []
    is_incorporated: bool = False


class DatasetUpdate(BaseModel):
    name: str | None = None
    provider: str | None = None
    source_type: Literal["real", "sintetico", "derivado", "referencia"] | None = None
    license: str | None = None
    license_url: str | None = None
    access_url: str | None = None
    download_date: date | None = None
    coverage_period: str | None = None
    variables: list[str] | None = None
    records_count: int | None = Field(default=None, ge=0)
    quality_status: QualityStatus | None = None
    quality_notes: str | None = None
    update_frequency: str | None = None
    used_by_modules: list[str] | None = None
    is_incorporated: bool | None = None


class MaintenanceResult(BaseModel):
    traceability_updated: int
    plots_evaluated: int
    alerts_created: int
    alerts_closed: int
    started_at: datetime
    finished_at: datetime
    details: dict[str, Any] = {}


TokenResponse.model_rebuild()

