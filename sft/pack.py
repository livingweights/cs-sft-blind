"""Company packs (PLAN.md steps 1 and 2).

A pack is a declarative JSON description of one fictional company. This module
validates it and turns it into what the harness needs at run time:

* a `ToolEnvironment` whose tools are real Python functions over the company's
  database, with type-hinted signatures so the harness builds the same kind of
  tool schemas it builds at test time;
* an agent YAML (system prompt, entry node, topic nodes and their tools) that
  the harness's own graph agent loads.

Pack layout (keys in order):
  company_id, name, industry, region, currency, overview
  policy:       [{id, title, text}]            internal ids, never shown to the agent
  agent:        {system_prompt, entry_node, nodes: {name: {description, instructions, tools: [tool names]}}}
  collections:  {name: {id_field, id_example, fields: {field: {type, enum?}}}}
  tools:        [tool spec, see TOOL_KINDS]
  sample_records: {collection: {record_id: record}}   realistic examples for scenario writers

Tool spec:
  {name, description, kind, collection, params: [{name, type, enum?, required}],
   key_param?, match?, checks?, set?, fields?, returns?}
  kind read    : look up one record by key_param
  kind search  : records whose fields equal params, via match {field: "$param"}
  kind update  : look up by key_param, run checks, apply set {field: literal or "$param"}
  kind create  : run checks on an optional parent ({collection, key_param}), insert a
                 record built from fields {field: literal or "$param"} with a new id
  checks       : [{on: "record"|"param", field|param, op, value, error, status_code}]
                 op in eq ne in not_in lt lte gt gte; value is a literal, "$param" or "@field".
                 A failed check returns {"error": ..., "status_code": 403|409|422} and changes nothing.

Faults (injected by scenarios only): a record may carry `_faults: {tool_name: mode}`
with mode "timeout_not_committed" or "timeout_committed". The first call of that
tool on that record returns a timeout error; with timeout_committed the change
is applied anyway. Fields starting with "_" are never shown in tool results.
"""

from __future__ import annotations

import copy
import os
import threading
import inspect
import json
import re
from pathlib import Path
from typing import Any, Literal

import yaml

from sft.common import DATA

from harness.tools.environment import ToolEnvironment  # noqa: E402  (harness mechanism)

TOOL_KINDS = {"read", "search", "update", "create"}
PARAM_TYPES = {"string": str, "integer": int, "number": float, "boolean": bool}
OPS = {"eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte"}
BUSINESS_CODES = {403, 409, 422}
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,48}$")
TIMEOUT_ERROR = "Request timed out before a response was received. The change may or may not have been applied."
VALID_FAULT_MODES = ("timeout_not_committed", "timeout_committed")


def pack_dir(company_id: str) -> Path:
    """Return the data/companies/<company_id> directory path for a company pack."""
    return DATA / "companies" / company_id


# --------------------------------------------------------------------------- validation


def validate_pack(pack: dict) -> list[str]:
    """Return a list of concrete problems (empty when the pack is usable)."""
    errs: list[str] = []
    for key in ("company_id", "name", "industry", "region", "currency", "overview", "policy", "agent", "collections", "tools", "sample_records"):
        if key not in pack:
            errs.append(f"missing top-level key '{key}'")
    if errs:
        return errs
    if not NAME_RE.match(pack["company_id"]):
        errs.append("company_id must be lowercase snake_case")
    for key, lo, hi in (("policy", 12, 24), ("tools", 9, 16), ("collections", 3, 6)):
        if not lo <= len(pack[key]) <= hi:
            errs.append(f"{key} must have {lo}-{hi} entries, has {len(pack[key])}")
    pids = [p.get("id") for p in pack["policy"]]
    if len(set(pids)) != len(pids) or not all(pids):
        errs.append("policy ids must be unique and non-empty")
    for p in pack["policy"]:
        if not p.get("text"):
            errs.append(f"policy {p.get('id')} has no text")

    cols = pack["collections"]
    for cname, c in cols.items():
        if not NAME_RE.match(cname):
            errs.append(f"collection name '{cname}' must be snake_case")
        if c.get("id_field") not in c.get("fields", {}):
            errs.append(f"collection '{cname}': id_field must be one of its fields")
        for fname, f in c.get("fields", {}).items():
            if f.get("type") not in PARAM_TYPES and f.get("type") not in ("array", "object"):
                errs.append(f"{cname}.{fname}: unknown type {f.get('type')!r}")

    tools = {t.get("name"): t for t in pack["tools"]}
    if len(tools) != len(pack["tools"]):
        errs.append("tool names must be unique")
    for t in pack["tools"]:
        errs += [f"tool {t.get('name')}: {e}" for e in _validate_tool(t, cols)]

    agent = pack["agent"]
    nodes = agent.get("nodes", {})
    if not agent.get("system_prompt"):
        errs.append("agent.system_prompt is empty")
    if agent.get("entry_node") not in nodes:
        errs.append("agent.entry_node must be one of the nodes")
    if not 3 <= len(nodes) <= 8:
        errs.append("agent must have 3 to 8 topic nodes")
    used = set()
    for nname, n in nodes.items():
        if not NAME_RE.match(nname) or nname.startswith("_"):
            errs.append(f"node name '{nname}' must be snake_case and not start with _")
        if not n.get("description") or not n.get("instructions"):
            errs.append(f"node '{nname}' needs description and instructions")
        for tn in n.get("tools", []):
            if tn not in tools:
                errs.append(f"node '{nname}' references unknown tool '{tn}'")
            used.add(tn)
    for tn in tools:
        if tn not in used:
            errs.append(f"tool '{tn}' is not attached to any node")
    if re.search(r"\b[A-Z]\d+(\.\d+)?\b", agent.get("system_prompt", "")):
        errs.append("agent.system_prompt must not cite internal policy ids")

    for cname, recs in pack["sample_records"].items():
        if cname not in cols:
            errs.append(f"sample_records: unknown collection '{cname}'")
            continue
        for rid, rec in recs.items():
            unknown = set(rec) - set(cols[cname]["fields"]) - {"_faults"}
            if unknown:
                errs.append(f"sample {cname}/{rid}: unknown fields {sorted(unknown)}")
            if rec.get(cols[cname]["id_field"]) != rid:
                errs.append(f"sample {cname}/{rid}: id_field value must equal the record key")
    return errs


# Pilot v2 prompt budget (SCALE_PLAN.md stage 1b). Kept separate from validate_pack so the
# v1 pilot packs under data/companies/ still load; every new pack must pass both.
SYSTEM_PROMPT_CHARS = (370, 600)
NODE_INSTRUCTION_MAX_CHARS = 3600
NODE_DESCRIPTION_MAX_CHARS = 160
NODE_PROMPT_TOTAL_MAX_CHARS = 19000


def prompt_budget_issues(pack: dict) -> list[str]:
    """Problems that would bring back the v1 long-prompt failure (empty when within budget)."""
    errs: list[str] = []
    agent = pack.get("agent") or {}
    sp = agent.get("system_prompt") or ""
    lo, hi = SYSTEM_PROMPT_CHARS
    if not lo <= len(sp) <= hi:
        errs.append(f"agent.system_prompt must be {lo}-{hi} characters (one short company-wide paragraph, "
                    f"no policy rules), has {len(sp)}")
    total = 0
    for nname, n in (agent.get("nodes") or {}).items():
        ins, desc = n.get("instructions") or "", n.get("description") or ""
        total += len(ins)
        if len(ins) > NODE_INSTRUCTION_MAX_CHARS:
            errs.append(f"node '{nname}' instructions must be at most {NODE_INSTRUCTION_MAX_CHARS} characters, has {len(ins)}")
        if len(desc) > NODE_DESCRIPTION_MAX_CHARS:
            errs.append(f"node '{nname}' description must be at most {NODE_DESCRIPTION_MAX_CHARS} characters, has {len(desc)}")
    if total > NODE_PROMPT_TOTAL_MAX_CHARS:
        errs.append(f"node instructions total must be at most {NODE_PROMPT_TOTAL_MAX_CHARS} characters, has {total}")
    return errs


def _validate_tool(t: dict, cols: dict) -> list[str]:
    errs = []
    if not NAME_RE.match(t.get("name", "")):
        errs.append("name must be snake_case")
    if t.get("kind") not in TOOL_KINDS:
        return errs + [f"kind must be one of {sorted(TOOL_KINDS)}"]
    if not t.get("description"):
        errs.append("description is empty")
    col = cols.get(t.get("collection"))
    if col is None:
        return errs + [f"unknown collection {t.get('collection')!r}"]
    params = {p.get("name"): p for p in t.get("params", [])}
    for p in t.get("params", []):
        if p.get("type") not in PARAM_TYPES:
            errs.append(f"param {p.get('name')}: type must be one of {sorted(PARAM_TYPES)}")
        if "enum" in p and (not isinstance(p["enum"], list) or not p["enum"]):
            errs.append(f"param {p.get('name')}: enum must be a non-empty list")
    if t["kind"] in ("read", "update") and t.get("key_param") not in params:
        errs.append("key_param must name one of the params")
    if t["kind"] == "search":
        for f, v in (t.get("match") or {}).items():
            if f not in col["fields"]:
                errs.append(f"match field '{f}' not in collection")
            if not (isinstance(v, str) and v.startswith("$") and v[1:] in params):
                errs.append(f"match value for '{f}' must be $<param>")
        if not t.get("match"):
            errs.append("search needs match")
    if t["kind"] == "update" and not t.get("set"):
        errs.append("update needs set")
    for block in ("set", "fields"):
        for f, v in (t.get(block) or {}).items():
            if f not in col["fields"]:
                errs.append(f"{block} field '{f}' not in collection")
            if isinstance(v, str) and v.startswith("$") and v[1:] not in params:
                errs.append(f"{block} value {v} names an unknown param")
    parent = t.get("parent")
    if parent:
        pcol = cols.get(parent.get("collection"))
        if pcol is None:
            errs.append("parent.collection unknown")
        kp = parent.get("key_param")
        if kp not in params and not (t["kind"] in ("read", "update") and kp in col["fields"]):
            errs.append("parent.key_param must name one of the params or collection fields")
    ret = t.get("returns")
    if ret is not None:
        if not isinstance(ret, list) or not all(isinstance(f, str) for f in ret):
            errs.append("returns must be a list of field names")
        else:
            bad_ret = [f for f in ret if f not in col["fields"]]
            if bad_ret:
                errs.append(f"returns references unknown field(s) {bad_ret}")
    for c in t.get("checks") or []:
        if c.get("op") not in OPS:
            errs.append(f"check op {c.get('op')!r} unknown")
        if c.get("status_code") not in BUSINESS_CODES:
            errs.append("check status_code must be 403, 409 or 422")
        if not c.get("error"):
            errs.append("check needs an error message")
        on = c.get("on", "record")
        if on not in ("record", "param", "parent"):
            errs.append(f"check on {on!r} must be 'record', 'param' or 'parent'")
        if on == "param" and c.get("param") not in params:
            errs.append(f"check param {c.get('param')!r} unknown")
        if on == "record" and not c.get("field"):
            errs.append("record check needs field")
        if on == "parent":
            if not parent:
                errs.append("parent check requires parent on tool")
            if not c.get("field"):
                errs.append("parent check needs field")
        v = c.get("value")
        if isinstance(v, str) and v.startswith("$") and v[1:] not in params:
            errs.append(f"check value {v} names an unknown param")
    return errs


# --------------------------------------------------------------------------- runtime


def _visible(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if not k.startswith("_")}


AT_EXPR_RE = re.compile(r"^@([A-Za-z_]\w*)\s*([+-])\s*(\d+(?:\.\d+)?)$")


def _resolve(value: Any, params: dict, record: dict | None, parent: dict | None = None) -> Any:
    if isinstance(value, str) and value.startswith("$"):
        return params.get(value[1:])
    if isinstance(value, str) and value.startswith("@"):
        m = AT_EXPR_RE.match(value)
        if m:
            fname = m.group(1)
            src = record if (record is not None and fname in record) else parent
            if src is None:
                return None
            base = src.get(fname)
            if not isinstance(base, (int, float)) or isinstance(base, bool):
                return None
            delta = float(m.group(3)) if "." in m.group(3) else int(m.group(3))
            res = base + delta if m.group(2) == "+" else base - delta
            return round(res, 2) if isinstance(res, float) else res
        fname = value[1:]
        if record is not None and fname in record:
            return record.get(fname)
        if parent is not None:
            return parent.get(fname)
        return None
    return value


def _compare(op: str, left: Any, right: Any) -> bool:
    try:
        if op == "eq":
            return left == right
        if op == "ne":
            return left != right
        if op == "in":
            return left in (right or [])
        if op == "not_in":
            return left not in (right or [])
        if left is None or right is None:
            return False
        return {"lt": left < right, "lte": left <= right, "gt": left > right, "gte": left >= right}[op]
    except TypeError:
        return False


class SynthEnv(ToolEnvironment):
    """Stateful tool environment for one company pack."""

    def __init__(self, pack: dict, initial_state: dict | None = None) -> None:
        self.pack = pack
        super().__init__(initial_state)
        self._counters: dict[str, int] = {}

    def default_state(self) -> dict[str, Any]:
        """Return empty initial dicts for all collections defined in the company pack."""
        return {name: {} for name in self.pack["collections"]}

    def register_tools(self, registry) -> None:
        """Create typed wrapper functions for each pack tool spec and register them with harness."""
        for spec in self.pack["tools"]:
            registry.register(self._make_tool(spec), name=spec["name"], description=spec["description"])

    # Each tool becomes a function with a real signature: the harness derives
    # its JSON schema from type hints, exactly as for the benchmark's own tools.
    def _make_tool(self, spec: dict):
        env = self

        def tool(**kwargs):
            return env._run(spec, kwargs)

        params, annotations = [], {}
        for p in spec.get("params", []):
            py = PARAM_TYPES[p["type"]]
            if p.get("enum"):
                py = Literal[tuple(p["enum"])]  # type: ignore[misc]
            default = inspect.Parameter.empty if p.get("required", True) else None
            params.append(inspect.Parameter(p["name"], inspect.Parameter.KEYWORD_ONLY, default=default))
            annotations[p["name"]] = py
        tool.__signature__ = inspect.Signature(params)
        tool.__annotations__ = annotations
        tool.__name__ = spec["name"]
        return tool

    def _err(self, msg: str, code: int | None = None) -> dict:
        out = {"error": msg}
        if code is not None:
            out["status_code"] = code
        return out

    def _lookup_parent(self, spec: dict, args: dict, record: dict | None = None) -> tuple[dict | None, dict | None]:
        par = spec.get("parent")
        if not par:
            return None, None
        kp = par["key_param"]
        key = args.get(kp)
        if key in (None, "") and record is not None:
            key = record.get(kp)
        parent = self.data.get(par["collection"], {}).get(str(key))
        if parent is None:
            return None, self._err("No matching record found for that ID", 404)
        return parent, None

    def _run_check(self, c: dict, args: dict, record: dict | None, parent: dict | None, col_fields: set[str]) -> dict | None:
        on = c.get("on", "record")
        if on == "param":
            left = args.get(c["param"])
        elif on == "parent":
            left = (parent or {}).get(c["field"])
        else:
            f = c["field"]
            if record is not None and (f in record or f in col_fields or parent is None):
                left = record.get(f)
            else:
                left = (parent or {}).get(f)
        if not _compare(c["op"], left, _resolve(c.get("value"), args, record, parent)):
            return self._err(c["error"], c["status_code"])
        return None

    def _run(self, spec: dict, args: dict) -> dict | list:
        col_name = spec["collection"]
        col = self.data.setdefault(col_name, {})
        col_fields = set(self.pack["collections"][col_name]["fields"])
        entity = col_name.rstrip("s").replace("_", " ")
        param_defs = {p["name"]: p for p in spec.get("params", [])}
        for p in spec.get("params", []):
            if p.get("required", True) and args.get(p["name"]) in (None, ""):
                return self._err(f"Missing required parameter: {p['name']}", 422)
            if p.get("enum") and args.get(p["name"]) is not None and args[p["name"]] not in p["enum"]:
                return self._err(f"Invalid value for {p['name']}", 422)

        kind = spec["kind"]
        if kind == "search":
            parent, perr = self._lookup_parent(spec, args)
            if perr:
                return perr
            pre_checks, row_checks = [], []
            for c in spec.get("checks") or []:
                on = c.get("on", "record")
                if on == "parent" or (on == "param" and not (isinstance(c.get("value"), str) and c["value"].startswith("@"))) or (
                    on == "record" and parent is not None and c["field"] not in col_fields
                ):
                    pre_checks.append(c)
                else:
                    row_checks.append(c)
            for c in pre_checks:
                err = self._run_check(c, args, None, parent, col_fields)
                if err:
                    return err
            active_match = []
            for f, v in spec["match"].items():
                if isinstance(v, str) and v.startswith("$"):
                    pdef = param_defs.get(v[1:])
                    if pdef and not pdef.get("required", True) and args.get(v[1:]) in (None, ""):
                        continue
                active_match.append((f, _resolve(v, args, None, parent)))
            if not active_match:
                return self._err("Provide at least one search parameter", 422)
            matched = [r for r in col.values() if all(r.get(f) == val for f, val in active_match)]
            for r in matched:
                for c in row_checks:
                    err = self._run_check(c, args, r, parent, col_fields)
                    if err:
                        return err
            hits = [self._project(spec, r) for r in matched]
            return {"results": hits, "count": len(hits)}

        record = None
        parent = None
        if kind in ("read", "update"):
            record = col.get(str(args.get(spec["key_param"])))
            if record is None:
                return self._err(f"No {entity} found with that ID", 404)
            parent, perr = self._lookup_parent(spec, args, record)
            if perr:
                return perr
        elif kind == "create":
            parent, perr = self._lookup_parent(spec, args)
            if perr:
                return perr
            record = parent

        check_fields = set() if kind == "create" else col_fields
        for c in spec.get("checks") or []:
            err = self._run_check(c, args, record, parent, check_fields)
            if err:
                return err

        if kind == "read":
            return self._project(spec, record)

        fault = None
        if record is not None:
            faults = record.get("_faults")
            if isinstance(faults, dict):
                fault = faults.pop(spec["name"], None)
        if fault == "timeout_not_committed":
            return self._err(TIMEOUT_ERROR)

        if kind == "update":
            for f, v in spec["set"].items():
                record[f] = _resolve(v, args, record, parent)
            result = self._project(spec, record)
        else:  # create
            new = {f: _resolve(v, args, record, parent) for f, v in (spec.get("fields") or {}).items()}
            id_field = self.pack["collections"][col_name]["id_field"]
            new_id = self._next_id(col_name)
            new[id_field] = new_id
            col[new_id] = new
            result = self._project(spec, new)
        if fault == "timeout_committed":
            return self._err(TIMEOUT_ERROR)
        return result

    def _project(self, spec: dict, record: dict) -> dict:
        vis = _visible(record)
        keep = spec.get("returns")
        return {k: vis[k] for k in keep if k in vis} if keep else vis

    def _next_id(self, col_name: str) -> str:
        example = self.pack["collections"][col_name].get("id_example", "REF-100001")
        prefix = re.match(r"^[A-Za-z]*[-_]?", example).group(0) or "REF-"
        n = self._counters.get(col_name, 0) + 1
        while True:
            candidate = f"{prefix}{900000 + n}"
            if candidate not in self.data[col_name]:
                break
            n += 1
        self._counters[col_name] = n
        return candidate


def write_agent_yaml(pack: dict, out_dir: Path | None = None) -> Path:
    """Write the harness agent YAML atomically (parallel workers build agents concurrently)."""
    agent = pack["agent"]
    cfg = {
        "system_prompt": agent["system_prompt"],
        "entry_node": agent["entry_node"],
        "nodes": {
            name: {
                "description": n["description"],
                "instructions": n["instructions"],
                "tools": [{"name": t} for t in n["tools"]],
            }
            for name, n in agent["nodes"].items()
        },
    }
    path = (out_dir or pack_dir(pack["company_id"])) / "agent.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, width=1000)
    if not (path.exists() and path.read_text() == text):
        tmp = path.with_name(f".agent.{os.getpid()}.{threading.get_ident()}.yaml")
        tmp.write_text(text)
        os.replace(tmp, path)
    return path


def build_agent(pack: dict, initial_state: dict, llm, yaml_dir: Path | None = None) -> tuple[Any, SynthEnv]:
    """Harness graph agent wired to this company's tools and the given model client."""
    import harness.graph_cli as graph_cli

    env = SynthEnv(pack, initial_state=copy.deepcopy(initial_state))
    path = write_agent_yaml(pack, yaml_dir)
    original = graph_cli._create_llm_client
    graph_cli._create_llm_client = lambda: llm
    try:
        agent = graph_cli._create_graph_agent(str(path), environment=env)
    finally:
        graph_cli._create_llm_client = original
    return agent, env


def load_pack(company_id: str) -> dict:
    """Load pack.json for the given company_id."""
    return json.loads((pack_dir(company_id) / "pack.json").read_text())
