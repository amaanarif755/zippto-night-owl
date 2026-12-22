# Decisions Log — Zippto Night Owl

This log records every analytical definition, cleaning decision, reason, and AI check/correction made during the project. It supports M1 (Data Quality), M7 (AI Judgment), and the Round 2 walkthrough.

---

## Approved Analytical Definitions (2026-12-22)

### D1 — Duplicate Order Row Count (Q10): **3,702**
- **Decision:** Deduplicate raw `orders.csv` by exact `order_id` *first* (before filtering test orders, cancelled orders, or refunds). Report **3,702** extra duplicate rows removed.
- **Breakdown to disclose:**
  - `3,685` non-test duplicate rows + `17` test duplicate rows (`is_test = True`).
  - By status: `3,477` DELIVERED, `123` REFUNDED, `102` CANCELLED.
  - Only `1,133` are exact byte-for-byte copies; the rest differ in raw city spelling (`1,794` pairs) and/or timestamp format/`source_system` (`1,547` `app`+`legacy_pos` pairs). After normalizing city and converting UTC → IST, **0** duplicate pairs differ on timestamp or financials.
- **Why:** Deduplicating on raw `order_id` gives one canonical row per transaction ID across every status before any business filtering. Disclosing the `17` test duplicates prevents ambiguity against a post-test-filter count (`3,685`).

### D2 — UTC Timestamp Row Count (Q11): **102,224**
- **Decision:** Report **102,224** raw rows timestamped in UTC (`source_system = 'legacy_pos'`, ISO `...Z` format, 100% 1-to-1 match with format).
- **Breakdown to disclose:** `101,970` raw non-test, `101,137` deduped all, `100,886` deduped non-test, `95,320` deduped delivered non-test.
- **Why:** Q11 explicitly asks for *"raw rows"* stamped in UTC. Converting UTC → IST (+5:30) flips **17,710** raw rows (**17,377** deduped all; **17,335** deduped non-test; **15,484** delivered) across the night/day boundary and **201** raw rows (**199** deduped all; **198** deduped non-test) across the launch boundary (`2026-09-28 00:00 IST`).
  - *Reconciliation note:* An earlier raw-order Python check reported `17,469` deduped non-test night/day flips because keeping arbitrary first row selected `legacy_pos` over `app` for some of the `1,547` cross-system duplicate pairs; `sql/01_clean.sql` deterministically prefers `app`. Post-normalization timestamps are 100% identical across every duplicate pair.

### D3 — Refund Linkage & Attribution: **Parent Order's IST Timestamp**
- **Decision:** Identify refunds by `status = 'REFUNDED'` (100% 1-to-1 with `order_id` ending in `-R` and negative `gmv`). Strip `-R` to form `base_order_id` and left-join aggregated refunds onto the parent DELIVERED order. Attribute every refund to its **parent order's** city, hour band (`night` vs `day`), week, and launch flag.
- **Why:** All `10,005` unique refunds link cleanly to non-test `DELIVERED` parent orders (`0` orphans, `0` dimension mismatches; `9,939` partial, `66` full). All `10,005` refund rows are logged *after* the parent order: **4,303** cross the night/day boundary, **33** cross the launch boundary, and **36** land on `2026-11-23` (after the 16-week order window ends). Using the refund row's own timestamp would misattribute ~43% of refunds across day/night.

### D4 — Contribution Margin & Refunds (Q6 / M2): **Primary + 2 Refund Sensitivities**
- **Decision:**
  - **Primary (Q6 official answer):** Exact `cost_sheet.json` formula:
    `Net Revenue = 0.22 * (GMV - discount) + delivery_fee`
    `Contribution Margin = Net Revenue - rider_cost - packaging_cost - allocated_night_store_cost`
  - **Sensitivity (a) — Margin loss on refunds:** Subtract `0.22 * refund_gmv` (assuming Zippto loses only the gross margin on refunded items, e.g., vendor/inventory recovery).
  - **Sensitivity (b) — Full refund loss:** Subtract `1.00 * refund_gmv` (conservative worst case: Zippto absorbs the full refunded item value).
- **Why:** `cost_sheet.json` does not state whether refunded goods are recovered or written off. Showing the official formula as primary plus both economic bounds makes the CFO decision robust regardless of refund recovery assumptions.

### D5 — Post-Launch Operating Window & Store-Night Spine: **56 Nights (2026-09-28 to 2026-11-22)**
- **Decision:** Define the post-launch operating spine as the `16` `night_enabled = True` stores × `56` operating dates (`2026-09-28` through `2026-11-22` inclusive) = **896 store-nights**.
- **Why:** All delivered orders end on `2026-11-22 23:59:33 IST` and all cancelled orders end on `2026-11-22 23:48:35 IST`. Only `36` late-arriving `REFUNDED` event logs appear on `2026-11-23`. Deriving the spine from all raw rows would fabricate `16` phantom zero-order store-nights (+₹36,800 fake cost). Across the true `896` store-nights, every store-night has `>= 10` delivered orders (`min=10, max=66, mean=32.75, zero=0`).

### D6 — Hour Band & On-Time Definitions
- **Night:** `00:00:00 <= created_at_ist < 04:00:00` (i.e. `EXTRACT(HOUR FROM created_at_ist) IN (0, 1, 2, 3)`). Everything else is **day** (hours 4–23; note 0 orders exist in hours 4–5). One delivered order sits at exact `00:00:00 IST` (`O0236845`) and belongs to **night**.
- **Since launch:** `created_at_ist >= '2026-09-28 00:00:00'` (weeks 9–16, 56 days). Pre-launch is `2026-08-03` to `2026-09-27` (weeks 1–8, 56 days).
- **On-time:** `delivered_minutes <= promised_minutes` (inclusive of exact match; `33,825` delivered orders match exactly).

---

## Cleaning Step Log
Generated by `python src/run_cleaning.py` → `data/processed/cleaning_log.csv` (verified by `pytest -v`: **10/10 passed**):

| Step | Action | Rows Before | Affected | Rows After |
|---:|---|---:|---:|---:|
| 0 | Raw `orders.csv` loaded | 340,249 | 0 | 340,249 |
| 1 | Standardize UTC→IST (`+5:30`) & city spellings (13→4) | 340,249 | 102,224 UTC / 13→4 cities | 340,249 |
| 2 | Deduplicate on exact `order_id` (prefer `app`) | 340,249 | -3,702 (3,685 non-test + 17 test) | 336,547 |
| 3 | Remove test orders (`is_test = TRUE`, `C_TEST_QA`) | 336,547 | -900 unique (917 raw) | 335,647 |
| 4 | Separate & link `-R` refunds to parent orders | 335,647 | -10,005 unique (10,128 raw) | 325,642 |
| 5 | Separate cancelled orders (keep delivered only) | 325,642 | -8,661 unique (8,793 raw) | **316,981** |

- Delivered breakdown: `143,255` pre-launch day, **`0` pre-launch night**, `144,383` post-launch day, `29,343` post-launch night.
- Store-night spine (`clean_store_nights`): **896 rows** (`16` night-enabled stores × `56` nights `2026-09-28` to `2026-11-22`, `0` zero-order store-nights).

---

## AI Judgment Log (M7)
*(Track where AI helped, how every output was verified, and specific errors/traps caught.)*

- **2026-12-22 (Audit check):** Independent Python audit caught that `2026-11-23` only holds `36` refund rows (not active night operations) and that `4,303` refund rows cross the day/night boundary relative to their parent order. Naive `MAX(created_at)` date spines and naive refund-timestamp grouping would both have produced wrong numbers.
- **2026-12-22 (M4 approved wording & baseline note):**
  - **Recommendation wording:** *"End free night delivery and restore the ₹25 fee."* (Do not blur this with whether midnight-to-4 AM stores should stay open — that is a separate unit-economics decision.)
  - **Week 8 novelty wording:** *"No measurable lift in week 8 (-0.03%, 95% CI: -7.1% to +7.5%)."* (Avoid overclaiming "vanished completely to 0%".)
  - **Baseline-adjusted check:** Primary ITT total contribution difference is **-₹7.47/user** (`p = 0.0204`). Stratifying on `pre_any_order` (which differed by +1.05 pp, `p = 0.0017`) widens the loss to **-₹10.04/user** (day-order diff drops to `+0.0062`); ANCOVA adjusting for both `pre_any_order` and `pre_orders` gives **-₹7.06/user**. Every specification points in the same direction.
- **2026-12-22 (M7 AI Judgment — shared-assumption lesson):** The first Python audit counted **17,469** night/day flips after UTC→IST conversion because it kept an arbitrary raw-order copy of each duplicate. An independent check initially agreed at **17,469** because it made the exact same `keep='first'` tie-breaking choice. When `sql/01_clean.sql` enforced a deterministic rule preferring `app` over `legacy_pos` for the `1,547` cross-system duplicate pairs, the count became **17,377** deduped all (**17,335** non-test; **17,710** raw). The IST timestamp is identical either way, so no business result changed — **lesson: two checks can agree and still share an unstated assumption.** Always check *why* two pipelines tie-break the same way.
- **2026-12-22 (M7 AI Judgment — honest attribution of M6 draft corrections):** An earlier Antigravity draft of the Gurugram/Hyderabad recommendation made three errors caught by the independent **second AI reviewer** (before writing the memo): (1) slipped an unrequested Mumbai 4→3 store cut into a `+₹2.76L` total (keeping Mumbai at 4 stores makes the projection **`+₹1.47L`/8 weeks** primary); (2) implied variable margin turned positive only *after* restoring the ₹25 fee (Gurugram `+₹47.68` and Hyderabad `+₹49.65` are already variable-margin positive before store cost *even today*); and (3) proposed changing the fee and store count simultaneously (fixed by running a **2-week fee-only baseline** first, then a **6-week 2-store trial**).
- **2026-12-22 (Final Approved Decision for M6 CFO Memo):** Restore the ₹25 night delivery fee in all 4 cities now. Keep **Bengaluru and Mumbai at 4 night stores**. After **2 weeks of fee-only baseline**, trial **2 night stores in Gurugram and Hyderabad for 6 weeks**. Close night delivery in a city if its night margin after store cost is negative over the trial, or if on-time % falls more than 10 percentage points vs baseline. Compare order trends against Bengaluru and Mumbai. All fee-restored numbers are labelled **projections**, not results; store consolidation is untested; and under full (100%) refund write-off the trial is **not** expected to break even.
