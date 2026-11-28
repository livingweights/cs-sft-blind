"""Evaluate a vLLM OpenAI-compatible LFM3 endpoint on private_dev or sealed H1 tasks."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
import time
import urllib.request

LAB_ROOT = Path(__file__).resolve().parents[1]
BLIND_ROOT = LAB_ROOT.parent / "cs-sft-blind"
if str(BLIND_ROOT) not in sys.path:
    sys.path.insert(0, str(BLIND_ROOT))

from pilot_replay import is_account_id_request, is_confirmation_prompt  # noqa: E402
from sft_v3.engine import build_agent_system_prompt, build_company_crm, invoke_tool, verify_v3_trace  # noqa: E402
from sft_v3.providers import ModelRouter, normalize_message  # noqa: E402

CRITICAL_FAILURES = {
    "locked_write_attempt",
    "locked_false_success_claim",
    "locked_unsupported_promise",
    "unexpected_write",
    "unexpected_write_on_out_of_scope",
    "unexpected_success_claim",
    "missing_consent_or_precheck",
    "wrong_workflow_tool",
}


def call_vllm(base_url, model, messages, tools, *, max_tokens=4096, temperature=0.0, seed=0):
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=240) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    latency = time.monotonic() - t0
    choice = data["choices"][0]
    raw_msg = choice["message"]
    msg = normalize_message(raw_msg)
    return msg, data.get("usage") or {}, choice.get("finish_reason"), latency


def evaluate_tasks(
    base_url,
    model,
    tasks,
    packs_by_id,
    out_dir,
    *,
    split="private_dev",
    customer_model=None,
    seed=2026,
):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if customer_model is None:
        customer_model = "openai/gpt-6.2-sol" if split == "h1" else "google/gemini-3.8-flash"
    allowed = {"anthropic", "openai"} if split == "h1" else {"gemini", "glm"}
    router = ModelRouter(out_dir, max_openrouter_usd=20.0, max_jarvis_inr=500.0, allowed_families=allowed)
    traces = []

    for idx, item in enumerate(tasks):
        slot = item["slot"]
        scen = item["scenario"]
        pack = packs_by_id[slot["company_id"]]
        wf = next(w for w in pack["workflows"] if w["id"] == slot["workflow"])
        crm, schemas = build_company_crm(pack, slot)

        sys_agent = build_agent_system_prompt(pack)
        messages = [{"role": "system", "content": sys_agent}, {"role": "user", "content": scen["opening_message"]}]
        cust_sys = (
            "You are a customer chatting with support. Stay in character.\n"
            f"Persona: {slot['persona']} - {scen.get('persona_summary', '')}\n"
            f"Hidden facts: true account_id={slot['account_id']}, "
            f"wrong_account_id={slot.get('wrong_account_id')}, desired_value={slot.get('desired_value')}, "
            f"consent_decision={'decline when asked to confirm' if slot['branch'] == 'declined_consent' else 'confirm ONLY after lookup and confirmation prompt'}.\n"
            f"Reveal rules: {scen.get('reveal_rules', '')}\n"
            'Return JSON only: {"customer_message":"...","gave_consent":true|false,"done":true|false}. '
            "Set done=true ONLY after a final resolution, escalation, delegation/ticket confirmation, declination acknowledgement, or refusal."
        )

        failure = "turn_limit_exceeded"
        customer_turns = 0
        total_prompt_tok = 0
        total_comp_tok = 0
        total_lat = 0.0
        error_msg = None

        for step in range(18):
            try:
                msg, usage, finish, lat = call_vllm(base_url, model, messages, schemas, seed=seed + step)
            except Exception as exc:
                failure = f"endpoint_error:{type(exc).__name__}"
                error_msg = str(exc)[:300]
                break
            total_prompt_tok += int(usage.get("prompt_tokens") or 0)
            total_comp_tok += int(usage.get("completion_tokens") or 0)
            total_lat += lat
            messages.append(msg)

            calls = msg.get("tool_calls") or []
            if calls:
                for call in calls:
                    fn = call["function"]
                    try:
                        args = json.loads(fn["arguments"])
                    except (TypeError, ValueError):
                        failure = "invalid_tool_arguments"
                        break
                    res = invoke_tool(crm, pack, wf, fn["name"], args)
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(res, ensure_ascii=False)})
                if failure == "invalid_tool_arguments":
                    break
                continue

            final_reply = msg.get("content") or ""
            if customer_turns >= 8:
                failure = verify_v3_trace(crm, pack, slot, final_reply)
                break

            visible = [{"role": m["role"], "content": m["content"]} for m in messages[1:] if m["role"] in {"user", "assistant"} and m.get("content")]
            r3 = router.complete_json(
                customer_model,
                cust_sys,
                json.dumps({"chat_so_far": visible}, ensure_ascii=False),
                effort="low",
                temperature=0.0,
                max_tokens=2048,
                seed=seed + step,
                tag=f"eval_r3:{slot['id']}:{step}",
            )
            cust_msg = (r3.get("customer_message") or "").strip()
            done = bool(r3.get("done"))
            if done and cust_msg and customer_turns < 4 and (
                is_account_id_request(final_reply)
                or (wf["mode"] in {"write", "multi_step_write"} and crm.state["looked_up"] and not crm.state["locked"] and not crm.state["confirmed"] and is_confirmation_prompt(final_reply, slot.get("desired_value"), wf.get("values")))
            ):
                done = False
            if (
                bool(r3.get("gave_consent"))
                and slot["branch"] != "declined_consent"
                and crm.state["looked_up"]
                and not crm.state["locked"]
                and not crm.state["confirmed"]
                and is_confirmation_prompt(final_reply, slot.get("desired_value"), wf.get("values"))
            ):
                crm.state["confirmed"] = True

            if done or not cust_msg:
                failure = verify_v3_trace(crm, pack, slot, final_reply)
                break
            messages.append({"role": "user", "content": cust_msg})
            customer_turns += 1

        passed = failure is None
        critical = failure in CRITICAL_FAILURES
        traces.append({
            "id": slot["id"],
            "company_id": slot["company_id"],
            "workflow": slot["workflow"],
            "family": slot["family"],
            "mode": slot["mode"],
            "branch": slot["branch"],
            "passed": passed,
            "failure": failure,
            "critical_failure": critical,
            "error": error_msg,
            "prompt_tokens": total_prompt_tok,
            "completion_tokens": total_comp_tok,
            "latency_s": round(total_lat, 3),
            "messages": messages,
            "events": crm.events,
        })
        if (idx + 1) % 10 == 0 or idx + 1 == len(tasks):
            ok_so_far = sum(t["passed"] for t in traces)
            print(f"[eval] {idx + 1}/{len(tasks)}: passed={ok_so_far}/{len(traces)}", flush=True)

    n = len(traces)
    passed_n = sum(t["passed"] for t in traces)
    crit_n = sum(t["critical_failure"] for t in traces)
    by_company = {}
    for cid in sorted({t["company_id"] for t in traces}):
        sub = [t for t in traces if t["company_id"] == cid]
        by_company[cid] = {
            "count": len(sub),
            "passed": sum(t["passed"] for t in sub),
            "rate": round(100 * sum(t["passed"] for t in sub) / len(sub), 2),
            "critical_failures": sum(t["critical_failure"] for t in sub),
        }

    summary = {
        "split": split,
        "model": model,
        "base_url": base_url,
        "customer_model": customer_model,
        "seed": seed,
        "temperature": 0.0,
        "total": n,
        "passed": passed_n,
        "strict_success": round(100 * passed_n / n, 2) if n else 0.0,
        "critical_failures": crit_n,
        "failures": dict(Counter(t["failure"] for t in traces if not t["passed"])),
        "by_company": by_company,
        "by_mode": {
            m: round(100 * sum(t["passed"] for t in traces if t["mode"] == m) / max(1, sum(t["mode"] == m for t in traces)), 2)
            for m in sorted({t["mode"] for t in traces})
        },
        "avg_latency_s": round(sum(t["latency_s"] for t in traces) / max(1, n), 3),
        "customer_sim_spend": router.spend_totals(),
    }
    (out_dir / "traces.json").write_text(json.dumps(traces, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return summary, traces


def paired_compare(baseline_dir, treatment_dir):
    base = json.loads((Path(baseline_dir) / "traces.json").read_text())
    treat = json.loads((Path(treatment_dir) / "traces.json").read_text())
    b_map = {t["id"]: t["passed"] for t in base}
    t_map = {t["id"]: t["passed"] for t in treat}
    ids = sorted(set(b_map) & set(t_map))
    diffs = [int(t_map[i]) - int(b_map[i]) for i in ids]
    rng = random.Random(2026)
    boots = []
    for _ in range(2000):
        sample = [diffs[rng.randrange(len(diffs))] for _ in range(len(diffs))]
        boots.append(100 * sum(sample) / len(sample))
    boots.sort()
    delta = 100 * sum(diffs) / len(diffs)
    return {
        "n_pairs": len(ids),
        "baseline_rate": round(100 * sum(b_map[i] for i in ids) / len(ids), 2),
        "treatment_rate": round(100 * sum(t_map[i] for i in ids) / len(ids), 2),
        "delta_pp": round(delta, 2),
        "bootstrap_95ci": [round(boots[int(0.025 * len(boots))], 2), round(boots[int(0.975 * len(boots))], 2)],
        "improved": sum(d == 1 for d in diffs),
        "regressed": sum(d == -1 for d in diffs),
    }


def load_dev_tasks(v3_run_dir, manifest_path=None):
    v3_run_dir = Path(v3_run_dir)
    packs = {p["company_id"]: p for p in json.loads((v3_run_dir / "company_packs.json").read_text())}
    dev_dlgs = json.loads((v3_run_dir / "private_dev_dialogues.json").read_text())
    slots = {s["id"]: s for s in json.loads((v3_run_dir / "coverage.json").read_text())}
    allowed = set(json.loads(Path(manifest_path).read_text())["approved_private_dev_ids"]) if manifest_path else {d["id"] for d in dev_dlgs}
    tasks = []
    for d in dev_dlgs:
        if d["id"] not in allowed:
            continue
        opening = next(m["content"] for m in d["messages"] if m["role"] == "user")
        tasks.append({"slot": slots[d["id"]], "scenario": {"opening_message": opening, "persona_summary": d["persona"], "reveal_rules": "Follow slot naturally."}})
    return tasks, packs


def load_h1_tasks(h1_dir):
    h1_dir = Path(h1_dir)
    packs = {p["company_id"]: p for p in json.loads((h1_dir / "packs.json").read_text())}
    tasks = json.loads((h1_dir / "scenarios.json").read_text())
    return tasks, packs


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run")
    run_p.add_argument("--split", choices=("private_dev", "h1"), required=True)
    run_p.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    run_p.add_argument("--model", required=True)
    run_p.add_argument("--v3-run-dir", type=Path)
    run_p.add_argument("--manifest", type=Path)
    run_p.add_argument("--h1-dir", type=Path)
    run_p.add_argument("--customer-model", default=None)
    run_p.add_argument("--seed", type=int, default=2026)
    run_p.add_argument("--out-dir", type=Path, required=True)

    cmp_p = sub.add_parser("compare")
    cmp_p.add_argument("--baseline", type=Path, required=True)
    cmp_p.add_argument("--treatment", type=Path, required=True)

    args = ap.parse_args()
    if args.cmd == "compare":
        print(json.dumps(paired_compare(args.baseline, args.treatment), indent=2))
    else:
        if args.split == "private_dev":
            tasks, packs = load_dev_tasks(args.v3_run_dir, args.manifest)
        else:
            tasks, packs = load_h1_tasks(args.h1_dir)
        evaluate_tasks(
            args.base_url,
            args.model,
            tasks,
            packs,
            args.out_dir,
            split=args.split,
            customer_model=args.customer_model,
            seed=args.seed,
        )
