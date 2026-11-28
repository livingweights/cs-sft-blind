"""Run attempts for saved scenarios with one or more teachers (PLAN.md step 5).

  python -m sft.attempts --scenario data/scenarios/<company>/<id>.json \
      --teachers jl:deepseek-v4.1-flash-1017 codex:gpt-6.1-terra claude:claude-opus-5-5 --start-sample 1
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from sft import generate, pack as packmod
from sft.common import read_json


def summary(r: dict) -> str:
    """Format a compact single-line status report for one completed attempt."""
    ex = r["execution"]
    j = r["judge"] or {}
    fails = "; ".join(ex["failures"][:3]) if ex["failures"] else (ex["error"] or "")
    return (f"{r['attempt_id']} teacher={r['teacher']} turns={r['n_agent_turns']} calls={len(r['calls'])} "
            f"fmt_retries={r['format_retries']} prov_retries={r.get('provenance_retries', 0)} {r['seconds']}s | "
            f"exec={'pass' if ex['success'] else 'fail'} judge={j.get('verdict')} accepted={r['accepted']}"
            + (f" | {fails[:300]}" if not ex["success"] else "")
            + (f" | judge issues: {[i.get('type') + ': ' + i.get('detail', '')[:120] for i in j.get('issues', [])][:3]}" if j.get("verdict") == "fail" else ""))


async def run(scenario: Path, teachers: list[str], start: int) -> None:
    """Run and persist one attempt per teacher route for a single scenario file."""
    sc = read_json(scenario)
    pack = packmod.load_pack(sc["company_id"])
    for i, route in enumerate(teachers):
        try:
            r = await generate.run_attempt(pack, sc, route, sample=start + i)
        except Exception as exc:  # noqa: BLE001  (one bad attempt must not stop the others)
            print(f"{sc['scenario_id']} teacher={route} ERROR {type(exc).__name__}: {str(exc)[:300]}", flush=True)
            continue
        generate.save_attempt(r)
        print(summary(r), flush=True)


def main() -> None:
    """CLI entrypoint to generate multi-teacher attempts for one scenario."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", type=Path, required=True)
    ap.add_argument("--teachers", nargs="+", required=True)
    ap.add_argument("--start-sample", type=int, default=1)
    a = ap.parse_args()
    asyncio.run(run(a.scenario, a.teachers, a.start_sample))


if __name__ == "__main__":
    main()
