# CRM-Agent-Bench runbook

CRM-Agent-Bench (Salesforce, arXiv 2610.32004, posted 2026-10-22) has 555 stateful, multi-turn CRM tasks across nine domains. A task passes only when every check it declares passes: actions, arguments, order, response content, final state and forbidden effects. It is the lab's first-customer enterprise benchmark because it postdates LFM3's release (2026-10-27) and Liquid does not report it.

## What is set up

| Item | Location |
| --- | --- |
| Upstream harness, pinned at `fc9575cf9bda085aa1f66d920fea944588005964` (Apache-2.0) | `third_party/crm-agent-bench` (git-ignored clone) |
| Harness Python 3.12 environment, installed from `uv.lock` with `uv sync --frozen --extra dev` | `third_party/crm-agent-bench/.venv` |
| Run config for vanilla LFM3-1.7B | `configs/crm-agent-bench-lfm3-1.7b.json` |
| Wrapper (`plan`, `preflight`, `run`, `summarize`) | `scripts/crm_agent_bench.py` |
| Experiment record | `experiments/2026-11-21-lfm3-1.7b-crm-agent-bench.md` |

The wrapper sets the execution environment. The optional Token Factory adapter adds the provider's reasoning-effort field to its requests. Tasks, tool environments, reference graph agents and graders come from the pinned upstream harness.

## Protocol

The config matches the paper's frozen first-round protocol (Table 3):

- Agent: temperature 0, 16,384 tokens per completion, 240 s step budget.
- Run limits: 30 turns and a 1,200 s task timeout.
- Seed: base seed 20260918.
- User simulator: gpt-5-mini with low reasoning effort, 1,086 tokens.
- Semantic judge: gpt-5-mini with low reasoning effort.

The config departs from that protocol in two places:

- gpt-5-mini is reached through OpenRouter (`openrouter/openai/gpt-5-mini`), not OpenAI directly.
- `OPENAI_REQUEST_TIMEOUT` is raised from the 120 s client default to the 240 s step budget, so long thinking turns are not cut off and retried.

The agent connects through the direct OpenAI-compatible client to vLLM. That client sends `reasoning_effort` only to models it classifies as reasoning models, so LFM3 does not receive it.

The judge cache is kept inside each run directory, so runs do not share verdicts.

## Before a run

1. Resume the A30 and start vLLM with `server_args` from `configs/lfm3-1.7b-vllm-a30-bf16.json`. See RESUME.md for SSH details.
2. Choose where the harness runs:
   - **On the A30:** sync `third_party/crm-agent-bench` (or clone it at the pinned commit), run `uv sync --frozen --extra dev`, and use the default base URL `http://127.0.0.1:8000/v1`.
   - **On the Mac:** open an SSH tunnel to port 8000 and pass `--agent-base-url http://127.0.0.1:18000/v1`.
3. Export `OPENROUTER_API_KEY` in the shell. Never write it to a file in the repo.
4. Check: `.venv/bin/python scripts/crm_agent_bench.py preflight [--agent-base-url ...]`

## Commands

```sh
# Dry run: prints domains, redacted env and exact commands. No network.
.venv/bin/python scripts/crm_agent_bench.py plan --trials 3

# One small domain first, to confirm tool-call parsing end to end (18 tasks).
.venv/bin/python scripts/crm_agent_bench.py run --domains sales --trials 1

# Full suite. Each domain runs as its own process; tasks within a domain run in order.
.venv/bin/python scripts/crm_agent_bench.py run --trials 3

# Strict success per domain and overall, written to <run>/summary.json.
.venv/bin/python scripts/crm_agent_bench.py summarize runs/crm-agent-bench/<run>
```

Each run directory contains:

- `manifest.json`: harness commit, task, agent and lock-file hashes, the redacted environment, commands and exit codes.
- `harness-freeze.txt`
- Per-domain logs
- Upstream `traces.json` and `report.md` for each domain

## Reading results

- **Reference range:** the paper reports 64.32% (GPT-4.1 Nano, Nemotron 3.5 Lightning 30B) to 83.60% (Gemini 3.8 Flash) for round-1 strict success. It tested no open model under about 30B.
- **Run-to-run variation:** a system's score varies by 0.52 to 2.06 points across rounds. Report the mean of three trials with its standard deviation, and pass^3, before claiming a gap.
- **Contamination:** keep all 555 tasks, contracts and close paraphrases out of SFT data. Once a run's results have been inspected, treat it as development evidence.

## Full-suite plan with JarvisLabs Token Factory

Use `configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json`. LFM3 remains the agent. GLM-5.3 Flash plays the customer at low reasoning effort and grades semantic assertions at max effort through Token Factory. The live low-effort judge excluded three sales tasks. Max-effort replay returned valid verdicts on all six GLM semantic transcripts, giving 13/18 strict success with full coverage. Max effort also returned valid verdicts on all six semantic transcripts from the GPT-5 Mini sales run and agreed with five of six. Use a common simulator and judge configuration across checkpoint comparisons. [Sales experiment record](../experiments/2026-11-21-lfm3-1.7b-crm-agent-bench.md#jarvislabs-token-factory-sales-smoke-test)

1. Review the completed sales calibration. Both runs used the same 18 task IDs and paired seeds. Max-effort replay cleared all three judge infrastructure exclusions. Review the duplicate-lead verdict disagreement before adopting this configuration as the baseline for future checkpoint comparisons.
2. After review, resume the existing A30 and serve the pinned BF16 LFM3 revision with the same template, parsers, and limits. Run the harness from the Mac over a loopback SSH tunnel. Keep the JarvisLabs token in the shell environment. Check agent model and tool-call parsing, simulator turn and stop handling, and max-effort judge evidence validation before launch.
3. Run one trial per task across all nine domains, with three domain processes at a time. Use the default base seed of 20260918 and record the actual trial seeds. Monitor completed trials by domain, HTTP and judge errors, turn caps, and GPU utilization. If evidence validation or the provider starts failing repeatedly, preserve the partial run and diagnose the cause before retrying affected trials in a fresh directory.
4. Verify 555 unique domain/task pairs and reconcile infrastructure exclusions by reason. Save per-domain and overall strict success with scored and scheduled counts, outcome failures, latency, and usage. Archive the run manifest, raw traces, logs, hashes, and package versions. Pause the A30 after copying its logs.
5. If a repeatability estimate is needed, agree on a three-trial run with the same configuration and report variance and pass^3. Compare post-training checkpoints under that same simulator and judge.

Run after the sales review, with local port 18002 forwarded to the GPU endpoint:

```sh
.venv/bin/python scripts/crm_agent_bench.py run \
  --config configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json \
  --trials 1 --parallel 3 --agent-base-url http://127.0.0.1:18002/v1
```
