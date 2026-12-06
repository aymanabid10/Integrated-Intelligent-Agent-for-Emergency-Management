from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from .models import (
    AdaptationEvent,
    AdaptationPolicy,
    AdaptationRecord,
    AdaptationState,
    AdaptationStatus,
)

if TYPE_CHECKING:
    from emergency_agent.agent import EmergencyAgent

PREDICT_EVENTS = {"environment_loaded", "patient_added", "patient_updated"}
REPLAN_EVENTS = {
    "environment_loaded",
    "patient_added",
    "patient_updated",
    "resource_availability_changed",
    "assignment_created",
    "assignment_removed",
    "doctor_added",
    "nurse_added",
    "bed_added",
    "equipment_added",
}


def classify_event(name: str) -> AdaptationEvent:
    requires_prediction = name in PREDICT_EVENTS
    requires_replanning = name in REPLAN_EVENTS
    reason = "environment change observed"
    if requires_replanning and requires_prediction:
        reason = "patient/environment change may affect predictions and allocation"
    elif requires_replanning:
        reason = "resource/state change may invalidate current allocation or plan"
    return AdaptationEvent(
        event=name,
        requires_prediction=requires_prediction,
        requires_replanning=requires_replanning,
        reason=reason,
    )


@dataclass(slots=True)
class AdaptationService:
    state: AdaptationState = field(default_factory=AdaptationState)

    @property
    def policy(self) -> AdaptationPolicy:
        return self.state.policy

    def set_policy(self, policy: AdaptationPolicy) -> AdaptationPolicy:
        self.state.policy = policy
        return self.state.policy

    def handle_event(self, agent: EmergencyAgent, event_name: str) -> AdaptationRecord:
        event = classify_event(event_name)
        self.state.last_event = event
        if event.requires_replanning and agent.last_plan is not None:
            self.state.stale_plan = True
        if event.requires_replanning:
            self.state.pending_replan = True

        notes: list[str] = [event.reason]
        predicted = 0
        derived = False
        if self.policy.auto_predict and event.requires_prediction and agent.state.patients:
            agent.assess_all_patients(apply_to_knowledge_base=True)
            predicted = len(agent.state.patients)
            derived = True
            notes.append("refreshed ML/DL predictions and derived conclusions")
        elif self.policy.auto_derive:
            agent.derive()
            derived = True
            notes.append("recomputed logical conclusions")

        if self.policy.auto_plan and event.requires_replanning:
            return self.run_cycle(
                agent,
                event_name=event_name,
                reason=f"auto adaptation for {event_name}",
                predict=False,  # already handled above when needed
                plan=True,
                base_notes=notes,
                derived=derived,
                predicted_patients=predicted,
            )

        record = AdaptationRecord(
            event=event_name,
            timestamp=event.timestamp,
            derived=derived,
            predicted_patients=predicted,
            replanned=False,
            allocation_goal_reached=None,
            plan_valid=None,
            notes=notes,
        )
        self._store(record)
        return record

    def run_cycle(
        self,
        agent: EmergencyAgent,
        *,
        event_name: str = "adaptation_cycle",
        reason: str = "manual adaptation cycle",
        predict: bool | None = None,
        plan: bool = True,
        base_notes: list[str] | None = None,
        derived: bool = False,
        predicted_patients: int = 0,
    ) -> AdaptationRecord:
        notes = list(base_notes or [reason])
        if not base_notes:
            notes = [reason]
        do_predict = self.policy.auto_predict if predict is None else predict
        if do_predict and agent.state.patients:
            agent.assess_all_patients(apply_to_knowledge_base=True)
            predicted_patients = len(agent.state.patients)
            derived = True
            notes.append("refreshed ML/DL predictions")
        elif not derived and self.policy.auto_derive:
            agent.derive()
            derived = True
            notes.append("refreshed logical conclusions")

        replanned = False
        allocation_goal_reached: bool | None = None
        plan_valid: bool | None = None
        if plan:
            action_plan = agent.plan_actions(
                strategy=self.policy.strategy,
                max_expansions=self.policy.max_expansions,
            )
            replanned = True
            allocation_goal_reached = (
                agent.last_allocation.metrics.goal_reached
                if agent.last_allocation is not None
                else None
            )
            plan_valid = action_plan.validation.valid
            notes.append("recomputed search allocation and action plan")
            self.state.pending_replan = False
            self.state.stale_plan = False

        record = AdaptationRecord(
            event=event_name,
            timestamp=datetime.now(timezone.utc),
            derived=derived,
            predicted_patients=predicted_patients,
            replanned=replanned,
            allocation_goal_reached=allocation_goal_reached,
            plan_valid=plan_valid,
            notes=notes,
        )
        if self.state.last_event is None:
            self.state.last_event = AdaptationEvent(
                event=event_name,
                requires_prediction=do_predict,
                requires_replanning=plan,
                reason=reason,
            )
        self._store(record)
        return record

    def mark_planned(self) -> None:
        self.state.pending_replan = False
        self.state.stale_plan = False

    def status(self) -> AdaptationStatus:
        return self.state.status()

    def _store(self, record: AdaptationRecord) -> None:
        self.state.last_record = record
        self.state.history.append(record)
        if len(self.state.history) > 100:
            self.state.history = self.state.history[-100:]
