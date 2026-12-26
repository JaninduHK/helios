# C1 scope note — confirmed decisions

Status: **§1–7 confirmed by the owner, 2026-12-17** (drafted 2026-12-16); capacity anchor, margin sign
and §8 updated 2026-12-19. Changing any
of them now needs the owner's approval and a line in docs/CHANGELOG.md.

## What the data allows (facts behind the decisions)

- **Actual dispatch**: 15-min, 2024-01-01 → 2026-11-25 (local), 39 plants/sources, no duplicate
  rows. One whole day missing (2025-12-21) and one slot on 2025-12-22; 2026-11-26/27 were not yet
  published when downloaded.
- **Day-ahead dispatch**: **not downloaded yet**. Needed for the PUCSL day-ahead baseline.
- **Rooftop solar**: PUCSL publishes a series "Solar - Rooftop" (energy type *Rooftop Solar
  (Est.)*, plant 68), but **only from 2025-07-11**. It is an estimate; PUCSL does not say how it is
  made. Before that date there is no rooftop series at all, so "total generation" then equals grid
  demand only. Peak in the series: ~1.1 GW (Jul 2025) → ~1.9 GW (Oct 2026).
- **Ground solar**: one aggregate series (plant 50), peak 118 MW (2024) → 257 MW (2026). Its
  `capacity_data` (148 MW) is out of date, as are several hydro and IPP capacities — so
  `capacity_data` must not be used as a hard limit or for normalisation.
- **Weather time labels (found 2026-12-19):** Open-Meteo, asked for Asia/Colombo, labels 00:00 UTC
  as 05:00 local; the true local time is 05:30. All our weather sat 30 minutes early. Corrected when
  the files are read (raw files unchanged). Checked against a GMT download (43 of 43 hours match) and
  against the sun: weather, ground solar and clear sky now peak together.
- **Weather**: 8 points, hourly, actual and archived forecasts, no gaps. Forecasts issued one day
  earlier (`_day1`) start on 2024-01-19 (the first 18½ days are empty — expected, the archive
  starts on 2024-01-01).
- **Midday non-solar floor** (5th percentile, 10:00–14:00 local): ~1,100 MW in 2024, falling to
  ~740 MW in 2026 H1. Coal alone stays at ~160–275 MW.

## 1. Forecast targets

**CONFIRMED:** forecast **two targets separately**, each P10/P50/P90 per 15-min slot:

1. **Total solar** = ground solar + rooftop solar, divided by installed solar capacity at that date
   (a capacity factor in 0–1).
2. **Total demand** = sum of all sources including rooftop (BESS sign as given), in MW.

Grid demand (what the operator sees) is then total demand − rooftop, and surplus is built from the
two forecasts in `surplus`. Reason: solar is driven by weather, demand by calendar and temperature;
one combined target would mix the two and hide where errors come from.

**Rooftop before 2025-07-11 (my contribution):** estimate it as
`installed_rooftop_MW(date) × clear-sky PV output (pvlib, per weather point) × cloud factor`, with
the cloud factor fitted on 2025-07-11 → 2026-03-31 against the PUCSL estimate, then checked on
later months. The progress log will record that the pre-July-2025 rooftop series is our own
estimate and the later one is PUCSL's (method unknown).

**Installed capacity — CONFIRMED anchor (changed 2026-12-19):** **2.7 GW installed solar on
2026-03-31** (PUCSL Q1 2026, given by the owner; matches the brief's "about 2.7 GW in Mar 2026").
It replaces the earlier assumption of 2.7 GW on 2026-09-01. The anchor is in `config/c1.yaml`.

A constant 2.7 GW is not usable: the monthly P99 of observed solar output (ground + PUCSL rooftop)
grows from 1,153 MW (Jul 2025) to 1,892 MW (Sep 2026).
**Confirmed rule for other months:** capacity(t) = 2.7 GW × E(t) / E(Mar 2026), where E is the
running maximum of the monthly P99 output (running max so that monsoon months don't look like lost
capacity). Valid from 2025-07 onward, where the rooftop series exists.

Two limits to know about:
- The rule gives ~2.76 GW in Sep 2026 and ~2.81 GW in Oct 2026, below the brief's ~3.07 GW for
  Sep 2026. Output peaks did not grow as fast as reported capacity (monsoon cloud, forced cuts).
- The rule uses each month's own output, which is not known when that month is forecast. So two
  capacities are used (**CONFIRMED 2026-12-19**):
  - **known capacity** = value of the last *completed* month at issue time. Forecasters see only
    this one (for training targets and for features).
  - **true capacity** = the rule above, known afterwards. Used only to turn errors into nMAE, so
    scores stay comparable between months.
  Largest gap: Nov 2025, 1,965 MW known vs 2,096 MW true. In the test window only September 2026
  differs (2,700 vs 2,758 MW). The 2.7 GW anchor itself was published after some of the earlier
  months it scales, so those months are not fully free of look-ahead.

**Before 2025-07 — option (b) chosen (2026-12-17): published anchors.** Figures **confirmed** 2026-12-17:

| Date | Rooftop MW | Ground MW | Total MW | Source |
|---|---|---|---|---|
| 2023-12-31 | 652 | ~148 | ~800 | CEB Statistical Digest 2024 (previous-year column) |
| 2024-12-31 | 1,141 | ~148 | ~1,290 | CEB Statistical Digest 2024 (rooftop); PUCSL plant list `capacity_data` (ground) |
| 2025-12-31 | 1,935 | — | — | CEB Statistical Digest 2025 (rooftop only; cross-check) |
| 2026-03-31 | — | — | 2,700 | PUCSL Q1 2026 (owner, 2026-12-19) |

Cross-check: the PUCSL rooftop categories in `plants.csv` (Ordinary 495 + LT Bulk 338 + HT Bulk
104 + LECO 237) sum to 1,174 MW, close to the CEB figure. A PUCSL report of Jan 2025 gives ~1,276 MW;
the gap is likely definitions (LECO customers, connection date vs commissioning). Between anchors:
linear in time before 2025-07, output envelope after.

## 2. Horizons

**CONFIRMED:**

- **Day-ahead:** issued 18:00 local (12:30 UTC), covering the next local day 00:00–24:00 (lead
  6–30 h; `project.yaml` allows up to 36 h). Uses only `_day1` weather forecasts, which were
  available before 18:00 — this is the safe choice for leakage.
- **Intraday:** re-issued every 15 min for the rest of the current local day, using `_day0`
  forecasts plus the latest observed dispatch.

**Leakage check — result (M2, 2026-12-17).** Rule in code (`issue.py`, tested): a weather value
with lead dayK for slot T counts as known at T − 24h·K (+ `weather_publish_delay_h`, default 0).
Consequences:
- `_day0` is never used for a future slot, so **intraday also uses `_day1`** (always allowed within
  24 h).
- Day-ahead at 18:00: `_day1` is allowed for tomorrow up to 18:00 local, i.e. all solar hours.
  Tomorrow 18:15–24:00 would have no allowed forecast, so **`previous_day2` was added to the ingest
  (owner's decision, 2026-12-17)**: those slots use the day2 forecast. Every day-ahead slot now has
  weather; the freshest allowed lead is always used.
- Baselines use no weather, so the M2 baseline table is unaffected.

## 3. Train / calibration / test periods

The spec default is: data from 2024-01-01, test from 2026-06-01, 60 calibration days before the
test.

**Problem with the default:** the calibration window (2026-04-02 → 2026-05-31) contains the two
best curtailment events (New Year 2026 and Vesak 2026), and the test window (Jun–Nov, monsoon) has
few low-demand sunny days. The headline test would then miss the cases C1 exists for.

**CONFIRMED (2026-12-17):**

- Train 2024-01-01 → 2026-01-30; calibration 60 days 2026-01-31 → 2026-03-31; **test
  2026-04-01 → 2026-11-25**. The test window then holds New Year 2026, Vesak, Poson and the
  October 2026 event.
- Walk-forward in the test window: refit monthly on an expanding window, recalibrate on the
  previous 60 days, so each forecast only uses the past.
- **No NE monsoon in the test window.** April–November covers the first inter-monsoon,
  SW monsoon and second inter-monsoon only; December–February (NE monsoon) is never tested.
  Results must be reported as "April–November"; a Dec–Feb test needs data after 2026-11-25.
- **2021–2023 data:** not in the main experiments. Archived weather forecasts start in 2024 and
  rooftop capacity was far smaller then. Possible later ablation for demand-only calendar models.

## 4. Risk level

**CONFIRMED:** 0.9 (size the cut to cover the P90 surplus), as in `project.yaml`. Ablation at 0.5,
0.8, 0.95.

## 5. Fairness definitions and δ

**CONFIRMED:** compare all five from the brief:

| Method | What each plant loses |
|---|---|
| Full shutdown (today) | Largest plants switched off first until the cut is met |
| Equal % | Same % of current output for everyone |
| Pro-rata by capacity | MW cut proportional to installed kW (differs from equal % when output/capacity differs by site) |
| Revenue-weighted | Cut weighted so plants on high tariffs lose less MW |
| LP with fairness | Minimise total lost revenue; each plant's share of lost revenue within ±δ of its capacity share |

Plus the **30-day memory** variant of the LP (a plant cut a lot recently gets less now).
**CONFIRMED 2026-12-19 (replaces δ = 0.05 share points):** δ = 0.1, *relative* to each plant's own
capacity share. Share points do not work: 30 of the 40 plants hold under 2 % of capacity, so they
could lose nothing and still be inside 5 points (Jain 0.30 over the period; relative 0.1: 0.997).

**Added: `lp_fair_scenario`.** Minimises the average lost revenue over the 200 day-ahead paths, with
the same band (on average loss) and a risk rule: the limits must cut enough in 90 % of the paths.
The rule is needed because a limit cuts less when the sun is weaker than forecast: limits sized on
`required_mw` alone cut enough in only about 87 % of paths.

**Published: `lp_fair_scenario`** (owner, 2026-12-23; see §9). Before: `lp_fair` (2026-12-20),
`revenue_weighted` (2026-12-19). The text below gives the 2026-12-20 reasons for `lp_fair`. Reason: at equal
safety it loses the least revenue of the fair methods (table below). Its worst-off plant loses 40 %
of its energy, against 34 % with `revenue_weighted` as planned and 41 % at equal safety.

**Result to weigh before the thesis (83 plan days, `eval/out/allocation/report.md`):**

| Method | Lost, million LKR, as planned | Not covered, % of slots | Lost at equal safety | Cut factor |
|---|---|---|---|---|
| full_shutdown | 76.8 | 2.34 | 65.4 (Jain 0.09) | 0.80 |
| equal_pct | 62.1 | 4.46 | 76.7 | 1.20 |
| revenue_weighted | 59.5 | 4.46 | 73.1 | 1.19 |
| lp_fair | 66.3 | 3.24 | 66.3 | 1.00 |
| lp_fair_scenario | 70.9 | 3.17 | 70.9 | 1.00 |

`revenue_weighted` looks cheapest only because it protects the grid less. Scaled to the same safety
it loses about 11 % more than `lp_fair` (90 % range 2 to 21 %, weeks resampled). Only 16 days have an
uncovered slot, and the factors are found on the test days, so this is evidence, not proof.

**Best effort (CONFIRMED):** if the cut exceeds the solar that can be controlled, the plan cuts all
it can and says so (`insufficient: true`, `shortfall_mw` per slot). 2 of 83 days: 2026-04-19 and
2026-05-31. Cause: a demand forecast error, not a real surplus. The rest-day forecast copied
an unusually low day (New Year, 30 May) with a wide range, so demand P10 fell below must-run + margin.

**Sensitivity cases:** (a) rooftop-heavy fleet, 85 % rooftop: same order, `revenue_weighted` 71.4
against `lp_fair` 67.4 at equal safety; (b) only 55 % or 70 % of solar obeys limits: the cut is
impossible in 11.4 % / 4.7 % of national slots (30 / 15 days). All solar controllable is the main case.

**Fairness measures:** Jain on lost-revenue ratio (headline), Jain on % of own energy lost, and the
worst-off plant's loss (% of own energy, LKR per kW).

**Known weakness of the solar range:** in 27 % of daylight slots P90 equals P50. The solar model
forecasts too much there and calibration may not move P90 below P50. Actual solar is above P90 in
15 % of those slots (target 10 %). M5 should improve the P50.

**Assumptions of the comparison:** 40 invented plants (`sim/fleet`), 72 % ground-mounted by capacity
(the country: about 86 % rooftop), scaled to the national cut; all of them can be cut to 0; tariffs
are published rates, their mix is assumed. Jain is computed on (share of lost revenue / share of
capacity), so plant size does not distort it. Limits are % of rated power.

## 6. must_run until real limits are known

**CONFIRMED:** a data-derived value per season (in config, not code): for each month, the 5th
percentile of **non-solar** generation in 10:00–14:00 local, over the last 12 months of training
data. That is the floor the system has actually gone down to (≈ 740–850 MW in 2026). A separate
config `margin_mw` (100 MW) covers reserve. Both are replaced when CEB plant minimums
are known. Ablation: ±20 %.

**Margin sign — CONFIRMED 2026-12-19:** `surplus = solar + must_run − demand + margin`. The minus in
the first spec was an error; a reserve must make the cut larger.

**Circularity of must_run (2026-12-19).** must_run is read from recorded generation, not from plant
limits:
- It is the level CEB actually went down to, partly *because* solar was already being cut. On cut days
  the lost solar is replaced by other plants, so the recorded floor is higher than the true one.
- As a 5th percentile, about 5 % of similar past midday slots lie below it by construction, whether
  or not there was a real problem.
- Observed surplus uses the same must_run as the forecast, so an error in it moves both together and
  the comparison cannot reveal it.

So observed surplus is only a **secondary** check. The main yardstick is the known event list (§7),
which does not depend on must_run. CEB plant minimums would remove the problem.

**Rooftop add-back in observed surplus — CONFIRMED 2026-12-19:** rooftop that seems to be missing
(our estimate − PUCSL) is added back only in slots where the shortfall exceeds **2 × the estimate's
nMAE** (measured on the fit window). Same rule every day.
After the weather fix the estimate is more accurate (nMAE 4.4 % of rooftop capacity, was 7.4 %), so
the limit fell from 14.9 % to 8.8 %. In the test window the estimate reads 3.4 % above PUCSL on
average, which uses up part of that limit: 34 % of normal days still show an observed surplus,
against 18 % without any add-back.

## 7. Unusual days

Two kinds of flag in the `calendar` table (`platform/ingest/events.yaml`), updated 2026-12-18:

- **outage** — the grid failed, or the data is unusable for demand: left out of all training and
  scoring.
- **curtailment** — solar was forcibly cut: recorded solar is below what panels could produce. Left
  out of solar training and solar scoring; reported as a **separate group** in every backtest.
  Demand on curtailment-only days is kept.

| Event | Dates (local) | outage | curtailment | Source |
|---|---|---|---|---|
| Blackout | 2025-02-09 | yes | – | brief |
| Rooftop shutdown | 2025-04-13 → 21 | yes (rooftop is our estimate then) | yes | brief |
| Rooftop >100 kW off | 2026-04-10 → 19 | – | yes | **found in data (12–17 Apr far below weather estimate), confirmed by news (FT, 10 Apr 2026); end date approximate** |
| Vesak 2026 feeder cuts | 2026-05-01 → 02 | – | yes | brief |
| Poson 2026 | 2026-06-29 | – | yes | **reclassified 2026-12-18** (was "no known intervention") |
| Rooftop >300 kW off 08:00–15:00 | 2026-08-27 → 30 | – | yes | **found in data, confirmed by news (Island)** |
| Blackout + rooftop order | 2026-10-17 → 23 | yes | yes | brief |
| Missing / partial days | 2025-12-21, 2026-11-26, 27 | dropped | | data |

**Rooftop data gaps** (not events): PUCSL's rooftop series is 0 all day on sunny days on
2026-03-19, 2026-07-01 and 2026-08-16. Treated as missing: solar not trained or scored there;
demand uses our weather estimate. Other low days that the scan lists are candidates only (see the
baseline report), not flagged.

**Caution for the event tests (M3):** on Vesak 2026 PUCSL's rooftop series stays close to our
weather estimate, i.e. it may not show the feeder cuts at all (PUCSL's series is itself an
estimate). Recorded solar on cut days may therefore over- or under-state the real cut.

## Data cleaning (confirmed; done in features, never in raw files)

- Small negative values on oil/coal/hydro units (station auxiliary load, ≥ −29 MW): keep as given
  in demand totals.
- Ground solar > 0 at night (6 slots, ≤ 12 MW): set to 0.
- BESS (from 2026-09-11): sign as given.

## 8. Calibration and surplus (M3), updated 2026-12-19

| Choice | Decision | Status |
|---|---|---|
| Calibration | CQR, each tail separately, per local hour (intraday: hour × lead band 0–1 h, 1–2 h, 2–4 h), recalibrated every issue day on the last 60 days of out-of-sample errors, plus adaptive conformal. **Demand: workdays and rest days (weekend, holiday, Poya) calibrated apart** | CONFIRMED |
| Adaptive updates | Misses on curtailment days never move the tail levels | CONFIRMED |
| Adaptive step | 0.1, picked on Oct 2025 – Mar 2026 (`CONFIG=calibration_select`), not on the test window: lowest CRPS and smallest monthly coverage miss of 0 / 0.02 / 0.05 / 0.1. Replaces 0.05, which had been compared on test months | CONFIRMED (choose on earlier data) |
| Reporting | Range width and coverage by hour, day type and lead band | CONFIRMED |
| Day-ahead scenarios | Whole-day paths: AR(1) between slots in copula space; lag-1 correlation measured on the calibration window (0.95–0.98). Published for C4 as `forecast_scenarios.v1` | CONFIRMED; C4's owner still has to agree the message |
| Warning levels | **Watch**: `required_mw` > 0 at risk 0.9. **Cut likely**: P50 surplus > 0. Both need ≥ 2 consecutive daylight slots. Cut size is `required_mw` (P90) at both. Fixed by definition, not from the sweep | CONFIRMED |
| Event yardstick | Main: known event list (§7), hit rate and false alarms, blackout days left out. Secondary: observed surplus (§6) | CONFIRMED |
| Observed surplus | `must_run − (non_solar − missing_rooftop) + margin`; add-back only above 2 × nMAE, same rule every day (§6) | CONFIRMED |
| Forecasts feeding the surplus | **From 2026-12-23: §9** (day-ahead solar `chronos2+cal`, demand `nn_quantile+cal`; intraday both `nn_quantile+cal`). Until then: day-ahead: solar `nwp_physical+cal`, demand `smart_persistence+cal`; intraday: both `smart_persistence+cal`. Day-ahead solar chosen on Oct 2025 – Mar 2026 after the weather fix (CRPS 3.24 vs 3.96 for `smart_persistence`; worst-month coverage miss 3.0 vs 7.3 points). `smart_persistence` and `empirical_quantiles` reported as sensitivity | CONFIRMED 2026-12-19 |
| Tails beyond P10/P90 | Split normal through P10/P50/P90; solar floored at 0 | CONFIRMED 2026-12-19 **with a known limit**, see below |
| Solar–demand link | Gaussian copula, correlation measured on the calibration window | CONFIRMED by check: net range covers 81 % with the link, 85 % without (target 80 ± 3) |
| Scenario count | 1,000 draws to size the cut (14 MW from 5,000 draws on average; 200 draws were 35 MW off, limit 25). C4 gets the first 200 day paths, so its message keeps its size | CONFIRMED 2026-12-19 |

The limits for the last three checks were written down before the results were read. Full table:
`eval/out/surplus/proposal_checks.csv`.

**Known limit: demand tails are too thin.** Extreme demand errors happen more often than the split
normal says: P5–P95 holds 87 % of test values (target 90 ± 3) and P2–P98 holds 92 % (96 ± 3). Solar
passes (92 % and 95 %). The cut is sized at P90 of the surplus, where coverage is right (81 % inside
P10–P90), so the effect there is small. Results at risk level 0.95 lean on the thin part: they
understate the cut needed and must be reported with this note.

**What the two levels mean.** Watch only says there is at least a 10 % chance of surplus; with the
baselines' wide ranges that is true on most days, so it is a reason to look, not to act. Results per
level are in the M3 report (`CONFIG=surplus`).

## 9. Learned forecasters (M5), 2026-12-23

**Chosen by the owner (2026-12-20):** boosted quantile trees (`gbm_quantile`), a small quantile
network (`nn_quantile`) and the pretrained Chronos-2 (`chronos2`). TabPFN-TS left out (slow).

**How settings were chosen:** several settings per method were run on Oct 2025 – Mar 2026
(`model_select`, `model_select_intraday`). The rule was fixed in advance: lowest calibrated CRPS per
method and target. The test window played no part. The same rule picked the forecasts that feed the
surplus: day-ahead solar `chronos2`, demand `nn_quantile`.

**Test window, day-ahead, calibrated CRPS (% of capacity / of mean demand; lower is better):**

| | Used until M4 | gbm_quantile | nn_quantile | chronos2 | PUCSL plan |
|---|---|---|---|---|---|
| Solar | 3.60 (`nwp_physical`) | 3.01 | 3.00 | **2.92** (−19 %, range −25 to −13) | 3.57 |
| Demand | 4.34 (`smart_persistence`) | 3.10 | 3.03 | **3.01** (−31 %, range −35 to −26) | 3.99 |

Ranges from resampled weeks; all three new models are clearly better than before, but not clearly
different from each other. PUCSL's plan is still the best demand forecast on holidays and Poya
days. Laptop cost for the whole test window (8 monthly fits plus calibration): trees about 2 min, network
about 0.5 min, Chronos-2 about 1–2 min (no training; 0.5 GB of weights, pinned revision).

**Test window, intraday (every 15 min, up to 4 h), calibrated CRPS:** solar `nn_quantile` 2.10
against 2.74 for `smart_persistence` (−23 %, range −26 to −20), `gbm_quantile` 2.19 (−20 %); demand
`nn_quantile` 2.10 against 2.96 (−29 %), `gbm_quantile` 2.31 (−22 %). The gain grows with lead time
(demand: −13 % at 15 min, −35 % at 4 h). At 15 min the trees are worse than persistence for solar
(1.45 vs 1.24). Chronos-2 was not run intraday (about 23,000 issues). Not yet fed into the intraday
surplus. Cost: trees about 4 min, network about 2 min for the test window.

**What it changes downstream (`candidates`, `allocation_candidates`):**
- False alarms on normal days: *watch* 80 → 65 %, *cut likely* 33 → 21 %. Cut days flagged
  *cut likely* 12 → 13 of 17; *watch* 17 → 16 of 17.
- Slots where the real surplus exceeded the planned cut, all normal days: 1.8 → 2.6 %. Fewer false
  alarms cost a little safety.
- Solar P90 equal to P50 (the missing upper range): 52 % → 0.5 % of daylight slots.
- Cut larger than the forecast solar (the 19 Apr / 31 May problem): 13 → 4 slots; peak cut on those
  two days 1,552 / 1,183 → 904 / 1,022 MW.
- Plan days 83 → 58 (fewer false alarms).

**CONFIRMED 2026-12-23 (owner): publish `lp_fair_scenario`; the M5 forecasts become the main
surplus** (`CONFIG=candidates`, day-ahead and intraday; `allocation` now reads it, `allocation_m3`
keeps the old comparison).

**Why the allocation method changed.** On the new forecasts `lp_fair` is no longer the cheapest at equal
safety. As planned it covers the least (5.45 % of slots not covered). `lp_fair_scenario` is the
safest fair method as planned (3.7 % not covered). With every method scaled to that safety level
(`allocation`, Rs million): `revenue_weighted` 44.4, `lp_fair_scenario` 44.7, `pro_rata_capacity`
46.1, `equal_pct` 46.3, `lp_fair` 49.0. Against `lp_fair_scenario`, resampled weeks give
`revenue_weighted` −2.3 to +3.5 % (a tie), `equal_pct` +1.1 to +6.5 % and `lp_fair` +1.3 to
+21.3 % (both dearer). So `lp_fair_scenario` is tied with `revenue_weighted` on cost, fairer than
it on the worst-hit plant, and cheaper than the other fair methods. The M4 result "LP 11 %
cheaper" depended on the old forecasts.
Lesson for the thesis: better forecasts save more than a cleverer way to share the cut.

## 10. Ablations (M7), 2026-12-26

All on the test window, all settings fixed before it. Outputs: `eval/out/ablation_forecasts/`
(forecasts) and `eval/out/allocation/` (`risk_levels.*`, `delta_sweep.csv`, `tradeoff.png`).
Index of every thesis table and figure: `eval/RESULTS.md`.

**Inputs of the main forecasters** (`CONFIG=ablation_forecasts`). Each main model was run again with
one group of inputs taken away, everything else the same; the full models reproduce the
`candidates` scores exactly. CRPS change against the full model, calibrated, with the range from
resampled weeks (positive = worse without those inputs):

| forecast | without weather | without calendar |
|---|---|---|
| solar day-ahead (Chronos-2) | **+29.6 %** (+23.0 to +36.5) | +0.1 % (−0.7 to +0.9): no effect |
| solar intraday (network) | +8.2 % (+5.8 to +10.9) | +2.3 % (+1.4 to +3.3) |
| demand day-ahead (network) | +5.0 % (+2.7 to +7.6) | **+32.6 %** (+26.8 to +38.8) |
| demand intraday (network) | +2.3 % (+1.1 to +3.6) | **+37.5 %** (+34.1 to +40.9) |

- Weather forecasts matter most for day-ahead solar, as expected; within the day the last observed
  solar carries most of the information, so weather adds less (+8 %).
- The calendar matters most for demand. Day-ahead without it, Poya-day nMAE goes 6.3 → 15.4 % and
  holidays 8.9 → 12.4 %. Solar does not depend on the calendar (no effect day-ahead).
- Intraday demand: taking away the calendar features but keeping the day-type base forecast
  (`smart_persistence`) is worse (+37.5 %) than also changing the base to plain persistence
  (+21.6 %). A base that depends on the day type needs the model to know the day type.
- Not taken away in either case: the split of demand calibration into workdays and rest days (one
  setting per run). The uncalibrated columns in the report show the models without it.

**Risk level of the cut** (`allocation`, same 58 plan days and forecasts; the cut is the stored
surplus quantile at each level):

| risk level | lost revenue `lp_fair_scenario`, Rs million | slots not covered | days the cut exceeds controllable solar |
|---|---|---|---|
| 70 % | 25.8 | 12.1 % | 0 |
| 80 % | 33.4 | 8.1 % | 0 |
| **90 % (main)** | **44.7** | **3.7 %** | 1 |
| 95 % | 54.4 | 1.8 % | 3 |

Each step up costs Rs 7.6–11.3 million more. Going from 70 to 80 % cuts the share of slots not
covered by a third; each later step about halves it. At every level `lp_fair_scenario` covers the
most slots and `revenue_weighted` is a little cheaper but covers fewer. In `risk_levels.png` (lost
revenue against slots not covered) the `lp_fair_scenario` curve lies on the `revenue_weighted` one
and below `equal_pct`: for the same safety it is not dearer, which agrees with the equal-safety
result in §9. The risk level is a policy choice for the grid operator; 90 % stays the main case.

**Fairness band δ** (`allocation`, now for `lp_fair` and `lp_fair_scenario`):
- `lp_fair_scenario`, relative band from δ 0.05 to 1: lost revenue 44.9 → 42.3 Rs million (−6 %),
  Jain's index 0.999 → 0.868, worst-hit plant 35 → 57 % of its output lost. The main δ 0.1 is
  1.4 % dearer than δ 0.25 and keeps Jain at 0.998 (0.985 at 0.25).
- `lp_fair` gains more from a loose band (41.5 → 37.5, −10 %) but its fairness collapses (Jain
  1.0 → 0.28): with no band it gives the whole cut to the cheapest plants.
- The price of fairness: a near-equal share (Jain ≥ 0.99) costs 5.6–7.6 % more lost revenue than the
  loosest band tried for `lp_fair_scenario` (Rs 2.4–3.2 million over the 58 days), and 10–16 %
  for `lp_fair`.
