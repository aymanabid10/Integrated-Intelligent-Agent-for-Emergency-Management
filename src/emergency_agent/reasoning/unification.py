"""First-order unification for symbolic facts and nested terms."""

from __future__ import annotations

from collections.abc import Iterable

from emergency_agent.knowledge.facts import Fact

from .terms import (
    Substitution,
    Term,
    apply_substitution,
    freeze_term,
    is_variable,
)


def unify(left: Term | Fact, right: Term | Fact) -> Substitution | None:
    """Return a most-general unifier for two terms or facts, or ``None``."""
    substitution: Substitution = {}
    pairs = _fact_pairs(left, right)
    if pairs is None:
        return None
    for left_term, right_term in pairs:
        if not _unify_terms(left_term, right_term, substitution):
            return None
    return substitution


def unify_all(pairs: Iterable[tuple[Term, Term]]) -> Substitution | None:
    """Unify all term pairs together under a single substitution."""
    substitution: Substitution = {}
    for left, right in pairs:
        if not _unify_terms(left, right, substitution):
            return None
    return substitution


def merge_substitutions(
    left: Substitution,
    right: Substitution,
) -> Substitution | None:
    """Merge two substitutions, rejecting incompatible variable bindings."""
    merged = dict(left)
    for name, term in right.items():
        current = merged.get(name)
        if current is None:
            merged[name] = apply_substitution(term, merged)
            continue
        if not _unify_terms(current, term, merged):
            return None
    return merged


def _fact_pairs(left: Term | Fact, right: Term | Fact) -> list[tuple[Term, Term]] | None:
    if isinstance(left, Fact) and isinstance(right, Fact):
        if left.predicate != right.predicate or len(left.args) != len(right.args):
            return None
        return list(zip(left.args, right.args, strict=False))
    if isinstance(left, Fact) or isinstance(right, Fact):
        return None
    return [(left, right)]


def _unify_terms(left: Term, right: Term, substitution: Substitution) -> bool:
    left = apply_substitution(left, substitution)
    right = apply_substitution(right, substitution)

    if is_variable(left):
        return _bind(left.name, right, substitution)
    if is_variable(right):
        return _bind(right.name, left, substitution)

    if isinstance(left, Fact) and isinstance(right, Fact):
        pairs = _fact_pairs(left, right)
        if pairs is None:
            return False
        return all(_unify_terms(a, b, substitution) for a, b in pairs)

    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        if len(left) != len(right):
            return False
        return all(
            _unify_terms(a, b, substitution) for a, b in zip(left, right, strict=False)
        )

    if isinstance(left, dict) and isinstance(right, dict):
        if set(left) != set(right):
            return False
        return all(
            _unify_terms(left[key], right[key], substitution) for key in left
        )

    if type(left) is not type(right):
        return False
    return bool(freeze_term(left) == freeze_term(right))


def _bind(name: str, term: Term, substitution: Substitution) -> bool:
    if is_variable(term) and term.name == name:
        return True
    if _occurs(name, term, substitution):
        return False
    existing = substitution.get(name)
    if existing is None:
        substitution[name] = term
        return True
    return _unify_terms(existing, term, substitution)


def _occurs(name: str, term: Term, substitution: Substitution) -> bool:
    term = apply_substitution(term, substitution)
    if is_variable(term):
        return term.name == name
    if isinstance(term, Fact):
        return any(_occurs(name, arg, substitution) for arg in term.args)
    if isinstance(term, (list, tuple)):
        return any(_occurs(name, item, substitution) for item in term)
    if isinstance(term, dict):
        return any(_occurs(name, item, substitution) for item in term.values())
    return False
