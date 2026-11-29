"""G1 provenance and identity checks for the derivative candidate catalogue."""
import json
import sqlite3
import unittest

from tools.card_analysis import derived_cards
from tools.sim import weather_cards


class DerivedCardsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = derived_cards.build()
        cls.occupancy = {row["id"]: row for row in json.loads(
            derived_cards.OCCUPANCY.read_text(encoding="utf-8"))["cards"]}

    def test_all_enumerated_event_candidates_have_exact_identity(self):
        cards = self.payload["cards"]
        self.assertEqual(self.payload["counts"]["events"], 248)
        self.assertEqual(self.payload["counts"]["source_cards"], 216)
        for event in self.payload["events"]:
            source = self.occupancy[event["source_card_id"]]
            original = source["derivatives"]["events"][event["event_index"]]
            self.assertEqual(event["candidate_ids"], list(dict.fromkeys(
                original.get("candidate_ids") or [])))
            for card_id in event["candidate_ids"]:
                self.assertIn(card_id, cards)
                self.assertIn({key: event[key] for key in
                               ("source_card_id", "event_index", "kind")},
                              cards[card_id]["source"]["generated_by"])

    def test_weather_variants_are_distinct_cards_with_effect_text(self):
        cards = self.payload["cards"]
        weather = weather_cards.all_weather_cards()
        self.assertEqual(len(weather), 27)
        for row in weather:
            card = cards[row["id"]]
            self.assertEqual(card["text"], row["effect"])
            self.assertEqual(card["cost"], row["cost"])
            self.assertEqual(card["source"]["kind"], "weather_variant")
            self.assertEqual(card["effects"]["status"], "simulator_plan_unpriced")
            self.assertEqual(len(card["effects"]["components"]), 1)
            self.assertIn("kind", card["effects"]["components"][0])

    def test_official_candidate_uses_existing_analysis_without_inventing_values(self):
        card = self.payload["cards"]["plan"]
        self.assertEqual(card["text"], self.occupancy["plan"]["effect"])
        self.assertEqual(card["effects"]["components"],
                         self.occupancy["plan"]["effects_detail"])
        self.assertIn("data/cards/official-", card["source"]["path"])
        self.assertNotIn("value", card)

    def test_all_official_candidate_facts_match_the_authoritative_database(self):
        db = next(derived_cards.ROOT.glob("data/cards/official-*.sqlite3"))
        with sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True) as con:
            rows = {row[0]: row[1:] for row in con.execute(
                "select card_id,name_zh,deployment_cost,type,nation,effect from cards")}
        for card_id, card in self.payload["cards"].items():
            if card["source"]["kind"] != "official_card":
                continue
            self.assertIn(card_id, rows)
            self.assertEqual((card["name"], card["cost"], card["type"],
                              card["nation"], card["text"]),
                             (rows[card_id][0], rows[card_id][1], rows[card_id][2],
                              rows[card_id][3], rows[card_id][4] or ""), card_id)

    def test_dynamic_and_missing_pools_remain_explicit(self):
        unresolved = [row for row in self.payload["events"]
                      if row["unresolved_reason"] is not None]
        self.assertEqual(len(unresolved), 12)
        self.assertEqual({row["unresolved_reason"] for row in unresolved},
                         {"state_required", "named_target_missing"})
        self.assertTrue(any(row["source_card_id"] == "mass_deployment"
                            and row["candidate_ids"] for row in unresolved))


if __name__ == "__main__":
    unittest.main()
