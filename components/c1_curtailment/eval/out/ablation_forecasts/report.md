# C1 backtest `ablation_forecasts`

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

| model                    |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:-------------------------|-----:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| chronos2                 | 9409 |            100 |      3.902 |       5.935 |         1.269 |        81.964 |        12.823 |      2.86  |
| chronos2+cal             | 9409 |            100 |      3.902 |       5.935 |         1.296 |        79.637 |        13.988 |      2.915 |
| chronos2-no_weather      | 9409 |            100 |      4.93  |       7.614 |         1.657 |        85.227 |        18.998 |      3.71  |
| chronos2-no_weather+cal  | 9409 |            100 |      4.93  |       7.614 |         1.69  |        79.7   |        18.501 |      3.778 |
| chronos2-no_calendar     | 9409 |            100 |      3.918 |       5.925 |         1.269 |        81.114 |        12.558 |      2.863 |
| chronos2-no_calendar+cal | 9409 |            100 |      3.918 |       5.925 |         1.294 |        79.817 |        13.823 |      2.917 |

CRPS change against `chronos2+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                    |    n |   crps_pct |   chronos2+cal on same rows |   change_pct |     p5 |    p95 |
|:-------------------------|-----:|-----------:|----------------------------:|-------------:|-------:|-------:|
| chronos2-no_calendar+cal | 9409 |      2.917 |                       2.915 |        0.081 | -0.72  |  0.895 |
| chronos2-no_weather+cal  | 9409 |      3.778 |                       2.915 |       29.626 | 22.972 | 36.476 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model                |   seconds |
|:---------------------|----------:|
| chronos2             |     198   |
| chronos2-no_weather  |     126.4 |
| chronos2-no_calendar |     130.4 |

nMAE % by season:

| season          |    n |   chronos2 |   chronos2+cal |   chronos2-no_calendar |   chronos2-no_calendar+cal |   chronos2-no_weather |   chronos2-no_weather+cal |
|:----------------|-----:|-----------:|---------------:|-----------------------:|---------------------------:|----------------------:|--------------------------:|
| SW_monsoon      | 6409 |       3.48 |           3.48 |                   3.51 |                       3.51 |                  4.21 |                      4.21 |
| inter_monsoon_1 |  891 |       4.28 |           4.28 |                   4.29 |                       4.29 |                  5.56 |                      5.56 |
| inter_monsoon_2 | 2109 |       5.03 |           5.03 |                   5.01 |                       5.01 |                  6.84 |                      6.84 |

nMAE % by day_kind:

| day_kind   |    n |   chronos2 |   chronos2+cal |   chronos2-no_calendar |   chronos2-no_calendar+cal |   chronos2-no_weather |   chronos2-no_weather+cal |
|:-----------|-----:|-----------:|---------------:|-----------------------:|---------------------------:|----------------------:|--------------------------:|
| holiday    |  176 |       2.95 |           2.95 |                   3.26 |                       3.26 |                  3.98 |                      3.98 |
| poya       |  262 |       5.21 |           5.21 |                   5.24 |                       5.24 |                  6.44 |                      6.44 |
| weekend    | 2389 |       4.38 |           4.38 |                   4.34 |                       4.34 |                  5.1  |                      5.1  |
| workday    | 6582 |       3.7  |           3.7  |                   3.73 |                       3.73 |                  4.83 |                      4.83 |

![solar_day_ahead](solar_day_ahead_by_hour.png)

### solar — day_ahead: forced-curtailment days (separate group)

| model                    |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:-------------------------|-----:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| chronos2                 | 1061 |            100 |      8.702 |      12.451 |         3.105 |        55.608 |        14.54  |      6.736 |
| chronos2+cal             | 1061 |            100 |      8.702 |      12.451 |         3.001 |        55.891 |        16.893 |      6.58  |
| chronos2-no_weather      | 1061 |            100 |      9.154 |      12.772 |         2.97  |        83.412 |        29.228 |      6.493 |
| chronos2-no_weather+cal  | 1061 |            100 |      9.154 |      12.772 |         2.97  |        83.789 |        29.316 |      6.49  |
| chronos2-no_calendar     | 1061 |            100 |      9.058 |      12.822 |         3.241 |        51.744 |        13.952 |      7.033 |
| chronos2-no_calendar+cal | 1061 |            100 |      9.058 |      12.822 |         3.138 |        54.948 |        16.583 |      6.872 |

nMAE % by event:

| event               |   n |   chronos2 |   chronos2+cal |   chronos2-no_calendar |   chronos2-no_calendar+cal |   chronos2-no_weather |   chronos2-no_weather+cal |
|:--------------------|----:|-----------:|---------------:|-----------------------:|---------------------------:|----------------------:|--------------------------:|
| blackout_2026_10    | 301 |       7.9  |           7.9  |                   8.16 |                       8.16 |                  8.24 |                      8.24 |
| poson_2026          |  45 |      19.97 |          19.97 |                  20.42 |                      20.42 |                 19.01 |                     19.01 |
| rooftop_off_2026_04 | 449 |       7.88 |           7.88 |                   8.31 |                       8.31 |                  9.77 |                      9.77 |
| rooftop_off_2026_08 | 176 |      11.02 |          11.02 |                  11.68 |                      11.68 |                  8.56 |                      8.56 |
| vesak_2026          |  90 |       5.31 |           5.31 |                   4.99 |                       4.99 |                  5.34 |                      5.34 |

## solar — intraday

| model                       |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:----------------------------|-------:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                 | 150544 |            100 |      2.996 |       4.52  |         0.969 |        83.006 |         9.375 |      2.175 |
| nn_quantile+cal             | 150544 |            100 |      2.996 |       4.52  |         0.942 |        80.119 |         9.308 |      2.102 |
| nn_quantile-no_weather      | 150544 |            100 |      3.128 |       4.723 |         1.018 |        83.245 |        10.285 |      2.296 |
| nn_quantile-no_weather+cal  | 150544 |            100 |      3.128 |       4.723 |         1.012 |        79.962 |        10.144 |      2.275 |
| nn_quantile-no_calendar     | 150544 |            100 |      3.084 |       4.605 |         0.991 |        82.675 |         9.54  |      2.229 |
| nn_quantile-no_calendar+cal | 150544 |            100 |      3.084 |       4.605 |         0.963 |        80.143 |         9.44  |      2.15  |

CRPS change against `nn_quantile+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                       |      n |   crps_pct |   nn_quantile+cal on same rows |   change_pct |    p5 |    p95 |
|:----------------------------|-------:|-----------:|-------------------------------:|-------------:|------:|-------:|
| nn_quantile-no_calendar+cal | 150544 |      2.15  |                          2.102 |        2.289 | 1.36  |  3.325 |
| nn_quantile-no_weather+cal  | 150544 |      2.275 |                          2.102 |        8.246 | 5.835 | 10.859 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model                   |   seconds |
|:------------------------|----------:|
| nn_quantile             |     109.6 |
| nn_quantile-no_weather  |      94.3 |
| nn_quantile-no_calendar |     102.9 |

nMAE % by lead time:

| lead   |    n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:-------|-----:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| 15 min | 9409 |          1.56 |              1.56 |                      1.64 |                          1.64 |                     1.49 |                         1.49 |
| 30 min | 9409 |          1.96 |              1.96 |                      2.11 |                          2.11 |                     1.79 |                         1.79 |
| 45 min | 9409 |          2.17 |              2.17 |                      2.29 |                          2.29 |                     2.09 |                         2.09 |
| 1 h    | 9409 |          2.38 |              2.38 |                      2.48 |                          2.48 |                     2.36 |                         2.36 |
| 1.25 h | 9409 |          2.58 |              2.58 |                      2.66 |                          2.66 |                     2.62 |                         2.62 |
| 1.5 h  | 9409 |          2.76 |              2.76 |                      2.84 |                          2.84 |                     2.85 |                         2.85 |
| 1.75 h | 9409 |          2.91 |              2.91 |                      2.99 |                          2.99 |                     3.05 |                         3.05 |
| 2 h    | 9409 |          3.06 |              3.06 |                      3.13 |                          3.13 |                     3.22 |                         3.22 |
| 2.25 h | 9409 |          3.19 |              3.19 |                      3.26 |                          3.26 |                     3.38 |                         3.38 |
| 2.5 h  | 9409 |          3.31 |              3.31 |                      3.38 |                          3.38 |                     3.53 |                         3.53 |
| 2.75 h | 9409 |          3.42 |              3.42 |                      3.49 |                          3.49 |                     3.67 |                         3.67 |
| 3 h    | 9409 |          3.53 |              3.53 |                      3.6  |                          3.6  |                     3.79 |                         3.79 |
| 3.25 h | 9409 |          3.63 |              3.63 |                      3.7  |                          3.7  |                     3.9  |                         3.9  |
| 3.5 h  | 9409 |          3.73 |              3.73 |                      3.81 |                          3.81 |                     4.01 |                         4.01 |
| 3.75 h | 9409 |          3.82 |              3.82 |                      3.93 |                          3.93 |                     4.11 |                         4.11 |
| 4 h    | 9409 |          3.92 |              3.92 |                      4.05 |                          4.05 |                     4.21 |                         4.21 |

![solar_intraday lead](solar_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:----------------|-------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| SW_monsoon      | 102544 |          2.76 |              2.76 |                      2.84 |                          2.84 |                     2.83 |                         2.83 |
| inter_monsoon_1 |  14256 |          3.98 |              3.98 |                      4.02 |                          4.02 |                     3.8  |                         3.8  |
| inter_monsoon_2 |  33744 |          3.3  |              3.3  |                      3.43 |                          3.43 |                     3.75 |                         3.75 |

nMAE % by day_kind:

| day_kind   |      n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:-----------|-------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| holiday    |   2816 |          2.53 |              2.53 |                      2.76 |                          2.76 |                     2.91 |                         2.91 |
| poya       |   4192 |          3.34 |              3.34 |                      3.93 |                          3.93 |                     3.38 |                         3.38 |
| weekend    |  38224 |          3    |              3    |                      3.05 |                          3.05 |                     3.05 |                         3.05 |
| workday    | 105312 |          2.99 |              2.99 |                      3.07 |                          3.07 |                     3.15 |                         3.15 |

![solar_intraday](solar_intraday_by_hour.png)

### solar — intraday: forced-curtailment days (separate group)

| model                       |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:----------------------------|------:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                 | 16976 |            100 |      7.907 |      11.425 |         3.025 |        47.155 |         9.145 |      6.44  |
| nn_quantile+cal             | 16976 |            100 |      7.907 |      11.425 |         2.875 |        49.252 |         9.378 |      6.122 |
| nn_quantile-no_weather      | 16976 |            100 |      6.882 |       9.902 |         2.321 |        54.336 |        10.923 |      5.147 |
| nn_quantile-no_weather+cal  | 16976 |            100 |      6.882 |       9.902 |         2.431 |        51.043 |        10.396 |      5.285 |
| nn_quantile-no_calendar     | 16976 |            100 |      8.64  |      12.355 |         3.332 |        44.775 |         9.576 |      7.087 |
| nn_quantile-no_calendar+cal | 16976 |            100 |      8.64  |      12.355 |         3.174 |        48.068 |         9.76  |      6.755 |

nMAE % by event:

| event               |    n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:--------------------|-----:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| blackout_2026_10    | 4816 |          5.97 |              5.97 |                      6.44 |                          6.44 |                     6.87 |                         6.87 |
| poson_2026          |  720 |         18.19 |             18.19 |                     19.7  |                         19.7  |                    15.58 |                        15.58 |
| rooftop_off_2026_04 | 7184 |          8.53 |              8.53 |                      9.28 |                          9.28 |                     6.43 |                         6.43 |
| rooftop_off_2026_08 | 2816 |          8.59 |              8.59 |                      9.55 |                          9.55 |                     7.37 |                         7.37 |
| vesak_2026          | 1440 |          4.82 |              4.82 |                      5.52 |                          5.52 |                     3.88 |                         3.88 |

## demand — day_ahead

| model                       |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:----------------------------|------:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                 | 22272 |            100 |      4.212 |       6.04  |         1.342 |        77.178 |        12.449 |      3.048 |
| nn_quantile+cal             | 22272 |            100 |      4.212 |       6.04  |         1.353 |        79.167 |        13.686 |      3.03  |
| nn_quantile-no_weather      | 22272 |            100 |      4.371 |       6.191 |         1.389 |        78.502 |        12.861 |      3.142 |
| nn_quantile-no_weather+cal  | 22272 |            100 |      4.371 |       6.191 |         1.423 |        78.857 |        14.406 |      3.18  |
| nn_quantile-no_calendar     | 22272 |            100 |      6.531 |       9.36  |         2.001 |        75.7   |        18.551 |      4.605 |
| nn_quantile-no_calendar+cal | 22272 |            100 |      6.531 |       9.36  |         1.823 |        80.159 |        16.736 |      4.017 |

CRPS change against `nn_quantile+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                       |     n |   crps_pct |   nn_quantile+cal on same rows |   change_pct |     p5 |    p95 |
|:----------------------------|------:|-----------:|-------------------------------:|-------------:|-------:|-------:|
| nn_quantile-no_weather+cal  | 22272 |      3.18  |                           3.03 |        4.953 |  2.662 |  7.634 |
| nn_quantile-no_calendar+cal | 22272 |      4.017 |                           3.03 |       32.568 | 26.792 | 38.798 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model                   |   seconds |
|:------------------------|----------:|
| nn_quantile             |      26.2 |
| nn_quantile-no_weather  |      26.8 |
| nn_quantile-no_calendar |      26.2 |

nMAE % by season:

| season          |     n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:----------------|------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| SW_monsoon      | 14688 |          3.92 |              3.92 |                      6.14 |                          6.14 |                     4.04 |                         4.04 |
| inter_monsoon_1 |  2880 |          6.19 |              6.19 |                      9.38 |                          9.38 |                     6.06 |                         6.06 |
| inter_monsoon_2 |  4704 |          3.92 |              3.92 |                      6    |                          6    |                     4.36 |                         4.36 |

nMAE % by day_kind:

| day_kind   |     n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:-----------|------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| holiday    |   672 |          8.91 |              8.91 |                     12.35 |                         12.35 |                     8.52 |                         8.52 |
| poya       |   864 |          6.29 |              6.29 |                     15.36 |                         15.36 |                     6.35 |                         6.35 |
| weekend    |  5856 |          4.06 |              4.06 |                      7.74 |                          7.74 |                     4.36 |                         4.36 |
| workday    | 14880 |          3.94 |              3.94 |                      5.28 |                          5.28 |                     4.07 |                         4.07 |

![demand_day_ahead](demand_day_ahead_by_hour.png)

### demand — day_ahead: forced-curtailment days (separate group)

| model                       |    n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:----------------------------|-----:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                 | 1632 |            100 |      8.62  |      11.661 |         2.81  |        55.821 |        15.943 |      6.317 |
| nn_quantile+cal             | 1632 |            100 |      8.62  |      11.661 |         2.734 |        62.684 |        18.445 |      6.097 |
| nn_quantile-no_weather      | 1632 |            100 |      8.316 |      11.211 |         2.579 |        66.605 |        18.254 |      5.879 |
| nn_quantile-no_weather+cal  | 1632 |            100 |      8.316 |      11.211 |         2.668 |        64.4   |        18.321 |      5.976 |
| nn_quantile-no_calendar     | 1632 |            100 |     14.359 |      18.772 |         4.185 |        59.375 |        23.943 |      9.553 |
| nn_quantile-no_calendar+cal | 1632 |            100 |     14.359 |      18.772 |         3.586 |        78.738 |        26.223 |      8.204 |

nMAE % by event:

| event               |   n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:--------------------|----:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------:|-----------------------------:|
| poson_2026          |  96 |         11.75 |             11.75 |                     20.26 |                         20.26 |                    11.48 |                        11.48 |
| rooftop_off_2026_04 | 960 |          9.67 |              9.67 |                     16.17 |                         16.17 |                     9.34 |                         9.34 |
| rooftop_off_2026_08 | 384 |          3.87 |              3.87 |                      9.87 |                          9.87 |                     3.8  |                         3.8  |
| vesak_2026          | 192 |         11.31 |             11.31 |                     11.32 |                         11.32 |                    10.66 |                        10.66 |

## demand — intraday

| model                            |      n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:---------------------------------|-------:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                      | 356352 |            100 |      2.911 |       4.392 |         0.936 |        78.962 |         8.859 |      2.116 |
| nn_quantile+cal                  | 356352 |            100 |      2.911 |       4.392 |         0.938 |        78.901 |         9.243 |      2.105 |
| nn_quantile-no_weather           | 356352 |            100 |      2.974 |       4.485 |         0.958 |        79.268 |         8.977 |      2.165 |
| nn_quantile-no_weather+cal       | 356352 |            100 |      2.974 |       4.485 |         0.959 |        79.269 |         9.505 |      2.154 |
| nn_quantile-no_calendar          | 356352 |            100 |      3.897 |       6.046 |         1.282 |        77.333 |        11.594 |      2.881 |
| nn_quantile-no_calendar+cal      | 356352 |            100 |      3.897 |       6.046 |         1.289 |        79.114 |        12.776 |      2.894 |
| nn_quantile-no_calendar_base     | 356352 |            100 |      3.915 |       5.618 |         1.236 |        80.216 |        11.855 |      2.808 |
| nn_quantile-no_calendar_base+cal | 356352 |            100 |      3.915 |       5.618 |         1.148 |        79.119 |        10.471 |      2.56  |

CRPS change against `nn_quantile+cal` in % (negative = better); p5-p95 from resampled weeks. A range that crosses 0 is no clear difference.

| model                            |      n |   crps_pct |   nn_quantile+cal on same rows |   change_pct |     p5 |    p95 |
|:---------------------------------|-------:|-----------:|-------------------------------:|-------------:|-------:|-------:|
| nn_quantile-no_weather+cal       | 356352 |      2.154 |                          2.105 |        2.346 |  1.078 |  3.581 |
| nn_quantile-no_calendar_base+cal | 356352 |      2.56  |                          2.105 |       21.618 | 18.427 | 24.996 |
| nn_quantile-no_calendar+cal      | 356352 |      2.894 |                          2.105 |       37.501 | 34.07  | 40.904 |

Computing time for the whole walk-forward (all monthly fits, forecasts and calibration windows), seconds:

| model                        |   seconds |
|:-----------------------------|----------:|
| nn_quantile                  |     107.3 |
| nn_quantile-no_weather       |      98.6 |
| nn_quantile-no_calendar      |     107   |
| nn_quantile-no_calendar_base |     106.3 |

nMAE % by lead time:

| lead   |     n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_calendar_base |   nn_quantile-no_calendar_base+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:-------|------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------------:|-----------------------------------:|-------------------------:|-----------------------------:|
| 15 min | 22272 |          1.38 |              1.38 |                      1.48 |                          1.48 |                           1.56 |                               1.56 |                     1.44 |                         1.44 |
| 30 min | 22272 |          1.9  |              1.9  |                      2.09 |                          2.09 |                           2.67 |                               2.67 |                     1.85 |                         1.85 |
| 45 min | 22272 |          2.2  |              2.2  |                      2.56 |                          2.56 |                           3.05 |                               3.05 |                     2.19 |                         2.19 |
| 1 h    | 22272 |          2.44 |              2.44 |                      2.95 |                          2.95 |                           3.37 |                               3.37 |                     2.46 |                         2.46 |
| 1.25 h | 22272 |          2.65 |              2.65 |                      3.29 |                          3.29 |                           3.63 |                               3.63 |                     2.68 |                         2.68 |
| 1.5 h  | 22272 |          2.81 |              2.81 |                      3.58 |                          3.58 |                           3.83 |                               3.83 |                     2.86 |                         2.86 |
| 1.75 h | 22272 |          2.96 |              2.96 |                      3.84 |                          3.84 |                           3.99 |                               3.99 |                     3.02 |                         3.02 |
| 2 h    | 22272 |          3.07 |              3.07 |                      4.06 |                          4.06 |                           4.13 |                               4.13 |                     3.14 |                         3.14 |
| 2.25 h | 22272 |          3.16 |              3.16 |                      4.25 |                          4.25 |                           4.25 |                               4.25 |                     3.24 |                         3.24 |
| 2.5 h  | 22272 |          3.24 |              3.24 |                      4.44 |                          4.44 |                           4.35 |                               4.35 |                     3.33 |                         3.33 |
| 2.75 h | 22272 |          3.31 |              3.31 |                      4.6  |                          4.6  |                           4.44 |                               4.44 |                     3.4  |                         3.4  |
| 3 h    | 22272 |          3.37 |              3.37 |                      4.75 |                          4.75 |                           4.52 |                               4.52 |                     3.46 |                         3.46 |
| 3.25 h | 22272 |          3.43 |              3.43 |                      4.9  |                          4.9  |                           4.59 |                               4.59 |                     3.53 |                         3.53 |
| 3.5 h  | 22272 |          3.49 |              3.49 |                      5.05 |                          5.05 |                           4.67 |                               4.67 |                     3.59 |                         3.59 |
| 3.75 h | 22272 |          3.56 |              3.56 |                      5.19 |                          5.19 |                           4.76 |                               4.76 |                     3.66 |                         3.66 |
| 4 h    | 22272 |          3.62 |              3.62 |                      5.31 |                          5.31 |                           4.85 |                               4.85 |                     3.72 |                         3.72 |

![demand_intraday lead](demand_intraday_by_lead.png)

nMAE % by season:

| season          |      n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_calendar_base |   nn_quantile-no_calendar_base+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:----------------|-------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------------:|-----------------------------------:|-------------------------:|-----------------------------:|
| SW_monsoon      | 235008 |          2.7  |              2.7  |                      3.66 |                          3.66 |                           3.65 |                               3.65 |                     2.77 |                         2.77 |
| inter_monsoon_1 |  46080 |          3.65 |              3.65 |                      4.46 |                          4.46 |                           4.82 |                               4.82 |                     3.57 |                         3.57 |
| inter_monsoon_2 |  75264 |          3.12 |              3.12 |                      4.3  |                          4.3  |                           4.18 |                               4.18 |                     3.25 |                         3.25 |

nMAE % by day_kind:

| day_kind   |      n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_calendar_base |   nn_quantile-no_calendar_base+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:-----------|-------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------------:|-----------------------------------:|-------------------------:|-----------------------------:|
| holiday    |  10752 |          4.07 |              4.07 |                      4.55 |                          4.55 |                           5.63 |                               5.63 |                     3.98 |                         3.98 |
| poya       |  13824 |          3.7  |              3.7  |                      4.64 |                          4.64 |                           6.68 |                               6.68 |                     3.84 |                         3.84 |
| weekend    |  93696 |          2.88 |              2.88 |                      3.93 |                          3.93 |                           4.4  |                               4.4  |                     2.94 |                         2.94 |
| workday    | 238080 |          2.83 |              2.83 |                      3.81 |                          3.81 |                           3.49 |                               3.49 |                     2.89 |                         2.89 |

![demand_intraday](demand_intraday_by_hour.png)

### demand — intraday: forced-curtailment days (separate group)

| model                            |     n |   coverage_pct |   nMAE_pct |   nRMSE_pct |   pinball_pct |   cover80_pct |   width80_pct |   crps_pct |
|:---------------------------------|------:|---------------:|-----------:|------------:|--------------:|--------------:|--------------:|-----------:|
| nn_quantile                      | 26112 |            100 |      4.235 |       6.147 |         1.382 |        69.826 |        10.568 |      3.111 |
| nn_quantile+cal                  | 26112 |            100 |      4.235 |       6.147 |         1.398 |        67.536 |        10.677 |      3.131 |
| nn_quantile-no_weather           | 26112 |            100 |      4.045 |       5.9   |         1.303 |        74.874 |        11.226 |      2.947 |
| nn_quantile-no_weather+cal       | 26112 |            100 |      4.045 |       5.9   |         1.317 |        72.859 |        11.357 |      2.961 |
| nn_quantile-no_calendar          | 26112 |            100 |      4.795 |       7.028 |         1.596 |        71.699 |        12.105 |      3.567 |
| nn_quantile-no_calendar+cal      | 26112 |            100 |      4.795 |       7.028 |         1.608 |        73.108 |        13.484 |      3.594 |
| nn_quantile-no_calendar_base     | 26112 |            100 |      5.733 |       7.704 |         1.789 |        69.351 |        14.319 |      4.068 |
| nn_quantile-no_calendar_base+cal | 26112 |            100 |      5.733 |       7.704 |         1.659 |        69.037 |        12.552 |      3.718 |

nMAE % by event:

| event               |     n |   nn_quantile |   nn_quantile+cal |   nn_quantile-no_calendar |   nn_quantile-no_calendar+cal |   nn_quantile-no_calendar_base |   nn_quantile-no_calendar_base+cal |   nn_quantile-no_weather |   nn_quantile-no_weather+cal |
|:--------------------|------:|--------------:|------------------:|--------------------------:|------------------------------:|-------------------------------:|-----------------------------------:|-------------------------:|-----------------------------:|
| poson_2026          |  1536 |          4.69 |              4.69 |                      6.1  |                          6.1  |                           6.49 |                               6.49 |                     4.7  |                         4.7  |
| rooftop_off_2026_04 | 15360 |          4.57 |              4.57 |                      4.72 |                          4.72 |                           6.36 |                               6.36 |                     4.23 |                         4.23 |
| rooftop_off_2026_08 |  6144 |          3.46 |              3.46 |                      4.89 |                          4.89 |                           4.25 |                               4.25 |                     3.43 |                         3.43 |
| vesak_2026          |  3072 |          3.89 |              3.89 |                      4.31 |                          4.31 |                           5.2  |                               5.2  |                     4.01 |                         4.01 |

## Calibration

Conformal (CQR, each tail separately), per local hour (intraday: per hour and lead band; demand: workdays and rest days apart), recalibrated every issue day on the last 60 days of out-of-sample errors. With adaptive conformal (step 0.1) the tail levels actually used move with recent misses, except misses on curtailment days; `aci_tail_lo/hi` is their mean (nominal 0.1 each).

`calib_cal` = P10-P90 coverage % on the calibration window at the nominal levels (acceptance: 80 +/- 3), mean and min/max over all updates. `calib_raw` = before calibration. **Test coverage** (the honest number) is `cover80_pct` of the `+cal` rows in the tables above. Intraday persistence can stay above 80 %: its errors are one-sided at long leads, and a range must contain its own P50.

| target   | mode      | model                                   |   updates |   n_calib_mean |   calib_raw |   calib_cal |   calib_cal_min |   calib_cal_max |   aci_tail_lo |   aci_tail_hi |
|:---------|:----------|:----------------------------------------|----------:|---------------:|------------:|------------:|----------------:|----------------:|--------------:|--------------:|
| solar    | day_ahead | chronos2                                |       239 |        2388.75 |      81.957 |      81.34  |          80.984 |          82.002 |         0.084 |         0.093 |
| solar    | day_ahead | chronos2-no_calendar                    |       239 |        2388.75 |      81.099 |      81.346 |          80.984 |          82.002 |         0.088 |         0.091 |
| solar    | day_ahead | chronos2-no_weather                     |       239 |        2388.75 |      85.39  |      81.339 |          80.891 |          82.002 |         0.083 |         0.092 |
| solar    | intraday  | nn_quantile                             |       240 |       38231.3  |      83.208 |      80.586 |          80.275 |          81.06  |         0.093 |         0.093 |
| solar    | intraday  | nn_quantile-no_calendar                 |       240 |       38231.3  |      83.04  |      80.619 |          80.223 |          81.11  |         0.094 |         0.094 |
| solar    | intraday  | nn_quantile-no_weather                  |       240 |       38231.3  |      83.68  |      80.491 |          80.233 |          80.674 |         0.089 |         0.106 |
| demand   | day_ahead | nn_quantile (rest day)                  |        79 |        1820.66 |      80.242 |      83.78  |          82.5   |          85.714 |         0.106 |         0.103 |
| demand   | day_ahead | nn_quantile (workday)                   |       160 |        3754.5  |      76.577 |      81.796 |          81.25  |          82.432 |         0.103 |         0.091 |
| demand   | day_ahead | nn_quantile-no_calendar (rest day)      |        79 |        1820.66 |      72.545 |      86.758 |          84.583 |          88.432 |         0.095 |         0.14  |
| demand   | day_ahead | nn_quantile-no_calendar (workday)       |       160 |        3754.5  |      77.944 |      82.519 |          81.302 |          84.157 |         0.111 |         0.086 |
| demand   | day_ahead | nn_quantile-no_weather (rest day)       |        79 |        1820.66 |      81.587 |      83.777 |          82.5   |          85.789 |         0.093 |         0.106 |
| demand   | day_ahead | nn_quantile-no_weather (workday)        |       160 |        3754.5  |      78.159 |      81.81  |          81.25  |          82.573 |         0.097 |         0.093 |
| demand   | intraday  | nn_quantile (rest day)                  |       118 |       29079.9  |      80.719 |      80.747 |          80.469 |          81.124 |         0.101 |         0.098 |
| demand   | intraday  | nn_quantile (workday)                   |       199 |       60241    |      78.801 |      80.323 |          80.234 |          80.428 |         0.095 |         0.095 |
| demand   | intraday  | nn_quantile-no_calendar (rest day)      |       118 |       29079.9  |      76.606 |      80.729 |          80.469 |          81.031 |         0.1   |         0.097 |
| demand   | intraday  | nn_quantile-no_calendar (workday)       |       199 |       60241    |      78.496 |      80.321 |          80.234 |          80.428 |         0.098 |         0.094 |
| demand   | intraday  | nn_quantile-no_calendar_base (rest day) |       118 |       29079.9  |      77.538 |      82.347 |          81.507 |          83.18  |         0.102 |         0.118 |
| demand   | intraday  | nn_quantile-no_calendar_base (workday)  |       199 |       60241    |      80.887 |      80.607 |          80.308 |          80.959 |         0.097 |         0.098 |
| demand   | intraday  | nn_quantile-no_weather (rest day)       |       118 |       29079.9  |      81.205 |      80.751 |          80.469 |          81.162 |         0.093 |         0.1   |
| demand   | intraday  | nn_quantile-no_weather (workday)        |       199 |       60241    |      78.884 |      80.325 |          80.234 |          80.472 |         0.094 |         0.097 |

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

