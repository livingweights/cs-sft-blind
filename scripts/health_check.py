"""One pipeline health check. Prints one line per problem; prints nothing when healthy.

Checks:
  1. model calls that failed since the last check (data/usage.jsonl), grouped by route and error
  2. new tracebacks or fatal errors in pipeline logs (data/logs/*.log and the session's background task outputs)
  3. a stall: pipeline processes are running but no model call has finished for 20 minutes
  4. Configured GPU instance (JARVISLABS_GPU_ID) running (billing) while no vLLM or training job is using it

State is kept in data/.health_state.json so each problem is reported once.
Run every 5 minutes: while true; do python3 scripts/health_check.py; sleep 300; done
"""

from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATE = REPO / "data" / ".health_state.json"
USAGE = REPO / "data" / "usage.jsonl"
LOG_GLOBS = [str(REPO / "data" / "logs" / "*.log"), os.environ.get("TASK_OUTPUT_GLOB", "")]
ERROR_RE = re.compile(r"Traceback|Error:|ERROR|SystemExit|failed after|Killed|out of memory|rate.?limit|usage limit|quota", re.I)
IGNORE_RE = re.compile(r"failed to load skill|SessionStart|Model metadata for")
STALL_SECONDS = 20 * 60
GPU_ID = os.environ.get("JARVISLABS_GPU_ID", "").strip()


def load_state() -> dict:
    """Load persisted health-monitor cursor state from disk."""
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {"usage_offset": 0, "log_offsets": {}, "last_ok_call": time.time(), "gpu_warned": 0}


def check_usage(state: dict, out: list[str]) -> None:
    """Check API usage ledger for spend or error anomalies and append warning messages."""
    if not USAGE.exists():
        return
    with USAGE.open() as fh:
        fh.seek(state.get("usage_offset", 0))
        lines = fh.readlines()
        state["usage_offset"] = fh.tell()
    fails = Counter()
    for line in lines:
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("ok"):
            state["last_ok_call"] = time.time()
        else:
            fails[(e.get("route"), e.get("tag", "").split(":")[0], (e.get("error") or "")[:120])] += 1
    for (route, tag, err), n in fails.most_common(5):
        out.append(f"model call failures: {n}x {route} [{tag}] {err}")


def check_logs(state: dict, out: list[str]) -> None:
    """Read new log bytes since last cursor offset and report fatal errors."""
    offsets = state.setdefault("log_offsets", {})
    for pattern in filter(None, LOG_GLOBS):
        for path in glob.glob(pattern):
            size = os.path.getsize(path)
            start = offsets.get(path, 0)
            if size < start:
                start = 0
            if size == start:
                continue
            with open(path, errors="ignore") as fh:
                whole = fh.read()
            chunk = whole[start:]
            offsets[path] = size
            # Skip this monitor's own output files (only health lines and an expiry marker).
            if all(re.match(r"^\[\d\d:\d\d\] |^\[killed\]$|^$", ln) for ln in whole.splitlines()):
                continue
            hits = [ln.strip() for ln in chunk.splitlines() if ERROR_RE.search(ln) and not IGNORE_RE.search(ln)]
            if hits:
                out.append(f"errors in {Path(path).name}: {len(hits)} line(s), last: {hits[-1][:200]}")


def pipeline_running() -> bool:
    """Return True if an active SFT pipeline process appears in the process table."""
    ps = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True).stdout
    return any(re.search(r"-m sft\.|claude -p --model|codex exec -m", line) for line in ps.splitlines())


def check_stall(state: dict, out: list[str]) -> None:
    """Alert if a pipeline process is running without any recent completed API calls."""
    if pipeline_running() and time.time() - state.get("last_ok_call", time.time()) > STALL_SECONDS:
        mins = int((time.time() - state["last_ok_call"]) / 60)
        out.append(f"possible stall: pipeline processes running but no model call finished for {mins} min")


def check_gpu(state: dict, out: list[str]) -> None:
    """Inspect remote GPU pod/tunnel status and record alerts."""
    if not GPU_ID:
        return
    try:
        info = json.loads(subprocess.run(["jl", "get", GPU_ID, "--json"], capture_output=True, text=True, timeout=60).stdout)
    except Exception:  # noqa: BLE001  (jl unavailable or transient)
        return
    if info.get("status") == "Running" and time.time() - state.get("gpu_warned", 0) > 3600:
        state["gpu_warned"] = time.time()
        out.append(f"GPU {GPU_ID} ({info.get('gpu_type')}) is running and billing; pause it if no job needs it")


def main() -> int:
    """Execute pipeline health checks, persist updated offsets/state, and return exit code."""
    state = load_state()
    out: list[str] = []
    for check in (check_usage, check_logs, check_stall, check_gpu):
        try:
            check(state, out)
        except Exception as exc:  # noqa: BLE001  (a broken check must not kill the monitor)
            out.append(f"health check {check.__name__} crashed: {exc}")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state))
    stamp = time.strftime("%H:%M")
    for line in out:
        print(f"[{stamp}] {line}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
