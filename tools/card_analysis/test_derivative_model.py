"""Evidence cases for derivative identity, delivery, and review boundaries."""
import unittest

from desktop.theory_review import evaluate
from tools.card_analysis import ability_model, derivative_model, derivative_pools, weather_eval
from tools.mvp.export_card_derivations import build_payloads


class DerivativeModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = ability_model.load_cards(sorted(ability_model.ROOT.glob(
            ability_model.DB_GLOB))[0])
        cls.by_id = {card["id"]: card for card in cls.cards}
        cls.usage = ability_model.load_usage()
        for card in cls.cards:
            card["collectible"] = bool(cls.usage.get(card["id"], {}).get("collectible", True))
        cls.index = derivative_model.name_index(cls.cards)

    def test_counted_develop_ambiguity_is_not_a_definite_output(self):
        for card_id in ("outrage", "retribution_g"):
            event = derivative_model.named_events(self.by_id[card_id], self.index)[0]
            self.assertEqual(event["resolution"], "ambiguous_refused")
            self.assertEqual(len(event["candidate_ids"]), 12)
            self.assertIsNone(event["resolved_id"])
        edges = derivative_model.source_edges(self.cards, self.usage)
        self.assertNotIn("outrage", edges.get("retribution_l", []))
        self.assertNotIn("retribution_g", edges.get("retribution_l", []))

    def test_granted_develop_uses_explicit_simulator_assumption(self):
        event = derivative_model.named_events(self.by_id["yank"], self.index)[0]
        self.assertEqual(event["kind"], "granted_develop")
        self.assertEqual(event["resolved_id"], "retribution")
        self.assertEqual(event["resolution"], "simulator_assumption")

    def test_board_and_shuffle_outputs_do_not_inflate_hand_access_cost(self):
        edges = derivative_model.source_edges(self.cards, self.usage)
        self.assertNotIn("rally_caledonia", edges.get("routed_troops", []))
        self.assertNotIn("9th_bersaglieri", edges.get("18th_bersaglieri", []))

    def test_weather_is_an_output_event_under_the_same_contract(self):
        card = self.by_id["coastwatchers"]
        value = derivative_model.describe(card, self.index, weather_eval.classify_card(card))
        event = next(row for row in value["events"] if row["kind"] == "forecast")
        self.assertEqual(event["candidate_count"], 27)
        self.assertEqual(event["timing"], "next_friendly_turn_after_draw")
        self.assertIsNone(value["contribution_points"])
        self.assertEqual(evaluate({**card, "derivatives": value})["status"], "partial")

    def test_unquoted_pool_and_self_copy_remain_visible(self):
        pool = derivative_model.describe({**self.by_id["colossus"],
            "templates": ["devdeck_enemy_order_copies_into_friendly_deck"]}, self.index)
        self.assertEqual(pool["events"][0]["resolution"], "state_required")
        copy = derivative_model.describe({**self.by_id["442nd_infantry_regiment"],
            "templates": ["copy_self_to_hand"]}, self.index)
        self.assertEqual(copy["events"][0]["kind"], "copy_self")
        self.assertEqual(copy["events"][0]["resolved_id"], "442nd_infantry_regiment")

    def test_42_cases_are_classified_by_output_lifecycle(self):
        named = {"151st_infantry_regiment", "41st_infantry_regiment",
                 "740th_rifle_regiment", "92_infantry_regiment", "hampshire_regiment",
                 "tropic_lightning_vet", "bpf", "25th_infantry_regiment",
                 "bp43_armored_train", "f4f4_wildcat", "tupolev_tb3", "uusimaa_regiment"}
        cases = (set(derivative_pools.POOL_CASES) | set(derivative_pools.STATE_CASES)
                 | set(derivative_pools.NO_OUTPUT) | named)
        self.assertEqual(len(cases), 42)
        for card_id in cases:
            card = self.by_id[card_id]
            row = derivative_model.describe(card, self.index)
            events = (row or {}).get("events") or []
            self.assertFalse(any(event["resolution"] == "pool_or_target_not_enumerated"
                                 for event in events), card_id)
            if card_id in derivative_pools.NO_OUTPUT:
                self.assertEqual(events, [], card_id)

    def test_named_and_filtered_pools_use_the_printed_candidates(self):
        bpf = derivative_model.describe(self.by_id["bpf"], self.index)
        self.assertEqual(set(bpf["events"][0]["candidate_ids"]),
                         {"blast", "plan", "production"})
        self.assertEqual(bpf["events"][1]["candidate_count"], 6)
        self.assertEqual(derivative_model.describe(self.by_id["15_aufklrung"], self.index)
                         ["events"][0]["candidate_count"], 16)
        tropic = derivative_model.describe(self.by_id["tropic_lightning_vet"], self.index)
        self.assertEqual(tropic["events"][0]["selection"],
                         "uniform_random_one_simulator_assumption")

    def test_graph_covers_every_official_id_and_keeps_uncertainty(self):
        graph, roots = build_payloads(self.cards, self.usage, "test")
        self.assertEqual(roots["total"], len(self.cards))
        self.assertEqual(set(roots["items"]), set(self.by_id))
        self.assertNotIn("outrage", graph["items"])
        self.assertEqual(graph["unresolved"]["outrage"][0]["reason"], "ambiguous_refused")
        self.assertEqual(roots["items"]["retribution_l"],
                         {"root": "retribution_l", "chain": []})
        self.assertEqual(graph["items"]["yank"][0]["resolution"], "simulator_assumption")
        self.assertEqual({row["id"] for row in graph["items"]["bpf"]},
                         {"blast", "plan", "production"})


if __name__ == "__main__":
    unittest.main()
