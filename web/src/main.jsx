import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  MapPinned,
  Gauge,
  CarFront,
  Clock3,
  Play,
  Pause,
  RotateCcw,
  StepForward,
  SlidersHorizontal,
  Ambulance,
  Construction,
  Layers,
  Download,
  CheckCheck,
  Radio,
  Route,
} from "lucide-react";
import MapView, { entries, palette } from "./Map";
import "./style.css";

const policies = {
  fixed: "Fixed time",
  adaptive: "Adaptive rules",
  dqn: "DQN",
  ppo: "PPO",
  multi: "Multi-agent A2C",
};
const names = { W: "West", E: "East", N: "North", S: "South" };
function clock(t) {
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, t % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}
function Chart({ history }) {
  const max = Math.max(10, ...history.flatMap((p) => p.slice(1)));
  const path = (k) =>
    history
      .map(
        (p, i) =>
          (i ? "L" : "M") +
          (121 - history.length + i) * 4 +
          " " +
          (78 - (72 * p[k]) / max),
      )
      .join(" ");
  return (
    <div className="chart">
      <div className="row spread">
        <b>Queue history</b>
        <small>Last 120 s</small>
      </div>
      <svg
        viewBox="0 0 480 84"
        preserveAspectRatio="none"
        aria-label="Stopped vehicles and entrance backlog"
      >
        {[6, 42, 78].map((y) => (
          <path
            key={y}
            d={"M0 " + y + "H480"}
            stroke="#30404c"
            strokeDasharray="5 5"
          />
        ))}
        {[1, 2].map((k) => (
          <path
            key={k}
            d={path(k)}
            fill="none"
            stroke={k === 1 ? "#48ddbc" : "#ffb654"}
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      <div className="row spread">
        <small>
          <i style={{ background: "#48ddbc" }} />
          Stopped &nbsp; {history.at(-1)?.[1] || 0}
        </small>
        <small>
          <i style={{ background: "#ffb654" }} />
          Waiting to enter &nbsp; {history.at(-1)?.[2] || 0}
        </small>
      </div>
    </div>
  );
}
function download(s) {
  const data = {
    scenario: s.scenario,
    seed: s.seed,
    controller: s.controller,
    demand: s.demand,
    ...s.metrics,
  };
  const csv = [Object.keys(data), Object.values(data)]
    .map((row) => row.join(","))
    .join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "simucity-" + s.metrics.seconds + "s.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function App() {
  const [s, set] = useState(null),
    [heat, toggle] = useState(false),
    [entry, select] = useState("W1");
  const [error, fail] = useState(""),
    [notice, tell] = useState("");
  const queue = useRef(Promise.resolve()),
    timer = useRef(),
    pending = useRef(0);
  async function update(change) {
    try {
      const r = await fetch(
        change ? "/api/control" : "/api/state",
        change
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(change),
            }
          : { cache: "no-store" },
      );
      const next = await r.json();
      if (!r.ok) {
        fail(String(next.detail));
        return;
      }
      set((prev) =>
        !change && prev && JSON.stringify(prev) === JSON.stringify(next)
          ? prev
          : next,
      );
      fail((prev) => (change || prev.startsWith("Connection") ? "" : prev));
      if (change) {
        clearTimeout(timer.current);
        tell(
          change.action === "dispatch"
            ? "Ambulance queued at " + change.entry
            : "",
        );
        timer.current = setTimeout(() => tell(""), 3500);
      }
    } catch {
      fail("Connection lost. Retrying…");
    }
  }
  function send(action, params = {}) {
    pending.current++;
    queue.current = queue.current
      .then(() => update(action ? { action, ...params } : null))
      .finally(() => pending.current--);
  }
  useEffect(() => {
    send();
    const poll = setInterval(() => {
      if (!pending.current) send();
    }, 120);
    return () => {
      clearInterval(poll);
      clearTimeout(timer.current);
    };
  }, []);
  if (!s) return <main>{error || "Starting SUMO…"}</main>;
  const m = s.metrics,
    closed = s.closed.includes(entry);
  const counts = {};
  for (const [, type] of s.vehicles) counts[type] = (counts[type] || 0) + 1;
  return (
    <>
      <header>
        <div className="row brand">
          <span className="mark">
            <Route size={23} />
          </span>
          SimuCity
        </div>
        <div className="row">
          <span className={"status " + (s.paused ? "paused" : "")}>
            <i />
            {s.paused ? "Paused" : "Running"}
          </span>
          <div className="time">{clock(m.seconds)}</div>
        </div>
      </header>
      <main>
        <div className="heading row spread">
          <div>
            <h1>Traffic simulator</h1>
            <small className="row">
              <MapPinned size={15} />
              {s.scenario === "grid"
                ? "Synthetic grid"
                : "Dhanmondi, Dhaka"}{" "}
              &nbsp; / &nbsp; 4 intersections &nbsp; / &nbsp; Seed {s.seed}
            </small>
          </div>
          <div className="row player">
            <button
              title="Reset simulation to zero"
              aria-label="Reset"
              onClick={() => send("reset", { seed: s.seed })}
            >
              <RotateCcw />
            </button>
            <button
              aria-label="Advance one second"
              title="Advance one second and pause"
              onClick={() => send("step")}
            >
              <StepForward />
            </button>
            <button
              className="primary"
              onClick={() => send(s.paused ? "resume" : "pause")}
            >
              {s.paused ? <Play /> : <Pause />}
              {s.paused ? "Resume" : "Pause"}
            </button>
            <div className="row segment">
              {[1, 2, 4, 8].map((speed) => (
                <button
                  key={speed}
                  className={s.speed === speed ? "on" : ""}
                  onClick={() => send("speed", { speed })}
                >
                  {speed}×
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="stats">
          {[
            [CarFront, "On the road", m.active, "vehicles"],
            [Gauge, "Mean speed", m.speed_kmh.toFixed(1), "km/h"],
            [Clock3, "Mean delay", m.mean_delay_s.toFixed(1), "s / trip"],
            [CheckCheck, "Completed trips", m.arrived, "trips"],
          ].map(([Icon, label, value, unit]) => (
            <article key={label}>
              <small className="row">
                <Icon />
                {label}
              </small>
              <strong>{value}</strong> <small>{unit}</small>
            </article>
          ))}
        </div>
        {error && <div role="alert">{error}</div>}
        <div className="layout">
          <section className="map">
            <div className="row spread bar">
              <h2>
                <Radio />
                Road network
              </h2>
              <button
                className={heat ? "on" : ""}
                aria-pressed={heat}
                onClick={() => toggle(!heat)}
              >
                <Layers />
                Heatmap
              </button>
            </div>
            <MapView key={s.scenario} s={s} heat={heat} />
            {s.scenario === "dhanmondi" && (
              <div className="credit">
                <span>Road 11A · Dhanmondi 9A</span>
                <a
                  href="https://www.openstreetmap.org/copyright"
                  target="_blank"
                  rel="noreferrer"
                >
                  © OpenStreetMap contributors
                </a>
              </div>
            )}
            {heat && (
              <div className="heat">
                <span>Stopped per road</span>
                <span>0</span>
                <span>1–3</span>
                <span>4+</span>
              </div>
            )}
            <div className="legend row">
              {Object.entries(palette).map(([kind, color]) => (
                <span key={kind}>
                  <i style={{ background: color }} />
                  {kind === "motorcycle" ? "Moto" : kind}{" "}
                  <b>{counts[kind] || 0}</b>
                </span>
              ))}
            </div>
          </section>
          <aside>
            <section className="panel">
              <h2>
                <SlidersHorizontal />
                Simulation controls
              </h2>
              <label>
                Signal controller
                <select
                  value={s.controller}
                  onChange={(e) =>
                    send("controller", { controller: e.target.value })
                  }
                >
                  {Object.entries(policies).map(([key, title]) => (
                    <option key={key} value={key}>
                      {title}
                      {s.local.includes(key) ? " · local" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Network · resets simulation
                <select
                  value={s.scenario}
                  onChange={(e) =>
                    send("scenario", { scenario: e.target.value, seed: s.seed })
                  }
                >
                  <option value="dhanmondi">Dhanmondi · Dhaka</option>
                  <option value="grid">Synthetic grid</option>
                </select>
              </label>
              <label>
                Traffic demand
                <select
                  value={s.demand}
                  onChange={(e) => send("demand", { demand: +e.target.value })}
                >
                  {[0.5, 1, 1.4, 1.8].map((value, i) => (
                    <option key={value} value={value}>
                      {["Light", "Normal", "Busy", "Rush hour"][i]} · {value}×
                    </option>
                  ))}
                </select>
              </label>
              <hr />
              <h2>
                <Construction />
                Road events
              </h2>
              <label>
                Road or entrance
                <select value={entry} onChange={(e) => select(e.target.value)}>
                  <optgroup label="Entrances">
                    {entries.map((id) => (
                      <option key={id} value={id}>
                        {id} · {names[id[0]]} entrance {id[1]}
                        {s.closed.includes(id) ? " · closed" : ""}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Internal roads">
                    {s.internal.map((id) => (
                      <option key={id} value={id}>
                        {id.replace("_", " → ")}
                        {s.closed.includes(id) ? " · closed" : ""}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
              <button
                className="wide"
                onClick={() => send(closed ? "open" : "close", { entry })}
              >
                <Construction />
                {closed ? "Reopen" : "Close"}{" "}
                {entry.includes("_")
                  ? entry.replace("_", " → ")
                  : "entrance " + entry}
              </button>
              <button
                className="wide ambulance"
                disabled={closed || entry.includes("_")}
                onClick={() => send("dispatch", { entry })}
              >
                <Ambulance />
                Dispatch ambulance
              </button>
              {entry.includes("_") && (
                <div className="note">
                  New trips detour. Existing trips can finish. Select an
                  entrance to dispatch.
                </div>
              )}
              <div className="note" role="status">
                {notice ||
                  (s.priority.length
                    ? "Priority at " + s.priority.join(", ")
                    : s.closed.length
                      ? "Closed · " +
                        s.closed.map((id) => id.replace("_", "→")).join(", ")
                      : "All roads open")}
              </div>
            </section>
            <section className="panel">
              <Chart history={s.history} />
            </section>
          </aside>
        </div>
        <section className="foot row spread">
          <small className="row">
            <Activity /> Turning trips &nbsp;{m.turning_trips} &nbsp; / &nbsp;
            Detours &nbsp;{m.detours} &nbsp; / &nbsp; Peak queue &nbsp;
            {m.peak_queue} &nbsp; / &nbsp; Collision episodes &nbsp;{m.collisions}{" "}
            &nbsp; / &nbsp; Ambulances arrived &nbsp;{m.emergency_arrivals}
          </small>
          <button onClick={() => download(s)}>
            <Download />
            Export snapshot
          </button>
        </section>
        {s.events.length > 0 && (
          <details className="events">
            <summary>Recent collision episodes ({s.events.length})</summary>
            {s.events.map((e, i) => (
              <p key={i}>
                {e.time} s · {e.kind} · Lane {e.lane} · Vehicles{" "}
                {e.vehicles.join(" and ")}
              </p>
            ))}
          </details>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
