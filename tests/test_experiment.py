"""Automated verification and reconciliation tests for M4 (experiment readout)."""

from pathlib import Path
import json
import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
PROC = ROOT / "data" / "processed"


@pytest.fixture(scope="module")
def con():
    assert DB_PATH.exists()
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="module")
def summary():
    p = PROC / "m4_experiment_summary.json"
    assert p.exists(), "Run `python analysis/experiment.py` first."
    return json.loads(p.read_text(encoding="utf-8"))


def test_assigned_user_denominators(con):
    """All 42,000 assigned users appear in pre, post, and weekly (x8) panels."""
    assert con.execute("SELECT COUNT(*) FROM exp_user_pre").fetchone()[0] == 42_000
    assert con.execute("SELECT COUNT(*) FROM exp_user_post").fetchone()[0] == 42_000
    assert con.execute("SELECT COUNT(*) FROM exp_user_week").fetchone()[0] == 42_000 * 8
    # Zero-order users retained
    zero_users = con.execute(
        "SELECT COUNT(*) FROM exp_user_post WHERE total_orders = 0"
    ).fetchone()[0]
    assert zero_users > 0


def test_post_orders_and_cm_reconcile_with_m2(con):
    """exp_user_post totals must match clean_orders and m2_by_hour_band exactly."""
    night_ord, day_ord, tot_ord, night_cm, day_cm = con.execute("""
        SELECT
            SUM(night_orders),
            SUM(day_orders),
            SUM(total_orders),
            SUM(night_cm_primary),
            SUM(day_cm_primary)
        FROM exp_user_post
    """).fetchone()
    assert night_ord == 29_343
    assert day_ord == 144_383
    assert tot_ord == 173_726

    hb = {
        r[0]: r[1]
        for r in con.execute(
            "SELECT hour_band, cm_before_store_primary * orders FROM m2_by_hour_band"
        ).fetchall()
    }
    assert float(night_cm) == pytest.approx(float(hb["night"]), abs=1e-4)
    assert float(day_cm) == pytest.approx(float(hb["day"]), abs=1e-4)


def test_weekly_and_city_sums_reconcile(con):
    """Sum across 8 post-launch weeks and 4 cities must match total night orders and users."""
    wk_night, wk_day = con.execute(
        "SELECT SUM(night_orders), SUM(day_orders) FROM exp_user_week"
    ).fetchone()
    assert wk_night == 29_343
    assert wk_day == 144_383

    city_df = pd.read_csv(PROC / "m4_city_exploratory.csv")
    assert int(city_df["n_control"].sum()) == 20_902
    assert int(city_df["n_treat"].sum()) == 21_098
    assert all(city_df["subgroup_status"] == "EXPLORATORY")


def test_q12_matches_m4_night_orders_lift(summary):
    """M4 night orders/user and lift must match M3 Q12 exactly."""
    q12 = json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8"))[11]["result"]
    q12_map = {r["experiment_group"]: r for r in q12}
    itt = {r["metric"]: r for r in summary["itt_results"]}
    no = itt["night_orders"]
    assert round(no["treat_mean"], 6) == q12_map["free_delivery"]["night_orders_per_user"]
    assert round(no["control_mean"], 6) == q12_map["control"]["night_orders_per_user"]
    assert round(no["lift_pct"], 2) == q12_map["free_delivery"]["pct_lift_vs_control"]


def test_bootstrap_cis_valid_and_contain_point_estimates(summary):
    """Every 95% CI must satisfy ci_low <= diff <= ci_high and valid p in [0, 1]."""
    for section in ("pre_launch_balance", "itt_results"):
        for r in summary[section]:
            assert r["ci_low"] <= r["diff"] <= r["ci_high"], f"Bad CI in {r['metric']}"
            assert 0.0 <= r["p_value"] <= 1.0
            assert 0.0 <= r["p_bootstrap"] <= 1.0
    for r in summary["aov_conditional"]:
        assert r["ci_low"] <= r["diff"] <= r["ci_high"], f"Bad AOV CI in {r['segment']}"
        assert 0.0 <= r["p_bootstrap"] <= 1.0
    for r in summary["weekly_novelty"]:
        assert r["ci_low"] <= r["diff"] <= r["ci_high"], f"Bad weekly CI W{r['post_week_num']}"


def test_promised_minutes_differ_night_vs_day(con):
    """Confirm night = 15 min promise and day = 10 min promise (key limitation)."""
    rows = {
        r[0]: (r[1], r[2])
        for r in con.execute("""
            SELECT hour_band, MIN(promised_minutes), MAX(promised_minutes)
            FROM clean_orders WHERE is_since_launch GROUP BY hour_band
        """).fetchall()
    }
    assert rows["night"] == (15, 15)
    assert rows["day"] == (10, 10)
