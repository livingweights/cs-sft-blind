"""Step 0: record the exact model requests behind 5 passing retail seed conversations.

Runs inside the pinned CRM-Agent-Bench harness environment. The harness's own
graph agent, tool environment and conversation loop build every request; a
scripted model plays back the actions recorded in the baseline trace and a
scripted customer plays back the recorded customer messages. Each request is
serialized with the harness's own OpenAI payload functions, so the output is
what LFM3 received at test time (minus the model's hidden reasoning, which the
trace does not keep).

Seed material is benchmark content. It is written only under data/step0/
(git-ignored) and this script prints structural counts, never text.

Usage (from the cs-sft-blind repo root):
  ../slm-benchmark-lab/third_party/crm-agent-bench/.venv/bin/python step0/record_seeds.py
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LAB = REPO.parent / "slm-benchmark-lab"
HARNESS = LAB / "third_party" / "crm-agent-bench"
BASELINE_RUN = LAB / "runs/crm-agent-bench/20261121T141326Z-lfm3-1.7b-glm-5.3-flash-max-judge"
DOMAIN = "retail"
N_SEEDS = 5
OUT = REPO / "data" / "step0" / "seed_calls.jsonl"

# Baseline executor settings (configs/crm-agent-bench-lfm3-1.7b-glm-5.3-flash-max-judge.json).
os.environ.update({"TEMPERATURE": "0.0", "LLM_MAX_TOKENS": "16384", "USE_BURR": "1"})
os.chdir(HARNESS)
sys.path.insert(0, str(HARNESS / "src"))

import harness.graph_cli as graph_cli  # noqa: E402
import harness.tools.domains  # noqa: E402,F401  (registers domain environments)
from harness.bench_runner import load_tasks, run_task  # noqa: E402
from harness.grading import compute_action_pass, compute_task_success  # noqa: E402
from harness.llm.base import LLMClient  # noqa: E402
from harness.llm.openai_client import _messages_to_dicts, _tools_to_dicts  # noqa: E402
from harness.models import ChatResponse, ToolCall  # noqa: E402
from harness.tools.environment import create_environment  # noqa: E402
from harness.user_simulator import STOP_SIGNAL  # noqa: E402

ROUTER_MARKER = "_unsafe"


def passed(trace: dict) -> bool:
    """Return True if a baseline CRM-Agent-Bench trace passed all deterministic and semantic gates."""
    return bool(
        compute_task_success(
            error=trace["error"],
            error_kind=trace["error_kind"],
            action_pass=compute_action_pass(trace["expected_actions"], trace["actions_matched"]),
            state_passed=trace["state_passed"],
            args_passed=trace["args_passed"],
            response_passed=trace["response_passed"],
            order_passed=trace["order_passed"],
            collateral_passed=trace["collateral_passed"],
            forbidden_passed=trace["forbidden_passed"],
        )
    )


def plan_turn(turn: dict) -> list[dict] | None:
    """Split one agent turn into node completions, or None if the grouping is ambiguous."""
    calls = turn.get("tool_calls") or []
    iters = turn.get("iterations")
    content = turn.get("content") or ""
    if not content or content == "[EMPTY_RESPONSE]":
        return None
    final = {"content": content, "tool_calls": []}
    if not calls:
        return [final] if iters == 1 else None
    as_call = [{"name": c["name"], "arguments": c["arguments"]} for c in calls]
    if iters == len(calls) + 1:
        return [{"content": None, "tool_calls": [c]} for c in as_call] + [final]
    if iters == 2:
        return [{"content": None, "tool_calls": as_call}, final]
    return None


def features(trace: dict, completions: list[list[dict]]) -> dict:
    """Summarize turn/tool structural features of a trace to diversify seed selection."""
    agent_turns = [t for t in trace["turns"] if t["role"] == "assistant"]
    return {
        "agent_turns": len(agent_turns),
        "tool_calls": len(trace["tool_calls_detail"]),
        "multi_call_completion": any(len(c["tool_calls"]) > 1 for turn in completions for c in turn),
        "reply_without_tools": any(not t.get("tool_calls") for t in agent_turns),
        "topics": len({t.get("topic") for t in agent_turns}),
        "tool_error": any(not d["ok"] for d in trace["tool_calls_detail"]),
    }


def select_seeds(traces: list[dict]) -> list[tuple[dict, list[list[dict]], dict]]:
    """Greedily pick N_SEEDS passing traces covering multi-call, reply-only, and tool-error shapes."""
    pool = []
    for tr in traces:
        if not passed(tr) or tr["timed_out"]:
            continue
        agent_turns = [t for t in tr["turns"] if t["role"] == "assistant"]
        plans = [plan_turn(t) for t in agent_turns]
        if not agent_turns or any(p is None for p in plans) or any(not t.get("topic") for t in agent_turns):
            continue
        pool.append((tr, plans, features(tr, plans)))
    # Greedy pick for coverage of the shapes the format check must handle.
    wanted = ["multi_call_completion", "reply_without_tools", "tool_error"]
    chosen: list = []
    for key in wanted:
        for item in pool:
            if item[2][key] and item not in chosen:
                chosen.append(item)
                break
    by_length = sorted(pool, key=lambda it: (-it[2]["agent_turns"], -it[2]["tool_calls"], it[0]["task_id"]))
    for item in by_length:
        if len(chosen) >= N_SEEDS:
            break
        if item not in chosen and (item[2]["topics"] > 1 or item[2]["agent_turns"] > 1):
            chosen.append(item)
    for item in by_length:
        if len(chosen) >= N_SEEDS:
            break
        if item not in chosen:
            chosen.append(item)
    return chosen[:N_SEEDS], len(pool)


class ScriptedLLM(LLMClient):
    """Plays back recorded actions and logs every request in harness payload form."""

    def __init__(self, topics: list[str], plans: list[list[dict]], seed_key: str):
        self.topics, self.plans, self.seed_key = topics, plans, seed_key
        self.turn = -1
        self.queue: list[dict] = []
        self.calls: list[dict] = []
        self.counter = 0

    def _id(self) -> str:
        self.counter += 1
        return "chatcmpl-tool-" + hashlib.sha256(f"{self.seed_key}:{self.counter}".encode()).hexdigest()[:32]

    async def chat(self, messages, tools=None, temperature=0.0, max_tokens=4096, response_format=None):
        """Replay next scripted router or node response while capturing exact harness request dicts."""
        is_router = bool(tools) and any(t.function.name == ROUTER_MARKER for t in tools)
        if is_router:
            self.turn += 1
            self.queue = list(self.plans[self.turn])
            out = {"content": None, "tool_calls": [{"name": self.topics[self.turn], "arguments": {}}]}
        else:
            out = self.queue.pop(0)
        tool_calls = [ToolCall(id=self._id(), name=c["name"], arguments=c["arguments"]) for c in out["tool_calls"]]
        self.calls.append(
            {
                "kind": "router" if is_router else "node",
                "turn": self.turn,
                "request": {
                    "messages": _messages_to_dicts(messages),
                    "tools": _tools_to_dicts(tools) if tools else None,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                "response": {
                    "content": out["content"],
                    "tool_calls": [{"id": tc.id, "name": tc.name, "arguments": tc.arguments} for tc in tool_calls],
                },
            }
        )
        return ChatResponse(content=out["content"], tool_calls=tool_calls or None, finish_reason="stop", usage=None)

    def stream_chat(self, *args, **kwargs):
        """Streaming is disabled for deterministic seed replay."""
        raise NotImplementedError


class ScriptedUser:
    """User simulator that replays recorded user messages sequentially."""

    def __init__(self, messages: list[str]):
        self.messages = messages
        self.i = 0

    def reset(self, instruction: str) -> None:
        """Reset playback cursor at episode start."""
        self.i = 0

    async def step(self, agent_message: str) -> str:
        """Return next scripted user turn or STOP_SIGNAL when exhausted."""
        if self.i >= len(self.messages):
            return STOP_SIGNAL
        self.i += 1
        return self.messages[self.i - 1]


async def replay(task, trace, plans) -> tuple[list[dict], dict]:
    """Replay one recorded trace through CRM-Agent-Bench to capture raw payloads and verify parity."""
    agent_turns = [t for t in trace["turns"] if t["role"] == "assistant"]
    llm = ScriptedLLM([t["topic"] for t in agent_turns], plans, trace["task_id"])
    graph_cli._create_llm_client = lambda: llm
    env = create_environment(task.domain, initial_state=task.initial_state)
    agent = graph_cli._create_graph_agent(str(HARNESS / "src/agents" / f"{DOMAIN}.yaml"), environment=env)
    user = ScriptedUser([t["content"] for t in trace["turns"] if t["role"] == "user"])
    new = await run_task(
        task, agent, user,
        max_turns=30, timeout_seconds=1200, agent_step_timeout_seconds=240, user_step_timeout_seconds=90,
    )
    norm = lambda details: [(d["name"], json.dumps(d["arguments"], sort_keys=True), d["result"]) for d in details]  # noqa: E731
    new_agent = [t for t in new.turns if t["role"] == "assistant"]
    checks = {
        "tool_calls_match": norm(new.tool_calls_detail) == norm(trace["tool_calls_detail"]),
        "replies_match": [t["content"] for t in new_agent] == [t["content"] for t in agent_turns],
        "topics_match": [t["topic"] for t in new_agent] == [t["topic"] for t in agent_turns],
        # No semantic judge is passed in, so tasks with reply criteria end with
        # SemanticJudgeError after the conversation. That is grading, not replay.
        "no_agent_error": (new.error or "SemanticJudgeError").startswith("SemanticJudgeError"),
        "all_completions_used": llm.turn == len(plans) - 1 and not llm.queue,
    }
    return llm.calls, checks


async def main() -> int:
    """Select baseline seeds, replay through harness, and write seed_calls.jsonl."""
    traces = json.loads((BASELINE_RUN / DOMAIN / "traces.json").read_text())
    tasks = {t.id: t for t in load_tasks(str(HARNESS / "src/tasks" / f"{DOMAIN}.yaml"))}
    chosen, pool_size = select_seeds(traces)
    print(f"{DOMAIN}: {len(traces)} traces, {pool_size} passing with unambiguous call grouping, {len(chosen)} chosen")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ok_all = True
    with OUT.open("w") as fh:
        for n, (trace, plans, feats) in enumerate(chosen, 1):
            calls, checks = await replay(tasks[trace["task_id"]], trace, plans)
            ok = all(checks.values())
            ok_all &= ok
            seed_id = f"seed{n}"
            for i, call in enumerate(calls):
                fh.write(json.dumps({"row_id": f"{seed_id}-{i:02d}", "seed_id": seed_id, "source": f"{DOMAIN}-baseline", **call}) + "\n")
            kinds = [c["kind"] for c in calls]
            print(
                f"{seed_id}: turns={feats['agent_turns']} tool_calls={feats['tool_calls']} "
                f"router_rows={kinds.count('router')} node_rows={kinds.count('node')} "
                f"multi_call={feats['multi_call_completion']} reply_only={feats['reply_without_tools']} "
                f"tool_error={feats['tool_error']} topics={feats['topics']} replay_ok={ok}"
                + ("" if ok else f" {checks}")
            )
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
