"""Pruebas de la Fase 7: espacio de búsqueda, analítica, exportación y ejecución.

Los estudios de prueba se crean en memoria de Optuna: no requieren base de datos ni servidor.
El flujo HTTP se prueba en tests/smoke_fase7.py.
"""
from __future__ import annotations

from pathlib import Path

import optuna
import pytest

from app.optuna_ui import analytics, exports, runner, space as space_module


@pytest.fixture()
def tmp_dir():
    import shutil
    import uuid

    base = Path(__file__).resolve().parent / ".tmp_fase7" / uuid.uuid4().hex
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield base
    finally:
        shutil.rmtree(base, ignore_errors=True)


def _space() -> list[dict]:
    return [
        {"name": "learning_rate", "param_type": "log_float", "low": 0.0001, "high": 0.01},
        {"name": "batch_size", "param_type": "categorical", "choices": [8, 16, 32]},
        {"name": "epochs", "param_type": "int", "low": 1, "high": 5},
        {"name": "dropout", "param_type": "float", "low": 0.0, "high": 0.5},
    ]


def _study_with_trials(count: int = 8) -> optuna.Study:
    storage = optuna.storages.InMemoryStorage()
    study = optuna.create_study(study_name="prueba", storage=storage, direction="maximize")

    def objective(trial):
        lr = trial.suggest_float("learning_rate", 1e-4, 1e-2, log=True)
        batch = trial.suggest_categorical("batch_size", [8, 16, 32])
        epochs = trial.suggest_int("epochs", 1, 5)
        dropout = trial.suggest_float("dropout", 0.0, 0.5)
        return 0.8 - abs(lr - 0.001) * 10 - abs(batch - 16) / 100 - abs(epochs - 3) / 20 + dropout * 0.01

    study.optimize(objective, n_trials=count)
    return study


# ---------------------------------------------------------------------------
# Espacio de búsqueda
# ---------------------------------------------------------------------------
def test_validacion_correcta():
    assert space_module.validate_space(_space()) == []


def test_detecta_rango_invertido():
    errors = space_module.validate_space([{"name": "x", "param_type": "float", "low": 1, "high": 0}])
    assert any("mínimo debe ser menor" in error for error in errors)


def test_detecta_log_no_positivo():
    errors = space_module.validate_space([{"name": "lr", "param_type": "log_float", "low": 0, "high": 1}])
    assert any("mayores que cero" in error for error in errors)


def test_detecta_categorico_insuficiente():
    errors = space_module.validate_space([{"name": "opt", "param_type": "categorical", "choices": ["a"]}])
    assert any("al menos dos opciones" in error for error in errors)


def test_detecta_nombres_duplicados():
    errors = space_module.validate_space([
        {"name": "x", "param_type": "int", "low": 1, "high": 2},
        {"name": "x", "param_type": "int", "low": 3, "high": 4},
    ])
    assert any("más de una vez" in error for error in errors)


def test_detecta_condicion_inexistente():
    errors = space_module.validate_space([
        {"name": "a", "param_type": "int", "low": 1, "high": 3, "condition_param": "zzz", "condition_value": "1"},
    ])
    assert any("depende de" in error for error in errors)


def test_detecta_condicion_sobre_no_categorico():
    errors = space_module.validate_space([
        {"name": "a", "param_type": "int", "low": 1, "high": 3},
        {"name": "b", "param_type": "int", "low": 1, "high": 3, "condition_param": "a", "condition_value": "1"},
    ])
    assert any("debe ser categórico" in error for error in errors)


def test_sampler_cmaes_rechaza_categoricos():
    issues = space_module.check_sampler_compatibility("cmaes", _space())
    assert any("categórico" in issue for issue in issues)
    assert space_module.check_sampler_compatibility("tpe", _space()) == []


def test_rejilla_explicita():
    grid = space_module.grid_space(_space())
    assert grid["learning_rate"][0] == pytest.approx(0.0001)
    assert grid["batch_size"] == [8, 16, 32]
    assert len(grid["epochs"]) == 3


def test_suggest_respeta_condiciones():
    params = [
        {"name": "usar_dropout", "param_type": "categorical", "choices": ["si", "no"]},
        {"name": "dropout", "param_type": "float", "low": 0.1, "high": 0.5,
         "condition_param": "usar_dropout", "condition_value": "si"},
    ]
    study = optuna.create_study(storage=optuna.storages.InMemoryStorage())
    seen_without = 0

    def objective(trial):
        nonlocal seen_without
        values = space_module.suggest(trial, params)
        if values["usar_dropout"] == "no":
            seen_without += 1
            assert "dropout" not in values
        else:
            assert "dropout" in values
        return 0.0

    study.optimize(objective, n_trials=6)
    assert seen_without >= 1


# ---------------------------------------------------------------------------
# Analítica
# ---------------------------------------------------------------------------
def test_estadisticas():
    study = _study_with_trials(8)
    result = analytics.stats(study)
    assert result["complete"] == 8
    assert result["best_value"] is not None
    assert result["worst_value"] <= result["best_value"]
    assert result["mean"] is not None
    assert result["std"] is not None
    assert result["best_trial"] is not None


def test_historia_y_mejor_acumulado():
    study = _study_with_trials(6)
    result = analytics.history(study)
    assert result["available"] is True
    assert len(result["series"]) == 6
    bests = [row["best"] for row in result["series"]]
    assert all(bests[index] >= bests[index - 1] - 1e-9 for index in range(1, len(bests)))
    assert bests[-1] == pytest.approx(result["best"], abs=1e-6)


def test_importancia():
    study = _study_with_trials(10)
    result = analytics.importance(study, _space())
    assert result["available"] is True
    assert len(result["items"]) >= 3
    assert all(0 <= row["importance"] <= 1.5 for row in result["items"])


def test_importancia_insuficiente():
    study = _study_with_trials(2)
    result = analytics.importance(study, _space())
    assert result["available"] is False
    assert "4 trials" in result["reason"]


def test_coordenadas_paralelas():
    study = _study_with_trials(6)
    result = analytics.parallel_coordinates(study, _space())
    assert result["available"] is True
    assert len(result["rows"]) == 6
    assert "learning_rate" in result["params"]


def test_dispersion_y_contorno():
    study = _study_with_trials(10)
    scatter = analytics.scatter(study, "learning_rate")
    assert scatter["available"] is True
    contour = analytics.contour(study, "learning_rate", "epochs")
    assert contour["available"] is True
    assert len(contour["grid"]) == len(contour["y_edges"]) - 1


def test_contorno_insuficiente():
    study = _study_with_trials(3)
    result = analytics.contour(study, "learning_rate", "epochs")
    assert result["available"] is False


def test_edf_y_ranking():
    study = _study_with_trials(6)
    edf = analytics.edf(study)
    assert edf["available"] is True
    assert edf["points"][-1]["fraction"] == pytest.approx(1.0)
    ranking = analytics.best_configurations(study)
    assert ranking["available"] is True
    values = [row["value"] for row in ranking["rows"]]
    assert values == sorted(values, reverse=True)


def test_detalle_de_trial():
    study = _study_with_trials(5)
    detail = analytics.trial_detail(study, 2)
    assert detail["number"] == 2
    assert detail["state"] == "COMPLETE"
    assert "learning_rate" in detail["params"]


def test_comparacion_advierte_incomparabilidad():
    study = _study_with_trials(4)
    payload = [
        {"id": 1, "code": "A", "name": "A", "model_code": "m1", "dataset_id": 1, "metric": "f1_macro",
         "direction": "maximize", "sampler": "tpe", "max_trials": 4, "trials_done": 4,
         "best_value": analytics.stats(study)["best_value"], "elapsed_s": 1.0, "best_params": {}},
        {"id": 2, "code": "B", "name": "B", "model_code": "m2", "dataset_id": 2, "metric": "accuracy",
         "direction": "minimize", "sampler": "random", "max_trials": 4, "trials_done": 4,
         "best_value": 0.5, "elapsed_s": 1.0, "best_params": {}},
    ]
    result = analytics.comparison(payload)
    assert result["available"] is True
    assert result["comparable"] is False
    assert len(result["warnings"]) >= 3


# ---------------------------------------------------------------------------
# Exportación
# ---------------------------------------------------------------------------
def test_exportacion_csv_y_json(tmp_dir):
    study = _study_with_trials(5)
    csv_path = exports.write_csv(study, _space(), tmp_dir / "trials.csv")
    assert "learning_rate" in csv_path.read_text(encoding="utf-8-sig")
    json_path = exports.write_json(study, _space(), {"id": 1, "code": "X", "name": "X"}, tmp_dir / "study.json")
    payload = json_path.read_text(encoding="utf-8")
    assert "search_space" in payload and "limitations" in payload


def test_exportacion_excel(tmp_dir):
    from openpyxl import load_workbook

    study = _study_with_trials(4)
    path = exports.write_xlsx(study, _space(), {"code": "X", "name": "X"}, tmp_dir / "study.xlsx")
    sheets = set(load_workbook(path).sheetnames)
    assert {"Resumen", "Trials", "Espacio de búsqueda", "Mejores configuraciones"} <= sheets


def test_graficos_y_pdf(tmp_dir):
    study = _study_with_trials(8)
    charts = exports.write_charts(study, _space(), tmp_dir / "graficos")
    assert charts
    for chart in charts:
        assert Path(chart["png"]).is_file()
        assert Path(chart["svg"]).is_file()
    pdf = exports.write_pdf(study, _space(), {"code": "X", "name": "X", "objective_code": "proxy",
                                              "model_code": "m", "dataset_id": 1, "metric": "f1_macro",
                                              "direction": "maximize", "sampler": "tpe", "pruner": "median",
                                              "seed": 42, "max_trials": 8, "status": "completado"},
                            tmp_dir / "study.pdf", charts)
    assert pdf.read_bytes()[:4] == b"%PDF"
    assert pdf.stat().st_size > 5000


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def test_sampler_y_pruner():
    sampler = runner.build_sampler("tpe", {"n_startup_trials": 2}, 42, _space())
    assert isinstance(sampler, optuna.samplers.TPESampler)
    grid = runner.build_sampler("grid", {}, 42, _space())
    assert isinstance(grid, optuna.samplers.GridSampler)
    pruner = runner.build_pruner("median", {"n_startup_trials": 2}, 10)
    assert isinstance(pruner, optuna.pruners.MedianPruner)
    nop = runner.build_pruner("none", {}, 10)
    assert isinstance(nop, optuna.pruners.NopPruner)
