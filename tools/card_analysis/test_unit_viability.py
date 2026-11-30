# -*- coding: utf-8 -*-
"""General high-cost unit viability tests (heuristic, not a strength score)."""
import unittest

from tools.card_analysis import unit_viability


class UnitViabilityTest(unittest.TestCase):
    def test_tiger_h_is_not_a_slow_finisher(self):
        profile = unit_viability.profile("tiger_ih")
        self.assertEqual(profile["slow_deck_fit"], "not_qualified")
        self.assertTrue(profile["pure_stat"])
        self.assertEqual(profile["tempo_risk"], "high")

    def test_generalizes_to_another_pure_stat_big_unit(self):
        profile = unit_viability.profile("lancaster_mk_i")
        self.assertEqual(profile["slow_deck_fit"], "not_qualified")
        self.assertTrue(profile["pure_stat"])
        self.assertEqual(profile["tempo_risk"], "high")

    def test_utility_big_units_are_not_blanket_rejected(self):
        for card_id in ("big_red_one", "m26_pershing"):
            with self.subTest(card_id=card_id):
                profile = unit_viability.profile(card_id)
                self.assertIsNotNone(profile)
                self.assertNotEqual(profile["slow_deck_fit"], "not_qualified", profile)

    def test_non_unit_has_no_profile(self):
        self.assertIsNone(unit_viability.profile("tactical_retreat"))


if __name__ == "__main__":
    unittest.main()
