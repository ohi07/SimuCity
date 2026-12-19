"""Export the feed-forward parts of the three local controllers as NumPy arrays."""

import argparse
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import DQN, PPO

from .control import LEARNED, actor_network, checkpoint, load_policy, portable_policy


def export(name, directory, target):
    path = checkpoint(name, directory)
    if name == "multi":
        actor = actor_network()
        actor.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
    elif name == "dqn":
        actor = DQN.load(path, device="cpu").q_net.q_net
    else:
        policy = PPO.load(path, device="cpu").policy
        actor = torch.nn.Sequential(policy.mlp_extractor.policy_net, policy.action_net)
    layers = [layer for layer in actor.modules() if isinstance(layer, torch.nn.Linear)]
    params = [
        p.detach().cpu().numpy() for layer in layers for p in (layer.weight, layer.bias)
    ]
    np.savez_compressed(target, *params)
    reference = load_policy(name, directory)
    portable = portable_policy(name, target)
    rng = np.random.default_rng(7)
    for _ in range(1000):
        obs = rng.random((4, 9), dtype=np.float32)
        if portable(obs) != reference(obs):
            raise RuntimeError(f"{name} inference mismatch")
    print(f"Verified {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default="runs")
    parser.add_argument("--output", default="runs/export")
    args = parser.parse_args()
    Path(args.output).mkdir(exist_ok=True, parents=True)
    for kind in LEARNED:
        export(kind, args.directory, Path(args.output) / (kind + ".npz"))
