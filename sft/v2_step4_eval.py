"""Pilot v2 Step 4 local diagnostics: compare vanilla vs epoch_1 vs epoch_2 on fixed v2 requests."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from collections import Counter
from pathlib import Path

from sft import v2_step1
from sft.common import DATA, REPO, read_json, write_json

V2_ROOT = DATA / "pilot" / "v2"
V2_EVAL_DIR = V2_ROOT / "eval"
V2_REQUESTS = V2_ROOT / "requests" / "step1_requests.jsonl"
V2_VANILLA = V2_ROOT / "vanilla_ref" / "vanilla_ref.jsonl"


def build_eval_slices() -> dict:
    """Create deterministic fixed-router (all 273) and 40-row node diagnostic slices."""
    reqs = [json.loads(l) for l in V2_REQUESTS.read_text().splitlines() if l.strip()]
    van = {r["row_id"]: r for r in (json.loads(l) for l in V2_VANILLA.read_text().splitlines() if l.strip())}

    routers = [r for r in reqs if r["kind"] == "router"]
    nodes = [r for r in reqs if r["kind"] == "node"]
    # Pick 40 diverse node steps: 20 where vanilla mismatched tool names + 20 where vanilla matched (both companies)
    n_miss = [r for r in nodes if not van[r["row_id"]].get("tool_names_match")]
    n_hit = [r for r in nodes if van[r["row_id"]].get("tool_names_match")]
    sample_nodes: list[dict] = []
    for pool in (n_miss, n_hit):
        for cid in sorted({r["company_id"] for r in nodes}):
            sub = [r for r in pool if r["company_id"] == cid]
            step = max(1, len(sub) // 10)
            sample_nodes.extend(sub[::step][:10])

    V2_EVAL_DIR.mkdir(parents=True, exist_ok=True)
    r_path = V2_EVAL_DIR / "router_273.jsonl"
    n_path = V2_EVAL_DIR / "node_40.jsonl"
    r_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in routers))
    n_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sample_nodes))
    return {"router_rows": len(routers), "node_rows": len(sample_nodes), "router_path": str(r_path), "node_path": str(n_path)}


def compare_checkpoint_vs_vanilla(label: str, router_jsonl: Path, node_jsonl: Path, out_summary: Path) -> dict:
    """Compute exact Step 4 router recovery/regression + node tool match & length stats (runs in .venv)."""
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(v2_step1.MODEL, revision=v2_step1.REVISION)
    van = {r["row_id"]: r for r in (json.loads(l) for l in V2_VANILLA.read_text().splitlines() if l.strip())}
    r_rows = [json.loads(l) for l in router_jsonl.read_text().splitlines() if l.strip()]
    n_rows = [json.loads(l) for l in node_jsonl.read_text().splitlines() if l.strip()]

    def ntok(s: str | None) -> int:
        return len(tok.encode(s, add_special_tokens=False)) if s else 0

    def pct(vals: list[int], p: float) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        i = (len(s) - 1) * p
        lo = int(i)
        hi = min(lo + 1, len(s) - 1)
        return round(s[lo] * (1 - (i - lo)) + s[hi] * (i - lo), 1)

    def summ(vals: list[int]) -> dict:
        if not vals:
            return {"n": 0}
        return {
            "n": len(vals), "min": min(vals), "p25": pct(vals, 0.25),
            "median": round(statistics.median(vals), 1), "mean": round(statistics.mean(vals), 1),
            "p75": pct(vals, 0.75), "p90": pct(vals, 0.90), "max": max(vals),
        }

    # Router recovery & regression vs vanilla
    r_outcomes = Counter()
    r_exact = 0
    r_eff = 0
    recovered = 0
    regressed = 0
    kept_right = 0
    still_wrong = 0
    r_think_toks: list[int] = []
    r_comp_toks: list[int] = []

    for r in r_rows:
        v = van[r["row_id"]]
        v_ok = bool(v.get("exact_tool_route_match"))
        m_ok = bool(r.get("exact_tool_route_match"))
        if m_ok:
            r_exact += 1
        if r.get("effective_topic_match"):
            r_eff += 1
        if v_ok and m_ok:
            kept_right += 1
        elif (not v_ok) and m_ok:
            recovered += 1
        elif v_ok and (not m_ok):
            regressed += 1
        else:
            still_wrong += 1

        if r.get("finish_reason") == "length":
            r_outcomes["length_no_tool" if not r.get("tool_calls") else "length_with_tool"] += 1
        elif r.get("tool_calls"):
            r_outcomes["called_topic_tool"] += 1
        elif (r.get("content") or "").strip():
            r_outcomes["normal_stop_prose_no_tool"] += 1
        else:
            r_outcomes["normal_stop_empty_no_tool"] += 1

        r_think_toks.append(ntok(r.get("reasoning")))
        r_comp_toks.append(int((r.get("usage") or {}).get("completion_tokens") or 0))

    # Node stats vs vanilla
    n_van_match = 0
    n_mod_match = 0
    n_recovered = 0
    n_regressed = 0
    n_think_toks: list[int] = []
    n_finish = Counter()
    for r in n_rows:
        v = van[r["row_id"]]
        v_ok = bool(v.get("tool_names_match"))
        m_ok = bool(r.get("tool_names_match"))
        n_van_match += v_ok
        n_mod_match += m_ok
        if (not v_ok) and m_ok:
            n_recovered += 1
        elif v_ok and (not m_ok):
            n_regressed += 1
        n_think_toks.append(ntok(r.get("reasoning")))
        n_finish[(r.get("finish_reason"), bool(r.get("tool_calls")))] += 1

    summary = {
        "label": label,
        "router": {
            "total": len(r_rows),
            "exact_tool_route_match": r_exact,
            "exact_tool_route_match_pct": round(100 * r_exact / max(1, len(r_rows)), 1),
            "effective_topic_match": r_eff,
            "effective_topic_match_pct": round(100 * r_eff / max(1, len(r_rows)), 1),
            "vs_vanilla": {
                "vanilla_exact": kept_right + regressed,
                "model_exact": r_exact,
                "recovered_from_vanilla_fail": recovered,
                "regressed_from_vanilla_pass": regressed,
                "net_gain": recovered - regressed,
                "kept_right": kept_right,
                "still_wrong": still_wrong,
            },
            "outcomes": dict(r_outcomes),
            "reasoning_tokens_exact": summ(r_think_toks),
            "completion_tokens_vllm": summ(r_comp_toks),
        },
        "node_40": {
            "total": len(n_rows),
            "vanilla_tool_names_match": n_van_match,
            "model_tool_names_match": n_mod_match,
            "model_tool_names_match_pct": round(100 * n_mod_match / max(1, len(n_rows)), 1),
            "recovered": n_recovered,
            "regressed": n_regressed,
            "net_gain": n_recovered - n_regressed,
            "finish_and_tool": {f"{k[0]}|tool={k[1]}": v for k, v in n_finish.items()},
            "reasoning_tokens_exact": summ(n_think_toks),
        },
    }
    write_json(out_summary, summary)
    return summary


def main() -> None:
    """CLI entrypoint for v2 Step 4 local slice evaluation (build-slices, run-local, summarize)."""
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build-slices")

    p_run = sub.add_parser("run-local")
    p_run.add_argument("--label", required=True)
    p_run.add_argument("--base-url", default="http://127.0.0.1:18000/v1")
    p_run.add_argument("--workers", type=int, default=16)

    p_cmp = sub.add_parser("summarize")
    p_cmp.add_argument("--label", required=True)

    a = ap.parse_args()
    if a.cmd == "build-slices":
        print(json.dumps(build_eval_slices(), indent=2))
    elif a.cmd == "run-local":
        r_out = V2_EVAL_DIR / f"{a.label}_router_273.jsonl"
        n_out = V2_EVAL_DIR / f"{a.label}_node_40.jsonl"
        r_res = asyncio.run(v2_step1.measure_vanilla_all(
            V2_EVAL_DIR / "router_273.jsonl",
            base_url=a.base_url,
            workers=a.workers,
            cache_dir=V2_EVAL_DIR / f"cache_{a.label}_router",
            out_jsonl=r_out,
        ))
        n_res = asyncio.run(v2_step1.measure_vanilla_all(
            V2_EVAL_DIR / "node_40.jsonl",
            base_url=a.base_url,
            workers=a.workers,
            cache_dir=V2_EVAL_DIR / f"cache_{a.label}_node",
            out_jsonl=n_out,
        ))
        print(json.dumps({"router": r_res, "node": n_res}, indent=2))
    elif a.cmd == "summarize":
        res = compare_checkpoint_vs_vanilla(
            a.label,
            V2_EVAL_DIR / f"{a.label}_router_273.jsonl",
            V2_EVAL_DIR / f"{a.label}_node_40.jsonl",
            V2_EVAL_DIR / f"{a.label}_summary.json",
        )
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
