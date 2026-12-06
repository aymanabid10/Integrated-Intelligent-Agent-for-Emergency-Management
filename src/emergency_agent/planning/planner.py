"""Action planning from search-selected allocations (Block 5)."""

from __future__ import annotations

from emergency_agent.domain.enums import BedType
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.search.models import AllocationPlan, AssignmentDecision

from .actions import (
    ASSIGN_DOCTOR,
    ASSIGN_EMERGENCY_BED,
    ASSIGN_EQUIPMENT,
    ASSIGN_NURSE,
    PERFORM_REEVALUATION,
    PERFORM_URGENT_EVALUATION,
    RESERVE_ICU_BED,
    START_MONITORING,
    TRANSFER_TO_ICU,
)
from .models import ActionPlan, ActionSpec, PlanStep, PlanValidation


class _PlanState:
    def __init__(self, facts: set[str]) -> None:
        self.facts = facts

    def missing(self, preconditions: list[str]) -> list[str]:
        return [p for p in preconditions if p not in self.facts]

    def apply(self, action: ActionSpec) -> None:
        for fact in action.delete_effects:
            self.facts.discard(fact)
        for fact in action.add_effects:
            self.facts.add(fact)


class PlannerService:
    """Builds and validates ordered action plans from search allocations."""

    def build_plan(
        self,
        state: EmergencyEnvironmentState,
        allocation: AllocationPlan,
        *,
        facts: set[str] | None = None,
        include_clinical_steps: bool = True,
    ) -> ActionPlan:
        initial_facts = set(facts or set())
        planner_state = _PlanState(set(initial_facts))
        steps: list[PlanStep] = []
        notes: list[str] = [
            "Search selected the resource configuration; planning orders executable actions.",
            "Each step is validated against current symbolic facts before inclusion.",
        ]

        for unmet in allocation.unmet_requirements:
            notes.append(f"Unmet requirement: {unmet}.")

        for decision in self._order_assignments(allocation):
            spec = self._spec_for_decision(state, decision)
            missing = planner_state.missing(spec.preconditions)
            if missing:
                notes.append(
                    f"Skipped {spec.name} for {decision.patient_id}: missing preconditions "
                    f"{missing}."
                )
                continue
            self._append_step(steps, spec, reason=decision.reason)
            planner_state.apply(spec)

        if include_clinical_steps:
            self._append_clinical_steps(state, planner_state, steps)

        validation = self.validate_plan(initial_facts, steps)
        goal = [
            f"Allocated({a.patient_id},{a.resource_type},{a.resource_id})"
            for a in allocation.assignments
        ]
        return ActionPlan(
            goal=goal,
            initial_facts=sorted(initial_facts),
            steps=steps,
            validation=validation,
            notes=notes,
        )

    def validate_plan(self, initial_facts: set[str], steps: list[PlanStep]) -> PlanValidation:
        state = _PlanState(set(initial_facts))
        satisfied_all: list[str] = []
        for step in steps:
            missing = state.missing(step.preconditions)
            if missing:
                return PlanValidation(
                    valid=False,
                    status="invalid",
                    satisfied_preconditions=satisfied_all,
                    unsatisfied_preconditions=missing,
                    message=(
                        f"Step {step.index} ({step.action}) has unsatisfied "
                        f"preconditions: {missing}"
                    ),
                )
            satisfied_all.extend(step.preconditions)
            state.apply(
                ActionSpec(
                    name=step.action,
                    parameters=step.parameters,
                    preconditions=step.preconditions,
                    add_effects=step.add_effects,
                    delete_effects=step.delete_effects,
                    description=step.reason,
                )
            )
        return PlanValidation(
            valid=True,
            status="valid",
            satisfied_preconditions=sorted(set(satisfied_all)),
            unsatisfied_preconditions=[],
            message="Plan is valid for the current state.",
        )

    def _append_clinical_steps(
        self,
        state: EmergencyEnvironmentState,
        planner_state: _PlanState,
        steps: list[PlanStep],
    ) -> None:
        for patient_id in sorted(state.patients):
            doctor_id = self._assigned_doctor(patient_id, planner_state.facts)
            if doctor_id and self._has(planner_state, f"RequiresUrgentEvaluation({patient_id})"):
                self._add_if_ready(
                    steps,
                    planner_state,
                    PERFORM_URGENT_EVALUATION.build(patient_id=patient_id, doctor_id=doctor_id),
                    "Reasoning requires urgent evaluation",
                )

            icu_bed_id = self._assigned_icu_bed(patient_id, planner_state.facts, state)
            if icu_bed_id and self._has(planner_state, f"CriticalRisk({patient_id})"):
                self._add_if_ready(
                    steps,
                    planner_state,
                    TRANSFER_TO_ICU.build(patient_id=patient_id, bed_id=icu_bed_id),
                    "Critical patient transfer after ICU reservation",
                )

            if self._has(planner_state, f"PatientAssignedToICU({patient_id})"):
                self._add_if_ready(
                    steps,
                    planner_state,
                    START_MONITORING.build(patient_id=patient_id),
                    "Start monitoring after ICU transfer",
                )

            doctor_id = self._assigned_doctor(patient_id, planner_state.facts)
            if doctor_id and self._has(planner_state, f"MonitoringStarted({patient_id})"):
                self._add_if_ready(
                    steps,
                    planner_state,
                    PERFORM_REEVALUATION.build(patient_id=patient_id, doctor_id=doctor_id),
                    "Post-transfer reevaluation",
                )

    def _add_if_ready(
        self, steps: list[PlanStep], planner_state: _PlanState, spec: ActionSpec, reason: str
    ) -> None:
        if self._effects_present(planner_state, spec):
            return
        if planner_state.missing(spec.preconditions):
            return
        self._append_step(steps, spec, reason=reason)
        planner_state.apply(spec)

    @staticmethod
    def _effects_present(planner_state: _PlanState, spec: ActionSpec) -> bool:
        return bool(spec.add_effects) and all(
            effect in planner_state.facts for effect in spec.add_effects
        )

    @staticmethod
    def _has(planner_state: _PlanState, fact: str) -> bool:
        return fact in planner_state.facts

    def _order_assignments(self, allocation: AllocationPlan) -> list[AssignmentDecision]:
        priority = {req.patient_id: req.priority for req in allocation.requirements}
        resource_rank = {"bed": 0, "doctor": 1, "nurse": 2, "equipment": 3}
        return sorted(
            allocation.assignments,
            key=lambda a: (
                -priority.get(a.patient_id, 0),
                resource_rank.get(a.resource_type, 9),
                a.patient_id,
                a.resource_id,
            ),
        )

    def _spec_for_decision(
        self, state: EmergencyEnvironmentState, decision: AssignmentDecision
    ) -> ActionSpec:
        if decision.resource_type == "doctor":
            return ASSIGN_DOCTOR.build(
                patient_id=decision.patient_id, doctor_id=decision.resource_id
            )
        if decision.resource_type == "nurse":
            return ASSIGN_NURSE.build(
                patient_id=decision.patient_id, nurse_id=decision.resource_id
            )
        if decision.resource_type == "bed":
            bed = state.beds.get(decision.resource_id)
            if bed is not None and bed.bed_type == BedType.ICU:
                return RESERVE_ICU_BED.build(
                    patient_id=decision.patient_id, bed_id=decision.resource_id
                )
            return ASSIGN_EMERGENCY_BED.build(
                patient_id=decision.patient_id, bed_id=decision.resource_id
            )
        equipment = state.equipment.get(decision.resource_id)
        equipment_type = equipment.equipment_type if equipment is not None else "equipment"
        return ASSIGN_EQUIPMENT.build(
            patient_id=decision.patient_id,
            equipment_id=decision.resource_id,
            equipment_type=equipment_type,
        )

    @staticmethod
    def _append_step(steps: list[PlanStep], spec: ActionSpec, *, reason: str) -> None:
        steps.append(
            PlanStep(
                index=len(steps) + 1,
                action=spec.name,
                parameters=spec.parameters,
                preconditions=spec.preconditions,
                add_effects=spec.add_effects,
                delete_effects=spec.delete_effects,
                reason=reason,
            )
        )

    @staticmethod
    def _assigned_doctor(patient_id: str, facts: set[str]) -> str | None:
        prefix = f"DoctorAssigned({patient_id},"
        for fact in facts:
            if fact.startswith(prefix) and fact.endswith(")"):
                return fact[len(prefix) : -1]
        return None

    @staticmethod
    def _assigned_icu_bed(
        patient_id: str, facts: set[str], state: EmergencyEnvironmentState
    ) -> str | None:
        prefix = f"BedAssigned({patient_id},"
        for fact in facts:
            if fact.startswith(prefix) and fact.endswith(")"):
                bed_id = fact[len(prefix) : -1]
                bed = state.beds.get(bed_id)
                if bed is not None and bed.bed_type == BedType.ICU:
                    return bed_id
        return None
