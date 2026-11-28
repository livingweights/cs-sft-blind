---
type: synthesis
status: active
created: 2026-11-19
updated: 2026-11-19
---

# BFCL for small-model fine-tuning and enterprise simulation

## Question / Prompt

Shubham selected BFCL as a benchmark for SLM fine-tuning and asked how it works, which 2B+ models lead, and whether it can simulate enterprises.

## Answer / Synthesis

BFCL evaluates tool selection, arguments, abstention, multi-step execution and multi-turn state. V4 adds web search and memory. The V4 methodology weights agentic 40%, multi-turn 30%, live single-turn 10%, non-live single-turn 10%, and hallucination/irrelevance 10%. Format sensitivity is diagnostic and does not affect the overall score. The landing page's unweighted-average description conflicts with this detailed methodology; pin evaluator revisions and retain category scores.

Proposed experiment, not implemented: preserve unchanged public BFCL for external comparison and create a separate enterprise simulator with mock CRM, billing and ticketing APIs. Evaluate final business state, required actions, permissions, clarification, duplicate prevention, recovery, latency and tokens. Keep training, development and test workflows separate by API/schema family and task template. A custom subset score must not be called a full BFCL V4 score.

## Key Evidence

Checked 2026-11-19; no model evaluations reproduced.

- [Official leaderboard](https://gorilla.cs.berkeley.edu/leaderboard.html), last-updated label 2026-04-12; [underlying CSV](https://gorilla.cs.berkeley.edu/data_overall.csv): xLAM-2-3b-fc-r FC 41.22%, Qwen3-4B-Instruct-2507 FC 35.68%, Qwen3-8B FC 42.57%, xLAM-2-8b-fc-r FC 46.68%. These belong to the same official snapshot.
- [V4 composition](https://gorilla.cs.berkeley.edu/blogs/15_bfcl_v4_web_search.html): category weights above. [V3 methods](https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html): resettable API state, tool execution loop, state and response verification, missing functions/parameters and long context.
- [Spark-X2.6-4B model card](https://huggingface.co/XHToken/Spark-X2.6-4B), benchmark SVG: vendor reports BFCL V4 71.8. A strong 4B-class candidate, not an official leaderboard rank.
- [MiniCPM5-2B model card](https://huggingface.co/openbmb/MiniCPM5-2B/blob/main/README.md): 66.6, internally evaluated; 2,516,756,480 total parameters despite 2B name. Its comparison gives LFM2.5-2.6B 61.1 and Qwen3.5-4B 56.8 under that publisher's setup.
- [LFM2.5-2.6B model card](https://huggingface.co/LiquidAI/LFM2.5-2.6B/blob/main/README.md): publisher reports 56.88, different from OpenBMB's 61.1. Preserve both with attribution, not a merged ranking.
- [Nanbeige4.1-3B model card](https://huggingface.co/Nanbeige/Nanbeige4.1-3B): publisher reports BFCL V4 56.50.
- [Sierra tau benchmark](https://github.com/sierra-research/tau2-bench): complementary customer-service simulation with policies and user interaction; pin its own version too.

## Tensions / Uncertainty

The official snapshot predates newer model cards. Vendor-reported scores can differ due to evaluator commits, generation budgets, tool parsers, thinking settings and other setup choices. They are candidate-selection evidence, not proof of a common independently measured rank. API models with undisclosed sizes cannot be placed honestly in a parameter-ranked list. Distinguish MoE total parameters from active parameters. BFCL success alone does not validate enterprise authorization, policy adherence, production connectors or business value.
