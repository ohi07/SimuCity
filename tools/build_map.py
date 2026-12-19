"""Rebuild the local OSM street subset and SVG context from a trusted .osm extract."""

import json
import math
import sys
from pathlib import Path
from xml.etree import ElementTree as ET


def build(source):
    data_path = Path("simucity/dhanmondi.json")
    data = json.loads(data_path.read_text())
    root = ET.parse(source)
    ids = data["ids"]
    ways = {int(w.get("id")): w for w in root.findall("way")}
    for edge, record in data["edges"].items():
        a, b = edge.split("_")
        nd = [n.get("ref") for n in ways[record["way"]].findall("nd")]
        i, j = nd.index(ids[a]), nd.index(ids[b])
        record["nodes"] = nd[min(i, j) : max(i, j) + 1][:: 1 if i < j else -1]
    used = {i for w in data["edges"].values() for i in w["nodes"]}
    coords = {
        n.get("id"): [float(n.get("lon")), float(n.get("lat"))]
        for n in root.findall("node")
    }
    data["lonlat"] = {i: v for i, v in coords.items() if i in used}
    data_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    lon, lat = coords[ids["A"]]
    raw = {
        i: complex((x - lon) * math.cos(math.radians(lat)), y - lat) * 111195
        for i, (x, y) in coords.items()
    }
    east = raw[ids["B"]]
    rotated = {k: v * east.conjugate() / abs(east) for k, v in raw.items()}
    x0 = min(rotated[i].real for i in used)
    y0 = max(rotated[i].imag for i in used)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 640 480")
    ET.SubElement(svg, "desc").text = data["attribution"]
    ET.SubElement(svg, "rect", width="640", height="480", fill="#192b34")
    for wid, w in ways.items():
        tags = {t.get("k"): t.get("v") for t in w.findall("tag")}
        if "building" in tags:
            color = ["#2c404e", "#314754", "#2c4350", "#384c56"][wid % 4]
        elif tags.get("natural") == "water":
            color = "#13455e"
        elif tags.get("leisure") in ("park", "pitch", "garden", "playground"):
            color = "#20493f"
        elif tags.get("highway") and wid not in {
            e["way"] for e in data["edges"].values()
        }:
            color = "none"
        else:
            continue
        pts = [rotated[n.get("ref")] for n in w.findall("nd")]
        line = [(round(p.real - x0 + 20, 1), round(y0 - p.imag + 9, 1)) for p in pts]
        if not any(-30 < x < 670 and -30 < y < 510 for x, y in line):
            continue
        road = color == "none"
        ET.SubElement(
            svg,
            "polyline" if road else "polygon",
            points=" ".join(f"{x},{y}" for x, y in line),
            fill=color,
            stroke="#253945" if road else "#192b34",
            **{"stroke-width": "4" if road else "1.1"},
        )
    ET.ElementTree(svg).write("web/src/dhanmondi.svg", encoding="utf-8")


if __name__ == "__main__":
    build(sys.argv[1])
