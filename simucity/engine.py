"""One simulation per process. The web service serializes access on its event loop."""

import random
from collections import deque

import libsumo as sumo
import numpy as np

from .network import AXIS, INCOMING, JUNCTIONS, ROUTES, TYPES, command
from .signals import Signal

INTERVAL = 5
RATES = {
    "W1": 0.46,
    "E1": 0.32,
    "W2": 0.28,
    "E2": 0.32,
    "N1": 0.26,
    "S1": 0.22,
    "N2": 0.28,
    "S2": 0.22,
}


class City:
    def __init__(self, seed=7, demand=1.0):
        self.seed = seed
        self.demand = demand
        self.random = random.Random(seed)
        self.t = self.arrived = self.requested = self.stopped_seconds = 0
        self.travel_seconds = self.ambulances_done = self.ambulance_seconds = 0
        self.collisions = self.peak_queue = self.backlog = 0
        self.closed = set()
        self.holding = {entry: deque() for entry in ROUTES}
        self.trips = {}
        self.history = deque(maxlen=121)
        self.signals = {j: Signal() for j in JUNCTIONS}
        self.priority = {}
        self.counts = {e: 0 for e in AXIS}
        self.queues = self.counts.copy()
        self.active = ()
        self.speed = 0
        self.queued = 0
        self.actions = [0] * 4
        self.running = False
        sumo.start(command(seed))
        self.running = True
        try:
            self.links = {
                j: [
                    AXIS[lane.rsplit("_", 1)[0]]
                    for lane in sumo.trafficlight.getControlledLanes(j)
                ]
                for j in JUNCTIONS
            }
            self.colors = {
                j: signal.state(self.links[j]) for j, signal in self.signals.items()
            }
        except Exception:
            self.close()
            raise

    def close(self):
        if self.running:
            sumo.close()
            self.running = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def enqueue(self, entry, kind):
        self.requested += 1
        uid = str(self.requested)
        self.trips[uid] = (self.t, kind)
        self.holding[entry].append(uid)

    def _spawn(self):
        for entry, rate in RATES.items():
            # Only exogenous arrivals consume this random stream.
            if self.random.random() < rate * self.demand:
                kind = self.random.choices(list(TYPES)[:4], (39, 10, 31, 20))[0]
                self.enqueue(entry, kind)
            if entry not in self.closed and self.holding[entry]:
                uid = self.holding[entry].popleft()
                sumo.vehicle.add(
                    uid,
                    entry,
                    typeID=self.trips[uid][1],
                    departLane="free",
                    departSpeed="max",
                )

    def _measure(self):
        for uid in sumo.simulation.getArrivedIDList():
            start, kind = self.trips.pop(uid)
            self.arrived += 1
            self.travel_seconds += self.t - start
            if kind == "ambulance":
                self.ambulances_done += 1
                self.ambulance_seconds += self.t - start
        self.active = sumo.vehicle.getIDList()
        self.backlog = len(self.trips) - len(self.active)
        self.priority = {}
        self.queues = dict.fromkeys(AXIS, 0)
        self.counts = dict.fromkeys(AXIS, 0)
        total_speed = 0
        self.queued = 0
        for uid in self.active:
            edge = sumo.vehicle.getRoadID(uid)
            speed = sumo.vehicle.getSpeed(uid)
            total_speed += speed
            self.queued += int(speed < 0.1)
            if edge not in AXIS:
                continue
            self.counts[edge] += 1
            self.queues[edge] += int(speed < 0.1)
            dest = edge.split("_")[1]
            if dest in self.signals and self.trips[uid][1] == "ambulance":
                self.priority.setdefault(dest, AXIS[edge])
        self.speed = total_speed * 3.6 / max(1, len(self.active))
        self.peak_queue = max(self.peak_queue, self.queued)
        self.stopped_seconds += self.queued + self.backlog
        self.collisions += len(sumo.simulation.getCollisions())
        self.history.append([self.t, self.queued, self.backlog])

    def observation(self):
        rows = []
        for j, signal in self.signals.items():
            row = []
            for axis in (0, 1):
                edges = [e for e in INCOMING[j] if AXIS[e] == axis]
                row.extend(
                    (
                        sum(self.queues[e] for e in edges) / 30,
                        sum(self.counts[e] for e in edges) / 50,
                        int(self.priority.get(j) == axis),
                    )
                )
            row.extend((signal.axis, signal.green / 40, signal.clearance / 4))
            rows.append(row)
        return np.clip(np.array(rows, dtype=np.float32), 0, 1)

    def _adaptive(self, j):
        signal = self.signals[j]
        pressure = [0.0, 0.0]
        for edge in INCOMING[j]:
            pressure[AXIS[edge]] += self.queues[edge] + 0.35 * self.counts[edge]
        pressure[signal.axis] += 2
        return int(pressure[1] > pressure[0])

    def tick(self, controller="adaptive", policy=None, actions=None):
        if actions is not None:
            self.actions = actions
        elif policy is not None and self.t % INTERVAL == 0:
            self.actions = policy(self.observation())
        self._spawn()
        for i, (j, signal) in enumerate(self.signals.items()):
            if controller == "fixed":
                desired = 1 - signal.axis if signal.green >= 24 else signal.axis
            elif controller == "adaptive":
                desired = self._adaptive(j)
            else:
                desired = int(self.actions[i])
            signal.request(desired, self.priority.get(j))
            self.colors[j] = signal.state(self.links[j])
            sumo.trafficlight.setRedYellowGreenState(j, self.colors[j])
        sumo.simulationStep()
        self.t += 1
        for signal in self.signals.values():
            signal.advance()
        self._measure()
        return -(self.queued + self.backlog) / 100

    def metrics(self):
        return {
            "seconds": self.t,
            "requested": self.requested,
            "active": len(self.active),
            "arrived": self.arrived,
            "backlog": self.backlog,
            "queued": self.queued,
            "peak_queue": self.peak_queue,
            "speed_kmh": round(self.speed, 2),
            "stopped_vehicle_s": self.stopped_seconds,
            "mean_delay_s": round(self.stopped_seconds / max(1, self.requested), 2),
            "mean_trip_s": round(self.travel_seconds / self.arrived, 2)
            if self.arrived
            else None,
            "emergency_arrivals": self.ambulances_done,
            "emergency_mean_s": round(self.ambulance_seconds / self.ambulances_done, 2)
            if self.ambulances_done
            else None,
            "collisions": self.collisions,
        }

    def snapshot(self):
        vehicles = []
        for uid in self.active:
            x, y = sumo.vehicle.getPosition(uid)
            vehicles.append(
                [
                    uid,
                    self.trips[uid][1],
                    round(x, 2),
                    round(240 - y, 2),
                    round(sumo.vehicle.getAngle(uid), 1),
                ]
            )
        phases = {}
        for j, state in self.colors.items():
            phases[j] = [
                "green" if "G" in colors else "yellow" if "y" in colors else "red"
                for axis in (0, 1)
                for colors in [[c for c, a in zip(state, self.links[j]) if a == axis]]
            ]
        return {
            "metrics": self.metrics(),
            "vehicles": vehicles,
            "history": list(self.history),
            "phases": phases,
            "priority": list(self.priority),
            "queues": self.queues,
            "closed": sorted(self.closed),
            "demand": self.demand,
            "seed": self.seed,
        }
