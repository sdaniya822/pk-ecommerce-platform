"""Airflow DAG: ecommerce_data_pipeline

collect_daraz ─┐
               ├─> validate_raw -> archive_raw -> spark_clean -> spark_normalize
collect_telex ─┘        -> spark_match -> spark_price_changes -> load_warehouse
                        -> daily_digest -> log_pipeline_results (runs even after failures)

* daily at 02:00 PKT (21:00 UTC), no catch-up backfill, one active run at a time
* 2 retries per task with 10-minute delay (collectors: 3 retries, 15 min)
* every task logs status/counts to data/logs/runs/<date>/ which the final
  task copies into warehouse.pipeline_logs; failures also call on_failure
  (writes the error log; plug in e-mail/Slack via Airflow connections)
* duplicate daily records are prevented by date-partitioned outputs and the
  UNIQUE(product_id, date_id) constraints in warehouse.db
* only load_warehouse / daily_digest / log_pipeline_results write the DB, and
  they run strictly one after another
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule

PROJECT_ROOT = os.environ.get("PROJECT_ROOT", "/opt/project")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pipeline_tasks as pt  # noqa: E402

log = logging.getLogger("ecommerce_dag")


def _call(task_fn):
    def runner(ds: str, run_id: str, **_):
        os.environ["PIPELINE_RUN_ID"] = run_id
        return task_fn(ds, run_id=run_id)

    return runner


def _flush(ds: str, **_):
    pt.flush_logs(ds)


def on_failure(context):
    ti = context["task_instance"]
    log.error("Task %s failed for %s (try %s): %s", ti.task_id, context["ds"], ti.try_number, context.get("exception"))


default_args = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
    "retry_exponential_backoff": True,
    "on_failure_callback": on_failure,
    "execution_timeout": timedelta(hours=1),
}

with DAG(
    dag_id="ecommerce_data_pipeline",
    description="Daraz + Telex price collection, Spark processing, SQLite warehouse, digest",
    start_date=datetime(2026, 12, 1),
    schedule="0 21 * * *",  # 02:00 Asia/Karachi
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["ecommerce", "pakistan", "academic"],
) as dag:
    collectors = [
        PythonOperator(task_id=name, python_callable=_call(fn), retries=3, retry_delay=timedelta(minutes=15))
        for name, fn in (("collect_daraz", pt.collect_daraz), ("collect_telex", pt.collect_telex))
    ]
    chain = [
        PythonOperator(task_id=name, python_callable=_call(fn))
        for name, fn in (
            ("validate_raw", pt.validate_raw),
            ("archive_raw", pt.archive_raw),
            ("spark_clean", pt.spark_clean),
            ("spark_normalize", pt.spark_normalize),
            ("spark_match", pt.spark_match),
            ("spark_price_changes", pt.spark_price_changes),
            ("load_warehouse", pt.load_warehouse),
            ("daily_digest", pt.daily_digest),
        )
    ]
    log_results = PythonOperator(task_id="log_pipeline_results", python_callable=_flush, trigger_rule=TriggerRule.ALL_DONE, retries=0)

    collectors >> chain[0]
    for up, down in zip(chain, chain[1:]):
        up >> down
    chain[-1] >> log_results
