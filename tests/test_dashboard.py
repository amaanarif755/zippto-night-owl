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
    explain_empty_filter,
    filter_orders,
    format_inr_compact,
    format_inr_indian,
    load_dashboard_orders,
    load_store_nights,
    order_margin_breakdown,
    store_night_breakeven_df,
    summarize_by_group,
    weekday_hour_matrix,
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
                if "data/raw" in node.value and "not required" not in node.value.lower() and "zero dependency" not in node.value.lower() and "no data/raw/" not in node.value.lower():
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


def test_phase2_indian_currency_formatting():
    assert format_inr_indian(2_060_800) == "₹20,60,800"
    assert format_inr_indian(-631_513) == "−₹6,31,513"
    assert format_inr_indian(48.71, decimals=2, plus=True) == "+₹48.71"
    assert format_inr_compact(13_600_000) == "₹1.36 Cr"
    assert format_inr_compact(-631_513) == "−₹6.32 lakh"


def test_phase2_heatmap_and_store_breakeven_helpers(orders_df):
    post = orders_df[orders_df["is_since_launch"]]
    mat = weekday_hour_matrix(post)
    assert mat.shape == (7, 24)
    assert int(mat.to_numpy().sum()) == 173_726

    # Empty heatmap safe
    empty_mat = weekday_hour_matrix(post.iloc[0:0])
    assert empty_mat.shape == (7, 24)
    assert int(empty_mat.to_numpy().sum()) == 0

    # All 16 night-enabled stores sum to 29,343 night orders
    import pandas as pd

    sn = load_store_nights()
    m2_city_hb = pd.read_csv(ROOT / "data" / "processed" / "m2_by_city_hour_band.csv")
    be = store_night_breakeven_df(sn, m2_city_hb, scenario="primary")
    assert len(be) == 16
    assert int(be["night_orders"].sum()) == 29_343


def test_phase2_empty_filter_state_no_crash():
    """Selecting weeks 1-8 + Night in the Dashboard filter bar must explain why with 0 exceptions."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    # Set weeks slider to pre-launch (1, 8) and hour band to Night (no sidebar in Stage 1)
    at.slider(key="flt_weeks").set_value((1, 8))
    at.segmented_control(key="flt_band").set_value("Night")
    at.run()
    assert len(at.exception) == 0, f"Empty filter state crashed: {at.exception}"
    assert any("week 9" in info.value.lower() for info in at.info)


def test_phase2_single_colour_system_and_no_pie_or_dual_axis():
    txt = (ROOT / "app" / "charts.py").read_text(encoding="utf-8")
    for hex_c in ("#3730A3", "#B45309", "#0F766E", "#B91C1C", "#64748B"):
        assert hex_c in txt
    assert "go.Pie" not in txt and "px.pie" not in txt
    assert "overlaying=" not in txt, "No dual-axis charts allowed"


def test_stage1_five_tabs_no_sidebar_and_line_by_line_margin(orders_df):
    from streamlit.testing.v1 import AppTest

    app_src = (ROOT / "app" / "streamlit_app.py").read_text(encoding="utf-8")
    assert "st.sidebar" not in app_src, "Sidebar must be removed in Stage 1"

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    assert [t.label for t in at.tabs] == [
        "Decision", "Dashboard", "Experiment", "Simulator", "Answers and data"
    ]

    # Verify Night filter produces exact 29,343 orders and -₹21.52 margin per order
    at.segmented_control(key="flt_band").set_value("Night")
    at.run()
    assert len(at.exception) == 0
    metric_map = {m.label: m.value for m in at.metric}
    assert metric_map["Orders"] == "29,343"
    assert metric_map["Margin per order"] == "−₹21.52"

    # Line-by-line order margin helper reconciles with order CM
    one_night = orders_df[orders_df["is_since_launch"] & orders_df["is_night"]].iloc[0]
    bd = order_margin_breakdown(one_night, scenario="primary")
    assert bd.iloc[-1]["Line item"] == "Margin per order"
    assert bd.iloc[-1]["Amount"] == format_inr_indian(one_night["cm_after_store_primary"], 2, plus=True)
    assert "No city is selected" in explain_empty_filter([], "All", "All", (9, 16))


def test_stage1_fixes_and_stage2_decision_charts(orders_df):
    """Verify separate night/day city bars, 1-decimal waterfall, Day caption, and combined label."""
    from streamlit.testing.v1 import AppTest
    from app.charts import make_margin_bridge, make_margin_by_city

    post = orders_df[orders_df["is_since_launch"]]

    # 1. Margin by city separates night and day with exact night values
    fig_c, title_c, _ = make_margin_by_city(post, "primary")
    assert len(fig_c.data) == 2
    by_name = {tr.name: dict(zip(tr.y, [round(float(v), 2) for v in tr.x])) for tr in fig_c.data}
    assert by_name["Night (00–04)"] == {
        "Bengaluru": -1.77,
        "Mumbai": -9.41,
        "Gurugram": -50.65,
        "Hyderabad": -52.14,
    }
    assert all(v > 0 for v in by_name["Day (04–24)"].values())
    assert "loses money at night" in title_c.lower()
    assert "at least +₹96.98 by day" in title_c

    # 1b. Filtered slices also show exact 2-decimal minimums (never rounded up)
    from app.charts import make_hourly_margin_chart

    _, title_hr_all, _ = make_hourly_margin_chart(post, "primary")
    assert "at least +₹89.63" in title_hr_all
    assert "₹90 or more" not in title_hr_all

    blr_ctrl = post[(post["city"] == "Bengaluru") & (post["experiment_group"] == "control")]
    _, title_c_sub, _ = make_margin_by_city(blr_ctrl, "primary")
    blr_ctrl_day_min = float(
        summarize_by_group(blr_ctrl[blr_ctrl["hour_band"] == "day"], ["city"], scenario="primary")["cm_post_store"].min()
    )
    assert f"at least {format_inr_indian(blr_ctrl_day_min, 2, plus=True)} by day" in title_c_sub
    assert "positive at night" in title_c_sub.lower()

    _, title_hr_sub, _ = make_hourly_margin_chart(blr_ctrl, "primary")
    blr_ctrl_hr_min = float(
        summarize_by_group(blr_ctrl[blr_ctrl["hour_band"] == "day"], ["order_hour"], scenario="primary")["cm_post_store"].min()
    )
    assert f"at least {format_inr_indian(blr_ctrl_hr_min, 2, plus=True)}" in title_hr_sub

    # 2. Waterfall labels show 1 decimal; Day caption exact wording
    fig_n, _, _ = make_margin_bridge(post, "night", "primary")
    assert list(fig_n.data[0].text) == ["+₹102.1", "+₹11.6", "−₹58.0", "−₹7.0", "−₹70.2", "−₹21.5"]
    _, _, cap_d = make_margin_bridge(post, "day", "primary")
    assert cap_d.startswith("Day orders carry no night store cost.")

    # 3. Default All hour band labels margin card "Margin per order (night and day combined)"
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    labels = [m.label for m in at.metric]
    assert "Margin per order (night and day combined)" in labels
    # Decision tab cards + values
    dec_map = {m.label: m.value for m in at.metric}
    assert dec_map["Margin before store cost"] == "+₹48.71"
    assert dec_map["Store cost per order"] == "₹70.23"
    assert dec_map["Free delivery: margin per user"] == "−₹7.47"
    assert dec_map["Week 8 order lift"] == "-0.03%"
    # Verify help text explicitly says before store cost and refunds
    fd_metric = next(m for m in at.metric if m.label == "Free delivery: margin per user")
    assert "before store cost and refunds" in (fd_metric.help or "").lower()
    # Verify "What we should do" steps match approved wording
    all_md = "\n".join(el.value for el in at.markdown)
    assert "Restore the ₹25 night fee" in all_md
    assert "Run a 2-week fee-only baseline" in all_md
    assert "every city at 4 stores" in all_md
    assert "Bengaluru and Mumbai stay at 4." in all_md


