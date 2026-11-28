# What BFCL measures

The input is a user request plus function schemas. The model chooses calls and arguments, or abstains/asks when it cannot act. Single-turn AST checking compares parsed names and argument values. Multi-turn tests execute tools against resettable state and check outcomes and required behavior. A plausible call string is not enough for a completed workflow.

- Simple: one available function.
- Multiple: choose among candidate functions; this does not mean dependent multi-step execution.
- Parallel: multiple independent calls.
- Parallel multiple: choose and call several tools among candidates.
- Irrelevance: do not call a tool when none fits.
- Multi-turn: retain state, use previous results, handle missing parameters/functions and long context.
- Agentic V4: web search and memory. Format sensitivity is separately diagnostic.

The default smoke suite has three real simple_python IDs and uses partial evaluation. The single-turn suite has full simple_python, multiple, parallel and irrelevance categories. Neither is full V4. Upstream aggregate summaries can treat unrun categories as zero; report category names, counts and scores explicitly.

The supplied local FC adapter uses BFCL's official scorer but a custom runtime integration. It caps output tokens and uses deterministic temperature 0.0 by default. That is an experimental condition, not an exact replication of the official model handlers. Model-specific parsing or reasoning modes may change results substantially.

Sources and snapshot caveats: ../context/HANDOFF.md. Packaged BFCL data remains evaluation-only.

## Validity caveats and enterprise fit (checked 2026-11-21)

- Epoch AI rated BFCL V4 "Flawed" (2026-09-10). 24 of 50 sampled tasks (48%) had accuracy-affecting defects, worst in memory (7/10) and multi-turn (8/15): https://epoch.ai/benchmarks/berkeley-function-calling-leaderboard/review
- arXiv 2607.02577 found 20% evaluator-human disagreement on 200 V4 tasks. Multi-turn `instance_state_mismatch` mixes real failures with state-comparison artifacts.
- Domain makeup of the installed data: multi-turn uses GorillaFileSystem, VehicleControl, TradingBot, Travel, Message, Twitter, Ticket and Math APIs. live_multiple is dominated by consumer SGD-style intents (music, events, restaurants, flights, hotels). Memory is personal-fact recall.
- Not covered: permissions, policy compliance, approvals, idempotency, multi-system reconciliation, large enterprise schemas, business-outcome grading. Those belong to enterprise/SPEC.md and a tau2-bench-style check.
- During failure analysis, label suspected gold-answer defects separately from model errors. Never edit the scorer; report them as a caveat.
- Claim format: same-harness baseline-vs-SFT category deltas under a pinned commit, not "beat BFCL".

## Companion benchmark candidates (2026-11-21, not yet installed or verified locally)

Proposed stack: BFCL V4 (public comparability) + tau3-bench retail/airline (policy, simulated user; sierra-research/tau2-bench repo, ICML 2026) + one enterprise sandbox (EnterpriseOps-Gym arXiv 2603.13594 or EnterpriseBench arXiv 2510.27287, choose after a setup/licence check) + When2Call as a cheap call/ask/refuse diagnostic + the private simulator in enterprise/SPEC.md as the final holdout.
Deferred: Toolathlon, MCP-Universe, MCP-Atlas (long-horizon, real MCP servers, near-floor for 2-4B models). CRMArena-Pro needs a Salesforce org, so check for an offline mode before use, because live CRM is out of scope.
tau user simulation needs a capable user model. A cloud user-simulator is a separate experimental condition from the local-only runner, and must be recorded as such.
