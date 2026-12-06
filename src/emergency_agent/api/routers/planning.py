"""REST endpoints for Block 5 planning and intelligent decision making."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from emergency_agent.planning.models import ActionPlan

from ..dependencies import AgentDep
from ..schemas import PlanRequest

router = APIRouter(prefix="/planning", tags=["Planning"])


@router.post(
    "/plan",
    response_model=ActionPlan,
    summary="Generate an action plan from reasoning + search",
    description=(
        "Derives requirements, selects a resource allocation via search, then builds an "
        "ordered action plan with explicit preconditions/effects and validation."
    ),
)
def create_plan(request: PlanRequest, agent: AgentDep) -> ActionPlan:
    try:
        return agent.plan_actions(
            strategy=request.strategy,
            max_expansions=request.max_expansions,
            confidence_threshold=request.confidence_threshold,
            include_clinical_steps=request.include_clinical_steps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
