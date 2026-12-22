# Zippto Night Owl — Full Analysis Report

- **Repository:** https://github.com/amaanarif755/zippto-night-owl
- **Live Dashboard:** https://zippto-night-owl-amaan.streamlit.app/ *(if asleep, click "Yes, get this app back up!")*
- **1-Page CFO Memo:** See [cfo_memo.md](cfo_memo.md) (and Page 1 of `zippto_night_owl_report.pdf`).

## 1. Executive Decision
End free night delivery and restore the ₹25 night fee in all 4 cities now. Keep Bengaluru and Mumbai at 4 night stores. After a 2-week fee-only baseline, trial 2 night stores in Gurugram and Hyderabad for 6 weeks. Close night delivery in a city if its night margin after store cost is negative over the trial, or if on-time % falls more than 10 points vs baseline. Compare order trends against Bengaluru and Mumbai. All fee-restored numbers are **projections**, not results; store consolidation is untested; and under full (100%) refund write-off the trial is **not** expected to break even.

## 2. Data Quality & Cleaning Log (M1)
|   step | name                                             |   rows_before |   rows_affected |   rows_after | notes                                                                                                                                                                                      |
|-------:|:-------------------------------------------------|--------------:|----------------:|-------------:|:-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
|      0 | Raw orders loaded                                |        340249 |               0 |       340249 | Immutable source data/raw/orders.csv                                                                                                                                                       |
|      1 | Standardize UTC->IST timestamps & city names     |        340249 |          102224 |       340249 | 102,224 raw legacy_pos rows converted UTC->IST (+5:30); 13 raw city spellings -> 4 canonical (0 unknown). After dedup: 17,377 night/day flips, 199 launch-boundary flips.                  |
|      2 | Deduplicate on exact order_id                    |        340249 |           -3702 |       336547 | Removed 3,702 extra duplicate rows (3,685 non-test + 17 test). App rows preferred over legacy_pos (identical post-normalization).                                                          |
|      3 | Remove test orders (is_test = TRUE)              |        336547 |            -900 |       335647 | Removed 900 unique test orders (917 raw rows; all C_TEST_QA, gmv=1.0).                                                                                                                     |
|      4 | Separate & link refund rows (-R -> parent order) |        335647 |          -10005 |       325642 | 10,005 unique refunds (10,128 raw) joined onto DELIVERED parent orders; attributed to parent timestamp (prevented 4,303 night/day and 33 launch misattributions; 36 logged on 2026-11-23). |
|      5 | Separate cancelled orders (keep delivered only)  |        325642 |           -8661 |       316981 | 8,661 unique cancelled orders (8,793 raw) saved to cancelled_orders.parquet. Clean delivered orders = 316,981 (143,255 pre-day, 0 pre-night, 144,383 post-day, 29,343 post-night).         |

- UTC raw rows: `102,224` | Night/day flips: `17,377` deduped all (`17,335` non-test; `17,710` raw) | Launch flips: `199` deduped all (`201` raw).
- Store-night spine: `896` rows (`2026-09-28` to `2026-11-22`; `0` zero-order). Excluded `2026-11-23` (36 late refund logs).

## 3. Unit Economics (M2)
| hour_band   |   orders |   store_nights |   store_cost_total |   aov_gross |   avg_net_revenue |   avg_rider_cost |   avg_packaging_cost |   avg_store_cost |   cm_before_store_primary |   cm_after_store_primary |   cm_after_store_ref22 |   cm_after_store_ref100 |
|:------------|---------:|---------------:|-------------------:|------------:|------------------:|-----------------:|---------------------:|-----------------:|--------------------------:|-------------------------:|-----------------------:|------------------------:|
| night       |    29343 |            896 |         2.0608e+06 |      475.08 |            113.71 |            58    |                    7 |            70.23 |                     48.71 |                   -21.52 |                 -24.36 |                  -34.44 |
| day         |   144383 |              0 |         0          |      575.3  |            138.99 |            34.81 |                    7 |             0    |                     97.17 |                    97.17 |                  94.88 |                   86.76 |

### City × Hour Band
| city      | hour_band   |   orders |   aov_gross |   cm_before_store_primary |   cm_after_store_primary |   cm_after_store_ref22 |   cm_after_store_ref100 |   actual_orders_per_store_night |   breakeven_orders_primary |   breakeven_orders_ref22 |   breakeven_orders_ref100 |
|:----------|:------------|---------:|------------:|--------------------------:|-------------------------:|-----------------------:|------------------------:|--------------------------------:|---------------------------:|-------------------------:|--------------------------:|
| Bengaluru | night       |    10070 |      477.32 |                     49.39 |                    -1.77 |                  -4.69 |                  -15.06 |                           44.96 |                      46.57 |                    49.49 |                     63.7  |
| Gurugram  | night       |     5239 |      471.39 |                     47.68 |                   -50.65 |                 -53.49 |                  -63.53 |                           23.39 |                      48.23 |                    51.28 |                     66.08 |
| Hyderabad | night       |     5061 |      478.21 |                     49.65 |                   -52.14 |                 -54.67 |                  -63.64 |                           22.59 |                      46.32 |                    48.81 |                     60.28 |
| Mumbai    | night       |     8973 |      472.94 |                     48.01 |                    -9.41 |                 -12.34 |                  -22.73 |                           40.06 |                      47.91 |                    51.02 |                     66.31 |
| Bengaluru | day         |    48679 |      574.42 |                     96.98 |                    96.98 |                  94.67 |                   86.48 |                          nan    |                     nan    |                   nan    |                    nan    |
| Gurugram  | day         |    25770 |      577.5  |                     97.63 |                    97.63 |                  95.35 |                   87.27 |                          nan    |                     nan    |                   nan    |                    nan    |
| Hyderabad | day         |    25581 |      575.15 |                     97.14 |                    97.14 |                  94.91 |                   87.01 |                          nan    |                     nan    |                   nan    |                    nan    |
| Mumbai    | day         |    44353 |      575.08 |                     97.14 |                    97.14 |                  94.83 |                   86.62 |                          nan    |                     nan    |                   nan    |                    nan    |

### Phased Plan Projections (4 BLR / 4 MUM / 2 GUR / 2 HYD — NO Mumbai Store Cut)
| city      |   plan_stores |   today_orders |   proj_orders |   today_post_p |      fb4_p |   plan_p |   plan_r22 |   plan_r100 |   ret_2st_p |   ret_2st_r22 |   ret_2st_r100 |
|:----------|--------------:|---------------:|--------------:|---------------:|-----------:|---------:|-----------:|------------:|------------:|--------------:|---------------:|
| Bengaluru |             4 |          10070 |       9552.38 |       -17815.7 |   75430.2  | 75430.2  |    46640.4 |   -55432.5  |       43.61 |         45.85 |          56.03 |
| Mumbai    |             4 |           8973 |       8220.49 |       -84421.6 |   -6085.75 | -6085.75 |   -30530.2 |  -117197    |       50.6  |         53.15 |          64.72 |
| Hyderabad |             2 |           5061 |       4809.42 |      -263896   | -210871    | 46728.9  |    36252.8 |     -889.78 |       84.65 |         87.66 |         100.35 |
| Gurugram  |             2 |           5239 |       4726.67 |      -265380   | -226502    | 31097.7  |    16815.7 |   -33820.6  |       89.23 |         93.87 |         115.11 |

## 4. The 12 Business Questions (M3)
### Q1: How many delivered orders are there after cleaning (all 16 weeks)?
|   delivered_orders_16w |
|-----------------------:|
|                 316981 |

```sql
SELECT COUNT(*) AS delivered_orders_16w
FROM clean_orders
```

### Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
|   city_rank | city      |   delivered_orders |   gross_gmv |   refund_gmv |     net_gmv |
|------------:|:----------|-------------------:|------------:|-------------:|------------:|
|           1 | Bengaluru |              58749 | 3.27689e+07 |       645157 | 3.21238e+07 |
|           2 | Mumbai    |              53326 | 2.97502e+07 |       586163 | 2.9164e+07  |
|           3 | Gurugram  |              31009 | 1.73517e+07 |       334294 | 1.70174e+07 |
|           4 | Hyderabad |              30642 | 1.7133e+07  |       317167 | 1.68159e+07 |

```sql
SELECT
    RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv
FROM clean_orders
WHERE is_since_launch
GROUP BY city
ORDER BY net_gmv DESC
```

### Q3: Share of orders since launch that are night orders (%).
|   night_orders |   total_orders_since_launch |   night_order_share_pct |
|---------------:|----------------------------:|------------------------:|
|          29343 |                      173726 |                 16.8904 |

```sql
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM clean_orders
WHERE is_since_launch
```

### Q4: Average order value (gross GMV) of night and day orders since launch.
| hour_band   |   delivered_orders |   aov_gross_gmv |
|:------------|-------------------:|----------------:|
| night       |              29343 |          475.08 |
| day         |             144383 |          575.3  |

```sql
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS aov_gross_gmv
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END
```

### Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
| hour_band   |   delivered_orders |   on_time_orders |   on_time_pct |
|:------------|-------------------:|-----------------:|--------------:|
| night       |              29343 |            23566 |         80.31 |
| day         |             144383 |            96136 |         66.58 |

```sql
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END
```

### Q6: Contribution margin per order for night and day orders since launch (primary + 2 refund sensitivities).
| hour_band   |   orders |   store_nights |   store_cost_total |   cm_before_store_primary |   cm_after_store_primary |   cm_after_store_ref22 |   cm_after_store_ref100 |
|:------------|---------:|---------------:|-------------------:|--------------------------:|-------------------------:|-----------------------:|------------------------:|
| night       |    29343 |            896 |         2.0608e+06 |                     48.71 |                   -21.52 |                 -24.36 |                  -34.44 |
| day         |   144383 |              0 |         0          |                     97.17 |                    97.17 |                  94.88 |                   86.76 |

```sql
SELECT
    hour_band,
    orders,
    store_nights,
    ROUND(store_cost_total, 2) AS store_cost_total,
    ROUND(cm_before_store_primary, 2) AS cm_before_store_primary,
    ROUND(cm_after_store_primary, 2) AS cm_after_store_primary,
    ROUND(cm_after_store_ref22, 2) AS cm_after_store_ref22,
    ROUND(cm_after_store_ref100, 2) AS cm_after_store_ref100
FROM m2_by_hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END
```

### Q7: Which city has the most negative contribution margin per night order?
| city      |   orders |   store_nights |   cm_before_store_primary |   cm_after_store_primary |   cm_after_store_ref22 |   cm_after_store_ref100 |
|:----------|---------:|---------------:|--------------------------:|-------------------------:|-----------------------:|------------------------:|
| Hyderabad |     5061 |            224 |                     49.65 |                   -52.14 |                 -54.67 |                  -63.64 |
| Gurugram  |     5239 |            224 |                     47.68 |                   -50.65 |                 -53.49 |                  -63.53 |
| Mumbai    |     8973 |            224 |                     48.01 |                    -9.41 |                 -12.34 |                  -22.73 |
| Bengaluru |    10070 |            224 |                     49.39 |                    -1.77 |                  -4.69 |                  -15.06 |

```sql
SELECT
    city,
    orders,
    store_nights,
    ROUND(cm_before_store_primary, 2) AS cm_before_store_primary,
    ROUND(cm_after_store_primary, 2) AS cm_after_store_primary,
    ROUND(cm_after_store_ref22, 2) AS cm_after_store_ref22,
    ROUND(cm_after_store_ref100, 2) AS cm_after_store_ref100
FROM m2_by_city_hour_band
WHERE hour_band = 'night'
ORDER BY cm_after_store_primary ASC
```

### Q8: Night repeat rate: of customers with >=1 delivered night order since launch, what % placed >=2?
|   night_customers |   repeat_night_customers |   night_repeat_rate_pct |
|------------------:|-------------------------:|------------------------:|
|              8968 |                     7687 |                   85.72 |

```sql
WITH per_cust AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM clean_orders
    WHERE is_since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM per_cust
```

### Q9: Refund rate (refunded GMV as % of gross GMV) for night and day orders since launch.
| hour_band   |   gross_gmv |       refund_gmv |   refund_rate_pct |
|:------------|------------:|-----------------:|------------------:|
| night       | 1.39402e+07 | 378998           |              2.72 |
| day         | 8.30637e+07 |      1.50378e+06 |              1.81 |

```sql
SELECT
    hour_band,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END
```

### Q10: How many duplicate order rows did you remove?
|   duplicates_removed_total |   test_duplicates |   non_test_duplicates |
|---------------------------:|------------------:|----------------------:|
|                       3702 |                17 |                  3685 |

```sql
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicates_removed_total,
    SUM(CASE WHEN is_test THEN 1 ELSE 0 END) - COUNT(DISTINCT CASE WHEN is_test THEN order_id END) AS test_duplicates,
    (COUNT(*) - COUNT(DISTINCT order_id))
        - (SUM(CASE WHEN is_test THEN 1 ELSE 0 END) - COUNT(DISTINCT CASE WHEN is_test THEN order_id END)) AS non_test_duplicates
FROM stg_orders_standardized
```

### Q11: How many raw rows have timestamps stamped in UTC?
|   raw_utc_rows |
|---------------:|
|         102224 |

```sql
SELECT
    COUNT(*) AS raw_utc_rows
FROM stg_orders_standardized
WHERE is_utc_raw
```

### Q12: Experiment — delivered night orders per assigned user (incl. 0-order users) and % lift.
| experiment_group   |   assigned_users |   delivered_night_orders |   night_orders_per_user |   pct_lift_vs_control |
|:-------------------|-----------------:|-------------------------:|------------------------:|----------------------:|
| free_delivery      |            21098 |                    15754 |                0.746706 |                 14.85 |
| control            |            20902 |                    13589 |                0.650129 |                 14.85 |

```sql
WITH grp_users AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
grp_orders AS (
    SELECT
        experiment_group,
        COUNT(*) AS delivered_night_orders
    FROM clean_orders
    WHERE is_since_launch AND is_night
    GROUP BY experiment_group
),
rates AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        COALESCE(o.delivered_night_orders, 0) AS delivered_night_orders,
        COALESCE(o.delivered_night_orders, 0) * 1.0 / u.assigned_users AS night_orders_per_user
    FROM grp_users u
    LEFT JOIN grp_orders o
        ON u.experiment_group = o.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    delivered_night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
            - 1.0
        ),
        2
    ) AS pct_lift_vs_control
FROM rates
ORDER BY CASE WHEN experiment_group = 'free_delivery' THEN 0 ELSE 1 END
```

## 5. Experiment Readout (M4)
- SRM: chi2=0.9147, p=0.3389 | City mix: chi2=2.4062, p=0.4925
| label                                           |   control_mean |   treat_mean |     diff |   ci_low |   ci_high |   lift_pct |   p_value |   p_bootstrap |
|:------------------------------------------------|---------------:|-------------:|---------:|---------:|----------:|-----------:|----------:|--------------:|
| Night conversion (>=1 night order)              |         0.2118 |       0.2153 |   0.0035 |  -0.0041 |    0.0113 |     1.6675 |    0.3773 |        0.384  |
| Night orders per assigned user                  |         0.6501 |       0.7467 |   0.0966 |   0.0668 |    0.1257 |    14.855  |    0      |        0      |
| Day orders per assigned user                    |         3.4213 |       3.4539 |   0.0326 |  -0.0241 |    0.0905 |     0.9537 |    0.2752 |        0.2644 |
| Total orders per assigned user                  |         4.0714 |       4.2006 |   0.1292 |   0.0651 |    0.1968 |     3.1735 |    0.0001 |        0      |
| Night CM pre-store & pre-refund per user (INR)  |        40.2984 |      27.8211 | -12.4774 | -14.1326 |  -10.7946 |   -30.9625 |    0      |        0      |
| Day CM pre-refund per user (INR)                |       331.537  |     336.55   |   5.0124 |  -1.0005 |   11.0401 |     1.5119 |    0.1062 |        0.0968 |
| Total CM pre-store & pre-refund per user (INR)  |       371.836  |     364.371  |  -7.465  | -13.6667 |   -1.1563 |    -2.0076 |    0.0204 |        0.0212 |
| Night CM pre-store, -22% refund per user (INR)  |        38.4422 |      25.7081 | -12.7341 | -14.3399 |  -11.1139 |   -33.1254 |    0      |        0      |
| Total CM pre-store, -22% refund per user (INR)  |       362.118  |     354.365  |  -7.7527 | -13.8491 |   -1.537  |    -2.1409 |    0.014  |        0.0152 |
| Night CM pre-store, -100% refund per user (INR) |        31.8609 |      18.2165 | -13.6443 | -15.3986 |  -11.861  |   -42.8247 |    0      |        0      |
| Total CM pre-store, -100% refund per user (INR) |       327.664  |     318.892  |  -8.7727 | -14.9433 |   -2.5401 |    -2.6773 |    0.0059 |        0.0036 |
| Night delivery fee collected per user (INR)     |        16.2532 |       0      | -16.2532 | -16.758  |  -15.7652 |  -100      |    0      |        0      |
| Night discount given per user (INR)             |         7.134  |       8.0085 |   0.8745 |   0.3817 |    1.3794 |    12.2576 |    0.0006 |        0      |
| Night NIGHT15 promo orders per user             |         0.1186 |       0.1345 |   0.0158 |   0.0078 |    0.0241 |    13.3324 |    0.0001 |        0      |

### Weekly Novelty Decay
|   post_week_num | dates           |   ctrl_night_orders_pu |   treat_night_orders_pu |    diff |   lift_pct |   lift_ci_low |   lift_ci_high |   p_value |   cm_diff |
|----------------:|:----------------|-----------------------:|------------------------:|--------:|-----------:|--------------:|---------------:|----------:|----------:|
|               1 | 28 Sep - 04 Oct |                 0.0794 |                  0.1084 |  0.029  |    36.5735 |       26.869  |        47.0864 |    0      |   -0.7677 |
|               2 | 05 Oct - 11 Oct |                 0.0789 |                  0.1003 |  0.0214 |    27.1882 |       18.5733 |        36.4186 |    0      |   -1.1767 |
|               3 | 12 Oct - 18 Oct |                 0.0851 |                  0.0954 |  0.0103 |    12.0466 |        3.9448 |        20.6145 |    0.0023 |   -1.7555 |
|               4 | 19 Oct - 25 Oct |                 0.079  |                  0.0904 |  0.0114 |    14.4234 |        6.2804 |        23.2496 |    0.0004 |   -1.499  |
|               5 | 26 Oct - 01 Nov |                 0.0801 |                  0.0883 |  0.0082 |    10.1906 |        2.5019 |        18.8233 |    0.0112 |   -1.6504 |
|               6 | 02 Nov - 08 Nov |                 0.0815 |                  0.0917 |  0.0102 |    12.5093 |        4.6646 |        21.1334 |    0.0017 |   -1.6269 |
|               7 | 09 Nov - 15 Nov |                 0.0819 |                  0.088  |  0.0061 |     7.4668 |       -0.5496 |        15.6856 |    0.062  |   -1.8314 |
|               8 | 16 Nov - 22 Nov |                 0.0843 |                  0.0842 | -0      |    -0.0289 |       -7.0707 |         7.4681 |    0.994  |   -2.1698 |

### City Subgroups (EXPLORATORY)
| city      |   n_control |   n_treat |   night_orders_lift_pct |   night_orders_lift_ci_low |   night_orders_lift_ci_high |   night_orders_p_raw |   night_orders_p_holm |   total_cm_diff |   total_cm_p_holm |
|:----------|------------:|----------:|------------------------:|---------------------------:|----------------------------:|---------------------:|----------------------:|----------------:|------------------:|
| Bengaluru |        7119 |      7255 |                 10.7359 |                     3.1285 |                     18.7006 |               0.0057 |                0.0114 |          1.8756 |            0.9889 |
| Gurugram  |        3798 |      3729 |                 21.8788 |                    10.0706 |                     34.5172 |               0.0001 |                0.0004 |         -5.1514 |            0.9889 |
| Hyderabad |        3731 |      3727 |                 10.4676 |                    -0.3296 |                     22.2352 |               0.0558 |                0.0558 |        -22.9875 |            0.0101 |
| Mumbai    |        6254 |      6387 |                 18.1175 |                     9.6943 |                     27.3797 |               0      |                0.0001 |        -10.3499 |            0.2528 |

## 6. Limitations
- Night and day delivery promises differ: 100% of night orders promise 15 min (mean delivered 12.51 min, 80.3% on-time) while 100% of day orders promise 10 min (66.6% on-time). Do not compare night vs day on-time % as an apples-to-apples speed win.
- Eight weeks is short: cannot establish long-term habit formation, steady-state retention after novelty fades, or annual LTV impact.
- Shared stores and riders across treatment and control (SUTVA / interference): free-delivery demand spikes share the same 16 night-enabled stores and rider pool as control users, potentially creating spillover/congestion effects.
- City subgroup results are exploratory: lower statistical power per city and multiple comparisons across 4 cities (Holm-adjusted p-values reported alongside raw p-values).
- Experiment scope: tests INR 0 vs INR 25 night delivery fee only — NOT whether midnight-to-4 AM delivery itself should exist (fixed store cost INR 2,300/store-night and INR 58 rider cost remain under both arms).
- Post-selection AOV: AOV is measured only among users who placed an order; it can shift from compositional selection even with no within-user basket effect.
- No pre-launch night baseline: midnight-to-4 AM service launched simultaneously with the experiment on 28 Sep 2026, so pre-period balance checks rely on daytime behaviour (W1-W8).
- Unobserved externalities: no data on competitor/app substitution, new-user acquisition, or post-week-16 retention.

## 7. AI Judgment (M7)
- **Who caught what (honest attribution):** Built with **Antigravity** (SQL, pipeline, dashboard, tests, PDFs), cross-checked by a **second AI reviewer** (independent raw-file checks, wording, strategy review, fresh repo clone), and owned/approved by **Mohd Amaan Arif** (D1–D6 definitions, final phased decision, deployment, live check).
- **Shared-assumption error (`17,469` vs `17,377`):** Both Antigravity's first Python audit and the second AI reviewer reported `17,469` night/day UTC flips because both kept an arbitrary raw-first duplicate copy. Deterministic `app`-first SQL gave `17,377` deduped all (`17,335` non-test; `17,710` raw). Two checks — even two AIs — can agree and still share an unstated assumption.
- **M6 draft plan errors caught by second AI reviewer:** Removed an unrequested Mumbai 4→3 store cut (`+₹2.76L` → **`+₹1.47L`**), corrected that Gurugram/Hyderabad are already variable-margin positive before store cost *even without* the ₹25 fee, and added a 2-week fee-only baseline before cutting stores.
- **Wording & repo audit (second AI reviewer):** Revised to *"End free night delivery and restore the ₹25 fee"* and *"no measurable lift in week 8 (95% CI: -7.1% to +7.5%)"*; added README raw-data step, pinned versions, and replaced deprecated `use_container_width`.
