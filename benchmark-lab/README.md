# SLM Benchmark Lab

Benchmark small language models on tool use and enterprise agent tasks, inspect their failures, then improve them with clean post-training experiments. Benchmarks: BFCL V4 (`scripts/lab.py`), τ³-bench (`scripts/tau3.py`) and CRM-Agent-Bench (`scripts/crm_agent_bench.py`, see [docs/CRM_AGENT_BENCH.md](docs/CRM_AGENT_BENCH.md)).

Start with [RESUME.md](RESUME.md). Research and decisions are in [context/HANDOFF.md](context/HANDOFF.md), the benchmark explanation in [docs/BENCHMARK.md](docs/BENCHMARK.md), and the experiment sequence in [docs/IMPROVEMENT_PLAN.md](docs/IMPROVEMENT_PLAN.md).

For new post-training studies, use the [reusable harness plan](docs/POST_TRAINING_HARNESS.md).

## First BFCL run

```bash
cd <path-to-slm-benchmark-lab>
.venv/bin/python scripts/lab.py doctor
.venv/bin/python scripts/lab.py run --suite smoke --dry-run
.venv/bin/python scripts/lab.py run --suite smoke
```

`smoke` generates and scores three public BFCL examples. It validates the integration, not model quality. `single-turn` evaluates four complete Python single-turn categories. Each invocation writes to a new directory under `runs/` with its config, package versions, dataset hashes, log, responses and scores. No previous run is overwritten.

Use `--config configs/another-model.json` to change models. See [docs/LOCAL_RUNBOOK.md](docs/LOCAL_RUNBOOK.md). The supplied config uses an already installed Ollama model. No new model weights are downloaded. No training, full benchmark, or production enterprise actions run during setup.

## Scope and status

BFCL evaluator: `bfcl-eval==2025.12.17`, the package version named by the official leaderboard; upstream source reference `f7cf735`. Dependencies are frozen in `requirements.lock.txt` after local verification. Python 3.11 is isolated in `.venv` because the system Python is 3.15.

The local adapter uses BFCL's OpenAI-completions FC handler with an explicit local endpoint and token limit. It registers the model in memory and leaves the installed evaluator unchanged. Results are local-harness measurements. Reproducing a publisher score additionally requires its handler, template, precision, model revision and generation settings.

Full V4 adds multi-turn, memory and web search. It is deliberately not the default: web search needs an external service and memory may need additional model/data downloads. A subset's overall summary is not a full V4 result.
