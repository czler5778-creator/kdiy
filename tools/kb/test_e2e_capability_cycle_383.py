# -*- coding: utf-8 -*-
"""W-43 能力获取循环端到端回归（轮 383）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import e2e_capability_cycle  # noqa: E402

ART = ROOT / "artifacts" / "kb" / "e2e-capability-cycle.json"


class E2ECapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = e2e_capability_cycle.run()

    def test_all_steps_pass(self):
        self.assertTrue(self.report["ok"])
        for step in self.report["steps"]:
            with self.subTest(step=step["step"]):
                self.assertTrue(step["ok"], step)

    def test_two_combos(self):
        self.assertGreaterEqual(len(self.report["combos"]), 2)
        self.assertIn("bie4_otk", self.report["combos"])
        self.assertIn("aura_summon", self.report["combos"])

    def test_spec_to_simulation_levels(self):
        step = next(s for s in self.report["steps"] if s["step"] == "spec_to_simulation")
        for combo_id, row in step["detail"].items():
            self.assertTrue(row["verified"])
            self.assertEqual(row["capability_level"], "L3")
            self.assertEqual(row["evidence_grade"], "B")
            self.assertGreaterEqual(row["negatives"], 2)

    def test_ai_query_citations(self):
        step = next(s for s in self.report["steps"] if s["step"] == "ai_query")
        for combo_id, row in step["detail"]["answers"].items():
            self.assertFalse(row["refused"])
            self.assertGreaterEqual(row["citations"], 1)
            self.assertEqual(row["level"], "L3")
            self.assertEqual(row["grade"], "B")

    def test_version_invalidation_roundtrip(self):
        step = next(s for s in self.report["steps"] if s["step"] == "version_invalidation")
        self.assertFalse(step["detail"]["stale_gate_before"])
        self.assertTrue(step["detail"]["gate_after"])
        self.assertTrue(all(r["verified"] for r in step["detail"]["reverified"].values()))

    def test_report_saved(self):
        saved = json.loads(ART.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        self.assertGreaterEqual(len(saved["combos"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
