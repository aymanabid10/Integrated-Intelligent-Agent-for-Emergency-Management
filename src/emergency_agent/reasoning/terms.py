"""Term representation and substitution utilities for symbolic reasoning."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, TypeGuard

from emergency_agent.knowledge.facts import Fact

Term = Any
Substitution = dict[str, Term]


@dataclass(frozen=True, slots=True)
class Variable:
    """A logic variable, distinct from an ordinary string constant."""

    name: str

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("variable name cannot be empty")

    def __str__(self) -> str:
        return f"?{self.name}"


def is_variable(value: Term) -> TypeGuard[Variable]:
    """Return whether a term is a logic variable."""
    return isinstance(value, Variable)


def parse_term(value: Any) -> Term:
    """Convert JSON-friendly input into a term.

    Strings beginning with ``?`` and objects shaped as ``{"variable": name}``
    become :class:`Variable` instances. Other values remain ordinary constants.
    """
    if isinstance(value, Variable):
        return value
    if isinstance(value, str) and value.startswith("?"):
        return Variable(value[1:])
    if isinstance(value, (list, tuple)):
        return tuple(parse_term(item) for item in value)
    if isinstance(value, dict):
        if set(value) == {"variable"}:
            return Variable(str(value["variable"]))
        if set(value) == {"__variable__"}:
            return Variable(str(value["__variable__"]))
        return {str(key): parse_term(item) for key, item in value.items()}
    return value


def parse_fact(
    predicate: str,
    args: Iterable[Any],
    *,
    source: str = "user",
    confidence: float | None = None,
) -> Fact:
    """Build a fact whose arguments may contain logic variables."""
    return Fact(
        predicate=predicate,
        args=tuple(parse_term(arg) for arg in args),
        source=source,
        confidence=confidence,
    )


def render_term(term: Term) -> str:
    """Render a term in a compact, deterministic symbolic form."""
    if isinstance(term, Variable):
        return str(term)
    if isinstance(term, Fact):
        return str(term)
    if isinstance(term, (list, tuple)):
        return "(" + ",".join(render_term(item) for item in term) + ")"
    if isinstance(term, dict):
        entries = ",".join(f"{key}={render_term(value)}" for key, value in sorted(term.items()))
        return "{" + entries + "}"
    if isinstance(term, str):
        return term
    return repr(term)


def term_to_json(term: Term) -> Any:
    """Convert a term into a JSON-serializable API value."""
    if isinstance(term, Variable):
        return {"variable": term.name}
    if isinstance(term, Fact):
        return {
            "predicate": term.predicate,
            "args": [term_to_json(arg) for arg in term.args],
        }
    if isinstance(term, (list, tuple)):
        return [term_to_json(item) for item in term]
    if isinstance(term, dict):
        return {str(key): term_to_json(value) for key, value in term.items()}
    return term


def substitution_to_json(substitution: Mapping[str, Term]) -> dict[str, Any]:
    """Convert a substitution into a JSON-serializable mapping."""
    return {name: term_to_json(term) for name, term in sorted(substitution.items())}


def render_substitution(substitution: Mapping[str, Term]) -> str:
    """Render a substitution as ``{?x=...}`` for inference traces."""
    entries = ", ".join(
        f"?{name}={render_term(term)}" for name, term in sorted(substitution.items())
    )
    return "{" + entries + "}"


def apply_substitution(
    term: Term,
    substitution: Mapping[str, Term],
    _visiting: frozenset[str] = frozenset(),
) -> Term:
    """Apply a substitution recursively to a term or symbolic fact."""
    if isinstance(term, Variable):
        replacement = substitution.get(term.name)
        if replacement is None or term.name in _visiting:
            return term
        return apply_substitution(replacement, substitution, _visiting | {term.name})
    if isinstance(term, Fact):
        return Fact(
            predicate=term.predicate,
            args=tuple(apply_substitution(arg, substitution, _visiting) for arg in term.args),
            source=term.source,
            confidence=term.confidence,
        )
    if isinstance(term, tuple):
        return tuple(apply_substitution(item, substitution, _visiting) for item in term)
    if isinstance(term, list):
        return [apply_substitution(item, substitution, _visiting) for item in term]
    if isinstance(term, dict):
        return {
            key: apply_substitution(value, substitution, _visiting) for key, value in term.items()
        }
    return term


def variables_in(term: Term) -> tuple[Variable, ...]:
    """Return the distinct variables occurring in a term, in first-seen order."""
    found: dict[str, Variable] = {}

    def visit(value: Term) -> None:
        if isinstance(value, Variable):
            found.setdefault(value.name, value)
        elif isinstance(value, Fact):
            for arg in value.args:
                visit(arg)
        elif isinstance(value, (list, tuple)):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            for item in value.values():
                visit(item)

    visit(term)
    return tuple(found.values())


def rename_variables(term: Term, prefix: str) -> tuple[Term, Substitution]:
    """Give every variable in a term a fresh name for standardized clauses."""
    mapping = {
        variable.name: Variable(f"{prefix}_{variable.name}") for variable in variables_in(term)
    }
    return apply_substitution(term, mapping), dict(mapping)


def freeze_term(term: Term) -> Any:
    """Return a hashable representation used to compare logical atoms."""
    if isinstance(term, Variable):
        return ("variable", term.name)
    if isinstance(term, Fact):
        return ("fact", term.predicate, tuple(freeze_term(arg) for arg in term.args))
    if isinstance(term, (list, tuple)):
        return tuple(freeze_term(item) for item in term)
    if isinstance(term, dict):
        return tuple((str(key), freeze_term(value)) for key, value in sorted(term.items()))
    return term


def atom_key(fact: Fact) -> tuple[Any, ...]:
    """Return the logical identity of a fact, ignoring source and confidence."""
    return (fact.predicate, freeze_term(fact.args))
