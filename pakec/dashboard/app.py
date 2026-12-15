"""Plotly Dash dashboard - http://localhost:3000

Run:  python -m dashboard.app
Reads warehouse.db through read-only connections only.
"""
from __future__ import annotations

import os

from dash import Dash, Input, Output, dcc, html

import config
from dashboard import db
from dashboard.components.cards import banner
from dashboard.pages import assistant, brands, comparison, deals, history, overview, quality

PAGES = {
    "overview": ("Overview", overview),
    "comparison": ("Price comparison", comparison),
    "history": ("Price history", history),
    "deals": ("Discounts & deals", deals),
    "brands": ("Brands & categories", brands),
    "quality": ("Data quality & pipeline", quality),
    "assistant": ("AI assistant", assistant),
}

app = Dash(__name__, title="PK Price Intelligence", suppress_callback_exceptions=True)
server = app.server

app.layout = html.Div(className="page", children=[
    html.Header(className="header", children=[
        html.Div([
            html.H1("Pakistan E-Commerce Price Intelligence"),
            html.P("Daraz vs Telex (Telemart) · academic data-engineering project", className="tagline"),
        ]),
    ]),
    html.Div(id="global-banner"),
    dcc.Tabs(id="tabs", value="overview", className="tabs", children=[dcc.Tab(label=label, value=key, className="tab", selected_className="tab--selected")
                                                                       for key, (label, _) in PAGES.items()]),
    html.Main(id="content", className="content"),
    html.Footer("Prices are recorded by this project; always confirm on the store before buying.", className="footer"),
])


@app.callback(Output("content", "children"), Output("global-banner", "children"), Input("tabs", "value"))
def render(tab):
    samples = db.sample_sources()
    note = None
    if not db.available():
        note = banner(f"Warehouse not found at {db.db_path()}. Run the pipeline first.", "error")
    elif samples:
        note = banner(f"SAMPLE DATA: the latest snapshot for {', '.join(s.title() for s in samples)} is hand-made development data, "
                      "not collected from the store. Comparisons involving it are illustrative only.", "warn")
    return PAGES[tab][1].layout(), note


for _, (_, module) in PAGES.items():
    module.register(app)


if __name__ == "__main__":
    host = os.environ.get("DASHBOARD_HOST", "127.0.0.1")
    try:  # production-grade WSGI server; Flask's dev server can drop large JS bundles on Windows
        from waitress import serve

        print(f"Dashboard on http://localhost:{config.DASHBOARD_PORT}")
        serve(server, host=host, port=config.DASHBOARD_PORT, threads=8)
    except ImportError:
        app.run(host=host, port=config.DASHBOARD_PORT, debug=False)
