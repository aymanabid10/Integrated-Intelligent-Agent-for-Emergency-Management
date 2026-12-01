from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from emergency_agent.api.app import app
from emergency_agent.domain.entities import Assignment
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.environment.manager import EnvironmentManager

client = TestClient(app)
EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "examples" / "initial_state.json"


def test_swagger_and_openapi_available() -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200

    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "Integrated Intelligent Agent for Emergency Management"
    assert "/environment/load" in schema["paths"]
    assert "/knowledge/facts" in schema["paths"]
    assert "Environment" in {tag["name"] for tag in schema["tags"]}


def test_load_example_and_symbolic_facts() -> None:
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    response = client.post("/environment/load", json=payload)
    assert response.status_code == 200

    environment = client.get("/environment").json()
    assert environment["waiting_queue"] == ["P1", "P2"]

    facts = client.get("/knowledge/facts").json()
    assert "Patient(P1)" in facts
    assert "HasSymptom(P1,ChestPain)" in facts
    assert "LowBloodPressure(P1)" in facts
    assert "Specialty(D1,cardiology)" in facts
    assert "Type(ICU1,icu)" in facts
    assert "VitalMeasurement(P1,2026-12-01T12:00:00+00:00,105,110,70,95.0,38.1)" in facts


def test_dynamic_availability_and_assignment() -> None:
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    state = EmergencyEnvironmentState.model_validate(payload)
    manager = EnvironmentManager(state)

    assert manager.state.beds["ICU1"].available is True
    manager.set_resource_availability("ICU1", False)
    assert manager.state.beds["ICU1"].available is False
    assert "Available(ICU1)" not in manager.knowledge_base.as_strings()
    assert "Unavailable(ICU1)" in manager.knowledge_base.as_strings()

    manager.set_resource_availability("ICU1", True)
    manager.assign(Assignment(patient_id="P1", resource_type="bed", resource_id="ICU1"))
    assert manager.state.beds["ICU1"].available is False
    assert manager.state.patients["P1"].assigned_bed_id == "ICU1"
    assert manager.state.patients["P1"].status.value == "in_icu"
    assert "BedAssigned(P1,ICU1)" in manager.knowledge_base.as_strings()

    manager.unassign("P1", "bed", "ICU1")
    assert manager.state.beds["ICU1"].available is True
    assert manager.state.patients["P1"].assigned_bed_id is None
    assert "BedAssigned(P1,ICU1)" not in manager.knowledge_base.as_strings()


def test_patient_update_changes_symbolic_knowledge() -> None:
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    state = EmergencyEnvironmentState.model_validate(payload)
    manager = EnvironmentManager(state)

    manager.update_patient("P2", {"vitals": {"heart_rate": 140}})
    assert manager.state.patients["P2"].vitals.heart_rate == 140
    assert "HeartRate(P2,140)" in manager.knowledge_base.as_strings()
