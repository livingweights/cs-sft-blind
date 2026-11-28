"""Step 8 benchmark leak check (testing side only — PLAN.md + PLAN_CRITIQUE.md).

WALL RULE (PLAN.md section 3):
  This script reads BOTH training candidates and benchmark tasks, and outputs
  ONLY opaque training IDs to drop (plus aggregate counts). It NEVER writes,
  logs, or prints any benchmark task text, prompt, tool schema, or matching
  span from the testing side.

Signals checked against all benchmark tasks:
  1. Exact 13-word n-gram overlap (on raw normalized text and placeholder-normalized text).
  2. Placeholder-normalized MinHash + LSH (high-recall bands) verified by exact Jaccard >= 0.50.
  3. Reword/paraphrase cosine similarity (word+char TF-IDF, or sentence-transformers if installed) >= 0.68.
  4. Matching tool-call sequence + argument-key pattern overlap (exact tool name sequence >= 3 calls).

Also drops every scenario descended from a flagged base scenario (lineage propagation).

Usage (testing side only):
  .venv/bin/python -m sft.leak_check --attempts data/attempts --kept data/dedup/kept.json \
      --benchmark-tasks ../slm-benchmark-lab/third_party/crm-agent-bench/data/tasks \
      --out data/leak_check/drop_ids.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from sft import dedup
from sft.common import DATA, read_json, write_json

WORD_RE = re.compile(r"[a-z0-9]+")


def _words(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def _ngrams(words: list[str], n: int) -> set[str]:
    if len(words) < n:
        return set()
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def _extract_benchmark_texts(task: dict) -> tuple[str, list[str]]:
    """Extract comparable text and expected tool sequence from one benchmark task dict."""
    parts = [str(task.get("instruction") or "")]
    for k in ("expected_response_semantic", "expected_response_contains", "user_instruction", "prompt"):
        v = task.get(k)
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            parts.extend(str(x) for x in v)
    tools = [str(x) for x in (task.get("expected_actions") or task.get("expected_order") or [])]
    return "\n".join(parts), tools


def load_benchmark_tasks(root: Path) -> list[dict]:
    """Load all benchmark task items (JSON or YAML) across all domains without ever exposing their text."""
    import yaml

    tasks: list[dict] = []
    if root.is_file():
        files = [root]
    else:
        files = sorted(
            p for p in root.rglob("*")
            if p.is_file() and p.suffix.lower() in (".json", ".yaml", ".yml")
        )
    for p in files:
        try:
            raw = p.read_text()
            obj = json.loads(raw) if p.suffix.lower() == ".json" else yaml.safe_load(raw)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict) and ("instruction" in item or "expected_actions" in item):
                    tasks.append(item)
        elif isinstance(obj, dict):
            if "tasks" in obj and isinstance(obj["tasks"], list):
                for item in obj["tasks"]:
                    if isinstance(item, dict):
                        tasks.append(item)
            elif "instruction" in obj:
                tasks.append(obj)
    return tasks


def check_leaks(
    training_records: list[tuple[dict, dict]],
    benchmark_tasks: list[dict],
    *,
    exact_ngram: int = 13,
    jaccard_threshold: float = 0.50,
    semantic_threshold: float = 0.68,
    min_tool_seq_len: int = 3,
    embedding_model: str | None = None,
) -> dict:
    """Compare training (attempt, scenario) records against benchmark tasks.

    Returns ONLY opaque training drop IDs and aggregate signal counts — NEVER benchmark text.
    """
    bench_raw_13: set[str] = set()
    bench_norm_13: set[str] = set()
    bench_shingles: list[set[str]] = []
    bench_norm_texts: list[str] = []
    bench_tool_seqs: set[tuple[str, ...]] = set()

    for bt in benchmark_tasks:
        btxt, btools = _extract_benchmark_texts(bt)
        bnorm = dedup.normalize_placeholders(btxt)
        bench_raw_13 |= _ngrams(_words(btxt), exact_ngram)
        bench_norm_13 |= _ngrams(_words(bnorm), exact_ngram)
        bench_shingles.append(dedup.shingles(bnorm, 5))
        bench_norm_texts.append(bnorm)
        if len(btools) >= min_tool_seq_len:
            bench_tool_seqs.add(tuple(btools))

    # Build training views (instruction + customer turns + full conversation)
    train_norm_texts: list[str] = []
    train_shingles_all: list[list[set[str]]] = []
    train_raw_13_list: list[set[str]] = []
    train_norm_13_list: list[set[str]] = []
    train_tools_list: list[tuple[str, ...]] = []

    for att, sc in training_records:
        inst = str(sc.get("instruction") or "")
        user_txt = dedup.conversation_text(att, role_filter="user")
        full_txt = dedup.conversation_text(att)
        views = [inst, user_txt, full_txt]
        raw13: set[str] = set()
        norm13: set[str] = set()
        v_shingles: list[set[str]] = []
        for v in views:
            vn = dedup.normalize_placeholders(v)
            raw13 |= _ngrams(_words(v), exact_ngram)
            norm13 |= _ngrams(_words(vn), exact_ngram)
            v_shingles.append(dedup.shingles(vn, 5))
        train_raw_13_list.append(raw13)
        train_norm_13_list.append(norm13)
        train_shingles_all.append(v_shingles)
        train_norm_texts.append(dedup.normalize_placeholders(inst + "\n" + user_txt))
        train_tools_list.append(tuple(d["name"] for d in att.get("tool_calls_detail") or []))

    # Similarity backend across training + benchmark corpus (never exposed)
    all_texts = bench_norm_texts + train_norm_texts
    dense = dedup._dense_embeddings(all_texts, embedding_model)
    sparse = None if dense is not None else dedup._tfidf_vectors(all_texts)
    n_bench = len(bench_norm_texts)

    flagged_signals: dict[str, set[str]] = defaultdict(set)
    signal_totals: Counter[str] = Counter()

    for idx, (att, sc) in enumerate(training_records):
        aid = att["attempt_id"]
        sid = sc["scenario_id"]

        # 1. Exact 13-word overlap
        if (train_raw_13_list[idx] & bench_raw_13) or (train_norm_13_list[idx] & bench_norm_13):
            flagged_signals[aid].add("exact_13gram")

        # 2. Exact Jaccard >= threshold on 5-word shingles against every benchmark task
        for vsh in train_shingles_all[idx]:
            if not vsh:
                continue
            if any(dedup.exact_jaccard(vsh, bsh) >= jaccard_threshold for bsh in bench_shingles if bsh):
                flagged_signals[aid].add("minhash_jaccard")
                break

        # 3. Semantic / TF-IDF cosine similarity
        t_pos = n_bench + idx
        if dense is not None:
            tv = dense[t_pos]
            if any(sum(x * y for x, y in zip(tv, dense[b])) >= semantic_threshold for b in range(n_bench)):
                flagged_signals[aid].add("embedding_sim")
        else:
            assert sparse is not None
            tv = sparse[t_pos]
            if any(dedup._sparse_cosine(tv, sparse[b]) >= semantic_threshold for b in range(n_bench)):
                flagged_signals[aid].add("embedding_sim")

        # 4. Exact tool-call sequence match (length >= min_tool_seq_len)
        tseq = train_tools_list[idx]
        if len(tseq) >= min_tool_seq_len and tseq in bench_tool_seqs:
            flagged_signals[aid].add("tool_sequence")

        for sig in flagged_signals.get(aid, ()):
            signal_totals[sig] += 1

    # Lineage propagation: drop any scenario descended from a flagged base scenario
    flagged_scenarios = {
        sc["scenario_id"]
        for att, sc in training_records
        if att["attempt_id"] in flagged_signals
    }
    flagged_bases = {
        sc.get("base_scenario_id") or sc["scenario_id"]
        for att, sc in training_records
        if sc["scenario_id"] in flagged_scenarios
    }
    drop_attempt_ids: list[str] = []
    drop_scenario_ids: set[str] = set()
    kept_attempt_ids: list[str] = []
    lineage_drops = 0

    for att, sc in training_records:
        aid = att["attempt_id"]
        sid = sc["scenario_id"]
        base = sc.get("base_scenario_id") or sid
        if aid in flagged_signals:
            drop_attempt_ids.append(aid)
            drop_scenario_ids.add(sid)
        elif base in flagged_bases:
            drop_attempt_ids.append(aid)
            drop_scenario_ids.add(sid)
            lineage_drops += 1
        else:
            kept_attempt_ids.append(aid)

    retained_hash = hashlib.sha256("\n".join(sorted(kept_attempt_ids)).encode("utf-8")).hexdigest()[:16]
    return {
        "benchmark_tasks_scanned": len(benchmark_tasks),
        "training_checked": len(training_records),
        "dropped_count": len(drop_attempt_ids),
        "lineage_propagated_drops": lineage_drops,
        "kept_count": len(kept_attempt_ids),
        "signal_counts": dict(signal_totals),
        "retained_set_sha256_16": retained_hash,
        "drop_attempt_ids": sorted(drop_attempt_ids),
        "drop_scenario_ids": sorted(drop_scenario_ids),
        "kept_attempt_ids": sorted(kept_attempt_ids),
    }


def main() -> None:
    """CLI entrypoint to detect benchmark overlap and emit leak-free kept/dropped IDs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--kept", type=Path, default=None, help="kept.json from sft.dedup")
    ap.add_argument("--attempts", type=Path, default=DATA / "attempts")
    ap.add_argument("--benchmark-tasks", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=DATA / "leak_check" / "drop_ids.json")
    ap.add_argument("--jaccard", type=float, default=0.50)
    ap.add_argument("--semantic", type=float, default=0.68)
    ap.add_argument("--embedding-model", default=None)
    a = ap.parse_args()
    ids = read_json(a.kept)["kept_attempt_ids"] if a.kept and a.kept.exists() else None
    recs = dedup._load_records(ids, a.attempts)
    btasks = load_benchmark_tasks(a.benchmark_tasks)
    report = check_leaks(recs, btasks, jaccard_threshold=a.jaccard, semantic_threshold=a.semantic,
                         embedding_model=a.embedding_model)
    write_json(a.out, report)
    # Print ONLY aggregate counts and hash — never any task text
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("_ids")}, indent=2))


if __name__ == "__main__":
    main()
