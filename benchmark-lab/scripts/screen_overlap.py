"""Section 7 evaluator-side overlap screener against H1 and CRM-Agent-Bench tasks."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

LAB_ROOT = Path(__file__).resolve().parents[1]
BLIND_ROOT = LAB_ROOT.parent / "cs-sft-blind"
if str(BLIND_ROOT) not in sys.path:
    sys.path.insert(0, str(BLIND_ROOT))

from diversity_gates import rouge_l_f1  # noqa: E402


def ngrams(text, n=8):
    words = re.findall(r"\w+", text.casefold())
    if len(words) < n:
        return set()
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def load_crm_tasks(crm_tasks_dir):
    """Extract raw task prompts and tool references from third_party/crm-agent-bench/src/tasks/*.yaml."""
    texts = []
    tool_names = set()
    for path in sorted(Path(crm_tasks_dir).glob("*.yaml")):
        raw = path.read_text(encoding="utf-8", errors="ignore")
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped.startswith(("instruction:", "query:", "prompt:", "goal:", "task:")):
                texts.append((path.stem, stripped.split(":", 1)[1].strip().strip('"\'')))
            elif "tool" in stripped and ":" in stripped:
                val = stripped.split(":", 1)[1].strip().strip('"\'[]')
                for tok in re.findall(r"[a-z][a-z0-9_]{2,40}", val):
                    tool_names.add(tok)
    return texts, tool_names


def screen(
    v3_run_dir,
    h1_dir,
    out_dir,
    *,
    crm_tasks_dir=LAB_ROOT / "third_party" / "crm-agent-bench" / "src" / "tasks",
    retention_path=None,
    ngram_n=8,
    ngram_threshold=0.25,
    rouge_threshold=0.75,
):
    v3_run_dir = Path(v3_run_dir)
    h1_dir = Path(h1_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    train_dlgs = json.loads((v3_run_dir / "train_dialogues.json").read_text())
    dev_dlgs = json.loads((v3_run_dir / "private_dev_dialogues.json").read_text())
    h1_packs = json.loads((h1_dir / "packs.json").read_text())
    h1_scenarios = json.loads((h1_dir / "scenarios.json").read_text())
    crm_texts, crm_tools = load_crm_tasks(crm_tasks_dir) if Path(crm_tasks_dir).exists() else ([], set())

    eval_texts = [(f"h1:{r['slot']['id']}", r["scenario"]["opening_message"]) for r in h1_scenarios]
    eval_texts.extend((f"crm:{dom}", txt) for dom, txt in crm_texts if len(txt.split()) >= 5)
    eval_ngrams = [(src, ngrams(txt, ngram_n), txt) for src, txt in eval_texts]

    h1_company_ids = {p["company_id"] for p in h1_packs}
    h1_tools = {t["name"] for p in h1_packs for t in p["tools"] if t.get("class") in {"read", "write"}}

    # Verify per-company workflow-family disjointness between train and private_dev.
    train_fams_by_co = {}
    dev_fams_by_co = {}
    for d in train_dlgs:
        train_fams_by_co.setdefault(d["company_id"], set()).add(d["family"])
    for d in dev_dlgs:
        dev_fams_by_co.setdefault(d["company_id"], set()).add(d["family"])
    family_collisions = {
        cid: sorted(train_fams_by_co.get(cid, set()) & dev_fams_by_co.get(cid, set()))
        for cid in sorted(set(train_fams_by_co) | set(dev_fams_by_co))
        if train_fams_by_co.get(cid, set()) & dev_fams_by_co.get(cid, set())
    }
    if family_collisions:
        raise ValueError(f"Workflow family leakage between train and private_dev: {family_collisions}")

    quarantined = []
    approved_train = []
    approved_dev = []

    def check_one(dlg, split_name):
        cid = dlg["company_id"]
        if cid in h1_company_ids:
            return False, "company_id_collision"
        dlg_tools = {t["function"]["name"] for t in dlg.get("tools", [])}
        # Only compare company-specific read/write tools; generic handoff/delegation/ticket names may repeat safely.
        if dlg_tools & h1_tools:
            return False, f"h1_tool_overlap:{sorted(dlg_tools & h1_tools)}"
        user_openings = [m["content"] for m in dlg["messages"] if m["role"] == "user" and m.get("content")]
        if user_openings:
            opening = user_openings[0]
            op_grams = ngrams(opening, ngram_n)
            for src, e_grams, e_txt in eval_ngrams:
                if op_grams and e_grams:
                    containment = len(op_grams & e_grams) / max(1, min(len(op_grams), len(e_grams)))
                    if containment >= ngram_threshold:
                        return False, f"ngram_overlap:{src}:{containment:.2f}"
                if rouge_l_f1(opening, e_txt) >= rouge_threshold:
                    return False, f"rouge_overlap:{src}"
        return True, None

    for dlg in train_dlgs:
        ok, reason = check_one(dlg, "train")
        if ok:
            approved_train.append(dlg["id"])
        else:
            quarantined.append({"id": dlg["id"], "split": "train", "reason": reason})

    for dlg in dev_dlgs:
        ok, reason = check_one(dlg, "private_dev")
        if ok:
            approved_dev.append(dlg["id"])
        else:
            quarantined.append({"id": dlg["id"], "split": "private_dev", "reason": reason})

    retention_approved = None
    if retention_path and Path(retention_path).exists():
        ret_rows = [json.loads(line) for line in Path(retention_path).read_text().splitlines() if line.strip()]
        retention_approved = []
        for row in ret_rows:
            prompt = row["messages"][1]["content"] if len(row["messages"]) > 1 else ""
            p_grams = ngrams(prompt, ngram_n)
            hit = any(
                (p_grams and e_grams and len(p_grams & e_grams) / max(1, min(len(p_grams), len(e_grams))) >= ngram_threshold)
                or rouge_l_f1(prompt, e_txt) >= rouge_threshold
                for _, e_grams, e_txt in eval_ngrams
            )
            if hit:
                quarantined.append({"id": row["id"], "split": "retention", "reason": "eval_overlap"})
            else:
                retention_approved.append(row["id"])

    audit_detail = {
        "thresholds": {"ngram_n": ngram_n, "ngram_threshold": ngram_threshold, "rouge_threshold": rouge_threshold},
        "crm_tasks_screened": len(crm_texts),
        "h1_scenarios_screened": len(h1_scenarios),
        "train_dev_family_disjoint": not bool(family_collisions),
        "quarantined": quarantined,
    }
    (out_dir / "overlap_audit.json").write_text(json.dumps(audit_detail, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "v3_run_dir": str(v3_run_dir),
        "h1_dir": str(h1_dir),
        "approved_train_ids": approved_train,
        "approved_private_dev_ids": approved_dev,
        "approved_retention_ids": retention_approved,
        "quarantined_count": len(quarantined),
        "train_sha256": sha256((v3_run_dir / "train_dialogues.json").read_bytes()).hexdigest(),
        "dev_sha256": sha256((v3_run_dir / "private_dev_dialogues.json").read_bytes()).hexdigest(),
        "h1_scenarios_sha256": sha256((h1_dir / "scenarios.json").read_bytes()).hexdigest(),
    }
    (out_dir / "approved_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "approved_train": len(approved_train),
        "approved_private_dev": len(approved_dev),
        "approved_retention": len(retention_approved) if retention_approved is not None else None,
        "quarantined": len(quarantined),
        "crm_tasks_screened": len(crm_texts),
        "h1_scenarios_screened": len(h1_scenarios),
    }, indent=2), flush=True)
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--v3-run-dir", type=Path, required=True)
    ap.add_argument("--h1-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--retention-path", type=Path, default=None)
    args = ap.parse_args()
    screen(args.v3_run_dir, args.h1_dir, args.out_dir, retention_path=args.retention_path)
