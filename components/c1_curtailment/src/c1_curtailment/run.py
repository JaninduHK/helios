"""Entry point for `make eval C=c1 CONFIG=<name>`: runs the job named by the config's `kind`.

  kind: m0_data_check -> data quality report (milestone M0)
  kind: calibration_select -> adaptive step and baselines compared before the test window
  kind: allocation    -> fair allocation methods compared on the M3 day-ahead results (M4)
  kind: backtest      -> walk-forward forecast backtest + metric tables + figures, logged to MLflow
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from c1_curtailment import (  # noqa: E402
    backtest,
    features,
    m0,
    m3,
    m4,
    metrics,
    rooftop,
    settings,
)
from c1_curtailment.data import tables  # noqa: E402
from helios_common import config as hconfig  # noqa: E402
from helios_common.config import repo_root  # noqa: E402


def _md(df: pd.DataFrame) -> str:
    return df.round(3).to_markdown(index=False)


def _flat(d: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = json.dumps(v, default=str)[:500]
    return out


def _hour_plot(by_hour: pd.DataFrame, title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    for m, g in by_hour.groupby("model"):
        ax.plot(g["hour_local"], g["nMAE_pct"], marker="o", ms=3, label=m)
    ax.set_xlabel("hour of day (Sri Lanka)")
    ax.set_ylabel("nMAE %")
    ax.set_title(title)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


DEFINITIONS = """\
### How to read this report

- **Targets.** `solar` = ground + rooftop solar as a capacity factor (MW / installed solar MW).
  `demand` = **total demand**: all actual sources including rooftop (PUCSL series, our estimate
  before 2025-07-11) and BESS as given (charging lowers it). It is *not* grid demand
  (grid demand = total demand - rooftop).
- **smart_persistence** (the reference for `skill`):
  solar - the recent clear-sky index (intraday: last hour; day-ahead: today's daylight up to the
  issue time) times the clear-sky curve at the target slot;
  demand - the same slot on the latest earlier day of the same type (working day / Saturday /
  Sunday-or-holiday); intraday it is shifted by the current gap between the last reading and that
  day's value at the same time.
- **calendar_week** (demand): same weekday one week earlier; a holiday counts as a Sunday and
  uses the latest Sunday/holiday; if the reference day was a holiday, go back further weeks.
- **empirical_quantiles**: P10/P50/P90 of the same slot over the last 28 usable days.
- **pucsl_dayahead**: CEB's published plan. Its "Solar" line includes rooftop from 2025-07-06;
  before that the plan is grid-only and is not scored against our total targets.
- **n**: scored rows. **coverage_pct**: share of scored rows for which the model produced a
  forecast at all (not interval coverage). **cover80_pct**: share of actuals inside the model's
  P10-P90 range (ideal 80). **pinball_pct**: mean quantile loss over P10/P50/P90, same scale as
  nMAE (lower is better). **width80_pct**: mean P10-P90 width, same scale. **crps_pct**: CRPS of
  the split normal through P10/P50/P90 (whole-distribution error; equals MAE for a point
  forecast), same scale. Raw ranges of the point baselines are their own training residuals by
  hour.
- **`<model>+cal`**: the same forecast with its P10/P90 conformally calibrated on the 60 days
  before each test month (same P50, so same nMAE and skill; only the range changes).
- **Scored rows ("normal").** Actual known; no outage day; for solar also no forced-curtailment or
  rooftop data-gap day, and only with the sun up. Curtailment days are scored separately below:
  there the recorded solar was cut, so the error mostly shows how much was cut.
- **Test window** is April-November 2026: it contains no NE-monsoon (Dec-Feb) days.
"""


def _pivot(tb: pd.DataFrame, by: str) -> pd.DataFrame:
    """nMAE % per model for each group, plus n (scored rows in the group)."""
    piv = tb.pivot_table(index=by, columns="model", values="nMAE_pct").round(2)
    n = tb.groupby(by)["n"].max().rename("n")
    return pd.concat([n, piv], axis=1).reset_index()


def _lead_plot(tb: pd.DataFrame, title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4))
    for m, g in tb.groupby("model"):
        if g["nMAE_pct"].notna().any():
            ax.plot(g["lead_slots"] * 15, g["nMAE_pct"], marker="o", ms=3, label=m)
    ax.set_xlabel("lead time (minutes)")
    ax.set_ylabel("nMAE %")
    ax.set_xticks(range(0, 241, 30))
    ax.set_title(title)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _rooftop_section(st: pd.DataFrame, info: dict[str, Any], out: Path) -> list[str]:
    jc = rooftop.join_check(st, "2025-07-11")
    e = rooftop.daily_energy(st)
    win = e.loc["2025-06-01":"2025-08-31"]
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.plot(win.index, win["estimate_mwh"], label="own estimate (weather)", lw=1)
    ax.plot(win.index, win["pucsl_mwh"], label="PUCSL rooftop series", lw=1)
    ax.axvline(pd.Timestamp("2025-07-11"), color="k", ls="--", lw=0.8)
    ax.set_ylabel("rooftop MWh / day")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "rooftop_join.png", dpi=130)
    plt.close(fig)
    wq = pd.DataFrame(info["rooftop_weights_by_quarter"])
    wq["full fit"] = pd.Series(info["rooftop_weights"])
    wq.loc["sum (performance ratio)"] = wq.sum()
    cand = rooftop.forced_cut_candidates(st)
    cand = cand[cand["event"] == ""].reset_index()
    cand["date_local"] = cand["date_local"].astype(str)
    return [
        "## Rooftop series", "",
        "### Join at 2025-07-11 (own estimate before, PUCSL after)", "",
        f"Mean daily rooftop energy, 28 normal days each side: {jc['used_before_mwh']:.0f} MWh "
        f"before, {jc['used_after_mwh']:.0f} MWh after. Our estimate alone changes by "
        f"{jc['estimate_change_mwh']:+.0f} MWh over the same days (weather), so the join itself "
        f"adds **{jc['step_from_join_mwh']:+.0f} MWh/day ({jc['step_from_join_pct']:+.1f} %)**. "
        f"PUCSL / estimate in the month after: {jc['pucsl_over_estimate_after']:.2f}. "
        "No step worth correcting.", "", "![rooftop join](rooftop_join.png)", "",
        f"Fit quality vs PUCSL (% of rooftop capacity, daytime): fit window "
        f"nMAE {info['rooftop_fit']['nmae_pct']:.1f}, bias {info['rooftop_fit']['bias_pct']:+.1f}; "
        f"later check window nMAE {info['rooftop_check']['nmae_pct']:.1f}, "
        f"bias {info['rooftop_check']['bias_pct']:+.1f}.", "",
        "### What the location weights mean", "",
        "rooftop MW = rooftop capacity x sum over points (weight x GHI / 1000). The weights are "
        "fitted (non-negative least squares) to PUCSL's series. Their **sum** is an effective "
        "performance ratio and is stable across quarters. The **split** between points is not: "
        "irradiance at nearby points moves together, so the fit can trade one point for another "
        "with almost no change in error, and zero weights mean 'adds nothing beyond the others', "
        "not 'no panels there'. Read the weights as a weather index, not as where panels are; "
        "do not report them as a regional breakdown.", "",
        wq.round(3).reset_index(names="point").to_markdown(index=False), "",
        "### Data gaps and possible forced cuts", "",
        f"PUCSL rooftop series is 0 all day on sunny days (treated as data gaps, solar not "
        f"scored): {', '.join(info['rooftop_gap_days']) or 'none'}.", "",
        "Other days where PUCSL rooftop energy is < 75 % of the weather estimate and no event is "
        "tagged (candidates only; may be cloud the reanalysis missed):", "",
        cand[["date_local", "pucsl_mwh", "estimate_mwh", "ratio"]].round(2).to_markdown(
            index=False) if len(cand) else "_none_", ""]


def run_backtest(cfg: dict[str, Any], name: str) -> Path:
    seed = int(cfg.get("seed", 0))
    random.seed(seed)
    np.random.seed(seed)
    c1 = settings.load()
    out = settings.OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    pred_dir = settings.derived_dir().parent / "c1" / "runs" / name
    pred_dir.mkdir(parents=True, exist_ok=True)

    t = {k: tables.read(k) for k in ("dispatch", "weather_forecast", "weather_actual", "calendar")}
    st, info = features.build(t, c1, hconfig.load()["weather_points"])
    (out / "features_info.json").write_text(json.dumps(info, indent=2, default=str))

    lines = [f"# C1 backtest `{name}`", "",
             f"Test window {c1['split']['test_from']} to {c1['split']['end']} (local), "
             "walk-forward with a monthly refit.", "", DEFINITIONS]
    overall_all = []
    results: dict[tuple[str, str], backtest.Result] = {}
    for target in cfg["targets"]:
        for mode in cfg["modes"]:
            models = backtest.model_names(cfg, target, mode)
            r = backtest.run_full(st, cfg, c1, target, mode)
            results[(target, mode)] = r
            res = r.test
            res.to_parquet(pred_dir / f"preds_{target}_{mode}.parquet", index=False)
            tag = f"{target}_{mode}"
            overall = metrics.table(res, models).assign(target=target, mode=mode)
            overall_all.append(overall)
            lines += [f"## {target} — {mode}", "",
                      _md(overall.drop(columns=["target", "mode"])), ""]
            ref_cfg = cfg.get("compare_to") or {}
            ref = ref_cfg.get(mode, ref_cfg).get(target)
            if ref:
                g = metrics.gain_over(res, [m for m in models if m.endswith(backtest.CAL_SUFFIX)],
                                      ref)
                g.to_csv(out / f"{tag}_gain.csv", index=False)
                lines += [f"CRPS change against `{ref}` in % (negative = better); p5-p95 from "
                          "resampled weeks. A range that crosses 0 is no clear difference.", "",
                          _md(g), ""]
            sec = pd.DataFrame({"model": r.seconds.keys(), "seconds": r.seconds.values()})
            sec.round(2).to_csv(out / f"{tag}_seconds.csv", index=False)
            lines += ["Computing time for the whole walk-forward (all monthly fits, forecasts and "
                      "calibration windows), seconds:", "", _md(sec.round(1)), ""]
            if mode == "intraday":
                tb = metrics.table(res, models, by="lead_slots")
                tb.to_csv(out / f"{tag}_by_lead_slots.csv", index=False)
                piv = _pivot(tb, "lead_slots")
                piv.insert(0, "lead", [f"{m} min" if m < 60 else f"{m / 60:g} h"
                                       for m in piv["lead_slots"] * 15])
                lines += ["nMAE % by lead time:", "",
                          piv.drop(columns="lead_slots").to_markdown(index=False), "",
                          f"![{tag} lead]({tag}_by_lead.png)", ""]
                _lead_plot(tb, f"{target} intraday: nMAE by lead time", out / f"{tag}_by_lead.png")
            for by in ("season", "day_kind"):
                tb = metrics.table(res, models, by=by)
                tb.to_csv(out / f"{tag}_by_{by}.csv", index=False)
                lines += [f"nMAE % by {by}:", "", _pivot(tb, by).to_markdown(index=False), ""]
            tb = metrics.table(res, models, by="hour_local")
            tb.to_csv(out / f"{tag}_by_hour_local.csv", index=False)
            _hour_plot(tb, f"{target} {mode}: nMAE by hour", out / f"{tag}_by_hour.png")
            lines += [f"![{tag}]({tag}_by_hour.png)", ""]
            cur = metrics.table(res, models, group="curtailment")
            if len(cur):
                ev = metrics.table(res, models, by="event", group="curtailment")
                cur.assign(target=target, mode=mode).to_csv(out / f"{tag}_curtailment.csv",
                                                             index=False)
                lines += [f"### {target} — {mode}: forced-curtailment days (separate group)", "",
                          _md(cur), "", "nMAE % by event:", "",
                          _pivot(ev, "event").to_markdown(index=False), ""]
    overall_df = pd.concat(overall_all, ignore_index=True)
    overall_df.to_csv(out / "overall.csv", index=False)
    lines += m3.calibration_section(results, cfg, out)
    if cfg.get("surplus"):
        lines += m3.run(st, results, {**cfg, "name": name}, c1, out, pred_dir)
    lines += _rooftop_section(st, info, out)
    report = out / "report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _log_mlflow(cfg, name, overall_df, out)
    return report


def run_calibration_select(cfg: dict[str, Any], name: str) -> Path:
    """Compare adaptive-conformal steps and baselines on a window before the test period."""
    c1 = settings.load()
    out = settings.OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    if pd.Timestamp(str(cfg["data"]["end"])) >= pd.Timestamp(str(c1["split"]["test_from"])):
        raise ValueError("calibration_select must end before the test window starts")
    t = {k: tables.read(k) for k in ("dispatch", "weather_forecast", "weather_actual", "calendar")}
    st, _ = features.build(t, c1, hconfig.load()["weather_points"])
    rows = []
    for gamma in cfg["aci_gammas"]:
        sub = {**cfg, "calibration": {**cfg["calibration"], "aci_gamma": gamma}}
        for target in cfg["targets"]:
            for mode in cfg["modes"]:
                names = [n for n in backtest.model_names(sub, target, mode)
                         if n.endswith(backtest.CAL_SUFFIX)]
                res = backtest.run_full(st, sub, c1, target, mode).test
                by_month = res.assign(month=res["ts"].dt.tz_convert("Asia/Colombo")
                                      .dt.strftime("%Y-%m"))
                mt = metrics.table(by_month, names, by="month")
                worst = (mt["cover80_pct"] - 80).abs().groupby(mt["model"]).max()
                o = metrics.table(res, names).assign(target=target, mode=mode, aci_gamma=gamma)
                o["worst_month_gap"] = o["model"].map(worst)
                rows.append(o)
    df = pd.concat(rows, ignore_index=True)
    df.to_csv(out / "calibration_select.csv", index=False)
    cols = ["target", "mode", "model", "aci_gamma", "cover80_pct", "worst_month_gap",
            "width80_pct", "nMAE_pct", "crps_pct"]
    df = df[cols].sort_values(["target", "mode", "model", "aci_gamma"])
    g = df.assign(gap=(df["cover80_pct"] - 80).abs()).groupby("aci_gamma")[
        ["gap", "worst_month_gap", "width80_pct", "crps_pct"]].mean().reset_index()
    report = out / "report.md"
    report.write_text("\n".join([
        f"# C1 {cfg.get('title', 'calibration choices')}, {cfg['data']['test_from']} to "
        f"{cfg['data']['end']}", "",
        "Pre-test window only. `gap` = mean distance of P10-P90 coverage from 80 points; "
        "`worst_month_gap` = largest monthly distance.", "", "## By adaptive step (mean over "
        "models, targets, modes)", "", _md(g), "", "## Detail", "", _md(df), ""]), "utf-8")
    return report


def _mlflow_experiment() -> Any:
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow

    store = repo_root(settings.COMPONENT_DIR) / "mlruns"
    store.mkdir(exist_ok=True)
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{store}/mlflow.db")
    if mlflow.get_experiment_by_name("c1_curtailment") is None:
        mlflow.create_experiment("c1_curtailment", artifact_location=(store / "artifacts").as_uri())
    mlflow.set_experiment("c1_curtailment")
    return mlflow


def _log_mlflow_table(cfg: dict[str, Any], name: str, out: Path) -> None:
    """Log the method comparison of an allocation run."""
    mlflow = _mlflow_experiment()
    with mlflow.start_run(run_name=name):
        mlflow.log_params(_flat(cfg))
        for r in pd.read_csv(out / "methods.csv").to_dict("records"):
            for k, v in r.items():
                if isinstance(v, int | float) and pd.notna(v):
                    name_ok = re.sub(r"[^\w.]+", "_", str(r["method"])).strip("_")
                    mlflow.log_metric(f"{name_ok}.{k}", float(v))
        mlflow.log_artifacts(str(out))


def _log_mlflow(cfg: dict[str, Any], name: str, overall: pd.DataFrame, out: Path) -> None:
    mlflow = _mlflow_experiment()
    with mlflow.start_run(run_name=name):
        mlflow.log_params(_flat(cfg))
        for r in overall.itertuples():
            for k in ("nMAE_pct", "nRMSE_pct", "skill", "coverage_pct", "pinball_pct",
                      "crps_pct", "cover80_pct", "width80_pct"):
                v = getattr(r, k, np.nan)
                if pd.notna(v):
                    model = str(r.model).replace("+", "_")
                    mlflow.log_metric(f"{r.target}.{r.mode}.{model}.{k}", float(v))
        mlflow.log_artifacts(str(out))


def load_config(path: Path) -> dict[str, Any]:
    """An experiment config; `extends: other.yaml` takes every key not set here from that file."""
    cfg: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    base = cfg.pop("extends", None)
    return {**load_config(path.parent / base), **cfg} if base else cfg


def main(argv: list[str]) -> None:
    path = Path(argv[1]) if len(argv) > 1 else settings.COMPONENT_DIR / "eval/configs/baseline.yaml"
    cfg = load_config(path)
    kind = cfg.get("kind", "backtest")
    if kind == "m0_data_check":
        report = m0.run(cfg)
    elif kind == "calibration_select":
        report = run_calibration_select(cfg, path.stem)
    elif kind == "allocation":
        report = m4.run(cfg, path.stem)
        _log_mlflow_table(cfg, path.stem, report.parent)
    elif kind == "backtest":
        report = run_backtest(cfg, path.stem)
    else:
        raise SystemExit(f"unknown kind {kind!r} in {path}")
    sys.stdout.write(f"{report}\n")


if __name__ == "__main__":
    main(sys.argv)
