"""Step 11: Supervised Fine-Tuning for LiquidAI/LFM3-1.7B (PLAN.md + PLAN_CRITIQUE.md).

Trains directly on pre-rendered, Step-0-verified rows from `scripts/render_attempts.py`,
so prompt tokenization, `<think>` boundaries, `qwen3_coder` tool-call syntax, BOS,
terminator `<|im_end|>`, and agent-only loss masking are guaranteed identical to
the vLLM 0.34.0 serving path.

Key invariants:
  - Loss ONLY on `completion_ids` (agent reasoning + tool calls / reply + `<|im_end|>`).
    Every prompt token receives label `-100`.
  - No truncation: rows with `len(prompt_ids) + len(completion_ids) > max_seq_len`
    are dropped and counted (default `max_seq_len = 16384`).
  - Supports both training orders from PLAN.md Step 11:
      * `--order shuffled`    (comparison / reference arm per PLAN_CRITIQUE.md)
      * `--order curriculum`  (difficulty 1 -> 5, shuffled within each level, per epoch)
  - Supports LoRA (`--mode lora`) and full fine-tuning (`--mode full`).
  - Runs on the JarvisLabs GPU host (requires PyTorch + transformers + peft for LoRA).

Usage on GPU host:
  python -m sft.train --rows data/rows/rows.jsonl --out runs/sft_shuffled \
      --mode lora --order shuffled --epochs 2 --lr 2e-5
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

MODEL = "LiquidAI/LFM3-1.7B"
REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"


def load_rows(path: Path, max_seq_len: int, max_router_completion: int | None = 2047) -> tuple[list[dict], int]:
    """Load pre-rendered JSONL rows, filtering by max sequence length and router completion cap."""
    rows: list[dict] = []
    dropped = 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not all((r.get("checks") or {}).values()):
            dropped += 1
            continue
        c_len = len(r["completion_ids"])
        if max_router_completion is not None and r.get("kind") == "router" and c_len > max_router_completion:
            dropped += 1
            continue
        total_len = len(r["prompt_ids"]) + c_len
        if total_len > max_seq_len:
            dropped += 1
            continue
        rows.append(r)
    return rows, dropped


def order_epoch_rows(rows: list[dict], order: str, seed: int, epoch: int) -> list[dict]:
    """Deterministic ordering per epoch: 'shuffled' or 'curriculum' (levels 1->5, shuffled within level)."""
    rng = random.Random(seed + epoch * 1009)
    if order == "shuffled":
        out = list(rows)
        rng.shuffle(out)
        return out
    if order == "curriculum":
        buckets: dict[int, list[dict]] = {}
        for r in rows:
            lvl = int(r.get("difficulty", 1))
            buckets.setdefault(lvl, []).append(r)
        out: list[dict] = []
        for lvl in sorted(buckets):
            b = list(buckets[lvl])
            rng.shuffle(b)
            out.extend(b)
        return out
    raise ValueError(f"unknown order {order!r}")


def build_example(row: dict) -> dict:
    """Construct input_ids and labels (-100 masked on prompt tokens) from a rendered row."""
    p_ids = row["prompt_ids"]
    c_ids = row["completion_ids"]
    input_ids = p_ids + c_ids
    labels = [-100] * len(p_ids) + list(c_ids)
    attention_mask = [1] * len(input_ids)
    assert len(input_ids) == len(labels) == len(attention_mask)
    assert sum(1 for x in labels if x != -100) == len(c_ids)
    return {"input_ids": input_ids, "labels": labels, "attention_mask": attention_mask}


def compute_completion_loss(model, input_ids, attention_mask, labels, n_completion: int):
    """Compute exact agent-only causal LM cross-entropy without materializing prompt logits.

    Standard CausalLM shifts logits[:-1] against labels[1:]. Since every prompt position has
    label == -100, keeping only the last (n_completion + 1) logits computes the exact same
    loss and gradients while cutting peak LM-head VRAM by 20-50x on long prompts.
    """
    import torch.nn.functional as F

    keep = n_completion + 1
    try:
        out = model(input_ids=input_ids, attention_mask=attention_mask, logits_to_keep=keep)
        logits = out.logits
        if logits.shape[1] == keep:
            shift_logits = logits[:, :-1, :].contiguous()
            shift_labels = labels[:, -n_completion:].contiguous()
            return F.cross_entropy(shift_logits.view(-1, shift_logits.size(-1)).float(), shift_labels.view(-1), ignore_index=-100)
    except TypeError:
        pass
    out = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
    return out.loss


def train(args: argparse.Namespace) -> dict:
    """Run LoRA SFT with completion-only cross-entropy loss and save adapter plus train summary."""
    import gc
    import time
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

    rows, dropped = load_rows(args.rows, args.max_seq_len, max_router_completion=args.max_router_completion)
    if not rows:
        raise SystemExit(f"no usable rows in {args.rows} (dropped={dropped})")
    if args.limit_rows:
        rows = rows[: args.limit_rows]

    tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, trust_remote_code=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL,
        revision=REVISION,
        dtype=torch.bfloat16,
        trust_remote_code=True,
    ).to(device)
    model.config.use_cache = False
    if args.grad_checkpointing and hasattr(model, "gradient_checkpointing_enable"):
        try:
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        except TypeError:
            model.gradient_checkpointing_enable()
        if args.mode == "lora" and hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()

    if args.mode == "lora":
        from peft import LoraConfig, PeftModel, get_peft_model

        if args.resume_adapter:
            model = PeftModel.from_pretrained(model, str(args.resume_adapter), is_trainable=True)
            print(f"resumed LoRA adapter from {args.resume_adapter}", flush=True)
        else:
            target_modules = [m.strip() for m in args.lora_targets.split(",") if m.strip()]
            if target_modules == ["all-linear"]:
                discovered = sorted({
                    name.split(".")[-1]
                    for name, mod in model.named_modules()
                    if isinstance(mod, torch.nn.Linear) and "lm_head" not in name
                })
                target_modules = discovered or "all-linear"
                print(f"discovered LoRA target modules: {target_modules}", flush=True)
            cfg = LoraConfig(
                r=args.lora_r,
                lora_alpha=args.lora_alpha,
                lora_dropout=args.lora_dropout,
                bias="none",
                task_type="CAUSAL_LM",
                target_modules=target_modules,
            )
            model = get_peft_model(model, cfg)
        model.print_trainable_parameters()

    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=args.lr,
        weight_decay=args.weight_decay,
    )
    steps_per_epoch = math.ceil(len(rows) / args.grad_accum)
    total_steps = steps_per_epoch * args.epochs
    warmup_steps = max(1, int(total_steps * args.warmup_ratio))
    scheduler = get_cosine_schedule_with_warmup(optimizer, warmup_steps, total_steps)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics: list[dict] = []
    global_step = args.start_epoch * steps_per_epoch
    for _ in range(global_step):
        scheduler.step()
    t_start = time.time()

    model.train()
    for epoch in range(args.start_epoch, args.epochs):
        ep_rows = order_epoch_rows(rows, args.order, args.seed, epoch)
        ep_loss = 0.0
        ep_tokens = 0
        optimizer.zero_grad(set_to_none=True)
        accum_loss = 0.0
        accum_count = 0
        saved_half = False
        half_idx = len(ep_rows) // 2

        for idx, row in enumerate(ep_rows, 1):
            ex = build_example(row)
            n_sup = len(row["completion_ids"])
            input_ids = torch.tensor([ex["input_ids"]], dtype=torch.long, device=device)
            labels = torch.tensor([ex["labels"]], dtype=torch.long, device=device)
            attention_mask = torch.tensor([ex["attention_mask"]], dtype=torch.long, device=device)

            with torch.amp.autocast("cuda", dtype=torch.bfloat16, enabled=(device.type == "cuda")):
                raw_loss_t = compute_completion_loss(model, input_ids, attention_mask, labels, n_sup)
            loss = raw_loss_t / args.grad_accum
            loss.backward()

            raw_loss = float(raw_loss_t.detach().cpu())
            del raw_loss_t, loss, input_ids, labels, attention_mask
            ep_loss += raw_loss * n_sup
            ep_tokens += n_sup
            accum_loss += raw_loss
            accum_count += 1

            if idx % args.grad_accum == 0 or idx == len(ep_rows):
                torch.nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
                global_step += 1
                if global_step == 1 or global_step % args.log_every == 0 or idx == len(ep_rows):
                    peak_gb = round(torch.cuda.max_memory_allocated() / 1e9, 2) if device.type == "cuda" else 0.0
                    rec = {
                        "epoch": epoch + 1,
                        "step": global_step,
                        "loss": round(accum_loss / max(1, accum_count), 4),
                        "lr": scheduler.get_last_lr()[0],
                        "elapsed_s": round(time.time() - t_start, 1),
                        "peak_vram_gb": peak_gb,
                    }
                    metrics.append(rec)
                    print(json.dumps(rec), flush=True)
                accum_loss, accum_count = 0.0, 0
                if args.save_half_epoch and not saved_half and idx >= half_idx and idx < len(ep_rows):
                    half_dir = out_dir / f"epoch_{epoch}.5"
                    half_dir.mkdir(parents=True, exist_ok=True)
                    model.save_pretrained(half_dir)
                    tok.save_pretrained(half_dir)
                    print(
                        f"epoch {epoch}.5 step={global_step} rows={idx}/{len(ep_rows)} "
                        f"mean_token_loss={ep_loss / max(1, ep_tokens):.4f} saved={half_dir}",
                        flush=True,
                    )
                    saved_half = True

        ckpt_dir = out_dir / f"epoch_{epoch + 1}"
        ckpt_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(ckpt_dir)
        tok.save_pretrained(ckpt_dir)
        print(f"epoch {epoch + 1} mean_token_loss={ep_loss / max(1, ep_tokens):.4f} saved={ckpt_dir}", flush=True)

    merged_dir = None
    if args.merge_out and args.mode == "lora":
        del optimizer, scheduler
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        merged_dir = Path(args.merge_out)
        merged_dir.mkdir(parents=True, exist_ok=True)
        merged = model.merge_and_unload()
        merged.save_pretrained(merged_dir, safe_serialization=True)
        tok.save_pretrained(merged_dir)
        print(f"merged bf16 checkpoint saved={merged_dir}", flush=True)

    summary = {
        "model": MODEL,
        "revision": REVISION,
        "mode": args.mode,
        "order": args.order,
        "rows_used": len(rows),
        "rows_dropped": dropped,
        "supervised_tokens_per_epoch": sum(len(r["completion_ids"]) for r in rows),
        "epochs": args.epochs,
        "global_steps": global_step,
        "lr": args.lr,
        "grad_accum": args.grad_accum,
        "max_seq_len": args.max_seq_len,
        "final_loss": metrics[-1]["loss"] if metrics else None,
        "metrics": metrics,
    }
    (out_dir / "train_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    """CLI entrypoint for LoRA SFT training."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--mode", choices=("lora", "full"), default="lora")
    ap.add_argument("--order", choices=("shuffled", "curriculum"), default="shuffled")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--warmup-ratio", type=float, default=0.05)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-grad-norm", type=float, default=1.0)
    ap.add_argument("--max-seq-len", type=int, default=16384)
    ap.add_argument("--max-router-completion", type=int, default=2047,
                    help="hard cap on router completion_ids tokens (enforces < 2048 router budget)")
    ap.add_argument("--lora-r", type=int, default=8)
    ap.add_argument("--lora-alpha", type=int, default=16)
    ap.add_argument("--lora-dropout", type=float, default=0.05)
    ap.add_argument("--lora-targets", default="all-linear")
    ap.add_argument("--grad-checkpointing", action="store_true", default=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--log-every", type=int, default=5)
    ap.add_argument("--limit-rows", type=int, default=None, help="for overfit smoke tests")
    ap.add_argument("--merge-out", type=Path, default=None, help="if set with --mode lora, save merged bf16 model for vLLM")
    ap.add_argument("--merge-adapter", type=Path, default=None, help="skip training; merge this saved LoRA adapter dir into --merge-out")
    ap.add_argument("--resume-adapter", type=Path, default=None, help="resume LoRA training from saved adapter dir")
    ap.add_argument("--start-epoch", type=int, default=0, help="0-based epoch index to start from when resuming")
    ap.add_argument("--save-half-epoch", action="store_true", help="also save checkpoint at midpoint of each epoch (epoch_0.5, ...)")
    a = ap.parse_args()
    if a.merge_adapter:
        if not a.merge_out:
            raise SystemExit("--merge-adapter requires --merge-out")
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        tok = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, trust_remote_code=True)
        base = AutoModelForCausalLM.from_pretrained(MODEL, revision=REVISION, dtype=torch.bfloat16, trust_remote_code=True)
        merged = PeftModel.from_pretrained(base, str(a.merge_adapter)).merge_and_unload()
        a.merge_out.mkdir(parents=True, exist_ok=True)
        merged.save_pretrained(a.merge_out, safe_serialization=True)
        tok.save_pretrained(a.merge_out)
        print(f"merged adapter {a.merge_adapter} -> {a.merge_out}", flush=True)
        return
    if not a.rows or not a.out:
        raise SystemExit("--rows and --out are required for training")
    train(a)


if __name__ == "__main__":
    main()
