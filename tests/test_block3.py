from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from emergency_agent.agent import EmergencyAgent
from emergency_agent.api.app import app, create_app
from emergency_agent.domain.entities import VitalSigns
from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact
from emergency_agent.learning.dataset import (
    canonicalize_symptom,
    generate_sequence_dataset,
    generate_tabular_dataset,
    load_or_generate_sequence_dataset,
    load_or_generate_tabular_dataset,
    save_datasets,
)
from emergency_agent.learning.models import MLAlgorithmName, StructuredPatientInput
from emergency_agent.learning.sequence import SequenceRiskPredictor
from emergency_agent.learning.service import RiskLearningService
from emergency_agent.learning.tabular import TabularRiskPredictor

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "examples" / "initial_state.json"
client = TestClient(app)


def example_state() -> EmergencyEnvironmentState:
    return EmergencyEnvironmentState.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_dataset_generation_and_symptom_normalization(tmp_path: Path) -> None:
    assert canonicalize_symptom("Chest Pain") == "chest_pain"
    assert canonicalize_symptom("ChestPain") == "chest_pain"
    assert canonicalize_symptom("Shortness of Breath") == "shortness_of_breath"

    tabular_df = generate_tabular_dataset(n_samples=300, seed=7)
    assert len(tabular_df) == 300
    assert set(tabular_df["risk_level"]).issubset({"Low", "Medium", "High", "Critical"})
    assert tabular_df["respiratory_rate"].isna().sum() > 0

    sequences = generate_sequence_dataset(n_samples=120, seed=7)
    assert len(sequences) == 120
    assert all(len(sample.steps) >= 3 for sample in sequences)

    tabular_path, seq_path = save_datasets(
        tmp_path, tabular_samples=200, sequence_samples=100, seed=7
    )
    assert tabular_path.exists()
    assert seq_path.exists()

    # Verify loading both repo-level datasets and newly saved datasets from disk.
    loaded_tab = load_or_generate_tabular_dataset(tmp_path)
    loaded_seq = load_or_generate_sequence_dataset(tmp_path)
    assert len(loaded_tab) == 200
    assert len(loaded_seq) == 100

    repo_tab = load_or_generate_tabular_dataset()
    repo_seq = load_or_generate_sequence_dataset()
    assert len(repo_tab) == 1200
    assert len(repo_seq) == 900


def test_training_evaluation_persistence_and_temporal_distinction(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "datasets"
    artifacts_dir = tmp_path / "models"
    service = RiskLearningService(dataset_dir=dataset_dir, artifacts_dir=artifacts_dir)
    report = service.train(epochs=18, random_state=42, retrain_datasets=True)

    assert len(report.ml_models) == 5
    assert {item.model_name for item in report.ml_models} == {
        "logistic_regression",
        "decision_tree",
        "random_forest",
        "svm",
        "knn",
    }
    assert {item.model_name for item in report.dl_models} == {"temporal_gru", "temporal_lstm"}
    assert report.tabular_dataset.selected_features

    best_ml = next(
        item for item in report.ml_models if item.model_name == report.selected_ml_model
    )
    best_dl = next(
        item for item in report.dl_models if item.model_name == report.selected_dl_model
    )
    assert best_ml.accuracy >= 0.80
    assert best_ml.f1_macro >= 0.78
    assert best_dl.accuracy >= 0.85
    assert best_dl.f1_macro >= 0.85
    assert len(best_ml.confusion_matrix) == 4
    assert len(best_dl.confusion_matrix) == 4

    # Reload persisted artifacts cleanly (including torch weights_only=True).
    reloaded = RiskLearningService(dataset_dir=dataset_dir, artifacts_dir=artifacts_dir)
    reloaded.ensure_ready()

    # PDF page 5 structured ML example.
    ml_pred, dl_pred = reloaded.predict_standalone(
        StructuredPatientInput(
            age=68,
            heart_rate=120,
            systolic_bp=88,
            diastolic_bp=55,
            oxygen_saturation=90.0,
            temperature_c=39.0,
            symptoms=["Chest Pain"],
        ),
        sequence=[
            VitalSigns(
                heart_rate=105, systolic_bp=110, diastolic_bp=70,
                oxygen_saturation=95.0, temperature_c=38.0,
            ),
            VitalSigns(
                heart_rate=112, systolic_bp=105, diastolic_bp=66,
                oxygen_saturation=93.0, temperature_c=38.2,
            ),
            VitalSigns(
                heart_rate=118, systolic_bp=98, diastolic_bp=62,
                oxygen_saturation=91.0, temperature_c=38.5,
            ),
            VitalSigns(
                heart_rate=125, systolic_bp=90, diastolic_bp=58,
                oxygen_saturation=89.0, temperature_c=38.8,
            ),
            VitalSigns(
                heart_rate=132, systolic_bp=84, diastolic_bp=52,
                oxygen_saturation=87.0, temperature_c=39.1,
            ),
        ],
        patient_id="P1",
    )
    assert ml_pred.risk_level in {"High", "Critical"}
    assert ml_pred.confidence >= 0.5
    assert dl_pred is not None
    assert dl_pred.risk_level == "Critical"
    assert dl_pred.confidence >= 0.7

    # Complementary DL capability: identical final vitals with opposite trajectories.
    recovering = reloaded.sequence.predict_steps(
        [
            VitalSigns(
                heart_rate=124, systolic_bp=92, diastolic_bp=58,
                oxygen_saturation=89.0, temperature_c=38.8, respiratory_rate=25,
            ),
            VitalSigns(
                heart_rate=116, systolic_bp=98, diastolic_bp=62,
                oxygen_saturation=91.0, temperature_c=38.4, respiratory_rate=23,
            ),
            VitalSigns(
                heart_rate=108, systolic_bp=104, diastolic_bp=66,
                oxygen_saturation=93.0, temperature_c=38.1, respiratory_rate=21,
            ),
        ]
    )
    deteriorating = reloaded.sequence.predict_steps(
        [
            VitalSigns(
                heart_rate=80, systolic_bp=122, diastolic_bp=78,
                oxygen_saturation=98.0, temperature_c=37.0, respiratory_rate=16,
            ),
            VitalSigns(
                heart_rate=94, systolic_bp=113, diastolic_bp=72,
                oxygen_saturation=95.5, temperature_c=37.5, respiratory_rate=18,
            ),
            VitalSigns(
                heart_rate=108, systolic_bp=104, diastolic_bp=66,
                oxygen_saturation=93.0, temperature_c=38.1, respiratory_rate=21,
            ),
        ]
    )
    assert recovering.risk_level in {"Low", "Medium"}
    assert deteriorating.risk_level in {"High", "Critical"}
    assert recovering.risk_level != deteriorating.risk_level

    # Verify every trained ML candidate and both DL architectures produce valid distributions.
    sample_input = StructuredPatientInput(
        age=55,
        sex=None,
        heart_rate=102,
        systolic_bp=112,
        diastolic_bp=72,
        oxygen_saturation=94.0,
        temperature_c=38.4,
        respiratory_rate=None,
        symptoms=["ChestPain", "Unknown Custom Symptom"],
    )
    ml_candidates: tuple[MLAlgorithmName, ...] = (
        "logistic_regression",
        "decision_tree",
        "random_forest",
        "svm",
        "knn",
    )
    for ml_algo in ml_candidates:
        pred = reloaded.tabular.predict_input(sample_input, model_name=ml_algo)
        assert abs(sum(pred.probabilities.values()) - 1.0) < 1e-2

    for arch in ("gru", "lstm"):
        dl_arch_pred = reloaded.sequence.predict_steps(
            [
                VitalSigns(
                    heart_rate=110, systolic_bp=105, diastolic_bp=68,
                    oxygen_saturation=93.0, temperature_c=38.3, respiratory_rate=None,
                ),
                VitalSigns(
                    heart_rate=122, systolic_bp=94, diastolic_bp=60,
                    oxygen_saturation=90.0, temperature_c=38.8, respiratory_rate=None,
                ),
            ],
            architecture=arch,
        )
        assert dl_arch_pred.model_name == f"temporal_{arch}"
        assert abs(sum(dl_arch_pred.probabilities.values()) - 1.0) < 1e-2


def test_unfitted_and_empty_sequence_guards() -> None:
    unfitted_ml = TabularRiskPredictor()
    with pytest.raises(RuntimeError):
        unfitted_ml.predict_input(
            StructuredPatientInput(
                age=40, heart_rate=80, systolic_bp=120, diastolic_bp=80,
                oxygen_saturation=98.0, temperature_c=37.0,
            )
        )

    unfitted_dl = SequenceRiskPredictor()
    with pytest.raises(RuntimeError):
        unfitted_dl.predict_steps(
            [
                VitalSigns(
                    heart_rate=80, systolic_bp=120, diastolic_bp=80,
                    oxygen_saturation=98.0, temperature_c=37.0,
                )
            ]
        )

    service = RiskLearningService()
    service.ensure_ready()
    with pytest.raises(ValueError):
        service.sequence.predict_steps([])


def test_agent_integrates_ml_dl_predictions_with_reasoning() -> None:
    agent = EmergencyAgent(example_state())

    assessment_p1 = agent.predict_patient_risk("P1")
    assert assessment_p1.ml_prediction.risk_level in {"High", "Critical"}
    assert assessment_p1.dl_prediction.risk_level == "Critical"
    assert assessment_p1.requires_urgent_evaluation is True
    assert assessment_p1.requires_icu is True

    facts = set(agent.knowledge_base.as_strings())
    assert any(fact.startswith("ML_Risk(P1,") for fact in facts)
    assert any(fact.startswith("DL_Risk(P1,Critical,") for fact in facts)
    assert "CriticalRisk(P1)" in facts
    assert "RequiresICU(P1)" in facts

    query_result = agent.query(Fact(predicate="RequiresICU", args=("P1",)))
    assert query_result.entailed is True
    assert query_result.steps

    assessment_p2 = agent.predict_patient_risk("P2")
    assert assessment_p2.ml_prediction.risk_level in {"Low", "Medium"}
    assert assessment_p2.requires_icu is False
    assert "RequiresICU(P2)" not in set(agent.knowledge_base.as_strings())

    # Confidence threshold higher than DL probability prevents CriticalRisk/RequiresICU rules.
    strict_assessment = agent.predict_patient_risk("P1", confidence_threshold=0.995)
    assert strict_assessment.requires_icu is False
    assert "RequiresICU(P1)" not in set(agent.knowledge_base.as_strings())

    # apply_to_knowledge_base=False predicts without mutating KB facts.
    clean_agent = EmergencyAgent(example_state())
    preview = clean_agent.predict_patient_risk("P1", apply_to_knowledge_base=False)
    assert preview.dl_prediction.risk_level == "Critical"
    assert not any(fact.startswith("ML_Risk(") for fact in clean_agent.knowledge_base.as_strings())
    assert not any(fact.startswith("DL_Risk(") for fact in clean_agent.knowledge_base.as_strings())

    # Verify medium risk + chest pain rule bridge and selective fact removal.
    clean_agent.add_knowledge_fact(
        Fact(
            predicate="ML_Risk",
            args=("P2", "Medium", 0.85),
            source="machine_learning",
            confidence=0.85,
        )
    )
    clean_agent.add_knowledge_fact(
        Fact(predicate="HasSymptom", args=("P2", "ChestPain"), source="user")
    )
    clean_agent.derive()
    derived = set(clean_agent.knowledge_base.as_strings())
    assert "MediumRisk(P2)" in derived
    assert "RequiresUrgentEvaluation(P2)" in derived
    removed = clean_agent.knowledge_base.remove_asserted_facts(
        predicate="ML_Risk", first_arg="P2", source="machine_learning"
    )
    assert removed == 1
    assert "HasSymptom(P2,ChestPain)" in set(clean_agent.knowledge_base.as_strings())


def test_auto_predict_replaces_stale_facts_on_deterioration() -> None:
    agent = EmergencyAgent(example_state(), auto_predict=True)
    initial_p2_ml = [
        fact
        for fact in agent.knowledge_base.query("ML_Risk")
        if fact.args and fact.args[0] == "P2"
    ]
    assert len(initial_p2_ml) == 1
    assert initial_p2_ml[0].args[1] in {"Low", "Medium"}

    # Simulate P2 suddenly deteriorating into severe shock + hypoxia with chest pain.
    agent.environment.update_patient(
        "P2",
        {
            "age": 72,
            "symptoms": ["Chest Pain", "Shortness of Breath"],
            "vitals": {
                "heart_rate": 146,
                "systolic_bp": 74,
                "diastolic_bp": 46,
                "oxygen_saturation": 81.0,
                "temperature_c": 39.8,
                "respiratory_rate": 32,
            },
        },
    )
    updated_p2_ml = [
        fact
        for fact in agent.knowledge_base.query("ML_Risk")
        if fact.args and fact.args[0] == "P2"
    ]
    assert len(updated_p2_ml) == 1
    assert updated_p2_ml[0].args[1] in {"High", "Critical"}
    assert "RequiresUrgentEvaluation(P2)" in set(agent.knowledge_base.as_strings())


def test_learning_api_endpoints_end_to_end() -> None:
    payload = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert client.post("/environment/load", json=payload).status_code == 200

    root = client.get("/").json()
    assert 3 in root["blocks"]

    models_resp = client.get("/learning/models")
    assert models_resp.status_code == 200
    assert models_resp.json()["selected_ml_model"]
    assert "temporal_gru" in models_resp.json()["available_dl_models"]

    eval_resp = client.get("/learning/evaluation")
    assert eval_resp.status_code == 200
    eval_body = eval_resp.json()
    assert len(eval_body["ml_models"]) == 5
    assert "overfitting" in eval_body["explanation"]["limitations"]

    standalone_resp = client.post(
        "/learning/predict",
        json={
            "patient_id": "P_STANDALONE",
            "structured": {
                "age": 68,
                "heart_rate": 120,
                "systolic_bp": 88,
                "diastolic_bp": 55,
                "oxygen_saturation": 90.0,
                "temperature_c": 39.0,
                "symptoms": ["Chest Pain"],
            },
            "sequence": [
                {
                    "heart_rate": 105,
                    "systolic_bp": 110,
                    "diastolic_bp": 70,
                    "oxygen_saturation": 95.0,
                    "temperature_c": 38.0,
                },
                {
                    "heart_rate": 118,
                    "systolic_bp": 98,
                    "diastolic_bp": 62,
                    "oxygen_saturation": 91.0,
                    "temperature_c": 38.5,
                },
                {
                    "heart_rate": 132,
                    "systolic_bp": 84,
                    "diastolic_bp": 52,
                    "oxygen_saturation": 87.0,
                    "temperature_c": 39.1,
                },
            ],
        },
    )
    assert standalone_resp.status_code == 200
    standalone_json = standalone_resp.json()
    assert standalone_json["ml_prediction"]["risk_level"] in {"High", "Critical"}
    assert standalone_json["dl_prediction"]["risk_level"] == "Critical"

    patient_resp = client.post("/learning/patients/P1/predict", json={"confidence_threshold": 0.5})
    assert patient_resp.status_code == 200
    patient_json = patient_resp.json()
    assert patient_json["requires_icu"] is True
    assert "RequiresICU(P1)" in patient_json["derived_conclusions"]

    missing_resp = client.post("/learning/patients/UNKNOWN/predict")
    assert missing_resp.status_code == 404

    assess_resp = client.post("/learning/assess-all")
    assert assess_resp.status_code == 200
    assert len(assess_resp.json()) == 2

    # Standalone ML-only prediction (sequence omitted) and explicit algorithm override.
    ml_only_resp = client.post(
        "/learning/predict",
        json={
            "structured": {
                "age": 32,
                "heart_rate": 74,
                "systolic_bp": 118,
                "diastolic_bp": 76,
                "oxygen_saturation": 99.0,
                "temperature_c": 36.8,
                "symptoms": [],
            },
            "ml_model": "logistic_regression",
        },
    )
    assert ml_only_resp.status_code == 200
    assert ml_only_resp.json()["ml_prediction"]["model_name"] == "logistic_regression"
    assert ml_only_resp.json()["dl_prediction"] is None

    # OpenAPI schema includes Learning tag and endpoints; invalid vitals fail validation (422).
    schema = client.get("/openapi.json").json()
    assert "Learning" in {tag["name"] for tag in schema["tags"]}
    assert "/learning/predict" in schema["paths"]
    invalid_resp = client.post(
        "/learning/predict",
        json={
            "structured": {
                "age": 32,
                "heart_rate": 74,
                "systolic_bp": 118,
                "diastolic_bp": 76,
                "oxygen_saturation": 150.0,
                "temperature_c": 36.8,
            }
        },
    )
    assert invalid_resp.status_code == 422

    # Empty environment returns an empty assessment list cleanly.
    assert client.post("/environment/load", json={}).status_code == 200
    empty_assess = client.post("/learning/assess-all")
    assert empty_assess.status_code == 200
    assert empty_assess.json() == []


def test_learning_train_endpoint_isolated(tmp_path: Path) -> None:
    isolated_app = create_app()
    isolated_app.state.agent = EmergencyAgent(
        learning_service=RiskLearningService(
            dataset_dir=tmp_path / "datasets",
            artifacts_dir=tmp_path / "models",
        )
    )
    isolated_client = TestClient(isolated_app)
    train_resp = isolated_client.post(
        "/learning/train",
        json={
            "preferred_ml_model": "random_forest",
            "dl_architecture": "gru",
            "compare_dl_architectures": False,
            "epochs": 8,
            "random_seed": 42,
            "regenerate_datasets": True,
        },
    )
    assert train_resp.status_code == 200
    body = train_resp.json()
    assert body["selected_ml_model"] == "random_forest"
    assert body["selected_dl_model"] == "temporal_gru"
    assert len(body["ml_models"]) == 5
    assert len(body["dl_models"]) == 1
