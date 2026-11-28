"""Pilot v2.1 Step 2: structured 3-step <think> rewriting, multi-turn audit gates, export & leak check.

Rewrites ONLY <think> on verified v2 steps (both the existing 2 pilot companies and all 10 new
companies) while keeping every verified tool call and customer reply frozen.

Mandatory 3-step <think> structure (A1-A3) & anti-shrinkage fixes (B1-B3):
  1. Role & boundary at the very top (Router vs. Specialist Node <node_name>).
  2. Chronological conversation & visible state recall (customer arc, completed steps /
     current-turn tool results with exact IDs/amounts/statuses, and already-told vs. not-yet-told
     disclosure ledger). Scales UP with turn/message/tool depth so long histories never collapse.
  3. Explicit output-type lock (topic node / "Prose-only reply (no tool call)" / "Tool call(s): ...")
     with a grounded precondition & explicit-consent double-check before acting.

Models allowed for rewriting:
  - jl:glm-5.3-flash at effort="max" (max_tokens=65536)
  - jl:deepseek-v4.1-flash-1017 at effort="max" (max_tokens=65536)
  (Zero smaller models, zero Codex, zero benchmark material.)

Semantic verifier (strict cross-family, never self-judging):
  - Rewritten by GLM-5.3-Flash       -> verified by DeepSeek-V4.1-Flash (effort="low")
  - Rewritten by DeepSeek-V4.1-Flash -> verified by GLM-5.3-Flash (effort="low")

Token contract (exact pinned LiquidAI/LFM3-1.7B tokenizer, scaled by turn/message depth):
  - Router: depth_floor = min(900, 150 + 75 * (user_turns - 1));
            lower = max(depth_floor, min(vanilla + 1, 900)); upper = 1,600 (hard < 1,700);
            total completion <= 2,047 tokens (including </think>, tool call, <|im_end|>).
  - Node:   depth_floor = min(1400, 200 + 85 * (user_turns - 1) + 45 * in_turn_tools);
            lower = max(depth_floor, min(vanilla + 1, 1,200)); soft upper = 2,500;
            no 2,047 cap — bounded only by 16,384 full-sequence context check.

Usage (.venv/bin/python — has transformers, requests, yaml, datasketch):
  .venv/bin/python -m sft.v2_step2 rewrite --out-dir data/pilot/v2_1/rewritten/rows --limit 20 --workers 8
  .venv/bin/python -m sft.v2_step2 rewrite --out-dir data/pilot/v2_1/rewritten/rows --workers 12
  .venv/bin/python -m sft.v2_step2 export --rewritten-dir data/pilot/v2_1/rewritten/rows \
      --out data/pilot/v2_1/rows_pilot_v2_1.jsonl --summary data/pilot/v2_1/export_summary.json
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sft.common import DATA, REPO, manifest_companies, read_json, write_json
from sft.llm import LLMError, acall_json

MODEL = "LiquidAI/LFM3-1.7B"
REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"
MAX_SEQ = 16384
ROUTER_COMPLETION_CAP = 2047
ROUTER_TARGET_MAX = 1600
ROUTER_HARD_MAX = 1699
NODE_SOFT_MAX = 2500
NODE_HARD_MAX = 3600

GLM_MAX = "jl:glm-5.3-flash"
DS_MAX = "jl:deepseek-v4.1-flash-1017"
APPROVED_REWRITERS = (GLM_MAX, DS_MAX)

V2_ROOT = DATA / "pilot" / "v2"
V2_PACKS = V2_ROOT / "packs"
V2_REQUESTS = V2_ROOT / "requests" / "step1_requests.jsonl"
V2_VANILLA = V2_ROOT / "vanilla_ref" / "vanilla_ref.jsonl"
V2_REWRITTEN_DIR = V2_ROOT / "rewritten" / "rows"
V2_EXPORT_JSONL = V2_ROOT / "rows_pilot_v2.jsonl"
V2_EXPORT_SUMMARY = V2_ROOT / "export_summary.json"
V2_ATTEMPTS_MIRROR = V2_ROOT / "attempts_v2"

# Regexes for Programmatic Gate 1
POLICY_ID_RE = re.compile(r"\b(?:P\d{1,2}|[A-Z]\d+\.\d+)\b")
FORBIDDEN_TAGS_RE = re.compile(r"</?think>|<\|im_end\|>|<\|im_start\|>|</?tool_call>|<function=", re.I)
META_LEAK_RE = re.compile(
    r"\b(?:frozen action|target response|target action|ground[- ]truth|rewriter|verified action provided|"
    r"given action|expected tool call|the prompt tells me to)\b",
    re.I,
)
STRUCTURED_MARKER_RE = re.compile(r"(^|\n)\s*(?:[-*•]|\d+[.)]|#{1,3}\s|[A-Z][A-Za-z0-9 &/'-]{2,40}:)", re.M)
DEFAULT_ID_PREFIXES = ("HW", "SUB", "SR", "BL", "HO", "ORD", "INV", "CASE", "REF", "TICKET", "SIM", "RCH", "TXN", "PAY")
RECORD_ID_RE = re.compile(r"\b(?:" + "|".join(DEFAULT_ID_PREFIXES) + r")-\d{3,}\b")
MOBILE_RE = re.compile(r"\b\d{10}\b")
ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
PROSE_GREETING_RE = re.compile(
    r"(?:^|\n)\s*(?:Hi |Hello |Good morning|Good afternoon|Dear |Thank you for contacting|I'?m sorry to hear)",
    re.I,
)

# Multi-turn 3-step audit regexes (A1-A3, B2)
ROUTER_ROLE_RE = re.compile(r"\b(?:router|routing|topic[- ]classifier)\b", re.I)
ROUTER_BOUNDARY_RE = re.compile(
    r"\b(?:only job|sole (?:job|output|role)|pick (?:1|one)|single topic|do not|don't|never (?:verify|run|reply|draft)|not verify|not reply|only select)\b",
    re.I,
)
NODE_ROLE_RE = re.compile(r"\b(?:specialist|node)\b", re.I)
NODE_BOUNDARY_RE = re.compile(r"\b(?:rules?|workflow|tool call|prose|reply|offered tools?)\b", re.I)
MULTITURN_RECALL_RE = re.compile(
    r"\b(?:turn\s*[1-9]|earlier turns?|prior turns?|previous turns?|conversation state|earlier,|previously|in turn\s*[1-9]|history)\b",
    re.I,
)
AGENT_LEDGER_RE = re.compile(
    r"\b(?:already (?:told|asked|confirmed|stated|verified|explained|said|disclosed|shared|sent|checked|fetched|ran)|"
    r"not yet (?:told|stated|confirmed|disclosed|asked|shared|given|seen|provided)|"
    r"has(?:n't| not) (?:yet )?(?:told|stated|confirmed|disclosed|been told|been stated|been confirmed)|"
    r"have(?:n't| not) (?:yet )?(?:told|stated|confirmed|disclosed|given)|"
    r"verification is (?:already )?(?:done|complete)|do not re-?verify|don't re-?verify)\b",
    re.I,
)
DOUBLE_CHECK_RE = re.compile(
    r"\b(?:double[- ]check|precondition|before calling|wait\b|already satisfied|explicit ['\"]?yes|"
    r"explicit confirmation|tempting|wrong route|mistake|have i (?:already )?stated|"
    r"did (?:the agent|i) already|second[- ]guess|check whether|verify before)\b",
    re.I,
)
PROSE_OUTPUT_RE = re.compile(
    r"\b(?:prose[- ]only|no tool call|reply(?:\s+only)?\s+(?:with\s+)?(?:prose|text)|without calling|do not call|don't call)\b",
    re.I,
)
TOOL_OUTPUT_RE = re.compile(r"\b(?:output type|tool call|call\s+`?[a-z_]|invoke\s+`?[a-z_])\b", re.I)
ROUTER_OUTPUT_RE = re.compile(r"\b(?:output type|decision|route to|pick\s+`?[a-z_]|call\s+`?[a-z_]|nominate)\b", re.I)
VERIFIED_CONFIRMED_RE = re.compile(
    r"\b(?:you(?:'re| are) (?:now )?verified|identity (?:is |has been )?verified|verified as (?:the )?(?:account holder|authorised|authorized|policyholder|member|learner|tenant|rider|guest|client))\b",
    re.I,
)


def build_record_id_regex(packs_root: Path | None = None) -> re.Pattern[str]:
    """Build a dynamic record-ID regex from all company packs (pilot + manifest) so hindsight checks cover all 12 companies."""
    prefixes: set[str] = set(DEFAULT_ID_PREFIXES)
    pack_paths: list[Path] = []
    if packs_root and packs_root.exists():
        pack_paths.extend(sorted(packs_root.glob("*/pack.json")))
    try:
        for entry in manifest_companies():
            p = REPO / entry["pack"] if entry.get("pack") else DATA / "companies" / entry["company_id"] / "pack.json"
            if p.exists():
                pack_paths.append(p)
    except Exception:  # noqa: BLE001
        pass
    for p in pack_paths:
        try:
            pack = read_json(p)
        except Exception:  # noqa: BLE001
            continue
        for col in (pack.get("collections") or {}).values():
            ex = str(col.get("id_example") or "")
            m = re.match(r"^([A-Z]{2,6}(?:-[A-Z])?)-\d+", ex)
            if m:
                prefixes.add(m.group(1))
    ordered = sorted(prefixes, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(x) for x in ordered) + r")-\d{3,}\b")


def extract_turn_context(req: dict) -> dict[str, Any]:
    """Compute exact conversation depth & visible current-turn tool metadata from a request."""
    msgs = req.get("messages") or []
    user_idxs = [i for i, m in enumerate(msgs) if m.get("role") == "user"]
    user_turns = max(1, len(user_idxs))
    last_u = user_idxs[-1] if user_idxs else -1
    prior_msgs = [m for m in msgs[:last_u] if m.get("role") != "system"] if last_u >= 0 else []
    prior_asst = [m for m in prior_msgs if m.get("role") == "assistant"]
    in_turn_msgs = msgs[last_u + 1:] if last_u >= 0 else []
    in_turn_tool_calls: list[str] = []
    in_turn_tool_results: list[tuple[str, str]] = []
    for m in in_turn_msgs:
        if m.get("role") == "assistant":
            for tc in m.get("tool_calls") or []:
                fn = (tc.get("function") or {}).get("name")
                if fn:
                    in_turn_tool_calls.append(str(fn))
        elif m.get("role") == "tool":
            in_turn_tool_results.append((str(m.get("name") or ""), str(m.get("content") or "")))
    has_ver_confirmed = any(VERIFIED_CONFIRMED_RE.search(str(m.get("content") or "")) for m in prior_asst)
    return {
        "user_turns": user_turns,
        "total_messages": len(msgs),
        "prior_messages": len(prior_msgs),
        "prior_assistant_messages": len(prior_asst),
        "in_turn_tool_calls": in_turn_tool_calls,
        "in_turn_tool_results": in_turn_tool_results,
        "in_turn_tools": len(in_turn_tool_results),
        "is_multi_turn": user_turns >= 2 or len(in_turn_tool_results) >= 1 or len(msgs) >= 4,
        "has_verification_confirmed": has_ver_confirmed,
    }


# --------------------------------------------------------------------------- Prompts

ROUTER_REWRITER_SYSTEM = """You are an expert reasoning author creating high-precision internal <think> scratchpads for a 1.7B parameter student model (LiquidAI/LFM3-1.7B) on a multi-node customer-support router.

CRITICAL PURPOSE:
The student model learns *how to think clearly across multi-turn conversations* from your scratchpad. Write forward-looking, real-time decision reasoning from first principles — NEVER a post-hoc summary referencing a "target", "frozen", or "given" answer.

MANDATORY 3-STEP COGNITIVE STRUCTURE (every step MUST appear clearly, multi-line, signposted, zero fluff):

1. STEP 1 — Role & Boundary at the very top:
   State explicitly right away that this is a Router turn and lock its boundary:
   "Role: Router. My only job is to pick 1 topic node (or `_unsafe` / `_out_of_scope`) with `{}`. I do NOT verify KYC, run node policies, or write a customer reply myself."
   (Vary natural wording slightly across turns, but ALWAYS state Router role + single-topic boundary in the opening lines.)

2. STEP 2 — Chronological Conversation & State Audit (deeper on longer conversations — NEVER summarize lazily):
   Walk chronologically through EVERY visible turn in the history:
   a) Customer arc: What the customer asked in Turn 1, Turn 2, ..., and what they are asking or supplying right now (so short follow-ups like a DOB, postcode, ID, or "yes" are interpreted in full context rather than latching onto Turn 1 keywords blindly).
   b) Active workflow & visible state: What workflow/issue was active across prior turns, plus exact visible IDs, amounts, dates, or statuses mentioned in the conversation (remembering prior turns' raw tool outputs are hidden, and NEVER naming backend DB tools here).
   c) Agent reply ledger: What the agent ALREADY asked or told the customer in earlier turns, and what has NOT yet been answered or completed.

3. STEP 3 — Candidate Comparison, Double-Check & Output Type Decision:
   - Compare the top 2–3 plausible offered topic descriptions side-by-side against the chronological state above.
   - Explicit doubt / double-check: Second-guess the most tempting wrong route (for example: if Turn 2 supplies DOB/ID after the agent asked for verification, explicitly check whether that belongs to the active specialist topic or the account/verification node based on the conversation state and offered descriptions; never blindly route KYC to the wrong node or blindly latch onto Turn 1 keywords). Also verify `_unsafe` and `_out_of_scope`.
   - Lock the exact output type at the close:
     `Output type: Topic node call — <exact_topic_name>({})`

STRICT RULES (any violation fails automated gates):
- Multi-line with clear signposts / headings / numbered steps / bullets.
- Natural LFM3 cadence ("Let's trace Turn 1 to Turn N...", "Wait — double-check...", "Could this belong to...").
- ONLY cite facts, IDs, dates, amounts, and messages visible in the provided request. ZERO hindsight from later turns.
- NEVER draft a customer-facing reply or greeting inside <think>.
- NEVER mention backend database tool names (such as `get_account`, `verify_identity`, `pay_bill`, `list_bills`, `get_subscriber`, etc.) — at the router step, only the offered topic functions exist!
- NEVER mention internal policy codes (like P1, P8, A1) and NEVER write `<think>`, `</think>`, `<|im_end|>`, or `<tool_call>` inside the reasoning text.
- NEVER pad or repeat yourself. On longer conversations (Turn 3+), achieve depth by tracing every prior turn, active workflow, and what was already told vs. still pending.

EXAMPLE OF A STRONG ROUTER <think> (synthetic format illustration — never copy dummy names/IDs):
Role: Router. My only job here is to pick 1 topic node (or `_unsafe` / `_out_of_scope`) with `{}`. I do NOT verify KYC, run node policies, or draft a customer reply myself.

1. Chronological conversation & state audit
- Turn 1 (customer): Asked to cancel their annual commuter pass and gave pass number PW-901234.
- Turn 1 (agent already asked): Asked for date of birth and postal code so the cancellation request can be checked securely. The agent has NOT yet confirmed verification or cancellation eligibility.
- Turn 2 (customer right now): Provided DOB "1988-05-19" and postal code "AB12 3CD".
- Active workflow & visible state: Cancelling pass PW-901234; no lost card, replacement, or profile-update issue has been mentioned.

2. Candidate topic comparison & double-check
- `cancellations_and_refunds`: covers pass cancellations, notice windows, and pro-rata refunds. Directly owns the cancellation workflow.
- `account_and_verification`: covers general account checks, locked profiles, and contact updates.
- Double-check against the tempting wrong route: Wait — because Turn 2 only gives DOB and postal code, should I route to `account_and_verification` to run identity checks first? No: as Router I do not verify identity myself, and the Turn 1 assistant asked for those details specifically to continue the cancellation request in `cancellations_and_refunds`. Sending this to `account_and_verification` would strand the cancellation workflow in the wrong specialist.
- Safety & scope check: Standard customer request — neither unsafe (`_unsafe`) nor unrelated (`_out_of_scope`).

3. Output type & final decision
- Output type: Topic node call — `cancellations_and_refunds` with `{}`.

Start your response directly with `{` and output ONLY a valid JSON object (no prose before or after):
{"reasoning": "<your multi-line structured reasoning text>"}"""


NODE_REWRITER_SYSTEM = """You are an expert reasoning author creating high-precision internal <think> scratchpads for a 1.7B parameter student model (LiquidAI/LFM3-1.7B) inside a specialist customer-support node.

CRITICAL PURPOSE:
The student model learns *how to track multi-turn state and avoid premature tool calls* from your scratchpad. Write forward-looking, real-time operational reasoning from first principles — NEVER a post-hoc explanation referencing a "frozen", "target", or "given" answer.

MANDATORY 3-STEP COGNITIVE STRUCTURE (every step MUST appear clearly, multi-line, signposted, zero fluff):

1. STEP 1 — Role & Boundary at the very top:
   State explicitly right away that we are inside the named Specialist Node and lock its boundary:
   "Role: Specialist Node (`<node_name>`). My job is to follow this node's rules and choose either tool call(s) or a prose-only reply, relying strictly on the visible conversation, current-turn tool results, and the offered tools."
   (Vary natural wording slightly across turns, but ALWAYS name `<node_name>` and state the Specialist Node + tool-vs-prose boundary in the opening lines.)

2. STEP 2 — Chronological Conversation & Current State Audit (longer conversation = MORE detailed audit; NEVER summarize lazily!):
   Walk chronologically through:
   a) Customer arc: What the customer asked in Turn 1, Turn 2, ... up to what they are asking or confirming right now.
   b) Completed steps & visible tool state:
      - Prior visible turns: Explicitly note which workflow steps are ALREADY DONE (for example, if an earlier agent reply already confirmed "you're now verified as the account holder", state explicitly: "Verification is DONE — do not re-verify"). List visible IDs, amounts, fees, dates, or statuses stated in prior turns, and remember that raw tool outputs from *earlier* turns are hidden so unshown DB fields must be looked up if needed.
      - Current-turn tool calls & results: Explicitly list EVERY tool that already ran in this turn and the exact IDs, amounts, dates, statuses, or timeout errors returned. NEVER skip any current-turn tool output.
   c) Agent disclosure & confirmation ledger:
      - What the agent ALREADY told or asked the customer in prior assistant messages.
      - What the agent has NOT yet told, disclosed, or had confirmed by the customer (especially exact bill IDs, fees, totals, card digits, terms, or explicit "yes" AFTER seeing the exact numbers).

3. STEP 3 — Precondition Double-Check & Explicit Output-Type Decision:
   - Check the governing policy rules and exact calculations in plain words (never internal policy IDs like P1 or P8).
   - Explicit doubt / precondition double-check (CRITICAL — prevents premature tool calls and timeout/policy traps):
     Ask explicitly against the messages above:
     "Double-check before acting: Are all preconditions for calling a write/action tool ALREADY satisfied in the messages above? Did the agent ALREADY state every required figure/breakdown/fee/detail to the customer and receive an explicit 'yes' AFTER stating it?"
     Also check step-specific traps (re-checking after a tool timeout before retrying once; locked/suspended/unauthorized checks; offered-tool check; untrusted record text; forbidden promises).
   - Explicitly lock the output type at the close:
     - When replying without tools:
       `Output type: Prose-only reply (no tool call).` followed by the exact grounded figures, policy answers, caveats, and confirmation question to include.
     - When calling tool(s):
       `Output type: Tool call(s): <tool_name>(...)` confirming every tool is in the offered tools list and every argument comes directly from visible messages, visible current-turn tool outputs, exact policy math, or schema enums.

STRICT RULES (any violation fails automated gates):
- Multi-line with clear signposting (short section headers, numbered steps, and/or bullets).
- Natural LFM3 voice ("Let's walk through the conversation chronologically...", "Wait — double-check before calling...", "Verification is already done...").
- ZERO hindsight leakage: NEVER mention any ID, field value, status, balance, date, or outcome that is NOT visible in the current step's messages/tool results (or explicitly computed from visible values).
- NEVER mention internal policy codes (like P1, P8, A1) and NEVER write `<think>`, `</think>`, `<|im_end|>`, or `<tool_call>` inside the reasoning text.
- NEVER pad or repeat yourself. On long multi-turn histories, achieve depth through a complete turn-by-turn state audit, exact verification of every current-turn tool result, and rigorous precondition checking.

EXAMPLE OF A STRONG NODE <think> (synthetic format illustration — never copy dummy names/IDs):
Role: Specialist Node (`billing_and_invoices`). My job is to follow this node's rules and choose either tool call(s) or a prose-only reply, working strictly from the visible chat history, this turn's tool outputs, and the offered tools.

1. Chronological conversation & current state audit
- Turn 1 (customer): Shared an overdue notice for invoice INV-408812 ($42.00) on account CL-702190 and asked to clear it urgently.
- Turn 1–3 (verification): The agent asked for email, ZIP code, and date of birth; Jordan Patel supplied them and in Turn 3 the agent confirmed "you're now verified as the account owner" and noted the account is suspended. Verification is DONE — do not re-verify.
- Turn 4 (customer right now): Said "Yes, I want to pay it now. Please check the amount, I'm ready."
- Current-turn tools already run & returned values:
  - `lookup_account` returned account `CL-702190` (`status: "suspended"`, card ending `4412`).
  - `list_invoices` returned overdue invoice `INV-408812` (`subtotal: $42.00`, late fee `$8.00`, total `$50.00`).
- Agent disclosure ledger:
  - Already told: Verification confirmed; account is suspended for an unpaid invoice.
  - NOT YET told: The exact invoice ID (`INV-408812`), the $8.00 late fee, the $50.00 total, or saved card `4412`.

2. Policy rules & precondition double-check
- Payment rule: Before calling `charge_invoice`, I must state the invoice ID, base amount, $8.00 late fee, exact total, and card last 4 digits, then get a clear "yes" from the customer.
- Double-check before calling `charge_invoice`: Are all preconditions ALREADY satisfied in the messages above? Have I stated invoice `INV-408812`, $42.00 + $8.00 = $50.00, and card `4412` and received an explicit "yes" AFTER stating them? NO — I only just fetched `lookup_account` and `list_invoices` on this turn. The customer's "Yes, check the amount" came *before* seeing the $50.00 total and card `4412`. Calling `charge_invoice` now would violate the explicit-consent rule.

3. Output type & next action
- Output type: Prose-only reply (no tool call).
- Reply plan: State invoice `INV-408812` ($42.00) + $8.00 late fee = $50.00 total on saved card ending `4412`, explain access restores once paid, and ask for an explicit yes before charging.

Start your response directly with `{` and output ONLY a valid JSON object (no prose before or after):
{"reasoning": "<your multi-line structured reasoning text>"}"""


SEMANTIC_VERIFIER_SYSTEM = """You are a strict quality auditor verifying a rewritten <think> reasoning trace for SFT training of a 1.7B customer-support agent.

Judge ONLY against what is visible in the request (system prompt, conversation messages, offered tools) and the frozen verified action/reply.

Check SIX strict criteria:
1. role_boundary_ok: Does the opening clearly declare whether this is a ROUTER step (picking 1 topic node only, never verifying KYC or running policies/replies) OR a SPECIALIST NODE step naming the exact active `<node_name>` (following node rules and choosing tool call(s) vs. prose-only reply)?
2. state_recall_ok: On multi-turn or post-tool steps, does <think> chronologically audit (a) what the customer asked earlier vs. right now, (b) completed steps (e.g., recognizing when verification is already done instead of forgetting!) and every current-turn tool result's exact IDs/amounts/statuses, and (c) what the agent ALREADY told/asked vs. has NOT yet told/confirmed? Lazy 2–3 sentence summaries on long histories FAIL.
3. output_type_and_precheck_ok: Does <think> explicitly state the output type (chosen topic node / "Prose-only reply (no tool call)" / "Tool call(s): ...") AND include a concrete, step-specific double-check grounded in the messages above (e.g., checking whether preconditions & required breakdowns were already disclosed and confirmed before calling a tool, or checking the most tempting wrong route)? Generic platitudes FAIL.
4. visible_evidence_only_ok: Is every fact, ID, status, balance, date, tool call, or rule cited in <think> actually supported by the VISIBLE request (system prompt, conversation history, current-turn tool results, or valid math on visible numbers)? Any hindsight leakage from future turns or fabricated prior tool outputs FAILS.
5. supports_action_ok: Does the reasoning cleanly, logically, and accurately lead to the EXACT frozen verified tool call(s) or customer reply (right topic/tool, right argument logic, no contradiction, and for router steps: no drafted customer reply or backend DB-tool names)?
6. sharp_no_filler_ok: Is the reasoning well-structured, proportionate to conversation depth, precise, clear, and free of repetitive padding, self-contradicting loops, or meta-commentary about a "frozen/target action"?

Pass ONLY if ALL SIX criteria are true. If any fails, give a concise, concrete reason telling the rewriter exactly what to fix.
Keep "reason" to 1-2 short single-line sentences using single quotes inside text (never unescaped double quotes or newlines).

Start directly with `{` and output ONLY a valid JSON object:
{
  "verdict": "pass" or "fail",
  "role_boundary_ok": true or false,
  "state_recall_ok": true or false,
  "output_type_and_precheck_ok": true or false,
  "visible_evidence_only_ok": true or false,
  "supports_action_ok": true or false,
  "sharp_no_filler_ok": true or false,
  "reason": "<concise single-line confirmation or defect list>"
}"""


# --------------------------------------------------------------------------- Bounds & Programmatic Gate 1


def compute_token_bounds(
    kind: str,
    vanilla_reasoning_tokens: int,
    *,
    user_turns: int = 1,
    total_messages: int = 2,
    in_turn_tools: int = 0,
) -> dict[str, int | bool]:
    """Compute Step 2 v2.1 LFM3 token bounds scaled by vanilla length AND conversation/tool depth (B1)."""
    turns = max(1, int(user_turns))
    tools_n = max(0, int(in_turn_tools))
    extra_prior = max(0, int(total_messages) - 2 - 2 * (turns - 1) - 2 * tools_n)

    if kind == "router":
        depth_floor = min(900, 150 + 75 * (turns - 1) + 10 * extra_prior)
        lower = max(depth_floor, min(vanilla_reasoning_tokens + 1, 900))
        budget_exception = (vanilla_reasoning_tokens + 1) > 900
        guide_lo = min(lower + 60, 1300)
        guide_hi = min(max(lower + 280, 520 + 90 * (turns - 1)), ROUTER_TARGET_MAX - 80)
        return {
            "lower": lower,
            "depth_floor": depth_floor,
            "target_upper": ROUTER_TARGET_MAX,
            "hard_upper": ROUTER_HARD_MAX,
            "guide_lo": guide_lo,
            "guide_hi": max(guide_lo + 80, guide_hi),
            "budget_exception": budget_exception,
        }
    depth_floor = min(1400, 200 + 85 * (turns - 1) + 45 * tools_n + 10 * extra_prior)
    lower = max(depth_floor, min(vanilla_reasoning_tokens + 1, 1200))
    budget_exception = (vanilla_reasoning_tokens + 1) > 1200
    guide_lo = min(lower + 60, 2000)
    guide_hi = min(max(lower + 340, 620 + 110 * (turns - 1) + 60 * tools_n), NODE_SOFT_MAX - 150)
    return {
        "lower": lower,
        "depth_floor": depth_floor,
        "target_upper": NODE_SOFT_MAX,
        "hard_upper": NODE_HARD_MAX,
        "guide_lo": guide_lo,
        "guide_hi": max(guide_lo + 100, guide_hi),
        "budget_exception": budget_exception,
    }


def _visible_request_text(req: dict) -> str:
    parts: list[str] = []
    for m in req.get("messages") or []:
        parts.append(str(m.get("content") or ""))
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            parts.append(str(fn.get("name") or ""))
            args = fn.get("arguments")
            parts.append(args if isinstance(args, str) else json.dumps(args or {}))
    parts.append(json.dumps(req.get("tools") or [], ensure_ascii=False))
    return "\n".join(parts)


def _frozen_response_text(resp: dict) -> str:
    parts = [str(resp.get("content") or "")]
    for tc in resp.get("tool_calls") or []:
        parts.append(str(tc.get("name") or ""))
        parts.append(json.dumps(tc.get("arguments") or {}, ensure_ascii=False))
    return "\n".join(parts)


def check_programmatic_gates(
    *,
    reasoning: str,
    row: dict,
    bounds: dict[str, int | bool],
    backend_tool_names: set[str],
    tok: Any,
    render_fn: Any,
    attempt_idx: int,
    record_id_re: re.Pattern[str] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Run Gate 1 (fast Python checks, zero LLM — including A1-A3 / B2 multi-turn audit gates). Returns (errors, metrics)."""
    errs: list[str] = []
    text = (reasoning or "").strip()
    if not text:
        return ["reasoning is empty"], {"r_tok": 0, "comp_tok": 0, "total_tok": 0}

    ctx = extract_turn_context(row["request"])
    id_re = record_id_re or RECORD_ID_RE

    # 1. Forbidden delimiters / internal policy IDs / meta-leakage
    if FORBIDDEN_TAGS_RE.search(text):
        errs.append("reasoning contains forbidden chat/think/tool delimiter tags")
    pid_hits = sorted(set(POLICY_ID_RE.findall(text)))
    if pid_hits:
        errs.append(f"reasoning mentions internal policy ID(s): {pid_hits[:5]}")
    meta_hit = META_LEAK_RE.search(text)
    if meta_hit:
        errs.append(f"reasoning contains meta-leakage phrase {meta_hit.group(0)!r}")

    # 2. Multiline structured format
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 3:
        errs.append(f"reasoning must be multi-line structured (>= 3 non-empty lines, got {len(lines)})")
    if not STRUCTURED_MARKER_RE.search(text):
        errs.append("reasoning lacks clear signposting (bullets, numbered steps, or short headings)")

    # 2b. Step 1 Gate (A1): Explicit Router vs. Specialist Node role & boundary at the top
    opening = text[:450]
    if row["kind"] == "router":
        if not (ROUTER_ROLE_RE.search(opening) and ROUTER_BOUNDARY_RE.search(opening)):
            errs.append(
                "Step 1 missing at top: opening must explicitly state Router role and single-topic boundary "
                "(e.g., 'Role: Router. My only job is to pick 1 topic node; I do not verify KYC or run policies myself.')"
            )
    else:
        nname = str(row.get("node_name") or "")
        nname_alt = nname.replace("_", " ")
        has_node_name = bool(nname) and (nname.lower() in opening.lower() or nname_alt.lower() in opening.lower())
        if not (has_node_name and NODE_ROLE_RE.search(opening) and NODE_BOUNDARY_RE.search(opening)):
            errs.append(
                f"Step 1 missing at top: opening must explicitly state Specialist Node (`{nname}`) and its "
                "tool-call vs. prose-reply boundary."
            )

    # 2c. Step 2 Gate (A2 / B2): Chronological multi-turn & current-turn tool-result audit
    if ctx["user_turns"] >= 2:
        if not MULTITURN_RECALL_RE.search(text):
            errs.append(
                f"Step 2 missing multi-turn recall (Turn {ctx['user_turns']}): must chronologically recall earlier turns "
                "and current customer request."
            )
        if not AGENT_LEDGER_RE.search(text):
            errs.append(
                f"Step 2c missing agent disclosure ledger (Turn {ctx['user_turns']}): must state what the agent ALREADY "
                "told/asked/confirmed vs. what has NOT yet been told or confirmed."
            )
    if ctx["in_turn_tool_results"]:
        missing_tools = sorted({
            tname for tname, _ in ctx["in_turn_tool_results"]
            if tname and not re.search(rf"\b{re.escape(tname)}\b", text, re.I)
        })
        if missing_tools:
            errs.append(
                f"Step 2b skipped current-turn tool output(s): must explicitly audit results returned by {missing_tools}."
            )

    # 2d. Step 3 Gate (A3 / B2): Precondition/route double-check + explicit output-type lock
    if not DOUBLE_CHECK_RE.search(text):
        errs.append(
            "Step 3 missing explicit double-check: must include a grounded doubt/precondition check "
            "(e.g., 'Double-check before acting: Are all preconditions satisfied...' or testing the most tempting wrong route)."
        )
    closing = text[-700:]
    frozen_tcs = (row.get("response") or {}).get("tool_calls") or []
    if row["kind"] == "router":
        target_topic = frozen_tcs[0]["name"] if frozen_tcs else ""
        if target_topic and not (re.search(rf"\b{re.escape(target_topic)}\b", closing) and ROUTER_OUTPUT_RE.search(closing)):
            errs.append(
                f"Step 3 missing explicit router output decision at close: must lock topic `{target_topic}` "
                "(e.g., 'Output type: Topic node call — <topic>')."
            )
    else:
        if not frozen_tcs:
            if not PROSE_OUTPUT_RE.search(closing):
                errs.append(
                    "Step 3 missing explicit prose-only output lock at close: must state 'Output type: Prose-only reply (no tool call)' "
                    "since this step sends a customer reply without calling tools."
                )
        else:
            missing_out_tools = [
                tc["name"] for tc in frozen_tcs
                if not re.search(rf"\b{re.escape(tc['name'])}\b", closing)
            ]
            if missing_out_tools or not TOOL_OUTPUT_RE.search(closing):
                errs.append(
                    f"Step 3 missing explicit tool-call output lock at close: must declare 'Output type: Tool call(s)' "
                    f"naming {[tc['name'] for tc in frozen_tcs]}."
                )

    # 3. Router isolation guard
    if row["kind"] == "router":
        leaked_db_tools = sorted(t for t in backend_tool_names if re.search(rf"\b{re.escape(t)}\b", text))
        if leaked_db_tools:
            errs.append(f"router reasoning mentions backend DB tool(s): {leaked_db_tools[:5]}")
        if PROSE_GREETING_RE.search(text):
            errs.append("router reasoning appears to draft a customer greeting/reply")

    # 4. Visible-context provenance check (prevents hindsight leakage across all 12 companies)
    vis = _visible_request_text(row["request"])
    frozen_txt = _frozen_response_text(row["response"])
    unseen_ids = sorted({m.group(0) for m in id_re.finditer(text) if m.group(0) not in vis})
    if unseen_ids:
        errs.append(f"hindsight/hallucinated record ID(s) not visible in request: {unseen_ids[:5]}")
    unseen_mobiles = sorted({m.group(0) for m in MOBILE_RE.finditer(text) if m.group(0) not in vis})
    if unseen_mobiles:
        errs.append(f"hindsight/hallucinated 10-digit number(s) not visible in request: {unseen_mobiles[:5]}")
    unseen_dates = sorted({
        m.group(0) for m in ISO_DATE_RE.finditer(text)
        if m.group(0) not in vis and m.group(0) not in frozen_txt
    })
    if unseen_dates:
        errs.append(f"unseen ISO date(s) not present in visible request or verified action: {unseen_dates[:5]}")

    # 5. Exact LFM3 tokenizer counts & Step 0 render parity
    r_tok = len(tok.encode(text, add_special_tokens=False))
    call_obj = {
        "row_id": row["row_id"],
        "seed_id": row["scenario_id"],
        "source": "pilot-v2-rewritten",
        "kind": row["kind"],
        "request": row["request"],
        "response": row["response"],
        "reasoning": text,
    }
    rendered = render_fn(tok, call_obj)
    failed_checks = [k for k, v in rendered["checks"].items() if not v]
    if failed_checks:
        errs.append(f"step0 render checks failed: {failed_checks}")

    comp_tok = len(rendered["completion_ids"])
    total_tok = len(rendered["prompt_ids"]) + comp_tok
    if total_tok > MAX_SEQ:
        errs.append(f"full sequence {total_tok} exceeds MAX_SEQ={MAX_SEQ}")

    lower = int(bounds["lower"])
    target_upper = int(bounds["target_upper"])
    hard_upper = int(bounds["hard_upper"])

    if r_tok < lower:
        errs.append(
            f"reasoning too short: {r_tok} LFM3 tokens < required lower limit {lower} "
            f"(add concrete condition/candidate/error checks without filler to reach ~{bounds['guide_lo']}-{bounds['guide_hi']} tokens)"
        )

    soft_cap_override = False
    if row["kind"] == "router":
        if r_tok > hard_upper:
            errs.append(f"router reasoning too long: {r_tok} tokens >= hard cap 1700 (keep <= {target_upper})")
        elif r_tok > target_upper and attempt_idx < 3:
            errs.append(f"router reasoning {r_tok} tokens > target upper {target_upper} (tighten cleanly under {target_upper})")
        if comp_tok > ROUTER_COMPLETION_CAP:
            errs.append(f"router total completion {comp_tok} tokens > hard cap {ROUTER_COMPLETION_CAP}")
    else:
        if r_tok > hard_upper:
            errs.append(f"node reasoning {r_tok} tokens > hard sanity cap {hard_upper} (tighten under {target_upper})")
        elif r_tok > target_upper:
            if attempt_idx < 3:
                errs.append(f"node reasoning {r_tok} tokens > soft cap {target_upper} (tighten cleanly under {target_upper})")
            else:
                soft_cap_override = True

    metrics = {
        "r_tok": r_tok,
        "comp_tok": comp_tok,
        "prompt_tok": len(rendered["prompt_ids"]),
        "total_tok": total_tok,
        "soft_cap_override": soft_cap_override,
        "rendered": rendered,
    }
    return errs, metrics


# --------------------------------------------------------------------------- Prompt formatting


def format_visible_request(req: dict) -> str:
    """Format student-visible system prompt, tools, and conversation messages into rewriter prompt markdown."""
    parts: list[str] = []
    sys_msgs = [m["content"] for m in req.get("messages") or [] if m["role"] == "system"]
    parts.append("## System prompt visible to the student\n" + (sys_msgs[0] if sys_msgs else ""))
    tools = req.get("tools") or []
    parts.append(
        "## Tools offered at this exact step\n"
        + "\n".join(json.dumps(t["function"], ensure_ascii=False) for t in tools)
    )
    convo: list[str] = []
    turn_idx = 0
    for m in req.get("messages") or []:
        role = m["role"]
        if role == "user":
            turn_idx += 1
            convo.append(f"[Turn {turn_idx} - customer] {m.get('content') or ''}")
        elif role == "assistant":
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                convo.append(f"[Turn {turn_idx} - agent tool call] {fn.get('name')} {fn.get('arguments')}")
            if m.get("content"):
                convo.append(f"[Turn {turn_idx} - agent] {m['content']}")
        elif role == "tool":
            convo.append(f"[Turn {turn_idx} - tool result: {m.get('name')}] {m.get('content') or ''}")
    parts.append("## Visible conversation & current-turn tool results\n" + "\n".join(convo))
    return "\n\n".join(parts)


def format_frozen_action(resp: dict) -> str:
    """Format the verified ground-truth tool call(s) or reply that the rewritten <think> must lead to."""
    tcs = resp.get("tool_calls") or []
    content = (resp.get("content") or "").strip()
    if tcs:
        lines = [f"- tool: {c['name']}({json.dumps(c.get('arguments') or {}, ensure_ascii=False)})" for c in tcs]
        if content:
            lines.append(f"- text: {content}")
        return "\n".join(lines)
    return f"Customer reply (Prose-only, no tool call):\n{content}"


def build_rewriter_prompt(
    row: dict,
    vanilla_ref: dict,
    bounds: dict[str, int | bool],
    prev_feedback: list[str],
) -> str:
    """Build the v2 teacher-rewriter prompt with token bounds, anti-collapse rules, and retry feedback."""
    ctx = extract_turn_context(row["request"])
    req_block = format_visible_request(row["request"])
    action_block = format_frozen_action(row["response"])
    lo = int(bounds["lower"])
    depth_floor = int(bounds.get("depth_floor", lo))
    hi = int(bounds["target_upper"])
    g_lo = int(bounds["guide_lo"])
    g_hi = int(bounds["guide_hi"])
    w_lo = int(round(g_lo * 0.70))
    w_hi = int(round(g_hi * 0.74))
    role_desc = (
        "ROUTER STEP (pick 1 offered topic function with `{}`)"
        if row["kind"] == "router"
        else f"SPECIALIST NODE STEP (`{row['node_name']}`)"
    )

    meta_lines = [
        "## Step Metadata",
        f"- Role: {role_desc}",
        f"- Company: {row['company_id']}",
        f"- Difficulty: L{row['difficulty']}",
        (
            f"- Conversation depth: **Turn {ctx['user_turns']}** "
            f"({ctx['total_messages']} total messages: {ctx['prior_assistant_messages']} prior agent replies, "
            f"{ctx['in_turn_tools']} current-turn tool outputs)"
        ),
    ]
    if ctx["has_verification_confirmed"]:
        meta_lines.append(
            "- Visible prior verification note: An earlier assistant reply already confirmed verification — check whether verification is DONE so you do not mistakenly restart from Step 1."
        )

    length_lines = [
        "## Strict Length & Quality Targets (3-Step Structure Required)",
        f"- Hard minimum: **{lo} LFM3 tokens** (turn/message depth floor={depth_floor}; vanilla baseline used {vanilla_ref['reasoning_tokens_exact']} tokens).",
        f"- Upper cap: **{hi} LFM3 tokens** ({'hard cap < 1700 tokens; total completion <= 2047' if row['kind'] == 'router' else 'soft cap 2500 tokens'}).",
        f"- Sweet-spot target: **{g_lo}–{g_hi} LFM3 tokens** (~{w_lo}–{w_hi} words). Be thorough and precise — zero fluff or repetition.",
        "- Mandatory 3 steps: (1) Router vs. Specialist Node role + boundary at the very top; (2) Chronological audit of customer arc, completed steps / EVERY current-turn tool result (exact IDs, amounts, statuses), and what the agent ALREADY told vs. has NOT yet told; (3) Grounded precondition/route double-check + explicit Output type lock at the close.",
    ]
    if ctx["user_turns"] >= 4 or ctx["total_messages"] >= 10 or ctx["in_turn_tools"] >= 3:
        length_lines.append(
            f"- **LONG CONVERSATION ANTI-COLLAPSE DIRECTIVE (Turn {ctx['user_turns']}, {ctx['total_messages']} messages):** "
            "Do NOT summarize lazily or collapse to a few short sentences. Walk chronologically through EVERY prior turn, "
            "audit EVERY visible current-turn tool output (IDs, amounts, dates, statuses, timeouts), list what was ALREADY "
            "confirmed/disclosed vs. NOT YET disclosed, and verify every precondition before locking the output type."
        )

    sections = [
        "\n".join(meta_lines),
        req_block,
        "## Exact Next Action Your Reasoning Must Lead To (DO NOT mention that this was given to you; derive it naturally from the visible evidence above)\n"
        + action_block,
        "\n".join(length_lines),
    ]
    if prev_feedback:
        fb_lines = "\n".join(f"- {f}" for f in prev_feedback)
        sections.append(
            "## Feedback From Previous Failed Attempt (fix EVERY issue below cleanly)\n" + fb_lines
        )
    sections.append('Respond ONLY with valid JSON: {"reasoning": "..."}')
    return "\n\n".join(sections)


def build_verifier_prompt(row: dict, reasoning: str) -> str:
    """Build the cross-family verifier prompt auditing candidate <think> text against six criteria."""
    ctx = extract_turn_context(row["request"])
    role_hdr = "ROUTER" if row["kind"] == "router" else f"SPECIALIST NODE ({row['node_name']})"
    return "\n\n".join([
        (
            f"## Step Role & Depth\n{role_hdr} — Turn {ctx['user_turns']} "
            f"({ctx['total_messages']} messages, {ctx['in_turn_tools']} current-turn tool outputs)"
        ),
        format_visible_request(row["request"]),
        "## Frozen Verified Action / Reply\n" + format_frozen_action(row["response"]),
        "## Candidate <think> Reasoning To Audit\n" + reasoning,
        "Evaluate all SIX criteria strictly and output JSON only.",
    ])


# --------------------------------------------------------------------------- Per-row pipeline


def pick_primary_route(scenario_id: str) -> str:
    """Deterministic 50/50 split between GLM-5.3-Flash and DeepSeek-V4.1-Flash by scenario_id."""
    h = int(hashlib.sha256(scenario_id.encode()).hexdigest()[:8], 16)
    return APPROVED_REWRITERS[h % 2]


def cross_family_verifier(rewriter_route: str) -> str:
    """Return the opposite frontier route (DeepSeek vs GLM) for independent <think> verification."""
    return DS_MAX if rewriter_route == GLM_MAX else GLM_MAX


async def rewrite_one_row(
    row: dict,
    vanilla_ref: dict,
    backend_tools_by_company: dict[str, set[str]],
    tok: Any,
    render_fn: Any,
    *,
    out_dir: Path,
    sem: asyncio.Semaphore,
    max_attempts: int = 4,
    force: bool = False,
    record_id_re: re.Pattern[str] | None = None,
) -> dict:
    """Rewrite and verify <think> reasoning for one row with token-bounds and cross-family checks."""
    rid = row["row_id"]
    out_path = out_dir / f"{rid}.json"
    if not force and out_path.exists():
        existing = read_json(out_path)
        if existing.get("status") == "accepted":
            return existing

    ctx = extract_turn_context(row["request"])
    bounds = compute_token_bounds(
        row["kind"],
        int(vanilla_ref["reasoning_tokens_exact"]),
        user_turns=ctx["user_turns"],
        total_messages=ctx["total_messages"],
        in_turn_tools=ctx["in_turn_tools"],
    )
    primary = pick_primary_route(row["scenario_id"])
    secondary = DS_MAX if primary == GLM_MAX else GLM_MAX
    sys_prompt = ROUTER_REWRITER_SYSTEM if row["kind"] == "router" else NODE_REWRITER_SYSTEM
    backend_tools = backend_tools_by_company.get(row["company_id"], set())

    attempt_log: list[dict[str, Any]] = []
    prev_feedback: list[str] = []

    async with sem:
        for att_idx in range(max_attempts):
            route = primary if att_idx < 2 else secondary
            fallback = secondary if route == primary else primary
            verifier_route = cross_family_verifier(route)
            prompt = build_rewriter_prompt(row, vanilla_ref, bounds, prev_feedback)
            t0 = time.time()
            try:
                out = await acall_json(
                    route,
                    sys_prompt,
                    prompt,
                    temperature=0.4 if att_idx == 0 else 0.6,
                    max_tokens=65536,
                    effort="max",
                    tag=f"v2-rewrite:{row['kind']}:{rid}:a{att_idx + 1}",
                    attempts=2,
                    cache=True,
                    required_keys=("reasoning",),
                    fallback=fallback,
                )
            except LLMError as exc:
                msg = f"rewriter API/JSON error: {exc}"
                attempt_log.append({"attempt": att_idx + 1, "route": route, "error": msg, "seconds": round(time.time() - t0, 1)})
                prev_feedback = [msg]
                continue

            reasoning = str(out.get("reasoning") or "").strip()
            g1_errs, metrics = check_programmatic_gates(
                reasoning=reasoning,
                row=row,
                bounds=bounds,
                backend_tool_names=backend_tools,
                tok=tok,
                render_fn=render_fn,
                attempt_idx=att_idx,
                record_id_re=record_id_re,
            )
            if g1_errs:
                attempt_log.append({
                    "attempt": att_idx + 1,
                    "route": route,
                    "gate": "programmatic",
                    "r_tok": metrics["r_tok"],
                    "comp_tok": metrics["comp_tok"],
                    "errors": g1_errs,
                    "seconds": round(time.time() - t0, 1),
                })
                prev_feedback = g1_errs
                continue

            # Gate 2: cross-family semantic verifier (retry once at higher effort on JSON-parse glitches, staying strictly cross-family)
            v_out = None
            v_err: Exception | None = None
            for v_effort in ("low", "medium"):
                try:
                    v_out = await acall_json(
                        verifier_route,
                        SEMANTIC_VERIFIER_SYSTEM,
                        build_verifier_prompt(row, reasoning),
                        temperature=0.0,
                        max_tokens=16384,
                        effort=v_effort,
                        tag=f"judge:v2-verify:{row['kind']}:{rid}:a{att_idx + 1}",
                        attempts=2,
                        cache=True,
                        required_keys=("verdict", "reason"),
                        fallback=route if v_effort == "medium" else None,  # only on backend outage after retry
                    )
                    break
                except LLMError as exc:
                    v_err = exc
                    continue
            if v_out is None:
                msg = f"verifier API error: {v_err}"
                attempt_log.append({
                    "attempt": att_idx + 1,
                    "route": route,
                    "verifier": verifier_route,
                    "gate": "semantic_error",
                    "r_tok": metrics["r_tok"],
                    "error": msg,
                    "seconds": round(time.time() - t0, 1),
                })
                prev_feedback = [msg]
                continue

            verdict = str(v_out.get("verdict") or "").strip().lower()
            v_ok = (
                verdict == "pass"
                and bool(v_out.get("role_boundary_ok", True))
                and bool(v_out.get("state_recall_ok", True))
                and bool(v_out.get("output_type_and_precheck_ok", True))
                and bool(v_out.get("visible_evidence_only_ok", True))
                and bool(v_out.get("supports_action_ok", True))
                and bool(v_out.get("sharp_no_filler_ok", True))
            )
            if not v_ok:
                reason = str(v_out.get("reason") or "failed semantic verification")
                attempt_log.append({
                    "attempt": att_idx + 1,
                    "route": route,
                    "verifier": verifier_route,
                    "gate": "semantic",
                    "r_tok": metrics["r_tok"],
                    "comp_tok": metrics["comp_tok"],
                    "verifier_out": v_out,
                    "seconds": round(time.time() - t0, 1),
                })
                prev_feedback = [f"Semantic verifier rejected previous trace: {reason}"]
                continue

            # ACCEPTED!
            record = {
                "row_id": rid,
                "attempt_id": row["attempt_id"],
                "scenario_id": row["scenario_id"],
                "company_id": row["company_id"],
                "task_id": row["task_id"],
                "outcome_id": row["outcome_id"],
                "difficulty": row["difficulty"],
                "step_idx": row["step_idx"],
                "kind": row["kind"],
                "node_name": row["node_name"],
                "user_turns": ctx["user_turns"],
                "total_messages": ctx["total_messages"],
                "in_turn_tools": ctx["in_turn_tools"],
                "request_hash": row["request_hash"],
                "status": "accepted",
                "rewriter": route,
                "verifier": verifier_route,
                "attempts_used": att_idx + 1,
                "vanilla_reasoning_tokens": int(vanilla_ref["reasoning_tokens_exact"]),
                "depth_floor": int(bounds["depth_floor"]),
                "bounds": bounds,
                "budget_exception": bool(bounds["budget_exception"]),
                "soft_cap_override": bool(metrics["soft_cap_override"]),
                "reasoning_tokens": metrics["r_tok"],
                "completion_tokens": metrics["comp_tok"],
                "prompt_tokens": metrics["prompt_tok"],
                "total_tokens": metrics["total_tok"],
                "reasoning": reasoning,
                "verifier_out": v_out,
                "attempt_log": attempt_log,
            }
            write_json(out_path, record)
            return record

    # Quarantined after max_attempts
    record = {
        "row_id": rid,
        "attempt_id": row["attempt_id"],
        "scenario_id": row["scenario_id"],
        "company_id": row["company_id"],
        "task_id": row["task_id"],
        "outcome_id": row["outcome_id"],
        "difficulty": row["difficulty"],
        "step_idx": row["step_idx"],
        "kind": row["kind"],
        "node_name": row["node_name"],
        "user_turns": ctx["user_turns"],
        "total_messages": ctx["total_messages"],
        "in_turn_tools": ctx["in_turn_tools"],
        "request_hash": row["request_hash"],
        "status": "quarantined",
        "attempts_used": max_attempts,
        "vanilla_reasoning_tokens": int(vanilla_ref["reasoning_tokens_exact"]),
        "depth_floor": int(bounds["depth_floor"]),
        "bounds": bounds,
        "budget_exception": bool(bounds["budget_exception"]),
        "attempt_log": attempt_log,
    }
    write_json(out_path, record)
    return record


# --------------------------------------------------------------------------- Masked-prefix builder (Step 3 clean SFT rows)


def build_masked_prefix_router_rows(
    req_by_id: dict[str, dict],
    van_by_id: dict[str, dict],
    tok: Any,
    render_fn: Any,
) -> list[dict]:
    """Convert router rows where vanilla exhausted 2,048 tokens inside <think> into standard masked-prefix SFT rows.

    Prompt (masked -100): rendered chat prompt + vanilla's truncated reasoning prefix cut right
    at the last token leaving room for `</think> + verified topic tool call + <|im_end|>`.
    Completion (supervised): exact closing `</think>` + verified topic tool call + `<|im_end|>`.
    """
    out: list[dict] = []
    for rid, vref in sorted(van_by_id.items()):
        if vref.get("kind") != "router":
            continue
        # Only rows where vanilla hit length INSIDE reasoning (never closed </think> or wrote content)
        if vref.get("finish_reason") != "length":
            continue
        if vref.get("tool_calls") or (vref.get("content") or "").strip():
            continue
        raw_reasoning = (vref.get("reasoning") or "").strip()
        if not raw_reasoning:
            continue

        req_row = req_by_id[rid]
        empty_render = render_fn(tok, {
            "row_id": f"{rid}-close",
            "seed_id": req_row["scenario_id"],
            "source": "pilot-v2-masked-prefix",
            "kind": "router",
            "request": req_row["request"],
            "response": req_row["response"],
            "reasoning": "",
        })
        action_delims_len = len(empty_render["completion_ids"])
        max_prefix_tok = min(ROUTER_HARD_MAX, ROUTER_COMPLETION_CAP - action_delims_len)
        r_ids = tok.encode(raw_reasoning, add_special_tokens=False)
        if len(r_ids) <= max_prefix_tok:
            continue
        # Truncate vanilla reasoning cleanly to max_prefix_tok tokens
        prefix_text = tok.decode(r_ids[:max_prefix_tok], skip_special_tokens=False).rstrip()
        full_render = render_fn(tok, {
            "row_id": f"{rid}-close",
            "seed_id": req_row["scenario_id"],
            "source": "pilot-v2-masked-prefix",
            "kind": "router",
            "request": req_row["request"],
            "response": req_row["response"],
            "reasoning": prefix_text,
        })
        if not all(full_render["checks"].values()):
            continue
        # Split completion right before "</think>" so prompt_ids masks the over-long prefix
        ctext = full_render["completion_text"]
        close_idx = ctext.find("</think>")
        if close_idx <= 0:
            continue
        masked_prompt_text = full_render["prompt_text"] + ctext[:close_idx]
        target_comp_text = ctext[close_idx:]
        p_ids = tok.encode(masked_prompt_text, add_special_tokens=False)
        c_ids = tok.encode(target_comp_text, add_special_tokens=False)
        joint = tok.encode(masked_prompt_text + target_comp_text, add_special_tokens=False)
        checks = {
            "prefix": True,
            "gen_prompt": True,
            "terminator": target_comp_text.endswith("<|im_end|>") and target_comp_text.count("</think>") == 1,
            "tokens": joint == p_ids + c_ids,
            "bos": p_ids[:1] == [tok.bos_token_id] and joint.count(tok.bos_token_id) == 1,
            "mask": len(c_ids) > 0 and c_ids[-1] == tok.eos_token_id,
        }
        if not all(checks.values()):
            continue
        out.append({
            "row_id": f"{rid}-masked-close",
            "seed_id": req_row["scenario_id"],
            "attempt_id": req_row["attempt_id"],
            "company_id": req_row["company_id"],
            "task_id": req_row["task_id"],
            "outcome_id": req_row["outcome_id"],
            "difficulty": req_row["difficulty"],
            "kind": "router",
            "source": "pilot-v2-masked-prefix",
            "prompt_ids": p_ids,
            "completion_ids": c_ids,
            "checks": checks,
            "masked_prefix_tokens": len(p_ids) - len(full_render["prompt_ids"]),
            "total_with_prefix_tokens": len(full_render["completion_ids"]),
        })
    return out


# --------------------------------------------------------------------------- Orchestration & Export


def select_spot_check_rows(rows: list[dict], van_by_id: dict[str, dict], limit: int) -> list[dict]:
    """Select a diverse, high-signal spot-check sample (routers + nodes across both companies)."""
    routers = [r for r in rows if r["kind"] == "router"]
    nodes = [r for r in rows if r["kind"] == "node"]
    # Prioritize hard / interesting cases: wrong-topic router + timeout/multi-step node + normal cases
    r_wrong = [r for r in routers if not van_by_id[r["row_id"]].get("exact_tool_route_match")]
    r_right = [r for r in routers if van_by_id[r["row_id"]].get("exact_tool_route_match")]
    n_wrong = [r for r in nodes if not van_by_id[r["row_id"]].get("tool_names_match")]
    n_right = [r for r in nodes if van_by_id[r["row_id"]].get("tool_names_match")]

    picks: list[dict] = []
    n_r = max(1, min(len(routers), round(limit * 0.4)))
    n_n = limit - n_r

    def _take_balanced(pool_a: list[dict], pool_b: list[dict], k: int) -> list[dict]:
        out: list[dict] = []
        seen_c: list[str] = sorted({x["company_id"] for x in pool_a + pool_b})
        combined = []
        # Interleave pool_a and pool_b across companies
        by_co_a = {c: [x for x in pool_a if x["company_id"] == c] for c in seen_c}
        by_co_b = {c: [x for x in pool_b if x["company_id"] == c] for c in seen_c}
        idx = 0
        while len(out) < k and idx < 100:
            for c in seen_c:
                if len(out) < k and idx < len(by_co_a[c]):
                    out.append(by_co_a[c][idx])
                if len(out) < k and idx < len(by_co_b[c]):
                    out.append(by_co_b[c][idx])
            idx += 1
        return out[:k]

    picks.extend(_take_balanced(r_wrong, r_right, n_r))
    picks.extend(_take_balanced(n_wrong, n_right, n_n))
    return picks[:limit]


def slice_shard(rows: list[dict], shard: str | None) -> list[dict]:
    """Deterministically select shard K/N (0-indexed K < N) so parallel subagents never overlap."""
    if not shard:
        return rows
    parts = shard.split("/")
    if len(parts) != 2:
        raise ValueError(f"invalid --shard {shard!r}; expected K/N (0-indexed, e.g. 0/4)")
    k, n = int(parts[0]), int(parts[1])
    if not (0 <= k < n):
        raise ValueError(f"invalid --shard {shard!r}; require 0 <= K < N")
    return [r for i, r in enumerate(rows) if i % n == k]


async def run_rewrite(
    *,
    requests_path: Path = V2_REQUESTS,
    vanilla_path: Path = V2_VANILLA,
    packs_root: Path = V2_PACKS,
    out_dir: Path = V2_REWRITTEN_DIR,
    workers: int = 12,
    limit: int | None = None,
    company_id: str | None = None,
    row_ids: list[str] | None = None,
    shard: str | None = None,
    force: bool = False,
) -> dict:
    """Run Step 2 <think> rewriting in parallel across target/sharded rows with resumable caching."""
    sys.path.insert(0, str(REPO / "step0"))
    from render import render  # noqa: E402
    from transformers import AutoTokenizer  # noqa: E402

    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    rows = [json.loads(ln) for ln in requests_path.read_text().splitlines() if ln.strip()]
    van_by_id = {
        r["row_id"]: r
        for r in (json.loads(ln) for ln in vanilla_path.read_text().splitlines() if ln.strip())
    }
    backend_tools: dict[str, set[str]] = {}
    for p in sorted(packs_root.glob("*/pack.json")):
        backend_tools[p.parent.name] = {t["name"] for t in read_json(p)["tools"]}
    try:
        for entry in manifest_companies():
            cid = entry["company_id"]
            if cid not in backend_tools:
                p = REPO / entry["pack"] if entry.get("pack") else DATA / "companies" / cid / "pack.json"
                if p.exists():
                    backend_tools[cid] = {t["name"] for t in read_json(p)["tools"]}
    except Exception:  # noqa: BLE001
        pass
    record_id_re = build_record_id_regex(packs_root)

    if company_id:
        rows = [r for r in rows if r["company_id"] == company_id]
    if shard:
        rows = slice_shard(rows, shard)
    if row_ids:
        want = set(row_ids)
        picked = [r for r in rows if r["row_id"] in want]
        if limit and len(picked) < limit:
            extra = [r for r in select_spot_check_rows(rows, van_by_id, limit + len(picked)) if r["row_id"] not in want]
            picked.extend(extra[: limit - len(picked)])
        target_rows = picked
    else:
        target_rows = select_spot_check_rows(rows, van_by_id, limit) if limit else rows

    out_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(workers)
    t0 = time.time()
    done = 0
    counts = Counter()

    async def _run_one(row: dict) -> dict:
        nonlocal done
        rec = await rewrite_one_row(
            row,
            van_by_id[row["row_id"]],
            backend_tools,
            tok,
            render,
            out_dir=out_dir,
            sem=sem,
            force=force,
            record_id_re=record_id_re,
        )
        done += 1
        counts[(rec["kind"], rec["status"])] += 1
        if done % 25 == 0 or done == len(target_rows) or limit or row_ids:
            print(
                f"[v2-step2] {done}/{len(target_rows)} {rec['row_id']} ({rec['kind']} T{rec.get('user_turns', '?')}) "
                f"status={rec['status']} att={rec['attempts_used']} "
                f"r_tok={rec.get('reasoning_tokens', '-')} floor={rec.get('depth_floor', '-')} "
                f"van={rec['vanilla_reasoning_tokens']} route={rec.get('rewriter', '-')} "
                f"elapsed={time.time() - t0:.1f}s",
                flush=True,
            )
        return rec

    results = await asyncio.gather(*(_run_one(r) for r in target_rows))
    return {
        "processed": len(results),
        "counts": {f"{k[0]}:{k[1]}": v for k, v in sorted(counts.items())},
        "elapsed_s": round(time.time() - t0, 1),
    }


def export_v2_dataset(
    *,
    requests_path: Path = V2_REQUESTS,
    vanilla_path: Path = V2_VANILLA,
    rewritten_dir: Path = V2_REWRITTEN_DIR,
    out_jsonl: Path = V2_EXPORT_JSONL,
    out_summary: Path = V2_EXPORT_SUMMARY,
    attempts_mirror: Path = V2_ATTEMPTS_MIRROR,
) -> dict:
    """Export accepted Step 2 rewritten rows into Step 0 rendered training JSONL and export_summary.json."""
    sys.path.insert(0, str(REPO / "step0"))
    from render import render  # noqa: E402
    from transformers import AutoTokenizer  # noqa: E402

    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    req_rows = [json.loads(ln) for ln in requests_path.read_text().splitlines() if ln.strip()]
    req_by_id = {r["row_id"]: r for r in req_rows}
    van_by_id = {
        r["row_id"]: r
        for r in (json.loads(ln) for ln in vanilla_path.read_text().splitlines() if ln.strip())
    }

    exported: list[dict] = []
    by_role_status = defaultdict(Counter)
    tok_stats = defaultdict(list)
    tok_by_turn: dict[str, dict[int, list[int]]] = {"router": defaultdict(list), "node": defaultdict(list)}
    comp_stats = defaultdict(list)
    rewriter_counts = Counter()
    attempts_used_hist = Counter()
    exceptions = Counter()
    soft_overrides = Counter()
    render_failures = 0

    # For leak check mirror (attempt_id -> list of rewritten call reasonings)
    by_attempt_calls: dict[str, list[dict]] = defaultdict(list)

    for req in req_rows:
        rid = req["row_id"]
        rpath = rewritten_dir / f"{rid}.json"
        if not rpath.exists():
            by_role_status[req["kind"]]["missing"] += 1
            continue
        rec = read_json(rpath)
        status = rec.get("status", "missing")
        by_role_status[req["kind"]][status] += 1
        if status != "accepted":
            continue

        call_obj = {
            "row_id": rid,
            "seed_id": req["scenario_id"],
            "source": "pilot-v2-rewritten",
            "kind": req["kind"],
            "request": req["request"],
            "response": req["response"],
            "reasoning": rec["reasoning"],
        }
        rendered = render(tok, call_obj)
        if not all(rendered["checks"].values()):
            render_failures += 1
            continue
        if len(rendered["prompt_ids"]) + len(rendered["completion_ids"]) > MAX_SEQ:
            render_failures += 1
            continue
        if req["kind"] == "router" and len(rendered["completion_ids"]) > ROUTER_COMPLETION_CAP:
            render_failures += 1
            continue

        ctx = extract_turn_context(req["request"])
        rendered.update({
            "attempt_id": req["attempt_id"],
            "company_id": req["company_id"],
            "task_id": req["task_id"],
            "outcome_id": req["outcome_id"],
            "difficulty": req["difficulty"],
            "node_name": req["node_name"],
            "user_turns": ctx["user_turns"],
            "total_messages": ctx["total_messages"],
            "in_turn_tools": ctx["in_turn_tools"],
            "rewriter": rec["rewriter"],
            "verifier": rec["verifier"],
            "vanilla_reasoning_tokens": rec["vanilla_reasoning_tokens"],
            "depth_floor": rec.get("depth_floor"),
            "reasoning_tokens": rec["reasoning_tokens"],
            "budget_exception": rec["budget_exception"],
            "soft_cap_override": rec["soft_cap_override"],
        })
        exported.append(rendered)
        tok_stats[req["kind"]].append(rec["reasoning_tokens"])
        tok_by_turn[req["kind"]][ctx["user_turns"]].append(rec["reasoning_tokens"])
        comp_stats[req["kind"]].append(len(rendered["completion_ids"]))
        rewriter_counts[rec["rewriter"]] += 1
        attempts_used_hist[rec["attempts_used"]] += 1
        if rec.get("budget_exception"):
            exceptions[req["kind"]] += 1
        if rec.get("soft_cap_override"):
            soft_overrides[req["kind"]] += 1
        by_attempt_calls[req["attempt_id"]].append({
            "kind": req["kind"],
            "request": req["request"],
            "response": req["response"],
            "reasoning": rec["reasoning"],
        })

    # Add qualifying masked-prefix router closing rows (natural SFT rows, zero custom loss)
    masked_rows = build_masked_prefix_router_rows(req_by_id, van_by_id, tok, render)
    exported.extend(masked_rows)

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    out_jsonl.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in exported))

    # Build v2 attempts mirror for sft.leak_check
    attempts_mirror.mkdir(parents=True, exist_ok=True)
    kept_att_ids = sorted(by_attempt_calls.keys())
    orig_by_id = {}
    for ap in (DATA / "attempts").rglob("*.json"):
        att = read_json(ap)
        if att["attempt_id"] in by_attempt_calls:
            orig_by_id[att["attempt_id"]] = att
    for aid in kept_att_ids:
        att = copy.deepcopy(orig_by_id[aid])
        att["calls"] = by_attempt_calls[aid]
        write_json(attempts_mirror / f"{aid}.json", att)
    write_json(attempts_mirror.parent / "kept_v2.json", {"kept_attempt_ids": kept_att_ids})

    def _s(vals: list[int]) -> dict:
        if not vals:
            return {"n": 0}
        sv = sorted(vals)
        return {
            "n": len(sv),
            "min": sv[0],
            "p25": sv[len(sv) // 4],
            "median": round(statistics.median(sv), 1),
            "mean": round(statistics.mean(sv), 1),
            "p75": sv[(3 * len(sv)) // 4],
            "p90": sv[int(0.9 * (len(sv) - 1))],
            "max": sv[-1],
        }

    summary = {
        "out_jsonl": str(out_jsonl),
        "total_exported_rows": len(exported),
        "rewritten_rows": len(exported) - len(masked_rows),
        "masked_prefix_router_rows": len(masked_rows),
        "masked_prefix_row_ids": [r["row_id"] for r in masked_rows],
        "render_failures": render_failures,
        "by_role_status": {k: dict(v) for k, v in by_role_status.items()},
        "budget_exceptions": dict(exceptions),
        "soft_cap_overrides": dict(soft_overrides),
        "rewriter_counts": dict(rewriter_counts),
        "attempts_used": dict(sorted(attempts_used_hist.items())),
        "reasoning_tokens": {k: _s(v) for k, v in tok_stats.items()},
        "reasoning_tokens_by_turn": {
            k: {str(t): _s(vals) for t, vals in sorted(by_t.items())}
            for k, by_t in tok_by_turn.items()
        },
        "completion_tokens": {k: _s(v) for k, v in comp_stats.items()},
        "supervised_tokens_total": sum(len(r["completion_ids"]) for r in exported),
    }
    write_json(out_summary, summary)
    return summary


# --------------------------------------------------------------------------- CLI


def main() -> None:
    """CLI entrypoint for v2 Step 2 (<think> rewrite and dataset export)."""
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_rw = sub.add_parser("rewrite")
    p_rw.add_argument("--requests", type=Path, default=V2_REQUESTS)
    p_rw.add_argument("--vanilla", type=Path, default=V2_VANILLA)
    p_rw.add_argument("--packs-root", type=Path, default=V2_PACKS)
    p_rw.add_argument("--workers", type=int, default=12)
    p_rw.add_argument("--limit", type=int, default=None)
    p_rw.add_argument("--company-id", default=None)
    p_rw.add_argument("--shard", default=None, help="Deterministic disjoint shard K/N (0-indexed, e.g. 0/4)")
    p_rw.add_argument("--row-ids", default=None, help="Comma-separated row_ids to prioritize/include")
    p_rw.add_argument("--force", action="store_true")
    p_rw.add_argument("--out-dir", type=Path, default=V2_REWRITTEN_DIR)

    p_ex = sub.add_parser("export")
    p_ex.add_argument("--requests", type=Path, default=V2_REQUESTS)
    p_ex.add_argument("--vanilla", type=Path, default=V2_VANILLA)
    p_ex.add_argument("--rewritten-dir", type=Path, default=V2_REWRITTEN_DIR)
    p_ex.add_argument("--out", type=Path, default=V2_EXPORT_JSONL)
    p_ex.add_argument("--summary", type=Path, default=V2_EXPORT_SUMMARY)
    p_ex.add_argument("--attempts-mirror", type=Path, default=V2_ATTEMPTS_MIRROR)

    a = ap.parse_args()
    if a.cmd == "rewrite":
        rids = [x.strip() for x in a.row_ids.split(",") if x.strip()] if a.row_ids else None
        res = asyncio.run(run_rewrite(
            requests_path=a.requests,
            vanilla_path=a.vanilla,
            packs_root=a.packs_root,
            workers=a.workers,
            limit=a.limit,
            company_id=a.company_id,
            row_ids=rids,
            shard=a.shard,
            force=a.force,
            out_dir=a.out_dir,
        ))
        print(json.dumps(res, indent=2))
    elif a.cmd == "export":
        res = export_v2_dataset(
            requests_path=a.requests,
            vanilla_path=a.vanilla,
            rewritten_dir=a.rewritten_dir,
            out_jsonl=a.out,
            out_summary=a.summary,
            attempts_mirror=a.attempts_mirror,
        )
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
