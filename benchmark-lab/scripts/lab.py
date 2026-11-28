#!/usr/bin/env python3
"""Run the pinned BFCL evaluator with a local OpenAI-compatible FC model."""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version, distributions
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    'smoke': ['simple_python'],
    'single-turn': ['simple_python', 'multiple', 'parallel', 'irrelevance'],
    'non-live': ['simple_python', 'simple_java', 'simple_javascript', 'multiple', 'parallel',
                 'parallel_multiple', 'irrelevance'],
    'live': ['live_simple', 'live_multiple', 'live_parallel', 'live_parallel_multiple',
             'live_irrelevance', 'live_relevance'],
    'multi-turn': ['multi_turn_base', 'multi_turn_miss_func', 'multi_turn_miss_param',
                   'multi_turn_long_context'],
    # Agentic memory runs locally (kv / vector / rec_sum backends). Web search is excluded:
    # it calls SerpAPI, an external service that needs a key.
    'memory': ['memory_kv', 'memory_vector', 'memory_rec_sum'],
}
SMOKE_IDS = {'simple_python': ['simple_python_0', 'simple_python_1', 'simple_python_2']}


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    if urlparse(cfg['base_url']).hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('This runner is for local endpoints; use a loopback base_url.')
    if cfg.get('mode') != 'fc':
        raise ValueError('Only native FC mode is implemented; prompt mode needs a separate condition.')
    if not cfg['model'] or cfg['max_tokens'] < 1 or cfg['timeout'] <= 0:
        raise ValueError('Invalid model/token/timeout configuration.')
    if version('bfcl-eval') != '2025.12.17':
        raise ValueError('Restore the pinned bfcl-eval==2025.12.17 environment.')
    return cfg


def doctor(cfg, probe=False):
    key = os.getenv(cfg.get('api_key_env', 'BFCL_LOCAL_API_KEY'), 'local-no-secret')
    req = Request(cfg['base_url'].rstrip('/') + '/models', headers={'Authorization': 'Bearer ' + key})
    with urlopen(req, timeout=10) as response:
        models = json.load(response)
    ids = [x['id'] for x in models.get('data', [])]
    print(json.dumps({'python': platform.python_version(), 'architecture': platform.machine(),
                      'bfcl': version('bfcl-eval'), 'endpoint': cfg['base_url'],
                      'configured_model': cfg['model'], 'available_models': ids}, indent=2))
    if cfg['model'] not in ids:
        raise ValueError('Configured model is not in endpoint inventory.')
    if probe:
        from openai import OpenAI
        client = OpenAI(base_url=cfg['base_url'], api_key=key, timeout=cfg['timeout'], max_retries=0)
        result = client.chat.completions.create(
            model=cfg['model'], temperature=cfg['temperature'], max_tokens=cfg['max_tokens'],
            messages=[{'role': 'user', 'content': 'Use lookup_customer to find customer Acme.'}],
            tools=[{'type': 'function', 'function': {'name': 'lookup_customer',
                   'description': 'Look up a customer by name.', 'parameters': {
                       'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']}}}])
        calls = result.choices[0].message.tool_calls
        print('Tool contract probe:', json.dumps([x.model_dump() for x in calls] if calls else []))
        if not calls or calls[0].function.name != 'lookup_customer':
            raise ValueError('Endpoint did not return the expected native tool call.')
        if json.loads(calls[0].function.arguments).get('name', '').lower() != 'acme':
            raise ValueError('Tool argument probe failed.')
        print('Tool contract probe passed (not a benchmark score).')


def worker(config_path, args):
    cfg = load_config(config_path)
    # BFCL_PROJECT_ROOT is set before imports so all package output stays in this run.
    from bfcl_eval.constants.model_config import MODEL_CONFIG_MAPPING, ModelConfig
    from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler

    class LocalHandler(OpenAICompletionsHandler):
        def _build_client_kwargs(self):
            return {'base_url': cfg['base_url'],
                    'api_key': os.getenv(cfg.get('api_key_env', 'BFCL_LOCAL_API_KEY'), 'local-no-secret'),
                    'timeout': cfg['timeout'], 'max_retries': 0}

        def _query_FC(self, inference_data):
            messages = inference_data['message']
            tools = inference_data['tools']
            inference_data['inference_input_log'] = {'message': repr(messages), 'tools': tools}
            params = {'messages': messages, 'model': self.model_name,
                      'temperature': self.temperature, 'max_tokens': cfg['max_tokens']}
            if tools:
                params['tools'] = tools
            return self.generate_with_backoff(**params)

    MODEL_CONFIG_MAPPING['local-lab-FC'] = ModelConfig(
        model_name=cfg['model'], display_name=cfg['model'] + ' (local lab FC)',
        url=cfg['base_url'], org='local-experiment', license='see-model-card',
        model_handler=LocalHandler, is_fc_model=True, underscore_to_dot=True)
    from bfcl_eval.__main__ import cli
    cli(args=args)


def run(cfg, suite, dry_run, threads=1):
    categories = ','.join(SUITES[suite])
    generation = ['generate', '--model', 'local-lab-FC', '--test-category', categories,
                  '--num-threads', str(threads), '--temperature', str(cfg['temperature']), '--include-input-log']
    evaluation = ['evaluate', '--model', 'local-lab-FC', '--test-category', categories]
    if suite == 'smoke':
        generation += ['--run-ids']
        evaluation += ['--partial-eval']
    if dry_run:
        print(json.dumps({'config': cfg, 'suite': suite, 'generation': generation,
                          'evaluation': evaluation, 'ids': SMOKE_IDS if suite == 'smoke' else 'full categories',
                          'scope': 'Partial BFCL categories; never a full V4 overall score'}, indent=2))
        return
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + suite + '-' + uuid.uuid4().hex[:6]
    dest = ROOT / 'runs' / run_id
    dest.mkdir(parents=True, exist_ok=False)
    config_path = dest / 'config.json'
    config_path.write_text(json.dumps(cfg, indent=2) + '\n')
    if suite == 'smoke':
        (dest / 'test_case_ids_to_generate.json').write_text(json.dumps(SMOKE_IDS, indent=2))
    import bfcl_eval
    data = Path(bfcl_eval.__file__).parent / 'data'
    hashes = {str(p.relative_to(data)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(data.rglob('*')) if p.is_file()}
    manifest = {'run_id': run_id, 'status': 'running', 'suite': suite, 'categories': SUITES[suite],
                'partial': suite == 'smoke', 'full_v4': False, 'num_threads': threads, 'python': platform.python_version(),
                'platform': platform.platform(), 'bfcl_version': version('bfcl-eval'),
                'dataset_hashes': hashes, 'generation_args': generation, 'evaluation_args': evaluation,
                'adapter': 'BFCL OpenAICompletionsHandler; local endpoint; underscore_to_dot=True; explicit max_tokens',
                'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    manifest_path = dest / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    (dest / 'requirements.freeze.txt').write_text(
        '\n'.join(sorted(f'{d.metadata["Name"]}=={d.version}' for d in distributions())) + '\n')
    env = dict(os.environ, BFCL_PROJECT_ROOT=str(dest))
    # No .env is copied into a run; the local handler ignores unrelated cloud credentials.
    print('Run directory:', dest, flush=True)
    try:
        with (dest / 'run.log').open('w') as log:
            for args in (generation, evaluation):
                command = [sys.executable, str(Path(__file__).resolve()), '_worker', str(config_path), *args]
                process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in process.stdout:
                    print(line, end='', flush=True)
                    log.write(line)
                    log.flush()
                code = process.wait()
                if code:
                    raise RuntimeError(f'{args[0]} failed with exit code {code}; see {dest}/run.log')
        manifest['status'] = 'processes-completed-inspect-outputs'
    except BaseException as exc:
        manifest['status'] = 'failed'
        manifest['error'] = str(exc)
        raise
    finally:
        manifest['finished_at'] = datetime.now(timezone.utc).isoformat()
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')
    print('Inspect raw results and per-category scores in', dest)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == '_worker':
        worker(sys.argv[2], sys.argv[3:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['doctor', 'run'])
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/local.json')
    parser.add_argument('--suite', choices=list(SUITES), default='smoke')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--threads', type=int, default=1, help='Concurrent requests; throughput only.')
    args = parser.parse_args()
    cfg = load_config(args.config)
    if args.command == 'doctor':
        doctor(cfg, args.probe)
    else:
        run(cfg, args.suite, args.dry_run, args.threads)


if __name__ == '__main__':
    main()
