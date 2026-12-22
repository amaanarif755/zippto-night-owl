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
            text=[f"{'+' if v > 0 else ('−' if v < 0 else '')}₹{abs(v):.0f}" for v in vals],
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
    y_lo = min(-40.0, total_cm - 26.0, store - 20.0) if total_cm < 0 else -12.0
    y_hi = max(gm_goods + fee + 30.0, 140.0)
    fig.update_yaxes(range=[y_lo, y_hi])

    label = band.title()
    state = "earns" if total_cm >= 0 else "loses"
    title = f"{label} {state} {format_inr_indian(abs(total_cm), 2)} per order"
    if band == "night" and store < 0:
        caption = (
            f"Each night order leaves {format_inr_indian(pre_store, 2, plus=True)} before store cost, "
            f"minus {format_inr_indian(abs(store), 2)} store share = {format_inr_indian(total_cm, 2, plus=True)} per order."
        )
    else:
        caption = (
            f"Each {band} order leaves {format_inr_indian(pre_store, 2, plus=True)} before store cost "
            f"and {format_inr_indian(total_cm, 2, plus=True)} per order overall."
        )
    return fig, title, caption


def make_margin_by_city(df: pd.DataFrame, scenario: str, height: int = 310) -> tuple[go.Figure, str, str]:
    """Horizontal bar chart of margin per order by city (starts at zero)."""
    ct = summarize_by_group(df, ["city"], scenario=scenario).sort_values("cm_post_store", ascending=True)
    colors = [C_GAIN if v >= 0 else C_LOSS for v in ct["cm_post_store"]]
    fig = go.Figure(
        go.Bar(
            x=ct["cm_post_store"],
            y=ct["city"],
            orientation="h",
            marker_color=colors,
            text=[format_inr_indian(v, 2, plus=True) for v in ct["cm_post_store"]],
            textposition="outside",
            textfont=dict(size=12, color=C_TEXT),
            hovertemplate="<b>%{y}</b><br>Margin per order: ₹%{x:.2f}<extra></extra>",
        )
    )
    fig.add_vline(x=0, line_color=C_TEXT, line_width=1)
    x_min = min(0.0, float(ct["cm_post_store"].min()) - 28.0)
    x_max = max(0.0, float(ct["cm_post_store"].max()) + 28.0)
    apply_chart_theme(fig, y_title="", x_title="Margin per order (₹)", height=height, show_legend=False)
    fig.update_xaxes(range=[x_min, x_max], showgrid=True, gridcolor=C_GRID)
    fig.update_yaxes(showgrid=False)

    worst = ct.iloc[0]
    best = ct.iloc[-1]
    if best["cm_post_store"] < 0:
        title = f"Every city loses money per order; {worst['city']} is lowest"
    elif worst["cm_post_store"] < 0:
        title = f"{worst['city']} loses {format_inr_indian(abs(worst['cm_post_store']), 2)} per order; {best['city']} leads"
    else:
        title = f"Every city is positive; {best['city']} earns the most per order"
    caption = (
        f"Range across {len(ct)} cities in this selection: "
        f"{worst['city']} {format_inr_indian(worst['cm_post_store'], 2, plus=True)} to "
        f"{best['city']} {format_inr_indian(best['cm_post_store'], 2, plus=True)} per order."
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
            parts.append(f"all {d_tot} day hours earn {format_inr_indian(float(d_hr['cm_post_store'].min()), 0, plus=True)} or more")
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
    """Night orders per store-night in night colour with break-even marker per store."""
    ordered = be_df.sort_values(["city", "actual_ord_per_sn"], ascending=[True, True]).copy()
    ordered["label"] = ordered["store_id"] + " · " + ordered["city"].str[:3]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=ordered["actual_ord_per_sn"],
            y=ordered["label"],
            orientation="h",
            name="Actual orders per store-night",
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
    apply_chart_theme(fig, y_title="", x_title="Delivered orders per store-night", height=height, show_legend=True)
    fig.update_xaxes(range=[0, max(float(ordered["breakeven_ord_per_sn"].max()), float(ordered["actual_ord_per_sn"].max())) + 10], showgrid=True)
    fig.update_yaxes(categoryorder="array", categoryarray=ordered["label"].tolist(), showgrid=False)
    title = "All 16 stores sit below break-even; Gurugram and Hyderabad are furthest away"
    caption = "Indigo bars show actual orders per store-night; black diamonds mark each city's break-even target."
    return fig, title, caption
