"""Phase A review sheet: one readable page for all authored companies, plus one full pack.

  python3 scripts/pack_sheet.py [--full uk_energy_supplier]

Writes data/phaseA/REVIEW_SHEET.md (all companies, short form) and
data/phaseA/full_<company_id>.md (one company in full: prompt, nodes, tools with checks,
policy, sample records). Reads only our own packs and phase A measurements.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "data"
OUT = DATA / "phaseA"


def load(entry: dict) -> dict | None:
    """Load the pack JSON referenced by a manifest entry."""
    p = REPO / entry["pack"] if entry.get("pack") else DATA / "companies" / entry["company_id"] / "pack.json"
    return json.loads(p.read_text()) if p.exists() else None


def check_text(c: dict) -> str:
    """Format a policy/outcome check specification into a readable string."""
    lhs = c.get("field") if c.get("on") == "record" else c.get("param")
    return f"{c.get('on')}.{lhs} {c.get('op')} {c.get('value')}"


def tool_line(t: dict) -> str:
    """Format a tool specification signature for the review sheet."""
    params = ", ".join(p["name"] + ("" if p.get("required", True) else "?") for p in t.get("params", []))
    checks = "; ".join(check_text(c) for c in t.get("checks", []))
    return f"| `{t['name']}` | {t['kind']} | {params} | {checks or '-'} |"


def short(entry: dict, pack: dict, static: dict, smoke: dict) -> str:
    """Render a concise summary section for a company pack."""
    a = pack["agent"]
    st = static.get(entry["company_id"], {})
    sm = smoke.get(entry["company_id"])
    lines = [f"## {pack['name']} (`{entry['company_id']}`, {entry['split']})", "",
             f"{pack['industry']}, {pack['region']}, {pack['currency']}. {pack['overview']}", "",
             f"Size: {len(pack['policy'])} rules, {len(pack['tools'])} tools, {len(a['nodes'])} nodes, "
             f"{len(pack['collections'])} collections. System prompt {len(a['system_prompt'])} chars; "
             f"router prompt {st.get('router_prompt_chars', '?')} chars; largest node "
             f"{max(len(n['instructions']) for n in a['nodes'].values())} chars. "
             f"Budget issues: {len(st.get('budget_issues', [])) if st else '?'}.", ""]
    if sm:
        lines += [f"Vanilla LFM3 smoke (first turn, {sm['router_calls']} router calls): topic called "
                  f"{sm['router_tool_pct']}%, prose without a topic {sm['router_prose_no_tool_pct']}%, "
                  f"router length cutoff {sm['router_length_cutoff_pct']}%, node length cutoff "
                  f"{sm['node_length_cutoff_pct']}%, router prompt median "
                  f"{(sm['router_prompt_tokens'] or {}).get('median')} tokens.", ""]
    lines += ["Topics: " + "; ".join(f"`{k}` ({v['description']})" for k, v in a["nodes"].items()), "",
              "Tools: " + ", ".join(f"`{t['name']}` ({t['kind']})" for t in pack["tools"]), "",
              "Rules: " + "; ".join(p["title"] for p in pack["policy"]), ""]
    return "\n".join(lines)


def full(pack: dict) -> str:
    """Render detailed policy, tool, and state schemas for a company pack."""
    a = pack["agent"]
    out = [f"# {pack['name']} (full pack)", "", f"{pack['industry']}, {pack['region']}, {pack['currency']}", "",
           pack["overview"], "", "## Company system prompt", "", f"> {a['system_prompt']}", "",
           f"({len(a['system_prompt'])} characters)", "", "## Topic nodes", ""]
    for k, n in a["nodes"].items():
        out += [f"### `{k}`{' (entry)' if k == a['entry_node'] else ''}", "", f"Router sees: {n['description']}", "",
                f"Tools: {', '.join(f'`{t}`' for t in n['tools'])}", "", f"Instructions ({len(n['instructions'])} chars):", "",
                n["instructions"], ""]
    out += ["## Tools", "", "| Tool | Kind | Params (? = optional) | Checks that refuse the call |", "|---|---|---|---|"]
    out += [tool_line(t) for t in pack["tools"]]
    out += ["", "## Policy rules (internal ids, never shown to the agent)", ""]
    out += [f"- **{p['id']} {p['title']}.** {p['text']}" for p in pack["policy"]]
    out += ["", "## Sample records", ""]
    for col, recs in pack["sample_records"].items():
        out += [f"### {col} ({len(recs)})", ""]
        out += [f"- `{rid}`: " + ", ".join(f"{k}={v}" for k, v in r.items() if k != pack['collections'][col]['id_field'])
                for rid, r in recs.items()]
        out.append("")
    return "\n".join(out)


def main() -> None:
    """CLI entrypoint to generate markdown review sheets for Phase A packs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", default="uk_energy_supplier")
    a = ap.parse_args()
    roster = json.loads((DATA / "companies" / "manifest.json").read_text())["companies"]
    static = json.loads((OUT / "static.json").read_text()) if (OUT / "static.json").exists() else {}
    smoke = json.loads((OUT / "smoke_report.json").read_text()) if (OUT / "smoke_report.json").exists() else {}
    parts = ["# Phase A review sheet", ""]
    for e in roster:
        p = load(e)
        parts.append(short(e, p, static, smoke) if p else f"## `{e['company_id']}`: not authored yet\n")
    (OUT / "REVIEW_SHEET.md").write_text("\n".join(parts))
    for e in roster:
        if e["company_id"] == a.full and (p := load(e)):
            (OUT / f"full_{a.full}.md").write_text(full(p))
    print(OUT / "REVIEW_SHEET.md")


if __name__ == "__main__":
    main()
