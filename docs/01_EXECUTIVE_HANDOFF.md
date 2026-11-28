# 01. Executive Handoff & Context (`slm-benchmark-lab` + `cs-sft-blind`)

---

## 1. What `slm-benchmark-lab` Is (and Why Both Repos Exist)

Before `cs-sft-blind` existed, all baseline evaluations lived in the sibling directory **`../slm-benchmark-lab`**. Understanding how the two workspaces relate avoids hunting for missing configs or harness code:

| Aspect | `../slm-benchmark-lab` (Eval Harness & Baselines) | `cs-sft-blind` (This Repo — SFT Data, Training & CS RCA) |
|---|---|---|
| **Role** | Multi-suite evaluation harness (**BFCL V4**, **τ³-bench**, **CRM-Agent-Bench**) + early Cedarwisp v0 post-training design docs | Benchmark-blind synthetic CS environment synthesis, multi-teacher trajectory curation, `<think>` rewriting, LoRA SFT, and CS RCA |
| **Upstream Harness** | Clones `salesforce-misc/crm-agent-bench` pinned at `fc9575cf9bda085aa1f66d920fea944588005964` into `third_party/crm-agent-bench/` with its Python 3.12 `.venv` | Imports `../slm-benchmark-lab/third_party/crm-agent-bench` at runtime (see `sft/common.py`) and uses its `.venv/bin/python` for tests and rollouts |
| **Key Early Context** | Holds LFM3 BFCL V4 baseline (`87.02` non-live / `80.38` live / `62.87` multi-turn / `54.84` memory), τ³-bench (`240/375` vs `12/97` banking), CRM-Agent-Bench Vanilla & DeepSeek baselines, and Cedarwisp v0 pilot lessons | Snapshotted in full (docs, `context/`, `experiments/`, `reports/`, `configs/`, `scripts/`) under [`benchmark-lab/`](../benchmark-lab/INDEX.md), plus 10 CRM-Agent-Bench `summary.json`/`manifest.json` artifacts in [`results/`](../results/) so **`cs-sft-blind` is self-contained** |

### Key `slm-benchmark-lab` Learnings Snapshotted in [`benchmark-lab/`](../benchmark-lab/INDEX.md)
From [`RESUME.md`](../benchmark-lab/RESUME.md), [`experiments/2026-11-22-crm-customer-support-failure-modes.md`](../benchmark-lab/experiments/2026-11-22-crm-customer-support-failure-modes.md), and [`experiments/2026-11-22-cs-sft-company-pilot.md`](../benchmark-lab/experiments/2026-11-22-cs-sft-company-pilot.md):
1. **Why CRM-Agent-Bench `customer_support` became our focus:** Across all 9 CRM domains, Vanilla `LFM3-1.7B` scored `77.78%–92.68%` on 8 domains but only **`58.20%`** on `customer_support`. Even frontier `deepseek-v4.1-flash` scored `60.66%–63.64%` on CS while averaging `87.02%` overall (`84.14%` on the 555 basis, tied with Gemini 3.8 Flash's `83.60%` #1 leaderboard score).
2. **Sales simulator/judge calibration (`18` tasks):** Switching simulator + judge from OpenRouter `gpt-5-mini` to JarvisLabs Token Factory `glm-5.3-flash` initially failed 3/18 semantic verdicts under `effort="low"` (JSON exact-quote violations). Replaying with `JUDGE_LLM_REASONING_EFFORT="max"` restored `100%` coverage and agreed with GPT-5 Mini on `5/6` semantic verdicts.
3. **Cedarwisp v0 pilot (`150` dialogues, `548` completions) & Diversity Crisis:** Running `compare_frontier_models.py` showed GPT-6.2 Astra (`10/12` replay pass, `10/10` judge score 2) and Claude Opus 5.5 (`12/12`) caught unsupported account-lock claims from Nemotron `3.5` that Qwen `3.8 27B` accepted. An autonomous `moonshotai/kimi-k3.1-pro` (`effort="high"`, `$0.360`) audit rejected `4/4` injected negative controls and matched Astra on `46/48` accept/reject verdicts, while `diversity_gates.py` uncovered **`89.7%`** assistant near-duplicates and **`92.7%`** `"anything else"` closers — directly driving our switch to pairwise persona grids (`sft/grid.py`), `glm-5.3-flash` / `deepseek-v4.1-flash` / `gemma-4-31b-it` teacher rotation, MinHash + embedding dedup (`sft/dedup.py`), and cross-family non-GLM judging (`sft/generate.py`).

---

## 2. Chronological Project Timeline (`2026-11-21` to `2026-11-26`)

1. **Baselines (`2026-11-21` – `2026-11-22`):**
   Pinned `LFM3-1.7B` (`vllm==0.34.0`, `qwen3_coder`, `qwen3` reasoning parser) scored `81.80%` overall (`58.20%` CS) on CRM-Agent-Bench; DeepSeek V4.1 Flash scored `60.66%–63.64%` on CS (`87.02%` 9-domain partial).
2. **Step 0 Parity (`step0/`):**
   Verified byte-identical Jinja chat template tokenization, `-100` completion-only loss masking, `</think>` boundary parsing, and vLLM `qwen3_coder` round-trip extraction via [`step0/render.py`](../step0/render.py) and [`step0/vllm_check.py`](../step0/vllm_check.py).
3. **Phase 1 / `phase2_v1` LoRA (`2026-11-23` — Negative Result):**
   Trained `1,030` rows (`144,938` supervised tokens/epoch, short 1-sentence `<think>`) for `2` epochs / `130` steps at `lr=1e-4`. Smoke scored `5/8`, but full CS collapsed to **`40.65%` (`50/123`)**. Lesson: compressing `<think>` destroys LFM3's reasoning distribution, and `lr=1e-4` overfits fast.
4. **Pilot v2.0 (`2026-11-24` — Current Best):**
   Shortened company packs (`V2_PACKS`) and rewrote `<think>` targets via `glm-5.3-flash` / `deepseek-v4.1-flash` at `effort="max"` around Vanilla LFM3's native style (`920,550` tokens/epoch across `1,020` rows from `uk_home_broadband` & `in_mobile_telecom`, `69` kept attempts). Trained at `lr=2e-5` cosine:
   - **Epoch 1 (`64` steps):** CS **`59.84%` (`73/122`)**, 9-domain **`83.06%` (`451/543`)**, `+0.92 pp` across the 7 unseen non-retail domains (`296/327 = 90.52%` vs `293/327 = 89.60%` vanilla).
   - **Epoch 2 (`128` steps):** `node_40` climbed `62.5% -> 75.0%` (`+10/-0` vs vanilla), but router drifted (`net -7 -> -10`, `18` prose stops), pulling CS down to **`56.56%` (`69/122`)**.
5. **Scale-Up Phase A (`2026-11-25`):**
   Authored `10` new training companies + `2` held-back dev companies (`ca_vet_clinics`, `au_hotel_group`) directly in concise v2 format (`465–542` char system prompts). Static checks (`0` budget/format errors) and LFM3 smoke passed across all 14 companies ([`data/phaseA/smoke_report.json`](../data/phaseA/smoke_report.json)).
6. **Phase B + Pilot `v2.1` Experiment (`2026-11-25` – `2026-11-26`):**
   Generated `uk_energy_supplier` (`175` scenarios -> `60` deduped kept attempts) and `sg_ride_hailing` (`200` scenarios -> `122` deduped kept attempts). Upgraded `sft/v2_step2.py` to `v2.1` (`depth_floor`, mandatory `Role:` header, Turn-1..N chronological replay, and 3-step gates). Combined 4 companies (`3,232` rows, `3.59M` tokens/ep) and ran an isolated `2co v2.1` control (`1,019` rows, `1.19M` tokens/ep):
   - `4co v2.1` Ep 0.5 (`101` steps): **`51.24%`**; `4co v2.1` Ep 1 (`202` steps): **`54.10%`** (`29/273` router prose/length failures, `70%` Turn-1 replay at inference).
   - `2co v2.1` Ep 1 (`64` steps): **`56.45%`** (`70/124`) vs `2co v2.0` (`59.84%`) — proving the `v2.1` verbose replay style itself caused the drop.
7. **Post-Blindness RCA & Frontier Stress Test (`2026-11-26`):**
   Lifted blindness on CS traces ([`rca/RCA.md`](../rca/RCA.md)). Identified **24 tasks that failed in 100% of runs (`never`)** and **19 tasks that flipped stochastically between identical DeepSeek runs (`10%`)**. Ran `anthropic/claude-opus-5.5` on the 24 `never` tasks: **`1/24` (`4.17%`)**, confirming structural benchmark defects cap untouched CS around ~`60–65%`.

---

## 3. Infrastructure, Spend Ledger & Artifact Locations

### API Spend & Usage Ledger (Observed)
- **`data/usage.jsonl` (pipeline local ledger, JarvisLabs + subscriptions):**
  `46,852` logged calls (`40,685` succeeded) across data synthesis, judging, and v2/v2.1 rewriting:
  - `jl:deepseek-v4.1-flash-1017`: `18,763` calls (`112,777,780` tokens)
  - `jl:glm-5.3-flash`: `16,034` calls (`56,181,816` tokens)
  - `jl:gemma-4-31b-it`: `7,566` calls (`29,502,885` tokens)
  - `jl:glm-5.3`: `2,864` calls (`19,872,593` tokens)
  - `codex:gpt-6.1-terra`: `1,097` calls (subscription CLI)
  - `claude:claude-opus-5-5`: `325` calls (subscription CLI)
  - `jl:qwen-3.8-27b-fp8`: `185` calls (`1,599,419` tokens)
  - `jl:nemotron-3.5-super-vl-120b-a12b-nvfp4`: `16` calls (`275,855` tokens)
  - `claude:claude-sonnet-5-5`: `2` calls (subscription CLI)
- **OpenRouter (direct spend, outside `data/usage.jsonl`):**
  - `never24_opus55` (`anthropic/claude-opus-5.5` on 24 CS tasks): **`$5.0194`** (`997,431` tokens across `224` API calls).
  - Earlier `slm-benchmark-lab` Kimi K3.1 Pro high-effort audit (`50` pilot cases): `$0.360` + GPT-5 Mini sales smoke (`18` tasks). *(Note: OpenRouter was capped at `$10` total in `PLAN.md`.)*

### Compute & Model Weights Status
- **GPU Compute (JarvisLabs A30, `24 GB` VRAM):** Used for vLLM serving and LoRA SFT (`/home/vllm-venv`, local HF cache); trained adapters are reproducible from the dataset and `sft/train.py`.
- **Hugging Face Dataset Repo (`livingweights/cs-sft-blind-synthetic`, private):** Holds all heavy JSONL training exports + the Nov 25 snapshot archive (`archives/generated-artifacts-2026-11-25.tar.gz`). **No LoRA weights have been pushed to HF or GitHub.** Re-training `Pilot v2.0 Ep 1` from the HF dataset takes ~18 minutes (`64` steps) on the A30.
