"""State-space search problem for emergency resource allocation (Block 4)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from emergency_agent.domain.enums import BedType, DoctorSpecialty, PatientStatus
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact

from .models import AssignmentDecision, RequirementKind, ResourceRequirement

PRIORITY_BY_RISK = {"critical": 4, "high": 3, "medium": 2, "low": 1}
DEFERRED_RESOURCE_ID = "__deferred__"


@dataclass(frozen=True, slots=True)
class AllocationState:
    """Search state: requirement index -> assigned resource id."""

    assignments: tuple[str | None, ...]

    def assign(self, index: int, resource_id: str | None) -> AllocationState:
        values = list(self.assignments)
        values[index] = resource_id
        return AllocationState(tuple(values))

    @property
    def signature(self) -> tuple[str | None, ...]:
        return self.assignments


@dataclass(frozen=True, slots=True)
class SearchAction:
    requirement_index: int
    decision: AssignmentDecision


class AllocationProblem:
    """Resource-allocation problem derived from environment + reasoning facts."""

    def __init__(
        self,
        state: EmergencyEnvironmentState,
        requirements: list[ResourceRequirement],
    ) -> None:
        self.state = state
        self.requirements = requirements
        self._resources = self._available_resources()
        self._compatible: dict[int, tuple[str, ...]] = {
            index: tuple(self._compatible_resource_ids(req))
            for index, req in enumerate(requirements)
        }

    @property
    def initial_state(self) -> AllocationState:
        assignments: list[str | None] = [None] * len(self.requirements)
        used: set[str] = set()
        for index, req in enumerate(self.requirements):
            existing = self._existing_assignment(req)
            if existing and existing in self._compatible[index] and existing not in used:
                assignments[index] = existing
                used.add(existing)
        return AllocationState(tuple(assignments))

    def is_goal(self, node_state: AllocationState) -> bool:
        return all(
            node_state.assignments[i] is not None or not req.required
            for i, req in enumerate(self.requirements)
        )

    def actions(self, node_state: AllocationState) -> list[SearchAction]:
        index = self._next_requirement_index(node_state)
        if index is None:
            return []
        req = self.requirements[index]
        used = {resource_id for resource_id in node_state.assignments if resource_id is not None}
        actions: list[SearchAction] = []
        for resource_id in self._compatible[index]:
            if resource_id in used:
                continue
            actions.append(
                SearchAction(
                    requirement_index=index,
                    decision=AssignmentDecision(
                        patient_id=req.patient_id,
                        resource_type=req.resource_type,
                        resource_id=resource_id,
                        reason=req.reason,
                        cost=self.action_cost(req, resource_id),
                    ),
                )
            )
        if not actions and not req.required:
            actions.append(
                SearchAction(
                    requirement_index=index,
                    decision=AssignmentDecision(
                        patient_id=req.patient_id,
                        resource_type=req.resource_type,
                        resource_id=DEFERRED_RESOURCE_ID,
                        reason=f"Optional requirement deferred: {req.reason}",
                        cost=0.0,
                    ),
                )
            )
        return actions

    def apply(self, node_state: AllocationState, action: SearchAction) -> AllocationState:
        return node_state.assign(action.requirement_index, action.decision.resource_id)

    def action_cost(self, req: ResourceRequirement, resource_id: str) -> float:
        priority_penalty = (5 - req.priority) * 2.0
        resource_penalty = self._resource_penalty(req, resource_id)
        return round(priority_penalty + resource_penalty, 4)

    def heuristic(self, node_state: AllocationState) -> float:
        estimate = 0.0
        for index, req in enumerate(self.requirements):
            if node_state.assignments[index] is not None or not req.required:
                continue
            costs = [self.action_cost(req, rid) for rid in self._compatible[index]]
            if not costs:
                estimate += 100.0 + (5 - req.priority) * 10.0
            else:
                estimate += min(costs)
        return round(estimate, 4)

    def unmet_requirements(self, node_state: AllocationState) -> list[str]:
        unmet: list[str] = []
        for index, req in enumerate(self.requirements):
            if req.required and node_state.assignments[index] is None:
                unmet.append(req.label())
        return unmet

    def satisfied_requirements(self, node_state: AllocationState) -> list[str]:
        satisfied: list[str] = []
        for index, req in enumerate(self.requirements):
            value = node_state.assignments[index]
            if value is not None and value != DEFERRED_RESOURCE_ID:
                satisfied.append(req.label())
        return satisfied

    def _next_requirement_index(self, node_state: AllocationState) -> int | None:
        candidates = [
            (index, req)
            for index, req in enumerate(self.requirements)
            if node_state.assignments[index] is None
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (
                len(self._compatible[item[0]]) if self._compatible[item[0]] else 999,
                -item[1].priority,
                item[1].patient_id,
            )
        )
        return candidates[0][0]

    def _existing_assignment(self, req: ResourceRequirement) -> str | None:
        patient = self.state.patients.get(req.patient_id)
        if patient is None:
            return None
        if req.resource_type == "doctor" and patient.assigned_doctor_id:
            return patient.assigned_doctor_id
        if req.resource_type == "nurse" and patient.assigned_nurse_id:
            return patient.assigned_nurse_id
        if req.resource_type == "bed" and patient.assigned_bed_id:
            return patient.assigned_bed_id
        if req.resource_type == "equipment":
            for equipment_id in patient.assigned_equipment_ids:
                equipment = self.state.equipment.get(equipment_id)
                if equipment is None:
                    continue
                if req.equipment_type is None or equipment.equipment_type == req.equipment_type:
                    return equipment_id
        return None

    def _available_resources(self) -> dict[RequirementKind, list[str]]:
        return {
            "doctor": [d.id for d in self.state.doctors.values() if d.available],
            "nurse": [n.id for n in self.state.nurses.values() if n.available],
            "bed": [b.id for b in self.state.beds.values() if b.available],
            "equipment": [e.id for e in self.state.equipment.values() if e.available],
        }

    def _compatible_resource_ids(self, req: ResourceRequirement) -> list[str]:
        ids = self._resources.get(req.resource_type, [])
        compatible = [resource_id for resource_id in ids if self._is_compatible(req, resource_id)]
        return sorted(compatible, key=lambda rid: (self._resource_penalty(req, rid), rid))

    def _is_compatible(self, req: ResourceRequirement, resource_id: str) -> bool:
        if req.resource_type == "doctor":
            doctor = self.state.doctors.get(resource_id)
            if doctor is None:
                return False
            if req.specialty is None:
                return True
            return (
                doctor.specialty.value == req.specialty
                or doctor.specialty == DoctorSpecialty.GENERAL
            )
        if req.resource_type == "nurse":
            return resource_id in self.state.nurses
        if req.resource_type == "bed":
            bed = self.state.beds.get(resource_id)
            if bed is None:
                return False
            if req.bed_type is None:
                return True
            return bed.bed_type.value == req.bed_type
        equipment = self.state.equipment.get(resource_id)
        if equipment is None:
            return False
        if req.equipment_type is None:
            return True
        return equipment.equipment_type == req.equipment_type

    def _resource_penalty(self, req: ResourceRequirement, resource_id: str) -> float:
        if req.resource_type == "doctor":
            doctor = self.state.doctors.get(resource_id)
            if doctor is None:
                return 50.0
            if req.specialty and doctor.specialty.value == req.specialty:
                return 0.5
            if req.specialty and doctor.specialty == DoctorSpecialty.GENERAL:
                return 2.0
            return 1.0
        if req.resource_type == "bed":
            bed = self.state.beds.get(resource_id)
            if bed is None:
                return 50.0
            if req.bed_type == BedType.ICU.value and bed.bed_type == BedType.ICU:
                return 0.5
            if req.bed_type == BedType.EMERGENCY.value and bed.bed_type == BedType.EMERGENCY:
                return 0.5
            if req.bed_type != BedType.ICU.value and bed.bed_type == BedType.ICU:
                return 6.0
            return 1.0
        if req.resource_type == "equipment":
            equipment = self.state.equipment.get(resource_id)
            if equipment is None:
                return 50.0
            return 0.5 if req.equipment_type == equipment.equipment_type else 2.0
        return 0.5


def derive_requirements(
    state: EmergencyEnvironmentState,
    facts: Iterable[Fact],
) -> list[ResourceRequirement]:
    """Derive allocation requirements from reasoning facts and patient state."""
    by_patient: dict[str, set[str]] = {}
    for fact in facts:
        if fact.args:
            by_patient.setdefault(str(fact.args[0]), set()).add(fact.predicate)

    requirements: list[ResourceRequirement] = []
    for patient in sorted(state.patients.values(), key=lambda item: (item.arrival_time, item.id)):
        if patient.status not in {PatientStatus.WAITING, PatientStatus.UNDER_TREATMENT}:
            continue
        predicates = by_patient.get(patient.id, set())
        risk = _risk_level(predicates, patient)
        priority = PRIORITY_BY_RISK[risk]
        needs_icu = "RequiresICU" in predicates or "CriticalRisk" in predicates
        needs_urgent = "RequiresUrgentEvaluation" in predicates or "HighRisk" in predicates
        needs_eval = (
            needs_urgent
            or "MediumRisk" in predicates
            or patient.status == PatientStatus.WAITING
        )

        if needs_icu:
            requirements.extend(_icu_requirements(patient.id, priority))
        elif needs_eval:
            requirements.extend(_evaluation_requirements(patient.id, priority, predicates))

    seen: set[tuple[object, ...]] = set()
    unique: list[ResourceRequirement] = []
    for req in requirements:
        if req.key in seen:
            continue
        seen.add(req.key)
        unique.append(req)
    return unique


def _icu_requirements(patient_id: str, priority: int) -> list[ResourceRequirement]:
    return [
        ResourceRequirement(
            patient_id=patient_id,
            resource_type="bed",
            bed_type=BedType.ICU.value,
            priority=priority,
            reason="CriticalRisk/RequiresICU requires ICU bed",
        ),
        ResourceRequirement(
            patient_id=patient_id,
            resource_type="doctor",
            specialty=DoctorSpecialty.CARDIOLOGY.value,
            priority=priority,
            reason="Critical cardiac risk requires cardiology-capable doctor",
        ),
        ResourceRequirement(
            patient_id=patient_id,
            resource_type="equipment",
            equipment_type="monitor",
            priority=priority,
            reason="Critical patient requires monitoring",
            required=False,
        ),
    ]


def _evaluation_requirements(
    patient_id: str, priority: int, predicates: set[str]
) -> list[ResourceRequirement]:
    specialty = DoctorSpecialty.CARDIOLOGY.value if "ChestPain" in predicates else None
    return [
        ResourceRequirement(
            patient_id=patient_id,
            resource_type="bed",
            bed_type=BedType.EMERGENCY.value,
            priority=max(priority, 2),
            reason="Evaluation requires emergency bed",
        ),
        ResourceRequirement(
            patient_id=patient_id,
            resource_type="doctor",
            specialty=specialty,
            priority=max(priority, 2),
            reason="Evaluation requires doctor assessment",
        ),
    ]


def _risk_level(predicates: set[str], patient: object) -> str:
    if "CriticalRisk" in predicates or "RequiresICU" in predicates:
        return "critical"
    if "HighRisk" in predicates or "RequiresUrgentEvaluation" in predicates:
        return "high"
    if "MediumRisk" in predicates:
        return "medium"
    severity = getattr(patient, "severity", None)
    if severity is not None:
        return str(getattr(severity, "value", severity)).lower()
    return "low"
