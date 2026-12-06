from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from emergency_agent.adaptation.models import AdaptationPolicy, AdaptationRecord, AdaptationStatus
from emergency_agent.adaptation.service import AdaptationService
from emergency_agent.domain.entities import Patient, VitalSigns
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.environment.manager import EnvironmentManager
from emergency_agent.knowledge.facts import Fact
from emergency_agent.knowledge.knowledge_base import KnowledgeBase
from emergency_agent.planning.models import ActionPlan
from emergency_agent.planning.planner import PlannerService
from emergency_agent.reasoning.engine import ReasoningEngine
from emergency_agent.reasoning.models import DeductionResult, QueryResult, UnificationResult
from emergency_agent.search.models import AllocationPlan, SearchComparisonReport
from emergency_agent.search.service import SearchService

if TYPE_CHECKING:
    from emergency_agent.learning.models import (
        DLArchitectureName,
        LearningEvaluationReport,
        MLAlgorithmName,
        PatientRiskAssessment,
        RiskPrediction,
        StructuredPatientInput,
    )
    from emergency_agent.learning.service import RiskLearningService


class EmergencyAgent:
    """Facade combining environment, knowledge, reasoning, ML/DL learning, search, planning."""

    def __init__(
        self,
        state: EmergencyEnvironmentState | None = None,
        *,
        learning_service: RiskLearningService | None = None,
        auto_predict: bool = False,
    ) -> None:
        self.environment = EnvironmentManager(state or EmergencyEnvironmentState())
        self.reasoning = ReasoningEngine()
        self.search = SearchService()
        self.planner = PlannerService()
        self._learning = learning_service
        self.adaptation = AdaptationService()
        self.adaptation.set_policy(AdaptationPolicy(auto_predict=auto_predict))
        self.last_allocation: AllocationPlan | None = None
        self.last_plan: ActionPlan | None = None
        self.environment.subscribe(self._on_environment_change)
        if self.auto_predict and self.state.patients:
            self.assess_all_patients(apply_to_knowledge_base=True)
        else:
            self.last_deduction = self.reasoning.derive(self.knowledge_base)

    @property
    def auto_predict(self) -> bool:
        return self.adaptation.policy.auto_predict

    @auto_predict.setter
    def auto_predict(self, value: bool) -> None:
        policy = self.adaptation.policy.model_copy(update={"auto_predict": value})
        self.adaptation.set_policy(policy)

    @property
    def state(self) -> EmergencyEnvironmentState:
        return self.environment.state

    @property
    def knowledge_base(self) -> KnowledgeBase:
        return self.environment.knowledge_base

    @property
    def learning(self) -> RiskLearningService:
        if self._learning is None:
            from emergency_agent.learning.service import RiskLearningService

            self._learning = RiskLearningService()
        return self._learning

    def perceive(self, state: EmergencyEnvironmentState) -> None:
        self.environment.load_state(state)

    def add_patient(self, patient: Patient) -> None:
        self.environment.add_patient(patient)

    def add_knowledge_fact(self, fact: Fact) -> None:
        self.knowledge_base.add_fact(fact)
        self.derive()
        if self.last_plan is not None:
            self.adaptation.state.stale_plan = True
            self.adaptation.state.pending_replan = True

    def train_learning_models(
        self,
        *,
        preferred_ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName = "gru",
        compare_dl_architectures: bool = True,
        epochs: int = 28,
        random_state: int = 42,
        retrain_datasets: bool = False,
    ) -> LearningEvaluationReport:
        """Train and evaluate Block 3 ML and DL models."""
        return self.learning.train(
            preferred_ml_model=preferred_ml_model,
            dl_architecture=dl_architecture,
            compare_dl_architectures=compare_dl_architectures,
            epochs=epochs,
            random_state=random_state,
            retrain_datasets=retrain_datasets,
        )

    def evaluate_learning_models(self) -> LearningEvaluationReport:
        """Return evaluation metrics, model comparison, and limitations for Block 3."""
        return self.learning.evaluate()

    def predict_standalone_risk(
        self,
        structured: StructuredPatientInput,
        *,
        sequence: Sequence[VitalSigns] | None = None,
        patient_id: str | None = None,
        ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName | None = None,
    ) -> tuple[RiskPrediction, RiskPrediction | None]:
        """Run standalone ML and optional DL risk prediction without mutating state."""
        return self.learning.predict_standalone(
            structured,
            sequence=sequence,
            patient_id=patient_id,
            ml_model=ml_model,
            dl_architecture=dl_architecture,
        )

    def predict_patient_risk(
        self,
        patient_id: str,
        *,
        apply_to_knowledge_base: bool = True,
        confidence_threshold: float | None = None,
        ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName | None = None,
    ) -> PatientRiskAssessment:
        """Predict ML & DL risk for a patient and feed evidence into the reasoner."""
        ml_pred, dl_pred, facts = self._apply_patient_prediction(
            patient_id,
            apply_to_knowledge_base=apply_to_knowledge_base,
            ml_model=ml_model,
            dl_architecture=dl_architecture,
        )
        self.derive(confidence_threshold)
        return self._build_assessment(patient_id, ml_pred, dl_pred, facts)

    def assess_all_patients(
        self,
        *,
        apply_to_knowledge_base: bool = True,
        confidence_threshold: float | None = None,
        ml_model: MLAlgorithmName | None = None,
        dl_architecture: DLArchitectureName | None = None,
    ) -> list[PatientRiskAssessment]:
        """Run ML and DL predictions across all patients and derive combined conclusions."""
        pending = [
            (
                patient_id,
                *self._apply_patient_prediction(
                    patient_id,
                    apply_to_knowledge_base=apply_to_knowledge_base,
                    ml_model=ml_model,
                    dl_architecture=dl_architecture,
                ),
            )
            for patient_id in sorted(self.state.patients)
        ]
        self.derive(confidence_threshold)
        return [
            self._build_assessment(patient_id, ml_pred, dl_pred, facts)
            for patient_id, ml_pred, dl_pred, facts in pending
        ]

    def derive(self, confidence_threshold: float | None = None) -> DeductionResult:
        """Recompute all logical conclusions for the current knowledge base."""
        self.last_deduction = self.reasoning.derive(self.knowledge_base, confidence_threshold)
        return self.last_deduction

    def query(self, goal: Fact, confidence_threshold: float | None = None) -> QueryResult:
        """Run a resolution query against current facts and rules."""
        return self.reasoning.query(self.knowledge_base, goal, confidence_threshold)

    def unify(self, left: Fact, right: Fact) -> UnificationResult:
        """Unify two symbolic patterns."""
        return self.reasoning.unify(left, right)

    def allocate_resources(
        self,
        *,
        strategy: str = "astar",
        max_expansions: int = 5000,
        confidence_threshold: float | None = None,
    ) -> AllocationPlan:
        """Derive requirements and search for a valid resource allocation."""
        self.derive(confidence_threshold)
        self.last_allocation = self.search.allocate(
            self.state,
            list(self.knowledge_base.derived_facts),
            strategy=strategy,
            max_expansions=max_expansions,
        )
        return self.last_allocation

    def compare_search_strategies(
        self,
        *,
        max_expansions: int = 5000,
        confidence_threshold: float | None = None,
    ) -> SearchComparisonReport:
        """Compare UCS and A* on the same Block 4 allocation problem."""
        self.derive(confidence_threshold)
        return self.search.compare(
            self.state,
            list(self.knowledge_base.derived_facts),
            max_expansions=max_expansions,
        )

    def plan_actions(
        self,
        *,
        strategy: str = "astar",
        max_expansions: int = 5000,
        confidence_threshold: float | None = None,
        include_clinical_steps: bool = True,
    ) -> ActionPlan:
        """Plan ordered actions that realize the selected search allocation."""
        self.derive(confidence_threshold)
        allocation = self.search.allocate(
            self.state,
            list(self.knowledge_base.derived_facts),
            strategy=strategy,
            max_expansions=max_expansions,
        )
        self.last_allocation = allocation
        self.last_plan = self.planner.build_plan(
            self.state,
            allocation,
            facts=set(self.knowledge_base.as_strings()),
            include_clinical_steps=include_clinical_steps,
        )
        self.adaptation.mark_planned()
        return self.last_plan

    def adaptation_status(self) -> AdaptationStatus:
        return self.adaptation.status()

    def set_adaptation_policy(self, policy: AdaptationPolicy) -> AdaptationPolicy:
        return self.adaptation.set_policy(policy)

    def run_adaptation_cycle(
        self,
        *,
        reason: str = "manual adaptation cycle",
        predict: bool | None = None,
        plan: bool = True,
    ) -> AdaptationRecord:
        return self.adaptation.run_cycle(self, reason=reason, predict=predict, plan=plan)

    def _on_environment_change(
        self, event: str, state: EmergencyEnvironmentState
    ) -> None:
        del state
        self.adaptation.handle_event(self, event)

    def _apply_patient_prediction(
        self,
        patient_id: str,
        *,
        apply_to_knowledge_base: bool,
        ml_model: MLAlgorithmName | None,
        dl_architecture: DLArchitectureName | None,
    ) -> tuple[RiskPrediction, RiskPrediction, list[Fact]]:
        patient = self.state.patient(patient_id)
        ml_pred, dl_pred = self.learning.predict_patient(
            patient, ml_model=ml_model, dl_architecture=dl_architecture
        )
        facts = self.learning.to_knowledge_facts(patient_id, ml_pred, dl_pred)
        if apply_to_knowledge_base:
            for fact in facts:
                self.knowledge_base.replace_patient_fact(patient_id, fact)
        return ml_pred, dl_pred, facts

    def _build_assessment(
        self,
        patient_id: str,
        ml_pred: RiskPrediction,
        dl_pred: RiskPrediction,
        facts: list[Fact],
    ) -> PatientRiskAssessment:
        from emergency_agent.learning.models import PatientRiskAssessment

        patient_conclusions = sorted(
            str(fact)
            for fact in self.knowledge_base.derived_facts
            if fact.source == "reasoning" and fact.args and fact.args[0] == patient_id
        )
        return PatientRiskAssessment(
            patient_id=patient_id,
            ml_prediction=ml_pred,
            dl_prediction=dl_pred,
            inserted_facts=[str(fact) for fact in facts],
            derived_conclusions=patient_conclusions,
            requires_urgent_evaluation=(
                f"RequiresUrgentEvaluation({patient_id})" in patient_conclusions
            ),
            requires_icu=f"RequiresICU({patient_id})" in patient_conclusions,
        )

    def describe(self) -> str:
        return (
            f"patients={len(self.state.patients)}, "
            f"doctors={len(self.state.doctors)}, "
            f"nurses={len(self.state.nurses)}, "
            f"beds={len(self.state.beds)}, "
            f"facts={len(self.knowledge_base.facts)}"
        )
