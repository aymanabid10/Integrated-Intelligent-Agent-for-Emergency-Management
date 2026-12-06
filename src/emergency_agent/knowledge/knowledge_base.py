from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from emergency_agent.domain.entities import Patient
from emergency_agent.domain.enums import PatientStatus
from emergency_agent.domain.state import EmergencyEnvironmentState

from .facts import Fact


class KnowledgeBase:
    """Stores asserted facts and facts derived from the environment separately.

    Asserted facts are supplied by users or by later learning components, so they
    survive environment rebuilds. Derived facts are regenerated from the current
    state and are safe to discard whenever that state changes.
    """

    def __init__(self) -> None:
        self._asserted_facts: set[Fact] = set()
        self._derived_facts: set[Fact] = set()
        self._by_predicate: dict[str, set[Fact]] = defaultdict(set)

    @property
    def facts(self) -> set[Fact]:
        return self._asserted_facts | self._derived_facts

    @property
    def asserted_facts(self) -> set[Fact]:
        return set(self._asserted_facts)

    @property
    def derived_facts(self) -> set[Fact]:
        return set(self._derived_facts)

    @property
    def asserted_fact_count(self) -> int:
        return len(self._asserted_facts)

    def clear(self) -> None:
        """Remove every asserted and derived fact."""
        self._asserted_facts.clear()
        self._derived_facts.clear()
        self._by_predicate.clear()

    def clear_derived(self, source: str | None = None) -> int:
        """Remove derived facts, optionally restricted to a single source."""
        removable = {
            fact
            for fact in self._derived_facts
            if source is None or fact.source == source
        }
        for fact in removable:
            self._derived_facts.discard(fact)
            self._unindex(fact)
        return len(removable)

    def add_fact(self, fact: Fact) -> bool:
        """Assert a fact that must survive environment rebuilds."""
        if fact in self._asserted_facts:
            return False
        if fact in self._derived_facts:
            self._derived_facts.discard(fact)
        self._asserted_facts.add(fact)
        self._by_predicate[fact.predicate].add(fact)
        return True

    def add_derived_fact(self, fact: Fact) -> bool:
        """Add a regenerable fact produced from state or logical inference."""
        if fact in self.facts:
            return False
        self._derived_facts.add(fact)
        self._by_predicate[fact.predicate].add(fact)
        return True

    def add_facts(self, facts: Iterable[Fact]) -> int:
        return sum(1 for fact in facts if self.add_fact(fact))

    def remove_asserted_facts(
        self,
        *,
        predicate: str | None = None,
        first_arg: Any | None = None,
        source: str | None = None,
    ) -> int:
        """Remove asserted facts matching optional predicate, first argument, and source."""
        removable = {
            fact
            for fact in self._asserted_facts
            if (predicate is None or fact.predicate == predicate)
            and (first_arg is None or (bool(fact.args) and fact.args[0] == first_arg))
            and (source is None or fact.source == source)
        }
        for fact in removable:
            self._asserted_facts.discard(fact)
            self._unindex(fact)
        return len(removable)

    def replace_patient_fact(self, patient_id: str, fact: Fact) -> bool:
        """Replace any prior asserted fact for the same predicate and patient."""
        self.remove_asserted_facts(predicate=fact.predicate, first_arg=patient_id)
        return self.add_fact(fact)

    def has_fact(self, fact: Fact) -> bool:
        return fact in self.facts

    def query(self, predicate: str | None = None) -> list[Fact]:
        if predicate is None:
            return sorted(self.facts, key=str)
        return sorted(self._by_predicate.get(predicate, set()), key=str)

    def as_strings(self, predicate: str | None = None) -> list[str]:
        return [str(fact) for fact in self.query(predicate)]

    @classmethod
    def from_state(cls, state: EmergencyEnvironmentState) -> KnowledgeBase:
        kb = cls()
        kb.rebuild_from_state(state)
        return kb

    def rebuild_from_state(self, state: EmergencyEnvironmentState) -> None:
        """Replace state-derived facts while keeping asserted evidence."""
        self.clear_derived()
        for patient in state.patients.values():
            self._add_patient_facts(patient)
        for doctor in state.doctors.values():
            self._add("Doctor", doctor.id)
            self._add("Specialty", doctor.id, doctor.specialty.value)
            self._add("Available" if doctor.available else "Unavailable", doctor.id)
            self._add("StaffStatus", doctor.id, doctor.status.value)
        for nurse in state.nurses.values():
            self._add("Nurse", nurse.id)
            self._add("Available" if nurse.available else "Unavailable", nurse.id)
            self._add("StaffStatus", nurse.id, nurse.status.value)
        for bed in state.beds.values():
            self._add("Bed", bed.id)
            self._add("Type", bed.id, bed.bed_type.value)
            self._add("Available" if bed.available else "Unavailable", bed.id)
            self._add("BedStatus", bed.id, bed.status.value)
            if bed.location:
                self._add("Location", bed.id, bed.location)
        for equipment in state.equipment.values():
            self._add("Equipment", equipment.id)
            self._add("EquipmentType", equipment.id, equipment.equipment_type)
            self._add("Available" if equipment.available else "Unavailable", equipment.id)
            self._add("EquipmentStatus", equipment.id, equipment.status.value)
        for assignment in state.assignments:
            if assignment.active:
                self._add(
                    "Assigned",
                    assignment.patient_id,
                    assignment.resource_type,
                    assignment.resource_id,
                )
        self._add_objective_facts(state)

    def _add(self, predicate: str, *args: Any) -> None:
        self.add_derived_fact(Fact(predicate=predicate, args=args))

    def _unindex(self, fact: Fact) -> None:
        if fact in self.facts:
            return
        facts = self._by_predicate.get(fact.predicate)
        if facts is None:
            return
        facts.discard(fact)
        if not facts:
            self._by_predicate.pop(fact.predicate, None)

    def _add_objective_facts(self, state: EmergencyEnvironmentState) -> None:
        objectives = state.objectives
        entries = (
            ("prioritize_critical_patients", objectives.prioritize_critical_patients),
            ("satisfy_resource_requirements", objectives.satisfy_resource_requirements),
            ("reduce_waiting_time", objectives.reduce_waiting_time),
            ("avoid_resource_conflicts", objectives.avoid_resource_conflicts),
            ("use_resources_efficiently", objectives.use_resources_efficiently),
        )
        for name, enabled in entries:
            self._add("Objective", name, enabled)
        for objective in objectives.custom_objectives:
            self._add("Objective", objective, True)

    def _add_patient_facts(self, patient: Patient) -> None:
        self._add("Patient", patient.id)
        self._add("Age", patient.id, patient.age)
        self._add("HeartRate", patient.id, patient.vitals.heart_rate)
        self._add(
            "BloodPressure",
            patient.id,
            patient.vitals.systolic_bp,
            patient.vitals.diastolic_bp,
        )
        self._add("OxygenSaturation", patient.id, patient.vitals.oxygen_saturation)
        self._add("Temperature", patient.id, patient.vitals.temperature_c)
        if patient.vitals.respiratory_rate is not None:
            self._add("RespiratoryRate", patient.id, patient.vitals.respiratory_rate)
        self._add("PatientStatus", patient.id, patient.status.value)
        self._add("ArrivalTime", patient.id, patient.arrival_time.isoformat())
        if patient.status == PatientStatus.WAITING:
            self._add("Waiting", patient.id)
        if patient.status == PatientStatus.UNDER_TREATMENT:
            self._add("UnderTreatment", patient.id)
        if patient.status == PatientStatus.IN_ICU:
            self._add("InICU", patient.id)
        if patient.severity:
            self._add("Severity", patient.id, patient.severity.value)
        if patient.predicted_risk:
            self._add("PredictedRisk", patient.id, patient.predicted_risk)
        if patient.vitals.systolic_bp < 90 or patient.vitals.diastolic_bp < 60:
            self._add("LowBloodPressure", patient.id)
        if patient.vitals.oxygen_saturation < 92:
            self._add("LowOxygenSaturation", patient.id)
        if patient.vitals.temperature_c >= 38:
            self._add("HighTemperature", patient.id)
        for symptom in patient.symptoms:
            self._add("HasSymptom", patient.id, self._symptom_token(symptom))
        if patient.assigned_doctor_id:
            self._add("DoctorAssigned", patient.id, patient.assigned_doctor_id)
        if patient.assigned_nurse_id:
            self._add("NurseAssigned", patient.id, patient.assigned_nurse_id)
        if patient.assigned_bed_id:
            self._add("BedAssigned", patient.id, patient.assigned_bed_id)
        for equipment_id in patient.assigned_equipment_ids:
            self._add("EquipmentAssigned", patient.id, equipment_id)
        for measurement in patient.vital_history:
            self._add(
                "VitalMeasurement",
                patient.id,
                measurement.timestamp.isoformat(),
                measurement.vitals.heart_rate,
                measurement.vitals.systolic_bp,
                measurement.vitals.diastolic_bp,
                measurement.vitals.oxygen_saturation,
                measurement.vitals.temperature_c,
            )

    @staticmethod
    def _symptom_token(symptom: str) -> str:
        return "".join(part.capitalize() for part in symptom.replace("-", " ").split())
