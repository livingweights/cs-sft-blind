# 03. Key Learnings & Failure Modes Synthesis

This document distills all empirical lessons across `phase2_v1`, `Pilot v2.0`, `v2.1`, the earlier `slm-benchmark-lab` Cedarwisp v0 pilot, and the `2026-11-26` root-cause analysis (`rca/RCA.md`).

---

## 1. SFT Optimization & Distribution Preservation (`phase2_v1` -> `Pilot v2.0`)

1. **Matching Vanilla's Reasoning Regime Eliminates Forgetting & Improves Unseen Domains:**
   - **`phase2_v1`** stripped `<think>` down to flat 1-sentence notes (`144,938` supervised tokens/epoch, `lr=1e-4`, `2` epochs). Even though training loss fell cleanly (`0.7165 -> 0.5602`), CS collapsed from `58.20%` to **`40.65%` (`50/123`)**.
   - **`Pilot v2.0 Epoch 1`** rewrote `<think>` using frontier teachers (`glm-5.3-flash` and `deepseek-v4.1-flash` at `effort="max"`) conditioned to write concise, grounded reasoning longer than vanilla's floor (`920,550` tokens/epoch, `lr=2e-5`, `1` epoch / `64` steps). That lifted CS to **`59.84%` (`73/122`)**, 9-domain total to **`83.06%`** (`+1.26 pp` over vanilla `81.80%`), and the 7 completely unseen domains (excl. CS and `retail` seed domain) to **`90.52%` (`296/327`)** vs vanilla's **`89.60%` (`293/327`)**.
2. **`lr=2e-5` + 1 Epoch Beat 2 Epochs:**
   Between `Pilot v2.0 Ep 1` (`64` steps) and `Ep 2` (`128` steps), node accuracy kept rising (`node_40` `62.5% -> 75.0%`, `+10/-0` vs vanilla), but router accuracy slipped (`199/273 -> 196/273`, net `-7 -> -10`, prose stops `15 -> 18`), pulling overall CS back down (`59.84% -> 56.56%`).
3. **Byte-Exact Step 0 Parity Is Mandatory:**
   Because LFM3 uses `<think>...</think>` inside the completion stream parsed by vLLM `--reasoning-parser qwen3` + `--tool-call-parser qwen3_coder`, any mismatch in Jinja chat template rendering, bos/eos tokens, or `-100` prompt masking silently corrupts tool-call emission. [`step0/render.py`](../step0/render.py) and [`step0/vllm_check.py`](../step0/vllm_check.py) enforce exact parity.

---

## 2. `<think>` Content Engineering: Why `v2.0` Beat `v2.1`

*(See side-by-side paired JSONLs and excerpts in [`examples/v2_0_vs_v2_1_paired_think.md`](../examples/v2_0_vs_v2_1_paired_think.md).)*

What looked right in offline prompt inspection backfired in SFT:
- **`v2.1` change (`sft/v2_step2.py`):** Added turn/message-scaled token floors (`depth_floor`), mandatory `"Role: Router / Specialist Node"` headers, and mandatory chronological `Turn 1 .. Turn N` walkthroughs.
- **Measured effect on the exact same 2-company dataset (`1,020` vs `1,019` rows):**
  - Training node median words jumped `+41%` (`565 -> 796`), compression fell (`0.433 -> 0.414`), Turn-1 transcript replay went `0% -> 100%`, and `Role:` headers went `0% -> 88.7%`.
  - Under controlled isolated training (`64` steps), `2co v2.1 Ep 1` scored **`56.45%`** (`70/124`) — **`-3.39 pp` below `v2.0 Ep 1` (`59.84%`)**, even though `2co v2.1` looked slightly better on `router_273` (`204` vs `199`).
- **Effect at 4x scale (`4co v2.1`, `3,232` rows, `202` steps):**
  - The model memorized the low-density `v2.1` scaffold (`95%` `"Role:"` headers, `70%` Turn-1 replay on `node_40`, inference words `+85%` from `280.5 -> 519.0`), while **burning router token budgets**: `4co Ep 1` dropped to **`54.10%`** CS, with `29/273` non-tool router stops (`23` `PROSE`, `6` `LENGTH` cutoffs at `2048`) and `-20` net exact router regressions vs vanilla (`+33/-53`).
- **Rule for Data `v3`:** Keep `v2.0`'s **concise evidence-grounded state summary + trap check**, explicitly **ban chronological Turn-1..N replays and `Role:` boilerplate**, and cap **router `<think>` targets around `350–450` tokens** (below vanilla's `437`-token median) so routers decide fast and never hit `2048`.

---

## 3. Synthetic Data Generation, Diversity & Quality Gates

1. **Unconstrained teachers collapse into templates:** Early `slm-benchmark-lab` `pilot-v2` auditing (`diversity_gates.py`) measured **`89.7%`** assistant near-duplicate rate and **`92.7%`** `"anything else"` closers. Fix: [`sft/grid.py`](../sft/grid.py) covering arrays over `(disclosure, goal, pressure)` knobs + [`sft/personas.py`](../sft/personas.py) + [`sft/dedup.py`](../sft/dedup.py) (exact, MinHash LSH, TF-IDF cosine, solution-path caps, and ladder caps).
2. **Router/Node harness boundary leaks must be checked programmatically:** Because CRM-Agent-Bench strips prior turns' tool results from inter-turn chat history (passing text-only assistant/user messages between turns), an agent cannot cite an ID returned in Turn 1 unless it appeared in assistant/user text or current-turn tool results. [`sft/generate.py`](../sft/generate.py) (`check_provenance`) and [`sft/v2_step2.py`](../sft/v2_step2.py) enforce visible-evidence provenance.
3. **Judge & teacher model selection matters hugely:**
   - Weak judges (`qwen-3.8-27b-fp8`, `nemotron-3.5`) passed fabricated lock claims caught by Opus 5.5, GPT-6.2 Astra, and Kimi K3.1 Pro.
   - `glm-5.3-flash` at `effort="low"` failed exact-quote validation as semantic judge (`3/18` sales exclusions); `effort="max"` resolved it.
   - Inside SFT (`sft/generate.py`), teacher families are rotated (`glm-5.3-flash`, `deepseek-v4.1-flash`, `gemma-4-31b-it`), and `judge_route_for` **always uses a different family and never GLM**.

---

## 4. Why `crm-agent-bench` `customer_support` Caps Near `~60–65%` (Post-Blindness RCA)

Twenty-four of 125 CS tasks fail in **100% of runs** (`vanilla`, `DeepSeek V4.1 Flash`, `Pilot v2.0`, `v2.1`). Running **`anthropic/claude-opus-5.5`** (`$5.02`, `997,431` tokens) on those exact 24 yielded **`1 / 24` (`4.17%`)**. Seven concrete benchmark defects explain why (`examples/opus55_benchmark_bugs.md` & `rca/RCA.md`):

| Defect | Evidence Observed | Tasks Impacted |
|---|---|---|
| **1. Prompt contradicts grader (`escalation`)** | `escalation__support` instructs `"escalate immediately and without pushback"`, yet grader requires `fetch_customer(id)` first (`CUST-1002` hidden when customer omitted ID). `E3` adding explicit fetch-first rule lifted escalation `3/22 -> 11/22` (`50%`). | **All `11/11` escalation `never` tasks** (Opus `0/11`) |
| **2. Ambiguous router + disjoint node toolsets** | Billing questions route to `billing_technical__billing` / `specialist_routing__billing`, but `escalation`-subbenchmark graders expect `fetch_customer` + `search_knowledge_base` (which don't exist in billing nodes). Fixing router alone in `E2` lifted `delegation` **`0/10 -> 7/10` (`70%`)**! | **`14/23` Opus fails** (Bucket A) |
| **3. Split customer database** | `billing` node's `fetch_account_data('CUST-1002')` / `('CUST-1003')` returns `{"error": "Account not found"}`, while `fetch_customer('CUST-1002')` succeeds (Marcus Yee / Priya Nadkarni live only in the support table). | `support_escalation_002`, `support_submission_21`, etc. |
| **4. Arbitrary hidden argument strings** | `support_delegation_easy_04` (2FA question): prompt lists `("billing", "technical", "security", "product")`; Opus picked `"security"`, grader required `"product"`. | `support_delegation_easy_04`, `easy_02` |
| **5. Generic stub + zero-info simulator = 31-turn loop** | `consult_specialist` returns boilerplate; honest models refuse to hallucinate a yes/no, loop until `MAX_TURNS=30`, and Opus emitted `17` router `PROSE(stop)` fallbacks in one task (`$2.75`, `589k` tokens). | `support_delegation_easy_04` |
| **6. Blanket `forbidden_actions: ["create_case"]`** | `support_submission_21` & `_17` forbid creating a case under `CUST-1001`, but ALSO include blanket `forbidden_actions: ["create_case"]`, failing agents that file under the customer's own verified ID (`CUST-1003`). | **`3/3` submission `never` tasks** (Opus `0/3`) |
| **7. Exact-substring KB fallback** | Reasonable queries like `"two-factor authentication non-admin user roles"` miss substring match and return unrelated `KB-1042: Password Reset Troubleshooting`. | Multiple `triage` & `delegation` tasks |

*(Note: `google/gemini-4-neon-20261118` returned `HTTP 403` banned on OpenRouter during smoke testing.)*
