"""Typed data, prediction, and evaluation models for Block 3 ML/DL components."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from emergency_agent.domain.entities import VitalSigns

RiskLevel = Literal["Low", "Medium", "High", "Critical"]
ModelFamily = Literal["machine_learning", "deep_learning"]
MLAlgorithmName = Literal[
    "logistic_regression",
    "decision_tree",
    "random_forest",
    "svm",
    "knn",
]
DLArchitectureName = Literal["gru", "lstm"]

PROTOTYPE_DISCLAIMER = (
    "Educational simulation and decision-support prototype only. Predictions are learned from "
    "simulated emergency data and must not be used for real medical diagnosis or clinical care."
)


class LearningModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StructuredPatientInput(VitalSigns):
    """Structured snapshot input used for standalone ML risk prediction."""

    age: int = Field(ge=0, le=130)
    sex: str | None = None
    symptoms: list[str] = Field(default_factory=list)


class RiskPrediction(LearningModel):
    """Predicted risk category, probability, and symbolic fact output."""

    model_name: str
    model_family: ModelFamily
    risk_level: RiskLevel
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: dict[RiskLevel, float]
    symbolic_fact: str | None = None
    sequence_length: int | None = None
    notes: str | None = None


class ClassMetrics(LearningModel):
    """Per-class classification metrics on the held-out test split."""

    label: RiskLevel
    precision: float
    recall: float
    f1_score: float
    support: int


class FeatureScore(LearningModel):
    """Feature selection score or learned importance for a structured feature."""

    feature: str
    score: float
    selected: bool = True


class ModelEvaluation(LearningModel):
    """Comprehensive evaluation report for one trained predictive model."""

    model_name: str
    model_family: ModelFamily
    justification: str
    accuracy: float
    precision_macro: float
    recall_macro: float
    f1_macro: float
    precision_weighted: float
    recall_weighted: float
    f1_weighted: float
    log_loss: float
    brier_score: float
    mean_confidence: float
    train_accuracy: float
    train_f1_macro: float
    overfitting_gap: float
    cv_f1_macro_mean: float | None = None
    cv_f1_macro_std: float | None = None
    confusion_matrix: list[list[int]]
    labels: list[RiskLevel]
    per_class: list[ClassMetrics]
    feature_scores: list[FeatureScore] = Field(default_factory=list)
    training_time_seconds: float


class DatasetSummary(LearningModel):
    """Summary statistics for a training/evaluation dataset."""

    name: str
    total_samples: int
    train_samples: int
    validation_samples: int = 0
    test_samples: int
    class_distribution: dict[RiskLevel, int]
    missing_values: dict[str, int] = Field(default_factory=dict)
    selected_features: list[str] = Field(default_factory=list)


class RoleComparisonAndLimitations(LearningModel):
    """Structured explanation of ML vs DL roles and prototype limitations."""

    ml_role: str
    dl_role: str
    symbolic_integration: str
    limitations: dict[str, str]


class LearningEvaluationReport(LearningModel):
    """Full Block 3 training, comparison, and evaluation report."""

    disclaimer: str
    selected_ml_model: str
    selected_dl_model: str
    tabular_dataset: DatasetSummary
    sequence_dataset: DatasetSummary
    ml_models: list[ModelEvaluation]
    dl_models: list[ModelEvaluation]
    explanation: RoleComparisonAndLimitations


class PatientRiskAssessment(LearningModel):
    """Combined ML + DL assessment and resulting symbolic reasoning conclusions."""

    patient_id: str
    ml_prediction: RiskPrediction
    dl_prediction: RiskPrediction
    inserted_facts: list[str]
    derived_conclusions: list[str]
    requires_urgent_evaluation: bool
    requires_icu: bool
