"""Shared classification metrics and prediction builders for ML and DL models."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    log_loss,
    precision_recall_fscore_support,
)

from .dataset import RISK_LABELS
from .models import (
    ClassMetrics,
    FeatureScore,
    ModelEvaluation,
    ModelFamily,
    RiskLevel,
    RiskPrediction,
)


def build_risk_prediction(
    *,
    model_name: str,
    model_family: ModelFamily,
    probabilities: np.ndarray,
    patient_id: str | None,
    fact_predicate: str,
    sequence_length: int | None = None,
    notes: str | None = None,
) -> RiskPrediction:
    """Build a :class:`RiskPrediction` from a class probability vector."""
    best_idx = int(np.argmax(probabilities))
    risk_level: RiskLevel = RISK_LABELS[best_idx]
    confidence = round(float(probabilities[best_idx]), 4)
    prob_map: dict[RiskLevel, float] = {
        label: round(float(probabilities[idx]), 4) for idx, label in enumerate(RISK_LABELS)
    }
    symbolic = (
        f"{fact_predicate}({patient_id},{risk_level},{confidence:.4f})" if patient_id else None
    )
    return RiskPrediction(
        model_name=model_name,
        model_family=model_family,
        risk_level=risk_level,
        confidence=confidence,
        probabilities=prob_map,
        symbolic_fact=symbolic,
        sequence_length=sequence_length,
        notes=notes,
    )


def build_model_evaluation(
    *,
    model_name: str,
    model_family: ModelFamily,
    justification: str,
    y_train_true: np.ndarray,
    y_train_pred: np.ndarray,
    y_test_true: np.ndarray,
    y_test_pred: np.ndarray,
    y_test_prob: np.ndarray,
    training_time_seconds: float,
    cv_f1_macro_mean: float | None = None,
    cv_f1_macro_std: float | None = None,
    feature_scores: list[FeatureScore] | None = None,
) -> ModelEvaluation:
    """Compute held-out test metrics, calibration error, and train/test gap."""
    labels_indices = list(range(len(RISK_LABELS)))
    accuracy = float(accuracy_score(y_test_true, y_test_pred))
    precision_m, recall_m, f1_m, _ = precision_recall_fscore_support(
        y_test_true, y_test_pred, labels=labels_indices, average="macro", zero_division=0
    )
    precision_w, recall_w, f1_w, _ = precision_recall_fscore_support(
        y_test_true, y_test_pred, labels=labels_indices, average="weighted", zero_division=0
    )
    per_p, per_r, per_f1, per_support = precision_recall_fscore_support(
        y_test_true, y_test_pred, labels=labels_indices, average=None, zero_division=0
    )

    matrix = confusion_matrix(y_test_true, y_test_pred, labels=labels_indices)
    probs = np.clip(np.asarray(y_test_prob, dtype=np.float64), 1e-7, 1.0)
    probs = probs / probs.sum(axis=1, keepdims=True)
    nll = float(log_loss(y_test_true, probs, labels=labels_indices))

    one_hot = np.eye(len(RISK_LABELS), dtype=np.float64)[y_test_true]
    brier = float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))
    mean_conf = float(np.mean(np.max(probs, axis=1)))

    train_acc = float(accuracy_score(y_train_true, y_train_pred))
    _, _, train_f1_macro, _ = precision_recall_fscore_support(
        y_train_true, y_train_pred, labels=labels_indices, average="macro", zero_division=0
    )

    per_class = [
        ClassMetrics(
            label=RISK_LABELS[idx],
            precision=round(float(per_p[idx]), 4),
            recall=round(float(per_r[idx]), 4),
            f1_score=round(float(per_f1[idx]), 4),
            support=int(per_support[idx]),
        )
        for idx in labels_indices
    ]

    return ModelEvaluation(
        model_name=model_name,
        model_family=model_family,
        justification=justification,
        accuracy=round(accuracy, 4),
        precision_macro=round(float(precision_m), 4),
        recall_macro=round(float(recall_m), 4),
        f1_macro=round(float(f1_m), 4),
        precision_weighted=round(float(precision_w), 4),
        recall_weighted=round(float(recall_w), 4),
        f1_weighted=round(float(f1_w), 4),
        log_loss=round(nll, 4),
        brier_score=round(brier, 4),
        mean_confidence=round(mean_conf, 4),
        train_accuracy=round(train_acc, 4),
        train_f1_macro=round(float(train_f1_macro), 4),
        overfitting_gap=round(float(train_f1_macro) - float(f1_m), 4),
        cv_f1_macro_mean=round(cv_f1_macro_mean, 4) if cv_f1_macro_mean is not None else None,
        cv_f1_macro_std=round(cv_f1_macro_std, 4) if cv_f1_macro_std is not None else None,
        confusion_matrix=[[int(cell) for cell in row] for row in matrix.tolist()],
        labels=list(RISK_LABELS),
        per_class=per_class,
        feature_scores=feature_scores or [],
        training_time_seconds=round(training_time_seconds, 4),
    )
