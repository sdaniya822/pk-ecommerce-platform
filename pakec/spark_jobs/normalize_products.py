"""Spark job 2 - normalise brands, titles, model numbers and specs.

Reads data/processed/clean/date=<D>/ and writes
data/processed/products/date=<D>/ with the original columns plus
brand, product_name_normalized, ram_gb, storage_gb, model_key,
is_accessory and condition.

Usage:  python -m spark_jobs.normalize_products --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging

import config
from processing.core import normalize_record
from spark_jobs.common import (
    CLEAN_FIELDS,
    NORM_FIELDS,
    engine,
    get_spark,
    read_parquet_rows,
    spark_schema,
    write_json,
    write_parquet_local,
)

log = logging.getLogger("spark_jobs.normalize")
PRODUCT_FIELDS = CLEAN_FIELDS + NORM_FIELDS


def run(date: str) -> dict:
    src_dir = config.processed_partition("clean", date)
    out_dir = config.processed_partition("products", date)
    if not (src_dir / "_SUCCESS").exists():
        raise FileNotFoundError(f"Run clean_data first: {src_dir} missing")
    eng = engine()
    if eng == "spark":
        from pyspark.sql import functions as F

        spark = get_spark("normalize_products")
        df = spark.read.parquet(str(src_dir))
        norm_udf = F.udf(lambda name, brand: normalize_record({"product_name": name, "brand_original": brand}), spark_schema(NORM_FIELDS))
        df = df.withColumn("_n", norm_udf("product_name", "brand_original"))
        df = df.select(*[c for c, _ in CLEAN_FIELDS], *[F.col(f"_n.{c}").alias(c) for c, _ in NORM_FIELDS])
        df.coalesce(1).write.mode("overwrite").parquet(str(out_dir))
        summary = df.groupBy("source_name").agg(
            F.count("*").alias("products"),
            F.sum(F.when(F.col("brand") == "Unknown", 1).otherwise(0)).alias("unknown_brand"),
            F.sum(F.when(F.col("is_accessory"), 1).otherwise(0)).alias("accessories"),
            F.sum(F.when(F.col("storage_gb").isNull(), 1).otherwise(0)).alias("no_storage"),
        ).collect()
        stats = {r["source_name"]: r.asDict() for r in summary}
    else:
        rows = [{**r, **normalize_record(r)} for r in read_parquet_rows(src_dir)]
        write_parquet_local(rows, PRODUCT_FIELDS, out_dir)
        stats = {}
        for r in rows:
            s = stats.setdefault(r["source_name"], {"products": 0, "unknown_brand": 0, "accessories": 0, "no_storage": 0})
            s["products"] += 1
            s["unknown_brand"] += r["brand"] == "Unknown"
            s["accessories"] += bool(r["is_accessory"])
            s["no_storage"] += r["storage_gb"] is None
    result = {"date": date, "engine": eng, "sources": stats}
    write_json(result, config.QUALITY_DIR / f"date={date}" / "normalize_stats.json")
    log.info("normalize_products %s: %s", date, json.dumps(stats))
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(json.dumps(run(ap.parse_args().date), indent=2))
