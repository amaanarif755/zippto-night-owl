-- Zippto Night Owl — M4: Experiment Readout Base Tables (Single Source of Truth)
-- Reuses clean tables from sql/01_clean.sql and fact_order_economics from sql/02_unit_economics.sql.
-- Denominator for ALL primary ITT metrics = all 42,000 assigned users in dim_experiment (incl. 0-order users).

-- ---------------------------------------------------------------------------
-- 1. Pre-launch user-level table (weeks 1-8: 2026-08-03 to 2026-09-27)
--    Used for randomisation / baseline balance checks.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE exp_user_pre AS
WITH pre_agg AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv,
        SUM(cm_before_store_primary) AS pre_cm,
        SUM(discount) AS pre_discount,
        SUM(delivery_fee) AS pre_delivery_fee
    FROM fact_order_economics
    WHERE NOT is_since_launch
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    e.assigned_at,
    c.city,
    c.signup_date,
    DATEDIFF('day', (SELECT MIN(signup_date) FROM dim_customers), c.signup_date) AS signup_days_from_min,
    COALESCE(p.pre_orders, 0) AS pre_orders,
    CASE WHEN COALESCE(p.pre_orders, 0) > 0 THEN 1 ELSE 0 END AS pre_any_order,
    COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(p.pre_cm, 0.0) AS pre_cm,
    COALESCE(p.pre_discount, 0.0) AS pre_discount,
    COALESCE(p.pre_delivery_fee, 0.0) AS pre_delivery_fee
FROM dim_experiment e
JOIN dim_customers c
    ON e.customer_id = c.customer_id
LEFT JOIN pre_agg p
    ON e.customer_id = p.customer_id;

-- ---------------------------------------------------------------------------
-- 2. Post-launch user-level ITT table (weeks 9-16: 2026-09-28 to 2026-11-22)
--    Contribution metrics are BEFORE store cost (and primary is BEFORE refunds).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE exp_user_post AS
WITH post_agg AS (
    SELECT
        customer_id,
        SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN is_night THEN gmv ELSE 0.0 END) AS night_gmv,
        SUM(CASE WHEN NOT is_night THEN gmv ELSE 0.0 END) AS day_gmv,
        SUM(gmv) AS total_gmv,
        SUM(CASE WHEN is_night THEN refund_gmv ELSE 0.0 END) AS night_refund_gmv,
        SUM(refund_gmv) AS total_refund_gmv,
        SUM(CASE WHEN is_night THEN discount ELSE 0.0 END) AS night_discount,
        SUM(CASE WHEN is_night THEN delivery_fee ELSE 0.0 END) AS night_delivery_fee,
        SUM(CASE WHEN is_night AND promo_code = 'NIGHT15' THEN 1 ELSE 0 END) AS night_promo_orders,
        -- Contribution BEFORE store cost and refunds (primary requested for M4)
        SUM(CASE WHEN is_night THEN cm_before_store_primary ELSE 0.0 END) AS night_cm_primary,
        SUM(CASE WHEN NOT is_night THEN cm_before_store_primary ELSE 0.0 END) AS day_cm_primary,
        SUM(cm_before_store_primary) AS total_cm_primary,
        -- Refund-adjusted sensitivities BEFORE store cost
        SUM(CASE WHEN is_night THEN cm_before_store_ref22 ELSE 0.0 END) AS night_cm_ref22,
        SUM(cm_before_store_ref22) AS total_cm_ref22,
        SUM(CASE WHEN is_night THEN cm_before_store_ref100 ELSE 0.0 END) AS night_cm_ref100,
        SUM(cm_before_store_ref100) AS total_cm_ref100,
        MIN(CASE WHEN is_night THEN week_num ELSE NULL END) AS first_night_week
    FROM fact_order_economics
    WHERE is_since_launch
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    c.city,
    COALESCE(p.night_orders, 0) AS night_orders,
    COALESCE(p.day_orders, 0) AS day_orders,
    COALESCE(p.total_orders, 0) AS total_orders,
    CASE WHEN COALESCE(p.night_orders, 0) > 0 THEN 1 ELSE 0 END AS night_converted,
    CASE WHEN COALESCE(p.day_orders, 0) > 0 THEN 1 ELSE 0 END AS day_converted,
    CASE WHEN COALESCE(p.total_orders, 0) > 0 THEN 1 ELSE 0 END AS any_converted,
    COALESCE(p.night_gmv, 0.0) AS night_gmv,
    COALESCE(p.day_gmv, 0.0) AS day_gmv,
    COALESCE(p.total_gmv, 0.0) AS total_gmv,
    COALESCE(p.night_refund_gmv, 0.0) AS night_refund_gmv,
    COALESCE(p.total_refund_gmv, 0.0) AS total_refund_gmv,
    COALESCE(p.night_discount, 0.0) AS night_discount,
    COALESCE(p.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(p.night_promo_orders, 0) AS night_promo_orders,
    COALESCE(p.night_cm_primary, 0.0) AS night_cm_primary,
    COALESCE(p.day_cm_primary, 0.0) AS day_cm_primary,
    COALESCE(p.total_cm_primary, 0.0) AS total_cm_primary,
    COALESCE(p.night_cm_ref22, 0.0) AS night_cm_ref22,
    COALESCE(p.total_cm_ref22, 0.0) AS total_cm_ref22,
    COALESCE(p.night_cm_ref100, 0.0) AS night_cm_ref100,
    COALESCE(p.total_cm_ref100, 0.0) AS total_cm_ref100,
    p.first_night_week
FROM dim_experiment e
JOIN dim_customers c
    ON e.customer_id = c.customer_id
LEFT JOIN post_agg p
    ON e.customer_id = p.customer_id;

-- ---------------------------------------------------------------------------
-- 3. Post-launch weekly user panel (42,000 users x 8 weeks = 336,000 rows)
--    Used for novelty decay check with user-level bootstrap CIs.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE exp_user_week AS
WITH weeks AS (
    SELECT UNNEST(range(9, 17)) AS week_num
),
wk_agg AS (
    SELECT
        customer_id,
        week_num,
        SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
        SUM(CASE WHEN is_night THEN cm_before_store_primary ELSE 0.0 END) AS night_cm_primary,
        SUM(cm_before_store_primary) AS total_cm_primary
    FROM fact_order_economics
    WHERE is_since_launch
    GROUP BY customer_id, week_num
),
first_wk AS (
    SELECT
        customer_id,
        MIN(week_num) AS first_night_week
    FROM fact_order_economics
    WHERE is_since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    c.city,
    w.week_num,
    w.week_num - 8 AS post_week_num,
    COALESCE(a.night_orders, 0) AS night_orders,
    COALESCE(a.day_orders, 0) AS day_orders,
    CASE WHEN COALESCE(a.night_orders, 0) > 0 THEN 1 ELSE 0 END AS night_converted,
    CASE WHEN f.first_night_week = w.week_num THEN 1 ELSE 0 END AS new_night_user,
    CASE WHEN COALESCE(a.night_orders, 0) > 0 AND f.first_night_week < w.week_num THEN 1 ELSE 0 END AS repeat_night_user,
    COALESCE(a.night_cm_primary, 0.0) AS night_cm_primary,
    COALESCE(a.total_cm_primary, 0.0) AS total_cm_primary
FROM dim_experiment e
JOIN dim_customers c
    ON e.customer_id = c.customer_id
CROSS JOIN weeks w
LEFT JOIN wk_agg a
    ON e.customer_id = a.customer_id
   AND w.week_num = a.week_num
LEFT JOIN first_wk f
    ON e.customer_id = f.customer_id;

-- ---------------------------------------------------------------------------
-- 4. Order-level diagnostics for SLA / promised_minutes / promo / refunds
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE exp_sla_summary AS
SELECT
    hour_band,
    experiment_group,
    COUNT(*) AS orders,
    MIN(promised_minutes) AS min_promised_min,
    MAX(promised_minutes) AS max_promised_min,
    AVG(promised_minutes) AS avg_promised_min,
    AVG(delivered_minutes) AS avg_delivered_min,
    100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
    100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct,
    100.0 * AVG(CASE WHEN promo_code = 'NIGHT15' THEN 1.0 ELSE 0.0 END) AS night15_pct,
    AVG(delivery_fee) AS avg_delivery_fee
FROM fact_order_economics
WHERE is_since_launch
GROUP BY hour_band, experiment_group
ORDER BY hour_band, experiment_group;
