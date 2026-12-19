"""Generate a left-hand network shared by the dashboard and headless trials."""

import itertools
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

JUNCTIONS = ("A", "B", "C", "D")
POINTS = {
    "A": (100, 180),
    "B": (260, 180),
    "C": (100, 60),
    "D": (260, 60),
    "W1": (0, 180),
    "W2": (0, 60),
    "E1": (360, 180),
    "E2": (360, 60),
    "N1": (100, 240),
    "N2": (260, 240),
    "S1": (100, 0),
    "S2": (260, 0),
}
CORRIDORS = [
    ("W1", "A", "B", "E1"),
    ("W2", "C", "D", "E2"),
    ("N1", "A", "C", "S1"),
    ("N2", "B", "D", "S2"),
]
PATHS = {path[0]: path for line in CORRIDORS for path in (line, line[::-1])}
ROUTES = {k: [a + "_" + b for a, b in itertools.pairwise(p)] for k, p in PATHS.items()}
AXIS = {edge: int(k[0] in "NS") for k, route in ROUTES.items() for edge in route}
INCOMING = {j: [e for e in AXIS if e.endswith("_" + j)] for j in JUNCTIONS}
# SUMO class, length, width, maximum speed, gap, lateral alignment, acceleration
TYPES = {
    "car": ("passenger", 4.2, 1.8, 13.9, 1.6, "center", 2.6),
    "bus": ("bus", 10.8, 2.5, 11.1, 2.0, "left", 1.5),
    "motorcycle": ("motorcycle", 2.0, 0.75, 14.5, 0.8, "compact", 3.2),
    "rickshaw": ("bicycle", 2.5, 1.2, 5.0, 1.0, "left", 1.2),
    "ambulance": ("emergency", 5.0, 2.0, 16.6, 1.1, "right", 3.5),
}


@lru_cache(maxsize=2)
def network(scenario="grid"):
    from .roads import geometry

    points, shapes = geometry(scenario)
    binary = shutil.which("netconvert")
    if not binary:
        raise RuntimeError(
            "Activate the environment containing eclipse-sumo to run netconvert."
        )
    folder = tempfile.TemporaryDirectory(prefix="simucity-")
    root = Path(folder.name)
    nodes, edges, links, routes = (
        ET.Element(t) for t in ("nodes", "edges", "connections", "routes")
    )
    for name, (x, y) in points.items():
        ET.SubElement(
            nodes,
            "node",
            id=name,
            x=str(x),
            y=str(y),
            type="traffic_light" if name in JUNCTIONS else "priority",
        )
    for kind, (cls, length, width, speed, gap, align, accel) in TYPES.items():
        ET.SubElement(
            routes,
            "vType",
            id=kind,
            length=str(length),
            width=str(width),
            maxSpeed=str(speed),
            minGap=str(gap),
            accel=str(accel),
            vClass=cls,
            sigma="0.4",
            tau="1.5",
            latAlignment=align,
            minGapLat="0.45",
            lcSublane="1.0",
            speedDev="0.12",
            lcPushy="0",
            lcAssertive="0.7",
            lcSpeedGain="0.3",
        )
    for key, route in ROUTES.items():
        ET.SubElement(routes, "route", id=key, edges=" ".join(route))
        for edge in route:
            a, b = edge.split("_")
            ET.SubElement(
                edges,
                "edge",
                {"from": a, "to": b},
                id=edge,
                numLanes="2",
                speed="16.67",
                width="3.6",
                shape=" ".join(f"{x},{y}" for x, y in shapes[edge]),
            )
        for a, b in itertools.pairwise(route):
            for lane in ("0", "1"):
                ET.SubElement(
                    links,
                    "connection",
                    {"from": a, "to": b},
                    fromLane=lane,
                    toLane=lane,
                )
    # In left-hand traffic the curb lane turns left. The median lane turns right.
    for incoming, in_axis in AXIS.items():
        a, j = incoming.split("_")
        if j not in JUNCTIONS:
            continue
        for outgoing, out_axis in AXIS.items():
            if not outgoing.startswith(j + "_") or in_axis == out_axis:
                continue
            b = outgoing.split("_")[1]
            x, y = POINTS[j]
            cross = (x - POINTS[a][0]) * (POINTS[b][1] - y) - (y - POINTS[a][1]) * (
                POINTS[b][0] - x
            )
            lane = "0" if cross > 0 else "1"
            ET.SubElement(
                links,
                "connection",
                {"from": incoming, "to": outgoing},
                fromLane=lane,
                toLane=lane,
            )
    for doc in (nodes, edges, links, routes):
        ET.ElementTree(doc).write(root / (doc.tag + ".xml"))
    subprocess.run(
        [
            binary,
            "-n",
            "nodes.xml",
            "-e",
            "edges.xml",
            "-x",
            "connections.xml",
            "--lefthand",
            "--no-turnarounds",
            "--offset.disable-normalization",
            "-o",
            "city.net.xml",
        ],
        cwd=root,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return folder


def command(seed, scenario="grid"):
    root = Path(network(scenario).name)
    return [
        "sumo",
        "-n",
        str(root / "city.net.xml"),
        "-r",
        str(root / "routes.xml"),
        "--seed",
        str(seed),
        "--lateral-resolution",
        "0.4",
        "--no-step-log",
        "--collision.check-junctions",
        "--step-length",
        "0.5",
        "--time-to-teleport",
        "-1",
        "--collision.action",
        "warn",
        "--duration-log.disable",
    ]
