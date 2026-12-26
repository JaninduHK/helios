# C1 backtest `baseline`

Test window 2026-04-01 to 2026-11-25 (local), walk-forward with a monthly refit.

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

## solar — day_ahead

| model               |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 9409 |        100     |      5.718 |       8.159 |   0     |         1.893 |        73.281 |        15.079 |      4.222 |
| persistence         | 9409 |        100     |      5.591 |       8.625 |  -0.057 |         1.92  |        74.864 |        14.84  |      4.249 |
| hist_avg            | 9409 |        100     |      5.737 |       8.365 |  -0.025 |         1.854 |        81.72  |        17.772 |      4.174 |
| empirical_quantiles | 9409 |        100     |      5.617 |       8.519 |  -0.044 |         1.86  |        69.455 |        14.335 |      4.155 |
| nwp_physical        | 9409 |        100     |      5.997 |       7.888 |   0.033 |         1.85  |        66.702 |        12.819 |      4.177 |
| pucsl_dayahead      | 9320 |         99.054 |      5.846 |       7.482 |   0.084 |         1.683 |        71.18  |        12.052 |      3.811 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.1 |
| persistence         |       0.1 |
| hist_avg            |       0.1 |
| empirical_quantiles |       0   |
| nwp_physical        |       0.2 |
| pucsl_dayahead      |       0   |

nMAE % by season:

| season          |    n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:----------------|-----:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| SW_monsoon      | 6409 |                  5.03 |       5.13 |           5.94 |          5.07 |             6.3  |                5.11 |
| inter_monsoon_1 |  891 |                  6.64 |       6.42 |           7.51 |          5.85 |             4.42 |                6.31 |
| inter_monsoon_2 | 2109 |                  6.98 |       7.3  |           5.52 |          7.05 |             5.08 |                7.32 |

nMAE % by day_kind:

| day_kind   |    n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:-----------|-----:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| holiday    |  176 |                  4.55 |       4.49 |           5.34 |          5.14 |             3.98 |                5.13 |
| poya       |  262 |                  6.53 |       6.06 |           7.05 |          6.74 |             3.44 |                7.06 |
| weekend    | 2389 |                  5.43 |       5.34 |           6.48 |          5.51 |             5.31 |                5.68 |
| workday    | 6582 |                  5.68 |       5.9  |           5.8  |          5.59 |             6.18 |                5.69 |

![solar_day_ahead](solar_day_ahead_by_hour.png)

### solar — day_ahead: forced-curtailment days (separate group)

| model               |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 1061 |            100 |      8.832 |      11.849 |   0     |         2.931 |        53.44  |        15.101 |      6.542 |
| persistence         | 1061 |            100 |      7.87  |      12.561 |  -0.06  |         2.855 |        63.148 |        14.681 |      6.191 |
| hist_avg            | 1061 |            100 |      9.802 |      13.749 |  -0.16  |         3.314 |        59.566 |        17.838 |      7.321 |
| empirical_quantiles | 1061 |            100 |     10.612 |      14.718 |  -0.242 |         3.699 |        48.256 |        14.378 |      8.064 |
| nwp_physical        | 1061 |            100 |     12.002 |      15.495 |  -0.308 |         4.529 |        33.082 |        12.532 |      9.665 |
| pucsl_dayahead      | 1061 |            100 |      6.018 |       9.34  |   0.212 |         2.04  |        72.102 |        11.939 |      4.404 |

nMAE % by event:

| event               |   n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:--------------------|----:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| blackout_2026_10    | 301 |                  9.37 |       8.99 |           7.12 |         11.01 |             7.62 |                8.88 |
| poson_2026          |  45 |                 19.48 |      18.74 |          25.27 |         19.79 |             3.63 |               19.83 |
| rooftop_off_2026_04 | 449 |                 11.86 |      11.13 |          13.29 |          6.56 |             6.18 |                9.21 |
| rooftop_off_2026_08 | 176 |                 10.01 |       8.24 |          14.35 |          4.48 |             5.32 |                7.04 |
| vesak_2026          |  90 |                  5.27 |       4.46 |          10.69 |          4.58 |             2.39 |                4.78 |

## solar — intraday

| model               |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 150544 |        100     |      3.97  |       5.645 |   0     |         1.314 |        73.639 |        10.7   |      2.927 |
| persistence         | 150544 |        100     |     15.859 |      20.318 |  -2.599 |         3.742 |        81.945 |        26.789 |      8.349 |
| hist_avg            | 150544 |        100     |      5.749 |       8.373 |  -0.483 |         1.856 |        81.773 |        17.764 |      4.18  |
| empirical_quantiles | 150544 |        100     |      5.629 |       8.529 |  -0.511 |         1.865 |        69.253 |        14.342 |      4.166 |
| nwp_physical        | 150544 |        100     |      5.353 |       7.192 |  -0.274 |         1.72  |        67.645 |        12.755 |      3.868 |
| pucsl_dayahead      | 149120 |         99.054 |      5.846 |       7.482 |  -0.322 |         1.684 |        71.159 |        12.053 |      3.812 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       1.6 |
| persistence         |       1.4 |
| hist_avg            |       1.4 |
| empirical_quantiles |       0   |
| nwp_physical        |       2.2 |
| pucsl_dayahead      |       0.6 |

nMAE % by lead time:

| lead   |    n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:-------|-----:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| 15 min | 9409 |                  5.63 |       5.75 |           5.41 |          2.38 |             5.85 |                1.79 |
| 30 min | 9409 |                  5.63 |       5.75 |           5.35 |          4.58 |             5.85 |                2.24 |
| 45 min | 9409 |                  5.63 |       5.75 |           5.35 |          6.72 |             5.85 |                2.66 |
| 1 h    | 9409 |                  5.63 |       5.75 |           5.35 |          8.77 |             5.85 |                3.03 |
| 1.25 h | 9409 |                  5.63 |       5.75 |           5.35 |         10.72 |             5.85 |                3.36 |
| 1.5 h  | 9409 |                  5.63 |       5.75 |           5.35 |         12.59 |             5.85 |                3.65 |
| 1.75 h | 9409 |                  5.63 |       5.75 |           5.35 |         14.37 |             5.85 |                3.9  |
| 2 h    | 9409 |                  5.63 |       5.75 |           5.35 |         16.05 |             5.85 |                4.12 |
| 2.25 h | 9409 |                  5.63 |       5.75 |           5.35 |         17.64 |             5.85 |                4.32 |
| 2.5 h  | 9409 |                  5.63 |       5.75 |           5.35 |         19.13 |             5.85 |                4.5  |
| 2.75 h | 9409 |                  5.63 |       5.75 |           5.35 |         20.52 |             5.85 |                4.67 |
| 3 h    | 9409 |                  5.63 |       5.75 |           5.35 |         21.82 |             5.85 |                4.82 |
| 3.25 h | 9409 |                  5.63 |       5.75 |           5.35 |         23.03 |             5.85 |                4.95 |
| 3.5 h  | 9409 |                  5.63 |       5.75 |           5.35 |         24.14 |             5.85 |                5.07 |
| 3.75 h | 9409 |                  5.63 |       5.75 |           5.35 |         25.17 |             5.85 |                5.18 |
| 4 h    | 9409 |                  5.63 |       5.75 |           5.35 |         26.12 |             5.85 |                5.28 |

![solar_intraday lead](solar_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:----------------|-------:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| SW_monsoon      | 102544 |                  5.03 |       5.13 |           5.16 |         15.37 |             6.3  |                3.69 |
| inter_monsoon_1 |  14256 |                  6.8  |       6.58 |           6.68 |         17.22 |             4.42 |                4.54 |
| inter_monsoon_2 |  33744 |                  6.97 |       7.29 |           5.37 |         16.76 |             5.08 |                4.59 |

nMAE % by day_kind:

| day_kind   |      n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:-----------|-------:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| holiday    |   2816 |                  4.55 |       4.49 |           4.37 |         16.83 |             3.98 |                3.8  |
| poya       |   4192 |                  7.07 |       6.61 |           6.74 |         14.64 |             3.44 |                4.59 |
| weekend    |  38224 |                  5.43 |       5.34 |           5.73 |         15.16 |             5.31 |                3.65 |
| workday    | 105312 |                  5.67 |       5.9  |           5.19 |         16.14 |             6.18 |                4.06 |

![solar_intraday](solar_intraday_by_hour.png)

### solar — intraday: forced-curtailment days (separate group)

| model               |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 16976 |            100 |      8.832 |      11.849 |   0     |         3.174 |        32.139 |        10.662 |      6.91  |
| persistence         | 16976 |            100 |     13.953 |      18.66  |  -0.575 |         3.475 |        82.74  |        26.057 |      7.481 |
| hist_avg            | 16976 |            100 |      9.802 |      13.749 |  -0.16  |         3.309 |        59.661 |        17.822 |      7.311 |
| empirical_quantiles | 16976 |            100 |     10.612 |      14.718 |  -0.242 |         3.699 |        48.256 |        14.378 |      8.064 |
| nwp_physical        | 16976 |            100 |     10.962 |      14.341 |  -0.21  |         4.27  |        33.966 |        12.504 |      9.099 |
| pucsl_dayahead      | 16976 |            100 |      6.018 |       9.34  |   0.212 |         2.04  |        72.196 |        11.945 |      4.404 |

nMAE % by event:

| event               |    n |   empirical_quantiles |   hist_avg |   nwp_physical |   persistence |   pucsl_dayahead |   smart_persistence |
|:--------------------|-----:|----------------------:|-----------:|---------------:|--------------:|-----------------:|--------------------:|
| blackout_2026_10    | 4816 |                  9.37 |       8.99 |           7.27 |         16.44 |             7.62 |                8.88 |
| poson_2026          |  720 |                 19.48 |      18.74 |          22.85 |          5.38 |             3.63 |               19.83 |
| rooftop_off_2026_04 | 7184 |                 11.86 |      11.13 |          11.76 |         14.29 |             6.18 |                9.21 |
| rooftop_off_2026_08 | 2816 |                 10.01 |       8.24 |          13.13 |         10.96 |             5.32 |                7.04 |
| vesak_2026          | 1440 |                  5.27 |       4.46 |           9.16 |         14.13 |             2.39 |                4.78 |

## demand — day_ahead

| model               |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 22272 |        100     |      5.656 |       8.077 |   0     |         1.892 |        73.931 |        14.82  |      4.224 |
| calendar_week       | 22272 |        100     |      6.659 |       9.36  |  -0.159 |         2.209 |        74.214 |        17.144 |      4.939 |
| persistence         | 22272 |        100     |      7.798 |      11.095 |  -0.374 |         2.52  |        76.679 |        25.214 |      5.753 |
| hist_avg            | 22272 |        100     |      7.483 |      10.019 |  -0.24  |         2.33  |        77.33  |        21.918 |      5.347 |
| empirical_quantiles | 22272 |        100     |      7.333 |      10.442 |  -0.293 |         2.34  |        72.176 |        21.172 |      5.301 |
| pucsl_dayahead      | 22080 |         99.138 |      5.905 |       8.047 |   0.003 |         1.798 |        73.043 |        14.688 |      4.073 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       0.1 |
| calendar_week       |       0.1 |
| persistence         |       0.1 |
| hist_avg            |       0.1 |
| empirical_quantiles |       0   |
| pucsl_dayahead      |       0   |

nMAE % by season:

| season          |     n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:----------------|------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| SW_monsoon      | 14688 |            5.8  |                  6.9  |       7.17 |          7.83 |             6.05 |                5.25 |
| inter_monsoon_1 |  2880 |           10.74 |                 10.31 |       9.94 |          7.64 |             5.88 |                7.49 |
| inter_monsoon_2 |  4704 |            6.84 |                  6.85 |       6.96 |          7.79 |             5.47 |                5.79 |

nMAE % by day_kind:

| day_kind   |     n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:-----------|------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| holiday    |   672 |            8.42 |                 15.04 |      13.5  |          8.66 |             6.49 |                8.42 |
| poya       |   864 |            9.06 |                 16.6  |      14.97 |         16.33 |             5.92 |                9.06 |
| weekend    |  5856 |            6.17 |                  9.65 |       8.01 |          8.21 |             5.33 |                6.17 |
| workday    | 14880 |            6.63 |                  5.53 |       6.57 |          7.1  |             6.1  |                5.13 |

![demand_day_ahead](demand_day_ahead_by_hour.png)

### demand — day_ahead: forced-curtailment days (separate group)

| model               |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|-----:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 1632 |            100 |     10.385 |      14.29  |   0     |         3.847 |        48.223 |        14.509 |      8.299 |
| calendar_week       | 1632 |            100 |     12.776 |      17.232 |  -0.206 |         4.816 |        46.63  |        16.829 |     10.345 |
| persistence         | 1632 |            100 |     10.298 |      13.528 |   0.053 |         3.316 |        64.338 |        25.083 |      7.478 |
| hist_avg            | 1632 |            100 |     15.121 |      19.517 |  -0.366 |         5.228 |        46.262 |        21.745 |     11.406 |
| empirical_quantiles | 1632 |            100 |     17.414 |      22.083 |  -0.545 |         5.595 |        53.248 |        23.451 |     12.157 |
| pucsl_dayahead      | 1632 |            100 |      6.051 |       8.535 |   0.403 |         1.959 |        69.179 |        14.108 |      4.375 |

nMAE % by event:

| event               |   n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:--------------------|----:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| poson_2026          |  96 |           19.34 |                 25.99 |      24.68 |         21.32 |             3.78 |               19.34 |
| rooftop_off_2026_04 | 960 |           15.03 |                 19.64 |      17.09 |          8.31 |             6.42 |               10.84 |
| rooftop_off_2026_08 | 384 |            7.3  |                 11.99 |      10.35 |         10.1  |             6.45 |                7.61 |
| vesak_2026          | 192 |            9.18 |                 12.82 |      10.03 |         15.12 |             4.53 |                9.18 |

## demand — intraday

| model               |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|-------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 356352 |        100     |      3.928 |       6.116 |   0     |         1.363 |        72.516 |         9.569 |      3.012 |
| calendar_week       | 356352 |        100     |      6.625 |       9.326 |  -0.525 |         2.197 |        74.295 |        17.082 |      4.914 |
| persistence         | 356352 |        100     |      9.805 |      12.773 |  -1.088 |         2.624 |        73.043 |        18.434 |      5.849 |
| hist_avg            | 356352 |        100     |      7.465 |      10.001 |  -0.635 |         2.324 |        77.236 |        21.856 |      5.333 |
| empirical_quantiles | 356352 |        100     |      7.309 |      10.423 |  -0.704 |         2.329 |        72.346 |        21.176 |      5.281 |
| pucsl_dayahead      | 353280 |         99.138 |      5.905 |       8.047 |  -0.318 |         1.798 |        73.098 |        14.705 |      4.072 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model               |   seconds |
|:--------------------|----------:|
| smart_persistence   |       1.5 |
| calendar_week       |       1.4 |
| persistence         |       1.5 |
| hist_avg            |       1.5 |
| empirical_quantiles |       0   |
| pucsl_dayahead      |       0.6 |

nMAE % by lead time:

| lead   |     n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:-------|------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| 15 min | 22272 |            6.63 |                  7.31 |       7.46 |          1.92 |              5.9 |                1.48 |
| 30 min | 22272 |            6.63 |                  7.31 |       7.46 |          3.47 |              5.9 |                2.07 |
| 45 min | 22272 |            6.63 |                  7.31 |       7.46 |          4.91 |              5.9 |                2.56 |
| 1 h    | 22272 |            6.63 |                  7.31 |       7.46 |          6.21 |              5.9 |                2.96 |
| 1.25 h | 22272 |            6.63 |                  7.31 |       7.46 |          7.38 |              5.9 |                3.3  |
| 1.5 h  | 22272 |            6.63 |                  7.31 |       7.46 |          8.41 |              5.9 |                3.6  |
| 1.75 h | 22272 |            6.63 |                  7.31 |       7.46 |          9.31 |              5.9 |                3.87 |
| 2 h    | 22272 |            6.63 |                  7.31 |       7.46 |         10.09 |              5.9 |                4.09 |
| 2.25 h | 22272 |            6.63 |                  7.31 |       7.46 |         10.79 |              5.9 |                4.29 |
| 2.5 h  | 22272 |            6.63 |                  7.31 |       7.46 |         11.46 |              5.9 |                4.48 |
| 2.75 h | 22272 |            6.63 |                  7.31 |       7.46 |         12.12 |              5.9 |                4.65 |
| 3 h    | 22272 |            6.63 |                  7.31 |       7.46 |         12.8  |              5.9 |                4.8  |
| 3.25 h | 22272 |            6.63 |                  7.31 |       7.46 |         13.49 |              5.9 |                4.95 |
| 3.5 h  | 22272 |            6.63 |                  7.31 |       7.46 |         14.17 |              5.9 |                5.11 |
| 3.75 h | 22272 |            6.63 |                  7.31 |       7.46 |         14.84 |              5.9 |                5.25 |
| 4 h    | 22272 |            6.63 |                  7.31 |       7.46 |         15.5  |              5.9 |                5.38 |

![demand_intraday lead](demand_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:----------------|-------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| SW_monsoon      | 235008 |            5.78 |                  6.88 |       7.16 |          9.49 |             6.05 |                3.69 |
| inter_monsoon_1 |  46080 |           10.59 |                 10.26 |       9.9  |          9.37 |             5.88 |                4.47 |
| inter_monsoon_2 |  75264 |            6.84 |                  6.84 |       6.94 |         11.05 |             5.47 |                4.34 |

nMAE % by day_kind:

| day_kind   |      n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:-----------|-------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| holiday    |  10752 |            8.03 |                 14.99 |      13.45 |          9.09 |             6.49 |                4.53 |
| poya       |  13824 |            8.9  |                 16.64 |      15.03 |          8.26 |             5.92 |                4.69 |
| weekend    |  93696 |            6.1  |                  9.62 |       7.98 |          9.14 |             5.33 |                3.94 |
| workday    | 238080 |            6.63 |                  5.51 |       6.55 |         10.19 |             6.1  |                3.85 |

![demand_intraday](demand_intraday_by_hour.png)

### demand — intraday: forced-curtailment days (separate group)

| model               |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   skill |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:--------------------|------:|---------------:|-----------:|------------:|--------:|--------------:|--------------:|--------------:|-----------:|
| smart_persistence   | 26112 |            100 |      4.799 |       7.054 |   0     |         1.711 |        62.316 |         9.339 |      3.741 |
| calendar_week       | 26112 |            100 |     12.533 |      17.096 |  -1.423 |         4.733 |        47.733 |        16.775 |     10.162 |
| persistence         | 26112 |            100 |      8.356 |      10.795 |  -0.53  |         2.366 |        72.729 |        18.224 |      5.118 |
| hist_avg            | 26112 |            100 |     15.066 |      19.451 |  -1.757 |         5.197 |        46.507 |        21.684 |     11.34  |
| empirical_quantiles | 26112 |            100 |     17.35  |      22.022 |  -2.122 |         5.529 |        54.228 |        23.68  |     12.049 |
| pucsl_dayahead      | 26112 |            100 |      6.051 |       8.535 |  -0.21  |         1.959 |        69.24  |        14.122 |      4.375 |

nMAE % by event:

| event               |     n |   calendar_week |   empirical_quantiles |   hist_avg |   persistence |   pucsl_dayahead |   smart_persistence |
|:--------------------|------:|----------------:|----------------------:|-----------:|--------------:|-----------------:|--------------------:|
| poson_2026          |  1536 |           18.8  |                 25.99 |      24.7  |          7.56 |             3.78 |                6.31 |
| rooftop_off_2026_04 | 15360 |           14.59 |                 19.53 |      16.98 |          8.42 |             6.42 |                4.69 |
| rooftop_off_2026_08 |  6144 |            7.07 |                 11.99 |      10.38 |          8.2  |             6.45 |                4.88 |
| vesak_2026          |  3072 |           10.02 |                 12.84 |      10.07 |          8.74 |             4.53 |                4.4  |

## Rooftop series

### Join at 2025-07-11 (own estimate before, PUCSL after)

Mean daily rooftop energy, 28 normal days each side: 6167 MWh before, 6052 MWh after. Our estimate alone changes by -25 MWh over the same days (weather), so the join itself adds **-89 MWh/day (-1.4 %)**. PUCSL / estimate in the month after: 0.99. No step worth correcting.

![rooftop join](rooftop_join.png)

Fit quality vs PUCSL (% of rooftop capacity, daytime): fit window nMAE 4.4, bias +0.2; later check window nMAE 5.0, bias +3.4.

### What the location weights mean

rooftop MW = rooftop capacity x sum over points (weight x GHI / 1000). The weights are fitted (non-negative least squares) to PUCSL's series. Their **sum** is an effective performance ratio and is stable across quarters. The **split** between points is not: irradiance at nearby points moves together, so the fit can trade one point for another with almost no change in error, and zero weights mean 'adds nothing beyond the others', not 'no panels there'. Read the weights as a weather index, not as where panels are; do not report them as a regional breakdown.

| point                   |   2025Q3 |   2025Q4 |   2026Q1 |   full fit |
|:------------------------|---------:|---------:|---------:|-----------:|
| anuradhapura            |    0     |    0     |    0     |      0     |
| colombo                 |    0.109 |    0.252 |    0.21  |      0.201 |
| gampaha                 |    0.06  |    0.087 |    0.017 |      0.049 |
| hambantota              |    0.144 |    0.129 |    0.195 |      0.2   |
| jaffna                  |    0.182 |    0.132 |    0.076 |      0.112 |
| kandy                   |    0.007 |    0.068 |    0.101 |      0.05  |
| kurunegala              |    0.061 |    0.06  |    0.114 |      0.061 |
| puttalam                |    0.171 |    0.064 |    0     |      0.072 |
| sum (performance ratio) |    0.734 |    0.792 |    0.713 |      0.745 |

### Data gaps and possible forced cuts

PUCSL rooftop series is 0 all day on sunny days (treated as data gaps, solar not scored): 2025-12-21, 2026-03-19, 2026-07-01, 2026-08-16.

Other days where PUCSL rooftop energy is < 75 % of the weather estimate and no event is tagged (candidates only; may be cloud the reanalysis missed):

| date_local   |   pucsl_mwh |   estimate_mwh |   ratio |
|:-------------|------------:|---------------:|--------:|
| 2026-08-03   |     1184.5  |        7007.75 |    0.17 |
| 2026-09-20   |     3481.25 |        7237.18 |    0.48 |
| 2026-06-22   |     4522.5  |        8285.72 |    0.55 |
| 2026-04-24   |     4921.25 |        8724.8  |    0.56 |
| 2026-11-14   |     3645.5  |        5933.73 |    0.61 |
| 2026-09-16   |     5811    |        8784.26 |    0.66 |
| 2025-11-06   |     4760    |        7185.79 |    0.66 |
| 2026-05-12   |     5310.75 |        7845.29 |    0.68 |
| 2026-10-29   |     6720.5  |        9777.07 |    0.69 |
| 2026-10-28   |     6716.75 |        9556.91 |    0.7  |
| 2026-06-13   |     7347.75 |       10344.6  |    0.71 |
| 2026-01-08   |     3615    |        5064.61 |    0.71 |
| 2026-10-15   |     5293.5  |        7313.32 |    0.72 |
| 2025-10-25   |     3673.25 |        5068.79 |    0.72 |
| 2026-06-27   |     7213.75 |        9897.8  |    0.73 |
| 2026-06-17   |     7125.75 |        9763.66 |    0.73 |
| 2026-08-04   |     5534.75 |        7574.01 |    0.73 |
| 2026-06-16   |     7832    |       10626.5  |    0.74 |
| 2026-07-04   |     6522.75 |        8791.97 |    0.74 |
| 2026-05-22   |     5866.5  |        7859.11 |    0.75 |

