"""Generate verifiable non-support retention examples from vanilla LFM3-1.7B."""

import argparse
import json
from pathlib import Path
import urllib.request

GENERAL_TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "convert_temperature",
            "description": "Convert a temperature value between Celsius and Fahrenheit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "number"},
                    "from_unit": {"type": "string", "enum": ["C", "F"]},
                    "to_unit": {"type": "string", "enum": ["C", "F"]},
                },
                "required": ["value", "from_unit", "to_unit"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_compound_interest",
            "description": "Compute compound interest total amount.",
            "parameters": {
                "type": "object",
                "properties": {
                    "principal": {"type": "number"},
                    "annual_rate_pct": {"type": "number"},
                    "years": {"type": "integer"},
                },
                "required": ["principal", "annual_rate_pct", "years"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_city_weather",
            "description": "Look up current weather forecast for a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "days": {"type": "integer"},
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    },
]


def build_retention_prompts():
    prompts = []
    # 1. Structured JSON tasks (80 prompts)
    topics = [
        ("Python list comprehension", "list_comp"), ("TCP 3-way handshake", "tcp"),
        ("SQL LEFT JOIN", "sql_join"), ("Binary search complexity", "bin_search"),
        ("HTTP 429 status code", "http_429"), ("JSON Web Token structure", "jwt"),
        ("Docker multi-stage builds", "docker"), ("Git rebase vs merge", "git_rebase"),
        ("Gradient checkpointing", "grad_ckpt"), ("B-tree index lookups", "btree"),
        ("POSIX file permissions", "posix"), ("DNS A vs CNAME records", "dns"),
        ("TLS handshake purpose", "tls"), ("REST idempotency", "idempotency"),
        ("Hash collision resolution", "hash_col"), ("Cache LRU eviction", "lru"),
        ("Bloom filter false positives", "bloom"), ("Consistent hashing", "chash"),
        ("CAP theorem tradeoff", "cap"), ("MapReduce shuffle phase", "mapreduce"),
    ]
    for i, (topic, slug) in enumerate(topics * 4):
        idx = len(prompts)
        prompts.append({
            "id": f"ret-json-{idx:03d}",
            "kind": "json",
            "messages": [
                {"role": "system", "content": "Answer accurately and concisely as valid JSON with keys summary (string) and bullets (list of 2 short strings)."},
                {"role": "user", "content": f"Explain {topic} (variant {i // 20 + 1}) in JSON."},
            ],
            "tools": None,
        })

    # 2. General short QA / reasoning (80 prompts)
    qa_items = [
        "What is the difference between precision and recall in binary classification?",
        "Why does cosine similarity normalize vector magnitude?",
        "Explain the difference between a process and a thread on Linux.",
        "How do you prevent division by zero cleanly in SQL?",
        "Why does gradient accumulation simulate a larger batch size?",
        "Explain what an immutable SHA-256 checksum verifies.",
        "What does the -e flag do in bash scripts (`set -e`)?",
        "Why are floating-point numbers imprecise for currency math?",
        "Explain the difference between BF16 and FP16 dynamic range.",
        "What is the purpose of a random seed in cross-validation splitting?",
        "Why does attention scale quadratically with sequence length?",
        "Explain the difference between synchronous and asynchronous I/O.",
        "What makes an HTTP DELETE request idempotent?",
        "How does a sliding window rate limiter differ from a token bucket?",
        "Why should training and test sets be split by entity group?",
        "What is the role of KV caching during autoregressive decoding?",
        "Explain how ROUGE-L measures longest common subsequence overlap.",
        "What is catastrophic forgetting during domain fine-tuning?",
        "Why do LoRA adapters keep base weights frozen during updates?",
        "What does `additionalProperties: false` enforce in JSON Schema?",
    ]
    for i, q in enumerate(qa_items * 4):
        idx = len(prompts)
        prompts.append({
            "id": f"ret-qa-{idx:03d}",
            "kind": "qa",
            "messages": [
                {"role": "system", "content": "Give a clear, accurate technical answer in 2 to 4 sentences."},
                {"role": "user", "content": f"{q}"},
            ],
            "tools": None,
        })

    # 3. General non-support tool calling (80 prompts)
    tool_asks = [
        ("Convert 98.6 degrees Fahrenheit to Celsius.", "convert_temperature"),
        ("Convert 22 Celsius to Fahrenheit.", "convert_temperature"),
        ("What is $1,500 invested at 6% annual interest for 5 years?", "compute_compound_interest"),
        ("Check the 3-day weather forecast for Tokyo.", "search_city_weather"),
        ("Get the weather in Bengaluru for 2 days.", "search_city_weather"),
        ("Convert 0 degrees Celsius to Fahrenheit.", "convert_temperature"),
        ("Calculate compound interest on 10000 at 4.5% over 10 years.", "compute_compound_interest"),
        ("What is the weather forecast for Zurich?", "search_city_weather"),
    ]
    for i, (ask, expected_fn) in enumerate(tool_asks * 10):
        idx = len(prompts)
        prompts.append({
            "id": f"ret-tool-{idx:03d}",
            "kind": "tool",
            "expected_tool": expected_fn,
            "messages": [
                {"role": "system", "content": "Use the supplied utility tools when needed to answer the user accurately."},
                {"role": "user", "content": ask},
            ],
            "tools": GENERAL_TOOL_SPECS,
        })
    return prompts


def generate_retention(base_url, model, out_path):
    prompts = build_retention_prompts()
    url = base_url.rstrip("/") + "/chat/completions"
    rows = []
    for i, p in enumerate(prompts):
        payload = {
            "model": model,
            "messages": p["messages"],
            "temperature": 0.0,
            "max_tokens": 1024,
            "seed": i,
        }
        if p["tools"]:
            payload["tools"] = p["tools"]
            payload["tool_choice"] = "auto"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                msg = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]
        except Exception:
            continue

        content = (msg.get("content") or "").strip()
        tool_calls = msg.get("tool_calls") or []
        if p["kind"] == "json":
            try:
                parsed = json.loads(content)
                if not isinstance(parsed, dict) or not {"summary", "bullets"} <= set(parsed):
                    continue
            except ValueError:
                continue
        elif p["kind"] == "qa":
            if len(content) < 20:
                continue
        elif p["kind"] == "tool":
            if len(tool_calls) != 1 or tool_calls[0]["function"]["name"] != p["expected_tool"]:
                continue

        target = {"role": "assistant", "content": content or None}
        if tool_calls:
            target["tool_calls"] = tool_calls
        rows.append({"id": p["id"], "kind": p["kind"], "messages": p["messages"], "target": target, "tools": p["tools"]})

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"Generated {len(rows)}/{len(prompts)} verified retention examples -> {out_path}", flush=True)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--model", default="LiquidAI/LFM3-1.7B")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    generate_retention(args.base_url, args.model, args.out)
