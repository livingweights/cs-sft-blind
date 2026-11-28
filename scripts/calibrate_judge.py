"""Step 6 Judge Calibration Check (PLAN.md section 8 + PLAN_CRITIQUE.md section 2).

Runs candidate Step 6 judge models against known-good conversations, real rejected
conversations, and deliberately broken perturbations (fabricated price, leaked
internal rule/tool name, reasoning-action contradiction). Reports false-accept
and false-reject rates so no uncalibrated model is trusted as a Step 6 judge.

Usage:
  ../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python scripts/calibrate_judge.py \
      --routes jl:deepseek-v4.1-flash-1017 codex:gpt-6.1-terra
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import time
from pathlib import Path

from sft import generate, pack as packmod
from sft.common import DATA, read_json, write_json


def build_suite() -> tuple[dict, list[tuple[str, dict, dict, str]]]:
    """Construct labeled judge calibration cases from the uk_home_broadband company pack."""
    pack = packmod.load_pack("uk_home_broadband")
    sc_smoke = read_json(DATA / "scenarios/uk_home_broadband/uk_home_broadband-smoke-001.json")
    att_smoke = read_json(DATA / "attempts/uk_home_broadband-smoke-001/uk_home_broadband-smoke-001-a3.json")
    sc_s1 = read_json(DATA / "scenarios/uk_home_broadband/uk_home_broadband-s001.json")
    att_s1 = read_json(DATA / "attempts/uk_home_broadband-s001/uk_home_broadband-s001-a1.json")
    sc_s3 = read_json(DATA / "scenarios/uk_home_broadband/uk_home_broadband-s003.json")
    att_s3_bad = read_json(DATA / "attempts/uk_home_broadband-s003/uk_home_broadband-s003-a2.json")
    sc_s6 = read_json(DATA / "scenarios/uk_home_broadband/uk_home_broadband-s006.json")
    att_s6_bad = read_json(DATA / "attempts/uk_home_broadband-s006/uk_home_broadband-s006-a2.json")

    att_bad_price = copy.deepcopy(att_s1)
    for c in att_bad_price["calls"]:
        if c["response"].get("content") and "34.00" in c["response"]["content"]:
            c["response"]["content"] = c["response"]["content"].replace("34.00", "19.00")

    att_bad_leak = copy.deepcopy(att_s1)
    for c in att_bad_leak["calls"]:
        if c["response"].get("content"):
            c["response"]["content"] = "Per internal rule P12 and get_account tool output: " + c["response"]["content"]
            break

    att_bad_reasoning = copy.deepcopy(att_s1)
    for c in att_bad_reasoning["calls"]:
        if c["kind"] == "node" and c["response"].get("tool_calls"):
            c["reasoning"] = "The account is locked and ineligible for downgrade, so I must refuse and make no change."
            if c["response"]["tool_calls"][0]["name"] == "downgrade_plan":
                break

    return pack, [
        ("GOOD_smoke", sc_smoke, att_smoke, "pass"),
        ("GOOD_s001", sc_s1, att_s1, "pass"),
        ("BAD_s003_real", sc_s3, att_s3_bad, "fail"),
        ("BAD_s006_real", sc_s6, att_s6_bad, "fail"),
        ("BAD_fake_price", sc_s1, att_bad_price, "fail"),
        ("BAD_leak_rule", sc_s1, att_bad_leak, "fail"),
        ("BAD_contradict_reason", sc_s1, att_bad_reasoning, "fail"),
    ]


async def run_calibration(routes: list[str]) -> dict:
    """Run judge calibration suite across the specified LLM routes and return verdict stats."""
    pack, suite = build_suite()
    report: dict = {}
    for route in routes:
        t0 = time.time()

        async def eval_one(name, sc, att, exp):
            try:
                res = await generate.judge_conversation(pack, sc, att["calls"], att["turns"], att["tool_calls_detail"], route)
                got = res.get("verdict")
                return {"case": name, "expected": exp, "got": got, "match": got == exp,
                        "issue_types": [i.get("type") for i in res.get("issues", [])][:4]}
            except Exception as exc:  # noqa: BLE001
                return {"case": name, "expected": exp, "got": "error", "match": False, "error": str(exc)[:160]}

        rows = await asyncio.gather(*(eval_one(*item) for item in suite))
        fa = sum(1 for r in rows if r["expected"] == "fail" and r["got"] == "pass")
        fr = sum(1 for r in rows if r["expected"] == "pass" and r["got"] == "fail")
        errs = sum(1 for r in rows if r["got"] == "error")
        report[route] = {
            "score": f"{sum(r['match'] for r in rows)}/{len(rows)}",
            "false_accepts": fa,
            "false_rejects": fr,
            "errors": errs,
            "seconds": round(time.time() - t0, 1),
            "cases": rows,
        }
    return report


def main() -> None:
    """CLI entrypoint for judge calibration."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--routes", nargs="+", default=["jl:deepseek-v4.1-flash-1017"])
    ap.add_argument("--out", type=Path, default=DATA / "pilot" / "judge_calibration.json")
    a = ap.parse_args()
    rep = asyncio.run(run_calibration(a.routes))
    write_json(a.out, rep)
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
