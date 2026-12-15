"""Load one day of processed Parquet into warehouse.db (the single DB writer).

Idempotent: dimensions are upserted, and the day's facts (prices, changes,
matches, quality logs) are replaced inside a single transaction, so re-running
a day never creates duplicate snapshots (also enforced by UNIQUE constraints).

Usage:  python -m database.load_data --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging
import sqlite3
from contextlib import closing
from datetime import date as date_cls
from pathlib import Path

import config
from spark_jobs.common import read_parquet_rows

log = logging.getLogger("database.load")

SOURCES = {
    "daraz": ("Daraz", config.DARAZ_BASE_URL),
    "telex": ("Telex (Telemart)", config.TELEX_BASE_URL),
}


def date_id(d: str) -> int:
    return int(d.replace("-", ""))


def connect(path: Path | None = None, read_only: bool = False) -> sqlite3.Connection:
    path = Path(path or config.WAREHOUSE_PATH)
    if read_only:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA journal_mode=WAL")  # readers never block the writer
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(config.SCHEMA_PATH.read_text(encoding="utf-8"))
    for i, (name, (display, url)) in enumerate(SOURCES.items(), start=1):
        conn.execute(
            "INSERT INTO dim_source(source_id, source_name, display_name, base_url) VALUES (?,?,?,?) "
            "ON CONFLICT(source_name) DO UPDATE SET display_name=excluded.display_name, base_url=excluded.base_url",
            (i, name, display, url),
        )


def _ensure_date(conn, d: str) -> int:
    dt = date_cls.fromisoformat(d)
    did = date_id(d)
    conn.execute(
        "INSERT OR IGNORE INTO dim_date VALUES (?,?,?,?,?,?,?)",
        (did, d, dt.year, dt.month, dt.day, dt.strftime("%A"), dt.isocalendar()[1]),
    )
    return did


def _lookup(conn, table: str, key_col: str, id_col: str, value: str) -> int:
    conn.execute(f"INSERT OR IGNORE INTO {table}({key_col}) VALUES (?)", (value,))
    return conn.execute(f"SELECT {id_col} FROM {table} WHERE {key_col}=?", (value,)).fetchone()[0]


def _source_ids(conn) -> dict[str, int]:
    return {r["source_name"]: r["source_id"] for r in conn.execute("SELECT source_id, source_name FROM dim_source")}


def _seller_id(conn, source_id: int, name: str) -> int:
    conn.execute("INSERT OR IGNORE INTO dim_seller(source_id, seller_name) VALUES (?,?)", (source_id, name))
    return conn.execute("SELECT seller_id FROM dim_seller WHERE source_id=? AND seller_name=?", (source_id, name)).fetchone()[0]


def _upsert_product(conn, src_id: int, r: dict, d: str) -> int:
    brand_id = _lookup(conn, "dim_brand", "brand_name", "brand_id", r["brand"] or "Unknown")
    cat_id = _lookup(conn, "dim_category", "category_name", "category_id", r["category"] or "Uncategorized")
    conn.execute(
        """INSERT INTO dim_product(source_id, source_product_id, product_name, product_name_normalized, brand_original,
               brand_id, category_id, product_url, product_sku, ram_gb, storage_gb, model_key, is_accessory, condition,
               first_seen_date, last_seen_date)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(source_id, source_product_id) DO UPDATE SET
               product_name=excluded.product_name, product_name_normalized=excluded.product_name_normalized,
               brand_original=excluded.brand_original, brand_id=excluded.brand_id, category_id=excluded.category_id,
               product_url=excluded.product_url, product_sku=excluded.product_sku, ram_gb=excluded.ram_gb,
               storage_gb=excluded.storage_gb, model_key=excluded.model_key, is_accessory=excluded.is_accessory,
               condition=excluded.condition,
               first_seen_date=MIN(dim_product.first_seen_date, excluded.first_seen_date),
               last_seen_date=MAX(dim_product.last_seen_date, excluded.last_seen_date)""",
        (src_id, r["product_id"], r["product_name"], r["product_name_normalized"], r.get("brand_original"), brand_id,
         cat_id, r["product_url"], r["product_sku"], r["ram_gb"], r["storage_gb"], r["model_key"],
         int(bool(r["is_accessory"])), r["condition"], d, d),
    )
    return conn.execute(
        "SELECT product_id FROM dim_product WHERE source_id=? AND source_product_id=?", (src_id, r["product_id"])
    ).fetchone()[0]


def _quality_rows(d: str) -> list[tuple]:
    qdir = config.QUALITY_DIR / f"date={d}"
    rows = []

    def load(name):
        p = qdir / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    clean = load("clean_stats.json") or {}
    for src, s in (clean.get("sources") or {}).items():
        raw = s.get("raw_records", 0)
        rows += [
            (src, "raw_records", raw, "fail" if raw == 0 else "info", None),
            (src, "processed_records", s.get("processed_records", 0), "info", None),
            (src, "rejected_records", s.get("rejected_records", 0),
             "warn" if raw and s.get("rejected_records", 0) / raw > 0.10 else "pass", json.dumps(s.get("rejection_reasons"))),
            (src, "duplicates_removed", s.get("duplicates_removed", 0), "info", None),
            (src, "completeness_pct", round(100 * s.get("processed_records", 0) / raw, 2) if raw else 0,
             "pass" if raw and s.get("processed_records", 0) / raw >= 0.9 else "warn", None),
        ]
    norm = load("normalize_stats.json") or {}
    for src, s in (norm.get("sources") or {}).items():
        rows += [
            (src, "unknown_brand", s.get("unknown_brand", 0), "info", None),
            (src, "accessories_flagged", s.get("accessories", 0), "info", None),
            (src, "missing_storage_spec", s.get("no_storage", 0), "info", None),
        ]
    for src in ("daraz", "telex"):
        mf = config.raw_partition(src, d) / "_manifest.json"
        if mf.exists() and json.loads(mf.read_text(encoding="utf-8")).get("sample"):
            rows.append((src, "sample_data", 1, "warn", "SAMPLE data loaded for development - not collected from the store"))
    match = load("match_stats.json")
    if match:
        lv = match.get("levels") or {}
        rows += [
            ("all", "matched_pairs_high", lv.get("high", 0), "info", None),
            ("all", "matched_pairs_medium", lv.get("medium", 0), "info", None),
            ("all", "matched_pairs_low_unconfirmed", lv.get("low", 0), "info", "not shown as confirmed comparisons"),
            ("all", "match_rate_daraz_pct", round(100 * match.get("match_rate_daraz", 0), 2), "info", None),
        ]
    return rows


def _pipeline_logs(conn, d: str) -> int:
    run_dir = config.LOG_DIR / "runs" / d
    n = 0
    for f in sorted(run_dir.glob("*.json")) if run_dir.exists() else []:
        e = json.loads(f.read_text(encoding="utf-8"))
        conn.execute(
            """INSERT INTO pipeline_logs(run_id, run_date, task_name, status, records_in, records_out, message, started_at, finished_at)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(run_id, task_name) DO UPDATE SET status=excluded.status, records_in=excluded.records_in,
                 records_out=excluded.records_out, message=excluded.message, started_at=excluded.started_at,
                 finished_at=excluded.finished_at""",
            (e["run_id"], d, e["task_name"], e["status"], e.get("records_in"), e.get("records_out"),
             (e.get("message") or "")[:2000], e.get("started_at"), e.get("finished_at")),
        )
        n += 1
    return n


def run(d: str, db_path: Path | None = None) -> dict:
    products = read_parquet_rows(config.processed_partition("products", d))
    if not products:
        raise FileNotFoundError(f"No processed products for {d}")
    changes = read_parquet_rows(config.processed_partition("price_history", d))
    matches = read_parquet_rows(config.processed_partition("product_matches", d))

    with closing(connect(db_path)) as conn:
        init_db(conn)
        with conn:  # one transaction
            did = _ensure_date(conn, d)
            sids = _source_ids(conn)
            for tbl in ("fact_price", "fact_price_change", "product_match", "data_quality_logs"):
                conn.execute(f"DELETE FROM {tbl} WHERE date_id=?", (did,))
            pid_map: dict[tuple[str, str], int] = {}
            for r in products:
                sid = sids[r["source_name"]]
                pid = _upsert_product(conn, sid, r, d)
                pid_map[(r["source_name"], r["product_id"])] = pid
                conn.execute(
                    """INSERT INTO fact_price(product_id, source_id, seller_id, date_id, current_price, original_price,
                           discount_amount, discount_percentage, in_stock, scrape_timestamp) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (pid, sid, _seller_id(conn, sid, r["seller_name"] or "Unknown"), did, r["current_price"],
                     r["original_price"], r["discount_amount"], r["discount_percentage"], int(bool(r["in_stock"])),
                     r["scrape_timestamp"]),
                )
            n_changes = 0
            for c in changes:
                key = (c["source_name"], c["product_id"])
                pid = pid_map.get(key)
                if pid is None:  # product missing today: look it up from earlier days
                    row = conn.execute(
                        "SELECT product_id FROM dim_product WHERE source_id=? AND source_product_id=?",
                        (sids[c["source_name"]], c["product_id"]),
                    ).fetchone()
                    if row is None:
                        continue
                    pid = row[0]
                prev_did = _ensure_date(conn, c["previous_date"]) if c.get("previous_date") else None
                conn.execute(
                    """INSERT INTO fact_price_change(product_id, source_id, date_id, previous_date_id, previous_price,
                           current_price, price_difference, change_percentage, direction, stock_change)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (pid, sids[c["source_name"]], did, prev_did, c["previous_price"], c["current_price"],
                     c["price_difference"], c["change_percentage"], c["direction"], c["stock_change"]),
                )
                n_changes += 1
            n_matches = 0
            for m in matches:
                a, b = pid_map.get(("daraz", m["daraz_product_id"])), pid_map.get(("telex", m["telex_product_id"]))
                if a and b:
                    conn.execute(
                        """INSERT INTO product_match(daraz_product_id, telex_product_id, confidence_score, confidence_level,
                               evidence, date_id) VALUES (?,?,?,?,?,?)""",
                        (a, b, m["confidence_score"], m["confidence_level"], m["evidence"], did),
                    )
                    n_matches += 1
            for src, name, val, status, details in _quality_rows(d):
                conn.execute(
                    "INSERT INTO data_quality_logs(date_id, source_name, check_name, check_value, status, details) VALUES (?,?,?,?,?,?)",
                    (did, src, name, val, status, details),
                )
            n_logs = _pipeline_logs(conn, d)
    result = {"date": d, "products": len(products), "price_changes": n_changes, "matches": n_matches, "pipeline_logs": n_logs}
    log.info("load_data %s", result)
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(run(ap.parse_args().date))
