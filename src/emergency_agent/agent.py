from __future__ import annotations

from emergency_agent.domain.entities import Patient
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.environment.manager import EnvironmentManager
from emergency_agent.knowledge.facts import Fact
from emergency_agent.knowledge.knowledge_base import KnowledgeBase


class EmergencyAgent:
    def __init__(self, state: EmergencyEnvironmentState | None = None) -> None:
        self.environment = EnvironmentManager(state or EmergencyEnvironmentState())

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

    def describe(self) -> str:
        return (
            f"patients={len(self.state.patients)}, "
            f"doctors={len(self.state.doctors)}, "
            f"nurses={len(self.state.nurses)}, "
            f"beds={len(self.state.beds)}, "
            f"facts={len(self.knowledge_base.facts)}"
        )
