"""Model calls for generation, review and judging.

Routes:
  jl:<model>      JarvisLabs Token Factory (OpenAI-compatible API)
  claude:<model>  Claude Code subscription, headless and stripped of session context
  codex:<model>   Codex subscription, headless, read-only, ephemeral

Every call is a single stateless prompt that must return one JSON object.
Responses are cached on disk by a hash of (route, system, prompt, settings), so
re-running a stage never re-bills a finished call. Usage is appended to
data/usage.jsonl.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from sft.common import DATA, JL_BASE_URL, REPO, secret

CACHE = DATA / "cache" / "llm"
USAGE = DATA / "usage.jsonl"
SCRATCH = Path(tempfile.gettempdir()) / "cs-sft-llm"

_JL_THINKING = {  # chat_template_kwargs per Token Factory model (jl models get <id>)
    "deepseek-v4.1-flash-1017": "reasoning_effort",
    "glm-5.3-flash": "reasoning_effort",
    "glm-5.3": "reasoning_effort",
    "qwen-3.8-27b-fp8": "reasoning_effort",
    "gemma-4-31b-it": "enable_thinking",
    "gemma-4-26b-a4b-it": "enable_thinking",
    "nemotron-3.5-super-vl-120b-a12b-nvfp4": "enable_thinking",
}
# Map generic effort names onto each model's supported levels (jl models get <id>: thinking.supported_efforts).
_JL_EFFORT_MAP = {
    "deepseek-v4.1-flash-1017": {"medium": "high"},
    "glm-5.3-flash": {"medium": "high"},
    "glm-5.3": {"medium": "high"},
    "qwen-3.8-27b-fp8": {"high": "xhigh"},
}

LIMIT_RE = re.compile(r"usage limit|spend limit|quota exceeded|rate.?limit|try again at|purchase more credits|settings/usage", re.I)
UNAVAILABLE_RE = re.compile(r"model_not_found|Unknown model|Error code: 404", re.I)
_LIMITED_ROUTES: set[str] = set()


def is_limit_error(msg: str) -> bool:
    """Return True if msg matches known API quota, spend-limit, or rate-limit errors."""
    return bool(LIMIT_RE.search(msg or ""))


def is_unavailable_error(msg: str) -> bool:
    """Return True if msg indicates a missing or HTTP 404 model route."""
    return bool(UNAVAILABLE_RE.search(msg or ""))


def is_safeguard_error(msg: str) -> bool:
    """Return True if msg indicates upstream provider safeguard filtering."""
    return "safeguards" in (msg or "").lower()


class LLMError(RuntimeError):
    """Raised when an LLM request fails across all retries and fallback routes."""
    pass


def extract_json(text: str) -> dict:
    """Parse the first complete JSON object in a model reply."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    if start < 0:
        raise LLMError("no JSON object in reply")
    if start > 200:
        raise LLMError("reply does not start with a JSON object (likely truncated at the front)")
    obj, _ = json.JSONDecoder(strict=False).raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise LLMError("reply JSON is not an object")
    return obj


def _log_usage(entry: dict) -> None:
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    with USAGE.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")


def _jl_call(model: str, system: str, prompt: str, temperature: float, max_tokens: int, effort: str | None) -> tuple[str, dict]:
    extra: dict = {}
    if effort and model in _JL_THINKING:
        kw = _JL_THINKING[model]
        if kw == "enable_thinking":
            extra["chat_template_kwargs"] = {"enable_thinking": effort != "none"}
        else:
            mapped = _JL_EFFORT_MAP.get(model, {}).get(effort, effort)
            extra["chat_template_kwargs"] = {kw: mapped}

    api_key = secret("JARVISLABS_API_KEY")
    try:
        from openai import OpenAI
    except ImportError:
        import requests

        body: dict = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            **extra,
        }
        r = requests.post(
            f"{JL_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=body,
            timeout=600,
        )
        if r.status_code >= 400:
            raise LLMError(f"Error code: {r.status_code} - {r.text[:400]}")
        data = r.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"empty choices from {model}: {str(data)[:200]}")
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            raise LLMError("reply hit max_tokens")
        msg = choice.get("message") or {}
        return msg.get("content") or "", data.get("usage") or {}

    client = OpenAI(base_url=JL_BASE_URL, api_key=api_key, timeout=600)
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens,
        extra_body=extra or None,
    )
    usage = resp.usage.model_dump() if resp.usage else {}
    if not resp.choices:
        raise LLMError(f"empty choices from {model}: {str(resp)[:200]}")
    choice = resp.choices[0]
    if choice.finish_reason == "length":
        raise LLMError("reply hit max_tokens")
    return choice.message.content or "", usage


def _claude_call(model: str, system: str, prompt: str, effort: str | None) -> tuple[str, dict]:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    cmd = [
        "claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose", "--tools", "",
        "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "",
        "--no-session-persistence", "--system-prompt", system,
    ]
    if effort:
        cmd += ["--effort", effort]
    # Long JSON replies must arrive as one message: the CLI's `result` holds only the
    # final assistant message, so a reply split at the output cap would lose its start.
    env = {**os.environ, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "64000"}
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=2400, cwd=SCRATCH, env=env)
    if proc.returncode != 0:
        detail = proc.stderr[-300:]
        for line in reversed(proc.stdout.splitlines()):
            if '"type":"result"' in line.replace(" ", ""):
                try:
                    ev = json.loads(line)
                    detail = f"{ev.get('subtype')}: {str(ev.get('result') or ev.get('errors'))[:300]}"
                except json.JSONDecodeError:
                    pass
                break
        raise LLMError(f"claude exit {proc.returncode}: {detail}")
    # Join the text of every assistant message: a long reply can be split across
    # continuation messages, and `result` would hold only the last one.
    texts, result, stops = [], None, []
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "assistant":
            msg = event.get("message", {})
            stops.append(msg.get("stop_reason"))
            texts += [b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text"]
        elif event.get("type") == "result":
            result = event
    if result is None or result.get("is_error"):
        raise LLMError(f"claude error: {str((result or {}).get('result'))[:300]}")
    return "".join(texts) or (result.get("result") or ""), {
        "usage": result.get("usage"), "nominal_cost_usd": result.get("total_cost_usd"),
        "assistant_messages": len(stops), "stop_reasons": stops}


def _codex_call(model: str, system: str, prompt: str, effort: str | None) -> tuple[str, dict]:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("r", suffix=".txt", dir=SCRATCH, delete=False) as fh:
        out_path = fh.name
    full = f"{system}\n\n---\n\n{prompt}\n\nDo not run any commands or read any files. Answer directly."
    cmd = ["codex", "exec", "-m", model, "-c", f"model_reasoning_effort={effort or 'low'}",
           "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-o", out_path, "-"]
    proc = subprocess.run(cmd, input=full, capture_output=True, text=True, timeout=1800, cwd=SCRATCH)
    text = Path(out_path).read_text() if Path(out_path).exists() else ""
    Path(out_path).unlink(missing_ok=True)
    if proc.returncode != 0 or not text.strip():
        err = [line for line in proc.stderr.splitlines() if "ERROR" in line and "skill" not in line]
        raise LLMError(f"codex exit {proc.returncode}: {' | '.join(err)[-300:]}")
    return text, {}


def call_json(route: str, system: str, prompt: str, *, temperature: float = 0.7, max_tokens: int = 16000,
              effort: str | None = None, tag: str = "", attempts: int = 3, cache: bool = True,
              required_keys: tuple[str, ...] = (), fallback: str | tuple[str, ...] | list[str] | None = None) -> dict:
    """Call a model and return its JSON object reply (cached).

    A reply missing any of `required_keys` counts as a failed attempt and is not cached.
    If the route is refused by provider safeguards or hits a provider usage/spend limit,
    the call moves to the next route in `fallback` (when given).
    """
    routes = [route]
    if isinstance(fallback, str):
        routes.append(fallback)
    elif fallback:
        routes.extend(fallback)
    last_exc: Exception | None = None
    for idx, cur in enumerate(routes):
        # Skip routes already known to be quota-limited in this process when a fallback exists (unless cached).
        if cur in _LIMITED_ROUTES and idx + 1 < len(routes):
            key = hashlib.sha256(json.dumps([cur, system, prompt, temperature, max_tokens, effort]).encode()).hexdigest()
            if not (cache and (CACHE / key[:2] / f"{key}.json").exists()):
                continue
        try:
            return _call_json(cur, system, prompt, temperature=temperature, max_tokens=max_tokens, effort=effort,
                              tag=tag, attempts=attempts, cache=cache, required_keys=required_keys)
        except LLMError as exc:
            last_exc = exc
            msg = str(exc)
            if is_limit_error(msg) or is_unavailable_error(msg):
                _LIMITED_ROUTES.add(cur)
            if idx + 1 < len(routes) and (
                is_safeguard_error(msg) or is_limit_error(msg) or is_unavailable_error(msg)
                or "empty choices" in msg or "NoneType" in msg or "timed out" in msg.lower()
                or "reply hit max_tokens" in msg
            ):
                nxt = routes[idx + 1]
                reason = (
                    "safeguard" if is_safeguard_error(msg)
                    else ("limit" if is_limit_error(msg) else ("unavailable" if is_unavailable_error(msg) else "backend"))
                )
                _log_usage({"route": cur, "tag": tag, "ok": False, "error": f"{reason} fallback to {nxt}", "seconds": 0})
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _call_json(route: str, system: str, prompt: str, *, temperature: float, max_tokens: int, effort: str | None,
               tag: str, attempts: int, cache: bool, required_keys: tuple[str, ...]) -> dict:
    backend, model = route.split(":", 1)
    key = hashlib.sha256(json.dumps([route, system, prompt, temperature, max_tokens, effort]).encode()).hexdigest()
    path = CACHE / key[:2] / f"{key}.json"
    if cache and path.exists():
        return json.loads(path.read_text())["parsed"]
    last: Exception | None = None
    for attempt in range(attempts):
        t0 = time.time()
        try:
            if backend == "jl":
                if tag.startswith(("author:", "revise:", "targeted-revise:", "judge", "v2-rewrite")):
                    jl_max = max(max_tokens, 65536)
                elif tag.startswith(("review:", "catalog:", "scenario:", "scenario-fix:", "harder:", "harder-fix:")):
                    jl_max = max(max_tokens, 48000)
                else:
                    jl_max = max_tokens
                text, usage = _jl_call(model, system, prompt, temperature, jl_max, effort)
            elif backend == "claude":
                text, usage = _claude_call(model, system, prompt, effort)
            elif backend == "codex":
                text, usage = _codex_call(model, system, prompt, effort)
            else:
                raise ValueError(f"unknown route {route}")
            parsed = extract_json(text)
            missing = [k for k in required_keys if k not in parsed]
            if missing:
                raise LLMError(f"reply missing keys {missing} (reply {len(text)} chars)")
        except Exception as exc:  # noqa: BLE001  (retry any provider or parse failure)
            last = exc
            msg = str(exc)
            _log_usage({"route": route, "tag": tag, "ok": False, "error": msg[:200], "seconds": round(time.time() - t0, 1)})
            if is_safeguard_error(msg) or is_limit_error(msg) or is_unavailable_error(msg):  # repeats immediately; do not burn retries
                break
            time.sleep(2 * (attempt + 1))
            continue
        _log_usage({"route": route, "tag": tag, "ok": True, "seconds": round(time.time() - t0, 1), "usage": usage})
        if cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_text(json.dumps({"route": route, "tag": tag, "raw": text, "parsed": parsed}, ensure_ascii=False))
            os.replace(tmp, path)
        return parsed
    raise LLMError(f"{route} failed after {attempts} attempts: {last}")


async def acall_json(route: str, system: str, prompt: str, **kw) -> dict:
    """Run synchronous call_json inside an asyncio worker thread."""
    return await asyncio.to_thread(call_json, route, system, prompt, **kw)


def relpath(p: Path) -> str:
    """Return Path p formatted relative to REPO root."""
    return str(Path(p).resolve().relative_to(REPO))
