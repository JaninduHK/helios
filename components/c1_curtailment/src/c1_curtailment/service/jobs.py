"""The three scheduler jobs of C1 (platform spec §6). The scheduler calls them over HTTP (`api`)
or through the CLI; it never imports this code.

  forecast_day_ahead  18:00 local: solar, demand and surplus for the next local day
  plan_day_ahead      after it: draft plan with per-plant limits, notices to owners and C4
  replan_intraday     every 15 min: re-forecast the next 4 h; change a slot's limits only where
                      the cut the current limits give differs from the newly needed cut by
                      more than `replan.min_change_pct` % of the fleet's rated power

All are idempotent: running a job again for the same issue time leaves one result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import yaml

from c1_curtailment import allocate as al
from c1_curtailment import features, fleet, settings
from c1_curtailment.data import tables
from c1_curtailment.run import load_config
from c1_curtailment.service.pipeline import LOCAL, SLOT, Engine, Result
from c1_curtailment.service.store import Store, default_url, iso
from helios_common import clock
from helios_common import config as hconfig
from helios_common.config import repo_root
from helios_common.log import get_logger

LOG = get_logger("c1", "c1.service")


@dataclass
class Service:
    engine: Engine
    store: Store
    min_change: float
    day_ahead: dict[pd.Timestamp, Result] = field(default_factory=dict)  # last results, by issue


def settings_yaml() -> dict[str, Any]:
    out: dict[str, Any] = yaml.safe_load(
        (settings.COMPONENT_DIR / "config/service.yaml").read_text(encoding="utf-8"))
    return out


@lru_cache(maxsize=1)
def service() -> Service:
    """Built once per process: reading the tables and features takes a while."""
    svc = settings_yaml()
    c1 = settings.load()
    exp = load_config(settings.COMPONENT_DIR / "eval/configs" / f"{svc['experiment']}.yaml")
    t = {k: tables.read(k) for k in ("dispatch", "weather_forecast", "weather_actual", "calendar")}
    st, _ = features.build(t, c1, hconfig.load()["weather_points"])
    return build(st, fleet.load(), exp, c1, svc, Store(default_url(repo_root())))


def build(st: pd.DataFrame, plants: pd.DataFrame, exp: dict[str, Any], c1: dict[str, Any],
          svc: dict[str, Any], store: Store) -> Service:
    return Service(Engine(st, plants, exp, c1, svc), store,
                   float(svc.get("replan", {}).get("min_change_pct", 5)))


def issue_time(t: datetime | str | None) -> pd.Timestamp:
    """The slot start at or before `t` (default: now on the service clock), UTC."""
    ts = pd.Timestamp(clock.now() if t is None else t)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.floor("15min")


# ------------------------------------------------------------------------------- jobs
def forecast_day_ahead(s: Service, t: Any = None) -> dict[str, Any]:
    it = issue_time(t)
    r = s.engine.run(it, "day_ahead")
    n = s.store.put_forecasts(s.engine.forecast_rows(r))
    s.day_ahead = {it: r}                     # keep only the newest
    slots = r.sp[r.sp["required_mw"] > 0]
    LOG.info("forecast_day_ahead", extra={"extra_fields": {
        "issue_time": iso(it), "rows": n, "slots_with_cut": len(slots)}})
    return {"job": "forecast_day_ahead", "issue_time": iso(it), "forecast_rows": n,
            "slots_with_cut": int(len(slots)),
            "peak_required_mw": round(float(r.sp["required_mw"].max()), 1)}


def plan_day_ahead(s: Service, t: Any = None) -> dict[str, Any]:
    it = issue_time(t)
    if it not in s.day_ahead:
        forecast_day_ahead(s, it)
    r = s.day_ahead[it]
    day = (it.tz_convert(LOCAL).normalize() + pd.Timedelta(days=1)).date()
    pid = f"pl-{day:%Y%m%d}-da"
    got = s.engine.request(r, day)
    if got is None:
        s.store.drop_plan(pid)
        return {"job": "plan_day_ahead", "issue_time": iso(it), "day": str(day), "plan_id": None}
    starts, q = got
    a = s.engine.allocate(q)
    slots = _slots(starts, q, a)
    msg = _message(pid, it, slots, s.engine)
    prob = r.sp.set_index("ts")["curtail_prob"]
    s.store.save_plan(msg, str(day), "day_ahead", it, None, _notices(msg, prob, it))
    LOG.info("plan_day_ahead", extra={"extra_fields": {"plan_id": pid, "slots": len(slots)}})
    return {"job": "plan_day_ahead", "issue_time": iso(it), "day": str(day), "plan_id": pid,
            "slots": len(slots), "insufficient": bool(msg.get("insufficient", False))}


def replan_intraday(s: Service, t: Any = None) -> dict[str, Any]:
    it = issue_time(t)
    r = s.engine.run(it, "intraday")
    s.store.put_forecasts(s.engine.forecast_rows(r))
    out: dict[str, Any] = {"job": "replan_intraday", "issue_time": iso(it), "plans": []}
    for day in sorted(r.sp["ts"].dt.tz_convert(LOCAL).dt.date.unique()):
        out["plans"].append(_replan_day(s, r, it, day))
    return out


def _replan_day(s: Service, r: Result, it: pd.Timestamp, day: Any) -> dict[str, Any]:
    pid = f"pl-{day:%Y%m%d}-id-{it.tz_convert(LOCAL):%H%M}"
    base = s.store.latest_plan(str(day), before=it)
    old = {pd.Timestamp(x["start"]): x for x in (base["slots"] if base else [])}
    window = pd.DatetimeIndex(r.sp["ts"][r.sp["ts"].dt.tz_convert(LOCAL).dt.date == day])
    got = s.engine.request(r, day)
    new: dict[pd.Timestamp, dict[str, Any]] = {}
    need: dict[pd.Timestamp, float] = {}
    avail: dict[pd.Timestamp, np.ndarray] = {}
    if got is not None:
        starts, q = got
        new = {pd.Timestamp(x["start"]): x for x in _slots(starts, q, s.engine.allocate(q))}
        need = {pd.Timestamp(t): float(v) for t, v in zip(starts, q.required, strict=True)}
        avail = {pd.Timestamp(t): q.avail[i] for i, t in enumerate(starts)}
    plants = s.engine.plants
    cap = plants["cap_mw"].to_numpy()
    tol = s.min_change / 100 * cap.sum()
    # what the limits in force would cut now (forecast output above the limit); no forecast
    # output known for a slot without a cut: then any old limit there is simply lifted
    changed = [ts for ts in window
               if abs(_cut(old.get(ts), avail.get(ts), plants) - need.get(ts, 0.0)) > tol]
    if not changed:
        s.store.drop_plan(pid)                 # an earlier run of this job may have written one
        return {"day": str(day), "plan_id": None, "changed_slots": 0}
    merged = dict(old)
    for ts in changed:
        if ts in new:
            merged[ts] = new[ts]
        else:
            merged.pop(ts, None)              # no cut needed any more: the limit is lifted
    slots = [merged[k] for k in sorted(merged)]
    msg = _message(pid, it, slots, s.engine)
    prob = r.sp.set_index("ts")["curtail_prob"]
    s.store.save_plan(msg, str(day), "intraday", it, base["plan_id"] if base else None,
                      _notices(msg, prob, it))
    LOG.info("replan_intraday", extra={"extra_fields": {"plan_id": pid, "changed": len(changed)}})
    return {"day": str(day), "plan_id": pid, "changed_slots": len(changed),
            "supersedes": base["plan_id"] if base else None}


# ------------------------------------------------------------------------------- messages
def _cut(slot: dict[str, Any] | None, avail: np.ndarray | None, plants: pd.DataFrame) -> float:
    """MW the limits of one planned slot take off the expected output `avail` (per plant).
    Without a forecast for the slot (no cut needed now) a limit still in place counts as its
    full room below rated power, so it is lifted."""
    if slot is None:
        return 0.0
    m = {v["plant_id"]: v["limit_pct"] for v in slot["limits"]}
    cap = plants["cap_mw"].to_numpy()
    lim = np.array([m.get(p, 100.0) for p in plants["plant_id"]]) / 100 * cap
    out = cap if avail is None else avail
    return float(np.maximum(out - lim, 0.0).sum())


def _slots(starts: pd.DatetimeIndex, q: al.Request, a: al.Allocation) -> list[dict[str, Any]]:
    """`allocation_plan.v1` slots; required_mw is the fleet's part of the national cut."""
    return [{"start": iso(s), "required_mw": round(float(q.required[t]), 4),
             "shortfall_mw": round(float(a.short_mw[t]), 4),
             "limits": [{"plant_id": p, "limit_pct": float(a.limit_pct[t, i]),
                         "expected_loss_lkr": round(float(a.loss_lkr[t, i]), 2)}
                        for i, p in enumerate(q.plant_ids)]}
            for t, s in enumerate(starts)]


def _message(pid: str, it: pd.Timestamp, slots: list[dict[str, Any]], e: Engine,
             ) -> dict[str, Any]:
    loss: dict[str, float] = {}
    for sl in slots:
        for v in sl["limits"]:
            loss[v["plant_id"]] = loss.get(v["plant_id"], 0.0) + v.get("expected_loss_lkr", 0.0)
    cap = e.plants.set_index("plant_id")["cap_mw"]
    ids = list(loss)
    jain = al.jain(al.fairness_ratio(np.array([loss[p] for p in ids]),
                                     cap.reindex(ids).to_numpy())) if ids else 1.0
    return {"v": 1, "plan_id": pid, "created_at": iso(it),
            "risk_level": float(e.scfg["risk_level"]), "status": "draft",
            "method": str(e.alloc["method"]),
            "insufficient": any(sl.get("shortfall_mw", 0) > 0 for sl in slots),
            "slots": slots, "fairness": {"jain_index": round(float(jain), 4)}}


def _notices(msg: dict[str, Any], prob: pd.Series, it: pd.Timestamp) -> list[dict[str, Any]]:
    """`notice.v1` per plant with a limit below 100 %: its window, lowest limit, probability."""
    rows: dict[str, list[tuple[pd.Timestamp, float]]] = {}
    for sl in msg["slots"]:
        for v in sl["limits"]:
            if v["limit_pct"] < 100:
                rows.setdefault(v["plant_id"], []).append((pd.Timestamp(sl["start"]),
                                                           v["limit_pct"]))
    out = []
    for p, xs in rows.items():
        ts = [x[0] for x in xs]
        pr = prob.reindex(pd.DatetimeIndex(ts)).max()
        out.append({"v": 1, "plant_id": p, "window_start": iso(min(ts)),
                    "window_end": iso(max(ts) + SLOT),
                    "probability": round(float(0.0 if pd.isna(pr) else pr), 3),
                    "expected_limit_pct": float(min(x[1] for x in xs)), "plan_id": msg["plan_id"],
                    "sent_at": iso(it)})
    return out


def warm(s: Service, start: Any, hours: float) -> int:
    """Fit the month models the jobs in [start, start + hours) will need, before the clock runs
    (a month's fit takes minutes; the jobs themselves take seconds). Returns models ready."""
    e = s.engine
    t0 = issue_time(start)
    ts = pd.date_range(t0, t0 + pd.Timedelta(hours=hours + 30), freq="1h")
    months = pd.Series(ts).pipe(lambda x: x.dt.tz_convert(LOCAL).dt.normalize()
                                - pd.to_timedelta(x.dt.tz_convert(LOCAL).dt.day - 1, unit="D"))
    for m0 in months.dt.tz_convert("UTC").unique():
        for target in ("solar", "demand"):
            for mode in ("day_ahead", "intraday"):
                e.month(target, mode, pd.Timestamp(m0))
    return len(e._months)


JOBS = {"forecast_day_ahead": forecast_day_ahead, "plan_day_ahead": plan_day_ahead,
        "replan_intraday": replan_intraday}
