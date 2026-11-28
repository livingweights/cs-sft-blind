"""Step 7 deduplication (PLAN.md + PLAN_CRITIQUE.md).

  .venv/bin/python -m sft.dedup --selected data/selected/selected.json --out data/dedup/kept.json

Four stages in order, preserving action-changing near-neighbor distinctions:
  1. Exact duplicates by SHA-256 hash of normalized conversation text.
  2. Near duplicates via placeholder-normalized 5-word shingles + 128-perm MinHash
     (high-recall 32 bands of 4, plus exact Jaccard verification >= 0.70).
     Checked on both full conversation and customer-turns views; pairs with different
     (company_id, task_id, outcome_id, tool_sequence) are preserved so policy-changing
     near-neighbors are never erased.
  3. Reworded duplicates via embedding cosine similarity (uses sentence-transformers
     when available, else character+word TF-IDF cosine) within the same solution path.
  4. Solution-path and difficulty-ladder caps:
     - at most `max_per_path` kept per (company_id, task_id, outcome_id, tool_sequence)
     - at most `max_per_ladder` rungs per base scenario family (default 3).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from sft.common import DATA, read_json, write_json

ID_RE = re.compile(r"\b[A-Z]{2,5}-\d{3,10}\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
POSTCODE_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b")
DATE_ISO_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
DATE_TEXT_RE = re.compile(
    r"\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)(?:\s+\d{4})?\b",
    re.I,
)
AMOUNT_RE = re.compile(r"[£₹$€]\s?\d+(?:,\d{3})*(?:\.\d{1,2})?")
CARD4_RE = re.compile(r"\b(?:ending(?:\s+in)?|last\s+four(?:\s+digits)?)\s+\d{4}\b", re.I)
NUM_RE = re.compile(r"\b\d{2,}\b")
WS_RE = re.compile(r"\s+")


def normalize_placeholders(text: str) -> str:
    """Replace IDs, emails, postcodes, dates, amounts and long numbers with placeholders."""
    s = EMAIL_RE.sub(" <EMAIL> ", text)
    s = ID_RE.sub(" <ID> ", s)
    s = POSTCODE_RE.sub(" <POSTCODE> ", s)
    s = DATE_ISO_RE.sub(" <DATE> ", s)
    s = DATE_TEXT_RE.sub(" <DATE> ", s)
    s = AMOUNT_RE.sub(" <AMOUNT> ", s)
    s = CARD4_RE.sub(" ending <CARD4> ", s)
    s = NUM_RE.sub(" <NUM> ", s)
    s = re.sub(r"[^a-z0-9<> ]+", " ", s.lower())
    return WS_RE.sub(" ", s).strip()


def conversation_text(att: dict, role_filter: str | None = None) -> str:
    """Concatenate non-empty turn contents from an attempt, optionally filtered by role."""
    parts = []
    for t in att.get("turns") or []:
        if role_filter and t.get("role") != role_filter:
            continue
        content = (t.get("content") or "").strip()
        if content:
            parts.append(f"{t.get('role')}: {content}" if not role_filter else content)
    return "\n".join(parts)


def shingles(text: str, k: int = 5) -> set[str]:
    """Build word k-gram shingles from text for MinHash/Jaccard deduplication."""
    words = text.split()
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def exact_jaccard(a: set[str], b: set[str]) -> float:
    """Compute exact Jaccard similarity between two shingle sets."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _minhash_candidates(shingle_sets: list[set[str]], num_perm: int = 128, bands: int = 32) -> set[tuple[int, int]]:
    """Find candidate near-duplicate pairs using MinHash + LSH (32 bands x 4 rows for high recall)."""
    try:
        from datasketch import MinHash
    except ImportError:
        return {(i, j) for i in range(len(shingle_sets)) for j in range(i + 1, len(shingle_sets))}

    rows = num_perm // bands
    sigs = []
    for sh in shingle_sets:
        mh = MinHash(num_perm=num_perm)
        for gram in sh:
            mh.update(gram.encode("utf-8"))
        sigs.append(mh.hashvalues)

    buckets: dict[tuple[int, bytes], list[int]] = defaultdict(list)
    for idx, hv in enumerate(sigs):
        for b in range(bands):
            key = (b, hv[b * rows : (b + 1) * rows].tobytes())
            buckets[key].append(idx)

    pairs: set[tuple[int, int]] = set()
    for idxs in buckets.values():
        if len(idxs) > 1:
            for a_i in range(len(idxs)):
                for b_i in range(a_i + 1, len(idxs)):
                    i, j = idxs[a_i], idxs[b_i]
                    pairs.add((i, j) if i < j else (j, i))
    return pairs


def _tfidf_vectors(texts: list[str]) -> list[dict[str, float]]:
    """Lightweight word+char-ngram TF-IDF vectors (no heavy GPU dependency required)."""
    docs = []
    df: Counter[str] = Counter()
    for t in texts:
        words = t.split()
        feats = Counter(words)
        for i in range(len(words) - 1):
            feats[f"{words[i]}_{words[i+1]}"] += 1
        # character 4-grams capture morphological/typo rewordings
        compact = t.replace(" ", "_")
        for i in range(max(0, len(compact) - 3)):
            feats["c:" + compact[i : i + 4]] += 1
        docs.append(feats)
        for f in feats:
            df[f] += 1
    n = max(1, len(texts))
    vecs = []
    for feats in docs:
        v = {f: (1.0 + math.log(c)) * math.log((n + 1) / (df[f] + 1) + 1.0) for f, c in feats.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({f: x / norm for f, x in v.items()})
    return vecs


def _sparse_cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b[k] for k, v in a.items() if k in b)


def _dense_embeddings(texts: list[str], model_name: str | None = None) -> list[list[float]] | None:
    if not model_name:
        return None
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None
    model = SentenceTransformer(model_name)
    embs = model.encode(texts, normalize_embeddings=True)
    return [e.tolist() for e in embs]


def path_signature(att: dict, sc: dict) -> tuple[str, str, str, tuple[str, ...]]:
    """Build structural path key (company, task, outcome, ordered tool names) for path-level capping."""
    tools = tuple(d["name"] for d in att.get("tool_calls_detail") or [])
    return (sc.get("company_id", ""), sc.get("task_id", ""), sc.get("outcome_id", ""), tools)


def ladder_family(sc: dict) -> str:
    """Return the base scenario ID grouping difficulty-ladder variants."""
    return sc.get("base_scenario_id") or sc.get("scenario_id") or ""


def deduplicate(
    records: list[tuple[dict, dict]],
    *,
    jaccard_threshold: float = 0.70,
    semantic_threshold: float = 0.88,
    max_per_path: int = 4,
    max_per_ladder: int = 3,
    embedding_model: str | None = None,
) -> tuple[list[tuple[dict, dict]], dict]:
    """Run all 4 Step 7 deduplication stages on (attempt, scenario) pairs."""
    dropped: list[dict] = []
    stage_counts = {"input": len(records), "exact_dup": 0, "minhash_dup": 0, "reword_dup": 0, "path_cap": 0, "ladder_cap": 0}

    # Sort deterministically: prefer higher difficulty, then fewer calls, then shorter replies, then attempt_id
    ordered = sorted(
        records,
        key=lambda x: (
            -int(x[1].get("difficulty", 1)),
            len(x[0].get("tool_calls_detail") or []),
            sum(len(t.get("content") or "") for t in x[0].get("turns") or [] if t.get("role") == "assistant"),
            x[0]["attempt_id"],
        ),
    )

    # Stage 1: Exact hash on normalized full conversation
    stage1: list[tuple[dict, dict]] = []
    seen_hashes: dict[str, str] = {}
    for att, sc in ordered:
        norm = normalize_placeholders(conversation_text(att))
        h = hashlib.sha256(norm.encode("utf-8")).hexdigest()
        if h in seen_hashes:
            stage_counts["exact_dup"] += 1
            dropped.append({"attempt_id": att["attempt_id"], "stage": "exact_dup", "matched": seen_hashes[h]})
            continue
        seen_hashes[h] = att["attempt_id"]
        stage1.append((att, sc))

    # Stage 2: Near-duplicate MinHash + exact Jaccard verification (same solution path only)
    full_shingles = [shingles(normalize_placeholders(conversation_text(a)), 5) for a, _ in stage1]
    user_shingles = [shingles(normalize_placeholders(conversation_text(a, role_filter="user")), 5) for a, _ in stage1]
    cands = _minhash_candidates(full_shingles) | _minhash_candidates(user_shingles)
    sigs1 = [path_signature(a, s) for a, s in stage1]
    drop_idx: dict[int, tuple[str, float]] = {}
    for i, j in sorted(cands):
        if i in drop_idx or j in drop_idx:
            continue
        if sigs1[i] != sigs1[j]:
            continue  # preserve policy/action-changing near neighbors
        sim_full = exact_jaccard(full_shingles[i], full_shingles[j])
        sim_user = exact_jaccard(user_shingles[i], user_shingles[j])
        sim = max(sim_full, sim_user)
        if sim >= jaccard_threshold:
            drop_idx[j] = (stage1[i][0]["attempt_id"], round(sim, 3))

    stage2: list[tuple[dict, dict]] = []
    for idx, (att, sc) in enumerate(stage1):
        if idx in drop_idx:
            stage_counts["minhash_dup"] += 1
            dropped.append({"attempt_id": att["attempt_id"], "stage": "minhash_dup",
                            "matched": drop_idx[idx][0], "jaccard": drop_idx[idx][1]})
        else:
            stage2.append((att, sc))

    # Stage 3: Reworded duplicates within the same solution path
    norm_texts = [normalize_placeholders(conversation_text(a)) for a, _ in stage2]
    dense = _dense_embeddings(norm_texts, embedding_model)
    sparse = None if dense is not None else _tfidf_vectors(norm_texts)
    sigs2 = [path_signature(a, s) for a, s in stage2]
    by_sig: dict[tuple, list[int]] = defaultdict(list)
    for idx, sig in enumerate(sigs2):
        by_sig[sig].append(idx)

    drop_reword: dict[int, tuple[str, float]] = {}
    for idxs in by_sig.values():
        kept_in_sig: list[int] = []
        for idx in idxs:
            dup_of = None
            for prev in kept_in_sig:
                if dense is not None:
                    sim = sum(x * y for x, y in zip(dense[prev], dense[idx]))
                else:
                    assert sparse is not None
                    sim = _sparse_cosine(sparse[prev], sparse[idx])
                if sim >= semantic_threshold:
                    dup_of = (stage2[prev][0]["attempt_id"], round(sim, 3))
                    break
            if dup_of:
                drop_reword[idx] = dup_of
            else:
                kept_in_sig.append(idx)

    stage3: list[tuple[dict, dict]] = []
    for idx, (att, sc) in enumerate(stage2):
        if idx in drop_reword:
            stage_counts["reword_dup"] += 1
            dropped.append({"attempt_id": att["attempt_id"], "stage": "reword_dup",
                            "matched": drop_reword[idx][0], "cosine": drop_reword[idx][1]})
        else:
            stage3.append((att, sc))

    # Stage 4: Solution-path cap and difficulty-ladder cap
    path_counts: Counter[tuple] = Counter()
    ladder_counts: Counter[str] = Counter()
    kept: list[tuple[dict, dict]] = []
    for att, sc in stage3:
        psig = path_signature(att, sc)
        lfam = ladder_family(sc)
        if ladder_counts[lfam] >= max_per_ladder:
            stage_counts["ladder_cap"] += 1
            dropped.append({"attempt_id": att["attempt_id"], "stage": "ladder_cap", "family": lfam})
            continue
        if path_counts[psig] >= max_per_path:
            stage_counts["path_cap"] += 1
            dropped.append({"attempt_id": att["attempt_id"], "stage": "path_cap", "path": list(psig[:3])})
            continue
        path_counts[psig] += 1
        ladder_counts[lfam] += 1
        kept.append((att, sc))

    report = {
        "counts": {**stage_counts, "kept": len(kept)},
        "similarity_backend": f"sentence-transformers:{embedding_model}" if dense is not None else "tfidf-word+char4",
        "thresholds": {"jaccard": jaccard_threshold, "semantic": semantic_threshold,
                       "max_per_path": max_per_path, "max_per_ladder": max_per_ladder},
        "kept_attempt_ids": [a["attempt_id"] for a, _ in kept],
        "kept_by_difficulty": dict(Counter(str(s.get("difficulty", "?")) for _, s in kept)),
        "kept_by_company": dict(Counter(s.get("company_id", "?") for _, s in kept)),
        "dropped": dropped,
    }
    return kept, report


def _load_records(attempt_ids: list[str] | None, attempts_dir: Path) -> list[tuple[dict, dict]]:
    scenarios: dict[str, dict] = {}
    for p in (DATA / "scenarios").rglob("*.json"):
        sc = read_json(p)
        scenarios[sc["scenario_id"]] = sc
    want = set(attempt_ids) if attempt_ids is not None else None
    out = []
    for p in sorted(attempts_dir.rglob("*.json")):
        att = read_json(p)
        if not isinstance(att, dict) or "attempt_id" not in att or "scenario_id" not in att:
            continue
        if want is not None and att["attempt_id"] not in want:
            continue
        if want is None and not att.get("accepted"):
            continue
        sc = scenarios.get(att["scenario_id"])
        if sc:
            out.append((att, sc))
    return out


def main() -> None:
    """CLI entrypoint for near-duplicate and path-cap deduplication over selected attempts."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--selected", type=Path, default=None, help="selected.json from sft.select")
    ap.add_argument("--attempts", type=Path, default=DATA / "attempts")
    ap.add_argument("--jaccard", type=float, default=0.70)
    ap.add_argument("--semantic", type=float, default=0.88)
    ap.add_argument("--max-per-path", type=int, default=4)
    ap.add_argument("--max-per-ladder", type=int, default=3)
    ap.add_argument("--embedding-model", default=None)
    ap.add_argument("--out", type=Path, default=DATA / "dedup" / "kept.json")
    a = ap.parse_args()
    ids = read_json(a.selected)["kept_attempt_ids"] if a.selected and a.selected.exists() else None
    recs = _load_records(ids, a.attempts)
    _, report = deduplicate(recs, jaccard_threshold=a.jaccard, semantic_threshold=a.semantic,
                            max_per_path=a.max_per_path, max_per_ladder=a.max_per_ladder,
                            embedding_model=a.embedding_model)
    write_json(a.out, report)
    print(json.dumps({k: v for k, v in report.items() if k != "dropped"}, indent=2))


if __name__ == "__main__":
    main()
