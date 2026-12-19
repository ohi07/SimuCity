# SimuCity

A local traffic-control simulator for experimenting with mixed traffic on a four-junction OpenStreetMap extract of Dhanmondi, Dhaka, or a synthetic grid. SUMO moves the vehicles, Python controls four intersections, and React displays the same simulation used by the headless experiments.

![SimuCity showing a live four-junction network and traffic controls](docs/dashboard.png)

## Run the dashboard

Use Python 3.12 and Node.js 22.12+ or 24. The tested environment was Linux x86-64. On Windows, use Ubuntu in WSL2 for the same setup. Run these commands in a Bash shell.

```bash
git clone https://github.com/ohi07/SimuCity.git
cd SimuCity
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
npm --prefix web ci
npm --prefix web run build
python -m simucity.server
```

Open [localhost:8000](http://127.0.0.1:8000). The Python dependencies include SUMO, libsumo and netconvert. Keep the virtual environment active so that netconvert is on PATH. The bundled NumPy policies run on CPU without PyTorch. For frontend development, run `npm --prefix web run dev` in another terminal while the server is running.

The dashboard opens after 65 simulated seconds of adaptive control. Pause, choose a controller, then reset to start at second zero. Reset preserves the selected controller, demand and playback settings. All tabs share one simulation. Keep the server on loopback and use a single worker.

### Try an incident

1. Select **Dhanmondi · Dhaka**. Switching networks resets the clock and clears incidents. Enable the heatmap to see stopped vehicles in each direction.
2. Under **Road or entrance**, close **A → B**. New trips from W1 toward E1 take A → C → D → B. The red stripes show the closed direction. B → A stays open.
3. Select W1 and dispatch an ambulance. Watch for a red junction badge on its approach. Priority requests can change the next green, but the ambulance must still clear queues.
4. Reopen A → B. Pause and step forward one second at a time. Export a CSV snapshot or inspect the last ten collision episodes below the map when present.

### Street data and assumptions

The [road coordinates](simucity/dhanmondi.json) and [background map](web/src/dhanmondi.svg) are derived from [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The source extract covers [this bounding box](https://api.openstreetmap.org/api/0.6/map?bbox=90.367,23.745,90.378,23.753). Run `python tools/build_map.py path/to/map.osm` from the project root to regenerate both files from a compatible local XML extract. The selected node and way IDs are recorded in the JSON. Future map edits may change them.

The display rotates Road 11A onto the horizontal axis. Direction labels refer to the display. The simulated network follows five selected OSM ways, including sections of Road 11A, Dhanmondi 9A and Road 12A. E1 and E2 are separate cut points on the same curved road. Other side streets and buildings provide visual context only. The synthetic grid is selectable for comparison. Lane counts, permitted movements, signals and demand are experimental assumptions. There is no field calibration or pedestrian traffic.

### Traffic and signal model

- Two lanes per direction use left-hand traffic and 0.4 m sublanes. Cars, buses, motorcycles and bicycle-class rickshaws account for 39%, 10%, 31% and 20% of requests respectively. Each entrance's per-second probability is its rate in [engine.py](simucity/engine.py) multiplied by 0.5 and the demand setting.
- A quarter of regular requests sample a destination requiring a turn at the first junction. The rest request a straight trip. Routing minimizes the number of open links and preserves the requested exit. A closure affects trips awaiting admission. Vehicles already assigned to SUMO keep their routes. If no route remains, the head of that entrance's queue waits until one is available. The dashboard counts turning and detoured trips when submitted to SUMO.
- Fixed timing requests a change of axis after 24 seconds of green. Adaptive control sums stopped vehicles plus 0.35 times vehicle count for each axis and gives the current axis a two-point preference.
- One approach receives green at a time. Within the selected axis, emergency requests come first, followed by occupied approaches and then the least recently served approach. This common rule applies to all five controllers.
- Normal minimum green is eight seconds. Priority can shorten it to four seconds. A change requires three seconds yellow and at least one second all-red. The all-red interval extends while a vehicle or its tail still occupies the junction. After 40 seconds the controller must change axis unless priority intervenes.
- SUMO advances twice per simulated second and checks junction collisions. Teleportation is disabled and collisions issue warnings. One continuous contact between a pair of vehicles counts as one episode. The CSV retains the half-second contact records separately.

## Compare controllers

Install the research dependencies in the same environment. The first command selects the CPU build of PyTorch on Linux.

```bash
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[research,test]"
python -m pytest -q
python -m simucity.research compare --controllers fixed adaptive dqn ppo multi --bundled --seeds 41 42 43 --seconds 300 --incidents
```

The command writes `runs/comparison.csv`. Each controller starts with an empty Dhanmondi network and the same seeded requests. A → B closes at 75 seconds, an ambulance is requested at W1 at 150 seconds and the road reopens at 225 seconds. Add `--scenario grid` to use the synthetic layout. Omit `--incidents` for uninterrupted traffic. Use `--directory` to separate experiments.

### Dhanmondi incident trial

The first three numeric columns are means across seeds 41, 42 and 43. The final two columns are totals. [All 15 runs](experiments/dhanmondi.csv)

| Controller | Delay per request (s) | Completed trips | Peak stopped | Ambulances arrived | Collision episodes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed time | 43.53 | 187.3 | 98.3 | 2/3 | 0 |
| Adaptive rules | 42.43 | 176.0 | 103.7 | 2/3 | 1 |
| DQN | 56.51 | 152.0 | 138.3 | 2/3 | 1 |
| PPO | 51.38 | 160.3 | 119.3 | 2/3 | 0 |
| Multi-agent actor-critic | 56.96 | 157.0 | 139.7 | 1/3 | 1 |

Adaptive rules had the lowest mean delay and fixed timing completed the most trips. The multi-agent run for seed 42 produced 164 consecutive contact records for one pair, indicating a prolonged overlap. The three learned models used one training seed without incidents. These small trials do not establish controller superiority or safety. The [v0.1 trial](experiments/incident.csv) used different geometry, demand, timing and incident rules, so the numbers cannot be compared directly.

Delay is cumulative stopped vehicle-seconds divided by all requests, including unfinished trips. Each second counts vehicles below 0.1 m/s plus pending entries. Peak stopped counts only vehicles on the road. Trip time includes entrance waiting and is averaged over completed trips only. Speed is an instantaneous mean. Empty emergency times mean no ambulance completed its trip.

## Train and export

```bash
for agent in dqn ppo multi
do
  python -m simucity.research train "$agent" --steps 6144 --seconds 180 --seed 7
done
python -m simucity.research compare --controllers fixed adaptive dqn ppo multi --seconds 300 --incidents
python -m simucity.export
```

Training produces local checkpoints in `runs/`. The dashboard prefers these files when you select a controller and labels them **local**. Only load trusted checkpoints. The export command writes inference weights to `runs/export/` and checks 1,000 observations per model against PyTorch. The bundled files in `simucity/policies/` were produced with PyTorch 2.16.0 CPU, Stable-Baselines3 2.9.2, Gymnasium 1.4.0, NumPy 2.3.5 and SUMO 1.29.0.

Each Gymnasium step spans five seconds. Each junction contributes nine normalized values covering queues, vehicle counts and emergency flags on both axes, plus current axis, green age and clearance. The team reward subtracts 0.01 per stopped or pending vehicle per second and five points per raw collision record. DQN and PPO choose a four-bit action with one bit per junction in A–D order. Zero requests east–west green and one requests north–south. The multi-agent model uses a shared actor with each junction's own observations and those of its two neighbors. A central critic sees all four junctions during training. The dashboard evaluates each policy deterministically.
