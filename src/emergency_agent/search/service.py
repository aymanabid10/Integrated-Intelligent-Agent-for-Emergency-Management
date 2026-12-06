"""Facade for search/allocation to keep agent integration small."""

from __future__ import annotations

from emergency_agent.domain.state import EmergencyEnvironmentState
from emergency_agent.knowledge.facts import Fact

from .algorithms import astar_search, uniform_cost_search
from .models import AllocationPlan, SearchComparisonReport
from .problem import AllocationProblem, derive_requirements


class SearchService:
    """Runs UCS/A* allocation search from current state and reasoning facts."""

    def build_problem(
        self,
        state: EmergencyEnvironmentState,
        derived_facts: list[Fact] | tuple[Fact, ...],
    ) -> AllocationProblem:
        requirements = derive_requirements(state, derived_facts)
        return AllocationProblem(state, requirements)

    def allocate(
        self,
        state: EmergencyEnvironmentState,
        derived_facts: list[Fact] | tuple[Fact, ...],
        *,
        strategy: str = "astar",
        max_expansions: int = 5000,
    ) -> AllocationPlan:
        problem = self.build_problem(state, derived_facts)
        if strategy == "uniform_cost":
            return uniform_cost_search(problem, max_expansions=max_expansions)
        if strategy == "astar":
            return astar_search(problem, max_expansions=max_expansions)
        raise ValueError(f"Unsupported search strategy: {strategy}")

    def compare(
        self,
        state: EmergencyEnvironmentState,
        derived_facts: list[Fact] | tuple[Fact, ...],
        *,
        max_expansions: int = 5000,
    ) -> SearchComparisonReport:
        problem = self.build_problem(state, derived_facts)
        ucs = uniform_cost_search(problem, max_expansions=max_expansions)
        astar = astar_search(problem, max_expansions=max_expansions)
        same = {a.model_dump_json() for a in ucs.assignments} == {
            a.model_dump_json() for a in astar.assignments
        }
        notes = [
            (
                "A* uses an admissible relaxed-cost heuristic: sum of minimum remaining "
                "requirement costs, ignoring resource contention."
            ),
            "Uniform Cost Search uses accumulated action cost g(n) only.",
            (
                "Costs prioritize critical/high-risk requirements and penalize poor "
                "resource matches (for example, wasting ICU beds)."
            ),
        ]
        if not astar.metrics.goal_reached or not ucs.metrics.goal_reached:
            notes.append(
                "No complete valid allocation was found within expansion limits; "
                "best partial plan returned."
            )
        return SearchComparisonReport(
            initial_waiting_patients=list(state.waiting_queue),
            requirements=problem.requirements,
            uniform_cost=ucs,
            astar=astar,
            same_assignments=same,
            notes=notes,
        )
