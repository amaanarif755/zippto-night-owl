"""Reconciliation and runtime-independence tests for the M5 Streamlit dashboard."""

from pathlib import Path
import sys
import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.metrics import (  # noqa: E402
    compute_kpis,
    filter_orders,
    load_dashboard_orders,
    summarize_by_group,
)

DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"


@pytest.fixture(scope="module")
def orders_df():
    return load_dashboard_orders()


@pytest.fixture(scope="module")
def con():
    assert DB_PATH.exists()
    c = duckdb.connect(str(DB_PATH), read_only=True)
    yield c
    c.close()


def test_dashboard_source_has_no_raw_or_duckdb_dependency():
    """Executable code in app/ must not reference data/raw, duckdb, or .duckdb files."""
    import ast

    for p in (ROOT / "app" / "streamlit_app.py", ROOT / "app" / "metrics.py"):
        src = p.read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name != "duckdb" for alias in node.names)
            if isinstance(node, ast.ImportFrom):
                assert node.module != "duckdb"
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                # Ignore module/function docstrings
                if "data/raw" in node.value and "not required" not in node.value and "ZERO dependency" not in node.value and "no data/raw/" not in node.value:
                    pytest.fail(f"Unexpected raw path reference in {p.name}: {node.value[:80]}")
    assert (ROOT / "data" / "processed" / "dashboard_orders.parquet").stat().st_size < 10_000_000


def test_unfiltered_since_launch_matches_sql_answers(orders_df, con):
    """Unfiltered since-launch dashboard KPIs must match DuckDB SQL answers exactly."""
    post = orders_df[orders_df["is_since_launch"]]
    assert len(post) == 173_726

    night = filter_orders(post, hour_bands=["night"])
    day = filter_orders(post, hour_bands=["day"])

    kn = compute_kpis(night, scenario="primary")
    kd = compute_kpis(day, scenario="primary")
    kn_r22 = compute_kpis(night, scenario="ref22")
    kn_r100 = compute_kpis(night, scenario="ref100")

    hb = {
        r[0]: r[1:]
        for r in con.execute("""
            SELECT hour_band, orders, aov_gross, cm_before_store_primary,
                   cm_after_store_primary, cm_after_store_ref22, cm_after_store_ref100
            FROM m2_by_hour_band
        """).fetchall()
    }

    assert kn["orders"] == hb["night"][0] == 29_343
    assert kd["orders"] == hb["day"][0] == 144_383
    assert kn["aov_gross"] == pytest.approx(float(hb["night"][1]), abs=1e-4)
    assert kd["aov_gross"] == pytest.approx(float(hb["day"][1]), abs=1e-4)
    assert kn["cm_before_store_per_order"] == pytest.approx(float(hb["night"][2]), abs=1e-4)
    assert kn["cm_after_store_per_order"] == pytest.approx(float(hb["night"][3]), abs=1e-4)
    assert kn_r22["cm_after_store_per_order"] == pytest.approx(float(hb["night"][4]), abs=1e-4)
    assert kn_r100["cm_after_store_per_order"] == pytest.approx(float(hb["night"][5]), abs=1e-4)
    assert kd["cm_after_store_per_order"] == pytest.approx(float(hb["day"][3]), abs=1e-4)

    # Q5 on-time %, Q8 night repeat rate, Q9 refund rate
    assert round(kn["on_time_pct"], 2) == 80.31
    assert round(kd["on_time_pct"], 2) == 66.58
    assert round(kn["repeat_rate_pct"], 2) == 85.72
    assert round(kn["refund_rate_pct"], 2) == 2.72
    assert round(kd["refund_rate_pct"], 2) == 1.81

    # Q2 city net GMV matches
    city_tbl = summarize_by_group(post, ["city"]).set_index("city")
    sql_city = con.execute("""
        SELECT city, SUM(gmv - refund_gmv) AS net_gmv
        FROM clean_orders WHERE is_since_launch GROUP BY city
    """).fetchall()
    for city, net_gmv in sql_city:
        assert city_tbl.loc[city, "net_gmv"] == pytest.approx(float(net_gmv), abs=1e-3)


@pytest.mark.parametrize(
    "cities,hour_bands,weeks,exp_groups,store_id,sql_where",
    [
        (["Bengaluru"], ["night"], list(range(9, 17)), ["free_delivery", "control"], None,
         "is_since_launch AND city = 'Bengaluru' AND hour_band = 'night'"),
        (["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"], ["night"], list(range(9, 17)), ["free_delivery"], None,
         "is_since_launch AND hour_band = 'night' AND experiment_group = 'free_delivery'"),
        (["Hyderabad"], ["night"], [12], ["control"], None,
         "week_num = 12 AND city = 'Hyderabad' AND hour_band = 'night' AND experiment_group = 'control'"),
        (["Bengaluru"], ["night"], list(range(9, 17)), ["free_delivery", "control"], "SBEN00",
         "is_since_launch AND store_id = 'SBEN00' AND hour_band = 'night'"),
        (["Mumbai"], ["day"], list(range(1, 17)), ["free_delivery", "control"], None,
         "city = 'Mumbai' AND hour_band = 'day'"),
    ],
)
def test_filtered_slices_match_sql_and_preserve_allocated_store_cost(
    orders_df, con, cities, hour_bands, weeks, exp_groups, store_id, sql_where
):
    """Filtered KPIs and pre-allocated store costs must match SQL identically."""
    sub = filter_orders(
        orders_df,
        cities=cities,
        hour_bands=hour_bands,
        weeks=weeks,
        experiment_groups=exp_groups,
        store_id=store_id,
    )
    k = compute_kpis(sub, scenario="primary")

    sql_row = con.execute(f"""
        SELECT
            COUNT(*),
            SUM(gmv),
            SUM(gmv - refund_gmv),
            SUM(allocated_night_store_cost),
            AVG(cm_after_store_primary),
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END),
            100.0 * SUM(CASE WHEN cust_ord >= 2 THEN 1 ELSE 0 END) / COUNT(*)
        FROM (
            SELECT *,
                   COUNT(*) OVER (PARTITION BY customer_id) AS cust_ord
            FROM fact_order_economics
            WHERE {sql_where}
        )
    """).fetchone()

    # Exact SQL distinct-customer repeat rate check
    sql_rep = con.execute(f"""
        SELECT 100.0 * SUM(CASE WHEN c >= 2 THEN 1 ELSE 0 END) / COUNT(*)
        FROM (
            SELECT customer_id, COUNT(*) AS c
            FROM fact_order_economics
            WHERE {sql_where}
            GROUP BY customer_id
        )
    """).fetchone()[0]

    assert k["orders"] == sql_row[0]
    assert k["gross_gmv"] == pytest.approx(float(sql_row[1]), abs=1e-3)
    assert k["net_gmv"] == pytest.approx(float(sql_row[2]), abs=1e-3)
    assert k["total_store_cost"] == pytest.approx(float(sql_row[3]), abs=1e-4)
    assert k["cm_after_store_per_order"] == pytest.approx(float(sql_row[4]), abs=1e-4)
    assert k["on_time_pct"] == pytest.approx(float(sql_row[5]), abs=1e-4)
    assert k["repeat_rate_pct"] == pytest.approx(float(sql_rep), abs=1e-4)


def test_store_cost_per_order_invariant_across_experiment_filter(orders_df):
    """Filtering night orders by experiment_group must not change any individual order's store cost."""
    post_night = filter_orders(orders_df, hour_bands=["night"], weeks=list(range(9, 17)))
    treat_night = filter_orders(post_night, experiment_groups=["free_delivery"])
    ctrl_night = filter_orders(post_night, experiment_groups=["control"])

    orig_map = post_night.set_index("order_id")["allocated_night_store_cost"]
    assert (treat_night.set_index("order_id")["allocated_night_store_cost"] == orig_map.loc[treat_night["order_id"]]).all()
    assert (ctrl_night.set_index("order_id")["allocated_night_store_cost"] == orig_map.loc[ctrl_night["order_id"]]).all()
    assert (
        treat_night["allocated_night_store_cost"].sum() + ctrl_night["allocated_night_store_cost"].sum()
        == pytest.approx(896 * 2300.0, abs=1e-4)
    )


def test_streamlit_app_smoke_test():
    """Verify app/streamlit_app.py renders with zero exceptions using AppTest."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0, f"App raised exceptions: {at.exception}"
