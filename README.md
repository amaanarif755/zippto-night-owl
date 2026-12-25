# Zippto Night Owl — Round 2 Data Analyst Build

**Answer in 3 lines:**
Night orders (00:00–04:00 IST) lose **₹21.52 per order** (**−₹6.32 lakh** over 8 weeks): each order earns **+₹48.71** before store cost, which does not cover the **₹70.23** store-night share.
The free-delivery experiment raised night orders **+14.85%** overall, but lost **−₹7.47 per assigned user** (before store cost and refunds, p = 0.0204) and showed **no measurable lift in week 8** (−0.03%, 95% CI: −7.1% to +7.5%).
**Recommendation:** End free night delivery and restore the ₹25 fee across all 4 cities, run a 2-week fee-only baseline at 4 stores each, then trial 2 night stores each in Gurugram and Hyderabad for 6 weeks (Bengaluru and Mumbai stay at 4).

---

## Links
- **Live Dashboard:** [zippto-night-owl-amaan.streamlit.app](https://zippto-night-owl-amaan.streamlit.app/)
- **Full Report (PDF):** [report/zippto_night_owl_report.pdf](https://github.com/amaanarif755/zippto-night-owl/blob/main/report/zippto_night_owl_report.pdf)
- **1-Page CFO Memo (PDF):** [report/cfo_memo.pdf](https://github.com/amaanarif755/zippto-night-owl/blob/main/report/cfo_memo.pdf)

> **If the dashboard is asleep, click "Yes, get this app back up!" and wait for it to load.**
> (Streamlit Community Cloud puts idle apps to sleep after 12 hours without traffic.)

## Dashboard Previews

![Decision Tab](report/assets/dash_decision.png)

![Dashboard Economics Tab](report/assets/dash_economics.png)

## Pipeline Architecture

```mermaid
flowchart LR
    A["data/raw/*.csv & cost_sheet.json\n(immutable, gitignored)"] --> B["sql/01_clean.sql\nsrc/run_cleaning.py"]
    B --> C["data/processed/zippto_clean.duckdb\nclean_orders & 896 store-nights"]
    C --> D["sql/02_unit_economics.sql\nsql/03_questions.sql\nsrc/run_m2_m3.py"]
    C --> E["sql/04_experiment.sql\nanalysis/experiment.py"]
    C --> F["analysis/bonus_4a_spillover.py\n(Bonus 4A: ITT + matched DiD)"]
    D --> G["src/export_dashboard_data.py\ncommitted Parquet & CSV/JSON"]
    E --> G
    F --> G
    G --> H["app/streamlit_app.py\n5-tab live dashboard"]
    D --> I["src/build_report.py\nCFO Memo & Full Report PDFs"]
    E --> I
    F --> I
    A -. "independent fresh-from-raw checks" .-> J["tests/ (52 pytest checks)"]
```

## Key Verified Numbers
- **Delivered orders (all 16 weeks):** 316,981 (29,343 night orders since 28 Sep 2026)
- **Cleaning traps resolved:** 3,702 duplicate rows removed by `order_id` (only 1,133 exact copies); 102,224 raw UTC rows (`legacy_pos`); 102,359 raw city-spelling variants standardized; 917 raw test rows excluded; 10,005 unique refunds linked to parent order's IST timestamp
- **Unit economics (since launch):** Night **−₹21.52/order** (+₹48.71 pre-store, −₹70.23 store share) vs Day **+₹97.17/order**; 8-week night result **−₹6.32 lakh** primary (**−₹10.11 lakh** full refund)
- **Experiment (42,000 assigned users):** Night orders/user +14.85% (p < 0.0001), total margin before store cost & refunds **−₹7.47/user** (p = 0.0204), week 8 lift **−0.03%** (95% CI: −7.1% to +7.5%)
- **Day-order spillover (Bonus 4A):** Randomised ITT **+0.0326** day orders/user (95% CI: [−0.0241, +0.0905], p = 0.2752); observational exact-stratum matched DiD **−0.0303** (95% CI: [−0.0856, +0.0249], p = 0.2821)
- **Recommended 4/4/2/2 plan (PROJECTION):** **+₹1.47 lakh** primary, **+₹0.69 lakh** (22% refund), **−₹2.07 lakh** (full refund) — store consolidation is untested and Mumbai does not break even at 4 stores (101.2% retention needed)

## Project Structure
- `data/raw/` — Raw dataset files (never edited, gitignored)
- `data/processed/` — Committed dashboard Parquet/CSV/JSON outputs (no raw data or `.duckdb` committed)
- `sql/` — Single source of truth SQL (`01_clean.sql` through `04_experiment.sql`)
- `analysis/` — Experiment readout (`experiment.py`) and Bonus 4A daytime spillover (`bonus_4a_spillover.py`)
- `src/` — Pipeline runners, Parquet export, chart generation, and report PDF builder
- `app/` — 5-tab Streamlit dashboard (`Decision`, `Dashboard`, `Experiment`, `Simulator`, `Answers and data`)
- `report/` — 1-page CFO memo and full report (Markdown, HTML, PDF) + charts
- `tests/` — **52 automated `pytest` tests** (cleaning, reconciliation, experiment, simulator, fresh-from-raw verification, dashboard, Bonus 4A)
- `decisions.md` — Analytical definitions (D1–D6), cleaning log, and AI judgment log

## Setup & Reproduce (Local)
1. Clone this repository and install the pinned dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Download [zippto_night_owl_v1.1.zip](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) and unzip all files into `data/raw/` (gitignored — never commit raw files).
3. Run the full pipeline, **Bonus 4A**, report build, tests, and dashboard:
   ```bash
   python src/run_cleaning.py
   python src/run_m2_m3.py
   python analysis/experiment.py
   python analysis/bonus_4a_spillover.py
   python src/export_dashboard_data.py
   python src/build_report.py
   pytest -v
   streamlit run app/streamlit_app.py
   ```

*(Running the Streamlit app alone only needs the small committed files in `data/processed/` — `data/raw/` and `.duckdb` are only required to rebuild outputs from scratch and run the full **52-test** suite.)*

## Test Coverage
`pytest -v` runs **52 tests** across 7 modules (`test_cleaning.py`, `test_m2_m3.py`, `test_experiment.py`, `test_dashboard.py`, `test_simulator.py`, `test_verified_numbers.py`, `test_bonus_4a.py`), including fresh-from-raw DuckDB checks that verify headline counts, margins, repeat rates, experiment lift, 8-week projections, and planned-store break-even retention without reading saved JSON/CSV outputs.
