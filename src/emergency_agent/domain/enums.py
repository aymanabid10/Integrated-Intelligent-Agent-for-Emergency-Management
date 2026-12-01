from __future__ import annotations

from enum import Enum


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PatientStatus(str, Enum):
    WAITING = "waiting"
    UNDER_TREATMENT = "under_treatment"
    IN_ICU = "in_icu"
    DISCHARGED = "discharged"
    TRANSFERRED = "transferred"


class DoctorSpecialty(str, Enum):
    GENERAL = "general"
    CARDIOLOGY = "cardiology"
    EMERGENCY = "emergency"
    NEUROLOGY = "neurology"
    PULMONOLOGY = "pulmonology"


class BedType(str, Enum):
    EMERGENCY = "emergency"
    ICU = "icu"


class ResourceType(str, Enum):
    DOCTOR = "doctor"
    NURSE = "nurse"
    BED = "bed"
    EQUIPMENT = "equipment"


class AvailabilityStatus(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    BUSY = "busy"
