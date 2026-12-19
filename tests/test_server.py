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
        assert change("close", entry="A_B").json()["closed"] == ["A_B"]
        assert change("dispatch", entry="A_B").status_code == 422
        assert change("close", entry="A_X").status_code == 422
        assert change("scenario", scenario="other").status_code == 422
        grid = change("scenario", scenario="grid").json()
        assert grid["scenario"] == "grid" and grid["closed"] == []
        assert grid["nodes"]["A"] == [100, 60]
        assert change("scenario", scenario="dhanmondi").json()["nodes"]["A"] != [
            100,
            60,
        ]
