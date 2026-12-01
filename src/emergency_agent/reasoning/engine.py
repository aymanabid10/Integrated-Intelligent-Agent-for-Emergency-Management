"""Forward-chaining deduction and resolution-based logical querying."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from emergency_agent.knowledge.facts import Fact
from emergency_agent.knowledge.knowledge_base import KnowledgeBase

from .models import DeductionResult, DerivationStep, QueryResult, UnificationResult
from .resolution import prove
from .rules import Rule, default_rules
from .terms import apply_substitution, atom_key, render_substitution
from .unification import merge_substitutions
from .unification import unify as unify_terms

REASONING_SOURCE = "reasoning"


class ReasoningEngine:
    """Derives symbolic conclusions and answers logical queries.

    Forward chaining materializes all conclusions from the current knowledge
    base, while resolution provides a formal refutation trace for user queries.
    Derived facts are marked with :data:`REASONING_SOURCE` so they can be
    recomputed whenever the environment or asserted evidence changes.
    """

    def __init__(
        self,
        rules: Sequence[Rule] | None = None,
        confidence_threshold: float = 0.5,
        max_iterations: int = 100,
        max_resolution_steps: int = 500,
    ) -> None:
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0 and 1")
        if max_iterations < 1 or max_resolution_steps < 1:
            raise ValueError("reasoning limits must be positive")
        self._rules = tuple(rules) if rules is not None else None
        self._confidence_threshold = confidence_threshold
        self._max_iterations = max_iterations
        self._max_resolution_steps = max_resolution_steps

    @property
    def confidence_threshold(self) -> float:
        return self._confidence_threshold

    def rules(self, confidence_threshold: float | None = None) -> tuple[Rule, ...]:
        """Return the active rules, rebuilding defaults for a new threshold."""
        threshold = (
            self._confidence_threshold if confidence_threshold is None else confidence_threshold
        )
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0 and 1")
        if self._rules is not None:
            return self._rules
        return default_rules(threshold)

    def unify(self, left: Fact, right: Fact) -> UnificationResult:
        """Unify two fact patterns and return the resulting substitution."""
        substitution = unify_terms(left, right)
        return UnificationResult(
            unified=substitution is not None,
            left=str(left),
            right=str(right),
            substitution=dict(substitution or {}),
        )

    def derive(
        self,
        knowledge_base: KnowledgeBase,
        confidence_threshold: float | None = None,
    ) -> DeductionResult:
        """Apply forward chaining and persist new conclusions in the knowledge base."""
        rules = self.rules(confidence_threshold)
        knowledge_base.clear_derived(source=REASONING_SOURCE)
        known_atoms = {atom_key(fact) for fact in knowledge_base.facts}
        steps: list[DerivationStep] = []
        new_facts: list[str] = []
        iterations = 0

        for iteration in range(1, self._max_iterations + 1):
            iterations = iteration
            pending = 0

            for rule in rules:
                standardized = rule.standardized(prefix=f"r{iteration}_{rule.name}")
                for premises, substitution in self._match_body(
                    knowledge_base, standardized.body
                ):
                    if any(
                        not guard.is_satisfied(substitution) for guard in standardized.guards
                    ):
                        continue

                    head = cast(Fact, apply_substitution(standardized.head, substitution))
                    key = atom_key(head)
                    if key in known_atoms:
                        continue

                    confidence = self._infer_confidence(premises, substitution, standardized)
                    conclusion = Fact(
                        predicate=head.predicate,
                        args=head.args,
                        source=REASONING_SOURCE,
                        confidence=confidence,
                    )
                    if not knowledge_base.add_derived_fact(conclusion):
                        continue

                    known_atoms.add(key)
                    pending += 1
                    steps.append(
                        DerivationStep(
                            rule=rule.name,
                            iteration=iteration,
                            premises=tuple(str(premise) for premise in premises),
                            substitution=self._strip_prefix(
                                substitution, f"r{iteration}_{rule.name}_"
                            ),
                            conclusion=str(conclusion),
                            confidence=confidence,
                        )
                    )

            if pending == 0:
                break
            new_facts.extend(
                str(fact)
                for fact in knowledge_base.derived_facts
                if fact.source == REASONING_SOURCE
            )
            new_facts = sorted(set(new_facts))

        return DeductionResult(
            new_facts=tuple(new_facts),
            steps=tuple(steps),
            facts=tuple(knowledge_base.as_strings()),
            iterations=iterations,
        )

    def query(
        self,
        knowledge_base: KnowledgeBase,
        goal: Fact,
        confidence_threshold: float | None = None,
    ) -> QueryResult:
        """Answer a query with resolution and include the proof trace."""
        deduction = self.derive(knowledge_base, confidence_threshold)
        proof = prove(
            knowledge_base.facts,
            self.rules(confidence_threshold),
            goal,
            self._max_resolution_steps,
        )

        answers: dict[str, dict[str, object]] = {}
        for fact in knowledge_base.facts:
            substitution = unify_terms(goal, fact)
            if substitution is not None:
                answers[render_substitution(substitution)] = substitution

        best = next(iter(answers.values()), {})
        if proof.entailed:
            answer = str(cast(Fact, apply_substitution(goal, best)))
            message = f"Query entailed after exploring {proof.clauses_explored} clauses."
        else:
            answer = None
            best = {}
            message = f"No refutation found after exploring {proof.clauses_explored} clauses."

        return QueryResult(
            query=str(goal),
            entailed=proof.entailed,
            answer=answer,
            substitution=best,
            answers=tuple(answers.values()),
            steps=proof.steps,
            supporting_derivations=deduction.steps,
            message=message,
        )

    def _match_body(
        self,
        knowledge_base: KnowledgeBase,
        body: tuple[Fact, ...],
    ) -> list[tuple[tuple[Fact, ...], dict[str, object]]]:
        solutions: list[tuple[tuple[Fact, ...], dict[str, object]]] = [((), {})]
        for pattern in body:
            next_solutions: list[tuple[tuple[Fact, ...], dict[str, object]]] = []
            for premises, substitution in solutions:
                current = cast(Fact, apply_substitution(pattern, substitution))
                for fact in knowledge_base.query(current.predicate):
                    binding = unify_terms(current, fact)
                    if binding is None:
                        continue
                    merged = merge_substitutions(substitution, binding)
                    if merged is None:
                        continue
                    next_solutions.append((premises + (fact,), merged))
            solutions = self._dedupe_solutions(next_solutions)
            if not solutions:
                break
        return solutions

    @staticmethod
    def _dedupe_solutions(
        solutions: list[tuple[tuple[Fact, ...], dict[str, object]]],
    ) -> list[tuple[tuple[Fact, ...], dict[str, object]]]:
        seen: set[tuple[str, ...]] = set()
        unique: list[tuple[tuple[Fact, ...], dict[str, object]]] = []
        for premises, substitution in solutions:
            key = tuple(str(premise) for premise in premises) + (
                render_substitution(substitution),
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append((premises, substitution))
        return unique

    @staticmethod
    def _infer_confidence(
        premises: tuple[Fact, ...],
        substitution: dict[str, object],
        rule: Rule,
    ) -> float | None:
        values = [fact.confidence for fact in premises if fact.confidence is not None]
        for guard in rule.guards:
            value = substitution.get(guard.variable.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            values.append(float(value))
        if rule.confidence is not None:
            values.append(rule.confidence)
        return min(values) if values else None

    @staticmethod
    def _strip_prefix(substitution: dict[str, object], prefix: str) -> dict[str, object]:
        return {
            name[len(prefix) :] if name.startswith(prefix) else name: term
            for name, term in substitution.items()
        }
