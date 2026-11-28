"""Step 9: student-capability filtering (PLAN.md + PLAN_CRITIQUE.md).

Runs vanilla LFM3-1.7B once at temperature 0 against every surviving training
scenario inside our own mock backend (our fictional companies, GLM-5.3 Flash as
the customer, never the benchmark). Drops scenarios vanilla LFM3 already passes,
while enforcing per-group floor guards so no task, outcome or difficulty level
becomes starved.

Usage (while LFM3-1.7B is served on vLLM, e.g. http://127.0.0.1:8000/v1):
  ../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python -m sft.student_filter \
      --kept data/dedup/kept.json --base-url http://127.0.0.1:8000/v1 \
      --model LiquidAI/LFM3-1.7B --out data/step9/filtered.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sft import generate, pack as packmod, tasks as taskmod
from sft.common import DATA, read_json, write_json

from harness.bench_runner import run_task  # noqa: E402
from harness.benchmark_spec import executor_environment, executor_value  # noqa: E402
from harness.grading import compute_action_pass, compute_task_success  # noqa: E402
from harness.llm.openai_client import OpenAIClient  # noqa: E402
from harness.semantic_grader import PROMPT_VERSION, SemanticJudge, SemanticJudgeConfig  # noqa: E402
from harness.tools.state_validation import validate_forbidden, validate_state  # noqa: E402
from harness.user_simulator import load_user_simulator  # noqa: E402


USER_STEP_TIMEOUT_SECONDS = 300
DEFAULT_WORKERS = 4


def _extract_reasoning(msg: Any) -> str | None:
    if msg is None:
        return None
    for attr in ("reasoning_content", "reasoning"):
        val = getattr(msg, attr, None)
        if isinstance(val, str):
            return val
    extra = getattr(msg, "model_extra", None)
    if isinstance(extra, dict):
        for key in ("reasoning_content", "reasoning"):
            val = extra.get(key)
            if isinstance(val, str):
                return val
    return None


def _serialize_tool_calls(raw_tool_calls: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tc in raw_tool_calls or []:
        fn = getattr(tc, "function", None)
        if fn is not None:
            name = getattr(fn, "name", None)
            args_raw = getattr(fn, "arguments", None)
        elif isinstance(tc, dict):
            fn_d = tc.get("function") or {}
            name = fn_d.get("name")
            args_raw = fn_d.get("arguments")
        else:
            continue
        if isinstance(args_raw, str):
            try:
                args = json.loads(args_raw)
            except (json.JSONDecodeError, TypeError):
                args = {"raw": args_raw}
        else:
            args = args_raw
        out.append({"name": name, "arguments": args})
    return out


def _extract_usage_dict(usage: Any) -> dict[str, int] | None:
    if usage is None:
        return None
    comp_details = getattr(usage, "completion_tokens_details", None)
    return {
        "prompt_tokens": int(getattr(usage, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(usage, "completion_tokens", 0) or 0),
        "reasoning_tokens": int(getattr(comp_details, "reasoning_tokens", 0) or 0),
    }


def install_call_recorder(student: OpenAIClient) -> list[dict[str, Any]]:
    """Intercept raw OpenAI completion responses on `student` to capture reasoning blocks.

    The pinned harness OpenAIClient drops `msg.reasoning_content` when building
    `ChatResponse`. Wrapping `_client.chat.completions.create` records the exact
    per-step reasoning, visible content, tool calls, and token usage without
    modifying the pinned harness.
    """
    calls: list[dict[str, Any]] = []
    orig_create = student._client.chat.completions.create

    async def recording_create(*args: Any, **kwargs: Any) -> Any:
        response = await orig_create(*args, **kwargs)
        tools = kwargs.get("tools") or []
        tool_names = [
            t["function"]["name"]
            for t in tools
            if isinstance(t, dict) and isinstance(t.get("function"), dict) and t["function"].get("name")
        ]
        is_router = any(n in generate.ROUTER_MARKERS for n in tool_names)
        messages = kwargs.get("messages") or []
        choices = getattr(response, "choices", None) or []
        choice = choices[0] if choices else None
        msg = getattr(choice, "message", None) if choice is not None else None
        calls.append({
            "step_idx": len(calls),
            "kind": "router" if is_router else "node",
            "n_messages": len(messages),
            "last_msg_role": messages[-1].get("role") if messages and isinstance(messages[-1], dict) else None,
            "offered_tools": tool_names,
            "reasoning": _extract_reasoning(msg),
            "content": getattr(msg, "content", None) if msg is not None else None,
            "tool_calls": _serialize_tool_calls(getattr(msg, "tool_calls", None) if msg is not None else None),
            "finish_reason": getattr(choice, "finish_reason", None) if choice is not None else None,
            "usage": _extract_usage_dict(getattr(response, "usage", None)),
        })
        return response

    student._client.chat.completions.create = recording_create  # type: ignore[method-assign]
    return calls


async def eval_vanilla_one(
    pack: dict,
    sc: dict,
    *,
    base_url: str,
    model: str,
    api_key: str,
    sem_judge_model: str = "glm-5.3-flash",
    sem_judge_effort: str = "max",
) -> dict:
    """Run vanilla LFM3 once at temperature=0 on one synthetic scenario."""
    defaults = executor_environment()
    student = OpenAIClient(model=model, api_key=api_key, base_url=base_url)
    recorded_calls = install_call_recorder(student)
    agent, env = packmod.build_agent(pack, sc["initial_state"], student)
    user_sim = load_user_simulator(
        strategy=executor_value("USER_STRATEGY", defaults),
        llm=generate.jl_client(generate.CUSTOMER_MODEL, "low"),
        temperature=0.0,
        max_tokens=int(executor_value("USER_MAX_TOKENS", defaults)),
        max_message_chars=int(executor_value("USER_MAX_MESSAGE_CHARS", defaults)),
    )
    sem_judge = None
    if sc.get("expected_response_semantic"):
        sem_judge = SemanticJudge(
            generate.jl_client(sem_judge_model, sem_judge_effort),
            SemanticJudgeConfig(
                provider="openai",
                model=sem_judge_model,
                temperature=0.0,
                max_tokens=16384,
                max_attempts=3,
                prompt_version=PROMPT_VERSION,
                cache_dir=DATA / "cache" / "semantic_judge",
                cache_enabled=True,
            ),
        )
    task = taskmod.to_task(sc)
    t0 = time.time()
    try:
        trace = await run_task(
            task,
            agent,
            user_sim,
            sem_judge,
            max_turns=int(executor_value("MAX_TURNS", defaults)),
            timeout_seconds=1200,
            agent_step_timeout_seconds=240,
            user_step_timeout_seconds=USER_STEP_TIMEOUT_SECONDS,
        )
    finally:
        await student.aclose()
    state = env.get_state()
    if task.expected_state:
        trace.state_passed, trace.state_failures = validate_state(state, task.expected_state)
    if task.forbidden_state:
        trace.collateral_passed, trace.collateral_failures = validate_forbidden(state, task.forbidden_state)
    action_pass = compute_action_pass(trace.expected_actions, trace.actions_matched)
    success = compute_task_success(
        error=trace.error,
        error_kind=trace.error_kind,
        action_pass=action_pass,
        state_passed=trace.state_passed,
        args_passed=trace.args_passed,
        response_passed=trace.response_passed,
        order_passed=trace.order_passed,
        collateral_passed=trace.collateral_passed,
        forbidden_passed=trace.forbidden_passed,
    )
    return {
        "scenario_id": sc["scenario_id"],
        "company_id": sc["company_id"],
        "task_id": sc["task_id"],
        "outcome_id": sc["outcome_id"],
        "difficulty": sc.get("difficulty", 1),
        "model": model,
        "seconds": round(time.time() - t0, 1),
        "success": bool(success),
        "error": trace.error,
        "error_kind": trace.error_kind,
        "action_pass": action_pass,
        "state": trace.state_passed,
        "args": trace.args_passed,
        "order": trace.order_passed,
        "forbidden": trace.forbidden_passed,
        "collateral": trace.collateral_passed,
        "response": trace.response_passed,
        "failures": trace.state_failures + trace.args_failures + trace.order_failures
        + trace.forbidden_failures + trace.collateral_failures + trace.response_failures,
        "n_agent_turns": len([t for t in trace.turns if t["role"] == "assistant"]),
        "n_llm_calls": len(recorded_calls),
        "calls": recorded_calls,
        "turns": trace.turns,
    }


def apply_floor_filter(
    scenarios: list[dict],
    vanilla_results: dict[str, dict],
    *,
    min_keep_fraction_per_level: float = 0.25,
    min_keep_per_task: int = 2,
    min_keep_per_outcome: int = 1,
    seed: int = 0,
) -> dict:
    """Drop scenarios vanilla LFM3 passed, then restore passed ones where groups drop below floor."""
    rng = random.Random(seed)
    by_id = {s["scenario_id"]: s for s in scenarios}
    failed_ids = set()
    passed_ids = set()
    infra_err_ids = set()

    for s in scenarios:
        sid = s["scenario_id"]
        res = vanilla_results.get(sid)
        if not res:
            failed_ids.add(sid)
            continue
        if res.get("error") and any(k in str(res["error"]) for k in ("SemanticJudgeError", "UserSimulatorError", "Timeout")):
            # Do not drop or claim model failure on infra error; keep conservatively and log separately
            infra_err_ids.add(sid)
            failed_ids.add(sid)
        elif res.get("success"):
            passed_ids.add(sid)
        else:
            failed_ids.add(sid)

    kept = set(failed_ids)
    restored: list[dict] = []

    def _restore_for_group(groups: dict[str, list[str]], floor_fn, group_kind: str) -> None:
        for gkey, members in sorted(groups.items()):
            floor = floor_fn(len(members))
            cur = [sid for sid in members if sid in kept]
            if len(cur) >= floor:
                continue
            pool = [sid for sid in members if sid in passed_ids and sid not in kept]
            rng.shuffle(pool)
            need = min(len(pool), floor - len(cur))
            for sid in pool[:need]:
                kept.add(sid)
                restored.append({"scenario_id": sid, "reason": f"{group_kind}:{gkey}"})

    # 1. Per-outcome floor
    by_outcome: dict[str, list[str]] = defaultdict(list)
    by_task: dict[str, list[str]] = defaultdict(list)
    by_level: dict[str, list[str]] = defaultdict(list)
    for s in scenarios:
        sid = s["scenario_id"]
        by_outcome[f"{s['company_id']}:{s['task_id']}:{s['outcome_id']}"].append(sid)
        by_task[f"{s['company_id']}:{s['task_id']}"].append(sid)
        by_level[str(s.get("difficulty", 1))].append(sid)

    _restore_for_group(by_outcome, lambda n: min(n, min_keep_per_outcome), "outcome")
    _restore_for_group(by_task, lambda n: min(n, min_keep_per_task), "task")
    _restore_for_group(by_level, lambda n: max(1, int(round(n * min_keep_fraction_per_level))), "difficulty")

    dropped = sorted(passed_ids - kept)
    by_diff_report = {}
    for lvl in sorted(by_level):
        mems = by_level[lvl]
        by_diff_report[lvl] = {
            "total": len(mems),
            "vanilla_passed": sum(sid in passed_ids for sid in mems),
            "kept": sum(sid in kept for sid in mems),
            "dropped": sum(sid in dropped for sid in mems),
        }

    return {
        "total_scenarios": len(scenarios),
        "vanilla_passed": len(passed_ids),
        "vanilla_failed": len(failed_ids) - len(infra_err_ids),
        "infra_errors_kept": len(infra_err_ids),
        "restored_by_floor": len(restored),
        "kept_count": len(kept),
        "dropped_count": len(dropped),
        "drop_rate": round(len(dropped) / max(1, len(scenarios)), 3),
        "by_difficulty": by_diff_report,
        "kept_scenario_ids": sorted(kept),
        "dropped_scenario_ids": dropped,
        "restored": restored,
    }


async def run_all(
    scenarios: list[dict],
    *,
    base_url: str,
    model: str,
    api_key: str,
    workers: int,
    cache_dir: Path,
) -> dict[str, dict]:
    """Run vanilla student rollouts over kept scenarios in parallel, with disk caching per scenario."""
    sem = asyncio.Semaphore(workers)
    packs: dict[str, dict] = {}
    results: dict[str, dict] = {}

    async def one(sc: dict) -> None:
        sid = sc["scenario_id"]
        cpath = cache_dir / f"{sid}.json"
        if cpath.exists():
            results[sid] = read_json(cpath)
            return
        cid = sc["company_id"]
        if cid not in packs:
            packs[cid] = packmod.load_pack(cid)
        async with sem:
            r = await eval_vanilla_one(packs[cid], sc, base_url=base_url, model=model, api_key=api_key)
            write_json(cpath, r)
            results[sid] = r
            print(f"[step9] {sid} L{r['difficulty']} vanilla_pass={r['success']} err={r.get('error') or '-'} {r['seconds']}s", flush=True)

    await asyncio.gather(*(one(sc) for sc in scenarios))
    return results


def main() -> None:
    """CLI entrypoint for vanilla-student failure filtering (Phase B step 9)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--kept", type=Path, required=True, help="kept.json from sft.dedup or sft.select")
    ap.add_argument("--attempts", type=Path, default=DATA / "attempts")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--model", default="LiquidAI/LFM3-1.7B")
    ap.add_argument("--api-key", default="EMPTY")
    ap.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    ap.add_argument("--min-level-frac", type=float, default=0.25)
    ap.add_argument("--min-per-task", type=int, default=2)
    ap.add_argument("--min-per-outcome", type=int, default=1)
    ap.add_argument("--cache-dir", type=Path, default=DATA / "step9" / "vanilla_runs")
    ap.add_argument("--out", type=Path, default=DATA / "step9" / "filtered.json")
    a = ap.parse_args()

    kept_ids = set(read_json(a.kept)["kept_attempt_ids"])
    sc_ids = set()
    for p in a.attempts.rglob("*.json"):
        att = read_json(p)
        if att["attempt_id"] in kept_ids:
            sc_ids.add(att["scenario_id"])

    scenarios = []
    for p in sorted((DATA / "scenarios").rglob("*.json")):
        sc = read_json(p)
        if sc["scenario_id"] in sc_ids:
            scenarios.append(sc)

    results = asyncio.run(run_all(scenarios, base_url=a.base_url, model=a.model, api_key=a.api_key,
                                  workers=a.workers, cache_dir=a.cache_dir))
    report = apply_floor_filter(scenarios, results, min_keep_fraction_per_level=a.min_level_frac,
                                min_keep_per_task=a.min_per_task, min_keep_per_outcome=a.min_per_outcome)
    kept_sc = set(report["kept_scenario_ids"])
    kept_attempts = []
    for p in sorted(a.attempts.rglob("*.json")):
        att = read_json(p)
        if att["attempt_id"] in kept_ids and att["scenario_id"] in kept_sc:
            kept_attempts.append(att["attempt_id"])
    report["kept_attempt_ids"] = kept_attempts
    write_json(a.out, report)
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("_ids") and k != "restored"}, indent=2))


if __name__ == "__main__":
    main()
