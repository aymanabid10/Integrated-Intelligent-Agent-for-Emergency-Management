"""Planning action schemas and builders."""

from __future__ import annotations

from dataclasses import dataclass

from .models import ActionSpec


@dataclass(frozen=True, slots=True)
class ActionTemplate:
    name: str
    description: str


class AssignDoctor(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("AssignDoctor", "Assign an available doctor to a patient.")

    def build(self, *, patient_id: str, doctor_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "doctor_id": doctor_id},
            preconditions=[
                f"Patient({patient_id})",
                f"Waiting({patient_id})",
                f"Available({doctor_id})",
            ],
            add_effects=[
                f"DoctorAssigned({patient_id},{doctor_id})",
                f"Assigned({patient_id},doctor,{doctor_id})",
                f"Unavailable({doctor_id})",
            ],
            delete_effects=[f"Available({doctor_id})"],
            description=self.description,
        )


class AssignNurse(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("AssignNurse", "Assign an available nurse to a patient.")

    def build(self, *, patient_id: str, nurse_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "nurse_id": nurse_id},
            preconditions=[
                f"Patient({patient_id})",
                f"Waiting({patient_id})",
                f"Available({nurse_id})",
            ],
            add_effects=[
                f"NurseAssigned({patient_id},{nurse_id})",
                f"Assigned({patient_id},nurse,{nurse_id})",
                f"Unavailable({nurse_id})",
            ],
            delete_effects=[f"Available({nurse_id})"],
            description=self.description,
        )


class ReserveICUBed(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("ReserveICUBed", "Reserve an ICU bed for a critical patient.")

    def build(self, *, patient_id: str, bed_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "bed_id": bed_id},
            preconditions=[
                f"Patient({patient_id})",
                f"CriticalRisk({patient_id})",
                f"Available({bed_id})",
                f"Type({bed_id},icu)",
            ],
            add_effects=[
                f"ICUBedReserved({patient_id},{bed_id})",
                f"BedAssigned({patient_id},{bed_id})",
                f"Assigned({patient_id},bed,{bed_id})",
                f"Unavailable({bed_id})",
            ],
            delete_effects=[f"Available({bed_id})"],
            description=self.description,
        )


class AssignEmergencyBed(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("AssignEmergencyBed", "Assign an emergency bed to a patient.")

    def build(self, *, patient_id: str, bed_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "bed_id": bed_id},
            preconditions=[
                f"Patient({patient_id})",
                f"Waiting({patient_id})",
                f"Available({bed_id})",
                f"Type({bed_id},emergency)",
            ],
            add_effects=[
                f"BedAssigned({patient_id},{bed_id})",
                f"Assigned({patient_id},bed,{bed_id})",
                f"Unavailable({bed_id})",
            ],
            delete_effects=[f"Available({bed_id})"],
            description=self.description,
        )


class AssignEquipment(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("AssignEquipment", "Assign equipment to a patient.")

    def build(
        self, *, patient_id: str, equipment_id: str, equipment_type: str = "equipment"
    ) -> ActionSpec:
        preconditions = [f"Patient({patient_id})", f"Available({equipment_id})"]
        if equipment_type:
            preconditions.append(f"EquipmentType({equipment_id},{equipment_type})")
        return ActionSpec(
            name=self.name,
            parameters={
                "patient_id": patient_id,
                "equipment_id": equipment_id,
                "equipment_type": equipment_type,
            },
            preconditions=preconditions,
            add_effects=[
                f"EquipmentAssigned({patient_id},{equipment_id})",
                f"Assigned({patient_id},equipment,{equipment_id})",
                f"Unavailable({equipment_id})",
            ],
            delete_effects=[f"Available({equipment_id})"],
            description=self.description,
        )


class PerformUrgentEvaluation(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("PerformUrgentEvaluation", "Perform urgent clinical evaluation.")

    def build(self, *, patient_id: str, doctor_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "doctor_id": doctor_id},
            preconditions=[
                f"RequiresUrgentEvaluation({patient_id})",
                f"DoctorAssigned({patient_id},{doctor_id})",
            ],
            add_effects=[f"UrgentEvaluationPerformed({patient_id})"],
            delete_effects=[],
            description=self.description,
        )


class TransferToICU(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("TransferToICU", "Transfer critical patient to reserved ICU bed.")

    def build(self, *, patient_id: str, bed_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "bed_id": bed_id},
            preconditions=[
                f"CriticalRisk({patient_id})",
                f"ICUBedReserved({patient_id},{bed_id})",
                f"UrgentEvaluationPerformed({patient_id})",
            ],
            add_effects=[f"PatientAssignedToICU({patient_id})", f"InICU({patient_id})"],
            delete_effects=[f"Waiting({patient_id})"],
            description=self.description,
        )


class StartMonitoring(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("StartMonitoring", "Start continuous monitoring for ICU patient.")

    def build(self, *, patient_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id},
            preconditions=[f"PatientAssignedToICU({patient_id})"],
            add_effects=[f"MonitoringStarted({patient_id})"],
            delete_effects=[],
            description=self.description,
        )


class PerformReevaluation(ActionTemplate):
    def __init__(self) -> None:
        super().__init__("PerformReevaluation", "Reevaluate monitored patient.")

    def build(self, *, patient_id: str, doctor_id: str) -> ActionSpec:
        return ActionSpec(
            name=self.name,
            parameters={"patient_id": patient_id, "doctor_id": doctor_id},
            preconditions=[
                f"MonitoringStarted({patient_id})",
                f"DoctorAssigned({patient_id},{doctor_id})",
            ],
            add_effects=[f"ReevaluationPerformed({patient_id})"],
            delete_effects=[],
            description=self.description,
        )


ASSIGN_DOCTOR = AssignDoctor()
ASSIGN_NURSE = AssignNurse()
RESERVE_ICU_BED = ReserveICUBed()
ASSIGN_EMERGENCY_BED = AssignEmergencyBed()
ASSIGN_EQUIPMENT = AssignEquipment()
PERFORM_URGENT_EVALUATION = PerformUrgentEvaluation()
TRANSFER_TO_ICU = TransferToICU()
START_MONITORING = StartMonitoring()
PERFORM_REEVALUATION = PerformReevaluation()
