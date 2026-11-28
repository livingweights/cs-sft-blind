"""Render accepted attempts into LFM3 training rows and run the step 0 checks on every row.

  .venv/bin/python scripts/render_attempts.py [--all] [--out data/rows/rows.jsonl]

Each recorded teacher decision becomes one row: the exact harness request the
student will see, and the target (reasoning, then a reply or tool calls).
Prints counts and any failed checks.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "step0"))
from render import MODEL, REVISION, render  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

MAX_SEQ = 16384


def main() -> int:
    """Render accepted/kept attempt files into Step-0-verified LFM3 JSONL rows."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--attempts", type=Path, default=REPO / "data/attempts")
    ap.add_argument("--kept", type=Path, default=None, help="JSON with kept_attempt_ids (from select/dedup/leak_check/step9)")
    ap.add_argument("--out", type=Path, default=REPO / "data/rows/rows.jsonl")
    ap.add_argument("--all", action="store_true", help="render rejected attempts too (for inspection)")
    a = ap.parse_args()
    want_ids = set(json.loads(a.kept.read_text())["kept_attempt_ids"]) if a.kept else None
    scenarios = {}
    for sp in (REPO / "data/scenarios").rglob("*.json"):
        sc = json.loads(sp.read_text())
        scenarios[sc["scenario_id"]] = sc
    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    rows, dropped_long, n_attempts = [], 0, 0
    for path in sorted(a.attempts.rglob("*.json")):
        att = json.loads(path.read_text())
        if want_ids is not None:
            if att["attempt_id"] not in want_ids:
                continue
        elif not (att["accepted"] or a.all):
            continue
        sc = scenarios.get(att["scenario_id"], {})
        n_attempts += 1
        for i, call in enumerate(att["calls"]):
            row = render(tok, {**call, "row_id": f"{att['attempt_id']}-{i:02d}", "seed_id": att["scenario_id"],
                               "source": "synthetic-generated"})
            row.update({
                "attempt_id": att["attempt_id"],
                "teacher": att["teacher"],
                "accepted": att["accepted"],
                "company_id": sc.get("company_id"),
                "task_id": sc.get("task_id"),
                "outcome_id": sc.get("outcome_id"),
                "difficulty": sc.get("difficulty", 1),
            })
            if len(row["prompt_ids"]) + len(row["completion_ids"]) > MAX_SEQ:
                dropped_long += 1
                continue
            rows.append(row)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    failed = [(r["row_id"], [k for k, v in r["checks"].items() if not v]) for r in rows if not all(r["checks"].values())]
    if rows:
        p = [len(r["prompt_ids"]) for r in rows]
        c = [len(r["completion_ids"]) for r in rows]
        print(f"attempts={n_attempts} rows={len(rows)} router={sum(r['kind'] == 'router' for r in rows)} "
              f"node={sum(r['kind'] == 'node' for r in rows)} prompt_tokens median={statistics.median(p):.0f} max={max(p)} "
              f"completion_tokens median={statistics.median(c):.0f} max={max(c)} dropped_over_{MAX_SEQ}={dropped_long}")
    print(f"render checks failed: {len(failed)}" + (f" {failed[:5]}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
