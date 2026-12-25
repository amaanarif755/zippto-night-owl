"""Generate crisp 300-DPI charts for the CFO Memo and Full Report.

Reads solely from data/processed/ single-source-of-truth outputs (and DuckDB
for exact city-level control projections). Outputs PNGs to report/assets/.
"""

from pathlib import Path
import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
ASSETS = ROOT / "report" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

# Clean executive palette matching the Streamlit dashboard
NAVY = "#0F172A"
NIGHT = "#4338CA"
DAY = "#0D9488"
LOSS = "#DC2626"
PROFIT = "#059669"
AMBER = "#D97706"
SLATE = "#64748B"
GRID = "#E2E8F0"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def fig1_margin_waterfall():
    hb = pd.read_csv(PROC / "m2_by_hour_band.csv").set_index("hour_band")
    n = hb.loc["night"]
    d = hb.loc["day"]

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.3), sharey=True)
    for ax, row, title, tot_color in [
        (axes[0], n, "Night Orders (00:00–04:00 IST) · n = 29,343", NIGHT),
        (axes[1], d, "Day Orders (04:00–24:00 IST) · n = 144,383", DAY),
    ]:
        labels = ["22% GM\n(GMV−disc)", "+Delivery\nFee", "Rider\nCost", "Pack", "Night Store\nCost", "CM / Order\n(Primary)"]
        steps = [
            row["avg_gross_margin_goods"],
            row["avg_delivery_fee"],
            -row["avg_rider_cost"],
            -row["avg_packaging_cost"],
            -row["avg_store_cost"],
            row["cm_after_store_primary"],
        ]
        bottoms, heights, colors = [], [], []
        running = 0.0
        for i, val in enumerate(steps):
            if i == len(steps) - 1:
                bottoms.append(0.0 if val >= 0 else val)
                heights.append(abs(val))
                colors.append(LOSS if val < 0 else PROFIT)
            else:
                if val >= 0:
                    bottoms.append(running)
                    heights.append(val)
                    colors.append(PROFIT)
                else:
                    bottoms.append(running + val)
                    heights.append(abs(val))
                    colors.append(LOSS)
                running += val

        xs = np.arange(len(labels))
        ax.bar(xs, heights, bottom=bottoms, color=colors, width=0.58, edgecolor="white", linewidth=0.6)
        ax.axhline(0, color=NAVY, linewidth=0.9)
        ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.6)
        ax.set_axisbelow(True)
        for i, (b, h, v) in enumerate(zip(bottoms, heights, steps)):
            y_pos = b + h + 3 if v >= 0 else b - 10
            ax.text(i, y_pos, f"{'-' if v < 0 else ''}₹{abs(v):.1f}", ha="center", va="bottom" if v >= 0 else "top",
                    fontsize=7.6, fontweight="bold" if i == 5 else "normal", color=NAVY)
        ax.set_xticks(xs)
        ax.set_xticklabels(labels, fontsize=7.6)
        ax.set_title(title, fontsize=9.2, fontweight="bold", color=NAVY, pad=10)
        if title.startswith("Night"):
            ax.annotate("Pre-store CM:\n+₹48.71/order", xy=(3.0, 48.71), xytext=(4.35, 118),
                        arrowprops=dict(arrowstyle="->", color=SLATE, lw=0.9),
                        fontsize=7.3, color=SLATE, ha="center",
                        bbox=dict(boxstyle="round,pad=0.25", fc="#F8FAFC", ec="#CBD5E1"))

    axes[0].set_ylabel("₹ per Delivered Order")
    axes[0].set_ylim(-50, 165)
    fig.suptitle("Figure 1. Unit Economics Bridge: Night vs Day Contribution Margin (Primary, Since Launch)",
                 fontsize=9.8, fontweight="bold", color=NAVY, y=1.01)
    fig.tight_layout()
    fig.savefig(ASSETS / "fig1_margin_waterfall.png", dpi=260, bbox_inches="tight")
    plt.close(fig)


def fig2_city_breakeven():
    df = pd.read_csv(PROC / "m2_by_city_hour_band.csv")
    df = df[df["hour_band"] == "night"].sort_values("actual_orders_per_store_night", ascending=False)

    fig, ax = plt.subplots(figsize=(8.6, 3.2))
    x = np.arange(len(df))
    w = 0.21
    b1 = ax.bar(x - 1.5 * w, df["actual_orders_per_store_night"], w, label="Actual (Today)", color=NIGHT)
    b2 = ax.bar(x - 0.5 * w, df["breakeven_orders_primary"], w, label="BE: Primary (no ref)", color=AMBER)
    b3 = ax.bar(x + 0.5 * w, df["breakeven_orders_ref22"], w, label="BE: −22% Refund", color="#EA580C")
    b4 = ax.bar(x + 1.5 * w, df["breakeven_orders_ref100"], w, label="BE: −100% Refund", color=LOSS)

    for bars in (b1, b2, b3, b4):
        for bar in bars:
            val = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, val + 1.1, f"{val:.1f}",
                    ha="center", va="bottom", fontsize=7.0, color=NAVY)

    ax.set_xticks(x)
    ax.set_xticklabels(
        [f"{r.city}\n(CM: {'−' if r.cm_after_store_primary < 0 else ''}₹{abs(r.cm_after_store_primary):.2f}/ord)" for r in df.itertuples()],
        fontsize=8.2,
    )
    ax.set_ylabel("Orders per Store-Night")
    ax.set_ylim(0, 80)
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.01), frameon=False, fontsize=7.8)
    fig.suptitle("Figure 2. Night Store Density: Actual vs Break-Even Orders per Store-Night (896 Store-Nights)",
                 fontsize=9.6, fontweight="bold", color=NAVY, y=1.03)
    fig.tight_layout()
    fig.savefig(ASSETS / "fig2_city_breakeven.png", dpi=260, bbox_inches="tight")
    plt.close(fig)


def fig3_novelty_decay():
    wk = pd.read_csv(PROC / "m4_weekly_novelty.csv")
    x = wk["post_week_num"].to_numpy()
    y = wk["lift_pct"].to_numpy()
    yerr = np.vstack([y - wk["lift_ci_low"].to_numpy(), wk["lift_ci_high"].to_numpy() - y])

    fig, ax = plt.subplots(figsize=(8.6, 3.15))
    ax.axhline(0, color=LOSS, linestyle="--", linewidth=1.1, zorder=1)
    ax.errorbar(x, y, yerr=yerr, fmt="o-", color=NIGHT, ecolor="#6366F1", elinewidth=1.6,
                capsize=4, markersize=6.5, linewidth=2.3, zorder=3, label="Observed Lift % (95% bootstrap CI)")

    # OLS trend line
    z = np.polyfit(x, y, 1)
    ax.plot(x, np.polyval(z, x), linestyle=":", color=SLATE, linewidth=1.5, zorder=2,
            label=f"Linear trend ({z[0]:.2f} pp/week, p = 0.0022)")

    for xi, yi in zip(x, y):
        offset = 12 if xi not in (1, 2) else 10
        lbl = f"{yi:+.2f}%" if abs(yi) < 0.1 else f"{yi:+.1f}%"
        ax.annotate(lbl, (xi, yi), textcoords="offset points", xytext=(0, offset),
                    ha="center", fontsize=7.2, fontweight="bold", color=NAVY)

    ax.annotate("No measurable lift in W8\n(95% CI: −7.1% to +7.5%)", xy=(8, y[-1]),
                xytext=(6.2, -19), arrowprops=dict(arrowstyle="->", color=LOSS, lw=1.0),
                fontsize=7.3, color=LOSS, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.25", fc="#FEF2F2", ec="#FECACA"))

    ax.set_xticks(x)
    ax.set_xticklabels([f"W{int(r.post_week_num)}\n({r.dates.split(' - ')[0]})" for r in wk.itertuples()], fontsize=7.5)
    ax.set_ylabel("Night Orders Lift vs Control (%)")
    ax.set_ylim(-26, 56)
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="upper right", frameon=False, fontsize=7.8)
    fig.suptitle("Figure 3. Novelty Decay: Weekly Free-Delivery Lift in Night Orders per Assigned User (n = 42,000)",
                 fontsize=9.6, fontweight="bold", color=NAVY, y=1.02)
    fig.tight_layout()
    fig.savefig(ASSETS / "fig3_novelty_decay.png", dpi=260, bbox_inches="tight")
    plt.close(fig)


def fig4_projection_scenarios():
    con = duckdb.connect(str(PROC / "zippto_clean.duckdb"), read_only=True)
    try:
        df = con.execute("""
            WITH u AS (SELECT city, COUNT(*) AS tot_u FROM exp_user_post GROUP BY city),
            c AS (
                SELECT city, COUNT(*) AS cu,
                       SUM(night_cm_primary) AS cm_p,
                       SUM(night_cm_ref22) AS cm_22,
                       SUM(night_cm_ref100) AS cm_100
                FROM exp_user_post WHERE experiment_group='control' GROUP BY city
            ),
            t AS (
                SELECT city, SUM(cm_after_store_primary) AS today_p
                FROM fact_order_economics WHERE is_since_launch AND is_night GROUP BY city
            )
            SELECT u.city,
                   t.today_p / 1e5 AS today_l,
                   (c.cm_p / c.cu * u.tot_u - 4*56*2300.0) / 1e5 AS fb4_l,
                   (c.cm_p / c.cu * u.tot_u - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0) / 1e5 AS plan_p_l,
                   (c.cm_100 / c.cu * u.tot_u - (CASE WHEN u.city IN ('Bengaluru','Mumbai') THEN 4 ELSE 2 END)*56*2300.0) / 1e5 AS plan_100_l
            FROM u JOIN c USING(city) JOIN t USING(city)
            ORDER BY today_l DESC
        """).df()
    finally:
        con.close()

    fig, ax = plt.subplots(figsize=(8.6, 3.15))
    x = np.arange(len(df))
    w = 0.20
    b1 = ax.bar(x - 1.5 * w, df["today_l"], w, label="Today (Actual, 16 st)", color=SLATE)
    b2 = ax.bar(x - 0.5 * w, df["fb4_l"], w, label="Fee-Only Baseline (Proj., 4 st each)", color=AMBER)
    b3 = ax.bar(x + 0.5 * w, df["plan_p_l"], w, label="Plan 4/4/2/2 (Proj., Primary)", color=PROFIT)
    b4 = ax.bar(x + 1.5 * w, df["plan_100_l"], w, label="Plan 4/4/2/2 (Proj., −100% Ref)", color=LOSS)

    for bars in (b1, b2, b3, b4):
        for bar in bars:
            v = bar.get_height()
            va = "bottom" if v >= 0 else "top"
            pad = 0.08 if v >= 0 else -0.08
            ax.text(bar.get_x() + bar.get_width() / 2, v + pad, f"{v:+.2f}",
                    ha="center", va=va, fontsize=6.9, color=NAVY)

    ax.axhline(0, color=NAVY, linewidth=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(
        ["Bengaluru\n(4 → 4 st)", "Mumbai\n(4 → 4 st)", "Hyderabad\n(4 → 2 st trial)", "Gurugram\n(4 → 2 st trial)"],
        fontsize=8.1,
    )
    ax.set_ylabel("8-Week Night CM (₹ Lakh)")
    ax.set_ylim(-3.3, 1.85)
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.01), frameon=False, fontsize=7.1)
    fig.suptitle("Figure 4. Actual vs Projected 8-Week Night Margin (₹ Lakh) — No Mumbai Store Cut",
                 fontsize=9.6, fontweight="bold", color=NAVY, y=1.03)
    fig.tight_layout()
    fig.savefig(ASSETS / "fig4_projection_scenarios.png", dpi=260, bbox_inches="tight")
    plt.close(fig)


def fig5_forecast_4b():
    import json
    b4b = json.loads((PROC / "bonus_4b_summary.json").read_text(encoding="utf-8"))
    fc = pd.read_csv(PROC / "bonus_4b_forecast.csv")
    sn = pd.read_parquet(PROC / "dashboard_store_nights.parquet")
    sn["date"] = pd.to_datetime(sn["night_date_ist"])
    fc["date"] = pd.to_datetime(fc["date"])

    hist = sn.groupby("date", as_index=False)["delivered_night_orders"].sum().sort_values("date").tail(28)
    f = fc.groupby("date", as_index=False)[["today_pred", "fee25_pred"]].sum().sort_values("date")
    sig = float(b4b["overall_total_resid_std"])
    lo90 = np.clip(f["today_pred"].to_numpy() - 1.64485 * sig, 0.0, None)
    hi90 = f["today_pred"].to_numpy() + 1.64485 * sig
    be_today = sum(float(c["be_ord_per_sn_today"]) * 4.0 for c in b4b["city_summary"])
    be_plan = sum(float(c["be_ord_per_sn_fee25"]) * int(c["planned_stores"]) for c in b4b["city_summary"])

    fig, ax = plt.subplots(figsize=(8.6, 3.05))
    ax.fill_between(f["date"], lo90, hi90, color="#3730A3", alpha=0.13, label="90% range (today mix)")
    ax.plot(hist["date"], hist["delivered_night_orders"], color=NAVY, linewidth=1.7, marker="o", markersize=2.8, label="Actual (W13–W16)")
    ax.plot(f["date"], f["today_pred"], color="#3730A3", linewidth=1.9, linestyle="--", label="Forecast: today fee mix")
    ax.plot(f["date"], f["fee25_pred"], color=PROFIT, linewidth=2.0, label="Forecast: ₹25 fee restored (PROJ.)")
    ax.axhline(be_today, color=LOSS, linestyle=":", linewidth=1.2, label=f"4-st BE (today mix): {be_today:.0f}/d")
    ax.axhline(be_plan, color=PROFIT, linestyle="-.", linewidth=1.1, label=f"4/4/2/2 plan BE (₹25): {be_plan:.0f}/d")
    ax.axvline(pd.Timestamp("2026-11-22 12:00:00"), color=SLATE, linestyle=":", linewidth=1.0)
    ax.set_ylabel("Night Orders / Day")
    ax.set_ylim(0, max(float(hist["delivered_night_orders"].max()), float(hi90.max()), be_today) * 1.16)
    ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.02), frameon=False, fontsize=7.0)
    fig.autofmt_xdate(rotation=0, ha="center")
    fig.suptitle(
        f"Figure 5. Bonus 4B: 4-Week Night Demand Forecast — Winner: {b4b['winner_label']} (23 Nov – 20 Dec 2026)",
        fontsize=9.5, fontweight="bold", color=NAVY, y=1.03,
    )
    fig.tight_layout()
    fig.savefig(ASSETS / "fig5_forecast_4b.png", dpi=260, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    fig1_margin_waterfall()
    fig2_city_breakeven()
    fig3_novelty_decay()
    fig4_projection_scenarios()
    if (PROC / "bonus_4b_summary.json").exists():
        fig5_forecast_4b()
        print("Generated 5 charts in", ASSETS)
    else:
        print("Generated 4 charts in", ASSETS)
