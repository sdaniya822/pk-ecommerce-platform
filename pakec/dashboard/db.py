"""Read-only access to warehouse.db for the dashboard (SQLite mode=ro)."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

import config


def db_path() -> Path:
    return Path(config.WAREHOUSE_PATH)


def available() -> bool:
    return db_path().exists()


def query(sql: str, params: tuple | list = ()) -> pd.DataFrame:
    if not available():
        return pd.DataFrame()
    with closing(sqlite3.connect(f"file:{db_path().as_posix()}?mode=ro", uri=True)) as conn:
        return pd.read_sql_query(sql, conn, params=list(params))


def scalar(sql: str, params: tuple | list = (), default=None):
    df = query(sql, params)
    if df.empty or df.iloc[0, 0] is None:
        return default
    return df.iloc[0, 0]


def latest_date_id() -> int | None:
    v = scalar("SELECT MAX(date_id) FROM fact_price")
    return int(v) if v is not None else None


def sample_sources(date_id: int | None = None) -> list[str]:
    did = date_id or latest_date_id()
    if did is None:
        return []
    df = query("SELECT source_name FROM data_quality_logs WHERE date_id=? AND check_name='sample_data'", (did,))
    return df["source_name"].tolist()
