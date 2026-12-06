from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from emergency_agent.agent import EmergencyAgent
from emergency_agent.api.app import create_app
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "examples" / "initial_state.json"


def example_state() -> EmergencyEnvironmentState:
    return EmergencyEnvironmentState.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def prepared_agent() -> EmergencyAgent:
    agent = EmergencyAgent(example_state())
    # Simulate Block 3 evidence so Block 2 derives CriticalRisk/RequiresICU for P1.
    agent.add_knowledge_fact(
        Fact(
            predicate="DL_Risk",
            args=("P1", "Critical", 0.91),
            source="deep_learning",
            confidence=0.91,
        )
    )
    agent.derive()
    return agent


def test_search_uses_reasoning_requirements_and_prefers_icu_for_critical_patient() -> None:
    agent = prepared_agent()
    facts = set(agent.knowledge_base.as_strings())
    assert "RequiresICU(P1)" in facts
    assert "RequiresUrgentEvaluation(P1)" in facts

    plan = agent.allocate_resources(strategy="astar")
    assert plan.metrics.goal_reached is True
    assert any(
        a.patient_id == "P1" and a.resource_type == "bed" and a.resource_id == "ICU1"
        for a in plan.assignments
    )
    assert any(
        a.patient_id == "P2" and a.resource_type == "bed" and a.resource_id in {"B1", "B2"}
        for a in plan.assignments
    )
    assert not any(a.resource_id == "ICU1" and a.patient_id == "P2" for a in plan.assignments)

    # No resource assigned to multiple patients.
    used = [(a.resource_type, a.resource_id) for a in plan.assignments]
    assert len(used) == len(set(used))


def test_ucs_and_astar_find_valid_allocations_and_report_metrics() -> None:
    agent = prepared_agent()
    report = agent.compare_search_strategies()

    for plan in (report.uniform_cost, report.astar):
        assert plan.metrics.goal_reached is True
        assert plan.metrics.expanded_nodes >= 1
        assert plan.metrics.generated_nodes >= 1
        assert plan.metrics.runtime_ms >= 0.0
        assert plan.total_cost > 0
        assert plan.unmet_requirements == []

    # A* should not expand more nodes than UCS on this constrained case (usually fewer).
    assert report.astar.metrics.expanded_nodes <= report.uniform_cost.metrics.expanded_nodes
    assert report.uniform_cost.assignments
    assert report.astar.assignments
    assert report.same_assignments is True


def test_search_handles_resource_conflict_and_missing_icu() -> None:
    agent = prepared_agent()
    # Make ICU unavailable -> critical requirement cannot be fully satisfied.
    agent.environment.set_resource_availability("ICU1", False)
    plan = agent.allocate_resources(strategy="uniform_cost")
    assert plan.metrics.goal_reached is False
    assert any("ICU" in item or "bed:icu" in item for item in plan.unmet_requirements)
    assert not any(a.resource_id == "ICU1" for a in plan.assignments)


def test_search_api_endpoints() -> None:
    api = create_app()
    client = TestClient(api)
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert client.post("/environment/load", json=payload).status_code == 200

    # Add DL evidence through KB endpoint then allocate.
    evidence = client.post(
        "/knowledge/facts",
        json={
            "predicate": "DL_Risk",
            "args": ["P1", "Critical", 0.91],
            "source": "deep_learning",
            "confidence": 0.91,
        },
    )
    assert evidence.status_code == 200

    allocate = client.post(
        "/search/allocate",
        json={"strategy": "astar", "max_expansions": 2000, "confidence_threshold": 0.5},
    )
    assert allocate.status_code == 200
    body = allocate.json()
    assert body["metrics"]["goal_reached"] is True
    assert body["strategy"] == "astar"
    assert any(a["patient_id"] == "P1" and a["resource_id"] == "ICU1" for a in body["assignments"])

    compare = client.post("/search/compare", json={"max_expansions": 2000})
    assert compare.status_code == 200
    cmp_body = compare.json()
    assert cmp_body["uniform_cost"]["metrics"]["strategy"] == "uniform_cost"
    assert cmp_body["astar"]["metrics"]["strategy"] == "astar"
    assert "requirements" in cmp_body

    bad = client.post("/search/allocate", json={"strategy": "nope"})
    assert bad.status_code == 422
