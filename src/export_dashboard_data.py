"""Export compact, pre-allocated Parquet dataset for the Streamlit dashboard.

Reads from DuckDB table `fact_order_economics` (created by sql/01_clean.sql and
sql/02_unit_economics.sql) so night store cost (`allocated_night_store_cost`)
is allocated to each order BEFORE any dashboard filtering takes place.

Outputs written to data/processed/:
  - dashboard_orders.parquet (full 16 weeks, zstd-compressed, zero raw/duckdb dependency at runtime)
  - dashboard_store_nights.parquet (896 post-launch store-nights)
"""

from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
OUT_DIR = ROOT / "data" / "processed"


def export_dashboard_data() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        orders_out = OUT_DIR / "dashboard_orders.parquet"
        sn_out = OUT_DIR / "dashboard_store_nights.parquet"
        sim_out = OUT_DIR / "simulator_city_arms.csv"

        # Pre-allocate store cost (`allocated_night_store_cost`) BEFORE any filtering.
        # Keep only compact base columns + pre-allocated store cost so the committed file
        # stays small and fast on Streamlit Cloud with zero loss of float64 precision.
        con.execute(f"""
            COPY (
                SELECT
                    order_id,
                    customer_id,
                    store_id,
                    city,
                    order_date_ist,
                    created_at_ist,
                    order_hour,
                    hour_band,
                    time_band,
                    is_night,
                    is_since_launch,
                    week_num,
                    night_enabled,
                    experiment_group,
                    promo_code,
                    CAST(gmv AS DOUBLE) AS gmv,
                    CAST(discount AS DOUBLE) AS discount,
                    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
                    CAST(refund_gmv AS DOUBLE) AS refund_gmv,
                    CAST(promised_minutes AS INTEGER) AS promised_minutes,
                    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
                    is_on_time,
                    CAST(rider_cost AS DOUBLE) AS rider_cost,
                    CAST(packaging_cost AS DOUBLE) AS packaging_cost,
                    CAST(allocated_night_store_cost AS DOUBLE) AS allocated_night_store_cost
                FROM fact_order_economics
                ORDER BY created_at_ist, order_id
            ) TO '{orders_out.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    store_id,
                    city,
                    night_date_ist,
                    week_num,
                    delivered_night_orders,
                    night_gmv,
                    night_refund_gmv
                FROM clean_store_nights
                ORDER BY city, store_id, night_date_ist
            ) TO '{sn_out.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """)

        con.execute(f"""
            COPY (
                WITH city_tot AS (
                    SELECT city, COUNT(*) AS city_total_users
                    FROM exp_user_post
                    GROUP BY city
                )
                SELECT
                    p.city,
                    p.experiment_group,
                    t.city_total_users,
                    COUNT(*) AS arm_assigned_users,
                    SUM(p.night_orders) AS arm_night_orders,
                    SUM(p.night_orders) * 1.0 / COUNT(*) AS night_orders_per_user,
                    t.city_total_users * (SUM(p.night_orders) * 1.0 / COUNT(*)) AS expected_night_orders_8wk,
                    SUM(p.night_cm_primary) / SUM(p.night_orders) AS cm_pre_store_primary_per_order,
                    SUM(p.night_refund_gmv) / SUM(p.night_orders) AS refund_gmv_per_order,
                    58.0 AS base_rider_cost_per_order,
                    2300.0 AS store_cost_per_store_night,
                    56 AS operating_nights
                FROM exp_user_post p
                JOIN city_tot t ON p.city = t.city
                GROUP BY p.city, p.experiment_group, t.city_total_users
                ORDER BY p.city, p.experiment_group
            ) TO '{sim_out.as_posix()}' (HEADER, DELIMITER ',');
        """)

        print(f"dashboard_orders.parquet:       {orders_out.stat().st_size / 1e6:.2f} MB")
        print(f"dashboard_store_nights.parquet: {sn_out.stat().st_size / 1e3:.1f} KB")
        print(f"simulator_city_arms.csv:        {sim_out.stat().st_size} bytes")
    finally:
        con.close()


if __name__ == "__main__":
    export_dashboard_data()
