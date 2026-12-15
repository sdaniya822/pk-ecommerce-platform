import json
import sqlite3

import pytest

from database import load_data


def q(db, sql, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, params)]
    finally:
        c.close()


def test_star_schema_tables_exist(warehouse):
    names = {r["name"] for r in q(warehouse["db"], "SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("fact_price", "fact_price_change", "dim_product", "dim_source", "dim_seller", "dim_brand", "dim_category",
              "dim_date", "product_match", "daily_digest", "pipeline_logs", "data_quality_logs"):
        assert t in names


def test_cleaning_results_in_warehouse(warehouse):
    db = warehouse["db"]
    # day 1: 11 daraz raw -> 3 rejected (zero price, empty name, USD) -> 8 valid -> 1 duplicate -> 7
    n = q(db, "SELECT COUNT(*) n FROM fact_price f JOIN dim_source s USING(source_id) WHERE date_id=20261201 AND source_name='daraz'")[0]["n"]
    assert n == 7
    dq = {(r["source_name"], r["check_name"]): r["check_value"] for r in q(db, "SELECT * FROM data_quality_logs WHERE date_id=20261201")}
    assert dq[("daraz", "rejected_records")] == 3 and dq[("daraz", "duplicates_removed")] == 1
    # HTML removed
    assert q(db, "SELECT COUNT(*) n FROM dim_product WHERE product_name LIKE '%<b>%'")[0]["n"] == 0


def test_price_changes(warehouse):
    rows = {r["source_product_id"]: r for r in q(warehouse["db"], """
        SELECT p.source_product_id, pc.* FROM fact_price_change pc JOIN dim_product p USING(product_id) WHERE pc.date_id=20261202""")}
    assert rows["D1"]["direction"] == "decrease" and rows["D1"]["price_difference"] == -2000
    assert rows["D1"]["change_percentage"] == round(-2000 / 39999 * 100, 2)
    assert rows["T1"]["direction"] == "increase" and rows["T1"]["previous_price"] == 41999
    assert rows["T4"]["stock_change"] == "became_unavailable"
    assert rows["T6"]["stock_change"] == "back_in_stock"
    assert rows["T2"]["direction"] == "unchanged"


def test_matches_and_comparison_view(warehouse):
    comp = q(warehouse["db"], "SELECT * FROM v_comparison")
    pairs = {(r["daraz_name"], r["telex_name"]) for r in comp}
    assert ("Samsung Galaxy A15 128GB", "Galaxy A15 - Samsung 128GB") in pairs
    assert not any("iPhone 15 Pro" in d and "Pro" not in t for d, t in pairs)  # Pro never compared with non-Pro
    a15 = next(r for r in comp if r["daraz_name"] == "Samsung Galaxy A15 128GB")
    assert a15["price_difference"] == 37999 - 42999 and a15["cheaper_store"] == "Daraz"


def test_rerun_is_idempotent_and_unique(warehouse):
    before = q(warehouse["db"], "SELECT COUNT(*) n FROM fact_price")[0]["n"]
    load_data.run("2026-12-02")
    assert q(warehouse["db"], "SELECT COUNT(*) n FROM fact_price")[0]["n"] == before
    c = sqlite3.connect(warehouse["db"])
    row = c.execute("SELECT product_id, source_id, date_id FROM fact_price LIMIT 1").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO fact_price(product_id, source_id, date_id, current_price, original_price, discount_amount, discount_percentage, in_stock) "
                  "VALUES (?,?,?,1,1,0,0,1)", row)
    c.close()


def test_constraints_reject_invalid_prices(warehouse):
    c = sqlite3.connect(warehouse["db"])
    pid, sid = c.execute("SELECT product_id, source_id FROM dim_product LIMIT 1").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO fact_price(product_id, source_id, date_id, current_price, original_price, discount_amount, discount_percentage, in_stock) "
                  "VALUES (?,?,20261201,0,0,0,0,1)", (pid, sid))
    c.close()


def test_read_only_connection_cannot_write(warehouse):
    ro = load_data.connect(warehouse["db"], read_only=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("DELETE FROM fact_price")
    ro.close()


def test_digest_matches_sql(warehouse):
    s = warehouse["digest"]["stats"]
    db = warehouse["db"]
    assert s["total_products"] == q(db, "SELECT COUNT(*) n FROM fact_price WHERE date_id=20261202")[0]["n"]
    assert s["price_decreases"] == q(db, "SELECT COUNT(*) n FROM fact_price_change WHERE date_id=20261202 AND direction='decrease'")[0]["n"]
    assert s["price_increases"] == 1 and s["became_unavailable_count"] == 1 and s["back_in_stock_count"] == 1
    assert s["biggest_decrease"]["price_difference"] == -2000
    stored = q(db, "SELECT * FROM daily_digest WHERE date_id=20261202")[0]
    assert json.loads(stored["stats_json"])["total_products"] == s["total_products"]
    assert stored["summary_source"] == "template"
    assert str(s["total_products"]) in stored["summary_text"]
