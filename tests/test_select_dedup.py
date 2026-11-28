"""Unit tests for Step 6 selection (sft.select) and Step 7 deduplication (sft.dedup)."""

from __future__ import annotations

import copy
import unittest

from sft import dedup, select


def _make_att(aid: str, sid: str, tools: list[str], user_text: str, reply_text: str, accepted: bool = True, exec_ok: bool = True) -> dict:
    return {
        "attempt_id": aid,
        "scenario_id": sid,
        "teacher": "jl:deepseek-v4.1-flash-1017",
        "accepted": accepted,
        "execution": {"success": exec_ok},
        "n_agent_turns": 1,
        "format_retries": 0,
        "tool_calls_detail": [{"name": t} for t in tools],
        "turns": [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply_text}],
    }


def _make_sc(sid: str, cid: str = "co1", tid: str = "pay_bill", oid: str = "paid", diff: int = 2, base: str | None = None) -> dict:
    sc = {"scenario_id": sid, "company_id": cid, "task_id": tid, "outcome_id": oid,
          "difficulty": diff, "expected_actions": ["verify", "pay"]}
    if base:
        sc["base_scenario_id"] = base
    return sc


class SelectAndDedupTests(unittest.TestCase):
    def test_select_prefers_fewer_extra_calls_then_shorter_and_keeps_distinct_path(self):
        sc = {"s1": _make_sc("s1")}
        a1 = _make_att("s1-a1", "s1", ["verify", "pay"], "pay bill", "Done, your bill is paid.")
        a2 = _make_att("s1-a2", "s1", ["verify", "pay"], "pay bill", "Done, your bill is paid and here is a very long extra explanation.")
        a3 = _make_att("s1-a3", "s1", ["find", "verify", "pay"], "pay bill", "Done.")
        kept, report = select.select_attempts([a2, a3, a1], sc)
        self.assertEqual([a["attempt_id"] for a in kept], ["s1-a1", "s1-a3"])
        self.assertEqual(report["scenarios_keeping_two_paths"], 1)
        self.assertIsNotNone(report["reply_lengths"]["selected"]["reply_median_chars"])

    def test_dedup_exact_and_placeholder_minhash_and_action_preserving(self):
        u1 = "Hi my account HW-310781 postcode M20 6TB email a@example.com bill £45.00 due 2026-11-10 please pay with card ending 5521."
        u2 = "Hi my account HW-999111 postcode SW1 1AA email b@example.org bill £99.50 due 2026-12-20 please pay with card ending 1234."
        r1 = "I have verified your account HW-310781 and paid £45.00 using card ending 5521 today."
        r2 = "I have verified your account HW-999111 and paid £99.50 using card ending 1234 today."
        # Identical after placeholder normalization + same path -> exact_dup
        rec1 = (_make_att("s1-a1", "s1", ["verify", "pay"], u1, r1), _make_sc("s1"))
        rec2 = (_make_att("s2-a1", "s2", ["verify", "pay"], u2, r2), _make_sc("s2"))
        # Same text after placeholder normalization BUT different outcome/tools -> MUST BE KEPT!
        rec3 = (_make_att("s3-a1", "s3", ["verify", "refuse"], u2, r2 + " Wait, actually refused due to lock."),
                _make_sc("s3", oid="locked"))
        kept, rep = dedup.deduplicate([rec1, rec2, rec3])
        self.assertEqual(rep["counts"]["exact_dup"], 1)
        self.assertEqual(sorted(a["attempt_id"] for a, _ in kept), ["s1-a1", "s3-a1"])

    def test_dedup_minhash_and_ladder_and_path_caps(self):
        recs = []
        base = "Please cancel my broadband plan immediately because I am moving abroad next week and do not need home internet anymore."
        for i in range(6):
            # distinct texts so they pass stages 1-3, same path -> hit max_per_path=2
            txt = f"Unique opening {i} topic {i*17}: " + (" ".join(f"word{i}_{j}" for j in range(25)))
            recs.append((_make_att(f"s{i}-a1", f"s{i}", ["verify", "cancel"], txt, f"Reply {i}: " + " ".join(f"ans{i}_{j}" for j in range(15))),
                         _make_sc(f"s{i}", diff=2, base="famA" if i < 4 else None)))
        kept, rep = dedup.deduplicate(recs, max_per_path=4, max_per_ladder=2)
        self.assertEqual(rep["counts"]["ladder_cap"], 2)
        self.assertEqual(len(kept), 4)

        # Near-duplicate (change 2 words out of 22) should be caught by stage 2 MinHash
        a_base = _make_att("n1-a1", "n1", ["verify", "cancel"], base, "Your broadband plan is now cancelled with zero early termination fee.")
        a_near = _make_att("n2-a1", "n2", ["verify", "cancel"], base.replace("moving abroad", "leaving country"),
                           "Your broadband plan is now cancelled with zero early termination fee.")
        kept2, rep2 = dedup.deduplicate([(a_base, _make_sc("n1")), (a_near, _make_sc("n2"))], jaccard_threshold=0.65)
        self.assertEqual(len(kept2), 1)
        self.assertEqual(rep2["counts"]["minhash_dup"], 1)


if __name__ == "__main__":
    unittest.main()
