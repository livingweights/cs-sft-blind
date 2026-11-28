"""Smoke test (PLAN.md step 0): one company, one scenario, end to end.

  python -m sft.smoke --company-id uk_home_broadband --teacher jl:deepseek-v4.1-flash-1017

Builds the catalog, picks one write-with-consent outcome, writes and
oracle-checks one scenario, runs one conversation through the harness with the
teacher and the GLM customer, grades it, and saves the attempt. Rendering into
training rows runs separately in the project venv (scripts/render_attempts.py).
"""

from __future__ import annotations

import argparse
import json
import random

from sft import generate, pack as packmod, personas, tasks as taskmod
from sft.common import DATA, read_json, write_json


def pick_outcome(catalog: dict) -> tuple[dict, dict]:
    """Prefer a write that needs consent and a missing detail, without failures (a level 3 case)."""
    best = None
    for t in catalog["tasks"]:
        if t.get("problems"):
            continue
        for o in t["outcomes"]:
            k = o.get("knobs", {})
            score = (k.get("write_with_consent", False), k.get("missing_details", False), not k.get("tool_failure"),
                     not k.get("multi_request"), not k.get("blocked"))
            if best is None or score > best[0]:
                best = (score, t, o)
    return best[1], best[2]


def main() -> None:
    """CLI entrypoint to generate one test scenario + single teacher attempt for a pack."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--company-id", required=True)
    ap.add_argument("--teacher", default="jl:deepseek-v4.1-flash-1017")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    pack = packmod.load_pack(a.company_id)
    cat_path = packmod.pack_dir(a.company_id) / "catalog.json"
    catalog = read_json(cat_path) if cat_path.exists() else taskmod.build_catalog(pack)
    n_out = sum(len(t["outcomes"]) for t in catalog["tasks"])
    print(f"catalog: {len(catalog['tasks'])} tasks, {n_out} outcomes, problems in {sum(bool(t.get('problems')) for t in catalog['tasks'])}")

    task, outcome = pick_outcome(catalog)
    persona = personas.persona(personas.DISCLOSURE[1], personas.GOAL[0], personas.PRESSURE[0], outcome, rng)
    sid = f"{a.company_id}-smoke-001"
    sc_path = DATA / "scenarios" / a.company_id / f"{sid}.json"
    sc = read_json(sc_path) if sc_path.exists() else taskmod.write_scenario(pack, task, outcome, persona, sid)
    write_json(sc_path, sc)
    print(f"scenario {sid}: task={task['task_id']} outcome={outcome['outcome_id']} level={sc['difficulty']} "
          f"oracle_problems={len(sc['oracle_problems'])} revisions={len(sc['oracle_history']) - 1}")
    if sc["oracle_problems"]:
        print(json.dumps(sc["oracle_problems"], indent=1))
        raise SystemExit("scenario failed the oracle check")

    result = generate.run_sync(pack, sc, a.teacher, sample=0)
    path = generate.save_attempt(result)
    ex = result["execution"]
    print(f"attempt: turns={result['n_agent_turns']} model_calls={len(result['calls'])} format_retries={result['format_retries']} "
          f"seconds={result['seconds']} stopped={result['stopped']}")
    print(f"execution: success={ex['success']} " + " ".join(f"{k}={ex[k]}" for k in ("action_pass", "state", "args", "order", "forbidden", "collateral", "response")))
    if ex["failures"] or ex["error"]:
        print("failures:", ex["failures"], ex["error"])
    if result["judge"]:
        print(f"judge: {result['judge'].get('verdict')} issues={len(result['judge'].get('issues', []))}")
    print(f"accepted={result['accepted']} saved {path.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()
