# `cs-sft-blind`: Benchmark-Blind Customer Support SFT on LFM3-1.7B

End-to-end synthetic environment generation, multi-teacher trajectory synthesis, cross-family verification, `<think>` rewriting, LoRA SFT, and root-cause analysis (RCA) for **`LiquidAI/LFM3-1.7B`** on **CRM-Agent-Bench (`customer_support` + 8 retention domains)**.

- **Training Data & Reproducibility:** All 14 synthetic company packs, scenario specs, benchmark summaries, leak checks, RCA traces, curated paired examples ([`examples/`](examples/)), and full pipeline code are included in this repo. Heavy >50 MB rendered training JSONLs (`data/pilot/*/rows*.jsonl`) live in `livingweights/cs-sft-blind-synthetic` on Hugging Face (private; fetchable via [`scripts/fetch_hf_data.py`](scripts/fetch_hf_data.py)) and can also be regenerated from the included company packs and pipeline scripts.
- **Agent Onboarding Guide:** [`AGENTS.md`](AGENTS.md)
- **Pinned Base Model:** `LiquidAI/LFM3-1.7B` @ `1da06bec6a819da10b54c67e5c90972b46d81871` (`bf16`, `vllm==0.34.0`)

---

## Headline Scoreboard (`CRM-Agent-Bench`, `temperature=0.0`, `glm-5.3-flash` sim/judge)

| Run / Checkpoint | `customer_support` | All 9 Domains | Local `router_273` (exact / eff) | Local `node_40` (net vs van) | Notes |
|---|---:|---:|---:|---:|---|
| **Vanilla LFM3-1.7B** | **58.20%** (`71/122`) | **81.80%** (`445/544`) | `75.5%` / `75.8%` | `50.0%` (`20/40`) | `4` prose, `2` len cutoffs |
| **DeepSeek V4.1 Flash (Run 1)** | **60.66%** (`74/122`) | — | — | — | CS standalone rerun |
| **DeepSeek V4.1 Flash (Run 2)** | **63.64%** (`63/99`) | **87.02%** (`456/524`) | — | — | Hung after CS task 99 |
| **Phase-2 LoRA v1** (`lr=1e-4`, 2 ep) | **40.65%** (`50/123`) | — | — | — | Flat 1-sentence `<think>` collapse |
| **Pilot v2.0 Ep 1** (`lr=2e-5`, 64 st) | **59.84%** (`73/122`) | **83.06%** (`451/543`) | `72.9%` / `75.8%` | `62.5%` (`+7/-2 = +5`) | **Best checkpoint.** `+0.92 pp` on 7 unseen domains |
| **Pilot v2.0 Ep 2** (`128` st) | **56.56%** (`69/122`) | — | `71.8%` / `75.1%` | `75.0%` (`+10/-0 = +10`) | Router regressed (`18` prose) |
| **4-co v2.1 Ep 0.5** (`101` st) | **51.24%** (`62/121`) | — | `71.4%` / `72.2%` | `70.0%` (`+8/-0 = +8`) | Turn-1 replay bloat hurt router |
| **4-co v2.1 Ep 1** (`202` st) | **54.10%** (`66/122`) | — | `68.1%` / `72.2%` | `70.0%` (`+10/-2 = +8`) | `29/273` router failures (`23` prose, `6` len) |
| **2-co v2.1 Ep 1** (`64` st isolation) | **56.45%** (`70/124`) | — | `74.7%` / `76.2%` | `60.0%` (`+5/-1 = +4`) | Clean A/B vs v2.0 proves `v2.1` format hurt `-3.4 pp` |
| **Claude Opus 5.5 on 24 `never` tasks** | **4.17%** (`1/24`) | — | `23/79` (`29.1%`) prose | — | Proves upstream CS tasks contain structural bugs |

Full machine-readable ledger: [`results/scoreboard.json`](results/scoreboard.json).

---

## Key Insights in Three Bullets

1. **Good SFT improves BOTH CS and unseen domains when `<think>` matches LFM3's distribution:** `Pilot v2.0 Ep 1` (`1,020` concise evidence-grounded rows, `lr=2e-5`, `1` epoch) beat vanilla on CS (`+1.64 pp`), on 9-domain total (`+1.26 pp`), and across all 7 unrelated unseen domains (`90.52%` vs `89.60%`).
2. **Verbose transcript-replay `<think>` (`v2.1`) hurts despite looking better offline:** Adding mandatory `Role:` boilerplate and `Turn 1..N` replays pushed training target node medians up `+41%` (`565 -> 796` words) and inference lengths up `+85%` (`280.5 -> 519.0` words), causing `2co v2.1` to trail `2co v2.0` (`56.45%` vs `59.84%`) and `4co Ep 1` to hit `23` router prose stops + `6` router length cutoffs.
3. **Why CS tops out around ~60–64% (`RCA` + Opus `1/24`):** Of the 125 `customer_support` tasks, **24 failed in every single run** across LFM3 and DeepSeek. Testing **`anthropic/claude-opus-5.5`** on those 24 yielded **`1/24` (`4.17%`)** because of upstream benchmark defects: contradictory escalation rules (`0/11`), ambiguous routers (`14/23` Opus fails), a split customer database (`fetch_customer` vs `fetch_account_data`), generic stubs triggering 31-turn loops, and blanket `forbidden_actions: ["create_case"]`.

---

## Documentation Map (`docs/`)

| Document | Audience & Purpose |
|---|---|
| [`AGENTS.md`](AGENTS.md) | **Start here for coding agents** — environment, pinned configs, 10 anti-patterns, commands |
| [`docs/01_EXECUTIVE_HANDOFF.md`](docs/01_EXECUTIVE_HANDOFF.md) | Chronological story (Nov 19–26), `slm-benchmark-lab` context, spend ledger, GPU & weights status |
| [`docs/02_EXPERIMENT_RESULTS_AND_SCORES.md`](docs/02_EXPERIMENT_RESULTS_AND_SCORES.md) | Every benchmark table, local slice, training config, judge parity check, and E1–E6 RCA result |
| [`docs/03_KEY_LEARNINGS_AND_FAILURE_MODES.md`](docs/03_KEY_LEARNINGS_AND_FAILURE_MODES.md) | Deep synthesis: `<think>` bloat vs density, SFT dynamics, diversity, and upstream CS bugs |
| [`docs/04_PIPELINE_AND_CODEBASE_GUIDE.md`](docs/04_PIPELINE_AND_CODEBASE_GUIDE.md) | Architecture diagram, module-by-module guide (`step0/`, `sft/`, `scripts/`, `rca/`, `tests/`), CLIs |
| [`docs/05_DATA_AND_HUGGINGFACE_INVENTORY.md`](docs/05_DATA_AND_HUGGINGFACE_INVENTORY.md) | 14-company roster, GitHub vs Hugging Face inventory, LoRA weights note |
| [`docs/06_NEXT_STEPS_FOR_BHAGWAT.md`](docs/06_NEXT_STEPS_FOR_BHAGWAT.md) | Roadmap & priority playbook (`P5` E6 gate -> `P1/P4` CS-fixed slice -> Data `v3` concise `<think>`) |
| [`benchmark-lab/INDEX.md`](benchmark-lab/INDEX.md) | Full `slm-benchmark-lab` snapshot (`RESUME.md`, `context/HANDOFF.md`, `experiments/`, `docs/`, configs, runner scripts) |

Curated concrete examples live in [`examples/`](examples/):
- [`examples/v2_0_vs_v2_1_paired_think.md`](examples/v2_0_vs_v2_1_paired_think.md) + paired JSONLs [`sample_rows_v2_0.jsonl`](examples/sample_rows_v2_0.jsonl) / [`sample_rows_v2_1.jsonl`](examples/sample_rows_v2_1.jsonl)
- [`examples/opus55_benchmark_bugs.md`](examples/opus55_benchmark_bugs.md) — 4 verbatim failure walkthroughs + 1 pass from Opus 5.5 on the 24 `never` tasks

---

## Quickstart

### 1. Standalone Setup

```sh
# Clone the pinned upstream CRM-Agent-Bench harness (Apache-2.0) alongside this repo
mkdir -p ../slm-benchmark-lab/third_party
git clone https://github.com/salesforce-misc/crm-agent-bench.git ../slm-benchmark-lab/third_party/crm-agent-bench
git -C ../slm-benchmark-lab/third_party/crm-agent-bench checkout fc9575cf9bda085aa1f66d920fea944588005964

# Install harness + dev/test dependencies into its Python 3.12 virtualenv
uv venv --python 3.12 ../slm-benchmark-lab/third_party/crm-agent-bench/.venv
uv pip install --python ../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python \
  -e "../slm-benchmark-lab/third_party/crm-agent-bench[dev]" -r requirements.txt

# Configure API keys via environment variables (never commit .env)
cp .env.example .env
```

### 2. Verify Tests & Static Checks

```sh
PY=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python
PYTEST=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/pytest

# Verify all unit tests pass (33/33)
$PYTEST tests/ -q

# Verify synthetic pack schemas & static budgets across all 14 companies
$PY scripts/budget_check.py static

# Optional: inspect & download archived JSONLs from Hugging Face (when authorized)
$PY scripts/fetch_hf_data.py --list
$PY scripts/fetch_hf_data.py --all-exports
```

## Directory Layout

```text
.
├── AGENTS.md                 # Coding-agent onboarding & hard-won rules
├── README.md                 # Human project entry point
├── PLAN.md                   # Original benchmark-blind SFT architecture plan
├── PLAN_CRITIQUE.md          # Early risk/design critique
├── SCALE_PLAN.md             # 12-company + 2-dev scale-up & v2.1 design
├── docs/                     # 6-part handoff & synthesis documentation (01–06)
├── benchmark-lab/            # Snapshot of ../slm-benchmark-lab docs, context, experiments, configs & runner scripts
├── examples/                 # Paired v2.0 vs v2.1 targets & Opus 5.5 bug walkthroughs
├── results/                  # Pinned configs, 10 benchmark run summaries, scoreboard.json
├── rca/                      # Post-blindness RCA (RCA.md, E1–E6 diagnostics, Opus 24-task traces)
├── data/
│   ├── companies/            # 14 synthetic companies (12 train + 2 dev) + manifests & packs
│   ├── phaseA/               # Static budget & LFM3 smoke checks for all 14 packs
│   ├── scenarios/            # Generated oracle-validated scenarios (plus pilot & scale-up)
│   └── pilot/                # Compact summaries, leak checks, training & eval metrics (JSONLs on HF)
├── step0/                    # Tokenizer, Jinja chat-template, completion mask & vLLM parity harness
├── sft/                      # End-to-end synthetic pipeline (author -> filter -> v2 rewrite -> train)
├── scripts/                  # HF downloader, health check, budget checks, judge calibration
└── tests/                    # 33 fast unit tests across all pipeline stages
```

---

## License & Attribution

- **This repository:** Licensed under the [Apache License 2.0](LICENSE).
- **Upstream evaluation harness & benchmarks:** Built to evaluate against [`salesforce-misc/crm-agent-bench`](https://github.com/salesforce-misc/crm-agent-bench) (Apache-2.0, pinned commit `fc9575cf9bda085aa1f66d920fea944588005964`) and [Berkeley Function Calling Leaderboard (BFCL)](https://github.com/ShishirPatil/gorilla) (Apache-2.0).
- **Base model:** Evaluates and post-trains [`LiquidAI/LFM3-1.7B`](https://huggingface.co/LiquidAI/LFM3-1.7B) (pinned revision `1da06bec6a819da10b54c67e5c90972b46d81871`).
