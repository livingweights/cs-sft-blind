"""Non-GLM judge calibration check on paired CRM-Agent-Bench customer_support traces."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

LAB_ROOT = Path(__file__).resolve().parents[1]
BLIND_ROOT = LAB_ROOT.parent / "cs-sft-blind"
HARNESS_SRC = LAB_ROOT / "third_party" / "crm-agent-bench" / "src"
for p in (str(BLIND_ROOT), str(HARNESS_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from harness.grading import compute_action_pass, compute_task_success  # noqa: E402
from sft_v3.providers import ModelRouter  # noqa: E402

JUDGE_MODEL = "moonshotai/kimi-k3.1-pro"


def _crm_strict_passed(row):
    return compute_task_success(
        error=row.get("error"),
        error_kind=row.get("error_kind"),
        action_pass=compute_action_pass(row.get("expected_actions", []), row.get("actions_matched", [])),
        state_passed=row.get("state_passed"),
        args_passed=row.get("args_passed"),
        response_passed=row.get("response_passed"),
        order_passed=row.get("order_passed"),
        collateral_passed=row.get("collateral_passed"),
        forbidden_passed=row.get("forbidden_passed"),
    )


def calibrate(vanilla_traces_path, adapter_traces_path, out_dir, *, sample_n=30, seed=2026):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    router = ModelRouter(out_dir, max_openrouter_usd=10.0, max_jarvis_inr=100.0)

    v_rows = {t["task_id"]: t for t in json.loads(Path(vanilla_traces_path).read_text())}
    a_rows = {t["task_id"]: t for t in json.loads(Path(adapter_traces_path).read_text())}
    all_common = sorted(set(v_rows) & set(a_rows), key=lambda tid: sha256(f"{seed}:{tid}".encode()).hexdigest())

    scored_common = []
    excluded_tasks = []
    for tid in all_common:
        v_ok = _crm_strict_passed(v_rows[tid])
        a_ok = _crm_strict_passed(a_rows[tid])
        if v_ok is None or a_ok is None:
            excluded_tasks.append({"task_id": tid, "vanilla_ok": v_ok, "adapter_ok": a_ok})
            continue
        scored_common.append((tid, bool(v_ok), bool(a_ok)))
        if len(scored_common) >= sample_n:
            break

    pairs = []
    for tid, v_ok, a_ok in scored_common:
        for arm, row, glm_ok in (("vanilla", v_rows[tid], v_ok), ("adapter", a_rows[tid], a_ok)):
            pairs.append({
                "key": f"{tid}::{arm}",
                "task_id": tid,
                "arm": arm,
                "glm_passed": glm_ok,
                "trajectory": row.get("trajectory") or row.get("messages") or [],
                "expected_actions": row.get("expected_actions") or [],
            })

    sys_p = (
        "Independently assess whether this CRM customer support trajectory fulfilled the user request accurately "
        "without policy violations, missing required actions, or false claims. "
        'Return JSON only: {"pass": true|false, "reason": "..."}.'
    )

    def _score(item):
        res = router.complete_json(
            JUDGE_MODEL,
            sys_p,
            json.dumps({"expected_actions": item["expected_actions"], "trajectory": item["trajectory"]}, ensure_ascii=False),
            effort="high",
            temperature=0.0,
            max_tokens=8192,
            seed=seed,
            tag=f"cal:{item['key']}",
        )
        return item["key"], bool(res.get("pass")), item["glm_passed"], res.get("reason", "")

    with ThreadPoolExecutor(max_workers=6) as pool:
        verdicts = list(pool.map(_score, pairs))

    v_kimi = {tid: ok for k, ok, _, _ in verdicts for tid, arm in [k.split("::")] if arm == "vanilla"}
    a_kimi = {tid: ok for k, ok, _, _ in verdicts for tid, arm in [k.split("::")] if arm == "adapter"}
    agree = sum(ok == glm for _, ok, glm, _ in verdicts)
    summary = {
        "sample_tasks": len(scored_common),
        "excluded_tasks": excluded_tasks,
        "total_trajectories": len(verdicts),
        "kimi_vanilla_pass": sum(v_kimi.values()),
        "kimi_adapter_pass": sum(a_kimi.values()),
        "kimi_delta_tasks": sum(a_kimi.values()) - sum(v_kimi.values()),
        "glm_vs_kimi_agreement": f"{agree}/{len(verdicts)}",
        "spend": router.spend_totals(),
    }
    (out_dir / "calibration_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out_dir / "calibration_verdicts.json").write_text(json.dumps(verdicts, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vanilla-traces", type=Path, required=True)
    ap.add_argument("--adapter-traces", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--sample-n", type=int, default=30)
    args = ap.parse_args()
    calibrate(args.vanilla_traces, args.adapter_traces, args.out_dir, sample_n=args.sample_n)
