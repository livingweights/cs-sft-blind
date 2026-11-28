"""BF16 LoRA fine-tuning for LiquidAI/LFM3-1.7B over pre-masked tokenized JSONL."""

import argparse
from dataclasses import dataclass
import gc
import json
import math
from pathlib import Path
import random

from peft import LoraConfig, get_peft_model
import torch
from torch.utils.data import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments

MODEL_ID = "LiquidAI/LFM3-1.7B"
REVISION = "1da06bec6a819da10b54c67e5c90972b46d81871"


class PreTokenizedDataset(Dataset):
    def __init__(self, rows):
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        r = self.rows[idx]
        return {
            "input_ids": torch.tensor(r["input_ids"], dtype=torch.long),
            "attention_mask": torch.tensor(r["attention_mask"], dtype=torch.long),
            "labels": torch.tensor(r["labels"], dtype=torch.long),
        }


@dataclass
class PadCollator:
    pad_token_id: int

    def __call__(self, features):
        max_len = max(len(f["input_ids"]) for f in features)
        input_ids, attention_mask, labels = [], [], []
        for f in features:
            pad_n = max_len - len(f["input_ids"])
            input_ids.append(torch.cat([f["input_ids"], torch.full((pad_n,), self.pad_token_id, dtype=torch.long)]))
            attention_mask.append(torch.cat([f["attention_mask"], torch.zeros(pad_n, dtype=torch.long)]))
            labels.append(torch.cat([f["labels"], torch.full((pad_n,), -100, dtype=torch.long)]))
        return {
            "input_ids": torch.stack(input_ids),
            "attention_mask": torch.stack(attention_mask),
            "labels": torch.stack(labels),
        }


def discover_linear_targets(model):
    """Discover all linear projection leaf names in LFM3 (attention + conv/MLP linears)."""
    names = sorted({
        name.split(".")[-1]
        for name, mod in model.named_modules()
        if isinstance(mod, torch.nn.Linear) and "lm_head" not in name
    })
    return names


def train(args):
    rows = [json.loads(line) for line in Path(args.data).read_text().splitlines() if line.strip()]
    rng = random.Random(args.seed)
    if args.smoke_20:
        rows = rows[:20]
    else:
        rng.shuffle(rows)

    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=REVISION, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token_id = tokenizer.eos_token_id

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        revision=REVISION,
        torch_dtype=torch.bfloat16,
        trust_remote_code=True,
    )
    model.config.use_cache = False
    target_modules = discover_linear_targets(model)
    print(f"Discovered LoRA target modules: {target_modules}", flush=True)

    lora_cfg = LoraConfig(
        r=args.rank,
        lora_alpha=args.alpha,
        lora_dropout=args.dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=target_modules,
    )
    model = get_peft_model(model, lora_cfg)
    model.enable_input_require_grads()
    model.print_trainable_parameters()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    targs = TrainingArguments(
        output_dir=str(out_dir / "checkpoints"),
        bf16=True,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=1 if args.smoke_20 else args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        num_train_epochs=1 if args.smoke_20 else args.epochs,
        max_steps=15 if args.smoke_20 else -1,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=1 if args.smoke_20 else 5,
        save_strategy="steps" if args.smoke_20 else "epoch",
        save_steps=5 if args.smoke_20 else 500,
        save_total_limit=3,
        seed=args.seed,
        data_seed=args.seed,
        report_to=[],
        remove_unused_columns=False,
    )

    dataset = PreTokenizedDataset(rows)
    trainer = Trainer(
        model=model,
        args=targs,
        train_dataset=dataset,
        data_collator=PadCollator(tokenizer.pad_token_id),
    )
    train_res = trainer.train()
    metrics = dict(train_res.metrics)
    metrics["examples"] = len(rows)
    metrics["target_modules"] = target_modules
    metrics["loss_history"] = [h["loss"] for h in trainer.state.log_history if "loss" in h]
    if not metrics["loss_history"] or any(not math.isfinite(x) for x in metrics["loss_history"]):
        raise RuntimeError(f"Non-finite or empty loss history: {metrics['loss_history']}")
    if args.smoke_20 and len(metrics["loss_history"]) >= 2 and metrics["loss_history"][-1] >= metrics["loss_history"][0]:
        raise RuntimeError(f"Smoke test loss did not decrease: {metrics['loss_history']}")
    (out_dir / "train_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print("Train metrics:", json.dumps(metrics, indent=2), flush=True)

    # Save merged BF16 checkpoints for every saved adapter checkpoint plus final.
    merged_root = out_dir / "merged"
    merged_root.mkdir(exist_ok=True)

    adapter_final = out_dir / "final_adapter"
    model.save_pretrained(str(adapter_final))
    tokenizer.save_pretrained(str(adapter_final))
    merged = model.merge_and_unload()
    final_merged = merged_root / "final"
    merged.save_pretrained(str(final_merged), safe_serialization=True)
    tokenizer.save_pretrained(str(final_merged))
    print(f"Saved final merged BF16 model -> {final_merged}", flush=True)
    del merged, model, trainer
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    if not args.smoke_20 and args.merge_checkpoints:
        from peft import PeftModel
        ckpts = sorted((out_dir / "checkpoints").glob("checkpoint-*"), key=lambda p: int(p.name.split("-")[1]))
        for ep_idx, ckpt in enumerate(ckpts, start=1):
            dest = merged_root / f"epoch-{ep_idx}"
            if ckpt == ckpts[-1]:
                # Avoid duplicating weights when final merged model is already identical to the last epoch checkpoint.
                dest.symlink_to("final")
                print(f"Linked {ckpt.name} -> {dest} -> final", flush=True)
                continue
            base = AutoModelForCausalLM.from_pretrained(MODEL_ID, revision=REVISION, torch_dtype=torch.bfloat16, device_map="cpu", trust_remote_code=True)
            peft_m = PeftModel.from_pretrained(base, str(ckpt))
            m = peft_m.merge_and_unload()
            m.save_pretrained(str(dest), safe_serialization=True)
            tokenizer.save_pretrained(str(dest))
            print(f"Merged {ckpt.name} -> {dest}", flush=True)
            del peft_m, base, m
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--smoke-20", action="store_true")
    ap.add_argument("--merge-checkpoints", action="store_true")
    args = ap.parse_args()
    train(args)
