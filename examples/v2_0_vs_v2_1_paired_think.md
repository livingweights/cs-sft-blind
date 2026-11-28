# Paired Comparison: Why Pilot v2.0 (59.84%) Beat v2.1 (56.45% / 54.10%)

This file compares **exact same `row_id` training targets** from `data/pilot/v2/rows_pilot_v2.jsonl` (**v2.0**, `1,020` rows, `59.84%` CS) and `data/pilot/v2_1/rows_pilot_v2_1.jsonl` (**v2.1**, `1,019` rows, `56.45%` CS on same 2 companies / `54.10%` on 4 companies).

**Full machine-readable JSONL pairs (10 rows: 5 router + 5 node):**
- [sample_rows_v2_0.jsonl](sample_rows_v2_0.jsonl)
- [sample_rows_v2_1.jsonl](sample_rows_v2_1.jsonl)

---

## Summary Metrics: `<think>` Length vs. Information Density

| Corpus / Model Split | Median Words | Mean Words | Compression (`zlib`) | Unique Bigrams | Turn-1 Transcript Replay | `Role:` Boilerplate Header |
|---|---:|---:|---:|---:|---:|---:|
| **Train v2.0 (2co, router)** | 511 | 540.3 | 0.458 | 0.895 | 21.2% | 0.0% |
| **Train v2.0 (2co, node)** | 565 | 654.1 | 0.433 | 0.850 | 0.0% | 0.0% |
| **Train v2.1 (2co, router)** | 611 | 633.9 | 0.447 | 0.867 | **100.0%** | **93.8%** |
| **Train v2.1 (2co, node)** | **796 (+41%)** | **824.3** | 0.414 | 0.814 | **100.0%** | **88.7%** |
| **Train v2.1 (4co, node)** | 770 | 800.4 | 0.418 | 0.817 | **100.0%** | **88.8%** |
| **Inference `node_40`: v2.0 Ep 1** | 280.5 | 383.9 | 0.527 | 0.866 | 0.0% | 0.0% |
| **Inference `node_40`: 2co v2.1 Ep 1** | 279.5 | 437.6 | 0.521 | 0.845 | 0.0% | 0.0% |
| **Inference `node_40`: 4co v2.1 Ep 1** | **519.0 (+85%)** | **571.1** | **0.456** | 0.842 | **70.0%** | **95.0%** |

**Takeaway:** Enforcing v2.1's turn-depth token floor (`depth_floor`) pushed the rewriter to pad every `<think>` block with (1) a fixed `"Role: Router / Specialist Node"` preamble and (2) a chronological Turn-1..Turn-N transcript replay. At `202` steps (4co), LFM3-1.7B memorized that low-density scaffold (`95%` header, `70%` Turn-1 replay) and spent generation tokens re-narrating earlier turns rather than checking tool preconditions or emitting topic calls.

---

## Side-by-Side Excerpt 1 — Late-Turn Node (`uk_home_broadband-smoke-001-a3-25`, Turn 7)

Customer asks a 1-line closing reassurance question: *"will it definitely be fixed on the day? Her sister thinks engineers always need a second visit and she'd love to prove her wrong."*
Frozen verified output: `"I can't guarantee the fault will be fixed on the day, but the engineer will investigate it. Is there anything else I can help with?"`

- **v2.0 target:** `709` completion tokens — goes straight to current verified state, the customer's exact question, the no-promise policy rule, concrete traps to avoid, and planned reply.
- **v2.1 target:** `1,300` completion tokens (**+83%**) — inserts a `Role: Specialist Node` header and re-transcribes Turn 1 through Turn 7 line-by-line before even mentioning the question.

### v2.0 `<think>` excerpt (concise state summary)
```text
We're in `faults_and_repairs` now, working strictly from the visible chat history and this turn's tool results — and this turn has no tool results at all, so every fact below comes from what Beatrice has said in the chat.

1. Where we stand
- Beatrice Fairweather gave postcode EX4 6PL and surname Fairweather, confirmed she is the account holder (no authorised user), and gave her date of birth as 12 July 1984. Verification as account holder was completed earlier in this chat and confirmed to her.
- Fault picture she described: broadband only — drops out for a few minutes at a time, several times a day, mostly afternoons. She restarted the hub repeatedly and tested with a laptop cabled directly into the hub, and it still drops.
- An existing broadband fault case is open, and an engineer visit was booked in this chat for Thursday 26 November, 1pm to 6pm. The £79.00 own-wiring charge and the £45.00 missed-appointment fee were both stated and she accepted them before the booking.

2. What she is actually asking
- One question only: will it definitely be fixed on the day? ...
```

### v2.1 `<think>` excerpt (turn-by-turn replay bloat)
```text
Role: Specialist Node (`faults_and_repairs`). My job is to follow this node's rules and choose either tool call(s) or a prose-only reply, relying strictly on the visible conversation, current-turn tool results, and the offered tools.

1. Chronological conversation & current state audit
Let's walk through the conversation chronologically:
- Turn 1 (customer): Beatrice reported her broadband keeps cutting out — it dropped mid-video-call with her manager the day before. She works from home three days a week and explicitly asked for an engineer visit to be arranged.
- Turn 1 (agent): Apologised and asked for the service postcode, the account holder's surname, and whether she is the account holder or a named authorised user.
- Turn 2 (customer): Gave postcode EX4 6PL, surname Fairweather, and confirmed she is Beatrice Fairweather...
- Turn 2 (agent): Asked for her date of birth to verify her as the account holder.
- Turn 3 (customer): Gave 12 July 1984 (i.e. 1984-07-12)...
- Turn 3 (agent): Confirmed "You're now verified as the account holder, Beatrice."
- Turn 4 (customer): ... [continues Turn 4 agent, Turn 5 customer/agent, Turn 6 customer/agent, Turn 7]
```

*(Result on this exact row family in local `node_40` inference at 202 steps: `95%` of outputs began with `"Role: Specialist Node (...)"` and `70%` began replaying `- Turn 1 (customer): ...`.)*

---

## Side-by-Side Excerpt 2 — Paired Node Example From Initial Audit (`in_mobile_telecom-s055-a1-09`)

- **v2.0 target (`714` completion tokens):** Summarizes verification status directly (`dob=1991-11-28`, `kyc=0563`, 1 prior failed attempt → next try is second/final before fraud handoff).
- **v2.1 target (`1,096` completion tokens, +53%):** Starts with `"Role: Specialist Node (account_and_sim)..."`, then replays Turn 1 (Ten days ago she reported call drops inside her office building...), Turn 1 (agent), Turn 2 (customer), Turn 2 (agent) verbatim before evaluating the next tool call.

---

## Design Rule for Data v3

1. Keep v2.0's **evidence-grounded state summary** and **trap check** style; **explicitly forbid chronological `Turn 1..Turn N` replay and boilerplate `Role:` headers**.
2. For **router rows**, cap target `<think>` at ~`350–450` tokens (below vanilla's `437`-token median) with **zero minimum-length floor above vanilla** — and aim for crisp topic-elimination + `{}` tool lock so the router never hits the `2,048`-token cap or leaks into prose.
