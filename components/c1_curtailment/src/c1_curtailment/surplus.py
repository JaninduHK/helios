"""Surplus solar per slot and how much to cut (spec `surplus`, scope.md §4, §6, §8).

    surplus = solar + must_run - demand + margin            (MW)

  solar     total solar the panels would produce (ground + rooftop), forecast
  demand    total demand (consumption, rooftop included), forecast
  must_run  the lowest the non-solar fleet can go (scope.md §6, from data until CEB limits are
            known): a percentile of non-solar generation at midday over the last 12 months,
            for the season of the target month
  margin    safety reserve `margin_mw`: it adds to the cut (sign confirmed 2026-12-19)

Scenarios: `n_scenarios` joint draws of (solar, demand) from each forecast's calibrated
P10/P50/P90 (split normal, `distribution`), linked by a Gaussian copula with correlation `rho`.
Day-ahead draws are whole-day paths: in copula space each target follows an AR(1) with lag-1
correlation `phi`, so a cloudy scenario stays cloudy for a while. rho and phi are estimated on
the calibration window or fixed in config. The per-slot distribution does not depend on phi.
Intraday draws are independent between slots. Per slot:

  curtail_prob = share of scenarios with surplus > 0
  required_mw  = the `risk_level` quantile of surplus, floored at 0 (risk 0.9: the cut covers
                 9 out of 10 scenarios)

**Observed surplus** (secondary yardstick; the known event list is the main one). Recorded data
always balance, so the "actual" surplus has to be reconstructed:

  observed = must_run - (non_solar - missing_rooftop) + margin

with non_solar = demand - solar (recorded) and missing_rooftop = our weather-based rooftop
estimate minus PUCSL's rooftop series, counted only in slots where that shortfall is more than
2 x the estimate's nMAE (else it may just be the estimate's error). Same rule on every day.
`observed_raw_mw` leaves missing_rooftop out. Both use the same must_run as the forecast, and
must_run itself comes from recorded generation: see the circularity note in scope.md §6.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.signal import lfilter

from c1_curtailment import distribution


def season_of_month(m0: pd.Timestamp) -> str:
    from c1_curtailment.features import SEASONS

    return str(SEASONS[m0.tz_convert("Asia/Colombo").month])


def must_run_mw(st: pd.DataFrame, before: pd.Timestamp, month_start: pd.Timestamp,
                cfg: dict[str, Any]) -> float:
    """scope.md §6: `quantile` of midday non-solar MW over the `lookback_months` before `before`,
    restricted to the season of `month_start` (all seasons if fewer than 200 slots)."""
    if cfg.get("method", "midday_nonsolar_p05") == "fixed":
        return float(cfg["value_mw"])
    h0, h1 = cfg.get("hours_local", [10, 14])
    lo = before - pd.DateOffset(months=int(cfg.get("lookback_months", 12)))
    w = st[(st.index >= lo) & (st.index < before)]
    local_h = w.index.tz_convert("Asia/Colombo").hour
    w = w[(local_h >= h0) & (local_h < h1) & ~w["outage"].astype(bool)]
    ns = (w["demand_mw"] - w["solar_mw"]).dropna()
    same = ns[w.loc[ns.index, "season"].astype(str) == season_of_month(month_start)]
    use = same if len(same) >= 200 else ns
    q = float(cfg.get("quantile", 0.05))
    return float(use.quantile(q)) * float(cfg.get("scale", 1.0))


def normal_scores(y: np.ndarray, p10: np.ndarray, p50: np.ndarray, p90: np.ndarray,
                  ) -> np.ndarray:
    """Where y sits in its split normal, as a standard-normal score (for the copula)."""
    s_lo, s_hi = distribution.spreads(p10, p50, p90)
    s = np.where(y < p50, s_lo, s_hi)
    with np.errstate(all="ignore"):
        z = np.where(s > 0, (y - p50) / s, 0.0)
    return np.clip(z, -4, 4)


def estimate_rho(solar: pd.DataFrame, demand: pd.DataFrame, s_model: str, d_model: str,
                 qlo: str, qhi: str) -> float:
    """Correlation of solar and demand forecast errors (normal scores) on the shared rows."""
    keys = ["issue_time", "ts"]

    def pick(df: pd.DataFrame, m: str, tag: str) -> pd.DataFrame:
        cols = {"y": f"y{tag}", m: f"p50{tag}", f"{m}__{qlo}": f"p10{tag}",
                f"{m}__{qhi}": f"p90{tag}"}
        return df[[*keys, *cols]].rename(columns=cols)

    j = pick(solar, s_model, "_s").merge(pick(demand, d_model, "_d"), on=keys).dropna()
    if len(j) < 100:
        return 0.0
    zs = normal_scores(*(j[f"{c}_s"].to_numpy() for c in ("y", "p10", "p50", "p90")))
    zd = normal_scores(*(j[f"{c}_d"].to_numpy() for c in ("y", "p10", "p50", "p90")))
    r = np.corrcoef(zs, zd)[0, 1]
    return float(np.clip(r, -0.95, 0.95)) if np.isfinite(r) else 0.0


def estimate_phi(df: pd.DataFrame, model: str, qlo: str, qhi: str) -> float:
    """Lag-1 (15 min) correlation of one target's forecast errors within the same issue."""
    cols = ["y", f"{model}__{qlo}", model, f"{model}__{qhi}"]
    d = df[["issue_time", "ts", *cols]].dropna().sort_values(["issue_time", "ts"])
    z = pd.Series(normal_scores(*(d[c].to_numpy() for c in cols)), index=d.index)
    prev = z.shift(1)
    ok = (d["issue_time"] == d["issue_time"].shift(1)) & \
         (d["ts"] - d["ts"].shift(1) == pd.Timedelta(minutes=15))
    if ok.sum() < 100:
        return 0.0
    r = np.corrcoef(z[ok], prev[ok])[0, 1]
    return float(np.clip(r, 0.0, 0.995)) if np.isfinite(r) else 0.0


def draw_z(path_id: np.ndarray, n: int, rho: float, phi_s: float, phi_d: float,
           rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Standard-normal scores (rows x n) for solar and demand.

    Rows with the same `path_id` (contiguous, in time order) form one AR(1) path. The shocks are
    correlated so that the two series have correlation rho in every slot."""
    k = len(path_id)
    c = rho
    if phi_s > 0 or phi_d > 0:
        c = rho * (1 - phi_s * phi_d) / np.sqrt((1 - phi_s ** 2) * (1 - phi_d ** 2))
        c = float(np.clip(c, -0.99, 0.99))
    e1 = rng.standard_normal((k, n))
    e2 = rng.standard_normal((k, n))
    starts = np.flatnonzero(np.r_[True, path_id[1:] != path_id[:-1]])
    # the first slot of a path is drawn from the stationary distribution (correlation rho)
    cc = np.full(k, c)
    cc[starts] = rho
    e2 = cc[:, None] * e1 + np.sqrt(1 - cc[:, None] ** 2) * e2
    for e, phi in ((e1, phi_s), (e2, phi_d)):
        if phi <= 0:
            continue
        for a, b in zip(starts, np.r_[starts[1:], k], strict=True):
            e[a + 1:b] *= np.sqrt(1 - phi ** 2)
            e[a:b] = lfilter([1.0], [1.0, -phi], e[a:b], axis=0)
    return e1, e2


def scenarios(s_q: tuple[np.ndarray, np.ndarray, np.ndarray],
              d_q: tuple[np.ndarray, np.ndarray, np.ndarray], must_run: np.ndarray,
              margin: float, rho: float, n: int, risk: float, rng: np.random.Generator,
              path_id: np.ndarray | None = None, phi: tuple[float, float] = (0.0, 0.0),
              sweep: tuple[float, ...] = (), paths: dict[str, np.ndarray] | None = None,
              chunk: int = 20000) -> pd.DataFrame:
    """Surplus P10/P50/P90, required_mw and curtail_prob per row from MW quantiles.

    `sweep` adds the surplus quantile at other risk levels (risk_<r>). If `paths` is a dict it
    receives the draws themselves (solar, demand, surplus; rows x n). Paths are never split
    across chunks because path draws use one chunk."""
    s10, s50, s90 = (np.asarray(a, dtype=float) for a in s_q)
    d10, d50, d90 = (np.asarray(a, dtype=float) for a in d_q)
    ss_lo, ss_hi = distribution.spreads(s10, s50, s90)
    ds_lo, ds_hi = distribution.spreads(d10, d50, d90)
    rows = len(s50)
    if path_id is None:
        path_id = np.arange(rows)
    else:
        chunk = max(rows, 1)
    names = ["p10", "p50", "p90", "required_mw", *[f"risk_{r:g}" for r in sweep]]
    out = {k: np.full(rows, np.nan) for k in (*names, "curtail_prob")}
    for i in range(0, rows, chunk):
        sl = slice(i, min(i + chunk, rows))
        z1, z2 = draw_z(path_id[sl], n, rho, phi[0], phi[1], rng)
        sol = distribution.from_z(z1, s50[sl], ss_lo[sl], ss_hi[sl], lower=0.0)
        dem = distribution.from_z(z2, d50[sl], ds_lo[sl], ds_hi[sl])
        sur = sol + must_run[sl, None] - dem + margin
        for name, v in zip(names, np.quantile(sur, [0.1, 0.5, 0.9, risk, *sweep], axis=1),
                           strict=True):
            out[name][sl] = v
        out["curtail_prob"][sl] = (sur > 0).mean(axis=1)
        if paths is not None:
            paths.update(solar=sol, demand=dem, surplus=sur)
    out["required_mw"] = np.maximum(out["required_mw"], 0.0)
    bad = np.isnan(s50) | np.isnan(d50)
    for v in out.values():
        v[bad] = np.nan
    return pd.DataFrame(out)


def observed(st: pd.DataFrame, ts: pd.Series, must_run: np.ndarray, margin: float,
             add_back: bool = True) -> np.ndarray:
    """Reconstructed surplus at slots `ts` (see module docstring)."""
    r = st.reindex(pd.DatetimeIndex(ts))
    non_solar = (r["demand_mw"] - r["solar_mw"]).to_numpy()
    missing = r["rooftop_addback_mw"].fillna(0.0).to_numpy()
    return must_run - (non_solar - (missing if add_back else 0.0)) + margin


@dataclass
class Dependence:
    """Error dependence for one month: solar-demand correlation, lag-1 correlation of each."""

    rho: float = 0.0
    phi_solar: float = 0.0
    phi_demand: float = 0.0


def build(solar: pd.DataFrame, demand: pd.DataFrame, st: pd.DataFrame, cfg: dict[str, Any],
          s_model: str, d_model: str, dep_by_month: dict[pd.Timestamp, Dependence],
          must_run_by: dict[pd.Timestamp, float], seed: int = 0,
          paths: dict[str, np.ndarray] | None = None) -> pd.DataFrame:
    """One row per (issue_time, ts) present in both frames, with surplus outputs in MW.

    Day-ahead rows are drawn as whole-day paths. If `paths` is a dict it receives the draws
    (float32, rows aligned with the returned frame)."""
    keys = ["issue_time", "ts"]
    keep = ["lead_slots", "capacity_mw", "cs_ghi_norm", "hour_local", "curtailment", "outage",
            "data_gap", "event", "mode"]
    ren_s = {s_model: "s50", f"{s_model}__q0.1": "s10", f"{s_model}__q0.9": "s90"}
    ren_d = {d_model: "d50", f"{d_model}__q0.1": "d10", f"{d_model}__q0.9": "d90"}
    j = solar[[*keys, *keep, *ren_s]].rename(columns=ren_s).merge(
        demand[[*keys, *ren_d]].rename(columns=ren_d), on=keys)
    j = j.sort_values(keys).reset_index(drop=True)
    for c in ("s10", "s50", "s90"):
        j[c] *= j["capacity_mw"]
    month = month_start(j["ts"])
    mr = month.map(must_run_by).to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    margin = float(cfg.get("margin_mw", 0.0))
    n = int(cfg.get("n_scenarios", 200))
    whole_day = bool((j["mode"] == "day_ahead").all())
    if paths is not None:
        paths.update({k: np.full((len(j), n), np.nan, dtype=np.float32)
                      for k in ("solar", "demand", "surplus")})
    parts = []
    for m, g in j.groupby(month):
        dep = dep_by_month.get(m, Dependence())
        idx = g.index.to_numpy()
        # slot-by-slot draws can be kept too while they fit in one chunk of `scenarios`
        got: dict[str, np.ndarray] | None = {} if paths is not None and (
            whole_day or len(g) <= 20000) else None
        sc = scenarios((g["s10"].to_numpy(), g["s50"].to_numpy(), g["s90"].to_numpy()),
                       (g["d10"].to_numpy(), g["d50"].to_numpy(), g["d90"].to_numpy()),
                       mr[idx], margin, dep.rho, n, float(cfg.get("risk_level", 0.9)), rng,
                       path_id=g["issue_time"].astype("int64").to_numpy() if whole_day else None,
                       phi=(dep.phi_solar, dep.phi_demand) if whole_day else (0.0, 0.0),
                       sweep=tuple(cfg.get("risk_sweep", ())), paths=got)
        sc.index = idx
        parts.append(sc)
        if paths is not None and got:
            for k, v in got.items():
                paths[k][idx] = v
    sc = pd.concat(parts).sort_index()
    out = j[[*keys, *keep]].copy()
    out["must_run_mw"] = mr
    out["solar_p50_mw"], out["demand_p50_mw"] = j["s50"], j["d50"]
    for c in sc.columns:
        out[f"surplus_{c}" if c in ("p10", "p50", "p90") else c] = sc[c].to_numpy()
    out["observed_mw"] = observed(st, out["ts"], mr, margin)
    out["observed_raw_mw"] = observed(st, out["ts"], mr, margin, add_back=False)
    return out


def month_start(ts: pd.Series) -> pd.Series:
    loc = ts.dt.tz_convert("Asia/Colombo")
    return (loc.dt.normalize() - pd.to_timedelta(loc.dt.day - 1, unit="D")).dt.tz_convert("UTC")
