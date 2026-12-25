"""Reconciliation tests for Eternal/DoorDash-style executive pulse KPIs."""

from pathlib import Path
import sys
import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.metrics import (  # noqa: E402
    compute_kpis,
    load_dashboard_orders,
    load_store_nights,
    store_night_tier_summary,
    weekly_trend_df,
)

PROC = ROOT / "data" / "processed"
DB_PATH = PROC / "zippto_clean.duckdb"


def test_exec_pulse_kpis_reconcile_with_duckdb():
    orders = load_dashboard_orders()
    post = orders[orders["is_since_launch"]]
    kn = compute_kpis(post[post["is_night"]], scenario="primary")
    kd = compute_kpis(post[~post["is_night"]], scenario="primary")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        sql_rows = {
            r[0]: r[1:]
            for r in con.execute("""
                SELECT hour_band,
                       100.0 * SUM(net_revenue) / SUM(gmv) AS take_rate_pct,
                       100.0 * SUM(cm_after_store_primary) / SUM(gmv) AS cm_pct_gmv,
                       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY delivered_minutes) AS p50,
                       PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY delivered_minutes) AS p90
                FROM fact_order_economics
                WHERE is_since_launch
                GROUP BY hour_band
            """).fetchall()
        }
    finally:
        con.close()

    for band, k in [("night", kn), ("day", kd)]:
        tr, cm_p, p50, p90 = sql_rows[band]
        assert k["take_rate_pct"] == pytest.approx(float(tr), abs=1e-4)
        assert k["cm_pct_gmv"] == pytest.approx(float(cm_p), abs=1e-4)
        assert k["p50_delivered_min"] == pytest.approx(float(p50), abs=1e-4)
        assert k["p90_delivered_min"] == pytest.approx(float(p90), abs=1e-4)

    # Confirm exact headline numbers
    assert round(kn["cm_pct_gmv"], 2) == -4.53
    assert round(kd["cm_pct_gmv"], 2) == 16.89
    assert round(kn["p90_delivered_min"], 1) == 17.0
    assert round(kd["p90_delivered_min"], 1) == 14.0


def test_store_night_tiers_and_weekly_trend_reconcile():
    sn = load_store_nights()
    m2 = pd.read_csv(PROC / "m2_by_city_hour_band.csv")
    tiers, by_city = store_night_tier_summary(sn, m2, scenario="primary")
    assert tiers["total_store_nights"] == 896
    assert tiers["sub_scale_lt30"] + tiers["ramping_30_39"] + tiers["near_be_40_to_be"] + tiers["at_or_above_be"] == 896
    assert tiers["at_or_above_be"] == 124
    city_hits = dict(zip(by_city["city"], by_city["hit_be"]))
    assert city_hits == {"Bengaluru": 96, "Mumbai": 28, "Gurugram": 0, "Hyderabad": 0}

    orders = load_dashboard_orders()
    post = orders[orders["is_since_launch"]]
    wt = weekly_trend_df(post, scenario="primary")
    assert int(wt["orders"].sum()) == 173_726
    assert int(wt[wt["hour_band"] == "night"]["orders"].sum()) == 29_343
