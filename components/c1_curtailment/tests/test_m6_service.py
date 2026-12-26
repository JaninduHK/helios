"""C1-5 (M6): the jobs write valid, single results, replan only big moves, see no future data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from test_m2_forecast import POINTS, TIMING, _perturb_future, synthetic_slot_table

from c1_curtailment.service import api, jobs, runner
from c1_curtailment.service.store import Store
from helios_common.config import repo_root

DAY = pd.Timestamp("2026-05-01")
ISSUE = pd.Timestamp("2026-04-30T18:00", tz="Asia/Colombo").tz_convert("UTC")
NOON = pd.Timestamp("2026-05-01T11:00", tz="Asia/Colombo").tz_convert("UTC")


def schema(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads(
        (repo_root() / "shared/schemas" / f"{name}.v1.json").read_text()))


def slot_table() -> pd.DataFrame:
    st = synthetic_slot_table(days=40)
    st["solar_mw"] = st["solar_cf"] * st["capacity_mw"]
    st["rooftop_addback_mw"] = 0.0
    return st


def plants() -> pd.DataFrame:
    p = pd.DataFrame({"plant_id": [f"P{i:04d}" for i in range(1, 7)],
                      "capacity_kw": [5000, 3000, 2000, 800, 500, 300],
                      "tariff_lkr_per_kwh": [12, 15, 20, 25, 25, 30],
                      "weather_point": list(POINTS) * 3, "type": "ground"})
    p["cap_mw"] = p["capacity_kw"] / 1000
    return p


EXP: dict[str, Any] = {
    "forecasters": {t: {"day_ahead": ["hist_avg"], "intraday": ["smart_persistence"]}
                    for t in ("solar", "demand")},
    "quantiles": [0.1, 0.5, 0.9], "weather_features": True, "seed": 1,
    "data": {"start": "2026-04-01", "calib_days": 10},
    "calibration": {"groups": {"day_ahead": ["hour_local"], "intraday": ["hour_local"]},
                    "split_by": {"demand": "day_group"}, "min_n": 5, "window_days": 10,
                    "aci_gamma": 0.1},
    "surplus": {"models": {m: {"solar": "hist_avg" if m == "day_ahead" else "smart_persistence",
                               "demand": "hist_avg" if m == "day_ahead" else "smart_persistence"}
                           for m in ("day_ahead", "intraday")},
                "must_run": {"method": "fixed", "value_mw": 1000.0}, "n_scenarios": 100}}
C1: dict[str, Any] = {
    "split": {"start": "2026-04-01", "calib_days": 10},
    "timing": {**TIMING, "intraday_max_lead_slots": 8},
    "surplus": {"risk_level": 0.9, "margin_mw": 100, "correlation": "estimate",
                "slot_ar1": "estimate"},
    "allocation": {"method": "lp_fair_scenario", "delta": 0.1, "delta_mode": "relative",
                   "r_max": 1.0}}


def service(tmp_path: Path, st: pd.DataFrame | None = None, min_change: float = 5,
            ) -> jobs.Service:
    return jobs.build(slot_table() if st is None else st, plants(), EXP, C1,
                      {"scenario_paths": 50, "replan": {"min_change_pct": min_change}},
                      Store(f"sqlite:///{tmp_path / 'c1.db'}"))


def test_day_ahead_jobs_write_one_valid_plan_even_when_run_twice(tmp_path: Path) -> None:
    s = service(tmp_path)
    for _ in range(2):
        f = jobs.forecast_day_ahead(s, ISSUE)
        p = jobs.plan_day_ahead(s, ISSUE)
    assert f["slots_with_cut"] > 0 and p["plan_id"] == "pl-20260501-da"
    assert s.store.count("curtailment_plans") == 1
    assert s.store.count("forecasts") == 3 * 96            # solar, demand, surplus; one issue
    msg = s.store.latest_plan(str(DAY.date()))
    assert msg is not None
    assert not list(schema("allocation_plan").iter_errors(msg))
    assert s.store.count("allocations") == len(msg["slots"]) * len(plants())
    notes = s.store.notices()
    assert notes and not [e for n in notes for e in schema("notice").iter_errors(n)]
    lim = np.array([[v["limit_pct"] for v in sl["limits"]] for sl in msg["slots"]])
    assert ((0 <= lim) & (lim <= 100)).all() and (lim < 100).any()


def test_replan_changes_only_slots_whose_cut_moves_more_than_the_threshold(
        tmp_path: Path) -> None:
    s = service(tmp_path, min_change=1000)            # nothing moves this much
    jobs.plan_day_ahead(s, ISSUE)
    r = jobs.replan_intraday(s, NOON)
    assert all(p["plan_id"] is None for p in r["plans"])
    s.min_change = -1                                  # every slot counts
    for _ in range(2):                                 # idempotent
        r = jobs.replan_intraday(s, NOON)
    got = [p for p in r["plans"] if p["plan_id"]]
    assert got and got[0]["supersedes"] == "pl-20260501-da"
    plans = s.store.plans("2026-05-01").set_index("plan_id")["status"]
    assert plans.to_dict() == {"pl-20260501-da": "superseded", "pl-20260501-id-1100": "draft"}
    old, new = s.store.plan("pl-20260501-da"), s.store.plan("pl-20260501-id-1100")
    assert old is not None and new is not None and not list(schema("allocation_plan")
                                                             .iter_errors(new))
    before = {x["start"]: x for x in old["slots"] if x["start"] < "2026-05-01T05:30:00Z"}
    after = {x["start"]: x for x in new["slots"] if x["start"] < "2026-05-01T05:30:00Z"}
    assert before == after                             # slots before the issue are not touched


def test_service_forecast_does_not_change_when_the_future_changes(tmp_path: Path) -> None:
    a = service(tmp_path / "a").engine.run(ISSUE, "day_ahead")
    b = service(tmp_path / "b", st=_perturb_future(slot_table(), ISSUE)).engine.run(
        ISSUE, "day_ahead")
    cols = ["surplus_p10", "surplus_p50", "surplus_p90", "required_mw"]
    pd.testing.assert_frame_equal(a.sp[cols], b.sp[cols])


def test_api_serves_valid_forecasts_and_plans(tmp_path: Path) -> None:
    s = service(tmp_path)
    c = TestClient(api.create_app(lambda: s))
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/plans/latest", params={"day": "2026-05-01"}).status_code == 404
    r = c.post("/run/plan", json={"issue_time": ISSUE.isoformat()})
    assert r.status_code == 200 and r.json()["plan_id"] == "pl-20260501-da"
    for target in ("solar", "demand", "surplus"):
        f = c.get("/forecasts", params={"target": target}).json()
        assert not list(schema("forecast").iter_errors(f)), target
    plan = c.get("/plans/latest", params={"day": "2026-05-01"}).json()
    assert not list(schema("allocation_plan").iter_errors(plan))
    assert c.get(f"/plans/{plan['plan_id']}").json() == plan
    assert c.get("/notices", params={"plant_id": "P0001"}).json()


def test_runner_order_follows_the_platform_schedule() -> None:
    sch = runner.schedule(ISSUE - pd.Timedelta(minutes=15), 1.0)
    assert [j for _, j in sch][:4] == ["replan_intraday", "forecast_day_ahead",
                                       "plan_day_ahead", "replan_intraday"]
    assert len(sch) == 4 + 2


def test_runner_runs_a_simulated_stretch_without_waiting(tmp_path: Path) -> None:
    s = service(tmp_path)
    log = runner.run(s, ISSUE, 0.5, speed=0, out=tmp_path / "log.jsonl")
    assert [r["job"] for r in log] == ["forecast_day_ahead", "plan_day_ahead",
                                       "replan_intraday", "replan_intraday"]
    assert len((tmp_path / "log.jsonl").read_text().splitlines()) == 4


def test_services_never_read_the_wall_clock() -> None:
    from c1_curtailment import service as pkg
    src = "".join(p.read_text() for p in Path(pkg.__file__).parent.glob("*.py"))
    assert "datetime.now(" not in src and "time.time(" not in src


@pytest.mark.parametrize("bad", ["", "2026-05-01T05:07:00Z"])
def test_issue_time_is_a_slot_start(bad: str) -> None:
    if bad:
        assert jobs.issue_time(bad) == pd.Timestamp("2026-05-01T05:00Z")


def test_cut_of_a_planned_slot() -> None:
    p = plants()
    slot = {"limits": [{"plant_id": "P0001", "limit_pct": 40.0}]}   # 5 MW plant at 2 MW
    avail = np.array([3.0, 1, 1, 0.5, 0.2, 0.1])
    assert jobs._cut(slot, avail, p) == pytest.approx(1.0)
    assert jobs._cut(None, avail, p) == 0.0
    assert jobs._cut(slot, None, p) == pytest.approx(3.0)            # lifted: full room counts
