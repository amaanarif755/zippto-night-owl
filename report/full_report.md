# Zippto Night Owl — Full Report

- **Repository:** https://github.com/amaanarif755/zippto-night-owl
- **Live Dashboard:** https://zippto-night-owl-amaan.streamlit.app/
- **1-Page CFO Memo:** [cfo_memo.md](cfo_memo.md)

## 2. Data Quality Audit & Cleaning Pipeline (M1)
| Issue / Step | Rows Before | Rows Affected | Rows After | Fix & Verification Detail |
|---|---:|---:|---:|---|
| Raw orders loaded | 340,249 | +0 | 340,249 | Immutable source `data/raw/orders.csv`. |
| Standardize city spellings | 340,249 | +102,359 | 340,249 | 13 raw spellings → 4 canonical cities (`0` unknown; `0` mismatch vs stores/riders/customers). |
| Convert UTC → IST (+5:30) | 340,249 | +102,224 | 340,249 | All `legacy_pos` ISO `Z` rows converted. Night/day flips: 17,710 raw / 17,377 deduped all / 17,335 non-test; launch flips: 201 raw / 199 deduped. |
| Deduplicate on exact order_id | 340,249 | -3,702 | 336,547 | Removed 3,702 extra rows (3,685 non-test + 17 test; only 1,133 exact byte copies). Preferred `app` copy (0 post-normalization diffs). |
| Remove test orders | 336,547 | -900 | 335,647 | Dropped 900 unique `is_test = TRUE` rows (917 raw; all `C_TEST_QA`, GMV = ₹1.00). |
| Separate & link -R refunds | 335,647 | -10,005 | 325,642 | Joined 10,005 unique refunds (10,128 raw) onto parent delivered orders; attributed to parent timestamp (prevented 4,303 night/day and 33 launch misattributions; 36 logged on 2026-11-23). |
| Separate cancelled orders | 325,642 | -8,661 | 316,981 | Saved 8,661 unique cancelled orders (8,793 raw) separately; kept delivered only (143,255 pre-day, 0 pre-night, 144,383 post-day, 29,343 post-night). |

*Blank delivered_minutes check: all 18,921 raw blank values are on non-delivered rows (8,793 CANCELLED + 10,128 REFUNDED), with 0 blank DELIVERED rows — none dropped or imputed.*

## 3. Unit Economics (M2)
**Are night orders margin-positive?** No, not after fixed store costs (−₹21.52/order primary, though +₹48.71/order before store cost). Day orders earn +₹97.17/order.

## 4. The 12 Business Questions (M3)
| Question | Answer | SQL File |
|---|---|---|
| Q1. Delivered orders after cleaning (all 16 weeks) | 316,981 | `sql/03_questions.sql` |
| Q2. Net GMV (GMV minus refunds) by city since launch, ranked | 1. Bengaluru ₹3.21 Cr · 2. Mumbai ₹2.92 Cr · 3. Gurugram ₹1.70 Cr · 4. Hyderabad ₹1.68 Cr | `sql/03_questions.sql` |
| Q3. Share of orders since launch that are night orders (%) | 16.89% (29,343 of 173,726) | `sql/03_questions.sql` |
| Q4. Average order value (gross GMV), night vs day since launch | Night ₹475.08 · Day ₹575.30 | `sql/03_questions.sql` |
| Q5. On-time % (within promised minutes), night vs day since launch | Night 80.31% (15m promise) · Day 66.58% (10m promise) | `sql/03_questions.sql` |
| Q6. Contribution margin per order, night vs day since launch | Night −₹21.52 (+₹48.71 pre-store; −22% ref −₹24.36; full ref −₹34.44) · Day +₹97.17 | `sql/02_unit_economics.sql + sql/03_questions.sql` |
| Q7. City with the most negative contribution margin per night order | Hyderabad: −₹52.14/order (primary; −₹54.67 at −22% ref; −₹63.64 at full ref) | `sql/02_unit_economics.sql + sql/03_questions.sql` |
| Q8. Night repeat rate (≥2 delivered night orders / ≥1 since launch) | 85.72% (7,687 / 8,968 customers) | `sql/03_questions.sql` |
| Q9. Refund rate (refunded GMV as % of gross GMV), night vs day | Night 2.72% · Day 1.81% | `sql/03_questions.sql` |
| Q10. Duplicate order rows removed | 3,702 (3,685 non-test, 17 test) | `sql/03_questions.sql` |
| Q11. Raw rows with timestamps in UTC | 102,224 | `sql/03_questions.sql` |
| Q12. Night orders per assigned user (free delivery vs control) & lift | Free delivery 0.7467 (lift +14.85%) · Control 0.6501 | `sql/03_questions.sql` |

### Underlying Margin Calculation SQL (`sql/02_unit_economics.sql`, used by Q6 & Q7)
```sql
CREATE OR REPLACE TABLE fact_order_economics AS
SELECT
    o.*,
    CASE
        WHEN o.order_hour BETWEEN 0 AND 3 THEN '00-03 Night'
        WHEN o.order_hour BETWEEN 4 AND 5 THEN '04-05 Early'
        WHEN o.order_hour BETWEEN 6 AND 11 THEN '06-11 Morning'
        WHEN o.order_hour BETWEEN 12 AND 17 THEN '12-17 Afternoon'
        WHEN o.order_hour BETWEEN 18 AND 21 THEN '18-21 Evening'
        ELSE '22-23 Late Eve'
    END AS time_band,
    rc.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    0.22 * (o.gmv - o.discount) AS gross_margin_goods,
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    CASE
        WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
            THEN 2300.0 / sn.delivered_night_orders
        ELSE 0.0
    END AS allocated_night_store_cost,
    -- Variable contribution margin BEFORE night store cost
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 AS cm_before_store_primary,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 0.22 * o.refund_gmv AS cm_before_store_ref22,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 1.00 * o.refund_gmv AS cm_before_store_ref100,
    -- Full contribution margin AFTER night store cost
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_primary,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 0.22 * o.refund_gmv
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_ref22,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 - 1.00 * o.refund_gmv
        - CASE WHEN o.is_since_launch AND o.is_night AND sn.delivered_night_orders > 0
               THEN 2300.0 / sn.delivered_night_orders ELSE 0.0 END AS cm_after_store_ref100
FROM clean_orders o
JOIN dim_rider_cost rc
    ON o.order_hour = rc.hour
LEFT JOIN clean_store_nights sn
    ON o.store_id = sn.store_id
   AND o.order_date_ist = sn.night_date_ist;
```

## 5. Experiment Readout (M4)
**Plain conclusion:** End free night delivery and restore the ₹25 fee. Lift = +14.85%, total CM = −₹7.47/user (p = 0.0204), week 8 = -0.03% (no measurable lift).

## 7. AI Judgment Log (M7)
I directed this project end to end using a two-AI workflow: I set up the repo and live deployment, approved every definition (D1–D6), gated each phase, made the final phased decision, and checked the live app and PDFs directly; **Antigravity** wrote the SQL pipeline, analysis, dashboard, tests, and PDF generator; and **Claude** independently cross-checked numbers from the raw files and fresh repo clones.

### Author direction, decisions, and live checks
- **Scoped and gated the work:** Set up the public GitHub repository and Streamlit Community Cloud deployment, and ran a phase-by-phase workflow (audit -> cleaning -> M2/M3 -> M4 -> dashboard -> report -> `ui-polish` -> Bonus 4A), holding merges and pushes until checks passed.
- **Approved analytical definitions (D1–D6):** Exact `order_id` dedup (3,702), raw UTC rows (102,224), parent IST timestamp for `-R` refunds, primary + 22% / 100% refund sensitivities, and the 56-night spine (896 store-nights, excluding 23 Nov).
- **Owned the business decision:** Kept Bengaluru and Mumbai at 4 stores (no Mumbai cut), required a 2-week fee-only baseline before the 6-week 2-store trial in Gurugram and Hyderabad, and set the stop rule.
- **Checked the live deployment directly:** Opened the live Streamlit Cloud app and downloaded PDFs in the browser, caught an older report still being served after push, and re-verified the updated 12-page download after redeployment.
- **Controlled scope before deadline:** Stopped after Bonus 4A instead of adding the chat bonus, kept honest AI attribution, and removed the unfinished placeholder box rather than inventing text.

### What broke and how it was fixed
| What Went Wrong | How It Was Found | Fix |
|---|---|---|
| Arbitrary duplicate tie-break gave 17,469 night/day flips (vs 17,377 deduped all). | Second AI agreed at 17,469 due to same tie-break assumption (`decisions.md`). | Prefer `app` over `legacy_pos` deterministically in `sql/01_clean.sql`. |
| Report §3.3 showed 2-store break-even beside 4-store results (Mumbai 50.6% vs 101.2%). | Claude cross-check vs Simulator screenshots. | Recomputed at planned store counts (4/4/2/2) + `test_fresh_planned_store_breakeven_retention`. |
| City bar chart blended night and day and said every city was positive. | Stage 1 screenshot review (`756a89c`). | Split into separate grouped Night and Day bars with dynamic title. |
| Chart titles failed under filters or rounded minimums up (₹90 vs ₹89.63; +₹97+ vs ₹96.98). | Filtered check + Claude review (`427331e`). | Built titles from filtered data with exact 2-decimal minimums + tests. |
| Streamlit duplicate chart IDs across shared chart calls. | Local Streamlit run during Stage 1 (`e0454f3`). | Added unique `key` argument to `render_chart()`. |
| DuckDB exported `DECIMAL` columns into Parquet (`TypeError` in pandas). | Automated `pytest` run (`cd5a9a0`). | Explicit `CAST(... AS DOUBLE)` in export + `float64` cast in `app/metrics.py`. |

## 8. Bonus 4A: Do Night Users Order More During the Day?
- **Randomised ITT (causal):** 3.4539 vs 3.4213 day orders/user (+0.0326, 95% CI [-0.0241, +0.0905], p = 0.2752). No clear change.
- **Exact-stratum matched DiD (observational, not causal):** 8,966 night users vs 33,006 non-night users across 81/96 exact (city, pre-launch day orders) strata; pre = 3.4498, post = 3.4369 vs 3.4672, DiD = **-0.0303** (95% CI [-0.0856, +0.0249], p = 0.2821).
- **Pre-trend check (W5–W8 − W1–W4):** +0.0029 (p = 0.8960).
- **Caveat:** Customers chose whether to order at night, so unobserved changes (schedule, appetite, promotions, or life events) could differ between groups. Matching on city and pre-launch day orders cannot prove cause.

## 9. Bonus 4B & 4C: 4-Week Forecast & Safe Ask-the-Data Chat
- **Bonus 4B winner (rolling backtest MAE, 4 folds W13–W16):** **4-week weekday average** (MAE 9.951, MAPE 8.23%, 90% PI coverage 85.7%).
- **28-night forecast (23 Nov – 20 Dec 2026, PROJECTION):** **14,280** orders (today mix) vs **13,288** orders (₹25 fee restored, -6.95%).
- **Bonus 4C:** Safe allowlisted intent router (`app/ask_data.py`) calling `app/metrics.py` directly (zero LLM-written SQL/code), optional session-only BYO Gemini/OpenAI API key (never stored, capped at 15 calls/session), 8 offline presets, plain out-of-scope refusal, and 10 tested queries.
