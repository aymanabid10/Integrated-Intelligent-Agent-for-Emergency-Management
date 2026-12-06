"""REST endpoints for Block 3 ML and DL risk prediction and evaluation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from emergency_agent.learning.models import (
    LearningEvaluationReport,
    PatientRiskAssessment,
)
from emergency_agent.learning.service import PROTOTYPE_DISCLAIMER

from ..dependencies import AgentDep
from ..metadata import ERROR_RESPONSES
from ..schemas import (
    LearningModelsSummaryResponse,
    PatientPredictRequest,
    StandalonePredictRequest,
    StandalonePredictResponse,
    TrainModelsRequest,
)

router = APIRouter(prefix="/learning", tags=["Learning"])


@router.get(
    "/models",
    response_model=LearningModelsSummaryResponse,
    summary="List available ML and DL risk models",
    description="Returns the active ML/DL models, available algorithms, and selected features.",
)
def get_models(agent: AgentDep) -> LearningModelsSummaryResponse:
    report = agent.evaluate_learning_models()
    return LearningModelsSummaryResponse(
        selected_ml_model=report.selected_ml_model,
        selected_dl_model=report.selected_dl_model,
        available_ml_models=[item.model_name for item in report.ml_models],
        available_dl_models=[item.model_name for item in report.dl_models],
        selected_features=report.tabular_dataset.selected_features,
        auto_predict=agent.auto_predict,
        disclaimer=report.disclaimer,
    )


@router.get(
    "/evaluation",
    response_model=LearningEvaluationReport,
    summary="Get ML and DL evaluation report",
    description=(
        "Returns classification metrics, confusion matrices, calibration scores, "
        "feature scores, role comparison, and prototype limitations."
    ),
)
def get_evaluation(agent: AgentDep) -> LearningEvaluationReport:
    return agent.evaluate_learning_models()


@router.post(
    "/train",
    response_model=LearningEvaluationReport,
    summary="Train or retrain ML and DL risk models",
    description=(
        "Splits the simulated datasets, fits preprocessing and feature selection, trains "
        "all candidate ML algorithms plus GRU/LSTM sequence models, and returns the report."
    ),
)
def train_models(request: TrainModelsRequest, agent: AgentDep) -> LearningEvaluationReport:
    return agent.train_learning_models(
        preferred_ml_model=request.preferred_ml_model,
        dl_architecture=request.dl_architecture,
        compare_dl_architectures=request.compare_dl_architectures,
        epochs=request.epochs,
        random_state=request.random_seed,
        retrain_datasets=request.regenerate_datasets,
    )


@router.post(
    "/predict",
    response_model=StandalonePredictResponse,
    summary="Predict risk from standalone patient features",
    description=(
        "Runs the classical ML predictor on structured features and optionally runs the "
        "deep-learning sequence model when temporal measurements are provided."
    ),
)
def predict_standalone(
    request: StandalonePredictRequest, agent: AgentDep
) -> StandalonePredictResponse:
    ml_prediction, dl_prediction = agent.predict_standalone_risk(
        request.structured,
        sequence=request.sequence,
        patient_id=request.patient_id,
        ml_model=request.ml_model,
        dl_architecture=request.dl_architecture,
    )
    return StandalonePredictResponse(
        ml_prediction=ml_prediction,
        dl_prediction=dl_prediction,
        disclaimer=PROTOTYPE_DISCLAIMER,
    )


@router.post(
    "/patients/{patient_id}/predict",
    response_model=PatientRiskAssessment,
    summary="Predict patient risk and integrate into the Knowledge Base",
    description=(
        "Runs static ML and temporal DL predictions for an environment patient, inserts "
        "ML_Risk and DL_Risk into the knowledge base, and returns derived logical conclusions."
    ),
    responses=ERROR_RESPONSES,
)
def predict_patient(
    patient_id: str,
    agent: AgentDep,
    request: PatientPredictRequest | None = None,
) -> PatientRiskAssessment:
    options = request or PatientPredictRequest()
    try:
        return agent.predict_patient_risk(
            patient_id,
            apply_to_knowledge_base=options.apply_to_kb,
            confidence_threshold=options.confidence_threshold,
            ml_model=options.ml_model,
            dl_architecture=options.dl_architecture,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/assess-all",
    response_model=list[PatientRiskAssessment],
    summary="Assess all patients in the environment",
    description=(
        "Runs ML and DL predictions for every patient currently in the department, updates "
        "the knowledge base with ML_Risk and DL_Risk facts, and reruns logical deduction."
    ),
)
def assess_all(
    agent: AgentDep,
    request: PatientPredictRequest | None = None,
) -> list[PatientRiskAssessment]:
    options = request or PatientPredictRequest()
    return agent.assess_all_patients(
        apply_to_knowledge_base=options.apply_to_kb,
        confidence_threshold=options.confidence_threshold,
        ml_model=options.ml_model,
        dl_architecture=options.dl_architecture,
    )
