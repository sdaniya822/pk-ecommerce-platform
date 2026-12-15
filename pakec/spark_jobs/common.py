"""Spark session factory, schemas and small IO helpers shared by the jobs.

Engine selection (env PROCESSING_ENGINE):
  spark - always use PySpark (default inside Docker/Airflow; fails if Java is missing)
  auto  - PySpark when a Java runtime is available, otherwise the local
          engine (pyarrow) with a loud warning; used for quick dev runs
  local - pyarrow only (unit tests / machines without Java)

Both engines call the same record-level functions in processing/core.py, so
results are identical; Spark is what makes the job scale.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path

import config

log = logging.getLogger("spark_jobs")

CLEAN_FIELDS = [
    ("source_name", "string"), ("product_id", "string"), ("product_name", "string"),
    ("brand_original", "string"), ("category", "string"), ("source_category", "string"),
    ("seller_name", "string"), ("current_price", "double"), ("original_price", "double"),
    ("discount_amount", "double"), ("discount_percentage", "double"), ("advertised_discount_raw", "string"),
    ("currency", "string"), ("in_stock", "boolean"), ("product_url", "string"), ("product_sku", "string"),
    ("scrape_timestamp", "string"),
]
NORM_FIELDS = [
    ("brand", "string"), ("product_name_normalized", "string"), ("ram_gb", "int"), ("storage_gb", "int"),
    ("model_key", "string"), ("is_accessory", "boolean"), ("condition", "string"),
]


def java_available() -> bool:
    return bool(os.environ.get("JAVA_HOME") or shutil.which("java"))


def engine() -> str:
    choice = os.environ.get("PROCESSING_ENGINE", "auto").lower()
    if choice == "spark":
        return "spark"
    if choice == "local":
        return "local"
    try:
        import pyspark  # noqa: F401
    except ImportError:
        log.warning("PySpark not installed - using local engine")
        return "local"
    if not java_available():
        log.warning("No Java runtime found - using local engine. Run inside Docker for real Spark.")
        return "local"
    return "spark"


_spark = None


def get_spark(app: str = "pak-ecommerce"):
    global _spark
    if _spark is None:
        from pyspark.sql import SparkSession

        _spark = (
            SparkSession.builder.appName(app)
            .master(os.environ.get("SPARK_MASTER", "local[*]"))
            .config("spark.sql.session.timeZone", "UTC")
            .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "8"))
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        _spark.sparkContext.setLogLevel("WARN")
    return _spark


def spark_schema(fields):
    from pyspark.sql import types as T

    tmap = {"string": T.StringType(), "double": T.DoubleType(), "boolean": T.BooleanType(), "int": T.IntegerType()}
    return T.StructType([T.StructField(n, tmap[t], True) for n, t in fields])


def arrow_schema(fields):
    import pyarrow as pa

    tmap = {"string": pa.string(), "double": pa.float64(), "boolean": pa.bool_(), "int": pa.int32()}
    return pa.schema([(n, tmap[t]) for n, t in fields])


# ------------------------------------------------------------------ local IO
def write_parquet_local(rows: list[dict], fields, out_dir: Path) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    schema = arrow_schema(fields)
    table = pa.Table.from_pylist([{n: r.get(n) for n, _ in fields} for r in rows], schema=schema)
    pq.write_table(table, out_dir / "part-00000.parquet")
    (out_dir / "_SUCCESS").write_text("")


def read_parquet_rows(path: Path) -> list[dict]:
    import pyarrow.parquet as pq

    if not path.exists():
        return []
    return pq.read_table(path).to_pylist()


def write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def previous_partition_date(dataset: str, date: str) -> str | None:
    base = config.PROCESSED_DIR / dataset
    if not base.exists():
        return None
    dates = sorted(p.name.split("=", 1)[1] for p in base.glob("date=*") if (p / "_SUCCESS").exists())
    earlier = [d for d in dates if d < date]
    return earlier[-1] if earlier else None
