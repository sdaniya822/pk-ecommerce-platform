"""Spark job 3 - match identical products across Daraz and Telex.

Blocking: candidates must share brand and category (join key), which keeps
the comparison space small. Each candidate pair is scored by
processing.core.match_score (brand, model numbers, variant words, storage,
RAM, series, fuzzy title similarity). For each Daraz listing the best Telex
offer is kept. Pairs below MATCH_LOW are discarded; 'low' pairs are stored
for review but are never shown as confirmed comparisons.

Output: data/processed/product_matches/date=<D>/

Usage:  python -m spark_jobs.match_products --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging
from collections import Counter

import config
from processing.core import confidence_level, match_products, match_score
from spark_jobs.common import engine, get_spark, read_parquet_rows, write_json, write_parquet_local

log = logging.getLogger("spark_jobs.match")

MATCH_FIELDS = [
    ("daraz_product_id", "string"), ("telex_product_id", "string"), ("confidence_score", "double"),
    ("confidence_level", "string"), ("evidence", "string"),
]
SCORE_COLS = [
    "product_id", "brand", "category", "product_name_normalized", "storage_gb", "ram_gb", "is_accessory",
    "condition", "current_price",
]


def run(date: str) -> dict:
    src = config.processed_partition("products", date)
    out_dir = config.processed_partition("product_matches", date)
    if not (src / "_SUCCESS").exists():
        raise FileNotFoundError(f"Run normalize_products first: {src} missing")
    eng = engine()
    hi, med, lo = config.MATCH_HIGH, config.MATCH_MEDIUM, config.MATCH_LOW

    if eng == "spark":
        from pyspark.sql import Window
        from pyspark.sql import functions as F
        from pyspark.sql import types as T

        spark = get_spark("match_products")
        df = spark.read.parquet(str(src)).filter(~F.col("is_accessory") & (F.col("condition") == "new"))
        d = df.filter(F.col("source_name") == "daraz").select(*[F.col(c).alias(f"d_{c}") for c in SCORE_COLS])
        t = df.filter(F.col("source_name") == "telex").select(*[F.col(c).alias(f"t_{c}") for c in SCORE_COLS])
        pairs = d.join(t, (F.col("d_brand") == F.col("t_brand")) & (F.col("d_category") == F.col("t_category")) & (F.col("d_brand") != "Unknown"))

        score_schema = T.StructType([T.StructField("score", T.DoubleType()), T.StructField("evidence", T.StringType())])

        def _score(*vals):
            n = len(SCORE_COLS)
            a, b = dict(zip(SCORE_COLS, vals[:n])), dict(zip(SCORE_COLS, vals[n:]))
            s, ev = match_score(a, b)
            return (float(s), json.dumps(ev))

        score_udf = F.udf(_score, score_schema)
        level_udf = F.udf(lambda s: confidence_level(s, hi, med, lo), T.StringType())
        scored = pairs.withColumn("_s", score_udf(*[f"d_{c}" for c in SCORE_COLS], *[f"t_{c}" for c in SCORE_COLS]))
        scored = scored.filter(F.col("_s.score") >= lo)
        w = Window.partitionBy("d_product_id").orderBy(F.col("_s.score").desc(), F.col("t_current_price").asc())
        best = scored.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1")
        result = best.select(
            F.col("d_product_id").alias("daraz_product_id"),
            F.col("t_product_id").alias("telex_product_id"),
            F.col("_s.score").alias("confidence_score"),
            level_udf(F.col("_s.score")).alias("confidence_level"),
            F.col("_s.evidence").alias("evidence"),
        )
        result.coalesce(1).write.mode("overwrite").parquet(str(out_dir))
        rows = [r.asDict() for r in result.collect()]
        n_daraz = df.filter(F.col("source_name") == "daraz").count()
        n_telex = df.filter(F.col("source_name") == "telex").count()
    else:
        prods = [p for p in read_parquet_rows(src) if not p["is_accessory"] and p["condition"] == "new"]
        dz = [p for p in prods if p["source_name"] == "daraz"]
        tx = [p for p in prods if p["source_name"] == "telex"]
        rows = match_products(dz, tx, hi, med, lo)
        for r in rows:
            r["evidence"] = json.dumps(r["evidence"])
        write_parquet_local(rows, MATCH_FIELDS, out_dir)
        n_daraz, n_telex = len(dz), len(tx)

    levels = Counter(r["confidence_level"] for r in rows)
    stats = {
        "date": date,
        "engine": eng,
        "daraz_candidates": n_daraz,
        "telex_candidates": n_telex,
        "matched_pairs": len(rows),
        "levels": dict(levels),
        "telex_products_matched": len({r["telex_product_id"] for r in rows if r["confidence_level"] in ("high", "medium")}),
        "match_rate_daraz": round(sum(levels[l] for l in ("high", "medium")) / n_daraz, 4) if n_daraz else 0.0,
    }
    write_json(stats, config.QUALITY_DIR / f"date={date}" / "match_stats.json")
    log.info("match_products %s: %s", date, stats)
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(json.dumps(run(ap.parse_args().date), indent=2))
