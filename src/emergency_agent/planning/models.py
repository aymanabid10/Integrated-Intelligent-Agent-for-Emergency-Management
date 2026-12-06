"""Typed models for Block 5 planning."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PlanStatus = Literal["valid", "invalid", "inapplicable"]


class PlanningModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActionSpec(PlanningModel):
    name: str
    parameters: dict[str, str] = Field(default_factory=dict)
    preconditions: list[str]
    add_effects: list[str]
    delete_effects: list[str] = Field(default_factory=list)
    description: str = ""


class PlanStep(PlanningModel):
    index: int
    action: str
    parameters: dict[str, str] = Field(default_factory=dict)
    preconditions: list[str]
    add_effects: list[str]
    delete_effects: list[str] = Field(default_factory=list)
    reason: str = ""


class PlanValidation(PlanningModel):
    valid: bool
    status: PlanStatus
    satisfied_preconditions: list[str] = Field(default_factory=list)
    unsatisfied_preconditions: list[str] = Field(default_factory=list)
    message: str = ""


class ActionPlan(PlanningModel):
    goal: list[str]
    initial_facts: list[str]
    steps: list[PlanStep]
    validation: PlanValidation
    notes: list[str] = Field(default_factory=list)
