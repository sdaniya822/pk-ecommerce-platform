"""AI shopping assistant page: question box, answer, and the supporting rows."""
from __future__ import annotations

import pandas as pd
from dash import Input, Output, State, dcc, html

from ai_assistant import assistant
from dashboard.components.cards import banner, section, table

P = "ai-"
EXAMPLES = [
    "Which store is cheaper for Samsung Galaxy A17?",
    "Which products are available on both platforms?",
    "Show me the biggest price drops today",
    "Are there any products with genuine historical discounts?",
    "Which brand has the lowest average price?",
    "What is the price history of iPhone 17 Pro?",
]


def layout():
    mode = "Claude (tool-calling, read-only)" if assistant.llm_available() else "rule-based (no Anthropic credentials configured)"
    return html.Div([
        html.P(f"Answers come only from the project's database through fixed read-only functions. Mode: {mode}.", className="subtitle"),
        html.Div(className="filters", children=[
            dcc.Input(id=P + "q", type="text", placeholder="Ask about prices…", className="search wide", debounce=True),
            html.Button("Ask", id=P + "go", className="btn"),
        ]),
        html.Div(className="chips", children=[html.Button(e, id={"type": P + "ex", "i": i}, className="chip") for i, e in enumerate(EXAMPLES)]),
        dcc.Loading(html.Div(id=P + "out")),
    ])


def register(app):
    from dash import ALL, ctx

    @app.callback(Output(P + "q", "value"), Input({"type": P + "ex", "i": ALL}, "n_clicks"), prevent_initial_call=True)
    def pick(_):
        return EXAMPLES[ctx.triggered_id["i"]]

    @app.callback(Output(P + "out", "children"), Input(P + "go", "n_clicks"), Input(P + "q", "value"), State(P + "q", "value"),
                  prevent_initial_call=True)
    def answer(_, __, q):
        if not q or not q.strip():
            return ""
        res = assistant.ask(q.strip())
        blocks = []
        if res.get("note"):
            blocks.append(banner(res["note"], "info"))
        blocks.append(html.Div(className="answer", children=[dcc.Markdown(res["answer"])]))
        for call in res["tool_calls"]:
            title = f"{call['name']}({', '.join(f'{k}={v!r}' for k, v in call['input'].items())}) → {len(call['rows'])} rows"
            df = pd.DataFrame(call["rows"])
            link_cols = tuple(c for c in df.columns if c.endswith("url"))
            blocks.append(section(title, table(df, link_cols=link_cols, page_size=8) if not df.empty else html.Div(call.get("error") or "No rows.", className="empty")))
        blocks.append(html.Div(f"mode: {res['mode']}", className="kpi-sub"))
        return blocks
