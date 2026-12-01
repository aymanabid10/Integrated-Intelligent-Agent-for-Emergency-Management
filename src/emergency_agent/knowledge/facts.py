from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Fact(BaseModel):
    """Symbolic predicate/fact used by the knowledge base."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    predicate: str
    args: tuple[Any, ...] = Field(default_factory=tuple)
    source: str = "state"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    def __str__(self) -> str:
        rendered = ",".join(self._render_arg(a) for a in self.args)
        return f"{self.predicate}({rendered})"

    @staticmethod
    def _render_arg(value: Any) -> str:
        if isinstance(value, str):
            return value
        return repr(value)
