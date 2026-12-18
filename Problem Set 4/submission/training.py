"""Connect your agents to an environment and record the training metrics."""

from typing import Protocol

import gymnasium as gym
import numpy as np
from numpy.typing import NDArray

from rl_lab.contracts import Algorithm, Episode
from .agents import choose_action, q_learning_update, sarsa_update


class Logger(Protocol):
    def log(self, data: dict[str, int | float]) -> None: ...


def run_episode(env: gym.Env[int, int], q: NDArray[np.float64], algorithm: Algorithm, *,
                alpha: float, gamma: float, epsilon: float, rng: np.random.Generator,
                seed: int, training: bool) -> Episode:
    """Run one episode and return Episode(total_reward, steps, outcome).

    Args:
        env: Gymnasium environment for this episode. The app wraps it with TimeLimit.
        q: Mutable Q-table indexed by [state, action], shared across episodes.
        algorithm: Update rule to use during training, "q-learning" or "sarsa".
        alpha: Learning rate passed to the update rule.
        gamma: Discount factor for future rewards.
        epsilon: Exploration probability during training.
        rng: Supplied generator for action selection, including ties.
        seed: Seed to pass when resetting the environment.
        training: True for exploration and updates. False for greedy evaluation with a frozen table.
    """
    explore = epsilon if training else 0.0
    state, _ = env.reset(seed=seed)
    action = choose_action(q[state], explore, rng)
    total_reward, steps = 0.0, 0
    outcome = "limit"

    while True:
        next_state, reward, terminated, truncated, info = env.step(action)
        total_reward += reward
        steps += 1
        done = terminated or truncated

        # Pick the next action up front: SARSA must update with the action it will actually take.
        next_action = None if terminated else choose_action(q[next_state], explore, rng)

        if training:
            if algorithm == "sarsa":
                q[state, action] = sarsa_update(q[state, action], reward, q[next_state], next_action,
                                                alpha=alpha, gamma=gamma, terminated=terminated)
            else:
                q[state, action] = q_learning_update(q[state, action], reward, q[next_state],
                                                     alpha=alpha, gamma=gamma, terminated=terminated)

        if terminated:
            outcome = info.get("outcome") or ("goal" if reward > 0 else "hazard")
        if done:
            break
        state, action = next_state, next_action

    return Episode(total_reward, steps, outcome)


def log_episode(run: Logger, episode: int, result: Episode) -> None:
    """Call run.log with the three training metrics listed in the handout.

    Args:
        run: Supplied logger that forwards the row to W&B and the comparison report.
        episode: One-based training episode number.
        result: Total reward, step count, and outcome returned by run_episode.
    """
    run.log({"episode": episode, "episode_return": result.total_reward,
             "goal_reached": int(result.outcome == "goal")})
