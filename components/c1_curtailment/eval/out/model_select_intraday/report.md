# C1 intraday forecaster settings, 2025-10-01 to 2026-03-31

Pre-test window only. `gap` = mean distance of P10-P90 coverage from 80 points; `worst_month_gap` = largest monthly distance.

## By adaptive step (mean over models, targets, modes)

|   aci_gamma |   gap |   worst_month_gap |   width80_pct |   crps_pct |
|------------:|------:|------------------:|--------------:|-----------:|
|         0.1 | 0.417 |             4.185 |        10.198 |      2.273 |

## Detail

| target   | mode     | model                 |   aci_gamma |   cover80_pct |   worst_month_gap |   width80_pct |   nMAE_pct |   crps_pct |
|:---------|:---------|:----------------------|------------:|--------------:|------------------:|--------------:|-----------:|-----------:|
| demand   | intraday | gbm_base+cal          |         0.1 |        79.605 |             3.097 |         9.429 |      2.878 |      2.125 |
| demand   | intraday | gbm_direct+cal        |         0.1 |        79.054 |             4.572 |        10.747 |      3.166 |      2.364 |
| demand   | intraday | nn_base+cal           |         0.1 |        80.018 |             2.946 |         8.892 |      2.732 |      1.978 |
| demand   | intraday | nn_direct+cal         |         0.1 |        79.675 |             4.041 |         9.419 |      2.93  |      2.127 |
| demand   | intraday | smart_persistence+cal |         0.1 |        79.787 |             6.02  |        11.803 |      3.561 |      2.7   |
| solar    | intraday | gbm_base+cal          |         0.1 |        80.426 |             3.315 |        10.15  |      3.243 |      2.25  |
| solar    | intraday | gbm_direct+cal        |         0.1 |        80.473 |             3.861 |        10.556 |      3.122 |      2.228 |
| solar    | intraday | nn_base+cal           |         0.1 |        80.197 |             4.462 |         9.794 |      3.176 |      2.209 |
| solar    | intraday | nn_direct+cal         |         0.1 |        80.461 |             3.673 |         9.692 |      2.983 |      2.109 |
| solar    | intraday | smart_persistence+cal |         0.1 |        80.715 |             5.862 |        11.496 |      3.783 |      2.64  |
