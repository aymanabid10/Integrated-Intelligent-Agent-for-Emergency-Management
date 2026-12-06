"""Uniform Cost Search and A* for emergency resource allocation."""

from __future__ import annotations

import heapq
import time
from dataclasses import dataclass

from .models import AllocationPlan, AssignmentDecision, SearchNodeMetrics, SearchStrategyName
from .problem import DEFERRED_RESOURCE_ID, AllocationProblem, AllocationState


@dataclass(slots=True)
class _Node:
    state: AllocationState
    path_cost: float
    decisions: tuple[AssignmentDecision, ...]


def _reconstruct_assignments(
    node: _Node, problem: AllocationProblem
) -> list[AssignmentDecision]:
    assignments: list[AssignmentDecision] = [
        decision for decision in node.decisions if decision.resource_id != DEFERRED_RESOURCE_ID
    ]
    for index, resource_id in enumerate(node.state.assignments):
        if resource_id is None or resource_id == DEFERRED_RESOURCE_ID:
            continue
        req = problem.requirements[index]
        if any(
            a.patient_id == req.patient_id
            and a.resource_type == req.resource_type
            and a.resource_id == resource_id
            for a in assignments
        ):
            continue
        assignments.append(
            AssignmentDecision(
                patient_id=req.patient_id,
                resource_type=req.resource_type,
                resource_id=resource_id,
                reason=f"Existing assignment kept: {req.reason}",
                cost=0.0,
            )
        )
    return sorted(assignments, key=lambda a: (a.patient_id, a.resource_type, a.resource_id))


def _plan_from_node(
    *,
    strategy: SearchStrategyName,
    node: _Node,
    problem: AllocationProblem,
    expanded: int,
    generated: int,
    frontier_max: int,
    explored: int,
    started: float,
    goal_reached: bool,
) -> AllocationPlan:
    runtime_ms = round((time.perf_counter() - started) * 1000, 3)
    return AllocationPlan(
        strategy=strategy,
        assignments=_reconstruct_assignments(node, problem),
        total_cost=round(node.path_cost, 4),
        requirements=list(problem.requirements),
        satisfied_requirements=problem.satisfied_requirements(node.state),
        unmet_requirements=problem.unmet_requirements(node.state),
        metrics=SearchNodeMetrics(
            strategy=strategy,
            expanded_nodes=expanded,
            generated_nodes=generated,
            frontier_max_size=frontier_max,
            explored_states=explored,
            solution_cost=round(node.path_cost, 4) if goal_reached else None,
            runtime_ms=runtime_ms,
            goal_reached=goal_reached,
        ),
    )


def uniform_cost_search(
    problem: AllocationProblem, *, max_expansions: int = 5000
) -> AllocationPlan:
    return _best_first_search(
        problem, strategy="uniform_cost", use_heuristic=False, max_expansions=max_expansions
    )


def astar_search(problem: AllocationProblem, *, max_expansions: int = 5000) -> AllocationPlan:
    return _best_first_search(
        problem, strategy="astar", use_heuristic=True, max_expansions=max_expansions
    )


def _best_first_search(
    problem: AllocationProblem,
    *,
    strategy: SearchStrategyName,
    use_heuristic: bool,
    max_expansions: int,
) -> AllocationPlan:
    started = time.perf_counter()
    counter = 0
    start = _Node(state=problem.initial_state, path_cost=0.0, decisions=())
    start_h = problem.heuristic(start.state) if use_heuristic else 0.0
    frontier: list[tuple[float, float, int, _Node]] = [
        (start.path_cost + start_h, start_h, counter, start)
    ]
    best_cost_by_state: dict[tuple[str | None, ...], float] = {start.state.signature: 0.0}

    expanded = 0
    generated = 1
    frontier_max = 1
    explored: set[tuple[str | None, ...]] = set()
    best_goal: _Node | None = None

    while frontier and expanded < max_expansions:
        frontier_max = max(frontier_max, len(frontier))
        _, _, _, node = heapq.heappop(frontier)
        signature = node.state.signature
        known_cost = best_cost_by_state.get(signature)
        if known_cost is not None and node.path_cost > known_cost + 1e-9:
            continue
        if signature in explored:
            continue
        explored.add(signature)
        expanded += 1

        if problem.is_goal(node.state):
            return _plan_from_node(
                strategy=strategy,
                node=node,
                problem=problem,
                expanded=expanded,
                generated=generated,
                frontier_max=frontier_max,
                explored=len(explored),
                started=started,
                goal_reached=True,
            )

        actions = problem.actions(node.state)
        if not actions and (best_goal is None or node.path_cost < best_goal.path_cost):
            best_goal = node
        for action in actions:
            child_state = problem.apply(node.state, action)
            child_cost = round(node.path_cost + action.decision.cost, 4)
            child_sig = child_state.signature
            prev = best_cost_by_state.get(child_sig)
            if prev is not None and child_cost >= prev - 1e-9:
                continue
            best_cost_by_state[child_sig] = child_cost
            child = _Node(
                state=child_state,
                path_cost=child_cost,
                decisions=node.decisions + (action.decision,),
            )
            counter += 1
            generated += 1
            heuristic = problem.heuristic(child_state) if use_heuristic else 0.0
            heapq.heappush(frontier, (child_cost + heuristic, heuristic, counter, child))

    fallback = best_goal or start
    return _plan_from_node(
        strategy=strategy,
        node=fallback,
        problem=problem,
        expanded=expanded,
        generated=generated,
        frontier_max=frontier_max,
        explored=len(explored),
        started=started,
        goal_reached=problem.is_goal(fallback.state),
    )
