"""Unit tests for Pilot v2 Step 1 pack shortening, request rebuilding, and router parsing."""

from __future__ import annotations

import unittest

from sft import pack as packmod, v2_step1


class V2Step1Tests(unittest.TestCase):
    def test_v2_packs_validate_and_match_short_prompt_target(self):
        for cid in ("uk_home_broadband", "in_mobile_telecom"):
            orig = packmod.load_pack(cid)
            v2 = v2_step1.build_v2_pack(orig)
            self.assertEqual(packmod.validate_pack(v2), [])
            sp = v2["agent"]["system_prompt"]
            self.assertGreaterEqual(len(sp), 370)
            self.assertLessEqual(len(sp), 560)
            # Tool schemas, collections, node names & descriptions must stay untouched
            self.assertEqual(orig["tools"], v2["tools"])
            self.assertEqual(orig["collections"], v2["collections"])
            self.assertEqual(orig["agent"]["entry_node"], v2["agent"]["entry_node"])
            self.assertEqual(set(orig["agent"]["nodes"]), set(v2["agent"]["nodes"]))
            for nn, n in orig["agent"]["nodes"].items():
                self.assertEqual(n["tools"], v2["agent"]["nodes"][nn]["tools"])
                self.assertEqual(n["description"], v2["agent"]["nodes"][nn]["description"])

    def test_rebuild_request_for_v2_updates_router_and_node_prompts(self):
        orig = packmod.load_pack("uk_home_broadband")
        v2 = v2_step1.build_v2_pack(orig)

        router_call = {
            "kind": "router",
            "request": {
                "messages": [
                    {"role": "system", "content": "OLD ROUTER SYSTEM"},
                    {"role": "user", "content": "Check my bill"},
                ],
                "tools": [{"type": "function", "function": {"name": "billing_and_payments"}}],
                "max_tokens": 2048,
            },
        }
        v2_router_req, node_name = v2_step1.rebuild_request_for_v2(router_call, v2)
        self.assertIsNone(node_name)
        self.assertEqual(v2_router_req["max_tokens"], 2048)
        self.assertIn(v2["agent"]["system_prompt"], v2_router_req["messages"][0]["content"])
        self.assertIn("TOOL USAGE PROTOCOL", v2_router_req["messages"][0]["content"])

        node_call = {
            "kind": "node",
            "request": {
                "messages": [
                    {"role": "system", "content": "OLD GLOBAL\n\n## Current Topic: plans_and_addons\nOLD INSTR"},
                    {"role": "user", "content": "What plans do you have?"},
                ],
                "tools": [],
                "max_tokens": 16384,
            },
        }
        v2_node_req, node_name = v2_step1.rebuild_request_for_v2(node_call, v2)
        self.assertEqual(node_name, "plans_and_addons")
        self.assertEqual(v2_node_req["max_tokens"], 16384)
        self.assertIn("## Current Topic: plans_and_addons", v2_node_req["messages"][0]["content"])
        self.assertIn("full_fibre_300", v2_node_req["messages"][0]["content"])

    def test_parse_router_decision_mirrors_graph_agent(self):
        nodes = ["account_and_verification", "billing_and_payments", "plans_and_addons"]
        self.assertEqual(
            v2_step1.parse_router_decision([{"name": "billing_and_payments", "arguments": {}}], "", nodes, nodes[0]),
            {"parsed_topic": "billing_and_payments", "routed_via": "tool_call"},
        )
        self.assertEqual(
            v2_step1.parse_router_decision([], '{"topic": "plans_and_addons"}', nodes, nodes[0]),
            {"parsed_topic": "plans_and_addons", "routed_via": "text_json"},
        )
        self.assertEqual(
            v2_step1.parse_router_decision([], "Hi! Please verify your DOB.", nodes, nodes[0]),
            {"parsed_topic": "account_and_verification", "routed_via": "entry_node_fallback"},
        )
        self.assertEqual(
            v2_step1.parse_router_decision([{"name": "_out_of_scope", "arguments": {}}], "", nodes, nodes[0]),
            {"parsed_topic": "_out_of_scope", "routed_via": "refusal_tool"},
        )


if __name__ == "__main__":
    unittest.main()
