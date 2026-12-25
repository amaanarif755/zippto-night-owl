"""Single shared Plotly theme and chart builders for Zippto Night Owl.

Design rules:
- One palette: night #3730A3, day #B45309, gain #0F766E, loss #B91C1C, neutral #64748B.
- Never rely on colour alone: always pair with signs, labels, or marker shapes.
- Never below 12px text; sentence case; horizontal labels; light horizontal gridlines only.
- No dual axes, pies, 3D, animation, or drag-zoom on phones (`fixedrange=True`).
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from app.metrics import (
    compute_kpis,
    format_inr_indian,
    summarize_by_group,
    weekday_hour_matrix,
)

C_NIGHT = "#3730A3"
C_DAY = "#B45309"
C_GAIN = "#0F766E"
C_LOSS = "#B91C1C"
C_NEUTRAL = "#64748B"
C_TEXT = "#0F172A"
C_BG = "#F8FAFC"
C_GRID = "#E2E8F0"

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "scrollZoom": False,
    "responsive": True,
}


def apply_chart_theme(
    fig: go.Figure,
    y_title: str = "",
    x_title: str = "",
    height: int = 320,
    show_legend: bool = False,
) -> go.Figure:
    """Shared Plotly template applied to every chart in the app."""
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=30 if show_legend else 14, b=42 if x_title else 28),
        paper_bgcolor=C_BG,
        plot_bgcolor=C_BG,
        font=dict(family="sans-serif", size=12, color=C_TEXT),
        xaxis_title=x_title,
        yaxis_title=y_title,
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=12, color=C_TEXT),
        ),
        hovermode="closest",
        dragmode=False,
    )
    fig.update_xaxes(
        showgrid=False,
        fixedrange=True,
        tickfont=dict(size=12, color=C_TEXT),
        title_font=dict(size=12, color=C_NEUTRAL),
        linecolor="#CBD5E1",
        showline=True,
        tickangle=0,
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=C_GRID,
        gridwidth=1,
        zeroline=False,
        fixedrange=True,
        tickfont=dict(size=12, color=C_TEXT),
        title_font=dict(size=12, color=C_NEUTRAL),
    )
    return fig


def make_margin_bridge(df: pd.DataFrame, band: str, scenario: str, height: int = 320) -> tuple[go.Figure, str, str]:
    """Waterfall bridge for night or day orders; returns (fig, finding_title, caption)."""
    sub = df[df["hour_band"] == band]
    gm_goods = float(sub["gross_margin_goods"].mean())
    fee = float(sub["delivery_fee"].mean())
    rider = -float(sub["rider_cost"].mean())
    pack = -float(sub["packaging_cost"].mean())
    store = -float(sub["allocated_night_store_cost"].mean())
    ref_mult = {"primary": 0.0, "ref22": -0.22, "ref100": -1.00}[scenario]
    ref_drag = ref_mult * float(sub["refund_gmv"].mean())

    labels = ["Goods<br>margin", "Fee", "Rider", "Pack"]
    vals = [gm_goods, fee, rider, pack]
    measures = ["relative", "relative", "relative", "relative"]
    if ref_mult != 0.0:
        labels.append("Refund")
        vals.append(ref_drag)
        measures.append("relative")
    pre_store = sum(vals)
    total_cm = pre_store + store
    labels.extend(["Store", "Margin"])
    vals.extend([store, total_cm])
    measures.extend(["relative", "total"])

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=labels,
            y=vals,
            text=[f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.1f}" for v in vals],
            textposition="outside",
            textfont=dict(size=12, color=C_TEXT),
            increasing={"marker": {"color": C_GAIN}},
            decreasing={"marker": {"color": C_LOSS}},
            totals={"marker": {"color": C_GAIN if total_cm >= 0 else C_LOSS}},
            connector={"line": {"color": C_NEUTRAL, "width": 1, "dash": "dot"}},
            hovertemplate="<b>%{x}</b><br>₹%{y:.2f} per order<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_color=C_TEXT, line_width=1)
    apply_chart_theme(fig, y_title="₹ per order", height=height, show_legend=False)
    y_lo = min(-45.0, total_cm - 28.0, store - 22.0) if total_cm < 0 else -12.0
    y_hi = max(gm_goods + fee + 34.0, 142.0)
    fig.update_yaxes(range=[y_lo, y_hi])

    label = band.title()
    state = "earns" if total_cm >= 0 else "loses"
    title = f"{label} {state} {format_inr_indian(abs(total_cm), 2)} per order"
    if band == "night" and store < 0:
        caption = (
            f"Each night order leaves {format_inr_indian(pre_store, 2, plus=True)} before store cost, "
            f"minus {format_inr_indian(abs(store), 2)} store share = {format_inr_indian(total_cm, 2, plus=True)} per order."
        )
    elif band == "day":
        caption = f"Day orders carry no night store cost. Net margin is {format_inr_indian(total_cm, 2, plus=True)} per order."
    else:
        caption = (
            f"Each {band} order leaves {format_inr_indian(pre_store, 2, plus=True)} before store cost "
            f"and {format_inr_indian(total_cm, 2, plus=True)} per order overall."
        )
    return fig, title, caption


def make_margin_by_city(df: pd.DataFrame, scenario: str, height: int = 330) -> tuple[go.Figure, str, str]:
    """Grouped horizontal bars showing night and day separately per city (starts at zero)."""
    cb = summarize_by_group(df, ["city", "hour_band"], scenario=scenario)
    bands = [b for b in ("night", "day") if b in cb["hour_band"].unique()]
    # Order cities by night margin ascending (or day margin if night absent)
    sort_band = "night" if "night" in bands else bands[0]
    city_order = (
        cb[cb["hour_band"] == sort_band]
        .sort_values("cm_post_store", ascending=True)["city"]
        .tolist()
    )
    # Include any city present only in the other band
    for c in sorted(cb["city"].unique()):
        if c not in city_order:
            city_order.append(c)

    fig = go.Figure()
    for band, color, lbl in [("night", C_NIGHT, "Night (00–04)"), ("day", C_DAY, "Day (04–24)")]:
        if band not in bands:
            continue
        sub = cb[cb["hour_band"] == band].set_index("city").reindex(city_order).reset_index()
        fig.add_trace(
            go.Bar(
                x=sub["cm_post_store"],
                y=sub["city"],
                orientation="h",
                name=lbl,
                marker_color=color,
                text=["" if pd.isna(v) else format_inr_indian(v, 2, plus=True) for v in sub["cm_post_store"]],
                textposition="outside",
                textfont=dict(size=12, color=C_TEXT),
                hovertemplate="<b>%{y} · " + lbl + "</b><br>Margin per order: ₹%{x:.2f}<extra></extra>",
            )
        )
    fig.add_vline(x=0, line_color=C_TEXT, line_width=1)
    x_min = min(0.0, float(cb["cm_post_store"].min()) - 58.0)
    x_max = max(0.0, float(cb["cm_post_store"].max()) + 68.0)
    apply_chart_theme(fig, y_title="", x_title="Margin per order (₹)", height=height, show_legend=(len(bands) > 1))
    fig.update_layout(barmode="group")
    fig.update_xaxes(range=[x_min, x_max], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(categoryorder="array", categoryarray=city_order, showgrid=False)

    parts = []
    if "night" in bands:
        ns = cb[cb["hour_band"] == "night"].sort_values("cm_post_store")
        n_neg = int((ns["cm_post_store"] < 0).sum())
        if n_neg == len(ns):
            parts.append(f"Every city loses money at night ({ns.iloc[0]['city']} worst at {format_inr_indian(ns.iloc[0]['cm_post_store'], 2)})")
        elif n_neg == 0:
            parts.append(f"Every city is positive at night ({ns.iloc[-1]['city']} leads at {format_inr_indian(ns.iloc[-1]['cm_post_store'], 2, plus=True)})")
        else:
            parts.append(f"{n_neg} of {len(ns)} cities lose money at night")
    if "day" in bands:
        ds = cb[cb["hour_band"] == "day"].sort_values("cm_post_store")
        d_neg = int((ds["cm_post_store"] < 0).sum())
        if d_neg == 0:
            day_min_txt = format_inr_indian(float(ds.iloc[0]["cm_post_store"]), 2, plus=True)
            parts.append(
                f"earns at least {day_min_txt} by day"
                if "night" in bands
                else f"Every city earns at least {day_min_txt} by day"
            )
        else:
            parts.append(f"{d_neg} of {len(ds)} cities lose money by day")
    title = " and ".join(parts) if len(parts) == 2 and "earns" in parts[1] else "; ".join(parts)
    caption = (
        "Night and day are shown as separate bars so profitable day orders do not mask night losses."
        if len(bands) == 2
        else f"Showing {bands[0]} orders only; bars left of zero are losses and bars right of zero are gains."
    )
    return fig, title, caption


def make_hourly_orders_chart(df: pd.DataFrame, scenario: str, height: int = 270) -> tuple[go.Figure, str, str]:
    """Single-axis bar chart of delivered orders by hour 0-23 (bars start at zero)."""
    hr = summarize_by_group(df, ["order_hour"], scenario=scenario).set_index("order_hour").reindex(range(24)).reset_index()
    hr["orders_plot"] = hr["orders"].fillna(0).astype(int)
    colors = [C_NIGHT if h < 4 else C_DAY for h in hr["order_hour"]]
    fig = go.Figure(
        go.Bar(
            x=hr["order_hour"],
            y=hr["orders_plot"],
            marker_color=colors,
            text=[f"{int(v/1000):.0f}k" if v >= 1000 else (str(v) if v > 0 else "") for v in hr["orders_plot"]],
            textposition="outside",
            textfont=dict(size=12, color=C_TEXT),
            customdata=["Night" if h < 4 else "Day" for h in hr["order_hour"]],
            hovertemplate="<b>%{x}:00 IST (%{customdata})</b><br>Orders: %{y:,}<extra></extra>",
        )
    )
    apply_chart_theme(fig, y_title="Orders", x_title="Hour of day (IST)", height=height, show_legend=False)
    fig.update_xaxes(tickvals=[0, 3, 6, 9, 12, 15, 18, 21, 23], range=[-0.6, 23.6])
    fig.update_yaxes(range=[0, max(10.0, float(hr["orders_plot"].max()) * 1.24)])

    tot = int(hr["orders_plot"].sum())
    n_ord = int(hr.loc[hr["order_hour"] < 4, "orders_plot"].sum())
    share = 100.0 * n_ord / tot if tot > 0 else 0.0
    pk = hr.loc[hr["orders_plot"].idxmax()]
    title = f"Peak orders hit {int(pk['order_hour']):02d}:00 IST ({int(pk['orders_plot']):,})"
    caption = (
        f"Night hours (00:00–04:00, indigo) hold {share:.1f}% of this selection ({n_ord:,} of {tot:,} orders). "
        "No orders are placed at 04:00 or 05:00."
    )
    return fig, title, caption


def make_hourly_margin_chart(df: pd.DataFrame, scenario: str, height: int = 285) -> tuple[go.Figure, str, str]:
    """Single-axis margin-per-order line by hour 0-23 with gap at hours 4-5."""
    hr = summarize_by_group(df, ["order_hour"], scenario=scenario).set_index("order_hour").reindex(range(24)).reset_index()
    valid = hr.dropna(subset=["cm_post_store"])
    colors = [C_LOSS if (pd.notna(v) and v < 0) else C_GAIN for v in hr["cm_post_store"]]
    symbols = ["x" if (pd.notna(v) and v < 0) else "circle" for v in hr["cm_post_store"]]

    fig = go.Figure(
        go.Scatter(
            x=hr["order_hour"],
            y=hr["cm_post_store"],
            mode="lines+markers",
            connectgaps=False,
            line=dict(color=C_NEUTRAL, width=2),
            marker=dict(size=9, color=colors, symbol=symbols),
            hovertemplate="<b>%{x}:00 IST</b><br>Margin per order: ₹%{y:.2f}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.4)
    apply_chart_theme(fig, y_title="Margin per order (₹)", x_title="Hour of day (IST)", height=height, show_legend=False)
    fig.update_xaxes(tickvals=[0, 3, 6, 9, 12, 15, 18, 21, 23], range=[-0.6, 23.6])
    fig.update_yaxes(range=[min(-15.0, float(valid["cm_post_store"].min()) - 20.0), max(30.0, float(valid["cm_post_store"].max()) + 20.0)])

    n_hr = valid[valid["order_hour"] < 4]
    d_hr = valid[valid["order_hour"] >= 4]
    parts = []
    if not n_hr.empty:
        n_neg = int((n_hr["cm_post_store"] < 0).sum())
        n_tot = len(n_hr)
        n_avg = float((n_hr["cm_post_store"] * n_hr["orders"]).sum() / n_hr["orders"].sum())
        if n_neg == n_tot:
            parts.append(f"all {n_tot} night hours lose money (avg {format_inr_indian(n_avg, 2)})")
        elif n_neg == 0:
            parts.append(f"all {n_tot} night hours gain (avg {format_inr_indian(n_avg, 2, plus=True)})")
        else:
            parts.append(f"{n_neg} of {n_tot} night hours lose money")
    if not d_hr.empty:
        d_neg = int((d_hr["cm_post_store"] < 0).sum())
        d_tot = len(d_hr)
        if d_neg == 0:
            day_min_hr = format_inr_indian(float(d_hr["cm_post_store"].min()), 2, plus=True)
            parts.append(f"all {d_tot} day hours earn at least {day_min_hr}")
        else:
            parts.append(f"{d_neg} of {d_tot} day hours lose money")
    title = "Margin by hour: " + "; ".join(parts)
    caption = "Gap at 04:00–05:00 IST marks hours with zero orders. Crosses sit below ₹0; circles sit at or above ₹0."
    return fig, title, caption


def make_weekday_heatmap(df: pd.DataFrame, height: int = 300) -> tuple[go.Figure, str, str]:
    """Single-hue sequential weekday x hour orders heatmap."""
    mat = weekday_hour_matrix(df)
    fig = go.Figure(
        go.Heatmap(
            z=mat.to_numpy(),
            x=[f"{h:02d}" for h in mat.columns],
            y=mat.index.tolist(),
            colorscale=[[0.0, "#F8FAFC"], [0.35, "#C7D2FE"], [0.7, "#6366F1"], [1.0, C_NIGHT]],
            colorbar=dict(title="Orders", tickfont=dict(size=12)),
            hovertemplate="<b>%{y} %{x}:00 IST</b><br>Orders: %{z:,}<extra></extra>",
        )
    )
    apply_chart_theme(fig, y_title="", x_title="Hour of day (IST)", height=height, show_legend=False)
    fig.update_xaxes(tickvals=["00", "03", "06", "09", "12", "15", "18", "21", "23"])
    fig.update_yaxes(autorange="reversed", showgrid=False)

    arr = mat.to_numpy()
    r_i, c_i = np.unravel_index(int(arr.argmax()), arr.shape)
    pk_day = mat.index[r_i]
    pk_hr = int(mat.columns[c_i])
    pk_val = int(arr[r_i, c_i])
    title = f"Busiest slot is {pk_day} at {pk_hr:02d}:00 IST ({pk_val:,} orders)"
    caption = "Darker indigo cells hold more orders; blank cells mean zero orders placed in that weekday and hour."
    return fig, title, caption


def make_weekly_lift_chart(wk: pd.DataFrame, height: int = 320) -> tuple[go.Figure, str, str]:
    """Weekly night order lift % with shaded 95% bootstrap confidence band."""
    x = wk["post_week_num"].tolist()
    y = wk["lift_pct"].tolist()
    lo = wk["lift_ci_low"].tolist()
    hi = wk["lift_ci_high"].tolist()

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x + x[::-1],
            y=hi + lo[::-1],
            fill="toself",
            fillcolor="rgba(55, 48, 163, 0.14)",
            line=dict(color="rgba(55, 48, 163, 0.0)"),
            name="Likely range (95%)",
            hoverinfo="skip",
        )
    )
    labels = [f"{v:+.2f}%" if abs(v) < 0.1 else f"{v:+.1f}%" for v in y]
    fig.add_trace(
        go.Scatter(
            x=x,
            y=y,
            mode="lines+markers+text",
            name="Lift vs control",
            line=dict(color=C_NIGHT, width=2.5),
            marker=dict(size=8, color=C_NIGHT),
            text=labels,
            textposition="top center",
            textfont=dict(size=12, color=C_TEXT),
            hovertemplate="<b>Week %{x}</b><br>Lift: %{y:+.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.4)
    apply_chart_theme(fig, y_title="Order lift (%)", x_title="Week since launch (1 to 8)", height=height, show_legend=True)
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(range=[-16, 56])
    w1, w8 = wk.iloc[0], wk.iloc[-1]
    title = f"Free-delivery lift faded from {w1['lift_pct']:+.1f}% in week 1 to {w8['lift_pct']:+.2f}% in week 8"
    caption = (
        f"Shaded area is the likely range (95%). In week 8 it spans {w8['lift_ci_low']:+.1f}% to {w8['lift_ci_high']:+.1f}%, "
        "so there is no measurable lift."
    )
    return fig, title, caption


def make_store_density_chart(be_df: pd.DataFrame, height: int = 430) -> tuple[go.Figure, str, str]:
    """Night orders per store-night grouped by city, with break-even marker & gap labelled once per city."""
    city_avg = (
        be_df.groupby("city", as_index=False)
        .agg(avg_act=("actual_ord_per_sn", "mean"), be=("breakeven_ord_per_sn", "mean"))
        .sort_values("avg_act", ascending=True)
    )
    city_order = city_avg["city"].tolist()
    ordered_parts = []
    for c in city_order:
        part = be_df[be_df["city"] == c].sort_values("actual_ord_per_sn", ascending=True)
        ordered_parts.append(part)
    ordered = pd.concat(ordered_parts, ignore_index=True)
    ordered["label"] = ordered["store_id"] + " · " + ordered["city"].str[:3]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=ordered["actual_ord_per_sn"],
            y=ordered["label"],
            orientation="h",
            name="Actual orders / store-night",
            marker_color=C_NIGHT,
            text=[f"{v:.1f}" for v in ordered["actual_ord_per_sn"]],
            textposition="inside",
            insidetextanchor="end",
            textfont=dict(size=12, color="#FFFFFF"),
            hovertemplate="<b>%{y}</b><br>Actual: %{x:.1f} per store-night<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ordered["breakeven_ord_per_sn"],
            y=ordered["label"],
            mode="markers",
            name="Break-even target",
            marker=dict(symbol="diamond", size=10, color=C_TEXT, line=dict(color="#FFFFFF", width=1)),
            hovertemplate="<b>%{y}</b><br>Break-even: %{x:.1f} per store-night<extra></extra>",
        )
    )
    # Add gap label ONCE per city (anchored on the right of each city's top store bar)
    max_x = max(float(ordered["breakeven_ord_per_sn"].max()), float(ordered["actual_ord_per_sn"].max()))
    for _, cr in city_avg.iterrows():
        c_rows = ordered[ordered["city"] == cr["city"]]
        mid_label = c_rows.iloc[len(c_rows) // 2]["label"]
        gap = float(cr["avg_act"] - cr["be"])
        gap_txt = f"{'+' if gap > 0 else ('−' if gap < 0 else '')}{abs(gap):.1f}"
        fig.add_annotation(
            x=max_x + 2.0,
            y=mid_label,
            text=f"<b>{cr['city']}</b><br>{gap_txt}/night",
            showarrow=False,
            xanchor="left",
            align="left",
            font=dict(size=12, color=C_TEXT),
        )

    apply_chart_theme(fig, y_title="", x_title="Delivered orders per store-night", height=height, show_legend=True)
    fig.update_xaxes(range=[0, max_x + 34], showgrid=True)
    fig.update_yaxes(categoryorder="array", categoryarray=ordered["label"].tolist(), showgrid=False)
    n_below = int((ordered["actual_ord_per_sn"] < ordered["breakeven_ord_per_sn"]).sum())
    title = f"All {len(ordered)} stores are below break-even; Gurugram and Hyderabad are furthest away" if n_below == len(ordered) else f"{n_below} of {len(ordered)} stores sit below break-even"
    caption = "All 16 night-enabled stores fall short of break-even (black diamonds). Gap labels show each city's average shortfall per store-night."
    return fig, title, caption


def make_4a_ci_chart(b4a: dict, height: int = 260) -> tuple[go.Figure, str, str]:
    """Horizontal 95% CI dot plot comparing randomised ITT and observational matched DiD."""
    r = b4a["randomised_itt"]
    m = b4a["matched_did_att"]
    u = b4a["sensitivities"]["unmatched_did"]
    o = b4a["sensitivities"]["exact_1to1_match_did"]

    rows = [
        ("1:1 exact match DiD<br>(observational)", o["did_estimate"], o["ci_low"], o["ci_high"], C_NEUTRAL, "circle"),
        ("Unmatched DiD<br>(observational)", u["did_estimate"], u["ci_low"], u["ci_high"], C_NEUTRAL, "circle"),
        ("Matched DiD, ATT<br>(observational)", m["did_estimate"], m["ci_low"], m["ci_high"], C_NIGHT, "square"),
        ("Randomised ITT<br>(causal experiment)", r["diff"], r["ci_low"], r["ci_high"], C_GAIN, "diamond"),
    ]
    fig = go.Figure()
    for lbl, est, lo, hi, color, sym in rows:
        fig.add_trace(
            go.Scatter(
                x=[est],
                y=[lbl],
                mode="markers+text",
                marker=dict(size=11, color=color, symbol=sym, line=dict(color="#FFFFFF", width=1)),
                error_x=dict(type="data", symmetric=False, array=[hi - est], arrayminus=[est - lo], color=color, thickness=2, width=6),
                text=[f"{est:+.3f}"],
                textposition="top center",
                textfont=dict(size=12, color=C_TEXT),
                showlegend=False,
                hovertemplate=f"<b>{lbl.replace('<br>', ' ')}</b><br>Estimate: {est:+.4f}<br>95% CI: [{lo:+.4f}, {hi:+.4f}]<extra></extra>",
            )
        )
    fig.add_vline(x=0, line_dash="dash", line_color=C_LOSS, line_width=1.4)
    apply_chart_theme(fig, y_title="", x_title="Change in day orders per user (8 weeks)", height=height, show_legend=False)
    fig.update_layout(margin=dict(l=8, r=12, t=26, b=42))
    fig.update_xaxes(range=[-0.16, 0.14], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(range=[-0.55, 3.7], showgrid=False)
    title = "No clear daytime order lift in either the experiment or matched comparison"
    caption = (
        "All four likely ranges (95%) cross zero (red dashed line). "
        "Diamond = randomised experiment (causal); square/circles = observational comparisons (do not prove cause)."
    )
    return fig, title, caption


def make_experiment_effects_charts(itt_df: pd.DataFrame, height: int = 250) -> tuple[tuple[go.Figure, str, str], tuple[go.Figure, str, str]]:
    """Two single-unit horizontal 95% CI dot plots: (orders/user, margin INR/user)."""
    idx = itt_df.set_index("metric")

    def _build(specs, x_title, fmt_fn, x_pad):
        fig = go.Figure()
        los, his = [], []
        for lbl, metric in specs:
            r = idx.loc[metric]
            est, lo, hi, pval = float(r["diff"]), float(r["ci_low"]), float(r["ci_high"]), float(r["p_value"])
            sig = pval < 0.05
            color = C_GAIN if (sig and est > 0) else (C_LOSS if (sig and est < 0) else C_NEUTRAL)
            sym = "diamond" if sig else "circle"
            los.append(lo)
            his.append(hi)
            fig.add_trace(
                go.Scatter(
                    x=[est],
                    y=[lbl],
                    mode="markers+text",
                    marker=dict(size=11, color=color, symbol=sym, line=dict(color="#FFFFFF", width=1)),
                    error_x=dict(type="data", symmetric=False, array=[hi - est], arrayminus=[est - lo], color=color, thickness=2.2, width=6),
                    text=[fmt_fn(est)],
                    textposition="top center",
                    textfont=dict(size=12, color=C_TEXT),
                    showlegend=False,
                    hovertemplate=f"<b>{lbl}</b><br>Diff: {fmt_fn(est)}<br>95% likely range: [{fmt_fn(lo)}, {fmt_fn(hi)}]<br>p = {'<0.0001' if pval < 0.0001 else f'{pval:.4f}'}<extra></extra>",
                )
            )
        fig.add_vline(x=0, line_dash="dash", line_color=C_TEXT, line_width=1.3)
        apply_chart_theme(fig, y_title="", x_title=x_title, height=height, show_legend=False)
        fig.update_layout(margin=dict(l=8, r=12, t=26, b=42))
        x_lo = min(0.0, min(los)) - x_pad
        x_hi = max(0.0, max(his)) + x_pad
        fig.update_xaxes(range=[x_lo, x_hi], showgrid=True, gridcolor=C_GRID)
        fig.update_yaxes(range=[-0.55, len(specs) - 0.3], showgrid=False)
        return fig

    ord_specs = [
        ("Total orders", "total_orders"),
        ("Day orders", "day_orders"),
        ("Night orders", "night_orders"),
    ]
    fig_ord = _build(ord_specs, "Change per assigned user (orders, 8 weeks)", lambda v: f"{v:+.3f}", 0.03)
    ord_title = f"Night orders rose {idx.loc['night_orders','diff']:+.3f}/user; day orders did not clearly move"
    ord_cap = "Diamond = statistically significant (p < 0.05); circle = range crosses zero. Includes all 42,000 assigned users."

    cm_specs = [
        ("Total margin", "total_cm_primary"),
        ("Day margin", "day_cm_primary"),
        ("Night margin", "night_cm_primary"),
    ]
    fig_cm = _build(cm_specs, "Change per assigned user (₹, before store cost & refunds)", lambda v: format_inr_indian(v, 2, plus=True), 4.0)
    cm_title = f"Free delivery cost {format_inr_indian(abs(float(idx.loc['total_cm_primary','diff'])), 2)} more per user overall"
    cm_cap = "Night fee loss (−₹12.48/user) outweighed the uncertain day change (+₹5.01/user, crosses zero)."
    return (fig_ord, ord_title, ord_cap), (fig_cm, cm_title, cm_cap)


def make_city_exploratory_lift_chart(city_df: pd.DataFrame, height: int = 250) -> tuple[go.Figure, str, str]:
    """Horizontal 95% CI dot plot of exploratory city night-order lift %."""
    cdf = city_df.sort_values("night_orders_lift_pct", ascending=True).reset_index(drop=True)
    fig = go.Figure()
    for r in cdf.itertuples():
        sig = float(r.night_orders_p_holm) < 0.05
        color = C_NIGHT if sig else C_NEUTRAL
        sym = "diamond" if sig else "circle"
        est, lo, hi = float(r.night_orders_lift_pct), float(r.night_orders_lift_ci_low), float(r.night_orders_lift_ci_high)
        fig.add_trace(
            go.Scatter(
                x=[est],
                y=[r.city],
                mode="markers+text",
                marker=dict(size=11, color=color, symbol=sym, line=dict(color="#FFFFFF", width=1)),
                error_x=dict(type="data", symmetric=False, array=[hi - est], arrayminus=[est - lo], color=color, thickness=2.2, width=6),
                text=[f"{est:+.1f}%"],
                textposition="top center",
                textfont=dict(size=12, color=C_TEXT),
                showlegend=False,
                hovertemplate=f"<b>{r.city} (exploratory)</b><br>Lift: {est:+.2f}%<br>95% CI: [{lo:+.1f}%, {hi:+.1f}%]<br>Adjusted p: {'<0.0001' if r.night_orders_p_holm < 0.0001 else f'{r.night_orders_p_holm:.4f}'}<extra></extra>",
            )
        )
    fig.add_vline(x=0, line_dash="dash", line_color=C_LOSS, line_width=1.3)
    apply_chart_theme(fig, y_title="", x_title="Night-order lift vs control (%)", height=height, show_legend=False)
    fig.update_layout(margin=dict(l=8, r=12, t=26, b=42))
    fig.update_xaxes(range=[-6, max(40.0, float(cdf["night_orders_lift_ci_high"].max()) + 6.0)], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(range=[-0.55, len(cdf) - 0.3], showgrid=False)
    title = "Exploratory: Gurugram and Mumbai show the highest 8-week lifts"
    caption = "Subgroups were not powered separately. Diamond = Holm-adjusted p < 0.05; circle = crosses zero (Hyderabad)."
    return fig, title, caption


def make_sim_city_bar(sim_df: pd.DataFrame, fee_inr: int, refund_lbl: str, rider_cost: float, height: int = 270) -> tuple[go.Figure, str, str]:
    """Horizontal bar chart of projected 8-week night result by city, starting at zero."""
    ordered = sim_df.sort_values("net_result_lakh", ascending=True).reset_index(drop=True)
    colors = [C_GAIN if v >= 0 else C_LOSS for v in ordered["net_result_lakh"]]
    labels = [f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.2f}L" for v in ordered["net_result_lakh"]]
    fig = go.Figure(
        go.Bar(
            x=ordered["net_result_lakh"],
            y=ordered["city"],
            orientation="h",
            marker_color=colors,
            text=labels,
            textposition="outside",
            textfont=dict(size=12, color=C_TEXT),
            customdata=np.stack([ordered["stores"], ordered["retained_pct"], ordered["unit_margin"]], axis=-1),
            hovertemplate=(
                "<b>%{y}</b><br>8-week result: %{text}<br>"
                "Stores: %{customdata[0]:.0f} · Retained: %{customdata[1]:.0f}%<br>"
                "Unit margin (pre-store): ₹%{customdata[2]:.2f}<extra></extra>"
            ),
        )
    )
    fig.add_vline(x=0, line_color=C_TEXT, line_width=1.2)
    x_min = min(-0.6, float(ordered["net_result_lakh"].min()) - 0.95)
    x_max = max(0.8, float(ordered["net_result_lakh"].max()) + 0.95)
    apply_chart_theme(fig, y_title="", x_title="Projected 8-week result (₹ lakh)", height=height, show_legend=False)
    fig.update_xaxes(range=[x_min, x_max], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(categoryorder="array", categoryarray=ordered["city"].tolist(), showgrid=False)

    tot = float(ordered["net_result_8wk"].sum())
    n_pos = int((ordered["net_result_lakh"] >= 0).sum())
    title = f"Projection: {n_pos} of {len(ordered)} cities break even at ₹{fee_inr} fee ({refund_lbl}, ₹{rider_cost:.0f} rider)"
    caption = f"Total 8-week projection is {'+' if tot > 0 else ('−' if tot < 0 else '')}₹{abs(tot)/1e5:.2f} lakh. Green bars gain; red bars lose."
    return fig, title, caption


def make_delivery_sla_tail_chart(df: pd.DataFrame, height: int = 265) -> tuple[go.Figure, str, str]:
    """DoorDash/Uber-style speed tail-risk chart: P50, Mean, P90 vs Promise by band."""
    bands = [b for b in ("night", "day") if b in df["hour_band"].unique()]
    metrics = [("Promised SLA", "prom"), ("Median (P50)", "p50"), ("Mean", "mean"), ("90th pct (P90)", "p90")]
    fig = go.Figure()
    for band, color, lbl in [("night", C_NIGHT, "Night (00–04)"), ("day", C_DAY, "Day (04–24)")]:
        if band not in bands:
            continue
        sub = df[df["hour_band"] == band]
        dm = sub["delivered_minutes"].dropna().to_numpy(dtype=np.float64)
        vals = {
            "prom": float(sub["promised_minutes"].mean()),
            "p50": float(np.percentile(dm, 50)),
            "mean": float(dm.mean()),
            "p90": float(np.percentile(dm, 90)),
        }
        ys = [vals[k] for _, k in metrics]
        fig.add_trace(
            go.Bar(
                x=[m[0] for m in metrics],
                y=ys,
                name=lbl,
                marker_color=color,
                text=[f"{v:.1f}m" for v in ys],
                textposition="outside",
                textfont=dict(size=12, color=C_TEXT),
                hovertemplate="<b>%{x} · " + lbl + "</b><br>%{y:.2f} min<extra></extra>",
            )
        )
    apply_chart_theme(fig, y_title="Minutes", x_title="", height=height, show_legend=(len(bands) > 1))
    fig.update_layout(barmode="group")
    max_y = max(18.0, float(df["delivered_minutes"].quantile(0.95)) + 3.0)
    fig.update_yaxes(range=[0, max_y])

    parts = []
    for b in bands:
        sub = df[df["hour_band"] == b]
        p90 = float(sub["delivered_minutes"].quantile(0.90))
        pr = float(sub["promised_minutes"].mean())
        parts.append(f"{b.title()} P90 is {p90:.1f}m vs {pr:.0f}m promise")
    title = "Delivery tail risk: " + "; ".join(parts)
    caption = "P90 is the time within which 90% of orders arrive. Both bands exceed their promised minutes at the tail."
    return fig, title, caption


def make_weekly_trend_charts(
    wk_tbl: pd.DataFrame, height: int = 250
) -> tuple[tuple[go.Figure, str, str], tuple[go.Figure, str, str]]:
    """Aligned single-axis weekly orders and margin-per-order trends (zero dual axes)."""
    bands = [b for b in ("night", "day") if b in wk_tbl["hour_band"].unique()]
    fig_o = go.Figure()
    fig_m = go.Figure()
    for band, color, sym, lbl in [
        ("night", C_NIGHT, "square", "Night (00–04)"),
        ("day", C_DAY, "circle", "Day (04–24)"),
    ]:
        if band not in bands:
            continue
        sub = wk_tbl[wk_tbl["hour_band"] == band].sort_values("week_num")
        fig_o.add_trace(
            go.Scatter(
                x=sub["week_num"],
                y=sub["orders"],
                mode="lines+markers",
                name=lbl,
                line=dict(color=color, width=2.4),
                marker=dict(size=7, color=color, symbol=sym),
                hovertemplate="<b>Week %{x} · " + lbl + "</b><br>Orders: %{y:,}<extra></extra>",
            )
        )
        fig_m.add_trace(
            go.Scatter(
                x=sub["week_num"],
                y=sub["cm_post_store"],
                mode="lines+markers",
                name=lbl,
                line=dict(color=color, width=2.4),
                marker=dict(size=7, color=color, symbol=sym),
                hovertemplate="<b>Week %{x} · " + lbl + "</b><br>Margin/order: ₹%{y:.2f}<extra></extra>",
            )
        )
    fig_m.add_hline(y=0, line_dash="dash", line_color=C_LOSS, line_width=1.3)
    apply_chart_theme(fig_o, y_title="Orders", x_title="Dataset week (9 = launch)", height=height, show_legend=(len(bands) > 1))
    apply_chart_theme(fig_m, y_title="Margin per order (₹)", x_title="Dataset week (9 = launch)", height=height, show_legend=(len(bands) > 1))
    fig_o.update_xaxes(dtick=1)
    fig_m.update_xaxes(dtick=1)
    fig_o.update_yaxes(range=[0, float(wk_tbl["orders"].max()) * 1.18])
    y_lo = min(-10.0, float(wk_tbl["cm_post_store"].min()) - 14.0)
    y_hi = max(15.0, float(wk_tbl["cm_post_store"].max()) + 16.0)
    fig_m.update_yaxes(range=[y_lo, y_hi])

    t_o = "Weekly order volume stays steady across active weeks"
    c_o = "Tracks delivered orders per week by band (no dual axes). Night launched in week 9."
    if "night" in bands:
        ns = wk_tbl[wk_tbl["hour_band"] == "night"]
        n_neg = int((ns["cm_post_store"] < 0).sum())
        if n_neg == len(ns):
            t_m = f"Night loses money in all {len(ns)} active weeks ({format_inr_indian(float(ns['cm_post_store'].max()), 2)} best)"
        elif n_neg == 0:
            t_m = f"Night earns positive margin in all {len(ns)} active weeks (at least {format_inr_indian(float(ns['cm_post_store'].min()), 2, plus=True)})"
        else:
            t_m = f"Night loses money in {n_neg} of {len(ns)} active weeks"
    else:
        ds = wk_tbl[wk_tbl["hour_band"] == "day"]
        t_m = f"Day earns at least {format_inr_indian(float(ds['cm_post_store'].min()), 2, plus=True)} every week"
    c_m = "Weekly margin per order after fixed night store share; red dashed line marks ₹0 break-even."
    return (fig_o, t_o, c_o), (fig_m, t_m, c_m)


def make_forecast_model_backtest_chart(bt_df: pd.DataFrame, height: int = 230) -> tuple[go.Figure, str, str]:
    """Horizontal MAE bar chart comparing the 3 rolling-backtest forecasting models."""
    d = bt_df.sort_values("mae", ascending=False).copy()
    colors = [C_GAIN if bool(w) else C_NEUTRAL for w in d["is_winner"]]
    labels = [
        f"{float(r.mae):.2f} ord/day ({float(r.mape_pct):.1f}% MAPE){' ★ Winner' if r.is_winner else ''}"
        for r in d.itertuples()
    ]
    fig = go.Figure(
        go.Bar(
            x=d["mae"],
            y=d["model_label"],
            orientation="h",
            marker=dict(color=colors),
            text=labels,
            textposition="outside",
            textfont=dict(size=12, color=C_TEXT),
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>MAE: %{x:.3f} ord/day<extra></extra>",
        )
    )
    apply_chart_theme(fig, x_title="Rolling backtest MAE (orders/city-day, lower is better)", height=height, show_legend=False)
    fig.update_xaxes(range=[0, float(d["mae"].max()) * 1.55], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(showgrid=False)
    win = bt_df[bt_df["is_winner"]].iloc[0]
    title = f"Winner by rolling backtest: {win['model_label']} ({float(win['mae']):.2f} ord/day MAE)"
    caption = "Expanding-window backtest across weeks 13–16 (112 city-day forecasts per model, never random splits). Green bar marks the lowest-error model."
    return fig, title, caption


def make_forecast_trajectory_chart(
    fc_df: pd.DataFrame,
    store_nights_df: pd.DataFrame,
    b4b_sum: dict,
    city_choice: str = "All 4 cities",
    height: int = 310,
) -> tuple[go.Figure, str, str]:
    """Daily night orders: last 4 historical weeks + 4-week forecast with 90% PI & BE line."""
    sn = store_nights_df.copy()
    sn["date"] = pd.to_datetime(sn["night_date_ist"])
    fc = fc_df.copy()
    fc["date"] = pd.to_datetime(fc["date"])

    if city_choice == "All 4 cities":
        hist = sn.groupby("date", as_index=False)["delivered_night_orders"].sum().sort_values("date").tail(28)
        f = fc.groupby("date", as_index=False)[["today_pred", "today_lo90", "today_hi90", "fee25_pred"]].sum().sort_values("date")
        # Approximate pooled 90% PI band from summary total residual std
        sig = float(b4b_sum["overall_total_resid_std"])
        f["today_lo90"] = np.clip(f["today_pred"] - 1.64485 * sig, 0.0, None)
        f["today_hi90"] = f["today_pred"] + 1.64485 * sig
        # Sum of 4-store break-even across cities (primary fee mix) & planned-store BE (₹25 fee)
        be_line_today = sum(float(c["be_ord_per_sn_today"]) * 4.0 for c in b4b_sum["city_summary"])
        be_line_plan = sum(float(c["be_ord_per_sn_fee25"]) * int(c["planned_stores"]) for c in b4b_sum["city_summary"])
        be_lbl_today = f"4-store BE (today mix): {be_line_today:.0f}/d"
        be_lbl_plan = f"Plan BE (4/4/2/2, ₹25): {be_line_plan:.0f}/d"
        avg_fc_t = float(f["today_pred"].mean())
        avg_fc_25 = float(f["fee25_pred"].mean())
    else:
        hist = sn[sn["city"] == city_choice].groupby("date", as_index=False)["delivered_night_orders"].sum().sort_values("date").tail(28)
        f = fc[fc["city"] == city_choice].sort_values("date").copy()
        cs = [c for c in b4b_sum["city_summary"] if c["city"] == city_choice][0]
        be_line_today = float(cs["be_ord_per_sn_today"]) * 4.0
        be_line_plan = float(cs["be_ord_per_sn_fee25"]) * int(cs["planned_stores"])
        be_lbl_today = f"4-store BE (today): {be_line_today:.0f}/d"
        be_lbl_plan = f"{cs['planned_stores']}-store BE (₹25): {be_line_plan:.0f}/d"
        avg_fc_t = float(f["today_pred"].mean())
        avg_fc_25 = float(f["fee25_pred"].mean())

    fig = go.Figure()
    # Shaded 90% PI for today fee mix
    fig.add_trace(
        go.Scatter(
            x=pd.concat([f["date"], f["date"].iloc[::-1]]),
            y=pd.concat([f["today_hi90"], f["today_lo90"].iloc[::-1]]),
            fill="toself",
            fillcolor="rgba(55, 48, 163, 0.12)",
            line=dict(color="rgba(0,0,0,0)"),
            name="90% range (today mix)",
            hoverinfo="skip",
        )
    )
    # Actual history (W13-W16)
    fig.add_trace(
        go.Scatter(
            x=hist["date"],
            y=hist["delivered_night_orders"],
            mode="lines+markers",
            name="Actual (W13–W16)",
            line=dict(color=C_TEXT, width=2.0),
            marker=dict(size=4.5, color=C_TEXT),
            hovertemplate="%{x|%d %b}: <b>%{y:.0f}</b> orders<extra>Actual</extra>",
        )
    )
    # Forecast: today's fee mix
    fig.add_trace(
        go.Scatter(
            x=f["date"],
            y=f["today_pred"],
            mode="lines",
            name="Forecast: today fee mix",
            line=dict(color=C_NIGHT, width=2.3, dash="dash"),
            hovertemplate="%{x|%d %b}: <b>%{y:.1f}</b> orders<extra>Today mix</extra>",
        )
    )
    # Forecast: ₹25 fee restored (PROJECTION)
    fig.add_trace(
        go.Scatter(
            x=f["date"],
            y=f["fee25_pred"],
            mode="lines",
            name="Forecast: ₹25 fee restored",
            line=dict(color=C_GAIN, width=2.5),
            hovertemplate="%{x|%d %b}: <b>%{y:.1f}</b> orders<extra>₹25 restored</extra>",
        )
    )
    # Break-even reference lines
    fig.add_hline(
        y=be_line_today, line_dash="dot", line_color=C_LOSS, line_width=1.4,
        annotation_text=be_lbl_today, annotation_position="top left",
        annotation_font=dict(size=12, color=C_LOSS),
    )
    fig.add_hline(
        y=be_line_plan, line_dash="dashdot", line_color=C_GAIN, line_width=1.2,
        annotation_text=be_lbl_plan, annotation_position="bottom left",
        annotation_font=dict(size=12, color=C_GAIN),
    )
    # Vertical launch boundary for forecast window
    fig.add_vline(x="2026-11-22 12:00:00", line_dash="dot", line_color=C_NEUTRAL, line_width=1.1)

    apply_chart_theme(fig, y_title="Night orders / day", x_title="Date (IST)", height=height, show_legend=True)
    y_max = max(float(hist["delivered_night_orders"].max()), float(f["today_hi90"].max()), be_line_today) * 1.12
    fig.update_yaxes(range=[0, y_max])
    fig.update_xaxes(tickformat="%d %b")

    title = (
        f"{city_choice}: {avg_fc_t:,.0f}/night (today mix) vs {avg_fc_25:,.0f}/night (₹25 fee) [PROJECTION]"
    )
    caption = (
        "Solid black line shows actual W13–W16 orders; shaded purple band is the empirical 90% range from rolling backtest errors. "
        "₹25 fee curve scales proportionally from each city's control arm."
    )
    return fig, title, caption
