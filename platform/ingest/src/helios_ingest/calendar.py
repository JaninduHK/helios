"""Sri Lankan calendar table: weekend, public holiday, Poya, adjacent day, unusual-event tags."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import holidays
import pandas as pd
import yaml

EVENTS_FILE = Path(__file__).resolve().parents[2] / "events.yaml"


def load_events(path: Path = EVENTS_FILE) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        events: list[dict[str, Any]] = yaml.safe_load(f)["events"]
    return events


def is_poya(name: str) -> bool:
    """The full-moon Poya day itself; "Day Following ... Poya" is a holiday but not a Poya."""
    return any("Full Moon Poya Day" in n and not n.startswith("Day Following")
               for n in name.split("; "))


def build_calendar(start: date, end: date, events: list[dict[str, Any]]) -> pd.DataFrame:
    """One row per local date in [start, end].

    Columns: date, weekday (Mon=0), weekend, holiday, holiday_name, poya, adjacent (a working day
    next to a holiday), outage, curtailment (see events.yaml), event (event id or "").
    School holidays are not included.
    """
    lk = holidays.country_holidays("LK", years=range(start.year, end.year + 1), language="en_US")
    rows = []
    d = start
    while d <= end:
        name = lk.get(d) or ""
        rows.append({"date": d, "weekday": d.weekday(), "weekend": d.weekday() >= 5,
                     "holiday": d in lk, "holiday_name": name, "poya": is_poya(name)})
        d += timedelta(days=1)
    cal = pd.DataFrame(rows)
    off = set(cal.loc[cal["holiday"], "date"])
    cal["adjacent"] = [(not h) and ((x - timedelta(1)) in off or (x + timedelta(1)) in off)
                       for x, h in zip(cal["date"], cal["holiday"], strict=True)]
    cal["outage"] = False
    cal["curtailment"] = False
    cal["event"] = ""
    for e in events:
        m = (cal["date"] >= _d(e["start"])) & (cal["date"] <= _d(e["end"]))
        cal.loc[m, "event"] = e["id"]
        cal.loc[m, "outage"] = bool(e.get("outage", False))
        cal.loc[m, "curtailment"] = bool(e.get("curtailment", False))
    return cal


def _d(x: Any) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))
