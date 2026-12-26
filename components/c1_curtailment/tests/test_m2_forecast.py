"""C1-1 acceptance: no leakage, plug-in forecasters by config, capacity, rooftop fit, metrics."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest

from c1_curtailment import backtest, capacity, features, issue, metrics, rooftop
from c1_curtailment.models import REGISTRY, make, register
from c1_curtailment.models.base import Forecaster, qcol

POINTS = {"colombo": [6.93, 79.86], "kandy": [7.29, 80.63]}
TIMING = {"day_ahead_issue_local": "18:00", "intraday_max_lead_slots": 8,
          "weather_publish_delay_h": 0, "pucsl_dayahead_available_local": "18:00"}


def synthetic_slot_table(days: int = 40, seed: int = 1) -> pd.DataFrame:
    """A small slot table with the same columns `features.build` produces (random values)."""
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2026-03-31T18:30Z")
    slots = features.slot_index(start, start + pd.Timedelta(days=days) - pd.Timedelta("15min"))
    d0 = date(2026, 4, 1)
    cal = pd.DataFrame({"date": [d0 + timedelta(i) for i in range(days)]})
    cal["weekday"] = [d.weekday() for d in cal["date"]]
    cal["weekend"] = cal["weekday"] >= 5
    cal["holiday"] = cal["date"] == date(2026, 4, 14)
    cal["poya"] = False
    cal["adjacent"] = False
    cal["outage"] = cal["date"] == date(2026, 4, 20)
    cal["curtailment"] = cal["date"] == date(2026, 4, 22)
    cal["event"] = np.where(cal["outage"] | cal["curtailment"], "x", "")
    st = pd.concat([features.clearsky(slots, POINTS),
                    features.calendar_features(slots, cal)], axis=1)
    st["cs_ghi_norm"] = st["cs_ghi"] / 1000
    st["capacity_mw"] = 2600.0
    st["solar_cf"] = st["cs_ghi_norm"] * rng.uniform(0.3, 0.8, len(st))
    st["demand_mw"] = 2000 + 300 * rng.standard_normal(len(st))
    st["pucsl_da_complete"] = True
    st["data_gap"] = False
    st["pucsl_da_solar_mw"] = rng.uniform(0, 2000, len(st))
    st["pucsl_da_total_mw"] = rng.uniform(1500, 2500, len(st))
    for k in (0, 1, 2):
        for v in ("shortwave_radiation", "cloud_cover"):
            for p in POINTS:
                st[f"fc_day{k}_{v}__{p}"] = rng.uniform(0, 100, len(st))
    return st


def _perturb_future(st: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    """Replace everything not yet known at issue time t with different random values."""
    rng = np.random.default_rng(99)
    s = st.copy()
    cut = t - pd.Timedelta("15min")
    after = s.index > cut
    for c in ("solar_cf", "demand_mw"):
        s.loc[after, c] = rng.uniform(0, 5000, after.sum())
    s.loc[s["date_local"] > cut.tz_convert("Asia/Colombo").normalize().tz_localize(None),
          ["outage", "curtailment"]] = True
    for k in (0, 1, 2):
        unknown = (s.index - pd.Timedelta(days=k)) > t
        for c in [c for c in s.columns if c.startswith(f"fc_day{k}_")]:
            s.loc[unknown, c] = -1.0
    il = t.tz_convert("Asia/Colombo")
    published = il.normalize() + pd.Timedelta(days=int(il.hour >= 18))
    late = s.index.tz_convert("Asia/Colombo").normalize() > published
    s.loc[late, ["pucsl_da_solar_mw", "pucsl_da_total_mw"]] = -1.0
    return s


@pytest.mark.parametrize("mode", ["day_ahead", "intraday"])
@pytest.mark.parametrize("target", ["solar", "demand"])
def test_no_feature_uses_information_after_issue_time(target: str, mode: str) -> None:
    st = synthetic_slot_table()
    start, end = pd.Timestamp("2026-04-25T18:30Z"), pd.Timestamp("2026-04-29T18:30Z")
    pairs = issue.issue_pairs(st, mode, TIMING, start, end)
    checked = 0
    issues = pairs["issue_time"].drop_duplicates()
    for t in issues.iloc[:: max(1, len(issues) // 12)]:
        p = pairs[pairs["issue_time"] == t]
        a = issue.build(st, p, target, mode, TIMING, quantiles=[0.1, 0.5, 0.9])
        b = issue.build(_perturb_future(st, t), p, target, mode, TIMING,
                        quantiles=[0.1, 0.5, 0.9])
        feats = [c for c in a.columns if c not in ("y", *issue.SCORING_ONLY)]
        pd.testing.assert_frame_equal(a[feats], b[feats], check_dtype=False)
        assert not a["y"].equals(b["y"])  # the perturbation did reach the future
        checked += 1
    assert checked >= 3


def test_day_ahead_rows_and_weather_lead_rule() -> None:
    st = synthetic_slot_table()
    start, end = pd.Timestamp("2026-04-25T18:30Z"), pd.Timestamp("2026-04-26T18:30Z")
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, start, end)
    assert len(pairs) == 96 and pairs["issue_time"].nunique() == 1
    assert pairs["issue_time"].iloc[0] == pd.Timestamp("2026-04-25T12:30Z")  # 18:00 local
    X = issue.build(st, pairs, "solar", "day_ahead", TIMING)
    # day0 never allowed for a future slot; day1 where T - 24h <= issue time; day2 for the rest
    day1 = X["ts"] - pd.Timedelta(days=1) <= X["issue_time"]
    assert (X.loc[day1, "wx_lead"] == 1).all()
    assert (X.loc[~day1, "wx_lead"] == 2).all() and (~day1).sum() == 23  # 18:15-23:45 local


def test_new_forecaster_needs_only_a_class_and_a_config_entry() -> None:
    @register("dummy_zero_test")
    class Dummy:
        params: dict[str, Any] = {}

        def __init__(self, **params: Any) -> None:
            self.params = params

        def fit(self, train: pd.DataFrame) -> None:
            self.seen = len(train)

        def predict_quantiles(self, X: pd.DataFrame, quantiles: list[float]) -> pd.DataFrame:
            return pd.DataFrame({qcol(q): 0.0 for q in quantiles}, index=X.index)

    try:
        assert isinstance(make("dummy_zero_test"), Forecaster)
        st = synthetic_slot_table()
        c1 = {"split": {"start": "2026-04-01", "end": "2026-05-09", "test_from": "2026-05-01"},
              "timing": TIMING}
        cfg = {"forecasters": ["dummy_zero_test", "smart_persistence"],
               "quantiles": [0.1, 0.5, 0.9], "weather_features": False}
        res = backtest.run(st, cfg, c1, "demand", "day_ahead")
        assert (res["dummy_zero_test"] == 0).all()
        assert res["ts"].min() >= pd.Timestamp("2026-04-30T18:30Z")
        assert {"dummy_zero_test__q0.1", "smart_persistence__q0.9"} <= set(res.columns)
    finally:
        REGISTRY.pop("dummy_zero_test")


def test_unknown_forecaster_is_a_clear_error() -> None:
    with pytest.raises(KeyError, match="unknown forecaster"):
        make("no_such_model")


def test_baseline_quantiles_are_ordered_and_p50_is_the_point() -> None:
    st = synthetic_slot_table()
    pairs = issue.issue_pairs(st, "intraday", TIMING, pd.Timestamp("2026-04-10T00:00Z"),
                              pd.Timestamp("2026-04-30T00:00Z"))
    X = issue.build(st, pairs, "solar", "intraday", TIMING, weather=False)
    f = make("smart_persistence")
    f.fit(X[X["ts"] < "2026-04-25"])
    q = f.predict_quantiles(X[X["ts"] >= "2026-04-25"], [0.1, 0.5, 0.9])
    pd.testing.assert_series_equal(q["q0.5"], f.point(X[X["ts"] >= "2026-04-25"]).clip(lower=0),
                                   check_names=False)
    ok = q.notna().all(axis=1)
    assert (q.loc[ok, "q0.1"] <= q.loc[ok, "q0.9"] + 1e-12).all()


def test_capacity_hits_anchors_and_never_falls() -> None:
    idx = pd.date_range("2025-07-01", "2026-11-30", freq="15min", tz="UTC")
    hours = idx.tz_convert("Asia/Colombo").hour
    growth = np.linspace(1000, 1800, len(idx))
    solar = pd.Series(np.where((hours > 9) & (hours < 15), growth, 0.0), index=idx)
    cfg = {"anchors_mw": {"2024-12-31": 1290, "2026-03-31": 2700}, "envelope_from": "2025-07-01",
           "envelope_quantile": 0.99}
    cap = capacity.daily_capacity(solar, cfg, "2024-01-01", "2026-11-30")
    assert cap.loc["2024-12-31"] == pytest.approx(1290, rel=1e-6)
    assert cap.loc["2026-03-15"] == pytest.approx(2700, rel=1e-6)  # month of the last anchor
    assert cap.loc["2026-09-15"] > 2700  # keeps growing with the output after it
    assert cap.diff().dropna().min() >= -1e-9


def test_rooftop_fit_recovers_weights() -> None:
    rng = np.random.default_rng(0)
    idx = pd.date_range("2026-01-01", periods=2000, freq="15min", tz="UTC")
    ghi = pd.DataFrame(rng.uniform(0, 1000, (2000, 2)), index=idx, columns=["a", "b"])
    cap = pd.Series(1000.0, index=idx)
    y = (0.5 * ghi["a"] + 0.25 * ghi["b"]) / 1000 * cap
    m = rooftop.fit(y, ghi, cap)
    assert m.weights["a"] == pytest.approx(0.5, abs=1e-6)
    assert rooftop.scores(m.predict(ghi, cap), y, cap)["nmae_pct"] < 1e-6


def test_metrics_skip_night_solar_and_outage_days() -> None:
    df = pd.DataFrame({"y": [0.5, 0.0, 0.5], "a": [0.6, 0.3, 0.9],
                       "smart_persistence": [0.4, 0.0, 0.5], "target": "solar",
                       "cs_ghi_norm": [0.8, 0.0, 0.8], "outage": [False, False, True],
                       "curtailment": False,
                       "poya": False, "holiday": False, "weekend": False})
    t = metrics.table(df, ["a", "smart_persistence"]).set_index("model")
    assert t.loc["a", "n"] == 1
    assert t.loc["a", "nMAE_pct"] == pytest.approx(10.0)
    assert t.loc["smart_persistence", "skill"] == 0
    assert t.loc["a", "skill"] == pytest.approx(0.0)  # same abs error as the reference


def test_curtailment_days_left_out_of_solar_training_and_scoring_but_reported() -> None:
    st = synthetic_slot_table()
    c1 = {"split": {"start": "2026-04-01", "end": "2026-04-30", "test_from": "2026-04-21"},
          "timing": TIMING}
    cfg = {"forecasters": ["smart_persistence"], "quantiles": [0.1, 0.5, 0.9],
           "weather_features": False}
    res = backtest.run(st, cfg, c1, "solar", "day_ahead")
    curt_day = res["ts"].dt.tz_convert("Asia/Colombo").dt.date == date(2026, 4, 22)
    assert res.loc[curt_day, "curtailment"].all()
    normal = metrics.scored_rows(res)
    assert not normal["curtailment"].any() and not normal["outage"].any()
    group = metrics.scored_rows(res, "curtailment")
    assert len(group) and group["curtailment"].all()
    # demand keeps curtailment days in normal scoring
    dem = backtest.run(st, cfg, c1, "demand", "day_ahead")
    assert metrics.scored_rows(dem)["curtailment"].any()


def test_unusable_mask_and_lags_skip_curtailed_days_for_solar_only() -> None:
    st = synthetic_slot_table()
    assert issue.unusable(st, "solar").sum() == 2 * 96 and issue.unusable(st, "demand").sum() == 96
    t = pd.Timestamp("2026-04-23T12:30Z")  # 18:00 local on 23 Apr; target 24 Apr
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, pd.Timestamp("2026-04-23T18:30Z"),
                              pd.Timestamp("2026-04-24T18:30Z"))
    assert (pairs["issue_time"] == t).all()
    X = issue.build(st, pairs, "solar", "day_ahead", TIMING, weather=False)
    # hist avg for solar never reads 22 Apr (curtailed)
    noon = X[X["ts"] == pd.Timestamp("2026-04-24T06:30Z")].iloc[0]
    days = [pd.Timestamp("2026-04-23T06:30Z") - pd.Timedelta(days=j) for j in range(28)]
    vals = [st.loc[d, "solar_cf"] for d in days if d in st.index
            and d.tz_convert("Asia/Colombo").date() not in (date(2026, 4, 22), date(2026, 4, 20))]
    assert noon["y_histavg"] == pytest.approx(np.mean(vals))


def test_calendar_week_uses_same_weekday_and_holiday_as_sunday() -> None:
    st = synthetic_slot_table()
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, pd.Timestamp("2026-04-13T18:30Z"),
                              pd.Timestamp("2026-04-14T18:30Z"))  # 14 Apr 2026 (Tue, holiday)
    X = issue.build(st, pairs, "demand", "day_ahead", TIMING, weather=False)
    noon = X[X["ts"] == pd.Timestamp("2026-04-14T06:30Z")].iloc[0]
    assert noon["y_calweek"] == st.loc[pd.Timestamp("2026-04-12T06:30Z"), "demand_mw"]  # Sun 12th
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, pd.Timestamp("2026-04-20T18:30Z"),
                              pd.Timestamp("2026-04-21T18:30Z"))  # Tue 21st
    X = issue.build(st, pairs, "demand", "day_ahead", TIMING, weather=False)
    noon = X[X["ts"] == pd.Timestamp("2026-04-21T06:30Z")].iloc[0]
    # Tue 14th was a holiday -> two weeks back, Tue 7th
    assert noon["y_calweek"] == st.loc[pd.Timestamp("2026-04-07T06:30Z"), "demand_mw"]


def test_empirical_quantiles_and_probabilistic_scores() -> None:
    st = synthetic_slot_table()
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, pd.Timestamp("2026-04-28T18:30Z"),
                              pd.Timestamp("2026-04-29T18:30Z"))
    X = issue.build(st, pairs, "demand", "day_ahead", TIMING, weather=False,
                    quantiles=[0.1, 0.5, 0.9])
    q = make("empirical_quantiles").predict_quantiles(X, [0.1, 0.5, 0.9])
    assert (q["q0.1"] <= q["q0.5"]).all() and (q["q0.5"] <= q["q0.9"]).all()
    with pytest.raises(KeyError):
        make("empirical_quantiles").predict_quantiles(X.drop(columns=["hist_q0.1"]), [0.1])
    df = pd.DataFrame({"y": [1.0, 2.0, 3.0, 10.0], "m": 2.0, "m__q0.1": 1.5, "m__q0.9": 2.5,
                       "target": "demand", "cs_ghi_norm": 0.5, "outage": False,
                       "curtailment": False, "poya": False, "holiday": False, "weekend": False})
    t = metrics.table(df, ["m"]).iloc[0]
    assert t["cover80_pct"] == pytest.approx(25.0)  # only y=2 inside [1.5, 2.5]
    y = df["y"]
    expect = np.mean([np.maximum(q * (y - p), (q - 1) * (y - p)).mean()
                      for q, p in ((0.1, 1.5), (0.5, 2.0), (0.9, 2.5))])
    assert t["pinball_pct"] == pytest.approx(100 * expect / y.mean())


def test_sorted_quantile_matches_numpy() -> None:
    rng = np.random.default_rng(3)
    h = rng.normal(size=(500, 28))
    h[rng.random(h.shape) < 0.3] = np.nan
    h[0] = np.nan
    srt, cnt = np.sort(h, axis=1), np.sum(~np.isnan(h), axis=1)
    for q in (0.1, 0.5, 0.9):
        with np.errstate(all="ignore"), pytest.warns(RuntimeWarning):
            ref = np.nanquantile(h, q, axis=1)
        got = issue._sorted_quantile(srt, cnt, np.arange(500), q)
        np.testing.assert_allclose(got, ref, equal_nan=True)


def test_known_capacity_uses_only_completed_months() -> None:
    idx = pd.date_range("2025-07-01", "2026-11-30", freq="15min", tz="UTC")
    hours = idx.tz_convert("Asia/Colombo").hour
    solar = pd.Series(np.where((hours > 9) & (hours < 15), np.linspace(1000, 1800, len(idx)), 0.0),
                      index=idx)
    cfg = {"anchors_mw": {"2024-12-31": 1290, "2026-03-31": 2700}, "envelope_from": "2025-07-01",
           "envelope_quantile": 0.99}

    def known(s: pd.Series) -> pd.Series:
        return capacity.known_capacity(
            s, cfg, capacity.daily_capacity(s, cfg, "2024-01-01", "2026-11-30"))

    k = known(solar)
    assert k.loc["2026-04-01"] == pytest.approx(2700) == k.loc["2026-04-30"]  # March's value
    assert k.loc["2026-03-31"] < 2700  # March is not over yet
    later = solar.copy()
    later[later.index >= pd.Timestamp("2026-06-10", tz="UTC")] *= 3
    pd.testing.assert_series_equal(k[:"2026-06-30"], known(later)[:"2026-06-30"])


def test_solar_forecasts_use_known_capacity_and_are_scored_on_the_true_one() -> None:
    st = synthetic_slot_table()
    st["solar_mw"] = st["solar_cf"] * st["capacity_mw"]
    st["capacity_known_mw"] = np.where(st.index < pd.Timestamp("2026-04-30T18:30Z"), 2000.0, 2500.0)
    st["solar_cf_known"] = st["solar_mw"] / st["capacity_known_mw"]
    c1 = {"split": {"start": "2026-04-01", "end": "2026-05-09", "test_from": "2026-05-01"},
          "timing": TIMING}
    cfg = {"forecasters": ["persistence"], "quantiles": [0.1, 0.5, 0.9], "weather_features": False}
    r = backtest.run_full(st, cfg, c1, "solar", "day_ahead").test
    assert np.allclose(r["y"], st["solar_cf"].reindex(r["ts"]))  # scored on true capacity
    first = r[r["ts"] < pd.Timestamp("2026-05-01T18:30Z")]  # issued 30 April 18:00
    assert (first["capacity_known_mw"] == 2000).all()
    assert r["capacity_known_mw"].max() == 2500


def test_nwp_physical_recovers_a_simple_pv_plant_and_needs_weather() -> None:
    rng = np.random.default_rng(0)
    n = 2000
    ghi = rng.uniform(100, 1000, n)
    X = pd.DataFrame({"wx_shortwave_radiation__a": ghi, "wx_temperature_2m__a": 30.0,
                      "cs_ghi_norm": 0.9, "hour_local": 12, "target": "solar",
                      "ts": pd.date_range("2026-01-01", periods=n, freq="15min", tz="UTC")})
    X["y"] = 0.75 * ghi / 1000 * (1 - 0.004 * (30 + 0.03 * ghi - 25))
    f = make("nwp_physical")
    f.fit(X)
    assert np.allclose(f.predict_quantiles(X, [0.5])["q0.5"], X["y"], atol=1e-6)
    with pytest.raises(KeyError, match="weather_features"):
        f.predict_quantiles(X.drop(columns=["wx_shortwave_radiation__a"]), [0.5])
