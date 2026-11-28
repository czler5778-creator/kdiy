# -*- coding: utf-8 -*-
"""条款级覆盖回归（轮 388）：3950 句全部有承接，unknown=0。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import clause_coverage  # noqa: E402

OUT = ROOT / "artifacts" / "kb" / "clause-coverage-3950.json"


class ClauseCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = clause_coverage.build()
        cls.saved = json.loads(OUT.read_text(encoding="utf-8"))

    def test_total_matches_ckb(self):
        self.assertGreater(self.payload["total_clauses"], 0)
        self.assertEqual(self.payload["semantic_atom"]
                         + self.payload["covered_by_card_layer"],
                         self.payload["total_clauses"])

    def test_unknown_zero(self):
        self.assertEqual(self.payload["unknown"], 0)
        self.assertTrue(self.payload["gates"]["unknown_zero"])

    def test_all_details_dispositioned(self):
        self.assertEqual(len(self.payload["details"]),
                         self.payload["covered_by_card_layer"])
        for row in self.payload["details"]:
            self.assertIn(row["disposition"],
                          ("covered_by_card_template", "covered_by_card_rule_layer"))
            self.assertTrue(row["clause"])

    def test_saved_artifact(self):
        self.assertTrue(self.saved["ok"])
        self.assertEqual(self.saved["unknown"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
