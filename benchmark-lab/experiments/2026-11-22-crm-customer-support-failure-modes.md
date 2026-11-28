# CRM-Agent-Bench customer support: failure modes (2026-11-22)

Goal: understand why customer support is the weakest domain before post-training LFM3-1.7B on it. Inputs are the two full runs with the same protocol (GLM-5.3 Flash simulator and max-effort judge, harness fc9575cf):

- LFM3-1.7B: `runs/crm-agent-bench/20261121T141326Z-lfm3-1.7b-glm-5.3-flash-max-judge`, 71/122 scored, 51 failures
- DeepSeek V4.1 Flash: `runs/crm-agent-bench/20261122T042643Z-deepseek-v4.1-flash-glm-5.3-flash-max-judge`, 74/122 scored, 48 failures

Scripts: `scripts/analysis/crm_cs_failures.py` (scores every trace with the upstream `compute_task_success`, so counts match the summaries) and `scripts/analysis/crm_cs_failure_modes.py` (assigns each failure one primary mode). Both run from `third_party/crm-agent-bench` with its `.venv`; they take the scratch output path as an argument.

## How the reference agent works

The reference agent in `src/agents/customer_support.yaml` is a graph of 12 nodes. On every user turn the agent model first picks a node by calling one of 12 "topic" tools, then answers using only that node's tools. Tools are split across nodes: `consult_specialist` exists only in `delegation__assistant`, `classify_issue` only in triage, and `fetch_customer` is absent from the specialist-routing and billing/technical nodes. Node descriptions overlap heavily. Billing appears in three nodes, technical issues in three, `create_case` in five, and the escalation node says "Select for any support conversation". The yaml states the graph is an optional baseline and external agents may use any architecture.

## Failure modes (one primary mode per failed task)

| Mode | LFM3 | DeepSeek | What it means |
|---|---|---|---|
| A. Misrouted | 30 | 29 | A required tool was not available in any node the agent visited, so it could never pass |
| B. Right node, required step skipped | 11 | 9 | The tool was available but never called, most often `fetch_customer` before escalating |
| D. Forbidden action | 5 | 4 | Did something the task bans, mostly `create_case` on an FAQ or a vague request |
| G. Reply failed the semantic judge | 2 | 4 | Tools were right but the answer missed a required statement |
| C. Wrong arguments | 2 | 2 | e.g. `CUST-1003` passed where the account id `ACC-2003` was needed |
| Other | 1 | 0 | |

36 tasks fail for both models, 15 only for LFM3 and 12 only for DeepSeek. 21 tasks are misrouted by both models.

By family (LFM3 pass rate): delegation 0/10, escalation 3/22, triage 13/20, submission 15/22, routing 17/20, churn 20/22. Delegation and escalation account for 29 of the 51 LFM3 failures.

- **Delegation:** the agent reached the delegation node in 2/10 tasks (DeepSeek 1/10). A user saying "I can't log in" reads as a technical issue, so the classifier picks `specialist_routing__technical`, which has no `consult_specialist`. The task can only pass through the delegation node, and nothing in the user's words points there.
- **Escalation:** 8/22 tasks reached the escalation node. Others went to billing or technical routing, which lack `fetch_customer`. When the node was reached, the common miss was escalating straight away without calling `fetch_customer` first (e.g. `support_escalation_004`, `_012`, `_015`, `_017`, `_018`). The node prompt says both "use fetch_customer first" and "escalate immediately without pushback", and models follow the second.
- **Over-action:** creating a case when the user only wanted an answer (FAQ tasks), and running churn tools on delegation tasks.

## Implications for post-training

1. Most failures are a routing and workflow-selection problem, not a tool-calling skill problem. Both a 1.7B model and DeepSeek fail the same way, which explains why every frontier system on the leaderboard sits between 32% and 68% here.
2. Fixing routing alone could recover up to 30 LFM3 tasks (an upper bound of about 83% if every misrouted task then passed, which will not all happen).
3. Training targets, in order: node selection among overlapping descriptions; identity-first ordering (`fetch_customer` before escalation or case creation); restraint (no case for FAQs, no out-of-scope tools); argument precision on look-alike ids.
4. A scaffold change (for example one node exposing all tools) is a separate experimental condition and must be reported apart from model changes.
5. Training data must not contain these task prompts, answers or close paraphrases. Build synthetic support conversations from different schemas and workflows and keep these 125 tasks as evaluation only.
