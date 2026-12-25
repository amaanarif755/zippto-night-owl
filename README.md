# Zippto Night Owl

**Are late-night grocery orders (00:00–04:00 IST) making or losing money — and does waiving the ₹25 delivery fee build a habit?**

| Deliverable | Link |
| :--- | :--- |
| **Live Dashboard** *(5 tabs, no login required)* | [zippto-night-owl-amaan.streamlit.app](https://zippto-night-owl-amaan.streamlit.app/) |
| **Full Report (13-page PDF)** | [report/zippto_night_owl_report.pdf](report/zippto_night_owl_report.pdf) |
| **Executive CFO Memo (1-page PDF)** | [report/cfo_memo.pdf](report/cfo_memo.pdf) |

> **Sleeping app note:** Streamlit Community Cloud puts idle apps to sleep after 12 hours without traffic. If you see a sleeping screen, click **"Yes, get this app back up!"** and wait a few seconds for it to load.

---

## The Answer in 3 Lines

> **1.** Night orders lose **−₹21.52 per order** (**−₹6.32 lakh** over 8 weeks): each order earns **+₹48.71** before fixed store cost, which does not cover the **₹70.23** store-night share (`₹2,300` × `896` store-nights).  
> **2.** The free-delivery experiment raised night orders **+14.85%** overall, but lost **−₹7.47 per assigned user** before store cost and refunds (`p = 0.0204`), did not clearly lift day orders (`p = 0.2752`), and showed **no measurable lift in week 8** (`−0.03%`, 95% CI: `−7.1%` to `+7.5%`).  
> **3.** **Decision:** End free night delivery and restore the **₹25 fee** in all 4 cities now, run a **2-week fee-only baseline** at 4 stores per city, then trial **2 night stores** each in Gurugram and Hyderabad for 6 weeks while keeping Bengaluru and Mumbai at 4.

---

## CFO vs Growth — Settled With Data

| Stakeholder Claim | What the Cleaned Data Shows | Verdict |
| :--- | :--- | :--- |
| **CFO:** *"Nights burn cash."* | **True after fixed store cost** (`−₹21.52/order`, `−₹6.32 lakh` in 8 weeks; `−₹10.11 lakh` under full refund write-off). However, **every city is positive before store cost** (`+₹48.71/order` overall). It is a **store-density problem**, not a variable-cost problem. | **Partially confirmed** *(density, not unit cost)* |
| **Growth:** *"Free delivery builds a habit."* | Night repeat rate was higher (`88.11%` vs `83.26%`), yet free delivery did **not** clearly add new night buyers (`21.53%` vs `21.18%`, `p = 0.3773`), day orders did **not** clearly rise (`+0.0326/user`, `p = 0.2752`), and lift faded from `+36.6%` in week 1 to **`−0.03%` in week 8**. | **Not supported** *(novelty fades)* |

---

## Dashboard Preview

Every mandatory view runs live without `data/raw/` or `.duckdb` — powered by compact pre-aggregated Parquet files committed in `data/processed/`, with fixed store cost pre-allocated per order *before* filtering.

### Decision Tab *(30-second executive readout)*
![Zippto Night Owl Decision Tab](report/assets/dash_decision.png)

### Dashboard Tab *(inline filters, Executive Pulse, 6 KPIs, night vs day margin bridges)*
![Zippto Night Owl Dashboard Tab](report/assets/dash_economics.png)

### Break-Even Simulator Tab *(result-first projections with tested ₹25 / ₹0 fee arms)*
![Zippto Night Owl Simulator Tab](report/assets/dash_simulator.png)

---

## Key Metrics at a Glance *(Since Launch: 28 Sep – 22 Nov 2026)*

| Delivered Orders (16 wk) | Post-Launch Net GMV | Night Margin / Order | Store-Night BE Hit | Free-Delivery Effect | Delivery Speed (`P50 / P90`) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **316,981** | **₹9.51 Cr** | **−₹21.52** *(primary)* | **124 / 896** (`13.8%`) | **−₹7.47 / user** | Night: **13.0m / 17.0m** *(15m prom.)* |
| `29,343` night · `144,383` day | `₹1.36 Cr` night · `₹8.16 Cr` day | `+₹48.71` pre-store · `−₹70.23` store | `0 / 224` in Gur & Hyd | `+14.85%` ord · `−0.03%` W8 | Day: **9.0m / 14.0m** *(10m prom.)* |

*Note:* Night and day delivery promises differ (**100%** of night orders promise **15 min**; **100%** of day orders promise **10 min**), so on-time percentages (`80.31%` vs `66.58%`) are **not** apples-to-apples speed comparisons. Take rate (`net rev ÷ gross GMV`) is `23.94%` at night vs `24.16%` by day; contribution margin as % of gross GMV is **`−4.53%`** at night vs **`+16.89%`** by day.

---

## Unit Economics & The Store-Density Trap

Zippto opened **4 night-enabled dark stores in every city** (16 total; 12 others are day-only), even though Gurugram (`7,527`) and Hyderabad (`7,458`) have **roughly half the customer base** of Bengaluru (`14,374`) and Mumbai (`12,641`). That structural mismatch drives **83.8%** of all night losses:

| City | Customers | Night Orders | Orders / Store-Night | Break-Even / Store-Night | Nights Hitting BE | Pre-Store CM / Order | Post-Store CM (Primary) | Post-Store CM (Full Refund) | 8-Wk Actual (Primary) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Bengaluru** | 14,374 | 10,070 | 45.0 | 46.6 | 96 / 224 (`42.9%`) | +₹49.39 | **−₹1.77** | −₹15.06 | −₹0.18 lakh |
| **Mumbai** | 12,641 | 8,973 | 40.1 | 47.9 | 28 / 224 (`12.5%`) | +₹48.01 | **−₹9.41** | −₹22.73 | −₹0.84 lakh |
| **Gurugram** | 7,527 | 5,239 | 23.4 | 48.2 | **0 / 224** (`0.0%`) | +₹47.68 | **−₹50.65** | −₹63.53 | −₹2.65 lakh |
| **Hyderabad** | 7,458 | 5,061 | 22.6 | 46.3 | **0 / 224** (`0.0%`) | +₹49.65 | **−₹52.14** | −₹63.64 | −₹2.64 lakh |
| **All night** | **42,000** | **29,343** | **32.7** | **47.2** | **124 / 896** (`13.8%`) | **+₹48.71** | **−₹21.52** | **−₹34.44** | **−₹6.32 lakh** |

*Store-night maturity tiers (`896` total):* `421` sub-scale (`<30` orders), `184` ramping (`30–39`), `167` near break-even (`40` to BE), and `124` profitable (`≥BE`). **All 16 stores** sit below break-even on average across the 56-night window. Day orders (`144,383`) carry no night store cost and earn **+₹97.17/order** primary (`+₹94.88` at 22% refund; `+₹86.76` at full refund), earning at least **+₹89.63** in every active day hour (`22:00` min) and **+₹96.98** in every city (Bengaluru min).

---

## Recommended Plan & Stop Rule `PROJECTION`

1. **Restore the ₹25 night fee in all 4 cities now.** *(Fee-only across 4 stores per city still projects **−₹3.68 lakh** / 8 weeks.)*
2. **Run a 2-week fee-only baseline** with every city at 4 night stores so the fee effect is isolated from store cuts.
3. **Trial 2 night stores each in Gurugram and Hyderabad for 6 weeks.** Keep **Bengaluru and Mumbai at 4 stores** *(no Mumbai store cut)* and compare order trends across cities.

| Scenario (8-Week Night Run Rate) | Primary *(cost_sheet.json)* | −22% Refund Loss | −100% Full Refund Write-Off |
| :--- | ---: | ---: | ---: |
| **Today (actual, 8 wk)** | **−₹6.32 lakh** | −₹7.15 lakh | −₹10.11 lakh |
| **Fee only, 4 stores each** `PROJECTION` | −₹3.68 lakh | — | — |
| **Recommended 4/4/2/2 plan** `PROJECTION` | **+₹1.47 lakh** | **+₹0.69 lakh** | **−₹2.07 lakh** |

*City breakdown of 4/4/2/2 plan (primary):* Bengaluru **+₹0.75 lakh**, Mumbai **−₹0.06 lakh**, Hyderabad **+₹0.47 lakh**, Gurugram **+₹0.31 lakh**. Over the first 8-week transition (`2 wk` fee-only + `6 wk` trial), projected primary total is **+₹0.18 lakh**.

**Planned-store break-even retention (`PROJECTION`, % of control-arm orders required):**

| City | Planned Stores | No Refund Cost | 22% Refund | Full Refund | Note |
| :--- | :---: | ---: | ---: | ---: | :--- |
| Bengaluru | 4 | 87.2% | 91.7% | 112.1% | Breaks even on primary |
| **Mumbai** | 4 | **101.2%** | **106.3%** | **129.4%** | **Does not break even in this projection** — reassess after 2-week baseline |
| Gurugram | 2 | 89.2% | 93.9% | 115.1% | Thin headroom (consolidation untested) |
| Hyderabad | 2 | 84.6% | 87.7% | 100.3% | Thin headroom (consolidation untested) |

> **Stop rule:** Close night delivery in a trial city (Gurugram or Hyderabad) if night margin after store cost stays **negative** over the 6-week trial, **or** if 15-minute on-time delivery drops **>10 percentage points** below that city's 2-week fee-only baseline. Uses the primary margin formula unless Finance confirms a different refund cost.

---

## The 12 Business Questions (M3)

Every answer is computed directly from cleaned DuckDB tables built by [sql/01_clean.sql](sql/01_clean.sql) and [sql/02_unit_economics.sql](sql/02_unit_economics.sql). Full SQL text also lives inside `Answers and data` on the live app and in [data/processed/m3_answers.json](data/processed/m3_answers.json).

| # | Question | Verified Answer | SQL |
| :---: | :--- | :--- | :--- |
| Q1 | Delivered orders after cleaning (all 16 weeks) | **316,981** | [03_questions.sql](sql/03_questions.sql) |
| Q2 | Net GMV (GMV − refunds) by city since launch, ranked | **1.** Bengaluru **₹3.21 Cr** · **2.** Mumbai **₹2.92 Cr** · **3.** Gurugram **₹1.70 Cr** · **4.** Hyderabad **₹1.68 Cr** | [03_questions.sql](sql/03_questions.sql) |
| Q3 | Share of orders since launch that are night orders | **16.89%** (`29,343 / 173,726`) | [03_questions.sql](sql/03_questions.sql) |
| Q4 | Average order value (gross GMV), night vs day | Night **₹475.08** · Day **₹575.30** | [03_questions.sql](sql/03_questions.sql) |
| Q5 | On-time % (within promise), night vs day | Night **80.31%** *(15m promise)* · Day **66.58%** *(10m promise)* | [03_questions.sql](sql/03_questions.sql) |
| Q6 | Contribution margin per order, night vs day | Night **−₹21.52** *(+₹48.71 pre-store; −₹24.36 at 22% ref; −₹34.44 at full ref)* · Day **+₹97.17** | [02_unit_economics.sql](sql/02_unit_economics.sql) |
| Q7 | City with most negative CM per night order | **Hyderabad (−₹52.14)** *(Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77)* | [02_unit_economics.sql](sql/02_unit_economics.sql) |
| Q8 | Night repeat rate (≥2 night orders since launch) | **85.72%** (`7,687 / 8,968`; control `83.26%`, free delivery `88.11%`) | [03_questions.sql](sql/03_questions.sql) |
| Q9 | Refund rate (refunded GMV % of gross GMV) | Night **2.72%** · Day **1.81%** | [03_questions.sql](sql/03_questions.sql) |
| Q10 | Duplicate order rows removed | **3,702** *(`3,685` non-test + `17` test; only `1,133` exact copies)* | [01_clean.sql](sql/01_clean.sql) |
| Q11 | Raw rows with timestamps stamped in UTC | **102,224** *(`legacy_pos` ISO `...Z` format)* | [01_clean.sql](sql/01_clean.sql) |
| Q12 | Night orders per assigned user & % lift | Free delivery **0.7467** vs Control **0.6501** (**+14.85%** lift, `p < 0.0001`) | [04_experiment.sql](sql/04_experiment.sql) |

---

## Data Quality & Cleaning Funnel (M1)

| Step | Issue / Transformation | Rows Before | Rows Affected | Rows After | Fix Applied |
| :---: | :--- | ---: | ---: | ---: | :--- |
| 0 | Raw `orders.csv` loaded | 340,249 | 0 | 340,249 | Immutable read-only CSV load (`data/raw/` never modified) |
| 1 | Mixed UTC & IST timestamps (`legacy_pos`) | 340,249 | **102,224** raw UTC | 340,249 | Added `+5:30` (`INTERVAL 330 MINUTE`) → `17,377` deduped night/day flips, `199` launch flips |
| 1b | 13 raw city spellings *(incl. trailing spaces)* | 340,249 | **102,359** raw rows | 340,249 | `LOWER(TRIM(city))` mapped 13 spellings → 4 canonical names (`0` unknown) |
| 2 | Duplicate `order_id` rows *(mostly non-exact)* | 340,249 | **−3,702** | 336,547 | Deterministic `ROW_NUMBER()` preferring `app` over `legacy_pos` (`1,547` cross-system pairs) |
| 3 | QA test orders (`is_test = TRUE`) | 336,547 | **−900** unique *(917 raw)* | 335,647 | Dropped `C_TEST_QA` (`GMV = ₹1.00`); `17` duplicate copies already removed in Step 2 |
| 4 | Negative `-R` refund rows | 335,647 | **−10,005** unique *(10,128 raw)* | 325,642 | Stripped `-R` and linked to parent order's IST timestamp *(prevented `4,303` night/day & `33` launch flips)* |
| 5 | Cancelled orders *(keep delivered only)* | 325,642 | **−8,661** unique *(8,793 raw)* | **316,981** | Saved separately; `0` pre-launch night orders, `144,383` post-day, `29,343` post-night |

<details>
<summary><b>More data-audit details (blank delivery times, 896 store-nights, 13 city spellings)</b></summary>

- **Blank `delivered_minutes`:** All `18,921` raw blank rows belong to `CANCELLED` (`8,793`) or `REFUNDED` (`10,128`) records — **0** `DELIVERED` orders were blank.
- **Store-night spine = `896` (not `912`):** `16` night-enabled stores × `56` nights (`28 Sep – 22 Nov 2026`). `23 Nov` held only `36` late refund logs and zero orders; excluding it avoided inventing `16` fake zero-order store-nights (`+₹36,800` fake cost). Every store-night has `10–66` orders (mean `32.75`, `0` zero-order nights).
- **13 raw city spellings mapped:** `Bengaluru` (`80,300`), `'bengaluru '` (`11,624`), `Bangalore` (`11,578`), `BLR` (`11,501`); `Mumbai` (`72,839`), `Bombay` (`15,687`), `mumbai` (`15,577`); `Gurugram` (`42,640`), `Gurgaon` (`9,228`), `gurugram` (`9,088`); `Hyderabad` (`42,111`), `'hyderabad '` (`9,041`), `Hyd` (`9,035`).
- **Promotions:** None (`280,899`), `SAVE15` (`53,726`), `NIGHT15` (`5,624` — balanced across night arms: `18.25%` control vs `18.01%` free delivery).

</details>

---

## Experiment Readout (M4) & Bonus 4A Daytime Spillover

Assigned on `28 Sep 2026`: **`21,098` `free_delivery`** vs **`20,902` `control`** (`42,000` users — zero-order users kept in the denominator for unbiased **Intention-to-Treat**). CIs use user-level multinomial bootstrap (`B = 5,000`, `seed = 42`).

- **Randomisation checks:** SRM `p = 0.3389`, city mix `p = 0.4925`. Baseline `pre_any_order` differed `+1.05 pp` (`p = 0.0017`) and signup tenure `+2.95 d` (`p = 0.0088`). Stratifying on `pre_any_order` **widens** the margin loss from `−₹7.47` to **`−₹10.04/user`** (ANCOVA gives `−₹7.06/user`).
- **Scope note:** This test measures **`₹0` vs `₹25` delivery fee** — it does **not** test whether midnight-to-4 AM delivery itself should exist.

| Metric *(per assigned user, 8 weeks)* | Control (`₹25`) | Free Delivery (`₹0`) | Diff (95% CI) | Lift | p-value |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Night conversion (`≥1` order) | 21.18% | 21.53% | +0.35 pp `[−0.41, +1.13]` | +1.67% | 0.3773 |
| **Night orders** *(Q12)* | **0.6501** | **0.7467** | **+0.0966** `[+0.0668, +0.1257]` | **+14.85%** | **<0.0001** |
| Day orders *(causal ITT)* | 3.4213 | 3.4539 | +0.0326 `[−0.0241, +0.0905]` | +0.95% | 0.2752 |
| Total orders | 4.0714 | 4.2006 | +0.1292 `[+0.0651, +0.1968]` | +3.17% | 0.0001 |
| Night CM *(pre-store, pre-refund)* | ₹40.30 | ₹27.82 | −₹12.48 `[−₹14.13, −₹10.79]` | −30.96% | <0.0001 |
| **Total CM** *(pre-store, pre-refund)* | **₹371.84** | **₹364.37** | **−₹7.47** `[−₹13.67, −₹1.16]` | **−2.01%** | **0.0204** |

<details>
<summary><b>Week-by-week novelty decay (W1–W8), conditional AOV, exploratory cities & Bonus 4A</b></summary>

| Post-Launch Week | Dates | Control | Free Delivery | Lift vs Control (95% CI) | p-value |
| :---: | :--- | ---: | ---: | ---: | ---: |
| W1 | 28 Sep – 04 Oct | 0.0794 | 0.1084 | **+36.57%** `[+26.9%, +47.1%]` | <0.0001 |
| W2 | 05 Oct – 11 Oct | 0.0789 | 0.1003 | **+27.19%** `[+18.6%, +36.4%]` | <0.0001 |
| W3 | 12 Oct – 18 Oct | 0.0851 | 0.0954 | +12.05% `[+3.9%, +20.6%]` | 0.0023 |
| W4 | 19 Oct – 25 Oct | 0.0790 | 0.0904 | +14.42% `[+6.3%, +23.2%]` | 0.0004 |
| W5 | 26 Oct – 01 Nov | 0.0801 | 0.0883 | +10.19% `[+2.5%, +18.8%]` | 0.0112 |
| W6 | 02 Nov – 08 Nov | 0.0815 | 0.0917 | +12.51% `[+4.7%, +21.1%]` | 0.0017 |
| W7 | 09 Nov – 15 Nov | 0.0819 | 0.0880 | +7.47% `[−0.5%, +15.7%]` | 0.0620 |
| **W8** | **16 Nov – 22 Nov** | **0.0843** | **0.0842** | **−0.03%** `[−7.1%, +7.5%]` | **0.9940** |

*Pooled phases:* `W1–W2`: **+31.9%** → `W3–W7`: **+11.3%** → `W8`: **−0.03%** (diff `−0.00002`, linear slope `−4.26 pp/wk`, `p = 0.0022`).  
*Conditional Night AOV (ordering users only, selection caveat):* `₹475.54` vs `₹474.54` (`+₹0.99`, `p = 0.7037`).  
*Exploratory city lifts (Holm-adjusted):* Bengaluru `+10.7%` (`p = 0.0114`), Gurugram `+21.9%` (`p = 0.0004`), Hyderabad `+10.5%` (`p = 0.0558`), Mumbai `+18.1%` (`p = 0.0001`).

**Bonus 4A — Do night users order more during the day?**
- **Causal (randomised ITT):** `+0.0326` day orders/user (`95% CI: [−0.0241, +0.0905]`, `p = 0.2752`).
- **Observational (exact-stratum matched DiD on `city × pre_day_orders`, 81/96 strata, 8,966 of 8,968 = 99.98% night users matched):** `−0.0303` (`95% CI: [−0.0856, +0.0249]`, `p = 0.2821`), flat pre-trend `+0.0029` (`p = 0.8960`). Because users chose to order at night, matching cannot prove causality.

</details>

---

## Bonus 4B & 4C — Forecast & Safe "Ask the Data" Chat

- **Bonus 4B — 4-Week Night Demand Forecast (`23 Nov – 20 Dec 2026`, `Simulator → 4-week forecast (4B)`):**
  - Compared 3 models via **expanding-window rolling-origin backtests** (4 folds, W13–W16, 112 out-of-sample city-day predictions per model — never random splits).
  - **Winner by lowest pooled MAE:** **`4-week weekday average`** (**`9.951`** ord/city-day MAE, **`8.23%`** MAPE), beating `Linear trend + weekday` (`10.350`) and `Seasonal naive` (`11.464`).
  - **28-night forecast (`PROJECTION`):** **`14,280`** orders (`510.0`/night) at today's fee mix, or **`13,288`** orders (`474.6`/night, **`−6.95%`**) with the `₹25` fee restored. At planned `4/4/2/2` stores under `₹25` fee, Bengaluru (`41.0` vs BE `37.2`), Gurugram (`41.4` vs `37.7`, untested), and Hyderabad (`41.6` vs `36.4`, untested) clear break-even, while **Mumbai sits `1.0` order/store-night short (`36.1` vs `37.1`)**.
  - *Limits:* 8 weeks of history, novelty fading, no holiday/weather calendar.
- **Bonus 4C — Safe "Ask the Data" Chat (`Answers and data → Ask the data (4C)`):**
  - Implemented in [app/ask_data.py](app/ask_data.py) with **zero DuckDB, zero `eval`/`exec`, and zero LLM-written SQL/code**.
  - Every query maps strictly to a **13-metric JSON allowlist** calling `app/metrics.py` directly, displays `Metric`, `Filters`, `Source`, and `Mode` under every answer, and plainly refuses out-of-scope prompts.
  - **Works 100% offline** via 8 preset buttons + deterministic local router. Judges can **optionally connect their own API key** via an **Auto-detect dropdown** covering **Gemini** (`gemini-2.5-flash`), **OpenAI** (`gpt-4o-mini`), **Claude** (`claude-haiku-4-5`), **Groq** (`llama-3.3-70b-versatile`), **OpenRouter**, **DeepSeek**, **Mistral**, or any **Custom** HTTPS OpenAI-compatible URL — masked session-only field, editable model override, never logged/saved/committed, capped at `15` calls/session.

![Bonus 4B 4-Week Night Demand Forecast](report/assets/dash_forecast_4b.png)

![Bonus 4C Safe Ask the Data Chat](report/assets/dash_ask_4c.png)

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["data/raw/*.csv + cost_sheet.json<br/>(immutable, gitignored)"] --> B["sql/01_clean.sql<br/>src/run_cleaning.py"]
    B --> C["zippto_clean.duckdb<br/>316,981 orders · 896 store-nights"]
    C --> D["sql/02_unit_economics.sql<br/>sql/03_questions.sql<br/>src/run_m2_m3.py"]
    C --> E["sql/04_experiment.sql<br/>analysis/experiment.py"]
    C --> F["analysis/bonus_4a_spillover.py<br/>analysis/bonus_4b_forecast.py"]
    D --> G["src/export_dashboard_data.py<br/>Parquet (~5 MB) + CSV/JSON"]
    E --> G
    F --> G
    G --> H["app/streamlit_app.py + ask_data.py<br/>5-tab live dashboard + 4B/4C<br/>(no raw data / no DuckDB)"]
    D --> I["src/build_report.py<br/>1-p CFO Memo + 13-p Report PDF"]
    E --> I
    F --> I
    A -. "fresh-from-raw checks<br/>(:memory: DuckDB)" .-> J["tests/<br/>63 pytest checks"]
```

---

## What Broke & How It Was Fixed (M7 AI Judgment)

This project used a directed two-AI workflow: **I** scoped the audit, approved definitions (`D1–D6`), gated each branch/merge, rejected an unrequested Mumbai store cut, chose the phased `4/4/2/2` plan, and checked the live app and PDFs directly; **Antigravity** wrote the SQL, Python analysis, Streamlit app, tests, and PDF builder; and **Claude** independently cross-checked outputs from the raw files and fresh repo clones.

| What Went Wrong | How It Was Found | Fix Applied |
| :--- | :--- | :--- |
| Initial audits both reported **17,469** UTC night/day flips *(shared `keep='first'` tie-break)* | Comparing initial Python audits against deterministic SQL | Enforced `app`-first `ROW_NUMBER()` in [01_clean.sql](sql/01_clean.sql) → **17,377** deduped flips (`17,335` non-test; `17,710` raw). *Lesson: two AIs can agree and share an unstated assumption.* |
| Report §3.3 showed **2-store** break-even retention beside **4-store** results *(Mumbai printed `50.6%`)* | Claude cross-checked Report PDF against Simulator screenshots | Fixed to planned store counts (`4/4/2/2`) → Mumbai **`101.2%`**; added `test_fresh_planned_store_breakeven_retention`. |
| Earlier memo draft cut Mumbai `4→3` (`+₹2.76L`) & skipped 2-week baseline | Independent strategy review | Rejected Mumbai cut (`+₹1.47L` actual 4/4/2/2), clarified pre-store margin is already positive, added 2-week baseline. |
| Blended Night/Day city chart claimed every city was positive | Visual screenshot review on `ui-polish` | Split into separate Night & Day bars with dynamic titles showing exact 2-decimal minimums (`at least +₹96.98`). |
| Chart titles rounded minimums upward (`₹90+` when `22:00` earned `₹89.63`) & Streamlit Cloud served a cached older PDF | Screenshot review & live browser download check | Dynamic exact-minimum titles + `mtime_ns`-keyed `read_pdf_fresh()` cache + unique `key=`s on charts and buttons. |
| DuckDB returned `DECIMAL` columns into pandas | Automated `pytest` checks | Cast exported numeric columns explicitly to `DOUBLE` in [export_dashboard_data.py](src/export_dashboard_data.py). |

---

## What We Do Not Know & Key Limitations

- **Which 2 stores to keep in Gurugram and Hyderabad:** Night order volumes are nearly identical across stores within every city (Bengaluru `2,471–2,588`, Mumbai `2,169–2,311`, Gurugram `1,269–1,340`, Hyderabad `1,240–1,298`). Choosing which stores to close requires **store location and delivery-distance data**, which are not in this dataset.
- **Untested store consolidation:** Cutting stores from 4 to 2 assumes retained orders and unchanged `₹58` rider costs; longer delivery radii could hurt both volume and 15-minute on-time %.
- **Short horizon & interference:** Eight weeks cannot rule out longer-term habits or holiday effects. Both experiment arms shared the same 16 stores and 240 riders (`60`/city), creating potential spillover/congestion effects.
- **Refund cost basis unconfirmed:** Under full 100% refund write-off, even the `4/4/2/2` plan projects **−₹2.07 lakh** / 8 weeks (vs `−₹10.11 lakh` today). Finance must confirm whether refunded goods are recovered or written off.
- **Mumbai margin is thin:** At 4 stores with the ₹25 fee restored, Mumbai projects **−₹0.06 lakh** (`101.2%` retention needed) — reassess after the 2-week fee-only baseline.

---

## Reproduce Locally & Repository Map

### 1. Run the Dashboard Only *(no raw data needed)*
```bash
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

### 2. Rebuild Everything From Raw Data *(full pipeline + PDFs + tests)*
1. Download [zippto_night_owl_v1.1.zip](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) and unzip into `data/raw/` *(gitignored — never commit raw files)*.
2. Install optional PDF/chart rebuild tools (`pymupdf`, `matplotlib`) and run:
   ```bash
   pip install -r requirements.txt
   pip install pymupdf matplotlib   # only needed for PDF rebuilds & test_verified_numbers.py
   python src/run_cleaning.py
   python src/run_m2_m3.py
   python analysis/experiment.py
   python analysis/bonus_4a_spillover.py
   python analysis/bonus_4b_forecast.py
   python src/export_dashboard_data.py
   python src/generate_report_charts.py
   python src/build_report.py       # uses headless Chrome/Edge
   pytest -v                        # 63 passed
   ```

<details>
<summary><b>Repository Map</b></summary>

```text
zippto-night-owl/
├── .streamlit/config.toml         # Shared light-theme palette (#3730A3 indigo, #F8FAFC page)
├── sql/
│   ├── 01_clean.sql               # Single source of truth cleaning (D1–D6) + 896 store-night spine
│   ├── 02_unit_economics.sql      # Margin build-up + 22% / 100% refund sensitivities + rollups
│   ├── 03_questions.sql           # Answers Q1–Q12 from clean tables
│   └── 04_experiment.sql          # 42,000-user ITT tables (zero-order users retained)
├── analysis/
│   ├── experiment.py              # Balance, Welch t / z, B=5,000 bootstrap, novelty, Holm cities
│   ├── bonus_4a_spillover.py      # Bonus 4A: randomised ITT vs exact-stratum matched DiD
│   └── bonus_4b_forecast.py       # Bonus 4B: rolling-backtest 4-week night demand forecast
├── src/
│   ├── run_cleaning.py            # Builds DuckDB + cleaning_log.csv + Parquets
│   ├── run_m2_m3.py               # Exports m2_*.csv + m3_answers.json
│   ├── export_dashboard_data.py   # Exports compact Parquet (DOUBLE casts, pre-allocated store cost)
│   ├── generate_report_charts.py  # Matplotlib charts (fig1–fig5) for PDF report
│   └── build_report.py            # Generates CFO memo (1 p) + full report (13 p) in MD/HTML/PDF
├── app/
│   ├── metrics.py                 # Pure pandas KPIs, filters, Indian formatting, simulator engine
│   ├── charts.py                  # Shared Plotly theme + all charts (no dual axes / pies / 3D)
│   ├── ask_data.py                # Bonus 4C: allowlisted router + Auto-detect BYO key (no SQL/code)
│   └── streamlit_app.py           # 5-tab UI: Decision, Dashboard, Experiment, Simulator, Answers
├── data/processed/                # Compact committed outputs (NO raw data, NO .duckdb)
├── report/                        # CFO memo & full report (MD/HTML/PDF) + PNG previews
├── tests/                         # 63 pytest checks across 9 modules (incl. fresh-from-raw DuckDB)
├── decisions.md                   # Definitions D1–D6, cleaning log, and AI judgment history
└── requirements.txt               # Exact pinned dependencies for Streamlit Cloud
```

</details>

### Test Suite — `63` Checks Across `9` Modules
`test_cleaning.py` (10) · `test_m2_m3.py` (6) · `test_experiment.py` (6) · `test_dashboard.py` (15) · `test_simulator.py` (5) · `test_verified_numbers.py` (8, recomputes metrics fresh from `data/raw/` in `:memory:` DuckDB + guards README numbers) · `test_bonus_4a.py` (3) · `test_exec_pulse.py` (2) · `test_bonus_4b_4c.py` (8, incl. 10-question 4C suite, provider auto-detect + HTTPS guard, AST safety, redaction, and 4B backtest checks).
