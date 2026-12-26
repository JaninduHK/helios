# C1 fair allocation (M4)

### How to read this report

- **Fleet.** 40 simulated plants (53.6 MW: 72 % ground-mounted). They are invented
  and stand for the whole country: if the country must cut 20 % of its solar, so must the fleet. The
  real country is about 86 % rooftop, most of it smaller than any plant here.
- **Plan days.** Days with the level *cut likely* in the day-ahead forecast, blackout and data-gap days
  left out. On those days every daylight slot with `required_mw` > 0 gets limits.
- **Limit** = % of *rated* power, whole numbers, rounded down so the cut is never missed.
- **planned_mlkr** = lost revenue expected when the plan was made (what the LP minimises),
  million LKR. **lost_mlkr** = what was really lost, next line.
- **Lost revenue** = energy really lost x the plant's tariff, after applying the limits to the real
  weather. **Kept** = share of available solar still delivered over the plan days (all daylight).
- **Fairness ratio** = share of lost revenue / share of capacity (1 = exactly its part).
  **Jain** = Jain's index of these ratios: 1 is equal, 1/40 is one plant carrying everything.
  *Per day* = mean over plan days; *whole period* = on the summed losses.
- **jain_energy** = Jain's index on the % of its own available energy each plant lost (whole
  period). It does not depend on tariffs or on the capacity share.
- **worst_loss_pct** = % of its own energy (so also of its own income) lost by the worst-off plant;
  **worst_lkr_per_kw** = the largest loss per kW installed.
- **expected_mlkr** = average lost revenue over the 200 day-ahead scenario paths, for the limits
  as issued. This is what `lp_fair_scenario` minimises.
- **scen_covered_pct** = share of scenarios (all slots with limits) in which the limits cut enough.
  `required_mw` is the cut that covers 90 % of them, but a limit cuts less when the sun is
  weaker than forecast, so the share reached is lower. Only `lp_fair_scenario` plans for that.
- **Not covered** = daylight slots on plan days where the observed surplus was larger than the cut
  the plan delivered (safety-margin violation).
- **Insufficient** = days on which some slot needs more than all plants can give. They get a
  best-effort plan with a flag and are part of all numbers here.
- **Band relaxed** = days on which the fairness band had to be exceeded to meet the cut.

58 plan days.

## Methods compared (band 0.1, relative)

Money and safety:

| method                           |   planned_mlkr |   expected_mlkr |   lost_mlkr |   lost_income_pct |   cut_mwh |   kept_pct |   lkr_per_kwh_cut |   not_covered_pct |   scen_covered_pct |   insufficient_days |
|:---------------------------------|---------------:|----------------:|------------:|------------------:|----------:|-----------:|------------------:|------------------:|-------------------:|--------------------:|
| full_shutdown                    |         50.461 |          49.431 |      49.128 |            28.118 |   3576.67 |     70.937 |            13.736 |             3.211 |             95.199 |                   1 |
| equal_pct                        |         45.482 |          43.943 |      44.201 |            25.298 |   3101.92 |     74.794 |            14.25  |             4.433 |             92.387 |                   1 |
| pro_rata_capacity                |         45.585 |          44.071 |      44.412 |            25.419 |   3110    |     74.729 |            14.28  |             4.258 |             92.427 |                   1 |
| revenue_weighted                 |         43.944 |          42.534 |      42.747 |            24.466 |   3102.09 |     74.793 |            13.78  |             4.328 |             92.445 |                   1 |
| lp_fair                          |         42.25  |          41.337 |      41.289 |            23.631 |   3036.5  |     75.326 |            13.597 |             5.445 |             91.502 |                   1 |
| lp_fair_memory                   |         45.928 |          44.955 |      45.101 |            25.813 |   3319.02 |     73.03  |            13.589 |             5.131 |             92.377 |                   1 |
| lp_fair_scenario                 |         45.872 |          44.395 |      44.687 |            25.576 |   3272.59 |     73.407 |            13.655 |             3.735 |             93.826 |                   1 |
| lp_fair (absolute 0.05)          |         39.364 |          38.518 |      38.313 |            21.928 |   3024.52 |     75.423 |            12.667 |             5.62  |             91.506 |                   1 |
| lp_fair (relative 0.25)          |         41.562 |          40.675 |      40.561 |            23.215 |   3032.05 |     75.362 |            13.377 |             5.48  |             91.496 |                   1 |
| lp_fair_scenario (relative 0.25) |         45.148 |          43.782 |      44.086 |            25.232 |   3277.87 |     73.365 |            13.449 |             3.77  |             93.876 |                   1 |
| lp_fair_scenario (no 90 % rule)  |         43.484 |          42.126 |      42.39  |            24.262 |   3104.38 |     74.774 |            13.655 |             4.188 |             92.453 |                   1 |

Fairness:

| method                           |   jain_per_day |   jain_period |   ratio_min |   ratio_max |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |
|:---------------------------------|---------------:|--------------:|------------:|------------:|--------------:|-----------------:|-------------------:|--------------------:|
| full_shutdown                    |          0.088 |         0.128 |       0.006 |       2.92  |         0.133 |           78.985 |           2677.82  |                   0 |
| equal_pct                        |          0.936 |         0.979 |       0.673 |       1.624 |         0.999 |           26.813 |           1339.61  |                   0 |
| pro_rata_capacity                |          0.93  |         0.977 |       0.655 |       1.593 |         0.996 |           28.276 |           1320.47  |                   0 |
| revenue_weighted                 |          0.945 |         0.999 |       0.944 |       1.065 |         0.982 |           32.708 |            849.779 |                   0 |
| lp_fair                          |          0.987 |         0.997 |       0.884 |       1.095 |         0.957 |           35.262 |            843.738 |                   1 |
| lp_fair_memory                   |          0.767 |         0.997 |       0.899 |       1.086 |         0.954 |           39.317 |            914.046 |                   1 |
| lp_fair_scenario                 |          0.928 |         0.998 |       0.888 |       1.105 |         0.965 |           36.727 |            921.472 |                   1 |
| lp_fair (absolute 0.05)          |          0.212 |         0.274 |       0.015 |       2.31  |         0.254 |           59.72  |           1651.72  |                   0 |
| lp_fair (relative 0.25)          |          0.954 |         0.973 |       0.735 |       1.225 |         0.894 |           38.983 |            927.379 |                   0 |
| lp_fair_scenario (relative 0.25) |          0.894 |         0.985 |       0.753 |       1.14  |         0.921 |           40.744 |            937.991 |                   0 |
| lp_fair_scenario (no 90 % rule)  |          0.925 |         0.998 |       0.888 |       1.106 |         0.965 |           34.844 |            875.176 |                   1 |

![fairness per plant](fairness_ratio.png)

## Same safety for every method

Each method's required cut is multiplied by the smallest factor (steps of 0.01) that gives at most the not-covered share of `lp_fair_scenario` (3.73 %). The factor is found on the test days themselves, so it is a fair way to compare, not a setting to use in operation.

| method            |   cut_factor |   not_covered_pct |   lost_mlkr |   cut_mwh |   jain_period |   jain_energy |   worst_loss_pct |
|:------------------|-------------:|------------------:|------------:|----------:|--------------:|--------------:|-----------------:|
| full_shutdown     |         0.93 |             3.7   |      46.797 |   3398.03 |         0.106 |         0.112 |           78.985 |
| equal_pct         |         1.05 |             3.63  |      46.259 |   3246.91 |         0.979 |         0.999 |           27.953 |
| pro_rata_capacity |         1.04 |             3.735 |      46.08  |   3227.11 |         0.977 |         0.996 |           29.266 |
| revenue_weighted  |         1.04 |             3.665 |      44.371 |   3219.92 |         0.999 |         0.982 |           33.961 |
| lp_fair           |         1.19 |             3.665 |      49.024 |   3599.21 |         0.998 |         0.961 |           41.337 |
| lp_fair_memory    |         1.19 |             3.7   |      51.02  |   3758.67 |         0.996 |         0.952 |           45.054 |
| lp_fair_scenario  |         1    |             3.735 |      44.687 |   3272.59 |         0.998 |         0.965 |           36.727 |

![equal safety](equal_safety.png)

**How sure is this?** Only 20 of the 58 plan days have a slot that `lp_fair_scenario` does not cover, so the factors rest on few days. The table draws whole weeks again at random (2,000 times), finds the factor again each time and gives the extra lost revenue compared with `lp_fair_scenario` (P5, middle, P95).

| method            |   extra_lost_pct_p5 |   extra_lost_pct_p50 |   extra_lost_pct_p95 |   draws_where_it_loses_more_pct |   factor_p5 |   factor_p95 |
|:------------------|--------------------:|---------------------:|---------------------:|--------------------------------:|------------:|-------------:|
| full_shutdown     |              -0.314 |                6.05  |               16.585 |                           93.85 |        0.86 |         1.08 |
| equal_pct         |               1.145 |                3.791 |                6.544 |                           99.8  |        1.02 |         1.08 |
| pro_rata_capacity |               1.593 |                4.035 |                7.622 |                           99.6  |        1.02 |         1.08 |
| revenue_weighted  |              -2.309 |               -0.227 |                3.475 |                           43.45 |        1.02 |         1.08 |
| lp_fair           |               1.28  |                9.718 |               21.297 |                           96.4  |        1.08 |         1.34 |

## Fairness against lost revenue (lp_fair, lp_fair_scenario)

`absolute`: a plant's share of the loss may differ from its capacity share by delta share points. `relative`: by delta x its own capacity share.

| method           | band     |   delta |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |
|:-----------------|:---------|--------:|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|
| lp_fair          | absolute |    0.01 |      40.663 |   3034.05 |             5.585 |         0.505 |         0.501 |           45.293 |           1560.73  |                   1 |                   1 |
| lp_fair          | absolute |    0.02 |      39.802 |   3027.44 |             5.236 |         0.475 |         0.453 |           45.522 |           1381.53  |                   0 |                   1 |
| lp_fair          | absolute |    0.05 |      38.313 |   3024.52 |             5.62  |         0.274 |         0.254 |           59.72  |           1651.72  |                   0 |                   1 |
| lp_fair          | absolute |    0.1  |      36.967 |   3007.14 |             5.48  |         0.251 |         0.225 |           69.894 |           1711.48  |                   0 |                   1 |
| lp_fair          | absolute |    0.2  |      35.9   |   2999.59 |             5.62  |         0.25  |         0.203 |           73.993 |           1703.46  |                   0 |                   1 |
| lp_fair          | relative |    0.05 |      41.532 |   3036.66 |             5.445 |         1     |         0.97  |           33.848 |            813.664 |                   1 |                   1 |
| lp_fair          | relative |    0.1  |      41.289 |   3036.5  |             5.445 |         0.997 |         0.957 |           35.262 |            843.738 |                   1 |                   1 |
| lp_fair          | relative |    0.25 |      40.561 |   3032.05 |             5.48  |         0.973 |         0.894 |           38.983 |            927.379 |                   0 |                   1 |
| lp_fair          | relative |    0.5  |      39.413 |   3025.53 |             5.515 |         0.843 |         0.702 |           44.952 |           1052.82  |                   0 |                   1 |
| lp_fair          | relative |    1    |      37.455 |   3009.53 |             5.515 |         0.283 |         0.244 |           54.302 |           1250.14  |                   0 |                   1 |
| lp_fair_scenario | absolute |    0.01 |      44.372 |   3281.45 |             3.77  |         0.956 |         0.895 |           41.072 |           1112.01  |                   1 |                   1 |
| lp_fair_scenario | absolute |    0.02 |      43.876 |   3293.69 |             3.735 |         0.923 |         0.831 |           47.947 |           1103.82  |                   1 |                   1 |
| lp_fair_scenario | absolute |    0.05 |      42.841 |   3303.5  |             3.7   |         0.88  |         0.737 |           61.748 |           1421.55  |                   0 |                   1 |
| lp_fair_scenario | absolute |    0.1  |      41.995 |   3322.34 |             3.665 |         0.821 |         0.643 |           70.18  |           1615.67  |                   0 |                   1 |
| lp_fair_scenario | absolute |    0.2  |      41.773 |   3353.76 |             3.525 |         0.787 |         0.6   |           69.027 |           1589.12  |                   0 |                   1 |
| lp_fair_scenario | relative |    0.05 |      44.933 |   3272.5  |             3.805 |         0.999 |         0.976 |           35.34  |            915.312 |                   1 |                   1 |
| lp_fair_scenario | relative |    0.1  |      44.687 |   3272.59 |             3.735 |         0.998 |         0.965 |           36.727 |            921.472 |                   1 |                   1 |
| lp_fair_scenario | relative |    0.25 |      44.086 |   3277.87 |             3.77  |         0.985 |         0.921 |           40.744 |            937.991 |                   0 |                   1 |
| lp_fair_scenario | relative |    0.5  |      43.292 |   3292.12 |             3.7   |         0.937 |         0.826 |           47.128 |           1084.98  |                   0 |                   1 |
| lp_fair_scenario | relative |    1    |      42.32  |   3313.81 |             3.63  |         0.868 |         0.709 |           56.99  |           1312.01  |                   0 |                   1 |

The figure shows each method as planned, not at equal safety (table above). full_shutdown is left out of it (Jain far to the left; see the methods table).

![trade-off](tradeoff.png)

## Risk level of the cut (ablation)

The cut is sized to cover a share of the forecast scenarios (main case 90 %). A higher level cuts more: less risk that the grid still has too much solar, more lost revenue. Same plan days and same forecasts for every level.

|   risk_level | method           |   lost_mlkr |   cut_mwh |   not_covered_pct |   scen_covered_pct |   jain_period |   worst_loss_pct |   insufficient_days |
|-------------:|:-----------------|------------:|----------:|------------------:|-------------------:|--------------:|-----------------:|--------------------:|
|         0.7  | lp_fair_scenario |      25.81  |   1890.73 |            12.077 |             77.725 |         0.996 |           21.381 |                   0 |
|         0.7  | revenue_weighted |      24.242 |   1753.85 |            13.264 |             74.204 |         0.997 |           18.109 |                   0 |
|         0.7  | equal_pct        |      25.036 |   1753.98 |            13.229 |             74.078 |         0.978 |           15.855 |                   0 |
|         0.8  | lp_fair_scenario |      33.405 |   2447.03 |             8.063 |             86.276 |         0.997 |           27.565 |                   0 |
|         0.8  | revenue_weighted |      31.7   |   2298.16 |             8.935 |             84.204 |         0.999 |           24.085 |                   0 |
|         0.8  | equal_pct        |      32.772 |   2298.12 |             9.215 |             84.089 |         0.979 |           20.266 |                   0 |
|         0.9  | lp_fair_scenario |      44.687 |   3272.59 |             3.735 |             93.826 |         0.998 |           36.727 |                   1 |
|         0.9  | revenue_weighted |      42.747 |   3102.09 |             4.328 |             92.445 |         0.999 |           32.708 |                   1 |
|         0.9  | equal_pct        |      44.201 |   3101.92 |             4.433 |             92.387 |         0.979 |           26.813 |                   1 |
|         0.95 | lp_fair_scenario |      54.435 |   3983.01 |             1.78  |             97.188 |         0.998 |           44.473 |                   3 |
|         0.95 | revenue_weighted |      52.345 |   3799.68 |             1.99  |             96.281 |         1     |           40.19  |                   3 |
|         0.95 | equal_pct        |      54.129 |   3800.97 |             2.024 |             96.269 |         0.98  |           32.405 |                   3 |

![risk levels](risk_levels.png)

## Sensitivity: a rooftop-heavy fleet

- `plants`: 40 plants, 53.6 MW, 28 % rooftop
- `plants_rooftop_heavy`: 77 plants, 47.2 MW, 85 % rooftop

Money is comparable within a fleet, not between fleets (different size). The last three columns repeat the equal-safety comparison inside each fleet.

| fleet                | method           |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |   equal_safety_factor |   equal_safety_lost_mlkr |   equal_safety_cut_mwh |
|:---------------------|:-----------------|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|----------------------:|-------------------------:|-----------------------:|
| plants               | full_shutdown    |      49.128 |   3576.67 |             3.211 |         0.128 |         0.133 |           78.985 |           2677.82  |                   0 |                   1 |                  0.93 |                   46.797 |                3398.03 |
| plants               | revenue_weighted |      42.747 |   3102.09 |             4.328 |         0.999 |         0.982 |           32.708 |            849.779 |                   0 |                   1 |                  1.04 |                   44.371 |                3219.92 |
| plants               | lp_fair          |      41.289 |   3036.5  |             5.445 |         0.997 |         0.957 |           35.262 |            843.738 |                   1 |                   1 |                  1.19 |                   49.024 |                3599.21 |
| plants               | lp_fair_scenario |      44.687 |   3272.59 |             3.735 |         0.998 |         0.965 |           36.727 |            921.472 |                   1 |                   1 |                  1    |                   44.687 |                3272.59 |
| plants_rooftop_heavy | full_shutdown    |      42.128 |   2797.07 |             4.991 |         0.297 |         0.292 |           79.28  |           2710.35  |                   0 |                   1 |                  1.13 |                   47.259 |                3125.94 |
| plants_rooftop_heavy | revenue_weighted |      42.7   |   2733.34 |             4.363 |         1     |         0.997 |           27.905 |            934.651 |                   0 |                   1 |                  1.04 |                   44.328 |                2837.64 |
| plants_rooftop_heavy | lp_fair          |      41.792 |   2682.84 |             5.55  |         0.992 |         0.983 |           30.098 |            995.352 |                   0 |                   1 |                  1.18 |                   49.126 |                3153.12 |
| plants_rooftop_heavy | lp_fair_scenario |      44.984 |   2886.44 |             3.805 |         0.994 |         0.986 |           32.581 |           1071.92  |                   0 |                   1 |                  1    |                   44.984 |                2886.44 |

## Sensitivity: only part of the solar obeys limits

Same fleet, but only the largest plants, up to the share shown, take limits; the country needs the same cut. Fairness is judged among the plants that take limits. The main case is 100 %.

|   controlled, % of capacity |   plants | method           |   lost_mlkr |   cut_mwh |   not_covered_pct |   jain_period |   jain_energy |   worst_loss_pct |   worst_lkr_per_kw |   band_relaxed_days |   insufficient_days |
|----------------------------:|---------:|:-----------------|------------:|----------:|------------------:|--------------:|--------------:|-----------------:|-------------------:|--------------------:|--------------------:|
|                      55.991 |        5 | full_shutdown    |      47.401 |   3461.84 |             3.211 |         0.663 |         0.717 |           78.985 |            2677.82 |                   0 |                   9 |
|                      55.991 |        5 | revenue_weighted |      37.64  |   2922.47 |             4.921 |         0.997 |         0.981 |           50.602 |            1294.3  |                   0 |                   9 |
|                      55.991 |        5 | lp_fair          |      36.919 |   2898.57 |             5.375 |         0.999 |         0.957 |           54.763 |            1264.2  |                   2 |                   9 |
|                      55.991 |        5 | lp_fair_scenario |      39.108 |   3061.05 |             4.328 |         0.999 |         0.964 |           56.486 |            1374.4  |                   4 |                   9 |
|                      69.765 |        9 | full_shutdown    |      48.393 |   3529.24 |             3.211 |         0.428 |         0.456 |           78.985 |            2677.82 |                   0 |                   3 |
|                      69.765 |        9 | revenue_weighted |      38.982 |   2986.73 |             4.817 |         0.998 |         0.96  |           42.968 |            1117.23 |                   0 |                   3 |
|                      69.765 |        9 | lp_fair          |      38.208 |   2968.21 |             5.375 |         0.998 |         0.926 |           46.748 |            1076.23 |                   2 |                   3 |
|                      69.765 |        9 | lp_fair_scenario |      40.586 |   3142.71 |             4.328 |         0.999 |         0.936 |           48.312 |            1118.41 |                   2 |                   3 |

National numbers, all forecast days with a required cut: how often is the cut larger than the solar under control?

![solar under control](controllable_share.png)

Values: `controllable_share.csv`.

## Slots where the cut is larger than all forecast solar (national MW)

These days get a best-effort plan: every plant at 0 % in these slots, `insufficient: true`, and the missing MW in `shortfall_mw`.

| slot             |   required |   solar P50 |   solar P90 |   must-run + margin |   demand P10 |   demand P50 |   demand < must-run + margin, % of scenarios |   demand real |   observed surplus |
|:-----------------|-----------:|------------:|------------:|--------------------:|-------------:|-------------:|---------------------------------------------:|--------------:|-------------------:|
| 2026-05-02 08:30 |    870.686 |     857.056 |     1224.17 |                 963 |      894.298 |      1430.94 |                                         13   |          1875 |             39.005 |
| 2026-05-02 08:45 |    975.488 |     959.1   |     1371.27 |                 963 |      939.011 |      1455.42 |                                         13   |          1941 |             72.678 |
| 2026-05-02 14:30 |   1113.8   |    1090.16  |     1428.38 |                 963 |      835.856 |      1643.29 |                                         14.5 |          2027 |           -121     |
| 2026-05-02 14:45 |   1073.92  |    1010.16  |     1312.49 |                 963 |      742.668 |      1577.85 |                                         17   |          2016 |           -189     |

**Why this happens.** `required_mw` can only exceed the forecast solar if demand falls below
must-run + margin in more than about 10 % of the scenarios (the "demand <" column). Then even zero
solar is too much.



## Example: 2026-05-01, method lp_fair_scenario

- P0001 (ground, 5,940 kW): limited to 17-34 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 9,240 kWh (44 % of its output in the cut period), Rs 133,613; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0002 (ground, 1,240 kW): limited to 14-33 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 1,897 kWh (47 % of its output in the cut period), Rs 27,426; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0003 (ground, 6,110 kW): limited to 0-37 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 15,021 kWh (68 % of its output in the cut period), Rs 150,212; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0004 (ground, 8,450 kW): limited to 12-34 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 14,828 kWh (49 % of its output in the cut period), Rs 214,409; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0005 (ground, 2,780 kW): limited to 0-37 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 6,821 kWh (68 % of its output in the cut period), Rs 68,206; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0006 (ground, 6,720 kW): limited to 17-36 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 10,599 kWh (44 % of its output in the cut period), Rs 153,264; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0007 (ground, 2,260 kW): limited to 9-33 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 3,734 kWh (51 % of its output in the cut period), Rs 53,989; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0008 (ground, 1,570 kW): limited to 19-41 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 1,481 kWh (27 % of its output in the cut period), Rs 34,055; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0009 (ground, 1,430 kW): limited to 14-36 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 2,302 kWh (45 % of its output in the cut period), Rs 33,286; its share of all lost income is 1.0 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0010 (ground, 2,120 kW): limited to 0-37 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 5,196 kWh (68 % of its output in the cut period), Rs 51,960; its share of all lost income is 1.1 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0011 (rooftop, 330 kW): limited to 16-36 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 404 kWh (37 % of its output in the cut period), Rs 7,062; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0012 (rooftop, 460 kW): limited to 17-40 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 566 kWh (34 % of its output in the cut period), Rs 9,877; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0013 (rooftop, 790 kW): limited to 17-39 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 1,080 kWh (38 % of its output in the cut period), Rs 16,731; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0014 (rooftop, 300 kW): limited to 16-33 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 409 kWh (42 % of its output in the cut period), Rs 6,339; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.
- P0015 (rooftop, 630 kW): limited to 15-39 % of rated power in 32 slots between 08:00 and 16:00. Expected loss 864 kWh (41 % of its output in the cut period), Rs 13,390; its share of all lost income is 0.9 times its share of capacity. Why: lowest average loss over the day-ahead scenarios, each plant's part of it near its part of capacity.

All plants and days: `explanations.md`.

58 draft plans (lp_fair_scenario) written as `allocation_plan.v1` to `data/c1/runs/allocation/plans.allocation_plan.v1.jsonl`.

