"""Step 0: render recorded calls and fixtures into LFM3 training rows and check them.

For every call:
  prompt      = LFM3 chat template over the request messages and tools, with the
                generation prompt (ends in "<|im_start|>assistant\\n<think>")
  completion  = reasoning + "</think>" + visible content + tool calls + "<|im_end|>"
                taken from the template's own rendering of the target message

Checks per row:
  prefix      full rendering starts with the prompt rendering
  terminator  completion ends with exactly one <|im_end|> and has one </think>
  tokens      tokens(prompt) + tokens(completion) == tokens(prompt + completion)
  bos         exactly one BOS token, at position 0
  mask        labels cover exactly the completion tokens

Like vLLM's chat preprocessing, JSON-string tool arguments in assistant history
are decoded to objects before rendering (the template rejects strings).

Writes data/step0/rows.jsonl and prints counts only.

Usage: .venv/bin/python step0/render.py
"""

from __future__ import annotations

import copy
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
MODEL = "LiquidAI/LFM3-1.7B"
REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"
SEED_CALLS = REPO / "data/step0/seed_calls.jsonl"
OUT = REPO / "data/step0/rows.jsonl"
GEN_PROMPT = "<|im_start|>assistant\n<think>"
END = "<|im_end|>"
PLACEHOLDER_REASONING = "Format check: decide the next step from the conversation and tool results."


def template_messages(messages: list[dict]) -> list[dict]:
    """Deep-copy messages so Jinja template rendering never mutates raw inputs."""
    out = copy.deepcopy(messages)
    for m in out:
        for tc in m.get("tool_calls") or []:
            args = tc["function"].get("arguments")
            if isinstance(args, str):
                tc["function"]["arguments"] = json.loads(args) if args.strip() else {}
    return out


def target_message(response: dict, reasoning: str) -> dict:
    """Build the assistant target message with reasoning_content and tool calls."""
    msg = {"role": "assistant", "content": response.get("content") or "", "reasoning_content": reasoning}
    if response.get("tool_calls"):
        msg["tool_calls"] = [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
            for c in response["tool_calls"]
        ]
    return msg


def render(tok, call: dict) -> dict:
    """Render a recorded request/response call into exact prompt and target token IDs."""
    req, resp = call["request"], call["response"]
    reasoning = call.get("reasoning", PLACEHOLDER_REASONING)
    msgs = template_messages(req["messages"])
    tools = req.get("tools") or None
    prompt = tok.apply_chat_template(msgs, tools=tools, add_generation_prompt=True, tokenize=False)
    full = tok.apply_chat_template(msgs + [target_message(resp, reasoning)], tools=tools, tokenize=False)
    checks = {"prefix": full.startswith(prompt), "gen_prompt": prompt.endswith(GEN_PROMPT)}
    completion = full[len(prompt):] if checks["prefix"] else ""
    if completion.endswith(END + "\n"):
        completion = completion[:-1]
    checks["terminator"] = completion.endswith(END) and completion.count(END) == 1 and completion.count("</think>") == 1
    p_ids = tok.encode(prompt, add_special_tokens=False)
    c_ids = tok.encode(completion, add_special_tokens=False)
    joint = tok.encode(prompt + completion, add_special_tokens=False)
    checks["tokens"] = joint == p_ids + c_ids
    checks["bos"] = p_ids[:1] == [tok.bos_token_id] and joint.count(tok.bos_token_id) == 1
    labels = [-100] * len(p_ids) + c_ids
    checks["mask"] = sum(1 for x in labels if x != -100) == len(c_ids) and c_ids[-1] == tok.eos_token_id
    return {
        "row_id": call["row_id"],
        "seed_id": call["seed_id"],
        "source": call["source"],
        "kind": call["kind"],
        "probe": call.get("probe", False),
        "request": req,
        "expected": {"reasoning": reasoning, "content": resp.get("content") or "", "tool_calls": [{"name": c["name"], "arguments": c["arguments"]} for c in resp.get("tool_calls") or []]},
        "prompt_text": prompt,
        "completion_text": completion,
        "prompt_ids": p_ids,
        "completion_ids": c_ids,
        "checks": checks,
    }


def main() -> int:
    """CLI entrypoint to render seed calls and verify prompt/target token alignment."""
    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    calls = [json.loads(line) for line in SEED_CALLS.read_text().splitlines()] + fixtures.build()
    rows = [render(tok, c) for c in calls]
    OUT.write_text("".join(json.dumps(r) + "\n" for r in rows))
    failed = [(r["row_id"], [k for k, v in r["checks"].items() if not v]) for r in rows if not all(r["checks"].values())]
    for group in ("retail-baseline", "synthetic-fixture"):
        g = [r for r in rows if r["source"] == group]
        p = [len(r["prompt_ids"]) for r in g]
        c = [len(r["completion_ids"]) for r in g]
        print(
            f"{group}: rows={len(g)} router={sum(r['kind'] == 'router' for r in g)} node={sum(r['kind'] == 'node' for r in g)} "
            f"prompt_tokens median={statistics.median(p):.0f} max={max(p)} completion_tokens median={statistics.median(c):.0f} max={max(c)}"
        )
    print(f"render checks failed: {len(failed)}" + (f" {failed}" if failed else ""))
    print(f"wrote {OUT.relative_to(REPO)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
