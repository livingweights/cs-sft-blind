# Agent Onboarding & Operating Guide (`cs-sft-blind`)

Read this first before running code, editing data pipelines, or launching benchmarks.

---

## 1. Mission & Current Research State

We are post-training **`LiquidAI/LFM3-1.7B`** (BF16, pinned revision `1da06bec6a819da10b54c67e5c90972b46d81871`) via completion-only LoRA SFT to eliminate enterprise customer-support failure modes on **CRM-Agent-Bench (`2.6.0` / dataset `1.5.0`)** while preserving or improving performance across the other 8 enterprise domains.

### Where the project stands (`2026-11-26`)
1. **Best checkpoint so far (`Pilot v2.0 Epoch 1`, `64` steps, `1,020` rows / `920,550` tokens):**
   - **9-domain CRM-Agent-Bench:** **`83.06%`** (`451/543`) vs. Vanilla **`81.80%`** (`445/544`) — **+1.26 pp overall**, with **`+0.92 pp`** (`90.52%` vs `89.60%`) across the 7 non-CS, non-retail domains (**zero catastrophic forgetting**).
   - **`customer_support`:** **`59.84%`** (`73/122`) vs. Vanilla **`58.20%`** (`71/122`), and local `node_40` improved `+5` net (`25/40`, `62.5%` vs `50.0%` vanilla).
2. **Controlled regression (`v2.1 depth_floor` bloat):**
   - Adding mandatory `Role:` boilerplate headers and chronological Turn-1..N transcript replays inside `<think>` degraded CS to **`56.45%`** (`2co` Ep1) and **`54.10%`** (`4co` Ep1). See [`examples/v2_0_vs_v2_1_paired_think.md`](examples/v2_0_vs_v2_1_paired_think.md).
3. **Root-cause discovery (`2026-11-26`, blindness lifted on CS traces):**
   - **24 of 125 `customer_support` tasks failed in EVERY run** across Vanilla, Pilot SFT, and DeepSeek V4.1 Flash ([`rca/task_sets.json`](rca/task_sets.json) `"never"` list).
   - Running **`anthropic/claude-opus-5.5`** (`OpenRouter`, `$5.02`, `997,431` tokens) on those exact 24 tasks scored **`1 / 24` (`4.17%`)**: `0/11` escalation, `0/8` delegation, `0/3` submission, `1/2` triage. See [`rca/RCA.md`](rca/RCA.md) and [`examples/opus55_benchmark_bugs.md`](examples/opus55_benchmark_bugs.md).

### Blindness Protocol Going Forward
- `Pilot v2.0` and `v2.1` were built **100% benchmark-blind** (zero `customer_support` tasks/traces read during data design).
- On `2026-11-26`, blindness was intentionally lifted on `customer_support` traces strictly to diagnose whether ~60–64% was a model failure or a benchmark bug (`rca/RCA.md`).
- **Rule for `Data v3` and beyond:** Never copy benchmark prompts or `CUST-1001`/`CUST-1002` entities into training data (keep running [`sft/leak_check.py`](sft/leak_check.py) against all 555 tasks). On evaluation, **always report the untouched 125-task `customer_support` score** alongside any documented `CS-fixed` ablation.

---

## 2. Environment, Hardware & Pinned Configs

### Two-Repo & Two-Venv Layout
- **SFT & RCA repo:** `cs-sft-blind` (this repo). All historical benchmark lab docs (`RESUME.md`, `context/HANDOFF.md`, `experiments/`, `configs/`, `scripts/`) are also snapshotted locally under [`benchmark-lab/`](benchmark-lab/INDEX.md).
- **Parent benchmark harness directory:** `../slm-benchmark-lab` (or `$SLM_BENCHMARK_LAB`), which holds the git-ignored upstream `salesforce-misc/crm-agent-bench` clone pinned at `fc9575cf9bda085aa1f66d920fea944588005964`.
- **Harness / local SFT / pytest Python (`3.12`):** Always use `../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python` (and `pytest` in that venv). Do **not** mix `slm-benchmark-lab/.venv` (Python 3.11 BFCL venv) with `third_party/crm-agent-bench/.venv`.
- **GPU inference & training Python:** `/home/vllm-venv` on the **JarvisLabs A30 (`24 GB` VRAM A30 GPU host)**.

### Pinned Serving & Protocol Settings (Do Not Drift)
- **Model & revision:** `LiquidAI/LFM3-1.7B` @ `1da06bec6a819da10b54c67e5c90972b46d81871` (`bfloat16`, unquantized safetensors).
- **vLLM version & flags** ([`results/configs/lfm3-1.7b-vllm-a30-bf16.json`](results/configs/lfm3-1.7b-vllm-a30-bf16.json)):
  ```sh
  vllm serve LiquidAI/LFM3-1.7B \
    --revision 1da06bec6a819da10b54c67e5c90972b46d81871 \
    --trust-remote-code --reasoning-parser qwen3 \
    --enable-auto-tool-choice --tool-call-parser qwen3_coder \
    --max-model-len 65536 --gpu-memory-utilization 0.85 \
    --dtype bfloat16 --seed 0
  ```
- **CRM-Agent-Bench protocol** ([`results/configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json`](results/configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json)):
  - Agent: `temperature=0.0`, `LLM_MAX_TOKENS=16384`, `AGENT_STEP_TIMEOUT=240`, `MAX_TURNS=30`, `TASK_TIMEOUT=1200`.
  - Simulator: `glm-5.3-flash` (`effort=low`); Semantic Judge: `glm-5.3-flash` (`effort=max`).
  - **Reasoning is NOT replayed across turns** (vLLM parses `<think>...</think>` into `reasoning_content`; inter-turn history in the harness is text-only).

---

## 3. Ten Rules / Anti-Patterns (Learned the Hard Way — DO NOT REPEAT)

1. **DO NOT enforce Turn-1..Turn-N transcript replay or `Role:` boilerplate in `<think>` (`depth_floor`).**
   `v2.1` bloated node `<think>` targets (`565 -> 796` median words), causing `4co Ep1` to emit `95%` `"Role:"` headers and `70%` Turn-1 replays at inference (`519` words vs `280.5`), dropping CS from `59.84%` to `54.10%` (`56.45%` on identical `2co`). Keep `<think>` concise and state-focused like `v2.0`.
2. **DO NOT strip `<think>` down to 1-sentence flat summaries.**
   `phase2_v1` (`144,938` supervised tokens/epoch, `lr=1e-4`, `2` epochs) crashed CS from `58.20%` down to **`40.65%`**.
3. **DO NOT train at `lr=1e-4` or run multi-epoch without gating.**
   `lr=2e-5` cosine + `1` epoch (`Pilot v2.0 Ep 1`, `64` steps) outperformed `Ep 2` (`59.84%` vs `56.56%`) because extra optimizer steps regressed router accuracy (`net -7 -> -10`, prose stops `15 -> 18`).
4. **DO NOT let router `<think>` targets exceed ~`450` tokens.**
   Router completions cap at `2047`/`2048` (`sft/train.py`, `sft/v2_step1.py`). Bloated router `<think>` hits `length_no_tool` (`5` in `v2.0` Ep1, `6` in `v2.1` `4co` Ep1) or emits prose (`15 -> 23` `normal_stop_prose_no_tool`). Always keep `NODE_MAX_TOKENS=16384` for nodes while capping router `<think>` around `350–450` tokens.
5. **DO NOT run a full benchmark before running the 3-minute E6 router gate.**
   [`rca/router_eval.py`](rca/router_eval.py) evaluates all 125 first CS messages deterministically in ~3 minutes. Check router exact/prose/length regressions there before spending GPU hours on full 9-domain evals.
6. **DO NOT skip Step 0 token-ID & vLLM parity checks.**
   Run [`step0/render.py`](step0/render.py) and [`step0/vllm_check.py`](step0/vllm_check.py) whenever changing chat templates, target formatting, or loss masking (`-100` on prompt tokens). Zero truncation (`rows_dropped=0` at `max_seq_len=16384`).
7. **DO NOT use weak or mismatched models as SFT judges (`qwen-3.8-27b-fp8`, `nemotron-3.5`, or `glm-5.3` low-effort).**
   Qwen missed fabricated lock claims caught by Opus/Astra/Kimi; Nemotron hallucinated; GLM low-effort failed exact-quote JSON validation on `3/18` sales tasks. Always pair teachers with cross-family judges (and **never** use GLM as the SFT conversation judge per [`sft/generate.py`](sft/generate.py)).
8. **DO NOT author or edit company packs without `budget_check.py` + oracle validation.**
   Keep packs in short v2 layout (`465–542` char system prompts), validate `_faults` keys against `sft/pack.py` (`VALID_FAULT_MODES = ("timeout_not_committed", "timeout_committed")`), and check vanilla LFM3 smoke before scaling scenarios.
9. **DO NOT ignore stochasticity or benchmark bugs when comparing checkpoints.**
   DeepSeek V4.1 Flash Run 1 vs Run 2 agreed on only `90%` of shared CS tasks (`19` tasks flip run-to-run; [`rca/sets.json`](rca/sets.json)). And `24` CS tasks fail universally across frontier models. Compare on `rca/RCA.md` slices + held-back dev (`ca_vet_clinics`, `au_hotel_group`).
10. **DO NOT launch multi-hour runs inside an interactive shell command or commit heavy files.**
    Always use `start_new_session=True` / detached `nohup`, verify process liveness with `ps`, monitor `data/usage.jsonl` via `scripts/health_check.py`, and keep `*.safetensors` + >`50 MB` JSONLs out of git (heavy data goes on `livingweights/cs-sft-blind-synthetic` on HF).

---

## 4. Quick Verification & Common Commands

```sh
PY=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python
PYTEST=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/pytest

# 1. Run unit tests (33 tests across pack, oracle, repair, select/dedup, leak_check, v2 gates, train)
$PYTEST tests/ -q

# 2. List & download heavy training JSONLs from private HF dataset repo
$PY scripts/fetch_hf_data.py --list
$PY scripts/fetch_hf_data.py --all-exports

# 3. Verify pack static budgets across all 14 companies
$PY scripts/budget_check.py static

# 4. Build v2 packs & requests, then train (on GPU with vllm/torch env)
$PY -m sft.v2_step1 build-packs
$PY -m sft.train --rows data/pilot/v2/rows_pilot_v2.jsonl --out runs/sft_out --epochs 1 --lr 2e-5 --save-half-epoch

# 5. Fast E6 deterministic router gate against live vLLM server
$PY rca/router_eval.py http://127.0.0.1:8000/v1 /tmp/e6_router.json
```

Read next: [`docs/01_EXECUTIVE_HANDOFF.md`](docs/01_EXECUTIVE_HANDOFF.md) · [`docs/03_KEY_LEARNINGS_AND_FAILURE_MODES.md`](docs/03_KEY_LEARNINGS_AND_FAILURE_MODES.md) · [`docs/06_NEXT_STEPS_FOR_BHAGWAT.md`](docs/06_NEXT_STEPS_FOR_BHAGWAT.md) · [`benchmark-lab/INDEX.md`](benchmark-lab/INDEX.md)
