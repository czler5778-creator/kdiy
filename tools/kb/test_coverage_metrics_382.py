# -*- coding: utf-8 -*-
"""W-40 覆盖度量与门禁回归（轮 382）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import coverage_metrics  # noqa: E402

OUT = ROOT / "artifacts" / "kb" / "coverage-metrics.json"


class CoverageMetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = coverage_metrics.build()
        cls.saved = json.loads(OUT.read_text(encoding="utf-8"))

    def test_gate_ok(self):
        self.assertTrue(self.payload["gate_ok"])
        self.assertTrue(self.saved["gate_ok"])

    def test_combos_and_levels(self):
        self.assertGreaterEqual(self.payload["combos"]["total"], 1)
        self.assertGreaterEqual(self.payload["combos"]["verified"], 1)
        self.assertGreaterEqual(self.payload["combos"]["by_level"]["L3"], 1)
        self.assertEqual(self.payload["combos"]["by_grade"]["D"], 0)

    def test_ai_metrics(self):
        ai = self.payload["ai"]
        self.assertGreater(ai["answered"], 0)
        self.assertEqual(ai["citation_rate"], 1.0)
        self.assertEqual(ai["missing_citations"], [])
        self.assertGreater(ai["refused"], 0)

    def test_freshness(self):
        self.assertEqual(self.payload["freshness"]["stale_high_grade"], [])
        self.assertEqual(self.payload["freshness"]["expired_versions"], [])

    def test_card_role_coverage(self):
        self.assertGreater(self.payload["cards"]["role_coverage"], 0.8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
