"""The research pipeline for ONE issue time, as the service runs it.

Same code as the backtests, so the service gives what the thesis measured:
  issue frame (`issue.build`, the leakage guard) -> forecaster of the main experiment config
  (M5: `candidates`) -> conformal calibration on the last `window_days` of the service's own
  out-of-sample errors -> surplus scenarios (`surplus.build`) -> fair allocation (`allocate`).

Models are refitted once per month, on everything observed before the month's first issue,
exactly like the walk-forward backtest; that is also when the calibration window is seeded (a
second copy of the model, fitted before the window, forecasts it out of sample).

Differences from the backtest, on purpose:
  * the error archive is the month's seed plus the forecasts this service has made (kept in memory;
    after a restart only the seed is used);
  * the adaptive-conformal levels move once per local issue day, as in the backtest, but start
    again at the nominal levels after a restart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from c1_curtailment import allocate as al
from c1_curtailment import backtest, calibrate, issue, m4, metrics, surplus
from c1_curtailment.models import make
from c1_curtailment.models.base import qcol

LOCAL = "Asia/Colombo"
SLOT = issue.SLOT
DAY = issue.DAY
CAL = backtest.CAL_SUFFIX
TARGETS = ("solar", "demand")


@dataclass
class Month:
    """What one (target, mode, month) needs: the fitted model and the calibration seed."""

    model: Any
    seed: pd.DataFrame            # out-of-sample forecasts of the calibration window, raw
    first_issue: pd.Timestamp


@dataclass
class Result:
    """Forecasts and surplus of one issue time."""

    issue_time: pd.Timestamp
    mode: str
    frames: dict[str, pd.DataFrame]   # target -> issue rows with raw and calibrated quantiles
    sp: pd.DataFrame                  # surplus rows (MW), sorted by ts
    paths: dict[str, np.ndarray] = field(default_factory=dict)   # rows of sp x draws, MW


class Engine:
    def __init__(self, st: pd.DataFrame, plants: pd.DataFrame, exp: dict[str, Any],
                 c1: dict[str, Any], svc: dict[str, Any]) -> None:
        self.st, self.plants, self.exp, self.c1, self.svc = st, plants, exp, c1, svc
        self.timing = {**c1["timing"], **exp.get("timing", {})}
        self.quantiles = [float(q) for q in exp["quantiles"]]
        self.cal = exp["calibration"]
        self.scfg = {**c1["surplus"], **exp.get("surplus", {})}
        self.alloc = {**c1["allocation"], **svc.get("allocation", {})}
        self.seed = int(exp.get("seed", 42))
        self.history = {t: issue.History(st, t, self.timing) for t in TARGETS}
        self._months: dict[tuple[str, str, pd.Timestamp], Month] = {}
        self._archive: dict[tuple[str, str], list[pd.DataFrame]] = {}
        self._aci: dict[tuple[str, str, Any], list[float]] = {}
        self._aci_day: dict[tuple[str, str], Any] = {}
        self._pending: dict[tuple[str, str, Any], list[pd.DataFrame]] = {}

    # ---------------------------------------------------------------- set-up per month
    def model_name(self, mode: str, target: str) -> str:
        return str(self.scfg["models"][mode][target])

    def version(self, mode: str, target: str) -> str:
        return f"c1-service:{self.model_name(mode, target)}{CAL}"

    def _weather(self, target: str, mode: str) -> Any:
        wx = self.exp.get("weather_features", True)
        wx = wx.get(mode, wx) if isinstance(wx, dict) else wx
        return wx.get(target, False) if isinstance(wx, dict) else wx

    def _frame(self, pairs: pd.DataFrame, target: str, mode: str) -> pd.DataFrame:
        X = issue.build(self.st, pairs, target, mode, self.timing,
                        weather=self._weather(target, mode), quantiles=self.quantiles)
        if mode == "intraday":
            X["lead_band"] = backtest.lead_band(X["lead_slots"],
                                                self.cal.get("lead_band_slots", [4, 8, 16]))
        return X

    def first_issue(self, mode: str, m0: pd.Timestamp) -> pd.Timestamp:
        """Earliest issue time whose forecast reaches into month m0 (as in the backtest)."""
        if mode == "day_ahead":
            hh, mm = map(int, self.timing["day_ahead_issue_local"].split(":"))
            loc = m0.tz_convert(LOCAL) - DAY + pd.Timedelta(hours=hh, minutes=mm)
            return loc.tz_convert("UTC")
        return m0 - (int(self.timing["intraday_max_lead_slots"]) - 1) * SLOT

    def _fit(self, target: str, mode: str, train: pd.DataFrame) -> Any:
        spec = backtest.spec_for(self.exp, target, self.model_name(mode, target), mode)
        spec = spec if isinstance(spec, dict) else {"name": spec}
        f = make(spec["name"], **spec.get("params", {}))
        if hasattr(f, "use_history"):
            f.use_history(self.history[target])
        f.fit(train)
        return f

    def month(self, target: str, mode: str, m0: pd.Timestamp) -> Month:
        key = (target, mode, m0)
        if key in self._months:
            return self._months[key]
        split = {**self.c1["split"], **self.exp.get("data", {})}
        start = pd.Timestamp(str(split["start"]), tz=LOCAL).tz_convert("UTC")
        first = self.first_issue(mode, m0)
        cut = first - SLOT
        X = self._frame(issue.issue_pairs(self.st, mode, self.timing, start, first), target, mode)
        bad = X["outage"].astype(bool)
        if target == "solar":
            bad |= X["curtailment"].astype(bool) | X["data_gap"].astype(bool)
        usable = X["y"].notna() & ~bad
        days = int(split.get("calib_days", 60))
        cal = metrics.scored_rows(X[(X["ts"] > cut - pd.Timedelta(days=days)) & (X["ts"] <= cut)])
        cal = cal.copy()
        name = self.model_name(mode, target)
        if len(cal):
            seed_model = self._fit(target, mode, X[(X["ts"] <= cal["issue_time"].min() - SLOT)
                                                   & usable])
            backtest._put(cal, name, seed_model.predict_quantiles(cal, self.quantiles),
                          self.quantiles)
        m = Month(self._fit(target, mode, X[(X["ts"] <= cut) & usable]), cal, first)
        self._months[key] = m
        return m

    # ---------------------------------------------------------------- forecasts
    def pairs(self, t: pd.Timestamp, mode: str) -> pd.DataFrame:
        """(issue_time, ts, lead_slots) for one issue: day-ahead = the next local day;
        intraday = the next `intraday_max_lead_slots` slots, starting with the current one."""
        if mode == "day_ahead":
            day = t.tz_convert(LOCAL).normalize() + DAY
            ts = pd.date_range(day, periods=96, freq=SLOT).tz_convert("UTC")
        else:
            ts = pd.date_range(t, periods=int(self.timing["intraday_max_lead_slots"]), freq=SLOT)
        df = pd.DataFrame({"issue_time": t, "ts": ts})
        df = df[df["ts"].isin(self.st.index)]
        df["lead_slots"] = ((df["ts"] - df["issue_time"]) / SLOT).astype(int) + 1
        return df.reset_index(drop=True)

    def _actual(self, target: str, rows: pd.DataFrame) -> pd.Series:
        """Actuals as known now, in the units the forecast was made in (solar: capacity factor
        of the capacity known at its issue time); unusable slots are NaN."""
        T = pd.DatetimeIndex(rows["ts"])
        y = self.st[issue.TARGET_COLS[target]]
        if target == "solar" and "solar_cf_known" in self.st:
            y = self.st["solar_cf_known"] * self.st["capacity_known_mw"]
            v = y.reindex(T).to_numpy() / rows["capacity_known_mw"].to_numpy()
        else:
            v = y.reindex(T).to_numpy()
        bad = issue.unusable(self.st, target).reindex(T).fillna(True).to_numpy()
        return pd.Series(np.where(bad, np.nan, v), index=rows.index)

    def forecast(self, t: pd.Timestamp, mode: str) -> dict[str, pd.DataFrame]:
        out = {}
        for target in TARGETS:
            name = self.model_name(mode, target)
            X = self._frame(self.pairs(t, mode), target, mode)
            parts = []
            for m0, g in X.groupby(surplus.month_start(X["ts"])):
                g = g.copy()
                q = self.month(target, mode, m0).model.predict_quantiles(g, self.quantiles)
                backtest._put(g, name, q, self.quantiles)
                parts.append(g)
            X = pd.concat(parts).sort_values("ts")
            self._calibrate(X, target, mode, name, t)
            out[target] = X
        return out

    def _calibrate(self, X: pd.DataFrame, target: str, mode: str, name: str,
                   t: pd.Timestamp) -> None:
        """CQR on the last window of out-of-sample errors, with adaptive conformal levels."""
        q_lo, q_hi = min(self.quantiles), max(self.quantiles)
        lo_c, hi_c = f"{name}__{qcol(q_lo)}", f"{name}__{qcol(q_hi)}"
        cut = t - SLOT
        window = pd.Timedelta(days=int(self.cal.get("window_days", 60)))
        seeds = [m.seed for (tg, md, _), m in self._months.items()
                 if tg == target and md == mode and len(m.seed)]
        known = [*seeds, *self._archive.get((target, mode), [])]
        # no errors yet (start of the data): no adjustment, the raw range is used
        arch = pd.concat(known, ignore_index=True) if known else X.iloc[:0].copy()
        arch = arch.drop_duplicates(["issue_time", "ts"], keep="last")
        arch = arch[(arch["ts"] > cut - window) & (arch["ts"] <= cut)].copy()
        arch["y"] = self._actual(target, arch)
        arch = metrics.scored_rows(arch)
        split = (self.cal.get("split_by") or {}).get(target)
        groups = list((self.cal.get("groups") or {}).get(mode, []))
        lower = 0.0 if target == "solar" else None
        gamma = float(self.cal.get("aci_gamma", 0.0))
        day = t.tz_convert(LOCAL).date()
        new_day = self._aci_day.get((target, mode)) != day
        self._aci_day[(target, mode)] = day
        X[name + CAL] = X[name]
        for part in ([None] if not split else sorted(X[split].unique())):
            rows = X.index if part is None else X.index[X[split] == part]
            a = arch if part is None else arch[arch[split] == part]
            key = (target, mode, part)
            levels = self._aci.setdefault(key, [q_lo, 1 - q_hi])
            if gamma > 0 and new_day and self._pending.get(key):
                pend = pd.concat(self._pending[key])
                pend = pend[pend["ts"] <= cut]
                if len(pend):
                    y = self._actual(target, pend)
                    ok = y.notna() & ~pend["curtailment"].astype(bool)
                    if ok.any():
                        miss = np.array([(y[ok] < pend.loc[ok, "lo"]).mean(),
                                         (y[ok] > pend.loc[ok, "hi"]).mean()])
                        new = np.clip(np.array(levels) + gamma * (np.array([q_lo, 1 - q_hi])
                                                                  - miss), 0.005, 0.5)
                        levels[:] = [float(new[0]), float(new[1])]
                self._pending[key] = [p[p["ts"] > cut] for p in self._pending[key]]
            adj = calibrate.fit(a, lo_c, hi_c, levels[0], 1 - levels[1], groups,
                                int(self.cal.get("min_n", 30)))
            lo, hi = calibrate.apply(X.loc[rows], lo_c, name, hi_c, adj, lower)
            X.loc[rows, f"{name}{CAL}__{qcol(q_lo)}"] = lo.to_numpy()
            X.loc[rows, f"{name}{CAL}__{qcol(q_hi)}"] = hi.to_numpy()
            if gamma > 0:
                self._pending.setdefault(key, []).append(pd.DataFrame({
                    "ts": X.loc[rows, "ts"], "capacity_known_mw": X.loc[rows, "capacity_known_mw"],
                    "curtailment": X.loc[rows, "curtailment"], "lo": lo.to_numpy(),
                    "hi": hi.to_numpy()}))
        keep = [c for c in X.columns if not c.startswith(name)] + [lo_c, name, hi_c]
        self._archive.setdefault((target, mode), []).append(
            X[[c for c in keep if c in X]].copy())

    # ---------------------------------------------------------------- surplus
    def run(self, t: pd.Timestamp, mode: str) -> Result:
        """Forecasts and surplus (with scenario draws) for one issue time."""
        t = pd.Timestamp(t).tz_convert("UTC")
        frames = self.forecast(t, mode)
        sol = frames["solar"].copy()
        sol["capacity_mw"] = sol["capacity_known_mw"]     # nothing is known about later capacity
        dep, must = {}, {}
        for m0 in surplus.month_start(sol["ts"]).unique():
            ms, md = self.month("solar", mode, m0), self.month("demand", mode, m0)
            d = surplus.Dependence()
            s_raw, d_raw = self.model_name(mode, "solar"), self.model_name(mode, "demand")
            if len(ms.seed) and len(md.seed):
                d.rho = surplus.estimate_rho(ms.seed, md.seed, s_raw, d_raw, "q0.1", "q0.9")
                if mode == "day_ahead":
                    d.phi_solar = surplus.estimate_phi(ms.seed, s_raw, "q0.1", "q0.9")
                    d.phi_demand = surplus.estimate_phi(md.seed, d_raw, "q0.1", "q0.9")
            dep[m0] = d
            must[m0] = surplus.must_run_mw(self.st, ms.first_issue, m0, self.scfg["must_run"])
        paths: dict[str, np.ndarray] = {}
        sp = surplus.build(sol, frames["demand"], self.st, self.scfg,
                           self.model_name(mode, "solar") + CAL,
                           self.model_name(mode, "demand") + CAL, dep, must,
                           self.seed + int(t.timestamp()) // 900, paths)
        # observed surplus uses actuals: it is for scoring only and never leaves the service
        sp = sp.drop(columns=["observed_mw", "observed_raw_mw"])
        return Result(t, mode, frames, sp, paths)

    def forecast_rows(self, r: Result) -> pd.DataFrame:
        """Rows for the `forecasts` table, in MW."""
        out = []
        for target, X in r.frames.items():
            n = self.model_name(r.mode, target) + CAL
            k = X["capacity_known_mw"].to_numpy() if target == "solar" else 1.0
            out.append(pd.DataFrame({
                "target": target, "mode": r.mode, "issue_time": X["issue_time"], "ts": X["ts"],
                "model_version": self.version(r.mode, target),
                "p10": X[f"{n}__q0.1"] * k, "p50": X[n] * k, "p90": X[f"{n}__q0.9"] * k}))
        out.append(pd.DataFrame({
            "target": "surplus", "mode": r.mode, "issue_time": r.sp["issue_time"],
            "ts": r.sp["ts"], "model_version": self.surplus_version(r.mode),
            "p10": r.sp["surplus_p10"], "p50": r.sp["surplus_p50"], "p90": r.sp["surplus_p90"],
            "required_mw": r.sp["required_mw"], "curtail_prob": r.sp["curtail_prob"]}))
        rows = pd.concat(out, ignore_index=True)
        rows["unit"] = "MW"
        return rows

    def surplus_version(self, mode: str) -> str:
        return (f"c1-service:solar={self.model_name(mode, 'solar')}{CAL},"
                f"demand={self.model_name(mode, 'demand')}{CAL}")

    # ---------------------------------------------------------------- allocation
    def request(self, r: Result, day: Any) -> tuple[pd.DatetimeIndex, al.Request] | None:
        """The fleet's cut for the slots of local `day` in this result (None: nothing to cut)."""
        sp = r.sp.copy()
        sp["date_local"] = sp["ts"].dt.tz_convert(LOCAL).dt.date
        if not ((sp["date_local"] == day) & (sp["required_mw"] > 0)
                & (sp["cs_ghi_norm"] > 0)).any():
            return None
        X = r.frames["solar"].set_index("ts")
        sp["capacity_known_mw"] = X["capacity_known_mw"].reindex(sp["ts"]).to_numpy()
        sp["solar_real_mw"] = 0.0            # scoring only (m4.prepare); unknown here
        sp["observed_mw"] = np.nan
        pre = "wx_shortwave_radiation__"
        points = sorted({str(p) for p in self.plants["weather_point"]})
        fc = pd.DataFrame({p: X[pre + p].reindex(sp["ts"]).to_numpy() if pre + p in X else 0.0
                           for p in points})
        n = int(self.svc.get("scenario_paths", 200))
        x = m4.Inputs(sp, fc, fc, r.paths["solar"][:, :n], r.paths["surplus"][:, :n])
        r_max = np.full(len(self.plants), float(self.alloc["r_max"]))
        d = m4.prepare(x, self.plants, [day], r_max, float(self.scfg["risk_level"]))[0]
        return d.starts, d.q

    def allocate(self, q: al.Request) -> al.Allocation:
        return al.allocate(q, str(self.alloc["method"]), self.alloc)
