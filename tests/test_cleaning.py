"""Automated verification tests for the Zippto Night Owl cleaning pipeline."""

from pathlib import Path
import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
RAW_ORDERS = ROOT / "data" / "raw" / "orders.csv"


@pytest.fixture(scope="module")
def con():
    assert DB_PATH.exists(), f"Run `python src/run_cleaning.py` first; missing {DB_PATH}"
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


def test_required_dedup_and_no_test_count(con):
    """Approved target: 335,647 rows after dedup and test removal."""
    n = con.execute("SELECT COUNT(*) FROM stg_orders_no_test").fetchone()[0]
    assert n == 335_647


def test_required_delivered_orders_count(con):
    """Approved target: 316,981 delivered orders across all 16 weeks."""
    n = con.execute("SELECT COUNT(*) FROM clean_orders").fetchone()[0]
    assert n == 316_981


def test_required_no_pre_launch_night_orders(con):
    """Approved target: zero delivered night orders before 2026-09-28 00:00 IST."""
    n = con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND is_night"
    ).fetchone()[0]
    assert n == 0


def test_required_store_nights_spine(con):
    """Approved target: 16 night-enabled stores x 56 nights (Sep 28 - Nov 22) = 896."""
    n = con.execute("SELECT COUNT(*) FROM clean_store_nights").fetchone()[0]
    assert n == 896
    min_dt, max_dt = con.execute(
        "SELECT MIN(night_date_ist), MAX(night_date_ist) FROM clean_store_nights"
    ).fetchone()
    assert str(min_dt) == "2026-09-28"
    assert str(max_dt) == "2026-11-22"


def test_approved_q10_duplicates_and_q11_utc(con):
    raw_n = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    dedup_n = con.execute("SELECT COUNT(*) FROM stg_orders_deduped").fetchone()[0]
    utc_raw = con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw").fetchone()[0]
    assert raw_n == 340_249
    assert raw_n - dedup_n == 3_702
    assert utc_raw == 102_224


def test_duplicate_pairs_identical_after_normalization(con):
    """Verify dedup choice (prefer app over legacy_pos) loses zero information."""
    inconsistent = con.execute("""
        SELECT COUNT(*) FROM (
            SELECT order_id
            FROM stg_orders_standardized
            GROUP BY order_id
            HAVING COUNT(*) > 1
               AND (
                   COUNT(DISTINCT city) > 1
                   OR COUNT(DISTINCT created_at_ist) > 1
                   OR COUNT(DISTINCT status) > 1
                   OR COUNT(DISTINCT gmv) > 1
                   OR COUNT(DISTINCT discount) > 1
                   OR COUNT(DISTINCT delivery_fee) > 1
                   OR COUNT(DISTINCT is_test) > 1
                   OR COUNT(DISTINCT customer_id) > 1
                   OR COUNT(DISTINCT store_id) > 1
                   OR COUNT(DISTINCT rider_id) > 1
               )
        )
    """).fetchone()[0]
    assert inconsistent == 0


def test_clean_orders_uniqueness_and_domains(con):
    dups = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM clean_orders"
    ).fetchone()[0]
    assert dups == 0

    cities = {
        r[0] for r in con.execute("SELECT DISTINCT city FROM clean_orders").fetchall()
    }
    assert cities == {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}

    test_leaks = con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE customer_id = 'C_TEST_QA'"
    ).fetchone()[0]
    assert test_leaks == 0

    null_delivered_mins = con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE delivered_minutes IS NULL"
    ).fetchone()[0]
    assert null_delivered_mins == 0

    neg_gmv = con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE gmv <= 0"
    ).fetchone()[0]
    assert neg_gmv == 0

    null_exp = con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE experiment_group IS NULL"
    ).fetchone()[0]
    assert null_exp == 0

    max_order_date = con.execute(
        "SELECT MAX(order_date_ist) FROM clean_orders"
    ).fetchone()[0]
    assert str(max_order_date) == "2026-11-22"


def test_all_refunds_linked_to_delivered_orders(con):
    refund_rows = con.execute("SELECT COUNT(*) FROM stg_refunds").fetchone()[0]
    linked_rows = con.execute("SELECT COUNT(*) FROM clean_orders WHERE has_refund").fetchone()[0]
    orphan_refunds = con.execute("""
        SELECT COUNT(*) FROM stg_refunds r
        LEFT JOIN clean_orders o ON r.base_order_id = o.order_id
        WHERE o.order_id IS NULL
    """).fetchone()[0]
    assert refund_rows == 10_005
    assert linked_rows == 10_005
    assert orphan_refunds == 0


def test_pandas_cross_check_key_counts(con):
    """Independent pandas cross-check against DuckDB SQL output."""
    df = pd.read_csv(RAW_ORDERS)
    assert len(df) == 340_249
    df_dedup = df.drop_duplicates(subset=["order_id"], keep="first")
    assert len(df_dedup) == 336_547
    df_no_test = df_dedup[~df_dedup["is_test"]]
    assert len(df_no_test) == 335_647
    df_deliv = df_no_test[df_no_test["status"] == "DELIVERED"]
    assert len(df_deliv) == 316_981

    # Compare exact total GMV and refund GMV with DuckDB
    sql_gmv, sql_ref = con.execute(
        "SELECT ROUND(SUM(gmv), 2), ROUND(SUM(refund_gmv), 2) FROM clean_orders"
    ).fetchone()
    pd_gmv = round(df_deliv["gmv"].sum(), 2)
    pd_ref = round(-df_no_test[df_no_test["status"] == "REFUNDED"]["gmv"].sum(), 2)
    assert sql_gmv == pd_gmv
    assert sql_ref == pd_ref


def test_exact_midnight_order_is_night(con):
    """O0236845 (2026-10-24T18:30:00Z = 2026-10-25 00:00:00 IST) must be classified as night."""
    row = con.execute(
        "SELECT created_at_ist, is_night, is_since_launch FROM clean_orders WHERE order_id = 'O0236845'"
    ).fetchone()
    assert row is not None
    assert str(row[0]) == "2026-10-25 00:00:00"
    assert row[1] is True
    assert row[2] is True
