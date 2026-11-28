"""Paths, harness import setup and secrets.

All pipeline code runs with the pinned CRM-Agent-Bench harness venv:
  ../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python -m sft.<module>
Only harness *mechanism* is imported (agent graph, tool registry, grading,
user simulator). Benchmark domain files, tasks and policies are never read.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "data"
LAB = REPO.parent / "slm-benchmark-lab"
HARNESS = LAB / "third_party" / "crm-agent-bench"

if str(HARNESS / "src") not in sys.path:
    sys.path.insert(0, str(HARNESS / "src"))

# Baseline executor settings, so harness components behave as at test time.
os.environ.setdefault("TEMPERATURE", "0.0")
os.environ.setdefault("LLM_MAX_TOKENS", "16384")
os.environ.setdefault("USE_BURR", "1")

JL_BASE_URL = "https://models.jarvislabs.net/v1"


def secret(name: str) -> str:
    """Read a key from the environment, falling back to the user's login shell. Never logged."""
    if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name):
        raise ValueError(f"Invalid environment variable name: {name!r}")
    value = os.environ.get(name)
    if not value and shutil.which("zsh"):
        value = subprocess.run(
            ["zsh", "-ilc", f'printf %s "${name}"'], capture_output=True, text=True, timeout=30
        ).stdout.strip()
        if value:
            os.environ[name] = value
    if not value:
        raise RuntimeError(f"{name} is not set in the environment or the login shell")
    return value


def write_json(path: Path, obj) -> None:
    """Atomically write pretty-printed JSON via a PID/thread-scoped temp file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def read_json(path: Path):
    """Read and parse a UTF-8 JSON file."""
    return json.loads(Path(path).read_text())


def manifest_companies(split: str | None = None) -> list[dict]:
    """Company roster for the scale-up (data/companies/manifest.json); split is 'train', 'dev' or None for all."""
    rows = read_json(DATA / "companies" / "manifest.json")["companies"]
    return [r for r in rows if split is None or r["split"] == split]
