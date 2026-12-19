# SimuCity

A local traffic-control simulator for experimenting with mixed traffic on a Dhaka-inspired street grid. SUMO moves the vehicles, Python controls four intersections, and React displays the same simulation used by the headless experiments.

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

1. Select **Rush hour** and **4×**. Enable **Heatmap** to see the stopped count for each direction of travel.
2. Close **N1**. New requests wait outside the network. Vehicles already submitted to SUMO continue. Reopening releases the held queue at up to one vehicle per second.
3. Dispatch an ambulance at **W1**. The next junction on its approach requests priority, then the downstream junction takes over. A red junction badge identifies the active request.
4. Pause and advance one second at a time. **Export snapshot** saves cumulative and current metrics in CSV. Use the headless comparison below for matched trials.

## Traffic model

- The 360 m × 240 m network has two lanes per direction, left-hand traffic and eight straight-through routes. Vehicle requests are drawn independently at each entrance each second. The default probabilities are in [engine.py](simucity/engine.py).
- Cars account for 39% of requests, buses 10%, motorcycles 31% and rickshaws 20%. These are scenario assumptions. Rickshaws use a bicycle class with custom width and speed. A 0.4 m sublane grid allows lateral movement and different vehicle alignments.
- Fixed timing alternates 24 seconds of green per axis. Adaptive control scores each axis by its stopped count plus 0.35 times its total vehicle count, with a two-point preference for the current green.
- Every controller uses a common signal transition with eight seconds minimum green, three seconds yellow and one second all red. At 40 seconds the signal requests a switch unless emergency priority overrides it. Priority can lower minimum green to four seconds. It cannot interrupt clearance.
- Closures operate at inbound roads. There are no internal detours, turning vehicles, pedestrians or bus stops. The layout, traffic mix and demand are synthetic. The simulation has not been calibrated against field observations in Dhaka.

## Compare controllers

Install the research dependencies in the same environment. The first command selects the CPU build of PyTorch on Linux.

```bash
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install -e ".[research,test]"
python -m pytest -q
python -m simucity.research compare --controllers fixed adaptive dqn ppo multi --bundled --seeds 41 42 43 --seconds 300 --incidents
```

The command writes `runs/comparison.csv`. Each controller starts with an empty network and the same seeded requests. N1 closes at 75 seconds, an ambulance is requested at W1 at 150 seconds and N1 reopens at 225 seconds. Omit `--incidents` for uninterrupted traffic. Use `--directory` to keep experiments separate.

### Five-minute incident trial

Each row averages three evaluation seeds. The final two columns are totals. [Raw results for all 15 runs](experiments/incident.csv)

| Controller | Delay per request (s) | Trips completed | Peak stopped | Ambulances arrived | Collision records |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed time | 21.26 | 505.3 | 79.3 | 3/3 | 0 |
| Adaptive rules | 14.13 | 542.3 | 40.0 | 3/3 | 0 |
| DQN | 42.19 | 403.7 | 170.3 | 3/3 | 0 |
| PPO | 37.98 | 423.3 | 143.3 | 3/3 | 0 |
| Multi-agent actor-critic | 47.50 | 389.3 | 187.7 | 2/3 | 2 |

Adaptive rules had the lowest delay. The learned policies received a short training run with one training seed and no incidents. These results describe the bundled checkpoints only. One multi-agent ambulance was still in transit at the cutoff. SUMO reported two collision records in the multi-agent run for seed 43 and also issued warnings during training. Collision handling is set to warn and teleportation is disabled. Treat these runs as exploratory, especially for safety comparisons.

Delay is cumulative stopped vehicle-seconds divided by all requests, including unfinished trips. Each second counts vehicles below 0.1 m/s plus pending entries. Peak stopped counts only vehicles on the road. Trip time includes entrance waiting and is averaged over completed trips only. Speed is an instantaneous mean. Empty emergency times mean no ambulance completed its trip.

## Train and export

```bash
for agent in dqn ppo multi
do
  python -m simucity.research train "$agent" --steps 4096 --seconds 300 --seed 7
done
python -m simucity.research compare --controllers fixed adaptive dqn ppo multi --seconds 300 --incidents
python -m simucity.export
```

Training produces local checkpoints in `runs/`. The dashboard prefers these files when you select a controller and labels them **local**. Only load trusted checkpoints. The export command writes inference weights to `runs/export/` and checks 1,000 observations per model against PyTorch. The bundled files in `simucity/policies/` were produced with PyTorch 2.16.0 CPU, Stable-Baselines3 2.9.2, Gymnasium 1.4.0, NumPy 2.3.5 and SUMO 1.29.0.

Each Gymnasium step spans five seconds. Each junction contributes nine normalized values covering queues, vehicle counts and emergency flags on both axes, plus current axis, green age and clearance. The team reward subtracts 0.01 per stopped or pending vehicle per second. DQN and PPO choose a four-bit action with one bit per junction in A–D order. Zero requests east–west green and one requests north–south. The multi-agent model uses a shared actor with each junction's own observations and those of its two neighbors. A central critic sees all four junctions during training. The dashboard evaluates each policy deterministically.
