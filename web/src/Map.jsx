import React from "react";
import district from "./dhanmondi.svg";

const nodes = {
  A: [100, 60],
  B: [260, 60],
  C: [100, 180],
  D: [260, 180],
  W1: [0, 60],
  E1: [360, 60],
  W2: [0, 180],
  E2: [360, 180],
  N1: [100, 0],
  N2: [260, 0],
  S1: [100, 240],
  S2: [260, 240],
};
export const entries = Object.keys(nodes).filter((id) => id.length === 2);
export const palette = {
  car: "#71caff",
  bus: "#ffae4f",
  motorcycle: "#df9bff",
  rickshaw: "#5ee5a6",
  ambulance: "#ffffff",
};
const lengths = {
  car: 4.2,
  bus: 10.8,
  motorcycle: 2,
  rickshaw: 2.5,
  ambulance: 5,
};
const widths = {
  car: 2.2,
  bus: 2.8,
  motorcycle: 1.3,
  rickshaw: 1.8,
  ambulance: 2.4,
};
const lights = { green: "#42fca8", yellow: "#ffcb54", red: "#ff5568" };

function scenery() {
  const parts = [];
  let seed = 89;
  const rand = () =>
    (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  function box(x, y, width, height, fill, rx = 0.6) {
    parts.push(
      <rect key={parts.length} {...{ x, y, width, height, fill, rx }} />,
    );
  }
  function tree(x, y) {
    parts.push(
      <circle
        key={parts.length}
        cx={x}
        cy={y}
        r={1 + rand() * 1.3}
        fill={rand() < 0.5 ? "#26544c" : "#2a6256"}
      />,
    );
  }
  box(0, 0, 360, 240, "#192831");
  for (const [left, right] of [
    [-4, 89],
    [111, 249],
    [271, 364],
  ])
    for (const [top, bottom] of [
      [-6, 49],
      [71, 169],
      [191, 246],
    ])
      for (let x = left; x < right - 8; x += 30)
        for (let y = top; y < bottom - 6; y += 26) {
          const w = Math.min(27, right - x),
            h = Math.min(23, bottom - y);
          const park = rand() < 0.16;
          box(x, y, w, h, park ? "#1c403a" : "#21323e", 1.3);
          if (!park)
            for (let k = 0; k < 2; k++) {
              const X = x + 1.4 + k * w * 0.48,
                Y = y + 1 + rand() * 3,
                W = w * 0.43,
                H = (h - 5) * (0.74 + rand() * 0.26);
              box(X + 0.7, Y + 1, W, H, "#16262e");
              box(
                X,
                Y,
                W,
                H,
                ["#304453", "#374b56", "#2a404e", "#344451"][
                  Math.floor(rand() * 4)
                ],
              );
              box(X + 0.5, Y + 0.4, W - 1, 0.5, "#465966");
              box(X + 1, Y + 1, W * 0.45, H * 0.35, "#273944");
            }
          for (let i = 0; i < (park ? 13 : 4); i++)
            tree(
              x + rand() * w,
              park ? y + rand() * h : y + h - 1 + rand() * 2,
            );
        }
  box(145, 83, 70, 74, "#183f39", 5);
  for (let i = 0; i < 120; i++) tree(148 + rand() * 64, 86 + rand() * 68);
  parts.push(
    <path
      key="lake"
      d="M159 101 Q166 86 190 95 T197 116 Q216 141 192 147 T163 130 Q150 118 159 101Z"
      fill="#13455e"
      stroke="#316269"
      strokeWidth="2"
    />,
  );
  for (let i = 0; i < 23; i++)
    box(167 + rand() * 20, 103 + rand() * 32, rand() * 5, 0.45, "#205775");
  for (const [x, y, angle, len] of [
    [0, 60, 0, 360],
    [0, 180, 0, 360],
    [100, 0, 90, 240],
    [260, 0, 90, 240],
  ]) {
    parts.push(
      <g
        key={parts.length}
        transform={"translate(" + x + " " + y + ") rotate(" + angle + ")"}
      >
        <rect y="-9" width={len} height="18" fill="#475665" />
        <rect y="-7.5" width={len} height="15" fill="#0d1721" />
        <path d={"M0 0H" + len} stroke="#ab925d" strokeWidth=".45" />
        <path
          d={"M0 -3.6H" + len + "M0 3.6H" + len}
          stroke="#66747c"
          strokeWidth=".32"
          strokeDasharray="2.4 2"
        />
      </g>,
    );
  }
  return <g>{parts}</g>;
}
const base = scenery();
function Vehicle({ data, speed }) {
  const [, kind, x, y, angle] = data,
    l = lengths[kind],
    w = widths[kind];
  return (
    <g
      style={{
        transform: "translate(" + x + "px," + y + "px)",
        transition: speed ? "transform " + 1 / speed + "s linear" : "none",
      }}
    >
      <g transform={"rotate(" + (angle - 90) + ")"}>
        {kind === "ambulance" && <circle cx="-2.5" r="6" fill="#ff344477" />}
        <rect
          x={-l}
          y={-w / 2}
          width={l}
          height={w}
          rx=".45"
          fill={palette[kind]}
        />
        {l >= 4 && (
          <rect
            x="-1.4"
            y={-w * 0.4}
            width=".8"
            height={w * 0.8}
            fill="#183350"
          />
        )}
        {kind === "ambulance" && (
          <path d="M-3 -1V1 M-4 0H-2" stroke="#ff2448" strokeWidth=".7" />
        )}
      </g>
    </g>
  );
}
function roadLine(points, offset = 0) {
  return points
    .map(([x, y], i) => {
      const [a, b] = points[Math.max(0, i - 1)];
      const [u, v] = points[Math.min(points.length - 1, i + 1)];
      const scale = offset / (Math.hypot(u - a, v - b) || 1);
      return [x + (v - b) * scale, y - (u - a) * scale].join(",");
    })
    .join(" ");
}

function District({ s }) {
  return (
    <>
      <image href={district} x="-20" y="-9" width="640" height="480" />
      {[
        ...new Set(
          Object.keys(s.shapes).map((e) => e.split("_").sort().join("_")),
        ),
      ].map((edge) => {
        const shape = s.shapes[edge];
        const points = roadLine(shape);
        return (
          <g key={edge} strokeLinejoin="round" fill="none">
            <polyline points={points} stroke="#536271" strokeWidth="18" />
            <polyline points={points} stroke="#0c1620" strokeWidth="15" />
            <polyline points={points} stroke="#ad9559" strokeWidth=".65" />
            {[-3.6, 3.6].map((offset) => (
              <polyline
                key={offset}
                points={roadLine(shape, offset)}
                stroke="#718693"
                strokeWidth=".5"
                strokeDasharray="4 3"
              />
            ))}
          </g>
        );
      })}
      <g className="road-label">
        <text x="368" y="97">
          ROAD 11A
        </text>
        <text x="368" y="329">
          DHANMONDI 9A
        </text>
        <text x="128" y="97">
          ROAD 11A
        </text>
        <text x="128" y="329">
          DHANMONDI 9A
        </text>
      </g>
    </>
  );
}
function lamp(s, id, k) {
  const edge = s.serving[id];
  if (!edge) return "red";
  const [x, y] = s.nodes[id],
    [a, b] = s.nodes[edge.split("_")[0]];
  const side =
    Math.abs(a - x) > Math.abs(b - y) ? (a > x ? 0 : 2) : b > y ? 1 : 3;
  return side === k ? s.phases[id][k % 2] : "red";
}
export default function MapView({ s, heat }) {
  const nodes = s.nodes,
    real = s.scenario === "dhanmondi";
  return (
    <svg
      className="city"
      viewBox={real ? "-20 -9 640 480" : "0 0 360 240"}
      role="img"
      aria-label="Live traffic at intersections A to D"
    >
      {real ? <District s={s} /> : base}
      {Object.entries(s.queues).map(([edge, n]) => {
        const blocked = s.closed.includes(edge);
        if (!blocked && !heat) return null;
        return (
          <polyline
            key={edge}
            points={roadLine(s.shapes[edge], 3.6)}
            fill="none"
            strokeWidth="6.8"
            strokeDasharray={blocked ? "5 3" : undefined}
            stroke={
              blocked
                ? "#ff4058"
                : n === 0
                  ? "#3efc9b"
                  : n < 4
                    ? "#fcce59"
                    : "#ff524f"
            }
            opacity={blocked ? 0.9 : 0.48}
          />
        );
      })}
      {Object.entries(s.phases).map(([id]) => (
        <g key={id} transform={"translate(" + nodes[id] + ")"}>
          <rect x="-9" y="-9" width="18" height="18" fill="#101b25" />
          {[0, 1, 2, 3].map((k) => (
            <g key={k} transform={"rotate(" + 90 * k + ")"}>
              <path
                d="M9 7V-7"
                stroke="#71818c"
                strokeWidth="2"
                strokeDasharray=".7 .55"
              />
              <path d="M11 0V7" stroke="#bbc9d6" strokeWidth=".55" />
              <rect x="9" y="9" width="5" height="3" rx="1" fill="#091420" />
              <rect
                x="9.6"
                y="9.6"
                width="3.8"
                height="1.8"
                rx=".7"
                fill={lights[lamp(s, id, k)]}
              />
            </g>
          ))}
          <g transform={real ? "scale(1.5)" : undefined}>
            <rect
              x="-4"
              y="-4"
              width="8"
              height="8"
              rx="2"
              fill={s.priority.includes(id) ? "#d53855" : "#2b4051"}
            />
            <text y="1.8">{id}</text>
          </g>
        </g>
      ))}
      {entries.map((id) => {
        const [x, y] = nodes[id],
          closed = s.closed.includes(id);
        return (
          <g key={id}>
            <g
              transform={
                "translate(" +
                (real
                  ? x + { N: 21, S: 21, E: 0, W: 0 }[id[0]]
                  : x === 0
                    ? 7
                    : x === 360
                      ? 353
                      : x + 17) +
                " " +
                (real
                  ? y + { N: 4, S: -5, E: id === "E1" ? -21 : 21, W: 18 }[id[0]]
                  : y === 0
                    ? 6
                    : y === 240
                      ? 234
                      : y + 15) +
                ")"
              }
            >
              <g transform={real ? "scale(1.6)" : undefined}>
                <rect
                  x="-6"
                  y="-4"
                  width="12"
                  height="8"
                  rx="1.5"
                  fill={closed ? "#ca3344" : "#11212d"}
                />
                <text y="1.7">{id}</text>
              </g>
            </g>
            {closed && (
              <g
                transform={
                  "translate(" +
                  x +
                  " " +
                  y +
                  ") rotate(" +
                  { W: 0, E: 180, N: 90, S: 270 }[id[0]] +
                  ")"
                }
              >
                <rect x="1" y="-7" width="2" height="7" fill="#ff5268" />
                <path
                  d="M2 -7V0"
                  stroke="white"
                  strokeWidth="2"
                  strokeDasharray="1 1"
                />
              </g>
            )}
          </g>
        );
      })}
      {s.vehicles.map((data) => (
        <Vehicle key={data[0]} data={data} speed={s.paused ? 0 : s.speed} />
      ))}
    </svg>
  );
}
