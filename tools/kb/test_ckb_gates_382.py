# -*- coding: utf-8 -*-
"""W-32 CKB G1–G6 门禁回归（轮 382）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))

import gates_ckb  # noqa: E402

OUT = ROOT / "artifacts" / "kb" / "ckb-gates.json"


class CkbGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = gates_ckb.run()
        cls.saved = json.loads(OUT.read_text(encoding="utf-8"))

    def test_all_gates_pass(self):
        self.assertEqual(self.payload["result"], "PASS")
        self.assertTrue(all(self.payload["gates"].values()))

    def test_six_gates_present(self):
        self.assertEqual(sorted(self.payload["gates"]),
                         ["G1_official_pool", "G2_clause_coverage",
                          "G3_interpretation_cited", "G4_implementation_mapping",
                          "G5_ruling_landing", "G6_source_traceable"])

    def test_saved_artifact_matches(self):
        self.assertEqual(self.saved["result"], "PASS")
        self.assertEqual(self.saved["gates"], self.payload["gates"])

    def test_counts_nonzero(self):
        counts = self.payload["counts"]
        self.assertGreater(counts["cards"], 0)
        self.assertGreater(counts["clauses"], 0)
        self.assertEqual(counts["clauses"], counts["features"])
        self.assertGreater(counts["rulings"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
