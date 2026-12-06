"""Unified ML and DL risk prediction, training, evaluation, and KB-fact conversion."""

from __future__ import annotations

import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from emergency_agent.domain.entities import Patient, VitalSigns
from emergency_agent.knowledge.facts import Fact

from .dataset import (
    DEFAULT_DATASET_DIR,
    SEQUENCE_DATASET_FILE,
    TABULAR_DATASET_FILE,
    load_or_generate_sequence_dataset,
    load_or_generate_tabular_dataset,
    save_datasets,
)
from .models import (
    DLArchitectureName,
    LearningEvaluationReport,
    MLAlgorithmName,
    RiskLevel,
    RiskPrediction,
    RoleComparisonAndLimitations,
    StructuredPatientInput,
)
from .sequence import SequenceRiskPredictor
from .tabular import TabularRiskPredictor

DEFAULT_ARTIFACTS_DIR = Path(tempfile.gettempdir()) / "emergency_agent_models"
ML_ARTIFACT_FILE = "ml_tabular.joblib"
DL_ARTIFACT_FILE = "dl_sequence.pt"
REPORT_ARTIFACT_FILE = "evaluation_report.json"

PROTOTYPE_DISCLAIMER = (
    "Educational simulation and decision-support prototype only. Predictions are learned from "
    "simulated emergency data and must not be used for real medical diagnosis or clinical care."
)


class RiskLearningService:
    """Coordinates classical ML and deep-learning sequence models for Block 3."""

    def __init__(
        self,
        *,
        dataset_dir: Path = DEFAULT_DATASET_DIR,
        artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
        persist_artifacts: bool = True,
    ) -> None:
        self.dataset_dir = dataset_dir
        self.artifacts_dir = artifacts_dir
        self.persist_artifacts = persist_artifacts
        self.tabular = TabularRiskPredictor()
        self.sequence = SequenceRiskPredictor()
        self._report: LearningEvaluationReport | None = None

    @property
    def is_ready(self) -> bool:
        return self.tabular.is_fitted and self.sequence.is_fitted and self._report is not None

    def ensure_ready(self) -> None:
        """Load persisted models if present, otherwise train on the simulated datasets."""
        if self.is_ready:
            return
        ml_path = self.artifacts_dir / ML_ARTIFACT_FILE
        dl_path = self.artifacts_dir / DL_ARTIFACT_FILE
        report_path = self.artifacts_dir / REPORT_ARTIFACT_FILE
        if ml_path.exists() and dl_path.exists() and report_path.exists():
            self.tabular = TabularRiskPredictor.load(ml_path)
            self.sequence = SequenceRiskPredictor.load(dl_path)
            self._report = LearningEvaluationReport.model_validate_json(
                report_path.read_text(encoding="utf-8")
            )
            return
        self.train(retrain_datasets=False)

    def train(
        self,
        *,
        preferred_ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName = "gru",
        compare_dl_architectures: bool = True,
        epochs: int = 28,
        random_state: int = 42,
        retrain_datasets: bool = False,
    ) -> LearningEvaluationReport:
        """Prepare datasets, train ML and DL models, evaluate them, and save artifacts."""
        tabular_exists = (self.dataset_dir / TABULAR_DATASET_FILE).exists()
        sequence_exists = (self.dataset_dir / SEQUENCE_DATASET_FILE).exists()
        if (retrain_datasets or not tabular_exists or not sequence_exists) and (
            self.persist_artifacts or retrain_datasets
        ):
            save_datasets(self.dataset_dir, seed=random_state)

        tabular_df = load_or_generate_tabular_dataset(self.dataset_dir, seed=random_state)
        sequence_samples = load_or_generate_sequence_dataset(self.dataset_dir, seed=random_state)

        ml_outcome = self.tabular.fit(
            tabular_df,
            random_state=random_state,
            preferred_model=preferred_ml_model,
        )
        dl_outcome = self.sequence.fit(
            sequence_samples,
            architecture=dl_architecture,
            compare_architectures=compare_dl_architectures,
            epochs=epochs,
            random_state=random_state,
        )

        selected_ml_eval = next(
            item
            for item in ml_outcome.evaluations
            if item.model_name == ml_outcome.selected_model
        )
        selected_dl_eval = next(
            item
            for item in dl_outcome.evaluations
            if item.model_name == f"temporal_{dl_outcome.selected_architecture}"
        )

        explanation = self._build_explanation(
            tabular_summary=ml_outcome.dataset_summary.class_distribution,
            sequence_summary=dl_outcome.dataset_summary.class_distribution,
            ml_gap=selected_ml_eval.overfitting_gap,
            dl_gap=selected_dl_eval.overfitting_gap,
            ml_model=ml_outcome.selected_model,
            dl_model=f"temporal_{dl_outcome.selected_architecture}",
        )

        report = LearningEvaluationReport(
            disclaimer=PROTOTYPE_DISCLAIMER,
            selected_ml_model=ml_outcome.selected_model,
            selected_dl_model=f"temporal_{dl_outcome.selected_architecture}",
            tabular_dataset=ml_outcome.dataset_summary,
            sequence_dataset=dl_outcome.dataset_summary,
            ml_models=list(ml_outcome.evaluations),
            dl_models=list(dl_outcome.evaluations),
            explanation=explanation,
        )
        self._report = report

        if self.persist_artifacts:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            self.tabular.save(self.artifacts_dir / ML_ARTIFACT_FILE)
            self.sequence.save(self.artifacts_dir / DL_ARTIFACT_FILE)
            (self.artifacts_dir / REPORT_ARTIFACT_FILE).write_text(
                report.model_dump_json(indent=2), encoding="utf-8"
            )
        return report

    def evaluate(self) -> LearningEvaluationReport:
        """Return the complete ML and DL evaluation and comparison report."""
        self.ensure_ready()
        if self._report is None:
            raise RuntimeError("Learning evaluation report was not initialized")
        return self._report

    def predict_patient(
        self,
        patient: Patient,
        *,
        ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName | None = None,
    ) -> tuple[RiskPrediction, RiskPrediction]:
        """Run both static ML and temporal DL predictions for an environment patient."""
        self.ensure_ready()
        ml_prediction = self.tabular.predict_patient(patient, model_name=ml_model)
        dl_prediction = self.sequence.predict_patient(patient, architecture=dl_architecture)
        return ml_prediction, dl_prediction

    def predict_standalone(
        self,
        structured: StructuredPatientInput,
        *,
        sequence: Sequence[VitalSigns] | None = None,
        patient_id: str | None = None,
        ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName | None = None,
    ) -> tuple[RiskPrediction, RiskPrediction | None]:
        """Predict risk from standalone structured features and optional vital sequence."""
        self.ensure_ready()
        ml_prediction = self.tabular.predict_input(
            structured, patient_id=patient_id, model_name=ml_model
        )
        dl_prediction = (
            self.sequence.predict_steps(
                sequence, patient_id=patient_id, architecture=dl_architecture
            )
            if sequence
            else None
        )
        return ml_prediction, dl_prediction

    @staticmethod
    def to_knowledge_facts(
        patient_id: str,
        ml_prediction: RiskPrediction,
        dl_prediction: RiskPrediction | None = None,
    ) -> list[Fact]:
        """Convert ML/DL predictions into Block 2-compatible symbolic facts."""
        facts = [
            Fact(
                predicate="ML_Risk",
                args=(patient_id, ml_prediction.risk_level, ml_prediction.confidence),
                source="machine_learning",
                confidence=ml_prediction.confidence,
            )
        ]
        if dl_prediction is not None:
            facts.append(
                Fact(
                    predicate="DL_Risk",
                    args=(patient_id, dl_prediction.risk_level, dl_prediction.confidence),
                    source="deep_learning",
                    confidence=dl_prediction.confidence,
                )
            )
        return facts

    @staticmethod
    def _build_explanation(
        *,
        tabular_summary: Mapping[RiskLevel, int],
        sequence_summary: Mapping[RiskLevel, int],
        ml_gap: float,
        dl_gap: float,
        ml_model: str,
        dl_model: str,
    ) -> RoleComparisonAndLimitations:
        return RoleComparisonAndLimitations(
            ml_role=(
                f"Classical ML ({ml_model}) evaluates a patient's current structured state "
                "(age, sex, current vitals, derived hemodynamic ratios, and normalized symptoms) "
                "to emit ML_Risk(patient, level, confidence)."
            ),
            dl_role=(
                f"Deep Learning ({dl_model}) processes chronological vital-sign measurements and "
                "per-step physiological deltas across time (vital_history + current vitals) to "
                "detect deterioration or recovery trends invisible in a single static snapshot, "
                "emitting DL_Risk(patient, level, confidence)."
            ),
            symbolic_integration=(
                "Predicted ML_Risk and DL_Risk facts are asserted into KnowledgeBase with their "
                "probability as confidence. ReasoningEngine applies confidence-guarded Horn rules "
                "to derive HighRisk, CriticalRisk, RequiresUrgentEvaluation, and RequiresICU."
            ),
            limitations={
                "dataset": (
                    "Data are synthetically simulated for educational prototyping rather than "
                    "real hospital EHR cohorts; real clinical generalization is not claimed."
                ),
                "model_complexity": (
                    "Ensemble and kernel ML models trade linear interpretability for non-linear "
                    "accuracy, whereas GRU/LSTM models need tuning and lack rule transparency."
                ),
                "overfitting": (
                    f"Measured train-vs-test macro-F1 generalization gaps are {ml_gap:+.4f} "
                    f"(ML) and {dl_gap:+.4f} (DL); bounded depth, dropout, weight decay, and CV "
                    "reduce memorization on small synthetic sample counts."
                ),
                "data_quality": (
                    "Missing respiratory_rate (~5%) is imputed using training-set medians, and "
                    "patients with only one measurement fall back to zero temporal deltas in DL."
                ),
                "class_imbalance": (
                    f"Critical cases are a minority in tabular {dict(tabular_summary)} and "
                    f"sequential {dict(sequence_summary)} splits; class weighting and macro-F1 "
                    "tracking prevent minority-class collapse."
                ),
                "uncertainty": (
                    "Predicted probabilities can be overconfident near out-of-distribution inputs; "
                    "Block 2 confidence guards (default >= 0.5) prevent weak predictions firing."
                ),
            },
        )
