"""Download large synthetic training JSONLs or archive snapshots from Hugging Face.

The heavy training JSONL exports (>50 MB each) and full Nov 25 snapshot archive live in
the private Hugging Face dataset repository ``livingweights/cs-sft-blind-synthetic`` so
GitHub stays lean and fast while keeping full reproducibility.

Usage:
  .venv/bin/python scripts/fetch_hf_data.py --list
  .venv/bin/python scripts/fetch_hf_data.py --all-exports
  .venv/bin/python scripts/fetch_hf_data.py --only data/pilot/v2/rows_pilot_v2.jsonl
  .venv/bin/python scripts/fetch_hf_data.py --include-archive
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download

REPO_ID = "livingweights/cs-sft-blind-synthetic"
ROOT = Path(__file__).resolve().parents[1]

EXPORT_FILES = [
    "data/step0/seed_calls.jsonl",
    "data/step0/rows.jsonl",
    "data/rows/rows.jsonl",
    "data/pilot/rows/rows.jsonl",
    "data/pilot/rows/rows_phase2.jsonl",
    "data/pilot/v2/rows_pilot_v2.jsonl",
    "data/pilot/v2_1/rows_pilot_v2_1.jsonl",
    "data/pilot/phaseB/rows_phaseB_v2_1.jsonl",
    "data/pilot/v2_1_4co/rows_4co_v2_1.jsonl",
]
ARCHIVE_FILE = "archives/generated-artifacts-2026-11-25.tar.gz"


def resolve_token(cli_token: str | None) -> str | None:
    """Resolve HF token from CLI arg, HF_TOKEN env var, or huggingface_hub local cache."""
    if cli_token:
        return cli_token
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    cred = Path.home() / ".config" / "huggingface" / "token"
    if cred.exists():
        return cred.read_text().strip()
    return None  # falls back to ~/.cache/huggingface/token inside huggingface_hub


def fetch_file(repo_path: str, dest_dir: Path, token: str | None) -> Path:
    """Download one file from Hugging Face Hub and copy it into its canonical repo path."""
    cached = Path(
        hf_hub_download(
            repo_id=REPO_ID,
            filename=repo_path,
            repo_type="dataset",
            token=token,
        )
    )
    target = dest_dir / repo_path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached, target)
    return target


def main() -> None:
    """CLI entrypoint for listing or fetching HF dataset exports into ``data/``."""
    ap = argparse.ArgumentParser(description="Fetch cs-sft-blind datasets from private HF repo.")
    ap.add_argument("--list", action="store_true", help="List files currently in HF dataset repo.")
    ap.add_argument("--all-exports", action="store_true", help="Download all JSONL training exports.")
    ap.add_argument("--only", nargs="+", default=[], help="Specific HF repo-relative file path(s) to download.")
    ap.add_argument("--include-archive", action="store_true", help=f"Also download {ARCHIVE_FILE}.")
    ap.add_argument("--dest", type=Path, default=ROOT, help="Destination repo root (default: project root).")
    ap.add_argument("--token", default=None, help="Optional HF token (prefer exporting HF_TOKEN env var instead of passing on CLI).")
    args = ap.parse_args()

    tok = resolve_token(args.token)
    if args.list or (not args.all_exports and not args.only and not args.include_archive):
        api = HfApi(token=tok)
        files = sorted(api.list_repo_files(REPO_ID, repo_type="dataset"))
        print(f"Repository: https://huggingface.co/datasets/{REPO_ID} ({len(files)} files)")
        for f in files:
            print(f"  {f}")
        if not (args.all_exports or args.only or args.include_archive):
            print("\nPass --all-exports or --only <path> to download into local data/.")
            return

    wanted: list[str] = []
    if args.all_exports:
        wanted.extend(EXPORT_FILES)
    if args.only:
        wanted.extend(args.only)
    if args.include_archive and ARCHIVE_FILE not in wanted:
        wanted.append(ARCHIVE_FILE)

    for rel in wanted:
        out = fetch_file(rel, args.dest, tok)
        sz_mb = out.stat().st_size / 1e6
        print(f"Downloaded {rel} -> {out} ({sz_mb:.2f} MB)")


if __name__ == "__main__":
    main()
