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
