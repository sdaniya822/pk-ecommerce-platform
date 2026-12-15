import json

import pytest
import requests

from collectors import common, telex_ucp
from collectors.common import CollectionBlocked, PoliteSession


class Resp:
    def __init__(self, payload=None, status=200, headers=None, ctype="application/json"):
        self.status_code = status
        self._p = payload
        self.headers = {"Content-Type": ctype, **(headers or {})}
        self.text = json.dumps(payload) if payload is not None else ""

    def json(self):
        return self._p


class FakeSession(requests.Session):
    def __init__(self, posts):
        super().__init__()
        self.posts = list(posts)
        self.bodies = []

    def get(self, url, **kw):  # robots.txt only
        return Resp(None, ctype="text/plain")

    def post(self, url, json=None, **kw):
        self.bodies.append(json)
        return self.posts.pop(0)


def mcp(payload, structured=True):
    result = {"structuredContent": payload} if structured else {"content": [{"type": "text", "text": json.dumps(payload)}]}
    return Resp({"jsonrpc": "2.0", "id": 1, "result": result})


def product(pid, title, variants, cats=("Mobile Phones",)):
    return {"id": f"gid://shopify/Product/{pid}", "title": title, "handle": title.lower().replace(" ", "-"),
            "url": f"https://www.telex.pk/products/{title.lower().replace(' ', '-')}",
            "categories": [{"value": c} for c in cats], "tags": [], "description": {}, "price_range": {}, "variants": variants}


def variant(vid, title, price, list_price=None, available=True):
    v = {"id": f"gid://shopify/ProductVariant/{vid}", "title": title, "description": {},
         "price": {"amount": price * 100, "currency": "PKR"}, "availability": {"available": available}}
    if list_price:
        v["list_price"] = {"amount": list_price * 100, "currency": "PKR"}
    return v


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setattr(common.time, "sleep", lambda s: None)
    monkeypatch.setenv("TELEX_UCP_PROFILE_URL", "https://example.pages.dev/agent_profile.json")


def test_money_minor_units_and_currency():
    assert telex_ucp.money({"amount": 4199900, "currency": "PKR"}) == 41999.0
    assert telex_ucp.money({"amount": 19900, "currency": "USD"}) is None  # never converted silently
    assert telex_ucp.money(None) is None


def test_parse_product_variants():
    p = product(1, "Samsung Galaxy A17", [variant(11, "8GB / 256GB", 84999, 89999), variant(12, "Default Title", 70999, available=False)])
    recs = telex_ucp.parse_product(p, "t")
    assert [r.product_id for r in recs] == ["1-11", "1-12"]
    assert recs[0].product_name == "Samsung Galaxy A17 - 8GB / 256GB" and recs[1].product_name == "Samsung Galaxy A17"
    assert recs[0].current_price == 84999.0 and recs[0].original_price == 89999.0 and recs[0].discount_percentage == 5.56
    assert recs[0].category == "Mobile Phones" and recs[1].availability is False
    assert recs[0].product_url.endswith("?variant=11")


def test_request_carries_profile_and_no_checkout_tools():
    sess = FakeSession([mcp({"ucp": {"version": "2026-08-25"}, "products": [], "pagination": {"has_next_page": False}})])
    telex_ucp.collect(PoliteSession("https://www.telex.pk", session=sess), ["iphone"])
    body = sess.bodies[0]
    assert body["params"]["name"] == "search_catalog"
    assert body["params"]["arguments"]["meta"]["ucp-agent"]["profile"] == "https://example.pages.dev/agent_profile.json"
    assert all(b["params"]["name"] in ("search_catalog", "lookup_catalog", "get_product") for b in sess.bodies)


def test_collect_paginates_dedupes_and_filters_categories():
    page1 = {"ucp": {}, "products": [product(1, "Apple iPhone 17", [variant(11, "256GB", 405000)]),
                                     product(2, "Samsung 55 inch TV", [variant(21, "Default Title", 150000)], cats=("Televisions",))],
             "pagination": {"has_next_page": True, "cursor": "c2"}}
    page2 = {"ucp": {}, "products": [product(1, "Apple iPhone 17", [variant(11, "256GB", 405000)]),
                                     product(3, "Apple iPhone 17 Pro", [variant(31, "256GB", 485000)])],
             "pagination": {"has_next_page": False}}
    sess = FakeSession([mcp(page1), mcp(page2, structured=False)])
    recs, stats = telex_ucp.collect(PoliteSession("https://www.telex.pk", session=sess), ["iphone"])
    assert sorted(r.product_id for r in recs) == ["1-11", "3-31"]
    assert stats["pages"] == 2 and stats["skipped_other_categories"] == 1
    assert sess.bodies[1]["params"]["arguments"]["catalog"]["pagination"]["cursor"] == "c2"


def test_profile_errors_stop_collection():
    err = Resp({"jsonrpc": "2.0", "id": 1, "error": {"code": -32001, "message": "UCP discovery failed",
                                                     "data": {"code": "invalid_profile_url", "content": "Missing profile uri"}}})
    sess = FakeSession([err])
    recs, stats = telex_ucp.collect(PoliteSession("https://www.telex.pk", session=sess), ["iphone", "samsung"])
    assert recs == [] and stats.get("blocked") and len(sess.bodies) == 1


def test_missing_profile_url_is_blocked(monkeypatch):
    monkeypatch.delenv("TELEX_UCP_PROFILE_URL")
    with pytest.raises(CollectionBlocked):
        telex_ucp.collect(PoliteSession("https://www.telex.pk", session=FakeSession([])))


def test_check_profile_rules(monkeypatch):
    good = {"ucp": {"version": "2026-08-25", "services": {}, "payment_handlers": {},
                    "capabilities": {"dev.ucp.shopping.catalog.search": [{}]}}}
    monkeypatch.setattr(telex_ucp.requests, "get", lambda *a, **k: Resp(good, headers={"Cache-Control": "public, max-age=3600"}))
    assert telex_ucp.check_profile("https://x.pages.dev/p.json") == []
    monkeypatch.setattr(telex_ucp.requests, "get", lambda *a, **k: Resp(good, headers={"Cache-Control": "max-age=600"}))
    assert any("public" in p for p in telex_ucp.check_profile("https://x.github.io/p.json"))
    monkeypatch.setattr(telex_ucp.requests, "get", lambda *a, **k: Resp(None, status=301, headers={"Location": "https://y"}))
    assert any("redirect" in p for p in telex_ucp.check_profile("https://x/p.json"))
    assert any("HTTPS" in p for p in telex_ucp.check_profile("http://x/p.json"))
