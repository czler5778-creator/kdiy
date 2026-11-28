import json
import unittest

from desktop.theory_review import OCCUPANCY, evaluate

from .theory_audit import build_audit


class TheoryTakeoverAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = build_audit()

    def test_no_structural_problems(self):
        self.assertEqual(self.result["structural_problem_count"], 0)
        self.assertTrue(self.result["ok"])

    def test_every_partial_has_reason(self):
        self.assertEqual(self.result["partial_missing_reason"], [])
        for card in self.result["partial"]:
            self.assertTrue(card["reasons"], card["id"])

    def test_every_assumed_has_tag(self):
        self.assertEqual(self.result["assumed_missing_tag"], [])
        for card in self.result["assumed"]:
            self.assertTrue(
                card["assumed_templates"] or card["assumption_flags"] or card["effect_tags"],
                card["id"],
            )

    def test_counts_are_complete(self):
        counts = self.result["status_counts"]
        self.assertEqual(sum(counts.values()), self.result["cards_total"])
        self.assertEqual(counts.get("partial"), self.result["partial_count"])
        self.assertEqual(counts.get("assumed"), self.result["assumed_count"])

    def test_deal_damage_target_is_decomposed(self):
        cards = {card["id"]: card for card in json.loads(
            OCCUPANCY.read_text(encoding="utf-8"))["cards"]}
        card = cards["a6m2_zero"]
        self.assertNotIn("deal_damage_target", card["unknown_templates"])
        self.assertEqual(evaluate(card)["status"], "decomposed")

    def test_simple_aliases_are_resolved(self):
        partial_ids = {card["id"] for card in self.result["partial"]}
        cards = {card["id"]: card for card in json.loads(
            OCCUPANCY.read_text(encoding="utf-8"))["cards"]}
        for card_id in ("182_landwehr_vet", "37mm_m1_aa_gun", "593rd_jasco",
                        "deluge", "blue_sky", "battery", "awoken_giant",
                        "arming_the_resistance", "elusive_force", "embargo",
                        "gale", "ki44_tojo", "hummel", "gunboat_raid", "firebomb",
                        "carrier_battle", "imperial_decree", "creeping_barrage",
                        "evasive_action", "fieseler_fi_156", "monsoon_rain",
                        "gambit", "cobelligerents", "colonial_dreams",
                        "betasom", "eastern_front_bound",
                        "line_of_engagement", "corps_command", "type_95_hago"):
            self.assertEqual(cards[card_id]["unknown_templates"], [], card_id)
            if card_id in partial_ids:
                self.assertTrue(cards[card_id].get("access_unpriced"), card_id)

    def test_defense_set_is_zero_prior_assumption(self):
        partial_ids = {card["id"] for card in self.result["partial"]}
        assumed = {card["id"]: card for card in self.result["assumed"]}
        for card_id in ("great_patriotic_war", "monsoon_rot", "no_9_commando"):
            self.assertNotIn(card_id, partial_ids)
            self.assertIn(card_id, assumed)
            self.assertTrue(assumed[card_id]["effect_tags"])

    def test_unresolved_legacy_named_cards_are_partial(self):
        partial_ids = {card["id"] for card in self.result["partial"]}
        assumed = {card["id"]: card for card in self.result["assumed"]}
        for card_id in ("27_fsiliers", "40_royal_marine", "air_land_sea",
                        "g4m1_betty", "kokuras_sword", "pams",
                        "persian_corridor", "sea_embargo"):
            self.assertIn(card_id, partial_ids)
            self.assertNotIn(card_id, assumed)
        self.assertEqual(self.result["legacy_partial_count"], 8)
        self.assertEqual(len(self.result["legacy_partial"]), 8)
        for card_id in ("blitz_doctrine", "victory_garden"):
            self.assertIn(card_id, assumed)

    def test_fight_enemy_unit_is_priced_as_assumption(self):
        partial_ids = {card["id"] for card in self.result["partial"]}
        self.assertNotIn("113_schtzen", partial_ids)
        self.assertNotIn("heinkel_he_219", partial_ids)
        assumed = {card["id"]: card for card in self.result["assumed"]}
        for card_id in ("113_schtzen", "heinkel_he_219"):
            self.assertIn(card_id, assumed)
            self.assertTrue(assumed[card_id]["effect_tags"])


if __name__ == "__main__":
    unittest.main()
