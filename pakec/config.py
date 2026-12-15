"""Central configuration for the platform.

All paths are derived from PROJECT_ROOT so the same code runs on Windows,
Linux and inside the Airflow Docker container (where the project is mounted
at /opt/project). Values can be overridden with environment variables or a
.env file in the project root.
"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", Path(__file__).resolve().parent))

try:  # optional dependency
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:  # pragma: no cover
    pass

DATA_DIR = Path(os.environ.get("DATA_DIR", PROJECT_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REJECTED_DIR = DATA_DIR / "rejected"
LOG_DIR = DATA_DIR / "logs"
QUALITY_DIR = DATA_DIR / "quality"

WAREHOUSE_PATH = Path(os.environ.get("WAREHOUSE_PATH", PROJECT_ROOT / "database" / "warehouse.db"))
SCHEMA_PATH = PROJECT_ROOT / "database" / "schema.sql"

# ---------------------------------------------------------------- collection
USER_AGENT = os.environ.get(
    "COLLECTOR_USER_AGENT",
    "PakEcomPriceResearch/1.0 (academic data-engineering project; non-commercial)",
)
MIN_REQUEST_DELAY = max(3.0, float(os.environ.get("MIN_REQUEST_DELAY", "3")))  # never below 3 s
REQUEST_TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT", "30"))
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "4"))

# Daraz: category listing pages (allowed by robots.txt; /catalog/ search is not used).
DARAZ_BASE_URL = "https://www.daraz.pk"
DARAZ_CATEGORIES = [
    c.strip() for c in os.environ.get(
        "DARAZ_CATEGORIES",
        "smartphones,smartphones/samsung,smartphones/apple,smartphones/infinix,smartphones/tecno,"
        "smartphones/xiaomi,smartphones/vivo,smartphones/oppo,smartphones/realme,laptops,tablets,smart-watches",
    ).split(",") if c.strip()
]
DARAZ_MAX_PAGES = int(os.environ.get("DARAZ_MAX_PAGES", "3"))  # 40 items/page

# Telex: Shopify public product feed (/collections/<handle>/products.json).
TELEX_BASE_URL = "https://www.telex.pk"
TELEX_COLLECTIONS = [
    c.strip()
    for c in os.environ.get(
        "TELEX_COLLECTIONS", "android-phones,apple-iphones,5g-mobiles,laptops,tablets,smart-watches"
    ).split(",")
    if c.strip()
]
TELEX_MAX_PAGES = int(os.environ.get("TELEX_MAX_PAGES", "4"))  # 250 products/page max
TELEX_PAGE_SIZE = int(os.environ.get("TELEX_PAGE_SIZE", "250"))

# Map source category identifiers onto one shared category vocabulary.
CATEGORY_MAP = {
    "smartphones": "Mobile Phones",
    "android-phones": "Mobile Phones",
    "apple-iphones": "Mobile Phones",
    "5g-mobiles": "Mobile Phones",
    "mobile-phones": "Mobile Phones",
    "laptops": "Laptops",
    "tablets": "Tablets",
    "android-tablets": "Tablets",
    "smart-watches": "Smart Watches",
    "smartwatches": "Smart Watches",
}

# ---------------------------------------------------------------- matching
MATCH_HIGH = float(os.environ.get("MATCH_HIGH", "0.85"))
MATCH_MEDIUM = float(os.environ.get("MATCH_MEDIUM", "0.70"))
MATCH_LOW = float(os.environ.get("MATCH_LOW", "0.55"))

# ---------------------------------------------------------------- AI
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")

DASHBOARD_PORT = int(os.environ.get("DASHBOARD_PORT", "3000"))


def raw_partition(source: str, date: str) -> Path:
    return RAW_DIR / f"source={source}" / f"date={date}"


def processed_partition(dataset: str, date: str) -> Path:
    return PROCESSED_DIR / dataset / f"date={date}"
