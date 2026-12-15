"""Task functions shared by the Airflow DAG and the local runner.

Every task writes a JSON log entry to data/logs/runs/<date>/<task>.json
(success or failure, record counts, message). The warehouse loader copies
these into the pipeline_logs table, so the DB keeps exactly one writer.

Local run of the whole pipeline (no Airflow):
    python pipeline_tasks.py --date 2026-12-07            # collect + process + load + digest
    python pipeline_tasks.py --date 2026-12-07 --skip-collect
"""
from __future__ import annotations

import argparse
import functools
import json
import logging
import os
import traceback
import uuid
from datetime import date as date_cls

import config
from collectors.common import latest_raw_file, setup_logging, utc_now_iso

log = logging.getLogger("pipeline")


def _log_entry(date: str, task: str, run_id: str, **fields) -> None:
    d = config.LOG_DIR / "runs" / date
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{task}.json").write_text(json.dumps({"task_name": task, "run_id": run_id, **fields}, indent=2, default=str), encoding="utf-8")


def logged(task_name: str):
    """Decorator: record start/end/status/counts of a task; re-raise failures so Airflow retries."""

    def deco(fn):
        @functools.wraps(fn)
        def wrapper(date: str, run_id: str | None = None, **kw):
            run_id = run_id or os.environ.get("PIPELINE_RUN_ID") or f"manual-{date}-{uuid.uuid4().hex[:6]}"
            started = utc_now_iso()
            try:
                result = fn(date, **kw) or {}
            except Exception as exc:
                _log_entry(date, task_name, run_id, status="failed", started_at=started, finished_at=utc_now_iso(),
                           message=f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-1500:]}")
                log.error("Task %s failed for %s: %s", task_name, date, exc)
                raise
            _log_entry(date, task_name, run_id, status="success", started_at=started, finished_at=utc_now_iso(),
                       records_in=result.get("records_in"), records_out=result.get("records_out"),
                       message=json.dumps(result, default=str)[:2000])
            return result

        return wrapper

    return deco


# ------------------------------------------------------------------ tasks
@logged("collect_daraz")
def collect_daraz(date: str) -> dict:
    from collectors import daraz_collector

    if latest_raw_file("daraz", date) and not os.environ.get("FORCE_RECOLLECT"):
        n = len(json.loads(latest_raw_file("daraz", date).read_text(encoding="utf-8")))
        return {"skipped": "snapshot already exists for this date", "records_out": n}
    r = daraz_collector.run(date)
    return {**r, "records_out": r["records"]}


@logged("collect_telex")
def collect_telex(date: str) -> dict:
    from collectors import telex_collector

    if latest_raw_file("telex", date) and not os.environ.get("FORCE_RECOLLECT"):
        n = len(json.loads(latest_raw_file("telex", date).read_text(encoding="utf-8")))
        return {"skipped": "snapshot already exists for this date", "records_out": n}
    if os.environ.get("TELEX_USE_SAMPLE", "").lower() in ("1", "true", "yes"):
        r = telex_collector.load_sample(date)
    else:
        r = telex_collector.run(date)
    return {**r, "records_out": r["records"]}


@logged("validate_raw")
def validate_raw(date: str) -> dict:
    """Check that each source produced a readable, non-empty snapshot with a manifest."""
    out, problems = {}, []
    for src in ("daraz", "telex"):
        f = latest_raw_file(src, date)
        if f is None:
            problems.append(f"{src}: no raw snapshot")
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{src}: invalid JSON ({exc})")
            continue
        if not isinstance(data, list) or not data:
            problems.append(f"{src}: empty snapshot")
        if not (f.parent / "_manifest.json").exists():
            problems.append(f"{src}: manifest missing")
        out[src] = len(data) if isinstance(data, list) else 0
        manifest = json.loads((f.parent / "_manifest.json").read_text(encoding="utf-8")) if (f.parent / "_manifest.json").exists() else {}
        if manifest.get("sample"):
            out[f"{src}_is_sample"] = True
            log.warning("%s snapshot for %s is SAMPLE data", src, date)
    if problems:
        raise ValueError("; ".join(problems))
    n = sum(v for v in out.values() if not isinstance(v, bool))
    return {"files": out, "records_in": n, "records_out": n}


@logged("archive_raw")
def archive_raw(date: str) -> dict:
    """Mark the day's raw snapshots read-only so cleaning can never overwrite them."""
    import stat

    n = 0
    for src in ("daraz", "telex"):
        base = config.raw_partition(src, date)
        for f in base.glob("*.json"):
            f.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
            n += 1
    return {"files_protected": n}


@logged("spark_clean")
def spark_clean(date: str) -> dict:
    from spark_jobs import clean_data

    s = clean_data.run(date)
    src = s["sources"].values()
    return {**s, "records_in": sum(x["raw_records"] for x in src), "records_out": sum(x["processed_records"] for x in src)}


@logged("spark_normalize")
def spark_normalize(date: str) -> dict:
    from spark_jobs import normalize_products

    s = normalize_products.run(date)
    return {**s, "records_out": sum(v["products"] for v in s["sources"].values())}


@logged("spark_match")
def spark_match(date: str) -> dict:
    from spark_jobs import match_products

    s = match_products.run(date)
    return {**s, "records_out": s["matched_pairs"]}


@logged("spark_price_changes")
def spark_price_changes(date: str) -> dict:
    from spark_jobs import detect_price_changes

    s = detect_price_changes.run(date)
    return {**s, "records_out": sum(s["directions"].values())}


@logged("load_warehouse")
def load_warehouse(date: str) -> dict:
    from database import load_data

    r = load_data.run(date)
    return {**r, "records_out": r["products"]}


@logged("daily_digest")
def daily_digest(date: str) -> dict:
    from ai_assistant import daily_digest as dd

    r = dd.run(date)
    return {"summary_source": r["summary_source"], "records_out": 1}


def flush_logs(date: str) -> None:
    """Copy task log files into pipeline_logs (called by the final DAG task)."""
    from contextlib import closing

    from database import load_data

    with closing(load_data.connect()) as conn:
        load_data.init_db(conn)
        with conn:
            load_data._pipeline_logs(conn, date)


TASK_ORDER = [
    collect_daraz, collect_telex, validate_raw, archive_raw, spark_clean, spark_normalize,
    spark_match, spark_price_changes, load_warehouse, daily_digest,
]


def run_all(date: str, skip_collect: bool = False) -> None:
    run_id = f"local-{date}-{uuid.uuid4().hex[:6]}"
    try:
        for task in TASK_ORDER:
            if skip_collect and task in (collect_daraz, collect_telex):
                continue
            log.info("=== %s ===", task.__name__)
            task(date, run_id=run_id)
    finally:
        flush_logs(date)


if __name__ == "__main__":
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date_cls.today().isoformat())
    ap.add_argument("--skip-collect", action="store_true")
    a = ap.parse_args()
    run_all(a.date, a.skip_collect)
