from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from emergency_agent.agent import EmergencyAgent
from emergency_agent.api.app import app
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact
from emergency_agent.knowledge.knowledge_base import KnowledgeBase
from emergency_agent.reasoning.engine import ReasoningEngine
from emergency_agent.reasoning.terms import Variable

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "examples" / "initial_state.json"
client = TestClient(app)


def example_state() -> EmergencyEnvironmentState:
    return EmergencyEnvironmentState.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_forward_chaining_derives_spec_conclusions() -> None:
    agent = EmergencyAgent(example_state())
    facts = set(agent.knowledge_base.as_strings())

    assert "ChestPain(P1)" in facts
    assert "HighRisk(P1)" in facts
    assert "RequiresUrgentEvaluation(P1)" in facts
    assert "RequiresICU(P1)" not in facts


def test_ml_dl_evidence_propagates_to_resolution() -> None:
    agent = EmergencyAgent(example_state())
    agent.add_knowledge_fact(
        Fact(
            predicate="DL_Risk",
            args=("P1", "Critical", 0.91),
            source="deep_learning",
            confidence=0.91,
        )
    )
    facts = set(agent.knowledge_base.as_strings())

    assert "CriticalRisk(P1)" in facts
    assert "RequiresICU(P1)" in facts

    result = agent.query(Fact(predicate="RequiresICU", args=("P1",)))
    assert result.entailed is True
    assert result.answer == "RequiresICU(P1)"
    assert result.steps
    assert any(step.conclusion == "CriticalRisk(P1)" for step in result.supporting_derivations)


def test_unification_and_variable_query() -> None:
    engine = ReasoningEngine()
    result = engine.unify(
        Fact(predicate="RequiresSpecialist", args=(Variable("x"), "Cardiology")),
        Fact(predicate="RequiresSpecialist", args=("P1", "Cardiology")),
    )

    assert result.unified is True
    assert result.substitution == {"x": "P1"}

    kb = KnowledgeBase.from_state(example_state())
    kb.add_fact(Fact(predicate="RequiresSpecialist", args=("P1", "Cardiology")))
    query_result = engine.query(
        kb, Fact(predicate="RequiresSpecialist", args=(Variable("x"), "Cardiology"))
    )

    assert query_result.entailed is True
    assert query_result.answer == "RequiresSpecialist(P1,Cardiology)"


def test_confidence_threshold_controls_evidence_rules() -> None:
    kb = KnowledgeBase.from_state(example_state())
    kb.add_fact(Fact(predicate="DL_Risk", args=("P2", "Critical", 0.2), source="deep_learning"))
    engine = ReasoningEngine(confidence_threshold=0.5)

    weak = engine.derive(kb)
    assert "CriticalRisk(P2)" not in weak.new_facts

    strong = engine.derive(kb, confidence_threshold=0.1)
    assert "CriticalRisk(P2)" in strong.new_facts
    assert "RequiresICU(P2)" in strong.new_facts


def test_asserted_facts_survive_environment_updates() -> None:
    agent = EmergencyAgent(example_state())
    evidence = Fact(
        predicate="DL_Risk",
        args=("P1", "Critical", 0.91),
        source="deep_learning",
        confidence=0.91,
    )
    agent.add_knowledge_fact(evidence)

    agent.environment.update_patient("P1", {"vitals": {"heart_rate": 140}})

    assert str(evidence) in agent.knowledge_base.as_strings()
    assert "HeartRate(P1,140)" in agent.knowledge_base.as_strings()
    assert "RequiresICU(P1)" in agent.knowledge_base.as_strings()


def test_reasoning_api_exposes_rules_derivation_unification_and_queries() -> None:
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert client.post("/environment/load", json=payload).status_code == 200

    rules = client.get("/reasoning/rules").json()
    rule_names = {rule["name"] for rule in rules}
    assert "chest_pain_low_blood_pressure" in rule_names
    assert "dl_critical_risk" in rule_names

    unification = client.post(
        "/reasoning/unify",
        json={
            "left": {"predicate": "RequiresSpecialist", "args": ["?x", "Cardiology"]},
            "right": {"predicate": "RequiresSpecialist", "args": ["P1", "Cardiology"]},
        },
    )
    assert unification.status_code == 200
    assert unification.json()["substitution"] == {"x": "P1"}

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

    derivation = client.post("/reasoning/derive", json={"confidence_threshold": 0.5})
    assert derivation.status_code == 200
    assert "CriticalRisk(P1)" in derivation.json()["new_facts"]

    query = client.post(
        "/reasoning/query",
        json={"predicate": "RequiresICU", "args": ["P1"], "confidence_threshold": 0.5},
    )
    assert query.status_code == 200
    assert query.json()["entailed"] is True
    assert query.json()["resolution_trace"]
