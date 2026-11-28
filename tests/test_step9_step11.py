"""Unit tests for Step 9 student_filter floor logic and Step 11 train ordering/masking."""

from __future__ import annotations

import asyncio
import types
import unittest

from sft import student_filter, train


class Step9And11Tests(unittest.TestCase):
    def test_step9_floor_filter_restores_starved_groups(self):
        scenarios = [
            {"scenario_id": f"c1-s{i}", "company_id": "c1", "task_id": "t1" if i <= 4 else "t2",
             "outcome_id": "o1" if i <= 4 else "o2", "difficulty": 1 if i <= 4 else 3}
            for i in range(1, 9)
        ]
        # Suppose vanilla LFM3 passes ALL 4 of L1/t1/o1, and fails all 4 of L3/t2/o2
        results = {
            f"c1-s{i}": {"success": i <= 4, "error": None}
            for i in range(1, 9)
        }
        rep = student_filter.apply_floor_filter(
            scenarios, results, min_keep_fraction_per_level=0.25, min_keep_per_task=2, min_keep_per_outcome=1, seed=0
        )
        # All 4 L3 failed -> kept; t1 floor=2 restores 2 of the 4 passed L1 scenarios
        self.assertEqual(rep["vanilla_passed"], 4)
        self.assertEqual(rep["restored_by_floor"], 2)
        self.assertEqual(rep["kept_count"], 6)
        self.assertEqual(rep["dropped_count"], 2)
        self.assertEqual(rep["by_difficulty"]["1"]["kept"], 2)
        self.assertEqual(rep["by_difficulty"]["3"]["kept"], 4)

    def test_step11_curriculum_and_shuffled_ordering_and_loss_mask(self):
        rows = [
            {"row_id": f"r{i}", "difficulty": d, "prompt_ids": [1, 2, 3], "completion_ids": [4, 5], "checks": {"ok": True}}
            for i, d in enumerate([3, 1, 5, 2, 1, 4, 2, 3])
        ]
        curr = train.order_epoch_rows(rows, "curriculum", seed=7, epoch=0)
        self.assertEqual([r["difficulty"] for r in curr], [1, 1, 2, 2, 3, 3, 4, 5])
        shuf = train.order_epoch_rows(rows, "shuffled", seed=7, epoch=0)
        self.assertEqual(len(shuf), len(rows))
        self.assertNotEqual([r["difficulty"] for r in shuf], [1, 1, 2, 2, 3, 3, 4, 5])

        ex = train.build_example(rows[0])
        self.assertEqual(ex["input_ids"], [1, 2, 3, 4, 5])
        self.assertEqual(ex["labels"], [-100, -100, -100, 4, 5])

    def test_step9_timeout_and_worker_defaults(self):
        self.assertEqual(student_filter.USER_STEP_TIMEOUT_SECONDS, 300)
        self.assertEqual(student_filter.DEFAULT_WORKERS, 4)

    def test_step9_call_recorder_captures_reasoning_and_kind(self):
        class _FakeCompletions:
            async def create(self, **kwargs):
                is_router = any(t["function"]["name"] == "_unsafe" for t in kwargs.get("tools") or [])
                if is_router:
                    msg = types.SimpleNamespace(
                        content=None,
                        reasoning_content="Customer asks about billing; route to billing.",
                        tool_calls=[
                            types.SimpleNamespace(
                                id="call_1",
                                function=types.SimpleNamespace(name="billing", arguments="{}"),
                            )
                        ],
                    )
                else:
                    msg = types.SimpleNamespace(
                        content="Sure, let me check your invoice.",
                        model_extra={"reasoning": "Need to verify account first."},
                        tool_calls=None,
                    )
                usage = types.SimpleNamespace(
                    prompt_tokens=100,
                    completion_tokens=25,
                    completion_tokens_details=types.SimpleNamespace(reasoning_tokens=12),
                )
                return types.SimpleNamespace(
                    choices=[types.SimpleNamespace(message=msg, finish_reason="stop")],
                    usage=usage,
                )

        fake_student = types.SimpleNamespace(
            _client=types.SimpleNamespace(chat=types.SimpleNamespace(completions=_FakeCompletions()))
        )
        calls = student_filter.install_call_recorder(fake_student)

        async def _run():
            await fake_student._client.chat.completions.create(
                messages=[{"role": "user", "content": "Check my bill"}],
                tools=[{"type": "function", "function": {"name": "_unsafe"}},
                       {"type": "function", "function": {"name": "billing"}}],
            )
            await fake_student._client.chat.completions.create(
                messages=[{"role": "user", "content": "Check my bill"}],
                tools=[{"type": "function", "function": {"name": "get_invoice"}}],
            )

        asyncio.run(_run())
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["kind"], "router")
        self.assertEqual(calls[0]["reasoning"], "Customer asks about billing; route to billing.")
        self.assertEqual(calls[0]["tool_calls"], [{"name": "billing", "arguments": {}}])
        self.assertEqual(calls[0]["usage"]["reasoning_tokens"], 12)
        self.assertEqual(calls[1]["kind"], "node")
        self.assertEqual(calls[1]["reasoning"], "Need to verify account first.")
        self.assertEqual(calls[1]["content"], "Sure, let me check your invoice.")
        self.assertEqual(calls[1]["tool_calls"], [])


if __name__ == "__main__":
    unittest.main()
