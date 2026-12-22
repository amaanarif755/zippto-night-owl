# CFO Memo — Zippto Night Owl

**Night orders are losing money: −₹21.52 per order, −₹6.32 lakh in 8 weeks. End free night delivery.**

**To:** CFO, Zippto · **From:** Mohd Amaan Arif · **Date:** 23 Dec 2026 · **Data:** 29,343 delivered night orders, 896 store-nights (28 Sep – 22 Nov 2026)

## Evidence (Observed Data — No Projections)
- **(a) Fixed store cost turns positive orders negative.** Each night order covers its rider (₹58.00) and packaging (₹7.00), leaving **+₹48.71** before store cost — positive in all 4 cities today — but that does not pay the **₹70.23** fixed store cost per order (`₹2,300` per store-night), leaving **−₹21.52** per order.
- **(b) Free night delivery lost money and faded.** Across all 42,000 assigned users, free delivery reduced total contribution **before store cost and refunds** by **₹7.47 per user** (`p = 0.0204`, `₹364.37` vs `₹371.84`) and showed **no measurable lift in week 8** (`-0.03%`, 95% CI: `-7.1%` to `+7.5%`).
- **(c) Two cities lack order density.** Gurugram and Hyderabad get about **23 and 23 orders per store-night** (`23.4` and `22.6`) against **46 to 48 needed** to break even (`46.3` and `48.2`), driving **83.8%** of total night losses.

> **Does night delivery "build a habit"?** Night repeat rate was **88.1%** with free delivery vs **83.3%** without, but day orders did not clearly rise (`3.45` vs `3.42`, `p = 0.2752`) and the night-order lift was not measurable by week 8.

## Expected effect (PROJECTION — Not Observed Results)
Restore the **₹25 night fee in all 4 cities now**. Keep **Bengaluru and Mumbai at 4 stores** (no Mumbai store cut). Run a **2-week fee-only baseline** first so the fee effect is separated from store cuts, then trial **2 night stores in Gurugram and Hyderabad for 6 weeks**, comparing order trends with Bengaluru and Mumbai.

| City | Today (Actual, 8 wk) | Plan (PROJECTION) | Plan at full refund write-off (PROJECTION) |
|---|---:|---:|---:|
| Bengaluru (keep 4 stores) | −₹0.18 lakh | +₹0.75 lakh | −₹0.55 lakh |
| Mumbai (keep 4 stores) | −₹0.84 lakh | −₹0.06 lakh | −₹1.17 lakh |
| Hyderabad (4 → 2 stores) | −₹2.64 lakh | +₹0.47 lakh | −₹0.01 lakh |
| Gurugram (4 → 2 stores) | −₹2.65 lakh | +₹0.31 lakh | −₹0.34 lakh |
| **Total (8-week run rate)** | **−₹6.32 lakh** | **+₹1.47 lakh** | **−₹2.07 lakh** |

*Assumptions (PROJECTION):* Fee-restored demand and margin are scaled from each city's `control` group (`₹25` fee), rider cost stays `₹58`/order, and 2-store consolidation retains expected orders (untested). Under **22% refund loss**, the plan projects **+₹0.69 lakh**; over the first 8 weeks of transition (2 wks fee-only `−₹0.92 lakh` + 6 wks trial `+₹1.10 lakh`), total projection is **`+₹0.18 lakh`** (primary). Under **full refund write-off**, the plan still loses **`−₹2.07 lakh`** — far better than today's **`−₹10.11 lakh`**, but **not profitable in the worst case**.

## Stop Rule, Thin Headroom & Open Decisions
- **Stop rule:** Close night delivery in Gurugram or Hyderabad if over the 6-week trial its night margin after store cost is negative, OR if 15-minute on-time % drops more than 10 percentage points vs **that city's 2-week fee-only period**. This rule **uses the primary margin formula unless Finance confirms a different refund cost**.
- **Thin headroom:** Projected break-even at 2 stores needs **89.2%** order retention in Gurugram and **84.6%** in Hyderabad (primary). Store consolidation is untested; longer delivery radii could reduce orders, slow deliveries, or raise rider payouts.
- **Which stores to keep is still open:** Night order volumes are almost equal across the 4 stores in every city (Bengaluru `2,471–2,588`, Mumbai `2,169–2,311`, Gurugram `1,269–1,340`, Hyderabad `1,240–1,298`). Choosing which 2 stores to keep requires store location and delivery-distance data, which we do not have.
- **Scope & SLA caveats:** Eight weeks is short for long-term habits; both groups shared stores and riders; night orders promise 15 min vs day 10 min (not directly comparable); and this test measured the ₹25 fee, not whether night delivery should exist.
