"""Dashboard 1 - Overview KPIs + latest daily digest."""
from __future__ import annotations

import json

from dash import dcc, html

from dashboard import db
from dashboard.components.cards import banner, fmt_rs, kpi, section


def layout():
    did = db.latest_date_id()
    if did is None:
        return banner("No data yet. Run the pipeline: python pipeline_tasks.py --date YYYY-MM-DD", "info")
    total = db.scalar("SELECT COUNT(*) FROM fact_price WHERE date_id=?", (did,), 0)
    by_store = db.query("""SELECT s.source_name, COUNT(*) n FROM fact_price f JOIN dim_source s ON s.source_id=f.source_id
                           WHERE date_id=? GROUP BY 1""", (did,)).set_index("source_name")["n"].to_dict()
    matches = db.scalar("SELECT COUNT(*) FROM v_comparison", (), 0)
    matched_telex = db.scalar("SELECT COUNT(DISTINCT telex_product_id) FROM v_comparison", (), 0)
    avg_price = db.scalar("SELECT AVG(current_price) FROM v_latest_price WHERE is_accessory=0", (), None)
    dec = db.scalar("SELECT COUNT(*) FROM fact_price_change WHERE date_id=? AND direction='decrease'", (did,), 0)
    inc = db.scalar("SELECT COUNT(*) FROM fact_price_change WHERE date_id=? AND direction='increase'", (did,), 0)
    last_ts = db.scalar("SELECT MAX(scrape_timestamp) FROM fact_price WHERE date_id=?", (did,), "–")
    n_days = db.scalar("SELECT COUNT(DISTINCT date_id) FROM fact_price", (), 0)

    digest = db.query("SELECT summary_text, summary_source, stats_json FROM daily_digest WHERE date_id=?", (did,))
    digest_block = html.Div("No digest for this date yet.", className="empty")
    if not digest.empty:
        stats = json.loads(digest.iloc[0]["stats_json"])
        digest_block = html.Div([
            html.Pre(digest.iloc[0]["summary_text"], className="digest"),
            html.Div(f"Figures computed with SQL; wording: {digest.iloc[0]['summary_source']}.", className="kpi-sub"),
            html.Details([html.Summary("Underlying figures (JSON)"), html.Pre(json.dumps(stats, indent=2, ensure_ascii=False), className="json")]),
        ])
    return html.Div([
        html.Div(className="kpi-grid", children=[
            kpi("Products collected", f"{total:,}", f"latest snapshot {str(did)[:4]}-{str(did)[4:6]}-{str(did)[6:]}"),
            kpi("Daraz products", f"{by_store.get('daraz', 0):,}"),
            kpi("Telex products", f"{by_store.get('telex', 0):,}"),
            kpi("Confirmed matches", f"{matches:,}", f"{matched_telex} distinct Telex products"),
            kpi("Average price", fmt_rs(avg_price), "devices, excl. accessories"),
            kpi("Price decreases", f"{dec:,}", "vs previous snapshot"),
            kpi("Price increases", f"{inc:,}", "vs previous snapshot"),
            kpi("Latest collection", str(last_ts).replace("T", " ")[:16] + " UTC", f"{n_days} day(s) of history"),
        ]),
        section("Daily price digest", digest_block),
    ])


def register(app):  # static page
    return None
