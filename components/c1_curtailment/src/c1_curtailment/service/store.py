"""C1's own tables (architecture §6): forecasts, curtailment_plans, allocations, notices.

SQLite file until the team database exists; `HELIOS_DB_URL` switches to PostgreSQL
with no code change (owner, 2026-12-23). The table and column names follow architecture §6 so
K3's migrations can copy them. Times are stored as UTC.

Every write replaces what an earlier run of the same job wrote (same issue time, same plan id),
so a job can run twice and leave one result (platform spec §6).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import sqlalchemy as sa

META = sa.MetaData()

FORECASTS = sa.Table(
    "forecasts", META,
    sa.Column("target", sa.String(16), primary_key=True),        # solar / demand / surplus
    sa.Column("mode", sa.String(16), primary_key=True),          # day_ahead / intraday
    sa.Column("issue_time", sa.DateTime(timezone=True), primary_key=True),
    sa.Column("ts", sa.DateTime(timezone=True), primary_key=True),
    sa.Column("model_version", sa.String(200), nullable=False),
    sa.Column("p10", sa.Float), sa.Column("p50", sa.Float), sa.Column("p90", sa.Float),
    sa.Column("required_mw", sa.Float),      # surplus only: cut at the risk level
    sa.Column("curtail_prob", sa.Float),     # surplus only
    sa.Column("unit", sa.String(8), nullable=False))   # MW (system)

PLANS = sa.Table(
    "curtailment_plans", META,
    sa.Column("plan_id", sa.String(64), primary_key=True),
    sa.Column("day", sa.String(10), nullable=False),             # local date the plan is for
    sa.Column("kind", sa.String(16), nullable=False),            # day_ahead / intraday
    sa.Column("issue_time", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("risk_level", sa.Float, nullable=False),
    sa.Column("status", sa.String(16), nullable=False),          # draft / approved / superseded
    sa.Column("method", sa.String(64), nullable=False),
    sa.Column("insufficient", sa.Boolean, nullable=False),
    sa.Column("supersedes", sa.String(64)),
    sa.Column("message", sa.Text, nullable=False))               # the allocation_plan.v1 JSON

ALLOCATIONS = sa.Table(
    "allocations", META,
    sa.Column("plan_id", sa.String(64), primary_key=True),
    sa.Column("plant_id", sa.String(16), primary_key=True),
    sa.Column("slot_start", sa.DateTime(timezone=True), primary_key=True),
    sa.Column("limit_pct", sa.Float, nullable=False),
    sa.Column("expected_loss_lkr", sa.Float))

NOTICES = sa.Table(
    "notices", META,
    sa.Column("plan_id", sa.String(64), primary_key=True),
    sa.Column("plant_id", sa.String(16), primary_key=True),
    sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
    sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
    sa.Column("probability", sa.Float, nullable=False),
    sa.Column("expected_limit_pct", sa.Float, nullable=False),
    sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False))


def default_url(root: Path) -> str:
    return os.environ.get("HELIOS_DB_URL") or f"sqlite:///{root / 'data/c1/service/c1.db'}"


def utc(t: Any) -> datetime:
    """Aware UTC datetime (SQLite hands back naive values; they are UTC)."""
    ts = pd.Timestamp(t)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.to_pydatetime()


def iso(t: Any) -> str:
    return utc(t).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, url: str) -> None:
        if url.startswith("sqlite:///"):
            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = sa.create_engine(url)
        META.create_all(self.engine)

    # --- forecasts
    def put_forecasts(self, rows: pd.DataFrame) -> int:
        """Rows with the FORECASTS columns; replaces earlier rows of the same target, mode and
        issue time."""
        recs = [{**r, "issue_time": utc(r["issue_time"]), "ts": utc(r["ts"])}
                for r in rows.astype(object).where(rows.notna(), None).to_dict("records")]
        with self.engine.begin() as c:
            for (tg, md, it) in {(r["target"], r["mode"], r["issue_time"]) for r in recs}:
                c.execute(FORECASTS.delete().where(
                    (FORECASTS.c.target == tg) & (FORECASTS.c.mode == md)
                    & (FORECASTS.c.issue_time == it)))
            if recs:
                c.execute(FORECASTS.insert(), recs)
        return len(recs)

    def forecasts(self, target: str, mode: str, issue_time: Any | None = None) -> pd.DataFrame:
        """The forecast of one issue time (default: the latest)."""
        f = FORECASTS.c
        with self.engine.connect() as c:
            if issue_time is None:
                issue_time = c.execute(sa.select(sa.func.max(f.issue_time)).where(
                    (f.target == target) & (f.mode == mode))).scalar()
                if issue_time is None:
                    return pd.DataFrame()
            q = sa.select(FORECASTS).where((f.target == target) & (f.mode == mode)
                                           & (f.issue_time == utc(issue_time))).order_by(f.ts)
            return pd.DataFrame(c.execute(q).mappings().all())

    # --- plans
    def save_plan(self, msg: dict[str, Any], day: str, kind: str, issue_time: Any,
                  supersedes: str | None, notices: list[dict[str, Any]]) -> None:
        """Store a plan, its allocations and notices; earlier plans for the day that were issued
        before it become `superseded`."""
        pid = msg["plan_id"]
        with self.engine.begin() as c:
            for t in (ALLOCATIONS, NOTICES, PLANS):
                c.execute(t.delete().where(t.c.plan_id == pid))
            c.execute(PLANS.update().where(
                (PLANS.c.day == day) & (PLANS.c.issue_time < utc(issue_time))
                & (PLANS.c.status != "superseded")).values(status="superseded"))
            c.execute(PLANS.insert(), [{
                "plan_id": pid, "day": day, "kind": kind, "issue_time": utc(issue_time),
                "created_at": utc(msg["created_at"]), "risk_level": msg["risk_level"],
                "status": msg["status"], "method": msg["method"],
                "insufficient": bool(msg.get("insufficient", False)), "supersedes": supersedes,
                "message": json.dumps(msg)}])
            rows = [{"plan_id": pid, "plant_id": lim["plant_id"], "slot_start": utc(s["start"]),
                     "limit_pct": lim["limit_pct"],
                     "expected_loss_lkr": lim.get("expected_loss_lkr")}
                    for s in msg["slots"] for lim in s["limits"]]
            if rows:
                c.execute(ALLOCATIONS.insert(), rows)
            if notices:
                c.execute(NOTICES.insert(), [
                    {**n, "plan_id": pid, "window_start": utc(n["window_start"]),
                     "window_end": utc(n["window_end"]), "sent_at": utc(n["sent_at"])}
                    for n in notices])

    def drop_plan(self, plan_id: str) -> None:
        """Remove a plan written by an earlier run of the same job (it is no longer needed)."""
        with self.engine.begin() as c:
            for t in (ALLOCATIONS, NOTICES, PLANS):
                c.execute(t.delete().where(t.c.plan_id == plan_id))

    def plan(self, plan_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as c:
            r = c.execute(sa.select(PLANS).where(PLANS.c.plan_id == plan_id)).mappings().first()
        return _with_status(r)

    def latest_plan(self, day: str, before: Any | None = None) -> dict[str, Any] | None:
        """The newest plan for a local day (optionally: issued before `before`)."""
        p = PLANS.c
        cond = p.day == day
        if before is not None:
            cond = cond & (p.issue_time < utc(before))
        with self.engine.connect() as c:
            r = c.execute(sa.select(PLANS).where(cond).order_by(p.issue_time.desc())
                          .limit(1)).mappings().first()
        return _with_status(r)

    def plans(self, day: str | None = None) -> pd.DataFrame:
        q = sa.select(PLANS.c.plan_id, PLANS.c.day, PLANS.c.kind, PLANS.c.issue_time,
                      PLANS.c.status, PLANS.c.insufficient, PLANS.c.supersedes)
        if day:
            q = q.where(PLANS.c.day == day)
        with self.engine.connect() as c:
            return pd.DataFrame(c.execute(q.order_by(PLANS.c.issue_time)).mappings().all())

    def notices(self, plant_id: str | None = None) -> list[dict[str, Any]]:
        q = sa.select(NOTICES)
        if plant_id:
            q = q.where(NOTICES.c.plant_id == plant_id)
        with self.engine.connect() as c:
            rows = c.execute(q.order_by(NOTICES.c.sent_at)).mappings().all()
        return [{"v": 1, **{k: iso(v) if isinstance(v, datetime) else v for k, v in r.items()}}
                for r in rows]

    def count(self, table: str) -> int:
        with self.engine.connect() as c:
            return int(c.execute(sa.select(sa.func.count()).select_from(META.tables[table]))
                       .scalar() or 0)


def _with_status(r: Any) -> dict[str, Any] | None:
    """The stored message with the plan's current status (it changes when superseded)."""
    if r is None:
        return None
    msg: dict[str, Any] = json.loads(r["message"])
    msg["status"] = r["status"]
    return msg
