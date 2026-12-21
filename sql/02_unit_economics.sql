-- Zippto Night Owl — M2: Unit Economics & Contribution Margin (Single Source of Truth)
-- Reuses clean tables created by sql/01_clean.sql.
-- Cost parameters from data/raw/cost_sheet.json and data/raw/cost_rider_by_hour.csv:
--   gross_margin_on_goods = 0.22
--   packaging_cost_per_order = 7.0
--   night_store_cost_per_store_per_night_inr = 2300.0
-- Primary formula (D4):
--   Net revenue = 0.22 * (GMV - discount) + delivery_fee
--   CM = Net revenue - rider_cost - packaging_cost - allocated_night_store_cost
-- Refund sensitivities (D4):
--   (a) ref22:  CM - 0.22 * refund_gmv  (lose margin on refunded amount)
--   (b) ref100: CM - 1.00 * refund_gmv  (lose full refunded amount)

-- ---------------------------------------------------------------------------
-- 1. Order-level unit economics fact table (all 16 weeks, delivered orders)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_order_economics AS
SELECT
    o.*,
    CASE
        WHEN o.order_hour BETWEEN 0 AND 3 THEN '00-03 Night'
        WHEN o.order_hour BETWEEN 4 AND 5 THEN '04-05 Early'
        WHEN o.order_hour BETWEEN 6 AND 11 THEN '06-11 Morning'
        WHEN o.order_hour BETWEEN 12 AND 17 THEN '12-17 Afternoon'
        WHEN o.order_hour BETWEEN 18 AND 21 THEN '18-21 Evening'
        ELSE '22-23 Late Eve'
    END AS time_band,
    rc.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    0.22 * (o.gmv - o.discount) AS gross_margin_goods,
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    CASE
        WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
            THEN 2300.0 / sn.delivered_night_orders
        ELSE 0.0
    END AS allocated_night_store_cost,
    -- Variable contribution margin BEFORE night store cost
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 AS cm_before_store_primary,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 0.22 * o.refund_gmv AS cm_before_store_ref22,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 1.00 * o.refund_gmv AS cm_before_store_ref100,
    -- Full contribution margin AFTER night store cost
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_primary,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 0.22 * o.refund_gmv
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_ref22,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 1.00 * o.refund_gmv
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_ref100
FROM clean_orders o
JOIN dim_rider_cost rc
    ON o.order_hour = rc.hour
LEFT JOIN clean_store_nights sn
    ON o.store_id = sn.store_id
   AND o.order_date_ist = sn.night_date_ist;

-- ---------------------------------------------------------------------------
-- 2. M2 Summary — Since launch by hour_band (night vs day) — OVERALL
--    Night store cost comes explicitly from clean_store_nights (incl. any 0-order nights).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE m2_by_hour_band AS
WITH store_cost_total AS (
    SELECT
        'night' AS hour_band,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS night_store_cost_total
    FROM clean_store_nights
),
agg AS (
    SELECT
        hour_band,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_gmv) AS refund_gmv,
        SUM(gmv - refund_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(gross_margin_goods) AS gross_margin_goods,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(cm_before_store_primary) AS total_cm_before_store_primary,
        SUM(cm_before_store_ref22) AS total_cm_before_store_ref22,
        SUM(cm_before_store_ref100) AS total_cm_before_store_ref100
    FROM fact_order_economics
    WHERE is_since_launch
    GROUP BY hour_band
)
SELECT
    a.hour_band,
    a.orders,
    COALESCE(sc.store_nights, 0) AS store_nights,
    COALESCE(sc.night_store_cost_total, 0.0) AS store_cost_total,
    a.gross_gmv / a.orders AS aov_gross,
    a.total_discount / a.orders AS avg_discount,
    a.total_delivery_fee / a.orders AS avg_delivery_fee,
    a.gross_margin_goods / a.orders AS avg_gross_margin_goods,
    a.net_revenue / a.orders AS avg_net_revenue,
    a.total_rider_cost / a.orders AS avg_rider_cost,
    a.total_packaging_cost / a.orders AS avg_packaging_cost,
    COALESCE(sc.night_store_cost_total, 0.0) / a.orders AS avg_store_cost,
    a.refund_gmv / a.orders AS avg_refund_gmv,
    -- Before store cost (per order)
    a.total_cm_before_store_primary / a.orders AS cm_before_store_primary,
    a.total_cm_before_store_ref22 / a.orders AS cm_before_store_ref22,
    a.total_cm_before_store_ref100 / a.orders AS cm_before_store_ref100,
    -- After store cost (per order)
    (a.total_cm_before_store_primary - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_primary,
    (a.total_cm_before_store_ref22 - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_ref22,
    (a.total_cm_before_store_ref100 - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_ref100,
    -- Totals (for reconciliation tests)
    a.total_cm_before_store_primary - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_primary,
    a.total_cm_before_store_ref22 - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_ref22,
    a.total_cm_before_store_ref100 - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_ref100,
    -- Orders per store-night & break-even (night only)
    CASE WHEN a.hour_band = 'night' THEN a.orders * 1.0 / sc.store_nights ELSE NULL END AS actual_orders_per_store_night,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_primary / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_primary / a.orders) ELSE NULL END AS breakeven_orders_primary,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_ref22 / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_ref22 / a.orders) ELSE NULL END AS breakeven_orders_ref22,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_ref100 / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_ref100 / a.orders) ELSE NULL END AS breakeven_orders_ref100
FROM agg a
LEFT JOIN store_cost_total sc
    ON a.hour_band = sc.hour_band
ORDER BY CASE WHEN a.hour_band = 'night' THEN 0 ELSE 1 END;

-- ---------------------------------------------------------------------------
-- 3. M2 Summary — Since launch by city x hour_band
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE m2_by_city_hour_band AS
WITH store_cost_city AS (
    SELECT
        city,
        'night' AS hour_band,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS night_store_cost_total
    FROM clean_store_nights
    GROUP BY city
),
agg AS (
    SELECT
        city,
        hour_band,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_gmv) AS refund_gmv,
        SUM(gmv - refund_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(gross_margin_goods) AS gross_margin_goods,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(cm_before_store_primary) AS total_cm_before_store_primary,
        SUM(cm_before_store_ref22) AS total_cm_before_store_ref22,
        SUM(cm_before_store_ref100) AS total_cm_before_store_ref100
    FROM fact_order_economics
    WHERE is_since_launch
    GROUP BY city, hour_band
)
SELECT
    a.city,
    a.hour_band,
    a.orders,
    COALESCE(sc.store_nights, 0) AS store_nights,
    COALESCE(sc.night_store_cost_total, 0.0) AS store_cost_total,
    a.gross_gmv / a.orders AS aov_gross,
    a.total_discount / a.orders AS avg_discount,
    a.total_delivery_fee / a.orders AS avg_delivery_fee,
    a.gross_margin_goods / a.orders AS avg_gross_margin_goods,
    a.net_revenue / a.orders AS avg_net_revenue,
    a.total_rider_cost / a.orders AS avg_rider_cost,
    a.total_packaging_cost / a.orders AS avg_packaging_cost,
    COALESCE(sc.night_store_cost_total, 0.0) / a.orders AS avg_store_cost,
    a.refund_gmv / a.orders AS avg_refund_gmv,
    a.total_cm_before_store_primary / a.orders AS cm_before_store_primary,
    a.total_cm_before_store_ref22 / a.orders AS cm_before_store_ref22,
    a.total_cm_before_store_ref100 / a.orders AS cm_before_store_ref100,
    (a.total_cm_before_store_primary - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_primary,
    (a.total_cm_before_store_ref22 - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_ref22,
    (a.total_cm_before_store_ref100 - COALESCE(sc.night_store_cost_total, 0.0)) / a.orders AS cm_after_store_ref100,
    a.total_cm_before_store_primary - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_primary,
    a.total_cm_before_store_ref22 - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_ref22,
    a.total_cm_before_store_ref100 - COALESCE(sc.night_store_cost_total, 0.0) AS total_cm_after_store_ref100,
    CASE WHEN a.hour_band = 'night' THEN a.orders * 1.0 / sc.store_nights ELSE NULL END AS actual_orders_per_store_night,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_primary / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_primary / a.orders) ELSE NULL END AS breakeven_orders_primary,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_ref22 / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_ref22 / a.orders) ELSE NULL END AS breakeven_orders_ref22,
    CASE WHEN a.hour_band = 'night' AND (a.total_cm_before_store_ref100 / a.orders) > 0
         THEN 2300.0 / (a.total_cm_before_store_ref100 / a.orders) ELSE NULL END AS breakeven_orders_ref100
FROM agg a
LEFT JOIN store_cost_city sc
    ON a.city = sc.city
   AND a.hour_band = sc.hour_band
ORDER BY CASE WHEN a.hour_band = 'night' THEN 0 ELSE 1 END, a.city;

-- ---------------------------------------------------------------------------
-- 4. M2 Summary — Since launch by finer time_band (drill-down view)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE m2_by_time_band AS
WITH store_cost_total AS (
    SELECT '00-03 Night' AS time_band, COUNT(*) * 2300.0 AS night_store_cost_total
    FROM clean_store_nights
)
SELECT
    f.time_band,
    COUNT(*) AS orders,
    SUM(f.gmv) / COUNT(*) AS aov_gross,
    SUM(f.net_revenue) / COUNT(*) AS avg_net_revenue,
    SUM(f.rider_cost) / COUNT(*) AS avg_rider_cost,
    SUM(f.packaging_cost) / COUNT(*) AS avg_packaging_cost,
    COALESCE(MAX(sc.night_store_cost_total), 0.0) / COUNT(*) AS avg_store_cost,
    SUM(f.cm_before_store_primary) / COUNT(*) AS cm_before_store_primary,
    (SUM(f.cm_before_store_primary) - COALESCE(MAX(sc.night_store_cost_total), 0.0)) / COUNT(*) AS cm_after_store_primary,
    (SUM(f.cm_before_store_ref22) - COALESCE(MAX(sc.night_store_cost_total), 0.0)) / COUNT(*) AS cm_after_store_ref22,
    (SUM(f.cm_before_store_ref100) - COALESCE(MAX(sc.night_store_cost_total), 0.0)) / COUNT(*) AS cm_after_store_ref100,
    SUM(f.cm_before_store_primary) - COALESCE(MAX(sc.night_store_cost_total), 0.0) AS total_cm_after_store_primary,
    SUM(f.cm_before_store_ref22) - COALESCE(MAX(sc.night_store_cost_total), 0.0) AS total_cm_after_store_ref22,
    SUM(f.cm_before_store_ref100) - COALESCE(MAX(sc.night_store_cost_total), 0.0) AS total_cm_after_store_ref100
FROM fact_order_economics f
LEFT JOIN store_cost_total sc
    ON f.time_band = sc.time_band
WHERE f.is_since_launch
GROUP BY f.time_band
ORDER BY f.time_band;

-- ---------------------------------------------------------------------------
-- 5. M2 Overall Total (since launch) — reconciliation anchor
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE m2_overall AS
WITH store_cost_total AS (
    SELECT COUNT(*) * 2300.0 AS night_store_cost_total
    FROM clean_store_nights
)
SELECT
    'ALL' AS scope,
    COUNT(*) AS orders,
    SUM(gmv) AS gross_gmv,
    SUM(refund_gmv) AS refund_gmv,
    SUM(gmv - refund_gmv) AS net_gmv,
    SUM(cm_before_store_primary) - (SELECT night_store_cost_total FROM store_cost_total) AS total_cm_after_store_primary,
    SUM(cm_before_store_ref22) - (SELECT night_store_cost_total FROM store_cost_total) AS total_cm_after_store_ref22,
    SUM(cm_before_store_ref100) - (SELECT night_store_cost_total FROM store_cost_total) AS total_cm_after_store_ref100,
    (SUM(cm_before_store_primary) - (SELECT night_store_cost_total FROM store_cost_total)) / COUNT(*) AS cm_per_order_primary,
    (SUM(cm_before_store_ref22) - (SELECT night_store_cost_total FROM store_cost_total)) / COUNT(*) AS cm_per_order_ref22,
    (SUM(cm_before_store_ref100) - (SELECT night_store_cost_total FROM store_cost_total)) / COUNT(*) AS cm_per_order_ref100
FROM fact_order_economics
WHERE is_since_launch;
