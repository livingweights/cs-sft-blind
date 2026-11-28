"""Evaluator-side sealed private holdout H1 builder (strictly isolated from train/dev artifacts)."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

LAB_ROOT = Path(__file__).resolve().parents[1]
BLIND_ROOT = LAB_ROOT.parent / "cs-sft-blind"
if str(BLIND_ROOT) not in sys.path:
    sys.path.insert(0, str(BLIND_ROOT))

from sft_v3.engine import generate_scenario, reference_replay_v3  # noqa: E402
from sft_v3.providers import CATALOG, ModelRouter  # noqa: E402
from sft_v3.world import author_company_pack, build_coverage_slots, check_v3_policy_traceability  # noqa: E402

DEFAULT_HOLDOUT = LAB_ROOT / "runs" / "cs-sft-evaluation" / "industry-bootstrap-001" / "holdout-industries.json"
DEFAULT_OUT = LAB_ROOT / "runs" / "cs-sft-evaluation" / "h1-holdout-v1"
H1_AUTHOR_MODEL = "anthropic/claude-opus-5.5"
H1_CHECKER_MODEL = "openai/gpt-6.2-sol"
H1_CUSTOMER_MODEL = "openai/gpt-6.2-sol"


def build_h1(
    out_dir=DEFAULT_OUT,
    holdout_path=DEFAULT_HOLDOUT,
    *,
    target_per_company=55,
    workers=8,
    seed=77112026,
):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    router = ModelRouter(
        out_dir,
        max_openrouter_usd=25.0,
        max_jarvis_inr=0.0,
        allowed_families={"anthropic", "openai"},
    )
    industries = json.loads(Path(holdout_path).read_text())["holdout_industries"]

    packs_path = out_dir / "packs.json"
    if packs_path.exists():
        packs = json.loads(packs_path.read_text())
    else:
        packs = []
        for idx, ind in enumerate(industries):
            author = H1_AUTHOR_MODEL
            reviewer = H1_CHECKER_MODEL
            pack, verdict = author_company_pack(router, ind, author_model=author, reviewer_model=reviewer, seed=seed + idx * 100)
            packs.append({**pack, "_author": author, "_reviewer": reviewer, "_review": verdict})
            print(f"[h1 pack] {pack['company_id']} ({len(pack['tools'])} tools, {len(pack['workflows'])} workflows)", flush=True)
        packs_path.write_text(json.dumps(packs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    scenarios_path = out_dir / "scenarios.json"
    if scenarios_path.exists():
        records = json.loads(scenarios_path.read_text())
    else:
        records = []
        for p in packs:
            # All workflows belong to H1 evaluation; balance slots across workflows and branches.
            splits = {
                "company_id": p["company_id"],
                "train_families": [],
                "dev_families": sorted({wf["family"] for wf in p["workflows"]}),
                "workflow_split": {wf["id"]: "h1" for wf in p["workflows"]},
            }
            c_slots = build_coverage_slots(
                p,
                splits,
                seed=seed,
                max_per_company=target_per_company,
                teachers=(H1_AUTHOR_MODEL,),
            )
            gaps = check_v3_policy_traceability(p, c_slots)
            if gaps:
                raise ValueError(f"H1 traceability gaps in {p['company_id']}: {gaps}")
            for s in c_slots:
                err = reference_replay_v3(p, s)
                if err is not None:
                    raise ValueError(f"H1 reference replay failed {s['id']}: {err}")

            def _gen(slot):
                scen = generate_scenario(router, p, slot, writer_model=H1_AUTHOR_MODEL, checker_model=H1_CHECKER_MODEL)
                return {"slot": slot, "scenario": scen}

            with ThreadPoolExecutor(max_workers=workers) as pool:
                rows = list(pool.map(_gen, c_slots))
            records.extend(rows)
            print(f"[h1 scenarios] {p['company_id']}: {len(rows)} scenarios ready", flush=True)
        scenarios_path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    manifest = {
        "author_model": H1_AUTHOR_MODEL,
        "checker_model": H1_CHECKER_MODEL,
        "customer_sim_model": H1_CUSTOMER_MODEL,
        "companies": [p["company_id"] for p in packs],
        "workflow_families": sum(len({wf["family"] for wf in p["workflows"]}) for p in packs),
        "total_scenarios": len(records),
        "by_company": dict(Counter(r["slot"]["company_id"] for r in records)),
        "by_mode": dict(Counter(r["slot"]["mode"] for r in records)),
        "by_branch": dict(Counter(r["slot"]["branch"] for r in records)),
        "packs_sha256": sha256(packs_path.read_bytes()).hexdigest(),
        "scenarios_sha256": sha256(scenarios_path.read_bytes()).hexdigest(),
        "spend": router.spend_totals(),
    }
    (out_dir / "h1_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--holdout", type=Path, default=DEFAULT_HOLDOUT)
    ap.add_argument("--target-per-company", type=int, default=55)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    build_h1(args.out_dir, args.holdout, target_per_company=args.target_per_company, workers=args.workers)
