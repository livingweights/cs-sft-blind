import json, yaml, sys
from collections import Counter, defaultdict
S = sys.argv[1]
ag = yaml.safe_load(open("src/agents/customer_support.yaml"))
def walk(nodes, prefix=""):
    m = {}
    for k, v in nodes.items():
        name = prefix + k
        m[name] = {t["name"] for t in v.get("tools", []) or []}
        if v.get("nodes"): m.update(walk(v["nodes"], name + "__"))
    return m
nodes = walk(ag["nodes"]); print(sorted(nodes))
d = json.load(open(S + "/cs_fail.json"))
def mode(r):
    f = r["failed"]; exp = r["exp"] or []; matched = set(r["matched"] or []); called = set(r["called"] or [])
    avail = set().union(*[nodes.get(t, set()) for t in set(r["topics"] or [])]) if r["topics"] else set()
    missing = [e for e in exp if e not in matched]
    if "actions" in f:
        unreachable = [e for e in missing if e not in avail]
        if unreachable: return "A. misrouted: required tool not in any visited node"
        if missing and all(e not in called for e in missing): return "B. right node, required tool skipped"
        return "B. right node, required tool skipped"
    if "forbidden" in f: return "D. took a forbidden action"
    if "args" in f: return "C. right tool, wrong arguments"
    if "order" in f: return "E. wrong order"
    if "state" in f: return "F. wrong end state"
    if "response" in f: return "G. reply failed the judge"
    return "?"
res = {}
for name in ["LFM3", "DS"]:
    c = Counter(); byfam = defaultdict(Counter); ex = defaultdict(list)
    for r in d[name]:
        if r["ok"] is not False: continue
        m = mode(r); c[m] += 1; byfam[r["fam"]][m[0]] += 1; ex[m].append(r["id"])
    print("=====", name, sum(c.values()))
    for k, v in sorted(c.items()): print(f"  {v:3d}  {k}")
    print("  by family:", {k: dict(v) for k, v in byfam.items()})
    res[name] = {k: v for k, v in ex.items()}
both = {}
for m in res["LFM3"]:
    both[m] = sorted(set(res["LFM3"][m]) & set(res["DS"].get(m, [])))
print("same mode both models:", {k: len(v) for k, v in both.items()})
lf = {r["id"] for r in d["LFM3"] if r["ok"] is False}; ds = {r["id"] for r in d["DS"] if r["ok"] is False}
print("fail both", len(lf & ds), "LFM3 only", len(lf - ds), "DS only", len(ds - lf))
json.dump(res, open(S + "/cs_modes.json", "w"), indent=1)
