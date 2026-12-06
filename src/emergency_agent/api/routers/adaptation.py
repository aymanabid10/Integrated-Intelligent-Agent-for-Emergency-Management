from __future__ import annotations

from fastapi import APIRouter

from emergency_agent.adaptation.models import AdaptationPolicy, AdaptationRecord, AdaptationStatus
from emergency_agent.api.dependencies import AgentDep

router = APIRouter(prefix="/adaptation", tags=["Adaptation"])


@router.get(
    "/status",
    summary="Get adaptation status",
    description="Returns whether the current plan is stale and the last adaptation record.",
    response_model=AdaptationStatus,
)
def get_status(agent: AgentDep) -> AdaptationStatus:
    return agent.adaptation_status()


@router.post(
    "/policy",
    summary="Set adaptation policy",
    description="Configure automatic derive/predict/replan behavior on environment changes.",
    response_model=AdaptationPolicy,
)
def set_policy(agent: AgentDep, policy: AdaptationPolicy) -> AdaptationPolicy:
    return agent.set_adaptation_policy(policy)


@router.post(
    "/run",
    summary="Run adaptation cycle",
    description=(
        "Refresh reasoning (and optionally predictions), then recompute search allocation "
        "and an action plan for the current environment state."
    ),
    response_model=AdaptationRecord,
)
def run_cycle(
    agent: AgentDep,
    predict: bool | None = None,
    plan: bool = True,
    reason: str = "manual adaptation cycle",
) -> AdaptationRecord:
    return agent.run_adaptation_cycle(reason=reason, predict=predict, plan=plan)
