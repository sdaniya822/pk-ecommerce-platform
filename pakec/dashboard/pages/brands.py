"""Dashboard 5 - Brands and categories."""
from __future__ import annotations

from dash import Input, Output, dcc, html

from dashboard import charts, db

P = "brand-"
BASE = "FROM v_latest_price WHERE is_accessory=0 AND condition='new'"


def layout():
    cats = db.query(f"SELECT DISTINCT category {BASE} ORDER BY 1")
    return html.Div([
        html.Div(className="filters", children=[
            dcc.Dropdown(id=P + "cat", options=cats["category"].tolist() if not cats.empty else [], placeholder="All categories"),
        ]),
        html.Div(className="grid-2", children=[
            dcc.Graph(id=P + "count", config={"displayModeBar": False}),
            dcc.Graph(id=P + "avg", config={"displayModeBar": False}),
            dcc.Graph(id=P + "catcount", config={"displayModeBar": False}),
            dcc.Graph(id=P + "catavg", config={"displayModeBar": False}),
        ]),
        html.P("Accessories and used/refurbished listings are excluded. Brands shown with at least 3 listings.", className="subtitle"),
    ])


def register(app):
    @app.callback(Output(P + "count", "figure"), Output(P + "avg", "figure"), Output(P + "catcount", "figure"), Output(P + "catavg", "figure"),
                  Input(P + "cat", "value"))
    def update(cat):
        where, params = ("AND category=?", [cat]) if cat else ("", [])
        counts = db.query(f"SELECT brand, store, COUNT(*) n {BASE} AND brand<>'Unknown' {where} GROUP BY 1,2", params)
        top_brands = counts.groupby("brand")["n"].sum().nlargest(12).index if not counts.empty else []
        counts = counts[counts["brand"].isin(top_brands)] if not counts.empty else counts
        avg = db.query(f"SELECT brand, ROUND(AVG(current_price)) avg_price {BASE} AND brand<>'Unknown' {where} GROUP BY 1 HAVING COUNT(*)>=3 ORDER BY 2 DESC LIMIT 15", params)
        catc = db.query(f"SELECT category, store, COUNT(*) n {BASE} GROUP BY 1,2")
        cata = db.query(f"SELECT category, store, ROUND(AVG(current_price)) avg_price {BASE} GROUP BY 1,2")
        return (
            charts.store_grouped_hbar(counts, "n", "brand", "Most listed brands (listings per store)"),
            charts.hbar(avg, "avg_price", "brand", "Average price by brand (PKR)", prefix="Rs "),
            charts.store_grouped_hbar(catc, "n", "category", "Products by category and store", height=320),
            charts.store_grouped_hbar(cata, "avg_price", "category", "Average price by category (PKR)", prefix="Rs ", height=320),
        )
