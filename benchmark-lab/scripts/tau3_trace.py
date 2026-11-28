"""Record a task-scoped trace around Sierra's text runner without changing rewards."""
import argparse
from contextvars import ContextVar
from functools import wraps
import gzip
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

import httpx

from tau3 import AGENT_ARGS, QWEN, QWEN_ARGS


class TaskTrace:
    def __init__(self, stream, secrets):
        self.stream = stream
        self.secrets = secrets
        self.trajectory_offset = 0
        self.model_call = 0

    def record(self, kind, **data):
        line = json.dumps(
            {"event": kind, "timestamp_ns": time.time_ns(), **data},
            ensure_ascii=False,
            default=str,
            separators=(",", ":"),
        )
        for secret in self.secrets:
            line = line.replace(secret, "[REDACTED]")
        self.stream.write(line + "\n")
        self.stream.flush()


active_trace = ContextVar("active_tau3_trace", default=None)


def body_data(message):
    try:
        body = message.content.decode("utf-8", errors="replace")
    except (httpx.RequestNotRead, httpx.ResponseNotRead):
        return None
    try:
        return json.loads(body)
    except ValueError:
        return body


def install_trace(trace_dir, secrets):
    from tau2.orchestrator.orchestrator import Orchestrator
    from tau2.runner import batch
    from tau2.utils import llm_utils

    run_task = batch.run_single_task
    step = Orchestrator.step
    complete = llm_utils.completion
    send = httpx.Client.send

    @wraps(run_task)
    def traced_task(config, task, *args, **kwargs):
        path = trace_dir / f"{task.id}.jsonl.gz"
        with gzip.open(path, "xt", encoding="utf-8", compresslevel=1) as stream:
            trace = TaskTrace(stream, secrets)
            token = active_trace.set(trace)
            started = time.perf_counter()
            try:
                trace.record("task_start", task_id=task.id, seed=kwargs.get("seed"))
                result = run_task(config, task, *args, **kwargs)
                trace.record(
                    "task_end",
                    wall_seconds=time.perf_counter() - started,
                    termination_reason=result.termination_reason.value,
                    reward_info=result.reward_info.model_dump(mode="json") if result.reward_info else None,
                )
                return result
            except Exception as error:
                trace.record(
                    "task_error",
                    wall_seconds=time.perf_counter() - started,
                    error_type=type(error).__name__,
                    error=str(error),
                )
                raise
            finally:
                active_trace.reset(token)

    @wraps(step)
    def traced_step(orchestrator):
        try:
            return step(orchestrator)
        finally:
            trace = active_trace.get()
            if trace:
                for message in orchestrator.trajectory[trace.trajectory_offset:]:
                    trace.record("trajectory_message", message=message.model_dump(mode="json"))
                trace.trajectory_offset = len(orchestrator.trajectory)

    @wraps(complete)
    def traced_completion(*args, **kwargs):
        trace = active_trace.get()
        if not trace:
            return complete(*args, **kwargs)
        trace.model_call += 1
        model = kwargs.get("model")
        started = time.perf_counter()
        trace.record("model_start", call=trace.model_call, model=model)
        try:
            result = complete(*args, **kwargs)
        except Exception as error:
            trace.record(
                "model_error", call=trace.model_call, model=model,
                seconds=time.perf_counter() - started,
                error_type=type(error).__name__, error=str(error),
            )
            raise
        response = result.to_dict()
        trace.record(
            "model_end", call=trace.model_call, model=model, seconds=time.perf_counter() - started,
            usage=response.get("usage"), choices=response.get("choices"),
        )
        return result

    @wraps(send)
    def traced_send(client, request, *args, **kwargs):
        trace = active_trace.get()
        if not trace:
            return send(client, request, *args, **kwargs)
        # Authentication headers and URL queries are intentionally omitted.
        parsed = urlsplit(str(request.url))
        endpoint = f"{parsed.scheme}://{parsed.hostname}"
        if parsed.port is not None:
            endpoint += f":{parsed.port}"
        endpoint += parsed.path
        started = time.perf_counter()
        trace.record(
            "http_request", call=trace.model_call, method=request.method, endpoint=endpoint,
            body=body_data(request),
        )
        try:
            response = send(client, request, *args, **kwargs)
        except Exception as error:
            trace.record(
                "http_error", call=trace.model_call, endpoint=endpoint,
                seconds=time.perf_counter() - started, error_type=type(error).__name__, error=str(error),
            )
            raise
        trace.record(
            "http_response", call=trace.model_call, endpoint=endpoint,
            seconds=time.perf_counter() - started, status=response.status_code, body=body_data(response),
        )
        return response

    batch.run_single_task = traced_task
    Orchestrator.step = traced_step
    llm_utils.completion = traced_completion
    httpx.Client.send = traced_send


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace-dir", type=Path, required=True)
    tracing, tau_arguments = parser.parse_known_args()
    tracing.trace_dir.mkdir(mode=0o700)
    jarvis_key = os.environ["JARVISLABS_API_KEY"]
    secrets = [jarvis_key, os.environ.pop("OPENAI_API_KEY", "")]
    install_trace(tracing.trace_dir, [key for key in secrets if key])

    from tau2.cli import main as tau_main

    # Preserve Sierra's default judge. The selected tasks use deterministic rewards.
    sys.argv[1:] = [
        "run",
        "--agent-llm", "openai/LiquidAI/LFM3-1.7B",
        "--agent-llm-args", json.dumps(AGENT_ARGS),
        "--user-llm", QWEN,
        "--user-llm-args", json.dumps(QWEN_ARGS),
        "--task-split-name", "base",
        "--seed", "300",
        "--max-retries", "0",
        *tau_arguments,
    ]
    tau_main()


if __name__ == "__main__":
    main()
