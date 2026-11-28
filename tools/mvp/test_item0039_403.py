# -*- coding: utf-8 -*-
"""ITEM-0039 回归：11 例预期、6 类错误因果、分母/未知显式。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mvp"))
sys.path.insert(0, str(ROOT / "tools" / "sim"))

import item0039_expectations  # noqa: E402


class Item0039Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload, cls.verify = item0039_expectations.build()

    def test_11_cases_55_cells(self):
        self.assertEqual(self.payload["cases"], 11)
        self.assertEqual(self.payload["denominator"], 55)
        self.assertEqual(self.payload["covered"] + self.payload["unknown"], 55)

    def test_sources_frozen(self):
        for row in self.payload["rows"]:
            self.assertTrue(row["source_sha256"])
            self.assertEqual(row["unknowns"], [k for k, v in row["expectations"].items()
                                            if v["status"] == "unknown"])

    def test_error_cases_cover_six_types(self):
        errors = json.loads((ROOT / "artifacts/item-0039/error-cases.json")
                            .read_text(encoding="utf-8"))["cases"]
        self.assertEqual({e["type"] for e in errors},
                         {"wrong_effect", "missing_trigger", "insufficient_cost",
                          "tied_search", "generated_discount", "zone_change"})
        self.assertTrue(all(e["must_reject"] for e in errors))

    def test_verification_passes_and_no_winrate(self):
        self.assertEqual(self.verify["result"], "PASS")
        self.assertTrue(self.verify["no_winrate_claim"])
        self.assertEqual(self.verify["error_cases_rejected"], 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
