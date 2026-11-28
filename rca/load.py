"""RCA helpers: load CRM-Agent-Bench customer_support traces for several runs and grade them the harness way."""
import json, os, sys
from pathlib import Path
LAB = Path(os.environ.get("SLM_BENCHMARK_LAB") or (Path(__file__).resolve().parents[2] / "slm-benchmark-lab"))
H = LAB / 'third_party' / 'crm-agent-bench' / 'src'
sys.path.insert(0, str(H))
from harness.grading import compute_action_pass, compute_task_success  # noqa

R = LAB / 'runs' / 'crm-agent-bench'
RUNS = {
    'vanilla': '20261121T141326Z-lfm3-1.7b-glm-5.3-flash-max-judge',
    'deepseek': '20261122T042643Z-deepseek-v4.1-flash-glm-5.3-flash-max-judge',
    'deepseek_b': '20261121T211414Z-deepseek-v4.1-flash-glm-5.3-flash-max-judge',
    'phase2': '20261123T120728Z-lfm3-1.7b-phase2-lora-full',
    'e1': '20261124T084434Z-lfm3-1.7b-pilot-v2-epoch1',
    'e2': '20261124T100400Z-lfm3-1.7b-pilot-v2-epoch2',
    'v21_4co_e05': '20261126T012815Z-lfm3-1.7b-v2_1-4co-epoch0.5',
    'v21_4co_e1': '20261126T012815Z-lfm3-1.7b-v2_1-4co-epoch1',
    'v21_2co_e1': '20261126T060756Z-lfm3-1.7b-v2_1-2co-epoch1',
}


def grade(t):
    """Return strict task pass (True/False), or None when excluded as infra failure."""
    if t.get('error_kind') in ('grader_infrastructure', 'infrastructure'):
        return None
    ap = compute_action_pass(t['expected_actions'], t['actions_matched'])
    return bool(compute_task_success(error=t['error'], error_kind=t.get('error_kind'), action_pass=ap,
        state_passed=t['state_passed'], args_passed=t['args_passed'], response_passed=t['response_passed'],
        order_passed=t['order_passed'], collateral_passed=t.get('collateral_passed'), forbidden_passed=t.get('forbidden_passed')))


def fail_reasons(t):
    """List human-readable failure dimensions (error, actions, args, state, order, etc.)."""
    r = []
    if t.get('error'): r.append('error:' + (t.get('error_kind') or '?'))
    if not compute_action_pass(t['expected_actions'], t['actions_matched']): r.append('actions')
    for k in ('args', 'state', 'order', 'response', 'collateral', 'forbidden'):
        if t.get(k + '_passed') is False: r.append(k)
    return r


def load(name):
    """Load traces.json for a named run from RUNS indexed by task_id."""
    p = R / RUNS[name] / 'customer_support' / 'traces.json'
    return {t['task_id']: t for t in json.load(open(p))}
