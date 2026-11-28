"""轮 280 守卫：手牌被动族（若在手中，每次X时，获得 ±N 花费）——事件账本 + 正反例。"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from actions import Actions
from triggers import RuleRegistry
from facts import CardFacts
from scenario import build_state
import auras
import damage
import effects_hand_passive as hand_passive
import receipt_execution_coverage as receipt


class Batch280Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = CardFacts()
        cls.states = {row["card_id"]: row["state"] for row in receipt.audit(cls.facts)["rows"]}

    def _mk(self, spec):
        gs = build_state(self.facts, spec)
        gs.active = "self"
        return gs, Actions(gs, RuleRegistry().as_actions_rules())

    def _cost(self, gs, card_id, side="self"):
        card = next((c for c in gs.players[side].hand if c.card_id == card_id), None)
        return None if card is None else auras.cost_delta(gs, card)

    def test_parse_shapes(self):
        self.assertEqual(hand_passive.parse("若在手中，敌方每抽 1 张牌，获得 -1 花费。"),
                         {"event": "opp_draw", "every": 1, "delta": -1})
        self.assertEqual(hand_passive.parse("若在手牌中，友方单位被消灭时，获得 +1 花费。"),
                         {"event": "friendly_unit_killed", "every": 1, "delta": 1})
        self.assertEqual(hand_passive.parse("若在手牌中，友方使用指令时，获得 -2 花费。"),
                         {"event": "friendly_order_played", "every": 1, "delta": -2})
        self.assertIsNone(hand_passive.parse("使 1 个友方单位获得 +1+1。"))

    def test_enemy_draw_cost(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12, "hand": ["4th_guards_rifles"],
                                         "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 10, "slots": 12, "deck": ["102nd_rifles"] * 5}})
        self.assertEqual(self._cost(gs, "4th_guards_rifles"), 0)
        actions.deck.draw("opp", 2, actions)
        self.assertEqual(self._cost(gs, "4th_guards_rifles"), -2, "敌方抽 2 张 ⇒ -2")
        actions.deck.draw("self", 3, actions)
        self.assertEqual(self._cost(gs, "4th_guards_rifles"), -2, "己方抽牌不触发")

    def test_friendly_unit_killed_cost(self):
        gs, actions = self._mk({"self": {"cp": 30, "slots": 12,
                                         "hand": ["39th_bologna_regiment"],
                                         "support": ["102nd_rifles"]},
                                "opp": {"cp": 10, "slots": 12, "support": ["102nd_rifles"]}})
        self.assertEqual(self._cost(gs, "39th_bologna_regiment"), 0)
        friendly = gs.players["self"].units_on_board()[0]
        damage.destroy_unit(actions, friendly)
        self.assertEqual(self._cost(gs, "39th_bologna_regiment"), 1, "友方单位被消灭 ⇒ +1")
        enemy = gs.players["opp"].units_on_board()[0]
        damage.destroy_unit(actions, enemy)
        self.assertEqual(self._cost(gs, "39th_bologna_regiment"), 1, "敌方单位被消灭不触发")

    def test_friendly_order_cost(self):
        order_id = "7075_aluminium"
        gs, actions = self._mk({"self": {"cp": 40, "slots": 12, "hand": ["wellington", order_id],
                                         "deck": ["102nd_rifles"] * 5},
                                "opp": {"cp": 10, "slots": 12}})
        self.assertEqual(self._cost(gs, "wellington"), 0)
        order_card = next(c for c in gs.players["self"].hand if c.card_id == order_id)
        result = actions.play_order("self", order_card)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self._cost(gs, "wellington"), -2, "友方使用指令 ⇒ -2")

    def test_receipt_states(self):
        for card_id in ("4th_guards_rifles", "39th_bologna_regiment", "wellington"):
            with self.subTest(card=card_id):
                self.assertEqual(self.states.get(card_id), "触发派发已接线")


if __name__ == "__main__":
    unittest.main(verbosity=2)
