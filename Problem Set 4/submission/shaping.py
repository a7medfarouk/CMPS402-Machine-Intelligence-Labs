"""Choose parameters for the six two-goal reward-shaping scenarios."""

from rl_lab.shaping import Parameters


def near_risky() -> Parameters:
    """Choose the near goal by the cliff-edge route."""
    # Low slip makes the cliff edge safe enough, and the -2 step cost with gamma 0.7
    # makes the far goal not worth the long detour.
    return {"slip": 0.05, "gamma": 0.7, "step_reward": -2.0}


def near_safe() -> Parameters:
    """Choose the near goal by the upper route."""
    # High slip makes walking beside the cliff dangerous, so the longer upper route wins.
    return {"slip": 0.3, "gamma": 0.5, "step_reward": -1.0}


def far_risky() -> Parameters:
    """Choose the far goal by the cliff-edge route."""
    # No slip and a patient gamma: the +10 goal is worth the shortest path along the cliff.
    return {"slip": 0.0, "gamma": 0.95, "step_reward": -1.0}


def far_safe() -> Parameters:
    """Choose the far goal by the upper route."""
    # Patient and cheap steps make the far goal attractive; slip makes the cliff route too risky.
    return {"slip": 0.2, "gamma": 0.95, "step_reward": 0.0}


def avoid_all_exits() -> Parameters:
    """Stay in a cycle without entering a terminal cell."""
    # A positive step reward and a high gamma make wandering worth more than any exit.
    return {"slip": 0.05, "gamma": 0.95, "step_reward": 0.5}


def rush_to_exit() -> Parameters:
    """Step into the nearest terminal cell immediately."""
    # A harsh -5 step cost makes the quickest ending (the cliff, -10) better than walking on.
    return {"slip": 0.3, "gamma": 0.9, "step_reward": -5.0}
