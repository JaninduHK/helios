"""C1-2 acceptance: conformal calibration, CRPS, surplus scenarios, no leakage, forecast.v1."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest
from jsonschema import Draft202012Validator
from scipy.stats import norm
from test_m2_forecast import TIMING, synthetic_slot_table

from c1_curtailment import backtest, calibrate, distribution, m3, metrics, surplus
from helios_common.config import repo_root

CAL_CFG = {"forecasters": ["smart_persistence", "hist_avg"], "quantiles": [0.1, 0.5, 0.9],
           "weather_features": False,
           "calibration": {"groups": {"day_ahead": ["hour_local"],
                                      "intraday": ["hour_local", "lead_band"]},
                           "min_n": 5, "update": "daily", "window_days": 10,
                           "aci_gamma": 0.05}}
C1 = {"split": {"start": "2026-04-01", "end": "2026-05-09", "test_from": "2026-04-25",
                "calib_days": 10}, "timing": TIMING}


def test_conformal_quantile_is_the_finite_sample_rank() -> None:
    s = np.arange(1.0, 10.0)  # n = 9
    assert calibrate.conformal_quantile(s, 0.8) == 8.0  # ceil(10 * 0.8) = 8th smallest
    assert calibrate.conformal_quantile(s, 0.99) == 9.0  # capped at the largest
    assert calibrate.conformal_quantile(np.array([]), 0.9) == 0.0


def _toy(n: int, rng: np.random.Generator) -> pd.DataFrame:
    hour = rng.integers(0, 4, n)
    sd = np.array([1.0, 2.0, 4.0, 0.5])[hour]  # error size depends on the group
    p50 = rng.uniform(10, 20, n)
    return pd.DataFrame({"hour_local": hour, "p50": p50, "lo": p50 - 1.0, "hi": p50 + 1.0,
                         "y": p50 + sd * rng.standard_normal(n)})


def test_calibration_reaches_80_percent_overall_and_per_group() -> None:
    rng = np.random.default_rng(0)
    cal, test = _toy(8000, rng), _toy(8000, rng)
    raw = calibrate.coverage(test["y"], test["lo"], test["hi"])
    adj = calibrate.fit(cal, "lo", "hi", 0.1, 0.9, ["hour_local"])
    lo, hi = calibrate.apply(test, "lo", "p50", "hi", adj)
    assert abs(raw - 80) > 10
    assert abs(calibrate.coverage(test["y"], lo, hi) - 80) < 2
    for h in range(4):
        m = test["hour_local"] == h
        assert abs(calibrate.coverage(test.loc[m, "y"], lo[m], hi[m]) - 80) < 4
    # each tail near 10 %
    assert abs(100 * (test["y"] < lo).mean() - 10) < 2


def test_calibrated_range_is_ordered_and_floored() -> None:
    df = pd.DataFrame({"hour_local": [0, 0], "p50": [0.1, 0.5], "lo": [0.0, 0.4],
                       "hi": [0.2, 0.6], "y": [0.1, 0.5]})
    adj = calibrate.Adjustment(0.1, 0.9, [], pd.DataFrame(), adj_lo_all=-5.0, adj_hi_all=1.0)
    lo, hi = calibrate.apply(df, "lo", "p50", "hi", adj, lower_bound=0.0)
    assert (lo <= df["p50"]).all() and (hi >= df["p50"]).all() and (lo >= 0).all()


def test_crps_matches_mae_for_points_and_closed_form_for_normal() -> None:
    y = np.array([3.0, -1.0])
    p = np.array([1.0, 1.0])
    assert np.allclose(distribution.crps(y, p, p, p), [2.0, 2.0])
    z90 = norm.ppf(0.9)
    c = distribution.crps(np.array([0.0]), np.array([-z90]), np.array([0.0]), np.array([z90]),
                          n_tau=999)
    exact = 2 * norm.pdf(0) - 1 / math.sqrt(math.pi)  # CRPS of N(0, 1) at its mean
    assert c[0] == pytest.approx(exact, abs=0.005)


def test_surplus_scenarios_formula_probability_and_risk() -> None:
    rng = np.random.default_rng(0)
    one = np.array([1.0])
    # no spread: 1000 + 800 - 900 + 100 = 1000 (the margin makes the cut larger)
    sc = surplus.scenarios((1000 * one,) * 3, (900 * one,) * 3, 800 * one, 100, 0.0, 200, 0.9, rng)
    assert sc.loc[0, "p50"] == pytest.approx(1000)
    assert sc.loc[0, "curtail_prob"] == 1.0 and sc.loc[0, "required_mw"] == pytest.approx(1000)
    sc = surplus.scenarios((0 * one,) * 3, (950 * one,) * 3, 800 * one, 100, 0.0, 200, 0.9, rng)
    assert sc.loc[0, "curtail_prob"] == 0.0 and sc.loc[0, "required_mw"] == 0.0
    # spread: required at risk 0.9 is above the median; perfectly correlated equal spreads cancel
    s_q, d_q = (900 * one, 1000 * one, 1100 * one), (800 * one, 900 * one, 1000 * one)
    wide = surplus.scenarios(s_q, d_q, 800 * one, 100, 0.0, 4000, 0.9, rng)
    assert wide.loc[0, "required_mw"] > wide.loc[0, "p50"] > wide.loc[0, "p10"]
    tight = surplus.scenarios(s_q, d_q, 800 * one, 100, 0.95, 4000, 0.9, rng)
    assert (tight.loc[0, "p90"] - tight.loc[0, "p10"]) < 0.5 * (wide.loc[0, "p90"]
                                                                 - wide.loc[0, "p10"])


def test_must_run_uses_only_past_midday_non_solar() -> None:
    st = synthetic_slot_table()
    st["solar_mw"] = st["solar_cf"] * st["capacity_mw"]
    st["outage"] = st["outage"].astype(bool)
    before = pd.Timestamp("2026-04-30T18:30Z")
    cfg = {"hours_local": [10, 14], "lookback_months": 12, "quantile": 0.05}
    a = surplus.must_run_mw(st, before, before, cfg)
    later = st.copy()
    later.loc[later.index >= before, "demand_mw"] = -1e6
    assert surplus.must_run_mw(later, before, before, cfg) == a
    midday = st[(st.index < before)
                & st.index.tz_convert("Asia/Colombo").hour.isin([10, 11, 12, 13])
                & ~st["outage"]]
    assert a == pytest.approx((midday["demand_mw"] - midday["solar_mw"]).quantile(0.05))


def test_observed_surplus_uses_the_same_rule_every_day() -> None:
    idx = pd.date_range("2026-04-21T06:00Z", periods=2, freq="1D", tz="UTC")
    st = pd.DataFrame({"demand_mw": [2000.0, 2000.0], "solar_mw": [1200.0, 1200.0],
                       "rooftop_addback_mw": [400.0, 400.0],
                       "curtailment": [False, True]}, index=idx)
    args = (st, pd.Series(idx), np.array([850.0, 850.0]), 100.0)
    # non-solar 800: 850 - 800 + 100 = 150, plus 400 MW of missing rooftop on both days
    assert surplus.observed(*args).tolist() == [550.0, 550.0]
    assert surplus.observed(*args, add_back=False).tolist() == [150.0, 150.0]


def test_day_paths_keep_slot_distribution_and_have_the_asked_dependence() -> None:
    rng = np.random.default_rng(3)
    path = np.repeat([1, 2], 48)
    zs, zd = surplus.draw_z(path, 20000, 0.3, 0.95, 0.9, rng)
    for z, phi in ((zs, 0.95), (zd, 0.9)):
        assert np.allclose(z.std(axis=1), 1, atol=0.03)  # every slot stays standard normal
        assert np.corrcoef(z[20], z[21])[0, 1] == pytest.approx(phi, abs=0.02)
        assert abs(np.corrcoef(z[47], z[48])[0, 1]) < 0.03  # a new day starts fresh
    for t in (0, 10, 47):
        assert np.corrcoef(zs[t], zd[t])[0, 1] == pytest.approx(0.3, abs=0.03)


def test_phi_is_recovered_from_errors() -> None:
    rng = np.random.default_rng(4)
    z, _ = surplus.draw_z(np.repeat(np.arange(60), 96), 1, 0.0, 0.9, 0.0, rng)
    ts = pd.date_range("2026-01-01", periods=60 * 96, freq="15min", tz="UTC")
    df = pd.DataFrame({"issue_time": ts.normalize(), "ts": ts, "y": 100 + 10 * z[:, 0], "m": 100.0,
                       "m__q0.1": 100 - 12.816, "m__q0.9": 100 + 12.816})
    assert surplus.estimate_phi(df, "m", "q0.1", "q0.9") == pytest.approx(0.9, abs=0.03)


def test_lead_bands() -> None:
    b = backtest.lead_band(pd.Series([1, 4, 5, 8, 9, 16]), [4, 8, 16])
    assert b.tolist() == ["0-1 h", "0-1 h", "1-2 h", "1-2 h", "2-4 h", "2-4 h"]


def test_adaptive_step_ignores_misses_on_curtailment_days() -> None:
    """Demand on a cut day is scored, but a wild value there must not move the tail levels."""
    st = synthetic_slot_table()
    day = pd.Timestamp("2026-04-28")
    st.loc[st["date_local"] == day, "curtailment"] = True
    wild = st.copy()
    wild.loc[wild["date_local"] == day, "demand_mw"] = 1e6
    cfg = {**CAL_CFG, "forecasters": ["hist_avg"]}
    a, b = (backtest.run_full(x, cfg, C1, "demand", "day_ahead").calib_report for x in (st, wild))
    until = a["day"] <= "2026-04-28"  # from the next day on, hist_avg itself has seen the spike
    pd.testing.assert_frame_equal(a.loc[until, ["tail_lo", "tail_hi"]],
                                  b.loc[until, ["tail_lo", "tail_hi"]])
    st.loc[st["date_local"] == day, "curtailment"] = False
    wild.loc[wild["date_local"] == day, "curtailment"] = False
    a, b = (backtest.run_full(x, cfg, C1, "demand", "day_ahead").calib_report for x in (st, wild))
    assert not np.allclose(a.loc[until, "tail_hi"], b.loc[until, "tail_hi"])


def test_warning_levels_need_consecutive_daylight_slots() -> None:
    assert m3.longest_run(pd.Series([True, False, True, True, False])) == 2
    ts = pd.date_range("2026-05-01T04:30Z", periods=4, freq="15min")
    base = {"ts": ts, "cs_ghi_norm": 0.8, "event": "", "curtailment": False, "outage": False,
            "data_gap": False, "curtail_prob": 0.2, "observed_mw": 0.0, "observed_raw_mw": 0.0}
    a = m3.day_table(pd.DataFrame({**base, "required_mw": [0, 5.0, 5.0, 0],
                                   "surplus_p50": [1.0, -1, 1.0, -1]}), 2)
    assert a["watch"].all() and not a["cut_likely"].any()
    b = m3.day_table(pd.DataFrame({**base, "required_mw": [5.0, 0, 5.0, 0],
                                   "surplus_p50": [-1.0, 1, 1, -1]}), 2)
    assert not b["watch"].any() and b["cut_likely"].all()


def test_rest_days_are_calibrated_on_their_own_errors() -> None:
    """Demand far off on weekends only: rest-day ranges widen, workday ranges do not."""
    st = synthetic_slot_table()
    rest = st["weekend"].astype(bool) | st["holiday"].astype(bool)
    rng = np.random.default_rng(8)
    st.loc[rest, "demand_mw"] += 3000 * rng.standard_normal(int(rest.sum()))
    base = {**CAL_CFG, "forecasters": ["hist_avg"]}
    split = {**base, "calibration": {**CAL_CFG["calibration"], "split_by": {"demand": "day_group"},
                                     "window_days": 20}}
    w = {}
    for name, cfg in (("pooled", {**base, "calibration": {**CAL_CFG["calibration"],
                                                          "window_days": 20}}), ("split", split)):
        r = backtest.run_full(st, cfg, C1, "demand", "day_ahead").test
        width = r["hist_avg+cal__q0.9"] - r["hist_avg+cal__q0.1"]
        w[name] = width.groupby(r["day_group"]).mean()
    assert w["split"]["rest day"] > 1.3 * w["split"]["workday"]
    assert w["split"]["workday"] < w["pooled"]["workday"]


def _perturb_after(st: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    s = st.copy()
    after = s.index > t - pd.Timedelta("15min")
    rng = np.random.default_rng(5)
    s.loc[after, "solar_cf"] = rng.uniform(0, 1, after.sum())
    s.loc[after, "demand_mw"] = rng.uniform(0, 5000, after.sum())
    return s


@pytest.mark.parametrize("mode", ["day_ahead", "intraday"])
def test_calibration_never_uses_actuals_after_issue_time(mode: str) -> None:
    st = synthetic_slot_table()
    t = pd.Timestamp("2026-05-03T12:30Z")  # 18:00 local on 3 May
    a = backtest.run_full(st, CAL_CFG, C1, "solar", mode).test
    b = backtest.run_full(_perturb_after(st, t), CAL_CFG, C1, "solar", mode).test
    early = a["issue_time"] <= t
    assert early.sum() > 0
    cols = [c for c in a.columns if "+cal" in c]
    assert len(cols) == 6
    pd.testing.assert_frame_equal(a.loc[early, cols], b.loc[early, cols])
    assert not a.loc[~early, cols].equals(b.loc[~early, cols])


def test_surplus_rows_from_backtest_and_forecast_v1_messages() -> None:
    st = synthetic_slot_table()
    st["solar_mw"] = st["solar_cf"] * st["capacity_mw"]
    st["rooftop_mw"] = 0.2 * st["solar_mw"]
    st["rooftop_addback_mw"] = 0.0
    st["outage"] = st["outage"].astype(bool)
    rs = backtest.run_full(st, CAL_CFG, C1, "solar", "day_ahead")
    rd = backtest.run_full(st, CAL_CFG, C1, "demand", "day_ahead")
    scfg = {"models": {"day_ahead": {"solar": "hist_avg", "demand": "smart_persistence"}},
            "must_run": {"hours_local": [10, 14], "lookback_months": 12, "quantile": 0.05},
            "margin_mw": 100, "n_scenarios": 120, "risk_level": 0.9}
    paths: dict[str, np.ndarray] = {}
    sp, info = m3.build_mode(st, rs, rd, scfg, "day_ahead", 0, paths)
    assert {"rho", "phi_solar", "phi_demand"} <= set(info.columns)
    ok = sp["surplus_p50"].notna()
    assert ok.mean() > 0.9
    assert sp.loc[ok, "curtail_prob"].between(0, 1).all()
    assert (sp.loc[ok, "required_mw"] >= 0).all()
    assert (sp.loc[ok, "surplus_p10"] <= sp.loc[ok, "surplus_p90"]).all()
    # required at risk 0.9 sits at or above the P90 of the same 120 draws only if > 0
    assert (sp.loc[ok, "required_mw"] >= sp.loc[ok, "surplus_p90"].clip(lower=0) - 1e-6).all()
    msgs = m3.forecast_messages(sp, "c1-test")
    schema = json.loads((repo_root() / "shared/schemas/forecast.v1.json").read_text())
    v = Draft202012Validator(schema)
    assert msgs
    for msg in msgs:
        v.validate(json.loads(json.dumps(msg)))
        assert msg["target"] == "surplus" and msg["plant_id"] == "SYSTEM"
    # whole-day paths for C4: valid messages, 96 slots, same numbers as the per-slot summary
    v2 = Draft202012Validator(json.loads(
        (repo_root() / "shared/schemas/forecast_scenarios.v1.json").read_text()))
    scen = list(m3.scenario_messages(sp, paths["surplus"], "surplus", "c1-test"))
    assert scen
    for msg in scen:
        v2.validate(msg)
        assert len(msg["paths"]) == 120 and {len(x) for x in msg["paths"]} == {96}
    few = next(iter(m3.scenario_messages(sp, paths["surplus"], "surplus", "c1-test", 50)))
    assert few["paths"] == scen[0]["paths"][:50]  # C4 gets a subset of the same draws
    p50 = np.median(paths["surplus"], axis=1)
    assert np.allclose(p50[ok], sp.loc[ok, "surplus_p50"], atol=0.1)


def test_cal_rows_appear_as_their_own_model_in_metrics() -> None:
    st = synthetic_slot_table()
    res = backtest.run_full(st, CAL_CFG, C1, "demand", "day_ahead")
    names = backtest.model_names(CAL_CFG, "demand")
    assert names == ["smart_persistence", "smart_persistence+cal", "hist_avg", "hist_avg+cal"]
    tb = metrics.table(res.test, names)
    assert set(tb["model"]) == set(names)
    assert {"crps_pct", "width80_pct", "cover80_pct"} <= set(tb.columns)
    assert not res.calib_report.empty
