# LFM3-1.7B τ³ banking timeout rerun

**1 of 42 passed (2.38%)**. Sixteen completed without passing, three timed out again, and 22 errored. The full 97-task baseline remains **12/97 (12.37%)**.

| Outcome | Original 480 s trials | Targeted 960 s rerun |
| --- | ---: | ---: |
| Full reward | 0 | 1 |
| Normal end without full reward | 0 | 16 |
| Trial timeout | 42 | 3 |
| Runtime error | 0 | 22 |
| **Total** | **42** | **42** |

The only recovered pass finished in 345.0 seconds, within the original time budget. It had overlapped other domains in the baseline. Among the 30 baseline trials that overlapped another domain, the rerun yielded one pass, 11 normal failures, two timeouts, and 16 errors. Among the 12 with no recorded cross-domain overlap, the corresponding counts were zero, five, one, and six. The rerun therefore gives limited evidence for the effect of the longer timeout in isolation.

All 22 runtime errors had trace evidence of an endpoint limit. The endpoint rejected nine prompts over the 65,536-token context with HTTP 400. Eight calls reached the same limit during generation and returned neither text nor a parsed tool call. The remaining five returned empty at the 8,192-token output cap. The 36 HTTP 400 responses include repeated attempts for the same nine context failures. Sierra's CLI reports 5.0% Pass¹ after excluding the 22 runtime errors. The all-task rate above uses all 42 outcomes.

## Scope and settings

The original τ³ banking score is **12/97 (12.37%)**. This follow-up re-runs the 42 unique tasks recorded as `timeout` in the original banking result. Each had reward zero. The original file is preserved and checked against its SHA-256. [Original LFM3 report](2026-11-21-lfm3-1.7b-tau3-text.md).

The trial timeout increased from 480 to 960 seconds. The run used the same BF16 LFM3-1.7B revision `1da06bec6a819da10b54c67e5c90972b46d81871`, A30, vLLM 0.34.0, model template and parsers, temperature zero, 8,192-token output cap, 65,536-token context, and server seed zero. Sierra's evaluator is pinned to v1.0.1 at `fc0055dc4e0a316c3f83133267fbd6faaa770992`. Each task retained its original trial seed under benchmark seed 300. Ten banking trials could run concurrently, with the original 200-step and tool-error limits, Qwen 3.8 27B FP8 simulator, and BM25 retrieval.

Sierra's default judge remains configured. The 42 selected tasks require only deterministic database or action checks, and the recorded requests reached only the local agent server and JarvisLabs. The judge made no calls. Qwen's key is now bound to the simulator endpoint explicitly. No other domains ran on the A30 during this rerun. Thirty of the original 42 trials overlapped airline, retail, or telecom, which can affect wall-clock comparisons. The rerun also adds local trace recording. It does not change Sierra's prompts, scorer, or environment.

## How to read the comparison

The table pairs each original timeout with its corresponding rerun. Wall time is Sierra's recorded trial duration. When Sierra replaced an error trace with a zero-duration placeholder, the rerun uses the task wrapper's elapsed time. Model-call time sums agent request wall time, including recorded failed agent calls on the rerun. The baseline saved no per-call timing for the simulated customer. The CSV leaves those cells blank and includes the rerun's measured simulator times. Output tokens sum known API usage for both models. Search counts are recorded agent `KB_search` calls. An error without a reward displays as n/a.

Rerun traces record the conversation as it unfolds, including partial trajectories, full model requests and responses, HTTP errors, and the final outcome. Authorization headers are excluded. Results and traces are stored under `runs/tau3/20261121T113925Z-lfm3-banking-timeout960/`.

## Representative traces

- **Recovered pass, task_017.** At 345.0 seconds it completed the required verification and customer-side tool sequence. The baseline stopped at 595.7 seconds with reward zero. Both traces contain seven searches. [Rerun trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_017.jsonl.gz).
- **Wrong outcome, task_016.** The customer ended the call after 192.4 seconds. The agent's trace lacks the expected `submit_transaction` call and the database check returned zero. [Rerun trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_016.jsonl.gz).
- **Repeated timeout, task_039.** The trial ended at 1,034.2 seconds with reward zero. The agent made two searches and 11 calls through `call_discoverable_agent_tool` and spent 1,028.4 seconds in agent model calls. Sierra checks the timeout between steps, so a long request can carry a trial beyond 960 seconds. The trace establishes the timeout, but it does not identify which subsequent action would have completed the task. [Rerun trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_039.jsonl.gz).
- **Output cap, task_018.** The final response used all 8,192 output tokens and contained reasoning without text or a parsed tool call. The runner rejected it as an empty agent message. [Rerun trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_018.jsonl.gz).
- **Context cap, task_024 and task_048.** For `task_024`, the endpoint returned four HTTP 400 responses rejecting the final over-context request. For `task_048`, the API accepted 65,377 prompt tokens, generated 159 output tokens, and returned an empty response at exactly 65,536 total tokens. [Rejection trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_024.jsonl.gz), [generation trace](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/task_048.jsonl.gz).

[Per-task CSV](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/task-comparison.csv) · [Rerun results](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/banking_knowledge/results.json) · [Verified task IDs](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/task-ids.txt) · [Trace directory](../runs/tau3/20261121T113925Z-lfm3-banking-timeout960/traces/).

## Per-task results

Each baseline trial terminated at the 480-second timeout. Arrows show baseline → rerun. Model-call time covers the agent. Output tokens include the agent and simulated customer.

| Task | Rerun termination | Reward | Wall time (s) | Model-call time (s) | Output tokens | KB searches | Trace finding |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| task_016 | user_stop | 0.0 → 0.0 | 481.6 → 192.4 | 473.1 → 186.2 | 23,434 → 18,581 | 8 → 2 | Normal end without the required outcome (DB=0). |
| task_017 | user_stop | 0.0 → 1.0 | 595.7 → 345.0 | 593.6 → 339.8 | 29,470 → 31,910 | 7 → 7 | Full reward. |
| task_018 | infrastructure_error | 0.0 → n/a | 480.6 → 191.6 | 477.5 → 188.5 | 23,792 → 18,603 | 5 → 6 | Empty LFM3 response at the 8,192-token output cap. |
| task_021 | user_stop | 0.0 → 0.0 | 520.8 → 209.2 | 518.7 → 205.1 | 25,531 → 20,018 | 3 → 3 | Normal end without the required outcome (DB=0). |
| task_023 | infrastructure_error | 0.0 → n/a | 502.2 → 400.6 | 500.3 → 396.1 | 24,342 → 36,465 | 7 → 12 | Endpoint rejected a context longer than 65,536 tokens. |
| task_024 | infrastructure_error | 0.0 → n/a | 481.5 → 258.2 | 475.1 → 253.9 | 23,541 → 24,225 | 11 → 14 | Endpoint rejected a context longer than 65,536 tokens. |
| task_032 | user_stop | 0.0 → 0.0 | 502.4 → 84.5 | 497.4 → 81.2 | 26,107 → 9,543 | 1 → 0 | Normal end without the required outcome (ACTION=0). |
| task_037 | infrastructure_error | 0.0 → n/a | 480.0 → 558.0 | 475.1 → 551.8 | 26,823 → 50,416 | 3 → 9 | Endpoint rejected a context longer than 65,536 tokens. |
| task_038 | user_stop | 0.0 → 0.0 | 493.7 → 376.6 | 490.7 → 370.6 | 27,979 → 35,030 | 2 → 3 | Normal end without the required outcome (DB=0). |
| task_039 | timeout | 0.0 → 0.0 | 588.4 → 1,034.2 | 584.6 → 1,028.4 | 33,407 → 88,783 | 2 → 2 | Reached the 960 s trial timeout. |
| task_040 | timeout | 0.0 → 0.0 | 547.4 → 1,046.9 | 541.9 → 1,040.5 | 31,516 → 86,801 | 3 → 8 | Reached the 960 s trial timeout. 2 agent response(s) ended at a length limit. |
| task_048 | infrastructure_error | 0.0 → n/a | 502.9 → 334.0 | 499.1 → 329.6 | 28,979 → 27,614 | 6 → 10 | Empty LFM3 response at the 65,536-token context boundary (159 output tokens). |
| task_049 | infrastructure_error | 0.0 → n/a | 496.1 → 497.4 | 494.0 → 494.0 | 29,022 → 41,770 | 6 → 16 | Endpoint rejected a context longer than 65,536 tokens. |
| task_051 | user_stop | 0.0 → 0.0 | 481.8 → 403.3 | 478.0 → 399.6 | 28,362 → 34,368 | 7 → 5 | Normal end without the required outcome (DB=0). |
| task_052 | user_stop | 0.0 → 0.0 | 510.9 → 603.0 | 508.1 → 596.6 | 30,168 → 49,972 | 3 → 9 | Normal end without the required outcome (DB=0). |
| task_053 | user_stop | 0.0 → 0.0 | 494.8 → 594.6 | 491.0 → 590.6 | 29,248 → 49,073 | 4 → 4 | Normal end without the required outcome (DB=0). |
| task_054 | user_stop | 0.0 → 0.0 | 501.1 → 321.5 | 496.6 → 317.7 | 29,886 → 27,717 | 2 → 3 | Normal end without the required outcome (DB=0). |
| task_055 | infrastructure_error | 0.0 → n/a | 562.4 → 468.7 | 557.7 → 464.3 | 32,015 → 38,668 | 10 → 12 | Empty LFM3 response at the 65,536-token context boundary (1974 output tokens). |
| task_056 | infrastructure_error | 0.0 → n/a | 579.1 → 292.0 | 576.2 → 289.1 | 33,041 → 23,472 | 8 → 15 | Empty LFM3 response at the 65,536-token context boundary (778 output tokens). |
| task_057 | user_stop | 0.0 → 0.0 | 508.4 → 564.5 | 502.1 → 555.0 | 28,066 → 43,988 | 6 → 12 | Normal end without the required outcome (DB=0). |
| task_058 | infrastructure_error | 0.0 → n/a | 487.2 → 374.9 | 486.0 → 372.2 | 24,764 → 28,841 | 14 → 17 | Empty LFM3 response at the 65,536-token context boundary (741 output tokens). |
| task_059 | infrastructure_error | 0.0 → n/a | 504.2 → 432.7 | 502.7 → 430.4 | 25,332 → 33,125 | 13 → 15 | Empty LFM3 response at the 65,536-token context boundary (1739 output tokens). |
| task_060 | user_stop | 0.0 → 0.0 | 493.4 → 666.7 | 490.1 → 660.9 | 25,200 → 52,889 | 10 → 9 | Normal end without the required outcome (DB=0). |
| task_061 | user_stop | 0.0 → 0.0 | 491.5 → 635.8 | 489.9 → 627.2 | 24,822 → 50,449 | 4 → 9 | Normal end without the required outcome (DB=0). |
| task_062 | infrastructure_error | 0.0 → n/a | 485.2 → 553.1 | 483.4 → 551.7 | 25,086 → 44,142 | 5 → 4 | Empty LFM3 response at the 8,192-token output cap. |
| task_063 | infrastructure_error | 0.0 → n/a | 539.6 → 236.6 | 537.1 → 235.2 | 29,774 → 17,736 | 13 → 17 | Endpoint rejected a context longer than 65,536 tokens. |
| task_064 | infrastructure_error | 0.0 → n/a | 483.5 → 313.0 | 481.8 → 311.9 | 25,467 → 24,694 | 11 → 14 | Endpoint rejected a context longer than 65,536 tokens. |
| task_065 | infrastructure_error | 0.0 → n/a | 480.2 → 481.3 | 477.9 → 479.2 | 28,303 → 38,295 | 8 → 13 | Empty LFM3 response at the 65,536-token context boundary (3715 output tokens). |
| task_066 | infrastructure_error | 0.0 → n/a | 485.1 → 480.6 | 483.7 → 477.8 | 29,712 → 38,047 | 5 → 13 | Endpoint rejected a context longer than 65,536 tokens. |
| task_070 | infrastructure_error | 0.0 → n/a | 484.2 → 386.4 | 482.1 → 383.5 | 38,863 → 30,845 | 10 → 15 | Empty LFM3 response at the 65,536-token context boundary (466 output tokens). |
| task_076 | user_stop | 0.0 → 0.0 | 507.2 → 232.8 | 504.7 → 230.6 | 42,973 → 19,355 | 5 → 3 | Normal end without the required outcome (DB=0). |
| task_077 | user_stop | 0.0 → 0.0 | 481.8 → 598.4 | 478.5 → 595.3 | 40,136 → 47,891 | 8 → 9 | Normal end without the required outcome (DB=0). |
| task_078 | timeout | 0.0 → 0.0 | 490.4 → 978.1 | 489.1 → 974.4 | 41,039 → 89,032 | 7 → 11 | Reached the 960 s trial timeout. |
| task_080 | infrastructure_error | 0.0 → n/a | 484.1 → 257.9 | 481.4 → 256.6 | 40,099 → 19,575 | 11 → 15 | Empty LFM3 response at the 65,536-token context boundary (1653 output tokens). |
| task_081 | infrastructure_error | 0.0 → n/a | 486.8 → 451.8 | 479.3 → 447.6 | 41,006 → 36,544 | 5 → 13 | Endpoint rejected a context longer than 65,536 tokens. |
| task_082 | infrastructure_error | 0.0 → n/a | 534.1 → 366.8 | 528.9 → 364.5 | 46,613 → 29,375 | 3 → 3 | Empty LFM3 response at the 8,192-token output cap. |
| task_083 | infrastructure_error | 0.0 → n/a | 550.6 → 321.0 | 545.2 → 317.9 | 48,207 → 26,047 | 3 → 5 | Empty LFM3 response at the 8,192-token output cap. |
| task_084 | user_stop | 0.0 → 0.0 | 486.4 → 801.4 | 480.2 → 791.1 | 42,867 → 84,438 | 4 → 4 | Normal end without the required outcome (DB=0). |
| task_085 | user_stop | 0.0 → 0.0 | 490.7 → 483.6 | 485.5 → 478.9 | 42,810 → 42,420 | 3 → 4 | Normal end without the required outcome (DB=0). |
| task_086 | infrastructure_error | 0.0 → n/a | 497.1 → 494.0 | 495.0 → 490.2 | 43,404 → 44,703 | 2 → 3 | Empty LFM3 response at the 8,192-token output cap. |
| task_087 | user_stop | 0.0 → 0.0 | 484.8 → 665.5 | 482.0 → 660.7 | 41,543 → 67,251 | 4 → 8 | Normal end without the required outcome (DB=0). |
| task_088 | infrastructure_error | 0.0 → n/a | 491.9 → 470.2 | 488.0 → 468.4 | 41,939 → 42,091 | 4 → 11 | Endpoint rejected a context longer than 65,536 tokens. |
