from fastapi.testclient import TestClient

from simucity.control import CONTROLLERS
from simucity.server import app


def test_controls(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as client:

        def change(action, **params):
            return client.post("/api/control", json=dict(action=action, **params))

        assert client.get("/api/state").status_code == 200
        assert change("pause").json()["paused"]
        for controller in CONTROLLERS:
            assert (
                change("controller", controller=controller).json()["controller"]
                == controller
            )
            assert change("step").is_success
        assert change("speed", speed=0).status_code == 422
        assert change("reset", seed=8).json()["metrics"]["seconds"] == 0
        assert change("close", entry="E2").json()["closed"] == ["E2"]
        assert change("dispatch", entry="E2").status_code == 409
        assert not change("open", entry="E2").json()["closed"]
        assert change("dispatch", entry="E2").status_code == 200
        assert change("step").json()["metrics"]["seconds"] == 1
