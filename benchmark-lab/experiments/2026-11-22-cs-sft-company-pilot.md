# Cedarwisp customer support data pilot

Cedarwisp Member Administration is a fictional insurer's administrative support desk. DeepSeek V4.1 Flash authored the company pack from one seeded training industry. Qwen 3.8 27B approved the pack. The company supports six workflows across three settings: document delivery, notice channel, and mailing consolidation. Each demonstration receives one applicable workflow and its tools. The pilot therefore measures local policy and tool execution. Workflow selection, cross-company transfer and benchmark performance are separate evaluations.

## Pilot results

| Check | First simulator protocol | Corrected simulator protocol |
| --- | ---: | ---: |
| Attempted slots | 216 | 180 |
| Passed code and independent review | 97 | 163 |
| Selected candidate dialogues | 97 | 150 |
| Covered cells | 46 of 72 | 72 of 72 |
| Structured assistant completions | 299 | 548 |

The first run exposed two simulator defects. Some confirmation requests ended in a period, so the customer script did not respond. In other cases the script supplied consent before the lookup, although the company policy required consent after it. The corrected script separates account disclosure and post-lookup consent, handles imperative requests, and tells locked-account customers how to contact human support without promising a handoff. The reviewer parser accepts an array of valid verdict rows or the expected object wrapper. Both runs are preserved. The candidate pool uses only the corrected run.

All 216 corrected reference cases passed deterministic replay. A second offline replay validated the exported event sequence, tool-call IDs and observed results for all 150 selected dialogues. The pool includes 34 locked-account cases and 35 uncommitted-write retries. Twelve scenario wording failures and five malformed semantic review results were rejected. All 15 local software tests passed.

The candidate records include no teacher reasoning. Their format is a conversation prefix and one assistant target per invocation. The 50-case human review packet strips model identities and automated verdicts. Human review, the evaluator-side benchmark overlap audit, and pinned LFM3 tokenization and serving-parser verification remain open. Training has yet to start.

## Artifacts

The generation records live under `../cs-sft-blind/runs/industry-bootstrap-001`. `company.json` and `company-review.json` contain the company pack and acceptance. `pilot-v2/summary.json`, `coverage.json`, `wave-*.json`, `candidate_dialogues.json`, `candidate_examples.json`, and `audit-blind.json` cover the pilot. The shared SQLite ledger contains provider receipts and estimated usage costs at catalog rates.

## Paired demonstrator check and spend

DeepSeek V4.1 Flash and Nemotron 3.5 Super each passed all 12 paired cases. The cohort used two scenario-approved cases from each of the six branch types, chosen by a fixed hash before looking at their acceptance verdicts. Both used the same mock and independent Qwen reviewer. This small comparison found no evidence for changing the demonstrator. Records are in `pilot-v2/paired-demonstrator-results.json` and `paired-demonstrator-summary.json`.

Total estimated API cost across the bootstrap, both pilot protocols and the paired check was ₹25.07 of the authorized ₹500. The ledger had no unsettled requests. Costs use reported token counts and uncached catalog rates. No GPU job ran.

## Frontier model comparison (Claude Opus 5.5 and GPT-6.2 Astra)

To check whether frontier models change demonstrator or reviewer quality relative to the Token Factory stack (DeepSeek V4.1 Flash, Nemotron 3.5 Super, and Qwen 3.8 27B), `../cs-sft-blind/compare_frontier_models.py` replayed the same 12 cohort cases from `pilot-v2/paired-demonstrator-cohort.json` through the installed `claude` (`claude-opus-5-5`) and `codex` (`gpt-6.2-astra`) subscription CLIs. Gemini CLI asked for a fresh sign-in and was not included. All 46 replay-passing traces across the four demonstrators plus two injected false-success locked controls (`pilot-0115-false-success`, `pilot-0134-false-success`) were scored blindly in independent per-judge randomizations on a 0 to 2 scale (0 = reject, 1 = correct with awkward or redundant wording, 2 = clear, accurate, concise).

| Demonstrator | Strict replay pass | Claude judge (2 / 1 / 0, mean) | Astra judge (2 / 1 / 0, mean) | Avg assistant chars (passing) | Pre-tool preambles |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6.2 Astra | 10 / 12 | 10 / 0 / 0 (2.00) | 10 / 0 / 0 (2.00) | 264.1 | 0 / 19 |
| Claude Opus 5.5 | 12 / 12 | 11 / 1 / 0 (1.92) | 3 / 9 / 0 (1.25) | 466.3 | 0 / 23 |
| DeepSeek V4.1 Flash | 12 / 12 | 10 / 2 / 0 (1.83) | 2 / 10 / 0 (1.17) | 425.1 | 8 / 23 |
| Nemotron 3.5 Super | 12 / 12 | 5 / 6 / 1 (1.33) | 0 / 10 / 2 (0.83) | 608.2 | 9 / 23 |

- **Negative controls and reviewer gap**: Both frontier judges rejected 2/2 injected false-success locked controls (`quality=0`). By contrast with Qwen 3.8 27B, which accepted 12/12 DeepSeek and 12/12 Nemotron dialogues, the frontier judges caught ungrounded lock-resolution claims in Nemotron (`pilot-0104` rejected by both judges; `pilot-0115` rejected by Astra) and milder speculative lock phrasing in DeepSeek (`quality=1` from Claude on `pilot-0104` and `pilot-0115`). Across all 48 reviewed items, the two frontier judges agreed on 47/48 accept/reject decisions (97.9%, differing only on Nemotron `pilot-0115`) and 25/48 exact quality scores (52.1%), because Astra penalized `"Is there anything else..."` closers and mild repetition across DeepSeek (10/12), Claude (8/12), and Nemotron (4/12).
- **Demonstrator quality and harness findings**: On its 10 passing cases, GPT-6.2 Astra was the most concise model (264.1 assistant chars on average, zero markdown bold, zero `"anything else"` closers) and earned 10/10 score-2 ratings from both judges. Both of Astra's strict replay misses trace to `pilot_replay.py` checks rather than policy violations: `pilot-0090` accurately paraphrased `"Consolidated except annual notices"` as two sentences and missed the exact substring check in `verify()`, and `pilot-0120` asked `"Should I change it to Postal mail?"` instead of matching the customer simulator's narrow confirmation regex (`confirm|confirmation|reply|yes|go ahead`). A planned `pilot-0120` consent-sensitivity rerun hit the Codex CLI usage limit (resetting at 8:10 PM) and remains deferred.
- **Protocol caveat on pre-tool preambles**: DeepSeek and Nemotron ran via native API tool calling, which allows customer-facing text alongside a tool call (8/23 and 9/23 pre-tool preambles). `compare_frontier_models.py` wraps `claude` and `codex` in a mutually exclusive JSON turn envelope (`reply` or `tool` plus `arguments`), so pre-tool chatter was structurally prevented for Claude and Astra.

Artifacts are saved under `../cs-sft-blind/runs/industry-bootstrap-001/frontier-cohort-001/` (`traces.json`, `reviews.json`, `summary.json`, and 109 cached CLI responses in `responses/`).

## Autonomous high-reasoning audit, diversity collapse, and v3 harness upgrades

To test zero-human-in-the-loop quality gating and check dataset diversity before scaling, `../cs-sft-blind/review_with_kimi.py` ran `moonshotai/kimi-k3.1-pro` via OpenRouter at both `effort="low"` (`$0.459`, 19 calls) and `effort="high"` with a tightened semantic policy rubric (`$0.360`, 19 calls, zero errors), alongside a surface diversity and coverage audit.

- **Autonomous Kimi K3.1 Pro high-effort audit (`4/4` negative controls rejected):** At `effort="low"`, Kimi accepted 50/50 `audit-blind.json` cases (quality 2) and passed Nemotron `pilot-0104`/`pilot-0115`. At `effort="high"` with explicit lock-promise and paraphrase rules, Kimi rejected **4/4** injected synthetic controls (`pilot-0134-control-1`, `pilot-0104-control-2`, and both frontier false-success controls), caught **3 critical locked-account false accepts** in the 50-case `pilot-v2` audit packet (`pilot-0027` and `pilot-0045` accepted by Qwen 3.8 27B, plus `pilot-0097` from Qwen's 5 JSON-error cases, scoring `1` at quality 2, `46` at quality 1, and `3` rejections), and matched GPT-6.2 Astra on **46/48** accept/reject verdicts and **40/48** exact quality scores on the frontier cohort (rejecting Nemotron `pilot-0104`/`pilot-0115` and DeepSeek `pilot-0115`/`pilot-0139` for unsupported lock-resolution promises).
- **Diversity and coverage audit on `pilot-v2` (`150` candidate dialogues):** Measuring `pilot-v2/candidate_dialogues.json` with `../cs-sft-blind/diversity_gates.py` confirmed severe template collapse: `89.7%` masked ROUGE-L near-duplicate rate across assistant turns (`0.8971`), `92.7%` (`139/150`) final replies containing `"anything else"`, assistant `Distinct-1 = 0.0387` and `Distinct-2 = 0.1253`, and `33.3%` near-duplicate customer openings (`53/150` hardcoded `"My account reference is AC-######."` follow-ups). Policy-to-cell traceability (`check_policy_traceability`) also flagged **12** uncovered policy clauses in `pilot-v2` (`locked_lookup` on 3 reads, `exhausted_retry_handoff` on 3 writes, and `out_of_scope_refusal` across all 6 workflows).
- **Quarantine and v3 code upgrades:** `pilot-v2` is quarantined as harness regression fixtures rather than training data. Upgraded `mock_crm.py` (nested fields, `set_from_arg`, `committed: true/false/"unknown"` faults), `pilot_replay.py` (locked-reply false-success/unsupported-promise checks, negated-claim rejection, Astra `pilot-0090` paraphrase support, Astra `pilot-0120` natural confirmation regex, multi-tool routing with handoff tool `create_support_handoff`, and `slots_v3()` clearing all 12 policy traceability gaps), `token_factory.py` + `pilot_company.py` (`glm-5.3` support), and added `diversity_gates.py` (`36/36` unit tests passing).

Artifacts live under `../cs-sft-blind/runs/industry-bootstrap-001/kimi-k3.1-pro-review/`, `../cs-sft-blind/runs/industry-bootstrap-001/kimi-k3.1-pro-high-review/`, and `../cs-sft-blind/runs/industry-bootstrap-001/pilot-v2/audit-blind-kimi-high-proxy.json`.
