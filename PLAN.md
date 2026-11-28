# Customer support SFT plan (v2, started 2026-11-22)

Status: decisions from the 2026-11-22 review are folded in. Nothing has been built yet. The earlier attempt is in `archive/v1-blind-pipeline-2026-11-22/` and this plan does not depend on it. Items still waiting for a decision are in section 8.

## 1. Goal

Raise LiquidAI LFM3-1.7B's strict success on the `customer_support` domain of CRM-Agent-Bench above its 58.2% baseline. Do it with a small set of synthetic training conversations that are checked so carefully that the student learns fewer mistakes than any single teacher makes. No model on the training side ever sees the benchmark's tasks, so a gain shows real skill and not familiarity with the test.

Temperature rule: only the models that generate data (scenario writers, teacher agents, and the customer simulator while generating) may use a non-zero temperature, for variety. Everything that runs, checks or evaluates uses temperature 0: LFM3 wherever it runs, judges, verifiers, and the benchmark itself.

## 2. What the benchmark asks of the model

These facts come from the public harness code and our baseline config. No task content was read to get them.

- A task passes only if every check passes: the right tool calls, the right arguments, the right order, the right final database state, nothing forbidden changed, and the reply says what it must. A polite reply cannot rescue a missing or extra action. We reuse this grading method as it is written in the harness.
- The agent is a small graph. On every customer message a router call picks a topic, then that topic's node runs a reason, call a tool, read the result, repeat loop with only that node's tools. LFM3 does both jobs.
- The router picks a topic by calling a function. Each topic is offered as a function with no parameters, alongside `_unsafe` and `_out_of_scope`. Its output limit is 2,048 tokens including thinking, so router reasoning must stay short. Nodes have a 16,384-token output limit.
- History between turns is text only: the customer's messages and the agent's final replies. Tool calls and tool results from earlier turns are not shown again, so the agent must look facts up again or rely on what its earlier replies said.
- Thinking is on. Earlier thinking is never shown again, not even within the same turn: assistant messages inside the current turn carry only their tool calls and visible text.
- Tool calls use the `qwen3_coder` format through LFM3's own chat template. If our training rows differ from this format by one token, the parser fails and the score drops however good the data is.
- The customer is simulated by GLM-5.3 Flash. A conversation ends when the customer sends `###STOP###`.
- Customer support is the hardest domain in the paper, with a 56.35% mean across models.

## 3. The wall between training and testing

Only syntax and mechanism cross the wall. No facts about the test do.

| | Training side (generators, reviewers, this plan) | Testing side (only the final evaluation and the leak check) |
|---|---|---|
| May see | Harness code for the message format, tool-call format, routing and grading mechanism; 5 seed conversations from one non-support benchmark domain (see below); our own fictional companies; public help-centre pages of real companies; general customer service knowledge | All benchmark tasks in every domain, the policy documents, the domain tool files and agent configs, all run traces and failure analyses, and any statistics about the tasks, including how hard they are |
| Produces | Training conversations | A score, and a keep/drop list of training IDs from the leak check |

Two rules follow. No prompt sent to a teacher, reviewer or simulator may contain anything from the right-hand column. The leak check reads both sides but outputs only training IDs to drop, never the test text that matched.

The seed exception: the 5 format seeds come from the `retail` domain, chosen because it is the closest to customer support (a customer chatting with a company about orders, returns, refunds and account changes). They are 5 passing LFM3 conversations from a previous baseline run, used only in step 0 to get the syntax right. They are never shown to any teacher, simulator or judge model; our code converts teacher tool calls into LFM3's format instead. Retail is then removed from the retention check in step 12, because its tasks are no longer unseen. Because retail is close to support, the leak check in step 8 matters more here; it already covers all 555 tasks, retail included.

## 4. How this maps to the original plan

| Original plan | Where it lives now |
|---|---|
| 5 seed examples for syntax | Section 3 and step 0 |
| Companies, tasks, functions, task-function map | Steps 1 to 3 |
| Success levels and failure traps | Step 3 |
| Personas in different moods | Step 4 |
| Company × task × function × persona × outcome, covering everything | Step 4 |
| Difficulty levels, prompts made harder step by step | Steps 3 and 4 |
| Training on reasoning, not only style | Step 5 |
| Plan reviewed with Bhagwat's notes and strong LLMs | Shubham runs local LLM review; Bhagwat's notes pending (section 8) |
| Verification and filtering, fixing teacher mistakes | Step 6 |
| Deduplication with MinHash and LSH, inside training and against the test | Steps 7 and 8 |
| Independent verifier | Step 6 |
| Easier samples first | Step 11 |

## 5. The pipeline, step by step

### Step 0. Pin the format and run a smoke test

Take the 5 seed conversations (section 3) and push each through LFM3's chat template and vLLM's `qwen3_coder` and `qwen3` reasoning parsers. A row passes when the parsers give back exactly the tool calls and reasoning we put in, and when the messages are laid out the way the harness builds them. Every generated row goes through the same round trip later. A row that fails is dropped.

A row is one agent step, so one conversation becomes several rows:

- Router rows: the router system prompt, the text-only history, the new customer message, and the topic functions. The target is short thinking plus a call to one topic function (or to `_unsafe` / `_out_of_scope`).
- Node rows: company instructions with the current topic, that node's tools, the text-only history, the new customer message and the current turn's own tool calls and results. The target is short thinking plus either one or more tool calls or a reply to the customer.

Status: the format check passed on 2026-11-22 for 5 seed conversations (109 rows) and 10 synthetic edge cases, against the pinned vLLM 0.34.0 server's own tokenizer and parsers. Details in `step0/README.md`.

Then run a smoke test: one company, one scenario, through every step of this pipeline end to end, to catch obvious misses before building more companies.

### Step 1. Build the companies

Create 12 fictional companies across support-heavy industries (broadband, airline, banking app, insurance admin, e-commerce, SaaS billing, utilities, telecom and so on), plus 2 more held back as a private dev set. Each one is grounded in real public help-centre pages from real companies in that industry, so policies, fees and wording feel real, but names and numbers are our own. That gives realism without the teacher half-remembering a real company's policy and getting it wrong. Companies are spread across regions (US, UK, India, EU), each priced in its own currency.

Each company gets:

- A profile and a policy handbook. Each rule has an internal number (for example C4.2: "a plan downgrade inside the 12-month contract costs a ₹499 fee, waived if the customer has an open outage case"). The number is used only by our pipeline, to check the right rule was applied and to count which rules the data covers. The agent sees the rules without numbers and quotes them in words.
- 8 to 15 tools with JSON schemas, split across 4 to 8 topic nodes the way a real support graph is.
- A small database of synthetic customer records.

Why the 2 held-back companies: we need a test we are allowed to run many times to choose the best checkpoint and settings. The benchmark cannot do that job, because checking it again and again tunes us to it. The training companies cannot either, because the model has memorised them. Two unseen companies are the closest stand-in for the benchmark.

### Step 2. Make the tools run

Write each tool as a small Python function over that company's database, with built-in failure cases: record not found, account locked, not eligible, timeout where the write may or may not have gone through. This mock backend lets us check conversations by running them instead of asking a model whether they look right.

Tool calls and results must use exactly the same format the harness uses at test time, checked by the step 0 round trip, so no syntax errors carry into training.

### Step 3. List tasks, their correct answers and their difficulty

For each company, list the 10 to 20 most common things customers ask for. For each task, write down the contract in the same fields the benchmark's grader checks:

- the tool calls in order, with arguments
- the expected final database state
- what must not change
- what the final reply must tell the customer

Then list the outcomes the task can reach. Success can come at different depths (answered after one lookup, or after lookup, fee explanation, confirmation and change). Blocked outcomes are legitimate too:

- the customer leaves out needed details, so the agent asks
- no tool fits the request, so the agent calls none
- the policy forbids it, so the agent refuses and changes nothing
- the account is locked or the record does not exist
- a tool fails and must be retried once
- the request belongs to a human team

In every outcome the agent behaves correctly. Agent mistakes are never training targets in this plan; they can be collected later as rejected examples for preference training.

Each task and outcome pair gets a difficulty level from 1 to 5, set by concrete knobs: number of tool calls, whether details are missing, whether a policy condition applies, whether a tool fails, whether the customer has more than one request. Example ladder for a hypothetical broadband company:

1. Gives the account number and asks for their current plan. One lookup, then report it.
2. Same request, no account number. Ask for it, then look up.
3. Wants to downgrade. Look up, explain the downgrade fee, get a clear yes, make the change, confirm what changed.
4. Wants to downgrade but the account is locked for an unpaid bill. Change nothing, explain why, point to the right route.
5. Angry, asks for a downgrade and a refund in one message, changes the refund request midway, and the change tool times out once.

The level is stored with every scenario and later sets the training order (step 11).

### Step 4. Build the scenario grid

Every scenario is one combination of company, task, tools, outcome, persona and difficulty.

Personas are built from behaviour first and mood second, because the benchmark scores actions:

| Axis | Example values |
|---|---|
| How they share details | gives the account number upfront, only when asked, gets it wrong first, refuses |
| How stable the goal is | one clear request, two requests at once, changes mind halfway |
| Pressure on policy | accepts the answer, argues, asks for an exception, claims to be the account holder |
| Way of writing | terse, rambling, non-native English, typos, pastes an error message |
| Mood | calm, angry, anxious, disappointed, cheerful |

All conversations are in English, including non-native English, typos and casual writing. No code-mixed text.

Covering every combination would mean tens of thousands of scenarios, so coverage is built in four moves:

1. Pairwise coverage over the axes that change what the agent must do: task, outcome, difficulty, how details are shared, goal stability, policy pressure. Every pair of values appears at least once. This takes a few hundred to about 1,500 scenarios.
2. A short rule list removes impossible pairs (for example, a customer who refuses to give an ID cannot be a level 1 scenario).
3. Mood and writing style are then drawn for each scenario by realistic likelihood. A locked account mostly brings angry or anxious customers, but sometimes a cheerful one, because real people vary.
4. An LLM coherence check drops any scenario that does not make sense.

Harder versions of a scenario are made by changing one knob at a time from an easier version that already passed. Each scenario records which base scenario it came from. A harder version that becomes contradictory or impossible is dropped.

### Step 5. Generate conversations

Each scenario is run as a live, turn-by-turn conversation inside the mock backend. The conversation is driven by the harness's own agent loop (router, nodes, text-only history), with our company plugged in, so every recorded request has the test-time shape by construction:

- One teacher plays the agent and writes a short reasoning note (under about 120 words, stating the policy rule it relies on in words) before each action.
- A different model plays the customer, with the persona and a hidden goal, and is told never to reveal outcomes it could not know. To match the benchmark, GLM-5.3 Flash plays the customer in about 70% of conversations. Another model plays the customer in the other 30%, so the agent also learns to handle customers who write differently.
- Tool results come from the Python backend, never from a model.

Run about 4 attempts per scenario, spread across different teacher families.

### Step 6. Check and repair

Each attempt goes through three checks in order:

1. Format: every tool call parses and matches its schema; the row survives the step 0 round trip.
2. Execution: the final database state matches the contract, nothing forbidden changed, and required calls happened in order.
3. Judge: a model from a different family than the agent teacher, and never GLM, checks that the reply states only what tool results support, that the reasoning agrees with the action, that the agent asked for missing details or consent when the policy says so, and that the customer side stayed in character.

When an attempt fails at turn k, keep turns 1 to k-1 and regenerate from turn k, up to 3 times. A repaired conversation must pass all three checks again. Nobody edits a conversation by hand or by model.

From the passing attempts, keep the best one per scenario (fewest unnecessary calls, then shortest), or two if they solve it in clearly different ways. Compare reply lengths before and after this step, because judges tend to prefer longer answers.

### Step 7. Remove duplicates

1. Exact duplicates by hash.
2. Near duplicates with MinHash and LSH: replace names, IDs and amounts with placeholders first, use 5-word shingles and 128 permutations in 16 bands of 8, and treat Jaccard similarity of about 0.7 or more as a duplicate. Confirm the real similarity of each flagged pair before dropping it.
3. Reworded duplicates with sentence embeddings, because an angry and a calm version of the same case look different to MinHash but teach the same thing.
4. Same solution path: cap how many kept conversations share one (company, task, outcome, tool sequence) signature. Rungs of one difficulty ladder are allowed up to 3 per base scenario.

### Step 8. Leak check against the benchmark

A separate script, run only on the testing side, compares every training conversation with all 555 benchmark tasks (not only the 125 support tasks):

- exact 13-word overlaps
- MinHash at a lower bar (about 0.5)
- embedding similarity
- matching tool-call sequences and argument patterns

Before trusting it, test it: write 20 paraphrases of benchmark tasks on the testing side, mix them into a copy of the training set, and confirm the script catches them. Anything flagged is dropped along with every scenario descended from it. The script reports only IDs.

### Step 9. Keep the examples the student can learn from

Run vanilla LFM3 once on each surviving scenario inside our own mock backend (our companies, GLM-5.3 Flash as the customer, temperature 0, never the benchmark). One run is enough because temperature 0 gives the same answer each time. Drop the scenarios it already passes.

Then check that we are not dropping too much. Count what was dropped for each task, outcome and difficulty level. If the drop leaves a level, task or outcome with too few examples, put some of the passed scenarios back in that group. Otherwise, train only on the remaining high-value scenarios.

### Step 10. Human review

Skipped in v1. The automatic checks in step 6 are the only quality gate.

### Step 11. Train

- Loss only on the agent's tokens (reasoning, tool calls, replies), not on customer messages or tool results.
- Context length: train with a maximum sequence length of at least 16,384 tokens so whole rows fit (the longest Step 0 prompt was 10,738 tokens). Rows are never truncated; a row that does not fit is dropped and counted. Every teacher, simulator and judge model must also have a context window larger than the longest request it receives.
- 2 epochs to start.
- Main run, easy first: in each epoch, rows are ordered by difficulty level from 1 to 5, shuffled within each level, so the model learns the basic patterns before the edge cases.
- Comparison run: the same data fully shuffled, to confirm the ordering helps.
- No general data is mixed in at first. If the first run hurts the other benchmark domains, add about 15% general tool-use and chat data.
- LoRA or full fine-tuning, and where training runs: decided later.

### Step 12. Evaluate

- Pick the checkpoint on the private dev set: the two held-back companies, about 100 scenarios, run in our mock backend with GLM-5.3 Flash as the customer, everything at temperature 0.
- Then run the benchmark once with the baseline configuration (temperature 0), three trials, and rerun vanilla LFM3 in the same session so both numbers are comparable.
- Report customer support as the main result and the other domains as the retention check, leaving out the domain the seeds came from.

## 6. Size and order of work

1. Smoke test: 1 company, 1 scenario, end to end (step 0).
2. Pilot: 2 companies, about 150 scenarios. Measure pass rates, cost and time per kept conversation, and how much step 9 drops.
3. First dataset: about 1,000 kept conversations. Train, check the dev set.
4. Scale to about 3,000 only if the dev set is still improving between 500 and 1,000.

## 7. Models and budget

| Role | Models | Route |
|---|---|---|
| Agent teacher | Claude Opus 5.5, GPT-6.2, Gemini, DeepSeek V4.1 (rotated) | Claude Code, Codex and Gemini subscriptions; DeepSeek on JarvisLabs |
| Customer simulator | GLM-5.3 Flash in about 70% of conversations; a different family from the agent teacher in the rest | JarvisLabs |
| Judge | A family different from that conversation's agent teacher; never GLM | Subscriptions or JarvisLabs |

Budget: no cap on JarvisLabs or on the Claude Code, Codex and Gemini subscriptions. OpenRouter is capped at $10 in total. The subscriptions run headless (`claude -p`, `codex exec`, `gemini`) for bulk generation and judging, several at a time. Their rate limits are the practical limit; if runs start hitting them, we stop and decide together. The pilot measures throughput as well as cost.

GPU: the JarvisLabs A30 is resumed when LFM3 or vLLM is needed (step 0, step 9, step 12) and paused after each use.

Keys are read from the shell environment and never written to files.

DeepSeek shows its raw reasoning. Claude, GPT and Gemini hide theirs, so for them the reasoning note in step 5 is written as part of the answer. All teachers use the same short format.

## 8. Still open

| Item | Status |
|---|---|
| How much dropping counts as "too much" in step 9 | To decide after the pilot shows the drop rates |
| LoRA or full fine-tuning, and where training runs | Decide later |
| Bhagwat's notes | Not received yet; will be folded in once shared |
| Strong-LLM review of this plan | Run in local review; suggested changes are debated before they go in |
| The 12 industries | Listed for approval before building |
| `OPENROUTER_API_KEY` | Not set in any shell yet; needed only for the OpenRouter-routed calls |
| Exact model IDs | Confirmed against each provider's catalogue before the smoke test |
| Judge sanity check without human review | Proposal, not yet agreed: mix deliberately broken conversations into the judge's input and confirm it rejects them |
