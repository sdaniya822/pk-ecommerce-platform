"""Reusable layout pieces: KPI tiles, banners, data tables."""
from __future__ import annotations

import pandas as pd
from dash import dash_table, html


def kpi(label: str, value, sub: str | None = None) -> html.Div:
    return html.Div(className="kpi", children=[
        html.Div(label, className="kpi-label"),
        html.Div(value, className="kpi-value"),
        html.Div(sub, className="kpi-sub") if sub else None,
    ])


def banner(text: str, kind: str = "warn") -> html.Div:
    icon = {"warn": "⚠", "info": "ℹ", "error": "✖", "ok": "✔"}.get(kind, "ℹ")
    return html.Div(className=f"banner banner-{kind}", children=[html.Span(icon, className="banner-icon"), html.Span(text)])


def section(title: str, *children, subtitle: str | None = None) -> html.Div:
    return html.Div(className="section", children=[
        html.H3(title),
        html.P(subtitle, className="subtitle") if subtitle else None,
        *children,
    ])


def table(df: pd.DataFrame, columns: dict[str, str] | None = None, page_size: int = 12, link_cols: tuple = (), id: str | None = None):
    """DataTable; `columns` maps df column -> header. Link columns render as markdown links."""
    if df is None or df.empty:
        return html.Div("No rows.", className="empty")
    columns = columns or {c: c for c in df.columns}
    d = df[list(columns)].copy()
    for c in link_cols:
        if c in d:
            d[c] = d[c].apply(lambda u: f"[open]({u})" if isinstance(u, str) and u else "")
    cols = []
    for c, name in columns.items():
        spec = {"name": name, "id": c}
        if c in link_cols:
            spec["presentation"] = "markdown"
        elif pd.api.types.is_float_dtype(d[c]):
            spec["type"] = "numeric"
            spec["format"] = {"specifier": ",.0f"} if "pct" not in c and "percentage" not in c and "score" not in c else {"specifier": ".2f"}
        cols.append(spec)
    kwargs = {"id": id} if id else {}
    return dash_table.DataTable(
        data=d.to_dict("records"), columns=cols, page_size=page_size, sort_action="native", filter_action="none",
        markdown_options={"link_target": "_blank"},
        style_table={"overflowX": "auto"},
        style_cell={"fontFamily": "inherit", "fontSize": 13, "padding": "6px 10px", "textAlign": "left",
                    "maxWidth": 360, "overflow": "hidden", "textOverflow": "ellipsis", "border": "none"},
        style_header={"fontWeight": 600, "backgroundColor": "#f4f5f7", "borderBottom": "1px solid #e1e3e8"},
        style_data={"borderBottom": "1px solid #eef0f3"},
        tooltip_data=[{c: {"value": str(r[c]), "type": "text"} for c in columns if c not in link_cols} for r in d.to_dict("records")],
        tooltip_duration=None,
        **kwargs,
    )


def fmt_rs(v) -> str:
    try:
        return f"Rs {float(v):,.0f}"
    except (TypeError, ValueError):
        return "–"
