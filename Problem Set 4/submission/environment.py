"""Implement the delivery grid using Gymnasium's Env API."""

from typing import Any

import gymnasium as gym
from gymnasium import spaces

from rl_lab.contracts import COLS, MAP, MOVES, REWARDS, ROWS, SLIP, START, STEP_REWARD


class DeliveryEnv(gym.Env[int, int]):
    """One discrete state per grid cell and four movement actions."""

    def __init__(self, slip: float = SLIP) -> None:
        """Set up the Gymnasium spaces for the delivery maze.

        Args:
            slip: Probability that a move executes in a perpendicular direction.
        """
        if not 0 <= slip <= 1:
            raise ValueError("slip must be between 0 and 1.")
        self.slip = slip
        self.action_space = spaces.Discrete(4)
        self.observation_space = spaces.Discrete(ROWS * COLS)
        self.state = START

    def reset(self, *, seed: int | None = None,
              options: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        """Return (start observation, info) for a new episode.

        Args:
            seed: Gymnasium RNG seed for reproducible transitions. None keeps the current RNG.
            options: Optional reset settings from Gymnasium callers. This maze has none.
        """
        super().reset(seed=seed)
        self.state = START
        return self.state, {}

    def step(self, action: int) -> tuple[int, float, bool, bool, dict[str, Any]]:
        """Return (next observation, reward, terminated, truncated, info).

        Args:
            action: Intended direction ID. Up=0, Right=1, Down=2, Left=3.

        The info fields describe the executed direction and the outcome.
        """
        action = int(action)
        actual = action
        if self.np_random.random() < self.slip:
            actual = (action + (1 if self.np_random.random() < 0.5 else -1)) % 4

        row, col = divmod(self.state, COLS)
        d_row, d_col = MOVES[actual]
        new_row, new_col = row + d_row, col + d_col
        if 0 <= new_row < ROWS and 0 <= new_col < COLS and MAP[new_row][new_col] != "#":
            row, col = new_row, new_col
        self.state = row * COLS + col

        tile = MAP[row][col]
        reward = float(REWARDS.get(tile, STEP_REWARD))
        terminated = tile in REWARDS
        outcome = "goal" if tile == "G" else "hazard" if tile == "X" else None
        return self.state, reward, terminated, False, {"actual_action": actual, "outcome": outcome}
