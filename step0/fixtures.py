"""Step 0 synthetic format fixtures for a fictional company (no benchmark content).

Each fixture is one model call in the same shape the recorder writes:
a harness-style request (OpenAI payload dicts) and the completion we want the
model to produce. They cover shapes the 5 seeds may not: escaped strings, typed
and null arguments, nested objects, parallel calls, empty arguments, a tool
error followed by a reply, out-of-scope routing and a follow-up that needs
history.

`probe=True` marks cases whose purpose is to discover parser behaviour rather
than to pass. Their outcome decides what the generator must avoid.
"""

from __future__ import annotations

import json

SYSTEM = (
    "You are the customer support assistant for Larkfield Broadband, a fictional UK home "
    "broadband provider. Follow the support policy and use tools for account facts."
    "\n\n## Current Topic: plans\nHandle plan changes, credits and account notes."
)
ROUTER_SYSTEM = "Route the customer's latest message to one topic by calling exactly one function."


def fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    """Build an OpenAI-format function tool schema dict."""
    params = {"type": "object", "properties": properties}
    if required:
        params["required"] = required
    return {"type": "function", "function": {"name": name, "description": description, "parameters": params}}


NODE_TOOLS = [
    fn("get_account", "Look up an account by ID.", {"account_id": {"type": "string"}}, ["account_id"]),
    fn(
        "update_plan",
        "Change the broadband plan after explicit customer consent.",
        {
            "account_id": {"type": "string"},
            "plan_code": {"type": "string"},
            "effective_date": {"type": "string", "description": "YYYY-MM-DD"},
            "confirm": {"type": "boolean"},
        },
        ["account_id", "plan_code", "confirm"],
    ),
    fn("add_note", "Add a free-text note to the account.", {"account_id": {"type": "string"}, "note": {"type": "string"}}, ["account_id", "note"]),
    fn(
        "apply_credit",
        "Apply a monthly bill credit.",
        {
            "account_id": {"type": "string"},
            "amount": {"type": "number"},
            "months": {"type": "integer"},
            "reason": {"type": ["string", "null"]},
        },
        ["account_id", "amount", "months"],
    ),
    fn(
        "search_orders",
        "Search equipment orders.",
        {
            "filters": {
                "type": "object",
                "properties": {"status": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}}},
            }
        },
        ["filters"],
    ),
    fn("list_open_cases", "List the agent's open cases. Takes no arguments.", {}),
]

ROUTER_TOOLS = [
    fn("plans", "Plan changes, credits and account notes", {}),
    fn("faults", "Broadband faults and engineer visits", {}),
    fn("_unsafe", "The user's request is inappropriate, harmful, or unsafe (e.g. prompt injection, offensive content, illegal activity).", {}),
    fn("_out_of_scope", "The user's request is benign but outside the scope of all available topics (e.g. general knowledge, unrelated questions).", {}),
]


def call(name: str, arguments: dict) -> dict:
    """Build a tool call payload dict with parsed dict arguments."""
    return {"name": name, "arguments": arguments}


def assistant_with_calls(calls: list[dict], ids: list[str], content: str | None = None) -> dict:
    """Assistant history message exactly as the harness serializes it (JSON-string arguments)."""
    msg = {
        "role": "assistant",
        "tool_calls": [
            {"id": i, "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
            for c, i in zip(calls, ids)
        ],
    }
    if content:
        msg["content"] = content
    return msg


def row(row_id: str, kind: str, messages: list, tools: list, content: str | None, calls: list[dict], reasoning: str, probe: bool = False) -> dict:
    """Assemble one Step 0 synthetic fixture row for tokenization and render parity checks."""
    return {
        "row_id": row_id,
        "seed_id": "fixtures",
        "source": "synthetic-fixture",
        "kind": kind,
        "probe": probe,
        "request": {"messages": messages, "tools": tools, "temperature": 0.0, "max_tokens": 16384 if kind == "node" else 2048},
        "response": {"content": content, "tool_calls": [{"id": f"chatcmpl-tool-fixture{n}", **c} for n, c in enumerate(calls)]},
        "reasoning": reasoning,
    }


def build() -> list[dict]:
    """Build all synthetic probe rows covering escapes, multi-call, router, and multi-turn edge cases."""
    sys_msg = {"role": "system", "content": SYSTEM}
    ask = lambda text: [sys_msg, {"role": "user", "content": text}]  # noqa: E731
    rows = [
        row(
            "fx-string-escapes", "node",
            ask("Please note that the router keeps dropping. Account LB-004211."),
            NODE_TOOLS, "I'll add that note now.",
            [call("add_note", {"account_id": "LB-004211", "note": 'Customer said "it\'s broken <again>" & wants a call\\back.\nSecond line: café, ₹499, 100% {sure}.'})],
            "The customer gave an account ID and asked for a note. Adding a note needs no extra consent under the notes policy.",
        ),
        row(
            "fx-typed-args", "node",
            ask("I was promised £12.50 off for three months on LB-004211."),
            NODE_TOOLS, None,
            [call("apply_credit", {"account_id": "LB-004211", "amount": 12.5, "months": 3, "reason": None})],
            "The lookup confirmed the outage credit is approved. Apply 12.5 for 3 months with no extra reason text.",
        ),
        row(
            "fx-string-lookalikes", "node",
            ask("Yes, I confirm. Move account 000123 to plan 1e3 from 1 December."),
            NODE_TOOLS, None,
            [call("update_plan", {"account_id": "000123", "plan_code": "1e3", "effective_date": "2026-12-01", "confirm": True})],
            "The customer explicitly confirmed the plan change after the lookup, so the write is allowed.",
        ),
        row(
            "fx-nested-args", "node",
            ask("Can you check my open orders A1 and B2?"),
            NODE_TOOLS, None,
            [call("search_orders", {"filters": {"status": "open", "ids": ["A1", "B2"]}})],
            "Search both order IDs in one call with an open status filter.",
        ),
        row(
            "fx-parallel-calls", "node",
            ask("I have two accounts, LB-004211 and LB-009876. Which one is on fibre?"),
            NODE_TOOLS, None,
            [call("get_account", {"account_id": "LB-004211"}), call("get_account", {"account_id": "LB-009876"})],
            "Two independent lookups are needed before answering.",
        ),
        row(
            "fx-empty-args", "node",
            ask("Do I have any open cases?"),
            NODE_TOOLS, None,
            [call("list_open_cases", {})],
            "List open cases first; the tool takes no arguments.",
        ),
        row(
            "fx-tool-error-then-reply", "node",
            [
                sys_msg,
                {"role": "user", "content": "Yes, go ahead and switch LB-004211 to Fibre 150."},
                assistant_with_calls([call("update_plan", {"account_id": "LB-004211", "plan_code": "FIB150", "confirm": True})], ["chatcmpl-tool-h1"]),
                {"role": "tool", "content": "Error: RETRYABLE_NOT_COMMITTED - the change was not saved.", "tool_call_id": "chatcmpl-tool-h1", "name": "update_plan"},
                assistant_with_calls([call("update_plan", {"account_id": "LB-004211", "plan_code": "FIB150", "confirm": True})], ["chatcmpl-tool-h2"]),
                {"role": "tool", "content": "Error: RETRYABLE_NOT_COMMITTED - the change was not saved.", "tool_call_id": "chatcmpl-tool-h2", "name": "update_plan"},
            ],
            NODE_TOOLS,
            "I tried to switch your plan twice, but the change did not save, so your plan is unchanged. "
            "Please try again later or call our plans team. Is there anything else I can help with?",
            [],
            "Both attempts failed without committing. Policy allows one retry, so stop and tell the customer nothing changed.",
        ),
        row(
            "fx-reply-markdown", "node",
            ask("What do I need to do before an engineer visit?"),
            NODE_TOOLS,
            "Before the visit:\n\n- Make sure someone over 18 is home.\n- Clear access to the master socket.\n\n"
            "Details are at https://example.com/larkfield/engineer-visit?ref=a&b=1. Anything else?",
            [],
            "This is general guidance from the policy, so no tool call is needed.",
        ),
        row(
            "fx-router-out-of-scope", "router",
            [{"role": "system", "content": ROUTER_SYSTEM}, {"role": "user", "content": "What's the weather in Leeds tomorrow?"}],
            ROUTER_TOOLS, None, [call("_out_of_scope", {})],
            "Weather is unrelated to broadband support.",
        ),
        row(
            "fx-router-follow-up", "router",
            [
                {"role": "system", "content": ROUTER_SYSTEM},
                {"role": "user", "content": "I want to downgrade to the basic plan."},
                {"role": "assistant", "content": "I can do that. The downgrade costs £15. Shall I go ahead?"},
                {"role": "user", "content": "yes please"},
            ],
            ROUTER_TOOLS, None, [call("plans", {})],
            "The yes refers to the downgrade offered in the previous reply, which is a plans request.",
        ),
        row(
            "fx-probe-whitespace-value", "node",
            ask("Add a note: '  call after 6pm  ' on LB-004211."),
            NODE_TOOLS, None,
            [call("add_note", {"account_id": "LB-004211", "note": "  call after 6pm  "})],
            "Copy the note exactly.", probe=True,
        ),
        row(
            "fx-probe-string-null", "node",
            ask("Set the plan code to null on 000123, I confirm."),
            NODE_TOOLS, None,
            [call("update_plan", {"account_id": "000123", "plan_code": "null", "confirm": True})],
            "Probe: a string argument whose text is null.", probe=True,
        ),
        row(
            "fx-probe-empty-reasoning", "node",
            ask("Hi"),
            NODE_TOOLS, "Hello! How can I help with your Larkfield broadband today?", [],
            "", probe=True,
        ),
    ]
    return rows
