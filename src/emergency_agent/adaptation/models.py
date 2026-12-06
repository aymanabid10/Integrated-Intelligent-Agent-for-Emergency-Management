from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field


class AdaptationPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_derive: bool = True
    auto_predict: bool = False
    auto_plan: bool = False
    max_expansions: int = Field(default=5000, ge=1)
    strategy: str = "astar"


class AdaptationEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    requires_prediction: bool = False
    requires_replanning: bool = False
    reason: str = ""


class AdaptationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: str
    timestamp: datetime
    derived: bool = False
    predicted_patients: int = 0
    replanned: bool = False
    allocation_goal_reached: bool | None = None
    plan_valid: bool | None = None
    notes: list[str] = Field(default_factory=list)


class AdaptationStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy: AdaptationPolicy
    last_event: AdaptationEvent | None = None
    last_record: AdaptationRecord | None = None
    pending_replan: bool = False
    stale_plan: bool = False
    history_count: int = 0


@dataclass(slots=True)
class AdaptationState:
    policy: AdaptationPolicy = field(default_factory=AdaptationPolicy)
    last_event: AdaptationEvent | None = None
    last_record: AdaptationRecord | None = None
    pending_replan: bool = False
    stale_plan: bool = False
    history: list[AdaptationRecord] = field(default_factory=list)

    def status(self) -> AdaptationStatus:
        return AdaptationStatus(
            policy=self.policy,
            last_event=self.last_event,
            last_record=self.last_record,
            pending_replan=self.pending_replan,
            stale_plan=self.stale_plan,
            history_count=len(self.history),
        )
