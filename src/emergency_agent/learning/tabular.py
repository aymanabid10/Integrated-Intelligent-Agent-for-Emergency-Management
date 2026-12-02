"""Classical Machine Learning pipeline for structured emergency risk prediction."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, mutual_info_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from emergency_agent.domain.entities import Patient

from .dataset import (
    BINARY_INDICATOR_COLUMNS,
    ENGINEERED_NUMERIC_COLUMNS,
    RAW_NUMERIC_COLUMNS,
    RISK_LABELS,
    RISK_TO_INDEX,
    TABULAR_FEATURE_COLUMNS,
    tabular_dataframe_from_input,
    tabular_dataframe_from_patient,
)
from .metrics import build_model_evaluation, build_risk_prediction
from .models import (
    DatasetSummary,
    FeatureScore,
    MLAlgorithmName,
    ModelEvaluation,
    RiskLevel,
    RiskPrediction,
    StructuredPatientInput,
)

_MODEL_JUSTIFICATIONS: dict[MLAlgorithmName, str] = {
    "logistic_regression": (
        "Linear probabilistic baseline with L2 regularization and balanced class weights; "
        "fast and well-calibrated, though limited on non-linear symptom-vital interactions."
    ),
    "decision_tree": (
        "Depth-bounded rule-based tree mirroring clinical threshold splits; highly "
        "interpretable, though prone to axis-aligned boundary variance."
    ),
    "random_forest": (
        "Bagged ensemble of decision trees capturing non-linear vital-sign and symptom "
        "interactions while controlling variance and missing-data sensitivity."
    ),
    "svm": (
        "RBF-kernel Support Vector Machine with Platt probability calibration; models "
        "smooth non-linear triage boundaries in standardized physiological space."
    ),
    "knn": (
        "Distance-weighted k-Nearest Neighbors classifier; relies purely on local "
        "physiological similarity in scaled feature space as a non-parametric baseline."
    ),
}


@dataclass(frozen=True, slots=True)
class _MutualInfoScorer:
    """Picklable mutual-information scorer for ``SelectKBest`` inside sklearn pipelines."""

    random_state: int

    def __call__(self, x_mat: np.ndarray, y_vec: np.ndarray) -> np.ndarray:
        return cast(
            np.ndarray,
            mutual_info_classif(x_mat, y_vec, random_state=self.random_state),
        )


@dataclass(frozen=True, slots=True)
class TabularFitOutcome:
    """Artifacts and summaries returned after training tabular ML models."""

    selected_model: MLAlgorithmName
    dataset_summary: DatasetSummary
    evaluations: tuple[ModelEvaluation, ...]


class TabularRiskPredictor:
    """Preprocessing, feature selection, model comparison, and inference for ML risk."""

    def __init__(self) -> None:
        self.pipelines: dict[MLAlgorithmName, Pipeline] = {}
        self.selected_model: MLAlgorithmName = "random_forest"
        self.dataset_summary: DatasetSummary | None = None
        self.evaluations: list[ModelEvaluation] = []
        self.selected_features: list[str] = []

    @property
    def is_fitted(self) -> bool:
        return bool(self.pipelines) and self.selected_model in self.pipelines

    def fit(
        self,
        dataframe: pd.DataFrame,
        *,
        test_size: float = 0.2,
        random_state: int = 42,
        preferred_model: MLAlgorithmName | None = None,
        n_selected_features: int = 16,
    ) -> TabularFitOutcome:
        """Split data, fit preprocessing + feature selection, and compare 5 ML algorithms."""
        feature_cols = list(TABULAR_FEATURE_COLUMNS)
        x_frame = dataframe[feature_cols].copy()
        y_indices = np.array([RISK_TO_INDEX[label] for label in dataframe["risk_level"]], dtype=int)

        missing_counts = {
            col: int(x_frame[col].isna().sum())
            for col in feature_cols
            if int(x_frame[col].isna().sum()) > 0
        }
        class_counts: dict[RiskLevel, int] = {
            label: int((dataframe["risk_level"] == label).sum()) for label in RISK_LABELS
        }

        x_train, x_test, y_train, y_test = train_test_split(
            x_frame,
            y_indices,
            test_size=test_size,
            stratify=y_indices,
            random_state=random_state,
        )

        k_features = max(1, min(n_selected_features, len(feature_cols)))
        pipelines: dict[MLAlgorithmName, Pipeline] = {}
        evaluations: list[ModelEvaluation] = []
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=random_state)

        for name, estimator_factory in self._candidate_factories(random_state).items():
            start = time.perf_counter()
            pipeline = self._build_pipeline(
                estimator=estimator_factory(),
                k_features=k_features,
                random_state=random_state,
            )
            cv_scores = cross_val_score(
                pipeline, x_train, y_train, cv=cv, scoring="f1_macro", n_jobs=1
            )
            pipeline.fit(x_train, y_train)
            elapsed = time.perf_counter() - start

            y_train_pred = pipeline.predict(x_train)
            y_test_pred = pipeline.predict(x_test)
            y_test_prob = pipeline.predict_proba(x_test)

            feature_scores = self._extract_feature_scores(pipeline, feature_cols)
            evaluation = build_model_evaluation(
                model_name=name,
                model_family="machine_learning",
                justification=_MODEL_JUSTIFICATIONS[name],
                y_train_true=y_train,
                y_train_pred=y_train_pred,
                y_test_true=y_test,
                y_test_pred=y_test_pred,
                y_test_prob=y_test_prob,
                training_time_seconds=elapsed,
                cv_f1_macro_mean=float(np.mean(cv_scores)),
                cv_f1_macro_std=float(np.std(cv_scores)),
                feature_scores=feature_scores,
            )
            pipelines[name] = pipeline
            evaluations.append(evaluation)

        selected = self._choose_model(evaluations, preferred_model)
        selected_pipeline = pipelines[selected]
        selected_features = self._selected_feature_names(selected_pipeline, feature_cols)

        summary = DatasetSummary(
            name="Simulated Emergency Triage Tabular Dataset",
            total_samples=int(len(dataframe)),
            train_samples=int(len(x_train)),
            validation_samples=0,
            test_samples=int(len(x_test)),
            class_distribution=class_counts,
            missing_values=missing_counts,
            selected_features=selected_features,
        )

        self.pipelines = pipelines
        self.selected_model = selected
        self.dataset_summary = summary
        self.evaluations = evaluations
        self.selected_features = selected_features

        return TabularFitOutcome(
            selected_model=selected,
            dataset_summary=summary,
            evaluations=tuple(evaluations),
        )

    def predict_patient(
        self,
        patient: Patient,
        *,
        model_name: MLAlgorithmName | None = None,
    ) -> RiskPrediction:
        """Predict structured risk level and probability for a domain patient."""
        frame = tabular_dataframe_from_patient(patient)
        return self._predict_frame(frame, patient_id=patient.id, model_name=model_name)

    def predict_input(
        self,
        payload: StructuredPatientInput,
        *,
        patient_id: str | None = None,
        model_name: MLAlgorithmName | None = None,
    ) -> RiskPrediction:
        """Predict structured risk level from a standalone feature payload."""
        frame = tabular_dataframe_from_input(payload)
        return self._predict_frame(frame, patient_id=patient_id, model_name=model_name)

    def save(self, path: Path) -> None:
        """Persist trained ML pipelines and evaluation metadata."""
        if not self.is_fitted or self.dataset_summary is None:
            raise RuntimeError("Cannot save an unfitted TabularRiskPredictor")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pipelines": self.pipelines,
            "selected_model": self.selected_model,
            "dataset_summary": self.dataset_summary.model_dump(),
            "evaluations": [item.model_dump() for item in self.evaluations],
            "selected_features": self.selected_features,
        }
        joblib.dump(payload, path)

    @classmethod
    def load(cls, path: Path) -> TabularRiskPredictor:
        """Restore a persisted :class:`TabularRiskPredictor`."""
        raw = joblib.load(path)
        predictor = cls()
        predictor.pipelines = raw["pipelines"]
        predictor.selected_model = raw["selected_model"]
        predictor.dataset_summary = DatasetSummary.model_validate(raw["dataset_summary"])
        predictor.evaluations = [
            ModelEvaluation.model_validate(item) for item in raw["evaluations"]
        ]
        predictor.selected_features = list(raw["selected_features"])
        return predictor

    def _predict_frame(
        self,
        frame: pd.DataFrame,
        *,
        patient_id: str | None,
        model_name: MLAlgorithmName | None,
    ) -> RiskPrediction:
        if not self.is_fitted:
            raise RuntimeError("TabularRiskPredictor must be fitted before prediction")
        chosen = model_name or self.selected_model
        pipeline = self.pipelines[chosen]
        probs = pipeline.predict_proba(frame)[0]
        return build_risk_prediction(
            model_name=chosen,
            model_family="machine_learning",
            probabilities=probs,
            patient_id=patient_id,
            fact_predicate="ML_Risk",
            notes=(
                "Evaluated from current structured snapshot (vitals, demographics, symptoms) "
                "using preprocessing, mutual-information selection, and calibrated probabilities."
            ),
        )

    @staticmethod
    def _candidate_factories(random_state: int) -> dict[MLAlgorithmName, Callable[[], Any]]:
        return {
            "logistic_regression": lambda: LogisticRegression(
                max_iter=1500, class_weight="balanced", random_state=random_state
            ),
            "decision_tree": lambda: DecisionTreeClassifier(
                max_depth=7, min_samples_leaf=8, class_weight="balanced", random_state=random_state
            ),
            "random_forest": lambda: RandomForestClassifier(
                n_estimators=200,
                max_depth=12,
                min_samples_leaf=3,
                class_weight="balanced_subsample",
                random_state=random_state,
            ),
            "svm": lambda: CalibratedClassifierCV(
                SVC(
                    kernel="rbf",
                    C=2.0,
                    class_weight="balanced",
                    random_state=random_state,
                ),
                cv=3,
                ensemble=False,
            ),
            "knn": lambda: KNeighborsClassifier(n_neighbors=11, weights="distance"),
        }

    @staticmethod
    def _build_pipeline(*, estimator: Any, k_features: int, random_state: int) -> Pipeline:
        numeric_cols = [*RAW_NUMERIC_COLUMNS, *ENGINEERED_NUMERIC_COLUMNS]
        binary_cols = list(BINARY_INDICATOR_COLUMNS)

        preprocessor = ColumnTransformer(
            transformers=[
                (
                    "num",
                    Pipeline(
                        steps=[
                            ("imputer", SimpleImputer(strategy="median")),
                            ("scaler", StandardScaler()),
                        ]
                    ),
                    numeric_cols,
                ),
                (
                    "bin",
                    SimpleImputer(strategy="most_frequent"),
                    binary_cols,
                ),
            ],
            remainder="drop",
        )

        return Pipeline(
            steps=[
                ("preprocessor", preprocessor),
                ("selector", SelectKBest(score_func=_MutualInfoScorer(random_state), k=k_features)),
                ("classifier", estimator),
            ]
        )

    @staticmethod
    def _selected_feature_names(pipeline: Pipeline, feature_cols: list[str]) -> list[str]:
        selector = pipeline.named_steps["selector"]
        mask = selector.get_support()
        return [name for name, keep in zip(feature_cols, mask, strict=False) if keep]

    @staticmethod
    def _extract_feature_scores(
        pipeline: Pipeline, feature_cols: list[str]
    ) -> list[FeatureScore]:
        selector = pipeline.named_steps["selector"]
        classifier = pipeline.named_steps["classifier"]
        mask = selector.get_support()
        mi_scores = np.nan_to_num(selector.scores_, nan=0.0)

        model_importances: dict[str, float] = {}
        selected_names = [name for name, keep in zip(feature_cols, mask, strict=False) if keep]
        if hasattr(classifier, "feature_importances_"):
            raw = np.asarray(classifier.feature_importances_, dtype=float)
            model_importances = {
                name: float(val) for name, val in zip(selected_names, raw, strict=False)
            }
        elif hasattr(classifier, "coef_"):
            coef_mag = np.mean(np.abs(np.asarray(classifier.coef_, dtype=float)), axis=0)
            total = float(np.sum(coef_mag)) or 1.0
            model_importances = {
                name: float(val / total)
                for name, val in zip(selected_names, coef_mag, strict=False)
            }

        scores: list[FeatureScore] = []
        for idx, name in enumerate(feature_cols):
            selected = bool(mask[idx])
            score = model_importances.get(name, float(mi_scores[idx]))
            scores.append(FeatureScore(feature=name, score=round(score, 4), selected=selected))
        return sorted(scores, key=lambda item: (item.selected, item.score), reverse=True)

    @staticmethod
    def _choose_model(
        evaluations: list[ModelEvaluation],
        preferred_model: MLAlgorithmName | None,
    ) -> MLAlgorithmName:
        if preferred_model is not None:
            return preferred_model
        # Prefer highest CV macro-F1, breaking close ties in favor of Random Forest.
        best = max(
            evaluations,
            key=lambda item: (
                item.cv_f1_macro_mean if item.cv_f1_macro_mean is not None else item.f1_macro,
                item.f1_macro,
                1 if item.model_name == "random_forest" else 0,
            ),
        )
        return cast(MLAlgorithmName, best.model_name)
