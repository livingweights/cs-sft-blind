"""E6: router-only eval on each benchmark task's first customer message (temp 0)."""
import json, os, sys, asyncio
from pathlib import Path
import httpx
RCA_DIR = Path(__file__).resolve().parent
LAB = Path(os.environ.get("SLM_BENCHMARK_LAB") or (RCA_DIR.parents[1] / "slm-benchmark-lab"))
sys.path.insert(0, str(RCA_DIR))
import load as L
PREF={'escalation':'escalation','triage':'triage','delegation':'delegation','churn':'churn','specialist routing':'specialist_routing','specialist_routing':'specialist_routing','case submission':'case_submission','case_submission':'case_submission'}


def _load_eval_inputs():
    with open(RCA_DIR / 'runs/E1_vanilla/calls.jsonl') as fh:
        tmpl = next(json.loads(l) for l in fh if json.loads(l)['kind']=='router' and sum(m['role']=='user' for m in json.loads(l)['messages'])==1)
    sysmsg = [m for m in tmpl['messages'] if m['role']=='system']
    # rebuild tool list from the recorded request is not stored; use names -> empty-param functions with descriptions from config
    import yaml
    _ = yaml.safe_load(open(LAB / 'third_party/crm-agent-bench/src/agents/customer_support.yaml'))
    return sysmsg, L.load('vanilla'), json.load(open(RCA_DIR / 'router_tools.json'))


async def main(url, out):
    """Evaluate router accuracy, prose-stop rate, and completion lengths against a live vLLM endpoint."""
    sysmsg, V, tools = _load_eval_inputs()
    sem = asyncio.Semaphore(16); res = {}
    async with httpx.AsyncClient(timeout=300) as cl:
        async def one(tid, x):
            first = next(tr['content'] for tr in x['turns'] if tr['role']=='user')
            body = {"model": "LiquidAI/LFM3-1.7B", "messages": sysmsg + [{"role": "user", "content": first}],
                    "tools": tools, "temperature": 0, "max_tokens": 2048}
            async with sem:
                r = (await cl.post(url + '/chat/completions', json=body)).json()
            ch = r['choices'][0]; tc = ch['message'].get('tool_calls') or []
            res[tid] = {'pick': tc[0]['function']['name'] if tc else ('LENGTH' if ch['finish_reason']=='length' else 'PROSE'),
                        'tokens': r['usage']['completion_tokens']}
        await asyncio.gather(*(one(t, x) for t, x in V.items()))
    json.dump(res, open(out, 'w'), indent=0)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
