from itertools import pairwise

import libsumo as sumo
import pytest

from simucity.engine import City
from simucity.network import AXIS, ROUTES
from simucity.roads import INTERNAL, geometry, route
from simucity.signals import Signal


def test_dhanmondi_centerlines():
    points, shapes = geometry("dhanmondi")
    assert set(shapes) == set(AXIS)
    assert len(shapes["B_E1"]) > 4
    assert 255 < points["B"][0] - points["A"][0] < 265
    for edge, shape in shapes.items():
        start, end = edge.split("_")
        assert shape[0] == points[start] and shape[-1] == points[end]
        assert shape[::-1] == shapes[end + "_" + start]


def test_every_single_closure_has_a_connected_detour():
    for edge in INTERNAL:
        for start in ROUTES:
            for end in ROUTES:
                if start == end:
                    continue
                path = route(start, end, frozenset([edge]))
                assert path and edge not in path
                assert path[0].startswith(start + "_") and path[-1].endswith("_" + end)
                assert all(
                    a.split("_")[1] == b.split("_")[0] for a, b in pairwise(path)
                )


@pytest.mark.parametrize("scenario", ["grid", "dhanmondi"])
def test_detour_and_reopening(scenario):
    with City(demand=0, scenario=scenario) as city:
        city.closed.update(["A_B", "A_C"])
        city.enqueue("W1", "car", "E1")
        city.tick()
        assert city.backlog == 1 and not city.active
        city.closed.remove("A_C")
        city.tick()
        assert tuple(sumo.vehicle.getRoute("1")) == (
            "W1_A",
            "A_C",
            "C_D",
            "D_B",
            "B_E1",
        )
        assert city.turns == city.detours == 1
        city.closed.clear()
        city.enqueue("W1", "car", "E1")
        for _ in range(8):
            city.tick()
            if "2" in city.active:
                break
        assert tuple(sumo.vehicle.getRoute("2")) == tuple(ROUTES["W1"])
        for _ in range(220):
            city.tick()
            for j, state in city.colors.items():
                assert (
                    len({e for e, c in zip(city.approaches[j], state) if c != "r"}) <= 1
                )
            if city.arrived == 2:
                break
        assert city.arrived == 2
        assert city.collisions == 0


def test_ambulance_can_reselect_opposite_approach():
    signal = Signal(green=6)
    signal.request(1, priority=0, reselect=True)
    assert signal.clearance == 4
    for _ in range(4):
        signal.advance()
    assert signal.axis == 0 and signal.green == 0


def test_continuous_contact_is_one_episode():
    from types import SimpleNamespace

    a = SimpleNamespace(collider="1", victim="2", lane="A_B_0", type="collision")
    b = SimpleNamespace(collider="2", victim="1", lane="A_B_1", type="collision")
    with City(demand=0) as city:
        city._contacts([a], 0.5)
        city._contacts([a, b], 1)
        assert city.collisions == 1 and city.contact_records == 3
        city._contacts([], 1.5)
        city._contacts([b], 2)
        assert city.collisions == 2 and city.contact_records == 4
        assert [e["time"] for e in city.events] == [0.5, 2]
