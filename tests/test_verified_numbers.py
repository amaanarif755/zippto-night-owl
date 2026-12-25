"""Guard every verified number by RECOMPUTING fresh from data/raw/ in memory.

Never reads saved JSON, CSV, Parquet, report files, or zippto_clean.duckdb.
Runs sql/01_clean.sql, sql/02_unit_economics.sql, and sql/04_experiment.sql
inside an ephemeral `:memory:` DuckDB database directly on data/raw/.
"""

from pathlib import Path
import re
import duckdb
import fitz
import pytest

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"
RAW_DIR = ROOT / "data" / "raw"
REPORT_DIR = ROOT / "report"


@pytest.fixture(scope="module")
def fresh_con():
    """Execute the raw-to-clean, margin, and experiment SQL fresh in memory."""
    assert (RAW_DIR / "orders.csv").exists(), "data/raw/orders.csv required for fresh check"
    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'UTC';")
    for fname in ("01_clean.sql", "02_unit_economics.sql", "04_experiment.sql"):
        con.execute((SQL_DIR / fname).read_text(encoding="utf-8"))
    yield con
    con.close()


def test_fresh_verified_core_counts(fresh_con):
    delivered = fresh_con.execute("SELECT COUNT(*) FROM clean_orders").fetchone()[0]
    night_post = fresh_con.execute(
        "SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND is_night"
    ).fetchone()[0]
    dups = fresh_con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders"
    ).fetchone()[0]
    utc_raw = fresh_con.execute(
        "SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw"
    ).fetchone()[0]
    city_fixed = fresh_con.execute(
        "SELECT COUNT(*) FROM stg_orders_standardized WHERE city_raw != city"
    ).fetchone()[0]
    blank_dm = fresh_con.execute(
        "SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL"
    ).fetchone()[0]
    blank_dm_deliv = fresh_con.execute(
        "SELECT COUNT(*) FROM raw_orders WHERE delivered_minutes IS NULL AND UPPER(TRIM(status)) = 'DELIVERED'"
    ).fetchone()[0]

    assert delivered == 316_981
    assert night_post == 29_343
    assert dups == 3_702
    assert utc_raw == 102_224
    assert city_fixed == 102_359
    assert blank_dm == 18_921
    assert blank_dm_deliv == 0


def test_fresh_verified_margin_aov_ontime(fresh_con):
    rows = {
        r[0]: r[1:]
        for r in fresh_con.execute("""
            SELECT
                hour_band,
                ROUND(cm_after_store_primary, 2),
                ROUND(cm_before_store_primary, 2),
                ROUND(avg_store_cost, 2),
                ROUND(aov_gross, 2)
            FROM m2_by_hour_band
        """).fetchall()
    }
    assert float(rows["night"][0]) == -21.52
    assert float(rows["day"][0]) == 97.17
    assert float(rows["night"][1]) == 48.71
    assert float(rows["night"][2]) == 70.23
    assert float(rows["night"][3]) == 475.08
    assert float(rows["day"][3]) == 575.30

    ot = {
        r[0]: float(r[1])
        for r in fresh_con.execute("""
            SELECT hour_band, ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2)
            FROM clean_orders WHERE is_since_launch GROUP BY hour_band
        """).fetchall()
    }
    assert ot["night"] == 80.31
    assert ot["day"] == 66.58


def test_fresh_verified_repeat_rates(fresh_con):
    overall = float(fresh_con.execute("""
        WITH c AS (
            SELECT customer_id, COUNT(*) AS n
            FROM clean_orders WHERE is_since_launch AND is_night GROUP BY customer_id
        )
        SELECT ROUND(100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM c
    """).fetchone()[0])
    by_grp = {
        r[0]: float(r[1])
        for r in fresh_con.execute("""
            WITH c AS (
                SELECT experiment_group, customer_id, COUNT(*) AS n
                FROM clean_orders WHERE is_since_launch AND is_night GROUP BY 1, 2
            )
            SELECT experiment_group, ROUND(100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2)
            FROM c GROUP BY 1
        """).fetchall()
    }
    assert overall == 85.72
    assert by_grp["control"] == 83.26
    assert by_grp["free_delivery"] == 88.11


def test_fresh_verified_experiment_lift_and_margin_per_user(fresh_con):
    row = fresh_con.execute("""
        SELECT
            AVG(CASE WHEN experiment_group = 'control' THEN night_orders END) AS c_no,
            AVG(CASE WHEN experiment_group = 'free_delivery' THEN night_orders END) AS t_no,
            AVG(CASE WHEN experiment_group = 'control' THEN total_cm_primary END) AS c_cm,
            AVG(CASE WHEN experiment_group = 'free_delivery' THEN total_cm_primary END) AS t_cm
        FROM exp_user_post
    """).fetchone()
    lift_pct = 100.0 * (float(row[1]) / float(row[0]) - 1.0)
    cm_diff = float(row[3]) - float(row[2])
    assert round(lift_pct, 2) == 14.85
    assert round(cm_diff, 2) == -7.47


def test_fresh_verified_eight_week_night_totals_and_plan_projections(fresh_con):
    today_prim = float(fresh_con.execute(
        "SELECT SUM(cm_after_store_primary) / 1e5 FROM fact_order_economics WHERE is_since_launch AND is_night"
    ).fetchone()[0])
    proj = fresh_con.execute("""
        WITH u AS (SELECT city, COUNT(*) AS tot_u FROM exp_user_post GROUP BY city),
        c AS (
            SELECT city, COUNT(*) AS cu,
                   SUM(night_orders) AS co,
                   SUM(night_cm_primary) AS cp,
                   SUM(night_cm_ref22) AS c22,
                   SUM(night_cm_ref100) AS c100
            FROM exp_user_post WHERE experiment_group = 'control' GROUP BY city
        )
        SELECT
            SUM((c.cp / c.cu * u.tot_u) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / 1e5,
            SUM((c.c22 / c.cu * u.tot_u) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / 1e5,
            SUM((c.c100 / c.cu * u.tot_u) - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / 1e5
        FROM u JOIN c USING (city)
    """).fetchone()
    assert round(today_prim, 2) == -6.32
    assert round(float(proj[0]), 2) == 1.47
    assert round(float(proj[1]), 2) == 0.69
    assert round(float(proj[2]), 2) == -2.07


def test_phase1_memo_and_report_rules():
    """Verify Phase 1 formatting, banned terms, 1-page memo, and M7 attribution."""
    memo_md = (REPORT_DIR / "cfo_memo.md").read_text(encoding="utf-8")
    memo_html = (REPORT_DIR / "cfo_memo.html").read_text(encoding="utf-8")
    full_html = (REPORT_DIR / "full_report.html").read_text(encoding="utf-8")

    # CFO memo must not contain banned jargon or embedded charts
    for banned in ("pre_any_order", "ANCOVA", "stratified", "SUTVA"):
        assert banned.lower() not in memo_md.lower(), f"Banned term in cfo_memo.md: {banned}"
        assert banned.lower() not in memo_html.lower(), f"Banned term in cfo_memo.html: {banned}"
    assert "<img " not in memo_html, "CFO memo must not include the small chart"

    # Exactly 1 page for CFO memo PDF
    doc = fitz.open(str(REPORT_DIR / "cfo_memo.pdf"))
    assert len(doc) == 1, f"cfo_memo.pdf must be 1 page, got {len(doc)}"
    doc.close()

    # Report checks
    assert "3702.0" not in full_html
    assert "-2.4e-05" not in full_html, "Show -0.00002, not scientific notation"
    assert "-0.00002" in full_html
    assert not re.search(r"<td>0\.0000</td>\s*</tr>", full_html), "Write '<0.0001' for p-values"
    assert not re.search(r"<td>0\.0000</td>\s*<td>(?:0\.\d+|<0\.0001)</td>", full_html), "Write '<0.0001' for p-values"
    assert "<0.0001" in full_html or "&lt;0.0001" in full_html
    assert "author handles live incognito check" not in full_html.lower()
    assert "Claude" in full_html
    assert "What I checked myself" not in full_html
    assert "author to fill" not in full_html.lower()
    assert "What broke and how it was fixed" in full_html
    full_md = (REPORT_DIR / "full_report.md").read_text(encoding="utf-8")
    assert "What I checked myself" not in full_md
    assert "author to fill" not in full_md.lower()
    assert "What broke and how it was fixed" in full_md
    assert "102,359" in full_html
    assert "Are night orders margin-positive?" in full_html
    assert "Mumbai does not break even" in full_html


def test_fresh_planned_store_breakeven_retention(fresh_con):
    """Verify report 3.3 break-even retention uses PLANNED store counts (4 BLR/MUM, 2 GUR/HYD)."""
    rows = {
        r[0]: (round(float(r[1]), 1), round(float(r[2]), 1), round(float(r[3]), 1))
        for r in fresh_con.execute("""
            WITH u AS (SELECT city, COUNT(*) AS tot_u FROM exp_user_post GROUP BY city),
            c AS (
                SELECT city, COUNT(*) AS cu,
                       SUM(night_cm_primary) AS cp,
                       SUM(night_cm_ref22) AS c22,
                       SUM(night_cm_ref100) AS c100
                FROM exp_user_post WHERE experiment_group = 'control' GROUP BY city
            )
            SELECT
                u.city,
                100.0 * ((CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / (c.cp / c.cu * u.tot_u),
                100.0 * ((CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / (c.c22 / c.cu * u.tot_u),
                100.0 * ((CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END) * 56 * 2300.0) / (c.c100 / c.cu * u.tot_u)
            FROM u JOIN c USING (city)
        """).fetchall()
    }
    assert rows["Bengaluru"] == (87.2, 91.7, 112.1)
    assert rows["Mumbai"] == (101.2, 106.3, 129.4)
    assert rows["Gurugram"] == (89.2, 93.9, 115.1)
    assert rows["Hyderabad"] == (84.6, 87.7, 100.3)


def test_readme_key_numbers_links_and_mermaid(fresh_con):
    """Guard README.md key figures, local links/images, and Mermaid line-break syntax."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    # Freshly compute key README figures from raw DuckDB
    delivered = fresh_con.execute("SELECT COUNT(*) FROM clean_orders").fetchone()[0]
    night_post = fresh_con.execute("SELECT COUNT(*) FROM clean_orders WHERE is_since_launch AND is_night").fetchone()[0]
    dups = fresh_con.execute("SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM stg_orders_standardized").fetchone()[0]
    utc_rows = fresh_con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE is_utc_raw").fetchone()[0]
    spell_rows = fresh_con.execute("SELECT COUNT(*) FROM stg_orders_standardized WHERE city_raw <> city").fetchone()[0]
    n_cm = float(fresh_con.execute("SELECT cm_after_store_primary FROM m2_by_hour_band WHERE hour_band='night'").fetchone()[0])
    d_cm = float(fresh_con.execute("SELECT cm_after_store_primary FROM m2_by_hour_band WHERE hour_band='day'").fetchone()[0])

    for expected in [
        f"{delivered:,}",
        f"{night_post:,}",
        f"{dups:,}",
        f"{utc_rows:,}",
        f"{spell_rows:,}",
        f"−₹{abs(n_cm):.2f}",
        f"+₹{d_cm:.2f}",
        "+14.85%",
        "−₹7.47",
        "−0.03%",
        "+₹1.47 lakh",
        "+₹0.69 lakh",
        "−₹2.07 lakh",
        "124 / 896",
        "101.2%",
        "62",
    ]:
        assert expected in readme, f"README missing verified value: {expected}"

    # Relative markdown links & images must exist locally
    for target in re.findall(r"\]\((?!https?://|mailto:|#)([^)]+)\)", readme):
        assert (ROOT / target).exists(), f"Broken relative README link/image: {target}"

    # Mermaid block must use <br/> instead of literal \n
    m = re.search(r"```mermaid(.*?)```", readme, re.S)
    assert m, "README missing Mermaid pipeline block"
    assert "\\n" not in m.group(1), "Use <br/> instead of \\n inside Mermaid labels"
    assert "<br/>" in m.group(1)
