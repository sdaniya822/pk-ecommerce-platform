"""Dashboard 3 - Price history for a selected product (and its matched partner)."""
from __future__ import annotations

from dash import Input, Output, dcc, html

from dashboard import charts, db
from dashboard.components.cards import section, table

P = "hist-"


def layout():
    prods = db.query("""SELECT product_id, store || ' · ' || product_name || ' · Rs ' || CAST(CAST(current_price AS INT) AS TEXT) AS label
                        FROM v_latest_price WHERE is_accessory=0 AND condition='new' ORDER BY product_name LIMIT 3000""")
    dates = db.query("SELECT MIN(full_date) a, MAX(full_date) b FROM v_price")
    a, b = (dates.iloc[0]["a"], dates.iloc[0]["b"]) if not dates.empty else (None, None)
    return html.Div([
        html.Div(className="filters", children=[
            dcc.Dropdown(id=P + "product", options=[{"label": r.label[:120], "value": int(r.product_id)} for r in prods.itertuples()],
                         placeholder="Type to find a product…", className="wide"),
            dcc.DatePickerRange(id=P + "dates", start_date=a, end_date=b, min_date_allowed=a, max_date_allowed=b, display_format="YYYY-MM-DD"),
        ]),
        dcc.Checklist(id=P + "partner", options=[{"label": " include matched product on the other store", "value": "y"}], value=["y"]),
        dcc.Graph(id=P + "chart", config={"displayModeBar": False}),
        section("Recorded prices", html.Div(id=P + "table")),
    ])


def register(app):
    @app.callback(Output(P + "chart", "figure"), Output(P + "table", "children"),
                  Input(P + "product", "value"), Input(P + "dates", "start_date"), Input(P + "dates", "end_date"), Input(P + "partner", "value"))
    def update(pid, start, end, partner):
        if not pid:
            return charts.empty("Select a product to see its price history"), ""
        ids = [int(pid)]
        if partner:
            m = db.query("""SELECT daraz_product_id a, telex_product_id b FROM product_match
                            WHERE (daraz_product_id=? OR telex_product_id=?) AND confidence_level IN ('high','medium')
                            ORDER BY date_id DESC, confidence_score DESC LIMIT 1""", (pid, pid))
            if not m.empty:
                ids = list({int(m.iloc[0]["a"]), int(m.iloc[0]["b"])})
        marks = ",".join("?" * len(ids))
        df = db.query(f"""SELECT v.full_date, v.store, v.product_name, v.current_price, v.original_price, v.discount_percentage, v.in_stock,
                                 pc.direction, pc.price_difference
                          FROM v_price v LEFT JOIN fact_price_change pc ON pc.product_id=v.product_id AND pc.date_id=v.date_id
                          WHERE v.product_id IN ({marks}) AND v.full_date BETWEEN ? AND ? ORDER BY v.full_date""",
                      ids + [start or "0000", end or "9999"])
        cols = {"full_date": "Date", "store": "Store", "product_name": "Product", "current_price": "Price (Rs)",
                "original_price": "Advertised original (Rs)", "direction": "Change", "price_difference": "Δ (Rs)", "in_stock": "In stock"}
        return charts.history_lines(df), table(df, cols, page_size=15)
