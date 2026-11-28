# Improvement plan

## 0. Define the claim

Initial claim: improve a named local model on held-out tool use under fixed evaluation settings. Decide the model, total/active parameters, memory budget and latency target before training. Set a numerical success threshold after measuring the baseline; none has been established yet.

## 1. Verify the harness

Run doctor, a tool-contract probe and three-case smoke. Inspect all examples. Separate endpoint/parser failures from model failures. Record checkpoint digest, template, precision, context limit, output limit and thinking settings. Do not optimize a prompt on the final test set.

## 2. Establish baselines

Run complete single-turn categories, then selected multi-turn categories. Retain per-task outcomes, category counts, call counts, token usage and latency. Compare the intended trainable checkpoint with its own pre-training version and a similarly sized instruct model. Reproduce any claimed publisher baseline separately.

## 3. Diagnose failures

Use experiments/TEMPLATE.md and group failures: wrong tool, missing/extra argument, wrong argument value/type, invalid serialization, unnecessary call, failure to clarify, wrong dependency order, state error, repetition, truncation and runtime error. A parser fix is an infrastructure change. Prioritize the two largest model-error groups.

## 4. Build clean SFT demonstrations

Use independently authored schemas and tasks, not BFCL prompts, answers or paraphrases. Include abstention, missing parameters, confusing tool names, negatives, multi-call dependencies and recovery. Split by schema family and workflow template; keep near duplicates together. Freeze private validation and final holdout. Keep provenance, license and overlap checks in the dataset manifest. BFCL's publicly distributed possible answers are evaluation material.

## 5. Controlled training

Choose a trainable HF/MLX checkpoint and compatible LoRA/QLoRA stack only after model selection. Quantized Ollama deployment weights are not automatically trainable artifacts. First compare baseline, clean general-tool SFT, and targeted-error SFT. Hold the inference configuration fixed. Include an equal-token data control when making a claim about a special data recipe. Record seeds, adapter config, data revision, steps, loss, effective batch size and total training tokens.

## 6. Check transfer and preservation

Report development gains separately from final holdout. Check unrelated instruction following, ordinary chat and over-eager tool use. Re-run in deployment quantization. Add multi-turn state and enterprise tasks before claiming enterprise readiness. Preserve failed examples. If only serialization improved, say so.

## 7. Enterprise transfer

Implement enterprise/SPEC.md with mocks. Hold out customers, policies, schemas and workflow combinations. Measure outcome correctness and policy violations separately, plus escalation, latency and tokens. Compare local-only and local-with-cloud-escalation as separate systems; no cloud routing is implemented yet.

## Decision gates

Do not start expensive training until the harness and failure taxonomy are stable. Do not expand to full V4 until the endpoint supports complete tool-result conversations. Do not claim benchmark leadership from a subset, a modified scorer or mixed vendor results. No training or performance improvement is claimed in this scaffold.
