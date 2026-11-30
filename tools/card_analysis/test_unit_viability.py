# -*- coding: utf-8 -*-
"""General high-cost unit viability tests (heuristic, not a strength score)."""
import unittest

from tools.ai_review.multi_deck_eval import load_decks
from tools.card_analysis import common, context_notes, unit_viability

DECK = "%%1a|3N4zDJeYgUiaoKq8q9qfu0vgwFxr;3f3XvhwJwMyczx;yd;tsy9"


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

    def test_king_tiger_combo_context_in_deck(self):
        catalog = common.load_catalog()
        deck = catalog.parse(DECK)
        counts = {entry["card_id"]: entry["count"] for entry in deck["cards"]}
        ctx = context_notes.combo_context("king_tiger", counts)
        self.assertEqual(ctx["board_width"]["category"], "weak")
        self.assertGreaterEqual(ctx["german_units_in_deck"], 3)
        combos = {item["id"]: item["status"] for item in ctx["combos"]}
        self.assertEqual(combos["king_tiger_german_wide"], "not_active")
        self.assertEqual(combos["king_tiger_otk"], "not_active")

    def test_wide_reference_decks_are_strong_and_ramp_is_weak(self):
        catalog = common.load_catalog()
        decks = {deck["id"]: deck for deck in load_decks(30)}
        for deck_id in ("su-au-aggro", "jp-su-aggro", "jp-au-aggro",
                        "su-us-aggro", "us-su-aggro"):
            with self.subTest(deck_id=deck_id):
                parsed = catalog.parse(decks[deck_id]["code"])
                counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
                self.assertEqual(context_notes.board_width_context(counts)["category"],
                                 "strong")
        parsed = catalog.parse(decks["de-au-ramp"]["code"])
        counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
        self.assertEqual(context_notes.board_width_context(counts)["category"], "weak")

    def test_wide_german_deck_makes_king_tiger_combo_active(self):
        catalog = common.load_catalog()
        deck = next(deck for deck in load_decks(30) if deck["name"] == "德苏老兵")
        parsed = catalog.parse(deck["code"])
        counts = {entry["card_id"]: entry["count"] for entry in parsed["cards"]}
        ctx = context_notes.combo_context("king_tiger", counts)
        combos = {item["id"]: item["status"] for item in ctx["combos"]}
        self.assertEqual(combos["king_tiger_german_wide"], "active")

    def test_nation_context_has_owner_priors(self):
        ctx = context_notes.nation_context("Germany", "Anzac")
        self.assertEqual(ctx["main"]["tendency"], "board_flood_midrange_otk")
        self.assertEqual(ctx["ally"]["tendency"], "resource_forecast_flex")


if __name__ == "__main__":
    unittest.main()
