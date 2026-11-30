# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import damage_model


class DamageModelTests(unittest.TestCase):
    def test_phase1_counts_and_no_writeback(self):
        data = damage_model.build()
        self.assertEqual(data["writeback"], False)
        self.assertEqual(data["counts"]["modeled"], 149)
        self.assertEqual(data["counts"]["random_pending"], 5)
        self.assertEqual(data["counts"]["conditional_pending"], 97)
        self.assertEqual(data["counts"]["not_damage_instance"], 46)
        self.assertEqual(data["counts"]["per_trigger"], 5)
        self.assertEqual(data["counts"]["conditional_value"], 4)

    def test_manhattan_and_hq_values(self):
        data = damage_model.build()
        rows = {row["card_id"]: row for row in data["items"]}
        self.assertAlmostEqual(rows["manhattan_project"]["expected"], 27.085295, places=6)
        self.assertAlmostEqual(rows["air_blitz"]["expected"], 3.155, places=6)
        self.assertAlmostEqual(rows["km_bismarck"]["expected"], 8.85, places=6)

    def test_all_units_and_random(self):
        data = damage_model.build()
        rows = {row["card_id"]: row for row in data["items"]}
        self.assertGreater(rows["carpet_bombing"]["expected"], 10)
        self.assertGreater(rows["crossfire"]["expected"], 5)
        self.assertGreater(rows["stalins_organ"]["expected"], 8)
        self.assertEqual(rows["stalins_organ"]["model"], "random_allocation_mean_split")
        self.assertAlmostEqual(rows["strategic_focus"]["expected"], 15.825253, places=6)
        self.assertGreater(rows["eagle_claws"]["expected"], 10)
        self.assertAlmostEqual(rows["fw_190_f9"]["per_condition_value"], 4.165, places=6)
        self.assertAlmostEqual(rows["air_defense"]["per_condition_value"], 5.097964, places=6)


if __name__ == "__main__":
    unittest.main()
