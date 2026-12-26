"""C1-4 (M5): learned forecasters are plug-ins, cannot see the future, and learn a known signal."""

from __future__ import annotations

import sys
from typing import Any

import numpy as np
import pandas as pd
import pytest
from test_m2_forecast import TIMING, _perturb_future, synthetic_slot_table

from c1_curtailment import backtest, issue
from c1_curtailment.models import make, pretrained
from c1_curtailment.models.learned import feature_frame

QS = [0.1, 0.5, 0.9]
SMALL: dict[str, dict[str, Any]] = {
    "gbm_quantile": {"max_iter": 40, "min_samples_leaf": 20},
    "nn_quantile": {"hidden": 32, "epochs": 60, "members": 1, "batch": 128,
                    "lr": 3e-3}}


def frame(st: pd.DataFrame, target: str) -> pd.DataFrame:
    pairs = issue.issue_pairs(st, "day_ahead", TIMING, st.index[0] + pd.Timedelta(days=8),
                              st.index[-1])
    return issue.build(st, pairs, target, "day_ahead", TIMING, quantiles=QS)


@pytest.mark.parametrize("name", list(SMALL))
def test_learned_model_finds_the_signal_its_base_misses(name: str) -> None:
    if name == "nn_quantile":
        pytest.importorskip("torch")
    st = synthetic_slot_table()
    cloud = st[[c for c in st if "cloud_cover" in c and "fc_day" in c]]
    for c in cloud:                                  # the same forecast at every lead and point
        st[c] = cloud.iloc[:, 0]
    rng = np.random.default_rng(0)
    st["demand_mw"] = 2000 + 5 * cloud.iloc[:, 0] + rng.normal(0, 20, len(st))
    X = frame(st, "demand")
    half = X["ts"].quantile(0.7)
    train, test = X[X["ts"] < half], X[X["ts"] >= half]
    m, base = make(name, base="hist_avg", **SMALL[name]), make("hist_avg")
    m.fit(train)
    base.fit(train)
    q = m.predict_quantiles(test, QS)
    err = (q["q0.5"] - test["y"]).abs().mean()
    assert err < 0.4 * (base.predict_quantiles(test, QS)["q0.5"] - test["y"]).abs().mean()
    assert (q["q0.1"] <= q["q0.5"]).all() and (q["q0.5"] <= q["q0.9"]).all()
    again = make(name, base="hist_avg", **SMALL[name])
    again.fit(train)
    pd.testing.assert_frame_equal(again.predict_quantiles(test, QS), q)   # fixed seed


def test_features_never_hold_the_answer_the_plan_or_scoring_flags() -> None:
    cols = set(feature_frame(frame(synthetic_slot_table(), "solar")).columns)
    assert not cols & {"y", "pucsl_plan", *issue.SCORING_ONLY}
    assert {"cs_ghi_norm", "y_histavg", "csi_day"} <= cols
    assert not [c for c in feature_frame(frame(synthetic_slot_table(), "solar"), ("wx_",))
                if c.startswith("wx_")]


def test_solar_is_zero_at_night_and_never_negative() -> None:
    X = frame(synthetic_slot_table(), "solar")
    m = make("gbm_quantile", max_iter=10)
    m.fit(X)
    q = m.predict_quantiles(X, QS)
    assert (q[X["cs_ghi_norm"] == 0] == 0).all().all()
    assert (q >= 0).all().all()


def test_a_quantile_that_was_not_fitted_is_a_clear_error() -> None:
    X = frame(synthetic_slot_table(), "demand")
    m = make("gbm_quantile", max_iter=5)
    m.fit(X)
    with pytest.raises(ValueError, match="quantiles"):
        m.predict_quantiles(X, [0.05])


@pytest.mark.parametrize("target", ["solar", "demand"])
def test_history_window_does_not_change_when_the_future_changes(target: str) -> None:
    st = synthetic_slot_table()
    t = pd.Timestamp("2026-04-25T12:30Z")
    end = t + pd.Timedelta(hours=30)
    a = issue.History(st, target, TIMING).window(t, end, 960)
    b = issue.History(_perturb_future(st, t), target, TIMING).window(t, end, 960)
    pd.testing.assert_frame_equal(a[["y"]], b[["y"]])
    assert a.loc[a.index >= t, "y"].isna().all()
    assert a.index[-1] == end
    # weather one day ahead is out by 18:00; beyond 24 h only the two-day-ahead forecast is
    late = t + pd.Timedelta(hours=25)
    cols = [c for c in st if c.startswith("fc_day2_shortwave")]
    assert a.loc[late, "wx_shortwave_radiation"] == pytest.approx(st.loc[late, cols].mean())


class _FakePipeline:
    """Stands in for the 0.5 GB model: repeats the value one day earlier."""

    def predict_quantiles(self, inputs: list[Any], prediction_length: int,
                          quantile_levels: list[float], batch_size: int) -> tuple[Any, None]:
        class T:
            def __init__(self, a: np.ndarray) -> None:
                self.a = a

            def float(self) -> T:
                return self

            def numpy(self) -> np.ndarray:
                return self.a

        out = []
        for x in inputs:
            assert all(len(v) == prediction_length for v in x["future_covariates"].values())
            v = np.resize(x["target"][-96:], prediction_length)
            out.append([T(np.repeat(v[:, None], len(quantile_levels), axis=1))])
        return out, None


def test_chronos_plugin_runs_from_config_and_lines_up_with_the_slots(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pretrained, "_pipeline", lambda *a: _FakePipeline())
    st = synthetic_slot_table()
    cfg = {"forecasters": ["persistence", {"name": "chronos2", "label": "c2",
                                           "params": {"context_days": 5}}],
           "quantiles": QS, "data": {"start": "2026-04-01", "test_from": "2026-05-01",
                                     "end": "2026-05-08"}}
    res = backtest.run(st, cfg, {"split": {}, "timing": TIMING}, "demand", "day_ahead")
    # day-ahead persistence = same slot on the latest observed day = what the fake model repeats
    np.testing.assert_allclose(res["c2"], res["persistence"], rtol=1e-5)


def test_importing_the_models_does_not_load_torch() -> None:
    import subprocess
    code = "import c1_curtailment.models, sys; sys.exit('torch' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_gain_over_is_negative_for_the_better_model_and_zero_for_a_copy() -> None:
    from c1_curtailment import metrics
    rng = np.random.default_rng(0)
    n = 96 * 28
    df = pd.DataFrame({"ts": pd.date_range("2026-05-01", periods=n, freq="15min", tz="UTC"),
                       "target": "demand", "cs_ghi_norm": 1.0, "y": 100 + rng.normal(0, 10, n)})
    for name, err in (("ref", 10.0), ("good", 5.0)):
        df[name] = df["y"] + rng.normal(0, err, n)
        df[f"{name}__q0.1"], df[f"{name}__q0.9"] = df[name] - 1.28 * err, df[name] + 1.28 * err
    for c in ("", "__q0.1", "__q0.9"):
        df[f"copy{c}"] = df[f"ref{c}"]
    g = metrics.gain_over(df, ["good", "copy", "ref"], "ref").set_index("model")
    assert g.loc["good", "p95"] < -40
    assert g.loc["copy", ["change_pct", "p5", "p95"]].abs().max() < 1e-9


def test_every_thesis_config_exists_and_extends_works() -> None:
    from c1_curtailment import settings
    from c1_curtailment.run import load_config
    from helios_common.config import repo_root
    d = settings.COMPONENT_DIR / "eval/configs"
    mk = (repo_root() / "Makefile").read_text().replace("\\\n", " ")
    names = next(x for x in mk.splitlines() if x.startswith("C1_THESIS")).split("=")[1].split()
    for n in names:
        assert load_config(d / f"{n}.yaml")["kind"]
    a, b = load_config(d / "allocation.yaml"), load_config(d / "allocation_m3.yaml")
    assert b == {**a, "surplus_run": "surplus", "shortfall_diagnosis": True,
                 "sweep_methods": ["lp_fair"], "risk_sweep": None}     # as first reported


def test_forecasters_can_differ_by_mode() -> None:
    cfg = {"forecasters": {"solar": {"day_ahead": ["a", {"name": "b", "label": "c"}],
                                     "intraday": ["a"]}, "demand": ["a"]}}
    assert backtest.model_names(cfg, "solar", "intraday") == ["a"]
    assert backtest.model_names(cfg, "solar") == ["a", "c"]
    assert backtest.spec_for(cfg, "solar", "c", "day_ahead") == {"name": "b", "label": "c"}
    assert backtest.forecasters_for(cfg, "demand", "intraday") == ["a"]


def test_ablation_config_changes_one_input_group_per_copy() -> None:
    """M7: every ablated copy has the full model's settings plus one exclusion, and the calendar
    exclusion really removes every calendar column (also the same-day-type references)."""
    from c1_curtailment import backtest, run, settings
    from c1_curtailment.models.learned import feature_frame

    cfg = run.load_config(settings.COMPONENT_DIR / "eval/configs/ablation_forecasts.yaml")
    for target in cfg["targets"]:
        for mode in cfg["modes"]:
            specs = backtest.forecasters_for(cfg, target, mode)
            full = specs[0]["params"]
            assert backtest.label(specs[0]) + "+cal" == cfg["compare_to"][mode][target]
            for s in specs[1:]:
                changed = {k for k, v in s["params"].items() if full.get(k) != v}
                assert changed <= {"exclude", "covariates", "base"}, s
                assert s["name"] == specs[0]["name"]
    nocal = backtest.forecasters_for(cfg, "demand", "day_ahead")[2]["params"]["exclude"]
    X = pd.DataFrame(0.0, index=range(2), columns=[
        "lead_slots", "weekday", "weekend", "holiday", "poya", "adjacent", "doy_sin",
        "y_calweek", "y_daytype", "y_daytype_cut", "y_histavg", "wx_temperature_2m__x"])
    left = set(feature_frame(X, tuple(nocal)).columns)
    assert left == {"lead_slots", "doy_sin", "y_histavg", "wx_temperature_2m__x"}
