"""轮 318 守卫：开发结果可捕获（英国特种单位+突击队额外开发 / 主国空军减费 / 敌我卡组各开发）。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import receipt_execution_coverage as receipt


class Batch318Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}
        cls.commando = next(cid for cid in cls.facts.catalog.cards if cid.endswith("_commando"))

    def _mk(self, spec, active="self"):
        gs = build_state(self.facts, spec)
        gs.active = active
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _play(self, gs, actions, card_id, **kw):
        card = next(c for c in gs.players["self"].hand if c.card_id == card_id)
        return actions.play_order("self", card, **kw)

    def test_baker_street_irregulars_extra_develop_with_commando(self):
        for has_commando, expect_second in ((False, False), (True, True)):
            spec = {"self": {"cp": 40, "slots": 8, "hand": ["baker_street_irregulars"]},
                    "opp": {"cp": 40, "slots": 8}}
            if has_commando:
                spec["self"]["support"] = [self.commando]
            gs, actions = self._mk(spec)
            hand_before = len(gs.players["self"].hand)
            result = self._play(gs, actions, "baker_street_irregulars", choice=0)
            self.assertTrue(result.get("ok"), result)
            first = result["result"].get("first")
            self.assertIsNotNone(first)
            self.assertEqual(self.facts.get(first).get("faction"), "Britain")
            self.assertEqual(self.facts.get(first).get("type") in
                             ("infantry", "tank", "artillery", "fighter", "bomber"), True)
            second = result["result"].get("second")
            self.assertEqual(second is not None, expect_second, has_commando)
            if expect_second:
                self.assertEqual(self.facts.get(second).get("type"), "order", "额外开发英国指令")

    def test_pilot_escape_discounts(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8, "hand": ["pilot_escape"],
                                        "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 40, "slots": 8}})
        result = self._play(gs, actions, "pilot_escape", choice=0)
        self.assertTrue(result.get("ok"), result)
        main = result["result"]["main_faction"]
        self.assertEqual(main, "Soviet", "主国＝卡组多数阵营")
        card = next(c for c in gs.players["self"].hand
                    if c.inst == result["result"]["inst"])
        self.assertIn(self.facts.get(card.card_id).get("type"), ("fighter", "bomber"))
        self.assertEqual(card.cost_delta, -1)
        self.assertEqual(card.action_cost_delta, -1)

    def test_the_rock_of_gibraltar_two_decks(self):
        gs, actions = self._mk({"self": {"cp": 40, "slots": 8,
                                        "hand": ["the_rock_of_gibraltar"],
                                        "deck": ["102nd_rifles", "101_infantry_regiment"]},
                                "opp": {"cp": 40, "slots": 8,
                                        "deck": ["101st_airborne", "101st_bezhitsa"]}})
        result = self._play(gs, actions, "the_rock_of_gibraltar", choice=0)
        self.assertTrue(result.get("ok"), result)
        self.assertIn(result["result"]["from_enemy"],
                      ["101st_airborne", "101st_bezhitsa"], "来自敌方卡组")
        self.assertIn(result["result"]["from_own"],
                      ["102nd_rifles", "101_infantry_regiment"], "来自友方卡组")
        hand_ids = [c.card_id for c in gs.players["self"].hand]
        self.assertIn(result["result"]["from_enemy"], hand_ids)
        self.assertIn(result["result"]["from_own"], hand_ids)

    def test_receipt_states(self):
        for card_id in ("baker_street_irregulars", "pilot_escape", "the_rock_of_gibraltar"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
