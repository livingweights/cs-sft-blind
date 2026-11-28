"""RCA replay: run selected customer_support tasks through the pinned harness exactly as the
benchmark does, and record every agent call's reasoning, output and usage.

  H=../../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python
  $H run_subset.py --label vanilla_a --base-url http://127.0.0.1:18100/v1 --filter id1 id2 ...
      [--model NAME] [--agent-config path/to/override.yaml] [--trials 1]

Outputs rca/runs/<label>/{customer_support/traces.json, calls.jsonl}.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from functools import wraps
from pathlib import Path

LAB = Path(os.environ.get("SLM_BENCHMARK_LAB") or (Path(__file__).resolve().parents[2] / "slm-benchmark-lab"))
HARNESS = LAB / "third_party" / "crm-agent-bench"
CFG = LAB / "configs" / "crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json"
OUT = Path(__file__).resolve().parent / "runs"
sys.path.insert(0, str(LAB / "scripts"))
sys.path.insert(0, str(HARNESS / "src"))

CURRENT = {"task": None}


def main() -> None:
    """CLI entrypoint to run CRM-Agent-Bench on a subset of task IDs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--model", default="LiquidAI/LFM3-1.7B")
    ap.add_argument("--filter", nargs="+", required=True)
    ap.add_argument("--agent-config", default="src/agents/customer_support.yaml")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--api-key-env", default=None, help="Env var holding agent API key (e.g. OPENROUTER_API_KEY); defaults to config's api_key_env / 'local'")
    a = ap.parse_args()

    import crm_agent_bench as cab  # lab wrapper: same env as the real runs
    from crm_token_factory import install_reasoning_effort

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sft.common import secret  # reads the key from the login shell; never printed
    for k in ("JARVISLABS_API_KEY",):
        secret(k)
    cfg = json.loads(CFG.read_text())
    run_dir = OUT / a.label
    run_dir.mkdir(parents=True, exist_ok=True)
    env = cab.build_env(cfg, run_dir, agent_base_url=a.base_url)
    env["LLM_MODEL"] = a.model
    if a.api_key_env:
        key = os.environ.get(a.api_key_env)
        if not key and a.api_key_env == "OPENROUTER_API_KEY":
            cred = Path.home() / ".config" / "openrouter" / "credentials.env"
            if cred.exists():
                for line in cred.read_text().splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k_name, v_val = line.split("=", 1)
                    k_name = k_name.strip().removeprefix("export ").strip()
                    if k_name == "OPENROUTER_API_KEY":
                        key = v_val.strip().strip('"').strip("'")
                        break
        if not key:
            raise RuntimeError(f"Missing required API key env var: {a.api_key_env}")
        env["LLM_API_KEY"] = key
    os.environ.update({k: v for k, v in env.items() if v is not None})
    install_reasoning_effort(cfg.get("jarvislabs_reasoning_effort", "low"))

    from harness import bench_runner
    from harness.llm.openai_client import OpenAIClient

    calls_path = run_dir / "calls.jsonl"
    orig_init = OpenAIClient.__init__

    @wraps(orig_init)
    def init(client, *args, **kwargs):
        orig_init(client, *args, **kwargs)
        if str(client._client.base_url).rstrip("/") != a.base_url.rstrip("/"):
            return
        comp = client._client.chat.completions
        orig_create = comp.create

        @wraps(orig_create)
        async def create(*cargs, **ckw):
            t0 = time.time()
            resp = await orig_create(*cargs, **ckw)
            ch = resp.choices[0]
            msg = ch.message
            tools = [t["function"]["name"] for t in (ckw.get("tools") or [])]
            rec = {
                "task": CURRENT["task"], "kind": "router" if "_out_of_scope" in tools else "node",
                "offered_tools": tools, "messages": ckw.get("messages"),
                "reasoning": getattr(msg, "reasoning_content", None) or getattr(msg, "reasoning", None),
                "content": msg.content,
                "tool_calls": [{"name": tc.function.name, "arguments": tc.function.arguments} for tc in (msg.tool_calls or [])],
                "finish_reason": ch.finish_reason,
                "usage": resp.usage.model_dump() if resp.usage else None, "seconds": round(time.time() - t0, 2),
            }
            with calls_path.open("a") as fh:
                fh.write(json.dumps(rec, default=str) + "\n")
            return resp

        comp.create = create

    OpenAIClient.__init__ = init

    orig_run_task = bench_runner.run_task

    @wraps(orig_run_task)
    async def run_task(task, *rargs, **rkw):
        CURRENT["task"] = getattr(task, "id", None) or getattr(task, "task_id", None)
        return await orig_run_task(task, *rargs, **rkw)

    bench_runner.run_task = run_task
    os.chdir(HARNESS)
    sys.argv = ["bench_runner", "--tasks", "src/tasks/customer_support.yaml", "--config", a.agent_config,
                "--output", str(run_dir / "customer_support"), "--trials", str(a.trials), "--filter", *a.filter]
    bench_runner.main()


if __name__ == "__main__":
    main()
