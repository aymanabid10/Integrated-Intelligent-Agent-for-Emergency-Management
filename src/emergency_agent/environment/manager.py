from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from emergency_agent.domain.entities import (
    Assignment,
    Bed,
    Doctor,
    Equipment,
    Nurse,
    Patient,
    Resource,
)
from emergency_agent.domain.enums import AvailabilityStatus, PatientStatus
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.knowledge_base import KnowledgeBase

EventCallback = Callable[[str, EmergencyEnvironmentState], None]


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in patch.items():
        current = merged.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            merged[key] = _deep_merge(current, value)
        else:
            merged[key] = value
    return merged


class EnvironmentUpdateError(ValueError):
    pass


class EnvironmentManager(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    state: EmergencyEnvironmentState = Field(default_factory=EmergencyEnvironmentState)
    knowledge_base: KnowledgeBase = Field(default_factory=KnowledgeBase)
    _listeners: list[EventCallback] = PrivateAttr(default_factory=list)

    def __init__(self, state: EmergencyEnvironmentState | None = None) -> None:
        super().__init__(state=state or EmergencyEnvironmentState())

    def model_post_init(self, context: Any) -> None:
        self.knowledge_base.rebuild_from_state(self.state)

    def subscribe(self, listener: EventCallback) -> None:
        self._listeners.append(listener)

    def load_state(self, state: EmergencyEnvironmentState) -> None:
        self._validate_state(state)
        self.state = state
        self._refresh("environment_loaded")

    def add_patient(self, patient: Patient) -> None:
        if patient.id in self.state.patients:
            raise EnvironmentUpdateError(f"Patient already exists: {patient.id}")
        self.state.patients[patient.id] = patient
        self._refresh("patient_added")

    def add_doctor(self, doctor: Doctor) -> None:
        if doctor.id in self.state.doctors:
            raise EnvironmentUpdateError(f"Doctor already exists: {doctor.id}")
        self.state.doctors[doctor.id] = doctor
        self._refresh("doctor_added")

    def add_nurse(self, nurse: Nurse) -> None:
        if nurse.id in self.state.nurses:
            raise EnvironmentUpdateError(f"Nurse already exists: {nurse.id}")
        self.state.nurses[nurse.id] = nurse
        self._refresh("nurse_added")

    def add_bed(self, bed: Bed) -> None:
        if bed.id in self.state.beds:
            raise EnvironmentUpdateError(f"Bed already exists: {bed.id}")
        self.state.beds[bed.id] = bed
        self._refresh("bed_added")

    def add_equipment(self, equipment: Equipment) -> None:
        if equipment.id in self.state.equipment:
            raise EnvironmentUpdateError(f"Equipment already exists: {equipment.id}")
        self.state.equipment[equipment.id] = equipment
        self._refresh("equipment_added")

    def update_patient(self, patient_id: str, patch: dict[str, Any]) -> Patient:
        patient = self.state.patient(patient_id)
        updated = Patient.model_validate(_deep_merge(patient.model_dump(), patch))
        self.state.patients[patient_id] = updated
        self._refresh("patient_updated")
        return updated

    def set_resource_availability(self, resource_id: str, available: bool) -> None:
        resource = self._find_resource(resource_id)
        resource.available = available
        resource.status = (
            AvailabilityStatus.AVAILABLE if available else AvailabilityStatus.UNAVAILABLE
        )
        self._refresh("resource_availability_changed")

    def assign(self, assignment: Assignment) -> None:
        patient = self.state.patient(assignment.patient_id)
        if not assignment.active:
            raise EnvironmentUpdateError("Cannot create an inactive assignment")
        if assignment.resource_type not in {"doctor", "nurse", "bed", "equipment"}:
            raise EnvironmentUpdateError(f"Unsupported resource type: {assignment.resource_type}")
        if self._resource_taken(assignment.resource_type, assignment.resource_id):
            raise EnvironmentUpdateError(
                f"Resource already assigned: {assignment.resource_type}/{assignment.resource_id}"
            )
        self._set_availability(assignment.resource_type, assignment.resource_id, False)
        self.state.assignments.append(assignment)
        if assignment.resource_type == "doctor":
            patient.assigned_doctor_id = assignment.resource_id
            patient.status = PatientStatus.UNDER_TREATMENT
        elif assignment.resource_type == "nurse":
            patient.assigned_nurse_id = assignment.resource_id
        elif assignment.resource_type == "bed":
            patient.assigned_bed_id = assignment.resource_id
            bed = self.state.beds.get(assignment.resource_id)
            if bed and bed.bed_type.value == "icu":
                patient.status = PatientStatus.IN_ICU
        else:
            if assignment.resource_id not in patient.assigned_equipment_ids:
                patient.assigned_equipment_ids.append(assignment.resource_id)
        self._refresh("assignment_created")

    def unassign(self, patient_id: str, resource_type: str, resource_id: str) -> None:
        self.state.patient(patient_id)
        matching = [
            assignment
            for assignment in self.state.assignments
            if assignment.patient_id == patient_id
            and assignment.resource_type == resource_type
            and assignment.resource_id == resource_id
            and assignment.active
        ]
        if not matching:
            raise EnvironmentUpdateError("Assignment not found")
        for assignment in matching:
            assignment.active = False
        self._set_availability(resource_type, resource_id, True)
        patient = self.state.patients[patient_id]
        if resource_type == "doctor" and patient.assigned_doctor_id == resource_id:
            patient.assigned_doctor_id = None
        elif resource_type == "nurse" and patient.assigned_nurse_id == resource_id:
            patient.assigned_nurse_id = None
        elif resource_type == "bed" and patient.assigned_bed_id == resource_id:
            patient.assigned_bed_id = None
            if patient.status == PatientStatus.IN_ICU:
                patient.status = PatientStatus.UNDER_TREATMENT
        else:
            patient.assigned_equipment_ids = [
                item for item in patient.assigned_equipment_ids if item != resource_id
            ]
        self._refresh("assignment_removed")

    def snapshot(self) -> EmergencyEnvironmentState:
        return self.state.model_copy(deep=True)

    def _refresh(self, event: str | None = None) -> None:
        self.state.sync_queues()
        self.state.timestamp = datetime.now(timezone.utc)
        self.knowledge_base.rebuild_from_state(self.state)
        if event:
            for listener in list(self._listeners):
                listener(event, self.state)

    def _validate_state(self, state: EmergencyEnvironmentState) -> None:
        identifiers = [patient.id for patient in state.patients.values()]
        if len(identifiers) != len(set(identifiers)):
            raise EnvironmentUpdateError("Duplicate patient ids")
        seen_resources: set[tuple[str, str]] = set()
        for assignment in state.assignments:
            if assignment.patient_id not in state.patients:
                raise EnvironmentUpdateError(
                    f"Assignment references unknown patient: {assignment.patient_id}"
                )
            key = (assignment.resource_type, assignment.resource_id)
            if key in seen_resources:
                raise EnvironmentUpdateError(
                    f"Resource assigned to multiple patients: {assignment.resource_id}"
                )
            seen_resources.add(key)

    def _find_resource(self, resource_id: str) -> Resource:
        for collection in self._resource_collections().values():
            if resource_id in collection:
                return collection[resource_id]
        raise EnvironmentUpdateError(f"Unknown resource: {resource_id}")

    def _resource_collections(self) -> dict[str, Mapping[str, Resource]]:
        return {
            "doctor": self.state.doctors,
            "nurse": self.state.nurses,
            "bed": self.state.beds,
            "equipment": self.state.equipment,
        }

    def _resource_taken(self, resource_type: str, resource_id: str) -> bool:
        return any(
            assignment.active
            and assignment.resource_type == resource_type
            and assignment.resource_id == resource_id
            for assignment in self.state.assignments
        )

    def _set_availability(self, resource_type: str, resource_id: str, available: bool) -> None:
        collection = self._resource_collections().get(resource_type)
        if collection is None or resource_id not in collection:
            raise EnvironmentUpdateError(f"Unknown resource: {resource_type}/{resource_id}")
        resource = collection[resource_id]
        resource.available = available
        resource.status = AvailabilityStatus.AVAILABLE if available else AvailabilityStatus.BUSY
