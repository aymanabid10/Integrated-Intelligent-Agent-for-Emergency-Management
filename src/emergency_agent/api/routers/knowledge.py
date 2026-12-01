from __future__ import annotations

from fastapi import APIRouter, Query

from emergency_agent.knowledge.facts import Fact

from ..dependencies import AgentDep
from ..schemas import FactRequest, FactResponse

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


@router.get(
    "/facts",
    summary="List symbolic facts",
    description="Returns all knowledge-base facts, optionally filtered by predicate name.",
)
def get_facts(
    agent: AgentDep,
    predicate: str | None = Query(
        default=None,
        description="Predicate name used to filter facts, for example `HasSymptom`.",
        examples=["HasSymptom"],
    ),
) -> list[str]:
    return agent.knowledge_base.as_strings(predicate)


@router.post(
    "/facts",
    summary="Add a symbolic fact",
    description=(
        "Adds a manually supplied fact to the knowledge base. Later blocks use this endpoint "
        "to insert machine-learning and deep-learning evidence."
    ),
    response_model=FactResponse,
)
def add_fact(request: FactRequest, agent: AgentDep) -> FactResponse:
    fact = Fact(
        predicate=request.predicate,
        args=tuple(request.args),
        source=request.source,
        confidence=request.confidence,
    )
    agent.knowledge_base.add_fact(fact)
    return FactResponse(fact=str(fact), source=fact.source, confidence=fact.confidence)
