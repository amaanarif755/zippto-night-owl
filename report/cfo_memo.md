# CFO Memo — Zippto Night Owl (Midnight–4 AM Delivery)

**To:** CFO, Zippto  
**From:** Mohd Amaan Arif, Data Analytics  
**Date:** 22 December 2026  
**Subject:** End Free Night Delivery Immediately; Run Phased 2-Store Trial in Gurugram & Hyderabad  

---

## Decision

**End free night delivery and restore the ₹25 night fee in all 4 cities immediately. Keep Bengaluru and Mumbai at 4 night-enabled stores. After a 2-week fee-only baseline, trial 2 night-enabled stores in Gurugram and Hyderabad for 6 weeks.**

- **Why sequence it (2 wk fee-only → 6 wk 2-store trial)?** Changing the fee and store count together would hide which change caused any order drop. The 2-week baseline isolates the fee effect first; **Bengaluru and Mumbai (unchanged at 4 stores)** serve as trend benchmarks during the 6-week trial.
- **Hard stop rule:** Close night delivery in Gurugram or Hyderabad if, over the 6-week trial, its **(a)** night contribution margin after store cost is **negative**, OR **(b)** 15-minute on-time % drops **more than 10 percentage points** vs baseline (currently ~80%).

---

## Three Pieces of Evidence

1. **Night orders are already variable-margin positive before store cost — fixed store density drives the loss.**  
   Across `29,343` cleaned delivered night orders (`896` store-nights, `28 Sep – 22 Nov 2026`), variable margin before store cost is **`+₹48.71/order` overall** — positive in every city *even without restoring the ₹25 fee* (Bengaluru `+₹49.39`, Mumbai `+₹48.01`, Gurugram `+₹47.68`, Hyderabad `+₹49.65`). Spreading the `₹2,300`/store-night fixed cost (`₹70.23/order`) flips night margin to **`-₹21.52/order`** primary (`-₹24.36` at -22% refund; `-₹34.44` at -100% refund), losing **`-₹6.32 lakh` in 8 weeks** (`-₹7.15L` / `-₹10.11L` with refunds). **Gurugram (`-₹2.65L`) and Hyderabad (`-₹2.64L`) generate 83.8% of total night losses** because they average `23.4` and `22.6` orders/store-night vs `46.3–48.2` needed to break even.

2. **Free night delivery lost money, did not clearly build habit, and showed no measurable lift by week 8.**  
   Across all `42,000` assigned users (including zero-order users), the experiment produced `+14.85%` more night orders (`0.650 → 0.747/user`), **no clear gain in new night customers** (`21.18% → 21.53%`, `p = 0.377`) or **day orders** (`3.42 → 3.45`, `p = 0.275`), and **`-₹7.47/user` lower total contribution** (`₹364.37` vs `₹371.84`, `p = 0.020`; `-₹10.04/user` stratified on baseline activity `pre_any_order`, `-₹7.06/user` adjusting for both `pre_any_order` and `pre_orders`). The lift decayed **`-4.26 pp/week` (`p = 0.0022`)**, from `+36.6%` in week 1 to **no measurable lift in week 8 (`-0.03%`, 95% CI: `-7.1%` to `+7.5%`)**.

  3. **Phased 4/4/2/2 projection turns night positive on primary margin — but leaves thin headroom.**  
     Restoring `₹25` alone keeps 4 stores profitable in Bengaluru (`+₹0.75L`) and near breakeven in Mumbai (`-₹0.06L`). Consolidating **only Gurugram & Hyderabad** to 2 stores projects **`+₹1.47L` / 8 weeks** primary (**`+₹0.69L`** at -22% refund). **Under full (100%) refund write-off, the plan still loses `-₹2.07L` (not profitable in the worst case), though that is vastly better than today's `-₹10.11L` on the same basis.**

| City (Plan) | Actual 8-Wk (Today, Primary) | **PROJECTION:** Fee-Only, 4 St | **PROJECTION:** Plan (4/4/2/2, Primary) | **PROJECTION:** Plan (-22% Ref) | **PROJECTION:** Plan (-100% Ref) | Retention to BE (2 St, Primary) |
|---|---:|---:|---:|---:|---:|---:|
| **Bengaluru** (4 → 4 st) | -₹0.18L | +₹0.75L | **+₹0.75L** | +₹0.47L | -₹0.55L | 43.6% |
| **Mumbai** (4 → 4 st) | -₹0.84L | -₹0.06L | **-₹0.06L** | -₹0.31L | -₹1.17L | 50.6% |
| **Hyderabad** (4 → 2 st trial) | -₹2.64L | -₹2.11L | **+₹0.47L** | +₹0.36L | **-₹0.01L** | **84.6%** |
| **Gurugram** (4 → 2 st trial) | -₹2.65L | -₹2.27L | **+₹0.31L** | +₹0.17L | **-₹0.34L** | **89.2%** |
| **Total (8-Wk Run Rate)** | **-₹6.32L** | **-₹3.68L** | **+₹1.47L** | **+₹0.69L** | **-₹2.07L** | — |

*Transition cost over the first 8 weeks (2 wks fee-only `-₹0.92L` + 6 wks 4/4/2/2 trial `+₹1.10L`): **~`+₹0.18L` projected** (primary).*

---

## Key Risks & What Could Break This Plan

- **Store consolidation is untested:** Projections assume closing 2 dark stores per trial city keeps **≥89.2% (Gurugram) / ≥84.6% (Hyderabad)** of expected fee-paying orders and keeps rider cost at **₹58/order**. Longer delivery radii could lower conversion, raise rider cost, and hurt on-time %.
- **Full refund write-off breaks profitability:** **Under 100% refund write-off, the entire 4/4/2/2 plan still loses `-₹2.07L`/8 wks** (Hyderabad `-₹0.01L`, needs `100.4%` retention; Gurugram `-₹0.34L`, needs `115.1%`) — far better than today's **`-₹10.11L`** on the same basis, but **not profitable in the worst case**. Finance must confirm actual vendor/inventory recovery rates before week 6.
- **Experiment limits:** Eight weeks is short for long-term habit effects; both arms shared stores and riders (possible spillover); night vs day on-time % cannot be compared directly (**15 min night promise vs 10 min day promise**); and this experiment tested the **₹25 fee**, not night delivery's existence.
- **Mumbai watch item:** Even with the ₹25 fee restored at 4 stores, Mumbai is projected near breakeven (**`-₹0.06L` primary / `-₹0.31L` at -22% ref**); re-evaluate separately after the baseline period rather than cutting prematurely.
