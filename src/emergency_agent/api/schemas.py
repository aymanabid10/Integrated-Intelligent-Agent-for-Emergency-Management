from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ResourceAvailabilityRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"example": {"resource_id": "ICU1", "available": False}},
    )

    resource_id: str = Field(description="Identifier of the doctor, nurse, bed, or equipment item.")
    available: bool = Field(description="True to mark the resource as available, False otherwise.")


class AssignmentRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "patient_id": "P1",
                "resource_type": "bed",
                "resource_id": "ICU1",
                "reason": "Critical risk derived from the knowledge base",
            }
        },
    )

    patient_id: str = Field(description="Identifier of the patient receiving the resource.")
    resource_type: str = Field(
        description="Resource category: doctor, nurse, bed, or equipment.",
        pattern="^(doctor|nurse|bed|equipment)$",
    )
    resource_id: str = Field(description="Identifier of the resource being assigned.")
    reason: str | None = Field(default=None, description="Optional explanation for the assignment.")


class UnassignRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"patient_id": "P1", "resource_type": "bed", "resource_id": "ICU1"}
        },
    )

    patient_id: str = Field(description="Identifier of the patient.")
    resource_type: str = Field(
        description="Resource category: doctor, nurse, bed, or equipment.",
        pattern="^(doctor|nurse|bed|equipment)$",
    )
    resource_id: str = Field(description="Identifier of the resource being released.")


class FactRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "predicate": "ML_Risk",
                "args": ["P1", "High", 0.87],
                "source": "machine_learning",
                "confidence": 0.87,
            }
        },
    )

    predicate: str = Field(description="Predicate name, for example `HasSymptom` or `ML_Risk`.")
    args: list[Any] = Field(default_factory=list, description="Ordered predicate arguments.")
    source: str = Field(default="user", description="Origin of the fact.")
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional confidence value between 0 and 1.",
    )


class FactResponse(BaseModel):
    fact: str = Field(description="Rendered symbolic fact.")
    source: str = Field(description="Origin of the fact.")
    confidence: float | None = Field(default=None, description="Optional confidence value.")


class FactPatternRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"predicate": "RequiresSpecialist", "args": ["?x", "Cardiology"]}
        },
    )

    predicate: str = Field(description="Predicate name of the symbolic pattern.")
    args: list[Any] = Field(
        description="Ordered arguments; strings beginning with '?' denote variables."
    )


class UnificationRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "left": {"predicate": "RequiresSpecialist", "args": ["?x", "Cardiology"]},
                "right": {"predicate": "RequiresSpecialist", "args": ["P1", "Cardiology"]},
            }
        },
    )

    left: FactPatternRequest
    right: FactPatternRequest


class DeductionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confidence_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Minimum confidence needed to apply ML/DL evidence rules.",
    )


class QueryRequest(FactPatternRequest):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"predicate": "RequiresICU", "args": ["P1"], "confidence_threshold": 0.5}
        },
    )

    confidence_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Minimum confidence used when refreshing derived facts.",
    )


class RuleResponse(BaseModel):
    name: str
    premises: list[str]
    conclusion: str
    guards: list[str]
    description: str


class UnificationResponse(BaseModel):
    unified: bool
    left: str
    right: str
    substitution: dict[str, Any]


class DerivationStepResponse(BaseModel):
    rule: str
    iteration: int
    premises: list[str]
    substitution: dict[str, Any]
    conclusion: str
    confidence: float | None


class DeductionResponse(BaseModel):
    new_facts: list[str]
    trace: list[DerivationStepResponse]
    facts: list[str]
    iterations: int


class ResolutionStepResponse(BaseModel):
    parents: list[int]
    left_clause: str
    right_clause: str
    substitution: dict[str, Any]
    resolvent: str


class QueryResponse(BaseModel):
    query: str
    entailed: bool
    answer: str | None
    substitution: dict[str, Any]
    answers: list[dict[str, Any]]
    resolution_trace: list[ResolutionStepResponse]
    supporting_derivations: list[DerivationStepResponse]
    message: str
