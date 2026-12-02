"""Simulated emergency datasets, symptom normalization, and feature extraction.

All datasets are simulated solely for educational decision-support prototyping
and must not be used for real medical diagnosis or clinical triage.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from emergency_agent.domain.entities import Patient, VitalMeasurement, VitalSigns

from .models import RiskLevel, StructuredPatientInput

RISK_LABELS: tuple[RiskLevel, ...] = ("Low", "Medium", "High", "Critical")
RISK_TO_INDEX: dict[RiskLevel, int] = {label: idx for idx, label in enumerate(RISK_LABELS)}

CANONICAL_SYMPTOMS: tuple[str, ...] = (
    "chest_pain",
    "shortness_of_breath",
    "fever",
    "abdominal_pain",
    "dizziness",
    "altered_mental_status",
    "trauma",
    "headache",
)

RAW_NUMERIC_COLUMNS: tuple[str, ...] = (
    "age",
    "heart_rate",
    "systolic_bp",
    "diastolic_bp",
    "oxygen_saturation",
    "temperature_c",
    "respiratory_rate",
)

ENGINEERED_NUMERIC_COLUMNS: tuple[str, ...] = (
    "pulse_pressure",
    "mean_arterial_pressure",
    "shock_index",
    "symptom_count",
)

BINARY_INDICATOR_COLUMNS: tuple[str, ...] = (
    "sex_male",
    "sex_female",
    *(f"symptom_{name}" for name in CANONICAL_SYMPTOMS),
)

TABULAR_FEATURE_COLUMNS: tuple[str, ...] = (
    *RAW_NUMERIC_COLUMNS,
    *ENGINEERED_NUMERIC_COLUMNS,
    *BINARY_INDICATOR_COLUMNS,
)

DEFAULT_RESPIRATORY_RATE = 18.0
DEFAULT_DATASET_DIR = Path(__file__).resolve().parents[3] / "data" / "datasets"
TABULAR_DATASET_FILE = "emergency_tabular.csv"
SEQUENCE_DATASET_FILE = "emergency_sequences.json"

_SYMPTOM_ALIASES: dict[str, str] = {
    "chest pain": "chest_pain",
    "chestpain": "chest_pain",
    "shortness of breath": "shortness_of_breath",
    "shortnessofbreath": "shortness_of_breath",
    "dyspnea": "shortness_of_breath",
    "fever": "fever",
    "abdominal pain": "abdominal_pain",
    "abdominalpain": "abdominal_pain",
    "dizziness": "dizziness",
    "altered mental status": "altered_mental_status",
    "alteredmentalstatus": "altered_mental_status",
    "confusion": "altered_mental_status",
    "trauma": "trauma",
    "headache": "headache",
}


@dataclass(frozen=True, slots=True)
class SequenceSample:
    """One labeled vital-sign trajectory for sequence modeling."""

    patient_id: str
    steps: tuple[tuple[float, float, float, float, float, float | None], ...]
    label: RiskLevel
    pattern: str


def canonicalize_symptom(symptom: str) -> str:
    """Normalize symptom names across spaces, hyphens, underscores, and CamelCase."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", symptom.strip())
    normalized = " ".join(spaced.replace("-", " ").replace("_", " ").lower().split())
    return _SYMPTOM_ALIASES.get(normalized, normalized.replace(" ", "_"))


def build_tabular_feature_row(
    *,
    age: int,
    sex: str | None,
    heart_rate: int,
    systolic_bp: int,
    diastolic_bp: int,
    oxygen_saturation: float,
    temperature_c: float,
    respiratory_rate: int | None,
    symptoms: list[str],
) -> dict[str, Any]:
    """Build a single structured feature dictionary compatible with the ML pipeline."""
    canonical_symptoms = [canonicalize_symptom(item) for item in symptoms if item.strip()]
    symptom_set = set(canonical_symptoms)
    sex_normalized = (sex or "").strip().upper()
    sbp = float(systolic_bp)
    dbp = float(diastolic_bp)

    row: dict[str, Any] = {
        "age": float(age),
        "heart_rate": float(heart_rate),
        "systolic_bp": sbp,
        "diastolic_bp": dbp,
        "oxygen_saturation": float(oxygen_saturation),
        "temperature_c": float(temperature_c),
        "respiratory_rate": float(respiratory_rate) if respiratory_rate is not None else np.nan,
        "pulse_pressure": max(0.0, sbp - dbp),
        "mean_arterial_pressure": (sbp + 2.0 * dbp) / 3.0,
        "shock_index": float(heart_rate) / max(sbp, 1.0),
        "symptom_count": float(len(canonical_symptoms)),
        "sex_male": 1.0 if sex_normalized == "M" else 0.0,
        "sex_female": 1.0 if sex_normalized == "F" else 0.0,
    }
    for symptom_key in CANONICAL_SYMPTOMS:
        row[f"symptom_{symptom_key}"] = 1.0 if symptom_key in symptom_set else 0.0
    return row


def _dataframe_from_vitals(
    vitals: VitalSigns,
    *,
    age: int,
    sex: str | None,
    symptoms: list[str],
) -> pd.DataFrame:
    row = build_tabular_feature_row(
        age=age,
        sex=sex,
        heart_rate=vitals.heart_rate,
        systolic_bp=vitals.systolic_bp,
        diastolic_bp=vitals.diastolic_bp,
        oxygen_saturation=vitals.oxygen_saturation,
        temperature_c=vitals.temperature_c,
        respiratory_rate=vitals.respiratory_rate,
        symptoms=symptoms,
    )
    return pd.DataFrame([row], columns=list(TABULAR_FEATURE_COLUMNS))


def tabular_dataframe_from_patient(patient: Patient) -> pd.DataFrame:
    """Convert a domain :class:`Patient` into a single-row tabular feature frame."""
    return _dataframe_from_vitals(
        patient.vitals, age=patient.age, sex=patient.sex, symptoms=patient.symptoms
    )


def tabular_dataframe_from_input(payload: StructuredPatientInput) -> pd.DataFrame:
    """Convert a standalone structured input into a single-row feature frame."""
    return _dataframe_from_vitals(
        payload, age=payload.age, sex=payload.sex, symptoms=payload.symptoms
    )


def vitals_to_tuple(
    vitals: VitalSigns,
) -> tuple[float, float, float, float, float, float | None]:
    """Convert a vital-sign object into the canonical 6-channel tuple."""
    return (
        float(vitals.heart_rate),
        float(vitals.systolic_bp),
        float(vitals.diastolic_bp),
        float(vitals.oxygen_saturation),
        float(vitals.temperature_c),
        float(vitals.respiratory_rate) if vitals.respiratory_rate is not None else None,
    )


def extract_sequence_from_patient(
    patient: Patient,
) -> list[tuple[float, float, float, float, float, float | None]]:
    """Build an ordered vital-sign sequence from ``vital_history`` plus current vitals."""
    ordered_history: list[VitalMeasurement] = sorted(
        patient.vital_history, key=lambda measurement: measurement.timestamp
    )
    steps = [vitals_to_tuple(item.vitals) for item in ordered_history]
    current = vitals_to_tuple(patient.vitals)
    if not steps or steps[-1] != current:
        steps.append(current)
    return steps


def _clinical_snapshot_score(
    *,
    age: int,
    heart_rate: int,
    systolic_bp: int,
    diastolic_bp: int,
    oxygen_saturation: float,
    temperature_c: float,
    respiratory_rate: int,
    symptoms: set[str],
) -> float:
    """Compute a synthetic early-warning severity score for dataset generation."""
    score = 0.0

    # Age contribution
    if age >= 75:
        score += 2.0
    elif age >= 65:
        score += 1.4
    elif age >= 50:
        score += 0.6

    # Heart rate
    if heart_rate >= 135 or heart_rate <= 42:
        score += 3.5
    elif heart_rate >= 115 or heart_rate <= 50:
        score += 2.3
    elif heart_rate >= 100:
        score += 1.1

    # Blood pressure
    if systolic_bp <= 78 or diastolic_bp <= 48:
        score += 4.0
    elif systolic_bp < 90 or diastolic_bp < 60:
        score += 2.6
    elif systolic_bp < 100 or systolic_bp >= 175:
        score += 1.2

    # Oxygen saturation
    if oxygen_saturation <= 84.5:
        score += 4.5
    elif oxygen_saturation < 90.0:
        score += 2.8
    elif oxygen_saturation < 94.0:
        score += 1.4

    # Temperature
    if temperature_c >= 39.8 or temperature_c <= 35.2:
        score += 2.2
    elif temperature_c >= 38.6:
        score += 1.3
    elif temperature_c >= 37.8:
        score += 0.6

    # Respiratory rate
    if respiratory_rate >= 30 or respiratory_rate <= 9:
        score += 2.8
    elif respiratory_rate >= 24:
        score += 1.5
    elif respiratory_rate >= 20:
        score += 0.6

    # Symptom interactions
    if "altered_mental_status" in symptoms:
        score += 3.2
    if "chest_pain" in symptoms:
        score += 2.1
    if "shortness_of_breath" in symptoms:
        score += 1.9
    if "chest_pain" in symptoms and (systolic_bp < 95 or "shortness_of_breath" in symptoms):
        score += 1.5
    if "trauma" in symptoms:
        score += 1.3
    if "fever" in symptoms:
        score += 0.6
    if "abdominal_pain" in symptoms:
        score += 0.7
    if "dizziness" in symptoms:
        score += 0.7
    if "headache" in symptoms:
        score += 0.4

    return score


def _score_to_risk_label(score: float) -> RiskLevel:
    if score < 4.2:
        return "Low"
    if score < 9.5:
        return "Medium"
    if score < 18.2:
        return "High"
    return "Critical"


def generate_tabular_dataset(n_samples: int = 1200, seed: int = 42) -> pd.DataFrame:
    """Generate a reproducible simulated emergency triage tabular dataset."""
    rng = np.random.default_rng(seed)
    target_archetypes = rng.choice(
        ["Low", "Medium", "High", "Critical"],
        size=n_samples,
        p=[0.36, 0.30, 0.22, 0.12],
    )

    rows: list[dict[str, Any]] = []
    for archetype in target_archetypes:
        if archetype == "Low":
            age = int(rng.integers(18, 56))
            hr = int(np.clip(rng.normal(76, 9), 52, 100))
            sbp = int(np.clip(rng.normal(122, 10), 102, 148))
            dbp = int(np.clip(sbp - rng.normal(42, 6), 62, 94))
            spo2 = float(np.round(np.clip(rng.normal(98.0, 1.0), 95.0, 100.0), 1))
            temp = float(np.round(np.clip(rng.normal(37.0, 0.45), 36.0, 38.2), 1))
            rr = int(np.clip(rng.normal(16, 2), 12, 20))
            symptom_pool = ["headache", "abdominal_pain", "fever", "dizziness"]
            symptom_count = int(rng.choice([0, 1, 2], p=[0.25, 0.60, 0.15]))
            chosen = list(
                rng.choice(symptom_pool, size=symptom_count, replace=False)
                if symptom_count > 0
                else []
            )
        elif archetype == "Medium":
            age = int(rng.integers(25, 72))
            hr = int(np.clip(rng.normal(98, 10), 68, 118))
            sbp = int(np.clip(rng.normal(112, 12), 92, 162))
            dbp = int(np.clip(sbp - rng.normal(39, 7), 58, 96))
            spo2 = float(np.round(np.clip(rng.normal(94.2, 1.5), 91.0, 98.5), 1))
            temp = float(np.round(np.clip(rng.normal(38.4, 0.6), 36.6, 39.6), 1))
            rr = int(np.clip(rng.normal(21, 2.5), 14, 27))
            symptom_pool = ["fever", "abdominal_pain", "dizziness", "trauma", "headache"]
            symptom_count = int(rng.choice([1, 2], p=[0.55, 0.45]))
            chosen = list(rng.choice(symptom_pool, size=symptom_count, replace=False))
            if rng.random() < 0.22 and "shortness_of_breath" not in chosen:
                chosen.append("shortness_of_breath")
        elif archetype == "High":
            age = int(rng.integers(52, 84))
            hr = int(np.clip(rng.normal(121, 8), 102, 134))
            sbp = int(np.clip(rng.normal(89, 6), 80, 106))
            dbp = int(np.clip(sbp - rng.normal(32, 5), 48, 72))
            spo2 = float(np.round(np.clip(rng.normal(89.2, 1.6), 85.5, 93.0), 1))
            temp = float(np.round(np.clip(rng.normal(38.9, 0.6), 37.0, 39.7), 1))
            rr = int(np.clip(rng.normal(26, 2.2), 21, 29))
            chosen = ["chest_pain"]
            if rng.random() < 0.72:
                chosen.append("shortness_of_breath")
            elif rng.random() < 0.45:
                chosen.append(str(rng.choice(["trauma", "fever", "dizziness"])))
        else:
            age = int(rng.integers(64, 94))
            hr = int(np.clip(rng.normal(144, 10), 134, 178))
            sbp = int(np.clip(rng.normal(73, 6), 56, 80))
            dbp = int(np.clip(sbp - rng.normal(27, 4), 34, 52))
            spo2 = float(np.round(np.clip(rng.normal(81.5, 2.3), 72.0, 85.0), 1))
            temp = float(np.round(np.clip(rng.normal(39.9, 0.7), 38.2, 41.4), 1))
            rr = int(np.clip(rng.normal(33, 3.0), 29, 42))
            chosen = ["chest_pain", "shortness_of_breath"]
            if rng.random() < 0.8:
                chosen.append("altered_mental_status")

        sex = str(rng.choice(["M", "F"]))
        clinical_score = _clinical_snapshot_score(
            age=age,
            heart_rate=hr,
            systolic_bp=sbp,
            diastolic_bp=dbp,
            oxygen_saturation=spo2,
            temperature_c=temp,
            respiratory_rate=rr,
            symptoms=set(chosen),
        )
        # Add realistic physiological variability / overlapping boundary ambiguity.
        noisy_score = clinical_score + float(rng.normal(0.0, 0.85))
        label = _score_to_risk_label(noisy_score)

        # Simulate ~5% missing respiratory_rate values as seen in real triage logs.
        rr_recorded: int | None = None if rng.random() < 0.05 else rr

        row = build_tabular_feature_row(
            age=age,
            sex=sex,
            heart_rate=hr,
            systolic_bp=sbp,
            diastolic_bp=dbp,
            oxygen_saturation=spo2,
            temperature_c=temp,
            respiratory_rate=rr_recorded,
            symptoms=chosen,
        )
        row["sex"] = sex
        row["symptoms"] = ";".join(chosen)
        row["risk_level"] = label
        rows.append(row)

    return pd.DataFrame(rows)


def generate_sequence_dataset(n_samples: int = 900, seed: int = 42) -> list[SequenceSample]:
    """Generate a reproducible simulated dataset of vital-sign trajectories."""
    rng = np.random.default_rng(seed + 100)
    patterns = rng.choice(
        [
            "stable_normal",
            "recovering_moderate",
            "persistent_high",
            "deteriorating_critical",
            "acute_critical",
        ],
        size=n_samples,
        p=[0.32, 0.25, 0.18, 0.16, 0.09],
    )

    samples: list[SequenceSample] = []
    for idx, pattern in enumerate(patterns):
        length = int(rng.integers(3, 8))
        steps: list[tuple[float, float, float, float, float, float | None]] = []

        if pattern == "stable_normal":
            hr0 = float(rng.normal(76, 7))
            sbp0 = float(rng.normal(122, 8))
            spo20 = float(rng.normal(98.0, 0.8))
            temp0 = float(rng.normal(37.0, 0.4))
            rr0 = float(rng.normal(16, 1.5))
            d_hr, d_sbp, d_spo2, d_temp, d_rr = (0.0, 0.0, 0.0, 0.0, 0.0)
            label: RiskLevel = "Low"
        elif pattern == "recovering_moderate":
            # Starts elevated/unstable and improves toward safe ranges over time.
            hr0 = float(rng.normal(116, 7))
            sbp0 = float(rng.normal(96, 6))
            spo20 = float(rng.normal(90.5, 1.2))
            temp0 = float(rng.normal(38.6, 0.4))
            rr0 = float(rng.normal(24, 2.0))
            d_hr = float(rng.uniform(-6.5, -3.5))
            d_sbp = float(rng.uniform(2.5, 5.0))
            d_spo2 = float(rng.uniform(0.8, 1.6))
            d_temp = float(rng.uniform(-0.25, -0.08))
            d_rr = float(rng.uniform(-1.5, -0.7))
            label = "Medium"
        elif pattern == "persistent_high":
            # Moderately unstable vitals that persist without rapid collapse.
            hr0 = float(rng.normal(114, 6))
            sbp0 = float(rng.normal(95, 6))
            spo20 = float(rng.normal(91.2, 1.0))
            temp0 = float(rng.normal(38.7, 0.4))
            rr0 = float(rng.normal(24, 2.0))
            d_hr = float(rng.normal(0.4, 0.8))
            d_sbp = float(rng.normal(-0.4, 0.8))
            d_spo2 = float(rng.normal(-0.15, 0.25))
            d_temp = float(rng.normal(0.05, 0.08))
            d_rr = float(rng.normal(0.2, 0.4))
            label = "High"
        elif pattern == "deteriorating_critical":
            # Progressive multi-vital deterioration mirroring PDF p.5 (HR up, BP down, SpO2 down).
            hr0 = float(rng.normal(103, 5))
            sbp0 = float(rng.normal(112, 5))
            spo20 = float(rng.normal(95.2, 0.9))
            temp0 = float(rng.normal(38.0, 0.35))
            rr0 = float(rng.normal(21, 1.5))
            d_hr = float(rng.uniform(5.5, 9.5))
            d_sbp = float(rng.uniform(-7.5, -4.5))
            d_spo2 = float(rng.uniform(-2.6, -1.5))
            d_temp = float(rng.uniform(0.2, 0.45))
            d_rr = float(rng.uniform(1.5, 2.6))
            label = "Critical"
        else:
            # Acute severe shock/hypoxia throughout the sequence.
            hr0 = float(rng.normal(136, 8))
            sbp0 = float(rng.normal(80, 6))
            spo20 = float(rng.normal(84.5, 2.0))
            temp0 = float(rng.normal(39.3, 0.6))
            rr0 = float(rng.normal(31, 2.5))
            d_hr = float(rng.uniform(0.5, 2.5))
            d_sbp = float(rng.uniform(-2.0, -0.2))
            d_spo2 = float(rng.uniform(-0.8, 0.2))
            d_temp = float(rng.uniform(0.0, 0.15))
            d_rr = float(rng.uniform(0.2, 0.8))
            label = "Critical"

        for t in range(length):
            hr = float(np.clip(hr0 + d_hr * t + rng.normal(0, 1.6), 40, 220))
            sbp = float(np.clip(sbp0 + d_sbp * t + rng.normal(0, 1.8), 55, 210))
            pulse_p = float(np.clip(rng.normal(36, 4) * (sbp / 115.0), 18, 65))
            dbp = float(np.clip(sbp - pulse_p, 32, 120))
            spo2 = float(np.round(np.clip(spo20 + d_spo2 * t + rng.normal(0, 0.4), 68, 100), 1))
            temp = float(np.round(np.clip(temp0 + d_temp * t + rng.normal(0, 0.1), 34.5, 42.0), 1))
            rr_val: float | None = (
                None
                if rng.random() < 0.05
                else float(np.round(np.clip(rr0 + d_rr * t + rng.normal(0, 0.8), 8, 45), 0))
            )
            steps.append((round(hr, 1), round(sbp, 1), round(dbp, 1), spo2, temp, rr_val))

        # Realistic boundary uncertainty (~6%) between adjacent severity tiers.
        if rng.random() < 0.06:
            if label == "Low":
                label = "Medium"
            elif label == "Medium":
                label = "Low" if rng.random() < 0.5 else "High"
            elif label == "High":
                label = "Medium" if rng.random() < 0.5 else "Critical"

        samples.append(
            SequenceSample(
                patient_id=f"SEQ_{idx:04d}",
                steps=tuple(steps),
                label=label,
                pattern=str(pattern),
            )
        )

    return samples


def save_datasets(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    *,
    tabular_samples: int = 1200,
    sequence_samples: int = 900,
    seed: int = 42,
) -> tuple[Path, Path]:
    """Generate and persist the simulated tabular and sequential datasets."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    tabular_path = dataset_dir / TABULAR_DATASET_FILE
    sequence_path = dataset_dir / SEQUENCE_DATASET_FILE

    tabular_df = generate_tabular_dataset(n_samples=tabular_samples, seed=seed)
    tabular_df.to_csv(tabular_path, index=False)

    sequences = generate_sequence_dataset(n_samples=sequence_samples, seed=seed)
    serialized = [
        {
            "patient_id": sample.patient_id,
            "label": sample.label,
            "pattern": sample.pattern,
            "steps": [
                {
                    "heart_rate": step[0],
                    "systolic_bp": step[1],
                    "diastolic_bp": step[2],
                    "oxygen_saturation": step[3],
                    "temperature_c": step[4],
                    "respiratory_rate": step[5],
                }
                for step in sample.steps
            ],
        }
        for sample in sequences
    ]
    sequence_path.write_text(
        json.dumps(serialized, separators=(",", ":")), encoding="utf-8"
    )
    return tabular_path, sequence_path


def load_or_generate_tabular_dataset(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    *,
    seed: int = 42,
) -> pd.DataFrame:
    """Load the saved tabular CSV if present, otherwise generate a fresh dataset."""
    tabular_path = dataset_dir / TABULAR_DATASET_FILE
    if tabular_path.exists():
        return pd.read_csv(tabular_path)
    return generate_tabular_dataset(seed=seed)


def load_or_generate_sequence_dataset(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    *,
    seed: int = 42,
) -> list[SequenceSample]:
    """Load the saved sequence JSON if present, otherwise generate fresh sequences."""
    sequence_path = dataset_dir / SEQUENCE_DATASET_FILE
    if not sequence_path.exists():
        return generate_sequence_dataset(seed=seed)
    raw = json.loads(sequence_path.read_text(encoding="utf-8"))
    samples: list[SequenceSample] = []
    for entry in raw:
        steps = tuple(
            (
                float(step["heart_rate"]),
                float(step["systolic_bp"]),
                float(step["diastolic_bp"]),
                float(step["oxygen_saturation"]),
                float(step["temperature_c"]),
                float(step["respiratory_rate"])
                if step.get("respiratory_rate") is not None
                else None,
            )
            for step in entry["steps"]
        )
        samples.append(
            SequenceSample(
                patient_id=str(entry["patient_id"]),
                steps=steps,
                label=entry["label"],
                pattern=str(entry.get("pattern", "unknown")),
            )
        )
    return samples
