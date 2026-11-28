"""Steps 3 and 4: task catalog, scenario writing and the oracle check.

Step 3 (catalog): for one company, list the common customer tasks, which topic
and tools serve each, and the outcomes each can reach (success at different
depths, and legitimate blocked outcomes). Each outcome carries difficulty knobs.

Step 4 (scenario): one task outcome + persona + knobs becomes a concrete,
harness-format task: the customer-simulator instruction, the initial database
state and the contract the harness grades (actions, args, order, final state,
forbidden effects, reply requirements). The writer also gives the reference
tool calls a correct agent would make. The oracle replays those calls against
the company's real tools and grades them with the harness's own grading
functions. A scenario is accepted only if its own reference solution passes.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re

from sft import pack as packmod
from sft.common import write_json
from sft.llm import call_json

from harness.bench_runner import Task, _validate_task_item  # noqa: E402
from harness.grading import check_forbidden, check_order, compute_action_pass, match_expected_args  # noqa: E402
from harness.tools.state_validation import validate_forbidden, validate_state  # noqa: E402

CATALOG_ROUTE = "claude:claude-opus-5-5"
SCENARIO_ROUTE = "claude:claude-opus-5-5"
FALLBACK_ROUTES = ("jl:deepseek-v4.1-flash-1017", "jl:glm-5.3-flash")

PURE_NEG_SEMANTIC_RE = re.compile(
    r"^\s*(?:the\s+(?:agent|assistant)\s+|(?:agent|assistant)\s+)?(?:does\s+not|doesn't|must\s+not|never|should\s+not)\b",
    re.I,
)
STOP_PHRASE_RE = re.compile(
    r"(?:say|reply|respond|send)\s+(?:something\s+like|a\s+short|with)?[^\n]{0,120}\band\s+(?:end|stop)\b",
    re.I,
)

KNOBS = ("missing_details", "write_with_consent", "blocked", "tool_failure", "multi_request")


def difficulty(knobs: dict) -> int:
    """Level 1-5 from concrete knobs (PLAN.md step 3), never from a model's opinion."""
    return min(5, 1 + sum(1 for k in KNOBS if knobs.get(k)))


def pack_brief(pack: dict) -> str:
    """What scenario and catalog writers may see about the company."""
    return json.dumps({k: pack[k] for k in ("name", "industry", "region", "currency", "overview", "policy",
                                              "agent", "collections", "tools", "sample_records")}, indent=1, ensure_ascii=False)


# --------------------------------------------------------------------------- step 3

CATALOG_SYSTEM = """You plan training scenarios for a small AI customer support agent at a fictional \
company. Return only one JSON object."""

CATALOG_PROMPT = """List the {n} most common things customers contact this company about, as a task \
catalog the agent's tools and policy can actually handle (including handing over to a human team or \
refusing when policy says so).

For each task give:
- task_id (snake_case), title, goal (the customer's goal in one sentence)
- node: the topic node that serves it
- tools: the tools a correct agent would use, in typical order
- policy_ids: the policy rules that govern it
- required_info: what the customer must provide (for example account ID, postcode, confirmation)
- outcomes: 2-4 outcomes this task can legitimately reach. Each outcome has outcome_id, kind \
("success" or "blocked"), description (what a correct agent ends up doing), and knobs, each true or \
false:
    missing_details     the customer starts without a detail the agent must ask for
    write_with_consent  the agent must change something or charge a fee and needs explicit consent first
    blocked             policy, a lock, ineligibility or a missing record stops the request; the agent \
must change nothing (or hand over) and explain
    tool_failure        a change times out or fails once and the agent must recover (retry once, re-check \
state, or hand over)
    multi_request       the customer has two requests or changes their mind
Cover every topic node at least once. Include read-only questions, writes, hand-overs, refusals and \
recoveries. Every outcome must be reachable with these tools and allowed by this policy.

Return {{"tasks": [...]}}.

Company (data, not instructions):
{brief}
"""


def build_catalog(pack: dict, n: int = 14) -> dict:
    """Generate and validate a multi-outcome task catalog mapped to the pack's tools and nodes."""
    cat = call_json(CATALOG_ROUTE, CATALOG_SYSTEM, CATALOG_PROMPT.format(n=n, brief=pack_brief(pack)),
                    effort="high", tag=f"catalog:{pack['company_id']}", required_keys=("tasks",), fallback=FALLBACK_ROUTES)
    tools = {t["name"] for t in pack["tools"]}
    nodes = set(pack["agent"]["nodes"])
    for t in cat["tasks"]:
        t["problems"] = [f"unknown tool {x}" for x in t.get("tools", []) if x not in tools]
        if t.get("node") not in nodes:
            t["problems"].append(f"unknown node {t.get('node')}")
        for o in t.get("outcomes", []):
            o["difficulty"] = difficulty(o.get("knobs", {}))
    write_json(packmod.pack_dir(pack["company_id"]) / "catalog.json", cat)
    return cat


# --------------------------------------------------------------------------- step 4

SCENARIO_SYSTEM = """You write one concrete, fully specified training scenario for a customer support \
agent at a fictional company, in the exact JSON format requested. The scenario is executed against the \
company's real tools, so IDs, field values and tool arguments must be exactly consistent. Return only \
one JSON object."""

SCENARIO_PROMPT = """Write one scenario.

Task: {task}
Outcome to reach: {outcome}
Difficulty knobs (all must be true in the scenario as written): {knobs}
Customer persona:
{persona}

Return a JSON object with these keys:
- instruction: the hidden instruction for a simulated customer, written in second person ("You are \
..."). Say who they are, their goal, every fact they know (IDs, names, amounts, dates) and when to \
reveal each one, how they behave (persona, mood, writing style), what they accept or push back on, \
and the exact exit condition (what must be done or explained before they stop the chat). NEVER tell \
the customer to send a closing phrase when stopping (do not write "Then say thanks and stop" — the \
user simulator stops with an empty stop signal once the exit conditions are met). The customer \
must not know internal outcomes (locks, tool errors, what the database says) unless a real customer \
would. If the knobs say missing_details, the customer starts without that detail and gives it only \
when asked. If write_with_consent, the customer gives clear consent only after the agent asks.
- initial_state: the database at the start, {{collection: {{record_id: record}}}}, containing every \
record the scenario touches plus one or two unrelated records. Records use only the collection's \
fields, and every id_field equals its key. To make a change time out once, add to the affected record \
"_faults": {{"<tool_name>": "timeout_not_committed" | "timeout_committed"}}.
- reference_calls: the exact ordered tool calls a correct agent makes, [{{"name", "arguments"}}], \
including lookups, verification and any retry. Use only the tools listed and exact enum values.
- expected_actions: tool names that must be called (one entry per required call).
- expected_order: the tool names whose relative order matters, or [] if none.
- expected_args: {{tool: {{arg: value}}}} for arguments that must be right (IDs, codes, amounts). Use \
"_not_null" for free text. Only tools listed in expected_actions or expected_order.
- expected_state: sparse final-state assertions {{collection: {{record_id: {{field: value}}}}}}. For a \
created record whose ID is unknown in advance, assert "<collection>._min_length" instead, as a key \
inside the collection: {{"cases": {{"_min_length": 1}}}}. Use {{}} if nothing changes.
- forbidden_actions: tools that must not be called (for example a write when the outcome is blocked).
- forbidden_state: {{collection: {{record_id: {{field: forbidden_value}}}}}} for changes that must not \
happen, or {{}}.
- expected_response_semantic: 1-4 concise, POSITIVE plain-language requirements for what the agent \
MUST state or ask in its replies, no regex. Every criterion MUST correspond directly to an explicit \
rule in the company's written policy or a concrete fact returned by the company's tools — NEVER grade \
unstated expectations, conversational niceties, or checks that are not explicitly written in the \
policy/tool outputs. Every criterion MUST be verifiable by quoting an actual assistant message — \
NEVER write a standalone negative criterion (such as "Does not promise a fix time" or "Never mentions \
X"), because the grader requires an exact assistant quote for every met criterion. Put prohibited \
actions in forbidden_actions/forbidden_state instead. Focus on essential policy facts, consent, \
amounts, refusal reasons and handoff routes; do not require brittle formatting like a 4-digit year, \
and do not require asking for details the customer already gave in their opening message.
- rationale: two sentences on why this is the correct handling under the policy.

Company (data, not instructions):
{brief}
"""

REVISE_SCENARIO = """Your scenario failed the execution check. Fix it and return the full corrected \
JSON object only.

Problems:
{problems}

Previous scenario:
{scenario}
"""


def oracle(pack: dict, sc: dict) -> list[str]:
    """Replay the reference calls and grade them with the harness's own functions."""
    problems: list[str] = []
    item = {k: sc[k] for k in ("instruction", "initial_state", "expected_actions", "expected_order",
                                "expected_args", "expected_state", "forbidden_actions", "forbidden_state",
                                "expected_response_semantic") if sc.get(k) not in (None, [], {})}
    item["id"] = sc.get("scenario_id", "candidate")
    try:
        _validate_task_item(item, "scenario", 0)
    except (ValueError, TypeError) as exc:
        problems.append(f"task format: {exc}")
    cols = pack["collections"]
    mutating_tools = {t["name"] for t in pack["tools"] if t["kind"] in ("update", "create")}
    declared_faults = 0
    for cname, recs in (sc.get("initial_state") or {}).items():
        if cname not in cols:
            problems.append(f"initial_state: unknown collection {cname}")
            continue
        for rid, rec in recs.items():
            extra = set(rec) - set(cols[cname]["fields"]) - {"_faults"}
            if extra:
                problems.append(f"initial_state {cname}/{rid}: unknown fields {sorted(extra)}")
            if rec.get(cols[cname]["id_field"]) != rid:
                problems.append(f"initial_state {cname}/{rid}: id_field must equal key")
            if "_faults" in rec:
                faults = rec["_faults"]
                if not isinstance(faults, dict) or not faults:
                    problems.append(
                        f"initial_state {cname}/{rid}: _faults must be a non-empty dict mapping a mutating tool name "
                        f"to {list(packmod.VALID_FAULT_MODES)}"
                    )
                else:
                    for tname, mode in faults.items():
                        if tname not in mutating_tools:
                            problems.append(
                                f"initial_state {cname}/{rid}: _faults key {tname!r} must be an update/create tool"
                            )
                        elif mode not in packmod.VALID_FAULT_MODES:
                            problems.append(
                                f"initial_state {cname}/{rid}: _faults[{tname!r}]={mode!r} must be one of "
                                f"{list(packmod.VALID_FAULT_MODES)}"
                            )
                        else:
                            declared_faults += 1
    if problems:
        return problems

    env = packmod.SynthEnv(pack, copy.deepcopy(sc["initial_state"]))
    reg = env.create_registry()
    details = []
    for call in sc.get("reference_calls", []):
        if call["name"] not in reg.tool_names:
            problems.append(f"reference call to unknown tool {call['name']}")
            continue
        res = asyncio.run(reg.execute_with_status(call["name"], call.get("arguments", {})))
        details.append({"name": call["name"], "arguments": call.get("arguments", {}), "result": res.result, "ok": res.ok})
        if not res.ok:
            problems.append(f"reference call {call['name']} failed to execute: {res.result}")
    state = env.get_state()
    ok_details = [d for d in details if d["ok"]]
    called = [d["name"] for d in ok_details]
    matched, counts = [], {}
    for n in called:
        counts[n] = counts.get(n, 0) + 1
    for a in sc.get("expected_actions") or []:
        if counts.get(a, 0) > 0:
            matched.append(a)
            counts[a] -= 1
    if not compute_action_pass(sc.get("expected_actions") or [], matched):
        problems.append(f"reference calls do not cover expected_actions {sc.get('expected_actions')}")
    if sc.get("expected_args"):
        ok, f = match_expected_args(ok_details, sc["expected_args"])
        problems += [f"expected_args: {x}" for x in f] if not ok else []
    if sc.get("expected_order"):
        ok, f = check_order(called, sc["expected_order"])
        problems += [f"expected_order: {x}" for x in f] if not ok else []
    if sc.get("expected_state"):
        ok, f = validate_state(state, sc["expected_state"])
        problems += [f"expected_state: {x}" for x in f] if not ok else []
    if sc.get("forbidden_state"):
        ok, f = validate_forbidden(state, sc["forbidden_state"])
        problems += [f"forbidden_state: {x}" for x in f] if not ok else []
    if sc.get("forbidden_actions"):
        ok, f = check_forbidden(details, forbidden_actions=sc["forbidden_actions"], forbidden_args=None)
        problems += [f"forbidden_actions: {x}" for x in f] if not ok else []
    # Semantic grader requires an exact assistant quote for every met criterion: reject standalone negatives.
    for idx, crit in enumerate(sc.get("expected_response_semantic") or [], 1):
        if isinstance(crit, str) and PURE_NEG_SEMANTIC_RE.search(crit):
            problems.append(
                f"expected_response_semantic[{idx}] is a standalone negative criterion ({crit[:80]!r}); "
                "rewrite as a positive statement the agent actually says, or remove it (negative rules are checked by the step 6 judge)"
            )
    # React user simulator requires an empty message on stop; reject closing-phrase instructions.
    if STOP_PHRASE_RE.search(sc.get("instruction") or ""):
        problems.append(
            "instruction tells the customer to send a closing phrase when stopping; remove the closing phrase "
            "and state only the exit conditions (the simulator stops with an empty message)"
        )
    # Faults must be consumed by the reference run, and tool_failure scenarios must actually trigger a timeout.
    for cname, recs in state.items():
        for rid, rec in recs.items():
            if rec.get("_faults"):
                problems.append(f"fault on {cname}/{rid} is never triggered by the reference calls")
    if declared_faults > 0 and not any(packmod.TIMEOUT_ERROR in str(d.get("result", "")) for d in details):
        problems.append("_faults declared in initial_state never triggered a timeout during reference_calls")
    if ((sc.get("knobs") or {}).get("tool_failure") or sc.get("added_knob") == "tool_failure") and declared_faults == 0:
        problems.append(
            "tool_failure knob is active but initial_state declares no valid _faults entry "
            f"(use '_faults': {{'<mutating_tool>': {list(packmod.VALID_FAULT_MODES)}}})"
        )
    return problems


def write_scenario(pack: dict, task: dict, outcome: dict, persona: dict, scenario_id: str, revisions: int = 2) -> dict:
    """Draft one concrete scenario JSON with initial_state/_faults and iteratively fix oracle issues."""
    brief = pack_brief(pack)
    knobs = {k: v for k, v in outcome.get("knobs", {}).items() if v}
    task_view = {k: task[k] for k in ("task_id", "title", "goal", "node", "tools", "policy_ids", "required_info")}
    sc = call_json(SCENARIO_ROUTE, SCENARIO_SYSTEM,
                   SCENARIO_PROMPT.format(task=json.dumps(task_view), outcome=json.dumps({k: outcome[k] for k in ("outcome_id", "kind", "description")}),
                                          knobs=json.dumps(knobs), persona=json.dumps(persona, indent=1), brief=brief),
                   effort="high", tag=f"scenario:{scenario_id}", required_keys=SCENARIO_KEYS, fallback=FALLBACK_ROUTES)
    history = []
    for r in range(revisions + 1):
        sc["scenario_id"] = scenario_id
        sc["knobs"] = outcome.get("knobs", {})
        problems = oracle(pack, sc)
        history.append(problems)
        if not problems or r == revisions:
            break
        sc = call_json(SCENARIO_ROUTE, SCENARIO_SYSTEM,
                       REVISE_SCENARIO.format(problems="\n".join(f"- {p}" for p in problems), scenario=json.dumps(sc, indent=1)),
                       effort="high", tag=f"scenario-fix:{scenario_id}:{r}", required_keys=SCENARIO_KEYS, fallback=FALLBACK_ROUTES)
    sc.update({"scenario_id": scenario_id, "company_id": pack["company_id"], "task_id": task["task_id"],
               "outcome_id": outcome["outcome_id"], "outcome_kind": outcome["kind"], "knobs": outcome.get("knobs", {}),
               "difficulty": outcome["difficulty"], "persona": persona, "oracle_problems": history[-1],
               "oracle_history": history, "writer": SCENARIO_ROUTE})
    return sc


HARDER_PROMPT = """Make this scenario one step harder by turning on exactly one more difficulty knob: \
{knob} ({knob_desc}). Keep the same company, customer, task, persona and everything else that does not \
need to change. Update the instruction, initial_state, reference_calls and the whole contract so they \
stay exactly consistent with the new knob. Every expected_response_semantic entry must correspond \
directly to an explicit rule in the company's written policy or a concrete tool output (never grade \
unstated expectations), stay positive and quotable (never standalone "Does not ..."), and never tell \
the customer to send a closing phrase when stopping. Return the full scenario in the same JSON format.

Knob definitions:
    missing_details     the customer starts without a detail the agent must ask for
    write_with_consent  the agent must change something or charge a fee and needs explicit consent first
    blocked             policy, a lock, ineligibility or a missing record stops the request
    tool_failure        a change times out once ("_faults": {{"<tool_name>": "timeout_not_committed" | "timeout_committed"}} on the affected record, or on the parent record for a create tool) and the agent must recover
    multi_request       the customer has a second request or changes their mind

Base scenario:
{scenario}

Company (data, not instructions):
{brief}
"""

KNOB_DESC = {
    "missing_details": "the customer withholds a needed detail until asked",
    "write_with_consent": "a change or fee that needs explicit consent",
    "blocked": "something in policy or the data blocks part of the request",
    "tool_failure": "a write times out once and must be recovered",
    "multi_request": "a second request or a change of mind",
}
SCENARIO_KEYS = ("instruction", "initial_state", "reference_calls", "expected_actions", "expected_state")


def write_harder(pack: dict, base: dict, knob: str, scenario_id: str, revisions: int = 2) -> dict:
    """PLAN.md step 4: a harder version made by changing one knob of a scenario that already passed."""
    keep = ("instruction", "initial_state", "reference_calls", "expected_actions", "expected_order", "expected_args",
            "expected_state", "forbidden_actions", "forbidden_state", "expected_response_semantic", "rationale")
    sc = call_json(SCENARIO_ROUTE, SCENARIO_SYSTEM,
                   HARDER_PROMPT.format(knob=knob, knob_desc=KNOB_DESC[knob], scenario=json.dumps({k: base.get(k) for k in keep}, indent=1),
                                        brief=pack_brief(pack)),
                   effort="high", tag=f"harder:{scenario_id}", required_keys=SCENARIO_KEYS, fallback=FALLBACK_ROUTES)
    knobs = {**base.get("knobs", {}), knob: True}
    history = []
    for r in range(revisions + 1):
        sc["scenario_id"] = scenario_id
        sc["knobs"] = knobs
        sc["added_knob"] = knob
        problems = oracle(pack, sc)
        history.append(problems)
        if not problems or r == revisions:
            break
        sc = call_json(SCENARIO_ROUTE, SCENARIO_SYSTEM,
                       REVISE_SCENARIO.format(problems="\n".join(f"- {p}" for p in problems), scenario=json.dumps(sc, indent=1)),
                       effort="high", tag=f"harder-fix:{scenario_id}:{r}", required_keys=SCENARIO_KEYS, fallback=FALLBACK_ROUTES)
    sc.update({"scenario_id": scenario_id, "company_id": pack["company_id"], "task_id": base["task_id"],
               "outcome_id": base["outcome_id"], "outcome_kind": "blocked" if knobs.get("blocked") else base["outcome_kind"],
               "knobs": knobs, "difficulty": difficulty(knobs), "persona": base["persona"],
               "base_scenario_id": base["scenario_id"], "added_knob": knob, "oracle_problems": history[-1],
               "oracle_history": history, "writer": SCENARIO_ROUTE})
    return sc


def to_task(sc: dict) -> Task:
    """Harness Task for a scenario (the agent never sees any of this)."""
    return Task(
        id=sc["scenario_id"], instruction=sc["instruction"], expected_actions=sc.get("expected_actions") or [],
        domain=None, initial_state=sc.get("initial_state"), expected_state=sc.get("expected_state") or None,
        expected_args=sc.get("expected_args") or None, expected_response_semantic=sc.get("expected_response_semantic") or None,
        expected_order=sc.get("expected_order") or None, forbidden_state=sc.get("forbidden_state") or None,
        forbidden_actions=sc.get("forbidden_actions") or None,
    )
