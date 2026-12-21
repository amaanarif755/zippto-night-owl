"""Reconciliation and accuracy tests for M2 (unit economics) and M3 (12 questions)."""

from pathlib import Path
import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
RAW_DIR = ROOT / "data" / "raw"


@pytest.fixture(scope="module")
def con():
    assert DB_PATH.exists(), "Run cleaning and M2/M3 scripts first."
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


def test_margin_totals_reconcile_across_hour_bands(con):
    """Sum of total CM across hour_band (night + day) must equal overall total."""
    overall = con.execute("""
        SELECT
            orders,
            total_cm_after_store_primary,
            total_cm_after_store_ref22,
            total_cm_after_store_ref100
        FROM m2_overall
    """).fetchone()
    by_hb = con.execute("""
        SELECT
            SUM(orders),
            SUM(total_cm_after_store_primary),
            SUM(total_cm_after_store_ref22),
            SUM(total_cm_after_store_ref100)
        FROM m2_by_hour_band
    """).fetchone()
    assert by_hb[0] == overall[0]
    for i in (1, 2, 3):
        assert by_hb[i] == pytest.approx(overall[i], abs=1e-4)


def test_margin_totals_reconcile_across_cities_and_hour_bands(con):
    """Sum of total CM across city x hour_band must equal hour_band totals and overall total."""
    overall = con.execute("""
        SELECT
            orders,
            total_cm_after_store_primary,
            total_cm_after_store_ref22,
            total_cm_after_store_ref100
        FROM m2_overall
    """).fetchone()
    by_city_hb = con.execute("""
        SELECT
            SUM(orders),
            SUM(total_cm_after_store_primary),
            SUM(total_cm_after_store_ref22),
            SUM(total_cm_after_store_ref100)
        FROM m2_by_city_hour_band
    """).fetchone()
    assert by_city_hb[0] == overall[0]
    for i in (1, 2, 3):
        assert by_city_hb[i] == pytest.approx(overall[i], abs=1e-4)

    # Check each hour_band separately matches sum across its 4 cities
    hb_rows = {
        r[0]: r[1:]
        for r in con.execute("""
            SELECT hour_band, orders, store_nights, store_cost_total,
                   total_cm_after_store_primary, total_cm_after_store_ref22, total_cm_after_store_ref100
            FROM m2_by_hour_band
        """).fetchall()
    }
    city_hb_agg = {
        r[0]: r[1:]
        for r in con.execute("""
            SELECT hour_band, SUM(orders), SUM(store_nights), SUM(store_cost_total),
                   SUM(total_cm_after_store_primary), SUM(total_cm_after_store_ref22), SUM(total_cm_after_store_ref100)
            FROM m2_by_city_hour_band
            GROUP BY hour_band
        """).fetchall()
    }
    for band in ("night", "day"):
        assert city_hb_agg[band][0] == hb_rows[band][0]
        assert city_hb_agg[band][1] == hb_rows[band][1]
        for i in range(2, 6):
            assert float(city_hb_agg[band][i]) == pytest.approx(float(hb_rows[band][i]), abs=1e-4)


def test_margin_totals_reconcile_across_time_bands(con):
    """Sum of total CM across finer time_bands must equal overall total."""
    overall = con.execute("""
        SELECT
            orders,
            total_cm_after_store_primary,
            total_cm_after_store_ref22,
            total_cm_after_store_ref100
        FROM m2_overall
    """).fetchone()
    by_tb = con.execute("""
        SELECT
            SUM(orders),
            SUM(total_cm_after_store_primary),
            SUM(total_cm_after_store_ref22),
            SUM(total_cm_after_store_ref100)
        FROM m2_by_time_band
    """).fetchone()
    assert by_tb[0] == overall[0]
    for i in (1, 2, 3):
        assert by_tb[i] == pytest.approx(overall[i], abs=1e-4)


def test_order_level_allocated_store_cost_matches_store_night_grid(con):
    """Sum of order-level allocated store cost must equal 896 * 2300 = 2,060,800."""
    alloc_sum = con.execute(
        "SELECT SUM(allocated_night_store_cost) FROM fact_order_economics WHERE is_since_launch"
    ).fetchone()[0]
    grid_sum = con.execute(
        "SELECT COUNT(*) * 2300.0 FROM clean_store_nights"
    ).fetchone()[0]
    assert float(grid_sum) == 896 * 2300.0
    assert float(alloc_sum) == pytest.approx(float(grid_sum), abs=1e-4)


def test_order_level_cm_sums_match_m2_overall(con):
    """Sum of order-level cm_after_store_* matches m2_overall exactly."""
    fact = con.execute("""
        SELECT
            SUM(cm_after_store_primary),
            SUM(cm_after_store_ref22),
            SUM(cm_after_store_ref100)
        FROM fact_order_economics
        WHERE is_since_launch
    """).fetchone()
    overall = con.execute("""
        SELECT
            total_cm_after_store_primary,
            total_cm_after_store_ref22,
            total_cm_after_store_ref100
        FROM m2_overall
    """).fetchone()
    for i in (0, 1, 2):
        assert fact[i] == pytest.approx(overall[i], abs=1e-4)


def test_pandas_cross_check_m2_night_and_day(con):
    """Independent pandas calculation of M2 primary + refund sensitivities."""
    df = pd.read_parquet(ROOT / "data" / "processed" / "clean_orders.parquet")
    df = df[df["is_since_launch"]].copy()
    rc = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    df["rider_cost"] = df["order_hour"].map(rc)
    df["net_rev"] = 0.22 * (df["gmv"] - df["discount"]) + df["delivery_fee"]
    df["cm_pre_prim"] = df["net_rev"] - df["rider_cost"] - 7.0
    df["cm_pre_ref22"] = df["cm_pre_prim"] - 0.22 * df["refund_gmv"]
    df["cm_pre_ref100"] = df["cm_pre_prim"] - df["refund_gmv"]

    sql_rows = con.execute("""
        SELECT hour_band, orders, cm_before_store_primary, cm_after_store_primary,
               cm_after_store_ref22, cm_after_store_ref100
        FROM m2_by_hour_band
    """).df().set_index("hour_band")

    for band in ("night", "day"):
        sub = df[df["hour_band"] == band]
        store_cost = 896 * 2300.0 if band == "night" else 0.0
        assert len(sub) == int(sql_rows.loc[band, "orders"])
        assert sub["cm_pre_prim"].mean() == pytest.approx(sql_rows.loc[band, "cm_before_store_primary"], abs=1e-4)
        assert (sub["cm_pre_prim"].sum() - store_cost) / len(sub) == pytest.approx(sql_rows.loc[band, "cm_after_store_primary"], abs=1e-4)
        assert (sub["cm_pre_ref22"].sum() - store_cost) / len(sub) == pytest.approx(sql_rows.loc[band, "cm_after_store_ref22"], abs=1e-4)
        assert (sub["cm_pre_ref100"].sum() - store_cost) / len(sub) == pytest.approx(sql_rows.loc[band, "cm_after_store_ref100"], abs=1e-4)
