"""Single shared simulation. Run on the loopback interface with one worker."""

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .control import CONTROLLERS, LEARNED, checkpoint, load_policy
from .engine import City
from .network import ROUTES
from .roads import INTERNAL


class Session:
    def __init__(self):
        self.controller = "adaptive"
        self.policy = None
        self.speed = 1
        self.paused = False
        self.city = City(scenario="dhanmondi")
        for _ in range(65):
            self.step()

    def step(self):
        self.city.tick(self.controller, self.policy)

    async def run(self):
        while True:
            await asyncio.sleep(1 / self.speed)
            if not self.paused:
                self.step()

    def state(self):
        return dict(
            **self.city.snapshot(),
            controller=self.controller,
            speed=self.speed,
            paused=self.paused,
            local=[n for n in LEARNED if checkpoint(n).exists()],
        )


@asynccontextmanager
async def lifespan(app):
    session = Session()
    app.state.session = session
    task = asyncio.create_task(session.run())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        session.city.close()


app = FastAPI(title="SimuCity", lifespan=lifespan)


class Change(BaseModel):
    action: Literal[
        "pause",
        "resume",
        "step",
        "speed",
        "reset",
        "scenario",
        "controller",
        "demand",
        "close",
        "open",
        "dispatch",
    ]
    scenario: Literal["grid", "dhanmondi"] = "dhanmondi"
    entry: str = "W1"
    speed: Literal[1, 2, 4, 8] = 1
    demand: float = Field(default=1, ge=0.1, le=2)
    controller: str = "adaptive"
    seed: int = Field(default=7, ge=0, lt=2**31)


@app.get("/api/state")
async def state():
    return app.state.session.state()


@app.post("/api/control")
async def control(change: Change):
    session = app.state.session
    city = session.city
    entry = change.entry
    if entry not in ROUTES and not (
        entry in INTERNAL and change.action in ("close", "open")
    ):
        raise HTTPException(422, "Unknown road")
    if change.controller not in CONTROLLERS:
        raise HTTPException(422, "Unknown entry or controller")
    match change.action:
        case "pause" | "resume":
            session.paused = change.action == "pause"
        case "step":
            session.paused = True
            session.step()
        case "speed":
            session.speed = change.speed
        case "reset" | "scenario":
            city.close()
            session.city = City(
                change.seed,
                city.demand,
                change.scenario if change.action == "scenario" else city.scenario,
            )
        case "controller":
            try:
                local = (
                    change.controller in LEARNED
                    and checkpoint(change.controller).exists()
                )
                policy = load_policy(change.controller, "runs" if local else None)
            except Exception as exc:
                raise HTTPException(
                    409,
                    "Cannot load checkpoint. Check runs/ and research dependencies.",
                ) from exc
            session.controller = change.controller
            session.policy = policy
            if policy is not None:
                city.actions = policy(city.observation())
        case "demand":
            city.demand = change.demand
        case "close":
            city.closed.add(entry)
        case "open":
            city.closed.discard(entry)
        case "dispatch":
            if entry in city.closed:
                raise HTTPException(409, "Reopen the entrance before dispatching")
            city.enqueue(entry, "ambulance")
    return session.state()


dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="console")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
