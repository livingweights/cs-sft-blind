"""Step 0: check rendered rows against the pinned vLLM 0.34.0 serving path.

Runs on the GPU host with /home/vllm-venv/bin/python, next to a vLLM server
started with the baseline arguments (qwen3 reasoning parser, qwen3_coder tool
parser, auto tool choice, thinking on).

1. Prompt parity: POST /tokenize with each row's harness request (messages and
   tools, add_generation_prompt) and compare the server's token IDs with ours.
2. Output parity: build the same composed parser the chat server builds and
   run it the way the non-streaming chat path does on the completion tokens
   decoded as the server decodes them. Compare reasoning, content and tool calls
   with the expected values.

Prints counts and the first mismatch per kind. Writes vllm_check.json.

Usage: /home/vllm-venv/bin/python vllm_check.py rows.jsonl
"""

from __future__ import annotations

import json
import sys
import urllib.request

from vllm.entrypoints.openai.chat_completion.message_assembly import assemble_chat_message_fields
from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
from vllm.parser.parser_manager import ParserManager
from vllm.tokenizers.registry import get_tokenizer

MODEL = "LiquidAI/LFM3-1.7B"
REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"
SERVER = "http://127.0.0.1:8000"


def tokenize(messages: list[dict], tools: list[dict] | None) -> list[int]:
    """Ask the live vLLM server's /tokenize endpoint for prompt token IDs."""
    body = {"model": MODEL, "messages": messages, "add_generation_prompt": True}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(f"{SERVER}/tokenize", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())["tokens"]


def norm_calls(calls) -> list[tuple[str, str]]:
    """Normalize parsed tool call dicts into comparable (name, canonical_args_json) tuples."""
    out = []
    for c in calls:
        fn = c.function if hasattr(c, "function") else c
        name = fn.name if hasattr(fn, "name") else fn["name"]
        args = fn.arguments if hasattr(fn, "arguments") else fn["arguments"]
        if isinstance(args, str):
            args = json.loads(args) if args.strip() else {}
        out.append((name, json.dumps(args, sort_keys=True, ensure_ascii=False)))
    return out


def main(path: str) -> int:
    """Verify vLLM tokenization parity and tool-call round-trip parsing against Step 0 renders."""
    rows = [json.loads(line) for line in open(path)]
    tok = get_tokenizer(MODEL, revision=REVISION, trust_remote_code=True)
    parser_cls = ParserManager.get_parser(
        tool_parser_name="qwen3_coder",
        reasoning_parser_name="qwen3",
        enable_auto_tools=True,
        model_name=MODEL,
        is_harmony=False,
        tokenizer=tok,
    )
    results = []
    for r in rows:
        req = r["request"]
        res = {"row_id": r["row_id"], "kind": r["kind"], "probe": r["probe"], "source": r["source"]}
        server_ids = tokenize(req["messages"], req.get("tools"))
        res["prompt_parity"] = server_ids == r["prompt_ids"]
        if not res["prompt_parity"]:
            first = next((i for i, (a, b) in enumerate(zip(server_ids, r["prompt_ids"])) if a != b), min(len(server_ids), len(r["prompt_ids"])))
            res["prompt_diff"] = {"first_index": first, "server_len": len(server_ids), "ours_len": len(r["prompt_ids"]),
                                  "server_ctx": tok.decode(server_ids[max(0, first - 8): first + 8]),
                                  "ours_ctx": tok.decode(r["prompt_ids"][max(0, first - 8): first + 8])}

        request = ChatCompletionRequest(model=MODEL, messages=req["messages"], tools=req.get("tools"), max_tokens=req["max_tokens"], temperature=0.0)
        parser = parser_cls(tok, request.tools, chat_template_kwargs={}, model_config=None)
        if hasattr(parser, "adjust_request"):
            request = parser.adjust_request(request) or request
        parser.set_prompt_token_ids(server_ids)
        token_ids = r["completion_ids"]  # ends with <|im_end|>, the EOS the server stops on
        skip = True if request.skip_special_tokens is None else request.skip_special_tokens
        text = tok.decode(token_ids[:-1], skip_special_tokens=skip)
        reasoning, content, calls = parser.parse(text, request, enable_auto_tools=True, model_output_token_ids=token_ids)
        fields = assemble_chat_message_fields(request, reasoning, content, calls, enable_auto_tools=True, parser_cls=parser_cls)
        exp = r["expected"]
        got_calls = norm_calls(fields.tool_calls)
        exp_calls = norm_calls(exp["tool_calls"])
        res["calls_match"] = got_calls == exp_calls
        res["content_match"] = (fields.content or "").strip() == exp["content"].strip()
        res["reasoning_match"] = (fields.reasoning or "").strip() == exp["reasoning"].strip()
        res["content_exact"] = (fields.content or "") == exp["content"]
        if not (res["calls_match"] and res["content_match"] and res["reasoning_match"]):
            res["got"] = {"reasoning": fields.reasoning, "content": fields.content, "tool_calls": got_calls}
            res["exp"] = {"reasoning": exp["reasoning"], "content": exp["content"], "tool_calls": exp_calls}
        results.append(res)

    json.dump(results, open("vllm_check.json", "w"), indent=1, ensure_ascii=False)
    keys = ["prompt_parity", "calls_match", "content_match", "reasoning_match", "content_exact"]
    for group in ("retail-baseline", "synthetic-fixture"):
        g = [x for x in results if x["source"] == group and not x["probe"]]
        print(group, {k: f"{sum(x[k] for x in g)}/{len(g)}" for k in keys})
    probes = [x for x in results if x["probe"]]
    for p in probes:
        print("probe", p["row_id"], {k: p[k] for k in keys})
    hard = [x for x in results if not x["probe"] and not all(x[k] for k in keys[:4])]
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
