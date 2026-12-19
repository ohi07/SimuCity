import numpy as np

from simucity.control import decode, local_views
from simucity.engine import City
from simucity.signals import Signal


def test_clearance_and_minimum():
    s = Signal()
    states = []
    for _ in range(13):
        s.request(1)
        states.append(s.state([0, 1]))
        s.advance()
    assert states == ["Gr"] * 8 + ["yr"] * 3 + ["rr", "rG"]
    s = Signal(green=4)
    s.request(0, priority=1)
    assert s.clearance == 4


def test_incident_and_conservation():
    with City(demand=0) as city:
        city.closed.add("N1")
        city.enqueue("N1", "ambulance")
        for _ in range(6):
            city.tick()
        assert city.backlog == 1 and not city.active
        city.closed.clear()
        city.tick()
        assert city.priority == {"A": 1}
        city.tick()
        assert "y" in city.colors["A"]
        for _ in range(90):
            city.tick()
        assert city.ambulances_done == city.arrived == 1
        assert city.snapshot()["metrics"]["emergency_mean_s"] > 6


def test_paired_demand_and_metrics():
    totals = []
    for name in ("fixed", "adaptive"):
        with City(seed=31) as city:
            for _ in range(150):
                city.tick(name)
                assert city.requested == city.arrived + len(city.active) + city.backlog
                assert all(
                    not (a == b == "green")
                    for a, b in city.snapshot()["phases"].values()
                )
            totals.append(city.requested)
            assert city.arrived > 0
            assert city.peak_queue > 0
            assert city.observation().shape == (4, 9)
    assert totals[0] == totals[1]


def test_action_encoding_and_neighbors():
    assert decode(5) == [1, 0, 1, 0]
    x = np.arange(36).reshape(4, 9)
    assert local_views(x)[2].tolist() == [*x[2], *x[3], *x[0]]
