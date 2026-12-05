"""Modelos de IA de SYMOS (clases serializables, importables desde el servidor).

Estas clases viven en un módulo estable —no en `__main__`— para que los
artefactos joblib puedan cargarse desde la API y desde cualquier script.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.ensemble import IsolationForest, RandomForestClassifier

from app.ml.features import FEATURES

RANDOM_STATE = 42
#: El sandbox de este equipo deniega las tuberías con nombre de loky/multiprocessing.
N_JOBS = 1


class IsolationForestWrapper(BaseEstimator, ClassifierMixin):
    """Isolation Forest con salida probabilística comparable entre modelos."""

    def __init__(self, contamination: float = 0.35, n_estimators: int = 300,
                 random_state: int = RANDOM_STATE):
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.random_state = random_state

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.model_ = IsolationForest(
            n_estimators=self.n_estimators,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=N_JOBS,
        ).fit(X)
        # Distribución de referencia para calibrar el score como probabilidad
        self.train_scores_ = np.sort(self.model_.score_samples(X))
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = X.shape[1]
        return self

    def _scores(self, X):
        raw = self.model_.score_samples(np.asarray(X, dtype=float))
        ranks = np.searchsorted(self.train_scores_, raw, side="right") / len(self.train_scores_)
        return 1.0 - ranks

    def predict_proba(self, X):
        p = self._scores(X)
        return np.column_stack([1 - p, p])

    def predict(self, X):
        return (self._scores(X) >= 0.5).astype(int)


class HybridRFIsolationForest(BaseEstimator, ClassifierMixin):
    """Random Forest alimentado con el score de anomalía de Isolation Forest.

    Etapa 1: Isolation Forest aprende el patrón "normal" y asigna un score de
    anomalía. Etapa 2: Random Forest clasifica incorporando ese score como
    variable adicional, combinando detección no supervisada con clasificación
    supervisada.
    """

    def __init__(self, n_estimators: int = 300, contamination: float = 0.18,
                 random_state: int = RANDOM_STATE):
        self.n_estimators = n_estimators
        self.contamination = contamination
        self.random_state = random_state

    def _anomaly(self, X: np.ndarray) -> np.ndarray:
        raw = self.iforest_.score_samples(X)
        return (-raw).reshape(-1, 1)

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.iforest_ = IsolationForest(
            n_estimators=200,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=N_JOBS,
        ).fit(X)
        Xa = np.hstack([X, self._anomaly(X)])
        self.model_ = RandomForestClassifier(
            n_estimators=self.n_estimators,
            max_depth=None,
            min_samples_leaf=2,
            class_weight="balanced_subsample",
            random_state=self.random_state,
            n_jobs=N_JOBS,
        ).fit(Xa, y)
        self.classes_ = self.model_.classes_
        self.n_features_in_ = X.shape[1]
        return self

    def _augment(self, X):
        X = np.asarray(X, dtype=float)
        return np.hstack([X, self._anomaly(X)])

    def predict(self, X):
        return self.model_.predict(self._augment(X))

    def predict_proba(self, X):
        return self.model_.predict_proba(self._augment(X))

    def decision_function(self, X):
        return self.model_.predict_proba(self._augment(X))[:, 1]


class HybridXGBGeo(BaseEstimator, ClassifierMixin):
    """XGBoost enriquecido con variables geoespaciales derivadas.

    Añade interacciones territorio-producción (presión ambiental × área,
    proximidad × pérdida de bosque) y expone la matriz ampliada para calcular
    TreeSHAP exacto sobre las variables originales.
    """

    def __init__(self, n_estimators: int = 400, max_depth: int = 4, learning_rate: float = 0.08,
                 subsample: float = 0.9, colsample_bytree: float = 0.9,
                 random_state: int = RANDOM_STATE):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.random_state = random_state

    def _geo_features(self, X: np.ndarray) -> np.ndarray:
        index = {name: i for i, name in enumerate(FEATURES)}
        forest = X[:, index["forest_loss_rate"]]
        distance = X[:, index["dist_protected_km"]]
        area = X[:, index["area_ha"]]
        inside = X[:, index["inside_protected_buffer"]]
        coverage = X[:, index["document_coverage"]]
        extra = np.column_stack(
            [
                forest * np.log1p(np.clip(area, 0, None)),
                np.where(distance < 999, 1.0 / (1.0 + distance), 0.0) * forest,
                inside * forest,
                coverage * forest,
            ]
        )
        return np.hstack([X, extra])

    def fit(self, X, y):
        from xgboost import XGBClassifier

        Xg = self._geo_features(np.asarray(X, dtype=float))
        self.model_ = XGBClassifier(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            subsample=self.subsample,
            colsample_bytree=self.colsample_bytree,
            eval_metric="logloss",
            random_state=self.random_state,
            n_jobs=N_JOBS,
            tree_method="hist",
        ).fit(Xg, y)
        self.classes_ = self.model_.classes_
        self.n_features_in_ = Xg.shape[1]
        return self

    def transform_features(self, X) -> np.ndarray:
        """Expone la matriz ampliada para calcular TreeSHAP exacto."""
        return self._geo_features(np.asarray(X, dtype=float))

    @property
    def feature_importances_(self) -> np.ndarray:
        return self.model_.feature_importances_[: len(FEATURES)]

    def predict(self, X):
        return self.model_.predict(self._geo_features(np.asarray(X, dtype=float)))

    def predict_proba(self, X):
        return self.model_.predict_proba(self._geo_features(np.asarray(X, dtype=float)))

    def decision_function(self, X):
        return self.model_.predict_proba(self._geo_features(np.asarray(X, dtype=float)))[:, 1]
