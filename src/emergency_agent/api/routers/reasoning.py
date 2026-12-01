"""REST endpoints for Block 2 deduction, unification, and resolution."""

from __future__ import annotations

from fastapi import APIRouter, Query

from emergency_agent.knowledge.facts import Fact
from emergency_agent.reasoning.terms import parse_fact

from ..dependencies import AgentDep
from ..schemas import (
    DeductionRequest,
    DeductionResponse,
    FactPatternRequest,
    QueryRequest,
    QueryResponse,
    RuleResponse,
    UnificationRequest,
    UnificationResponse,
)

router = APIRouter(prefix="/reasoning", tags=["Reasoning"])


@router.get(
    "/rules",
    response_model=list[RuleResponse],
    summary="List reasoning rules",
    description="Returns the active Horn rules, including ML/DL confidence guards.",
)
def list_rules(
    agent: AgentDep,
    confidence_threshold: float = Query(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Threshold shown in guarded ML/DL rules.",
    ),
) -> list[RuleResponse]:
    return [
        RuleResponse(
            name=rule.name,
            premises=list(rule.premises),
            conclusion=rule.conclusion,
            guards=list(rule.guard_descriptions),
            description=rule.description,
        )
        for rule in agent.reasoning.rules(confidence_threshold)
    ]


@router.post(
    "/unify",
    response_model=UnificationResponse,
    summary="Unify two symbolic patterns",
    description=(
        "Runs first-order unification. Use strings beginning with '?' for variables, "
        "for example RequiresSpecialist(?x,Cardiology)."
    ),
)
def unify_patterns(request: UnificationRequest, agent: AgentDep) -> UnificationResponse:
    result = agent.unify(
        _build_fact(request.left, source="unification_left"),
        _build_fact(request.right, source="unification_right"),
    )
    return UnificationResponse(**result.to_dict())


@router.post(
    "/derive",
    response_model=DeductionResponse,
    summary="Run forward-chaining deduction",
    description=(
        "Derives all conclusions from current facts and rules, persists them in the "
        "knowledge base, and returns a step-by-step inference trace."
    ),
)
def derive(request: DeductionRequest, agent: AgentDep) -> DeductionResponse:
    return DeductionResponse(**agent.derive(request.confidence_threshold).to_dict())


@router.post(
    "/query",
    response_model=QueryResponse,
    summary="Prove a logical query by resolution",
    description=(
        "Refreshes deductions, then attempts a resolution refutation for the query. "
        "Returns the answer, substitutions, resolution proof, and supporting deductions."
    ),
)
def query(request: QueryRequest, agent: AgentDep) -> QueryResponse:
    goal = _build_fact(request, source="query")
    result = agent.query(goal, request.confidence_threshold)
    return QueryResponse(**result.to_dict())


def _build_fact(request: FactPatternRequest, *, source: str) -> Fact:
    return parse_fact(request.predicate, request.args, source=source)
