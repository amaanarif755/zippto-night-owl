"""Zippto Night Owl — M5 Interactive Executive Dashboard (Streamlit).

Runs 100% from small committed files in data/processed/ (no data/raw/ or .duckdb).
Night store cost (INR 2,300/store-night) is pre-allocated to each order in SQL
BEFORE any filter is applied, so filters never distort an order's cost.
"""

from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Ensure repo root is importable when launched via `streamlit run app/streamlit_app.py`
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.metrics import (  # noqa: E402
    PROC,
    SCENARIO_LABELS,
    compute_kpis,
    filter_orders,
    load_dashboard_orders,
    load_store_nights,
    summarize_by_group,
)

# ---------------------------------------------------------------------------
# Page setup & minimal executive styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics & Experiment",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2.2rem; max-width: 1400px; }
    .decision-banner {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        color: #F8FAFC;
        border-radius: 12px;
        padding: 1.15rem 1.4rem;
        margin-bottom: 1.1rem;
        border-left: 5px solid #0D9488;
    }
    .decision-banner .kicker {
        font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase;
        color: #5EEAD4; font-weight: 700; margin-bottom: 0.25rem;
    }
    .decision-banner .headline {
        font-size: 1.15rem; font-weight: 700; margin-bottom: 0.3rem;
    }
    .decision-banner .sub {
        font-size: 0.88rem; color: #CBD5E1; line-height: 1.45;
    }
    .kpi-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 0.85rem 1rem; height: 100%;
    }
    .kpi-label {
        font-size: 0.75rem; font-weight: 600; text-transform: uppercase;
        letter-spacing: 0.04em; color: #64748B; margin-bottom: 0.25rem;
    }
    .kpi-value {
        font-size: 1.45rem; font-weight: 700; color: #0F172A; line-height: 1.2;
        font-variant-numeric: tabular-nums;
    }
    .kpi-value.neg { color: #DC2626; }
    .kpi-value.pos { color: #059669; }
    .kpi-sub { font-size: 0.76rem; color: #475569; margin-top: 0.25rem; line-height: 1.3; }
    .sla-note {
        font-size: 0.75rem; background: #FFFBEB; color: #92400E;
        border: 1px solid #FDE68A; border-radius: 6px; padding: 0.35rem 0.6rem;
        margin-top: 0.35rem;
    }
    .badge-exploratory {
        display: inline-block; background: #FEF3C7; color: #92400E;
        font-size: 0.7rem; font-weight: 700; padding: 0.15rem 0.5rem;
        border-radius: 999px; border: 1px solid #F59E0B; letter-spacing: 0.04em;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Color tokens
C_NIGHT = "#4338CA"
C_DAY = "#0D9488"
C_LOSS = "#DC2626"
C_PROFIT = "#059669"
C_SLATE = "#64748B"


def fmt_inr(val: float, decimals: int = 2) -> str:
    if pd.isna(val):
        return "—"
    sign = "-" if val < 0 else ""
    av = abs(val)
    if decimals == 0:
        return f"{sign}₹{av:,.0f}"
    return f"{sign}₹{av:,.{decimals}f}"


def fmt_inr_compact(val: float) -> str:
    if pd.isna(val):
        return "—"
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"


def kpi_card_html(label: str, value: str, sub: str = "", cls: str = "") -> str:
    val_cls = f"kpi-value {cls}".strip()
    return (
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>{label}</div>"
        f"<div class='{val_cls}'>{value}</div>"
        f"<div class='kpi-sub'>{sub}</div>"
        f"</div>"
    )


@st.cache_data(show_spinner=False)
def get_orders() -> pd.DataFrame:
    return load_dashboard_orders()


@st.cache_data(show_spinner=False)
def get_store_nights() -> pd.DataFrame:
    return load_store_nights()


@st.cache_data(show_spinner=False)
def get_reference_artifacts() -> dict:
    return {
        "m4_summary": json.loads((PROC / "m4_experiment_summary.json").read_text(encoding="utf-8")),
        "m4_itt": pd.read_csv(PROC / "m4_itt_results.csv"),
        "m4_balance": pd.read_csv(PROC / "m4_randomisation_balance.csv"),
        "m4_city_mix": pd.read_csv(PROC / "m4_randomisation_city_mix.csv"),
        "m4_aov": pd.read_csv(PROC / "m4_aov_conditional.csv"),
        "m4_weekly": pd.read_csv(PROC / "m4_weekly_novelty.csv"),
        "m4_phases": pd.read_csv(PROC / "m4_novelty_phases.csv"),
        "m4_city": pd.read_csv(PROC / "m4_city_exploratory.csv"),
        "m3_answers": json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8")),
        "cleaning_log": pd.read_csv(PROC / "cleaning_log.csv"),
        "cleaning_summary": json.loads((PROC / "cleaning_summary.json").read_text(encoding="utf-8")),
        "m2_city_hb": pd.read_csv(PROC / "m2_by_city_hour_band.csv"),
        "m2_hb": pd.read_csv(PROC / "m2_by_hour_band.csv"),
    }


orders_all = get_orders()
store_nights_all = get_store_nights()
refs = get_reference_artifacts()

# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🦉 Zippto Night Owl")
    st.caption("Single-source-of-truth analytics from committed `data/processed/` files.")

    period = st.radio(
        "Time Window",
        options=["Since Launch (W9–W16)", "All 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)"],
        index=0,
    )
    if period == "Since Launch (W9–W16)":
        wk_min, wk_max = 9, 16
    elif period == "Pre-Launch (W1–W8)":
        wk_min, wk_max = 1, 8
    else:
        wk_min, wk_max = 1, 16

    week_range = st.slider(
        "Weeks",
        min_value=wk_min,
        max_value=wk_max,
        value=(wk_min, wk_max),
        help="W1 = 3 Aug 2026; W9 = 28 Sep 2026 (night launch); W16 = ends 22 Nov 2026.",
    )
    sel_weeks = list(range(week_range[0], week_range[1] + 1))

    all_cities = sorted(orders_all["city"].unique().tolist())
    sel_cities = st.multiselect("City", options=all_cities, default=all_cities)

    sel_bands = st.multiselect(
        "Hour Band (IST)",
        options=["night", "day"],
        default=["night", "day"],
        format_func=lambda b: "Night (00:00–04:00)" if b == "night" else "Day (04:00–24:00)",
    )

    sel_groups = st.multiselect(
        "Experiment Group",
        options=["free_delivery", "control"],
        default=["free_delivery", "control"],
        format_func=lambda g: "Free Delivery (₹0 night)" if g == "free_delivery" else "Control (₹25 night)",
    )

    scenario = st.radio(
        "Margin Scenario",
        options=list(SCENARIO_LABELS.keys()),
        index=0,
        format_func=lambda k: SCENARIO_LABELS[k],
    )

    st.divider()
    st.info(
        "**Cost Allocation Guardrail:** Night store cost (₹2,300/store-night) is "
        "allocated to each delivered night order *before* filtering. Changing filters "
        "never alters an order's allocated cost.",
        icon="🔒",
    )
    st.caption(
        "**Data note:** `316,981` cleaned delivered orders (`data/raw/` and `.duckdb` not required at runtime)."
    )

# Apply filters
filtered = filter_orders(
    orders_all,
    cities=sel_cities if sel_cities else [],
    hour_bands=sel_bands if sel_bands else [],
    weeks=sel_weeks,
    experiment_groups=sel_groups if sel_groups else [],
)
kpis = compute_kpis(filtered, scenario=scenario)

# ---------------------------------------------------------------------------
# Header & Executive Decision Banner
# ---------------------------------------------------------------------------
st.markdown("## Zippto Night Owl — Profit, Density & Free-Delivery Readout")
st.markdown(
    """
    <div class='decision-banner'>
      <div class='kicker'>Executive Takeaway · Since Launch (28 Sep – 22 Nov 2026)</div>
      <div class='headline'>End free night delivery and restore the ₹25 fee.</div>
      <div class='sub'>
        Night orders are <b>margin-positive before fixed store cost (+₹48.71/order)</b> but lose
        <b>-₹21.52/order after ₹2,300/store-night</b> (Hyderabad worst at <b>-₹52.14</b>, Bengaluru near breakeven at <b>-₹1.77</b>).
        The free-delivery experiment lifted night orders by <b>+14.85%</b> overall, yet had
        <b>no measurable lift in week 8 (-0.03%, 95% CI: -7.1% to +7.5%)</b> and reduced total contribution by
        <b>-₹7.47/assigned user (p = 0.020)</b>. Whether to keep midnight-to-4 AM stores open is a separate density decision.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Filter pill summary
st.caption(
    f"**Active Slice:** Weeks **{week_range[0]}–{week_range[1]}** · "
    f"Cities: **{', '.join(sel_cities) if sel_cities else 'None'}** · "
    f"Bands: **{', '.join(sel_bands) if sel_bands else 'None'}** · "
    f"Groups: **{', '.join(sel_groups) if sel_groups else 'None'}** · "
    f"Scenario: **{SCENARIO_LABELS[scenario]}**"
)

if filtered.empty:
    st.warning("No orders match the current filter selection. Select at least one city, hour band, and experiment group.")
    st.stop()

# ---------------------------------------------------------------------------
# Core KPI Strip (6 Metrics)
# ---------------------------------------------------------------------------
k1, k2, k3, k4, k5, k6 = st.columns(6)
cm_val = kpis["cm_after_store_per_order"]
cm_cls = "pos" if cm_val >= 0 else "neg"

with k1:
    st.markdown(
        kpi_card_html(
            "Delivered Orders",
            f"{kpis['orders']:,}",
            f"{kpis['unique_customers']:,} distinct customers",
        ),
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        kpi_card_html(
            "Net GMV (Gross − Ref)",
            fmt_inr_compact(kpis["net_gmv"]),
            f"Gross {fmt_inr_compact(kpis['gross_gmv'])} · Ref {kpis['refund_rate_pct']:.2f}%",
        ),
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        kpi_card_html(
            "AOV (Gross GMV)",
            fmt_inr(kpis["aov_gross"], 2),
            f"Avg disc {fmt_inr(kpis['avg_discount'], 2)} · Fee {fmt_inr(kpis['avg_delivery_fee'], 2)}",
        ),
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        kpi_card_html(
            "Margin / Order",
            fmt_inr(cm_val, 2),
            f"Pre-store {fmt_inr(kpis['cm_before_store_per_order'], 2)} · Store {fmt_inr(kpis['avg_store_cost'], 2)}",
            cls=cm_cls,
        ),
        unsafe_allow_html=True,
    )
with k5:
    st.markdown(
        kpi_card_html(
            "Repeat Rate (≥2 ord)",
            f"{kpis['repeat_rate_pct']:.2f}%",
            f"{kpis['repeat_customers']:,} / {kpis['unique_customers']:,} filtered customers",
        ),
        unsafe_allow_html=True,
    )
with k6:
    st.markdown(
        kpi_card_html(
            "On-Time %",
            f"{kpis['on_time_pct']:.2f}%",
            f"Avg deliv {kpis['avg_delivered_min']:.2f}m vs prom {kpis['avg_promised_min']:.1f}m",
        ),
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<div class='sla-note'><b>SLA note:</b> {kpis['promise_note']}.</div>",
        unsafe_allow_html=True,
    )

st.write("")

# ---------------------------------------------------------------------------
# Main Navigation Tabs
# ---------------------------------------------------------------------------
tab_overview, tab_drill, tab_exp, tab_q12, tab_dq = st.tabs([
    "📊 Overview & Unit Economics",
    "🔎 Drill-Down: City → Store → Order",
    "🧪 Experiment & Novelty (M4)",
    "📋 12 Questions (M3)",
    "🧹 Data Quality & Methods (M1/M7)",
])

# ===========================================================================
# TAB 1: OVERVIEW & UNIT ECONOMICS
# ===========================================================================
with tab_overview:
    c_left, c_right = st.columns(2)

    # 1. Night vs Day Unit Economics Waterfall (filtered!)
    with c_left:
        st.markdown("#### Margin Build-Up per Order (Filtered Slice)")
        hb_agg = summarize_by_group(filtered, ["hour_band"], scenario=scenario)
        if not hb_agg.empty:
            wf_band = st.radio(
                "Show waterfall for:",
                options=hb_agg["hour_band"].tolist(),
                horizontal=True,
                key="wf_band",
                format_func=lambda b: "Night (00–04)" if b == "night" else "Day (04–24)",
            )
            row = hb_agg[hb_agg["hour_band"] == wf_band].iloc[0]
            sub_b = filtered[filtered["hour_band"] == wf_band]
            gm_goods = float(sub_b["gross_margin_goods"].mean())
            fee = float(sub_b["delivery_fee"].mean())
            rider = -float(sub_b["rider_cost"].mean())
            pack = -float(sub_b["packaging_cost"].mean())
            store = -float(sub_b["allocated_night_store_cost"].mean())
            ref_mult = {"primary": 0.0, "ref22": -0.22, "ref100": -1.00}[scenario]
            ref_drag = ref_mult * float(sub_b["refund_gmv"].mean())

            labels = ["22% GM\n(GMV−disc)", "+Delivery\nFee", "Rider\nCost", "Packaging"]
            vals = [gm_goods, fee, rider, pack]
            measures = ["relative", "relative", "relative", "relative"]
            if ref_mult != 0.0:
                labels.append("Refund\nAdj.")
                vals.append(ref_drag)
                measures.append("relative")
            labels.extend(["Night Store\nCost", "Net Margin\n/ Order"])
            vals.extend([store, float(row["cm_post_store"])])
            measures.extend(["relative", "total"])

            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=measures,
                    x=labels,
                    y=vals,
                    text=[fmt_inr(v, 2) for v in vals],
                    textposition="outside",
                    increasing={"marker": {"color": C_PROFIT}},
                    decreasing={"marker": {"color": C_LOSS}},
                    totals={"marker": {"color": C_NIGHT if wf_band == "night" else C_DAY}},
                    connector={"line": {"color": "#CBD5E1", "width": 1}},
                )
            )
            fig_wf.update_layout(
                height=370,
                margin=dict(l=20, r=20, t=20, b=30),
                yaxis_title="₹ per Order",
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
            )
            st.plotly_chart(fig_wf, use_container_width=True)

    # 2. Margin per Order by City × Hour Band (filtered!)
    with c_right:
        st.markdown("#### Margin per Order by City & Hour Band")
        cb_agg = summarize_by_group(filtered, ["city", "hour_band"], scenario=scenario)
        if not cb_agg.empty:
            fig_cb = px.bar(
                cb_agg,
                x="city",
                y="cm_post_store",
                color="hour_band",
                barmode="group",
                color_discrete_map={"night": C_NIGHT, "day": C_DAY},
                text=cb_agg["cm_post_store"].map(lambda v: fmt_inr(v, 2)),
                labels={"cm_post_store": "CM / Order (₹)", "city": "City", "hour_band": "Band"},
            )
            fig_cb.add_hline(y=0, line_dash="dash", line_color="#64748B", line_width=1)
            fig_cb.update_traces(textposition="outside")
            fig_cb.update_layout(
                height=410,
                margin=dict(l=20, r=20, t=25, b=30),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                legend_title_text="Hour Band",
            )
            st.plotly_chart(fig_cb, use_container_width=True)

    c_b1, c_b2 = st.columns(2)

    # 3. Hourly Demand & Margin Profile (0–23 IST)
    with c_b1:
        st.markdown("#### Hourly Orders & Margin / Order (IST)")
        hr_agg = summarize_by_group(filtered, ["order_hour"], scenario=scenario).sort_values("order_hour")
        fig_hr = go.Figure()
        fig_hr.add_trace(
            go.Bar(
                x=hr_agg["order_hour"],
                y=hr_agg["orders"],
                name="Delivered Orders",
                marker_color=[C_NIGHT if h < 4 else "#CBD5E1" for h in hr_agg["order_hour"]],
                yaxis="y",
            )
        )
        fig_hr.add_trace(
            go.Scatter(
                x=hr_agg["order_hour"],
                y=hr_agg["cm_post_store"],
                name="CM / Order (₹)",
                mode="lines+markers",
                line=dict(color=C_LOSS, width=2.5),
                yaxis="y2",
            )
        )
        fig_hr.update_layout(
            height=340,
            margin=dict(l=20, r=20, t=20, b=30),
            xaxis=dict(title="Hour of Day (IST)", dtick=2),
            yaxis=dict(title="Orders"),
            yaxis2=dict(title="CM / Order (₹)", overlaying="y", side="right", showgrid=False),
            legend=dict(orientation="h", y=1.12),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_hr, use_container_width=True)

    # 4. Night Break-Even Orders per Store-Night by City (since launch baseline)
    with c_b2:
        st.markdown("#### Night Break-Even Density (Orders / Store-Night)")
        be_col = {"primary": "breakeven_orders_primary", "ref22": "breakeven_orders_ref22", "ref100": "breakeven_orders_ref100"}[scenario]
        m2n = refs["m2_city_hb"]
        m2n = m2n[(m2n["hour_band"] == "night") & (m2n["city"].isin(sel_cities))].copy()
        if not m2n.empty:
            fig_be = go.Figure()
            fig_be.add_trace(
                go.Bar(
                    x=m2n["city"],
                    y=m2n["actual_orders_per_store_night"],
                    name="Actual Orders / Store-Night",
                    marker_color=C_NIGHT,
                    text=m2n["actual_orders_per_store_night"].round(1),
                    textposition="outside",
                )
            )
            fig_be.add_trace(
                go.Bar(
                    x=m2n["city"],
                    y=m2n[be_col],
                    name=f"Break-Even ({SCENARIO_LABELS[scenario].split(':')[0]})",
                    marker_color="#F59E0B",
                    text=m2n[be_col].round(1),
                    textposition="outside",
                )
            )
            fig_be.update_layout(
                barmode="group",
                height=340,
                margin=dict(l=20, r=20, t=20, b=30),
                yaxis_title="Orders per Store-Night",
                legend=dict(orientation="h", y=1.12),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
            )
            st.plotly_chart(fig_be, use_container_width=True)
            st.caption("Full post-launch 56-night grid (`224` store-nights/city × `₹2,300`). Night is a volume/density problem, not a variable-cost problem.")


# ===========================================================================
# TAB 2: DRILL-DOWN — CITY -> STORE -> ORDER
# ===========================================================================
with tab_drill:
    st.markdown("#### Level 1 — City Summary")
    city_tbl = summarize_by_group(filtered, ["city"], scenario=scenario).sort_values("net_gmv", ascending=False)
    city_disp = city_tbl[
        ["city", "orders", "gross_gmv", "refund_gmv", "net_gmv", "aov_gross",
         "total_store_cost", "cm_pre_store", "cm_post_store", "repeat_rate_pct",
         "on_time_pct", "refund_rate_pct"]
    ].rename(
        columns={
            "city": "City",
            "orders": "Orders",
            "gross_gmv": "Gross GMV (₹)",
            "refund_gmv": "Refund GMV (₹)",
            "net_gmv": "Net GMV (₹)",
            "aov_gross": "AOV (₹)",
            "total_store_cost": "Store Cost (₹)",
            "cm_pre_store": "CM Pre-Store (₹)",
            "cm_post_store": "CM Post-Store (₹)",
            "repeat_rate_pct": "Repeat %",
            "on_time_pct": "On-Time %",
            "refund_rate_pct": "Refund %",
        }
    )
    st.dataframe(
        city_disp.style.format({
            "Orders": "{:,}",
            "Gross GMV (₹)": "₹{:,.0f}",
            "Refund GMV (₹)": "₹{:,.0f}",
            "Net GMV (₹)": "₹{:,.0f}",
            "AOV (₹)": "₹{:,.2f}",
            "Store Cost (₹)": "₹{:,.0f}",
            "CM Pre-Store (₹)": "₹{:,.2f}",
            "CM Post-Store (₹)": "₹{:,.2f}",
            "Repeat %": "{:.2f}%",
            "On-Time %": "{:.2f}%",
            "Refund %": "{:.2f}%",
        }),
        use_container_width=True,
        hide_index=True,
    )

    st.divider()
    d_col1, d_col2 = st.columns([1, 2])
    with d_col1:
        drill_city = st.selectbox("Drill into City → Stores:", options=city_tbl["city"].tolist())
    city_orders = filtered[filtered["city"] == drill_city]

    st.markdown(f"#### Level 2 — Store Summary ({drill_city})")
    store_tbl = summarize_by_group(city_orders, ["store_id", "night_enabled"], scenario=scenario)
    # Attach post-launch night store-night counts when night orders are in view
    sn_city = store_nights_all[
        (store_nights_all["city"] == drill_city) & (store_nights_all["week_num"].isin(sel_weeks))
    ]
    sn_agg = sn_city.groupby("store_id", as_index=False).agg(
        store_nights=("night_date_ist", "count"),
        grid_night_orders=("delivered_night_orders", "sum"),
    )
    store_tbl = store_tbl.merge(sn_agg, on="store_id", how="left")
    store_tbl["avg_night_ord_per_sn"] = np.where(
        store_tbl["store_nights"].fillna(0) > 0,
        store_tbl["grid_night_orders"] / store_tbl["store_nights"],
        np.nan,
    )
    store_tbl = store_tbl.sort_values(["night_enabled", "store_id"], ascending=[False, True])

    store_disp = store_tbl[
        ["store_id", "night_enabled", "orders", "net_gmv", "aov_gross", "total_store_cost",
         "cm_pre_store", "cm_post_store", "avg_night_ord_per_sn", "repeat_rate_pct", "on_time_pct"]
    ].rename(
        columns={
            "store_id": "Store ID",
            "night_enabled": "Night Store",
            "orders": "Filtered Orders",
            "net_gmv": "Net GMV (₹)",
            "aov_gross": "AOV (₹)",
            "total_store_cost": "Alloc Store Cost (₹)",
            "cm_pre_store": "CM Pre-Store (₹)",
            "cm_post_store": "CM Post-Store (₹)",
            "avg_night_ord_per_sn": "Night Ord / SN*",
            "repeat_rate_pct": "Repeat %",
            "on_time_pct": "On-Time %",
        }
    )
    st.dataframe(
        store_disp.style.format({
            "Filtered Orders": "{:,}",
            "Net GMV (₹)": "₹{:,.0f}",
            "AOV (₹)": "₹{:,.2f}",
            "Alloc Store Cost (₹)": "₹{:,.0f}",
            "CM Pre-Store (₹)": "₹{:,.2f}",
            "CM Post-Store (₹)": "₹{:,.2f}",
            "Night Ord / SN*": lambda v: f"{v:.1f}" if pd.notna(v) else "—",
            "Repeat %": "{:.2f}%",
            "On-Time %": "{:.2f}%",
        }),
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "*`Night Ord / SN` comes from the unfiltered `clean_store_nights` grid for the selected weeks (`post-launch` only). "
        "`Alloc Store Cost` is summed from each order's pre-allocated cost."
    )

    st.divider()
    o_c1, o_c2, o_c3 = st.columns([1, 1, 1])
    with o_c1:
        drill_store = st.selectbox("Drill into Store → Orders:", options=store_tbl["store_id"].tolist())
    with o_c2:
        order_search = st.text_input("Search Order ID or Customer ID (optional):", placeholder="e.g. O0236845")
    with o_c3:
        max_rows = st.selectbox("Max rows displayed:", options=[100, 250, 500], index=0)

    store_orders = city_orders[city_orders["store_id"] == drill_store].copy()
    if order_search.strip():
        q = order_search.strip().upper()
        store_orders = store_orders[
            store_orders["order_id"].str.upper().str.contains(q, na=False)
            | store_orders["customer_id"].str.upper().str.contains(q, na=False)
        ]

    cm_post_col = f"cm_after_store_{scenario}"
    st.markdown(f"#### Level 3 — Individual Orders ({drill_store} · {len(store_orders):,} matching)")
    order_cols = [
        "order_id", "created_at_ist", "customer_id", "hour_band", "experiment_group",
        "gmv", "discount", "delivery_fee", "refund_gmv", "promised_minutes",
        "delivered_minutes", "is_on_time", "rider_cost", "packaging_cost",
        "allocated_night_store_cost", cm_post_col,
    ]
    disp_orders = store_orders.sort_values("created_at_ist", ascending=False).head(max_rows)[order_cols].rename(
        columns={
            "order_id": "Order ID",
            "created_at_ist": "Placed (IST)",
            "customer_id": "Customer",
            "hour_band": "Band",
            "experiment_group": "Group",
            "gmv": "GMV (₹)",
            "discount": "Disc (₹)",
            "delivery_fee": "Fee (₹)",
            "refund_gmv": "Refund (₹)",
            "promised_minutes": "Prom (m)",
            "delivered_minutes": "Deliv (m)",
            "is_on_time": "On-Time",
            "rider_cost": "Rider (₹)",
            "packaging_cost": "Pack (₹)",
            "allocated_night_store_cost": "Store Cost (₹)",
            cm_post_col: f"CM ({scenario}) (₹)",
        }
    )
    st.dataframe(disp_orders, use_container_width=True, hide_index=True)
    csv_bytes = store_orders[order_cols].to_csv(index=False).encode("utf-8")
    st.download_button(
        label=f"Download {drill_store} filtered orders (CSV)",
        data=csv_bytes,
        file_name=f"{drill_store}_orders.csv",
        mime="text/csv",
    )


# ===========================================================================
# TAB 3: EXPERIMENT & NOVELTY (M4)
# ===========================================================================
with tab_exp:
    st.caption(
        "Experiment results are fixed **Intention-to-Treat (ITT)** readouts across **all 42,000 assigned users** "
        "(`free_delivery`: 21,098 · `control`: 20,902), including zero-order users, with `5,000` user-level bootstrap resamples."
    )
    e1, e2, e3, e4 = st.columns(4)
    with e1:
        st.markdown(kpi_card_html("Night Orders / User", "0.747 vs 0.650", "Lift +14.85% [+10.1%, +19.7%] · p<0.0001"), unsafe_allow_html=True)
    with e2:
        st.markdown(kpi_card_html("Night Conversion", "21.5% vs 21.2%", "+0.35 pp [-0.41, +1.13] · p=0.377 (NS)"), unsafe_allow_html=True)
    with e3:
        st.markdown(kpi_card_html("Week 8 Lift", "-0.03%", "No measurable lift (95% CI: -7.1% to +7.5%)", cls="neg"), unsafe_allow_html=True)
    with e4:
        st.markdown(kpi_card_html("Total CM / User", "-₹7.47", "₹364.37 vs ₹371.84 · p=0.020 (adj: -₹10.04*)", cls="neg"), unsafe_allow_html=True)

    st.write("")
    ex_l, ex_r = st.columns([1.25, 1])

    with ex_l:
        st.markdown("#### Weekly Novelty Decay — Night Orders Lift % (95% Bootstrap CI)")
        wk = refs["m4_weekly"].copy()
        wk["err_plus"] = wk["lift_ci_high"] - wk["lift_pct"]
        wk["err_minus"] = wk["lift_pct"] - wk["lift_ci_low"]
        fig_nov = go.Figure()
        fig_nov.add_trace(
            go.Scatter(
                x=wk["post_week_num"],
                y=wk["lift_pct"],
                mode="lines+markers",
                name="Night Order Lift %",
                line=dict(color=C_NIGHT, width=3),
                marker=dict(size=9),
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=wk["err_plus"],
                    arrayminus=wk["err_minus"],
                    color="#6366F1",
                    thickness=1.6,
                ),
                customdata=wk[["dates", "lift_ci_low", "lift_ci_high", "p_value"]],
                hovertemplate=(
                    "<b>Week %{x} (%{customdata[0]})</b><br>"
                    "Lift: %{y:.2f}%<br>"
                    "95% CI: [%{customdata[1]:.1f}%, %{customdata[2]:.1f}%]<br>"
                    "p = %{customdata[3]:.4f}<extra></extra>"
                ),
            )
        )
        fig_nov.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.4)
        fig_nov.add_annotation(
            x=8, y=wk.loc[wk["post_week_num"] == 8, "lift_pct"].values[0] + 10,
            text="No measurable lift<br>(-0.03%, CI: -7.1% to +7.5%)",
            showarrow=True, arrowhead=2, font=dict(size=10, color=C_LOSS),
        )
        fig_nov.update_layout(
            height=360,
            xaxis=dict(title="Post-Launch Week (W1 = 28 Sep, W8 = 16–22 Nov)", dtick=1),
            yaxis=dict(title="% Lift vs Control"),
            margin=dict(l=20, r=20, t=20, b=30),
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_nov, use_container_width=True)
        tr = refs["m4_summary"]["novelty_linear_trend"]
        st.caption(
            f"Linear decay slope: **{tr['slope_pct_pts_per_week']:.2f} pp/week** (R = {tr['r_value']:.3f}, p = {tr['p_value']:.4f}). "
            "Pooled phases: W1–W2 **+31.90%** → W3–W7 **+11.32%** → W8 **-0.03%**."
        )

    with ex_r:
        st.markdown("#### Primary ITT Metrics (per Assigned User)")
        itt = refs["m4_itt"]
        core_keys = [
            "night_converted", "night_orders", "day_orders", "total_orders",
            "night_cm_primary", "day_cm_primary", "total_cm_primary",
        ]
        itt_show = itt[itt["metric"].isin(core_keys)][
            ["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]
        ].copy()
        st.dataframe(
            itt_show.style.format({
                "control_mean": "{:.4f}",
                "treat_mean": "{:.4f}",
                "diff": "{:+.4f}",
                "ci_low": "{:+.4f}",
                "ci_high": "{:+.4f}",
                "p_value": "{:.4f}",
            }),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            "*Baseline check:* `SRM p = 0.339`, city mix `p = 0.493`, pre-launch orders `p = 0.826`. "
            "Secondary check `pre_any_order` was +1.05 pp higher in treatment (`p = 0.0017`); "
            "stratifying on it widens total CM loss from **-₹7.47** to **-₹10.04/user** "
            "(ANCOVA with both `pre_any_order` + `pre_orders`: **-₹7.06/user**)."
        )

    st.markdown(
        "#### City Subgroup Readout &nbsp;<span class='badge-exploratory'>EXPLORATORY</span>",
        unsafe_allow_html=True,
    )
    city_ex = refs["m4_city"][
        ["city", "n_control", "n_treat", "night_orders_lift_pct",
         "night_orders_lift_ci_low", "night_orders_lift_ci_high",
         "night_orders_p_raw", "night_orders_p_holm", "total_cm_diff", "total_cm_p_holm"]
    ].rename(
        columns={
            "city": "City",
            "n_control": "n Ctrl",
            "n_treat": "n Treat",
            "night_orders_lift_pct": "Night Lift %",
            "night_orders_lift_ci_low": "CI Low %",
            "night_orders_lift_ci_high": "CI High %",
            "night_orders_p_raw": "p (raw)",
            "night_orders_p_holm": "p (Holm)",
            "total_cm_diff": "Total CM Diff (₹)",
            "total_cm_p_holm": "CM p (Holm)",
        }
    )
    st.dataframe(
        city_ex.style.format({
            "Night Lift %": "{:+.2f}%",
            "CI Low %": "{:+.2f}%",
            "CI High %": "{:+.2f}%",
            "p (raw)": "{:.4f}",
            "p (Holm)": "{:.4f}",
            "Total CM Diff (₹)": "{:+.2f}",
            "CM p (Holm)": "{:.4f}",
        }),
        use_container_width=True,
        hide_index=True,
    )

    with st.expander("Conditional AOV (Ordering Users Only), Randomisation Balance & Limitations"):
        st.markdown("**Post-selection AOV** *(ordering users only — selection caveat):*")
        st.dataframe(
            refs["m4_aov"][["segment", "control_aov", "treat_aov", "diff", "ci_low", "ci_high", "p_value_cluster_z"]],
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("**Pre-launch randomisation balance (W1–W8):**")
        st.dataframe(
            refs["m4_balance"][["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]],
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("**Key Limitations:**")
        for lim in refs["m4_summary"]["limitations"]:
            st.markdown(f"- {lim}")


# ===========================================================================
# TAB 4: THE 12 BUSINESS QUESTIONS (M3)
# ===========================================================================
with tab_q12:
    st.markdown("#### Official Answers & Queries (Single Source of Truth: `sql/03_questions.sql`)")
    st.caption("All answers reflect cleaned, delivered orders with UTC→IST conversion, parent-attributed refunds, and the 896-store-night grid.")
    for item in refs["m3_answers"]:
        with st.expander(f"**{item['id']}:** {item['question']}", expanded=item["id"] in ("Q1", "Q6", "Q7", "Q12")):
            st.dataframe(pd.DataFrame(item["result"]), use_container_width=True, hide_index=True)
            st.code(item["sql"], language="sql")


# ===========================================================================
# TAB 5: DATA QUALITY & AI JUDGMENT (M1 / M7)
# ===========================================================================
with tab_dq:
    dq1, dq2 = st.columns([1.2, 1])
    with dq1:
        st.markdown("#### Cleaning Pipeline Row Audit (M1)")
        st.dataframe(refs["cleaning_log"], use_container_width=True, hide_index=True)
    with dq2:
        st.markdown("#### Record Funnel (`orders.csv` → `clean_orders`)")
        cl = refs["cleaning_log"]
        funnel_steps = [
            ("Raw rows", 340249),
            ("After dedup (-3,702)", 336547),
            ("After test removal (-900)", 335647),
            ("After separating refunds (-10,005)", 325642),
            ("Delivered only (-8,661 cancelled)", 316981),
        ]
        fig_fn = go.Figure(
            go.Funnel(
                y=[s[0] for s in funnel_steps],
                x=[s[1] for s in funnel_steps],
                textinfo="value+percent initial",
                marker={"color": [C_SLATE, C_NIGHT, "#4F46E5", "#0EA5E9", C_DAY]},
            )
        )
        fig_fn.update_layout(height=340, margin=dict(l=20, r=20, t=20, b=20))
        st.plotly_chart(fig_fn, use_container_width=True)

    st.markdown("#### Subtle Traps Caught & Shared-Assumption Lesson (M7)")
    st.markdown(
        "- **Non-exact duplicates (`3,702` extra rows):** Only `1,133` were exact byte copies; `1,547` pairs mixed `app` + `legacy_pos` and `1,794` differed in raw city spelling (`17` were test duplicates). Exact-row dedup misses most of them.\n"
        "- **Refund timestamp crossings (`4,303` rows):** All `10,005` unique refunds are logged *after* their parent order; `4,303` cross the night/day boundary, `33` cross launch, and `36` land on `2026-11-23`. Attributing refunds to the parent order prevents misattribution and avoids **16 phantom zero-order store-nights (+₹36,800 fake cost)**.\n"
        "- **Shared-assumption lesson (AI judgment):** My first audit reported `17,469` UTC night/day flips, and an independent check agreed at `17,469` — because both kept an arbitrary raw-first copy of each duplicate. Enforcing a deterministic rule preferring `app` over `legacy_pos` changed it to `17,377` deduped all (`17,335` non-test; `17,710` raw). The IST timestamp is identical either way, so no business result changed — **lesson: two checks can agree and still share an unstated assumption.**"
    )
