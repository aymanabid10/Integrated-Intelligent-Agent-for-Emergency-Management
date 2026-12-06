"""Declarative rules used by the Block 2 reasoning engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from emergency_agent.knowledge.facts import Fact

from .terms import Variable, apply_substitution, variables_in


@dataclass(frozen=True, slots=True)
class RuleGuard:
    """A numeric precondition attached to a rule body variable."""

    variable: Variable
    minimum: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.minimum <= 1.0:
            raise ValueError("guard minimum must be between 0 and 1")

    def is_satisfied(self, substitution: dict[str, object]) -> bool:
        """Return whether the bound value meets the confidence threshold."""
        value = substitution.get(self.variable.name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return float(value) >= self.minimum

    def __str__(self) -> str:
        return f"{self.variable}>={self.minimum}"


@dataclass(frozen=True, slots=True)
class Rule:
    """A Horn clause with optional confidence guards.

    ``head`` is concluded when every fact in ``body`` matches and every guard
    passes. Variables are first-class :class:`Variable` objects so the same
    rule can be standardized apart before each inference attempt.
    """

    name: str
    head: Fact
    body: tuple[Fact, ...] = ()
    guards: tuple[RuleGuard, ...] = ()
    confidence: float | None = None
    description: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("rule name cannot be empty")
        if self.confidence is not None and not 0.0 <= self.confidence <= 1.0:
            raise ValueError("rule confidence must be between 0 and 1")

        body_variables = {
            variable.name
            for fact in self.body
            for variable in variables_in(fact)
        }
        head_variables = {variable.name for variable in variables_in(self.head)}
        if not head_variables.issubset(body_variables):
            raise ValueError("all head variables must also occur in the rule body")
        if any(guard.variable.name not in body_variables for guard in self.guards):
            raise ValueError("all guard variables must also occur in the rule body")

    @property
    def premises(self) -> tuple[str, ...]:
        return tuple(str(fact) for fact in self.body)

    @property
    def conclusion(self) -> str:
        return str(self.head)

    @property
    def guard_descriptions(self) -> tuple[str, ...]:
        return tuple(str(guard) for guard in self.guards)

    @property
    def variables(self) -> tuple[Variable, ...]:
        return variables_in((self.head, self.body))

    def standardized(self, prefix: str) -> Rule:
        """Return a copy whose variables are fresh for one inference step."""
        mapping = {
            variable.name: Variable(f"{prefix}_{variable.name}") for variable in self.variables
        }
        return Rule(
            name=self.name,
            head=cast(Fact, apply_substitution(self.head, mapping)),
            body=tuple(cast(Fact, apply_substitution(fact, mapping)) for fact in self.body),
            guards=tuple(
                RuleGuard(
                    variable=cast(Variable, apply_substitution(guard.variable, mapping)),
                    minimum=guard.minimum,
                )
                for guard in self.guards
            ),
            confidence=self.confidence,
            description=self.description,
        )

    def __str__(self) -> str:
        premises = " AND ".join(self.premises)
        guards = " ".join(self.guard_descriptions)
        prefix = f"{premises} " if premises else ""
        guard_prefix = f"[{guards}] " if guards else ""
        return f"{prefix}{guard_prefix}-> {self.conclusion}"


def default_rules(confidence_threshold: float = 0.5) -> tuple[Rule, ...]:
    """Build the default emergency-domain rule set.

    The set implements the PDF examples, bridges Block 1 symptom facts such as
    ``HasSymptom(P1,ChestPain)`` to the rule vocabulary, and converts ML/DL risk
    evidence once its confidence reaches ``confidence_threshold``.
    """
    if not 0.0 <= confidence_threshold <= 1.0:
        raise ValueError("confidence_threshold must be between 0 and 1")

    x = Variable("x")
    c = Variable("c")

    def fact(predicate: str, *args: object) -> Fact:
        return Fact(predicate=predicate, args=args, source="rule")

    guard = RuleGuard(c, confidence_threshold)

    return (
        Rule(
            name="chest_pain_bridge",
            head=fact("ChestPain", x),
            body=(fact("HasSymptom", x, "ChestPain"),),
            description="Translates the Block 1 HasSymptom vocabulary into ChestPain.",
        ),
        Rule(
            name="chest_pain_low_blood_pressure",
            head=fact("HighRisk", x),
            body=(fact("ChestPain", x), fact("LowBloodPressure", x)),
            description="Chest pain combined with low blood pressure implies high risk.",
        ),
        Rule(
            name="high_risk_urgent_evaluation",
            head=fact("RequiresUrgentEvaluation", x),
            body=(fact("HighRisk", x),),
            description="High-risk patients require urgent evaluation.",
        ),
        Rule(
            name="critical_risk_icu",
            head=fact("RequiresICU", x),
            body=(fact("CriticalRisk", x),),
            description="Critical-risk patients require an ICU bed.",
        ),
        Rule(
            name="critical_risk_high_risk",
            head=fact("HighRisk", x),
            body=(fact("CriticalRisk", x),),
            description="Critical risk is also high risk, so urgent evaluation follows.",
        ),
        Rule(
            name="severity_high",
            head=fact("HighRisk", x),
            body=(fact("Severity", x, "high"),),
            description="A high severity label from Block 1 implies high risk.",
        ),
        Rule(
            name="severity_critical",
            head=fact("CriticalRisk", x),
            body=(fact("Severity", x, "critical"),),
            description="A critical severity label from Block 1 implies critical risk.",
        ),
        Rule(
            name="predicted_risk_high",
            head=fact("HighRisk", x),
            body=(fact("PredictedRisk", x, "High"),),
            description="A high predicted-risk label from Block 1 implies high risk.",
        ),
        Rule(
            name="ml_low_risk",
            head=fact("LowRisk", x),
            body=(fact("ML_Risk", x, "Low", c),),
            guards=(guard,),
            description="A sufficiently confident ML Low prediction implies low risk.",
        ),
        Rule(
            name="ml_medium_risk",
            head=fact("MediumRisk", x),
            body=(fact("ML_Risk", x, "Medium", c),),
            guards=(guard,),
            description="A sufficiently confident ML Medium prediction implies medium risk.",
        ),
        Rule(
            name="ml_high_risk",
            head=fact("HighRisk", x),
            body=(fact("ML_Risk", x, "High", c),),
            guards=(guard,),
            description="A sufficiently confident ML High prediction implies high risk.",
        ),
        Rule(
            name="ml_critical_risk",
            head=fact("CriticalRisk", x),
            body=(fact("ML_Risk", x, "Critical", c),),
            guards=(guard,),
            description="A sufficiently confident ML Critical prediction implies critical risk.",
        ),
        Rule(
            name="dl_low_risk",
            head=fact("LowRisk", x),
            body=(fact("DL_Risk", x, "Low", c),),
            guards=(guard,),
            description="A sufficiently confident DL Low prediction implies low risk.",
        ),
        Rule(
            name="dl_medium_risk",
            head=fact("MediumRisk", x),
            body=(fact("DL_Risk", x, "Medium", c),),
            guards=(guard,),
            description="A sufficiently confident DL Medium prediction implies medium risk.",
        ),
        Rule(
            name="dl_high_risk",
            head=fact("HighRisk", x),
            body=(fact("DL_Risk", x, "High", c),),
            guards=(guard,),
            description="A sufficiently confident DL High prediction implies high risk.",
        ),
        Rule(
            name="dl_critical_risk",
            head=fact("CriticalRisk", x),
            body=(fact("DL_Risk", x, "Critical", c),),
            guards=(guard,),
            description="A sufficiently confident DL Critical prediction implies critical risk.",
        ),
        Rule(
            name="medium_risk_chest_pain_urgent",
            head=fact("RequiresUrgentEvaluation", x),
            body=(fact("MediumRisk", x), fact("ChestPain", x)),
            description=(
                "Medium learned risk combined with chest pain requires urgent evaluation."
            ),
        ),
    )
