# -*- coding: utf-8 -*-
"""ITEM-0091 总验收材料回归（轮 394）。"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "sim"))
sys.path.insert(0, str(ROOT / "tools" / "mechanics"))

import domain  # noqa: E402
import acceptance_394  # noqa: E402

ART = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "acceptance-394.json"


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = acceptance_394.build()

    def test_all_gates(self):
        for key, value in self.payload["gates"].items():
            with self.subTest(gate=key):
                self.assertTrue(value)

    def test_counts(self):
        self.assertEqual(self.payload["official_cards"], domain.PINS["cards"])
        self.assertEqual(self.payload["compile"]["complete"], domain.PINS["cards"])
        self.assertEqual(self.payload["execution"]["total_rows"], domain.PINS["cards"])
        self.assertEqual(self.payload["boundaries"]["ok"], domain.PINS["cards"])
        self.assertEqual(self.payload["clauses"]["unknown"], 0)

    def test_limits_and_rollback(self):
        self.assertTrue(self.payload["limits"])
        self.assertIn("upgrade_backup", self.payload["rollback"])
        self.assertIn("rollback_command", self.payload["rollback"])

    def test_saved_artifact(self):
        saved = json.loads(ART.read_text(encoding="utf-8"))
        self.assertTrue(saved["ok"])
        self.assertTrue(saved["gates"]["boundaries_1646"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
