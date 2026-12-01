from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .enums import (
    AvailabilityStatus,
    BedType,
    DoctorSpecialty,
    PatientStatus,
    Severity,
)


class DomainModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class VitalSigns(DomainModel):
    heart_rate: int = Field(gt=0, le=300)
    systolic_bp: int = Field(gt=0, le=300)
    diastolic_bp: int = Field(gt=0, le=200)
    oxygen_saturation: float = Field(ge=0, le=100)
    temperature_c: float = Field(ge=25, le=45)
    respiratory_rate: int | None = Field(default=None, gt=0, le=100)


class VitalMeasurement(DomainModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    vitals: VitalSigns


class Resource(DomainModel):
    id: str
    available: bool = True
    status: AvailabilityStatus = AvailabilityStatus.AVAILABLE

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        identifier = value.strip()
        if not identifier:
            raise ValueError("id cannot be empty")
        return identifier

    @model_validator(mode="after")
    def sync_status_with_availability(self) -> Resource:
        if self.available and self.status != AvailabilityStatus.AVAILABLE:
            object.__setattr__(self, "status", AvailabilityStatus.AVAILABLE)
        elif not self.available and self.status == AvailabilityStatus.AVAILABLE:
            object.__setattr__(self, "status", AvailabilityStatus.UNAVAILABLE)
        return self


class StaffMember(Resource):
    name: str


class Doctor(StaffMember):
    specialty: DoctorSpecialty = DoctorSpecialty.GENERAL


class Nurse(StaffMember):
    pass


class Bed(Resource):
    bed_type: BedType
    location: str | None = None


class Equipment(Resource):
    name: str
    equipment_type: str


class Patient(DomainModel):
    id: str
    name: str | None = None
    age: int = Field(ge=0, le=130)
    sex: str | None = None
    symptoms: list[str] = Field(default_factory=list)
    vitals: VitalSigns
    vital_history: list[VitalMeasurement] = Field(default_factory=list)
    arrival_time: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: PatientStatus = PatientStatus.WAITING
    severity: Severity | None = None
    predicted_risk: str | None = None
    assigned_doctor_id: str | None = None
    assigned_nurse_id: str | None = None
    assigned_bed_id: str | None = None
    assigned_equipment_ids: list[str] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        identifier = value.strip()
        if not identifier:
            raise ValueError("id cannot be empty")
        return identifier

    @field_validator("symptoms")
    @classmethod
    def normalize_symptoms(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for symptom in values:
            value = " ".join(symptom.strip().split())
            if not value:
                continue
            key = value.lower()
            if key not in seen:
                seen.add(key)
                normalized.append(value)
        return normalized


class Assignment(DomainModel):
    patient_id: str
    resource_type: str
    resource_id: str
    active: bool = True
    reason: str | None = None
