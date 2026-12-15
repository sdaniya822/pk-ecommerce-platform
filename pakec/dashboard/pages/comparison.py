"""Dashboard 2 - Price comparison of confirmed (high/medium) matches."""
from __future__ import annotations

from dash import Input, Output, dcc, html

from dashboard import charts, db
from dashboard.components.cards import section, table

P = "cmp-"


def layout():
    brands = db.query("SELECT DISTINCT brand FROM v_comparison ORDER BY brand")
    cats = db.query("SELECT DISTINCT category FROM v_comparison ORDER BY category")
    return html.Div([
        html.Div(className="filters", children=[
            dcc.Input(id=P + "search", type="search", placeholder="Search product, e.g. galaxy a17", debounce=True, className="search"),
            dcc.Dropdown(id=P + "brand", options=brands.get("brand", []).tolist() if not brands.empty else [], placeholder="Brand", clearable=True),
            dcc.Dropdown(id=P + "category", options=cats.get("category", []).tolist() if not cats.empty else [], placeholder="Category", clearable=True),
            dcc.Dropdown(id=P + "level", options=[{"label": "High + medium confidence", "value": "all"}, {"label": "High confidence only", "value": "high"}],
                         value="all", clearable=False),
        ]),
        html.Div(id=P + "summary", className="kpi-sub"),
        dcc.Graph(id=P + "chart", config={"displayModeBar": False}),
        section("Matched listings", html.Div(id=P + "table"),
                subtitle="Low-confidence candidates are excluded. Each Daraz listing is matched to at most one Telex offer."),
    ])


def register(app):
    @app.callback(
        Output(P + "chart", "figure"), Output(P + "table", "children"), Output(P + "summary", "children"),
        Input(P + "search", "value"), Input(P + "brand", "value"), Input(P + "category", "value"), Input(P + "level", "value"),
    )
    def update(search, brand, category, level):
        sql, params = "SELECT * FROM v_comparison WHERE 1=1", []
        for term in (search or "").lower().split()[:6]:
            sql += " AND (LOWER(daraz_name) LIKE ? OR LOWER(telex_name) LIKE ?)"
            params += [f"%{term}%", f"%{term}%"]
        if brand:
            sql += " AND brand = ?"
            params.append(brand)
        if category:
            sql += " AND category = ?"
            params.append(category)
        if level == "high":
            sql += " AND confidence_level = 'high'"
        df = db.query(sql + " ORDER BY brand, telex_name, daraz_price", params)
        if df.empty:
            return charts.comparison_bars(df), table(df), "No confirmed matches for this filter."
        # chart: cheapest Daraz listing per Telex product
        best = df.sort_values("daraz_price").groupby("telex_product_id", as_index=False).first().head(25).sort_values(["brand", "telex_price"])
        cheaper = best["cheaper_store"].value_counts().to_dict()
        summary = (f"{len(best)} products compared (cheapest Daraz listing vs Telex): Daraz cheaper for {cheaper.get('Daraz', 0)}, "
                   f"Telex cheaper for {cheaper.get('Telex', 0)}, same price for {cheaper.get('Same price', 0)}.")
        cols = {"telex_name": "Product", "daraz_name": "Daraz listing", "daraz_seller": "Daraz seller", "daraz_price": "Daraz (Rs)",
                "telex_price": "Telex (Rs)", "price_difference": "Daraz − Telex (Rs)", "cheaper_store": "Cheaper",
                "confidence_level": "Match", "confidence_score": "Score", "daraz_url": "Daraz", "telex_url": "Telex"}
        return charts.comparison_bars(best), table(df, cols, link_cols=("daraz_url", "telex_url")), summary
