from __future__ import annotations

from datetime import datetime, timezone

from pydantic import Field

from .entities import Assignment, Bed, Doctor, DomainModel, Equipment, Nurse, Patient
from .enums import PatientStatus


class AgentObjectives(DomainModel):
    prioritize_critical_patients: bool = True
    satisfy_resource_requirements: bool = True
    reduce_waiting_time: bool = True
    avoid_resource_conflicts: bool = True
    use_resources_efficiently: bool = True
    custom_objectives: list[str] = Field(default_factory=list)


class EmergencyEnvironmentState(DomainModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    patients: dict[str, Patient] = Field(default_factory=dict)
    doctors: dict[str, Doctor] = Field(default_factory=dict)
    nurses: dict[str, Nurse] = Field(default_factory=dict)
    beds: dict[str, Bed] = Field(default_factory=dict)
    equipment: dict[str, Equipment] = Field(default_factory=dict)
    assignments: list[Assignment] = Field(default_factory=list)
    waiting_queue: list[str] = Field(default_factory=list)
    objectives: AgentObjectives = Field(default_factory=AgentObjectives)

    def patient(self, patient_id: str) -> Patient:
        try:
            return self.patients[patient_id]
        except KeyError as exc:
            raise KeyError(f"Unknown patient: {patient_id}") from exc

    def sync_queues(self) -> None:
        waiting = [
            patient for patient in self.patients.values() if patient.status == PatientStatus.WAITING
        ]
        self.waiting_queue = [
            patient.id
            for patient in sorted(waiting, key=lambda patient: (patient.arrival_time, patient.id))
        ]
