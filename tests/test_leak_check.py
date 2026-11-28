"""Synthetic unit tests for Step 8 leak_check (zero benchmark data touched)."""

from __future__ import annotations

import unittest

from sft import leak_check


def _rec(aid: str, sid: str, inst: str, user_txt: str, tools: list[str], base: str | None = None):
    att = {
        "attempt_id": aid,
        "scenario_id": sid,
        "tool_calls_detail": [{"name": t} for t in tools],
        "turns": [{"role": "user", "content": user_txt}, {"role": "assistant", "content": "Handled."}],
    }
    sc = {"scenario_id": sid, "instruction": inst}
    if base:
        sc["base_scenario_id"] = base
    return att, sc


class LeakCheckTests(unittest.TestCase):
    def test_catches_exact_13gram_minhash_paraphrase_toolseq_and_lineage(self):
        bench = [
            {
                "id": "b1",
                "instruction": "You are Alex Rivera calling because your express parcel order ORD-99123 arrived completely soaked in rainwater and you demand an immediate replacement shipment to Austin Texas.",
                "expected_actions": ["lookup_order", "verify_identity", "create_replacement_order"],
            },
            {
                "id": "b2",
                "instruction": "Ask the airline desk to move seat 14B on flight XY-404 from Tuesday morning to Thursday evening and confirm there is no fare difference.",
                "expected_actions": ["find_booking", "check_flight_seats", "change_flight_booking"],
            },
        ]
        recs = [
            # 1. Exact 13-word copied span
            _rec("a1", "s1", "Customer notes: your express parcel order ORD-55555 arrived completely soaked in rainwater and you demand an immediate replacement shipment.", "My parcel was soaked.", ["verify", "refund"]),
            # 2. Lineage descendant of s1 (completely different text, MUST still be dropped!)
            _rec("a2", "s1-h1", "Completely unrelated broadband speed question.", "My internet is slow.", ["get_account"], base="s1"),
            # 3. Paraphrased / swapped entity near-duplicate of b2
            _rec("a3", "s3", "Ask the airline desk to move seat 22C on flight AB-909 from Tuesday morning to Thursday evening and confirm there is no fare difference.", "Please move my seat on flight AB-909 from Tuesday morning to Thursday evening with no fare difference.", ["other_tool"]),
            # 4. Exact matching tool sequence of length >= 3
            _rec("a4", "s4", "Totally unrelated text about gardening.", "Hello there.", ["lookup_order", "verify_identity", "create_replacement_order"]),
            # 5. Clean independent hard negative
            _rec("a5", "s5", "You want to waive a £7.50 late payment fee on your October broadband bill after paying in full yesterday.", "Can you waive my October late fee?", ["find_account", "verify_account_holder", "waive_late_fee"]),
        ]
        rep = leak_check.check_leaks(recs, bench)
        self.assertEqual(rep["drop_attempt_ids"], ["a1", "a2", "a3", "a4"])
        self.assertEqual(rep["kept_attempt_ids"], ["a5"])
        self.assertEqual(rep["lineage_propagated_drops"], 1)
        # Ensure ZERO benchmark text leaks into the report JSON
        dumped = str(rep)
        self.assertNotIn("Alex Rivera", dumped)
        self.assertNotIn("rainwater", dumped)
        self.assertNotIn("XY-404", dumped)

    def test_load_benchmark_tasks_reads_yaml_and_json(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "sample.yaml").write_text(
                "tasks:\n  - id: t1\n    instruction: Sample YAML task instruction.\n    expected_actions: [a, b, c]\n"
            )
            (p / "sample.json").write_text('[{"id": "t2", "instruction": "Sample JSON task."}]')
            loaded = leak_check.load_benchmark_tasks(p)
            self.assertEqual(len(loaded), 2)
            self.assertEqual({t["id"] for t in loaded}, {"t1", "t2"})


if __name__ == "__main__":
    unittest.main()
