"""Bonus 4B — 4-week daily night demand forecast (23 Nov – 20 Dec 2026).

Compares 3 simple, interpretable models per city using expanding-window
rolling-origin time-series backtests (NEVER random splits):
  1. seasonal_naive:   same weekday from 7 days earlier (y_{t-7})
  2. weekday_avg_4w:   mean of the last 4 observations of that weekday
  3. trend_weekday:    OLS linear trend + day-of-week fixed effects

Chooses the winner strictly by lowest pooled out-of-sample city-day MAE.
Builds 90% prediction intervals from out-of-sample backtest residuals.
Forecasts two scenarios:
  - today_fee_mix:     current observed mix (50/50 free_delivery & control)
  - fee_25_restored:   scaled by each city's control / all-arm orders-per-user ratio
                       from simulator_city_arms.csv (PROJECTION)
"""

from pathlib import Path
import json

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
START_HIST = pd.Timestamp("2026-09-28")
END_HIST = pd.Timestamp("2026-11-22")
FORECAST_START = pd.Timestamp("2026-11-23")
FORECAST_DAYS = 28
Z_90 = 1.6448536269514722

MODELS = ["seasonal_naive", "weekday_avg_4w", "trend_weekday"]
MODEL_LABELS = {
    "seasonal_naive": "Seasonal naive (last week)",
    "weekday_avg_4w": "4-week weekday average",
    "trend_weekday": "Linear trend + weekday",
}


def _fit_predict(model_name: str, train_y: np.ndarray, train_dow: np.ndarray, horizon: int, start_t: int) -> np.ndarray:
    """Fit model strictly on train window and predict `horizon` daily steps ahead."""
    n = len(train_y)
    preds = np.zeros(horizon, dtype=float)

    if model_name == "seasonal_naive":
        for h in range(horizon):
            idx = n - 7 + (h % 7)
            preds[h] = float(train_y[idx])
        return np.clip(preds, 0.0, None)

    if model_name == "weekday_avg_4w":
        for h in range(horizon):
            dow = (int(train_dow[-1]) + h + 1) % 7
            matches = train_y[train_dow == dow]
            last4 = matches[-4:] if len(matches) >= 4 else matches
            preds[h] = float(np.mean(last4)) if len(last4) else float(np.mean(train_y))
        return np.clip(preds, 0.0, None)

    if model_name == "trend_weekday":
        # Design matrix: [intercept, t_index, dow==1..dow==6]
        t_tr = np.arange(n, dtype=float)
        x_tr = np.column_stack([np.ones(n), t_tr] + [(train_dow == d).astype(float) for d in range(1, 7)])
        beta, _, _, _ = np.linalg.lstsq(x_tr, train_y.astype(float), rcond=None)
        for h in range(horizon):
            t_f = float(n + h)
            dow = (int(train_dow[-1]) + h + 1) % 7
            row = np.array([1.0, t_f] + [1.0 if dow == d else 0.0 for d in range(1, 7)], dtype=float)
            preds[h] = float(row @ beta)
        del start_t
        return np.clip(preds, 0.0, None)

    raise ValueError(f"Unknown model: {model_name}")


def load_daily_night_series() -> pd.DataFrame:
    """Load exact 56-day × 4-city post-launch delivered night orders from clean_orders."""
    con = duckdb.connect(":memory:")
    df = con.execute(f"""
        WITH dates AS (
            SELECT CAST(d AS DATE) AS order_date_ist
            FROM generate_series(DATE '{START_HIST.date()}', DATE '{END_HIST.date()}', INTERVAL 1 DAY) AS t(d)
        ),
        cities AS (
            SELECT unnest(['Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad']) AS city
        ),
        spine AS (
            SELECT d.order_date_ist, c.city FROM dates d CROSS JOIN cities c
        ),
        agg AS (
            SELECT CAST(order_date_ist AS DATE) AS order_date_ist, city, COUNT(*) AS night_orders
            FROM read_parquet('{str(PROC / "clean_orders.parquet").replace(chr(92), "/")}')
            WHERE is_since_launch AND is_night
            GROUP BY 1, 2
        )
        SELECT
            sp.order_date_ist,
            sp.city,
            COALESCE(a.night_orders, 0) AS night_orders
        FROM spine sp
        LEFT JOIN agg a USING (order_date_ist, city)
        ORDER BY sp.city, sp.order_date_ist
    """).df()
    con.close()
    df["order_date_ist"] = pd.to_datetime(df["order_date_ist"])
    df["dow"] = df["order_date_ist"].dt.day_of_week.astype(int)
    df["night_orders"] = df["night_orders"].astype(int)
    assert len(df) == 56 * 4, f"Expected 224 city-days, got {len(df)}"
    assert int(df["night_orders"].sum()) == 29_343, "Night order total mismatch vs M3"
    return df


def run_rolling_backtest(daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Expanding-window 7-day rolling backtest across folds W13, W14, W15, W16."""
    folds = [(28, 7, "W13"), (35, 7, "W14"), (42, 7, "W15"), (49, 7, "W16")]
    records = []

    for city in CITIES:
        sub = daily[daily["city"] == city].sort_values("order_date_ist").reset_index(drop=True)
        y_all = sub["night_orders"].to_numpy(dtype=float)
        dow_all = sub["dow"].to_numpy(dtype=int)
        dt_all = sub["order_date_ist"]

        for train_end, horizon, fold_lbl in folds:
            tr_y = y_all[:train_end]
            tr_dow = dow_all[:train_end]
            te_y = y_all[train_end : train_end + horizon]
            te_dt = dt_all.iloc[train_end : train_end + horizon].tolist()

            for model_name in MODELS:
                preds = _fit_predict(model_name, tr_y, tr_dow, horizon, train_end)
                for h in range(horizon):
                    actual = float(te_y[h])
                    pred = float(preds[h])
                    err = actual - pred
                    ape = (abs(err) / actual * 100.0) if actual > 0 else np.nan
                    records.append({
                        "fold": fold_lbl,
                        "city": city,
                        "date": te_dt[h].strftime("%Y-%m-%d"),
                        "model": model_name,
                        "actual": actual,
                        "predicted": round(pred, 2),
                        "error": round(err, 2),
                        "abs_error": round(abs(err), 2),
                        "ape_pct": round(ape, 2) if np.isfinite(ape) else np.nan,
                    })

    bt_df = pd.DataFrame(records)
    summary = (
        bt_df.groupby("model", as_index=False)
        .agg(
            n_city_days=("actual", "count"),
            mae=("abs_error", "mean"),
            rmse=("error", lambda s: float(np.sqrt(np.mean(np.square(s))))),
            mape_pct=("ape_pct", "mean"),
            bias=("error", "mean"),
        )
        .sort_values("mae", ascending=True)
        .reset_index(drop=True)
    )
    summary["model_label"] = summary["model"].map(MODEL_LABELS)
    winner = str(summary.iloc[0]["model"])
    summary["is_winner"] = summary["model"] == winner
    return bt_df, summary, winner


def build_forecast() -> dict:
    daily = load_daily_night_series()
    bt_df, bt_summary, winner = run_rolling_backtest(daily)

    # Empirical residual std from WINNER's out-of-sample backtest per city
    win_bt = bt_df[bt_df["model"] == winner].copy()
    city_resid_std = {}
    city_coverage = {}
    for city in CITIES:
        errs = win_bt[win_bt["city"] == city]["error"].to_numpy(dtype=float)
        # Population-safe ddof=1 out-of-sample residual std
        sigma = float(np.std(errs, ddof=1))
        city_resid_std[city] = sigma
        city_coverage[city] = float(np.mean(np.abs(errs) <= Z_90 * sigma) * 100.0)
    overall_sigma_total = float(
        np.std(win_bt.groupby("date")["error"].sum().to_numpy(dtype=float), ddof=1)
    )
    overall_cov_90 = float(
        np.mean(
            np.abs(win_bt.groupby("date")["error"].sum().to_numpy(dtype=float))
            <= Z_90 * overall_sigma_total
        )
        * 100.0
    )

    # Control-arm fee-restored scale factors from simulator_city_arms.csv
    sim = pd.read_csv(PROC / "simulator_city_arms.csv")
    m2_city = pd.read_csv(PROC / "m2_by_city_hour_band.csv")
    m2_night = m2_city[m2_city["hour_band"] == "night"].set_index("city")

    scale_map = {}
    be_today_map = {}
    be_ctrl_map = {}
    plan_stores = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": 2, "Hyderabad": 2}
    for city in CITIES:
        c_row = sim[(sim["city"] == city) & (sim["experiment_group"] == "control")].iloc[0]
        f_row = sim[(sim["city"] == city) & (sim["experiment_group"] == "free_delivery")].iloc[0]
        all_opu = (c_row["arm_night_orders"] + f_row["arm_night_orders"]) / (
            c_row["arm_assigned_users"] + f_row["arm_assigned_users"]
        )
        scale_map[city] = float(c_row["night_orders_per_user"] / all_opu)
        be_today_map[city] = float(m2_night.loc[city, "breakeven_orders_primary"])
        be_ctrl_map[city] = float(2300.0 / c_row["cm_pre_store_primary_per_order"])

    # Fit winner on all 56 days and forecast 28 days (23 Nov – 20 Dec 2026)
    fc_rows = []
    city_summary = []
    for city in CITIES:
        sub = daily[daily["city"] == city].sort_values("order_date_ist").reset_index(drop=True)
        y_all = sub["night_orders"].to_numpy(dtype=float)
        dow_all = sub["dow"].to_numpy(dtype=int)
        preds = _fit_predict(winner, y_all, dow_all, FORECAST_DAYS, len(y_all))
        sigma = city_resid_std[city]
        sc = scale_map[city]

        dates = pd.date_range(FORECAST_START, periods=FORECAST_DAYS, freq="D")
        for d, p in zip(dates, preds):
            lo = max(0.0, p - Z_90 * sigma)
            hi = p + Z_90 * sigma
            p_fee = p * sc
            lo_fee = max(0.0, p_fee - Z_90 * sigma * sc)
            hi_fee = p_fee + Z_90 * sigma * sc
            fc_rows.append({
                "date": d.strftime("%Y-%m-%d"),
                "weekday": d.strftime("%a"),
                "city": city,
                "model": winner,
                "today_pred": round(float(p), 2),
                "today_lo90": round(float(lo), 2),
                "today_hi90": round(float(hi), 2),
                "fee25_pred": round(float(p_fee), 2),
                "fee25_lo90": round(float(lo_fee), 2),
                "fee25_hi90": round(float(hi_fee), 2),
            })

        avg_today = float(np.mean(preds))
        avg_fee25 = avg_today * sc
        p_st = plan_stores[city]
        # Per-city backtest metrics for winner
        c_bt = win_bt[win_bt["city"] == city]
        city_summary.append({
            "city": city,
            "winner_mae": round(float(c_bt["abs_error"].mean()), 2),
            "winner_mape_pct": round(float(c_bt["ape_pct"].mean()), 2),
            "resid_std": round(sigma, 2),
            "backtest_90_cov_pct": round(city_coverage[city], 1),
            "hist_avg_daily": round(float(np.mean(y_all)), 2),
            "fee25_scale_factor": round(sc, 4),
            "today_total_28d": round(float(np.sum(preds)), 1),
            "today_avg_daily": round(avg_today, 2),
            "today_ord_per_sn_4st": round(avg_today / 4.0, 2),
            "be_ord_per_sn_today": round(be_today_map[city], 2),
            "fee25_total_28d": round(float(np.sum(preds) * sc), 1),
            "fee25_avg_daily": round(avg_fee25, 2),
            "planned_stores": p_st,
            "fee25_ord_per_sn_plan": round(avg_fee25 / p_st, 2),
            "be_ord_per_sn_fee25": round(be_ctrl_map[city], 2),
            "gap_vs_be_plan": round(avg_fee25 / p_st - be_ctrl_map[city], 2),
        })

    fc_df = pd.DataFrame(fc_rows)

    # Save committed processed outputs
    bt_summary_out = bt_summary.copy()
    for col in ["mae", "rmse", "mape_pct", "bias"]:
        bt_summary_out[col] = bt_summary_out[col].round(3)
    bt_summary_out.to_csv(PROC / "bonus_4b_backtest.csv", index=False)
    fc_df.to_csv(PROC / "bonus_4b_forecast.csv", index=False)

    # All-city totals
    tot_hist_avg = float(daily.groupby("order_date_ist")["night_orders"].sum().mean())
    tot_today_28d = float(fc_df["today_pred"].sum())
    tot_fee25_28d = float(fc_df["fee25_pred"].sum())
    # Weekly totals (4 forecast weeks)
    fc_df["fc_week"] = (
        (pd.to_datetime(fc_df["date"]) - FORECAST_START).dt.days // 7
    ) + 1
    weekly = (
        fc_df.groupby("fc_week", as_index=False)
        .agg(
            start_date=("date", "min"),
            end_date=("date", "max"),
            today_orders=("today_pred", "sum"),
            fee25_orders=("fee25_pred", "sum"),
        )
        .round(1)
        .to_dict(orient="records")
    )

    summary_json = {
        "bonus_id": "4B",
        "title": "4-Week Night Demand Forecast (23 Nov – 20 Dec 2026)",
        "history_window": "2026-09-28 to 2026-11-22 (56 nights, W9–W16)",
        "forecast_window": "2026-11-23 to 2026-12-20 (28 nights, W17–W20)",
        "backtest_design": "Expanding-window rolling origin, 4 folds (W13–W16), 7-day horizon = 112 city-day forecasts per model",
        "winner_model": winner,
        "winner_label": MODEL_LABELS[winner],
        "winner_rule": "Lowest pooled out-of-sample city-day MAE across 4 rolling folds",
        "model_comparison": bt_summary_out.to_dict(orient="records"),
        "overall_total_resid_std": round(overall_sigma_total, 2),
        "overall_backtest_90_cov_pct": round(overall_cov_90, 1),
        "totals": {
            "hist_avg_daily": round(tot_hist_avg, 2),
            "hist_28d_equiv": round(tot_hist_avg * 28.0, 1),
            "today_total_28d": round(tot_today_28d, 1),
            "today_avg_daily": round(tot_today_28d / 28.0, 2),
            "fee25_total_28d": round(tot_fee25_28d, 1),
            "fee25_avg_daily": round(tot_fee25_28d / 28.0, 2),
            "fee25_vs_today_pct": round((tot_fee25_28d / tot_today_28d - 1.0) * 100.0, 2),
        },
        "city_summary": city_summary,
        "weekly_totals": weekly,
        "fold_details": (
            bt_df.groupby(["fold", "model"], as_index=False)
            .agg(mae=("abs_error", "mean"), mape_pct=("ape_pct", "mean"))
            .round(3)
            .to_dict(orient="records")
        ),
        "limitations": [
            "Only 8 weeks (56 nights) of post-launch history — thin base for multi-week forecasting.",
            "Free-delivery novelty faded from +36.6% (W1) to −0.03% (W8), so flat/naive models may misread post-novelty demand.",
            "No holiday, weather, or promo-calendar features (late Nov / Dec seasonality is unmodelled).",
            "₹25 fee-restored scenario scales proportionally from each city's control arm (PROJECTION, not guaranteed retention).",
        ],
    }
    (PROC / "bonus_4b_summary.json").write_text(json.dumps(summary_json, indent=2), encoding="utf-8")
    return summary_json


if __name__ == "__main__":
    res = build_forecast()
    print(f"Winner: {res['winner_label']} ({res['winner_model']})")
    print("Model comparison:")
    for r in res["model_comparison"]:
        print(f"  {r['model']:16s} | MAE={r['mae']:.3f} | MAPE={r['mape_pct']:.2f}% | RMSE={r['rmse']:.3f} | winner={r['is_winner']}")
    print("Totals:", res["totals"])
    print("City summary:")
    for c in res["city_summary"]:
        print(
            f"  {c['city']:10s} | hist={c['hist_avg_daily']:6.1f}/d | fc28={c['today_total_28d']:7.1f} | "
            f"fee25_28={c['fee25_total_28d']:7.1f} | plan_sn={c['fee25_ord_per_sn_plan']:5.1f} vs BE={c['be_ord_per_sn_fee25']:5.1f}"
        )
