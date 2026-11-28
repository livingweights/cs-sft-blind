"""Pilot run for one company (PLAN.md section 6): grid -> scenarios -> attempts -> summary.

  python -m sft.pilot --company-id uk_home_broadband --max-scenarios 75 \
      --teachers codex:gpt-6.1-terra jl:deepseek-v4.1-flash-1017

Resumable: finished scenarios and attempts on disk are reused. Writes
data/pilot/<company>/summary.json.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from sft import generate, grid, llm, pack as packmod, tasks as taskmod
from sft.common import DATA, read_json, write_json

OTHER_CUSTOMER = "qwen-3.8-27b-fp8"  # the 30% of customers not played by the benchmark's simulator model


def customer_for(scenario_id: str, teacher_route: str = "") -> str:
    """70% GLM-5.3 Flash (as in the benchmark), 30% Qwen-3.8-27B, fixed per scenario.

    If the agent teacher is itself from the Zhipu/GLM family, always use the non-GLM
    customer simulator so agent and customer are from different families.
    """
    if generate.family(teacher_route) == "zhipu":
        return OTHER_CUSTOMER
    return generate.CUSTOMER_MODEL if int(hashlib.sha256(scenario_id.encode()).hexdigest(), 16) % 10 >= 3 else OTHER_CUSTOMER


def _is_reusable_attempt(path, expected_teacher: str) -> bool:
    """Reuse finished attempts for the same teacher, unless they only failed from a provider quota/rate limit."""
    if not path.exists():
        return False
    try:
        att = read_json(path)
    except Exception:  # noqa: BLE001
        return False
    if att.get("teacher") != expected_teacher:
        return False
    err = str((att.get("execution") or {}).get("error") or "") + " " + str(att.get("crashed") or "")
    if llm.is_limit_error(err) or llm.is_unavailable_error(err):
        return False
    return True


def _attempt_slot(sc_id: str, teacher_route: str, default_k: int, reserved: set[int]) -> int:
    """Assign a unique, stable sample slot per (scenario, teacher) without colliding with concurrent jobs."""
    d = DATA / "attempts" / sc_id
    used = set(reserved)
    if d.exists():
        for p in sorted(d.glob(f"{sc_id}-a*.json")):
            try:
                att = read_json(p)
            except Exception:  # noqa: BLE001
                continue
            sample = int(att.get("sample", 0))
            if att.get("teacher") == teacher_route and sample not in reserved:
                reserved.add(sample)
                return sample
            err = str((att.get("execution") or {}).get("error") or "") + " " + str(att.get("crashed") or "")
            if not (llm.is_limit_error(err) or llm.is_unavailable_error(err)):
                used.add(sample)
    if default_k not in used:
        reserved.add(default_k)
        return default_k
    k = 1
    while k in used:
        k += 1
    reserved.add(k)
    return k


def write_scenarios(pack: dict, cells: list[dict], workers: int) -> list[dict]:
    """Generate and persist oracle-checked scenarios for grid cells in parallel."""
    cid = pack["company_id"]
    out_dir = DATA / "scenarios" / cid

    def one(i_cell):
        i, cell = i_cell
        sid = f"{cid}-s{i:03d}"
        path = out_dir / f"{sid}.json"
        if path.exists():
            return read_json(path)
        try:
            sc = taskmod.write_scenario(pack, cell["task"], cell["outcome"], cell["persona"], sid)
        except Exception as exc:  # noqa: BLE001
            print(f"{sid}: scenario writer failed: {str(exc)[:200]}", flush=True)
            return None
        sc["grid_cell"] = {k: cell[k] for k in ("disclosure", "goal", "pressure")}
        write_json(path, sc)
        print(f"{sid}: {cell['task']['task_id']}/{cell['outcome']['outcome_id']} L{sc['difficulty']} "
              f"oracle={'ok' if not sc['oracle_problems'] else 'FAIL'} revisions={len(sc['oracle_history']) - 1}", flush=True)
        return sc

    with ThreadPoolExecutor(workers) as pool:
        return [s for s in pool.map(one, enumerate(cells, 1)) if s]


async def run_attempts(pack: dict, scenarios: list[dict], teachers: list[str], workers: int, max_repairs: int = 2) -> None:
    """Execute and judge teacher rollouts across scenarios with per-teacher rate-limit guards."""
    sem = asyncio.Semaphore(workers)
    limited_teachers: set[str] = set()

    # Assign all slots up front so concurrent teachers on the same scenario never collide.
    assignments: list[tuple[dict, int, str]] = []
    for sc in scenarios:
        reserved: set[int] = set()
        for default_k, route in enumerate(teachers, 1):
            k = _attempt_slot(sc["scenario_id"], route, default_k, reserved)
            assignments.append((sc, k, route))

    async def one(sc, k, route):
        path = DATA / "attempts" / sc["scenario_id"] / f"{sc['scenario_id']}-a{k}.json"
        if _is_reusable_attempt(path, route):
            return
        async with sem:
            if route in limited_teachers:
                return
            cust = customer_for(sc["scenario_id"], route)
            try:
                r = await generate.run_attempt(pack, sc, route, sample=k, customer_model=cust, max_repairs=max_repairs)
            except Exception as exc:  # noqa: BLE001
                err_msg = str(exc)[:300]
                if llm.is_limit_error(err_msg) or llm.is_unavailable_error(err_msg):
                    limited_teachers.add(route)
                    print(f"[circuit-breaker] {route} unavailable/limited; skipping remaining scenarios for this route", flush=True)
                    return
                r = {"attempt_id": f"{sc['scenario_id']}-a{k}", "scenario_id": sc["scenario_id"], "teacher": route,
                     "customer": cust, "sample": k, "crashed": f"{type(exc).__name__}: {err_msg}",
                     "execution": {"success": False, "failures": [], "error": err_msg}, "judge": None, "accepted": False,
                     "calls": [], "turns": [], "tool_calls_detail": [], "n_agent_turns": 0, "seconds": 0}
            err_ex = str((r.get("execution") or {}).get("error") or "")
            if llm.is_limit_error(err_ex) or llm.is_unavailable_error(err_ex):
                limited_teachers.add(route)
                print(f"[circuit-breaker] {route} unavailable/limited on {r['attempt_id']}; not saving poisoned attempt", flush=True)
                return
            generate.save_attempt(r)
            ex = r["execution"]
            rep = f" repairs={r.get('repairs_attempted', 0)}" if r.get("repairs_attempted") else ""
            print(f"{r['attempt_id']} {route} exec={'pass' if ex['success'] else 'fail'} "
                  f"judge={(r['judge'] or {}).get('verdict')} accepted={r['accepted']}{rep} {r.get('seconds')}s", flush=True)

    jobs = [one(sc, k, route) for sc, k, route in assignments]
    await asyncio.gather(*jobs)


LADDER_KNOBS = ("multi_request", "missing_details", "write_with_consent", "tool_failure")


def select_harder_jobs(
    candidates: list[tuple[dict, list[str]]],
    limit: int,
    existing_knobs: dict[str, str] | None = None,
) -> list[tuple[dict, str]]:
    """Assign harder knobs evenly across LADDER_KNOBS while preserving on-disk choices."""
    ordered = sorted(candidates, key=lambda x: (-x[0].get("difficulty", 1), x[0].get("scenario_id", "")))[:limit]
    knob_counts: Counter[str] = Counter()
    existing_knobs = existing_knobs or {}
    pending: list[tuple[dict, list[str]]] = []
    chosen: dict[str, str] = {}
    for sc, eligible in ordered:
        sid = f"{sc['scenario_id']}-h1"
        if sid in existing_knobs:
            k = existing_knobs[sid]
            knob_counts[k] += 1
            chosen[sid] = k
        else:
            pending.append((sc, eligible))
    for sc, eligible in pending:
        k = min(eligible, key=lambda name: (knob_counts[name], LADDER_KNOBS.index(name)))
        knob_counts[k] += 1
        chosen[f"{sc['scenario_id']}-h1"] = k
    return [(sc, chosen[f"{sc['scenario_id']}-h1"]) for sc, _ in ordered]


def write_harder_versions(pack: dict, scenarios: list[dict], limit: int, workers: int) -> list[dict]:
    """One rung up the difficulty ladder for base scenarios that already have an accepted attempt."""
    cid = pack["company_id"]
    candidates = []
    for sc in scenarios:
        if sc.get("base_scenario_id") or sc["oracle_problems"] or sc["difficulty"] >= 5:
            continue
        d = DATA / "attempts" / sc["scenario_id"]
        if d.exists() and any(read_json(p)["accepted"] for p in d.glob("*.json")):
            eligible = [k for k in LADDER_KNOBS if not sc.get("knobs", {}).get(k)]
            if eligible:
                candidates.append((sc, eligible))
    existing_knobs: dict[str, str] = {}
    for sc, _ in candidates:
        sid = f"{sc['scenario_id']}-h1"
        path = DATA / "scenarios" / cid / f"{sid}.json"
        if path.exists():
            ak = read_json(path).get("added_knob")
            if ak:
                existing_knobs[sid] = ak
    jobs = select_harder_jobs(candidates, limit, existing_knobs)

    def one(job):
        base, knob = job
        sid = f"{base['scenario_id']}-h1"
        path = DATA / "scenarios" / cid / f"{sid}.json"
        if path.exists():
            return read_json(path)
        try:
            sc = taskmod.write_harder(pack, base, knob, sid)
        except Exception as exc:  # noqa: BLE001
            print(f"{sid}: harder writer failed: {str(exc)[:200]}", flush=True)
            return None
        write_json(path, sc)
        print(f"{sid}: +{knob} L{sc['difficulty']} oracle={'ok' if not sc['oracle_problems'] else 'FAIL'}", flush=True)
        return sc

    with ThreadPoolExecutor(workers) as pool:
        return [s for s in pool.map(one, jobs) if s]


def reason(att: dict) -> str:
    """Categorize a single attempt outcome into a compact failure or acceptance label."""
    if att.get("crashed"):
        return "crash: " + att["crashed"].split(":")[0]
    ex = att["execution"]
    if not ex["success"]:
        if ex.get("error"):
            return "error: " + ex["error"].split(":")[0]
        for key in ("state", "args", "order", "forbidden", "collateral", "response"):
            if ex.get(key) is False:
                return f"exec: {key}"
        return "exec: actions"
    j = att.get("judge") or {}
    if j.get("verdict") != "pass":
        types = sorted({i.get("type", "?") for i in j.get("issues", [])})
        return f"judge: {j.get('verdict')} ({', '.join(types)})"
    return "accepted"


def summarize(company_id: str, teachers: list[str], scenarios: list[dict], t0: float) -> dict:
    """Aggregate per-teacher pass rates, failure reasons, and difficulty breakdown for a company pilot."""
    atts = []
    for sc in scenarios:
        d = DATA / "attempts" / sc["scenario_id"]
        atts += [read_json(p) for p in sorted(d.glob("*.json"))] if d.exists() else []
    atts = [a for a in atts if a["teacher"] in teachers]
    ok_sc = [s for s in scenarios if not s["oracle_problems"]]
    accepted_sc = {a["scenario_id"] for a in atts if a["accepted"]}
    by_teacher = {}
    for t in teachers:
        ta = [a for a in atts if a["teacher"] == t]
        by_teacher[t] = {"attempts": len(ta), "exec_pass": sum(a["execution"]["success"] for a in ta),
                         "accepted": sum(a["accepted"] for a in ta),
                         "median_seconds": sorted(a.get("seconds", 0) for a in ta)[len(ta) // 2] if ta else None,
                         "reasons": dict(Counter(reason(a) for a in ta).most_common())}
    diff = Counter(s["difficulty"] for s in ok_sc)
    diff_acc = Counter(s["difficulty"] for s in ok_sc if s["scenario_id"] in accepted_sc)
    summary = {
        "company_id": company_id, "teachers": teachers, "wall_minutes": round((time.time() - t0) / 60, 1),
        "scenarios_written": len(scenarios), "scenarios_oracle_ok": len(ok_sc),
        "scenarios_with_accepted_attempt": len(accepted_sc),
        "by_teacher": by_teacher,
        "difficulty": {str(k): {"scenarios": diff[k], "with_accepted": diff_acc[k]} for k in sorted(diff)},
        "outcome_kind": dict(Counter(s["outcome_kind"] for s in ok_sc)),
        "customer_models": dict(Counter(a.get("customer") for a in atts)),
    }
    write_json(DATA / "pilot" / company_id / "summary.json", summary)
    return summary


def main() -> None:
    """CLI entrypoint to run the end-to-end synthetic scenario + rollout pipeline for one company."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--company-id", required=True)
    ap.add_argument("--max-scenarios", type=int, default=75)
    ap.add_argument("--teachers", nargs="+", default=["jl:glm-5.3-flash", "jl:deepseek-v4.1-flash-1017"])
    ap.add_argument("--scenario-workers", type=int, default=3)
    ap.add_argument("--attempt-workers", type=int, default=4)
    ap.add_argument("--max-harder", type=int, default=15)
    ap.add_argument("--max-repairs", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--target-scenarios", type=int, default=0,
                    help="scale-up mode: balanced grid of (target - max_harder) base scenarios, "
                         "then up to max_harder harder versions (levels 4-5 come mostly from these)")
    a = ap.parse_args()
    t0 = time.time()
    pack = packmod.load_pack(a.company_id)
    cat_path = packmod.pack_dir(a.company_id) / "catalog.json"
    catalog = read_json(cat_path) if cat_path.exists() else taskmod.build_catalog(pack)
    if a.target_scenarios:
        cells = grid.balanced_grid(catalog, a.target_scenarios - a.max_harder, seed=a.seed)
        a.max_scenarios = len(cells)
        print(f"catalog: {len(catalog['tasks'])} tasks; balanced grid: {json.dumps(grid.grid_summary(cells))}", flush=True)
    else:
        cells = grid.grid_for_catalog(catalog, seed=a.seed)
        print(f"catalog: {len(catalog['tasks'])} tasks; pairwise grid: {len(cells)} cells; using {min(len(cells), a.max_scenarios)}", flush=True)
    write_json(DATA / "pilot" / a.company_id / "grid.json",
               [{"task": c["task"]["task_id"], "outcome": c["outcome"]["outcome_id"], "persona": c["persona"]} for c in cells])
    scenarios = write_scenarios(pack, cells[: a.max_scenarios], a.scenario_workers)
    ok = [s for s in scenarios if not s["oracle_problems"]]
    print(f"scenarios: {len(scenarios)} written, {len(ok)} passed the oracle", flush=True)
    asyncio.run(run_attempts(pack, ok, a.teachers, a.attempt_workers, max_repairs=a.max_repairs))
    harder = write_harder_versions(pack, scenarios, a.max_harder, a.scenario_workers)
    harder_ok = [s for s in harder if not s["oracle_problems"]]
    print(f"harder versions: {len(harder)} written, {len(harder_ok)} passed the oracle", flush=True)
    asyncio.run(run_attempts(pack, harder_ok, a.teachers, a.attempt_workers, max_repairs=a.max_repairs))
    print(json.dumps(summarize(a.company_id, a.teachers, scenarios + harder, t0), indent=1), flush=True)


if __name__ == "__main__":
    main()
