"""C1's HTTP entry points (spec `service`): the scheduler POSTs `/run/...`, the API and the
dashboard GET results. Run: `make c1-service` (uvicorn on port 8001).

Plan approval is not here: `POST /plans/{id}/approve` belongs to the shared API (architecture §7).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from c1_curtailment.service import jobs
from c1_curtailment.service.store import iso
from helios_common import clock


class RunRequest(BaseModel):
    issue_time: datetime | None = None   # default: now on the service clock (HELIOS_CLOCK)


def create_app(get: Callable[[], jobs.Service] = jobs.service) -> FastAPI:
    app = FastAPI(title="HELIOS C1 curtailment", version="1")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "service": "c1", "clock": iso(clock.now())}

    def _run(name: str, req: RunRequest) -> dict[str, Any]:
        return jobs.JOBS[name](get(), req.issue_time)

    @app.post("/run/forecast")
    def run_forecast(req: RunRequest) -> dict[str, Any]:
        return _run("forecast_day_ahead", req)

    @app.post("/run/plan")
    def run_plan(req: RunRequest) -> dict[str, Any]:
        return _run("plan_day_ahead", req)

    @app.post("/run/replan")
    def run_replan(req: RunRequest) -> dict[str, Any]:
        return _run("replan_intraday", req)

    @app.get("/forecasts")
    def forecasts(target: str = "surplus", mode: str = "day_ahead",
                  issue_time: datetime | None = None) -> dict[str, Any]:
        """The latest (or given) forecast as `forecast.v1` (plant SYSTEM, MW)."""
        df = get().store.forecasts(target, mode, issue_time)
        if df.empty:
            raise HTTPException(404, "no forecast yet")
        slots = []
        for r in df.itertuples():
            s: dict[str, Any] = {"start": iso(r.ts), "p10": round(float(r.p10), 2),
                                 "p50": round(float(r.p50), 2), "p90": round(float(r.p90), 2)}
            if target == "surplus" and not pd.isna(r.curtail_prob):
                s["curtail_prob"] = round(float(r.curtail_prob), 3)
            slots.append(s)
        return {"v": 1, "plant_id": "SYSTEM", "target": target,
                "issued_at": iso(df["issue_time"].iloc[0]), "slot_minutes": 15,
                "model_version": str(df["model_version"].iloc[0]), "slots": slots}

    @app.get("/plans/latest")
    def latest_plan(day: str) -> dict[str, Any]:
        """The newest plan for a local day (YYYY-MM-DD), as `allocation_plan.v1`."""
        p = get().store.latest_plan(day)
        if p is None:
            raise HTTPException(404, f"no plan for {day}")
        return p

    @app.get("/plans/{plan_id}")
    def plan(plan_id: str) -> dict[str, Any]:
        p = get().store.plan(plan_id)
        if p is None:
            raise HTTPException(404, f"no plan {plan_id}")
        return p

    @app.get("/notices")
    def notices(plant_id: str | None = None) -> list[dict[str, Any]]:
        return get().store.notices(plant_id)

    return app


app = create_app()
