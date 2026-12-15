"""Telex (telex.pk) collector.

Access method: Telex is a Shopify storefront, which publishes a public
product feed at ``/collections/<handle>/products.json``. robots.txt allows
collection pages; cart, checkout, account and order paths are never
requested. Requests carry a clear User-Agent and are spaced >= 3 s apart;
Telex answers bursts with HTTP 429, which the session handles by waiting
(honouring Retry-After) rather than retrying aggressively.

If the bulk feed stays rate limited, ``TELEX_STRATEGY=sitemap`` switches to
the read-only path the store's own agent policy (/agents.md) describes:
product URLs from /sitemap.xml, then one ``/products/<handle>.json`` request
per product, capped by TELEX_MAX_PRODUCTS and filtered by keywords.

Each Shopify *variant* (e.g. 8GB/128GB vs 8GB/256GB) has its own price and
stock state, so one record is produced per variant.

Usage:
    python -m collectors.telex_collector --date 2026-12-07
"""
from __future__ import annotations

import argparse
import logging
import os
import re
from datetime import date as date_cls

import requests

import config
from collectors.common import (
    CollectionBlocked,
    PoliteSession,
    ProductRecord,
    setup_logging,
    utc_now_iso,
    write_raw_snapshot,
)

log = logging.getLogger("collectors.telex")
SOURCE = "telex"

RAW_PRODUCT_KEEP = ("id", "title", "handle", "vendor", "product_type", "tags", "published_at", "updated_at")
RAW_VARIANT_KEEP = ("id", "title", "sku", "price", "compare_at_price", "available", "option1", "option2", "option3")


def _brand_from_tags(tags) -> str | None:
    for tag in tags or []:
        low = str(tag).lower()
        for prefix in ("brand:", "brand_", "brand-"):
            if low.startswith(prefix):
                return str(tag)[len(prefix):].strip()
    return None


def parse_product(product: dict, collection: str, ts: str) -> list[ProductRecord]:
    out = []
    variants = product.get("variants") or []
    for v in variants:
        vt = (v.get("title") or "").strip()
        name = product.get("title") or ""
        if vt and vt.lower() != "default title":
            name = f"{name} - {vt}"
        disc = None
        try:
            p, c = float(v.get("price") or 0), float(v.get("compare_at_price") or 0)
            if c > p > 0:
                disc = round((c - p) / c * 100, 2)
        except (TypeError, ValueError):
            pass
        out.append(
            ProductRecord(
                source_name=SOURCE,
                product_id=f"{product.get('id')}-{v.get('id')}",
                product_name=name or None,
                brand=_brand_from_tags(product.get("tags")),
                category=config.CATEGORY_MAP.get(collection, collection),
                seller_name=product.get("vendor"),
                current_price=v.get("price"),
                original_price=v.get("compare_at_price"),
                discount_percentage=disc,
                availability=v.get("available"),
                product_url=f"{config.TELEX_BASE_URL}/products/{product.get('handle')}?variant={v.get('id')}",
                product_sku=v.get("sku") or None,
                scrape_timestamp=ts,
                source_category=collection,
                raw={
                    "product": {k: product.get(k) for k in RAW_PRODUCT_KEEP},
                    "variant": {k: v.get(k) for k in RAW_VARIANT_KEEP},
                },
            )
        )
    return out


def collect(collections=None, max_pages=None, session: PoliteSession | None = None) -> tuple[list[ProductRecord], dict]:
    collections = collections or config.TELEX_COLLECTIONS
    max_pages = max_pages or config.TELEX_MAX_PAGES
    http = session or PoliteSession(config.TELEX_BASE_URL)
    records: list[ProductRecord] = []
    stats = {"pages": 0, "categories": {}, "errors": []}
    for coll in collections:
        url = f"{config.TELEX_BASE_URL}/collections/{coll}/products.json"
        got = 0
        for page in range(1, max_pages + 1):
            try:
                data = http.get_json(url, params={"limit": config.TELEX_PAGE_SIZE, "page": page})
            except CollectionBlocked as exc:
                log.error("Stopping Telex collection: %s", exc)
                stats["errors"].append(str(exc))
                return records, stats | {"blocked": True}
            except RuntimeError as exc:
                log.error("Collection %s page %d failed: %s", coll, page, exc)
                stats["errors"].append(str(exc))
                break
            products = (data or {}).get("products") or []
            if not products:
                break
            ts = utc_now_iso()
            for prod in products:
                recs = parse_product(prod, coll, ts)
                records.extend(recs)
                got += len(recs)
            stats["pages"] += 1
            if len(products) < config.TELEX_PAGE_SIZE:
                break
        stats["categories"][coll] = got
        log.info("Telex %s: %d variants", coll, got)
    stats["requests"] = http.request_count
    return records, stats


def category_from_product(product: dict) -> str:
    text = f"{product.get('product_type') or ''} {' '.join(product.get('tags') or [])} {product.get('title') or ''}".lower()
    if re.search(r"smart ?watch|watch", text):
        return "smart-watches"
    if re.search(r"tablet|ipad|tab", text):
        return "tablets"
    if re.search(r"laptop|notebook|macbook", text):
        return "laptops"
    if re.search(r"mobile|phone|iphone|smartphone", text):
        return "mobile-phones"
    return (product.get("product_type") or "other").lower().replace(" ", "-")


def collect_via_sitemap(session: PoliteSession | None = None) -> tuple[list[ProductRecord], dict]:
    """Read-only fallback: sitemap product URLs -> /products/<handle>.json."""
    http = session or PoliteSession(config.TELEX_BASE_URL)
    keywords = [k.strip().lower() for k in os.environ.get(
        "TELEX_SITEMAP_KEYWORDS", "samsung,iphone,infinix,tecno,redmi,xiaomi,vivo,oppo,realme,itel,honor,pixel,galaxy,laptop,tab,watch"
    ).split(",") if k.strip()]
    limit = int(os.environ.get("TELEX_MAX_PRODUCTS", "400"))
    stats = {"pages": 0, "categories": {}, "errors": [], "strategy": "sitemap"}
    loc_re = re.compile(r"<loc>([^<]+)</loc>")

    def get_text(url: str) -> str:
        if not http.allowed(url):
            raise CollectionBlocked(f"robots.txt disallows {url}")
        http._wait()
        r = http.session.get(url, timeout=config.REQUEST_TIMEOUT)
        http.request_count += 1
        if r.status_code == 429:
            raise RuntimeError("HTTP 429 on sitemap")
        r.raise_for_status()
        return r.text

    handles: list[str] = []
    try:
        index = get_text(f"{config.TELEX_BASE_URL}/sitemap.xml")
        for sm in [u.replace("&amp;", "&") for u in loc_re.findall(index) if "sitemap_products" in u]:
            for url in loc_re.findall(get_text(sm)):
                m = re.search(r"/products/([a-z0-9-]+)$", url)
                if m and any(k in m.group(1) for k in keywords):
                    handles.append(m.group(1))
            if len(handles) >= limit:
                break
    except (RuntimeError, requests.RequestException, CollectionBlocked) as exc:
        stats["errors"].append(f"sitemap: {exc}")
        log.error("Telex sitemap failed: %s", exc)
    records: list[ProductRecord] = []
    for handle in handles[:limit]:
        try:
            data = http.get_json(f"{config.TELEX_BASE_URL}/products/{handle}.json")
        except CollectionBlocked as exc:
            stats["errors"].append(str(exc))
            return records, stats | {"blocked": True}
        except RuntimeError as exc:
            stats["errors"].append(str(exc))
            continue
        prod = (data or {}).get("product")
        if not prod:
            continue
        cat = category_from_product(prod)
        recs = parse_product(prod, cat, utc_now_iso())
        records.extend(recs)
        stats["pages"] += 1
        stats["categories"][cat] = stats["categories"].get(cat, 0) + len(recs)
    stats["requests"] = http.request_count
    return records, stats


def run(run_date: str | None = None) -> dict:
    run_date = run_date or date_cls.today().isoformat()
    started = utc_now_iso()
    strategy = os.environ.get("TELEX_STRATEGY", "feed").lower()
    if strategy == "ucp":
        from collectors import telex_ucp

        records, stats = telex_ucp.collect()
    elif strategy == "sitemap":
        records, stats = collect_via_sitemap()
    else:
        records, stats = collect()
    if not records:
        raise RuntimeError(f"Telex collector produced no records: {stats.get('errors')}")
    path = write_raw_snapshot(SOURCE, run_date, records, {"started_at": started, "collector": "telex_collector", **stats})
    return {"source": SOURCE, "date": run_date, "records": len(records), "file": str(path), **stats}


def load_sample(run_date: str | None = None) -> dict:
    """Write the hand-made, clearly labelled development sample into the raw lake.

    The manifest carries ``"sample": true``; the pipeline records this as a data
    quality warning and the dashboard shows a SAMPLE DATA banner. Never use it
    for evaluation.
    """
    import json

    run_date = run_date or date_cls.today().isoformat()
    doc = json.loads((config.PROJECT_ROOT / "data" / "sample" / "telex_sample_products.json").read_text(encoding="utf-8"))
    records = doc["records"]
    path = write_raw_snapshot(SOURCE, run_date, records, {"collector": "telex_sample", "sample": True, "note": doc["_README"]})
    log.warning("Loaded %d SAMPLE Telex records (not collected from telex.pk)", len(records))
    return {"source": SOURCE, "date": run_date, "records": len(records), "file": str(path), "sample": True}


if __name__ == "__main__":
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--sample", action="store_true", help="load the labelled development sample instead of collecting")
    a = ap.parse_args()
    print(load_sample(a.date) if a.sample else run(a.date))
