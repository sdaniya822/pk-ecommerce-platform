import pytest

from processing.core import (
    clean_and_normalize,
    clean_record,
    clean_text,
    extract_specs,
    is_accessory,
    normalize_brand,
    normalize_title,
    parse_availability,
    parse_price,
)


def base(**kw):
    r = {"source_name": "daraz", "product_id": "1", "product_name": "Samsung Galaxy A15 128GB", "brand": "Samsung",
         "category": "Mobile Phones", "current_price": "39999", "original_price": "45000", "availability": True}
    r.update(kw)
    return r


@pytest.mark.parametrize("raw,expected", [
    ("Rs. 13,999", 13999.0), ("13999", 13999.0), ("41999.00", 41999.0), (13999, 13999.0), ("PKR 1,250.50", 1250.5),
    ("", None), (None, None), ("call for price", None),
])
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_non_pkr_currency_is_rejected():
    with pytest.raises(ValueError):
        parse_price("$199")
    assert clean_record(base(current_price="USD 199"))[1] == "incorrect_currency"


def test_clean_text_strips_html_scripts_and_spaces():
    assert clean_text("  <b>Galaxy</b>&nbsp;A15 <script>x()</script>  ") == "Galaxy A15"
    assert clean_text("   ") is None


@pytest.mark.parametrize("kw,reason", [
    ({"product_name": ""}, "missing_product_name"),
    ({"product_id": None}, "missing_source_identifier"),
    ({"current_price": "0"}, "invalid_price_non_positive"),
    ({"current_price": "-5"}, "invalid_price_non_positive"),
    ({"current_price": None}, "missing_price"),
    ({"availability": "maybe"}, "invalid_availability"),
])
def test_rejections_carry_reasons(kw, reason):
    rec, why = clean_record(base(**kw))
    assert rec is None and why == reason


def test_discount_calculation():
    rec, _ = clean_record(base())
    assert rec["discount_amount"] == 5001.0
    assert rec["discount_percentage"] == round(5001 / 45000 * 100, 2)
    assert rec["currency"] == "PKR"


def test_original_below_current_is_not_a_discount():
    rec, _ = clean_record(base(original_price="30000"))
    assert rec["original_price"] == rec["current_price"] and rec["discount_percentage"] == 0


def test_availability_values():
    assert parse_availability("In Stock") is True
    assert parse_availability("sold out") is False
    assert parse_availability(None) is None


def test_original_values_kept_next_to_normalized():
    rec, _ = clean_and_normalize(base(product_name="<i>Galaxy A15 - Samsung 128GB</i>", brand="No Brand"))
    assert rec["product_name"] == "Galaxy A15 - Samsung 128GB"
    assert rec["brand_original"] == "No Brand" and rec["brand"] == "Samsung"
    assert rec["product_name_normalized"] == "galaxy a15"
    assert rec["storage_gb"] == 128


@pytest.mark.parametrize("title,ram,storage", [
    ("Redmi Note 13 8/256 Official", 8, 256),
    ("Infinix Hot 40i (8GB+256GB)", 8, 256),
    ("Samsung Galaxy A15 5G 8GB RAM 256GB", 8, 256),
    ("Apple iPhone 15 Pro 1TB", None, 1024),
    ("Samsung Galaxy A15 128GB", None, 128),
])
def test_extract_specs(title, ram, storage):
    assert extract_specs(title) == {"ram_gb": ram, "storage_gb": storage}


def test_brand_normalization_and_inference():
    assert normalize_brand("SAMSUNG") == "Samsung"
    assert normalize_brand("No Brand", "Redmi Note 13") == "Xiaomi"
    assert normalize_brand(None, "Aquos R2 4GB/64GB") == "Sharp"
    assert normalize_brand("No Brand", "Generic smart watch T800") is None


def test_title_normalization_removes_noise():
    assert normalize_title("Samsung Galaxy A15 128GB Blue PTA Approved Official Warranty", "Samsung") == "galaxy a15"
    assert normalize_title("Galaxy A15 - Samsung 128GB", "Samsung") == "galaxy a15"


def test_accessory_detection():
    assert is_accessory("Silicone case for iPhone 15")
    assert is_accessory("Fast charger 25W for Samsung")
    assert not is_accessory("Vivo Y85 4gb RAM 64gb Memory Charger and packing box")
