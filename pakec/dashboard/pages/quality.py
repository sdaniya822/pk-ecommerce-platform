"""Dashboard 6 - Data quality and pipeline monitoring."""
from __future__ import annotations

from dash import html

from dashboard import db
from dashboard.components.cards import banner, kpi, section, table


def layout():
    did = db.latest_date_id()
    if did is None:
        return banner("No data yet.", "info")
    dq = db.query("SELECT source_name, check_name, check_value, status, details FROM data_quality_logs WHERE date_id=? ORDER BY source_name, check_name", (did,))

    def tot(name):
        return int(dq.loc[dq["check_name"] == name, "check_value"].sum()) if not dq.empty else 0

    raw, proc, rej, dup = tot("raw_records"), tot("processed_records"), tot("rejected_records"), tot("duplicates_removed")
    rate = dq.loc[dq["check_name"] == "match_rate_daraz_pct", "check_value"]
    last_ok = db.scalar("SELECT MAX(finished_at) FROM pipeline_logs WHERE task_name='daily_digest' AND status='success'", (), "never")
    fails = db.query("""SELECT run_date, task_name, run_id, finished_at, SUBSTR(message,1,300) AS message FROM pipeline_logs
                        WHERE status='failed' ORDER BY finished_at DESC LIMIT 20""")
    runs = db.query("""SELECT run_date, run_id, task_name, status, records_in, records_out, started_at, finished_at
                       FROM pipeline_logs ORDER BY started_at DESC LIMIT 60""")
    dq_view = dq.copy()
    if not dq_view.empty:
        dq_view["status"] = dq_view["status"].map({"pass": "✔ pass", "warn": "⚠ warn", "fail": "✖ fail", "info": "ℹ info"})
    return html.Div([
        html.Div(className="kpi-grid", children=[
            kpi("Raw records collected", f"{raw:,}"),
            kpi("Processed records", f"{proc:,}", f"{100 * proc / raw:.1f}% of raw" if raw else None),
            kpi("Rejected records", f"{rej:,}"),
            kpi("Duplicates removed", f"{dup:,}"),
            kpi("Daraz match rate", f"{rate.iloc[0]:.1f}%" if not rate.empty else "–", "high+medium, devices only"),
            kpi("Last successful run", str(last_ok).replace("T", " ")[:16]),
            kpi("Failed tasks (logged)", f"{len(fails)}"),
        ]),
        section("Quality checks (latest snapshot)", table(dq_view, page_size=25)),
        section("Pipeline failures", table(fails) if not fails.empty else html.Div("No failed tasks recorded.", className="empty")),
        section("Recent task runs", table(runs, page_size=15)),
    ])


def register(app):
    return None
