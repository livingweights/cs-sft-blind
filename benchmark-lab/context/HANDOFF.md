# Context handoff, 2026-11-19

Shubham wants to learn SFT/fine-tuning by improving a small language model on a measurable benchmark. He selected BFCL and asked whether it can simulate enterprise workflows. The current task creates a permanent project so the benchmark and improvement work can continue here. No model winner or training recipe has been selected.

## Research conclusions

BFCL measures tool selection, argument construction, abstention, chained execution and conversational state. V4 also includes web search and memory. Keep unchanged public BFCL for comparability and a separate private enterprise simulator for transfer. A custom enterprise task set is not official BFCL.

The official page checked on November 19 labels itself V4 and says last updated April 12, 2026. Its detailed methodology weights agentic 40%, multi-turn 30%, live 10%, non-live 10%, hallucination/irrelevance 10%. Its landing-page unweighted-average description conflicts with that detailed composition. Pin the evaluator and retain category results rather than trusting an unqualified aggregate.

Selected official snapshot results: xLAM-2-3b-fc-r FC 41.22%, Qwen3-4B-Instruct-2507 FC 35.68%, Qwen3-8B FC 42.57%, xLAM-2-8b-fc-r FC 46.68%. Newer publisher claims include Spark-X2.6-4B 71.8, MiniCPM5-2B 66.6, Nanbeige4.1-3B 56.50. Liquid reports LFM2.5-2.6B 56.88; OpenBMB reports 61.1 for it in its own comparison. These are not a controlled common ranking. No numbers were independently reproduced here. MiniCPM5-2B has 2,516,756,480 total parameters.

## Local facts observed at setup

Apple Silicon arm64, 16 GiB physical RAM, uv installed, system Python 3.15.2. Ollama on localhost:11434 lists lfm3-omni:latest (nvfp4, tools advertised) and lfm3-audio:latest. Inventory is saved in context/machine.json. No new weights pulled. Tool support advertised by an endpoint still needs a request/response check.

## Constraints

Run one agent unless explicitly asked otherwise. Avoid global package changes. Do not train on benchmark test data or report smoke/partial scores as full V4. Compare the exact same endpoint settings before and after training. Research model card scores may include RL and distillation, not SFT alone. Enterprise setup remains a proposal, not an implementation or validated product.

## Sources

- https://gorilla.cs.berkeley.edu/leaderboard.html
- https://gorilla.cs.berkeley.edu/data_overall.csv
- https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html
- https://gorilla.cs.berkeley.edu/blogs/15_bfcl_v4_web_search.html
- https://github.com/ShishirPatil/gorilla/tree/f7cf735/berkeley-function-call-leaderboard
- https://huggingface.co/XHToken/Spark-X2.6-4B
- https://huggingface.co/openbmb/MiniCPM5-2B
- https://huggingface.co/LiquidAI/LFM2.5-2.6B
- https://huggingface.co/Nanbeige/Nanbeige4.1-3B
- https://github.com/sierra-research/tau2-bench
