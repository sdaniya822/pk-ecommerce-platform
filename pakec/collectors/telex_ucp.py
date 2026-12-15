"""Telex collection through the store's official UCP catalog API (read-only).

Telex publishes a Universal Commerce Protocol profile at /.well-known/ucp
with an MCP endpoint whose ``search_catalog`` tool returns products,
variants, prices (ISO-4217 minor units) and stock. The store requires every
call to name a hosted *agent profile* (``meta["ucp-agent"].profile``); see
docs/ucp_profile_hosting.md for how to host ours (ucp/agent_profile.json).

Only catalog *search* is used - never carts, checkout or orders.

Configuration (.env):
  TELEX_STRATEGY=ucp
  TELEX_UCP_PROFILE_URL=https://<your-host>/agent_profile.json
  TELEX_UCP_QUERIES=samsung phone,iphone,infinix,...   (search phrases)
  TELEX_UCP_PAGE_SIZE=50     TELEX_UCP_MAX_PAGES=10

Checks:
  python -m collectors.telex_ucp --check-profile     # validates hosting rules of your profile URL
  python -m collectors.telex_ucp --probe "samsung galaxy a17"   # one search call, prints a summary
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from typing import Any

import requests

import config
from collectors.common import CollectionBlocked, PoliteSession, ProductRecord, setup_logging, utc_now_iso

log = logging.getLogger("collectors.telex_ucp")
SOURCE = "telex"
MCP_PATH = "/api/ucp/mcp"
TARGET_CATEGORIES = {"mobile-phones", "laptops", "tablets", "smart-watches"}
ZERO_DECIMAL = {"JPY", "KRW", "VND", "CLP", "ISK", "UGX", "XAF", "XOF"}
DEFAULT_QUERIES = (
    "samsung galaxy,iphone,infinix,tecno,xiaomi redmi,vivo,oppo,realme,honor,itel,google pixel,"
    "laptop,tablet,ipad,smart watch"
)


class UcpError(RuntimeError):
    pass


def profile_url() -> str | None:
    return (os.environ.get("TELEX_UCP_PROFILE_URL") or "").strip() or None


def money(m: dict | None) -> float | None:
    """{'amount': 4199900, 'currency': 'PKR'} -> 41999.0 (minor -> major units)."""
    if not m or m.get("amount") is None:
        return None
    cur = (m.get("currency") or "PKR").upper()
    if cur != "PKR":
        return None  # cleaning will reject non-PKR rows; never convert currencies silently
    return float(m["amount"]) if cur in ZERO_DECIMAL else round(float(m["amount"]) / 100, 2)


def _tool_payload(result: dict) -> dict:
    """MCP tools/call result -> the tool's JSON object."""
    if result.get("structuredContent"):
        return result["structuredContent"]
    for block in result.get("content") or []:
        if block.get("type") == "text":
            try:
                return json.loads(block["text"])
            except (json.JSONDecodeError, KeyError):
                continue
    raise UcpError(f"Unrecognised tool result: {str(result)[:300]}")


def call_tool(http: PoliteSession, name: str, arguments: dict, rid: int = 1) -> dict:
    payload = {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    data = http.post_json(f"{config.TELEX_BASE_URL}{MCP_PATH}", payload)
    if data is None:
        raise UcpError("Empty response from UCP endpoint")
    if "error" in data:
        err = data["error"]
        code = (err.get("data") or {}).get("code") or err.get("code")
        msg = f"UCP error {code}: {err.get('message')} {(err.get('data') or {}).get('content', '')}".strip()
        if code in ("invalid_profile_url", "profile_unreachable", "profile_malformed", "version_unsupported", -32001):
            raise CollectionBlocked(msg)  # identity problem: stop, do not retry around it
        raise UcpError(msg)
    result = data.get("result") or {}
    if result.get("isError"):
        raise UcpError(f"Tool error: {str(result.get('content'))[:300]}")
    return _tool_payload(result)


def search(http: PoliteSession, query: str, cursor: str | None = None, limit: int = 50, profile: str | None = None) -> dict:
    catalog: dict[str, Any] = {
        "query": query,
        "context": {"address_country": "PK", "currency": "PKR", "language": "en"},
        "filters": {"available": False},  # include out-of-stock items so availability changes are visible
        "pagination": {"limit": limit},
    }
    if cursor:
        catalog["pagination"]["cursor"] = cursor
    return call_tool(http, "search_catalog", {"meta": {"ucp-agent": {"profile": profile or profile_url()}}, "catalog": catalog})


def parse_product(p: dict, ts: str) -> list[ProductRecord]:
    from collectors.telex_collector import category_from_product

    cat_text = " ".join(c.get("value", "") for c in p.get("categories") or [])
    category = category_from_product({"product_type": cat_text, "tags": p.get("tags") or [], "title": p.get("title")})
    url = p.get("url") or (f"{config.TELEX_BASE_URL}/products/{p['handle']}" if p.get("handle") else None)
    out = []
    for v in p.get("variants") or []:
        vt = (v.get("title") or "").strip()
        name = p.get("title") or ""
        if vt and vt.lower() != "default title" and vt.lower() not in name.lower():
            name = f"{name} - {vt}"
        price, list_price = money(v.get("price")), money(v.get("list_price"))
        disc = round((list_price - price) / list_price * 100, 2) if price and list_price and list_price > price else None
        pid = str(p.get("id", "")).rsplit("/", 1)[-1]
        vid = str(v.get("id", "")).rsplit("/", 1)[-1]
        out.append(ProductRecord(
            source_name=SOURCE,
            product_id=f"{pid}-{vid}",
            product_name=name or None,
            brand=None,  # inferred from the title during normalisation
            category=config.CATEGORY_MAP.get(category, category),
            seller_name="Telex",
            current_price=price,
            original_price=list_price,
            discount_percentage=disc,
            availability=(v.get("availability") or {}).get("available"),
            product_url=f"{url}?variant={vid}" if url and vid else url,
            product_sku=v.get("sku") or None,
            scrape_timestamp=ts,
            source_category=category,
            raw={"product": {k: p.get(k) for k in ("id", "title", "handle", "url", "categories", "tags")},
                 "variant": {k: v.get(k) for k in ("id", "title", "sku", "price", "list_price", "availability")}},
        ))
    return out


def collect(session: PoliteSession | None = None, queries: list[str] | None = None) -> tuple[list[ProductRecord], dict]:
    profile = profile_url()
    if not profile:
        raise CollectionBlocked("TELEX_UCP_PROFILE_URL is not set; host ucp/agent_profile.json first (docs/ucp_profile_hosting.md)")
    http = session or PoliteSession(config.TELEX_BASE_URL)
    queries = queries or [q.strip() for q in os.environ.get("TELEX_UCP_QUERIES", DEFAULT_QUERIES).split(",") if q.strip()]
    limit = int(os.environ.get("TELEX_UCP_PAGE_SIZE", "50"))
    max_pages = int(os.environ.get("TELEX_UCP_MAX_PAGES", "10"))
    only_target = os.environ.get("TELEX_UCP_ALL_CATEGORIES", "0") != "1"
    seen: dict[str, ProductRecord] = {}
    stats: dict = {"strategy": "ucp", "pages": 0, "queries": {}, "errors": [], "skipped_other_categories": 0}
    for q in queries:
        cursor, got = None, 0
        for _ in range(max_pages):
            try:
                resp = search(http, q, cursor, limit, profile)
            except CollectionBlocked as exc:
                stats["errors"].append(str(exc))
                log.error("Stopping Telex UCP collection: %s", exc)
                return list(seen.values()), stats | {"blocked": True}
            except (UcpError, RuntimeError) as exc:
                stats["errors"].append(f"{q}: {exc}")
                log.error("Query %r failed: %s", q, exc)
                break
            stats["pages"] += 1
            ts = utc_now_iso()
            for prod in resp.get("products") or []:
                for rec in parse_product(prod, ts):
                    if only_target and rec.source_category not in TARGET_CATEGORIES:
                        stats["skipped_other_categories"] += 1
                        continue
                    if rec.product_id not in seen:
                        seen[rec.product_id] = rec
                        got += 1
            page = resp.get("pagination") or {}
            cursor = page.get("cursor")
            if not page.get("has_next_page") or not cursor:
                break
        stats["queries"][q] = got
        log.info("Telex UCP %r: %d new variants", q, got)
    stats["requests"] = http.request_count
    stats["categories"] = {}
    for r in seen.values():
        stats["categories"][r.source_category] = stats["categories"].get(r.source_category, 0) + 1
    return list(seen.values()), stats


# ------------------------------------------------------------------ checks
def check_profile(url: str | None = None) -> list[str]:
    """Check the hosted profile against the UCP hosting rules. Returns a list of problems (empty = OK)."""
    url = url or profile_url()
    if not url:
        return ["TELEX_UCP_PROFILE_URL is not set"]
    problems = []
    if not url.startswith("https://"):
        problems.append("profile URL must use HTTPS")
    try:
        r = requests.get(url, timeout=20, allow_redirects=False, headers={"User-Agent": config.USER_AGENT})
    except requests.RequestException as exc:
        return problems + [f"cannot fetch profile: {exc}"]
    if 300 <= r.status_code < 400:
        problems.append(f"profile URL redirects ({r.status_code} -> {r.headers.get('Location')}); UCP forbids redirects")
    elif r.status_code != 200:
        problems.append(f"HTTP {r.status_code}")
    cc = (r.headers.get("Cache-Control") or "").lower()
    if "public" not in cc:
        problems.append(f"Cache-Control must include 'public' (got {cc!r})")
    if any(x in cc for x in ("private", "no-store", "no-cache")):
        problems.append(f"Cache-Control must not use private/no-store/no-cache (got {cc!r})")
    try:
        max_age = int(cc.split("max-age=")[1].split(",")[0]) if "max-age=" in cc else 0
    except ValueError:
        max_age = 0
    if max_age < 60:
        problems.append("Cache-Control max-age must be >= 60")
    if r.status_code == 200:
        try:
            doc = r.json()
            u = doc.get("ucp") or {}
            for key in ("version", "services", "payment_handlers"):
                if key not in u:
                    problems.append(f"ucp.{key} missing")
            if "dev.ucp.shopping.catalog.search" not in (u.get("capabilities") or {}):
                problems.append("capability dev.ucp.shopping.catalog.search missing")
        except ValueError:
            problems.append("profile is not valid JSON")
    return problems


if __name__ == "__main__":
    setup_logging()
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-profile", action="store_true")
    ap.add_argument("--probe", metavar="QUERY")
    a = ap.parse_args()
    if a.check_profile:
        issues = check_profile()
        print("Profile OK" if not issues else "Problems:\n- " + "\n- ".join(issues))
    if a.probe:
        resp = search(PoliteSession(config.TELEX_BASE_URL), a.probe, limit=5)
        recs = [r for p in resp.get("products") or [] for r in parse_product(p, utc_now_iso())]
        print(f"{len(resp.get('products') or [])} products, {len(recs)} variants, pagination={resp.get('pagination')}")
        for r in recs[:10]:
            print(f"  {r.product_name[:60]:60} Rs {r.current_price}  orig {r.original_price}  in_stock={r.availability}  [{r.source_category}]")
