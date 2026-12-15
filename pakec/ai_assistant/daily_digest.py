"""Daily price digest.

All figures are computed with SQL against warehouse.db. A readable summary is
produced from a fixed template; optionally (DIGEST_USE_LLM=1 and Anthropic
credentials available) Claude rewords the same figures. The LLM text is only
accepted if every number in it appears in the SQL figures - otherwise the
template text is stored - so the digest can never contain invented numbers.

Usage:  python -m ai_assistant.daily_digest --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
from contextlib import closing
from datetime import datetime, timezone

import config
from ai_assistant.tools import discount_verdict
from database.load_data import connect, date_id, init_db

log = logging.getLogger("digest")


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _all(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


CHANGE_SQL = """SELECT s.display_name AS store, p.product_name, pc.previous_price, pc.current_price,
                       pc.price_difference, pc.change_percentage
                FROM fact_price_change pc JOIN dim_product p ON p.product_id = pc.product_id
                JOIN dim_source s ON s.source_id = pc.source_id
                WHERE pc.date_id = ? AND pc.direction = ? AND p.is_accessory = 0 ORDER BY pc.price_difference {order} LIMIT 1"""
STOCK_SQL = """SELECT s.display_name AS store, p.product_name FROM fact_price_change pc
               JOIN dim_product p ON p.product_id = pc.product_id JOIN dim_source s ON s.source_id = pc.source_id
               WHERE pc.date_id = ? AND pc.stock_change = ? ORDER BY p.product_name LIMIT 5"""


def compute_stats(conn, d: str, min_history_days: int = 7) -> dict:
    did = date_id(d)
    stats: dict = {"date": d}
    stats["total_products"] = _one(conn, "SELECT COUNT(*) AS n FROM fact_price WHERE date_id=?", (did,))["n"]
    stats["products_by_store"] = {
        r["store"]: r["n"] for r in _all(conn, """SELECT s.display_name AS store, COUNT(*) AS n FROM fact_price f
                                                  JOIN dim_source s ON s.source_id=f.source_id WHERE date_id=? GROUP BY 1""", (did,))
    }
    counts = {r["direction"]: r["n"] for r in _all(conn, "SELECT direction, COUNT(*) AS n FROM fact_price_change WHERE date_id=? GROUP BY 1", (did,))}
    stats["price_decreases"] = counts.get("decrease", 0)
    stats["price_increases"] = counts.get("increase", 0)
    stats["unchanged"] = counts.get("unchanged", 0)
    stats["new_products"] = counts.get("new", 0)
    stats["previous_snapshot"] = (_one(conn, """SELECT MAX(dd.full_date) AS d FROM fact_price_change pc JOIN dim_date dd
                                               ON dd.date_id = pc.previous_date_id WHERE pc.date_id=?""", (did,)) or {}).get("d")
    stats["biggest_decrease"] = _one(conn, CHANGE_SQL.format(order="ASC"), (did, "decrease"))
    stats["biggest_increase"] = _one(conn, CHANGE_SQL.format(order="DESC"), (did, "increase"))
    stats["became_unavailable_count"] = _one(conn, "SELECT COUNT(*) AS n FROM fact_price_change WHERE date_id=? AND stock_change='became_unavailable'", (did,))["n"]
    stats["back_in_stock_count"] = _one(conn, "SELECT COUNT(*) AS n FROM fact_price_change WHERE date_id=? AND stock_change='back_in_stock'", (did,))["n"]
    stats["became_unavailable"] = _all(conn, STOCK_SQL, (did, "became_unavailable"))
    stats["back_in_stock"] = _all(conn, STOCK_SQL, (did, "back_in_stock"))

    discounts = _all(conn, """SELECT v.product_id, v.store, v.product_name, v.current_price, v.original_price,
                                     v.discount_percentage, v.discount_amount
                              FROM v_price v WHERE v.date_id=? AND v.discount_percentage > 0 AND v.is_accessory=0
                                AND v.condition='new' ORDER BY v.discount_percentage DESC LIMIT 200""", (did,))
    supported = 0
    for r in discounts:
        h = _one(conn, """SELECT COUNT(*) AS n, AVG(current_price) AS avg_p FROM fact_price
                          WHERE product_id=? AND date_id < ? AND date_id >= ?""", (r["product_id"], did, did - 100))
        r.update(discount_verdict(r["current_price"], h["avg_p"], h["n"], min_history_days))
        supported += r["verdict"] == "supported"
    stats["largest_advertised_discounts"] = [
        {k: r[k] for k in ("store", "product_name", "current_price", "original_price", "discount_percentage", "verdict")}
        for r in discounts[:5]
    ]
    stats["advertised_discounts_total"] = len(discounts)
    stats["discounts_supported_by_history"] = supported
    stats["discounts_insufficient_history"] = sum(r["verdict"] == "insufficient_history" for r in discounts)

    stats["matches"] = {r["confidence_level"]: r["n"] for r in _all(conn, "SELECT confidence_level, COUNT(*) AS n FROM product_match WHERE date_id=? GROUP BY 1", (did,))}
    dq = _all(conn, "SELECT source_name, check_name, check_value, status FROM data_quality_logs WHERE date_id=?", (did,))
    stats["data_quality"] = {
        "raw_records": int(sum(r["check_value"] or 0 for r in dq if r["check_name"] == "raw_records")),
        "processed_records": int(sum(r["check_value"] or 0 for r in dq if r["check_name"] == "processed_records")),
        "rejected_records": int(sum(r["check_value"] or 0 for r in dq if r["check_name"] == "rejected_records")),
        "duplicates_removed": int(sum(r["check_value"] or 0 for r in dq if r["check_name"] == "duplicates_removed")),
        "warnings": [f"{r['source_name']}:{r['check_name']}" for r in dq if r["status"] in ("warn", "fail")],
    }
    stats["contains_sample_data"] = any(r["check_name"] == "sample_data" for r in dq)
    return stats


def _rs(x) -> str:
    return "n/a" if x is None else f"Rs {x:,.0f}"


def template_summary(s: dict) -> str:
    lines = [f"Daily price digest for {s['date']}."]
    if s.get("contains_sample_data"):
        lines.append("WARNING: this run includes SAMPLE data that was not collected from the store.")
    stores = ", ".join(f"{k}: {v}" for k, v in s["products_by_store"].items())
    lines.append(f"{s['total_products']} products recorded ({stores}).")
    if s["previous_snapshot"]:
        lines.append(f"Compared with {s['previous_snapshot']}: {s['price_decreases']} price decreases, "
                     f"{s['price_increases']} increases, {s['unchanged']} unchanged, {s['new_products']} new listings.")
    else:
        lines.append("This is the first snapshot, so no price changes can be calculated yet.")
    if s["biggest_decrease"]:
        b = s["biggest_decrease"]
        lines.append(f"Biggest drop: {b['product_name'][:70]} on {b['store']}, {_rs(b['previous_price'])} -> {_rs(b['current_price'])} ({b['change_percentage']:.1f}%).")
    if s["biggest_increase"]:
        b = s["biggest_increase"]
        lines.append(f"Biggest rise: {b['product_name'][:70]} on {b['store']}, {_rs(b['previous_price'])} -> {_rs(b['current_price'])} (+{b['change_percentage']:.1f}%).")
    lines.append(f"{s['became_unavailable_count']} products became unavailable and {s['back_in_stock_count']} came back in stock.")
    if s["largest_advertised_discounts"]:
        t = s["largest_advertised_discounts"][0]
        lines.append(f"Largest advertised discount: {t['product_name'][:70]} on {t['store']} at {t['discount_percentage']:.0f}% off ({_rs(t['current_price'])}).")
    lines.append(f"Of {s['advertised_discounts_total']} advertised discounts, {s['discounts_supported_by_history']} are supported by our recorded prices; "
                 f"{s['discounts_insufficient_history']} lack enough history to verify.")
    m = s["matches"]
    lines.append(f"Cross-store matches: {m.get('high', 0)} high and {m.get('medium', 0)} medium confidence ({m.get('low', 0)} low, not shown as confirmed).")
    q = s["data_quality"]
    lines.append(f"Data quality: {q['raw_records']} raw records, {q['processed_records']} processed, {q['rejected_records']} rejected, {q['duplicates_removed']} duplicates removed.")
    return "\n".join(lines)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".0") or "0" for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def llm_summary(stats: dict, template: str) -> str | None:
    """Ask Claude to reword the figures; reject the text if it adds any number."""
    import anthropic

    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=4000,
        thinking={"type": "adaptive"},
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system="Rewrite price statistics as a short, friendly daily digest for shoppers (under 150 words). "
               "Use only the numbers given, unchanged. Do not add, round, estimate or compute any new number.",
        messages=[{"role": "user", "content": f"Figures (JSON):\n{json.dumps(stats, default=str)}\n\nPlain version:\n{template}"}],
    )
    if resp.stop_reason == "refusal":
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    allowed = _numbers(json.dumps(stats, default=str)) | _numbers(template)
    extra = _numbers(text) - allowed
    if extra:
        log.warning("LLM digest introduced numbers %s not in the SQL figures; using template", extra)
        return None
    return text


def run(d: str, db_path=None) -> dict:
    with closing(connect(db_path)) as conn:
        init_db(conn)
        stats = compute_stats(conn, d)
        summary, source = template_summary(stats), "template"
        if os.environ.get("DIGEST_USE_LLM", "").lower() in ("1", "true", "yes"):
            try:
                text = llm_summary(stats, summary)
                if text:
                    summary, source = text, "llm"
            except Exception as exc:
                log.warning("LLM digest failed (%s); using template", exc)
        with conn:
            conn.execute(
                """INSERT INTO daily_digest(date_id, stats_json, summary_text, summary_source, created_at) VALUES (?,?,?,?,?)
                   ON CONFLICT(date_id) DO UPDATE SET stats_json=excluded.stats_json, summary_text=excluded.summary_text,
                     summary_source=excluded.summary_source, created_at=excluded.created_at""",
                (date_id(d), json.dumps(stats, default=str), summary, source, datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
    return {"date": d, "summary_source": source, "summary": summary, "stats": stats}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(run(ap.parse_args().date)["summary"])
