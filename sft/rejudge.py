"""Re-run the step 6 judge or turn-k repair on saved execution-passing attempts.

  python -m sft.rejudge [--company-id uk_home_broadband] [--teacher jl:deepseek-v4.1-flash-1017] \
      [--workers 4] [--max-repairs 1] [--repair-failed] [--all]

Modes:
  default          judge saved exec-passing attempts that have no valid pass/fail verdict yet
  --repair-failed  skip re-judging; run turn-k repair up to --max-repairs on saved exec-passing
                   attempts that already have judge.verdict == "fail" and repairs_attempted < max_repairs
  --all            re-judge every exec-passing attempt
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter

from sft import generate, llm, pack as packmod
from sft.common import DATA, read_json, write_json


def _find_scenario(scenario_id: str) -> dict:
    for p in (DATA / "scenarios").rglob(f"{scenario_id}.json"):
        return read_json(p)
    raise FileNotFoundError(scenario_id)


async def _repair_after_fail(
    pack: dict,
    sc: dict,
    att: dict,
    max_repairs: int,
    limited_routes: set[str] | None = None,
) -> tuple[dict, bool]:
    """Run Step 6 turn-k repair loop starting from a saved exec-pass, judge-fail attempt.

    Returns (updated_attempt, hit_limit). When hit_limit is True, the caller must not
    overwrite the original attempt file on disk.
    """
    repairs_done = int(att.get("repairs_attempted") or 0)
    best = att
    sample = int(att.get("sample") or 1)
    teacher_route = att["teacher"]
    judge_route = generate.judge_route_for(teacher_route)
    customer_model = att.get("customer") or generate.CUSTOMER_MODEL
    while (
        repairs_done < max_repairs
        and not best["accepted"]
        and best["execution"]["success"]
        and best.get("judge") is not None
        and best["judge"].get("verdict") == "fail"
    ):
        if limited_routes and (teacher_route in limited_routes or judge_route in limited_routes):
            return best, True
        turn_k = generate._earliest_failing_turn(best["calls"], best["judge"])
        if turn_k is None:
            turn_k = 0  # conversation-level judge issue with step=null -> fresh retry from turn 0
        repairs_done += 1
        prefix_calls, prefix_users = generate._prefix_before_turn(best["calls"], best["turns"], turn_k)
        repaired = await generate._run_once(
            pack,
            sc,
            teacher_route,
            sample,
            customer_model,
            prefix_calls=prefix_calls if turn_k > 0 else None,
            prefix_user_msgs=prefix_users if turn_k > 0 else None,
            sample_seed=sample * 100 + repairs_done,
        )
        j_err = str((repaired.get("judge") or {}).get("error") or "")
        ex_err = str((repaired.get("execution") or {}).get("error") or "")
        if llm.is_limit_error(j_err):
            if limited_routes is not None:
                limited_routes.add(judge_route)
            return best, True
        if llm.is_limit_error(ex_err):
            if limited_routes is not None:
                limited_routes.add(teacher_route)
            return best, True
        repaired["repair_from_turn"] = turn_k
        repaired["repairs_attempted"] = repairs_done
        if repaired["accepted"]:
            return repaired, False
        if repaired["execution"]["success"] and (repaired.get("judge") or {}).get("verdict") == "fail":
            best = repaired
    best["repairs_attempted"] = repairs_done
    return best, False


async def main_async(
    redo_all: bool,
    repair_failed: bool,
    company_id: str | None,
    teacher: str | None,
    workers: int,
    max_repairs: int,
) -> None:
    """Re-judge or turn-k-repair execution-passing attempts with circuit-breaker quota protection."""
    targets = []
    for path in sorted((DATA / "attempts").rglob("*.json")):
        att = read_json(path)
        if company_id and not att.get("scenario_id", "").startswith(company_id + "-"):
            continue
        if teacher and att.get("teacher") != teacher:
            continue
        if not (att.get("execution") or {}).get("success"):
            continue
        verdict = (att.get("judge") or {}).get("verdict")
        if repair_failed:
            if verdict != "fail" or int(att.get("repairs_attempted") or 0) >= max_repairs:
                continue
        elif not redo_all and verdict in ("pass", "fail"):
            continue
        targets.append((path, att))

    mode = "repair-failed" if repair_failed else ("rejudge-all" if redo_all else "rejudge-missing")
    print(f"rejudge[{mode}]: {len(targets)} attempt(s) (workers={workers}, max_repairs={max_repairs})", flush=True)
    sem = asyncio.Semaphore(workers)
    packs: dict[str, dict] = {}
    counts: Counter[str] = Counter()
    limited_routes: set[str] = set()

    async def one(path, att) -> None:
        sc = _find_scenario(att["scenario_id"])
        cid = sc["company_id"]
        if cid not in packs:
            packs[cid] = packmod.load_pack(cid)
        pack = packs[cid]
        async with sem:
            route = generate.judge_route_for(att["teacher"])
            if route in limited_routes or att["teacher"] in limited_routes:
                counts["skipped_limit"] += 1
                return
            if not repair_failed:
                try:
                    judge = await generate.judge_conversation(
                        pack, sc, att["calls"], att["turns"], att["tool_calls_detail"], route
                    )
                except Exception as exc:  # noqa: BLE001
                    err_msg = str(exc)[:300]
                    if llm.is_limit_error(err_msg):
                        limited_routes.add(route)
                        print(f"[circuit-breaker] {route} hit provider limit; skipping remaining {route} calls", flush=True)
                        counts["skipped_limit"] += 1
                        return
                    judge = {"verdict": "error", "issues": [], "error": err_msg}
                att["judge"] = judge
                att["accepted"] = judge.get("verdict") == "pass"

            if not att["accepted"] and max_repairs > 0 and (att.get("judge") or {}).get("verdict") == "fail":
                try:
                    att, hit_limit = await _repair_after_fail(pack, sc, att, max_repairs, limited_routes)
                    if hit_limit:
                        print(f"[circuit-breaker] limit hit during repair of {att['attempt_id']}; keeping original on disk", flush=True)
                        counts["skipped_limit"] += 1
                        return
                except Exception as exc:  # noqa: BLE001
                    err_msg = str(exc)[:300]
                    if llm.is_limit_error(err_msg):
                        limited_routes.add(route)
                        counts["skipped_limit"] += 1
                        return
                    att["repair_error"] = err_msg

            write_json(path, att)
            verdict = (att.get("judge") or {}).get("verdict") or "none"
            counts[verdict] += 1
            rep = f" repairs={att.get('repairs_attempted', 0)}" if att.get("repairs_attempted") else ""
            rturn = f" from_t={att['repair_from_turn']}" if "repair_from_turn" in att else ""
            issues = [f"{i.get('type')}: {str(i.get('detail', ''))[:80]}" for i in (att.get("judge") or {}).get("issues", [])][:3]
            print(f"{att['attempt_id']} ({att['teacher']}): judge={verdict} accepted={att['accepted']}{rep}{rturn} issues={issues}", flush=True)

    await asyncio.gather(*(one(p, a) for p, a in targets))
    print(f"rejudge[{mode}] done: {dict(counts)}", flush=True)


def main() -> None:
    """CLI entrypoint for re-judging or repairing saved SFT attempts."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--repair-failed", action="store_true", help="run turn-k repair directly on saved judge=fail attempts")
    ap.add_argument("--company-id", default=None)
    ap.add_argument("--teacher", default=None)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-repairs", type=int, default=0)
    a = ap.parse_args()
    asyncio.run(main_async(a.all, a.repair_failed, a.company_id, a.teacher, a.workers, a.max_repairs))


if __name__ == "__main__":
    main()
