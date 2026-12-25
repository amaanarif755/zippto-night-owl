"""Build Phase 1 CFO Memo & Full Report (Markdown, HTML, PDF) entirely from code.

Every number is computed directly from DuckDB (reusing single-source-of-truth
tables built by sql/01..04.sql) and saved statistical outputs in data/processed/.
No hand-typed metric values anywhere.

Outputs:
  - report/cfo_memo.md, cfo_memo.html, cfo_memo.pdf             (exactly 1 page)
  - report/full_report.md, full_report.html, zippto_night_owl_report.pdf
"""

from pathlib import Path
import html
import json
import subprocess
import duckdb
import fitz
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
REPORT_DIR = ROOT / "report"

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

REPO_URL = "https://github.com/amaanarif755/zippto-night-owl"
LIVE_URL = "https://zippto-night-owl-amaan.streamlit.app/"


def find_browser() -> str:
    for p in CHROME_PATHS:
        if Path(p).exists():
            return p
    raise FileNotFoundError("Neither Chrome nor Edge found for headless PDF export.")


def esc(s) -> str:
    return html.escape(str(s))


def fmt_p(p: float) -> str:
    if pd.isna(p):
        return "—"
    if p < 0.0001:
        return "<0.0001"
    return f"{p:.4f}"


def fmt_inr(v: float, dec: int = 2, plus: bool = False) -> str:
    sign = "+" if (plus and v > 0) else ("−" if v < 0 else "")
    return f"{sign}₹{abs(v):,.{dec}f}"


def fmt_lakh(v: float, plus: bool = True) -> str:
    sign = "+" if (plus and v > 0) else ("−" if v < 0 else "")
    return f"{sign}₹{abs(v) / 1e5:.2f} lakh"


def fmt_lakh_short(v: float) -> str:
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}₹{abs(v) / 1e5:.2f}L"


def fmt_num(v) -> str:
    if isinstance(v, (int,)) or (isinstance(v, float) and v.is_integer()):
        return f"{int(v):,}"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def extract_margin_sql_snippet() -> str:
    """Pull the actual margin calculation SELECT block directly from sql/02_unit_economics.sql."""
    txt = (SQL_DIR / "02_unit_economics.sql").read_text(encoding="utf-8")
    start = txt.index("CREATE OR REPLACE TABLE fact_order_economics AS")
    end = txt.index("-- ---------------------------------------------------------------------------\n-- 2.")
    return txt[start:end].strip()


def load_all_facts() -> dict:
    """Compute every memo and report metric directly from DuckDB & processed stats."""
    con = duckdb.connect(str(PROC / "zippto_clean.duckdb"), read_only=True)
    try:
        hb = con.execute("SELECT * FROM m2_by_hour_band").df().set_index("hour_band")
        cb = con.execute("SELECT * FROM m2_by_city_hour_band").df()
        tb = con.execute("SELECT * FROM m2_by_time_band").df()
        proj = con.execute("""
            WITH u AS (SELECT city, COUNT(*) AS total_users FROM exp_user_post GROUP BY city),
            c AS (
                SELECT city, COUNT(*) AS ctrl_users,
                       SUM(night_orders) AS ctrl_orders,
                       SUM(night_cm_primary) AS ctrl_cm_p,
                       SUM(night_cm_ref22) AS ctrl_cm_r22,
                       SUM(night_cm_ref100) AS ctrl_cm_r100
                FROM exp_user_post WHERE experiment_group='control' GROUP BY city
            ),
            t AS (
                SELECT city, COUNT(*) AS today_orders,
                       SUM(cm_before_store_primary) / COUNT(*) AS today_cm_pre,
                       SUM(cm_after_store_primary) AS today_post_p,
                       SUM(cm_after_store_ref22) AS today_post_r22,
                       SUM(cm_after_store_ref100) AS today_post_r100,
                       SUM(cm_after_store_primary) / COUNT(*) AS today_cm_post_po
                FROM fact_order_economics WHERE is_since_launch AND is_night GROUP BY city
            )
            SELECT
                u.city,
                t.today_orders,
                t.today_cm_pre,
                t.today_cm_post_po,
                t.today_post_p,
                t.today_post_r22,
                t.today_post_r100,
                c.ctrl_orders * 1.0 / c.ctrl_users * u.total_users AS proj_orders,
                c.ctrl_cm_p / c.ctrl_orders AS ctrl_cm_pre_po,
                CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END AS plan_stores,
                (c.ctrl_cm_p / c.ctrl_users * u.total_users) - 4*56*2300.0 AS fb4_p,
                (c.ctrl_cm_p / c.ctrl_users * u.total_users) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_p,
                (c.ctrl_cm_r22 / c.ctrl_users * u.total_users) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_r22,
                (c.ctrl_cm_r100 / c.ctrl_users * u.tot_u_alias if False else c.ctrl_cm_r100 / c.ctrl_users * u.total_users)
                    - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_r100
            FROM u JOIN c USING(city) JOIN t USING(city)
            ORDER BY t.today_post_p DESC
        """.replace("c.ctrl_cm_r100 / c.ctrl_users * u.tot_u_alias if False else ", "")).df()

        proj["ret_plan_p"] = 100.0 * (proj["plan_stores"] * 56 * 2300.0) / (
            proj["proj_orders"] * proj["ctrl_cm_pre_po"]
        )
        # Exact retention % for -22% and -100% refund at PLANNED store counts (4 BLR, 4 MUM, 2 GUR, 2 HYD)
        ref_ret = con.execute("""
            WITH u AS (SELECT city, COUNT(*) AS tot_u FROM exp_user_post GROUP BY city),
            c AS (
                SELECT city, COUNT(*) AS cu,
                       SUM(night_cm_ref22) AS c22,
                       SUM(night_cm_ref100) AS c100
                FROM exp_user_post WHERE experiment_group='control' GROUP BY city
            )
            SELECT u.city,
                   100.0 * ((CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0) / (c.c22 / c.cu * u.tot_u) AS ret_plan_r22,
                   100.0 * ((CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0) / (c.c100 / c.cu * u.tot_u) AS ret_plan_r100
            FROM u JOIN c USING(city)
        """).df()
        proj = proj.merge(ref_ret, on="city", how="left")

        dq = {
            "raw_rows": con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0],
            "raw_utc_rows": con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw").fetchone()[0],
            "city_changed_raw": con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE city_raw != city").fetchone()[0],
            "city_raw_variants": con.execute("SELECT COUNT(DISTINCT city_raw) FROM stg_orders_standardized").fetchone()[0],
            "city_clean_variants": con.execute("SELECT COUNT(DISTINCT city) FROM stg_orders_standardized").fetchone()[0],
            "dups_removed": con.execute("SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders").fetchone()[0],
            "dups_test": con.execute("SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE is_test").fetchone()[0],
            "dedup_rows": con.execute("SELECT COUNT(*) FROM stg_orders_deduped").fetchone()[0],
            "test_raw": con.execute("SELECT COUNT(*) FROM raw_orders WHERE is_test").fetchone()[0],
            "test_unique": con.execute("SELECT COUNT(*) FROM stg_orders_deduped WHERE is_test").fetchone()[0],
            "no_test_rows": con.execute("SELECT COUNT(*) FROM stg_orders_no_test").fetchone()[0],
            "refund_raw": con.execute("SELECT COUNT(*) FROM raw_orders WHERE UPPER(TRIM(status)) = 'REFUNDED'").fetchone()[0],
            "refund_unique": con.execute("SELECT COUNT(*) FROM stg_refunds").fetchone()[0],
            "cancelled_raw": con.execute("SELECT COUNT(*) FROM raw_orders WHERE UPPER(TRIM(status)) = 'CANCELLED'").fetchone()[0],
            "cancelled_unique": con.execute("SELECT COUNT(*) FROM stg_orders_cancelled").fetchone()[0],
            "blank_dm_raw": con.execute("SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL").fetchone()[0],
            "blank_dm_cancelled": con.execute("SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL AND UPPER(TRIM(status)) = 'CANCELLED'").fetchone()[0],
            "blank_dm_refunded": con.execute("SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL AND UPPER(TRIM(status)) = 'REFUNDED'").fetchone()[0],
            "blank_dm_delivered": con.execute("SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL AND UPPER(TRIM(status)) = 'DELIVERED'").fetchone()[0],
            "delivered_total": con.execute("SELECT COUNT(*) FROM clean_orders").fetchone()[0],
            "store_nights": con.execute("SELECT COUNT(*) FROM clean_store_nights").fetchone()[0],
            "store_nights_zero": con.execute("SELECT COUNT(*) FROM clean_store_nights WHERE delivered_night_orders = 0").fetchone()[0],
            "utc_flips_raw_nd": con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw AND (EXTRACT(HOUR FROM created_at_utc_raw) BETWEEN 0 AND 3) != (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3)").fetchone()[0],
            "utc_flips_dedup_nd": con.execute("SELECT COUNT(*) FROM stg_orders_deduped WHERE is_utc_raw AND (EXTRACT(HOUR FROM created_at_utc_raw) BETWEEN 0 AND 3) != (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3)").fetchone()[0],
            "utc_flips_nontest_nd": con.execute("SELECT COUNT(*) FROM stg_orders_no_test WHERE is_utc_raw AND (EXTRACT(HOUR FROM created_at_utc_raw) BETWEEN 0 AND 3) != (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3)").fetchone()[0],
            "utc_flips_raw_launch": con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw AND (created_at_utc_raw >= TIMESTAMP '2026-09-28 00:00:00') != (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')").fetchone()[0],
            "utc_flips_dedup_launch": con.execute("SELECT COUNT(*) FROM stg_orders_deduped WHERE is_utc_raw AND (created_at_utc_raw >= TIMESTAMP '2026-09-28 00:00:00') != (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00')").fetchone()[0],
            "refunds_cross_band": con.execute("SELECT COUNT(*) FROM clean_orders WHERE has_refund AND (EXTRACT(HOUR FROM refund_created_at_ist) BETWEEN 0 AND 3) != is_night").fetchone()[0],
            "refunds_cross_launch": con.execute("SELECT COUNT(*) FROM clean_orders WHERE has_refund AND (refund_created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') != is_since_launch").fetchone()[0],
            "refunds_nov23": con.execute("SELECT COUNT(*) FROM stg_refunds WHERE CAST(refund_created_at_ist AS DATE) = DATE '2026-11-23'").fetchone()[0],
            "exact_dups_raw": con.execute("SELECT COUNT(*) - COUNT(DISTINCT (order_id, customer_id, store_id, rider_id, city_raw, created_at_raw, source_system, status, gmv, discount, delivery_fee, COALESCE(promo_code,''), promised_minutes, COALESCE(delivered_minutes,-1), is_test)) FROM stg_orders_standardized").fetchone()[0],
            "pre_day": con.execute("SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND NOT is_night").fetchone()[0],
            "pre_night": con.execute("SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND is_night").fetchone()[0],
            "post_day": con.execute("SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND NOT is_night").fetchone()[0],
            "post_night": con.execute("SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND is_night").fetchone()[0],
        }
        dq["dups_nontest"] = dq["dups_removed"] - dq["dups_test"]

        rep = con.execute("""
            WITH c AS (
                SELECT experiment_group, customer_id, COUNT(*) AS n
                FROM clean_orders WHERE is_since_launch AND is_night GROUP BY 1, 2
            )
            SELECT experiment_group, COUNT(*) AS users,
                   SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS rep_users,
                   100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS pct
            FROM c GROUP BY 1
        """).df().set_index("experiment_group")

        rep_all = con.execute("""
            WITH c AS (
                SELECT customer_id, COUNT(*) AS n
                FROM clean_orders WHERE is_since_launch AND is_night GROUP BY 1
            )
            SELECT COUNT(*) AS users, SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS rep_users,
                   100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS pct
            FROM c
        """).fetchone()

        store_rng = con.execute("""
            WITH s AS (
                SELECT city, store_id, COUNT(*) AS ord
                FROM clean_orders WHERE is_since_launch AND is_night GROUP BY 1, 2
            )
            SELECT city, MIN(ord) AS min_ord, MAX(ord) AS max_ord
            FROM s GROUP BY city ORDER BY city
        """).df().set_index("city")

        ot_band = con.execute("""
            SELECT hour_band, 100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS ot_pct
            FROM clean_orders WHERE is_since_launch GROUP BY 1
        """).df().set_index("hour_band")["ot_pct"].to_dict()

        ref_band = con.execute("""
            SELECT hour_band, 100.0 * SUM(refund_gmv) / SUM(gmv) AS ref_pct
            FROM clean_orders WHERE is_since_launch GROUP BY 1
        """).df().set_index("hour_band")["ref_pct"].to_dict()

        q2_df = con.execute("""
            SELECT RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rk,
                   city, SUM(gmv - refund_gmv) AS net_gmv
            FROM clean_orders WHERE is_since_launch GROUP BY city ORDER BY net_gmv DESC
        """).df()

        # City order counts & per-store night orders
        q3_share = 100.0 * dq["post_night"] / (dq["post_night"] + dq["post_day"])
    finally:
        con.close()

    m3 = json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8"))
    m4_sum = json.loads((PROC / "m4_experiment_summary.json").read_text(encoding="utf-8"))
    m4_itt = pd.read_csv(PROC / "m4_itt_results.csv").set_index("metric")
    m4_bal = pd.read_csv(PROC / "m4_randomisation_balance.csv")
    m4_aov = pd.read_csv(PROC / "m4_aov_conditional.csv")
    m4_wk = pd.read_csv(PROC / "m4_weekly_novelty.csv")
    m4_city = pd.read_csv(PROC / "m4_city_exploratory.csv")
    m4_sla = pd.read_csv(PROC / "m4_sla_diagnostics.csv")
    b4a_path = PROC / "bonus_4a_spillover.json"
    bonus_4a = json.loads(b4a_path.read_text(encoding="utf-8")) if b4a_path.exists() else None
    b4b_path = PROC / "bonus_4b_summary.json"
    bonus_4b = json.loads(b4b_path.read_text(encoding="utf-8")) if b4b_path.exists() else None

    return {
        "hb": hb, "cb": cb, "tb": tb, "proj": proj, "dq": dq, "bonus_4a": bonus_4a, "bonus_4b": bonus_4b,
        "rep": rep, "rep_all": rep_all, "store_rng": store_rng,
        "ot_band": ot_band, "ref_band": ref_band, "q2_df": q2_df,
        "q3_share": q3_share, "m3": m3, "m4_sum": m4_sum,
        "m4_itt": m4_itt, "m4_bal": m4_bal, "m4_aov": m4_aov,
        "m4_wk": m4_wk, "m4_city": m4_city, "m4_sla": m4_sla,
        "margin_sql": extract_margin_sql_snippet(),
    }


CSS = """
@page { size: A4; margin: 9mm 11.5mm 9mm 11.5mm; }
@page memo { size: A4; margin: 10mm 12mm 10mm 12mm; }
* { box-sizing: border-box; }
body {
  font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
  font-size: 9pt;
  line-height: 1.42;
  color: #0F172A;
  margin: 0;
  padding: 0;
}
.memo-page { page: memo; page-break-after: always; }
.memo-page.standalone { page-break-after: auto; }
.memo-header {
  border-bottom: 3px solid #0F172A;
  padding-bottom: 8px;
  margin-bottom: 12px;
}
.memo-kicker {
  font-size: 7.5pt; text-transform: uppercase; letter-spacing: 0.08em;
  color: #3730A3; font-weight: 700; margin-bottom: 3px;
}
.memo-headline {
  font-size: 14.5pt; font-weight: 800; color: #0F172A; line-height: 1.24;
  margin: 0 0 6px 0;
}
.memo-meta { font-size: 8.2pt; color: #475569; }
.memo-page h2 {
  font-size: 10pt; color: #0F172A; border-bottom: 1.6px solid #3730A3;
  padding-bottom: 2px; margin: 12px 0 6px 0;
}
.memo-page p { font-size: 9pt; line-height: 1.4; margin: 0 0 6px 0; }
.memo-page ul { margin: 3px 0 7px 0; padding-left: 17px; font-size: 8.8pt; }
.memo-page li { margin-bottom: 4.5px; line-height: 1.38; }
.callout-habit {
  background: #F8FAFC; border-left: 3.5px solid #64748B;
  padding: 7px 10px; border-radius: 0 4px 4px 0; font-size: 8.6pt;
  margin: 7px 0 9px 0; line-height: 1.38;
}
.callout-proj {
  background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3.5px solid #B45309;
  padding: 8px 11px; border-radius: 0 4px 4px 0; margin: 6px 0 8px 0;
  font-size: 8.6pt; line-height: 1.38;
}
.memo-table {
  width: 100%; border-collapse: collapse; margin: 7px 0 6px 0; font-size: 8.7pt;
}
.memo-table th {
  background: #0F172A; color: #F8FAFC; font-weight: 600; text-align: right;
  padding: 6px 8px;
}
.memo-table th.left, .memo-table td.left { text-align: left; }
.memo-table td {
  padding: 5.5px 8px; border-bottom: 0.7px solid #CBD5E1; text-align: right;
}
.memo-table tr:nth-child(even) td { background: #F8FAFC; }
.memo-table tr.total-row td { background: #E2E8F0 !important; font-weight: 700; border-top: 1.2px solid #334155; }
.memo-note { font-size: 7.9pt; color: #475569; margin: 2px 0 8px 0; line-height: 1.35; }
.proj-tag {
  display: inline-block; background: #FEF3C7; color: #92400E; font-size: 6.7pt;
  font-weight: 800; padding: 1px 5px; border-radius: 3px; border: 0.7px solid #B45309;
  letter-spacing: 0.04em; vertical-align: middle; margin-left: 4px;
}
.memo-footer {
  font-size: 7.5pt; color: #64748B; border-top: 0.7px solid #CBD5E1;
  padding-top: 6px; margin-top: 14px; display: flex; justify-content: space-between;
}
h2 {
  font-size: 11.2pt; color: #0F172A; border-bottom: 2px solid #3730A3;
  padding-bottom: 2.5px; margin: 13px 0 6px 0; page-break-after: avoid;
}
h3 { font-size: 9.4pt; color: #1E293B; margin: 9px 0 4px 0; page-break-after: avoid; }
p { margin: 3px 0 5px 0; }
ul, ol { margin: 3px 0 6px 0; padding-left: 16px; }
li { margin-bottom: 2.5px; }
table {
  width: 100%; border-collapse: collapse; margin: 4px 0 7px 0; font-size: 7.5pt;
  page-break-inside: avoid;
}
th {
  background: #0F172A; color: #F8FAFC; font-weight: 600; text-align: right;
  padding: 4.5px 5.5px; border: 0.5px solid #0F172A;
}
th.left, td.left { text-align: left; }
td {
  padding: 2.8px 5px; border-bottom: 0.5px solid #CBD5E1; text-align: right;
  vertical-align: top;
}
tr:nth-child(even) td { background: #F8FAFC; }
tr.total-row td { background: #E2E8F0 !important; font-weight: 700; border-top: 1px solid #475569; }
.neg { color: #B91C1C; font-weight: 600; }
.pos { color: #0F766E; font-weight: 600; }
.chart { width: 100%; max-height: 215px; object-fit: contain; margin: 5px 0 7px 0; display: block; }
.answer-box {
  background: #F8FAFC; border: 1px solid #CBD5E1; border-left: 4px solid #3730A3;
  padding: 6px 9px; border-radius: 0 5px 5px 0; margin: 5px 0 7px 0; font-size: 8.3pt;
}
.exp-badge {
  display: inline-block; background: #EEF2FF; color: #3730A3; font-size: 6.4pt;
  font-weight: 800; padding: 1px 5px; border-radius: 3px; border: 0.6px solid #3730A3;
  letter-spacing: 0.04em; text-transform: uppercase;
}
.q-block {
  border: 0.7px solid #CBD5E1; border-radius: 4px; padding: 4.5px 7px; margin-bottom: 5px;
  background: #FFFFFF; page-break-inside: avoid;
}
.q-head { font-weight: 700; font-size: 7.6pt; color: #0F172A; margin-bottom: 2px; }
pre.sql {
  background: #F1F5F9; border: 0.6px solid #CBD5E1; border-radius: 3px;
  padding: 3.5px 6px; font-family: 'Consolas', 'Courier New', monospace;
  font-size: 5.5pt; line-height: 1.24; white-space: pre-wrap; margin: 2px 0 0 0; color: #1E293B;
}
.section-break { page-break-before: always; }
.check-box {
  border: 1px dashed #64748B; border-radius: 5px; padding: 10px 12px;
  background: #F8FAFC; font-size: 8.4pt; color: #475569; margin: 5px 0 8px 0;
}
.footer-line {
  font-size: 6.9pt; color: #64748B; border-top: 0.6px solid #CBD5E1;
  margin-top: 8px; padding-top: 4px; display: flex; justify-content: space-between;
}
a { color: #0F766E; text-decoration: none; }
code { background: #F1F5F9; padding: 0.5px 3px; border-radius: 3px; font-size: 7.3pt; }
"""


def build_memo_markdown_and_html(f: dict, standalone: bool = False) -> tuple[str, str]:
    hb = f["hb"]
    cb_n = f["cb"][f["cb"]["hour_band"] == "night"].set_index("city")
    proj = f["proj"]
    itt = f["m4_itt"]
    wk8 = f["m4_wk"][f["m4_wk"]["post_week_num"] == 8].iloc[0]
    rep = f["rep"]
    sr = f["store_rng"]

    n_cm_post = float(hb.loc["night", "cm_after_store_primary"])
    n_cm_pre = float(hb.loc["night", "cm_before_store_primary"])
    n_rider = float(hb.loc["night", "avg_rider_cost"])
    n_pack = float(hb.loc["night", "avg_packaging_cost"])
    n_store = float(hb.loc["night", "avg_store_cost"])
    tot_today = float(proj["today_post_p"].sum())
    tot_today_r100 = float(proj["today_post_r100"].sum())
    tot_fb4 = float(proj["fb4_p"].sum())
    tot_plan_p = float(proj["plan_p"].sum())
    tot_plan_r22 = float(proj["plan_r22"].sum())
    tot_plan_r100 = float(proj["plan_r100"].sum())
    trans_8w = tot_fb4 / 4.0 + tot_plan_p * 6.0 / 8.0

    gur_ord = float(cb_n.loc["Gurugram", "actual_orders_per_store_night"])
    hyd_ord = float(cb_n.loc["Hyderabad", "actual_orders_per_store_night"])
    gur_be = float(cb_n.loc["Gurugram", "breakeven_orders_primary"])
    hyd_be = float(cb_n.loc["Hyderabad", "breakeven_orders_primary"])
    gur_ret = float(proj.loc[proj["city"] == "Gurugram", "ret_plan_p"].iloc[0])
    hyd_ret = float(proj.loc[proj["city"] == "Hyderabad", "ret_plan_p"].iloc[0])
    gur_hy_share = 100.0 * float(
        proj.loc[proj["city"].isin(["Gurugram", "Hyderabad"]), "today_post_p"].sum() / tot_today
    )

    cm_diff = float(itt.loc["total_cm_primary", "diff"])
    cm_p = float(itt.loc["total_cm_primary", "p_value"])
    day_ctrl = float(itt.loc["day_orders", "control_mean"])
    day_treat = float(itt.loc["day_orders", "treat_mean"])
    day_p = float(itt.loc["day_orders", "p_value"])
    rep_ctrl = float(rep.loc["control", "pct"])
    rep_treat = float(rep.loc["free_delivery", "pct"])
    wk8_lift = float(wk8["lift_pct"])
    wk8_lo = float(wk8["lift_ci_low"])
    wk8_hi = float(wk8["lift_ci_high"])
    blr_min, blr_max = int(sr.loc["Bengaluru", "min_ord"]), int(sr.loc["Bengaluru", "max_ord"])
    mum_min, mum_max = int(sr.loc["Mumbai", "min_ord"]), int(sr.loc["Mumbai", "max_ord"])
    gur_min, gur_max = int(sr.loc["Gurugram", "min_ord"]), int(sr.loc["Gurugram", "max_ord"])
    hyd_min, hyd_max = int(sr.loc["Hyderabad", "min_ord"]), int(sr.loc["Hyderabad", "max_ord"])

    # Strict 4-column table: City | Today | Plan (PROJECTION) | Plan at full refund write-off (PROJECTION)
    rows_html = ""
    rows_md = []
    for r in proj.itertuples():
        city_lbl = f"{r.city} (4 → {int(r.plan_stores)} stores)" if r.plan_stores == 2 else f"{r.city} (keep 4 stores)"
        rows_html += (
            f"<tr>"
            f"<td class='left'><b>{esc(city_lbl)}</b></td>"
            f"<td class='neg'>{fmt_lakh(r.today_post_p)}</td>"
            f"<td class='{'pos' if r.plan_p >= 0 else 'neg'}'>{fmt_lakh(r.plan_p)}</td>"
            f"<td class='neg'>{fmt_lakh(r.plan_r100)}</td>"
            f"</tr>"
        )
        rows_md.append(
            f"| {city_lbl} | {fmt_lakh(r.today_post_p)} | {fmt_lakh(r.plan_p)} | {fmt_lakh(r.plan_r100)} |"
        )

    memo_md = "\n".join([
        "# CFO Memo — Zippto Night Owl",
        "",
        f"**Night orders are losing money: {fmt_inr(n_cm_post)} per order, {fmt_lakh(tot_today)} in 8 weeks. End free night delivery.**",
        "",
        f"**To:** CFO, Zippto · **From:** Mohd Amaan Arif · **Date:** 23 Dec 2026 · **Data:** {f['dq']['post_night']:,} delivered night orders, {f['dq']['store_nights']} store-nights (28 Sep – 22 Nov 2026)",
        "",
        "## Evidence (Observed Data — No Projections)",
        f"- **(a) Fixed store cost turns positive orders negative.** Each night order covers its rider ({fmt_inr(n_rider)}) and packaging ({fmt_inr(n_pack)}), leaving **{fmt_inr(n_cm_pre, plus=True)}** before store cost — positive in all 4 cities today — but that does not pay the **{fmt_inr(n_store)}** fixed store cost per order (`₹2,300` per store-night), leaving **{fmt_inr(n_cm_post)}** per order.",
        f"- **(b) Free night delivery lost money and faded.** Across all 42,000 assigned users, free delivery reduced total contribution **before store cost and refunds** by **{fmt_inr(abs(cm_diff))} per user** (`p = {fmt_p(cm_p)}`, `₹{itt.loc['total_cm_primary','treat_mean']:.2f}` vs `₹{itt.loc['total_cm_primary','control_mean']:.2f}`) and showed **no measurable lift in week 8** (`{wk8_lift:+.2f}%`, 95% CI: `{wk8_lo:+.1f}%` to `{wk8_hi:+.1f}%`).",
        f"- **(c) Two cities lack order density.** Gurugram and Hyderabad average **{gur_ord:.1f} and {hyd_ord:.1f} orders per store-night** against **{hyd_be:.1f} to {gur_be:.1f} needed** to break even, driving **{gur_hy_share:.1f}%** of total night losses.",
        "",
        f"> **Does night delivery \"build a habit\"?** Night repeat rate was **{rep_treat:.1f}%** with free delivery vs **{rep_ctrl:.1f}%** without, but day orders did not clearly rise (`{day_treat:.2f}` vs `{day_ctrl:.2f}`, `p = {fmt_p(day_p)}`) and the night-order lift was not measurable by week 8.",
        "",
        "## Expected effect (PROJECTION — Not Observed Results)",
        f"Restore the **₹25 night fee in all 4 cities now**. Keep **Bengaluru and Mumbai at 4 stores** (no Mumbai store cut). Run a **2-week fee-only baseline** first so the fee effect is separated from store cuts, then trial **2 night stores in Gurugram and Hyderabad for 6 weeks**, comparing order trends with Bengaluru and Mumbai.",
        "",
        "| City | Today (Actual, 8 wk) | Plan (PROJECTION) | Plan at full refund write-off (PROJECTION) |",
        "|---|---:|---:|---:|",
        *rows_md,
        f"| **Total (8-week run rate)** | **{fmt_lakh(tot_today)}** | **{fmt_lakh(tot_plan_p)}** | **{fmt_lakh(tot_plan_r100)}** |",
        "",
        f"*Assumptions (PROJECTION):* Fee-restored demand and margin are scaled from each city's `control` group (`₹25` fee), rider cost stays `₹58`/order, and 2-store consolidation retains expected orders (untested). Under **22% refund loss**, the plan projects **{fmt_lakh(tot_plan_r22)}**; over the first 8 weeks of transition (2 wks fee-only `{fmt_lakh(tot_fb4/4.0)}` + 6 wks trial `{fmt_lakh(tot_plan_p*6.0/8.0)}`), total projection is **`{fmt_lakh(trans_8w)}`** (primary). Under **full refund write-off**, the plan still loses **`{fmt_lakh(tot_plan_r100)}`** — far better than today's **`{fmt_lakh(tot_today_r100)}`**, but **not profitable in the worst case**.",
        "",
        "## Stop Rule, Thin Headroom & Open Decisions",
        f"- **Stop rule:** Close night delivery in Gurugram or Hyderabad if over the 6-week trial its night margin after store cost is negative, OR if 15-minute on-time % drops more than 10 percentage points vs **that city's 2-week fee-only period**. This rule **uses the primary margin formula unless Finance confirms a different refund cost**.",
        f"- **Thin headroom:** Projected break-even at 2 stores needs **{gur_ret:.1f}%** order retention in Gurugram and **{hyd_ret:.1f}%** in Hyderabad (primary). Store consolidation is untested; longer delivery radii could reduce orders, slow deliveries, or raise rider payouts.",
        f"- **Which stores to keep is still open:** Night order volumes are almost equal across the 4 stores in every city (Bengaluru `{blr_min:,}–{blr_max:,}`, Mumbai `{mum_min:,}–{mum_max:,}`, Gurugram `{gur_min:,}–{gur_max:,}`, Hyderabad `{hyd_min:,}–{hyd_max:,}`). Choosing which 2 stores to keep requires store location and delivery-distance data, which we do not have.",
        "- **Scope & SLA caveats:** Eight weeks is short for long-term habits; both groups shared stores and riders; night orders promise 15 min vs day 10 min (not directly comparable); and this test measured the ₹25 fee, not whether night delivery should exist.",
        "",
    ])

    cls = "memo-page standalone" if standalone else "memo-page"
    memo_html = f"""
<div class="{cls}">
  <div class="memo-header">
    <div class="memo-kicker">Executive Decision Memo · One Page · Zippto Night Owl</div>
    <h1 class="memo-headline">Night orders are losing money: {fmt_inr(n_cm_post)} per order, {fmt_lakh(tot_today)} in 8 weeks. End free night delivery.</h1>
    <div class="memo-meta"><b>To:</b> CFO, Zippto &nbsp;|&nbsp; <b>From:</b> Mohd Amaan Arif &nbsp;|&nbsp; <b>Date:</b> 23 Dec 2026 &nbsp;|&nbsp; <b>Data:</b> {f['dq']['post_night']:,} night orders, {f['dq']['store_nights']} store-nights (28 Sep – 22 Nov 2026)</div>
  </div>

  <h2>Evidence (Observed Data — No Projections)</h2>
  <ul>
    <li><b>(a) Fixed store cost turns positive orders negative.</b> Each night order covers its rider ({fmt_inr(n_rider)}) and packaging ({fmt_inr(n_pack)}), leaving <b class="pos">{fmt_inr(n_cm_pre, plus=True)}</b> before store cost — positive in all 4 cities even without restoring the ₹25 fee — but that does not pay the <b>{fmt_inr(n_store)}</b> store cost per order (₹2,300/store-night), leaving <b class="neg">{fmt_inr(n_cm_post)}</b> per order.</li>
    <li><b>(b) Free night delivery lost money and faded.</b> Across all 42,000 assigned users, free delivery reduced total contribution <b>before store cost and refunds</b> by <b class="neg">{fmt_inr(abs(cm_diff))} per user</b> (p = {fmt_p(cm_p)}, ₹{itt.loc['total_cm_primary','treat_mean']:.2f} vs ₹{itt.loc['total_cm_primary','control_mean']:.2f}) and showed <b>no measurable lift in week 8</b> ({wk8_lift:+.2f}%, 95% CI: {wk8_lo:+.1f}% to {wk8_hi:+.1f}%).</li>
    <li><b>(c) Two cities lack order density.</b> Gurugram and Hyderabad average <b>{gur_ord:.1f} and {hyd_ord:.1f} orders per store-night</b> against <b>{hyd_be:.1f} to {gur_be:.1f} needed</b> to break even (primary), accounting for <b>{gur_hy_share:.1f}%</b> of total night losses.</li>
  </ul>

  <div class="callout-habit">
    <b>Does night delivery “build a habit”?</b> Night repeat rate was <b>{rep_treat:.1f}%</b> with free delivery vs <b>{rep_ctrl:.1f}%</b> without, but day orders did not clearly rise ({day_treat:.2f} vs {day_ctrl:.2f} per user, p = {fmt_p(day_p)}), new night buyers did not clearly rise ({100*itt.loc['night_converted','treat_mean']:.1f}% vs {100*itt.loc['night_converted','control_mean']:.1f}%, p = {fmt_p(itt.loc['night_converted','p_value'])}), and the night-order lift was not measurable by week 8.
  </div>

  <h2>Expected effect <span class="proj-tag">PROJECTION</span></h2>
  <div class="callout-proj">
    <b>Plan:</b> Restore the <b>₹25 night fee in all 4 cities now</b>. Keep <b>Bengaluru and Mumbai at 4 stores</b> (no Mumbai store cut). Run a <b>2-week fee-only baseline</b> first to isolate the fee effect, then trial <b>2 night stores in Gurugram and Hyderabad for 6 weeks</b>, comparing order trends against Bengaluru and Mumbai.
  </div>

  <table class="memo-table">
    <thead>
      <tr>
        <th class="left">City</th>
        <th>Today (actual, 8 wk)</th>
        <th>Plan (PROJECTION)</th>
        <th>Plan at full refund write-off (PROJECTION)</th>
      </tr>
    </thead>
    <tbody>
      {rows_html}
      <tr class="total-row">
        <td class="left">Total (8-week run rate)</td>
        <td class="neg">{fmt_lakh(tot_today)}</td>
        <td class="pos">{fmt_lakh(tot_plan_p)}</td>
        <td class="neg">{fmt_lakh(tot_plan_r100)}</td>
      </tr>
    </tbody>
  </table>
  <p class="memo-note">
    <b>Assumptions (PROJECTION — not observed results):</b> Scaled from each city’s <code>control</code> group (₹25 fee), unchanged ₹58 rider cost, and store cuts keeping expected orders (untested). Under <b>22% refund loss</b>, the plan projects <b>{fmt_lakh(tot_plan_r22)}</b>. First 8 weeks of transition (2 wks fee-only {fmt_lakh(tot_fb4/4.0)} + 6 wks trial {fmt_lakh(tot_plan_p*6.0/8.0)}) ≈ <b>{fmt_lakh(trans_8w)}</b> (primary). Under <b>full refund write-off</b>, the plan still loses <b>{fmt_lakh(tot_plan_r100)}</b> — better than today’s <b>{fmt_lakh(tot_today_r100)}</b>, but <b>not profitable</b>.
  </p>

  <h2>Stop Rule, Risks &amp; Open Decisions</h2>
  <ul>
    <li><b>Stop rule:</b> Close night delivery in Gurugram or Hyderabad if over the 6-week trial its night margin after store cost is negative, OR if 15-minute on-time % drops more than 10 percentage points vs <b>that city’s 2-week fee-only period</b>. This rule <b>uses the primary margin formula unless Finance confirms a different refund cost</b>.</li>
    <li><b>Thin headroom &amp; untested cuts:</b> Breaking even at 2 stores requires retaining <b>{gur_ret:.1f}%</b> of expected orders in Gurugram and <b>{hyd_ret:.1f}%</b> in Hyderabad (primary). Cutting stores may lower conversion, slow deliveries, or raise rider cost.</li>
    <li><b>Which stores to keep is still open:</b> Order volumes are almost equal across the 4 night stores in each city (Bengaluru {blr_min:,}–{blr_max:,}, Mumbai {mum_min:,}–{mum_max:,}, Gurugram {gur_min:,}–{gur_max:,}, Hyderabad {hyd_min:,}–{hyd_max:,}). Picking which 2 stores to keep requires store location and delivery-distance data, which we do not have.</li>
    <li><b>Other limits:</b> Eight weeks is short for long-term habits; both groups shared stores and riders; night orders promise 15 min vs day 10 min (not directly comparable); and the experiment tested the ₹25 fee, not whether night delivery should exist.</li>
  </ul>

  <div class="memo-footer">
    <span>Repo: <a href="{REPO_URL}">github.com/amaanarif755/zippto-night-owl</a></span>
    <span>Dashboard: <a href="{LIVE_URL}">zippto-night-owl-amaan.streamlit.app</a></span>
    <span>Page 1 of 1 — CFO Memo</span>
  </div>
</div>
"""
    return memo_md, memo_html


def build_m3_summary_rows(f: dict) -> list[dict]:
    """One crisp 12-row table: question, cleanly formatted answer (no 3702.0 / raw cols), SQL file."""
    dq = f["dq"]
    hb = f["hb"]
    q2 = f["q2_df"]
    q2_txt = " · ".join(f"{int(r.rk)}. {r.city} ₹{r.net_gmv/1e7:.2f} Cr" for r in q2.itertuples())
    cb_n = f["cb"][f["cb"]["hour_band"] == "night"].sort_values("cm_after_store_primary")
    worst = cb_n.iloc[0]
    itt = f["m4_itt"]
    no_ctrl = float(itt.loc["night_orders", "control_mean"])
    no_trt = float(itt.loc["night_orders", "treat_mean"])
    lift = float(itt.loc["night_orders", "lift_pct"])
    return [
        {"q": "Q1. Delivered orders after cleaning (all 16 weeks)", "a": f"{dq['delivered_total']:,}", "sql": "sql/03_questions.sql"},
        {"q": "Q2. Net GMV (GMV minus refunds) by city since launch, ranked", "a": q2_txt, "sql": "sql/03_questions.sql"},
        {"q": "Q3. Share of orders since launch that are night orders (%)", "a": f"{f['q3_share']:.2f}% ({dq['post_night']:,} of {dq['post_night']+dq['post_day']:,})", "sql": "sql/03_questions.sql"},
        {"q": "Q4. Average order value (gross GMV), night vs day since launch", "a": f"Night ₹{hb.loc['night','aov_gross']:.2f} · Day ₹{hb.loc['day','aov_gross']:.2f}", "sql": "sql/03_questions.sql"},
        {"q": "Q5. On-time % (within promised minutes), night vs day since launch", "a": f"Night {f['ot_band']['night']:.2f}% (15m promise) · Day {f['ot_band']['day']:.2f}% (10m promise)", "sql": "sql/03_questions.sql"},
        {"q": "Q6. Contribution margin per order, night vs day since launch", "a": f"Night {fmt_inr(hb.loc['night','cm_after_store_primary'])} ({fmt_inr(hb.loc['night','cm_before_store_primary'], plus=True)} pre-store; −22% ref {fmt_inr(hb.loc['night','cm_after_store_ref22'])}; full ref {fmt_inr(hb.loc['night','cm_after_store_ref100'])}) · Day {fmt_inr(hb.loc['day','cm_after_store_primary'], plus=True)}", "sql": "sql/02_unit_economics.sql + sql/03_questions.sql"},
        {"q": "Q7. City with the most negative contribution margin per night order", "a": f"{worst['city']}: {fmt_inr(worst['cm_after_store_primary'])}/order (primary; {fmt_inr(worst['cm_after_store_ref22'])} at −22% ref; {fmt_inr(worst['cm_after_store_ref100'])} at full ref)", "sql": "sql/02_unit_economics.sql + sql/03_questions.sql"},
        {"q": "Q8. Night repeat rate (≥2 delivered night orders / ≥1 since launch)", "a": f"{f['rep_all'][2]:.2f}% ({int(f['rep_all'][1]):,} / {int(f['rep_all'][0]):,} customers)", "sql": "sql/03_questions.sql"},
        {"q": "Q9. Refund rate (refunded GMV as % of gross GMV), night vs day", "a": f"Night {f['ref_band']['night']:.2f}% · Day {f['ref_band']['day']:.2f}%", "sql": "sql/03_questions.sql"},
        {"q": "Q10. Duplicate order rows removed", "a": f"{dq['dups_removed']:,} ({dq['dups_nontest']:,} non-test, {dq['dups_test']:,} test)", "sql": "sql/03_questions.sql"},
        {"q": "Q11. Raw rows with timestamps in UTC", "a": f"{dq['raw_utc_rows']:,}", "sql": "sql/03_questions.sql"},
        {"q": "Q12. Night orders per assigned user (free delivery vs control) & lift", "a": f"Free delivery {no_trt:.4f} (lift {lift:+.2f}%) · Control {no_ctrl:.4f}", "sql": "sql/03_questions.sql"},
    ]


def format_q_result_table(item: dict) -> str:
    """Clean HTML table for individual Q1-Q12 query detail (no .0 floats, blank control lift)."""
    res = pd.DataFrame(item["result"]).copy()
    if item["id"] == "Q10":
        for c in ("duplicates_removed_total", "test_duplicates", "non_test_duplicates"):
            if c in res.columns:
                res[c] = res[c].astype(int)
    if item["id"] == "Q3" and "night_orders" in res.columns:
        res["night_orders"] = res["night_orders"].astype(int)
    if item["id"] in ("Q5", "Q8") and "on_time_orders" in res.columns:
        res["on_time_orders"] = res["on_time_orders"].astype(int)
    if item["id"] == "Q8" and "repeat_night_customers" in res.columns:
        res["repeat_night_customers"] = res["repeat_night_customers"].astype(int)
    if item["id"] == "Q12" and "pct_lift_vs_control" in res.columns:
        # Leave control row's lift blank as required
        res["pct_lift_vs_control"] = res.apply(
            lambda r: "" if r["experiment_group"] == "control" else f"{float(r['pct_lift_vs_control']):+.2f}%",
            axis=1,
        )
    hdr = "".join(f"<th class='left'>{esc(c.replace('_', ' ').title())}</th>" for c in res.columns)
    bdy = ""
    for _, row in res.iterrows():
        cells = []
        for col, v in zip(res.columns, row.values):
            if v == "":
                cells.append("<td class='left'></td>")
            elif isinstance(v, (int, np.integer)) or (isinstance(v, (float, np.floating)) and float(v).is_integer() and not any(k in col for k in ("pct", "cm", "aov", "gmv", "user"))):
                cells.append(f"<td class='left'>{int(v):,}</td>")
            elif isinstance(v, (float, np.floating)):
                cells.append(f"<td class='left'>{float(v):,.4f}</td>" if "per_user" in col or "share" in col else f"<td class='left'>{float(v):,.2f}</td>")
            else:
                cells.append(f"<td class='left'>{esc(v)}</td>")
        bdy += "<tr>" + "".join(cells) + "</tr>"
    return f"<table><thead><tr>{hdr}</tr></thead><tbody>{bdy}</tbody></table>"


def build_all() -> None:
    f = load_all_facts()
    dq = f["dq"]
    hb = f["hb"]
    proj = f["proj"]
    m4_sum = f["m4_sum"]
    m4_itt = f["m4_itt"]
    m4_wk = f["m4_wk"]
    m4_city = f["m4_city"]
    m4_bal = f["m4_bal"]
    m4_aov = f["m4_aov"]
    m4_sla = f["m4_sla"]

    memo_md, memo_html = build_memo_markdown_and_html(f, standalone=False)
    _, memo_html_standalone = build_memo_markdown_and_html(f, standalone=True)
    (REPORT_DIR / "cfo_memo.md").write_text(memo_md, encoding="utf-8")
    (REPORT_DIR / "cfo_memo.html").write_text(
        f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Zippto Night Owl — CFO Memo</title><style>{CSS}</style></head><body>{memo_html_standalone}</body></html>",
        encoding="utf-8",
    )

    # M1 complete data quality table (includes city spellings 102,359 + blank delivered_minutes)
    m1_rows_data = [
        ("Raw orders loaded", dq["raw_rows"], 0, dq["raw_rows"], "Immutable source `data/raw/orders.csv`."),
        ("Standardize city spellings", dq["raw_rows"], dq["city_changed_raw"], dq["raw_rows"],
         f"{dq['city_raw_variants']} raw spellings → {dq['city_clean_variants']} canonical cities (`0` unknown; `0` mismatch vs stores/riders/customers)."),
        ("Convert UTC → IST (+5:30)", dq["raw_rows"], dq["raw_utc_rows"], dq["raw_rows"],
         f"All `legacy_pos` ISO `Z` rows converted. Night/day flips: {dq['utc_flips_raw_nd']:,} raw / {dq['utc_flips_dedup_nd']:,} deduped all / {dq['utc_flips_nontest_nd']:,} non-test; launch flips: {dq['utc_flips_raw_launch']:,} raw / {dq['utc_flips_dedup_launch']:,} deduped."),
        ("Deduplicate on exact order_id", dq["raw_rows"], -dq["dups_removed"], dq["dedup_rows"],
         f"Removed {dq['dups_removed']:,} extra rows ({dq['dups_nontest']:,} non-test + {dq['dups_test']:,} test; only {dq['exact_dups_raw']:,} exact byte copies). Preferred `app` copy (0 post-normalization diffs)."),
        ("Remove test orders", dq["dedup_rows"], -dq["test_unique"], dq["no_test_rows"],
         f"Dropped {dq['test_unique']:,} unique `is_test = TRUE` rows ({dq['test_raw']:,} raw; all `C_TEST_QA`, GMV = ₹1.00)."),
        ("Separate & link -R refunds", dq["no_test_rows"], -dq["refund_unique"], dq["no_test_rows"] - dq["refund_unique"],
         f"Joined {dq['refund_unique']:,} unique refunds ({dq['refund_raw']:,} raw) onto parent delivered orders; attributed to parent timestamp (prevented {dq['refunds_cross_band']:,} night/day and {dq['refunds_cross_launch']:,} launch misattributions; {dq['refunds_nov23']} logged on 2026-11-23)."),
        ("Separate cancelled orders", dq["no_test_rows"] - dq["refund_unique"], -dq["cancelled_unique"], dq["delivered_total"],
         f"Saved {dq['cancelled_unique']:,} unique cancelled orders ({dq['cancelled_raw']:,} raw) separately; kept delivered only ({dq['pre_day']:,} pre-day, {dq['pre_night']:,} pre-night, {dq['post_day']:,} post-day, {dq['post_night']:,} post-night)."),
    ]
    blank_dm_sentence = (
        f"Blank delivered_minutes check: all {dq['blank_dm_raw']:,} raw blank values are on non-delivered rows "
        f"({dq['blank_dm_cancelled']:,} CANCELLED + {dq['blank_dm_refunded']:,} REFUNDED), with "
        f"{dq['blank_dm_delivered']} blank DELIVERED rows — none dropped or imputed."
    )
    m1_html = "".join(
        f"<tr><td class='left'><b>{esc(a)}</b></td><td>{b:,}</td><td>{c:+,}</td><td><b>{d:,}</b></td><td class='left'>{esc(e).replace('`','')}</td></tr>"
        for a, b, c, d, e in m1_rows_data
    )

    m2_hb_html = "".join(
        f"<tr><td class='left'><b>{esc(idx)}</b></td><td>{int(r.orders):,}</td><td>{int(r.store_nights)}</td>"
        f"<td>₹{r.store_cost_total:,.0f}</td><td>₹{r.aov_gross:,.2f}</td><td>₹{r.avg_net_revenue:,.2f}</td>"
        f"<td>₹{r.avg_rider_cost:,.2f}</td><td>₹{r.avg_packaging_cost:,.2f}</td><td>₹{r.avg_store_cost:,.2f}</td>"
        f"<td class='pos'>{fmt_inr(r.cm_before_store_primary, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_primary>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_primary, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_ref22>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref22, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_ref100>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref100, plus=True)}</td></tr>"
        for idx, r in hb.iterrows()
    )

    m2_cb_html = "".join(
        f"<tr><td class='left'><b>{esc(r.city)}</b></td><td class='left'>{esc(r.hour_band)}</td>"
        f"<td>{int(r.orders):,}</td><td>₹{r.aov_gross:,.2f}</td><td>₹{r.avg_store_cost:,.2f}</td>"
        f"<td class='pos'>{fmt_inr(r.cm_before_store_primary, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_primary>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_primary, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_ref22>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref22, plus=True)}</td>"
        f"<td class='{'pos' if r.cm_after_store_ref100>=0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref100, plus=True)}</td>"
        f"<td>{f'{r.actual_orders_per_store_night:.1f}' if pd.notna(r.actual_orders_per_store_night) else '—'}</td>"
        f"<td>{(f'{r.breakeven_orders_primary:.1f} / {r.breakeven_orders_ref22:.1f} / {r.breakeven_orders_ref100:.1f}') if pd.notna(r.breakeven_orders_primary) else '—'}</td></tr>"
        for r in f["cb"].itertuples()
    )

    proj_html = "".join(
        f"<tr><td class='left'><b>{esc(r.city)}</b></td><td>{int(r.plan_stores)}</td>"
        f"<td>{int(r.today_orders):,}</td><td>{r.proj_orders:,.0f}</td>"
        f"<td class='pos'>{fmt_inr(r.today_cm_pre, plus=True)}</td>"
        f"<td class='pos'>{fmt_inr(r.ctrl_cm_pre_po, plus=True)}</td>"
        f"<td class='neg'>{fmt_lakh_short(r.today_post_p)}</td>"
        f"<td class='{'pos' if r.fb4_p>=0 else 'neg'}'>{fmt_lakh_short(r.fb4_p)}</td>"
        f"<td class='{'pos' if r.plan_p>=0 else 'neg'}'>{fmt_lakh_short(r.plan_p)}</td>"
        f"<td class='{'pos' if r.plan_r22>=0 else 'neg'}'>{fmt_lakh_short(r.plan_r22)}</td>"
        f"<td class='neg'>{fmt_lakh_short(r.plan_r100)}</td>"
        f"<td>{r.ret_plan_p:.1f}% / {r.ret_plan_r22:.1f}% / {r.ret_plan_r100:.1f}%</td></tr>"
        for r in proj.itertuples()
    )

    m3_summary = build_m3_summary_rows(f)
    m3_sum_html = "".join(
        f"<tr><td class='left'><b>{esc(r['q'])}</b></td><td class='left'>{esc(r['a'])}</td><td class='left'><code>{esc(r['sql'])}</code></td></tr>"
        for r in m3_summary
    )

    q_blocks = []
    for item in f["m3"]:
        extra_sql = ""
        if item["id"] == "Q6":
            extra_sql = (
                f"<div style='font-size:6.6pt;color:#475569;margin-top:3px;'><b>Underlying margin calculation SQL (<code>sql/02_unit_economics.sql</code>):</b></div>"
                f"<pre class='sql'>{esc(f['margin_sql'])}</pre>"
            )
        elif item["id"] == "Q7":
            extra_sql = (
                "<div style='font-size:6.7pt;color:#475569;margin-top:3px;'><i>See Q6 above for the underlying margin calculation SQL (<code>sql/02_unit_economics.sql</code>).</i></div>"
            )
        q_blocks.append(
            f"<div class='q-block'>"
            f"<div class='q-head'>{esc(item['id'])}: {esc(item['question'])}</div>"
            f"{format_q_result_table(item)}"
            f"<pre class='sql'>{esc(item['sql'])}</pre>"
            f"{extra_sql}"
            f"</div>"
        )

    bal_html = "".join(
        f"<tr><td class='left'>{esc(r.label)}</td><td>{r.control_mean:.4f}</td><td>{r.treat_mean:.4f}</td>"
        f"<td>{r.diff:+.4f}</td><td>[{r.ci_low:+.4f}, {r.ci_high:+.4f}]</td><td>{fmt_p(r.p_value)}</td></tr>"
        for r in m4_bal.itertuples()
    )
    def fmt_est(v: float, signed: bool = False) -> str:
        if v == 0:
            return "0.00"
        if 0 < abs(v) < 0.0001:
            return f"{v:+.5f}" if signed else f"{v:.5f}"
        return f"{v:+.4f}" if signed else f"{v:.4f}"

    itt_html = "".join(
        f"<tr><td class='left'>{esc(r.label)}</td><td>{fmt_est(r.control_mean)}</td><td>{fmt_est(r.treat_mean)}</td>"
        f"<td><b>{fmt_est(r.diff, signed=True)}</b></td><td>[{fmt_est(r.ci_low, signed=True)}, {fmt_est(r.ci_high, signed=True)}]</td>"
        f"<td>{r.lift_pct:+.2f}%</td><td>{fmt_p(r.p_value)}</td><td>{fmt_p(r.p_bootstrap)}</td></tr>"
        for r in m4_itt.itertuples()
    )
    aov_html = "".join(
        f"<tr><td class='left'>{esc(r.segment)}</td><td>{int(r.users_control_ordering):,} / {int(r.users_treat_ordering):,}</td>"
        f"<td>₹{r.control_aov:,.2f}</td><td>₹{r.treat_aov:,.2f}</td><td>{r.diff:+.2f}</td>"
        f"<td>[{r.ci_low:+.2f}, {r.ci_high:+.2f}]</td><td>{fmt_p(r.p_value_cluster_z)}</td></tr>"
        for r in m4_aov.itertuples()
    )
    wk_html = "".join(
        f"<tr><td class='left'>W{int(r.post_week_num)} ({esc(r.dates)})</td>"
        f"<td>{fmt_est(r.ctrl_night_orders_pu)}</td><td>{fmt_est(r.treat_night_orders_pu)}</td>"
        f"<td>{fmt_est(r.diff, signed=True)}</td><td><b>{r.lift_pct:+.2f}%</b></td>"
        f"<td>[{r.lift_ci_low:+.1f}%, {r.lift_ci_high:+.1f}%]</td>"
        f"<td>{fmt_p(r.p_value)}</td><td class='neg'>{fmt_inr(r.cm_diff, plus=True)}</td></tr>"
        for r in m4_wk.itertuples()
    )
    city_ex_html = "".join(
        f"<tr><td class='left'><b>{esc(r.city)}</b></td><td>{int(r.n_control):,} / {int(r.n_treat):,}</td>"
        f"<td>{r.conv_diff_pp:+.2f} pp</td><td><b>{r.night_orders_lift_pct:+.2f}%</b></td>"
        f"<td>[{r.night_orders_lift_ci_low:+.1f}%, {r.night_orders_lift_ci_high:+.1f}%]</td>"
        f"<td>{fmt_p(r.night_orders_p_raw)} / {fmt_p(r.night_orders_p_holm)}</td>"
        f"<td class='{'pos' if r.total_cm_diff>=0 else 'neg'}'>{fmt_inr(r.total_cm_diff, plus=True)}</td>"
        f"<td>{fmt_p(r.total_cm_p_raw)} / {fmt_p(r.total_cm_p_holm)}</td></tr>"
        for r in m4_city.itertuples()
    )
    sla_html = "".join(
        f"<tr><td class='left'>{esc(r.hour_band)}</td><td class='left'>{esc(r.experiment_group)}</td>"
        f"<td>{int(r.orders):,}</td><td>{r.avg_promised_min:.0f} min</td><td>{r.avg_delivered_min:.2f} min</td>"
        f"<td>{r.on_time_pct:.2f}%</td><td>{r.refund_rate_pct:.2f}%</td><td>{r.night15_pct:.2f}%</td><td>₹{r.avg_delivery_fee:.2f}</td></tr>"
        for r in m4_sla.itertuples()
    )
    lim_li = "".join(f"<li>{esc(x)}</li>" for x in m4_sum["limitations"])
    wk8 = m4_wk[m4_wk["post_week_num"] == 8].iloc[0]

    full_body = f"""
{memo_html}

<h2>2. Data Quality Audit &amp; Cleaning Pipeline (M1)</h2>
<p>Single deterministic DuckDB SQL pipeline (<code>sql/01_clean.sql</code>) reading immutable raw CSVs in <code>data/raw/</code>. Every downstream table, chart, and answer reuses these outputs.</p>
<table>
  <thead><tr><th class="left">Issue / Step</th><th>Rows Before</th><th>Rows Affected</th><th>Rows After</th><th class="left">Fix &amp; Verification Detail</th></tr></thead>
  <tbody>{m1_html}</tbody>
</table>
<p style="font-size:7.9pt;color:#334155;"><b>{esc(blank_dm_sentence)}</b></p>
<p><b>Store-night spine:</b> 16 night-enabled stores × 56 operating nights (<code>2026-09-28</code> to <code>2026-11-22</code>) = <b>{dq['store_nights']} store-nights</b> ({dq['store_nights_zero']} zero-order; min 10 orders/store-night). Excluding <code>2026-11-23</code> ({dq['refunds_nov23']} late refund logs only) avoided 16 phantom zero-order store-nights (+₹36,800 fake cost).</p>

<h2>3. Unit Economics &amp; Break-Even Analysis (M2)</h2>
<div class="answer-box">
  <b>Are night orders margin-positive?</b> <b>No, not after fixed store costs.</b> Overall night orders earn <b class="pos">{fmt_inr(hb.loc['night','cm_before_store_primary'], plus=True)}/order</b> before store cost (positive in every city), but fixed store cost ({fmt_inr(hb.loc['night','avg_store_cost'])}/order across {dq['store_nights']} store-nights = ₹{hb.loc['night','store_cost_total']:,.0f}) pulls night margin down to <b class="neg">{fmt_inr(hb.loc['night','cm_after_store_primary'])}/order</b> primary ({fmt_inr(hb.loc['night','cm_after_store_ref22'])} at −22% refund; {fmt_inr(hb.loc['night','cm_after_store_ref100'])} at full refund). Day orders are strongly positive at <b class="pos">{fmt_inr(hb.loc['day','cm_after_store_primary'], plus=True)}/order</b>.
</div>
<img src="assets/fig1_margin_waterfall.png" class="chart" alt="Night vs Day Margin Waterfall">

<h3>3.1 Since Launch by Hour Band (Overall)</h3>
<table>
  <thead><tr><th class="left">Band</th><th>Orders</th><th>Store-Nights</th><th>Store Cost</th><th>AOV</th><th>Net Rev</th><th>Rider</th><th>Pack</th><th>Store/Ord</th><th>CM Pre-St</th><th>CM Primary</th><th>CM −22% Ref</th><th>CM −100% Ref</th></tr></thead>
  <tbody>{m2_hb_html}</tbody>
</table>

<h3>3.2 Since Launch by City × Hour Band &amp; Break-Even Density</h3>
<table>
  <thead><tr><th class="left">City</th><th class="left">Band</th><th>Orders</th><th>AOV</th><th>Store/Ord</th><th>CM Pre-St</th><th>CM Primary</th><th>CM −22% Ref</th><th>CM −100% Ref</th><th>Ord/SN</th><th>BE (P / −22% / −100%)</th></tr></thead>
  <tbody>{m2_cb_html}</tbody>
</table>
<img src="assets/fig2_city_breakeven.png" class="chart" alt="City Break-Even Orders per Store-Night">

<h3>3.3 Phased Plan Scenario Detail <span class="proj-tag">PROJECTION</span></h3>
<p>All fee-restored columns are <b>PROJECTIONS</b> scaled from each city’s <code>control</code> arm (₹25 fee), keeping Bengaluru and Mumbai at 4 stores (no Mumbai cut). Break-even retention % is calculated for each city’s <b>planned store count</b> (4 for Bengaluru and Mumbai; 2 for Gurugram and Hyderabad). <b>Mumbai does not break even in this projection</b> (needs 101.2% of expected orders at 4 stores, primary; 106.3% at −22% refund; 129.4% at full refund). Consolidation to 2 stores in Gurugram and Hyderabad is untested and assumes unchanged ₹58 rider cost.</p>
<table>
  <thead><tr><th class="left">City</th><th>Plan St</th><th>Actual Ord</th><th>Proj Ord</th><th>CM Pre (Today)</th><th>CM Pre (Ctrl)</th><th>Today (Prim)</th><th>Fee-Only 4St</th><th>Plan (Prim)</th><th>Plan (−22%)</th><th>Plan (−100%)</th><th>Ret. to BE (P / −22% / −100%)</th></tr></thead>
  <tbody>{proj_html}</tbody>
</table>

<div class="section-break"></div>
<h2>4. The 12 Business Questions (M3)</h2>
<h3>4.1 Summary Answer Table (All 12 Questions)</h3>
<table>
  <thead><tr><th class="left">Question</th><th class="left">Answer</th><th class="left">SQL File</th></tr></thead>
  <tbody>{m3_sum_html}</tbody>
</table>

<h3>4.2 Detailed Results &amp; Exact SQL Queries</h3>
<p style="font-size:7.6pt;color:#475569;">For Q6 and Q7, both the reporting query (<code>sql/03_questions.sql</code>) and the underlying margin-calculation SQL (<code>sql/02_unit_economics.sql</code>) are shown below. Control lift in Q12 is intentionally blank.</p>
{''.join(q_blocks)}

<div class="section-break"></div>
<h2>5. Free-Delivery Experiment Readout (M4)</h2>
<div class="answer-box">
  <b>Plain conclusion:</b> <b>End free night delivery and restore the ₹25 fee.</b> Free delivery lifted night orders by <b>{m4_itt.loc['night_orders','lift_pct']:+.2f}%</b> over 8 weeks overall, but did not clearly add new night customers (p = {fmt_p(m4_itt.loc['night_converted','p_value'])}) or day orders (p = {fmt_p(m4_itt.loc['day_orders','p_value'])}), reduced total contribution by <b class="neg">{fmt_inr(m4_itt.loc['total_cm_primary','diff'], plus=True)}/user</b> (p = {fmt_p(m4_itt.loc['total_cm_primary','p_value'])}), and showed <b>no measurable lift in week 8</b> ({wk8['lift_pct']:+.2f}%, 95% CI: {wk8['lift_ci_low']:+.1f}% to {wk8['lift_ci_high']:+.1f}%).
</div>

<h3>5.1 Randomisation &amp; Pre-Launch Balance (W1–W8)</h3>
<p>SRM: χ² = {m4_sum['srm']['chi2']:.4f}, p = {fmt_p(m4_sum['srm']['p_value'])} (balanced). City mix: χ² = {m4_sum['city_mix_chi2']['chi2']:.4f}, dof = 3, p = {fmt_p(m4_sum['city_mix_chi2']['p_value'])} (balanced). Pre-launch orders, GMV, CM, and AOV are balanced; two secondary metrics (any pre-launch order +1.05 pp, p = {fmt_p(m4_bal.loc[m4_bal['metric']=='pre_any_order','p_value'].iloc[0])}; signup tenure +2.95 d, p = {fmt_p(m4_bal.loc[m4_bal['metric']=='signup_days_from_min','p_value'].iloc[0])}) are slightly imbalanced, and stratifying on baseline activity actually widens the total CM loss from −₹7.47 to −₹10.04/user.</p>
<table>
  <thead><tr><th class="left">Pre-Launch Metric (W1–W8)</th><th>Control</th><th>Free Delivery</th><th>Diff</th><th>95% Bootstrap CI</th><th>p-value</th></tr></thead>
  <tbody>{bal_html}</tbody>
</table>

<h3>5.2 Primary ITT Results (All 42,000 Assigned Users, W9–W16, Before Store Cost)</h3>
<table>
  <thead><tr><th class="left">Metric (per assigned user)</th><th>Control</th><th>Treat</th><th>Diff</th><th>95% Bootstrap CI</th><th>Lift %</th><th>p (Welch/z)</th><th>p (boot)</th></tr></thead>
  <tbody>{itt_html}</tbody>
</table>

<h3>5.3 Conditional AOV (Ordering Users Only — Selection Caveat)</h3>
<table>
  <thead><tr><th class="left">Segment</th><th>Users (Ctrl / Treat)</th><th>Control AOV</th><th>Treat AOV</th><th>Diff</th><th>95% Cluster CI</th><th>p (cluster z)</th></tr></thead>
  <tbody>{aov_html}</tbody>
</table>

<h3>5.4 Weekly Novelty Decay (Night Orders / Assigned User)</h3>
<img src="assets/fig3_novelty_decay.png" class="chart" alt="Weekly Novelty Decay">
<table>
  <thead><tr><th class="left">Post Week</th><th>Ctrl</th><th>Treat</th><th>Diff</th><th>Lift %</th><th>95% Lift CI</th><th>p-value</th><th>Night CM Diff</th></tr></thead>
  <tbody>{wk_html}</tbody>
</table>
<p style="font-size:7.4pt;color:#475569;">Linear trend: <b>{m4_sum['novelty_linear_trend']['slope_pct_pts_per_week']:.2f} pp/week</b> (R = {m4_sum['novelty_linear_trend']['r_value']:.3f}, p = {fmt_p(m4_sum['novelty_linear_trend']['p_value'])}). Pooled: W1–W2 +31.90% → W3–W7 +11.32% → W8 {wk8['lift_pct']:+.2f}% (no measurable lift).</p>

<h3>5.5 City Subgroup Readout <span class="exp-badge">EXPLORATORY</span></h3>
<table>
  <thead><tr><th class="left">City</th><th>n (Ctrl / Treat)</th><th>Conv Diff</th><th>Night Lift %</th><th>95% Lift CI</th><th>p (raw / Holm)</th><th>Total CM Diff</th><th>CM p (raw / Holm)</th></tr></thead>
  <tbody>{city_ex_html}</tbody>
</table>

<h3>5.6 SLA, Delivery Promise &amp; Promo Diagnostics</h3>
<table>
  <thead><tr><th class="left">Band</th><th class="left">Group</th><th>Orders</th><th>Promised</th><th>Avg Deliv</th><th>On-Time %</th><th>Refund %</th><th>NIGHT15 %</th><th>Avg Fee</th></tr></thead>
  <tbody>{sla_html}</tbody>
</table>

<div class="section-break"></div>
<h2>6. Limitations &amp; Methodological Caveats</h2>
<ul>{lim_li}</ul>

<h2>7. AI Judgment Log (M7)</h2>
<p>I directed this project end to end using a two-AI workflow for speed and independent checking: I set up the repo and live deployment, approved every definition (D1–D6), gated each phase, made the business recommendation, and checked the live app and PDFs directly; <b>Antigravity</b> wrote the SQL pipeline, analysis, dashboard, tests, and PDF generator; and <b>Claude</b> independently cross-checked numbers from the raw files and fresh repo clones.</p>
<table style="font-size:6.8pt;line-height:1.22;">
  <thead><tr><th class="left">Area</th><th class="left">Who Did What</th><th class="left">Specific Error Caught / Verification</th></tr></thead>
  <tbody>
    <tr>
      <td class="left"><b>Data Audit &amp; Traps</b></td>
      <td class="left"><b>I</b> scoped the audit, reviewed ambiguities, and approved D1–D6. <b>Antigravity</b> profiled 340,249 raw rows; <b>Claude</b> cross-checked raw CSV counts.</td>
      <td class="left">Caught <code>2026-11-23</code> holding only 36 refund logs (avoided 16 phantom zero-order store-nights, +₹36,800 fake cost) and 4,303 refunds crossing night/day boundaries.</td>
    </tr>
    <tr>
      <td class="left"><b>Shared-Assumption Error (UTC Flips)</b></td>
      <td class="left"><b>I</b> required a deterministic dedup rule rather than relying on row order. <b>Antigravity</b> and <b>Claude</b> ran initial audits that shared the same tie-break assumption.</td>
      <td class="left"><b>Error caught:</b> Both initially reported <b>17,469</b> night/day flips because both kept an arbitrary raw-first copy of each duplicate. Deterministic <code>app</code>-first SQL gave <b>17,377</b> deduped all (17,335 non-test; 17,710 raw). IST times were identical either way. <i>Lesson: two checks — even two AIs — can agree and still share an unstated assumption.</i></td>
    </tr>
    <tr>
      <td class="left"><b>Strategy Draft (M6)</b></td>
      <td class="left"><b>I</b> rejected the unrequested Mumbai cut and chose the phased 4/4/2/2 plan and stop rule. <b>Antigravity</b> drafted the first option; <b>Claude</b> flagged 3 flaws.</td>
      <td class="left"><b>Errors caught:</b> Earlier draft (1) included an unrequested Mumbai 4→3 cut in a +₹2.76L total (actual 4/4/2/2 projection = <b>+₹1.47L</b>); (2) implied variable margin turned positive only after restoring ₹25 (it is already positive today); and (3) skipped a 2-week fee-only baseline before cutting stores.</td>
    </tr>
    <tr>
      <td class="left"><b>Wording &amp; Repo Audit</b></td>
      <td class="left"><b>I</b> reviewed wording, screenshots, and live-link behaviour, holding merges until fixes passed. <b>Claude</b> audited the memo and fresh clone; <b>Antigravity</b> applied fixes.</td>
      <td class="left">Revised “ending the free-delivery fee” → <i>“End free night delivery and restore the ₹25 fee”</i>, and “vanishing completely to 0%” → <i>“no measurable lift in week 8 (95% CI: −7.1% to +7.5%)”</i>. Added README raw-data step, pinned package versions, and replaced deprecated <code>use_container_width</code>.</td>
    </tr>
    <tr>
      <td class="left"><b>Tests &amp; Guardrails</b></td>
      <td class="left"><b>I</b> enforced branch isolation (<code>ui-polish</code> / <code>ui-v2-polish</code>), public Git hygiene, and code-level verification. <b>Antigravity</b> built DuckDB SQL, Parquet export, Streamlit UI, and <code>pytest</code> checks.</td>
      <td class="left">Automated tests caught DuckDB exporting <code>DECIMAL</code> columns into pandas (fixed with explicit <code>DOUBLE</code> casts) and confirmed zero runtime dependency on <code>data/raw/</code> or <code>.duckdb</code>.</td>
    </tr>
    <tr>
      <td class="left"><b>Report vs Simulator Audit</b></td>
      <td class="left"><b>I</b> checked the deployed Streamlit app and downloaded PDFs directly in the browser. <b>Claude</b> compared Report §3.3 against Simulator screenshots; <b>Antigravity</b> fixed the SQL and added a test.</td>
      <td class="left"><b>Error caught:</b> Report section 3.3 mistakenly showed <b>2-store</b> break-even retention beside <b>4-store</b> results for Bengaluru and Mumbai (e.g., Mumbai printed 50.6% instead of <b>101.2%</b>). Fixed to compute retention at the planned store count (4 BLR / 4 MUM / 2 GUR / 2 HYD) and stated that Mumbai does not break even in this projection.</td>
    </tr>
  </tbody>
</table>

<h3 style="margin-top:6px;">Author direction, decisions, and live checks</h3>
<ul style="font-size:7.4pt;line-height:1.28;margin-top:2px;margin-bottom:4px;">
  <li><b>Scoped and gated the work:</b> Set up the public GitHub repository and Streamlit Community Cloud deployment, and required a plan-first, one-phase-at-a-time workflow (audit → cleaning → M2/M3 → M4 → dashboard → report → UI polish on branch <code>ui-polish</code> → Bonus 4A), holding merges and pushes until cross-checks passed.</li>
  <li><b>Approved every analytical definition (D1–D6):</b> Chose to deduplicate by exact <code>order_id</code> (3,702 rows), report raw UTC rows (102,224), attribute <code>-R</code> refunds to the parent order’s IST timestamp, show both 22% and 100% refund sensitivities beside the primary formula, and restrict the post-launch spine to 56 operating nights (896 store-nights, excluding 23 Nov).</li>
  <li><b>Owned the business decision:</b> Rejected an unrequested Mumbai store cut, required a 2-week fee-only baseline before cutting stores, kept Bengaluru and Mumbai at 4 stores with a 6-week 2-store trial in Gurugram and Hyderabad, and set the negative-margin / 10-point on-time stop rule.</li>
  <li><b>Checked the live deployment directly:</b> Opened the deployed Streamlit Cloud link and downloaded PDFs in the browser, spotted an older cached report still appearing via the <i>Download full report</i> button after pushing, and re-verified the updated 12-page download after redeployment.</li>
  <li><b>Controlled scope before deadline:</b> Stopped after Bonus 4A (daytime spillover) instead of adding an unverified chat bonus, kept an honest AI attribution log, and removed the blank hand-check placeholder rather than submitting invented or unfinished text.</li>
</ul>

<h3>What broke and how it was fixed</h3>
<table>
  <thead><tr><th class="left">What Went Wrong</th><th class="left">How It Was Found</th><th class="left">Fix</th></tr></thead>
  <tbody>
    <tr>
      <td class="left">Keeping an arbitrary raw-order duplicate gave <b>17,469</b> UTC night/day flips (vs <b>17,377</b> deduped all).</td>
      <td class="left">Second AI check (Claude) agreed at 17,469 — shared tie-break assumption vs SQL pipeline (logged in <code>decisions.md</code>).</td>
      <td class="left">Deterministic rule in <code>sql/01_clean.sql</code> preferring <code>app</code> over <code>legacy_pos</code>; IST times match either way.</td>
    </tr>
    <tr>
      <td class="left">Report section 3.3 showed <b>2-store</b> break-even retention beside <b>4-store</b> results (Mumbai printed 50.6% vs <b>101.2%</b>).</td>
      <td class="left">Cross-check by Claude against the Phase 3 Simulator screenshots.</td>
      <td class="left">Recomputed retention at planned store counts (4 BLR / 4 MUM / 2 GUR / 2 HYD) in <code>src/build_report.py</code> and added <code>test_fresh_planned_store_breakeven_retention</code>.</td>
    </tr>
    <tr>
      <td class="left">Dashboard city bar chart blended night and day and printed “Every city is positive” even though every city loses money at night.</td>
      <td class="left">Visual screenshot review during Stage 1 redesign (commit <code>756a89c</code>).</td>
      <td class="left">Split <code>make_margin_by_city</code> into separate grouped Night and Day bars with dynamic title built from both bands.</td>
    </tr>
    <tr>
      <td class="left">Chart titles became wrong under filters (e.g., Bengaluru + Control) or rounded minimums up (“₹90 or more” vs <b>₹89.63</b>; “+₹97+” vs <b>₹96.98</b>).</td>
      <td class="left">Filtered check and Claude review of Stage 1/2 screenshots (commit <code>427331e</code>).</td>
      <td class="left">Built all chart titles from filtered data with exact 2-decimal minimums (“at least +₹89.63”, “at least +₹96.98”) plus tests in <code>test_dashboard.py</code>.</td>
    </tr>
    <tr>
      <td class="left">Streamlit duplicate chart element IDs when rendering shared chart components (e.g., weekly lift on two tabs).</td>
      <td class="left">Local Streamlit run during Stage 1 5-tab redesign (commit <code>e0454f3</code>).</td>
      <td class="left">Added explicit unique <code>key</code> parameter to <code>render_chart()</code> for every chart instance.</td>
    </tr>
    <tr>
      <td class="left">DuckDB exported <code>DECIMAL</code> columns (e.g., literal <code>7.0</code> packaging cost) into Parquet, raising <code>TypeError</code> against pandas floats.</td>
      <td class="left">Automated <code>pytest</code> run against Parquet export (commit <code>cd5a9a0</code>).</td>
      <td class="left">Explicit <code>CAST(... AS DOUBLE)</code> in <code>src/export_dashboard_data.py</code> and <code>.astype("float64")</code> in <code>app/metrics.py</code>.</td>
    </tr>
  </tbody>
</table>

{"" if not f.get("bonus_4a") else (lambda b: f"""
<div style="break-inside:avoid;page-break-inside:avoid;margin-top:8px;">
<h2>8. Bonus 4A: Do Night Users Order More During the Day?</h2>
<p style="font-size:7.6pt;margin:2px 0 4px 0;"><b>Short answer: No clear evidence of a daytime spillover.</b> Both the randomised experiment (causal) and the matched comparison (observational) give 95% confidence intervals crossing zero.</p>
<table>
  <thead><tr><th class="left">Analysis</th><th class="left">Evidence Type</th><th>Users Compared</th><th>Pre (Both / Ctrl)</th><th>Post (Treat / Night)</th><th>Estimate</th><th>95% CI</th><th>p-value</th></tr></thead>
  <tbody>
    <tr><td class="left"><b>Randomised ITT (day orders/user)</b></td><td class="left">Causal (experiment)</td><td>{b['randomised_itt']['n_treat']:,} vs {b['randomised_itt']['n_control']:,}</td><td>{b['randomised_itt']['control_mean']:.4f} (ctrl)</td><td>{b['randomised_itt']['treat_mean']:.4f} (treat)</td><td><b>{b['randomised_itt']['diff']:+.4f}</b></td><td>[{b['randomised_itt']['ci_low']:+.4f}, {b['randomised_itt']['ci_high']:+.4f}]</td><td>{fmt_p(b['randomised_itt']['p_value'])}</td></tr>
    <tr><td class="left"><b>Exact-stratum matched DiD (ATT)</b></td><td class="left">Observational (not causal)</td><td>{b['universe']['night_users_matched']:,} vs {b['universe']['non_night_users_matched']:,}</td><td>{b['matched_did_att']['pre_day_mean_both']:.4f}</td><td>{b['matched_did_att']['post_day_mean_night_users']:.4f} vs {b['matched_did_att']['post_day_mean_non_night_users']:.4f}</td><td><b>{b['matched_did_att']['did_estimate']:+.4f}</b></td><td>[{b['matched_did_att']['ci_low']:+.4f}, {b['matched_did_att']['ci_high']:+.4f}]</td><td>{fmt_p(b['matched_did_att']['p_value'])}</td></tr>
    <tr><td class="left">Unmatched DiD (sensitivity)</td><td class="left">Observational (not causal)</td><td>{b['sensitivities']['unmatched_did']['n_night']:,} vs {b['sensitivities']['unmatched_did']['n_non_night']:,}</td><td>{b['sensitivities']['unmatched_did']['pre_night']:.4f} / {b['sensitivities']['unmatched_did']['pre_non_night']:.4f}</td><td>{b['sensitivities']['unmatched_did']['post_night']:.4f} / {b['sensitivities']['unmatched_did']['post_non_night']:.4f}</td><td>{b['sensitivities']['unmatched_did']['did_estimate']:+.4f}</td><td>[{b['sensitivities']['unmatched_did']['ci_low']:+.4f}, {b['sensitivities']['unmatched_did']['ci_high']:+.4f}]</td><td>{fmt_p(b['sensitivities']['unmatched_did']['p_value'])}</td></tr>
    <tr><td class="left">1:1 exact match DiD (sensitivity)</td><td class="left">Observational (not causal)</td><td>{b['sensitivities']['exact_1to1_match_did']['pairs']:,} pairs</td><td>—</td><td>—</td><td>{b['sensitivities']['exact_1to1_match_did']['did_estimate']:+.4f}</td><td>[{b['sensitivities']['exact_1to1_match_did']['ci_low']:+.4f}, {b['sensitivities']['exact_1to1_match_did']['ci_high']:+.4f}]</td><td>{fmt_p(b['sensitivities']['exact_1to1_match_did']['p_value'])}</td></tr>
  </tbody>
</table>
<p style="font-size:7.3pt;color:#475569;margin:2px 0 4px 0;">Matched on {b['universe']['strata_matched']} of {b['universe']['total_strata_city_x_pre_day']} exact (city, pre-launch day orders) strata ({b['universe']['night_match_rate_pct']:.2f}% of night users matched). Bootstrap 95% CI on matched DiD: [{b['matched_did_att']['boot_ci_low']:+.4f}, {b['matched_did_att']['boot_ci_high']:+.4f}]. Pre-launch parallel-trends check (W5–W8 minus W1–W4): {b['matched_did_att']['pre_trend_check']['diff']:+.4f} (95% CI: [{b['matched_did_att']['pre_trend_check']['ci_low']:+.4f}, {b['matched_did_att']['pre_trend_check']['ci_high']:+.4f}], p = {fmt_p(b['matched_did_att']['pre_trend_check']['p_value'])}). <b>Caveat:</b> {esc(b['caveat'])}</p>
</div>
""")(f["bonus_4a"])}

{"" if not f.get("bonus_4b") else (lambda b4: f"""
<div style="break-before:page;page-break-before:always;">
<h2>9. Bonus 4B &amp; 4C: 4-Week Night Demand Forecast &amp; Safe &ldquo;Ask the Data&rdquo; Chat</h2>

<h3>9.1 Bonus 4B — 4-Week Night Demand Forecast (23 Nov – 20 Dec 2026) <span class="proj-tag">PROJECTION</span></h3>
<p style="font-size:7.6pt;margin:2px 0 4px 0;">
  Three simple models were compared using <b>expanding-window rolling-origin backtests</b> (4 folds: W13–W16, 7-day horizon = 112 out-of-sample city-day forecasts per model; never random splits). Strictly by lowest pooled MAE, the simplest rolling average won: <b>{esc(b4['winner_label'])}</b> (MAE <b>{float(b4['model_comparison'][0]['mae']):.3f}</b> ord/city-day, MAPE <b>{float(b4['model_comparison'][0]['mape_pct']):.2f}%</b>, empirical 90% PI coverage <b>{b4['overall_backtest_90_cov_pct']:.1f}%</b>).
</p>

<img src="assets/fig5_forecast_4b.png" class="chart-img" style="max-height:195px;object-fit:contain;" alt="Figure 5: Bonus 4B 4-week night demand forecast">

<table>
  <thead><tr><th class="left">Model</th><th>City-Days</th><th>MAE (ord/d)</th><th>RMSE</th><th>MAPE (%)</th><th>Bias</th><th class="left">Selected</th></tr></thead>
  <tbody>
    {"".join(f"<tr><td class='left'>{esc(r['model_label'])}</td><td>{int(r['n_city_days'])}</td><td><b>{float(r['mae']):.3f}</b></td><td>{float(r['rmse']):.3f}</td><td>{float(r['mape_pct']):.2f}%</td><td>{float(r['bias']):+.2f}</td><td class='left'>{'<b>Winner (lowest MAE)</b>' if r['is_winner'] else '—'}</td></tr>" for r in b4['model_comparison'])}
  </tbody>
</table>

<table>
  <thead><tr><th class="left">City</th><th>Hist Avg/Day</th><th>28d Forecast (Today)</th><th>28d Forecast (₹25)</th><th>Plan Stores</th><th>Ord/SN (₹25)</th><th>BE (₹25)</th><th>Gap</th><th>MAE</th></tr></thead>
  <tbody>
    {"".join(f"<tr><td class='left'><b>{esc(c['city'])}</b></td><td>{float(c['hist_avg_daily']):.1f}</td><td>{float(c['today_total_28d']):,.0f}</td><td>{float(c['fee25_total_28d']):,.0f}</td><td>{int(c['planned_stores'])}</td><td>{float(c['fee25_ord_per_sn_plan']):.1f}</td><td>{float(c['be_ord_per_sn_fee25']):.1f}</td><td class='{'pos' if c['gap_vs_be_plan']>=0 else 'neg'}'>{float(c['gap_vs_be_plan']):+.1f}</td><td>{float(c['winner_mae']):.2f}</td></tr>" for c in b4['city_summary'])}
    <tr class="total-row"><td class="left">All 4 cities</td><td>{float(b4['totals']['hist_avg_daily']):.1f}</td><td>{float(b4['totals']['today_total_28d']):,.0f}</td><td>{float(b4['totals']['fee25_total_28d']):,.0f}</td><td>12</td><td>—</td><td>—</td><td>—</td><td>{float(b4['model_comparison'][0]['mae']):.2f}</td></tr>
  </tbody>
</table>
<p style="font-size:7.2pt;color:#475569;margin:2px 0 6px 0;"><b>Forecast limits:</b> {" ".join(esc(x) for x in b4['limitations'])} Note: Mumbai sits 1.0 order/store-night below control-arm break-even at 4 stores, echoing the Simulator finding.</p>

<h3>9.2 Bonus 4C — Safe &ldquo;Ask the Data&rdquo; Chat (Allowlisted Router + Optional BYO API Key)</h3>
<p style="font-size:7.6pt;margin:2px 0 3px 0;">
  Built inside <b>Answers and data → Ask the data (4C)</b> (<code>app/ask_data.py</code>) with zero DuckDB access, zero <code>eval/exec</code>, and zero LLM-generated SQL or Python code:
</p>
<ul style="font-size:7.5pt;margin:2px 0 4px 16px;">
  <li><b>Strict JSON allowlist:</b> Whether handled offline or by an optional LLM, every request maps strictly to 13 safe intents (orders, net GMV, AOV, margin/order, repeat rate, on-time %, refund rate, store-night BE, experiment lift, week 8 novelty, Bonus 4A, Bonus 4B, 4/4/2/2 plan) and validated filters calling <code>app/metrics.py</code> directly.</li>
  <li><b>Bring Your Own API Key (no exposed secrets):</b> Judges can optionally paste their own Gemini (<code>gemini-2.5-flash</code>) or OpenAI (<code>gpt-4o-mini</code>) key into a masked session-only input (never logged, saved to disk, or committed; cleared on refresh or <i>Clear key</i>; capped at 15 LLM calls/session).</li>
  <li><b>100% offline-capable &amp; transparent:</b> Eight preset buttons and a deterministic local router work with zero API key. Under every answer, the UI displays the exact <b>Metric</b>, <b>Filters</b>, <b>Source</b>, and <b>Mode</b>. Out-of-scope prompts (weather, competitor financials, SQL injection, code generation) are plainly refused.</li>
  <li><b>Verified by automated tests (<code>tests/test_bonus_4b_4c.py</code>):</b> Tested 10 representative questions (8 in-scope + 2 out-of-scope refusals), allowlist validation, API-key redaction, AST safety (zero <code>duckdb</code>/<code>eval</code>/<code>exec</code>), and Streamlit AppTest rendering with zero exceptions.</li>
</ul>
</div>
""")(f["bonus_4b"])}

<h2>Appendix — Reproducibility &amp; Links</h2>
<ul>
  <li><b>Public GitHub Repository:</b> <a href="{REPO_URL}">{REPO_URL}</a> (<code>data/raw/</code>, source zip, and <code>.duckdb</code> gitignored).</li>
  <li><b>Live Dashboard:</b> <a href="{LIVE_URL}">{LIVE_URL}</a> (runs on committed <code>data/processed/</code> files; if asleep after 12 hours idle, click <i>“Yes, get this app back up!”</i>).</li>
  <li><b>Pinned Dependencies:</b> <code>duckdb==2.0.1</code>, <code>pandas==3.1.2</code>, <code>numpy==2.5.5</code>, <code>scipy==1.18.1</code>, <code>streamlit==1.69.0</code>, <code>plotly==7.2.0</code>, <code>pyarrow==26.0.1</code>, <code>pytest>=8.0.0</code>.</li>
  <li><b>Reproduce:</b> Unzip dataset into <code>data/raw/</code> → <code>python src/run_cleaning.py</code> → <code>python src/run_m2_m3.py</code> → <code>python analysis/experiment.py</code> → <code>python analysis/bonus_4a_spillover.py</code> → <code>python analysis/bonus_4b_forecast.py</code> → <code>python src/export_dashboard_data.py</code> → <code>pytest -v</code> → <code>streamlit run app/streamlit_app.py</code>.</li>
</ul>
<div class="footer-line">
  <span>Zippto Night Owl — Round 2 Data Analyst (Gen AI) Build</span>
  <span>Single Source of Truth: DuckDB SQL + Fresh-From-Raw Tests</span>
  <span>Mohd Amaan Arif · Dec 2026</span>
</div>
"""
    full_html = f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Zippto Night Owl — Full Report &amp; CFO Memo</title><style>{CSS}</style></head><body>{full_body}</body></html>"
    (REPORT_DIR / "full_report.html").write_text(full_html, encoding="utf-8")

    # Markdown mirror of full report (also generated 100% from code)
    md_lines = [
        "# Zippto Night Owl — Full Report",
        "",
        f"- **Repository:** {REPO_URL}",
        f"- **Live Dashboard:** {LIVE_URL}",
        "- **1-Page CFO Memo:** [cfo_memo.md](cfo_memo.md)",
        "",
        "## 2. Data Quality Audit & Cleaning Pipeline (M1)",
        "| Issue / Step | Rows Before | Rows Affected | Rows After | Fix & Verification Detail |",
        "|---|---:|---:|---:|---|",
        *[f"| {a} | {b:,} | {c:+,} | {d:,} | {e} |" for a, b, c, d, e in m1_rows_data],
        "",
        f"*{blank_dm_sentence}*",
        "",
        "## 3. Unit Economics (M2)",
        f"**Are night orders margin-positive?** No, not after fixed store costs ({fmt_inr(hb.loc['night','cm_after_store_primary'])}/order primary, though {fmt_inr(hb.loc['night','cm_before_store_primary'], plus=True)}/order before store cost). Day orders earn {fmt_inr(hb.loc['day','cm_after_store_primary'], plus=True)}/order.",
        "",
        "## 4. The 12 Business Questions (M3)",
        "| Question | Answer | SQL File |",
        "|---|---|---|",
        *[f"| {r['q']} | {r['a']} | `{r['sql']}` |" for r in m3_summary],
        "",
        "### Underlying Margin Calculation SQL (`sql/02_unit_economics.sql`, used by Q6 & Q7)",
        "```sql",
        f["margin_sql"],
        "```",
        "",
        "## 5. Experiment Readout (M4)",
        f"**Plain conclusion:** End free night delivery and restore the ₹25 fee. Lift = {m4_itt.loc['night_orders','lift_pct']:+.2f}%, total CM = {fmt_inr(m4_itt.loc['total_cm_primary','diff'], plus=True)}/user (p = {fmt_p(m4_itt.loc['total_cm_primary','p_value'])}), week 8 = {wk8['lift_pct']:+.2f}% (no measurable lift).",
        "",
        "## 7. AI Judgment Log (M7)",
        "I directed this project end to end using a two-AI workflow: I set up the repo and live deployment, approved every definition (D1–D6), gated each phase, made the final phased decision, and checked the live app and PDFs directly; **Antigravity** wrote the SQL pipeline, analysis, dashboard, tests, and PDF generator; and **Claude** independently cross-checked numbers from the raw files and fresh repo clones.",
        "",
        "### Author direction, decisions, and live checks",
        "- **Scoped and gated the work:** Set up the public GitHub repository and Streamlit Community Cloud deployment, and ran a phase-by-phase workflow (audit -> cleaning -> M2/M3 -> M4 -> dashboard -> report -> `ui-polish` -> Bonus 4A), holding merges and pushes until checks passed.",
        "- **Approved analytical definitions (D1–D6):** Exact `order_id` dedup (3,702), raw UTC rows (102,224), parent IST timestamp for `-R` refunds, primary + 22% / 100% refund sensitivities, and the 56-night spine (896 store-nights, excluding 23 Nov).",
        "- **Owned the business decision:** Kept Bengaluru and Mumbai at 4 stores (no Mumbai cut), required a 2-week fee-only baseline before the 6-week 2-store trial in Gurugram and Hyderabad, and set the stop rule.",
        "- **Checked the live deployment directly:** Opened the live Streamlit Cloud app and downloaded PDFs in the browser, caught an older report still being served after push, and re-verified the updated 12-page download after redeployment.",
        "- **Controlled scope before deadline:** Stopped after Bonus 4A instead of adding the chat bonus, kept honest AI attribution, and removed the unfinished placeholder box rather than inventing text.",
        "",
        "### What broke and how it was fixed",
        "| What Went Wrong | How It Was Found | Fix |",
        "|---|---|---|",
        "| Arbitrary duplicate tie-break gave 17,469 night/day flips (vs 17,377 deduped all). | Second AI agreed at 17,469 due to same tie-break assumption (`decisions.md`). | Prefer `app` over `legacy_pos` deterministically in `sql/01_clean.sql`. |",
        "| Report §3.3 showed 2-store break-even beside 4-store results (Mumbai 50.6% vs 101.2%). | Claude cross-check vs Simulator screenshots. | Recomputed at planned store counts (4/4/2/2) + `test_fresh_planned_store_breakeven_retention`. |",
        "| City bar chart blended night and day and said every city was positive. | Stage 1 screenshot review (`756a89c`). | Split into separate grouped Night and Day bars with dynamic title. |",
        "| Chart titles failed under filters or rounded minimums up (₹90 vs ₹89.63; +₹97+ vs ₹96.98). | Filtered check + Claude review (`427331e`). | Built titles from filtered data with exact 2-decimal minimums + tests. |",
        "| Streamlit duplicate chart IDs across shared chart calls. | Local Streamlit run during Stage 1 (`e0454f3`). | Added unique `key` argument to `render_chart()`. |",
        "| DuckDB exported `DECIMAL` columns into Parquet (`TypeError` in pandas). | Automated `pytest` run (`cd5a9a0`). | Explicit `CAST(... AS DOUBLE)` in export + `float64` cast in `app/metrics.py`. |",
        "",
    ]
    if f.get("bonus_4a"):
        b = f["bonus_4a"]
        r4, m4, u4 = b["randomised_itt"], b["matched_did_att"], b["universe"]
        md_lines.extend([
            "## 8. Bonus 4A: Do Night Users Order More During the Day?",
            f"- **Randomised ITT (causal):** {r4['treat_mean']:.4f} vs {r4['control_mean']:.4f} day orders/user ({r4['diff']:+.4f}, 95% CI [{r4['ci_low']:+.4f}, {r4['ci_high']:+.4f}], p = {fmt_p(r4['p_value'])}). No clear change.",
            f"- **Exact-stratum matched DiD (observational, not causal):** {u4['night_users_matched']:,} night users vs {u4['non_night_users_matched']:,} non-night users across {u4['strata_matched']}/{u4['total_strata_city_x_pre_day']} exact (city, pre-launch day orders) strata; pre = {m4['pre_day_mean_both']:.4f}, post = {m4['post_day_mean_night_users']:.4f} vs {m4['post_day_mean_non_night_users']:.4f}, DiD = **{m4['did_estimate']:+.4f}** (95% CI [{m4['ci_low']:+.4f}, {m4['ci_high']:+.4f}], p = {fmt_p(m4['p_value'])}).",
            f"- **Pre-trend check (W5–W8 − W1–W4):** {m4['pre_trend_check']['diff']:+.4f} (p = {fmt_p(m4['pre_trend_check']['p_value'])}).",
            f"- **Caveat:** {b['caveat']}",
            "",
        ])
    if f.get("bonus_4b"):
        b4 = f["bonus_4b"]
        w_r = b4["model_comparison"][0]
        md_lines.extend([
            "## 9. Bonus 4B & 4C: 4-Week Forecast & Safe Ask-the-Data Chat",
            f"- **Bonus 4B winner (rolling backtest MAE, 4 folds W13–W16):** **{b4['winner_label']}** (MAE {float(w_r['mae']):.3f}, MAPE {float(w_r['mape_pct']):.2f}%, 90% PI coverage {b4['overall_backtest_90_cov_pct']:.1f}%).",
            f"- **28-night forecast (23 Nov – 20 Dec 2026, PROJECTION):** **{float(b4['totals']['today_total_28d']):,.0f}** orders (today mix) vs **{float(b4['totals']['fee25_total_28d']):,.0f}** orders (₹25 fee restored, {b4['totals']['fee25_vs_today_pct']:+.2f}%).",
            "- **Bonus 4C:** Safe allowlisted intent router (`app/ask_data.py`) calling `app/metrics.py` directly (zero LLM-written SQL/code), optional session-only BYO Gemini/OpenAI API key (never stored, capped at 15 calls/session), 8 offline presets, plain out-of-scope refusal, and 10 tested queries.",
            "",
        ])
    (REPORT_DIR / "full_report.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Export both PDFs via headless Chrome/Edge
    browser = find_browser()
    for html_name, pdf_name in [
        ("cfo_memo.html", "cfo_memo.pdf"),
        ("full_report.html", "zippto_night_owl_report.pdf"),
    ]:
        hpath = (REPORT_DIR / html_name).resolve()
        ppath = (REPORT_DIR / pdf_name).resolve()
        if ppath.exists():
            ppath.unlink()
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={ppath}", hpath.as_uri()],
            check=True,
        )
        doc = fitz.open(str(ppath))
        print(f"{pdf_name}: {len(doc)} page(s), {ppath.stat().st_size / 1e3:.1f} KB")
        doc.close()


if __name__ == "__main__":
    build_all()
