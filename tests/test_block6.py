from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from emergency_agent.agent import EmergencyAgent
from emergency_agent.api.app import create_app
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "examples" / "initial_state.json"


def prepared_agent() -> EmergencyAgent:
    state = EmergencyEnvironmentState.model_validate(
        json.loads(EXAMPLE.read_text(encoding="utf-8"))
    )
    agent = EmergencyAgent(state)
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


def test_environment_change_marks_plan_stale_and_adaptation_cycle_replans() -> None:
    agent = prepared_agent()
    plan = agent.plan_actions(strategy="astar")
    assert plan.validation.valid is True
    assert any(step.parameters.get("bed_id") == "ICU1" for step in plan.steps)

    agent.environment.set_resource_availability("ICU1", False)
    status = agent.adaptation_status()
    assert status.pending_replan is True
    assert status.stale_plan is True
    assert status.last_event is not None
    assert status.last_event.event == "resource_availability_changed"

    record = agent.run_adaptation_cycle(reason="icu unavailable")
    assert record.replanned is True
    assert record.plan_valid is True
    assert agent.last_plan is not None
    assert not any(
        step.parameters.get("bed_id") == "ICU1" and step.action == "ReserveICUBed"
        for step in agent.last_plan.steps
    )
    assert agent.adaptation_status().pending_replan is False


def test_adaptation_api_status_and_run() -> None:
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
    assert client.post("/planning/plan", json={"strategy": "astar"}).status_code == 200

    status = client.get("/adaptation/status")
    assert status.status_code == 200
    body = status.json()
    assert body["pending_replan"] is False
    assert body["policy"]["auto_derive"] is True

    # Change environment -> should become stale
    assert (
        client.patch(
            "/resources/availability",
            json={"resource_id": "ICU1", "available": False},
        ).status_code
        == 200
    )
    stale = client.get("/adaptation/status").json()
    assert stale["stale_plan"] is True
    assert stale["pending_replan"] is True

    run = client.post("/adaptation/run", params={"reason": "icu down", "plan": True})
    assert run.status_code == 200
    rec = run.json()
    assert rec["replanned"] is True
    assert rec["plan_valid"] is True

    schema = client.get("/openapi.json").json()
    assert "/adaptation/status" in schema["paths"]
    assert "/adaptation/run" in schema["paths"]
    assert "Adaptation" in {tag["name"] for tag in schema["tags"]}
