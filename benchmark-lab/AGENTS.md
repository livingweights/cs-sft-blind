# SLM Benchmark Lab instructions

Read RESUME.md, context/HANDOFF.md and docs/IMPROVEMENT_PLAN.md before extending this project. Work in the current agent; do not delegate unless explicitly requested.

Use .venv/bin/python. Keep evaluator, harness and dependency pins (BFCL, tau3, CRM-Agent-Bench). Never edit upstream scoring logic to improve a reported result. Changes to adapters, decoding, precision or templates are separate experimental conditions. Preserve raw predictions and failures. Give each run a new directory and record model digest/revision, quantization, prompt/template, token/context limits, package versions and data hashes. Do not mix FC/prompt mode or partial/full scores.

Training data must exclude public benchmark test prompts, answers and close paraphrases (BFCL, tau3, CRM-Agent-Bench tasks and contracts). Development and final holdout must be separated by schema family and workflow template. Repeatedly inspected public examples are development evidence, not a fresh holdout.

Use only local endpoints in the default BFCL runner. CRM-Agent-Bench calls gpt-5-mini through OpenRouter for the user simulator and judge by design; its CRM is synthetic and in-process. Enterprise workflows use mocks; do not connect writes to live CRM, billing, email or payments without task-specific user authorization. Keep credentials in environment variables and out of logs/configs/git. Never read unrelated credentials.

Operational logs and substantive benchmark decisions/results belong in this repository. Repository context must remain sufficient to resume without prior conversation state.
