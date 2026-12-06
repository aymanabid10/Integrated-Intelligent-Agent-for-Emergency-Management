"""Deep Learning temporal model (GRU / LSTM) for vital-sign evolution risk prediction."""

from __future__ import annotations

import copy
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np
import torch
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split
from torch import nn
from torch.nn.utils.rnn import pack_padded_sequence, pad_sequence

from emergency_agent.domain.entities import Patient, VitalSigns

from .dataset import (
    DEFAULT_RESPIRATORY_RATE,
    RISK_LABELS,
    RISK_TO_INDEX,
    SequenceSample,
    extract_sequence_from_patient,
    vitals_to_tuple,
)
from .metrics import build_model_evaluation, build_risk_prediction
from .models import (
    DatasetSummary,
    DLArchitectureName,
    ModelEvaluation,
    RiskLevel,
    RiskPrediction,
)

SEQUENCE_INPUT_DIM = 13  # 6 vitals + 6 first-difference deltas + 1 shock index

_DL_JUSTIFICATIONS: dict[DLArchitectureName, str] = {
    "gru": (
        "Gated Recurrent Unit (GRU) sequence classifier over variable-length vital-sign "
        "trajectories and per-step temporal deltas; fewer parameters than LSTM for compact "
        "monitoring windows while capturing progressive deterioration or recovery."
    ),
    "lstm": (
        "Long Short-Term Memory (LSTM) sequence classifier with separate cell and hidden "
        "states over vital-sign trajectories; benchmarked against GRU on temporal dynamics."
    ),
}


class VitalSequenceNet(nn.Module):
    """Recurrent sequence classifier (GRU or LSTM) over physiological time series."""

    def __init__(
        self,
        architecture: DLArchitectureName = "gru",
        input_dim: int = SEQUENCE_INPUT_DIM,
        hidden_size: int = 48,
        num_layers: int = 2,
        num_classes: int = 4,
        dropout: float = 0.15,
    ) -> None:
        super().__init__()
        self.architecture = architecture
        rnn_cls: type[nn.GRU] | type[nn.LSTM] = nn.GRU if architecture == "gru" else nn.LSTM
        self.rnn: nn.GRU | nn.LSTM = rnn_cls(
            input_size=input_dim,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.classifier = nn.Sequential(
            nn.LayerNorm(hidden_size),
            nn.Dropout(0.2),
            nn.Linear(hidden_size, 32),
            nn.ReLU(),
            nn.Linear(32, num_classes),
        )

    def forward(self, padded_sequences: torch.Tensor, lengths: torch.Tensor) -> torch.Tensor:
        packed = pack_padded_sequence(
            padded_sequences, lengths.cpu(), batch_first=True, enforce_sorted=False
        )
        if isinstance(self.rnn, nn.LSTM):
            _, (hidden, _) = self.rnn(packed)
        else:
            _, hidden = self.rnn(packed)
        final_hidden = hidden[-1]
        return cast(torch.Tensor, self.classifier(final_hidden))


@dataclass(frozen=True, slots=True)
class SequenceFitOutcome:
    """Artifacts and summaries returned after training sequence DL models."""

    selected_architecture: DLArchitectureName
    dataset_summary: DatasetSummary
    evaluations: tuple[ModelEvaluation, ...]


class SequenceRiskPredictor:
    """Temporal vital-sign preprocessor, GRU/LSTM trainer, evaluator, and predictor."""

    def __init__(self) -> None:
        self.models: dict[DLArchitectureName, VitalSequenceNet] = {}
        self.selected_architecture: DLArchitectureName = "gru"
        self.channel_mean: np.ndarray | None = None
        self.channel_std: np.ndarray | None = None
        self.rr_median: float = DEFAULT_RESPIRATORY_RATE
        self.dataset_summary: DatasetSummary | None = None
        self.evaluations: list[ModelEvaluation] = []

    @property
    def is_fitted(self) -> bool:
        return (
            self.selected_architecture in self.models
            and self.channel_mean is not None
            and self.channel_std is not None
        )

    def fit(
        self,
        samples: list[SequenceSample],
        *,
        architecture: DLArchitectureName = "gru",
        compare_architectures: bool = True,
        epochs: int = 28,
        batch_size: int = 32,
        learning_rate: float = 3e-3,
        random_state: int = 42,
    ) -> SequenceFitOutcome:
        """Split sequences, fit channel scaling on train split, and train GRU/LSTM."""
        torch.manual_seed(random_state)
        np.random.seed(random_state)

        y_all = np.array([RISK_TO_INDEX[sample.label] for sample in samples], dtype=int)
        indices = np.arange(len(samples))
        train_val_idx, test_idx = train_test_split(
            indices, test_size=0.18, stratify=y_all, random_state=random_state
        )
        train_idx, val_idx = train_test_split(
            train_val_idx,
            test_size=0.18,
            stratify=y_all[train_val_idx],
            random_state=random_state,
        )

        train_samples = [samples[int(i)] for i in train_idx]
        val_samples = [samples[int(i)] for i in val_idx]
        test_samples = [samples[int(i)] for i in test_idx]

        # Fit respiratory rate median and feature mean/std strictly on train split.
        rr_values = [
            step[5]
            for sample in train_samples
            for step in sample.steps
            if step[5] is not None
        ]
        self.rr_median = float(np.median(rr_values)) if rr_values else DEFAULT_RESPIRATORY_RATE

        raw_train_arrays = [self._encode_steps(sample.steps) for sample in train_samples]
        stacked = np.vstack(raw_train_arrays)
        self.channel_mean = stacked.mean(axis=0).astype(np.float32)
        std = stacked.std(axis=0).astype(np.float32)
        self.channel_std = np.where(std < 1e-5, 1.0, std).astype(np.float32)

        x_train = [self._normalize(arr) for arr in raw_train_arrays]
        x_val = [self._normalize(self._encode_steps(s.steps)) for s in val_samples]
        x_test = [self._normalize(self._encode_steps(s.steps)) for s in test_samples]

        y_train = y_all[train_idx]
        y_val = y_all[val_idx]
        y_test = y_all[test_idx]

        # Smoothed inverse-frequency class weights address class imbalance.
        counts = np.bincount(y_train, minlength=len(RISK_LABELS)).astype(np.float32)
        weights = np.sqrt(counts.sum() / np.maximum(counts, 1.0))
        weights = weights / weights.mean()
        class_weights = torch.tensor(weights, dtype=torch.float32)

        architectures: list[DLArchitectureName] = (
            ["gru", "lstm"] if compare_architectures else [architecture]
        )
        if architecture not in architectures:
            architectures.insert(0, architecture)

        models: dict[DLArchitectureName, VitalSequenceNet] = {}
        evaluations: list[ModelEvaluation] = []
        for arch in architectures:
            start = time.perf_counter()
            model = self._train_single_model(
                architecture=arch,
                x_train=x_train,
                y_train=y_train,
                x_val=x_val,
                y_val=y_val,
                class_weights=class_weights,
                epochs=epochs,
                batch_size=batch_size,
                learning_rate=learning_rate,
                random_state=random_state,
            )
            elapsed = time.perf_counter() - start

            train_probs = self._predict_batch_probs(model, x_train)
            test_probs = self._predict_batch_probs(model, x_test)
            train_pred = np.argmax(train_probs, axis=1)
            test_pred = np.argmax(test_probs, axis=1)

            evaluations.append(
                build_model_evaluation(
                    model_name=f"temporal_{arch}",
                    model_family="deep_learning",
                    justification=_DL_JUSTIFICATIONS[arch],
                    y_train_true=y_train,
                    y_train_pred=train_pred,
                    y_test_true=y_test,
                    y_test_pred=test_pred,
                    y_test_prob=test_probs,
                    training_time_seconds=elapsed,
                )
            )
            models[arch] = model

        missing_rr = sum(
            1 for sample in samples for step in sample.steps if step[5] is None
        )
        class_counts: dict[RiskLevel, int] = {
            label: int(sum(1 for sample in samples if sample.label == label))
            for label in RISK_LABELS
        }
        summary = DatasetSummary(
            name="Simulated Emergency Vital-Sign Trajectory Dataset",
            total_samples=len(samples),
            train_samples=len(train_samples),
            validation_samples=len(val_samples),
            test_samples=len(test_samples),
            class_distribution=class_counts,
            missing_values={"respiratory_rate_steps": missing_rr} if missing_rr else {},
            selected_features=[
                "heart_rate",
                "systolic_bp",
                "diastolic_bp",
                "oxygen_saturation",
                "temperature_c",
                "respiratory_rate",
                "delta_heart_rate",
                "delta_systolic_bp",
                "delta_diastolic_bp",
                "delta_oxygen_saturation",
                "delta_temperature_c",
                "delta_respiratory_rate",
                "shock_index",
            ],
        )

        self.models = models
        self.selected_architecture = architecture
        self.dataset_summary = summary
        self.evaluations = evaluations

        return SequenceFitOutcome(
            selected_architecture=architecture,
            dataset_summary=summary,
            evaluations=tuple(evaluations),
        )

    def predict_patient(
        self,
        patient: Patient,
        *,
        architecture: DLArchitectureName | None = None,
    ) -> RiskPrediction:
        """Predict risk from a patient's chronological vital_history + current vitals."""
        steps = extract_sequence_from_patient(patient)
        return self._predict_raw_steps(steps, patient_id=patient.id, architecture=architecture)

    def predict_steps(
        self,
        steps: Sequence[VitalSigns],
        *,
        patient_id: str | None = None,
        architecture: DLArchitectureName | None = None,
    ) -> RiskPrediction:
        """Predict risk from an explicit sequence of vital-sign measurements."""
        if not steps:
            raise ValueError("At least one vital-sign measurement is required")
        raw_steps = [vitals_to_tuple(step) for step in steps]
        return self._predict_raw_steps(raw_steps, patient_id=patient_id, architecture=architecture)

    def save(self, path: Path) -> None:
        """Persist DL model state dicts and normalization parameters cleanly."""
        if (
            not self.is_fitted
            or self.dataset_summary is None
            or self.channel_mean is None
            or self.channel_std is None
        ):
            raise RuntimeError("Cannot save an unfitted SequenceRiskPredictor")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "selected_architecture": self.selected_architecture,
            "channel_mean": self.channel_mean.tolist(),
            "channel_std": self.channel_std.tolist(),
            "rr_median": float(self.rr_median),
            "dataset_summary": self.dataset_summary.model_dump(),
            "evaluations": [item.model_dump() for item in self.evaluations],
            "state_dicts": {
                arch: {k: v.cpu() for k, v in model.state_dict().items()}
                for arch, model in self.models.items()
            },
        }
        torch.save(payload, path)

    @classmethod
    def load(cls, path: Path) -> SequenceRiskPredictor:
        """Restore a persisted :class:`SequenceRiskPredictor` using safe ``weights_only=True``."""
        raw = torch.load(path, map_location="cpu", weights_only=True)
        predictor = cls()
        predictor.selected_architecture = raw["selected_architecture"]
        predictor.channel_mean = np.asarray(raw["channel_mean"], dtype=np.float32)
        predictor.channel_std = np.asarray(raw["channel_std"], dtype=np.float32)
        predictor.rr_median = float(raw["rr_median"])
        predictor.dataset_summary = DatasetSummary.model_validate(raw["dataset_summary"])
        predictor.evaluations = [
            ModelEvaluation.model_validate(item) for item in raw["evaluations"]
        ]
        for arch_key, state_dict in raw["state_dicts"].items():
            arch: DLArchitectureName = cast(DLArchitectureName, arch_key)
            model = VitalSequenceNet(architecture=arch)
            model.load_state_dict(state_dict)
            model.eval()
            predictor.models[arch] = model
        return predictor

    def _predict_raw_steps(
        self,
        steps: Sequence[tuple[float, float, float, float, float, float | None]],
        *,
        patient_id: str | None,
        architecture: DLArchitectureName | None,
    ) -> RiskPrediction:
        if not self.is_fitted:
            raise RuntimeError("SequenceRiskPredictor must be fitted before prediction")
        chosen = architecture or self.selected_architecture
        model = self.models[chosen]
        encoded = self._normalize(self._encode_steps(steps))
        probs = self._predict_batch_probs(model, [encoded])[0]
        note = (
            f"Evaluated {len(steps)} temporal vital-sign step(s) with {chosen.upper()}."
            if len(steps) > 1
            else (
                f"Only 1 vital-sign step available; {chosen.upper()} evaluated single-step "
                "baseline without multi-step trend deltas."
            )
        )
        return build_risk_prediction(
            model_name=f"temporal_{chosen}",
            model_family="deep_learning",
            probabilities=probs,
            patient_id=patient_id,
            fact_predicate="DL_Risk",
            sequence_length=len(steps),
            notes=note,
        )

    def _encode_steps(
        self,
        steps: Sequence[tuple[float, float, float, float, float, float | None]],
    ) -> np.ndarray:
        filled: list[list[float]] = []
        last_rr = self.rr_median
        for hr, sbp, dbp, spo2, temp, rr in steps:
            resolved_rr = float(rr) if rr is not None else last_rr
            last_rr = resolved_rr
            filled.append(
                [float(hr), float(sbp), float(dbp), float(spo2), float(temp), resolved_rr]
            )

        base = np.asarray(filled, dtype=np.float32)
        deltas = np.zeros_like(base)
        if len(base) > 1:
            deltas[1:] = base[1:] - base[:-1]
        shock_index = (base[:, 0:1] / np.maximum(base[:, 1:2], 1.0)).astype(np.float32)
        return np.hstack([base, deltas, shock_index])

    def _normalize(self, sequence: np.ndarray) -> np.ndarray:
        if self.channel_mean is None or self.channel_std is None:
            raise RuntimeError("SequenceRiskPredictor scaling parameters are not initialized")
        scaled = (sequence - self.channel_mean) / self.channel_std
        return cast(np.ndarray, scaled.astype(np.float32))

    def _train_single_model(
        self,
        *,
        architecture: DLArchitectureName,
        x_train: list[np.ndarray],
        y_train: np.ndarray,
        x_val: list[np.ndarray],
        y_val: np.ndarray,
        class_weights: torch.Tensor,
        epochs: int,
        batch_size: int,
        learning_rate: float,
        random_state: int,
    ) -> VitalSequenceNet:
        torch.manual_seed(random_state)
        rng = np.random.default_rng(random_state)
        model = VitalSequenceNet(architecture=architecture)
        criterion = nn.CrossEntropyLoss(weight=class_weights, label_smoothing=0.05)
        optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)

        best_val_f1 = -1.0
        best_state = copy.deepcopy(model.state_dict())
        n_train = len(x_train)

        for _epoch in range(epochs):
            model.train()
            order = rng.permutation(n_train)
            for start in range(0, n_train, batch_size):
                batch_idx = order[start : start + batch_size]
                batch_seqs = [torch.from_numpy(x_train[int(i)]) for i in batch_idx]
                lengths = torch.tensor([len(seq) for seq in batch_seqs], dtype=torch.long)
                padded = pad_sequence(batch_seqs, batch_first=True)
                targets = torch.tensor(y_train[batch_idx], dtype=torch.long)

                optimizer.zero_grad()
                logits = model(padded, lengths)
                loss = criterion(logits, targets)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()

            val_probs = self._predict_batch_probs(model, x_val)
            val_preds = np.argmax(val_probs, axis=1)
            val_f1 = float(f1_score(y_val, val_preds, average="macro", zero_division=0))
            if val_f1 >= best_val_f1:
                best_val_f1 = val_f1
                best_state = copy.deepcopy(model.state_dict())

        model.load_state_dict(best_state)
        model.eval()
        return model

    @staticmethod
    def _predict_batch_probs(model: VitalSequenceNet, sequences: list[np.ndarray]) -> np.ndarray:
        model.eval()
        tensors = [torch.from_numpy(seq) for seq in sequences]
        lengths = torch.tensor([len(seq) for seq in tensors], dtype=torch.long)
        padded = pad_sequence(tensors, batch_first=True)
        with torch.no_grad():
            logits = model(padded, lengths)
            probs = torch.softmax(logits, dim=-1).cpu().numpy()
        return probs
