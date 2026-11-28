"""Step 6 selection and reply-length audit (PLAN.md).

  python -m sft.select [--company-id uk_home_broadband] [--out data/selected/selected.json]

From accepted attempts, keeps the best one per scenario (fewest unnecessary calls,
then shortest agent replies), or two if a second accepted attempt solves the scenario
with a clearly different tool-call sequence. Reports reply-length distributions before
and after filtering to detect judge length bias.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

from sft.common import DATA, read_json, write_json


def reply_lengths(att: dict) -> list[int]:
    """Return character lengths of non-whitespace assistant text turns in an attempt."""
    return [len((t.get("content") or "").strip()) for t in att.get("turns") or [] if t.get("role") == "assistant"]


def total_reply_chars(att: dict) -> int:
    """Return sum of assistant text character lengths across all turns in an attempt."""
    return sum(reply_lengths(att))


def tool_signature(att: dict) -> tuple[str, ...]:
    """Return ordered tuple of tool names called during an attempt (router-only = empty)."""
    return tuple(d["name"] for d in att.get("tool_calls_detail") or [])


def _length_stats(atts: list[dict]) -> dict:
    per_turn = [n for a in atts for n in reply_lengths(a)]
    per_conv = [total_reply_chars(a) for a in atts]
    if not per_conv:
        return {"conversations": 0, "replies": 0, "reply_median_chars": None, "reply_mean_chars": None,
                "conv_median_chars": None, "conv_mean_chars": None}
    return {
        "conversations": len(per_conv),
        "replies": len(per_turn),
        "reply_median_chars": round(statistics.median(per_turn), 1) if per_turn else None,
        "reply_mean_chars": round(statistics.mean(per_turn), 1) if per_turn else None,
        "conv_median_chars": round(statistics.median(per_conv), 1),
        "conv_mean_chars": round(statistics.mean(per_conv), 1),
    }


def _find_scenario(scenario_id: str) -> dict | None:
    for p in (DATA / "scenarios").rglob(f"{scenario_id}.json"):
        return read_json(p)
    return None


def select_attempts(attempts: list[dict], scenarios_by_id: dict[str, dict] | None = None) -> tuple[list[dict], dict]:
    """Select 1 (or 2 if distinct tool paths) best accepted attempts per scenario."""
    by_sc: dict[str, list[dict]] = defaultdict(list)
    for a in attempts:
        if a.get("accepted"):
            by_sc[a["scenario_id"]].append(a)

    kept: list[dict] = []
    two_kept = 0
    for sid in sorted(by_sc):
        sc = (scenarios_by_id or {}).get(sid) or _find_scenario(sid) or {}
        exp_n = len(sc.get("expected_actions") or [])

        def rank(a: dict) -> tuple:
            n_calls = len(a.get("tool_calls_detail") or [])
            extra_calls = max(0, n_calls - exp_n)
            return (extra_calls, n_calls, total_reply_chars(a), a.get("n_agent_turns", 0), a.get("format_retries", 0), a["attempt_id"])

        ranked = sorted(by_sc[sid], key=rank)
        best = ranked[0]
        kept.append(best)
        best_sig = tool_signature(best)
        for cand in ranked[1:]:
            if tool_signature(cand) != best_sig:
                kept.append(cand)
                two_kept += 1
                break

    exec_pass = [a for a in attempts if (a.get("execution") or {}).get("success")]
    accepted = [a for a in attempts if a.get("accepted")]
    rejected_after_exec = [a for a in exec_pass if not a.get("accepted")]
    report = {
        "total_attempts": len(attempts),
        "exec_pass_attempts": len(exec_pass),
        "accepted_attempts": len(accepted),
        "scenarios_with_accepted": len(by_sc),
        "selected_attempts": len(kept),
        "scenarios_keeping_two_paths": two_kept,
        "reply_lengths": {
            "all_exec_pass": _length_stats(exec_pass),
            "judge_rejected_exec_pass": _length_stats(rejected_after_exec),
            "all_accepted": _length_stats(accepted),
            "selected": _length_stats(kept),
        },
        "kept_attempt_ids": [a["attempt_id"] for a in kept],
    }
    return kept, report


def load_attempts(attempts_dir: Path, company_id: str | None = None) -> list[dict]:
    """Load attempt JSON files from attempts_dir, optionally filtered by company_id."""
    out = []
    for p in sorted(attempts_dir.rglob("*.json")):
        att = read_json(p)
        if company_id and not att.get("scenario_id", "").startswith(company_id + "-"):
            continue
        out.append(att)
    return out


def main() -> None:
    """CLI entrypoint for selecting diverse SFT attempts."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--attempts", type=Path, default=DATA / "attempts")
    ap.add_argument("--company-id", default=None)
    ap.add_argument("--out", type=Path, default=DATA / "selected" / "selected.json")
    a = ap.parse_args()
    atts = load_attempts(a.attempts, a.company_id)
    _, report = select_attempts(atts)
    write_json(a.out, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
