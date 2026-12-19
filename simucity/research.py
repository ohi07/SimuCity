"""Gymnasium environment, policy training and paired evaluation."""

import argparse
import csv
import random
from pathlib import Path
from typing import ClassVar

import gymnasium as gym
import numpy as np

from .control import (
    BASELINES,
    CONTROLLERS,
    LEARNED,
    actor_network,
    checkpoint,
    decode,
    load_policy,
    local_views,
)
from .engine import INTERVAL, City
from .roads import SCENARIOS


class SignalEnv(gym.Env):
    """Four binary requests packed into one discrete action for DQN and PPO."""

    metadata: ClassVar[dict] = {"render_modes": []}

    def __init__(self, seconds=600, demand=1.0, scenario="dhanmondi"):
        self.scenario = scenario
        super().__init__()
        self.seconds = seconds
        self.demand = demand
        self.action_space = gym.spaces.Discrete(16)
        self.observation_space = gym.spaces.Box(0, 1, (36,), dtype=np.float32)
        self.city = None

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.close()
        episode_seed = int(self.np_random.integers(1, 2**30))
        self.city = City(episode_seed, self.demand, self.scenario)
        return self.city.observation().flatten(), {"seed": episode_seed}

    def step(self, action):
        if not self.action_space.contains(action):
            raise ValueError("Action must be a bit mask in [0, 15]")
        requests = decode(action)
        reward = 0.0
        for _ in range(INTERVAL):
            reward += self.city.tick("external", actions=requests)
            if self.city.t >= self.seconds:
                break
        return (
            self.city.observation().flatten(),
            reward,
            False,
            self.city.t >= self.seconds,
            self.city.metrics(),
        )

    def close(self):
        if self.city is not None:
            self.city.close()
            self.city = None


def train_multi(env, steps, seed, target):
    """Shared actors with a centralized value function and team advantage."""
    import torch
    from torch import nn
    from torch.distributions import Categorical

    actor = actor_network()
    critic = nn.Sequential(nn.Linear(36, 64), nn.Tanh(), nn.Linear(64, 1))
    params = list(actor.parameters()) + list(critic.parameters())
    optimizer = torch.optim.Adam(params, lr=0.001)
    obs, _ = env.reset(seed=seed)
    for start in range(0, steps, 64):
        batch = []
        for _ in range(min(64, steps - start)):
            dist = Categorical(
                logits=actor(torch.from_numpy(local_views(obs.reshape(4, 9))))
            )
            requests = dist.sample()
            value = critic(torch.from_numpy(obs)).squeeze()
            action = sum(bit << i for i, bit in enumerate(requests.tolist()))
            obs, reward, _, end, _ = env.step(action)
            with torch.no_grad():
                next_value = critic(torch.from_numpy(obs)).squeeze()
            batch.append(
                (
                    dist.log_prob(requests).sum(),
                    dist.entropy().mean(),
                    value,
                    reward,
                    next_value,
                    end,
                )
            )
            if end:
                obs, _ = env.reset()
        advantage = 0.0
        losses = []
        for logp, entropy, value, reward, following, end in reversed(batch):
            delta = reward + 0.98 * following - value.detach()
            advantage = delta + 0.98 * 0.95 * advantage * (not end)
            target_value = advantage + value.detach()
            losses.append(
                -logp * advantage
                + 0.5 * (value - target_value).square()
                - 0.02 * entropy
            )
        optimizer.zero_grad()
        torch.stack(losses).mean().backward()
        nn.utils.clip_grad_norm_(params, 0.5)
        optimizer.step()
    torch.save(actor.state_dict(), target)


def train(args):
    import torch
    from stable_baselines3 import DQN, PPO

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    target = checkpoint(args.agent, args.directory)
    with SignalEnv(args.seconds, args.demand, args.scenario) as env:
        if args.agent == "multi":
            train_multi(env, args.steps, args.seed, target)
        else:
            common = {
                "policy": "MlpPolicy",
                "env": env,
                "seed": args.seed,
                "device": "cpu",
                "gamma": 0.98,
                "verbose": 0,
            }
            if args.agent == "dqn":
                model = DQN(
                    **common,
                    buffer_size=50000,
                    learning_starts=64,
                    target_update_interval=500,
                    train_freq=4,
                )
            else:
                model = PPO(**common, n_steps=128, batch_size=32, n_epochs=5)
            model.learn(total_timesteps=args.steps)
            model.save(target)
    print(f"Saved {target}")


def compare(args):
    policies = {
        name: load_policy(name, None if args.bundled else args.directory)
        for name in args.controllers
    }
    rows = []
    for seed in args.seeds:
        for name, policy in policies.items():
            with City(seed, args.demand, args.scenario) as city:
                for second in range(args.seconds):
                    if args.incidents:
                        if second == args.seconds // 4:
                            city.closed.add("A_B")
                        if second == args.seconds // 2:
                            city.enqueue("W1", "ambulance")
                        if second == 3 * args.seconds // 4:
                            city.closed.discard("A_B")
                    city.tick(name, policy)
                row = dict(
                    controller=name,
                    scenario=args.scenario,
                    seed=seed,
                    demand=args.demand,
                    incidents=args.incidents,
                    **city.metrics(),
                )
                rows.append(row)
                print(
                    name,
                    seed,
                    row["arrived"],
                    "arrived,",
                    row["mean_delay_s"],
                    "s delay",
                )
    target = Path(args.directory) / "comparison.csv"
    with target.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, func in (("train", train), ("compare", compare)):
        sub = commands.add_parser(name)
        sub.set_defaults(run=func)
        sub.add_argument("--scenario", choices=SCENARIOS, default="dhanmondi")
        sub.add_argument("--seconds", type=int, default=600)
        sub.add_argument("--demand", type=float, default=1.0)
        sub.add_argument("--directory", default="runs")
        if name == "train":
            sub.add_argument("agent", choices=LEARNED)
            sub.add_argument("--steps", type=int, default=20000)
            sub.add_argument("--seed", type=int, default=7)
        else:
            sub.add_argument(
                "--controllers", nargs="+", choices=CONTROLLERS, default=BASELINES
            )
            sub.add_argument("--seeds", nargs="+", type=int, default=[41, 42, 43])
            sub.add_argument("--incidents", action="store_true")
            sub.add_argument(
                "--bundled", action="store_true", help="Use shipped NumPy policies"
            )
    args = parser.parse_args()
    seeds = getattr(args, "seeds", [getattr(args, "seed", 0)])
    if (
        args.seconds < 5
        or not 0.1 <= args.demand <= 2
        or getattr(args, "steps", 1) < 1
        or any(not 0 <= n < 2**31 for n in seeds)
    ):
        parser.error(
            "Use seconds >= 5, demand 0.1–2, positive steps and nonnegative 31-bit seeds"
        )
    Path(args.directory).mkdir(exist_ok=True, parents=True)
    args.run(args)


if __name__ == "__main__":
    main()
