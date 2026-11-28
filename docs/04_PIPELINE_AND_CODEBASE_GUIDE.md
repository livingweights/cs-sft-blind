# 04. End-to-End Pipeline & Codebase Guide

Complete architectural walkthrough of [`step0/`](../step0/), [`sft/`](../sft/), [`scripts/`](../scripts/), [`rca/`](../rca/), and [`tests/`](../tests/).

---

## 1. End-to-End Pipeline Architecture

```text
  Public Sources ──▶ sft.author ──▶ pack.json ──▶ scripts/budget_check.py (static + LFM3 smoke)
                                          │
                                          ▼
                   sft.tasks (catalog + scenarios + oracle + harder rungs)
                                          │
                                          ▼
                   sft.grid (pairwise persona/knob grid + balanced_grid)
                                          │
                                          ▼
             sft.pilot / sft.generate (live harness rollouts, rotated teachers,
                                       cross-family judge + turn-k repair)
                                          │
                                          ▼
           sft.select ──▶ sft.dedup ──▶ sft.leak_check (555 CRM tasks, IDs-only)
                                          │
                                          ▼
          sft.v2_step1 (v2 packs + v2_requests + vanilla LFM3 baseline tokens)
                                          │
                                          ▼
       sft.v2_step2 (<think> rewrite + programmatic/cross-family gates + export)
                                          │
                                          ▼
         step0.render / step0.vllm_check (Jinja + qwen3_coder token parity)
                                          │
                                          ▼
      sft.train (completion-only LoRA SFT) ──▶ sft.v2_step4_eval + rca/router_eval
```

---

## 2. Canonical Data Contracts

### A. Company Pack (`data/companies/<company_id>/pack.json`)
- Top-level keys (`PACK_KEYS` in [`sft/author.py`](../sft/author.py)): `company_id`, `name`, `industry`, `policy`, `agent`, `collections`, `tools`, `sample_records`.
- [`sft/pack.py`](../sft/pack.py) (`SynthEnv`) compiles each tool declaration dynamically into a typed Python function using `PARAM_TYPES` / enums and executes CRUD + search queries against `initial_state`.
- **Timeout Injection Fault Schema (`_faults`):** Scenarios testing tool timeouts must use `initial_state["_faults"] = {"<mutating_tool>": "timeout_not_committed" | "timeout_committed"}` (checked by oracle in [`sft/tasks.py`](../sft/tasks.py) & `sft/pack.py`).

### B. Training Row Schema (`rows_*.jsonl`, Step 0 Rendered)
Produced by [`step0/render.py`](../step0/render.py) and [`sft/v2_step2.py`](../sft/v2_step2.py) `export`:
- `row_id`, `seed_id` / `scenario_id`, `kind` (`"router"` or `"node"`), `node_name`, `company_id`, `difficulty` (`1`–`5`)
- `request`: `{"messages": [...], "tools": [...], "temperature": 0.0, "max_tokens": 2048 | 16384}`
- `response`: `{"content": str | null, "tool_calls": [{"id": ..., "name": ..., "arguments": {...}}]}`
- `reasoning`: rewritten `<think>` body
- `prompt_ids`, `completion_ids`: exact LFM3 token IDs (verified `mask`, `bos`, `prefix`, `gen_prompt`, `terminator`, `tokens` checks)
- [`sft/train.py`](../sft/train.py) (`build_example`) concatenates `prompt_ids + completion_ids` and masks `prompt_ids` with `-100` so loss applies strictly to reasoning + assistant response/tool calls.

---

## 3. Module Inventory

### `step0/` — Tokenization, Template & vLLM Parity Harness
| File | Responsibility |
|---|---|
| [`step0/fixtures.py`](../step0/fixtures.py) | Synthetic edge-case suite (quotes/Unicode escapes, multi-call completions, nullable params, router turns) |
| [`step0/record_seeds.py`](../step0/record_seeds.py) | Replays passing baseline retail traces deterministically (`ScriptedLLM`, `ScriptedUser`) into `seed_calls.jsonl` |
| [`step0/render.py`](../step0/render.py) | Renders requests/responses through LFM3's HF chat template into exact `prompt_ids` and `completion_ids` with integrity checks |
| [`step0/vllm_check.py`](../step0/vllm_check.py) | Verifies live `vllm==0.34.0` `/tokenize` parity and `qwen3_coder` round-trip tool parsing |
| [`step0/README.md`](../step0/README.md) | Step 0 design rationale |

### `sft/` — Core Synthetic Data & Training Pipeline
| Module | Responsibility |
|---|---|
| [`sft/common.py`](../sft/common.py) | Shared repo paths, JSON read/write helpers, CRM-Agent-Bench harness import setup |
| [`sft/llm.py`](../sft/llm.py) | Unified LLM client (`call_json`, `acall_json`), disk cache, fallback routing, limit/safeguard/404 detection, `data/usage.jsonl` logging |
| [`sft/author.py`](../sft/author.py) | Authors `pack.json` from real web sources with validation + cross-model review loops |
| [`sft/pack.py`](../sft/pack.py) | `SynthEnv` mock CRM engine, `validate_pack`, `prompt_budget_issues`, agent YAML generation |
| [`sft/personas.py`](../sft/personas.py) | Samples customer persona mood/writing style conditioned on `(disclosure, goal, pressure, outcome)` |
| [`sft/tasks.py`](../sft/tasks.py) | `build_catalog`, difficulty scoring, `write_scenario` with oracle validation (`_faults`, IDs, policy consistency), harder rungs |
| [`sft/grid.py`](../sft/grid.py) | Pairwise covering array (`pairwise`) & balanced difficulty/knob sampling (`balanced_grid`) |
| [`sft/smoke.py`](../sft/smoke.py) | Single-scenario, single-attempt end-to-end smoke generator for quick pack validation |
| [`sft/generate.py`](../sft/generate.py) | Live harness loop (`TeacherLLM` with schema + visible-evidence provenance checks, `judge_conversation` non-GLM cross-family judge, `ReplayThenLiveTeacher`/`UserSim` for turn-`k` repair) |
| [`sft/pilot.py`](../sft/pilot.py) | Orchestrates scenario writing + multi-teacher rollout generation + `summary.json` reporting per company |
| [`sft/rejudge.py`](../sft/rejudge.py) | Re-judges missing/all passing executions or runs turn-`k` prefix repair (`--repair-failed`) with rate-limit circuit breakers |
| [`sft/select.py`](../sft/select.py) | Picks best attempt(s) per scenario cleanly (`fewest unnecessary calls`, shortest balanced lengths) |
| [`sft/dedup.py`](../sft/dedup.py) | Exact hash + MinHash/LSH (`5`-word shingles, `Jaccard >= 0.70`) + TF-IDF embedding dedup + path & ladder caps |
| [`sft/leak_check.py`](../sft/leak_check.py) | Testing-side check against all `555` CRM-Agent-Bench tasks (13-word overlap, MinHash, embeddings, tool sequences); outputs IDs-only JSON |
| [`sft/student_filter.py`](../sft/student_filter.py) | Phase B vanilla LFM3 student difficulty filter with minimum per-level/task/outcome floors |
| [`sft/attempts.py`](../sft/attempts.py) | Attempt inspection & diagnostic summaries |
| [`sft/v2_step1.py`](../sft/v2_step1.py) | Builds shortened `V2_PACKS`, rebuilds requests (`v2_requests.jsonl`), measures vanilla LFM3 token/action baselines via vLLM |
| [`sft/v2_step2.py`](../sft/v2_step2.py) | `<think>` rewriter (`GLM-5.3-Flash` ↔ `DeepSeek-V4.1-Flash`), `compute_token_bounds`, programmatic & 6-axis cross-family gates, dataset exporter |
| [`sft/v2_step4_eval.py`](../sft/v2_step4_eval.py) | Local held-in eval slices (`router_273`, `node_40`) comparing vanilla vs SFT checkpoints |
| [`sft/train.py`](../sft/train.py) | Completion-only LoRA / full SFT trainer (`max_seq_len=16384`, `max_router_completion=2047`, `--save-half-epoch`, `--merge-out`) |

### `scripts/`, `rca/` & `tests/`
| File | Responsibility |
|---|---|
| [`scripts/fetch_hf_data.py`](../scripts/fetch_hf_data.py) | Lists & downloads the 9 heavy training JSONLs + Nov 25 snapshot archive from `livingweights/cs-sft-blind-synthetic` |
| [`scripts/budget_check.py`](../scripts/budget_check.py) | Static size/schema gate + opener generation + 20-call vanilla LFM3 smoke checks for all packs (`phaseA`) |
| [`scripts/pack_sheet.py`](../scripts/pack_sheet.py) | Generates `data/phaseA/REVIEW_SHEET.md` summarizing tools, policies, and budgets per company |
| [`scripts/calibrate_judge.py`](../scripts/calibrate_judge.py) | Runs fixed pass/violation calibration cases on `uk_home_broadband` to verify judge reliability |
| [`scripts/fetch_sources.py`](../scripts/fetch_sources.py) | Scrapes public company help-centre pages as grounded authoring references |
| [`scripts/render_attempts.py`](../scripts/render_attempts.py) | Renders kept attempts into human-readable markdown transcripts (`reasoning_review_examples.md`) |
| [`scripts/health_check.py`](../scripts/health_check.py) | Monitors `data/usage.jsonl`, log offsets, stalls, and GPU status during long runs |
| [`rca/load.py`](../rca/load.py) | Grades traces (`grade`, `fail_reasons`, `load`) across runs for bucket A–I classification |
| [`rca/router_eval.py`](../rca/router_eval.py) | Deterministic 125-task E6 CS first-turn router evaluator against a live vLLM endpoint (`main(url, out)`) |
| [`rca/run_subset.py`](../rca/run_subset.py) | Runs CRM-Agent-Bench on filtered task subsets (used for `E1`–`E5` and `never24_opus55`) |
| [`tests/`](../tests/) | 7 unittest/pytest suites (**33 tests**): `test_pack.py`, `test_repair_and_oracle.py`, `test_select_dedup.py`, `test_leak_check.py`, `test_step9_step11.py`, `test_v2_step1.py`, `test_v2_step2_step3.py` |

---

## 4. Exact CLI Commands

*(Run with `PY=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python`.)*

```sh
# Phase A: Author & validate a synthetic company pack
$PY -m sft.author --company-id <cid> --from-manifest
$PY scripts/budget_check.py static
$PY scripts/budget_check.py smoke --base-url http://127.0.0.1:8000/v1 --workers 8

# Phase B/C: Generate scenarios + multi-teacher rollouts + repair + select + dedup + leak check
$PY -m sft.pilot --company-id <cid> --target-scenarios 200 --max-harder 70 \
  --teachers jl:glm-5.3-flash jl:deepseek-v4.1-flash-1017 jl:gemma-4-31b-it
$PY -m sft.rejudge --repair-failed --company-id <cid> --max-repairs 2
$PY -m sft.select --attempts data/attempts --out data/select/selected.json
$PY -m sft.dedup --selected data/select/selected.json --out data/dedup/kept.json
$PY -m sft.leak_check --kept data/dedup/kept.json --benchmark-tasks <path/to/tasks>

# v2 / v3 Reasoning pipeline: Build requests, measure vanilla, rewrite <think>, export
$PY -m sft.v2_step1 build-packs
$PY -m sft.v2_step1 build-requests --kept data/dedup/kept.json
$PY -m sft.v2_step1 measure-vanilla --base-url http://127.0.0.1:8000/v1
$PY -m sft.v2_step2 rewrite --workers 12
$PY -m sft.v2_step2 export

# Train & evaluate
$PY -m sft.train --rows data/pilot/v2/rows_pilot_v2.jsonl --out runs/v3_run \
  --mode lora --order curriculum --epochs 1 --lr 2e-5 --save-half-epoch
$PY -m sft.v2_step4_eval run-local --label v3_ep1 --base-url http://127.0.0.1:8000/v1
$PY rca/run_subset.py --label e5_check --base-url http://127.0.0.1:8000/v1 --filter support_escalation_004_explicit_human_request
```
