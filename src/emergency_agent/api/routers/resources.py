from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from emergency_agent.domain.entities import Bed, Doctor, Equipment, Nurse
from emergency_agent.environment.manager import EnvironmentUpdateError

from ..dependencies import AgentDep
from ..metadata import ERROR_RESPONSES
from ..schemas import ResourceAvailabilityRequest

router = APIRouter(prefix="/resources", tags=["Resources"])


@router.post(
    "/doctors",
    summary="Add a doctor",
    description="Adds a doctor with a specialty to the environment.",
    responses=ERROR_RESPONSES,
)
def add_doctor(doctor: Doctor, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.add_doctor(doctor)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "added", "doctor_id": doctor.id}


@router.post(
    "/nurses",
    summary="Add a nurse",
    description="Adds a nurse to the environment.",
    responses=ERROR_RESPONSES,
)
def add_nurse(nurse: Nurse, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.add_nurse(nurse)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "added", "nurse_id": nurse.id}


@router.post(
    "/beds",
    summary="Add a bed",
    description="Adds an emergency or ICU bed to the environment.",
    responses=ERROR_RESPONSES,
)
def add_bed(bed: Bed, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.add_bed(bed)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "added", "bed_id": bed.id}


@router.post(
    "/equipment",
    summary="Add medical equipment",
    description="Adds a piece of medical equipment to the environment.",
    responses=ERROR_RESPONSES,
)
def add_equipment(equipment: Equipment, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.add_equipment(equipment)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "added", "equipment_id": equipment.id}


@router.patch(
    "/availability",
    summary="Change resource availability",
    description="Marks a doctor, nurse, bed, or equipment item as available or unavailable.",
    responses=ERROR_RESPONSES,
)
def set_availability(request: ResourceAvailabilityRequest, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.set_resource_availability(request.resource_id, request.available)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "status": "updated",
        "resource_id": request.resource_id,
        "available": request.available,
    }
