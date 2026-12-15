import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"


@pytest.fixture
def lake(tmp_path, monkeypatch):
    """Point every data path at a temp dir and force the local engine."""
    data = tmp_path / "data"
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "RAW_DIR", data / "raw")
    monkeypatch.setattr(config, "PROCESSED_DIR", data / "processed")
    monkeypatch.setattr(config, "REJECTED_DIR", data / "rejected")
    monkeypatch.setattr(config, "QUALITY_DIR", data / "quality")
    monkeypatch.setattr(config, "LOG_DIR", data / "logs")
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "warehouse.db")
    monkeypatch.setenv("PROCESSING_ENGINE", "local")
    monkeypatch.delenv("DIGEST_USE_LLM", raising=False)
    from ai_assistant import tools

    monkeypatch.setattr(tools, "_DB_OVERRIDE", tmp_path / "warehouse.db")
    return tmp_path


@pytest.fixture
def records():
    return json.loads((FIXTURES / "pipeline_records.json").read_text(encoding="utf-8"))


def write_day(day_records: dict, date: str):
    from collectors.common import write_raw_snapshot

    for src, recs in day_records.items():
        write_raw_snapshot(src, date, recs, {"collector": "pytest-fixture"})


def run_day(date: str):
    from database import load_data
    from spark_jobs import clean_data, detect_price_changes, match_products, normalize_products

    clean_data.run(date)
    normalize_products.run(date)
    match_products.run(date)
    detect_price_changes.run(date)
    load_data.run(date)
    from ai_assistant import daily_digest

    return daily_digest.run(date)


@pytest.fixture
def warehouse(lake, records):
    """Two days of fixture data pushed through the whole pipeline."""
    write_day(records["day1"], "2026-12-01")
    run_day("2026-12-01")
    write_day(records["day2"], "2026-12-02")
    digest = run_day("2026-12-02")
    return {"db": lake / "warehouse.db", "digest": digest}
