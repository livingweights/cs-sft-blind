# Benchmark Lab Snapshot (`slm-benchmark-lab` @ `9c95073`)

Verbatim documentation, research context, experiment logs, runner scripts, and pinned configs copied from sibling `../slm-benchmark-lab` (commit `9c95073`) so `cs-sft-blind` carries full upstream and historical context in one repository.

---

## Start Here

- **[`RESUME.md`](RESUME.md)** — Complete running log of the lab across BFCL V4, τ³-bench, CRM-Agent-Bench baselines, and early Cedarwisp v0 pilot findings.
- **[`AGENTS.md`](AGENTS.md)** — Standing evaluation protocol and anti-leak rules for the benchmark harness.
- **[`README.md`](README.md)** — Setup & quickstart for BFCL V4, τ³-bench, and CRM-Agent-Bench wrappers.
- **[`context/HANDOFF.md`](context/HANDOFF.md)** — Initial research handoff (`BFCL` V4 baseline notes and constraints).
- **[`context/WIKI_SNAPSHOT.md`](context/WIKI_SNAPSHOT.md)** — External benchmark comparison notes (`BFCL`, `τ³`, leaderboard context).

## Core Docs & Plans (`docs/`)

| File | Scope |
|---|---|
| [`docs/CRM_AGENT_BENCH.md`](docs/CRM_AGENT_BENCH.md) | CRM-Agent-Bench (`2.6.0` / dataset `1.5.0`, harness `fc9575cf`) runbook & Token Factory protocol |
| [`docs/CUSTOMER_SUPPORT_SFT_PLAN.md`](docs/CUSTOMER_SUPPORT_SFT_PLAN.md) | Original Cedarwisp v0 post-training spec (`mock_crm`, `diversity_gates`, Kimi K3.1 Pro audit, GLM wiring) |
| [`docs/POST_TRAINING_HARNESS.md`](docs/POST_TRAINING_HARNESS.md) | Reusable post-training study design & release gates |
| [`docs/BENCHMARK.md`](docs/BENCHMARK.md) | BFCL V4 suite structure and evaluator rules |
| [`docs/IMPROVEMENT_PLAN.md`](docs/IMPROVEMENT_PLAN.md) | Multi-suite baseline-then-improve sequence |
| [`docs/LOCAL_RUNBOOK.md`](docs/LOCAL_RUNBOOK.md) | Local inference endpoints & runner flags (`Ollama`, `MLX`, `vLLM`) |
| [`docs/VALIDATION.md`](docs/VALIDATION.md) | Harness installation & environment verification checks |
| [`enterprise/SPEC.md`](enterprise/SPEC.md) | Proposed private enterprise benchmark design |

## Experiment Logs (`experiments/` & `reports/`)

- [`experiments/2026-11-21-lfm3-1.7b-crm-agent-bench.md`](experiments/2026-11-21-lfm3-1.7b-crm-agent-bench.md) — Vanilla `LFM3-1.7B` sales smoke (`gpt-5-mini` `14/18` vs `glm-5.3-flash` calibration) + full 9-domain CRM-Agent-Bench baseline (`445/544` = `81.80%`, `58.20%` CS)
- [`experiments/2026-11-22-deepseek-v4.1-flash-crm-agent-bench.md`](experiments/2026-11-22-deepseek-v4.1-flash-crm-agent-bench.md) — `deepseek-v4.1-flash` 9-domain comparison (`467/547` = `85.37%` strict scored, `84.14%` 555-basis, `60.66%` CS)
- [`experiments/2026-11-22-crm-customer-support-failure-modes.md`](experiments/2026-11-22-crm-customer-support-failure-modes.md) — Initial failure-mode taxonomy driving the CS SFT effort
- [`experiments/2026-11-22-cs-sft-company-pilot.md`](experiments/2026-11-22-cs-sft-company-pilot.md) — Cedarwisp v0 company pilot (`150` dialogues), frontier judge audit (`Opus` / `Astra` / `Kimi`), and `89.7%` ROUGE-L duplication finding
- [`experiments/2026-11-21-lfm3-1.7b-vllm-a30-baseline.md`](experiments/2026-11-21-lfm3-1.7b-vllm-a30-baseline.md) & [`reports/2026-11-21-lfm3-1.7b-bfcl-v4-baseline.md`](reports/2026-11-21-lfm3-1.7b-bfcl-v4-baseline.md) — Vanilla `LFM3-1.7B` BFCL V4 baseline on JarvisLabs A30
- [`experiments/2026-11-21-lfm3-1.7b-tau3-text.md`](experiments/2026-11-21-lfm3-1.7b-tau3-text.md), [`experiments/2026-11-21-lfm2.5-1.2b-thinking-tau3-text.md`](experiments/2026-11-21-lfm2.5-1.2b-thinking-tau3-text.md), & [`experiments/2026-11-21-lfm3-tau3-banking-timeout-rerun.md`](experiments/2026-11-21-lfm3-tau3-banking-timeout-rerun.md) — τ³-bench baselines & banking timeout analysis

## Configs & Harness Scripts (`configs/` & `scripts/`)

- [`configs/`](configs/) — Pinned JSON configs for `vLLM A30 BF16`, `MLX`, `Ollama`, and `CRM-Agent-Bench` (`gpt-5-mini`, `glm-5.3-flash`, `deepseek-v4.1-flash`).
- [`scripts/`](scripts/) — Runner and analysis wrappers (`crm_agent_bench.py`, `crm_token_factory.py`, `calibrate_crm_judge.py`, `lab.py`, `tau3.py`, `screen_overlap.py`, `analysis/crm_cs_failures.py`, `analysis/crm_cs_failure_modes.py`).

> **Note on `runs/` links:** Some experiment markdown logs reference relative `../runs/...` trace paths that live locally in `../slm-benchmark-lab` and are omitted from GitHub due to raw log size. Structured CRM-Agent-Bench `summary.json`, `manifest.json`, and `scoreboard.json` live cleanly in [`../results/`](../results/scoreboard.json).
