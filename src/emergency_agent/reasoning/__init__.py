"""Block 2 logical reasoning, deduction, unification, and resolution."""

from .engine import ReasoningEngine
from .models import DeductionResult, DerivationStep, QueryResult, ResolutionStep, UnificationResult
from .rules import Rule, RuleGuard, default_rules
from .terms import Variable, parse_fact, parse_term, substitution_to_json, term_to_json
from .unification import unify

__all__ = [
    "DeductionResult",
    "DerivationStep",
    "QueryResult",
    "ResolutionStep",
    "Rule",
    "RuleGuard",
    "ReasoningEngine",
    "UnificationResult",
    "Variable",
    "default_rules",
    "parse_fact",
    "parse_term",
    "substitution_to_json",
    "term_to_json",
    "unify",
]
