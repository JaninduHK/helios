"""M4: compare ways of sharing the required cut between plants.

National numbers are scaled to the simulated fleet: the fleet stands for the country, so it must cut
the same share of its output. Plans use only what was known at 18:00 the day before; they are then
applied to what the sun and demand really did.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from c1_curtailment import allocate as al
from c1_curtailment import features, fleet, m3, settings
from c1_curtailment.data import tables
from helios_common import config as hconfig

METHOD_TEXT = {
    "full_shutdown": "the largest plants are switched off first.",
    "equal_pct": "every plant loses the same share of its output.",
    "pro_rata_capacity": "the cut is shared in proportion to plant size.",
    "revenue_weighted": "every plant loses the same share of its income.",
    "lp_fair": "lowest total loss while each plant's part of the loss stays near its part of "
               "capacity.",
    "lp_fair_memory": "as lp_fair, also counting what each plant lost in the last 30 days.",
    "lp_fair_scenario": "lowest average loss over the day-ahead scenarios, each plant's part of it "
                        "near its part of capacity.",
}

BLUE, INK, MUTED = "#257de0", "#191919", "#666666"
ORANGE = "#f47230"

DEFINITIONS = """\
### How to read this report

- **Fleet.** {n} simulated plants ({mw:.1f} MW: {ground:.0f} % ground-mounted). They are invented
  and stand for the whole country: if the country must cut 20 % of its solar, so must the fleet. The
  real country is about 86 % rooftop, most of it smaller than any plant here.
- **Plan days.** Days with the level *{level}* in the day-ahead forecast, blackout and data-gap days
  left out. On those days every daylight slot with `required_mw` > 0 gets limits.
- **Limit** = % of *rated* power, whole numbers, rounded down so the cut is never missed.
- **planned_mlkr** = lost revenue expected when the plan was made (what the LP minimises),
  million LKR. **lost_mlkr** = what was really lost, next line.
- **Lost revenue** = energy really lost x the plant's tariff, after applying the limits to the real
  weather. **Kept** = share of available solar still delivered over the plan days (all daylight).
- **Fairness ratio** = share of lost revenue / share of capacity (1 = exactly its part).
  **Jain** = Jain's index of these ratios: 1 is equal, 1/{n} is one plant carrying everything.
  *Per day* = mean over plan days; *whole period* = on the summed losses.
- **jain_energy** = Jain's index on the % of its own available energy each plant lost (whole
  period). It does not depend on tariffs or on the capacity share.
- **worst_loss_pct** = % of its own energy (so also of its own income) lost by the worst-off plant;
  **worst_lkr_per_kw** = the largest loss per kW installed.
- **expected_mlkr** = average lost revenue over the {paths} day-ahead scenario paths, for the limits
  as issued. This is what `lp_fair_scenario` minimises.
- **scen_covered_pct** = share of scenarios (all slots with limits) in which the limits cut enough.
  `required_mw` is the cut that covers {risk:.0f} % of them, but a limit cuts less when the sun is
  weaker than forecast, so the share reached is lower. Only `lp_fair_scenario` plans for that.
- **Not covered** = daylight slots on plan days where the observed surplus was larger than the cut
  the plan delivered (safety-margin violation).
- **Insufficient** = days on which some slot needs more than all plants can give. They get a
  best-effort plan with a flag and are part of all numbers here.
- **Band relaxed** = days on which the fairness band had to be exceeded to meet the cut.
"""


SHORTFALL_TEXT = """\
**Why this happens.** `required_mw` can only exceed the forecast solar if demand falls below
must-run + margin in more than about 10 % of the scenarios (the "demand <" column). Then even zero
solar is too much.
"""

# Found by hand for the M3 forecasts; printed only for configs with `shortfall_diagnosis: true`.
SHORTFALL_DIAGNOSIS = """\
Two things cause it on these days, and neither is a real surplus:

1. The demand forecast copies the last Sunday or holiday. The last one before 2026-04-19
   was New Year's Day (14 April) and before 2026-05-31 the unusually low 30 May.
2. The calibration had just widened the rest-day band, so demand P10 is far below P50.

Real demand stayed well above must-run + margin, and in the late afternoon there was no surplus at
all ("observed surplus" is negative). A better rest-day demand forecast (M5) is the proper fix;
hiding it by capping the cut at the forecast solar would only hide the symptom.
"""


def _md(df: pd.DataFrame) -> str:
    return df.round(3).to_markdown(index=False)


@dataclass
class Inputs:
    sp: pd.DataFrame          # surplus rows, one per slot
    fc: pd.DataFrame          # forecast GHI per weather point
    act: pd.DataFrame         # actual GHI per weather point
    solar: np.ndarray | None = None     # scenario paths, slots x scenarios, MW
    surplus: np.ndarray | None = None


@dataclass
class Day:
    """One plan day, scaled to a fleet. Only `q` is seen by the planner; the rest is for scoring."""

    date: Any
    starts: pd.DatetimeIndex   # slots that get limits
    q: al.Request
    on: np.ndarray             # which daylight slots those are
    real: np.ndarray           # what each plant could really produce, daylight slots x plants, MW
    observed: np.ndarray       # reconstructed surplus, MW (NaN = unknown)
    scen_surplus: np.ndarray | None = None


def load_inputs(cfg: dict[str, Any], c1: dict[str, Any]) -> Inputs:
    """Day-ahead results of the surplus run and the weather, one row per slot."""
    runs = settings.derived_dir().parent / "c1" / "runs" / str(cfg["surplus_run"])
    path = runs / "surplus_day_ahead.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `make eval C=c1 CONFIG={cfg['surplus_run']}`")
    sp = pd.read_parquet(path)
    n = int(cfg.get("scenario_paths", c1["surplus"]["published_paths"]))
    order = np.argsort(sp["ts"].to_numpy(), kind="stable")      # paths are in file order
    with np.load(runs / "paths_day_ahead.npz") as z:
        solar, surplus = (z[k][:, :n][order] for k in ("solar", "surplus"))
    sp = sp.iloc[order].reset_index(drop=True)
    preds = pd.read_parquet(runs / "preds_solar_day_ahead.parquet").set_index("ts")
    pre = "wx_shortwave_radiation__"
    points = [c[len(pre):] for c in preds.columns if c.startswith(pre)]
    ts = pd.DatetimeIndex(sp["ts"])
    sp["capacity_known_mw"] = preds["capacity_known_mw"].reindex(ts).to_numpy()
    fc = preds[[pre + p for p in points]].reindex(ts).set_axis(points, axis=1)

    t = {k: tables.read(k) for k in ("dispatch", "weather_forecast", "weather_actual", "calendar")}
    st, _ = features.build(t, c1, hconfig.load()["weather_points"])
    act = features.actual_ghi(t["weather_actual"], pd.DatetimeIndex(st.index))[points].reindex(ts)
    sp["solar_real_mw"] = (st["solar_mw"] + st["rooftop_addback_mw"]).reindex(ts).to_numpy()
    sp["demand_real_mw"] = st["demand_mw"].reindex(ts).to_numpy()
    sp["date_local"] = sp["ts"].dt.tz_convert("Asia/Colombo").dt.date
    return Inputs(sp, fc, act, solar, surplus)


def controllable(plants: pd.DataFrame, share: float) -> np.ndarray:
    """True for the plants that obey limits: the largest ones, up to `share` of fleet capacity.

    Small rooftops are the ones hardest to equip, so they are left out first. A plant is added if
    that brings the total nearer to the wanted share."""
    cap = plants["cap_mw"].to_numpy()
    on = np.zeros(len(cap), dtype=bool)
    for p in np.argsort(-cap, kind="stable"):
        if abs(cap[on].sum() + cap[p] - share * cap.sum()) < abs(cap[on].sum() - share * cap.sum()):
            on[p] = True
    return on


def prepare(x: Inputs, plants: pd.DataFrame, dates: Iterable[Any], r_max: np.ndarray,
            risk: float = 0.9) -> list[Day]:
    """National numbers -> one `Day` per date for this fleet (daylight slots only)."""
    cap = plants["cap_mw"].to_numpy()
    by_day = x.sp.groupby("date_local").indices
    out = []
    for d in dates:
        ix = by_day[d]
        ix = ix[x.sp["cs_ghi_norm"].to_numpy()[ix] > 0]
        day = x.sp.iloc[ix]
        scale = cap.sum() / day["capacity_known_mw"].to_numpy()
        on = (day["required_mw"] > 0).to_numpy()
        k, sc = ix[on], scale[on]
        starts = pd.DatetimeIndex(day.loc[on, "ts"])
        fc = x.fc.iloc[k]
        avail = fleet.plant_output(day["solar_p50_mw"].to_numpy()[on] * sc, fc, plants)
        solar = None if x.solar is None else x.solar[k] * sc[:, None]
        surplus = None if x.surplus is None else x.surplus[k] * sc[:, None]
        q = al.Request(
            plant_ids=list(plants["plant_id"]), cap=cap,
            price=1000.0 * plants["tariff_lkr_per_kwh"].to_numpy(),
            avail=avail,
            required=day["required_mw"].to_numpy()[on] * sc, r_max=r_max,
            scen=None if solar is None else fleet.plant_output(solar, fc, plants),
            required_scen=None if solar is None or surplus is None else
            al.ceiling_cut(avail, solar, surplus, risk))
        out.append(Day(
            d, starts, q, on,
            fleet.plant_output(day["solar_real_mw"].fillna(0).to_numpy() * scale, x.act.iloc[ix],
                               plants),
            day["observed_mw"].to_numpy() * scale,
            surplus))
    return out


def _scaled(q: al.Request, k: float) -> al.Request:
    return replace(q, required=q.required * k,
                   required_scen=None if q.required_scen is None else q.required_scen * k)


def _plan(q: al.Request, method: str, params: dict[str, Any]) -> al.Allocation:
    return al.allocate(q, method, params)


def simulate(days: list[Day], method: str, params: dict[str, Any], scale: float = 1.0,
             ) -> tuple[dict[str, Any], pd.DataFrame, dict[Any, tuple[al.Request, al.Allocation]]]:
    """Plan every day in order, apply the limits to the real output, and score.

    `scale` multiplies the required cut (equal-safety comparison). Returns (scores, lost revenue per
    day and plant, plans)."""
    q0 = days[0].q
    cap, price = q0.cap, q0.price
    can = q0.r_max > 0                     # fairness is judged among plants that obey limits
    ready: dict[Any, al.Allocation] = {}
    if method.startswith("lp_") and "memory" not in method and len(days) > 10:
        # days do not depend on each other: solve the LPs in parallel
        with ProcessPoolExecutor() as ex:
            qs = [_scaled(d.q, scale) for d in days]
            ready = dict(zip([d.date for d in days],
                             ex.map(partial(_plan, method=method, params=params), qs), strict=True))
    losses: dict[Any, np.ndarray] = {}
    plans: dict[Any, tuple[al.Request, al.Allocation]] = {}
    tot = dict.fromkeys(("planned", "expected"), 0.0)
    energy, made = np.zeros(len(cap)), np.zeros(len(cap))
    slots = missed = relaxed = insufficient = cases = enough = 0
    for day in days:
        start = day.date - pd.Timedelta(days=int(params.get("memory_days", 30)))
        hist = sum((v for k, v in losses.items() if k >= start), np.zeros(len(cap)))
        q = replace(_scaled(day.q, scale), history=hist)
        a = ready.get(day.date) or al.allocate(q, method, params)
        limit = np.full(day.real.shape, 100.0)
        limit[day.on] = a.limit_pct
        lost = day.real - al.output_under(limit, day.real, cap)
        losses[day.date] = (lost * price * al.SLOT_H).sum(axis=0)
        plans[day.date] = (q, a)
        ok = np.isfinite(day.observed)
        slots += int(ok.sum())
        missed += int((day.observed[ok] - lost.sum(axis=1)[ok] > 1e-6).sum())
        relaxed += int(a.relaxed_lkr > 1.0)
        insufficient += int(a.insufficient)
        tot["planned"] += float(a.loss_lkr.sum())
        energy += lost.sum(axis=0) * al.SLOT_H
        made += day.real.sum(axis=0) * al.SLOT_H
        if q.scen is not None and day.scen_surplus is not None:
            cut = q.scen - np.minimum(q.scen, (a.limit_pct / 100 * cap)[:, :, None])
            tot["expected"] += float((cut.mean(axis=2) * price).sum() * al.SLOT_H)
            cases += day.scen_surplus.size
            enough += int((cut.sum(axis=1) >= day.scen_surplus - 1e-6).sum())
    loss = pd.DataFrame.from_dict(losses, orient="index", columns=q0.plant_ids)
    total = loss.sum().to_numpy()
    ratio = al.fairness_ratio(total[can], cap[can])
    daily = [al.jain(al.fairness_ratio(v[can], cap[can])) for v in loss.to_numpy() if v.sum() > 0]
    own = 100 * energy[can] / np.maximum(made[can], 1e-9)
    return {
        "method": method, "planned_mlkr": tot["planned"] / 1e6,
        "expected_mlkr": tot["expected"] / 1e6 if cases else np.nan,
        "lost_mlkr": total.sum() / 1e6,
        "lost_income_pct": 100 * total.sum() / (made * price).sum(), "cut_mwh": energy.sum(),
        "kept_pct": 100 * (1 - energy.sum() / made.sum()),
        "lkr_per_kwh_cut": total.sum() / max(1000 * energy.sum(), 1e-9),
        "jain_per_day": float(np.mean(daily)) if daily else np.nan, "jain_period": al.jain(ratio),
        "ratio_min": ratio.min(), "ratio_max": ratio.max(), "jain_energy": al.jain(own),
        "worst_loss_pct": own.max(),
        "worst_lkr_per_kw": float((total[can] / (1000 * cap[can])).max()),
        "not_covered_pct": 100 * missed / max(slots, 1),
        "scen_covered_pct": 100 * enough / cases if cases else np.nan,
        "band_relaxed_days": relaxed, "insufficient_days": insufficient,
    }, loss, plans


def equal_safety(days: list[Day], method: str, params: dict[str, Any], target: float,
                 first: dict[str, Any], step: float = 0.01, top: float = 3.0,
                 ) -> tuple[float, dict[str, Any]]:
    """Smallest factor on the required cut with not_covered_pct <= target, and its scores.

    Bisection on multiples of `step`; `first` is the result at factor 1. If even `top` is not
    enough, the result at `top` is returned (its not_covered_pct shows it)."""
    lo, hi = 0, round(top / step)
    best = (top, None)
    one = round(1 / step)
    if first["not_covered_pct"] <= target + 1e-9:
        hi, best = one, (1.0, first)
    else:
        lo = one
    while hi - lo > 1:
        mid = (lo + hi) // 2
        r = simulate(days, method, params, mid * step)[0]
        if r["not_covered_pct"] <= target + 1e-9:
            hi, best = mid, (mid * step, r)
        else:
            lo = mid
    k, res = best
    return k, res if res is not None else simulate(days, method, params, top)[0]


def missed_slots(days: list[Day], plans: dict[Any, tuple[al.Request, al.Allocation]],
                 ) -> np.ndarray:
    """Per plan day, the slots in which the observed surplus was larger than the cut delivered."""
    out = []
    for d in days:
        limit = np.full(d.real.shape, 100.0)
        limit[d.on] = plans[d.date][1].limit_pct
        cut = (d.real - al.output_under(limit, d.real, d.q.cap)).sum(axis=1)
        out.append(int((np.nan_to_num(d.observed, nan=-np.inf) - cut > 1e-6).sum()))
    return np.array(out)


def safety_bootstrap(days: list[Day], cfg: dict[str, Any], params: dict[str, Any],
                     target_plans: dict[Any, tuple[al.Request, al.Allocation]],
                     target_loss: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Spread of the equal-safety result when the plan days are resampled.

    Whole weeks are drawn, because forecast errors of neighbouring days are alike. The factor is
    searched again (on a grid) inside every draw, so its own uncertainty is included."""
    ks = np.arange(cfg["factors"][0], cfg["factors"][1] + 1e-9, cfg["factors"][2])
    week = pd.factorize(pd.to_datetime([str(d.date) for d in days]).to_period("W"))[0]
    rng = np.random.default_rng(seed)
    n = week.max() + 1
    # times each day is drawn, draws x days
    w = np.stack([np.bincount(rng.integers(0, n, n), minlength=n)[week]
                  for _ in range(int(cfg["draws"]))]).astype(float)
    goal = w @ missed_slots(days, target_plans)
    base = w @ target_loss.sum(axis=1).to_numpy()
    rows = []
    for m in cfg["methods"]:
        miss, cost = np.empty((len(ks), len(w))), np.empty((len(ks), len(w)))
        for i, k in enumerate(ks):
            _, loss, plans = simulate(days, m, params, float(k))
            miss[i], cost[i] = w @ missed_slots(days, plans), w @ loss.sum(axis=1).to_numpy()
        ok = miss <= goal
        first = np.where(ok.any(axis=0), ok.argmax(axis=0), len(ks) - 1)
        extra = 100 * (cost[first, np.arange(len(w))] / base - 1)
        lo, mid, hi = np.percentile(extra, [5, 50, 95])
        f_lo, f_hi = np.percentile(ks[first], [5, 95])
        rows.append({"method": m, "extra_lost_pct_p5": lo, "extra_lost_pct_p50": mid,
                     "extra_lost_pct_p95": hi, "draws_where_it_loses_more_pct":
                     100 * float((extra > 0).mean()), "factor_p5": f_lo, "factor_p95": f_hi})
    return pd.DataFrame(rows)


def shortfall_table(x: Inputs, c1: dict[str, Any], days: list[Day]) -> pd.DataFrame:
    """Why is the cut larger than all forecast solar? One row per such slot, national MW."""
    if x.solar is None or x.surplus is None:
        return pd.DataFrame()
    dates = {d.date for d in days}
    sp = x.sp
    k = np.flatnonzero(sp["date_local"].isin(dates) & (sp["cs_ghi_norm"] > 0)
                       & (sp["required_mw"] > sp["solar_p50_mw"]))
    g = sp.iloc[k]
    sol, sur = x.solar[k], x.surplus[k]
    floor = g["must_run_mw"].to_numpy() + float(c1["surplus"]["margin_mw"])
    demand = sol + floor[:, None] - sur
    return pd.DataFrame({
        "slot": g["ts"].dt.tz_convert("Asia/Colombo").dt.strftime("%Y-%m-%d %H:%M").to_numpy(),
        "required": g["required_mw"].to_numpy(), "solar P50": g["solar_p50_mw"].to_numpy(),
        "solar P90": np.quantile(sol, 0.9, axis=1), "must-run + margin": floor,
        "demand P10": np.quantile(demand, 0.1, axis=1), "demand P50": np.median(demand, axis=1),
        "demand < must-run + margin, % of scenarios": 100 * (demand < floor[:, None]).mean(axis=1),
        "demand real": g["demand_real_mw"].to_numpy() if "demand_real_mw" in g else np.nan,
        "observed surplus": g["observed_mw"].to_numpy()})


def plan_message(d: Any, starts: pd.DatetimeIndex, issued: pd.Timestamp, q: al.Request,
                 a: al.Allocation, method: str, risk: float) -> dict[str, Any]:
    """One day's draft as `allocation_plan.v1`. `required_mw` is the fleet's part, in MW."""
    ratio = al.fairness_ratio(a.loss_lkr.sum(axis=0), q.cap)
    return {
        "v": 1, "plan_id": f"pl-{d:%Y%m%d}-{method}", "created_at": m3._iso(issued),
        "risk_level": risk, "status": "draft", "method": method,
        "insufficient": a.insufficient,
        "slots": [{"start": m3._iso(s), "required_mw": round(float(q.required[t]), 4),
                   "shortfall_mw": round(float(a.short_mw[t]), 4),
                   "limits": [{"plant_id": p, "limit_pct": float(a.limit_pct[t, i]),
                               "expected_loss_lkr": round(float(a.loss_lkr[t, i]), 2)}
                              for i, p in enumerate(q.plant_ids)]}
                  for t, s in enumerate(starts)],
        "fairness": {"jain_index": round(al.jain(ratio), 4)}}


def controllable_table(sp: pd.DataFrame, shares: list[float]) -> pd.DataFrame:
    """If only part of national solar obeys limits, how often is that enough?"""
    d = sp[(sp["required_mw"] > 0) & (sp["cs_ghi_norm"] > 0)]
    rows = []
    for x in shares:
        bad = d["required_mw"] > x * d["solar_p50_mw"]
        rows.append({"solar under control, %": 100 * x,
                     "slots needing a cut": len(d), "cut not possible, slots": int(bad.sum()),
                     "cut not possible, %": 100 * bad.mean(),
                     "days affected": d.loc[bad, "date_local"].nunique()})
    return pd.DataFrame(rows)


def _control_figure(ctl: pd.DataFrame, marks: list[float], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    x, y = ctl["solar under control, %"], ctl["cut not possible, %"]
    ax.plot(x, y, color=BLUE, lw=2, marker="o", ms=6)
    for r in ctl[x.isin([100 * m for m in marks])].itertuples(index=False):
        ax.annotate(f"{r[0]:.0f} % controlled:\n{r[3]:.1f} % of slots, {r[4]} days", (r[0], r[3]),
                    fontsize=9, color=INK, xytext=(-4, 16) if r[0] < 100 else (12, 50),
                    textcoords="offset points", ha="left" if r[0] < 100 else "right")
    ax.set_ylim(0, None)
    ax.set_xlim(10, 106)
    ax.set_xlabel("share of national solar that obeys limits, %", color=INK)
    ax.set_ylabel("slots where the cut is not possible, %", color=INK)
    ax.set_title("The fewer plants obey limits, the more often the cut cannot be met", loc="left",
                 fontsize=11, color=INK)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _safety_figure(eq: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 0.42 * len(eq) + 1.4), sharey=True)
    for ax, col, title in zip(axes, ("lost_mlkr", "cut_mwh"),
                              ("Lost revenue, million LKR", "Energy cut, MWh"), strict=True):
        ax.barh(eq["method"], eq[col], height=0.6, color=BLUE)
        for i, v in enumerate(eq[col]):
            ax.annotate(f"{v:,.1f}" if v < 1000 else f"{v:,.0f}", (v, i), xytext=(4, 0), color=INK,
                        textcoords="offset points", va="center", fontsize=9)
        ax.set_xlim(0, 1.15 * eq[col].max())
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        _clean(ax, "x")
    axes[0].invert_yaxis()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _clean(ax: Any, grid: str = "both") -> None:
    ax.grid(axis=grid, color="#e4e4e4", lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9)


def _ratio_figure(losses: dict[str, pd.DataFrame], plants: pd.DataFrame, path: Path) -> None:
    order = np.argsort(-plants["cap_mw"].to_numpy())
    fig, axes = plt.subplots(len(losses), 1, figsize=(10, 1.7 * len(losses)), sharex=True,
                             sharey=True)
    for ax, (name, loss) in zip(np.atleast_1d(axes), losses.items(), strict=True):
        r = al.fairness_ratio(loss.sum().to_numpy(), plants["cap_mw"].to_numpy())[order]
        ax.bar(range(len(r)), r, color=BLUE)
        ax.axhline(1, color="black", lw=0.8, ls="--")
        ax.set_title(name, fontsize=9, loc="left")
        ax.grid(axis="y", alpha=0.3)
    ax.set_xticks(range(len(order)), plants["plant_id"].to_numpy()[order], rotation=90, fontsize=7)
    ax.set_xlabel("plant, largest first")
    fig.supylabel("share of lost income / share of capacity (1 = fair)", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# full_shutdown (Jain about 0.1) is left out: it would squeeze the curves; it is in the table
REFERENCE_MARKERS = {"equal_pct": "D", "pro_rata_capacity": "^", "revenue_weighted": "v"}


def _tradeoff_figure(sweep: pd.DataFrame, methods: pd.DataFrame, path: Path) -> None:
    """One panel per swept method: its delta curves (line style = kind of band, each point labelled
    with delta) and the simple methods as grey reference markers, named in the legend."""
    swept = list(sweep["method"].unique())
    fig, axes = plt.subplots(1, len(swept), figsize=(6 * len(swept), 5), sharey=True,
                             squeeze=False)
    ref = methods[methods["method"].isin(REFERENCE_MARKERS)]
    style = {"absolute": ("o", "-", (5, 4)), "relative": ("s", "--", (5, -10))}
    for ax, meth, color in zip(axes[0], swept, (BLUE, ORANGE, MUTED), strict=False):
        for mode, g in sweep[sweep["method"] == meth].groupby("band", sort=False):
            marker, ls, off = style.get(str(mode), ("^", ":", (5, 4)))
            ax.plot(g["jain_period"], g["lost_mlkr"], marker=marker, ls=ls, color=color, lw=2,
                    label=f"{mode} band")
            for r in g.itertuples():
                ax.annotate(f"{r.delta:g}", (r.jain_period, r.lost_mlkr), fontsize=7, color=INK,
                            xytext=off, textcoords="offset points")
        for r in ref.itertuples():
            ax.scatter(r.jain_period, r.lost_mlkr, marker=REFERENCE_MARKERS[str(r.method)], s=55,
                       color=MUTED, edgecolor="white", linewidth=1, zorder=3, label=r.method)
        ax.set_title(f"{meth}: delta from tight to loose", fontsize=10)
        ax.set_xlabel("Jain's index over the whole period (1 = equal)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, frameon=False, loc="best")
    axes[0][0].set_ylabel("lost revenue, million LKR (fleet)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def risk_table(x: Inputs, plants: pd.DataFrame, dates: list[Any], params: dict[str, Any],
               levels: list[float], methods: list[str]) -> pd.DataFrame:
    """The same plan days with the cut sized at other risk levels (M7 ablation).

    The surplus run stores the surplus quantile at each level of `surplus.risk_sweep` (column
    `risk_<r>`), so no forecast is run again: `required_mw` is that quantile floored at 0, and the
    90 % ceiling rule of lp_fair_scenario uses the same level. Plan days do not change (they come
    from the P50 surplus)."""
    r_max = np.full(len(plants), float(params["r_max"]))
    rows = []
    for r in levels:
        col = f"risk_{float(r):g}"
        if col not in x.sp:
            raise KeyError(f"{col} missing: add {r:g} to surplus.risk_sweep and rerun the surplus")
        sp = x.sp.assign(required_mw=x.sp[col].clip(lower=0.0))
        days = prepare(replace(x, sp=sp), plants, dates, r_max, float(r))
        for m in methods:
            res, _, _ = simulate(days, m, params)
            rows.append({"risk_level": float(r), **res})
    return pd.DataFrame(rows)


def _risk_section(x: Inputs, plants: pd.DataFrame, dates: list[Any], params: dict[str, Any],
                  rs: dict[str, Any], risk: float, out: Path) -> list[str]:
    tab = risk_table(x, plants, dates, params, list(rs["levels"]), list(rs["methods"]))
    tab.to_csv(out / "risk_levels.csv", index=False)
    _risk_figure(tab, risk, out / "risk_levels.png")
    cols = ["risk_level", "method", "lost_mlkr", "cut_mwh", "not_covered_pct",
            "scen_covered_pct", "jain_period", "worst_loss_pct", "insufficient_days"]
    return ["## Risk level of the cut (ablation)", "",
            f"The cut is sized to cover a share of the forecast scenarios (main case "
            f"{100 * risk:.0f} %). A higher level cuts more: less risk that the grid still has too "
            "much solar, more lost revenue. Same plan days and same forecasts for every level.", "",
            _md(tab[cols]), "", "![risk levels](risk_levels.png)", ""]


def _risk_figure(tab: pd.DataFrame, main: float, path: Path) -> None:
    """Lost revenue against the share of slots the plan does not cover, one line per method."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    colors, first = (BLUE, ORANGE, MUTED, INK), True
    for (meth, g), color in zip(tab.groupby("method", sort=False), colors, strict=False):
        g = g.sort_values("risk_level")
        ax.plot(g["not_covered_pct"], g["lost_mlkr"], marker="o", ms=8, lw=2, color=color,
                label=meth)
        if first:      # the levels sit at the same place for every method: name them once
            for r in g.itertuples():
                ax.annotate(f"risk {100 * r.risk_level:.0f} %"
                            + (" (main)" if r.risk_level == main else ""),
                            (r.not_covered_pct, r.lost_mlkr), fontsize=8, color=INK,
                            xytext=(-10, -14), textcoords="offset points", ha="right")
        first = False
    ax.set_xlabel("slots where the plan does not cover the real surplus, %")
    ax.set_ylabel("lost revenue, million LKR (fleet)")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _share_tables(x: Inputs, dates: list[Any], cfg: dict[str, Any], params: dict[str, Any],
                  risk: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sensitivity cases: (other fleet, only part of the solar obeys limits)."""
    fl, ct = [], []
    r_max = float(params["r_max"])
    cases = cfg["sensitivity"]
    for table in cases["fleets"]:
        plants = fleet.load(table)
        days = prepare(x, plants, dates, np.full(len(plants), r_max), risk)
        res = {m: simulate(days, m, params)[0] for m in cases["methods"]}
        target = res[cfg["equal_safety"]["target"]]["not_covered_pct"]
        for m, r in res.items():
            k, e = equal_safety(days, m, params, target, r)
            fl.append({"fleet": table, **r, "equal_safety_factor": k,
                       "equal_safety_lost_mlkr": e["lost_mlkr"],
                       "equal_safety_cut_mwh": e["cut_mwh"]})
    plants = fleet.load()
    for share in cases["controllable"]:
        on = controllable(plants, share)
        days = prepare(x, plants, dates, np.where(on, r_max, 0.0), risk)
        real = 100 * plants.loc[on, "cap_mw"].sum() / plants["cap_mw"].sum()
        for m in cases["methods"]:
            ct.append({"controlled, % of capacity": real, "plants": int(on.sum()),
                       **simulate(days, m, params)[0]})
    return pd.DataFrame(fl), pd.DataFrame(ct)


SENS_COLS = ["method", "lost_mlkr", "cut_mwh", "not_covered_pct", "jain_period", "jain_energy",
             "worst_loss_pct", "worst_lkr_per_kw", "band_relaxed_days", "insufficient_days"]


def run(cfg: dict[str, Any], name: str) -> Path:
    c1 = settings.load()
    params = {**c1["allocation"], **cfg.get("allocation", {})}
    out = settings.OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    runs = settings.derived_dir().parent / "c1" / "runs"
    (runs / name).mkdir(parents=True, exist_ok=True)

    x = load_inputs(cfg, c1)
    sp, plants = x.sp, fleet.load()
    table_days = m3.day_table(sp, int(c1["surplus"]["flag_min_slots"]))
    table_days = table_days[table_days[cfg["plan_on"]] & ~table_days["outage"]
                            & ~table_days["data_gap"]]
    dates = list(table_days["date_local"])
    risk = float(c1["surplus"]["risk_level"])
    days = prepare(x, plants, dates, np.full(len(plants), float(params["r_max"])), risk)

    ground = plants["type"] == "ground"
    lines = ["# C1 fair allocation (M4)", "",
             DEFINITIONS.format(n=len(plants), mw=plants["cap_mw"].sum(), risk=100 * risk,
                                paths=0 if x.solar is None else x.solar.shape[1],
                                ground=100 * plants.loc[ground, "cap_mw"].sum()
                                / plants["cap_mw"].sum(), level=cfg["plan_on"].replace("_", " ")),
             f"{len(days)} plan days.", ""]

    rows, losses, plans = [], {}, {}
    for meth in cfg["methods"]:
        r, losses[meth], plans[meth] = simulate(days, meth, params)
        rows.append(r)
    by_method = {r["method"]: r for r in rows}
    for v in cfg.get("variants", []):
        r, _, _ = simulate(days, v["method"], {**params, **v})
        rows.append({**r, "method": v.get("label") or
                     f"{v['method']} ({v['delta_mode']} {v['delta']:g})"})
    table = pd.DataFrame(rows)
    table.to_csv(out / "methods.csv", index=False)
    pd.concat(losses, names=["method", "day"]).to_csv(out / "loss_per_plant_day.csv")
    money = ["method", "planned_mlkr", "expected_mlkr", "lost_mlkr", "lost_income_pct", "cut_mwh",
             "kept_pct", "lkr_per_kwh_cut", "not_covered_pct", "scen_covered_pct",
             "insufficient_days"]
    fair = ["method", "jain_per_day", "jain_period", "ratio_min", "ratio_max", "jain_energy",
            "worst_loss_pct", "worst_lkr_per_kw", "band_relaxed_days"]
    lines += [f"## Methods compared (band {params['delta']:g}, {params['delta_mode']})", "",
              "Money and safety:", "", _md(table[money]), "", "Fairness:", "", _md(table[fair]), "",
              "![fairness per plant](fairness_ratio.png)", ""]
    _ratio_figure(losses, plants, out / "fairness_ratio.png")

    target_method = cfg["equal_safety"]["target"]
    target = by_method[target_method]["not_covered_pct"]
    eq = []
    for meth in cfg["methods"]:
        k, r = equal_safety(days, meth, params, target, by_method[meth]) \
            if meth != target_method else (1.0, by_method[meth])
        eq.append({**r, "cut_factor": k})
    eqt = pd.DataFrame(eq)[["method", "cut_factor", "not_covered_pct", "lost_mlkr", "cut_mwh",
                            "jain_period", "jain_energy", "worst_loss_pct"]]
    eqt.to_csv(out / "equal_safety.csv", index=False)
    _safety_figure(eqt, out / "equal_safety.png")
    lines += ["## Same safety for every method", "",
              f"Each method's required cut is multiplied by the smallest factor (steps of 0.01) "
              f"that gives at most the not-covered share of `{target_method}` ({target:.2f} %). "
              "The factor is found on the test days themselves, so it is a fair way to compare, "
              "not a setting to use in operation.", "", _md(eqt), "",
              "![equal safety](equal_safety.png)", ""]
    boot = safety_bootstrap(days, cfg["equal_safety"]["bootstrap"], params, plans[target_method],
                            losses[target_method], int(cfg["seed"]))
    boot.to_csv(out / "equal_safety_bootstrap.csv", index=False)
    n_miss = int((missed_slots(days, plans[target_method]) > 0).sum())
    lines += [f"**How sure is this?** Only {n_miss} of the {len(days)} plan days have a slot that "
              f"`{target_method}` does not cover, so the factors rest on few days. The table draws "
              "whole weeks again at random (2,000 times), finds the factor again each time and "
              f"gives the extra lost revenue compared with `{target_method}` (P5, middle, P95).",
              "", _md(boot), ""]

    sweep_methods = list(cfg.get("sweep_methods", ["lp_fair"]))
    sw = []
    for meth in sweep_methods:
        for mode, deltas in cfg["sweep"].items():
            for d in deltas:
                r, _, _ = simulate(days, meth, {**params, "delta": d, "delta_mode": mode})
                sw.append({"band": mode, "delta": d, **r})
    sweep = pd.DataFrame(sw)
    sweep.to_csv(out / "delta_sweep.csv", index=False)
    _tradeoff_figure(sweep, table, out / "tradeoff.png")
    lines += [f"## Fairness against lost revenue ({', '.join(sweep_methods)})", "",
              "`absolute`: a plant's share of the loss may differ from its capacity share by delta "
              "share points. `relative`: by delta x its own capacity share.", "",
              _md(sweep[["method", "band", "delta", *SENS_COLS[1:]]]), "",
              "The figure shows each method as planned, not at equal safety (table above). "
              "full_shutdown is left out of it (Jain far to the left; see the methods table).", "",
              "![trade-off](tradeoff.png)", ""]

    if cfg.get("risk_sweep"):
        lines += _risk_section(x, plants, dates, params, cfg["risk_sweep"], risk, out)

    fl, ct = _share_tables(x, dates, cfg, params, risk)
    fl.to_csv(out / "sensitivity_fleet.csv", index=False)
    ct.to_csv(out / "sensitivity_controllable.csv", index=False)
    lines += ["## Sensitivity: a rooftop-heavy fleet", ""]
    for t in fl["fleet"].unique():
        f = fleet.load(t)
        roof = f.loc[f["type"] == "rooftop", "cap_mw"].sum() / f["cap_mw"].sum()
        lines.append(f"- `{t}`: {len(f)} plants, {f['cap_mw'].sum():.1f} MW, "
                     f"{100 * roof:.0f} % rooftop")
    lines += ["", "Money is comparable within a fleet, not between fleets (different size). The "
              "last three columns repeat the equal-safety comparison inside each fleet.", "",
              _md(fl[["fleet", *SENS_COLS, "equal_safety_factor", "equal_safety_lost_mlkr",
                      "equal_safety_cut_mwh"]]), "",
              "## Sensitivity: only part of the solar obeys limits", "",
              "Same fleet, but only the largest plants, up to the share shown, take limits; the "
              "country needs the same cut. Fairness is judged among the plants that take limits. "
              "The main case is 100 %.", "",
              _md(ct[["controlled, % of capacity", "plants", *SENS_COLS]]), ""]
    ctl = controllable_table(sp[~sp["outage"] & ~sp["data_gap"]], cfg["controllable_shares"])
    ctl.to_csv(out / "controllable_share.csv", index=False)
    marks = [*cfg["sensitivity"]["controllable"], 1.0]
    _control_figure(ctl, marks, out / "controllable_share.png")
    lines += ["National numbers, all forecast days with a required cut: how often is the cut "
              "larger than the solar under control?", "",
              "![solar under control](controllable_share.png)", "",
              "Values: `controllable_share.csv`.", ""]

    sh = shortfall_table(x, c1, days)
    if len(sh):
        sh.to_csv(out / "shortfall_slots.csv", index=False)
        lines += ["## Slots where the cut is larger than all forecast solar (national MW)", "",
                  "These days get a best-effort plan: every plant at 0 % in these slots, "
                  "`insufficient: true`, and the missing MW in `shortfall_mw`.", "", _md(sh), "",
                  SHORTFALL_TEXT,
                  SHORTFALL_DIAGNOSIS if cfg.get("shortfall_diagnosis") else "", ""]

    pub = cfg["publish"]
    issued = sp.drop_duplicates("date_local").set_index("date_local")["issue_time"]
    with (runs / name / "plans.allocation_plan.v1.jsonl").open("w") as fh, \
            (out / "explanations.md").open("w") as ex:
        for day in days:
            q, a = plans[pub][day.date]
            msg = plan_message(day.date, day.starts, issued[day.date], q, a, pub, risk)
            fh.write(json.dumps(msg, separators=(",", ":")) + "\n")
            why = al.explain(q, a, plants, day.starts, METHOD_TEXT[pub])
            note = [f"**Insufficient:** in {int((a.short_mw > al.TOL_MW).sum())} slots the cut is "
                    f"larger than all solar in the fleet; at most {a.short_mw.max():.2f} MW is "
                    "missing.", ""] if a.insufficient else []
            ex.write(f"## {day.date}\n\n" + "\n".join([*note, *(f"- {w}" for w in why)]) + "\n\n")
            if str(day.date) == str(cfg["example_day"]):
                lines += [f"## Example: {day.date}, method {pub}", "",
                          *[f"- {w}" for w in why[:15]], "",
                          "All plants and days: `explanations.md`.", ""]
    lines += [f"{len(days)} draft plans ({pub}) written as `allocation_plan.v1` to "
              f"`data/c1/runs/{name}/plans.allocation_plan.v1.jsonl`.", ""]
    report = out / "report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report
