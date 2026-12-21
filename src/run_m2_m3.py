"""Run M2 (unit economics) and M3 (12 business questions) from DuckDB SQL.

Outputs written to data/processed/:
  - m2_by_hour_band.csv
  - m2_by_city_hour_band.csv
  - m2_by_time_band.csv
  - m2_overall.csv
  - m3_answers.json (exact answers + SQL query for each question Q1-Q12)
"""

from pathlib import Path
import json
import re
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
SQL_M2 = ROOT / "sql" / "02_unit_economics.sql"
SQL_M3 = ROOT / "sql" / "03_questions.sql"
OUT_DIR = ROOT / "data" / "processed"


def parse_tagged_queries(sql_text: str) -> list[dict]:
    """Split sql/03_questions.sql into individual labeled queries by `-- @Q<N>:`."""
    pattern = re.compile(r"^--\s*@(Q\d+):\s*(.+)$", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    items = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(sql_text)
        body = sql_text[start:end].strip().rstrip(";").strip()
        items.append({"id": m.group(1), "question": m.group(2).strip(), "sql": body})
    return items


def run_m2_m3():
    con = duckdb.connect(str(DB_PATH))
    try:
        # Execute M2 SQL
        con.execute(SQL_M2.read_text(encoding="utf-8"))

        # Export M2 tables
        for tbl in ["m2_by_hour_band", "m2_by_city_hour_band", "m2_by_time_band", "m2_overall"]:
            df = con.execute(f"SELECT * FROM {tbl}").df()
            df.to_csv(OUT_DIR / f"{tbl}.csv", index=False)

        # Print M2 summary cleanly
        print("=== M2: BY HOUR BAND (SINCE LAUNCH) ===")
        hb = con.execute("""
            SELECT
                hour_band, orders, store_nights,
                ROUND(store_cost_total, 2) AS store_cost,
                ROUND(aov_gross, 2) AS aov,
                ROUND(avg_discount, 2) AS disc,
                ROUND(avg_delivery_fee, 2) AS fee,
                ROUND(avg_gross_margin_goods, 2) AS gm_goods,
                ROUND(avg_net_revenue, 2) AS net_rev,
                ROUND(avg_rider_cost, 2) AS rider,
                ROUND(avg_packaging_cost, 2) AS pack,
                ROUND(avg_store_cost, 2) AS store_per_ord,
                ROUND(avg_refund_gmv, 2) AS avg_ref,
                ROUND(cm_before_store_primary, 2) AS cm_pre_prim,
                ROUND(cm_after_store_primary, 2) AS cm_post_prim,
                ROUND(cm_before_store_ref22, 2) AS cm_pre_ref22,
                ROUND(cm_after_store_ref22, 2) AS cm_post_ref22,
                ROUND(cm_before_store_ref100, 2) AS cm_pre_ref100,
                ROUND(cm_after_store_ref100, 2) AS cm_post_ref100,
                ROUND(actual_orders_per_store_night, 2) AS ord_per_sn,
                ROUND(breakeven_orders_primary, 2) AS be_prim,
                ROUND(breakeven_orders_ref22, 2) AS be_ref22,
                ROUND(breakeven_orders_ref100, 2) AS be_ref100
            FROM m2_by_hour_band
        """).df()
        print(hb.to_string(index=False))

        print("\n=== M2: BY CITY x HOUR BAND (SINCE LAUNCH) ===")
        cb = con.execute("""
            SELECT
                city, hour_band, orders, store_nights,
                ROUND(aov_gross, 2) AS aov,
                ROUND(avg_net_revenue, 2) AS net_rev,
                ROUND(avg_rider_cost, 2) AS rider,
                ROUND(avg_packaging_cost, 2) AS pack,
                ROUND(avg_store_cost, 2) AS store_po,
                ROUND(cm_before_store_primary, 2) AS cm_pre_prim,
                ROUND(cm_after_store_primary, 2) AS cm_post_prim,
                ROUND(cm_before_store_ref22, 2) AS cm_pre_ref22,
                ROUND(cm_after_store_ref22, 2) AS cm_post_ref22,
                ROUND(cm_before_store_ref100, 2) AS cm_pre_ref100,
                ROUND(cm_after_store_ref100, 2) AS cm_post_ref100,
                ROUND(actual_orders_per_store_night, 2) AS ord_per_sn,
                ROUND(breakeven_orders_primary, 2) AS be_prim,
                ROUND(breakeven_orders_ref22, 2) AS be_ref22,
                ROUND(breakeven_orders_ref100, 2) AS be_ref100
            FROM m2_by_city_hour_band
        """).df()
        print(cb.to_string(index=False))

        print("\n=== M2: BY TIME BAND (SINCE LAUNCH) ===")
        tb = con.execute("""
            SELECT
                time_band, orders,
                ROUND(aov_gross, 2) AS aov,
                ROUND(avg_net_revenue, 2) AS net_rev,
                ROUND(avg_rider_cost, 2) AS rider,
                ROUND(avg_packaging_cost, 2) AS pack,
                ROUND(avg_store_cost, 2) AS store_po,
                ROUND(cm_before_store_primary, 2) AS cm_pre_prim,
                ROUND(cm_after_store_primary, 2) AS cm_post_prim,
                ROUND(cm_after_store_ref22, 2) AS cm_post_ref22,
                ROUND(cm_after_store_ref100, 2) AS cm_post_ref100
            FROM m2_by_time_band
        """).df()
        print(tb.to_string(index=False))

        print("\n=== M2: OVERALL TOTAL (SINCE LAUNCH) ===")
        ov = con.execute("""
            SELECT
                scope, orders,
                ROUND(total_cm_after_store_primary, 2) AS tot_cm_prim,
                ROUND(total_cm_after_store_ref22, 2) AS tot_cm_ref22,
                ROUND(total_cm_after_store_ref100, 2) AS tot_cm_ref100,
                ROUND(cm_per_order_primary, 2) AS cm_po_prim,
                ROUND(cm_per_order_ref22, 2) AS cm_po_ref22,
                ROUND(cm_per_order_ref100, 2) AS cm_po_ref100
            FROM m2_overall
        """).df()
        print(ov.to_string(index=False))

        # Execute M3 tagged queries
        queries = parse_tagged_queries(SQL_M3.read_text(encoding="utf-8"))
        assert len(queries) == 12, f"Expected 12 queries, found {len(queries)}"
        answers = []
        print("\n=== M3: THE 12 BUSINESS QUESTIONS ===")
        for q in queries:
            res = con.execute(q["sql"]).df()
            answers.append({
                "id": q["id"],
                "question": q["question"],
                "sql": q["sql"],
                "result": res.to_dict(orient="records"),
            })
            print(f"\n[{q['id']}] {q['question']}")
            print(res.to_string(index=False))

        (OUT_DIR / "m3_answers.json").write_text(
            json.dumps(answers, indent=2, default=str), encoding="utf-8"
        )
    finally:
        con.close()


if __name__ == "__main__":
    run_m2_m3()
