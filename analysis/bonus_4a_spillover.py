"""Bonus 4A: Do night users order more during the day too?

Produces two clearly separated lines of evidence on the 42,000-customer universe:
1. Randomised evidence (causal): ITT day orders per assigned user (free delivery vs control),
   reused verbatim from data/processed/m4_itt_results.csv.
2. Observational evidence (NOT causal): customers with >=1 delivered night order since launch
   vs 0 night orders, exact-stratum matched on (city, pre-launch day orders) using
   difference-in-differences (ATT weighting), plus unmatched and 1:1 exact-match sensitivities
   and a pre-launch parallel-trends check (W5-W8 minus W1-W4).

Outputs:
  - data/processed/bonus_4a_spillover.json
  - data/processed/bonus_4a_table.csv
"""

from pathlib import Path
import json
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
DB_PATH = PROC / "zippto_clean.duckdb"
SEED = 42
B_BOOT = 2000


def _load_user_panel() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        df = con.execute(
            """
            WITH pre_wk AS (
                SELECT customer_id,
                       SUM(CASE WHEN week_num BETWEEN 1 AND 4 THEN 1 ELSE 0 END) AS pre_w1_4,
                       SUM(CASE WHEN week_num BETWEEN 5 AND 8 THEN 1 ELSE 0 END) AS pre_w5_8
                FROM clean_orders
                WHERE NOT is_since_launch AND NOT is_night
                GROUP BY customer_id
            ),
            post_wk AS (
                SELECT customer_id,
                       SUM(CASE WHEN week_num BETWEEN 9 AND 12 AND NOT is_night THEN 1 ELSE 0 END) AS post_w9_12_day,
                       SUM(CASE WHEN week_num BETWEEN 13 AND 16 AND NOT is_night THEN 1 ELSE 0 END) AS post_w13_16_day
                FROM clean_orders
                WHERE is_since_launch
                GROUP BY customer_id
            )
            SELECT pre.customer_id,
                   pre.city,
                   pre.experiment_group,
                   CAST(pre.pre_orders AS INT) AS pre_day_orders,
                   CAST(COALESCE(pw.pre_w1_4, 0) AS INT) AS pre_w1_4,
                   CAST(COALESCE(pw.pre_w5_8, 0) AS INT) AS pre_w5_8,
                   CAST(post.day_orders AS INT) AS post_day_orders,
                   CAST(post.night_orders AS INT) AS post_night_orders,
                   CAST(COALESCE(qw.post_w9_12_day, 0) AS INT) AS post_w9_12_day,
                   CAST(COALESCE(qw.post_w13_16_day, 0) AS INT) AS post_w13_16_day,
                   CASE WHEN post.night_orders > 0 THEN 1 ELSE 0 END AS is_night_user
            FROM exp_user_pre pre
            JOIN exp_user_post post USING (customer_id)
            LEFT JOIN pre_wk pw USING (customer_id)
            LEFT JOIN post_wk qw USING (customer_id)
            ORDER BY pre.customer_id
            """
        ).df()
    finally:
        con.close()
    df["delta_day"] = df["post_day_orders"] - df["pre_day_orders"]
    df["pre_trend"] = df["pre_w5_8"] - df["pre_w1_4"]
    return df


def _stratified_att(df: pd.DataFrame, col: str, rng: np.random.Generator, B: int = B_BOOT) -> dict:
    """Exact-stratum ATT weighting on (city, pre_day_orders) with analytic + bootstrap 95% CIs."""
    strata_stats = []
    boot_totals = np.zeros(B, dtype=np.float64)
    n1_total = 0
    n0_total = 0

    for (city, pre_d), grp in df.groupby(["city", "pre_day_orders"], sort=True):
        a = grp.loc[grp["is_night_user"] == 1, col].to_numpy(dtype=np.float64)
        b = grp.loc[grp["is_night_user"] == 0, col].to_numpy(dtype=np.float64)
        if len(a) == 0 or len(b) == 0:
            continue
        n1, n0 = len(a), len(b)
        n1_total += n1
        n0_total += n0
        ma, mb = float(a.mean()), float(b.mean())
        va = float(a.var(ddof=1) / n1) if n1 > 1 else 0.0
        vb = float(b.var(ddof=1) / n0) if n0 > 1 else 0.0
        strata_stats.append((n1, n0, float(pre_d), ma, mb, va + vb))

        # Vectorized within-stratum multinomial bootstrap for the difference (a - b)
        # Note: sum(W @ x) == np.sum(W * x) so mean draws follow multinomial weights
        pa = np.full(n1, 1.0 / n1, dtype=np.float64)
        pb = np.full(n0, 1.0 / n0, dtype=np.float64)
        # Chunk lightly if cell is large
        chunk = 500
        for s in range(0, B, chunk):
            e = min(B, s + chunk)
            sz = e - s
            if n1 == 1:
                da = np.full(sz, ma)
            else:
                da = (rng.multinomial(n1, pa, size=sz).astype(np.float64) / n1) @ a
            if n0 == 1:
                db = np.full(sz, mb)
            else:
                db = (rng.multinomial(n0, pb, size=sz).astype(np.float64) / n0) @ b
            boot_totals[s:e] += n1 * (da - db)

    rdf = pd.DataFrame(strata_stats, columns=["n1", "n0", "pre_d", "m1", "m0", "vk"])
    w = rdf["n1"].to_numpy(dtype=np.float64) / float(n1_total)
    m1_w = float((w * rdf["m1"]).sum())
    m0_w = float((w * rdf["m0"]).sum())
    est = m1_w - m0_w
    se = float(np.sqrt(((w ** 2) * rdf["vk"].to_numpy(dtype=np.float64)).sum()))
    z = est / se if se > 0 else 0.0
    p_val = float(2.0 * stats.norm.sf(abs(z)))
    ci_lo, ci_hi = float(est - stats.norm.ppf(0.975) * se), float(est + stats.norm.ppf(0.975) * se)

    boot_att = boot_totals / float(n1_total)
    b_lo, b_hi = [float(v) for v in np.percentile(boot_att, [2.5, 97.5])]

    return {
        "strata_matched": int(len(rdf)),
        "n_night_matched": int(n1_total),
        "n_non_night_matched": int(n0_total),
        "pre_mean_matched": float((w * rdf["pre_d"]).sum()),
        "night_mean": m1_w,
        "non_night_mean": m0_w,
        "diff": est,
        "se": se,
        "ci_low": ci_lo,
        "ci_high": ci_hi,
        "boot_ci_low": b_lo,
        "boot_ci_high": b_hi,
        "p_value": p_val,
    }


def compute_bonus_4a(save: bool = True) -> dict:
    df = _load_user_panel()
    rng = np.random.default_rng(SEED)

    # Total strata count
    total_strata = int(df.groupby(["city", "pre_day_orders"]).ngroups)
    n_night_all = int((df["is_night_user"] == 1).sum())
    n_non_night_all = int((df["is_night_user"] == 0).sum())

    # Part 1: Randomised ITT evidence (reused from M4)
    itt = pd.read_csv(PROC / "m4_itt_results.csv").set_index("metric")
    d_itt = itt.loc["day_orders"]
    part1 = {
        "label": "Randomised ITT (free delivery vs control, causal)",
        "n_control": int(d_itt["n_control"]),
        "n_treat": int(d_itt["n_treat"]),
        "control_mean": float(d_itt["control_mean"]),
        "treat_mean": float(d_itt["treat_mean"]),
        "diff": float(d_itt["diff"]),
        "ci_low": float(d_itt["ci_low"]),
        "ci_high": float(d_itt["ci_high"]),
        "lift_pct": float(d_itt["lift_pct"]),
        "lift_ci_low": float(d_itt["lift_ci_low"]),
        "lift_ci_high": float(d_itt["lift_ci_high"]),
        "p_value": float(d_itt["p_value"]),
        "p_bootstrap": float(d_itt["p_bootstrap"]),
    }

    # Part 2: Exact-stratum matched DiD (ATT on city x pre_day_orders)
    att_delta = _stratified_att(df, "delta_day", rng, B=B_BOOT)
    att_post = _stratified_att(df, "post_day_orders", np.random.default_rng(SEED + 1), B=100)
    att_pre_trend = _stratified_att(df, "pre_trend", np.random.default_rng(SEED + 2), B=B_BOOT)

    # Sensitivity A: Unmatched raw DiD
    g1 = df.loc[df["is_night_user"] == 1, "delta_day"].to_numpy(dtype=np.float64)
    g0 = df.loc[df["is_night_user"] == 0, "delta_day"].to_numpy(dtype=np.float64)
    unm_diff = float(g1.mean() - g0.mean())
    unm_se = float(np.sqrt(g1.var(ddof=1) / len(g1) + g0.var(ddof=1) / len(g0)))
    unm_p = float(stats.ttest_ind(g1, g0, equal_var=False).pvalue)

    # Sensitivity B: 1:1 exact match inside (city, pre_day_orders)
    rng_m = np.random.default_rng(SEED)
    p1_vals, p0_vals = [], []
    for _, grp in df.groupby(["city", "pre_day_orders"], sort=True):
        a = grp.loc[grp["is_night_user"] == 1, "delta_day"].to_numpy(dtype=np.float64)
        b = grp.loc[grp["is_night_user"] == 0, "delta_day"].to_numpy(dtype=np.float64)
        if len(a) == 0 or len(b) == 0:
            continue
        if len(b) >= len(a):
            p1_vals.append(a)
            p0_vals.append(rng_m.choice(b, size=len(a), replace=False))
        else:
            p1_vals.append(rng_m.choice(a, size=len(b), replace=False))
            p0_vals.append(b)
    d11 = np.concatenate(p1_vals) - np.concatenate(p0_vals)
    m11_diff = float(d11.mean())
    m11_se = float(d11.std(ddof=1) / np.sqrt(len(d11)))
    m11_p = float(2.0 * stats.norm.sf(abs(m11_diff / m11_se)))

    # Sensitivity C: Matched DiD inside Control arm only (no free-delivery subsidy)
    ctrl_only = df[df["experiment_group"] == "control"].copy()
    att_ctrl = _stratified_att(ctrl_only, "delta_day", np.random.default_rng(SEED + 3), B=100)

    # Sensitivity D: Matched DiD inside Free-delivery arm only
    trt_only = df[df["experiment_group"] == "free_delivery"].copy()
    att_trt = _stratified_att(trt_only, "delta_day", np.random.default_rng(SEED + 4), B=100)

    result = {
        "question": "Do night users order more during the day too?",
        "universe": {
            "total_customers": int(len(df)),
            "night_users_all": n_night_all,
            "non_night_users_all": n_non_night_all,
            "total_strata_city_x_pre_day": total_strata,
            "strata_matched": att_delta["strata_matched"],
            "night_users_matched": att_delta["n_night_matched"],
            "non_night_users_matched": att_delta["n_non_night_matched"],
            "night_match_rate_pct": round(100.0 * att_delta["n_night_matched"] / n_night_all, 2),
        },
        "randomised_itt": part1,
        "matched_did_att": {
            "method": "Exact-stratum ATT matching on (city, pre-launch day orders), delta = post (W9-W16) - pre (W1-W8)",
            "causal_claim": False,
            "pre_day_mean_both": att_delta["pre_mean_matched"],
            "post_day_mean_night_users": att_post["night_mean"],
            "post_day_mean_non_night_users": att_post["non_night_mean"],
            "delta_night_users": att_delta["night_mean"],
            "delta_non_night_users": att_delta["non_night_mean"],
            "did_estimate": att_delta["diff"],
            "se": att_delta["se"],
            "ci_low": att_delta["ci_low"],
            "ci_high": att_delta["ci_high"],
            "boot_ci_low": att_delta["boot_ci_low"],
            "boot_ci_high": att_delta["boot_ci_high"],
            "p_value": att_delta["p_value"],
            "pre_trend_check": {
                "definition": "Pre-launch trend (W5-W8 minus W1-W4 day orders), night users vs matched non-night users",
                "night_users_trend": att_pre_trend["night_mean"],
                "non_night_users_trend": att_pre_trend["non_night_mean"],
                "diff": att_pre_trend["diff"],
                "ci_low": att_pre_trend["ci_low"],
                "ci_high": att_pre_trend["ci_high"],
                "p_value": att_pre_trend["p_value"],
            },
        },
        "sensitivities": {
            "unmatched_did": {
                "n_night": n_night_all,
                "n_non_night": n_non_night_all,
                "pre_night": float(df.loc[df["is_night_user"] == 1, "pre_day_orders"].mean()),
                "pre_non_night": float(df.loc[df["is_night_user"] == 0, "pre_day_orders"].mean()),
                "post_night": float(df.loc[df["is_night_user"] == 1, "post_day_orders"].mean()),
                "post_non_night": float(df.loc[df["is_night_user"] == 0, "post_day_orders"].mean()),
                "did_estimate": unm_diff,
                "ci_low": unm_diff - 1.96 * unm_se,
                "ci_high": unm_diff + 1.96 * unm_se,
                "p_value": unm_p,
            },
            "exact_1to1_match_did": {
                "pairs": int(len(d11)),
                "did_estimate": m11_diff,
                "ci_low": m11_diff - 1.96 * m11_se,
                "ci_high": m11_diff + 1.96 * m11_se,
                "p_value": m11_p,
            },
            "matched_did_control_arm_only": {
                "n_night_matched": att_ctrl["n_night_matched"],
                "did_estimate": att_ctrl["diff"],
                "ci_low": att_ctrl["ci_low"],
                "ci_high": att_ctrl["ci_high"],
                "p_value": att_ctrl["p_value"],
            },
            "matched_did_free_delivery_arm_only": {
                "n_night_matched": att_trt["n_night_matched"],
                "did_estimate": att_trt["diff"],
                "ci_low": att_trt["ci_low"],
                "ci_high": att_trt["ci_high"],
                "p_value": att_trt["p_value"],
            },
        },
        "caveat": (
            "Observational only: customers chose whether to order at night, so unobserved "
            "changes (schedule, appetite, promotions, or life events) could differ between groups. "
            "Matching on city and pre-launch day orders cannot prove cause."
        ),
    }

    if save:
        (PROC / "bonus_4a_spillover.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        tbl = pd.DataFrame([
            {
                "analysis": "Randomised ITT (free delivery vs control)",
                "evidence_type": "Causal (experiment)",
                "comparison_n": f"{part1['n_treat']:,} vs {part1['n_control']:,}",
                "estimate": round(part1["diff"], 4),
                "ci_low": round(part1["ci_low"], 4),
                "ci_high": round(part1["ci_high"], 4),
                "p_value": round(part1["p_value"], 4),
            },
            {
                "analysis": "Matched DiD (ATT: city × pre day orders)",
                "evidence_type": "Observational (not causal)",
                "comparison_n": f"{att_delta['n_night_matched']:,} vs {att_delta['n_non_night_matched']:,}",
                "estimate": round(att_delta["diff"], 4),
                "ci_low": round(att_delta["ci_low"], 4),
                "ci_high": round(att_delta["ci_high"], 4),
                "p_value": round(att_delta["p_value"], 4),
            },
            {
                "analysis": "Unmatched DiD (sensitivity)",
                "evidence_type": "Observational (not causal)",
                "comparison_n": f"{n_night_all:,} vs {n_non_night_all:,}",
                "estimate": round(unm_diff, 4),
                "ci_low": round(unm_diff - 1.96 * unm_se, 4),
                "ci_high": round(unm_diff + 1.96 * unm_se, 4),
                "p_value": round(unm_p, 4),
            },
            {
                "analysis": "1:1 exact match DiD (sensitivity)",
                "evidence_type": "Observational (not causal)",
                "comparison_n": f"{len(d11):,} matched pairs",
                "estimate": round(m11_diff, 4),
                "ci_low": round(m11_diff - 1.96 * m11_se, 4),
                "ci_high": round(m11_diff + 1.96 * m11_se, 4),
                "p_value": round(m11_p, 4),
            },
        ])
        tbl.to_csv(PROC / "bonus_4a_table.csv", index=False)

    return result


if __name__ == "__main__":
    res = compute_bonus_4a(save=True)
    print(json.dumps(res, indent=2))
