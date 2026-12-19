from pathlib import Path

import numpy as np

BASELINES = ("fixed", "adaptive")
LEARNED = ("dqn", "ppo", "multi")
CONTROLLERS = BASELINES + LEARNED


def checkpoint(name, directory="runs"):
    if name not in LEARNED:
        raise ValueError("Unknown policy")
    return Path(directory) / (name + (".pt" if name == "multi" else ".zip"))


def decode(index):
    return [(int(index) >> i) & 1 for i in range(4)]


def local_views(obs):
    # Each agent sees its own state and the two adjacent junctions, in road order.
    return np.concatenate((obs, obs[[1, 0, 3, 2]], obs[[2, 3, 0, 1]]), axis=1)


def actor_network():
    from torch import nn

    return nn.Sequential(nn.Linear(27, 64), nn.Tanh(), nn.Linear(64, 2))


def load_policy(name, directory="runs"):
    if name in BASELINES:
        return None
    if directory is None and name in LEARNED:
        return portable_policy(
            name, Path(__file__).with_name("policies") / (name + ".npz")
        )
    path = checkpoint(name, directory)
    if not path.exists():
        raise FileNotFoundError(f"Train {name} first. Missing {path}")
    import torch

    torch.set_num_threads(1)
    if name == "multi":
        actor = actor_network()
        actor.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
        actor.eval()

        @torch.inference_mode()
        def choose(obs):
            return actor(torch.from_numpy(local_views(obs))).argmax(-1).tolist()

        return choose
    from stable_baselines3 import DQN, PPO

    model = (DQN if name == "dqn" else PPO).load(path, device="cpu")
    return lambda obs: decode(
        model.predict(obs.reshape(-1), deterministic=True)[0].item()
    )


def portable_policy(name, source):
    with np.load(source, allow_pickle=False) as data:
        arrays = [data[key] for key in data.files]
    layers = list(zip(arrays[::2], arrays[1::2]))

    def choose(obs):
        x = local_views(obs) if name == "multi" else obs.flatten()
        for i, (weight, bias) in enumerate(layers):
            x = x @ weight.T + bias
            if i < len(layers) - 1:
                x = np.maximum(x, 0) if name == "dqn" else np.tanh(x)
        return x.argmax(-1).tolist() if name == "multi" else decode(x.argmax())

    return choose
