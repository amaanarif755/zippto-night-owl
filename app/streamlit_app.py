"""Zippto Night Owl — 5-Tab Executive Decision & Analytics App (complete UI/UX polish).

Design system:
- No sidebar; filters live only inside the Dashboard tab.
- One palette: night #3730A3, day #B45309, gain #0F766E, loss #B91C1C, neutral #64748B.
- Page #F8FAFC, surfaces #FFFFFF, text #0F172A, borders #E2E8F0.
- Sentence case everywhere, >=12px chart/table text, tabular figures, zero raw/duckdb at runtime.
"""

from pathlib import Path
import importlib
import json
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Guard against Streamlit Cloud hot-reload keeping older cached submodules after git push.
import app.ask_data as _ask_mod  # noqa: E402
if not hasattr(_ask_mod, "detect_provider"):
    importlib.reload(_ask_mod)
import app.charts as _charts_mod  # noqa: E402
if not hasattr(_charts_mod, "make_forecast_trajectory_chart"):
    importlib.reload(_charts_mod)

from app.ask_data import (  # noqa: E402
    MAX_LLM_REQUESTS_PER_SESSION,
    PRESET_QUESTIONS,
    PROVIDER_MODELS,
    PROVIDER_OPTIONS,
    detect_provider,
    execute_intent,
    parse_intent_local,
    route_with_llm,
)
from app.charts import (  # noqa: E402
    C_DAY,
    C_GAIN,
    C_LOSS,
    C_NEUTRAL,
    C_NIGHT,
    C_TEXT,
    PLOTLY_CONFIG,
    make_4a_ci_chart,
    make_city_exploratory_lift_chart,
    make_delivery_sla_tail_chart,
    make_experiment_effects_charts,
    make_forecast_model_backtest_chart,
    make_forecast_trajectory_chart,
    make_hourly_margin_chart,
    make_hourly_orders_chart,
    make_margin_bridge,
    make_margin_by_city,
    make_sim_city_bar,
    make_store_density_chart,
    make_weekday_heatmap,
    make_weekly_lift_chart,
    make_weekly_trend_charts,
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
    store_night_tier_summary,
    summarize_by_group,
    weekly_trend_df,
)

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Minimal, intentional CSS strictly for typography, spacing rhythm, subtle depth,
# responsive 6/3/2 metric grid, and card borders that config.toml cannot express.
st.markdown(
    """
    <style>
    [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }
    .block-container { padding-top: 1.25rem; padding-bottom: 2.5rem; max-width: 1320px; }

    /* Header bar */
    .hdr-wrap {
        display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;
        gap: 8px; margin-bottom: 6px;
    }
    .app-title { font-size: 28px; font-weight: 700; color: #0F172A; line-height: 1.15; margin: 0; letter-spacing: -0.02em; }
    .app-sub { font-size: 13.5px; color: #475569; margin: 0; }
    .meta-strip { display: flex; flex-wrap: wrap; gap: 6px; margin: 2px 0 8px 0; }
    .meta-chip {
        font-size: 12px; font-weight: 500; color: #334155; background: #FFFFFF;
        border: 1px solid #E2E8F0; border-radius: 999px; padding: 2px 10px;
        font-variant-numeric: tabular-nums;
    }
    .meta-chip-night { color: #312E81; background: #EEF2FF; border-color: #C7D2FE; }

    /* Typography scale */
    .section-head { font-size: 20px; font-weight: 700; color: #0F172A; margin: 18px 0 6px 0; line-height: 1.25; letter-spacing: -0.01em; }
    .sub-head { font-size: 15px; font-weight: 600; color: #0F172A; margin: 12px 0 4px 0; line-height: 1.3; }
    .chart-title { font-size: 16px; font-weight: 600; color: #0F172A; margin: 10px 0 2px 0; line-height: 1.3; }
    .chart-caption { font-size: 13px; color: #475569; margin: -4px 0 12px 0; line-height: 1.45; }
    .body-text { font-size: 15px; color: #0F172A; line-height: 1.5; }
    .muted-note { font-size: 13px; color: #475569; line-height: 1.45; }

    /* Hero & accent boxes */
    .hero-loss {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 4px solid #B91C1C;
        border-radius: 10px; padding: 12px 16px; margin: 2px 0 12px 0;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .dec-headline { font-size: 21px; font-weight: 700; color: #0F172A; line-height: 1.25; margin: 0 0 3px 0; letter-spacing: -0.01em; }
    .dec-sub { font-size: 15px; color: #B91C1C; font-weight: 600; margin: 0; font-variant-numeric: tabular-nums; }
    .sim-hero {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
        padding: 16px 20px; margin: 4px 0 12px 0;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    .sim-hero-gain { border-left: 4px solid #0F766E; }
    .sim-hero-loss { border-left: 4px solid #B91C1C; }
    .sim-kicker { font-size: 12.5px; color: #475569; font-weight: 600; margin-bottom: 2px; }
    .sim-big { font-size: 32px; font-weight: 700; line-height: 1.15; font-variant-numeric: tabular-nums; margin: 0; }
    .sim-verdict { font-size: 14.5px; color: #0F172A; margin: 6px 0 0 0; line-height: 1.4; }

    /* Pills & badges */
    .pill-proj {
        display: inline-block; background: #FEF3C7; color: #92400E; font-size: 12px;
        font-weight: 700; padding: 1px 7px; border-radius: 999px; border: 1px solid #D97706;
        vertical-align: middle; margin-left: 4px;
    }
    .pill-gain {
        display: inline-block; background: #F0FDFA; color: #0F766E; font-size: 12px;
        font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid #99F6E4;
    }
    .pill-loss {
        display: inline-block; background: #FEF2F2; color: #B91C1C; font-size: 12px;
        font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid #FECACA;
    }
    .pill-neutral {
        display: inline-block; background: #F1F5F9; color: #334155; font-size: 12px;
        font-weight: 600; padding: 2px 8px; border-radius: 999px; border: 1px solid #CBD5E1;
    }
    .pill-night {
        display: inline-block; background: #EEF2FF; color: #3730A3; font-size: 12px;
        font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid #C7D2FE;
    }

    /* Plan scenario strip */
    .scen-strip { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
    .scen-item {
        flex: 1 1 170px; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px;
        padding: 8px 12px; font-variant-numeric: tabular-nums;
    }
    .scen-lbl { font-size: 12px; color: #475569; }
    .scen-val { font-size: 17px; font-weight: 700; color: #0F172A; margin-top: 1px; }

    /* Question cards (Tab 5) */
    .q-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px;
        padding: 10px 14px; margin: 6px 0 4px 0;
        display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 8px;
    }
    .q-left { font-size: 14.5px; color: #0F172A; font-weight: 500; flex: 1 1 320px; }
    .q-ans { font-size: 14.5px; color: #0F172A; font-weight: 700; font-variant-numeric: tabular-nums; text-align: right; }

    /* Tabs polish */
    [data-testid="stTabs"] [role="tablist"] {
        overflow: visible !important; flex-wrap: nowrap !important;
        gap: 22px; border-bottom: 1px solid #E2E8F0; margin-bottom: 6px;
    }
    [data-testid="stTabs"] [role="tab"] { padding-top: 8px; padding-bottom: 10px; }
    [data-testid="stTabs"] [role="tab"] p { font-size: 14.5px !important; font-weight: 600 !important; }
    [data-testid="stTabs"] button[aria-label*="scroll" i] { display: none !important; }

    /* Cards, metrics, buttons, expanders */
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
        align-items: stretch !important;
    }
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
        display: flex !important;
        flex-direction: column !important;
    }
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stVerticalBlock"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="element-container"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stElementContainer"],
    [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) [data-testid="stMetric"] {
        flex: 1 1 auto !important;
        height: 100% !important;
    }
    [data-testid="stMetric"] {
        display: flex !important; flex-direction: column !important; justify-content: space-between !important;
        background: #FFFFFF !important; border-color: #E2E8F0 !important;
        border-radius: 10px !important; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        padding: 12px 14px !important;
    }
    [data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; font-size: 22px !important; font-weight: 700 !important; color: #0F172A !important; }
    [data-testid="stMetricLabel"] p {
        font-size: 13px !important; color: #475569 !important; font-weight: 500 !important;
        white-space: normal !important; overflow-wrap: break-word !important; line-height: 1.25 !important;
    }
    [data-testid="stMetricLabel"] div[data-testid="stMarkdownContainer"],
    [data-testid="stMetricLabel"] label,
    [data-testid="stMetricLabel"] > div {
        white-space: normal !important; overflow: visible !important; text-overflow: unset !important;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: #E2E8F0 !important; border-radius: 10px !important;
        background: #FFFFFF; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    [data-testid="stButton"] button, [data-testid="stDownloadButton"] button {
        border-radius: 8px !important; font-weight: 600 !important; font-size: 13.5px !important;
        transition: border-color 0.15s ease, background-color 0.15s ease;
    }
    [data-testid="stExpander"] {
        background: #FFFFFF; border-color: #E2E8F0 !important; border-radius: 8px !important;
    }
    [data-testid="stDataFrame"] { font-variant-numeric: tabular-nums; }
    [data-testid="stPopoverBody"] { max-height: 75vh; overflow-y: auto; }

    /* Responsive layout */
    @media (max-width: 900px) {
        .block-container { padding-left: 16px; padding-right: 16px; }
        .q-ans { text-align: left; }
    }
    @media (max-width: 600px) {
        .block-container { padding-top: 2.9rem; padding-left: 12px; padding-right: 12px; }
        .app-title { font-size: 24px; }
        .dec-headline { font-size: 18px; }
        .sim-big { font-size: 26px; }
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
def read_pdf_fresh(path_str: str, mtime_ns: int) -> bytes:
    """Cache PDF bytes keyed by mtime so redeploys never serve a stale report."""
    del mtime_ns
    return Path(path_str).read_bytes()


@st.cache_data(show_spinner=False)
def get_refs() -> dict:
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
        "bonus_4b": json.loads((PROC / "bonus_4b_summary.json").read_text(encoding="utf-8")) if (PROC / "bonus_4b_summary.json").exists() else None,
        "bonus_4b_bt": pd.read_csv(PROC / "bonus_4b_backtest.csv") if (PROC / "bonus_4b_backtest.csv").exists() else None,
        "bonus_4b_fc": pd.read_csv(PROC / "bonus_4b_forecast.csv") if (PROC / "bonus_4b_forecast.csv").exists() else None,
    }


def load_pdf_bytes(path: Path) -> bytes | None:
    if not path.exists():
        return None
    return read_pdf_fresh(str(path), path.stat().st_mtime_ns)


def render_chart(fig: go.Figure, title: str, caption: str, key: str | None = None) -> None:
    st.markdown(f"<div class='chart-title'>{title}</div>", unsafe_allow_html=True)
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=key)
    st.markdown(f"<div class='chart-caption'>{caption}</div>", unsafe_allow_html=True)


def fmt_p(p: float) -> str:
    return "<0.0001" if p < 0.0001 else f"{p:.4f}"


def fmt_est(v: float, signed: bool = False) -> str:
    if v == 0:
        return "0.00"
    if 0 < abs(v) < 0.0001:
        return f"{v:+.5f}" if signed else f"{v:.5f}"
    return f"{v:+.4f}" if signed else f"{v:.4f}"


def build_m3_answer_rows(m3_list: list[dict], orders_all: pd.DataFrame) -> tuple[list[dict], pd.DataFrame]:
    """Produce formatted headline answers for Tab 5 and a clean downloadable CSV."""
    by_id = {x["id"]: x for x in m3_list}
    post = orders_all[orders_all["is_since_launch"]]
    rows = []

    q1 = int(by_id["Q1"]["result"][0]["delivered_orders_16w"])
    rows.append(("Q1", by_id["Q1"]["question"], f"{q1:,} delivered orders", "sql/03_questions.sql"))

    q2_parts = [f"{r['city']} ₹{float(r['net_gmv'])/1e7:.2f} Cr" for r in by_id["Q2"]["result"]]
    rows.append(("Q2", by_id["Q2"]["question"], " · ".join(q2_parts), "sql/03_questions.sql"))

    q3 = by_id["Q3"]["result"][0]
    rows.append(("Q3", by_id["Q3"]["question"], f"{float(q3['night_order_share_pct']):.2f}% ({int(q3['night_orders']):,} / {int(q3['total_orders_since_launch']):,})", "sql/03_questions.sql"))

    q4 = {r["hour_band"]: r["aov_gross_gmv"] for r in by_id["Q4"]["result"]}
    rows.append(("Q4", by_id["Q4"]["question"], f"Night {format_inr_indian(q4['night'], 2)} · Day {format_inr_indian(q4['day'], 2)}", "sql/03_questions.sql"))

    q5 = {r["hour_band"]: r["on_time_pct"] for r in by_id["Q5"]["result"]}
    rows.append(("Q5", by_id["Q5"]["question"], f"Night {float(q5['night']):.2f}% (15m) · Day {float(q5['day']):.2f}% (10m)", "sql/03_questions.sql"))

    q6 = {r["hour_band"]: r for r in by_id["Q6"]["result"]}
    rows.append(("Q6", by_id["Q6"]["question"], f"Night {format_inr_indian(q6['night']['cm_after_store_primary'], 2, plus=True)} (pre-store {format_inr_indian(q6['night']['cm_before_store_primary'], 2, plus=True)}) · Day {format_inr_indian(q6['day']['cm_after_store_primary'], 2, plus=True)}", "sql/02 + 03"))

    q7 = by_id["Q7"]["result"][0]
    rows.append(("Q7", by_id["Q7"]["question"], f"{q7['city']} at {format_inr_indian(q7['cm_after_store_primary'], 2)}/order", "sql/02 + 03"))

    q8 = by_id["Q8"]["result"][0]
    rows.append(("Q8", by_id["Q8"]["question"], f"{float(q8['night_repeat_rate_pct']):.2f}% ({int(q8['repeat_night_customers']):,} / {int(q8['night_customers']):,})", "sql/03_questions.sql"))

    q9 = {r["hour_band"]: r["refund_rate_pct"] for r in by_id["Q9"]["result"]}
    rows.append(("Q9", by_id["Q9"]["question"], f"Night {float(q9['night']):.2f}% · Day {float(q9['day']):.2f}%", "sql/03_questions.sql"))

    q10 = by_id["Q10"]["result"][0]
    rows.append(("Q10", by_id["Q10"]["question"], f"{int(q10['duplicates_removed_total']):,} ({int(q10['non_test_duplicates']):,} non-test + {int(q10['test_duplicates']):,} test)", "sql/03_questions.sql"))

    q11 = int(by_id["Q11"]["result"][0]["raw_utc_rows"])
    rows.append(("Q11", by_id["Q11"]["question"], f"{q11:,} raw UTC rows", "sql/03_questions.sql"))

    q12 = {r["experiment_group"]: r for r in by_id["Q12"]["result"]}
    rows.append(("Q12", by_id["Q12"]["question"], f"{float(q12['free_delivery']['night_orders_per_user']):.4f} vs {float(q12['control']['night_orders_per_user']):.4f} ({float(q12['free_delivery']['pct_lift_vs_control']):+.2f}%)", "sql/03_questions.sql"))

    del post
    out = [{"id": i, "question": q, "answer": a, "sql_file": s} for i, q, a, s in rows]
    csv_df = pd.DataFrame(out)
    csv_df.columns = ["Question ID", "Question", "Answer", "SQL File"]
    return out, csv_df


orders_all = get_orders()
store_nights_all = get_store_nights()
sim_arms_df = get_sim_arms()
refs = get_refs()
all_cities = sorted(orders_all["city"].unique().tolist())
sim_cities = sorted(sim_arms_df["city"].unique().tolist())
memo_pdf_bytes = load_pdf_bytes(ROOT / "report" / "cfo_memo.pdf")
report_pdf_bytes = load_pdf_bytes(ROOT / "report" / "zippto_night_owl_report.pdf")

# Initialize filter, drill-down, and simulator session state once
PLAN_STORES = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
defaults = {
    "flt_cities": list(all_cities),
    "flt_band": "All",
    "flt_group": "All",
    "flt_weeks": (9, 16),
    "flt_refund": "primary",
    "drill_city": None,
    "drill_store": None,
    "drill_order_id": None,
    "sim_fee_ctrl": 25,
    "sim_ref_ctrl": "none",
    "sim_rider": 58,
    **{f"sim_st_{c}": PLAN_STORES.get(c, 4) for c in sim_cities},
    **{f"sim_ret_{c}": 100 for c in sim_cities},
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


def apply_sim_preset(fee: int, refund_mode: str, stores: dict[str, int], ret_pct: int = 100, rider: int = 58) -> None:
    st.session_state["sim_fee_ctrl"] = fee
    st.session_state["sim_ref_ctrl"] = refund_mode
    st.session_state["sim_rider"] = rider
    for c in sim_cities:
        st.session_state[f"sim_st_{c}"] = stores.get(c, 4)
        st.session_state[f"sim_ret_{c}"] = ret_pct


# ---------------------------------------------------------------------------
# Consistent, compact header on every tab
# ---------------------------------------------------------------------------
hdr_l, hdr_r = st.columns([4.2, 1.15], vertical_alignment="bottom")
with hdr_l:
    st.markdown(
        "<div class='hdr-wrap'>"
        "<h1 class='app-title'>Zippto Night Owl</h1>"
        "<div class='app-sub'>Night = 00:00–04:00 IST, 28 Sep to 22 Nov 2026</div>"
        "</div>"
        "<div class='meta-strip'>"
        f"<span class='meta-chip meta-chip-night'>Delivered: {len(orders_all):,} orders (16 weeks)</span>"
        f"<span class='meta-chip'>Since launch: {int(orders_all['is_since_launch'].sum()):,} orders</span>"
        "<span class='meta-chip'>4 cities · 16 night stores · 896 store-nights</span>"
        "<span class='meta-chip'>Experiment: 42,000 assigned users</span>"
        "</div>",
        unsafe_allow_html=True,
    )
with hdr_r:
    with st.popover("Guide & glossary", width="stretch"):
        st.markdown("**Where to look (30-second tour)**")
        st.markdown(
            "- **Decision:** The answer, 3 evidence charts, the plan, and PDF downloads.\n"
            "- **Dashboard:** Filter by city, hour, or week; drill down to a single order.\n"
            "- **Experiment:** Did free delivery work? Plus daytime spillover (**4A**).\n"
            "- **Simulator:** Test store cuts & fees, plus 4-week demand forecast (**4B**).\n"
            "- **Answers and data:** All 12 Qs + SQL, cleaning log, and Ask-the-data chat (**4C**)."
        )
        st.divider()
        st.markdown("**Plain-English glossary**")
        st.markdown(
            "- **GMV:** Total item value ordered (before refunds).\n"
            "- **AOV:** Average order value (`GMV ÷ orders`).\n"
            "- **Margin / CM:** Left after discount, rider, pack & store cost.\n"
            "- **Break-even (BE):** Orders/store-night needed to hit ₹0.\n"
            "- **ord/sn:** Night orders per store per night.\n"
            "- **P50 / P90:** Median & slowest-10% delivery time.\n"
            "- **ITT (per user):** Keeps 0-order users for a fair A/B test.\n"
            "- **95% CI / p-value:** Likely range; `p < 0.05` = unlikely luck.\n"
            "- **MAE / MAPE:** Forecast miss in orders/day and %."
        )

# Five short, plain-English tabs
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
# TAB 1: DECISION (30-second executive brief — headline + 4 cards + charts above fold)
# ===========================================================================
with tab_decision:
    full_ret = {c: 1.0 for c in PLAN_STORES}
    plan_prim_l = float(simulate_night_results(sim_arms_df, 25, PLAN_STORES, full_ret, 58.0, "none")["net_result_lakh"].sum())
    plan_r22_l = float(simulate_night_results(sim_arms_df, 25, PLAN_STORES, full_ret, 58.0, "22%")["net_result_lakh"].sum())
    plan_full_l = float(simulate_night_results(sim_arms_df, 25, PLAN_STORES, full_ret, 58.0, "full")["net_result_lakh"].sum())
    today_full_l = float(compute_kpis(post_all[post_all["is_night"]], scenario="ref100")["total_cm_after_store"] / 1e5)

    # 1. Headline hero box (compact so both charts fit above 1440x900 fold)
    st.markdown(
        f"<div class='hero-loss'>"
        f"<div class='dec-headline'>Night delivery lost {format_inr_compact(abs(night_all['total_cm_after_store']))} "
        f"in 8 weeks. End free night delivery.</div>"
        f"<div class='dec-sub'>{format_inr_indian(night_all['cm_after_store_per_order'], 2)} per night order "
        f"({night_all['orders']:,} orders across 896 store-nights)</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # 2. Four headline metric cards (clean native cards + plain 1-line summary — zero misleading ↑ arrows)
    dc1, dc2, dc3, dc4 = st.columns(4)
    dc1.metric(
        "Margin before store cost",
        format_inr_indian(night_all["cm_before_store_per_order"], 2, plus=True),
        border=True,
        help="Variable profit per night order BEFORE fixed dark-store rent/staff. Formula: 22% of (GMV − discount) + delivery fee − rider cost (₹58) − packaging (₹7). Positive in all 4 cities, meaning each extra order helps cover fixed costs.",
    )
    dc2.metric(
        "Store cost per order",
        format_inr_indian(night_all["avg_store_cost"], 2),
        border=True,
        help="Fixed dark-store night cost spread over delivered night orders (₹2,300 × 896 store-nights = ₹20,60,800 ÷ 29,343 orders). Includes every operating night, even zero-order nights. Fewer orders = higher cost per order.",
    )
    dc3.metric(
        "Free delivery: margin per user",
        format_inr_indian(float(itt_idx.loc["total_cm_primary", "diff"]), 2, plus=True),
        border=True,
        help="Experiment effect (free delivery minus control) on TOTAL margin (night + day) per assigned user across all 42,000 users — INCLUDING zero-order users for a fair A/B test. Excludes store cost and refunds. Not the same unit as −₹21.52/night order (p = 0.0204).",
    )
    dc4.metric(
        "Week 8 order lift",
        f"{wk8['lift_pct']:+.2f}%",
        border=True,
        help=f"Extra night orders in the free-delivery group vs control during the final week (16–22 Nov 2026). Likely range (95% CI): {wk8['lift_ci_low']:+.1f}% to {wk8['lift_ci_high']:+.1f}% (crosses 0%, p = 0.9940), so there is no measurable lift left after novelty fades.",
    )
    st.markdown(
        "<div class='chart-caption' style='margin:2px 0 8px 0;'>"
        "<b style='color:#0F766E;'>Positive before store cost</b> in all 4 cities &nbsp;·&nbsp; "
        "Fixed cost = <b>₹2,300 ÷ 32.7 ord/sn</b> &nbsp;·&nbsp; "
        "<b style='color:#B91C1C;'>Free delivery lost money</b> (p = 0.0204, pre-store &amp; pre-refund) &nbsp;·&nbsp; "
        "<b>Week 8:</b> no measurable lift.<br/>"
        "<b>Two different units:</b> <b>−₹21.52</b> is the actual loss <i>per night order</i> (after store cost); "
        "<b>−₹7.47</b> is the extra loss <i>per assigned user</i> from waiving the ₹25 fee (before store cost &amp; refunds)."
        "</div>",
        unsafe_allow_html=True,
    )

    # 3. Margin bridge & weekly novelty lift side by side
    c1, c2 = st.columns(2)
    with c1:
        fig_w, t_w, cap_w = make_margin_bridge(post_all, "night", "primary", height=295)
        render_chart(fig_w, t_w, cap_w, key="dec_bridge_night")
    with c2:
        fig_l, t_l, cap_l = make_weekly_lift_chart(wk_df, height=295)
        render_chart(fig_l, t_l, cap_l, key="dec_weekly_lift")

    # 4. Store density grouped by city + Eternal/Blinkit store-night maturity strip
    be_df = store_night_breakeven_df(store_nights_all, refs["m2_city_hb"], scenario="primary")
    fig_s, t_s, cap_s = make_store_density_chart(be_df, height=450)
    render_chart(fig_s, t_s, cap_s, key="dec_store_density")

    sn_tiers, sn_city_be = store_night_tier_summary(store_nights_all, refs["m2_city_hb"], scenario="primary")
    sn_chips = [
        f"<div class='scen-item'><div class='scen-lbl'>All store-nights hitting BE</div>"
        f"<div class='scen-val' style='color:{'#0F766E' if sn_tiers['pct_hit_be'] >= 50 else '#B91C1C'};'>{sn_tiers['at_or_above_be']} / {sn_tiers['total_store_nights']} ({sn_tiers['pct_hit_be']:.1f}%)</div></div>"
    ]
    for cr in sn_city_be.itertuples():
        col_c = "#0F766E" if cr.pct_hit_be >= 30 else ("#B45309" if cr.pct_hit_be > 0 else "#B91C1C")
        sn_chips.append(
            f"<div class='scen-item'><div class='scen-lbl'>{cr.city} nights hitting BE</div>"
            f"<div class='scen-val' style='color:{col_c};'>{cr.hit_be} / {cr.store_nights} ({cr.pct_hit_be:.1f}%)</div></div>"
        )
    st.markdown(
        "<div class='scen-strip' style='margin:0 0 12px 0;'>" + "".join(sn_chips) + "</div>"
        f"<div class='chart-caption' style='margin-top:2px;'>Dark-store maturity (primary formula): "
        f"<b>{sn_tiers['sub_scale_lt30']}</b> sub-scale (&lt;30 orders), "
        f"<b>{sn_tiers['ramping_30_39']}</b> ramping (30–39), "
        f"<b>{sn_tiers['near_be_40_to_be']}</b> near break-even (40–BE), "
        f"<b>{sn_tiers['at_or_above_be']}</b> profitable (≥BE). "
        f"Night CM is <b>{night_all['cm_pct_gmv']:+.2f}% of gross GMV</b> (take rate {night_all['take_rate_pct']:.1f}%).</div>",
        unsafe_allow_html=True,
    )

    # 5. What we should do (3-option decision comparison + PROJECTION)
    all4_stores = {c: 4 for c in PLAN_STORES}
    today_prim_l = float(night_all["total_cm_after_store"] / 1e5)
    fee4_prim_l = float(simulate_night_results(sim_arms_df, 25, all4_stores, full_ret, 58.0, "none")["net_result_lakh"].sum())
    fee4_full_l = float(simulate_night_results(sim_arms_df, 25, all4_stores, full_ret, 58.0, "full")["net_result_lakh"].sum())
    with st.container(border=True):
        st.markdown("**What we should do** <span class='pill-proj'>PROJECTION</span>", unsafe_allow_html=True)
        st.markdown(
            "1. **Restore the ₹25 night fee** in all 4 cities now.\n"
            "2. **Run a 2-week fee-only baseline** with every city at 4 stores.\n"
            "3. **Then trial 2 night stores** in Gurugram and Hyderabad for 6 weeks. Bengaluru and Mumbai stay at 4."
        )
        opt_df = pd.DataFrame([
            {
                "Option (8-week night run rate)": "A. Keep today (₹0/₹25 mix, 16 stores)",
                "Evidence": "Actual",
                "Primary formula": format_inr_compact(today_prim_l * 1e5, plus=True),
                "Full refund write-off": format_inr_compact(today_full_l * 1e5, plus=True),
                "Key risk": "Ongoing loss; novelty already faded",
            },
            {
                "Option (8-week night run rate)": "B. Restore ₹25 fee only (16 stores)",
                "Evidence": "PROJECTION",
                "Primary formula": format_inr_compact(fee4_prim_l * 1e5, plus=True),
                "Full refund write-off": format_inr_compact(fee4_full_l * 1e5, plus=True),
                "Key risk": "Safe baseline, still loses money",
            },
            {
                "Option (8-week night run rate)": "C. Recommended 4/4/2/2 plan (12 stores)",
                "Evidence": "PROJECTION",
                "Primary formula": format_inr_compact(plan_prim_l * 1e5, plus=True),
                "Full refund write-off": format_inr_compact(plan_full_l * 1e5, plus=True),
                "Key risk": "2-store retention & rider cost untested",
            },
        ])
        st.dataframe(opt_df, hide_index=True, width="stretch")
        st.markdown(
            "<div class='scen-strip'>"
            f"<div class='scen-item'><div class='scen-lbl'>Plan primary (8 wk)</div><div class='scen-val' style='color:#0F766E;'>+₹{plan_prim_l:.2f} lakh</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Plan 22% refund (8 wk)</div><div class='scen-val' style='color:#0F766E;'>+₹{plan_r22_l:.2f} lakh</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Plan full refund (8 wk)</div><div class='scen-val' style='color:#B91C1C;'>−₹{abs(plan_full_l):.2f} lakh</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Today, full refund (8 wk)</div><div class='scen-val' style='color:#B91C1C;'>−₹{abs(today_full_l):.2f} lakh</div></div>"
            "</div>",
            unsafe_allow_html=True,
        )

    # 6. When to stop & What we do not know
    p1, p2 = st.columns(2)
    with p1:
        with st.container(border=True):
            st.markdown("<span class='pill-loss'>When to stop</span>", unsafe_allow_html=True)
            st.markdown(
                "- Close a trial city if night margin after store cost stays negative over 6 weeks.\n"
                "- Or if 15-minute on-time delivery drops more than 10 points below that city's 2-week fee-only period.\n"
                "- Uses the primary margin formula unless Finance confirms a different refund cost."
            )
    with p2:
        with st.container(border=True):
            st.markdown("<span class='pill-neutral'>What we do not know</span>", unsafe_allow_html=True)
            st.markdown(
                "- Which 2 stores to keep in Gurugram and Hyderabad (we lack store location and distance data).\n"
                "- How many orders and rider costs survive after cutting stores (untested).\n"
                "- Whether 8 weeks is long enough to see lasting customer habit."
            )

    # 7. Download buttons (mtime-keyed so never stale after push!)
    dl1, dl2, _ = st.columns([1.3, 1.5, 2.2])
    if memo_pdf_bytes:
        dl1.download_button("Download memo (1-page PDF)", data=memo_pdf_bytes, file_name="zippto_cfo_memo.pdf", mime="application/pdf", type="primary", width="stretch", key="dl_dec_memo")
    if report_pdf_bytes:
        dl2.download_button("Download full report (PDF)", data=report_pdf_bytes, file_name="zippto_night_owl_report.pdf", mime="application/pdf", width="stretch", key="dl_dec_report")

    # Compact pointer to all 3 bonus modules
    st.markdown(
        "<div class='meta-strip' style='margin-top:10px;'>"
        "<span class='meta-chip'><b>Try next →</b></span>"
        "<span class='meta-chip'><b>Bonus 4A:</b> Daytime spillover → <i>Experiment</i></span>"
        "<span class='meta-chip'><b>Bonus 4B:</b> 4-week forecast → <i>Simulator</i></span>"
        "<span class='meta-chip meta-chip-night'><b>Bonus 4C:</b> Ask the data (offline or your own API key) → <i>Answers and data</i></span>"
        "</div>",
        unsafe_allow_html=True,
    )


# ===========================================================================
# TAB 2: DASHBOARD (filters live ONLY here)
# ===========================================================================
with tab_dashboard:
    st.caption("Pick a city, hour band, or week below to explore — then open **Stores and orders** to click down to a single receipt.")
    with st.container(border=True):
        f_top_l, f_top_r = st.columns([2.2, 1.0], vertical_alignment="bottom")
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
                help="Week range (1–16). Week 1 starts 3 Aug 2026. Pre-launch = W1–W8 (day only, 0 night orders). Night delivery & free-delivery test launched in week 9 (28 Sep – 22 Nov 2026).",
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
        k = compute_kpis(filtered, scenario=refund_mode)
        m_cols = st.columns(6)
        m_cols[0].metric(
            "Orders",
            f"{k['orders']:,}",
            border=True,
            help="Delivered orders: total completed orders inside your selected filters after cleaning. Excludes 3,702 duplicate rows, 900 test orders, 10,005 refund logs (-R), and 8,661 cancelled orders.",
        )
        m_cols[1].metric(
            "Net GMV",
            format_inr_compact(k["net_gmv"]),
            border=True,
            help="Net GMV (Gross Merchandise Value minus refunds): total rupee value of items sold in the selected orders after subtracting linked refund amounts (-R rows, matched to their parent order's date and hour band).",
        )
        m_cols[2].metric(
            "Average order value",
            format_inr_indian(k["aov_gross"], 2),
            border=True,
            help="AOV (Average Order Value): average basket size before refunds or delivery fees. Formula: total gross GMV ÷ delivered orders. Smaller baskets at night earn less 22% margin per order.",
        )
        margin_lbl = "Margin per order (night and day combined)" if sel_band == "All" else "Margin per order"
        m_cols[3].metric(
            margin_lbl,
            format_inr_indian(k["cm_after_store_per_order"], 2, plus=True),
            border=True,
            help="Contribution Margin (profit per order): 22% of (GMV − discount) + delivery fee − rider cost (₹34–₹58 by hour) − packaging (₹7) − refund adjustment (if selected) − fixed night store cost (₹2,300 ÷ store-night orders, frozen before filtering so filters never distort costs).",
        )
        m_cols[4].metric(
            "Repeat rate",
            f"{k['repeat_rate_pct']:.2f}%",
            border=True,
            help="Repeat rate: % of unique customers in the current filtered slice who placed 2 or more delivered orders. Formula: repeat customers ÷ distinct customers. Recalculated dynamically when you change filters.",
        )
        m_cols[5].metric(
            "On-time delivery",
            f"{k['on_time_pct']:.2f}%",
            border=True,
            help="On-time % (SLA): % of delivered orders arriving within promised_minutes (exact match counts as on-time). Caution: night promises 15 min while day promises 10 min, so night and day % are NOT apples-to-apples speed comparisons.",
        )
        st.caption(f"Delivery promise note: {k['promise_note']}.")
        # Stripe / Eternal / DoorDash contextual ratio strip (reactive to every filter)
        cm_col_hex = "#0F766E" if k["cm_pct_gmv"] >= 0 else "#B91C1C"
        st.markdown(
            "<div class='scen-strip' style='margin:2px 0 12px 0;'>"
            f"<div class='scen-item'><div class='scen-lbl'>Share Zippto keeps (take rate)</div><div class='scen-val'>{k['take_rate_pct']:.2f}%</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Profit % of order value (CM)</div><div class='scen-val' style='color:{cm_col_hex};'>{k['cm_pct_gmv']:+.2f}%</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Typical / slowest 10% (P50 / P90)</div><div class='scen-val'>{k['p50_delivered_min']:.1f}m / {k['p90_delivered_min']:.1f}m</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Refunds (% of order value)</div><div class='scen-val'>{k['refund_rate_pct']:.2f}%</div></div>"
            "</div>",
            unsafe_allow_html=True,
        )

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

            f_ct, t_ct, c_ct = make_margin_by_city(filtered, refund_mode, height=295)
            render_chart(f_ct, t_ct, c_ct, key="dash_margin_city")

        # ---- View 2: Time ----
        elif dash_view == "Time":
            f_ho, t_ho, c_ho = make_hourly_orders_chart(filtered, refund_mode, height=270)
            render_chart(f_ho, t_ho, c_ho, key="dash_hr_orders")
            f_hm, t_hm, c_hm = make_hourly_margin_chart(filtered, refund_mode, height=285)
            render_chart(f_hm, t_hm, c_hm, key="dash_hr_margin")
            f_wx, t_wx, c_wx = make_weekday_heatmap(filtered, height=300)
            render_chart(f_wx, t_wx, c_wx, key="dash_wx_heatmap")
            # DoorDash/Uber tail-risk speed chart + Eternal weekly trend (no dual axes)
            f_sla, t_sla, c_sla = make_delivery_sla_tail_chart(filtered, height=265)
            render_chart(f_sla, t_sla, c_sla, key="dash_sla_tail")
            wk_tbl = weekly_trend_df(filtered, scenario=refund_mode)
            if len(wk_tbl["week_num"].unique()) >= 2:
                (f_wo, t_wo, c_wo), (f_wm, t_wm, c_wm) = make_weekly_trend_charts(wk_tbl, height=250)
                wt1, wt2 = st.columns(2)
                with wt1:
                    render_chart(f_wo, t_wo, c_wo, key="dash_wk_orders")
                with wt2:
                    render_chart(f_wm, t_wm, c_wm, key="dash_wk_margin")

        # ---- View 3: Stores and orders (City -> Store -> Order drill-down) ----
        else:
            valid_cities = sorted(filtered["city"].unique().tolist())
            if st.session_state["drill_city"] not in valid_cities:
                st.session_state["drill_city"] = None
                st.session_state["drill_store"] = None
                st.session_state["drill_order_id"] = None

            d_city = st.session_state["drill_city"]
            d_store = st.session_state["drill_store"]

            crumb_parts = ["All cities"]
            if d_city:
                crumb_parts.append(d_city)
            if d_store:
                crumb_parts.append(d_store)
            bc_l, bc_r = st.columns([4, 1], vertical_alignment="center")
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
                    st.session_state["drill_city"] = ct_show.iloc[sel_rows[0]]["City"]
                    st.session_state["drill_store"] = None
                    st.session_state["drill_order_id"] = None
                    st.rerun()

            elif d_store is None:
                st.caption(f"Select a store row in {d_city} to inspect its orders.")
                c_orders = filtered[filtered["city"] == d_city]
                st_df = summarize_by_group(c_orders, ["store_id", "night_enabled"], scenario=refund_mode)
                sn_city = store_nights_all[(store_nights_all["city"] == d_city) & (store_nights_all["week_num"].isin(sel_weeks))]
                sn_agg = sn_city.groupby("store_id", as_index=False).agg(sn_cnt=("night_date_ist", "count"), sn_ord=("delivered_night_orders", "sum"))
                st_df = st_df.merge(sn_agg, on="store_id", how="left")
                st_df["ord_per_sn"] = np.where(st_df["sn_cnt"].fillna(0) > 0, st_df["sn_ord"] / st_df["sn_cnt"], np.nan)
                be_map_city = refs["m2_city_hb"][refs["m2_city_hb"]["hour_band"] == "night"].set_index("city")["breakeven_orders_primary"].to_dict()
                city_be_val = float(be_map_city.get(d_city, 47.0))
                st_df["status"] = np.where(
                    ~st_df["night_enabled"],
                    "Day only",
                    np.where(
                        st_df["ord_per_sn"].isna(),
                        "No night ops",
                        np.where(
                            st_df["ord_per_sn"] >= city_be_val,
                            "At/above BE",
                            np.where(st_df["ord_per_sn"] >= 40.0, "Near BE", "Sub-scale"),
                        ),
                    ),
                )
                st_df = st_df.sort_values(["night_enabled", "store_id"], ascending=[False, True]).reset_index(drop=True)

                st_show = pd.DataFrame({
                    "Store": st_df["store_id"],
                    "Night enabled": np.where(st_df["night_enabled"], "Yes", "No"),
                    "Status": st_df["status"],
                    "Orders": st_df["orders"],
                    "Net GMV (₹)": st_df["net_gmv"].round(0),
                    "Store cost (₹)": st_df["total_store_cost"].round(0),
                    "Margin per order (₹)": st_df["cm_post_store"].round(2),
                    "CM % GMV": st_df["cm_pct_gmv"].round(2),
                    "Night ord/sn": st_df["ord_per_sn"].round(1),
                    "P90 (m)": st_df["p90_delivered_min"].round(1),
                    "Refund (%)": st_df["refund_rate_pct"].round(2),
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
                        "CM % GMV": st.column_config.NumberColumn(format="%.2f%%"),
                        "Night ord/sn": st.column_config.NumberColumn(format="%.1f"),
                        "P90 (m)": st.column_config.NumberColumn(format="%.1f"),
                        "Refund (%)": st.column_config.NumberColumn(format="%.2f%%"),
                        "On-time (%)": st.column_config.NumberColumn(format="%.2f%%"),
                    },
                )
                sel_rows = evt.selection.rows if evt and hasattr(evt, "selection") else []
                if sel_rows:
                    st.session_state["drill_store"] = st_show.iloc[sel_rows[0]]["Store"]
                    st.session_state["drill_order_id"] = None
                    st.rerun()

            else:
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

                    if s_view.empty:
                        st.info("No matching order ID or customer ID in this store slice.")
                    else:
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
                        order_cm = float(chosen_row[cm_col])
                        cm_pill = "pill-gain" if order_cm >= 0 else "pill-loss"
                        with st.container(border=True):
                            st.markdown(
                                f"**Margin calculation for order {chosen_row['order_id']}** "
                                f"<span class='{cm_pill}'>{format_inr_indian(order_cm, 2, plus=True)}</span>  \n"
                                f"<span class='muted-note'>{chosen_row['store_id']} · {chosen_row['hour_band'].title()} · "
                                f"{pd.to_datetime(chosen_row['created_at_ist']).strftime('%d %b %Y %H:%M IST')} · "
                                f"{'Free delivery' if chosen_row['experiment_group'] == 'free_delivery' else 'Control'}</span>",
                                unsafe_allow_html=True,
                            )
                            st.dataframe(order_margin_breakdown(chosen_row, scenario=refund_mode), hide_index=True, width="stretch")


# ===========================================================================
# TAB 3: EXPERIMENT (Complete Stage 4 redesign + Bonus 4A)
# ===========================================================================
with tab_experiment:
    m4_sum = refs["m4_sum"]
    itt_raw = refs["m4_itt"]
    itt_m = itt_raw.set_index("metric")

    # Verdict hero
    st.caption("Compares **21,098 users** offered ₹0 night delivery vs **20,902** who paid ₹25 — keeping users with zero orders so the test stays fair.")
    st.markdown(
        f"<div class='hero-loss'>"
        f"<div class='dec-headline'>Verdict: End free night delivery and restore the ₹25 fee.</div>"
        f"<div class='dec-sub'>Free delivery lifted night orders {itt_m.loc['night_orders','lift_pct']:+.2f}% overall, "
        f"lost {format_inr_indian(float(itt_m.loc['total_cm_primary','diff']), 2, plus=True)} per user "
        f"(before store cost &amp; refunds, p = {fmt_p(float(itt_m.loc['total_cm_primary','p_value']))}), "
        f"and had no measurable lift in week 8 ({wk8['lift_pct']:+.2f}%).</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # 4 experiment KPI cards (distinct labels from Decision tab!)
    ec1, ec2, ec3, ec4 = st.columns(4)
    ec1.metric(
        "Night orders lift (8 wk)",
        f"{itt_m.loc['night_orders','lift_pct']:+.2f}%",
        border=True,
        help="Relative % increase in delivered night orders per assigned user (0.7467 in free delivery vs 0.6501 in control, p < 0.0001). Includes all 42,000 assigned users (ITT). Overstates long-term lift because week 1 was +36.6% and week 8 was −0.03%.",
    )
    ec2.metric(
        "Night conversion change",
        f"{100.0 * itt_m.loc['night_converted','diff']:+.2f} pp",
        border=True,
        help="Conversion = % of assigned users who placed at least 1 night order (21.53% free delivery vs 21.18% control; pp = percentage points). p = 0.3773 means free delivery did NOT clearly attract new night shoppers.",
    )
    ec3.metric(
        "Total margin diff / user",
        format_inr_indian(float(itt_m.loc["total_cm_primary", "diff"]), 2, plus=True),
        border=True,
        help="Total contribution margin difference (night + day) per assigned user, free delivery minus control, BEFORE store cost and refunds (₹364.37 vs ₹371.84). 95% CI: −₹13.67 to −₹1.16 (p = 0.0204). Statistically significant loss.",
    )
    ec4.metric(
        "Week 8 lift (final week)",
        f"{wk8['lift_pct']:+.2f}%",
        border=True,
        help=f"Final-week check for novelty decay (16–22 Nov 2026). 95% likely range: {wk8['lift_ci_low']:+.1f}% to {wk8['lift_ci_high']:+.1f}% (p = {fmt_p(float(wk8['p_value']))}). Because the range spans 0%, there is no measurable lift left.",
    )

    # Core effects dot-plots (one panel per unit!)
    (fo, to, co), (fc, tc, cc) = make_experiment_effects_charts(itt_raw, height=240)
    p_l, p_r = st.columns(2)
    with p_l:
        render_chart(fo, to, co, key="exp_eff_orders")
    with p_r:
        render_chart(fc, tc, cc, key="exp_eff_margin")

    # Weekly novelty decay + compact phase strip
    fig_ex, t_ex, c_ex = make_weekly_lift_chart(wk_df, height=300)
    render_chart(fig_ex, t_ex, c_ex, key="exp_weekly_lift")
    phases = m4_sum["novelty_phases"]
    phase_cards = []
    for ph in phases:
        lp = float(ph["lift_pct"])
        lp_txt = f"{lp:+.2f}%" if abs(lp) < 0.1 else f"{lp:+.1f}%"
        phase_cards.append(
            f"<div class='scen-item'><div class='scen-lbl'>{ph['weeks']}</div>"
            f"<div class='scen-val'>{lp_txt} lift "
            f"<span class='muted-note'>(p = {fmt_p(ph['p_value'])})</span></div></div>"
        )
    st.markdown("<div class='scen-strip'>" + "".join(phase_cards) + "</div>", unsafe_allow_html=True)

    # Formatted plain-English core effects table + full stats in expander
    st.markdown("<div class='sub-head'>Core results across all 42,000 assigned users</div>", unsafe_allow_html=True)
    core_specs = [
        ("night_converted", "Placed >=1 night order (%)", lambda v: f"{100*v:.2f}%", lambda v: f"{100*v:+.2f} pp"),
        ("night_orders", "Night orders per user", lambda v: f"{v:.4f}", lambda v: f"{v:+.4f}"),
        ("day_orders", "Day orders per user", lambda v: f"{v:.4f}", lambda v: f"{v:+.4f}"),
        ("total_orders", "Total orders per user", lambda v: f"{v:.4f}", lambda v: f"{v:+.4f}"),
        ("night_cm_primary", "Night margin per user (pre-store)", lambda v: format_inr_indian(v, 2), lambda v: format_inr_indian(v, 2, plus=True)),
        ("day_cm_primary", "Day margin per user (pre-refund)", lambda v: format_inr_indian(v, 2), lambda v: format_inr_indian(v, 2, plus=True)),
        ("total_cm_primary", "Total margin per user (pre-store)", lambda v: format_inr_indian(v, 2), lambda v: format_inr_indian(v, 2, plus=True)),
    ]
    itt_fmt_rows = []
    for key, label, f_lvl, f_diff in core_specs:
        r = itt_m.loc[key]
        itt_fmt_rows.append({
            "Metric": label,
            "Control (20,902)": f_lvl(float(r["control_mean"])),
            "Free delivery (21,098)": f_lvl(float(r["treat_mean"])),
            "Difference": f_diff(float(r["diff"])),
            "Likely range (95%)": f"[{f_diff(float(r['ci_low']))}, {f_diff(float(r['ci_high']))}]",
            "p-value": fmt_p(float(r["p_value"])),
        })
    st.dataframe(pd.DataFrame(itt_fmt_rows), hide_index=True, width="stretch")

    with st.expander("Full statistics table (all 14 metrics, bootstrap p-values, and refund sensitivities)"):
        full_itt = itt_raw[["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "lift_pct", "p_value", "p_bootstrap"]].copy()
        for col in ("control_mean", "treat_mean", "diff", "ci_low", "ci_high"):
            full_itt[col] = full_itt[col].map(lambda v: fmt_est(float(v), signed=col in ("diff", "ci_low", "ci_high")))
        full_itt["lift_pct"] = full_itt["lift_pct"].map(lambda v: f"{float(v):+.2f}%")
        full_itt["p_value"] = full_itt["p_value"].map(fmt_p)
        full_itt["p_bootstrap"] = full_itt["p_bootstrap"].map(fmt_p)
        full_itt.columns = ["Metric", "Control", "Free delivery", "Diff", "Low (95%)", "High (95%)", "Lift (%)", "p (Welch/z)", "p (bootstrap)"]
        st.dataframe(full_itt, hide_index=True, width="stretch")

    # Randomisation balance check & conditional AOV
    bal_l, bal_r = st.columns([1.3, 1.0])
    with bal_l:
        with st.container(border=True):
            st.markdown("**Randomisation check (pre-launch weeks 1–8)**")
            srm_p = float(m4_sum["srm"]["p_value"])
            cmix_p = float(m4_sum["city_mix_chi2"]["p_value"])
            st.markdown(
                f"<span class='pill-gain'>Group split balanced (p = {fmt_p(srm_p)})</span> &nbsp;"
                f"<span class='pill-gain'>City mix balanced (p = {fmt_p(cmix_p)})</span>",
                unsafe_allow_html=True,
            )
            st.markdown(
                "<div class='muted-note' style='margin-top:6px;'>"
                "Pre-launch orders, GMV, margin, and AOV match across groups. Two secondary checks were slightly imbalanced "
                "(any pre-launch order +1.05 pp, p = 0.0017; signup tenure +2.95 days, p = 0.0088). "
                "Adjusting for baseline activity widens the total margin loss from −₹7.47 to −₹10.04/user, so the conclusion holds."
                "</div>",
                unsafe_allow_html=True,
            )
            with st.expander("Show pre-launch balance table"):
                bdf = refs["m4_bal"][["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]].copy()
                bdf["p_value"] = bdf["p_value"].map(fmt_p)
                bdf.columns = ["Pre-launch metric", "Control", "Free delivery", "Difference", "Low (95%)", "High (95%)", "p-value"]
                st.dataframe(bdf, hide_index=True, width="stretch")
    with bal_r:
        with st.container(border=True):
            st.markdown("**Average order value** <span class='pill-neutral'>Ordering users only</span>", unsafe_allow_html=True)
            aov_df = refs["m4_aov"].copy()
            night_aov = aov_df[aov_df["segment"].str.contains("Night")].iloc[0]
            st.markdown(
                f"<div class='body-text' style='margin-top:6px;'>Night basket size barely moved: "
                f"<b>{format_inr_indian(float(night_aov['treat_aov']), 2)}</b> vs "
                f"<b>{format_inr_indian(float(night_aov['control_aov']), 2)}</b> "
                f"({float(night_aov['diff']):+.2f}, p = {fmt_p(float(night_aov['p_value_cluster_z']))}).</div>"
                "<div class='muted-note' style='margin-top:6px;'>Caveat: AOV only covers customers who placed an order, so it is not a randomised user-level comparison.</div>",
                unsafe_allow_html=True,
            )
            with st.expander("Show AOV table"):
                a_show = aov_df[["segment", "control_aov", "treat_aov", "diff", "ci_low", "ci_high", "p_value_cluster_z"]].copy()
                a_show["control_aov"] = a_show["control_aov"].map(lambda v: format_inr_indian(float(v), 2))
                a_show["treat_aov"] = a_show["treat_aov"].map(lambda v: format_inr_indian(float(v), 2))
                a_show["diff"] = a_show["diff"].map(lambda v: f"{float(v):+.2f}")
                a_show["ci_low"] = a_show["ci_low"].map(lambda v: f"{float(v):+.2f}")
                a_show["ci_high"] = a_show["ci_high"].map(lambda v: f"{float(v):+.2f}")
                a_show["p_value_cluster_z"] = a_show["p_value_cluster_z"].map(fmt_p)
                a_show.columns = ["Segment", "Control", "Free delivery", "Diff (₹)", "Low (₹)", "High (₹)", "p-value"]
                st.dataframe(a_show, hide_index=True, width="stretch")

    # City subgroup readout (EXPLORATORY)
    st.markdown("<div class='sub-head'>City results <span class='pill-proj'>EXPLORATORY</span></div>", unsafe_allow_html=True)
    fig_ce, t_ce, c_ce = make_city_exploratory_lift_chart(refs["m4_city"], height=235)
    render_chart(fig_ce, t_ce, c_ce, key="exp_city_lift")
    with st.expander("Show exploratory city table"):
        cex = refs["m4_city"][["city", "n_control", "n_treat", "night_orders_lift_pct", "night_orders_lift_ci_low", "night_orders_lift_ci_high", "night_orders_p_raw", "night_orders_p_holm", "total_cm_diff"]].copy()
        cex["night_orders_lift_pct"] = cex["night_orders_lift_pct"].map(lambda v: f"{float(v):+.2f}%")
        cex["night_orders_lift_ci_low"] = cex["night_orders_lift_ci_low"].map(lambda v: f"{float(v):+.1f}%")
        cex["night_orders_lift_ci_high"] = cex["night_orders_lift_ci_high"].map(lambda v: f"{float(v):+.1f}%")
        cex["night_orders_p_raw"] = cex["night_orders_p_raw"].map(fmt_p)
        cex["night_orders_p_holm"] = cex["night_orders_p_holm"].map(fmt_p)
        cex["total_cm_diff"] = cex["total_cm_diff"].map(lambda v: format_inr_indian(float(v), 2, plus=True))
        cex.columns = ["City", "Control users", "Free delivery users", "Night lift", "Low (95%)", "High (95%)", "p (raw)", "p (adjusted)", "Total margin diff"]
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
        b_l, b_r = st.columns(2)
        with b_l:
            with st.container(border=True):
                st.markdown("**1. Randomised evidence** <span class='pill-gain'>Causal</span>", unsafe_allow_html=True)
                st.markdown(
                    f"Free-delivery users placed **{r4['treat_mean']:.4f}** day orders vs **{r4['control_mean']:.4f}** for control — "
                    f"a difference of **{r4['diff']:+.4f} day orders/user** ({r4['lift_pct']:+.2f}%, likely range 95%: "
                    f"**[{r4['ci_low']:+.4f}, {r4['ci_high']:+.4f}]**, p = {fmt_p(r4['p_value'])}). No clear change."
                )
        with b_r:
            with st.container(border=True):
                st.markdown("**2. Matched comparison** <span class='pill-neutral'>Observational — not causal</span>", unsafe_allow_html=True)
                st.markdown(
                    f"Across **{u4['strata_matched']}** of {u4['total_strata_city_x_pre_day']} exact (city, pre-launch day orders) strata "
                    f"(**{u4['night_users_matched']:,}** of {u4['night_users_all']:,} night users matched, {u4['night_match_rate_pct']:.2f}%), "
                    f"both groups started at **{m4['pre_day_mean_both']:.4f}** day orders. Difference-in-differences: "
                    f"**{m4['did_estimate']:+.4f} day orders/user** (95% CI: **[{m4['ci_low']:+.4f}, {m4['ci_high']:+.4f}]**, p = {fmt_p(m4['p_value'])})."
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

    # Limitations
    with st.expander("Experiment limitations"):
        for lim in m4_sum["limitations"]:
            st.markdown(f"- {lim}")


# ===========================================================================
# TAB 4: SIMULATOR & BONUS 4B FORECAST
# ===========================================================================
with tab_simulator:
    sim_mode = st.segmented_control(
        "Planning view",
        options=["Break-even simulator", "4-week forecast (4B)"],
        default="Break-even simulator",
        selection_mode="single",
        required=True,
        key="sim_subview",
        label_visibility="collapsed",
    )

    if sim_mode == "4-week forecast (4B)" and refs["bonus_4b"]:
        st.caption("Predicts daily night orders for 23 Nov – 20 Dec 2026 from the last 8 weeks — tested on past weeks first (never random splits).")
        b4b = refs["bonus_4b"]
        tot_b = b4b["totals"]
        win_row = [r for r in b4b["model_comparison"] if r["is_winner"]][0]
        cs_df = pd.DataFrame(b4b["city_summary"])
        n_above_plan = int((cs_df["fee25_ord_per_sn_plan"] >= cs_df["be_ord_per_sn_fee25"]).sum())

        st.markdown(
            "<div class='sim-hero sim-hero-gain' style='border-left-color:#3730A3;'>"
            "<div class='sim-kicker'>Bonus 4B · 4-week night demand forecast (23 Nov – 20 Dec 2026) <span class='pill-proj'>PROJECTION</span></div>"
            f"<div class='sim-big' style='color:#0F172A;'>{tot_b['today_total_28d']:,.0f} <span style='font-size:18px;font-weight:500;color:#475569;'>orders (today mix)</span> · "
            f"{tot_b['fee25_total_28d']:,.0f} <span style='font-size:18px;font-weight:500;color:#0F766E;'>(₹25 fee)</span></div>"
            f"<div class='sim-verdict'>Selected strictly by lowest rolling-backtest MAE: <b>{b4b['winner_label']}</b> "
            f"(MAE {float(win_row['mae']):.2f} ord/city-day, MAPE {float(win_row['mape_pct']):.1f}%, 90% PI empirical coverage {b4b['overall_backtest_90_cov_pct']:.0f}%).</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        fm1, fm2, fm3, fm4 = st.columns(4)
        fm1.metric("Backtest MAE (winner)", f"{float(win_row['mae']):.2f} / day", border=True, help="MAE (Mean Absolute Error): average miss per city-day across 112 out-of-sample rolling backtest predictions (W13–W16, never random splits). Lower = more accurate. 4-week weekday average beat both trend+weekday and seasonal naive.")
        fm2.metric("28-day forecast (today mix)", f"{tot_b['today_total_28d']:,.0f}", border=True, help="Projected total night orders over 23 Nov – 20 Dec 2026 if Zippto keeps today's 50/50 free-delivery & ₹25 fee mix (PROJECTION, not guaranteed; 8 weeks of history only).")
        fm3.metric("28-day forecast (₹25 fee)", f"{tot_b['fee25_total_28d']:,.0f}", border=True, help=f"Projected night orders over 23 Nov – 20 Dec 2026 after restoring the ₹25 fee in all 4 cities — scaled using each city's observed control-arm order rate ({tot_b['fee25_vs_today_pct']:+.1f}% vs today mix; PROJECTION).")
        fm4.metric("Cities ≥ BE at plan stores", f"{n_above_plan} of 4", border=True, help="BE (Break-even): forecast orders per store-night ≥ control-arm orders needed to cover ₹2,300/store-night at 4/4/2/2 stores (Bengaluru, Gurugram, Hyderabad clear BE if orders hold; Mumbai sits ~1.0/night short).")

        fc_city = st.segmented_control(
            "City view",
            options=["All 4 cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
            default="All 4 cities",
            selection_mode="single",
            required=True,
            key="fc_city_sel",
        )
        fig_tr, t_tr, c_tr = make_forecast_trajectory_chart(refs["bonus_4b_fc"], store_nights_all, b4b, fc_city, height=320)
        render_chart(fig_tr, t_tr, c_tr, key="b4b_traj")

        fc_col_l, fc_col_r = st.columns([1.05, 1.25])
        with fc_col_l:
            fig_bt, t_bt, c_bt = make_forecast_model_backtest_chart(refs["bonus_4b_bt"], height=235)
            render_chart(fig_bt, t_bt, c_bt, key="b4b_bt")
        with fc_col_r:
            st.markdown("<div class='chart-title'>Forecast vs break-even by city (4/4/2/2 plan)</div>", unsafe_allow_html=True)
            cs_show = pd.DataFrame({
                "City": cs_df["city"],
                "28d (today)": cs_df["today_total_28d"].map(lambda v: f"{float(v):,.0f}"),
                "28d (₹25)": cs_df["fee25_total_28d"].map(lambda v: f"{float(v):,.0f}"),
                "Plan stores": cs_df["planned_stores"].astype(int),
                "Ord/SN (₹25)": cs_df["fee25_ord_per_sn_plan"].map(lambda v: f"{float(v):.1f}"),
                "BE (₹25)": cs_df["be_ord_per_sn_fee25"].map(lambda v: f"{float(v):.1f}"),
                "Gap vs BE": cs_df["gap_vs_be_plan"].map(lambda v: f"{float(v):+.1f}"),
            })
            st.dataframe(cs_show, hide_index=True, width="stretch")
            st.markdown("<div class='chart-caption'>Gurugram and Hyderabad clear break-even only if 2-store consolidation retains demand (untested). Mumbai sits just 1.0 order/store-night short at 4 stores.</div>", unsafe_allow_html=True)

        with st.expander("Show weekly forecast totals & daily schedule"):
            wk_fc = pd.DataFrame(b4b["weekly_totals"])
            wk_fc.columns = ["Forecast wk", "Start", "End", "Today mix orders", "₹25 fee orders"]
            st.dataframe(wk_fc, hide_index=True, width="stretch")
            fc_day_show = refs["bonus_4b_fc"].copy()
            fc_day_show.columns = ["Date", "Day", "City", "Model", "Today pred", "Today lo 90%", "Today hi 90%", "₹25 pred", "₹25 lo 90%", "₹25 hi 90%"]
            st.dataframe(fc_day_show, hide_index=True, width="stretch")

        st.warning(
            "**Forecast limits:** " + " · ".join(b4b["limitations"])
        )
    else:
        # Read live state for top-of-page result card BEFORE rendering sliders
        cur_fee = int(st.session_state["sim_fee_ctrl"])
        cur_ref = str(st.session_state["sim_ref_ctrl"])
        cur_rider = float(st.session_state["sim_rider"])
        st_map = {c: int(st.session_state[f"sim_st_{c}"]) for c in sim_cities}
        ret_map = {c: float(st.session_state[f"sim_ret_{c}"]) / 100.0 for c in sim_cities}

        sim_df = simulate_night_results(sim_arms_df, cur_fee, st_map, ret_map, cur_rider, cur_ref)
        tot = float(sim_df["net_result_8wk"].sum())
        refund_lbl = {"none": "no refund cost", "22%": "22% refund", "full": "full refund"}[cur_ref]
        hero_cls = "sim-hero-gain" if tot >= 0 else "sim-hero-loss"
        val_col = C_GAIN if tot >= 0 else C_LOSS

        # Honest break-even sentence
        cannot_be = sim_df[sim_df["breakeven_retention_pct"].isna() | (sim_df["breakeven_retention_pct"] > 100.0)]["city"].tolist()
        if cannot_be:
            verdict_line = (
                f"<b>Cannot break even with current settings in {', '.join(cannot_be)}</b> "
                "(needs more than 100% of expected orders at that store count and cost assumption)."
            )
        else:
            req = float(sim_df["breakeven_retention_pct"].max())
            verdict_line = f"Every city breaks even if each keeps at least <b>{req:.1f}%</b> of expected orders."

        # 1. RESULT FIRST (huge card at the top of the tab!)
        st.markdown(
            f"<div class='sim-hero {hero_cls}'>"
            "<div class='sim-kicker'>Total 8-week night result <span class='pill-proj'>PROJECTION</span></div>"
            f"<div class='sim-big' style='color:{val_col};'>{format_inr_compact(tot, plus=True)}</div>"
            f"<div class='sim-verdict'>{verdict_line}</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        n_be_cities = int((sim_df["net_result_8wk"] >= 0).sum())
        s_m1, s_m2, s_m3, s_m4 = st.columns(4)
        s_m1.metric("Active night stores", f"{sum(st_map.values())} of 16", border=True, help="Dark stores staying open from 00:00–04:00 IST across the 4 cities (up to 4 per city). Each open store costs ₹2,300 per night regardless of order count.")
        s_m2.metric("Expected orders (8 wk)", f"{int(round(float(sim_df['retained_orders'].sum()))):,}", border=True, help="Projected 8-week delivered night orders from the selected fee arm (₹25 = control, ₹0 = free delivery), multiplied by your % retained slider. Store cuts assume demand retention (untested).")
        s_m3.metric("Fixed store cost (8 wk)", format_inr_compact(float(sim_df["fixed_store_cost"].sum())), border=True, help="Total fixed dark-store cost over 8 weeks (56 nights). Formula: ₹2,300 × 56 nights × active night stores. Closing 1 store saves ₹1.29 lakh per 8 weeks.")
        s_m4.metric("Cities breaking even", f"{n_be_cities} of 4", border=True, help="Count of cities whose projected 8-week night result (orders × unit margin − fixed store cost) is ≥ ₹0 under the current simulator assumptions (PROJECTION, not observed).")

        # 2. One-click Preset buttons
        st.caption("Quick scenarios:")
        pr1, pr2, pr3, pr4 = st.columns(4)
        pr1.button("Recommended plan (+₹1.47L)", on_click=apply_sim_preset, args=(25, "none", PLAN_STORES, 100, 58), type="primary", width="stretch", key="pre_plan")
        pr2.button("Fee only, 4 stores (−₹3.68L)", on_click=apply_sim_preset, args=(25, "none", {c: 4 for c in sim_cities}, 100, 58), width="stretch", key="pre_fee4")
        pr3.button("Plan, full refund (−₹2.07L)", on_click=apply_sim_preset, args=(25, "full", PLAN_STORES, 100, 58), width="stretch", key="pre_full")
        pr4.button("Reset", on_click=apply_sim_preset, args=(25, "none", PLAN_STORES, 100, 58), width="stretch", key="pre_reset")

        # 3. Main controls
        with st.container(border=True):
            sc1, sc2, sc3 = st.columns([1.1, 1.3, 1.2])
            sc1.segmented_control(
                "Fee scenario (tested only)",
                options=[25, 0],
                format_func=lambda v: f"₹{v} (control)" if v == 25 else "₹0 (free)",
                selection_mode="single",
                required=True,
                key="sim_fee_ctrl",
            )
            sc2.segmented_control(
                "Refund cost treatment",
                options=["none", "22%", "full"],
                format_func=lambda k: {"none": "No refund cost", "22%": "22%", "full": "Full (100%)"}[k],
                selection_mode="single",
                required=True,
                key="sim_ref_ctrl",
            )
            sc3.slider("Rider cost per night order (₹)", 50, 75, key="sim_rider")

            # 4. City store count & retention neatly inside expander
            with st.expander("Adjust stores (1–4) and retained orders (%) per city", expanded=False):
                c_grid = st.columns(2)
                for idx_c, city in enumerate(sim_cities):
                    with c_grid[idx_c % 2]:
                        st.markdown(f"**{city}**")
                        st.segmented_control(
                            f"{city} night stores",
                            options=[1, 2, 3, 4],
                            selection_mode="single",
                            required=True,
                            key=f"sim_st_{city}",
                            label_visibility="collapsed",
                        )
                        st.slider(f"{city} retained orders (%)", 50, 100, key=f"sim_ret_{city}")

        # 5. Horizontal city bar chart + formatted calculation table
        fig_sim, t_sim, c_sim = make_sim_city_bar(sim_df, cur_fee, refund_lbl, cur_rider, height=270)
        render_chart(fig_sim, t_sim, c_sim, key="sim_city_bar")

        tbl_sim = pd.DataFrame({
            "City": sim_df["city"],
            "Stores": sim_df["stores"],
            "Orders (8 wk)": sim_df["retained_orders"].round(0).astype(int),
            "Unit margin (pre-store)": sim_df["unit_margin"].map(lambda v: format_inr_indian(float(v), 2, plus=True)),
            "Store cost (8 wk)": sim_df["fixed_store_cost"].map(lambda v: format_inr_indian(float(v), 0)),
            "8-week result": sim_df["net_result_8wk"].map(lambda v: format_inr_compact(float(v), plus=True)),
            "Retained to break even": sim_df["breakeven_retention_pct"].map(lambda v: "N/A" if pd.isna(v) else f"{float(v):.1f}%"),
        })
        st.dataframe(tbl_sim, hide_index=True, width="stretch")

        st.info(
            "**Formula:** `orders × retained × (margin before store cost − extra rider cost − refund cost) − (2,300 × 56 × stores)`.  \n"
            "Only ₹25 and ₹0 were tested in the experiment; store cuts, order retention, and rider-cost changes are **assumptions**."
        )


# ===========================================================================
# TAB 5: ANSWERS AND DATA (+ BONUS 4C ASK THE DATA)
# ===========================================================================
with tab_data:
    data_mode = st.segmented_control(
        "Answers view",
        options=["12 answers & data", "Ask the data (4C)"],
        default="12 answers & data",
        selection_mode="single",
        required=True,
        key="data_subview",
        label_visibility="collapsed",
    )

    if data_mode == "Ask the data (4C)":
        st.caption("Click any question button below (no API key needed) — or expand the optional box to connect your own LLM key.")
        st.session_state.setdefault("ask_history", [])
        st.session_state.setdefault("ask_llm_calls", 0)
        st.session_state.setdefault("ask_byo_key", "")
        st.session_state.setdefault("ask_provider", "Auto-detect")
        if st.session_state["ask_provider"] not in PROVIDER_OPTIONS:
            st.session_state["ask_provider"] = "Auto-detect"
        st.session_state.setdefault("ask_model_override", "")
        st.session_state.setdefault("ask_custom_url", "")

        st.markdown("<div class='section-head'>Ask the data (Bonus 4C)</div>", unsafe_allow_html=True)
        st.markdown(
            "<span class='pill-gain'>Safe allowlisted router</span> &nbsp;"
            "<span class='muted-note'>Answers call <code>app/metrics.py</code> directly from a fixed metric &amp; filter allowlist — "
            "no LLM ever writes or runs SQL or code. Works offline with presets or the local parser, or connect your own key below.</span>",
            unsafe_allow_html=True,
        )

        # Optional Bring-Your-Own API Key (held strictly in session memory)
        secret_key_available = False
        secret_provider = None
        try:
            for env_name, p_name in [
                ("GEMINI_API_KEY", "Gemini"),
                ("OPENAI_API_KEY", "OpenAI"),
                ("ANTHROPIC_API_KEY", "Claude"),
                ("GROQ_API_KEY", "Groq"),
                ("OPENROUTER_API_KEY", "OpenRouter"),
            ]:
                if env_name in st.secrets and st.secrets[env_name]:
                    secret_key_available = True
                    secret_provider = p_name
                    break
        except Exception:
            pass

        with st.expander("Optional: Connect your own LLM API key (never saved to disk)", expanded=False):
            kc1, kc2, kc3 = st.columns([1.25, 1.95, 0.75], vertical_alignment="bottom")
            kc1.selectbox(
                "Provider",
                options=PROVIDER_OPTIONS,
                key="ask_provider",
                help="Auto-detects Gemini (AIza), Claude (sk-ant-), Groq (gsk_), OpenRouter (sk-or-), and OpenAI (sk-).",
            )
            kc2.text_input(
                "API key (session only)",
                type="password",
                placeholder="Paste key — auto-detected & cleared on refresh",
                key="ask_byo_key",
            )
            def _clear_key() -> None:
                st.session_state["ask_byo_key"] = ""
                st.session_state["ask_model_override"] = ""
            kc3.button("Clear key", on_click=_clear_key, width="stretch", key="ask_clear_key")

            typed_key = st.session_state["ask_byo_key"].strip()
            sel_prov = st.session_state["ask_provider"]
            resolved_prov = detect_provider(typed_key) if (sel_prov == "Auto-detect" and typed_key) else (
                sel_prov if sel_prov != "Auto-detect" else "Gemini"
            )
            default_mdl = PROVIDER_MODELS.get(resolved_prov, "")

            mc_l, mc_r = st.columns([1.25, 1.95])
            mc_l.text_input(
                "Model (optional override)",
                placeholder=default_mdl or "e.g. llama-3.3-70b-versatile",
                key="ask_model_override",
                help="Leave blank to use the provider's default lightweight model.",
            )
            if sel_prov == "Custom":
                mc_r.text_input(
                    "OpenAI-compatible HTTPS URL",
                    placeholder="https://api.together.xyz/v1/chat/completions",
                    key="ask_custom_url",
                )
            elif typed_key:
                mc_r.markdown(
                    f"<div style='padding-top:26px;'><span class='pill-gain'>Detected: {resolved_prov} · {st.session_state['ask_model_override'].strip() or default_mdl}</span></div>",
                    unsafe_allow_html=True,
                )
            st.caption(
                "Supports **Auto-detect**, **Gemini**, **OpenAI**, **Claude**, **Groq**, **OpenRouter**, **DeepSeek**, **Mistral**, and any **Custom** HTTPS OpenAI-compatible URL. "
                f"Session LLM calls used: **{st.session_state['ask_llm_calls']} / {MAX_LLM_REQUESTS_PER_SESSION}**. "
                "Keys stay strictly in browser session memory and are never logged, written to disk, or committed."
            )

        active_key = st.session_state["ask_byo_key"].strip()
        active_prov = st.session_state["ask_provider"]
        active_model = st.session_state["ask_model_override"].strip() or None
        active_custom_url = st.session_state["ask_custom_url"].strip() or None
        if not active_key and secret_key_available and secret_provider:
            env_lookup = {
                "Gemini": "GEMINI_API_KEY",
                "OpenAI": "OPENAI_API_KEY",
                "Claude": "ANTHROPIC_API_KEY",
                "Groq": "GROQ_API_KEY",
                "OpenRouter": "OPENROUTER_API_KEY",
            }
            active_key = str(st.secrets[env_lookup[secret_provider]]).strip()
            active_prov = secret_provider

        def _handle_ask(q_text: str) -> None:
            q_clean = q_text.strip()
            if not q_clean:
                return
            use_llm = bool(active_key) and (st.session_state["ask_llm_calls"] < MAX_LLM_REQUESTS_PER_SESSION)
            if use_llm:
                st.session_state["ask_llm_calls"] += 1
                shown_prov = detect_provider(active_key) if active_prov == "Auto-detect" else active_prov
                shown_mdl = active_model or PROVIDER_MODELS.get(shown_prov, "custom")
                try:
                    intent = route_with_llm(q_clean, active_prov, active_key, model=active_model, custom_url=active_custom_url)
                    mode_lbl = f"{shown_prov} ({shown_mdl}) · allowlisted JSON"
                except Exception as exc:
                    intent = parse_intent_local(q_clean)
                    mode_lbl = f"Local router fallback ({exc})"
            elif active_key and st.session_state["ask_llm_calls"] >= MAX_LLM_REQUESTS_PER_SESSION:
                intent = parse_intent_local(q_clean)
                mode_lbl = f"Local router (session cap {MAX_LLM_REQUESTS_PER_SESSION} reached)"
            else:
                intent = parse_intent_local(q_clean)
                mode_lbl = "Local router (no API key)"

            res = execute_intent(intent, orders_all, store_nights_all, sim_arms_df, refs, mode_label=mode_lbl)
            st.session_state["ask_history"].append({"question": q_clean, **res})

        # 8 instant preset question buttons (2 rows × 4)
        st.caption("Try a preset question (works instantly with no API key):")
        p_row1 = st.columns(4)
        p_row2 = st.columns(4)
        for i_p, (lbl_p, q_p) in enumerate(PRESET_QUESTIONS):
            col_p = p_row1[i_p] if i_p < 4 else p_row2[i_p - 4]
            if col_p.button(lbl_p, width="stretch", key=f"ask_preset_{i_p}"):
                _handle_ask(q_p)

        # Free-text form
        with st.form("ask_data_form", clear_on_submit=True):
            fc_q, fc_btn, fc_clr = st.columns([3.2, 0.8, 0.8], vertical_alignment="bottom")
            user_q = fc_q.text_input(
                "Ask a question about Zippto Night Owl",
                placeholder="e.g. What is the refund rate for night orders in Gurugram?",
            )
            submitted = fc_btn.form_submit_button("Ask", type="primary", width="stretch")
            cleared = fc_clr.form_submit_button("Clear", width="stretch")
        if cleared:
            st.session_state["ask_history"] = []
            st.rerun()
        if submitted and user_q:
            _handle_ask(user_q)

        # Render conversation history (newest first so answer is immediately visible!)
        if not st.session_state["ask_history"]:
            st.info("Click any preset button above or type a question (e.g. *'What is the night AOV in Hyderabad?'* or *'What is the weather in Mumbai?'* to test out-of-scope refusal).")
        for idx_h, turn in enumerate(reversed(st.session_state["ask_history"])):
            with st.container(border=True):
                st.markdown(f"**Q:** {turn['question']}")
                if turn["in_scope"]:
                    st.markdown(turn["answer"])
                else:
                    st.warning(turn["answer"])
                st.markdown(
                    f"<div class='meta-strip' style='margin-top:4px;'>"
                    f"<span class='meta-chip meta-chip-night'>Metric: {turn['metric']}</span>"
                    f"<span class='meta-chip'>Filters: {turn['filters']}</span>"
                    f"<span class='meta-chip'>Source: {turn['source']}</span>"
                    f"<span class='meta-chip'>Mode: {turn['mode']}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

        st.caption(
            "**In scope:** Orders, net GMV, AOV, margin per order (primary / 22% / full refund), repeat rate, on-time %, refund rate, "
            "store-night break-even, experiment lift, week 8 novelty, Bonus 4A spillover, Bonus 4B 4-week forecast, and the 4/4/2/2 plan. "
            "**Refused:** Unrelated topics, competitor financials, secrets, or SQL/code generation."
        )
    else:
        st.caption("All 12 competition answers with exact SQL queries, our data-cleaning log, and honest AI judgment notes — click any row to view its SQL.")
        m3_rows, m3_csv = build_m3_answer_rows(refs["m3"], orders_all)

        # Top download strip
        st.markdown("<div class='section-head'>Downloads</div>", unsafe_allow_html=True)
        d1, d2, d3 = st.columns(3)
        d1.download_button(
            "Download 12 answers (CSV)",
            data=m3_csv.to_csv(index=False).encode("utf-8"),
            file_name="zippto_12_answers.csv",
            mime="text/csv",
            width="stretch",
            key="dl_data_csv",
        )
        if memo_pdf_bytes:
            d2.download_button("Download CFO memo (PDF)", data=memo_pdf_bytes, file_name="zippto_cfo_memo.pdf", mime="application/pdf", width="stretch", key="dl_data_memo")
        if report_pdf_bytes:
            d3.download_button("Download full report (PDF)", data=report_pdf_bytes, file_name="zippto_night_owl_report.pdf", mime="application/pdf", width="stretch", key="dl_data_report")

        # 12 business questions with visible formatted answer + SQL expander
        st.markdown("<div class='section-head'>The 12 business questions</div>", unsafe_allow_html=True)
        m3_by_id = {x["id"]: x for x in refs["m3"]}
        for row in m3_rows:
            item = m3_by_id[row["id"]]
            st.markdown(
                f"<div class='q-card'>"
                f"<div class='q-left'><span class='pill-night'>{row['id']}</span>&nbsp; {row['question']}</div>"
                f"<div class='q-ans'>{row['answer']}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
            with st.expander(f"Show SQL and table for {row['id']}"):
                df_q = pd.DataFrame(item["result"]).copy()
                if item["id"] == "Q12" and "pct_lift_vs_control" in df_q.columns:
                    df_q["pct_lift_vs_control"] = df_q.apply(
                        lambda r: "" if r["experiment_group"] == "control" else f"{float(r['pct_lift_vs_control']):+.2f}%",
                        axis=1,
                    )
                for c in ("duplicates_removed_total", "test_duplicates", "non_test_duplicates", "night_orders", "on_time_orders", "repeat_night_customers"):
                    if c in df_q.columns:
                        df_q[c] = df_q[c].astype(int)
                df_q.columns = [c.replace("_", " ").capitalize() for c in df_q.columns]
                st.dataframe(df_q, hide_index=True, width="stretch")
                st.code(item["sql"], language="sql")

        # Data quality summary (M1) + compact visual cleaning funnel strip
        st.markdown("<div class='section-head'>Data quality summary (M1)</div>", unsafe_allow_html=True)
        cl = refs["cleaning_log"].copy()
        step_by_id = cl.set_index("step")
        raw_n = int(step_by_id.loc[0, "rows_after"])
        dup_d = int(step_by_id.loc[2, "rows_affected"])
        tst_d = int(step_by_id.loc[3, "rows_affected"])
        ref_d = int(step_by_id.loc[4, "rows_affected"])
        can_d = int(step_by_id.loc[5, "rows_affected"])
        deliv_n = int(step_by_id.loc[5, "rows_after"])
        st.markdown(
            "<div class='scen-strip' style='margin:4px 0 10px 0;'>"
            f"<div class='scen-item'><div class='scen-lbl'>Raw orders.csv</div><div class='scen-val'>{raw_n:,}</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Duplicates removed</div><div class='scen-val' style='color:#B91C1C;'>{dup_d:,}</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Test rows removed</div><div class='scen-val' style='color:#B91C1C;'>{tst_d:,}</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Refunds linked (-R)</div><div class='scen-val' style='color:#64748B;'>{ref_d:,}</div></div>"
            f"<div class='scen-item'><div class='scen-lbl'>Cancelled excluded</div><div class='scen-val' style='color:#64748B;'>{can_d:,}</div></div>"
            f"<div class='scen-item' style='border-color:#99F6E4;background:#F0FDFA;'><div class='scen-lbl'>Clean delivered</div><div class='scen-val' style='color:#0F766E;'>{deliv_n:,}</div></div>"
            "</div>",
            unsafe_allow_html=True,
        )
        cl_show = pd.DataFrame({
            "Step": cl["step"].astype(int),
            "Issue or step": cl["name"],
            "Rows before": cl["rows_before"].map(lambda v: f"{int(v):,}"),
            "Rows affected": cl["rows_affected"].map(lambda v: f"{int(v):+,}"),
            "Rows after": cl["rows_after"].map(lambda v: f"{int(v):,}"),
            "Fix and detail": cl["notes"],
        })
        st.dataframe(
            cl_show,
            hide_index=True,
            width="stretch",
            column_config={"Fix and detail": st.column_config.TextColumn(width="large")},
        )
        st.markdown(
            "- **City spellings:** 102,359 raw rows standardized from 13 spellings to 4 canonical cities.\n"
            "- **Blank delivered minutes:** 18,921 raw blanks are all cancelled (8,793) or refunded (10,128) rows; zero delivered rows are blank.\n"
            "- **Post-launch store-night spine:** 16 night-enabled stores × 56 nights (28 Sep to 22 Nov 2026) = **896 store-nights** (0 zero-order; excludes 36 refund logs dated 23 Nov)."
        )

        # AI judgment & what broke (M7 — readable cards, zero sideways scrolling!)
        st.markdown("<div class='section-head'>AI judgment and what broke (M7)</div>", unsafe_allow_html=True)
        st.markdown(
            "I directed this project end to end using a two-agent AI workflow — **I** set up GitHub and Streamlit Cloud, approved D1–D6, "
            "chose the 4/4/2/2 plan and stop rule, verified the live app and PDFs directly, and added Bonus 4A, 4B, and 4C on isolated branches. "
            "**Antigravity** implemented the pipeline, dashboard, tests, and PDFs; **Claude** served as an independent verification layer. "
            "*I treated AI outputs as hypotheses to verify rather than authoritative answers.*"
        )
        m7_cases = [
            ("Arbitrary duplicate tie-break", "Initial audits gave 17,469 night/day flips (shared assumption). Deterministic app-first SQL gave 17,377 deduped all; IST times match either way."),
            ("2-store vs 4-store break-even", "Report §3.3 initially showed 2-store break-even beside 4-store results (Mumbai 50.6% vs 101.2%). Caught by Claude vs Simulator; fixed and tested."),
            ("Mixed night/day city bar chart", "Stage 1 chart blended night and day and said every city was positive. Split into separate Night and Day bars with dynamic titles."),
            ("Rounded minimum chart titles", "Titles printed '₹90 or more' (actual ₹89.63) and '+₹97+' (actual ₹96.98). Updated to exact 2-decimal minimums from filtered data plus tests."),
            ("Duplicate Streamlit chart IDs", "Shared chart calls conflicted during Stage 1 redesign. Added unique explicit key arguments to every chart render."),
            ("DuckDB DECIMAL export", "Parquet exported decimal 7.0 packaging cost, raising TypeError in pandas. Fixed with explicit DOUBLE casts in export and float64 casts on load."),
        ]
        mc1, mc2 = st.columns(2)
        for idx_m, (head, body) in enumerate(m7_cases):
            with (mc1 if idx_m % 2 == 0 else mc2):
                with st.container(border=True):
                    st.markdown(f"**{head}**  \n<span class='muted-note'>{body}</span>", unsafe_allow_html=True)
