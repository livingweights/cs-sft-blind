# Running locally

## Environment

The created `.venv` is ready. To recreate on this Mac:

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
```

Python 3.11 and a generic OpenAI-compatible endpoint avoid installing vLLM/SGLang as local GPU servers on macOS. The endpoint can be Ollama, MLX-LM or llama.cpp if it exposes correct `/v1/chat/completions` tool calls. Server compatibility is measured, not assumed.

## Configuration

Edit `configs/local.json` or copy it to a new named config. Set `model` to the exact ID returned by `/v1/models`; choose `base_url`, token budget, timeout, temperature and actual checkpoint metadata. Authentication, when needed, comes from the environment variable named in `api_key_env`. No cloud fallback occurs. Default runner accepts loopback endpoints only.

Ollama's configured context length is server-side. Record and hold it fixed across runs. A 16 GiB machine has limited headroom; start with one request and a small output budget. The runner uses one inference thread.

```bash
.venv/bin/python scripts/lab.py doctor
# Optional one-call tool-contract probe; actually invokes the model:
.venv/bin/python scripts/lab.py doctor --probe
.venv/bin/python scripts/lab.py run --suite smoke --dry-run
.venv/bin/python scripts/lab.py run --suite smoke
.venv/bin/python scripts/lab.py run --suite single-turn
```

Every run has its own `manifest.json`, `config.json`, `requirements.freeze.txt`, `run.log`, `result/` and `score/`. Failures retain their artifacts. Never reclassify a failed request or invalid call as a correct response. A successful process exit alone does not prove valid model outputs; inspect the raw results and scores.

`smoke` is integration-only. `single-turn` is four category measurements, not overall V4. Other categories can be added to the script's suite map after checking packaged data, endpoint support and resource needs. Full V4 web search requires external service credentials; do not run it as an accidental default.

## Common failures

- Connection refused: start the existing local inference server; do not download another model automatically.
- Unknown model: use the endpoint inventory, including its exact tag.
- Text instead of `tool_calls`: inspect the model template and server parser. Correcting that is a harness change, not an SFT gain.
- Output truncation: increase max_tokens as a separate recorded condition.
- Out of memory/slow responses: unload competing models, reduce context, or choose a smaller model. Do not silently change quantization between baseline and treatment.
- Import errors after package updates: recreate the tested locked environment rather than upgrading BFCL in place.

For official supported-model handlers, consult the pinned upstream README and CONTRIBUTING.md in context/upstream/. The generic local runner is the fastest starting route, not a claim of publisher-score reproduction.
