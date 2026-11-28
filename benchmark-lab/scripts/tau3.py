"""Run Sierra's pinned tau3 CLI using the lab's LFM3 endpoint and Qwen simulator.

Invoke with the upstream tau3 environment's Python 3.12.
"""
import json
import os
import sys

JARVIS_BASE = "https://models.jarvislabs.net/v1"
QWEN = "openai/qwen-3.8-27b-fp8"
QWEN_ARGS = {
    "api_base": JARVIS_BASE,
    "api_key": "os.environ/JARVISLABS_API_KEY",
    "temperature": 0.0,
    "max_tokens": 1024,
    "timeout": 60,
    "max_retries": 1,
    "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
}
AGENT_ARGS = {
    "api_base": "http://127.0.0.1:18000/v1",
    "api_key": "local",
    "temperature": 0.0,
    "max_tokens": 8192,
    "timeout": 600,
    "max_retries": 0,
}


def main():
    if not os.environ.get("JARVISLABS_API_KEY"):
        raise SystemExit("Set JARVISLABS_API_KEY to use the Qwen simulator.")

    from tau2.cli import main as tau_main
    from tau2.evaluator import evaluator_nl_assertions

    # Set the judge configuration where the upstream evaluator reads it.
    evaluator_nl_assertions.DEFAULT_LLM_NL_ASSERTIONS = QWEN
    evaluator_nl_assertions.DEFAULT_LLM_NL_ASSERTIONS_ARGS = {
        **QWEN_ARGS,
        "max_tokens": 2048,
        "response_format": {"type": "json_object"},
    }
    sys.argv[1:1] = [
        "run",
        "--agent-llm", "openai/LiquidAI/LFM3-1.7B",
        "--agent-llm-args", json.dumps(AGENT_ARGS),
        "--user-llm", QWEN,
        "--user-llm-args", json.dumps(QWEN_ARGS),
        "--task-split-name", "base",
        "--seed", "300",
        "--max-retries", "0",
    ]
    tau_main()


if __name__ == "__main__":
    main()
