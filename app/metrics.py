"""Shared data loading and metric calculation logic for the Streamlit dashboard.

Strictly reads committed files in data/processed/ — ZERO dependency on data/raw/
or any .duckdb file. Night store cost (`allocated_night_store_cost`) is pre-allocated
to each order in SQL BEFORE any dashboard filtering takes place.
"""

from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"

SCENARIO_LABELS = {
    "primary": "Primary (cost_sheet.json)",
    "ref22": "Sensitivity: -22% of refund",
    "ref100": "Sensitivity: -100% of refund",
}

WEEKDAY_ORDER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def format_inr_indian(val: float, decimals: int = 0, plus: bool = False) -> str:
    """Format INR with Indian digit grouping (e.g. 2060800 -> ₹20,60,800)."""
    if pd.isna(val):
        return "—"
    sign = "+" if (plus and val > 0) else ("−" if val < 0 else "")
    av = abs(float(val))
    fixed = f"{av:.{decimals}f}"
    int_part, dot, frac_part = fixed.partition(".")
    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        int_fmt = ",".join(groups) + "," + last3
    else:
        int_fmt = int_part
    return f"{sign}₹{int_fmt}{dot + frac_part if dot else ''}"


def format_inr_compact(val: float, plus: bool = False) -> str:
    """Format large INR sums as ₹ lakh or ₹ Cr."""
    if pd.isna(val):
        return "—"
    sign = "+" if (plus and val > 0) else ("−" if val < 0 else "")
    av = abs(float(val))
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} lakh"
    return format_inr_indian(val, decimals=0, plus=plus)


def weekday_hour_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Return a 7x24 matrix of delivered order counts (Mon-Sun x 0-23 IST)."""
    if df.empty:
        return pd.DataFrame(0, index=WEEKDAY_ORDER, columns=list(range(24)))
    ts = pd.to_datetime(df["created_at_ist"])
    tmp = pd.DataFrame({"weekday": ts.dt.day_of_week, "hour": df["order_hour"].astype(int)})
    mat = (
        tmp.groupby(["weekday", "hour"]).size().unstack(fill_value=0)
        .reindex(index=range(7), columns=range(24), fill_value=0)
    )
    mat.index = WEEKDAY_ORDER
    return mat


def store_night_breakeven_df(
    store_nights: pd.DataFrame, m2_city_hb: pd.DataFrame, scenario: str = "primary"
) -> pd.DataFrame:
    """Compute actual vs break-even orders per store-night for all 16 night stores."""
    be_col = {
        "primary": "breakeven_orders_primary",
        "ref22": "breakeven_orders_ref22",
        "ref100": "breakeven_orders_ref100",
    }[scenario]
    be_map = (
        m2_city_hb[m2_city_hb["hour_band"] == "night"]
        .set_index("city")[be_col]
        .to_dict()
    )
    agg = (
        store_nights.groupby(["store_id", "city"], as_index=False)
        .agg(
            store_nights=("night_date_ist", "count"),
            night_orders=("delivered_night_orders", "sum"),
        )
    )
    agg["actual_ord_per_sn"] = agg["night_orders"] / agg["store_nights"]
    agg["breakeven_ord_per_sn"] = agg["city"].map(be_map)
    agg["gap_to_be"] = agg["actual_ord_per_sn"] - agg["breakeven_ord_per_sn"]
    agg["status"] = np.where(agg["gap_to_be"] >= 0, "Above BE", "Below BE")
    return agg.sort_values("actual_ord_per_sn", ascending=True).reset_index(drop=True)


def order_margin_breakdown(row: pd.Series, scenario: str = "primary") -> pd.DataFrame:
    """Return a clean line-by-line margin calculation table for one delivered order."""
    ref_mult = {"primary": 0.0, "ref22": 0.22, "ref100": 1.00}[scenario]
    gmv = float(row["gmv"])
    discount = float(row["discount"])
    goods_gm = 0.22 * (gmv - discount)
    fee = float(row["delivery_fee"])
    rider = float(row["rider_cost"])
    pack = float(row["packaging_cost"])
    ref_gmv = float(row["refund_gmv"])
    ref_adj = ref_mult * ref_gmv
    store_share = float(row["allocated_night_store_cost"])
    total = goods_gm + fee - rider - pack - ref_adj - store_share

    lines = [
        ("Goods value minus discount", f"{format_inr_indian(gmv, 2)} − {format_inr_indian(discount, 2)}", format_inr_indian(gmv - discount, 2)),
        ("22% margin on goods", "0.22 × goods after discount", format_inr_indian(goods_gm, 2, plus=True)),
        ("Delivery fee collected", "Fee charged on order", format_inr_indian(fee, 2, plus=True)),
        ("Rider cost", f"Hour {int(row['order_hour']):02d}:00 IST rate", format_inr_indian(-rider, 2)),
        ("Packaging cost", "Fixed per order", format_inr_indian(-pack, 2)),
    ]
    if ref_mult > 0:
        lines.append((f"Refund adjustment ({int(ref_mult * 100)}%)", f"Refund amount {format_inr_indian(ref_gmv, 2)}", format_inr_indian(-ref_adj, 2)))
    if store_share > 0:
        n_est = int(round(2300.0 / store_share))
        lines.append(("Night store share", f"₹2,300 ÷ {n_est} orders that store-night", format_inr_indian(-store_share, 2)))
    else:
        lines.append(("Night store share", "Day order / no night store cost", "₹0.00"))
    lines.append(("Margin per order", "Sum of lines above", format_inr_indian(total, 2, plus=True)))
    return pd.DataFrame(lines, columns=["Line item", "How it is calculated", "Amount"])


def explain_empty_filter(
    cities: list[str], band: str, group: str, week_range: tuple[int, int]
) -> str:
    """Explain in plain words which filter caused an empty selection."""
    if not cities:
        return "No city is selected. Pick at least one city or click Reset filters."
    if band == "Night" and week_range[1] <= 8:
        return (
            f"Night delivery launched in week 9 (28 Sep 2026), so weeks {week_range[0]}–{week_range[1]} "
            "have no night orders. Choose weeks 9–16, pick All hours, or click Reset filters."
        )
    return (
        f"No orders match {band.lower()} hours, {group.lower()} group, weeks {week_range[0]}–{week_range[1]} "
        f"in {', '.join(cities)}. Widen a filter or click Reset filters."
    )


def load_dashboard_orders(path: Path | None = None) -> pd.DataFrame:
    """Load pre-allocated order parquet and compute exact order-level derived columns."""
    src = path or (PROC / "dashboard_orders.parquet")
    df = pd.read_parquet(src)
    for col in (
        "gmv",
        "discount",
        "delivery_fee",
        "refund_gmv",
        "delivered_minutes",
        "rider_cost",
        "packaging_cost",
        "allocated_night_store_cost",
    ):
        df[col] = df[col].astype("float64")
    df["net_gmv"] = df["gmv"] - df["refund_gmv"]
    df["gross_margin_goods"] = 0.22 * (df["gmv"] - df["discount"])
    df["net_revenue"] = df["gross_margin_goods"] + df["delivery_fee"]
    df["cm_before_store_primary"] = df["net_revenue"] - df["rider_cost"] - df["packaging_cost"]
    df["cm_before_store_ref22"] = df["cm_before_store_primary"] - 0.22 * df["refund_gmv"]
    df["cm_before_store_ref100"] = df["cm_before_store_primary"] - 1.00 * df["refund_gmv"]
    df["cm_after_store_primary"] = df["cm_before_store_primary"] - df["allocated_night_store_cost"]
    df["cm_after_store_ref22"] = df["cm_before_store_ref22"] - df["allocated_night_store_cost"]
    df["cm_after_store_ref100"] = df["cm_before_store_ref100"] - df["allocated_night_store_cost"]
    return df


def load_store_nights(path: Path | None = None) -> pd.DataFrame:
    src = path or (PROC / "dashboard_store_nights.parquet")
    return pd.read_parquet(src)


def load_simulator_arms(path: Path | None = None) -> pd.DataFrame:
    src = path or (PROC / "simulator_city_arms.csv")
    return pd.read_csv(src)


def simulate_night_results(
    sim_arms: pd.DataFrame,
    fee_inr: int,
    stores_by_city: dict[str, int],
    retained_by_city: dict[str, float],
    rider_cost: float,
    refund_mode: str,
) -> pd.DataFrame:
    """Compute 8-week night contribution projection per city from tested arm rates.

    Formula:
        orders * retained * (cm_before_store - extra_rider_cost - refund_cost)
        - store_cost_per_store_night * operating_nights * stores

    fee_inr: 25 (tested control group) or 0 (tested free_delivery group).
    refund_mode: 'none' (0%), '22%' (0.22), or 'full' (1.00).
    """
    group_map = {25: "control", 0: "free_delivery"}
    if fee_inr not in group_map:
        raise ValueError("fee_inr must be 25 or 0 (the two tested fee scenarios)")
    ref_mult_map = {"none": 0.0, "22%": 0.22, "full": 1.00}
    if refund_mode not in ref_mult_map:
        raise ValueError(f"Unknown refund_mode: {refund_mode}")

    ref_mult = ref_mult_map[refund_mode]
    sub = sim_arms[sim_arms["experiment_group"] == group_map[fee_inr]].copy()

    rows = []
    for r in sub.itertuples():
        stores = int(stores_by_city[r.city])
        retained = float(retained_by_city[r.city])
        extra_rider = float(rider_cost) - float(r.base_rider_cost_per_order)
        refund_cost = ref_mult * float(r.refund_gmv_per_order)
        unit_margin = float(r.cm_pre_store_primary_per_order) - extra_rider - refund_cost
        fixed_cost = float(r.store_cost_per_store_night) * int(r.operating_nights) * stores
        exp_orders = float(r.expected_night_orders_8wk)
        ret_orders = exp_orders * retained
        net_8wk = ret_orders * unit_margin - fixed_cost
        be_ret_pct = (100.0 * fixed_cost / (exp_orders * unit_margin)) if (exp_orders * unit_margin) > 0 else np.nan
        rows.append({
            "city": r.city,
            "fee_inr": fee_inr,
            "stores": stores,
            "retained_pct": 100.0 * retained,
            "expected_orders": exp_orders,
            "retained_orders": ret_orders,
            "cm_pre_store_base": float(r.cm_pre_store_primary_per_order),
            "extra_rider_cost": extra_rider,
            "refund_cost": refund_cost,
            "unit_margin": unit_margin,
            "fixed_store_cost": fixed_cost,
            "net_result_8wk": net_8wk,
            "net_result_lakh": net_8wk / 1e5,
            "breakeven_retention_pct": be_ret_pct,
        })
    return pd.DataFrame(rows).sort_values("net_result_8wk", ascending=False).reset_index(drop=True)


def cm_cols(scenario: str) -> tuple[str, str]:
    if scenario not in SCENARIO_LABELS:
        raise ValueError(f"Unknown scenario: {scenario}")
    return f"cm_before_store_{scenario}", f"cm_after_store_{scenario}"


def filter_orders(
    df: pd.DataFrame,
    cities: list[str] | None = None,
    hour_bands: list[str] | None = None,
    weeks: list[int] | None = None,
    experiment_groups: list[str] | None = None,
    store_id: str | None = None,
) -> pd.DataFrame:
    mask = np.ones(len(df), dtype=bool)
    if cities is not None:
        mask &= df["city"].isin(cities).to_numpy()
    if hour_bands is not None:
        mask &= df["hour_band"].isin(hour_bands).to_numpy()
    if weeks is not None:
        mask &= df["week_num"].isin(weeks).to_numpy()
    if experiment_groups is not None:
        mask &= df["experiment_group"].isin(experiment_groups).to_numpy()
    if store_id is not None:
        mask &= (df["store_id"] == store_id).to_numpy()
    return df.loc[mask]


def compute_repeat_stats(df: pd.DataFrame) -> tuple[int, int, float]:
    """Compute repeat rate dynamically from distinct customers in the filtered slice."""
    if df.empty:
        return 0, 0, np.nan
    counts = df["customer_id"].value_counts()
    n_cust = int(len(counts))
    n_rep = int((counts >= 2).sum())
    return n_cust, n_rep, (100.0 * n_rep / n_cust) if n_cust > 0 else np.nan


def compute_kpis(df: pd.DataFrame, scenario: str = "primary") -> dict:
    """Compute core KPIs on a filtered orders DataFrame."""
    pre_col, post_col = cm_cols(scenario)
    orders = int(len(df))
    if orders == 0:
        return {
            "orders": 0,
            "gross_gmv": 0.0,
            "refund_gmv": 0.0,
            "net_gmv": 0.0,
            "refund_rate_pct": np.nan,
            "aov_gross": np.nan,
            "avg_discount": np.nan,
            "avg_delivery_fee": np.nan,
            "avg_net_revenue": np.nan,
            "avg_rider_cost": np.nan,
            "avg_packaging_cost": np.nan,
            "avg_store_cost": np.nan,
            "total_store_cost": 0.0,
        "cm_before_store_per_order": np.nan,
        "cm_after_store_per_order": np.nan,
        "total_cm_after_store": 0.0,
        "take_rate_pct": np.nan,
        "cm_pct_gmv": np.nan,
        "unique_customers": 0,
        "repeat_customers": 0,
        "repeat_rate_pct": np.nan,
        "on_time_pct": np.nan,
        "avg_promised_min": np.nan,
        "avg_delivered_min": np.nan,
        "p50_delivered_min": np.nan,
        "p90_delivered_min": np.nan,
        "has_night": False,
            "has_day": False,
            "promise_note": "No matching orders",
        }

    gross_gmv = float(df["gmv"].sum())
    refund_gmv = float(df["refund_gmv"].sum())
    net_gmv = gross_gmv - refund_gmv
    total_store_cost = float(df["allocated_night_store_cost"].sum())
    total_cm_pre = float(df[pre_col].sum())
    total_cm_post = float(df[post_col].sum())
    n_cust, n_rep, repeat_pct = compute_repeat_stats(df)

    bands = set(df["hour_band"].unique())
    has_night = "night" in bands
    has_day = "day" in bands
    if has_night and has_day:
        promise_note = "Night orders promise 15 min vs Day 10 min (not apples-to-apples)"
    elif has_night:
        promise_note = "Night promise: 15 min (day orders promise 10 min)"
    else:
        promise_note = "Day promise: 10 min (night orders promise 15 min)"

    dm_valid = df["delivered_minutes"].dropna().to_numpy(dtype=np.float64)
    p50_dm = float(np.percentile(dm_valid, 50)) if len(dm_valid) > 0 else np.nan
    p90_dm = float(np.percentile(dm_valid, 90)) if len(dm_valid) > 0 else np.nan
    total_net_rev = float(df["net_revenue"].sum())

    return {
        "orders": orders,
        "gross_gmv": gross_gmv,
        "refund_gmv": refund_gmv,
        "net_gmv": net_gmv,
        "refund_rate_pct": 100.0 * refund_gmv / gross_gmv if gross_gmv > 0 else np.nan,
        "take_rate_pct": 100.0 * total_net_rev / gross_gmv if gross_gmv > 0 else np.nan,
        "cm_pct_gmv": 100.0 * total_cm_post / gross_gmv if gross_gmv > 0 else np.nan,
        "aov_gross": gross_gmv / orders,
        "avg_discount": float(df["discount"].mean()),
        "avg_delivery_fee": float(df["delivery_fee"].mean()),
        "avg_net_revenue": float(df["net_revenue"].mean()),
        "avg_rider_cost": float(df["rider_cost"].mean()),
        "avg_packaging_cost": float(df["packaging_cost"].mean()),
        "avg_store_cost": total_store_cost / orders,
        "total_store_cost": total_store_cost,
        "cm_before_store_per_order": total_cm_pre / orders,
        "cm_after_store_per_order": total_cm_post / orders,
        "total_cm_after_store": total_cm_post,
        "unique_customers": n_cust,
        "repeat_customers": n_rep,
        "repeat_rate_pct": repeat_pct,
        "on_time_pct": 100.0 * float(df["is_on_time"].mean()),
        "avg_promised_min": float(df["promised_minutes"].mean()),
        "avg_delivered_min": float(df["delivered_minutes"].mean()),
        "p50_delivered_min": p50_dm,
        "p90_delivered_min": p90_dm,
        "has_night": has_night,
        "has_day": has_day,
        "promise_note": promise_note,
    }


def summarize_by_group(
    df: pd.DataFrame, group_cols: list[str], scenario: str = "primary"
) -> pd.DataFrame:
    """Aggregate filtered orders by group_cols using pre-allocated store costs."""
    pre_col, post_col = cm_cols(scenario)
    if df.empty:
        return pd.DataFrame()

    agg = (
        df.groupby(group_cols, observed=True)
        .agg(
            orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            total_net_rev=("net_revenue", "sum"),
            total_rider_cost=("rider_cost", "sum"),
            total_packaging_cost=("packaging_cost", "sum"),
            total_store_cost=("allocated_night_store_cost", "sum"),
            total_cm_pre=(pre_col, "sum"),
            total_cm_post=(post_col, "sum"),
            on_time_orders=("is_on_time", "sum"),
            avg_promised_min=("promised_minutes", "mean"),
            avg_delivered_min=("delivered_minutes", "mean"),
            unique_customers=("customer_id", "nunique"),
        )
        .reset_index()
    )

    # Repeat customers per group computed strictly from distinct customers in each group
    cust_grp = df.groupby(group_cols + ["customer_id"], observed=True).size()
    rep_grp = (cust_grp >= 2).groupby(level=list(range(len(group_cols))), observed=True).sum().reset_index(name="repeat_customers")
    agg = agg.merge(rep_grp, on=group_cols, how="left")
    agg["repeat_customers"] = agg["repeat_customers"].fillna(0).astype(int)

    agg["aov_gross"] = agg["gross_gmv"] / agg["orders"]
    agg["avg_net_rev"] = agg["total_net_rev"] / agg["orders"]
    agg["avg_rider_cost"] = agg["total_rider_cost"] / agg["orders"]
    agg["avg_packaging_cost"] = agg["total_packaging_cost"] / agg["orders"]
    agg["avg_store_cost"] = agg["total_store_cost"] / agg["orders"]
    agg["cm_pre_store"] = agg["total_cm_pre"] / agg["orders"]
    agg["cm_post_store"] = agg["total_cm_post"] / agg["orders"]
    agg["on_time_pct"] = 100.0 * agg["on_time_orders"] / agg["orders"]
    agg["refund_rate_pct"] = 100.0 * agg["refund_gmv"] / agg["gross_gmv"]
    agg["take_rate_pct"] = 100.0 * agg["total_net_rev"] / agg["gross_gmv"]
    agg["cm_pct_gmv"] = 100.0 * agg["total_cm_post"] / agg["gross_gmv"]
    agg["repeat_rate_pct"] = 100.0 * agg["repeat_customers"] / agg["unique_customers"]
    p90_grp = (
        df.groupby(group_cols, observed=True)["delivered_minutes"]
        .quantile(0.90)
        .reset_index(name="p90_delivered_min")
    )
    agg = agg.merge(p90_grp, on=group_cols, how="left")
    return agg


def store_night_tier_summary(
    store_nights: pd.DataFrame, m2_city_hb: pd.DataFrame, scenario: str = "primary"
) -> tuple[dict, pd.DataFrame]:
    """Eternal/Blinkit-style dark-store throughput maturity tiers across store-nights."""
    be_col = {
        "primary": "breakeven_orders_primary",
        "ref22": "breakeven_orders_ref22",
        "ref100": "breakeven_orders_ref100",
    }[scenario]
    be_map = (
        m2_city_hb[m2_city_hb["hour_band"] == "night"]
        .set_index("city")[be_col]
        .to_dict()
    )
    sn = store_nights.copy()
    sn["be"] = sn["city"].map(be_map)
    sn["hit_be"] = sn["delivered_night_orders"] >= sn["be"]
    tot_sn = int(len(sn))
    tiers = {
        "total_store_nights": tot_sn,
        "sub_scale_lt30": int((sn["delivered_night_orders"] < 30).sum()),
        "ramping_30_39": int(((sn["delivered_night_orders"] >= 30) & (sn["delivered_night_orders"] < 40)).sum()),
        "near_be_40_to_be": int(((sn["delivered_night_orders"] >= 40) & (~sn["hit_be"])).sum()),
        "at_or_above_be": int(sn["hit_be"].sum()),
        "pct_hit_be": (100.0 * float(sn["hit_be"].mean())) if tot_sn > 0 else np.nan,
    }
    by_city = (
        sn.groupby("city", as_index=False)
        .agg(
            store_nights=("night_date_ist", "count"),
            hit_be=("hit_be", "sum"),
            avg_orders=("delivered_night_orders", "mean"),
            be_target=("be", "mean"),
        )
    )
    by_city["hit_be"] = by_city["hit_be"].astype(int)
    by_city["pct_hit_be"] = 100.0 * by_city["hit_be"] / by_city["store_nights"]
    by_city = by_city.sort_values("pct_hit_be", ascending=False).reset_index(drop=True)
    return tiers, by_city


def weekly_trend_df(df: pd.DataFrame, scenario: str = "primary") -> pd.DataFrame:
    """Weekly order volume, margin per order, and P90 speed by hour band."""
    if df.empty:
        return pd.DataFrame()
    return summarize_by_group(df, ["week_num", "hour_band"], scenario=scenario).sort_values(
        ["week_num", "hour_band"]
    ).reset_index(drop=True)
