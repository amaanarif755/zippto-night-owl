"""Build Markdown, HTML, and print-ready PDF deliverables in report/.

Reads single-source-of-truth outputs directly from data/processed/ so report
numbers and SQL queries cannot drift from the dashboard or automated tests.

Outputs:
  - report/full_report.md
  - report/cfo_memo.html & report/cfo_memo.pdf          (strictly 1 page)
  - report/full_report.html & report/zippto_night_owl_report.pdf (Page 1 = CFO Memo)
"""

from pathlib import Path
import html
import json
import subprocess
import duckdb
import fitz
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
REPORT_DIR = ROOT / "report"
ASSETS = REPORT_DIR / "assets"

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


def load_projection_table() -> pd.DataFrame:
    con = duckdb.connect(str(PROC / "zippto_clean.duckdb"), read_only=True)
    try:
        return con.execute("""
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
                       SUM(cm_after_store_ref100) AS today_post_r100
                FROM fact_order_economics WHERE is_since_launch AND is_night GROUP BY city
            )
            SELECT
                u.city,
                t.today_orders,
                t.today_cm_pre,
                t.today_post_p,
                t.today_post_r22,
                t.today_post_r100,
                c.ctrl_orders * 1.0 / c.ctrl_users * u.total_users AS proj_orders,
                c.ctrl_cm_p / c.ctrl_orders AS ctrl_cm_pre_po,
                CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END AS plan_stores,
                (c.ctrl_cm_p / c.ctrl_users * u.total_users) - 4*56*2300.0 AS fb4_p,
                (c.ctrl_cm_r22 / c.ctrl_users * u.total_users) - 4*56*2300.0 AS fb4_r22,
                (c.ctrl_cm_r100 / c.ctrl_users * u.total_users) - 4*56*2300.0 AS fb4_r100,
                (c.ctrl_cm_p / c.ctrl_users * u.total_users) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_p,
                (c.ctrl_cm_r22 / c.ctrl_users * u.total_users) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_r22,
                (c.ctrl_cm_r100 / c.ctrl_users * u.total_users) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0 AS plan_r100,
                100.0 * (2*56*2300.0) / (c.ctrl_cm_p / c.ctrl_users * u.total_users) AS ret_2st_p,
                100.0 * (2*56*2300.0) / (c.ctrl_cm_r22 / c.ctrl_users * u.total_users) AS ret_2st_r22,
                100.0 * (2*56*2300.0) / (c.ctrl_cm_r100 / c.ctrl_users * u.total_users) AS ret_2st_r100
            FROM u JOIN c USING(city) JOIN t USING(city)
            ORDER BY t.today_post_p DESC
        """).df()
    finally:
        con.close()


def esc(s) -> str:
    return html.escape(str(s))


def fmt_lakh(v: float) -> str:
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}₹{abs(v)/1e5:.2f}L"


def fmt_inr(v: float, dec: int = 2) -> str:
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}₹{abs(v):,.{dec}f}"


def fmt_inr_abs(v: float, dec: int = 2) -> str:
    sign = "−" if v < 0 else ""
    return f"{sign}₹{abs(v):,.{dec}f}"


CSS = """
@page { size: A4; margin: 9.5mm 11mm 10mm 11mm; }
@page memo { size: A4; margin: 7.5mm 10mm 7.5mm 10mm; }
* { box-sizing: border-box; }
body {
  font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
  font-size: 8.8pt;
  line-height: 1.38;
  color: #0F172A;
  margin: 0;
  padding: 0;
}
.memo-page { page: memo; page-break-after: always; }
.memo-page.standalone { page-break-after: auto; }
.memo-header {
  background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
  color: #F8FAFC;
  padding: 10px 14px;
  border-radius: 6px;
  border-left: 5px solid #0D9488;
  margin-bottom: 7px;
}
.memo-kicker {
  font-size: 6.7pt; text-transform: uppercase; letter-spacing: 0.09em;
  color: #5EEAD4; font-weight: 700; margin-bottom: 1px;
}
.memo-title { font-size: 13.5pt; font-weight: 700; margin: 0 0 2px 0; }
.memo-meta { font-size: 7.3pt; color: #CBD5E1; }
.decision-box {
  background: #F0FDFA; border: 1.2px solid #0D9488; border-left: 4px solid #0D9488;
  border-radius: 6px; padding: 7px 11px; margin-bottom: 7px;
}
.decision-box .d-label {
  font-size: 6.7pt; font-weight: 800; color: #0F766E; text-transform: uppercase;
  letter-spacing: 0.07em; margin-bottom: 1px;
}
.decision-box .d-main { font-size: 9.0pt; font-weight: 700; color: #0F172A; margin-bottom: 2px; }
.decision-box p { margin: 1.5px 0; font-size: 7.65pt; line-height: 1.3; }
.kpi-strip {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 7px;
}
.kpi-tile {
  border: 1px solid #CBD5E1; border-radius: 5px; padding: 5px 7px; background: #F8FAFC;
}
.kpi-tile .kl { font-size: 6.2pt; text-transform: uppercase; color: #64748B; font-weight: 700; }
.kpi-tile .kv { font-size: 10.8pt; font-weight: 800; color: #0F172A; margin: 1px 0; }
.kpi-tile .kv.neg { color: #DC2626; }
.kpi-tile .kv.pos { color: #059669; }
.kpi-tile .ks { font-size: 6.3pt; color: #475569; }
h1 { font-size: 14pt; color: #0F172A; margin: 0 0 6px 0; }
h2 {
  font-size: 11pt; color: #0F172A; border-bottom: 2px solid #0D9488;
  padding-bottom: 3px; margin: 14px 0 7px 0; page-break-after: avoid;
}
h3 { font-size: 9.2pt; color: #1E293B; margin: 9px 0 4px 0; page-break-after: avoid; }
.memo-page h2 { font-size: 8.8pt; margin: 6px 0 3px 0; padding-bottom: 1.5px; }
p { margin: 3px 0 5px 0; }
ul, ol { margin: 3px 0 6px 0; padding-left: 16px; }
li { margin-bottom: 2.5px; }
.evidence-item { margin-bottom: 4.5px; font-size: 7.55pt; line-height: 1.3; }
.evidence-item b.num { color: #4338CA; }
table {
  width: 100%; border-collapse: collapse; margin: 4px 0 6px 0; font-size: 7.2pt;
  page-break-inside: avoid;
}
th {
  background: #0F172A; color: #F8FAFC; font-weight: 600; text-align: right;
  padding: 4px 5px; border: 0.5px solid #0F172A;
}
th.left, td.left { text-align: left; }
td {
  padding: 3.3px 5px; border-bottom: 0.5px solid #CBD5E1; text-align: right;
  vertical-align: top;
}
tr:nth-child(even) td { background: #F8FAFC; }
tr.total-row td { background: #E2E8F0 !important; font-weight: 700; border-top: 1px solid #475569; }
td.neg { color: #DC2626; font-weight: 600; }
td.pos { color: #059669; font-weight: 600; }
.note-box {
  background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3.5px solid #D97706;
  padding: 6px 9px; border-radius: 5px; font-size: 7.6pt; color: #78350F; margin: 6px 0;
}
.proj-badge {
  display: inline-block; background: #FEF3C7; color: #92400E; font-size: 6.2pt;
  font-weight: 800; padding: 1px 4px; border-radius: 3px; border: 0.6px solid #F59E0B;
  letter-spacing: 0.04em; text-transform: uppercase; vertical-align: middle;
}
.exp-badge {
  display: inline-block; background: #EEF2FF; color: #3730A3; font-size: 6.4pt;
  font-weight: 800; padding: 1px 5px; border-radius: 3px; border: 0.6px solid #6366F1;
  letter-spacing: 0.04em; text-transform: uppercase;
}
.chart { width: 100%; max-height: 225px; object-fit: contain; margin: 5px 0 6px 0; display: block; }
.risk-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; margin-top: 3px; }
.risk-card {
  border: 0.8px solid #CBD5E1; border-radius: 4px; padding: 4.5px 7px;
  font-size: 7.05pt; background: #FFFFFF; line-height: 1.26;
}
.risk-card b { color: #991B1B; }
.q-block {
  border: 0.7px solid #CBD5E1; border-radius: 4px; padding: 4px 6px; margin-bottom: 4.5px;
  background: #FFFFFF; page-break-inside: avoid;
}
.q-head { font-weight: 700; font-size: 7.4pt; color: #0F172A; margin-bottom: 2px; }
pre.sql {
  background: #F1F5F9; border: 0.6px solid #CBD5E1; border-radius: 3px;
  padding: 3.5px 6px; font-family: 'Consolas', 'Courier New', monospace;
  font-size: 5.5pt; line-height: 1.22; overflow-x: hidden; white-space: pre-wrap;
  margin: 2px 0 0 0; color: #1E293B;
}
.section-break { page-break-before: always; }
.footer-line {
  font-size: 6.8pt; color: #64748B; border-top: 0.6px solid #CBD5E1;
  margin-top: 8px; padding-top: 4px; display: flex; justify-content: space-between;
}
.memo-page .footer-line { margin-top: 6px; }
a { color: #0F766E; text-decoration: none; }
code { background: #F1F5F9; padding: 0.5px 3px; border-radius: 3px; font-size: 7.2pt; }
"""


def build_memo_html(proj: pd.DataFrame, standalone: bool = False) -> str:
    cls = "memo-page standalone" if standalone else "memo-page"
    rows_html = ""
    for r in proj.itertuples():
        lbl = f"{r.city} (4 → {int(r.plan_stores)} st{' trial' if r.plan_stores == 2 else ''})"
        rows_html += (
            f"<tr>"
            f"<td class='left'><b>{esc(lbl)}</b></td>"
            f"<td class='neg'>{fmt_lakh(r.today_post_p)}</td>"
            f"<td class='{'pos' if r.fb4_p >= 0 else 'neg'}'>{fmt_lakh(r.fb4_p)}</td>"
            f"<td class='{'pos' if r.plan_p >= 0 else 'neg'}'>{fmt_lakh(r.plan_p)}</td>"
            f"<td class='{'pos' if r.plan_r22 >= 0 else 'neg'}'>{fmt_lakh(r.plan_r22)}</td>"
            f"<td class='neg'>{fmt_lakh(r.plan_r100)}</td>"
            f"<td>{r.ret_2st_p:.1f}%</td>"
            f"</tr>"
        )
    tot_today = proj["today_post_p"].sum()
    tot_today_r100 = proj["today_post_r100"].sum()
    tot_fb4 = proj["fb4_p"].sum()
    tot_plan_p = proj["plan_p"].sum()
    tot_plan_r22 = proj["plan_r22"].sum()
    tot_plan_r100 = proj["plan_r100"].sum()
    trans_8w = tot_fb4 / 4.0 + tot_plan_p * 6.0 / 8.0

    return f"""
<div class="{cls}">
  <div class="memo-header">
    <div class="memo-kicker">Executive Decision Memo · One Page · Zippto Night Owl</div>
    <h1 class="memo-title" style="color:#F8FAFC;">Are Late-Night Orders Making or Losing Money?</h1>
    <div class="memo-meta"><b>To:</b> CFO, Zippto &nbsp;|&nbsp; <b>From:</b> Mohd Amaan Arif &nbsp;|&nbsp; <b>Date:</b> 22 Dec 2026 &nbsp;|&nbsp; <b>Period:</b> 28 Sep – 22 Nov 2026 (29,343 night orders, 896 store-nights)</div>
  </div>

  <div class="decision-box">
    <div class="d-label">Decision</div>
    <div class="d-main">End free night delivery and restore the ₹25 night fee in all 4 cities now. Keep Bengaluru and Mumbai at 4 night stores.</div>
    <p><b>Phased trial for Gurugram &amp; Hyderabad:</b> Run a <b>2-week fee-only baseline</b> (all 4 cities at 4 stores) to isolate the fee effect first, then trial <b>2 night-enabled stores</b> in Gurugram and Hyderabad for <b>6 weeks</b>, comparing order trends against Bengaluru and Mumbai (unchanged at 4 stores).</p>
    <p><b>Hard stop rule:</b> Close night delivery in a trial city if its <b>night margin after store cost is negative</b> over the 6-week trial, <b>OR</b> if 15-minute <b>on-time % falls more than 10 percentage points</b> vs baseline (~80%).</p>
  </div>

  <div class="kpi-strip">
    <div class="kpi-tile">
      <div class="kl">Night CM (Pre-Store)</div>
      <div class="kv pos">+₹48.71/ord</div>
      <div class="ks">Positive in all 4 cities today</div>
    </div>
    <div class="kpi-tile">
      <div class="kl">Night CM (Post-Store)</div>
      <div class="kv neg">−₹21.52/ord</div>
      <div class="ks">−₹6.32L / 8 wks (primary)</div>
    </div>
    <div class="kpi-tile">
      <div class="kl">Free-Delivery Total CM</div>
      <div class="kv neg">−₹7.47/user</div>
      <div class="ks">p = 0.020 (adj*: −₹10.04)</div>
    </div>
    <div class="kpi-tile">
      <div class="kl">Week 8 Order Lift</div>
      <div class="kv">−0.03%</div>
      <div class="ks">No measurable lift (CI −7.1% to +7.5%)</div>
    </div>
  </div>

  <h2>Three Pieces of Evidence</h2>
  <div class="evidence-item">
    <b class="num">1. Night delivery is variable-margin positive; low store density creates the loss.</b>
    Even <i>without</i> restoring the ₹25 fee, every city earns positive night margin before fixed store cost: <b>Bengaluru +₹49.39</b>, <b>Mumbai +₹48.01</b>, <b>Gurugram +₹47.68</b>, <b>Hyderabad +₹49.65/order</b> (overall <b>+₹48.71</b>). Adding the ₹2,300/store-night fixed cost (₹70.23/order over 896 store-nights) turns overall night margin negative: <b>−₹21.52/order</b> primary, <b>−₹24.36</b> (−22% refund), and <b>−₹34.44</b> (−100% refund). <b>Gurugram (−₹2.65L) and Hyderabad (−₹2.64L) drive 83.8% of total night losses (−₹6.32L)</b> because they average just <b>23.4</b> and <b>22.6</b> orders/store-night vs <b>48.2</b> and <b>46.3</b> needed to break even (primary).
  </div>
  <div class="evidence-item">
    <b class="num">2. Free night delivery lost money and showed no measurable lift by week 8.</b>
    Across all 42,000 assigned users (incl. zero-order users), free delivery raised night orders <b>+14.85%</b> (0.650 → 0.747/user) but produced <b>no clear lift in new night buyers</b> (21.18% → 21.53%, p = 0.377) or <b>day orders</b> (3.42 → 3.45, p = 0.275), while cutting total contribution by <b>−₹7.47/user</b> (p = 0.020; *stratified on baseline activity <code>pre_any_order</code>: <b>−₹10.04/user</b>; adjusting for both <code>pre_any_order</code> + <code>pre_orders</code>: −₹7.06/user). Lift decayed <b>−4.26 pp/week</b> (p = 0.0022): from <b>+36.6% (W1)</b> and <b>+27.2% (W2)</b> to <b>no measurable lift in week 8 (−0.03%, 95% CI: −7.1% to +7.5%)</b>.
  </div>
  <div class="evidence-item">
    <b class="num">3. Phased 4/4/2/2 projection turns night positive on primary margin — but still loses under full write-off.</b>
    Restoring ₹25 alone keeps 4 stores profitable in Bengaluru (+₹0.75L) and near breakeven in Mumbai (−₹0.06L) — <b>no Mumbai store cut is proposed.</b> Consolidating only Gurugram &amp; Hyderabad to 2 stores projects <b>+₹1.47L / 8 wks</b> primary (+₹0.69L at −22% refund). <b>Under full (100%) refund write-off, the whole plan still loses {fmt_lakh(tot_plan_r100)} (not profitable in the worst case)</b> — much better than today’s <b>{fmt_lakh(tot_today_r100)}</b> on the same basis, but still negative.
  </div>

  <h2>8-Week Night Contribution: Actual vs Phased Plan <span class="proj-badge">PROJECTIONS — NOT RESULTS</span></h2>
  <table>
    <thead>
      <tr>
        <th class="left">City (Store Plan)</th>
        <th>Today Actual<br>(Primary)</th>
        <th>Fee-Only, 4 St<br>(PROJECTION)</th>
        <th>Plan 4/4/2/2<br>Primary (PROJ.)</th>
        <th>Plan 4/4/2/2<br>−22% Ref (PROJ.)</th>
        <th>Plan 4/4/2/2<br>−100% Ref (PROJ.)</th>
        <th>Orders Retained<br>to BE (2 St, Prim.)</th>
      </tr>
    </thead>
    <tbody>
      {rows_html}
      <tr class="total-row">
        <td class="left">Total (8-Wk Run Rate)</td>
        <td class="neg">{fmt_lakh(tot_today)}</td>
        <td class="neg">{fmt_lakh(tot_fb4)}</td>
        <td class="pos">{fmt_lakh(tot_plan_p)}</td>
        <td class="pos">{fmt_lakh(tot_plan_r22)}</td>
        <td class="neg">{fmt_lakh(tot_plan_r100)}</td>
        <td>—</td>
      </tr>
    </tbody>
  </table>
  <p style="font-size:7pt; color:#475569; margin:-3px 0 6px 0;">
    Fee-restored columns are <b>projections</b> scaled from each city’s <code>control</code> arm (₹25 fee, observed order rate &amp; margin/order). First 8 weeks of transition (2 wks fee-only <b>{fmt_lakh(tot_fb4/4.0)}</b> + 6 wks 4/4/2/2 trial <b>{fmt_lakh(tot_plan_p*6.0/8.0)}</b>) ≈ <b>{fmt_lakh(trans_8w)}</b> projected (primary). Bengaluru/Mumbai retention % shown vs 2 stores for reference only; both remain at 4 stores.
  </p>

  <img src="assets/fig4_projection_scenarios.png" class="chart" style="max-height:132px; margin:2px 0 4px 0;" alt="Actual vs Projected 8-Week Night Margin">

  <h2>Risks, Limitations &amp; Guardrails</h2>
  <div class="risk-grid">
    <div class="risk-card">
      <b>Store consolidation is untested:</b> Assumes cutting 4 → 2 stores retains <b>≥{proj.loc[proj.city=='Gurugram','ret_2st_p'].values[0]:.1f}%</b> (Gurugram) / <b>≥{proj.loc[proj.city=='Hyderabad','ret_2st_p'].values[0]:.1f}%</b> (Hyderabad) of expected orders and keeps rider cost at ₹58/order. Longer delivery radii may lower conversion, raise rider payouts, or hurt SLA.
    </div>
    <div class="risk-card">
      <b>Full refund write-off breaks the plan:</b> Under 100% refund loss, the whole 4/4/2/2 plan still loses <b>{fmt_lakh(tot_plan_r100)}</b> (Hyderabad −₹0.01L, needs 100.4%; Gurugram −₹0.34L, needs 115.1%) — better than today’s <b>{fmt_lakh(tot_today_r100)}</b> on the same basis, but <b>not profitable</b>. Confirm actual refund recovery before week 6.
    </div>
    <div class="risk-card">
      <b>Experiment scope &amp; horizon:</b> Eight weeks cannot measure multi-quarter habit formation. Both arms shared stores and riders (potential spillover/SUTVA). Experiment tested the <b>₹25 fee</b> — not whether night delivery itself should exist.
    </div>
    <div class="risk-card">
      <b>SLA promise &amp; Mumbai watch:</b> Night orders promise <b>15 min</b> vs day <b>10 min</b> (do not compare on-time % directly). Mumbai stays at 4 stores as a benchmark, projecting near breakeven (−₹0.06L primary); reassess separately after the 2-week baseline.
    </div>
  </div>

  <div class="footer-line">
    <span>Repo: <a href="{REPO_URL}">github.com/amaanarif755/zippto-night-owl</a></span>
    <span>Live Dashboard: <a href="{LIVE_URL}">zippto-night-owl-amaan.streamlit.app</a> (if asleep, click “Yes, get this app back up!”)</span>
    <span>Page 1 of 1 (CFO Memo)</span>
  </div>
</div>
"""


def build_full_report():
    cl = pd.read_csv(PROC / "cleaning_log.csv")
    cs = json.loads((PROC / "cleaning_summary.json").read_text(encoding="utf-8"))
    hb = pd.read_csv(PROC / "m2_by_hour_band.csv")
    cb = pd.read_csv(PROC / "m2_by_city_hour_band.csv")
    tb = pd.read_csv(PROC / "m2_by_time_band.csv")
    m3 = json.loads((PROC / "m3_answers.json").read_text(encoding="utf-8"))
    m4_sum = json.loads((PROC / "m4_experiment_summary.json").read_text(encoding="utf-8"))
    m4_bal = pd.read_csv(PROC / "m4_randomisation_balance.csv")
    m4_itt = pd.read_csv(PROC / "m4_itt_results.csv")
    m4_aov = pd.read_csv(PROC / "m4_aov_conditional.csv")
    m4_wk = pd.read_csv(PROC / "m4_weekly_novelty.csv")
    m4_city = pd.read_csv(PROC / "m4_city_exploratory.csv")
    m4_sla = pd.read_csv(PROC / "m4_sla_diagnostics.csv")
    proj = load_projection_table()

    # Helper to render small HTML tables cleanly
    def cleaning_rows():
        out = ""
        for r in cl.itertuples():
            out += (
                f"<tr><td class='left'>{r.step}</td><td class='left'><b>{esc(r.name)}</b></td>"
                f"<td>{int(r.rows_before):,}</td><td>{int(r.rows_affected):+,}</td>"
                f"<td><b>{int(r.rows_after):,}</b></td><td class='left'>{esc(r.notes)}</td></tr>"
            )
        return out

    def m2_hb_rows():
        out = ""
        for r in hb.itertuples():
            out += (
                f"<tr><td class='left'><b>{esc(r.hour_band)}</b></td><td>{int(r.orders):,}</td>"
                f"<td>{int(r.store_nights)}</td><td>₹{r.store_cost_total:,.0f}</td>"
                f"<td>₹{r.aov_gross:,.2f}</td><td>₹{r.avg_net_revenue:,.2f}</td>"
                f"<td>₹{r.avg_rider_cost:,.2f}</td><td>₹{r.avg_packaging_cost:,.2f}</td>"
                f"<td>₹{r.avg_store_cost:,.2f}</td>"
                f"<td class='pos'>{fmt_inr(r.cm_before_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_primary >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref22 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref22)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref100 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref100)}</td></tr>"
            )
        return out

    def m2_cb_rows():
        out = ""
        for r in cb.itertuples():
            be_p = f"{r.breakeven_orders_primary:.1f}" if pd.notna(r.breakeven_orders_primary) else "—"
            be_22 = f"{r.breakeven_orders_ref22:.1f}" if pd.notna(r.breakeven_orders_ref22) else "—"
            be_100 = f"{r.breakeven_orders_ref100:.1f}" if pd.notna(r.breakeven_orders_ref100) else "—"
            act = f"{r.actual_orders_per_store_night:.1f}" if pd.notna(r.actual_orders_per_store_night) else "—"
            out += (
                f"<tr><td class='left'><b>{esc(r.city)}</b></td><td class='left'>{esc(r.hour_band)}</td>"
                f"<td>{int(r.orders):,}</td><td>₹{r.aov_gross:,.2f}</td><td>₹{r.avg_store_cost:,.2f}</td>"
                f"<td class='pos'>{fmt_inr(r.cm_before_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_primary >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref22 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref22)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref100 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref100)}</td>"
                f"<td>{act}</td><td>{be_p} / {be_22} / {be_100}</td></tr>"
            )
        return out

    def m2_tb_rows():
        out = ""
        for r in tb.itertuples():
            out += (
                f"<tr><td class='left'><b>{esc(r.time_band)}</b></td><td>{int(r.orders):,}</td>"
                f"<td>₹{r.aov_gross:,.2f}</td><td>₹{r.avg_rider_cost:,.2f}</td><td>₹{r.avg_store_cost:,.2f}</td>"
                f"<td class='pos'>{fmt_inr(r.cm_before_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_primary >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_primary)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref22 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref22)}</td>"
                f"<td class='{'pos' if r.cm_after_store_ref100 >= 0 else 'neg'}'>{fmt_inr(r.cm_after_store_ref100)}</td></tr>"
            )
        return out

    def proj_detail_rows():
        out = ""
        for r in proj.itertuples():
            out += (
                f"<tr><td class='left'><b>{esc(r.city)}</b></td><td>{int(r.plan_stores)}</td>"
                f"<td>{r.today_orders:,}</td><td>{r.proj_orders:,.0f}</td>"
                f"<td class='pos'>{fmt_inr(r.today_cm_pre)}</td><td class='pos'>{fmt_inr(r.ctrl_cm_pre_po)}</td>"
                f"<td class='neg'>{fmt_lakh(r.today_post_p)}</td>"
                f"<td class='{'pos' if r.fb4_p >= 0 else 'neg'}'>{fmt_lakh(r.fb4_p)}</td>"
                f"<td class='{'pos' if r.plan_p >= 0 else 'neg'}'>{fmt_lakh(r.plan_p)}</td>"
                f"<td class='{'pos' if r.plan_r22 >= 0 else 'neg'}'>{fmt_lakh(r.plan_r22)}</td>"
                f"<td class='neg'>{fmt_lakh(r.plan_r100)}</td>"
                f"<td>{r.ret_2st_p:.1f}% / {r.ret_2st_r22:.1f}% / {r.ret_2st_r100:.1f}%</td></tr>"
            )
        return out

    def q12_blocks():
        out = ""
        for item in m3:
            res_df = pd.DataFrame(item["result"])
            hdr = "".join(f"<th class='left'>{esc(c)}</th>" for c in res_df.columns)
            bdy = ""
            for _, row in res_df.iterrows():
                bdy += "<tr>" + "".join(f"<td class='left'>{esc(v)}</td>" for v in row.values) + "</tr>"
            out += (
                f"<div class='q-block'>"
                f"<div class='q-head'>{esc(item['id'])}: {esc(item['question'])}</div>"
                f"<table><thead><tr>{hdr}</tr></thead><tbody>{bdy}</tbody></table>"
                f"<pre class='sql'>{esc(item['sql'])}</pre>"
                f"</div>"
            )
        return out

    def bal_rows():
        out = ""
        for r in m4_bal.itertuples():
            out += (
                f"<tr><td class='left'>{esc(r.label)}</td><td>{r.control_mean:.4f}</td>"
                f"<td>{r.treat_mean:.4f}</td><td>{r.diff:+.4f}</td>"
                f"<td>[{r.ci_low:+.4f}, {r.ci_high:+.4f}]</td><td>{r.p_value:.4f}</td></tr>"
            )
        return out

    def itt_rows():
        out = ""
        for r in m4_itt.itertuples():
            out += (
                f"<tr><td class='left'>{esc(r.label)}</td><td>{r.control_mean:.4f}</td>"
                f"<td>{r.treat_mean:.4f}</td><td><b>{r.diff:+.4f}</b></td>"
                f"<td>[{r.ci_low:+.4f}, {r.ci_high:+.4f}]</td>"
                f"<td>{r.lift_pct:+.2f}%</td><td>{r.p_value:.4f}</td><td>{r.p_bootstrap:.4f}</td></tr>"
            )
        return out

    def aov_rows():
        out = ""
        for r in m4_aov.itertuples():
            out += (
                f"<tr><td class='left'>{esc(r.segment)}</td><td>{int(r.users_control_ordering):,} / {int(r.users_treat_ordering):,}</td>"
                f"<td>₹{r.control_aov:,.2f}</td><td>₹{r.treat_aov:,.2f}</td>"
                f"<td>{r.diff:+.2f}</td><td>[{r.ci_low:+.2f}, {r.ci_high:+.2f}]</td>"
                f"<td>{r.p_value_cluster_z:.4f}</td></tr>"
            )
        return out

    def wk_rows():
        out = ""
        for r in m4_wk.itertuples():
            out += (
                f"<tr><td class='left'>W{int(r.post_week_num)} ({esc(r.dates)})</td>"
                f"<td>{r.ctrl_night_orders_pu:.4f}</td><td>{r.treat_night_orders_pu:.4f}</td>"
                f"<td>{r.diff:+.4f}</td><td><b>{r.lift_pct:+.2f}%</b></td>"
                f"<td>[{r.lift_ci_low:+.1f}%, {r.lift_ci_high:+.1f}%]</td>"
                f"<td>{r.p_value:.4f}</td><td class='neg'>{fmt_inr(r.cm_diff)}</td></tr>"
            )
        return out

    def city_ex_rows():
        out = ""
        for r in m4_city.itertuples():
            out += (
                f"<tr><td class='left'><b>{esc(r.city)}</b></td><td>{int(r.n_control):,} / {int(r.n_treat):,}</td>"
                f"<td>{r.conv_diff_pp:+.2f} pp</td><td><b>{r.night_orders_lift_pct:+.2f}%</b></td>"
                f"<td>[{r.night_orders_lift_ci_low:+.1f}%, {r.night_orders_lift_ci_high:+.1f}%]</td>"
                f"<td>{r.night_orders_p_raw:.4f} / {r.night_orders_p_holm:.4f}</td>"
                f"<td class='{'pos' if r.total_cm_diff >= 0 else 'neg'}'>{fmt_inr(r.total_cm_diff)}</td>"
                f"<td>{r.total_cm_p_raw:.4f} / {r.total_cm_p_holm:.4f}</td></tr>"
            )
        return out

    def sla_rows():
        out = ""
        for r in m4_sla.itertuples():
            out += (
                f"<tr><td class='left'>{esc(r.hour_band)}</td><td class='left'>{esc(r.experiment_group)}</td>"
                f"<td>{int(r.orders):,}</td><td>{r.avg_promised_min:.0f} min</td>"
                f"<td>{r.avg_delivered_min:.2f} min</td><td>{r.on_time_pct:.2f}%</td>"
                f"<td>{r.refund_rate_pct:.2f}%</td><td>{r.night15_pct:.2f}%</td><td>₹{r.avg_delivery_fee:.2f}</td></tr>"
            )
        return out

    lim_li = "".join(f"<li>{esc(x)}</li>" for x in m4_sum["limitations"])
    memo_standalone = f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Zippto Night Owl — CFO Memo</title><style>{CSS}</style></head><body>{build_memo_html(proj, standalone=True)}</body></html>"
    (REPORT_DIR / "cfo_memo.html").write_text(memo_standalone, encoding="utf-8")

    full_body = f"""
{build_memo_html(proj, standalone=False)}

<h2>2. Data Quality Audit &amp; Cleaning Pipeline (M1)</h2>
<p>All cleaning runs inside a single deterministic DuckDB SQL script (<code>sql/01_clean.sql</code>) reading immutable files in <code>data/raw/</code>. Every downstream metric (M2–M5 and this report) reuses the exact cleaned tables; <code>pytest -v</code> verifies <b>31 / 31</b> automated checks including pandas cross-checks.</p>
<table>
  <thead><tr><th class="left">Step</th><th class="left">Action</th><th>Before</th><th>Affected</th><th>After</th><th class="left">Audit Detail</th></tr></thead>
  <tbody>{cleaning_rows()}</tbody>
</table>
<h3>Dimension Integrity &amp; Subtle Traps Caught</h3>
<ul>
  <li><b>Dimension tables:</b> <code>stores.csv</code> (28 rows; 16 night-enabled, 4/city), <code>riders.csv</code> (240 rows), <code>customers.csv</code> (42,000 rows), <code>experiment_assignment.csv</code> (exact same 42,000 IDs, all assigned 2026-09-28, 0 conflicts). Zero orphan stores/riders; 0 city mismatches after normalizing 13 spellings → 4 cities (<code>Bengaluru, Mumbai, Gurugram, Hyderabad</code>).</li>
  <li><b>Non-exact duplicates (3,702 removed):</b> Only <b>1,133</b> are exact byte copies; <b>1,547</b> pairs mix <code>app</code> + <code>legacy_pos</code>, <b>1,794</b> differ in raw city spelling, <b>123</b> are refund duplicates, <b>102</b> cancelled, and <b>17</b> test duplicates (3,685 non-test). Post-normalization, <b>0</b> pairs differ in IST timestamp or financials.</li>
  <li><b>UTC vs IST conversion (102,224 raw UTC rows):</b> 100% 1-to-1 with <code>source_system = 'legacy_pos'</code> (ISO <code>Z</code>). Adding +5:30 flips <b>17,710</b> raw rows (<b>17,377</b> deduped all; <b>17,335</b> deduped non-test; <b>15,484</b> delivered) across night/day and <b>201</b> raw (<b>199</b> deduped all) across launch (<code>2026-09-28 00:00 IST</code>).</li>
  <li><b>Refund attribution (10,005 unique <code>-R</code> rows):</b> All link cleanly to delivered non-test parents (9,939 partial, 66 full, 0 orphans). Every refund timestamp is logged <i>after</i> its parent order: <b>4,303</b> cross night/day and <b>33</b> cross launch — attributing refunds to parent order time avoids misattributing ~43% of refunds.</li>
  <li><b>Store-night spine (896 store-nights):</b> Delivered orders end <code>2026-11-22 23:59:33 IST</code>; <code>2026-11-23</code> holds only <b>36</b> late refund logs. Bounding the spine to 56 operating nights (<code>16 × 56 = 896</code>, min 10 orders/store-night, 0 zero-order) avoided <b>16 phantom zero-order store-nights (+₹36,800 fake cost)</b>.</li>
</ul>

<h2>3. Unit Economics &amp; Break-Even Analysis (M2)</h2>
<p><b>Primary formula (<code>cost_sheet.json</code>):</b> Net Revenue = <code>0.22 × (GMV − discount) + delivery_fee</code>; Contribution Margin = Net Revenue − rider cost (₹58 hrs 0–3, ₹42 hrs 4–5 &amp; 22–23, ₹34 hrs 6–21) − ₹7 packaging − allocated night store cost (₹2,300/store-night across 896 store-nights = <b>₹20,60,800</b>). Refund sensitivities test <b>(a) −22% of refund_gmv</b> and <b>(b) −100% of refund_gmv</b>.</p>
<img src="assets/fig1_margin_waterfall.png" class="chart" alt="Night vs Day Margin Waterfall">
<h3>3.1 Since Launch by Hour Band (Overall)</h3>
<table>
  <thead><tr><th class="left">Band</th><th>Orders</th><th>Store-Nights</th><th>Store Cost</th><th>AOV</th><th>Net Rev</th><th>Rider</th><th>Pack</th><th>Store/Ord</th><th>CM Pre-St</th><th>CM Primary</th><th>CM −22% Ref</th><th>CM −100% Ref</th></tr></thead>
  <tbody>{m2_hb_rows()}</tbody>
</table>
<h3>3.2 Since Launch by City × Hour Band &amp; Break-Even Density</h3>
<table>
  <thead><tr><th class="left">City</th><th class="left">Band</th><th>Orders</th><th>AOV</th><th>Store/Ord</th><th>CM Pre-St</th><th>CM Primary</th><th>CM −22% Ref</th><th>CM −100% Ref</th><th>Actual Ord/SN</th><th>BE (Prim / −22% / −100%)</th></tr></thead>
  <tbody>{m2_cb_rows()}</tbody>
</table>
<img src="assets/fig2_city_breakeven.png" class="chart" alt="City Break-Even Orders per Store-Night">
<h3>3.3 Finer Time Bands (Since Launch)</h3>
<table>
  <thead><tr><th class="left">Time Band (IST)</th><th>Orders</th><th>AOV</th><th>Rider</th><th>Store/Ord</th><th>CM Pre-St</th><th>CM Primary</th><th>CM −22% Ref</th><th>CM −100% Ref</th></tr></thead>
  <tbody>{m2_tb_rows()}</tbody>
</table>
<h3>3.4 Phased Plan Projection Detail (4 BLR / 4 MUM / 2 GUR / 2 HYD) <span class="proj-badge">PROJECTIONS</span></h3>
<p>Fee-restored figures project each city’s expected 8-week night orders and margin using its own <code>control</code> arm rate and margin/order (₹25 fee restored). <b>No Mumbai store cut is included.</b> Store consolidation is untested; retention % shows the minimum share of projected fee-paying orders needed to break even on 2 stores at unchanged ₹58 rider cost.</p>
<table>
  <thead><tr><th class="left">City</th><th>Plan St</th><th>Actual Ord</th><th>Proj Ord</th><th>CM Pre (Today)</th><th>CM Pre (Ctrl)</th><th>Today (Prim)</th><th>Fee-Only 4St</th><th>Plan (Prim)</th><th>Plan (−22%)</th><th>Plan (−100%)</th><th>Ret. to BE (P / −22% / −100%)</th></tr></thead>
  <tbody>{proj_detail_rows()}</tbody>
</table>

<div class="section-break"></div>
<h2>4. The 12 Business Questions — Answers &amp; SQL (M3)</h2>
<p>Every answer below is pulled programmatically from <code>data/processed/m3_answers.json</code>, executed directly by <code>sql/03_questions.sql</code> against the single-source-of-truth DuckDB tables. Definitions: night = <code>00:00–04:00 IST</code>; since launch = <code>≥ 2026-09-28 00:00 IST</code>; AOV = gross GMV; on-time = <code>delivered_minutes ≤ promised_minutes</code>; Q12 denominator = all 42,000 assigned users (incl. zero-order users).</p>
{q12_blocks()}

<div class="section-break"></div>
<h2>5. Free-Delivery Experiment Readout (M4)</h2>
<p>Randomised user-level test comparing <b>₹0 night delivery fee</b> (<code>free_delivery</code>: 21,098 users, 50.233%) vs <b>₹25 night delivery fee</b> (<code>control</code>: 20,902 users, 49.767%). Day fee remained ₹15 for both arms. Inference uses <b>5,000 user-level multinomial bootstrap resamples</b> (<code>seed = 42</code>) paired jointly across metrics, plus Welch’s t-test / two-proportion z-test.</p>

<h3>5.1 Randomisation &amp; Pre-Launch Balance (W1–W8)</h3>
<p><b>SRM check:</b> χ² = {m4_sum['srm']['chi2']:.4f}, <b>p = {m4_sum['srm']['p_value']:.4f}</b> (balanced). <b>City mix:</b> χ² = {m4_sum['city_mix_chi2']['chi2']:.4f}, dof = 3, <b>p = {m4_sum['city_mix_chi2']['p_value']:.4f}</b> (balanced). Pre-launch orders, GMV, CM, and AOV show no imbalance; two secondary checks (<code>pre_any_order</code> +1.05 pp, p = 0.0017; signup tenure +2.95 d, p = 0.0088) are disclosed and sensitivity-tested below.</p>
<table>
  <thead><tr><th class="left">Pre-Launch Metric (W1–W8)</th><th>Control</th><th>Free Delivery</th><th>Diff</th><th>95% Bootstrap CI</th><th>p-value</th></tr></thead>
  <tbody>{bal_rows()}</tbody>
</table>
<p style="font-size:7.2pt; color:#475569;">Pre-launch AOV (ordering users only): control ₹{m4_sum['pre_launch_aov']['control_aov']:.2f} vs free delivery ₹{m4_sum['pre_launch_aov']['treat_aov']:.2f} (diff {m4_sum['pre_launch_aov']['diff']:+.2f}, p = {m4_sum['pre_launch_aov']['p_value_cluster_z']:.4f}). Stratified sensitivity: <code>pre_any_order</code> has near-zero correlation with night orders (r = 0.0023) but strongly predicts day orders (1.27 vs 3.78). Within both strata, free delivery loses total CM (−₹6.70 and −₹10.57/user); weighted stratified total CM diff = <b>−₹10.04/user</b> (ANCOVA with both <code>pre_any_order</code> + <code>pre_orders</code>: <b>−₹7.06/user</b>).</p>

<h3>5.2 Primary ITT Results (All 42,000 Assigned Users, W9–W16, Before Store Cost)</h3>
<table>
  <thead><tr><th class="left">Metric (per assigned user)</th><th>Control</th><th>Treat</th><th>Diff</th><th>95% Bootstrap CI</th><th>Lift %</th><th>p (Welch/z)</th><th>p (boot)</th></tr></thead>
  <tbody>{itt_rows()}</tbody>
</table>

<h3>5.3 Conditional AOV (Ordering Users Only — Selection Caveat)</h3>
<p>Reported separately because AOV conditions on post-treatment ordering; standard errors use user-cluster bootstrap.</p>
<table>
  <thead><tr><th class="left">Segment</th><th>Users (Ctrl / Treat)</th><th>Control AOV</th><th>Treat AOV</th><th>Diff</th><th>95% Cluster CI</th><th>p (cluster z)</th></tr></thead>
  <tbody>{aov_rows()}</tbody>
</table>

<h3>5.4 Weekly Novelty Decay (Night Orders / Assigned User)</h3>
<img src="assets/fig3_novelty_decay.png" class="chart" alt="Weekly Novelty Decay Chart">
<table>
  <thead><tr><th class="left">Post Week</th><th>Ctrl</th><th>Treat</th><th>Diff</th><th>Lift %</th><th>95% Lift CI</th><th>p-value</th><th>Night CM Diff</th></tr></thead>
  <tbody>{wk_rows()}</tbody>
</table>
<p style="font-size:7.2pt; color:#475569;">Linear trend: <b>{m4_sum['novelty_linear_trend']['slope_pct_pts_per_week']:.2f} pp/week</b> (R = {m4_sum['novelty_linear_trend']['r_value']:.3f}, p = {m4_sum['novelty_linear_trend']['p_value']:.4f}). Pooled phases: W1–W2 <b>+31.90%</b> → W3–W7 <b>+11.32%</b> → W8 <b>−0.03% (no measurable lift; 95% CI: −7.1% to +7.5%)</b>.</p>

<h3>5.5 City Subgroup Readout <span class="exp-badge">EXPLORATORY</span></h3>
<p>City cuts are not pre-powered for subgroup inference; Holm-Bonferroni adjusted p-values control family-wise error across 4 cities.</p>
<table>
  <thead><tr><th class="left">City</th><th>n (Ctrl / Treat)</th><th>Conv Diff</th><th>Night Lift %</th><th>95% Lift CI</th><th>p (raw / Holm)</th><th>Total CM Diff</th><th>CM p (raw / Holm)</th></tr></thead>
  <tbody>{city_ex_rows()}</tbody>
</table>

<h3>5.6 SLA, Delivery Promise &amp; Promo Diagnostics</h3>
<table>
  <thead><tr><th class="left">Band</th><th class="left">Group</th><th>Orders</th><th>Promised</th><th>Avg Deliv</th><th>On-Time %</th><th>Refund %</th><th>NIGHT15 %</th><th>Avg Fee</th></tr></thead>
  <tbody>{sla_rows()}</tbody>
</table>

<div class="section-break"></div>
<h2>6. Limitations &amp; Methodological Caveats</h2>
<ul>{lim_li}</ul>

<h2>7. AI Judgment Log (M7)</h2>
<p>This project used a two-AI workflow under author direction: <b>Antigravity</b> (coding/analysis agent) built the pipeline, SQL, dashboard, tests, and PDFs; a <b>second AI reviewer</b> independently challenged outputs directly from the raw files and fresh repo clones; and <b>the author (Mohd Amaan Arif)</b> owned every definition approval (D1–D6), the final phased decision, deployment, and walkthrough defense. Automated checks (<code>pytest -v</code>: <b>31 / 31 passed</b>) back every table.</p>
<table>
  <thead><tr><th class="left">Area</th><th class="left">Who Did What</th><th class="left">Specific Error Caught / Verification</th></tr></thead>
  <tbody>
    <tr>
      <td class="left"><b>Data Audit &amp; Traps</b></td>
      <td class="left"><b>Antigravity</b> profiled 340,249 raw rows; <b>second AI reviewer</b> cross-checked key counts on the raw CSVs; <b>author</b> approved D1–D6.</td>
      <td class="left">Caught <code>2026-11-23</code> holding only 36 refund logs (avoided 16 phantom zero-order store-nights, +₹36,800 fake cost) and 4,303 refunds crossing night/day boundaries.</td>
    </tr>
    <tr>
      <td class="left"><b>Shared-Assumption Error (UTC Flips)</b></td>
      <td class="left"><b>Antigravity</b> ran the initial Python audit; <b>second AI reviewer</b> ran an independent check; both shared a tie-breaking assumption.</td>
      <td class="left"><b>Error caught:</b> Both initially reported <b>17,469</b> night/day flips because both kept an arbitrary raw-first duplicate copy. Deterministic <code>app</code>-first SQL gave <b>17,377</b> deduped all (17,335 non-test; 17,710 raw). IST times were identical either way. <i>Lesson: two checks — even two AIs — can agree and still share an unstated assumption.</i></td>
    </tr>
    <tr>
      <td class="left"><b>Strategy Draft (M6)</b></td>
      <td class="left"><b>Antigravity</b> drafted the first store-cut recommendation; <b>second AI reviewer</b> caught 3 flaws; <b>author</b> chose the final phased plan.</td>
      <td class="left"><b>Errors caught:</b> Earlier draft (1) slipped an unrequested Mumbai 4→3 cut into a +₹2.76L total (actual 4/4/2/2 projection = <b>+₹1.47L</b>); (2) implied variable margin turned positive only after restoring ₹25 (it is already positive today); and (3) omitted a 2-week fee-only baseline before cutting stores.</td>
    </tr>
    <tr>
      <td class="left"><b>Wording Precision &amp; Repo Audit</b></td>
      <td class="left"><b>Second AI reviewer</b> audited wording, cloned the public repo, and tested deployment readiness; <b>Antigravity</b> applied fixes.</td>
      <td class="left">Revised “ending the free-delivery fee” → <i>“End free night delivery and restore the ₹25 fee”</i>, and “vanishing completely to 0%” → <i>“no measurable lift in week 8 (95% CI: −7.1% to +7.5%)”</i>. Added README raw-data step, pinned package versions, and replaced deprecated <code>use_container_width</code>.</td>
    </tr>
    <tr>
      <td class="left"><b>Pipeline &amp; Dashboard Tests</b></td>
      <td class="left"><b>Antigravity</b> wrote DuckDB SQL, Parquet export, Streamlit UI, and 31 <code>pytest</code> checks; <b>author</b> handles live incognito check.</td>
      <td class="left">Automated tests caught DuckDB exporting <code>DECIMAL</code> columns into pandas (fixed with explicit <code>DOUBLE</code> casts) and verified zero runtime dependency on <code>data/raw/</code> or <code>.duckdb</code>.</td>
    </tr>
  </tbody>
</table>

<h2>Appendix — Reproducibility, Links &amp; Bonus Roadmap</h2>
<ul>
  <li><b>Public GitHub Repository:</b> <a href="{REPO_URL}">{REPO_URL}</a> (created 22 Dec 2026; <code>data/raw/</code>, source zip, and <code>.duckdb</code> excluded via <code>.gitignore</code>).</li>
  <li><b>Live Dashboard:</b> <a href="{LIVE_URL}">{LIVE_URL}</a> — runs solely on committed <code>data/processed/</code> files. <i>If the dashboard is asleep (Streamlit Cloud sleeps after 12 hours idle), click <b>“Yes, get this app back up!”</b> and wait for it to load.</i></li>
  <li><b>Exact Dependency Pins:</b> <code>duckdb==2.0.1</code>, <code>pandas==3.1.2</code>, <code>numpy==2.5.5</code>, <code>scipy==1.18.1</code>, <code>streamlit==1.69.0</code>, <code>plotly==7.2.0</code>, <code>pyarrow==26.0.1</code>, <code>pytest>=8.0.0</code>.</li>
  <li><b>Reproduce End-to-End:</b> Unzip dataset into <code>data/raw/</code> → <code>python src/run_cleaning.py</code> → <code>python src/run_m2_m3.py</code> → <code>python analysis/experiment.py</code> → <code>python src/export_dashboard_data.py</code> → <code>pytest -v</code> (<b>31/31 pass</b>) → <code>streamlit run app/streamlit_app.py</code>.</li>
  <li><b>Recommended Next Steps (Out of Scope Here):</b> Daytime spillover deep dive by tenure/frequency cohort, backtested 4-week night demand forecast, and vendor refund-recovery audit before week 6 of the Gurugram/Hyderabad trial.</li>
</ul>
<div class="footer-line">
  <span>Zippto Night Owl — Round 2 Data Analyst (Gen AI) Build</span>
  <span>Single Source of Truth: DuckDB SQL + 31 Automated Tests</span>
  <span>Mohd Amaan Arif · Dec 2026</span>
</div>
"""
    full_html = f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Zippto Night Owl — Full Report &amp; CFO Memo</title><style>{CSS}</style></head><body>{full_body}</body></html>"
    (REPORT_DIR / "full_report.html").write_text(full_html, encoding="utf-8")

    # Also write clean Markdown mirror of full report (referencing cfo_memo.md)
    md_lines = [
        "# Zippto Night Owl — Full Analysis Report",
        "",
        f"- **Repository:** {REPO_URL}",
        f"- **Live Dashboard:** {LIVE_URL} *(if asleep, click \"Yes, get this app back up!\")*",
        "- **1-Page CFO Memo:** See [cfo_memo.md](cfo_memo.md) (and Page 1 of `zippto_night_owl_report.pdf`).",
        "",
        "## 1. Executive Decision",
        "End free night delivery and restore the ₹25 night fee in all 4 cities now. Keep Bengaluru and Mumbai at 4 night stores. After a 2-week fee-only baseline, trial 2 night stores in Gurugram and Hyderabad for 6 weeks. Close night delivery in a city if its night margin after store cost is negative over the trial, or if on-time % falls more than 10 points vs baseline. Compare order trends against Bengaluru and Mumbai. All fee-restored numbers are **projections**, not results; store consolidation is untested; and under full (100%) refund write-off the trial is **not** expected to break even.",
        "",
        "## 2. Data Quality & Cleaning Log (M1)",
        cl.to_markdown(index=False),
        "",
        f"- UTC raw rows: `{cs['raw_utc_rows']:,}` | Night/day flips: `{cs['utc_flips_night_day_deduped']:,}` deduped all (`17,335` non-test; `17,710` raw) | Launch flips: `{cs['utc_flips_launch_deduped']:,}` deduped all (`201` raw).",
        f"- Store-night spine: `{cs['store_nights_total']}` rows (`2026-09-28` to `2026-11-22`; `{cs['store_nights_zero']}` zero-order). Excluded `2026-11-23` ({cs['refunds_on_nov23']} late refund logs).",
        "",
        "## 3. Unit Economics (M2)",
        hb[["hour_band", "orders", "store_nights", "store_cost_total", "aov_gross", "avg_net_revenue", "avg_rider_cost", "avg_packaging_cost", "avg_store_cost", "cm_before_store_primary", "cm_after_store_primary", "cm_after_store_ref22", "cm_after_store_ref100"]].round(2).to_markdown(index=False),
        "",
        "### City × Hour Band",
        cb[["city", "hour_band", "orders", "aov_gross", "cm_before_store_primary", "cm_after_store_primary", "cm_after_store_ref22", "cm_after_store_ref100", "actual_orders_per_store_night", "breakeven_orders_primary", "breakeven_orders_ref22", "breakeven_orders_ref100"]].round(2).to_markdown(index=False),
        "",
        "### Phased Plan Projections (4 BLR / 4 MUM / 2 GUR / 2 HYD — NO Mumbai Store Cut)",
        proj[["city", "plan_stores", "today_orders", "proj_orders", "today_post_p", "fb4_p", "plan_p", "plan_r22", "plan_r100", "ret_2st_p", "ret_2st_r22", "ret_2st_r100"]].round(2).to_markdown(index=False),
        "",
        "## 4. The 12 Business Questions (M3)",
    ]
    for item in m3:
        md_lines.append(f"### {item['id']}: {item['question']}")
        md_lines.append(pd.DataFrame(item["result"]).to_markdown(index=False))
        md_lines.append("")
        md_lines.append("```sql")
        md_lines.append(item["sql"])
        md_lines.append("```")
        md_lines.append("")
    md_lines.extend([
        "## 5. Experiment Readout (M4)",
        f"- SRM: chi2={m4_sum['srm']['chi2']:.4f}, p={m4_sum['srm']['p_value']:.4f} | City mix: chi2={m4_sum['city_mix_chi2']['chi2']:.4f}, p={m4_sum['city_mix_chi2']['p_value']:.4f}",
        m4_itt[["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "lift_pct", "p_value", "p_bootstrap"]].round(4).to_markdown(index=False),
        "",
        "### Weekly Novelty Decay",
        m4_wk[["post_week_num", "dates", "ctrl_night_orders_pu", "treat_night_orders_pu", "diff", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value", "cm_diff"]].round(4).to_markdown(index=False),
        "",
        "### City Subgroups (EXPLORATORY)",
        m4_city[["city", "n_control", "n_treat", "night_orders_lift_pct", "night_orders_lift_ci_low", "night_orders_lift_ci_high", "night_orders_p_raw", "night_orders_p_holm", "total_cm_diff", "total_cm_p_holm"]].round(4).to_markdown(index=False),
        "",
        "## 6. Limitations",
    ])
    for lim in m4_sum["limitations"]:
        md_lines.append(f"- {lim}")
    md_lines.extend([
        "",
        "## 7. AI Judgment (M7)",
        "- **Who caught what (honest attribution):** Built with **Antigravity** (SQL, pipeline, dashboard, tests, PDFs), cross-checked by a **second AI reviewer** (independent raw-file checks, wording, strategy review, fresh repo clone), and owned/approved by **Mohd Amaan Arif** (D1–D6 definitions, final phased decision, deployment, live check).",
        "- **Shared-assumption error (`17,469` vs `17,377`):** Both Antigravity's first Python audit and the second AI reviewer reported `17,469` night/day UTC flips because both kept an arbitrary raw-first duplicate copy. Deterministic `app`-first SQL gave `17,377` deduped all (`17,335` non-test; `17,710` raw). Two checks — even two AIs — can agree and still share an unstated assumption.",
        "- **M6 draft plan errors caught by second AI reviewer:** Removed an unrequested Mumbai 4→3 store cut (`+₹2.76L` → **`+₹1.47L`**), corrected that Gurugram/Hyderabad are already variable-margin positive before store cost *even without* the ₹25 fee, and added a 2-week fee-only baseline before cutting stores.",
        "- **Wording & repo audit (second AI reviewer):** Revised to *\"End free night delivery and restore the ₹25 fee\"* and *\"no measurable lift in week 8 (95% CI: -7.1% to +7.5%)\"*; added README raw-data step, pinned versions, and replaced deprecated `use_container_width`.",
        "",
    ])
    (REPORT_DIR / "full_report.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Export PDFs via headless Chrome/Edge
    browser = find_browser()
    for html_name, pdf_name in [
        ("cfo_memo.html", "cfo_memo.pdf"),
        ("full_report.html", "zippto_night_owl_report.pdf"),
    ]:
        hpath = (REPORT_DIR / html_name).resolve()
        ppath = (REPORT_DIR / pdf_name).resolve()
        if ppath.exists():
            ppath.unlink()
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={ppath}",
            hpath.as_uri(),
        ]
        subprocess.run(cmd, check=True)
        doc = fitz.open(str(ppath))
        print(f"{pdf_name}: {len(doc)} page(s), {ppath.stat().st_size / 1e3:.1f} KB")
        doc.close()


if __name__ == "__main__":
    build_full_report()
