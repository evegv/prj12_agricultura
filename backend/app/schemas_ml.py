"""Esquemas Pydantic de la Fase 2 (entrenamiento de modelos)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Mode = Literal["auto", "manual"]
Device = Literal["cpu", "cuda", "auto"]
Strategy = Literal["head", "partial", "full"]
Splitter = Literal["auto", "stratified_group", "stratified"]
Objective = Literal["f1_macro", "balanced_accuracy", "accuracy", "roc_auc_ovr"]


class HyperparameterSpec(BaseModel):
    field: str | None = None
    space: Literal["float", "int", "categorical", "fixed"] = "float"
    value: Any = None
    low: float | None = None
    high: float | None = None
    log: bool = False
    choices: list[Any] | None = None


class TransferLearningConfig(BaseModel):
    use_pretrained: bool = True
    strategy: Strategy = "partial"
    unfreeze_blocks: int = Field(default=2, ge=0, le=10)
    backbone_lr_factor: float = Field(default=0.1, gt=0, le=1)
    head: str = "dropout_linear"


class AugmentationConfig(BaseModel):
    horizontal_flip: bool = True
    rotation: float = Field(default=10, ge=0, le=45)
    random_crop: bool = True
    color_jitter: float = Field(default=0.2, ge=0, le=1)
    normalize: bool = True


class ResourcesConfig(BaseModel):
    device: Device = "cpu"
    num_workers: int = Field(default=0, ge=0, le=8)
    mixed_precision: bool = False
    n_trials: int = Field(default=3, ge=1, le=100)
    checkpoint_dir: str = ""


class NestedCVConfig(BaseModel):
    outer_folds: int = Field(default=5, ge=2, le=10)
    inner_folds: int = Field(default=3, ge=2, le=10)
    splitter: Splitter = "auto"
    min_class_samples: int = Field(default=5, ge=1, le=1000)
    objective: Objective = "f1_macro"


class ExperimentCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    dataset_id: int = Field(gt=0)
    model: str = Field(min_length=3, max_length=60)
    mode: Mode = "auto"
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    hyperparameters: dict[str, HyperparameterSpec] | None = None
    transfer_learning: TransferLearningConfig | None = None
    augmentation: AugmentationConfig | None = None
    resources: ResourcesConfig | None = None
    nested_cv: NestedCVConfig | None = None


class DuplicateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=160)


class ExplainRequest(BaseModel):
    image_uid: str | None = Field(default=None, description="UID de la imagen; si falta, se elige una al azar del fold")
    outer_fold: int | None = Field(default=None, ge=1, le=10)
    method: Literal["grad_cam", "integrated_gradients"] = "grad_cam"


class ExperimentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str
    dataset_id: int
    model_code: str
    status: str
    stage_detail: str
    progress: float
    total_outer_folds: int
    trials_per_fold: int
    seed: int
    error_message: str
    duration_s: float
