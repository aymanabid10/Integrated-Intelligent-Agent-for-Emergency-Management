"""Resolution Refutation for formal logical queries."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

from emergency_agent.knowledge.facts import Fact

from .models import ResolutionStep
from .rules import Rule
from .terms import (
    Variable,
    apply_substitution,
    atom_key,
    variables_in,
)
from .unification import unify


@dataclass(frozen=True, slots=True)
class Literal:
    """A signed symbolic atom used in a resolution clause."""

    atom: Fact
    positive: bool = True

    def negated(self) -> Literal:
        """Return the literal with the opposite polarity."""
        return Literal(self.atom, not self.positive)

    def __str__(self) -> str:
        prefix = "" if self.positive else "NOT "
        return f"{prefix}{self.atom}"


Clause = tuple[Literal, ...]


@dataclass(frozen=True, slots=True)
class ProofClause:
    """A clause in the resolution search, with optional proof provenance."""

    literals: Clause
    parents: tuple[int, int] | None = None
    step: ResolutionStep | None = None


@dataclass(frozen=True, slots=True)
class ResolutionProof:
    """Result of a resolution refutation, including its trace."""

    entailed: bool
    steps: tuple[ResolutionStep, ...]
    clauses_explored: int


def prove(
    facts: Iterable[Fact],
    rules: Iterable[Rule],
    goal: Fact,
    max_steps: int = 500,
) -> ResolutionProof:
    """Attempt a refutation proof of ``goal`` from facts and Horn rules."""
    clauses: list[ProofClause] = []
    seen: set[frozenset[tuple[bool, str]]] = set()
    all_steps: list[ResolutionStep] = []

    def add_clause(literals: Clause) -> int | None:
        key = _clause_key(literals)
        if key in seen:
            return None
        seen.add(key)
        clauses.append(ProofClause(literals=literals))
        return len(clauses) - 1

    unique_facts: dict[tuple[object, ...], Fact] = {}
    for fact in sorted(facts, key=str):
        unique_facts.setdefault(atom_key(fact), fact)
    for fact in unique_facts.values():
        add_clause((Literal(fact),))

    for rule in sorted(rules, key=lambda item: item.name):
        if rule.guards:
            continue
        add_clause(
            tuple(Literal(premise, False) for premise in rule.body)
            + (Literal(rule.head),)
        )

    goal_index = add_clause((Literal(goal, False),))
    if goal_index is None:
        return ResolutionProof(entailed=False, steps=(), clauses_explored=0)

    queue: deque[int] = deque([goal_index])
    processed = 0

    while queue and processed < max_steps:
        current_index = queue.popleft()
        processed += 1
        for other_index in range(len(clauses)):
            if other_index == current_index:
                continue
            resolvents = _resolve(
                clauses[current_index].literals,
                clauses[other_index].literals,
                (current_index, other_index),
            )
            for resolvent, step in resolvents:
                all_steps.append(step)
                if not resolvent:
                    empty_index = len(clauses)
                    clauses.append(
                        ProofClause(literals=resolvent, parents=step.parents, step=step)
                    )
                    return ResolutionProof(
                        entailed=True,
                        steps=_proof_chain(clauses, empty_index),
                        clauses_explored=processed,
                    )
                new_index = add_clause(resolvent)
                if new_index is not None:
                    clauses[new_index] = ProofClause(
                        literals=resolvent, parents=step.parents, step=step
                    )
                    queue.append(new_index)

    return ResolutionProof(
        entailed=False,
        steps=tuple(all_steps),
        clauses_explored=processed,
    )


def format_clause(clause: Clause) -> str:
    """Render a clause as an ``OR``-separated string."""
    if not clause:
        return "EMPTY"
    return " OR ".join(str(literal) for literal in clause)


def _resolve(
    left: Clause,
    right: Clause,
    parents: tuple[int, int],
) -> list[tuple[Clause, ResolutionStep]]:
    standardized_left = _standardize_clause(left, "L")
    standardized_right = _standardize_clause(right, "R")
    results: list[tuple[Clause, ResolutionStep]] = []

    for left_position, left_literal in enumerate(standardized_left):
        for right_position, right_literal in enumerate(standardized_right):
            if left_literal.positive == right_literal.positive:
                continue
            substitution = unify(left_literal.atom, right_literal.atom)
            if substitution is None:
                continue

            remaining: list[Literal] = []
            for position, literal in enumerate(standardized_left):
                if position != left_position:
                    remaining.append(
                        Literal(
                            cast(Fact, apply_substitution(literal.atom, substitution)),
                            literal.positive,
                        )
                    )
            for position, literal in enumerate(standardized_right):
                if position != right_position:
                    remaining.append(
                        Literal(
                            cast(Fact, apply_substitution(literal.atom, substitution)),
                            literal.positive,
                        )
                    )

            resolvent = _clean_clause(remaining)
            if _is_tautology(resolvent):
                continue
            results.append(
                (
                    resolvent,
                    ResolutionStep(
                        parents=parents,
                        left_clause=format_clause(left),
                        right_clause=format_clause(right),
                        substitution=dict(substitution),
                        resolvent=format_clause(resolvent),
                    ),
                )
            )
    return results


def _standardize_clause(clause: Clause, prefix: str) -> Clause:
    mapping = {
        variable.name: Variable(f"{prefix}_{variable.name}")
        for literal in clause
        for variable in variables_in(literal.atom)
    }
    return tuple(
        Literal(cast(Fact, apply_substitution(literal.atom, mapping)), literal.positive)
        for literal in clause
    )


def _clean_clause(literals: list[Literal]) -> Clause:
    seen: set[tuple[bool, tuple[object, ...]]] = set()
    cleaned: list[Literal] = []
    for literal in literals:
        key = (literal.positive, atom_key(literal.atom))
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(literal)
    return tuple(sorted(cleaned, key=str))


def _is_tautology(clause: Clause) -> bool:
    for index, literal in enumerate(clause):
        for other in clause[index + 1 :]:
            if literal.positive != other.positive and unify(literal.atom, other.atom) is not None:
                return True
    return False


def _clause_key(clause: Clause) -> frozenset[tuple[bool, str]]:
    mapping: dict[str, Variable] = {}
    for literal in clause:
        for variable in variables_in(literal.atom):
            if variable.name not in mapping:
                mapping[variable.name] = Variable(f"v{len(mapping)}")
    return frozenset(
        (literal.positive, str(apply_substitution(literal.atom, mapping)))
        for literal in clause
    )


def _proof_chain(clauses: list[ProofClause], index: int) -> tuple[ResolutionStep, ...]:
    clause = clauses[index]
    if clause.parents is None or clause.step is None:
        return ()
    left_index, right_index = clause.parents
    return (
        _proof_chain(clauses, left_index)
        + _proof_chain(clauses, right_index)
        + (clause.step,)
    )
