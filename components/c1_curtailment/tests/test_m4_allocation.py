"""C1-3 (M4): the cut is always met or refused, limits are valid, fairness does what it says."""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as hs
from jsonschema import Draft202012Validator

from c1_curtailment import allocate as al
from c1_curtailment import fleet, m4
from helios_common.config import repo_root

PARAMS = {"delta": 0.05, "delta_mode": "absolute"}


def request(n: int = 6, slots: int = 3, share: float = 0.4, seed: int = 0,
            r_max: float = 1.0) -> al.Request:
    rng = np.random.default_rng(seed)
    cap = rng.uniform(0.2, 10, n)
    avail = cap * rng.uniform(0.05, 1.0, (slots, n))
    return al.Request([f"P{i:04d}" for i in range(1, n + 1)], cap, rng.uniform(8000, 25000, n),
                      avail, share * r_max * avail.sum(axis=1), np.full(n, r_max),
                      scen=np.minimum(avail[:, :, None] * rng.uniform(0.3, 1.5, (slots, 1, 30)),
                                      cap[None, :, None]))


@pytest.mark.parametrize("method", sorted(al.METHODS))
@settings(max_examples=25, deadline=None)
@given(n=hs.integers(1, 12), slots=hs.integers(1, 5), share=hs.floats(0, 1),
       seed=hs.integers(0, 10_000), r_max=hs.floats(0.3, 1),
       delta=hs.floats(0.001, 0.3), mode=hs.sampled_from(["absolute", "relative"]))
def test_required_cut_is_always_met_and_limits_are_valid(
        method: str, n: int, slots: int, share: float, seed: int, r_max: float, delta: float,
        mode: str) -> None:
    q = request(n, slots, share, seed, r_max)
    a = al.allocate(q, method, {"delta": delta, "delta_mode": mode})
    assert ((a.limit_pct >= 0) & (a.limit_pct <= 100)).all()
    assert (a.limit_pct == np.round(a.limit_pct)).all()
    out = al.output_under(a.limit_pct, q.avail, q.cap)
    assert (q.avail.sum(axis=1) - out.sum(axis=1) >= q.required - 1e-4).all()


@pytest.mark.parametrize("method", sorted(al.METHODS))
@settings(max_examples=10, deadline=None)
@given(seed=hs.integers(0, 10_000), extra=hs.floats(0.01, 5))
def test_impossible_cut_gives_a_flagged_best_effort_plan(method: str, seed: int,
                                                         extra: float) -> None:
    q = request(seed=seed, share=0.5)
    need = q.required.copy()
    need[1] = q.avail[1].sum() + extra       # only one slot is impossible
    a = al.allocate(replace(q, required=need), method, PARAMS)
    assert a.insufficient and a.short_mw == pytest.approx([0, extra, 0])
    assert (a.limit_pct[1] == 0).all()       # everything off there ...
    assert (a.cut.sum(axis=1)[[0, 2]] >= need[[0, 2]] - 1e-4).all()      # ... the rest is covered
    assert not al.allocate(q, method, PARAMS).insufficient


def test_bad_input_is_refused() -> None:
    q = request()
    nan = q.avail.copy()
    nan[0, 0] = np.nan
    with pytest.raises(ValueError, match="missing or negative"):
        al.allocate(al.Request(q.plant_ids, q.cap, q.price, nan, q.required, q.r_max), "equal_pct")
    with pytest.raises(ValueError, match="above rated power"):
        al.allocate(al.Request(q.plant_ids, q.cap / 10, q.price, q.avail, q.required, q.r_max),
                    "equal_pct")
    with pytest.raises(ValueError, match="unknown allocation method"):
        al.allocate(q, "nope")


def test_limit_is_a_share_of_rated_power_not_of_current_output() -> None:
    q = al.Request(["P0001"], np.array([100.0]), np.array([15000.0]), np.array([[60.0]]),
                   np.array([15.0]), np.ones(1))
    a = al.allocate(q, "equal_pct")
    assert a.limit_pct[0, 0] == 45
    assert a.loss_lkr[0, 0] == pytest.approx(15 * 0.25 * 15000)


def test_simple_methods_share_as_named() -> None:
    q = al.Request(["P0001", "P0002", "P0003"], np.array([10.0, 5, 5]),
                   np.array([10000.0, 10000, 20000]), np.array([[8.0, 4, 2]]), np.array([6.0]),
                   np.ones(3))
    cut = {m: al.METHODS[m](q, PARAMS)[0][0] for m in al.METHODS if m != "lp_fair_scenario"}
    assert cut["full_shutdown"] == pytest.approx([8, 0, 0])            # largest only
    assert cut["equal_pct"] / q.avail[0] == pytest.approx([6 / 14] * 3)
    assert cut["pro_rata_capacity"] == pytest.approx([3, 1.5, 1.5])
    lost_income = cut["revenue_weighted"] * q.price / (q.avail[0] * q.price)
    assert lost_income[0] == pytest.approx(lost_income[1]) == pytest.approx(2 * lost_income[2])


def test_waterfill_respects_ceilings_and_total() -> None:
    x = al.waterfill(np.array([1.0, 1, 2]), np.array([1.0, 10, 10]), 9)
    assert x == pytest.approx([1, 8 / 3, 16 / 3])


@pytest.mark.parametrize(("mode", "delta"), [("absolute", 0.02), ("relative", 0.2)])
def test_lp_stays_inside_the_band_and_beats_fair_methods_on_revenue(mode: str,
                                                                   delta: float) -> None:
    q = request(n=8, slots=6, share=0.3, seed=3)
    cut, relaxed = al.lp_fair(q, {"delta": delta, "delta_mode": mode})
    assert relaxed == pytest.approx(0, abs=1e-3)
    loss = (cut * q.price).sum(axis=0)
    share, cap = loss / loss.sum(), q.cap / q.cap.sum()
    assert (np.abs(share - cap) <= (delta * cap if mode == "relative" else delta) + 1e-6).all()
    loose, _ = al.lp_fair(q, {"delta": 1.0})
    assert (loose * q.price).sum() <= loss.sum() + 1e-6


def test_band_gives_way_to_the_cut_and_says_so() -> None:
    """Everything must be cut, so nobody can choose the shares: the band is exceeded."""
    q = request(share=1.0)
    a = al.allocate(q, "lp_fair", {"delta": 0.001})
    assert a.relaxed_lkr > 0 and a.limit_pct.max() == 0


def test_memory_gives_a_plant_that_lost_a_lot_less_to_lose() -> None:
    q = al.Request(["P0001", "P0002"], np.array([5.0, 5]), np.array([15000.0, 15000]),
                   np.array([[4.0, 4]]), np.array([3.0]), np.ones(2),
                   history=np.array([8000.0, 0]))
    p = {"delta": 0.01}
    assert al.lp_fair(q, p)[0][0] == pytest.approx([1.5, 1.5], abs=0.1)
    mem = al.METHODS["lp_fair_memory"](q, p)[0][0]
    assert mem[0] < 0.6 and mem.sum() == pytest.approx(3)


def _expected_loss(q: al.Request, limit_pct: np.ndarray) -> np.ndarray:
    assert q.scen is not None
    out = np.minimum(q.scen, (limit_pct / 100 * q.cap)[:, :, None])
    return np.asarray(((q.scen - out).mean(axis=2) * q.price).sum(axis=0))


def test_scenario_lp_has_the_lowest_average_loss_and_keeps_the_band() -> None:
    q = request(n=8, slots=6, share=0.3, seed=3)
    # without a band, no other plan that caps every plant at or below its forecast can be better
    free = al.allocate(q, "lp_fair_scenario", {"delta": 1.0})
    for m in ("equal_pct", "pro_rata_capacity", "revenue_weighted"):
        other = _expected_loss(q, al.allocate(q, m).limit_pct).sum()
        assert _expected_loss(q, free.limit_pct).sum() < other
    s = al.allocate(q, "lp_fair_scenario", {"delta": 0.1, "delta_mode": "relative"})
    ls = _expected_loss(q, s.limit_pct)
    share = ls / ls.sum() / (q.cap / q.cap.sum())
    # the band holds for the average loss (whole-percent rounding and the 20 steps add a little)
    assert share.min() > 0.87 and share.max() < 1.13


def test_scenario_lp_keeps_the_risk_level() -> None:
    """In 90 % of the scenarios the limits cut enough, also when weak sun meets weak demand."""
    q = request(n=8, slots=6, share=0.3, seed=5)
    assert q.scen is not None
    total = q.scen.sum(axis=1)
    rng = np.random.default_rng(0)
    surplus = total - total.mean(axis=1, keepdims=True) * rng.uniform(0.3, 1.0, total.shape)
    need = al.ceiling_cut(q.avail, total, surplus, 0.9)
    a = al.allocate(replace(q, required_scen=need), "lp_fair_scenario", PARAMS)
    out = np.minimum(q.scen, (a.limit_pct / 100 * q.cap)[:, :, None]).sum(axis=1)
    assert ((total - out >= surplus - 1e-6).mean(axis=1) >= 0.9).all()


@pytest.mark.parametrize("method", sorted(al.METHODS))
def test_plants_that_do_not_obey_limits_get_none(method: str) -> None:
    q = request(seed=2, share=0.2)
    r_max = np.array([1.0, 1, 1, 1, 0, 0])
    a = al.allocate(replace(q, r_max=r_max, required=0.5 * (q.avail * r_max).sum(axis=1)), method,
                    {"delta": 0.2, "delta_mode": "relative"})
    assert (a.limit_pct[:, 4:] == 100).all() and a.relaxed_lkr == pytest.approx(0, abs=1)


def test_controllable_picks_the_largest_plants_near_the_share() -> None:
    p = pd.DataFrame({"cap_mw": [1.0, 5, 3, 1]})
    assert list(m4.controllable(p, 0.5)) == [False, True, False, False]
    assert m4.controllable(p, 1.0).all()


def test_jain_and_ratio() -> None:
    assert al.jain(np.ones(4)) == 1
    assert al.jain(np.array([1.0, 0, 0, 0])) == 0.25
    assert al.fairness_ratio(np.array([2.0, 1]), np.array([2.0, 1])) == pytest.approx([1, 1])


PLANTS = pd.DataFrame({"plant_id": ["P0001", "P0002"], "type": ["ground", "rooftop"],
                       "capacity_kw": [5000.0, 500.0], "cap_mw": [5.0, 0.5],
                       "tariff_lkr_per_kwh": [10.0, 17.46], "weather_point": ["a", "b"]})


def test_plant_output_keeps_the_total_and_follows_irradiance() -> None:
    ghi = pd.DataFrame({"a": [500.0, 0, 900], "b": [1000.0, 0, 900]})
    out = fleet.plant_output(np.array([2.0, 0.1, 5.5]), ghi, PLANTS)
    assert out.sum(axis=1) == pytest.approx([2.0, 0.1, 5.5])
    assert out[0, 1] / 0.5 == pytest.approx(min(1.0, 2 * out[0, 0] / 5))
    assert (out <= PLANTS["cap_mw"].to_numpy() + 1e-9).all()


def _tables(days: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    ts = pd.date_range("2026-05-01T04:30Z", periods=4, freq="15min")
    ts = ts.append([ts + pd.Timedelta(days=i) for i in range(1, days)])
    sp = pd.DataFrame({"ts": ts, "cs_ghi_norm": 0.8, "capacity_known_mw": 2750.0,
                       "solar_p50_mw": 1500.0, "solar_real_mw": 1400.0,
                       "required_mw": [0.0, 300, 300, 0] * days, "observed_mw": 200.0})
    sp["date_local"] = sp["ts"].dt.tz_convert("Asia/Colombo").dt.date
    return sp, pd.DataFrame({"a": [700.0] * len(ts), "b": [500.0] * len(ts)})


def _days(sp: pd.DataFrame, fc: pd.DataFrame, act: pd.DataFrame) -> list[m4.Day]:
    return m4.prepare(m4.Inputs(sp, fc, act), PLANTS, sp["date_local"].unique(), np.ones(2))


def test_simulation_applies_limits_to_real_output_and_plans_never_see_it() -> None:
    sp, ghi = _tables()
    p = {**PARAMS, "memory_days": 30}
    r, loss, plans = m4.simulate(_days(sp, ghi, ghi), "equal_pct", p)
    assert len(plans) == len(loss) == 3 and (loss.to_numpy() > 0).all()
    # half of the slots get no limit; they still have 200 MW observed surplus, so are not covered
    assert r["not_covered_pct"] == pytest.approx(50)
    real = sp.assign(solar_real_mw=900.0, observed_mw=-50.0)
    _, _, same = m4.simulate(_days(real, ghi, ghi * 0.5), "equal_pct", p)
    for d in plans:
        assert (same[d][1].limit_pct == plans[d][1].limit_pct).all()


def test_extra_fairness_measures() -> None:
    sp, ghi = _tables()
    r, _, _ = m4.simulate(_days(sp, ghi, ghi), "equal_pct", PARAMS)
    assert r["jain_energy"] == pytest.approx(1, abs=5e-3)      # same % for all, up to rounding
    s, loss, _ = m4.simulate(_days(sp, ghi, ghi), "full_shutdown", PARAMS)
    assert s["jain_energy"] == pytest.approx(0.5)              # one of two plants carries it all
    assert s["worst_loss_pct"] == pytest.approx(50)            # off in half of the slots
    assert s["worst_lkr_per_kw"] == pytest.approx(loss["P0001"].sum() / 5000)


def test_equal_safety_finds_the_smallest_factor_that_is_safe_enough() -> None:
    sp, ghi = _tables()
    sp["observed_mw"] = np.where(sp["required_mw"] > 0, 400.0, -1.0)   # the plan cuts 300 of 1500
    days = _days(sp.assign(solar_real_mw=1500.0), ghi, ghi)
    first = m4.simulate(days, "equal_pct", PARAMS)[0]
    assert first["not_covered_pct"] == pytest.approx(50)
    k, r = m4.equal_safety(days, "equal_pct", PARAMS, 0.0, first)
    assert r["not_covered_pct"] == 0 and 1.24 <= k <= 1.34
    assert r["cut_mwh"] > first["cut_mwh"]
    same_k, _ = m4.equal_safety(days, "equal_pct", PARAMS, 50.0, first)
    assert same_k < 1                                          # already safe enough: cut less


def test_plan_message_and_explanations() -> None:
    sp, ghi = _tables(1)
    d = sp["date_local"].iloc[0]
    sp.loc[1, "required_mw"] = 1600.0                          # more than all solar: best effort
    _, _, plans = m4.simulate(_days(sp, ghi, ghi), "lp_fair", PARAMS)
    q, a = plans[d]
    starts = pd.DatetimeIndex(sp.loc[sp["required_mw"] > 0, "ts"])
    msg = m4.plan_message(d, starts, pd.Timestamp("2026-04-30T12:30Z"), q, a, "lp_fair", 0.9)
    schema = json.loads((repo_root() / "shared/schemas/allocation_plan.v1.json").read_text())
    Draft202012Validator(schema).validate(msg)
    assert msg["slots"][0]["start"] == "2026-05-01T04:45:00Z" and len(msg["slots"]) == 2
    assert msg["insufficient"] and msg["slots"][0]["shortfall_mw"] == pytest.approx(0.2, abs=1e-3)
    assert msg["slots"][1]["shortfall_mw"] == 0
    lines = al.explain(q, a, PLANTS, starts, "because.")
    assert len(lines) == 2
    assert "P0001 (ground, 5,000 kW)" in lines[0]
    assert "between 10:15 and 10:45" in lines[0] or "no limit" in lines[0]


def test_controllable_share_counts_impossible_slots() -> None:
    sp, _ = _tables(1)
    t = m4.controllable_table(sp, [0.1, 1.0])
    assert list(t["cut not possible, slots"]) == [2, 0]


def test_missed_slots_agrees_with_the_not_covered_share() -> None:
    q = request(n=6, slots=4, share=0.3, seed=5)
    real = q.avail * 0.8                      # weaker sun than forecast: the limits cut less
    day = m4.Day(date=pd.Timestamp("2026-05-01").date(), q=q, on=np.arange(4), real=real,
                 starts=pd.date_range("2026-05-01T06:00Z", periods=4, freq="15min"),
                 observed=q.required.copy())
    r, _, plans = m4.simulate([day], "equal_pct", {})
    n = m4.missed_slots([day], plans)
    assert n.sum() > 0
    assert 100 * n.sum() / 4 == pytest.approx(r["not_covered_pct"])


def test_risk_sweep_uses_the_stored_quantile_and_a_higher_level_cuts_more() -> None:
    sp, ghi = _tables()
    sp["risk_0.9"] = sp["required_mw"]
    sp["risk_0.95"] = np.where(sp["required_mw"] > 0, 450.0, -20.0)   # raw quantile, may be < 0
    sp["observed_mw"] = np.where(sp["required_mw"] > 0, 400.0, -1.0)
    x = m4.Inputs(sp.assign(solar_real_mw=1500.0), ghi, ghi)
    dates = list(sp["date_local"].unique())
    t = m4.risk_table(x, PLANTS, dates, {**PARAMS, "r_max": 1.0}, [0.9, 0.95], ["equal_pct"])
    main = m4.simulate(_days(sp.assign(solar_real_mw=1500.0), ghi, ghi), "equal_pct", PARAMS)[0]
    lo, hi = t.set_index("risk_level").loc[0.9], t.set_index("risk_level").loc[0.95]
    assert lo["lost_mlkr"] == pytest.approx(main["lost_mlkr"])       # 0.9 = the main case
    assert hi["cut_mwh"] > lo["cut_mwh"] and hi["not_covered_pct"] < lo["not_covered_pct"]
    with pytest.raises(KeyError, match="risk_0.8"):
        m4.risk_table(x, PLANTS, dates, {**PARAMS, "r_max": 1.0}, [0.8], ["equal_pct"])
