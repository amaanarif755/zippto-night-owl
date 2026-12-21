"""Execute the single-source-of-truth DuckDB cleaning pipeline.

Outputs written to data/processed/:
  - zippto_clean.duckdb (tables for downstream SQL/Python/tests)
  - clean_orders.parquet
  - clean_store_nights.parquet
  - cancelled_orders.parquet
  - refunds.parquet
  - cleaning_log.csv (exact before/after row counts for M1)
  - cleaning_summary.json
"""

from pathlib import Path
import json
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = ROOT / "sql" / "01_clean.sql"
OUT_DIR = ROOT / "data" / "processed"
DB_PATH = OUT_DIR / "zippto_clean.duckdb"


def run_cleaning() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    try:
        sql_text = SQL_PATH.read_text(encoding="utf-8")
        # DuckDB executes from cwd; ensure cwd matches project root via relative paths
        con.execute("SET TimeZone = 'UTC';")
        con.execute(sql_text)

        # Build step-by-step audit metrics directly from DuckDB tables
        def q1(sql: str):
            return con.execute(sql).fetchone()[0]

        raw_rows = q1("SELECT COUNT(*) FROM raw_orders")
        raw_utc_rows = q1("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw")
        raw_city_variants = q1("SELECT COUNT(DISTINCT city_raw) FROM stg_orders_standardized")
        clean_city_variants = q1("SELECT COUNT(DISTINCT city) FROM stg_orders_standardized")
        unknown_cities = q1("SELECT COUNT(*) FROM stg_orders_standardized WHERE city LIKE 'UNKNOWN:%'")

        dedup_rows = q1("SELECT COUNT(*) FROM stg_orders_deduped")
        dups_removed = raw_rows - dedup_rows
        dups_test = q1("""
            SELECT COUNT(*) - COUNT(DISTINCT order_id)
            FROM stg_orders_standardized
            WHERE is_test
        """)
        dups_nontest = dups_removed - dups_test

        no_test_rows = q1("SELECT COUNT(*) FROM stg_orders_no_test")
        test_removed_unique = dedup_rows - no_test_rows
        test_raw_rows = q1("SELECT COUNT(*) FROM raw_orders WHERE is_test")

        refund_rows_raw = q1("SELECT COUNT(*) FROM raw_orders WHERE UPPER(TRIM(status)) = 'REFUNDED'")
        refund_rows_unique = q1("SELECT COUNT(*) FROM stg_refunds")
        cancelled_rows_raw = q1("SELECT COUNT(*) FROM raw_orders WHERE UPPER(TRIM(status)) = 'CANCELLED'")
        cancelled_rows_unique = q1("SELECT COUNT(*) FROM stg_orders_cancelled")
        delivered_rows = q1("SELECT COUNT(*) FROM clean_orders")

        pre_launch_night = q1("SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND is_night")
        pre_launch_day = q1("SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND NOT is_night")
        post_launch_night = q1("SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND is_night")
        post_launch_day = q1("SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND NOT is_night")

        store_nights_total = q1("SELECT COUNT(*) FROM clean_store_nights")
        store_nights_zero = q1("SELECT COUNT(*) FROM clean_store_nights WHERE delivered_night_orders = 0")

        utc_flips_night_day = q1("""
            SELECT COUNT(*) FROM stg_orders_deduped
            WHERE is_utc_raw
              AND (EXTRACT(HOUR FROM created_at_utc_raw) BETWEEN 0 AND 3)
                  != (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3)
        """)
        utc_flips_launch = q1("""
            SELECT COUNT(*) FROM stg_orders_deduped
            WHERE is_utc_raw
              AND (created_at_utc_raw >= TIMESTAMP '2026-09-28 00:00:00')
                  != (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')
        """)
        refunds_cross_band = q1("""
            SELECT COUNT(*) FROM clean_orders
            WHERE has_refund
              AND (EXTRACT(HOUR FROM refund_created_at_ist) BETWEEN 0 AND 3) != is_night
        """)
        refunds_cross_launch = q1("""
            SELECT COUNT(*) FROM clean_orders
            WHERE has_refund
              AND (refund_created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') != is_since_launch
        """)
        refunds_on_nov23 = q1("""
            SELECT COUNT(*) FROM stg_refunds
            WHERE CAST(refund_created_at_ist AS DATE) = DATE '2026-11-23'
        """)

        steps = [
            {
                "step": 0,
                "name": "Raw orders loaded",
                "rows_before": raw_rows,
                "rows_affected": 0,
                "rows_after": raw_rows,
                "notes": "Immutable source data/raw/orders.csv",
            },
            {
                "step": 1,
                "name": "Standardize UTC->IST timestamps & city names",
                "rows_before": raw_rows,
                "rows_affected": raw_utc_rows,
                "rows_after": raw_rows,
                "notes": (
                    f"{raw_utc_rows:,} raw legacy_pos rows converted UTC->IST (+5:30); "
                    f"{raw_city_variants} raw city spellings -> {clean_city_variants} canonical "
                    f"({unknown_cities} unknown). After dedup: {utc_flips_night_day:,} night/day flips, "
                    f"{utc_flips_launch:,} launch-boundary flips."
                ),
            },
            {
                "step": 2,
                "name": "Deduplicate on exact order_id",
                "rows_before": raw_rows,
                "rows_affected": -dups_removed,
                "rows_after": dedup_rows,
                "notes": (
                    f"Removed {dups_removed:,} extra duplicate rows "
                    f"({dups_nontest:,} non-test + {dups_test:,} test). "
                    "App rows preferred over legacy_pos (identical post-normalization)."
                ),
            },
            {
                "step": 3,
                "name": "Remove test orders (is_test = TRUE)",
                "rows_before": dedup_rows,
                "rows_affected": -test_removed_unique,
                "rows_after": no_test_rows,
                "notes": (
                    f"Removed {test_removed_unique:,} unique test orders "
                    f"({test_raw_rows:,} raw rows; all C_TEST_QA, gmv=1.0)."
                ),
            },
            {
                "step": 4,
                "name": "Separate & link refund rows (-R -> parent order)",
                "rows_before": no_test_rows,
                "rows_affected": -refund_rows_unique,
                "rows_after": no_test_rows - refund_rows_unique,
                "notes": (
                    f"{refund_rows_unique:,} unique refunds ({refund_rows_raw:,} raw) "
                    "joined onto DELIVERED parent orders; attributed to parent timestamp "
                    f"(prevented {refunds_cross_band:,} night/day and {refunds_cross_launch:,} launch misattributions; "
                    f"{refunds_on_nov23} logged on 2026-11-23)."
                ),
            },
            {
                "step": 5,
                "name": "Separate cancelled orders (keep delivered only)",
                "rows_before": no_test_rows - refund_rows_unique,
                "rows_affected": -cancelled_rows_unique,
                "rows_after": delivered_rows,
                "notes": (
                    f"{cancelled_rows_unique:,} unique cancelled orders ({cancelled_rows_raw:,} raw) "
                    "saved to cancelled_orders.parquet. Clean delivered orders = "
                    f"{delivered_rows:,} ({pre_launch_day:,} pre-day, {pre_launch_night:,} pre-night, "
                    f"{post_launch_day:,} post-day, {post_launch_night:,} post-night)."
                ),
            },
        ]

        log_df = pd.DataFrame(steps)
        log_df.to_csv(OUT_DIR / "cleaning_log.csv", index=False)

        # Export cleaned tables as Parquet for downstream Python/Streamlit
        con.execute(f"COPY clean_orders TO '{(OUT_DIR / 'clean_orders.parquet').as_posix()}' (FORMAT PARQUET);")
        con.execute(f"COPY clean_store_nights TO '{(OUT_DIR / 'clean_store_nights.parquet').as_posix()}' (FORMAT PARQUET);")
        con.execute(f"COPY stg_orders_cancelled TO '{(OUT_DIR / 'cancelled_orders.parquet').as_posix()}' (FORMAT PARQUET);")
        con.execute(f"COPY stg_refunds TO '{(OUT_DIR / 'refunds.parquet').as_posix()}' (FORMAT PARQUET);")

        summary = {
            "raw_rows": int(raw_rows),
            "raw_utc_rows": int(raw_utc_rows),
            "dups_removed": int(dups_removed),
            "dups_test": int(dups_test),
            "dups_nontest": int(dups_nontest),
            "dedup_rows": int(dedup_rows),
            "test_raw_rows": int(test_raw_rows),
            "test_removed_unique": int(test_removed_unique),
            "no_test_rows": int(no_test_rows),
            "refund_rows_raw": int(refund_rows_raw),
            "refund_rows_unique": int(refund_rows_unique),
            "cancelled_rows_raw": int(cancelled_rows_raw),
            "cancelled_rows_unique": int(cancelled_rows_unique),
            "delivered_rows": int(delivered_rows),
            "pre_launch_day": int(pre_launch_day),
            "pre_launch_night": int(pre_launch_night),
            "post_launch_day": int(post_launch_day),
            "post_launch_night": int(post_launch_night),
            "store_nights_total": int(store_nights_total),
            "store_nights_zero": int(store_nights_zero),
            "utc_flips_night_day_deduped": int(utc_flips_night_day),
            "utc_flips_launch_deduped": int(utc_flips_launch),
            "refunds_cross_band": int(refunds_cross_band),
            "refunds_cross_launch": int(refunds_cross_launch),
            "refunds_on_nov23": int(refunds_on_nov23),
        }
        (OUT_DIR / "cleaning_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print("=== CLEANING PIPELINE ROW COUNTS ===")
        for s in steps:
            print(
                f"Step {s['step']}: {s['name']}\n"
                f"  before={s['rows_before']:,} | affected={s['rows_affected']:+,} | after={s['rows_after']:,}\n"
                f"  {s['notes']}"
            )
        print(f"\nStore-night spine: {store_nights_total} rows (zero-order: {store_nights_zero})")
        return summary
    finally:
        con.close()


if __name__ == "__main__":
    run_cleaning()
