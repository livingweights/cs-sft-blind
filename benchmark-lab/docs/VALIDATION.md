# Setup validation, 2026-11-19

- Local inventory and model ID verified through Ollama's OpenAI-compatible endpoint.
- Python 3.11.15, bfcl-eval 2025.12.17, pinned SDKs and sentence-transformers 5.1.2 import successfully. `uv pip check` reports all 133 installed packages compatible.
- Doctor, dry-run, BFCL CLI and custom registered-handler entry points executed successfully.
- A real three-case simple_python smoke run generated native tool calls and was scored by the unchanged packaged BFCL evaluator: 3/3 correct. This is an integration test, not a model-quality baseline or full V4 result.
- Successful artifacts: `runs/20261119T175600Z-smoke-ec058e/`; manifest, config, package freeze, data hashes, logs, predictions and scores retained.
- Earlier run `runs/20261119T175511Z-smoke-70222b/` scored 1/3 because the adapter omitted `underscore_to_dot=True` while BFCL converted dotted names for OpenAI-compatible calls. Raw results showed the model returned the provided underscored names with correct arguments. Enabling BFCL's intended matching flag fixed this integration issue; no scorer or model weights changed. The earlier run is retained and must not be treated as a model baseline or training gain.
- requirements.lock.txt records the final compatible environment. The early import failure came from loose transitive dependencies, corrected with explicit pins in requirements.in.

No training, private enterprise simulator, multi-turn baseline, full V4 run or publisher-score reproduction completed. New model weights were not downloaded. Initial SFT target selection remains open.
