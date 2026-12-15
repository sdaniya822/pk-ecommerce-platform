"""Dashboard 4 - Advertised discounts checked against our own price history."""
from __future__ import annotations

from dash import Input, Output, dcc, html

from ai_assistant import tools
from dashboard import charts, db
from dashboard.components.cards import banner, kpi, section, table

P = "deal-"
VERDICT_TEXT = {
    "supported": "Supported – price is clearly below our recorded average",
    "not_supported": "Not supported – price was already about this low",
    "price_increased": "Misleading – price is above our recorded average",
    "insufficient_history": "Insufficient history to verify",
}


def layout():
    return html.Div([
        html.Div(className="filters", children=[
            dcc.Dropdown(id=P + "store", options=[{"label": "Daraz", "value": "daraz"}, {"label": "Telex", "value": "telex"}], placeholder="All stores"),
            dcc.Slider(id=P + "n", min=10, max=100, step=10, value=30, marks={10: "10", 50: "50", 100: "100"}),
        ]),
        html.Div(id=P + "body"),
    ])


def register(app):
    @app.callback(Output(P + "body", "children"), Input(P + "store", "value"), Input(P + "n", "value"))
    def update(store, n):
        if not db.available():
            return banner("No data yet.", "info")
        rows = tools.top_discounts(limit=n or 30, store=store)
        import pandas as pd

        df = pd.DataFrame(rows)
        if df.empty:
            return banner("No advertised discounts in the latest snapshot.", "info")
        df["verdict_text"] = df["verdict"].map(VERDICT_TEXT)
        counts = df["verdict"].value_counts().to_dict()
        top = df.head(15).copy()
        top["label"] = top["store"].str.slice(0, 5) + " · " + top["product_name"].str.slice(0, 45)
        cols = {"store": "Store", "product_name": "Product", "current_price": "Price (Rs)", "original_price": "Advertised original (Rs)",
                "discount_amount": "Discount (Rs)", "advertised_discount_pct": "Advertised %", "history_days": "Days of history",
                "avg_recorded_price": "Our avg recorded (Rs)", "real_discount_pct": "Real % vs history", "verdict_text": "Verdict",
                "product_url": "Link"}
        notes = []
        if counts.get("insufficient_history", 0) == len(df):
            notes.append(banner("Every discount here still lacks the 7 days of our own recorded prices needed to verify it. "
                                "An advertised 'original price' alone is not treated as proof.", "info"))
        return html.Div([
            *notes,
            html.Div(className="kpi-grid", children=[
                kpi("Supported by history", f"{counts.get('supported', 0)}"),
                kpi("Not supported", f"{counts.get('not_supported', 0)}"),
                kpi("Price actually increased", f"{counts.get('price_increased', 0)}"),
                kpi("Insufficient history", f"{counts.get('insufficient_history', 0)}"),
            ]),
            dcc.Graph(figure=charts.hbar(top, "advertised_discount_pct", "label", "Largest advertised discounts (%)", height=460),
                      config={"displayModeBar": False}),
            section("Discount check", table(df, cols, link_cols=("product_url",), page_size=15)),
        ])
