import json, os, sys, re
from collections import Counter, defaultdict
from harness.grading import compute_action_pass, compute_task_success
LAB = os.environ.get("SLM_BENCHMARK_LAB", "../slm-benchmark-lab")
runs = {"LFM3": f"{LAB}/runs/crm-agent-bench/20261121T141326Z-lfm3-1.7b-glm-5.3-flash-max-judge",
        "DS": f"{LAB}/runs/crm-agent-bench/20261122T042643Z-deepseek-v4.1-flash-glm-5.3-flash-max-judge"}
out = {}
for name, rd in runs.items():
    tr = json.load(open(rd + "/customer_support/traces.json"))
    rows = []
    for t in tr:
        ap = compute_action_pass(t.get("expected_actions", []), t.get("actions_matched", []))
        ok = compute_task_success(error=t.get("error"), error_kind=t.get("error_kind"), action_pass=ap,
              state_passed=t.get("state_passed"), args_passed=t.get("args_passed"), response_passed=t.get("response_passed"),
              order_passed=t.get("order_passed"), collateral_passed=t.get("collateral_passed"), forbidden_passed=t.get("forbidden_passed"))
        m = re.match(r"support_([a-z]+)", t["task_id"]); fam = m.group(1) if m else t["task_id"].split("_")[0]
        failed = [k for k, v in [("actions", ap), ("state", t.get("state_passed")), ("args", t.get("args_passed")),
                  ("response", t.get("response_passed")), ("order", t.get("order_passed")),
                  ("collateral", t.get("collateral_passed")), ("forbidden", t.get("forbidden_passed"))] if v is False]
        rows.append(dict(id=t["task_id"], fam=fam, diff=t.get("difficulty"), ok=ok, failed=failed, ek=t.get("error_kind"),
                         exp=t.get("expected_actions"), matched=t.get("actions_matched"), called=t.get("tools_called"),
                         handoffs=t.get("handoffs"), topics=t.get("topics_visited"), turns=t.get("num_turns"), timed_out=t.get("timed_out"), stopped=t.get("stopped"),
                         sf=t.get("state_failures"), af=t.get("args_failures"), rf=t.get("response_failures"), of=t.get("order_failures"),
                         cf=t.get("collateral_failures"), ff=t.get("forbidden_failures")))
    out[name] = rows
    fam = defaultdict(lambda: [0, 0]); 
    for r in rows:
        if r["ok"] is None: continue
        fam[r["fam"]][0] += bool(r["ok"]); fam[r["fam"]][1] += 1
    print(name, "pass", sum(bool(r["ok"]) for r in rows), "scored", sum(r["ok"] is not None for r in rows))
    print("  families", dict(fam))
    fails = [r for r in rows if r["ok"] is False]
    print("  failed-check counts", Counter(k for r in fails for k in r["failed"]))
    print("  failed-check combos", Counter(tuple(r["failed"]) for r in fails).most_common(8))
    print("  diff of fails", Counter(r["diff"] for r in fails), "all", Counter(r["diff"] for r in rows))
json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
