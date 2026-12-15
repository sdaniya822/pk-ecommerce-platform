"""AI shopping assistant over the cleaned warehouse.

The model (Claude, via the Anthropic SDK) may only call the fixed read-only
functions in ai_assistant/tools.py; it never sees or writes SQL. Answers must
be grounded in tool results, and every response returns the supporting rows
so the dashboard can show them next to the answer.

If no Anthropic credentials are configured (or the API is unreachable), a
deterministic rule-based router calls the same tools and formats the result,
so the assistant still works offline - just with plainer wording.

CLI:  python -m ai_assistant.assistant "Which store is cheaper for Samsung Galaxy A15?"
"""
from __future__ import annotations

import json
import logging
import re
import sys

import config
from ai_assistant import tools

log = logging.getLogger("assistant")

SYSTEM_PROMPT = """You are a shopping assistant for Pakistani shoppers comparing Daraz and Telex (Telemart).
You can only see data through the provided tools, which read a database of prices the project collected itself.

Rules:
- Base every statement about prices, stores, discounts or trends on tool results from this conversation. Never estimate, recall or invent a price.
- If the tools return no rows, say plainly that the database has no matching data, and suggest a different search wording.
- Prices are in Pakistani rupees; write them like "Rs 39,999".
- Only compare_sellers results are confirmed cross-store matches. Do not present two search_products results as the same product.
- For discounts, report the verdict field: 'insufficient_history' means we cannot yet confirm the discount is genuine.
- Mention the snapshot date when it helps, keep answers short (a few sentences or a compact list), and say which store is cheaper when asked."""

MAX_TOOL_ROUNDS = 6


def _run_tool(name: str, args: dict) -> tuple[list[dict] | None, str | None]:
    fn = tools.TOOL_FUNCTIONS.get(name)
    if fn is None:
        return None, f"unknown tool {name}"
    try:
        return fn(**(args or {})), None
    except TypeError as exc:
        return None, f"bad arguments: {exc}"
    except Exception as exc:  # DB missing etc.
        return None, f"{type(exc).__name__}: {exc}"


# ------------------------------------------------------------------ LLM path
def ask_llm(question: str, history: list[dict] | None = None) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    messages = list(history or []) + [{"role": "user", "content": question}]
    calls: list[dict] = []
    for _ in range(MAX_TOOL_ROUNDS):
        response = client.beta.messages.create(
            model=config.ANTHROPIC_MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=tools.TOOL_SCHEMAS,
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=messages,
        )
        if response.stop_reason == "refusal":
            return {"answer": "I can't help with that request.", "tool_calls": calls, "mode": "llm"}
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if getattr(b, "type", "") == "text").strip()
            return {"answer": text or "(no answer)", "tool_calls": calls, "mode": "llm"}
        results = []
        for block in response.content:
            if getattr(block, "type", "") != "tool_use":
                continue
            rows, err = _run_tool(block.name, dict(block.input or {}))
            calls.append({"name": block.name, "input": dict(block.input or {}), "rows": rows or [], "error": err})
            payload = {"error": err} if err else {"row_count": len(rows), "rows": rows[:25], "snapshot_date": tools.latest_date()}
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(payload, default=str),
                **({"is_error": True} if err else {}),
            })
        messages.append({"role": "user", "content": results})
    return {"answer": "I could not finish answering within the tool-call limit.", "tool_calls": calls, "mode": "llm"}


# ------------------------------------------------------------------ rule-based path
STOP = {
    "which", "what", "is", "are", "the", "a", "an", "for", "of", "on", "in", "store", "cheaper", "cheapest", "compare",
    "price", "prices", "me", "show", "this", "week", "today", "daraz", "telex", "telemart", "and", "both", "platforms",
    "history", "products", "product", "have", "has", "there", "any", "with", "biggest", "drops", "drop", "decreased",
    "increased", "give", "tell", "find", "available", "how", "much", "does", "cost", "between", "vs", "versus", "to",
}


def _query_words(q: str) -> str:
    return " ".join(w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOP)


def _fmt(p) -> str:
    return "n/a" if p is None else f"Rs {p:,.0f}"


def ask_rules(question: str) -> dict:
    q = question.lower()
    words = _query_words(question)
    days = 7 if "week" in q else 30 if "month" in q else 1
    if "brand" in q:
        name, args = "brand_summary", {}
    elif "discount" in q or "deal" in q or "genuine" in q:
        name, args = "top_discounts", {"limit": 10}
    elif re.search(r"increas|went up|rose|more expensive", q):
        name, args = "get_price_changes", {"direction": "increase", "days": days}
    elif re.search(r"decreas|drop|went down|fell|reduced", q):
        name, args = "get_price_changes", {"direction": "decrease", "days": days}
    elif "history" in q or "trend" in q:
        name, args = "get_price_history", {"query": words}
    elif re.search(r"cheaper|compare|both|vs|versus|difference", q):
        name, args = "compare_sellers", {"query": words}
    else:
        name, args = "search_products", {"query": words}
    rows, err = _run_tool(name, args)
    calls = [{"name": name, "input": args, "rows": rows or [], "error": err}]
    if err:
        return {"answer": f"I couldn't read the database ({err}).", "tool_calls": calls, "mode": "rules"}
    if not rows:
        return {"answer": "The database has no matching records for that question. Try different product words "
                          "(for example brand + model + storage).", "tool_calls": calls, "mode": "rules"}
    date = tools.latest_date()
    if name == "compare_sellers":
        lines = [f"- {r['daraz_name'][:60]} | Daraz {_fmt(r['daraz_price'])} vs Telex {_fmt(r['telex_price'])} -> "
                 f"{r['cheaper_store']} cheaper by {_fmt(abs(r['price_difference']))} ({r['confidence_level']} confidence)"
                 for r in rows[:5]]
        best_d = min(rows, key=lambda r: r["daraz_price"])
        t_price = best_d["telex_price"]
        verdict = "Daraz" if best_d["daraz_price"] < t_price else "Telex" if t_price < best_d["daraz_price"] else "Neither store"
        head = (f"For {best_d['telex_name']}: cheapest confirmed Daraz listing {_fmt(best_d['daraz_price'])} vs Telex {_fmt(t_price)} - "
                f"{verdict} is cheaper by {_fmt(abs(best_d['daraz_price'] - t_price))}.")
        ans = f"{head}\n\nAll confirmed matches on {date}:\n" + "\n".join(lines)
    elif name == "search_products":
        lines = [f"- {r['store']}: {r['product_name'][:70]} - {_fmt(r['current_price'])}{'' if r['in_stock'] else ' (out of stock)'}" for r in rows[:8]]
        ans = f"Cheapest matching listings on {date} (not confirmed as identical across stores):\n" + "\n".join(lines)
    elif name == "get_price_changes":
        lines = [f"- {r['store']}: {r['product_name'][:60]} {_fmt(r['previous_price'])} -> {_fmt(r['current_price'])} ({r['change_percentage']:+.1f}%)" for r in rows[:8]]
        ans = f"Biggest price {args['direction']}s in the last {days} day(s):\n" + "\n".join(lines)
    elif name == "get_price_history":
        n_days = len({r["full_date"] for r in rows})
        ans = f"Found {len(rows)} recorded prices over {n_days} day(s)." + (" Only one snapshot so far, so there is no trend yet." if n_days < 2 else "")
    elif name == "top_discounts":
        lines = [f"- {r['store']}: {r['product_name'][:55]} {r['advertised_discount_pct']:.0f}% off ({_fmt(r['current_price'])}) - verdict: {r['verdict']}" for r in rows[:8]]
        ans = "Largest advertised discounts:\n" + "\n".join(lines)
    else:
        lines = [f"- {r['brand']} on {r['store']}: avg {_fmt(r['avg_price'])} across {r['listings']} listings" for r in rows[:8]]
        ans = "Brands with the lowest average price:\n" + "\n".join(lines)
    return {"answer": ans, "tool_calls": calls, "mode": "rules"}


def llm_available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    import os

    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_PROFILE")
                or os.path.exists(os.path.expanduser("~/.config/anthropic")))


def ask(question: str, history: list[dict] | None = None, use_llm: bool | None = None) -> dict:
    if use_llm is None:
        use_llm = llm_available()
    if use_llm:
        try:
            return ask_llm(question, history)
        except Exception as exc:  # auth / network problems -> deterministic fallback
            log.warning("LLM unavailable (%s); using rule-based assistant", exc)
            res = ask_rules(question)
            res["note"] = f"LLM unavailable ({type(exc).__name__}); answered with the rule-based assistant."
            return res
    return ask_rules(question)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = ask(" ".join(sys.argv[1:]) or "Which products are available on both platforms?")
    print(res["answer"])
    for c in res["tool_calls"]:
        print(f"[{c['name']}({c['input']}) -> {len(c['rows'])} rows]")
