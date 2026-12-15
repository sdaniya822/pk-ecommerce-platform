"""Spark job 1 - clean raw snapshots.

Reads data/raw/source=*/date=<D>/products.json (never modifies it),
validates and standardises every record with processing.core.clean_record,
removes duplicates, and writes:

  data/processed/clean/date=<D>/          Parquet, cleaned records
  data/rejected/<source>/date=<D>/rejected.json   rejected records + reason
  data/quality/date=<D>/clean_stats.json  counts per source / reason

Usage:  python -m spark_jobs.clean_data --date 2026-12-07
"""
from __future__ import annotations

import argparse
import json
import logging
from collections import Counter

import config
from collectors.common import latest_raw_file
from processing.core import clean_record
from spark_jobs.common import CLEAN_FIELDS, engine, get_spark, spark_schema, write_json, write_parquet_local

log = logging.getLogger("spark_jobs.clean")
SOURCES = ("daraz", "telex")


def _load_raw(date: str) -> dict[str, list[dict]]:
    out = {}
    for src in SOURCES:
        f = latest_raw_file(src, date)
        if f is None:
            log.warning("No raw snapshot for %s on %s", src, date)
            out[src] = []
            continue
        out[src] = json.loads(f.read_text(encoding="utf-8"))
    return out


def _apply(rec: dict):
    clean, reason = clean_record(rec)
    if clean is None:
        return ("rejected", {"reason": reason, "record": {k: v for k, v in rec.items() if k != "raw"}})
    return ("ok", clean)


def _dedupe_key(r: dict):
    return (r["source_name"], r["product_id"])


def run(date: str) -> dict:
    raw = _load_raw(date)
    stats = {"date": date, "engine": engine(), "sources": {}}
    eng = stats["engine"]
    out_dir = config.processed_partition("clean", date)

    if eng == "spark":
        spark = get_spark("clean_data")
        sc = spark.sparkContext
        all_raw = [r for src in SOURCES for r in raw[src]]
        rdd = sc.parallelize(all_raw, max(2, len(all_raw) // 2000 + 1)).map(_apply).cache()
        ok = rdd.filter(lambda x: x[0] == "ok").map(lambda x: x[1])
        rejected = rdd.filter(lambda x: x[0] == "rejected").map(lambda x: x[1]).collect()
        from pyspark.sql import Window
        from pyspark.sql import functions as F

        df = spark.createDataFrame(ok.map(lambda r: tuple(r.get(n) for n, _ in CLEAN_FIELDS)), spark_schema(CLEAN_FIELDS))
        before = df.groupBy("source_name").count().collect()
        # keep the latest observation per (source, product_id)
        w = Window.partitionBy("source_name", "product_id").orderBy(F.col("scrape_timestamp").desc())
        df = df.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")
        after = df.groupBy("source_name").count().collect()
        df.coalesce(1).write.mode("overwrite").parquet(str(out_dir))
        valid_before = {r["source_name"]: r["count"] for r in before}
        valid_after = {r["source_name"]: r["count"] for r in after}
    else:
        rows, rejected = [], []
        for src in SOURCES:
            for rec in raw[src]:
                kind, val = _apply(rec)
                (rows if kind == "ok" else rejected).append(val)
        valid_before = Counter(r["source_name"] for r in rows)
        latest: dict = {}
        for r in rows:
            k = _dedupe_key(r)
            if k not in latest or (r["scrape_timestamp"] or "") > (latest[k]["scrape_timestamp"] or ""):
                latest[k] = r
        deduped = list(latest.values())
        valid_after = Counter(r["source_name"] for r in deduped)
        write_parquet_local(deduped, CLEAN_FIELDS, out_dir)

    for src in SOURCES:
        rej = [r for r in rejected if (r["record"].get("source_name") or "").lower() == src]
        rej_dir = config.REJECTED_DIR / src / f"date={date}"
        write_json(rej, rej_dir / "rejected.json")
        stats["sources"][src] = {
            "raw_records": len(raw[src]),
            "valid_records": int(valid_before.get(src, 0)),
            "duplicates_removed": int(valid_before.get(src, 0)) - int(valid_after.get(src, 0)),
            "processed_records": int(valid_after.get(src, 0)),
            "rejected_records": len(rej),
            "rejection_reasons": dict(Counter(r["reason"] for r in rej)),
        }
    write_json(stats, config.QUALITY_DIR / f"date={date}" / "clean_stats.json")
    log.info("clean_data %s: %s", date, json.dumps(stats["sources"]))
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    print(json.dumps(run(ap.parse_args().date), indent=2))
