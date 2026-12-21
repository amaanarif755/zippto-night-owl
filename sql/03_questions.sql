-- Zippto Night Owl — M3: Official SQL Queries for the 12 Business Questions
-- Each query is tagged with `-- @Q<N>` so src/run_m2_m3.py executes the EXACT SQL
-- shown in the report answer table (single source of truth).

-- @Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_16w
FROM clean_orders;

-- @Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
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
ORDER BY net_gmv DESC;

-- @Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM clean_orders
WHERE is_since_launch;

-- @Q4: Average order value (gross GMV) of night and day orders since launch.
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    ROUND(AVG(gmv), 2) AS aov_gross_gmv
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END;

-- @Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
SELECT
    hour_band,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END;

-- @Q6: Contribution margin per order for night and day orders since launch (primary + 2 refund sensitivities).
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
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END;

-- @Q7: Which city has the most negative contribution margin per night order?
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
ORDER BY cm_after_store_primary ASC;

-- @Q8: Night repeat rate: of customers with >=1 delivered night order since launch, what % placed >=2?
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
FROM per_cust;

-- @Q9: Refund rate (refunded GMV as % of gross GMV) for night and day orders since launch.
SELECT
    hour_band,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM clean_orders
WHERE is_since_launch
GROUP BY hour_band
ORDER BY CASE WHEN hour_band = 'night' THEN 0 ELSE 1 END;

-- @Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicates_removed_total,
    SUM(CASE WHEN is_test THEN 1 ELSE 0 END) - COUNT(DISTINCT CASE WHEN is_test THEN order_id END) AS test_duplicates,
    (COUNT(*) - COUNT(DISTINCT order_id))
        - (SUM(CASE WHEN is_test THEN 1 ELSE 0 END) - COUNT(DISTINCT CASE WHEN is_test THEN order_id END)) AS non_test_duplicates
FROM stg_orders_standardized;

-- @Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_utc_rows
FROM stg_orders_standardized
WHERE is_utc_raw;

-- @Q12: Experiment — delivered night orders per assigned user (incl. 0-order users) and % lift.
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
ORDER BY CASE WHEN experiment_group = 'free_delivery' THEN 0 ELSE 1 END;
