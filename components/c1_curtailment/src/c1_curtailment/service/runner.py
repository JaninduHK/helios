"""Drive the C1 jobs through one simulated stretch of time (owner, 2026-12-23: until the team
scheduler P4 exists). Same order as platform spec §6: at 18:00 local `forecast_day_ahead` and then
`plan_day_ahead`; every 15 min `replan_intraday`.

  uv run python -m c1_curtailment.service.runner --start 2026-04-30T18:00+05:30 --hours 24 \\
      --speed 60      # real pacing on the simulated clock: 24 h take 24 min
  ... --speed 0       # no waiting: run the jobs back to back (tests, quick checks)

The month's models are fitted first, before the simulated clock starts (`jobs.warm`).
Writes a summary (JSON lines, one per job, with wall time and lateness) to `--out`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd

from c1_curtailment.service import jobs
from c1_curtailment.service.pipeline import LOCAL
from helios_common import clock


def schedule(start: pd.Timestamp, hours: float, day_ahead_local: str = "18:00",
             ) -> list[tuple[pd.Timestamp, str]]:
    """(time, job) in order for [start, start + hours)."""
    hh, mm = map(int, day_ahead_local.split(":"))
    out = []
    for t in pd.date_range(start, start + pd.Timedelta(hours=hours), freq="15min",
                           inclusive="left"):
        loc = t.tz_convert(LOCAL)
        if (loc.hour, loc.minute) == (hh, mm):
            out += [(t, "forecast_day_ahead"), (t, "plan_day_ahead")]
        out.append((t, "replan_intraday"))
    return out


def run(s: jobs.Service, start: pd.Timestamp, hours: float, speed: float,
        out: Path | None = None) -> list[dict[str, Any]]:
    start = pd.Timestamp(start).tz_convert("UTC")
    jobs.warm(s, start, hours)
    clk = clock.Clock("sim", start.to_pydatetime(), speed) if speed > 0 else None
    log = []
    fh = out.open("w") if out else None
    try:
        for t, name in schedule(start, hours,
                                s.engine.timing["day_ahead_issue_local"]):
            if clk is not None:
                clk.sleep_until(t.to_pydatetime())
            late = 0.0 if clk is None else (pd.Timestamp(clk.now()) - t).total_seconds()
            t0 = time.perf_counter()
            res = jobs.JOBS[name](s, t)
            rec = {"sim_time": t.isoformat(), "job": name, "wall_s": round(time.perf_counter()
                                                                           - t0, 2),
                   "late_sim_s": round(late, 1), "result": res}
            log.append(rec)
            if fh:
                fh.write(json.dumps(rec, default=str) + "\n")
                fh.flush()
    finally:
        if fh:
            fh.close()
    return log


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--start", default="2026-04-30T18:00+05:30")
    p.add_argument("--hours", type=float, default=24)
    p.add_argument("--speed", type=float, default=60)
    p.add_argument("--out", type=Path, default=Path("data/c1/service/sim_run.jsonl"))
    a = p.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    log = run(jobs.service(), pd.Timestamp(a.start), a.hours, a.speed, a.out)
    plans = sorted({r["result"].get("plan_id") for r in log if r["result"].get("plan_id")}
                   | {p["plan_id"] for r in log for p in r["result"].get("plans", [])
                      if p.get("plan_id")})
    summary = {"jobs": len(log), "wall_minutes": round((time.perf_counter() - t0) / 60, 1),
               "max_late_sim_minutes": round(max(r["late_sim_s"] for r in log) / 60, 1),
               "plans": plans}
    sys.stdout.write(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
