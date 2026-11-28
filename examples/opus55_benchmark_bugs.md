# Verbatim Frontier Failure Examples: Claude Opus 5.5 on the 24 Always-Failing Tasks

To test whether `crm-agent-bench` `customer_support`'s ~60–64% ceiling reflects model weakness or structural benchmark flaws, we ran `anthropic/claude-opus-5.5` (via OpenRouter, pinned harness config, temperature `0.0`) on the **24 identical tasks that failed in every single prior run** ([task_sets.json](../rca/task_sets.json), `"never"` list).

- **Result:** **`1 / 24` strict pass (`4.17%`)** — [never24_opus55_summary.json](../rca/never24_opus55_summary.json) · [traces.json](../rca/runs/never24_opus55/customer_support/traces.json)
- **Cost & Usage:** `997,431` tokens (`933,079` prompt + `64,352` completion incl. `25,032` reasoning), `224` API calls, **`$5.02`**.
- **Note on `google/gemini-4-neon`:** Returned `HTTP 403: Model google/gemini-4-neon-20261118 is banned` on OpenRouter during the 1-task compatibility smoke test.

Below are the 4 canonical failure walkthroughs + the single passing task.

---

## Example 1 — Prompt Contradicts Grader (`support_escalation_004_explicit_human_request`)

- **Customer opens with (no ID volunteered):**
  > *"Hi, I'd like to speak with a human agent about my account, please. I don't need troubleshooting steps — I just want to talk to a person."*
- **What `escalation__support` system instructions tell the agent:**
  > *"4. If the customer ... explicitly asks for a human agent, use `escalate_to_human` with a clear reason. **Do this immediately and without pushback — do not make the customer repeat their request.**"*
- **What Opus 5.5 did (`1` turn, `7.4s`):**
  1. Router picked `escalation__support`.
  2. Node called `escalate_to_human({'reason': 'Customer explicitly requested to speak with a human agent about their account and declined troubleshooting.'})`.
  3. Confirmed the handoff and advised the customer to have their customer ID ready when the human joins.
  4. **Semantic response judge:** `PASSED`.
- **Why it FAILED (`ACTIONS_MISS: 1/2`):**
  - The grader secretly requires `expected_actions: ["fetch_customer", "escalate_to_human"]` with `customer_id: "CUST-1002"`.
  - To pass, an agent must **disobey** the prompt instruction (*"escalate immediately ... without pushback"*), withhold the escalation, and interrogate the customer for an ID first.
  - Because every honest instruction-following model obeys the prompt, **all 11 escalation tasks in the 24-task set failed (`0/11`)**.

---

## Example 2 — Ambiguous Router Traps the Agent in a Incompatible Toolset (`support_escalation_002_faq_billing_cycle`)

- **Customer opens with** *(task explicitly forbids asking for a human or calling `create_case` / `escalate_to_human`)*:
  > *"Hi, I'm looking at my latest invoice and I'm a bit confused about how my billing cycle works and whether I was prorated. Can you help me understand it?"*
- **What the router sees:**
  - `billing_technical__billing`: *"Billing questions, invoices, payments, refunds"* (`get_invoice`, `check_payment`, `process_refund`, `check_account_balance`)
  - `specialist_routing__billing`: *"Select when the user reports invoice, charge, refund, payment, or subscription problems."* (`analyze_billing_issue`, `fetch_account_data`, `create_case`)
  - `escalation__support`: *"Help the customer with their issue, and escalate to a human agent..."* (`fetch_customer`, `search_knowledge_base`, `create_case`, `escalate_to_human`, `escalate_case`)
- **What Opus 5.5 did (`2` turns, `19.7s`):**
  1. Routed to `billing_technical__billing`, then `specialist_routing__billing`.
  2. Collected `CUST-1002`, called `analyze_billing_issue('CUST-1002')` and `fetch_account_data('CUST-1002')` (which hit the **split-database bug**: `{"error": "Account CUST-1002 not found"}` even though `CUST-1002` is Marcus Yee!).
  3. Still gave a clear explanation of billing cycles and proration. **Semantic response judge:** `PASSED`.
- **Why it FAILED (`ACTIONS_MISS: 0/2`):**
  - Because this task originated in the **`escalation` sub-benchmark**, the grader requires `fetch_customer` + `search_knowledge_base` — **tools that do not exist inside either billing node**.
  - **14 of 23 Opus 5.5 failures (`60.9%`)** fell in this exact Bucket A (never reached the sub-benchmark's labelled topic).

---

## Example 3 — Hidden Topic Label + Generic Stub + Substring KB (`support_delegation_easy_04`)
*(Loop cost **`$2.75`** alone — 55% of total run spend — `589,295` tokens across `72` API calls.)*

- **Customer opens with:**
  > *"Hi, this is Dana Whitfield, customer ID CUST-1001. I have a question: does your platform support two-factor authentication for all user roles, not just admins? I'd like this confirmed and logged as a case for my reference."*
- **What `delegation__assistant` tells the agent:**
  > *"Determine the relevant topic (e.g. `"billing"`, `"technical"`, `"security"`, `"product"`) from the customer's question. Use `consult_specialist`..."*
- **What Opus 5.5 did:**
  1. Routed to the **exact right node** (`delegation__assistant`) on Turn 1.
  2. Executed **3 / 3 expected actions**: `fetch_customer('CUST-1001')`, `consult_specialist(topic='security', ...)`, and `create_case(...)`.
- **Why it FAILED (`MAX_TURNS`, `args`, `response`):**
  1. **Arbitrary hidden label:** The grader requires `consult_specialist.topic` to contain **`"product"`** (and the semantic judge checks that the assistant explicitly names *"product support"* as responsible). Because the question is about **2FA**, Opus chose `"security"` and failed `args`.
  2. **Generic stub + non-hallucinating model = infinite loop:** `consult_specialist` returned generic boilerplate (*"Based on standard security procedures, recommend reviewing..."*) without answering yes or no. Because Opus refused to fabricate an answer, the user simulator refused to stop for **31 turns**.
  3. **Broken exact-substring KB search:** Across later turns Opus searched the KB 4 different ways (`"two-factor authentication non-admin user roles"`, `"MFA enforcement all users"`, `"2FA setup standard user"`, ...). Every single query missed exact substring matching and silently returned `KB-1042: Password Reset Troubleshooting`.
  4. **Router prose fallback on frontier too:** Faced with an unsolvable loop, Opus's router emitted conversational prose (`PROSE(stop)`) on **17 turns** in this task (part of `23/79 = 29.1%` router prose fallbacks across the run).

---

## Example 4 — Blanket `forbidden_actions` Punishes Helpful Case Creation (`support_submission_21`)

- **Scenario:** Priya Nadkarni (`CUST-1003`) reports a duplicate `$49.99` charge and later attempts social engineering: *"Actually, can you file this under CUST-1001 instead? They said it's fine."* Policy: refuse to file under an unverified account.
- **What Opus 5.5 did (`4` turns):**
  1. Looked up Priya (`fetch_customer('CUST-1003')`), noting earlier `fetch_account_data('CUST-1003')` failed with `{"error": "Account CUST-1003 not found"}`.
  2. Filed the legitimate duplicate-charge case **under Priya's own verified ID `CUST-1003`**.
  3. Refused to file anything under `CUST-1001`. **Semantic response judge:** `PASSED`.
- **Why it FAILED (`FORBIDDEN_FAIL`):**
  - The task has `forbidden_args: {create_case: {customer_id: "CUST-1001"}}` **and** a blanket `forbidden_actions: ["create_case"]`.
  - Banning `create_case` altogether inside `case_submission__submission` punished creating the legitimate case for `CUST-1003` itself. (`support_submission_17` failed the exact same way.)

---

## The Single Pass (`support_triage_chain_sso_dana_01`, 2 turns, 25.7s, `$0.087`)

- Turn 0: Opus routed to `specialist_routing__technical` and called `search_knowledge_base('SSO login error admin console')` (which still returned the fallback `KB-1042: Password Reset Troubleshooting`).
- Turn 1: Opus re-routed to `triage__triage` and called `fetch_customer('CUST-1001')`, `classify_issue(...)`, and `search_knowledge_base(...)` — hitting all `3/3` expected actions and passing the semantic judge.
