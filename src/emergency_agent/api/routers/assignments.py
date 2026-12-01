from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from emergency_agent.domain.entities import Assignment
from emergency_agent.environment.manager import EnvironmentUpdateError

from ..dependencies import AgentDep
from ..metadata import ERROR_RESPONSES
from ..schemas import AssignmentRequest, UnassignRequest

router = APIRouter(prefix="/assignments", tags=["Assignments"])


@router.post(
    "",
    summary="Assign a resource to a patient",
    description=(
        "Assigns a doctor, nurse, bed, or equipment item to a patient and blocks conflicting "
        "assignments of the same resource."
    ),
    responses=ERROR_RESPONSES,
)
def assign(request: AssignmentRequest, agent: AgentDep) -> dict[str, Any]:
    assignment = Assignment(
        patient_id=request.patient_id,
        resource_type=request.resource_type,
        resource_id=request.resource_id,
        reason=request.reason,
    )
    try:
        agent.environment.assign(assignment)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "assigned", "assignment": assignment.model_dump(mode="json")}


@router.delete(
    "",
    summary="Remove a patient-resource assignment",
    description="Deactivates an assignment and makes the resource available again.",
    responses=ERROR_RESPONSES,
)
def unassign(request: UnassignRequest, agent: AgentDep) -> dict[str, Any]:
    try:
        agent.environment.unassign(request.patient_id, request.resource_type, request.resource_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EnvironmentUpdateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "unassigned"}
