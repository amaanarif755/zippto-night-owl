"""Zippto Night Owl — Executive Decision & Analytics Dashboard (Phase 2).

Runs solely from small committed files in data/processed/ (and report/cfo_memo.pdf
for download) — zero dependency on data/raw/ or .duckdb at runtime.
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

from app.metrics import (  # noqa: E402
    PROC,
    SCENARIO_LABELS,
    compute_kpis,
    filter_orders,
    format_inr_compact,
    format_inr_indian,
    load_dashboard_orders,
    load_simulator_arms,
    load_store_nights,
    simulate_night_results,
    store_night_breakeven_df,
    summarize_by_group,
    weekday_hour_matrix,
)

# ---------------------------------------------------------------------------
# Single colour system used everywhere (never rely on colour alone)
# ---------------------------------------------------------------------------
C_NIGHT = "#3730A3"    # Indigo — night orders / night metrics
C_DAY = "#B45309"      # Amber-brown — day orders / day metrics
C_GAIN = "#0F766E"     # Teal — positive margin / gain / above BE
C_LOSS = "#B91C1C"     # Deep red — negative margin / loss / below BE
C_NEUTRAL = "#64748B"  # Slate — baseline / reference / text
C_GRID = "#E2E8F0"
C_DARK = "#0F172A"

st.set_page_config(
    page_title="Zippto Night Owl | Decision Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1380px; }
    .answer-banner {
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-left: 5px solid #B91C1C;
        border-radius: 8px;
        padding: 0.95rem 1.2rem;
        margin-bottom: 0.9rem;
    }
    .answer-banner .kicker {
        font-size: 0.72rem; letter-spacing: 0.06em; text-transform: uppercase;
        color: #64748B; font-weight: 700; margin-bottom: 0.2rem;
    }
    .answer-banner .headline {
        font-size: 1.28rem; font-weight: 800; color: #0F172A; line-height: 1.28;
    }
    .answer-banner .sub { font-size: 0.88rem; color: #334155; margin-top: 0.25rem; line-height: 1.4; }
    .kpi-grid {
        display: grid; grid-template-columns: repeat(6, 1fr); gap: 0.55rem; margin-bottom: 0.8rem;
    }
    .kpi-card {
        background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px;
        padding: 0.7rem 0.85rem; height: 100%;
    }
    .kpi-label {
        font-size: 0.69rem; font-weight: 700; text-transform: uppercase;
        letter-spacing: 0.04em; color: #64748B; margin-bottom: 0.2rem;
    }
    .kpi-value { font-size: 1.28rem; font-weight: 800; color: #0F172A; line-height: 1.2; font-variant-numeric: tabular-nums; }
    .kpi-value.loss { color: #B91C1C; }
    .kpi-value.gain { color: #0F766E; }
    .kpi-sub { font-size: 0.73rem; color: #475569; margin-top: 0.2rem; line-height: 1.28; }
    .plan-box {
        background: #FFFFFF; border: 1px solid #CBD5E1; border-top: 4px solid #3730A3;
        border-radius: 8px; padding: 0.85rem 1.05rem; height: 100%; font-size: 0.87rem; line-height: 1.45;
    }
    .stop-box {
        background: #FEF2F2; border: 1px solid #FECACA; border-top: 4px solid #B91C1C;
        border-radius: 8px; padding: 0.85rem 1.05rem; height: 100%; font-size: 0.87rem; line-height: 1.45;
    }
    .sla-note {
        font-size: 0.74rem; background: #FFFBEB; color: #92400E;
        border: 1px solid #FDE68A; border-radius: 6px; padding: 0.32rem 0.55rem; margin: 0.2rem 0 0.7rem 0;
    }
    .tag {
        display: inline-block; font-size: 0.67rem; font-weight: 700; padding: 0.1rem 0.45rem;
        border-radius: 4px; border: 1px solid #64748B; color: #334155; background: #F1F5F9;
        text-transform: uppercase; letter-spacing: 0.04em; vertical-align: middle;
    }
    .tag-proj { border-color: #B45309; color: #92400E; background: #FEF3C7; }
    .tag-exp { border-color: #3730A3; color: #3730A3; background: #EEF2FF; }
    .kpi-grid-5 {
        display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.55rem; margin: 0.5rem 0 0.8rem 0;
    }
    @media (max-width: 900px) {
        .kpi-grid, .kpi-grid-5 { grid-template-columns: repeat(3, 1fr); }
    }
    @media (max-width: 600px) {
        .block-container { padding-left: 0.7rem; padding-right: 0.7rem; padding-top: 3.1rem; }
        .kpi-grid, .kpi-grid-5 { grid-template-columns: repeat(2, 1fr); gap: 0.45rem; }
        .answer-banner .headline { font-size: 1.05rem; }
        .kpi-value { font-size: 1.08rem; }
        h2 { font-size: 1.25rem !important; line-height: 1.25 !important; }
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
def get_simulator_arms() -> pd.DataFrame:
    return load_simulator_arms()


@st.cache_data(show_spinner=False)
def get_refs() -> dict:
    memo_pdf = ROOT / "report" / "cfo_memo.pdf"
    return {
        "m2_hb": pd.read_csv(PROC / "m2_by_hour_band.csv").set_index("hour_band"),
        "m2_city_hb": pd.read_csv(PROC / "m2_by_city_hour_band.csv"),
        "m3": json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8")),
        "m4_sum": json.loads((PROC / "m4_experiment_summary.json").read_text(encoding="utf-8")),
        "m4_itt": pd.read_csv(PROC / "m4_itt_results.csv"),
        "m4_bal": pd.read_csv(PROC / "m4_randomisation_balance.csv"),
        "m4_aov": pd.read_csv(PROC / "m4_aov_conditional.csv"),
        "m4_wk": pd.read_csv(PROC / "m4_weekly_novelty.csv"),
        "m4_city": pd.read_csv(PROC / "m4_city_exploratory.csv"),
        "cleaning_log": pd.read_csv(PROC / "cleaning_log.csv"),
        "memo_pdf_bytes": memo_pdf.read_bytes() if memo_pdf.exists() else None,
    }


def kpi_html(label: str, value: str, sub: str, cls: str = "") -> str:
    return (
        f"<div class='kpi-card'>"
        f"<div class='kpi-label'>{label}</div>"
        f"<div class='kpi-value {cls}'>{value}</div>"
        f"<div class='kpi-sub'>{sub}</div>"
        f"</div>"
    )


def chart_layout(fig: go.Figure, y_title: str, height: int = 320, has_legend: bool = True) -> go.Figure:
    top_m = 36 if has_legend else 14
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=10, t=top_m, b=34),
        yaxis_title=y_title,
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(color=C_DARK, size=11),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0, font=dict(size=10)),
        hovermode="closest",
    )
    fig.update_yaxes(gridcolor=C_GRID, zeroline=False)
    fig.update_xaxes(showgrid=False)
    return fig


def show_chart(title: str, fig: go.Figure) -> None:
    """Render wrapped finding-based title above Plotly chart so mobile 390px never clips."""
    st.markdown(f"<div style='font-size:0.86rem;font-weight:700;color:{C_DARK};margin:0.2rem 0 0.05rem 0;line-height:1.25;'>{title}</div>", unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch")


def make_waterfall_fig(df: pd.DataFrame, band: str, scenario: str, height: int = 325) -> go.Figure:
    sub = df[df["hour_band"] == band]
    gm_goods = float(sub["gross_margin_goods"].mean())
    fee = float(sub["delivery_fee"].mean())
    rider = -float(sub["rider_cost"].mean())
    pack = -float(sub["packaging_cost"].mean())
    store = -float(sub["allocated_night_store_cost"].mean())
    ref_mult = {"primary": 0.0, "ref22": -0.22, "ref100": -1.00}[scenario]
    ref_drag = ref_mult * float(sub["refund_gmv"].mean())

    labels = ["22% GM<br>(GMV−disc)", "+Delivery<br>Fee", "Rider<br>Cost", "Pack"]
    vals = [gm_goods, fee, rider, pack]
    measures = ["relative", "relative", "relative", "relative"]
    if ref_mult != 0.0:
        labels.append("Refund<br>Adj.")
        vals.append(ref_drag)
        measures.append("relative")
    total_cm = sum(vals) + store
    labels.extend(["Store<br>Cost", "Margin /<br>Order"])
    vals.extend([store, total_cm])
    measures.extend(["relative", "total"])

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=labels,
            y=vals,
            text=[format_inr_indian(v, decimals=1, plus=True) for v in vals],
            textposition="outside",
            increasing={"marker": {"color": C_GAIN}},
            decreasing={"marker": {"color": C_LOSS}},
            totals={"marker": {"color": C_GAIN if total_cm >= 0 else C_LOSS}},
            connector={"line": {"color": C_NEUTRAL, "width": 1, "dash": "dot"}},
        )
    )
    fig.add_hline(y=0, line_color=C_DARK, line_width=1)
    chart_layout(fig, "₹ per order", height=height, has_legend=False)
    fig.update_yaxes(range=[min(-45, min(vals) - 25), max(165, gm_goods + fee + 35)])
    return fig


def make_store_breakeven_fig(sn_df: pd.DataFrame, m2_city_hb: pd.DataFrame, scenario: str, height: int = 410) -> go.Figure:
    be_df = store_night_breakeven_df(sn_df, m2_city_hb, scenario=scenario)
    be_df["label"] = be_df["store_id"] + " (" + be_df["city"].str[:3] + ")"
    fig = go.Figure()
    for status, color in [("Below BE", C_LOSS), ("Above BE", C_GAIN)]:
        sub = be_df[be_df["status"] == status]
        if not sub.empty:
            fig.add_trace(
                go.Bar(
                    x=sub["actual_ord_per_sn"],
                    y=sub["label"],
                    orientation="h",
                    name=status,
                    marker_color=color,
                    text=[f"{v:.1f}" for v in sub["actual_ord_per_sn"]],
                    textposition="inside",
                    insidetextanchor="end",
                    textfont=dict(size=9.5, color="#FFFFFF"),
                    hovertemplate="<b>%{y}</b><br>Actual: %{x:.1f} ord/store-night<extra>" + status + "</extra>",
                )
            )
    # Diamond marker showing each store's exact city break-even target
    fig.add_trace(
        go.Scatter(
            x=be_df["breakeven_ord_per_sn"],
            y=be_df["label"],
            mode="markers",
            name="City break-even",
            marker=dict(symbol="diamond", size=9, color=C_DARK, line=dict(color="#FFFFFF", width=1)),
            hovertemplate="<b>%{y}</b><br>City break-even: %{x:.1f} ord/store-night<extra></extra>",
        )
    )
    be_max = max(float(be_df["actual_ord_per_sn"].max()), float(be_df["breakeven_ord_per_sn"].max())) + 10
    chart_layout(fig, "Store (City)", height=height, has_legend=True)
    fig.update_layout(xaxis_title="Delivered orders per store-night", barmode="overlay")
    fig.update_xaxes(range=[0, be_max], gridcolor=C_GRID)
    fig.update_yaxes(categoryorder="array", categoryarray=be_df["label"].tolist(), showgrid=False)
    return fig


def make_weekly_lift_fig(wk: pd.DataFrame, height: int = 325) -> go.Figure:
    x = wk["post_week_num"].tolist()
    y = wk["lift_pct"].tolist()
    lo = wk["lift_ci_low"].tolist()
    hi = wk["lift_ci_high"].tolist()
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x + x[::-1],
            y=hi + lo[::-1],
            fill="toself",
            fillcolor="rgba(55, 48, 163, 0.14)",
            line=dict(color="rgba(55, 48, 163, 0.0)"),
            name="95% bootstrap CI band",
            hoverinfo="skip",
        )
    )
    labels_txt = [f"{v:+.2f}%" if abs(v) < 0.1 else f"{v:+.1f}%" for v in y]
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines+markers+text",
            name="Free-delivery lift %",
            line=dict(color=C_NIGHT, width=2.6),
            marker=dict(size=8, color=C_NIGHT, symbol="circle"),
            text=labels_txt,
            textposition="top center",
            textfont=dict(size=9.2, color=C_DARK),
            customdata=wk[["dates", "lift_ci_low", "lift_ci_high", "p_value"]],
            hovertemplate=(
                "<b>Week %{x} (%{customdata[0]})</b><br>"
                "Lift: %{y:+.2f}%<br>"
                "95% CI: [%{customdata[1]:+.1f}%, %{customdata[2]:+.1f}%]<br>"
                "p = %{customdata[3]:.4f}<extra></extra>"
            ),
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.4,
                  annotation_text="No lift (0%)", annotation_position="bottom left",
                  annotation_font=dict(size=9.5, color=C_LOSS))
    fig.add_annotation(
        x=8, y=y[-1],
        text="W8: no measurable lift<br>(−0.03%, CI: −7.1% to +7.5%)",
        showarrow=True, arrowhead=2, ax=-60, ay=36,
        font=dict(size=9.2, color=C_LOSS), bgcolor="#FEF2F2", bordercolor=C_LOSS,
    )
    chart_layout(fig, "Night orders lift vs control (%)", height=height, has_legend=True)
    fig.update_xaxes(title="Post-launch week (W1 = 28 Sep, W8 = 16–22 Nov 2026)", dtick=1)
    fig.update_yaxes(range=[-18, 56])
    return fig


def make_aligned_hourly_figs(df: pd.DataFrame, scenario: str) -> tuple[go.Figure, go.Figure, str, str]:
    """Return two vertically aligned single-axis hourly figures + data-driven titles.

    Reindexes across hours 0..23 so hours with zero orders (e.g., 4-5 IST) leave a
    clean gap instead of drawing a misleading diagonal slope.
    """
    hr = (
        summarize_by_group(df, ["order_hour"], scenario=scenario)
        .set_index("order_hour")
        .reindex(range(24))
    )
    hr.index.name = "order_hour"
    hr = hr.reset_index()
    hr["orders_plot"] = hr["orders"].fillna(0).astype(int)

    bar_colors = [C_NIGHT if h < 4 else C_DAY for h in hr["order_hour"]]
    fig_ord = go.Figure(
        go.Bar(
            x=hr["order_hour"], y=hr["orders_plot"], marker_color=bar_colors,
            text=[f"{int(v):,}" if v > 0 else "" for v in hr["orders_plot"]],
            textposition="outside", textfont=dict(size=8.2),
            name="Delivered orders",
            customdata=["Night (00–03)" if h < 4 else "Day (04–23)" for h in hr["order_hour"]],
            hovertemplate="<b>Hour %{x}:00 IST (%{customdata})</b><br>Orders: %{y:,}<extra></extra>",
        )
    )
    chart_layout(fig_ord, "Delivered orders", height=225, has_legend=False)
    fig_ord.update_xaxes(dtick=1, range=[-0.6, 23.6], showticklabels=False)
    fig_ord.update_yaxes(range=[0, max(10.0, float(hr["orders_plot"].max()) * 1.24)])

    # Dynamic title for orders by hour
    tot_ord = int(hr["orders_plot"].sum())
    night_ord = int(hr.loc[hr["order_hour"] < 4, "orders_plot"].sum())
    night_share = 100.0 * night_ord / tot_ord if tot_ord > 0 else 0.0
    pk_row = hr.loc[hr["orders_plot"].idxmax()]
    ord_title = (
        f"Orders by hour (IST): night is {night_share:.1f}% of slice, "
        f"peak at {int(pk_row['order_hour']):02d}:00 ({int(pk_row['orders_plot']):,} orders)"
    )

    valid_hr = hr.dropna(subset=["cm_post_store"])
    cm_colors = [C_LOSS if (pd.notna(v) and v < 0) else C_GAIN for v in hr["cm_post_store"]]
    cm_symbols = ["x" if (pd.notna(v) and v < 0) else "circle" for v in hr["cm_post_store"]]
    fig_cm = go.Figure(
        go.Scatter(
            x=hr["order_hour"], y=hr["cm_post_store"], mode="lines+markers+text",
            connectgaps=False,  # leave explicit gap across hours 4-5 (no orders)
            line=dict(color=C_NEUTRAL, width=1.8),
            marker=dict(size=8, color=cm_colors, symbol=cm_symbols),
            text=["" if pd.isna(v) else f"{'−' if v < 0 else '+'}₹{abs(v):.0f}" for v in hr["cm_post_store"]],
            textposition=["bottom center" if (pd.notna(v) and v < 0) else "top center" for v in hr["cm_post_store"]],
            textfont=dict(size=8.0),
            name="Margin / order (₹)",
            hovertemplate="<b>Hour %{x}:00 IST</b><br>Margin/order: ₹%{y:.2f}<extra></extra>",
        )
    )
    fig_cm.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.4)
    chart_layout(fig_cm, "Margin / order (₹)", height=235, has_legend=False)
    fig_cm.update_xaxes(title="Hour of day (IST) — gap at 04–05 where no orders occur", dtick=1, range=[-0.6, 23.6])
    lo_y = min(-15.0, float(valid_hr["cm_post_store"].min()) - 25.0)
    hi_y = max(35.0, float(valid_hr["cm_post_store"].max()) + 28.0)
    fig_cm.update_yaxes(range=[lo_y, hi_y])

    # Dynamic title for margin by hour
    n_hr = valid_hr[valid_hr["order_hour"] < 4]
    d_hr = valid_hr[valid_hr["order_hour"] >= 4]
    parts = []
    if not n_hr.empty:
        n_neg = int((n_hr["cm_post_store"] < 0).sum())
        n_tot = int(len(n_hr))
        if n_neg == n_tot:
            parts.append(f"All {n_tot} night hours lose money")
        elif n_neg == 0:
            parts.append(f"All {n_tot} night hours are positive (avg {format_inr_indian(float((n_hr['cm_post_store']*n_hr['orders']).sum()/n_hr['orders'].sum()), 2, plus=True)}/ord)")
        else:
            parts.append(f"{n_neg} of {n_tot} night hours lose money")
    if not d_hr.empty:
        d_neg = int((d_hr["cm_post_store"] < 0).sum())
        d_tot = int(len(d_hr))
        if d_neg == 0:
            parts.append(f"all {d_tot} active day hours earn {format_inr_indian(float(d_hr['cm_post_store'].min()), 0, plus=True)}+")
        elif d_neg == d_tot:
            parts.append(f"all {d_tot} active day hours lose money")
        else:
            parts.append(f"{d_neg} of {d_tot} active day hours lose money")
    cm_title = "Margin / order by hour: " + "; ".join(parts)
    return fig_ord, fig_cm, ord_title, cm_title


def make_weekday_hour_heatmap(df: pd.DataFrame, height: int = 300) -> tuple[go.Figure, str]:
    mat = weekday_hour_matrix(df)
    fig = go.Figure(
        go.Heatmap(
            z=mat.to_numpy(),
            x=[f"{h:02d}" for h in mat.columns],
            y=mat.index.tolist(),
            colorscale=[[0.0, "#F8FAFC"], [0.35, "#C7D2FE"], [0.7, "#6366F1"], [1.0, C_NIGHT]],
            colorbar=dict(title="Orders"),
            hovertemplate="<b>%{y}, %{x}:00 IST</b><br>Orders: %{z:,}<extra></extra>",
        )
    )
    chart_layout(fig, "Weekday (IST)", height=height, has_legend=False)
    fig.update_xaxes(title="Hour of day (IST)", side="bottom", dtick=1)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    arr = mat.to_numpy()
    r_idx, c_idx = np.unravel_index(int(arr.argmax()), arr.shape)
    hm_title = f"Peak cell in filtered slice: {mat.index[r_idx]} at {int(mat.columns[c_idx]):02d}:00 IST ({int(arr[r_idx, c_idx]):,} orders)"
    return fig, hm_title


def fmt_p_str(p: float) -> str:
    return "<0.0001" if p < 0.0001 else f"{p:.4f}"


# ---------------------------------------------------------------------------
# Load committed processed data (no data/raw/ or .duckdb required)
# ---------------------------------------------------------------------------
orders_all = get_orders()
store_nights_all = get_store_nights()
sim_arms_df = get_simulator_arms()
refs = get_refs()

# Fixed unfiltered post-launch snapshot for Tab 1 (Decision) — always accurate
post_all = orders_all[orders_all["is_since_launch"]]
night_post_all = post_all[post_all["is_night"]]
night_kpi_all = compute_kpis(night_post_all, scenario="primary")
day_kpi_all = compute_kpis(post_all[~post_all["is_night"]], scenario="primary")
itt_df = refs["m4_itt"].set_index("metric")
wk_df = refs["m4_wk"]
wk8 = wk_df[wk_df["post_week_num"] == 8].iloc[0]

# Sidebar filters (used by Explore, Drill-Down & KPI strip)
with st.sidebar:
    st.markdown("### Zippto Night Owl")
    st.caption("Filters update the KPI strip, Margin Explorer, and Drill-Down tabs. **Decision** tab always shows the full post-launch headline.")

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

    week_range = st.slider("Weeks", min_value=wk_min, max_value=wk_max, value=(wk_min, wk_max))
    sel_weeks = list(range(week_range[0], week_range[1] + 1))

    all_cities = sorted(orders_all["city"].unique().tolist())
    sel_cities = st.multiselect("City", options=all_cities, default=all_cities)
    sel_bands = st.multiselect(
        "Hour Band (IST)",
        options=["night", "day"],
        default=["night", "day"],
        format_func=lambda b: "Night (00–04)" if b == "night" else "Day (04–24)",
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
    st.caption(
        "**Cost Guardrail:** ₹2,300/store-night is pre-allocated to each night order *before* filtering, so filters never alter an order's cost."
    )

filtered = filter_orders(
    orders_all,
    cities=sel_cities,
    hour_bands=sel_bands,
    weeks=sel_weeks,
    experiment_groups=sel_groups,
)

# ---------------------------------------------------------------------------
# Tabs — NEW FIRST TAB: "Decision" (30-second judge clarity)
# ---------------------------------------------------------------------------
st.markdown("## Zippto Night Owl — Late-Night Profitability & Free-Delivery Readout")

tab_decision, tab_sim, tab_explore, tab_drill, tab_exp, tab_q12, tab_dq = st.tabs([
    "Decision",
    "Break-Even Simulator",
    "Margins & Hours",
    "Drill-Down (City → Store → Order)",
    "Experiment & Novelty",
    "12 Questions",
    "Data Quality & AI Log",
])

# ===========================================================================
# TAB 1: DECISION (Always full post-launch headline — 30-second clarity)
# ===========================================================================
with tab_decision:
    head_l, head_r = st.columns([3.4, 1.0])
    with head_l:
        st.markdown(
            f"""
            <div class='answer-banner'>
              <div class='kicker'>One-Sentence Answer · Observed 28 Sep – 22 Nov 2026 ({night_kpi_all['orders']:,} night orders, 896 store-nights)</div>
              <div class='headline'>Night orders are losing money: {format_inr_indian(night_kpi_all['cm_after_store_per_order'], 2)} per order, {format_inr_compact(night_kpi_all['total_cm_after_store'])} in 8 weeks. End free night delivery.</div>
              <div class='sub'>
                <b>Observed evidence:</b>
                (a) Pre-store margin is <b>{format_inr_indian(night_kpi_all['cm_before_store_per_order'], 2, plus=True)}/order</b> (positive in all 4 cities), but store cost is <b>{format_inr_indian(night_kpi_all['avg_store_cost'], 2)}/order</b>.
                (b) Free delivery lost <b>{format_inr_indian(abs(float(itt_df.loc['total_cm_primary','diff'])), 2)}/user</b> (before store cost and refunds; p = {fmt_p_str(float(itt_df.loc['total_cm_primary','p_value']))}) with <b>no measurable lift in W8</b> ({wk8['lift_pct']:+.2f}%, CI: {wk8['lift_ci_low']:+.1f}% to {wk8['lift_ci_high']:+.1f}%).
                (c) Gurugram &amp; Hyderabad get ~23 ord/store-night vs 46–48 needed.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with head_r:
        if refs["memo_pdf_bytes"] is not None:
            st.download_button(
                label="Download CFO Memo (PDF)",
                data=refs["memo_pdf_bytes"],
                file_name="zippto_cfo_memo.pdf",
                mime="application/pdf",
                width="stretch",
                type="primary",
            )
        st.caption("PDF opens directly with no login. All figures come from committed SQL outputs.")

    # Three evidence charts
    c_e1, c_e2 = st.columns(2)
    with c_e1:
        show_chart(
            "Night orders cover rider & pack (+₹48.71) but not store cost (₹70.23)",
            make_waterfall_fig(post_all, "night", "primary", height=325),
        )
    with c_e2:
        show_chart(
            "Free-delivery lift faded from +36.6% (W1) to no measurable lift in W8",
            make_weekly_lift_fig(wk_df, height=325),
        )

    show_chart(
        "Gurugram and Hyderabad stores are half as busy as they need to be",
        make_store_breakeven_fig(store_nights_all, refs["m2_city_hb"], scenario="primary", height=420),
    )

    p_l, p_r = st.columns(2)
    with p_l:
        st.markdown(
            """
            <div class='plan-box'>
              <b>The Plan <span class='tag tag-proj'>PROJECTION</span></b><br>
              1. <b>Restore the ₹25 night fee</b> in all 4 cities now.<br>
              2. Keep <b>Bengaluru and Mumbai at 4 stores</b> (no Mumbai cut).<br>
              3. Run a <b>2-week fee-only baseline</b> first, then trial <b>2 night stores in Gurugram and Hyderabad for 6 weeks</b>.<br>
              <b>Projected 8-week run rate</b> (scaled from control group, store cuts untested):
              <b>+₹1.47 lakh</b> (primary) · <b>+₹0.69 lakh</b> (22% refund) · <span style='color:#B91C1C'><b>−₹2.07 lakh</b> (full refund write-off — vs −₹10.11 lakh today)</span>.
            </div>
            """,
            unsafe_allow_html=True,
        )
    with p_r:
        st.markdown(
            """
            <div class='stop-box'>
              <b>Stop Rule &amp; Open Decisions</b><br>
              • <b>Close</b> night delivery in a trial city if over 6 weeks its night margin after store cost is <b>negative</b>, OR if 15-min on-time % drops <b>more than 10 points</b> vs <b>that city's 2-week fee-only period</b>.<br>
              • Uses the <b>primary margin formula</b> unless Finance confirms a different refund cost; headroom is thin (89.2% retention Gurugram, 84.6% Hyderabad).<br>
              • <b>Which 2 stores to keep is open:</b> store volumes are nearly equal, so it needs location and delivery-distance data we do not have.
            </div>
            """,
            unsafe_allow_html=True,
        )


# ===========================================================================
# TAB 2: BREAK-EVEN SIMULATOR (PROJECTION — Phase 3)
# ===========================================================================
with tab_sim:
    st.markdown(
        "<div class='sla-note'>"
        "<b>PROJECTION — untested assumptions:</b> Only the <b>₹25</b> (control) and <b>₹0</b> (free-delivery) fee scenarios were tested in the experiment. "
        "Store cuts, order retention %, and rider-cost changes are <b>assumptions</b>, not observed results."
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "**Formula (8-week night result per city):**  \n"
        "`orders × retained × (margin before store cost − extra rider cost − refund cost) − (2,300 × 56 × stores)`"
    )

    sc1, sc2, sc3 = st.columns([1.15, 1.15, 1.3])
    with sc1:
        sim_fee = st.radio(
            "Fee scenario (tested only)",
            options=[25, 0],
            index=0,
            horizontal=True,
            format_func=lambda v: f"₹{v} (control)" if v == 25 else "₹0 (free delivery)",
        )
    with sc2:
        sim_refund = st.radio(
            "Refund cost assumption",
            options=["none", "22%", "full"],
            index=0,
            horizontal=True,
            format_func=lambda k: {"none": "None (primary)", "22%": "22% of refund", "full": "Full (100%)"}[k],
        )
    with sc3:
        sim_rider = st.slider("Rider cost per night order (₹)", min_value=50, max_value=75, value=58, step=1)

    sim_cities = sorted(sim_arms_df["city"].unique().tolist())
    default_stores = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    st.markdown("**Store count (1–4) & retained orders (50–100%) per city:**")
    sim_cols = st.columns(len(sim_cities))
    stores_map: dict[str, int] = {}
    ret_map: dict[str, float] = {}
    for col_ui, city in zip(sim_cols, sim_cities):
        with col_ui:
            stores_map[city] = st.slider(
                f"{city} night stores", min_value=1, max_value=4,
                value=default_stores.get(city, 4), step=1, key=f"sim_st_{city}",
            )
            ret_pct = st.slider(
                f"{city} orders retained (%)", min_value=50, max_value=100,
                value=100, step=1, key=f"sim_ret_{city}",
            )
            ret_map[city] = ret_pct / 100.0

    sim_df = simulate_night_results(
        sim_arms_df,
        fee_inr=sim_fee,
        stores_by_city=stores_map,
        retained_by_city=ret_map,
        rider_cost=float(sim_rider),
        refund_mode=sim_refund,
    )
    tot_8wk = float(sim_df["net_result_8wk"].sum())
    tot_lakh = tot_8wk / 1e5
    tot_cls = "gain" if tot_8wk >= 0 else "loss"

    st.markdown(
        f"<div class='kpi-grid-5'>"
        + kpi_html("Total 8-Wk Result [PROJ.]", format_inr_compact(tot_8wk, plus=True), f"{'Profitable' if tot_8wk >= 0 else 'Loss'} · {sum(stores_map.values())} stores", cls=tot_cls)
        + "".join(
            kpi_html(
                f"{r.city} ({int(r.stores)} st)",
                format_inr_compact(r.net_result_8wk, plus=True),
                f"BE ret: {r.breakeven_retention_pct:.1f}%" if pd.notna(r.breakeven_retention_pct) else "BE ret: N/A (unit loss)",
                cls="gain" if r.net_result_8wk >= 0 else "loss",
            )
            for r in sim_df.itertuples()
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    bar_colors = [C_GAIN if v >= 0 else C_LOSS for v in sim_df["net_result_lakh"]]
    fig_sim = go.Figure(
        go.Bar(
            x=sim_df["city"],
            y=sim_df["net_result_lakh"],
            marker_color=bar_colors,
            text=[f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.2f}L" for v in sim_df["net_result_lakh"]],
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>8-week result: ₹%{y:.2f} lakh<extra>PROJECTION</extra>",
        )
    )
    fig_sim.add_hline(y=0, line_dash="dash", line_color=C_DARK, line_width=1.2)
    y_min = min(-2.5, float(sim_df["net_result_lakh"].min()) - 0.8)
    y_max = max(2.0, float(sim_df["net_result_lakh"].max()) + 0.8)
    chart_layout(fig_sim, "8-week night result (₹ lakh)", height=310, has_legend=False)
    fig_sim.update_yaxes(range=[y_min, y_max])
    refund_lbl = {"none": "no refund cost", "22%": "22% refund", "full": "full refund"}[sim_refund]
    show_chart(
        f"PROJECTION: {'+' if tot_lakh > 0 else ('−' if tot_lakh < 0 else '')}₹{abs(tot_lakh):.2f} lakh across 4 cities (₹{sim_fee} fee, {refund_lbl}, ₹{sim_rider} rider)",
        fig_sim,
    )

    sim_disp = sim_df[[
        "city", "stores", "expected_orders", "retained_pct", "retained_orders",
        "cm_pre_store_base", "extra_rider_cost", "refund_cost", "unit_margin",
        "fixed_store_cost", "net_result_lakh", "breakeven_retention_pct",
    ]].copy()
    sim_disp["expected_orders"] = sim_disp["expected_orders"].map(lambda v: f"{v:,.0f}")
    sim_disp["retained_pct"] = sim_disp["retained_pct"].map(lambda v: f"{v:.0f}%")
    sim_disp["retained_orders"] = sim_disp["retained_orders"].map(lambda v: f"{v:,.0f}")
    for c in ("cm_pre_store_base", "extra_rider_cost", "refund_cost", "unit_margin"):
        sim_disp[c] = sim_disp[c].map(lambda v: format_inr_indian(v, 2, plus=(c == "unit_margin")))
    sim_disp["fixed_store_cost"] = sim_disp["fixed_store_cost"].map(format_inr_indian)
    sim_disp["net_result_lakh"] = sim_disp["net_result_lakh"].map(lambda v: f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.2f} lakh")
    sim_disp["breakeven_retention_pct"] = sim_disp["breakeven_retention_pct"].map(
        lambda v: ("Unachievable" if pd.isna(v) else (f"{v:.1f}% (>100%)" if v > 100 else f"{v:.1f}%"))
    )
    sim_disp.columns = [
        "City", "Stores", "Base Orders", "Retained %", "Retained Ord",
        "CM Pre-Store", "Extra Rider", "Refund Cost", "Unit Margin",
        "Fixed Store Cost", "8-Wk Result (PROJ.)", "Ret. Needed to BE",
    ]
    st.dataframe(sim_disp, width="stretch", hide_index=True)
    if (sim_df["unit_margin"] < 0).any():
        st.warning("Unit margin before store cost is negative under this rider/refund combination — break-even is unachievable regardless of order count.")
    st.caption(
        "Defaults reproduce the recommended plan (₹25 fee, 4/4/2/2 stores, 100% retention, ₹58 rider): "
        "**+₹1.47 lakh** (primary) · **+₹0.69 lakh** (22% refund) · **−₹2.07 lakh** (full refund)."
    )


# ===========================================================================
# TAB 3: MARGINS & HOURS (Filter-responsive KPIs + aligned hourly + heatmap)
# ===========================================================================
with tab_explore:
    if filtered.empty:
        st.info(
            "No delivered orders match your current sidebar filters "
            f"(Weeks {week_range[0]}–{week_range[1]}, Cities: {sel_cities or 'none'}, "
            f"Bands: {sel_bands or 'none'}, Groups: {sel_groups or 'none'}). "
            "Night delivery launched in Week 9 — select Weeks 9–16 or include Day orders."
        )
    else:
        k = compute_kpis(filtered, scenario=scenario)
        cm_cls = "gain" if k["cm_after_store_per_order"] >= 0 else "loss"
        st.markdown(
            f"<div class='kpi-grid'>"
            + kpi_html("Delivered Orders", f"{k['orders']:,}", f"{k['unique_customers']:,} customers")
            + kpi_html("Net GMV", format_inr_compact(k["net_gmv"]), f"Gross {format_inr_compact(k['gross_gmv'])} · Ref {k['refund_rate_pct']:.2f}%")
            + kpi_html("AOV (Gross)", format_inr_indian(k["aov_gross"], 2), f"Disc {format_inr_indian(k['avg_discount'], 2)} · Fee {format_inr_indian(k['avg_delivery_fee'], 2)}")
            + kpi_html("Margin / Order", format_inr_indian(k["cm_after_store_per_order"], 2, plus=True), f"Pre-store {format_inr_indian(k['cm_before_store_per_order'], 2, plus=True)} · Store {format_inr_indian(k['avg_store_cost'], 2)}", cls=cm_cls)
            + kpi_html("Repeat Rate", f"{k['repeat_rate_pct']:.2f}%", f"{k['repeat_customers']:,} / {k['unique_customers']:,} customers")
            + kpi_html("On-Time %", f"{k['on_time_pct']:.2f}%", f"{k['avg_delivered_min']:.2f}m vs {k['avg_promised_min']:.1f}m prom")
            + "</div>"
            + f"<div class='sla-note'><b>SLA promise note:</b> {k['promise_note']}.</div>",
            unsafe_allow_html=True,
        )

        # Night vs Day Waterfall side-by-side (data-driven titles!)
        present_bands = [b for b in ("night", "day") if b in filtered["hour_band"].unique()]
        def wf_title(band_name: str) -> str:
            bk = compute_kpis(filtered[filtered["hour_band"] == band_name], scenario=scenario)
            cm_v = bk["cm_after_store_per_order"]
            status = "gain" if cm_v >= 0 else "loss"
            return f"{band_name.title()} margin: {format_inr_indian(cm_v, 2, plus=True)}/ord ({status}; pre-store {format_inr_indian(bk['cm_before_store_per_order'], 2, plus=True)})"

        if len(present_bands) == 2:
            w1, w2 = st.columns(2)
            with w1:
                show_chart(wf_title("night"), make_waterfall_fig(filtered, "night", scenario, height=305))
            with w2:
                show_chart(wf_title("day"), make_waterfall_fig(filtered, "day", scenario, height=305))
        else:
            b = present_bands[0]
            show_chart(wf_title(b), make_waterfall_fig(filtered, b, scenario, height=305))

        # TWO aligned single-axis hourly charts (gap at 04-05, data-driven titles!)
        fig_ord, fig_cm, ord_title, cm_title = make_aligned_hourly_figs(filtered, scenario=scenario)
        show_chart(ord_title, fig_ord)
        show_chart(cm_title, fig_cm)

        # Weekday x Hour orders heatmap (data-driven title!)
        fig_hm, hm_title = make_weekday_hour_heatmap(filtered, height=300)
        show_chart(hm_title, fig_hm)


# ===========================================================================
# TAB 3: DRILL-DOWN (CITY -> STORE -> ORDER)
# ===========================================================================
with tab_drill:
    if filtered.empty:
        st.info("No orders match the current sidebar filters. Widen Weeks, City, Hour Band, or Experiment Group to drill down.")
    else:
        st.markdown("#### Level 1 — City Summary")
        city_tbl = summarize_by_group(filtered, ["city"], scenario=scenario).sort_values("net_gmv", ascending=False)
        city_disp = city_tbl[
            ["city", "orders", "net_gmv", "aov_gross", "total_store_cost", "cm_pre_store", "cm_post_store", "repeat_rate_pct", "on_time_pct", "refund_rate_pct"]
        ].copy()
        city_disp["net_gmv"] = city_disp["net_gmv"].map(format_inr_indian)
        city_disp["aov_gross"] = city_disp["aov_gross"].map(lambda v: format_inr_indian(v, 2))
        city_disp["total_store_cost"] = city_disp["total_store_cost"].map(format_inr_indian)
        city_disp["cm_pre_store"] = city_disp["cm_pre_store"].map(lambda v: format_inr_indian(v, 2, plus=True))
        city_disp["cm_post_store"] = city_disp["cm_post_store"].map(lambda v: format_inr_indian(v, 2, plus=True))
        city_disp["repeat_rate_pct"] = city_disp["repeat_rate_pct"].map(lambda v: f"{v:.2f}%")
        city_disp["on_time_pct"] = city_disp["on_time_pct"].map(lambda v: f"{v:.2f}%")
        city_disp["refund_rate_pct"] = city_disp["refund_rate_pct"].map(lambda v: f"{v:.2f}%")
        city_disp.columns = ["City", "Orders", "Net GMV", "AOV", "Store Cost", "CM Pre-Store", "CM Post-Store", "Repeat %", "On-Time %", "Refund %"]
        st.dataframe(city_disp, width="stretch", hide_index=True)

        drill_city = st.selectbox("Drill into City → Stores:", options=city_tbl["city"].tolist())
        city_orders = filtered[filtered["city"] == drill_city]

        st.markdown(f"#### Level 2 — Store Summary ({drill_city})")
        store_tbl = summarize_by_group(city_orders, ["store_id", "night_enabled"], scenario=scenario)
        sn_city = store_nights_all[(store_nights_all["city"] == drill_city) & (store_nights_all["week_num"].isin(sel_weeks))]
        sn_agg = sn_city.groupby("store_id", as_index=False).agg(store_nights=("night_date_ist", "count"), grid_night_orders=("delivered_night_orders", "sum"))
        store_tbl = store_tbl.merge(sn_agg, on="store_id", how="left")
        store_tbl["night_ord_sn"] = np.where(store_tbl["store_nights"].fillna(0) > 0, store_tbl["grid_night_orders"] / store_tbl["store_nights"], np.nan)
        store_tbl = store_tbl.sort_values(["night_enabled", "store_id"], ascending=[False, True])

        st_disp = store_tbl[["store_id", "night_enabled", "orders", "net_gmv", "total_store_cost", "cm_post_store", "night_ord_sn", "repeat_rate_pct", "on_time_pct"]].copy()
        st_disp["net_gmv"] = st_disp["net_gmv"].map(format_inr_indian)
        st_disp["total_store_cost"] = st_disp["total_store_cost"].map(format_inr_indian)
        st_disp["cm_post_store"] = st_disp["cm_post_store"].map(lambda v: format_inr_indian(v, 2, plus=True))
        st_disp["night_ord_sn"] = st_disp["night_ord_sn"].map(lambda v: f"{v:.1f}" if pd.notna(v) else "—")
        st_disp["repeat_rate_pct"] = st_disp["repeat_rate_pct"].map(lambda v: f"{v:.2f}%")
        st_disp["on_time_pct"] = st_disp["on_time_pct"].map(lambda v: f"{v:.2f}%")
        st_disp.columns = ["Store ID", "Night Store", "Orders", "Net GMV", "Alloc Store Cost", "CM Post-Store", "Night Ord / SN", "Repeat %", "On-Time %"]
        st.dataframe(st_disp, width="stretch", hide_index=True)

        d1, d2, d3 = st.columns(3)
        with d1:
            drill_store = st.selectbox("Drill into Store → Orders:", options=store_tbl["store_id"].tolist())
        with d2:
            order_search = st.text_input("Search Order ID / Customer ID:", placeholder="e.g. O0236845")
        with d3:
            max_rows = st.selectbox("Max rows shown:", options=[100, 250, 500], index=0)

        store_orders = city_orders[city_orders["store_id"] == drill_store].copy()
        if order_search.strip():
            q = order_search.strip().upper()
            store_orders = store_orders[
                store_orders["order_id"].str.upper().str.contains(q, na=False)
                | store_orders["customer_id"].str.upper().str.contains(q, na=False)
            ]
        cm_col = f"cm_after_store_{scenario}"
        st.markdown(f"#### Level 3 — Orders ({drill_store} · {len(store_orders):,} matching)")
        show_cols = [
            "order_id", "created_at_ist", "customer_id", "hour_band", "experiment_group",
            "gmv", "discount", "delivery_fee", "refund_gmv", "promised_minutes", "delivered_minutes",
            "is_on_time", "rider_cost", "packaging_cost", "allocated_night_store_cost", cm_col,
        ]
        st.dataframe(
            store_orders.sort_values("created_at_ist", ascending=False).head(max_rows)[show_cols],
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            f"Download {drill_store} filtered orders (CSV)",
            data=store_orders[show_cols].to_csv(index=False).encode("utf-8"),
            file_name=f"{drill_store}_orders.csv",
            mime="text/csv",
        )


# ===========================================================================
# TAB 4: EXPERIMENT & NOVELTY (M4)
# ===========================================================================
with tab_exp:
    st.markdown(
        "**Plain conclusion:** Free delivery lifted night orders **+14.85%** overall (0.747 vs 0.650/user), "
        "lost **−₹7.47/assigned user** in total margin (p = 0.0204), did not clearly raise day orders or new night buyers, "
        "and showed **no measurable lift in week 8 (−0.03%, 95% CI: −7.1% to +7.5%)**."
    )
    show_chart("Free-delivery lift faded from +36.6% (W1) to no measurable lift in W8", make_weekly_lift_fig(wk_df, height=330))

    core = ["night_converted", "night_orders", "day_orders", "total_orders", "night_cm_primary", "day_cm_primary", "total_cm_primary"]
    itt_show = refs["m4_itt"][refs["m4_itt"]["metric"].isin(core)][
        ["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]
    ].copy()
    itt_show["p_value"] = itt_show["p_value"].map(fmt_p_str)
    itt_show.columns = ["Metric (per assigned user, n = 42,000)", "Control", "Free Delivery", "Diff", "CI Low", "CI High", "p-value"]
    st.dataframe(itt_show, width="stretch", hide_index=True)

    st.markdown("#### City Subgroup Results <span class='tag tag-exp'>EXPLORATORY</span>", unsafe_allow_html=True)
    cex = refs["m4_city"][["city", "n_control", "n_treat", "night_orders_lift_pct", "night_orders_lift_ci_low", "night_orders_lift_ci_high", "night_orders_p_raw", "night_orders_p_holm", "total_cm_diff"]].copy()
    cex["night_orders_p_raw"] = cex["night_orders_p_raw"].map(fmt_p_str)
    cex["night_orders_p_holm"] = cex["night_orders_p_holm"].map(fmt_p_str)
    cex["total_cm_diff"] = cex["total_cm_diff"].map(lambda v: format_inr_indian(v, 2, plus=True))
    cex.columns = ["City", "n Ctrl", "n Treat", "Night Lift %", "CI Low %", "CI High %", "p (raw)", "p (Holm)", "Total CM Diff"]
    st.dataframe(cex, width="stretch", hide_index=True)

    with st.expander("Randomisation balance, conditional AOV, and limitations"):
        bal = refs["m4_bal"][["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]].copy()
        bal["p_value"] = bal["p_value"].map(fmt_p_str)
        st.dataframe(bal, width="stretch", hide_index=True)
        st.caption("Conditional AOV (users who ordered only — selection caveat):")
        st.dataframe(refs["m4_aov"][["segment", "control_aov", "treat_aov", "diff", "ci_low", "ci_high"]], width="stretch", hide_index=True)
        for lim in refs["m4_sum"]["limitations"]:
            st.markdown(f"- {lim}")


# ===========================================================================
# TAB 5: THE 12 QUESTIONS (M3)
# ===========================================================================
with tab_q12:
    st.caption("Single source of truth: `sql/03_questions.sql` (and `sql/02_unit_economics.sql` for margin in Q6/Q7).")
    for item in refs["m3"]:
        df_q = pd.DataFrame(item["result"]).copy()
        if item["id"] == "Q12" and "pct_lift_vs_control" in df_q.columns:
            df_q["pct_lift_vs_control"] = df_q.apply(
                lambda r: "" if r["experiment_group"] == "control" else f"{float(r['pct_lift_vs_control']):+.2f}%",
                axis=1,
            )
        for c in ("duplicates_removed_total", "test_duplicates", "non_test_duplicates", "night_orders", "on_time_orders", "repeat_night_customers"):
            if c in df_q.columns:
                df_q[c] = df_q[c].astype(int)
        with st.expander(f"**{item['id']}:** {item['question']}", expanded=item["id"] in ("Q1", "Q6", "Q7", "Q12")):
            st.dataframe(df_q, width="stretch", hide_index=True)
            st.code(item["sql"], language="sql")


# ===========================================================================
# TAB 6: DATA QUALITY & AI JUDGMENT (M1 / M7)
# ===========================================================================
with tab_dq:
    st.markdown("#### Cleaning Pipeline Audit (M1)")
    st.dataframe(refs["cleaning_log"], width="stretch", hide_index=True)
    st.markdown("#### Key Data Traps & AI Judgment (M7)")
    st.markdown(
        "- **City spellings:** `102,359` raw rows standardized (`13` raw values → `4` canonical cities).\n"
        "- **Blank `delivered_minutes`:** `18,921` raw blanks = `8,793` `CANCELLED` + `10,128` `REFUNDED` (`0` blank `DELIVERED`).\n"
        "- **Two-AI workflow:** Built with **Antigravity**, independently cross-checked by **Claude**, and approved by **Mohd Amaan Arif**.\n"
        "- **Shared-assumption lesson:** Both Antigravity's first audit and Claude initially reported `17,469` UTC night/day flips (arbitrary raw-first tie-breaking). Deterministic `app`-first SQL gave `17,377` deduped all (`17,335` non-test; `17,710` raw). IST timestamps matched either way."
    )
