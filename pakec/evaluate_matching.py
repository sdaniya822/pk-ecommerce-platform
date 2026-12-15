"""Evaluate product matching against manually labelled pairs from real data.

Step 1 - export a labelling sheet from the warehouse (latest date):
    python evaluate_matching.py export --out docs/match_labelling.csv --n 150
  The sheet holds every confirmed match plus near-miss candidates (same brand,
  same storage, different decision) so both precision and recall are tested.
  Fill the `is_same` column with 1 / 0 by checking the two listings by hand.

Step 2 - score the filled sheet:
    python evaluate_matching.py score --labels docs/match_labelling.csv
  Prints precision, recall and F1 for confirmed (high + medium) matches and
  stores the labels in warehouse.match_labels.
"""
from __future__ import annotations

import argparse
import csv
import random
import sqlite3
from contextlib import closing

import config
from processing.core import confidence_level, match_score

COLS = ["product_id", "brand", "category", "product_name", "product_name_normalized", "storage_gb", "ram_gb", "is_accessory", "condition", "current_price"]


def _products(conn, source):
    rows = conn.execute(
        """SELECT p.product_id, p.source_product_id, b.brand_name brand, c.category_name category, p.product_name,
                  p.product_name_normalized, p.storage_gb, p.ram_gb, p.is_accessory, p.condition, fp.current_price
           FROM dim_product p JOIN dim_source s USING(source_id) JOIN fact_price fp USING(product_id)
           JOIN dim_brand b USING(brand_id) JOIN dim_category c USING(category_id)
           WHERE s.source_name=? AND fp.date_id=(SELECT MAX(date_id) FROM fact_price) AND p.is_accessory=0 AND p.condition='new'""",
        (source,),
    ).fetchall()
    return [dict(r) for r in rows]


def export(out: str, n: int) -> None:
    with closing(sqlite3.connect(config.WAREHOUSE_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        dz, tx = _products(conn, "daraz"), _products(conn, "telex")
    pairs = []
    for a in dz:
        for b in tx:
            if a["brand"] != b["brand"] or a["brand"] == "Unknown":
                continue
            s, ev = match_score(a, b)
            level = confidence_level(s, config.MATCH_HIGH, config.MATCH_MEDIUM, config.MATCH_LOW)
            near = a["storage_gb"] == b["storage_gb"] and a["category"] == b["category"]
            if level != "unmatched" or near:
                pairs.append((a, b, s, level, ev.get("blocker", "")))
    confirmed = [p for p in pairs if p[3] in ("high", "medium")]
    others = [p for p in pairs if p[3] not in ("high", "medium")]
    random.seed(7)
    sample = confirmed + random.sample(others, min(len(others), max(0, n - len(confirmed))))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["daraz_source_product_id", "telex_source_product_id", "daraz_title", "telex_title", "score", "predicted", "blocker", "is_same"])
        for a, b, s, level, blocker in sample:
            w.writerow([a["source_product_id"], b["source_product_id"], a["product_name"], b["product_name"], s, level, blocker, ""])
    print(f"Wrote {len(sample)} pairs ({len(confirmed)} confirmed) to {out}. Fill is_same with 1/0, then run `score`.")


def score(labels: str) -> dict:
    tp = fp = fn = tn = 0
    rows = list(csv.DictReader(open(labels, encoding="utf-8")))
    labelled = [r for r in rows if r["is_same"].strip() in ("0", "1")]
    for r in labelled:
        pred, truth = r["predicted"] in ("high", "medium"), r["is_same"].strip() == "1"
        tp += pred and truth
        fp += pred and not truth
        fn += truth and not pred
        tn += not pred and not truth
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
    with closing(sqlite3.connect(config.WAREHOUSE_PATH)) as conn, conn:
        conn.executemany(
            "INSERT OR REPLACE INTO match_labels VALUES (?,?,?,?)",
            [(r["daraz_source_product_id"], r["telex_source_product_id"], int(r["is_same"]), "manual") for r in labelled],
        )
    res = {"labelled": len(labelled), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(p, 3), "recall": round(rc, 3), "f1": round(f1, 3)}
    print(res)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--out", default="docs/match_labelling.csv")
    e.add_argument("--n", type=int, default=150)
    s = sub.add_parser("score")
    s.add_argument("--labels", default="docs/match_labelling.csv")
    a = ap.parse_args()
    export(a.out, a.n) if a.cmd == "export" else score(a.labels)
