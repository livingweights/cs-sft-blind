# RCA: why fine-tuned LFM3 does not beat vanilla on CRM-Agent-Bench customer_support (2026-11-26)

Scope: all customer_support runs to date (vanilla, two DeepSeek V4.1 Flash runs, phase-2 LoRA, pilot v2 epoch 1 and 2, v2_1 4-company epoch 0.5 and 1, v2_1 2-company epoch 1), plus six replay experiments (E1 to E6) run on the A30 with the pinned harness. Code and outputs are in `rca/`. The wall was lifted for this analysis, so benchmark tasks, configs and traces were read directly.

## 1. Results so far

| Run | Pass | Strict success |
|---|---|---|
| Vanilla LFM3-1.7B | 71/122 | 58.2% |
| DeepSeek V4.1 Flash (run 1, run 2) | 74/122, 63/99 | 60.7%, 63.6% |
| Phase-2 LoRA | 50/123 | 40.7% |
| Pilot v2 epoch 1 / epoch 2 | 73/122, 69/122 | 59.8%, 56.6% |
| v2_1 4-co epoch 0.5 / epoch 1 | 62/121, 66/122 | 51.2%, 54.1% |
| v2_1 2-co epoch 1 | 70/124 | 56.5% |

## 2. Findings, each tested as a hypothesis

### H0. "Training is making the model worse." Mostly noise, except phase 2.

- One trial over about 122 tasks has a standard error of about 4.4 points.
- The two DeepSeek runs disagree on 10% of shared tasks. Replaying 21 tasks (E1) reproduced the original vanilla result on 16 of 19 and epoch 1 on 18 of 21.
- Vanilla to epoch 1 gained 10 tasks and lost 9. Vanilla to epoch 2 gained 8 and lost 10. These are coin flips on a fixed set of about 60 unstable tasks.
- 37 tasks pass in every run and 24 fail in every run, DeepSeek included. Only about 64 tasks ever move.
- Phase-2 LoRA (40.7%) is a real drop. The v2_1 4-company epoch 0.5 (51.2%) is borderline.

Conclusion: single-trial differences under about 5 points cannot be read. Any claim needs 3 trials or a paired, lower-noise eval (section 5).

### H1. The ceiling is set by the benchmark, not the model. Confirmed.

DeepSeek V4.1 Flash, a far stronger model, scores 60 to 64%. Splitting every failure into exclusive buckets:

| Failure bucket | Vanilla | DeepSeek | Epoch 1 | Epoch 2 |
|---|---|---|---|---|
| A. Never reached the node of the task's own capability | 28 | 33 | 32 | 30 |
| B. Reached the right node, skipped the identity lookup (`fetch_customer`) | 9 | 5 | 12 | 12 |
| C. Other required action missing | 6 | 2 | 3 | 8 |
| D. Called a forbidden action | 3 | 3 | 2 | 1 |
| E to I. Wrong args, order, reply judged wrong, errors | 5 | 8 | 1 | 2 |
| Total failures | 51 | 51 | 50 | 53 |

Bucket A is about 60% of all failures for every model. It is a benchmark design problem.

- customer_support is six sub-benchmarks (triage, churn, specialist routing, escalation, delegation, case submission), plus billing/technical stubs, merged into one routing graph with 12 topics. Their tools overlap: `search_knowledge_base` is in 3 topics, `create_case` in 5 and `fetch_customer` in 4.
- Each task is graded against the tool path of the sub-benchmark it came from. The customer's words often fit another topic equally well or better. For example, the escalation task "what is my billing cycle?" expects `fetch_customer` + `search_knowledge_base` in the escalation topic. Every model sends it to billing.
- Pass rate by where the router went (vanilla): first topic matched the label, 85%; matched later, 52%; never matched, 15%. DeepSeek: 88%, 53% and 6%.
- E6 (first message only, temperature 0): the router's first pick matches the label 47% of the time for vanilla and 52% for epoch 1.
- E2 (oracle routing, graph cut down to the labelled topic plus `general`): delegation went from 0/10 to 7/10. LFM3 can do the delegation workflow; it just never gets routed there.

### H2. Escalation tasks contradict their own instructions. Confirmed.

- The escalation topic says: "If the customer … explicitly asks for a human agent, use escalate_to_human … immediately and without pushback — do not make the customer repeat their request."
- The tasks require `fetch_customer(customer_id)` first. The simulated customer only gives the ID "when asked". Example: task 004 expects `fetch_customer(CUST-1002)` + `escalate_to_human`, and the customer never says the ID unless asked.
- Every model, DeepSeek included, follows the instruction and escalates without the lookup. Escalation passes 1 to 6 of 22 in every run.
- E2: oracle routing alone left escalation at 3/22.
- E3: adding one sentence ("get the customer's ID and call fetch_customer before any other tool, including escalate_to_human") raised it to **11/22**. `fetch_customer` was called in 14 tasks instead of 6. Most remaining misses are a skipped `search_knowledge_base` (10).

### H3. The environment has broken or brittle tools. Confirmed.

- `search_knowledge_base` matches only if the whole query is an exact substring of an article title or summary. Otherwise it silently returns the first two articles (password reset, account lockout).
  - Across 4 runs it returned a relevant support article about 20 times and the irrelevant fallback about 315 times. Even "SSO login failures" misses "Troubleshooting SSO and Login Failures".
  - Tasks whose judged reply needs the article content fail even when the agent searches correctly. DeepSeek fails `support_triage_kb_setup_01` this way: it honestly reports that no setup article exists.
- The billing/technical stub topics (`get_account_info`, `fetch_account_data`) read a different database from the support topics. A sensible route for "look up my account, CUST-1003" returns "Account CUST-1003 not found" (seen in E1).
- Some labels are arbitrary. `consult_specialist.topic` must contain "product" for a two-factor-authentication question; DeepSeek said "security" and failed.

### H4. Fine-tuning hurt the router in two specific ways. Confirmed.

The harness falls back to the `general` topic, which has no tools, whenever the router returns no valid topic call, whether it wrote prose or hit the 2,048-token limit.

1. **Runaway router reasoning.** In E6 the router hit the 2,048-token cap on 9 of 125 first messages for epoch 1 versus 2 for vanilla (median 684 vs 627 tokens). Cause: the v2 rewrite bounds set every router `<think>` target to at least vanilla + 1 tokens, up to 1,600. Training targets had a median of 708 tokens against vanilla's 437, so the model learned to think longer and sometimes never finished.
2. **Later-turn role confusion.** In E1 the epoch-1 router answered the customer itself instead of routing on 22 of 55 later-turn calls, versus 4 of 30 for vanilla. Some replies invented status ("The handoff is active and the agent is verifying your account through alternative methods").

Effect in the full runs:
- Turns spent in `general` went from 90 (vanilla) to 188 (epoch 1), 131 (epoch 2) and 203 (phase 2).
- Tasks whose first turn went to `general` went from 9 to 15–26. Those tasks pass about 40% of the time versus about 60% otherwise.
- Topic choice itself did not get worse: epoch 1 matched the label slightly more often than vanilla in E6.

### H5. Fine-tuning made the model skip the identity step more. Likely, partly tested.

- Bucket B grew from 9 (vanilla) to 12 (epochs 1 and 2).
- Our synthetic companies verify with company-specific lookups (postcode + surname, date of birth) inside topics that do have tools, and 18% of router targets go to a "general"-style topic. Nothing in the data teaches "call the ID lookup first even when escalating".
- E5 (the identity-first rule added to the four topics that have `fetch_customer`, full routing graph, the 21 tasks where a fine-tuned model skipped the lookup): vanilla went from 5/19 to **13/21**, and `fetch_customer` was called in 18 tasks instead of 8. The behaviour is easy to elicit, so it is cheap to teach.

### H6. The data teaches the wrong things for this benchmark. Supported.

- 73% of the pilot rows are node rows, and router rows carry long templated reasoning ("Role check: I am at the topic-routing step for …").
- The data never shows:
  - a topic with no tools,
  - near-duplicate topics competing for the same message,
  - the identity lookup as a universal first step,
  - short keyword knowledge-base queries.
- Those are exactly the behaviours that decide this benchmark.

## 3. What this means

1. Our synthetic data cannot move this benchmark much as long as about 60% of failures come from label ambiguity in routing. Even a perfect model sits around 65–75% on the current benchmark.
2. Two levers are real, learnable and worth about 10–15 points together:
   - identity lookup first, including before escalation (bucket B plus most escalation tasks);
   - a router that always routes, with short reasoning that never hits the cap.
3. The v2 reasoning-length rule is harmful for the router and should be dropped or inverted for router rows: cap at roughly the vanilla median, with no floor above vanilla.
4. Whether to fix or report the benchmark is a decision for you (section 5, P2).

## 4. Experiments run (all under 10 minutes of GPU time each)

| ID | Question | Result |
|---|---|---|
| E1 | Can the original outcomes be reproduced, and what does the epoch-1 reasoning look like on the in-node skip tasks? | 85–90% of outcomes reproduce. Epoch 1 routes to `general` and fabricates progress; its router answers instead of routing in later turns. |
| E2 | Does oracle routing fix escalation and delegation? | Delegation 0/10 → 7/10. Escalation 3/22 → 3/22. |
| E3 | Does one identity-first rule fix escalation (with oracle routing)? | 3/22 → 11/22. |
| E5 | Does the same rule help on the full graph for the bucket-B tasks? | 5/19 → 13/21. |
| E6 | First-message routing accuracy and length cutoffs, vanilla vs epoch 1 | Label match 47% vs 52%; 2,048-token cutoffs 2 vs 9. |

## 5. Proposed bigger experiments (need approval)

| ID | What | Cost | Why |
|---|---|---|---|
| P1 | 3-trial reruns of vanilla and the best checkpoint on customer_support | About 2 GPU hours each, run in parallel | Without this, no difference under 5 points is real. Every future comparison needs it. |
| P2 | Fixed benchmark variant "CS-fixed", reported next to the untouched original. (a) Grade a task as passed if the labelled capability's tool path is followed in any topic offering those tools, or per-capability graphs as in E2. (b) Token-based knowledge-base search. (c) Make the escalation instruction consistent with the grader (identify first). (d) Point the billing/technical stub tools at the same customer data. | Code changes in our own fork of the harness, about half a day. Then one 3-trial run per model, about 2 GPU hours each. | It measures the skills we actually train, and it shows how much of the gap is the benchmark. The original number is still reported. |
| P3 | Training data v3: router rows that always call a topic, with short reasoning capped near the vanilla median; topics with no tools; near-duplicate competing topics; identity lookup first in every workflow including escalation; short keyword knowledge-base queries; more router rows (40% instead of 27%). Built on the 12 companies already authored. | Generation about 1 day, training about 1 hour, eval 3 trials | It targets the regressions in H4 and H5 and the learnable levers, and it still transfers beyond this benchmark. |
| P4 | Prompt-only ceiling on the full 125 tasks: the E3/E5 rules plus a "search with 1 to 3 keywords" rule, on vanilla, 3 trials | About 2 GPU hours | It gives an upper bound for what P3 can teach, before spending on generation. |
| P5 | Router regression gate: run E6 (125 first messages, deterministic, about 3 minutes) on every checkpoint before any full benchmark run | Minutes per checkpoint | It catches router regressions cheaply. |
