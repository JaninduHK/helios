# C1 forecaster settings, 2025-10-01 to 2026-03-31

Pre-test window only. `gap` = mean distance of P10-P90 coverage from 80 points; `worst_month_gap` = largest monthly distance.

## By adaptive step (mean over models, targets, modes)

|   aci_gamma |   gap |   worst_month_gap |   width80_pct |   crps_pct |
|------------:|------:|------------------:|--------------:|-----------:|
|         0.1 | 0.359 |             4.906 |        14.972 |      3.265 |

## Detail

| target   | mode      | model                  |   aci_gamma |   cover80_pct |   worst_month_gap |   width80_pct |   nMAE_pct |   crps_pct |
|:---------|:----------|:-----------------------|------------:|--------------:|------------------:|--------------:|-----------:|-----------:|
| demand   | day_ahead | chronos2_14d+cal       |         0.1 |        79.972 |             3.958 |        15.614 |      4.855 |      3.439 |
| demand   | day_ahead | chronos2_42d+cal       |         0.1 |        79.662 |             5.799 |        13.95  |      4.17  |      3.083 |
| demand   | day_ahead | chronos2_80d+cal       |         0.1 |        79.5   |             4.757 |        14.031 |      4.24  |      3.13  |
| demand   | day_ahead | gbm_base+cal           |         0.1 |        79.995 |             4.16  |        17.031 |      4.462 |      3.555 |
| demand   | day_ahead | gbm_direct+cal         |         0.1 |        79.869 |             4.16  |        14.692 |      4.063 |      3.141 |
| demand   | day_ahead | gbm_histbase+cal       |         0.1 |        80.381 |             5.047 |        15.209 |      4.255 |      3.257 |
| demand   | day_ahead | gbm_histbase_1y+cal    |         0.1 |        80.197 |             7.937 |        17.147 |      4.639 |      3.554 |
| demand   | day_ahead | gbm_histbase_small+cal |         0.1 |        80.116 |             4.653 |        15.896 |      4.391 |      3.368 |
| demand   | day_ahead | hist_avg+cal           |         0.1 |        80.588 |             8.757 |        20.179 |      7.889 |      5.023 |
| demand   | day_ahead | nn_direct_small+cal    |         0.1 |        80.323 |             5.833 |        14.001 |      4.182 |      3.068 |
| demand   | day_ahead | nn_histbase+cal        |         0.1 |        80.145 |             6.597 |        14.215 |      3.997 |      3.055 |
| demand   | day_ahead | nn_histbase_1y+cal     |         0.1 |        80.559 |             3.542 |        14.388 |      4.148 |      3.131 |
| demand   | day_ahead | nn_histbase_small+cal  |         0.1 |        80.651 |             4.757 |        13.804 |      3.974 |      2.989 |
| demand   | day_ahead | smart_persistence+cal  |         0.1 |        79.656 |             6.19  |        21.784 |      5.567 |      4.544 |
| solar    | day_ahead | chronos2_14d+cal       |         0.1 |        80.01  |             2.143 |        13.766 |      3.816 |      2.862 |
| solar    | day_ahead | chronos2_42d+cal       |         0.1 |        79.79  |             2.826 |        13.149 |      3.686 |      2.774 |
| solar    | day_ahead | chronos2_80d+cal       |         0.1 |        79.777 |             2.748 |        13.214 |      3.694 |      2.776 |
| solar    | day_ahead | gbm_base+cal           |         0.1 |        80.646 |             6.418 |        14.021 |      4.431 |      3.05  |
| solar    | day_ahead | gbm_base_1y+cal        |         0.1 |        80.957 |             5.976 |        13.941 |      4.412 |      3.022 |
| solar    | day_ahead | gbm_base_small+cal     |         0.1 |        80.568 |             5.228 |        13.986 |      4.451 |      3.038 |
| solar    | day_ahead | gbm_direct+cal         |         0.1 |        80.387 |             6.815 |        14.058 |      4.177 |      2.956 |
| solar    | day_ahead | nn_base+cal            |         0.1 |        80.296 |             4.591 |        14.008 |      4.483 |      3.09  |
| solar    | day_ahead | nn_base_1y+cal         |         0.1 |        80.905 |             4.909 |        13.622 |      4.467 |      3.027 |
| solar    | day_ahead | nn_base_small+cal      |         0.1 |        80.192 |             1.89  |        13.396 |      4.486 |      3.034 |
| solar    | day_ahead | nn_direct_small+cal    |         0.1 |        80.335 |             2.47  |        13.522 |      4.294 |      2.996 |
| solar    | day_ahead | nwp_physical+cal       |         0.1 |        80.503 |             3.002 |        13.846 |      4.951 |      3.238 |
| solar    | day_ahead | smart_persistence+cal  |         0.1 |        79.842 |             7.292 |        17.764 |      5.353 |      3.962 |
