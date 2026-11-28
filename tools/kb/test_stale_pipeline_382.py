# -*- coding: utf-8 -*-
"""W-38 版本失效/重验流水线回归（轮 382）。"""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kb"))
sys.path.insert(0, str(ROOT / "tools" / "provenance"))

import layout  # noqa: E402
import stale_pipeline as sp  # noqa: E402

SRC = ROOT / "artifacts" / "kb" / "ckb-v1.sqlite3"
TMP = ROOT / "artifacts" / "kb" / "_tmp-stale-382.sqlite3"


class StalePipelineTests(unittest.TestCase):
    def setUp(self):
        sp.copy_db(SRC, TMP)
        self.version = layout.game_version()

    def tearDown(self):
        if TMP.exists():
            TMP.unlink()

    def test_related_change_marks_combo_stale(self):
        result = sp.mark_stale(TMP, ["beriev_be4"], self.version)
        self.assertIn("bie4_otk", result["stale_combos"])
        items = sp.stale_items(TMP)
        self.assertTrue(any(i["item_type"] == "combo" and i["item_id"] == "bie4_otk"
                            for i in items))
        report = sp.report(TMP, self.version)
        combo = next(c for c in report["combos"] if c["combo_id"] == "bie4_otk")
        self.assertTrue(combo["stale"])
        self.assertFalse(report["gate_ok"])

    def test_unrelated_change_keeps_combo_fresh(self):
        result = sp.mark_stale(TMP, ["1_infantry_regiment"], self.version)
        self.assertEqual(result["stale_combos"], [])
        report = sp.report(TMP, self.version)
        self.assertTrue(report["gate_ok"])

    def test_reverify_clears_stale(self):
        sp.mark_stale(TMP, ["beriev_be4"], self.version)
        result = sp.reverify(TMP, "bie4_otk", self.version)
        self.assertTrue(result["verified"])
        self.assertEqual(result["version"], self.version)
        report = sp.report(TMP, self.version)
        self.assertTrue(report["gate_ok"])
        self.assertFalse(report["combos"][0]["stale"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
