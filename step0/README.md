# Step 0: pin the format

Proves that a training row we build renders, tokenizes and parses exactly as LFM3 sees and emits it under the baseline CRM-Agent-Bench setup (LFM3-1.7B revision `1da06bec`, vLLM 0.34.0, `qwen3` reasoning parser, `qwen3_coder` tool parser, thinking on).

## Run

```sh
# 1. Record the exact requests behind 5 passing retail seeds (harness venv)
../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python step0/record_seeds.py
# 2. Render seeds + synthetic fixtures into rows and check boundaries (project venv)
.venv/bin/python step0/render.py
# 3. On the GPU host, with vLLM serving the baseline args on 127.0.0.1:8000
/home/vllm-venv/bin/python vllm_check.py rows.jsonl
```

Seed material and rows are benchmark content and stay in `data/step0/` (git-ignored). The scripts print counts only.

## How the requests are obtained

The baseline traces keep visible turns and tool calls, not the model requests. `record_seeds.py` replays each seed through the harness's own graph agent, tool environment and `run_task` loop, with a scripted model and a scripted customer. Requests are serialized with the harness's own OpenAI payload functions. The replay reproduced every tool call, tool result, reply and topic of the original traces.

## What the harness sends LFM3 (facts the generator must reproduce)

- Two kinds of call per customer turn. A router call: classifier system prompt, history, the new message, and each topic offered as a function with empty parameters plus `_unsafe` and `_out_of_scope`. The target is a function call to one of them, with `max_tokens` 2048 (thinking included). Then node calls: base prompt plus `## Current Topic`, history, the new message and the turn's own tool loop, `max_tokens` 16384.
- History between turns is text only: customer messages and the agent's final replies. Tool calls and tool results from earlier turns are not in the history.
- Assistant messages inside the current turn carry tool calls and visible content, never reasoning. The template renders them as `<think></think>`.
- The prompt ends with `<|im_start|>assistant\n<think>`. The target is `reasoning</think>content<tool_call>…<|im_end|>`.

## Results (2026-11-22)

| Check | Seeds (109 rows: 41 router, 68 node) | Fixtures (10 rows) |
|---|---|---|
| Template prefix, single terminator, token boundary, single BOS, loss mask | 109/109 | 10/10 |
| Server `/tokenize` equals our prompt tokens | 109/109 | 10/10 |
| Server parser returns our tool calls, content and reasoning | 109/109 | 10/10 |

Probes: leading/trailing spaces in an argument, the string `"null"` in a string field, and empty reasoning all survive the round trip.

Sizes: prompt tokens median 2,454, max 10,738 (a 21-turn seed). Completion tokens max 632.

The GPU check ran on an L4 because no A30 was free. Tokenization and parsing do not depend on the GPU.
