"""DQN for Gymnasium's discrete LunarLander-v3 (bonus).

Usage (from bonus_env/, which holds the Python 3.12 environment):

    uv run python ../bonus_submission/dqn_lunarlander.py train --decay 12000 --tag base
    uv run python ../bonus_submission/dqn_lunarlander.py train --decay 24000 --tag slow
    uv run python ../bonus_submission/dqn_lunarlander.py evaluate --tags base slow

`train` writes checkpoints, the episode-return log, and an offline W&B run.
`evaluate` picks a configuration on validation seeds, scores it and a uniform-random
policy on separate held-out seeds, draws training-return.png, and records early.mp4 / late.mp4.
"""

import argparse
import json
import math
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from torch import nn

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
WANDB_DIR = HERE / "wandb_logs"

ENV_ID = "LunarLander-v3"
EPISODE_CAP = 450

# Starting configuration from the handout.
CONFIG = {
    "hidden": 128, "lr": 5e-4, "gamma": 0.99, "replay_capacity": 50_000, "batch_size": 64,
    "update_every": 4, "learning_starts": 128, "tau": 0.02,
    "eps_start": 1.0, "eps_end": 0.05, "eps_decay": 12_000,
    "total_steps": 60_000, "episode_cap": EPISODE_CAP,
    "train_seed": 0, "early_checkpoint_step": 12_000,
}
VALIDATION_SEEDS = list(range(1000, 1010))   # used only to choose between tuning runs
HELD_OUT_SEEDS = list(range(5000, 5020))     # used only for the final comparison and the clips
CLIP_SEED = HELD_OUT_SEEDS[0]


def make_env(render: bool = False) -> gym.Env:
    return gym.make(ENV_ID, max_episode_steps=EPISODE_CAP, render_mode="rgb_array" if render else None)


class QNetwork(nn.Module):
    def __init__(self, obs_dim: int, n_actions: int, hidden: int) -> None:
        super().__init__()
        self.net = nn.Sequential(nn.Linear(obs_dim, hidden), nn.ReLU(),
                                 nn.Linear(hidden, hidden), nn.ReLU(),
                                 nn.Linear(hidden, n_actions))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class ReplayBuffer:
    """Ring buffer of (state, action, reward, next_state, terminated) transitions.

    `terminated` is stored, not `terminated or truncated`: a time-limit cut-off does not
    make the state worthless, so those transitions still bootstrap from the next state.
    """

    def __init__(self, capacity: int, obs_dim: int, rng: np.random.Generator) -> None:
        self.capacity, self.rng = capacity, rng
        self.s = np.zeros((capacity, obs_dim), np.float32)
        self.a = np.zeros(capacity, np.int64)
        self.r = np.zeros(capacity, np.float32)
        self.s2 = np.zeros((capacity, obs_dim), np.float32)
        self.done = np.zeros(capacity, np.float32)
        self.index = 0
        self.size = 0

    def add(self, s, a, r, s2, terminated) -> None:
        i = self.index
        self.s[i], self.a[i], self.r[i], self.s2[i], self.done[i] = s, a, r, s2, float(terminated)
        self.index = (i + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size: int):
        idx = self.rng.integers(0, self.size, size=batch_size)
        return (torch.from_numpy(self.s[idx]), torch.from_numpy(self.a[idx]),
                torch.from_numpy(self.r[idx]), torch.from_numpy(self.s2[idx]),
                torch.from_numpy(self.done[idx]))


def epsilon_at(step: int, cfg: dict) -> float:
    return cfg["eps_end"] + (cfg["eps_start"] - cfg["eps_end"]) * math.exp(-step / cfg["eps_decay"])


@torch.no_grad()
def greedy_action(net: QNetwork, obs) -> int:
    return int(net(torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)).argmax(dim=1).item())


def train(args) -> None:
    import wandb

    cfg = {**CONFIG, "eps_decay": args.decay, "total_steps": args.steps}
    seed = cfg["train_seed"]
    np.random.seed(seed)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    RUNS.mkdir(exist_ok=True)
    WANDB_DIR.mkdir(exist_ok=True)

    env = make_env()
    obs_dim, n_actions = env.observation_space.shape[0], env.action_space.n
    online = QNetwork(obs_dim, n_actions, cfg["hidden"])
    target = QNetwork(obs_dim, n_actions, cfg["hidden"])
    target.load_state_dict(online.state_dict())
    optimizer = torch.optim.Adam(online.parameters(), lr=cfg["lr"])
    loss_fn = nn.SmoothL1Loss()  # Huber
    buffer = ReplayBuffer(cfg["replay_capacity"], obs_dim, rng)

    run = wandb.init(mode="offline", project="cmps402-lunarlander-dqn", name=f"dqn-{args.tag}",
                     config={**cfg, "tag": args.tag}, dir=str(WANDB_DIR),
                     settings=wandb.Settings(console="off", save_code=False, silent=True))

    returns: list[float] = []
    episode_steps: list[int] = []
    early_episode = None
    obs, _ = env.reset(seed=seed)
    ep_return, ep_len = 0.0, 0
    updates = 0
    last_loss = float("nan")

    for step in range(1, cfg["total_steps"] + 1):
        eps = epsilon_at(step - 1, cfg)
        action = int(rng.integers(n_actions)) if rng.random() < eps else greedy_action(online, obs)
        next_obs, reward, terminated, truncated, _ = env.step(action)
        buffer.add(obs, action, reward, next_obs, terminated)
        obs = next_obs
        ep_return += reward
        ep_len += 1

        if step % cfg["update_every"] == 0 and buffer.size >= cfg["learning_starts"]:
            s, a, r, s2, done = buffer.sample(cfg["batch_size"])
            with torch.no_grad():
                best_next = target(s2).max(dim=1).values
                y = r + cfg["gamma"] * (1.0 - done) * best_next   # no bootstrap on true termination
            q = online(s).gather(1, a.unsqueeze(1)).squeeze(1)
            loss = loss_fn(q, y)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            with torch.no_grad():                                  # soft target update
                for p_t, p_o in zip(target.parameters(), online.parameters()):
                    p_t.mul_(1 - cfg["tau"]).add_(cfg["tau"] * p_o)
            updates += 1
            last_loss = float(loss.item())

        if step == cfg["early_checkpoint_step"]:
            torch.save(online.state_dict(), RUNS / f"{args.tag}_early.pt")
            early_episode = len(returns)

        if terminated or truncated:
            returns.append(ep_return)
            episode_steps.append(step)
            wandb.log({"episode": len(returns), "episode_return": ep_return, "epsilon": eps,
                       "episode_length": ep_len, "global_step": step, "loss": last_loss}, step=step)
            if len(returns) % 25 == 0:
                print(f"[{args.tag}] step {step:6d} episode {len(returns):4d} "
                      f"mean(last 25) {np.mean(returns[-25:]):8.1f} eps {eps:.3f}", flush=True)
            obs, _ = env.reset()
            ep_return, ep_len = 0.0, 0

    torch.save(online.state_dict(), RUNS / f"{args.tag}_final.pt")
    (RUNS / f"{args.tag}_log.json").write_text(json.dumps({
        "config": cfg, "returns": returns, "episode_steps": episode_steps,
        "early_episode": early_episode, "updates": updates}))
    wandb.summary["updates"] = updates
    wandb.summary["episodes"] = len(returns)
    run.finish()
    print(f"[{args.tag}] done: {len(returns)} episodes, {updates} updates")


def load_policy(tag: str, which: str) -> QNetwork:
    cfg = json.loads((RUNS / f"{tag}_log.json").read_text())["config"]
    net = QNetwork(8, 4, cfg["hidden"])
    net.load_state_dict(torch.load(RUNS / f"{tag}_{which}.pt"))
    net.eval()
    return net


def run_policy(act, seeds, env=None, frames=None) -> list[float]:
    env = env or make_env()
    scores = []
    for seed in seeds:
        obs, _ = env.reset(seed=seed)
        total, done = 0.0, False
        while not done:
            obs, reward, terminated, truncated, _ = env.step(act(obs))
            total += reward
            done = terminated or truncated
            if frames is not None:
                frames.append(env.render())
        scores.append(total)
    return scores


def random_policy(seed: int):
    rng = np.random.default_rng(seed)
    return lambda _obs: int(rng.integers(4))


def record(net: QNetwork, path: Path) -> float:
    from moviepy import ImageSequenceClip

    env = make_env(render=True)
    frames: list = []
    score = run_policy(lambda o: greedy_action(net, o), [CLIP_SEED], env, frames)[0]
    ImageSequenceClip(frames, fps=30).write_videofile(str(path), logger=None)
    env.close()
    return score


def plot_returns(tag: str, out: Path, window: int = 20) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    log = json.loads((RUNS / f"{tag}_log.json").read_text())
    returns = np.array(log["returns"])
    smooth = np.convolve(returns, np.ones(window) / window, mode="valid")
    early = log["early_episode"]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(np.arange(1, len(returns) + 1), returns, color="#9bb7d4", lw=0.8, label="episode return")
    ax.plot(np.arange(window, len(returns) + 1), smooth, color="#1f4e79", lw=2,
            label=f"{window}-episode moving average")
    ax.axvline(early, color="#d9822b", ls="--", lw=1.5, label=f"early checkpoint (step {log['config']['early_checkpoint_step']:,})")
    ax.axvline(len(returns), color="#2c7a58", ls="--", lw=1.5, label=f"late checkpoint (step {log['config']['total_steps']:,})")
    ax.axhline(200, color="grey", ls=":", lw=1, label="solved (200)")
    ax.set_xlabel("training episode")
    ax.set_ylabel("undiscounted return")
    ax.set_title(f"LunarLander-v3 DQN training returns (epsilon decay {log['config']['eps_decay']:,} steps)")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def evaluate(args) -> None:
    import wandb

    WANDB_DIR.mkdir(exist_ok=True)
    validation = {}
    for tag in args.tags:
        net = load_policy(tag, "final")
        validation[tag] = float(np.mean(run_policy(lambda o: greedy_action(net, o), VALIDATION_SEEDS)))
        print(f"validation mean return [{tag}]: {validation[tag]:.1f}")
    chosen = max(validation, key=validation.get)
    print(f"chosen configuration: {chosen}")

    net = load_policy(chosen, "final")
    greedy = run_policy(lambda o: greedy_action(net, o), HELD_OUT_SEEDS)
    rand = run_policy(random_policy(0), HELD_OUT_SEEDS)
    landing_rate = float(np.mean([s >= 200 for s in greedy]))
    print(f"held-out greedy mean {np.mean(greedy):.1f} | random mean {np.mean(rand):.1f} | >=200: {landing_rate:.0%}")

    log = json.loads((RUNS / f"{chosen}_log.json").read_text())
    run = wandb.init(mode="offline", project="cmps402-lunarlander-dqn", name=f"evaluation-{chosen}",
                     config={**log["config"], "chosen_tag": chosen, "validation_seeds": VALIDATION_SEEDS,
                             "held_out_seeds": HELD_OUT_SEEDS, "clip_seed": CLIP_SEED},
                     dir=str(WANDB_DIR), settings=wandb.Settings(console="off", save_code=False, silent=True))
    for tag, score in validation.items():
        wandb.summary[f"validation_mean_return/{tag}"] = score
    wandb.summary["held_out_seeds"] = HELD_OUT_SEEDS
    wandb.summary["greedy_mean_return"] = float(np.mean(greedy))
    wandb.summary["random_mean_return"] = float(np.mean(rand))
    wandb.summary["greedy_returns"] = greedy
    wandb.summary["random_returns"] = rand
    wandb.summary["greedy_success_rate_200"] = landing_rate
    for i, seed in enumerate(HELD_OUT_SEEDS):
        wandb.log({"held_out_seed": seed, "greedy_return": greedy[i], "random_return": rand[i]}, step=i)

    plot_returns(chosen, HERE / "training-return.png")
    early = load_policy(chosen, "early")
    early_score = record(early, HERE / "early.mp4")
    late_score = record(net, HERE / "late.mp4")
    print(f"clip seed {CLIP_SEED}: early return {early_score:.1f}, late return {late_score:.1f}")
    wandb.summary["clip_early_return"] = early_score
    wandb.summary["clip_late_return"] = late_score
    run.finish()

    (HERE / "results.md").write_text(
        "# LunarLander DQN results\n\n"
        f"- Chosen configuration (best validation mean): `{chosen}` "
        f"(epsilon decay {log['config']['eps_decay']:,} steps)\n"
        + "".join(f"- Validation mean return, `{t}`: {v:.1f}\n" for t, v in validation.items()) +
        f"- Held-out seeds: {HELD_OUT_SEEDS[0]}-{HELD_OUT_SEEDS[-1]} ({len(HELD_OUT_SEEDS)} seeds)\n"
        f"- Greedy DQN mean return: {np.mean(greedy):.1f} (success >= 200 on {landing_rate:.0%})\n"
        f"- Uniform-random mean return: {np.mean(rand):.1f}\n"
        f"- Clips on seed {CLIP_SEED}: early (step {log['config']['early_checkpoint_step']:,}) "
        f"return {early_score:.1f}, late (step {log['config']['total_steps']:,}) return {late_score:.1f}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    t = sub.add_parser("train")
    t.add_argument("--decay", type=int, default=CONFIG["eps_decay"])
    t.add_argument("--steps", type=int, default=CONFIG["total_steps"])
    t.add_argument("--tag", default="base")
    t.set_defaults(func=train)
    e = sub.add_parser("evaluate")
    e.add_argument("--tags", nargs="+", default=["base"])
    e.set_defaults(func=evaluate)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
