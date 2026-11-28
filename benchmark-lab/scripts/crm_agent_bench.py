"""Run Salesforce's CRM-Agent-Bench against a lab model endpoint.

Subcommands:
  plan       Print what a run would do. Makes no network calls. Default.
  preflight  Check the harness pin, the API key variable and the agent endpoint.
  run        Run the selected domains into a new directory under runs/crm-agent-bench/.
  summarize  Compute strict success per domain and overall for a finished run.

The upstream harness, tasks, environments and graders are used unchanged.
Stdlib only; it launches the harness with third_party/crm-agent-bench/.venv/bin/python.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = LAB / "configs" / "crm-agent-bench-lfm3-1.7b.json"
DOMAINS = ["retail", "customer_support", "field_service", "itsm", "payments",
           "travel", "onboarding", "sales", "marketing"]
TASK_COUNTS = {"retail": 95, "customer_support": 125, "field_service": 23, "itsm": 66,
               "payments": 73, "travel": 93, "onboarding": 41, "sales": 18, "marketing": 21}


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    cfg["_harness"] = (LAB / cfg["harness_dir"]).resolve()
    return cfg


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git(harness, *args):
    return subprocess.run(["git", "-C", str(harness), *args], capture_output=True,
                          text=True, check=True).stdout.strip()


def build_env(cfg, run_dir, agent_base_url=None, redact=False):
    """Environment for one harness process. Secrets are read from the caller's env."""
    agent, user, judge = cfg["agent"], cfg["user_simulator"], cfg["semantic_judge"]
    env = {
        "LLM_PROVIDER": agent["provider"],
        "LLM_MODEL": agent["model"],
        "LLM_BASE_URL": agent_base_url or agent["base_url"],
        "LLM_API_KEY": os.environ.get(agent["api_key_env"], "") if agent.get("api_key_env") else "local",
        "USER_LLM_PROVIDER": user["provider"],
        "USER_LLM_MODEL": user["model"],
        "USER_LLM_BASE_URL": user["base_url"],
        "USER_LLM_API_KEY": os.environ.get(user["api_key_env"], ""),
        "JUDGE_LLM_PROVIDER": judge["provider"],
        "JUDGE_LLM_MODEL": judge["model"],
        "JUDGE_LLM_BASE_URL": judge["base_url"],
        "JUDGE_LLM_API_KEY": os.environ.get(judge["api_key_env"], ""),
        "JUDGE_CACHE_DIR": str(Path(run_dir) / "judge_cache"),
        **cfg["protocol"],
    }
    if redact:
        env = {k: ("<set>" if v else "<missing>") if k.endswith("API_KEY") and v != "local" else v
               for k, v in env.items()}
    return env


def domain_cmd(cfg, domain, run_dir, trials, seed):
    harness = cfg["_harness"]
    cmd = [str(harness / ".venv" / "bin" / "python")]
    if effort := cfg.get("jarvislabs_reasoning_effort"):
        cmd.extend([str(LAB / "scripts" / "crm_token_factory.py"), effort])
    else:
        cmd.extend(["-m", "harness.bench_runner"])
    cmd += ["--tasks", f"src/tasks/{domain}.yaml",
           "--config", f"src/agents/{domain}.yaml",
           "--output", str(Path(run_dir) / domain),
           "--trials", str(trials)]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    return cmd


def check_pin(cfg):
    harness = cfg["_harness"]
    problems = []
    if not (harness / ".venv" / "bin" / "python").exists():
        problems.append(f"harness venv missing: run `uv sync --frozen --extra dev` in {harness}")
    head = git(harness, "rev-parse", "HEAD")
    if head != cfg["harness_commit"]:
        problems.append(f"harness at {head}, config pins {cfg['harness_commit']}")
    if git(harness, "status", "--porcelain", "--untracked-files=no"):
        problems.append("harness checkout has local modifications")
    return problems


def cmd_plan(cfg, args):
    run_dir = LAB / "runs" / "crm-agent-bench" / "<timestamp>-<label>"
    domains = args.domains or DOMAINS
    n = sum(TASK_COUNTS[d] for d in domains)
    print(f"Config: {args.config}")
    print(f"Domains: {', '.join(domains)} ({n} tasks x {args.trials} trial(s) = {n * args.trials} trials)")
    print(f"Concurrency: {args.parallel} domain process(es); tasks inside a domain run sequentially")
    print(f"Output: {run_dir}\n")
    print("Environment (secrets redacted):")
    for k, v in build_env(cfg, run_dir, args.agent_base_url, redact=True).items():
        print(f"  {k}={v}")
    print("\nCommands (cwd = harness root):")
    for d in domains:
        print("  " + " ".join(domain_cmd(cfg, d, run_dir, args.trials, args.seed)))
    problems = check_pin(cfg)
    print("\nPin check: " + ("ok" if not problems else "; ".join(problems)))


def cmd_preflight(cfg, args):
    problems = check_pin(cfg)
    for part in ("user_simulator", "semantic_judge"):
        var = cfg[part]["api_key_env"]
        if not os.environ.get(var):
            problems.append(f"{var} is not set ({part})")
    url = (args.agent_base_url or cfg["agent"]["base_url"]).rstrip("/") + "/models"
    req = urllib.request.Request(url)
    if var := cfg["agent"].get("api_key_env"):
        if not os.environ.get(var):
            problems.append(f"{var} is not set (agent)")
        req.add_header("Authorization", f"Bearer {os.environ.get(var, '')}")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            ids = [m["id"] for m in json.load(r)["data"]]
        if cfg["agent"]["model"] not in ids:
            problems.append(f"{cfg['agent']['model']} not served at {url} (served: {ids})")
    except Exception as e:  # noqa: BLE001
        problems.append(f"agent endpoint unreachable at {url}: {e}")
    print("Preflight ok" if not problems else "Preflight failed:\n  " + "\n  ".join(problems))
    return 0 if not problems else 1


def write_manifest(cfg, args, run_dir, domains):
    harness = cfg["_harness"]
    freeze = subprocess.run(["uv", "pip", "freeze", "--python", str(harness / ".venv" / "bin" / "python")],
                            capture_output=True, text=True).stdout
    (run_dir / "harness-freeze.txt").write_text(freeze)
    manifest = {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "running",
        "config_path": str(Path(args.config).resolve()),
        "config": {k: v for k, v in cfg.items() if not k.startswith("_")},
        "harness_commit": git(harness, "rev-parse", "HEAD"),
        "domains": domains,
        "trials": args.trials,
        "seed": args.seed,
        "parallel": args.parallel,
        "agent_base_url": args.agent_base_url or cfg["agent"]["base_url"],
        "hashes": {
            "benchmark/benchmark.yaml": sha256(harness / "benchmark/benchmark.yaml"),
            "benchmark/benchmark.lock.json": sha256(harness / "benchmark/benchmark.lock.json"),
            **({"scripts/crm_token_factory.py": sha256(LAB / "scripts" / "crm_token_factory.py")}
               if cfg.get("jarvislabs_reasoning_effort") else {}),
            **{f"src/tasks/{d}.yaml": sha256(harness / f"src/tasks/{d}.yaml") for d in domains},
            **{f"src/agents/{d}.yaml": sha256(harness / f"src/agents/{d}.yaml") for d in domains},
        },
        "env": build_env(cfg, run_dir, args.agent_base_url, redact=True),
        "commands": {d: domain_cmd(cfg, d, run_dir, args.trials, args.seed) for d in domains},
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def cmd_run(cfg, args):
    if cmd_preflight(cfg, args) != 0 and not args.skip_preflight:
        return 1
    domains = args.domains or DOMAINS
    if args.output_dir:
        run_dir = Path(args.output_dir).resolve()
        run_dir.mkdir(parents=True, exist_ok=True)
        for d in domains:
            if (run_dir / d).exists():
                raise FileExistsError(f"Domain output already exists in {run_dir}: {run_dir / d}")
    else:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir = LAB / "runs" / "crm-agent-bench" / f"{stamp}-{cfg['label']}"
        run_dir.mkdir(parents=True)

    manifest_path = run_dir / "manifest.json"
    prior = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    manifest = write_manifest(cfg, args, run_dir, domains)
    if prior:
        merged_domains = list(prior.get("domains", []))
        for d in domains:
            if d not in merged_domains:
                merged_domains.append(d)
        manifest["domains"] = merged_domains
        manifest["hashes"] = {**prior.get("hashes", {}), **manifest["hashes"]}
        manifest["commands"] = {**prior.get("commands", {}), **manifest["commands"]}
        manifest["exit_codes"] = dict(prior.get("exit_codes", {}))
        manifest_path.write_text(json.dumps(manifest, indent=2))

    env = {**os.environ, **build_env(cfg, run_dir, args.agent_base_url)}
    pending, running, status = list(domains), {}, dict(manifest.get("exit_codes", {}))
    while pending or running:
        while pending and len(running) < args.parallel:
            d = pending.pop(0)
            log = open(run_dir / f"{d}.log", "w")
            running[d] = (subprocess.Popen(domain_cmd(cfg, d, run_dir, args.trials, args.seed),
                                           cwd=cfg["_harness"], env=env, stdout=log,
                                           stderr=subprocess.STDOUT), log)
            print(f"started {d}", flush=True)
        for d, (p, log) in list(running.items()):
            if p.poll() is not None:
                log.close()
                status[d] = p.returncode
                del running[d]
                print(f"finished {d} (exit {p.returncode})", flush=True)
        if running:
            try:
                next(iter(running.values()))[0].wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    manifest["status"] = "complete" if all(c == 0 for c in status.values()) else "failed"
    manifest["exit_codes"] = status
    manifest["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(run_dir)
    return 0 if manifest["status"] == "complete" else 1


SUMMARY_CODE = r"""
import json, sys
from pathlib import Path
from harness.grading import compute_action_pass, compute_task_success
run = Path(sys.argv[1])
rows, tot_s, tot_n, tot_err = [], 0, 0, 0
for f in sorted(run.glob("*/traces.json")):
    traces = json.loads(f.read_text())
    s = n = err = 0
    for t in traces:
        ok = compute_task_success(
            error=t.get("error"), error_kind=t.get("error_kind"),
            action_pass=compute_action_pass(t.get("expected_actions", []), t.get("actions_matched", [])),
            state_passed=t.get("state_passed"), args_passed=t.get("args_passed"),
            response_passed=t.get("response_passed"), order_passed=t.get("order_passed"),
            collateral_passed=t.get("collateral_passed"), forbidden_passed=t.get("forbidden_passed"))
        if ok is None:
            err += 1
        else:
            n += 1; s += bool(ok)
    rows.append({"domain": f.parent.name, "passed": s, "scored": n, "infra_excluded": err,
                 "strict_success": round(100 * s / n, 2) if n else None})
    tot_s += s; tot_n += n; tot_err += err
out = {"run": str(run), "domains": rows, "passed": tot_s, "scored": tot_n, "infra_excluded": tot_err,
       "strict_success": round(100 * tot_s / tot_n, 2) if tot_n else None}
print(json.dumps(out, indent=2))
"""


def cmd_summarize(cfg, args):
    run_dir = Path(args.run_dir).resolve()
    res = subprocess.run([str(cfg["_harness"] / ".venv" / "bin" / "python"), "-c", SUMMARY_CODE, str(run_dir)],
                         cwd=cfg["_harness"], capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(res.stderr)
        return res.returncode
    (run_dir / "summary.json").write_text(res.stdout)
    print(res.stdout)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="plan", choices=["plan", "preflight", "run", "summarize"])
    ap.add_argument("run_dir", nargs="?", help="Run directory (summarize only)")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--domains", nargs="+", choices=DOMAINS)
    ap.add_argument("--trials", type=int, default=1, help="Trials per task (paper round = 1; use 3 for pass^3)")
    ap.add_argument("--seed", type=int, default=None, help="Default: benchmark base seed 20260918")
    ap.add_argument("--parallel", type=int, default=9, help="Domain processes at once")
    ap.add_argument("--agent-base-url", help="Override the agent endpoint, e.g. an SSH tunnel")
    ap.add_argument("--output-dir", help="Reuse a specific fresh run directory across interleaved batches (refuses existing domain subdirs)")
    ap.add_argument("--skip-preflight", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.command == "summarize" and not args.run_dir:
        ap.error("summarize needs a run directory")
    return {"plan": cmd_plan, "preflight": cmd_preflight, "run": cmd_run,
            "summarize": cmd_summarize}[args.command](cfg, args) or 0


if __name__ == "__main__":
    sys.exit(main())
