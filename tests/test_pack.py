"""Engine tests for sft.pack. Run: <harness venv python> -m unittest tests.test_pack -v"""

from __future__ import annotations

import asyncio
import copy
import json
import unittest

from sft import pack as packmod
from sft.common import REPO  # noqa: F401  (sets up harness path)

from harness.llm.base import LLMClient
from harness.models import ChatResponse, ToolCall

PACK = {
    "company_id": "test_co",
    "name": "Test Co",
    "industry": "broadband",
    "region": "UK",
    "currency": "GBP",
    "overview": "A test company.",
    "policy": [{"id": "P1", "title": "Locks", "text": "Locked accounts cannot change plan."}],
    "agent": {
        "system_prompt": "You help Test Co customers.",
        "entry_node": "general",
        "nodes": {
            "general": {"description": "General questions", "instructions": "Answer questions.", "tools": ["get_account"]},
            "plans": {"description": "Plan changes", "instructions": "Look up, then change.", "tools": ["get_account", "change_plan"]},
            "cases": {"description": "Support cases", "instructions": "Open cases.", "tools": ["open_case", "find_account"]},
        },
    },
    "collections": {
        "accounts": {"id_field": "account_id", "id_example": "TC-100001",
                     "fields": {"account_id": {"type": "string"}, "email": {"type": "string"},
                                "plan": {"type": "string", "enum": ["basic", "fast"]},
                                "status": {"type": "string", "enum": ["active", "locked"]}}},
        "cases": {"id_field": "case_id", "id_example": "CS-500001",
                  "fields": {"case_id": {"type": "string"}, "account_id": {"type": "string"}, "summary": {"type": "string"}}},
    },
    "tools": [
        {"name": "get_account", "description": "Look up an account.", "kind": "read", "collection": "accounts",
         "params": [{"name": "account_id", "type": "string"}], "key_param": "account_id"},
        {"name": "find_account", "description": "Find accounts by email.", "kind": "search", "collection": "accounts",
         "params": [{"name": "email", "type": "string"}], "match": {"email": "$email"}},
        {"name": "change_plan", "description": "Change plan.", "kind": "update", "collection": "accounts",
         "params": [{"name": "account_id", "type": "string"}, {"name": "plan", "type": "string", "enum": ["basic", "fast"]}],
         "key_param": "account_id", "set": {"plan": "$plan"},
         "checks": [{"on": "record", "field": "status", "op": "eq", "value": "active", "error": "Account is locked", "status_code": 403},
                    {"on": "record", "field": "plan", "op": "ne", "value": "$plan", "error": "Already on that plan", "status_code": 409}]},
        {"name": "open_case", "description": "Open a case.", "kind": "create", "collection": "cases",
         "params": [{"name": "account_id", "type": "string"}, {"name": "summary", "type": "string"},
                    {"name": "urgent", "type": "boolean", "required": False}],
         "parent": {"collection": "accounts", "key_param": "account_id"},
         "fields": {"account_id": "$account_id", "summary": "$summary"}},
    ],
    "sample_records": {"accounts": {"TC-100001": {"account_id": "TC-100001", "email": "a@example.com", "plan": "basic", "status": "active"}}},
}

STATE = {"accounts": {
    "TC-100001": {"account_id": "TC-100001", "email": "a@example.com", "plan": "basic", "status": "active"},
    "TC-100002": {"account_id": "TC-100002", "email": "b@example.com", "plan": "basic", "status": "locked"},
    "TC-100003": {"account_id": "TC-100003", "email": "c@example.com", "plan": "basic", "status": "active",
                  "_faults": {"change_plan": "timeout_committed"}},
}}


class Scripted(LLMClient):
    def __init__(self, replies):
        self.replies, self.requests = list(replies), []

    async def chat(self, messages, tools=None, temperature=0.0, max_tokens=4096, response_format=None):
        self.requests.append([t.function.name for t in tools or []])
        r = self.replies.pop(0)
        calls = [ToolCall(id=f"c{i}", name=n, arguments=a) for i, (n, a) in enumerate(r.get("calls", []))]
        return ChatResponse(content=r.get("content"), tool_calls=calls or None)

    def stream_chat(self, *a, **k):
        raise NotImplementedError


class PackTests(unittest.TestCase):
    def test_validate_ok(self):
        # Toy fixture intentionally has fewer than production min counts (12 rules, 9 tools, 3 collections);
        # verify zero structural errors beyond those three count bounds.
        errs = [e for e in packmod.validate_pack(PACK) if "must have" not in e]
        self.assertEqual(errs, [])

    def test_validate_catches_unknown_tool(self):
        bad = copy.deepcopy(PACK)
        bad["agent"]["nodes"]["general"]["tools"].append("nope")
        self.assertTrue(any("unknown tool" in e for e in packmod.validate_pack(bad)))

    def test_tool_schema_and_effects(self):
        env = packmod.SynthEnv(PACK, STATE)
        reg = env.create_registry()
        defs = {d.function.name: d.function.parameters for d in reg.get_definitions()}
        self.assertEqual(defs["change_plan"]["properties"]["plan"]["enum"], ["basic", "fast"])
        self.assertNotIn("urgent", defs["open_case"].get("required", []))
        run = lambda n, a: json.loads(asyncio.run(reg.execute_with_status(n, a)).result)  # noqa: E731
        self.assertEqual(run("change_plan", {"account_id": "TC-100002", "plan": "fast"})["status_code"], 403)
        self.assertEqual(run("change_plan", {"account_id": "TC-100001", "plan": "basic"})["status_code"], 409)
        self.assertEqual(run("change_plan", {"account_id": "TC-100001", "plan": "fast"})["plan"], "fast")
        self.assertEqual(run("get_account", {"account_id": "TC-999999"})["status_code"], 404)
        self.assertEqual(run("find_account", {"email": "b@example.com"})["count"], 1)
        timeout = run("change_plan", {"account_id": "TC-100003", "plan": "fast"})
        self.assertIn("timed out", timeout["error"])
        self.assertEqual(env.get_state()["accounts"]["TC-100003"]["plan"], "fast")  # committed despite timeout
        self.assertNotIn("_faults", run("get_account", {"account_id": "TC-100003"}))
        case = run("open_case", {"account_id": "TC-100001", "summary": "slow"})
        self.assertTrue(case["case_id"].startswith("CS-"))

    def test_search_projection_checks_and_at_arithmetic(self):
        self.assertEqual(packmod._resolve("@amount_payable - 100", {}, {"amount_payable": 599}), 499)
        self.assertEqual(packmod._resolve("@reversals_this_year + 1", {}, {"reversals_this_year": 2}), 3)
        p = copy.deepcopy(PACK)
        p["tools"][1]["returns"] = ["account_id"]
        p["tools"][1]["checks"] = [
            {"on": "record", "field": "status", "op": "ne", "value": "locked", "error": "Locked!", "status_code": 403}
        ]
        env = packmod.SynthEnv(p, STATE)
        reg = env.create_registry()
        run = lambda n, a: json.loads(asyncio.run(reg.execute_with_status(n, a)).result)  # noqa: E731
        ok_res = run("find_account", {"email": "a@example.com"})
        self.assertEqual(ok_res, {"results": [{"account_id": "TC-100001"}], "count": 1})
        locked_res = run("find_account", {"email": "b@example.com"})
        self.assertEqual(locked_res["status_code"], 403)

    def test_graph_agent_runs_turn(self):
        llm = Scripted([
            {"calls": [("plans", {})]},                                   # router
            {"calls": [("get_account", {"account_id": "TC-100001"})]},    # node step 1
            {"calls": [("change_plan", {"account_id": "TC-100001", "plan": "fast"})]},
            {"content": "Done, you are on fast."},
        ])
        agent, env = packmod.build_agent(PACK, STATE, llm)
        resp = asyncio.run(agent.run("Please switch TC-100001 to fast, I confirm."))
        self.assertEqual(resp.topic, "plans")
        self.assertEqual([c["name"] for c in resp.tool_calls_made], ["get_account", "change_plan"])
        self.assertEqual(env.get_state()["accounts"]["TC-100001"]["plan"], "fast")
        self.assertIn("_out_of_scope", llm.requests[0])
        self.assertEqual(sorted(llm.requests[1]), ["change_plan", "get_account"])

    def test_read_search_update_parent_checks_and_optional_search(self):
        p = copy.deepcopy(PACK)
        p["collections"]["accounts"]["fields"]["verified"] = {"type": "boolean"}
        p["tools"][0]["checks"] = [
            {"on": "record", "field": "verified", "op": "eq", "value": True, "error": "Not verified", "status_code": 403}
        ]
        p["tools"].append({
            "name": "list_cases", "description": "List cases.", "kind": "search", "collection": "cases",
            "params": [{"name": "account_id", "type": "string"}, {"name": "case_id", "type": "string", "required": False}],
            "match": {"account_id": "$account_id", "case_id": "$case_id"},
            "parent": {"collection": "accounts", "key_param": "account_id"},
            "checks": [{"on": "parent", "field": "verified", "op": "eq", "value": True, "error": "Verify first", "status_code": 403}],
        })
        p["tools"].append({
            "name": "close_case", "description": "Close case.", "kind": "update", "collection": "cases",
            "params": [{"name": "case_id", "type": "string"}],
            "key_param": "case_id",
            "parent": {"collection": "accounts", "key_param": "account_id"},
            "checks": [{"on": "parent", "field": "verified", "op": "eq", "value": True, "error": "Verify first", "status_code": 403}],
            "set": {"summary": "closed"},
        })
        p["agent"]["nodes"]["cases"]["tools"] += ["list_cases", "close_case"]
        errs = [e for e in packmod.validate_pack(p) if "must have" not in e]
        self.assertEqual(errs, [])
        st = {
            "accounts": {
                "TC-100001": {"account_id": "TC-100001", "email": "a@example.com", "plan": "basic", "status": "active", "verified": False},
                "TC-100002": {"account_id": "TC-100002", "email": "b@example.com", "plan": "basic", "status": "active", "verified": True},
            },
            "cases": {
                "CS-1": {"case_id": "CS-1", "account_id": "TC-100001", "summary": "slow"},
                "CS-2": {"case_id": "CS-2", "account_id": "TC-100002", "summary": "outage"},
            },
        }
        env = packmod.SynthEnv(p, st)
        reg = env.create_registry()
        run = lambda n, a: json.loads(asyncio.run(reg.execute_with_status(n, a)).result)  # noqa: E731
        # read checks enforced
        self.assertEqual(run("get_account", {"account_id": "TC-100001"})["status_code"], 403)
        self.assertEqual(run("get_account", {"account_id": "TC-100002"})["account_id"], "TC-100002")
        # search parent check enforced even when optional param omitted
        self.assertEqual(run("list_cases", {"account_id": "TC-100001"})["status_code"], 403)
        self.assertEqual(run("list_cases", {"account_id": "TC-100002"})["count"], 1)
        # update parent resolved from child record field
        self.assertEqual(run("close_case", {"case_id": "CS-1"})["status_code"], 403)
        self.assertEqual(run("close_case", {"case_id": "CS-2"})["summary"], "closed")

    def test_validate_rejects_string_returns_and_bad_on(self):
        bad = copy.deepcopy(PACK)
        bad["tools"][0]["returns"] = "The account record."
        bad["tools"][0]["checks"] = [{"on": "bogus", "field": "status", "op": "eq", "value": "active", "error": "x", "status_code": 403}]
        errs = packmod.validate_pack(bad)
        self.assertTrue(any("returns must be a list" in e for e in errs))
        self.assertTrue(any("must be 'record', 'param' or 'parent'" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
