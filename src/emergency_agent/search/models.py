"""Typed models for Block 4 search and resource allocation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SearchStrategyName = Literal["uniform_cost", "astar"]
RequirementKind = Literal["doctor", "nurse", "bed", "equipment"]


class SearchModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResourceRequirement(SearchModel):
    patient_id: str
    resource_type: RequirementKind
    bed_type: str | None = None
    specialty: str | None = None
    equipment_type: str | None = None
    priority: int = Field(default=1, ge=1, le=4)
    reason: str = ""
    required: bool = True

    @property
    def key(self) -> tuple[object, ...]:
        return (
            self.patient_id,
            self.resource_type,
            self.bed_type,
            self.specialty,
            self.equipment_type,
            self.required,
        )

    def label(self) -> str:
        detail = self.bed_type or self.specialty or self.equipment_type or "any"
        return f"{self.resource_type}:{detail}->{self.patient_id}"


class AssignmentDecision(SearchModel):
    patient_id: str
    resource_type: RequirementKind
    resource_id: str
    reason: str = ""
    cost: float = 0.0


class SearchNodeMetrics(SearchModel):
    strategy: SearchStrategyName
    expanded_nodes: int
    generated_nodes: int
    frontier_max_size: int
    explored_states: int
    solution_cost: float | None = None
    runtime_ms: float
    goal_reached: bool


class AllocationPlan(SearchModel):
    strategy: SearchStrategyName
    assignments: list[AssignmentDecision]
    total_cost: float
    requirements: list[ResourceRequirement] = Field(default_factory=list)
    satisfied_requirements: list[str]
    unmet_requirements: list[str]
    metrics: SearchNodeMetrics


class SearchComparisonReport(SearchModel):
    initial_waiting_patients: list[str]
    requirements: list[ResourceRequirement]
    uniform_cost: AllocationPlan
    astar: AllocationPlan
    same_assignments: bool
    notes: list[str]
