"""One row per 15-min slot (UTC slot start): targets, weather, clear-sky, calendar, time (spec).

Targets
  solar_mw    = ground solar + rooftop (PUCSL series where published, own estimate before)
  solar_cf    = solar_mw / installed solar capacity that day (capacity factor, 0-1)
  solar_cf_known = the same with the capacity known on that day (last completed month)
  demand_mw   = sum of all actual sources incl. rooftop (BESS sign as given; charging reduces)
  grid_demand_mw = demand_mw - rooftop

Weather: Open-Meteo hourly values aligned to slot centres. Radiation and precipitation are means
over the hour before their label, so they are centred 30 min earlier; the rest are instantaneous.
Forecast columns keep their lead: fc_day0_* / fc_day1_* (availability is applied in `issue`).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pvlib

from c1_curtailment import capacity, rooftop

WX_VARS = ["shortwave_radiation", "cloud_cover", "temperature_2m", "relative_humidity_2m",
           "precipitation"]
HOUR_MEAN_VARS = {"shortwave_radiation", "precipitation"}
CENTROID = (7.87, 80.70)  # Sri Lanka, for solar elevation
SLOT = pd.Timedelta(minutes=15)
HALF = pd.Timedelta(minutes=7.5)
SEASONS = {12: "NE_monsoon", 1: "NE_monsoon", 2: "NE_monsoon", 3: "inter_monsoon_1",
           4: "inter_monsoon_1", 5: "SW_monsoon", 6: "SW_monsoon", 7: "SW_monsoon",
           8: "SW_monsoon", 9: "SW_monsoon", 10: "inter_monsoon_2", 11: "inter_monsoon_2"}


def slot_index(start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    return pd.date_range(start, end, freq="15min", tz="UTC", name="ts")


def hourly_to_slots(w: pd.DataFrame, slots: pd.DatetimeIndex) -> pd.DataFrame:
    """Hourly frame (UTC hour labels, one column per var) -> values at slot centres."""
    centres = slots + HALF
    out = {}
    for col in w.columns:
        s = w[col].dropna()
        if col.split("__")[0] in HOUR_MEAN_VARS:
            s.index = s.index - pd.Timedelta(minutes=30)
        u = s.reindex(s.index.union(centres)).interpolate("time", limit=8, limit_area="inside")
        out[col] = u.reindex(centres).to_numpy()
    df = pd.DataFrame(out, index=slots)
    if "shortwave_radiation" in {c.split("__")[0] for c in df.columns}:
        rad = [c for c in df.columns if c.startswith("shortwave_radiation")]
        df[rad] = df[rad].clip(lower=0)
    return df


def _wide_weather(df: pd.DataFrame, prefix: str, slots: pd.DatetimeIndex) -> pd.DataFrame:
    w = df.pivot_table(index="ts", columns="point", values=WX_VARS)
    w.columns = [f"{v}__{p}" for v, p in w.columns]
    s = hourly_to_slots(w, slots)
    s.columns = [f"{prefix}_{c}" for c in s.columns]
    return s


def actual_ghi(weather_actual: pd.DataFrame, slots: pd.DatetimeIndex) -> pd.DataFrame:
    """Actual irradiance per slot, one column per weather point (for replaying plans, M4)."""
    w = _wide_weather(weather_actual, "act", slots)
    pre = "act_shortwave_radiation__"
    return w[[c for c in w.columns if c.startswith(pre)]].rename(columns=lambda c: c[len(pre):])


def clearsky(slots: pd.DatetimeIndex, points: dict[str, list[float]]) -> pd.DataFrame:
    """Mean clear-sky GHI over the weather points (Ineichen) and solar elevation at the centroid."""
    t = slots + HALF
    ghi = []
    for lat, lon in points.values():
        cs = pvlib.location.Location(lat, lon, tz="UTC").get_clearsky(t, model="ineichen")
        ghi.append(cs["ghi"].to_numpy())
    pos = pvlib.solarposition.get_solarposition(t, *CENTROID)
    return pd.DataFrame({"cs_ghi": np.mean(ghi, axis=0), "sun_elev": pos["apparent_elevation"]
                         .to_numpy()}, index=slots)


def calendar_features(slots: pd.DatetimeIndex, cal: pd.DataFrame) -> pd.DataFrame:
    local = slots.tz_convert("Asia/Colombo")
    c = cal.set_index(pd.to_datetime(cal["date"]))
    d = pd.DatetimeIndex(local.date)
    out = pd.DataFrame(index=slots)
    for col in ("weekday", "weekend", "holiday", "poya", "adjacent", "outage", "curtailment",
                "event"):
        out[col] = c[col].reindex(d).to_numpy()
    out["daytype"] = np.where(out["holiday"].astype(bool) | (out["weekday"] == 6), "sun_hol",
                              np.where(out["weekday"] == 5, "sat", "work"))
    out["date_local"] = d
    out["slot_of_day"] = local.hour * 4 + local.minute // 15
    hour = local.hour + local.minute / 60 + 7.5 / 60
    doy = local.day_of_year
    out["hour_sin"], out["hour_cos"] = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    year_angle = 2 * np.pi * doy / 365.25
    out["doy_sin"], out["doy_cos"] = np.sin(year_angle), np.cos(year_angle)
    out["season"] = [SEASONS[m] for m in local.month]
    return out


def dispatch_groups(dispatch: pd.DataFrame, kind: str, groups: dict[str, str],
                    slots: pd.DatetimeIndex) -> pd.DataFrame:
    d = dispatch[dispatch["kind"] == kind]
    g = d.assign(group=d["energy_type"].map(groups).fillna("other"))
    w = g.pivot_table(index="ts", columns="group", values="mw", aggfunc="sum")
    return w.reindex(slots)


def build(tables: dict[str, pd.DataFrame], c1: dict[str, Any], points: dict[str, list[float]],
          ) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return (slot table, info). info holds the rooftop fit and capacity anchors for the report."""
    disp = tables["dispatch"]
    act_ts = disp.loc[disp["kind"] == "actual", "ts"]
    slots = slot_index(act_ts.min(), act_ts.max())
    act = dispatch_groups(disp, "actual", c1["source_groups"], slots)
    present = act.notna().any(axis=1)

    cs = clearsky(slots, points)
    cal = calendar_features(slots, tables["calendar"])
    wa = _wide_weather(tables["weather_actual"], "act", slots)
    fc = []
    for lead, g in tables["weather_forecast"].groupby("issue_lead"):
        fc.append(_wide_weather(g, f"fc_{lead}", slots))

    # ground solar: no output at night
    ground = act.get("solar_ground", pd.Series(np.nan, index=slots)).copy()
    ground[(cs["sun_elev"] < -2) & ground.notna()] = 0.0
    ground = ground.clip(lower=0)

    # capacity from observed solar where the PUCSL rooftop series exists
    pucsl_roof = act.get("solar_rooftop", pd.Series(np.nan, index=slots))
    observed_total = (ground + pucsl_roof).where(pucsl_roof.notna())
    cap_day = capacity.daily_capacity(observed_total.dropna(), c1["capacity"],
                                      str(cal["date_local"].min().date()),
                                      str(cal["date_local"].max().date()))
    cap = pd.Series(cap_day.reindex(cal["date_local"]).to_numpy(), index=slots)
    roof_cap = cap * c1["capacity"]["rooftop_share"]
    known_day = capacity.known_capacity(observed_total.dropna(), c1["capacity"], cap_day)
    cap_known = pd.Series(known_day.reindex(cal["date_local"]).to_numpy(), index=slots)

    # rooftop: PUCSL series where present, own estimate elsewhere
    ghi = wa[[c for c in wa.columns if c.startswith("act_shortwave_radiation__")]]
    ghi.columns = [c.split("__")[1] for c in ghi.columns]
    rf = c1["rooftop_estimate"]
    ok = ~(cal["outage"].astype(bool) | cal["curtailment"].astype(bool))
    win = (slots >= pd.Timestamp(str(rf["fit"][0]), tz="Asia/Colombo")) & \
          (slots < pd.Timestamp(str(rf["fit"][1]), tz="Asia/Colombo") + pd.Timedelta(days=1))
    model = rooftop.fit(pucsl_roof[win & ok], ghi[win & ok], roof_cap[win & ok])
    est = model.predict(ghi, roof_cap)
    chk = (slots >= pd.Timestamp(str(rf["check"][0]), tz="Asia/Colombo")) & \
          (slots < pd.Timestamp(str(rf["check"][1]), tz="Asia/Colombo") + pd.Timedelta(days=1))
    info = {"rooftop_weights": model.weights.round(4).to_dict(),
            "rooftop_fit": rooftop.scores(est[win & ok], pucsl_roof[win & ok], roof_cap[win & ok]),
            "rooftop_check": rooftop.scores(est[chk & ok], pucsl_roof[chk & ok],
                                            roof_cap[chk & ok]),
            "capacity_mw_by_month": {k.strftime("%Y-%m"): v for k, v in
                                     cap_day.resample("MS").first().round(0).items()},
            "capacity_known_mw_by_month": {k.strftime("%Y-%m"): v for k, v in
                                           known_day.resample("MS").first().round(0).items()}}
    # stability of the point weights: refit on each quarter of the fit window
    by_q = {}
    sel = slots[win & ok]
    quarter = [f"{t.year}Q{(t.month - 1) // 3 + 1}" for t in sel.tz_convert("Asia/Colombo")]
    for q, idx in pd.Series(sel, index=sel).groupby(quarter):
        m_q = rooftop.fit(pucsl_roof[idx.index], ghi.loc[idx.index], roof_cap[idx.index])
        by_q[q] = m_q.weights.round(3).to_dict()
    info["rooftop_weights_by_quarter"] = by_q
    # PUCSL rooftop series reporting 0 all day while the weather says panels produced: a data
    # gap, not a cut. Demand uses our estimate there; the solar target is unusable that day.
    day = cal["date_local"]
    p_day = pucsl_roof.groupby(day).sum(min_count=1)
    e_day = est.groupby(day).sum(min_count=1)
    gap_days = p_day.index[(p_day == 0) & (e_day > 0.5 * e_day.median())]
    data_gap = pd.Series(day.isin(gap_days).to_numpy(), index=slots)
    info["rooftop_gap_days"] = [str(d.date()) for d in gap_days]
    pucsl_roof = pucsl_roof.where(~data_gap)
    roof = pucsl_roof.where(pucsl_roof.notna(), est.where(present))

    t = pd.DataFrame(index=slots)
    t["rooftop_mw"] = roof
    t["rooftop_est_mw"] = est.where(present)  # own estimate everywhere, for the join check
    # rooftop power to add back when rebuilding the surplus: only shortfalls too large to be the
    # estimate's own error (threshold from the fit window, i.e. before the test period)
    thr = float(c1["surplus"]["addback_min_nmae"]) * info["rooftop_fit"]["nmae_pct"] / 100
    short = (est - pucsl_roof).where(present)
    t["rooftop_addback_mw"] = short.where(short > thr * roof_cap, 0.0)
    info["addback_threshold_pct_of_rooftop_capacity"] = 100 * thr
    t["rooftop_source"] = np.where(pucsl_roof.notna(), "pucsl",
                                   np.where(data_gap, "estimate_gap",
                                            np.where(present, "estimate", "")))
    t["data_gap"] = data_gap
    t["solar_ground_mw"] = ground
    t["solar_mw"] = ground + roof
    t["capacity_mw"] = cap
    t["capacity_known_mw"] = cap_known
    t["solar_cf"] = t["solar_mw"] / cap  # for scoring
    t["solar_cf_known"] = t["solar_mw"] / cap_known  # what forecasters see
    others = act.drop(columns=[c for c in ("solar_ground", "solar_rooftop") if c in act.columns])
    t["demand_mw"] = (others.sum(axis=1, min_count=1) + ground + roof).where(present)
    t["grid_demand_mw"] = t["demand_mw"] - roof

    # PUCSL plan: its "Solar" line includes rooftop from a known date (no separate rooftop row);
    # before that the plan covers grid plants only and is not comparable with our total targets.
    da = dispatch_groups(disp, "dayahead", c1["source_groups"], slots)
    da_present = da.notna().any(axis=1)
    since = pd.Timestamp(str(c1["timing"]["pucsl_plan_includes_rooftop_from"]), tz="Asia/Colombo")
    t["pucsl_da_complete"] = da_present & (slots >= since)
    t["pucsl_da_solar_mw"] = da[[c for c in da.columns if c.startswith("solar")]].sum(
        axis=1, min_count=1).where(da_present)
    t["pucsl_da_total_mw"] = da.sum(axis=1, min_count=1).where(da_present)

    out = pd.concat([t, cs, cal, wa, *fc], axis=1)
    out["cs_ghi_norm"] = out["cs_ghi"] / 1000.0
    return out, info
