"""Shared collector utilities: polite HTTP session, robots.txt checks,
standard record schema and raw data-lake writer.

Rules every collector follows:
* identifies itself with a clear User-Agent (config.USER_AGENT);
* waits at least config.MIN_REQUEST_DELAY (>= 3 s) between requests;
* checks robots.txt before every URL and never requests disallowed paths;
* never touches cart / checkout / account / order pages;
* backs off on HTTP 429 / 5xx, honouring Retry-After;
* never bypasses authentication or anti-bot mechanisms - a 403 or a
  challenge page stops the run instead of being worked around.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

import config

try:  # use the OS certificate store (fixes missing intermediates on some Windows setups)
    import truststore

    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    pass

log = logging.getLogger("collectors")

FORBIDDEN_PATH_PARTS = ("/cart", "/checkout", "/customer", "/account", "/orders", "/admin", "/buy/")

STANDARD_FIELDS = [
    "source_name",
    "product_id",
    "product_name",
    "brand",
    "category",
    "seller_name",
    "current_price",
    "original_price",
    "discount_percentage",
    "availability",
    "product_url",
    "product_sku",
    "scrape_timestamp",
]


class CollectionBlocked(RuntimeError):
    """Raised when a source refuses access (403, robots disallow, challenge page)."""


@dataclass
class ProductRecord:
    """One product offer exactly as observed at collection time.

    Values are kept close to the source representation (prices may still be
    strings); cleaning happens later in Spark. ``raw`` holds the untouched
    source item so nothing is lost.
    """

    source_name: str
    product_id: str
    product_name: str | None
    brand: str | None
    category: str | None
    seller_name: str | None
    current_price: Any
    original_price: Any
    discount_percentage: Any
    availability: Any
    product_url: str | None
    product_sku: str | None
    scrape_timestamp: str
    source_category: str | None = None
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class PoliteSession:
    """requests.Session wrapper enforcing delay, robots.txt and retries."""

    def __init__(self, base_url: str, min_delay: float | None = None, session: requests.Session | None = None):
        self.base_url = base_url.rstrip("/")
        self.min_delay = max(3.0, min_delay if min_delay is not None else config.MIN_REQUEST_DELAY)
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": config.USER_AGENT, "Accept": "application/json, text/html;q=0.8"})
        self._last_request = 0.0
        self._robots: RobotFileParser | None = None
        self.request_count = 0
        self.error_count = 0

    # -------------------------------------------------------------- robots
    def _load_robots(self) -> RobotFileParser:
        if self._robots is None:
            rp = RobotFileParser()
            url = f"{self.base_url}/robots.txt"
            try:
                self._wait()
                resp = self.session.get(url, timeout=config.REQUEST_TIMEOUT)
                self.request_count += 1
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except requests.RequestException as exc:  # fail closed: no robots.txt, no collection
                raise CollectionBlocked(f"Could not read {url}: {exc}") from exc
            self._robots = rp
        return self._robots

    def allowed(self, url: str) -> bool:
        path = urlparse(url).path.lower()
        if any(part in path for part in FORBIDDEN_PATH_PARTS):
            return False
        return self._load_robots().can_fetch(config.USER_AGENT, url)

    # -------------------------------------------------------------- requests
    def _wait(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_delay:
            time.sleep(self.min_delay - elapsed)
        self._last_request = time.monotonic()

    def get_json(self, url: str, params: dict | None = None) -> Any:
        return self._request_json("GET", url, params=params)

    def post_json(self, url: str, payload: dict) -> Any:
        """POST a JSON body (used for the official UCP/MCP endpoint) with the same politeness rules."""
        return self._request_json("POST", url, payload=payload)

    def _request_json(self, method: str, url: str, params: dict | None = None, payload: dict | None = None) -> Any:
        if not self.allowed(url):
            raise CollectionBlocked(f"robots.txt / policy disallows {url}")
        backoff = self.min_delay
        last_exc: Exception | None = None
        for attempt in range(1, config.MAX_RETRIES + 1):
            self._wait()
            try:
                if method == "POST":
                    resp = self.session.post(url, json=payload, timeout=config.REQUEST_TIMEOUT,
                                             headers={"Content-Type": "application/json", "Accept": "application/json"})
                else:
                    resp = self.session.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
                self.request_count += 1
            except requests.RequestException as exc:
                self.error_count += 1
                last_exc = exc
                log.warning("Request error %s (attempt %d): %s", url, attempt, exc)
                time.sleep(backoff)
                backoff *= 2
                continue
            if resp.status_code == 200:
                ctype = resp.headers.get("Content-Type", "")
                if "json" not in ctype:
                    # A non-JSON answer to a JSON endpoint is usually a challenge page. Do not work around it.
                    raise CollectionBlocked(f"Non-JSON response from {url} (Content-Type {ctype!r})")
                return resp.json()
            if resp.status_code in (401, 403):
                raise CollectionBlocked(f"HTTP {resp.status_code} from {url}; access refused")
            if resp.status_code == 404:
                return None
            if resp.status_code == 429 or resp.status_code >= 500:
                self.error_count += 1
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                wait = min(max(wait, self.min_delay), 300)
                log.warning("HTTP %s from %s; waiting %.0fs (attempt %d)", resp.status_code, url, wait, attempt)
                time.sleep(wait)
                backoff *= 2
                continue
            self.error_count += 1
            last_exc = RuntimeError(f"HTTP {resp.status_code} from {url}")
            break
        raise RuntimeError(f"Giving up on {url}: {last_exc or 'too many retries'}")


# ------------------------------------------------------------------ data lake
def write_raw_snapshot(
    source: str,
    date: str,
    records: Iterable[ProductRecord],
    run_meta: dict,
    raw_dir: Path | None = None,
) -> Path:
    """Write one immutable dated snapshot: products.json + _manifest.json.

    If a snapshot for (source, date) already exists it is NOT overwritten;
    the new one is written as products_<HHMMSS>.json so raw history is never
    lost. The manifest always points at the latest file for that day.
    """
    base = (raw_dir or config.RAW_DIR) / f"source={source}" / f"date={date}"
    base.mkdir(parents=True, exist_ok=True)
    records = [r.to_dict() if isinstance(r, ProductRecord) else r for r in records]
    target = base / "products.json"
    if target.exists():
        target = base / f"products_{datetime.now().strftime('%H%M%S')}.json"
    payload = json.dumps(records, ensure_ascii=False, indent=1)
    target.write_text(payload, encoding="utf-8")
    manifest = {
        **run_meta,
        "source": source,
        "date": date,
        "file": target.name,
        "record_count": len(records),
        "sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
        "written_at": utc_now_iso(),
    }
    (base / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log.info("Wrote %d %s records to %s", len(records), source, target)
    return target


def latest_raw_file(source: str, date: str, raw_dir: Path | None = None) -> Path | None:
    base = (raw_dir or config.RAW_DIR) / f"source={source}" / f"date={date}"
    manifest = base / "_manifest.json"
    if manifest.exists():
        name = json.loads(manifest.read_text(encoding="utf-8"))["file"]
        if (base / name).exists():
            return base / name
    files = sorted(base.glob("products*.json"))
    return files[-1] if files else None


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
