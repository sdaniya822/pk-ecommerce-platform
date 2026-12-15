import json
import sqlite3
from types import SimpleNamespace

import pytest

from ai_assistant import assistant, daily_digest, tools


def sql(db, query, params=()):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(query, params)]
    finally:
        c.close()


def test_tools_have_no_sql_parameters():
    for schema in tools.TOOL_SCHEMAS:
        props = schema["input_schema"]["properties"]
        assert not any("sql" in p.lower() for p in props)
        assert schema["name"] in tools.TOOL_FUNCTIONS


def test_search_products_matches_sql(warehouse):
    rows = tools.search_products("galaxy a15")
    expected = sql(warehouse["db"], """SELECT product_id FROM v_latest_price WHERE LOWER(product_name) LIKE '%galaxy%'
                                       AND LOWER(product_name) LIKE '%a15%' AND is_accessory=0 AND condition='new'""")
    assert {r["product_id"] for r in rows} == {r["product_id"] for r in expected}
    assert all("Used" not in r["product_name"] for r in rows)


def test_compare_sellers_and_rule_answer_use_real_prices(warehouse):
    rows = tools.compare_sellers("samsung galaxy a15 128gb")
    assert rows and rows[0]["daraz_price"] == 37999 and rows[0]["telex_price"] == 42999
    res = assistant.ask("Which store is cheaper for Samsung Galaxy A15 128GB?", use_llm=False)
    assert "Rs 37,999" in res["answer"] and "Rs 42,999" in res["answer"] and "Daraz is cheaper" in res["answer"]
    assert res["tool_calls"][0]["name"] == "compare_sellers"


def test_price_changes_tool(warehouse):
    dec = tools.get_price_changes("decrease", days=1)
    assert dec[0]["price_difference"] == -2000
    inc = tools.get_price_changes("increase", days=7)
    assert [r["current_price"] for r in inc] == [42999]


def test_price_history_tool(warehouse):
    rows = tools.get_price_history("galaxy a15 128gb")
    assert {r["full_date"] for r in rows} == {"2026-12-01", "2026-12-02"}


def test_top_discounts_flags_insufficient_history(warehouse):
    rows = tools.top_discounts()
    assert rows and all(r["verdict"] == "insufficient_history" for r in rows)  # only 1 earlier day < 7
    assert tools.discount_verdict(90, 100, 10)["verdict"] == "supported"
    assert tools.discount_verdict(99, 100, 10)["verdict"] == "not_supported"
    assert tools.discount_verdict(110, 100, 10)["verdict"] == "price_increased"


def test_missing_data_is_reported_not_invented(warehouse):
    res = assistant.ask("Which store is cheaper for Nokia 3310 Ultra?", use_llm=False)
    assert "no matching records" in res["answer"].lower()
    assert "Rs" not in res["answer"]


def test_tools_cannot_modify_database(warehouse):
    with pytest.raises(sqlite3.OperationalError):
        tools._conn().execute("DELETE FROM fact_price")


class FakeMessages:
    """Simulates Claude: first asks for compare_sellers, then answers from the tool result."""

    def __init__(self):
        self.calls = 0
        self.seen_tool_result = None

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            block = SimpleNamespace(type="tool_use", id="tu_1", name="compare_sellers", input={"query": "galaxy a15 128gb"})
            return SimpleNamespace(stop_reason="tool_use", content=[block])
        self.seen_tool_result = json.loads(kw["messages"][-1]["content"][0]["content"])
        price = self.seen_tool_result["rows"][0]["daraz_price"]
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=f"Daraz is cheaper at Rs {price:,.0f}.")])


def test_llm_loop_runs_fixed_tools(warehouse, monkeypatch):
    import anthropic

    fake = FakeMessages()
    monkeypatch.setattr(anthropic, "Anthropic", lambda: SimpleNamespace(beta=SimpleNamespace(messages=fake)))
    res = assistant.ask("Which store is cheaper for Galaxy A15?", use_llm=True)
    assert res["mode"] == "llm" and res["answer"] == "Daraz is cheaper at Rs 37,999."
    assert res["tool_calls"][0]["rows"][0]["telex_price"] == 42999
    assert fake.seen_tool_result["row_count"] >= 1


def test_llm_digest_rejected_if_it_invents_numbers(warehouse, monkeypatch):
    import anthropic

    class Msgs:
        def create(self, **kw):
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Prices fell 99999 times today!")])

    monkeypatch.setattr(anthropic, "Anthropic", lambda: SimpleNamespace(beta=SimpleNamespace(messages=Msgs())))
    stats = warehouse["digest"]["stats"]
    assert daily_digest.llm_summary(stats, daily_digest.template_summary(stats)) is None
