"""Machine Learning and Deep Learning risk prediction package (Block 3)."""

from __future__ import annotations

from typing import Any

from .models import (
    PROTOTYPE_DISCLAIMER,
    ClassMetrics,
    DatasetSummary,
    DLArchitectureName,
    FeatureScore,
    LearningEvaluationReport,
    MLAlgorithmName,
    ModelEvaluation,
    ModelFamily,
    PatientRiskAssessment,
    RiskLevel,
    RiskPrediction,
    RoleComparisonAndLimitations,
    StructuredPatientInput,
)

__all__ = [
    "ClassMetrics",
    "DLArchitectureName",
    "DatasetSummary",
    "FeatureScore",
    "LearningEvaluationReport",
    "MLAlgorithmName",
    "ModelEvaluation",
    "ModelFamily",
    "PatientRiskAssessment",
    "PROTOTYPE_DISCLAIMER",
    "RiskLearningService",
    "RiskLevel",
    "RiskPrediction",
    "RoleComparisonAndLimitations",
    "SequenceRiskPredictor",
    "StructuredPatientInput",
    "TabularRiskPredictor",
    "VitalSequenceNet",
]


def __getattr__(name: str) -> Any:
    if name == "RiskLearningService":
        from .service import RiskLearningService

        return RiskLearningService
    if name in {"SequenceRiskPredictor", "VitalSequenceNet"}:
        from .sequence import SequenceRiskPredictor, VitalSequenceNet

        mapping = {
            "SequenceRiskPredictor": SequenceRiskPredictor,
            "VitalSequenceNet": VitalSequenceNet,
        }
        return mapping[name]
    if name == "TabularRiskPredictor":
        from .tabular import TabularRiskPredictor

        return TabularRiskPredictor
    raise AttributeError(name)
