"""M4: Experiment Readout — Free Night Delivery vs Control.

Reuses single-source-of-truth DuckDB tables created by sql/01..04.sql.
All confidence intervals use user-level bootstrap (B = 5,000, fixed seed = 42),
preserving within-user correlation for both ITT metrics and conditional AOV.
"""

from pathlib import Path
import json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "zippto_clean.duckdb"
SQL_M4 = ROOT / "sql" / "04_experiment.sql"
OUT_DIR = ROOT / "data" / "processed"

SEED = 42
B_BOOT = 5000
CHUNK_SIZE = 250  # low RAM, fast vectorized matrix multiply

WEEK_LABELS = {
    1: "28 Sep - 04 Oct",
    2: "05 Oct - 11 Oct",
    3: "12 Oct - 18 Oct",
    4: "19 Oct - 25 Oct",
    5: "26 Oct - 01 Nov",
    6: "02 Nov - 08 Nov",
    7: "09 Nov - 15 Nov",
    8: "16 Nov - 22 Nov",
}


def bootstrap_means(M: np.ndarray, B: int, rng: np.random.Generator) -> np.ndarray:
    """User-level multinomial bootstrap of column means.

    Returns array of shape (B, M.shape[1]). Exact joint resampling across columns
    (so differences, ratios, and cluster-bootstrapped AOVs share each draw).
    """
    n, k = M.shape
    M = np.asarray(M, dtype=np.float64)
    p = np.full(n, 1.0 / n, dtype=np.float64)
    out = np.empty((B, k), dtype=np.float64)
    for start in range(0, B, CHUNK_SIZE):
        sz = min(CHUNK_SIZE, B - start)
        W = rng.multinomial(n, p, size=sz).astype(np.float64) / n
        out[start : start + sz] = W @ M
    return out


def two_prop_z_pvalue(k_t: float, n_t: int, k_c: float, n_c: int) -> float:
    p_pool = (k_t + k_c) / (n_t + n_c)
    se = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_t + 1.0 / n_c))
    if se == 0:
        return 1.0
    z = (k_t / n_t - k_c / n_c) / se
    return float(2.0 * stats.norm.sf(abs(z)))


def holm_adjust(pvals: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values."""
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvals[idx])
        running_max = max(running_max, val)
        adj[idx] = running_max
    return [float(x) for x in adj]


def ci_and_boot_p(draws: np.ndarray) -> tuple[float, float, float]:
    lo, hi = np.percentile(draws, [2.5, 97.5])
    p_pos = np.mean(draws >= 0.0)
    p_neg = np.mean(draws <= 0.0)
    p_boot = float(min(1.0, 2.0 * min(p_pos, p_neg)))
    return float(lo), float(hi), p_boot


def compare_columns(
    df_c: pd.DataFrame,
    df_t: pd.DataFrame,
    specs: list[tuple[str, str, bool]],
    rng: np.random.Generator,
    B: int = B_BOOT,
) -> list[dict]:
    """Compare continuous/binary user-level columns between treatment and control.

    specs: list of (column_name, label, is_proportion).
    """
    cols = [s[0] for s in specs]
    bc = bootstrap_means(df_c[cols].to_numpy(dtype=np.float64), B, rng)
    bt = bootstrap_means(df_t[cols].to_numpy(dtype=np.float64), B, rng)
    n_c, n_t = len(df_c), len(df_t)

    rows = []
    for j, (col, label, is_prop) in enumerate(specs):
        xc = df_c[col].to_numpy(dtype=np.float64)
        xt = df_t[col].to_numpy(dtype=np.float64)
        mc, mt = float(xc.mean()), float(xt.mean())
        diff = mt - mc
        diff_draws = bt[:, j] - bc[:, j]
        ci_lo, ci_hi, p_boot = ci_and_boot_p(diff_draws)

        if is_prop:
            p_stat = two_prop_z_pvalue(float(xt.sum()), n_t, float(xc.sum()), n_c)
            test_name = "two_prop_z"
        else:
            p_stat = float(stats.ttest_ind(xt, xc, equal_var=False).pvalue)
            test_name = "welch_t"

        if mc != 0:
            lift_pct = 100.0 * (mt / mc - 1.0)
            lift_draws = 100.0 * (bt[:, j] / bc[:, j] - 1.0)
            lift_lo, lift_hi = [float(v) for v in np.percentile(lift_draws, [2.5, 97.5])]
        else:
            lift_pct = lift_lo = lift_hi = np.nan

        rows.append({
            "metric": col,
            "label": label,
            "n_control": n_c,
            "n_treat": n_t,
            "control_mean": mc,
            "treat_mean": mt,
            "diff": diff,
            "ci_low": ci_lo,
            "ci_high": ci_hi,
            "lift_pct": float(lift_pct),
            "lift_ci_low": lift_lo,
            "lift_ci_high": lift_hi,
            "test_used": test_name,
            "p_value": p_stat,
            "p_bootstrap": p_boot,
        })
    return rows


def cluster_aov_compare(
    df_c: pd.DataFrame,
    df_t: pd.DataFrame,
    gmv_col: str,
    cnt_col: str,
    label: str,
    rng: np.random.Generator,
    B: int = B_BOOT,
) -> dict:
    """User-cluster bootstrap for order-level AOV (conditional on users who ordered)."""
    sc = df_c[df_c[cnt_col] > 0][[gmv_col, cnt_col]].to_numpy(dtype=np.float64)
    st = df_t[df_t[cnt_col] > 0][[gmv_col, cnt_col]].to_numpy(dtype=np.float64)

    bc = bootstrap_means(sc, B, rng)
    bt = bootstrap_means(st, B, rng)
    aov_c_draws = bc[:, 0] / bc[:, 1]
    aov_t_draws = bt[:, 0] / bt[:, 1]
    diff_draws = aov_t_draws - aov_c_draws

    aov_c = float(sc[:, 0].sum() / sc[:, 1].sum())
    aov_t = float(st[:, 0].sum() / st[:, 1].sum())
    diff = aov_t - aov_c
    ci_lo, ci_hi, p_boot = ci_and_boot_p(diff_draws)

    # Also compute delta-method / user-level ratio Welch check p-value via bootstrap SE z-test
    se_boot = float(np.std(diff_draws, ddof=1))
    p_z_boot = float(2.0 * stats.norm.sf(abs(diff / se_boot))) if se_boot > 0 else 1.0

    # Lift %
    lift_pct = 100.0 * (aov_t / aov_c - 1.0)
    lift_lo, lift_hi = [float(v) for v in np.percentile(100.0 * (aov_t_draws / aov_c_draws - 1.0), [2.5, 97.5])]

    return {
        "segment": label,
        "users_control_ordering": int(len(sc)),
        "users_treat_ordering": int(len(st)),
        "orders_control": int(sc[:, 1].sum()),
        "orders_treat": int(st[:, 1].sum()),
        "control_aov": aov_c,
        "treat_aov": aov_t,
        "diff": diff,
        "ci_low": ci_lo,
        "ci_high": ci_hi,
        "lift_pct": float(lift_pct),
        "lift_ci_low": lift_lo,
        "lift_ci_high": lift_hi,
        "p_value_cluster_z": p_z_boot,
        "p_bootstrap": p_boot,
        "note": "Post-treatment, conditional on users who placed >=1 order (selection caveat).",
    }


def run_experiment() -> dict:
    rng = np.random.default_rng(SEED)
    con = duckdb.connect(str(DB_PATH))
    try:
        con.execute(SQL_M4.read_text(encoding="utf-8"))

        pre_df = con.execute("SELECT * FROM exp_user_pre ORDER BY customer_id").df()
        post_df = con.execute("SELECT * FROM exp_user_post ORDER BY customer_id").df()
        wk_df = con.execute("SELECT * FROM exp_user_week ORDER BY post_week_num, customer_id").df()
        sla_df = con.execute("SELECT * FROM exp_sla_summary").df()
    finally:
        con.close()

    pre_c = pre_df[pre_df["experiment_group"] == "control"].reset_index(drop=True)
    pre_t = pre_df[pre_df["experiment_group"] == "free_delivery"].reset_index(drop=True)
    post_c = post_df[post_df["experiment_group"] == "control"].reset_index(drop=True)
    post_t = post_df[post_df["experiment_group"] == "free_delivery"].reset_index(drop=True)

    # ------------------------------------------------------------------
    # 1. Randomisation checks (SRM, city mix, pre-launch behavior, AOV)
    # ------------------------------------------------------------------
    n_c, n_t = len(pre_c), len(pre_t)
    srm_chi2, srm_p = stats.chisquare([n_t, n_c], f_exp=[(n_t + n_c) / 2, (n_t + n_c) / 2])

    city_ct = pd.crosstab(pre_df["city"], pre_df["experiment_group"])
    city_chi2, city_p, city_dof, _ = stats.chi2_contingency(city_ct)

    pre_specs = [
        ("pre_any_order", "Pre-launch any order % (W1-W8)", True),
        ("pre_orders", "Pre-launch orders per assigned user", False),
        ("pre_gmv", "Pre-launch gross GMV per assigned user (INR)", False),
        ("pre_cm", "Pre-launch CM per assigned user (INR)", False),
        ("signup_days_from_min", "Signup tenure (days from earliest)", False),
    ]
    pre_balance = compare_columns(pre_c, pre_t, pre_specs, rng)
    pre_aov = cluster_aov_compare(
        pre_c, pre_t, "pre_gmv", "pre_orders", "Pre-launch AOV (W1-W8, ordering users)", rng
    )

    city_mix_rows = []
    for city in sorted(pre_df["city"].unique()):
        cc = int(city_ct.loc[city, "control"])
        tt = int(city_ct.loc[city, "free_delivery"])
        city_mix_rows.append({
            "city": city,
            "control_users": cc,
            "control_pct": round(100.0 * cc / n_c, 3),
            "treat_users": tt,
            "treat_pct": round(100.0 * tt / n_t, 3),
            "diff_pp": round(100.0 * (tt / n_t - cc / n_c), 3),
        })

    # ------------------------------------------------------------------
    # 2. Primary ITT outcomes (all 42,000 assigned users, weeks 9-16)
    # ------------------------------------------------------------------
    itt_specs = [
        ("night_converted", "Night conversion (>=1 night order)", True),
        ("night_orders", "Night orders per assigned user", False),
        ("day_orders", "Day orders per assigned user", False),
        ("total_orders", "Total orders per assigned user", False),
        ("night_cm_primary", "Night CM pre-store & pre-refund per user (INR)", False),
        ("day_cm_primary", "Day CM pre-refund per user (INR)", False),
        ("total_cm_primary", "Total CM pre-store & pre-refund per user (INR)", False),
        ("night_cm_ref22", "Night CM pre-store, -22% refund per user (INR)", False),
        ("total_cm_ref22", "Total CM pre-store, -22% refund per user (INR)", False),
        ("night_cm_ref100", "Night CM pre-store, -100% refund per user (INR)", False),
        ("total_cm_ref100", "Total CM pre-store, -100% refund per user (INR)", False),
        ("night_delivery_fee", "Night delivery fee collected per user (INR)", False),
        ("night_discount", "Night discount given per user (INR)", False),
        ("night_promo_orders", "Night NIGHT15 promo orders per user", False),
    ]
    itt_results = compare_columns(post_c, post_t, itt_specs, rng)

    # ------------------------------------------------------------------
    # 3. Post-selection AOV (SEPARATELY, users who ordered only)
    # ------------------------------------------------------------------
    aov_results = [
        cluster_aov_compare(post_c, post_t, "night_gmv", "night_orders", "Night AOV (post-launch)", rng),
        cluster_aov_compare(post_c, post_t, "day_gmv", "day_orders", "Day AOV (post-launch)", rng),
        cluster_aov_compare(post_c, post_t, "total_gmv", "total_orders", "Overall AOV (post-launch)", rng),
    ]

    # ------------------------------------------------------------------
    # 4. Weekly novelty check (Post-launch W1-W8 / Dataset W9-W16)
    # ------------------------------------------------------------------
    weekly_rows = []
    for pw in range(1, 9):
        sub_c = wk_df[(wk_df["post_week_num"] == pw) & (wk_df["experiment_group"] == "control")]
        sub_t = wk_df[(wk_df["post_week_num"] == pw) & (wk_df["experiment_group"] == "free_delivery")]
        res = compare_columns(
            sub_c, sub_t,
            [
                ("night_orders", f"W{pw} night orders/user", False),
                ("night_converted", f"W{pw} night conversion", True),
                ("new_night_user", f"W{pw} first-time night user", True),
                ("repeat_night_user", f"W{pw} repeat night user", True),
                ("night_cm_primary", f"W{pw} night CM pre-store/user", False),
            ],
            rng,
        )
        no = res[0]
        nc = res[1]
        nu = res[2]
        ru = res[3]
        cm = res[4]
        weekly_rows.append({
            "post_week_num": pw,
            "dataset_week_num": pw + 8,
            "dates": WEEK_LABELS[pw],
            "ctrl_night_orders_pu": no["control_mean"],
            "treat_night_orders_pu": no["treat_mean"],
            "diff": no["diff"],
            "ci_low": no["ci_low"],
            "ci_high": no["ci_high"],
            "lift_pct": no["lift_pct"],
            "lift_ci_low": no["lift_ci_low"],
            "lift_ci_high": no["lift_ci_high"],
            "p_value": no["p_value"],
            "p_bootstrap": no["p_bootstrap"],
            "ctrl_night_conv": nc["control_mean"],
            "treat_night_conv": nc["treat_mean"],
            "ctrl_new_night_rate": nu["control_mean"],
            "treat_new_night_rate": nu["treat_mean"],
            "ctrl_repeat_night_rate": ru["control_mean"],
            "treat_repeat_night_rate": ru["treat_mean"],
            "cm_diff": cm["diff"],
        })

    # Formal novelty decay check: OLS linear slope of weekly lift % + user-level W1-W2 vs W3-W7 vs W8
    xs = np.array([r["post_week_num"] for r in weekly_rows], dtype=np.float64)
    ys = np.array([r["lift_pct"] for r in weekly_rows], dtype=np.float64)
    slope_res = stats.linregress(xs, ys)

    phase_rows = []
    for label, wks in [("W1-W2 (early)", [1, 2]), ("W3-W7 (mid)", [3, 4, 5, 6, 7]), ("W8 (final)", [8])]:
        p_sub = (
            wk_df[wk_df["post_week_num"].isin(wks)]
            .groupby(["customer_id", "experiment_group"], as_index=False)["night_orders"]
            .sum()
        )
        p_sub["night_orders_per_wk"] = p_sub["night_orders"] / len(wks)
        pc = p_sub[p_sub["experiment_group"] == "control"]
        pt = p_sub[p_sub["experiment_group"] == "free_delivery"]
        r = compare_columns(pc, pt, [("night_orders_per_wk", label, False)], rng)[0]
        r["weeks"] = label
        phase_rows.append(r)

    # ------------------------------------------------------------------
    # 5. Exploratory city subgroup results (with Holm-adjusted p-values)
    # ------------------------------------------------------------------
    city_rows = []
    city_order_pvals = []
    city_cm_pvals = []
    for city in sorted(post_df["city"].unique()):
        sc = post_c[post_c["city"] == city]
        st = post_t[post_t["city"] == city]
        res = compare_columns(
            sc, st,
            [
                ("night_converted", "night_converted", True),
                ("night_orders", "night_orders", False),
                ("day_orders", "day_orders", False),
                ("night_cm_primary", "night_cm_primary", False),
                ("total_cm_primary", "total_cm_primary", False),
            ],
            rng,
        )
        d = {r["metric"]: r for r in res}
        city_order_pvals.append(d["night_orders"]["p_value"])
        city_cm_pvals.append(d["total_cm_primary"]["p_value"])
        city_rows.append({
            "city": city,
            "subgroup_status": "EXPLORATORY",
            "n_control": int(len(sc)),
            "n_treat": int(len(st)),
            "ctrl_night_conv": d["night_converted"]["control_mean"],
            "treat_night_conv": d["night_converted"]["treat_mean"],
            "conv_diff_pp": 100.0 * d["night_converted"]["diff"],
            "conv_p": d["night_converted"]["p_value"],
            "ctrl_night_orders_pu": d["night_orders"]["control_mean"],
            "treat_night_orders_pu": d["night_orders"]["treat_mean"],
            "night_orders_diff": d["night_orders"]["diff"],
            "night_orders_ci_low": d["night_orders"]["ci_low"],
            "night_orders_ci_high": d["night_orders"]["ci_high"],
            "night_orders_lift_pct": d["night_orders"]["lift_pct"],
            "night_orders_lift_ci_low": d["night_orders"]["lift_ci_low"],
            "night_orders_lift_ci_high": d["night_orders"]["lift_ci_high"],
            "night_orders_p_raw": d["night_orders"]["p_value"],
            "ctrl_day_orders_pu": d["day_orders"]["control_mean"],
            "treat_day_orders_pu": d["day_orders"]["treat_mean"],
            "day_orders_diff": d["day_orders"]["diff"],
            "day_orders_p_raw": d["day_orders"]["p_value"],
            "ctrl_night_cm_pu": d["night_cm_primary"]["control_mean"],
            "treat_night_cm_pu": d["night_cm_primary"]["treat_mean"],
            "night_cm_diff": d["night_cm_primary"]["diff"],
            "night_cm_ci_low": d["night_cm_primary"]["ci_low"],
            "night_cm_ci_high": d["night_cm_primary"]["ci_high"],
            "night_cm_p_raw": d["night_cm_primary"]["p_value"],
            "ctrl_total_cm_pu": d["total_cm_primary"]["control_mean"],
            "treat_total_cm_pu": d["total_cm_primary"]["treat_mean"],
            "total_cm_diff": d["total_cm_primary"]["diff"],
            "total_cm_ci_low": d["total_cm_primary"]["ci_low"],
            "total_cm_ci_high": d["total_cm_primary"]["ci_high"],
            "total_cm_p_raw": d["total_cm_primary"]["p_value"],
        })

    adj_no = holm_adjust(city_order_pvals)
    adj_cm = holm_adjust(city_cm_pvals)
    for row, p1, p2 in zip(city_rows, adj_no, adj_cm):
        row["night_orders_p_holm"] = p1
        row["total_cm_p_holm"] = p2

    # ------------------------------------------------------------------
    # 6. Save CSV & JSON outputs
    # ------------------------------------------------------------------
    pd.DataFrame(city_mix_rows).to_csv(OUT_DIR / "m4_randomisation_city_mix.csv", index=False)
    pd.DataFrame(pre_balance).to_csv(OUT_DIR / "m4_randomisation_balance.csv", index=False)
    pd.DataFrame(itt_results).to_csv(OUT_DIR / "m4_itt_results.csv", index=False)
    pd.DataFrame(aov_results).to_csv(OUT_DIR / "m4_aov_conditional.csv", index=False)
    pd.DataFrame(weekly_rows).to_csv(OUT_DIR / "m4_weekly_novelty.csv", index=False)
    pd.DataFrame(phase_rows).to_csv(OUT_DIR / "m4_novelty_phases.csv", index=False)
    pd.DataFrame(city_rows).to_csv(OUT_DIR / "m4_city_exploratory.csv", index=False)
    sla_df.to_csv(OUT_DIR / "m4_sla_diagnostics.csv", index=False)

    limitations = [
        "Night and day delivery promises differ: 100% of night orders promise 15 min (mean delivered 12.51 min, 80.3% on-time) while 100% of day orders promise 10 min (66.6% on-time). Do not compare night vs day on-time % as an apples-to-apples speed win.",
        "Eight weeks is short: cannot establish long-term habit formation, steady-state retention after novelty fades, or annual LTV impact.",
        "Shared stores and riders across treatment and control (SUTVA / interference): free-delivery demand spikes share the same 16 night-enabled stores and rider pool as control users, potentially creating spillover/congestion effects.",
        "City subgroup results are exploratory: lower statistical power per city and multiple comparisons across 4 cities (Holm-adjusted p-values reported alongside raw p-values).",
        "Experiment scope: tests INR 0 vs INR 25 night delivery fee only — NOT whether midnight-to-4 AM delivery itself should exist (fixed store cost INR 2,300/store-night and INR 58 rider cost remain under both arms).",
        "Post-selection AOV: AOV is measured only among users who placed an order; it can shift from compositional selection even with no within-user basket effect.",
        "No pre-launch night baseline: midnight-to-4 AM service launched simultaneously with the experiment on 28 Sep 2026, so pre-period balance checks rely on daytime behaviour (W1-W8).",
        "Unobserved externalities: no data on competitor/app substitution, new-user acquisition, or post-week-16 retention.",
    ]

    summary = {
        "bootstrap_draws": B_BOOT,
        "seed": SEED,
        "srm": {
            "control_users": n_c,
            "free_delivery_users": n_t,
            "total_users": n_c + n_t,
            "treat_share_pct": round(100.0 * n_t / (n_c + n_t), 4),
            "chi2": float(srm_chi2),
            "p_value": float(srm_p),
        },
        "city_mix_chi2": {
            "chi2": float(city_chi2),
            "dof": int(city_dof),
            "p_value": float(city_p),
        },
        "pre_launch_balance": pre_balance,
        "pre_launch_aov": pre_aov,
        "city_mix": city_mix_rows,
        "itt_results": itt_results,
        "aov_conditional": aov_results,
        "weekly_novelty": weekly_rows,
        "novelty_linear_trend": {
            "slope_pct_pts_per_week": float(slope_res.slope),
            "intercept": float(slope_res.intercept),
            "r_value": float(slope_res.rvalue),
            "p_value": float(slope_res.pvalue),
            "std_err": float(slope_res.stderr),
        },
        "novelty_phases": phase_rows,
        "city_exploratory": city_rows,
        "sla_diagnostics": sla_df.to_dict(orient="records"),
        "limitations": limitations,
    }
    (OUT_DIR / "m4_experiment_summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )

    # Clean console report
    print(f"=== 1. RANDOMISATION CHECK (B={B_BOOT}, seed={SEED}) ===")
    print(f"SRM: free_delivery={n_t} ({100*n_t/(n_c+n_t):.3f}%), control={n_c} ({100*n_c/(n_c+n_t):.3f}%), chi2={srm_chi2:.4f}, p={srm_p:.4f}")
    print(f"City mix chi2={city_chi2:.4f}, dof={city_dof}, p={city_p:.4f}")
    print(pd.DataFrame(city_mix_rows).to_string(index=False))
    print("\nPre-launch balance (W1-W8, per assigned user):")
    print(pd.DataFrame(pre_balance)[["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "p_value"]].round(4).to_string(index=False))
    print(f"\nPre-launch AOV (ordering users): ctrl={pre_aov['control_aov']:.2f}, treat={pre_aov['treat_aov']:.2f}, diff={pre_aov['diff']:.2f} [{pre_aov['ci_low']:.2f}, {pre_aov['ci_high']:.2f}], p={pre_aov['p_value_cluster_z']:.4f}")

    print("\n=== 2. PRIMARY ITT RESULTS (ALL 42,000 ASSIGNED USERS, W9-W16) ===")
    print(pd.DataFrame(itt_results)[["label", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value", "p_bootstrap"]].round(4).to_string(index=False))

    print("\n=== 3. CONDITIONAL AOV (ORDERING USERS ONLY — SELECTION CAVEAT) ===")
    print(pd.DataFrame(aov_results)[["segment", "users_control_ordering", "users_treat_ordering", "control_aov", "treat_aov", "diff", "ci_low", "ci_high", "lift_pct", "p_value_cluster_z", "p_bootstrap"]].round(4).to_string(index=False))

    print("\n=== 4. WEEKLY NOVELTY CHECK (NIGHT ORDERS/USER & LIFT %) ===")
    print(pd.DataFrame(weekly_rows)[["post_week_num", "dates", "ctrl_night_orders_pu", "treat_night_orders_pu", "diff", "ci_low", "ci_high", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value", "ctrl_night_conv", "treat_night_conv", "cm_diff"]].round(4).to_string(index=False))
    print(f"\nLinear trend in weekly lift %: slope={slope_res.slope:.2f} pp/week, R={slope_res.rvalue:.3f}, p={slope_res.pvalue:.4f}")
    print("\nPooled phases (night orders per user-week):")
    print(pd.DataFrame(phase_rows)[["weeks", "control_mean", "treat_mean", "diff", "ci_low", "ci_high", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value"]].round(4).to_string(index=False))

    print("\n=== 5. EXPLORATORY CITY SUBGROUP RESULTS (NOT PRE-POWERED) ===")
    print(pd.DataFrame(city_rows)[["city", "n_control", "n_treat", "conv_diff_pp", "ctrl_night_orders_pu", "treat_night_orders_pu", "night_orders_lift_pct", "night_orders_lift_ci_low", "night_orders_lift_ci_high", "night_orders_p_raw", "night_orders_p_holm", "night_cm_diff", "day_orders_diff", "total_cm_diff", "total_cm_p_raw", "total_cm_p_holm"]].round(4).to_string(index=False))

    print("\n=== 6. SLA & PROMO DIAGNOSTICS ===")
    print(sla_df.round(3).to_string(index=False))

    return summary


if __name__ == "__main__":
    run_experiment()
