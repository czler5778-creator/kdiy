# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

from tools.card_analysis import axis_weights


class AxisWeightTests(unittest.TestCase):
    def test_owner_ordinal_constraints(self):
        global_weights = axis_weights.GLOBAL_WEIGHTS
        self.assertGreater(global_weights["draw"], global_weights["ramp"])
        self.assertGreater(global_weights["removal"], global_weights["draw"])
        self.assertGreater(global_weights["draw"], global_weights["weather"])
        self.assertGreater(global_weights["single_removal"],
                           global_weights["wide_generation"])
        self.assertGreater(global_weights["nation_prior"],
                           global_weights["deck_fit"])
        self.assertAlmostEqual(global_weights["removal"] / global_weights["draw"], 1.3)
        self.assertAlmostEqual(global_weights["draw"] / global_weights["ramp"], 1.0989, places=3)
        self.assertAlmostEqual(global_weights["single_removal"] /
                               global_weights["wide_generation"], 1.3)
        self.assertAlmostEqual(global_weights["nation_prior"] /
                               global_weights["deck_fit"], 1.1)

    def test_speed_matrix(self):
        slow_fast = axis_weights.weights_for("slow", "fast", "Germany")
        self.assertGreater(slow_fast["weights"]["low_cost_interaction"],
                           slow_fast["weights"]["high_cost_terminal"])
        fast_slow = axis_weights.weights_for("fast", "slow", "Japan")
        self.assertGreater(fast_slow["weights"]["low_cost_interaction"],
                           fast_slow["weights"]["high_cost_terminal"])
        slow_slow = axis_weights.weights_for("slow", "slow", "Britain")
        self.assertGreaterEqual(slow_slow["weights"]["high_cost_terminal"],
                                slow_slow["weights"]["low_cost_interaction"])
        fast_fast = axis_weights.weights_for("fast", "fast", "USA")
        self.assertGreaterEqual(fast_fast["weights"]["high_cost_terminal"],
                                fast_fast["weights"]["low_cost_interaction"])

    def test_environment_recurring_vs_hard_removal(self):
        fast = axis_weights.weights_for("slow", "fast", "Germany")["weights"]
        slow = axis_weights.weights_for("slow", "slow", "Germany")["weights"]
        self.assertGreater(fast["hard_removal"], fast["recurring"])
        self.assertGreater(slow["recurring"], slow["hard_removal"])
        self.assertAlmostEqual(fast["hard_removal"] / fast["recurring"], 1.3)
        self.assertAlmostEqual(slow["recurring"] / slow["hard_removal"], 1.3)

    def test_priority_for_thin_draw(self):
        self.assertEqual(axis_weights.priority_for(21, 6), "draw")
        self.assertEqual(axis_weights.priority_for(6, 12), "removal")
        self.assertEqual(axis_weights.priority_for(12, 8), "balanced")

    def test_weighted_score_uses_magnitude_weights(self):
        checks = [{"axis": "removal", "target": [6, 12]},
                  {"axis": "draw", "target": [8, 15]},
                  {"axis": "ramp", "target": [3, 10]}]
        result = axis_weights.weighted_axis_score(
            {"removal": 9, "draw": 11, "ramp": 5}, checks, "slow", "slow")
        self.assertGreater(result["score"], 0)
        self.assertEqual(result["weights"]["removal"], 1.3)
        self.assertEqual(len(result["components"]), 3)

    def test_germany_slow_vs_fast_cuts_high_cost_first(self):
        decision = axis_weights.cut_priority("slow", "fast", "Germany")
        self.assertEqual(decision["cut_first"], "high_cost_clear")
        self.assertEqual(decision["keep"], "low_cost_interaction")

    def test_unknown_speed_rejected(self):
        with self.assertRaises(ValueError):
            axis_weights.weights_for("medium", "fast")


if __name__ == "__main__":
    unittest.main()
