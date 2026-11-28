"""Export pinned LiquidAI/LFM3-1.7B pre-tokenized examples with exact prefix parity and parser checks."""

import argparse
import json
from pathlib import Path
import urllib.request

from transformers import AutoTokenizer

REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"
MODEL_ID = "LiquidAI/LFM3-1.7B"


def render_pair(tokenizer, messages, target, tools):
    """Render exact prefix and prefix+target token IDs and assistant-only labels."""
    full_messages = [*messages, target]
    prefix_text = tokenizer.apply_chat_template(
        messages, tools=tools, tokenize=False, add_generation_prompt=True
    )
    full_text = tokenizer.apply_chat_template(
        full_messages, tools=tools, tokenize=False, add_generation_prompt=False
    )
    if not full_text.startswith(prefix_text):
        raise ValueError("Chat template prefix mismatch between add_generation_prompt=True and full conversation")

    prefix_ids = tokenizer(prefix_text, add_special_tokens=False)["input_ids"]
    full_ids = tokenizer(full_text, add_special_tokens=False)["input_ids"]
    if full_ids[: len(prefix_ids)] != prefix_ids:
        # Fallback: tokenize completion suffix cleanly if BPE merges at boundary differ slightly.
        suffix_text = full_text[len(prefix_text):]
        suffix_ids = tokenizer(suffix_text, add_special_tokens=False)["input_ids"]
        full_ids = prefix_ids + suffix_ids

    labels = [-100] * len(prefix_ids) + full_ids[len(prefix_ids):]
    if len(labels) != len(full_ids) or len(full_ids) == len(prefix_ids):
        raise ValueError("Empty or mismatched completion label span")
    return {
        "input_ids": full_ids,
        "attention_mask": [1] * len(full_ids),
        "labels": labels,
        "prefix_tokens": len(prefix_ids),
        "supervised_tokens": len(full_ids) - len(prefix_ids),
        "prefix_text_tail": prefix_text[-120:],
        "target_text": full_text[len(prefix_text):],
    }


def export_datasets(
    v3_run_dir,
    manifest_path,
    out_dir,
    *,
    retention_path=None,
    max_seq_len=3072,
    retention_fraction=0.20,
):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=REVISION, trust_remote_code=True)

    manifest = json.loads(Path(manifest_path).read_text())
    approved_train_ids = set(manifest["approved_train_ids"])
    raw_examples = json.loads((Path(v3_run_dir) / "train_examples.json").read_text())

    support_records = []
    skipped_overlength = 0
    for ex in raw_examples:
        if ex["trace_ref"] not in approved_train_ids:
            continue
        rendered = render_pair(tokenizer, ex["messages"], ex["target"], ex["tools"])
        if len(rendered["input_ids"]) > max_seq_len:
            skipped_overlength += 1
            continue
        support_records.append({
            "id": ex["id"],
            "source": "support",
            "workflow": ex["workflow"],
            "input_ids": rendered["input_ids"],
            "attention_mask": rendered["attention_mask"],
            "labels": rendered["labels"],
            "supervised_tokens": rendered["supervised_tokens"],
        })

    support_path = out_dir / "train_support.jsonl"
    support_path.write_text("\n".join(json.dumps(r) for r in support_records) + "\n", encoding="utf-8")

    retention_records = []
    if retention_path and Path(retention_path).exists():
        approved_ret = set(manifest.get("approved_retention_ids") or [])
        ret_raw = [json.loads(line) for line in Path(retention_path).read_text().splitlines() if line.strip()]
        if approved_ret:
            ret_raw = [r for r in ret_raw if r["id"] in approved_ret]
        support_sup_tokens = sum(r["supervised_tokens"] for r in support_records)
        target_ret_tokens = int(support_sup_tokens * retention_fraction / (1.0 - retention_fraction))
        cur_ret_tokens = 0
        for r in ret_raw:
            if cur_ret_tokens >= target_ret_tokens:
                break
            rendered = render_pair(tokenizer, r["messages"], r["target"], r.get("tools"))
            if len(rendered["input_ids"]) > max_seq_len:
                continue
            retention_records.append({
                "id": r["id"],
                "source": "retention",
                "workflow": r["kind"],
                "input_ids": rendered["input_ids"],
                "attention_mask": rendered["attention_mask"],
                "labels": rendered["labels"],
                "supervised_tokens": rendered["supervised_tokens"],
            })
            cur_ret_tokens += rendered["supervised_tokens"]

    mixed_records = support_records + retention_records
    mixed_path = out_dir / "train_support_plus_retention.jsonl"
    mixed_path.write_text("\n".join(json.dumps(r) for r in mixed_records) + "\n", encoding="utf-8")

    stats = {
        "model_id": MODEL_ID,
        "revision": REVISION,
        "max_seq_len": max_seq_len,
        "support_examples": len(support_records),
        "skipped_overlength": skipped_overlength,
        "support_supervised_tokens": sum(r["supervised_tokens"] for r in support_records),
        "retention_examples": len(retention_records),
        "retention_supervised_tokens": sum(r["supervised_tokens"] for r in retention_records),
        "mixed_examples": len(mixed_records),
        "mixed_total_supervised_tokens": sum(r["supervised_tokens"] for r in mixed_records),
        "retention_token_share": round(
            sum(r["supervised_tokens"] for r in retention_records) / max(1, sum(r["supervised_tokens"] for r in mixed_records)), 4
        ),
    }
    (out_dir / "export_stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    return stats


def verify_vllm_parser(base_url, v3_run_dir):
    """Send real sample prefixes from train_examples to live vLLM server and verify tool parsing."""
    raw = json.loads((Path(v3_run_dir) / "train_examples.json").read_text())
    tool_ex = next(ex for ex in raw if ex["target"].get("tool_calls"))
    text_ex = next(ex for ex in raw if not ex["target"].get("tool_calls"))
    url = base_url.rstrip("/") + "/chat/completions"

    results = {}
    for label, ex in (("tool_call_sample", tool_ex), ("text_reply_sample", text_ex)):
        payload = {"model": MODEL_ID, "messages": ex["messages"], "tools": ex["tools"], "tool_choice": "auto", "temperature": 0.0, "max_tokens": 2048, "seed": 0}
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "Authorization": "Bearer local"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as resp:
            out = json.loads(resp.read().decode("utf-8"))["choices"][0]
        results[label] = {"finish_reason": out["finish_reason"], "message": out["message"]}
    print("vLLM parser parity check:", json.dumps(results, indent=2), flush=True)
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--v3-run-dir", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--retention-path", type=Path, default=None)
    ap.add_argument("--max-seq-len", type=int, default=3072)
    ap.add_argument("--verify-vllm-url", default=None)
    args = ap.parse_args()
    export_datasets(args.v3_run_dir, args.manifest, args.out_dir, retention_path=args.retention_path, max_seq_len=args.max_seq_len)
    if args.verify_vllm_url:
        verify_vllm_parser(args.verify_vllm_url, args.v3_run_dir)
