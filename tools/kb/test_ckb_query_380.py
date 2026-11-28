# -*- coding: utf-8 -*-
"""W-25c CKB 查询 API 回归（轮 380）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import ckb_query as q  # noqa: E402


class CkbQueryTests(unittest.TestCase):
    def test_card_capability(self):
        result = q.card_capability("beriev_be4")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["capability_level"], "L1")
        self.assertEqual(result["evidence_grade"], "A")
        self.assertEqual(result["card"]["card_id"], "beriev_be4")
        self.assertGreater(len(result["clauses"]), 0)
        self.assertGreater(len(result["atoms"]), 0)
        self.assertTrue(any(c["path"].startswith("artifacts/kb/")
                            for c in result["evidence"]))

    def test_combo_steps(self):
        result = q.combo_steps("bie4_otk")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["capability_level"], "L3")
        self.assertEqual(result["evidence_grade"], "B")
        self.assertTrue(result["verified"])
        self.assertGreaterEqual(len(result["sequence"]), 3)
        self.assertGreaterEqual(len(result["failure_modes"]), 2)
        self.assertIn("first_iteration_cost", result["expected"])

    def test_combos_with(self):
        result = q.combos_with("beriev_be4")
        self.assertEqual(result["status"], "ok")
        self.assertIn("bie4_otk", [c["combo_id"] for c in result["combos"]])

    def test_counters(self):
        result = q.counters("bie4_otk")
        self.assertEqual(result["status"], "ok")
        self.assertGreaterEqual(len(result["counters"]), 2)

    def test_search(self):
        result = q.search_cards("Forecast", limit=5)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["cards"])

    def test_unknown_refused(self):
        self.assertEqual(q.combo_steps("nope")["status"], "no_evidence")
        self.assertEqual(q.card_capability("nope")["status"], "no_evidence")
        self.assertEqual(q.search_cards("zzzz-not-a-card")["status"], "no_evidence")

    def test_every_result_has_level_and_grade_or_refused(self):
        for result in (q.card_capability("beriev_be4"), q.combo_steps("bie4_otk"),
                       q.combos_with("beriev_be4"), q.counters("bie4_otk"),
                       q.search_cards("Forecast")):
            self.assertIn("capability_level", result)
            self.assertIn("evidence_grade", result)
            self.assertIn(result["evidence_grade"], ("A", "B", "C"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
