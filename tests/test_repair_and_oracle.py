"""Unit tests for Step 6 turn-k replay helpers and Step 4 oracle quality guards."""

from __future__ import annotations

import asyncio
import unittest

from sft import generate, tasks as taskmod
from harness.models import ChatMessage, Role


class _DummyLiveSim:
    def __init__(self, tail: list[str]):
        self._tail = list(tail)
        self._messages: list[ChatMessage] = []

    def reset(self, instruction: str) -> None:
        self._messages = [ChatMessage(role=Role.SYSTEM, content=instruction)]

    async def step(self, agent_message: str) -> str:
        self._messages.append(ChatMessage(role=Role.USER, content=agent_message))
        ans = self._tail.pop(0)
        self._messages.append(ChatMessage(role=Role.ASSISTANT, content=ans))
        return ans


class RepairAndOracleTests(unittest.TestCase):
    def test_earliest_failing_turn_and_prefix_extraction(self):
        calls = [
            {"kind": "router", "response": {"content": None, "tool_calls": [{"id": "r0", "name": "billing", "arguments": {}}]}},
            {"kind": "node", "response": {"content": "Please verify.", "tool_calls": []}},
            {"kind": "router", "response": {"content": None, "tool_calls": [{"id": "r1", "name": "billing", "arguments": {}}]}},
            {"kind": "node", "response": {"content": None, "tool_calls": [{"id": "t1", "name": "get_account", "arguments": {}}]}},
            {"kind": "node", "response": {"content": "Bad reply here.", "tool_calls": []}},
        ]
        turns = [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Please verify."},
            {"role": "user", "content": "DOB 1990-01-01"},
            {"role": "assistant", "content": "Bad reply here."},
        ]
        # Step 1 -> turn 0; step 2 or 3 -> turn 1
        self.assertEqual(generate._earliest_failing_turn(calls, {"issues": [{"step": 1}]}), 0)
        self.assertEqual(generate._earliest_failing_turn(calls, {"issues": [{"step": 3}, {"step": 2}]}), 1)
        p_calls, p_users = generate._prefix_before_turn(calls, turns, 1)
        self.assertEqual(len(p_calls), 2)
        self.assertEqual(p_users, ["Hi", "DOB 1990-01-01"])

    def test_replay_then_live_user_sim_syncs_message_history(self):
        live = _DummyLiveSim(["Thanks, that fixes it!", "###STOP###"])
        sim = generate.ReplayThenLiveUserSim(["Opening message", "Second user turn"], live)
        sim.reset("Customer instruction")
        m0 = asyncio.run(sim.step(""))
        m1 = asyncio.run(sim.step("Agent reply 0"))
        m2 = asyncio.run(sim.step("Repaired agent reply 1"))
        self.assertEqual([m0, m1, m2], ["Opening message", "Second user turn", "Thanks, that fixes it!"])
        self.assertEqual(
            [(m.role, m.content) for m in live._messages],
            [
                (Role.SYSTEM, "Customer instruction"),
                (Role.USER, "Begin the conversation as the user described in your instruction."),
                (Role.ASSISTANT, "Opening message"),
                (Role.USER, "Agent reply 0"),
                (Role.ASSISTANT, "Second user turn"),
                (Role.USER, "Repaired agent reply 1"),
                (Role.ASSISTANT, "Thanks, that fixes it!"),
            ],
        )

    def test_oracle_rejects_negative_semantic_and_stop_phrase(self):
        from tests.test_pack import PACK, STATE

        sc = {
            "scenario_id": "t-1",
            "instruction": 'Ask for plan. Exit condition: once answered, say something like "Fine. Thanks." and stop.',
            "initial_state": STATE,
            "reference_calls": [{"name": "get_account", "arguments": {"account_id": "TC-100001"}}],
            "expected_actions": ["get_account"],
            "expected_state": {},
            "expected_response_semantic": ["States the current plan.", "Does not promise a discount."],
        }
        probs = taskmod.oracle(PACK, sc)
        self.assertTrue(any("standalone negative criterion" in p for p in probs), probs)
        self.assertTrue(any("closing phrase" in p for p in probs), probs)

    def test_jl_client_retries_none_or_empty_choices(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        calls = {"n": 0}
        good_resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok", tool_calls=None), finish_reason="stop")], usage=None)

        async def fake_create(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return SimpleNamespace(choices=None)
            if calls["n"] == 2:
                return SimpleNamespace(choices=[])
            return good_resp

        # Patch OpenAIClient before calling jl_client so guarded_create wraps fake_create
        with patch.object(generate, "secret", return_value="test-key"), \
             patch("sft.generate.OpenAIClient") as mock_cls, \
             patch.object(generate.asyncio, "sleep", return_value=None):
            inst = SimpleNamespace(_client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create))))
            mock_cls.return_value = inst
            c = generate.jl_client("glm-5.3-flash", "max", max_retries=4)
            resp = asyncio.run(c._client.chat.completions.create(model="glm-5.3-flash", messages=[]))
            self.assertIs(resp, good_resp)
            self.assertEqual(calls["n"], 3)

    def test_author_and_scenario_prompts_encode_timeout_and_policy_grounding(self):
        from sft import author

        self.assertIn("inform the customer of the delay", author.AUTHOR_PROMPT)
        self.assertIn("never use canned boilerplate", author.AUTHOR_PROMPT)
        self.assertIn("inform the customer of the delay", author.REVIEW_PROMPT)
        self.assertIn("explicit rule in the company's written policy", taskmod.SCENARIO_PROMPT)
        self.assertIn("NEVER grade unstated expectations", taskmod.SCENARIO_PROMPT)
        self.assertIn("explicit rule in the company's written policy", taskmod.HARDER_PROMPT)

    def test_judge_prompt_includes_system_prompt_and_hidden_history_rule(self):
        self.assertIn("{system_prompt}", generate.JUDGE_PROMPT)
        self.assertIn("Tool calls and tool results from EARLIER customer turns are NOT visible", generate.JUDGE_PROMPT)

    def test_response_only_exec_fail_helper(self):
        ex_resp_only = {
            "success": False, "error": None, "action_pass": True, "state": True,
            "args": True, "order": True, "forbidden": True, "collateral": True, "response": False,
        }
        self.assertTrue(generate._is_response_only_exec_fail(ex_resp_only))
        ex_tool_fail = {**ex_resp_only, "action_pass": False}
        self.assertFalse(generate._is_response_only_exec_fail(ex_tool_fail))

    def test_oracle_validates_faults_schema_and_execution(self):
        import copy
        from tests.test_pack import PACK, STATE

        clean_state = copy.deepcopy(STATE)
        clean_state["accounts"]["TC-100003"].pop("_faults", None)

        # Invalid _faults shapes (int, nested dict, list) must be rejected cleanly
        for bad_faults in ({"change_plan": 1}, {"change_plan": {"type": "timeout", "count": 1}}, ["change_plan"]):
            st = copy.deepcopy(clean_state)
            st["accounts"]["TC-100001"]["_faults"] = bad_faults
            sc = {
                "scenario_id": "t-fault-bad",
                "instruction": "Change plan to fast.",
                "initial_state": st,
                "reference_calls": [{"name": "change_plan", "arguments": {"account_id": "TC-100001", "plan": "fast"}}],
                "expected_actions": ["change_plan"],
                "expected_state": {"accounts": {"TC-100001": {"plan": "fast"}}},
                "knobs": {"tool_failure": True},
            }
            probs = taskmod.oracle(PACK, sc)
            self.assertTrue(any("_faults" in p for p in probs), f"Expected _faults error for {bad_faults}, got {probs}")

        # Active tool_failure knob with no _faults declared must be rejected
        sc_missing = {
            "scenario_id": "t-fault-missing",
            "instruction": "Change plan to fast.",
            "initial_state": copy.deepcopy(clean_state),
            "reference_calls": [{"name": "change_plan", "arguments": {"account_id": "TC-100001", "plan": "fast"}}],
            "expected_actions": ["change_plan"],
            "expected_state": {"accounts": {"TC-100001": {"plan": "fast"}}},
            "knobs": {"tool_failure": True},
        }
        probs_missing = taskmod.oracle(PACK, sc_missing)
        self.assertTrue(any("tool_failure knob is active" in p for p in probs_missing), probs_missing)

        # Valid timeout_not_committed that triggers once and recovers on retry passes oracle
        st_ok = copy.deepcopy(clean_state)
        st_ok["accounts"]["TC-100001"]["_faults"] = {"change_plan": "timeout_not_committed"}
        sc_ok = {
            "scenario_id": "t-fault-ok",
            "instruction": "Change plan to fast.",
            "initial_state": st_ok,
            "reference_calls": [
                {"name": "change_plan", "arguments": {"account_id": "TC-100001", "plan": "fast"}},
                {"name": "change_plan", "arguments": {"account_id": "TC-100001", "plan": "fast"}},
            ],
            "expected_actions": ["change_plan", "change_plan"],
            "expected_state": {"accounts": {"TC-100001": {"plan": "fast"}}},
            "knobs": {"tool_failure": True},
        }
        self.assertEqual(taskmod.oracle(PACK, sc_ok), [])

    def test_select_harder_jobs_balances_across_knobs(self):
        from collections import Counter
        from sft import pilot

        cands = [
            ({"scenario_id": f"co-s{i:03d}", "difficulty": 2 + (i % 3)}, list(pilot.LADDER_KNOBS))
            for i in range(40)
        ]
        jobs = pilot.select_harder_jobs(cands, limit=40)
        counts = Counter(knob for _, knob in jobs)
        self.assertEqual(len(jobs), 40)
        self.assertEqual(set(counts.keys()), set(pilot.LADDER_KNOBS))
        for k in pilot.LADDER_KNOBS:
            self.assertEqual(counts[k], 10, counts)


if __name__ == "__main__":
    unittest.main()
