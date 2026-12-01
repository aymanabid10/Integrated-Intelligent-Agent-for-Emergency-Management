from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from emergency_agent.domain.state import EmergencyEnvironmentState

from ..dependencies import AgentDep

router = APIRouter(prefix="/environment", tags=["Environment"])


@router.get(
    "",
    summary="Get current environment state",
    description=(
        "Returns current patients, resources, assignments, waiting queue, and objectives."
    ),
    response_model=EmergencyEnvironmentState,
)
def get_environment(agent: AgentDep) -> EmergencyEnvironmentState:
    return agent.state


@router.post(
    "/load",
    summary="Load a complete environment state",
    description=(
        "Replaces the current environment with the supplied JSON state and rebuilds the "
        "symbolic knowledge base."
    ),
)
def load_environment(state: EmergencyEnvironmentState, agent: AgentDep) -> dict[str, Any]:
    agent.perceive(state)
    return {"status": "loaded", "summary": agent.describe()}
