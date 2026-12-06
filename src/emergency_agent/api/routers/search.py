"""REST endpoints for Block 4 search and intelligent resource allocation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from emergency_agent.search.models import AllocationPlan, SearchComparisonReport

from ..dependencies import AgentDep
from ..schemas import SearchRequest

router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "/allocate",
    response_model=AllocationPlan,
    summary="Find a resource allocation using UCS or A*",
    description=(
        "Derives resource requirements from reasoning conclusions, then solves the "
        "allocation problem using Uniform Cost Search or A*."
    ),
)
def allocate(request: SearchRequest, agent: AgentDep) -> AllocationPlan:
    try:
        return agent.allocate_resources(
            strategy=request.strategy,
            max_expansions=request.max_expansions,
            confidence_threshold=request.confidence_threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/compare",
    response_model=SearchComparisonReport,
    summary="Compare Uniform Cost Search and A*",
    description=(
        "Runs both UCS and A* on the same allocation problem and returns solution "
        "quality and exploration metrics for comparison."
    ),
)
def compare(request: SearchRequest, agent: AgentDep) -> SearchComparisonReport:
    return agent.compare_search_strategies(
        max_expansions=request.max_expansions,
        confidence_threshold=request.confidence_threshold,
    )
