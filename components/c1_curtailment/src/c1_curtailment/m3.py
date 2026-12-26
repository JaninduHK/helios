"""Milestone M3: calibration report, surplus per slot, event backtests.

Called by `run.run_backtest` when the experiment config has a `surplus:` section. Inputs are the
backtest `Result`s per (target, mode); outputs are report lines, CSVs, one figure per event and
the day-ahead surplus as `forecast.v1` messages plus whole-day scenario paths as
`forecast_scenarios.v1` messages (JSON lines).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

from c1_curtailment import backtest, metrics, surplus
from c1_curtailment.backtest import CAL_SUFFIX, Result

SURPLUS_DEFINITIONS = """\
### How the surplus is built

- `surplus = solar + must_run - demand + margin` (MW). Solar and demand are the calibrated
  forecasts named in the config; the margin is a reserve, so it makes the cut larger.
- **must_run**: the 5th percentile of non-solar generation (total demand - solar) between 10:00
  and 14:00 local, over the 12 months before each test month, for that month's season (scope.md
  §6). Recomputed every month from training data only.
- **Scenarios**: {n} joint draws. Each forecast's P10/P50/P90 becomes a split normal (normal curve
  through P50, spread below set by P10, above by P90; solar cut at 0). Solar and demand errors are
  linked by a Gaussian copula (correlation `rho`). Day-ahead draws are **whole-day paths**: errors
  follow an AR(1) from slot to slot (`phi`). Both are measured on the calibration window.
- **curtail_prob** = share of scenarios with surplus > 0. **required_mw** = the {risk:g} quantile
  of the scenarios, at least 0: the cut that covers {risk_pct:.0f} out of 100 scenarios.
- **Two warning levels**, each needing at least {slots} consecutive daylight slots. Both are fixed
  by definition, not tuned: **watch** = required_mw > 0 (risk level {risk:g}); **cut likely** =
  P50 surplus > 0. The size of the cut is required_mw at both levels.
- **Main yardstick: the known event list** (scope.md §7).
- **Secondary yardstick: observed surplus** = `must_run - (non_solar - missing_rooftop) + margin`,
  where `missing_rooftop` = our weather-based rooftop estimate minus PUCSL's series, counted
  only in slots where that shortfall exceeds {addback:g} x the estimate's nMAE; same rule every day.
  `observed_raw` leaves it out. Both are partly circular: they use the same must_run as the
  forecast, and our own rooftop estimate (scope.md §6).
- **violation_pct**: daytime slots where the observed surplus exceeded `required_mw`.
- **brier**: mean squared gap between curtail_prob and "observed surplus > 0" (0 is perfect).
"""


def _md(df: pd.DataFrame) -> str:
    return df.round(3).to_markdown(index=False)


def calibration_section(results: dict[tuple[str, str], Result], cfg: dict[str, Any],
                        out: Path) -> list[str]:
    """Coverage before/after calibration, on the calibration window and on the test months."""
    rows = []
    for (target, mode), r in results.items():
        if r.calib_report.empty:
            continue
        rep = r.calib_report.assign(target=target, mode=mode)
        rep.to_csv(out / f"calibration_{target}_{mode}.csv", index=False)
        rep["model"] = rep["model"] + np.where(rep.get("part", "all") == "all", "",
                                               " (" + rep.get("part", "").astype(str) + ")")
        g = rep.groupby("model").agg(
            updates=("model", "size"), n_calib_mean=("n_calib", "mean"),
            calib_raw=("cover80_calib_raw", "mean"), calib_cal=("cover80_calib_cal", "mean"),
            calib_cal_min=("cover80_calib_cal", "min"), calib_cal_max=("cover80_calib_cal", "max"))
        if "tail_lo" in rep:
            g["aci_tail_lo"] = rep.groupby("model")["tail_lo"].mean()
            g["aci_tail_hi"] = rep.groupby("model")["tail_hi"].mean()
        rows.append(g.reset_index().assign(target=target, mode=mode))
    if not rows:
        return []
    t = pd.concat(rows, ignore_index=True)
    t = t[["target", "mode", "model", *[c for c in t.columns if c not in
                                         ("target", "mode", "model")]]]
    t = t[t["n_calib_mean"] > 0]
    t.to_csv(out / "calibration_summary.csv", index=False)
    c = cfg["calibration"]
    how = ("recalibrated every issue day on the last "
           f"{c.get('window_days', 60)} days of out-of-sample errors"
           if c.get("update") == "daily" else "calibrated once per month on the 60 days before it")
    aci = (f" With adaptive conformal (step {c['aci_gamma']}) the tail levels actually used move "
           "with recent misses, except misses on curtailment days; `aci_tail_lo/hi` is their mean "
           "(nominal 0.1 each)."
           if float(c.get("aci_gamma", 0)) > 0 else "")
    return ["## Calibration", "",
            "Conformal (CQR, each tail separately), per local hour (intraday: per hour and lead "
            f"band; demand: workdays and rest days apart), {how}.{aci}", "",
            "`calib_cal` = P10-P90 coverage % on the calibration window at the nominal levels "
            "(acceptance: 80 +/- 3), mean and min/max over all updates. `calib_raw` = before "
            "calibration. **Test coverage** (the honest number) is `cover80_pct` of the `+cal` "
            "rows in the tables above. Intraday persistence can stay above 80 %: its errors are "
            "one-sided at long leads, and a range must contain its own P50.", "", _md(t), ""]


def band_section(results: dict[tuple[str, str], Result], models: dict[str, dict[str, str]],
                 out: Path) -> list[str]:
    """Width and coverage of the ranges that feed the surplus: by hour, day type, lead band."""
    lines = ["### Range width and coverage of the forecasts that feed the surplus", "",
             "Normal test days. Width = mean P90 - P10, % of installed capacity (solar) or of mean "
             "demand (demand). Coverage target 80 %.", ""]
    allrows = []
    for (target, mode), r in results.items():
        if mode not in models:
            continue
        m = models[mode][target] + CAL_SUFFIX
        for by in ("day_kind", "lead_band", "hour_local"):
            if by == "lead_band" and mode != "intraday":
                continue
            t = metrics.table(r.test, [m], by=by)
            t = t.rename(columns={by: "group"}).assign(by=by, target=target, mode=mode)
            allrows.append(t[["target", "mode", "by", "group", "n", "cover80_pct",
                              "width80_pct"]])
    t = pd.concat(allrows, ignore_index=True)
    t.to_csv(out / "range_width_coverage.csv", index=False)
    for by, label in (("day_kind", "day type"), ("lead_band", "intraday lead band"),
                      ("hour_local", "local hour")):
        g = t[t["by"] == by].copy()
        g["col"] = g["target"] + " " + g["mode"]
        w = g.pivot(index="group", columns="col", values=["cover80_pct", "width80_pct"])
        w.columns = [f"{b}: {'cover' if a.startswith('cover') else 'width'}" for a, b in w.columns]
        w = w[sorted(w.columns)].round(1).reset_index(names=label)
        lines += [f"By {label}:", "", w.to_markdown(index=False), ""]
    return lines


def _first_issue(test: pd.DataFrame) -> dict[pd.Timestamp, pd.Timestamp]:
    m = surplus.month_start(test["ts"])
    return test.groupby(m)["issue_time"].min().to_dict()


def build_mode(st: pd.DataFrame, res_s: Result, res_d: Result, scfg: dict[str, Any],
               mode: str, seed: int, paths: dict[str, np.ndarray] | None = None,
               ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(surplus rows, monthly must_run / rho / phi) for one mode."""
    models = scfg["models"][mode]
    s_raw, d_raw = models["solar"], models["demand"]
    fi = _first_issue(res_s.test)
    must = {m: surplus.must_run_mw(st, fi[m], m, scfg["must_run"]) for m in fi}
    rho_cfg, phi_cfg = scfg.get("correlation", "estimate"), scfg.get("slot_ar1", "estimate")
    dep: dict[pd.Timestamp, surplus.Dependence] = {}
    for m in fi:
        d = surplus.Dependence()
        has = not res_s.calib.empty
        cs = res_s.calib[res_s.calib["month"] == m] if has else pd.DataFrame()
        cd = res_d.calib[res_d.calib["month"] == m] if has else pd.DataFrame()
        if rho_cfg != "estimate":
            d.rho = float(rho_cfg)
        elif has:
            d.rho = surplus.estimate_rho(cs, cd, s_raw, d_raw, "q0.1", "q0.9")
        if mode == "day_ahead":
            if phi_cfg != "estimate":
                d.phi_solar = d.phi_demand = float(phi_cfg)
            elif has:
                d.phi_solar = surplus.estimate_phi(cs, s_raw, "q0.1", "q0.9")
                d.phi_demand = surplus.estimate_phi(cd, d_raw, "q0.1", "q0.9")
        dep[m] = d
    sp = surplus.build(res_s.test, res_d.test, st, scfg, s_raw + CAL_SUFFIX, d_raw + CAL_SUFFIX,
                       dep, must, seed, paths)
    info = pd.DataFrame([{"month": m.tz_convert("Asia/Colombo").strftime("%Y-%m"),
                          "must_run_mw": must[m], "rho": dep[m].rho,
                          "phi_solar": dep[m].phi_solar, "phi_demand": dep[m].phi_demand}
                         for m in sorted(fi)])
    return sp, info


def _daytime(df: pd.DataFrame) -> pd.Series:
    return df["cs_ghi_norm"] > 0.05


def score(sp: pd.DataFrame) -> dict[str, float]:
    d = sp[_daytime(sp) & sp["surplus_p50"].notna() & sp["observed_mw"].notna()]
    if d.empty:
        return {}
    pos = (d["observed_mw"] > 0).astype(float)
    exceed = (d["observed_mw"] - d["required_mw"]).clip(lower=0)
    viol = exceed > 0
    return {"n": len(d), "observed_pos_pct": 100 * pos.mean(),
            "observed_raw_pos_pct": 100 * (d["observed_raw_mw"] > 0).mean(),
            "flag_slots_pct": 100 * (d["required_mw"] > 0).mean(),
            "mean_prob": d["curtail_prob"].mean(),
            "brier": float(((d["curtail_prob"] - pos) ** 2).mean()),
            "violation_pct": 100 * viol.mean(),
            "mean_exceed_mw": float(exceed[viol].mean()) if viol.any() else 0.0,
            "mean_required_mw_when_cut": float(d.loc[d["required_mw"] > 0,
                                                     "required_mw"].mean())
            if (d["required_mw"] > 0).any() else 0.0}


def _groups(sp: pd.DataFrame) -> dict[str, pd.DataFrame]:
    bad = sp["outage"].astype(bool) | sp["data_gap"].astype(bool)
    curt = sp["curtailment"].astype(bool)
    return {"normal days": sp[~bad & ~curt], "cut days (no blackout)": sp[~bad & curt]}


def longest_run(b: pd.Series) -> int:
    """Length of the longest run of True."""
    x = b.to_numpy(dtype=bool)
    best = cur = 0
    for v in x:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def daylight(sp: pd.DataFrame) -> pd.DataFrame:
    d = sp[_daytime(sp)].sort_values("ts").copy()
    d["date_local"] = d["ts"].dt.tz_convert("Asia/Colombo").dt.date
    return d


def day_table(sp: pd.DataFrame, min_slots: int) -> pd.DataFrame:
    """One row per local target day (day-ahead). watch = required_mw > 0, cut_likely = P50
    surplus > 0, observed_flag = observed surplus > 0, each for >= min_slots consecutive daylight
    slots."""
    d = daylight(sp)
    g = d.groupby("date_local")
    t = pd.DataFrame({
        "event": g["event"].first(),
        "curtailment": g["curtailment"].max().astype(bool),
        "outage": g["outage"].max().astype(bool),
        "data_gap": g["data_gap"].max().astype(bool),
        "max_prob": g["curtail_prob"].max(),
        "watch": (d["required_mw"] > 0).groupby(d["date_local"]).apply(longest_run) >= min_slots,
        "cut_likely": (d["surplus_p50"] > 0).groupby(d["date_local"]).apply(longest_run)
        >= min_slots,
        "peak_required_mw": g["required_mw"].max(),
        "required_mwh": g["required_mw"].sum() * 0.25,
        "peak_observed_mw": g["observed_mw"].max(),
        "observed_flag": (d["observed_mw"] > 0).groupby(d["date_local"]).apply(longest_run)
        >= min_slots,
        "observed_raw_flag": (d["observed_raw_mw"] > 0).groupby(d["date_local"]).apply(longest_run)
        >= min_slots,
    })
    return t.reset_index()


def level_rates(days: pd.DataFrame) -> dict[str, float]:
    """Hit rate on known cut days and false alarms on normal days, for both warning levels."""
    bad = days["outage"] | days["data_gap"]
    cut, normal = days[days["curtailment"] & ~bad], days[~days["curtailment"] & ~bad]
    out: dict[str, float] = {"cut_days": len(cut), "normal_days": len(normal)}
    for lvl in ("watch", "cut_likely"):
        out[f"{lvl}_hits"] = int(cut[lvl].sum())
        out[f"{lvl}_hit_pct"] = 100 * cut[lvl].mean()
        out[f"{lvl}_events_hit"] = int(cut.groupby("event")[lvl].any().sum())
        out[f"{lvl}_false"] = int(normal[lvl].sum())
        out[f"{lvl}_false_pct"] = 100 * normal[lvl].mean()
    return out


def threshold_sweep(sp: pd.DataFrame, scfg: dict[str, Any]) -> pd.DataFrame:
    """Hit rate on known cut days and false alarms on normal days, changing one setting at a time
    (risk level, smallest cut that counts, consecutive slots) around the configured rule."""
    risk0, k0 = float(scfg["risk_level"]), int(scfg["flag_min_slots"])
    d = daylight(sp)
    g = d.groupby("date_local")[["curtailment", "outage", "data_gap"]].max().astype(bool)
    cut_day = g["curtailment"] & ~g["outage"] & ~g["data_gap"]
    normal = ~g["curtailment"] & ~g["outage"] & ~g["data_gap"]
    ev = d.groupby("date_local")["event"].first()
    cases = [("risk level", r, 0.0, k0) for r in scfg["risk_sweep"]]
    cases += [("smallest cut, MW", risk0, float(mw), k0) for mw in scfg["flag_mw_sweep"]]
    cases += [("consecutive slots", risk0, 0.0, int(k)) for k in scfg["flag_slots_sweep"]]
    rows = []
    for what, risk, mw, k in cases:
        col = d["required_mw"] if risk == risk0 else d[f"risk_{risk:g}"]
        f = (col > mw).groupby(d["date_local"]).apply(longest_run) >= k
        rows.append({"changed": what, "risk": risk, "min_mw": mw, "min_slots": k,
                     "cut_days_hit": int(f[cut_day].sum()), "cut_days": int(cut_day.sum()),
                     "hit_pct": 100 * f[cut_day].mean(),
                     "events_hit": int(f[cut_day].groupby(ev[cut_day]).any().sum()),
                     "events": int(ev[cut_day].nunique()),
                     "false_alarm_pct": 100 * f[normal].mean(), "normal_days": int(normal.sum())})
    return pd.DataFrame(rows)


def proposal_checks(st: pd.DataFrame, results: dict[tuple[str, str], Result],
                    sp: pd.DataFrame, scfg: dict[str, Any], seed: int) -> pd.DataFrame:
    """Do the remaining scope.md §8 proposals hold? Tolerances are fixed here, not fitted.

    Tails: actuals below/above the split normal's outer and inner quantiles. Scenario count:
    the configured number of draws against 5000. Copula: coverage of solar - demand
    with and without the link."""
    rows: list[dict[str, Any]] = []

    def add(proposal: str, check: str, value: float, want: str, ok: bool) -> None:
        rows.append({"proposal": proposal, "check": check, "value": value, "target": want,
                     "holds": "yes" if ok else "NO"})

    for target in ("solar", "demand"):
        m = scfg["models"]["day_ahead"][target] + CAL_SUFFIX
        d = metrics.scored_rows(results[(target, "day_ahead")].test)
        z = surplus.normal_scores(*(d[c].to_numpy() for c in
                                    ("y", f"{m}__q0.1", m, f"{m}__q0.9")))
        for lo, want, tol in ((0.25, 50, 5), (0.05, 90, 3), (0.02, 96, 3)):
            k = norm.ppf(1 - lo)
            v = 100 * float(np.mean(np.abs(z[~np.isnan(z)]) <= k))
            add("tails (split normal)", f"{target}: inside P{100 * lo:g}-P{100 * (1 - lo):g}, %",
                v, f"{want} +/- {tol}", abs(v - want) <= tol)
    slots = int(scfg["flag_min_slots"])
    count = f"{int(scfg.get('n_scenarios', 200))} scenarios"
    res = results[("solar", "day_ahead")], results[("demand", "day_ahead")]
    big, _ = build_mode(st, *res, {**scfg, "n_scenarios": 5000}, "day_ahead", seed + 1)
    light = _daytime(sp) & ((sp["required_mw"] > 0) | (big["required_mw"] > 0))
    diff = float((sp["required_mw"] - big["required_mw"])[light].abs().mean())
    add(count, "required_mw vs 5000 draws, mean gap, MW", diff, "<= 25", diff <= 25)
    a, b = day_table(sp, slots), day_table(big, slots)
    for lvl in ("watch", "cut_likely"):
        v = 100 * float((a[lvl] == b[lvl]).mean())
        add(count, f"{lvl}: same answer as 5000 draws, % of days", v, ">= 95", v >= 95)
    none, _ = build_mode(st, *res, {**scfg, "correlation": 0.0, "n_scenarios": 5000},
                         "day_ahead", seed + 1)
    cov = {}
    for name, x in (("with link", big), ("without link", none)):
        d = _groups(x)["normal days"]
        d = d[_daytime(d) & d["observed_raw_mw"].notna()]
        cov[name] = 100 * float(d["observed_raw_mw"].between(d["surplus_p10"],
                                                            d["surplus_p90"]).mean())
    v = cov["with link"]
    add("copula link", "solar - demand inside P10-P90 (daylight), with link, %", v, "80 +/- 3",
        abs(v - 80) <= 3)
    add("copula link", "the same without the link, %", cov["without link"],
        "further from 80 than with link", abs(cov["without link"] - 80) >= abs(v - 80))
    return pd.DataFrame(rows)


def path_check(sp: pd.DataFrame, sp_ind_paths: dict[str, np.ndarray],
               paths: dict[str, np.ndarray], st: pd.DataFrame) -> pd.DataFrame:
    """Do daily totals of the paths cover actual daily totals? AR(1) paths vs independent slots."""
    ok_rows = ~(sp["outage"].astype(bool) | sp["curtailment"].astype(bool)
                | sp["data_gap"].astype(bool))
    r = st.reindex(pd.DatetimeIndex(sp["ts"]))
    rows = []
    for target, col in (("solar", "solar_mw"), ("demand", "demand_mw")):
        y = pd.Series(r[col].to_numpy(), index=sp.index)
        use = ok_rows & y.notna() & sp["surplus_p50"].notna()
        day = sp.loc[use, "issue_time"]
        full = day.map(day.value_counts()) == 96
        idx = day.index[full]
        actual = y.loc[idx].groupby(day.loc[idx]).sum() * 0.25
        for name, p in (("AR(1) paths", paths), ("independent slots", sp_ind_paths)):
            tot = pd.DataFrame(p[target][idx]).groupby(day.loc[idx].to_numpy()).sum() * 0.25
            lo, hi = tot.quantile(0.1, axis=1), tot.quantile(0.9, axis=1)
            inside = (actual.to_numpy() >= lo.to_numpy()) & (actual.to_numpy() <= hi.to_numpy())
            rows.append({"daily total": target, "draws": name, "days": len(actual),
                         "inside_p10_p90_pct": 100 * inside.mean(),
                         "mean_width_mwh": float((hi - lo).mean())})
    return pd.DataFrame(rows)


def event_figure(sp: pd.DataFrame, name: str, days: list[Any], pad: int, path: Path,
                 title: str) -> bool:
    lo = pd.Timestamp(min(days)) - pd.Timedelta(days=pad)
    hi = pd.Timestamp(max(days)) + pd.Timedelta(days=pad + 1)
    loc = sp["ts"].dt.tz_convert("Asia/Colombo").dt.tz_localize(None)
    w = sp[(loc >= lo) & (loc < hi)].assign(t=loc)
    if w.empty:
        return False
    w = w.sort_values("t")
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(11, 6), sharex=True,
                                 gridspec_kw={"height_ratios": [3, 1]})
    for dd in days:
        for a in (ax, bx):
            a.axvspan(pd.Timestamp(dd), pd.Timestamp(dd) + pd.Timedelta(days=1), color="#f2c14e",
                      alpha=0.18, lw=0)
    ax.fill_between(w["t"], w["surplus_p10"], w["surplus_p90"], color="#4c78a8", alpha=0.25,
                    lw=0, label="forecast surplus P10-P90")
    ax.plot(w["t"], w["surplus_p50"], color="#4c78a8", lw=1, label="forecast surplus P50")
    ax.plot(w["t"], w["required_mw"], color="#e45756", lw=1.4, label="required cut (risk level)")
    ax.plot(w["t"], w["observed_mw"], color="k", lw=1, ls="--",
            label="observed surplus (secondary yardstick)")
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("MW")
    ax.set_ylim(bottom=max(-2500, float(np.nanmin(w["surplus_p10"])) - 100))
    ax.legend(fontsize=7, loc="lower left", ncol=2)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    bx.plot(w["t"], w["curtail_prob"], color="#54a24b", lw=1.2)
    bx.set_ylim(0, 1.02)
    bx.set_ylabel("curtail prob")
    bx.grid(alpha=0.3)
    bx.set_xlabel("Sri Lanka time (shaded: event days)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return True


def forecast_messages(sp: pd.DataFrame, model_version: str) -> list[dict[str, Any]]:
    """Day-ahead surplus as `forecast.v1` messages (plant SYSTEM, MW), one per issue time."""
    msgs = []
    for it, g in sp.sort_values("ts").groupby("issue_time"):
        g = g.dropna(subset=["surplus_p50"])
        if g.empty:
            continue
        msgs.append({
            "v": 1, "plant_id": "SYSTEM", "target": "surplus",
            "issued_at": _iso(it), "slot_minutes": 15, "model_version": model_version,
            "slots": [{"start": _iso(r.ts), "p10": round(float(r.surplus_p10), 1),
                       "p50": round(float(r.surplus_p50), 1),
                       "p90": round(float(r.surplus_p90), 1),
                       "curtail_prob": round(float(r.curtail_prob), 3),
                       "limit_pct_if_curtailed": None}
                      for r in g.itertuples()]})
    return msgs


def scenario_messages(sp: pd.DataFrame, draws: np.ndarray, target: str, model_version: str,
                      max_paths: int | None = None) -> Iterator[dict[str, Any]]:
    """Whole-day paths as `forecast_scenarios.v1` messages (plant SYSTEM, MW), one per issue.

    `max_paths` keeps only the first draws (they are independent, so any subset is a fair sample):
    the cut size needs many draws, the battery scheduler does not."""
    for it, g in sp.groupby("issue_time"):
        x = draws[g.index.to_numpy()]
        if np.isnan(x).any():
            continue
        yield {"v": 1, "plant_id": "SYSTEM", "target": target, "issued_at": _iso(it),
               "slot_minutes": 15, "model_version": model_version, "start": _iso(g["ts"].iloc[0]),
               "paths": np.round(x.T[:max_paths]).astype(int).tolist()}


def _iso(t: pd.Timestamp) -> str:
    return pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def event_days(st: pd.DataFrame, name: str) -> list[Any]:
    loc = st.index.tz_convert("Asia/Colombo")
    hit = st["event"].astype(str).str.split(",").apply(lambda xs: name in [x.strip() for x in xs])
    return sorted(set(loc[hit.to_numpy()].date))


def run(st: pd.DataFrame, results: dict[tuple[str, str], Result], cfg: dict[str, Any],
        c1: dict[str, Any], out: Path, pred_dir: Path) -> list[str]:
    """Surplus for every mode, scores, event backtests and figures. Returns report lines."""
    scfg = {**c1["surplus"], **cfg["surplus"]}
    seed = int(cfg.get("seed", 0))
    risk = float(scfg.get("risk_level", 0.9))
    flag = int(scfg["flag_min_slots"])
    lines = ["## Surplus and curtailment probability", "",
             SURPLUS_DEFINITIONS.format(n=int(scfg.get("n_scenarios", 200)), risk=risk,
                                        risk_pct=100 * risk, slots=flag,
                                        addback=float(scfg.get("addback_min_nmae", 2)))]
    sp_by_mode: dict[str, pd.DataFrame] = {}
    paths: dict[str, np.ndarray] = {}
    da_info = pd.DataFrame()
    score_rows = []
    for mode in cfg["modes"]:
        if ("solar", mode) not in results or ("demand", mode) not in results:
            continue
        draws: dict[str, np.ndarray] | None = {} if mode == "day_ahead" else None
        sp, info = build_mode(st, results[("solar", mode)], results[("demand", mode)], scfg, mode,
                              seed, draws)
        if draws is not None:
            paths, da_info = draws, info
        sp.to_parquet(pred_dir / f"surplus_{mode}.parquet", index=False)
        sp_by_mode[mode] = sp
        for grp, g in _groups(sp).items():
            score_rows.append({"mode": mode, "group": grp, **score(g)})
    if not sp_by_mode:
        return []
    models = scfg["models"]
    lines += ["Forecasts used: " + "; ".join(
        f"{m}: solar `{models[m]['solar']}{CAL_SUFFIX}`, demand `{models[m]['demand']}{CAL_SUFFIX}`"
        for m in sp_by_mode), ""]
    da = sp_by_mode.get("day_ahead")
    if da is not None:
        da_info.to_csv(out / "surplus_monthly_parameters.csv", index=False)
        ind: dict[str, np.ndarray] = {}
        build_mode(st, results[("solar", "day_ahead")], results[("demand", "day_ahead")],
                   {**scfg, "slot_ar1": 0.0}, "day_ahead", seed, ind)
        chk = path_check(da, ind, paths, st)
        chk.to_csv(out / "path_check.csv", index=False)
        lines += ["must_run and error dependence per test month (day-ahead):", "",
                  da_info.round(3).to_markdown(index=False), "",
                  "**Do the day paths behave like real days?** If slots were independent, errors "
                  "would cancel over the day and the daily total would look far too certain. "
                  "Share of normal days whose actual total falls inside the P10-P90 of the path "
                  "totals (target 80 %):", "", _md(chk), ""]
    lines += band_section(results, models, out)
    sc = pd.DataFrame(score_rows)
    sc.to_csv(out / "surplus_scores.csv", index=False)
    lines += ["### Scores (daytime slots)", "", _md(sc), ""]

    if da is not None:
        chk2 = proposal_checks(st, results, da, scfg, seed)
        chk2.to_csv(out / "proposal_checks.csv", index=False)
        lines += ["### Do the remaining scope.md §8 proposals hold?", "",
                  "Day-ahead, normal test days. Tolerances were set before looking at the result.",
                  "", _md(chk2), ""]
        lines += _events(st, da, results, cfg, c1, scfg, flag, out, pred_dir, seed)
        version = (f"c1-{cfg.get('name', 'm3')}:solar={models['day_ahead']['solar']}{CAL_SUFFIX},"
                   f"demand={models['day_ahead']['demand']}{CAL_SUFFIX}")
        msgs = forecast_messages(da, version)
        with (pred_dir / "surplus_day_ahead.forecast.v1.jsonl").open("w") as fh:
            for msg in msgs:
                fh.write(json.dumps(msg) + "\n")
        n_paths = 0
        with (pred_dir / "surplus_day_ahead.forecast_scenarios.v1.jsonl").open("w") as fh:
            for msg in scenario_messages(da, paths["surplus"], "surplus", version,
                                         int(scfg.get("published_paths", 200))):
                fh.write(json.dumps(msg, separators=(",", ":")) + "\n")
                n_paths += 1
        np.savez_compressed(pred_dir / "paths_day_ahead.npz", **paths)
        lines += [f"Whole-day surplus paths written as {n_paths} `forecast_scenarios.v1` messages "
                  "for C4 (`surplus_day_ahead.forecast_scenarios.v1.jsonl`); the matching solar "
                  "and demand paths are in `paths_day_ahead.npz` (rows as in "
                  "`surplus_day_ahead.parquet`).", "",
                  f"Day-ahead surplus forecasts written as {len(msgs)} `forecast.v1` messages "
                  f"(target `surplus`, plant `SYSTEM`, MW) to "
                  f"`data/c1/runs/<config>/surplus_day_ahead.forecast.v1.jsonl`. `required_mw` "
                  "is not in the v1 schema; it stays in `surplus_day_ahead.parquet` "
                  "(at risk level 0.9 it equals max(0, P90)).", ""]
    return lines


def _events(st: pd.DataFrame, da: pd.DataFrame, results: dict[tuple[str, str], Result],
            cfg: dict[str, Any], c1: dict[str, Any], scfg: dict[str, Any], flag: int,
            out: Path, pred_dir: Path, seed: int) -> list[str]:
    days = day_table(da, flag)
    days.to_csv(out / "surplus_days_day_ahead.csv", index=False)
    normal = days[~days["curtailment"] & ~days["outage"] & ~days["data_gap"]]
    lines = ["### Would C1 have flagged the cuts? (day-ahead, issued 18:00 the day before)", ""]
    ev_rows = [days[days["curtailment"]]]
    main = scfg["models"]["day_ahead"]
    extra = scfg.get("event_windows", {})
    extra_frames: list[pd.DataFrame] = []
    for ev_name, win in extra.items():
        sub = {**cfg, "forecasters": {
            "solar": [backtest.spec_for(cfg, "solar", main["solar"], "day_ahead")],
            "demand": [backtest.spec_for(cfg, "demand", main["demand"], "day_ahead")]}}
        rs = backtest.run_full(st, sub, c1, "solar", "day_ahead", tuple(win))  # type: ignore[arg-type]
        rd = backtest.run_full(st, sub, c1, "demand", "day_ahead", tuple(win))  # type: ignore[arg-type]
        spx, _ = build_mode(st, rs, rd, scfg, "day_ahead", seed)
        spx.to_parquet(pred_dir / f"surplus_event_{ev_name}.parquet", index=False)
        extra_frames.append(spx)
        dx = day_table(spx, flag)
        ev_rows.append(dx[dx["curtailment"]])
    evd = pd.concat(ev_rows, ignore_index=True).sort_values("date_local")
    evd.to_csv(out / "surplus_event_days.csv", index=False)
    by_ev = evd.groupby("event", sort=False).agg(
        days=("watch", "size"), watch=("watch", "sum"), cut_likely=("cut_likely", "sum"),
        blackout=("outage", "any"), observed_flag=("observed_flag", "sum"),
        max_prob=("max_prob", "max"), peak_required_mw=("peak_required_mw", "max")).reset_index()
    clean = evd[~evd["outage"]]
    by_ev.to_csv(out / "event_hits.csv", index=False)
    r0 = level_rates(days)
    lv = pd.DataFrame([{"level": name, "rule": rule, "cut days hit": f"{r0[k + '_hits']} of "
                        f"{r0['cut_days']}", "hit %": r0[k + "_hit_pct"],
                        "events hit": r0[k + "_events_hit"],
                        "normal days flagged": f"{r0[k + '_false']} of {r0['normal_days']}",
                        "false alarm %": r0[k + "_false_pct"]}
                       for name, k, rule in
                       (("watch", "watch", "required_mw > 0"),
                        ("cut likely", "cut_likely", "P50 surplus > 0"))])
    lv.to_csv(out / "warning_levels.csv", index=False)
    sens = []
    for alt in [main["solar"], *scfg.get("sensitivity_solar", [])]:
        s2 = {**scfg, "models": {"day_ahead": {**main, "solar": alt}}}
        x, _ = build_mode(st, results[("solar", "day_ahead")], results[("demand", "day_ahead")],
                          s2, "day_ahead", seed)
        q = level_rates(day_table(x, flag))
        crps = metrics.table(results[("solar", "day_ahead")].test, [alt + CAL_SUFFIX])
        sens.append({"day-ahead solar": alt + (" (used)" if alt == main["solar"] else ""),
                     "solar CRPS %": float(crps["crps_pct"].iloc[0]),
                     "watch hit %": q["watch_hit_pct"], "watch false %": q["watch_false_pct"],
                     "cut likely hit %": q["cut_likely_hit_pct"],
                     "cut likely false %": q["cut_likely_false_pct"]})
    sens_t = pd.DataFrame(sens)
    sens_t.to_csv(out / "sensitivity_solar_model.csv", index=False)
    sweep = threshold_sweep(da, scfg)
    sweep.to_csv(out / "flag_threshold_sweep.csv", index=False)
    show = evd[["date_local", "event", "outage", "watch", "cut_likely", "max_prob",
                "peak_required_mw", "required_mwh", "peak_observed_mw", "observed_flag"]]
    lines += ["**Known events (main yardstick).** Blackout / unusable days are left out.", "",
              _md(lv), "", "By event (days reaching each level):", "", _md(by_ev), "",
              "**Sensitivity: other day-ahead solar forecasts** (the one used was chosen on "
              "Oct 2025 - Mar 2026, see `calibration_select`):", "", _md(sens_t), "",
              "**Observed surplus (secondary).** Same two-slot rule on the rebuilt surplus: "
              f"{100 * normal['observed_flag'].mean():.0f} % of normal days and "
              f"{100 * clean['observed_flag'].mean():.0f} % of cut days "
              f"(without the rooftop add-back: {100 * normal['observed_raw_flag'].mean():.0f} % "
              f"and {100 * clean['observed_raw_flag'].mean():.0f} %).", "",
              "**Threshold sweep**, one setting changed at a time (test window, blackout days "
              "left out). For information only: the two levels are fixed by definition and must "
              "not be picked from this table, which is the test set.", "", _md(sweep), "",
              "Day by day:", "", _md(show), "",
              "Reading the event table:", "",
              "- **Apr 2025 and Oct 2026** are outage-flagged: data there is not a normal balance "
              "(no PUCSL rooftop series in Apr 2025; a collapsed grid on 17 Oct 2026), so they do "
              "not count in the hit rate.",
              "- **Vesak 2026**: feeder cuts may not show in PUCSL's rooftop series (scope.md "
              "§7).",
              "- The demand baseline copies the latest similar day. That causes misses on the "
              "first low-demand day, and some hits (2 May, 16 Apr, 30 Aug 2026) come from copying "
              "a low-demand cut day just before. Calendar-aware models are M5's job.", ""]
    allsp = pd.concat([da, *extra_frames], ignore_index=True)
    names = [n for n in dict.fromkeys(evd["event"]) if n]
    for n in names:
        dd = event_days(st, n)
        f = f"event_{n}.png"
        if event_figure(allsp, n, dd, int(scfg.get("event_pad_days", 2)), out / f,
                        f"{n}: day-ahead surplus forecast vs observed"):
            lines += [f"![{n}]({f})", ""]
    return lines
