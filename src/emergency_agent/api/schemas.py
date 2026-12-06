from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from emergency_agent.domain.entities import VitalSigns
from emergency_agent.learning.models import (
    DLArchitectureName,
    MLAlgorithmName,
    RiskPrediction,
    StructuredPatientInput,
)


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


class TrainModelsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_ml_model: MLAlgorithmName | None = Field(
        default=None,
        description="Optional preferred ML algorithm; otherwise selected by CV macro-F1.",
    )
    dl_architecture: DLArchitectureName = Field(
        default="gru",
        description="Primary deep-learning sequence architecture (`gru` or `lstm`).",
    )
    compare_dl_architectures: bool = Field(
        default=True,
        description="Train and benchmark both GRU and LSTM when True.",
    )
    epochs: int = Field(default=28, ge=5, le=100)
    random_seed: int = Field(default=42, ge=0)
    regenerate_datasets: bool = Field(
        default=False,
        description="Regenerate simulated CSV/JSON datasets before training.",
    )


class StandalonePredictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "patient_id": "P1",
                "structured": {
                    "age": 68,
                    "heart_rate": 120,
                    "systolic_bp": 88,
                    "diastolic_bp": 55,
                    "oxygen_saturation": 90.0,
                    "temperature_c": 39.0,
                    "symptoms": ["Chest Pain"],
                },
                "sequence": [
                    {
                        "heart_rate": 105,
                        "systolic_bp": 110,
                        "diastolic_bp": 70,
                        "oxygen_saturation": 95.0,
                        "temperature_c": 38.0,
                    },
                    {
                        "heart_rate": 118,
                        "systolic_bp": 98,
                        "diastolic_bp": 62,
                        "oxygen_saturation": 91.0,
                        "temperature_c": 38.5,
                    },
                    {
                        "heart_rate": 132,
                        "systolic_bp": 84,
                        "diastolic_bp": 52,
                        "oxygen_saturation": 87.0,
                        "temperature_c": 39.1,
                    },
                ],
            }
        },
    )

    patient_id: str | None = Field(default=None, description="Optional identifier for fact output.")
    structured: StructuredPatientInput
    sequence: list[VitalSigns] | None = Field(
        default=None,
        description="Optional chronological vital measurements for temporal DL prediction.",
    )
    ml_model: MLAlgorithmName | None = None
    dl_architecture: DLArchitectureName | None = None


class StandalonePredictResponse(BaseModel):
    ml_prediction: RiskPrediction
    dl_prediction: RiskPrediction | None = None
    disclaimer: str


class PatientPredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apply_to_kb: bool = Field(
        default=True,
        description="Insert ML_Risk and DL_Risk into the knowledge base and rerun deduction.",
    )
    confidence_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    ml_model: MLAlgorithmName | None = None
    dl_architecture: DLArchitectureName | None = None


class LearningModelsSummaryResponse(BaseModel):
    selected_ml_model: str
    selected_dl_model: str
    available_ml_models: list[str]
    available_dl_models: list[str]
    selected_features: list[str]
    auto_predict: bool
    disclaimer: str


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy: str = Field(
        default="astar",
        pattern="^(astar|uniform_cost)$",
        description="Search strategy: 'astar' (f=g+h) or 'uniform_cost' (g only).",
    )
    max_expansions: int = Field(default=5000, ge=1, le=100000)
    confidence_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Confidence threshold used when refreshing reasoning before search.",
    )


class PlanRequest(SearchRequest):
    include_clinical_steps: bool = Field(
        default=True,
        description=(
            "Include clinically ordered steps (evaluation, transfer, monitoring, "
            "reevaluation)."
        ),
    )
