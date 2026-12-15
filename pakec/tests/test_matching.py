import csv
from pathlib import Path

import pytest

import config
from processing.core import clean_and_normalize, confidence_level, match_products, match_score

LABELS = Path(__file__).parent / "fixtures" / "match_labels.csv"


def rec(title, src="daraz", pid=None, price=1000):
    r, why = clean_and_normalize({"source_name": src, "product_id": pid or title, "product_name": title, "brand": None,
                                  "category": "Mobile Phones", "current_price": price, "availability": True})
    assert r, why
    return r


def is_match(a, b):
    s, _ = match_score(rec(a), rec(b, "telex"))
    return confidence_level(s, config.MATCH_HIGH, config.MATCH_MEDIUM, config.MATCH_LOW) in ("high", "medium")


def test_prompt_example_matches():
    s, ev = match_score(rec("Samsung Galaxy A15 128GB"), rec("Galaxy A15 - Samsung 128GB", "telex"))
    assert s >= config.MATCH_HIGH and ev["model_codes"] == ["a15"]


@pytest.mark.parametrize("a,b,blocker", [
    ("Apple iPhone 15 Pro 256GB", "Apple iPhone 15 256GB", "variant"),
    ("Samsung Galaxy A15 8GB 256GB", "Samsung Galaxy A15 8GB 128GB", "storage_gb"),
    ("Samsung Galaxy A15 128GB", "Samsung Galaxy A15 5G 128GB", "variant"),
    ("Samsung Galaxy A15 128GB", "Infinix Hot 40i 128GB", "brand"),
    ("Silicone Case for iPhone 15", "Apple iPhone 15 128GB", "accessory"),
    ("Used Samsung Galaxy A15 128GB", "Samsung Galaxy A15 128GB", "condition"),
    ("Infinix Hot 40i 8GB/256GB", "Infinix Smart 8 8GB/256GB", "model_number"),
])
def test_hard_blockers(a, b, blocker):
    s, ev = match_score(rec(a), rec(b, "telex"))
    assert s == 0 and ev["blocker"] == blocker


def test_similar_names_alone_never_match():
    # same words, different model number
    assert not is_match("Samsung Galaxy S24 Ultra 12GB/256GB", "Samsung Galaxy S23 Ultra 12GB/256GB")


def test_match_products_picks_best_partner_per_daraz_listing():
    dz = [rec("Samsung Galaxy A15 128GB", "daraz", "d1"), rec("Samsung Galaxy A15 128GB PTA", "daraz", "d2")]
    tx = [rec("Galaxy A15 - Samsung 128GB", "telex", "t1", 41999), rec("Samsung Galaxy A15 256GB", "telex", "t2")]
    out = match_products(dz, tx)
    assert {(m["daraz_product_id"], m["telex_product_id"]) for m in out} == {("d1", "t1"), ("d2", "t1")}


def test_precision_recall_on_labelled_pairs():
    """Manually labelled pairs (tests/fixtures/match_labels.csv)."""
    tp = fp = fn = tn = 0
    errors = []
    with LABELS.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pred, truth = is_match(row["title_a"], row["title_b"]), row["is_same"] == "1"
            tp += pred and truth
            fp += pred and not truth
            fn += truth and not pred
            tn += not pred and not truth
            if pred != truth:
                errors.append((row["title_a"], row["title_b"], truth))
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    print(f"\nmatching precision={precision:.3f} recall={recall:.3f} tp={tp} fp={fp} fn={fn} tn={tn}")
    assert precision == 1.0, errors  # a wrong confirmed comparison is worse than a missed one
    assert recall >= 0.9, errors
