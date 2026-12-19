"""One simulation per process. The web service serializes access on its event loop."""

import random
from collections import deque

import libsumo as sumo
import numpy as np

from .network import AXIS, INCOMING, JUNCTIONS, ROUTES, TYPES, command
from .roads import INTERNAL, destinations, geometry, route
from .signals import Signal

OPTIONS = {entry: destinations(entry) for entry in ROUTES}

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
    def __init__(self, seed=7, demand=1.0, scenario="grid"):
        self.scenario = scenario
        self.height = max(y for x, y in geometry(scenario)[0].values())
        points, shapes = geometry(scenario)
        self.map_nodes = {
            k: (x, round(self.height - y, 2)) for k, (x, y) in points.items()
        }
        self.shapes = {
            e: [(x, round(self.height - y, 2)) for x, y in shape]
            for e, shape in shapes.items()
        }
        self.targets = {}
        self.registered = set()
        self.turns = self.detours = 0
        self.events = deque(maxlen=10)
        self.contact_records = 0
        self.contact_pairs = set()
        self.turn_random = random.Random(seed + 912)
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
        self.serving = {j: None for j in JUNCTIONS}
        self.last = {e: -1 for e in AXIS}
        self.emergency = {}
        self.busy = set()
        self.priority = {}
        self.counts = {e: 0 for e in AXIS}
        self.queues = self.counts.copy()
        self.active = ()
        self.speed = 0
        self.queued = 0
        self.actions = [0] * 4
        self.running = False
        sumo.start(command(seed, scenario))
        self.running = True
        try:
            self.links = {
                j: [
                    AXIS[lane.rsplit("_", 1)[0]]
                    for lane in sumo.trafficlight.getControlledLanes(j)
                ]
                for j in JUNCTIONS
            }
            self.approaches = {
                j: [
                    lane.rsplit("_", 1)[0]
                    for lane in sumo.trafficlight.getControlledLanes(j)
                ]
                for j in JUNCTIONS
            }
            self.outgoing = {
                e: e.split("_")[0] for e in AXIS if e.split("_")[0] in JUNCTIONS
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

    def enqueue(self, entry, kind, destination=None):
        if (
            entry not in ROUTES
            or kind not in TYPES
            or (
                destination is not None
                and (destination not in ROUTES or destination == entry)
            )
        ):
            raise ValueError("Invalid trip")
        self.requested += 1
        uid = str(self.requested)
        self.targets[uid] = destination or OPTIONS[entry][0]
        self.trips[uid] = (self.t, kind)
        self.holding[entry].append(uid)

    def _spawn(self):
        for entry, rate in RATES.items():
            # Only exogenous arrivals consume this random stream.
            if self.random.random() < rate * 0.50 * self.demand:
                kind = self.random.choices(list(TYPES)[:4], (39, 10, 31, 20))[0]
                straight, turns = OPTIONS[entry]
                destination = (
                    self.turn_random.choice(turns)
                    if self.turn_random.random() < 0.25
                    else straight
                )
                self.enqueue(entry, kind, destination)
            if entry not in self.closed and self.holding[entry]:
                uid = self.holding[entry][0]
                target = self.targets[uid]
                path = route(
                    entry, target, frozenset(self.closed.intersection(INTERNAL))
                )
                if not path:
                    continue
                self.holding[entry].popleft()
                self.targets.pop(uid)
                self.detours += int(path != route(entry, target))
                self.turns += int(any(AXIS[e] != AXIS[path[0]] for e in path))
                rid = ".".join(path)
                if rid not in self.registered:
                    sumo.route.add(rid, list(path))
                    self.registered.add(rid)
                sumo.vehicle.add(
                    uid,
                    rid,
                    typeID=self.trips[uid][1],
                    departLane="best",
                    departSpeed="desired",
                )

    def _contacts(self, records, time):
        # SUMO may return a pair on every half-second step of a continuous contact.
        current = set()
        for collision in records:
            self.contact_records += 1
            pair = tuple(sorted((collision.collider, collision.victim)))
            new = pair not in self.contact_pairs and pair not in current
            current.add(pair)
            if new:
                self.collisions += 1
                self.events.append(
                    {
                        "time": time,
                        "lane": collision.lane,
                        "kind": collision.type,
                        "vehicles": pair,
                    }
                )
        self.contact_pairs = current

    def _events(self):
        self._contacts(sumo.simulation.getCollisions(), sumo.simulation.getTime())
        for uid in sumo.simulation.getArrivedIDList():
            start, kind = self.trips.pop(uid)
            self.arrived += 1
            self.travel_seconds += self.t - start
            if kind == "ambulance":
                self.ambulances_done += 1
                self.ambulance_seconds += self.t - start

    def _measure(self):
        self.active = sumo.vehicle.getIDList()
        self.backlog = len(self.trips) - len(self.active)
        self.busy = set()
        self.emergency = {}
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
            if edge.startswith(":"):
                self.busy.add(edge[1])
            if edge not in AXIS:
                continue
            if (
                edge in self.outgoing
                and sumo.vehicle.getLanePosition(uid) < TYPES[self.trips[uid][1]][1]
            ):
                self.busy.add(self.outgoing[edge])
            self.counts[edge] += 1
            self.queues[edge] += int(speed < 0.1)
            dest = edge.split("_")[1]
            if dest in self.signals and self.trips[uid][1] == "ambulance":
                self.priority.setdefault(dest, AXIS[edge])
                self.emergency.setdefault(dest, edge)
        self.speed = total_speed * 3.6 / max(1, len(self.active))
        self.peak_queue = max(self.peak_queue, self.queued)
        self.stopped_seconds += self.queued + self.backlog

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
            reselect = j in self.emergency and self.emergency[j] != self.serving[j]
            signal.request(desired, self.priority.get(j), reselect)
            if signal.green == 0 and not signal.clearance:
                candidates = [e for e in INCOMING[j] if AXIS[e] == signal.axis]
                self.serving[j] = min(
                    candidates,
                    key=lambda e: (
                        e != self.emergency.get(j),
                        not self.counts[e],
                        self.last[e],
                        -self.counts[e],
                    ),
                )
                self.last[self.serving[j]] = self.t
            self.colors[j] = "".join(
                c if e == self.serving[j] else "r"
                for e, c in zip(self.approaches[j], signal.state(self.links[j]))
            )
            sumo.trafficlight.setRedYellowGreenState(j, self.colors[j])
        self.t += 1
        previous = self.contact_records
        for _ in range(2):
            sumo.simulationStep()
            self._events()
        self._measure()
        for j, signal in self.signals.items():
            if signal.clearance != 1 or j not in self.busy:
                signal.advance()
        return -(self.queued + self.backlog) / 100 - 5 * (
            self.contact_records - previous
        )

    def metrics(self):
        return {
            "seconds": self.t,
            "turning_trips": self.turns,
            "detours": self.detours,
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
            "contact_records": self.contact_records,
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
                    round(self.height - y, 2),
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
            "scenario": self.scenario,
            "events": list(self.events),
            "vehicles": vehicles,
            "nodes": self.map_nodes,
            "shapes": self.shapes,
            "serving": self.serving,
            "internal": INTERNAL,
            "history": list(self.history),
            "phases": phases,
            "priority": list(self.priority),
            "queues": self.queues,
            "closed": sorted(self.closed),
            "demand": self.demand,
            "seed": self.seed,
        }
