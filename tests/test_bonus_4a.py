"""Tests for Bonus 4A: Daytime order spillover (randomised ITT + observational matched DiD)."""

from pathlib import Path
import json
import sys
import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PROC = ROOT / "data" / "processed"
DB_PATH = PROC / "zippto_clean.duckdb"


@pytest.fixture(scope="module")
def spillover():
    p = PROC / "bonus_4a_spillover.json"
    assert p.exists(), "Run python analysis/bonus_4a_spillover.py first"
    return json.loads(p.read_text(encoding="utf-8"))


def test_4a_randomised_itt_matches_m4_verbatim(spillover):
    m4 = pd.read_csv(PROC / "m4_itt_results.csv").set_index("metric").loc["day_orders"]
    r = spillover["randomised_itt"]
    assert r["n_control"] == 20_902
    assert r["n_treat"] == 21_098
    assert r["control_mean"] == pytest.approx(float(m4["control_mean"]), abs=1e-9)
    assert r["treat_mean"] == pytest.approx(float(m4["treat_mean"]), abs=1e-9)
    assert r["diff"] == pytest.approx(float(m4["diff"]), abs=1e-9)
    assert r["ci_low"] == pytest.approx(float(m4["ci_low"]), abs=1e-9)
    assert r["ci_high"] == pytest.approx(float(m4["ci_high"]), abs=1e-9)
    assert r["p_value"] == pytest.approx(float(m4["p_value"]), abs=1e-9)


def test_4a_matched_did_reconciles_with_duckdb(spillover):
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        # Verify exact universe counts and no night orders pre-launch
        tot_u, pre_night = con.execute("""
            SELECT COUNT(*),
                   (SELECT COUNT(*) FROM clean_orders WHERE NOT is_since_launch AND is_night)
            FROM exp_user_post
        """).fetchone()
        assert tot_u == 42_000
        assert pre_night == 0

        # Independent SQL recomputation of exact-stratum ATT DiD
        sql_did = con.execute("""
            WITH u AS (
                SELECT pre.city,
                       pre.pre_orders AS pre_d,
                       CASE WHEN post.night_orders > 0 THEN 1 ELSE 0 END AS is_n,
                       post.day_orders - pre.pre_orders AS delta
                FROM exp_user_pre pre
                JOIN exp_user_post post USING (customer_id)
            ),
            s AS (
                SELECT city, pre_d,
                       SUM(CASE WHEN is_n=1 THEN 1 ELSE 0 END) AS n1,
                       SUM(CASE WHEN is_n=0 THEN 1 ELSE 0 END) AS n0,
                       AVG(CASE WHEN is_n=1 THEN delta END) AS d1,
                       AVG(CASE WHEN is_n=0 THEN delta END) AS d0
                FROM u
                GROUP BY city, pre_d
                HAVING n1 > 0 AND n0 > 0
            )
            SELECT COUNT(*),
                   SUM(n1),
                   SUM(n0),
                   SUM(n1 * pre_d) * 1.0 / SUM(n1),
                   SUM(n1 * (d1 - d0)) * 1.0 / SUM(n1)
            FROM s
        """).fetchone()
    finally:
        con.close()

    u = spillover["universe"]
    m = spillover["matched_did_att"]
    assert u["total_customers"] == 42_000
    assert u["strata_matched"] == sql_did[0]
    assert u["night_users_matched"] == sql_did[1]
    assert u["non_night_users_matched"] == sql_did[2]
    assert m["pre_day_mean_both"] == pytest.approx(float(sql_did[3]), abs=1e-6)
    assert m["did_estimate"] == pytest.approx(float(sql_did[4]), abs=1e-6)
    assert m["causal_claim"] is False
    # Analytic and bootstrap CIs both bracket point estimate
    assert m["ci_low"] < m["did_estimate"] < m["ci_high"]
    assert m["boot_ci_low"] < m["did_estimate"] < m["boot_ci_high"]
    assert "does not" in spillover["caveat"].lower() or "cannot prove cause" in spillover["caveat"].lower()


def test_4a_dashboard_renders_without_duckdb():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    joined = "\n".join(el.value for el in at.markdown)
    assert "Do night users order more during the day" in joined
    assert "observational" in joined.lower()
