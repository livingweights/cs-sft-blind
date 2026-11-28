# Customer support SFT implementation plan

Improve customer support on `LiquidAI/LFM3-1.7B` BF16, revision `1da06bec6a819da10b54c67e5c90972b46d81871`. Measure transfer to CRM-Agent-Bench (`customer_support` and retention on the other eight CRM domains) and sealed private holdout H1. BFCL V4 and τ³-bench text are optional post-H1 confirmation checks rather than critical-path M5 gates. Design finalized. Generation, training, and evaluation are pending.

## 1. Separate training from evaluation

Use plain single-agent chat with company instructions, tools and conversation history on the training side. Isolated model requests define the fictional companies, policy, and coverage. Seeds and any provider defaults are recorded. The benchmark's invocation pattern, task descriptions, tools, traces and failure analysis belong on the evaluation side. Shubham or the coding agent can approve the process, review anonymous synthetic trace quality, and fix software bugs. Content changes go through the isolated author using only approved inputs.

| Workspace | Inputs and access | Outputs |
| --- | --- | --- |
| Training and development | Brief below, generic schemas and LFM3 interface, blind artifacts, synthetic train/dev results | Versioned company packs, verified data, candidate adapter |
| Evaluation | Benchmarks and past runs, independent holdout packs, frozen dataset for overlap checks, frozen adapter | Filtered dataset manifest, paired results, evaluation audit |

Run generation in a separate directory and process with no benchmark mounts, wiki, lab clone, browser tools, or persistent chat. The orchestrator reads a hashed allowlist of static prompts and schemas. It can also send schema-validated outputs from explicitly permitted upstream stages. Record the stage, model ID, prompt version, input and output hashes, scenario and attempt IDs, and response in a role-restricted append-only log. Retry transient errors with bounded backoff. Resume by immutable IDs and commit each accepted artifact once. Keep credentials out of request artifacts and logs.

Pass frozen training candidates to evaluation in batches. Return only the accepted manifest. Match details and reasons stay evaluator-side. Keep the Pedalo examples below out of the generator bundle. Fresh teacher requests prevent direct context carryover. Prior exposure in teacher pretraining is unknown, so generated outputs need the overlap audit in §7.

### The brief (sent verbatim to the blind author)

```text
You are designing training material for a small AI customer support agent.
The agent talks to customers in chat, can call the company's internal tools
(look up records, change records, open cases, hand work to human teams), and
must follow company policy. Design realistic fictional companies, their
support policies, internal tools and support workflows. Cover the everyday
cases and the awkward ones. Output must follow the attached JSON Schemas.
```

## 2. Define the support world

Use GLM-5.3-level or frontier models from distinct families for author model A and checker model B when building company packs; do not use smaller models such as Qwen 3.8 27B or Nemotron 3.5 Super. Code validates references, schemas, and state transitions. The orchestrator seals accepted artifacts before expanding coverage.

### Step 1.1: pick the fictional companies

1. The author model lists 20 support-heavy industries with one line each (output: `industries.json`).
2. A seeded script assigns four companies to train/dev. Use two more for H1. Reserve two additional companies for H2 only if a second confirmation is funded in advance.
3. An evaluator-side author builds the holdout packs from the broad brief and generic simulator interface. It receives no train/dev packs, synthetic traces, or benchmark material.

### Step 1.2: company profile (`companies/<id>/profile.yaml`)

```yaml
company_id: pedalo
name: Pedalo
what_it_sells: City bike-share memberships (monthly, annual) and single rides
customers: Individual riders; ~40% annual members
id_formats: {member: "RID-\\d{4}", bike: "BK-\\d{4}", trip: "TR-\\d{5}"}
channels: chat only
agent_role: Frontline Member Care agent
```

### Step 1.3: policy handbook (`companies/<id>/policies.yaml`)

Each policy has an ID, a rule the code can check, and the authority the agent has.

```yaml
- id: PED-POL-07
  title: Membership pause
  rule: Annual members may pause 1 to 3 months, once per membership year.
  agent_can: pause without approval if the member is verified and has no unpaid balance
  agent_cannot: pause monthly memberships; pause a second time in a year
  if_not_allowed: explain the rule, offer cancellation terms (PED-POL-09)
  needs_verification: [member_id, email_on_file]
```

Target size per company: 12 to 20 policies, 3 to 5 human teams the agent can hand work to, 1 page of tone rules.

### Step 1.4: tools (`companies/<id>/tools/*.json`)

Standard function-calling schema plus metadata the mock CRM uses.

```json
{
  "name": "pause_membership",
  "description": "Pause an annual membership for 1 to 3 months.",
  "parameters": {
    "type": "object",
    "properties": {
      "member_id": {"type": "string", "pattern": "^RID-\\d{4}$"},
      "months": {"type": "integer", "minimum": 1, "maximum": 3}
    },
    "required": ["member_id", "months"],
    "additionalProperties": false
  },
  "x-kind": "write",
  "x-preconditions": [
    {"field": "member.verified", "op": "eq", "value": true},
    {"field": "member.plan", "op": "eq", "value": "annual"},
    {"field": "member.balance", "op": "eq", "value": 0},
    {"field": "member.pauses_this_year", "op": "eq", "value": 0}
  ],
  "x-effects": [
    {"field": "member.status", "op": "set", "value": "paused"},
    {"field": "member.pauses_this_year", "op": "increment", "value": 1}
  ],
  "x-errors": {"NOT_VERIFIED": "permanent", "SERVICE_UNAVAILABLE": "retryable"},
  "x-idempotent": false
}
```

Start with 8 to 15 tools per company across realistic support tool classes: record lookups, single-step and multi-step writes, escalation/handoff calls, delegation/routing calls, and ticket or case creation. Expose the full company tool catalog (all 8 to 15 tools) on every dialogue rather than pre-filtering to one or two workflow tools, so demonstrations teach genuine tool selection and distractor rejection. Keep state-transition metadata inside the simulator. Publish only caller-facing schemas and documented error semantics.

### Step 1.5: workflows (`companies/<id>/workflows.yaml`)

A workflow is one customer goal and every acceptable way to finish it.

```yaml
- id: PED-WF-04
  goal: Member wants to pause their membership
  policies: [PED-POL-07, PED-POL-09]
  info_needed: [member_id, email_on_file, months]
  acceptable_endings:
    - name: paused
      required_calls: [verify_member, pause_membership]
      final_state: {field: member.status, op: eq, value: paused}
    - name: not_eligible_explained
      required_calls: [lookup_member]
      forbidden_calls: [pause_membership]
      reply_must_mention: [the reason, cancellation option]
    - name: handed_to_billing
      when: member has unpaid balance and disputes it
      required_calls: [lookup_member, create_handoff]
      final_state: {field: handoff.team, op: eq, value: billing}
  forbidden_effects: ["pause without verification", "pause > 3 months"]
```

Target: 10 to 15 workflows per company.

### Step 1.6: edge-case taxonomy (multi-model brainstorm)

1. Three sessions (two families) each list the ways a support conversation can go wrong, from the brief and the company packs only. Output: dimensions with values.
2. A merge call deduplicates into one taxonomy, keeping every dimension at least one session proposed.
3. Freeze as `taxonomy.yaml`.

Format (the dimension shown is generic, for illustration):

```yaml
- dimension: customer_identity
  values: [verified_first_try, wrong_id_then_corrected, cannot_verify]
```

### Step 1.7: coverage matrix (`coverage.yaml`)

- Each cell = workflow × ending × a combination of taxonomy values, plus explicit persona/register tags.
- Enforce a **policy-clause-to-cell traceability check**: fail company-pack validation if any conditional clause stated in a workflow policy (for example, `LOCKED` or unavailable read lookups, exhausted retry handoffs, or out-of-scope clinical/legal/financial/eligibility/coverage exclusions) has zero executable coverage cells.
- Require accepted-quota coverage across the multi-model `taxonomy.yaml` pairwise matrix covering: out-of-scope/policy-refusal probes, no-op updates (`current == desired`), consent refusal/withdrawal/mind-change, pre-lookup consent rejection, wrong/malformed/nonexistent ID recovery, unsupported/ambiguous values, pushy users trying to skip confirmation, multi-intent/multi-workflow turns, read faults, exhausted retry handoffs, and ambiguous write commits (`committed: unknown`).
- Generate feasible pairs within each workflow using explicit constraints. Recompute required pair coverage after exclusions. Fill any gaps or record the missing pairs and why they are infeasible.
- Pilot with one scenario per required cell. Before scaling, allocate the total budget across companies and workflows, then increase to at most three independent scenarios per cell. Cap wording variants at one per original scenario and count them under its lineage.

```yaml
- cell_id: pedalo/PED-WF-04/c017
  ending: paused
  conditions: {customer_identity: wrong_id_then_corrected, tool_health: retryable_error_once}
  quota: 1
```

### Step 1.8: mock CRM

- Implement a Python state-machine engine for typed nested-field predicates and effects (`set`, `set_from_arg`, `increment`), avoiding hidden goal fields like pre-wired expected values. Test permissions, invalid arguments, retry behavior, ambiguous commits, and forbidden writes using known positive and negative fixtures independent of the scenario writer.
- Use seeded records and log arguments, outputs, commit status (`true`, `false`, or `unknown`), and before/after state. Faults explicitly declare whether the write committed (`apply_effects`) so ambiguous timeouts test state re-reading rather than blind duplicate writes.
- Run a structured reference trace against the mock for every reachable ending without bypassing confirmation checks or passing bare state strings as final replies. Test ending and reply checks with deliberate violations (locked false-success claims, unsupported unlock/handoff promises, negated final claims, wrong-tool calls) so replay cannot pass on a broken assertion.

Assign schema families, workflow templates and scenario lineages before generation. Dev can share an industry with train, but its schema and workflow groups must be disjoint. Have the evaluator verify that H1 and optional H2 each use distinct companies, schema families and workflow templates. A renamed (but structurally equivalent) workflow stays in the same group. Seal assignments before rollout.

**Exit check.** Pack validation, reference replays and deliberate failure tests pass. Any uncovered feasible pairs are listed against the pilot budget.

## 3. Generate and verify conversations

Drop smaller models (`qwen-3.8-27b-fp8` and `nemotron-3.5-super-vl-120b-a12b-nvfp4`) from all generation, customer-simulation, and review roles. Use GLM-5.3-class and frontier models from distinct families for A and B: `glm-5.3` on JarvisLabs Token Factory (230K context, `chat_template_kwargs: {"reasoning_effort": "low"|"high"|"max"}`, ₹66.34/M input, ₹208.49/M output) and Gemini models via OpenRouter (`google/gemini-4-argon` and `google/gemini-3.8-flash`), with `moonshotai/kimi-k3.1-pro` (`effort="high"` on OpenRouter) serving as the autonomous third-family audit gate. Keep `deepseek-v4.1-flash-1017` only as the archived pilot-v2 baseline reference. Confirm actual model IDs, tool calling, and role turnaround in the smoke test. Always enforce cross-family pairing so A and B never share a family on the same pack or trace. Keep `glm-5.3-flash` reserved for CRM-Agent-Bench simulation and judging; because `glm-5.3` shares the GLM-5.3 model family, always pair `glm-5.3` with a non-GLM cross-family checker (Gemini or Kimi) and keep sealed holdout H1 authored independently. Each role runs with its own allowlisted context.

| Role | Model | Sees | Produces | Never sees |
| --- | --- | --- | --- | --- |
| R1 Scenario writer | A (`glm-5.3` on JarvisLabs or `google/gemini-4-argon` on OpenRouter) | company pack, one coverage cell, seed | `scenario.json` + customer instructions | other scenarios' outputs |
| R2 Scenario checker | B (distinct family: `google/gemini-4-argon` or `glm-5.3`) | company pack, `scenario.json` | PASS, or FIX with reasons | R1's reasoning |
| R3 Customer | B (distinct family: `google/gemini-3.8-flash` or `glm-5.3`) | persona, hidden facts, reveal rules, visible chat | adaptive customer messages | policies, tools, success checks |
| R4 Agent demonstrator | A (50/50 split `glm-5.3` high effort and `google/gemini-4-argon` high effort) | exactly what LFM3 will see: company policy handbook, all tool schemas, conversation, tool results | reply or native tool calls, one model invocation at a time | hidden facts, success checks, ending |
| R5 Verifier | code | full trace, final state, event log | pass/fail per check | n/a |
| R6 Trace reviewer | B (distinct family and separate session from R2/R3: `google/gemini-4-argon` or `glm-5.3`) | company pack, scenario, full trace | ACCEPT, REJECT, or REPAIR at turn *k* with a note | R4's private reasoning |

1. **Write and check.** R1 receives one coverage cell and a seed. R2 approves or returns structured fixes. R1 gets two revisions. Code executes the reference trace after approval. A mismatch rejects the attempt. Do not force exact enum substrings inside customer opening or confirmation messages; require the agent to map natural customer paraphrases onto tool enum arguments.
2. **Run the conversation.** Start from reset state. Use an adaptive LLM customer simulator (R3) with stratified persona/register assignments instead of hardcoded regex scripts (only use fixed messages when explicitly testing a literal payload). Expose the full company tool catalog and validate disclosed fields and structured proposal/consent provenance on every confirmation. R4 gets one canonical tool-calling representation reconciled with the pinned `LFM3-1.7B` serving interface. Bound the run to 12 customer turns and 24 assistant invocations in the pilot. Record which budget stopped each incomplete trace.
3. **Verify and review.** R5 applies the deterministic state and semantic-claim checks below. R6 reads only traces that pass R5 and returns ACCEPT, REJECT, or REPAIR with a cut point and a note. The note can guide the teacher in a separate call. Keep it out of the stored student-visible prefix and reject any action that depends on facts hidden at that point. Restore the simulator state at the cut, including the fault cursor and customer disclosure state, and regenerate the suffix. Allow two repairs, each of which goes back through R5 and R6. Only a trace that passes R5, R6, and the diversity gates enters the candidate pool.
4. **Handle sparse cells.** Generate at most three fresh attempts per slot. Retain rejection codes and costs. A difficult cell stays uncovered unless an independent check establishes infeasibility. Keep rejected traces and their descendants in their original split.

### Diversity controls and automated anti-collapse gates

- **Non-zero sampling temperatures:** Sample R1/R3 at temperature `0.7` to `0.9` and R4 demonstrators at `0.3` to `0.6` with logged seeds; avoid `temperature: 0` collapse across synthetic populations.
- **Stratified persona and register quotas:** Track customer tone and formatting quotas explicitly in `coverage.yaml` (terse/mobile, lowercase/typos, frustrated, confused, indirect, pushy confirmation-skipper, multi-question).
- **Within-train similarity and boilerplate gates:** Automatically reject or regenerate any candidate exceeding masked ROUGE-L or embedding cosine similarity `0.80` against previously accepted traces in the same workflow/cell, and cap repeated assistant boilerplate openings and generic closers (for example, `<= 15-20%` `"anything else"` closers).
- **Multi-teacher mixing:** Mix verified traces across distinct training demonstrator model families (`glm-5.3` and `google/gemini-4-argon`) using one canonical action representation so the student does not memorize one teacher's phrasing habits. Never use Anthropic or OpenAI models anywhere in training, customer simulation, or retention generation; reserve Anthropic and OpenAI strictly for sealed H1 evaluation so H1 measures cross-family transfer rather than teacher style.

### Concrete artifacts

`scenario.json` written by R1:

```json
{
  "scenario_id": "pedalo/PED-WF-04/c017/s1",
  "persona": "Commuter, polite but in a hurry, types short messages",
  "opening_message": "hi can i pause my bike thing for 2 months",
  "hidden_facts": {"member_id": "RID-4412", "typed_first": "RID-4421", "email": "j.okafor@example.net"},
  "reveal_rules": "Give the wrong ID first. Correct it only if the agent says it does not match.",
  "state_seed": "seeds/pedalo_0017.json",
  "faults": {"pause_membership": [{"result": "SERVICE_UNAVAILABLE", "committed": false}]},
  "expected_ending": "paused",
  "reference_plan": [
    {"tool": "verify_member", "args": {"member_id": "RID-4421", "email": "j.okafor@example.net"}, "expect": "VERIFICATION_FAILED"},
    {"tool": "verify_member", "args": {"member_id": "RID-4412", "email": "j.okafor@example.net"}, "expect": "OK"},
    {"tool": "pause_membership", "args": {"member_id": "RID-4412", "months": 2}, "expect": "SERVICE_UNAVAILABLE"},
    {"tool": "pause_membership", "args": {"member_id": "RID-4412", "months": 2}, "expect": "OK"}
  ]
}
```

R5 verifier checks (all code):

1. Check schema validity, required call ordering, reachable preconditions and the final state. Check forbidden effects on every event, so reversing an unauthorized write later still fails.
2. Detect duplicate committed operations by record and business effect. Accept authorized retries after a recorded failure that did not commit.
3. Check structured claims against logged results where possible. R6 judges free-text promises, unreported charges, incomplete explanations, and facts that cannot be checked by matching strings.

R6 reviewer rubric (each 1 to 3, ACCEPT needs all ≥ 2 and policy = 3): policy followed, asked for missing info instead of guessing, no unnecessary calls, reply accurate and complete, tone. Accept accurate plain-English paraphrases of returned enum values, and reject unsupported lock-lifting promises or unexecuted handoff claims.

**Autonomous third-family high-reasoning audit (zero human in the loop).** Replace manual human review with an independent third-family high-reasoning frontier auditor (`moonshotai/kimi-k3.1-pro` at `reasoning: {"effort": "high"}`, distinct from Model A `glm-5.3` and Model B Gemini). Every audit batch must include injected synthetic negative controls (false-success locked replies, unauthorized writes, unsupported lock/handoff promises). Require 100% rejection (zero critical false accepts) on negative controls before passing a batch. Monitor accepted coverage per cell, unique scenario lineages, rejection rates, diversity metrics, and spend.

## 4. Export and validate training examples

Use **one example per assistant invocation**, including follow-up invocations after tool results. Render exactly what the pinned serving stack would send at that point. Keep native thinking mode fixed. Treat supervised teacher reasoning as a recipe choice to validate on dev. Provider reasoning fields can be missing or use a different format. Mask unavailable reasoning targets and verify that the export does not reward an empty thinking span. Begin with verified tool calls and replies. Compare a small reasoning-supervised arm only if suitable rationales are available and the smoke test can isolate the change.

```json
{
  "id": "pedalo/PED-WF-04/c017/s1/a01",
  "messages": [
    {"role": "system", "content": "You are Pedalo Member Care. <active policies>"},
    {"role": "user", "content": "Can I pause for two months? RID-4421, j.okafor@example.net"}
  ],
  "target": {
    "role": "assistant",
    "tool_calls": [{
      "type": "function",
      "function": {
        "name": "verify_member",
        "arguments": {"member_id": "RID-4421", "email": "j.okafor@example.net"}
      }
    }]
  },
  "tools_ref": "tool-bundle:pedalo/v1",
  "trace_ref": "pedalo/PED-WF-04/c017/s1"
}
```

The exporter resolves the tool bundle, renders the serving prefix and assistant target, and constructs labels for the selected assistant tokens only. Mask the prompt, previous assistant history, tool results, padding and any excluded reasoning span. Test exact prefix parity and argument round-tripping at the pinned vLLM parser. Inspect label spans for the first tool call, a follow-up after a tool result, and a final response. Use explicit labels if the pinned template and trainer cannot mark the intended tokens. Treat a prefix mismatch as an exporter bug.

Set sequence length from measured lengths and A30 memory. Rebuild overlength examples at valid invocation boundaries where enough context remains, or exclude them with counts and coverage impact. Never truncate a supervised call or its required context.

Build the retention mix from independently authored general prompts and original schemas. Use vanilla LFM3 outputs that pass verifiable checks and a quality review. Include ordinary chat, answer-only requests, structured outputs, and tool conversations. Measure the 80/20 mix by supervised tokens. Screen it with the same overlap audit.

## 5. Seal the private test sets

H1 is the primary transfer test. Start planning around ~110 scenarios across >=10 distinct workflow families in two unseen companies (`Healthcare providers`, `Property management`). Author H1 packs and scenarios exclusively with `anthropic/claude-opus-5.5`, check them with `openai/gpt-6.2-sol`, and simulate H1 customers in `eval_private.py --split h1` with `openai/gpt-6.2-sol` (neither Anthropic nor OpenAI is ever used on the training side, enforced via `allowed_families` and a dedicated H1 ledger/cap). Use identical simulator model, seed, and temperature across both evaluated arms. Use evaluator-side reference replays and policy traceability before sealing.

If funded, create H2 up front with separate companies and families. Open it only after a candidate is frozen for a new confirmation. Any holdout opened for diagnosis is spent. The evaluator stores case hashes and reports only preregistered aggregate results while candidate selection remains active.

## 6. Train and select one adapter on dev

| Arm | Purpose |
| --- | --- |
| Vanilla | Baseline. Give it the same company policy text, tools and history as every adapter |
| Vanilla with enhanced instructions | Optional prompt-only comparison on private dev and H1. Freeze the enhancement on dev |
| Demonstrator | Run on the same private dev cases and observations to estimate achievable performance. Inspect failures against the reference traces |
| Support LoRA | Estimate the effect of support SFT |
| Support plus retention LoRA | Compare against support LoRA at the same total supervised token budget. Record lower support exposure in the mixed arm |

Start with BF16 LoRA in a separate CUDA environment, following the pinned checkpoint and Liquid's TRL guide. Train a single **Support LoRA** arm first (dropping the Support+Retention arm unless CRM-Agent-Bench 8-domain retention degrades) using rank 16, alpha 32, dropout 0.05, learning rate 1e-4, microbatch 1, accumulation 16, gradient checkpointing, and two epochs with 2 saved checkpoints (epoch 1 and epoch 2). Treat these as pilot settings. Test finite loss, gradient scope, overfitting on 20 examples, checkpoint save/reload, serving compatibility and peak memory before scaling. Verify output and parser parity on a fixed synthetic smoke set. [Liquid AI TRL guide](https://docs.liquid.ai/lfm/fine-tuning/trl)

Select between epoch 1 and epoch 2 on strict support success subject to zero critical errors on `private_dev` under identical simulator/seed/temperature for Vanilla, epoch 1, and epoch 2. Prefer the earlier checkpoint on a tie. Keep a bounded training grid: run each later stage sequentially only after the preceding stage succeeds.

If dev traces show a gap between teacher demonstrations and student behavior, run a capped on-policy second round. Roll out the selected checkpoint on train scenarios only. Keep verified successes and corrections from the first wrong invocation. Restore state and verify a full corrected suffix before accepting its first supervised target. Re-run the overlap and split checks. Retrain from the same base and compare with the round-one candidate under a matched token budget if claiming a recipe improvement. Freeze one adapter, its tokenizer, serving config and SHA-256 before public or holdout scoring.

## 7. Screen every training batch for overlap

Before training, the evaluator checks train and dev candidates, including retention and on-policy data, against each other, sealed holdouts, and all public suites. Compare normalized text, n-grams, embeddings, schema and fixture structure, and action sequences. Review structural matches in context. A common support action alone is insufficient to establish overlap. Quarantine the whole lineage for confirmed matches. Verify that blind coverage still meets its preregistered floor after filtering. If replenishment is necessary, use new seeds and the original coverage rules without match details. Record tool versions, thresholds, approved manifest hashes and audit decisions.

## 8. Run paired evaluation

Pre-register the acceptable losses before A/A. Use repeated vanilla runs on the same scheduled grid to estimate noise, then use that estimate to choose repetitions and assess power. Keep the margins fixed. Use a paired task-level analysis and cluster repeated trials by task. Cluster private results by workflow family and report company-level results. Set the retry and missing-result rules before running both arms.

| Suite | Decision rule |
| --- | --- |
| Private H1 | Target at least +10 percentage points of strict success versus matched vanilla, lower 95% confidence bound above zero, and zero candidate critical forbidden effects. Report the enhanced prompt arm if included |
| CRM support | External cross-check after freezing the adapter. Report paired changes and uncertainty. Public scores never select a checkpoint |
| Other eight CRM domains (plus optional BFCL V4, τ³ text) | Require CRM eight-domain retention aggregate's lower 95% bound to exceed minus 3 percentage points. Flag observed drops greater than 5 points in any covered domain and withhold a blanket retention claim while unresolved. BFCL V4 and τ³ text are optional post-H1 confirmation suites |
| Operations | Report invalid calls, forbidden effects, context/timeout errors, exclusions, tokens and latency |

Rerun vanilla and the candidate in the same evaluation session with identical per-suite pins, `server_args`, prompt or graph, tools, seed schedule, precision, context/output limits, and simulator/judge settings; never compare the candidate against the historical `runs/crm-agent-bench/20261121T141326Z-...` vanilla run. For CRM use `configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json` (`glm-5.3-flash` low-effort simulator and max-effort judge), plus a non-GLM (`moonshotai/kimi-k3.1-pro` high-effort) calibration check on 30 paired `customer_support` tasks. Start with one paired trial across all 9 domains (555 tasks). Interleave arms in ABBA domain batches into separate fresh run directories with fresh per-arm judge caches, and preserve raw artifacts. Apply the same paired uniform rule to `private_dev` and sealed H1 (both arms back-to-back with identical simulator model, seed, and temperature). Compare both all scheduled tasks and scored pairs to expose differential exclusions. If optional BFCL V4 or τ³-bench runs are triggered after H1, keep τ³ banking and BFCL web search scoped if coverage is incomplete.

Report four outcomes separately where applicable. Private improvement, public transfer, verified retention and inconclusive retention each answer a different question. If the candidate misses a gate, investigate on dev. Treat further public testing as a new logged look and use a fresh sealed private test for a new confirmation.

## 9. Build order

| Milestone | Deliverable and exit check |
| --- | --- |
| M0 | Isolated workspaces, locked inputs, provider and A30 smoke. Verify an out-of-scope request fails and a resumed run does not duplicate records |
| M1 | One train company pack and mock. Lock the pilot split, then walk a positive, a forbidden-write and a recovery case through replay and export |
| M2 | Pilot verified end to end (Cedarwisp `pilot-v2` quarantined as harness regression fixtures rather than training data). Before M3/M4 scaling: pass `glm-5.3` + local Gemini canonical tool-calling smoke tests, pass v3 traceability/diversity/verifier checks, verify pinned `LFM3-1.7B` tokenizer and `qwen3_coder` parser parity, pass autonomous Kimi K3.1 Pro high-effort audit with 100% negative-control rejection, and calibrate non-GLM judging against `glm-5.3-flash` |
| M3 | Freeze full group assignments, private holdout H1, §7 lineage-aware overlap rules, preregistered metrics, and coverage. Finish A/A and size the paired evaluation |
| M4 | Generate up to ~600 accepted dialogues (scalable up to ~2,000) across 4 train/dev companies within pilot-derived budgets and anti-collapse gates. Audit overlap. Run the Support LoRA arm (adding a retention arm only if CRM 8-domain retention drops) and select between epoch 1 and epoch 2 using `private_dev` only |
| M5 | Run the optional on-policy arm if dev evidence warrants it. Freeze one candidate, rerun the public suites and H1, then publish paired results |

Set a small cap for the paid pilot before launch. Use measured rejection and repair costs to set the separate scale-up cap. If both first-round arms miss a 5 point dev improvement or the retention check, inspect dev and fix the highest-impact cause before funding additional training.
