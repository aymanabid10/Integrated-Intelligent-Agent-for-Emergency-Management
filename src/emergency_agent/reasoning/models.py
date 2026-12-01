"""Serializable results and inference traces produced by the reasoner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .terms import Term, substitution_to_json


@dataclass(frozen=True, slots=True)
class UnificationResult:
    """Outcome of a unification attempt."""

    unified: bool
    left: str
    right: str
    substitution: dict[str, Term]

    def to_dict(self) -> dict[str, Any]:
        return {
            "unified": self.unified,
            "left": self.left,
            "right": self.right,
            "substitution": substitution_to_json(self.substitution),
        }


@dataclass(frozen=True, slots=True)
class DerivationStep:
    """One rule application in a forward-chaining trace."""

    rule: str
    iteration: int
    premises: tuple[str, ...]
    substitution: dict[str, Term]
    conclusion: str
    confidence: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "iteration": self.iteration,
            "premises": list(self.premises),
            "substitution": substitution_to_json(self.substitution),
            "conclusion": self.conclusion,
            "confidence": self.confidence,
        }


@dataclass(frozen=True, slots=True)
class DeductionResult:
    """Derived facts and the complete forward-chaining trace."""

    new_facts: tuple[str, ...]
    steps: tuple[DerivationStep, ...]
    facts: tuple[str, ...]
    iterations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "new_facts": list(self.new_facts),
            "trace": [step.to_dict() for step in self.steps],
            "facts": list(self.facts),
            "iterations": self.iterations,
        }


@dataclass(frozen=True, slots=True)
class ResolutionStep:
    """One resolution step in a refutation proof."""

    parents: tuple[int, int]
    left_clause: str
    right_clause: str
    substitution: dict[str, Term]
    resolvent: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "parents": list(self.parents),
            "left_clause": self.left_clause,
            "right_clause": self.right_clause,
            "substitution": substitution_to_json(self.substitution),
            "resolvent": self.resolvent,
        }


@dataclass(frozen=True, slots=True)
class QueryResult:
    """Answer to a resolution query, including its proof trace."""

    query: str
    entailed: bool
    answer: str | None
    substitution: dict[str, Term]
    answers: tuple[dict[str, Term], ...]
    steps: tuple[ResolutionStep, ...]
    supporting_derivations: tuple[DerivationStep, ...]
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "entailed": self.entailed,
            "answer": self.answer,
            "substitution": substitution_to_json(self.substitution),
            "answers": [substitution_to_json(item) for item in self.answers],
            "resolution_trace": [step.to_dict() for step in self.steps],
            "supporting_derivations": [
                step.to_dict() for step in self.supporting_derivations
            ],
            "message": self.message,
        }
