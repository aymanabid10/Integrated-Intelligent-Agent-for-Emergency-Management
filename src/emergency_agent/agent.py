from __future__ import annotations

from emergency_agent.domain.entities import Patient
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.environment.manager import EnvironmentManager
from emergency_agent.knowledge.facts import Fact
from emergency_agent.knowledge.knowledge_base import KnowledgeBase
from emergency_agent.reasoning.engine import ReasoningEngine
from emergency_agent.reasoning.models import DeductionResult, QueryResult, UnificationResult


class EmergencyAgent:
    """Facade combining the environment, knowledge base, and reasoning engine."""

    def __init__(self, state: EmergencyEnvironmentState | None = None) -> None:
        self.environment = EnvironmentManager(state or EmergencyEnvironmentState())
        self.reasoning = ReasoningEngine()
        self.environment.subscribe(self._on_environment_change)
        self.last_deduction = self.reasoning.derive(self.knowledge_base)

    @property
    def state(self) -> EmergencyEnvironmentState:
        return self.environment.state

    @property
    def knowledge_base(self) -> KnowledgeBase:
        return self.environment.knowledge_base

    def perceive(self, state: EmergencyEnvironmentState) -> None:
        self.environment.load_state(state)

    def add_patient(self, patient: Patient) -> None:
        self.environment.add_patient(patient)

    def add_knowledge_fact(self, fact: Fact) -> None:
        self.knowledge_base.add_fact(fact)
        self.derive()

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

    def _on_environment_change(
        self, event: str, state: EmergencyEnvironmentState
    ) -> None:
        del event, state
        self.derive()

    def describe(self) -> str:
        return (
            f"patients={len(self.state.patients)}, "
            f"doctors={len(self.state.doctors)}, "
            f"nurses={len(self.state.nurses)}, "
            f"beds={len(self.state.beds)}, "
            f"facts={len(self.knowledge_base.facts)}"
        )
