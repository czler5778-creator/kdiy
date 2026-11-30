# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_variable


class DamageVariableTests(unittest.TestCase):
    def test_variable_scenarios_are_explicit(self):
        data = damage_variable.build()
        self.assertFalse(data["writeback"])
        self.assertEqual(data["counts"]["scenario_modeled"], 31)
        self.assertTrue(all(row["assumption"]["source"] for row in data["items"]))
        row = next(item for item in data["items"]
                   if item["card_id"] == "brute_force")
        self.assertLessEqual(row["floor"], row["expected"])
        self.assertLessEqual(row["expected"], row["ceiling"])


if __name__ == "__main__":
    unittest.main()
