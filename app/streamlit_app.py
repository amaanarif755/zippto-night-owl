"""Zippto Night Owl — 5-Tab Executive Decision & Analytics App (ui-polish branch).

Stage 1 redesign:
- No sidebar; filters live only inside the Dashboard tab.
- Built-in Streamlit components preferred (st.pills, st.segmented_control,
  st.popover, st.metric border=True, st.container border=True, st.dataframe row select).
- One shared Plotly template (app/charts.py) and zero raw/duckdb runtime dependency.
"""

from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.charts import (  # noqa: E402
    C_DAY,
    C_GAIN,
    C_LOSS,
    C_NEUTRAL,
    C_NIGHT,
    C_TEXT,
    PLOTLY_CONFIG,
    apply_chart_theme,
    make_4a_ci_chart,
    make_hourly_margin_chart,
    make_hourly_orders_chart,
    make_margin_bridge,
    make_margin_by_city,
    make_store_density_chart,
    make_weekday_heatmap,
    make_weekly_lift_chart,
)
from app.metrics import (  # noqa: E402
    PROC,
    SCENARIO_LABELS,
    compute_kpis,
    explain_empty_filter,
    filter_orders,
    format_inr_compact,
    format_inr_indian,
    load_dashboard_orders,
    load_simulator_arms,
    load_store_nights,
    order_margin_breakdown,
    simulate_night_results,
    store_night_breakeven_df,
    summarize_by_group,
)

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Minimal CSS only for what .streamlit/config.toml cannot express:
# type scale (28/20/16px), 8px spacing rhythm, tabular numbers, no sidebar,
# and responsive 6/3/2 metric grid.
st.markdown(
    """
    <style>
    [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; max-width: 1320px; }
    .app-title { font-size: 28px; font-weight: 700; color: #0F172A; line-height: 1.2; margin: 0; }
    .app-sub { font-size: 14px; color: #64748B; margin: 4px 0 12px 0; }
    .section-head { font-size: 20px; font-weight: 700; color: #0F172A; margin: 16px 0 8px 0; line-height: 1.3; }
    .chart-title { font-size: 16px; font-weight: 600; color: #0F172A; margin: 12px 0 4px 0; line-height: 1.3; }
    .chart-caption { font-size: 13px; color: #475569; margin: -6px 0 12px 0; line-height: 1.4; }
    .body-text { font-size: 16px; color: #0F172A; line-height: 1.5; }
    [data-testid="stTabs"] [role="tablist"] { overflow: visible !important; flex-wrap: nowrap !important; }
    [data-testid="stTabs"] button[aria-label*="scroll" i] { display: none !important; }
    [data-testid="stMetric"] { height: 100%; }
    [data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; font-size: 22px !important; }
    [data-testid="stMetricLabel"] p {
        font-size: 13px !important; color: #475569 !important;
        white-space: normal !important; overflow-wrap: break-word !important; line-height: 1.25 !important;
    }
    [data-testid="stMetricLabel"] div[data-testid="stMarkdownContainer"] {
        overflow: visible !important; text-overflow: unset !important; white-space: normal !important;
    }
    [data-testid="stMetricLabel"] label, [data-testid="stMetricLabel"] > div {
        white-space: normal !important; overflow: visible !important; text-overflow: unset !important;
    }
    [data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }
    /* Responsive 2-per-row metric cards on phones (390px) */
    @media (max-width: 900px) {
        .block-container { padding-left: 16px; padding-right: 16px; }
    }
    @media (max-width: 600px) {
        .block-container { padding-top: 2.9rem; padding-left: 12px; padding-right: 12px; }
        .app-title { font-size: 24px; }
        .chart-title { font-size: 15px; }
        [data-testid="stMetricValue"] { font-size: 19px !important; }
        [data-testid="stMetricLabel"] p { font-size: 12px !important; }
        [data-testid="stTabs"] [role="tablist"] { gap: 10px !important; }
        [data-testid="stTabs"] [role="tab"] p { font-size: 12.5px !important; }
        [data-testid="stTabs"] [role="tab"] { padding-left: 0 !important; padding-right: 0 !important; }
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
            display: grid !important;
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 8px !important;
        }
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
            width: 100% !important;
            min-width: 0 !important;
            flex: unset !important;
        }
    }
    .dec-headline { font-size: 22px; font-weight: 700; color: #0F172A; line-height: 1.25; margin: 4px 0 4px 0; }
    .dec-sub { font-size: 16px; color: #B91C1C; font-weight: 600; margin: 0 0 12px 0; }
    .proj-pill {
        display: inline-block; background: #FEF3C7; color: #92400E; font-size: 12px;
        font-weight: 700; padding: 1px 6px; border-radius: 4px; border: 1px solid #B45309;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def get_orders() -> pd.DataFrame:
    return load_dashboard_orders()


@st.cache_data(show_spinner=False)
def get_store_nights() -> pd.DataFrame:
    return load_store_nights()


@st.cache_data(show_spinner=False)
def get_sim_arms() -> pd.DataFrame:
    return load_simulator_arms()


@st.cache_data(show_spinner=False)
def get_refs() -> dict:
    memo_pdf = ROOT / "report" / "cfo_memo.pdf"
    rep_pdf = ROOT / "report" / "zippto_night_owl_report.pdf"
    return {
        "m2_city_hb": pd.read_csv(PROC / "m2_by_city_hour_band.csv"),
        "m3": json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8")),
        "m4_sum": json.loads((PROC / "m4_experiment_summary.json").read_text(encoding="utf-8")),
        "m4_itt": pd.read_csv(PROC / "m4_itt_results.csv"),
        "m4_bal": pd.read_csv(PROC / "m4_randomisation_balance.csv"),
        "m4_aov": pd.read_csv(PROC / "m4_aov_conditional.csv"),
        "m4_wk": pd.read_csv(PROC / "m4_weekly_novelty.csv"),
        "m4_city": pd.read_csv(PROC / "m4_city_exploratory.csv"),
        "cleaning_log": pd.read_csv(PROC / "cleaning_log.csv"),
        "bonus_4a": json.loads((PROC / "bonus_4a_spillover.json").read_text(encoding="utf-8")) if (PROC / "bonus_4a_spillover.json").exists() else None,
        "bonus_4a_table": pd.read_csv(PROC / "bonus_4a_table.csv") if (PROC / "bonus_4a_table.csv").exists() else None,
        "memo_pdf": memo_pdf.read_bytes() if memo_pdf.exists() else None,
        "report_pdf": rep_pdf.read_bytes() if rep_pdf.exists() else None,
    }


def render_chart(fig: go.Figure, title: str, caption: str, key: str | None = None) -> None:
    st.markdown(f"<div class='chart-title'>{title}</div>", unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=key)
    st.markdown(f"<div class='chart-caption'>{caption}</div>", unsafe_allow_html=True)


def fmt_p(p: float) -> str:
    return "<0.0001" if p < 0.0001 else f"{p:.4f}"


orders_all = get_orders()
store_nights_all = get_store_nights()
sim_arms_df = get_sim_arms()
refs = get_refs()
all_cities = sorted(orders_all["city"].unique().tolist())

# Initialize filter & drill-down state once
defaults = {
    "flt_cities": all_cities,
    "flt_band": "All",
    "flt_group": "All",
    "flt_weeks": (9, 16),
    "flt_refund": "primary",
    "drill_city": None,
    "drill_store": None,
    "drill_order_id": None,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


def reset_filters() -> None:
    st.session_state["flt_cities"] = list(all_cities)
    st.session_state["flt_band"] = "All"
    st.session_state["flt_group"] = "All"
    st.session_state["flt_weeks"] = (9, 16)
    st.session_state["flt_refund"] = "primary"
    st.session_state["drill_city"] = None
    st.session_state["drill_store"] = None
    st.session_state["drill_order_id"] = None


# ---------------------------------------------------------------------------
# Small consistent header on every tab
# ---------------------------------------------------------------------------
st.markdown("<h1 class='app-title'>Zippto Night Owl</h1>", unsafe_allow_html=True)
st.markdown(
    "<div class='app-sub'>Night = 00:00–04:00 IST, 28 Sep to 22 Nov 2026</div>",
    unsafe_allow_html=True,
)

# Five short plain-English tabs (sentence case)
tab_decision, tab_dashboard, tab_experiment, tab_simulator, tab_data = st.tabs([
    "Decision",
    "Dashboard",
    "Experiment",
    "Simulator",
    "Answers and data",
])

# Precompute unfiltered post-launch snapshot for Decision tab
post_all = orders_all[orders_all["is_since_launch"]]
night_all = compute_kpis(post_all[post_all["is_night"]], scenario="primary")
itt_idx = refs["m4_itt"].set_index("metric")
wk_df = refs["m4_wk"]
wk8 = wk_df[wk_df["post_week_num"] == 8].iloc[0]

# ===========================================================================
# TAB 1: DECISION (Stage 2 — 30-second executive page)
# ===========================================================================
with tab_decision:
    # Compute plan run-rate projections strictly from committed simulator data
    plan_st = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    full_ret = {c: 1.0 for c in plan_st}
    plan_prim_l = float(simulate_night_results(sim_arms_df, 25, plan_st, full_ret, 58.0, "none")["net_result_lakh"].sum())
    plan_r22_l = float(simulate_night_results(sim_arms_df, 25, plan_st, full_ret, 58.0, "22%")["net_result_lakh"].sum())
    plan_full_l = float(simulate_night_results(sim_arms_df, 25, plan_st, full_ret, 58.0, "full")["net_result_lakh"].sum())
    today_full_l = float(compute_kpis(post_all[post_all["is_night"]], scenario="ref100")["total_cm_after_store"] / 1e5)

    # 1. Headline (<= 2 lines) + supporting line
    st.markdown(
        f"<div class='dec-headline'>Night delivery lost {format_inr_compact(abs(night_all['total_cm_after_store']))} "
        f"in 8 weeks. End free night delivery.</div>"
        f"<div class='dec-sub'>{format_inr_indian(night_all['cm_after_store_per_order'], 2)} per night order "
        f"({night_all['orders']:,} orders across 896 store-nights)</div>",
        unsafe_allow_html=True,
    )

    # 2. Four headline metric cards (visible above the fold at 1440x900)
    dc1, dc2, dc3, dc4 = st.columns(4)
    dc1.metric(
        "Margin before store cost",
        format_inr_indian(night_all["cm_before_store_per_order"], 2, plus=True),
        border=True,
        help="22% of goods minus discount, plus fee, minus rider and packaging. Positive in all 4 cities.",
    )
    dc2.metric(
        "Store cost per order",
        format_inr_indian(night_all["avg_store_cost"], 2),
        border=True,
        help="₹2,300 per store-night spread over delivered night orders.",
    )
    dc3.metric(
        "Free delivery: margin per user",
        format_inr_indian(float(itt_idx.loc["total_cm_primary", "diff"]), 2, plus=True),
        border=True,
        help="Difference in total margin per assigned user, before store cost and refunds, across all 42,000 assigned users (p = 0.0204).",
    )
    dc4.metric(
        "Week 8 order lift",
        f"{wk8['lift_pct']:+.2f}%",
        border=True,
        help=f"No measurable lift. Likely range (95%): {wk8['lift_ci_low']:+.1f}% to {wk8['lift_ci_high']:+.1f}%.",
    )

    # 3. Margin bridge and weekly lift side by side (stacked on phone)
    c1, c2 = st.columns(2)
    with c1:
        fig_w, t_w, cap_w = make_margin_bridge(post_all, "night", "primary", height=300)
        render_chart(fig_w, t_w, cap_w, key="dec_bridge_night")
    with c2:
        fig_l, t_l, cap_l = make_weekly_lift_chart(wk_df, height=300)
        render_chart(fig_l, t_l, cap_l, key="dec_weekly_lift")

    # 4. Store density grouped by city (night colour, break-even marker, gap once per city)
    be_df = store_night_breakeven_df(store_nights_all, refs["m2_city_hb"], scenario="primary")
    fig_s, t_s, cap_s = make_store_density_chart(be_df, height=450)
    render_chart(fig_s, t_s, cap_s, key="dec_store_density")

    # 5. What we should do (PROJECTION)
    with st.container(border=True):
        st.markdown("**What we should do** &nbsp;<span class='proj-pill'>PROJECTION</span>", unsafe_allow_html=True)
        st.markdown(
            "1. **Restore the ₹25 night fee** in all 4 cities now.\n"
            "2. **Run a 2-week fee-only baseline** with every city at 4 stores.\n"
            "3. **Then trial 2 night stores** in Gurugram and Hyderabad for 6 weeks. Bengaluru and Mumbai stay at 4.\n\n"
            f"Expected 8-week run rate: **+₹{plan_prim_l:.2f} lakh** (primary), "
            f"**+₹{plan_r22_l:.2f} lakh** (22% refund), and **−₹{abs(plan_full_l):.2f} lakh** at full refund write-off "
            f"(vs −₹{abs(today_full_l):.2f} lakh today on the same basis)."
        )

    # 6. When to stop & What we do not know
    p1, p2 = st.columns(2)
    with p1:
        with st.container(border=True):
            st.markdown("**When to stop**")
            st.markdown(
                "- Close a trial city if night margin after store cost stays negative over 6 weeks.\n"
                "- Or if 15-minute on-time delivery drops more than 10 points below that city's 2-week fee-only period.\n"
                "- Uses the primary margin formula unless Finance confirms a different refund cost."
            )
    with p2:
        with st.container(border=True):
            st.markdown("**What we do not know**")
            st.markdown(
                "- Which 2 stores to keep in Gurugram and Hyderabad (we lack store location and distance data).\n"
                "- How many orders and rider costs survive after cutting stores (untested).\n"
                "- Whether 8 weeks is long enough to see lasting customer habit."
            )

    # 7. Download buttons
    dl1, dl2, _ = st.columns([1.2, 1.4, 2.4])
    if refs["memo_pdf"]:
        dl1.download_button("Download memo", data=refs["memo_pdf"], file_name="zippto_cfo_memo.pdf", mime="application/pdf", type="primary", width="stretch")
    if refs["report_pdf"]:
        dl2.download_button("Download full report", data=refs["report_pdf"], file_name="zippto_night_owl_report.pdf", mime="application/pdf", width="stretch")


# ===========================================================================
# TAB 2: DASHBOARD — FULL STAGE 1 REDESIGN (filters live ONLY here)
# ===========================================================================
with tab_dashboard:
    # Filter bar inside bordered container (no sidebar!)
    with st.container(border=True):
        f_top_l, f_top_r = st.columns([2.2, 1.0])
        with f_top_l:
            sel_cities = st.pills(
                "City",
                options=all_cities,
                selection_mode="multi",
                key="flt_cities",
                wrap=True,
            ) or []
        with f_top_r:
            btn_col1, btn_col2 = st.columns(2)
            with btn_col1:
                with st.popover("More", width="stretch"):
                    st.radio(
                        "Refund treatment",
                        options=list(SCENARIO_LABELS.keys()),
                        format_func=lambda k: {
                            "primary": "None (primary formula)",
                            "ref22": "22% of refund amount",
                            "ref100": "Full refund amount",
                        }[k],
                        key="flt_refund",
                    )
            with btn_col2:
                st.button("Reset filters", on_click=reset_filters, width="stretch")

        f_b1, f_b2, f_b3 = st.columns([1.0, 1.2, 1.4])
        with f_b1:
            sel_band = st.segmented_control(
                "Hour band",
                options=["All", "Night", "Day"],
                selection_mode="single",
                required=True,
                key="flt_band",
            )
        with f_b2:
            sel_group = st.segmented_control(
                "Experiment group",
                options=["All", "Free delivery", "Control"],
                selection_mode="single",
                required=True,
                key="flt_group",
            )
        with f_b3:
            sel_week_range = st.slider(
                "Weeks",
                min_value=1,
                max_value=16,
                key="flt_weeks",
                help="Week 1 starts 3 Aug 2026. Night delivery launched in week 9 (28 Sep 2026).",
            )

    refund_mode = st.session_state["flt_refund"]
    band_list = ["night", "day"] if sel_band == "All" else [sel_band.lower()]
    group_list = (
        ["free_delivery", "control"]
        if sel_group == "All"
        else (["free_delivery"] if sel_group == "Free delivery" else ["control"])
    )
    sel_weeks = list(range(sel_week_range[0], sel_week_range[1] + 1))

    filtered = filter_orders(
        orders_all,
        cities=sel_cities,
        hour_bands=band_list,
        weeks=sel_weeks,
        experiment_groups=group_list,
    )

    # One plain sentence summarizing the selection
    city_txt = "All cities" if len(sel_cities) == len(all_cities) else (", ".join(sel_cities) if sel_cities else "No cities")
    band_txt = "night and day" if sel_band == "All" else sel_band.lower()
    grp_txt = "both groups" if sel_group == "All" else sel_group.lower()
    ref_txt = {"primary": "primary margin", "ref22": "22% refund cost", "ref100": "full refund cost"}[refund_mode]
    st.markdown(
        f"**Showing:** {city_txt}, {band_txt}, {grp_txt}, weeks {sel_week_range[0]}–{sel_week_range[1]} ({ref_txt}) — **{len(filtered):,} orders**."
    )
    if sel_week_range[0] <= 8:
        st.caption(
            "Before 28 Sep (week 9) nobody had free delivery yet; the experiment group filter then shows those same customers' earlier orders."
        )

    if filtered.empty:
        st.info(explain_empty_filter(sel_cities, sel_band, sel_group, sel_week_range))
        st.button("Reset filters", on_click=reset_filters, key="empty_reset")
    else:
        # Six built-in metric cards (st.metric with border=True and help tooltip)
        k = compute_kpis(filtered, scenario=refund_mode)
        m_cols = st.columns(6)
        m_cols[0].metric(
            "Orders",
            f"{k['orders']:,}",
            border=True,
            help="Delivered orders after cleaning (excludes cancelled, test, and duplicate rows).",
        )
        m_cols[1].metric(
            "Net GMV",
            format_inr_compact(k["net_gmv"]),
            border=True,
            help="Gross order value minus refunds linked to those orders.",
        )
        m_cols[2].metric(
            "Average order value",
            format_inr_indian(k["aov_gross"], 2),
            border=True,
            help="Gross GMV divided by delivered orders.",
        )
        margin_lbl = "Margin per order (night and day combined)" if sel_band == "All" else "Margin per order"
        m_cols[3].metric(
            margin_lbl,
            format_inr_indian(k["cm_after_store_per_order"], 2, plus=True),
            border=True,
            help="22% of (GMV minus discount) plus fee, minus rider, packaging, refund adjustment, and store-night share.",
        )
        m_cols[4].metric(
            "Repeat rate",
            f"{k['repeat_rate_pct']:.2f}%",
            border=True,
            help="Share of customers in this selection who placed 2 or more delivered orders.",
        )
        m_cols[5].metric(
            "On-time delivery",
            f"{k['on_time_pct']:.2f}%",
            border=True,
            help="Share delivered within promised minutes. Night promises 15 min; day promises 10 min.",
        )
        st.caption(f"Delivery promise note: {k['promise_note']}.")

        # Segmented control with three clean views
        dash_view = st.segmented_control(
            "View",
            options=["Economics", "Time", "Stores and orders"],
            default="Economics",
            selection_mode="single",
            required=True,
            key="dash_view",
            label_visibility="collapsed",
        )

        # ---- View 1: Economics ----
        if dash_view == "Economics":
            present = [b for b in ("night", "day") if b in filtered["hour_band"].unique()]
            if len(present) == 2:
                ec1, ec2 = st.columns(2)
                with ec1:
                    f_n, t_n, c_n = make_margin_bridge(filtered, "night", refund_mode, height=320)
                    render_chart(f_n, t_n, c_n, key="dash_bridge_night")
                with ec2:
                    f_d, t_d, c_d = make_margin_bridge(filtered, "day", refund_mode, height=320)
                    render_chart(f_d, t_d, c_d, key="dash_bridge_day")
            else:
                f_b, t_b, c_b = make_margin_bridge(filtered, present[0], refund_mode, height=320)
                render_chart(f_b, t_b, c_b, key=f"dash_bridge_{present[0]}")

            f_ct, t_ct, c_ct = make_margin_by_city(filtered, refund_mode, height=290)
            render_chart(f_ct, t_ct, c_ct, key="dash_margin_city")

        # ---- View 2: Time ----
        elif dash_view == "Time":
            f_ho, t_ho, c_ho = make_hourly_orders_chart(filtered, refund_mode, height=270)
            render_chart(f_ho, t_ho, c_ho, key="dash_hr_orders")
            f_hm, t_hm, c_hm = make_hourly_margin_chart(filtered, refund_mode, height=285)
            render_chart(f_hm, t_hm, c_hm, key="dash_hr_margin")
            f_wx, t_wx, c_wx = make_weekday_heatmap(filtered, height=300)
            render_chart(f_wx, t_wx, c_wx, key="dash_wx_heatmap")

        # ---- View 3: Stores and orders (City -> Store -> Order drill-down) ----
        else:
            # Keep drill state valid when top filters change
            valid_cities = sorted(filtered["city"].unique().tolist())
            if st.session_state["drill_city"] not in valid_cities:
                st.session_state["drill_city"] = None
                st.session_state["drill_store"] = None
                st.session_state["drill_order_id"] = None

            d_city = st.session_state["drill_city"]
            d_store = st.session_state["drill_store"]

            # Breadcrumb + Back button
            crumb_parts = ["All cities"]
            if d_city:
                crumb_parts.append(d_city)
            if d_store:
                crumb_parts.append(d_store)
            bc_l, bc_r = st.columns([4, 1])
            bc_l.markdown(f"**Path:** {' > '.join(crumb_parts)}")
            if d_city or d_store:
                if bc_r.button("Back", width="stretch", key="drill_back"):
                    if d_store:
                        st.session_state["drill_store"] = None
                        st.session_state["drill_order_id"] = None
                    else:
                        st.session_state["drill_city"] = None
                    st.rerun()

            if d_city is None:
                # Level 1: City table (click a row to drill down)
                st.caption("Select a city row to view its stores.")
                ct_df = summarize_by_group(filtered, ["city"], scenario=refund_mode).sort_values("net_gmv", ascending=False).reset_index(drop=True)
                ct_show = pd.DataFrame({
                    "City": ct_df["city"],
                    "Orders": ct_df["orders"],
                    "Net GMV (₹)": ct_df["net_gmv"].round(0),
                    "Average order value (₹)": ct_df["aov_gross"].round(2),
                    "Store cost (₹)": ct_df["total_store_cost"].round(0),
                    "Margin per order (₹)": ct_df["cm_post_store"].round(2),
                    "Repeat rate (%)": ct_df["repeat_rate_pct"].round(2),
                    "On-time (%)": ct_df["on_time_pct"].round(2),
                })
                evt = st.dataframe(
                    ct_show,
                    hide_index=True,
                    width="stretch",
                    on_select="rerun",
                    selection_mode="single-row",
                    key="tbl_drill_city",
                    column_config={
                        "Orders": st.column_config.NumberColumn(format="localized"),
                        "Net GMV (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "Average order value (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "Store cost (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "Margin per order (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "Repeat rate (%)": st.column_config.NumberColumn(format="%.2f%%"),
                        "On-time (%)": st.column_config.NumberColumn(format="%.2f%%"),
                    },
                )
                sel_rows = evt.selection.rows if evt and hasattr(evt, "selection") else []
                if sel_rows:
                    picked_city = ct_show.iloc[sel_rows[0]]["City"]
                    st.session_state["drill_city"] = picked_city
                    st.session_state["drill_store"] = None
                    st.session_state["drill_order_id"] = None
                    st.rerun()

            elif d_store is None:
                # Level 2: Store table for selected city (click a row to drill down)
                st.caption(f"Select a store row in {d_city} to inspect its orders.")
                c_orders = filtered[filtered["city"] == d_city]
                st_df = summarize_by_group(c_orders, ["store_id", "night_enabled"], scenario=refund_mode)
                sn_city = store_nights_all[(store_nights_all["city"] == d_city) & (store_nights_all["week_num"].isin(sel_weeks))]
                sn_agg = sn_city.groupby("store_id", as_index=False).agg(sn_cnt=("night_date_ist", "count"), sn_ord=("delivered_night_orders", "sum"))
                st_df = st_df.merge(sn_agg, on="store_id", how="left")
                st_df["ord_per_sn"] = np.where(st_df["sn_cnt"].fillna(0) > 0, st_df["sn_ord"] / st_df["sn_cnt"], np.nan)
                st_df = st_df.sort_values(["night_enabled", "store_id"], ascending=[False, True]).reset_index(drop=True)

                st_show = pd.DataFrame({
                    "Store": st_df["store_id"],
                    "Night enabled": np.where(st_df["night_enabled"], "Yes", "No"),
                    "Orders": st_df["orders"],
                    "Net GMV (₹)": st_df["net_gmv"].round(0),
                    "Store cost (₹)": st_df["total_store_cost"].round(0),
                    "Margin per order (₹)": st_df["cm_post_store"].round(2),
                    "Night orders per store-night": st_df["ord_per_sn"].round(1),
                    "On-time (%)": st_df["on_time_pct"].round(2),
                })
                evt = st.dataframe(
                    st_show,
                    hide_index=True,
                    width="stretch",
                    on_select="rerun",
                    selection_mode="single-row",
                    key="tbl_drill_store",
                    column_config={
                        "Orders": st.column_config.NumberColumn(format="localized"),
                        "Net GMV (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "Store cost (₹)": st.column_config.NumberColumn(format="₹%.0f"),
                        "Margin per order (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        "Night orders per store-night": st.column_config.NumberColumn(format="%.1f"),
                        "On-time (%)": st.column_config.NumberColumn(format="%.2f%%"),
                    },
                )
                sel_rows = evt.selection.rows if evt and hasattr(evt, "selection") else []
                if sel_rows:
                    st.session_state["drill_store"] = st_show.iloc[sel_rows[0]]["Store"]
                    st.session_state["drill_order_id"] = None
                    st.rerun()

            else:
                # Level 3: Individual orders for selected store + line-by-line margin breakdown
                s_orders = filtered[(filtered["city"] == d_city) & (filtered["store_id"] == d_store)].copy()
                if s_orders.empty:
                    st.info(f"No orders in {d_store} match the current filters. Click Back or Reset filters.")
                else:
                    sc1, sc2, sc3 = st.columns([2, 1, 1], vertical_alignment="bottom")
                    query = sc1.text_input("Find order or customer", placeholder="Enter order ID (e.g. O0236845)")
                    max_n = sc2.selectbox("Rows shown", options=[100, 250, 500], index=0)
                    if query.strip():
                        q = query.strip().upper()
                        s_orders = s_orders[
                            s_orders["order_id"].str.upper().str.contains(q, na=False)
                            | s_orders["customer_id"].str.upper().str.contains(q, na=False)
                        ]
                    cm_col = f"cm_after_store_{refund_mode}"
                    s_view = s_orders.sort_values("created_at_ist", ascending=False).head(max_n).reset_index(drop=True)
                    sc3.download_button(
                        "Download CSV",
                        data=s_orders[["order_id", "created_at_ist", "customer_id", "hour_band", "experiment_group", "gmv", "discount", "delivery_fee", "refund_gmv", "promised_minutes", "delivered_minutes", "rider_cost", "packaging_cost", "allocated_night_store_cost", cm_col]].to_csv(index=False).encode("utf-8"),
                        file_name=f"{d_store}_orders.csv",
                        mime="text/csv",
                        width="stretch",
                    )

                    st.caption(f"Select an order row to see its margin calculation line by line ({len(s_orders):,} matching orders).")
                    o_show = pd.DataFrame({
                        "Order ID": s_view["order_id"],
                        "Placed (IST)": pd.to_datetime(s_view["created_at_ist"]).dt.strftime("%d %b %H:%M"),
                        "Customer": s_view["customer_id"],
                        "Band": s_view["hour_band"].str.title(),
                        "Group": np.where(s_view["experiment_group"] == "free_delivery", "Free delivery", "Control"),
                        "Order value (₹)": s_view["gmv"].round(2),
                        "Fee (₹)": s_view["delivery_fee"].round(2),
                        "Margin per order (₹)": s_view[cm_col].round(2),
                        "On time": np.where(s_view["is_on_time"], "Yes", "No"),
                    })
                    evt = st.dataframe(
                        o_show,
                        hide_index=True,
                        width="stretch",
                        on_select="rerun",
                        selection_mode="single-row",
                        key="tbl_drill_order",
                        column_config={
                            "Order value (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "Fee (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                            "Margin per order (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                        },
                    )
                    sel_rows = evt.selection.rows if evt and hasattr(evt, "selection") else []
                    chosen_row = s_view.iloc[sel_rows[0]] if sel_rows else s_view.iloc[0]
                    with st.container(border=True):
                        st.markdown(f"**Margin calculation for order {chosen_row['order_id']}** ({chosen_row['store_id']}, {chosen_row['hour_band'].title()}, {pd.to_datetime(chosen_row['created_at_ist']).strftime('%d %b %Y %H:%M IST')})")
                        st.dataframe(order_margin_breakdown(chosen_row, scenario=refund_mode), hide_index=True, width="stretch")


# ===========================================================================
# TAB 3: EXPERIMENT (preserved content — Stage 4 redesigns this next)
# ===========================================================================
with tab_experiment:
    st.markdown(
        "**Plain verdict:** End free night delivery and restore the ₹25 fee. "
        "Free delivery lifted night orders **+14.85%** overall (0.747 vs 0.650 per user), "
        "lost **−₹7.47 per user** before store cost and refunds (p = 0.0204), "
        "and showed **no measurable lift in week 8 (−0.03%, likely range −7.1% to +7.5%)**."
    )
    fig_ex, t_ex, c_ex = make_weekly_lift_chart(wk_df, height=330)
    render_chart(fig_ex, t_ex, c_ex, key="exp_weekly_lift")

    core = ["night_converted", "night_orders", "day_orders", "total_orders", "night_cm_primary", "day_cm_primary", "total_cm_primary"]
    itt_show = refs["m4_itt"][refs["m4_itt"]["metric"].isin(core)][["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]].copy()
    itt_show["p_value"] = itt_show["p_value"].map(fmt_p)
    itt_show.columns = ["Metric (42,000 assigned users)", "Control", "Free delivery", "Difference", "Low (95%)", "High (95%)", "p-value"]
    st.dataframe(itt_show, hide_index=True, width="stretch")

    st.markdown("**City results (exploratory — not powered separately)**")
    cex = refs["m4_city"][["city", "n_control", "n_treat", "night_orders_lift_pct", "night_orders_lift_ci_low", "night_orders_lift_ci_high", "night_orders_p_raw", "night_orders_p_holm", "total_cm_diff"]].copy()
    cex["night_orders_p_raw"] = cex["night_orders_p_raw"].map(fmt_p)
    cex["night_orders_p_holm"] = cex["night_orders_p_holm"].map(fmt_p)
    cex["total_cm_diff"] = cex["total_cm_diff"].map(lambda v: format_inr_indian(v, 2, plus=True))
    cex.columns = ["City", "Control users", "Free delivery users", "Night lift (%)", "Low (%)", "High (%)", "p (raw)", "p (adjusted)", "Total margin diff"]
    st.dataframe(cex, hide_index=True, width="stretch")

    # ---- Bonus 4A: Daytime order spillover ----
    b4a = refs["bonus_4a"]
    if b4a:
        st.divider()
        st.markdown("<div class='section-head'>Do night users order more during the day? (Bonus 4A)</div>", unsafe_allow_html=True)
        r4 = b4a["randomised_itt"]
        m4 = b4a["matched_did_att"]
        u4 = b4a["universe"]
        pt4 = m4["pre_trend_check"]
        st.markdown(
            f"**1. Randomised evidence (causal):** Free-delivery users placed **{r4['treat_mean']:.4f}** day orders "
            f"vs **{r4['control_mean']:.4f}** for control — a difference of **{r4['diff']:+.4f} day orders/user** "
            f"({r4['lift_pct']:+.2f}%, likely range 95%: **[{r4['ci_low']:+.4f}, {r4['ci_high']:+.4f}]**, p = {fmt_p(r4['p_value'])}). "
            "No clear change in daytime orders.\n\n"
            f"**2. Matched comparison (observational — does not prove cause):** Across **{u4['strata_matched']}** of "
            f"{u4['total_strata_city_x_pre_day']} exact (city, pre-launch day orders) strata "
            f"(**{u4['night_users_matched']:,}** of {u4['night_users_all']:,} night users matched, {u4['night_match_rate_pct']:.2f}%; "
            f"**{u4['non_night_users_matched']:,}** non-night users), both groups averaged **{m4['pre_day_mean_both']:.4f}** "
            f"pre-launch day orders. Post-launch, night users averaged **{m4['post_day_mean_night_users']:.4f}** ({m4['delta_night_users']:+.4f}) "
            f"vs **{m4['post_day_mean_non_night_users']:.4f}** ({m4['delta_non_night_users']:+.4f}) for matched non-night users — "
            f"a difference-in-differences of **{m4['did_estimate']:+.4f} day orders/user** "
            f"(95% CI: **[{m4['ci_low']:+.4f}, {m4['ci_high']:+.4f}]**, p = {fmt_p(m4['p_value'])})."
        )
        fig_4a, t_4a, c_4a = make_4a_ci_chart(b4a, height=250)
        render_chart(fig_4a, t_4a, c_4a, key="exp_bonus_4a_ci")
        st.caption(
            f"**Observational caveat:** {b4a['caveat']} "
            f"Pre-launch trend check (W5–W8 minus W1–W4): {pt4['diff']:+.4f} orders/user "
            f"(95% CI: [{pt4['ci_low']:+.4f}, {pt4['ci_high']:+.4f}], p = {fmt_p(pt4['p_value'])})."
        )
        if refs["bonus_4a_table"] is not None:
            t4 = refs["bonus_4a_table"].copy()
            t4["p_value"] = t4["p_value"].map(fmt_p)
            t4.columns = ["Comparison", "Evidence type", "Users compared", "Estimate (orders/user)", "Low (95%)", "High (95%)", "p-value"]
            st.dataframe(t4, hide_index=True, width="stretch")


# ===========================================================================
# TAB 4: SIMULATOR (preserved verified logic — Stage 3 redesigns layout next)
# ===========================================================================
with tab_simulator:
    st.info("PROJECTION — only ₹25 and ₹0 were tested; store cuts, order retention, and rider-cost changes are assumptions.")
    st.markdown("**Formula:** `orders × retained × (margin before store cost − extra rider cost − refund cost) − (2,300 × 56 × stores)`")
    sc1, sc2, sc3 = st.columns(3)
    sim_fee = sc1.radio("Fee scenario", options=[25, 0], horizontal=True, format_func=lambda v: f"₹{v} (control)" if v == 25 else "₹0 (free delivery)")
    sim_refund = sc2.radio("Refund cost", options=["none", "22%", "full"], horizontal=True, format_func=lambda k: {"none": "No refund cost", "22%": "22% of refund", "full": "Full (100%)"}[k])
    sim_rider = sc3.slider("Rider cost per night order (₹)", 50, 75, 58, 1)

    sim_cities = sorted(sim_arms_df["city"].unique().tolist())
    default_st = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    cols_s = st.columns(len(sim_cities))
    st_map, ret_map = {}, {}
    for ui, city in zip(cols_s, sim_cities):
        with ui:
            st_map[city] = st.slider(f"{city} stores", 1, 4, default_st.get(city, 4), 1, key=f"sim_st_{city}")
            ret_map[city] = st.slider(f"{city} retained (%)", 50, 100, 100, 1, key=f"sim_ret_{city}") / 100.0

    sim_df = simulate_night_results(sim_arms_df, sim_fee, st_map, ret_map, float(sim_rider), sim_refund)
    tot = float(sim_df["net_result_8wk"].sum())
    refund_lbl = {"none": "no refund cost", "22%": "22% refund", "full": "full refund"}[sim_refund]
    st.metric("Total 8-week result (PROJECTION)", format_inr_compact(tot, plus=True), border=True)

    fig_sim = go.Figure(go.Bar(
        x=sim_df["city"], y=sim_df["net_result_lakh"],
        marker_color=[C_GAIN if v >= 0 else C_LOSS for v in sim_df["net_result_lakh"]],
        text=[f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.2f}L" for v in sim_df["net_result_lakh"]],
        textposition="outside", textfont=dict(size=12, color=C_TEXT),
    ))
    fig_sim.add_hline(y=0, line_color=C_TEXT, line_width=1)
    apply_chart_theme(fig_sim, y_title="8-week result (₹ lakh)", height=300, show_legend=False)
    fig_sim.update_yaxes(range=[min(-2.5, float(sim_df["net_result_lakh"].min()) - 0.8), max(2.0, float(sim_df["net_result_lakh"].max()) + 0.8)])
    render_chart(fig_sim, f"Projection: {format_inr_compact(tot, plus=True)} (₹{sim_fee} fee, {refund_lbl}, ₹{sim_rider} rider)", "Values above zero are profit; below zero are losses.", key="sim_city_bar")


# ===========================================================================
# TAB 5: ANSWERS AND DATA (preserved verified content — Stage 4 polishes next)
# ===========================================================================
with tab_data:
    st.markdown("<div class='section-head'>The 12 business questions</div>", unsafe_allow_html=True)
    for item in refs["m3"]:
        df_q = pd.DataFrame(item["result"]).copy()
        if item["id"] == "Q12" and "pct_lift_vs_control" in df_q.columns:
            df_q["pct_lift_vs_control"] = df_q.apply(lambda r: "" if r["experiment_group"] == "control" else f"{float(r['pct_lift_vs_control']):+.2f}%", axis=1)
        for c in ("duplicates_removed_total", "test_duplicates", "non_test_duplicates", "night_orders", "on_time_orders", "repeat_night_customers"):
            if c in df_q.columns:
                df_q[c] = df_q[c].astype(int)
        with st.expander(f"{item['id']}: {item['question']}"):
            st.dataframe(df_q, hide_index=True, width="stretch")
            st.code(item["sql"], language="sql")

    st.markdown("<div class='section-head'>Data quality summary</div>", unsafe_allow_html=True)
    st.dataframe(refs["cleaning_log"], hide_index=True, width="stretch")
    st.markdown(
        "- **City spellings:** 102,359 raw rows standardized from 13 spellings to 4 canonical cities.\n"
        "- **Blank delivered minutes:** 18,921 raw blanks are all cancelled (8,793) or refunded (10,128) rows; zero delivered rows are blank.\n"
        "- **AI judgment:** Built with Antigravity, cross-checked by Claude. Both initially reported 17,469 night/day flips due to arbitrary duplicate order; fixed app-first SQL gave 17,377."
    )
