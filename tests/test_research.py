from stable_baselines3.common.env_checker import check_env

from simucity.research import SignalEnv


def test_environment():
    with SignalEnv(seconds=12) as env:
        check_env(env)
        env.reset(seed=12)
        for i in range(3):
            obs, reward, terminated, truncated, info = env.step(i)
            assert env.observation_space.contains(obs)
            assert reward <= 0 and not terminated
            assert truncated == (i == 2)
        assert info["seconds"] == 12
