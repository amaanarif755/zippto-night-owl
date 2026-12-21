-- Zippto Night Owl — Single Source of Truth Cleaning Pipeline (DuckDB SQL)
-- Reads immutable raw tables from data/raw/ (never modifies them).
-- Approved definitions logged in decisions.md (D1–D6).

-- ---------------------------------------------------------------------------
-- 0. Load raw tables (read-only) with explicit raw types
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE raw_orders AS
SELECT *
FROM read_csv(
    'data/raw/orders.csv',
    header = TRUE,
    columns = {
        'order_id': 'VARCHAR',
        'customer_id': 'VARCHAR',
        'store_id': 'VARCHAR',
        'rider_id': 'VARCHAR',
        'city': 'VARCHAR',
        'created_at': 'VARCHAR',
        'source_system': 'VARCHAR',
        'status': 'VARCHAR',
        'gmv': 'DOUBLE',
        'discount': 'DOUBLE',
        'delivery_fee': 'DOUBLE',
        'promo_code': 'VARCHAR',
        'promised_minutes': 'INTEGER',
        'delivered_minutes': 'DOUBLE',
        'is_test': 'BOOLEAN'
    }
);

CREATE OR REPLACE TABLE dim_stores AS
SELECT
    store_id,
    city,
    CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM read_csv_auto('data/raw/stores.csv', header = TRUE);

CREATE OR REPLACE TABLE dim_riders AS
SELECT
    rider_id,
    city
FROM read_csv_auto('data/raw/riders.csv', header = TRUE);

CREATE OR REPLACE TABLE dim_customers AS
SELECT
    customer_id,
    city,
    CAST(signup_date AS DATE) AS signup_date
FROM read_csv_auto('data/raw/customers.csv', header = TRUE);

CREATE OR REPLACE TABLE dim_experiment AS
SELECT
    customer_id,
    experiment_group,
    CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv_auto('data/raw/experiment_assignment.csv', header = TRUE);

CREATE OR REPLACE TABLE dim_rider_cost AS
SELECT
    CAST(hour AS INTEGER) AS hour,
    CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv_auto('data/raw/cost_rider_by_hour.csv', header = TRUE);

-- ---------------------------------------------------------------------------
-- 1. Standardize timestamps (UTC -> IST +5:30) and canonical city names
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_orders_standardized AS
SELECT
    order_id,
    CASE
        WHEN status = 'REFUNDED' AND RIGHT(order_id, 2) = '-R'
            THEN LEFT(order_id, LENGTH(order_id) - 2)
        ELSE order_id
    END AS base_order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE 'UNKNOWN:' || city
    END AS city,
    created_at AS created_at_raw,
    source_system,
    (source_system = 'legacy_pos') AS is_utc_raw,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
        WHEN source_system = 'app'
            THEN strptime(created_at, '%Y-%m-%d %H:%M:%S')
        ELSE NULL
    END AS created_at_ist,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ')
        ELSE NULL
    END AS created_at_utc_raw,
    UPPER(TRIM(status)) AS status,
    gmv,
    discount,
    delivery_fee,
    NULLIF(TRIM(COALESCE(promo_code, '')), '') AS promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM raw_orders;

-- ---------------------------------------------------------------------------
-- 2. Deduplicate on exact order_id (D1: removes 3,702 extra rows; 17 test)
--    Prefer 'app' over 'legacy_pos' when both exist (identical after norm).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_orders_deduped AS
WITH ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY
                CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                created_at_ist ASC,
                city_raw ASC
        ) AS rn
    FROM stg_orders_standardized
)
SELECT * EXCLUDE (rn)
FROM ranked
WHERE rn = 1;

-- ---------------------------------------------------------------------------
-- 3. Remove test orders (is_test = TRUE; all belong to C_TEST_QA, gmv = 1.0)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_orders_no_test AS
SELECT *
FROM stg_orders_deduped
WHERE NOT is_test;

-- ---------------------------------------------------------------------------
-- 4. Split refunds and cancelled orders; link refunds to parent order (D3)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE stg_refunds AS
SELECT
    base_order_id,
    COUNT(*) AS refund_count,
    -SUM(gmv) AS refund_gmv,
    MIN(created_at_ist) AS refund_created_at_ist
FROM stg_orders_no_test
WHERE status = 'REFUNDED'
GROUP BY base_order_id;

CREATE OR REPLACE TABLE stg_orders_cancelled AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    created_at_ist,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    CAST(EXTRACT(HOUR FROM created_at_ist) AS INTEGER) AS order_hour,
    CASE WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3 THEN 'night' ELSE 'day' END AS hour_band,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_since_launch,
    source_system,
    gmv,
    discount,
    delivery_fee,
    promo_code
FROM stg_orders_no_test
WHERE status = 'CANCELLED';

-- ---------------------------------------------------------------------------
-- 5. Clean delivered orders table (single source of truth for all metrics)
--    All refunds are attributed to their parent order's IST timestamp (D3).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.city_raw,
    o.source_system,
    o.is_utc_raw,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date_ist,
    CAST(EXTRACT(HOUR FROM o.created_at_ist) AS INTEGER) AS order_hour,
    CASE
        WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3 THEN 'night'
        ELSE 'day'
    END AS hour_band,
    (EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_since_launch,
    CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) / 7.0) AS INTEGER) + 1 AS week_num,
    s.night_enabled,
    e.experiment_group,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_count, 0) AS refund_count,
    (COALESCE(r.refund_count, 0) > 0) AS has_refund,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    r.refund_created_at_ist
FROM stg_orders_no_test o
LEFT JOIN stg_refunds r
    ON o.order_id = r.base_order_id
LEFT JOIN dim_stores s
    ON o.store_id = s.store_id
LEFT JOIN dim_experiment e
    ON o.customer_id = e.customer_id
WHERE o.status = 'DELIVERED';

-- ---------------------------------------------------------------------------
-- 6. Post-launch night-enabled store-night spine (D5: 16 stores x 56 nights = 896)
--    Explicitly bounded to 2026-09-28..2026-11-22 (excludes late refund logs on 2026-11-23).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE clean_store_nights AS
WITH dates AS (
    SELECT CAST(d AS DATE) AS night_date_ist
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
spine AS (
    SELECT
        s.store_id,
        s.city,
        d.night_date_ist,
        CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', d.night_date_ist) / 7.0) AS INTEGER) + 1 AS week_num
    FROM dim_stores s
    CROSS JOIN dates d
    WHERE s.night_enabled = TRUE
),
night_agg AS (
    SELECT
        store_id,
        order_date_ist AS night_date_ist,
        COUNT(*) AS delivered_night_orders,
        SUM(gmv) AS night_gmv,
        SUM(refund_gmv) AS night_refund_gmv
    FROM clean_orders
    WHERE is_since_launch AND is_night
    GROUP BY store_id, order_date_ist
)
SELECT
    sp.store_id,
    sp.city,
    sp.night_date_ist,
    sp.week_num,
    COALESCE(na.delivered_night_orders, 0) AS delivered_night_orders,
    COALESCE(na.night_gmv, 0.0) AS night_gmv,
    COALESCE(na.night_refund_gmv, 0.0) AS night_refund_gmv
FROM spine sp
LEFT JOIN night_agg na
    ON sp.store_id = na.store_id
   AND sp.night_date_ist = na.night_date_ist;
