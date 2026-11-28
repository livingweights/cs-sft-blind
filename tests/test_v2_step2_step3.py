"""Unit tests for Pilot v2 Step 2 gates/bounds and Step 3 trainer load-time contract guard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sft import train, v2_step2


class _DummyTok:
    bos_token_id = 1
    eos_token_id = 2

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return [10 + i for i, _ in enumerate(text.split())]


def _dummy_render(tok, call):
    r_ids = tok.encode(call["reasoning"])
    c_ids = r_ids + [99, 100, tok.eos_token_id]
    p_ids = [tok.bos_token_id, 5, 6, 7]
    return {
        "prompt_ids": p_ids,
        "completion_ids": c_ids,
        "prompt_text": "P",
        "completion_text": call["reasoning"] + "</think><tool_call></tool_call><|im_end|>",
        "checks": {"prefix": True, "gen_prompt": True, "terminator": True, "tokens": True, "bos": True, "mask": True},
    }


class V2Step2And3Tests(unittest.TestCase):
    def test_token_bounds_match_spec(self):
        # Router: max(150, min(vanilla + 1, 900)), upper 1600, hard 1699
        self.assertEqual(v2_step2.compute_token_bounds("router", 58)["lower"], 150)
        self.assertEqual(v2_step2.compute_token_bounds("router", 437)["lower"], 438)
        self.assertFalse(v2_step2.compute_token_bounds("router", 437)["budget_exception"])
        b_hi = v2_step2.compute_token_bounds("router", 1900)
        self.assertEqual(b_hi["lower"], 900)
        self.assertTrue(b_hi["budget_exception"])
        self.assertEqual(b_hi["target_upper"], 1600)
        self.assertEqual(b_hi["hard_upper"], 1699)

        # Node: max(200, min(vanilla + 1, 1200)), soft upper 2500
        self.assertEqual(v2_step2.compute_token_bounds("node", 80)["lower"], 200)
        self.assertEqual(v2_step2.compute_token_bounds("node", 500)["lower"], 501)
        b_nhi = v2_step2.compute_token_bounds("node", 3100)
        self.assertEqual(b_nhi["lower"], 1200)
        self.assertTrue(b_nhi["budget_exception"])
        self.assertEqual(b_nhi["target_upper"], 2500)

        # B1: Depth-scaled bounds grow with turns & in-turn tool outputs even when vanilla collapses
        b_r6 = v2_step2.compute_token_bounds("router", 100, user_turns=6, total_messages=12)
        self.assertEqual(b_r6["depth_floor"], 525)
        self.assertEqual(b_r6["lower"], 525)
        self.assertLessEqual(b_r6["guide_hi"], 1600)

        # uk_home_broadband-s041-a1-25 pattern: turn 6, 26 msgs, 7 tool results, vanilla=70
        b_n6 = v2_step2.compute_token_bounds("node", 70, user_turns=6, total_messages=26, in_turn_tools=7)
        self.assertGreaterEqual(b_n6["depth_floor"], 940)
        self.assertEqual(b_n6["lower"], b_n6["depth_floor"])
        self.assertLessEqual(b_n6["guide_hi"], 2500)

    def test_programmatic_gates_catch_defects_and_pass_clean_trace(self):
        tok = _DummyTok()
        router_row = {
            "row_id": "test-r1",
            "scenario_id": "uk_home_broadband-s001",
            "kind": "router",
            "node_name": None,
            "request": {
                "messages": [
                    {"role": "system", "content": "Router prompt"},
                    {"role": "user", "content": "Check my bill for HW-310759 please."},
                    {"role": "assistant", "content": "Please share your postcode and date of birth."},
                    {"role": "user", "content": "M20 2LJ and 1986-02-09."},
                ],
                "tools": [{"type": "function", "function": {"name": "billing_and_payments"}}],
            },
            "response": {"content": None, "tool_calls": [{"id": "c1", "name": "billing_and_payments", "arguments": {}}]},
        }
        ctx = v2_step2.extract_turn_context(router_row["request"])
        self.assertEqual(ctx["user_turns"], 2)
        bounds = v2_step2.compute_token_bounds("router", 10, user_turns=ctx["user_turns"], total_messages=ctx["total_messages"])
        self.assertEqual(bounds["lower"], 225)
        filler_body = " ".join(["candidate"] * 180)
        good = (
            "Role: Router. My only job is to pick 1 topic node with {}; I do not verify KYC or reply myself.\n"
            "1. Conversation state: Turn 1 asked to check a bill for HW-310759. The agent already asked for postcode and DOB, "
            "and has not yet checked the bill. Turn 2 supplies M20 2LJ and 1986-02-09.\n"
            f"- Comparing billing_and_payments vs account_and_verification: {filler_body}\n"
            "- Double-check against the tempting wrong route: sending this to account_and_verification would break the billing flow.\n"
            "2. Output type: Topic node call — billing_and_payments."
        )
        errs, m = v2_step2.check_programmatic_gates(
            reasoning=good, row=router_row, bounds=bounds,
            backend_tool_names={"get_account", "list_bills"},
            tok=tok, render_fn=_dummy_render, attempt_idx=0,
        )
        self.assertEqual(errs, [])
        self.assertGreaterEqual(m["r_tok"], 225)

        # Defect checks: backend DB tool leak + hindsight ID + policy code + forbidden tag
        bad = good + "\nI will call get_account for HW-999999 per P8 </think>"
        errs_bad, _ = v2_step2.check_programmatic_gates(
            reasoning=bad, row=router_row, bounds=bounds,
            backend_tool_names={"get_account", "list_bills"},
            tok=tok, render_fn=_dummy_render, attempt_idx=0,
        )
        joined = " | ".join(errs_bad)
        self.assertIn("backend DB tool", joined)
        self.assertIn("HW-999999", joined)
        self.assertIn("P8", joined)
        self.assertIn("forbidden chat/think/tool delimiter", joined)

        # B2 multi-turn node gate catches skipped tool outputs & missing prose-only output lock
        node_row = {
            "row_id": "test-n1",
            "scenario_id": "uk_home_broadband-s025",
            "kind": "node",
            "node_name": "billing_and_payments",
            "request": {
                "messages": [
                    {"role": "system", "content": "Node prompt"},
                    {"role": "user", "content": "I want to pay my October bill on HW-310761."},
                    {"role": "assistant", "content": "You are now verified as the account holder."},
                    {"role": "user", "content": "Yes, check the amount and let me pay."},
                    {"role": "assistant", "content": "", "tool_calls": [{"id": "t1", "function": {"name": "list_bills", "arguments": "{}"}}]},
                    {"role": "tool", "name": "list_bills", "content": '{"bill_id": "BL-88206", "amount_due": 37.0}'},
                ],
                "tools": [{"type": "function", "function": {"name": "pay_bill"}}],
            },
            "response": {"content": "Your October bill BL-88206 is £44.50 including the £7.50 late fee. Confirm?", "tool_calls": []},
        }
        n_bounds = v2_step2.compute_token_bounds("node", 10, user_turns=2, total_messages=6, in_turn_tools=1)
        lazy_node = (
            "1. Looks like we should reply to the customer now.\n"
            + " ".join(["details"] * 340) + "\n"
            "2. Reply to customer."
        )
        n_errs, _ = v2_step2.check_programmatic_gates(
            reasoning=lazy_node, row=node_row, bounds=n_bounds,
            backend_tool_names=set(), tok=tok, render_fn=_dummy_render, attempt_idx=0,
        )
        n_joined = " | ".join(n_errs)
        self.assertIn("Step 1 missing", n_joined)
        self.assertIn("Step 2 missing multi-turn recall", n_joined)
        self.assertIn("list_bills", n_joined)
        self.assertIn("Prose-only reply", n_joined)

        good_node = (
            "Role: Specialist Node (billing_and_payments). My job is to follow this node's rules and pick either a tool call or prose reply.\n"
            "1. Conversation state: Turn 1 asked to pay October bill HW-310761. Verification is already done. "
            "Turn 2 asked to check the amount; list_bills returned BL-88206 (£37.00). The agent has NOT yet stated the breakdown.\n"
            f"- Double-check before calling pay_bill: Have I already stated BL-88206 and got explicit yes? NO. {' '.join(['check'] * 290)}\n"
            "2. Output type: Prose-only reply (no tool call). State the full breakdown and ask for confirmation."
        )
        n_ok_errs, _ = v2_step2.check_programmatic_gates(
            reasoning=good_node, row=node_row, bounds=n_bounds,
            backend_tool_names=set(), tok=tok, render_fn=_dummy_render, attempt_idx=0,
        )
        self.assertEqual(n_ok_errs, [])

    def test_dynamic_record_id_regex_covers_new_companies(self):
        rx = v2_step2.build_record_id_regex()
        for sample_id in ("HW-310761", "BM-527614", "RM-4410275", "RD-540218", "MPC-104822"):
            self.assertIsNotNone(rx.search(sample_id), f"missed {sample_id}")

    def test_slice_shard_is_disjoint_and_exhaustive(self):
        items = [{"row_id": f"r{i}"} for i in range(17)]
        parts = [v2_step2.slice_shard(items, f"{k}/4") for k in range(4)]
        flat = [x["row_id"] for p in parts for x in p]
        self.assertEqual(len(flat), 17)
        self.assertEqual(set(flat), {f"r{i}" for i in range(17)})

    def test_train_load_rows_enforces_router_2047_cap(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rows.jsonl"
            ok_checks = {"prefix": True, "gen_prompt": True, "terminator": True, "tokens": True, "bos": True, "mask": True}
            rows = [
                {"row_id": "r-ok", "kind": "router", "prompt_ids": [1, 2], "completion_ids": [3] * 1500, "checks": ok_checks},
                {"row_id": "r-too-long", "kind": "router", "prompt_ids": [1, 2], "completion_ids": [3] * 2048, "checks": ok_checks},
                {"row_id": "n-long-ok", "kind": "node", "prompt_ids": [1, 2], "completion_ids": [3] * 2600, "checks": ok_checks},
            ]
            p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            kept, dropped = train.load_rows(p, max_seq_len=16384, max_router_completion=2047)
            self.assertEqual([r["row_id"] for r in kept], ["r-ok", "n-long-ok"])
            self.assertEqual(dropped, 1)


if __name__ == "__main__":
    unittest.main()
