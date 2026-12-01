from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from emergency_agent.domain.entities import Patient
from emergency_agent.environment.manager import EnvironmentUpdateError

from ..dependencies import AgentDep
from ..metadata import ERROR_RESPONSES

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post(
    "",
    summary="Add a patient",
    description="Adds a patient to the environment and derives the corresponding symbolic facts.",
    responses=ERROR_RESPONSES,
)
def add_patient(patient: Patient, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.add_patient(patient)
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "added", "patient_id": patient.id}


@router.patch(
    "/{patient_id}",
    summary="Update a patient",
    description=(
        "Applies a partial JSON patch to a patient. Nested objects such as `vitals` are merged."
    ),
    responses=ERROR_RESPONSES,
)
def update_patient(patient_id: str, patch: dict[str, Any], agent: AgentDep) -> dict[str, Any]:
    try:
        updated = agent.environment.update_patient(patient_id, patch)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "updated", "patient_id": updated.id}
