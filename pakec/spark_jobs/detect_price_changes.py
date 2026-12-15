"""Spark job 4 - compare today's prices with the previous recorded snapshot.

For every (source, product_id) present today, finds the most recent earlier
snapshot in data/processed/products/ and computes

  price_difference  = today - previous
  change_percentage = price_difference / previous * 100
  direction         = increase | decrease | unchanged | new
  stock_change      = became_unavailable | back_in_stock | none

Products seen before but missing today are emitted with direction
'missing' so the digest can report them.

Output: data/processed/price_history/date=<D>/

Usage:  python -m spark_jobs.detect_price_changes --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging
from collections import Counter

import config
from spark_jobs.common import engine, get_spark, previous_partition_date, read_parquet_rows, write_json, write_parquet_local

log = logging.getLogger("spark_jobs.price_changes")

CHANGE_FIELDS = [
    ("source_name", "string"), ("product_id", "string"), ("previous_date", "string"),
    ("previous_price", "double"), ("current_price", "double"), ("price_difference", "double"),
    ("change_percentage", "double"), ("direction", "string"), ("previous_in_stock", "boolean"),
    ("in_stock", "boolean"), ("stock_change", "string"),
]


def classify(prev_price, cur_price, prev_stock, cur_stock) -> dict:
    """Shared rule used by both engines and by the tests."""
    if cur_price is None:
        return {"price_difference": None, "change_percentage": None, "direction": "missing", "stock_change": "none"}
    if prev_price is None:
        return {"price_difference": None, "change_percentage": None, "direction": "new", "stock_change": "none"}
    diff = round(cur_price - prev_price, 2)
    pct = round(diff / prev_price * 100, 2) if prev_price else None
    direction = "increase" if diff > 0 else "decrease" if diff < 0 else "unchanged"
    stock = "none"
    if prev_stock is True and cur_stock is False:
        stock = "became_unavailable"
    elif prev_stock is False and cur_stock is True:
        stock = "back_in_stock"
    return {"price_difference": diff, "change_percentage": pct, "direction": direction, "stock_change": stock}


def run(date: str) -> dict:
    cur_dir = config.processed_partition("products", date)
    out_dir = config.processed_partition("price_history", date)
    if not (cur_dir / "_SUCCESS").exists():
        raise FileNotFoundError(f"Run normalize_products first: {cur_dir} missing")
    prev_date = previous_partition_date("products", date)
    eng = engine()

    if eng == "spark":
        from pyspark.sql import functions as F
        from pyspark.sql import types as T

        spark = get_spark("detect_price_changes")
        cur = spark.read.parquet(str(cur_dir)).select("source_name", "product_id", "current_price", "in_stock")
        if prev_date:
            prev = spark.read.parquet(str(config.processed_partition("products", prev_date))).select(
                "source_name", "product_id", F.col("current_price").alias("previous_price"),
                F.col("in_stock").alias("previous_in_stock"),
            )
        else:
            prev = spark.createDataFrame([], "source_name string, product_id string, previous_price double, previous_in_stock boolean")
        joined = cur.join(prev, ["source_name", "product_id"], "full_outer")
        rule_schema = T.StructType([
            T.StructField("price_difference", T.DoubleType()), T.StructField("change_percentage", T.DoubleType()),
            T.StructField("direction", T.StringType()), T.StructField("stock_change", T.StringType()),
        ])
        rule = F.udf(classify, rule_schema)
        res = joined.withColumn("_c", rule("previous_price", "current_price", "previous_in_stock", "in_stock")).select(
            "source_name", "product_id", F.lit(prev_date).cast("string").alias("previous_date"),
            "previous_price", "current_price", "_c.price_difference", "_c.change_percentage", "_c.direction",
            "previous_in_stock", "in_stock", "_c.stock_change",
        )
        res.coalesce(1).write.mode("overwrite").parquet(str(out_dir))
        rows = [r.asDict() for r in res.select("direction", "stock_change").collect()]
    else:
        cur = {(r["source_name"], r["product_id"]): r for r in read_parquet_rows(cur_dir)}
        prev = {}
        if prev_date:
            prev = {(r["source_name"], r["product_id"]): r for r in read_parquet_rows(config.processed_partition("products", prev_date))}
        rows = []
        for key in cur.keys() | prev.keys():
            c, p = cur.get(key), prev.get(key)
            rows.append({
                "source_name": key[0], "product_id": key[1], "previous_date": prev_date,
                "previous_price": p["current_price"] if p else None,
                "current_price": c["current_price"] if c else None,
                "previous_in_stock": p["in_stock"] if p else None,
                "in_stock": c["in_stock"] if c else None,
                **classify(p["current_price"] if p else None, c["current_price"] if c else None,
                           p["in_stock"] if p else None, c["in_stock"] if c else None),
            })
        write_parquet_local(rows, CHANGE_FIELDS, out_dir)

    stats = {
        "date": date,
        "engine": eng,
        "previous_date": prev_date,
        "directions": dict(Counter(r["direction"] for r in rows)),
        "stock_changes": dict(Counter(r["stock_change"] for r in rows)),
    }
    write_json(stats, config.QUALITY_DIR / f"date={date}" / "price_change_stats.json")
    log.info("detect_price_changes %s: %s", date, stats)
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(json.dumps(run(ap.parse_args().date), indent=2))
