import libsumo as sumo

from simucity.network import JUNCTIONS, ROUTES, TYPES, command


def test_left_hand_network():
    sumo.start(command(8))
    try:
        assert set(sumo.trafficlight.getIDList()) == set(JUNCTIONS)
        assert set(ROUTES) <= set(sumo.route.getIDList())
        assert set(TYPES) <= set(sumo.vehicletype.getIDList())
        sumo.vehicle.add("v", "W1", typeID="rickshaw", departLane="free")
        sumo.simulationStep()
        assert sumo.vehicle.getPosition("v")[1] > 180
    finally:
        sumo.close()
