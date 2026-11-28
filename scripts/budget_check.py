"""Phase A prompt-budget gate for new company packs (SCALE_PLAN.md stage 1b).

Run with the pinned harness venv:
  H=../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python
  $H scripts/budget_check.py static                       # sizes + budget issues, no GPU
  $H scripts/budget_check.py openers [--company-id X]     # 20 first customer messages per company (GLM-5.3 Flash)
  $H scripts/budget_check.py smoke --base-url http://127.0.0.1:18100/v1   # vanilla LFM3, temp 0, first turn only
  $H scripts/budget_check.py report

The smoke runs vanilla LFM3 through the harness's own graph agent (router + node, real
tools over the pack's sample records) on one opening customer message per call, and records
what the router and node did: called a tool, wrote prose with no tool, or hit the length limit.
The two pilot v2 packs are run the same way as the reference. Nothing from the benchmark is used.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sft import pack as packmod  # noqa: E402
from sft.common import DATA, REPO, read_json, write_json  # noqa: E402

MANIFEST = DATA / "companies" / "manifest.json"
OUT = DATA / "phaseA"
MODEL = "LiquidAI/LFM3-1.7B"
ROUTER_MARKERS = ("_unsafe", "_out_of_scope")
# packmod.build_agent swaps graph_cli._create_llm_client globally while it builds; serialise it.
import threading  # noqa: E402

_BUILD_LOCK = threading.Lock()


def roster() -> list[dict]:
    """Return company entries from data/companies/manifest.json."""
    return read_json(MANIFEST)["companies"]


def load_company_pack(entry: dict) -> dict | None:
    """Load the pack JSON for a manifest company entry."""
    path = REPO / entry["pack"] if entry.get("pack") else packmod.pack_dir(entry["company_id"]) / "pack.json"
    return read_json(path) if path.exists() else None


# --------------------------------------------------------------------------- static


def static() -> dict:
    """Compute static character and token budget statistics across all manifest company packs."""
    from harness.graph_agent import _get_classifier_prompt

    rep = {}
    for e in roster():
        p = load_company_pack(e)
        if p is None:
            rep[e["company_id"]] = {"status": "no pack yet"}
            continue
        a = p["agent"]
        rep[e["company_id"]] = {
            "name": p["name"], "split": e["split"], "pilot": bool(e.get("pilot")),
            "format_errors": packmod.validate_pack(p),
            "budget_issues": packmod.prompt_budget_issues(p),
            "system_prompt_chars": len(a["system_prompt"]),
            "router_prompt_chars": len(_get_classifier_prompt(a["system_prompt"])),
            "node_instruction_chars": {n: len(c["instructions"]) for n, c in a["nodes"].items()},
            "policy_rules": len(p["policy"]), "tools": len(p["tools"]), "nodes": len(a["nodes"]),
            "collections": len(p["collections"]),
        }
    write_json(OUT / "static.json", rep)
    for cid, r in rep.items():
        if "name" in r:
            print(f"{cid:22s} sys={r['system_prompt_chars']:4d} router={r['router_prompt_chars']:5d} "
                  f"nodes={r['nodes']} max_node={max(r['node_instruction_chars'].values()):5d} "
                  f"tools={r['tools']:2d} rules={r['policy_rules']:2d} fmt={len(r['format_errors'])} budget={len(r['budget_issues'])}")
        else:
            print(f"{cid:22s} {r['status']}")
    return rep


# --------------------------------------------------------------------------- openers

OPENER_SYSTEM = "You write realistic first messages that customers send to a company's support chat. Return only JSON."
OPENER_PROMPT = """Company: {name} ({industry}, {region}). Support topics:
{topics}

Sample customer records (use their real details so the agent can look them up):
{records}

Write {n} different first messages a customer might send, spread across the topics (at least 2 per topic) \
plus 2 that need no topic tools (a greeting-only message and one clearly unrelated to this company). \
Vary length, tone and how many details are given (some give their identifying details up front, some give none). \
English only. Return {{"openers": [{{"message": "...", "intended_topic": "<topic name or _out_of_scope or none>"}}]}}."""


def make_openers(company_id: str | None, n: int = 20) -> None:
    """Generate synthetic customer smoke-test openers for Phase A budget verification."""
    from sft.llm import call_json

    for e in roster():
        if company_id and e["company_id"] != company_id:
            continue
        p = load_company_pack(e)
        dst = OUT / "openers" / f"{e['company_id']}.json"
        if p is None or dst.exists():
            continue
        topics = "\n".join(f"- {k}: {v['description']}" for k, v in p["agent"]["nodes"].items())
        recs = json.dumps(p["sample_records"], ensure_ascii=False)[:6000]
        out = call_json("jl:glm-5.3-flash", OPENER_SYSTEM,
                        OPENER_PROMPT.format(name=p["name"], industry=p["industry"], region=p["region"],
                                             topics=topics, records=recs, n=n),
                        effort="low", tag=f"phaseA-openers:{e['company_id']}", required_keys=("openers",))
        write_json(dst, out)
        print(f"{e['company_id']}: {len(out['openers'])} openers")


# --------------------------------------------------------------------------- smoke


async def _one_turn(pack: dict, message: str, base_url: str) -> list[dict]:
    from harness.llm.openai_client import OpenAIClient  # harness mechanism
    from sft.student_filter import install_call_recorder

    student = OpenAIClient(model=MODEL, api_key="EMPTY", base_url=base_url)
    calls = install_call_recorder(student)
    with _BUILD_LOCK:
        agent, _env = packmod.build_agent(pack, pack["sample_records"], student,
                                          yaml_dir=OUT / "agents" / pack["company_id"])
    try:
        await asyncio.wait_for(agent.run(message, history=[]), timeout=600)
    except Exception as ex:  # noqa: BLE001
        calls.append({"error": f"{type(ex).__name__}: {str(ex)[:200]}"})
    finally:
        await student.aclose()
    return calls


def smoke(base_url: str, workers: int) -> None:
    """Run one-turn live student smoke tests over generated openers against a vLLM server."""
    jobs = []
    for e in roster():
        p = load_company_pack(e)
        op = OUT / "openers" / f"{e['company_id']}.json"
        if p is None or not op.exists():
            continue
        for i, o in enumerate(read_json(op)["openers"]):
            dst = OUT / "smoke" / e["company_id"] / f"{i:02d}.json"
            if not dst.exists():
                jobs.append((p, o, dst))

    def run(job):
        p, o, dst = job
        calls = asyncio.run(_one_turn(p, o["message"], base_url))
        write_json(dst, {"opener": o, "calls": calls})
        return dst

    with ThreadPoolExecutor(workers) as ex:
        for i, d in enumerate(ex.map(run, jobs), 1):
            if i % 20 == 0:
                print(f"{i}/{len(jobs)}", flush=True)
    print(f"smoke done: {len(jobs)} new")


# --------------------------------------------------------------------------- report


def _pct(a, b):
    return round(100 * a / b, 1) if b else None


def report() -> dict:
    """Aggregate Phase A smoke results into smoke_report.json and print per-company stats."""
    rep = {}
    for e in roster():
        d = OUT / "smoke" / e["company_id"]
        if not d.exists():
            continue
        r = {"router": 0, "router_tool": 0, "router_prose": 0, "router_length": 0, "router_topic_match": 0,
             "router_prompt_tokens": [], "router_completion_tokens": [], "node_steps": 0, "node_length": 0,
             "node_prompt_tokens": [], "node_completion_tokens": [], "errors": 0}
        for f in sorted(d.glob("*.json")):
            rec = read_json(f)
            intended = rec["opener"].get("intended_topic")
            if not rec["calls"]:
                r["errors"] += 1
            if intended == "none":
                continue  # greeting-only: the router may legitimately answer without a topic
            for c in rec["calls"]:
                if "error" in c:
                    r["errors"] += 1
                    continue
                u = c.get("usage") or {}
                if c["kind"] == "router":
                    r["router"] += 1
                    called = [t["name"] for t in c.get("tool_calls") or []]
                    if c.get("finish_reason") == "length":
                        r["router_length"] += 1
                    elif called:
                        r["router_tool"] += 1
                        if intended and (called[0] == intended or (intended == "none" and called[0] in ROUTER_MARKERS)):
                            r["router_topic_match"] += 1
                    else:
                        r["router_prose"] += 1
                    r["router_prompt_tokens"].append(u.get("prompt_tokens", 0))
                    r["router_completion_tokens"].append(u.get("completion_tokens", 0))
                else:
                    r["node_steps"] += 1
                    r["node_length"] += c.get("finish_reason") == "length"
                    r["node_prompt_tokens"].append(u.get("prompt_tokens", 0))
                    r["node_completion_tokens"].append(u.get("completion_tokens", 0))
        summ = {
            "router_calls": r["router"],
            "router_tool_pct": _pct(r["router_tool"], r["router"]),
            "router_prose_no_tool_pct": _pct(r["router_prose"], r["router"]),
            "router_length_cutoff_pct": _pct(r["router_length"], r["router"]),
            "router_intended_topic_pct": _pct(r["router_topic_match"], r["router"]),
            "node_steps": r["node_steps"],
            "node_length_cutoff_pct": _pct(r["node_length"], r["node_steps"]),
            "errors": r["errors"],
        }
        for k in ("router_prompt_tokens", "router_completion_tokens", "node_prompt_tokens", "node_completion_tokens"):
            v = r[k]
            summ[k] = {"median": statistics.median(v), "max": max(v)} if v else None
        rep[e["company_id"]] = summ
    write_json(OUT / "smoke_report.json", rep)
    for cid, s in rep.items():
        rp, nc = s["router_prompt_tokens"] or {}, s["node_completion_tokens"] or {}
        print(f"{cid:22s} router n={s['router_calls']:2d} tool={s['router_tool_pct']}% prose={s['router_prose_no_tool_pct']}% "
              f"len={s['router_length_cutoff_pct']}% topic={s['router_intended_topic_pct']}% | router_prompt med={rp.get('median')} "
              f"| node steps={s['node_steps']} len={s['node_length_cutoff_pct']}% compl_max={nc.get('max')} | err={s['errors']}")
    return rep


def main() -> None:
    """CLI entrypoint for Phase A budget checks (static, openers, smoke, report)."""
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("static")
    po = sub.add_parser("openers")
    po.add_argument("--company-id")
    ps = sub.add_parser("smoke")
    ps.add_argument("--base-url", required=True)
    ps.add_argument("--workers", type=int, default=8)
    sub.add_parser("report")
    a = ap.parse_args()
    if a.cmd == "static":
        static()
    elif a.cmd == "openers":
        make_openers(a.company_id)
    elif a.cmd == "smoke":
        smoke(a.base_url, a.workers)
    else:
        report()


if __name__ == "__main__":
    main()
