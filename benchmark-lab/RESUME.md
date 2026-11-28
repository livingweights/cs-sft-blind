# Resume here

## Objective

Benchmark SLMs on tool use and enterprise agent tasks (BFCL V4, τ³-bench, CRM-Agent-Bench), diagnose failures, and show that post-training improves enterprise performance while preserving general tool use. CRM-Agent-Bench is the first-customer benchmark.

Project renamed from `bfcl-slm-lab` to `slm-benchmark-lab` on 2026-11-21. The compatibility symlink was removed after the τ³ banking rerun finished and the three venvs were repointed to the new path.

## CRM-Agent-Bench (full nine-domain baseline complete)

- Harness pinned at `fc9575cf` in `third_party/crm-agent-bench` (git-ignored), with its own Python 3.12 `.venv` installed from `uv.lock`.
- Config: `configs/crm-agent-bench-lfm3-1.7b.json`. The agent is LFM3-1.7B on vLLM. The user simulator and judge are gpt-5-mini through OpenRouter, the paper's fixed instruments.
- Wrapper: `scripts/crm_agent_bench.py plan|preflight|run|summarize`. Runbook: `docs/CRM_AGENT_BENCH.md`. Record: `experiments/2026-11-21-lfm3-1.7b-crm-agent-bench.md`.
- The GPT-5 Mini sales smoke test scored 14/18 (77.78%) strict success, with zero infrastructure exclusions and zero timeouts. Artifacts are in `runs/crm-agent-bench/20261121T123639Z-lfm3-1.7b-vanilla`. This condition requires `OPENROUTER_API_KEY` and a running vLLM endpoint.
- The matched Token Factory smoke test used GLM-5.3 Flash for the simulator and judge. Its live low-effort judge scored 10/15 and excluded three trials. Max-effort semantic replay scored 13/18 with all trials covered. The max-effort judge agreed with GPT-5 Mini on five of six fixed transcripts. Record and per-task comparison are in `runs/crm-agent-bench/20261121T132410Z-lfm3-1.7b-glm-5.3-flash`. The full-suite plan uses a low-effort simulator and max-effort judge via `JARVISLABS_API_KEY`.
- 2026-11-21 full run (1 trial, 9 domains in parallel): 445/544 scored (81.80% strict), 11/555 excluded for GLM judge/simulator errors. Customer support is the weak domain at 58.20% (escalation 3/22, delegation 0/10, mostly missing required tool calls); other domains are 77.78% to 92.68%. Run: `runs/crm-agent-bench/20261121T141326Z-lfm3-1.7b-glm-5.3-flash-max-judge` (force-added to git). Next: review the customer support `ACTIONS_MISS` traces.
- 2026-11-22 DeepSeek V4.1 Flash comparison (Token Factory API, no GPU, same GLM simulator/judge protocol): 467/547 scored (85.37%), 84.14% on the 555 basis, which would be 1st of 18 on the public leaderboard (Gemini 3.8 Flash 83.60). LFM3 is 80.18% (10th). Customer support was rerun after the first process hung at task 100 and died. Record: `experiments/2026-11-22-deepseek-v4.1-flash-crm-agent-bench.md`. Launch long runs with `start_new_session=True` so they survive the agent session.

## Current state

- Project created 2026-11-19 under the fine-tuning/model-research category.
- Python 3.11 environment and pinned BFCL evaluator installed.
- Read context/HANDOFF.md for prior decisions, sources and score caveats.
- Local config targets `lfm3-omni:latest` on Ollama port 11434. This is an installed plumbing candidate, not the final training model.
- No training checkpoint exists. See docs/VALIDATION.md for the exact setup checks completed.
- 2026-11-21: vanilla LFM3-1.7B baseline complete on a JarvisLabs A30 with vllm 0.34.0 (configs/lfm3-1.7b-vllm-a30-bf16.json). Non-live AST 87.02, live 80.38, multi-turn 62.87, memory 54.84. Web search was not run (needs SERPAPI_API_KEY). Overall lower bound with web search = 0 is 55.07. Full record: experiments/2026-11-21-lfm3-1.7b-vllm-a30-baseline.md.
- 2026-11-21: τ³-bench v1.0.1 text results are 240/375 for LFM3-1.7B and 35/375 for LFM2.5-1.2B-Thinking under the Qwen simulator setup. Reports are in `experiments/2026-11-21-lfm3-1.7b-tau3-text.md` and `experiments/2026-11-21-lfm2.5-1.2b-thinking-tau3-text.md`. The original LFM3 banking result is 12/97.
- The targeted 960 s LFM3 banking rerun completed 42/42 trials. One passed, 16 ended without passing, three timed out and 22 errored. See `experiments/2026-11-21-lfm3-tau3-banking-timeout-rerun.md` and `runs/tau3/latest-timeout960` for the per-task comparison, result and full/partial traces. The A30 was paused after the report was verified.
- GPU host: JarvisLabs A30 (24 GB, IN2). /home keeps the repo, /home/vllm-venv, the lab .venv and the HF cache. Restart vLLM with the server_args in the relevant config.

## LFM3-1.7B attempt (2026-11-19 to 11-21)

- Configs: `configs/lfm3-1.7b-q8.json` (Ollama, 32K ctx variant via `configs/ollama/`), `configs/lfm3-1.7b-mlx-bf16.json` (preferred).
- MLX server lives in `.venv-mlx` (mlx-lm from PR #2016, needed for LFM3). Start: `.venv-mlx/bin/mlx_lm.server --model LiquidAI/LFM3-1.7B-MLX-bf16 --port 8080 --max-tokens 2048 --decode-concurrency 8 --prompt-concurrency 8`, then `scripts/lab.py run --suite non-live|live|multi-turn --threads 8 --config configs/lfm3-1.7b-mlx-bf16.json`.
- Run as detached processes; a full pass needs ~2.5-3 h, longer than a session background-task limit.
- Smoke 3/3 passed. Full runs were stopped at the user's request and are marked aborted. Do not resume without being asked.
- Open choices before a real baseline: thinking on vs off, and output cap (runner 2,048 vs Liquid's stated 32,768 for BFCL V4).
- Public comparison data: official leaderboard plus publisher claims, summarised in `context/WIKI_SNAPSHOT.md`.

## Post-training study design

The [reusable harness plan](docs/POST_TRAINING_HARNESS.md) defines prompted controls, offline training arms, and release evaluation. The study is design-only.

The [customer support SFT plan](docs/CUSTOMER_SUPPORT_SFT_PLAN.md) is finalized for implementation. Training uses a benchmark-blind single-agent chat interface and runs on the pinned LFM3-1.7B BF16 checkpoint. The plan defines the mock and six generation roles, per-invocation export checks, matched controls and fixed retention margins. Select one adapter on private dev and evaluate it on a sealed private holdout and the three public suites. The offline M0 bootstrap is in the separate sibling checkout `../cs-sft-blind`. Its smoke tests cover locked inputs, resumable author and review requests, and initial mock CRM state transitions. JarvisLabs Token Factory passed authenticated model discovery for the DeepSeek author and Qwen reviewer. The industry bootstrap has a locally tested per-run budget ledger. The live industry bootstrap ran under the ₹500 pilot cap in `../cs-sft-blind/runs/industry-bootstrap-001`. DeepSeek proposed 20 industries and Qwen accepted the batch. Seed 22112026 selected four train/dev industries and two evaluation-side industries. Two API calls cost an estimated ₹0.06 at catalog rates, and a resume reused both results. Cedarwisp Member Administration is built and machine-reviewed. The corrected [company pilot](experiments/2026-11-22-cs-sft-company-pilot.md) produced 150 candidate dialogues across 72 coverage cells and 548 structured completion records. A 12-case frontier comparison in `../cs-sft-blind/runs/industry-bootstrap-001/frontier-cohort-001` then ran Claude Opus 5.5 and GPT-6.2 Astra via subscription CLIs against the DeepSeek and Nemotron traces: Claude passed 12/12 strict replays, Astra passed 10/12 (with both misses caused by strict substring/regex checks in `pilot_replay.py` and the `pilot-0120` sensitivity check paused until the Codex CLI quota resets at 8:10 PM) while earning 10/10 score-2 ratings from both blinded frontier judges, and both frontier judges rejected Nemotron's unsupported lock claims (`pilot-0104`, plus `pilot-0115` by Astra) that Qwen 3.8 27B had accepted (details in [company pilot](experiments/2026-11-22-cs-sft-company-pilot.md)). The [implementation plan](docs/CUSTOMER_SUPPORT_SFT_PLAN.md) now drops Qwen 3.8 27B and Nemotron 3.5 Super in favor of `glm-5.3` on JarvisLabs Token Factory and local Gemini models (alongside Claude Opus 5.5 and GPT-6.2 Astra), replaces manual human auditing with a zero-human-in-the-loop third-family high-reasoning gate (`moonshotai/kimi-k3.1-pro` at `effort="high"`), and adds full-catalog tool exposure, adaptive customer simulation, policy-clause traceability, and within-train diversity gates incorporating findings from a surface diversity and coverage audit. An autonomous Kimi K3.1 Pro high-effort audit (`$0.360`) rejected 4/4 injected negative controls, flagged 3 critical locked-account false accepts in the 50-case `pilot-v2` audit (`audit-blind-kimi-high-proxy.json`), and matched GPT-6.2 Astra on 46/48 accept/reject verdicts (40/48 exact quality), while `diversity_gates.py` measured an 89.7% assistant near-duplicate rate and 92.7% `"anything else"` closer rate on `pilot-v2`. `pilot-v2` is quarantined as harness regression fixtures; `mock_crm.py`, `pilot_replay.py` (`slots_v3`, zero policy-traceability gaps), `diversity_gates.py`, and `glm-5.3` transport wiring are implemented and verified (36/36 unit tests passing). Next smoke-test `glm-5.3` and local Gemini on the v3 harness, verify pinned `LFM3-1.7B` tokenizer and `qwen3_coder` parser parity, and calibrate `glm-5.3-flash` evaluation before M3/M4 scaling. Keep later paid pilot calls on the same budget ledger. Training and benchmark evaluation are pending.

## Next actions

1. Run `.venv/bin/python scripts/lab.py doctor` and inspect the model inventory.
2. Inspect `configs/local.json`; set the intended model and record its exact digest, quantization and context limit.
3. Run the smoke suite; inspect every raw response and checker error.
4. Once parsing and endpoint settings are correct, run `single-turn` and record per-category scores.
5. Choose a 2B–4B training model after checking its runtime support and available memory. Do not assume an Ollama quantized model is an SFT checkpoint.
6. Follow docs/IMPROVEMENT_PLAN.md. Add multi-turn after the single-turn integration is understood.

Useful commands and recovery details: docs/LOCAL_RUNBOOK.md. Proposed enterprise environment: enterprise/SPEC.md. Experiment records: experiments/TEMPLATE.md.
