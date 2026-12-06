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


def test_plan_generated_from_reasoning_and_search_is_valid() -> None:
    agent = prepared_agent()
    plan = agent.plan_actions(strategy="astar")

    assert plan.validation.valid is True
    assert plan.validation.unsatisfied_preconditions == []
    names = [step.action for step in plan.steps]
    assert "ReserveICUBed" in names
    assert "AssignDoctor" in names
    assert "PerformUrgentEvaluation" in names
    assert "TransferToICU" in names
    assert "StartMonitoring" in names
    assert "PerformReevaluation" in names

    # Order constraints from preconditions/effects.
    idx = {name: names.index(name) for name in names}
    assert idx["ReserveICUBed"] < idx["TransferToICU"]
    assert idx["AssignDoctor"] < idx["PerformUrgentEvaluation"]
    assert idx["PerformUrgentEvaluation"] < idx["TransferToICU"]
    assert idx["TransferToICU"] < idx["StartMonitoring"]
    assert idx["StartMonitoring"] < idx["PerformReevaluation"]

    # Uses search-selected ICU/doctor for P1.
    reserve = next(step for step in plan.steps if step.action == "ReserveICUBed")
    assert reserve.parameters["patient_id"] == "P1"
    assert reserve.parameters["bed_id"] == "ICU1"


def test_planner_does_not_generate_invalid_action_when_preconditions_missing() -> None:
    agent = prepared_agent()
    agent.environment.set_resource_availability("ICU1", False)

    plan = agent.plan_actions(strategy="astar")
    names = [step.action for step in plan.steps]
    assert "ReserveICUBed" not in names
    assert "TransferToICU" not in names
    assert plan.validation.valid is True
    assert any(
        keyword in note.lower()
        for note in plan.notes
        for keyword in ("missing preconditions", "skipped", "unmet requirement")
    )


def test_planning_api_endpoint() -> None:
    api = create_app()
    client = TestClient(api)
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert client.post("/environment/load", json=payload).status_code == 200
    assert (
        client.post(
            "/knowledge/facts",
            json={
                "predicate": "DL_Risk",
                "args": ["P1", "Critical", 0.91],
                "source": "deep_learning",
                "confidence": 0.91,
            },
        ).status_code
        == 200
    )

    response = client.post(
        "/planning/plan",
        json={"strategy": "astar", "max_expansions": 2000, "confidence_threshold": 0.5},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["validation"]["valid"] is True
    actions = [step["action"] for step in body["steps"]]
    assert actions[0] in {"ReserveICUBed", "AssignEmergencyBed", "AssignDoctor"}
    assert "PerformUrgentEvaluation" in actions

    schema = client.get("/openapi.json").json()
    assert "/planning/plan" in schema["paths"]
    assert "Planning" in {tag["name"] for tag in schema["tags"]}
