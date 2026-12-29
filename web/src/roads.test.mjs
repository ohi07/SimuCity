import test from "node:test";
import assert from "node:assert/strict";
import { network, shortest, scenarioReport } from "./roads.mjs";
const coords = [
  [0, 0],
  [0, 0.001],
  [0.001, 0],
  [0, 0.5],
  [0.001, 0.001],
];
function way(nodes, tags = {}) {
  return {
    nodes,
    tags,
    geometry: nodes.map((n) => ({ lat: coords[n][0], lon: coords[n][1] })),
  };
}
test("road closures affect both directions and allow detours", () => {
  const g = network([way([0, 1]), way([0, 2, 1])], coords[0], 1000);
  assert.equal(shortest(g, 0, 1).distance, 111);
  for (const [a, b] of [
    [0, 1],
    [1, 0],
  ])
    assert.equal(shortest(g, a, b, "0-1").distance, 268);
});
test("respect bounds, access, reverse and implied one-way roads", () => {
  const g = network(
    [
      way([0, 1], { oneway: "-1" }),
      way([0, 2], { junction: "roundabout" }),
      way([2, 1], { access: "private" }),
      way([0, 3]),
    ],
    coords[0],
    1000,
  );
  assert.equal(g.points.size, 3);
  assert.equal(shortest(g, 2, 1), null);
  assert.equal(shortest(g, 0, 1), null);
  assert.equal(shortest(g, 1, 2).distance, 222);
  assert.equal(shortest(g, 1, 2, "0-2"), null);
});
import { requestFor } from "../api/area.js";
test("map service accepts only bounded areas or encoded searches", () => {
  const target = (s) => requestFor(new URLSearchParams(s))?.[0];
  assert.equal(target("width=500&lat=1"), undefined);
  assert.equal(target("width=5000&lat=1&lon=2"), undefined);
  assert.equal(target("width=500&lat=1);out;&lon=2"), undefined);
  assert.match(
    target("width=500&lat=1&lon=2"),
    /^https:\/\/overpass-api\.de\//,
  );
  assert.equal(
    target("q=test%26extra"),
    "https://photon.komoot.io/api/?limit=5&q=test%26extra",
  );
});

test("multiple closures can disconnect and reopen a route; report retains attribution", () => {
  const g = network([way([0, 1]), way([0, 2, 1])], coords[0], 1000);
  assert.equal(shortest(g, 0, 1, ["0-1", "0-2"]), null);
  assert.equal(shortest(g, 0, 1, ["0-2"]).distance, 111);
  const report = scenarioReport(g, coords[0], 1000, [0, 1], ["0-1", "0-2"]);
  assert.equal(report.baseline.distance, 111);
  assert.equal(report.alternative, null);
  assert.equal(report.additionalMeters, null);
  assert.equal(report.closures.length, 2);
  assert.match(report.attribution, /OpenStreetMap/);
  assert.equal(
    scenarioReport(g, coords[0], 1000, [0, 1], ["0-1"]).additionalMeters,
    157,
  );
});

test("disconnected roads and an isolated point have no route", () => {
  const g = network([way([0, 1]), way([2, 4])], coords[0], 1000);
  g.points.set(5, [0.002, 0.002]);

  assert.equal(shortest(g, 0, 1).distance, 111);
  assert.equal(shortest(g, 2, 4).distance, 111);
  for (const [a, b] of [
    [0, 2],
    [1, 4],
    [0, 5],
    [2, 5],
  ]) {
    assert.equal(shortest(g, a, b), null);
    assert.equal(shortest(g, b, a), null);
  }
});
