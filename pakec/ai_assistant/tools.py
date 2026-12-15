"""Fixed, read-only query functions - the only way the assistant touches data.

Every function opens warehouse.db in SQLite read-only mode (mode=ro) and runs
a parameterised, hard-coded query. No function accepts SQL text, so the LLM
cannot run arbitrary SQL or modify the database.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path

import config

_DB_OVERRIDE: Path | None = None  # tests point this at a temp DB


def _conn() -> sqlite3.Connection:
    path = Path(_DB_OVERRIDE or config.WAREHOUSE_PATH)
    if not path.exists():
        raise FileNotFoundError(f"Warehouse not found at {path}; run the pipeline first")
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with closing(_conn()) as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def _like_terms(query: str) -> tuple[str, tuple]:
    """Turn 'samsung galaxy a15' into AND-ed LIKE clauses over name + brand."""
    terms = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if t not in {"the", "price", "of", "for"}][:6]
    if not terms:
        return "1=1", ()
    clause = " AND ".join(["(LOWER(product_name) LIKE ? OR LOWER(brand) LIKE ?)"] * len(terms))
    params = tuple(p for t in terms for p in (f"%{t}%", f"%{t}%"))
    return clause, params


def latest_date() -> str | None:
    r = _rows("SELECT MAX(full_date) AS d FROM dim_date WHERE date_id IN (SELECT date_id FROM fact_price)")
    return r[0]["d"] if r else None


def search_products(query: str, store: str | None = None, category: str | None = None, in_stock_only: bool = False, limit: int = 20) -> list[dict]:
    """Search the latest snapshot by name/brand. Accessories and used listings are excluded."""
    clause, params = _like_terms(query)
    sql = f"""SELECT product_id, store, source_name, product_name, brand, category, seller_name, current_price,
                     original_price, discount_percentage, in_stock, product_url, storage_gb, ram_gb
              FROM v_latest_price
              WHERE {clause} AND is_accessory = 0 AND condition = 'new'"""
    if store:
        sql += " AND source_name = ?"
        params += (store.lower(),)
    if category:
        sql += " AND LOWER(category) = ?"
        params += (category.lower(),)
    if in_stock_only:
        sql += " AND in_stock = 1"
    sql += " ORDER BY current_price ASC LIMIT ?"
    return _rows(sql, params + (max(1, min(int(limit), 100)),))


def compare_sellers(query: str, limit: int = 10) -> list[dict]:
    """Confirmed (high/medium confidence) Daraz-vs-Telex comparisons for a product query."""
    terms = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower())][:6]
    clause = " AND ".join(["(LOWER(daraz_name) LIKE ? OR LOWER(telex_name) LIKE ? OR LOWER(brand) LIKE ?)"] * len(terms)) or "1=1"
    params = tuple(p for t in terms for p in (f"%{t}%",) * 3)
    sql = f"""SELECT match_id, confidence_level, confidence_score, brand, storage_gb,
                     daraz_name, daraz_seller, daraz_price, daraz_in_stock, daraz_url,
                     telex_name, telex_seller, telex_price, telex_in_stock, telex_url,
                     price_difference, cheaper_store
              FROM v_comparison WHERE {clause}
              ORDER BY telex_name, daraz_price ASC LIMIT ?"""
    return _rows(sql, params + (max(1, min(int(limit), 50)),))


def get_price_history(query: str | None = None, product_id: int | None = None, days: int = 90) -> list[dict]:
    """Daily recorded prices for a product (by id, or the best name match on each store)."""
    if product_id is None:
        hits = search_products(query or "", limit=50)
        if not hits:
            return []
        # one product per store: the cheapest current match
        ids, seen = [], set()
        for h in hits:
            if h["source_name"] not in seen:
                seen.add(h["source_name"])
                ids.append(h["product_id"])
    else:
        ids = [int(product_id)]
    marks = ",".join("?" * len(ids))
    return _rows(
        f"""SELECT full_date, store, product_id, product_name, current_price, original_price, discount_percentage, in_stock
            FROM v_price WHERE product_id IN ({marks})
              AND full_date >= DATE((SELECT MAX(full_date) FROM v_price), ?)
            ORDER BY product_id, full_date""",
        tuple(ids) + (f"-{int(days)} day",),
    )


def get_price_changes(direction: str = "decrease", days: int = 1, limit: int = 20, store: str | None = None) -> list[dict]:
    """Biggest recorded price increases or decreases over the last `days` days."""
    direction = "increase" if direction.lower().startswith("inc") else "decrease"
    order = "pc.price_difference DESC" if direction == "increase" else "pc.price_difference ASC"
    sql = f"""SELECT d.full_date, s.display_name AS store, p.product_id, p.product_name, b.brand_name AS brand,
                     pc.previous_price, pc.current_price, pc.price_difference, pc.change_percentage, p.product_url
              FROM fact_price_change pc
              JOIN dim_product p ON p.product_id = pc.product_id
              JOIN dim_source s ON s.source_id = pc.source_id
              JOIN dim_date d ON d.date_id = pc.date_id
              LEFT JOIN dim_brand b ON b.brand_id = p.brand_id
              WHERE pc.direction = ? AND p.is_accessory = 0
                AND d.full_date > DATE((SELECT MAX(full_date) FROM dim_date WHERE date_id IN (SELECT date_id FROM fact_price)), ?)"""
    params: tuple = (direction, f"-{int(days)} day")
    if store:
        sql += " AND s.source_name = ?"
        params += (store.lower(),)
    sql += f" ORDER BY {order} LIMIT ?"
    return _rows(sql, params + (max(1, min(int(limit), 100)),))


def top_discounts(limit: int = 20, store: str | None = None, min_history_days: int = 7) -> list[dict]:
    """Largest advertised discounts today, each checked against our own recorded history.

    verdict:
      insufficient_history - fewer than `min_history_days` earlier snapshots
      supported            - today's price is clearly below the median of recorded prices
      not_supported        - price was already about this low; the 'original price' is not borne out
      price_increased      - today's price is above the recorded median despite the advertised discount
    """
    sql = """WITH latest AS (SELECT MAX(date_id) AS d FROM fact_price),
             hist AS (
               SELECT fp.product_id, COUNT(*) AS history_days, AVG(fp.current_price) AS avg_prev_price,
                      MAX(fp.current_price) AS max_prev_price, MIN(fp.current_price) AS min_prev_price
               FROM fact_price fp, latest
               WHERE fp.date_id < latest.d AND fp.date_id >= CAST(STRFTIME('%Y%m%d', DATE(SUBSTR(latest.d,1,4)||'-'||SUBSTR(latest.d,5,2)||'-'||SUBSTR(latest.d,7,2), '-30 day')) AS INTEGER)
               GROUP BY fp.product_id)
             SELECT v.product_id, v.store, v.product_name, v.brand, v.seller_name, v.current_price, v.original_price,
                    v.discount_amount, v.discount_percentage AS advertised_discount_pct, v.product_url,
                    COALESCE(h.history_days, 0) AS history_days, ROUND(h.avg_prev_price, 0) AS avg_recorded_price,
                    h.min_prev_price, h.max_prev_price
             FROM v_latest_price v LEFT JOIN hist h ON h.product_id = v.product_id
             WHERE v.discount_percentage > 0 AND v.is_accessory = 0 AND v.condition = 'new'"""
    params: tuple = ()
    if store:
        sql += " AND v.source_name = ?"
        params += (store.lower(),)
    sql += " ORDER BY v.discount_percentage DESC, v.discount_amount DESC LIMIT ?"
    rows = _rows(sql, params + (max(1, min(int(limit), 100)),))
    for r in rows:
        r.update(discount_verdict(r["current_price"], r["avg_recorded_price"], r["history_days"], min_history_days))
    return rows


def discount_verdict(current: float, avg_prev: float | None, history_days: int, min_history_days: int = 7) -> dict:
    if not history_days or history_days < min_history_days or not avg_prev:
        return {"verdict": "insufficient_history", "real_discount_pct": None}
    real = round((avg_prev - current) / avg_prev * 100, 2)
    if real >= 5:
        verdict = "supported"
    elif real <= -2:
        verdict = "price_increased"
    else:
        verdict = "not_supported"
    return {"verdict": verdict, "real_discount_pct": real}


def brand_summary(limit: int = 15) -> list[dict]:
    """Average latest price and listing count per brand and store (excludes accessories/used)."""
    return _rows(
        """SELECT brand, store, COUNT(*) AS listings, ROUND(AVG(current_price), 0) AS avg_price,
                  MIN(current_price) AS min_price
           FROM v_latest_price WHERE is_accessory = 0 AND condition = 'new' AND brand <> 'Unknown'
           GROUP BY brand, store HAVING COUNT(*) >= 3 ORDER BY avg_price ASC LIMIT ?""",
        (max(1, min(int(limit), 100)),),
    )


TOOL_FUNCTIONS = {
    "search_products": search_products,
    "compare_sellers": compare_sellers,
    "get_price_history": get_price_history,
    "get_price_changes": get_price_changes,
    "top_discounts": top_discounts,
    "brand_summary": brand_summary,
}

# JSON schemas handed to the LLM (strict, no free-form SQL anywhere)
TOOL_SCHEMAS = [
    {
        "name": "search_products",
        "description": "Search the latest price snapshot for products by name or brand. Returns store, price, stock and URL. Accessories and used listings are excluded.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Product words, e.g. 'samsung galaxy a15 128gb'"},
                "store": {"type": "string", "enum": ["daraz", "telex"]},
                "category": {"type": "string", "enum": ["Mobile Phones", "Laptops", "Tablets", "Smart Watches"]},
                "in_stock_only": {"type": "boolean"},
                "limit": {"type": "integer"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_sellers",
        "description": "Confirmed Daraz-vs-Telex price comparisons (high/medium match confidence only) for a product query, with the cheaper store and price difference in PKR.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_price_history",
        "description": "Daily recorded price history for a product, by product_id or by name query (one product per store).",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "product_id": {"type": "integer"},
                "days": {"type": "integer"},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_price_changes",
        "description": "Biggest recorded price decreases or increases in the last N days (days=1 means today vs the previous snapshot, days=7 this week).",
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["decrease", "increase"]},
                "days": {"type": "integer"},
                "limit": {"type": "integer"},
                "store": {"type": "string", "enum": ["daraz", "telex"]},
            },
            "required": ["direction"],
            "additionalProperties": False,
        },
    },
    {
        "name": "top_discounts",
        "description": "Largest advertised discounts in the latest snapshot, each with a verdict from our own price history: supported, not_supported, price_increased or insufficient_history.",
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer"}, "store": {"type": "string", "enum": ["daraz", "telex"]}},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "brand_summary",
        "description": "Average and minimum latest price and listing count per brand and store, cheapest brands first.",
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer"}},
            "required": [],
            "additionalProperties": False,
        },
    },
]
