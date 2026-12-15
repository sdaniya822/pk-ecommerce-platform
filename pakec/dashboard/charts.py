"""Plotly figure builders with one consistent, validated visual system.

Colors come from the reference data-viz palette: Daraz = categorical slot 1
(blue), Telex = slot 2 (orange) - an adjacent pair validated for colour-vision
deficiency. Identity is never colour-alone: every multi-series chart has a
legend. Grid and axes are recessive, marks are thin, one y-axis only.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

STORE_COLORS = {"Daraz": "#257de0", "Telex (Telemart)": "#f47230"}
SINGLE = "#257de0"
GOOD, CRITICAL = "#0aac23", "#dc3c3d"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"


def _layout(fig: go.Figure, title: str | None = None, height: int = 360, yprefix: str = "") -> go.Figure:
    fig.update_layout(
        title={"text": title, "x": 0, "xanchor": "left", "font": {"size": 15, "color": INK}} if title else None,
        height=height,
        margin={"l": 8, "r": 8, "t": 48 if title else 16, "b": 8},
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font={"family": FONT, "color": INK2, "size": 12},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 1, "xanchor": "right", "title": None},
        hoverlabel={"bgcolor": "#ffffff", "bordercolor": AXIS, "font": {"color": INK, "family": FONT}},
        bargap=0.25,
        bargroupgap=0.08,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="", automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS, tickprefix=yprefix, automargin=True, separatethousands=True)
    return fig


def empty(message: str, height: int = 260) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, showarrow=False, font={"size": 14, "color": INK2}, xref="paper", yref="paper", x=0.5, y=0.5)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _layout(fig, height=height)


def comparison_bars(df: pd.DataFrame) -> go.Figure:
    """Grouped bars: one group per matched product, Daraz vs Telex price."""
    if df.empty:
        return empty("No confirmed matches for this filter")
    df = df.copy()
    df["label"] = df["telex_name"].str.slice(0, 38)
    fig = go.Figure()
    for store, col, name_col in (("Daraz", "daraz_price", "daraz_name"), ("Telex (Telemart)", "telex_price", "telex_name")):
        fig.add_bar(
            x=df["label"], y=df[col], name=store, marker_color=STORE_COLORS[store],
            marker_line_color="#ffffff", marker_line_width=2, marker_cornerradius=4,
            customdata=df[[name_col, "confidence_level"]],
            hovertemplate=f"<b>{store}</b><br>%{{customdata[0]}}<br>Rs %{{y:,.0f}}<br>match: %{{customdata[1]}}<extra></extra>",
        )
    fig.update_layout(barmode="group", xaxis_tickangle=-30)
    return _layout(fig, "Price by store for matched products (PKR)", height=440, yprefix="Rs ")


def history_lines(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty("No recorded prices for this selection")
    fig = go.Figure()
    for (store, pname), g in df.groupby(["store", "product_name"]):
        g = g.sort_values("full_date")
        fig.add_scatter(
            x=g["full_date"], y=g["current_price"], mode="lines+markers", name=f"{store}: {pname[:40]}",
            line={"width": 2, "color": STORE_COLORS.get(store, SINGLE)},
            marker={"size": 8, "line": {"width": 2, "color": "#ffffff"}},
            hovertemplate="%{x}<br>Rs %{y:,.0f}<extra>" + store + "</extra>",
        )
    fig.update_layout(hovermode="x unified")
    fig = _layout(fig, "Recorded daily price (PKR)", height=380, yprefix="Rs ")
    if df["full_date"].nunique() < 2:
        fig.add_annotation(text="Only one snapshot so far - the trend appears after the next daily run",
                           showarrow=False, xref="paper", yref="paper", x=0, y=-0.18, xanchor="left", font={"color": INK2})
    return fig


def hbar(df: pd.DataFrame, x: str, y: str, title: str, prefix: str = "", color: str = SINGLE, height: int = 380) -> go.Figure:
    """Single-series horizontal bars (sorted) - magnitude, one hue."""
    if df.empty:
        return empty("No data")
    d = df.sort_values(x)
    fig = go.Figure(go.Bar(
        x=d[x], y=d[y], orientation="h", marker_color=color, marker_cornerradius=4,
        hovertemplate=f"%{{y}}<br>{prefix}%{{x:,.0f}}<extra></extra>",
    ))
    fig = _layout(fig, title, height=height)
    fig.update_xaxes(tickprefix=prefix, gridcolor=GRID, showgrid=True, separatethousands=True)
    fig.update_yaxes(showgrid=False)
    return fig


def store_grouped_hbar(df: pd.DataFrame, x: str, y: str, title: str, prefix: str = "", height: int = 420) -> go.Figure:
    """Grouped horizontal bars split by store (df has a 'store' column)."""
    if df.empty:
        return empty("No data")
    order = df.groupby(y)[x].max().sort_values().index.tolist()
    fig = go.Figure()
    for store in [s for s in STORE_COLORS if s in set(df["store"])]:
        g = df[df["store"] == store].set_index(y).reindex(order).reset_index()
        fig.add_bar(x=g[x], y=g[y], orientation="h", name=store, marker_color=STORE_COLORS[store], marker_cornerradius=4,
                    marker_line_color="#ffffff", marker_line_width=2,
                    hovertemplate=f"<b>{store}</b><br>%{{y}}<br>{prefix}%{{x:,.0f}}<extra></extra>")
    fig.update_layout(barmode="group")
    fig = _layout(fig, title, height=height)
    fig.update_xaxes(tickprefix=prefix, gridcolor=GRID, showgrid=True, separatethousands=True)
    fig.update_yaxes(showgrid=False, categoryorder="array", categoryarray=order)
    return fig
