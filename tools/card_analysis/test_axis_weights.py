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

    def test_germany_slow_vs_fast_cuts_high_cost_first(self):
        decision = axis_weights.cut_priority("slow", "fast", "Germany")
        self.assertEqual(decision["cut_first"], "high_cost_clear")
        self.assertEqual(decision["keep"], "low_cost_interaction")

    def test_unknown_speed_rejected(self):
        with self.assertRaises(ValueError):
            axis_weights.weights_for("medium", "fast")


if __name__ == "__main__":
    unittest.main()
