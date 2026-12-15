"""Daraz Pakistan collector.

Access method: Daraz category listing pages requested with ``?ajax=true``,
which return the same product JSON the public category page renders.
These category paths are allowed by daraz.pk/robots.txt (the disallowed
``/catalog/`` search path is never used), requests are rate limited to one
every >= 3 s, and the run stops on any 403 / challenge response.

Use this within the scope of the permission Daraz granted for the project:
adjust DARAZ_CATEGORIES / DARAZ_MAX_PAGES in .env to the agreed products and
request limits.

Usage:
    python -m collectors.daraz_collector --date 2026-12-07
"""
from __future__ import annotations

import argparse
import logging
import math
from datetime import date as date_cls

import config
from collectors.common import (
    CollectionBlocked,
    PoliteSession,
    ProductRecord,
    setup_logging,
    utc_now_iso,
    write_raw_snapshot,
)

log = logging.getLogger("collectors.daraz")
SOURCE = "daraz"

# Keep only the item fields that matter; drops image galleries / tracking blobs.
RAW_KEEP = (
    "itemId", "skuId", "name", "brandName", "brandId", "sellerName", "sellerId", "price", "priceShow",
    "originalPrice", "originalPriceShow", "discount", "inStock", "itemUrl", "categories", "location",
    "ratingScore", "review", "sku", "cheapest_sku",
)


def parse_item(item: dict, category: str, ts: str) -> ProductRecord:
    url = item.get("itemUrl") or item.get("productUrl")
    if url and url.startswith("//"):
        url = "https:" + url
    item_id = str(item.get("itemId") or item.get("nid") or "")
    sku_id = str(item.get("skuId") or item.get("sku") or "")
    return ProductRecord(
        source_name=SOURCE,
        product_id=f"{item_id}-{sku_id}" if sku_id else item_id,
        product_name=item.get("name"),
        brand=item.get("brandName"),
        category=config.CATEGORY_MAP.get(category.split("/")[0], category.split("/")[0]),
        seller_name=item.get("sellerName"),
        current_price=item.get("price"),
        original_price=item.get("originalPrice"),
        discount_percentage=item.get("discount"),
        availability=item.get("inStock"),
        product_url=url.split("?")[0] if url else None,
        product_sku=sku_id or None,
        scrape_timestamp=ts,
        source_category=category,
        raw={k: item[k] for k in RAW_KEEP if k in item},
    )


def collect(categories=None, max_pages=None, session: PoliteSession | None = None) -> tuple[list[ProductRecord], dict]:
    categories = categories or config.DARAZ_CATEGORIES
    max_pages = max_pages or config.DARAZ_MAX_PAGES
    http = session or PoliteSession(config.DARAZ_BASE_URL)
    records: list[ProductRecord] = []
    stats = {"pages": 0, "categories": {}, "errors": []}
    for category in categories:
        url = f"{config.DARAZ_BASE_URL}/{category}/"
        got = 0
        for page in range(1, max_pages + 1):
            try:
                data = http.get_json(url, params={"ajax": "true", "page": page})
            except CollectionBlocked as exc:
                log.error("Stopping Daraz collection: %s", exc)
                stats["errors"].append(str(exc))
                return records, stats | {"blocked": True}
            except RuntimeError as exc:
                log.error("Category %s page %d failed: %s", category, page, exc)
                stats["errors"].append(str(exc))
                break
            if not data:
                break
            items = (data.get("mods") or {}).get("listItems") or []
            if not items:
                break
            ts = utc_now_iso()
            records.extend(parse_item(it, category, ts) for it in items)
            got += len(items)
            stats["pages"] += 1
            main = data.get("mainInfo") or {}
            total, size = int(main.get("totalResults") or 0), int(main.get("pageSize") or 40)
            if total and page >= math.ceil(total / size):
                break
        stats["categories"][category] = got
        log.info("Daraz %s: %d items", category, got)
    stats["requests"] = http.request_count
    return records, stats


def run(run_date: str | None = None) -> dict:
    run_date = run_date or date_cls.today().isoformat()
    started = utc_now_iso()
    records, stats = collect()
    if not records:
        raise RuntimeError(f"Daraz collector produced no records: {stats.get('errors')}")
    path = write_raw_snapshot(SOURCE, run_date, records, {"started_at": started, "collector": "daraz_collector", **stats})
    return {"source": SOURCE, "date": run_date, "records": len(records), "file": str(path), **stats}


if __name__ == "__main__":
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    print(run(ap.parse_args().date))
