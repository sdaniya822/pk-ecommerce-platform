import json

import pytest
import requests

import config
from collectors import common, daraz_collector, telex_collector
from collectors.common import CollectionBlocked, PoliteSession, write_raw_snapshot


class FakeResp:
    def __init__(self, status=200, payload=None, text="", ctype="application/json", headers=None):
        self.status_code = status
        self._payload = payload
        self.text = text
        self.headers = {"Content-Type": ctype, **(headers or {})}

    def json(self):
        return self._payload


class FakeSession(requests.Session):
    def __init__(self, responses, robots="User-agent: *\nDisallow: /catalog/\nDisallow: /cart/\n"):
        super().__init__()
        self.responses = list(responses)
        self.robots = robots
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return FakeResp(200, text=self.robots, ctype="text/plain")
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(common.time, "sleep", lambda s: slept.append(s))
    return slept


def test_min_delay_never_below_three_seconds():
    assert PoliteSession("https://x.test", min_delay=0.5).min_delay == 3.0
    assert config.MIN_REQUEST_DELAY >= 3


def test_robots_and_restricted_paths_are_blocked():
    s = PoliteSession("https://www.daraz.pk", session=FakeSession([]))
    assert s.allowed("https://www.daraz.pk/smartphones/")
    assert not s.allowed("https://www.daraz.pk/catalog/?q=phone")  # robots.txt
    assert not s.allowed("https://www.daraz.pk/checkout/")  # policy list
    assert not s.allowed("https://www.telex.pk/account/login")
    with pytest.raises(CollectionBlocked):
        s.get_json("https://www.daraz.pk/catalog/?q=a")


def test_403_and_challenge_pages_stop_collection():
    s = PoliteSession("https://www.daraz.pk", session=FakeSession([FakeResp(403)]))
    with pytest.raises(CollectionBlocked):
        s.get_json("https://www.daraz.pk/smartphones/")
    s = PoliteSession("https://www.daraz.pk", session=FakeSession([FakeResp(200, text="<html>captcha</html>", ctype="text/html")]))
    with pytest.raises(CollectionBlocked):
        s.get_json("https://www.daraz.pk/smartphones/")


def test_429_backs_off_then_succeeds(no_sleep):
    sess = FakeSession([FakeResp(429, headers={"Retry-After": "20"}), FakeResp(200, payload={"ok": 1})])
    s = PoliteSession("https://www.telex.pk", session=sess)
    assert s.get_json("https://www.telex.pk/collections/x/products.json") == {"ok": 1}
    assert 20 in no_sleep  # honoured Retry-After


def test_daraz_parse_item():
    item = {"itemId": "493605285", "skuId": "4000733119", "name": "Vivo Y85 4gb RAM 64gb", "brandName": "No Brand",
            "sellerName": "H_S STORE", "price": "13999", "originalPrice": "19999", "discount": "30% Off", "inStock": True,
            "itemUrl": "//www.daraz.pk/products/85-4-64-i493605285.html?spm=x", "thumbs": ["big blob"]}
    r = daraz_collector.parse_item(item, "smartphones/vivo", "2026-12-07T00:00:00+00:00")
    assert r.product_id == "493605285-4000733119"
    assert r.product_url == "https://www.daraz.pk/products/85-4-64-i493605285.html"
    assert r.category == "Mobile Phones"
    assert r.current_price == "13999" and r.original_price == "19999"
    assert "thumbs" not in r.raw


def test_daraz_collect_paginates_and_stops():
    page = lambda items, total: FakeResp(200, payload={"mods": {"listItems": items}, "mainInfo": {"totalResults": total, "pageSize": 2}})
    items = [{"itemId": str(i), "skuId": "s", "name": f"P{i}", "price": "100", "inStock": True} for i in range(3)]
    sess = FakeSession([page(items[:2], 3), page(items[2:], 3)])
    recs, stats = daraz_collector.collect(["smartphones"], 5, PoliteSession("https://www.daraz.pk", session=sess))
    assert len(recs) == 3 and stats["pages"] == 2


def test_telex_parse_product_one_record_per_variant():
    prod = {"id": 1, "title": "Galaxy A15", "handle": "galaxy-a15", "vendor": "Samsung", "tags": ["brand:Samsung"],
            "variants": [{"id": 11, "title": "128GB", "price": "41999.00", "compare_at_price": "44999.00", "available": True, "sku": "A15-128"},
                         {"id": 12, "title": "Default Title", "price": "0", "compare_at_price": None, "available": False}]}
    recs = telex_collector.parse_product(prod, "android-phones", "t")
    assert [r.product_id for r in recs] == ["1-11", "1-12"]
    assert recs[0].product_name == "Galaxy A15 - 128GB" and recs[1].product_name == "Galaxy A15"
    assert recs[0].brand == "Samsung" and recs[0].discount_percentage == 6.67
    assert recs[0].product_url.endswith("/products/galaxy-a15?variant=11")


def test_raw_snapshot_is_never_overwritten(lake):
    p1 = write_raw_snapshot("daraz", "2026-12-07", [{"a": 1}], {})
    p2 = write_raw_snapshot("daraz", "2026-12-07", [{"a": 2}], {})
    assert p1 != p2 and json.loads(p1.read_text())[0]["a"] == 1
    manifest = json.loads((p1.parent / "_manifest.json").read_text())
    assert manifest["file"] == p2.name and manifest["record_count"] == 1
    assert common.latest_raw_file("daraz", "2026-12-07") == p2
