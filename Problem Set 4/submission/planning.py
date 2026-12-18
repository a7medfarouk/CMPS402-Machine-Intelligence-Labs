"""Implement Bellman action values, a synchronous sweep, and value iteration."""

from collections.abc import Sequence

from rl_lab.model import FiniteModel


def action_values(model: FiniteModel, values: Sequence[float], state: int, gamma: float) -> tuple[float, ...]:
    """Return one expected return per action in model.actions order.

    Args:
        model: Supplied transition model with states, actions, and outcome branches.
        values: Current estimates of V(s), indexed by state ID.
        state: ID of the state whose actions are being evaluated.
        gamma: Discount factor for future rewards.
    """

    q_values = []
    for action in model.actions:
        branches = model.transitions(state, action)
        expected_return = 0.0
        for probability, next_state, reward, terminated in branches:
            if terminated:
                expected_return += probability * reward
            else:
                expected_return += probability * (reward + gamma * values[next_state])
        q_values.append(expected_return)
    
    return tuple(q_values)


def value_iteration_sweep(model: FiniteModel, values: Sequence[float], gamma: float
                          ) -> tuple[list[float], list[int | None], float]:
    """Return (new_values, policy, max_delta) for one synchronous sweep.

    Args:
        model: Supplied transition model defining the states and action IDs.
        values: Read-only estimates from the previous sweep, indexed by state ID.
        gamma: Discount factor for future rewards.

    The new values and policy are indexed by state ID. max_delta measures
    the largest absolute change from the supplied values.
    """
    new_values = [float(value) for value in values]
    policy = [None] * len(model.states)
    max_delta = 0.0

    for state in model.states:
        if model.is_terminal(state):
            new_values[state] = 0.0
            max_delta = max(max_delta, abs(new_values[state] - values[state]))
            continue

        q_values = action_values(model, values, state, gamma)
        best_action = max(range(len(q_values)), key=lambda a: q_values[a])
        
        new_values[state] = q_values[best_action]
        policy[state] = best_action
        max_delta = max(max_delta, abs(new_values[state] - values[state]))

    return new_values, policy, max_delta



def value_iteration(model: FiniteModel, *, gamma: float, max_iterations: int = 200,
                    tolerance: float = 1e-6) -> tuple[list[float], list[int | None], int]:
    """Return (values, policy, completed_sweeps) for a planning run.

    Args:
        model: Supplied transition model to plan on.
        gamma: Discount factor for future rewards.
        max_iterations: Maximum number of sweeps, including zero for the initial result.
        tolerance: Largest value change that counts as convergence.
    """
    values: list[float] = [0.0] * len(model.states)
    policy: list[int | None] = [None] * len(model.states)
    completed_sweeps = 0

    for _ in range(max_iterations):
        values, policy, delta = value_iteration_sweep(model, values, gamma)
        completed_sweeps += 1

        if delta <= tolerance:
            break

    return values, policy, completed_sweeps
