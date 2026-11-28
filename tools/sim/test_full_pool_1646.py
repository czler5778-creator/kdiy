# -*- coding: utf-8 -*-
"""全池 1646 双尺回归（轮 387）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.append(str(ROOT / "tools" / "mechanics"))
import domain  # noqa: E402

import full_pool_1646  # noqa: E402
import vanilla_cards  # noqa: E402


class FullPool1646Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = full_pool_1646.build()
        cls.vanilla = vanilla_cards.load()

    def test_official_1646(self):
        self.assertEqual(self.payload["official_cards"], domain.PINS["cards"])
        self.assertEqual(self.payload["compile"]["total"], domain.PINS["cards"])
        self.assertEqual(self.payload["execution"]["total_rows"], domain.PINS["cards"])

    def test_compile_zero_unknown(self):
        self.assertEqual(self.payload["compile"]["complete"], domain.PINS["cards"])
        self.assertEqual(self.payload["compile"]["partial"], 0)
        self.assertEqual(self.payload["compile"]["unmatched"], 0)
        self.assertEqual(self.payload["compile"]["unknown"], 0)

    def test_execution_zero_unwired(self):
        self.assertEqual(self.payload["execution"]["needs_wiring"], 0)
        self.assertEqual(self.payload["execution"]["unknown_trigger"], 0)
        self.assertEqual(self.payload["execution"]["no_effect_rows"], len(self.vanilla))

    def test_vanilla_classification_and_boundary(self):
        self.assertEqual(len(self.vanilla), self.payload["compile"]["no_effect_text"])
        for row in self.vanilla:
            self.assertEqual(row["classification"], "official_no_effect_text")
            self.assertTrue(row["boundary"]["positive"])
            self.assertTrue(row["boundary"]["negative"])
            self.assertEqual(row["evidence"]["field"], "raw.text == {} (all 12 languages)")
            self.assertIsNotNone(row["attack"])

    def test_deploy_smoke_passes(self):
        self.assertTrue(self.payload["deploy_smoke"]["ok"])

    def test_artifact_saved(self):
        path = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "full-pool-rulers-1646.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        self.assertEqual(saved["official_cards"], domain.PINS["cards"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
