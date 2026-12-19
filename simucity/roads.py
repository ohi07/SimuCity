"""Road geometry, terminal trips and closure-aware routing."""

import json
import math
from collections import deque
from functools import lru_cache
from pathlib import Path

from .network import AXIS, JUNCTIONS, POINTS, ROUTES

SCENARIOS = ("dhanmondi", "grid")
INTERNAL = tuple(e for e in AXIS if all(n in JUNCTIONS for n in e.split("_")))
ADJ = {n: tuple(e.split("_")[1] for e in AXIS if e.startswith(n + "_")) for n in POINTS}


@lru_cache
def geometry(scenario):
    if scenario == "grid":
        return POINTS, {e: [POINTS[n] for n in e.split("_")] for e in AXIS}
    if scenario != "dhanmondi":
        raise ValueError("Unknown network")
    data = json.loads(Path(__file__).with_name("dhanmondi.json").read_text())
    lon0, lat0 = data["lonlat"][data["ids"]["A"]]

    def project(lon, lat):
        return complex((lon - lon0) * math.cos(math.radians(lat0)), lat - lat0) * 111195

    raw = {k: project(*v) for k, v in data["lonlat"].items()}
    direction = raw[data["ids"]["B"]]
    rotated = {k: v * direction.conjugate() / abs(direction) for k, v in raw.items()}
    offset = complex(
        min(v.real for v in rotated.values()), min(v.imag for v in rotated.values())
    )
    coords = {
        k: (round((p - offset).real, 2), round((p - offset).imag, 2))
        for k, p in rotated.items()
    }
    points = {name: coords[i] for name, i in data["ids"].items()}
    shapes = {}
    for edge, spec in data["edges"].items():
        a, b = edge.split("_")
        shapes[edge] = [coords[i] for i in spec["nodes"]]
        shapes[b + "_" + a] = shapes[edge][::-1]
    return points, shapes


@lru_cache(maxsize=4096)
def route(start, destination, closed=frozenset()):
    """Shortest open path by link count. Never use a boundary as a shortcut."""
    queue = deque([(start, ())])
    visited = {start}
    while queue:
        node, path = queue.popleft()
        for nxt in ADJ[node]:
            edge = node + "_" + nxt
            if edge in closed or nxt in visited:
                continue
            if nxt == destination:
                return (*path, edge)
            if nxt in JUNCTIONS:
                visited.add(nxt)
                queue.append((nxt, (*path, edge)))
    return ()


def destinations(entry):
    first = ROUTES[entry][0]
    straight = ROUTES[entry][-1].split("_")[1]
    turns = [
        end
        for end in ROUTES
        if end != entry
        and len(route(entry, end)) >= 2
        and AXIS[route(entry, end)[1]] != AXIS[first]
        and len(route(entry, end)) <= 3
    ]
    return straight, turns
